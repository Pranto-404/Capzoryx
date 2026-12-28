"""Usual trade, entries to check, saving and paying abroad: the sums, the rules and who may ask."""
import json
import random
import sqlite3
import time
from datetime import date, timedelta
from decimal import Decimal

import pytest

from api.app import finsphere, fx
from api.app import security as sec
from api.app.accounts import today_bd
from api.app.services import abroad, names, outlook, plan, watch
from api.app.services.credit import obligations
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
    assert all(type(v) is int for v in (week['lowest_minor'], week['need_minor'], week['due_minor']))


def test_the_need_counts_bills_already_written_down_once():
    owed = bill('big', 'one-shop', 30_000_000, -3) | {'due_on': day(10)}
    calm = outlook.outlook(validated(books(events=trade())), today_bd() - timedelta(days=100), 10_000_000, 0)['horizons'][1]
    short = outlook.outlook(validated(books([owed], trade())), today_bd() - timedelta(days=100), 10_000_000, 0)['horizons'][1]
    assert calm['need_minor'] == 0 and calm['due_minor'] == 0 and calm['lowest_on'] == day(0)
    assert short['lowest_on'] == day(10) and short['due_minor'] == 30_000_000
    assert 30_000_000 - 10_000_000 - 10 * 160_000 <= short['need_minor'] <= 30_000_000 - 10_000_000 - 10 * 100_000
    # A shop that pays such bills every week must not be charged for them twice.
    weekly = [cash(f'w{n}', 700_000, -n) | {'invoice_id': f'p{n}'} for n in range(7, 99, 7)]
    paid = [bill(f'p{n}', 'one-shop', 700_000, -n - 5) | {'status': 'paid'} for n in range(7, 99, 7)]
    due = [bill(f'd{n}', 'one-shop', 700_000, -1) | {'due_on': day(n)} for n in (3, 10, 17, 24)]
    made = [outlook.outlook(validated(books([*paid, *more], [*trade(), *weekly])), today_bd() - timedelta(days=100), 10_000_000, 0)['horizons'][1] for more in ((), due)]
    assert abs(made[0]['lowest_minor'] - made[1]['lowest_minor']) <= 700_000 and made[1]['due_minor'] == 2_800_000


def test_the_need_counts_money_already_written_down_to_arrive():
    owed = bill('big', 'one-shop', 30_000_000, -3) | {'due_on': day(10)}
    start = today_bd() - timedelta(days=100)
    need = lambda offset, amount: outlook.outlook(validated(books([owed], [*trade(), cash('sure', amount, offset, 'inflow', 'scheduled')])), start, 10_000_000, 0)['horizons'][1]  # noqa: E731
    alone = outlook.outlook(validated(books([owed], trade())), start, 10_000_000, 0)['horizons'][1]
    # Money due before the bill helps, money due after it does not, and a sum below usual sales is already in them.
    assert need(5, 40_000_000)['need_minor'] == 0
    assert need(20, 40_000_000)['need_minor'] == alone['need_minor'] > 0
    assert need(5, 1_000_000)['need_minor'] == alone['need_minor']


def test_one_entry_with_a_wrong_year_does_not_make_the_guess_look_certain():
    start = today_bd() - timedelta(days=100)
    good = outlook.outlook(validated(books(events=trade())), start, 10_000_000, 0)
    old = books(events=[*trade(), cash('typo', 5_000, -3650)]) | {'opening_on': day(-3700)}
    odd = outlook.outlook(validated(old), today_bd() - timedelta(days=3700), 10_000_000, 0)
    assert odd['horizons'] == good['horizons'] and odd['days_recorded'] == good['days_recorded']
    stopped = books(events=[cash(f's{n}', 5_000, -n) for n in range(40, 120)])
    assert outlook.outlook(validated(stopped), today_bd() - timedelta(days=120), 0, 0)['ready'] is False


def seen_in(days=100, **kw):
    return outlook.outlook(validated(books(events=trade(days), **kw)), today_bd() - timedelta(days=days), 10_000_000, 0)


def test_next_month_waits_for_thirteen_weeks_and_what_is_written_down_never_waits():
    owed = [bill('big', 'one-shop', 30_000_000, -3) | {'due_on': day(10)}]
    new = outlook.outlook(validated(books(owed, trade(10))), today_bd() - timedelta(days=10), 10_000_000, 0)
    assert not new['ready'] and [w['days_needed'] for w in new['waiting']] == [35, 93]
    assert [(c['days'], c['need_minor']) for c in new['confirmed']] == [(7, 0), (30, 20_000_000)]
    some = seen_in(60)
    assert some['ready'] and [h['days'] for h in some['horizons']] == [7] and some['waiting'] == [dict(days=30, days_needed=93)]
    assert [h['days'] for h in seen_in(93)['horizons']] == [7, 30] and [h['days'] for h in seen_in(92)['horizons']] == [7]


def test_another_method_is_used_only_after_it_has_been_clearly_better():
    grown = [round(100_000 * 1.02 ** n) for n in range(200)]
    tests = outlook.walk(grown, 7)
    assert {t['method'] for t in tests[:10]} == {'blend'} and tests[-1]['method'] == 'repeat'
    assert outlook.score(tests, 7)['error_pct'] < outlook.score(tests, 7)['baselines']['average']
    # The choice for a week is made before that week: changing later days changes no earlier choice.
    bent = outlook.walk([*grown[:150], *[1] * 50], 7)
    assert [t['method'] for t in tests if t['origin'] <= 150] == [t['method'] for t in bent if t['origin'] <= 150]
    assert {t['method'] for t in outlook.walk([500] * 200, 7)} == {'blend'}


def test_the_three_figures_add_up_and_a_range_that_failed_is_not_called_checked():
    for h in seen_in()['horizons']:
        assert abs(h['in']['expected_minor'] - h['out']['expected_minor'] - h['net']['expected_minor']) <= 1
    tests = [dict(ours=100, actual=100, average=100, repeat=100, spread=5, held=n % 2 == 0) for n in range(12)]
    assert outlook.score(tests, 7)['range_checked'] is False
    assert outlook.score([t | {'held': True} for t in tests], 7)['range_checked'] is True
    assert outlook.score([t | {'held': True} for t in tests[:3]], 7)['range_checked'] is False


def test_days_without_records_are_counted_and_a_weekly_day_off_is_not_called_missing():
    off, lost = today_bd() - timedelta(days=7), {20, 25, 26}
    kept = [e for e in trade() if (off - date.fromisoformat(e['effective_on'])).days % 7 and (today_bd() - date.fromisoformat(e['effective_on'])).days not in lost]
    said = outlook.outlook(validated(books(events=kept)), today_bd() - timedelta(days=100), 0, 0)['records']
    assert (said['blank_days'], said['closed_days']) == (3, 14) and said['days_since_last'] == 0
    big = outlook.outlook(validated(books(events=[*trade(), cash('machine', 90_000_000, -5)])), today_bd() - timedelta(days=100), 0, 0)['records']
    assert big['large_days'] == 1 and big['blank_days'] == 0
    # A late receipt changes what is written down, not the usual trade.
    late = lambda n: outlook.outlook(validated(books(events=[*trade(), cash('late', 5_000_000, n, 'inflow', 'scheduled')])), today_bd() - timedelta(days=100), 0, 0)['horizons'][0]['in']  # noqa: E731
    assert late(2) == late(20)


def test_the_published_forecast_report_belongs_to_this_data_and_code():
    import json
    from pathlib import Path
    from evals import forecast
    kept = json.loads((Path(forecast.__file__).parent / 'results' / 'finsphere_forecast.json').read_text(encoding='utf-8'))
    assert kept['dataset']['made_up_sha256'] == forecast.fingerprint(forecast.holdout(kept['dataset']['seed']))
    assert kept['dataset']['real_sha256'] == forecast.fingerprint(forecast.real()) and kept['real']['clean_holdout'] is False
    assert kept['real']['7'] == outlook.score(outlook.walk(forecast.real(), 7), 7)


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


def test_a_hold_can_always_be_released_even_when_the_rule_no_longer_flags_it(shop):
    c, _ = shop
    load(c, invoices=[*[bill(f'a{n}', 'rahman-logistics', 100_000 + n, -80 + n) for n in range(6)], bill('x', 'rahman-logistics', 1_900_000, -3), bill('y', 'rahman-logistics', 1_800_000, -2)])
    c.post('/api/workspace/vendor-permission', json={'vendor_id': 'rahman-logistics', 'enabled': True})
    limit = lambda n: c.post('/api/workspace/limits', json=dict(reserve_minor=0, payment_limit_minor=n))  # noqa: E731
    assert limit(2_500_000).status_code == 200, limit(2_500_000).text
    case = next(x for x in c.get('/api/watch').json()['cases'] if x['kind'] == 'SPLIT_BILLS')
    c.post('/api/watch/' + case['id'], json={'state': 'checking'})
    assert limit(5_000_000).status_code == 200
    kept = next(x for x in c.get('/api/watch').json()['cases'] if x['id'] == case['id'])
    assert kept['kept'] and kept['state'] == 'checking' and kept['amount_minor'] == 3_700_000
    assert error(c.post('/api/proposals', json={'invoice_id': 'x'})) == (409, 'BILL_ON_HOLD')
    assert c.post('/api/watch/' + case['id'], json={'state': 'fine'}).status_code == 200
    assert c.post('/api/proposals', json={'invoice_id': 'x'}).status_code == 201


def test_a_copied_name_holds_every_bill_and_two_real_bills_can_be_let_go(shop):
    c, _ = shop
    load(c, invoices=[*[bill(f'a{n}', 'rahman-logistics', 100_000 + n, -80 + n) for n in range(6)],
                      bill('f1', 'rahman-logistic', 90_000, -5), bill('n1', 'one-shop', 50_000, -4, 'INV-1001'), bill('n2', 'one-shop', 50_000, -4, 'INV-1002')])
    for vendor in ('rahman-logistic', 'one-shop'):
        c.post('/api/workspace/vendor-permission', json={'vendor_id': vendor, 'enabled': True})
    seen = {x['kind']: x for x in c.get('/api/watch').json()['cases']}
    c.post('/api/watch/' + seen['LOOKALIKE_NAME']['id'], json={'state': 'wrong'})
    assert error(c.post('/api/proposals', json={'invoice_id': 'f1'})) == (409, 'BILL_ON_HOLD')
    assert error(c.post('/api/proposals', json={'invoice_id': 'n1'})) == (409, 'DUPLICATE_INVOICE_BLOCKED')
    c.post('/api/watch/' + seen['DUPLICATE_BILL']['id'], json={'state': 'fine'})
    assert c.post('/api/proposals', json={'invoice_id': 'n1'}).status_code == 201
    later = found(books([bill('a', 'rahman-logistics', 9_000, -9), bill('f1', 'rahman-logistic', 90_000, -5), bill('f2', 'rahman-logistic', 80_000, -1)]))
    assert later['LOOKALIKE_NAME']['invoice_ids'] == ['f1', 'f2']


def test_a_shop_without_a_full_month_is_not_told_that_it_earns_nothing(shop):
    c, _ = shop
    load(c, events=trade(3))
    made = c.post('/api/plan/savings', json=ask().model_dump()).json()
    assert made['full_months'] == 0 and 'too_much' not in [x['step'] for x in made['first']]


def test_the_very_same_bill_twice_is_one_debt_for_a_lender():
    twice = [bill('a', 'one-shop', 35_000, -90, 'DP-1182'), bill('b', 'one-shop', 35_000, -90, 'DP 1182'), bill('c', 'one-shop', 20_000, -90, 'DP-9')]
    owed = obligations(validated(books(twice)), [])
    assert (owed['open_bills_count'], owed['overdue_bills_minor']) == (2, 55_000)


def test_a_thousand_suppliers_are_checked_quickly():
    rng = random.Random(7)
    many = [bill(f'b{n}', '-'.join(''.join(rng.choices('abdehiklmnorstu', k=6)) for _ in range(2)), 100_000 + n, -60 + n % 50) for n in range(1000)]
    ds, began = validated(books(many)), time.perf_counter()
    watch.look(ds)
    assert time.perf_counter() - began < 4  # the most suppliers the books can hold; it took 7 s before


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
    upside = req.model_copy(update=dict(quotes=[*req.quotes, quote(label='Typed upside down', rate='0.06')]))
    out = abroad.compare(upside, mid=Decimal('16.50'), home_scale=100, foreign_scale=100, room=lambda d, a: (1, True, None))
    assert out['best'] == 'Bank' and out['routes'][-1]['odd_rate'] and not out['routes'][0]['odd_rate']
    broke = abroad.compare(req, mid=None, home_scale=100, foreign_scale=100, room=lambda d, a: (-1, False, day(2)))
    assert broke['best'] is None and broke['saved_minor'] is None


def test_names_close_to_the_un_list_stop_and_ordinary_ones_pass():
    listed = names.book()
    assert listed['entries'] > 900 and names.check(listed['rows'][0][3])['matches'][0]['reference'] == listed['rows'][0][0]
    for name in ('badege eric', 'Eric Badgee', 'ERIC BADEG', 'Еric Badege', 'Eriс Bаdege', 'Er1c Badege', 'Er\u200bic Badege'):
        assert names.check(name)['matches'], name
    for name in ('Mohammad Abdur Rahman', 'Md Rahim Uddin', 'Shenzhen Bright Textile Co Ltd', 'Ali'):
        assert not names.check(name)['matches'], name
    for name in ('রহিম স্টোর', 'Эрик Бадеге Ltd', '深圳光明纺织 Co., Ltd', '12345', 'Trading Co Ltd'):
        assert names.check(name)['readable'] is False, name
    assert names.check('Łukasz Kowalski')['readable'] and names.words('Łukasz Đorđe') == ['LUKASZ', 'DORDE']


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


def test_kept_plans_count_and_books_with_an_old_date_still_work(shop, rates):
    c, _ = shop
    load(c, opening=2_500_000)
    body = {**BODY, 'pay_on': day(2)}
    assert c.post('/api/abroad/payments', json={**body, 'route': 'Bank'}).status_code == 201
    seen = c.post('/api/abroad/compare', json=body).json()
    assert seen['best'] is None and (seen['kept_count'], seen['kept_minor']) == (1, 1_730_000)
    assert seen['routes'][0]['lowest_minor'] == 2_500_000 - 2 * 1_730_000


def test_paying_abroad_from_books_last_dated_a_month_ago(shop, rates):
    c, _ = shop
    assert c.post('/api/workspace/import', json=books() | {'as_of': day(-40)}).status_code == 201
    seen = c.post('/api/abroad/compare', json={**BODY, 'pay_on': day(28)})
    assert seen.status_code == 200 and seen.json()['best'] == 'Bank', seen.text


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
