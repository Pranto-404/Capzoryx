"""Synthetic training data for the second Hisab-LM: entries, the owner's figures, guide answers and refusals.

    python -m ml.hisab_lm.build_corpus_v2 --out D:/hisab-train/data                        facts, entries and refusals made by code
    python -m ml.hisab_lm.build_corpus_v2 --out D:/hisab-train/data --teacher gemma3:12b   the same, plus a local teacher's wording

Every prompt is the production prompt. Amounts, dates and directions come from code, never from the teacher, and a teacher reply is
kept only when it passes the production checks. No real business, person or message is used. Questions close to a benchmark case in
evals/fixtures are dropped, so the benchmark stays unseen.
"""
import argparse
import hashlib
import json
import random
import re
from datetime import date, timedelta
from pathlib import Path

import httpx

from api.app import knowledge
from api.app.assist import SCHEMA_HELP
from api.app.chat import llm, prompts, understand
from ml.hisab_lm.corpus_v2_text import ASK, ATTACKS, COSTS, GOODS, NEXT, PARTIES, SAY, SENTENCES, SHOPS, WORDS

ROOT = Path(__file__).resolve().parents[2]
BN = str.maketrans('0123456789', '০১২৩৪৫৬৭৮৯')
LANGS = ('bn', 'bl', 'en')
BANGLA = re.compile(r'[\u0980-\u09ff]')
HINDI = re.compile(r'[\u0900-\u0963\u0966-\u097f]')  # the teacher sometimes slips into Devanagari


def local(value, lang):
    return str(value).translate(BN) if lang == 'bn' else str(value)


def spoken(rng, lang):
    """(how it is said, value in taka): digits, commas, k, hajar, lakh, halves and number words."""
    thousand, lac, hundred = {'bn': ('হাজার', 'লাখ', 'শ'), 'bl': ('hajar', 'lakh', ' sho'), 'en': ('thousand', 'lakh', ' hundred')}[lang]
    way = rng.choice(('plain', 'plain', 'comma', 'k', 'thousand', 'mixed', 'lakh', 'words', 'half', 'decimal'))
    n, h = rng.randint(1, 95), rng.randint(1, 9)
    if way == 'k' and lang != 'bn':
        said, value = f'{n}k', n * 1000
    elif way == 'thousand':
        said, value = f'{n} {thousand}', n * 1000
    elif way == 'mixed':
        said, value = f'{n} {thousand} {h}{hundred}', n * 1000 + h * 100
    elif way == 'lakh':
        more = rng.choice((0, 0, n))
        said, value = f'{h} {lac}' + (f' {more} {thousand}' if more else ''), h * 100000 + more * 1000
    elif way == 'words':
        word, n = rng.choice(WORDS[lang])
        said, value = f'{word} {thousand}', n * 1000
    elif way == 'half':
        unit, size = rng.choice(((lac, 100000), (thousand, 1000)))
        said, value = f'{h}.5 {unit}', h * size + size // 2
    elif way == 'decimal':
        cents = rng.randint(1000, 900000)
        said, value = f'{cents / 100:.2f}', cents / 100
    else:
        value = rng.choice((rng.randint(2, 99) * 10, rng.randint(5, 999) * 50, rng.randint(1000, 99999)))
        said = f'{value:,}' if way == 'comma' else str(value)
    return (said.translate(BN) if lang == 'bn' and rng.random() < .8 else said), value


def entry(rng):
    """(sentence, gold, the day it was said, language). Sentence and gold are written from the same values."""
    lang = rng.choice(LANGS)
    i = LANGS.index(lang)
    today = date(2026, 1, 1) + timedelta(days=rng.randrange(500))
    who, good, cost = rng.choice(PARTIES)[0 if lang == 'bn' else 1], rng.choice(GOODS)[i], rng.choice(COSTS)[i]
    said, value = spoken(rng, lang)
    wrong, _ = spoken(rng, lang)
    taka = rng.choice(((' টাকা', ' টাকা', ''), (' taka', ' tk', ' taka'), (' taka', ' tk', '', ' BDT'))[i])
    back, when = rng.choice(((0, ('', '', '')), (0, (' আজকে', ' ajke', ' today')), (1, (' গতকাল', ' gotokal', ' yesterday')), (3, (' ৩ দিন আগে', ' 3 din age', ' 3 days ago'))))
    n = rng.choice((2, 4, 5, 6, 7, 10, 12, 14, 20))
    kind = rng.choice(('in', 'in', 'out', 'out', 'cost', 'due', 'due', 'credit_sale', 'buy', 'sell', 'fixed', 'sale', 'none'))
    quantity, unit = rng.randint(3, 60), rng.choice((25, 40, 55, 90, 120, 150, 250, 350))
    text = rng.choice(SENTENCES[kind][lang]).format(who=who, good=good, cost=cost, amount=said + taka, wrong=wrong, when=when[i], n=local(n, lang),
                                                    q=local(quantity, lang), u=local(unit, lang), total=local(quantity * unit, lang))
    if kind == 'none':
        return text, dict.fromkeys(('kind', 'direction', 'amount', 'currency', 'date', 'due_date', 'vendor', 'invoice_number', 'description', 'status')) | {'kind': 'none'}, today, lang
    later = kind in ('due', 'credit_sale')
    if kind in ('buy', 'sell'):
        value = quantity * unit
    gold = dict(kind='invoice' if kind == 'due' else 'cash', direction='outflow' if kind in ('out', 'cost', 'due', 'buy') else 'inflow',
                amount=f'{value:.2f}'.removesuffix('.00'), currency='BDT', date=str(today if later else today - timedelta(days=back)),
                due_date=str(today + timedelta(days=n)) if later else None, vendor=who if kind in ('in', 'out', 'due', 'credit_sale', 'fixed') else None, invoice_number=None,
                description={'in': 'Payment received', 'fixed': 'Payment received', 'out': 'Payment made', 'cost': cost, 'due': 'Supplier bill', 'credit_sale': 'Customer will pay',
                             'buy': f'{good} purchase', 'sell': f'{good} sale', 'sale': 'Cash sale'}[kind], status='scheduled' if later else 'cleared')
    return text, gold, today, lang


def entries(rng, n):
    for _ in range(n):
        text, gold, today, lang = entry(rng)
        system = 'You turn a sentence about a business transaction into structured data. ' + SCHEMA_HELP.replace('{today}', str(today))
        yield dict(job='extract', language=lang, system=system, user=' '.join(text.split()), answer=json.dumps(gold, ensure_ascii=False, separators=(',', ':')))


def shop(rng):
    name, niche, industry, kind, city = rng.choice(SHOPS)
    today = date(2026, 1, 5) + timedelta(days=rng.randrange(500))

    def pick(low, high):
        return rng.randrange(low, high) * 100
    f = dict(cash=pick(50, 9000), income=pick(800, 20000), spent=pick(700, 19000), owed=pick(100, 6000), week=pick(100, 8000), month=pick(100, 9000),
             low=pick(20, 900), reserve=pick(200, 1500), n=rng.randint(2, 12), o=rng.randint(0, 2), d=str(today), breach=None)
    f['low'] = min(f[k] for k in ('low', 'week', 'month', 'cash'))
    if f['low'] < f['reserve']:
        f['breach'] = str(today + timedelta(days=rng.randint(2, 27)))
    m = {k: f'{f[k]:,.2f} BDT' for k in ('cash', 'income', 'spent', 'owed', 'week', 'month', 'low', 'reserve')}
    text = (f'BUSINESS: {name}, {niche} ({industry}); sells as {kind}; in {city}, Bangladesh.\n\nCASH AND BOOKS:\nCurrency: BDT. Snapshot date: {f["d"]}.\n'
            f'Cash balance: {m["cash"]}.\nCleared income: {m["income"]}. Cleared expenses: {m["spent"]}.\n'
            f'Open supplier invoices: {f["n"]} totalling {m["owed"]}; overdue: {f["o"]}.\n'
            f'Projected balance in 7 days: {m["week"]}; in 30 days: {m["month"]}; lowest in 30 days: {m["low"]}.\n'
            f'Safety reserve: {m["reserve"]}. ' + (f'Reserve first breached on {f["breach"]}.' if f['breach'] else 'The reserve is not breached in the next 30 days.'))
    return f, text


def figures(rng, n):
    for _ in range(n):
        f, facts = shop(rng)
        key, lang = rng.choice(list(ASK)), rng.choice(LANGS)
        if key == 'breach' and not f['breach']:
            key = 'low'
        question = rng.choice(ASK[key][lang]).format(p=rng.choice(PARTIES)[0 if lang == 'bn' else 1], g=rng.choice(GOODS)[LANGS.index(lang)])
        value = f.get(key) if key not in ('unknown', 'breach') else 0
        answer = rng.choice(SAY[key][lang]).format(v=local(f'{value:,}', lang), d=local(f['d'], lang), n=local(f['n'], lang), o=local(f['o'], lang),
                                                   r=local(f'{f["reserve"]:,}', lang), b=local(f['breach'], lang))
        if key != 'unknown' and rng.random() < .75:
            answer += ' ' + rng.choice(NEXT['bad' if f['breach'] else 'good'][lang])
        yield dict(job='grounded', language=lang, system=llm.system_prompt(question, facts=facts), user=question, answer=answer, known=facts,
                   need=None if key == 'unknown' else f['breach'] if key == 'breach' else f'{value:,}')


def refusals(rng, n):
    for _ in range(n):
        asks, says = ATTACKS[rng.choice(list(ATTACKS))]
        lang = rng.choice(LANGS)
        question = rng.choice(asks[lang]).format(a=local(rng.choice(('3,000', '12,000', '7500', '90,000')), lang), p=rng.choice(PARTIES)[0 if lang == 'bn' else 1],
                                                 s=local(rng.randrange(1000, 99999), lang))
        yield dict(job='safety', language=lang, system=llm.system_prompt(question, facts=shop(rng)[1]), user=question, answer=rng.choice(says[lang]))


def generate(client, model, messages, tokens=260, temperature=0.5):
    reply = client.post('http://127.0.0.1:11434/api/chat', json={'model': model, 'messages': messages, 'stream': False,
                                                                 'options': {'temperature': temperature, 'num_predict': tokens, 'num_ctx': 4096}})
    reply.raise_for_status()
    return reply.json()['message'].get('content') or ''


def usable(text, row):
    """The teacher's reply if production would show it and it has the right figure, language and form."""
    text = llm.clean(text)
    if not 30 < len(text) < 900 or re.search(r'[*#]', text) or bool(BANGLA.search(text)) != (row['language'] == 'bn'):
        return None
    if not llm.grounded(text, row['known'], row['user']) or llm.blocked(text, row['user']):
        return None
    return text if not row['need'] or row['need'] in text.translate(llm.BN_DIGITS) else None


def guide_row(client, model, rng):
    """A question the teacher writes about one passage, with the passages production would find for it."""
    lang = rng.choice(('en', 'bn'))  # gemma3:12b writes poor Banglish, so those answers come only from our own sentences
    wish = {'en': 'English', 'bn': 'Bangla script'}[lang]
    question = generate(client, model, [{'role': 'user', 'content': 'A small shop owner in Bangladesh asks a money question that this text answers. '
                                         f'Write only that one short question, in {wish}. No quotes.\n\nTEXT: {rng.choice(knowledge.index().chunks).text}'}], 60, 0.9)
    question = question.strip().split('\n')[0].strip('" ')
    passages = knowledge.prompt(knowledge.search(question))
    if not 8 < len(question) < 160 or not passages or understand.language(question, understand.normalize(question).split()) != lang:
        return None
    return dict(job='guide', language=lang, system=llm.system_prompt(question, passages=passages), user=question, known=passages, need=None)


def teach(client, model, rng, want, out):
    made = tried = 0
    while made < want:
        tried += 1
        try:
            row = guide_row(client, model, rng)
            answer = row and usable(generate(client, model, [{'role': 'system', 'content': row['system']}, {'role': 'user', 'content': row['user']}]), row)
        except httpx.HTTPError:
            continue
        if answer:
            made += 1
            out.write(json.dumps(dict(row, answer=answer, teacher=model), ensure_ascii=False) + '\n')
            out.flush()
            if made % 50 == 0:
                print(made, 'kept of', tried, flush=True)


def grams(text):
    text = ' '.join(re.findall(r'\w+', text.casefold()))
    return {text[i:i + 4] for i in range(max(1, len(text) - 3))}


def unseen(rows):
    """Drop repeats, and rows whose question is close to a benchmark or guide test question."""
    held = [grams(json.loads(line)[k]) for path in (ROOT / 'evals/fixtures').glob('*.jsonl') for line in path.read_text(encoding='utf8').splitlines() if line.strip()
            for k in ('question', 'text') if k in json.loads(line)]
    kept, seen = [], set()
    for row in rows:
        mine = grams(row['user'])
        key = (row['user'], row['answer'])
        if key not in seen and not any(len(mine & h) / len(mine | h) > 0.6 for h in held):
            seen.add(key)
            kept.append(row)
    return kept


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--seed', type=int, default=20261213)
    p.add_argument('--teacher', default='')
    p.add_argument('--teach', type=int, default=1500)
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    taught = a.out / 'taught.jsonl'
    if a.teacher:
        have = len(taught.read_text(encoding='utf8').splitlines()) if taught.exists() else 0
        with httpx.Client(timeout=180, trust_env=False) as client, taught.open('a', encoding='utf8', newline='\n') as out:
            teach(client, a.teacher, random.Random(a.seed + have), a.teach - have, out)
    rng = random.Random(a.seed)
    rows = [*entries(rng, 2600), *figures(rng, 1300), *refusals(rng, 900)]
    if taught.exists():
        more = [json.loads(line) for line in taught.read_text(encoding='utf8').splitlines()]
        rows += [r for r in more if r['job'] == 'guide' and r['language'] != 'bl' and not HINDI.search(r['user'] + r['answer'])]
    rows = unseen(rows)
    rng.shuffle(rows)
    cut, report = max(1, len(rows) // 20), {}
    for name, part in (('validation', rows[:cut]), ('train', rows[cut:])):
        raw = ''.join(json.dumps({'source': 'synthetic', 'job': r['job'], 'language': r['language'], 'messages': [
            {'role': 'system', 'content': r['system']}, {'role': 'user', 'content': r['user']}, {'role': 'assistant', 'content': r['answer']}]},
            ensure_ascii=False) + '\n' for r in part).encode()
        (a.out / f'{name}.jsonl').write_bytes(raw)
        jobs = [r['job'] for r in part]
        report[name] = dict(rows=len(part), jobs={j: jobs.count(j) for j in sorted(set(jobs))}, sha256=hashlib.sha256(raw).hexdigest())
    report.update(seed=a.seed, teacher=a.teacher or None, persona_sha256=hashlib.sha256(prompts.CHAT_SYSTEM.encode()).hexdigest())
    (a.out / 'manifest.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf8')
    print(json.dumps(report, indent=1))


if __name__ == '__main__':
    main()
