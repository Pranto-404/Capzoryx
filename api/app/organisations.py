"""Accounts for banks, finance companies and SME foundations that read shops' credit views.

An organisation never finds a shop here and never searches for one. It hands out a request link; the shop owner
opens it, sees who is asking, picks what to show and for how long, and only then does the shop appear on the
organisation's desk. What the desk shows is the same totals-only answer as every other lender grant
(see lender_access), so the owner can stop it at once and sees when it was last opened.

People sign in with a normal Capzoryx account: one password, lockout and two-step system for everybody. Belonging
to an organisation gives no access to any shop's workspace.
"""
import hashlib
import json
import secrets
import uuid
from types import SimpleNamespace
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path as ApiPath
from pydantic import Field

from api.app import lender_access, profile
from api.app import security as sec
from api.app.contracts import Contract
from api.app.lender_access import SCOPES, Scope
from api.app.receivables import owner_transaction
from api.app.routes import db_connection, principal

router = APIRouter(prefix='/api')
SHOP_LIMIT = 50  # during the free pilot
MEMBER_LIMIT = 10
INVITE_DAYS = 7
CODE_LETTERS = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'  # no 0/O or 1/I/L: a code may be read out over the phone
CODE_LENGTH = 12
Name = Annotated[str, Field(min_length=2, max_length=80, pattern=r'^[^<>\x00-\x1f]+$')]
Code = Annotated[str, Field(min_length=CODE_LENGTH, max_length=CODE_LENGTH, pattern=f'^[{CODE_LETTERS}]+$')]
Id = Annotated[str, ApiPath(pattern=r'^[a-f0-9]{32}$')]
Status = Literal['new', 'reviewing', 'agreed', 'declined']
# Said to the owner in plain words. Who the owner is, where they live or what they believe is not on the list, on purpose.
Reason = Literal['thin_history', 'uneven_income', 'no_surplus', 'loss_months', 'cash_short', 'overdue_bills', 'amount_too_big',
                 'papers_missing', 'outside_programme']


def schema(db):
    db.executescript("""
      CREATE TABLE IF NOT EXISTS lender_orgs(id TEXT PRIMARY KEY,name TEXT NOT NULL,kind TEXT NOT NULL,
        share_code TEXT NOT NULL UNIQUE,two_step INTEGER NOT NULL DEFAULT 0,created_at INTEGER NOT NULL,closed_at INTEGER);
      CREATE TABLE IF NOT EXISTS lender_org_members(account_id TEXT PRIMARY KEY,org_id TEXT NOT NULL,role TEXT NOT NULL,
        joined_at INTEGER NOT NULL);
      CREATE INDEX IF NOT EXISTS lender_org_members_org ON lender_org_members(org_id);
      CREATE TABLE IF NOT EXISTS lender_org_invites(code_hash TEXT PRIMARY KEY,org_id TEXT NOT NULL,expires_at INTEGER NOT NULL);
      CREATE TABLE IF NOT EXISTS lender_org_shops(grant_id TEXT PRIMARY KEY,org_id TEXT NOT NULL,shop_name TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'new');
      CREATE INDEX IF NOT EXISTS lender_org_shops_org ON lender_org_shops(org_id);
      CREATE TABLE IF NOT EXISTS lender_org_decisions(grant_id TEXT PRIMARY KEY,decision TEXT NOT NULL,reasons TEXT NOT NULL,
        account_id TEXT NOT NULL,at INTEGER NOT NULL,asked_again INTEGER NOT NULL DEFAULT 0);
      CREATE TABLE IF NOT EXISTS lender_org_log(org_id TEXT NOT NULL,at INTEGER NOT NULL,account_id TEXT NOT NULL,
        action TEXT NOT NULL,detail TEXT NOT NULL);
      CREATE INDEX IF NOT EXISTS lender_org_log_org ON lender_org_log(org_id,at);
    """)


class NewOrganisation(Contract):
    name: Name
    kind: Literal['bank', 'finance_company', 'microfinance', 'foundation', 'other']


class ShareCode(Contract):
    code: Code


class ShopGrant(ShareCode):
    shop_name: Name
    scopes: Annotated[list[Scope], Field(min_length=1, max_length=4)] = list(SCOPES)
    days: int = Field(default=30, strict=True, ge=1, le=90)


class Invite(Contract):
    code: Annotated[str, Field(min_length=20, max_length=100)]


class TwoStep(Contract):
    required: bool = Field(strict=True)


class Progress(Contract):
    status: Status
    reasons: Annotated[list[Reason], Field(max_length=4)] = []
    decided_by_person: bool = Field(default=False, strict=True)


class Member(Contract):
    username: Annotated[str, Field(min_length=1, max_length=64)]


class Empty(Contract):
    pass


# ---------- who is asking ----------
def account_of(db, actor):
    row = db.execute('SELECT account_id FROM account_members WHERE user_id=?', (actor.user_id,)).fetchone()
    return row[0] if row else sec.fail(403, 'ACCOUNT_REQUIRED')


def membership(db, account):
    row = db.execute("""SELECT o.id,o.name,o.kind,o.share_code,o.two_step,m.role FROM lender_org_members m
                        JOIN lender_orgs o ON o.id=m.org_id AND o.closed_at IS NULL WHERE m.account_id=?""",
                     (account,)).fetchone()
    return row and dict(zip(('id', 'name', 'kind', 'share_code', 'two_step', 'role'), row), account=account)


def member(db, actor, admin=False):
    """The caller's organisation, checked again inside the transaction that uses it."""
    sec.recheck(db, actor)
    org = membership(db, account_of(db, actor)) or sec.fail(404, 'ORGANISATION_REQUIRED')
    if org['two_step'] and not profile.mfa_enabled(db, org['account']):
        sec.fail(403, 'ORGANISATION_NEEDS_TWO_STEP')
    if admin and org['role'] != 'admin':
        sec.fail(403, 'ORGANISATION_ADMIN_REQUIRED')
    return org


def log(db, org, action, detail=''):
    db.execute('INSERT INTO lender_org_log VALUES (?,?,?,?,?)', (org['id'], sec.now(), org['account'], action, detail))


def new_code():
    return ''.join(secrets.choice(CODE_LETTERS) for _ in range(CODE_LENGTH))


def live_shops(db, org_id):
    return db.execute("""SELECT s.grant_id,s.shop_name,s.status,g.created_at,g.expires_at,g.business_id
                         FROM lender_org_shops s JOIN lender_grants g ON g.id=s.grant_id
                         WHERE s.org_id=? AND g.revoked_at IS NULL AND g.expires_at>? ORDER BY g.created_at DESC,s.grant_id""",
                      (org_id, sec.now())).fetchall()


# ---------- the organisation's side ----------
@router.get('/organisation')
def show(actor=Depends(principal), db=Depends(db_connection)):
    account = account_of(db, actor)
    org = membership(db, account)
    if org is None:
        return dict(organisation=None, simulation_only=True)
    two_step = profile.mfa_enabled(db, account)
    view = dict(name=org['name'], kind=org['kind'], role=org['role'], two_step_required=bool(org['two_step']),
                two_step_on=two_step, shop_limit=SHOP_LIMIT)
    if org['two_step'] and not two_step:
        return dict(organisation=view, simulation_only=True)
    decided = {i: (json.loads(reasons), at, bool(again)) for i, reasons, at, again in db.execute(
        '''SELECT d.grant_id,d.reasons,d.at,d.asked_again FROM lender_org_decisions d JOIN lender_org_shops s ON s.grant_id=d.grant_id
           WHERE s.org_id=?''', (org['id'],)).fetchall()}
    view.update(share_code=org['share_code'], shops=[
        dict(id=i, name=name, status=status, shared_at=at, expires_at=ends,
             reasons=decided[i][0] if i in decided and status == 'declined' else [], asked_again=i in decided and decided[i][2])
        for i, name, status, at, ends, _ in live_shops(db, org['id'])])
    if org['role'] == 'admin':
        view['members'] = [dict(username=name, role=role, two_step=bool(on)) for name, role, on in db.execute(
            """SELECT a.username,m.role,(SELECT enabled FROM account_mfa f WHERE f.account_id=m.account_id)
               FROM lender_org_members m JOIN auth_accounts a ON a.account_id=m.account_id
               WHERE m.org_id=? ORDER BY m.joined_at,a.username""", (org['id'],)).fetchall()]
        view['log'] = [dict(at=at, username=name, action=action, detail=detail) for at, name, action, detail in db.execute(
            """SELECT l.at,a.username,l.action,l.detail FROM lender_org_log l JOIN auth_accounts a ON a.account_id=l.account_id
               WHERE l.org_id=? ORDER BY l.at DESC,l.rowid DESC LIMIT 30""", (org['id'],)).fetchall()]
    return dict(organisation=view, simulation_only=True)


@router.post('/organisation', status_code=201)
def create(body: NewOrganisation, actor=Depends(principal), db=Depends(db_connection)):
    with sec.transaction(db):
        sec.recheck(db, actor)
        account = account_of(db, actor)
        sec.budget(db, 'organisation-new:' + account, 3)
        if membership(db, account):
            sec.fail(409, 'ALREADY_IN_AN_ORGANISATION')
        org = dict(id=uuid.uuid4().hex, account=account)
        db.execute('INSERT INTO lender_orgs VALUES (?,?,?,?,0,?,NULL)',
                   (org['id'], body.name.strip(), body.kind, new_code(), sec.now()))
        db.execute("INSERT OR REPLACE INTO lender_org_members VALUES (?,?,'admin',?)", (account, org['id'], sec.now()))
        log(db, org, 'created')
    return dict(simulation_only=True)


@router.get('/organisation/shops/{identity}')
def shop_report(identity: Id, actor=Depends(principal), db=Depends(db_connection)):
    with sec.transaction(db):
        org = member(db, actor)
        row = db.execute('SELECT shop_name FROM lender_org_shops WHERE grant_id=? AND org_id=?', (identity, org['id'])).fetchone()
        grant = row and lender_access.live_grant(db, 'id', identity)
        if not grant:
            sec.fail(404, 'SHOP_NOT_SHARED')
        if not db.execute("SELECT 1 FROM lender_org_log WHERE org_id=? AND account_id=? AND action='opened' AND detail=? AND at>?",
                          (org['id'], org['account'], row[0], sec.now() - lender_access.LOG_GAP)).fetchone():
            log(db, org, 'opened', row[0])
        return dict(lender_access.report(db, grant, 'organisation'), simulation_only=True)


@router.post('/organisation/shops/{identity}/status')
def set_status(identity: Id, body: Progress, actor=Depends(principal), db=Depends(db_connection)):
    with sec.transaction(db):
        org = member(db, actor)
        shop = next((s for s in live_shops(db, org['id']) if s[0] == identity), None) or sec.fail(404, 'SHOP_NOT_SHARED')
        if body.status in ('agreed', 'declined'):
            # The desk only screens. A yes or a no is somebody's decision, and a no owes the owner its reasons.
            if not body.decided_by_person:
                sec.fail(422, 'A_PERSON_MUST_DECIDE')
            if body.status == 'declined' and not body.reasons:
                sec.fail(422, 'DECLINE_REASON_REQUIRED')
            db.execute('''INSERT INTO lender_org_decisions(grant_id,decision,reasons,account_id,at) VALUES (?,?,?,?,?) ON CONFLICT(grant_id)
                          DO UPDATE SET decision=excluded.decision,reasons=excluded.reasons,account_id=excluded.account_id,at=excluded.at''',
                       (identity, body.status, json.dumps(sorted(set(body.reasons)) if body.status == 'declined' else []), org['account'], sec.now()))
            # The table keeps the latest answer. The owner's signed history keeps every one, under the organisation's name only.
            sec.audit(db, SimpleNamespace(business_id=shop[5], user_id='organisation:' + org['id']), identity, 'LENDER_DECIDED',
                      dict(lender=org['name'], decision=body.status, reasons=sorted(set(body.reasons)) if body.status == 'declined' else [], decided_by_person=True))
        db.execute('UPDATE lender_org_shops SET status=? WHERE grant_id=?', (body.status, identity))
        log(db, org, body.status, shop[1])
    return dict(simulation_only=True)


@router.post('/organisation/code')
def change_code(body: Empty, actor=Depends(principal), db=Depends(db_connection)):
    """A new request link. The old one stops working; shops that already shared stay."""
    with sec.transaction(db):
        org = member(db, actor, admin=True)
        db.execute('UPDATE lender_orgs SET share_code=? WHERE id=?', (new_code(), org['id']))
        log(db, org, 'new_link')
    return dict(simulation_only=True)


@router.post('/organisation/two-step')
def two_step(body: TwoStep, actor=Depends(principal), db=Depends(db_connection)):
    with sec.transaction(db):
        org = member(db, actor, admin=True)
        if body.required and not profile.mfa_enabled(db, org['account']):
            sec.fail(409, 'TURN_ON_YOUR_OWN_TWO_STEP_FIRST')  # or the admin would lock themselves out
        db.execute('UPDATE lender_orgs SET two_step=? WHERE id=?', (int(body.required), org['id']))
        log(db, org, 'two_step_on' if body.required else 'two_step_off')
    return dict(simulation_only=True)


@router.post('/organisation/invites', status_code=201)
def invite(body: Empty, actor=Depends(principal), db=Depends(db_connection)):
    with sec.transaction(db):
        org = member(db, actor, admin=True)
        sec.budget(db, 'organisation-invite:' + org['id'], 10)
        code, now = secrets.token_urlsafe(24), sec.now()
        db.execute('DELETE FROM lender_org_invites WHERE expires_at<=?', (now,))
        db.execute('INSERT INTO lender_org_invites VALUES (?,?,?)',
                   (hashlib.sha256(code.encode()).hexdigest(), org['id'], now + INVITE_DAYS * 86400))
        log(db, org, 'invited')
    return dict(code=code, simulation_only=True)


@router.post('/organisation/join')
def join(body: Invite, actor=Depends(principal), db=Depends(db_connection)):
    with sec.transaction(db):
        sec.recheck(db, actor)
        account = account_of(db, actor)
        sec.budget(db, 'organisation-join:' + account, 10)
        if membership(db, account):
            sec.fail(409, 'ALREADY_IN_AN_ORGANISATION')
        digest = hashlib.sha256(body.code.encode()).hexdigest()
        row = db.execute("""SELECT i.org_id,(SELECT COUNT(*) FROM lender_org_members m WHERE m.org_id=i.org_id)
                            FROM lender_org_invites i JOIN lender_orgs o ON o.id=i.org_id AND o.closed_at IS NULL
                            WHERE i.code_hash=? AND i.expires_at>?""", (digest, sec.now())).fetchone()
        if row is None:
            sec.fail(409, 'INVITATION_INVALID_OR_EXPIRED')
        if row[1] >= MEMBER_LIMIT:
            sec.fail(409, 'ORGANISATION_MEMBER_LIMIT_REACHED')
        db.execute('DELETE FROM lender_org_invites WHERE code_hash=?', (digest,))
        db.execute("INSERT OR REPLACE INTO lender_org_members VALUES (?,?,'officer',?)", (account, row[0], sec.now()))
        log(db, dict(id=row[0], account=account), 'joined')
    return dict(simulation_only=True)


@router.post('/organisation/members/remove')
def remove(body: Member, actor=Depends(principal), db=Depends(db_connection)):
    with sec.transaction(db):
        org = member(db, actor, admin=True)
        row = db.execute("""SELECT m.account_id,a.username FROM lender_org_members m JOIN auth_accounts a ON a.account_id=m.account_id
                            WHERE m.org_id=? AND a.username=? COLLATE NOCASE AND m.role<>'admin'""",
                         (org['id'], body.username)).fetchone() or sec.fail(404, 'MEMBER_NOT_FOUND')
        db.execute('DELETE FROM lender_org_members WHERE account_id=?', (row[0],))
        log(db, org, 'removed', row[1])
    return dict(simulation_only=True)


@router.post('/organisation/leave')
def leave(body: Empty, actor=Depends(principal), db=Depends(db_connection)):
    """An officer leaves alone. When the admin leaves, the organisation closes and every shop's access ends with it."""
    with sec.transaction(db):
        sec.recheck(db, actor)
        org = membership(db, account_of(db, actor)) or sec.fail(404, 'ORGANISATION_REQUIRED')
        log(db, org, 'left')
        if org['role'] != 'admin':
            db.execute('DELETE FROM lender_org_members WHERE account_id=?', (org['account'],))
        else:
            now = sec.now()
            db.execute("""UPDATE lender_grants SET revoked_at=? WHERE revoked_at IS NULL
                          AND id IN (SELECT grant_id FROM lender_org_shops WHERE org_id=?)""", (now, org['id']))
            db.execute('UPDATE lender_orgs SET closed_at=? WHERE id=?', (now, org['id']))
            db.execute('DELETE FROM lender_org_members WHERE org_id=?', (org['id'],))
            db.execute('DELETE FROM lender_org_invites WHERE org_id=?', (org['id'],))
    return dict(simulation_only=True)


# ---------- the shop owner's side ----------
def by_code(db, code):
    return db.execute('SELECT id,name,kind,created_at FROM lender_orgs WHERE share_code=? AND closed_at IS NULL',
                      (code,)).fetchone() or sec.fail(404, 'ORGANISATION_NOT_FOUND')


@router.post('/workspace/organisation-preview')
def preview(body: ShareCode, actor=Depends(principal), db=Depends(db_connection)):
    """Who is asking, before the owner agrees to anything."""
    if actor.role != 'owner':
        sec.fail(403, 'OWNER_REQUIRED')
    sec.budget(db, 'organisation-preview:' + actor.user_id, 10)
    _, name, kind, created = by_code(db, body.code)
    return dict(name=name, kind=kind, created_at=created, simulation_only=True)


@router.post('/workspace/organisation-grants', status_code=201)
def share(body: ShopGrant, actor=Depends(principal), db=Depends(db_connection)):
    with owner_transaction(db, actor) as owner:
        org_id, name, _, _ = by_code(db, body.code)
        shops = live_shops(db, org_id)
        if any(s[5] == owner.business_id for s in shops):
            sec.fail(409, 'ALREADY_SHARED_WITH_ORGANISATION')
        if len(shops) >= SHOP_LIMIT:
            sec.fail(409, 'ORGANISATION_SHOP_LIMIT_REACHED')
        made = lender_access.issue(db, owner, name, '', body.scopes, body.days)
        db.execute("INSERT INTO lender_org_shops VALUES (?,?,?,'new')", (made['id'], org_id, body.shop_name.strip()))
    # The key made with every grant is not returned: only the organisation's signed-in people can open this one.
    return dict(id=made['id'], expires_at=made['expires_at'], simulation_only=True)


@router.post('/workspace/organisation-grants/{identity}/ask-again')
def ask_again(identity: Id, body: Empty, actor=Depends(principal), db=Depends(db_connection)):
    """One more look by a person after a no. The owner may ask once for each time they shared."""
    with owner_transaction(db, actor) as owner:
        row = db.execute("""SELECT s.status,d.asked_again,g.lender_name FROM lender_grants g JOIN lender_org_shops s ON s.grant_id=g.id
                            LEFT JOIN lender_org_decisions d ON d.grant_id=g.id
                            WHERE g.id=? AND g.business_id=? AND g.revoked_at IS NULL AND g.expires_at>?""",
                         (identity, owner.business_id, sec.now())).fetchone() or sec.fail(404, 'LENDER_GRANT_NOT_FOUND')
        if row[0] != 'declined' or row[1]:
            sec.fail(409, 'CANNOT_ASK_AGAIN')
        # Shops declined before reasons were kept have no row yet.
        db.execute("INSERT INTO lender_org_decisions(grant_id,decision,reasons,account_id,at,asked_again) VALUES (?,'declined','[]','',?,1) ON CONFLICT(grant_id) DO UPDATE SET asked_again=1", (identity, sec.now()))
        db.execute("UPDATE lender_org_shops SET status='new' WHERE grant_id=?", (identity,))
        sec.audit(db, owner, identity, 'LENDER_ASKED_AGAIN', dict(lender=row[2]))
    return dict(simulation_only=True)
