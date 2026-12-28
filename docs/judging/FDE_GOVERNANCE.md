# Governance: safety, running it, and getting it back

A checklist against the framework's governance questions. It is not a score, a certificate or an outside review.

## Safety (G1 to G3)

| Risk | What stands in the way | Test |
| --- | --- | --- |
| One shop opens another's books | Every request is tied to the signed-in shop. A test tries other shops' ids on the routes | `test_access_sweep.py` |
| A model moves money | No tool can pay or approve. A person does both | `test_security_execution.py` |
| A model invents an amount | A reply with an amount that is not in the books is dropped | `test_chat_llm.py` |
| Someone edits history | Entries are only added. Each audit line is signed over the one before | `test_audit_checkpoint.py` |
| An outside AI tool writes | The MCP door has read tools only, and the owner can cancel its token | `test_read_mcp.py` |
| A lender keeps looking | Sharing ends on its date or when the owner stops it. Each look is logged | `test_lender_access.py` |
| Half an import is saved | A file is saved all or nothing, with its fingerprint in the audit | `test_data_quality.py` |

Customer names are sealed with the shop's own key. Clearing a shop erases them. [SECURITY_REVIEW.md](../SECURITY_REVIEW.md) lists what we tried,
what broke and what is still open.

## Running it (G4, G5)

- Every change goes through a pull request. Tests, browser checks, a secret scan and a dependency check must pass.
- `/api/health` tells an uptime monitor if the service is up. Failed model calls are logged by name and reason, without the owner's words.
- An owner can pause a tool for their shop. The operator can freeze all writing and leave reading on.
- [INCIDENT.md](../INCIDENT.md) says what to do when a key leaks or a release goes wrong.
- `test_restore_drill.py` copies a database, damages the original, puts the copy back, and checks the balance, the signed history and the sign-in.

Targets we propose for a pilot. They are not promises and have not been measured on the live site:

| Target | Proposed |
| --- | --- |
| Available in a month | 99.5% |
| 95 of 100 pages of figures answer within | 2 seconds |
| Copy of the hosted database, and a restore tried | Every day; every month |

## Cost and growth (G6, G7)

The live service runs on a small plan and we do not load-test it. [VALIDATION_REPORT.md](VALIDATION_REPORT.md) has a local test with thirty shops at once.
A larger plan, a paid database and a measured load test come before any promise to an organisation.

We hold no lending licence and no approval from a regulator or a bank. A lawyer has to confirm the rules on credit information before the paid stage.
