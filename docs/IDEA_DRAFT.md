# Capzoryx Copilot: idea, design and plan

Team Capzoryx · draft for our mentor meeting · December 2026

[Live app](https://capzoryx.vercel.app) · [Demo, no sign-up](https://capzoryx.vercel.app/demo) · [Source code](https://github.com/Pranto-404/Capzoryx) · [Telegram bot](https://t.me/CapzoryxBot) · [System design](SYSTEM_DESIGN.md)

## 1. The idea on one page

**The problem.** Shops make money but still run out of cash. Customers pay late while suppliers want to be paid now, and owners find out on the day a bill is due.

**What it does.** The owner speaks, snaps a bill or forwards a bKash SMS. Capzoryx keeps the books, looks 30 days ahead and warns before cash runs short. Each warning comes with a plan to fix it.

**Why it is safe.** AI reads the words. Our own code does every sum. The owner approves every record. Capzoryx has no way to pay anyone.

**How it differs.** Digital khata apps such as TallyKhata and Hishabee help shops record sales and dues. Capzoryx adds three things:
- a 30-day look ahead;
- reading voice, photos and payment SMS;
- a check on every amount.

**Where we are.** We started building on 21 Nov 2026. Capzoryx is live on the web, Android and Telegram. So far it has been tested with sample data and demo shops. The pilot will be our first group of real shops.

**Next, in this order:**
1. An order inbox that turns customer chats into orders.
2. More of our own AI, measured first.
3. A research desk for owners.
4. A call and SMS line for basic phones.
5. A supplier link and a partner view.

## 2. The problem

- There are 7.16 million cottage, micro, small and medium businesses (CMSMEs) in Bangladesh, and an estimated $2.8 billion financing gap. [1]
- 95% of the businesses surveyed had faced a shortage of money. 57% of what they borrow is working capital. [1]
- 97% use mobile money, but only 12% have ever had a digital loan. [1]
- Loan ads say "9% flat", which costs nearly twice that per year.

**A sample shop.** Rahim, a garment seller in Cumilla, has Tk 1,50,000 on Thu 10 Dec.
- A Tk 4,20,000 fabric bill is due on Tue 15 Dec.
- Cash falls to −Tk 3,10,000 on Sat 19 Dec.
- He stays below zero for 20 days, until a Tk 6,00,000 order pays on Mon 4 Jan.
- With a rescue plan, cash never falls below Tk 1,18,000. The plan is to collect early, pay the bill in two parts and borrow only the rest.

Rahim and these numbers are a sample, not a real shop.

[1] LightCastle Partners and The Asia Foundation, survey of 329 businesses, September 2026, reported by
[The Daily Star](https://www.thedailystar.net/business/news/digital-finance-offers-scope-bridge-msme-credit-gap-4281251)
and [bdnews24](https://bdnews24.com/business/htbuhps4ue).

## 3. What works today

![How an owner uses Capzoryx, step by step](diagrams/owner-steps.png)

| Part | What the owner gets | Code |
| --- | --- | --- |
| Capture | One voice note becomes several dated drafts. Bill photos are read on the phone. Payment SMS become drafts. | `api/app/voice_batch.py`, `web/src/billPhoto.ts`, `api/app/notifications/sms_inbox.py` |
| Checks | Nothing is saved until the owner confirms. Each draft amount must be one the owner said. | `api/app/assist.py`, `api/app/inputs.py` |
| Cash radar | A 30-day outlook that uses each customer's usual delay in paying. | `api/app/services/radar.py` |
| Rescue plan | A search in code for up to three early collections, checked by the forecast. Nothing in it can pay. | `api/app/copilot/gapfix.py` |
| Fair loans | Each offer turned into its true yearly cost and tested against the shop's cash. | `api/app/services/financing.py` |
| Passport | A summary signed with Ed25519 that a lender checks by QR code. It expires, and the owner can withdraw it. | `api/app/passport.py` |
| Market research | Cited market prices and competitor research, with ways to act on each finding. | `api/app/advisor.py`, `api/app/market.py` |
| Our own models | Hisab-Chat (Qwen3 4B or 1.7B, QLoRA) is tried first when a chat question asks for a figure, and is the backup for advice. Hisab-LM reads a cash entry the phone cannot, once the owner turns on Smart assist. A small intent model runs on the phone. | `ml/hisab_chat/`, `api/app/hisab_hosted.py`, `web/src/localModel.ts` |

There were 953 tests on 24 Nov 2026 (888 backend, 65 frontend), plus real-browser journeys. Details are in [TEST_RESULTS.md](TEST_RESULTS.md).

## 4. How we keep it right

![AI understands, code counts, people decide](diagrams/ai-code-people.png)

![One voice note becomes several records](diagrams/voice-note-checks.png)

- Each draft amount must be one the owner said.
- Each amount of Tk 100 or more in a chat reply must be in the books.
- If no AI answers, the rule reader still makes drafts.
- The audit trail is hash-chained and signed with HMAC.
- Outside AI services see the shop's figures only if the owner allows it.

## 5. System design

![Inside Capzoryx: one voice note through five layers](diagrams/system-design.png)

![Who answers a chat question today](diagrams/model-router.png)

The full description is in [SYSTEM_DESIGN.md](SYSTEM_DESIGN.md).

## 6. Next steps

### 6.1 Order inbox (weeks 1–4)

![Order inbox](diagrams/order-inbox.png)

| Channel | How | What it needs | When |
| --- | --- | --- | --- |
| Android share | The owner shares a chat or screenshot to Capzoryx. The app already has a share target. | Nothing from Meta | Weeks 1–2 |
| Telegram, shop link | Forward to the owner's bot; a product page with an order form | Our own pieces | Weeks 1–2 |
| Facebook page | Messenger Platform webhooks, `pages_messaging` | Meta app review and business verification; a 24-hour reply window | Test page, week 3 |
| WhatsApp | WhatsApp Cloud API | A verified business and number, and paid templates. Most shops use the Business app instead. | After the pilot |

The order inbox tracks courier cash on delivery: the payout date, minus the courier's fee, goes into the radar.

Fake bKash SMS are a known scam against sellers, so payments are checked in four ways:
- only the official sender IDs are accepted;
- payments are matched by TrxID, never by amount alone;
- until a payment is checked, the owner sees "check in your bKash app before delivering";
- later, merchant or payment-gateway notices replace the SMS.

Capzoryx never collects or holds money.

### 6.2 Our own AI (weeks 1–8)

![Own AI stages and model family](diagrams/own-ai-plan.png)

**Stage 0, on the phone (live).** A small intent model (73.7% on the newest held-out set), Tesseract and an on-phone speech pack. Hisab-Tagger (CRF) is built and tested, and will be switched on after a timing test on a mid-range phone.

**Stage 1, server (live).**
- Hisab-Chat: Qwen3-4B or 1.7B with QLoRA, trained on 4,100–6,900 synthetic conversations. It runs on a ZeroGPU Space (Hugging Face PRO) with a free CPU copy.
- Hisab-LM: a Qwen3-1.7B adapter that reads cash entries, on a private Space. It is used once the owner turns on Smart assist; the next version is in training.

**Stage 2, next 8 weeks.**
1. Write a frozen test set of more than 300 sentences by people outside the team, split by task and by script.
2. Compare Hisab-Chat with Llama 3.3 70B and Gemini on that set.
3. Train Hisab-Chat v2 on 4B with cleaner, de-duplicated data.
4. Test Whisper on shop speech and on 8 kHz phone audio.

**Stage 3, after the pilot.**
- An 8B model only if 4B still trails clearly.
- A scale-to-zero GPU, then our own GPU when volume pays for it.
- Learning from owners' corrections, with consent, names removed and versioned data.

**Release gates**, from [HISAB_MODEL_PLAN.md](HISAB_MODEL_PLAN.md):
- Entry-reading models: at least 95% exact amount and direction, 85% exact named party, and zero invented amounts on the frozen test set.
- Hisab-Chat: at least 99% of amounts grounded, and no worse than Llama 3.3 70B on the same set.

Hisab-Chat goes first today without this test. If it fails in week 2, the outside model goes first again.

| Model | Base | Data | Measured by | Status |
| --- | --- | --- | --- | --- |
| Hisab-Chat | Qwen3 1.7B / 4B | Synthetic chats built from our finance code | Amounts grounded, facts recalled, language match, p95 time | Live |
| Hisab-LM | Qwen3-1.7B adapter | 3,600 synthetic prompts; next version in training | Valid output, fields correct, invented numbers | Live, opt-in |
| Hisab-Listen | An existing Bangla Whisper checkpoint | Tens of hours of consented shop recordings | Word errors, amounts heard right, phone audio separately | Planned |
| Hisab-Read | A small open vision model (Qwen2.5-VL 3B class) | About 2,000 labelled printed bills | Fields correct | Planned |
| Search | A ready multilingual embedding model (BGE-M3 class) | None | Retrieval checks | No training |
| Pay-time | The per-customer "usual days late" rule | Invoice history | Fairness check before any lender sees it | Rule, live |

![How the models will be served](diagrams/model-serving.png)

**Serving and cost.**
- An always-on rented 24 GB GPU costs roughly US$300–600 a month. This is an estimate; we will get quotes.
- At low volume, API calls are cheaper. We will switch only when the monthly GPU cost divided by monthly replies is below the API price per reply.

### 6.3 Research desk (weeks 5–6)

![Research desk](diagrams/research-desk.png)

The research desk extends the existing `research_runs` to the owner's own questions. Four rules keep it from making facts up:
1. Every fact is labelled owner, visit, web or estimate. Each estimate shows its assumption.
2. A web figure is kept only if it appears in the fetched page. The page is saved with its link and date.
3. Prices older than 7 days are marked stale.
4. Each report has a cost cap.

Code does all the money sums. If nothing supports an answer, the report says "not known".

### 6.4 Call and SMS line (weeks 7–8, prototype)

![Call line](diagrams/call-line.png)

1. The caller is checked by registered number and a 4-digit PIN.
2. The call goes through the same voice pipeline and checks as the app.
3. Capzoryx reads the entry back, and the owner presses 1 to save.

The questions a gateway engineer would ask are answered in the PDF:
- SMS length: Bangla Unicode allows 70 characters per SMS, and Banglish allows 160.
- Numbers from approved aggregators, sender IDs and consent.
- Testing Whisper on 8 kHz phone audio.
- Signed, idempotent callbacks.
- A first cost estimate of about Tk 43 per active owner a month (SMS, calls and a shared GPU; not the API server, WhatsApp fees or outside AI). This is an assumption to confirm with a gateway.

### 6.5 Supplier link and partner view (after the pilot)

![Supplier link](diagrams/supplier-link.png)

- Shop and supplier confirm the same dues. A due can also be marked disputed.
- The supplier confirms from an SMS or Telegram link and does not need the app.
- Credit terms stay the supplier's decision.
- A partner view lets NGO and microfinance officers see consenting shops heading for a gap.
- Before lenders use any of this, we will check Bangladesh Bank and data protection rules.

## 7. Tools and technologies

**In use today**
- App: React 19, TypeScript, Vite, a service worker for offline typing, Capacitor for Android, PWA share target.
- Backend: Python 3.12, FastAPI, Pydantic, Turso (libSQL), SQLite locally, a background loop with a database lease.
- Our own AI:
  - Hisab-Chat (Qwen3 1.7B/4B, QLoRA) and Hisab-LM (Qwen3-1.7B adapter, opt-in);
  - an on-phone intent model and speech pack;
  - Unsloth, PEFT and Transformers;
  - llama.cpp/GGUF, Gradio on ZeroGPU;
  - Kaggle T4 and a local RTX GPU.
- Outside AI:
  - Whisper large-v3 on Groq;
  - Llama 3.3 70B on Groq, Cerebras and SambaNova;
  - Gemini with Google Search grounding;
  - OpenRouter, Mistral and GitHub Models;
  - Qwen on Groq and Gemini for photos, only with consent;
  - daily budgets per service.
- Channels: Telegram Bot API, Web Push, Firebase Cloud Messaging, email reminders, an SMS forwarder app, a read-only MCP server.
- Security: Ed25519 passport signatures, an HMAC-signed hash-chained audit trail, scrypt, TOTP, encryption per business, rate limits.
- Hosting and quality: Vercel, Render, Hugging Face Spaces, GitHub Actions, pytest, Playwright, an evals suite, the `model_calls` log, UptimeRobot, a secret scan.

**Planned**
- SMS and voice gateway (to choose with our mentor) and Bangla text-to-speech.
- Messenger Platform, WhatsApp Cloud API and courier merchant APIs.
- Hisab-Tagger switched on after a phone timing test.
- vLLM on a rented GPU, a scale-to-zero GPU, a Bangla Whisper fine-tune, a small vision model, BGE-M3 class embeddings.
- Saved source pages, TCB daily market prices and a vector index for the research desk.

## 8. Plan

![Eight weeks, three tracks](diagrams/eight-week-plan.png)

| Weeks | Product | Our own AI | Pilot |
| --- | --- | --- | --- |
| 1–2 | Order inbox v1: share, Telegram, shop link | Frozen test set; score Hisab-Chat against 70B models | Recruit 10–15 shops in Cumilla and Dhaka |
| 3–4 | Payment check, courier cash, Messenger test page | Hisab-Chat v2 (4B, cleaner data) | Set up each shop |
| 5–6 | Research desk v1 on the existing research runs | Whisper on shop and phone audio; consented recordings | Pilot running |
| 7–8 | Call and SMS prototype on a gateway sandbox | Router uses measured results; scale-to-zero GPU trial | Pilot running, weekly visits |

After the pilot, we plan to add:
- the supplier link;
- Hisab-Read;
- an 8B model, only if needed;
- our own GPU, only if it pays.

## 9. How we will know it works

| Measure | Goal for the pilot |
| --- | --- |
| Cash gaps warned at least 7 days early | 8 in 10 |
| Of those, closed without a new loan | 1 in 3 |
| Orders captured from chats with no correction | 9 in 10 |
| Amounts in AI replies that match the books | 99 in 100 |
| Replies from our own models, with no drop in the above | 6 in 10 |
| Owners still using it after 4 weeks | 6 in 10 |

These are targets, not results. With 10 to 15 shops we will report counts (for example, 5 of 6 gaps warned), not percentages.

## 10. After the pilot

These are ideas, not commitments. The order will follow what the pilot shops ask for most.

**Daily work, within six months of the pilot**
- **Stock tied to cash.** A restock should never cause a cash gap. Stock counts would come from orders and bill photos, and the reorder list would wait until the radar shows room.
- **VAT and tax helper.** Owners pay to have a year of receipts sorted. Capzoryx would give monthly sales and purchase totals from the books and a reminder before each return date. The owner or an accountant files.
- **Receipts and polite reminders.** Customers pay sooner when the bill is clear. An SMS receipt would show the shop's own bKash merchant number, so the money goes straight to the shop.
- **Evening cash count.** Small gaps between the drawer and the books add up. The owner counts the drawer at closing, and Capzoryx shows any difference without blaming anyone.

**Reach more owners, six to twelve months**
- **Voice-only mode.** Some owners read very little. Every screen could be heard and answered by voice, with a read-back before anything is saved.
- **More than one shop.** Growing owners open a second outlet or a stall at a fair. One owner would have several shops, one combined cash view and roles per shop.
- **Drafts with no internet.** Power and data drop out, often at the busiest hour. A phone-sized Hisab model would make drafts offline and sync them later.
- **Associations and samities.** Trade bodies and savings groups reach many shops at once. With consent, a leader would see group totals, never one member's books.

**Fair credit and partners, after the first year**
- **A passport a lender acts on.** A record a lender can check is worth more than a well-made PDF. We would start with one microfinance pilot and an agreed data format. The owner shares the passport and can withdraw it.
- **Payments confirmed at the source.** An SMS can be faked. Payments would be confirmed by merchant notices from bKash or Nagad, or from a payment gateway, with the shop's consent.
- **Cash planning inside other apps.** Our read-only MCP server would grow into a partner API, with consent per shop.

Each month we count what pilot owners ask for and what costs them the most time. The top item moves up.

## 11. How Capzoryx could pay for itself

The owner's core app stays free. Each option below is a conversation we want to have during the pilot, not a price we have set.

| Option | Who pays, and why | What we must check |
| --- | --- | --- |
| Partner view | NGOs and microfinance institutions pay per active shop, because they see trouble before an instalment is missed | Whether a field officer actually uses it every week |
| Supplier plan | Distributors pay for one view of dues across all their shops | Whether shops agree to link |
| Inside a bank or wallet app | A bank or MFS licenses cash planning for its merchants | Data rules, and who owns the customer |
| Lender referral | A lender pays when a passport leads to a loan | Bangladesh Bank rules. The fee is shown to the owner and never changes how loans are ranked. |

**What the pilot must show**

| We assume that… | How we will check |
| --- | --- |
| owners will record by voice most days | entries per active day, per shop |
| owners act on a warning | how many rescue plans are followed |
| our model can match the 70B models in Bangla money talk | the frozen test set in week 2 |
| a partner will pay for the view | three meetings with NGOs or microfinance institutions during the pilot |
| customer chats can be read within Meta's rules | the Messenger test page from week 3 |

**What we will not do**

- hold, move or collect anyone's money
- lend money ourselves
- sell or share an owner's data without their consent
- rank a lender higher because it pays us
- message a customer unless the owner presses send
- let AI decide an amount on its own

If the pilot shows that owners use Capzoryx daily and one partner is willing to pay, we grow shop by shop through that partner. If not, we fix what the owners tell us before adding the ideas above.

## 12. Risks

- **AI gets a number wrong.** AI does no arithmetic. Amounts in replies are checked against the books, and every draft needs the owner's confirmation.
- **Fake payment messages.** We accept only official sender IDs, match by TrxID, and show "check your bKash app" until a payment is confirmed.
- **Privacy.** Data is encrypted per business. Sharing needs consent and can be withdrawn.
- **Our own models are not good enough yet.** Hisab-Chat has only been tested on synthetic data. If it loses on the real-speaker test set, the outside model goes first again.
- **Meta approval or gateway contracts take long.** Order inbox v1 needs neither, and the phone line starts on a sandbox.
- **Costs grow with users.** Every service has a daily budget, and the books and forecasts work with no AI at all.

## 13. Questions for our mentor

1. We plan the order inbox first. Do you agree, and what would you cut from the eight weeks?
2. For the call and SMS line, which gateway setup, sender IDs and consent rules should we plan for from day one? Is there a sandbox we could use?
3. For payment confirmation, is a merchant or payment-gateway notice realistic for small shops, or should we keep improving the SMS checks?
4. For our own models, should we use a scale-to-zero GPU, a rented GPU or our own card?
5. What would make a supplier, NGO or bank trust the passport enough to act on it?
6. Who could help us run a pilot with 10 to 15 real shops?
