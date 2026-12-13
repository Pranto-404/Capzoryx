import json
import sqlite3
from datetime import date, timedelta

from api.app.accounts import today_bd
from api.app.services.credit import credit_profile, monthly_cash_flow, records_start
from api.app.services.finance import Dataset
from api.tests.test_accounts import PASSWORD, signup, world
from api.tests.test_manual_inputs import record
from api.tests.test_read_mcp import send


def months_of(ds_as_of, n, receipts, expenses):
    events = []
    for k in range(n):
        y, m = ds_as_of.year, ds_as_of.month - k
        while m <= 0:
            y, m = y - 1, m + 12
        day = date(y, m, 5)
        for direction, amount in (('inflow', receipts[k % len(receipts)]), ('outflow', expenses[k % len(expenses)])):
            ident = f'{direction}-{k}'
            events.append(dict(source_record_id=ident, event_id=ident, direction=direction, status='cleared',
                               effective_on=day.isoformat(), amount_minor=amount, currency='BDT'))
    return events


def dataset(n, receipts, expenses, invoices=()):
    as_of = date(2026, 12, 12)
    return Dataset(opening_source_id='open', opening_on=date(2025, 1, 1), as_of=as_of, opening_balance_minor=0,
                   currency='BDT', invoices=list(invoices), events=months_of(as_of, n, receipts, expenses))


QUIET = dict(minimum_balance_minor=1, closing_balance_minor=1, first_shortfall_on=None)


def test_band_rules_are_explained_and_need_three_full_months():
    steady = dataset(7, [100_000], [60_000])
    profile = credit_profile(steady, balance_minor=500, reserve_minor=0, forecast=QUIET, receipts=[])
    assert profile['band'] == 'A' and profile['checks_passed'] == 5 and profile['full_months'] == 6
    assert profile['average_monthly_surplus_minor'] == 40_000
    assert profile['suggested_max_instalment_minor'] == 16_000
    assert all(c['rule'] for c in profile['checks']) and 'not a credit score' in profile['notice']
    assert credit_profile(dataset(3, [100_000], [60_000]), balance_minor=0, reserve_minor=0, forecast=QUIET,
                          receipts=[])['band'] == 'N'
    shaky = credit_profile(dataset(7, [30_000, 200_000], [120_000]), balance_minor=0, reserve_minor=0,
                           forecast=dict(QUIET, first_shortfall_on='2026-12-20'), receipts=[])
    assert shaky['band'] in {'C', 'D'}
    failed = {c['check'] for c in shaky['checks'] if not c['passed']}
    assert {'steady_receipts', 'no_shortfall_30d'} <= failed
    base = dataset(1, [100_000], [10_000])
    patchy = Dataset(**dict(base.model_dump(mode='json'), events=[e for e in months_of(base.as_of, 11, [100_000], [10_000])
                                                                 if int(e['event_id'].split('-')[1]) % 4 == 0]))
    sparse = credit_profile(patchy, balance_minor=0, reserve_minor=0, forecast=QUIET, receipts=[])
    assert sparse['band'] != 'A' and sparse['full_months'] == 8  # quiet months count as empty, not as missing
    from api.app.services.credit import masked
    thin = masked(monthly_cash_flow(patchy))
    assert all(m['receipts_minor'] is None for m in thin if m.get('hidden'))
    months = monthly_cash_flow(steady)
    new_shop = Dataset(**dict(steady.model_dump(mode='json'), opening_on='1970-01-01'))
    assert records_start(new_shop).isoformat() == '2026-06-05' and [m['month'] for m in monthly_cash_flow(new_shop)][0] == '2026-06'
    assert len(months) == 7 and months[-1]['partial'] and not any('vendor' in m for m in months)


def test_lender_grant_scope_cache_revocation_and_isolation(world, monkeypatch):
    monkeypatch.setenv('SAFELEDGER_CORS_ORIGINS', 'http://testserver')
    c, path = world
    signup(c, 'lend_owner')
    assert record(c, amount_minor=50_000)[0].status_code == 201
    assert record(c, kind='invoice', vendor_id='secret-supplier', invoice_number='INV-99', amount_minor=900, effective_on=str(today_bd() - timedelta(days=10)),
                  due_on=str(today_bd() - timedelta(days=3)))[0].status_code == 201
    assert c.post('/api/workspace/lender-grants', json={'lender_name': '<script>', 'scopes': ['credit_profile']}).status_code == 422
    assert c.post('/api/workspace/lender-grants', json={'lender_name': 'Bank', 'scopes': ['raw_ledger']}).status_code == 422
    assert c.post('/api/workspace/lender-grants', json={'lender_name': 'Bank', 'days': 365}).status_code == 422
    made = c.post('/api/workspace/lender-grants',
                  json={'lender_name': 'Demo SME Foundation', 'purpose': 'Working capital', 'scopes': ['credit_profile', 'obligations'], 'days': 14})
    assert made.status_code == 201, made.text
    key = made.json()['token']
    assert key.startswith('czl_') and key not in c.get('/api/workspace/lender-grants').text
    with sqlite3.connect(path) as db:
        assert key not in str(db.execute('SELECT * FROM lender_grants').fetchall())

    tools = send(c, key, 'tools/list').json()['result']['tools']
    assert {t['name'] for t in tools} == {'credit_profile', 'obligations'}
    assert all(t['annotations']['readOnlyHint'] for t in tools)
    for owner_tool in ('cash_balance', 'open_supplier_bills', 'monthly_cash_flow'):
        assert send(c, key, 'tools/call', {'name': owner_tool}).json()['error']['code'] == -32602
    assert send(c, key, 'tools/call', {'name': 'credit_profile', 'arguments': {'business_id': 'x'}}).json()['error']['code'] == -32602

    def call(name):
        return json.loads(send(c, key, 'tools/call', {'name': name, 'arguments': {}}).json()['result']['content'][0]['text'])
    profile = call('credit_profile')
    assert profile['balance_minor'] == 50_000 and profile['band'] == 'N' and 'lender' not in profile
    assert profile['suggested_max_instalment_minor'] is None
    # Bill totals are a separate choice, so the summary must not carry them.
    assert 'obligations' not in profile and '900' not in json.dumps(profile['checks'])
    owed = call('obligations')
    assert owed['overdue_bills_minor'] == 900 and owed['overdue_bills_count'] == 1
    text = json.dumps([profile, owed])
    assert 'secret-supplier' not in text and 'INV-99' not in text

    with sqlite3.connect(path) as db:
        cached = db.execute('SELECT computed_at FROM read_views').fetchall()
    assert len(cached) == 1
    call('credit_profile')
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT computed_at FROM read_views').fetchall() == cached  # served from cache
    assert record(c, amount_minor=1_000)[0].status_code == 201
    assert call('credit_profile')['balance_minor'] == 51_000  # a write invalidates the cached view

    rest = c.get('/api/lender/v1/profile', headers={'Authorization': 'Bearer ' + key})
    assert rest.status_code == 200 and set(rest.json()) == {'scopes', 'access_expires_at', 'credit_profile', 'obligations'}
    assert c.get('/api/lender/v1/profile', headers={'Authorization': 'Bearer ' + key, 'Origin': 'https://evil.invalid'}).status_code == 403
    owner_key = c.post('/api/workspace/mcp-tokens', json={}).json()['token']
    assert c.get('/api/lender/v1/profile', headers={'Authorization': 'Bearer ' + owner_key}).status_code == 401

    listed = c.get('/api/workspace/lender-grants').json()['grants'][0]
    assert listed['lender_name'] == 'Demo SME Foundation' and listed['reads'] >= 2 and listed['last_read_at']

    signup(c, 'lend_other')  # a different owner cannot see or revoke it
    assert c.get('/api/workspace/lender-grants').json()['grants'] == []
    assert c.post(f"/api/workspace/lender-grants/{made.json()['id']}/revoke", json={}).status_code == 404
    c.post('/api/auth/logout', json={})
    assert c.post('/api/auth/login', json=dict(username='lend_owner', password=PASSWORD)).status_code == 200
    assert c.post(f"/api/workspace/lender-grants/{made.json()['id']}/revoke", json={}).status_code == 200
    assert send(c, key, 'tools/list').status_code == 401
    assert c.get('/api/lender/v1/profile', headers={'Authorization': 'Bearer ' + key}).status_code == 401


def test_clearing_workspace_revokes_lender_access(world, monkeypatch):
    monkeypatch.setenv('SAFELEDGER_CORS_ORIGINS', 'http://testserver')
    c, _ = world
    owner = signup(c, 'lend_clear')
    key = c.post('/api/workspace/lender-grants', json={'lender_name': 'Bank'}).json()['token']
    assert send(c, key, 'ping').status_code == 200
    assert c.post('/api/account/workspaces/clear', json={'business_ids': [owner['business_id']]}).status_code == 200
    assert send(c, key, 'ping').status_code == 401
