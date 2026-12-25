"""Many shops at once against a throwaway copy on this computer. Never point it at the live site.

    python scripts/load_check.py [people] [seconds]

Each person signs up, then keeps opening their books, saving cash and asking the assistant. At the end every
shop must hold exactly the entries that were confirmed to it, and nobody else's.
"""
import random
import statistics
import subprocess
import sys
import threading
import time
import uuid
from collections import defaultdict
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def person(origin, number, until, times, saved, problems):
    headers = {'Origin': origin, 'X-SafeLedger-Client': 'web', 'X-Forwarded-For': f'10.{number // 200}.{number % 200}.7'}
    with httpx.Client(base_url=origin, headers=headers, timeout=60) as client:
        def call(label, method, path, **body):
            began = time.perf_counter()
            answer = client.request(method, path, **({'json': body} if method == 'POST' else {}))
            times[label].append(time.perf_counter() - began)
            if answer.status_code >= 400:
                problems[f'{label} {answer.status_code} {answer.text[:90]}'] += 1
            return answer
        made = call('sign up', 'POST', '/api/auth/signup', username=f'load_{number:03d}', password=f'Local load person {number} ok!')
        if made.status_code != 201:
            return
        total = 0
        while time.time() < until:
            books = call('open books', 'GET', '/api/workspace')
            amount = random.randint(1, 900) * 100
            answer = call('save cash', 'POST', '/api/workspace/records', request_id=str(uuid.uuid4()), kind='cash', amount_minor=amount,
                          effective_on=books.json()['snapshot']['as_of'], direction='inflow', status='cleared', memo=f'sale {number}',
                          expected_revision=books.json()['dataset_revision'])
            total += amount if answer.status_code < 400 else 0
            call('ask', 'POST', '/api/chat/message', text='balance koto?')
            time.sleep(random.uniform(1, 3))
        books = call('open books', 'GET', '/api/workspace').json()
        saved.append((number, total, sum(e['amount_minor'] for e in books['events']), all(e['note'] == f'sale {number}' for e in books['events'])))


def main(people=30, seconds=35):  # sign-up lets thirty people a minute in, whoever they are
    server = subprocess.Popen([sys.executable, 'scripts/serve_golden_site.py'], cwd=ROOT, stdout=subprocess.PIPE, text=True)
    try:
        origin = server.stdout.readline().strip()
        for _ in range(100):
            try:
                if httpx.get(origin + '/api/ready').status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(.1)
        times, saved, problems = defaultdict(list), [], defaultdict(int)
        until = time.time() + seconds
        crowd = [threading.Thread(target=person, args=(origin, n, until, times, saved, problems)) for n in range(people)]
        for one in crowd:
            one.start()
        for one in crowd:
            one.join()
        for label, taken in times.items():
            taken.sort()
            print(f'{label:10} {len(taken):5} calls   middle {statistics.median(taken):.2f}s   slowest 5% over {taken[int(len(taken) * .95)]:.2f}s')
        wrong = [s for s in saved if s[1] != s[2] or not s[3]]
        print(f'{len(saved)} of {people} shops finished, {sum(map(len, times.values())) / seconds:.0f} calls a second, books wrong: {len(wrong)}')
        for text, count in sorted(problems.items(), key=lambda x: -x[1])[:8]:
            print(f'  {count} x {text}')
        return 1 if wrong or len(saved) < people else 0
    finally:
        server.terminate()


if __name__ == '__main__':
    raise SystemExit(main(*(int(a) for a in sys.argv[1:3])))
