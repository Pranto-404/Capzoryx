"""Three years of planning sums for the organisation desk. Every input is our assumption; nobody has paid yet.

    python scripts/business_scenarios.py

Change a figure in CASES and run it again. Money is in whole taka.
"""
CASES = {  # shops = average number of paying active shops in the year
    'Conservative': dict(shops=(0, 1_000, 3_000), monthly_fee=60, churn=.40, hosting=(120_000, 180_000, 300_000), ai_per_shop=60, support_hours=.50, new_shop_cost=150),
    'Base': dict(shops=(300, 3_000, 12_000), monthly_fee=60, churn=.30, hosting=(120_000, 300_000, 900_000), ai_per_shop=40, support_hours=.25, new_shop_cost=100),
    'Upside': dict(shops=(800, 10_000, 50_000), monthly_fee=60, churn=.20, hosting=(180_000, 600_000, 2_400_000), ai_per_shop=30, support_hours=.10, new_shop_cost=60),
}
HOUR = 300  # one hour of support


def share(part, whole):
    """A percentage, or None when there is nothing to divide by."""
    return round(100 * part / whole, 1) if whole else None


def year(shops, before, case, hosting):
    revenue = shops * case['monthly_fee'] * 12
    serving = hosting + round(shops * (case['ai_per_shop'] + case['support_hours'] * HOUR))
    joined = max(0, shops - round(before * (1 - case['churn'])))
    winning = joined * case['new_shop_cost']
    a_shop = case['monthly_fee'] * 12 - case['ai_per_shop'] - case['support_hours'] * HOUR
    return dict(shops=shops, revenue=revenue, serving=serving, gross_margin_pct=share(revenue - serving, revenue), new_shops=joined, winning=winning,
                left=revenue - serving - winning, shops_to_cover_hosting=-(-hosting // a_shop) if a_shop > 0 else None,
                months_to_win_back=round(12 * case['new_shop_cost'] / a_shop, 1) if a_shop > 0 else None)


def scenarios(cases=None):
    out = {}
    for name, case in (cases or CASES).items():
        before, rows = 0, []
        for shops, hosting in zip(case['shops'], case['hosting']):
            rows.append(year(shops, before, case, hosting))
            before = shops
        out[name] = rows
    return out


def table():
    show = lambda v, unit='': '—' if v is None else f'{v:,}{unit}'  # noqa: E731
    lines = ['| Case | Year | Paying active shops | Revenue (Tk) | Cost to serve (Tk) | Gross margin | Cost to win new shops (Tk) | Left before salaries (Tk) |', '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
    for name, rows in scenarios().items():
        lines += [f"| {name} | {n} | {show(r['shops'])} | {show(r['revenue'])} | {show(r['serving'])} | {show(r['gross_margin_pct'], '%')} | {show(r['winning'])} | {show(r['left'])} |" for n, r in enumerate(rows, 1)]
    return '\n'.join(lines)


if __name__ == '__main__':
    print(table())
