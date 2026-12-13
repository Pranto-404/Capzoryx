"""The mail sender says what happened without naming anyone."""
import httpx
import pytest

from api.app import mailer


@pytest.fixture(autouse=True)
def relay(monkeypatch):
    monkeypatch.setenv('SAFELEDGER_MAIL_RELAY_URL', 'https://script.google.com/macros/s/x/exec')
    monkeypatch.setenv('SAFELEDGER_MAIL_RELAY_SECRET', 'test-secret')
    monkeypatch.setitem(mailer._refused, 'until', 0.0)


def answer(monkeypatch, status, body):
    monkeypatch.setattr(mailer.httpx, 'post', lambda *a, **k: httpx.Response(status, json=body))


def test_withdrawn_permission_is_reported_as_unusable(monkeypatch, caplog):
    answer(monkeypatch, 403, {})
    assert mailer.send('owner@example.com', 's', 't') is False
    assert mailer.configured() and not mailer.usable()
    assert 'status=403' in caplog.text and 'owner@example.com' not in caplog.text
    answer(monkeypatch, 200, {'ok': True})
    assert mailer.send('owner@example.com', 's', 't') is True
    assert mailer.usable()


def test_a_passing_fault_can_be_retried(monkeypatch):
    answer(monkeypatch, 500, {})
    assert mailer.send('owner@example.com', 's', 't') is False
    assert mailer.usable()
