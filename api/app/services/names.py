"""Is this name close to one on the United Nations sanctions list?

A copy of the list ships with the app and carries its date. A hit is only a reason for a person to look: many honest
people share a name with someone listed. No hit is not a clearance either, because the bank checks more lists than
this one.
"""
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path
import json
import re
import unicodedata

from api.app.services.watch import ALIKE

FILE = Path(__file__).resolve().parents[1] / 'un_list.json'
# Words that say nothing about who it is: titles, company forms, and the small words inside Arabic and Bengali names.
PLAIN = set('AL EL UL BIN IBN ABU ABD MD MOHD MR MRS MS DR SHEIKH HAJI THE OF AND FOR CO COMPANY LTD LIMITED INC LLC PLC CORP '
            'CORPORATION GROUP TRADING ENTERPRISE ENTERPRISES INTERNATIONAL BANK FOUNDATION GENERAL'.split())
VARIANTS = {**dict.fromkeys('MUHAMMAD MOHAMMAD MOHAMED MOHAMMED MOHAMAD MUHAMMED MUHAMAD'.split(), 'MOHAMMED'),
            **dict.fromkeys('AHMED AHMAD AHMET'.split(), 'AHMED'), **dict.fromkeys('HUSSAIN HOSSAIN HUSSEIN HUSAYN HOSSEIN HUSAIN'.split(), 'HUSSEIN'),
            **dict.fromkeys('ABDUL ABDEL ABDAL'.split(), 'ABDUL')}
COMMON = {'MOHAMMED', 'AHMED', 'HUSSEIN', 'ABDUL', 'ALI', 'KHAN', 'RAHMAN', 'HASSAN', 'HASAN', 'ABDULLAH', 'ISLAM'}
CLOSE = .87


# Latin letters that do not come apart into a plain letter and a mark, and digits typed in place of letters.
SPELLED = {**ALIKE, **str.maketrans({'ł': 'l', 'ø': 'o', 'đ': 'd', 'ð': 'd', 'ı': 'i', 'æ': 'ae', 'œ': 'oe', 'þ': 'th', 'ə': 'e'})}
AS_LETTERS = str.maketrans('01345', 'OIEAS')


def plain(name):
    """The name in plain Latin capitals. A letter borrowed from another alphabet because it looks the same is read as it looks."""
    text = unicodedata.normalize('NFKD', name.replace('-', ' ').replace("'", '').replace('’', '')).casefold()
    text = ''.join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != 'Cf')
    return text.translate(SPELLED).upper()


def words(name):
    found = (w.translate(AS_LETTERS) if re.search('[A-Z]', w) else w for w in re.findall(r'[A-Z0-9]+', plain(name)))
    return [VARIANTS.get(w, w) for w in found]


@lru_cache(maxsize=1)
def book():
    raw = json.loads(FILE.read_text(encoding='utf-8'))
    rows = []
    for reference, kind, regime, main, aliases in raw['entries']:
        for name in (main, *aliases):
            all_words = words(name)
            telling = [w for w in all_words if w not in PLAIN and len(w) > 1]
            if telling:
                rows.append((reference, kind, regime, main, name, telling, ''.join(all_words)))
    return dict(date=raw['generated'], source=raw['source'], entries=len(raw['entries']), rows=rows)


def alike(a, b):
    if a == b:
        return 1.0
    if min(len(a), len(b)) < 4 or abs(len(a) - len(b)) > 3:
        return 0.0
    odd = [i for i, (x, y) in enumerate(zip(a, b)) if x != y] if len(a) == len(b) else []
    if len(odd) == 2 and odd[1] == odd[0] + 1 and a[odd[0]] == b[odd[1]] and a[odd[1]] == b[odd[0]]:
        return .95  # two neighbouring letters changed places: the commonest slip of a typing hand
    matcher = SequenceMatcher(None, a, b, autojunk=False)
    return matcher.ratio() if matcher.quick_ratio() >= CLOSE and matcher.ratio() >= CLOSE else 0.0


def compare(asked, listed):
    """How much of both names is the same, word by word, in any order. 0 to 1."""
    left, total, telling = list(listed), 0.0, 0
    for word in asked:
        best = max(left, key=lambda w: alike(word, w), default=None)
        score = alike(word, best) if best else 0.0
        if score:
            left.remove(best)
            total += score
            telling += word not in COMMON
    matched = len(listed) - len(left)
    if matched < 2 and not (len(asked) == len(listed) == 1 and total == 1.0):
        return 0.0
    if not telling and not (matched == len(asked) == len(listed) and matched >= 3):
        return 0.0  # sharing only "Mohammed" and "Rahman" says nothing
    return total / max(len(asked), min(len(listed), len(asked) + 1))


def check(name, most=5):
    """Possible matches, best first. `readable` is False when the name is not in Latin letters, which this list uses."""
    listed = book()
    base = dict(list='UN Security Council Consolidated List', list_date=listed['date'], list_entries=listed['entries'], source=listed['source'])
    asked = [w for w in words(name) if w not in PLAIN and len(w) > 1]
    joined = ''.join(words(name))
    # A name partly in another script, or with nothing in it but "Trading Co Ltd", has not been checked at all.
    readable = any(re.search('[A-Z]{2}', w) for w in asked) and not any(c.isalpha() and not 'A' <= c <= 'Z' for c in plain(name))
    found = {}
    for reference, kind, regime, main, alias, telling, squeezed in listed['rows']:
        score = 1.0 if joined == squeezed and len(joined) >= 5 else compare(asked, telling) if asked else 0.0
        if score >= .8 and score > found.get(reference, {}).get('score', 0):
            found[reference] = dict(reference=reference, kind=kind, regime=regime, name=main, matched=alias, score=round(score, 2))
    return dict(base, readable=readable, matches=sorted(found.values(), key=lambda x: (-x['score'], x['reference']))[:most])
