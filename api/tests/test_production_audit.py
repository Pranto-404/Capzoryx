"""Regressions for the production-readiness audit: background passes, money scales, chat loan limits, reset answers."""
from contextlib import closing
from decimal import Decimal

from api.app import market, monitor
from api.app import security as sec
from api.app.chat import owner
from api.app.database import connect
from api.app.notifications import scheduler
from api.tests.test_account_settings import code_from, fast, outbox  # noqa: F401
from api.tests.test_accounts import signup, world  # noqa: F401
from api.tests.test_monitor import gold_owner, quote


def test_one_unreadable_workspace_does_not_stop_market_alerts(world, monkeypatch):  # noqa: F811
    c, _ = world
    monkeypatch.setattr('api.app.market.try_fetch', lambda *a: 'offline in tests')
    broken = gold_owner(c, 'monitor_broken')['business_id']
    c.post('/api/auth/logout', json={})
    healthy = gold_owner(c, 'monitor_healthy')['business_id']
    quote(c, 20_000_000)
    c.post('/api/auth/logout', json={})
    real = sec.original_dataset

    def flaky(db, business, *a, **k):
        if business == broken:
            raise ValueError('damaged workspace in tests')
        return real(db, business, *a, **k)

    monkeypatch.setattr(sec, 'original_dataset', flaky)
    with closing(connect()) as db:
        result = monitor.tick(db, sec.now())
        assert result['businesses'] == 1 and result['alerts'] == 1
        assert db.execute('SELECT COUNT(*) FROM biz_alerts WHERE business_id=?', (healthy,)).fetchone()[0] == 1


def test_one_failing_workspace_does_not_stop_reminders(world, monkeypatch):  # noqa: F811
    c, _ = world
    for name in ('remind_first', 'remind_second'):
        signup(c, name)
        c.post('/api/auth/logout', json={})
    seen = []

    def tick_business(db, business, at):
        seen.append(business)
        if len(seen) == 1:
            raise RuntimeError('broken reminders in tests')
        return True

    monkeypatch.setattr(scheduler, 'tick_business', tick_business)
    at = sec.now()
    with closing(connect()) as db:
        result = scheduler.tick(db, at)
        assert len(seen) >= 2 and result['processed'] == len(seen) - 1
        slot = db.execute('SELECT last_slot FROM notification_rules_state WHERE business_id=?', (seen[0],)).fetchone()
        assert slot and slot[0] == at // 1800  # the failing workspace moves on, so it does not block the queue


def test_alert_amounts_follow_the_currency_digits():
    assert monitor.money(-150_000, 'BDT') == '-BDT 1,500.00'
    assert monitor.money(1500, 'JPY') == 'JPY 1,500'
    assert monitor.money(1_500_250, 'KWD') == 'KWD 1,500.250'


def test_public_prices_are_stored_in_each_currency_minor_unit(monkeypatch):
    table = {'BDT': Decimal('120.5'), 'JPY': Decimal('150'), 'KWD': Decimal('0.307'), 'XAU': Decimal('0.0005'), 'XAG': Decimal('0.03')}
    monkeypatch.setattr(market, 'usd_table', lambda: (table, '2026-12-28', 'https://example.com/rates'))
    assert market.fetch_public('fx_usd', 'BDT')[0] == 12_050
    assert market.fetch_public('fx_usd', 'JPY')[0] == 150
    assert market.fetch_public('fx_usd', 'KWD')[0] == 307
    assert market.minor_per_unit('NOT_A_CODE') == 100


def test_chat_loan_question_beyond_the_loans_page_limit_gets_no_answer_instead_of_an_error():
    assert owner.loan('60% flat for 5 years', 'en') is None
    assert owner.loan('loan at 50% for 60 months', 'en') is None
    told = owner.loan('12% flat for 12 months or 0% reducing', 'en')
    assert told and 'reducing costs' not in told


def test_reset_confirm_does_not_tell_a_stranger_the_username(world, fast, outbox):  # noqa: F811
    c, _ = world
    c.post('/api/auth/signup', json={'username': 'leaky_owner', 'password': 'A long unique demo passphrase 2026!', 'email': 'leaky@example.com'})
    c.post('/api/account/email/verify', json={'code': code_from(outbox, 'leaky@example.com')})
    c.post('/api/auth/logout', json={})
    c.post('/api/auth/reset/request', json={'email': 'leaky@example.com'})
    good = code_from(outbox, 'leaky@example.com')
    wrong = '111111' if good != '111111' else '222222'
    guess = {'email': 'leaky@example.com', 'code': wrong, 'new_password': 'leaky_owner'}
    assert c.post('/api/auth/reset/confirm', json=guess).status_code == 401  # same answer as for an unregistered address
    assert c.post('/api/auth/reset/confirm', json={**guess, 'email': 'nobody@example.com'}).status_code == 401
    assert c.post('/api/auth/reset/confirm', json={**guess, 'code': good}).status_code == 422  # only the code holder learns it
    assert c.post('/api/auth/reset/confirm', json={**guess, 'code': good, 'new_password': 'amber orchard 4417 lighthouse'}).status_code == 200
