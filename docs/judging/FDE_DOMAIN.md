# Domain: the problem, the workflow and the sums

A checklist against the framework's domain questions. It is not a score.

## The problem, broken down (D1, D2)

Rahim's shop sells on credit. He has Tk 1,50,000 in hand. A material bill is due in six days, and his customer pays in twenty-five. The month ends
in profit and he still cannot pay on day six. Rahim is a made-up shop owner; the pattern is what the app is built for.

| Cause | What the app does with it |
| --- | --- |
| Profit is not cash | Counts cash by day, not by month |
| Customers pay late | Learns how late each customer usually pays and shows that view beside the promised dates |
| Bills arrive in a lump | Puts every bill on its day and finds the worst one |
| No cushion | The owner sets a reserve, and a gap is measured against it |
| Loans are taken late and dear | Tries the ways that need no loan first, then shows the yearly cost |

## The workflow (D3, D4)

Entry → checked books → gap → plan → follow-up → summary shared with a lender, if the owner wants.

| Role | Can | Cannot |
| --- | --- | --- |
| Owner | Do everything in their own shop and share a summary | See another shop |
| Bookkeeper | Add cash records and supplier bills | Approve a payment |
| Viewer | Look | Change anything |
| Approver | Approve or refuse a payment record prepared by the owner | Pay anyone; the app has no access to money |
| Lender | See totals of shops that agreed, until the date the owner picked | See names, single entries or other shops |

## Are the sums right? (D5)

| Rule | Test |
| --- | --- |
| Money is a whole number of paisa. No rounding on the way | `test_finance.py` |
| Hand-worked cases for cash, payments and corrections | `test_golden_cashflow.py` |
| A late customer moves a gap by the right days | `test_radar.py` |
| Loan cost, checked against cases worked by hand and random ones | `test_financing.py`, `test_financing_fuzz.py` |
| A gap closed by collecting early is not sent to a lender | `test_capital.py` |
| A loan that cannot be paid back from expected cash is marked as no help | `test_capital.py` |
| Statement rows add up to the closing balance, or the page says by how much they do not | `test_data_quality.py` |

## Is it worth the money? (D6)

One assessment uses no AI call. The credit view takes 3.7 ms in the middle and 4.8 ms at most on a laptop. What support, sales and real use cost is
not known yet. [COMMERCIAL_READINESS.md](COMMERCIAL_READINESS.md) has the assumptions.
