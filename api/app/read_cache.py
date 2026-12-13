"""Read-through cache for outside readers (MCP clients, lenders, bots).

Rebuilding a workspace's figures means verifying its whole audit chain and replaying every record, which is the
heaviest read the API does. Outside readers ask the same questions again and again, so the figures are worked out
once and kept with the version of the data they came from. The version is four single-row lookups: the stored
dataset checksum, the newest audit hash, the postings count and the reserve. Any write changes at least one of
them, so a stale answer is never served. A full verified rebuild still runs at least every REVERIFY seconds.
"""
from collections import OrderedDict
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
import threading

from api.app import security as sec
from api.app.contracts import ScenarioRequest
from api.app.services.credit import credit_profile, masked, monthly_cash_flow, obligations, records_start
from api.app.services.finance import project_cashflow, snapshot
from api.app.services.receivables import open_receipts

REVERIFY = 15 * 60
MEMO_SIZE = 64
_memo: OrderedDict = OrderedDict()
_lock = threading.Lock()
FORMAT = 'books-v2'


def schema(db):
    db.executescript("""
      CREATE TABLE IF NOT EXISTS read_views(business_id TEXT NOT NULL,kind TEXT NOT NULL,version TEXT NOT NULL,
        facts TEXT NOT NULL,computed_at INTEGER NOT NULL,PRIMARY KEY(business_id,kind));
    """)


def version(db, business):
    row = db.execute("""SELECT (SELECT dataset_sha256 FROM financial_datasets WHERE business_id=?),
                               (SELECT event_hash FROM audit_events WHERE business_id=? ORDER BY event_id DESC LIMIT 1),
                               (SELECT COUNT(*)||':'||COALESCE(MAX(created_at),0) FROM postings WHERE business_id=?),
                               (SELECT reserve_minor FROM security_policies WHERE business_id=?)""",
                     (business,) * 4).fetchone()
    day = datetime.now(timezone(timedelta(hours=6))).date().isoformat()  # forecasts move with the Dhaka date
    return hashlib.sha256(json.dumps([FORMAT, day, *row], default=str).encode()).hexdigest()


def _forecast(ds, reserve, receipts, days):
    result = project_cashflow(ds, ScenarioRequest(as_of=ds.as_of, horizon_days=days, reserve_minor=reserve), receipts)
    return dict(horizon_days=days, closing_balance_minor=result['closing_balance_minor'],
                minimum_balance_minor=result['minimum_balance_minor'], first_shortfall_on=result['first_shortfall_on'],
                source_ids=result['source_ids'])


def compute(db, business):
    audit = sec.verified_audit(db, business)
    ds = sec.runtime_dataset(db, business)
    reserve = db.execute('SELECT reserve_minor FROM security_policies WHERE business_id=?', (business,)).fetchone()
    reserve = reserve[0] if reserve else 0
    receipts = open_receipts(db, business)
    snap = snapshot(ds)
    week, month = _forecast(ds, reserve, receipts, 7), _forecast(ds, reserve, receipts, 30)
    bills = sorted((i for i in ds.invoices if i.status == 'open'), key=lambda i: (i.due_on, i.invoice_id))
    return dict(
        currency=ds.currency, as_of=ds.as_of.isoformat(), balance_minor=snap['balance_minor'],
        balance_sources=snap['source_ids'], forecast={'7': week, '30': month},
        bills=[dict(source_id=i.source_record_id, number=i.invoice_number, vendor=i.vendor_id,
                    amount_minor=i.amount_minor, due_on=i.due_on.isoformat()) for i in bills[:25]],
        open_bills_total=len(bills),
        # Lenders get a forecast built only from recorded cash and bills: money customers merely owe is the
        # owner's own claim, so it must not be able to pass the shortfall check.
        credit=credit_profile(ds, balance_minor=snap['balance_minor'], reserve_minor=reserve,
                              forecast=_forecast(ds, reserve, [], 30), receipts=receipts),
        months=masked(monthly_cash_flow(ds)), obligations=obligations(ds, receipts),
        verification=dict(audit_chain_verified=True, records_about=(len(ds.events) + len(ds.invoices)) // 10 * 10,
                          opening_on=records_start(ds).isoformat()))


def books(db, business):
    """The workspace's figures, from cache when the data has not changed since they were worked out."""
    key = version(db, business)
    row = db.execute('SELECT version,facts,computed_at FROM read_views WHERE business_id=? AND kind=?',
                     (business, FORMAT)).fetchone()
    if row and row[0] == key and sec.now() - row[2] < REVERIFY:
        sec.verify_audit_head(db, business)  # cheap: checks only the events after the last signed checkpoint
        return json.loads(row[1]), True
    facts = compute(db, business)
    if os.environ.get('SAFELEDGER_READ_ONLY') != '1':
        db.execute('INSERT OR REPLACE INTO read_views VALUES (?,?,?,?,?)',
                   (business, FORMAT, key, json.dumps(facts, separators=(',', ':')), sec.now()))
    return facts, False


def forget(db, business):
    db.execute('DELETE FROM read_views WHERE business_id=?', (business,))
    with _lock:
        for key in [k for k in _memo if k[0] == business]:
            del _memo[key]


def dataset(db, business):
    """runtime_dataset for bots and alerts, rebuilt only when the data version changes.

    Kept in this process's memory, never shared across workspaces (the key holds the business id), and handed out
    as a deep copy so no caller can change what the next caller sees.
    """
    key = (business, version(db, business))
    with _lock:
        hit = _memo.get(key)
        if hit is not None:
            _memo.move_to_end(key)
    if hit is None:
        hit = sec.runtime_dataset(db, business)
        with _lock:
            _memo[key] = hit
            while len(_memo) > MEMO_SIZE:
                _memo.popitem(last=False)
    return hit.model_copy(deep=True)
