"""Decisions an owner asks about, worked out by code: can I afford it, which bill first, where did the money go,
is this loan dearer than that one. Each answer uses the same forecast, radar and loan functions as the app's pages,
so the chat cannot disagree with them, and none of it needs a language model.
"""
import re
from datetime import date, timedelta
from fractions import Fraction

from api.app.chat import understand
from api.app.chat.understand import normalize, supplier_name
from api.app.accounts import today_bd
from api.app.hisab_hosted import MULTIPLIERS

UNIT = '|'.join(sorted(MULTIPLIERS, key=len, reverse=True))
AMOUNT = re.compile(rf'(?<![\d.])(\d[\d,]*(?:\.\d+)?)\s*({UNIT})?(?!\w|\s*%|\s*(?:days?|din|months?|mash|weeks?|years?|bochor|দিন|মাস|বছর))', re.I)
RATE = r'(\d{1,2}(?:\.\d+)?)\s*(?:%|percent|shotangsho|শতাংশ|পারসেন্ট)?\s*'
FLAT = re.compile(RATE + r'(?:interest\s*)?(?:flat|ফ্ল্যাট)', re.I)
PLAIN_RATE = re.compile(r'\b(?:loan|rin|borrow)\b.*?(\d{1,2}(?:\.\d+)?)\s*(?:%|percent)|(\d{1,2}(?:\.\d+)?)\s*(?:%|percent)(?=.*\b(?:loan|rin)\b)|(?:ঋণ|লোন).*?(\d{1,2}(?:\.\d+)?)\s*(?:%|শতাংশ)', re.I)
REDUCING = re.compile(RATE + r'(?:interest\s*)?(?:reducing|diminishing|declining|রিডিউসিং|ক্রমহ্রাসমান)', re.I)
TERM = re.compile(r'(\d{1,2})\s*(months?|mash|mas|মাস|years?|bochor|bosor|বছর)', re.I)

AFFORD = re.compile(r'\b(?:can i|could i|can we|should i|is it safe to)\b(?!.{0,30}\b(?:get|make|ask|have)\b.{0,20}\b(?:customers?|buyers?|clients?|them)\b).{0,30}\b(?:afford|buy|spend|pay|invest|order|withdraw)\b|\bafford\b'
                    r'|\b(?:kinte|khoroch korte|dite|tulte|order korte)\b.{0,12}\b(?:parbo|pari|parbo ki)\b|(?:কিনতে|খরচ করতে|দিতে|তুলতে) (?:পারব|পারবো|পারি)', re.I)
FIRST = re.compile(r'\b(?:bill|bills|supplier|suppliers|pay|whom)\b.{0,25}\b(?:first|urgent)\b|\b(?:kon|kar|kake)\b.{0,20}\bage\b'
                   r'|কোন বিল.{0,12}(?:আগে|প্রথমে)|কাকে আগে|কার বিল আগে', re.I)
DUE_SOON = re.compile(r'\b(?:bills?|payments?|dues?)\b.{0,25}\b(?:this week|next week|next 7 days|coming week|soon|ei shoptah\w*|ei saptah\w*)\b|\bupcoming bills?\b|\bsamne\w* .{0,10}bill|(?:এই সপ্তাহে|সামনে).{0,20}বিল', re.I)
COMPARE = re.compile(r'\b(?:compare|comparison|versus|vs|tulona|tulonay|better than|worse than|more than last)\b|তুলনা|চেয়ে (?:ভালো|খারাপ|বেশি|কম)', re.I)
TOP = re.compile(r'\b(?:biggest|largest|most|highest|top|where|kothay|kothai|(?:kon|kun) khate|kise|sobcheye|shobcheye|breakdown|category|categories)\b|সবচেয়ে|সবচেয়ে|কোথায়|কোথায়|কোন খাতে|কিসে', re.I)
ON = re.compile(r'\b(?:spend|spent|expense|expenses|cost|costs|paid)\b.{0,25}?\b(?:on|for)\s+(?:the |my )?([a-z][a-z ]{2,30}?)(?:\s+(?:this|last|in|so far|today|yesterday)\b|\W*$)', re.I)
SPENT_IN = re.compile(r'^\W*(?:(?:ei|goto|aj|ajke) ?(?:mash|mashe|shoptah\w*)? )?([a-zঀ-৿]{3,20})\s*(?:er jonno|e|te|এ|তে|র জন্য)?\s+(?:koto|কত)\s+(?:taka |টাকা )?(?:khoroch|khorch|খরচ)', re.I)

STAFF = re.compile(r'\b(?:employees?|staff|workers?|kormochari|karmochari|salar(?:y|ies)|wages|beton)\b|কর্মচারী|কর্মী|বেতন', re.I)
STAFF_ASK = re.compile(r'\b(?:who|list|how many|how much|koto|total|unpaid|baki|ke ke|kara)\b|কত|কে কে|কারা|তালিকা|বাকি', re.I)
RUNWAY = re.compile(r'\b(?:how (?:long|many (?:days|weeks|months))|koto ?din)\b.{0,40}\b(?:last|survive|run|cholbe|cholte|tikbo|tikbe)\b|\brunway\b'
                    r'|\b(?:no|without|zero) sales\b|\bbikri (?:bondho|na) (?:hole|thakle|hoile)\b|কত ?দিন.{0,20}(?:চলবে|চলতে|টিকব)|বিক্রি (?:বন্ধ|না) হলে', re.I)
CALL = re.compile(r'\b(?:which|kon) customers?\b.{0,30}\b(?:risk\w*|jhuki\w*)\b|\b(?:who|whom|which customer)\b.{0,25}\b(?:call|chase|remind|phone|follow up)\b|\b(?:kake|kon customer)\b.{0,20}\b(?:phone|call|tagada)\b'
                  r'|(?:কাকে|কোন কাস্টমার).{0,20}(?:ফোন|কল|তাগাদা)|(?:কার কাছে|কাকে).{0,20}আগে.{0,12}(?:টাকা )?চাই|\bkar kache\b.{0,14}\b(?:age|prothome)\b.{0,14}\bcha\w+\b'
                  r'|\b(?:who|which customers?)\b.{0,20}\bpays? late\b|\b(?:ke|kon customer)\b.{0,20}\bderi(?:te)? (?:kore|dey|dei|de)\b|(?:^|\s)(?:কে|কারা|কোন কাস্টমার).{0,20}দেরি(?:তে)? (?:করে|দেয়|দেয়)', re.I)
CAUSE = re.compile(r'\b(?:why|keno|reason)\b|কেন', re.I)
MOVED = re.compile(r'\b(?:cash|taka|balance|money|expenses?|khoroch|spending|costs?)\b.{0,30}\b(?:down|low|less|lower|drop\w*|fall\w*|fell|up|more|high\w*|increase\w*|kom\w*|beshi|bar\w*)\b'
                   r'|\b(?:kom|beshi)\b.{0,20}\b(?:cash|taka|khoroch)\b|(?:নগদ|টাকা|খরচ).{0,20}(?:কম|বেশি|বেড়ে|বাড়)', re.I)


AHEAD = re.compile(r'\b(?:will|going to|thakbe|jabe|hobe|pabo|porbe)\b|থাকবে|যাবে|হবে|পড়বে|পড়বে', re.I)
CASH = re.compile(r'\b(?:cash|taka|balance|money|hate)\b|নগদ|টাকা|ব্যালেন্স|হাতে', re.I)
BORROWED = re.compile(r'\b(?:loan|rin|flat|interest|sud|kisti)\b|ঋণ|লোন|সুদ|কিস্তি', re.I)
TOMORROW = re.compile(r'\b(?:tomorrow|agamikal|kal|kalke)\b|আগামীকাল|কাল(?:কে)?(?![\w\u0980-\u09ff])', re.I)
DAY_AFTER = re.compile(r'\b(?:porshu|day after tomorrow)\b|পরশু', re.I)
WHO_PAYS = re.compile(r'\b(?:ke|kara|ke ke)\b.{0,15}\btaka (?:dibe|debe|diben)\b|\bwho (?:will|is going to) pay\b(?! for)|(?:^|\s)(?:কে|কারা).{0,15}টাকা (?:দেবে|দিবে|দেবেন)', re.I)
COMING = re.compile(r'\b(?:koto|kto) (?:taka )?(?:ashbe|asbe|pabo)\b|\bhow much\b.{0,25}\b(?:come in|coming in|receive|collect)\b|কত (?:টাকা )?(?:আসবে|পাব(?!ে))', re.I)
MONTH_WORD = re.compile(r'\b(?:month|mash\w*|mas|30)\b|মাস|৩০', re.I)
ON_DAY = re.compile(r'\b(\d{1,2}) ?(?:tarikh\w*|date)\b|(\d{1,2}) ?তারিখ|\bon the (\d{1,2})(?:st|nd|rd|th)\b', re.I)


def asked_day(text, today):
    """The coming day a cash question names ("19 tarikhe", "25 Dec"), up to 30 days ahead. None when there is none."""
    from api.app.voice_batch import MONTH_DAY, MONTHS, _norm
    if DAY_AFTER.search(text) or TOMORROW.search(text):
        return today + timedelta(days=2 if DAY_AFTER.search(text) else 1)
    plain = normalize_percent(text)
    named, found = MONTH_DAY.search(_norm(plain)), ON_DAY.search(plain)
    month = next(i for i, forms in enumerate(MONTHS, 1) if named[2] in forms) if named else None
    number = int(named[1]) if named else int(next(filter(None, found.groups()))) if found else None
    return next((d for d in (today + timedelta(days=i) for i in range(1, 31)) if d.day == number and month in (None, d.month)), None)


# Decisions that name cash only in passing ("which loan fits my cash flow?"). They are asked before the topic words are weighed.
LOANS = re.compile(r'\b(?:loans?|borrow\w*|rin)\b|ঋণ|লোন', re.I)
FITS = re.compile(r'\b(?:which|fits?|suits?|right|best|should|can (?:i|we)|could (?:i|we)|afford|how much|need|uchit|konta|kon|parbo|pari|nibo|nebo|koto|bhalo|valo|dorkar)\b'
                  r'|কোন|উচিত|পারি|পারব|নেব|নিব|কত|ভালো|দরকার', re.I)
LOAN_FACT = re.compile(r'\b(?:schemes?|papers?|documents?|kagoj\w*|apply|interest|rates?|flat|reducing|sud|compare|kivabe|kibhabe|how (?:do|to)|where|kothay|why|keno|repay|difference|mean\w*)\b'
                       r'|কাগজ|সুদ|কীভাবে|কিভাবে|কোথায়|কোথায়|কেন|পার্থক্য|%', re.I)
PLAN = re.compile(r'\b(?:increase|improve|raise|grow|boost|fix)\b.{0,20}\b(?:cash|money in hand|balance)\b|\b(?:cash|nogod)\b.{0,20}\b(?:barabo|barate|barano|baray)\b'
                  r'|\bwhat (?:should|do|must) i do (?:today|first|now|this week)\b|\b(?:aj|ajke) (?:ki|ki ki) (?:kora|korbo|korte)\b'
                  r'|(?:নগদ|ক্যাশ).{0,15}বা(?:\u09dc|\u09a1\u09bc)া|আজ(?:কে)? (?:কী|কি)(?: কী| কি)? কর', re.I)
HEALTHY = re.compile(r'\bcash ?flow\b.{0,15}\b(?:healthy|good|ok|okay|fine|bad|bhalo|valo|kemon|kharap)\b|\bhow is my cash ?flow\b|নগদ প্রবাহ.{0,10}(?:কেমন|ভালো|ঠিক)', re.I)
HIRE = re.compile(r'\b(?:can|could|should|may) (?:i|we) (?:hire|recruit|employ)\b|\bhire (?:another|one more|a new|more)\b|\b(?:notun |ar ekjon |aro ekjon )(?:lok|kormochari|karmochari) (?:rakh|nite|nib|neb)\w*'
                  r'|(?:নতুন|আরেকজন|আর একজন) (?:লোক|কর্মচারী).{0,12}(?:রাখ|নিতে|নেব|নিব)', re.I)


GONE = re.compile(r'\bwhere (?:does|did|do|has|is) .{0,20}\b(?:cash|money)\b.{0,10}\b(?:go|gone|going)\b|\b(?:cash|taka) kothay (?:gelo|geche|jay|jacche)\b|টাকা কোথা.{1,2} (?:গেল|যা)', re.I)


def decision(text, p):
    """A loan, a new worker, "how do I raise my cash?" or "is my cash flow healthy?", else None."""
    if p.small_talk or p.record_like:
        return None
    if LOANS.search(text) and FITS.search(text) and not LOAN_FACT.search(text) and not PLAIN_RATE.search(normalize_percent(text)):
        return 'borrow'
    return 'hire' if HIRE.search(text) else 'plan' if PLAN.search(text) else 'health' if HEALTHY.search(text) else None


def wants(text, p):
    """Which of these questions the message asks, or None."""
    flat = FLAT.search(normalize_percent(text))
    if flat:
        return 'loan'
    if p.record_like and not p.question:
        return None
    if PLAIN_RATE.search(normalize_percent(text)) and not REDUCING.search(normalize_percent(text)):
        return 'loan'
    if RUNWAY.search(text):
        return 'runway'
    if GONE.search(text):
        return 'spent'
    if WHO_PAYS.search(text) or COMING.search(text) and not p.record_like and not named_customer(text):
        return 'coming'
    if CALL.search(text):
        return 'call'
    if STAFF.search(text) and STAFF_ASK.search(text) and not AFFORD.search(text) and not p.low_point and not TOP.search(text) and not ON.search(text):
        return 'staff'
    if CAUSE.search(text) and MOVED.search(text) and (p.window or CASH.search(text) and not BORROWED.search(text) and not understand.PROFIT.search(text)):
        if not p.window and AHEAD.search(text):  # "why will my cash fall?" is about the days ahead
            return 'low'
        p.window = p.window or 'this_month'
        return 'cause'
    if CASH.search(text) and AHEAD.search(text) and not BORROWED.search(text) and not AFFORD.search(text) and not amount_before_day(text) \
            and asked_day(text, today_bd()):
        return 'on_day'
    if FIRST.search(text) and (p.topic in (None, 'payables') or 'age' in p.tokens):
        return 'first'
    if AFFORD.search(text):
        return 'afford' if amount(text) else 'low'
    if DUE_SOON.search(text):
        return 'due'
    if COMPARE.search(text) and (p.window or {'month', 'mash', 'mas', 'মাস', 'মাসের'} & set(p.tokens)):
        return 'compare'
    if p.scores.get('expenses', 0) >= 3 and p.topic in (None, 'expenses') and (TOP.search(text) or note_word(text)):
        return 'spent'
    return None


def named_customer(text):
    """"Karim er kache koto pabo?" is about what one person owes, and the customer answer has it."""
    return bool(re.search(r'\b(?:er|theke|from|kache)\b|কাছে|থেকে', text, re.I))


def amount_before_day(text):
    """A sum beside the date ("25 tarikhe 5000 taka dite hobe") is a payment to plan, not a question about the balance."""
    rest = ON_DAY.sub(' ', normalize_percent(text))
    value = amount(rest)
    return value is not None and value > 31


def normalize_percent(text):
    return text.translate(understand.BANGLA_DIGITS)


def amount(text):
    """The money in a question in whole units: "2 lakh" is 200000. None when there is none."""
    found = AMOUNT.search(normalize_percent(text))
    if not found:  # "dui lakh", "দেড় হাজার"
        from api.app.voice_batch import spoken_amounts
        said = [value for value in spoken_amounts(text) if value >= 100]
        return Fraction(str(said[0])) if len(said) == 1 else None
    try:
        value = Fraction(found[1].replace(',', '')) * MULTIPLIERS.get((found[2] or '').lower(), 1)
    except (ValueError, ZeroDivisionError):
        return None
    return value if 1 <= value <= 10 ** 10 else None


def note_word(text):
    found = ON.search(text) or SPENT_IN.search(text)
    word = normalize(found[1]) if found else ''
    return '' if any(w in understand.NOT_A_NOTE or re.sub('(?:ের|ে|er|e)$', '', w) in understand.NOT_A_NOTE for w in word.split()) else word


def reserve_of(db, business):
    row = db.execute('SELECT reserve_minor FROM security_policies WHERE business_id=?', (business,)).fetchone()
    return row[0] if row else 0


def paths(db, business, ds, spend=0):
    """The next 30 days twice: if every customer pays on the due date, and at each customer's usual pace."""
    from api.app.contracts import ScenarioRequest
    from api.app.services.finance import CashAdjustment, project_cashflow
    from api.app.services.radar import expected
    from api.app.services.receivables import ExpectedReceipt, open_receipts
    reserve = reserve_of(db, business)
    ask = ScenarioRequest(as_of=ds.as_of, horizon_days=30, reserve_minor=reserve)
    extra = [CashAdjustment(ds.as_of + timedelta(days=1), 'outflow', spend, 'question')] if spend else []
    items = expected(db, business, ds, ds.as_of)
    usual = [ExpectedReceipt(i['receivable_id'], date.fromisoformat(i['expected_on']), i['amount_minor']) for i in items if i['status'] != 'doubtful']
    return project_cashflow(ds, ask, open_receipts(db, business), extra), project_cashflow(ds, ask, usual, extra), reserve


def lowest(path):
    return min(path['days'], key=lambda d: d['projected_balance_minor'])


def low_point(db, business, ds, lang):
    """When cash first drops below the reserve in the next 30 days, and the lowest day, in both outlooks."""
    m, day = formatters(ds, lang)
    on_time, usual, reserve = paths(db, business, ds)
    low = lowest(usual)
    line = {'en': f'The lowest point in the next 30 days is {m(low["projected_balance_minor"])} on {day(low["date"])}.',
            'bl': f'Agami 30 dine sobcheye kom thakbe {m(low["projected_balance_minor"])}, {day(low["date"])} e.',
            'bn': f'আগামী ৩০ দিনে সবচেয়ে কম থাকবে {m(low["projected_balance_minor"])}, {day(low["date"])}।'}[lang]
    first = usual['first_shortfall_on']
    under = {'en': f'falls below your reserve of {m(reserve)}' if reserve else 'falls below zero', 'bl': f'apnar reserve {m(reserve)} er niche nambe' if reserve else 'shunner niche nambe',
             'bn': f'আপনার নিরাপদ সীমা {m(reserve)}-এর নিচে নামবে' if reserve else 'শূন্যের নিচে নামবে'}[lang]
    if not first:
        return {'en': 'If nothing changes, cash stays above your reserve. ', 'bl': 'Kichu na bodlale cash reserve er niche nambe na. ',
                'bn': 'কিছু না বদলালে নগদ নিরাপদ সীমার নিচে নামবে না। '}[lang] + line
    if not on_time['first_shortfall_on']:
        return {'en': f'Cash is enough only if every customer pays on the due date. At their usual pace it {under} on {day(first)}. ',
                'bl': f'Sob customer thik tarikhe dile cash cholbe. Kintu tara shadharonoto jemon deri kore, tate {day(first)} e cash {under}. ',
                'bn': f'সব কাস্টমার ঠিক তারিখে টাকা দিলে নগদ চলবে। কিন্তু তারা সাধারণত যেমন দেরি করে, তাতে {day(first)} নগদ {under}। '}[lang] + line
    return {'en': f'If nothing changes, cash {under} on {day(first)}. ',
            'bl': f'Kichu na bodlale {day(first)} e cash {under}. ',
            'bn': f'কিছু না বদলালে {day(first)} নগদ {under}। '}[lang] + line



def room(db, ctx, ds, lang, m, kind):
    """What an average month leaves, and so how large a new instalment or wage can be. The same figures as the lender's page."""
    from api.app import read_cache
    from api.app.chat.brain import count
    credit = read_cache.books(db, ctx.business)[0]['credit']
    left, most = credit['average_monthly_surplus_minor'], credit['suggested_max_instalment_minor']
    ahead = low_point(db, ctx.business, ds, lang)
    if most is None:
        figures = {'en': 'Your books do not yet have enough full months to work out a safe monthly amount. Keep recording sales and costs.',
                   'bl': 'Mashe koto taka nirapod, ta ber korar moto puro mash ekhono khatay nei. Bikri ar khoroch likhte thakun.',
                   'bn': 'মাসে কত টাকা নিরাপদ, তা বের করার মতো পুরো মাস এখনো খাতায় নেই। বিক্রি আর খরচ লিখতে থাকুন।'}[lang]
    elif left <= 0:
        figures = {'en': f'An average month spends {m(-left)} more than it brings in, so there is no room for a new monthly cost yet.',
                   'bl': f'Gor mashe ayer cheye {m(-left)} beshi khoroch hoy, tai notun mashik khoroch-er jayga ekhono nei.',
                   'bn': f'গড় মাসে আয়ের চেয়ে {m(-left)} বেশি খরচ হয়, তাই নতুন মাসিক খরচের জায়গা এখনো নেই।'}[lang]
    elif kind == 'borrow':
        figures = {'en': f'An average month leaves {m(left)}. Keep all loan instalments together at {m(most)} a month or less ({count(40, lang)}% of that).',
                   'bl': f'Gor mashe hate thake {m(left)}. Sob loan-er kisti mile mashe {m(most)} ba tar kom rakhun (er {count(40, lang)}%).',
                   'bn': f'গড় মাসে হাতে থাকে {m(left)}। সব ঋণের কিস্তি মিলে মাসে {m(most)} বা তার কম রাখুন (এর {count(40, lang)}%)।'}[lang]
    else:
        figures = {'en': f'An average month leaves {m(left)}.', 'bl': f'Gor mashe hate thake {m(left)}.', 'bn': f'গড় মাসে হাতে থাকে {m(left)}।'}[lang]
        if kind == 'hire':
            figures += {'en': ' The new wage has to fit inside that every month.', 'bl': ' Notun beton proti mashe er bhetore thakte hobe.', 'bn': ' নতুন বেতন প্রতি মাসে এর ভেতরে থাকতে হবে।'}[lang]
    if kind != 'borrow':
        return figures + '\n' + ahead
    offers = {'en': 'I can name the right loan only after I see the offers. Open Loans and enter each one: Capzoryx checks the instalments against your cash and shows the true yearly cost with fees.',
              'bl': 'Offer na dekhe kon loan thik ta bola jay na. Loans page-e protita offer likhun: Capzoryx kisti apnar cash-er shathe miliye dekhbe ar fee shoho ashol bochhorik khoroch dekhabe.',
              'bn': 'অফার না দেখে কোন ঋণ ঠিক তা বলা যায় না। Loans পেজে প্রতিটা অফার লিখুন: Capzoryx কিস্তি আপনার নগদের সাথে মিলিয়ে দেখবে আর ফি সহ আসল বার্ষিক খরচ দেখাবে।'}[lang]
    return '\n'.join([figures, ahead, offers])


def plan(db, ctx, ds, lang, m, day):
    """What to do next for cash, in the order that costs least: collect, then pay by date, then hold back, and borrow last."""
    last = {'en': 'Put off spending that can wait. Borrow last, because only a loan has a cost that stays.', 'bl': 'Je khoroch pore korleo chole, ta pichiye din. Loan sobar sheshe, karon shudhu loan-er khoroch theke jay.',
            'bn': 'যে খরচ পরে করলেও চলে, তা পিছিয়ে দিন। ঋণ সবার শেষে, কারণ শুধু ঋণের খরচ থেকে যায়।'}[lang]
    return '\n\n'.join(x for x in (low_point(db, ctx.business, ds, lang), call(db, ctx, ds, lang, m, day), bills(ds, 'first', lang, m, day), last) if x)


def on_day(db, business, ds, when, lang, m, day):
    """The expected cash on one coming day, at each customer's usual pace."""
    if when is None:
        return low_point(db, business, ds, lang)
    _, usual, reserve = paths(db, business, ds)
    there = next(d for d in usual['days'] if d['date'] == str(when))
    left = there['projected_balance_minor']
    told = {'en': f'If nothing changes, you should have about {m(left)} on {day(when)}.', 'bl': f'Kichu na bodlale {day(when)} e apnar hate praye {m(left)} thakbe.',
            'bn': f'কিছু না বদলালে {day(when)} আপনার হাতে প্রায় {m(left)} থাকবে।'}[lang]
    if left >= reserve:
        return told
    return told + {'en': f' That is {m(reserve - left)} below your safe limit.', 'bl': f' Eta nirapod shimar {m(reserve - left)} niche.',
                   'bn': f' এটা আপনার নিরাপদ সীমার {m(reserve - left)} নিচে।'}[lang]


def late_note(db, business, ds, lang, horizon):
    """One extra line under a forecast figure when customers' usual pace would break it. Empty otherwise."""
    m, day = formatters(ds, lang)
    on_time, usual, reserve = paths(db, business, ds)
    last = str(ds.as_of + timedelta(days=horizon))
    first = usual['first_shortfall_on']
    if not first or first > last or on_time['first_shortfall_on'] == first:
        return ''
    gap = m(next(d for d in usual['days'] if d['date'] == first)['shortfall_minor'])
    return '\n' + {'en': f'That counts every customer paying on the due date. At their usual pace you would be {gap} short on {day(first)}.',
                   'bl': f'Eta sob customer thik tarikhe dile. Tara shadharonoto jemon deri kore, tate {day(first)} e {gap} kom porbe.',
                   'bn': f'এটা সব কাস্টমার ঠিক তারিখে দিলে। তারা সাধারণত যেমন দেরি করে, তাতে {day(first)} {gap} কম পড়বে।'}[lang]


def formatters(ds, lang):
    from api.app.chat.brain import day_label, money
    return (lambda minor: money(minor, ds.currency, lang)), \
        (lambda value: day_label(value if isinstance(value, date) else date.fromisoformat(value), lang))


def answer(db, ctx, text, p, lang, ds, kind):
    if kind == 'loan':
        return loan(text, lang)
    m, day = formatters(ds, lang)
    if kind == 'low':
        return low_point(db, ctx.business, ds, lang)
    if kind in ('borrow', 'hire', 'health'):
        return room(db, ctx, ds, lang, m, kind)
    if kind == 'plan':
        return plan(db, ctx, ds, lang, m, day)
    if kind == 'on_day':
        return on_day(db, ctx.business, ds, asked_day(text, ds.as_of), lang, m, day)
    if kind == 'afford':
        return afford(db, ctx.business, ds, amount(text), lang, m, day)
    if kind in ('first', 'due'):
        return bills(ds, kind, lang, m, day)
    if kind == 'compare':
        return compare(ds, lang, m)
    if kind == 'runway':
        return runway(db, ctx.business, ds, lang, m)
    if kind == 'coming':
        return coming(db, ctx, ds, text, lang, m, day)
    if kind == 'call':
        return call(db, ctx, ds, lang, m, day)
    if kind == 'staff':
        return staff(db, ctx, lang, m)
    if kind == 'cause':
        return cause(db, ctx, ds, text, p, lang, m)
    return spent(db, ctx, ds, text, p, lang, m)


def runway(db, business, ds, lang, m):
    """How long today's cash covers the usual daily spending if no money comes in. Uses the last 90 days, or fewer for new books."""
    from api.app.chat.brain import count, figure
    out = [e for e in ds.events if e.direction == 'outflow' and e.status == 'cleared' and ds.as_of - timedelta(days=90) < e.effective_on <= ds.as_of]
    span = min(90, (ds.as_of - min((e.effective_on for e in out), default=ds.as_of)).days + 1)
    cash, spend = figure(db, business, 'balance', None, ds)['amount_minor'], sum(e.amount_minor for e in out)
    big = max((e.amount_minor for e in out), default=0)
    once = big if len(out) > 3 and big * 5 > spend * 2 else 0  # one machine is not a daily cost
    spend -= once
    if not spend or span < 14:
        return {'en': 'I need at least two weeks of expenses to work that out. Keep recording what you spend.',
                'bl': 'Eta ber korte ontoto dui shoptaher khoroch lage. Khoroch likhte thakun.', 'bn': 'এটা বের করতে অন্তত দুই সপ্তাহের খরচ লাগে। খরচ লিখতে থাকুন।'}[lang]
    owed = sum(b.amount_minor for b in ds.invoices if b.status == 'open')
    each, days, left = spend // span // 100 * 100, max(0, cash) * span // spend, max(0, cash - owed) * span // spend
    n, rest, back = count(days, lang), count(left, lang), count(span, lang)
    text = {'en': f'With no sales at all, {m(cash)} covers about {n} days. You spent about {m(each)} a day over the last {back} days.',
            'bl': f'Kono bikri na hole {m(cash)} diye pray {n} din cholbe. Goto {back} dine din-e gore {m(each)} khoroch hoyeche.',
            'bn': f'কোনো বিক্রি না হলে {m(cash)} দিয়ে প্রায় {n} দিন চলবে। গত {back} দিনে দিনে গড়ে {m(each)} খরচ হয়েছে।'}[lang]
    if once:
        text += {'en': f' One large payment of {m(once)} is left out of that average.', 'bl': f' Ekbar-er boro khoroch {m(once)} ei gore dhora hoy ni.',
                 'bn': f' একবারের বড় খরচ {m(once)} এই গড়ে ধরা হয়নি।'}[lang]
    if not owed:
        return text
    if cash <= owed:
        return text + {'en': f' Open supplier bills of {m(owed)} are more than the cash you have.', 'bl': f' Kintu supplier-der khola bill {m(owed)}, ja hater cash er cheye beshi.',
                       'bn': f' কিন্তু সাপ্লায়ারদের খোলা বিল {m(owed)}, যা হাতের নগদের চেয়ে বেশি।'}[lang]
    return text + {'en': f' If you also pay the open supplier bills of {m(owed)}, it covers about {rest} days.',
                   'bl': f' Supplier-der khola bill {m(owed)} shodh korle cholbe pray {rest} din.',
                   'bn': f' সাপ্লায়ারদের খোলা বিল {m(owed)} শোধ করলে চলবে প্রায় {rest} দিন।'}[lang]


def coming(db, ctx, ds, text, lang, m, day):
    """Who should pay and when: tomorrow, this week or the next 30 days, at each customer's usual pace."""
    from api.app.chat.brain import count
    from api.app.receivables import customer_book
    from api.app.services.radar import expected
    if ctx.role != 'owner':
        return None
    when = asked_day(text, ds.as_of)
    last = when or ds.as_of + timedelta(days=30 if MONTH_WORD.search(text) else 7)
    rows = sorted((i['expected_on'], i['customer_id'], i['amount_minor']) for i in expected(db, ctx.business, ds, ds.as_of) if i['status'] != 'doubtful')
    names = {c['id']: c['name'] for c in customer_book(db, ctx.business)['customers'] if c['name']}
    soon = [r for r in rows if (r[0] == str(when) if when else r[0] <= str(last))]
    if not soon:
        nobody = {'en': f'No customer payment is expected {"on" if when else "by"} {day(last)}.', 'bl': f'{day(last)} {"e" if when else "er moddhe"} kono customer-er taka ashar kotha nei.',
                  'bn': f'{day(last)} {"তারিখে" if when else "তারিখের মধ্যে"} কোনো কাস্টমারের টাকা আসার কথা নেই।'}[lang]
        if not rows:
            return nobody
        next_one = rows[0]
        return nobody + {'en': f' Next: {names.get(next_one[1], "?")}, {m(next_one[2])}, about {day(next_one[0])}.', 'bl': f' Er por: {names.get(next_one[1], "?")}, {m(next_one[2])}, praye {day(next_one[0])}.',
                         'bn': f' এরপর: {names.get(next_one[1], "?")}, {m(next_one[2])}, প্রায় {day(next_one[0])}।'}[lang]
    total = m(sum(r[2] for r in soon))
    head = {'en': f'About {total} should come in {"on" if when else "by"} {day(last)}, if customers pay as they usually do:', 'bl': f'{day(last)} {"e" if when else "er moddhe"} praye {total} ashar kotha, customer-ra jemon dey temon dile:',
            'bn': f'{day(last)} {"তারিখে" if when else "তারিখের মধ্যে"} প্রায় {total} আসার কথা, কাস্টমাররা যেমন দেন তেমন দিলে:'}[lang]
    return '\n'.join([head, *(f'{count(n, lang)}. {names.get(r[1], "?")}: {m(r[2])} · {day(r[0])}' for n, r in enumerate(soon[:5], 1))])


def call(db, ctx, ds, lang, m, day):
    """Which customer to chase first: money already late, then money that will probably come late, the larger first."""
    from api.app.receivables import customer_book
    from api.app.services.radar import expected
    if ctx.role != 'owner':
        return None
    names = {c['id']: c['name'] for c in customer_book(db, ctx.business)['customers'] if c['name']}
    people = {}
    for i in expected(db, ctx.business, ds, ds.as_of):
        due, likely = date.fromisoformat(i['due_on']), date.fromisoformat(i['expected_on'])
        late = due < ds.as_of
        if late or likely > due:
            seen = people.setdefault(i['customer_id'], [False, 0, due, likely])
            people[i['customer_id']] = [seen[0] or late, seen[1] + i['amount_minor'], min(seen[2], due), max(seen[3], likely)]
    rows = sorted(people.items(), key=lambda r: (not r[1][0], -r[1][1]))[:3]
    if not rows:
        return {'en': 'Nobody is late, and no open invoice looks likely to be. No call is needed today.', 'bl': 'Keu deri koreni, ar deri howar moto khola invoice o nei. Aj phone korar dorkar nei.',
                'bn': 'কেউ দেরি করেনি, আর দেরি হওয়ার মতো খোলা ইনভয়েসও নেই। আজ ফোন করার দরকার নেই।'}[lang]
    from api.app.chat.brain import count
    head = {'en': 'Call in this order:', 'bl': 'Ei krome phone korun:', 'bn': 'এই ক্রমে ফোন করুন:'}[lang]
    lines = []
    for n, (who, (late, owed, due, likely)) in enumerate(rows, 1):
        why = {'en': f'overdue since {day(due)}' if late else f'due {day(due)}, but usually pays late, so expect about {day(likely)}',
               'bl': f'{day(due)} theke bokeya' if late else f'tarikh {day(due)}, kintu shadharonoto deri kore, asha kora jay {day(likely)}',
               'bn': f'{day(due)} থেকে বকেয়া' if late else f'তারিখ {day(due)}, কিন্তু সাধারণত দেরি করে, আশা করা যায় {day(likely)}'}[lang]
        lines.append(f'{count(n, lang)}. {names.get(who, "?")}: {m(owed)} · {why}')
    return '\n'.join([head, *lines])


def staff(db, ctx, lang, m):
    """Who is on the payroll and what is still unpaid this month. Owner only, like the Salaries page."""
    from api.app import payroll
    from api.app.accounts import today_bd
    from api.app.chat.brain import count
    if ctx.role != 'owner':
        return {'en': 'Only the owner can see payroll.', 'bl': 'Beton er hisab shudhu owner dekhte paren.', 'bn': 'বেতনের হিসাব শুধু মালিক দেখতে পারেন।'}[lang]
    people = [e for e in payroll.employees(db, ctx.business) if e['status'] == 'active']
    if not people:
        return {'en': 'No employee is on the Salaries page yet. Open Salaries → Add employee, and I can answer this.',
                'bl': 'Salaries page-e ekhono kono kormochari nei. Salaries → Add employee diye jog korun, tarpor ami bolte parbo.',
                'bn': 'Salaries পেজে এখনো কোনো কর্মচারী নেই। Salaries → Add employee দিয়ে যোগ করুন, তারপর আমি বলতে পারব।'}[lang]
    paid = {r[0] for r in db.execute("SELECT employee_id FROM payroll_payments WHERE business_id=? AND period=? AND kind='salary'", (ctx.business, str(today_bd())[:7])).fetchall()}
    total, due = sum(e['salary_minor'] for e in people), sum(e['salary_minor'] for e in people if e['id'] not in paid)
    n = count(len(people), lang)
    head = {'en': f'{n} active {"employee" if len(people) == 1 else "employees"}, {m(total)} a month. Still to pay this month: {m(due)}.',
            'bl': f'{n} jon kormochari, mashe mot beton {m(total)}. Ei mashe dite baki {m(due)}.',
            'bn': f'{n} জন কর্মচারী, মাসে মোট বেতন {m(total)}। এই মাসে দিতে বাকি {m(due)}।'}[lang]
    done = {'en': 'paid', 'bl': 'deya hoyeche', 'bn': 'দেওয়া হয়েছে'}[lang]
    return '\n'.join([head] + [f'• {e["name"]}: {m(e["salary_minor"])}' + (f' · {done}' if e['id'] in paid else '') for e in people[:8]])


def cause(db, ctx, ds, text, p, lang, m):
    """Why cash moved in a period: what came in, what went out and the biggest costs. The reasons come from the entries, not a guess."""
    from api.app.chat.brain import window_text
    from api.app.copilot.books import window_days
    start, end = window_days(p.window, ds.opening_on)
    came, went = (sum(e.amount_minor for e in ds.events if e.direction == d and e.status == 'cleared' and start <= e.effective_on <= end) for d in ('inflow', 'outflow'))
    if not came and not went and p.window == 'this_month':  # early in the month the answer is in the month before
        p.window = 'last_month'
        return cause(db, ctx, ds, text, p, lang, m)
    when, gap = window_text(lang, p.window), came - went
    head = {'en': f'Money in {when} was {m(came)} and money out was {m(went)}, so cash went {"up" if gap >= 0 else "down"} by {m(abs(gap))}.',
            'bl': f'{when.capitalize()} esheche {m(came)} ar khoroch {m(went)}, tai cash {m(abs(gap))} {"bereche" if gap >= 0 else "komeche"}.',
            'bn': f'{when} এসেছে {m(came)} আর খরচ {m(went)}, তাই নগদ {m(abs(gap))} {"বেড়েছে" if gap >= 0 else "কমেছে"}।'}[lang]
    return head + ('\n' + spent(db, ctx, ds, '', p, lang, m) if went and ctx.role == 'owner' else '')


def afford(db, business, ds, value, lang, m, day):
    from api.app.currencies import scale
    spend = int(value * scale(ds.currency))
    _, before, reserve = paths(db, business, ds)
    _, after, _ = paths(db, business, ds, spend)
    low, safe = lowest(after), max(0, lowest(before)['projected_balance_minor'] - reserve)
    cost = m(spend)
    if not after['first_shortfall_on']:
        return {'en': f'Yes. After spending {cost} tomorrow, the lowest point in the next 30 days would be {m(low["projected_balance_minor"])} on {day(low["date"])}, still above your reserve.',
                'bl': f'Hya. Kal {cost} khoroch korle agami 30 dine sobcheye kom thakbe {m(low["projected_balance_minor"])}, {day(low["date"])} e. Reserve er upore thakbe.',
                'bn': f'হ্যাঁ। কাল {cost} খরচ করলে আগামী ৩০ দিনে সবচেয়ে কম থাকবে {m(low["projected_balance_minor"])}, {day(low["date"])}। নিরাপদ সীমার উপরেই থাকবে।'}[lang]
    start = day(after['first_shortfall_on'])
    head = {'en': f'Not safely. Spending {cost} tomorrow would take cash below your reserve on {start}.',
            'bl': f'Ekhon jhuki ache. Kal {cost} khoroch korle {start} e cash reserve er niche nambe.',
            'bn': f'এখন ঝুঁকি আছে। কাল {cost} খরচ করলে {start} নগদ নিরাপদ সীমার নিচে নামবে।'}[lang]
    if before['first_shortfall_on']:
        tail = {'en': 'Cash is already set to run short in the next 30 days at your customers\' usual pace, so close that gap first.',
                'bl': 'Customer ra jemon deri kore, tate agami 30 dine emnitei cash kom porbe. Age oi ghatti purun korun.',
                'bn': 'কাস্টমাররা যেমন দেরি করে, তাতে আগামী ৩০ দিনে এমনিতেই নগদ কম পড়বে। আগে সেই ঘাটতি পূরণ করুন।'}[lang]
    else:
        tail = {'en': f'You could spend up to {m(safe)} and stay above it, or wait until the next customer pays.',
                'bl': f'{m(safe)} porjonto khoroch korle reserve thik thakbe. Na hole porer customer er taka asha porjonto opekkha korun.',
                'bn': f'{m(safe)} পর্যন্ত খরচ করলে নিরাপদ সীমা ঠিক থাকবে। না হলে পরের কাস্টমারের টাকা আসা পর্যন্ত অপেক্ষা করুন।'}[lang]
    return head + ' ' + tail


def bills(ds, kind, lang, m, day):
    from api.app.chat.links import open_bills
    rows = open_bills(ds)
    if kind == 'due':
        rows = [b for b in rows if b.due_on <= ds.as_of + timedelta(days=7)]
    if not rows:
        return {'en': 'No supplier bill is due in the next 7 days.' if kind == 'due' else 'No open supplier bills.',
                'bl': 'Agami 7 dine kono bill dite hobe na.' if kind == 'due' else 'Kono khola bill nei.',
                'bn': 'আগামী ৭ দিনে কোনো বিল দিতে হবে না।' if kind == 'due' else 'কোনো খোলা বিল নেই।'}[lang]
    late = {'en': 'overdue since', 'bl': 'meyad shesh', 'bn': 'মেয়াদ শেষ'}[lang]
    due = {'en': 'due', 'bl': 'tarikh', 'bn': 'তারিখ'}[lang]
    head = ({'en': f'{m(sum(b.amount_minor for b in rows))} is due in the next 7 days, overdue bills included:',
             'bl': f'Agami 7 dine dite hobe {m(sum(b.amount_minor for b in rows))} (bokeya shoho):',
             'bn': f'আগামী ৭ দিনে দিতে হবে {m(sum(b.amount_minor for b in rows))} (বকেয়াসহ):'} if kind == 'due' else
            {'en': 'Pay in this order, the oldest date first:', 'bl': 'Ei krome din, purono tarikh age:', 'bn': 'এই ক্রমে দিন, পুরোনো তারিখ আগে:'})[lang]
    lines = [f'{n}. {supplier_name(b.vendor_id)}: {m(b.amount_minor)} · {late if b.due_on < ds.as_of else due} {day(b.due_on)}' for n, b in enumerate(rows[:6], 1)]
    if lang == 'bn':
        from api.app.chat.brain import TO_BN
        lines = [line.split('.', 1)[0].translate(TO_BN) + '.' + line.split('.', 1)[1] for line in lines]
    return '\n'.join([head, *lines])


def compare(ds, lang, m):
    """This month so far against the same days of last month, so a half month is not held against a full one."""
    from api.app.chat.brain import count
    today = ds.as_of
    first = today.replace(day=1)
    last_end = first - timedelta(days=1)
    last_first = last_end.replace(day=1)
    until = last_first.replace(day=min(today.day, last_end.day))

    def total(direction, start, end):
        return sum(e.amount_minor for e in ds.events if e.status == 'cleared' and e.direction == direction and start <= e.effective_on <= end)
    now = [total(d, first, today) for d in ('inflow', 'outflow')]
    then = [total(d, last_first, until) for d in ('inflow', 'outflow')]
    n = count(today.day, lang)

    def change(a, b):
        return '' if not b else f' ({"+" if a >= b else "-"}{count(round(abs(a - b) * 100 / b), lang)}%)'
    return {'en': f'First {n} days of this month against the same days last month:\n• Money in: {m(now[0])}, was {m(then[0])}{change(now[0], then[0])}\n'
                  f'• Money out: {m(now[1])}, was {m(then[1])}{change(now[1], then[1])}\n• Left over: {m(now[0] - now[1])}, was {m(then[0] - then[1])}',
            'bl': f'Ei masher prothom {n} din ar goto masher eki {n} din:\n• Esheche: {m(now[0])}, age chilo {m(then[0])}{change(now[0], then[0])}\n'
                  f'• Khoroch: {m(now[1])}, age chilo {m(then[1])}{change(now[1], then[1])}\n• Thake: {m(now[0] - now[1])}, age chilo {m(then[0] - then[1])}',
            'bn': f'এই মাসের প্রথম {n} দিন আর গত মাসের একই {n} দিন:\n• এসেছে: {m(now[0])}, আগে ছিল {m(then[0])}{change(now[0], then[0])}\n'
                  f'• খরচ: {m(now[1])}, আগে ছিল {m(then[1])}{change(now[1], then[1])}\n• থাকে: {m(now[0] - now[1])}, আগে ছিল {m(then[0] - then[1])}'}[lang]


def spent(db, ctx, ds, text, p, lang, m):
    """Where the money went, grouped by the note on each entry. Notes stay with the owner."""
    from api.app.chat.brain import count, window_text
    from api.app.copilot.books import window_days
    if ctx.role != 'owner':
        return None
    start, end = window_days(p.window, ds.opening_on)
    rows = [e for e in ds.events if e.direction == 'outflow' and e.status == 'cleared' and start <= e.effective_on <= end]
    when = window_text(lang, p.window)
    if not rows:
        return {'en': f'Nothing was spent {when}.', 'bl': f'{when.capitalize()} kono khoroch hoy ni.', 'bn': f'{when} কোনো খরচ হয়নি।'}[lang]
    notes = read_notes(db, ctx.business, {e.source_record_id for e in rows})
    blank = {'en': 'No note', 'bl': 'Note nei', 'bn': 'নোট নেই'}[lang]
    groups = {}
    for e in rows:
        name = ' '.join(notes.get(e.source_record_id, '').split())[:60] or blank
        key = normalize(name) or name
        shown, total, n = groups.get(key, (name, 0, 0))
        groups[key] = (shown, total + e.amount_minor, n + 1)
    word = note_word(text)
    if word:
        stems = [w[:max(4, len(w) - 2)] for w in word.split() if len(w) >= 3]
        hit = [g for k, g in groups.items() if any(t.startswith(s) for s in stems for t in k.split())]
        if hit:
            total, n = sum(g[1] for g in hit), sum(g[2] for g in hit)
            return {'en': f'You spent {m(total)} on "{word}" {when}, across {n} {"entry" if n == 1 else "entries"}.',
                    'bl': f'{when.capitalize()} "{word}" e khoroch hoyeche {m(total)} ({n} ta entry).',
                    'bn': f'{when} "{word}" খাতে খরচ হয়েছে {m(total)} ({count(n, lang)}টি এন্ট্রি)।'}[lang]
        head = {'en': f'No entry {when} has a note about "{word}". Your biggest costs:', 'bl': f'{when.capitalize()} "{word}" niye kono note nei. Boro khoroch:',
                'bn': f'{when} "{word}" নিয়ে কোনো নোট নেই। বড় খরচ:'}[lang]
    else:
        head = {'en': f'Where your money went {when}:', 'bl': f'{when.capitalize()} taka kothay geche:', 'bn': f'{when} টাকা কোথায় গেছে:'}[lang]
    whole = sum(e.amount_minor for e in rows)
    top = sorted(groups.values(), key=lambda g: -g[1])[:5]
    return '\n'.join([head] + [f'• {name}: {m(total)} ({count(round(total * 100 / whole), lang)}%)' for name, total, _ in top])


def read_notes(db, business, wanted):
    from api.app import security as sec
    from api.app.services import record_notes
    try:
        return {k: v for k, v in record_notes.read(db, business, sec.verified_audit(db, business)).items() if k in wanted}
    except sec.PolicyError:
        return {}


def loan(text, lang):
    """The true yearly cost of a flat rate, next to a reducing rate when the message gives one."""
    from api.app.chat.brain import count
    said = normalize_percent(text)
    flat, other, term = FLAT.search(said), REDUCING.search(said), TERM.search(said)
    months = 12 if not term else int(term[1]) * (1 if term[2][0].lower() in 'mম' else 12)
    if not flat and 2 <= months <= 60:
        return plain_loan(said, months, lang)
    if not flat or not 2 <= months <= 60:
        return None
    rate = Fraction(flat[1])
    # The Loans page accepts at most 200% for one term, so a longer or dearer flat loan is not answered here.
    if not 0 < rate <= 60 or rate * months / 12 > 200:
        return None
    cost = yearly(rate * months / 12, months, 'flat_per_term')
    shown = lambda value: count(f'{float(value):g}', lang)  # noqa: E731
    n = count(months, lang)
    first = {'en': f'{shown(rate)}% flat over {n} months really costs about {shown(cost)}% a year, because interest is charged on money you have already paid back.',
             'bl': f'{n} masher jonno {shown(rate)}% flat mane ashole bochhore pray {shown(cost)}% khoroch, karon shodh kora takar uporeo shud dhora hoy.',
             'bn': f'{n} মাসের জন্য {shown(rate)}% ফ্ল্যাট মানে আসলে বছরে প্রায় {shown(cost)}% খরচ, কারণ শোধ করা টাকার উপরেও সুদ ধরা হয়।'}[lang]
    if other and 0 < Fraction(other[1]) <= 200:
        real = yearly(Fraction(other[1]), months, 'annual_reducing')
        cheaper = real < cost
        second = {'en': f'{shown(other[1])}% reducing costs about {shown(real)}%. The {"reducing" if cheaper else "flat"} offer is cheaper.',
                  'bl': f'{shown(other[1])}% reducing e khoroch pray {shown(real)}%. Tai {"reducing" if cheaper else "flat"} offer-ta shosta.',
                  'bn': f'{shown(other[1])}% রিডিউসিং-এ খরচ প্রায় {shown(real)}%। তাই {"রিডিউসিং" if cheaper else "ফ্ল্যাট"} অফারটা সস্তা।'}[lang]
    else:
        second = ''
    last = {'en': 'Fees are not counted. Put both offers into Loans to include them.' if other else 'Fees are not counted. Open Loans to add them.',
            'bl': 'Fee dhora hoy ni. Fee shoho dekhte Loans page-e offer likhun.', 'bn': 'ফি ধরা হয়নি। ফি সহ দেখতে Loans পেজে অফার লিখুন।'}[lang]
    return ' '.join(x for x in (first, second, last) if x)


def plain_loan(said, months, lang):
    """A loan rate with no word on how interest is charged: show both meanings, because the cost is very different."""
    from api.app.chat.brain import count
    rate = Fraction(next(g for g in PLAIN_RATE.search(said).groups() if g))
    if not 0 < rate <= 60 or rate * months / 12 > 200:
        return None
    n, shown = count(months, lang), count(f'{float(rate):g}', lang)
    flat, real = count(yearly(rate * months / 12, months, 'flat_per_term'), lang), count(yearly(rate, months, 'annual_reducing'), lang)
    return {'en': f'First ask the lender if {shown}% is flat or reducing. Over {n} months, {shown}% flat really costs about {flat}% a year, and {shown}% reducing about {real}%. '
                  'Fees are not counted. Write the offer in Loans to add them and to see if your cash can carry the instalments.',
            'bl': f'Age bank ke jiggesh korun {shown}% flat na reducing. {n} mashe {shown}% flat er ashol khoroch bochhore pray {flat}%, ar reducing hole pray {real}%. '
                  'Fee dhora hoy ni. Loans page-e offer likhle fee shoho khoroch ar kisti apnar cash-e kulabe kina dekhbe.',
            'bn': f'আগে ব্যাংককে জিজ্ঞেস করুন {shown}% ফ্ল্যাট না রিডিউসিং। {n} মাসে {shown}% ফ্ল্যাটের আসল খরচ বছরে প্রায় {flat}%, আর রিডিউসিং হলে প্রায় {real}%। '
                  'ফি ধরা হয়নি। Loans পেজে অফার লিখলে ফি সহ খরচ আর কিস্তি আপনার নগদে কুলাবে কিনা দেখা যাবে।'}[lang]


def yearly(rate, months, kind):
    """Percent a year for a 100,000 loan in equal monthly instalments, from the functions the Loans page uses."""
    from api.app.services.financing import LenderQuote, effective_annual_rate_bps, half_up, repayment_schedule
    quote = LenderQuote(quote_id='q', lender_name='q', product_type='term_loan', currency='BDT', principal_minor=10_000_000, upfront_fee_minor=0,
                        rate_type=kind, rate_bps=half_up(rate * 100), repayment='equal_installments', installments=months, term_days=months * 30,
                        quote_source='chat question', quoted_on=str(date.today()))
    return round(effective_annual_rate_bps(10_000_000, repayment_schedule(quote)) / 100, 1)
