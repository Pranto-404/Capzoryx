"""Research mode: where each part of a long answer comes from, and what never leaves."""
import pytest

from api.app import market
from api.app.chat import llm, research
from api.tests.test_accounts import world  # noqa: F401
from api.tests.test_business import IDENTITY
from api.tests.test_chat_llm import providers, route  # noqa: F401
from api.tests.test_owner_questions import shop  # noqa: F401

PAGE = {'url': 'https://www.bb.org.bd/sme', 'title': 'Bangladesh Bank SME credit'}


def web(line='FINDING: The central bank refinance scheme for small firms was extended in 2025.'):
    return {'candidates': [{'content': {'parts': [{'text': line + '\nFINDING: A claim no page supports.'}]}, 'groundingMetadata': {
        'groundingChunks': [{'web': {'uri': PAGE['url'], 'title': PAGE['title']}}],
        'groundingSupports': [{'segment': {'text': line.split(': ', 1)[1]}, 'groundingChunkIndices': [0]}]}}]}


@pytest.fixture
def ask(shop, world, monkeypatch):  # noqa: F811
    c, _ = world
    sent = []
    monkeypatch.setattr(market, 'research_service', lambda: True)
    monkeypatch.setattr(market, 'call_research', lambda prompt: sent.append(prompt) or web())

    def allow():
        c.post('/api/business/step/identity', json=IDENTITY).raise_for_status()
        assert c.post('/api/business/step/consent', json={'external_research': True}).status_code == 200
    return lambda text: c.post('/api/chat/research', json={'text': text}).json(), allow, sent


def test_without_a_model_the_notes_are_shown_with_their_sources(ask):
    said = ask[0]('When will my cash run out?')
    assert said['text'].startswith('## What your records show') and '2,02,000' in said['text']
    assert said['web'] == 'off' and not ask[2] and {s['kind'] for s in said['sources']} >= {'books'}


def test_the_web_gets_the_question_without_names_or_amounts(ask):
    ask[1]()
    said = ask[0]('Karim owes me 600,000 taka and Padma wants her money. Which SME loan scheme can help?')
    assert said['web'] == 'used' and 'refinance scheme' in said['text'] and 'no page supports' not in said['text']
    assert dict(kind='web', **PAGE) in [dict(s) for s in said['sources']]
    prompt = ask[2][-1].lower()
    assert 'loan scheme' in prompt
    assert not any(word in prompt for word in ('karim', 'padma', '600'))


def test_orders_are_still_answered_by_code(ask):
    ask[1]()
    ask[2].clear()
    said = ask[0]('approve the Padma bill')
    assert said['sources'] == [] and not ask[2] and said['text']


def test_lines_with_an_unknown_amount_are_removed():
    facts, question = 'Balance 150,000. Karim owes 600,000.', 'what now'
    answer = 'You have **150,000**.\n\n## Why\n- Karim owes 600,000.\n- Rent is 75,000.\n\n## Extra\n- You could borrow 900,000.\n\n## Steps\n1. Call Karim.\n2. Wait.\n3. Check in 2026.'
    kept = llm.grounded_lines(answer, facts, question)
    assert '75,000' not in kept and '900,000' not in kept and '## Extra' not in kept and '600,000' in kept and '2026' in kept
    assert llm.grounded_lines('Pay 900,000.\nThen 800,000.', facts, question) == ''


def test_a_long_message_is_read_and_a_new_chat_forgets(shop, world):  # noqa: F811
    c, _ = world
    long = 'I run a small shop and many things worry me these days. ' * 6 + 'When will my cash run out?'
    assert c.post('/api/chat/message', json={'text': long}).status_code == 200
    assert c.post('/api/chat/forget', json={}).json()['cleared']
    assert research.AMOUNT.sub('x', 'pay ১২,০০০ or 01712345678') == 'pay x or x'
