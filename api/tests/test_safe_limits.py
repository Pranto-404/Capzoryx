"""The owner sets the cash to keep in hand and the largest payment. Made-up figures only."""
import uuid
from datetime import timedelta

from api.app.accounts import today_bd
from api.tests.test_accounts import signup, world  # noqa: F401
from api.tests.test_workspaces_sharing import second_person


def add(c, **fields):
    revision = c.get('/api/workspace').json()['dataset_revision']
    r = c.post('/api/workspace/records', json=dict(request_id=str(uuid.uuid4()), effective_on=str(today_bd()), expected_revision=revision, **fields))
    assert r.status_code == 201, r.text
    return r.json()['source_id']


def limits(c, reserve, payment):
    return c.post('/api/workspace/limits', json={'reserve_minor': reserve, 'payment_limit_minor': payment})


def code(r):
    return r.json()['error']['code']


def test_a_bigger_bill_can_be_prepared_after_the_owner_raises_the_limit(world):  # noqa: F811
    c, _ = world
    signup(c, 'limit_owner')
    add(c, kind='cash', amount_minor=90_000_000)
    bill = add(c, kind='invoice', amount_minor=20_000_000, vendor_id='cloth-mill', invoice_number='B-1',
               due_on=str(today_bd() + timedelta(days=5)), trust_vendor=True)
    assert code(c.post('/api/proposals', json={'invoice_id': bill})) == 'PAYMENT_LIMIT_EXCEEDED'
    assert limits(c, 0, 25_000_000).status_code == 200
    proposal = c.post('/api/proposals', json={'invoice_id': bill})
    assert proposal.status_code == 201, proposal.text
    # a limit lowered afterwards stops the waiting payment too
    assert limits(c, 0, 10_000_000).status_code == 200
    p = proposal.json()
    r = c.post(f"/api/proposals/{p['proposal_id']}/approve", json={'proposal_hash': p['action_hash'], 'decision': 'approve', 'solo_confirmed': True})
    assert code(r) == 'PAYMENT_LIMIT_EXCEEDED'


def test_the_reserve_moves_the_warning_day_and_is_on_record(world):  # noqa: F811
    c, _ = world
    signup(c, 'reserve_owner')
    add(c, kind='cash', amount_minor=1_000_000)
    assert c.get('/api/workspace').json()['month']['first_shortfall_on'] is None
    assert limits(c, 2_000_000, 10_000_000).status_code == 200
    seen = c.get('/api/workspace').json()
    assert seen['policy']['reserve_minor'] == 2_000_000 and seen['month']['first_shortfall_on']
    assert [e['kind'] for e in seen['audit']['events']].count('LIMITS_CHANGED') == 1 and seen['audit']['chain_verified']
    limits(c, 2_000_000, 10_000_000)  # saving the same limits again writes nothing
    assert [e['kind'] for e in c.get('/api/workspace').json()['audit']['events']].count('LIMITS_CHANGED') == 1


def test_only_the_owner_may_change_limits_and_only_to_sensible_numbers(world):  # noqa: F811
    c, _ = world
    signup(c, 'strict_owner')
    for reserve, payment in ((-1, 100), (0, 0), (0, 10 ** 13), ('5', 100), (1.5, 100)):
        assert limits(c, reserve, payment).status_code == 422
    assert c.post('/api/workspace/limits', json={'reserve_minor': 0, 'payment_limit_minor': 5}, headers={'Origin': 'https://evil.test'}).status_code == 403
    invite = c.post('/api/account/invitations', json={'role': 'approver'}).json()['code']
    second_person(c, 'limit_approver')
    assert c.post('/api/account/join', json={'code': invite}).json()['role'] == 'approver'
    assert code(limits(c, 0, 5)) == 'OWNER_REQUIRED'


def test_the_chat_sends_the_owner_to_the_right_page(world):  # noqa: F811
    c, _ = world
    signup(c, 'where_owner')
    for question, expected in (
        ('safety reserve kothay set korbo?', 'Settings khulun'),
        ('How do I change my payment limit?', 'Open Settings'),
        ('নিরাপদ সীমা কোথায় ঠিক করব?', 'সেটিংস খুলুন'),
        ('shop counter kothay?', 'Shop counter khule'),  # "kothay" means where, not speech
        ('jomar baksho ki?', 'Goal boxes khule'),
        ('stock kothay dekhbo?', 'Stock page-e'),
        ('kotha bole entry debo kivabe?', 'microphone chepe'),
        ('hate koto taka rakha uchit?', 'এক মাসের নির্দিষ্ট খরচ'),  # how much to keep, not how much there is
        ('amar hate koto taka ache?', 'Ekhon apnar hate'),
    ):
        answer = c.post('/api/chat/message', json={'text': question}).json()['text']
        assert expected in answer, (question, answer)
