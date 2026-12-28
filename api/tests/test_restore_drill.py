"""A copy of the database, a lost original, and the copy put back: the same balance, the same verified history, the same access rules."""
import sqlite3

from fastapi.testclient import TestClient

from api.app.main import app
from api.tests.test_accounts import HEADERS, PASSWORD, signup, world  # noqa: F401
from api.tests.test_finsphere import bill, cash, load, trade


def copy(source, target):
    a, b = sqlite3.connect(source), sqlite3.connect(target)
    with b:
        a.backup(b)
    a.close()
    b.close()


def test_a_backup_brings_back_the_balance_the_history_and_the_locks(world, tmp_path):  # noqa: F811
    c, path = world
    signup(c, 'drill_owner')
    load(c, invoices=[bill('b1', 'one-shop', 9_000, -3)], events=[cash('a', 5_000, -2, 'inflow'), *trade()], opening=70_000)
    before = c.get('/api/workspace').json()
    assert before['audit']['chain_verified']
    copy(path, tmp_path / 'backup.sqlite3')

    with sqlite3.connect(path) as broken:  # what a bad day looks like: entries gone after the backup was made
        broken.execute('PRAGMA foreign_keys=OFF')
        broken.execute('DELETE FROM security_sessions')
        broken.execute("UPDATE financial_datasets SET payload='{}'")
    assert c.get('/api/workspace').status_code == 401

    copy(tmp_path / 'backup.sqlite3', path)
    after = c.get('/api/workspace').json()
    assert after['snapshot'] == before['snapshot'] and after['events'] == before['events'] and after['audit'] == before['audit']
    with TestClient(app, headers=HEADERS) as stranger:
        signup(stranger, 'drill_other')
        assert stranger.get('/api/workspace').json()['events'] == []
        assert stranger.post('/api/auth/login', json=dict(username='drill_owner', password=PASSWORD + 'x')).status_code == 401
