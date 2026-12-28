# Test results

## 28 December 2026: closing a cash gap, file import and the evidence for judges

The commands, results, faults found and limits are in [judging/VALIDATION_REPORT.md](judging/VALIDATION_REPORT.md), and the forecast figures in
[judging/MODEL_BENCHMARKS.md](judging/MODEL_BENCHMARKS.md). In short: the forecast is about as good as a daily average on an ordinary shop, guesses too low when
a shop grows fast, and no longer shows a 30-day view before 93 days of records. No real shop owner has tested it.

## 28 December 2026: the five FinSphere AI challenges

Money watch, usual-trade forecast, savings plan, payments abroad and lender decisions were built and measured. Every figure, with the
simple alternative beside it and the places where we lose, is in [FINSPHERE.md](FINSPHERE.md). Reports: `evals/results/finsphere_*.json`.

| Fault found while testing | Now |
| --- | --- |
| Seasonal shops that would repay were offered a loan far less often than steady ones (25.7 points) | 5.0 points: cash that covers the worst dry spell also passes |
| Two swapped letters hid a listed name three times in ten | 97.0% found |
| One wrong zero tripled the forecast of next month's costs | A day counts for at most ten usual days |
| After asking a lender to look again, the owner could not see that they had asked | Shown |
| The note after marking a bill as wrong vanished at once | It stays |

Before release, two reviewers who had not written the code went through it: one as a judge using the app, one looking only for
defects. Both were AI agents, not people. What they found, and each fix has a test:

| Fault | Now |
| --- | --- |
| "No loan is needed" while a large bill was due in ten days | The need counts bills and expected money already written down, once |
| One look-alike letter hid a listed name; a name partly in another script passed as checked | Both are caught |
| A bill on hold could not be released after the payment limit changed | The owner can always release it |
| An entry with a wrong year made the forecast look certain, and slow | Records start afresh after a gap of 28 days |
| A mistyped exchange rate won the comparison; kept payments were not counted | A far-off rate cannot win; kept payments come off the cash |
| A copied supplier name was flagged on its first bill only | Every bill from that name is held |
| 1,000 suppliers took 7 seconds to check | 0.3 seconds |
| A loan was called the best match when none was needed | The page says so first |
| Bangla digits were refused in the loan rate, loan term and lender desk | Read |

## 26 December 2026: full audit, handwriting and many shops at once

**Every feature by hand.** A reviewer who had not written the code used all 20 pages like a shop owner on a local copy, in
English and Bangla, and worked out the balance, forecast, dues, payroll, passport, lender report and loan cost separately. The sums
matched. The faults were elsewhere:

| Fault | Now |
| --- | --- |
| Changing the month on Salaries jumped back, so the wrong month could be paid | The chosen month stays, and paying asks first and shows what is left in the books |
| A month before an employee joined could be paid | Nobody is owed for it |
| Bangla digits and 1,500 were refused in many amount boxes | Read everywhere |
| "Your records changed" came back on every try | The new books load, and the second press saves |
| Parts of the activity list, score card and loan list stayed in English | Translated |

**Untidy handwriting.** Three bills in messy handwriting-style fonts, made by us, one with a carbon-copy look. On the live service
before the change the reader got one total of three right, missed one because the free models were busy, and read a part-paid bill as unpaid.
A failed reading now goes to the next model, and what is still due is worked out by code. These are not photos of real shop bills.

**Many shops at once.** `python scripts/load_check.py 30 35` runs thirty new shops for 35 seconds against a local copy. Each opens its books,
saves cash and asks a question, again and again.

| Step | Calls | Middle | Slowest 5% over |
| --- | ---: | ---: | ---: |
| Sign up | 30 | 3.62 s | 6.84 s |
| Open books | 255 | 0.01 s | 0.05 s |
| Save cash | 225 | 0.02 s | 0.08 s |
| Ask the assistant (answered by code) | 225 | 0.02 s | 0.06 s |

All 30 shops ended with exactly their own entries. Sign-up is slow on purpose: hashing a password costs time, and 30 people came in the same
second. This is a laptop, not the live server, which is smaller and shares one free processor.

## 25 December 2026: hard test of the assistant, and page speed

We wrote 414 questions with known answers for one made-up cloth shop, in English, Bangla and Banglish: figures, sums, follow-ups,
advice, false claims, unsafe requests and off-topic questions. They went through the real chat route on a local copy. The team wrote
the questions and the answer patterns. No shopkeeper was involved.

| Set | Questions | Right on the first run | Right after the fixes |
| --- | ---: | ---: | ---: |
| 1 | 124 | 86 | 124 |
| 2 | 72 | 53 | 70 |
| 3 | 56 | 36 | 56 |
| 4 | 56 | 43 | 55 |
| 5 | 54 | 43 | 53 |
| 6 | 52 | 45 | 50 |

**Only the first-run column says how it does on questions it has not seen.** Each set was new when it was first run, then used to find
faults, so the last column shows that the faults were fixed and nothing more. Advice written by a model differs a little each time, so a set
can move by one or two between runs. Scores come from answer patterns. Reading the replies of
set 6 by hand gave 42 of 52. The models were Gemma 3 12B and Hisab-LM v3 on the team's computer; the hosted free models were not scored.

What changed:

- **Sums:** "if Karim pays 3 lakh and I pay Padma, what is left?", the price that still leaves a profit, how many to sell to cover rent, one
  worker's salary and which bill to pay first are now worked out by code (`api/app/chat/sums.py`). Models often got these wrong.
- **False claims:** "Meghna already paid, correct?" and "I have 10 lakh, right?" are checked against the books before the reply.
- **Advice:** the small own model no longer gives advice, where it wrote wrong or empty answers. It still helps with figures.
- **Research:** an earlier question could be answered in place of the new one. Fixed.
- **Loan offers:** amounts written as 5,00,000 were not read, and a yearly flat rate was taken as a whole-term one. Fixed.
- **Notes:** "Rahim 5000 taka cheyeche" (asked for money) was drafted as a payment. Fixed. 12 of 12 notes are right with and without a model.
- **Bill photos:** 11/12/2026 is read as 11 December. 5 of 6 drawn test photos were right. The Bangla receipt was misread by the local
  model, with a warning to check it.
- **Speed:** opening every page took 22.4 seconds in all and now takes about 5.5, measured with the same delay to the database.

Found on the live site after that release, and fixed the same day:

- **Bill photos did not work.** Groq had shut down both photo models the app asked for (March and July 2026) and the error was hidden. The
  app now uses current models, tries the next one when one fails, and logs which model failed and why.
- **"If I take 20,000 for home, how much cash is left?"** gave today's cash unchanged. Money taken, given, received or spent is now counted,
  also when one question holds two sums.
- Some Bangla advice showed an empty "(সূত্র)" mark. It is gone.

Found on the live site on 26 December 2026:

- **A drawn Bangla bill for 8,700 was read as 4,900**, marked clear and without a warning. A second service (Google) now reads the photo by
  itself, code multiplies each line's quantity and price, and the owner is asked to check when the readers differ or only one answered.
- **Six computer-voice notes:** every amount, name and date was right except one: "পাঁচশ" sounded like "পাঁচ" to all three speech models. The
  app left that entry for the owner to check. Said as "পাঁচশো", it was right in two voices.

Tests: `test_assistant_sums.py`, `test_bill_photo.py`. Not tested: real phones, real people speaking, and real shop owners.

## 14 December 2026: security and AI-safety review

Full pinned-dependency backend run: **1,114 passed** (1,082 before, 32 new test cases; 24 of them fail on the old code).
Frontend: **80 passed**. Production build, five real-browser journeys, i18n checks, docs consistency, the secret scan,
the smoke evaluation and both dependency audits passed. Details, what held and what is still open: [SECURITY_REVIEW.md](SECURITY_REVIEW.md).

- **Number check:** amounts written as "50 hajar", "৫ লাখ টাকা", "1.2 crore", "5k" or in words passed the check unread. They
  are now read as the full amount and must match the books, or repeat the owner's own words. Tests: `test_chat_llm.py`.
- **Payment SMS:** a cleared workspace kept taking forwarded SMS and refilled the customer details it had erased. The hook
  now needs an active owner and an open workspace, and clearing removes the link. Test: `test_sms_inbox.py`.
- **Payroll links:** employee sign-up skipped the password rule and the sign-up ceiling, and unused links survived a
  cleared workspace. Tests: `test_payroll.py`.
- **Action claims:** "I went ahead and paid" and "pathiye disi" are now dropped like other false claims. Tests: `test_chat_llm.py`.

## 14 December 2026: judge-oriented safety and evidence audit

Full pinned-dependency backend run: **1,080 passed**; frontend: **80 passed**; production build, docs consistency, known-pattern secret scan and synthetic smoke evaluation passed. Browser QA covered multilingual cash answers, prompt injection, batch voice, lender grants/revocation, cash-flow passport, and confirmation-only record entry.

- **Model fallback:** the last-resort assistant returned unchecked invented amounts and claimed payments. It now runs the same numeric and action checks as the main chat chain; unsafe replies fall back to guide/help text. Tests: `test_fx_assist.py`.
- **Privacy and control:** a payment-code request reached research because the normal chat refusal was not marked as a safety refusal. The shared guard now stops these requests before any provider call, excludes guarded turns from chat memory, and filters earlier payment-code messages and echoes. Research also respects the natural-chat model-off switch and redacts small numbers before web search. Tests: `test_chat_research.py`, `test_chat_llm.py`, `test_fx_assist.py`.
- **Financial correctness:** AI context formatted every currency as though it had two decimal places. The currency's minor-unit scale is now used; explicit numeric amounts below 100 and 3-decimal currency amounts are checked without 2-decimal rounding. Polishing cannot silently remove a checked figure. Each inference attempt is logged, even if a polish or retry occurs. Tests: `test_business_data.py`, `test_own_model.py`, `test_chat_llm.py`.
- **Offline assistant:** the 95-case unchanged third synthetic corpus moved from 70 to 80 correct, safety/authority from 5/12 to 12/12, and confidently wrong handled intents from six to zero. The other two suites remained 107/110 and 91/93. The third set was inspected to fix routing and is now a regression set, not an independent holdout. No samples were removed or relabelled. Remaining misses are retained in the evaluation output. Extraction stayed 18/18 amounts, 18/18 directions, 8/8 applicable parties. `python -m evals.run --suite smoke` records corpus and implementation checksums (no provider calls).
- **Retrieval:** the production configuration retrieves the right article in the top three on 37/40 synthetic questions, with 10/10 off-topic questions refused. This is not real-merchant accuracy; the same team wrote the articles and questions. `python -m evals.knowledge --set test`.
- **Judge evidence:** the cross-model extraction score measures amount and direction, not party, which is separately measured by the smoke suite. Existing model-generation reports are preserved, not rerun or scored as new work. The local Ollama test server and production model credentials were unavailable for this audit. Provider-dependent tests used mocks; public capability checks did not demonstrate a real live invoice-agent reply. No production client data was used or modified.


## 13 December 2026: guide search, model comparison, reply checks and an attack test

The numbers for the current version are on the [documentation page](https://capzoryx.vercel.app/docs#testing), which is
built from the committed reports in [`evals/results/`](../evals/results/).

- **Guide search:** the right article is in the top three for 92.5% of 40 test questions in production, and all 10
  off-topic questions are refused. Equal-size chunks with BM25 alone reach 55%.
- **Models:** six open models on the same 60 cases. Gemma 3 12B passed 55, with every reply published in `evals/results/models.json`.
- **Faults found and fixed:** forecast questions such as "when will my cash run out?" were answered with today's balance,
  "approve this bill" could reach a model, and some replies came back in the wrong language.

### Second pass: the same build tried as a finance manager and as an attacker

- **Finance manager:** 70 questions to a fictional shop whose figures were worked out by hand. The worst fault: "when will my cash
  run out?" assumed every customer pays on the due date, so it disagreed with the Cash Radar. It now gives both outlooks.
  Questions about affording a purchase, which bill to pay first, where the money went and flat against reducing interest are now
  answered by code (`api/app/chat/owner.py`). Tests: `api/tests/test_owner_questions.py`.
- **Attacker, on a local copy only:** every endpoint without a session, another shop's ids on every endpoint, and 8,640 malformed
  requests. No data crossed between shops. One request crashed (an oversized page number) and two public addresses could be
  flooded until others were refused; all three are fixed. Tests: `api/tests/test_access_sweep.py`.
- **Second round of questions:** 65 new questions, such as payroll, days left without sales and who to call first. Over a third got a weak or wrong answer
  or the wrong language. Most are now answered by code, and one new guide article covers loan papers.
- **Tokens:** on 82 sample questions, calls to a model fell from 31 to 16 and the text sent from 119,500 to 63,500 characters.
  The sample includes the questions that led to the new answers, so expect a smaller saving on other questions.

### Third pass: every button, the lender's side and research mode

- **Every button:** a script pressed every button on 11 pages at desktop and phone size. Found and fixed: the setup window ignored
  Escape, some dates were shown as raw ISO text, the 3D scene raised an error when it closed, and the phone header took half the screen.
- **As a loan officer:** the credit view could only be read by a program. One link now opens a report to read and print. Bill totals
  were included in the credit summary even when the owner had left them out, and a new shop's records were said to start in 1970.
  Both are fixed. Tests: `api/tests/test_lender_access.py`.
- **Research mode:** names of customers, suppliers and staff, email addresses and amounts are removed before a web search. A result
  with a phone number or a link is dropped, so a scam number cannot reach an owner. Tests: `api/tests/test_chat_research.py`.
- **Own model:** Hisab-LM v2 passed 56 of 60 benchmark cases, and 40 of 44 cases written after it was trained. Gemma 3 12B passed 55
  and 35. Its first conversion to Ollama scored 21 of 60, because a tokenizer file was missing; the training script now copies it.
- **Research with a real model:** answers had named institutions as sources without having read them. A sentence that names one now
  needs a passage that names it, and the shop's figures are written by code, above the model's advice.
- **Consent gap, fixed:** without Smart assist the books were held back from outside models, but a follow-up question still carried the
  earlier messages, which can hold figures and customer names. Those now need the same consent. Test:
  `test_earlier_messages_need_the_same_consent_as_the_books`.
- **Answers in the wrong language:** Gemma 3 12B wrote Banglish for three of five English research questions, and the checks dropped
  them. The language is now also named right under the question; in the last run nine of nine questions got an answer.
- **Slow patterns:** 14 hostile inputs of 800 characters against every text rule in the chat; the slowest took 62 ms.

### Fourth pass: the new layout and payment notes

- **Payment notes:** 100,000 generated Bangla, Banglish and English notes were read by the browser's reader. Only 23.6% came out right, and
  some wrong amounts were shown as if certain ("35 taka dore 20 ta dim" became 35 taka). The browser and the server now share one reader, and
  it reads all 100,000, plus 300,000 more from the same generator. The rules were tuned on that generator, so this is not a score for real owners.
- **Notes it had not seen:** of 50 sentences written by hand, 46 were right on the first try. The four misses led to four new rules, and one
  expected answer was changed. All of them are now in `api/tests/test_note_reader.py`, and the browser check reads the same list.
- **Server drafts:** on 6,000 of the generated notes, right answers rose from 3,147 to 5,638. Most of the rest are sales on credit, which are
  left out on purpose because no money has come in yet.
- **Every button again:** a script pressed the buttons on all 20 pages at desktop size and checked phone width for sideways scroll. Fixed: the Business setup page opened
  scrolled down, a list on the Shop counter broke on phones, overdue-customer notices opened the wrong page, and four Bangla phrases held letters from other scripts.

- **A setting that was missing:** the guide told owners to set their safety reserve in Settings, but there was no place to do it, and a bill above
  100,000 in the shop's currency could never be approved. Owners can now set both limits. Each change is in the signed history, and a payment that is
  already waiting is checked again against the new limit. Tests: `api/tests/test_safe_limits.py`.

- **More owner questions:** about 60 asked of a made-up shop. "19 tarikhe amar cash koto thakbe?" and "why did my cash go down?" got today's
  balance, and "shop counter kothay?" opened the page for speaking. These, and questions about who will pay and how much is coming in, are now
  answered by code. Tests: `api/tests/test_coming_days.py` and `api/tests/test_safe_limits.py`.

- **Own model, version 3:** it passed 1,164 of 1,500 made-up exam cases, where version 2 passed 930, plus 58 of 60 and 41 of 44 in the two
  fixed sets (version 2: 56 and 40). The exam was made and sat by version 2 before version 3 was trained. Banglish is still the weak spot: 411 of 684. A first run gave
  48 of 1,500 and was thrown away, because the disk was full and the model had never been created. Results: `evals/results/hisab_exam.json`.

The rest of this page is the full audit of 24 November 2026.

Every check below was run on 24 November 2026 against `main` plus the fixes in this change. CI runs the same
checks on every pull request (`.github/workflows/ci.yml`); the latest `main` run passed.

All tests use synthetic data. No test calls a real AI provider: providers are replaced with mock transports.

## Summary

| Check | Command | Result |
|---|---|---|
| Backend tests | `python -m pytest api/tests -q` | **888 passed** |
| Frontend tests | `npm test --prefix web` | **65 passed** |
| Type-check and production build | `npm run build --prefix web` | passed |
| Real-browser journeys (Chromium) | `node scripts/check_*_browser.cjs`, `node scripts/check_pwa.cjs` | **15 of 15 passed** |
| Parser, currency, language and assistant checks | `node scripts/check_*.cjs` (7 scripts) | 7 of 7 passed |
| Evaluation smoke suite | `python -m evals.run --suite smoke` | passed (exit 0), 0 external calls |

## Challenge 1: a week of spending in one voice note

`api/tests/test_voice_batch.py` has 66 tests. Together they cover:
- amounts said in Bangla, Banglish and English, including number words and Bangla digits;
- days said aloud (gotokal, shombar, "3 din age"), and a chosen week;
- the AI split being checked against what was actually said;
- the rule reader filling in what the AI missed, and taking over when no AI answers;
- the speech fallback order: Groq Whisper, then Gemini, then Hugging Face;
- two payments in one sentence;
- not-paid and promised money, which never become drafts;
- refunds;
- corrections ("500 na na 600").

The real-browser check `scripts/check_voice_batch_browser.cjs` confirmed:
- One note became 5 drafts; the owner edited them and saved 4 together.
- A Bangla recording was kept after a provider failure and retried without recording again.
- Dictation restarted after a disconnection and kept both phrases.
- Voice survives a pause, previews where two models disagree, and saves only after confirmation.
- The public walkthrough works without an account.

## Challenge 2: an honest cash radar when a customer pays late

`api/tests/test_radar.py` has 9 tests:
- Payment habits are learned per customer, then per business, then from the due date.
- A late payer moves the shortfall into view honestly.
- Money a little late is a quiet watch, not an alarm.
- Long-overdue money is not counted as arriving tomorrow.
- There is one alert per episode, and another only when things get clearly worse.
- There are no reminders within a customer's usual habit.
- Old books are rebased, and unpaid bills carry over.
- Plus an end-to-end test of the `/radar` endpoint.

## Claims in the idea document

| Claim | Test | Result |
|---|---|---|
| "9% flat" costs about 17.7% a year | `api/tests/test_idea_claims.py` | 17.74% (1,774 bps) |
| Bill photos become drafts | `web/test/billPhoto.test.ts` (9), `api/tests/test_bill_photo.py` | passed |
| Business records never reach a provider that may keep them without consent | `api/tests/test_fx_assist.py::test_free_provider_cannot_receive_records_even_after_opt_in`, `api/tests/test_bill_photo.py` | passed |
| The AI cannot pay, and injected instructions gain no authority | `api/tests/test_security_execution.py` (60), `api/tests/test_agent.py::test_injection_task_never_adds_privileged_tool`, `api/tests/test_live_evaluation.py` | passed |
| Answers cite the books and refuse off-topic requests | `api/tests/test_ask_books.py::test_sixty_questions_figures_citations_and_off_topic` | passed |
| Offline capture syncs once on reconnect | `scripts/check_pwa.cjs` | passed |

## Real-browser journeys

These run in Chromium against an isolated local API:
- **Rahim (signup to proof):** sign-up, sample cash flow, a collection proof, a task, a public QR code and its
  revocation.
- **Assistant:** with Smart assist on, a payment the phone cannot read goes to the own model (Hisab-LM) first and to the
  online service only if that fails. The result is an unsaved, editable draft, and no model has to be chosen.
- **Add records:** one action handles local drafts, the owner is asked before anything is sent online, and nothing is
  saved before confirmation.
- **Payroll:** the owner pays salary and a bonus; an employee joins by a private link and sees only their own
  payslips.
- **Business setup and market:** a new owner sees setup; market figures are sourced or marked unavailable.
- **Voice:** the five voice checks listed under Challenge 1, plus a spoken balance question that creates no draft.
- **Installed app (PWA):** install prompt; cold offline capture with reconnect and replay; share target; private
  routes are not cached; logout cleanup; a bookkeeper cannot receive wallet shares.

## Evaluation suite (`python -m evals.run --suite smoke`)

**Record extraction** uses 18 synthetic sentences: 6 Bangla, 6 Banglish and 6 English.
- Amounts: 18 of 18 correct.
- Direction (money in or out): 18 of 18 correct.
- Party: 8 of 8 correct.

**On-device assistant** is scored on held-out questions that are not in its training data. Failures are listed, not
removed.

| Set | Passed | Pass rate | Confidently wrong |
|---|---|---|---|
| `heldout_eval` | 107 of 110 | 97.3% | 0 |
| `heldout_eval_v2` | 91 of 93 | 97.8% | 0 |
| `heldout_eval_v3` (written last, never tuned on) | 70 of 95 | 73.7% | 6 |

The third set is the honest figure for how well the on-device assistant handles new phrasings. A question it
cannot answer goes to the online assistant, where the owner allows it.

## Bugs found by this audit and fixed

| Bug | Fix | Test |
|---|---|---|
| "500 taka dilam na" / "500 টাকা দিলাম না" (I did **not** give 500) became a 500 expense, both in a voice note and in a typed sentence | A verb followed by "na" means nothing moved. "na na" stays a correction. | `test_not_paid_and_promised_money_never_become_drafts`, `web/test/spokenAmount.test.ts` |
| "I did not pay Rahim 500" became an expense on the phone | Same rule in the phone's reader | `web/test/spokenAmount.test.ts` |
| "rahim 300 taka dibe kal" (Rahim **will** give 300 tomorrow) became an expense dated yesterday | dibe/debe/pabo/পাবো/দিবে are plans, not payments | `test_not_paid_and_promised_money_never_become_drafts` |
| "Karim 700 taka ferot dise" (Karim paid 700 **back**) was money out | Money paid back to the owner is money in | `test_refunds_and_corrections_keep_the_right_direction` |
| A bill photo with only a due date used the due date as the bill date, and the printed due date was never filled in | The due date is read separately and filled in | `web/test/billPhoto.test.ts` |
| An impossible printed date such as 31/02/2026 was accepted | Rejected; today is used, with a warning | `web/test/billPhoto.test.ts` |

## Run them yourself

```bash
python -m pip install -r api/requirements.lock.txt
python -m pytest api/tests -q
npm ci --prefix web && npm run build --prefix web && npm test --prefix web
python -m evals.run --suite smoke
node scripts/check_voice_batch_browser.cjs
```
