"""Open-weight models on the team's own computer, used by the hosted API without opening that computer to the internet.

The computer asks the API for work over HTTPS and sends the reply back, so it needs no open port, tunnel or public address, and
Ollama stays on 127.0.0.1. Each request is signed with an Ed25519 key that never leaves the computer; the API holds only the
public half. Jobs live in memory for a few seconds. When the computer is off, the chat uses its other models.
"""
import base64
from collections import deque
import hashlib
import os
import threading
import time
import uuid

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from fastapi import APIRouter, Depends, Request, Response
from pydantic import Field

from api.app import security as sec
from api.app.contracts import Contract

router = APIRouter(prefix='/api/internal/pc')
WAIT_SECONDS, ONLINE_SECONDS, CLOCK_SECONDS, QUEUE = 20, 35, 60, 4
_ready = threading.Condition()
_waiting, _taken, _used = deque(), {}, {}
_seen = {'at': 0.0, 'model': ''}


class Next(Contract):
    model: str = Field(pattern=r'^[A-Za-z0-9][A-Za-z0-9._:/-]{1,79}$')


class Result(Contract):
    id: str = Field(pattern=r'^[a-f0-9]{32}$')
    text: str = Field(max_length=8000)
    prompt_tokens: int = Field(default=0, ge=0, le=1_000_000)
    completion_tokens: int = Field(default=0, ge=0, le=1_000_000)
    model: str | None = Field(default=None, pattern=r'^[A-Za-z0-9][A-Za-z0-9._:/-]{1,79}$')


def signed_text(stamp, path, body):
    return f'{stamp}.POST.{path}.{hashlib.sha256(body).hexdigest()}'.encode()


async def proven(request: Request):
    """Refuse anyone without the computer's private key, a stale request, and a repeated one."""
    try:
        key = Ed25519PublicKey.from_public_bytes(base64.b64decode(os.getenv('CAPZORYX_PC_PUBLIC_KEY', ''), validate=True))
    except ValueError:
        sec.fail(503, 'PC_WORKER_NOT_CONFIGURED')
    stamp, proof = request.headers.get('x-capzoryx-timestamp', ''), request.headers.get('x-capzoryx-signature', '')
    try:
        if not stamp.isascii() or not stamp.isdecimal() or len(stamp) > 13 or abs(time.time() * 1000 - int(stamp)) > CLOCK_SECONDS * 1000:
            raise ValueError
        key.verify(base64.b64decode(proof, validate=True), signed_text(stamp, request.url.path, await request.body()))
    except (ValueError, InvalidSignature):
        sec.budgets(None, [('pc-worker-miss:' + sec.client_keys(request)[1], 30)])
        sec.fail(401, 'INVALID_PC_WORKER_SIGNATURE')
    now = time.monotonic()
    with _ready:
        for old in [k for k, at in _used.items() if now - at > 2 * CLOCK_SECONDS]:
            del _used[old]
        if proof in _used:
            sec.fail(401, 'INVALID_PC_WORKER_SIGNATURE')
        _used[proof] = now


def online():
    return time.monotonic() - _seen['at'] < ONLINE_SECONDS and bool(_seen['at'])


def model():
    return _seen['model']


def ask(messages, max_tokens, timeout):
    """(text, usage) from the computer, or an error the chat treats like any other unavailable model."""
    job = dict(id=uuid.uuid4().hex, messages=messages, max_tokens=max_tokens, done=threading.Event(), text=None, usage=None)
    with _ready:
        if not online() or len(_waiting) + len(_taken) >= QUEUE:
            raise RuntimeError('pc busy')
        _waiting.append(job)
        _ready.notify()
    try:
        if not job['done'].wait(timeout) or not job['text']:
            raise TimeoutError
        return job['text'], job['usage']
    finally:
        with _ready:
            _taken.pop(job['id'], None)
            if job in _waiting:
                _waiting.remove(job)


@router.post('/next', dependencies=[Depends(proven)])
def next_job(body: Next):
    """One job, or 204 after a quiet wait. Asking for work is also how the API knows the computer is on."""
    with _ready:
        _seen.update(at=time.monotonic(), model=body.model)
        _ready.wait_for(lambda: _waiting, WAIT_SECONDS)
        _seen['at'] = time.monotonic()
        if not _waiting:
            return Response(status_code=204)
        job = _waiting.popleft()
        _taken[job['id']] = job
    return dict(id=job['id'], messages=job['messages'], max_tokens=job['max_tokens'])


@router.post('/result', dependencies=[Depends(proven)])
def result(body: Result):
    with _ready:
        _seen['at'] = time.monotonic()
        job = _taken.pop(body.id, None)
        if job:
            job.update(text=body.text, usage=dict(prompt_tokens=body.prompt_tokens, completion_tokens=body.completion_tokens, model=body.model))
            job['done'].set()
    return dict(used=bool(job))
