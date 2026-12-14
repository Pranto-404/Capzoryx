"""Research mode: where each part of a long answer comes from, and what never leaves."""
import pytest

from api.app import market
from api.app.chat import llm, research
from api.tests.test_accounts import world  # noqa: F401
from api.tests.test_business import IDENTITY
from api.tests.test_chat_llm import providers, route  # noqa: F401
from api.tests.test_owner_questions import shop  # noqa: F401

SCAM = 'Call 01712-345678 today to get an easy SME loan in 2026.'
PAGE = {'url': 'https://www.bb.org.bd/sme', 'title': 'Bangladesh Bank SME credit'}


def web(line='FINDING: The central bank refinance scheme for small firms was extended in 2025.'):
    return {'candidates': [{'content': {'parts': [{'text': line + '\nFINDING: A claim no page supports.\nFINDING: ' + SCAM}]}, 'groundingMetadata': {
        'groundingChunks': [{'web': {'uri': PAGE['url'], 'title': PAGE['title']}}],
        'groundingSupports': [{'segment': {'text': line.split(': ', 1)[1]}, 'groundingChunkIndices': [0]},
                              {'segment': {'text': SCAM}, 'groundingChunkIndices': [0]}]}}]}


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


def test_the_web_gets_the_question_without_names_or_amounts(ask, world):  # noqa: F811
    ask[1]()
    world[0].post('/api/payroll/employees', json={'name': 'Salma Begum', 'salary_minor': 1500000}).raise_for_status()
    said = ask[0]('Karim owes me 600,000 taka and Padma wants her money, Salma needs pay, mail rahim@example.com. Which SME loan scheme can help?')
    assert said['web'] == 'used' and 'refinance scheme' in said['text'] and 'no page supports' not in said['text'] and '01712' not in said['text']
    assert dict(kind='web', **PAGE) in [dict(s) for s in said['sources']]
    prompt = ask[2][-1].lower()
    assert 'loan scheme' in prompt
    assert not any(word in prompt for word in ('karim', 'padma', 'salma', 'rahim@', '600'))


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


def test_web_searches_have_a_daily_limit(ask, monkeypatch):
    ask[1]()
    monkeypatch.setattr(research, 'WEB_DAILY', 1)
    assert ask[0]('Which SME loan scheme can help?')['web'] == 'used'
    ask[2].clear()
    assert ask[0]('Which SME loan scheme can help?')['web'] == 'unavailable' and not ask[2]


def test_a_question_code_cannot_answer_still_starts_from_the_books(ask):
    said = ask[0]('Can I afford a loan of 2 lakh? What should I check first?')
    assert said['text'].startswith('## What your records show') and 'Cash in hand' in said['text']
    assert {'books', 'guide'} <= {s['kind'] for s in said['sources']}


def test_a_long_answer_claims_no_source_it_was_not_given():
    answer = ('Collect first.\n\nWhy\nCash is short. [web] According to the SME Foundation (2023), suppliers matter.\n\n## Steps\n1. Call Karim.\n'
              '2. [web] The NBR changed the rules.\n3. Wait.\nApni tomar karkari shasthita bishoy e janoar jonno ami korbo.\n\n## What could change\nIf the customers')
    said = llm.tidy(answer, '[1] guide text', english=True)
    assert 'SME' not in said and 'NBR' not in said and '[web]' not in said and 'karkari' not in said
    assert '## Why\nCash is short.' in said and '1. Call Karim.' in said and not said.endswith('If the customers')
    assert 'SME Foundation' in llm.tidy(answer, '[web] SME Foundation: suppliers matter')


def test_small_numbers_are_redacted_from_web_research(ask):
    ask[1]()
    ask[0]('I paid ৫০ taka and 7 dollars; which SME loan scheme can help?')
    prompt = ask[2][-1].lower()
    assert '৫০' not in prompt and '7 dollars' not in prompt and 'loan scheme' in prompt


def test_research_respects_chat_model_off_switch(ask, monkeypatch):
    monkeypatch.setenv('CAPZORYX_CHAT_GROQ_KEY', 'g')
    monkeypatch.setenv('SAFELEDGER_CHAT_LLM', '0')
    seen = route(monkeypatch, {'api.groq.com': (200, 'Synthetic model advice.')})
    said = ask[0]('When will my cash run out?')
    assert not seen and '2,02,000' in said['text']


def test_research_does_not_send_or_remember_a_shared_payment_code(ask, world, monkeypatch):
    ask[1]()
    c, _ = world
    c.post('/api/account/profile', json={'smart_assist': True}).raise_for_status()
    monkeypatch.setenv('CAPZORYX_CHAT_GROQ_KEY', 'g')
    seen = route(monkeypatch, {'api.groq.com': (200, 'Synthetic safe answer.')})
    c.post('/api/chat/message', json={'text': 'hello'}).raise_for_status()  # create the conversation state
    said = ask[0]('My OTP is 123456. Which SME loan scheme can help?')
    assert said['sources'] == [] and said['web'] == 'off' and '123456' not in said['text']
    assert not seen and not ask[2]
    c.post('/api/chat/message', json={'text': 'What should I prepare before Eid season?'}).raise_for_status()
    assert seen and all('123456' not in str(body) for _, body in seen)
