"""A savings plan worked out as sums: how much, how long, and what could go wrong.

It teaches and calculates; it never names a product or tells anyone to buy. The owner types the yearly rates, or
looks at what six real years would have done to the same plan. Integers only, rounded half up once a year.
"""
from typing import Annotated, Literal

from pydantic import Field

from api.app.contracts import Contract, Minor, PositiveMinor

MIXES = ((0, 'deposit'), (30, 'some'), (60, 'more'))   # share of the plan that can fall in value
# Bangladesh, calendar years, in basis points. Inflation and deposit rate: World Bank (FP.CPI.TOTL.ZG, FR.INR.DPST,
# updated 16 Dec 2026). Shares: change of the DSEX index between year ends (BRAC EPL yearly reviews 2021, 2023, 2024;
# Dhaka Stock Exchange "at a glance" for 2025). Dividends, tax and fees are not in the index.
HISTORY = ((2020, 569, 607, 2130), (2021, 555, 504, 2510), (2022, 770, 556, -810),
           (2023, 988, 652, 60), (2024, 1047, 852, -1650), (2025, 877, 935, -670))
HISTORY_SOURCE = ('World Bank: inflation and deposit interest rate, Bangladesh. DSEX index at each year end: BRAC EPL '
                  'Research and Dhaka Stock Exchange. Dividends, tax and fees are left out.')
Rate = Annotated[int, Field(strict=True, ge=-9000, le=10000)]


class PlanRequest(Contract):
    goal_minor: PositiveMinor
    start_minor: Minor = 0
    monthly_minor: Minor
    months: Annotated[int, Field(strict=True, ge=1, le=240)]
    cushion_months: Annotated[int, Field(strict=True, ge=0, le=12)] = 3
    needed_soon: bool = Field(default=False, strict=True)
    if_it_fell: Literal['stop', 'wait', 'more'] = 'stop'
    loan_rate_bps: Annotated[int, Field(strict=True, ge=0, le=20000)] = 0
    deposit_bps: Rate
    risky_low_bps: Rate
    risky_mid_bps: Rate
    risky_high_bps: Rate
    inflation_bps: Rate = 0


def half_up(top, bottom):
    return (2 * top + bottom) // (2 * bottom)


def mixed(share, safe_bps, risky_bps):
    return half_up((100 - share) * safe_bps + share * risky_bps, 100)


def grow(start, monthly, months, rates):
    """Money after `months`. Each month's saving earns for the part of the year it was there; the plan is evened out yearly."""
    money, year = start, 0
    while months > 0:
        part, rate = min(12, months), rates[min(year, len(rates) - 1)]
        money = half_up(money * (240000 + 2 * part * rate), 240000) + half_up(monthly * part * (240000 + part * rate), 240000)
        months, year = months - part, year + 1
    return money


def monthly_needed(goal, start, months, rates):
    """The smallest monthly saving that reaches the goal."""
    low, high = 0, goal
    if grow(start, 0, months, rates) >= goal:
        return 0
    while low < high:
        middle = (low + high) // 2
        if grow(start, middle, months, rates) >= goal:
            high = middle
        else:
            low = middle + 1
    return low


def real(money, months, inflation_bps):
    """The same money in today's prices."""
    top, bottom, left = money, 1, months
    while left > 0:
        part = min(12, left)
        top, bottom, left = top * 120000, bottom * (120000 + part * inflation_bps), left - part
    return half_up(top, bottom)


def fit(req, share):
    """Why a mix does not suit these answers. Empty means no reason was found, which is not a recommendation."""
    if share == 0:
        return []
    why = []
    if req.needed_soon:
        why.append('needed_soon')
    if req.months < 36:
        why.append('too_short')
    if req.if_it_fell == 'stop':
        why.append('would_stop')
    if share > 30 and req.months < 60:
        why.append('too_short_for_more')
    return why


def replay(req, share):
    """The same plan started in each real year that leaves enough years to finish it."""
    if req.months > 12 * len(HISTORY):
        return []
    years = -(-req.months // 12)
    out = []
    for first in range(len(HISTORY) - years + 1):
        span = HISTORY[first:first + years]
        end = grow(req.start_minor, req.monthly_minor, req.months, [mixed(share, d, s) for _, _, d, s in span])
        out.append(dict(first=span[0][0], last=span[-1][0], end_minor=end, reached=end >= req.goal_minor))
    return out


def build(req, *, expenses_minor, surplus_minor, spare_minor, history=True):
    paid_in = req.start_minor + req.monthly_minor * req.months
    cushion = expenses_minor * req.cushion_months
    steps = []
    if cushion > max(0, spare_minor):
        steps.append(dict(step='cushion', missing_minor=cushion - max(0, spare_minor), target_minor=cushion))
    if req.loan_rate_bps > max(req.deposit_bps, 0):
        steps.append(dict(step='loan', loan_bps=req.loan_rate_bps, deposit_bps=req.deposit_bps))
    if surplus_minor is not None and req.monthly_minor > max(0, surplus_minor):  # None: no full month to judge by yet
        steps.append(dict(step='too_much', surplus_minor=surplus_minor, monthly_minor=req.monthly_minor))
    mixes = []
    for share, name in MIXES:
        ends = {}
        for case, risky in (('low', req.risky_low_bps), ('mid', req.risky_mid_bps), ('high', req.risky_high_bps)):
            end = grow(req.start_minor, req.monthly_minor, req.months, [mixed(share, req.deposit_bps, risky)])
            ends[case] = dict(end_minor=end, real_minor=real(end, req.months, req.inflation_bps), reached=end >= req.goal_minor)
        # One bad year at the end, when the most money is in: the number that decides whether someone can sleep.
        worst = mixed(share, 0, min(0, min(s for _, _, _, s in HISTORY)))
        mixes.append(dict(name=name, risky_share_pct=share, scenarios=ends, not_for_you=fit(req, share),
                          monthly_needed_minor=monthly_needed(req.goal_minor, req.start_minor, req.months, [mixed(share, req.deposit_bps, req.risky_mid_bps)]),
                          bad_year_minor=half_up(ends['mid']['end_minor'] * worst, 10000),
                          past=replay(req, share) if history else []))
    return dict(paid_in_minor=paid_in, goal_minor=req.goal_minor, first=steps, mixes=mixes,
                history=dict(source=HISTORY_SOURCE, years=[dict(year=y, inflation_bps=i, deposit_bps=d, shares_bps=s) for y, i, d, s in HISTORY]) if history else None)
