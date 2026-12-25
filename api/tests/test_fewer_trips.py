"""Pages ask the remote database their usual questions in one trip. It may only save time, never change an answer."""
import json
import sqlite3
import threading
import uuid

import httpx
import pytest
from fastapi.testclient import TestClient

from api.app import database, main
from api.app import security as sec
from api.app.database import RemoteConnection, encode, expect, recognise
from api.app.security import Principal
from api.tests.test_accounts import HEADERS, signup, world  # noqa: F401 - fixture

PAGES = ['/session', '/workspace', '/account/profile', '/account/workspaces', '/business', '/business/notes', '/shop',
         '/shop/story', '/alerts', '/payments/feed', '/radar', '/workspace/receivables', '/insights', '/payroll',
         '/payroll/me', '/advisor', '/notifications', '/passport/list']


class Remote:
    """The remote protocol over a local SQLite file: one connection per stream, one trip per call."""
    def __init__(self, path):
        self.path, self.streams, self.trips, self.sql = str(path), {}, 0, []

    def __call__(self, request):
        body = json.loads(request.content)
        self.trips += 1
        db = (sqlite3.connect(self.path, timeout=1, check_same_thread=False, isolation_level=None)
              if body['baton'] is None else self.streams.pop(body['baton']))
        out = []
        for op in body['requests']:
            if op['type'] == 'close':
                out.append(dict(type='ok', response=dict(type='close')))
                continue
            sql = op['stmt']['sql']
            self.sql.append(sql)
            try:
                values = [None if a['type'] == 'null' else int(a['value']) if a['type'] == 'integer' else a['value']
                          for a in op['stmt'].get('args', [])]
                cur = db.execute(sql, values)
                rows = [[encode(v) for v in row] for row in cur.fetchall()]
                cols = [dict(name=d[0]) for d in cur.description or []]
                out.append(dict(type='ok', response=dict(type='execute', result=dict(cols=cols, rows=rows,
                                                                               affected_row_count=max(cur.rowcount, 0)))))
            except sqlite3.Error as error:
                out.append(dict(type='error', error=dict(message=str(error), code=error.sqlite_errorname)))
        baton = uuid.uuid4().hex
        self.streams[baton] = db
        return httpx.Response(200, json=dict(baton=baton, base_url=None, results=out))

    def connect(self):
        return RemoteConnection('libsql://test.turso.io', 'not-a-real-token', transport=httpx.MockTransport(self))

    def shut(self):
        for db in self.streams.values():
            db.close()
        self.streams.clear()


@pytest.fixture
def remote(tmp_path):
    database._HABITS.clear()
    database._SESSIONS.clear()
    path = tmp_path / 'remote.sqlite3'
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE notes(business TEXT, amount INTEGER)')
        db.executemany('INSERT INTO notes VALUES (?,?)', [('shop-a', 1), ('shop-b', 7)])
    db.close()
    server = Remote(path)
    yield server
    server.shut()
    database._HABITS.clear()
    database._SESSIONS.clear()


TOTAL = 'SELECT SUM(amount) FROM notes WHERE business=?'
COUNT = 'SELECT COUNT(*) FROM notes WHERE business=?'


def page(server, business, session, write=None):
    """One request: check the session, then read two figures in one transaction, with an optional save between."""
    db = server.connect()
    expect(db, 'GET /page', session)
    recognise(db, Principal('user-'+business, business, 'owner', session))
    before = server.trips
    db.execute('BEGIN')
    with db:
        found = [db.execute(TOTAL, (business,)).fetchone()[0], db.execute(COUNT, (business,)).fetchone()[0]]
        if write:
            db.execute('INSERT INTO notes VALUES (?,?)', (business, write))
            found += [db.execute(TOTAL, (business,)).fetchone()[0], db.execute(COUNT, (business,)).fetchone()[0]]
    trips = server.trips-before
    db.close()
    return found, trips


def test_the_second_visit_takes_two_trips_and_never_shows_another_shop(remote):
    assert page(remote, 'shop-a', 's1') == ([1, 1], 4)   # begin, two questions, commit
    assert page(remote, 'shop-a', 's1') == ([1, 1], 2)   # everything in the first trip, then commit
    assert page(remote, 'shop-b', 's2') == ([7, 1], 2)   # the same habit, with this shop's own values
    assert 'shop' not in repr(database._HABITS)


def test_a_save_throws_early_answers_away(remote):
    page(remote, 'shop-a', 's1')
    found, _ = page(remote, 'shop-a', 's1', write=10)
    assert found == [1, 1, 11, 2]
    assert page(remote, 'shop-a', 's1')[0] == [11, 2]


def test_early_answers_outside_a_transaction_are_used_once_and_only_while_fresh(remote, monkeypatch):
    def ask():
        db = remote.connect()
        expect(db, 'GET /plain', 's1')
        recognise(db, Principal('u', 'shop-a', 'owner', 's1'))
        return db
    db = ask()
    db.execute(COUNT, ('shop-a',))
    db.execute(TOTAL, ('shop-a',))
    db.close()
    with sqlite3.connect(remote.path) as other:
        db = ask()
        db.execute(COUNT, ('shop-a',))
        trips = remote.trips
        assert db.execute(TOTAL, ('shop-a',)).fetchone()[0] == 1 and remote.trips == trips
        other.execute("INSERT INTO notes VALUES ('shop-a',5)")
        other.commit()
        assert db.execute(TOTAL, ('shop-a',)).fetchone()[0] == 6  # asked again, so really asked again
        db.close()
        monkeypatch.setattr(database, '_FRESH_SECONDS', 0)
        db = ask()
        db.execute(COUNT, ('shop-a',))
        trips = remote.trips
        assert db.execute(TOTAL, ('shop-a',)).fetchone()[0] == 6 and remote.trips == trips+1
        db.close()
    other.close()


def test_text_from_a_person_is_never_remembered(remote):
    db = remote.connect()
    expect(db, 'GET /find', 's1')
    recognise(db, Principal('u', 'shop-a', 'owner', 's1'))
    db.execute(TOTAL, ('Karim Store',))
    db.close()
    assert database._HABITS[('GET /find', 0)] == []


def test_a_transaction_that_cannot_start_gives_no_answers(remote):
    page(remote, 'shop-a', 's1')
    database._HABITS[('GET /page', 1)] = [(TOTAL, (('name', 'business'),))]
    with sqlite3.connect(remote.path) as holder:
        holder.execute('BEGIN IMMEDIATE')
        db = remote.connect()
        expect(db, 'GET /page', 's1')
        with pytest.raises(sqlite3.DatabaseError):
            db.execute('BEGIN IMMEDIATE')
        assert not db.early and not db.in_transaction
        with pytest.raises(sqlite3.DatabaseError):
            db.execute(TOTAL, ('shop-a',))
        db.close()
    holder.close()


def test_a_page_that_only_reads_does_not_wait_for_a_writer(world):
    c, _ = world
    signup(c, 'reader_shop')
    held, release = threading.Event(), threading.Event()

    def writer():
        with sec.WRITE_LOCK:
            held.set()
            release.wait(20)
    thread = threading.Thread(target=writer)
    thread.start()
    held.wait(5)
    try:
        done = []
        reader = threading.Thread(target=lambda: done.append([c.get('/api'+p).status_code for p in ('/shop', '/radar', '/alerts')]))
        reader.start()
        reader.join(15)
        assert done == [[200, 200, 200]]
    finally:
        release.set()
        thread.join()


def test_every_page_gives_the_same_answer_in_a_few_trips(world, monkeypatch):
    c, path = world
    signup(c, 'same_answers')
    for direction, amount in (('inflow', 900000), ('outflow', 120000)):
        revision = c.get('/api/workspace').json()['dataset_revision']
        assert c.post('/api/workspace/records', json=dict(request_id=str(uuid.uuid4()), expected_revision=revision, kind='cash',
                      direction=direction, amount_minor=amount, effective_on=str(main_today()), memo='x')).status_code == 201
    clock = sec.now()
    monkeypatch.setattr(sec, 'now', lambda: clock)
    direct = {p: c.get('/api'+p).json() for p in PAGES}
    server = Remote(path)
    monkeypatch.setattr(main, 'connect', server.connect)
    database._HABITS.clear()
    try:
        for visit in range(2):
            for p in PAGES:
                server.trips = 0
                answer = c.get('/api'+p)
                assert answer.status_code == 200 and answer.json() == direct[p], p
                if visit:
                    assert server.trips <= 4, (p, server.trips)
    finally:
        server.shut()
        database._HABITS.clear()


def test_products_and_notes_can_be_changed_and_deleted_on_the_remote_database(world, monkeypatch):
    """The remote client did not say how many rows a write changed, so these three buttons failed on the live site."""
    c, path = world
    signup(c, 'remote_edits')
    server = Remote(path)
    monkeypatch.setattr(main, 'connect', server.connect)
    try:
        product = dict(name='Rice', category='food', price_minor=7000)
        made = c.post('/api/business/products', json=product)
        assert made.status_code == 201, made.text
        identity = made.json()['products'][0]['id']
        changed = c.post(f'/api/business/products/{identity}', json=dict(product, price_minor=7500))
        assert changed.status_code == 200, changed.text
        assert [p['price_minor'] for p in changed.json()['products']] == [7500]
        assert c.post(f'/api/business/products/{identity}/delete', json={}).json()['products'] == []
        assert c.post(f'/api/business/products/{identity}/delete', json={}).status_code == 404
        note = c.post('/api/business/notes', json=dict(kind='other', title='Eid stock', text='Eid stock came late'))
        assert note.status_code == 201, note.text
        identity = c.get('/api/business/notes').json()['notes'][0]['id']
        assert c.post(f'/api/business/notes/{identity}/delete', json={}).status_code == 200
        assert c.get('/api/business/notes').json()['notes'] == []
    finally:
        server.shut()


def main_today():
    from api.app.accounts import today_bd
    return today_bd()
