"""Questions that need more than one record: "what if Karim pays 10 days late?", "tell me about Padma Traders".

The books are read as a small graph: a customer owes invoices, each invoice brings cash on a day, that cash pays the
supplier bills due after it. The answer follows those links with the same forecast code the Look ahead page uses, so
every figure is exact and no language model is involved.
"""
import re
from datetime import date, timedelta

from api.app.chat.understand import near, normalize, supplier_name
from api.app.contracts import ScenarioRequest
from api.app.services.finance import invoice_key, project_cashflow
from api.app.services.receivables import ExpectedReceipt

LATE = re.compile(r'\b(?:late|later|delay|delays|delayed|deri|derite|pichay|pore dey|pore dile)\b|দেরি|দেরী|পরে দেয়|পরে দেয়|পেছায়', re.I)
NEVER = re.compile(r"\b(?:(?:does not|doesn't|doesnt|did not|didn't|never|not) pays?|no payment|na dey|na dile|taka na|dibe na|deyni)\b|(?<![ঀ-৿])(?:না দেয়|না দেয়|না দিলে)|দেবে না|দিবে না", re.I)
IF = re.compile(r'\b(?:what if|if|what happens|jodi|hole|dile|dey|korle|ki hobe)\b|যদি|কী হবে|কি হবে|দিলে|করলে|না দেয়|না দেয়', re.I)
ABOUT = re.compile(r'\b(?:tell me about|about|details?|history|status|somporke|bepare|byapare|sathe|khobor|hisab|account|lenden)\b'
                   r'|সম্পর্কে|ব্যাপারে|সাথে|লেনদেন|হিসাব|অবস্থা|খবর', re.I)
HABIT = re.compile(r'\b(?:on time|in time|usually pays?|pays? late|payment habit|reliable|trust|somoy moto|shomoy moto|thik moto|thik somoy\w*|koto din deri|deri kore|time e taka|time moto|usually (?:late|early|on time)|always late|(?:more|extra|give|on|another)(?: [\w,]+){0,3} credit|aro baki|baki dib\w*|risky)\b'
                   r'|সময়মতো|সময় মতো|সময়মতো|ঠিক মতো|কত দিন দেরি|দেরি করে|আরও? বাকি|বাকিতে? (?:দিব|দেব)', re.I)
# A name alone is not enough: "the weather in Dhaka" is not about the supplier Dhaka Power.
MONEY = re.compile(r'\b(?:pay\w*|paid|delay\w*|bills?|invoices?|owes?|dues?|credit|order|taka|tk|lakh|hajar|dile|dibe|dibo|dey|baki|pabo|pabe)\b'
                   r'|টাকা|বিল|বাকি|দিলে|দিবে|দেবে|পাব|লাখ|হাজার', re.I)
DAYS = re.compile(r'(\d{1,3})\s*(days?|din|দিন|weeks?|soptaho|সপ্তাহ)', re.I)
HORIZON = 30


def wants(text):
    if IF.search(text) and (LATE.search(text) or NEVER.search(text)):
        return 'late'
    if HABIT.search(text):
        return 'habit'
    return 'about' if ABOUT.search(text) else None


# Bangla and Latin spellings of one name share their consonants: করিম and Karim are both "krm".
SOUNDS = dict(zip('কখগঘঙচছজঝঞটঠডঢণতথদধনপফবভমযরলশষসহৱৎংঃ', ['k', 'k', 'g', 'g', 'n', 'c', 'c', 'j', 'j', 'n', 't', 't', 'd', 'd', 'n', 't', 't', 'd', 'd', 'n',
                  'p', 'p', 'b', 'b', 'm', 'j', 'r', 'l', 's', 's', 's', 'h', 'y', 't', 'n', 'h']))
# These three letters are stored as one character or as a letter with a dot below it. Both ways must sound the same.
DOTTED = (('\u09a1\u09bc', 'র'), ('\u09dc', 'র'), ('\u09a2\u09bc', 'র'), ('\u09dd', 'র'), ('\u09af\u09bc', 'ৱ'), ('\u09df', 'ৱ'))


def undotted(word):
    for a, b in DOTTED:
        word = word.replace(a, b)
    return word


LATIN = (('sh', 's'), ('ch', 'c'), ('kh', 'k'), ('gh', 'g'), ('ph', 'p'), ('bh', 'b'), ('th', 't'), ('dh', 'd'), ('jh', 'j'), ('ng', 'n'), ('f', 'p'), ('v', 'b'), ('z', 'j'), ('q', 'k'), ('w', ''), ('x', 'ks'))


def sounds(word):
    """The consonants of a word in one alphabet, so a name typed in Bangla finds the same name saved in English."""
    if '\u0980' <= word[:1] <= '\u09ff':
        out = ''.join(SOUNDS.get(c, '') for c in undotted(word))
    else:
        for a, b in LATIN:
            word = word.replace(a, b)
        out = ''.join(c for c in word if c in 'kgncjtdpbmrlshy')
    return re.sub(r'(.)\1+', r'\1', out)


VOWELS = dict(zip('অআইঈউঊএঐওঔািীুূেৈোৌ', ['o', 'a', 'i', 'i', 'u', 'u', 'e', 'oi', 'o', 'ou', 'a', 'i', 'i', 'u', 'u', 'e', 'oi', 'o', 'ou']))


def spoken(word):
    """A word as it sounds in Latin letters, vowels included: শাড়ি and Saree are both "sari"."""
    if '\u0980' <= word[:1] <= '\u09ff':
        return ''.join(SOUNDS.get(c, '') or VOWELS.get(c, '') for c in undotted(word))
    for a, b in (('ee', 'i'), ('oo', 'u'), ('aa', 'a'), *LATIN):
        word = word.replace(a, b)
    return word


def same_name(said, saved):
    """Only across scripts, and only for three or more consonants; shorter skeletons match too many names."""
    bangla = lambda w: '\u0980' <= w[:1] <= '\u09ff'  # noqa: E731
    if bangla(said) == bangla(saved):
        return False
    a, b = sounds(said), sounds(saved)
    if len(b) == 2:  # শাড়িতে, Saree: too few consonants, so the vowels must agree as well
        return a[:2] == b and spoken(said) in (spoken(saved), *(spoken(saved) + end for end in ('te', 'r', 'ke', 'ta', 'tar', 'gulo')))
    return len(b) >= 3 and (a == b or a in (b + 'r', b + 'k'))  # করিমের, করিমকে


def matches(text, names):
    """[(share of the name said, words said, key)] for every known name this message mentions, best first."""
    words = normalize(text).split()
    scored = []
    for key, name in names.items():
        parts = [w for w in normalize(name).split() if len(w) >= 3]
        hit = [w for w in parts if any(w == x or x.startswith(w) and len(x) - len(w) <= 2 and len(w) >= 4 or near(x, w) or same_name(x, w) for x in words)]
        if hit and hit[0] == parts[0]:
            scored.append((len(hit) / len(parts), len(hit), key))
    return sorted(scored, key=lambda s: s[:2], reverse=True)


def find_name(text, names):
    """The one known name this message mentions. Two equally good matches give None, so nobody is guessed."""
    scored = matches(text, names)
    if not scored or (len(scored) > 1 and scored[0][:2] == scored[1][:2]):
        return None
    return scored[0][2]


def named(text, names):
    """Every known name a message mentions, in the order they are saved. Names that share a first word give the closer one, or none."""
    groups = {}
    for share, said, key in matches(text, names):
        groups.setdefault(normalize(names[key]).split()[0], []).append((share, said, key))
    sure = {g[0][2] for g in groups.values() if len(g) == 1 or g[0][:2] != g[1][:2]}
    return [key for key in names if key in sure]


def open_bills(ds):
    unique = {}
    for bill in sorted(ds.invoices, key=lambda i: i.invoice_id):
        unique.setdefault(invoice_key(bill), bill)
    return sorted((b for b in unique.values() if b.status == 'open'), key=lambda b: (b.due_on, b.invoice_id))


def paid_days_late(db, business, ds, customer):
    from api.app.services.radar import expected
    return [i for i in expected(db, business, ds, ds.as_of) if i['customer_id'] == customer]


def late_path(db, business, ds, customer, days, reserve):
    """The forecast with and without this customer's money on time, and the bills that fall due while cash is short."""
    from api.app.services.receivables import open_receipts
    receipts = open_receipts(db, business)
    theirs = {r[0] for r in db.execute('SELECT id FROM receivable_balances WHERE business_id=? AND customer_id=? AND open_minor>0',
                                       (business, customer)).fetchall()}
    first = ds.as_of + timedelta(days=1)
    moved = []
    for r in receipts:
        if r.source_id not in theirs:
            moved.append(r)
        elif days is not None:
            moved.append(ExpectedReceipt(r.source_id, max(first, r.due_on) + timedelta(days=days), r.amount_minor))
    ask = ScenarioRequest(as_of=ds.as_of, horizon_days=HORIZON, reserve_minor=reserve)
    before, after = project_cashflow(ds, ask, receipts), project_cashflow(ds, ask, moved)
    normal = {d['date'] for d in before['days'] if d['shortfall_minor']}
    short = [d for d in after['days'] if d['shortfall_minor'] and d['date'] not in normal]
    new_days = {d['date'] for d in short}
    bills = [b for b in open_bills(ds) if str(max(first, b.due_on)) in new_days]
    return dict(owed=sum(r.amount_minor for r in receipts if r.source_id in theirs), before=before, after=after,
                first=short[0] if short else None, worst=max(short, key=lambda d: d['shortfall_minor']) if short else None, bills=bills)


def answer(db, ctx, text, lang, ds, kind):
    """The reply, or None when the message names nobody in the books."""
    from api.app.chat.brain import count, day_label, money
    m = lambda minor: money(minor, ds.currency, lang)
    day = lambda value: day_label(value if isinstance(value, date) else date.fromisoformat(value), lang)
    suppliers = {b.vendor_id: b.vendor_id for b in ds.invoices}
    customers = {}
    if ctx.role == 'owner':  # customer names stay with the owner
        from api.app.receivables import customer_book
        book = customer_book(db, ctx.business)
        customers = {c['id']: c['name'] for c in book['customers'] if c['name']}
    who = find_name(text, {**{('s', k): v for k, v in suppliers.items()}, **{('c', k): v for k, v in customers.items()}})
    if not who:
        return None
    side, key = who
    if side == 's':
        return supplier_text(ds, key, lang, m, day) if kind != 'late' else None
    name = customers[key]
    debts = [d for d in book['receivables'] if d['customer_id'] == key and d['open_minor'] > 0]
    if kind != 'late':
        return customer_text(db, ctx.business, ds, key, name, debts, lang, m, day)
    if not debts:
        return {'en': f'{name} does not owe you anything right now, so a late payment changes nothing.',
                'bl': f'{name} er kache ekhon kono paona nei, tai deri holeo kichu bodlabe na.',
                'bn': f'{name}-এর কাছে এখন কোনো পাওনা নেই, তাই দেরি হলেও কিছু বদলাবে না।'}[lang]
    said = DAYS.search(normalize(text))
    days = None if NEVER.search(text) else 10 if not said else min(90, int(said[1]) * (7 if said[2][0] in 'wsস' else 1))
    policy = db.execute('SELECT reserve_minor FROM security_policies WHERE business_id=?', (ctx.business,)).fetchone()
    path = late_path(db, ctx.business, ds, key, days, policy[0] if policy else 0)
    event = {'en': f'If {name} does not pay the {m(path["owed"])} they owe' if days is None else f'If {name} pays {m(path["owed"])} {days} days late',
             'bl': f'{name} jodi {m(path["owed"])} na den' if days is None else f'{name} jodi {m(path["owed"])} {days} din deri kore den',
             'bn': f'{name} যদি {m(path["owed"])} না দেন' if days is None else f'{name} যদি {m(path["owed"])} {count(days or 0, lang)} দিন দেরি করে দেন'}[lang]
    if not path['first']:
        low = m(path['after']['minimum_balance_minor'])
        return {'en': f'{event}, cash stays above your reserve for the next {HORIZON} days. The lowest point would be {low}.'
                if not path['before']['first_shortfall_on'] else f'{event}, the shortfall you already have does not start any earlier. The lowest point would be {low}.',
                'bl': f'{event}, agami {HORIZON} dine notun kono ghatti hobe na. Sobcheye kom thakbe {low}.',
                'bn': f'{event}, আগামী {count(HORIZON, lang)} দিনে নতুন কোনো ঘাটতি হবে না। সবচেয়ে কম থাকবে {low}।'}[lang]
    start, gap = day(path['first']['date']), m(path['worst']['shortfall_minor'])
    lines = [{'en': f'{event}, cash falls below your reserve from {start}. At the worst point you would be {gap} short.',
              'bl': f'{event}, {start} theke cash reserve er niche name. Sobcheye kharap dine {gap} kom porbe.',
              'bn': f'{event}, {start} থেকে নগদ নিরাপদ সীমার নিচে নামবে। সবচেয়ে খারাপ দিনে {gap} কম পড়বে।'}[lang]]
    if path['bills']:
        lines.append({'en': 'Bills due while cash is short:', 'bl': 'Oi shomoy je bill dite hobe:', 'bn': 'ওই সময় যে বিল দিতে হবে:'}[lang])
        lines += [f'• {supplier_name(b.vendor_id)}: {m(b.amount_minor)} · {day(b.due_on)}' for b in path['bills'][:4]]
    lines.append({'en': f'Next step: call {name} now and agree a date before {start}.',
                  'bl': f'Ekhon {name} ke phone kore {start} er ager ekta tarikh thik korun.',
                  'bn': f'এখনই {name}-কে ফোন করে {start}-এর আগের একটা তারিখ ঠিক করুন।'}[lang])
    return '\n'.join(lines)


def supplier_text(ds, vendor, lang, m, day):
    from api.app.chat.brain import count
    bills = [b for b in open_bills(ds) if b.vendor_id == vendor]
    paid = [b for b in ds.invoices if b.vendor_id == vendor and b.status == 'paid']
    vendor = supplier_name(vendor)
    late = sum(b.amount_minor for b in bills if b.due_on < ds.as_of)
    total = m(sum(b.amount_minor for b in bills))
    lines = [{'en': f'{vendor} (supplier): you owe {total} on {len(bills)} open bill(s)' + (f', {m(late)} overdue' if late else '') + f'. {len(paid)} paid so far.',
              'bl': f'{vendor} (supplier): {len(bills)} ta khola bill e dena {total}' + (f', er moddhe {m(late)} bokeya' if late else '') + f'. Ekhon porjonto {len(paid)} ta bill deya hoyeche.',
              'bn': f'{vendor} (সাপ্লায়ার): {count(len(bills), lang)}টি খোলা বিলে দেনা {total}' + (f', এর মধ্যে {m(late)} বকেয়া' if late else '') + f'। এ পর্যন্ত {count(len(paid), lang)}টি বিল শোধ হয়েছে।'}[lang]]
    return '\n'.join(lines + [f'• {b.invoice_number}: {m(b.amount_minor)} · {day(b.due_on)}' for b in bills[:5]])


def habit_text(db, business, ds, customer, name, lang):
    """How this customer has paid so far, from their own settled invoices. Empty when there are none."""
    from api.app.chat.brain import count
    paid = {e.source_record_id: e.effective_on for e in ds.events}
    done = {}
    for identity, due, cash in db.execute(
        '''SELECT r.id,r.due_on,s.cash_record_id FROM receivable_settlements s JOIN receivable_balances r
           ON r.business_id=s.business_id AND r.id=s.receivable_id WHERE s.business_id=? AND r.customer_id=? AND r.open_minor=0''', (business, customer)):
        if cash in paid:
            late = (paid[cash] - date.fromisoformat(due)).days
            done[identity] = max(done.get(identity, late), late)
    if not done:
        return ''
    days = sorted(max(0, v) for v in done.values())
    usual, on_time, n = days[len(days) // 2], sum(d == 0 for d in days), len(days)
    if not usual:
        return {'en': f'They pay on time: {on_time} of {n} paid invoices were not late.', 'bl': f'Somoy moto den: {n} ta invoice er {on_time} ta thik somoye diyechen.',
                'bn': f'সময়মতো দেন: {count(n, lang)}টি ইনভয়েসের {count(on_time, lang)}টি ঠিক সময়ে দিয়েছেন।'}[lang]
    return {'en': f'They usually pay about {usual} days late, from {n} paid invoice(s).', 'bl': f'Sadharonoto {usual} din deri kore den ({n} ta invoice theke).',
            'bn': f'সাধারণত প্রায় {count(usual, lang)} দিন দেরি করে দেন ({count(n, lang)}টি ইনভয়েস থেকে)।'}[lang]


def customer_text(db, business, ds, customer, name, debts, lang, m, day):
    from api.app.chat.brain import count
    total = m(sum(d['open_minor'] for d in debts))
    line = habit_text(db, business, ds, customer, name, lang)
    if not debts:
        return {'en': f'{name} (customer) owes you nothing right now.', 'bl': f'{name} (customer) er kache ekhon kono paona nei.',
                'bn': f'{name} (কাস্টমার)-এর কাছে এখন কোনো পাওনা নেই।'}[lang] + (f'\n{line}' if line else '')
    items = paid_days_late(db, business, ds, customer)
    lines = [{'en': f'{name} (customer) owes you {total} on {len(debts)} invoice(s).', 'bl': f'{name} (customer) er kache {len(debts)} ta invoice e paona {total}.',
              'bn': f'{name} (কাস্টমার)-এর কাছে {count(len(debts), lang)}টি ইনভয়েসে পাওনা {total}।'}[lang]]
    if line:
        lines.append(line)
    by_id = {i['receivable_id']: i for i in items}
    for d in debts[:5]:
        when = by_id.get(d['id'])
        due = day(d['due_on'])
        lines.append(f'• {m(d["open_minor"])} · ' + {'en': f'due {due}', 'bl': f'tarikh {due}', 'bn': f'তারিখ {due}'}[lang]
                     + (({'en': ', expected ', 'bl': ', asha kora jay ', 'bn': ', আসতে পারে '}[lang] + day(when['expected_on']))
                        if when and when['status'] != 'doubtful' and when['expected_on'] != d['due_on'] else ''))
    return '\n'.join(lines)
