"""One test for each bug found in the last check before the finals (25 December 2026)."""
import sqlite3
import sys
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest

from api.app import advisor, hisab_hosted, note_reader, read_cache, security as sec, voice_batch
from api.app.assist import supplier_code
from api.app.chat import brain, owner, understand
from api.app.copilot.books import window_days
from api.app.services.statements import parse_minor
from api.app.services.wallet import parse_payment
from api.tests.test_accounts import PASSWORD, signup, world  # noqa: F401
from api.tests.test_market import net, setup_gold  # noqa: F401

DHAKA = timezone(timedelta(hours=6))


@pytest.fixture
def clock(monkeypatch):
    """Set the Dhaka day, at noon, everywhere the app reads it."""
    def at(day):
        stamp = int(datetime.combine(day, datetime.min.time(), DHAKA).timestamp()) + 12 * 3600

        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime.fromtimestamp(stamp, tz)
        monkeypatch.setattr(sec, 'now', lambda: stamp)
        monkeypatch.setattr(read_cache, 'datetime', Clock)
        for name, module in list(sys.modules.items()):
            if name.startswith('api.app') and hasattr(module, 'today_bd'):
                monkeypatch.setattr(module, 'today_bd', lambda: day)
    return at


def login(c, name):
    assert c.post('/api/auth/login', json={'username': name, 'password': PASSWORD}).status_code == 200


def record(c, day, **fields):
    body = dict(request_id=str(uuid.uuid4()), kind='cash', amount_minor=1000, effective_on=str(day),
                expected_revision=c.get('/api/workspace').json()['dataset_revision'])
    return c.post('/api/workspace/records', json=dict(body, **fields))


def test_a_quiet_shop_is_read_as_of_today(world, clock):  # noqa: F811
    c, path = world
    clock(date(2026, 8, 1))
    business = signup(c, 'quiet_shop')['business_id']
    assert record(c, '2026-08-01', amount_minor=500_000).status_code == 201
    clock(date(2026, 12, 25))
    login(c, 'quiet_shop')
    book = c.get('/api/workspace').json()
    assert book['snapshot']['as_of'] == '2026-12-25'
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    facts = read_cache.compute(db, business)
    assert facts['as_of'] == '2026-12-25' and facts['credit']['freshness']['days_since_last_record'] == 146
    # The dashboard sends back the date it was shown, so the what-if screens still answer.
    scenario = c.post('/api/cashflow/scenarios', json={'as_of': '2026-12-25', 'horizon_days': 7, 'reserve_minor': 0})
    assert scenario.status_code == 200, scenario.text


def test_a_paid_bill_keeps_its_payment_date(world, clock):  # noqa: F811
    c, _ = world
    clock(date(2026, 11, 20))
    signup(c, 'bill_date')
    assert record(c, '2026-11-20', amount_minor=10_000_000).status_code == 201
    assert record(c, '2026-11-20', kind='invoice', vendor_id='sup', invoice_number='A1', amount_minor=4_000_000,
                  due_on='2026-11-25', trust_vendor=True).status_code == 201
    clock(date(2026, 11, 21))
    login(c, 'bill_date')
    proposal = c.post('/api/proposals', json={'invoice_id': c.get('/api/workspace').json()['invoices'][0]['invoice_id']}).json()
    assert c.post(f"/api/proposals/{proposal['proposal_id']}/approve", json={
        'proposal_hash': proposal['action_hash'], 'decision': 'approve', 'solo_confirmed': True}).status_code == 200
    clock(date(2026, 12, 26))
    login(c, 'bill_date')
    assert record(c, '2026-12-26').status_code == 201
    paid = [e for e in c.get('/api/workspace').json()['events'] if e['source_record_id'].startswith('posted-')]
    assert [e['effective_on'] for e in paid] == ['2026-11-21']


def test_a_salary_cannot_be_removed_behind_its_payslip(world):  # noqa: F811
    c, _ = world
    signup(c, 'salary_shop')
    assert c.post('/api/payroll/employees', json={'name': 'Rahim', 'salary_minor': 2_000_000}).status_code in (200, 201)
    assert c.post('/api/payroll/salaries', json={'period': '2026-12'}).json()['paid'] == 1
    assert c.get('/api/workspace/cash-corrections').json()['rows'] == []


def test_impossible_dates_are_refused_not_crashes(world):  # noqa: F811
    c, _ = world
    signup(c, 'odd_dates')
    assert c.post('/api/payroll/bonus', json={'request_id': '0' * 36, 'period': '0000-01', 'amount_minor': 5}).status_code == 422
    assert record(c, '2026-12-01', kind='invoice', vendor_id='sup', invoice_number='Z', due_on='9999-12-31').status_code == 422
    customer = c.post('/api/workspace/customers', json={'request_id': str(uuid.uuid4()), 'name': 'Karim'}).json()['id']
    assert c.post('/api/workspace/receivables', json=dict(
        request_id=str(uuid.uuid4()), customer_id=customer, currency='BDT', amount_minor=100, issued_on='2026-12-01',
        due_on='9999-12-31')).status_code == 422
    assert c.get('/api/workspace').status_code == 200


def test_a_wallet_message_already_in_the_statement_is_not_counted_twice(world):  # noqa: F811
    c, path = world
    business = signup(c, 'two_sources')['business_id']
    today = date.fromisoformat(c.get('/api/workspace').json()['snapshot']['as_of'])
    source = record(c, today, amount_minor=50_000).json()['source_id']
    with sqlite3.connect(path) as db:  # what a statement import leaves behind for that row
        db.execute("INSERT INTO statement_imports VALUES ('imp',?,'hash','csv',1,1,0,0,0)", (business,))
        db.execute("INSERT INTO statement_rows VALUES (?,'row','eco','imp',?)", (business, source))
    shared = c.post('/api/payments/share', json={'text': f'bKash: You received Tk 500 from Meghna. TrxID AAB1CD23EF. {today}',
                                                 'source': 'shared_text'})
    assert shared.status_code in (200, 201), shared.text
    refused = c.post(f"/api/payments/{shared.json()['id']}/confirm", json={'checked_wallet': True})
    assert refused.status_code == 409 and refused.json()['error']['code'] == 'WALLET_IN_STATEMENT'
    assert c.get('/api/workspace').json()['snapshot']['balance_minor'] == 50_000


@pytest.mark.parametrize('text,minor', [('1,50,000.00', 15_000_000), ('12,34,567', 123_456_700), ('1,234,567.50', 123_456_750), ('500', 50_000)])
def test_lakh_commas_are_read(text, minor):
    assert parse_minor(text, 2) == minor
    seen = parse_payment(f'bKash: You received Tk {text} from Meghna. TrxID AAB1CD23EF. 2026-12-24', today=date(2026, 12, 25))
    assert seen.amount_minor == minor


@pytest.mark.parametrize('text', ['1,5,000', '15,00', '1,50,00'])
def test_broken_commas_are_still_refused(text):
    with pytest.raises(ValueError):
        parse_minor(text, 2)


def test_product_import_uses_the_currency_of_the_shop(world):  # noqa: F811
    c, _ = world
    made = c.post('/api/auth/signup', json={'username': 'yen_shop', 'password': PASSWORD, 'currency': 'JPY'})
    assert made.status_code == 201, made.text
    products = c.post('/api/business/import', json={'csv': 'Product,Cost,Price\nTea,100,150\n'}).json()['products']
    assert (products[0]['cost_minor'], products[0]['price_minor']) == (100, 150)
    assert advisor.m(150, 'JPY') == 'JPY 150' and advisor.m(15000, 'BDT') == 'BDT 150.00'


def test_a_price_dated_today_in_dhaka_is_accepted_before_six_in_the_morning(world, net, clock):  # noqa: F811
    c, _ = world
    signup(c, 'early_price')
    setup_gold(c)
    day = datetime.now(timezone.utc).date() + timedelta(days=1)  # just after midnight in Dhaka it is still yesterday in UTC
    clock(day)
    login(c, 'early_price')
    quote = dict(indicator='gold_22k_local', value_minor=1, source='BAJUS')
    assert c.post('/api/market/quotes', json=dict(quote, observed_on=str(day))).status_code == 201
    assert c.post('/api/market/quotes', json=dict(quote, observed_on=str(day + timedelta(days=1)))).status_code == 422


@pytest.mark.parametrize('text,kind,value', [
    ('poune dui lakh taka pelam', 'in', 175_000), ('পৌনে দুই লাখ টাকা পেলাম', 'in', 175_000), ('সোয়া লাখ টাকা দিলাম', 'out', 125_000),
    ('সোয়া দুই হাজার টাকা দিলাম', 'out', 2_250), ('সাড়ে তিনশ টাকা দিলাম', 'out', 350), ('পৌনে দুইশ টাকা দিলাম', 'out', 175),
    ('bakite 3000 taka mal nilam', 'due', 3_000), ('Rahim bakite 500 taka nilo', 'owed', 500),
    ('On 2026-11-21 I paid BDT 1250 to Rahman', 'out', 1_250)])
def test_amount_words_and_direction(text, kind, value):
    assert note_reader.read(text)[:2] == (kind, value)
    if '3000' not in text and '2026' not in text:
        assert voice_batch.spoken_amounts(text) == {value}


def test_the_hosted_reader_checks_direction_and_day():
    today = date(2026, 12, 25)
    assert hisab_hosted.facts('Karim paid 500', today) is None  # money in: never drafted as money out
    assert hisab_hosted.facts('I paid Karim 500', today)[1] == 'outflow'
    assert hisab_hosted.facts('পরশু রহিমকে ৫০০ টাকা দিলাম', today)[2] == date(2026, 12, 23)
    assert hisab_hosted.facts('পৌনে 2 লাখ টাকা দিলাম', today) is None


@pytest.mark.parametrize('text,window', [
    ('ajker khoroch', 'today'), ('goto masher bikri', 'last_month'), ('ডিসেম্বরে খরচ কত', 'm12'), ('নভেম্বরের আয় কত', 'm11'),
    ('last year income', 'last_year'), ('গত বছর খরচ কত', 'last_year'), ('গত ৭ দিনে বিক্রি কত', 'd7'), ('expenses in the last 30 days', 'd30'),
    ('how much did I sell', None)])
def test_periods_are_understood(text, window):
    assert understand.parse(text).window == window


def test_period_dates(clock):
    clock(date(2026, 12, 25))
    assert window_days('d7', date(1970, 1, 1)) == (date(2026, 12, 19), date(2026, 12, 25))
    assert window_days('last_year', date(1970, 1, 1)) == (date(2025, 1, 1), date(2025, 12, 31))


@pytest.mark.parametrize('text,topic', [
    ('amar dokaner obostha kemon', 'summary'), ('ajker hisab', 'summary'), ('amar kache ke ke taka pabe', 'payables'),
    ('আমি কাকে টাকা দেব', 'payables'), ('ami kar kache taka pabo', 'receivables'), ('আজ কত টাকা এলো', 'income'), ('aj koto taka gelo', 'expenses')])
def test_common_shop_questions(text, topic):
    assert understand.parse(text).topic == topic


def test_advice_questions_and_spoken_amounts():
    for text in ('How can I increase my sales?', 'kivabe khoroch komabo', 'কীভাবে বিক্রি বাড়াব?', 'ways to cut my expenses'):
        assert brain.HOW_TO.search(text)
    assert not brain.HOW_TO.search('how much did my sales increase')
    assert owner.amount('can I spend two lakh on stock?') == 200_000 and owner.amount('can I hire one person?') is None


def test_bangla_overdue_question_and_clean_descriptions():
    asked = understand.parse('কোন বিলগুলোর মেয়াদ পার হয়ে গেছে?')
    assert asked.topic == 'payables' and asked.overdue
    assert voice_batch.FILLER.sub(' ', '২০০০ টাকার বিক্রি').split() == ['২০০০', 'বিক্রি']


def test_a_silent_model_is_not_blamed_on_the_question(world, monkeypatch):  # noqa: F811
    from api.app.chat import llm
    from api.app.chat.brain import Context
    c, path = world
    member = signup(c, 'silent_model')
    monkeypatch.setattr(llm, 'reply', lambda *a, **k: (None, None))
    with sqlite3.connect(path) as db:
        db.row_factory = sqlite3.Row
        ctx = Context(channel='web', chat_hash='x' * 64, business=member['business_id'], user=member['user_id'])
        reply = brain.ask_llm(db, ctx, 'Tell me something about penguins', 'en')
    assert not reply.understood and 'not answering just now' in reply.text


def test_two_suppliers_with_bangla_names_stay_two_suppliers(world):  # noqa: F811
    c = world[0]
    signup(c, 'bangla_suppliers')
    day = (datetime.now(DHAKA).date() - timedelta(days=1)).isoformat()
    for number, name in enumerate(('রহিম স্টোর', 'করিম ট্রেডার্স')):
        answer = record(c, day, kind='invoice', amount_minor=500000, vendor_id=supplier_code(name), invoice_number=f'বিল-{number}', due_on=day)
        assert answer.status_code == 201, answer.text
    saved = {row['vendor_id'] for row in c.get('/api/invoices').json()['invoices']}
    assert saved == {'রহিম-স্টোর', 'করিম-ট্রেডার্স'}


@pytest.mark.parametrize('name,code', [('Dhaka Packaging Ltd.', 'dhaka-packaging-ltd'), ('রহিম স্টোর', 'রহিম-স্টোর'),
                                       ('করিম ট্রেডার্স (মিরপুর)', 'করিম-ট্রেডার্স-মিরপুর'), (' -- ', '')])
def test_supplier_code_matches_the_web_app(name, code):
    assert supplier_code(name) == code


@pytest.mark.parametrize('bad', ['a b', '<x>', '-x', 'a\u202eb', ''])
def test_a_supplier_code_is_still_checked(bad):
    from pydantic import TypeAdapter, ValidationError
    from api.app.contracts import VendorId
    with pytest.raises(ValidationError):
        TypeAdapter(VendorId).validate_python(bad)


@pytest.mark.parametrize('note', ['আজ পৌনে দুই লাখ টাকা পেলাম', 'দেড় হাজার টাকা দিলাম', 'সাড়ে তিন হাজার টাকা পেলাম', 'I got 5000 taka'])
def test_the_words_of_an_amount_are_not_a_description(note):
    assert voice_batch._title(note) == ''


def test_a_bill_number_in_bangla_is_saved_and_still_checked_for_duplicates(world):  # noqa: F811
    c = world[0]
    signup(c, 'bangla_number')
    day = datetime.now(DHAKA).date().isoformat()
    bill = dict(kind='invoice', vendor_id='রহিম-স্টোর', due_on=day)
    assert record(c, day, amount_minor=800000, invoice_number='বিল-০০১', **bill).status_code == 201
    assert record(c, day, amount_minor=900000, invoice_number='বিল-০০২', **bill).status_code == 201
    assert record(c, day, amount_minor=700000, invoice_number='বিল ০০১', **bill).status_code == 422  # the same number, another amount
    assert record(c, day, amount_minor=700000, invoice_number='--', **bill).status_code == 422


def test_the_chat_answers_about_a_supplier_and_lists_the_open_bills(world, monkeypatch):  # noqa: F811
    from api.app import security as sec
    monkeypatch.setattr(sec, 'budget', lambda *a, **k: None)
    monkeypatch.setattr(sec, 'budgets', lambda *a, **k: None)
    c = world[0]
    signup(c, 'bangla_chat')
    day = datetime.now(DHAKA).date().isoformat()
    record(c, day, kind='cash', direction='inflow', amount_minor=5000000)
    for vendor, number, amount in (('রহিম-স্টোর', 'বিল-৭', 1245000), ('dhaka-power', 'DP-9', 300000)):
        assert record(c, day, kind='invoice', vendor_id=vendor, invoice_number=number, amount_minor=amount, due_on=day).status_code == 201

    def ask(text):
        return c.post('/api/chat/message', json={'text': text}).json()['text'].translate(str.maketrans('০১২৩৪৫৬৭৮৯', '0123456789'))
    for text in ('রহিম স্টোর কত টাকা পাবে?', 'রহিম স্টোর কত পাবে?', 'rohim store koto taka pabe', 'রহিম স্টোরকে কত দিতে হবে?'):
        assert '12,450' in ask(text) and '3,000' not in ask(text), text
    for text in ('কোন কোন বিল বাকি আছে?', 'কী কী বিল দিতে হবে?', 'ki ki bill dite hobe', 'kon kon bill baki ache'):
        assert '12,450' in ask(text) and '3,000' in ask(text), text
    assert 'Add records' in ask('বিল কীভাবে যোগ করব?')
    assert 'Prepare payment' in ask('বিল পেজ কী?')
    assert '12,450' not in ask('আমি কত টাকা পাব?')  # money coming in, not money owed


@pytest.mark.parametrize('said,amount', [
    ('এগারোশ', 1100), ('বারোশ', 1200), ('বারশ', 1200), ('পনেরোশো', 1500), ('পনেরশ', 1500), ('আঠারোশ', 1800), ('আঠার শ', 1800), ('উনিশশ', 1900),
    ('পঁচিশশ', 2500), ('আঠারোশ পঞ্চাশ', 1850), ('এক হাজার পাঁচশ', 1500), ('পাঁচশ', 500), ('atharosho', 1800), ('ponerosho ponchash', 1550), ('barosho', 1200)])
def test_hundreds_said_the_everyday_way(said, amount):
    from api.app.voice_batch import split_note
    drafts, _, _ = split_note(f'গতকাল চাল কিনলাম {said} টাকা', date(2026, 12, 25), 'BDT', 2, use_ai=False)
    assert [d['amount_minor'] for d in drafts] == [amount * 100]


def test_a_misheard_amount_is_asked_for_and_not_guessed():
    from api.app.voice_batch import split_note
    drafts, _, _ = split_note('গতকাল বিদ্যুৎ বিল দিয়েছি আঠার পঞ্চাশ টাকা', date(2026, 12, 25), 'BDT', 2, use_ai=False)
    assert [d['amount_minor'] for d in drafts] == [0] and drafts[0]['needs_review']
    drafts, _, _ = split_note('চার পাঁচ দিন আগে চাল কিনলাম পাঁচশ টাকা', date(2026, 12, 25), 'BDT', 2, use_ai=False)
    assert [d['amount_minor'] for d in drafts] == [50000]
