"""How wrong is the "if trade goes on as usual" forecast? Tested week by week, each guess from earlier days only.

Real: one year of daily sales of a UK online shop (UCI Online Retail, CC BY 4.0, doi 10.24432/C5BW33), money in only.
Made up: small shops with weekly rhythm, slow growth or decline, an Eid-like rush, closed days and thin books, and
two harder groups: shops growing 1% a day and shops whose trade suddenly triples.

The rule for switching method was settled on made-up shops with seeds 101, 202 and 7 and the first 240 days of the real
file. The made-up shops scored here have seeds that were not used for that. The real file is not a clean holdout: we had
seen its scores before, for two earlier designs. The first of those switched method freely and lost to the plain average.
"""
import csv
from datetime import date, timedelta
import hashlib
import json
from pathlib import Path
import random

from api.app.services.finance import Dataset
from api.app.services.outlook import HORIZONS, NEEDED, _spread, calm, choose, guess, left_over, lowest, score, walk

FIXTURE = Path(__file__).with_name('fixtures') / 'online_retail_daily.csv'
VERSION = 'forecast-holdout-2'
SEED, RESERVE_DAYS = 20261229, 5


def real():
    rows = {date.fromisoformat(r['date']): int(r['sales_pence']) for r in csv.DictReader(FIXTURE.open(encoding='utf-8'))}
    first, last = min(rows), max(rows) - timedelta(days=1)  # the last day stops at midday
    return [rows.get(first + timedelta(days=i), 0) for i in range((last - first).days + 1)]


def shop(rng, days, daily_growth=None, jump=1):
    level, drift = rng.randint(200_000, 3_000_000), rng.uniform(-.0015, .0025) if daily_growth is None else daily_growth
    week = [rng.uniform(.6, 1.5) for _ in range(7)]
    week[rng.randrange(7)] *= rng.choice((0, 0, 1))
    rush, moved = rng.randrange(60, max(61, days - 20)), rng.randrange(min(70, days - 1), max(71, days - 70))
    out = []
    for d in range(days):
        value = level * (1 + drift) ** d * week[d % 7] * rng.lognormvariate(0, .3) * (1.8 if rush <= d < rush + 10 else 1) * (jump if d > moved else 1)
        out.append(0 if rng.random() < .04 else round(value))
    return out


def holdout(seed=SEED):
    """Every made-up book that is scored, always the same for one seed."""
    rng = random.Random(seed)
    long = lambda: rng.randint(180, 365)  # noqa: E731
    return dict(made_up=[shop(rng, long()) for _ in range(40)], thin_books=[shop(rng, rng.randint(45, 80)) for _ in range(40)],
                fast_growth=[shop(rng, long(), daily_growth=.01) for _ in range(20)], sudden_jump=[shop(rng, long(), jump=3) for _ in range(20)])


def fingerprint(books):
    return hashlib.sha256(json.dumps(books, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def together(books, h):
    """Every shop counts the same, whatever its size."""
    walks = [walk(b, h) for b in books]
    totals = [t for t in (score(w, h) for w in walks) if t['weeks_tested']]
    if not totals:
        return None
    mean = lambda values: round(sum(values) / len(values), 1)  # noqa: E731
    return dict(shops=len(totals), weeks_tested=sum(t['weeks_tested'] for t in totals), error_pct=mean([t['error_pct'] for t in totals]),
                bias_pct=mean([t['bias_pct'] for t in totals]), baselines={b: mean([t['baselines'][b] for t in totals]) for b in totals[0]['baselines']},
                guesses_not_from_the_blend=sum(r['method'] != 'blend' for w in walks for r in w),
                range_tests=sum(t['range_tests'] for t in totals), range_held=sum(t['range_held'] for t in totals))


def shortfalls(seed, h, shops=40):
    """Does it say beforehand that cash will fall below the reserve? Made-up cash books: sales in, costs out, no large single bills."""
    rng, first = random.Random(seed), date(2026, 1, 1)
    empty = Dataset(opening_source_id='o', opening_on=first, as_of=first, opening_balance_minor=0, currency='BDT', invoices=[], events=[])
    counts = {k: dict(right=0, false_alarm=0, missed=0, days_ahead=[]) for k in ('expected', 'careful', 'average')}
    weeks = events = 0
    for _ in range(shops):
        into = shop(rng, 300)
        out = shop(rng, 300)
        scale = sum(into) / sum(out) * rng.uniform(.9, 1.1)
        out = [round(x * scale) for x in out]
        reserve = RESERVE_DAYS * sum(out) // len(out)
        cash, held = reserve * rng.uniform(2, 6), []
        for a, b in zip(into, out):
            held.append(round(cash))
            cash += a - b
            if cash < reserve / 2:   # the owner puts money in and carries on
                cash = reserve * 3
        steady = [calm(into), calm(out)]
        tests = [walk(s, h, q) for s, q in zip((into, out), steady)]
        net = left_over(*tests, h)
        for now in range(NEEDED[h], 300 - h, 7):
            if held[now] < reserve:
                continue
            path, breach = held[now], None
            for d in range(h):
                path += into[now + d] - out[now + d]
                if path < reserve and breach is None:
                    breach = d + 1
            weeks, events = weeks + 1, events + (breach is not None)
            usual = [guess(q[:now], h, choose(t, now, h)) for q, t in zip(steady, tests)]
            plain = [guess(s[:now], h, 'average') for s in (into, out)]
            said = dict(expected=lowest(empty, (), h, held[now], *usual, 0, None)[0], careful=lowest(empty, (), h, held[now], *usual, 0, _spread(net, now, h))[0],
                        average=lowest(empty, (), h, held[now], *plain, 0, None)[0])
            for name, worst in said.items():
                c = counts[name]
                if worst < reserve and breach:
                    c['right'] += 1
                    c['days_ahead'].append(breach)
                elif worst < reserve:
                    c['false_alarm'] += 1
                elif breach:
                    c['missed'] += 1
    share = lambda a, b: round(100 * a / (a + b), 1) if a + b else None  # noqa: E731
    return dict(weeks=weeks, weeks_with_a_shortfall=events, **{k: dict(precision_pct=share(c['right'], c['false_alarm']), recall_pct=share(c['right'], c['missed']),
                middle_days_ahead=sorted(c['days_ahead'])[len(c['days_ahead']) // 2] if c['days_ahead'] else None) for k, c in counts.items()})


def run(seed=SEED):
    books, series = holdout(seed), real()
    out = dict(dataset=dict(version=VERSION, seed=seed, made_up_sha256=fingerprint(books), real_sha256=fingerprint(series)),
               real=dict(source='UCI Online Retail, daily sales in pence, UK orders', days=len(series), clean_holdout=False), shortfalls={})
    for h in HORIZONS:
        out['real'][str(h)] = score(walk(series, h), h)
        out['shortfalls'][str(h)] = shortfalls(seed, h)
        for name, group in books.items():
            out.setdefault(name, {})[str(h)] = together(group, h)
    # A plain statement, not a target: on ordinary shops this forecast and a paper average are close to a tie.
    out['no_worse_than_paper_on_ordinary_shops'] = {str(h): out['made_up'][str(h)]['error_pct'] <= min(out['made_up'][str(h)]['baselines'].values()) for h in HORIZONS}
    return out


if __name__ == '__main__':
    print(json.dumps(run(), indent=2))
