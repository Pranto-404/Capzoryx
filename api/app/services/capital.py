"""One cash gap, and every way to close it, side by side: collect earlier, pay later, buy later, or borrow.

The order is on purpose. Money customers already owe comes first, then payments and purchases the owner says can wait,
and a lender's quote only for what is still missing. Every figure is an exact integer worked out from the books and from
what the owner typed. An unknown cost stays unknown and is never read as free. Nothing here writes or sends anything.
"""
from datetime import date, timedelta
from typing import Annotated, Literal

from pydantic import Field, model_validator

from api.app.contracts import Contract, ISODate, Minor, PositiveMinor, RecordId, ScenarioRequest
from api.app.copilot.gapfix import best_plan
from api.app.services.finance import CashAdjustment, project_cashflow, scheduled_movements
from api.app.services.financing import FinancingMatchRequest, LenderQuote, match_financing
from api.app.services.receivables import ExpectedReceipt

HORIZON = 30
FURTHEST = 365


class Wait(Contract):
    """A payment in the books that the owner thinks can be made later."""
    source_id: RecordId
    pay_on: ISODate
    kind: Literal['expense', 'stock'] = 'expense'
    cost_minor: Minor | None = None


class Purchase(Contract):
    """Something the owner means to buy and has not written down yet."""
    label: Annotated[str, Field(min_length=1, max_length=80)]
    amount_minor: PositiveMinor
    planned_on: ISODate
    can_wait_until: ISODate | None = None


class CapitalRequest(Contract):
    waits: Annotated[list[Wait], Field(max_length=20)] = []
    purchases: Annotated[list[Purchase], Field(max_length=10)] = []
    quotes: Annotated[list[LenderQuote], Field(max_length=10)] = []

    @model_validator(mode='after')
    def once(self):
        if len({w.source_id for w in self.waits}) != len(self.waits):
            raise ValueError('Each payment can be moved once')
        if len({q.quote_id for q in self.quotes}) != len(self.quotes):
            raise ValueError('Duplicate quote IDs')
        return self


class Problem(ValueError):
    """The request does not fit the books. The text is an error code."""


def receipts(items, kind):
    """Money customers owe, on the day each view expects it. The same three views as the cash radar."""
    if kind == 'ON_TIME':
        return [ExpectedReceipt(i['receivable_id'], date.fromisoformat(i['due_on']), i['amount_minor']) for i in items]
    kept = [i for i in items if (i['status'] != 'doubtful' if kind == 'REALISTIC' else i['status'] == 'on_time' and not i['overdue_days'])]
    return [ExpectedReceipt(i['receivable_id'], date.fromisoformat(i['expected_on']), i['amount_minor']) for i in kept]


def peak(forecast):
    return max(day['shortfall_minor'] for day in forecast['days'])


def _moved(day, to, amount, source):
    return [CashAdjustment(day, 'outflow', -amount, source), CashAdjustment(to, 'outflow', amount, source)]


def _waiting(ds, request, upcoming):
    """The what-if changes the owner typed, checked against the books: {'expense': (moves, actions), 'stock': …} and planned buys."""
    first, limit = ds.as_of + timedelta(days=1), ds.as_of + timedelta(days=FURTHEST)
    changes = {'expense': ([], []), 'stock': ([], [])}
    for wait in request.waits:
        if wait.source_id not in upcoming:
            raise Problem('PAYMENT_NOT_FOUND')
        day, amount = upcoming[wait.source_id]
        if not day < wait.pay_on <= limit:
            raise Problem('NEW_DATE_MUST_BE_LATER')
        moves, actions = changes[wait.kind]
        moves += _moved(day, wait.pay_on, amount, wait.source_id)
        actions.append(dict(kind='pay_later', source_id=wait.source_id, scheduled_on=day.isoformat(), move_to=wait.pay_on.isoformat(),
                            amount_minor=amount, cost_minor=wait.cost_minor))
    planned = []
    for n, buy in enumerate(request.purchases):
        if not ds.as_of <= buy.planned_on <= limit:
            raise Problem('PLANNED_DATE_OUT_OF_RANGE')
        day, source = max(first, buy.planned_on), f'planned-{n + 1}'
        planned.append(CashAdjustment(day, 'outflow', buy.amount_minor, source))
        if buy.can_wait_until is not None:
            if not day < buy.can_wait_until <= limit:
                raise Problem('NEW_DATE_MUST_BE_LATER')
            moves, actions = changes['stock']
            moves += _moved(day, buy.can_wait_until, buy.amount_minor, source)
            actions.append(dict(kind='buy_later', source_id=source, label=buy.label, scheduled_on=day.isoformat(),
                                move_to=buy.can_wait_until.isoformat(), amount_minor=buy.amount_minor, cost_minor=None))
    return planned, changes


def _quotes(ds, reserve_minor, request, expected, extra, gap):
    """Every quote tested on the same books, after the free options were counted."""
    if any(q.currency != ds.currency for q in request.quotes):
        raise Problem('QUOTE_CURRENCY_MISMATCH')
    if any(q.quoted_on > ds.as_of for q in request.quotes):
        raise Problem('QUOTE_DATE_AFTER_SNAPSHOT')
    terms = [q.model_dump_json(exclude={'quote_id', 'quote_source', 'quoted_on'}) for q in request.quotes]
    if len(set(terms)) != len(terms):
        raise Problem('SAME_QUOTE_TWICE')
    if not request.quotes:
        return []
    try:
        found = match_financing(ds, reserve_minor, FinancingMatchRequest(as_of=ds.as_of, quotes=request.quotes), expected, extra)
    except ValueError:
        raise Problem('QUOTE_TERMS_INVALID') from None
    out = []
    for q in found['quotes']:
        left = max(0, reserve_minor - q['lowest_30_day_balance_with_financing_minor'])
        notes = ['QUOTE_NOT_VERIFIED', *q['warnings']]
        if q['status'] != 'FITS_CASH_FLOW':
            notes.append(q['status'])
        out.append(dict(id='quote:' + q['quote_id'], type='LENDER_QUOTE', label=q['lender_name'], expected_effect_minor=max(0, gap - left),
                        cost_minor=q['total_cost_minor'], residual_gap_minor=left, risk_notes=notes, actions=[], effective_annual_rate_bps=q['effective_annual_rate_bps'],
                        fits=q['status'] == 'FITS_CASH_FLOW' and 'QUOTE_OLDER_THAN_30_DAYS' not in q['warnings'], source=q['quote_source']))
    return out


def assess(ds, reserve_minor, items, request, usual=None):
    """`items` come from radar.expected, `usual` from outlook.outlook. Returns the gap in each view and the options against it."""
    scenario = ScenarioRequest(as_of=ds.as_of, horizon_days=HORIZON, reserve_minor=reserve_minor)
    first, last = ds.as_of + timedelta(days=1), ds.as_of + timedelta(days=HORIZON)
    upcoming = {source: (day, amount) for day, moves in scheduled_movements(ds).items() for direction, amount, source in moves if direction == 'outflow'}
    planned, changes = _waiting(ds, request, upcoming)

    views, scenarios = {}, []
    for kind in ('ON_TIME', 'REALISTIC', 'STRESS'):
        views[kind] = forecast = project_cashflow(ds, scenario, receipts(items, kind), planned)
        gap = peak(forecast)
        worst = next((n for n, d in enumerate(forecast['days']) if d['shortfall_minor'] == gap), 0) if gap else 0
        ids = [s for d in forecast['days'][:worst + 1] for s in d['source_ids']] if gap else []
        scenarios.append(dict(kind=kind, first_breach_on=forecast['first_shortfall_on'], peak_gap_minor=gap,
                              lowest_minor=forecast['minimum_balance_minor'], assumptions=[kind], supporting_record_ids=sorted(set(ids))[:50]))
    month = next((h for h in (usual or {}).get('horizons', []) if h['days'] == HORIZON), None)
    if month:
        # Planned buys are not in the usual-trade guess, so they are added in full to stay on the safe side.
        extra = sum(p.delta_minor for p in planned if p.day <= last)
        short = max(0, reserve_minor - month['lowest_minor'] + extra)
        scenarios.append(dict(kind='USUAL_TRADE', first_breach_on=month['lowest_on'] if short else None, peak_gap_minor=short,
                              lowest_minor=month['lowest_minor'] - extra, assumptions=['USUAL_TRADE'], supporting_record_ids=[]))

    base = views['REALISTIC']
    gap, breach = peak(base), base['first_shortfall_on']
    thin = usual is None or usual['days_recorded'] < usual['days_needed']
    status = 'READY' if gap else 'LIMITED_DATA' if thin else 'NO_NEED'
    expected = receipts(items, 'REALISTIC')
    options, steps, used, left = [], [], list(planned), gap

    def add(identity, kind, moves, actions, notes, cost=None):
        alone = peak(project_cashflow(ds, scenario, expected, [*planned, *moves]))
        options.append(dict(id=identity, type=kind, required_by=breach, expected_effect_minor=max(0, gap - alone), cost_minor=cost,
                            residual_gap_minor=alone, risk_notes=notes, actions=actions, requires_human_confirmation=True))

    if gap:
        plan = best_plan(ds, scenario, expected, base, planned)
        if plan:
            add('early-collection', 'EARLY_COLLECTION', plan['adjustments'], plan['actions'], ['CUSTOMER_MAY_REFUSE', 'COST_NOT_KNOWN'])
            used += plan['adjustments']
            steps.append(dict(id='early-collection', residual_gap_minor=(left := plan['remaining_gap_minor'])))
    for kind, identity, name in (('expense', 'pay-later', 'RESCHEDULE_PAYMENT'), ('stock', 'buy-later', 'DEFER_STOCK')):
        moves, actions = changes[kind]
        if not actions:
            continue
        costs = [a['cost_minor'] for a in actions]
        notes = ['ASK_THE_SUPPLIER_FIRST' if kind == 'expense' else 'STOCK_MAY_RUN_OUT']
        if None in costs:
            notes.append('COST_NOT_KNOWN')
        if any(a['move_to'] > last.isoformat() for a in actions):
            notes.append('STILL_DUE_AFTER_30_DAYS')
        add(identity, name, moves, actions, notes, None if None in costs else sum(costs))
        if left:
            after = peak(project_cashflow(ds, scenario, expected, [*used, *moves]))
            if after < left:
                used, left = [*used, *moves], after
                steps.append(dict(id=identity, residual_gap_minor=left))
    quotes = _quotes(ds, reserve_minor, request, expected, used if gap else planned, left)
    covered = bool(month) and not next(s for s in scenarios if s['kind'] == 'USUAL_TRADE')['peak_gap_minor']
    for q in quotes:
        q.update(required_by=breach, requires_human_confirmation=True, needed=bool(left))
        if gap and not left:
            q['risk_notes'].append('OTHER_OPTIONS_ALREADY_CLOSE_THE_GAP')
        elif gap and covered:
            q['risk_notes'].append('USUAL_SALES_MAY_COVER_IT')
        elif not gap:
            q['risk_notes'].append('NO_GAP_FOUND')
    best = next((q for q in quotes if q['fits']), None) if left else None
    if best:
        steps.append(dict(id=best['id'], residual_gap_minor=best['residual_gap_minor']))
    return dict(as_of=ds.as_of.isoformat(), currency=ds.currency, reserve_minor=reserve_minor, horizon_days=HORIZON, status=status,
                decided_on='REALISTIC', gap_minor=gap, first_breach_on=breach, scenarios=scenarios, options=options + quotes, steps=steps,
                gap_after_steps_minor=steps[-1]['residual_gap_minor'] if steps else gap, needed_from_lender_minor=left,
                usual_sales_may_cover_it=bool(gap and covered), days_recorded=(usual or {}).get('days_recorded', 0),
                upcoming=[dict(source_id=s, on=max(first, d).isoformat(), amount_minor=a) for s, (d, a) in sorted(upcoming.items(), key=lambda x: (x[1][0], x[0])) if d <= last][:100])
