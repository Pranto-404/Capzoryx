# Working on Capzoryx

Instructions for AI coding agents and new contributors. People should also read [CONTRIBUTING.md](CONTRIBUTING.md).

## What must stay true

1. **AI reads words, code does sums.** Never let a model produce a balance, forecast, loan cost or tax figure. Add a function in `api/app/services/` and call it.
2. **Nothing is saved or approved by a model.** Models return drafts. A person confirms. The invoice agent may prepare a payment proposal, which a person approves. Do not add a tool that approves or pays to the agent, or any writing tool to the MCP server.
3. **Money is integers** in the currency's smallest unit (`amount_minor`). No floats.
4. **Postings are append-only.** A correction adds an entry.
5. **Every amount in a model reply is checked** by `grounded()` and every reply by `blocked()` in `api/app/chat/llm.py`. Do not bypass them.
6. **Outside AI sees the shop's figures only with consent.** Public guide passages may be sent; facts may not.
7. **No invented facts.** Docs, demos and answers claim only what the code does. Label estimates and planned work.
8. **Do not load-test the live service.** It runs on a small plan.

## Where things are

| Need | Look in |
| --- | --- |
| Chat routing: what answers a message | `api/app/chat/brain.py` (`_decide`) |
| Understanding typos, Banglish and dates | `api/app/chat/understand.py` |
| Model chain and reply checks | `api/app/chat/llm.py` |
| Prompts | `api/app/chat/prompts.py`, one persona for every model |
| Guide search (RAG) | `api/app/knowledge/` |
| Questions across linked records | `api/app/chat/links.py` |
| Forecast, loans, radar, credit checks | `api/app/services/` |
| MCP server and lender keys | `api/app/mcp_read.py`, `api/app/lender_access.py` |
| Public documentation page | `docs/site/index.md`, built by `scripts/build_docs.py` |

## Common changes

- **Edit a guide article:** change `api/app/knowledge/articles/*.md`, then run `python -m api.app.knowledge.build` (needs a local Ollama with `gemma3:4b` and `bge-m3`) and `python -m evals.knowledge`.
- **Change a prompt or the model chain:** run `python -m evals.models --models gemma3:4b llama3.2` before and after, and read the failed replies.
- **Change the docs page or an evaluation report:** run `python scripts/build_docs.py`. A test fails if the page is stale.
- **Add interface text:** use the translation helper in `web/src/i18n.tsx` and add the Bangla text in `web/public/locales/bn.json`.

## Check before a pull request

```
python -m pytest api/tests -q
npm run build --prefix web
npm test --prefix web
python scripts/security_scan.py
python -m evals.run --suite smoke
python scripts/build_docs.py --check
```

Write like a person: short sentences, plain words, no marketing adjectives. Replies to owners are in their own language and script.
