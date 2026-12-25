"""Reads one short payment note ("5 lakh 3 hajar taka dilam Rofiq ke") into an amount and a direction.

It answers only when the sentence holds one payment and says clearly which way the money went; otherwise it returns None and
the caller's own checks decide. The word lists and patterns below are the single source: scripts/build_note_rules.py writes
them to web/src/noteRules.json, so the browser reads notes the same way offline.
"""
import re
import unicodedata
from functools import lru_cache

DIGITS = str.maketrans('০১২৩৪৫৬৭৮৯', '0123456789')


def _table(text):
    """"1 ek ak|2 dui" -> {'ek': 1, 'ak': 1, 'dui': 2}"""
    out = {}
    for group in unicodedata.normalize('NFC', text).split('|'):
        value, *words = group.split()
        out.update({word: float(value) if '.' in value else int(value) for word in words})
    return out


SMALL = _table(
    '1 এক one ek ak|2 দুই দু two dui du duii|3 তিন three tin teen|4 চার four char|5 পাঁচ five panch pach paach|6 ছয় six choy chhoy soy|'
    '7 সাত seven saat sat|8 আট eight aat aath at|9 নয় nine noy nou|10 দশ ten dosh dos|11 এগারো eleven egaro|12 বারো twelve baro|13 তেরো thirteen tero|'
    '14 চৌদ্দ fourteen choddo|15 পনেরো পনের fifteen ponero|16 ষোলো sixteen sholo|17 সতেরো seventeen shotero|18 আঠারো eighteen atharo|19 উনিশ nineteen unish|'
    '20 বিশ কুড়ি twenty bish bis kuri|21 একুশ ekush|22 বাইশ baish|23 তেইশ teish|24 চব্বিশ chobbish|25 পঁচিশ পচিশ pochish pochis|26 ছাব্বিশ chabbish|27 সাতাশ satash|28 আটাশ আঠাশ আঠাইশ আটাইশ atash athash|29 ঊনত্রিশ উনত্রিশ|'
    '30 ত্রিশ তিরিশ thirty tirish tiris trish|31 একত্রিশ|32 বত্রিশ|33 তেত্রিশ|34 চৌত্রিশ|35 পঁয়ত্রিশ poytrish|36 ছত্রিশ|37 সাঁইত্রিশ|38 আটত্রিশ|39 ঊনচল্লিশ|'
    '40 চল্লিশ forty chollish cholish|41 একচল্লিশ|42 বিয়াল্লিশ|43 তেতাল্লিশ|44 চুয়াল্লিশ|45 পঁয়তাল্লিশ poytallish|46 ছেচল্লিশ|47 সাতচল্লিশ|48 আটচল্লিশ|49 ঊনপঞ্চাশ|'
    '50 পঞ্চাশ fifty ponchash ponchas|51 একান্ন|52 বাহান্ন|53 তিপ্পান্ন|54 চুয়ান্ন|55 পঞ্চান্ন|56 ছাপ্পান্ন|57 সাতান্ন|58 আটান্ন|59 ঊনষাট|60 ষাট sixty shaat shat|'
    '65 পঁয়ষট্টি|70 সত্তর seventy sottor|75 পঁচাত্তর pochattor|80 আশি eighty ashi|85 পঁচাশি|90 নব্বই ninety nobboi|95 পঁচানব্বই|99 নিরানব্বই')
HUNDREDS = _table(
    '100 একশ একশো eksho|150 দেড়শ দেড়শো dersho|200 দুইশ দুইশো দুশ দুশো duisho dusho|250 আড়াইশ আড়াইশো araisho|300 তিনশ তিনশো tinsho|400 চারশ চারশো charsho|'
    '500 পাঁচশ পাঁচশো panchsho pachsho|600 ছয়শ ছয়শো ছশো choysho|700 সাতশ সাতশো satsho|800 আটশ আটশো atsho|900 নয়শ নয়শো noysho')
# "আঠারোশ" is 1,800: people count in hundreds up to 9,900. "বার" alone also means "times", so it is a number only in "বারশ".
_SHORT = {'এগার': 11, 'তের': 13, 'ষোল': 16, 'সতের': 17, 'আঠার': 18}
SMALL.update(_SHORT)
for _word, _value in {**SMALL, 'বার': 12, 'পনের': 15, 'egar': 11, 'bar': 12, 'ter': 13, 'poner': 15, 'shoter': 17, 'athar': 18}.items():
    if _value > 10 and _value % 10:
        for _end in ('sho', 'show', 'shoto') if _word.isascii() else ('শ', 'শো', 'শত'):
            HUNDREDS.setdefault(_word + _end, _value * 100)
SCALES = _table('100 hundred শ শো শত sho shoto|1000 thousand হাজার hajar hazar hajr hazr k|100000 lakh lakhs lac lacs lak লাখ লক্ষ|'
                '1000000 million m|10000000 crore crores কোটি koti')
FRACTIONS = _table('1.5 দেড় der|2.5 আড়াই arai adai')
HALF = _table('0.5 সাড়ে sare share|-0.25 পৌনে poune pouno|0.25 সোয়া soya shoya sowa showa')  # "poune dui lakh" is 1.75 lakh
MONEY = 'taka tk tka bdt টাকা টাকার takar'.split()
# Short words with another meaning ("at", "sat", "baro"): numbers only next to a scale, another number word or "taka".
DAYS = 'din diner দিন দিনের day days'.split()
COUNTS = ('ta ti টা টি খানা piece pieces pcs pc পিস piss kg kgs kilo keji কেজি কিলো gram গ্রাম litre litres liter লিটার dozen ডজন '
          'meter meters metre গজ goj bosta বস্তা packet packets প্যাকেট jon জন box boxes').split()

# The sentence as the patterns see it: lower case, no punctuation, one space around every word, "#" for an amount of money,
# "@" for a count of things and "^" for a number of days, for example " 60 ta khata kinlam 85 taka kore " -> " @ khata kinlam # kore ".
EACH = r' (?:each|apiece|per piece|kore|করে|dore|দরে|protita|প্রতিটা) '
TOTAL = r' (?:mot|মোট|total|total of|in total) # '
FIXED = (r' # (?:\S+ ){0,2}(?:thuri|থুড়ি|bhul bolsi|vul bolsi|bhul bolchi|ভুল বলছি|ভুল বলেছি|i mean|no wait|no|sorry|correction|mane|মানে|na na|না না|no no) #'
         r'|# (?:na|না) #')
RULES = [
    # No money moved, or the sentence asks for something.
    ('skip', r' (?:nai|নাই|নি|don t|didn t|did not|never|not paid|dey na|dei na|pai na|deini|dini|paini|hoini|দেয়নি|দেইনি|দিইনি|দিনি|পাইনি|পায়নি|হয়নি|koto|কত|how|what|who|should|'
             r'cheyechilo|cheyeche|cheyechen|chaise|chaiche|chacche|chaitese|চেয়েছিল|চেয়েছে|চেয়েছেন|চাইছিল|চাইছে|চাইসে|চাচ্ছে|asked|wanted|borrow|return|ferot|ফেরত|dhar|ধার|কি|ki|if|jodi|যদি|advance) '),
    ('skip', r' (?:dilam|disi|dichi|dise|dilo|pailam|pelam|paisi|korlam|kinlam|দিলাম|দিসি|দিছি|দিয়েছি|দিসে|দিল|পেলাম|পাইলাম|পাইসি|কিনলাম|করলাম) (?:na|না) '),
    # The owner's own money put into the shop: "ঘর থেকে ৫০০০ টাকা আইনা দোকানে দিলাম".
    ('in', r' (?:ghor|bari|basha|ঘর|বাড়ি|বাসা) (?:theke|thke|থেকে) .*(?:dokane|cashe|দোকানে|ক্যাশে) (?:dilam|rakhlam|anlam|দিলাম|রাখলাম|আনলাম) '),
    # Someone gave the owner money; "Karim gave me 500" must be read before "gave ... 500".
    ('owed', r' promised to pay '),
    ('in', r' (?:gave|paid|sent|handed|gives|pays|given|returned) (?:it )?(?:to )?(?:me|us) | # to (?:me|us) | paid back | (?:old due) | (?:bakir|baki|বাকি) (?:theke|theka|thke|থেকে) .*(?:dilo|dise|diyeche|দিলো|দিল|দিয়েছে|দিসে|পেলাম|pelam|pailam) '
           r'| (?:baki|বাকি) # peye | (?:pay|paid) of '),
    # Money put in a bank is still the owner's.
    ('skip', r' (?:joma|জমা) (?:dilam|disi|dichi|দিলাম|দিসি|দিছি|দিয়েছি) '),
    # The owner owes it.
    ('due', r' (?:bakite|baki te|বাকিতে|বাকি তে) (?:\S+ ){0,4}(?:nilam|kinlam|নিলাম|কিনলাম|আনলাম|anlam|নিছি|nisi) '),
    ('due', r' (?:amar kache|আমার কাছে) .*(?:pabe|পাবে) | (?:baki|বাকি) (?:nilam|নিলাম|nisi|নিছি|niyechi|নিয়েছি) | (?:i owe) | from me in \^ '
            r'| (?:i )?(?:pay|paying) (?:after|in|within) \^ | (?:taka|tk|tka|টাকা) (?:dibo|দিব|দিবো|দেব|দেবো) \^ | \^ (?:pore|পরে) .*(?:dite hobe|দিতে হবে|dibo|দিব|দিবো|দেব) '),
    # A customer owes it: expected money, not money received.
    ('owed', r' (?:pabo|পাবো|পাব) | (?:baki|বাকি) (?:nilo|নিলো|নিল|nise|নিছে|niyeche|নিয়েছে) | (?:owes) (?:me|us) | pays in \^ '
             r'| (?:niye gese|niye geche|নিয়ে গেছে|নিয়ে গেল) .*(?:dibe|দিবে|দেবে|debe) | (?:bakite|baki te|বাকিতে) | \^ (?:pore|পরে) (?:taka |tk |tka |টাকা )?(?:dibe|দিবে|দেবে|debe) '),
    ('skip', r' (?:dibo|debo|dibe|debe|diben|pabe|dite hobe|korbo|kinbo|দিব|দিবো|দেব|দেবো|দিবে|দেবে|পাবে|দিতে হবে|কিনব|করব|will|going to|need to|have to|must|plan|agami|আগামী|next|baki|বাকি|due in|unpaid|owe) '),
    # Out, where the words would otherwise look like money in.
    ('out', r' # (?:diye|দিয়ে) (?!gelo|gese|geche|গেল|গেছে)| (?:amar|আমার) (?:theke|থেকে|thke|theka) | (?:shodh|শোধ|পরিশোধ|mitalam|মিটালাম) | (?:paid|gave|sent|handed|bkashed) \S+(?: \S+){0,3} # '
            r'| (?:paid|handed|given|sent|gave) (?:off|to) | # (?:went|given|handed|paid|sent) (?:to|out) | gone on | (?:money out) | had to pay | (?:bkash|বিকাশ|nagad|নগদ) (?:korlam|করলাম|korsi|করছি|করেছি) | (?:pathalam|পাঠালাম|pathaisi|পাঠাইছি) '
            r'| (?:re|ke|রে|কে) (?:\S+ ){0,3}(?:dilam|দিলাম|disi|dilm|দিসি|দিছি|দিয়েছি|diyechi|ashlam|আসলাম) '),
    # In.
    ('in', r' (?:received|recieved|recvd|got|collected|collection|earned|income|deposited) | (?:came in|money in|at the till) '
           r'| (?:pailam|pelam|paisi|paichi|peyechi|peyesi|পেলাম|পাইলাম|পাইসি|পাইছি|পেয়েছি) | (?:joma|জমা) | (?:bikri|bikry|becha|bechlam|bechakena|bechsi|sell|sale|sales|sold|বিক্রি|বেচা|বেচাকেনা|বেচলাম) '
           r'| (?:hate|haate|হাতে) (?:# )?(?:ashlo|aslo|elo|এলো|আসলো|আসল|এসেছে) | # (?:ashche|asche|aschhe|eseche|এসেছে|আসছে) | (?:dokane|দোকানে) (?:uthlo|উঠলো|উঠল) | (?:er|এর|r) (?:taka|tk|tka|টাকা) (?:ashche|asche|aschhe|eseche|এসেছে|আসছে) '
           r'| (?:bkash|bikash|বিকাশ|nagad|নগদ) (?:korse|korche|koreche|করেছে|করছে|করসে) | (?:diye|diya|দিয়ে|দিয়া) (?:gelo|gese|geche|গেল|গেলো|গেছে) | customer .*paid | (?:aday|আদায়) | (?:bkash e|বিকাশে|nagad e|নগদে) # (?:pathiyeche|pathaise|পাঠিয়েছে|পাঠাইছে) '),
    ('in_unless_to', r' (?:dilo|dise|disey|dichhe|diyeche|দিলো|দিল|দিসে|দিছে|দিয়েছে|দিয়েছেন|dilen|দিলেন) '),
    ('they_gave', r'^ (?:(?:today|yesterday|ystrday|yday|just now|\^ ago|aj|gotokal) )?(?!(?:i|we|and|then|also|paid|gave|sent|rent|shop|bill|salary|staff|worker|transport|electricity|current|gas|water|'
                  r'internet|wifi|phone|tax|vat|loan|supplier|food|lunch|tea|snacks|delivery|packaging|stock|fuel|labour|cleaner|repairs|trade|generator|warehouse|cost|for) )(?:(?!i |we )\S+ ){1,4}(?:gave|paid|sent|handed over|returned) # '),
    ('out', r' (?:dilam|dilm|disi|dichi|diyechi|দিলাম|দিসি|দিছি|দিয়েছি|paid|pay|gave|spent|spend|cost|costs|bought|purchased|cleared|bkashed|handed|kinlam|kinsi|kinechi|কিনলাম|কিনেছি|কিনছি|kine|কিনে|'
            r'khoroch|khorch|kharoch|kharcha|expense|খরচ|gelo|গেল|gese|lagse|legeche|লাগছে|লেগেছে|rent|bhara|vara|ভাড়া|beton|বেতন|salary|wages|bill|বিল|nasta|নাস্তা|meramot|মেরামত|repairs|recharge|credit|রিচার্জ|'
            r'packet|প্যাকেট|packaging|internet|ইন্টারনেট|transport|license|licence|লাইসেন্স|electricity|snacks|labour|fuel|তেল|jharudar|ঝাড়ুদার|delivery|ডেলিভারি) '),
]
RULES = [(label, unicodedata.normalize('NFC', pattern)) for label, pattern in RULES]
EACH, TOTAL, FIXED = (unicodedata.normalize('NFC', pattern) for pattern in (EACH, TOTAL, FIXED))
COUNTED = unicodedata.normalize('NFC', r' (?:sold|bought|got|received|kinlam|kinsi|bechlam|কিনলাম|কিনেছি|বেচলাম) # (?!for |to |from |and |ar |আর |ও )\S+ (?:\S+ )?#')  # "sold 3 shirts 2400 taka"
WORDS = r'[0-9]+(?:,[0-9]+)*(?:\.[0-9]+)?|[a-zঀ-৿]+(?:\.[a-z]+)*'
NOT_AMOUNTS = r'(?:\+?88)?01[0-9]{9}|[0-9]{4}-[0-9]{2}-[0-9]{2}|[0-9]{1,2}[/.][0-9]{1,2}[/.][0-9]{2,4}'


def rules():
    """Everything the browser's copy of this reader needs."""
    return dict(small=SMALL, hundreds=HUNDREDS, scales=SCALES, fractions=FRACTIONS, half=HALF, money=MONEY, days=DAYS, counts=COUNTS,
                each=EACH, total=TOTAL, fixed=FIXED, counted=COUNTED, rules=RULES, words=WORDS, not_amounts=NOT_AMOUNTS)


def unclear(text):
    """True for "আঠার পঞ্চাশ টাকা": two numbers that cannot stand together, so part of the amount was misheard or left out."""
    words = re.findall(WORDS, unicodedata.normalize('NFC', text).translate(DIGITS).lower())
    return any(a in SMALL and b in SMALL and not (SMALL[a] >= 20 and SMALL[a] % 10 == 0 and SMALL[b] < 10)
               and (after in MONEY or after in SCALES or after in HUNDREDS) for a, b, after in zip(words, words[1:], words[2:]))


def _numbers(tokens):
    """The sentence as words and (value, has money words) pairs."""
    out, i = [], 0
    while i < len(tokens):
        total, current, fraction, half, start, scaled, digits = 0.0, 0.0, 0.0, 0.0, i, False, False
        last = None
        while i < len(tokens):
            word = tokens[i]
            if i > start and i + 1 < len(tokens) and tokens[i + 1] in DAYS and (word[0].isdigit() or word in SMALL):
                break  # "15 lakh 2 thousand 2 days ago"
            if word == 'at' and not (i + 1 < len(tokens) and (tokens[i + 1] in SCALES or tokens[i + 1] in MONEY)):
                break  # "at the till", not eight
            if word[0].isdigit():
                if last in ('digit', 'small'):
                    break
                current, digits, last = current + float(word.replace(',', '')), True, 'digit'
            elif word in SMALL:
                if last == 'digit' or last == 'small' and not (current >= 20 and current % 10 == 0 and SMALL[word] < 10):
                    break
                current, last = current + SMALL[word], 'small'
            elif word in HUNDREDS:
                if last in ('digit', 'small'):
                    break
                current, half, scaled, last = current + HUNDREDS[word] + half * 100, 0.0, True, 'hundred'
            elif word in FRACTIONS and last in (None, 'scale'):
                fraction, last = FRACTIONS[word], 'part'
            elif word in HALF and last in (None, 'scale'):
                half, last = HALF[word], 'part'
            elif word in SCALES and last not in (None, 'scale', 'hundred') or word in SCALES and last == 'hundred' and SCALES[word] > 100:
                base, scale = (fraction or current or (1 if half else 0)) + half, SCALES[word]
                if scale == 100:
                    current = base * 100
                else:
                    total, current = total + base * scale, 0.0
                fraction, half, scaled, last = 0.0, 0.0, True, 'scale'
            elif word == 'and' and last == 'scale' and i + 1 < len(tokens) and (tokens[i + 1][0].isdigit() or tokens[i + 1] in SMALL):
                pass
            else:
                break
            i += 1
        if i == start:
            out.append(tokens[i])
            i += 1
            continue
        money = i < len(tokens) and tokens[i] in MONEY or digits and start > 0 and tokens[start - 1] in MONEY
        value = round(total + current, 2)
        if not (digits or scaled or money or start + 1 < i) and not (i < len(tokens) and tokens[i] in DAYS + COUNTS):
            out.extend(tokens[start:i])  # "at", "sat", "one": an ordinary word here
        else:
            out.append((value, money or scaled))
    return out


@lru_cache(maxsize=4096)
def read(text):
    """(type, amount, days, sure) or None. The type is 'in', 'out', 'due' (the owner owes it) or 'owed' (a customer owes it).

    `sure` is False for "Rahim gave 500": most likely money in, and the owner should check it."""
    if not 4 <= len(text) <= 300 or '?' in text or unclear(text):
        return None
    plain = unicodedata.normalize('NFC', text).translate(DIGITS).lower()
    plain = re.sub(NOT_AMOUNTS, ' ', plain).replace('৳', ' taka ').replace('/-', ' taka ')
    items = _numbers(re.findall(WORDS, plain))
    said, amounts, counts, days, bare = [], [], [], None, []
    for i, item in enumerate(items):
        if isinstance(item, str):
            if item in DAYS and i and not isinstance(items[i - 1], str) or item in COUNTS and i and not isinstance(items[i - 1], str) and not items[i - 1][1]:
                continue  # already inside "^" or "@"
            if item in MONEY and said and said[-1] in ('er', 'এর', 'r'):
                said.append(item)  # "Karim er taka ashche 500": the word is part of the saying
                continue
            if item in MONEY and (i and not isinstance(items[i - 1], str) or i + 1 < len(items) and not isinstance(items[i + 1], str)):
                continue  # already inside "#"
            said.append(item)
            continue
        following = items[i + 1] if i + 1 < len(items) else ''
        if following in DAYS:
            days = int(item[0])
            said.append('^')
        elif following in COUNTS and not item[1]:
            counts.append(item[0])
            said.append('@')
        else:
            amounts.append(item)
            said.append('#')
    line = f" {' '.join(said)} "
    if re.search(EACH, line) and amounts:
        total = re.search(TOTAL, line)
        if total:
            amounts = [amounts[line[:total.end()].count('#') - 1]]
        else:
            if not counts and len(amounts) == 2 and not amounts[0][1]:
                counts, amounts = [amounts[0][0]], amounts[1:]
            if len(counts) != 1 or len(amounts) != 1 or counts[0] != int(counts[0]):
                return None
            amounts = [(round(counts[0] * amounts[0][0], 2), True)]
    else:
        fixed = re.search(FIXED, line)
        if fixed and len(amounts) == 2:
            amounts = amounts[1:]
            line = line[:fixed.start()] + ' # ' + line[fixed.end():]
        elif len(amounts) == 2 and not amounts[0][1] and amounts[0][0] < 100 <= amounts[1][0] and re.search(COUNTED, line):
            amounts = amounts[1:]
    if len(amounts) != 1 or amounts[0][0] <= 0:
        return None
    for label, pattern in RULES:
        if re.search(pattern, line):
            if label == 'skip':
                return None
            sure = label not in ('in_unless_to', 'they_gave')
            if label == 'in_unless_to':
                if re.search(r' (?:ke|re|কে|রে) ', line) or re.search(r' (?!আজকে |কালকে |গতকালকে )\S+(?:কে|রে) ', line):
                    return None
            return (label if sure else 'in'), amounts[0][0], days, sure
    return None
