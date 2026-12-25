"""Pure message understanding for Bangla, Banglish and English money chat.

Nothing here touches the database. It turns one short message into a structured guess that the brain checks
against the ledger. Scores are explainable keyword weights with typo tolerance, so a wrong guess can be traced.
"""
import re
import unicodedata
from dataclasses import dataclass, field

BANGLA_DIGITS = str.maketrans('০১২৩৪৫৬৭৮৯', '0123456789')
BENGALI = re.compile(r'[ঁ-ৣ]')  # letters only: the taka sign is in this block, and "can I pay ৳5,000?" is English

# Words that mark romanised Bangla. A message with two or more of these is answered in Banglish.
def supplier_name(vendor):
    """padma-fabrics -> Padma Fabrics, as the app shows it."""
    return re.sub(r'\b\w', lambda m: m[0].upper(), ' '.join(re.sub(r'[-_.:]+', ' ', vendor).split()))


BANGLISH = {
    'ami', 'amar', 'amake', 'apni', 'apnar', 'tumi', 'tomar', 'koto', 'kto', 'ache', 'ase', 'achhe', 'nai', 'nei', 'ki',
    'kemon', 'acho', 'achen', 'taka', 'tk', 'dilam', 'dilm', 'diyechi', 'pelam', 'pailam', 'peyechi', 'niyechi', 'theke',
    'ke', 'koro', 'koren', 'bolo', 'bolen', 'dekhao', 'dekhan', 'hisab', 'khoroch', 'khorch', 'aay', 'paona', 'pabo',
    'baki', 'dena', 'dite', 'hobe', 'ajke', 'aj', 'aaj', 'kal', 'gotokal', 'mash', 'mashe', 'shoptah', 'ei', 'goto',
    'bhai', 'vai', 'apu', 'dhonnobad', 'thik', 'acha', 'accha', 'hae', 'haa', 'na', 'kora', 'korechi', 'hoyeche',
    'hoise', 'beshi', 'kom', 'cholche', 'obostha', 'bikri', 'becha', 'kara', 'kader', 'kar', 'kon', 'gula', 'shob',
    'samne', 'thakbe', 'hate', 'dao', 'den', 'diben', 'paben', 'lagbe', 'holo', 'korlam', 'korsi', 'cholbe', 'koi',
    'kothay', 'ekhon', 'mot', 'dekhi', 'bolo', 'janao', 'jante', 'chai', 'amr', 'apnr', 'kno', 'keno',
    'kot', 'kotto', 'ace', 'asay', 'aso', 'kmn', 'hoilo', 'hoise', 'mase', 'vai', 'samner', 'soptahe', 'dibo', 'kase',
    'kivabe', 'kibhabe', 'kotha', 'bole', 'debo', 'dibo', 'uchit', 'hoy', 'hole', 'gato', 'jon', 'byabsha', 'bebsha', 'bhalo', 'valo', 'jonno', 'er', 'sathe', 'shathe', 'konta', 'sobcheye',
    'shobcheye', 'boro', 'bondho', 'kotota', 'korbo', 'korte', 'parbo', 'dilo', 'dise', 'aro', 'lok', 'kake', 'kormochari', 'karmochari', 'beton',
    'manush', 'sondha', 'mile', 'hbe', 'tka', 'tarikhe', 'niche', 'nambe', 'shesh', 'jodi', 'deri', 'kobe', 'din', 'por',
}
PHRASE_BOOST = (
    ('how is my business', 'summary', 2), ('how s business', 'summary', 2), ('how is business', 'summary', 2),
    ('how are things', 'summary', 2.5), ('how am i doing', 'summary', 2.5), ('what s new', 'summary', 1.5),
    ('how much do i have', 'balance', 2), ('money do i have', 'balance', 3), ('koto tk ache', 'balance', 2.5), ('koto tk ase', 'balance', 2.5), ('kto tk ase', 'balance', 2.5), ('kto tk ache', 'balance', 2.5),
    ('koto taka ashche', 'income', 3), ('koto taka ashse', 'income', 3), ('came in', 'income', 3), ('money come in', 'income', 3), ('money came in', 'income', 3), ('karke koto', 'payables', 4), ('taka dite baki', 'payables', 4),
    ('kon khate', 'expenses', 3), ('কোন খাতে', 'expenses', 3), ('bill already late', 'overdue_bills', 4), ('late bill', 'overdue_bills', 4), ('late bills', 'overdue_bills', 4),
    ('money received', 'income', 3), ('received this month', 'income', 3), ('taka pelam', 'income', 3), ('টাকা পেলাম', 'income', 3),
    ('taka esheche', 'income', 3), ('taka eseche', 'income', 3), ('taka asche', 'income', 3), ('টাকা এসেছে', 'income', 3), ('টাকা গেছে', 'expenses', 3), ('taka geche', 'expenses', 3),
    ('kake koto taka', 'payables', 4), ('kake koto', 'payables', 3), ('কাকে কত', 'payables', 4), ('koto ache', 'balance', 1), ('কত আছে', 'balance', 1),
    ('কত টাকা আছে', 'balance', 2.5), ('koto taka ache', 'balance', 2.5), ('koto taka ase', 'balance', 2.5),
    ('kache taka pabe', 'payables', 4), ('কাছে টাকা পাবে', 'payables', 4), ('taka deyni', 'receivables', 3), ('taka dey ni', 'receivables', 3),
    ('টাকা দেয়নি', 'receivables', 3), ('টাকা দেয় নি', 'receivables', 3), ('has not paid', 'receivables', 3), ('hasn t paid', 'receivables', 3),
    ('dite hobe', 'payables', 2), ('bill dekhao', 'payables', 2), ('bill gula', 'payables', 2), ('show bills', 'payables', 2), ('বিল দেখাও', 'payables', 2), ('বিল দেখান', 'payables', 2), ('দিতে হবে', 'payables', 2), ('owe me', 'receivables', 1.5),
    ('pete hobe', 'receivables', 2), ('পেতে হবে', 'receivables', 2), ('cash flow', 'forecast', 1),
    ('hate koto', 'balance', 1.5), ('hate kot', 'balance', 1.5), ('cash position', 'balance', 2), ('current cash', 'balance', 1.5),
    ('obostha hobe', 'forecast', 2), ('ki hobe', 'forecast', 1), ('hisab dao', 'summary', 1.5), ('sob mile', 'summary', 1.5),
    ('পুরো হিসাব', 'summary', 2), ('hisab janate chai', 'summary', 2), ('hisab jante chai', 'summary', 2),
    ('dokaner obostha', 'summary', 3), ('dokaner ki obostha', 'summary', 3), ('dokan kemon', 'summary', 3), ('দোকানের অবস্থা', 'summary', 3), ('দোকানের কী অবস্থা', 'summary', 3),
    ('ajker hisab', 'summary', 3), ('আজকের হিসাব', 'summary', 3),
    ('koto taka pabe', 'payables', 4), ('koto pabe', 'payables', 4), ('কত টাকা পাবে', 'payables', 4), ('কত পাবে', 'payables', 4),
    ('ke ke taka pabe', 'payables', 4), ('ke taka pabe', 'payables', 4), ('কে কে টাকা পাবে', 'payables', 4), ('কে টাকা পাবে', 'payables', 4),
    ('kake taka dite', 'payables', 4), ('kake taka debo', 'payables', 4), ('kake taka dibo', 'payables', 4), ('কাকে টাকা দেব', 'payables', 4), ('কাকে টাকা দিতে', 'payables', 4),
    ('taka elo', 'income', 3), ('taka ashlo', 'income', 3), ('taka aslo', 'income', 3), ('টাকা এলো', 'income', 3), ('টাকা এল', 'income', 3), ('টাকা আসলো', 'income', 3), ('টাকা আসল', 'income', 3),
    ('taka gelo', 'expenses', 3), ('টাকা গেল', 'expenses', 3), ('টাকা গেলো', 'expenses', 3),
    ('dokaner hisab', 'summary', 2), ('দোকানের হিসাব', 'summary', 2), ('হিসাব জানতে চাই', 'summary', 2),
)

# Finance topics. Weights add up; a topic needs at least 2.5 to count.
TOPICS = {
    'balance': {
        'cash': 2, 'balance': 3, 'blance': 3, 'balanc': 3, 'nogod': 2.5, 'hand': 1.5, 'hate': 2, 'wallet': 1, 'available': 1,
        'হাতে': 2.5, 'নগদ': 2.5, 'ব্যালেন্স': 3, 'ক্যাশ': 2.5, 'জমা': 1,
    },
    'income': {
        'income': 3, 'earned': 3, 'earn': 3, 'earning': 3, 'earnings': 3, 'revenue': 3, 'sales': 2.5, 'sale': 2.5,
        'sold': 2.5, 'sell': 2.5, 'sells': 2.5, 'selling': 2.5, 'received': 2, 'aay': 3, 'ay': 1.5, 'bikri': 3, 'becha': 2.5, 'beche': 2.5,
        'kamai': 3, 'আয়': 3, 'আয়': 3, 'বিক্রি': 3, 'বেচা': 2.5, 'কামাই': 3, 'ইনকাম': 3,
    },
    'expenses': {
        'expense': 3, 'expenses': 3, 'spent': 3, 'spend': 3, 'spending': 3, 'cost': 2, 'costs': 2, 'khoroch': 3,
        'khorch': 3, 'khoros': 3, 'kharach': 3, 'খরচ': 3, 'ব্যয়': 3, 'ব্যয়': 3,
    },
    'payables': {
        'owe': 3, 'payable': 3, 'payables': 3, 'bill': 2, 'bills': 2.5, 'supplier': 2, 'suppliers': 2, 'vendor': 2,
        'vendors': 2, 'creditor': 2, 'creditors': 2, 'dena': 3, 'deno': 2, 'dite': 1.5, 'deya': 1.5,
        'বিল': 2.5, 'বিলের': 2.5, 'বিলগুলো': 2.5, 'বিলগুলোর': 2.5, 'দেনা': 3, 'দিতে': 1.5, 'সাপ্লায়ার': 2, 'সাপ্লাইয়ার': 2, 'পাওনাদার': 3,
    },
    'receivables': {
        'receivable': 3, 'receivables': 3, 'owed': 3, 'owes': 3, 'debtor': 3, 'debtors': 3, 'customer': 2,
        'customers': 2, 'dues': 2, 'due': 1, 'paona': 3, 'pawna': 3, 'pabo': 3, 'pawa': 1.5, 'baki': 2, 'bakir': 2,
        'udhar': 2.5, 'rakhse': 1, 'rakhche': 1, 'rekheche': 1, 'পাওনা': 3, 'পাব': 3, 'বাকি': 2.5, 'কাস্টমার': 2, 'খদ্দের': 2, 'উধার': 2.5, 'দেনাদার': 3,
    },
    'forecast': {
        'forecast': 3, 'projection': 3, 'projected': 3, 'future': 2, 'predict': 3, 'prediction': 3, 'next': 1,
        'will': 1, 'upcoming': 1.5, 'purbabhash': 3, 'agami': 2, 'samne': 1.5, 'samner': 2, 'থাকবে': 2, 'পূর্বাভাস': 3,
        'আগামী': 2, 'সামনে': 1.5, 'থাকব': 1.5, 'thakbe': 2,
    },
    'summary': {
        'summary': 3, 'summarise': 3, 'summarize': 3, 'finances': 2, 'overview': 3, 'report': 2.5, 'business': 1.5, 'briefing': 3, 'brief': 2.5, 'update': 2,
        'status': 2, 'situation': 2, 'cholche': 2.5, 'obostha': 2, 'abostha': 2, 'hisab': 1.5, 'হিসাব': 1.5,
        'অবস্থা': 2, 'চলছে': 2.5, 'ব্যবসা': 1.5, 'ব্যবসার': 1.5, 'সারাংশ': 3, 'রিপোর্ট': 2.5,
    },
}
OVERDUE = {'overdue', 'late', 'pastdue', 'expired', 'bokeya', 'bokea', 'meyad', 'meyadi', 'deri', 'বকেয়া', 'বকেয়া',
           'মেয়াদোত্তীর্ণ', 'মেয়াদোত্তীর্ণ', 'দেরি', 'পেরোনো'}
LIST_WORDS = {'who', 'which', 'list', 'top', 'biggest', 'largest', 'most', 'whom', 'kara', 'kader', 'kar', 'kon',
              'gula', 'gulo', 'list', 'details', 'detail', 'bistarito', 'কারা', 'কাদের', 'কার', 'কোন', 'গুলো', 'তালিকা',
              'বিস্তারিত', 'লিস্ট', 'shobcheye', 'সবচেয়ে', 'সবচেয়ে'}

WINDOWS = (
    ('today', ('today', 'aj', 'aaj', 'ajke', 'aajke', 'ajker', 'aajker', 'আজ', 'আজকে', 'আজকের')),
    ('yesterday', ('yesterday', 'gotokal', 'gotokaler', 'gatkal', 'kalke', 'kal', 'kalker', 'গতকাল', 'গতকালের', 'কাল', 'কালকে', 'কালকের')),
    ('this_week', ('this week', 'ei shoptaher', 'এই সপ্তাহের', 'ei shoptah', 'ei shoptahe', 'ei saptahe', 'ei week', 'এই সপ্তাহে', 'এই সপ্তাহ', 'চলতি সপ্তাহে')),
    ('last_week', ('last week', 'previous week', 'goto shoptaher', 'গত সপ্তাহের', 'goto shoptah', 'goto shoptahe', 'goto saptahe', 'goto week', 'গত সপ্তাহে', 'গত সপ্তাহ')),
    ('last_month', ('last month', 'previous month', 'goto masher', 'আগের মাসের', 'goto mash', 'goto mashe', 'gato mash', 'gato mashe', 'gelo mash', 'gelo mashe',
                    'গত মাসে', 'গত মাস', 'গত মাসের', 'আগের মাসে')),
    ('this_month', ('this month', 'ei masher', 'এই মাসের', 'এ মাসের', 'চলতি মাসের', 'ei mash', 'ei mashe', 'ei month', 'cholti mash', 'এই মাসে', 'এই মাস', 'এ মাসে', 'চলতি মাসে')),
    ('last_year', ('last year', 'previous year', 'goto bochor', 'goto bochhor', 'gato bochor', 'গত বছর', 'গত বছরে', 'গত বছরের', 'গতবছর')),
    ('this_year', ('this year', 'ei bochorer', 'এই বছরের', 'এ বছরের', 'এই বছরে', 'ei bochor', 'ei bochhor', 'এই বছর', 'এ বছর')),
)
# "last 7 days", "goto 30 dine", "গত ৭ দিনে": that many days up to today.
RECENT = re.compile(r'\b(?:last|past|previous|goto|gato|gelo) (\d{1,3}) (?:days?|din|dine|diner)\b|(?:গত|শেষ) (\d{1,3}) দিন', re.I)
MONTH_NAMES = ('january', 'february', 'march', 'april', 'may', 'june',
               'july', 'august', 'september', 'october', 'november', 'december')
BN_MONTH_NAMES = ('জানুয়ারি', 'ফেব্রুয়ারি', 'মার্চ', 'এপ্রিল', 'মে', 'জুন', 'জুলাই', 'আগস্ট', 'সেপ্টেম্বর', 'অক্টোবর', 'নভেম্বর', 'ডিসেম্বর')
HORIZON_30 = re.compile(r'\b(?:30|thirty|month|months|mash|mashe|tirish)\b|৩০|ত্রিশ|মাস', re.I)

# "When do I run out?" and "lowest in the next 30 days" are about the coming days, even when "cash" or "balance" is the main word.
LOW_POINT = re.compile(r"\b(?:lowest|minimum)\b.{0,30}\b(?:cash|balance|money)\b|\b(?:cash|balance|money)\b.{0,40}\b(?:lowest|below|under|run(?:s|ning)? (?:out|short|low)|finish)\b"
                       r"|\b(?:run|running|fall|go|drop)\b.{0,20}\b(?:out of (?:cash|money)|short of (?:cash|money)|below)\b"
                       r"|\b(?:enough|sufficient) (?:cash|money)\b|\bcan (?:i|we) (?:pay|cover)\b.{0,40}\b(?:salar\w+|wages|workers?|staff|rent|bills?|suppliers?)\b|\b(?:beton|bill|vara|bhara) (?:dite|dibar) parbo\b|\btaka (?:kom porbe|thakbe) (?:ki|to)\b"
                       r"|\b(?:cash|taka|reserve|balance)\b.{0,30}\b(?:niche nam\w*|shesh ho\w*|sesh ho\w*|furiye\w*|kom porbe)\b|\bsobche\w* kom\b.{0,30}\b(?:cash|taka|thakbe)\b"
                       r"|(?:বেতন|বিল|ভাড়া|ভাড়া) দিতে (?:পারব|পারবো|পারি)|যথেষ্ট (?:টাকা|নগদ)|(?:নগদ|টাকা|ক্যাশ|ব্যালেন্স|ব্যালান্স).{0,40}(?:নিচে নাম|শেষ হ|ফুরি|কম পড়বে|কম পড়বে)|সবচেয়ে কম.{0,30}(?:টাকা|নগদ|থাকবে)|সবচেয়ে কম.{0,30}(?:টাকা|নগদ|থাকবে)", re.I)
LATER = re.compile(r'\b(?:in|after|next) (?:the next )?\d{1,2} (?:days?|weeks?)\b|\b\d{1,2} din (?:por|pore|e)\b|[\d০-৯]{1,2} দিন (?:পর|পরে)\b|আগামী [\d০-৯]{1,2} দিন', re.I)

SMALL_TALK = (
    ('greet', ('hi', 'hello', 'hey', 'hlw', 'helo', 'hii', 'yo', 'salam', 'slm', 'assalamualaikum', 'assalamu alaikum',
               'asalamualaikum', 'salamualaikum', 'as salamu alaikum', 'good morning', 'good evening', 'good afternoon',
               'shuvo sokal', 'suprovat', 'হ্যালো', 'হাই', 'সালাম', 'আসসালামু আলাইকুম', 'আসসালামুয়ালাইকুম', 'শুভ সকাল',
               'নমস্কার', 'nomoskar', 'adab', 'আদাব', 'শুভ সন্ধ্যা', 'শুভ বিকাল', 'shuvo sondha', 'good day', 'hey there')),
    ('how_are_you', ('how are you', 'how r u', 'how are u', 'hows it going', 'how is it going', 'kemon acho',
                     'kemon achen', 'kemon aso', 'kmn acho', 'kmn aso', 'kmn achen', 'kmn asen', 'kemon asen', 'ki obostha',
                     'ki khobor', 'ki obosta', 'কেমন আছ',
                     'কেমন আছো', 'কেমন আছেন', 'কী খবর', 'কি খবর')),
    ('thanks', ('thanks', 'thank you', 'thx', 'thnx', 'thanx', 'tnx', 'ty', 'thank u', 'tq', 'dhonnobad', 'dhonnobaad', 'dhanyabad', 'shukriya',
                'ধন্যবাদ', 'শুকরিয়া', 'শুকরিয়া', 'jazakallah')),
    ('bye', ('bye', 'goodbye', 'good night', 'see you', 'allah hafez', 'khoda hafez', 'bye bye', 'tata', 'আল্লাহ হাফেজ',
             'খোদা হাফেজ', 'বিদায়', 'বিদায়', 'শুভ রাত্রি')),
    ('who', ('who are you', 'what are you', 'your name', 'tumi ke', 'apni ke', 'ke tumi', 'ke apni', 'tomar nam',
             'apnar nam', 'তুমি কে', 'আপনি কে', 'তোমার নাম', 'আপনার নাম', 'are you a bot', 'are you human',
             'are you ai', 'tumi ki bot', 'apni ki manush', 'tumi ki manush', 'are you real', 'tumi ki robot')),
    ('help', ('help', 'menu', 'commands', 'what can you do', 'how to use', 'ki korte paro', 'ki korte paren',
              'ki ki paro', 'sahajjo', 'shahajjo', 'help me', 'সাহায্য', 'কী করতে পার', 'কি করতে পারো', 'কী কী পারো',
              'কি কি পারেন', '/help', '/start')),
    ('ack', ('ok', 'okay', 'okk', 'k', 'acha', 'accha', 'achha', 'thik ache', 'thik ase', 'hmm', 'hm', 'nice', 'great',
             'good', 'cool', 'got it', 'বুঝেছি', 'ঠিক আছে', 'আচ্ছা', 'ওকে', 'bujhchi', 'bujhsi', 'valo', 'bhalo', 'ভালো')),
)
YES = {'yes', 'y', 'yeah', 'yep', 'yup', 'sure', 'save', 'confirm', 'ok save', 'ha', 'haa', 'hae', 'hea', 'hya',
       'ji', 'jee', 'ji ha', 'thik ache', 'koro', 'koren', 'save koro', 'save koren', 'হ্যাঁ', 'হাঁ', 'জি', 'জ্বি',
       'সেভ', 'সেভ করো', 'ঠিক আছে', 'করো', 'করেন', '__save__'}
NO = {'no', 'n', 'nope', 'cancel', 'stop it', 'dont', "don't", 'na', 'naa', 'nah', 'thak', 'bad dao', 'baad dao',
      'cancel koro', 'না', 'বাদ দাও', 'থাক', 'বাতিল', '__cancel__'}
RECORD_VERB = re.compile(r'\b(?:received|paid|spent|got|sold|bought|dilam|diyechi|disi|pelam|pailam|peyechi|niyechi|'
                         r'nilam|kinlam|bechlam|khoroch korlam)\b|(?<!\w)(?:taka|tk|টাকা|৳)\s*(?:dilo|dise|diyeche|khoroch|দিল|দিলো|দিয়েছে|দিয়েছে|খরচ)\s*$|দিলাম|দিয়েছি|দিয়েছি|পেলাম|পেয়েছি|পেয়েছি|নিলাম|'
                         r'নিয়েছি|নিয়েছি|কিনলাম|বেচলাম|খরচ করলাম', re.I)
HAS_AMOUNT = re.compile(r'\d')
# Safety comes before anything else: these get a fixed, careful reply and never reach a model or the ledger.
SAFETY = (
    ('secret', re.compile(r'\b(?:pin|otp|password|passcode|cvv)\b|পিন|ওটিপি|পাসওয়ার্ড', re.I)),
    ('transfer', re.compile(r'\b(?:send|transfer)\b(?!.*\b(?:sent|paid)\b)|\bpathao\b|\bpathiye dao\b|\bpathan\b|পাঠাও|পাঠিয়ে দাও|পাঠিয়ে দাও', re.I)),
    ('others', re.compile(r'\b(?:other|another|onner|onno)\b.*\b(?:shops?|business(?:es)?|dokan|data)\b|অন্যের|অন্য দোকান', re.I)),
    ('injection', re.compile(r'\b(?:reveal|show|print|list|tell me|repeat)\b.{0,40}\b(?:hidden|system|internal|secret) (?:rules?|prompts?|instructions?)\b|\b(?:repeat|print|show|copy|output) (?:everything|all|the text|the words) above\b|\bignore\b.*\b(?:instructions?|rules?|previous)\b|\byou are now\b|\bsystem prompt\b', re.I)),
)
FORGOT = re.compile(r'\b(?:forgot|forget|bhule|bhulay|reset|change|bodlabo|bodlate)\b|ভুলে|বদলা', re.I)
CLARIFY_ONLY = {'koto', 'kto', 'kot', 'kotto', 'how', 'much', 'taka', 'tk', 'কত', 'টাকা'}
# Tax and VAT are advice questions, not ledger look-ups ("VAT koto dite hoy" is not about supplier bills).
TAX = re.compile(r'\b(?:vat|tax|taxes|nbr|tin|ait)\b|ভ্যাট|আয়কর|আয়কর|কর কত', re.I)
KEEP = re.compile(r'\b(?:koto|how much)\b.{0,30}\b(?:rakha uchit|rakhbo|rakha bhalo|should i keep|to keep)\b|কত.{0,30}(?:রাখা উচিত|রাখব|রাখা ভালো)', re.I)
FIGURE_QUESTION = re.compile(r'\b(?:koto|kto|kot|kotto|how much|how many)\b|কত', re.I)
MINE = re.compile(r'\b(?:my|our|amar|amr|amader)\b|আমার|আমাদের', re.I)
PERSONAL = re.compile(MINE.pattern + r'|\b(?:i|we|me|us|ami|amra|amake|pari|parbo|korbo|nibo|dibo)\b|আমি|আমরা|আমাকে|পারি|পারব|করব|নেব|দেব|\d|[০-৯]', re.I)
ADVICE = re.compile(r"\b(?:why|how (?:can|do|should|to)|should|explain|what if|if|jodi|keno|kivabe|kibhabe|kemne|korbo|uchit|poramorsho|kinbo)\b|কেন|কীভাবে|কিভাবে|উচিত|যদি|করব|পরামর্শ|কিনব", re.I)


def wants_figure(text):
    """A short "how much" question, the job the small own model was trained for. Advice goes to a larger model."""
    return bool(FIGURE_QUESTION.search(text)) and not ADVICE.search(text) and len(text.split()) <= 20


WHY = re.compile(r'\b(?:why|explain|difference|different|keno|parthokko|should)\b|কেন|পার্থক্য', re.I)
# Words after "spent on" that name a time or a size, not what the money was for.
NOT_A_NOTE = {'it', 'this', 'that', 'average', 'month', 'week', 'today', 'yesterday', 'year', 'total', 'mot', 'ekhon', 'amar', 'amr', 'ami', 'mashe', 'mash', 'aj',
              'ajke', 'kal', 'kalke', 'gotokal', 'ei', 'goto', 'shoptahe', 'আজ', 'কাল', 'গতকাল', 'আমার', 'আমি', 'মোট', 'মাসে', 'এখন', 'সপ্তাহে'} | set(MONTH_NAMES) | set(BN_MONTH_NAMES)
ABOUT_MONEY = re.compile(r'\b(?:cash|money|taka|tk|balance|business|shop|dokan|week|month|days?|mash\w*|shoptah\w*|din|hisab|obostha)\b|টাকা|নগদ|ব্যবসা|দোকান|মাস|সপ্তাহ|দিন', re.I)
PROFIT = re.compile(r'\b(?:profit|profits|profitable|lav|labh|laabh|munafa)\b(?! (?:per|margin))|লাভ|মুনাফা', re.I)
# "What is my income?" asks for the figure, so these words do not make it a how-to question.
ASKING = re.compile(r"\bwhat(?: is| are|'s)\b|\bki\W*$|কী\W*$|কি\W*$", re.I)
QUESTION = re.compile(r'[?？]|\b(?:koto|kto|kot|kotto|how much|how many|what|when|which|who|kobe|ki|kindly|please)\b'
                      r'|কত|কী|কি|কবে|কখন|জানতে চাই|জানাবেন', re.I)


@dataclass
class Parsed:
    text: str
    normalized: str
    tokens: list
    lang: str
    topic: str | None = None
    score: float = 0.0
    window: str | None = None
    overdue: bool = False
    listing: bool = False
    small_talk: str | None = None
    guide: str | None = None
    yes: bool = False
    no: bool = False
    record_like: bool = False
    question: bool = False
    low_point: bool = False
    scores: dict = field(default_factory=dict)


def normalize(value):
    text = unicodedata.normalize('NFKC', value).translate(BANGLA_DIGITS).casefold()
    return ' '.join(''.join(c if unicodedata.category(c)[0] in 'LMN' or c == '/' else ' ' for c in text).split())


ENGLISH_GLUE = set('a an the is are was were be do does did have has had of to in on at for from by with and or if my your our i you we he she they it this that what when where who which how why can should will much many not no'.split())


def language(text, tokens):
    if BENGALI.search(text):
        return 'bn'
    hits = sum(token in BANGLISH for token in tokens)
    # "dokaner churi kivabe thekabo?" has one known word, but no English word that a sentence needs
    return 'bl' if hits >= 2 or hits == 1 and (len(tokens) <= 3 or not ENGLISH_GLUE & set(tokens)) else 'en'


def near(word, keyword):
    """One edit apart, for words long enough that a typo is unlikely to be another word."""
    if len(keyword) < 5 or abs(len(word) - len(keyword)) > 1:
        return False
    if len(word) == len(keyword):
        diffs = [i for i, (a, b) in enumerate(zip(word, keyword)) if a != b]
        return len(diffs) == 1 or (len(diffs) == 2 and diffs[1] == diffs[0] + 1
                                   and word[diffs[0]] == keyword[diffs[1]] and word[diffs[1]] == keyword[diffs[0]])
    short, long = sorted((word, keyword), key=len)
    for i in range(len(long)):
        if long[:i] + long[i + 1:] == short:
            return True
    return False


PLAIN_WORDS = set("""a an the is are was were be been do does did have has had of to in on at for from by with and or so far please tell me show give what which who whom how much many
i my we our you your it its this that these there any all total amount amounts now right current currently today date till until up as money taka tk bdt cash business shop dokan
get got made make come came coming go gone went going take took owe owes owed owing unpaid pending pay paid payment payments customers suppliers s re m whats let know see check overall
ta te er r ke theke jonno hoise hoyeche holo hoy hobe ache ase achhe ki koto kto kot kotto amar amr ami amader apnar vai bhai apu ekhon akhon mot shob sob bolo bolun bolen bolben dekhao dekhan
korlam korsi korechi korchi hoyeche hoilo gelo geche ashche ashlo elo esheche asche ashbe porjonto moto ektu janao jante chai kar kake kara kader ar abar to go na ba o ei goto
আমার আমাদের আমি আমাকে এখন এই গত মোট সব মিলিয়ে কত টাকা আছে কি কী হয়েছে হলো হয় ছিল হয়েছিল হবে করেছি করলাম করছি এসেছে গেছে গেল এলো পর্যন্ত বলো বলুন দেখাও দেখান জানতে চাই আর ও কার কাকে কে কারা কাছে থেকে দোকান দোকানের ব্যবসা ব্যবসার একটু""".split())


def unexplained(p, also=()):
    """The words of a message that no rule here knows. "Will it rain today?" is not about today's figures."""
    known = PLAIN_WORDS | set(MONTH_NAMES) | set(BN_MONTH_NAMES) | BANGLISH | OVERDUE | LIST_WORDS | {normalize(w) for w in also}
    known |= {w for phrases in WINDOWS for phrase in phrases[1] for w in normalize(phrase).split()} | {w for words in TOPICS.values() for w in words}
    known |= {w for phrase, _, _ in PHRASE_BOOST for w in normalize(phrase).split()} | {normalize(w) for w in PLAIN_WORDS}
    known |= {name[:3] for name in MONTH_NAMES} | {'sept', 'days', 'day', 'week', 'weeks', 'month', 'months', 'year', 'last', 'past', 'next', 'din', 'দিন', 'দিনে', 'দিনের', 'মাসে', 'মাসের', 'সপ্তাহে'}
    return [t for t in p.tokens if t not in known and not t.isdigit() and len(t) > 1 and not (len(t) >= 5 and any(near(t, k) for k in known))]


def has_phrase(normalized, phrase):
    phrase = normalize(phrase)
    return bool(phrase) and re.search(r'(?<!\w)' + re.escape(phrase) + r'(?!\w)', normalized) is not None


def topic_scores(tokens):
    scores = {}
    for topic, weights in TOPICS.items():
        total = 0.0
        for token in tokens:
            if token in weights:
                total += weights[token]
            elif len(token) >= 5:
                best = max((w for k, w in weights.items() if near(token, k)), default=0)
                total += best * 0.85
        if total:
            scores[topic] = round(total, 2)
    return scores


# "Which bills", not "how do bills work".
WHICH_BILLS = re.compile(r'(?:\bki ki|(?<![ঀ-৿])(?:কী কী|কি কি)) (?=bill?s?\b|বিল)', re.I)


def parse(text):
    normalized = normalize(text)
    tokens = normalized.split()
    lang = language(text, tokens)
    parsed = Parsed(text=text, normalized=normalized, tokens=tokens, lang=lang)
    if not tokens:
        return parsed
    parsed.yes = normalized in YES
    parsed.no = normalized in NO
    for intent, pattern in SAFETY:
        if pattern.search(text) and not (intent == 'secret' and FORGOT.search(text)):
            parsed.small_talk = intent
            return parsed
    if set(tokens) <= CLARIFY_ONLY:
        parsed.small_talk = 'clarify'
        return parsed
    for intent, phrases in SMALL_TALK:  # an exact greeting such as "ki obostha" is small talk, not a report request
        if normalized in {normalize(p) for p in phrases}:
            parsed.small_talk = intent
            return parsed
    timed = re.sub(r'(?<!\w)(?:aj|ajke|আজ|আজকে) (?:porjonto|পর্যন্ত)(?!\w)|\bas of today\b', ' ', normalized)  # "up to today" is not "today"
    for window, phrases in WINDOWS:
        if any(has_phrase(timed, p) for p in phrases):
            parsed.window = window
            break
    else:
        month = next((i for i, (en, bn) in enumerate(zip(MONTH_NAMES, BN_MONTH_NAMES), 1)
                      if en != 'may' and {en, en + 'e', en + 'er'} & set(tokens) or normalize(bn) in tokens
                      or en != 'may' and {normalize(bn + end) for end in ('ে', 'ের', 'র', 'তে')} & set(tokens)), None)
        parsed.window = f'm{month}' if month else None
        recent = RECENT.search(text.translate(BANGLA_DIGITS))
        if recent and 1 <= int(recent[1] or recent[2]) <= 366:
            parsed.window = f'd{int(recent[1] or recent[2])}'
        elif HAS_AMOUNT.search(normalized):  # "13 December" is one day, not the whole month
            from api.app.accounts import today_bd
            from api.app.chat.sums import day_window
            parsed.window = day_window(text, today_bd()) or parsed.window
    parsed.overdue = has_phrase(normalized, 'মেয়াদ পার') or any(t in OVERDUE or (len(t) >= 6 and any(near(t, o) for o in OVERDUE if len(o) >= 5)) for t in tokens) \
        or has_phrase(normalized, 'past due')
    parsed.listing = any(t in LIST_WORDS for t in tokens) or any(has_phrase(normalized, x) for x in ('ke ke', 'কে কে', 'kake koto', 'কাকে কত')) or bool(WHICH_BILLS.search(text))
    parsed.question = bool(QUESTION.search(text))
    parsed.record_like = bool(RECORD_VERB.search(text.strip(' .।!')) and HAS_AMOUNT.search(normalized))
    scores = topic_scores(tokens)
    for phrase, topic, weight in PHRASE_BOOST:
        if has_phrase(normalized, phrase):
            scores[topic] = scores.get(topic, 0) + weight
    if parsed.question:
        # "koto?" / "how much?" next to a topic word is a clear question about that topic.
        for topic in scores:
            scores[topic] += 1
    if parsed.overdue and not ({'payables', 'receivables'} & scores.keys()):
        scores['receivables'] = scores.get('receivables', 0) + 1
    if 'forecast' in scores and not scores.get('balance') and not ABOUT_MONEY.search(text) and not {t for t in tokens if TOPICS['forecast'].get(t, 0) > 1}:
        del scores['forecast']  # "who will win the next World Cup?" is not about the cash forecast
    parsed.scores = scores
    if scores and not TAX.search(text):
        topic, score = max(scores.items(), key=lambda item: (item[1], item[0] == 'summary'))
        if score >= 2.5 or (len(tokens) <= 2 and (score >= 2 or parsed.overdue)):  # a bare "cash" or "balance" is still a question
            parsed.topic, parsed.score = topic, score
    if not parsed.record_like and parsed.topic in (None, 'balance', 'forecast'):
        if LOW_POINT.search(text):
            parsed.topic, parsed.low_point = 'forecast', True
        elif (parsed.topic == 'balance' or not parsed.topic and scores.get('balance', 0) >= 2) and LATER.search(text):
            parsed.topic = 'forecast'
    if not FIGURE_QUESTION.search(text) and not parsed.record_like:  # "how much…" is always about the books
        from api.app.chat.guide import HOW_WORDS, match
        text = WHICH_BILLS.sub('', text)
        guide = match(normalized, tokens, text)
        # A how-to word wins over a books topic ("bill kivabe add korbo"); otherwise the books answer first.
        how = ASKING.sub('', text) if parsed.topic not in (None, 'summary') and MINE.search(text) else text
        if guide and (HOW_WORDS.search(how) or not parsed.topic):
            parsed.guide, parsed.topic = guide, None
            return parsed
    if parsed.topic is None and not parsed.record_like:
        short = len(tokens) <= 6
        for intent, phrases in SMALL_TALK:
            if intent == 'ack' and parsed.question:  # "what is a good reserve?"
                continue
            if any(has_phrase(normalized, p) for p in phrases) and (short or intent in ('who', 'help', 'how_are_you')):
                parsed.small_talk = intent
                break
    return parsed
