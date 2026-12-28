# System design

This document describes how Capzoryx Copilot is built today and where the planned parts will fit. The idea and the plan are in
[IDEA_DRAFT.md](IDEA_DRAFT.md).

![Capzoryx system design: one voice note traced through five layers](diagrams/system-design.png)

The red path in the picture follows one voice note:
1. The app sends it.
2. The gateway checks sign-in and limits.
3. Whisper turns it into text.
4. Two readers draft entries and code checks them.
5. The owner confirms.
6. The ledger saves everything at once.
7. The cash radar updates.
8. An alert goes out if a gap appears.

## Ways in

| Channel | How it works | Code |
| --- | --- | --- |
| Web app | React 19 and TypeScript, built with Vite and served by Vercel. It can be installed. A service worker lets typed entries work offline and sync later. The app is registered as a share target. | `web/src/`, `web/public/sw.js`, `web/public/manifest.webmanifest` |
| Android app | The same web code packaged with Capacitor. | `web/android/` |
| Telegram bot | Linked to the owner from Settings. Handles questions, a morning summary, and cash entries with a Save button. | `api/app/notifications/telegram.py` |
| Payment SMS | A free forwarder app on the owner's Android phone posts each SMS to a secret link. bKash, Nagad, Rocket and bank messages become drafts. OTP and PIN messages are dropped without being stored. | `api/app/notifications/sms_inbox.py` |
| AI tools | A read-only MCP server with per-workspace tokens. No tool can write, approve or pay. | `api/app/mcp_read.py` |
| Order inbox (planned) | Share to Capzoryx, Telegram forwarding and a shop order link first; Messenger and WhatsApp APIs after Meta approval. | — |
| Call and SMS line (planned) | A gateway forwards calls and SMS into the same capture pipeline. Entries are read back before saving. | — |

## The service

The service is one FastAPI application on Render. Vercel rewrites `/api` to it, so the browser talks to a single origin.

- **Accounts and roles.** Passwords are hashed with scrypt. Sessions use HttpOnly cookies. There is TOTP two-step sign-in with recovery codes. Roles separate the person who records a payment from the person who approves it. (`api/app/accounts.py`, `api/app/security.py`)
- **Capture.** Voice, photo, SMS and text all end as drafts. Each draft is checked: the amounts were said, the dates are worked out on the server, and line items add up. The owner then sees the drafts. Saving a batch is one transaction and is safe to retry. (`api/app/voice_batch.py`, `api/app/assist.py`, `api/app/inputs.py`)
- **Ledger.** Amounts are stored as integer minor units. Postings are append-only, and corrections stay visible.
- **Cash radar.** The radar works out, for each customer, the median number of days late. Each open invoice is expected on its due date plus that habit. The radar gives an alert, a watch or an all-clear, with one alert per episode. (`api/app/services/radar.py`)
- **Gap plan.** Code searches for up to three early collections that close the gap and runs each choice through the forecast. (`api/app/copilot/gapfix.py`)
- **Invoice review agent.** A model picks from four typed tools: three read, and one prepares a payment for approval. Code runs them and rejects any conclusion that does not match the facts. (`api/app/agents/`)
- **Loans.** Repayment schedules and the true yearly cost are worked out in code. (`api/app/services/financing.py`)
- **Business advisor and market research.** Covers the business profile, products, competitors, and market prices with their source and time. Research runs are cited, one-off and queued in `research_runs`. Rule-based strategies are filled with the owner's own numbers. (`api/app/business.py`, `api/app/market.py`, `api/app/advisor.py`)
- **Passport.** A signed summary that expires. A lender scans the QR code to check the Ed25519 signature. The owner can withdraw it. (`api/app/passport.py`)
- **Organisations.** A bank or SME foundation has its own sign-in at `/partner`. It sends a request link; the owner sees who asks, picks what to show and for how long. The desk reads the same totals-only report as a lender key, checks the owner's permission on every read, and logs each read for both sides. It never lists shops that did not agree. (`api/app/organisations.py`, `api/app/lender_access.py`)
- **Audit trail.** A hash chain of events, signed with HMAC-SHA256, with checkpoints. (`api/app/security.py`)
- **Notifications.** One queue for push, Firebase, email and Telegram, with consent per channel and quiet hours. (`api/app/notifications/`)
- **Safety switches.** Rate limits, request size limits, daily AI budgets per service, and a read-only switch for incidents. (`api/app/ratelimit.py`, `api/app/body_limit.py`, `docs/INCIDENT.md`)

## Data

Production uses Turso (libSQL over HTTPS). A laptop uses SQLite. These are the main groups of tables:

| Group | Tables |
| --- | --- |
| Accounts and access | `auth_accounts`, `account_members`, `account_mfa`, `security_sessions`, `api_tokens` |
| Books | `ledger_entries`, `postings`, `approvals`, `proposals`, `statement_imports`, `statement_rows` |
| Audit | `audit_events`, `audit_checkpoints`, `audit_history_changes` |
| Business | `biz_profile`, `biz_products`, `market_observations`, `market_watch`, `research_runs`, `biz_alerts`, `advisor_feedback` |
| Lending | `passports`, `payment_profiles`, `lender_grants` |
| Organisations | `lender_orgs`, `lender_org_members`, `lender_org_shops`, `lender_org_decisions`, `lender_org_log` |
| Checks and plans | `watch_cases`, `abroad_payments` |
| AI usage | `model_calls`, `ai_token_budgets`, `request_budgets` |

Customer names, phone numbers, chat links, chat memory and SMS drafts are sealed with a key for each workspace. The API and the database are hosted outside Bangladesh today.

## AI

| Job | Model | Guard |
| --- | --- | --- |
| Speech to text | Whisper large-v3 on Groq, then Gemini, then Hugging Face. An on-phone speech pack is also available. | The owner sees the transcript and can correct it. |
| Splitting a note into entries | A language model (or Hisab-LM, once Smart assist is on), plus a rule-based reader that always runs. Hisab-Tagger (a CRF) is built; it is switched on only once a model file is deployed. | Each entry must quote the note, and its amounts must have been said. If no AI answers, the rule reader still makes drafts. |
| Reading bill photos | Tesseract on the phone. Qwen on Groq or Gemini is used only with consent for that photo. | Two different models read the photo, and code checks that the lines, tax, discount and delivery make the total. |
| Conversation | The router below. | Every amount of Tk 100 or more must be in the facts or the question. |
| Rescue plans | A search in code, checked by the forecast. | The owner accepts the plan. No tool pays. |

Numbers that matter (balances, forecasts, loan costs, profit estimates) always come from Python code, never from a model.

### Guide search and linked questions

- **Guide search** (`api/app/knowledge/`): 19 reviewed articles are cut by topic. Each chunk has a short context note written once by a local model. A question is ranked four ways (words, spelling, concept graph and, when a local Ollama is set, vectors), and the rankings are fused. A weak match returns nothing. The passages go to the model with their titles. If no model answers, one passage is shown with its source, and only when the word and spelling rankings agree.
- **Linked questions** (`api/app/chat/links.py`): "what if Karim pays 10 days late?" moves that customer's invoices, runs the forecast again and lists the bills due while cash is short.
- **Orders** such as "approve this bill" or "mark all as paid" are answered by code and never reach a model.

Measured results are on the [documentation page](https://capzoryx.vercel.app/docs#guide-search-rag).

### Model router

![Who answers a chat question today](diagrams/model-router.png)

The router is in `api/app/chat/llm.py`. Providers are tried in this order:

1. Hisab-Chat on a ZeroGPU Space, with a 12-second limit.
2. The same model as GGUF on a free CPU Space.
3. Groq, Gemini, Cerebras, OpenRouter, Mistral, GitHub Models and SambaNova.

A computer that runs the API itself can put a local Ollama model first. The first answer that passes `grounded()` and `blocked()` is used.

Outside providers see the shop's facts only if the owner allows cloud answers. With that permission, a free API may also polish Hisab-Chat's wording. The polished text must pass the number check again.

Each call is logged in `model_calls` with the provider and its latency. The owner's text is not logged.

**Status:** Hisab-Chat has only been scored on a synthetic split. A frozen test set written by real speakers comes first. The release gates are in [HISAB_MODEL_PLAN.md](HISAB_MODEL_PLAN.md).

### Own-model plan

![Own AI stages and model family](diagrams/own-ai-plan.png)

| Stage | What | Status |
| --- | --- | --- |
| 0, on the phone | A small intent model (73.7% on the newest held-out set), Tesseract, on-phone speech pack; Hisab-Tagger (CRF) built, waiting for a phone timing test | Live / built |
| 1, server | Hisab-Chat (Qwen3-4B or 1.7B, QLoRA); Hisab-LM (Qwen3-1.7B adapter for cash entries, private Space, used once Smart assist is on); Hisab-LM v3 (Gemma 3 4B fine-tune) on the team's computer, only while it is on | Live |
| 2, next 8 weeks | Frozen test set of more than 300 sentences; comparison with Llama 3.3 70B and Gemini; Hisab-Chat v2 on cleaner data; Whisper on shop and 8 kHz phone audio | Planned |
| 3, after the pilot | An 8B model only if 4B still trails; a scale-to-zero GPU, then our own GPU when volume pays; learning from corrections with consent | Planned |

![How the models will be served](diagrams/model-serving.png)

## Planned parts

| Part | Fits in as | Notes |
| --- | --- | --- |
| Order inbox | A new channel into Capture, plus orders and order-line tables | Share target and Telegram first. Courier COD payouts feed the radar. Payments are matched by TrxID from official sender IDs only. ![Order inbox](diagrams/order-inbox.png) |
| Research desk | Extends `research_runs` to multi-step plans | Every web figure must appear in the fetched page, which is saved with its link and date. Prices older than 7 days are marked stale. There is a cost cap per report. ![Research desk](diagrams/research-desk.png) |
| Call and SMS line | A new channel into Capture and Notifications | Needs a local gateway with signed callbacks, caller PIN, Bangla text-to-speech and DTMF confirm. ![Call line](diagrams/call-line.png) |
| Supplier link | Shared due records between two workspaces | Both sides consent. There is a disputed state. The supplier confirms from a link and does not need the app. ![Supplier link](diagrams/supplier-link.png) |
| Partner view | A read-only role for NGO and microfinance officers | Only covers shops that agreed to share. Data rules will be checked first. |

## Deployment

```mermaid
flowchart LR
    P[Phone or browser] --> V[Vercel<br/>web app]
    V -->|/api| A[Render<br/>FastAPI]
    T[Telegram] --> A
    S[SMS forwarder app] --> A
    A --> D[(Turso)]
    A --> H[HF ZeroGPU Space<br/>Hisab-Chat]
    A -.-> C[HF CPU Space<br/>Hisab-Chat GGUF]
    A -.-> F[Free AI tiers]
```

Pushes to `main` redeploy the web app on Vercel and the API on Render. CI runs the tests on every pull request. Build and release steps are in [BUILD.md](BUILD.md). Free service limits are in [RESOURCES.md](RESOURCES.md).
