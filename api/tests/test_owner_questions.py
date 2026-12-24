"""Questions a shop owner or a finance manager asks, checked against figures worked out by hand for one fictional shop.

Cash is 150,000. Karim Traders owes 600,000 and usually pays about 20 days late; Meghna Stores owes 80,000 and pays on time.
Padma Fabrics must be paid 420,000 in six days and Dhaka Power 12,000 is already overdue.
"""
import sys
from datetime import date, timedelta

import pytest

from api.app import security as sec
from api.app.accounts import today_bd
from api.app.chat import links, owner, understand
from api.app.copilot import books
from api.tests.test_accounts import signup, world  # noqa: F401
from api.tests.test_chat_llm import providers  # noqa: F401
from api.tests.test_receivables import post

DAY = timedelta(days=1)


@pytest.fixture
def shop(world, providers, monkeypatch):  # noqa: F811
    monkeypatch.setattr(sec, 'budget', lambda *a, **k: None)
    monkeypatch.setattr(sec, 'budgets', lambda *a, **k: None)
    # Answers about "last month" and "an average month" follow the calendar, so the shop below always lives on one day.
    for name, module in list(sys.modules.items()):
        if (name == __name__ or name.startswith('api.app')) and hasattr(module, 'today_bd'):
            monkeypatch.setattr(module, 'today_bd', lambda: date(2026, 12, 14))
    c, _ = world
    signup(c, 'expert_owner')

    def day(n):
        return str(today_bd() + n * DAY)

    def record(**fields):
        done = post(c, 'records', expected_revision=c.get('/api/workspace').json()['dataset_revision'], **fields)
        assert done.status_code == 201, done.text
    for m in range(3):
        record(kind='cash', direction='inflow', amount_minor=40000000, effective_on=day(-35 - 30 * m), memo='Shop sales')
        record(kind='cash', direction='outflow', amount_minor=22000000, effective_on=day(-38 - 30 * m), memo='Fabric')
        record(kind='cash', direction='outflow', amount_minor=9000000, effective_on=day(-33 - 30 * m), memo='Workers wages')
    karim = post(c, 'customers', name='Karim Traders').json()['id']
    meghna = post(c, 'customers', name='Meghna Stores').json()['id']
    for who, amount, due, late in ((karim, 180000, 150, 19), (karim, 220000, 105, 20), (karim, 240000, 60, 21),
                                   (meghna, 90000, 80, 0), (meghna, 110000, 45, 0), (meghna, 100000, 20, 0)):
        bill = post(c, 'receivables', customer_id=who, currency='BDT', amount_minor=amount * 100, issued_on=day(-due - 30), due_on=day(-due)).json()['id']
        assert post(c, f'receivables/{bill}/settlements', amount_minor=amount * 100, received_on=day(-due + late)).status_code == 201
    post(c, 'receivables', customer_id=karim, currency='BDT', amount_minor=60000000, issued_on=day(-20), due_on=day(5))
    post(c, 'receivables', customer_id=meghna, currency='BDT', amount_minor=8000000, issued_on=day(-40), due_on=day(-4))
    have = c.get('/api/workspace').json()['snapshot']['balance_minor']
    record(kind='cash', direction='outflow', amount_minor=have - 15000000, effective_on=day(-40), memo='New sewing machines')
    record(kind='invoice', vendor_id='padma-fabrics', invoice_number='PF-318', amount_minor=42000000, effective_on=day(-10), due_on=day(6), memo='Winter fabric')
    record(kind='invoice', vendor_id='dhaka-power', invoice_number='DP-9', amount_minor=1200000, effective_on=day(-12), due_on=day(-1), memo='Electricity')
    return lambda text: c.post('/api/chat/message', json={'text': text}).json()


def test_cash_answers_use_how_late_customers_really_pay(shop):
    """On paper Karim's 600,000 lands a day before the 420,000 bill. At Karim's usual pace it does not."""
    for text in ('When will my cash run out?', 'Will I have enough cash next month?', 'Can I pay my workers on time?'):
        said = shop(text)['text']
        assert 'only if every customer pays on the due date' in said and '-৳2,02,000' in said, text
    assert 'shunner niche' in shop('cash kobe shesh hobe')['text'] and 'শূন্যের নিচে' in shop('কোন দিন নগদ শেষ হবে?')['text']
    assert '৳2,02,000 short' in shop('cash forecast next week')['text']


def test_can_i_afford_it(shop):
    assert shop('Can I afford to buy a machine for 200000?')['text'].startswith('Not safely. Spending ৳2,00,000')
    assert 'Kal ৳2,00,000' in shop('ami ki 2 lakh takar mal kinte parbo')['text']


def test_bills_come_in_the_order_to_pay_them(shop):
    for text in ('Which bill should I pay first?', 'kon bill age dibo', 'What bills are due this week?'):
        said = shop(text)['text']
        assert said.index('Dhaka Power') < said.index('Padma Fabrics'), text
    assert '৳4,32,000' in shop('What bills are due this week?')['text']


def test_customer_habit_and_bangla_names(shop):
    assert 'about 20 days late' in shop('Does Karim pay on time?')['text']
    assert '3 of 3' in shop('Meghna Stores pays on time?')['text']
    assert 'Karim Traders' in shop('করিম ১৫ দিন দেরি করলে কী হবে?')['text']
    assert links.same_name('রহিমের', 'rahim') and links.same_name('পদ্মা', 'padma')
    assert not links.same_name('কাল', 'kali') and not links.same_name('করিম', 'kamal')


def test_where_the_money_went(shop):
    said = shop('What was my biggest expense?')['text']
    assert said.index('Fabric') < said.index('Workers wages') and '৳6,60,000' in said
    assert '৳2,70,000 on "wages"' in shop('How much did I spend on wages?')['text']
    assert 'No entry' in shop('How much did I spend on fuel?')['text']


def test_owed_both_ways_and_single_words(shop):
    assert '৳4,32,000' in shop('ke amar kache taka pabe')['text'] and '৳৬,৮০,০০০' in shop('কে কে আমাকে টাকা দেয়নি?')['text']
    assert '৮০,০০০' in shop('overdue')['text']  # one word keeps the language of the question before it
    said = shop('Is my business profitable?')['text']
    assert 'not full profit' in said and shop('profit')['text'] == said


def test_a_window_is_never_swapped_for_all_time(shop):
    assert shop('kal koto khoroch korsi')['text'] == 'Gotokal kono khoroch hoy ni.'
    assert understand.parse('how much did I spend in October').window == 'm10' and understand.parse('may I ask my balance').window is None
    today = today_bd()
    start, end = books.window_days(f'm{today.month % 12 + 1}', date(2020, 1, 1))  # next month's name means last year
    assert start.year == today.year - (today.month < 12) and end < today
    first, last = books.window_days('last_week', date(2020, 1, 1))
    assert (last - first).days == 6 and first.weekday() == 5
    assert 'same days last month' in shop('compare this month with last month')['text']


def test_flat_rate_is_turned_into_a_yearly_cost(shop):
    """9% flat for a year in 12 instalments is 109,000 back on 100,000: about 17.7% a year by the instalment formula."""
    said = shop('9% flat loan vs 14% reducing which is cheaper')['text']
    assert '17.7%' in said and '14.9%' in said and 'reducing offer is cheaper' in said
    assert '২৪.১%' in shop('১২% ফ্ল্যাট রেট মানে কী')['text']
    assert owner.loan('0% flat', 'en') is None and owner.loan('99% flat for 12 months', 'en') is None


def test_help_and_finance_words(shop):
    assert 'current ratio' in shop('What is a current ratio?')['text'] and 'National Board of Revenue' in shop('How much tax do I pay?')['text']
    assert 'Share with a lender' in shop('How do I share my credit with a bank?')['text']
    assert 'Cash radar' in shop('How is the cash radar different from the forecast?')['text']
    assert 'reminder' in shop('Karim ke taka chaoar message likhe dao')['text']
    assert not shop('what is the capital of peru')['understood']


@pytest.mark.parametrize('text,value', [('2 lakh', 200000), ('1.5 lakh', 150000), ('৫০ হাজার', 50000), ('20k', 20000), ('1,20,000', 120000),
                                        ('in 15 days', None), ('12%', None), ('12 months', None)])
def test_amount_in_a_question(text, value):
    assert owner.amount(text) == value


def test_days_left_without_sales_uses_daily_costs_only(shop):
    """440,000 of fabric and 180,000 of wages in the last 69 days is 8,985 a day. The one machine is not a daily cost."""
    said = shop('how many days can I survive without sales')['text']
    assert 'about 16 days' in said and '৳8,985 a day over the last 69 days' in said and '৳10,60,000 is left out' in said
    assert 'pray 16 din' in shop('bikri bondho hole koto din cholbe')['text'] and '১৬ দিন' in shop('বিক্রি বন্ধ হলে কত দিন চলবে')['text']


def test_who_to_call_first_puts_late_money_before_large_money(shop):
    said = shop('who should I call first today')['text'].split('\n')
    assert said[1].startswith('1. Meghna Stores: ৳80,000 · overdue') and said[2].startswith('2. Karim Traders: ৳6,00,000')
    assert 'Karim Traders' in shop('karim ke aro baki dibo?')['text'] and '20 din deri' in shop('Karim ki time e taka dey?')['text']


def test_why_cash_fell_names_the_entries(shop):
    said = shop('why did my cash go down last month')['text']
    assert 'went down by ৳6,30,000' in said and 'New sewing machines' in said
    assert shop('gato mashe khoroch beshi keno')['text'].startswith('Goto mashe esheche')


def test_loan_rate_without_its_kind_shows_both_costs(shop):
    said = shop('should I take a loan of 5 lakh at 12% for 12 months')['text']
    assert 'flat or reducing' in said and '24.1%' in said and '12.7%' in said


def test_payroll_questions(shop):
    assert 'No employee is on the Salaries page' in shop('who are my employees')['text']
    c = shop.__closure__[0].cell_contents
    for name, pay in (('Hasina Begum', 1200000), ('Jalal Uddin', 1500000)):
        assert c.post('/api/payroll/employees', json={'name': name, 'designation': 'Operator', 'salary_minor': pay}).status_code == 201
    said = shop('how much salary do I pay per month')['text']
    assert said.startswith('2 active employees, ৳27,000 a month. Still to pay this month: ৳27,000.') and 'Hasina Begum: ৳12,000' in said
    assert shop('কর্মচারীদের বেতন কত?')['text'].startswith('২ জন কর্মচারী')


def test_an_expense_said_without_a_verb_is_an_entry_not_a_question(shop):
    for text in ('চা বাবদ ৫০০ টাকা খরচ', 'Karim 5000 taka dilo'):
        assert understand.parse(text).record_like, text
    for text in ('Karim koto taka dilo', 'এই মাসে কত টাকা খরচ', 'jodi Karim 5000 na dey'):
        assert not understand.parse(text).record_like, text


def test_a_shared_word_does_not_make_a_question_about_a_supplier(shop):
    """Found by the browser scenario in CI: "Dhaka" alone was read as the supplier Dhaka Power."""
    assert 'supplier' not in shop('What is the weather in Dhaka right now?')['text']
    assert 'Padma Fabrics (supplier)' in shop('can I delay Padma payment')['text']


def test_a_loan_question_is_not_answered_with_the_balance(shop):
    """The instalment limit is the lender page's figure, and the chat names no loan it has not seen."""
    for text in ('Which loan fits my cash flow?', 'Should I take a loan?', 'How much can I borrow?', 'Can I afford a loan of 2 lakh?'):
        said = shop(text)
        assert 'An average month leaves ৳37,500' in said['text'] and '৳15,000 a month or less' in said['text'], text
        assert 'only after I see the offers' in said['text'] and 'in cash right now' not in said['text']
        assert said['buttons'][0]['payload'] == '__open:Financing__'
    assert '৳15,000' in shop('koto taka loan nite parbo')['text'] and '৳১৫,০০০' in shop('কোন ঋণটা আমার জন্য ভালো?')['text']
    assert 'trade licence' in shop('What papers do I need for a loan?')['text'].lower()
    assert 'offer' in shop('loan compare kivabe kori')['text']


def test_how_to_raise_cash_gives_the_next_steps(shop):
    for text in ('How do I increase my cash?', 'How can I improve my cash flow?', 'What should I do today?'):
        said = shop(text)['text']
        assert said.index('Meghna Stores') < said.index('Dhaka Power') < said.index('Borrow last'), text
    assert 'সবার শেষে' in shop('নগদ বাড়াব কীভাবে?')['text'] and 'sobar sheshe' in shop('cash kivabe barabo')['text']


def test_questions_that_only_mention_cash_or_safe(shop):
    assert 'An average month leaves' in shop('Is my cash flow healthy?')['text']
    assert 'new wage' in shop('Can I hire one more worker?')['text']
    assert 'New sewing machines' in shop('Where does my cash go?')['text'] and 'went down by' in shop('Why is my cash low?')['text']
    assert 'encrypted' in shop('Is my data safe?')['text'] and 'Not safely' in shop('Is it safe to buy a machine for 50000?')['text']
    assert 'cannot approve, pay' in shop('Can you pay my bills?')['text']
    assert shop('What is my balance?')['text'] == 'You have ৳1,50,000 in cash right now.'


def test_overdue_lists_only_what_is_overdue(shop):
    said = shop('Which bills are overdue?')['text']
    assert said.startswith('Overdue bills:') and 'Dhaka Power' in said and 'Padma' not in said
    said = shop('Which customers are overdue?')['text']
    assert 'Meghna Stores' in said and 'Karim' not in said
