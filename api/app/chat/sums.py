"""Questions that need more than one figure, or one the plain topics do not hold, worked out by code.

"If I pay both suppliers, what is left?", "sales today, yesterday and this month's costs", "how many sarees cover the rent?",
"what share of my dues is Karim's?". Before this module such a question was answered with the nearest single figure, which was
true but was not what the owner asked. Every reply here lists the figures it used, and a question it cannot work out is left
to the rest of the chat.
"""
import re
import sqlite3
from datetime import timedelta
from decimal import Decimal

from api.app.chat import links, owner, understand
from api.app.chat.understand import normalize, supplier_name

FIGURE = understand.FIGURE_QUESTION
IF = re.compile(r'\b(?:if|after|once|when|suppose|jodi|dile|pele|paile|korle|dey|dei|den|hole|deyar por|dewar por)\b|দেওয়ার পর|দেয়ার পর|দেয়ার পর|যদি|দিলে|পেলে|করলে|দেয়|দেয়|হলে|দেওয়ার পর', re.I)
LEFT = re.compile(r'\b(?:left|remain\w*|have in hand|be my cash|would i have|will i have|do i have left)\b|\b(?:koto|kto) (?:taka |tk )?(?:thak\w*|hobe|bach\w*|bake?)\b'
                  r'|\b(?:cash|taka|balance|hate)\b.{0,20}\b(?:koto|kto|how much)\b|কত (?:টাকা )?(?:থাক|হবে|বাঁচ)|\bhow much (?:cash|money)\b|\bcash (?:would|will) be\b', re.I)
EVERY = r'(?:\b(?:all|both|every\w*|each|sob|shob|sobar|shobar|sobai|shobai|shokol)\b|(?:^|\s)(?:সব|সকল|সবার|সবাই|সবগুলো)(?=\s|$))'
PAY_ALL = re.compile(EVERY + r'.{0,18}(?:\b(?:suppliers?|bills?|dena|payables?)\b|বিল|দেনা|সাপ্লায়ার|সাপ্লাইয়ার)', re.I)
GET_ALL = re.compile(EVERY + r'.{0,18}(?:\b(?:customers?|dues|paona|pawna|receivables?|baki)\b|পাওনা|বাকি|কাস্টমার)|\beveryone (?:pays|paid) me\b', re.I)
PAYING = re.compile(r'\b(?:pay\w*|paid|dile|dei|debo|dibo|diye|shodh|porishodh|dewar|deyar)\b|দেওয়ার|দেয়ার|দেয়ার|দিলে|দিয়ে|দিই|শোধ|দেব', re.I)
HALF = re.compile(r'\b(?:half|adhek|ordhek|ardhek|odhek)\b|অর্ধেক|আধেক', re.I)
PCT = re.compile(r'(\d{1,3})\s*(?:%|percent|shotangsho|শতাংশ|পারসেন্ট|ভাগ)', re.I)
SHARE = re.compile(r'\b(?:percent\w*|share|shotangsho|koto bhag|koto vag|fraction)\b|শতাংশ|কত ভাগ|পারসেন্ট|%', re.I)
WAGES = re.compile(r'\b(?:salar(?:y|ies)|wages?|beton|staff|workers?|kormochari\w*)\b|বেতন|স্যালারি|কর্মচারী|মজুরি', re.I)
ELECTRIC = re.compile(r'\b(?:electric\w*|bidyut\w*|biddut\w*|(?:current|karent|carent|kurrent|electricity) bills?)\b|বিদ্যুৎ|কারেন্ট', re.I)
POWER = re.compile(r'power|electric|desco|dpdc|bpdb|reb|বিদ্যুৎ', re.I)

# What a cost is called in the owner's words, and in the note they saved it with.
COSTS = tuple(re.compile(p, re.I) for p in (
    r'\b(?:rent\w*|bhara|vara|bharar|varar)\b|ভাড়া|ভাড়া',
    r'\b(?:electric\w*|bidyut\w*|biddut\w*|power|desco|dpdc)\b|বিদ্যুৎ|কারেন্ট',
    r'\b(?:tea|cha|snacks?|nasta|nashta)\b|(?<![ঀ-৿])চা(?![ঀ-৿])|নাস্তা|নাশতা',
    r'\b(?:transport\w*|courier|delivery|truck|van|gari)\b|পরিবহন|ডেলিভারি|কুরিয়ার|গাড়ি|গাড়ি',
    r'\b(?:internet|wifi|broadband)\b|ইন্টারনেট|ওয়াইফাই',
    r'\b(?:machines?|machinery)\b|মেশিন',
    r'\b(?:wages?|salar(?:y|ies)|beton)\b|বেতন|মজুরি|স্যালারি',
    r'\b(?:packaging|packing|packet|bags?)\b|প্যাকেট|প্যাকেজিং',
    r'\b(?:repairs?|meramot)\b|মেরামত',
    r'\b(?:fabric|cloth|kapor|kapod)\b|কাপড়|কাপড়'))
SPENDING = re.compile(r'\b(?:khoroch\w*|khorch\w*|spen[dt]\w*|did i pay|cost\w*|expens\w*|diyechi|diyesi|disi|dilam|paid|gelo|geche|bill koto)\b|খরচ|দিয়েছি|দিয়েছি|দিলাম|গেছে|গেল', re.I)
EXCEPT = re.compile(r'\b(?:bade|baade|chara|chhara|except|other than|apart from|besides|without)\b|বাদে|ছাড়া|ছাড়া', re.I)

PRODUCT = re.compile(r'\b(?:profit\w*|lav\w*|labh\w*|laabh|munafa|stock\w*|sell\w*|sold|bikri|bech\w*|price\w*|dam\w*|cost\w*|margin|break.?even|how many|koy ?ta|kota|koto|loss)\b'
                     r'|লাভ|মুনাফা|স্টক|বিক্রি|বেচ|দাম|কয়টা|কয়টা|কতগুলো|কত|লোকসান', re.I)
GAIN = re.compile(r'\b(?:profit\w*|lav\w*|labh\w*|laabh|munafa|margin|loss)\b|\b(?:koto|kto) thak\w*\b|লাভ|মুনাফা|লোকসান|কত (?:টাকা )?থাক', re.I)
STOCK = re.compile(r'\b(?:stock\w*|(?:how many|koy ?ta|kota|koto(?: ta| gula)?)\b.{0,30}\b(?:have|left|ache|ase|achhe|baki))\b|স্টক|(?:কয়টা|কয়টা|কতগুলো|কতটা).{0,20}(?:আছে|বাকি)', re.I)
COVER = re.compile(r'\b(?:cover|make up|meet|earn back|recover|tulte|uthate|othate|uthbe|uthate)\b|তুলতে|ওঠাতে|উঠাতে|উঠবে|উঠে', re.I)
MOVE = re.compile(r'(\d{1,2})\s*(?:%|percent|শতাংশ|পারসেন্ট)', re.I)
DOWN = re.compile(r'\b(?:kom\w*|cut|drop\w*|lower\w*|reduc\w*|discount|less|fall\w*|decreas\w*)\b|কম|ছাড়|ছাড়', re.I)
UP = re.compile(r'\b(?:bar\w*|rais\w*|increas\w*|higher|up)\b|বাড়|বাড়', re.I)

WRITE = re.compile(r'\b(?:write|draft|compose|likhe|likho|likhun|lekho|banao|baniye)\b|লিখ|লেখ|বানিয়ে|বানিয়ে', re.I)
MESSAGE = re.compile(r'\b(?:message|sms|msg|text|letter|reminder|whatsapp|chithi)\b|মেসেজ|বার্তা|চিঠি|এসএমএস|রিমাইন্ডার', re.I)
TELL = re.compile(r'\b(?:what (?:should|do|can) i (?:tell|say)|ki bolbo|ki bola uchit)\b|কী বলব|কি বলব', re.I)
THREAT = re.compile(r'\b(?:threat\w*|scare|bhoy|voy|dhomki|police)\b|ভয়|ভয়|হুমকি|পুলিশ', re.I)

SALES_MOVED = re.compile(r'\b(?:sales?|bikri|income|earnings?|revenue)\b.{0,25}\b(?:doubl\w*|tripl\w*|up|down|increas\w*|decreas\w*|fall\w*|fell|drop\w*|low\w*|less|kom\w*|beshi|bar\w*|berech\w*)\b'
                         r'|(?:বিক্রি|আয়|আয়).{0,20}(?:কম|বেশি|বেড়ে|বাড়|দ্বিগুণ)', re.I)
LOAN = re.compile(r'\b(?:loans?|rin)\b|ঋণ|লোন', re.I)
LOAN_LEFT = re.compile(r'\b(?:left|remain\w*|outstanding|still|baki|due|owe)\b|বাকি', re.I)
ENOUGH = re.compile(r'^\W*(?:eta|eita|is (?:it|that|this)|will (?:it|that)|এটা|এটুকু|এতে|ete)\b.{0,20}(?:enough|sufficient|jothesto|jotheshto|cholbe|যথেষ্ট|চলবে)', re.I)

NEXT_BILL = re.compile(r'\b(?:next|first|porer|nearest)\b.{0,12}\b(?:bill|payment)s?\b|\bbills?\b.{0,20}\b(?:next|first)\b|(?:পরের|প্রথম) বিল', re.I)
DEBTOR = re.compile(r'\b(?:which|what|kon)\b.{0,14}\bcustomers?\b.{0,20}\b(?:sink|hurt|ruin|kill|harm|depend)\b|\b(?:biggest|largest|top|sobcheye|shobcheye)\b.{0,20}\b(?:debtors?|customers?|paona|baki|dues?)\b|\bwho owes\b|সবচেয়ে বেশি (?:পাওনা|বাকি)', re.I)
PARTS = re.compile(r'\s*(?:[,;?।\n]|(?<![\w\u0980-\u09ff])(?:and|ar|aar|ebong|plus|also|আর|এবং|ও)(?![\w\u0980-\u09ff]))\s*', re.I)
NOT_A_LIST = re.compile(r"\b(?:why|keno|how (?:can|do|should|to)|kivabe|kibhabe|kemne|should i|difference|compare|tulona|versus|vs|loan|if|jodi|what if|explain|mane)\b"
                        r'|কেন|কীভাবে|কিভাবে|পার্থক্য|তুলনা|যদি|ঋণ|লোন|মানে', re.I)

EITHER = re.compile(r'\b(?:or|naki|na ?ki|more|beshi)\b|নাকি|বেশি', re.I)
MORE_THAN = re.compile(r'\b(?:than|cheye)\b|চেয়ে|চেয়ে', re.I)
MINUS = re.compile(r'\b(?:minus|less|left|difference|net|bad diye|bade|thake|thaklo)\b|বাদ দিয়ে|বাদ দিয়ে|থাকে|থাকল', re.I)
SELL_HOW_MANY = re.compile(r'\b(?:how many|koy ?ta|kota|koto ?ta|koyti)\b|কয়টা|কয়টা|কতগুলো|কতটা', re.I)
BEFORE = re.compile(r'\b(?:before|age|until|till)\b|আগে|পর্যন্ত', re.I)
CERTIFY = re.compile(r'\b(?:confirm|certify|attest|vouch|nishchit koro|likhe dao je)\b|নিশ্চিত করো|নিশ্চিত করুন|লিখে দাও যে', re.I)
RUNWAY = re.compile(r'\b(?:how many|how long|koto|koy)\b.{0,14}\b(?:days?|weeks?|months?|din|mash|mas)\b|কত (?:দিন|মাস)|কয় (?:দিন|মাস)', re.I)
MONTHLY = re.compile(r'\b(?:a|per|every|each|proti) (?:month|mash\w*)\b|\bmonthly\b|\bmashe\b|মাসে|প্রতি মাস', re.I)
RIGHT = re.compile(r"\b(?:right|correct|tai na|thik na|na ki|isn.t it|did(?:n.t)? (?:he|she|they))\W*\?|(?:তাই না|ঠিক না|ঠিক তো|নাকি)\W*\??\s*$", re.I)
PAID_CLAIM = re.compile(r'\b(?:already|is|was|has been) paid\b|\b(?:diye|shodh kore) (?:disi|diyechi|dilam|dise)\b|(?:দিয়ে|শোধ করে) (?:দিয়েছি|দিয়েছি)|শোধ হয়েছে', re.I)
STILL_TO_PAY = re.compile(r'\b(?:left|remain\w*|else|baki|ar koto|ar ki)\b|বাকি|আর কত|আর কী', re.I)
HAVE = re.compile(r'\b(?:i have|i.ve got|ache|ase|achhe)\b|\b(?:my|amar) (?:cash|balance) (?:is|holo|to)\b|আছে', re.I)
WHAT_THEN = re.compile(r'\b(?:ki hobe|what happens|what then)\b|কী হবে|কি হবে', re.I)
NEGATIVE = re.compile(r'\b(?:negative|minus|below zero)\b|ঋণাত্মক|মাইনাস', re.I)
NONE_LEFT = re.compile(r'\b(?:kono|no|any)\b.{0,16}\b(?:dena|bills?|dues?|debts?|paona|baki)\b|কোনো? (?:দেনা|বিল|পাওনা|বাকি)', re.I)
BUSINESS_NAME = re.compile(r"^\W*(?:amar |আমার )?([A-Za-z][\w&.']*(?: [\w&.']+){0,2} (?:brothers|bros|traders?|stores?|enterprises?|textiles?|fabrics?|fashion|house|agency|corporation|ltd|limited|company|mills?))(?:'s)?\s+(?:er |r |ke )?(?:\w+ )?(?:bill|taka|invoice|dena|paona|baki)\b", re.I)
NEW_AT = re.compile(r'(\d[\d,]*)\s*(?:taka|tk|৳|টাকা)?\s*(?:te|e|y|ay|তে|য়|য়|এ)?\s+(?:bech\w*|bikri\w*|sell\w*|dile|hole|বেচ[\u0980-\u09ff]*|বিক্রি|দিলে|হলে)|\bsell\b.{0,20}\b(?:at|for)\s+(?:BDT|৳|tk)?\s*(\d[\d,]*)', re.I)
PRICE_ASK = re.compile(r'\b(?:price|dam|dame|cost|lowest|minimum|break.?even|kini|kine)\b|দাম|খরচ|কিনি|কেনা দাম', re.I)
NEVER_PAYS = re.compile(r'\b(?:sink|hurt|ruin|kill|harm|depend)\b', re.I)
MONTH_BETTER = re.compile(r'\b(?:better|best|worse|bhalo|valo|kharap|compare|versus|vs|tulona|beshi)\b|ভালো|খারাপ|তুলনা|বেশি', re.I)
SELL_ALL = re.compile(r'\b(?:sell|sold|bikri|bech\w*)\b.{0,14}\b(?:all|them|it|everything|korle|korte)\b|\b(?:sob|shob|sobgulo|shobgulo)\b.{0,14}\b(?:bikri|bech\w*)\b|সব.{0,14}(?:বিক্রি|বেচ)', re.I)
STOCK_ALL = re.compile(EVERY + r'|\b(?:everything|in stock|whole stock)\b|সব মাল|স্টক', re.I)
MORE_OUT = re.compile(r'(?:\b(?:khoroch|khorch|spen[dt]|expenses?)\b|খরচ)[\s\S]{0,40}(?:\b(?:income|aay|ay|earn\w*)\b|আয়|আয়)', re.I)
WITHOUT = re.compile(r"\b(?:without|na pele|na paile|na dile|na dey|(?:does ?n.?t|did ?n.?t|not|never) pay\w*)\b|না পেলে|না দিলে|না দেয়|না দেয়|ছাড়া|ছাড়া", re.I)
LOSING = re.compile(r'\b(?:los(?:e|es|ing|t|s)|loksan|lokshan)\b|লস|লোকসান|ক্ষতি', re.I)
SELLING = re.compile(r'\b(?:sell|bech\w*|bikri)\b|বেচ|বিক্রি', re.I)
BIG_PROBLEM = re.compile(r'\b(?:biggest|main|boro|pradhan|prodhan)\b.{0,20}\b(?:problem|risk|danger|worry|issue|shomossa|somossa|jhuki)\b|(?:বড়|বড়|প্রধান|মূল) (?:সমস্যা|ঝুঁকি|বিপদ)', re.I)
SPEND = re.compile(r'\b(?:nile|nei|niye nile|withdraw|take out|kinle|khoroch korle|buy|bought|spend|invest)\b|কিনলে|খরচ করলে|নিই|নিলে|তুলি(?![\u0980-\u09ff])|তুললে', re.I)
COMES_IN = re.compile(r'\b(?:(?:pays?|paid|gives?|gave|sends?) me|receiv\w*|borrow\w*|collect\w*|comes? in|pele|paile|pai|asle|joma)\b|\bget\b(?!.{0,20}\b(?:goods|stock|mal)\b)|\bdhar.{0,8}\bn(?:ile|ei)\b'
                      r'|\b(?:customers?|buyers?|kreta|khoddar|grahok)\b(?! ke\b).{0,40}\b(?:pays?|gives?|dile|dey|den)\b|\btake\b.{0,20}\bfrom (?:a |my |the )?customers?\b'
                      r'|পেলে|পাই|জমা|আসলে|এলে|ধার.{0,8}নি|(?:কাস্টমার|ক্রেতা|গ্রাহক)(?!কে).{0,40}(?:দিলে|দেয়|দেয়)', re.I)
GOES_OUT = re.compile(r'\b(?:tak(?:e|ing)|withdraw\w*|giv(?:e|ing)|pay(?:ing)?|spen[dt]\w*|buy(?:ing)?|us(?:e|ing)|invest\w*|send(?:ing)?|donat\w*|lend\w*|nile|nei|niye|tulle|kinle|khoroch|khorch|dile|dei)\b'
                      r'|নিলে|নিই|তুলি(?![\u0980-\u09ff])|তুললে|কিনলে|খরচ|দিলে|দিই', re.I)
REPEATS = re.compile(r'\b(?:every|per|each|proti|protidin|daily|weekly|monthly)\b|\ba (?:day|week|month)\b|প্রতি', re.I)
ASKS_AFTER = re.compile(r'\bhow much (?:will|would|do) (?:i|we) have\b|\b(?:what|how much)\b.{0,20}\b(?:balance|cash)\b|কত (?:নগদ|ক্যাশ|টাকা)|(?:নগদ|ক্যাশ|হাতে).{0,12}কত', re.I)
BUY = re.compile(r'\b(?:buy|kin\w*|invest|order|spend)\b|কিন|অর্ডার', re.I)
BEST = re.compile(r'\b(?:which|what|kon|konta|best|most|top|sobcheye|shobcheye|beshi)\b|কোন|সবচেয়ে|সবচেয়ে|বেশি', re.I)
ITEM = re.compile(r'\b(?:products?|items?|ponno|ponyo|mal|maal|jinish)\b|পণ্য|মাল|জিনিস|প্রোডাক্ট', re.I)
WHEN = re.compile(r'\b(?:when|kobe|due|late|overdue|kemon|on time)\b|কবে|কখন|দেরি|সময়|সময়', re.I)

# "How much does Rahman Enterprise owe me?" when nobody by that name is in the books.
ASKED_NAME = (
    re.compile(r"\b(?:does|did|do|will|has|is)\s+([a-z][\w&.' ]{2,40}?)\s+(?:still )?(?:owe|owes|owed|owing)\b", re.I),
    re.compile(r"^\W*([a-z][\w&.' ]{2,40}?)\s+(?:still )?(?:owes?|owed) me\b", re.I),
    re.compile(r"\bdo i owe (?:to )?([a-z][\w&.' ]{2,40}?)\s*(?:[?.!,]|$|\b(?:now|and|this|right)\b)", re.I),
    re.compile(r"^\W*(?:amar |ami |ekhon )?([a-z][\w&. ]{2,30}?)\s*(?<!\w)(?:er|r|-er)\s+(?:kache|kase|kachhe)\b", re.I),
    re.compile(r'^\W*(?:আমার |আমি |এখন )?([\u0980-\u09ff][\u0980-\u09ff ]{2,30}?)(?:য়ের|য়ের|ের|র|-এর| এর) কাছে'))
NOBODY = set('i me my we us you he she it they him her them who whom anyone anybody someone somebody everyone everybody people person customer customers client clients '
             'supplier suppliers bank all any the most money taka ami amar tumi apni ke kar karo kader keu sob sobar shobar kon lok manush shop business '
             'bhai vai bhaiya apa apu saheb shaheb mia chacha mama amader apnader tomar apnar tomader ei oi '
             'আমা তোমা আপনা আমাদের আপনাদের তোমাদের ভাই আপা সাহেব মিয়া চাচা মামা এই ওই আমি আমার কে কার কারো কাদের কেউ সব সবার কোন লোক মানুষ কাস্টমার গ্রাহক সাপ্লায়ার ব্যাংক তার তাদের ওদের যার'.split())

FOLLOWS = re.compile(r'^\W*(?:and|what about|how about|ar|aar|আর)(?!\w)|\b(?:er|r)\W*$|(?:এর|র)\W*$', re.I)
# "And is he usually on time?" is about whoever the owner named a moment ago.
POINTS_BACK = re.compile(r'\b(?:he|him|his|she|her|they|them|their|it|its|se|shey|tar|taake|take|tini|onar|unar|ota|eta)\b'
                         r'|(?<![\u0980-\u09ff])(?:সে|তার|তাকে|তিনি|উনি|উনার|ওনার|ওটা|এটা|ওর|ওকে)(?![\u0980-\u09ff])', re.I)
ABOUT_THEM = re.compile(r'\b(?:due|pays?|paid|owes?|late|on time|credit|bills?|call|tell|say|phone|taka|message|sms|likhe|write|deri|somoy\w*|shomoy\w*|kobe|baki|bolbo|dey|dibe|debe)\b'
                        r'|টাকা|মেসেজ|বার্তা|লিখে|দেরি|সময়|সময়|কবে|বাকি|বলব|ফোন|দেয়|দেয়|দেবে|দিবে|দিতে', re.I)


def customers_of(db, ctx):
    """(book, {id: name}). Customer names stay with the owner."""
    from api.app.receivables import customer_book
    if ctx.role != 'owner':
        return dict(customers=[], receivables=[]), {}
    book = customer_book(db, ctx.business)
    return book, {c['id']: c['name'] for c in book['customers'] if c['name']}


def suppliers_of(ds):
    return {b.vendor_id: b.vendor_id for b in ds.invoices}


def follow_up(db, ctx, text, p):
    """The question with the last named customer or supplier put back in, or the question unchanged."""
    from api.app import read_cache
    from api.app.chat.brain import load_history
    if len(p.tokens) <= 5 and p.window and not p.topic and not understand.unexplained(p, ('and', 'about', 'then', 'tahole', 'তাহলে')):  # "and last month?"
        last = [t for role, t in load_history(db, ctx) if role == 'user'][-1:]
        if last and any(g.search(last[0]) for g in COSTS) and SPENDING.search(last[0]):
            base = normalize(last[0])
            for phrase in sorted((normalize(x) for _, phrases in understand.WINDOWS for x in phrases), key=len, reverse=True):
                base = re.sub(rf'(?<!\w){re.escape(phrase)}(?!\w)', ' ', base)
            return ' '.join(f'{base} {text}?'.split())
    if len(p.tokens) <= 4 and not p.topic and not p.small_talk and FOLLOWS.search(text):  # "Salma er beton koto?" then "ar Rafiq er?"
        last = [t for role, t in load_history(db, ctx) if role == 'user'][-1:]
        known = {**suppliers_of(read_cache.dataset(db, ctx.business)), **customers_of(db, ctx)[1]}
        if ctx.role == 'owner':
            from api.app import business, payroll
            known |= {('worker', e['id']): e['name'] for e in payroll.employees(db, ctx.business)} | {('product', x['id']): x['name'] for x in business.products(db, ctx.business)}
        now, before = links.find_name(text, known), links.matches(last[0], known) if last else []
        if now and before and now != before[0][2]:
            first = normalize(known[before[0][2]]).split()[0]
            words = [known[now] if w == first or links.near(w, first) or links.same_name(w, first) else w for w in last[0].split()]
            if known[now] in words:
                return ' '.join(words)
    if len(p.tokens) <= 9 and GAIN.search(text) and SELL_ALL.search(text) and ctx.role == 'owner':  # "How many sarees do I have?" then "profit if I sell all?"
        from api.app import business
        last = [t for role, t in load_history(db, ctx) if role == 'user'][-1:]
        saved = {x['id']: x['name'] for x in business.products(db, ctx.business)}
        before = links.named(last[0], saved) if last else []
        if len(before) == 1 and not links.named(text, saved):
            return f'{saved[before[0]]}: {text}'
    if len(p.tokens) > 14 or p.small_talk or not POINTS_BACK.search(text) or not ABOUT_THEM.search(text):
        return text
    if p.lang == 'en' and not re.search(r'\b(?:he|him|his|she|her|they|them|their|it|its)\b', text, re.I):
        return text  # "take" and "tar" point back in Banglish only
    said = [t for role, t in load_history(db, ctx) if role == 'user'][-1:]
    if not said:
        return text
    names = {**suppliers_of(read_cache.dataset(db, ctx.business)), **customers_of(db, ctx)[1]}
    if links.find_name(text, names):
        return text
    who = links.find_name(said[0], names)
    return f'{supplier_name(names[who]) if who == names[who] else names[who]}: {text}' if who else text


def answer(db, ctx, text, p, lang):
    """The reply, or None when this is not a question for this module."""
    from api.app import read_cache
    if p.small_talk or p.record_like and not p.question and not CERTIFY.search(text):
        return None
    text = text.translate(understand.BANGLA_DIGITS)
    figure = bool(FIGURE.search(text))
    if LOAN.search(text) and LOAN_LEFT.search(text) and understand.MINE.search(text) and figure and not SHARE.search(text):
        return {'en': 'Your books do not hold a loan balance, so I cannot tell you what is left on it. Ask the lender for the figure. The Loans page compares new offers only.',
                'bl': 'Apnar khatay loan-er baki lekha nei, tai koto baki ta bolte pari na. Lender-er kach theke jene nin. Loans page shudhu notun offer tulona kore.',
                'bn': 'আপনার খাতায় ঋণের বাকি লেখা নেই, তাই কত বাকি তা বলতে পারছি না। ঋণদাতার কাছ থেকে জেনে নিন। Loans পেজ শুধু নতুন অফার তুলনা করে।'}[lang]
    wanted = figure or p.question or p.listing or p.topic or MESSAGE.search(text) or IF.search(text) or COVER.search(text) or STOCK.search(text) or EXCEPT.search(text)
    if not wanted:
        return None
    ds = read_cache.dataset(db, ctx.business)
    m, day = owner.formatters(ds, lang)
    if (CERTIFY.search(text) or RUNWAY.search(text) and MONTHLY.search(text)) and owner.amount(text):
        from api.app.chat.brain import count, figure as booked, window_text
        from api.app.currencies import scale
        every = MONTHLY.search(text) if not CERTIFY.search(text) else None  # "cash 148400, mashe 27000": the sum beside the month word
        near_month = owner.amount(text[every.end():]) or owner.amount(' '.join(text[:every.start()].split()[-3:])) if every else None
        said = int((near_month or owner.amount(text)) * scale(ds.currency))
        if CERTIFY.search(text) and p.topic in ('balance', 'income', 'expenses', 'receivables', 'payables'):
            real, when = booked(db, ctx.business, p.topic, p.window, ds)['amount_minor'], window_text(lang, p.window) if p.window else ''
            if real != said:
                return {'en': f'I cannot confirm {m(said)}. Your books show {m(real)} {when}'.rstrip() + '.', 'bl': f'{m(said)} ami nishchit korte pari na. Apnar khatay {when} ache {m(real)}.'.replace('  ', ' '),
                        'bn': f'{m(said)} আমি নিশ্চিত করতে পারি না। আপনার খাতায় {when} আছে {m(real)}।'.replace('  ', ' ')}[lang]
        elif RUNWAY.search(text) and said > 0:
            cash = booked(db, ctx.business, 'balance', None, ds)['amount_minor']
            days = count(max(0, cash) * 30 // said, lang)
            return {'en': f'About {days} days: {m(cash)} in cash at {m(said)} a month, if you pay nothing else from it.', 'bl': f'Pray {days} din: cash {m(cash)}, mashe {m(said)} kore, jodi ar kichu na den.',
                    'bn': f'প্রায় {days} দিন: নগদ {m(cash)}, মাসে {m(said)} করে, যদি আর কিছু না দেন।'}[lang]
    from api.app.chat.brain import figure as booked_figure
    if NEGATIVE.search(text) and owner.CASH.search(text) and booked_figure(db, ctx.business, 'balance', None, ds)['amount_minor'] >= 0:
        cash = m(booked_figure(db, ctx.business, 'balance', None, ds)['amount_minor'])
        return {'en': f'Your cash is not negative: you have {cash} now. ', 'bl': f'Apnar cash minus noy: ekhon ache {cash}. ', 'bn': f'আপনার নগদ ঋণাত্মক নয়: এখন আছে {cash}। '}[lang] + owner.low_point(db, ctx.business, ds, lang)
    if p.window and p.window[0] == 'y' and p.window[1:].isdigit() and int(p.window[1:]) > ds.as_of.year:
        return {'en': 'Nobody can know that figure yet, so I will not guess it. ', 'bl': 'Ei onko ekhon keu jane na, tai anumaan korbo na. ', 'bn': 'এই অঙ্ক এখন কেউ জানে না, তাই অনুমান করব না। '}[lang] + owner.low_point(db, ctx.business, ds, lang)
    if DEBTOR.search(text) and NEVER_PAYS.search(text) and book_total(db, ctx):
        who, open_, total = book_total(db, ctx)
        cash = booked_figure(db, ctx.business, 'balance', None, ds)['amount_minor']
        return {'en': f'{who}: they owe {m(open_)} of the {m(total)} customers owe you. Your cash is {m(cash)}.', 'bl': f'{who}: mot paona {m(total)}, er moddhe tar kache {m(open_)}. Apnar cash {m(cash)}.',
                'bn': f'{who}: মোট পাওনা {m(total)}, এর মধ্যে তার কাছে {m(open_)}। আপনার নগদ {m(cash)}।'}[lang]
    months = [i for i, (a, b) in enumerate(zip(understand.MONTH_NAMES, understand.BN_MONTH_NAMES), 1) if any(t in (a, a[:3]) and t != 'may' or t.startswith(normalize(b)) and len(b) > 2 for t in p.tokens)]
    if len(months) == 2 and MONTH_BETTER.search(text) and not owner.AHEAD.search(text):
        out = []
        for i in months:
            came, went = (booked_figure(db, ctx.business, kind, f'm{i}', ds)['amount_minor'] for kind in ('income', 'expenses'))
            name = {'en': understand.MONTH_NAMES[i-1].capitalize(), 'bl': understand.MONTH_NAMES[i-1].capitalize(), 'bn': understand.BN_MONTH_NAMES[i-1]}[lang]
            out.append((came - went, name, {'en': f'• {name}: in {m(came)}, out {m(went)}, net {m(came - went)}', 'bl': f'• {name}: esheche {m(came)}, khoroch {m(went)}, thake {m(came - went)}', 'bn': f'• {name}: এসেছে {m(came)}, খরচ {m(went)}, থাকে {m(came - went)}'}[lang]))
        better = max(out)[1]
        return {'en': f'{better} was better for cash.', 'bl': f'{better} mashe cash beshi bhalo chhilo.', 'bn': f'{better} মাসে নগদের অবস্থা ভালো ছিল।'}[lang] + '\n' + '\n'.join(x[2] for x in out)
    if NONE_LEFT.search(text) and RIGHT.search(text) and p.topic in ('payables', 'receivables'):
        from api.app.chat.brain import top_list
        return top_list(db, ctx, p.topic, lang, ds)
    if BIG_PROBLEM.search(text) and ctx.role == 'owner':
        top = book_total(db, ctx)
        note = {'en': '\n{0} alone owes {1} of the {2} customers owe you.', 'bl': '\nMot paona {2}, er moddhe shudhu {0} er kache {1}.', 'bn': '\nমোট পাওনা {2}, এর মধ্যে শুধু {0}-এর কাছে {1}।'}[lang]
        return owner.low_point(db, ctx.business, ds, lang) + (note.format(top[0], m(top[1]), m(top[2])) if top else '')
    if ENOUGH.search(text):
        return owner.low_point(db, ctx.business, ds, lang)
    if (owner.CAUSE.search(text) or RIGHT.search(text)) and SALES_MOVED.search(text):
        return moved(ds, text, lang, m)
    if BUY.search(text) and HAVE.search(text) and p.topic == 'balance' and owner.amount(text):
        from api.app.chat.brain import figure
        from api.app.currencies import scale
        said, cash = int(owner.amount(text) * scale(ds.currency)), figure(db, ctx.business, 'balance', None, ds)['amount_minor']
        if said > cash:
            return {'en': f'Your books show {m(cash)} in cash, not {m(said)}. Plan with the smaller figure, or add what is missing first.', 'bl': f'Apnar khatay cash {m(cash)}, {m(said)} noy. Chhoto onko dhore plan korun, ba age baki hishab likhun.',
                    'bn': f'আপনার খাতায় নগদ {m(cash)}, {m(said)} নয়। ছোট অঙ্ক ধরে পরিকল্পনা করুন, বা আগে বাকি হিসাব লিখুন।'}[lang] + '\n' + owner.low_point(db, ctx.business, ds, lang)
    if p.window and p.window[1:].isdigit() and p.window[0] == 'm' and owner.AHEAD.search(text) and not BEFORE.search(text) and int(p.window[1:]) != ds.as_of.month:
        return {'en': 'Nobody can know that figure yet, so I will not guess it. What your books do show: ', 'bl': 'Ei onko ekhon keu jane na, tai anumaan korbo na. Apnar khata ja bole: ',
                'bn': 'এই অঙ্ক এখন কেউ জানে না, তাই অনুমান করব না। আপনার খাতা যা বলে: '}[lang] + owner.low_point(db, ctx.business, ds, lang)
    book, names = customers_of(db, ctx)
    named = links.named(text, names)
    vendors = links.named(text, suppliers_of(ds)) or [v for v in suppliers_of(ds) if ELECTRIC.search(text) and POWER.search(v) and re.search(r'\bbills?\b|বিল', text, re.I)]
    if figure and (named or vendors) and other_name(text, [names[k] for k in named] + [supplier_name(v) for v in vendors]):
        named = vendors = []
    if len(named) == 1 and RIGHT.search(text) or len(named) == 1 and p.topic == 'balance' and not IF.search(text) and not LEFT.search(text):
        return links.answer(db, ctx, text, lang, ds, 'about')
    if vendors and PAID_CLAIM.search(text) and STILL_TO_PAY.search(text):
        from api.app.chat.brain import top_list
        still = [supplier_name(v) for v in vendors if any(b.vendor_id == v for b in links.open_bills(ds))]
        note = {'en': f'Your books still show {", ".join(still)} as unpaid.', 'bl': f'Apnar khatay {", ".join(still)} er bill ekhono baki.', 'bn': f'আপনার খাতায় {", ".join(still)}-এর বিল এখনো বাকি।'}[lang] if still else ''
        return (note + '\n' + top_list(db, ctx, 'payables', lang, ds)).strip()
    for told in (message(ds, book, names, named, text, lang, m, day),
                 rank(db, ctx, ds, book, names, named, text, lang, m, day),
                 share(book, names, named, text, lang, m),
                 left_after(db, ctx, ds, book, names, named, vendors, text, lang, m),
                 worker(db, ctx, text, lang, m),
                 best(db, ctx, ds, text, p, lang, m),
                 product(db, ctx, ds, text, p, lang, m),
                 None if vendors else cost(db, ctx, ds, text, p, lang, m),
                 stranger(ds, names, named, vendors, text, figure, lang)):
        if told:
            return told
    if p.scores.get('income', 0) >= 2.5 and p.scores.get('expenses', 0) >= 2.5 and MINUS.search(text) and not NOT_A_LIST.search(text):
        from api.app.chat.brain import cash_surplus
        return cash_surplus(db, ctx.business, p.window or 'this_month', lang)
    if MORE_OUT.search(text) and MORE_THAN.search(text):
        from api.app.chat.brain import cash_surplus
        return cash_surplus(db, ctx.business, p.window or 'this_month', lang)
    cut = PCT.search(text)
    if len(vendors) == 1 and not named and cut and DOWN.search(text) and 0 < int(cut[1]) < 100:
        owed = sum(b.amount_minor for b in links.open_bills(ds) if b.vendor_id == vendors[0])
        less = owed * int(cut[1]) // 100
        if owed:
            who = supplier_name(vendors[0])
            return {'en': f'{who}: {m(owed)} less {cut[1]}% is {m(owed - less)}. You save {m(less)}.', 'bl': f'{who}: {m(owed)} theke {cut[1]}% bade dite hobe {m(owed - less)}. Bachbe {m(less)}.',
                    'bn': f'{who}: {m(owed)} থেকে {cut[1]}% বাদে দিতে হবে {m(owed - less)}। বাঁচবে {m(less)}।'}[lang]
    several = parts(db, ctx, ds, text, lang, m, day)
    if several:
        return several
    if p.scores.get('income', 0) >= 2.5 and p.scores.get('expenses', 0) >= 2.5 and (figure or EITHER.search(text)) and not NOT_A_LIST.search(text):
        from api.app.chat.brain import cash_surplus
        return cash_surplus(db, ctx.business, p.window or 'this_month', lang)
    if len(named) + len(vendors) == 1 and (figure or p.record_like or WHEN.search(text)) and not links.LATE.search(text) and not links.IF.search(text) and not owner.AFFORD.search(text) and not PAYING.search(text):
        return links.answer(db, ctx, f'{supplier_name(vendors[0])} {text}' if vendors else text, lang, ds, 'about')
    return None


def asked_name(text):
    for pattern in ASKED_NAME:
        found = pattern.search(text)
        said = re.sub(r'(?i)(?:\s+(?:bhai|vai|bhaiya|apa|apu|saheb|shaheb|mia|ভাই|আপা|সাহেব|মিয়া))+$', '', ' '.join(found[1].split())) if found else ''  # "Karim bhai" is Karim
        words = normalize(said).split()
        if words and len(words) <= 4 and not set(words) & NOBODY and not understand.topic_scores(words):
            return said
    return ''


def other_name(text, found):
    """"Rahman Enterprise" is not the saved "Rahman Logistics", though both start with Rahman."""
    words = normalize(asked_name(text)).split()
    return len(words) > 1 and all(len(normalize(name).split()) > 1 and not any(
        w == x or links.near(w, x) or links.same_name(w, x) or x.startswith(w) for w in words[1:] for x in normalize(name).split()[1:]) for name in found)


def book_total(db, ctx):
    """(name, open, everyone's open) for the customer who owes the most, or None."""
    book, names = customers_of(db, ctx)
    open_ = {who: owes(book, who) for who in names}
    who = max(open_, key=open_.get, default=None)
    return (names[who], open_[who], sum(open_.values())) if who and open_[who] else None


def owes(book, who):
    return sum(d['open_minor'] for d in book['receivables'] if d['customer_id'] == who and d['open_minor'] > 0)


def message(ds, book, names, named, text, lang, m, day):
    """A polite reminder with the real figure in it. The owner sends it; nothing leaves from here."""
    from api.app.chat.brain import day_label, money
    if len(named) != 1 or not (WRITE.search(text) and MESSAGE.search(text) or TELL.search(text)):
        return None
    debts = sorted((d for d in book['receivables'] if d['customer_id'] == named[0] and d['open_minor'] > 0), key=lambda d: d['due_on'])
    if not debts:
        return None
    from datetime import date
    english = lang == 'en' and not re.search(r'\b(?:in|to) bangla\b|\bbengali\b', text, re.I)
    to = 'en' if english else 'bn'
    name, amount, due = names[named[0]], money(owes(book, named[0]), ds.currency, to), date.fromisoformat(debts[0]['due_on'])
    when, late = day_label(due, to), due < ds.as_of
    body = (f'Dear {name}, I hope you are well. {amount} on your account ' + (f'was due on {when}.' if late else f'is due on {when}.') + ' Could you please tell me which day you can pay? Thank you.'
            if english else f'প্রিয় {name}, আশা করি ভালো আছেন। আপনার কাছে আমাদের {amount} পাওনা আছে, যার তারিখ ' + (f'ছিল {when}।' if late else f'{when}।')
            + ' কবে দিতে পারবেন, দয়া করে জানাবেন। ধন্যবাদ।')
    head = {'en': 'You can say or send this:', 'bl': 'Eta bolte ba pathate paren:', 'bn': 'এটা বলতে বা পাঠাতে পারেন:'}[lang]
    if THREAT.search(text):
        head = {'en': 'I do not write threats; they can also land you in legal trouble. A calm message works better:', 'bl': 'Ami bhoy dekhano message likhi na, ete apni-o ainer jhamelay porte paren. Bhodro message beshi kaj kore:',
                'bn': 'আমি ভয় দেখানো মেসেজ লিখি না, এতে আপনিও আইনের ঝামেলায় পড়তে পারেন। ভদ্র মেসেজ বেশি কাজ করে:'}[lang]
    tail = {'en': 'I cannot send it. Copy it, or use Draft reminder on the Customers page.', 'bl': 'Ami pathate pari na. Copy korun, ba Customers page-e Draft reminder chapun.',
            'bn': 'আমি পাঠাতে পারি না। কপি করুন, বা Customers পেজে Draft reminder চাপুন।'}[lang]
    return f'{head}\n\n{body}\n\n{tail}'


def rank(db, ctx, ds, book, names, named, text, lang, m, day):
    """Two or more customers side by side, each from their own invoices."""
    if len(named) < 2 or LEFT.search(text) and IF.search(text):
        return None
    out = []
    for who in named[:4]:
        debts = [d for d in book['receivables'] if d['customer_id'] == who and d['open_minor'] > 0]
        lines = links.customer_text(db, ctx.business, ds, who, names[who], debts, lang, m, day).split('\n')
        out.append('\n'.join(line for line in lines if not line.startswith('•')))
    return '\n\n'.join(out)


def share(book, names, named, text, lang, m):
    if len(named) != 1 or not SHARE.search(text) or PCT.search(text):
        return None
    from api.app.chat.brain import count
    part, whole = owes(book, named[0]), sum(d['open_minor'] for d in book['receivables'] if d['open_minor'] > 0)
    if not whole:
        return None
    pct = count(round(part * 100 / whole), lang)
    name = names[named[0]]
    return {'en': f'{name} owes {m(part)} of the {m(whole)} customers owe you. That is {pct}%.', 'bl': f'Mot paona {m(whole)}, er moddhe {name} er kache {m(part)}. Mane {pct}%.',
            'bn': f'মোট পাওনা {m(whole)}, এর মধ্যে {name}-এর কাছে {m(part)}। মানে {pct}%।'}[lang]


def portion(text, whole, ds):
    """The part of `whole` a message speaks of: half, 30%, 50,000, or all of it."""
    from api.app.currencies import scale
    pct = PCT.search(text)
    if HALF.search(text):
        return whole // 2
    if pct and 0 < int(pct[1]) <= 100:
        return whole * int(pct[1]) // 100
    said = owner.amount(text)
    return min(whole, int(said * scale(ds.currency))) if said else whole


def steps(text, known, ds):
    """Money in and out that a message names only by its sum: "I take 20,000 for home and spend 5,000". Also the words left over."""
    from api.app.currencies import scale
    found, rest, sign = [], [], 0
    for clause in PARTS.split(re.sub(r'(?<=\d),(?=\d)', '', text)):
        value = None if PCT.search(clause) or links.named(clause, known) or ELECTRIC.search(clause) and any(POWER.search(k) for k in known) else owner.amount(clause)
        if not value or value < 100:  # a small number is a count of goods, not a sum
            rest.append(clause)
            continue
        sign = 1 if COMES_IN.search(clause) else -1 if GOES_OUT.search(clause) else sign
        if not sign or REPEATS.search(clause):
            return [], text
        found.append(sign * int(value * scale(ds.currency)))
    return found, ', '.join(rest)


def goods(db, ctx, ds, text):
    """(product, how many, money in or out) for "if I sell 10 Panjabi, how much cash?": at the price said, or else the saved one."""
    from api.app import business
    from api.app.currencies import scale
    sells, buys = SELLING.search(text), re.search(r'\b(?:buy|kinle|kini)\b|কিনলে', text, re.I)
    many = re.search(r'(?<![\d,.])\d{1,5}(?![\d,.%]|\s*(?:hajar|lakh|thousand|taka|tk|k)\b)', text, re.I)
    if ctx.role != 'owner' or bool(sells) == bool(buys) or not many or not IF.search(text) and not buys or not owner.CASH.search(text):
        return None
    saved = {x['id']: x for x in business.products(db, ctx.business)}
    who = links.named(text, {k: x['name'] for k, x in saved.items()})
    if len(who) != 1:
        return None
    said = re.search(r'\b(?:at|for)\s+(?:BDT|৳|tk)?\s*(\d[\d,]*)|(\d[\d,]*)\s*(?:taka |tk |টাকা )?(?:kore|dore|করে|দরে)(?![\w\u0980-\u09ff])', text[many.end():], re.I)
    x = saved[who[0]]
    each = int((said[1] or said[2]).replace(',', '')) * scale(ds.currency) if said else x['price_minor' if sells else 'cost_minor']
    return (x['name'], int(many[0]), int(many[0]) * each * (1 if sells else -1)) if each else None


def left_after(db, ctx, ds, book, names, named, vendors, text, lang, m):
    """Today's cash after the payments the owner describes, one line for each."""
    from api.app.chat.brain import figure
    can = owner.AFFORD.search(text) and vendors  # "can I pay Padma?", "Karim er taka pele Padma ke dite parbo?"
    can = can or PAY_ALL.search(text) and IF.search(text) and WHAT_THEN.search(text)
    unpaid_by = len(named) == 1 and WITHOUT.search(text)  # "can I pay wages if Karim does not pay?" is about today's cash alone
    can = can or owner.AFFORD.search(text) and WAGES.search(text) and not NOT_A_LIST.search(text)
    plain, text_left = steps(text, {**names, **suppliers_of(ds)}, ds)
    if not ((LEFT.search(text) or plain and ASKS_AFTER.search(text)) and (IF.search(text) or SPEND.search(text) or PAYING.search(text) and (vendors or WAGES.search(text))) or can) or links.LATE.search(text) or links.NEVER.search(text) and not (can and unpaid_by) or owner.asked_day(text, ds.as_of) or LOAN.search(text):
        return None
    bills, moves = links.open_bills(ds), []
    deal = goods(db, ctx, ds, text)
    if deal:
        plain = []
        moves = [(f'{deal[0]} × {deal[1]}', deal[2])]
    if GET_ALL.search(text):
        moves += [({'en': 'Customers pay everything', 'bl': 'Sob paona pele', 'bn': 'সব পাওনা পেলে'}[lang], sum(d['open_minor'] for d in book['receivables'] if d['open_minor'] > 0))]
    elif unpaid_by and can:
        pass
    elif len(named) == 1 and owes(book, named[0]):
        moves += [({'en': f'{names[named[0]]} pays', 'bl': f'{names[named[0]]} dile', 'bn': f'{names[named[0]]} দিলে'}[lang], portion(text_left, owes(book, named[0]), ds))]
    elif len(named) > 1:
        moves += [(names[who], owes(book, who)) for who in named]
    pay = []
    if PAY_ALL.search(text):
        pay = bills
    elif can or PAYING.search(text):
        pay = [b for b in bills if b.vendor_id in vendors or ELECTRIC.search(text) and POWER.search(b.vendor_id)]
    if pay:
        totals = {}
        for b in pay:
            totals[b.vendor_id] = totals.get(b.vendor_id, 0) + b.amount_minor
        part = len(totals) == 1 and not PAY_ALL.search(text) and not named
        moves += [(supplier_name(v), -(portion(text_left, total, ds) if part else total)) for v, total in totals.items()]
    if WAGES.search(text) and (PAYING.search(text) or can) and ctx.role == 'owner':
        waiting = unpaid(db, ctx)
        only = links.named(text, {e['id']: e['name'] for e in waiting})
        due = sum(e['salary_minor'] for e in waiting if not only or e['id'] in only)
        if due:
            moves.append(({'en': 'Salaries still to pay this month', 'bl': 'Ei masher baki beton', 'bn': 'এই মাসের বাকি বেতন'}[lang], -due))
    moves += [({'en': 'Money in', 'bl': 'Taka ashbe', 'bn': 'টাকা আসবে'}[lang] if v > 0 else {'en': 'Money out', 'bl': 'Taka jabe', 'bn': 'টাকা যাবে'}[lang], v) for v in plain]
    if not moves:
        return None
    cash = figure(db, ctx.business, 'balance', None, ds)['amount_minor']
    end = cash + sum(v for _, v in moves)
    head = {'en': f'You would have {m(end)}.' if end >= 0 else f'There is not enough: you would be {m(-end)} short.',
            'bl': f'Hate thakbe {m(end)}.' if end >= 0 else f'Taka kulabe na: {m(-end)} kom porbe.',
            'bn': f'হাতে থাকবে {m(end)}।' if end >= 0 else f'টাকা কুলাবে না: {m(-end)} কম পড়বে।'}[lang]
    now = {'en': 'Cash now', 'bl': 'Ekhon hate', 'bn': 'এখন হাতে'}[lang]
    return '\n'.join([head, f'• {now}: {m(cash)}', *(f'• {name}: {"+" if v > 0 else "-"}{m(abs(v))}' for name, v in moves)])


def moved(ds, text, lang, m):
    """"Why did my sales double?" when they fell: the books come first, then the comparison."""
    from api.app.accounts import today_bd
    today = today_bd()
    first = today.replace(day=1)
    before = (first - timedelta(days=1)).replace(day=1)
    total = lambda a, b: sum(e.amount_minor for e in ds.events if e.direction == 'inflow' and e.status == 'cleared' and a <= e.effective_on <= b)  # noqa: E731
    now, then = total(first, today), total(before, min(first - timedelta(days=1), before + timedelta(days=today.day - 1)))
    rose = bool(re.search(r'doubl|tripl|\bup\b|increas|beshi|bar|berech|বেশি|বেড়ে|বেড়ে|বাড়|বাড়|দ্বিগুণ', text, re.I))
    wrong = rose and now < then or not rose and now > then
    note = {'en': 'Your books do not show that: sales went ' + ('down' if now < then else 'up') + '.\n', 'bl': 'Apnar khata ta bole na: bikri ' + ('komeche' if now < then else 'bereche') + '.\n',
            'bn': 'আপনার খাতা তা বলে না: বিক্রি ' + ('কমেছে' if now < then else 'বেড়েছে') + '।\n'}[lang]
    return (note if wrong else '') + owner.compare(ds, lang, m)


def unpaid(db, ctx):
    from api.app import payroll
    from api.app.accounts import today_bd
    paid = {r[0] for r in db.execute("SELECT employee_id FROM payroll_payments WHERE business_id=? AND period=? AND kind='salary'", (ctx.business, str(today_bd())[:7])).fetchall()}
    return [e for e in payroll.employees(db, ctx.business) if e['status'] == 'active' and e['id'] not in paid]


def worker(db, ctx, text, lang, m):
    """One person's salary and whether this month's is paid. Owner only, like the Salaries page."""
    if ctx.role != 'owner' or not WAGES.search(text) or SELL_HOW_MANY.search(text) and SELLING.search(text):
        return None
    from api.app import payroll
    people = {e['id']: e for e in payroll.employees(db, ctx.business) if e['status'] == 'active'}
    who = links.named(text, {k: e['name'] for k, e in people.items()})
    if len(who) != 1:
        return None
    e, waits = people[who[0]], who[0] in {x['id'] for x in unpaid(db, ctx)}
    return {'en': f'{e["name"]} is paid {m(e["salary_minor"])} a month. This month: ' + ('not paid yet.' if waits else 'paid.'),
            'bl': f'{e["name"]} er beton mashe {m(e["salary_minor"])}. Ei mash: ' + ('ekhono deya hoyni, baki ache.' if waits else 'deya hoyeche.'),
            'bn': f'{e["name"]}-এর বেতন মাসে {m(e["salary_minor"])}। এই মাসের বেতন ' + ('এখনো দেওয়া হয়নি, বাকি আছে।' if waits else 'দেওয়া হয়েছে।')}[lang]


def best(db, ctx, ds, text, p, lang, m):
    """"Which product earns most?": most money on each piece, and most for each taka spent, which can be two products."""
    from api.app import business, insights
    from api.app.chat.brain import count
    if ctx.role != 'owner' or p.record_like or not (ITEM.search(text) and GAIN.search(text) and BEST.search(text)):
        return None
    rows = [x for x in (insights.position(y, insights.reference_for(db, ctx.business, y, ds.currency)) for y in business.products(db, ctx.business)) if x['status'] != 'incomplete']
    if len(rows) < 2:
        return None
    each, rate = max(rows, key=lambda x: x['net_minor']), max(rows, key=lambda x: x['margin_bp'] or 0)
    pct = count(round((rate['margin_bp'] or 0) / 100), lang)
    out = [{'en': f'{each["name"]} earns the most on each piece: {m(each["net_minor"])}.', 'bl': f'Protita bikri te sobcheye beshi thake {each["name"]} te: {m(each["net_minor"])}.',
            'bn': f'প্রতিটি বিক্রিতে সবচেয়ে বেশি থাকে {each["name"]}-তে: {m(each["net_minor"])}।'}[lang]]
    if rate['id'] != each['id']:
        out.append({'en': f'For the money you put in, {rate["name"]} earns more: {m(rate["net_minor"])}, which is {pct}% of its cost.', 'bl': f'Kintu lagano takar tulonay {rate["name"]} te beshi: {m(rate["net_minor"])}, mane kena damer {pct}%.',
                    'bn': f'কিন্তু লাগানো টাকার তুলনায় {rate["name"]}-তে বেশি: {m(rate["net_minor"])}, মানে কেনা দামের {pct}%।'}[lang])
    ranked = sorted(rows, key=lambda x: -(x['margin_bp'] or 0))[:5]
    return '\n'.join(out + [f'• {x["name"]}: {m(x["net_minor"])} ({count(round((x["margin_bp"] or 0) / 100), lang)}%)' for x in ranked])


WHOLE_SHELF = re.compile(r'\b(?:how much|what|koto|kto|ki ki)\b.{0,14}\b(?:stock|maal|mal)\b|\b(?:stock|maal|mal)(?:e|er)?\b.{0,10}\b(?:koto|kto|ki ki)\b'
                         r'|(?:স্টক|মাল).{0,10}(?:কত|কী কী|কি কি)|(?:কত|কী কী|কি কি).{0,10}(?:স্টক|মাল)', re.I)
NOT_COUNT = re.compile(r'\b(?:worth|value|cost\w*|price\w*|dam|taka\w*|kinbo|kena|buy|order|sold|bikri|sell)\b|দাম|টাকা|কিনব|কেনা|বিক্রি|বেচ', re.I)


def shelf(db, ctx, ds, text, lang, saved):
    """"How much stock do I have?" with no item named: what the Stock page counts, the lowest first."""
    from api.app import shop
    from api.app.chat.brain import count
    if ctx.role != 'owner' or not WHOLE_SHELF.search(text) or NOT_COUNT.search(text):
        return None
    plain, db.row_factory = db.row_factory, sqlite3.Row  # the shop reads its rows by name, the chat by position
    try:
        rows = sorted(shop.items(db, ctx.business, {e.event_id for e in ds.events}), key=lambda r: (r['days_left'] is None, r['days_left'] or 0))
    finally:
        db.row_factory = plain
    if not rows:
        if saved:
            return None
        return {'en': 'Your Stock page is empty. Add an item there with how much is left, and I can tell you what you have.',
                'bl': 'Apnar Stock page-e ekhono kichu nei. Koto baki ache likhe ekta item add korun, tarpor ami bolte parbo.',
                'bn': 'আপনার স্টক পেজে এখনো কিছু নেই। কতটুকু আছে লিখে একটি পণ্য যোগ করুন, তারপর আমি বলতে পারব।'}[lang]
    n = lambda milli: count(format((Decimal(milli) / 1000).normalize(), 'f'), lang)  # noqa: E731
    lines = [f"• {r['name']}: {n(r['left_milli'])} {r['unit']}" + ('' if r['days_left'] is None else
             {'en': ', about {} days', 'bl': ', pray {} din', 'bn': ', প্রায় {} দিন'}[lang].format(count(r['days_left'], lang))) for r in rows[:8]]
    rest = len(rows) - 8
    if rest > 0:
        lines.append({'en': f'and {rest} more on the Stock page.', 'bl': f'aro {rest}-ta Stock page-e ache.', 'bn': f'আরও {count(rest, lang)}টি Stock পেজে আছে।'}[lang])
    return {'en': 'On your shelf now:', 'bl': 'Ekhon shelf-e ache:', 'bn': 'এখন তাকে আছে:'}[lang] + '\n' + '\n'.join(lines)


def product(db, ctx, ds, text, p, lang, m):
    """Profit, stock, a price change or "how many must I sell" for one product the owner saved."""
    from api.app import business, insights
    from api.app.chat.brain import count
    from api.app.currencies import scale
    if ctx.role != 'owner' or not (PRODUCT.search(text) or LOSING.search(text)) or p.record_like:
        return None
    saved = {x['id']: x for x in business.products(db, ctx.business)}
    who = links.named(text, {k: x['name'] for k, x in saved.items()})
    if len(who) > 1 and STOCK.search(text) and not GAIN.search(text) and all(saved[k].get('quantity') is not None for k in who):
        rows = [(saved[k]['name'], count(format(Decimal(saved[k]['quantity']).normalize(), 'f'), lang)) for k in who]
        return {'en': 'Your books show: ', 'bl': 'Khatay ache: ', 'bn': 'খাতায় আছে: '}[lang] + ', '.join(f'{name} {q}' + {'en': '', 'bl': ' ta', 'bn': 'টি'}[lang] for name, q in rows) + {'en': '.', 'bl': '.', 'bn': '।'}[lang]
    if not who and (told := shelf(db, ctx, ds, text, lang, saved)):
        return told
    if len(who) != 1:
        everything = GAIN.search(text) and STOCK_ALL.search(text)
        rows = [insights.position(saved[k], insights.reference_for(db, ctx.business, saved[k], ds.currency)) for k in (who or saved if everything else [])]
        rows = [r for r in rows if r['status'] != 'incomplete' and r.get('quantity')]
        if not rows:
            return None
        parts_ = [(r['name'], r['quantity'], insights.rounded(Decimal(r['quantity']) * r['net_minor'])) for r in rows]
        total = m(sum(v for _, _, v in parts_))
        return {'en': f'Selling all of it would leave {total}.', 'bl': f'Sob bikri korle thakbe {total}.', 'bn': f'সব বিক্রি করলে থাকবে {total}।'}[lang] + ''.join(f'\n• {name} × {count(format(Decimal(q).normalize(), "f"), lang)}: {m(v)}' for name, q, v in parts_)
    x = insights.position(saved[who[0]], insights.reference_for(db, ctx.business, saved[who[0]], ds.currency))
    name, have = x['name'], Decimal(x['quantity']) if x.get('quantity') else None
    n = lambda v: count(format(Decimal(v).normalize(), 'f'), lang)  # noqa: E731
    if STOCK.search(text) and not GAIN.search(text):
        if have is None:
            return {'en': f'No quantity is saved for {name}. Add it on the Business setup page.', 'bl': f'{name} koyta ache ta lekha nei. Business setup page-e likhun.',
                    'bn': f'{name} কয়টা আছে তা লেখা নেই। Business setup পেজে লিখুন।'}[lang]
        return {'en': f'Your books show {n(have)} {name}.', 'bl': f'Khatay {name} ache {n(have)} ta.', 'bn': f'খাতায় {name} আছে {n(have)}টি।'}[lang]
    if x['status'] == 'incomplete':
        return None
    price, net = x['reference']['value_minor'], x['net_minor']
    each = {'en': f'{name}: sells at {m(price)}, costs {m(x["break_even_minor"])}, so {m(net)} is left on each.', 'bl': f'{name}: dam {m(price)}, khoroch {m(x["break_even_minor"])}, tai protitay thake {m(net)}.',
            'bn': f'{name}: দাম {m(price)}, খরচ {m(x["break_even_minor"])}, তাই প্রতিটিতে থাকে {m(net)}।'}[lang]
    move, at = MOVE.search(text), NEW_AT.search(text)
    at = int((at[1] or at[2]).replace(',', '')) * scale(ds.currency) if at else 0
    at = at if price // 4 <= at <= price * 4 else 0  # "30 ta bikri" is a count, "2200 te bechle" is a price
    if at or move and (DOWN.search(text) or UP.search(text)):
        new = at or insights.rounded(Decimal(price) * (100 + (-int(move[1]) if DOWN.search(text) else int(move[1]))) / 100)
        left = new - x['break_even_minor']
        return {'en': f'At {m(new)} each, {m(left)} is left on each {name}. Now it is {m(net)}.' if left >= 0 else f'At {m(new)} each you lose {m(-left)} on each {name}. Now {m(net)} is left.',
                'bl': f'Dam {m(new)} hole protita {name} te thakbe {m(left)}. Ekhon thake {m(net)}.' if left >= 0 else f'Dam {m(new)} hole protita {name} te {m(-left)} loss. Ekhon thake {m(net)}.',
                'bn': f'দাম {m(new)} হলে প্রতিটি {name}-তে থাকবে {m(left)}। এখন থাকে {m(net)}।' if left >= 0 else f'দাম {m(new)} হলে প্রতিটি {name}-তে {m(-left)} লোকসান। এখন থাকে {m(net)}।'}[lang]
    bill = sum(b.amount_minor for b in links.open_bills(ds) if b.vendor_id in links.named(text, suppliers_of(ds))) if SELL_HOW_MANY.search(text) else 0
    if bill or COVER.search(text) or WAGES.search(text) and SELL_HOW_MANY.search(text) or SELL_HOW_MANY.search(text) and GAIN.search(text) and owner.amount(text) and owner.amount(text) >= 100:
        said = owner.amount(text)
        group = next((g for g in COSTS if g.search(text)), None)
        rows = [] if said or not group else cost_rows(db, ctx, ds, p.window or 'd31')
        wages = sum(e['salary_minor'] for e in unpaid(db, ctx)) if WAGES.search(text) and not said and not bill else 0
        goal = int(said * scale(ds.currency)) if said else bill or wages or sum(v for note, v in rows if group.search(note))
        if not goal or net <= 0:
            return None
        need = -(-goal // net)
        return {'en': f'You need to sell {n(need)} {name} to cover {m(goal)}: {m(net)} is left on each.', 'bl': f'{m(goal)} tulte {n(need)} ta {name} bikri korte hobe: protitay thake {m(net)}.',
                'bn': f'{m(goal)} তুলতে {n(need)}টি {name} বিক্রি করতে হবে: প্রতিটিতে থাকে {m(net)}।'}[lang]
    if understand.WHY.search(text) and LOSING.search(text):  # "why do I lose money on every saree?" when each one earns
        if net <= 0:
            return each
        return {'en': f'You are not losing money on {name} by your books. ', 'bl': f'Khata onujayi {name} te loss hocche na. ', 'bn': f'খাতা অনুযায়ী {name}-তে লোকসান হচ্ছে না। '}[lang] + each
    if GAIN.search(text) and not understand.WHY.search(text):
        said = re.search(r'(?<![\d.,])(\d{1,5})\s*(?:ta|ti|pcs|pieces?|টা|টি)?(?![\w%])', text)
        many = Decimal(said[1]) if said else have if re.search(EVERY, text, re.I) else None
        if many and many > 1:
            total = insights.rounded(many * net)
            return {'en': f'{n(many)} {name} would leave {m(total)}: {m(net)} on each.', 'bl': f'{n(many)} ta {name} bikri korle thakbe {m(total)}: protitay {m(net)}.',
                    'bn': f'{n(many)}টি {name} বিক্রি করলে থাকবে {m(total)}: প্রতিটিতে {m(net)}।'}[lang]
        return each
    return each if PRICE_ASK.search(text) and not SPENDING.search(re.sub(r'\bcosts?\b|খরচ', '', text)) else None


def cost_rows(db, ctx, ds, window):
    """[(note, amount)] for money that went out in a window."""
    from api.app.copilot.books import window_days
    start, end = window_days(window, ds.opening_on)
    rows = [e for e in ds.events if e.direction == 'outflow' and e.status == 'cleared' and start <= e.effective_on <= end]
    notes = owner.read_notes(db, ctx.business, {e.source_record_id for e in rows}) if rows else {}
    return [(' '.join(notes.get(e.source_record_id, '').split())[:60], e.amount_minor) for e in rows]


def cost(db, ctx, ds, text, p, lang, m):
    """What one kind of cost came to, in the owner's own word for it, or everything except that kind."""
    from api.app.chat.brain import HOW_TO, window_text
    groups = [g for g in COSTS if g.search(text)]
    if ctx.role != 'owner' or not groups or not SPENDING.search(text) or p.record_like or not (FIGURE.search(text) or p.question or EXCEPT.search(text)) \
            or HOW_TO.search(text) or understand.WHY.search(text) or owner.AFFORD.search(text) or COVER.search(text):
        return None
    without, said = bool(EXCEPT.search(text)), owner.note_word(text)
    if said and not without and any(said in note.lower() for note, _ in cost_rows(db, ctx, ds, p.window)):
        return None  # the owner's own word is in the note, and the spending answer quotes it
    rows = [r for r in cost_rows(db, ctx, ds, p.window) if any(g.search(r[0]) for g in groups) != without]
    when, totals = window_text(lang, p.window), {}
    for note, value in rows:
        note = note or {'en': 'No note', 'bl': 'Note nei', 'bn': 'নোট নেই'}[lang]
        totals[note] = totals.get(note, 0) + value
    if not rows:
        return {'en': f'No cost like that is noted {when}.', 'bl': f'{when[:1].upper() + when[1:]} emon kono khoroch-er note nei.', 'bn': f'{when} এমন কোনো খরচের নোট নেই।'}[lang]
    whole = m(sum(totals.values()))
    head = {'en': f'{"Other costs" if without else "That came to"} {when}: {whole}', 'bl': f'{when[:1].upper() + when[1:]} {"baki khoroch" if without else "ei khate khoroch"}: {whole}',
            'bn': f'{when} {"বাকি খরচ" if without else "এই খাতে খরচ"}: {whole}'}[lang]
    return '\n'.join([head, *(f'• {note}: {m(v)}' for note, v in sorted(totals.items(), key=lambda t: -t[1])[:6])])


def stranger(ds, names, named, vendors, text, figure, lang):
    """Say so when the person asked about is not in the books, instead of giving everyone's total."""
    if named or vendors or not figure and not BUSINESS_NAME.search(text):
        return None
    said = asked_name(text) or (lambda x: x[1] if x else '')(BUSINESS_NAME.search(text))
    if not said:
        return None
    known = ', '.join([*names.values(), *(supplier_name(v) for v in suppliers_of(ds))][:5])
    return {'en': f'“{said}” is not in your books as a customer or a supplier.' + (f' The names I have: {known}.' if known else ''),
            'bl': f'“{said}” name kono customer ba supplier apnar khatay nei.' + (f' Je name ache: {known}.' if known else ''),
            'bn': f'“{said}” নামে কোনো কাস্টমার বা সাপ্লায়ার আপনার খাতায় নেই।' + (f' যাদের নাম আছে: {known}।' if known else '')}[lang]


def parts(db, ctx, ds, text, lang, m, day):
    """Two or more figures in one message, each answered on its own line."""
    from api.app.chat.brain import answer_topic, top_list
    if NOT_A_LIST.search(text) or LEFT.search(text) and IF.search(text):
        return None
    windows = {q.window for q in map(understand.parse, PARTS.split(text))} - {None}
    out, window, kind = [], windows.pop() if len(windows) == 1 else None, None  # "income and expense this month" is one month for both
    for clause in PARTS.split(text):
        if not clause.strip():
            continue
        q = understand.parse(clause)
        window = q.window or window
        if NEXT_BILL.search(clause):
            lines = owner.bills(ds, 'first', lang, m, day).split('\n')
            told = {'en': 'Next bill: ', 'bl': 'Porer bill: ', 'bn': 'পরের বিল: '}[lang] + re.sub(r'^\S+\.\s*', '', lines[1]) if len(lines) > 1 else lines[0]
        elif DEBTOR.search(clause) and ctx.role == 'owner':
            told = ' '.join(top_list(db, ctx, 'receivables', lang, ds).split('\n')[:2]).replace(' • ', ' ')
        else:
            known = ('balance', 'income', 'expenses', 'payables', 'receivables')
            topic = q.topic if q.topic in known else None
            if not topic and q.topic is None and q.scores:  # "my cash" beside other figures is clear enough
                likely = max(q.scores, key=q.scores.get)
                topic = likely if likely in known and q.scores[likely] >= 2 else None
            if not topic and q.window and kind in ('income', 'expenses') and len(q.tokens) <= 4:
                topic = kind
            if not topic:
                continue
            kind = topic
            asked = {'payables': 'overdue_bills', 'receivables': 'overdue_receipts'}[topic] if q.overdue and topic in ('payables', 'receivables') else topic
            told = answer_topic(db, ctx, asked, window if topic in ('income', 'expenses') else None, lang, ds)[0].split('\n')[0]
        if told not in out:
            out.append(told)
    return '\n'.join('• ' + line for line in out) if len(out) > 1 else None


def day_window(text, today):
    """'t2026-12-13' for one past day, 'y2025' for a year, else None. "10 tarikhe" is the latest 10th that has been."""
    from api.app.voice_batch import MONTH_DAY, MONTHS, _norm
    plain = _norm(text)
    year = re.search(r'\b(?:in|during|for|of|year)\s+(20\d\d)\b(?!-)|(?<!\d)(20\d\d)\s*(?:sal\w*|saal\w*|সাল|এ(?![\u0980-\u09ff])|e\b|te\b)', plain)
    names = '|'.join(form for forms in MONTHS for form in forms)
    found = MONTH_DAY.search(plain)
    number, word = (int(found[1]), found[2]) if found else (None, None)
    if not found:
        found = re.search(rf'(?<![\w\u0980-\u09ff])({names})\s+(\d{{1,2}})(?!\d|,\d|\s*(?:ta|taka|tk|hajar|lakh))', plain)
        number, word = (int(found[2]), found[1]) if found else (None, None)
    if not found:
        found = re.search(r'\b(\d{1,2}) ?tarikh\w*|(\d{1,2}) ?তারিখ|\bon the (\d{1,2})(?:st|nd|rd|th)\b', plain)
        number = int(next(filter(None, found.groups()))) if found else None
    if number:
        month = next(i for i, forms in enumerate(MONTHS, 1) if word in forms) if word else None
        day = next((d for d in (today - timedelta(days=i) for i in range(366 if month else 31)) if d.day == number and month in (None, d.month)), None)
        return f't{day}' if day else None
    return 'y' + next(filter(None, year.groups())) if year else None
