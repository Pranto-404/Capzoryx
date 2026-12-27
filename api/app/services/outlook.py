"""What the shop usually takes in and pays out, guessed from its own past, with the guess tested on that same past.

The 30-day view elsewhere adds up only what is already written down. This module answers the other half of the
question: if trade goes on as it has, how much comes in, and how wrong has that kind of guess been here before?
Every past week is guessed using only the days before it, so the error shown is one the owner would really have seen.
Integers in, integers out; no model, no network.
"""
from datetime import timedelta
from fractions import Fraction
from math import isqrt
from statistics import median_low

from api.app.services.finance import scheduled_movements

HORIZONS = (7, 30)
WARM_UP = 28       # days of records before the first guess
STEP = 7           # one test guess per week
BROKEN = 28        # after this many days without one entry the books start afresh
LONGEST = 400      # days looked back; older trade says little about next month
ENOUGH = 6         # finished test guesses before a range is shown
# Aimed at four of five. Month-long guesses overlap and share their luck, so on made-up shops they needed a wider net.
COVER = {7: Fraction(4, 5), 30: Fraction(9, 10)}
BASELINES = ('average', 'repeat')   # what anyone could do on paper: the usual pace, or the same as last time


def daily(events, direction, start, end, billed=False):
    """Cleared money per calendar day, quiet days as zero. `billed` keeps only money paid against a supplier bill."""
    out = [0] * ((end - start).days + 1)
    for e in events:
        if e.status == 'cleared' and e.direction == direction and start <= e.effective_on <= end and (e.invoice_id or not billed):
            out[(e.effective_on - start).days] += e.amount_minor
    return out


def calm(series):
    """One wrong zero, or one machine bought, must not become next month's guess: a day counts for at most ten usual days.
    What is usual is read from that day and the 55 before it, never from later ones."""
    out = []
    for i, amount in enumerate(series):
        busy = [x for x in series[max(0, i - 55):i + 1] if x]
        out.append(min(amount, 10 * median_low(busy)) if len(busy) >= 7 else amount)
    return out


def _weekday(past, h):
    """Each weekday keeps its own level; last week counts most (weights 5,4,4,3,3,2,2,1)."""
    weights, total = (5, 4, 4, 3, 3, 2, 2, 1), Fraction(0)
    for ahead in range(h):
        top = bottom = 0
        back = 7 - ahead % 7
        for weight in weights:
            if back > len(past):
                break
            top, bottom, back = top + weight * past[-back], bottom + weight, back + 7
        total += Fraction(top, bottom) if bottom else 0
    return total


def guess(past, h, method='ours'):
    """'ours' is halfway between the plain average and the weekday pattern: steadier than either alone on thin books."""
    if method == 'ours':
        return (guess(past, h, 'average') + _weekday(past, h)) / 2
    window = past[-56:] if method == 'average' else past[-h:]
    return Fraction(sum(window) * h, len(window))


def _spread(tests, now, h):
    """The size of miss that would have covered about four of five finished guesses."""
    misses = sorted(abs(t['ours'] - t['actual']) for t in tests if t['origin'] + h <= now)
    if len(misses) < ENOUGH:
        return None
    return misses[min(len(misses), -(-(len(misses) + 1) * COVER[h].numerator // COVER[h].denominator)) - 1]


def walk(series, h, steady=None):
    """Guess every past week from the days before it. The paper baselines get the days as they were."""
    steady = calm(series) if steady is None else steady
    tests = []
    for origin in range(WARM_UP, len(series) - h + 1, STEP):
        past = series[:origin]
        row = dict(origin=origin, actual=sum(series[origin:origin + h]), ours=guess(steady[:origin], h),
                   **{m: guess(past, h, m) for m in BASELINES})
        spread = _spread(tests, origin, h)
        row['held'] = None if spread is None else abs(row['ours'] - row['actual']) <= spread
        tests.append(row)
    return tests


def error_pct(tests, key):
    """Total miss as a share of total money. None when nothing moved."""
    actual = sum(abs(t['actual']) for t in tests)
    return round(float(100 * sum(abs(t[key] - t['actual']) for t in tests) / actual), 1) if actual else None


def score(tests):
    ranged = [t for t in tests if t['held'] is not None]
    return dict(weeks_tested=len(tests), error_pct=error_pct(tests, 'ours'),
                baselines={b: error_pct(tests, b) for b in BASELINES},
                range_tests=len(ranged), range_held=sum(t['held'] for t in ranged))


def kept_since(ds, start, end):
    """The first day of unbroken records. One entry with a wrong year must not pass for years of quiet, exact guesses."""
    days = sorted({e.effective_on for e in ds.events if e.status == 'cleared' and start <= e.effective_on <= end})
    for before, after in zip(days, days[1:]):
        if (after - before).days > BROKEN:
            start = after
    if days and (end - days[-1]).days > BROKEN:
        return None
    return max(start, days[0] if days and (days[0] - start).days > BROKEN else start, end - timedelta(days=LONGEST - 1))


def lowest(ds, receipts, h, balance_minor, usual_in, usual_out, billed, spread):
    """Walk the days ahead with usual trade and what is already written down, and keep the worst day.

    Usual trade includes paying ordinary bills. So on each day the larger of the two is taken, usual bill payments or
    the bills that fall due by then, never both. Money coming in is read the same way: usual sales, or what is written
    down to arrive by then.
    """
    due, coming = [0] * (h + 1), [0] * (h + 1)
    for day, moves in scheduled_movements(ds, receivables=receipts).items():
        ahead = (day - ds.as_of).days
        if ahead <= h:
            for direction, amount, _ in moves:
                (due if direction == 'outflow' else coming)[ahead] += amount
    worst, on, owed, expected = balance_minor, 0, 0, 0
    for d in range(1, h + 1):
        owed, expected = owed + due[d], expected + coming[d]
        # A bad week costs less than a bad month, but more than its share of one.
        margin = 0 if spread is None else isqrt(int(spread * spread) * d // h)
        left = round(balance_minor + max(usual_in * d / h, expected) - (usual_out - billed) * d / h - max(billed * d / h, owed)) - margin
        if left < worst:
            worst, on = left, d
    return worst, on, owed


def outlook(ds, start, balance_minor, reserve_minor, receipts=()):
    """The next 7 and 30 days if trade goes on as usual, with the error of the same guess on past weeks."""
    # Today is still being written down, so it would look like a bad day.
    end = ds.as_of - timedelta(days=1)
    start = kept_since(ds, start, end)
    days = 0 if start is None else (end - start).days + 1
    if days < WARM_UP + HORIZONS[0]:
        return dict(ready=False, days_recorded=max(0, days), days_needed=WARM_UP + HORIZONS[0], horizons=[])
    flows = {'in': daily(ds.events, 'inflow', start, end), 'out': daily(ds.events, 'outflow', start, end)}
    flows['net'] = [a - b for a, b in zip(flows['in'], flows['out'])]
    steady = {name: calm(flows[name]) for name in ('in', 'out')}
    billed = calm(daily(ds.events, 'outflow', start, end, billed=True))
    steady['net'] = [a - b for a, b in zip(steady['in'], steady['out'])]
    horizons = []
    for h in HORIZONS:
        row = dict(days=h)
        for name, series in flows.items():
            tests = walk(series, h, steady[name])
            middle, spread = round(guess(steady[name], h)), _spread(tests, len(series), h)
            low = None if spread is None else round(middle - spread)
            row[name] = dict(expected_minor=middle, high_minor=None if spread is None else round(middle + spread),
                             low_minor=low if low is None or name == 'net' else max(0, low), **score(tests))
        spread = _spread(walk(flows['net'], h, steady['net']), len(flows['net']), h)
        into, out = guess(steady['in'], h), guess(steady['out'], h)
        worst, on, owed = lowest(ds, receipts, h, balance_minor, into, out, min(guess(billed, h), out), spread)
        row.update(due_minor=owed, lowest_minor=worst, lowest_on=(ds.as_of + timedelta(days=on)).isoformat(),
                   need_minor=max(0, reserve_minor - worst))
        horizons.append(row)
    return dict(ready=True, days_recorded=days, days_needed=WARM_UP + HORIZONS[0], horizons=horizons)
