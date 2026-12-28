"""The cash gap page: the need, every way to close it, and an accept that writes follow-ups and moves nothing."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pytest
from pydantic import ValidationError

from api.app.accounts import today_bd
from api.app.services import capital
from api.app.services.finance import validated
from api.tests.test_accounts import signup, world  # noqa: F401
from api.tests.test_finsphere import bill, books, cash, day, load, shop, trade  # noqa: F401
from api.tests.test_manual_inputs import record
from api.tests.test_receivables import issue

TODAY = today_bd()
SEEN = dict(days_recorded=200, days_needed=35, horizons=[])


def owed(identity, amount, due, expected=None, status='on_time', overdue=0):
    return dict(receivable_id=identity, customer_id='c-' + identity, due_on=day(due), expected_on=day(due if expected is None else expected),
                amount_minor=amount, status=status, overdue_days=overdue)


def quote(identity='q1', **kw):
    return dict(quote_id=identity, lender_name='A bank', product_type='term_loan', currency='BDT', principal_minor=40_000_000, upfront_fee_minor=100_000,
                rate_type='annual_reducing', rate_bps=1300, repayment='equal_installments', installments=12, term_days=360, quote_source='letter of today',
                quoted_on=day(0)) | kw


def ask(items=(), events=(), invoices=(), opening=0, reserve=0, usual=SEEN, **request):
    ds = validated(books(invoices, events, opening))
    return capital.assess(ds, reserve, list(items), capital.CapitalRequest.model_validate(request), usual)


def wage(amount=36_000_000, on=10):
    return cash('wage', amount, on, status='scheduled')


def test_a_gap_of_three_lakh_sixty_thousand_is_closed_by_money_already_owed():
    seen = ask([owed('late-payer', 50_000_000, 20)], [wage()])
    assert (seen['status'], seen['gap_minor'], seen['first_breach_on']) == ('READY', 36_000_000, day(10))
    first = seen['options'][0]
    assert (first['type'], first['expected_effect_minor'], first['residual_gap_minor']) == ('EARLY_COLLECTION', 36_000_000, 0)
    assert first['actions'][0]['amount_minor'] == 36_000_000 and first['actions'][0]['collect_by'] == day(10)
    assert seen['steps'] == [dict(id='early-collection', residual_gap_minor=0)] and seen['needed_from_lender_minor'] == 0
    assert all(o['requires_human_confirmation'] for o in seen['options'])


def test_three_views_of_the_same_bills_and_a_customer_who_may_never_pay():
    items = [owed('good', 10_000_000, 5), owed('slow', 20_000_000, 5, 15, 'usually_late'), owed('lost', 9_000_000, -60, 1, 'doubtful', 60)]
    seen = {s['kind']: s for s in ask(items, [wage(30_000_000)])['scenarios']}
    assert [seen[k]['peak_gap_minor'] for k in ('ON_TIME', 'REALISTIC', 'STRESS')] == [0, 20_000_000, 20_000_000]
    assert seen['REALISTIC']['first_breach_on'] == day(10) and 'wage' in seen['REALISTIC']['supporting_record_ids']
    assert ask([owed('part', 6_000_000, 20)], [wage()])['options'][0]['residual_gap_minor'] == 30_000_000


def test_the_reserve_counts_and_two_bills_are_one_need():
    two = [bill('a', 'one-shop', 5_000_000, -3) | {'due_on': day(4)}, bill('b', 'two-shop', 7_000_000, -3) | {'due_on': day(9)}]
    assert ask(invoices=two, opening=10_000_000)['gap_minor'] == 2_000_000
    more = ask(invoices=two, opening=10_000_000, reserve=6_000_000)
    assert (more['gap_minor'], more['first_breach_on']) == (8_000_000, day(4)) and [u['source_id'] for u in more['upcoming']] == ['a', 'b']


def test_without_a_gap_no_loan_is_pushed_and_little_history_is_said_aloud():
    calm = ask([owed('good', 10_000_000, 5)], opening=90_000_000, quotes=[quote()])
    assert calm['status'] == 'NO_NEED' and calm['steps'] == [] and calm['options'][0]['needed'] is False
    assert 'NO_GAP_FOUND' in calm['options'][0]['risk_notes']
    new = SEEN | dict(days_recorded=9)
    assert ask(opening=90_000_000, usual=new)['status'] == 'LIMITED_DATA' and ask(usual=None)['status'] == 'LIMITED_DATA'
    assert ask(events=[wage()], usual=new)['status'] == 'READY'  # a bill that cannot be paid is a fact, however new the books


def test_waiting_helps_only_where_the_owner_says_so_and_an_unknown_cost_is_not_free():
    seen = ask(events=[wage()], waits=[dict(source_id='wage', pay_on=day(20))])
    later = seen['options'][0]
    assert later['type'] == 'RESCHEDULE_PAYMENT' and later['cost_minor'] is None and 'COST_NOT_KNOWN' in later['risk_notes']
    assert later['expected_effect_minor'] == 0 and seen['steps'] == []  # it is still short, only ten days later
    out = ask(events=[wage()], waits=[dict(source_id='wage', pay_on=day(45), cost_minor=50_000)])
    assert (out['options'][0]['cost_minor'], out['options'][0]['residual_gap_minor']) == (50_000, 0) and 'STILL_DUE_AFTER_30_DAYS' in out['options'][0]['risk_notes']
    stock = dict(label='Eid stock', amount_minor=30_000_000, planned_on=day(6))
    assert ask(opening=10_000_000, purchases=[stock])['gap_minor'] == 20_000_000
    wait = ask(opening=10_000_000, purchases=[stock | dict(can_wait_until=day(40))])
    assert wait['gap_minor'] == 20_000_000 and wait['options'][0]['type'] == 'DEFER_STOCK' and wait['gap_after_steps_minor'] == 0


def test_a_loan_is_sized_on_what_is_left_after_the_free_options():
    items = [owed('part', 6_000_000, 20)]
    seen = ask(items, [wage()], quotes=[quote()])
    assert [s['id'] for s in seen['steps']] == ['early-collection'] and 'REPAYMENT_BREACHES_RESERVE' in seen['options'][-1]['risk_notes']  # nothing to repay it from
    orders = [cash(f'order{n}', 8_000_000, 35 + n, 'inflow', 'scheduled') for n in range(9)]  # three can be asked for early, not nine
    seen = ask(events=[wage(), *orders], quotes=[quote(principal_minor=20_000_000), quote('small', principal_minor=5_000_000)])
    assert [s['id'] for s in seen['steps']] == ['early-collection', 'quote:q1'] and seen['needed_from_lender_minor'] == 12_000_000
    small = next(o for o in seen['options'] if o['id'] == 'quote:small')
    assert not small['fits'] and 'DOES_NOT_COVER_SHORTFALL' in small['risk_notes'] and small['cost_minor'] > 0
    covered = ask([owed('late-payer', 50_000_000, 20)], [wage()], quotes=[quote()])
    assert [s['id'] for s in covered['steps']] == ['early-collection'] and 'OTHER_OPTIONS_ALREADY_CLOSE_THE_GAP' in covered['options'][-1]['risk_notes']


@pytest.mark.parametrize('quotes,code', [
    ([quote(currency='USD')], 'QUOTE_CURRENCY_MISMATCH'), ([quote(quoted_on=day(2))], 'QUOTE_DATE_AFTER_SNAPSHOT'),
    ([quote(), quote('again', quote_source='the same letter')], 'SAME_QUOTE_TWICE')])
def test_quotes_that_do_not_belong_are_refused(quotes, code):
    with pytest.raises(capital.Problem, match=code):
        ask(events=[wage()], quotes=quotes)


def test_an_old_quote_is_flagged_and_never_the_suggested_one():
    seen = ask(events=[wage()], quotes=[quote(quoted_on=day(-40))])
    assert seen['steps'] == [] and {'QUOTE_OLDER_THAN_30_DAYS', 'QUOTE_NOT_VERIFIED'} <= set(seen['options'][0]['risk_notes'])
    with pytest.raises(ValidationError):
        capital.CapitalRequest.model_validate(dict(quotes=[quote(upfront_fee_minor=40_000_000)]))


@pytest.mark.parametrize('request_,code', [
    (dict(waits=[dict(source_id='nothing', pay_on=day(20))]), 'PAYMENT_NOT_FOUND'), (dict(waits=[dict(source_id='wage', pay_on=day(9))]), 'NEW_DATE_MUST_BE_LATER'),
    (dict(purchases=[dict(label='x', amount_minor=1, planned_on=day(-1))]), 'PLANNED_DATE_OUT_OF_RANGE')])
def test_changes_that_do_not_fit_the_books_are_refused(request_, code):
    with pytest.raises(capital.Problem, match=code):
        ask(events=[wage()], **request_)


def test_usual_sales_are_shown_beside_the_gap_and_warn_before_borrowing():
    month = dict(days=30, lowest_minor=5_000_000, lowest_on=day(10))
    seen = ask(events=[wage()], usual=SEEN | dict(horizons=[month]), quotes=[quote()])
    assert seen['scenarios'][-1]['peak_gap_minor'] == 0 and seen['usual_sales_may_cover_it']
    assert 'USUAL_SALES_MAY_COVER_IT' in seen['options'][-1]['risk_notes']
    buy = dict(label='machine', amount_minor=9_000_000, planned_on=day(3))
    assert ask(usual=SEEN | dict(horizons=[month]), purchases=[buy])['scenarios'][-1]['peak_gap_minor'] == 4_000_000


def test_accept_writes_follow_ups_once_and_nothing_else(world):  # noqa: F811
    c, _ = world
    signup(c, 'capital_owner')
    _, debt, _ = issue(c, amount=50_000)
    assert record(c, amount_minor=36_000, kind='cash', direction='outflow', status='scheduled', effective_on=str(TODAY + timedelta(days=2)))[0].status_code == 201
    question = dict(purchases=[dict(label='Eid stock', amount_minor=9_000, planned_on=day(2), can_wait_until=day(40))])
    seen = c.post('/api/capital/assess', json=question).json()
    assert seen['gap_minor'] == 45_000 and seen['options'][0]['actions'][0]['name'] == 'মেঘনা'
    before = c.get('/api/workspace').json()
    body = dict(request=question, evidence_snapshot_id=seen['evidence_snapshot_id'], options=['early-collection', 'buy-later'])
    with ThreadPoolExecutor(4) as pool:
        answers = list(pool.map(lambda _: c.post('/api/capital/accept', json=body), range(4)))
    assert {a.status_code for a in answers} == {201} and sum(not a.json()['replayed'] for a in answers) == 1
    tasks = c.get('/api/capital/tasks').json()['tasks']
    assert sorted((t['kind'], t['name']) for t in tasks) == [('buy_later', 'Eid stock'), ('collect_early', 'মেঘনা')]
    after = c.get('/api/workspace').json()
    assert after['snapshot'] == before['snapshot'] and after['events'] == before['events'] and after['next_collection']['amount_minor'] > 0
    assert [t['action']['source_id'] for t in c.get('/api/copilot/tasks').json()['tasks']] == [debt]
    assert after['audit']['events'][-1]['kind'] == 'GAP_PLAN_ACCEPTED' and 'Eid' not in str(after['audit']['events'][-1])
    assert c.post('/api/capital/accept', json=body | dict(options=['early-collection'])).status_code == 409  # already asked for
    assert record(c, amount_minor=1_000)[0].status_code == 201
    assert c.post('/api/capital/accept', json=body | dict(options=['buy-later'])).json()['error']['code'] == 'FORECAST_CHANGED_REQUEST_NEW_PLAN'
    done = next(t for t in tasks if t['kind'] == 'buy_later')
    assert c.post('/api/copilot/tasks/' + done['id'], json=dict(status='done')).status_code == 200
    assert len(c.get('/api/capital/tasks').json()['tasks']) == 1


def test_money_with_no_customer_on_it_is_named_by_the_owners_note(world):  # noqa: F811
    c, _ = world
    signup(c, 'capital_notes')
    later = dict(kind='cash', status='scheduled')
    assert record(c, amount_minor=30_000, direction='outflow', effective_on=day(2), memo='Raw material', **later)[0].status_code == 201
    assert record(c, amount_minor=60_000, direction='inflow', effective_on=day(12), memo='Buyer in Chattogram', **later)[0].status_code == 201
    seen = c.post('/api/capital/assess', json={}).json()
    action = seen['options'][0]['actions'][0]
    assert (action['name'], action['note']) == ('', 'Buyer in Chattogram')
    assert (seen['upcoming'][0]['vendor_id'], seen['upcoming'][0]['note']) == (None, 'Raw material')
    c.post('/api/capital/accept', json=dict(request={}, evidence_snapshot_id=seen['evidence_snapshot_id'], options=['early-collection']))
    task = c.get('/api/capital/tasks').json()['tasks'][0]
    assert (task['name'], task['note']) == ('', 'Buyer in Chattogram')


def test_only_the_owner_of_these_books_may_ask_and_the_feature_can_be_paused(world):  # noqa: F811
    c, _ = world
    signup(c, 'capital_first')
    issue(c, amount=50_000)
    record(c, amount_minor=36_000, kind='cash', direction='outflow', status='scheduled', effective_on=str(TODAY + timedelta(days=2)))
    seen = c.post('/api/capital/assess', json={}).json()
    body = dict(request={}, evidence_snapshot_id=seen['evidence_snapshot_id'], options=['early-collection'])
    c.cookies.clear()
    assert c.post('/api/capital/assess', json={}).status_code == 401
    signup(c, 'capital_second')
    assert c.post('/api/capital/assess', json={}).json()['gap_minor'] == 0
    assert c.post('/api/capital/accept', json=body).status_code == 409 and c.get('/api/capital/tasks').json()['tasks'] == []


def test_the_real_books_route_keeps_history_and_gap_together(shop):  # noqa: F811
    c, _ = shop
    load(c, invoices=[bill('big', 'one-shop', 90_000_000, -3) | {'due_on': day(10)}], events=trade())
    seen = c.post('/api/capital/assess', json=dict(waits=[dict(source_id='big', pay_on=day(60), kind='stock')])).json()
    assert [s['kind'] for s in seen['scenarios']] == ['ON_TIME', 'REALISTIC', 'STRESS', 'USUAL_TRADE']
    assert seen['upcoming'][0]['vendor_id'] == 'one-shop' and seen['options'][0]['actions'][0]['name'] == 'one-shop'
    assert seen['days_recorded'] == 100 and date.fromisoformat(seen['as_of']) == TODAY
