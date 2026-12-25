"""A week of spending in one voice note: speech to text, then one checked draft per entry.

Flow: audio (opus, up to 3 minutes) -> Whisper large-v3 on Groq (free tier), then Gemini as a fallback -> transcript the
owner can edit -> entries. An AI model splits the transcript, but nothing it says is trusted on its own:
  * every entry must quote words that are really in the transcript,
  * its amount must be a number actually said in those words (digits, Bangla digits, or number words in Bangla,
    Banglish or English, e.g. "dui hajar pachsho", "দেড় হাজার", "2.5k"),
  * its date is worked out here from what was said ("gotokal", "shombar", "3 din age"); a sentence without a date
    belongs to the day mentioned before it.
When no AI service answers, a rule-based splitter makes the drafts. Nothing is saved until the owner confirms;
saving many drafts is one atomic step (see inputs.add_records).
"""
import base64
import binascii
import json
import logging
import math
import os
import re
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from datetime import date, timedelta
from typing import Literal
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
from fastapi import APIRouter, Depends
from pydantic import Field, StrictBool

from api.app import security as sec
from api.app.accounts import today_bd
from api.app.contracts import Contract
from api.app.currencies import CURRENCIES
from api.app.note_reader import HUNDREDS as NOTE_HUNDREDS
from api.app.note_reader import SMALL as NOTE_SMALL
from api.app.note_reader import read as read_note
from api.app.note_reader import unclear
from api.app.routes import db_connection, principal

log = logging.getLogger(__name__)
router = APIRouter(prefix='/api/assist')
TRANSPORT = None  # tests inject an httpx.MockTransport
MAX_AUDIO_BYTES = 2_400_000  # about 10 minutes of 32 kbps opus; the recorder stops at 3
MAX_TRANSCRIPT = 4000
MAX_ENTRIES = 40
LOOKBACK_DAYS = 14

# ---------- numbers said aloud ----------
BN_DIGITS = str.maketrans('০১২৩৪৫৬৭৮৯', '0123456789')
_SMALL = {}


def _add(words, start, step=1):
    for i, word in enumerate(words.split()):
        _SMALL[unicodedata.normalize('NFC', word)] = start + i * step


_add('এক দুই তিন চার পাঁচ ছয় সাত আট নয় দশ এগারো বারো তেরো চৌদ্দ পনেরো ষোলো সতেরো আঠারো উনিশ', 1)
_add('বিশ একুশ বাইশ তেইশ চব্বিশ পঁচিশ ছাব্বিশ সাতাশ আটাশ ঊনত্রিশ', 20)
_add('ত্রিশ একত্রিশ বত্রিশ তেত্রিশ চৌত্রিশ পঁয়ত্রিশ ছত্রিশ সাঁইত্রিশ আটত্রিশ ঊনচল্লিশ', 30)
_add('চল্লিশ একচল্লিশ বিয়াল্লিশ তেতাল্লিশ চুয়াল্লিশ পঁয়তাল্লিশ ছেচল্লিশ সাতচল্লিশ আটচল্লিশ ঊনপঞ্চাশ', 40)
_add('পঞ্চাশ একান্ন বাহান্ন তিপ্পান্ন চুয়ান্ন পঞ্চান্ন ছাপ্পান্ন সাতান্ন আটান্ন ঊনষাট', 50)
_add('ষাট একষট্টি বাষট্টি তেষট্টি চৌষট্টি পঁয়ষট্টি ছেষট্টি সাতষট্টি আটষট্টি ঊনসত্তর', 60)
_add('সত্তর একাত্তর বাহাত্তর তিয়াত্তর চুয়াত্তর পঁচাত্তর ছিয়াত্তর সাতাত্তর আটাত্তর ঊনআশি', 70)
_add('আশি একাশি বিরাশি তিরাশি চুরাশি পঁচাশি ছিয়াশি সাতাশি আটাশি ঊননব্বই', 80)
_add('নব্বই একানব্বই বিরানব্বই তিরানব্বই চুরানব্বই পঁচানব্বই ছিয়ানব্বই সাতানব্বই আটানব্বই নিরানব্বই', 90)
_add('one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen '
     'eighteen nineteen', 1)
_add('twenty thirty forty fifty sixty seventy eighty ninety', 20, 10)
# Banglish (romanised Bangla) as people type and as speech engines spell it.
for words, value in [('ek ak', 1), ('dui du duii', 2), ('tin teen', 3), ('char', 4), ('panch pach paach', 5),
                     ('choy chhoy soy', 6), ('saat sat', 7), ('aat aath', 8), ('noy nou', 9), ('dosh dos', 10),
                     ('egaro', 11), ('baro', 12), ('tero', 13), ('choddo', 14), ('ponero', 15), ('sholo', 16),
                     ('shotero', 17), ('atharo', 18), ('unish', 19), ('bish bis', 20), ('tirish tiris trish', 30),
                     ('chollish cholish', 40), ('ponchash ponchas', 50), ('shaat shat', 60), ('sottor', 70),
                     ('ashi', 80), ('nobboi', 90)]:
    for word in words.split():
        _SMALL.setdefault(word, value)
_HUNDREDS = {}
for i, forms in enumerate(['এক', 'দুই দু', 'তিন', 'চার', 'পাঁচ', 'ছয় ছ', 'সাত', 'আট', 'নয়']):
    for form in forms.split():
        for ending in ('শ', 'শো', 'শত', 'সো'):
            _HUNDREDS[unicodedata.normalize('NFC', form + ending)] = (i + 1) * 100
for spelling in ('কুড়ি', 'কুডি', 'কুরি'):
    _SMALL[unicodedata.normalize('NFC', spelling)] = 20
for i, forms in enumerate(['ek', 'du dui', 'tin', 'char', 'pach panch', 'choy chhoy', 'sat saat', 'at aat', 'noy']):
    for form in forms.split():
        for ending in ('sho', 'sh', 'show', 'shoto'):
            _HUNDREDS[form + ending] = (i + 1) * 100
for form, value in (('দেড়শ', 150), ('দেড়শো', 150), ('আড়াইশ', 250), ('আড়াইশো', 250), ('dersho', 150), ('dershow', 150), ('deersho', 150),
                    ('araisho', 250), ('araishow', 250), ('adaisho', 250)):
    _HUNDREDS[unicodedata.normalize('NFC', form)] = value
for word, value in NOTE_HUNDREDS.items():
    _HUNDREDS.setdefault(word, value)
for word, value in NOTE_SMALL.items():
    if not word.isascii():  # Bangla spellings such as পনের and আঠার
        _SMALL.setdefault(word, value)
HUNDRED = {'hundred', 'শ', 'শো', 'শত', 'sho', 'shoto'}
SCALES = {'thousand': 1000, 'হাজার': 1000, 'hajar': 1000, 'hazar': 1000, 'k': 1000,
          'lakh': 100_000, 'lac': 100_000, 'lakhs': 100_000, 'লাখ': 100_000, 'লক্ষ': 100_000,
          'million': 1_000_000, 'crore': 10_000_000, 'কোটি': 10_000_000, 'koti': 10_000_000}
FRACTIONS = {'দেড়': 1.5, 'der': 1.5, 'deŗ': 1.5, 'আড়াই': 2.5, 'arai': 2.5, 'adai': 2.5}
HALF_MORE = {unicodedata.normalize('NFC', word): value for word, value in (
    ('সাড়ে', 0.5), ('sare', 0.5), ('shade', 0.5), ('sharhe', 0.5), ('পৌনে', -0.25), ('poune', -0.25), ('pouno', -0.25),
    ('সোয়া', 0.25), ('shoya', 0.25), ('sowa', 0.25), ('showa', 0.25), ('soya', 0.25))}
TOKEN = re.compile(r'\d+(?:[.,]\d+)*(?:\.\d+)?k?|[^\W\d][\w\u0981-\u0983\u09bc\u09be-\u09cd\u09d7\u09e2\u09e3\u200c\u200d]*', re.UNICODE)


def _norm(text):
    return unicodedata.normalize('NFC', text.translate(BN_DIGITS)).casefold()


def _digit(token):
    raw = token[:-1] if token.endswith('k') else token
    try:
        value = float(raw.replace(',', ''))
    except ValueError:
        return None
    return value * 1000 if token.endswith('k') else value


def _amount_runs(tokens):
    """(value, first token, token after the last) for every amount said in normalised `tokens`."""
    found = []
    i = 0
    while i < len(tokens):
        start = i
        total, current, fraction, half, seen = 0.0, 0.0, 0.0, 0.0, False
        while i < len(tokens):
            word = tokens[i]
            number = _digit(word) if word[0].isdigit() else None
            if number is not None:
                if i > start and tokens[i - 1][0].isdigit():  # "500 600": two numbers, not 1,100
                    break
                current += number
            elif word in _SMALL:
                current += _SMALL[word]
            elif word in _HUNDREDS:
                current, half = current + _HUNDREDS[word] + half * 100, 0.0
            elif word in HUNDRED and fraction:  # "দেড় শ"
                current, fraction = current + fraction * 100, 0.0
            elif word in HUNDRED and seen:
                current, half = max(current, 1) * 100 + half * 100, 0.0
            elif word in FRACTIONS:
                fraction = FRACTIONS[word]
            elif word in HALF_MORE:
                half = HALF_MORE[word]
            elif word in SCALES and (seen or fraction):
                base = fraction or current or 1
                total += (base + half) * SCALES[word]
                current, fraction, half = 0.0, 0.0, 0.0
            elif word == 'and' and seen:
                pass
            else:
                break
            seen = True
            i += 1
        if seen:
            value = total + current
            if math.isfinite(value) and value > 0:
                found.append((round(value, 2), start, i))
        if i == start:
            i += 1
    return found


def spoken_amounts(text):
    """Every amount said in `text`, as numbers in major units ("2 hajar 500" -> 2500, "দেড় হাজার" -> 1500)."""
    return {value for value, _, _ in _amount_runs(TOKEN.findall(_norm(text)))}


# ---------- spelling of what a speech model heard ----------
# Whisper writes Bangla by ear: "পাছ হাজার" for পাঁচ হাজার, "সাডে বারো", "আঠারো স পনচাস", "তাকা", "দিসেম্বর". Only spelling is mended here:
# a number word is mended only next to another amount word, and only when one known word sounds like it.
_SOUND = str.maketrans({'ছ': 'স', 'চ': 'স', 'শ': 'স', 'ষ': 'স', 'ঝ': 'জ', 'য': 'জ', 'ঠ': 'ত', 'ট': 'ত', 'থ': 'ত', 'ড': 'দ', 'ঢ': 'দ', 'ধ': 'দ', 'র': 'দ',
                        'ণ': 'ন', 'ঞ': 'ন', 'ঙ': 'ন', 'ী': 'ি', 'ূ': 'ু', 'ঈ': 'ই', 'ঊ': 'উ', 'ঁ': None, '্': None, '়': None, 'ঃ': None, '\u200c': None, '\u200d': None})
_HEARD_AS = {unicodedata.normalize('NFC', heard): meant for heard, meant in (
    pair.split('=') for pair in (
        'তাকা=টাকা|তাকার=টাকার|টাকাা=টাকা|আছকে=আজকে|আচকে=আজকে|এশেছে=এসেছে|এশেচে=এসেছে|এসেচে=এসেছে|দিসেম্বর=ডিসেম্বর|দিসেমবর=ডিসেম্বর|ডিসেমবর=ডিসেম্বর|জানুআরি=জানুয়ারি|'
        'হাজাট=হাজার|হাজাড়=হাজার|হাজর=হাজার|হাজাকা=হাজার টাকা|আন্লাম=আনলাম|দিলান=দিলাম|দকান=দোকান|দকানে=দোকানে|দুকান=দোকান|ভারা=ভাড়া|কারেন=কারেন্ট|কর্মচারি=কর্মচারী|কর্মচারিকে=কর্মচারীকে|'
        'বিকাস=বিকাশ|বাকীতে=বাকিতে|গতকালকেে=গতকালকে|হয়ছে=হইছে').split('|'))}


def _sound(word):
    return unicodedata.normalize('NFD', word).translate(_SOUND)


_BY_SOUND = {}
for _word in [w for table in (_SMALL, _HUNDREDS, SCALES, FRACTIONS, HALF_MORE, dict.fromkeys(HUNDRED)) for w in table if not w.isascii()]:
    _BY_SOUND.setdefault(_sound(_word), []).append(_word)
_BY_BONES = {}  # the same, without vowels: "পোয়েত্রিশ" and "পঁয়ত্রিশ"
_VOWELS = re.compile('[\u0985-\u0994\u09be-\u09cc\u09d7]')
for _word in [w for table in (_SMALL, _HUNDREDS) for w in table if not w.isascii()]:
    if len(_VOWELS.sub('', _sound(_word))) >= 4:
        _BY_BONES.setdefault(_VOWELS.sub('', _sound(_word)), []).append(_word)
_AMOUNT_WORDS = {w for table in (_SMALL, _HUNDREDS, SCALES, FRACTIONS, HALF_MORE, HUNDRED) for w in table} | {'টাকা', 'টাকার'}


def _same_number(words):
    values = {table[w] for w in words for table in (_SMALL, _HUNDREDS, SCALES, FRACTIONS, HALF_MORE) if w in table}
    return len(values) == 1 or set(words) <= HUNDRED


def mend(text):
    """The transcript with Bangla number words, taka, days and common shop words in their usual spelling."""
    text = unicodedata.normalize('NFC', text)
    text = re.sub(r'(?<![\w\u0980-\u09ff])([\u0980-\u09ff]{2,8}?)্?[টত]াকা(র?)(?![\u0980-\u09ff])',
                  lambda m: f'{m.group(1)} টাকা{m.group(2)}' if _sound(m.group(1)) in _BY_SOUND else m.group(0), text)  # "পাছ্টাকা"
    pieces = re.split(r'([\u0980-\u09ff]+)', text)
    pieces[1::2] = [_HEARD_AS.get(word, word) for word in pieces[1::2]]
    pieces = re.split(r'([\u0980-\u09ff]+)', ''.join(pieces))
    words = pieces[1::2]
    for i in reversed(range(len(words))):  # from the right: "পাছ হাজার টাকা" is settled by its last word first
        word = words[i]
        if word in _AMOUNT_WORDS or not re.fullmatch(r'\s+', pieces[2 * i + 2] or 'x'):
            continue
        following = words[i + 1] if i + 1 < len(words) else ''
        meant = _BY_SOUND.get(_sound(word), []) or _BY_BONES.get(_VOWELS.sub('', _sound(word)), [])
        if following in _AMOUNT_WORDS and meant and _same_number(meant):
            words[i] = meant[0]
        else:  # "আথাশে ডিসেম্বর"
            day = _BY_SOUND.get(_sound(word.removesuffix('ে')), []) if following.startswith('তারিখ') or following in _MONTH_NAMES else []
            if day and _same_number(day) and _SMALL.get(day[0], 99) <= 31:
                words[i] = day[0] + 'ে'
    pieces[1::2] = words
    return ''.join(pieces)


_MONTH_NAMES = {unicodedata.normalize('NFC', w) for w in 'জানুয়ারি ফেব্রুয়ারি মার্চ এপ্রিল মে জুন জুলাই আগস্ট সেপ্টেম্বর অক্টোবর নভেম্বর ডিসেম্বর'.split()}


# ---------- dates said aloud ----------
WEEKDAYS = {
    0: ('monday', 'সোমবার', 'shombar', 'sombar', 'somobar', 'shomobar'),
    1: ('tuesday', 'মঙ্গলবার', 'mongolbar', 'mongalbar'),
    2: ('wednesday', 'বুধবার', 'budhbar', 'budbar', 'budhobar'),
    3: ('thursday', 'বৃহস্পতিবার', 'brihospotibar', 'bishudbar', 'bishudbar', 'brihoshpotibar'),
    4: ('friday', 'শুক্রবার', 'shukrobar', 'sukrobar'),
    5: ('saturday', 'শনিবার', 'shonibar', 'sonibar'),
    6: ('sunday', 'রবিবার', 'robibar', 'robbar', 'রোববার'),
}
TODAY_WORDS = ('today', 'আজ', 'আজকে', 'আজকের', 'aj', 'aaj', 'ajke', 'aajke', 'ajker')
YESTERDAY_WORDS = ('yesterday', 'গতকাল', 'গতকালকে', 'গতকালকের', 'গতকালের', 'gotokal', 'gotokaal', 'gotokalke', 'gotkal', 'kal', 'kalke', 'kalker',
                   'কাল', 'কালকে', 'কালকের')
DAY_BEFORE_WORDS = ('পরশু', 'পরশুদিন', 'porshu', 'porsu', 'poshu')
AGO = re.compile(r'(\d+)\s*(?:din|দিন|days?)\s*(?:age|আগে|ago)')


def _weekday(text):
    words = TOKEN.findall(_norm(text))
    lowered = _norm(text)
    for weekday, names in WEEKDAYS.items():
        if any(n in words or (not n.isascii() and n in lowered) for n in names):
            return weekday
    return None


MONTHS = [tuple(_norm(form) for form in forms.split()) for forms in (
    'january jan জানুয়ারি', 'february feb ফেব্রুয়ারি', 'march mar মার্চ', 'april apr এপ্রিল', 'may মে', 'june jun জুন', 'july jul জুলাই', 'august aug আগস্ট',
    'september sept sep সেপ্টেম্বর', 'october oct অক্টোবর', 'november nov নভেম্বর', 'december dec ডিসেম্বর')]
MONTH_DAY = re.compile(r'(?<![\d.,])(\d{1,2})(?:st|nd|rd|th|e|i|ই|শে)?\s*(' + '|'.join(form for forms in MONTHS for form in forms) + r')(?:ের|ে|er|e)?(?![\w\u0980-\u09ff])')
# "আঠাশে ডিসেম্বর", "তিরিশ তারিখে": a day of the month said in words. Written as digits, so it is a date and never an amount.
_DAY_NAMES = {**{word: value for word, value in _SMALL.items() if value <= 31}, 'পহেলা': 1, 'পয়লা': 1, 'পয়লা': 1, 'poyla': 1, 'pohela': 1, 'দোসরা': 2, 'তেসরা': 3}
SPOKEN_DATE = re.compile(r'(?<![\w\u0980-\u09ff])(' + '|'.join(sorted(map(re.escape, _DAY_NAMES), key=len, reverse=True)) + r')(?:শে|ে|ই|e|i)?\s+(?=(?:tarikh|তারিখ|'
                         + '|'.join(form for forms in MONTHS for form in forms) + r'|(?:din|দিন|days?)\s+(?:por|pore|পর|পরে|later)))')


def _dates_in_digits(lowered):
    return SPOKEN_DATE.sub(lambda m: f'{_DAY_NAMES[m.group(1)]} ', lowered)


def said_day(text, today, week_start=None):
    """The day a phrase refers to, or None. A weekday falls in the chosen week (week_start .. +6 days); without one,
    in the seven days ending today."""
    lowered = _dates_in_digits(_norm(text))
    words = TOKEN.findall(lowered)
    if 'day before yesterday' in lowered or any(w in words for w in DAY_BEFORE_WORDS):
        return today - timedelta(days=2)
    match = AGO.search(lowered)
    if match is None:
        for word, value in _SMALL.items():  # "tin din age", "তিন দিন আগে"
            if value <= 13 and re.search(rf'(?<!\w){re.escape(word)}\s*(?:din|দিন|days?)\s*(?:age|আগে|ago)', lowered):
                return today - timedelta(days=value)
    elif int(match.group(1)) <= LOOKBACK_DAYS:
        return today - timedelta(days=int(match.group(1)))
    weekday = _weekday(text)
    if weekday is not None:
        end = week_start + timedelta(days=6) if week_start else today
        return end - timedelta(days=(end.weekday() - weekday) % 7)
    if any(w in words for w in YESTERDAY_WORDS):
        return today - timedelta(days=1)
    if any(w in words for w in TODAY_WORDS):
        return today
    named = MONTH_DAY.search(lowered)
    if named:
        month = next(i for i, forms in enumerate(MONTHS, 1) if named.group(2) in forms)
        for year in (today.year, today.year - 1):  # a note is about the past: "28 december" said in January is last year
            try:
                day = date(year, month, int(named.group(1)))
            except ValueError:
                return None
            if day <= today:
                return day
        return None
    iso = re.search(r'(20\d\d)-(\d\d)-(\d\d)', lowered)
    if iso:
        try:
            return date(int(iso.group(1)), int(iso.group(2)), int(iso.group(3)))
        except ValueError:
            return None
    return None


THIS_DAY_OF_MONTH = re.compile(r'(?<![\d.,])(\d{1,2})(?:st|nd|rd|th|e|i|ই|শে)?\s*(?:tarikh|তারিখ)')
AFTER_DAYS = re.compile(r'(?<![\d.,])(\d{1,2})\s*(?:din|দিন|days?)\s*(?:por|pore|পর|পরে|er moddhe|এর মধ্যে|later|time)|(?:in|within|after)\s+(\d{1,2})\s+days?')
AFTER_WEEKS = re.compile(r'(?:আগামী|পরের|সামনের)\s+(?:সপ্তাহ|হপ্তা)|এক\s+সপ্তাহ|next week|a week|agami shopta|porer shopta|samner shopta|ek shopta')
NEXT_MONTH = re.compile(r'(?:আগামী|পরের|সামনের)\s+মাস|next month|agami mash|porer mash|samner mash')
MONTH_END = re.compile(r'মাস(?:ের)?\s+শেষ|end of (?:the|this) month|month end|masher shesh|mash shesh')
TOMORROW = re.compile(r'(?<![\w\u0980-\u09ff])(?:আগামীকাল|আগামী\s+কাল|কাল|কালকে|কালকের|tomorrow|agamikal|agami kal|kal|kalke)(?![\w\u0980-\u09ff])')
OVERMORROW = re.compile(r'(?<![\w\u0980-\u09ff])(?:পরশু|পরশুদিন|porshu|day after tomorrow)(?![\w\u0980-\u09ff])')


def due_day(text, today):
    """The coming day a promise names ("২৮ ডিসেম্বর দিব", "৩০ তারিখে", "শুক্রবার", "next week"), or None. Always today or later."""
    lowered = _dates_in_digits(_norm(text))
    named = MONTH_DAY.search(lowered)
    if named:
        month = next(i for i, forms in enumerate(MONTHS, 1) if named.group(2) in forms)
        for year in (today.year, today.year + 1):
            try:
                day = date(year, month, int(named.group(1)))
            except ValueError:
                continue
            if day >= today:
                return day
        return None
    numbered = THIS_DAY_OF_MONTH.search(lowered)
    if numbered:
        for ahead in range(3):  # "৩১ তারিখ" said in a month of 30 days is the next month that has one
            month = today.month - 1 + ahead
            try:
                day = date(today.year + month // 12, month % 12 + 1, int(numbered.group(1)))
            except ValueError:
                continue
            if day >= today:
                return day
        return None
    digits = ' '.join(str(_SMALL[w]) if w in _SMALL and _SMALL[w] <= 60 else w for w in TOKEN.findall(lowered))
    later = AFTER_DAYS.search(digits)
    if later:
        return today + timedelta(days=int(later.group(1) or later.group(2)))
    if NEXT_MONTH.search(lowered):
        return today + timedelta(days=30)
    if MONTH_END.search(lowered):
        first = today.replace(day=1)
        return (first + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    weekday = _weekday(text)
    if weekday is not None:
        return today + timedelta(days=(weekday - today.weekday()) % 7 or 7)
    if AFTER_WEEKS.search(lowered):
        return today + timedelta(days=7)
    if OVERMORROW.search(lowered):
        return today + timedelta(days=2)
    if TOMORROW.search(lowered):
        return today + timedelta(days=1)
    return None


# ---------- what kind of statement a part is ----------
INCOME = re.compile(r'\b(?:received|got|earned|sold|sale|sales|collected|income|pelam|pailam|peyechi|peyesi|paisi|'
                    r'bikri|becha|bechlam|joma|borrowed|nilam|niyechilam)\b|পেয়েছি|পেলাম|পাইলাম|বিক্রি|বেচা|বেচলাম|(?<![\u0980-\u09ff])আয়(?![\u0980-\u09ff])|জমা|'
                    r'নিয়েছিলাম|নিয়েছি|নিলাম|পেয়েছিলাম|পাইসি|পাইছি|পাইছিলাম|পাইসিলাম|পেয়েছি|পাইছে|পাইসে|\bpaichi\b|\bpaisilam\b|\bpaichilam\b', re.I)
BILL = re.compile(r'\b(?:baki|due|owe|bill pending|unpaid)\b|(?<!\w)বাকি(?![\w\u0981-\u09cd])|পাওনা', re.I)
SPENT = re.compile(r'\b(?:paid|pay|spent|spend|bought|buy|gave|given|give|dilam|diyechi|disi|dichi|kinlam|kinechi|khoroch|khorch|bhara|vara|'
                   r'rent|transport|bill|salary|beton|mal|bazar|nasta|chaa|cha|lunch|tel|fuel|repair|kharcha|expense|kinsi|'
                   r'delivery|packaging|electricity|biddut|snacks?|food|tea|rickshaw|riksha|internet|wifi|recharge|wages?|kisti)\b|'
                   # Whole words only: "জামাল" holds "মাল" and "চাচা" holds "চা", and neither is a cost.
                   r'(?<![\u0980-\u09ff])(?:দিলাম|দিসি|দিছি|দিয়েছি|দিয়েছিলাম|দিতে পেরেছি|কিনলাম|কিনেছি|কিনছি|খরচ|ভাড়া|'
                   r'(?:বিল|বেতন|মাল|বাজার|নাস্তা|নাশতা|চা|তেল|ট্রান্সপোর্ট|পরিবহন|যাতায়াত|রিকশা|বিদ্যুৎ|কিস্তি|মজুরি|ডেলিভারি|মেরামত)'
                   r'(?:য়ের|ের|র|ে|টা)?(?![\u0980-\u09ff]))', re.I)
PURCHASE = re.compile(r'(?:৳\s*\d+(?:[.,]\d+)*|টাকা)\s+দিয়ে(?:ই)?\s+|'
                      r'\b(?:paid for|bought|spent on)\b', re.I)
REQUESTED = re.compile(r'ধার\s+চে(?:য়ে|ই)ছিল|টাকা\s+চে(?:য়ে|ই)ছিল|'
                       r'টাকা\s+(?:চে(?:য়ে|য়ে)ছেন?|চাইছে|চাইসে|চাচ্ছে)(?![\u0980-\u09ff])|'
                       r'\b(?:asked (?:me )?(?:for|to lend)|wanted to borrow|dhar cheyechilo|cheyechilo|cheyeche|cheyechen|chaise|chaiche|chacche|chaitese)\b', re.I)
BALANCE = re.compile(r'আমার কাছে.{0,80}টাকা (?:আছে|ছিল)|হাতে.{0,60}টাকা (?:আছে|ছিল)|'
                     r'\b(?:cash on hand|balance|had left|taka ase|taka ache)\b', re.I)
# "Rahim 5000 taka dey nai", "দেইনি", "pai nai", "didn't pay": nothing moved.
NEGATED = re.compile(r'\b(?:dey ?nai|dei ?nai|dey ?ni|deini|dini|dei nii|pai ?nai|pay ?nai|paini|hoy ?nai|hoini|'
                     r'not paid|didn\'?t|did not|never|no payment)\b|দেয়নি|দেয়নি|দেইনি|দিইনি|দিনি|পাইনি|পায়নি|পায়নি|হয়নি|হয়নি', re.I)
# Plans and questions are not money that moved: "kal dibo", "will pay", "koto dibo?".
PLANNED = re.compile(r'\b(?:dibo|debo|dibe|debe|diben|deben|pabo|pabe|dite hobe|korbo|kinbo|will pay|will buy|will give|going to|need to|have to|must|plan|planning|next week|'
                     r'agami|porer shoptahe)\b|দিব|দেব|পাবো|পাব(?:ে|েন)?(?![\u0980-\u09ff])|দিতে হবে|কিনব|করব|আগামী|পরের সপ্তাহে', re.I)
# "amake Sadia 500 dise", "আমাকে রহিম ৫০০ টাকা দিয়েছে": someone gave money TO the owner, so it came in.
TO_ME = re.compile(r'\b(?:gave|gives?|given|paid|pays?|sent|sends?|handed|returned|repaid|transferred)\s+(?:(?:it|this|that|back)\s+)?(?:to\s+)?(?:me|us)\b|'
                   r'\b(?:gave|gives?|paid|pays?|sent|sends?|handed|returned|repaid|transferred)\b[^;।]{0,40}\bto\s+(?:me|us)\b|'
                   r'\b(?:amake|amare|amay|amaye)\b.{0,60}\b(?:dise|disey|dichhe|dicche|dilo|dilen|diyeche|diyechen|dise)\b|'
                   r'(?:আমাকে|আমারে|আমায়).{0,60}(?:দিসে|দিছে|দিল|দিলো|দিয়েছে|দিয়েছেন|দিয়েছে|দিলেন)|'
                   # "Karim 700 taka ferot dise": someone paid money back to the owner.
                   r'\bferot\s+(?:dise|dichhe|dicche|dilo|dilen|diyeche|diyechen)\b|'
                   r'ফেরত\s+(?:দিসে|দিছে|দিল|দিলো|দিয়েছে|দিয়েছেন|দিলেন)(?![\u0980-\u09ff])', re.I)
# Goods sent back: no cash moved by itself, so the owner has to say what happened to the money.
GOODS_BACK = re.compile(r'\bmal(?:ta|gulo)?\s+(?:ferot|ferat)\b|মাল(?:টা|গুলো)?\s+ফেরত', re.I)
# What is left after a customer paid part of it: "করিম ২০০০ টাকা দিয়ে গেল, আর ১৫০০ বাকি".
REST_OWED = re.compile(r'^\W*(?:আর|ar|r|and)?\s*[\d,.]+\s*(?:টাকা|taka|tk)?\s*(?:বাকি|baki)\W*$', re.I)
BN_NEGATED = re.compile(r'(?:দেয়|দেই|দিই|পাই|পায়|হয়)\s+নাই|(?:দিতে|পেতে)\s+পারিনি'
                        r'|(?:দিলাম|দিসি|দিছি|দিয়েছি|দিসে|দিছে|দিল|দিলো|পেলাম|পাইলাম|পাইসি|পাইছি|কিনলাম|করলাম|নিলাম|হইসে|হয়েছে)'
                        r'\s+না(?![\u0980-\u09ff])(?!\s+না)')
# "500 taka dilam na" (I did not give it): a verb followed by "na". "na na" is a correction, not a negation.
VERB_NA = re.compile(r'\b(?:dilam|disi|dichi|diyechi|dise|dilo|dey|dei|pailam|pelam|paisi|paichi|korlam|kinlam|kinsi|'
                     r'nilam|hoise|hoyeche)\s+na\b(?!\s+na\b)', re.I)

# "Rohim gave 500 taka", "Salma paid 700": someone else is the giver, so the money most likely came in. The owner checks it.
COST_WORD = (r'(?:i|we|ami|amra|and|then|also|today|yesterday|rent|bills?|salary|salaries|wages?|staff|workers?|transport|electricity|current|gas|water|'
             r'internet|wifi|phone|mobile|recharge|tax|vat|loan|kisti|installments?|advance|suppliers?|repairs?|food|lunch|tea|snacks?|'
             r'delivery|packaging|shop|stock|fuel|beton|vara|bhara|bazar|mal|cha|nasta|khoroch)')
THEY_GAVE = re.compile(r'^\W*(?:(?:today|yesterday|aj|ajke|kal|gotokal|and|then)\s+)*(?!' + COST_WORD + r'\b)[a-z][\w.\'-]*'
                       r'(?:\s+(?!' + COST_WORD + r'\b)[a-z][\w.\'-]*){0,2}?\s+(?:gave|gives?|paid|pays|sent|sends?|returned|repaid)\s+(?:back\s+)?(?:bdt|tk|taka|৳)?\s*\d', re.I)
DID_GIVE = re.compile(r'\b(?:dise|disey|dichhe|dicche|dilo|dilen|diyeche|diyechen|pathaise|pathailo)\b|'
                      r'(?:দিসে|দিছে|দিলো|দিলেন|দিয়েছে|দিয়েছেন|পাঠিয়েছে|পাঠাইছে)(?![\u0980-\u09ff])', re.I)
TO_SOMEONE = re.compile(r'\b\w+\s+ke\b|\b\w{3,}ke\b|[\u0980-\u09ff]কে(?![\u0980-\u09ff])', re.I)
# Goods taken now and paid later: "মাল এসেছে ... ২৮ ডিসেম্বর দিতে হবে", "মাল আনলাম, টাকা দিব ৩০ তারিখ".
_CAME = r'(?:এসেছে|আসছে|আসলো|এলো|আইছে|আসিয়াছে|পাঠিয়েছে|পাঠাইছে|দিয়ে গেছে|দিয়া গেছে|esheche|eseche|ashche|asche|aise|elo|pathaise|pathiyeche|came|arrived|delivered)'
_GOODS = (r'(?:মাল|মালামাল|পণ্য|জিনিস|জিনিসপত্র|চাল|ডাল|তেল|আটা|চিনি|কাপড়|স্টক|সিমেন্ট|রড|ওষুধ|বিল|চালান|mal|malamal|ponno|jinish|chal|dal|kapor|'
          r'goods|stock|products?|items?|supplies|materials?|invoice)(?:টা|গুলো|গুলা|ta|gulo|gula)?')
_WORD_END = r'(?![\w\u0980-\u09ff])'
ARRIVED = re.compile(r'(?<![\w\u0980-\u09ff])' + _GOODS + _WORD_END + r'(?:\s+(?!টাকা|taka)[^\s।.,]+){0,6}?\s+' + _CAME + _WORD_END
                     + r'|worth\s+(?:[^\s।.,]+\s+){1,4}(?:came|arrived|delivered)\b|(?:টাকার|takar)\s+(?:[^\s।.,]+\s+){1,4}' + _CAME + _WORD_END, re.I)
TAKEN = re.compile(r'(?:কিনলাম|কিনেছি|কিনছি|কিনসি|আনলাম|এনেছি|আনছি|আনসি|নিলাম|নিয়েছি|নিছি|নিসি)' + _WORD_END
                   + r'|\b(?:kinlam|kinechi|kinsi|kinchi|anlam|enechi|ansi|anchi|nilam|niyechi|nisi|bought|purchased|took)\b', re.I)
_PAY_LATER = (r'(?:দিতে হবে|দিব|দিবো|দেব|দেবো|দিয়ে দিব|দিয়ে দেব|শোধ করব|পরিশোধ করব|dite hobe|dibo|debo|shodh korbo|(?:have|need|has) to pay|must pay|(?<!she )(?<!he )(?<!they )(?<!customer )will pay|i owe|payable)')
PAY_LATER = re.compile(r'(?<![\w\u0980-\u09ff])' + _PAY_LATER + _WORD_END, re.I)


TOOK_ON_CREDIT = re.compile(r'(?:বাকিতে|বাকি|bakite|baki)\s+(?:\S+\s+)?(?:নিছে|নিসে|নিয়েছে|নিয়ে গেছে|নিল|নিলো|nise|nichhe|niyeche|nilo|niye geche)(?![\w\u0980-\u09ff])'
                            r'|\b[a-z]{2,}(?<!\bwe)\s+took\b.{0,40}\bon credit\b', re.I)  # a customer took goods


def _on_credit(text):
    """Where the promise to pay starts in a part that says goods were taken first, else None."""
    bought = ARRIVED.search(text) or TAKEN.search(text)
    later = bought and PAY_LATER.search(text, bought.end())
    return bought.end() if later else None


FROM_SOMEONE = re.compile(r'\b(?:from|theke|thekey)\b|থেকে|থেইকা', re.I)


def _composed(pattern):
    """The text is compared in one Unicode form (য় can be typed two ways), so the patterns use that form too."""
    return re.compile(unicodedata.normalize('NFC', pattern.pattern), pattern.flags)


INCOME, SPENT, PURCHASE, TO_ME, DID_GIVE, NEGATED, BN_NEGATED, PLANNED, BILL, ARRIVED, TAKEN, PAY_LATER, TOOK_ON_CREDIT = map(
    _composed, (INCOME, SPENT, PURCHASE, TO_ME, DID_GIVE, NEGATED, BN_NEGATED, PLANNED, BILL, ARRIVED, TAKEN, PAY_LATER, TOOK_ON_CREDIT))


def likely_income(text):
    """For a part with no clear payment word: does it read like money that came in? Always shown to the owner for a check."""
    text = _norm(text)
    if THEY_GAVE.search(text) or FROM_SOMEONE.search(text):
        return True
    return bool(DID_GIVE.search(text)) and not TO_SOMEONE.search(text)


def intent(text):
    """'income', 'bill', 'expense', or a reason the part is not a money movement ('negated', 'planned', 'question', 'unclear')."""
    if '?' not in text and TOOK_ON_CREDIT.search(_norm(text)):
        return 'planned'  # a customer took goods and has not paid
    one = read_note(text)
    if one:
        return 'unclear' if not one[3] else {'in': 'income', 'out': 'expense', 'due': 'bill', 'owed': 'planned'}[one[0]]
    text = _norm(text)
    if NEGATED.search(text) or BN_NEGATED.search(text) or VERB_NA.search(text):
        return 'negated'
    if '?' not in text and _on_credit(text) is not None:
        return 'bill'
    if PLANNED.search(text):
        return 'planned'
    if '?' in text:
        return 'question'
    if REQUESTED.search(text):
        return 'requested'
    if BALANCE.search(text) and not (SPENT.search(text) or PURCHASE.search(text) or INCOME.search(text)):
        return 'balance'
    if BILL.search(text):
        return 'bill'
    if GOODS_BACK.search(text):
        return 'unclear'
    if ARRIVED.search(text) and not TAKEN.search(text):
        return 'bill'  # goods came in and nobody said they were paid for; the owner confirms it
    if TO_ME.search(text):
        return 'income'
    if PURCHASE.search(text):
        return 'expense'
    if INCOME.search(text):
        return 'income'
    if THEY_GAVE.search(text):
        return 'unclear'
    if SPENT.search(text):
        return 'expense'
    return 'unclear'


CORRECTION = r'\b(?:na\s+na|no\s+no|correction|i mean)\b|না\s+না|(?<!\w)মানে(?!\w)'
SPLIT = re.compile(rf'[.](?!\d)|[।!;\n]+|(?<=\?)|,(?!\d|\s*(?:{CORRECTION}))|'
                   r'\b(?:tarpor|tarpore|and then|then|arpor|erpor|after that)\b|'
                   r'আর তারপর|তারপরে|তারপর|এরপরে|এরপর|(?=\s+(?:ও তো|সে তো|কিন্তু)\s)|'
                   r'(?<=টাকা আছে)(?=\s)|(?<=টাকা ছিল)(?=\s)|'
                   r'(?=\s+(?:এইটা|এটা|ওইটা|ওটা|সেটা|eita|eta|oita|seta)\s(?:\S+\s+){0,6}?(?:দিতে হবে|দিবো?|দেবো?|dite hobe|dibo|debo)(?![\u0980-\u09ff]))', re.I)
CONTRAST = re.compile(r'^(?:কিন্তু|but)\s+', re.I)
JOIN = re.compile(r'\b(?:and|ar|r|ebong|ebang)\b|(?<!\w)(?:আর|এবং)(?!\w)', re.I)
CORRECTED = re.compile(CORRECTION, re.I)
ISO_DAY = re.compile(r'\b20\d\d-\d\d-\d\d\b')
# Numbers that are not money: phone numbers, dates ("12 december"), weights and counts ("5 kg", "3 ta").
NOT_MONEY = re.compile(
    r'(?<!\d)(?:\+?88)?01\d{9}(?!\d)|'
    r'(?<![\d.,])\d{1,2}(?:st|nd|rd|th|e|i|ই|শে)?\s*(?:tarikh|তারিখ(?:ে|ের)?|january|february|march|april|may|june|july|august|'
    r'september|october|november|december|জানুয়ারি|ফেব্রুয়ারি|মার্চ|এপ্রিল|মে|জুন|জুলাই|আগস্ট|সেপ্টেম্বর|অক্টোবর|নভেম্বর|ডিসেম্বর)(?:ের|ে|er|e)?(?![\w\u0980-\u09ff])|'
    r'(?<![\d.,])\d{1,2}\s*(?:din|দিন|days?)\s*(?:por|pore|পর|পরে|later)(?![\w\u0980-\u09ff])|(?:in|within|after)\s+\d{1,2}\s+days?\b|'
    r'(?<![\d.,])\d+(?:\.\d+)?\s*(?:kg|kgs|kilo|keji|gram|gm|litre|liter|pcs|pieces?|dozen|meters?|metres?|goj|gaj|bosta|packets?|'
    r'কেজি|কিলো|গ্রাম|লিটার|পিস|ডজন|মিটার|গজ|বস্তা|প্যাকেট|%|percent)(?![\w\u0980-\u09ff])|'
    r'(?<![\d.,])\d{1,2}\s*(?:ta|ti|jon|টা|টি|জন)(?![\w\u0980-\u09ff])', re.I)
WORD_AGO = re.compile(r'(?<!\w)(?:' + '|'.join(re.escape(word) for word, value in _SMALL.items() if value <= 13)
                      + r')\s*(?:din|দিন|days?)\s*(?:age|আগে|ago)(?!\w)')
CURRENCY_WORDS = {
    'BDT': r'৳|টাকা|তাকা|\b(?:taka|takar|tk)\b',
    'USD': r'\busd\b|\bus\s+dollars?\b|ডলার',
    'EUR': r'€|\b(?:eur|euros?)\b|ইউরো',
    'GBP': r'£|\b(?:gbp|pounds? sterling)\b',
    'INR': r'₹|\b(?:inr|indian\s+rupees?)\b',
}
DOLLAR_CURRENCIES = {'USD', 'CAD', 'AUD', 'NZD', 'SGD', 'HKD'}
FILLER = re.compile(r'\b(?:i|me|us|gave|gives?|today|yesterday|aj|ajke|kal|gotokalke|gotokal|ebong|ami|amar|kache|dise|dilo|diyeche|taka|takar|tk|bdt|hundred|january|february|march|april|june|july|august|september|october|november|december|dilam|diyechi|disi|pelam|pailam|paichi|paisi|e|te|theke|ke|r|ar|and|then|tarpor)\b|(?<![\u0980-\u09ff])টাকা(?:র|য়|য়|টা)?(?![\u0980-\u09ff])|(?<![\u0980-\u09ff])(?:আমি|আমার|আমাকে|কাছে|এবং|একটি|একটা|এসেছে|আসছে|দিতে|হবে|তাকে)(?![\u0980-\u09ff])|দিলাম|পেলাম|থেকে|গতকাল(?:কের|কে|ের)?|(?<![\u0980-\u09ff])আজ(?:কে)?(?![\u0980-\u09ff])|দিয়েছে|দিসে|দিছে', re.I)


# "sold 3 shirts 2400 taka": a small bare number right after the verb counts things; the money comes later.
COUNTED = re.compile(r'\b(sold|bought|buy|got|received|sent|kinlam|kinsi|kinechi|bechlam|কিনলাম|কিনেছি|বেচলাম)\s+\d{1,2}\s+'
                     r'(?!taka|tk|bdt|টাকা|hajar|hazar|lakh|lac|thousand|crore|koti|হাজার|লাখ|কোটি|for|from|to|and|ar|on|by)(?=[a-z\u0980-\u09ff]+(?:\s+[a-z\u0980-\u09ff]+){0,1}\s+(?:for\s+|at\s+)?(?:৳|tk|bdt)?\s*\d)', re.I)


def _payment_amounts(text):
    one = read_note(text)
    if one:  # one payment, read whole: "12 ta shirt 250 taka kore" is 3,000 and "500 na, 600 dilam" is 600
        return {one[1]}
    normalized = COUNTED.sub(r'\1 ', _dates_in_digits(_norm(text)))
    normalized = NOT_MONEY.sub(' ', ISO_DAY.sub(' ', WORD_AGO.sub(' ', AGO.sub(' ', normalized))))
    return spoken_amounts(CORRECTED.split(normalized)[-1])


def _has_unreadable_amount_tail(part):
    """A word between a known spoken number and its currency can be a misheard part of that number."""
    tokens = TOKEN.findall(_norm(part))
    for i, token in enumerate(tokens):
        if token not in _SMALL and token not in _HUNDREDS and not token[0].isdigit():
            continue
        for end in range(i + 2, min(i + 4, len(tokens))):
            if tokens[end] not in {'টাকা', 'টাকার', 'তাকা', 'তাকার', 'কা', 'taka', 'takar'}:
                continue
            middle = tokens[i + 1:end]
            if all(word not in {'টাকা', 'টাকার', 'তাকা', 'তাকার', 'taka', 'takar', 'tk'} for word in middle):
                if any(word not in _SMALL and word not in _HUNDREDS and word not in SCALES
                       and word not in HUNDRED and word != 'and' and not word[0].isdigit() for word in middle):
                    return True
    return False


def _foreign_currency(part, currency):
    codes = {code for code in re.findall(r'\b[A-Z]{3}\b', part) if code in CURRENCIES}
    codes.update(code for code, pattern in CURRENCY_WORDS.items() if re.search(pattern, part, re.I))
    dollars = '$' in part or re.search(r'\bdollars?\b', part, re.I)
    return any(code != currency for code in codes) or (dollars and currency not in DOLLAR_CURRENCIES)


def _wordy(text):
    """At least two words that are not numbers, currency or filler: a clause, not just part of a number."""
    words = [w for w in TOKEN.findall(_norm(FILLER.sub(' ', text))) if not w[0].isdigit() and w not in _SMALL and w not in SCALES
             and w not in _HUNDREDS and w not in HUNDRED and w not in ('tk', 'taka', 'টাকা', 'and', 'ar')]
    return len(words) >= 2


def _note_parts(transcript):
    # A sentence that is one payment stays whole: a comma or "and" inside it holds a total, a correction or the day it is due.
    parts = []
    for sentence in re.split(r'[.](?!\d)|[।!;\n]+|(?<=\?)', transcript):
        sentence = sentence.strip(' ,')
        parts += [sentence] if read_note(sentence) else _clauses(sentence)
    return _with_promises(parts)


def _with_promises(parts):
    """"মাল এসেছে। এটা ২৮ ডিসেম্বর দিতে হবে।": the promise has no amount of its own, so it belongs to the goods just before it."""
    joined = []
    for part in parts:
        text = _norm(part)
        before = joined[-1] if joined else ''
        if before and PAY_LATER.search(text) and '?' not in text and not _payment_amounts(part) and (
                len(_payment_amounts(before)) == 1 or MONEY_WORDS & set(_flat(before).split())):
            goods = _norm(before)
            if (ARRIVED.search(goods) or TAKEN.search(goods) or BILL.search(goods)) and intent(before) in ('expense', 'bill', 'unclear'):
                joined[-1] = before + ', ' + part
                continue
        joined.append(part)
    return joined


def _clauses(sentence):
    parts = []
    for fragment in SPLIT.split(sentence):
        fragment = fragment.strip(' ,')
        if len(fragment) < 3:
            continue
        # Keep number phrases such as "one hundred and fifty" together.
        start = 0
        for match in JOIN.finditer(fragment):
            left = fragment[start:match.start()].strip()
            right = fragment[match.end():].strip()
            # Two payments joined by "and"/"আর": split when both halves have an amount and real words, and at least one
            # half says what happened ("one hundred and fifty" has no words besides numbers, so it stays together).
            known = (intent(left) != 'unclear') + (intent(right) != 'unclear')
            if (known == 2 or (_wordy(left) and _wordy(right))) and _payment_amounts(left) and _payment_amounts(right):
                parts.append(left)
                start = match.end()
        parts.append(fragment[start:].strip())
    return [clause for part in parts for clause in _run_on_clauses(part)]


# A whole day said in one breath, with no pause or "and": "dokan vara 5000 dilam transport 300 rahim theke 12 hajar pelam".
MONEY_WORDS = {'taka', 'tk', 'bdt', 'taaka', 'টাকা', 'টাকার', 'takar'}
END_VERBS = {_norm(word) for word in (
    'dilam disi dichi diyechi dise disey dichhe dicche dilo dilen diyeche diyechen pelam pailam paisi paichi peyechi peyesi nilam '
    'niyechi korlam korsi korechi khoroch khorch kinlam kinsi kinechi bechlam hoise hoyeche hoilo lagse legeche gese gelo geche joma '
    'ferot dey dei pai hoy na nai ni দিলাম দিসি দিছি দিয়েছি দিয়েছিলাম দিসে দিছে দিল দিলো দিলেন দিয়েছে দিয়েছেন পেলাম পাইলাম পাইসি পাইছি পেয়েছি '
    'নিলাম নিয়েছি করলাম করছি করেছি খরচ কিনলাম কিনছি কিনেছি বেচলাম হইছে হইসে হয়েছে লাগছে লেগেছে গেছে গেল জমা ফেরত দেয় দেই পাই হয় না নাই নি').split()}
START_VERBS = {'i', 'we', 'paid', 'pay', 'gave', 'give', 'got', 'received', 'spent', 'bought', 'sold', 'sent', 'collected', 'earned'}
PREPOSITIONS = {'from', 'to', 'for', 'on', 'by', 'as', 'in', 'at'}
DAY_WORDS = {_norm(word) for word in TODAY_WORDS + YESTERDAY_WORDS + DAY_BEFORE_WORDS}
JOINS = {'and', 'ar', 'r', 'o', 'then', 'also', 'plus', 'আর', 'ও', 'এবং', 'ebong'}
# These tie two numbers together ("1000 taka'r moddhe 500 dilam"), so the clause is left whole for the owner to split.
TIED = {_norm(word) for word in ('moddhe modhye moddhye out of baki between per kore instead discount bad মধ্যে বাকি করে বাদ প্রতি').split()}


def _run_on_clauses(part):
    """Cut a clause that holds several payments after each amount and its verb. Returns [part] when that is not safe."""
    if CORRECTED.search(_norm(part)) or len(_payment_amounts(part)) < 1:
        return [part]
    found = list(TOKEN.finditer(part))
    words = [_norm(m.group()) for m in found]
    money = _payment_amounts(part)
    runs = []
    for value, first, after in _amount_runs(words):
        tail = _norm(part[found[first].start():found[min(after, len(found) - 1)].end()])
        counted = first and COUNTED.match(' '.join(words[first - 1:]))
        if value in money and not counted and not NOT_MONEY.match(tail) and not AGO.match(tail):
            runs.append((first, after))
    if len(runs) < 2:
        return [part]
    cuts = []
    for (_, after), (following, _) in zip(runs, runs[1:]):
        between = words[after:following]
        if TIED & set(between):
            return [part]
        j = 0
        while j < len(between) and between[j] in MONEY_WORDS:
            j += 1
        if j and j < len(between) and between[j] in ('theke', 'থেকে'):  # "1000 taka theke 500 dilam": out of the 1000
            return [part]
        if j:  # "৫০০ টাকা রহিমকে দিলাম | ...": the receiver stands between the amount and its verb
            verb = next((k for k in range(j + 1, min(j + 4, len(between) - 1)) if between[k] in END_VERBS), None)
            if verb and (between[verb - 1] == 'ke' or between[verb - 1].endswith(('কে', 'রে'))) and between[verb - 1] not in DAY_WORDS:
                j = verb
        while j < len(between) and between[j] in END_VERBS:
            j += 1
        if j < len(between) and between[j] in PREPOSITIONS:
            stop = next((k for k in range(j + 1, len(between)) if between[k] in START_VERBS | JOINS | DAY_WORDS), None)
            j = stop if stop is not None else min(j + 2, len(between))
        if j + 1 < len(between) and between[j] in DAY_WORDS and between[j + 1] in DAY_WORDS | JOINS:
            j += 1
        while j < len(between) and between[j] in JOINS:
            j += 1
        if all(word in DAY_WORDS or word in MONEY_WORDS for word in between[j:]):
            return [part]  # two bare numbers: only the owner knows what the second one is
        cuts.append(found[after + j].start())
    edges = [0, *cuts, len(part)]
    clauses = [re.sub(r'\s+(?:and|ar|r|আর|এবং|ও)$', '', part[a:b].strip(' ,'), flags=re.I) for a, b in zip(edges, edges[1:])]
    return clauses if all(_payment_amounts(clause) for clause in clauses) else [part]


SUM_WORDS = {_norm(word) for word in 'mot total sob mile miliye shob altogether মোট সব মিলিয়ে মিলে khoroch khorch cost spent খরচ holo হলো হইলো hoilo is'.split()}


def _only_a_total(part):
    """"mot khoroch 5450 taka" after the payments: the sum of them, not one more payment."""
    words = [_norm(m.group()) for m in TOKEN.finditer(part)]
    rest = {w for w in words if not w[0].isdigit() and w not in _SMALL and w not in SCALES and w not in _HUNDREDS
            and w not in HUNDRED and w not in MONEY_WORDS and w not in DAY_WORDS}
    return bool(rest & {_norm(w) for w in ('mot', 'total', 'altogether', 'মোট', 'মিলিয়ে', 'mile', 'miliye', 'মিলে')}) and rest <= SUM_WORDS


# Words that belong to an amount or only say that money moved. A label made of them tells the owner nothing.
_NOT_A_LABEL = {unicodedata.normalize('NFC', w) for w in ('got', 'paid', 'received', 'half', 'and', 'a', 'পেয়েছি', 'পেয়েছি', 'দিয়েছি', 'দিয়েছি', 'কাছ')} | set(HALF_MORE) | {
    unicodedata.normalize('NFC', w) for w in FRACTIONS}


def _title(part):
    """A short label from the words of the part: numbers, days and filler removed."""
    words = [w for w in re.split(r'\s+', FILLER.sub(' ', part)) if w and not any(ch.isdigit() for ch in w.translate(BN_DIGITS))
             and _weekday(w) is None and w.casefold() not in _SMALL and w.casefold() not in SCALES and w.casefold() not in _HUNDREDS
             and unicodedata.normalize('NFC', w.casefold()) not in _NOT_A_LABEL]
    return ' '.join(words[:5])[:40].strip(' ,.-') or ''


BN_DRAFT_LABELS = (
    (r'(?:দোকান|ঘর|গোডাউন|বাসা)(?:ের)?\s+ভাড়া', 'দোকান ভাড়া', 'rent'),
    (r'ক্রিকেট', 'ক্রিকেট', 'sports'),
    (r'স্ন্যাক্স|স্ন্যাকস|নাশতা|নাস্তা', 'স্ন্যাক্স / নাস্তা', 'food'),
    (r'ভাড়া', 'ভাড়া', 'transport'),
    (r'ধার.*(?:নিয়েছি|নিলাম|নিয়েছিলাম)|থেকে.{0,45}টাকা.{0,10}(?:নিয়েছি|নিলাম|নিয়েছিলাম)', 'টাকা নেওয়া', 'other'),
    (r'ওকে.{0,35}টাকা দিলাম|তাকে.{0,35}টাকা দিলাম|দিতে পেরেছি', 'টাকা দেওয়া', 'other'),
)


LATIN_DRAFT_LABELS = (
    (r'\btransport\b', 'Transport', 'transport'),
    (r'\b(?:inventory|stock kinsi)\b', 'Inventory', 'stock'),
    (r'\b(?:salary|beton)\b', 'Salary', 'salary'),
    (r'\b(?:electricity|biddut)\b', 'Electricity', 'utilities'),
    (r'\bdelivery\b', 'Delivery', 'delivery'),
    (r'\b(?:rent|vara|bhara)\b', 'Rent', 'rent'),
    (r'\bpackaging\b', 'Packaging', 'packaging'),
)


def _rule_label(part):
    for pattern, title, category in BN_DRAFT_LABELS + LATIN_DRAFT_LABELS:
        if re.search(pattern, _norm(part)):
            return title, category
    return _title(part), ''


_NOT_A_NAME = {_norm(word) for word in (
    'আমার আমি আমাকে আমাদের তার তাকে ওকে ওর সে এটা এইটা একটা একটি আর এবং ও কিন্তু তারপর কাছ কাছে দোকান ঘর বাড়ি বাজার বিকাশ নগদ ব্যাংক টাকা টাকার মাল নিয়ে দিয়ে আজ '
    'কে থেকে থেইকা সকালে বিকালে দুপুরে রাতে amar ami amake tar take oke or she eta eita ekta ar ebong and then from the a my me him her them kach kache dokan ghor bari bazar bkash '
    'bikash nagad bank taka takar mal niye diye today yesterday i we took bought goods credit on').split()} | DAY_WORDS | END_VERBS
_FROM_NAME = re.compile(r'([^,;।.!?\d]{2,60}?)\s+(?:থেকে|থেইকা|theke|thekey)' + _WORD_END, re.I)
_TO_NAME = re.compile(r'(?<![\w\u0980-\u09ff])([\u0980-\u09ff]{2,}?)\s?(?:কে|রে)' + _WORD_END + r'|\b([a-z]{3,}(?:\s+(?:bhai|apa|store|traders))?)\s+ke\b', re.I)
_FROM_ENGLISH = re.compile(r'\b(?:from|to|gave|paid)\s+((?:[A-Z][\w.\'&-]*)(?:\s+[A-Z][\w.\'&-]*){0,2})')


def _party(part):
    """Who was paid or who sent the goods, copied from the words: "রহিম বিল্ডার থেকে" -> "রহিম বিল্ডার", "রহিমকে দিলাম" -> "রহিম"."""
    text = unicodedata.normalize('NFC', part)
    found = _FROM_NAME.search(text)
    if found:
        name = []
        for word in reversed(found.group(1).split()):
            if _norm(word) in _NOT_A_NAME or _norm(word) in _SMALL or len(name) == 3:
                break
            name.insert(0, word)
        if name:
            return ' '.join(name)[:60]
    english = _FROM_ENGLISH.search(text)
    if english:
        return english.group(1)[:60]
    for found in _TO_NAME.finditer(text):
        name = found.group(1) or found.group(2)
        if _norm(name) not in _NOT_A_NAME and _norm(found.group(0)) not in _NOT_A_NAME:
            return name[:60]
    return ''


def rule_entries(transcript, speech=False):
    """A sentence-by-sentence reading used without AI, and to catch anything the AI missed."""
    entries = []
    for position, part in enumerate(_note_parts(transcript)):
        amounts = _payment_amounts(part)
        if amounts:
            title, category = _rule_label(part if (credit := _on_credit(_norm(part))) is None else _norm(part)[:credit])
            entries.append(dict(evidence=part, amount=next(iter(amounts)) if len(amounts) == 1 else None, party=_party(part),
                                type=intent(part), title=title, category=category, position=position))
        elif speech and intent(part) in ('income', 'expense', 'bill') and MONEY_WORDS & set(_flat(part).split()):
            # "তেশো টাকার মাল আনলাম": a payment was said but its amount was misheard. Keep it, with the amount left to the owner.
            entries.append(dict(evidence=part, amount=None, party=_party(part), type=intent(part), title=_rule_label(part)[0],
                                category='', position=position, unheard=True))
    return entries


# ---------- splitting with AI ----------
SPLIT_SYSTEM = (
    'You split a small business owner\'s voice note into separate money entries. The note may be Bangla, Banglish '
    '(Bangla in English letters) or English, and may contain speech-recognition mistakes.\n'
    'Return JSON only: {"entries":[{"evidence":"the exact words of the note for this one entry, copied character for '
    'character","amount":number as said (taka, digits only),"type":"expense|income|bill","due":"for a bill, the exact words that say when it will be paid, or empty","party":"who was paid or who '
    'paid, or empty","category":"one or two English words such as rent, transport, stock, salary, utilities, food, '
    'sales, repair, other","title":"a clean 2 to 4 word label in the language of the note, e.g. দোকান ভাড়া, '
    'Rahim theke bikri, Shop rent"}]}\n'
    'Rules: one entry for every separate payment, purchase or sale, even when they share a sentence; never merge two '
    'amounts; never invent an amount or a payment that was not said; convert number words to digits '
    '("dui hajar pachsho" = 2500, "দেড় হাজার" = 1500); if the speaker corrects an amount ("na na, 600"), give only '
    'the corrected amount; type "bill" for goods or a service taken from a supplier '
    'that the owner has not paid for yet, and put the sentence about the goods and the sentence about paying later in one entry '
    '("রহিম বিল্ডার থেকে ৫০০০ টাকার মাল এসেছে। এটা ২৮ ডিসেম্বর দিতে হবে" is one bill of 5000 with due "২৮ ডিসেম্বর"); if part was paid '
    'and part is still owed, give the paid part as "expense" and the rest as "bill"; "party" is the name only, without কে or থেকে; leave out '
    'anything that did not happen (not paid, a plan with nothing bought, money a customer will pay later, questions).')


def _providers():
    from api.app.chat import llm
    return [p for p in llm.available() if not p.own and p.name != 'pc']


def ai_entries(transcript, deadline):
    """Entries from the first AI service that returns valid JSON in time, or None."""
    from api.app.chat import llm
    messages = [{'role': 'system', 'content': SPLIT_SYSTEM}, {'role': 'user', 'content': transcript}]
    for provider in _providers():
        timeout = min(20, deadline - time.monotonic())
        if timeout <= 2:
            break
        payload = {'model': provider.model_name, 'messages': messages, 'temperature': 0, 'max_tokens': 2500,
                   'response_format': {'type': 'json_object'}}
        try:
            with httpx.Client(transport=TRANSPORT, trust_env=False, follow_redirects=False, timeout=timeout) as client:
                response = client.post(provider.url + '/chat/completions', json=payload, headers={'Authorization': 'Bearer ' + provider.key})
                if response.status_code == 404:  # a retired model name: take the next one the service still offers
                    provider.discover()
                    payload['model'] = provider.model_name
                    response = client.post(provider.url + '/chat/completions', json=payload, headers={'Authorization': 'Bearer ' + provider.key})
                if response.status_code == 400:  # a model without JSON mode: ask again without it
                    payload.pop('response_format')
                    response = client.post(provider.url + '/chat/completions', json=payload, headers={'Authorization': 'Bearer ' + provider.key})
            if response.status_code == 429:
                llm.rest(provider, 600)
                continue
            if response.status_code != 200:
                llm.rest(provider, 120)
                continue
            content = response.json()['choices'][0]['message']['content'] or ''
            content = content[content.find('{'):content.rfind('}') + 1]
            entries = json.loads(content).get('entries')
            if isinstance(entries, list):
                return entries, provider.name
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError, AttributeError):
            continue
    return None


# ---------- checking and turning entries into drafts ----------
def _flat(text):
    """Lower case, digits made ASCII, punctuation and extra spaces removed: for exact quote matching."""
    return ' '.join(TOKEN.findall(_norm(text)))


def quoted(evidence, transcript):
    """The entry quotes the note: its words appear, in order and together, in the transcript."""
    words = _flat(evidence)
    return bool(words) and f' {words} ' in f' {_flat(transcript)} '


CATEGORY = re.compile(r'^[a-z][a-z /&-]{0,30}$')
SKIP_REASONS = {
    'negated': 'NOT_PAID', 'planned': 'PLANNED', 'question': 'QUESTION',
    'requested': 'REQUESTED_ONLY', 'balance': 'BALANCE_ONLY',
}


def _part_dates(parts, today, week_start):
    day = None
    dates = []
    for part in parts:
        warnings = []
        promise = _on_credit(_norm(part))
        spoken = said_day(part if promise is None else _norm(part)[:promise], today, week_start)  # the due day is not the day it happened
        if spoken is not None:
            if day is not None and spoken < day and _weekday(part) is not None and week_start is None:
                warnings.append('The days in your note go backwards. Choose the week above if this was last week.')
            day = spoken
        elif day is None:
            warnings.append('No day was said, so today is used. Change it if needed.')
        effective = day or today
        unsafe = effective > today or effective < today - timedelta(days=60)
        if unsafe:
            warnings.append('Check the date.')
            effective = min(max(effective, today - timedelta(days=60)), today)
        dates.append((effective, warnings, unsafe))
    return dates


def checked_drafts(raw_entries, transcript, today, currency, digits, week_start=None, *, from_rules=False):
    """Validate model evidence and check the full clause for negation, currency and correction."""
    drafts, dropped = [], []
    parts = _note_parts(transcript)
    dates = _part_dates(parts, today, week_start)
    raw_entries = raw_entries or []
    if len(raw_entries) > MAX_ENTRIES:
        dropped.append(dict(evidence='', reason='TOO_MANY_ENTRIES', count=len(raw_entries) - MAX_ENTRIES))
    taken = set()
    amounts_in_parts = set()
    for raw in raw_entries[:MAX_ENTRIES]:
        if not isinstance(raw, dict):
            continue
        evidence = str(raw.get('evidence') or '').strip()[:MAX_TRANSCRIPT]
        quote = _flat(evidence)
        candidates = ([raw['position']] if from_rules else
                      [i for i, part in enumerate(parts) if quoted(evidence, part)])
        if not candidates and quoted(evidence, transcript):
            # The quote runs past the place where the note was cut: use the clause that holds its amount.
            near = [i for i, part in enumerate(parts) if quoted(part, evidence) or quoted(' '.join(_flat(part).split()[:3]), evidence)]
            candidates = [i for i in near if _payment_amounts(parts[i]) & _payment_amounts(evidence)]
        if not candidates:
            dropped.append(dict(evidence=evidence[:120], reason='NOT_IN_NOTE'))
            continue
        position = next((i for i in candidates if (i, quote) not in taken), candidates[0])
        part = parts[position]
        what = intent(part)
        if what == 'bill' and position and REST_OWED.match(part) and intent(parts[position - 1]) == 'income':
            what = 'planned'  # the customer still owes this; it is not the owner's bill
        if what in SKIP_REASONS:
            dropped.append(dict(evidence=part[:120], reason=SKIP_REASONS[what]))
            continue
        if position and _only_a_total(part):
            dropped.append(dict(evidence=part[:120], reason='BALANCE_ONLY'))
            continue
        if _foreign_currency(part, currency):
            dropped.append(dict(evidence=part[:120], reason='CURRENCY_MISMATCH'))
            continue
        try:
            amount = round(float(str(raw.get('amount')).replace(',', '')), 2)
        except (TypeError, ValueError):
            amount = 0
        unheard = from_rules and raw.get('unheard')
        said = _payment_amounts(evidence)
        corrected = bool(CORRECTED.search(part))
        if corrected:
            said &= _payment_amounts(part)
        if not unheard and (not math.isfinite(amount) or amount <= 0 or amount not in said):
            reason = 'AMBIGUOUS_AMOUNT' if from_rules and len(said) > 1 else 'AMOUNT_NOT_SAID'
            dropped.append(dict(evidence=part[:120], reason=reason))
            continue
        minor = int(round(amount * 10 ** digits)) if amount <= 10**12 else 0
        if not unheard and not 0 < minor <= 10**12:
            dropped.append(dict(evidence=part[:120], reason='AMOUNT_OUT_OF_RANGE'))
            continue
        if (position, minor) in amounts_in_parts:
            continue
        amounts_in_parts.add((position, minor))
        effective, date_warnings, unsafe_date = dates[position]
        warnings = date_warnings.copy()
        claimed = raw.get('type') if raw.get('type') in ('expense', 'income', 'bill') else None
        kind = what if what in ('expense', 'income', 'bill') else ('income' if read_note(part) else claimed or ('income' if likely_income(part) else 'expense'))
        if what == 'unclear':
            warnings.append('No payment word was heard. Check whether this money was paid or received.')
        elif claimed and claimed != what:
            warnings.append('The type was set from your words. Check it.')
        lowered = _norm(part)
        arrived = what == 'bill' and not PAY_LATER.search(lowered) and not BILL.search(lowered) and bool(ARRIVED.search(lowered))
        if arrived:
            warnings.append('Goods came in and no payment was said, so this is a bill to pay. Change the type if you already paid.')
        if unheard:
            warnings.append('Part of the amount is unclear. Enter the amount you heard.')
        party = re.sub(r'[\x00-\x1f]+', ' ', str(raw.get('party') or '')).strip()[:60]
        if not party or not quoted(party, part):  # a name the note does not hold is not used
            party = _party(part)
        category = str(raw.get('category') or '').strip().casefold()
        category = category if CATEGORY.match(category) else ''
        title = re.sub(r'[\x00-\x1f]+', ' ', str(raw.get('title') or '')).strip()[:40] or _title(part) or category.capitalize()
        if party and title.replace(' ', '') in (party + 'কে', party + 'রে'):
            title = party
        taken.add((position, quote))
        # A second "taka" with no number the reader knows, or a count next to the money, also needs the owner's eye.
        unread = sum(word in MONEY_WORDS for word in _flat(part).split()) > 1
        ambiguous = len(_payment_amounts(part)) > 1 or corrected or (unread and _on_credit(lowered) is None) or bool(COUNTED.search(_norm(part)))
        if ambiguous:
            warnings.append('Two numbers were said here. Check that this is the right amount.')
        memo = ' · '.join(x for x in (title, party if party and party not in title else '') if x)[:200]
        draft = dict(ok=True, kind='invoice' if kind == 'bill' else 'cash', entry_type=kind, amount_minor=minor,
                     currency=currency, workspace_currency=currency, currency_mismatch=False,
                     effective_on=effective.isoformat(), memo=memo, title=title, warnings=warnings, can_save=True,
                     needs_review=what == 'unclear' or ambiguous or unsafe_date or arrived or bool(unheard),
                     confidence=0.9 if not warnings else 0.6, evidence=part if corrected else evidence,
                     party=party, category=category, _position=position)
        if kind == 'bill':
            one = read_note(part)
            promise = PAY_LATER.search(lowered)
            start = _on_credit(lowered) or (promise.start() if promise else None)
            due = (due_day(str(raw.get('due') or ''), today) if quoted(str(raw.get('due') or ''), part) else None) or (
                due_day(lowered[start:] if _on_credit(lowered) else lowered, today) if start is not None else None)
            if due is None and one and one[2]:
                due = effective + timedelta(days=one[2])
            if due is None:
                due = effective + timedelta(days=7)
                warnings.append('No day was said for paying this, so seven days are used. Change it if needed.')
            draft.update(due_on=max(due, effective).isoformat(), vendor_name=party or 'Supplier', invoice_number=f'VOICE-{uuid4()}')
        else:
            draft.update(direction='inflow' if kind == 'income' else 'outflow', status='cleared')
        drafts.append(draft)
    return drafts, dropped


def split_note(transcript, today, currency, digits, *, use_ai=True, deadline=None, week_start=None, source='typed'):
    """Use validated AI entries, with deterministic recovery for missed clauses."""
    drafts, dropped = checked_drafts(rule_entries(transcript, source == 'speech'), transcript, today, currency, digits, week_start, from_rules=True)
    method = 'rules'
    if use_ai:
        found = ai_entries(transcript, deadline or time.monotonic() + 30)
        if found:
            ai_drafts, ai_dropped = checked_drafts(found[0], transcript, today, currency, digits, week_start)
            dropped = list({(d['evidence'], d['reason']): d for d in ai_dropped + dropped}.values())
            if ai_drafts:
                method = 'ai'
                covered = {d['_position'] for d in ai_drafts}
                extras = [d for d in drafts if d['_position'] not in covered]
                for extra in extras:
                    extra['warnings'].append('Found by the backup reader. Check it, or untick it if it is not a payment.')
                    extra['confidence'] = 0.5
                drafts = ai_drafts + extras
    drafts.sort(key=lambda d: d['_position'])
    # A contrast immediately after a request can repeat a transfer already stated just before it.
    # Keep every other repeated entry, since two distinct payments may have the same amount.
    parts = _note_parts(transcript)
    draft_by_part = {draft['_position']: draft for draft in drafts}
    repeated = set()
    for position, part in enumerate(parts):
        if position < 2 or not CONTRAST.match(part) or intent(parts[position - 1]) != 'requested':
            continue
        earlier, current = draft_by_part.get(position - 2), draft_by_part.get(position)
        if earlier and current and earlier['entry_type'] == current['entry_type'] == 'expense':
            same_amount = earlier['amount_minor'] == current['amount_minor']
            shared_recipient = re.search(r'(?:ওকে|তাকে|\bhim\b|\bher\b)', parts[position - 2]) and re.search(
                r'(?:ওকে|তাকে|\bhim\b|\bher\b)', part)
            if same_amount and shared_recipient:
                repeated.add(position)
    drafts = [draft for draft in drafts if draft['_position'] not in repeated]
    if len(drafts) > MAX_ENTRIES:
        dropped.append(dict(evidence='', reason='TOO_MANY_ENTRIES', count=len(drafts) - MAX_ENTRIES))
    for draft in drafts:
        if source == 'speech':
            if 0 < draft['amount_minor'] < 10 * 10 ** digits and currency == 'BDT':  # "পাঁচশ টাকা" is often heard as "পাঁচ টাকা"
                draft['needs_review'] = True
                draft['warnings'].append('This amount is very small. Check it against the recording.')
            if _has_unreadable_amount_tail(parts[draft['_position']]):
                draft['amount_minor'], draft['needs_review'] = 0, True
                if 'Part of the amount is unclear. Enter the amount you heard.' not in draft['warnings']:
                    draft['warnings'].append('Part of the amount is unclear. Enter the amount you heard.')
        if draft['amount_minor'] and unclear(parts[draft['_position']]):
            draft['amount_minor'], draft['needs_review'] = 0, True
            draft['warnings'].append('Part of the amount is unclear. Enter the amount you heard.')
        del draft['_position']
    return drafts[:MAX_ENTRIES], dropped, method


# "সালমা ৮০০ টাকা বাকিতে নিয়েছে, ১ জানুয়ারি দিবে": no money moved, so it is not a payment, but the shop is owed.
WILL_PAY = re.compile(r'(?:দিবে|দেবে|দিবেন|দেবেন|দিয়ে দিবে|শোধ করবে|dibe|debe|diben|will pay|pays)(?![\w\u0980-\u09ff])', re.I)
ON_CREDIT = re.compile(r'বাকি|(?<!\w)(?:baki|bakite|on credit|owes)(?!\w)', re.I)


def customer_dues(transcript, today, digits):
    """What customers still owe according to the note, for the owner to add on the Customers page. Nothing here is a cash record."""
    parts, dues = _note_parts(transcript), []
    for i, part in enumerate(parts):
        text, one, amounts = _norm(part), read_note(part), _payment_amounts(part)
        rest = i > 0 and bool(REST_OWED.match(part)) and intent(parts[i - 1]) == 'income'
        owed = one and one[0] == 'owed' or rest or intent(part) == 'planned' and bool(
            TOOK_ON_CREDIT.search(text) or ON_CREDIT.search(text) and WILL_PAY.search(text))
        if not owed or len(amounts) > 1 or not amounts and not MONEY_WORDS & set(_flat(part).split()) or len(dues) >= MAX_ENTRIES:
            continue
        source = parts[i - 1] if rest else part
        name = _customer(source) or _party(source)
        after = _norm(parts[i + 1]) if i + 1 < len(parts) and not _payment_amounts(parts[i + 1]) and WILL_PAY.search(_norm(parts[i + 1])) else ''
        due = due_day(text, today) or (due_day(after, today) if after else None) or today + timedelta(days=(one and one[2]) or 7)
        dues.append(dict(name=name, amount_minor=int(round(next(iter(amounts), 0) * 10 ** digits)), due_on=due.isoformat(), evidence=part))
    return dues


def _customer(part):
    """The first words of "করিম ভাই ৮০০ টাকা বাকিতে নিছে", up to the amount or "from me"."""
    name = []
    for word in re.findall(r'[^\s,;।]+', unicodedata.normalize('NFC', part))[:4]:
        plain = _norm(word)
        if plain in DAY_WORDS or plain in JOINS and not name:
            continue
        if plain in _NOT_A_NAME or plain[0].isdigit() or plain in _SMALL or plain in _HUNDREDS or plain in FRACTIONS or plain in HALF_MORE or ON_CREDIT.search(plain):
            break
        name.append(word)
    else:
        plain = ''
    if name and plain in ('কাছে', 'kache', 'kachhe'):  # "করিমের কাছে ৮০০ টাকা পাব": the customer is করিম
        name[-1] = re.sub(r'(?<=.{2})(?:[য\u09df]\u09bc?ের|ের|(?<=[\u09be-\u09cc])র|(?<=[a-z]{3})er|(?<=[a-z]{2}a)r)$', '', name[-1], flags=re.I)
    return ' '.join(name)[:60]


# ---------- speech to text ----------
WHISPER_MODELS = ('whisper-large-v3', 'whisper-large-v3-turbo')
TRANSCRIPTION_BUDGET_SECONDS = 52
SPEECH_PROMPTS = {
    'bn': ('বাংলা বা বাংলিশে একজন দোকানির কথার হুবহু প্রতিলিপি। টাকার অঙ্ক, নাম, তারিখ, বিরতি, ধার চেয়েছিল, '
           'দিতে পেরেছি, দেয় নাই, হাতে আছে, ভাড়া, খরচ, বিকাশ, নগদ, bKash, taka, hajar।'),
    'en': 'Verbatim small-business voice note. Keep names, amounts, dates, corrections and negatives as spoken.',
}


def _vocabulary(db, business, language):
    """Give the transcriber a few relevant vendor spellings in addition to its language prompt."""
    names = set()
    try:
        ds = sec.original_dataset(db, business)
        names |= {i.vendor_id.replace('-', ' ') for i in ds.invoices[-60:]}
    except Exception:  # noqa: BLE001 - a hint only
        pass
    return SPEECH_PROMPTS[language] + ' ' + ', '.join(sorted(names)[:12])[:160]


def _speech_timeout(deadline, per_attempt=14):
    remaining = min(per_attempt, deadline - time.monotonic())
    if remaining < 1:
        return None
    return httpx.Timeout(remaining, connect=min(4, remaining), write=min(4, remaining))


def _uncertain_whisper(segments):
    """Use each segment's reported confidence without rewriting or discarding any words."""
    if not isinstance(segments, list):
        return False
    for segment in segments:
        if not isinstance(segment, dict) or not str(segment.get('text') or '').strip():
            continue
        if any(isinstance(segment.get(key), (float, int)) and check(segment[key]) for key, check in (
            ('avg_logprob', lambda value: value < -1.4),
            ('compression_ratio', lambda value: value > 2.8),
        )):
            return True
    return False


def whisper(audio, mime, language, hint, deadline, models=WHISPER_MODELS):
    from api.app.market import groq_key
    key = groq_key()
    if not key:
        return None, 'groq: no key', False
    reasons = []
    extensions = {'audio/webm': 'webm', 'audio/ogg': 'ogg', 'audio/mp4': 'mp4',
                  'audio/mpeg': 'mp3', 'audio/wav': 'wav', 'audio/x-m4a': 'm4a', 'audio/aac': 'aac'}
    extension = extensions[mime.split(';')[0]]
    for model in models:
        timeout = _speech_timeout(deadline, 24 if model == WHISPER_MODELS[0] else 14)
        if timeout is None:
            break
        try:
            form = {'model': model, 'language': language, 'temperature': '0',
                    'response_format': 'json' if model == WHISPER_MODELS[1] else 'verbose_json'}
            if hint:
                form['prompt'] = hint
            with httpx.Client(transport=TRANSPORT, trust_env=False, follow_redirects=False, timeout=timeout) as client:
                response = client.post('https://api.groq.com/openai/v1/audio/transcriptions',
                                       headers={'Authorization': 'Bearer ' + key},
                                       data=form,
                                       files={'file': (f'note.{extension}', audio, mime)})
            if response.status_code == 200:
                body = response.json()
                text = str(body.get('text') or '').strip()
                if text:
                    return text, model, _uncertain_whisper(body.get('segments'))
            reasons.append(f'{model} {response.status_code}')
        except (httpx.HTTPError, ValueError, AttributeError) as error:
            reasons.append(f'{model} {type(error).__name__}')
    return None, '; '.join(reasons), False


def _gemini_speech_key():
    direct = os.getenv('CAPZORYX_CHAT_GEMINI_KEY', '').strip()
    if direct:
        return direct
    try:
        endpoint = urlsplit(os.getenv('SAFELEDGER_LLM_BASE_URL', ''))
    except ValueError:
        return ''
    if endpoint.scheme == 'https' and endpoint.hostname == 'generativelanguage.googleapis.com':
        return os.getenv('SAFELEDGER_LLM_API_KEY', '').strip()
    return ''


# Checked against Google's model pages on 26 December 2026. The first two are made for speech and know Bangla (bn-BD).
GEMINI_SPEECH_MODELS = ('gemini-transcribe-1', 'gemini-3.5-transcribe')
GEMINI_LISTENERS = ('gemini-3.5-flash-lite', 'gemini-3.6-flash')
_speech_rest = {}  # model -> when to try it again; a retired model or a used-up quota must not cost the owner time on every note


def _gemini_words(hint):
    """Shop words and vendor names that help the model spell what it hears."""
    words = [w for w in re.split(r'[,\s।]+', hint) if len(w) > 2]
    return list(dict.fromkeys(words + ['টাকা', 'হাজার', 'লাখ', 'পাঁচশ', 'দেড়শ', 'আড়াইশ', 'সাড়ে', 'বাকি', 'মাল', 'এসেছে', 'দিলাম', 'পেলাম', 'কারেন্ট বিল', 'ডিসেম্বর']))[:80]


def gemini_speech(audio, mime, language, hint, deadline):
    """Google's speech-to-text model: one request, words as spoken."""
    key, reasons = _gemini_speech_key(), []
    if not key:
        return None, 'gemini: no key'
    mime = mime.split(';')[0].replace('audio/x-m4a', 'audio/m4a')
    for model in GEMINI_SPEECH_MODELS:
        timeout = _speech_timeout(deadline, per_attempt=18)
        if timeout is None:
            break
        if _speech_rest.get(model, 0) > time.monotonic():
            continue
        body = {'model': model, 'input': [{'type': 'audio', 'data': base64.b64encode(audio).decode(), 'mime_type': mime}],
                'generation_config': {'transcription_config': {'language_codes': ['bn-BD', 'en-US'] if language == 'bn' else ['en-US'],
                                                               'custom_vocabulary': _gemini_words(hint)}}}
        try:
            with httpx.Client(transport=TRANSPORT, trust_env=False, follow_redirects=False, timeout=timeout) as client:
                response = client.post('https://generativelanguage.googleapis.com/v1beta/interactions', headers={'x-goog-api-key': key}, json=body)
            if response.status_code == 200:
                data = response.json()
                text = data.get('output_text') or ' '.join(
                    part.get('text', '') for step in data.get('steps', []) if step.get('type', 'model_output') == 'model_output'
                    for part in step.get('content', []) if isinstance(part, dict))
                if text.strip():
                    return text.strip(), model
            reasons.append(f'{model} {response.status_code}')
            if response.status_code in (400, 403, 404, 429):
                _speech_rest[model] = time.monotonic() + 600
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as error:
            reasons.append(f'{model} {type(error).__name__}')
    return None, '; '.join(reasons)


def gemini_transcript(audio, mime, language, hint, deadline):
    key = _gemini_speech_key()
    if not key:
        return None, 'gemini: no key'
    text, why = gemini_speech(audio, mime, language, hint, deadline)
    if text:
        return text, why
    ask = ('Transcribe this voice note exactly as spoken, in the language spoken ('
           + ('Bangla, write Bangla words in Bangla script' if language == 'bn' else 'English') +
           '). Preserve names, amounts, negations, requests, cash balances and every self-correction in spoken order. '
           'Use punctuation at natural pauses. Never add, translate or summarise anything. Write [unclear] for an unreadable word. '
           'Words that may appear: ' + hint)
    body = {'contents': [{'parts': [{'inline_data': {'mime_type': mime.split(';')[0], 'data': base64.b64encode(audio).decode()}},
                                    {'text': ask}]}], 'generationConfig': {'temperature': 0}}
    reasons = [why] if why else []
    for model in GEMINI_LISTENERS:
        timeout = _speech_timeout(deadline, per_attempt=12)
        if timeout is None:
            break
        if _speech_rest.get(model, 0) > time.monotonic():
            continue
        try:
            with httpx.Client(transport=TRANSPORT, trust_env=False, follow_redirects=False, timeout=timeout) as client:
                response = client.post(f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent',
                                       headers={'x-goog-api-key': key}, json=body)
            if response.status_code == 200:
                parts = response.json()['candidates'][0]['content']['parts']
                text = ''.join(p.get('text', '') for p in parts).strip()
                if text:
                    return text, model
            reasons.append(f'{model} {response.status_code}')
            if response.status_code in (400, 403, 404, 429):
                _speech_rest[model] = time.monotonic() + 600
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError, AttributeError) as error:
            reasons.append(f'{model} {type(error).__name__}')
    log.warning('voice note: gemini unavailable (%s)', '; '.join(reasons))  # model names and status codes only
    return None, '; '.join(reasons)


def hf_transcript(audio, mime, language, hint, deadline):
    """Whisper large-v3 on Hugging Face's free inference, with the HF token Render already has."""
    key = (os.getenv('CAPZORYX_HISAB_HF_TOKEN') or os.getenv('HF_TOKEN') or '').strip()
    if not key:
        return None, 'hf: no key'
    timeout = _speech_timeout(deadline)
    if timeout is None:
        return None, 'hf: transcription budget exhausted'
    try:
        with httpx.Client(transport=TRANSPORT, trust_env=False, follow_redirects=False, timeout=timeout) as client:
            response = client.post('https://router.huggingface.co/hf-inference/models/openai/whisper-large-v3',
                                   headers={'Authorization': 'Bearer ' + key, 'Content-Type': mime.split(';')[0]}, content=audio)
        if response.status_code == 200:
            text = str(response.json().get('text') or '').strip()
            if text:
                return text, 'hf-whisper-large-v3'
        return None, f'hf {response.status_code}'
    except (httpx.HTTPError, ValueError, AttributeError) as error:
        return None, f'hf {type(error).__name__}'


def transcribe(audio, mime, language, hint, alternate=False):
    deadline = time.monotonic() + TRANSCRIPTION_BUDGET_SECONDS
    args = (audio, mime, language, hint, deadline)
    if alternate:
        text, model = gemini_transcript(*args)
        if text:
            return text, model
        text, model, _ = whisper(audio, mime, language, '', deadline, models=WHISPER_MODELS[::-1])
        if text:
            return text, model
        return hf_transcript(*args)
    text, model, uncertain = whisper(*args)
    if text and not uncertain:
        return text, model
    if not text:
        log.warning('voice note: whisper unavailable (%s)', model)
    backup, backup_model = gemini_transcript(*args)
    if backup:
        return backup, backup_model
    backup, backup_model = hf_transcript(*args)
    if backup:
        return backup, backup_model
    return (text, model) if text else (None, None)


def _speech_financial_signature(text, currency, today):
    if len(text) > MAX_TRANSCRIPT:
        return None
    digits = CURRENCIES[currency]['digits']
    drafts, dropped, _ = split_note(text, today, currency, digits, use_ai=False, source='speech')
    if (not drafts or any(not draft['amount_minor'] or intent(draft['evidence']) not in ('expense', 'income', 'bill')
                          for draft in drafts)
            or any(item['reason'] in ('AMOUNT_NOT_SAID', 'AMBIGUOUS_AMOUNT', 'TOO_MANY_ENTRIES') for item in dropped)):
        return None
    return [(draft['entry_type'], draft['amount_minor'], draft['effective_on']) for draft in drafts]


COMPARE_WAIT_SECONDS = 10


def confirmed_amounts(text, others, currency, today):
    """The payments in the chosen transcript that a second model heard too, as [type, amount]. Those need no second listen."""
    digits = CURRENCIES[currency]['digits']

    def heard(note):
        return [(d['entry_type'], d['amount_minor']) for d in split_note(note, today, currency, digits, use_ai=False, source='speech')[0] if d['amount_minor']]
    second = [pair for other in others for pair in set(heard(other[:MAX_TRANSCRIPT]))]
    return [list(pair) for pair in dict.fromkeys(heard(text[:MAX_TRANSCRIPT])) if pair in second]


def compare_transcriptions(audio, mime, language, hint, currency, today):
    """Run independent transcribers, then compare the grounded cash movements in their answers."""
    deadline = time.monotonic() + TRANSCRIPTION_BUDGET_SECONDS
    args = (audio, mime, language, hint, deadline)
    pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix='voice-compare')
    try:
        primary = pool.submit(whisper, *args, models=WHISPER_MODELS[:1])
        second = pool.submit(whisper, audio, mime, language, '', deadline, models=WHISPER_MODELS[1:])
        gemini = pool.submit(gemini_transcript, *args) if _gemini_speech_key() else None
        main_text, main_model, _ = primary.result()
        second_text, second_model, _ = second.result()
        # The owner is waiting: once Whisper has answered, Google's model gets a few seconds more and no longer.
        try:
            gemini_text, gemini_model = gemini.result(timeout=COMPARE_WAIT_SECONDS if main_text else None) if gemini else (None, None)
        except FutureTimeout:
            log.warning('voice note: gemini was too slow for the comparison')
            gemini_text, gemini_model = None, None
    finally:
        pool.shutdown(wait=False)
    # Google's model spells Bangla numbers better than Whisper does, so it goes first when it answered.
    order = ((gemini_text, gemini_model), (main_text, main_model), (second_text, second_model)) if language == 'bn' else (
        (main_text, main_model), (gemini_text, gemini_model), (second_text, second_model))
    candidates = [(mend(text), model) for text, model in order if text]
    if not candidates:
        text, model = hf_transcript(*args)
        return text and mend(text), model, [], 'single'
    signatures = [_speech_financial_signature(candidate, currency, today) for candidate, _ in candidates]
    votes = [0 if signature is None else signatures.count(signature) for signature in signatures]
    best = votes.index(max(votes)) if max(votes) > 1 else 0  # two models that heard the same money outvote the third
    text, model = candidates[best]
    alternatives = [{'transcript': other[:MAX_TRANSCRIPT], 'model': provider}
                    for i, (other, provider) in enumerate(candidates) if i != best]
    if not alternatives:
        return text, model, alternatives, 'single'
    return text, model, alternatives, 'agree' if votes[best] > 1 else 'review'


def speech_available():
    from api.app.market import groq_key
    return bool(groq_key() or _gemini_speech_key() or os.getenv('CAPZORYX_HISAB_HF_TOKEN') or os.getenv('HF_TOKEN'))


# ---------- routes ----------
class VoiceNote(Contract):
    audio_b64: str = Field(min_length=100, max_length=MAX_AUDIO_BYTES * 4 // 3 + 8)
    mime: str = Field(pattern=r'^audio/(webm|ogg|mp4|mpeg|wav|x-m4a|aac)(;codecs=[a-z0-9.]+)?$')
    language: str = Field(pattern=r'^(bn|en)$')
    consent: StrictBool
    mode: Literal['primary', 'alternate', 'compare'] = 'primary'


class NoteText(Contract):
    transcript: str = Field(min_length=2, max_length=MAX_TRANSCRIPT)
    week_start: date | None = None  # the first day of the week the note describes, when the owner chose one
    consent: StrictBool = False  # may the note go to an AI service to be split (otherwise rules only)
    source: Literal['typed', 'speech'] = 'typed'


def _owner_or_bookkeeper(actor):
    if actor.role not in ('owner', 'bookkeeper'):
        sec.fail(403, 'RECORDKEEPER_REQUIRED')


def _cloud_allowed(db, actor):
    from api.app.assist import owner_allows_cloud
    return owner_allows_cloud(db, actor.business_id)


@router.get('/voice-note')
def voice_note_status(actor=Depends(principal), db=Depends(db_connection)):
    return dict(speech=speech_available(), cloud_allowed=_cloud_allowed(db, actor), max_seconds=180, simulation_only=True)


@router.post('/voice-note')
def voice_note(body: VoiceNote, actor=Depends(principal), db=Depends(db_connection)):
    """Audio to text. The audio goes to the speech service and is not stored anywhere by Capzoryx."""
    _owner_or_bookkeeper(actor)
    if not body.consent or not _cloud_allowed(db, actor):
        sec.fail(403, 'VOICE_CONSENT_REQUIRED')
    budget = [('voice-note:' + actor.user_id, 6), ('voice-note-all', 30)]
    if body.mode == 'compare':
        budget.extend([('voice-compare:' + actor.user_id, 4), ('voice-compare-all', 16)])
    sec.budgets(db, budget)
    try:
        audio = base64.b64decode(body.audio_b64, validate=True)
    except (ValueError, binascii.Error):
        sec.fail(422, 'INVALID_VOICE_AUDIO')
    if not 1000 <= len(audio) <= MAX_AUDIO_BYTES:
        sec.fail(422, 'INVALID_VOICE_DURATION')
    with sec.transaction(db):
        hint = _vocabulary(db, actor.business_id, body.language)
        currency = sec.original_dataset(db, actor.business_id).currency if body.mode == 'compare' else None
    alternatives, agreement, confirmed = [], 'single', []
    if currency is None:
        text, model = transcribe(audio, body.mime, body.language, hint, alternate=body.mode == 'alternate')
        text = text and mend(text)
    else:
        text, model, alternatives, agreement = compare_transcriptions(
            audio, body.mime, body.language, hint, currency, today_bd()
        )
        if text and alternatives:
            confirmed = confirmed_amounts(text, [other['transcript'] for other in alternatives], currency, today_bd())
    if not text:
        sec.fail(503, 'SPEECH_SERVICE_BUSY')
    return dict(transcript=text[:MAX_TRANSCRIPT], engine='whisper' if 'whisper' in model else 'gemini',
                model=model, truncated=len(text) > MAX_TRANSCRIPT, alternatives=alternatives,
                agreement=agreement, confirmed=confirmed, simulation_only=True)


@router.post('/batch-drafts')
def batch_drafts(body: NoteText, actor=Depends(principal), db=Depends(db_connection)):
    """One checked draft per entry in the note. Nothing is saved here."""
    _owner_or_bookkeeper(actor)
    sec.budgets(db, [('batch-drafts:' + actor.user_id, 10)])
    with sec.transaction(db):
        ds = sec.original_dataset(db, actor.business_id)
        cloud = body.consent and _cloud_allowed(db, actor)
    digits = CURRENCIES[ds.currency]['digits']
    today = today_bd()
    week = body.week_start if body.week_start and today - timedelta(days=60) <= body.week_start <= today else None
    note = mend(body.transcript.strip()) if body.source == 'speech' else body.transcript.strip()
    drafts, dropped, method = split_note(note, today, ds.currency, digits, use_ai=cloud, week_start=week, source=body.source)
    return dict(drafts=drafts, dropped=dropped, method=method, dues=customer_dues(note, today, digits), simulation_only=True)
