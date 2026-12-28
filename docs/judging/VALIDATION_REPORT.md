# Validation report, 28 December 2026

What was run for the cash gap release, on the team's Windows computer, and what the results do not show. The commit and the time of each run are in
[EVIDENCE_MANIFEST.json](EVIDENCE_MANIFEST.json). CI repeats the tests, the browser checks marked "CI" and the scans on Linux for every pull request.

## Results

| Check | Command | Result |
| --- | --- | --- |
| Backend tests | `python -m pytest api/tests -q` | 1,367 passed, 2 failed, 1 skipped on Windows. See the note below |
| Web tests, type check and build | `npm test --prefix web`, `npm run build --prefix web` | 94 passed; build passed |
| Forecast, credit, money watch and name reports | `python -m evals.forecast` and the others | Passed; figures in [MODEL_BENCHMARKS.md](MODEL_BENCHMARKS.md) |
| Reading notes, on-device assistant | `python -m evals.run --suite smoke` | Notes: 18 of 18 amounts, 18 of 18 directions, 8 of 8 names. Assistant: 107 of 110, 91 of 93 and 80 of 95 questions |
| Secret scan of files and history | `python scripts/security_scan.py` | Passed. 432 commits. It looks for known key patterns only |
| Cash gap and file import in a browser (CI) | `node scripts/check_capital_browser.cjs` | Passed at 1280 and 360 wide, English and Bangla |
| Other browser journeys (CI) | sample shop, voice notes, lender, organisation, payroll, business, FinSphere pages | All passed: 8 scripts, the installed app and offline use among them |
| Thirty shops at once, on a local copy | `python scripts/load_check.py 30 35` | 30 of 30 finished, about 18 calls a second, no wrong figure in any shop. Opening the books: 0.02 s in the middle, 0.16 s for the slowest 5% |
| Lost database, put back from a copy | `test_restore_drill.py` | Same balance, same verified history |

**The two failures and the skip.** `test_lm_dataset` (a training file must be rebuilt byte for byte) and `test_deployment_review` (file permissions) expect Linux. They failed on this
computer before this work too. The skipped test stops leftover processes in a way only Linux has. A skip is not a pass, so CI has to run all three on Linux before a merge.

## Before and after this release

| | Before | Now |
| --- | --- | --- |
| Records needed for a 7-day view | 35 days | 35 days |
| Records needed for a 30-day view | 35 days | 93 days |
| Size of the gap | One view | Four views, with the first and the worst day |
| Ways to cover it | Early collection, and loans on another page | Collect early, pay later, wait or split a purchase, then the smallest loan that helps, side by side |
| File import | Row by row | All or nothing, with totals and a balance check |
| Follow-ups | Collections only | Every kind of step, with the name of the customer or the supplier |

## Faults found on the way, and fixed

| Fault | Now |
| --- | --- |
| A follow-up showed "No name" instead of the customer | The name is read from the books each time |
| A loan that was not needed was shown as "Covers BDT 0.00" | "Not needed" |
| New texts took the interface past 3,000 phrases, so a new language could no longer be finished in one day's allowance | The allowance fits again. A test caught it |
| Statement tests could not run on Windows | They run |
| The balance was cut off in the daily table on a small phone | It fits |

## What this does not show

- **No real shop owner tested it.** Shops, people and files in the tests are made up. The one real set of sales is from a British online shop.
- **No real repayment records.** The credit bands are a screening aid.
- **No real bank file.** Statement import was tested with files we made.
- **No outside review.** Every record in the evidence list says "review pending". It changes only when a named person outside the team has checked it.
- **No load test on the live site**, and no promise on how many shops it can carry.
- Voice was tested with computer voices, not in a noisy shop.
