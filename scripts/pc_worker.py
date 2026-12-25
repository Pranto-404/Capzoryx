"""Let this computer answer Capzoryx chat with a local Ollama model. Nothing on this computer is opened to the internet.

  python scripts/pc_worker.py init                     make the key once; prints the public half for CAPZORYX_PC_PUBLIC_KEY
  python scripts/pc_worker.py run                      ask the API for work until Ctrl+C

Two models share the work. Hisab-LM v3 answers "how much" questions about the owner's own figures, where it measured best. Gemma 3
12B writes long answers and advice, where a small model knows too little. Both fit on a 16 GB card together.
"""
import argparse
import base64
import ctypes
import hashlib
import json
from pathlib import Path
import sys
import time

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from api.app.chat.prompts import FACTS_HEADER  # noqa: E402
from api.app.chat.understand import wants_figure  # noqa: E402

KEY = Path.home() / '.capzoryx' / 'pc-worker.key'
API = 'https://capzoryx-staging-api.onrender.com'
OLLAMA = 'http://127.0.0.1:11434/api/chat'


def public(key):
    return base64.b64encode(key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()


def load():
    return Ed25519PrivateKey.from_private_bytes(base64.b64decode(KEY.read_text()))


def send(client, key, api, path, data):
    body, stamp = json.dumps(data, ensure_ascii=False).encode(), str(time.time_ns() // 1_000_000)
    proof = key.sign(f'{stamp}.POST.{path}.{hashlib.sha256(body).hexdigest()}'.encode())
    return client.post(api + path, content=body, headers={
        'Content-Type': 'application/json', 'X-Capzoryx-Timestamp': stamp, 'X-Capzoryx-Signature': base64.b64encode(proof).decode()})


def choose(job, model, large):
    """The small model for a "how much" question with the owner's figures, the large one for advice and everything else."""
    asked = job['messages'][-1]['content']
    return model if job['max_tokens'] <= 600 and FACTS_HEADER in job['messages'][0]['content'] and wants_figure(asked) else large


def generate(client, model, job):
    """One reply with the settings the model was measured with. The default context would not fit on a 16 GB card."""
    reply = client.post(OLLAMA, json={'model': model, 'messages': job['messages'], 'stream': False, 'keep_alive': '2h', 'think': False,
                                      'options': {'num_predict': job['max_tokens'], 'num_ctx': 8192, 'temperature': 0.2}})
    reply.raise_for_status()
    data = reply.json()
    return dict(id=job['id'], model=model, text=(data['message'].get('content') or '')[:8000],
                prompt_tokens=data.get('prompt_eval_count') or 0, completion_tokens=data.get('eval_count') or 0)


def run(api, model, large):
    key, pause, answered = load(), 1, 0
    if sys.platform == 'win32':  # keep Windows from sleeping while this runs; the screen may still turn off
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)
    with httpx.Client(timeout=60, trust_env=False) as client:
        for name in {model, large}:  # load both now, so the first owner does not wait
            generate(client, name, dict(id='', max_tokens=1, messages=[{'role': 'user', 'content': 'hi'}]))
        print(f'Ready with {model} and {large}. Press Ctrl+C to stop.', flush=True)
        while True:
            try:
                work = send(client, key, api, '/api/internal/pc/next', {'model': model})
                if work.status_code == 200:
                    send(client, key, api, '/api/internal/pc/result', generate(client, choose(work.json(), model, large), work.json())).raise_for_status()
                    answered += 1
                    print(f'{time.strftime("%H:%M:%S")} answered {answered}', flush=True)  # never the question or the reply
                elif work.status_code != 204:
                    work.raise_for_status()
                pause = 1
            except (httpx.HTTPError, ValueError, KeyError) as error:
                code = getattr(getattr(error, 'response', None), 'status_code', '')
                print(f'{time.strftime("%H:%M:%S")} {type(error).__name__} {code}; trying again in {pause} s', flush=True)
                time.sleep(pause)
                pause = min(60, pause * 2)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument('command', choices=('init', 'run'))
    cli.add_argument('--model', default='hisab-lm-v3')
    cli.add_argument('--large', default='gemma3:12b', help='for long answers and general advice; give the same name twice to use one model')
    cli.add_argument('--api', default=API)
    options = cli.parse_args()
    if options.command == 'init':
        if not KEY.exists():
            KEY.parent.mkdir(exist_ok=True)
            made = Ed25519PrivateKey.generate().private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
            KEY.write_text(base64.b64encode(made).decode())
        print(public(load()))
    else:
        try:
            run(options.api, options.model, options.large)
        except KeyboardInterrupt:
            print('Stopped.')
