import json
import sqlite3

import pytest

from api.app import organisations
from api.app import security as sec
from api.tests.test_accounts import PASSWORD, signup, world
from api.tests.test_manual_inputs import record


def login(c, name):
    c.post('/api/auth/logout', json={})
    assert c.post('/api/auth/login', json=dict(username=name, password=PASSWORD)).status_code == 200


def error(response):
    return response.status_code, response.json()['error']['code']


@pytest.fixture
def desk(world, monkeypatch):
    """One foundation with an admin, and one shop with a few records."""
    monkeypatch.setenv('SAFELEDGER_CORS_ORIGINS', 'http://testserver')
    c, path = world
    signup(c, 'org_admin')
    assert c.get('/api/organisation').json()['organisation'] is None
    assert c.post('/api/organisation', json=dict(name='Test Foundation', kind='foundation')).status_code == 201
    code = c.get('/api/organisation').json()['organisation']['share_code']
    signup(c, 'shop_owner')
    assert record(c, amount_minor=50_000)[0].status_code == 201
    return c, path, code


def share(c, code, **extra):
    return c.post('/api/workspace/organisation-grants', json=dict(code=code, shop_name='Rahim Store', **extra))


def test_shop_appears_only_after_the_owner_agrees_and_disappears_when_stopped(desk):
    c, path, code = desk
    seen = c.post('/api/workspace/organisation-preview', json={'code': code}).json()
    assert seen['name'] == 'Test Foundation' and 'members' not in seen
    login(c, 'org_admin')
    assert c.get('/api/organisation').json()['organisation']['shops'] == []
    login(c, 'shop_owner')
    made = share(c, code, scopes=['credit_profile'])
    assert made.status_code == 201 and 'token' not in made.json()
    assert error(share(c, code)) == (409, 'ALREADY_SHARED_WITH_ORGANISATION')

    login(c, 'org_admin')
    shop, = c.get('/api/organisation').json()['organisation']['shops']
    assert shop['name'] == 'Rahim Store' and shop['status'] == 'new'
    report = c.get('/api/organisation/shops/' + shop['id']).json()
    assert set(report) == {'scopes', 'access_expires_at', 'credit_profile', 'simulation_only'}  # nothing the owner left unticked
    assert report['credit_profile']['balance_minor'] == 50_000
    assert c.post(f"/api/organisation/shops/{shop['id']}/status", json={'status': 'reviewing'}).status_code == 200

    login(c, 'shop_owner')
    row, = c.get('/api/workspace/lender-grants').json()['grants']
    assert row['lender_name'] == 'Test Foundation' and row['reads'] == 1 and row['status'] == 'reviewing'
    assert c.post(f"/api/workspace/lender-grants/{row['id']}/revoke", json={}).status_code == 200
    login(c, 'org_admin')
    assert c.get('/api/organisation').json()['organisation']['shops'] == []
    assert error(c.get('/api/organisation/shops/' + shop['id'])) == (404, 'SHOP_NOT_SHARED')
    assert error(c.post(f"/api/organisation/shops/{shop['id']}/status", json={'status': 'agreed', 'decided_by_person': True})) == (404, 'SHOP_NOT_SHARED')
    actions = [x['action'] for x in c.get('/api/organisation').json()['organisation']['log']]
    assert actions == ['reviewing', 'opened', 'created']


def test_another_organisation_and_strangers_see_nothing(desk):
    c, path, code = desk
    shop = share(c, code).json()['id']
    # The shop owner is not a member, and a member's own login never opens the shop's workspace.
    assert error(c.get('/api/organisation/shops/' + shop)) == (404, 'ORGANISATION_REQUIRED')
    signup(c, 'rival_admin')
    assert c.post('/api/organisation', json=dict(name='Rival Bank', kind='bank')).status_code == 201
    assert error(c.get('/api/organisation/shops/' + shop)) == (404, 'SHOP_NOT_SHARED')
    assert error(c.post(f'/api/organisation/shops/{shop}/status', json={'status': 'agreed', 'decided_by_person': True})) == (404, 'SHOP_NOT_SHARED')
    assert 'Rahim' not in json.dumps(c.get('/api/organisation').json())
    login(c, 'org_admin')
    assert c.get('/api/workspace').json()['snapshot']['balance_minor'] == 0
    c.post('/api/auth/logout', json={})
    assert c.get('/api/organisation').status_code == 401
    assert c.get('/api/organisation/shops/' + shop).status_code == 401


def test_only_an_owner_shares_and_a_changed_link_stops_working(desk):
    c, path, code = desk
    invite = c.post('/api/account/invitations', json={'role': 'viewer'}).json()['code']
    signup(c, 'shop_viewer')
    assert c.post('/api/account/join', json={'code': invite}).status_code == 200
    assert error(share(c, code)) == (403, 'OWNER_REQUIRED')
    assert error(c.post('/api/workspace/organisation-preview', json={'code': code})) == (403, 'OWNER_REQUIRED')
    login(c, 'org_admin')
    assert c.post('/api/organisation/code', json={}).status_code == 200
    login(c, 'shop_owner')
    assert error(share(c, code)) == (404, 'ORGANISATION_NOT_FOUND')
    assert c.post('/api/workspace/organisation-preview', json={'code': 'x' * 12}).status_code == 422


def test_team_invites_work_once_and_officers_cannot_manage(desk):
    c, path, code = desk
    shop = share(c, code).json()['id']
    login(c, 'org_admin')
    invite = c.post('/api/organisation/invites', json={}).json()['code']
    signup(c, 'org_officer')
    assert c.post('/api/organisation/join', json={'code': invite}).status_code == 200
    mine = c.get('/api/organisation').json()['organisation']
    assert mine['role'] == 'officer' and 'members' not in mine and 'log' not in mine
    assert c.get('/api/organisation/shops/' + shop).status_code == 200
    for url, body in (('code', {}), ('invites', {}), ('two-step', {'required': False}), ('members/remove', {'username': 'org_admin'})):
        assert error(c.post('/api/organisation/' + url, json=body)) == (403, 'ORGANISATION_ADMIN_REQUIRED')
    signup(c, 'late_person')
    assert error(c.post('/api/organisation/join', json={'code': invite})) == (409, 'INVITATION_INVALID_OR_EXPIRED')
    login(c, 'org_admin')
    assert error(c.post('/api/organisation/members/remove', json={'username': 'org_admin'})) == (404, 'MEMBER_NOT_FOUND')
    assert c.post('/api/organisation/members/remove', json={'username': 'org_officer'}).status_code == 200
    login(c, 'org_officer')
    assert error(c.get('/api/organisation/shops/' + shop)) == (404, 'ORGANISATION_REQUIRED')


def test_two_step_rule_locks_the_desk_until_it_is_on(desk):
    c, path, code = desk
    shop = share(c, code).json()['id']
    login(c, 'org_admin')
    assert error(c.post('/api/organisation/two-step', json={'required': True})) == (409, 'TURN_ON_YOUR_OWN_TWO_STEP_FIRST')
    with sqlite3.connect(path) as db:
        db.execute('UPDATE lender_orgs SET two_step=1')
    view = c.get('/api/organisation').json()['organisation']
    assert view['two_step_required'] and 'shops' not in view and 'share_code' not in view
    assert error(c.get('/api/organisation/shops/' + shop)) == (403, 'ORGANISATION_NEEDS_TWO_STEP')


def test_closing_the_organisation_ends_every_access(desk):
    c, path, code = desk
    share(c, code)
    login(c, 'org_admin')
    assert c.post('/api/organisation/leave', json={}).status_code == 200
    assert c.get('/api/organisation').json()['organisation'] is None
    login(c, 'shop_owner')
    assert c.get('/api/workspace/lender-grants').json()['grants'][0]['revoked_at']
    assert error(share(c, code)) == (404, 'ORGANISATION_NOT_FOUND')


def test_limits_expiry_and_foreign_sites(desk, monkeypatch):
    c, path, code = desk
    monkeypatch.setattr(organisations, 'SHOP_LIMIT', 0)
    assert error(share(c, code)) == (409, 'ORGANISATION_SHOP_LIMIT_REACHED')
    monkeypatch.setattr(organisations, 'SHOP_LIMIT', 50)
    shop = share(c, code, days=1).json()['id']
    assert share(c, code, days=91).status_code == 422
    login(c, 'org_admin')
    for name in ('<b>Bank</b>', 'x'):
        assert c.post('/api/organisation', json=dict(name=name, kind='bank')).status_code == 422
    evil = {'Origin': 'https://evil.invalid', 'X-SafeLedger-Client': 'web'}
    assert c.post('/api/organisation/leave', json={}, headers=evil).status_code == 403
    now = sec.now()
    with sqlite3.connect(path) as db:
        db.execute('UPDATE lender_grants SET expires_at=?', (now,))
    assert error(c.get('/api/organisation/shops/' + shop)) == (404, 'SHOP_NOT_SHARED')


def test_a_no_needs_a_person_and_reasons_and_the_owner_may_ask_once_more(desk):
    c, _, code = desk
    share(c, code)
    login(c, 'org_admin')
    shop = c.get('/api/organisation').json()['organisation']['shops'][0]['id']
    url = f'/api/organisation/shops/{shop}/status'
    assert error(c.post(url, json={'status': 'declined', 'reasons': ['no_surplus']})) == (422, 'A_PERSON_MUST_DECIDE')
    assert error(c.post(url, json={'status': 'declined', 'decided_by_person': True})) == (422, 'DECLINE_REASON_REQUIRED')
    assert c.post(url, json={'status': 'declined', 'decided_by_person': True, 'reasons': ['because of her surname']}).status_code == 422
    no = {'status': 'declined', 'decided_by_person': True, 'reasons': ['thin_history', 'no_surplus']}
    assert c.post(url, json=no).status_code == 200

    login(c, 'shop_owner')
    row, = c.get('/api/workspace/lender-grants').json()['grants']
    assert row['status'] == 'declined' and row['reasons'] == ['no_surplus', 'thin_history'] and not row['asked_again']
    signed = next(e for e in c.get('/api/workspace').json()['audit']['events'] if e['kind'] == 'LENDER_DECIDED')
    assert signed['payload']['decision'] == 'declined' and signed['payload']['decided_by_person'] and 'org_admin' not in json.dumps(signed)
    again = f'/api/workspace/organisation-grants/{shop}/ask-again'
    assert c.post(again, json={}).status_code == 200
    assert error(c.post(again, json={})) == (409, 'CANNOT_ASK_AGAIN')
    row, = c.get('/api/workspace/lender-grants').json()['grants']
    assert row['status'] == 'new' and row['asked_again'] and row['reasons'] == [] and row['decided_at'] is None

    login(c, 'org_admin')
    seen = c.get('/api/organisation').json()['organisation']['shops'][0]
    assert seen['status'] == 'new' and seen['asked_again'] and seen['reasons'] == []
    assert c.post(url, json=no).status_code == 200
    login(c, 'shop_owner')
    assert error(c.post(again, json={})) == (409, 'CANNOT_ASK_AGAIN')
