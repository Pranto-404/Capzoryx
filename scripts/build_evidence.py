"""Run the checks behind each claim and write docs/judging/EVIDENCE_MANIFEST.json.

    python scripts/build_evidence.py

It takes a few minutes. The browser walk needs a built website (npm run build --prefix web) and, without Playwright's own browser, CHROMIUM_PATH.
A record is TESTED only when its command passed in this run. Requirement ids start with LOCAL because they are ours, not the organiser's.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'docs/judging/EVIDENCE_MANIFEST.json'
REPO = 'https://github.com/Pranto-404/Capzoryx/blob/'
STATUSES = {'IMPLEMENTED': 'Built and in use; this record has no automatic check of its own',
            'TESTED': 'The command beside it passed at the commit shown',
            'DEMONSTRATED': 'A script walked through it in a real browser and the pictures were looked at',
            'CUSTOMER_VALIDATED': 'A real customer confirmed it. No record has this status',
            'PLANNED': 'Not built or not started', 'INSUFFICIENT_EVIDENCE': 'We cannot support this claim yet'}
MADE_UP = 'Shops and people in the tests are made up'


def tests(*names):
    return 'python -m pytest ' + ' '.join(f'api/tests/test_{n}.py' for n in names) + ' -q'


# id, challenge, claim, wanted status, source file, name in that file, evidence file, command, kind of data, limits
RECORDS = [
    ('2.4-FORECAST', '2.4', '7 and 30-day usual-trade forecast, scored against two simple methods', 'TESTED', 'api/app/services/outlook.py', 'outlook', 'evals/results/finsphere_forecast.json', 'python -m evals.forecast', 'REAL_AND_SYNTHETIC',
     ['The one real shop is a UK online shop and has sales only', 'On ordinary shops it is about as good as a daily average; it wins when trade changes', 'No cash results from a shop in Bangladesh']),
    ('2.4-READINESS', '2.4', 'No 7-day view before 35 days of records and no 30-day view before 93', 'TESTED', 'api/app/services/outlook.py', 'kept_since', 'api/tests/test_finsphere.py', tests('finsphere'), 'SYNTHETIC', [MADE_UP]),
    ('2.4-NEED', '2.4', 'The amount short, the first and the worst day, in four views', 'TESTED', 'api/app/services/capital.py', 'peak', 'api/tests/test_capital.py', tests('capital'), 'SYNTHETIC', [MADE_UP, 'It counts only what is written down and what is usual']),
    ('2.4-OPTIONS', '2.4', 'Collect early, pay later, wait or split a purchase, then the smallest loan that still helps', 'TESTED', 'api/app/services/capital.py', 'assess', 'api/tests/test_capital.py', tests('capital'), 'SYNTHETIC',
     ['The owner says which bill can wait; the app does not ask the supplier', 'Loan offers are typed in by the owner']),
    ('2.4-LOAN-COST', '2.4', 'True yearly cost of an offer, checked against hand-worked cases', 'TESTED', 'api/app/services/financing.py', 'effective_annual_rate_bps', 'api/tests/test_financing.py', tests('financing', 'financing_fuzz'), 'SYNTHETIC', ['It compares offers and does not arrange a loan']),
    ('2.4-FOLLOW-UP', '2.4', 'Accepting a plan writes follow-ups once and moves no money', 'TESTED', 'api/app/capital.py', 'accept', 'api/tests/test_capital.py', tests('capital'), 'SYNTHETIC', [MADE_UP]),
    ('2.4-JOURNEY', '2.4', 'The cash gap page works from question to follow-up on a computer and a phone, in English and Bangla', 'DEMONSTRATED', 'web/src/CashGap.tsx', 'CashGap', 'scripts/check_capital_browser.cjs', 'node scripts/check_capital_browser.cjs', 'SYNTHETIC', ['A script used it, not a shop owner']),
    ('2.4-IMPORT', '2.4', 'Bank statement and CSV journal import, reconciled and saved all or nothing', 'TESTED', 'api/app/statements.py', 'confirm_all', 'api/tests/test_data_quality.py', tests('data_quality', 'statements'), 'SYNTHETIC', ['A file has to be exported first; nothing connects to accounting software', 'No file from a real bank was used']),
    ('2.4-SCREENING', '2.4', 'Five plain checks and a band as a screening aid, treated alike across kinds of shop', 'TESTED', 'api/app/services/credit.py', 'credit_profile', 'evals/results/finsphere_credit.json', 'python -m evals.credit', 'SYNTHETIC', ['The 600 shops and their repayments are made up, so this is not creditworthiness', 'No real repayment records']),
    ('2.4-CONSENT', '2.4', 'A lender sees totals only after the owner agrees, until a date, and the owner can stop it', 'TESTED', 'api/app/lender_access.py', None, 'api/tests/test_lender_access.py', tests('lender_access', 'organisations'), 'SYNTHETIC', ['No lender uses it yet']),
    ('2.2-WATCH', '2.2', 'Seven rules find odd entries; precision and recall are measured', 'TESTED', 'api/app/services/watch.py', None, 'evals/results/finsphere_money_watch.json', 'python -m evals.money_watch', 'SYNTHETIC', ['One flag in three is honest trade', 'Small daily theft is not found']),
    ('2.5-NAMES', '2.5', 'Payee names compared with the United Nations list', 'TESTED', 'api/app/services/names.py', None, 'evals/results/finsphere_name_check.json', 'python -m evals.name_check', 'REAL_AND_SYNTHETIC', ['One list, refreshed by hand', 'No match is not a clearance']),
    ('AI-DRAFTS', 'AI', 'One voice note becomes separate drafts that a person checks', 'TESTED', 'api/app/voice_batch.py', None, 'api/tests/test_voice_batch.py', tests('voice_batch'), 'SYNTHETIC', ['Real speech has not been measured']),
    ('AI-GUARD', 'AI', 'A reply with an amount that is not in the books is dropped', 'TESTED', 'api/app/chat/llm.py', 'grounded', 'api/tests/test_chat_llm.py', tests('chat_llm', 'adversarial_release'), 'SYNTHETIC', ['It checks amounts, not the meaning of a sentence']),
    ('AI-MODELS', 'AI', 'Eight models compared on the same 60 cases, our own among them', 'IMPLEMENTED', 'evals/models.py', None, 'evals/results/models.json', None, 'SYNTHETIC', ['Run on 13 December 2026 on one computer with a graphics card; not run again here', 'We wrote the cases']),
    ('GOV-TENANT', 'Governance', 'One shop cannot open another shop by its ids', 'TESTED', 'api/app/routes.py', 'principal', 'api/tests/test_access_sweep.py', tests('access_sweep', 'security_hardening'), 'SYNTHETIC', ['Our own tests; no outside security review']),
    ('GOV-AUDIT', 'Governance', 'Money entries are only added, and the signed history shows a change', 'TESTED', 'api/app/security.py', 'audit', 'api/tests/test_audit_checkpoint.py', tests('audit_checkpoint', 'security_execution'), 'SYNTHETIC', ['The team holds the signing key']),
    ('GOV-MCP', 'Governance', 'Outside AI tools can read with a token the owner gives, and cannot write', 'TESTED', 'api/app/mcp_read.py', 'rpc', 'api/tests/test_read_mcp.py', tests('read_mcp'), 'SYNTHETIC', ['An outside tool sees what the owner shares with it']),
    ('GOV-RESTORE', 'Governance', 'A copy of the database brings back the same balance and verified history', 'TESTED', 'api/app/database.py', None, 'api/tests/test_restore_drill.py', tests('restore_drill', 'key_versions'), 'SYNTHETIC', ['A local file database, not the hosted one']),
    ('BIZ-MODEL', 'Business', 'Three-year sums from stated assumptions', 'PLANNED', 'scripts/business_scenarios.py', 'scenarios', 'docs/judging/COMMERCIAL_READINESS.md', None, 'ASSUMPTIONS', ['Nobody has paid']),
    ('BIZ-PILOT', 'Business', 'Pilot with 10 to 15 shops and one organisation', 'PLANNED', 'docs/judging/COMMERCIAL_READINESS.md', None, 'docs/judging/COMMERCIAL_READINESS.md', None, 'NONE', ['Not started']),
    ('BIZ-REPAYMENT', '2.4', 'The bands predict real repayment', 'INSUFFICIENT_EVIDENCE', 'api/app/services/credit.py', 'credit_profile', 'docs/judging/VALIDATION_REPORT.md', None, 'NONE', ['We have no real repayment records']),
    ('2.4-VENDORS', '2.4', 'Direct links to accounting software', 'PLANNED', 'api/app/services/statements.py', None, 'docs/FINSPHERE.md', None, 'NONE', ['Only file import exists']),
]


def digest(path):
    return hashlib.sha256((ROOT / path).read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def line_of(path, name):
    if not name:
        return None
    found = re.search(rf'^(?:export )?(?:async )?(?:def|class|function) {re.escape(name)}\b', (ROOT / path).read_text(encoding='utf8'), re.M)
    if not found:
        raise SystemExit(f'{name} is not in {path}')
    return (ROOT / path).read_text(encoding='utf8')[:found.start()].count('\n') + 1


def run(command):
    began = datetime.now(timezone.utc)
    done = subprocess.run([sys.executable if p == 'python' else p for p in command.split()], cwd=ROOT, env={'PYTHON': sys.executable} | os.environ,
                          capture_output=True, text=True, encoding='utf8', errors='replace')
    lines = [x for x in done.stdout.splitlines() if x.strip()]
    said = lines[-1].strip('= ') if 'pytest' in command and lines else 'passed'
    return dict(ran_at=began.isoformat(timespec='seconds'), passed=done.returncode == 0, result=said if done.returncode == 0 else 'FAILED'), done.stdout[-1500:] + done.stderr[-1500:]


def main():
    commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
    lines = {r[0]: line_of(r[4], r[5]) for r in RECORDS}  # a wrong name stops here, before the long part
    commands = sorted({r[7] for r in RECORDS if r[7]})
    with ThreadPoolExecutor(6) as pool:
        ran = dict(zip(commands, pool.map(run, commands)))
    broken = [c for c, (r, _) in ran.items() if not r['passed']]
    for c in broken:
        print('FAILED:', c, ran[c][1], sep='\n')
    if broken:
        return 1
    out = []
    for key, challenge, claim, status, source, name, evidence, command, kind, limits in RECORDS:
        line = lines[key]
        out.append(dict(requirement_id='LOCAL-' + key, challenge_id=challenge, claim=claim, status=status, commit_sha=commit, source=source, symbol=name,
                        source_url=f'{REPO}{commit}/{source}' + (f'#L{line}' if line else ''), evidence=evidence, evidence_sha256=digest(evidence), test_command=command,
                        run=ran[command][0] if command else None, dataset=dict(kind=kind, version=digest(evidence)[:12] if kind != 'NONE' else None), limitations=limits, review='PENDING'))
    head = dict(about='Our own list of claims and the proof behind each. The ids are ours, not the organiser’s. No outside person has reviewed it.',
                generated_at=datetime.now(timezone.utc).isoformat(timespec='seconds'), statuses=STATUSES, records=out)
    OUT.write_text(json.dumps(head, ensure_ascii=False, indent=1) + '\n', encoding='utf8', newline='\n')
    print(f'{len(out)} records, {len(commands)} commands passed')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
