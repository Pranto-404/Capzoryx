"""SQLite locally; primary-only Turso Hrana HTTP remotely. No local-cloud replicas.

Protocol: Turso Hrana HTTP v3 JSON pipeline.
A failed/lost stream is permanently unusable; financial transactions are never retried.
"""
import os
import sqlite3
from urllib.parse import urlsplit
import threading
import time
from collections import OrderedDict
from datetime import datetime, timedelta, timezone
import httpx


class NamedRow(tuple):
    def __new__(cls, values, columns):
        row = super().__new__(cls, values)
        row.columns = columns
        return row

    def keys(self):
        return self.columns

    def __getitem__(self, key):
        return super().__getitem__(self.columns.index(key) if isinstance(key, str) else key)


def encode(value):
    if value is None:return {'type':'null'}
    if isinstance(value,int):return {'type':'integer','value':str(value)}
    if isinstance(value,str):return {'type':'text','value':value}
    if isinstance(value,float):return {'type':'float','value':value}
    raise sqlite3.InterfaceError('Unsupported parameter type')


def decode(value):
    if value['type']=='null':return None
    if value['type']=='integer':return int(value['value'])
    if value['type']=='text':return value['value']
    if value['type']=='float':return float(value['value'])
    raise sqlite3.DatabaseError('Unsupported database value')


def _execute(sql, parameters):
    return {'type':'execute','stmt':{'sql':sql,'args':[encode(v) for v in parameters],'want_rows':True}}


class Cursor:
    def __init__(self, result, named):
        columns = [column['name'] for column in result['cols']]
        self.rowcount = result.get('affected_row_count', -1)  # how many rows a write changed, like sqlite3
        self.rows = iter([NamedRow([decode(v) for v in row],columns) if named else tuple(decode(v) for v in row) for row in result['rows']])

    def fetchone(self):return next(self.rows,None)
    def fetchall(self):return list(self.rows)
    def __iter__(self):return self.rows


_SHARED = {}
_SHARED_LOCK = threading.Lock()


def _shared_client(token):
    """One pooled client per process: every request reuses warm TLS connections instead of a fresh handshake."""
    with _SHARED_LOCK:
        client = _SHARED.get(token)
        if client is None or client.is_closed:
            client = _SHARED[token] = httpx.Client(headers={'Authorization':'Bearer '+token},timeout=10,follow_redirects=False,
                                                   limits=httpx.Limits(max_connections=20,max_keepalive_connections=10,keepalive_expiry=20))
        return client


# The database is in another data centre, so every question costs a full trip (about 85 ms) and a page asks 10 to 30.
# Each route remembers which SELECTs it asked last time; the next request sends them all in its first trip.
# This only ever saves time, never changes an answer: an early result is used only for the very same SQL and values,
# inside the very same transaction (or within a second, outside one), and any write throws the early results away.
# Remembered questions hold no user data: workspace, user, session and clock are placeholders, and a question with
# any other text in it is not remembered.
_HABITS = OrderedDict()   # (route, part of the request) -> [(sql, values with placeholders)]
_SESSIONS = OrderedDict() # session hash -> (workspace, user): only a guess for the first trip; the session is still checked
_HABIT_LOCK = threading.Lock()
_FRESH_SECONDS = 1.0
_MOST_QUESTIONS = 40
_MOST_PARTS = 16


def _remember(store, key, value, most):
    with _HABIT_LOCK:
        store[key] = value
        store.move_to_end(key)
        while len(store) > most:store.popitem(last=False)


def _today():
    return datetime.now(timezone(timedelta(hours=6))).date().isoformat()


def expect(db, route, token_hash):
    """Tell a remote connection which route and session it serves, before its first question."""
    if isinstance(db, RemoteConnection):
        business, user = _SESSIONS.get(token_hash, (None, None))
        db.route = route
        db.names = {'session':token_hash, 'business':business, 'user':user}


def recognise(db, actor):
    """The session was checked: keep its workspace and user as the guess for its next request."""
    if isinstance(db, RemoteConnection):
        db.names = {'session':actor.token_hash, 'business':actor.business_id, 'user':actor.user_id}
        _remember(_SESSIONS, actor.token_hash, (actor.business_id, actor.user_id), 5000)


class RemoteConnection:
    def __init__(self, url, token, *, transport=None):
        self.base = 'https://' + urlsplit(url).netloc
        self.owns_client = transport is not None
        self.client = httpx.Client(headers={'Authorization':'Bearer '+token},timeout=10,follow_redirects=False,transport=transport) if transport is not None else _shared_client(token)
        self.baton = None
        self.started = False
        self.failed = False
        self.in_transaction = False
        self.row_factory = None
        self.route, self.names = None, {}
        self.part, self.asked, self.sent_early = 0, [], False
        self.early, self.early_until = {}, 0.0

    # ---- questions sent ahead ----
    def _placeholders(self, parameters):
        """The values with this request's own identity and clock replaced, or None if anything else is text."""
        out = []
        for value in parameters:
            if isinstance(value, str):
                name = next((n for n, v in self.names.items() if v and v == value), None)
                if name is None and self.names.get('business') and value == 'workspace:'+self.names['business']:name = 'scope'
                if name is None and value == _today():name = 'today'
                if name is None:return None
                out.append(('name', name))
            elif isinstance(value, int) and not isinstance(value, bool) and abs(value-time.time()) <= 2:out.append(('name', 'now'))
            elif value is None or isinstance(value, (int, float)):out.append(('value', value))
            else:return None
        return tuple(out)

    def _filled(self, template):
        out = []
        for kind, value in template:
            if kind == 'name':
                if value == 'now':value = int(time.time())
                elif value == 'today':value = _today()
                elif value == 'scope':value = 'workspace:'+self.names['business'] if self.names.get('business') else None
                else:value = self.names.get(value)
                if value is None:return None
            out.append(value)
        return tuple(out)

    @staticmethod
    def _key(sql, parameters):
        return sql, tuple((type(v), v) for v in parameters)

    def _questions_ahead(self, asking=None):
        """This part's usual questions, once per part, without the one being asked right now."""
        if self.route is None or self.sent_early:return []
        self.sent_early = True
        out = []
        for sql, template in _HABITS.get((self.route, self.part), ()):
            values = self._filled(template)
            if values is not None and self._key(sql, values) != asking:out.append((sql, values))
        return out

    def _end_part(self):
        """A write, or the start or end of a transaction: early answers no longer hold, and the next part has its own habit."""
        if self.route is not None and self.part < _MOST_PARTS:_remember(_HABITS, (self.route, self.part), self.asked, 1500)
        self.part += 1
        self.asked, self.sent_early, self.early = [], False, {}

    def _ask(self, sql, parameters):
        key = self._key(sql, parameters)
        if self.route is not None and len(self.asked) < _MOST_QUESTIONS:
            template = self._placeholders(parameters)
            if template is not None and (sql, template) not in self.asked:self.asked.append((sql, template))
        if key in self.early and (self.in_transaction or time.monotonic() < self.early_until):
            result = self.early[key] if self.in_transaction else self.early.pop(key)
        else:
            result = self._request(_execute(sql, parameters), allow_close=not self.in_transaction, ahead=self._questions_ahead(key))['result']
            if self.in_transaction:self.early[key] = result
        return Cursor(result, self.row_factory is not None)

    def _request(self, request, *, allow_close=False, ahead=()):
        if self.failed:raise sqlite3.DatabaseError('Database stream unavailable')
        try:
            first = [{'type':'execute','stmt':{'sql':'PRAGMA foreign_keys=ON'}}] if self.baton is None and request['type']!='close' else []
            extra = [_execute(sql, values) for sql, values in ahead]
            requests = first+[request]+extra
            try:
                response=self.client.post(self.base+'/v3/pipeline',json={'baton':self.baton,'requests':requests})
            except (httpx.ConnectError,httpx.RemoteProtocolError,httpx.ReadError):
                # A pooled connection the server already closed. Nothing has started on this stream yet, so one retry is safe.
                if self.baton is not None:raise
                response=self.client.post(self.base+'/v3/pipeline',json={'baton':self.baton,'requests':requests})
            if response.status_code == 404 and self.baton is not None and not self.in_transaction and request['type'] != 'close':
                # The server closed this idle stream (for example during a long call to an outside service). No
                # transaction was open, so nothing is lost: start a fresh stream once.
                self.baton = None
                first = [{'type':'execute','stmt':{'sql':'PRAGMA foreign_keys=ON'}}]
                requests = first+[request]+extra
                response = self.client.post(self.base+'/v3/pipeline',json={'baton':None,'requests':requests})
            if not response.is_success:
                self.failed = True
                # Some proxies use 400 for an invalid or malformed JWT. Classify
                # the response without logging its text, URL, token or SQL.
                detail = response.text[:2048].lower()
                reason = ''
                if any(word in detail for word in ('token', 'jwt', 'bearer', 'auth', 'credential')):
                    reason = ', authentication'
                elif 'readonly' in detail or 'read-only' in detail or 'permission' in detail:
                    reason = ', database permissions'
                elif 'database' in detail and ('not found' in detail or 'does not exist' in detail):
                    reason = ', unknown database'
                elif any(word in detail for word in ('unsupported', 'protocol', 'version', 'pipeline')):
                    reason = ', protocol rejected'
                raise sqlite3.DatabaseError(f'Remote database operation failed (Turso HTTP {response.status_code}{reason})')
            body=response.json()
            baton=body['baton']
            if not allow_close and request['type']!='close' and not isinstance(baton,str):raise ValueError('Closed stream')
            self.baton=baton;self.started=True
            if body.get('base_url'):
                target=urlsplit(body['base_url'])
                if target.scheme!='https' or not target.hostname or not target.hostname.endswith('.turso.io') or target.username or target.password or target.port or target.query or target.fragment:
                    raise ValueError('Invalid routing URL')
                self.base=body['base_url'].rstrip('/')
            if len(body['results'])!=len(requests):raise ValueError('Invalid result count')
            if first and body['results'][0].get('type') == 'error':
                self.failed = True
                raise sqlite3.DatabaseError('Remote database operation failed (foreign key setup rejected)')
            if first and (body['results'][0]['type']!='ok' or body['results'][0]['response']['type']!='execute'):raise ValueError('Foreign key configuration failed')
            result=body['results'][len(first)]
            if result['type']=='error':
                code=result['error'].get('code','')
                if code.startswith('SQLITE_CONSTRAINT'):
                    # Constraint failure aborts the statement, not the stream. Caller rolls back.
                    raise sqlite3.IntegrityError('Database constraint rejected operation')
                self.failed = True
                reason = code if code in {'SQLITE_READONLY', 'SQLITE_AUTH', 'SQLITE_PERM', 'SQLITE_BUSY', 'SQLITE_LOCKED', 'SQLITE_ERROR'} else 'statement rejected'
                raise sqlite3.DatabaseError(f'Remote database operation failed ({reason})')
            if result['type']!='ok' or result['response']['type']!=request['type']:raise ValueError('Invalid response')
            if extra:
                self.early_until = time.monotonic()+_FRESH_SECONDS
                for (sql, values), answer in zip(ahead, body['results'][len(first)+1:]):
                    # A question that failed is simply not answered early; asked for real, it reports its own error.
                    if answer['type'] == 'ok' and answer['response']['type'] == 'execute':
                        self.early[self._key(sql, values)] = answer['response']['result']
            return result['response']
        except sqlite3.IntegrityError:
            raise
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
            # Never send a new null baton and silently continue a lost transaction.
            self.failed=True
            reason = type(error).__name__ if isinstance(error, httpx.HTTPError) else 'invalid pipeline response'
            raise sqlite3.DatabaseError(f'Remote database operation failed ({reason})') from None

    def execute(self, sql, parameters=()):
        operation=sql.lstrip().split(None,1)[0].upper()
        if operation=='SELECT':return self._ask(sql,tuple(parameters))
        if operation in {'INSERT','UPDATE','DELETE','REPLACE'} and not self.in_transaction:
            self.execute('BEGIN')
        opening, closing = operation=='BEGIN', operation in {'COMMIT','ROLLBACK','END'}
        self._end_part()
        result=self._request(_execute(sql,parameters),allow_close=operation in {'COMMIT','ROLLBACK','END'} or (not self.in_transaction and operation!='BEGIN'),
                             ahead=self._questions_ahead() if opening else ())
        if opening:self.in_transaction=True
        if closing:self.in_transaction=False
        return Cursor(result['result'],self.row_factory is not None)

    def executemany(self, sql, parameters):
        for row in parameters:self.execute(sql,row)

    def executescript(self, sql):
        self.commit()
        self._end_part()
        return self._request({'type':'sequence','sql':sql},allow_close=True)

    def commit(self):
        if self.in_transaction:self.execute('COMMIT')

    def rollback(self):
        if self.in_transaction:self.execute('ROLLBACK')

    def close(self):
        try:
            # An idle stream expires by itself, so skip the extra round trip unless a transaction is still open.
            if self.baton is not None and not self.failed and self.in_transaction:self._request({'type':'close'})
        finally:
            if not self.failed:self._end_part()
            self.failed=True
            if self.owns_client:self.client.close()

    def __enter__(self):return self

    def __exit__(self, kind, value, traceback):
        if kind is not None:
            if not self.failed:self.rollback()
        else:
            try:self.commit()
            except BaseException:
                if not self.failed:self.rollback()
                raise


def connect():
    url,token=os.environ.get('TURSO_DATABASE_URL'),os.environ.get('TURSO_AUTH_TOKEN')
    if url or token:
        parsed=urlsplit(url or '')
        if not token or parsed.scheme!='libsql' or not parsed.hostname or not parsed.hostname.endswith('.turso.io') or parsed.username or parsed.password or parsed.port or parsed.query or parsed.fragment or parsed.path not in ('','/'):
            raise sqlite3.DatabaseError('Invalid remote database configuration')
        connection=RemoteConnection(url,token)
    else:
        # Hosted platforms have ephemeral disks: starting on local SQLite there would silently lose the ledger.
        if (os.environ.get('VERCEL')=='1' or os.environ.get('RENDER')) and os.environ.get('SAFELEDGER_ALLOW_EPHEMERAL_DB')!='1':raise sqlite3.DatabaseError('Persistent database required on hosted platforms')
        connection=sqlite3.connect(os.environ.get('SAFELEDGER_DB','./safeledger.sqlite3'),timeout=5,check_same_thread=False)
    # RemoteConnection enables foreign keys in its first pipeline request.
    if not isinstance(connection,RemoteConnection):connection.execute('PRAGMA foreign_keys=ON')
    return connection
