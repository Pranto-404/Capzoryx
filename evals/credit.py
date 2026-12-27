"""Does the screening band say anything about repayment, and does it treat kinds of shops alike? Made-up shops only.

600 invented shops keep eight months of books. The band is worked out from those books, then the same kind of loan is
given to every shop, whatever its band, and six more months are lived through. This tests the logic of the
rule. It is not evidence about real borrowers: that needs a lender's own repayment records.
"""
from collections import defaultdict
from datetime import date
import json
import time
import math
import random

from api.app.services.credit import credit_profile
from api.app.services.finance import ScenarioRequest, project_cashflow, snapshot, validated

START, KNOWN, MONTHS = date(2025, 1, 1), 8, 14
KINDS = ('steady', 'seasonal', 'small')


def month_day(m, d):
    return date(START.year + (START.month - 1 + m) // 12, (START.month - 1 + m) % 12 + 1, d)


def shop(rng, kind):
    size = rng.randint(80, 200) if kind == 'small' else rng.randint(250, 900)       # thousand taka a month
    margin, growth, noise = rng.gauss(.09, .09), rng.gauss(.004, .02), rng.uniform(.05, .22)
    swing, peak = (rng.uniform(.35, .6), rng.randrange(12)) if kind == 'seasonal' else (rng.uniform(0, .1), 0)
    out = []
    for m in range(MONTHS):
        sales = size * (1 + growth) ** m * (1 + swing * math.cos(2 * math.pi * (m - peak) / 12)) * rng.lognormvariate(0, noise)
        fixed = size * .18 * (1 - margin)
        costs = fixed + sales * (.82 * (1 - margin)) * rng.lognormvariate(0, .04)
        out.append((round(sales * 100_000), round(costs * 100_000)))
    return out, round(size * rng.uniform(.1, .9) * 100_000)


def books(flows, opening):
    events = []
    for m, (sales, costs) in enumerate(flows[:KNOWN]):
        for i in range(4):
            for direction, total in (('inflow', sales), ('outflow', costs)):
                events.append(dict(source_record_id=f'{direction}{m}-{i}', event_id=f'{direction}{m}-{i}', direction=direction, status='cleared',
                                   effective_on=str(month_day(m, 3 + 7 * i)), amount_minor=max(1, total // 4), currency='BDT', invoice_id=None))
    return validated(dict(opening_source_id='opening-zero', opening_on=str(START), as_of=str(month_day(KNOWN, 1)),
                          opening_balance_minor=opening, currency='BDT', invoices=[], events=events))


def view(ds):
    forecast = project_cashflow(ds, ScenarioRequest(as_of=ds.as_of, horizon_days=30, reserve_minor=0))
    return credit_profile(ds, balance_minor=max(0, snapshot(ds)['balance_minor']), reserve_minor=0, forecast=forecast, receipts=[])


def repaid(flows, balance, each):
    """Six equal payments. Two missed months is a default."""
    missed = 0
    for sales, costs in flows[KNOWN:]:
        balance += sales - costs
        if balance >= each:
            balance -= each
        else:
            missed += 1
    return missed < 2


def auc(scored):
    good, bad = [s for s, ok in scored if ok], [s for s, ok in scored if not ok]
    if not good or not bad:
        return None
    return round(sum((g > b) + .5 * (g == b) for g in good for b in bad) / (len(good) * len(bad)), 3)


def run(seed=20261228, shops=600):
    rng = random.Random(seed)
    by_band, by_kind, band_score, cash_score, times, changed = defaultdict(list), defaultdict(list), [], [], [], 0
    for i in range(shops):
        kind = KINDS[i % 3]
        flows, opening = shop(rng, kind)
        ds = books(flows, opening)
        began = time.perf_counter()
        c = view(ds)
        times.append(1000 * (time.perf_counter() - began))
        balance = snapshot(ds)['balance_minor']
        ok = repaid(flows, balance, round(.05 * c['average_monthly_receipts_minor']))
        by_band[c['band']].append(ok)
        by_kind[kind].append((c['band'] in 'AB', ok))
        band_score.append((c['checks_passed'], ok))
        cash_score.append((balance / max(1, c['average_monthly_receipts_minor']), ok))
        # The same books under another name, place or owner must give the same answer, to the last digit.
        renamed = ds.model_dump(mode='json')
        for e in renamed['events']:
            e['source_record_id'] = e['event_id'] = 'x' + e['event_id']
        changed += view(validated(renamed)) != c
    share = lambda rows: round(100 * sum(rows) / len(rows), 1) if rows else None  # noqa: E731
    kinds = {k: dict(shops=len(v), offered_pct=share([o for o, _ in v]), repaid_pct=share([ok for _, ok in v]),
                     offered_among_those_who_repaid_pct=share([o for o, ok in v if ok])) for k, v in by_kind.items()}
    offered = [v['offered_among_those_who_repaid_pct'] for v in kinds.values()]
    out = dict(seed=seed, source='made up', shops=shops, repaid_pct_by_band={b: dict(shops=len(v), repaid_pct=share(v)) for b, v in sorted(by_band.items())},
               ranking_auc=dict(checks_passed=auc(band_score), cash_in_hand_only=auc(cash_score)), by_kind_of_shop=kinds,
               largest_gap_points=round(max(offered) - min(offered), 1), same_books_other_label_changed=changed,
               milliseconds=dict(median=round(sorted(times)[len(times) // 2], 1), slowest=round(max(times), 1)))
    rates = out['repaid_pct_by_band']
    out['gate_passed'] = changed == 0 and rates['A']['repaid_pct'] > rates['C']['repaid_pct'] and out['ranking_auc']['checks_passed'] >= .6
    return out


if __name__ == '__main__':
    report = run()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report['gate_passed'] else 1)
