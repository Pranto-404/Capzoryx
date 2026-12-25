# Security reviews

## 26 December 2026: second review, before the finals

A reviewer who had not written the code tried to break sign-in, sessions, roles, sharing, payroll, uploads and the new
organisation desk on a local copy. The live service got a few ordinary requests and nothing else.

| Found | Fixed | Where |
| --- | --- | --- |
| Someone at an unlocked computer could change the email that resets the password | The change needs the password, and the second step when it is on. The old address gets a message | `api/app/profile.py` |
| Bookkeepers and approvers could read who is paid what in cash notes, the activity list and the backup | Pay details are hidden from everyone but the owner | `api/app/services/record_notes.py` |
| A repeated bonus request paid twice | Each request has an id and pays once | `api/app/payroll.py` |
| After switching workspace, the previous cookie stayed valid until it expired | It ends after 60 seconds | `api/app/app_sessions.py` |
| The time a password reset took hinted at whether an email exists | The mail goes out after the answer | `api/app/profile.py` |

The tests for these are in `test_account_security_regressions.py`, `test_payroll.py` and `test_finals_regressions.py`.

**Can someone put our address behind their own app?** Not in a visitor's browser. The API sends no permission for other sites,
the pages refuse to load inside a frame, and a sign-in or a change from another site is refused. Checked on the live service:
a sign-in with a foreign origin gets 403, a chat request without a session gets 401. A program can still call any public website,
so every useful route also needs a signed-in account and has a limit per person, and AI use has a daily budget.

**What an organisation can see.** Only shops whose owner agreed, only the views chosen, only until the end date. Names of
customers and suppliers and single entries never leave the shop. Permission is checked again on each read. A shop that did
not agree and a shop that does not exist give the same answer.

# First review, 14 December 2026

A full review of the backend, the web client and the AI reply checks, done as an outside reviewer would: read the code,
map every way in, try to break each one, then fix what broke. This page lists what was tested, what was found, what was
changed and what is still open. Nothing here was measured on real shops or the live service; every test uses synthetic
data and mock providers, as the rest of the suite does.

## Result

| Check | Before the fixes | After the fixes |
| --- | --- | --- |
| Backend tests, `python -m pytest api/tests -q` | 1,082 passed | 1,114 passed (32 new test cases) |
| New test cases run against the old code | — | 24 fail on the old code, all pass after |
| Real-browser journeys (Chromium): records, voice batch, lender desk, business, payroll | not run | 5 of 5 passed |
| i18n checks, `node scripts/check_i18n.cjs`, `node scripts/extract_ui_strings.cjs --check` | passed | passed |
| Frontend tests, `npm test --prefix web` | 80 passed | 80 passed (no frontend change) |
| Production build, `npm run build --prefix web` | passed | passed |
| Smoke evaluation, `python -m evals.run --suite smoke` | passed | passed (107, 91 and 80 cases) |
| Docs consistency, `python scripts/build_docs.py --check` | passed | passed |
| Secret scan, `python scripts/security_scan.py` | passed | passed (105 commits, 1,317 blobs) |
| Python advisories, `pip-audit` on the lock file | 0 known | 0 known |
| npm advisories, `npm audit --prefix web` | 0 found | 0 found |

## Findings

Five problems were found and fixed. None needed a change to how the app looks or to the API's shape.

| # | Severity | Area | Problem | Fixed in |
| --- | --- | --- | --- | --- |
| 1 | High | AI reply checks | The number check missed amounts written the way Bangladeshi owners write them | `api/app/chat/llm.py` |
| 2 | Medium | Privacy | A cleared workspace kept taking forwarded payment SMS | `api/app/notifications/sms_inbox.py`, `api/app/workspaces.py` |
| 3 | Low | Accounts | Employee accounts made from a payroll link skipped the password rule and the sign-up ceiling | `api/app/payroll.py` |
| 4 | Low | AI reply checks | Some first-person claims to have paid or approved were not dropped | `api/app/chat/llm.py` |
| 5 | Low | Privacy | Unused payroll invite links kept working after the employer cleared the workspace | `api/app/workspaces.py` |

### 1. The number check missed "50 hajar", "৫ লাখ টাকা", "1.2 crore" and "5k"

**Rule broken:** AGENTS.md rule 5, "every amount in a model reply is checked by `grounded()`".

`grounded()` compared the digits in a reply with the digits in the books. A model that wrote "You have 5 lakh taka" was
read as the number 5, which is below the check's floor of 100, so the reply passed. The same was true for "50 hajar
taka", "আপনার হাতে ৫ লাখ টাকা আছে", "1.2 crore", "5k taka", "50 thousand taka" and amounts in words such as "fifty
thousand taka" or "পাঁচশো টাকা". These are the most common ways owners in Bangladesh write money, so a small model is
likely to use them too. Every model reply in chat, the polish step and the last-resort assistant went through this check.

Measured before the fix, with books that hold Tk 12,000:

```
grounded('You have 5 lakh taka.')             -> True   (invented amount shown)
grounded('আপনার হাতে ৫ লাখ টাকা আছে।')        -> True
grounded('You have 1.2 crore taka.')          -> True
grounded('You have fifty thousand taka')      -> True
grounded('You have Tk 50,000.')               -> False  (the only form that was caught)
```

**Fix.** Before the check, "50 hajar", "৫০ হাজার", "2.5 lakh", "1.2 crore", "5k", "7 hundred", "2 million" and the like
are written out as the full number, so "50 hajar taka" must match Tk 50,000 in the books. An amount in words with a
currency ("fifty thousand taka", "pach sho taka", "পাঁচ হাজার টাকা") cannot be compared with figures, so it may appear
only when the books, the guide or the owner's own message use the same words. "Thousands of shops" with no currency is
not an amount and still passes. The same change covers `grounded_lines()` for long answers and the polish step.

**Tests:** `test_amounts_written_with_hajar_lakh_crore_or_in_words_are_checked`,
`test_the_same_amount_in_hajar_or_k_still_matches_the_books`, `test_an_amount_in_words_may_repeat_the_owners_own_words`
in `api/tests/test_chat_llm.py`.

### 2. A cleared workspace kept taking forwarded payment SMS

When an owner clears a workspace with "erase customer details", the customer key is destroyed, and the Telegram link,
lender grants, MCP tokens, passports and push subscriptions are all switched off. The payment-SMS forwarder link was
not. The phone kept forwarding, the hook accepted each message, made a new customer key for the cleared workspace and
stored new sealed drafts with counterparty phone numbers, the very details the owner had asked to erase.

The hook also did not check that the person who made the link was still an active owner of an open workspace. The
Telegram webhook, the MCP endpoint and lender tokens already did.

**Fix.** The hook accepts a message only when the link's owner is active, still the owner, and the workspace is open
(the same rule as the other outside channels). Clearing a workspace deletes its SMS links and marks its waiting drafts
as skipped. A restored workspace needs a new link, just as it needs Telegram to be connected again.

**Test:** `test_a_cleared_workspace_takes_no_more_forwarded_sms` in `api/tests/test_sms_inbox.py`.

### 3. Payroll invite sign-up skipped the password rule and the sign-up ceiling

Normal sign-up refuses common passwords ("password123") and passwords equal to the username, and counts towards an
hourly ceiling on new accounts. An employee who opened a payroll invite link made an account through a separate
endpoint, which used the base credentials model and skipped both. An employee could choose "password123".

**Fix.** The invite form uses the same password rule, and new accounts made from invites count towards the same hourly
ceiling.

**Test:** the weak-password lines added to `test_invite_links_let_each_employee_see_only_their_own_pay` in
`api/tests/test_payroll.py`.

### 4. Some false claims to have acted were not dropped

The assistant has no tool that pays, approves or changes anything, so a reply saying it did is always false. `blocked()`
caught "I've paid Rahim" but not "I went ahead and paid the bill", "I've gone ahead and approved it", "Ami taka pathiye
disi", "Bill approve kore disi" or "Ami bill ta pay kore diyechi".

**Fix.** These first-person forms are now dropped. Advice about paying ("Once you approve it, the bill is paid", "Apni pay
kore dite paren") and statements about the owner ("You paid Rahim 500 yesterday") still pass.

**Tests:** `test_a_first_person_claim_to_have_paid_or_approved_is_dropped` and
`test_advice_about_paying_is_not_mistaken_for_a_claim` in `api/tests/test_chat_llm.py`.

### 5. Unused payroll invite links survived a cleared workspace

Clearing a workspace already deleted unused workspace invitations, but not unused payroll links. Someone holding such a
link could still make an account tied to the cleared employer. Clearing now deletes them too.

**Test:** `test_clearing_the_employers_workspace_ends_unused_employee_links` in `api/tests/test_payroll.py`.

## What was tried and held

Each of these was read in the code and, where possible, tried. No problem was found.

| Area | What was checked |
| --- | --- |
| Sign-in | scrypt hashes; a dummy hash for unknown names so timing does not reveal accounts; per-name, per-address and global lockouts; two-step sign-in with one-use steps and backup codes; recovery key and email reset both ask for the second step when it is on |
| Sessions | HttpOnly cookie, SameSite=Lax; app refresh tokens rotate and a replayed one revokes the whole device family; password change and recovery sign out other sessions |
| Cross-site requests | every cookie write needs an allowed Origin and the `X-SafeLedger-Client: web` header; CORS lists exact origins |
| Tenant isolation | every route takes the workspace from the session, never from the request; owner-only routes re-check the role inside the write transaction; queries by record id also filter by workspace |
| Payments | the AI has no paying tool; proposals are signed and hash-bound; a separate approver is needed when one exists; a solo owner must confirm explicitly; posting re-checks policy and reconciles the balance before commit |
| Ledger history | database triggers refuse updates and deletes on postings, ledger entries, approvals, audit events and checkpoints; the audit chain is verified before writes |
| Webhooks | Telegram secret compared in constant time; scheduler calls signed with HMAC and a 5-minute window; the PC worker signs each request with Ed25519 and replays are refused |
| Outside read access | MCP and lender tokens are stored only as hashes, are read-only, expire, and stop working when the owner leaves, is demoted or clears the workspace |
| Public passport | signature checked on every read; revoked and expired passports return 404 |
| Request bodies | JSON only, size-capped per route, duplicate keys and NaN/Infinity refused |
| Outbound calls | no request goes to an address a user typed; redirects are off except for the mail relay, which is pinned to `script.google.com` |
| Web client | no `innerHTML` or `eval`; a strict Content-Security-Policy with no inline script; web-research links must start with `http://` or `https://` |
| Uploads | photos and statement files are type-checked by their first bytes; statement parsing runs in a separate process with its own CPU and memory limits |
| Consent | records, photos and voice go to an outside AI only when smart assist is on and the owner agreed; an approver or viewer cannot send the owner's records when the owner has it off |
| Other scripts | Hindi, Urdu and Arabic digits in a reply are already read as numbers by the check |

## Still open

These were found or considered but not changed. Each needs a decision or a measurement this review could not make.

- **Passive claims.** "The bill has been paid" is not dropped, because the same words appear in sound advice ("once the
  bill has been paid, …"). Deciding this needs `python -m evals.models` with real models, which needs a local Ollama.
- **Other amounts in words.** The check covers hundred, thousand, hajar, lakh, crore, million and billion, in English,
  Banglish and Bangla. Less common forms, such as "dedh hajar" (one and a half thousand), are not read as amounts.
- **Lender keys in the browser.** The lender desk can remember lender keys in the browser's local storage when the lender
  ticks the option. The strict CSP makes theft by script injection hard, but a shared computer would keep the keys.
- **Address-based limits.** When the Render origin is reached directly, `X-Forwarded-For` can be forged. The code says so
  and relies on per-account and global ceilings for real protection. Blocking direct access to the origin would remove
  the gap.
- **Not run here.** The live model comparison (needs Ollama and provider keys), the PWA check (needs a desktop Chrome)
  and the Android emulator check. Nothing was sent to the live service, as AGENTS.md rule 8 asks.

## Run it yourself

```
python -m pytest api/tests -q
python -m pytest api/tests/test_chat_llm.py api/tests/test_sms_inbox.py api/tests/test_payroll.py -q
npm run build --prefix web
npm test --prefix web
python scripts/security_scan.py
python -m evals.run --suite smoke
python scripts/build_docs.py --check
```
