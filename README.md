<p align="center">
  <img src="web/public/favicon.svg" width="84" alt="Capzoryx logo">
</p>

<h1 align="center">Capzoryx Copilot</h1>

<p align="center"><b>See the numbers. Trust the decision.</b><br>
A free AI finance copilot for small shops in Bangladesh. It tells an owner whether there will be enough cash when the
next bill is due, answers in Bangla, Banglish or English like a person would, and never moves money.</p>

<p align="center">
  <a href="https://capzoryx.vercel.app/demo"><b>Live demo</b></a> &nbsp;·&nbsp;
  <a href="https://capzoryx.vercel.app"><b>Open the app</b></a> &nbsp;·&nbsp;
  <a href="https://capzoryx.vercel.app/docs"><b>Pitch and documentation</b></a> &nbsp;·&nbsp;
  <a href="https://t.me/CapzoryxBot"><b>Chat on Telegram</b></a> &nbsp;·&nbsp;
  <a href="docs/DEMO.md">Demo walkthrough</a> &nbsp;·&nbsp;
  <a href="docs/IDEA_DRAFT.md">Idea and plan</a> &nbsp;·&nbsp;
  <a href="docs/SYSTEM_DESIGN.md">System design</a> &nbsp;·&nbsp;
  <a href="docs/INDEX.md">Documentation</a>
</p>

<p align="center">
  <a href="https://github.com/Pranto-404/Capzoryx/actions/workflows/ci.yml"><img src="https://github.com/Pranto-404/Capzoryx/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/license-MIT-0f9b7c" alt="MIT license">
  <img src="https://img.shields.io/badge/languages-37-3b5bdb" alt="37 languages">
  <img src="https://img.shields.io/badge/own%20AI-Hisab--Chat-7c5cff" alt="Own AI: Hisab-Chat">
</p>

<p align="center"><img src="docs/screenshots/social-preview.png" alt="Capzoryx Copilot: see your cash weeks ahead, decide before it runs short" width="820"></p>

Built by **Team Capzoryx** · project start **21 November 2026**.

## Competition walkthrough

| Task | Try it live | What to verify |
| --- | --- | --- |
| **One week of spending from one voice note** | On the [demo page](https://capzoryx.vercel.app/demo), choose **Seven-day spending sample**, then **Make drafts**. | Seven dated drafts with **Tk 21,950** in spending. Edit an amount or exclude a draft before confirming the preview. |
| **Cash Radar for late customer payments** | On the same page, switch between **Customer usually pays late** and **Overdue payment may still arrive**. | The first case is an **Alert** for **Tk 20,000 below reserve**. The second is a **Watch**. Compare recorded cash, the expected collection forecast and the stress case. |

The public demo uses fictional records. To record your own voice note, open a workspace, enable **Settings → Smart assist** and choose **Add records → Voice note**. You can replay the recording, request a second transcription, edit the text, review each draft and save the selected records together. [Competition brief and verification](docs/COMPETITION.md)

For a voice conversation, open **Assistant → Talk to Capzoryx**, record a turn and press **Stop**. Ask about balances or invoices, or describe money that moved to preview drafts. Available speech models transcribe the same audio and Capzoryx compares the transaction amounts and dates it can verify. You can correct the transcript, and selected entries are saved only after you confirm them. Spoken replies use the device's installed voices.

For FinSphere AI, challenge 2.4 row by row with its evidence and limits: [docs/judging/CHALLENGE_COVERAGE.md](docs/judging/CHALLENGE_COVERAGE.md).

## Why it is different

- **It talks like a person.** "cash kto ase vai?", "হাতে কত টাকা আছে?", "Kindly share my cash position" all get a
  natural reply in the same language, with follow-ups ("ar goto mashe?"), summaries and who-owes-whom lists.
- **Check the numbers.** Workspace balances and forecasts come from a deterministic engine that uses integer minor units.
  The assistant validates amounts in model-generated replies against its financial context.
- **Our own AI, trained to be trustworthy.** Hisab-Chat is fine-tuned on synthetic Bangla, Banglish and English
  conversations, then quizzed, graded and corrected by larger teacher models in self-play rounds. Hisab-LM v3, our
  fine-tune of Gemma 3 4B, passed 58 of 60 benchmark cases, 41 of 44 in a second set, and 1,164 of 1,500 in a larger,
  harder exam, where version 2 passed 930. All test data is synthetic and ours.
  [See the results as a chart](docs/diagrams/model-results.png).
- **It works where shops already are.** A Telegram bot, bKash/Nagad/bank SMS turned into one-tap drafts, offline entry
  on cheap phones, voice and bill photos read on the device.
- **People decide.** Every draft is shown before saving. A separate approver reviews payments when one is assigned.
  A solo owner can record a reviewed payment. Both paths leave a signed audit trail.
- **Free to run.** Vercel, Render, Turso, Hugging Face and free AI tiers, with daily budgets that keep quotas safe.

<p align="center">
  <img src="docs/screenshots/assistant.png" width="49%" alt="Assistant answering a Banglish question about a late payment">
  <img src="docs/screenshots/cash-flow.png" width="49%" alt="Seven and thirty day cash-flow outlook">
</p>
<p align="center">
  <img src="docs/screenshots/sign-in.png" width="49%" alt="Sign-in page with the typing assistant demo">
  <img src="docs/screenshots/passport.png" width="49%" alt="Signed cash-flow passport as a card with a QR code">
</p>

## What it does

| Area | What the owner gets |
| --- | --- |
| **Today** | Cash in hand, the day it may run short, the next 30 days as bars you slide across, and the decisions waiting for the owner. |
| **Add records** | Type or say "Rahim theke 5000 taka pelam", photograph a bill or a khata page, or fill in a form. Every draft is checked before saving; offline entries sync later. |
| **Look ahead** | Deterministic 7- and 30-day outlook with a safety reserve, what-if scenarios and an early-collection planner. |
| **Close a cash gap** | How much is short, on which day, and every way to cover it: collect early, pay later, buy later, then the smallest loan that helps. The chosen steps become a follow-up list. |
| **Bring in a file** | A bank statement or an accountant's CSV journal, with totals and a balance check, saved all or nothing. |
| **Ask your books** | Bangla, Banglish and English questions answered from the books: balance, sales, spending, dues, bills, forecast, summary. |
| **Telegram bot** | One-tap connect from Settings. Ask anything, get a morning summary, save cash entries with a Save button. |
| **Payment SMS** | Forward bKash, Nagad, Rocket and bank SMS from an Android phone; each payment becomes a draft with Save or Skip. OTP and PIN messages are dropped. |
| **Customers** | Who owes money, when each one usually pays, and polite reminders the owner sends. |
| **Shop counter** | Tap the notes when someone pays and the phone says it aloud. Money taken home is kept apart from shop money. |
| **Stock, goal boxes, your month** | Which item runs out first and whether the month can carry a refill; saving a few notes at a time; the month in a few cards. |
| **Loans** | Real offers compared on effective annual cost against the business's own cash flow. |
| **Approvals and activity** | Review payments as a solo owner or assign a separate approver. See the signed activity history. |
| **Lender desk** | A loan officer sees every shop that shared its summary side by side, and which of them can carry a given loan. |
| **Money watch** | Entries that do not look right: the same bill twice, a copied supplier name, a wrong zero. The owner decides. |
| **Savings plan** | A goal, three ways to reach it, and what each could lose. No product is named or sold. |
| **Pay abroad** | What each way of paying a supplier abroad really costs, with a check against the UN sanctions list. Capzoryx sends no money. |
| **For banks and SME foundations** | Their own sign-in at [/partner](https://capzoryx.vercel.app/partner). They send a request link and see a shop only after its owner agrees: totals, never names or single entries. Shops use Capzoryx free; [organisations pay after the pilot](docs/BUSINESS_MODEL.md). |
| **Cash-flow passport** | A signed, expiring summary a lender can verify by QR, revocable at any time. |
| **Everywhere** | 37 interface languages (right-to-left included), 150+ currencies, installable web app, Android build, light and dark themes, Ctrl+K quick jump. |

<p align="center"><img src="docs/screenshots/mobile.png" width="260" alt="Today on a phone in dark mode"></p>

## From the idea document to the code

Each promise in the submitted idea document, and where it is implemented.

| Promise | Implementation |
|---|---|
| Capture by photo, text or voice, in the owner's language; nothing is saved until the owner confirms | Photo: on-device reading in `web/src/billPhoto.ts` (`readPhotoText`, `draftFromBill`), then the two-pass server reader `api/app/assist.py` (`scan`, `_read_photo`, `_scan_issues`). Text: `web/src/recordParser.ts`, `api/app/assist.py` (`normalize_draft`). Voice: `api/app/voice_batch.py` (`transcribe`, `split_note`, `checked_drafts`), `web/src/VoiceNote.tsx`. Saving: `api/app/inputs.py` (`add_record`, `add_records`, atomic and idempotent) |
| Cash radar: a 30-day outlook naming the day cash falls below the reserve | `api/app/services/finance.py` (`project_cashflow`), `api/app/services/radar.py` (`expectations`, `outlook`), `web/src/CashRadar.tsx`, alerts in `api/app/notifications/scheduler.py` |
| Gap plan found by code, and an invoice agent with typed tools that proposes and never pays | `api/app/agents/runner.py` (`run_task`, `parse_calls`), `api/app/agents/schema.py`, `api/app/copilot/gapfix.py` (`best_plan`), `api/app/copilot/plans.py` |
| True loan cost: a "9% flat" offer is about 17.7% a year | `api/app/services/financing.py` (`repayment_schedule`, `effective_annual_rate_bps`); checked by `api/tests/test_idea_claims.py` |
| Cash-flow passport with a signed hash chain that a lender can verify | `api/app/passport.py`, `api/app/security.py` (audit chain, `signed`, `valid_signature`), `web/src/Passport.tsx` |
| 37 languages, right-to-left for Arabic and Urdu, Bangla reviewed by a person | `web/src/i18n.tsx` (`LANGUAGES`), `api/app/i18n.py`, `web/public/locales/bn.json` |
| Typed capture works offline | `web/src/Pwa.tsx` (`OfflineCapture`, `CaptureSync`), `web/public/sw.js` |
| Guardrails: the AI has no tool to pay; injected instructions and off-topic requests are refused; amounts are checked | `api/app/security.py` (`propose`, `decide`, `execute_approved`), `api/app/provider_policy.py`, `api/app/chat/llm.py` (`grounded`), tests in `api/tests/test_security_execution.py` |

**Where the build differs from the idea document, and why**
- **Photos.**
  - The idea named Gemini Flash-Lite for photos. Free Gemini may keep what it is sent, so business records go only to
    the configured private provider.
  - The phone reads a photo first (Tesseract, offline).
  - A free vision model (Qwen on Groq, then Gemini) is used only when the owner agrees for that photo.
  - The second checking pass and the arithmetic check are in `assist._scan_issues`.
- **Voice.**
  - Voice uses Whisper large-v3, a dedicated multilingual speech model that supports Bangla (Groq, then Gemini, then
    Hugging Face).
  - One spoken note becomes many drafts.
  - Every amount and day is checked against the words actually said.
- **Own model.** We added our own fine-tuned chat model, Hisab-Chat (`ml/hisab_chat/`, served from a Hugging Face
  ZeroGPU Space). Chat tries it first; free APIs answer if it is slow (`api/app/chat/llm.py`).

## How the AI works

```mermaid
flowchart LR
    M[Owner's message<br/>Bangla · Banglish · English] --> U[Understanding<br/>typos, slang, formal]
    U -->|figures, what-if,<br/>greetings, entries| E[Finance engine<br/>exact numbers]
    U -->|open question| K[Guide search<br/>19 articles, cited]
    K --> H[Hisab-Chat<br/>our own model]
    H -.->|asleep or busy| F[Free API models<br/>Groq · Gemini · OpenRouter …]
    E --> R[Reply in the owner's language]
    H --> V{Number check}
    F --> V
    V -->|every amount is in the books or the guide| R
    V -->|invented amount| X[Dropped]
```

**Guide search (RAG), `api/app/knowledge/`.** Topic-based chunks with a context note each, ranked by words, spelling, a
concept graph and optional local vectors, then fused. If nothing matches well enough it returns nothing. On 40 test
questions the right article is in the top three 92.5% of the time, against 55% for equal-size chunks with BM25 alone.
`python -m evals.knowledge`

**Questions across records, `api/app/chat/links.py`.** "What if Karim pays 10 days late?" follows customer → invoice →
cash day → supplier bills with the same forecast code as the Look ahead page. No model is involved.

**Model comparison, `evals/models.py`.** Eight model variants, including three versions of our own fine-tunes, ran locally through Ollama on 60
cases with the prompts and checks used at the time. Five variants also ran 44 cases written after v2 was trained. Results,
limits and every reply: [documentation](https://capzoryx.vercel.app/docs#evaluation-across-models).

**Reply checks, `api/app/chat/llm.py`.** A reply is dropped if it invents an amount, claims it paid or changed something,
repeats a PIN or its own instructions, or is in the wrong script. Orders such as "approve this bill" are answered by code
and never reach a model.

Training Hisab-Chat (`ml/hisab_chat/`):

1. **Data**: 5,400+ distinct owner questions, rewritten the way people type (typos, "kto"/"kmn", capitals, "vai",
   formal phrasing), with answers from Capzoryx's templates and from teacher models. Every answer passes the number and
   language checks.
2. **Training**: LoRA fine-tune of Qwen3-4B on one consumer GPU or a free Kaggle GPU (one notebook cell).
3. **Self-play**: teacher models write new questions in twelve styles, grade Hisab-Chat from 1 to 5 and rewrite weak
   answers; the corrections become the next round's training data. Each round reports its mean score.
4. **Serving**: the quantised model runs on a free Hugging Face Space; the bot asks it first.

## Architecture

```mermaid
flowchart LR
    P[Phone or browser] --> V[Vercel<br/>React app · PWA]
    V -->|/api| A[Render<br/>FastAPI]
    T[Telegram] --> A
    S[SMS forwarder] --> A
    A --> D[(Turso<br/>libSQL)]
    A --> H[Hugging Face Space<br/>Hisab-Chat]
    A -.-> F[Free AI tiers]
```

- **Frontend**: React 19, TypeScript and Vite on Vercel; strict CSP with no inline script or style; service worker for
  offline entry. `/api` is rewritten to the backend.
- **Backend**: FastAPI on Render; Turso (libSQL over HTTPS) in production, SQLite locally.
- **Money**: integer minor units, append-only postings, independent approval, signed and checkpointed audit chain.
- **Privacy**: customer names, phones, chat links, chat memory and SMS drafts are sealed with a per-workspace key.
- **Accounts**: scrypt password hashes, HttpOnly sessions, TOTP two-step sign-in, recovery codes, roles.

## Run it locally

Python 3.12 and Node.js 22 or newer, from the repository root:

```bash
python -m venv .venv && source .venv/bin/activate
python -m pip install -r api/requirements.lock.txt
cp .env.example .env
python -c 'import secrets; print("SAFELEDGER_SIGNING_KEY=" + secrets.token_hex(32))' >> .env
set -a && source .env && set +a
python -m uvicorn api.app.main:app --host 127.0.0.1 --port 8000
```

In a second terminal:

```bash
npm ci --prefix web
npm run dev --prefix web
```

Open http://127.0.0.1:5173, create an account and choose **Try a sample business**. Keep the signing key across
restarts; no cloud service is needed for the books, the assistant's figures or the forecasts.

## Configuration

Set these on the backend (Render). `.env.example` lists every option.

| Variable | Purpose |
| --- | --- |
| `SAFELEDGER_SIGNING_KEY` | 64-hex key for signatures and sealed data. Required; never rotate casually. |
| `TURSO_DATABASE_URL`, `TURSO_AUTH_TOKEN` | Production database. |
| `SAFELEDGER_PUBLIC_URL`, `SAFELEDGER_CORS_ORIGINS` | Public site address and allowed origins. |
| `SAFELEDGER_TELEGRAM_ENABLED`, `_BOT_TOKEN`, `_BOT_USERNAME`, `_WEBHOOK_SECRET`, `_WEBHOOK_URL` | Telegram bot ([guide](docs/TELEGRAM.md)). |
| `CAPZORYX_CHAT_HISAB_URL`, `CAPZORYX_CHAT_HISAB_KEY` | Hisab-Chat on its Hugging Face Space. |
| `CAPZORYX_CHAT_OLLAMA_URL`, `CAPZORYX_KNOWLEDGE_OLLAMA_URL` | Optional local models through Ollama, loopback only: chat answers, and question vectors for guide search. |
| `CAPZORYX_PC_PUBLIC_KEY` | Optional: the public key printed by `python scripts/pc_worker.py init`. It lets that one computer answer chat with its own Ollama model. |
| `CAPZORYX_CHAT_GROQ_KEY`, `_GEMINI_KEY`, `_CEREBRAS_KEY`, `_OPENROUTER_KEY`, `_MISTRAL_KEY`, `_GITHUB_KEY`, `_SAMBANOVA_KEY` | Optional free AI fallbacks for open conversation, tried in this order. The own model goes first when a question asks for a figure, and last when it asks for advice. The first one that answers also rewrites the own model's replies into one voice (`CAPZORYX_CHAT_POLISH=0` turns that off). See docs/AI_KEYS.md. |
| `SAFELEDGER_MAIL_RELAY_URL`, `SAFELEDGER_MAIL_RELAY_SECRET`, `SAFELEDGER_MAIL_FROM` | Email codes and bill reminders ([guide](docs/EMAIL-REMINDERS.md)). |
| `SAFELEDGER_VAPID_*`, `SAFELEDGER_FCM_SERVICE_ACCOUNT_JSON` | Web and Android push ([guide](docs/PUSH.md)). |
| `CAPZORYX_TICK_SECRET` | Signed scheduler calls for reminders. |
| `SAFELEDGER_READ_ONLY` | Emergency read-only switch ([incident runbook](docs/INCIDENT.md)). |

## Project layout

```text
api/app/            FastAPI service: accounts, ledger, forecasts, receivables, passport
api/app/chat/       conversation brain, free-first model chain, in-app chat
api/app/knowledge/  guide articles, their search index and the builder
evals/              retrieval, model and extraction evaluations with committed results
skills/             an agent skill for lenders using the MCP server
api/app/notifications/  Telegram bot, payment SMS inbox, email, push, scheduler
api/tests/          Backend unit and integration tests
web/src/            React app (website, installable PWA and Android share one codebase)
web/android/        Capacitor Android project
ml/hisab_chat/      Hisab-Chat data, training, self-play, evaluation, Space and Kaggle runner
ml/hisab_lm/, ml/tagger/  earlier cash-draft model and on-device tagger
docs/               guides, runbooks and the UX audit
```

## Quality

Latest results, what each test covers, and the bugs the last audit found: [docs/TEST_RESULTS.md](docs/TEST_RESULTS.md).

- `python -m pytest api/tests -q`: Covers money invariants, roles, the Telegram and SMS flows, the chat
  brain on misspelt, slang and formal messages, and the model chain's number check.
- `npm run build --prefix web` and `npm test --prefix web`: type-checked build and browser-side finance fixtures.
- `node scripts/check_rahim_browser.cjs`: a real browser signs up, records cash, plans a collection, issues and
  revokes a passport, and saves only after confirmation.
- `node scripts/check_capital_browser.cjs`: from a cash gap to a follow-up list, and a statement and a journal into the books, on a computer and a phone.
- `node scripts/check_voice_batch_browser.cjs`: one voice note becomes several drafts that are edited and saved together.
- `python -m evals.knowledge` and `python -m evals.models`: guide search step by step, and open-weight models on the same cases (`--second` for the newer set).
- `python -m evals.run --suite smoke`: extraction accuracy and the on-device assistant's held-out scores.
- CI runs all of these on every pull request, plus dependency audits and a secret scan.

## Security

Read [SECURITY.md](SECURITY.md) for data handling and how to report a problem. Never enter bank passwords, PINs or
OTPs into the app or the bot; Capzoryx never asks for them.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). AI coding agents start with [AGENTS.md](AGENTS.md). Documentation lives in [docs/INDEX.md](docs/INDEX.md).

## License

[MIT](LICENSE) © 2026 Team Capzoryx
