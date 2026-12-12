"""Every endpoint, asked by the wrong person: nobody signed in, another shop's owner, and someone flooding a public address."""
import re

import pytest
from fastapi.testclient import TestClient

from api.app import i18n
from api.app import security as sec
from api.app.ratelimit import limiter
from api.tests.test_accounts import signup, world  # noqa: F401
from api.tests.test_receivables import post

# These answer without a session on purpose. Each has its own proof: an origin, a password, a code, a signature or a link.
PUBLIC = {
    '/api/auth/capabilities', '/api/auth/guest', '/api/auth/login', '/api/auth/login/2fa', '/api/auth/logout', '/api/auth/recover',
    '/api/auth/refresh', '/api/auth/reset/confirm', '/api/auth/reset/request', '/api/auth/signup', '/api/business/catalog',
    '/api/channels/telegram', '/api/competition/demo', '/api/competition/drafts', '/api/health', '/api/i18n', '/api/inbox/sms/hook/{token}',
    '/api/internal/tick', '/api/invitations/preview', '/api/notifications/bill-email/unsubscribe', '/api/payroll/invite/accept',
    '/api/internal/pc/next', '/api/internal/pc/result', '/api/payroll/invite/check', '/api/public/passport/{passport_id}', '/api/public/status', '/api/ready',
}


def test_a_new_endpoint_cannot_be_public_by_accident(world):  # noqa: F811
    from api.app.main import app
    stranger = TestClient(app)
    checked = 0
    for path, methods in app.openapi()['paths'].items():
        for method in methods:
            limiter.reset()
            reply = stranger.request(method.upper(), re.sub(r'\{[^}]+\}', 'a' * 32, path), **({} if method == 'get' else {'json': {}}))
            if path not in PUBLIC:
                assert reply.status_code == 401, f'{method} {path} answered {reply.status_code}'
                checked += 1
    assert checked > 130


def test_another_shops_ids_open_nothing(world, monkeypatch):  # noqa: F811
    """The attacker owns a real account and knows every id in the victim's shop."""
    from api.app.main import app, connect
    monkeypatch.setattr(sec, 'budget', lambda *a, **k: None)
    monkeypatch.setattr(sec, 'budgets', lambda *a, **k: None)
    c, _ = world
    signup(c, 'victim_owner')
    assert post(c, 'customers', name='Karim Traders').status_code == 201
    assert c.post('/api/payroll/employees', json={'name': 'Salma', 'designation': 'Tailor', 'salary_minor': 1500000}).status_code == 201
    assert c.post('/api/business/products', json={'name': 'Panjabi', 'unit': 'piece', 'cost_minor': 50000, 'price_minor': 80000}).status_code == 201
    assert c.post('/api/workspace/mcp-tokens', json={}).status_code == 201

    def rows():
        db = connect()
        out = {t: {tuple(r) for r in db.execute(f'SELECT * FROM "{t}"').fetchall()}
               for (t,) in db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        db.close()
        return out
    before = rows()
    known = {v for table in before.values() for row in table for v in row if isinstance(v, str) and re.fullmatch(r'[\w-]{8,80}', v)}
    c.post('/api/auth/logout', json={})
    c.cookies.clear()
    signup(c, 'attacker_owner')
    start = rows()
    for path, methods in app.openapi()['paths'].items():
        if '{' not in path or path in PUBLIC:
            continue
        for method in methods:
            for identity in known:
                reply = c.request(method.upper(), re.sub(r'\{[^}]+\}', identity, path.replace('{action}', 'save')), **({} if method == 'get' else {'json': {}}))
                assert reply.status_code in (404, 422), f'{method} {path} answered {reply.status_code}'
    after = rows()
    assert all(start[t] <= after[t] for t in start), 'an existing row was changed or removed'


def test_flooding_a_public_address_does_not_shut_others_out(world, monkeypatch):  # noqa: F811
    c, _ = world
    signup(c, 'flood_owner')
    hook = c.post('/api/inbox/sms/link', json={}).json()['url'].split('/api/', 1)[1]
    codes = [c.post('/api/inbox/sms/hook/' + f'{n:040d}', json={'text': 'x'}).status_code for n in range(320)]
    assert codes[0] == 404 and codes[-1] == 429
    assert c.post('/api/' + hook, json={'text': 'hello'}).status_code == 200
    db = __import__('api.app.main', fromlist=['connect']).connect()
    with db:
        db.executemany('INSERT INTO i18n_text VALUES (?,?,?)', [('bn', i18n._key(s), s) for s in i18n._STRINGS])
    db.close()
    limiter.reset()
    assert {c.get('/api/i18n?lang=bn').status_code for _ in range(260)} == {200}


@pytest.mark.parametrize('before', [2 ** 63, 2 ** 200, -1, 'x'])
def test_an_oversized_page_number_is_refused_not_crashed(world, before):  # noqa: F811
    c, _ = world
    signup(c, 'page_owner')
    assert c.get('/api/payments/feed', params={'before': before}).status_code == 422
