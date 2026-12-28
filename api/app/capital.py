"""The cash gap page: one question ("what do I need, by when?") and the ways to answer it. Reading never writes.

Accepting a plan writes follow-up tasks and one signed line in the history. It moves no money, sends no message and
applies for no loan.
"""
import json
import uuid
from typing import Annotated

from cryptography.exceptions import InvalidTag
from fastapi import APIRouter, Depends
from pydantic import Field

from api.app import security as sec
from api.app.accounts import today_bd
from api.app.contracts import Contract
from api.app.receivables import customer_book, owner_transaction
from api.app.routes import db_connection, principal
from api.app.services import capital, outlook, radar, record_notes
from api.app.services.credit import records_start
from api.app.services.finance import fingerprint, snapshot
from api.app.services.receivables import open_receipts, workspace_seal, workspace_unseal

router = APIRouter(prefix='/api/capital')
LABEL = 'capital-task-v1'
TASKS = {'EARLY_COLLECTION': 'collect_early', 'RESCHEDULE_PAYMENT': 'pay_later', 'DEFER_STOCK': 'buy_later', 'LENDER_QUOTE': 'ask_lender'}


def _assess(db, business, body):
    ds = sec.runtime_dataset(db, business)
    today = max(today_bd(), ds.as_of)
    ds = ds if ds.as_of == today else ds.model_copy(update=dict(as_of=today))
    row = db.execute('SELECT reserve_minor FROM security_policies WHERE business_id=?', (business,)).fetchone()
    reserve = row[0] if row else 0
    items = radar.expected(db, business, ds, today)
    usual = outlook.outlook(ds, records_start(ds), snapshot(ds)['balance_minor'], reserve, open_receipts(db, business))
    try:
        found = capital.assess(ds, reserve, items, body, usual)
    except capital.Problem as problem:
        sec.fail(422, str(problem))
    # The same books, the same day and the same questions always give the same number. Any change gives another one.
    found['evidence_snapshot_id'] = sec.signature('capital-v1', [business, fingerprint(ds), reserve, items, body.model_dump(mode='json')])
    return ds, items, found


def _who(db, business, ds):
    """The customer or supplier behind a source id, read fresh so that a removed name is never kept in a task."""
    book = customer_book(db, business)
    people = {c['id']: c['name'] or '' for c in book['customers']}
    vendors = {i.invoice_id: i.vendor_id for i in ds.invoices}
    return {**{i.source_record_id: i.vendor_id for i in ds.invoices},
            **{e.source_record_id: vendors[e.invoice_id] for e in ds.events if e.invoice_id in vendors},
            **{r['id']: people.get(r['customer_id'], '') for r in book['receivables']}}


def _notes(db, business):
    """What the owner wrote beside an entry. It tells them which one is meant when no customer or supplier is on it."""
    return record_notes.read(db, business, sec.verified_audit(db, business))


@router.post('/assess')
def assess(body: capital.CapitalRequest, actor=Depends(principal), db=Depends(db_connection)):
    if actor.role != 'owner':
        sec.fail(403, 'OWNER_REQUIRED')
    sec.budget(db, 'capital:' + actor.user_id, 60)
    with owner_transaction(db, actor, write=False) as owner:
        ds, items, found = _assess(db, owner.business_id, body)
        who, notes = _who(db, owner.business_id, ds), _notes(db, owner.business_id)
    for option in found['options']:
        for action in option['actions']:
            action['name'] = action.get('label') or who.get(action['source_id'], '')
            action['note'] = '' if action['name'] else notes.get(action['source_id'], '')
    for pay in found['upcoming']:
        pay['vendor_id'] = who.get(pay['source_id']) or None
        pay['note'] = '' if pay['vendor_id'] else notes.get(pay['source_id'], '')
    return dict(found, simulation_only=True)


class Accept(Contract):
    request: capital.CapitalRequest
    evidence_snapshot_id: Annotated[str, Field(pattern=r'^[a-f0-9]{64}$')]
    options: Annotated[list[Annotated[str, Field(min_length=1, max_length=100)]], Field(min_length=1, max_length=13)]


def _tasks(db, business, plan=None):
    sql = "SELECT id,kind,payload_json,due_on,status FROM copilot_tasks WHERE business_id=? AND "
    rows = db.execute(sql + ("status='open'" if plan is None else 'plan_id=?') + ' ORDER BY due_on,created_at,id', (business,) + (() if plan is None else (plan,))).fetchall()
    out, who, notes = [], None, {}
    for identity, kind, payload, due, status in rows:
        data = json.loads(payload)
        if data.get('source_id'):
            if who is None:
                who, notes = _who(db, business, sec.original_dataset(db, business)), _notes(db, business)
            data['name'] = who.get(data['source_id'], '')
            data['note'] = '' if data['name'] else notes.get(data['source_id'], '')
        box = data.pop('name_enc', None)
        if box:
            try:
                data['name'] = workspace_unseal(LABEL, business, box, identity).decode()
            except (InvalidTag, ValueError):
                data['name'] = ''
        out.append(dict(id=identity, kind=kind, due_on=due, status=status, **{k: data.get(k) for k in ('source_id', 'name', 'note', 'amount_minor', 'scheduled_on', 'move_to')}))
    return out


@router.post('/accept', status_code=201)
def accept(body: Accept, actor=Depends(principal), db=Depends(db_connection)):
    with owner_transaction(db, actor) as owner:
        business, chosen = owner.business_id, sorted(set(body.options))
        plan = sec.signature('capital-plan-v1', [business, body.evidence_snapshot_id, chosen])
        if db.execute('SELECT 1 FROM gap_plans WHERE business_id=? AND id=?', (business, plan)).fetchone():
            return dict(tasks=_tasks(db, business, plan), replayed=True, simulation_only=True)
        ds, _, found = _assess(db, business, body.request)
        if found['evidence_snapshot_id'] != body.evidence_snapshot_id:
            sec.fail(409, 'FORECAST_CHANGED_REQUEST_NEW_PLAN')
        options = {o['id']: o for o in found['options']}
        if not found['gap_minor'] or not set(chosen) <= set(options):
            sec.fail(422, 'OPTION_NOT_FOUND')
        busy = {json.loads(p).get('source_id') for (p,) in db.execute("SELECT payload_json FROM copilot_tasks WHERE business_id=? AND status='open'", (business,)).fetchall()} - {None}
        now, rows = sec.now(), []
        for key in chosen:
            option = options[key]
            kind = TASKS[option['type']]
            for action in option['actions'] or [dict(source_id=None, label=option['label'], amount_minor=None)]:
                real = action['source_id'] and not action['source_id'].startswith('planned-')
                if real and action['source_id'] in busy:
                    sec.fail(409, 'COLLECTION_TASK_ALREADY_OPEN')
                identity, due = uuid.uuid4().hex, action.get('collect_by') or found['first_breach_on']
                # Asking comes before the day the money was to leave.
                due = min(due, action['scheduled_on']) if kind in ('pay_later', 'buy_later') else due
                data = {k: v for k, v in action.items() if k != 'label'} | dict(source_id=action['source_id'] if real else None)
                if action.get('label'):
                    data['name_enc'] = workspace_seal(LABEL, business, action['label'].encode(), identity)
                rows.append((identity, business, plan, kind, sec.canonical(data), max(due, ds.as_of.isoformat()), now))
        db.execute("""INSERT INTO gap_plans(id,business_id,created_at,breach_date,shortfall_minor,plan_json,status,decided_by,decided_at)
                      VALUES (?,?,?,?,?,?,'accepted',?,?)""",
                   (plan, business, now, found['first_breach_on'], found['gap_minor'],
                    sec.canonical(dict(source='capital', evidence_snapshot_id=body.evidence_snapshot_id, options=chosen)), owner.user_id, now))
        db.executemany('INSERT INTO copilot_tasks(id,business_id,plan_id,kind,payload_json,due_on,created_at) VALUES (?,?,?,?,?,?,?)', rows)
        sec.audit(db, owner, plan, 'GAP_PLAN_ACCEPTED', dict(task_count=len(rows), gap_minor=found['gap_minor'], options=[options[k]['type'] for k in chosen]))
        return dict(tasks=_tasks(db, business, plan), replayed=False, simulation_only=True)


@router.get('/tasks')
def follow_ups(actor=Depends(principal), db=Depends(db_connection)):
    with owner_transaction(db, actor, write=False) as owner:
        return dict(tasks=_tasks(db, owner.business_id), simulation_only=True)
