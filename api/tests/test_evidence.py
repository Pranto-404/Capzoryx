"""The evidence list for judges must point at files that exist and say no more than was checked."""
import json
import re

from scripts.build_evidence import OUT, ROOT, STATUSES, digest
from scripts.business_scenarios import scenarios, share, table, year

DATA = json.loads(OUT.read_text(encoding='utf8'))


def test_every_claim_points_at_something_real():
    ids = [r['requirement_id'] for r in DATA['records']]
    assert len(ids) == len(set(ids)) and all(i.startswith('LOCAL-') for i in ids)
    for r in DATA['records']:
        source = (ROOT / r['source']).read_text(encoding='utf8')
        assert not r['symbol'] or re.search(rf"(?:def|class|function) {r['symbol']}\b", source), r['requirement_id']
        assert re.fullmatch('[0-9a-f]{40}', r['commit_sha']) and r['commit_sha'] in r['source_url']
        assert (ROOT / r['evidence']).is_file() and r['limitations'] and r['status'] in STATUSES
        if r['evidence'].endswith('.json'):
            assert r['evidence_sha256'] == digest(r['evidence']), f"{r['evidence']} changed: run python scripts/build_evidence.py"


def test_a_status_never_says_more_than_the_run():
    for r in DATA['records']:
        assert (r['status'] in ('TESTED', 'DEMONSTRATED')) == bool(r['run'])
        assert not r['run'] or (r['run']['passed'] and r['test_command'])
        assert all((ROOT / p).is_file() for p in re.findall(r'\S+\.(?:py|cjs)', r['test_command'] or ''))
        assert r['status'] != 'CUSTOMER_VALIDATED' and r['review'] == 'PENDING', 'needs a named person outside the team'


def test_the_business_sums_match_the_page_and_never_divide_by_nothing():
    assert table() in (ROOT / 'docs/judging/COMMERCIAL_READINESS.md').read_text(encoding='utf8')
    assert share(1, 0) is None and scenarios()['Conservative'][0]['gross_margin_pct'] is None
    first = scenarios()['Base'][1]
    assert first['revenue'] == 3_000 * 60 * 12 and first['new_shops'] == 3_000 - 210
    free = year(100, 0, dict(monthly_fee=0, churn=0, ai_per_shop=1, support_hours=0, new_shop_cost=0), 0)
    assert free['gross_margin_pct'] is None and free['shops_to_cover_hosting'] is None and free['months_to_win_back'] is None


def test_links_in_the_judging_folder_open():
    for page in (ROOT / 'docs/judging').glob('*.md'):
        for target in re.findall(r'\]\((?!https?:|#)([^)#]+)', page.read_text(encoding='utf8')):
            assert (page.parent / target).exists(), f'{page.name}: {target}'
