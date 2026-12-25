"""Counter, home money, goal boxes, stock and the month story. Made-up figures only."""
import sqlite3
import uuid
from datetime import timedelta

from api.app.accounts import today_bd
from api.tests.test_accounts import signup, world  # noqa: F401
from api.tests.test_workspaces_sharing import second_person

BASE = '/api/shop'


def post(c, path, **body):
    return c.post(BASE + path, json={'request_id': str(uuid.uuid4()), **body})


def made(response):
    assert response.status_code == 201, response.text
    return response.json()['id']


def code(response):
    return response.json()['error']['code']


def balance(c):
    return c.get('/api/workspace').json()['snapshot']['balance_minor']


def age_stock(path, days):
    """Pretend earlier stock moves happened some days ago."""
    with sqlite3.connect(path) as db:
        db.execute('UPDATE shop_stock_moves SET moved_on=?', (str(today_bd() - timedelta(days=days)),))


def test_counter_sale_and_home_money_are_real_entries_kept_apart(world):  # noqa: F811
    c, _ = world
    signup(c, 'counter_owner')
    same = {'request_id': str(uuid.uuid4()), 'amount_minor': 500_000, 'payer': 'Karim'}
    assert c.post(BASE + '/sales', json=same).status_code == 201
    assert c.post(BASE + '/sales', json=same).json()['replayed']  # a repeated tap is not a second sale
    assert balance(c) == 500_000
    assert code(post(c, '/home', amount_minor=600_000)) == 'NOT_ENOUGH_FREE_CASH'
    made(post(c, '/home', amount_minor=100_000))
    c.post(BASE + '/home-limit', json={'home_limit_minor': 150_000}).raise_for_status()
    shop = c.get(BASE).json()
    assert shop['counter']['total_minor'] == 500_000 and shop['counter']['entries'][0]['note'] == 'Karim'
    assert shop['home']['taken_minor'] == 100_000 and shop['home']['limit_minor'] == 150_000
    assert balance(c) == 400_000 and shop['money']['cash_minor'] == 400_000
    story = c.get(BASE + '/story').json()
    assert story['came_in_minor'] == 500_000 and story['spent_minor'] == 0 and story['home_minor'] == 100_000
    assert story['kept_minor'] == 500_000 and story['best'] is None and story['bills_paid'] == 0

    # A mistake is undone in the same signed way as any other entry, and the counter follows.
    entry = shop['home']['entries'][0]
    me = c.get('/api/session').json()
    c.post('/api/workspace/cash-corrections', json=dict(request_id=str(uuid.uuid4()), expected_business_id=me['business_id'], expected_user_id=me['user_id'],
           original_id=entry['id'], previous_source_id=entry['source_id'], confirmed=True, replacement=None)).raise_for_status()
    assert c.get(BASE).json()['home']['taken_minor'] == 0 and balance(c) == 500_000


def test_goal_boxes_set_money_aside_without_touching_the_books(world):  # noqa: F811
    c, _ = world
    signup(c, 'goal_owner')
    goal = made(post(c, '/goals', name='Eid stock', target_minor=1_000_000, weekly_minor=250_000))
    assert code(post(c, f'/goals/{goal}/move', amount_minor=100_000)) == 'NOT_ENOUGH_FREE_CASH'
    made(post(c, '/sales', amount_minor=900_000))
    made(post(c, f'/goals/{goal}/move', amount_minor=500_000))
    shop = c.get(BASE).json()
    box = shop['goals'][0]
    assert box['name'] == 'Eid stock' and box['saved_minor'] == 500_000
    assert box['full_on'] == str(today_bd() + timedelta(days=14))  # two weekly amounts left
    assert shop['money']['set_aside_minor'] == 500_000 and shop['money']['free_minor'] == 400_000 and balance(c) == 900_000
    assert code(post(c, f'/goals/{goal}/move', amount_minor=600_000)) == 'GOAL_WOULD_OVERFILL'
    assert code(post(c, f'/goals/{goal}/move', amount_minor=600_000, take_out=True)) == 'GOAL_HAS_LESS'
    made(post(c, f'/goals/{goal}/move', amount_minor=200_000, take_out=True))
    assert c.post(f'{BASE}/goals/{goal}/close', json={}).json()['released_minor'] == 300_000
    shop = c.get(BASE).json()
    assert shop['goals'] == [] and shop['money']['free_minor'] == 900_000
    assert code(post(c, f'/goals/{goal}/move', amount_minor=100)) == 'GOAL_NOT_FOUND'


def test_stock_days_left_use_the_shops_own_pace_and_refill_is_checked_on_the_forecast(world):  # noqa: F811
    c, path = world
    signup(c, 'stock_owner')
    for asked, told in (('how much stock do I have?', 'Your Stock page is empty'), ('amar stock koto ache?', 'Stock page-e ekhono kichu nei'), ('আমার কত স্টক আছে?', 'স্টক পেজে এখনো কিছু নেই')):
        assert told in c.post('/api/chat/message', json={'text': asked}).json()['text']
    item = made(post(c, '/items', name='Cotton', unit='m', full_milli=100_000, left_milli=100_000, cost_minor=10_000, price_minor=15_000, per_day_milli=5_000))
    row = c.get(BASE).json()['items'][0]
    assert row['name'] == 'Cotton' and row['days_left'] == 20 and not row['measured']
    made(post(c, f'/items/{item}/sell', quantity_milli=40_000, amount_minor=600_000))
    assert balance(c) == 600_000 and code(post(c, f'/items/{item}/sell', quantity_milli=60_001)) == 'NOT_ENOUGH_STOCK'
    for asked, told in (('how much stock do I have?', 'Cotton: 60 m'), ('স্টকে কত মাল আছে?', 'Cotton: ৬০ m')):
        assert told in c.post('/api/chat/message', json={'text': asked}).json()['text']
    age_stock(path, 9)
    row = c.get(BASE).json()['items'][0]
    assert row['measured'] and row['pace_milli'] == 4_000 and row['days_left'] == 15  # 40 m in ten days

    check = c.get(f'{BASE}/items/{item}/refill').json()
    assert check['quantity_milli'] == 40_000 and check['bill_minor'] == 400_000 and check['lowest_minor'] == 200_000 and check['fine']
    assert not c.get(f'{BASE}/items/{item}/refill?quantity_milli=70000').json()['fine']
    due = str(today_bd() + timedelta(days=7))
    made(post(c, f'/items/{item}/refill', quantity_milli=40_000, due_on=due))
    assert code(post(c, f'/items/{item}/refill', quantity_milli=40_000, due_on=due)) == 'REFILL_ALREADY_PLANNED'
    planned = [e for e in c.get('/api/workspace').json()['events'] if e['status'] == 'scheduled']
    assert [(e['amount_minor'], e['effective_on'], e['direction']) for e in planned] == [(400_000, due, 'outflow')]
    shop = c.get(BASE).json()
    assert shop['items'][0]['order']['due_on'] == due and shop['money']['lowest_minor'] == 200_000
    made(post(c, f'/items/{item}/arrive', quantity_milli=40_000))
    row = c.get(BASE).json()['items'][0]
    assert row['left_milli'] == 100_000 and row['order'] is None
    made(post(c, f'/items/{item}/count', left_milli=97_500))  # the shelf was counted: 97.5 m
    assert c.get(BASE).json()['items'][0]['left_milli'] == 97_500
    assert code(post(c, f'/items/{item}/refill', quantity_milli=1_000, due_on=str(today_bd()))) == 'REFILL_DATE_OUT_OF_RANGE'
    c.post(f'{BASE}/items/{item}/remove', json={}).raise_for_status()
    assert c.get(BASE).json()['items'] == []


def test_the_month_names_the_best_seller(world):  # noqa: F811
    c, _ = world
    signup(c, 'story_owner')
    for name, sold, amount in (('Cotton', 30_000, 300_000), ('Silk', 2_000, 800_000)):
        item = made(post(c, '/items', name=name, unit='m', full_milli=50_000, left_milli=50_000))
        made(post(c, f'/items/{item}/sell', quantity_milli=sold, amount_minor=amount))
    story = c.get(BASE + '/story').json()
    assert story['month'] == str(today_bd())[:7] and not story['finished'] and len(story['bars']) == 6
    assert story['best'] == {'name': 'Silk', 'unit': 'm', 'quantity_milli': 2_000, 'amount_minor': 800_000}
    # Undo the silk sale in the books: its stock is back on the shelf and cotton leads the month.
    sale = next(e for e in c.get(BASE).json()['counter']['entries'] if e['note'] == 'Silk')
    me = c.get('/api/session').json()
    undo = dict(request_id=str(uuid.uuid4()), expected_business_id=me['business_id'], expected_user_id=me['user_id'], original_id=sale['id'],
                previous_source_id=sale['source_id'], confirmed=True, replacement=None)
    before = c.get(BASE + '/story').json()
    c.post('/api/workspace/cash-corrections', json=undo).raise_for_status()
    assert c.get(BASE + '/story').json()['best']['name'] == 'Cotton'
    assert next(x for x in c.get(BASE).json()['items'] if x['name'] == 'Silk')['left_milli'] == 50_000
    story = before
    assert story['bars'][-1]['came_in_minor'] == story['came_in_minor'] == 1_100_000
    assert c.get(BASE + '/story?month=2026-13').status_code == 422


def test_only_the_owner_of_this_workspace_can_open_the_shop(world):  # noqa: F811
    c, path = world
    signup(c, 'shop_one')
    goal = made(post(c, '/goals', name='Secret plan', target_minor=1_000_000))
    item = made(post(c, '/items', name='Secret cloth', unit='m', full_milli=1_000, left_milli=1_000))
    backup = c.get('/api/workspace/export').json()['shop']
    assert backup['goals'][0]['name'] == 'Secret plan' and backup['items'][0]['name'] == 'Secret cloth'
    with sqlite3.connect(path) as db:  # names are sealed at rest and never written to the signed history
        dump = '\n'.join(str(r) for t in ('shop_goals', 'shop_items', 'audit_events') for r in db.execute(f'SELECT * FROM {t}'))
    assert 'Secret' not in dump
    second_person(c, 'shop_two')
    shop = c.get(BASE).json()
    assert shop['goals'] == [] and shop['items'] == []
    assert post(c, f'/goals/{goal}/move', amount_minor=100).status_code == 404
    assert post(c, f'/items/{item}/sell', quantity_milli=100).status_code == 404
    assert c.get(f'{BASE}/items/{item}/refill').status_code == 404
    c.post('/api/auth/logout', json={})
    assert c.get(BASE).status_code == 401 and post(c, '/sales', amount_minor=100).status_code == 401


def test_clearing_a_workspace_erases_the_shop(world):  # noqa: F811
    c, path = world
    me = signup(c, 'shop_clear')
    made(post(c, '/goals', name='Van', target_minor=1_000_000))
    body = {'business_ids': [me['business_id']], 'erase_customer_details': True}
    c.post('/api/account/workspaces/clear', json=body).raise_for_status()
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT COUNT(*) FROM shop_goals').fetchone()[0] == 0
