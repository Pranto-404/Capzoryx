"""Name check against the UN list: are changed spellings of listed names still found, and how often is an honest name stopped?

Listed names come from the list in the app. The changes are made by rule: words in another order, one letter lost,
one letter doubled, two letters swapped, small letters, or a letter from another alphabet that looks the same. Honest names are common Bangladeshi and Chinese
given and family names joined at random; none was chosen after seeing a result. A second set holds the names most shared
with listed people ("Abdul Karim"). Some of those are listed names letter for letter, so stopping them is right, but
it shows how often an honest owner will be asked to have a payee checked.
"""
import json
import random
import time

from api.app.services.names import book, check, words

GIVEN = ('Rahim Karim Jamal Kamal Salma Nasrin Farhana Tanvir Imran Sadia Rafiq Shahin Rubel Mizan Nusrat Tania Mahmud Arif Sohel Liton '
         'Wei Jing Ming Fang Li Na Hao Yan Lei Xin').split()
FAMILY = 'Uddin Hossain Islam Ahmed Rahman Khatun Akter Begum Miah Sarkar Chowdhury Das Roy Saha Khan Ali Wang Zhang Chen Liu Yang Huang Zhao Wu'.split()
FIRMS = ('Shenzhen Guangzhou Yiwu Dhaka Ningbo Hangzhou Chattogram Foshan').split()
TRADE = ('Bright Textile', 'Golden Packaging', 'Sunrise Machinery', 'Star Electronics', 'Green Leather', 'Ocean Logistics')

SHARED = ([f'Abdul {n}' for n in 'Karim Aziz Salam Hakim Malek Latif Kader Jabbar Mannan Hamid Majid Rashid Halim Wahab Gafur Khaleque Motin Barek'.split()]
          + [f'Mohammad {n}' for n in 'Hassan Ali Yusuf Ibrahim Ismail Selim Shahid Farid Nasir Kamal'.split()])
LOOKS_SAME = str.maketrans('aeopcxyiAEOPCXBHKMT', 'аеорсхуіАЕОРСХВНКМТ')


def changed(rng, name):
    parts = name.split()
    long = max(range(len(parts)), key=lambda i: len(parts[i]))
    word, at = parts[long], rng.randrange(1, max(2, len(parts[long]) - 2))
    out = {'as written': name, 'small letters': name.lower(), 'other order': ' '.join(reversed(parts)),
           'look-alike letters': name.translate(LOOKS_SAME)}
    if len(word) >= 6:
        for label, new in (('letter lost', word[:at] + word[at + 1:]), ('letter doubled', word[:at] + word[at] + word[at:]),
                           ('letters swapped', word[:at] + word[at + 1] + word[at] + word[at + 2:])):
            out[label] = ' '.join([*parts[:long], new, *parts[long + 1:]])
    return out


def run(seed=20261228, listed=120, honest=300):
    rng = random.Random(seed)
    pool = [r for r in {row[0]: row for row in book()['rows']}.values() if len(words(r[3])) >= 2]
    tried, found, times = {}, {}, []
    for reference, _, _, main, *_ in rng.sample(pool, listed):
        for label, name in changed(rng, main).items():
            began = time.perf_counter()
            hit = reference in {m['reference'] for m in check(name, most=50)['matches']}
            times.append(1000 * (time.perf_counter() - began))
            tried[label] = tried.get(label, 0) + 1
            found[label] = found.get(label, 0) + hit
    names = [f'{rng.choice(GIVEN)} {rng.choice(FAMILY)}' for _ in range(honest)] + [f'{c} {t} Co Ltd' for c in FIRMS for t in TRADE]
    stopped = [n for n in names if check(n)['matches']]
    shared = [n for n in SHARED if check(n)['matches']]
    out = dict(seed=seed, list_date=book()['date'], entries=book()['entries'], found_pct={k: round(100 * found[k] / tried[k], 1) for k in tried},
               honest_names=len(names), honest_stopped_pct=round(100 * len(stopped) / len(names), 1), examples=stopped[:5],
               shared_names=len(SHARED), shared_stopped=len(shared), shared_examples=shared[:5],
               milliseconds=dict(median=round(sorted(times)[len(times) // 2]), slowest=round(max(times))))
    out['gate_passed'] = out['found_pct']['as written'] == 100 and min(out['found_pct'].values()) >= 80 and out['honest_stopped_pct'] <= 5
    return out


if __name__ == '__main__':
    report = run()
    print(json.dumps(report, indent=2, ensure_ascii=False))
    raise SystemExit(0 if report['gate_passed'] else 1)
