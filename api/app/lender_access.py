"""Owner-approved lender access: a bank or SME foundation reads a credit screening view, nothing more.

The owner names the lender, picks what it may read and for how long. The lender gets one token (czl_…), shown
once, stored only as a SHA-256 hash. The token works on the MCP endpoint and on one REST endpoint, never on the
app's own API. Every answer is an aggregate from read_cache, so lenders never trigger a full rebuild while the
data is unchanged and never see counterparties, bill numbers or single transactions.
"""
import hashlib
import json
import re
import secrets
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path as ApiPath, Request
from pydantic import Field

from api.app import read_cache
from api.app import security as sec
from api.app.contracts import Contract
from api.app.receivables import owner_transaction
from api.app.routes import db_connection, principal

router = APIRouter(prefix='/api')
PREFIX = 'czl_'
TOKEN = re.compile(r'czl_[A-Za-z0-9_-]{43}')
LIVE_LIMIT = 10
LOG_GAP = 600  # one access-log row per grant and tool every ten minutes is enough for the owner to see who looked
Scope = Literal['credit_profile', 'monthly_cash_flow', 'obligations', 'verification']
SCOPES = ('credit_profile', 'monthly_cash_flow', 'obligations', 'verification')


def schema(db):
    db.executescript("""
      CREATE TABLE IF NOT EXISTS lender_grants(id TEXT PRIMARY KEY,business_id TEXT NOT NULL,lender_name TEXT NOT NULL,
        purpose TEXT NOT NULL DEFAULT '',token_hash TEXT NOT NULL UNIQUE,scopes TEXT NOT NULL,created_by TEXT NOT NULL,
        created_at INTEGER NOT NULL,expires_at INTEGER NOT NULL,revoked_at INTEGER,reads INTEGER NOT NULL DEFAULT 0);
      CREATE INDEX IF NOT EXISTS lender_grants_workspace ON lender_grants(business_id,created_at);
      CREATE TABLE IF NOT EXISTS lender_reads(grant_id TEXT NOT NULL,business_id TEXT NOT NULL,tool TEXT NOT NULL,
        at INTEGER NOT NULL,channel TEXT NOT NULL);
      CREATE INDEX IF NOT EXISTS lender_reads_grant ON lender_reads(grant_id,tool,at);
    """)


class Grant(Contract):
    lender_name: Annotated[str, Field(min_length=2, max_length=80, pattern=r'^[^<>\x00-\x1f]+$')]
    purpose: Annotated[str, Field(max_length=160, pattern=r'^[^<>\x00-\x1f]*$')] = ''
    scopes: Annotated[list[Scope], Field(min_length=1, max_length=4)] = list(SCOPES)
    days: int = Field(default=30, strict=True, ge=1, le=90)


class Empty(Contract):
    pass


def issue(db, owner, name, purpose, scopes, days):
    """Record one grant for the owner's workspace. Call inside the owner's transaction."""
    now = sec.now()
    sec.budget(db, 'lender-grant:' + owner.user_id, 10)
    live = db.execute('SELECT COUNT(*) FROM lender_grants WHERE business_id=? AND revoked_at IS NULL AND expires_at>?',
                      (owner.business_id, now)).fetchone()[0]
    if live >= LIVE_LIMIT:
        sec.fail(409, 'LENDER_GRANT_LIMIT_REACHED')
    token = PREFIX + secrets.token_urlsafe(32)
    identity, scopes, expires = uuid.uuid4().hex, sorted(set(scopes)), now + days * 86400
    db.execute('INSERT INTO lender_grants VALUES (?,?,?,?,?,?,?,?,?,NULL,0)',
               (identity, owner.business_id, name, purpose, hashlib.sha256(token.encode()).hexdigest(),
                json.dumps(scopes), owner.user_id, now, expires))
    sec.audit(db, owner, identity, 'LENDER_ACCESS_GRANTED', dict(lender=name, scopes=scopes, days=days))
    return dict(id=identity, token=token, scopes=scopes, expires_at=expires, simulation_only=True)


@router.post('/workspace/lender-grants', status_code=201)
def create_grant(body: Grant, actor=Depends(principal), db=Depends(db_connection)):
    with owner_transaction(db, actor) as owner:
        return issue(db, owner, body.lender_name.strip(), body.purpose.strip(), body.scopes, body.days)


@router.get('/workspace/lender-grants')
def list_grants(actor=Depends(principal), db=Depends(db_connection)):
    with owner_transaction(db, actor) as owner:
        rows = db.execute("""SELECT g.id,g.lender_name,g.purpose,g.scopes,g.created_at,g.expires_at,g.revoked_at,
                                    (SELECT MAX(at) FROM lender_reads r WHERE r.grant_id=g.id),g.reads,s.status,
                                    CASE WHEN d.decision=s.status THEN d.reasons END,CASE WHEN d.decision=s.status THEN d.at END,d.asked_again
                             FROM lender_grants g LEFT JOIN lender_org_shops s ON s.grant_id=g.id
                             LEFT JOIN lender_org_decisions d ON d.grant_id=g.id WHERE g.business_id=? ORDER BY g.created_at DESC,g.id LIMIT 50""",
                          (owner.business_id,)).fetchall()
    return dict(grants=[dict(id=i, lender_name=name, purpose=purpose, scopes=json.loads(scopes), created_at=created,
                             expires_at=expires, revoked_at=revoked, last_read_at=last, reads=reads, status=status,
                             reasons=json.loads(reasons or '[]'), decided_at=decided, asked_again=bool(again))
                        for i, name, purpose, scopes, created, expires, revoked, last, reads, status, reasons, decided, again in rows],
                simulation_only=True)


@router.post('/workspace/lender-grants/{identity}/revoke')
def revoke_grant(identity: Annotated[str, ApiPath(pattern=r'^[a-f0-9]{32}$')], body: Empty,
                 actor=Depends(principal), db=Depends(db_connection)):
    with owner_transaction(db, actor) as owner:
        row = db.execute('SELECT revoked_at,lender_name FROM lender_grants WHERE business_id=? AND id=?',
                         (owner.business_id, identity)).fetchone()
        if row is None:
            sec.fail(404, 'LENDER_GRANT_NOT_FOUND')
        if row[0] is None:
            db.execute('UPDATE lender_grants SET revoked_at=? WHERE business_id=? AND id=?',
                       (sec.now(), owner.business_id, identity))
            sec.audit(db, owner, identity, 'LENDER_ACCESS_REVOKED', dict(lender=row[1]))
    return dict(revoked=True, simulation_only=True)


def revoke_all(db, business):
    db.execute('UPDATE lender_grants SET revoked_at=? WHERE business_id=? AND revoked_at IS NULL', (sec.now(), business))


def revoke_user(db, user_id):
    """Outside access dies with the owner's seat: a removed, demoted or departed owner's grants and read tokens
    stay dead even if the seat is switched back on later."""
    db.execute('UPDATE lender_grants SET revoked_at=? WHERE created_by=? AND revoked_at IS NULL', (sec.now(), user_id))
    db.execute('UPDATE api_tokens SET revoked_at=? WHERE created_by=? AND revoked_at IS NULL', (sec.now(), user_id))


def authenticate(db, digest):
    """Grant for a token hash, or 401."""
    return live_grant(db, 'token_hash', digest) or sec.fail(401, 'INVALID_OR_EXPIRED_LENDER_TOKEN')


def live_grant(db, column, value):
    """An open grant, or None. The owner who granted it must still own an open personal workspace."""
    row = db.execute(f"""SELECT g.id,g.business_id,g.scopes,g.lender_name,g.expires_at FROM lender_grants g
                        JOIN security_users u ON u.user_id=g.created_by AND u.business_id=g.business_id
                        JOIN workspace_meta w ON w.business_id=g.business_id
                        WHERE g.{column}=? AND g.revoked_at IS NULL AND g.expires_at>?
                        AND u.role='owner' AND u.active=1 AND w.kind='personal' AND w.archived_at IS NULL""",
                     (value, sec.now())).fetchone()  # column is one of our own two names, never input
    if row is None:
        return None
    sec.budget(db, 'lender-token:' + row[0], 60)
    return dict(id=row[0], business=row[1], scopes=set(json.loads(row[2])), lender=row[3], expires_at=row[4])


def note_read(db, grant, tool, channel):
    db.execute('UPDATE lender_grants SET reads=reads+1 WHERE id=?', (grant['id'],))
    if not db.execute('SELECT 1 FROM lender_reads WHERE grant_id=? AND tool=? AND at>?',
                      (grant['id'], tool, sec.now() - LOG_GAP)).fetchone():
        db.execute('INSERT INTO lender_reads VALUES (?,?,?,?,?)', (grant['id'], grant['business'], tool, sec.now(), channel))


TOOLS = {
    'credit_profile': ('credit_profile', 'Read the credit screening summary: averages, five plain checks, a screening '
                                         'band A to D (N when history is short), 30-day forecast and a suggested '
                                         'instalment ceiling. Aggregates only.'),
    'monthly_cash_flow': ('monthly_cash_flow', 'Read cleared money in and out per month for up to 12 months.'),
    'obligations': ('obligations', 'Read totals of open and overdue supplier bills and money expected in 30 days. '
                                   'No supplier names.'),
    'verification': ('verification', 'Read how the figures were checked: audit chain status and head hash, record '
                                     'count, data freshness.'),
}


def answer(facts, tool):
    # The lender's own name is not echoed: the owner typed it, and it would reach the lender's AI as if it were data.
    base = dict(currency=facts['currency'], as_of=facts['as_of'])
    if tool == 'credit_profile':
        # Bill totals have their own switch, so they are not slipped in here when the owner left that one off.
        view = {k: v for k, v in facts['credit'].items() if k != 'obligations'}
        view['checks'] = [dict(c, figure=None) if c['check'] == 'bills_paid_on_time' else c for c in view['checks']]
        view['to_improve'] = [dict(check=c['check']) if c['check'] == 'bills_paid_on_time' else c for c in view['to_improve']]
        return dict(base, **view)
    if tool == 'monthly_cash_flow':
        return dict(base, months=facts['months'])
    if tool == 'obligations':
        return dict(base, **facts['obligations'])
    return dict(base, **facts['verification'], freshness=facts['credit']['freshness'])


def tools_for(grant):
    return {name: desc for name, (scope, desc) in TOOLS.items() if scope in grant['scopes']}


def report(db, grant, channel):
    """Every view the owner allowed, in one answer, noted where the owner can see it."""
    facts, _ = read_cache.books(db, grant['business'])
    out = {tool: answer(facts, tool) for tool in TOOLS if TOOLS[tool][0] in grant['scopes']}
    note_read(db, grant, ','.join(sorted(out)), channel)
    return dict(scopes=sorted(grant['scopes']), access_expires_at=grant['expires_at'], **out)


@router.get('/lender/v1/profile')
def rest_profile(request: Request, db=Depends(db_connection)):
    """The same view for systems that do not speak MCP, such as a loan origination system."""
    from api.app.mcp_read import credential_hash
    _, digest = credential_hash(db, request, prefixes=(PREFIX,))
    db.execute('BEGIN IMMEDIATE')
    with db:
        return report(db, authenticate(db, digest), 'rest')
