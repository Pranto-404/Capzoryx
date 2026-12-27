"""Usual trade, entries to check, saving and paying abroad: the sums, the rules and who may ask."""
import json
import sqlite3
from datetime import timedelta
from decimal import Decimal

import pytest

from api.app import finsphere, fx
from api.app import security as sec
from api.app.accounts import today_bd
from api.app.services import abroad, names, outlook, plan, watch
from api.app.services.finance import validated
from api.tests.test_accounts import signup, world  # noqa: F401
from api.tests.test_organisations import error


def day(offset):
    return (today_bd() + timedelta(days=offset)).isoformat()


def cash(i, amount, offset, direction='outflow', status='cleared'):
    return dict(source_record_id=i, event_id=i, direction=direction, status=status, effective_on=day(offset), amount_minor=amount, currency='BDT', invoice_id=None)


def bill(i, vendor, amount, offset, number=None):
    return dict(source_record_id=i, invoice_id=i, vendor_id=vendor, invoice_number=number or i, issued_on=day(offset), due_on=day(offset + 60),
                amount_minor=amount, currency='BDT', status='open')


def books(invoices=(), events=(), opening=10_000_000):
    return dict(opening_source_id='open', opening_on=day(-200), as_of=day(0), opening_balance_minor=opening, currency='BDT',
                invoices=list(invoices), events=list(events))


def trade(days=100):
    out = []
    for n in range(days, 0, -1):
        out += [cash(f'in{n}', 300_000 + (n % 7) * 20_000, -n, 'inflow'), cash(f'out{n}', 200_000 + (n % 5) * 10_000, -n)]
    return out


@pytest.fixture
def shop(world):  # noqa: F811
    c, path = world
    signup(c, 'fin_owner')
    return c, path


def load(c, **kw):
    reply = c.post('/api/workspace/import', json=books(**kw))
    assert reply.status_code == 201, reply.text


# ---------- usual trade ----------

def test_one_wrong_zero_does_not_become_next_months_guess():
    plain = [2_000 + n % 5 * 100 for n in range(120)]
    odd = [*plain[:-1], 210_000]
    honest, bent = outlook.guess(outlook.calm(plain), 30), outlook.guess(outlook.calm(odd), 30)
    assert outlook.calm(plain) == plain and outlook.calm([0] * 30 + [9_999]) == [0] * 30 + [9_999]  # too few busy days to call anything odd
    assert honest < bent < honest * 5 / 4 < outlook.guess(odd, 30)
    assert outlook.calm(odd)[:119] == outlook.calm(plain)[:119]  # an odd day changes nothing before it


def test_each_past_guess_uses_only_the_days_before_it():
    series = [100 + n % 7 for n in range(120)]
    before = outlook.walk(series, 7)
    later = outlook.walk([*series[:90], *[10**6] * 30], 7)
    known = [t for t in before if t['origin'] <= 90]
    assert known and [t['ours'] for t in known] == [t['ours'] for t in later if t['origin'] <= 90]


def test_even_trade_is_guessed_exactly_and_no_trade_has_no_error():
    flat = outlook.score(outlook.walk([500] * 100, 7))
    assert flat['error_pct'] == 0 and flat['range_held'] == flat['range_tests'] > 0
    assert outlook.score(outlook.walk([0] * 100, 7))['error_pct'] is None


def test_outlook_needs_five_weeks_then_shows_its_own_past_error(shop):
    c, _ = shop
    assert c.get('/api/cashflow/outlook').json() | {} == c.get('/api/cashflow/outlook').json()
    first = c.get('/api/cashflow/outlook').json()
    assert first['ready'] is False and first['horizons'] == []
    load(c, events=trade())
    seen = c.get('/api/cashflow/outlook').json()
    week, month = seen['horizons']
    assert seen['ready'] and (week['days'], month['days']) == (7, 30)
    assert week['in']['weeks_tested'] > 5 and week['in']['error_pct'] < 5
    assert week['net']['low_minor'] <= week['net']['expected_minor'] <= week['net']['high_minor']
    assert abs(week['in']['expected_minor'] - 7 * 360_000) < 60_000
    assert all(type(v) is int for v in (week['balance_expected_minor'], week['need_minor']))


# ---------- entries to check ----------

def found(ds, **kw):
    return {x['kind']: x for x in watch.look(validated(ds), **kw)}


def test_every_kind_of_trouble_is_named():
    usual = [bill(f'a{n}', 'rahman-logistics', 1_000_000 + n * 10_000, -80 + n) for n in range(10)]
    small = [cash(f'c{n}', 100_000 + n * 1_000, -60 + n) for n in range(20)]
    assert found(books([*usual, bill('d', 'rahman-logistics', 1_000_000, -80, 'A-0')], small)) .keys() == {'DUPLICATE_BILL'}
    assert found(books([*usual, bill('x', 'rаhman-logistics', 900_000, -3)]))['LOOKALIKE_NAME']['facts']['like'] == 'rahman-logistics'  # a Cyrillic а
    assert found(books([*usual, bill('x', 'rahman-logistic', 900_000, -3)])).keys() == {'LOOKALIKE_NAME'}
    split = found(books([*usual, bill('x', 'rahman-logistics', 1_900_000, -3), bill('y', 'rahman-logistics', 1_800_000, -2)]), limit_minor=2_500_000)
    assert split['SPLIT_BILLS']['amount_minor'] == 3_700_000 and split['SPLIT_BILLS']['invoice_ids'] == ['x', 'y']
    assert found(books([*usual, bill('x', 'rahman-logistics', 6_000_000, -3)])).keys() == {'BILL_JUMP'}
    assert found(books([*usual, bill('x', 'quick-solution', 6_000_000, -3)])).keys() == {'NEW_SUPPLIER_BIG'}
    assert found(books([], [*small, cash('z', 5_000_000, -2)])).keys() == {'UNUSUAL_AMOUNT'}
    assert found(books([], [*small, cash('p', 300_000, -2), cash('q', 300_000, -1)]))['PAID_TWICE']['source_ids'] == ['p', 'q']
    assert found(books(usual, small)) == {}


def test_neighbouring_branches_are_not_called_lookalikes():
    assert not watch.lookalike('depot-dhaka-2', 'depot-dhaka-3')
    assert watch.lookalike('Rahman Traders', 'rahman-traders')
    assert watch.lookalike('মেঘনা-ট্রেডার্স', 'মেঘনা ট্রেডার্স') and not watch.lookalike('রহিম-স্টোর', 'করিম-ট্রেডার্স')


def test_the_owners_answers_teach_only_the_rules_that_guess():
    assert [watch.steps(x) for x in ({}, {'fine': 3}, {'fine': 40}, {'fine': 6, 'wrong': 1})] == [0, 1, 3, 1]
    twin = books([bill('a', 'one-shop', 5_000, -5, 'N1'), bill('b', 'one-shop', 5_000, -5, 'N-1')])
    assert 'DUPLICATE_BILL' in found(twin, answers={'DUPLICATE_BILL': {'fine': 50}})


def test_a_held_bill_cannot_be_paid_until_the_owner_lets_it_go(shop):
    c, path = shop
    load(c, invoices=[*[bill(f'a{n}', 'rahman-logistics', 100_000 + n, -80 + n) for n in range(6)], bill('jump', 'rahman-logistics', 900_000, -3)])
    assert c.post('/api/workspace/vendor-permission', json={'vendor_id': 'rahman-logistics', 'enabled': True}).status_code == 200
    case, = c.get('/api/watch').json()['cases']
    assert case['kind'] == 'BILL_JUMP' and case['state'] == 'open'
    assert c.post('/api/watch/' + case['id'], json={'state': 'wrong'}).status_code == 200
    assert error(c.post('/api/proposals', json={'invoice_id': 'jump'})) == (409, 'BILL_ON_HOLD')
    assert c.post('/api/watch/' + case['id'], json={'state': 'fine'}).status_code == 200
    proposal = c.post('/api/proposals', json={'invoice_id': 'jump'})
    assert proposal.status_code == 201, proposal.text
    # Held after the payment was prepared: approving it must fail too.
    assert c.post('/api/watch/' + case['id'], json={'state': 'checking'}).status_code == 200
    p = proposal.json()
    reply = c.post(f"/api/proposals/{p['proposal_id']}/approve", json=dict(proposal_hash=p['action_hash'], decision='approve', solo_confirmed=True))
    assert error(reply) == (409, 'BILL_ON_HOLD')
    assert error(c.post('/api/watch/' + 'f' * 32, json={'state': 'fine'})) == (404, 'FINDING_NOT_FOUND')
    log = [e for e in c.get('/api/workspace').json()['audit']['events'] if e['kind'] == 'ENTRY_CHECKED']
    assert len(log) == 3 and {e['payload']['decision'] for e in log} == {'fine', 'wrong', 'checking'}


# ---------- a savings plan ----------

def ask(**kw):
    return plan.PlanRequest(**{**dict(goal_minor=1_200_000, monthly_minor=100_000, months=12, deposit_bps=0, risky_low_bps=-2000, risky_mid_bps=1000, risky_high_bps=2000), **kw})


def test_growth_is_exact_and_whole():
    assert plan.grow(0, 100_000, 12, [0]) == 1_200_000
    assert plan.grow(1_000_000, 0, 12, [1000]) == 1_100_000          # ten percent for a year
    assert plan.grow(1_000_000, 0, 24, [1000]) == 1_210_000          # and again on the larger sum
    assert plan.grow(0, 100_000, 12, [1200]) == 1_272_000            # each month's money earns half the year on average
    assert plan.grow(1_000_000, 0, 24, [2000, -5000]) == 600_000
    assert plan.real(1_100_000, 12, 1000) == 1_000_000


def test_the_monthly_figure_reaches_the_goal_and_one_paisa_less_does_not():
    for months, rate in ((12, 0), (31, 875), (120, 1130), (24, -1500)):
        need = plan.monthly_needed(10_000_000, 250_000, months, [rate])
        assert plan.grow(250_000, need, months, [rate]) >= 10_000_000 > plan.grow(250_000, need - 1, months, [rate])


def test_risk_is_refused_with_its_reasons_and_the_cushion_and_loan_come_first():
    made = plan.build(ask(loan_rate_bps=2400), expenses_minor=500_000, surplus_minor=50_000, spare_minor=100_000)
    assert [s['step'] for s in made['first']] == ['cushion', 'loan', 'too_much']
    safe, some, more = made['mixes']
    assert safe['not_for_you'] == [] and some['not_for_you'] == ['too_short', 'would_stop']
    assert 'too_short_for_more' in more['not_for_you'] and safe['bad_year_minor'] == 0 > some['bad_year_minor'] > more['bad_year_minor']
    patient = plan.build(ask(months=72, if_it_fell='wait'), expenses_minor=0, surplus_minor=10**7, spare_minor=0)
    assert patient['first'] == [] and patient['mixes'][2]['not_for_you'] == []


def test_past_years_are_the_ones_on_record():
    past = plan.build(ask(months=36), expenses_minor=0, surplus_minor=0, spare_minor=0)['mixes'][2]['past']
    assert [(p['first'], p['last']) for p in past] == [(2020, 2022), (2021, 2023), (2022, 2024), (2023, 2025)]
    assert plan.build(ask(months=84), expenses_minor=0, surplus_minor=0, spare_minor=0)['mixes'][0]['past'] == []


def test_savings_plan_route_and_its_refusals(shop):
    c, _ = shop
    load(c, events=trade(150))
    basis = c.get('/api/plan/basis').json()
    assert basis['full_months'] >= 3 and basis['expenses_minor'] > 0 and len(basis['history']) == 6 and basis['source']
    body = ask().model_dump()
    assert c.post('/api/plan/savings', json=body).json()['paid_in_minor'] == 1_200_000
    assert error(c.post('/api/plan/savings', json={**body, 'risky_low_bps': 1500})) == (422, 'RATES_OUT_OF_ORDER')
    assert c.post('/api/plan/savings', json={**body, 'monthly_minor': 10.5}).status_code == 422


# ---------- paying abroad ----------

def quote(**kw):
    return abroad.Quote(**{**dict(label='Bank', rate='16.80', fee_minor=50_000, fee_bps=10, cut_minor=2_000, days_min=1, days_max=3), **kw})


def test_a_route_costs_what_paper_says():
    # 10,000.00 CNY must land, 20.00 is cut on the way: 10,020.00 x 16.80 = 168,336.00 taka
    row = abroad.price(quote(), 1_000_000, Decimal('16.50'), 100, 100)
    assert row['exchanged_minor'] == 16_833_600 and row['fees_minor'] == 50_000 + 16_834
    assert row['total_minor'] == 16_900_434 and row['extra_minor'] == 16_900_434 - 16_500_000
    assert row['fees_minor'] + row['cut_home_minor'] + row['rate_margin_minor'] == row['extra_minor']
    assert abroad.price(quote(), 1_000_000, None, 100, 100)['extra_minor'] is None
    yen = abroad.price(quote(rate='0.80', fee_minor=0, fee_bps=0, cut_minor=0), 10_000, None, 100, 1)  # yen has no smaller unit
    assert yen['total_minor'] == 800_000


def test_a_free_transfer_with_a_poor_rate_loses():
    req = abroad.AbroadRequest(payee='Shenzhen Bright Textile', country='CN', currency='CNY', arrive_minor=1_000_000, pay_on=day(1), needed_by=day(5),
                               quotes=[quote(label='Free app', rate='17.60', fee_minor=0, fee_bps=0, cut_minor=0), quote(), quote(label='Slow', rate='16.0', days_max=20)])
    out = abroad.compare(req, mid=Decimal('16.50'), home_scale=100, foreign_scale=100, room=lambda d, a: (1, True, None))
    assert [r['label'] for r in out['routes']] == ['Bank', 'Free app', 'Slow'] and out['best'] == 'Bank' and out['routes'][2]['on_time'] is False
    broke = abroad.compare(req, mid=None, home_scale=100, foreign_scale=100, room=lambda d, a: (-1, False, day(2)))
    assert broke['best'] is None and broke['saved_minor'] is None


def test_names_close_to_the_un_list_stop_and_ordinary_ones_pass():
    listed = names.book()
    assert listed['entries'] > 900 and names.check(listed['rows'][0][3])['matches'][0]['reference'] == listed['rows'][0][0]
    for name in ('badege eric', 'Eric Badgee', 'ERIC BADEG'):
        assert names.check(name)['matches'], name
    for name in ('Mohammad Abdur Rahman', 'Md Rahim Uddin', 'Shenzhen Bright Textile Co Ltd', 'Ali'):
        assert not names.check(name)['matches'], name
    assert names.check('রহিম স্টোর')['readable'] is False


BODY = dict(payee='Shenzhen Bright Textile', country='CN', currency='CNY', arrive_minor=100_000, purpose='goods', papers=['contract'],
            quotes=[dict(label='Bank', rate='16.80', fee_minor=50_000, days_min=1, days_max=3), dict(label='Card', rate='17.40', days_min=0, days_max=1)])


@pytest.fixture
def rates(monkeypatch):
    table = {'USD': Decimal(1), 'CNY': Decimal('7.2'), 'BDT': Decimal('118.8')}
    monkeypatch.setattr(fx, 'load_rates', lambda: (table, 'Test rates', '2026-12-28T00:00:00+00:00', False))


def test_compare_save_and_settle(shop, rates):
    c, path = shop
    load(c)
    body = {**BODY, 'pay_on': day(2)}
    seen = c.post('/api/abroad/compare', json=body)
    assert seen.status_code == 200, seen.text
    seen = seen.json()
    assert seen['best'] == 'Bank' and Decimal(seen['rate']['value']) == Decimal('16.5') and seen['screen']['state'] == 'papers'
    assert seen['routes'][0]['total_minor'] == 1_730_000 and seen['routes'][0]['lowest_minor'] == 10_000_000 - 1_730_000
    made = c.post('/api/abroad/payments', json={**body, 'route': 'Bank'})
    assert made.status_code == 201, made.text
    saved, = c.get('/api/abroad/payments').json()['payments']
    assert saved['payee'] == BODY['payee'] and saved['done'] is None
    url = f"/api/abroad/payments/{made.json()['id']}/done"
    assert c.post(url, json=dict(paid_minor=1_735_000, arrived_minor=99_000)).json() | {} == dict(
        paid_minor=1_735_000, arrived_minor=99_000, paid_gap_minor=5_000, arrived_gap_minor=-1_000, matches=False, simulation_only=True)
    assert error(c.post(url, json=dict(paid_minor=1, arrived_minor=1))) == (409, 'ABROAD_PAYMENT_ALREADY_CLOSED')
    with sqlite3.connect(path) as db:
        dump = str(db.execute('SELECT * FROM abroad_payments').fetchall()) + str(db.execute('SELECT * FROM audit_events').fetchall())
    assert 'Shenzhen Bright' not in dump
    assert c.get('/api/workspace').json()['snapshot']['balance_minor'] == 10_000_000  # nothing was paid


def test_a_listed_name_or_country_needs_a_person(shop, rates):
    c, _ = shop
    load(c)
    body = {**BODY, 'pay_on': day(2), 'payee': 'Eric Badege', 'route': 'Bank'}
    assert error(c.post('/api/abroad/payments', json=body)) == (409, 'PERSON_MUST_CHECK_FIRST')
    assert error(c.post('/api/abroad/payments', json={**body, 'payee': 'Honest Trading', 'country': 'IR'})) == (409, 'PERSON_MUST_CHECK_FIRST')
    assert c.post('/api/abroad/payments', json={**body, 'checked_by_person': True}).status_code == 201


def test_without_rates_the_routes_are_still_compared(shop, monkeypatch):
    c, _ = shop
    load(c)
    monkeypatch.setattr(fx, 'load_rates', lambda: sec.fail(503, 'FX_UNAVAILABLE'))
    seen = c.post('/api/abroad/compare', json={**BODY, 'pay_on': day(2)}).json()
    assert seen['rate'] is None and seen['best'] == 'Bank' and seen['routes'][0]['extra_minor'] is None
    assert error(c.post('/api/abroad/compare', json={**BODY, 'pay_on': day(45)})) == (422, 'PAY_DAY_WITHIN_30_DAYS')
    assert error(c.post('/api/abroad/compare', json={**BODY, 'pay_on': day(2), 'quotes': [BODY['quotes'][0]] * 2})) == (422, 'ROUTE_NAMES_MUST_DIFFER')


def test_only_the_owner_may_ask_and_clearing_the_shop_removes_the_names(shop, rates):
    c, path = shop
    load(c)
    assert c.post('/api/abroad/payments', json={**BODY, 'pay_on': day(2), 'route': 'Bank'}).status_code == 201
    me = c.get('/api/session').json()
    with sqlite3.connect(path) as db:
        db.execute("UPDATE security_users SET role='viewer' WHERE user_id=?", (me['user_id'],))
    for method, url, body in (('GET', 'watch', None), ('GET', 'cashflow/outlook', None), ('GET', 'plan/basis', None), ('GET', 'abroad/payments', None),
                              ('GET', 'workspace/credit-view', None), ('POST', 'abroad/compare', {**BODY, 'pay_on': day(2)}), ('POST', 'plan/savings', ask().model_dump())):
        assert c.request(method, '/api/' + url, json=body).status_code == 403, url
    with sqlite3.connect(path) as db:
        db.execute("UPDATE security_users SET role='owner' WHERE user_id=?", (me['user_id'],))
        finsphere.erase(db, me['business_id'])
        assert db.execute('SELECT COUNT(*) FROM abroad_payments').fetchone()[0] == 0


# ---------- how a lender would read it ----------

def test_the_owner_sees_what_would_change_the_answer(shop):
    c, _ = shop
    seen = c.get('/api/workspace/credit-view').json()
    assert seen['band'] == 'N' and {'check': 'history', 'need_months': 3} in seen['to_improve']
    load(c, events=trade(150), invoices=[bill('late', 'one-shop', 9_000_000, -100, 'L1') | {'due_on': day(-30)}])
    seen = c.get('/api/workspace/credit-view').json()
    late = next(x for x in seen['to_improve'] if x['check'] == 'bills_paid_on_time')
    assert late['need_minor'] == 9_000_000 - int(.10 * seen['average_monthly_expenses_minor'])
    assert json.dumps(seen).count('one-shop') == 0
