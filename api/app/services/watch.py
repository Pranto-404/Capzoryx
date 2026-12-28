"""Entries that deserve a second look before money leaves the shop.

Plain rules over the shop's own records. Each compares an entry only with what came before it, says what it saw in
figures, and leaves the verdict to the owner. The owner's answers feed back: a rule whose flags keep turning out
fine asks for a bigger surprise next time. A finding is a question, never an accusation.
"""
from collections import defaultdict
from datetime import timedelta
from difflib import SequenceMatcher
from functools import lru_cache
from hashlib import sha256
from math import log
from statistics import median
import re
import unicodedata

from api.app.services.finance import analyze_duplicates, invoice_key

KINDS = ('DUPLICATE_BILL', 'LOOKALIKE_NAME', 'SPLIT_BILLS', 'BILL_JUMP', 'NEW_SUPPLIER_BIG', 'UNUSUAL_AMOUNT', 'PAID_TWICE')
HIGH = ('DUPLICATE_BILL', 'LOOKALIKE_NAME', 'SPLIT_BILLS')
LEARNING = ('BILL_JUMP', 'NEW_SUPPLIER_BIG', 'UNUSUAL_AMOUNT', 'PAID_TWICE')  # duplicates and disguises never get easier
START, PER_STEP, MOST_STEPS = 3.5, 1.0, 3
WINDOW = 90
# Letters drawn alike in other alphabets. A name that only looks the same is the oldest trick in the book.
ALIKE = str.maketrans('авеікмнорстухѕјһӏԁαβεικνορτυχ', 'abeikmhopctyxsjhldabeiknoptux')


@lru_cache(maxsize=4096)
def skeleton(name):
    text = unicodedata.normalize('NFKC', name).casefold().translate(ALIKE)
    text = text.replace('0', 'o').replace('1', 'l').replace('rn', 'm').replace('vv', 'w')
    return ''.join(c for c in text if unicodedata.category(c)[0] in 'LMN')


CLOSE = .88


@lru_cache(maxsize=4096)
def _letters(text):
    """Which letters occur, as bits. A cheap first look before the slow comparison."""
    return sum(1 << b for b in {ord(c) % 191 for c in text})


def _could_match(x, y):
    p, q, enough = _letters(x), _letters(y), CLOSE / 2 * (len(x) + len(y))
    return len(x) - (p & ~q).bit_count() >= enough and len(y) - (q & ~p).bit_count() >= enough


def lookalike(a, b):
    """Two names a tired eye would take for one. "Depot 2" and "Depot 3" are honest neighbours, so numbers must agree."""
    x, y = skeleton(a), skeleton(b)
    if x == y:
        return True
    if min(len(x), len(y)) < 5 or not _could_match(x, y):
        return False
    return (re.sub(r'\D', '', a) == re.sub(r'\D', '', b)
            and SequenceMatcher(None, x, y, autojunk=False).ratio() >= CLOSE)


def steps(answers):
    """Three 'this is fine' answers raise the bar one step; one 'wrong' takes back three of them."""
    return max(0, min(MOST_STEPS, (answers.get('fine', 0) - 3 * answers.get('wrong', 0)) // 3))


def surprise(amount, earlier, floor=.15):
    """Robust distance from the usual amount, on a log scale. A few odd entries in the past do not move it."""
    logs = [log(x) for x in earlier]
    middle = median(logs)
    return .6745 * (log(amount) - middle) / max(median(abs(x - middle) for x in logs), floor)


def _case(kind, amount, sources, invoices=(), key=None, **facts):
    identity = sha256('\n'.join([kind, *(key or sorted(sources))]).encode()).hexdigest()[:32]
    return dict(id=identity, kind=kind, level='high' if kind in HIGH else 'look', amount_minor=amount,
                source_ids=sorted(sources), invoice_ids=sorted(invoices), facts=facts)


def bills(ds, limit_minor, bar):
    found, seen, by_vendor, everyone, names, twins = [], set(), defaultdict(list), [], {}, {}
    for inv in sorted(ds.invoices, key=lambda i: (i.issued_on, i.source_record_id)):
        if invoice_key(inv) in seen:  # the same bill again is the duplicate rule's business
            continue
        seen.add(invoice_key(inv))
        mine, a = by_vendor[inv.vendor_id], inv.amount_minor
        if not mine and (twin := next((v for v in names if lookalike(v, inv.vendor_id)), None)):
            twins[inv.vendor_id] = twin
        if inv.vendor_id in twins:  # every bill from the copied name, not only the first
            group, twin = [*mine, inv], twins[inv.vendor_id]
            found.append((inv.issued_on, _case('LOOKALIKE_NAME', sum(x.amount_minor for x in group), [x.source_record_id for x in group],
                                               [x.invoice_id for x in group], key=sorted([twin, inv.vendor_id]), name=inv.vendor_id, like=twin)))
        elif not mine:
            if len(everyone) >= 8:
                usual = sorted(everyone)[-(-len(everyone) * 9 // 10) - 1]
                if a > usual * (3 + bar['NEW_SUPPLIER_BIG']) // 2:
                    found.append((inv.issued_on, _case('NEW_SUPPLIER_BIG', a, [inv.source_record_id], [inv.invoice_id],
                                                       name=inv.vendor_id, usual_minor=usual)))
        elif len(mine) >= 3:
            before = [x.amount_minor for x in mine]
            if a > 2 * median(before) and surprise(a, before) > START + PER_STEP * bar['BILL_JUMP']:
                found.append((inv.issued_on, _case('BILL_JUMP', a, [inv.source_record_id], [inv.invoice_id],
                                                   name=inv.vendor_id, usual_minor=round(median(before)))))
        if limit_minor:
            near = [x for x in mine if inv.issued_on - x.issued_on <= timedelta(days=3)
                    and limit_minor // 2 < x.amount_minor <= limit_minor]
            others = [x.amount_minor for x in mine if x not in near]
            habit = len(others) >= 3 and median(others) > limit_minor // 2  # bills of this size are normal here
            if near and not habit and limit_minor // 2 < a <= limit_minor:
                group = [*near, inv]
                found.append((inv.issued_on, _case('SPLIT_BILLS', sum(x.amount_minor for x in group),
                                                   [x.source_record_id for x in group], [x.invoice_id for x in group],
                                                   name=inv.vendor_id, limit_minor=limit_minor, count=len(group))))
        names.setdefault(inv.vendor_id)
        mine.append(inv)
        everyone.append(a)
    return found


def payments(ds, bar):
    """Cash paid out without a bill behind it."""
    found, earlier, recent = [], [], []
    for e in sorted((x for x in ds.events if x.status == 'cleared' and x.direction == 'outflow' and not x.invoice_id),
                    key=lambda x: (x.effective_on, x.source_record_id)):
        a = e.amount_minor
        if len(earlier) >= 12:
            usual = round(median(earlier))
            if a > 3 * usual and surprise(a, earlier) > START + PER_STEP * bar['UNUSUAL_AMOUNT']:
                found.append((e.effective_on, _case('UNUSUAL_AMOUNT', a, [e.source_record_id], usual_minor=usual)))
            twin = next((x for x in recent if x.amount_minor == a and e.effective_on - x.effective_on <= timedelta(days=1)), None)
            if twin and a >= usual * (2 + bar['PAID_TWICE']):
                found.append((e.effective_on, _case('PAID_TWICE', a, [twin.source_record_id, e.source_record_id], usual_minor=usual)))
        earlier.append(a)
        recent = [*recent[-30:], e]
    return found


def look(ds, limit_minor=0, answers=None, window=WINDOW):
    """Every finding from the last `window` days, newest first. `answers` = {kind: {'fine': n, 'wrong': n}}."""
    bar = {k: steps((answers or {}).get(k, {})) if k in LEARNING else 0 for k in KINDS}
    dated = bills(ds, limit_minor, bar) + payments(ds, bar)
    issued = {i.invoice_id: i for i in ds.invoices}
    for flag in analyze_duplicates(ds):
        group = [issued[i] for i in flag['invoice_ids']]
        dated.append((max(i.issued_on for i in group), _case('DUPLICATE_BILL', max(i.amount_minor for i in group), flag['source_ids'],
                                                             flag['invoice_ids'], name=group[0].vendor_id, count=len(group))))
    since = ds.as_of - timedelta(days=window) if window else None
    unique = {}
    for day, case in sorted(dated, key=lambda x: (x[0], x[1]['id'])):
        if since is None or day >= since:
            unique[case['id']] = dict(case, on=day.isoformat())
    return sorted(unique.values(), key=lambda c: (c['on'], c['level'] == 'high', c['amount_minor']), reverse=True)


def drift(ds):
    """Has ordinary spending moved, so that yesterday's idea of usual no longer fits?"""
    day = ds.as_of - timedelta(days=30)
    paid = [e for e in ds.events if e.status == 'cleared' and e.direction == 'outflow']
    now = [e.amount_minor for e in paid if e.effective_on > day]
    before = [e.amount_minor for e in paid if day - timedelta(days=90) < e.effective_on <= day]
    if len(now) < 8 or len(before) < 12:
        return None
    return dict(usual_now_minor=round(median(now)), usual_before_minor=round(median(before)),
                moved=not .67 <= median(now) / median(before) <= 1.5)
