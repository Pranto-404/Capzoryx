"""How complete the books are, as plain findings. It counts evidence; it is not a chance that a figure is right."""
from datetime import timedelta

ORDER = ('KEPT_LONG_ENOUGH', 'RECENT', 'NO_BLANK_DAYS', 'CASH_NEVER_BELOW_ZERO', 'NO_DOUBLE_ENTRIES', 'NOTHING_ON_HOLD', 'NO_DRAFTS_WAITING',
         'BILLS_NOT_OVERDUE', 'DUES_NOT_OVERDUE')
MONTH_NEEDS = 93


def below_zero(ds):
    """The first day the recorded cash is less than nothing. Real cash cannot be, so an entry or the opening balance is missing."""
    moves = {}
    for e in ds.events:
        if e.status == 'cleared':
            moves[e.effective_on] = moves.get(e.effective_on, 0) + (e.amount_minor if e.direction == 'inflow' else -e.amount_minor)
    cash = ds.opening_balance_minor
    for day in sorted(moves):
        cash += moves[day]
        if cash < 0:
            return day, -cash
    return None, 0


def completeness(ds, usual, cases, dues, drafts):
    """`usual` from outlook, `cases` from Money watch, `dues` [(due_on, open_minor)], `drafts` waiting to be read."""
    records, day = usual['records'] or {}, ds.as_of
    since = records.get('days_since_last')
    doubles = [c for c in cases if c['state'] == 'open' and c['kind'] in ('DUPLICATE_BILL', 'PAID_TWICE')]
    held = [c for c in cases if c['state'] in ('checking', 'wrong')]
    late_bills = [i for i in ds.invoices if i.status == 'open' and i.due_on < day]
    late_dues = [amount for due, amount in dues if due < day]
    on, short = below_zero(ds)
    found = {
        'KEPT_LONG_ENOUGH': dict(ok=usual['days_recorded'] >= MONTH_NEEDS, count=usual['days_recorded'], need=MONTH_NEEDS),
        'RECENT': dict(ok=since is not None and since <= 3, count=since, on=(day - timedelta(days=1 + since)).isoformat() if since is not None else None),
        'NO_BLANK_DAYS': dict(ok=bool(records) and not records['blank_days'], count=records.get('blank_days'), longest=records.get('longest_gap_days')),
        'CASH_NEVER_BELOW_ZERO': dict(ok=on is None, amount_minor=short, on=on.isoformat() if on else None),
        'NO_DOUBLE_ENTRIES': dict(ok=not doubles, count=len(doubles), amount_minor=sum(c['amount_minor'] for c in doubles)),
        'NOTHING_ON_HOLD': dict(ok=not held, count=len(held)),
        'NO_DRAFTS_WAITING': dict(ok=not drafts, count=drafts),
        'BILLS_NOT_OVERDUE': dict(ok=not late_bills, count=len(late_bills), amount_minor=sum(i.amount_minor for i in late_bills)),
        'DUES_NOT_OVERDUE': dict(ok=not late_dues, count=len(late_dues), amount_minor=sum(late_dues)),
    }
    return dict(checks=[dict(check=k, **found[k]) for k in ORDER], passed=sum(v['ok'] for v in found.values()), total=len(ORDER), as_of=day.isoformat())
