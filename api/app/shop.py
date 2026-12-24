"""The shop floor: money at the counter, money taken home, goal boxes, stock shelves and the month in six cards.

Goal boxes set money aside inside the business. They never change the books; they lower the cash shown as free.
Counter sales, home money and planned refills are real entries in the same signed books as every other record, so the
balance and the forecast always agree with them and the owner can correct them in the usual place.
Names of goals and items are sealed with the workspace key. Only the owner can open this module.
"""
import json
import uuid
from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import Field

from api.app import security as sec
from api.app.accounts import today_bd
from api.app.contracts import Contract, ISODate, PositiveMinor, RecordId, ScenarioRequest
from api.app.inputs import InputRecord, append_record
from api.app.receivables import RequestId, owner_transaction, save_once
from api.app.routes import db_connection, principal
from api.app.services import record_notes
from api.app.services.finance import CashAdjustment, fingerprint, project_cashflow, snapshot
from api.app.services.receivables import customer_key, key_tag, open_receipts, seal, unseal

router = APIRouter(prefix='/api/shop')
MAX_GOALS, MAX_ITEMS = 12, 60
MILLI = 1000  # quantities keep three decimals, so 2.5 kg and 1.25 m are exact
Quantity = Annotated[int, Field(strict=True, gt=0, le=10**10)]
Quantity0 = Annotated[int, Field(strict=True, ge=0, le=10**10)]
Minor0 = Annotated[int, Field(strict=True, ge=0, le=10**12)]
Name = Annotated[str, Field(min_length=1, max_length=60)]
TABLES = ('shop_goals', 'shop_goal_moves', 'shop_items', 'shop_stock_moves', 'shop_orders', 'shop_cash', 'shop_settings')


def schema(db):
    db.executescript("""
      CREATE TABLE IF NOT EXISTS shop_goals(id TEXT PRIMARY KEY, business_id TEXT NOT NULL, data_enc TEXT NOT NULL, key_tag TEXT NOT NULL,
        target_minor INTEGER NOT NULL CHECK(target_minor > 0), weekly_minor INTEGER NOT NULL DEFAULT 0, closed_at INTEGER, created_at INTEGER NOT NULL);
      CREATE TABLE IF NOT EXISTS shop_goal_moves(id TEXT PRIMARY KEY, business_id TEXT NOT NULL, goal_id TEXT NOT NULL,
        amount_minor INTEGER NOT NULL CHECK(amount_minor <> 0), moved_on TEXT NOT NULL, created_at INTEGER NOT NULL);
      CREATE TABLE IF NOT EXISTS shop_items(id TEXT PRIMARY KEY, business_id TEXT NOT NULL, data_enc TEXT NOT NULL, key_tag TEXT NOT NULL,
        full_milli INTEGER NOT NULL CHECK(full_milli > 0), cost_minor INTEGER NOT NULL DEFAULT 0, price_minor INTEGER NOT NULL DEFAULT 0,
        per_day_milli INTEGER NOT NULL DEFAULT 0, removed_at INTEGER, created_at INTEGER NOT NULL);
      CREATE TABLE IF NOT EXISTS shop_stock_moves(id TEXT PRIMARY KEY, business_id TEXT NOT NULL, item_id TEXT NOT NULL,
        kind TEXT NOT NULL CHECK(kind IN ('start','sold','arrived','count')), quantity_milli INTEGER NOT NULL, amount_minor INTEGER NOT NULL DEFAULT 0,
        cash_id TEXT, moved_on TEXT NOT NULL, created_at INTEGER NOT NULL);
      CREATE TABLE IF NOT EXISTS shop_orders(id TEXT PRIMARY KEY, business_id TEXT NOT NULL, item_id TEXT NOT NULL,
        quantity_milli INTEGER NOT NULL, cash_id TEXT, due_on TEXT NOT NULL, closed_at INTEGER, created_at INTEGER NOT NULL);
      CREATE TABLE IF NOT EXISTS shop_cash(cash_id TEXT NOT NULL, business_id TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('sale','home')),
        created_at INTEGER NOT NULL, PRIMARY KEY(business_id, cash_id));
      CREATE TABLE IF NOT EXISTS shop_settings(business_id TEXT PRIMARY KEY, home_limit_minor INTEGER NOT NULL DEFAULT 0);
      CREATE INDEX IF NOT EXISTS shop_goals_by_business ON shop_goals(business_id, created_at);
      CREATE INDEX IF NOT EXISTS shop_goal_moves_by_goal ON shop_goal_moves(business_id, goal_id);
      CREATE INDEX IF NOT EXISTS shop_items_by_business ON shop_items(business_id, created_at);
      CREATE INDEX IF NOT EXISTS shop_stock_moves_by_item ON shop_stock_moves(business_id, item_id, moved_on);
      CREATE INDEX IF NOT EXISTS shop_orders_by_item ON shop_orders(business_id, item_id);
    """)


def erase(db, business):
    """The names are sealed with the workspace key, so nothing here is readable once that key is erased."""
    for table in TABLES:
        db.execute(f'DELETE FROM {table} WHERE business_id=?', (business,))  # noqa: S608 - fixed table names


# ---------- inputs ----------

class Goal(Contract):
    request_id: RequestId
    name: Name
    target_minor: PositiveMinor
    weekly_minor: Minor0 = 0


class GoalMove(Contract):
    request_id: RequestId
    amount_minor: PositiveMinor
    take_out: bool = Field(default=False, strict=True)


class Item(Contract):
    request_id: RequestId
    name: Name
    unit: str = Field(default='', max_length=20)
    full_milli: Quantity
    left_milli: Quantity0
    cost_minor: Minor0 = 0
    price_minor: Minor0 = 0
    per_day_milli: Quantity0 = 0


class StockSale(Contract):
    request_id: RequestId
    quantity_milli: Quantity
    amount_minor: Minor0 = 0  # 0: the money was already recorded somewhere else


class StockCount(Contract):
    request_id: RequestId
    left_milli: Quantity0


class Refill(Contract):
    request_id: RequestId
    quantity_milli: Quantity
    due_on: ISODate


class Arrival(Contract):
    request_id: RequestId
    quantity_milli: Quantity


class CounterSale(Contract):
    request_id: RequestId
    amount_minor: PositiveMinor
    payer: str = Field(default='', max_length=60)


class HomeMoney(Contract):
    request_id: RequestId
    amount_minor: PositiveMinor


class HomeLimit(Contract):
    home_limit_minor: Minor0


class Nothing(Contract):
    pass


# ---------- reading ----------

def _named(db, business, table, where=''):
    key = customer_key(db, business)
    tag = key_tag(key) if key else ''
    rows = [dict(r) for r in db.execute(f'SELECT * FROM {table} WHERE business_id=?{where} ORDER BY created_at,rowid', (business,)).fetchall()]  # noqa: S608 - fixed names
    for row in rows:
        box, sealed = row.pop('data_enc'), row.pop('key_tag')
        row.update(json.loads(unseal(key, box, row['id'])) if key and sealed == tag else {'name': ''})
    return rows


def _seal(db, business, identity, data):
    key = customer_key(db, business, create=True)
    return seal(key, sec.canonical(data).encode(), identity), key_tag(key)


def goals(db, business):
    saved = {r[0]: r[1] for r in db.execute('SELECT goal_id,SUM(amount_minor) FROM shop_goal_moves WHERE business_id=? GROUP BY goal_id', (business,)).fetchall()}
    rows = _named(db, business, 'shop_goals', ' AND closed_at IS NULL')
    today = today_bd()
    for row in rows:
        row['saved_minor'] = saved.get(row['id'], 0)
        left = max(0, row['target_minor'] - row['saved_minor'])
        weeks = -(-left // row['weekly_minor']) if row['weekly_minor'] else None
        row['full_on'] = str(today + timedelta(days=weeks * 7)) if weeks and weeks <= 1040 else None
        del row['business_id'], row['closed_at']
    return rows


def _moves(db, business, live_cash, item=None):
    """Stock moves that still count. A sale whose money entry the owner removed is undone, so its stock is back on the shelf."""
    rows = db.execute('SELECT item_id,kind,quantity_milli,amount_minor,moved_on,cash_id FROM shop_stock_moves WHERE business_id=? AND (? IS NULL OR item_id=?)',
                      (business, item, item)).fetchall()
    return [r for r in rows if r['kind'] != 'sold' or r['cash_id'] is None or r['cash_id'] in live_cash]


def _live(db, business):
    return {e.event_id for e in sec.runtime_dataset(db, business).events}


def items(db, business, live_cash):
    today = today_bd()
    since = str(today - timedelta(days=30))
    left, sold = {}, {}
    for move in _moves(db, business, live_cash):
        item, kind, quantity, day = move['item_id'], move['kind'], move['quantity_milli'], move['moved_on']
        left[item] = left.get(item, 0) + quantity
        if kind == 'sold' and day > since:
            total, first = sold.get(item, (0, day))
            sold[item] = (total - quantity, min(first, day))
    orders = {r['item_id']: dict(r) for r in db.execute('SELECT * FROM shop_orders WHERE business_id=? AND closed_at IS NULL ORDER BY created_at', (business,)).fetchall()}
    rows = _named(db, business, 'shop_items', ' AND removed_at IS NULL')
    for row in rows:
        row['left_milli'] = max(0, left.get(row['id'], 0))
        total, first = sold.get(row['id'], (0, str(today)))
        days = (today - date.fromisoformat(first)).days + 1
        # A week of sales is enough to use the shop's own pace; until then the owner's estimate is used.
        row['measured'] = total > 0 and days >= 7
        row['pace_milli'] = round(total / days) if row['measured'] else row['per_day_milli']
        row['days_left'] = row['left_milli'] // row['pace_milli'] if row['pace_milli'] else None
        order = orders.get(row['id'])
        # A planned bill the owner has since removed from the books is no longer an order.
        planned = order and (order['cash_id'] is None or order['cash_id'] in live_cash)
        row['order'] = dict(id=order['id'], quantity_milli=order['quantity_milli'], due_on=order['due_on'], cash_id=order['cash_id']) if planned else None
        del row['business_id'], row['removed_at']
    return rows


def _forecast(db, business, ds, extra=()):
    row = db.execute('SELECT reserve_minor FROM security_policies WHERE business_id=?', (business,)).fetchone()
    return project_cashflow(ds, ScenarioRequest(as_of=ds.as_of, horizon_days=30, reserve_minor=row[0] if row else 0, delay_inflows_days=0),
                            open_receipts(db, business), extra)


def set_aside(db, business):
    return db.execute("""SELECT COALESCE(SUM(m.amount_minor),0) FROM shop_goal_moves m JOIN shop_goals g ON g.id=m.goal_id AND g.closed_at IS NULL
                         WHERE m.business_id=?""", (business,)).fetchone()[0]


def _cash_kinds(db, business):
    return {r[0]: r[1] for r in db.execute('SELECT cash_id,kind FROM shop_cash WHERE business_id=?', (business,)).fetchall()}


def view(db, business):
    audit = sec.verified_audit(db, business)
    ds = sec.runtime_dataset(db, business, verified_history=audit)
    kinds = _cash_kinds(db, business)
    notes = record_notes.read(db, business, audit)
    today = str(today_bd())
    home = [e for e in ds.events if kinds.get(e.event_id) == 'home' and e.status == 'cleared' and e.direction == 'outflow']
    counter = [e for e in ds.events if e.status == 'cleared' and e.direction == 'inflow' and str(e.effective_on) == today]
    limit = db.execute('SELECT home_limit_minor FROM shop_settings WHERE business_id=?', (business,)).fetchone()
    cash, aside, forecast = snapshot(ds)['balance_minor'], set_aside(db, business), _forecast(db, business, ds)
    low = min(forecast['days'], key=lambda d: d['projected_balance_minor'])

    def line(e):
        # An entry keeps its event id after a correction, and its note belongs to the first version.
        return dict(id=e.event_id, source_id=e.source_record_id, amount_minor=e.amount_minor, on=str(e.effective_on), direction=e.direction,
                    note=notes.get(e.source_record_id) or notes.get(e.event_id, ''), kind=kinds.get(e.event_id, 'other'))
    return dict(
        currency=ds.currency, as_of=str(ds.as_of),
        money=dict(cash_minor=cash, set_aside_minor=aside, free_minor=cash - aside, reserve_minor=forecast['reserve_minor'],
                   lowest_minor=low['projected_balance_minor'], lowest_on=low['date'], first_shortfall_on=forecast['first_shortfall_on']),
        goals=goals(db, business), items=items(db, business, {e.event_id for e in ds.events}),
        counter=dict(total_minor=sum(e.amount_minor for e in counter), entries=[line(e) for e in reversed(counter)][:30]),
        home=dict(month=today[:7], taken_minor=sum(e.amount_minor for e in home if str(e.effective_on)[:7] == today[:7]),
                  limit_minor=limit[0] if limit else 0, entries=[line(e) for e in reversed(home)][:12]),
        simulation_only=True)


@router.get('')
def read(actor=Depends(principal), db=Depends(db_connection)):
    with owner_transaction(db, actor, write=False) as current:
        return view(db, current.business_id)


# ---------- goal boxes ----------

@router.post('/goals', status_code=201)
def add_goal(body: Goal, actor=Depends(principal), db=Depends(db_connection)):
    with owner_transaction(db, actor) as current:
        business = current.business_id

        def write():
            if db.execute('SELECT COUNT(*) FROM shop_goals WHERE business_id=? AND closed_at IS NULL', (business,)).fetchone()[0] >= MAX_GOALS:
                sec.fail(409, 'TOO_MANY_GOALS')
            identity = 'goal-' + uuid.uuid4().hex
            box, tag = _seal(db, business, identity, dict(name=body.name))
            db.execute('INSERT INTO shop_goals(id,business_id,data_enc,key_tag,target_minor,weekly_minor,created_at) VALUES (?,?,?,?,?,?,?)',
                       (identity, business, box, tag, body.target_minor, body.weekly_minor, sec.now()))
            sec.audit(db, current, identity, 'GOAL_ADDED', dict(goal_id=identity, target_minor=body.target_minor))
            return identity
        return save_once(db, current, 'goal', body, write)


def _goal(db, business, identity):
    row = db.execute('SELECT target_minor FROM shop_goals WHERE business_id=? AND id=? AND closed_at IS NULL', (business, identity)).fetchone()
    if not row:
        sec.fail(404, 'GOAL_NOT_FOUND')
    return row[0], db.execute('SELECT COALESCE(SUM(amount_minor),0) FROM shop_goal_moves WHERE business_id=? AND goal_id=?', (business, identity)).fetchone()[0]


@router.post('/goals/{goal_id}/move', status_code=201)
def move_goal(goal_id: RecordId, body: GoalMove, actor=Depends(principal), db=Depends(db_connection)):
    with owner_transaction(db, actor) as current:
        business = current.business_id

        def write():
            target, saved = _goal(db, business, goal_id)
            if body.take_out:
                if body.amount_minor > saved:
                    sec.fail(409, 'GOAL_HAS_LESS')
            else:
                if saved + body.amount_minor > target:
                    sec.fail(409, 'GOAL_WOULD_OVERFILL')
                if set_aside(db, business) + body.amount_minor > snapshot(sec.runtime_dataset(db, business))['balance_minor']:
                    sec.fail(409, 'NOT_ENOUGH_FREE_CASH')
            identity, amount = 'goalmove-' + uuid.uuid4().hex, -body.amount_minor if body.take_out else body.amount_minor
            db.execute('INSERT INTO shop_goal_moves VALUES (?,?,?,?,?,?)', (identity, business, goal_id, amount, str(today_bd()), sec.now()))
            sec.audit(db, current, goal_id, 'GOAL_MOVED', dict(goal_id=goal_id, amount_minor=amount))
            return identity
        return save_once(db, current, 'goal-move:' + goal_id, body, write)


@router.post('/goals/{goal_id}/close')
def close_goal(goal_id: RecordId, body: Nothing, actor=Depends(principal), db=Depends(db_connection)):
    """Close a box. What it held is free cash again, because it never left the business."""
    with owner_transaction(db, actor) as current:
        _, saved = _goal(db, current.business_id, goal_id)
        db.execute('UPDATE shop_goals SET closed_at=? WHERE business_id=? AND id=?', (sec.now(), current.business_id, goal_id))
        sec.audit(db, current, goal_id, 'GOAL_CLOSED', dict(goal_id=goal_id, released_minor=saved))
        return dict(id=goal_id, released_minor=saved, simulation_only=True)


# ---------- stock ----------

def _left(db, business, identity):
    if not db.execute('SELECT 1 FROM shop_items WHERE business_id=? AND id=? AND removed_at IS NULL', (business, identity)).fetchone():
        sec.fail(404, 'ITEM_NOT_FOUND')
    return sum(r['quantity_milli'] for r in _moves(db, business, _live(db, business), identity))


def _move_stock(db, current, item, kind, quantity, amount=0, cash=None):
    identity = 'stock-' + uuid.uuid4().hex
    db.execute('INSERT INTO shop_stock_moves VALUES (?,?,?,?,?,?,?,?,?)',
               (identity, current.business_id, item, kind, quantity, amount, cash, str(today_bd()), sec.now()))
    sec.audit(db, current, item, 'STOCK_MOVED', dict(item_id=item, move=kind, quantity_milli=quantity, **(dict(source_id=cash) if cash else {})))
    return identity


def _cash(db, current, request_id, direction, amount, memo, *, status='cleared', on=None, kind=None):
    """One entry in the signed books, correctable like any entry the owner types."""
    ds = sec.original_dataset(db, current.business_id)
    saved = append_record(db, current, InputRecord(request_id=request_id, expected_revision=fingerprint(ds), kind='cash', direction=direction,
                          status=status, amount_minor=amount, effective_on=on or today_bd(), memo=memo), manual_entry=True)
    if saved['replayed']:
        sec.fail(409, 'CASH_REQUEST_ALREADY_USED')
    if kind:
        db.execute('INSERT INTO shop_cash VALUES (?,?,?,?)', (saved['source_id'], current.business_id, kind, sec.now()))
    return saved['source_id']


def _item_name(db, business, identity):
    return next((x['name'] for x in _named(db, business, 'shop_items') if x['id'] == identity), '') or 'Stock'


@router.post('/items', status_code=201)
def add_item(body: Item, actor=Depends(principal), db=Depends(db_connection)):
    with owner_transaction(db, actor) as current:
        business = current.business_id

        def write():
            if db.execute('SELECT COUNT(*) FROM shop_items WHERE business_id=? AND removed_at IS NULL', (business,)).fetchone()[0] >= MAX_ITEMS:
                sec.fail(409, 'TOO_MANY_ITEMS')
            identity = 'item-' + uuid.uuid4().hex
            box, tag = _seal(db, business, identity, dict(name=body.name, unit=body.unit))
            db.execute("""INSERT INTO shop_items(id,business_id,data_enc,key_tag,full_milli,cost_minor,price_minor,per_day_milli,created_at)
                          VALUES (?,?,?,?,?,?,?,?,?)""",
                       (identity, business, box, tag, max(body.full_milli, body.left_milli), body.cost_minor, body.price_minor, body.per_day_milli, sec.now()))
            sec.audit(db, current, identity, 'STOCK_ADDED', dict(item_id=identity))
            _move_stock(db, current, identity, 'start', body.left_milli)
            return identity
        return save_once(db, current, 'item', body, write)


@router.post('/items/{item_id}/sell', status_code=201)
def sell(item_id: RecordId, body: StockSale, actor=Depends(principal), db=Depends(db_connection)):
    with owner_transaction(db, actor) as current:
        business = current.business_id

        def write():
            if body.quantity_milli > _left(db, business, item_id):
                sec.fail(409, 'NOT_ENOUGH_STOCK')
            cash = _cash(db, current, body.request_id, 'inflow', body.amount_minor, _item_name(db, business, item_id), kind='sale') if body.amount_minor else None
            return _move_stock(db, current, item_id, 'sold', -body.quantity_milli, body.amount_minor, cash)
        return save_once(db, current, 'sell:' + item_id, body, write)


@router.post('/items/{item_id}/count', status_code=201)
def count(item_id: RecordId, body: StockCount, actor=Depends(principal), db=Depends(db_connection)):
    """The owner counted the shelf: the difference is recorded, not a sale."""
    with owner_transaction(db, actor) as current:
        def write():
            return _move_stock(db, current, item_id, 'count', body.left_milli - _left(db, current.business_id, item_id))
        return save_once(db, current, 'count:' + item_id, body, write)


@router.post('/items/{item_id}/remove')
def remove_item(item_id: RecordId, body: Nothing, actor=Depends(principal), db=Depends(db_connection)):
    with owner_transaction(db, actor) as current:
        _left(db, current.business_id, item_id)
        db.execute('UPDATE shop_items SET removed_at=? WHERE business_id=? AND id=?', (sec.now(), current.business_id, item_id))
        sec.audit(db, current, item_id, 'STOCK_REMOVED', dict(item_id=item_id))
        return dict(id=item_id, simulation_only=True)


def refill(db, business, item_id, quantity=None, due_on=None):
    """The same 30-day forecast the owner sees, with this one bill added on its day."""
    row = db.execute('SELECT full_milli,cost_minor FROM shop_items WHERE business_id=? AND id=? AND removed_at IS NULL', (business, item_id)).fetchone()
    if not row:
        sec.fail(404, 'ITEM_NOT_FOUND')
    quantity = quantity or max(0, row[0] - max(0, _left(db, business, item_id)))
    bill = -(-quantity * row[1] // MILLI)
    ds = sec.runtime_dataset(db, business)
    first = max(today_bd(), ds.as_of)
    due_on = due_on or first + timedelta(days=7)
    if not first < due_on <= ds.as_of + timedelta(days=30):
        sec.fail(422, 'REFILL_DATE_OUT_OF_RANGE')
    forecast = _forecast(db, business, ds, [CashAdjustment(due_on, 'outflow', bill, 'planned-refill')] if bill else [])
    low = min((d for d in forecast['days'] if d['date'] >= str(due_on)), key=lambda d: d['projected_balance_minor'])
    aside, reserve = set_aside(db, business), forecast['reserve_minor']
    return dict(quantity_milli=quantity, bill_minor=bill, due_on=str(due_on), lowest_minor=low['projected_balance_minor'], lowest_on=low['date'],
                reserve_minor=reserve, set_aside_minor=aside, fine=low['projected_balance_minor'] - aside >= reserve,
                # Already short before this bill: the gap comes first.
                short_before=_forecast(db, business, ds)['first_shortfall_on'], simulation_only=True)


@router.get('/items/{item_id}/refill')
def check_refill(item_id: RecordId, quantity_milli: int | None = Query(default=None, gt=0, le=10**10),
                 due_on: str | None = Query(default=None, pattern=r'^\d{4}-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$'),
                 actor=Depends(principal), db=Depends(db_connection)):
    try:
        day = date.fromisoformat(due_on) if due_on else None
    except ValueError:
        sec.fail(422, 'REFILL_DATE_OUT_OF_RANGE')
    with owner_transaction(db, actor) as current:
        return refill(db, current.business_id, item_id, quantity_milli, day)


@router.post('/items/{item_id}/refill', status_code=201)
def plan_refill(item_id: RecordId, body: Refill, actor=Depends(principal), db=Depends(db_connection)):
    """Put the refill bill into the books as planned money out, so the forecast carries it from now on."""
    with owner_transaction(db, actor) as current:
        business = current.business_id

        def write():
            if db.execute('SELECT 1 FROM shop_orders WHERE business_id=? AND item_id=? AND closed_at IS NULL', (business, item_id)).fetchone():
                if any(x['id'] == item_id and x['order'] for x in items(db, business, _live(db, business))):
                    sec.fail(409, 'REFILL_ALREADY_PLANNED')
                db.execute('UPDATE shop_orders SET closed_at=? WHERE business_id=? AND item_id=? AND closed_at IS NULL', (sec.now(), business, item_id))
            bill = refill(db, business, item_id, body.quantity_milli, body.due_on)['bill_minor']
            cash = _cash(db, current, body.request_id, 'outflow', bill, _item_name(db, business, item_id), status='scheduled', on=body.due_on) if bill else None
            identity = 'order-' + uuid.uuid4().hex
            db.execute('INSERT INTO shop_orders VALUES (?,?,?,?,?,?,NULL,?)',
                       (identity, business, item_id, body.quantity_milli, cash, str(body.due_on), sec.now()))
            sec.audit(db, current, item_id, 'REFILL_PLANNED', dict(item_id=item_id, quantity_milli=body.quantity_milli, due_on=str(body.due_on)))
            return identity
        return save_once(db, current, 'refill:' + item_id, body, write)


@router.post('/items/{item_id}/arrive', status_code=201)
def arrive(item_id: RecordId, body: Arrival, actor=Depends(principal), db=Depends(db_connection)):
    """New stock is on the shelf. Its bill stays in the books exactly as planned until the owner marks it paid."""
    with owner_transaction(db, actor) as current:
        business = current.business_id

        def write():
            left = _left(db, business, item_id)
            moved = _move_stock(db, current, item_id, 'arrived', body.quantity_milli)
            db.execute('UPDATE shop_items SET full_milli=MAX(full_milli,?) WHERE business_id=? AND id=?', (left + body.quantity_milli, business, item_id))
            db.execute('UPDATE shop_orders SET closed_at=? WHERE business_id=? AND item_id=? AND closed_at IS NULL', (sec.now(), business, item_id))
            return moved
        return save_once(db, current, 'arrive:' + item_id, body, write)


# ---------- counter and home money ----------

@router.post('/sales', status_code=201)
def counter_sale(body: CounterSale, actor=Depends(principal), db=Depends(db_connection)):
    with owner_transaction(db, actor) as current:
        def write():
            _cash(db, current, body.request_id, 'inflow', body.amount_minor, body.payer or 'Counter sale', kind='sale')
            return 'sale-' + uuid.uuid4().hex
        return save_once(db, current, 'counter-sale', body, write)


@router.post('/home', status_code=201)
def take_home(body: HomeMoney, actor=Depends(principal), db=Depends(db_connection)):
    with owner_transaction(db, actor) as current:
        def write():
            if body.amount_minor > snapshot(sec.runtime_dataset(db, current.business_id))['balance_minor']:
                sec.fail(409, 'NOT_ENOUGH_FREE_CASH')
            _cash(db, current, body.request_id, 'outflow', body.amount_minor, 'Taken home', kind='home')
            return 'home-' + uuid.uuid4().hex
        return save_once(db, current, 'home-money', body, write)


@router.post('/home-limit')
def home_limit(body: HomeLimit, actor=Depends(principal), db=Depends(db_connection)):
    with owner_transaction(db, actor) as current:
        db.execute('INSERT INTO shop_settings VALUES (?,?) ON CONFLICT(business_id) DO UPDATE SET home_limit_minor=excluded.home_limit_minor',
                   (current.business_id, body.home_limit_minor))
        sec.audit(db, current, 'home-limit', 'HOME_LIMIT_SET', dict(home_limit_minor=body.home_limit_minor))
        return dict(home_limit_minor=body.home_limit_minor, simulation_only=True)


# ---------- the month in six cards ----------

def _months_back(month, n):
    total = int(month[:4]) * 12 + int(month[5:]) - 1 - n
    return f'{total // 12:04d}-{total % 12 + 1:02d}'


def story(db, business, month=None):
    """Every figure is counted from the books. A card with nothing behind it is left out."""
    ds = sec.runtime_dataset(db, business)
    this = str(today_bd())[:7]
    cleared = [e for e in ds.events if e.status == 'cleared']
    months = sorted({str(e.effective_on)[:7] for e in cleared if str(e.effective_on)[:7] <= this})
    # The last finished month tells the whole story; a new shop gets the month it is in.
    month = month or next((m for m in reversed(months) if m < this), this)
    home = {k for k, v in _cash_kinds(db, business).items() if v == 'home'}

    def total(m, direction, taken_home=False):
        return sum(e.amount_minor for e in cleared
                   if str(e.effective_on)[:7] == m and e.direction == direction and (direction == 'inflow' or (e.event_id in home) == taken_home))
    came, spent = total(month, 'inflow'), total(month, 'outflow')
    sold = {}
    live = {e.event_id: e for e in ds.events}
    for move in _moves(db, business, live):
        if move['kind'] == 'sold' and move['moved_on'][:7] == month:
            q, a = sold.get(move['item_id'], (0, 0))
            sold[move['item_id']] = (q - move['quantity_milli'], a + (live[move['cash_id']].amount_minor if move['cash_id'] else 0))
    best = None
    if sold:
        top = max(sold, key=lambda k: (sold[k][1], sold[k][0]))
        row = next((x for x in _named(db, business, 'shop_items') if x['id'] == top and x['name']), None)
        best = row and dict(name=row['name'], unit=row.get('unit', ''), quantity_milli=sold[top][0], amount_minor=sold[top][1])
    due = {i.invoice_id: i.due_on for i in ds.invoices}
    paid = [e for e in cleared if e.invoice_id in due and e.direction == 'outflow' and str(e.effective_on)[:7] == month]
    forecast = _forecast(db, business, ds)
    return dict(month=month, months=months, finished=month < this, currency=ds.currency,
                came_in_minor=came, previous_minor=total(_months_back(month, 1), 'inflow'), spent_minor=spent,
                home_minor=total(month, 'outflow', True), kept_minor=came - spent,
                bars=[dict(month=m, came_in_minor=total(m, 'inflow')) for m in (_months_back(month, n) for n in range(5, -1, -1))],
                best=best, bills_paid=len(paid), bills_on_time=sum(e.effective_on <= due[e.invoice_id] for e in paid),
                first_shortfall_on=forecast['first_shortfall_on'], lowest_minor=forecast['minimum_balance_minor'], simulation_only=True)


@router.get('/story')
def month_story(month: str | None = Query(default=None, pattern=r'^\d{4}-(0[1-9]|1[0-2])$'), actor=Depends(principal), db=Depends(db_connection)):
    with owner_transaction(db, actor, write=False) as current:
        return story(db, current.business_id, month)


def export(db, business, dataset):
    """Everything in this module in readable form, for the owner's backup file."""
    def rows(table):
        return [{k: r[k] for k in r.keys() if k != 'business_id'} for r in
                db.execute(f'SELECT * FROM {table} WHERE business_id=? ORDER BY created_at', (business,)).fetchall()]  # noqa: S608 - fixed table names
    return dict(goals=goals(db, business), goal_moves=rows('shop_goal_moves'), items=items(db, business, {e.event_id for e in dataset.events}),
                stock_moves=rows('shop_stock_moves'), orders=rows('shop_orders'), counter_and_home=rows('shop_cash'))
