"""Say a whole day in one breath, many thousand ways, and check that every payment is read: amount, direction, none lost.

The notes are made up from the phrases below. This measures the rule reader that works without any AI model.
    python scripts/check_day_notes.py 100000
"""
import random
import sys
from collections import Counter
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from api.app.voice_batch import split_note  # noqa: E402

NAMES = {'en': ['Rahim', 'Karim', 'Salma', 'Fahim', 'Nupur Store', 'Jamal bhai'], 'bl': ['rahim', 'karim', 'salma apa', 'fahim', 'jamal bhai'],
         'bn': ['রহিম', 'করিম', 'সালমা আপা', 'ফাহিম', 'জামাল ভাই']}
# (what is said, direction). {n} is a name and {a} an amount.
SAID = {
    'en': [('paid rent {a}', 'out'), ('transport {a}', 'out'), ('gave {n} {a}', 'out'), ('I gave {n} {a}', 'out'), ('I give {n} {a}', 'out'),
           ('bought fabric {a}', 'out'), ('spent {a} on lunch', 'out'), ('paid electricity bill {a}', None), ('tea and snacks {a}', 'out'),
           ('received {a} from {n}', 'in'), ('got {a} from {n}', 'in'), ('{n} gave me {a}', 'in'), ('{n} give me {a}', 'in'), ('{n} paid me {a}', 'in'),
           ('{n} sent {a} to me', 'in'), ('sold shirts {a}', 'in')],
    'bl': [('dokan vara {a} dilam', 'out'), ('transport {a}', 'out'), ('{n} ke {a} dilam', 'out'), ('cha nasta {a}', 'out'), ('mal kinlam {a}', 'out'),
           ('biddut {a} dilam', 'out'), ('karmochari beton {a} disi', 'out'), ('{n} theke {a} pelam', 'in'), ('{n} theke {a} paisi', 'in'),
           ('{n} amake {a} dise', 'in'), ('{n} {a} dise', 'in'), ('bikri {a}', 'in'), ('{n} ferot dise {a}', 'in')],
    'bn': [('দোকান ভাড়া {a} দিলাম', 'out'), ('ট্রান্সপোর্ট {a}', 'out'), ('{n}কে {a} দিলাম', 'out'), ('চা নাস্তা {a}', 'out'), ('মাল কিনলাম {a}', 'out'),
           ('বেতন {a} দিয়েছি', 'out'), ('{n} থেকে {a} পাইছি', 'in'), ('{n} থেকে {a} পেলাম', 'in'), ('{n} আমাকে {a} দিয়েছে', 'in'),
           ('{n} {a} দিয়েছে', 'in'), ('বিক্রি {a}', 'in')]}
JOIN = {'en': [', ', '. ', ' and ', ' ', ' then '], 'bl': [', ', ' ar ', ' ', ' tarpor ', '. '], 'bn': [', ', ' আর ', ' ', '। ', ' তারপর ']}
DAY = {'en': ['today ', ''], 'bl': ['aj ', ''], 'bn': ['আজ ', '']}
BN = str.maketrans('0123456789', '০১২৩৪৫৬৭৮৯')


def money(rng, lang):
    value = rng.choice([rng.randrange(20, 1000, 10), rng.randrange(1000, 60000, 50), rng.randrange(1, 90) * 1000])
    text = rng.choice([str(value), f'{value:,}'])
    if value % 1000 == 0 and lang != 'en' and rng.random() < .5:
        text = f'{value // 1000} ' + ('hajar' if lang == 'bl' else 'হাজার')
    unit = {'en': ' taka', 'bl': ' taka', 'bn': ' টাকা'}[lang]
    return value, (text.translate(BN) if lang == 'bn' else text) + (unit if rng.random() < .8 else '')


def note(rng):
    lang = rng.choice(list(SAID))
    text, want = rng.choice(DAY[lang]), []
    for i in range(rng.randint(1, 7)):
        phrase, direction = rng.choice(SAID[lang])
        value, spoken = money(rng, lang)
        text += (rng.choice(JOIN[lang]) if i else '') + phrase.format(n=rng.choice(NAMES[lang]), a=spoken)
        want.append((value, direction))
    return text, want


def check(text, want):
    """'right', 'shown for a check' (nothing is wrong without a warning) or 'wrong'."""
    drafts, dropped, _ = split_note(text, date(2026, 12, 13), 'BDT', 2, use_ai=False)
    got = [(d['amount_minor'] // 100, 'in' if d.get('direction') == 'inflow' else 'bill' if d['entry_type'] == 'bill' else 'out', d['needs_review']) for d in drafts]
    if len(got) == len(want) and all(g[0] == w[0] and w[1] in (None, g[1]) for g, w in zip(got, want)):
        return 'right'
    silent = not dropped and not any(g[2] for g in got)
    return 'wrong' if silent else 'shown for a check'


def run(count, seed=1):
    rng = random.Random(seed)  # noqa: S311 - made-up notes, nothing secret
    result, examples = Counter(), {}
    for _ in range(count):
        text, want = note(rng)
        verdict = check(text, want)
        result[verdict] += 1
        if verdict != 'right':
            examples.setdefault(verdict, []).append((text, want))
    return result, examples


if __name__ == '__main__':
    total = int(sys.argv[1]) if len(sys.argv) > 1 else 10000
    sys.stdout.reconfigure(encoding='utf-8')
    counts, shown = run(total)
    print({k: f'{v} ({v / total:.2%})' for k, v in counts.items()})
    for verdict, rows in shown.items():
        print('\n' + verdict)
        for text, want in sorted(rows, key=lambda row: len(row[0]))[:12]:
            drafts, dropped, _ = split_note(text, date(2026, 12, 13), 'BDT', 2, use_ai=False)
            print('  ', text, '\n      want', want, '\n      got ', [(d['amount_minor'] // 100, d['entry_type'], d['needs_review']) for d in drafts], [d['reason'] for d in dropped])
