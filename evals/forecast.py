"""How wrong is the "if trade goes on as usual" forecast? Tested week by week, each guess from earlier days only.

Real: one year of daily sales of a UK online shop (UCI Online Retail, CC BY 4.0, doi 10.24432/C5BW33), money in only.
Made up: 40 small shops with weekly rhythm, slow growth or decline, an Eid-like rush, closed days and thin books.
Two designs were scored on the real file. The first picked a method for each shop by its past error and lost to the
plain average; the second, kept here, was chosen on made-up shops with other seeds. Both results are in the docs.
"""
import csv
from datetime import date, timedelta
import json
from pathlib import Path
import random

from api.app.services.outlook import HORIZONS, score, walk

FIXTURE = Path(__file__).with_name('fixtures') / 'online_retail_daily.csv'


def real():
    rows = {date.fromisoformat(r['date']): int(r['sales_pence']) for r in csv.DictReader(FIXTURE.open(encoding='utf-8'))}
    first, last = min(rows), max(rows) - timedelta(days=1)  # the last day stops at midday
    return [rows.get(first + timedelta(days=i), 0) for i in range((last - first).days + 1)]


def shop(rng, days):
    level, drift = rng.randint(200_000, 3_000_000), rng.uniform(-.0015, .0025)
    week = [rng.uniform(.6, 1.5) for _ in range(7)]
    week[rng.randrange(7)] *= rng.choice((0, 0, 1))
    rush = rng.randrange(60, max(61, days - 20))
    out = []
    for d in range(days):
        value = level * (1 + drift) ** d * week[d % 7] * rng.lognormvariate(0, .3) * (1.8 if rush <= d < rush + 10 else 1)
        out.append(0 if rng.random() < .04 else round(value))
    return out


def together(books, h):
    """Every shop counts the same, whatever its size."""
    totals = [score(walk(b, h)) for b in books]
    totals = [t for t in totals if t['weeks_tested']]
    mean = lambda values: round(sum(values) / len(values), 1)  # noqa: E731
    return dict(shops=len(totals), weeks_tested=sum(t['weeks_tested'] for t in totals), error_pct=mean([t['error_pct'] for t in totals]),
                baselines={b: mean([t['baselines'][b] for t in totals]) for b in totals[0]['baselines']},
                range_tests=sum(t['range_tests'] for t in totals), range_held=sum(t['range_held'] for t in totals))


def run(seed=20261228):
    rng, series = random.Random(seed), real()
    long_books, thin = [shop(rng, rng.randint(180, 365)) for _ in range(40)], [shop(rng, rng.randint(45, 80)) for _ in range(40)]
    out = dict(seed=seed, real=dict(source='UCI Online Retail, daily sales in pence, UK orders', days=len(series)), made_up={}, thin_books={})
    for h in HORIZONS:
        tests = walk(series, h)
        out['real'][str(h)] = score(tests)
        out['made_up'][str(h)] = together(long_books, h)
        out['thin_books'][str(h)] = together(thin, h)
    out['gate_passed'] = all(out['made_up'][str(h)]['error_pct'] <= min(out['made_up'][str(h)]['baselines'].values()) for h in HORIZONS)
    return out


if __name__ == '__main__':
    report = run()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report['gate_passed'] else 1)
