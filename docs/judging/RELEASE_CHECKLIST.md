# Release checklist

| Step | How |
| --- | --- |
| 1. Tests | The commands in [VALIDATION_REPORT.md](VALIDATION_REPORT.md). A skipped test does not count as a pass |
| 2. Look at the screens | Every changed page, on a computer and a phone, in English and Bangla |
| 3. Evidence | Commit, run `python scripts/build_evidence.py`, then `python scripts/build_docs.py`, and commit the results |
| 4. Pull request | Files, features, figures before and after, tests, gaps, how to go back |
| 5. CI | Every job green. Then merge |
| 6. API first | Render builds the merge. `/api/health` answers and the API lists the new routes |
| 7. Website | Vercel builds the merge. The name of the `index-*.js` file has changed |
| 8. Live look | Demo page, lender sample, guide, sign-in page and a signed-in look, reading only. No load test on the live site |

## Going back

**This release** adds the cash gap page, all-or-nothing imports and the record check. It adds no database table and changes none.

- Gap follow-ups use the task list that exists already. **The earlier page would show every open one as "Collect …", even a bill to pay later.** Before putting it back, set
  the others aside: `UPDATE copilot_tasks SET status='dismissed' WHERE status='open' AND kind<>'collect_early'`.
- Imported rows are ordinary cash entries. The earlier version reads them and counts them in the balance.
- So the earlier website and API can be put back together: website in Vercel, API in Render. Put both back, because the new page calls new routes.
- For a problem in one tool, the owner can pause it in **Settings → Data & workspaces → Workspace features** instead.

If the earlier version cannot read the money history, freeze writing and fix forward. [INCIDENT.md](../INCIDENT.md) has the steps.

## What a release does not prove

It is not an approval by a regulator, a bank or an outside reviewer.
