"""Credit screening view for lenders, built only from the owner's verified records.

Everything here is an aggregate. No counterparty names, bill numbers, notes or single transactions leave this
module, so a lender sees how the business is doing without seeing who it trades with.
"""
from collections import defaultdict
from datetime import date, timedelta
from statistics import mean, pstdev

from api.app.services.finance import invoice_key

MONTHS = 12
HISTORY_NEEDED = 3            # months of records before a band is given
STEADY_RECEIPTS_CV = 0.35     # month-to-month variation in receipts we still call steady
OVERDUE_SHARE = 0.10          # overdue bills as a share of an average month's spending
INSTALMENT_SHARE = 0.40       # share of the average monthly surplus we suggest as a safe instalment
NOTICE = ('Screening aid built from the owner\'s own records in Capzoryx. It is not a credit score, a credit '
          'bureau report or a lending decision. Check it against bank statements before you lend.')


def _month(d: date) -> str:
    return f'{d.year:04d}-{d.month:02d}'


def records_start(ds) -> date:
    """The first day with a record. A new workspace opens its books in 1970, which says nothing about the shop."""
    return max(ds.opening_on, min((e.effective_on for e in ds.events if e.status == 'cleared'), default=ds.as_of))


def monthly_cash_flow(ds) -> list[dict]:
    """Cleared money in and out per calendar month, from the first record, for up to the last 12 months.

    The first month is partial when its records begin after the first week, so it does not distort the averages."""
    begun = records_start(ds)
    start = max(begun, date(ds.as_of.year - 1, ds.as_of.month, 1) + timedelta(days=31))
    start = date(start.year, start.month, 1)
    totals = defaultdict(lambda: [0, 0, 0])
    for e in ds.events:
        if e.status != 'cleared' or not start <= e.effective_on <= ds.as_of:
            continue
        row = totals[_month(e.effective_on)]
        row[0 if e.direction == 'inflow' else 1] += e.amount_minor
        row[2] += 1
    months, cursor = [], start
    while cursor <= ds.as_of and len(months) < MONTHS:
        key = _month(cursor)
        receipts, expenses, count = totals[key]
        months.append(dict(month=key, receipts_minor=receipts, expenses_minor=expenses,
                           net_minor=receipts - expenses, record_count=count,
                           partial=key == _month(ds.as_of) or (key == _month(begun) and begun.day > 7)
                                   or (key == _month(ds.opening_on) and ds.opening_on.day > 1)))
        cursor = date(cursor.year + (cursor.month == 12), cursor.month % 12 + 1, 1)
    return months


def masked(months: list[dict], fewest: int = 3) -> list[dict]:
    """Hide a month's amounts when so few entries made it that a lender could read single transactions from it."""
    return [m if m['record_count'] == 0 or m['record_count'] >= fewest else
            dict(m, receipts_minor=None, expenses_minor=None, net_minor=None, record_count=None,
                 hidden=f'Fewer than {fewest} entries this month') for m in months]


def obligations(ds, receipts) -> dict:
    """Open supplier bills and money still to come in, as totals only."""
    # The very same bill entered twice is one debt, as in the forecast.
    once = {}
    for bill in sorted(ds.invoices, key=lambda x: x.invoice_id):
        once.setdefault(invoice_key(bill), bill)
    open_bills = [i for i in once.values() if i.status == 'open']
    overdue = [i for i in open_bills if i.due_on < ds.as_of]
    soon = [i for i in open_bills if ds.as_of <= i.due_on <= ds.as_of + timedelta(days=30)]
    incoming = [r for r in receipts if ds.as_of <= r.due_on <= ds.as_of + timedelta(days=30)]
    return dict(open_bills_count=len(open_bills), open_bills_minor=sum(i.amount_minor for i in open_bills),
                overdue_bills_count=len(overdue), overdue_bills_minor=sum(i.amount_minor for i in overdue),
                oldest_overdue_days=max(((ds.as_of - i.due_on).days for i in overdue), default=0),
                bills_due_30d_minor=sum(i.amount_minor for i in soon),
                owner_claimed_receipts_30d_minor=sum(r.amount_minor for r in incoming),
                owner_claimed_receipts_note='Money customers owe, as entered by the owner. Not verified and not used '
                                            'in the screening checks.')


def dry_spell(months) -> int:
    """The most cash the shop ever lost from a high point before it began to recover."""
    total = high = worst = 0
    for m in months:
        total += m['net_minor']
        high = max(high, total)
        worst = max(worst, high - total)
    return worst


def to_improve(checks, *, avg_net, avg_out, negative, reserve_minor, forecast, owed, full_months) -> list[dict]:
    """For every check that did not pass: how far off it is, in the figure that would have to change."""
    failed = {c['check']: c for c in checks if not c['passed']}
    out = []
    if full_months < HISTORY_NEEDED:
        out.append(dict(check='history', need_months=HISTORY_NEEDED - full_months))
    if 'steady_receipts' in failed:
        out.append(dict(check='steady_receipts', now_pct=None if failed['steady_receipts']['figure'] is None
                        else round(100 * failed['steady_receipts']['figure']), need_pct=round(100 * STEADY_RECEIPTS_CV)))
    if 'positive_surplus' in failed and full_months:
        out.append(dict(check='positive_surplus', need_minor=1 - avg_net))
    if 'few_loss_months' in failed and full_months:
        out.append(dict(check='few_loss_months', now_count=negative, need_count=1))
    if 'no_shortfall_30d' in failed:
        out.append(dict(check='no_shortfall_30d', need_minor=max(1, reserve_minor - forecast['minimum_balance_minor']),
                        by=forecast['first_shortfall_on']))
    if 'bills_paid_on_time' in failed:
        out.append(dict(check='bills_paid_on_time', need_minor=max(1, owed['overdue_bills_minor'] - int(OVERDUE_SHARE * max(avg_out, 1)))))
    return out


def credit_profile(ds, *, balance_minor, reserve_minor, forecast, receipts) -> dict:
    """One page a loan officer can read: the figures, a screening band and the reason for each check."""
    months = monthly_cash_flow(ds)
    # A quiet month counts as a month with nothing in it, so patchy books cannot hide their dry spells.
    first = next((i for i, m in enumerate(months) if m['record_count']), len(months))
    full = [m for m in months[first:] if not m['partial']]
    owed = obligations(ds, receipts)
    avg_in = round(mean(m['receipts_minor'] for m in full)) if full else 0
    avg_out = round(mean(m['expenses_minor'] for m in full)) if full else 0
    avg_net = avg_in - avg_out
    variation = (pstdev(m['receipts_minor'] for m in full) / avg_in) if len(full) >= 2 and avg_in else None
    negative = sum(1 for m in full if m['net_minor'] < 0)
    # A shop that earns most of its year around Eid is not a bad payer. If the cash it holds today would have carried it
    # through its worst dry spell, the swing is a season and not a risk. Without this, seasonal shops that repaid were
    # turned away far more often than others (evals/credit.py).
    dry = dry_spell(full)
    # Months without a single entry are missing books, not a season.
    weathers = (len(full) >= HISTORY_NEEDED and all(m['record_count'] for m in full)
                and avg_net > 0 and balance_minor >= dry)
    seasonal = 'or the cash in hand covers its worst dry spell'
    checks = [
        dict(check='steady_receipts', passed=variation is not None and (variation <= STEADY_RECEIPTS_CV or weathers),
             figure=None if variation is None else round(variation, 2),
             rule=f'Receipts vary by no more than {int(STEADY_RECEIPTS_CV * 100)}% month to month, {seasonal}'),
        dict(check='positive_surplus', passed=avg_net > 0, figure=avg_net,
             rule='Average month brings in more than it spends'),
        dict(check='few_loss_months', passed=bool(full) and (negative <= 1 or weathers), figure=negative,
             rule=f'At most one full month spent more than it took in, {seasonal}'),
        dict(check='no_shortfall_30d', passed=forecast['first_shortfall_on'] is None,
             figure=forecast['first_shortfall_on'],
             rule='Forecast stays above the owner\'s cash reserve for the next 30 days'),
        dict(check='bills_paid_on_time', passed=owed['overdue_bills_minor'] <= OVERDUE_SHARE * max(avg_out, 1),
             figure=owed['overdue_bills_minor'],
             rule=f'Overdue supplier bills are under {int(OVERDUE_SHARE * 100)}% of an average month\'s spending'),
    ]
    passed = sum(c['passed'] for c in checks)
    if len(full) < HISTORY_NEEDED:
        band, meaning = 'N', f'Fewer than {HISTORY_NEEDED} full months of records, so no band yet'
    else:
        band, meaning = {5: ('A', 'Passes every check'), 4: ('B', 'Passes four of five checks'),
                         3: ('C', 'Passes three of five checks'), 2: ('C', 'Passes two of five checks')}.get(
            passed, ('D', 'Passes one check or none'))
    last = max((e.effective_on for e in ds.events if e.status == 'cleared'), default=None)
    return dict(
        currency=ds.currency, as_of=ds.as_of.isoformat(), band=band, band_meaning=meaning,
        checks_passed=passed, checks=checks, full_months=len(full),
        to_improve=to_improve(checks, avg_net=avg_net, avg_out=avg_out, negative=negative, reserve_minor=reserve_minor,
                              forecast=forecast, owed=owed, full_months=len(full)),
        average_monthly_receipts_minor=avg_in, average_monthly_expenses_minor=avg_out,
        average_monthly_surplus_minor=avg_net, worst_dry_spell_minor=dry,
        suggested_max_instalment_minor=None if band == 'N' else max(0, int(avg_net * INSTALMENT_SHARE)),
        instalment_rule=f'{int(INSTALMENT_SHARE * 100)}% of the average monthly surplus over the full months shown',
        balance_minor=balance_minor, reserve_minor=reserve_minor,
        forecast_30d=dict(minimum_balance_minor=forecast['minimum_balance_minor'],
                          closing_balance_minor=forecast['closing_balance_minor'],
                          first_shortfall_on=forecast['first_shortfall_on']),
        obligations=owed,
        freshness=dict(last_record_on=last.isoformat() if last else None,
                       days_since_last_record=(ds.as_of - last).days if last else None),
        notice=NOTICE)
