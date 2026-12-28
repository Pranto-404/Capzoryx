# Challenge 2.4, SME Capital Engine: what is asked and where it is

Start here. A shop can be in profit and still have no cash on the day a bill is due. Capzoryx shows that day early, says how much is
missing, tries every way that needs no loan, and only then sizes a loan. The owner decides each step.

Each row has a record in [EVIDENCE_MANIFEST.json](EVIDENCE_MANIFEST.json) with the command, the commit and the limits. The ids and the
statuses are ours, not the organiser's. We give ourselves no score.

| What is asked | What the app does | Status | Record |
| --- | --- | --- | --- |
| Working capital stability | Says how much is short, the first day and the worst day, in four views: everyone pays on time, customers pay as they really do, only the sure payers, and trade as usual | Tested | `LOCAL-2.4-NEED` |
| Forecasting | Looks 7 and 30 days ahead from the shop's own past, next to two simple methods, with its own past misses shown to the owner | Tested | `LOCAL-2.4-FORECAST` |
| Thin records | No 7-day view before 35 days of records and no 30-day view before 93. Until then it shows only what is written down | Tested | `LOCAL-2.4-READINESS` |
| Financing intelligence | Collect early, pay a bill later, wait with a purchase or split it, then the smallest loan that still helps, at its true yearly cost | Tested | `LOCAL-2.4-OPTIONS`, `LOCAL-2.4-LOAN-COST` |
| Action | The chosen steps become a follow-up list. Nothing is sent, paid or borrowed | Tested | `LOCAL-2.4-FOLLOW-UP` |
| Accounting integration | Bank statement and CSV journal import, with totals and a balance check, saved all or nothing | Tested | `LOCAL-2.4-IMPORT` |
| Direct link to accounting software | | Planned | `LOCAL-2.4-VENDORS` |
| Responsible lending | Loan last. A lender sees totals only after the owner agrees and until a date the owner picks | Tested | `LOCAL-2.4-CONSENT` |
| Screening | Five plain checks and a band, as an aid for a person | Tested on made-up shops | `LOCAL-2.4-SCREENING` |
| Real repayment | | Not enough evidence | `LOCAL-BIZ-REPAYMENT` |
| Adoption | | Pilot planned, not started | `LOCAL-BIZ-PILOT` |

## The other four challenges

They use the same books and support the main one. [FINSPHERE.md](../FINSPHERE.md) covers each in full.

| Challenge | How it helps a shop's cash |
| --- | --- |
| 2.1 CreditForAll | The same books, with the owner's consent, let a lender see what a shop can carry |
| 2.2 FraudShield | A bill entered twice or a copied supplier name takes cash out |
| 2.3 WealthPilot | A saving goal comes after the cash cushion |
| 2.5 Borderless Money | A payment abroad is checked against the reserve first |

## Read next

| Page | What it answers |
| --- | --- |
| [FDE_DOMAIN.md](FDE_DOMAIN.md) | Do we understand the problem, and are the sums right? |
| [FDE_AI.md](FDE_AI.md) | Where is AI used, and where is it kept out? |
| [FDE_GOVERNANCE.md](FDE_GOVERNANCE.md) | Is it safe, and can it be run and recovered? |
| [MODEL_BENCHMARKS.md](MODEL_BENCHMARKS.md) | How good are the models and the forecast? |
| [VALIDATION_REPORT.md](VALIDATION_REPORT.md) | What was tested, and what was not? |
| [COMMERCIAL_READINESS.md](COMMERCIAL_READINESS.md) | Who pays, and what must a pilot show? |
| [RELEASE_CHECKLIST.md](RELEASE_CHECKLIST.md) | How does a release go out and come back? |
| [DEMO_TIMESTAMPS.md](DEMO_TIMESTAMPS.md) | What does the three-minute demo show, second by second? |
