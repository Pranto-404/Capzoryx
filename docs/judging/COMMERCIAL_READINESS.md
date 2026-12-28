# Commercial readiness

**Nobody pays yet and nobody has signed.** This page keeps what we assume apart from what we know. The full reasoning is in
[BUSINESS_MODEL.md](../BUSINESS_MODEL.md).

## Who pays

The organisation pays: a bank, a finance company, a microfinance institution or an SME foundation. The shop owner uses the app free. Shop data, a place
in a list and a credit decision are never for sale.

## Three cases for three years

These are sums on our own assumptions, not a forecast of sales. They are worked out by `python scripts/business_scenarios.py`, where every input can be changed.

| Assumption | Conservative | Base | Upside |
| --- | ---: | ---: | ---: |
| Price for an active shop a month | Tk 60 | Tk 60 | Tk 60 |
| Shops that stop in a year | 40% | 30% | 20% |
| AI cost for a shop a year | Tk 60 | Tk 40 | Tk 30 |
| Support for a shop a year, at Tk 300 an hour | 30 min | 15 min | 6 min |
| Cost to win a new shop | Tk 150 | Tk 100 | Tk 60 |

| Case | Year | Paying active shops | Revenue (Tk) | Cost to serve (Tk) | Gross margin | Cost to win new shops (Tk) | Left before salaries (Tk) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Conservative | 1 | 0 | 0 | 120,000 | — | 0 | -120,000 |
| Conservative | 2 | 1,000 | 720,000 | 390,000 | 45.8% | 150,000 | 180,000 |
| Conservative | 3 | 3,000 | 2,160,000 | 930,000 | 56.9% | 360,000 | 870,000 |
| Base | 1 | 300 | 216,000 | 154,500 | 28.5% | 30,000 | 31,500 |
| Base | 2 | 3,000 | 2,160,000 | 645,000 | 70.1% | 279,000 | 1,236,000 |
| Base | 3 | 12,000 | 8,640,000 | 2,280,000 | 73.6% | 990,000 | 5,370,000 |
| Upside | 1 | 800 | 576,000 | 228,000 | 60.4% | 48,000 | 300,000 |
| Upside | 2 | 10,000 | 7,200,000 | 1,200,000 | 83.3% | 561,600 | 5,438,400 |
| Upside | 3 | 50,000 | 36,000,000 | 5,400,000 | 85.0% | 2,520,000 | 28,080,000 |

A dash means there is nothing to divide by. Salaries, legal work, tax and a larger security review are left out, so "left before salaries" is not profit. Even the
upside year would pay for only a small team. **Support time decides the result.** One hour a year for each shop would take Tk 300 of the Tk 720 that the shop brings in.

## USD 100 million a year

At Tk 60 a month and Tk 120 to the dollar, one shop brings USD 6 a year. USD 100 million would need 100,000,000 ÷ 6 = **16,666,667 paying shops**. Bangladesh has
11.72 million economic units of every kind, so this price cannot reach it here. It would take a second product, other countries, or both. Neither exists.

## Pilot protocol (proposed, not started)

| Step | Plan |
| --- | --- |
| Who | 10 to 15 shops that agree in writing, and one organisation with a named reviewer |
| How long | Two weeks of the shop's usual way as a baseline, then ten weeks with the app |
| What we collect | Only the figures below. Names stay in the shop. A shop can leave on any day and have its data erased |
| Before publishing anything | The shop's written yes, the number of shops, the dates and the limits beside every figure |

| We measure | How | We change course if |
| --- | --- | --- |
| Time to enter a day's records | Stopwatch, before and after | It is not faster than the paper book |
| Drafts accepted without a change | App log | Fewer than 7 in 10 |
| Shops still recording after ten weeks | App log | Fewer than half |
| Forecast miss at 7 and 30 days, against a daily average | The same code as `evals/forecast.py` | It is worse than the average |
| Days of warning before a real shortfall, and false alarms | Owner confirms each one | Most warnings are false |
| What the owner did about a gap | Follow-up list and a short call | They ignore it |
| Support time for each shop | Call log | Over one hour a year |
| Will the organisation pay? | Written yes to a price | No |

For lending, an independent reviewer has to check the bands against real repayments that a lender is allowed to share. Until then they are a screening aid.

## What only people can do

Find the shops and the partner, sign the consent forms, get legal advice on credit information, and name an outside reviewer. No code can stand in for these.
