"""What the shop usually takes in and pays out, guessed from its own past, with the guess tested on that same past.

The 30-day view elsewhere adds up only what is already written down. This module answers the other half of the
question: if trade goes on as it has, how much comes in, and how wrong has that kind of guess been here before?
Every past week is guessed using only the days before it, so the error shown is one the owner would really have seen.
Integers in, integers out; no model, no network.

Four plain methods are tried on every past week. The blend is used unless another has been clearly better on this shop's
own finished guesses, so the choice never sees the week it is judged on. Money already written down is kept apart from
the guess: `confirmed` needs no history, the 7-day guess needs five weeks and the 30-day guess needs thirteen.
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
# Five weeks say something about next week. They say little about next month, so that one waits for six finished tests.
NEEDED = {7: WARM_UP + 7, 30: WARM_UP + 30 + STEP * (ENOUGH - 1)}
PROVEN, RECENT, BETTER = 10, 13, Fraction(4, 5)  # switch only when a fifth better over the last 13 finished guesses, of at least 10
# Aimed at four of five. Month-long guesses overlap and share their luck, so on made-up shops they needed a wider net.
COVER = {7: Fraction(4, 5), 30: Fraction(9, 10)}
METHODS = ('blend', 'average', 'repeat', 'typical')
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


def _typical(past, h):
    """An ordinary week: the last eight without the best and the worst one."""
    weeks = sorted(sum(past[len(past) - 7 * n - 7:len(past) - 7 * n]) for n in range(min(8, len(past) // 7)))
    weeks = weeks[1:-1] if len(weeks) >= 5 else weeks
    return Fraction(sum(weeks) * h, 7 * len(weeks))


def guess(past, h, method='blend'):
    """The blend is halfway between the plain average and the weekday pattern: steadier than either alone on thin books."""
    if method == 'blend':
        return (guess(past, h, 'average') + _weekday(past, h)) / 2
    if method == 'typical':
        return _typical(past, h)
    window = past[-56:] if method == 'average' else past[-h:]
    return Fraction(sum(window) * h, len(window))


def choose(tests, now, h):
    """The method to use on day `now`, from guesses that were already finished by then."""
    done = [t for t in tests if t['origin'] + h <= now][-RECENT:]
    if len(done) < PROVEN:
        return 'blend'
    miss = {m: sum(abs(t['tried'][m] - t['actual']) for t in done) for m in METHODS}
    best = min(METHODS, key=miss.get)
    return best if miss[best] < BETTER * miss['blend'] else 'blend'


def _spread(tests, now, h):
    """The size of miss that would have covered about four of five finished guesses."""
    misses = sorted(abs(t['ours'] - t['actual']) for t in tests if t['origin'] + h <= now)
    if len(misses) < ENOUGH:
        return None
    return misses[min(len(misses), -(-(len(misses) + 1) * COVER[h].numerator // COVER[h].denominator)) - 1]


def _ranged(tests, h):
    """Say for every past guess whether the range known on that day would have held."""
    for i, row in enumerate(tests):
        spread = _spread(tests[:i], row['origin'], h)
        row.update(spread=spread, held=None if spread is None else abs(row['ours'] - row['actual']) <= spread)
    return tests


def walk(series, h, steady=None):
    """Guess every past week from the days before it. The paper baselines get the days as they were."""
    steady = calm(series) if steady is None else steady
    tests = []
    for origin in range(WARM_UP, len(series) - h + 1, STEP):
        tried = {m: guess(steady[:origin], h, m) for m in METHODS}
        method = choose(tests, origin, h)
        tests.append(dict(origin=origin, actual=sum(series[origin:origin + h]), tried=tried, method=method, ours=tried[method],
                          **{m: guess(series[:origin], h, m) for m in BASELINES}))
    return _ranged(tests, h)


def left_over(into, out, h):
    """What stays is what comes in less what goes out, in every past guess too, so the three figures always add up."""
    return _ranged([dict(origin=a['origin'], **{k: a[k] - b[k] for k in ('actual', 'ours', *BASELINES)}) for a, b in zip(into, out)], h)


def error_pct(tests, key):
    """Total miss as a share of total money. None when nothing moved."""
    actual = sum(abs(t['actual']) for t in tests)
    return round(float(100 * sum(abs(t[key] - t['actual']) for t in tests) / actual), 1) if actual else None


def score(tests, h=None):
    ranged = [t for t in tests if t['held'] is not None]
    actual, n = sum(abs(t['actual']) for t in tests), len(tests)
    held = sum(t['held'] for t in ranged)
    return dict(weeks_tested=n, error_pct=error_pct(tests, 'ours'),
                average_miss_minor=round(sum(abs(t['ours'] - t['actual']) for t in tests) / n) if n else None,
                # Above zero: it usually guesses too high.
                bias_pct=round(float(100 * sum(t['ours'] - t['actual'] for t in tests) / actual), 1) if actual else None,
                baselines={b: error_pct(tests, b) for b in BASELINES},
                range_tests=len(ranged), range_held=held,
                average_range_minor=round(2 * sum(t['spread'] for t in ranged) / len(ranged)) if ranged else None,
                # A range that has not held about as often as it should is only "what if", and is called that.
                range_checked=h is not None and len(ranged) >= ENOUGH and held >= (COVER[h] - Fraction(1, 10)) * len(ranged))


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


def quality(events, start, end, flows, steady):
    """How complete the days are. A blank day on a weekday that is usually blank is a closed shop; any other is not explained."""
    days = (end - start).days + 1
    busy = {(e.effective_on - start).days for e in events if e.status == 'cleared' and start <= e.effective_on <= end}
    closed = {w for w in range(7) if days >= 28 and 2 * sum(d in busy for d in range(w, days, 7)) < len(range(w, days, 7))}
    blank = [d for d in range(days) if d not in busy]
    gap = run = 0
    for d in range(days):
        run = 0 if d in busy else run + 1
        gap = max(gap, run)
    return dict(closed_days=sum(d % 7 in closed for d in blank), blank_days=sum(d % 7 not in closed for d in blank), longest_gap_days=gap,
                days_since_last=days - 1 - max(busy, default=-1),
                large_days=sum(any(flows[k][d] != steady[k][d] for k in ('in', 'out')) for d in range(max(0, days - 56), days)))


def outlook(ds, start, balance_minor, reserve_minor, receipts=()):
    """The next 7 and 30 days if trade goes on as usual, with the error of the same guess on past weeks."""
    # Today is still being written down, so it would look like a bad day.
    end = ds.as_of - timedelta(days=1)
    start = kept_since(ds, start, end)
    days = 0 if start is None else max(0, (end - start).days + 1)

    def walked(h, *usual):
        worst, on, owed = lowest(ds, receipts, h, balance_minor, *usual)
        return dict(due_minor=owed, lowest_minor=worst, lowest_on=(ds.as_of + timedelta(days=on)).isoformat(), need_minor=max(0, reserve_minor - worst))
    out = dict(ready=days >= NEEDED[7], days_recorded=days, days_needed=NEEDED[7], horizons=[],
               waiting=[dict(days=h, days_needed=NEEDED[h]) for h in HORIZONS if days < NEEDED[h]],
               confirmed=[dict(days=h, **walked(h, 0, 0, 0, None)) for h in HORIZONS], records=None)
    if not days:
        return out
    flows = {'in': daily(ds.events, 'inflow', start, end), 'out': daily(ds.events, 'outflow', start, end)}
    steady = {name: calm(series) for name, series in flows.items()}
    out['records'] = quality(ds.events, start, end, flows, steady)
    billed = calm(daily(ds.events, 'outflow', start, end, billed=True))
    for h in HORIZONS:
        if days < NEEDED[h]:
            continue
        tests = {name: walk(flows[name], h, steady[name]) for name in flows}
        method = {name: choose(tests[name], days, h) for name in flows}
        usual = {name: guess(steady[name], h, method[name]) for name in flows}
        tests['net'], usual['net'] = left_over(tests['in'], tests['out'], h), usual['in'] - usual['out']
        row = dict(days=h, methods=method)
        for name, middle in usual.items():
            spread = _spread(tests[name], days, h)
            low = None if spread is None else round(middle - spread)
            row[name] = dict(expected_minor=round(middle), high_minor=None if spread is None else round(middle + spread),
                             low_minor=low if low is None or name == 'net' else max(0, low), **score(tests[name], h))
        margin = _spread(tests['net'], days, h)
        out['horizons'].append(dict(row, **walked(h, usual['in'], usual['out'], min(guess(billed, h), usual['out']), margin)))
    return out
