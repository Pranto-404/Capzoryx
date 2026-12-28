"""Owner pages for the money questions beyond the day's books: usual trade, entries to check, saving, paying abroad.

The sums live in services/ and know nothing about people or databases. This file only checks who is asking, reads
the books and writes down what the owner decided. Nothing here moves money, and no model has a part in it.
"""
import json
import uuid
from datetime import date, timedelta
from decimal import Decimal
from statistics import mean
from typing import Annotated, Literal

from cryptography.exceptions import InvalidTag
from fastapi import APIRouter, Depends, Path as ApiPath
from pydantic import Field

from api.app import fx, read_cache, shop
from api.app import security as sec
from api.app.accounts import today_bd
from api.app.contracts import Contract, Minor, ScenarioRequest
from api.app.currencies import CURRENCIES, scale
from api.app.receivables import owner_transaction
from api.app.routes import db_connection, principal
from api.app.services import abroad, completeness, names, outlook, plan, watch
from api.app.services.credit import monthly_cash_flow, records_start
from api.app.services.finance import CashAdjustment, project_cashflow, snapshot
from api.app.services.receivables import open_receipts, workspace_seal, workspace_unseal

router = APIRouter(prefix='/api')
Id = Annotated[str, ApiPath(pattern=r'^[a-f0-9]{32}$')]
SAVED_LIMIT = 50
LABEL = 'abroad-payment-v1'


def schema(db):
    db.executescript("""
      CREATE TABLE IF NOT EXISTS abroad_payments(id TEXT PRIMARY KEY,business_id TEXT NOT NULL,data_enc TEXT NOT NULL,
        created_at INTEGER NOT NULL,closed_at INTEGER);
      CREATE INDEX IF NOT EXISTS abroad_payments_by_business ON abroad_payments(business_id,created_at);
    """)


def erase(db, business):
    db.execute('DELETE FROM abroad_payments WHERE business_id=?', (business,))
    db.execute('DELETE FROM watch_cases WHERE business_id=?', (business,))


def _policy(db, business):
    row = db.execute('SELECT reserve_minor,payment_limit_minor FROM security_policies WHERE business_id=?', (business,)).fetchone()
    return (row[0], row[1]) if row else (0, 0)


# ---------- usual trade ----------

@router.get('/cashflow/outlook')
def usual_trade(actor=Depends(principal), db=Depends(db_connection)):
    with owner_transaction(db, actor, write=False) as owner:
        ds = sec.runtime_dataset(db, owner.business_id)
        reserve, _ = _policy(db, owner.business_id)
        receipts = open_receipts(db, owner.business_id)
    start = records_start(ds)
    return dict(outlook.outlook(ds, start, snapshot(ds)['balance_minor'], reserve, receipts), currency=ds.currency, reserve_minor=reserve,
                as_of=ds.as_of.isoformat(), simulation_only=True)


# ---------- entries to check ----------

class Verdict(Contract):
    state: Literal['fine', 'checking', 'wrong']


def _findings(db, business):
    ds = sec.runtime_dataset(db, business)
    _, limit = _policy(db, business)
    decided, answers, held = {}, {}, {}
    for key, kind, state, at, bills in db.execute('SELECT case_id,kind,state,decided_at,invoice_ids FROM watch_cases WHERE business_id=?', (business,)).fetchall():
        decided[key] = (state, at)
        if state != 'fine':
            held[key] = (kind, json.loads(bills))
        answers.setdefault(kind, {}).setdefault(state, 0)
        answers[kind][state] += 1
    found = watch.look(ds, limit, answers)
    if any(key not in {c['id'] for c in found} for key in decided):
        # An answer that made a rule less strict must not make the answered entry vanish from the page.
        known = {c['id'] for c in found}
        found += [c for c in watch.look(ds, limit) if c['id'] in decided and c['id'] not in known]
        # A changed limit or ninety days can end a finding. Whatever the owner is still holding stays, or nobody could let it go.
        known = {c['id'] for c in found}
        issued = {i.invoice_id: i for i in ds.invoices if i.status == 'open'}
        for key, (kind, bills) in held.items():
            group = [issued[i] for i in bills if i in issued]
            if key not in known and group:
                found.append(dict(id=key, kind=kind, level='look', amount_minor=sum(i.amount_minor for i in group), kept=True,
                                  source_ids=sorted(i.source_record_id for i in group), invoice_ids=sorted(i.invoice_id for i in group),
                                  facts=dict(name=group[0].vendor_id, count=len(group)), on=max(i.issued_on for i in group).isoformat()))
        found.sort(key=lambda c: (c['on'], c['level'] == 'high', c['amount_minor']), reverse=True)
    for case in found:
        case['state'], case['decided_at'] = decided.get(case['id'], ('open', None))
    return ds, found, answers


@router.get('/watch')
def entries_to_check(actor=Depends(principal), db=Depends(db_connection)):
    with owner_transaction(db, actor, write=False) as owner:
        ds, found, answers = _findings(db, owner.business_id)
    settled = {s: sum(a.get(s, 0) for a in answers.values()) for s in ('fine', 'checking', 'wrong')}
    return dict(cases=found, answers=settled, by_kind={k: dict(answers.get(k, {}), steps=watch.steps(answers.get(k, {})) if k in watch.LEARNING else 0) for k in watch.KINDS},
                records=len(ds.events) + len(ds.invoices), window_days=watch.WINDOW, spending=watch.drift(ds), currency=ds.currency, simulation_only=True)


@router.get('/watch/completeness')
def how_complete(actor=Depends(principal), db=Depends(db_connection)):
    """What is missing or doubtful in the books, counted. Nothing is changed."""
    with owner_transaction(db, actor, write=False) as owner:
        ds, cases, _ = _findings(db, owner.business_id)
        reserve, _ = _policy(db, owner.business_id)
        dues = [(date.fromisoformat(d), a) for d, a in db.execute('SELECT due_on,open_minor FROM receivable_balances WHERE business_id=? AND open_minor>0', (owner.business_id,)).fetchall()]
        drafts = db.execute("SELECT COUNT(*) FROM payment_events WHERE business_id=? AND status='new'", (owner.business_id,)).fetchone()[0]
    usual = outlook.outlook(ds, records_start(ds), snapshot(ds)['balance_minor'], reserve)
    return dict(completeness.completeness(ds, usual, cases, dues, drafts), currency=ds.currency, simulation_only=True)


@router.post('/watch/{identity}')
def decide(identity: Id, body: Verdict, actor=Depends(principal), db=Depends(db_connection)):
    """The owner's answer. 'Checking' and 'wrong' hold the bill: it cannot be paid from the app until this changes."""
    with owner_transaction(db, actor) as owner:
        _, found, _ = _findings(db, owner.business_id)
        case = next((c for c in found if c['id'] == identity), None) or sec.fail(404, 'FINDING_NOT_FOUND')
        db.execute("""INSERT INTO watch_cases VALUES (?,?,?,?,?,?,?) ON CONFLICT(business_id,case_id)
                      DO UPDATE SET state=excluded.state,invoice_ids=excluded.invoice_ids,decided_by=excluded.decided_by,decided_at=excluded.decided_at""",
                   (owner.business_id, identity, case['kind'], body.state, json.dumps(case['invoice_ids']), owner.user_id, sec.now()))
        sec.audit(db, owner, identity, 'ENTRY_CHECKED', dict(finding=case['kind'], decision=body.state, before=case['state'], source_ids=case['source_ids']))
    return dict(state=body.state, simulation_only=True)


# ---------- a savings plan ----------

def _means(db, owner):
    ds = sec.runtime_dataset(db, owner.business_id)
    reserve, _ = _policy(db, owner.business_id)
    full = [m for m in monthly_cash_flow(ds) if not m['partial'] and m['record_count']]
    spent = round(mean(m['expenses_minor'] for m in full)) if full else 0
    left = round(mean(m['net_minor'] for m in full)) if full else 0
    free = snapshot(ds)['balance_minor'] - reserve - shop.set_aside(db, owner.business_id)
    return ds, dict(full_months=len(full), expenses_minor=spent, surplus_minor=left, spare_minor=free)


@router.get('/plan/basis')
def plan_basis(actor=Depends(principal), db=Depends(db_connection)):
    with owner_transaction(db, actor, write=False) as owner:
        ds, means = _means(db, owner)
    years = plan.HISTORY if ds.currency == 'BDT' else ()
    return dict(means, currency=ds.currency, history=[dict(year=y, inflation_bps=i, deposit_bps=d, shares_bps=s) for y, i, d, s in years],
                source=plan.HISTORY_SOURCE if years else None, simulation_only=True)


@router.post('/plan/savings')
def savings_plan(body: plan.PlanRequest, actor=Depends(principal), db=Depends(db_connection)):
    if not body.risky_low_bps <= body.risky_mid_bps <= body.risky_high_bps:
        sec.fail(422, 'RATES_OUT_OF_ORDER')
    with owner_transaction(db, actor, write=False) as owner:
        ds, means = _means(db, owner)
    full = means.pop('full_months')
    # The real years are Bangladesh's, in taka. They would say nothing about a plan in another money.
    known = means if full else {**means, 'surplus_minor': None}  # nothing is not the same as an average of zero
    return dict(plan.build(body, history=ds.currency == 'BDT', **known), full_months=full, basis=means, currency=ds.currency, simulation_only=True)


# ---------- paying abroad ----------

class SaveAbroad(abroad.AbroadRequest):
    route: Annotated[str, Field(min_length=1, max_length=60)]
    checked_by_person: bool = Field(default=False, strict=True)


class DoneAbroad(Contract):
    paid_minor: Minor
    arrived_minor: Minor


def _compare(db, business, body, mid, rate):
    ds = sec.runtime_dataset(db, business)
    if ds.as_of < today_bd():  # imported books keep their own date until something new is written down
        ds = ds.model_copy(update=dict(as_of=today_bd()))
    first, last = ds.as_of + timedelta(days=1), ds.as_of + timedelta(days=30)
    if not today_bd() <= body.pay_on <= last:
        sec.fail(422, 'PAY_DAY_WITHIN_30_DAYS')
    if len({q.label for q in body.quotes}) != len(body.quotes):
        sec.fail(422, 'ROUTE_NAMES_MUST_DIFFER')
    reserve, _ = _policy(db, business)
    receipts, request = open_receipts(db, business), ScenarioRequest(as_of=ds.as_of, horizon_days=30, reserve_minor=reserve)

    kept = [_open(business, i, box) for i, box in db.execute('SELECT id,data_enc FROM abroad_payments WHERE business_id=? AND closed_at IS NULL', (business,)).fetchall()]
    before = [CashAdjustment(min(last, max(first, date.fromisoformat(p['pay_on']))), 'outflow', p['total_minor'], 'abroad') for p in kept]

    def room(day, amount):
        out = project_cashflow(ds, request, receipts, [*before, CashAdjustment(max(first, day), 'outflow', amount, 'abroad')])
        return out['minimum_balance_minor'], out['first_shortfall_on'] is None and out['opening_balance_minor'] >= reserve, out['first_shortfall_on']
    found = abroad.compare(body, mid=mid, home_scale=scale(ds.currency), foreign_scale=scale(body.currency), room=room)
    return dict(found, screen=abroad.screen(body, names.check(body.payee)), rate=rate, home_currency=ds.currency, currency=body.currency,
                arrive_minor=body.arrive_minor, reserve_minor=reserve,
                kept_count=len(kept), kept_minor=sum(p['total_minor'] for p in kept))


def _middle(db, actor, currency):
    """The market's middle rate, fetched before any lock is taken. Without it the routes are still compared, only the margin is not shown."""
    if actor.role != 'owner':
        sec.fail(403, 'OWNER_REQUIRED')
    sec.budget(db, 'abroad:' + actor.user_id, 30)
    row = db.execute("SELECT json_extract(payload,'$.currency') FROM financial_datasets WHERE business_id=?", (actor.business_id,)).fetchone()
    home = row and row[0]
    if home not in CURRENCIES:
        return None, None
    if home == currency:
        return Decimal(1), dict(value='1', source=None, as_of=None, stale=False)
    try:
        rates, source, as_of, stale = fx.load_rates()
        value = fx.pair_rate(rates, currency, home)
    except sec.PolicyError:
        return None, None
    return Decimal(value), dict(value=value, source=source, as_of=as_of, stale=stale)


@router.post('/abroad/compare')
def compare_routes(body: abroad.AbroadRequest, actor=Depends(principal), db=Depends(db_connection)):
    mid, rate = _middle(db, actor, body.currency)
    with owner_transaction(db, actor, write=False) as owner:
        return dict(_compare(db, owner.business_id, body, mid, rate), simulation_only=True)


@router.post('/abroad/payments', status_code=201)
def save_route(body: SaveAbroad, actor=Depends(principal), db=Depends(db_connection)):
    """Keep the chosen route, so that what really happened can be held against it."""
    mid, rate = _middle(db, actor, body.currency)
    with owner_transaction(db, actor) as owner:
        if db.execute('SELECT COUNT(*) FROM abroad_payments WHERE business_id=?', (owner.business_id,)).fetchone()[0] >= SAVED_LIMIT:
            sec.fail(409, 'ABROAD_LIMIT_REACHED')
        found = _compare(db, owner.business_id, body, mid, rate)
        route = next((r for r in found['routes'] if r['label'] == body.route), None) or sec.fail(422, 'ROUTE_NOT_FOUND')
        if found['screen']['state'] in ('stop', 'unread') and not body.checked_by_person:
            sec.fail(409, 'PERSON_MUST_CHECK_FIRST')
        identity = uuid.uuid4().hex
        data = dict(payee=body.payee, country=body.country, currency=body.currency, arrive_minor=body.arrive_minor, pay_on=str(body.pay_on),
                    route=route['label'], total_minor=route['total_minor'], lands_by=route['lands_by'], screen=found['screen']['state'],
                    list_date=found['screen']['name_check']['list_date'], done=None)
        db.execute('INSERT INTO abroad_payments VALUES (?,?,?,?,NULL)',
                   (identity, owner.business_id, workspace_seal(LABEL, owner.business_id, sec.canonical(data).encode(), identity), sec.now()))
        # The name stays sealed; the log keeps only what was decided and on which list.
        sec.audit(db, owner, identity, 'ABROAD_PLANNED', dict(total_minor=route['total_minor'], arrive_minor=body.arrive_minor, currency=body.currency,
                                                              screen=data['screen'], list_date=data['list_date'], checked_by_person=body.checked_by_person))
    return dict(id=identity, simulation_only=True)


def _open(business, identity, box):
    try:
        return json.loads(workspace_unseal(LABEL, business, box, identity))
    except (InvalidTag, ValueError):
        sec.fail(409, 'ABROAD_PAYMENT_UNREADABLE')


@router.get('/abroad/payments')
def saved_routes(actor=Depends(principal), db=Depends(db_connection)):
    with owner_transaction(db, actor, write=False) as owner:
        rows = db.execute('SELECT id,data_enc,created_at,closed_at FROM abroad_payments WHERE business_id=? ORDER BY created_at DESC,rowid DESC',
                          (owner.business_id,)).fetchall()
        return dict(payments=[dict(_open(owner.business_id, i, box), id=i, created_at=at, closed_at=closed) for i, box, at, closed in rows],
                    simulation_only=True)


@router.post('/abroad/payments/{identity}/done')
def finish_route(identity: Id, body: DoneAbroad, actor=Depends(principal), db=Depends(db_connection)):
    with owner_transaction(db, actor) as owner:
        row = db.execute('SELECT data_enc,closed_at FROM abroad_payments WHERE business_id=? AND id=?', (owner.business_id, identity)).fetchone()
        if row is None:
            sec.fail(404, 'ABROAD_PAYMENT_NOT_FOUND')
        if row[1]:
            sec.fail(409, 'ABROAD_PAYMENT_ALREADY_CLOSED')
        data = _open(owner.business_id, identity, row[0])
        data['done'] = dict(paid_minor=body.paid_minor, arrived_minor=body.arrived_minor,
                            **abroad.settle(data['total_minor'], data['arrive_minor'], body.paid_minor, body.arrived_minor))
        db.execute('UPDATE abroad_payments SET data_enc=?,closed_at=? WHERE business_id=? AND id=?',
                   (workspace_seal(LABEL, owner.business_id, sec.canonical(data).encode(), identity), sec.now(), owner.business_id, identity))
        sec.audit(db, owner, identity, 'ABROAD_SETTLED', data['done'])
    return dict(data['done'], simulation_only=True)


# ---------- how a lender would read these books ----------

@router.get('/workspace/credit-view')
def credit_view(actor=Depends(principal), db=Depends(db_connection)):
    """The owner sees the same page a lender would, before deciding whether to share it."""
    with owner_transaction(db, actor) as owner:
        facts, _ = read_cache.books(db, owner.business_id)
    return dict(facts['credit'], simulation_only=True)
