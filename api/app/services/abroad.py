"""Paying someone abroad: what each route really costs, when it lands, and whether the shop can carry it.

The owner types the quotes they were given. Nothing here sends money. Fees and the exchange margin are put into one
figure in the shop's own currency, so a "free" transfer with a poor rate cannot hide behind the word free.
"""
from datetime import timedelta
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP, localcontext
from typing import Annotated, Literal

from pydantic import Field, model_validator

from api.app.contracts import Contract, Currency, ISODate, Minor, PositiveMinor

Money = Annotated[str, Field(pattern=r'^[0-9]{1,9}(\.[0-9]{1,8})?$')]
# FATF "High-Risk Jurisdictions subject to a Call for Action", 30 October 2026.
FATF_DATE = '2026-10-30'
FATF_SOURCE = 'https://www.fatf-gafi.org/en/countries/black-and-grey-lists.html'
CALL_FOR_ACTION = {'KP': 'North Korea', 'IR': 'Iran', 'MM': 'Myanmar'}
# What a bank usually asks for. The bank decides; this only saves a second trip.
PAPERS = {
    'goods': ('contract', 'import_licence', 'tax_id', 'payee_bank', 'shipping_papers', 'goods_code'),
    'service': ('contract', 'tax_id', 'payee_bank', 'work_proof'),
    'software': ('contract', 'tax_id', 'payee_bank'),
    'other': ('contract', 'tax_id', 'payee_bank', 'reason_letter'),
}
FAR_BPS = 2000  # a rate this far from the market is more likely a slip of the hand than an offer
SHOCKS = (0, 200, 500)  # the foreign currency gets dearer by 0, 2 and 5 percent before you pay


class Quote(Contract):
    label: Annotated[str, Field(min_length=1, max_length=60, pattern=r'^[^<>\x00-\x1f]+$')]
    rate: Money                       # home currency for one unit of the foreign currency
    fee_minor: Minor = 0              # fixed fee, home currency
    fee_bps: Annotated[int, Field(strict=True, ge=0, le=2000)] = 0   # percent of the amount, home currency
    cut_minor: Minor = 0              # taken out on the way, foreign currency
    days_min: Annotated[int, Field(strict=True, ge=0, le=60)] = 1
    days_max: Annotated[int, Field(strict=True, ge=0, le=60)] = 3

    @model_validator(mode='after')
    def ordered(self):
        if self.days_max < self.days_min:
            raise ValueError('days_max must not be less than days_min')
        if Decimal(self.rate) <= 0:
            raise ValueError('rate must be more than zero')
        return self


class AbroadRequest(Contract):
    payee: Annotated[str, Field(min_length=2, max_length=120, pattern=r'^[^<>\x00-\x1f]+$')]
    country: Annotated[str, Field(pattern=r'^[A-Z]{2}$')]
    currency: Currency
    arrive_minor: PositiveMinor       # what must land, foreign currency
    pay_on: ISODate
    needed_by: ISODate | None = None
    purpose: Literal['goods', 'service', 'software', 'other'] = 'goods'
    papers: Annotated[list[Annotated[str, Field(max_length=30)]], Field(max_length=10)] = []
    quotes: Annotated[list[Quote], Field(min_length=1, max_length=6)]


def price(quote, arrive_minor, mid, home_scale, foreign_scale):
    """Cost of one route in the shop's money. Costs are rounded up, so the owner is never short by a rounding."""
    with localcontext() as ctx:
        ctx.prec = 50
        def home(minor, rate):
            return Decimal(minor) / foreign_scale * rate * home_scale
        send = arrive_minor + quote.cut_minor
        exchanged = int(home(send, Decimal(quote.rate)).to_integral_value(ROUND_CEILING))
        percent = -(-exchanged * quote.fee_bps // 10000)
        total = exchanged + percent + quote.fee_minor
        row = dict(label=quote.label, send_minor=send, exchanged_minor=exchanged, fees_minor=percent + quote.fee_minor,
                   cut_home_minor=None, rate_margin_minor=None, extra_minor=None, extra_bps=None, total_minor=total, odd_rate=False,
                   days_min=quote.days_min, days_max=quote.days_max)
        if mid is not None:
            fair = int(home(arrive_minor, mid).to_integral_value(ROUND_HALF_UP))
            cut = int(home(quote.cut_minor, mid).to_integral_value(ROUND_HALF_UP))
            extra = total - fair
            row.update(odd_rate=abs(Decimal(quote.rate) - mid) * 10000 > mid * FAR_BPS, cut_home_minor=cut, extra_minor=extra, extra_bps=round(extra * 10000 / fair) if fair else None,
                       rate_margin_minor=extra - row['fees_minor'] - cut)  # the four parts always add up to the total
        return row


def paper_list(purpose, have):
    return [dict(paper=p, have=p in have) for p in PAPERS[purpose]]


def screen(req, names):
    """What must be settled before a bank is asked. 'stop' is for a person to clear, never for this program."""
    why = []
    if names['matches']:
        why.append('name')
    if req.country in CALL_FOR_ACTION:
        why.append('country')
    papers = paper_list(req.purpose, req.papers)
    missing = [p['paper'] for p in papers if not p['have']]
    state = 'stop' if why else 'unread' if not names['readable'] else 'papers' if missing else 'ask_bank'
    return dict(state=state, why=why, papers=papers, name_check=names,
                country_check=dict(listed=req.country in CALL_FOR_ACTION, list_date=FATF_DATE, source=FATF_SOURCE))


def compare(req, *, mid, home_scale, foreign_scale, room):
    """Every route side by side. `room(day, amount)` returns the lowest balance if `amount` leaves on `day`, and whether that keeps the reserve."""
    rows = []
    for quote in req.quotes:
        row = price(quote, req.arrive_minor, mid, home_scale, foreign_scale)
        lands = req.pay_on + timedelta(days=quote.days_max)
        low, safe, on = room(req.pay_on, row['total_minor'])
        row.update(lands_from=str(req.pay_on + timedelta(days=quote.days_min)), lands_by=str(lands),
                   on_time=None if req.needed_by is None else lands <= req.needed_by,
                   lowest_minor=low, keeps_reserve=safe, short_on=on,
                   if_dearer=[dict(move_bps=s, total_minor=row['total_minor'] + -(-row['exchanged_minor'] * s // 10000)) for s in SHOCKS])
        rows.append(row)
    rows.sort(key=lambda r: (r['odd_rate'], r['on_time'] is False, not r['keeps_reserve'], r['total_minor'], r['days_max'], r['label']))
    best = rows[0] if not rows[0]['odd_rate'] and rows[0]['on_time'] is not False and rows[0]['keeps_reserve'] else None
    return dict(routes=rows, best=best and best['label'], saved_minor=max(r['total_minor'] for r in rows if not r['odd_rate']) - best['total_minor'] if best else None)


def settle(expected_total, expected_arrive, paid_minor, arrived_minor):
    """After it is done: what was planned against what happened."""
    return dict(paid_gap_minor=paid_minor - expected_total, arrived_gap_minor=arrived_minor - expected_arrive,
                matches=paid_minor == expected_total and arrived_minor == expected_arrive)
