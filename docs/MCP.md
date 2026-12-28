# Read-only access from an MCP client

In Settings, a workspace owner can create a read-only token. The token is shown once, expires after 90 days and can be revoked in Settings. Keep it in the MCP client’s secret store. Each token belongs to the issuing workspace.

For Streamable HTTP, use the endpoint displayed in Settings with an `Authorization: Bearer <token>` header. The server provides `cash_balance`, `cash_forecast` and `open_supplier_bills`. Each amount uses the currency’s integer minor units. Source references and supplier text carry an explicit untrusted-data marker.

For an MCP client supporting stdio, launch `python scripts/mcp_stdio.py` from the repository checkout with the pinned API dependencies installed. Set `CAPZORYX_MCP_URL` to the displayed endpoint and `CAPZORYX_MCP_TOKEN` through the client’s environment or secret store. The bridge uses HTTPS for remote endpoints.

## Lender access (banks and SME foundations)

An owner can also share a credit screening view with a lender. In Settings → Connections → **Share with a lender**, the owner types the lender's name, picks what it may see and sets how long access lasts (1 to 90 days). The lender gets a `czl_` key. It is shown once and stored only as a SHA-256 hash. The owner can see when the lender last looked and can stop access at any time. Removing or demoting the owner, the owner leaving, or clearing the workspace ends every grant that owner made.

The owner sends the lender one link, `https://capzoryx.vercel.app/lender#czl_…`. It opens a page a loan officer can read and print, with no software to install. The key sits after the `#`, so browsers never send it to a server in the address, and the page removes it from the address bar at once.

### The lender desk

`/lender` also holds many shops side by side. A loan officer pastes the links, types a loan amount, a yearly rate and the months to repay, and each shop gets one answer:

| Answer | Rule |
| --- | --- |
| Fits | The instalment is at most 40% of the average monthly surplus, the band is A or B, and there is no warning |
| Look closer | The average surplus covers the instalment, but there is less room, a lower band, or a warning: cash may run short within 30 days, no entry for over 14 days, or a history that fails its check |
| Too big | The average surplus does not cover the instalment |
| Too early | Fewer than three full months of records |
| Not shown | The owner did not share the credit summary, or the books are not in BDT |

The desk also shows in how many full months the surplus would have covered the instalment, and the largest loan that stays inside the safe instalment. It needs no account: the keys stay in the open tab, or on that computer if the officer ticks **Remember this list**. Once an owner stops access, or the access ends, the next load of the desk shows no figures for that shop. Shops appear only when their owner sends a link; there is no directory of shops to browse. `/lender#sample` opens the desk with six made-up shops.

### The organisation desk

A bank or SME foundation that works with many shops can open an account at `/partner`. It gets one request link for all applicants, so no keys are passed around by hand. The shop owner signs in, sees the organisation's name with a note that Capzoryx has not checked it, picks the views and the days, and agrees. The shop then appears on the desk with the same answers as above. Officers join by a one-use invitation, and an admin can demand two-step sign-in. Both sides can see who read a report and when. The owner stops access in the same place as for any lender.

Banks with their own software can use the key directly. It works in two places and nowhere else in the API:

- `POST /api/mcp` (Streamable HTTP, `Authorization: Bearer czl_…`). `tools/list` shows only the views the owner shared.
- `GET /api/lender/v1/profile` (same header), for loan systems that do not speak MCP. It returns every shared view in one JSON object.

| Tool / key | What it contains |
| --- | --- |
| `credit_profile` | The balance, averages over the full months on record, five checks with the rule behind each, a screening band, a 30-day forecast and a suggested instalment ceiling. Bill totals are left out; they have their own switch |
| `monthly_cash_flow` | Money in and out for up to 12 months. A month with 1 or 2 entries shows no amounts, so single transactions cannot be read from it |
| `obligations` | Totals of open and overdue supplier bills, plus receivables the owner has entered, labelled unverified |
| `verification` | Whether the audit chain verified, an approximate record count and how fresh the records are |

**Bands:** A means all five checks pass, B four, C two or three, D one or none. N means there are fewer than three full months of records, and no instalment ceiling is given. The five checks are:

1. Receipts vary by no more than 35% from month to month, or the cash in hand covers the shop's worst dry spell.
2. The average month brings in more than it spends.
3. At most one full month spent more than it took in, or the cash in hand covers the shop's worst dry spell. Months with no entries count as empty months.
4. The 30-day forecast stays above the owner's cash reserve. This forecast uses only recorded cash and bills. Money customers owe is the owner's own claim, so it is left out.
5. Overdue supplier bills come to less than 10% of an average month's spending.

The view never contains counterparty names, bill numbers, notes or single transactions. It is a screening aid, not a credit score or a lending decision. Check it against bank statements before lending.

**Load on the database:** answers come from `read_cache`. The figures are stored with the data version they came from: the dataset checksum, the newest audit hash, the postings count, the reserve and the Dhaka date. When none of these has changed, a call needs four single-row lookups plus a check of the audit events since the last signed checkpoint. It does not rebuild the books. A full verified rebuild still runs at least every 15 minutes. Each lender key is limited to 60 calls a minute.
