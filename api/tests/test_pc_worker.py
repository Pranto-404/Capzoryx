"""The team's own computer answers chat through signed requests that it starts itself."""
import base64
import threading
import time

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient
import pytest

from api.app import pc_worker
from api.app.chat import llm
from api.tests.test_accounts import signup, world  # noqa: F401
from api.tests.test_chat_llm import providers  # noqa: F401
from scripts import pc_worker as computer

NEXT, RESULT = '/api/internal/pc/next', '/api/internal/pc/result'


@pytest.fixture
def key(monkeypatch):
    made = Ed25519PrivateKey.generate()
    monkeypatch.setenv('CAPZORYX_PC_PUBLIC_KEY', computer.public(made))
    monkeypatch.setattr(pc_worker, 'WAIT_SECONDS', 0.2)
    pc_worker._seen.update(at=0.0, model='')
    yield made
    pc_worker._seen.update(at=0.0, model='')
    pc_worker._used.clear()


def test_only_the_computers_key_gets_work(world, key):  # noqa: F811
    from api.app.main import app
    c = TestClient(app)
    assert c.post(NEXT, json={'model': 'gemma3:12b'}).status_code == 401
    assert computer.send(c, Ed25519PrivateKey.generate(), '', NEXT, {'model': 'gemma3:12b'}).status_code == 401
    assert not pc_worker.online()
    good = computer.send(c, key, '', NEXT, {'model': 'gemma3:12b'})
    assert good.status_code == 204 and pc_worker.online() and pc_worker.model() == 'gemma3:12b'
    again = {k: v for k, v in good.request.headers.items() if k.startswith('x-capzoryx') or k == 'content-type'}
    assert c.post(NEXT, content=good.request.content, headers=again).status_code == 401  # a copied request is refused
    moved = computer.send(c, key, '', NEXT, {'model': 'gemma3:12b'}).request
    again = {k: v for k, v in moved.headers.items() if k.startswith('x-capzoryx') or k == 'content-type'}
    assert c.post(RESULT, content=moved.content, headers=again).status_code == 401  # and one signed for another path
    old = str(int(time.time() * 1000) - 120_000)
    proof = base64.b64encode(key.sign(pc_worker.signed_text(old, NEXT, b'{"model":"m1"}'))).decode()
    assert c.post(NEXT, content=b'{"model":"m1"}', headers={'content-type': 'application/json', 'x-capzoryx-timestamp': old,
                                                           'x-capzoryx-signature': proof}).status_code == 401


def test_without_a_public_key_the_door_does_not_exist(world, monkeypatch):  # noqa: F811
    from api.app.main import app
    monkeypatch.delenv('CAPZORYX_PC_PUBLIC_KEY', raising=False)
    assert TestClient(app).post(NEXT, json={'model': 'gemma3:12b'}).status_code == 503


def test_the_computer_answers_and_sees_the_books_only_with_consent(world, providers, key):  # noqa: F811
    from api.app.main import app
    c, seen = TestClient(app), []

    def serve(reply):
        for _ in range(40):
            got = computer.send(c, key, '', NEXT, {'model': 'gemma3:12b'})
            if got.status_code == 200:
                seen.append(got.json()['messages'][0]['content'])
                return computer.send(c, key, '', RESULT, dict(id=got.json()['id'], text=reply, prompt_tokens=9, completion_tokens=4))
    facts = 'Cash balance: 150,000.00 BDT.'
    for share, reply in ((False, 'Please keep one month of costs.'), (True, 'You hold 150,000 taka.'), (True, 'You hold 990,000 taka.')):
        computer.send(c, key, '', NEXT, {'model': 'gemma3:12b'})
        worker = threading.Thread(target=serve, args=(reply,))
        worker.start()
        calls = []
        answer = llm.reply('how much is safe to keep', facts=facts, share_facts=share, calls=calls)
        worker.join()
        assert answer == ((None, None) if '990' in reply else (reply, 'pc')), reply  # an invented amount is dropped as for any model
        assert calls[0]['model'] == 'gemma3:12b' and calls[0]['prompt_tokens'] == 9
    assert '150,000.00' not in seen[0] and '150,000.00' in seen[1]


def test_when_the_computer_goes_quiet_the_chat_moves_on(world, providers, key, monkeypatch):  # noqa: F811
    monkeypatch.setattr(llm, 'PER_CALL_SECONDS', 1.5)
    pc_worker._seen.update(at=time.monotonic(), model='gemma3:12b')
    assert llm.reply('hello there') == (None, None) and not pc_worker._waiting and not pc_worker._taken
    assert 'pc' not in [p.name for p in llm.available()]


def test_short_questions_about_the_books_go_to_the_small_model():
    facts, none = llm.system_prompt('cash koto?', facts='Cash balance: 5.00 BDT.'), llm.system_prompt('How do I open a shop?')
    job = lambda system, size, asked='mot koto dena?': dict(max_tokens=size, messages=[dict(role='system', content=system), dict(role='user', content=asked)])
    picked = [computer.choose(job(*x), 'small', 'large') for x in ((facts, 500), (facts, 1100), (none, 500), (facts, 500, 'Eid er age koto stock kinbo?'))]
    assert picked == ['small', 'large', 'large', 'large']  # advice needs the larger model even with the figures at hand
