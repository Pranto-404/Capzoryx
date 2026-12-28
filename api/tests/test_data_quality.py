"""Files into the books: totals that agree, rows that are held, all or nothing, and how complete the books are."""
from datetime import timedelta
from pathlib import Path

import pytest

from api.app.accounts import today_bd
from api.app.services.completeness import completeness
from api.app.services.finance import validated
from api.app.services.statements import parse_statement
from api.app.statements import reconcile
from api.tests.test_accounts import signup, world  # noqa: F401
from api.tests.test_finsphere import bill, books, cash, day, load, shop, trade  # noqa: F401
from api.tests.test_statements import upload

SAMPLES = Path(__file__).resolve().parents[2] / 'web' / 'public' / 'samples'
MONTH = b'Date,Ref,Debit,Credit,Balance\n2026-11-01,A1,,1000,1500\n2026-11-02,A2,200,,1300\n2026-11-03,A3,,50.50,1350.50\n'


def read(raw, kind='statement', order='DMY', currency='BDT'):
    return parse_statement(raw, 'csv', currency, 2, order, kind)


def chosen(preview, **extra):
    return dict(file=preview['file'], import_id=preview['import_id'],
                rows=[dict(row=r['review'], signature=r['signature'], **extra) for r in preview['rows'] if r['review']])


def test_opening_and_movements_give_exactly_the_closing_balance():
    assert reconcile(read(MONTH)) == dict(money_in_minor=105_050, money_out_minor=20_000, opening_minor=50_000, closing_minor=135_050, difference_minor=0)
    newest_first = b'\n'.join([MONTH.split(b'\n')[0], *MONTH.strip().split(b'\n')[:0:-1]]) + b'\n'
    assert reconcile(read(newest_first)) == reconcile(read(MONTH))
    lost = MONTH.replace(b'2026-11-02,A2,200', b'2026-11-02,A2,two hundred')
    assert reconcile(read(lost))['difference_minor'] is not None and reconcile(read(lost))['difference_minor'] != 0
    assert reconcile(read(b'Date,Amount\n2026-11-01,5\n'))['closing_minor'] is None


def test_all_rows_or_none_and_the_same_file_twice_adds_nothing(world):  # noqa: F811
    c, _ = world
    signup(c, 'batch_owner')
    seen = upload(c, MONTH).json()
    assert seen['states'] == dict(MATCHED=0, NEEDS_REVIEW=0, UNMATCHED=3, REJECTED=0) and seen['mapping'] == 'statement-2' and seen['totals']['difference_minor'] == 0
    body = chosen(seen)
    broken = dict(body, rows=[*body['rows'][:2], dict(body['rows'][2], signature='0' * 64)])
    assert c.post('/api/statements/confirm-all', json=broken).status_code == 409
    assert c.get('/api/workspace').json()['snapshot']['balance_minor'] == 0  # the two good rows were not kept
    assert c.post('/api/statements/confirm-all', json=dict(body, rows=[body['rows'][0]] * 2)).status_code == 422
    one = c.post('/api/statements/confirm', json=dict(file=body['file'], import_id=body['import_id'], **body['rows'][0]))
    assert one.status_code == 200, one.text
    done = c.post('/api/statements/confirm-all', json=body)
    assert (done.json()['saved'], done.json()['already']) == (2, 1), done.text
    assert c.post('/api/statements/confirm-all', json=body).json() == dict(saved=0, already=3, replayed=True, simulation_only=True)
    books_now = c.get('/api/workspace').json()
    assert books_now['snapshot']['balance_minor'] == 85_050 and len(books_now['events']) == 3
    last = books_now['audit']['events'][-1]
    assert last['kind'] == 'STATEMENT_ROWS_IMPORTED' and (last['payload']['rows'], last['payload']['mapping']) == (2, 'statement-2')
    assert last['payload']['file_sha256'] == seen['file']['file_hash'] and last['payload']['money_out_minor'] == 20_000
    again = upload(c, MONTH).json()
    assert again['states']['MATCHED'] == 3 and again['imported_count'] == 3
    signup(c, 'other_batch')
    assert c.post('/api/statements/confirm-all', json=body).status_code == 409 and c.get('/api/workspace').json()['events'] == []


def test_a_row_that_looks_like_a_cash_entry_is_held_until_the_owner_says_so(world):  # noqa: F811
    c, _ = world
    signup(c, 'held_owner')
    twice = b'Date,Ref,Amount\n2026-11-01,A1,40\n2026-11-01,A2,40\n'
    seen = upload(c, twice).json()
    assert seen['states']['NEEDS_REVIEW'] == 2 and c.post('/api/statements/confirm-all', json=chosen(seen)).status_code == 409
    assert c.post('/api/statements/confirm-all', json=chosen(seen, verified_distinct=True)).json()['saved'] == 2


JOURNAL = ('Date,Entry,Account,Description,Debit,Credit,Currency\n'
           '2026-11-01,opening,Cash and bank,Opening balance,500.00,,BDT\n2026-11-01,opening,Owner’s equity,Opening balance,,500.00,BDT\n'
           '2026-11-02,s1,Cash and bank,Sale,120.00,,BDT\n2026-11-02,s1,Sales and receipts,Sale,,120.00,BDT\n'
           '2026-11-03,b1,Purchases and expenses,Bill,80.00,,BDT\n2026-11-03,b1,Accounts payable,Bill,,80.00,BDT\n'
           '2026-11-04,p1,Accounts payable,Paid,80.00,,BDT\n2026-11-04,p1,Cash and bank,Paid,,80.00,BDT\n').encode()


def test_a_journal_gives_its_cash_lines_once_and_the_right_way_round():
    rows = read(JOURNAL, 'journal')
    assert [(r['ref'], r['signed'], r.get('reason')) for r in rows] == [('opening', 50_000, 'OPENING_BALANCE'), ('s1', 12_000, None), ('p1', -8_000, None)]
    assert (reconcile(rows)['money_in_minor'], reconcile(rows)['money_out_minor']) == (12_000, 8_000)
    uneven = read(JOURNAL.replace(b'Sale,,120.00', b'Sale,,110.00'), 'journal')
    assert next(r for r in uneven if r['line'] == 4)['reason'] == 'JOURNAL_NOT_BALANCED'
    with pytest.raises(ValueError, match='STATEMENT_HEADERS_UNKNOWN'):
        read(MONTH, 'journal')
    with pytest.raises(ValueError, match='JOURNAL_NO_CASH_LINES'):
        read('Date,Entry,Account,Debit,Credit\n2026-11-03,b1,Rent,5,\n2026-11-03,b1,Payable,,5\n'.encode(), 'journal')


def test_our_own_journal_comes_back_without_making_a_second_copy(world):  # noqa: F811
    c, _ = world
    signup(c, 'journal_owner')
    seen = upload(c, JOURNAL, kind='journal', account_label='Accountant').json()
    assert seen['mapping'] == 'journal-1' and seen['states'] == dict(MATCHED=0, NEEDS_REVIEW=0, UNMATCHED=2, REJECTED=1)
    assert c.post('/api/statements/confirm-all', json=chosen(seen)).json()['saved'] == 2
    assert c.get('/api/workspace').json()['snapshot']['balance_minor'] == 4_000
    assert upload(c, JOURNAL, kind='journal', account_label='Accountant').json()['states']['MATCHED'] == 2
    assert upload(c, JOURNAL, account_label='Accountant').status_code == 409  # the same file read another way would double the cash


@pytest.mark.parametrize('raw,problem', [
    (b'Date,Amount\n2026-11-01,=1+1\n', 'UNREADABLE_ROW'), (b'Date,Amount\n31/31/2026,5\n', 'UNREADABLE_ROW'), (b'Date,Amount\n2026-11-01,1.234\n', 'UNREADABLE_ROW'),
    (b'Date,Amount\n2026-11-01,99999999999999\n', 'UNREADABLE_ROW'), (b'Date,Amount,Currency\n2026-11-01,5,USD\n', 'UNREADABLE_ROW')])
def test_doubtful_rows_are_named_and_never_guessed(raw, problem):
    assert [r.get('reason') for r in read(raw)] == [problem]


def test_a_file_in_another_encoding_or_with_two_amount_columns_is_refused():
    with pytest.raises(ValueError, match='STATEMENT_CSV_ENCODING'):
        read('Date,Amount\n2026-11-01,5\n'.encode('utf-16'))
    with pytest.raises(ValueError, match='STATEMENT_AMBIGUOUS_HEADERS'):
        read(b'Date,Amount,Net amount\n2026-11-01,5,5\n')
    assert read(b'Date,Amount\n03/04/2026,5\n')[0]['day'] == '2026-04-03' and read(b'Date,Amount\n03/04/2026,5\n', order='MDY')[0]['day'] == '2026-03-04'


@pytest.mark.parametrize('name,kind', [('capzoryx-statement-sample.csv', 'statement'), ('capzoryx-journal-sample.csv', 'journal')])
def test_the_sample_files_we_hand_out_are_read_whole(name, kind):
    rows = read((SAMPLES / name).read_bytes(), kind)
    assert len(rows) >= 4 and {r.get('reason') for r in rows} <= {None, 'OPENING_BALANCE'}
    if kind == 'statement':
        assert reconcile(rows)['difference_minor'] == 0


def test_completeness_counts_what_is_missing_and_is_not_a_probability(shop):  # noqa: F811
    c, _ = shop
    assert c.get('/api/watch/completeness').json()['checks'][0]['ok'] is False
    load(c, invoices=[bill('late', 'one-shop', 9_000, -70), bill('twin', 'one-shop', 9_000, -70, 'LATE')], events=trade(), opening=0)
    seen = c.get('/api/watch/completeness').json()
    state = {x['check']: x for x in seen['checks']}
    assert seen['total'] == 9 and seen['passed'] == sum(x['ok'] for x in seen['checks'])
    assert state['KEPT_LONG_ENOUGH']['ok'] and state['NO_BLANK_DAYS']['ok'] and state['RECENT']['ok'] and state['CASH_NEVER_BELOW_ZERO']['ok']
    assert (state['BILLS_NOT_OVERDUE']['count'], state['NO_DOUBLE_ENTRIES']['ok']) == (2, False)
    short = validated(books(events=[cash('a', 700, -5), cash('b', 900, -2, 'inflow')], opening=500))
    usual = dict(days_recorded=0, records=None)
    found = {x['check']: x for x in completeness(short, usual, [], [(today_bd() - timedelta(days=1), 50)], 2)['checks']}
    assert (found['CASH_NEVER_BELOW_ZERO']['on'], found['CASH_NEVER_BELOW_ZERO']['amount_minor']) == (day(-5), 200)
    assert found['NO_DRAFTS_WAITING']['count'] == 2 and found['DUES_NOT_OVERDUE']['amount_minor'] == 50 and not found['RECENT']['ok']
