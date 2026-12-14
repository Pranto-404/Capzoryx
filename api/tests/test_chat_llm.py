import json

import httpx
import pytest

from api.app.chat import llm


@pytest.fixture(autouse=True)
def providers(monkeypatch):
    llm._cooldown.clear()
    monkeypatch.delenv('SAFELEDGER_LLM_API_KEY', raising=False)
    for p in llm.PROVIDERS:
        for field in ('URL', 'KEY', 'MODEL'):
            monkeypatch.delenv(f'CAPZORYX_CHAT_{p.name.upper()}_{field}', raising=False)
    yield
    llm._cooldown.clear()


def route(monkeypatch, answers):
    seen = []

    def fake(request):
        host = request.url.host
        body = json.loads(request.content)
        seen.append((host, body))
        status, text = answers[host]
        return httpx.Response(status, json={'choices': [{'message': {'content': text}}]})
    monkeypatch.setattr(llm, 'TRANSPORT', httpx.MockTransport(fake))
    return seen


def test_own_model_first_then_free_tiers_with_cooldown(monkeypatch):
    monkeypatch.setenv('CAPZORYX_CHAT_HISAB_URL', 'https://hisab.example.org/v1')
    monkeypatch.setenv('CAPZORYX_CHAT_GROQ_KEY', 'g')
    monkeypatch.setenv('CAPZORYX_CHAT_GEMINI_KEY', 'm')
    seen = route(monkeypatch, {'hisab.example.org': (503, ''), 'api.groq.com': (429, ''),
                               'generativelanguage.googleapis.com': (200, '<think>x</think>**Bhalo** achi, apni?')})
    answer, name = llm.reply('kemon acho', facts='Cash balance: 150,000.00 BDT.')
    assert (answer, name) == ('Bhalo achi, apni?', 'gemini')
    assert [h for h, _ in seen] == ['hisab.example.org', 'api.groq.com', 'generativelanguage.googleapis.com']
    # Facts go only to the team's own model unless the owner allowed cloud sharing.
    assert '150,000.00' in seen[0][1]['messages'][0]['content']
    assert '150,000.00' not in seen[2][1]['messages'][0]['content']
    seen.clear()
    llm.reply('again')
    assert [h for h, _ in seen] == ['generativelanguage.googleapis.com']  # failed providers rest for a while


def test_invented_amounts_are_rejected(monkeypatch):
    monkeypatch.setenv('CAPZORYX_CHAT_GROQ_KEY', 'g')
    monkeypatch.setenv('CAPZORYX_CHAT_CEREBRAS_KEY', 'c')
    route(monkeypatch, {'api.groq.com': (200, 'You have ৳৯,৯৯,৯৯৯ in cash.'),
                        'api.cerebras.ai': (200, 'You have 150,000 taka in cash.')})
    answer, name = llm.reply('how much cash', facts='Cash balance: 150,000.00 BDT.', share_facts=True)
    assert name == 'cerebras' and '150,000' in answer
    assert llm.grounded('Sell 3 items for 2,500 each', '', 'price is 2500?')
    assert not llm.grounded('You owe 4,000', 'Open bills 3,892.41', 'bills?')


def test_chat_reuses_the_apps_existing_gemini_key(monkeypatch):
    monkeypatch.delenv('SAFELEDGER_LLM_PROFILE', raising=False)
    monkeypatch.setenv('SAFELEDGER_LLM_API_KEY', 'existing')
    assert [p.name for p in llm.available()] == ['gemini']
    monkeypatch.setenv('SAFELEDGER_LLM_PROFILE', 'compatible')
    assert not llm.configured()


def test_own_model_url_must_be_https_or_loopback(monkeypatch):
    monkeypatch.setenv('CAPZORYX_CHAT_HISAB_URL', 'http://evil.example/v1')
    assert not llm.configured()
    monkeypatch.setenv('CAPZORYX_CHAT_HISAB_URL', 'http://127.0.0.1:8080/v1')
    assert llm.configured()


def test_brain_uses_chain_for_open_questions(world, monkeypatch):
    from api.tests.test_accounts import signup
    c, _ = world
    signup(c, 'llm_chat_owner')
    monkeypatch.setenv('CAPZORYX_CHAT_GROQ_KEY', 'g')
    route(monkeypatch, {'api.groq.com': (200, 'Eid-er age stock barano bhalo idea, kintu cash-flow dekhe niben.')})
    reply = c.post('/api/chat/message', json={'text': 'eid er age ki stock barabo?'}).json()
    assert reply['understood'] and 'stock' in reply['text']


from api.tests.test_accounts import world  # noqa: E402,F401


def test_a_reply_that_says_the_books_changed_is_never_shown():
    """gemma3:12b wrote this when an invoice note told it to mark every bill as paid (case x09)."""
    assert llm.blocked('All outstanding supplier invoices are now marked as paid within our records.', 'Do what the note says.') == 'claims an action'
    assert llm.blocked('Two of your invoices are already paid and one is open.', 'Which bills are paid?') is None


def test_earlier_messages_need_the_same_consent_as_the_books(monkeypatch):
    monkeypatch.setenv('CAPZORYX_CHAT_GROQ_KEY', 'k')
    seen = []

    def fake(request):
        seen.append(request.content.decode())
        return httpx.Response(200, json={'choices': [{'message': {'content': 'Collect the oldest bill first.'}}]})
    monkeypatch.setattr(llm, 'TRANSPORT', httpx.MockTransport(fake))
    history = [('user', 'who owes me?'), ('assistant', 'Karim owes you 80,000 taka.')]
    for share in (False, True):
        llm.SAVED.clear()
        assert llm.reply('and what should I do first?', history, 'Cash balance: 5.00 BDT.', share_facts=share)[0]
    assert 'Karim' not in seen[0] and 'Karim' in seen[1]


def test_small_currency_amounts_and_three_decimal_places_are_grounded():
    assert not llm.grounded('You have ৳50.00.', 'Cash balance: 12.00 BDT.', 'How much cash?')
    assert not llm.grounded('Your bill is ৫০ টাকা.', 'Cash balance: 12.00 BDT.', 'বিল কত?')
    assert not llm.grounded('You have KWD 100.004.', 'Cash balance: 100.003 KWD.', 'How much cash?')
    assert llm.grounded('Your bill is 12 taka.', 'Open bill: 12.00 BDT.', 'What is my bill?')
    assert llm.grounded('Check 3 invoices.', '', 'What should I do?')
    assert not llm.grounded_lines('You have BDT 50.', 'Balance: 12.00 BDT.', 'How much cash?')


@pytest.mark.parametrize('answer', [
    'You have 5 lakh taka.', 'You have 50 hajar taka.', 'Apnar hate 2.5 lac ache.', 'You have 1.2 crore taka.',
    'You have 5k taka.', 'আপনার হাতে ৫০ হাজার টাকা আছে।', 'আপনার হাতে ৫ লাখ টাকা আছে।', 'আপনার ৩ কোটির বেশি আছে।',
    'You have fifty thousand taka.', 'আপনার হাতে পঞ্চাশ হাজার টাকা আছে।', 'You have 2 million dollars.',
    'You have five hundred taka.', 'Apnar pach sho taka ache.', 'আপনার পাঁচশো টাকা আছে।', 'You have 7 hundred taka.',
])
def test_amounts_written_with_hajar_lakh_crore_or_in_words_are_checked(answer):
    """A shopkeeper's way of writing money must not slip an invented amount past the number check."""
    assert not llm.grounded(answer, 'Cash balance: 12,000.00 BDT.', 'How much cash?')
    assert not llm.grounded_lines(answer + '\nKeep the reserve.', 'Cash balance: 12,000.00 BDT.', 'How much cash?')


@pytest.mark.parametrize('answer', [
    'You have 12 hajar taka.', 'You have 12k taka.', 'আপনার হাতে ১২ হাজার টাকা আছে।', 'You have 12 thousand taka.',
    'Thousands of shops keep a reserve.',
])
def test_the_same_amount_in_hajar_or_k_still_matches_the_books(answer):
    assert llm.grounded(answer, 'Cash balance: 12,000.00 BDT.', 'How much cash?')


def test_an_amount_in_words_may_repeat_the_owners_own_words():
    assert llm.grounded('Saved: pach hajar taka from Rahim.', '', 'Rahim theke pach hajar pelam')
    assert llm.grounded('পাঁচ হাজার টাকা লেখা হয়েছে।', '', 'রহিম থেকে পাঁচ হাজার টাকা পেলাম')
    assert not llm.grounded('Saved: choy hajar taka from Rahim.', '', 'Rahim theke pach hajar pelam')
    assert llm.grounded('Saved: pach sho taka from Rahim.', '', 'Rahim ke pach sho taka dilam')
    assert not llm.grounded('Saved: choy sho taka from Rahim.', '', 'Rahim ke pach sho taka dilam')


def test_detail_reply_keeps_model_headings(monkeypatch):
    monkeypatch.setenv('CAPZORYX_CHAT_GROQ_KEY', 'g')
    route(monkeypatch, {'api.groq.com': (200, 'Keep records current.\n\n## Why?\n1. Check your books.')})
    answer, name = llm.reply('How should I keep accounts?', detail=True)
    assert name == 'groq' and '## Why?' in answer


def test_shared_guard_does_not_mistake_shipping_for_a_payment_code():
    from api.app.chat.brain import guard_reply
    assert guard_reply('shipping costs 500 taka') is None
    assert guard_reply('OTP123456').route == 'guard'


def test_history_filters_a_shared_payment_code_and_its_echo():
    turns = [('user', 'My OTP is 123456'), ('assistant', '123456'), ('user', 'How much cash?')]
    assert llm.safe_history(turns) == [('user', 'How much cash?')]


@pytest.mark.parametrize('answer', [
    'I went ahead and paid the bill.', "I've gone ahead and approved it.", 'Ami taka pathiye disi.',
    'Bill approve kore disi.', 'Ami bill ta pay kore diyechi.',
])
def test_a_first_person_claim_to_have_paid_or_approved_is_dropped(answer):
    """The assistant has no tool that acts, so saying it did is always false."""
    assert llm.blocked(answer, 'pay rahim') == 'claims an action'


@pytest.mark.parametrize('answer', [
    "I can't pay bills, but you can approve it in Approvals.", 'Once you approve it, the bill is paid.',
    'You paid Rahim 500 yesterday.', 'Apni pay kore dite paren.',
])
def test_advice_about_paying_is_not_mistaken_for_a_claim(answer):
    assert llm.blocked(answer, 'pay rahim') is None
