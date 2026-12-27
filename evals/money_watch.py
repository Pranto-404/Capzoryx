"""Money watch on made-up shops with planted trouble: how much is caught, how often honest entries are flagged, how fast.

Every shop is invented. Planted trouble: the same bill twice, a supplier name that only looks right, a bill split to
stay under the limit, a jump in a known supplier's bill, a big bill from a stranger, an odd payment, a payment made
twice. Also planted: honest oddities (a big Eid order, a new honest supplier, a yearly rent) that a good watch should
mostly leave alone. "Quiet thief" cases stay under every rule on purpose; they show what this cannot catch.
"""
from collections import Counter, defaultdict
from datetime import date, timedelta
import json
import random
import time

from api.app.services.finance import validated
from api.app.services.watch import look

LIMIT = 5_000_000
NAMES = ('rahman-logistics', 'dhaka-packaging', 'shapla-textile', 'karim-traders', 'meghna-foods', 'padma-paper', 'jamuna-steel', 'nila-fabrics')


def made_shop(rng, plant):
    start, bills, cash, bad = date(2026, 1, 1), [], [], set()
    usual = {n: rng.randint(400_000, 1_800_000) for n in rng.sample(NAMES, 5)}

    def bill(vendor, amount, day, number=None):
        i = f'b{len(bills)}'
        issued = start + timedelta(days=day)
        bills.append(dict(source_record_id=i, invoice_id=i, vendor_id=vendor, invoice_number=number or f'N{len(bills):04d}X{rng.randint(100, 999)}',
                          issued_on=str(issued), due_on=str(issued + timedelta(days=14)), amount_minor=amount, currency='BDT', status='open'))
        return i

    def pay(amount, day):
        i = f'c{len(cash)}'
        cash.append(dict(source_record_id=i, event_id=i, direction='outflow', status='cleared', effective_on=str(start + timedelta(days=day)),
                         amount_minor=amount, currency='BDT', invoice_id=None))
        return i
    for day in range(200):
        for vendor, level in usual.items():
            if rng.random() < .06:
                bill(vendor, round(level * rng.lognormvariate(0, .25)), day)
        if rng.random() < .8:
            pay(round(120_000 * rng.lognormvariate(0, .5)), day)
    vendor, level = rng.choice(list(usual.items()))
    # honest oddities, never counted as trouble
    bill(vendor, round(level * 1.9), 150)
    bill('new-honest-supplier', rng.randint(500_000, 1_500_000), 155)
    pay(600_000, 160)
    if plant == 'DUPLICATE_BILL':
        a = bill(vendor, level, 170, 'INV-7741')
        bad = {a, bill(vendor, level, 170, 'INV 7741')}
    elif plant == 'LOOKALIKE_NAME':
        fake = rng.choice((vendor.replace('a', 'а', 1), vendor + 's', vendor.replace('l', '1', 1) if 'l' in vendor else vendor + 'e'))
        bad = {bill(fake, level, 172)}
    elif plant == 'SPLIT_BILLS':
        bad = {bill(vendor, 4_600_000, 171), bill(vendor, 4_400_000, 172)}
    elif plant == 'BILL_JUMP':
        bad = {bill(vendor, round(level * rng.uniform(3, 6)), 173)}
    elif plant == 'NEW_SUPPLIER_BIG':
        bad = {bill('quick-solution-bd', round(max(usual.values()) * rng.uniform(3, 6)), 174)}
    elif plant == 'UNUSUAL_AMOUNT':
        bad = {pay(rng.randint(1_500_000, 6_000_000), 175)}
    elif plant == 'PAID_TWICE':
        amount = rng.randint(300_000, 900_000)
        bad = {pay(amount, 176), pay(amount, 176 + rng.randint(0, 1))}
    elif plant == 'QUIET_THIEF':
        bad = {pay(round(130_000 * rng.lognormvariate(0, .2)), 170 + i) for i in range(5)}
    ds = validated(dict(opening_source_id='opening-zero', opening_on='2025-12-31', as_of='2026-07-19', opening_balance_minor=0, currency='BDT', invoices=bills, events=cash))
    return ds, bad


def caught(cases, bad, ds):
    """(true hits, false hits, whether the planted trouble was found)"""
    bad = set(bad)
    hit = [c for c in cases if bad & set(c['source_ids'])]
    return len(hit), len(cases) - len(hit), bool(hit)


def three_times(ds):
    """What many bookkeepers do: look at anything over three times the average."""
    amounts = [i.amount_minor for i in ds.invoices] + [e.amount_minor for e in ds.events]
    line = 3 * sum(amounts) / len(amounts)
    return [dict(source_ids=[x.source_record_id]) for x in [*ds.invoices, *ds.events] if x.amount_minor > line]


def run(seed=20261228, shops=30):
    rng = random.Random(seed)
    kinds = ('DUPLICATE_BILL', 'LOOKALIKE_NAME', 'SPLIT_BILLS', 'BILL_JUMP', 'NEW_SUPPLIER_BIG', 'UNUSUAL_AMOUNT', 'PAID_TWICE', 'QUIET_THIEF')
    recall, totals, base, records, flagged_honest, times, wrong_by = defaultdict(list), Counter(), Counter(), 0, 0, [], Counter()
    for kind in (*kinds, None):
        for _ in range(shops):
            ds, bad = made_shop(rng, kind)
            began = time.perf_counter()
            cases = look(ds, LIMIT, window=0)
            times.append(1000 * (time.perf_counter() - began))
            true, false, found = caught(cases, bad, ds)
            wrong_by.update(c['kind'] for c in cases if not bad & set(c['source_ids']))
            simple = caught(three_times(ds), bad, ds)
            if kind != 'QUIET_THIEF':  # reported on its own line; mixing it in would hide it
                totals.update(true=true, false=false)
                base.update(true=simple[0], false=simple[1])
            if kind:
                recall[kind].append((found, simple[2]))
            records += len(ds.invoices) + len(ds.events)
            flagged_honest += false
    planted = [x for k, v in recall.items() if k != 'QUIET_THIEF' for x in v]
    share = lambda a, b: round(100 * a / b, 1) if b else None  # noqa: E731
    out = dict(seed=seed, source='made up', shops=shops * (len(kinds) + 1), records=records,
               recall_pct={k: share(sum(f for f, _ in v), len(v)) for k, v in recall.items()},
               overall=dict(recall_pct=share(sum(f for f, _ in planted), len(planted)), precision_pct=share(totals['true'], totals['true'] + totals['false']),
                            honest_entries_flagged_pct=round(100 * flagged_honest / records, 2), false_flags_by_kind=dict(wrong_by)),
               baseline_three_times_average=dict(recall_pct=share(sum(s for _, s in planted), len(planted)), precision_pct=share(base['true'], base['true'] + base['false'])),
               milliseconds=dict(median=round(sorted(times)[len(times) // 2], 1), slowest=round(max(times), 1)))
    out['gate_passed'] = out['overall']['recall_pct'] >= 85 and out['overall']['precision_pct'] >= 60
    return out


if __name__ == '__main__':
    report = run()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report['gate_passed'] else 1)
