"""Challenge 1: a whole week of spending in one voice note, every entry its own checked draft."""
import base64
import json
from datetime import date

import httpx
import pytest

from api.app import voice_batch as vb
from api.app.chat import llm
from api.tests.test_accounts import signup, world  # noqa: F401

TODAY = date(2026, 11, 24)  # a Tuesday


@pytest.fixture(autouse=True)
def no_resting_speech_models(monkeypatch):
    monkeypatch.setattr(vb, '_speech_rest', {})


@pytest.mark.parametrize('text,amount', [
    ('rent 5000 dilam', 5000), ('৫০০০ টাকা ভাড়া', 5000), ('dui hajar pachsho taka', 2500), ('দুই হাজার পাঁচশো টাকা', 2500),
    ('দেড় হাজার', 1500), ('arai hajar', 2500), ('sare tin hajar', 3500), ('2.5k', 2500), ('1,20,000 taka', 120000),
    ('5 hajar 200 taka', 5200), ('two thousand five hundred', 2500), ('pachsho', 500), ('ek lakh', 100000),
])
def test_amounts_said_in_bangla_banglish_and_english(text, amount):
    assert amount in vb.spoken_amounts(text)


@pytest.mark.parametrize('text,expected', [
    ('aj 200 taka', TODAY), ('gotokal 300', date(2026, 11, 23)), ('পরশু', date(2026, 11, 22)), ('3 din age', date(2026, 11, 21)),
    ('tin din age', date(2026, 11, 21)), ('shombar rent', date(2026, 11, 23)), ('শুক্রবার', date(2026, 11, 20)),
    ('on Sunday', date(2026, 11, 22)), ('tuesday', TODAY), ('kono din na', None),
])
def test_days_said_aloud(text, expected):
    assert vb.said_day(text, TODAY) == expected


WEEK = ('Shombar dokan bhara 5000 taka dilam. Tarpor transport e 300. Budhbar Rahim theke 12 hajar taka pelam, '
        'shukrobar biddut bill 1,850 taka. Aj chaa nasta 250.')


def test_rules_split_a_week_without_any_ai():
    drafts, dropped, method = vb.split_note(WEEK, TODAY, 'BDT', 2, use_ai=False)
    assert method == 'rules'
    got = [(d['amount_minor'], d['effective_on'], d.get('direction')) for d in drafts]
    assert got == [(500000, '2026-11-23', 'outflow'), (30000, '2026-11-23', 'outflow'),  # no day said: the day before it
                   (1200000, '2026-11-18', 'inflow'), (185000, '2026-11-20', 'outflow'), (25000, '2026-11-24', 'outflow')]


def _ai(monkeypatch, entries, seen=None):
    def handle(request):
        if seen is not None:
            seen.append(json.loads(request.content))
        return httpx.Response(200, json={'choices': [{'message': {'content': json.dumps({'entries': entries})}}]})
    monkeypatch.setattr(vb, 'TRANSPORT', httpx.MockTransport(handle))
    monkeypatch.setenv('CAPZORYX_CHAT_GROQ_KEY', 'gsk_test')
    monkeypatch.setenv('CAPZORYX_CHAT_GROQ_MODEL', 'llama-3.3-70b-versatile')
    for name in ('GEMINI', 'CEREBRAS', 'OPENROUTER', 'MISTRAL', 'GITHUB', 'SAMBANOVA'):
        monkeypatch.delenv(f'CAPZORYX_CHAT_{name}_KEY', raising=False)
    monkeypatch.delenv('SAFELEDGER_LLM_API_KEY', raising=False)
    llm._cooldown.clear()


def test_ai_split_is_checked_against_what_was_said(monkeypatch):
    note = 'Shombar bhara 5000 r transport 300 dilam. Budhbar mal kinlam dui hajar pachsho taka, na na tin hajar.'
    _ai(monkeypatch, [
        {'evidence': 'Shombar bhara 5000', 'amount': 5000, 'type': 'expense', 'when': 'Shombar', 'category': 'rent'},
        {'evidence': 'transport 300 dilam', 'amount': 300, 'type': 'expense', 'category': 'transport'},
        {'evidence': 'Budhbar mal kinlam dui hajar pachsho taka, na na tin hajar', 'amount': 3000, 'type': 'expense', 'when': 'Budhbar'},
        {'evidence': 'Shombar bhara 5000', 'amount': 9000, 'type': 'expense'},          # an amount nobody said
        {'evidence': 'Paid the landlord 7000 on Friday', 'amount': 7000, 'type': 'expense'},  # not in the note
    ])
    drafts, dropped, method = vb.split_note(note, TODAY, 'BDT', 2)
    assert method == 'ai'
    assert [(d['amount_minor'], d['effective_on']) for d in drafts] == [(500000, '2026-11-23'), (30000, '2026-11-23'), (300000, '2026-11-18')]
    assert {d['reason'] for d in dropped} == {'AMOUNT_NOT_SAID', 'NOT_IN_NOTE'}
    assert any('Two numbers' in w for w in drafts[2]['warnings'])  # the correction is flagged for a second look


def test_ai_misses_an_entry_and_the_rule_reader_adds_it_for_checking(monkeypatch):
    _ai(monkeypatch, [{'evidence': 'Shombar dokan bhara 5000 taka dilam', 'amount': 5000, 'type': 'expense', 'when': 'Shombar'}])
    drafts, _, _ = vb.split_note(WEEK, TODAY, 'BDT', 2)
    assert len(drafts) == 5 and drafts[0]['confidence'] == 0.9
    assert all('backup reader' in ' '.join(d['warnings']) for d in drafts[1:])


def test_no_ai_answer_falls_back_to_rules(monkeypatch):
    monkeypatch.setattr(vb, 'TRANSPORT', httpx.MockTransport(lambda r: httpx.Response(503)))
    monkeypatch.setenv('CAPZORYX_CHAT_GROQ_KEY', 'gsk_test')
    llm._cooldown.clear()
    drafts, _, method = vb.split_note(WEEK, TODAY, 'BDT', 2)
    assert method == 'rules' and len(drafts) == 5


def test_speech_uses_whisper_then_gemini(monkeypatch):
    calls = []

    def handle(request):
        calls.append(request.url.host + request.url.path)
        if 'groq' in request.url.host:
            return httpx.Response(429)
        return httpx.Response(200, json={'candidates': [{'content': {'parts': [{'text': 'shombar bhara 5000 taka'}]}}]})
    monkeypatch.setattr(vb, 'TRANSPORT', httpx.MockTransport(handle))
    monkeypatch.setenv('CAPZORYX_CHAT_GROQ_KEY', 'gsk_test')
    monkeypatch.setenv('CAPZORYX_CHAT_GEMINI_KEY', 'gm_test')
    text, model = vb.transcribe(b'x' * 2000, 'audio/webm;codecs=opus', 'bn', 'taka')
    assert text == 'shombar bhara 5000 taka' and model.startswith('gemini')
    assert calls[:2] == ['api.groq.com/openai/v1/audio/transcriptions'] * 2  # large-v3, then turbo


def test_uncertain_bangla_audio_uses_a_second_provider_and_preserves_audio_format(monkeypatch):
    calls = []

    def handle(request):
        calls.append(request.url.host)
        if request.url.host == 'api.groq.com':
            assert b'note.wav' in request.content
            assert b'verbose_json' in request.content
            return httpx.Response(200, json={'text': 'ভুল অংশ', 'segments': [
                {'text': 'ভুল অংশ', 'avg_logprob': -1.8},
            ]})
        return httpx.Response(200, json={'candidates': [{'content': {'parts': [
            {'text': 'রফিককে দুশো টাকা দিলাম।'},
        ]}}]})

    monkeypatch.setattr(vb, 'TRANSPORT', httpx.MockTransport(handle))
    monkeypatch.setenv('CAPZORYX_CHAT_GROQ_KEY', 'gsk_test')
    monkeypatch.setenv('CAPZORYX_CHAT_GEMINI_KEY', 'gm_test')
    assert vb.transcribe(b'x' * 2000, 'audio/wav', 'bn', 'বাংলা')[0] == 'রফিককে দুশো টাকা দিলাম।'
    assert calls[0] == 'api.groq.com' and set(calls[1:]) == {'generativelanguage.googleapis.com'}
    calls.clear()
    assert vb.transcribe(b'x' * 2000, 'audio/wav', 'bn', 'বাংলা', alternate=True)[0] == 'রফিককে দুশো টাকা দিলাম।'
    assert calls and set(calls) == {'generativelanguage.googleapis.com'}


@pytest.mark.parametrize('variant,expected', [
    ('আজ ভাড়া পাঁচশো টাকা দিলাম।', 'agree'),
    ('আজ ভাড়া ছয়শো টাকা দিলাম।', 'review'),
    ('আজ ভাড়ার কথা বললাম।', 'review'),
])
def test_voice_assistant_compares_grounded_drafts_across_transcribers(monkeypatch, variant, expected):
    def recognize(audio, mime, language, hint, deadline, models):
        text = 'আজ ভাড়া ৳৫০০ দিলাম।' if models == vb.WHISPER_MODELS[:1] else variant
        return text, models[0], False

    monkeypatch.setattr(vb, 'whisper', recognize)
    monkeypatch.setattr(vb, '_gemini_speech_key', lambda: '')
    text, model, alternatives, agreement = vb.compare_transcriptions(
        b'test audio', 'audio/wav', 'bn', 'বাংলা', 'BDT', TODAY
    )
    assert text == 'আজ ভাড়া ৳৫০০ দিলাম।'
    assert model == vb.WHISPER_MODELS[0]
    assert alternatives == [{'transcript': variant, 'model': vb.WHISPER_MODELS[1]}]
    assert agreement == expected


def test_dedicated_speech_capability_does_not_require_cloud_chat(world, monkeypatch):  # noqa: F811
    c, _ = world
    monkeypatch.setattr('api.app.gateway.disclosure', lambda: [])
    monkeypatch.setattr(vb, 'speech_available', lambda: True)
    capabilities = c.get('/api/auth/capabilities').json()
    assert capabilities['voice_note_speech'] is True
    assert capabilities['cloud_assist'] is False


def test_speech_fallback_stops_starting_requests_after_deadline(monkeypatch):
    calls = []
    clock = [0]

    def handle(request):
        calls.append(request.url.host)
        clock[0] = vb.TRANSCRIPTION_BUDGET_SECONDS
        return httpx.Response(503)

    monkeypatch.setattr(vb, 'TRANSPORT', httpx.MockTransport(handle))
    monkeypatch.setattr(vb.time, 'monotonic', lambda: clock[0])
    monkeypatch.setenv('CAPZORYX_CHAT_GROQ_KEY', 'gsk_test')
    monkeypatch.setenv('CAPZORYX_CHAT_GEMINI_KEY', 'gm_test')
    monkeypatch.setenv('CAPZORYX_HISAB_HF_TOKEN', 'hf_test')
    assert vb.transcribe(b'x' * 2000, 'audio/webm', 'bn', 'taka') == (None, None)
    assert calls == ['api.groq.com']


def test_voice_gemini_uses_a_generic_gateway_key_only_for_the_gemini_host(monkeypatch):
    monkeypatch.delenv('CAPZORYX_CHAT_GEMINI_KEY', raising=False)
    monkeypatch.setenv('SAFELEDGER_LLM_API_KEY', 'test-gateway-key')
    monkeypatch.setenv('SAFELEDGER_LLM_BASE_URL', 'https://other.example.invalid/v1')
    assert not vb._gemini_speech_key()
    monkeypatch.setenv('SAFELEDGER_LLM_BASE_URL', 'https://generativelanguage.googleapis.com/v1beta/openai')
    assert vb._gemini_speech_key() == 'test-gateway-key'


def test_voice_note_routes_end_to_end(world, monkeypatch):  # noqa: F811
    c, _ = world
    signup(c, 'voice_owner')
    c.post('/api/account/profile', json={'smart_assist': True}).raise_for_status()

    def handle(request):
        if request.url.path.endswith('/audio/transcriptions'):
            assert b'whisper-large-v3' in request.content
            return httpx.Response(200, json={'text': WEEK})
        return httpx.Response(503)
    monkeypatch.setattr(vb, 'TRANSPORT', httpx.MockTransport(handle))
    monkeypatch.setenv('CAPZORYX_CHAT_GROQ_KEY', 'gsk_test')
    llm._cooldown.clear()
    assert c.get('/api/assist/voice-note').json()['speech'] is True
    audio = base64.b64encode(b'\x1aE\xdf\xa3' + b'0' * 3000).decode()
    refused = c.post('/api/assist/voice-note', json={'audio_b64': audio, 'mime': 'audio/webm;codecs=opus', 'language': 'bn', 'consent': False})
    assert refused.status_code == 403
    heard = c.post('/api/assist/voice-note', json={'audio_b64': audio, 'mime': 'audio/webm;codecs=opus', 'language': 'bn', 'consent': True})
    assert heard.status_code == 200 and heard.json()['transcript'] == WEEK
    split = c.post('/api/assist/batch-drafts', json={'transcript': WEEK, 'consent': True}).json()
    assert len(split['drafts']) == 5
    revision = c.get('/api/workspace').json()['dataset_revision']
    import uuid
    records = [dict(request_id=str(uuid.uuid4()), kind='cash', amount_minor=d['amount_minor'], effective_on=d['effective_on'],
                    direction=d['direction'], status='cleared', memo=d['memo']) for d in split['drafts']]
    saved = c.post('/api/workspace/records/batch', json={'expected_revision': revision, 'records': records})
    assert saved.status_code == 201, saved.text
    assert saved.json()["saved"] == 5
    snap = c.get('/api/workspace').json()['snapshot']
    assert snap['income_minor'] == 1200000 and snap['expenses_minor'] == 500000 + 30000 + 185000 + 25000
    # The same batch again is a replay, not five more records; a stale revision is refused as a whole.
    again = c.post('/api/workspace/records/batch', json={'expected_revision': revision, 'records': records})
    assert again.status_code == 201 and c.get('/api/workspace').json()['snapshot']['income_minor'] == 1200000
    fresh = [dict(r, request_id=str(uuid.uuid4())) for r in records]
    stale = c.post('/api/workspace/records/batch', json={'expected_revision': revision, 'records': fresh})
    assert stale.status_code == 409 and c.get('/api/workspace').json()['snapshot']['income_minor'] == 1200000


# ---------- audit acceptance cases ----------
@pytest.mark.parametrize('note', ['Rahim 5000 taka dey nai', 'রহিম ৫০০০ টাকা দেয়নি', 'kal bhara 5000 dibo',
                                  'I did not pay the 3000 rent', 'koto dibo 500?'])
def test_not_paid_planned_or_asked_never_becomes_a_draft(note, monkeypatch):
    drafts, _, _ = vb.split_note(note, TODAY, 'BDT', 2, use_ai=False)
    assert drafts == []
    _ai(monkeypatch, [{'evidence': note, 'amount': next(iter(vb.spoken_amounts(note))), 'type': 'expense'}])
    drafts, dropped, _ = vb.split_note(note, TODAY, 'BDT', 2)
    assert drafts == [] and dropped[0]['reason'] in ('NOT_PAID', 'PLANNED', 'QUESTION')


def test_ai_cannot_borrow_another_sentences_amount_day_or_type(monkeypatch):
    note = 'Shombar bhara 5000 dilam. Rahim theke 800 pelam.'
    _ai(monkeypatch, [{'evidence': 'Shombar bhara 5000 dilam', 'amount': 5000, 'type': 'expense'},
                      {'evidence': 'Rahim theke 800 pelam', 'amount': 5000, 'type': 'income', 'when': 'Shombar'},   # borrowed amount
                      {'evidence': 'Rahim theke', 'amount': 800, 'type': 'expense'}])                                 # no amount in quote
    drafts, dropped, _ = vb.split_note(note, TODAY, 'BDT', 2)
    amounts = [(d['amount_minor'], d['entry_type']) for d in drafts]
    assert (500000, 'expense') in amounts and all(a != (500000, 'income') for a in amounts)
    assert (80000, 'income') in amounts  # recovered by the rule reader, type from its own words
    assert {d['reason'] for d in dropped} == {'AMOUNT_NOT_SAID'}


def test_a_chosen_week_keeps_monday_to_sunday_in_order():
    note = 'Shombar bhara 100 dilam. Mongolbar 200 dilam. Budhbar 300 dilam. Brihospotibar 400 dilam. Shukrobar 500 dilam. Shonibar 600 dilam. Robibar 700 dilam.'
    drafts, _, _ = vb.split_note(note, TODAY, 'BDT', 2, use_ai=False, week_start=date(2026, 11, 16))
    assert [d['effective_on'] for d in drafts] == [f'2026-11-{d}' for d in range(16, 23)]
    loose, _, _ = vb.split_note(note, TODAY, 'BDT', 2, use_ai=False)  # no week chosen: warn when days go backwards
    assert any('go backwards' in ' '.join(d['warnings']) for d in loose)


def test_two_equal_amounts_are_two_entries(monkeypatch):
    note = 'Shombar transport 500 dilam. Budhbar nasta 500 dilam.'
    _ai(monkeypatch, [{'evidence': 'Shombar transport 500 dilam', 'amount': 500, 'type': 'expense'}])
    drafts, _, _ = vb.split_note(note, TODAY, 'BDT', 2)
    assert [(d['amount_minor'], d['effective_on']) for d in drafts] == [(50000, '2026-11-23'), (50000, '2026-11-18')]


def test_rule_fallback_uses_corrected_amount_and_preserves_relative_dates():
    note = '3 din age transport 500 dilam. Yesterday rent 5000 taka dilam, na na 4500 taka.'
    drafts, dropped, method = vb.split_note(note, TODAY, 'BDT', 2, use_ai=False)
    assert [(d['amount_minor'], d['effective_on']) for d in drafts] == [(50000, '2026-11-21'), (450000, '2026-11-23')]
    assert drafts[1]['needs_review'] and not dropped and method == 'rules'


def test_model_quote_keeps_negation_and_rejects_foreign_currency(monkeypatch):
    note = 'I did not pay the 3000 rent. Aj software 10 USD dilam.'
    _ai(monkeypatch, [{'evidence': 'pay the 3000 rent', 'amount': 3000, 'type': 'expense'},
                      {'evidence': 'software 10', 'amount': 10, 'type': 'expense'}])
    drafts, dropped, _ = vb.split_note(note, TODAY, 'BDT', 2)
    assert not drafts
    assert {d['reason'] for d in dropped} == {'NOT_PAID', 'CURRENCY_MISMATCH'}


def test_rule_fallback_keeps_conjoined_and_repeated_payments():
    note = 'Aj dokan bhara 5000 taka dilam ar transport 300 taka dilam. Transport 300 taka dilam.'
    drafts, dropped, _ = vb.split_note(note, TODAY, 'BDT', 2, use_ai=False)
    assert not dropped
    assert [d['amount_minor'] for d in drafts] == [500000, 30000, 30000]


def test_synthetic_voice_bills_have_unique_numbers_even_in_separate_batches():
    def bill(amount):
        note = f'Aj stationery {amount} taka baki'
        return vb.split_note(note, TODAY, 'BDT', 2, use_ai=False)[0][0]

    assert bill(600)['invoice_number'] != bill(650)['invoice_number']


def test_long_bangla_story_keeps_five_movements_without_registering_the_requested_loan_or_balance():
    note = (
        'আমি করিম থেকে পাঁচশো টাকা নিয়েছিলাম এরপর বাজারে যাওয়ার পরে আমার রফিকের সঙ্গে দেখা হয় '
        'ওকে আমি দুশো টাকা দিলাম ও তো আমার কাছে তিনশো টাকা ধার চেয়েছিল কিন্তু আমি দিতে পেরেছি ওকে দুইশো টাকা '
        'এরপর আমার কাছে যে তিনশো টাকা আছে ওইটা নিয়ে মাঠে যেখানে একশো টাকা দিয়ে ক্রিকেট খেললাম। '
        'তো ৳30 দিয়ে যখন আমি স্ন্যাক্স পেলাম তারপর আমি বাকিটাকে দিয়ে ভাড়া খরচ করে ৳৫০ ভাড়া খরচ করলাম। এরপর বাসায় গেলাম।'
    )
    drafts, dropped, method = vb.split_note(note, TODAY, 'BDT', 2, use_ai=False)
    assert method == 'rules'
    assert [(d['entry_type'], d['amount_minor']) for d in drafts] == [
        ('income', 50000), ('expense', 20000), ('expense', 10000), ('expense', 3000), ('expense', 5000),
    ]
    assert {d['reason'] for d in dropped} == {'REQUESTED_ONLY', 'BALANCE_ONLY'}
    assert sum(d['amount_minor'] for d in drafts if d['entry_type'] == 'expense') == 38000


def test_speech_draft_holds_unreadable_partial_amounts_for_manual_review():
    note = 'করিম থেকে একসো কুডি তাকা পেলাম। আশাকে দুশো তলিষ তাকা দিলাম। হাসান থেকে চারসো আসিতা কা পেলাম।'
    drafts, _, _ = vb.split_note(note, TODAY, 'BDT', 2, use_ai=False, source='speech')
    assert [draft['amount_minor'] for draft in drafts] == [12000, 0, 0]
    assert [draft['needs_review'] for draft in drafts] == [False, True, True]  # a clear amount is ready, a misheard one waits
    assert 'Part of the amount is unclear. Enter the amount you heard.' in drafts[1]['warnings']


@pytest.mark.parametrize('note', ['রহিম ৫০০০ টাকা দেয় নাই', 'ওকে ২০০ টাকা দিতে পারিনি'])
def test_bangla_spaced_negations_remain_out_of_the_drafts(note):
    drafts, dropped, _ = vb.split_note(note, TODAY, 'BDT', 2, use_ai=False)
    assert not drafts and dropped[0]['reason'] == 'NOT_PAID'


def test_public_competition_demo_runs_engines_without_an_account(world):
    c, _ = world
    assert c.get('/api/session').status_code == 401
    response = c.get('/api/competition/demo')
    assert response.status_code == 200
    data = response.json()
    assert data['voice']['method'] == 'rules'
    assert [d['amount_minor'] for d in data['voice']['drafts']] == [500000, 30000, 1200000, 185000]
    assert [d['reason'] for d in data['voice']['dropped']] == ['NOT_PAID']
    assert data['radar']['habit']['level'] == 'alert'
    assert data['radar']['habit']['receivables'][0]['habit_days'] == 8
    assert data['radar']['habit']['outlooks']['on_time']['first_shortfall_on'] is None
    assert data['radar']['overdue']['level'] == 'watch'
    week = data['weekly_voice']['drafts']
    assert [d['category'] for d in week] == ['transport', 'stock', 'salary', 'utilities', 'delivery', 'rent', 'packaging']
    assert [d['amount_minor'] for d in week] == [120000, 500000, 350000, 210000, 90000, 800000, 125000]
    assert all(d['entry_type'] == 'expense' and not d['needs_review'] for d in week)
    assert len({d['effective_on'] for d in week}) == 7
    assert sum(d['amount_minor'] for d in week) == 2195000
    pasted = c.post('/api/competition/drafts', json={'transcript': 'আমি ৳৩০ দিয়ে নাস্তা কিনলাম।'})
    assert pasted.status_code == 200 and pasted.json()['drafts'][0]['amount_minor'] == 3000
    assert c.get('/api/session').status_code == 401


def test_too_many_entries_are_reported_not_silently_dropped():
    raw = [{'evidence': 'bhara 100 dilam', 'amount': 100, 'type': 'expense'}] * (vb.MAX_ENTRIES + 5)
    _, dropped = vb.checked_drafts(raw, 'bhara 100 dilam', TODAY, 'BDT', 2)
    assert dropped[0] == {'evidence': '', 'reason': 'TOO_MANY_ENTRIES', 'count': 5}


def test_batch_replay_with_changed_amounts_is_refused(world):  # noqa: F811
    import uuid
    c, _ = world
    signup(c, 'batch_replay')
    revision = c.get('/api/workspace').json()['dataset_revision']
    records = [dict(request_id=str(uuid.uuid4()), kind='cash', amount_minor=10000 * (i + 1), effective_on=str(TODAY - __import__('datetime').timedelta(days=0)),
                    direction='outflow', status='cleared', memo='') for i in range(2)]
    first = c.post('/api/workspace/records/batch', json={'expected_revision': revision, 'records': records})
    assert first.status_code == 201
    same = c.post('/api/workspace/records/batch', json={'expected_revision': revision, 'records': records})
    assert same.status_code == 201 and same.json()['replayed'] is True
    edited = [dict(records[0], amount_minor=99999), records[1]]
    assert c.post('/api/workspace/records/batch', json={'expected_revision': revision, 'records': edited}).status_code == 409


@pytest.mark.parametrize('note', ['amake sadia 500 tk dise and gotokal ami 600 tk paisi rahim theke',
                                  'আমাকে সাদিয়া ৫০০ টাকা দিসে আর গতকাল আমি ৬০০ টাকা পাইসি রহিম থেকে'])
def test_two_payments_in_one_sentence_need_no_full_stop(note):
    drafts, dropped, _ = vb.split_note(note, TODAY, 'BDT', 2, use_ai=False)
    assert dropped == []
    assert [(d['amount_minor'], d['effective_on'], d['entry_type']) for d in drafts] == [
        (50000, '2026-11-24', 'income'),   # "amake ... dise": someone gave money to the owner, today
        (60000, '2026-11-23', 'income')]   # "gotokal ... paisi": received yesterday


@pytest.mark.parametrize('note, reason', [
    ('500 taka dilam na', 'NOT_PAID'),              # "I did not give 500"
    ('500 টাকা দিলাম না', 'NOT_PAID'),
    ('rahim 300 taka dibe kal', 'PLANNED'),         # "Rahim will give 300 tomorrow"
    ('রহিম কাল ৩০০ টাকা দিবে', 'PLANNED'),
    ('বিকাশে ৫০০ টাকা পাবো', 'PLANNED')])
def test_not_paid_and_promised_money_never_become_drafts(note, reason):
    drafts, dropped, _ = vb.split_note(note, TODAY, 'BDT', 2, use_ai=False)
    assert drafts == [] and [d['reason'] for d in dropped] == [reason]


@pytest.mark.parametrize('note, entry_type, amount', [
    ('Karim 700 taka ferot dise', 'income', 70000),    # someone paid money back to the owner
    ('করিম ৭০০ টাকা ফেরত দিসে', 'income', 70000),
    ('ami ferot dilam 200 taka', 'expense', 20000),    # the owner paid money back
    ('500 na na 600 taka dilam', 'expense', 60000)])   # "na na" is a correction, not "did not"
def test_refunds_and_corrections_keep_the_right_direction(note, entry_type, amount):
    drafts, dropped, _ = vb.split_note(note, TODAY, 'BDT', 2, use_ai=False)
    assert dropped == [] and [(d['entry_type'], d['amount_minor']) for d in drafts] == [(entry_type, amount)]


# ---------- a whole day said in one breath ----------
BREATH_DAY = date(2026, 12, 13)


def read_note(text):
    drafts, dropped, _ = vb.split_note(text, BREATH_DAY, 'BDT', 2, use_ai=False)
    return [(d['entry_type'], d['amount_minor'] // 100, d['effective_on'][-2:]) for d in drafts], [d['reason'] for d in dropped]


@pytest.mark.parametrize('text,want', [
    ('Rohim give me 500 taka yesterday and today I give Fahim 100 taka.', [('income', 500, '12'), ('expense', 100, '13')]),
    ('aj dokan vara 5000 taka dilam transport 300 taka rahim theke 12000 taka paichi ar cha nasta 150 taka',
     [('expense', 5000, '13'), ('expense', 300, '13'), ('income', 12000, '13'), ('expense', 150, '13')]),
    ('আজ দোকান ভাড়া ৫,০০০ টাকা দিলাম ট্রান্সপোর্ট ৩০০ টাকা রহিম থেকে ১২,০০০ টাকা পাইছি আর চা নাস্তা ১৫০ টাকা',
     [('expense', 5000, '13'), ('expense', 300, '13'), ('income', 12000, '13'), ('expense', 150, '13')]),
    ('today I paid rent 5000 transport 300 received 12000 from Rahim paid 150 for snacks',
     [('expense', 5000, '13'), ('expense', 300, '13'), ('income', 12000, '13'), ('expense', 150, '13')]),
    ('karim 500 dilam rahim 500 dilam', [('expense', 500, '13'), ('expense', 500, '13')]),
    ('চা নাস্তা দেড়শো টাকা', [('expense', 150, '13')]),
    ('12 december rahim theke 500 taka pelam', [('income', 500, '12')]),
])
def test_a_day_in_one_breath_becomes_one_entry_for_each_payment(text, want):
    assert read_note(text) == (want, [])


@pytest.mark.parametrize('text,kind', [
    ('Karim gave me 700 taka', 'income'), ('Karim paid me 700 taka', 'income'), ('Karim sent 1,700 taka to me', 'income'),
    ('I gave Karim 700 taka', 'expense'), ('Rent paid 700', 'expense'), ('জামাল ভাই আমাকে ৭০০ টাকা দিয়েছে', 'income'), ('জামাল ভাইকে ৭০০ টাকা দিলাম', 'expense')])
def test_who_gave_the_money_decides_its_direction(text, kind):
    drafts, _, _ = vb.split_note(text, BREATH_DAY, 'BDT', 2, use_ai=False)
    assert [d['entry_type'] for d in drafts] == [kind] and not drafts[0]['needs_review']


@pytest.mark.parametrize('text', ['Karim gave 700 taka', 'rohim 700 taka dise', 'জামাল ভাই ৭০০ টাকা দিয়েছে'])
def test_money_given_by_someone_is_income_that_the_owner_checks(text):
    drafts, _, _ = vb.split_note(text, BREATH_DAY, 'BDT', 2, use_ai=False)
    assert drafts[0]['entry_type'] == 'income' and drafts[0]['needs_review']


def test_unsafe_notes_are_left_for_the_owner():
    assert read_note('rohim 500 taka dey nai karim theke 300 taka pelam') == ([('income', 300, '13')], ['NOT_PAID'])
    assert read_note('1000 takar moddhe 500 taka dilam') == ([], ['AMBIGUOUS_AMOUNT'])
    assert read_note('500 600 taka') == ([], ['AMBIGUOUS_AMOUNT'])
    assert read_note('dokan vara 5000 dilam transport 300, mot khoroch 5300 taka') == ([('expense', 5000, '13'), ('expense', 300, '13')], ['BALANCE_ONLY'])


def test_thousands_of_made_up_day_notes():
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location('check_day_notes', Path(__file__).parents[2] / 'scripts/check_day_notes.py')
    notes = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(notes)
    result, _ = notes.run(1500, seed=7)
    assert result['wrong'] == 0 and result['right'] >= 1490


def test_words_heard_in_a_shop_keep_the_money_in_the_right_direction():
    """Found by walking through the app as a shopkeeper on 14 December 2026."""
    assert vb.intent('করিম ভাই ২০০০ টাকা দিয়া গেল') == 'income'
    assert vb.intent('karim 2000 taka diya gelo') == 'income'
    assert vb.intent('ঘর থেকে ৫০০০ টাকা আইনা দোকানে দিলাম') == 'income'
    assert vb.intent('রহিমকে ৫০০ টাকা ফেরত দিলাম') == 'expense'
    assert vb.intent('রহিম ৫০০ টাকা ফেরত দিল') == 'income'
    assert vb.intent('৩ হাজার টাকার মাল ফেরত দিলাম') == 'unclear'


def test_the_rest_a_customer_owes_is_not_the_owners_bill():
    text = 'করিম ভাই ২০০০ টাকা দিয়ে গেল, আর ১৫০০ বাকি'
    drafts, dropped = vb.checked_drafts(vb.rule_entries(text), text, TODAY, 'BDT', 2, from_rules=True)
    assert [(d['entry_type'], d['amount_minor']) for d in drafts] == [('income', 200000)]
    assert [d['reason'] for d in dropped] == ['PLANNED']


# ---------- goods on credit, spelling of what was heard, customers' dues ----------
NIGHT = date(2026, 12, 26)
SAID_BY_THE_OWNER = 'আমি 500 টাকা রহিমকে দিলাম গতকালকে, এবং রহিম বিল্ডার থেকে আমার কাছে 5,000 টাকার একটি মাল এসেছে। এইটা আমাকে দিতে হবে তাকে 28 ডিসেম্বর।'


@pytest.mark.parametrize('note', [
    SAID_BY_THE_OWNER,
    'আমি ৫০০ টাকা রহিমকে দিলাম গতকালকে এবং রহিম বিল্ডার থেকে আমার কাছে ৫০০০ টাকার একটি মাল এসেছে এইটা আমাকে দিতে হবে তাকে ২৮ ডিসেম্বর',
    'আমি পাঁচশ টাকা রহিমকে দিলাম গতকালকে এবং রহিম বিল্ডার থেকে আমার কাছে পাঁচ হাজার টাকার একটি মাল এসেছে। এটা আমাকে দিতে হবে তাকে আঠাশে ডিসেম্বর।',
    'ami 500 taka rahim ke dilam gotokal, ebong rahim builder theke amar kache 5000 takar mal esheche. eita amake dite hobe 28 december',
    'Yesterday I gave Rahim 500 taka, and goods worth 5000 taka came from Rahim Builders. I have to pay him on 28 December.'])
def test_goods_that_came_and_the_day_they_must_be_paid_make_one_bill(note):
    drafts, dropped, _ = vb.split_note(note, NIGHT, 'BDT', 2, use_ai=False, source='speech')
    assert dropped == [] and not any(d['needs_review'] for d in drafts)
    paid, bill = drafts
    assert (paid['entry_type'], paid['amount_minor'], paid['effective_on']) == ('expense', 50000, '2026-12-25')
    assert (bill['entry_type'], bill['amount_minor'], bill['due_on']) == ('bill', 500000, '2026-12-28')
    assert paid['party'].lower() in ('রহিম', 'rahim') and bill['vendor_name'].lower() in ('রহিম বিল্ডার', 'rahim builder', 'rahim builders')


@pytest.mark.parametrize('note, amount, due', [
    ('করিম সাপ্লায়ার থেকে ১২ হাজার টাকার মাল আনলাম, টাকা দিব ৩০ তারিখ', 1200000, '2026-12-30'),
    ('রহিম ট্রেডার্স থেকে ৫০০০ টাকার চাল বাকিতে কিনলাম, আগামী সপ্তাহে দিব', 500000, '2027-01-02'),
    ('ঢাকা প্যাকেজিং থেকে ৩৫ হাজার টাকার মাল আনলাম, টাকা দিতে হবে পাঁচ দিন পরে', 3500000, '2026-12-31')])
def test_a_promise_after_the_goods_sets_the_due_day(note, amount, due):
    drafts, _, _ = vb.split_note(note, NIGHT, 'BDT', 2, use_ai=False)
    assert [(d['entry_type'], d['amount_minor'], d['due_on'], d['effective_on']) for d in drafts] == [('bill', amount, due, '2026-12-26')]


def test_goods_with_no_word_about_payment_wait_for_the_owner():
    drafts, _, _ = vb.split_note('রহিম বিল্ডার থেকে ৫০০০ টাকার মাল এসেছে', NIGHT, 'BDT', 2, use_ai=False)
    assert drafts[0]['entry_type'] == 'bill' and drafts[0]['needs_review']
    drafts, _, _ = vb.split_note('৫০০০ টাকার মাল কিনলাম', NIGHT, 'BDT', 2, use_ai=False)
    assert drafts[0]['entry_type'] == 'expense' and not drafts[0]['needs_review']


@pytest.mark.parametrize('words, day', [
    ('২৮ ডিসেম্বর', '2026-12-28'), ('১ জানুয়ারি', '2027-01-01'), ('২০ ডিসেম্বরে', '2027-12-20'), ('৩০ তারিখে', '2026-12-30'), ('৫ তারিখ', '2027-01-05'),
    ('শুক্রবার', '2027-01-01'), ('শনিবার', '2027-01-02'), ('আগামীকাল', '2026-12-27'), ('পরশু', '2026-12-28'), ('next week', '2027-01-02'),
    ('10 din pore', '2027-01-05'), ('মাসের শেষে', '2026-12-31'), ('তিরিশ তারিখে', '2026-12-30'), ('মাল', None)])
def test_due_days_are_never_in_the_past(words, day):
    found = vb.due_day(words, NIGHT)
    assert (found and found.isoformat()) == day


@pytest.mark.parametrize('heard, meant', [
    ('পাছ হাজার টাকার একটি মাল এশেছে', 'পাঁচ হাজার টাকার একটি মাল এসেছে'), ('সাডে বারো হাজার টাকা', 'সাড়ে বারো হাজার টাকা'),
    ('আঠারো স পনচাস টাকা', 'আঠারো শ পঞ্চাশ টাকা'), ('দেদ হাজাট টাকা', 'দেড় হাজার টাকা'), ('পোয়েত্রিশ হাজার তাকার মাল', 'পঁয়ত্রিশ হাজার টাকার মাল'),
    # Real words that only sound like a number or like taka stay as they are.
    ('থাকা খাওয়া ৫০০ টাকা', 'থাকা খাওয়া ৫০০ টাকা'), ('সার কিনলাম ২০০ টাকার', 'সার কিনলাম ২০০ টাকার'), ('পাশ থেকে মাছ কিনলাম', 'পাশ থেকে মাছ কিনলাম')])
def test_misheard_spelling_is_mended_without_changing_other_words(heard, meant):
    import unicodedata
    assert vb.mend(heard) == unicodedata.normalize('NFC', meant)


def test_a_misheard_amount_is_kept_for_the_owner_to_fill_in():
    drafts, _, _ = vb.split_note('ঢাকা প্যাকেজিং থেকে তেশো টাকার মাল আনলাম', NIGHT, 'BDT', 2, use_ai=False, source='speech')
    assert [(d['amount_minor'], d['needs_review']) for d in drafts] == [(0, True)]
    drafts, _, _ = vb.split_note('রহিমকে পাঁচ টাকা দিলাম', NIGHT, 'BDT', 2, use_ai=False, source='speech')
    assert drafts[0]['needs_review'] and 'This amount is very small. Check it against the recording.' in drafts[0]['warnings']


def test_what_a_customer_owes_is_offered_as_a_due_and_not_as_cash():
    def dues(note):
        assert not any(d['entry_type'] in ('expense', 'bill') for d in vb.split_note(note, NIGHT, 'BDT', 2, use_ai=False)[0])
        return [(d['name'], d['amount_minor'], d['due_on']) for d in vb.customer_dues(note, NIGHT, 2)]
    assert dues('সালমা ৮০০ টাকা বাকিতে নিয়েছে, ১ জানুয়ারি দিবে') == [('সালমা', 80000, '2027-01-01')]
    assert dues('করিম ভাই আমার থেকে তেইশশো টাকার মাল বাকিতে নিছে, বলছে শুক্রবার দিবে।') == [('করিম ভাই', 230000, '2027-01-01')]
    assert dues('করিম ভাই ২০০০ টাকা দিয়ে গেল, আর ১৫০০ বাকি') == [('করিম ভাই', 150000, '2027-01-02')]
    assert dues('Salma took goods on credit 800 taka, she will pay on 1 January') == [('Salma', 80000, '2027-01-01')]
    assert dues('করিমের কাছে ৮০০ টাকা পাব') == [('করিম', 80000, '2027-01-02')]
    assert dues('সালমার কাছে ৫০০ টাকা পাব') == [('সালমা', 50000, '2027-01-02')]
    assert vb.customer_dues('রহিমকে ৫০০ টাকা দিলাম', NIGHT, 2) == []


def test_google_speech_model_is_asked_first_and_its_failure_is_remembered(monkeypatch):
    seen = []

    def handle(request):
        body = json.loads(request.content)
        seen.append((request.url.path, body.get('model')))
        if body.get('model') == 'gemini-transcribe-1':
            return httpx.Response(404)
        assert body['input'][0]['type'] == 'audio' and 'bn-BD' in body['generation_config']['transcription_config']['language_codes']
        return httpx.Response(200, json={'steps': [{'type': 'model_output', 'content': [{'type': 'text', 'text': 'রহিমকে ৫০০ টাকা দিলাম'}]}]})
    monkeypatch.setattr(vb, 'TRANSPORT', httpx.MockTransport(handle))
    monkeypatch.setattr(vb, '_speech_rest', {})
    monkeypatch.setenv('CAPZORYX_CHAT_GEMINI_KEY', 'gm_test')
    for _ in range(2):
        text, model = vb.gemini_transcript(b'x' * 2000, 'audio/webm;codecs=opus', 'bn', 'রহিম', vb.time.monotonic() + 30)
        assert (text, model) == ('রহিমকে ৫০০ টাকা দিলাম', 'gemini-3.5-transcribe')
    assert [model for _, model in seen] == ['gemini-transcribe-1', 'gemini-3.5-transcribe', 'gemini-3.5-transcribe']


def test_payments_two_models_heard_are_confirmed_one_by_one():
    chosen = 'আজ ভাড়া ৫০০০ টাকা দিলাম, নাস্তা ৬০ টাকা দিলাম'
    other = 'আজ ভাড়া ৫০০০ টাকা দিলাম, নাস্তা ১৬০ টাকা দিলাম'
    assert vb.confirmed_amounts(chosen, [other], 'BDT', NIGHT) == [['expense', 500000]]
    assert vb.confirmed_amounts(chosen, [], 'BDT', NIGHT) == []


def test_two_models_that_heard_the_same_money_outvote_the_third(monkeypatch):
    heard = {vb.WHISPER_MODELS[0]: 'রহিমকে ৫০০ টাকা দিলাম', vb.WHISPER_MODELS[1]: 'রহিমকে পাঁচশ টাকা দিলাম'}
    monkeypatch.setattr(vb, 'whisper', lambda *args, models: (heard[models[0]], models[0], False))
    monkeypatch.setattr(vb, '_gemini_speech_key', lambda: 'k')
    monkeypatch.setattr(vb, 'gemini_transcript', lambda *args: ('রহিমকে ৬০০ টাকা দিলাম', 'gemini-transcribe-1'))
    text, model, others, agreement = vb.compare_transcriptions(b'a', 'audio/wav', 'bn', '', 'BDT', NIGHT)
    assert (text, agreement) == ('রহিমকে ৫০০ টাকা দিলাম', 'agree') and len(others) == 2


def test_ai_bill_takes_its_due_day_and_name_only_from_the_words(monkeypatch):
    _ai(monkeypatch, [{'evidence': 'রহিম বিল্ডার থেকে আমার কাছে 5,000 টাকার একটি মাল এসেছে। এইটা আমাকে দিতে হবে তাকে 28 ডিসেম্বর', 'amount': 5000,
                       'type': 'bill', 'due': '28 ডিসেম্বর', 'party': 'আকাশ স্টোর'}])
    drafts, _, method = vb.split_note(SAID_BY_THE_OWNER, NIGHT, 'BDT', 2)
    bill = next(d for d in drafts if d['entry_type'] == 'bill')
    assert method == 'ai' and bill['due_on'] == '2026-12-28' and bill['vendor_name'] == 'রহিম বিল্ডার'  # the invented shop name is not used
