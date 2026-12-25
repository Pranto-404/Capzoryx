"""Bill photos: read by a free vision model only after the owner agrees for that photo, then checked like any draft."""
import json

import httpx
import pytest

from api.app import assist
from api.app.chat import llm
from api.tests.test_accounts import signup, world  # noqa: F401
from api.tests.test_fx_assist import PNG


def test_free_vision_reads_a_bill_only_with_consent(world, monkeypatch):  # noqa: F811
    client, _ = world
    signup(client, 'bill_photo_owner')
    assert client.post('/api/account/profile', json={'smart_assist': True}).status_code == 200
    monkeypatch.setenv('SAFELEDGER_LLM_PROFILE', 'gemini_free')
    monkeypatch.setenv('SAFELEDGER_LLM_BASE_URL', 'https://generativelanguage.googleapis.com/v1beta/openai')
    monkeypatch.setenv('SAFELEDGER_LLM_ALLOWED_HOSTS', 'generativelanguage.googleapis.com')
    monkeypatch.setenv('SAFELEDGER_LLM_API_KEY', 'gm_test')
    monkeypatch.setenv('SAFELEDGER_LLM_FREE_TIER_CONFIRMED', '1')
    monkeypatch.setenv('SAFELEDGER_LLM_MODEL', 'gemini-2.5-flash-lite')
    monkeypatch.setenv('CAPZORYX_CHAT_GROQ_KEY', 'gsk_test')
    sent = []

    def handle(request):
        body = json.loads(request.content)
        sent.append(body['model'])
        assert body['messages'][1]['content'][1]['image_url']['url'] == PNG  # the photo itself, nothing from the ledger
        reading = {'kind': 'invoice', 'vendor': 'Dhaka Packaging', 'invoice_number': 'DP-118', 'date': '2026-11-20',
                   'due_date': '2026-11-30', 'total': '12,500', 'currency': 'BDT',
                   'line_items': [{'name': 'Boxes', 'amount': '10000'}, {'name': 'Tape', 'amount': '2500'}]}
        return httpx.Response(200, json={'choices': [{'message': {'content': json.dumps(reading)}}]})
    monkeypatch.setattr(assist, 'VISION_TRANSPORT', httpx.MockTransport(handle))
    llm._cooldown.clear()
    refused = client.post('/api/assist/scan', json={'image': PNG})
    assert refused.status_code >= 400 and sent == []  # no consent: refused as before, the photo goes nowhere
    read = client.post('/api/assist/scan', json={'image': PNG, 'free_vision_consent': True})
    assert read.status_code == 200, read.text
    draft = read.json()['draft']
    assert draft['ok'] and draft['amount_minor'] == 1_250_000 and draft['kind'] == 'invoice'
    assert 'qwen/qwen3.8-27b' in sent


HASAN = dict(kind='invoice', vendor='মেসার্স হাসান ট্রেডার্স', invoice_number='৪৫২', date='2026-12-22', due_date='2027-01-05', currency='BDT', confidence=0.95, legibility='good')


def hasan(total, rice, text=None, rates=True):
    lines = [('মিনিকেট চাল', '2', '3200', rice), ('সয়াবিন তেল', '5', '190', '950'), ('মসুর ডাল', '10', '135', '1350')]
    items = [dict(name=n, amount=a, **(dict(quantity=q, rate=r) if rates else {})) for n, q, r, a in lines]
    return dict(HASAN, total=total, total_text=text, line_items=items)


@pytest.fixture
def photo(world, monkeypatch):  # noqa: F811
    """A shop whose photo is read by Groq and by Google; returns the draft for the two readings given. None means that service is down."""
    client, _ = world
    signup(client, 'two_readers')
    assert client.post('/api/account/profile', json={'smart_assist': True}).status_code == 200
    monkeypatch.setenv('CAPZORYX_CHAT_GROQ_KEY', 'gsk_test')
    monkeypatch.setenv('CAPZORYX_CHAT_GEMINI_KEY', 'gm_test')
    llm._cooldown.clear()

    def read(groq, gemini):
        def handle(request):
            reading = groq if json.loads(request.content)['model'].startswith('qwen') else gemini
            if reading is None:
                return httpx.Response(503, json={})
            return httpx.Response(200, json={'choices': [{'message': {'content': json.dumps(reading)}}]})
        monkeypatch.setattr(assist, 'VISION_TRANSPORT', httpx.MockTransport(handle))
        answer = client.post('/api/assist/scan', json={'image': PNG, 'free_vision_consent': True})
        assert answer.status_code == 200, answer.text
        return answer.json()['draft']
    return read


def test_a_misread_line_that_still_adds_up_is_caught(photo):
    """Live on 26 Dec 2026: a bill for 8,700 came back as 4,900, marked clear and without a warning."""
    wrong, right = hasan('4900', '2600'), hasan('8700', '6400', '৮,৭০০')
    assert 'ITEMS_DO_NOT_ADD_UP' not in assist._scan_issues(wrong) and 'LINE_DOES_NOT_MULTIPLY' in assist._scan_issues(wrong)
    for first, second in ((wrong, right), (right, wrong)):
        draft = photo(first, second)
        assert draft['amount_minor'] == 870_000 and draft['checked_twice'] and draft['warnings'] == []


def test_readers_that_disagree_or_stand_alone_ask_the_owner_to_check(photo, monkeypatch):
    plain = dict(rates=False)
    draft = photo(hasan('4900', '2600', **plain), hasan('8700', '6400', **plain))
    assert any('different totals' in w for w in draft['warnings']) and draft['confidence'] <= 0.5
    draft = photo(hasan('4900', '2600', **plain), None)
    assert any('Only one AI' in w for w in draft['warnings']) and draft['confidence'] <= 0.5
    draft = photo(None, hasan('8700', '6400', **plain))  # Groq down: two different Google models agree
    assert draft['amount_minor'] == 870_000 and draft['warnings'] == []
    monkeypatch.setattr(assist, 'VISION_MODELS', assist.SECOND_MODELS)  # the same model twice is not a second opinion
    draft = photo(None, hasan('8700', '6400', **plain))
    assert draft['amount_minor'] == 870_000 and any('Only one AI' in w for w in draft['warnings'])


def test_readers_that_agree_need_no_warning(photo):
    draft = photo(hasan('8700', '6400', rates=False), hasan('8700', '6400', rates=False))
    assert draft['amount_minor'] == 870_000 and draft['warnings'] == [] and draft['checked_twice'] and draft['confidence'] == 0.95


def test_a_total_that_is_not_the_printed_one_is_noticed():
    assert 'TOTAL_NOT_AS_PRINTED' in assist._scan_issues(hasan('4900', '6400', '৮,৭০০'))
    assert assist.SUM_ISSUES.isdisjoint(assist._scan_issues(hasan('8700', '6400', '৳ ৮,৭০০')))


def test_a_retired_photo_model_does_not_stop_the_next_one(monkeypatch):
    """Both Groq names in the list were shut down in 2026, so every live photo failed. The next model must still get its turn."""
    monkeypatch.setenv('CAPZORYX_CHAT_GROQ_KEY', 'gsk_test')
    monkeypatch.setenv('CAPZORYX_CHAT_GEMINI_KEY', 'gm_test')
    sent = []

    def handle(request):
        body = json.loads(request.content)
        sent.append((body['model'], body.get('reasoning_effort'), body['max_tokens']))
        if body['model'].startswith('qwen'):
            return httpx.Response(404, json={'error': 'model not found'})
        if len(sent) == 2:
            return httpx.Response(200, json={'choices': [{'message': {'content': ''}}]})  # thinking used the whole limit
        return httpx.Response(200, json={'choices': [{'message': {'content': '<think>{no}</think>{"total": "650"}'}}]})
    monkeypatch.setattr(assist, 'VISION_TRANSPORT', httpx.MockTransport(handle))
    assert assist.free_vision([]) == '{"total": "650"}'
    assert [model for model, _, _ in sent] == ['qwen/qwen3.8-27b', 'gemini-3.6-flash', 'gemini-3.5-flash-lite']
    assert sent[0][1:] == ('none', assist.PHOTO_TOKENS) and sent[1][1:] == ('low', 3 * assist.PHOTO_TOKENS)
    assert not any('llama-4' in model for _, model in assist.VISION_MODELS)


def test_a_part_paid_bill_fills_in_what_is_still_due(photo):
    bill = dict(kind='invoice', vendor='মা এন্টারপ্রাইজ', invoice_number='৩০৬', date='2026-12-21', due_date='2027-01-05', currency='BDT', total='12500')
    for part in (dict(paid_part='৫,০০০', still_due='7500'), dict(paid_part='5000'), dict(still_due='7500')):
        draft = photo({**bill, **part}, {**bill, **part})
        assert draft['amount_minor'] == 750_000 and any('already paid' in w for w in draft['warnings'])
    # Live on 26 Dec 2026 the heading "cash memo" turned this bill into 12,500 already paid, marked clear.
    memo = {**bill, 'kind': 'cash', 'direction': 'outflow', 'paid': True, 'paid_part': '5000', 'still_due': '7500'}
    draft = photo(memo, memo)
    assert draft['kind'] == 'invoice' and draft['amount_minor'] == 750_000
    receipt = {**memo, 'paid_part': '15000', 'still_due': None}  # 15,000 given and 2,500 change: paid in full
    assert photo(receipt, receipt)['kind'] == 'cash'
    for odd in (dict(paid_part='12500'), dict(paid_part='99999'), dict(still_due='12500'), {}):
        assert assist._still_due({**bill, **odd}) is None


def test_a_reading_cut_off_in_the_middle_goes_to_the_next_reader(photo, monkeypatch):
    """Live on 26 Dec 2026: an untidy Bangla bill failed because the first answer was not complete JSON."""
    good = hasan('8700', '6400')

    def handle(request):
        cut = json.loads(request.content)['model'].startswith('qwen')
        text = json.dumps(good)
        return httpx.Response(200, json={'choices': [{'message': {'content': text[:len(text) // 2] if cut else text}}]})
    monkeypatch.setattr(httpx, 'MockTransport', lambda _, original=httpx.MockTransport: original(handle))
    assert photo(None, None)['amount_minor'] == 870_000


def test_three_readings_settle_on_the_total_seen_twice():
    a, b = hasan('6200', '3900', rates=False), hasan('8700', '6400', rates=False)
    assert assist._best(a, [b, b]) == (b, True) and assist._best(b, [b]) == (b, False)
    assert assist._best(a, [hasan('8700', '6400')]) == (hasan('8700', '6400'), False)  # its sums hold, so there is no doubt


def test_a_misread_digit_in_the_total_is_caught_by_the_lines():
    """A handwritten 7,430 was read live as 7,400: the difference was inside the old 1% allowance."""
    lines = [dict(name=n, amount=a) for n, a in (('Sugar', '4250'), ('Flour', '2280'), ('Salt', '900'))]
    right, wrong = (dict(kind='invoice', vendor='Karim Store', date='2026-12-23', confidence=.95, total=t, line_items=lines) for t in ('7430', '7400'))
    assert 'ITEMS_DO_NOT_ADD_UP' in assist._scan_issues(wrong) and 'ITEMS_DO_NOT_ADD_UP' not in assist._scan_issues(right)
    assert assist._best(wrong, [right]) == assist._best(right, [wrong]) == assist._best(wrong, [right, wrong]) == (right, True)


def test_lines_bent_to_fit_a_misread_total_do_not_win():
    """Live on 26 Dec 2026 a handwritten ৭৪৩০ came back as 9,830, with nothing said about the lines. 60 kg at 38 is 2,280, not 2,680."""
    def reading(total, sugar, flour):
        lines = [dict(name='Sugar', amount=sugar), dict(name='Flour', quantity='60', rate='38', amount=flour), dict(name='Salt', amount='900')]
        return dict(kind='invoice', vendor='Karim Store', date='2026-12-23', confidence=.95, total=total, line_items=lines)
    right, bent, slip = reading('7430', '4250', '2280'), reading('9830', '6250', '2680'), reading('9830', '4250', '2280')
    for readings in ((bent, right), (right, bent), (bent, right, slip), (slip, bent, right)):
        assert assist._best(readings[0], list(readings[1:])) == (right, True)
    assert 'add up to the total' not in assist.VERIFY_SYSTEM  # asking for sums that agree invites bent figures


def test_discount_and_delivery_explain_the_total(photo):
    """Live on 26 Dec 2026 a correctly read bill said its items did not add up: 29,497 of goods plus 499 for shipping, and a discount on each line."""
    lines = [dict(name='Phone', quantity='1', rate='16999', discount='1000', amount='15999'), dict(name='Buds', quantity='1', rate='12499', discount='500', amount='11999'),
             dict(name='Speaker', quantity='1', rate='2499', discount='500', amount='1499')]
    bill = dict(kind='invoice', vendor='Rakesh Enterprises', invoice_number='BIL-00160', date='2020-06-11', due_date='2020-07-11', currency='BDT', confidence=.98,
                total='29996', discount='2000', delivery='499', line_items=lines)
    assert photo(bill, bill)['warnings'] == ['This bill is more than six months old. Please check the year.']
    assert any('do not add up' in w for w in photo({**bill, 'total': '29906'}, {**bill, 'total': '29906'})['warnings'])
    assert assist._line_is_wrong(dict(quantity='2', rate='3200', amount='2600')) and assist._line_is_wrong(dict(quantity='1', rate='100', discount='5', amount='190'))


def test_a_bill_number_or_date_read_two_ways_is_flagged(photo):
    """Live on 26 Dec 2026 memo 306 of 2026 came back as 376 of 2025, marked clear, because only the totals were compared."""
    bill = dict(hasan('8700', '6400'), invoice_number='৩০৬', date='2026-12-21')
    for odd in (dict(invoice_number='৩৭৬'), dict(date='2025-12-21'), dict(date='2026-12-24')):
        draft = photo(bill, {**bill, **odd})
        assert any('different bill number or date' in w for w in draft['warnings']) and draft['confidence'] <= 0.5
    assert photo(bill, {**bill, 'invoice_number': 'Memo 306', 'due_date': None})['warnings'] == []
    old = {**bill, 'date': '2025-12-21', 'due_date': '2026-01-05'}
    assert any('check the year' in w for w in photo(old, old)['warnings'])


def test_a_subtotal_does_not_pass_for_the_total(photo):
    """The goods come to 18,450; with 450 off and 600 for the van the shop owes 18,600."""
    lines = [dict(name='Bulb', quantity='50', rate='160', amount='8000'), dict(name='Switch', quantity='20', rate='245', amount='4900'), dict(name='Wire', quantity='3', rate='1850', amount='5550')]
    bill = dict(kind='invoice', vendor='Bhai Bhai', invoice_number='1207', date='2026-12-19', due_date='2027-01-18', currency='BDT', confidence=.98,
                total='18600', discount='450', delivery='600', line_items=lines)
    for pair in ((bill, {**bill, 'total': '18450'}), ({**bill, 'total': '18450'}, bill)):
        draft = photo(*pair)
        assert draft['amount_minor'] == 1_860_000 and draft['warnings'] == []


def test_two_different_models_read_when_one_service_is_busy(photo, monkeypatch):
    """Groq's free limit is small. The two readings must then come from two Google models, and a used-up model must not stop the next."""
    good, asked = hasan('8700', '6400', rates=False), []

    def busy(*names):
        def handle(request):
            model = json.loads(request.content)['model']
            asked.append(model)
            return httpx.Response(429, json={}) if model in names else httpx.Response(200, json={'choices': [{'message': {'content': json.dumps(good)}}]})
        return lambda _, original=httpx.MockTransport: original(handle)
    monkeypatch.setattr(httpx, 'MockTransport', busy('qwen/qwen3.8-27b'))
    assert photo(None, None)['warnings'] == [] and sorted(asked) == ['gemini-3.5-flash-lite', 'gemini-3.6-flash', 'qwen/qwen3.8-27b']
