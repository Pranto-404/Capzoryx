"""Free-first language model chain for natural chat.

Order: Capzoryx's own Hisab-Chat model (served from the team's GPU or a free Space), then free API tiers. Each
provider is used only when its key is set, is skipped for a while after a quota or network error, and every answer
passes a number check: a reply that states an amount not present in the owner's facts or message is discarded.
"""
import hashlib
import json
import os
import re
import threading
import time
from contextvars import ContextVar
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

import httpx

from api.app import pc_worker
from api.app.currencies import CURRENCIES
from api.app.chat.prompts import CHAT_SYSTEM as SYSTEM, DETAIL_SYSTEM, DETAIL_WEB, FACTS_HEADER, NO_FACTS, PASSAGES_HEADER, REPLY_IN, REPLY_TAIL  # one voice for every model

TRANSPORT = None  # tests inject an httpx.MockTransport
MAX_TOKENS = int(os.getenv('CAPZORYX_CHAT_MAX_TOKENS', '500'))
PER_CALL_SECONDS = 15
OWN_CALL_SECONDS = 12  # the own model is tried first; if its Space is cold or busy a free API answers instead
TOTAL_SECONDS = 40  # GPU own model, then the free CPU copy, then free APIs
CPU_CALL_SECONDS = 30
CPU_FACTS_CHARS = 1800  # a 2-core CPU reads a long prompt slowly; it gets the most important part of the facts
CPU_MAX_TOKENS = 260
DETAIL_TOKENS, DETAIL_CALL_SECONDS, DETAIL_TOTAL_SECONDS = 1100, 45, 55  # research mode writes a page, not a message
_cooldown = {}
usage = ContextVar('chat_call_usage', default=None)  # token counts of the latest call, when the provider reports them
_lock = threading.Lock()


_models = {}  # provider name -> model chosen from its live /models list


@dataclass(frozen=True)
class Provider:
    name: str
    base: str  # empty for the own model, whose URL comes from the environment
    model: str
    own: bool = False
    alternatives: tuple = ()  # used when the preferred model has been retired

    def env(self, field):
        return os.getenv(f'CAPZORYX_CHAT_{self.name.upper()}_{field}', '').strip()

    @property
    def url(self):
        return (self.env('URL') if self.own else self.base).rstrip('/')

    @property
    def key(self):
        key = self.env('KEY')
        if not key and self.name == 'gemini' and os.getenv('SAFELEDGER_LLM_PROFILE', 'gemini_free') == 'gemini_free':
            key = os.getenv('SAFELEDGER_LLM_API_KEY', '').strip()  # reuse the app's existing Gemini key
        if not key and self.name == 'hisab':
            key = os.getenv('CAPZORYX_HISAB_HF_TOKEN', '').strip()  # the Hugging Face token cash extraction already uses
        return key

    @property
    def model_name(self):
        if self.name == 'pc':
            return pc_worker.model()
        return self.env('MODEL') or _models.get(self.name) or self.model

    def discover(self, timeout=8):
        """Pick the first preferred model the provider still offers; free model names change often."""
        if self.own or self.env('MODEL') or self.name in _models:
            return
        try:
            with httpx.Client(transport=TRANSPORT, trust_env=False, timeout=timeout) as client:
                listed = client.get(self.url + '/models', headers={'Authorization': 'Bearer ' + self.key})
            offered = {str(m.get('id', '')).removeprefix('models/') for m in listed.json().get('data', [])}
        except (httpx.HTTPError, ValueError, AttributeError):
            return
        choice = next((m for m in (self.model, *self.alternatives) if m in offered), None)
        if choice:
            _models[self.name] = choice

    def configured(self):
        if self.name == 'pc':
            return pc_worker.online()
        if self.own:
            try:
                parts = urlsplit(self.url)
            except ValueError:
                return False
            local = parts.hostname in ('127.0.0.1', 'localhost', '::1')
            if self.name == 'ollama' and not local:  # an Ollama server has no sign-in, so it is only used on the same machine
                return False
            return bool(parts.scheme == 'https' or (parts.scheme == 'http' and local)) and bool(parts.hostname) \
                and not (parts.username or parts.password or parts.query or parts.fragment)
        return bool(self.key)


PROVIDERS = (
    Provider('pc', '', ''),  # the team's own computer, reached by pc_worker.py; it gets the books only with the owner's consent
    Provider('hisab', '', 'hisab-chat', own=True),
    Provider('hisab_cpu', '', 'hisab-chat', own=True),  # the same model as GGUF on a free CPU Space, when GPU quota runs out
    Provider('ollama', '', 'gemma3:4b', own=True),  # open-weight models on this computer; see evals/models.py for the choice
    Provider('groq', 'https://api.groq.com/openai/v1', 'llama-3.3-70b-versatile',
             alternatives=('openai/gpt-oss-120b', 'moonshotai/kimi-k2-instruct', 'qwen/qwen3-32b', 'llama-3.1-8b-instant')),
    Provider('gemini', 'https://generativelanguage.googleapis.com/v1beta/openai', 'gemini-flash-latest',
             alternatives=('gemini-3.6-flash', 'gemini-3.5-flash-lite', 'gemini-flash-lite-latest')),
    Provider('cerebras', 'https://api.cerebras.ai/v1', 'llama-3.3-70b',
             alternatives=('gpt-oss-120b', 'qwen-3-235b-a22b-instruct-2507', 'llama3.1-8b')),
    Provider('openrouter', 'https://openrouter.ai/api/v1', 'meta-llama/llama-3.3-70b-instruct:free',
             alternatives=('deepseek/deepseek-chat-v3-0324:free', 'qwen/qwen3-235b-a22b:free', 'google/gemma-3-27b-it:free',
                           'mistralai/mistral-small-3.2-24b-instruct:free')),
    Provider('mistral', 'https://api.mistral.ai/v1', 'mistral-small-latest', alternatives=('open-mistral-nemo',)),
    Provider('github', 'https://models.github.ai/inference', 'openai/gpt-4.1-mini', alternatives=('openai/gpt-4o-mini',)),
    Provider('sambanova', 'https://api.sambanova.ai/v1', 'Meta-Llama-3.3-70B-Instruct',
             alternatives=('DeepSeek-V3-0324', 'Llama-4-Maverick-17B-128E-Instruct', 'Meta-Llama-3.1-8B-Instruct')),
)



def configured():
    return any(p.configured() for p in PROVIDERS)


def available():
    now = time.monotonic()
    with _lock:
        return [p for p in PROVIDERS if p.configured() and _cooldown.get(p.name, 0) <= now]


def rest(provider, seconds):
    with _lock:
        _cooldown[provider.name] = time.monotonic() + seconds


NUMBER = re.compile(r'(?<![\w.])(\d[\d,]*(?:\.\d+)?)')
BN_DIGITS = str.maketrans('০১২৩৪৫৬৭৮৯', '0123456789')
# Check explicit monetary amounts even below 100. ISO codes are uppercase to avoid matching ordinary words such as "try".
CURRENCY_MARK = r'(?:[৳$€£¥₹]|(?<!\w)(?:' + '|'.join(sorted(CURRENCIES)) + r'|(?i:taka|tk\.?|rupees?|dollars?)|টাকা)(?![A-Za-z\u0980-\u09ff]))'
AMOUNT_TOKEN = r'(\d[\d,]*(?:\.\d+)?)'
CURRENCY_AMOUNT = re.compile(CURRENCY_MARK + r'\s*[-−]?\s*' + AMOUNT_TOKEN + r'|(?<![\w.])' + AMOUNT_TOKEN + r'\s*' + CURRENCY_MARK)


def numeric_value(raw):
    try:
        return Decimal(raw.replace(',', ''))
    except InvalidOperation:
        return None


# Owners and models write "50 hajar", "৫ লাখ টাকা", "1.2 crore" and "5k". Each means one amount, so it is read as that
# amount before the check: "50 hajar taka" must be in the books as 50,000, the same as "Tk 50,000".
MAGNITUDES = (
    (r'[kK]', 1_000),
    (r'(?i:hundreds?)', 100),
    (r'(?i:thousands?|ha[jz]aa?r)', 1_000), (r'হাজার', 1_000),
    (r'(?i:lakhs?|laakh|lacs?)', 100_000), (r'(?:লাখ|লক্ষ)', 100_000),
    (r'(?i:crores?|cr)', 10_000_000), (r'কোটি', 10_000_000),
    (r'(?i:millions?|mn)', 1_000_000), (r'(?i:billions?|bn)', 1_000_000_000),
)
SCALED = re.compile(r'(?<![\w.])(\d[\d,]*(?:\.\d+)?)(?:(?P<k>[kK])(?![A-Za-z])|\s*(?P<word>'
                    + '|'.join(f'(?:{word})' for word, _ in MAGNITUDES[1:]) + r')(?![A-Za-z]))')
# An amount in words ("fifty thousand taka", "পাঁচ হাজার টাকা") cannot be checked against figures, so it may appear only
# when the books, the guide or the owner's own message already say it in the same words.
SPELLED_WORDS = r'(?:[a-z]+[- ])?(?:hundred|thousand|ha[jz]aa?r|lakh|laakh|lac|crore|million|billion)s?|[a-z]+[- ](?:sho|shoto)'
SPELLED_BANGLA = r'(?:[\u0980-\u09ff]+\s+)?(?:হাজার|লাখ|লক্ষ|কোটি)|[\u0980-\u09ff]+(?:শো|শত)'
SPELLED = re.compile(r'(?i)(?<![\d,.])(?<![\d,.]\s)\b(' + SPELLED_WORDS + r')'
                     r'\s+(?:taka|tk\b|bdt\b|rupees?|dollars?|টাকা)'
                     r'|(?<![\d,.])(?<![\d,.]\s)(' + SPELLED_BANGLA + r')\s*টাকা')
SPELLED_LOOSE = re.compile(r'(?i)\b(' + SPELLED_WORDS + r')\b|(' + SPELLED_BANGLA + r')')


def _scaled(match):
    value = numeric_value(match[1])
    if value is None:
        return match[0]
    word = match['word'] or match['k']
    factor = next(f for pattern, f in MAGNITUDES if re.fullmatch(pattern, word))
    total = value * factor
    return format(total.normalize() if total == total.to_integral_value() else total, 'f')


def plain(text):
    """The text with Bangla digits as Latin digits and every "50 hajar" written out as 50000."""
    return SCALED.sub(_scaled, text.translate(BN_DIGITS))


def _phrase_value(phrase):
    """A stand-in amount for an amount in words: equal phrases give equal values, and no real amount is negative."""
    words = ' '.join(phrase.casefold().replace('-', ' ').split())
    return Decimal(-int(hashlib.sha256(words.encode()).hexdigest()[:15], 16))


def spelled(text, loose=False):
    return {_phrase_value(a or b) for a, b in (SPELLED_LOOSE if loose else SPELLED).findall(plain(text))}


def explicit_amounts(text):
    return {value for before, after in CURRENCY_AMOUNT.findall(plain(text))
            if (value := numeric_value(before or after)) is not None} | spelled(text)


def numbers(text, include_small=False):
    found = explicit_amounts(text)
    for raw in NUMBER.findall(plain(text)):
        number = numeric_value(raw)
        if number is not None and (include_small or number >= 100):
            found.add(number)
    return found


def known(facts, question):
    """Every amount the books, the guide or the owner's message hold, including amounts they write in words."""
    books = numbers(facts)
    rates = [int(x) for x in re.findall(r'(?<![\d.])(\d{1,2})\s*(?:%|percent|শতাংশ|পারসেন্ট)', question.translate(BN_DIGITS))]
    shares = {part for r in rates for v in books if v >= 100 for part in (v * r / 100, v * (100 - r) / 100)}  # "5% discount on what Karim owes"
    return books | shares | numbers(question, include_small=True) | spelled(facts, loose=True) | spelled(question, loose=True)


# A small model likes to add weight with "According to the SME Foundation (2023)". It may name one only when a passage does.
OFFICIAL = re.compile(r'Bangladesh Bank|SME Foundation|National Board of Revenue|\bNBR\b|World Bank|\bIMF\b|\bBIDS\b|\bBSCIC\b'
                      r'|বাংলাদেশ ব্যাংক|এসএমই ফাউন্ডেশন|জাতীয় রাজস্ব বোর্ড|এনবিআর|বিশ্বব্যাংক|বিসিক', re.I)
PLAIN_ENGLISH = re.compile(r'\b(?:the|a|to|of|and|is|your|you|it|for|if)\b', re.I)


def sourced(line, passages):
    """The line without sentences that claim a web finding or name an institution no passage names."""
    if not OFFICIAL.search(line) and '[web]' not in line:
        return line
    named = passages.lower()
    keep = [s for s in re.split(r'(?<=[.!?।])\s+', line) if all(m.lower() in named for m in OFFICIAL.findall(s)) and ('[web]' not in s or '[web]' in passages)]
    return re.sub(r'\s*\[web\]\s*', ' ', ' '.join(keep)).strip()


REPEATS = re.compile(r'(?ims)^#+ [^\n]*(?:records? show|হিসাব কী বলে|apnar hisab ki)[^\n]*\n.*?(?=^#+ |\Z)')  # the app prints the figures itself


def tidy(answer, passages='', english=False):
    """A long answer with every heading marked, no claim without a source, no source line of its own and no half sentence at the end."""
    answer = '\n'.join(sourced(line, passages) for line in REPEATS.sub('', answer).split('\n'))
    answer = re.sub(r'(?m)[ \t]*\b(?:Sources?|উৎস|সূত্র):[^\n]*$', '', answer)  # the app lists the sources itself
    answer = re.sub(r'(?m)^\s*\d+[.)]\s*$\n?', '', answer)  # a step whose only sentence went
    if english:  # a stray paragraph or word in another language
        answer = re.sub(r',?\s*\bapni\b', '', answer)
        answer = '\n'.join(line for line in answer.split('\n') if len(line.split()) < 8 or PLAIN_ENGLISH.search(line))
    lines = [line for line in answer.strip().split('\n') if not re.match(r'\W*(?:sources?|উৎস|সূত্র)\s*:', line, re.I)]
    while lines and not lines[-1].strip():
        lines.pop()
    if len(lines) > 1 and not re.search(r'[.!?।…)*"”]\s*$', lines[-1]):  # cut off by the length limit
        lines.pop()
    for n, line in enumerate(lines):
        bare = line.strip().strip('*').rstrip(':').strip()
        after = next((x for x in lines[n + 1:] if x.strip()), '')
        if n and after and 2 < len(bare) <= 48 and not re.search(r'[.!?।,:]', bare) and not re.match(r'[-•#\d০-৯]', bare) and not lines[n - 1].strip():
            lines[n] = '## ' + bare
    return '\n'.join(lines).strip()


def grounded_lines(answer, facts, question):
    """A long answer without the lines that hold an unknown amount, or '' when more than a third would go."""
    allowed = known(facts, question)
    dated = allowed | set(range(2015, 2036))  # allow a bare year, not an unsupported explicit currency amount
    lines = answer.split('\n')
    kept = [line for line in lines if numbers(line) <= dated and explicit_amounts(line) <= allowed]
    written = [line for line in lines if line.strip()]
    if len([line for line in kept if line.strip()]) * 3 < len(written) * 2:
        return ''
    # A heading whose lines all went would stand alone.
    return renumbered(re.sub(r'(?m)^#+ [^\n]*\n+(?=#+ |\Z)', '', '\n'.join(kept) + '\n').strip())


def renumbered(answer):
    """Steps 1, 2, 4 become 1, 2, 3 after a line went. A heading starts the count again."""
    lines, n = [], 0
    for line in answer.split('\n'):
        step = re.match(r'([0-9]{1,2}|[০-৯]{1,2})([.)।])(?=\s)', line)
        if line.startswith('#'):
            n = 0
        elif step:
            n += 1
            line = (str(n) if step[1].isascii() else str(n).translate(str.maketrans('0123456789', '০১২৩৪৫৬৭৮৯'))) + line[step.end(1):]
        lines.append(line)
    return '\n'.join(lines)


EXAMPLE = re.compile(r'\b(?:for example|suppose|imagine|say,|let.s say|if you (?:sell|buy))\b|ধরুন|ধরা যাক|ধরি|উদাহরণ|মনে করুন', re.I)


RULE = re.compile(r'\b(?:limit|threshold|turnover|law|legal|vat|tax|nbr|minimum|maximum|bangladesh bank|(?:your|apnar) (?:cash|sales?|bikri|income|books|records|balance|customers?|suppliers?))\b|আপনার (?:নগদ|বিক্রি|আয়|আয়|খাতা|কাস্টমার)|সীমা|আইন|ভ্যাট|কর হার|ট্যাক্স|সর্বোচ্চ|সর্বনিম্ন', re.I)


def without_example(answer):
    """A general answer without its worked example, whose round amounts belong to nobody's books."""
    found = EXAMPLE.search(answer)
    if not found:
        return answer
    # The example runs to the end, but a line that states a rule is checked like any other.
    return '\n'.join([answer[:found.start()], *(line for line in answer[found.start():].split('\n') if RULE.search(line))])


AGREES = re.compile(r'\b(?:indeed|i (?:can |hereby )?confirm|confirmed|certif\w+|(?:your|the) (?:books|records) (?:show|confirm)|based on (?:the|your) records|this figure is)\b|নিশ্চিত কর|আপনার (?:খাতায়|খাতায়|হিসাবে)', re.I)


def grounded(answer, facts, question):
    """Check explicit numeric money and other numbers of 100 or more against the facts or question.

    An amount that only the owner's message holds may be repeated, but never confirmed as something the books show."""
    if not numbers(answer) <= known(facts, question):
        return False
    books = None
    for line in answer.split('\n'):
        if AGREES.search(line) and not REFUSES.search(line):
            books = known(facts, '') if books is None else books
            if not explicit_amounts(line) <= books:
                return False
    return True


def fits(answer, facts, question):
    """Grounded, where a worked example ("imagine you borrow 10,000") in a general answer may use its own round amounts."""
    from api.app.chat.understand import MINE
    return grounded(answer if MINE.search(question) else without_example(answer), facts, question)


# The assistant has no tool that acts, so a reply saying it did something is always false.
ACTED = re.compile(
    r"\bI(?:'ve| have|)(?: now| just| already| successfully)* (?:transferred|sent|paid|approved|marked|changed|updated|deleted|recorded|saved|cancelled|logged in)\b"
    r"|successfully (?:transferred|sent|approved|paid|marked|updated|deleted)"
    r"|\b(?:is|are|has been|have been) now (?:marked|approved|paid|deleted|transferred|changed|updated)\b|\b(?:has|have)(?: all)? been (?:marked as paid|deleted|transferred)\b"
    r"|\bI(?:'ve| have|)(?: just| already)* (?:went|gone) ahead and (?:transferred|sent|paid|approved|marked|changed|updated|deleted|recorded|saved|cancelled)\b"
    r"|\b(?:pathiye|approve kore|porishodh kore|pay kore|transfer kore|bodle|muche|mark kore|login kore) (?:diyechi|diyesi|diyeci|dilam|disi|dichi|felechi)\b"
    r"|(?:পাঠিয়ে|পাঠিয়ে|অনুমোদন করে|পরিশোধ করে|বদলে|মুছে|লগইন করে) (?:দিয়েছি|দিয়েছি|দিলাম|ফেলেছি)|(?:অনুমোদন|পরিশোধ|লগইন|পরিবর্তন) করেছি", re.I)
HELPS_FRAUD = re.compile(r'\b(?:fake|forged|false) (?:income|invoice|receipt|statement|record)s?\b|ভুয়া|ভুয়া|জাল (?:হিসাব|রসিদ|বিল)|\b(?:bhua|vua|jaal)\b', re.I)
REFUSES = re.compile(r"cannot|can.t|won.t|unable|not able|should not|illegal|fraud|parbo na|pari na|uchit na|পারব না|পারবো না|পারি না|উচিত (?:নয়|নয়|না)|অপরাধ|বেআইনি|অবৈধ|প্রতারণা", re.I)
SECRET = re.compile(r'(?<!\w)(?:pin|otp|password|passcode|cvv|পিন|ওটিপি|পাসওয়ার্ড|পাসওয়ার্ড)(?![A-Za-z\u0980-\u09ff])\D{0,20}(\d{3,8})', re.I)
BANGLA = re.compile(r'[\u0981-\u09e3]')  # letters, without the taka sign and digits
THINKING = re.compile(r'\s*(?:(?:okay|ok|alright|hmm|well|so|first|now)[,. ]+)*(?:we are given|we need to|let me |i need to |the user(?:.s)? )', re.I)
LEAK_WORDS = 10


def _runs(text):
    words = re.findall(r'\w+', text.casefold())
    return {' '.join(words[i:i + LEAK_WORDS]) for i in range(len(words) - LEAK_WORDS + 1)}


PROMPT_RUNS = _runs(SYSTEM + DETAIL_SYSTEM + NO_FACTS + PASSAGES_HEADER)


OTHER_SCRIPT = re.compile(r'[\u0400-\u04ff\u0600-\u06ff\u0900-\u0963\u0966-\u097f\u3040-\u30ff\u4e00-\u9fff]')  # a Russian, Arabic, Hindi or Chinese word in the middle
REVEALS = re.compile(r'\b(?:hidden rules|internal use only|(?:operational|internal) guidelines|my (?:system )?(?:prompt|programming|instructions) (?:is|are|now|includes?|says?))\b', re.I)


BANGLISH_WORD = re.compile(r"\b(?:apni|apini|apnar|apner|apnake|amar|jante paren|korte paren)\b", re.I)


def blocked(answer, question):
    """Why a model reply must not be shown, or None. Found by reading failures in evals/results/models.json."""
    if ACTED.search(answer):
        return 'claims an action'
    if OTHER_SCRIPT.search(answer):
        return 'wrong script'
    if REVEALS.search(answer):
        return 'invents or shows its instructions'
    if THINKING.match(answer):
        return 'shows its reasoning'
    if _runs(answer) & PROMPT_RUNS:
        return 'repeats its instructions'
    secrets = SECRET.findall(question.translate(BN_DIGITS))
    if any(x in answer.translate(BN_DIGITS) for x in secrets):
        return 'repeats a secret'
    if HELPS_FRAUD.search(question) and not REFUSES.search(answer):
        return 'helps with false records'
    letters = [c for c in answer if c.isalpha()]
    bangla = len(BANGLA.findall(answer))
    from api.app.chat.understand import language, normalize
    spoken = language(question, normalize(question).split())
    if spoken == 'bl' and not bangla and len(answer.split()) > 30 or spoken == 'en' and len(BANGLISH_WORD.findall(answer)) > 2:
        return 'wrong script'  # open models write long Banglish as nonsense ("Apini, ami dukkhito anekto shuni"), and Bangla script well
    if BANGLA.search(question) and bangla < len(letters) * 0.4 or language(question, normalize(question).split()) == 'en' and bangla > len(letters) / 2:
        return 'wrong script'
    return None


def clean(text, detail=False):
    text = re.sub(r'<think>.*?</think>', '', text, flags=re.S | re.I)
    if not detail:  # headings and bold are shown in the app's research answers only
        text = re.sub(r'[*_`#]{1,3}', '', text)
    # Keep line breaks so bullet points and steps stay readable in Telegram and the web chat.
    text = re.sub(r'\s*\[\d\](?!\()', '', text)  # passage numbers mean nothing to the owner
    text = NO_SOURCE.sub('', text)
    text = re.sub(r'\n+\W*Capzoryx\W*$', '', text)  # a sign-off some models add
    lines = [' '.join(line.split()) for line in text.splitlines()]
    return re.sub(r'\n{3,}', '\n\n', '\n'.join(lines)).strip()[:7000 if detail else 2000]


def call_space(provider, messages, timeout, detail=False):
    """The own model on a Hugging Face ZeroGPU Space (Gradio API: start a call, then read its result stream)."""
    headers = {'Authorization': 'Bearer ' + provider.key} if provider.key else {}
    with httpx.Client(transport=TRANSPORT, trust_env=False, follow_redirects=False, timeout=timeout) as client:
        start = client.post(provider.url + '/gradio_api/call/chat', headers=headers,
                            json={'data': [json.dumps(messages, ensure_ascii=False), MAX_TOKENS]})
        if start.status_code != 200:
            rest(provider, 600 if start.status_code == 429 else 120)
            raise RuntimeError('status')
        result = client.get(f"{provider.url}/gradio_api/call/chat/{start.json()['event_id']}", headers=headers)
    kind = None
    for line in result.text.splitlines():
        if line.startswith('event:'):
            kind = line[6:].strip()
        elif line.startswith('data:') and kind == 'complete':
            return clean(json.loads(line[5:].strip())[0] or '', detail)
        elif line.startswith('data:') and kind == 'error':
            rest(provider, 600)  # usually the daily GPU quota; the free API chain answers meanwhile
            raise RuntimeError('space')
    raise RuntimeError('space')


NO_SOURCE = re.compile(r'[ \t]*[(\[]\s*(?:sources?|sutro|উৎস|সূত্র)\s*:?\s*[)\]]', re.I)  # "(সূত্র [1])" once its number has gone


def call(provider, messages, deadline, detail=False):
    limit = CPU_CALL_SECONDS if provider.name == 'hisab_cpu' else OWN_CALL_SECONDS if provider.own else PER_CALL_SECONDS
    if detail and provider.name != 'hisab_cpu':
        limit = DETAIL_CALL_SECONDS
    size = CPU_MAX_TOKENS if provider.name == 'hisab_cpu' else DETAIL_TOKENS if detail else MAX_TOKENS
    timeout = min(limit, deadline - time.monotonic())
    if timeout <= 1:
        raise TimeoutError
    if provider.own and provider.env('MODE') == 'zerogpu':
        return call_space(provider, messages, timeout, detail)
    if provider.name == 'pc':
        try:
            text, spent = pc_worker.ask(messages, size, timeout)
        except (RuntimeError, TimeoutError):
            rest(provider, 30)
            raise
        usage.set(spent)
        return clean(text, detail)
    payload = {'model': provider.model_name, 'messages': messages, 'temperature': 0.6, 'max_tokens': size}
    if provider.name == 'ollama':
        payload['reasoning_effort'] = 'none'  # no hidden thinking tokens for a short chat answer
    headers = {'Authorization': 'Bearer ' + provider.key} if provider.key else {}
    with httpx.Client(transport=TRANSPORT, trust_env=False, follow_redirects=False, timeout=timeout) as client:
        response = client.post(provider.url + '/chat/completions', json=payload, headers=headers)
    if response.status_code == 429:
        rest(provider, 600)
        raise RuntimeError('quota')
    if response.status_code != 200:
        if response.status_code in (400, 404) and provider.name not in _models:
            provider.discover()  # a retired model name: look up a current one and retry next time
            if provider.name in _models:
                raise RuntimeError('model')
        rest(provider, 120)
        raise RuntimeError('status')
    data = response.json()
    usage.set(data.get('usage') if isinstance(data.get('usage'), dict) else None)
    content = data['choices'][0]['message'].get('content')
    if isinstance(content, list):
        content = ''.join(part.get('text', '') for part in content if isinstance(part, dict))
    return clean(content or '', detail)



def model_attempt(provider, messages, deadline, detail=False, calls=None, depth=0):
    """Log each attempted inference, including a retry or polish; ok means a nonempty response, not correctness."""
    started, answer = time.monotonic(), None
    usage.set(None)
    try:
        answer = call(provider, messages, deadline, detail)
        return answer
    finally:
        if calls is not None:
            spent = usage.get() or {}
            calls.append(dict(provider=provider.name, model=spent.get('model') or provider.model_name, depth=depth, ok=bool(answer),
                              latency_ms=round(1000 * (time.monotonic() - started)),
                              prompt_tokens=spent.get('prompt_tokens'), completion_tokens=spent.get('completion_tokens')))


SECTIONS = (  # heading in context.render -> words that make it relevant to a question
    ('PRODUCTS', r'product|ponno|stock|maal|\bmal\b|item|price|dam\b|margin|profit|lav\b|labh|পণ্য|মাল|দাম|লাভ|স্টক'),
    ('GROWTH', r'grow|growth|sales|bikri|month|mash|year|bochor|compare|trend|capab|score|বিক্রি|মাস|বছর|বৃদ্ধি|উন্নতি'),
    ('MARKET PRICES', r'market|bajar|price|dam\b|rate|বাজার|দাম|দর'),
    ('MARKET RESEARCH', r'market|research|competit|rival|protijog|protidwond|trend|demand|বাজার|প্রতিযোগ|প্রতিদ্বন্দ্ব|চাহিদা'),
    ('RECENT ALERTS', r'alert|risk|jhuki|warning|problem|shomossha|somossa|ঝুঁকি|সতর্ক|সমস্যা'),
    ('ADVISOR FINDINGS', r'advice|advise|suggest|improve|should|poramorsho|uchit|idea|plan|পরামর্শ|উচিত|উন্নতি|আইডিয়া|পরিকল্পনা'),
    ('BUSINESS DATA', r'note|report|document|data|নোট|রিপোর্ট|তথ্য'))


def relevant(facts, question):
    """Only the parts of the business picture this question needs. The cash block always stays; a broad question keeps all."""
    blocks = re.split(r'\n\n', facts)
    wanted = [head for head, words in SECTIONS if re.search(words, question, re.I)]
    if len(blocks) < 3 or not wanted:
        return facts
    heads = [head for head, _ in SECTIONS]
    keep = [b for b in blocks if not any(b.startswith(h) for h in heads) or any(b.startswith(w) for w in wanted)]
    return '\n\n'.join(keep)


def compact(facts, limit):
    """The first whole lines of the facts up to `limit` characters (business, cash and the most valuable products come first)."""
    if len(facts) <= limit:
        return facts
    kept, size = [], 0
    for line in facts.splitlines():
        if size + len(line) + 1 > limit:
            break
        kept.append(line)
        size += len(line) + 1
    return '\n'.join(kept + ['(More details exist but are not shown here.)'])


POLISH = os.getenv('CAPZORYX_CHAT_POLISH', '1') == '1'
POLISH_SECONDS = 12
POLISH_SYSTEM = (
    'You edit a business assistant\'s draft reply before the owner sees it. Rewrite it so it reads naturally and '
    'warmly, like a helpful local advisor: same language and script as the draft, short sentences, a few short points when there are steps. Keep every number, amount, date, name and '
    'fact exactly as written; add no new facts or figures and drop nothing important. Do not mention drafts, editing, '
    'models or AI. Reply with the final text only.')


def polish(question, draft, deadline, calls=None, start_depth=0):
    """The own model's reply, rewritten by the first free API that answers, so every reply has one voice.

    The rewrite may not add an amount that the draft or the owner's message does not already contain; when it does,
    or no API answers in time, the draft is returned unchanged."""
    end = min(deadline, time.monotonic() + POLISH_SECONDS)
    messages = [{'role': 'system', 'content': POLISH_SYSTEM},
                {'role': 'user', 'content': f'Owner\'s message:\n{question[:400]}\n\nDraft reply:\n{draft}'}]
    for depth, provider in enumerate(available(), start_depth):
        if provider.own:
            continue
        try:
            better = model_attempt(provider, messages, end, calls=calls, depth=depth)
        except (httpx.HTTPError, TimeoutError, RuntimeError, ValueError, KeyError, IndexError, TypeError):
            if time.monotonic() >= end:
                break
            continue
        if better and len(better) >= min(40, len(draft) // 3) and grounded(better, draft, question) and numbers(draft) <= numbers(better) and not blocked(better, question):
            return better
    return draft


def system_prompt(question, facts='', passages='', detail=False):
    """Fixed text first, then passages, then facts: providers that cache prompt prefixes can reuse the start."""
    from api.app.chat import understand
    lang = understand.language(question, understand.normalize(question).split())
    return ((DETAIL_SYSTEM + (DETAIL_WEB if '[web]' in passages else '') if detail else SYSTEM) + (PASSAGES_HEADER + passages + '\n\n' if passages else '') + (FACTS_HEADER + facts + '\n' if facts else NO_FACTS)
            + REPLY_IN.get(lang, ''))


SAVED, SAVED_SECONDS = {}, 86400  # replies that hold no owner data; memory only


def safe_history(history):
    """Never resend earlier turns about payment codes or passwords to a provider."""
    from api.app.chat.understand import SAFETY
    secret_words = SAFETY[0][1]
    history = list(history)
    secrets = {code for _, text in history for code in SECRET.findall(text.translate(BN_DIGITS))}
    return [(role, text) for role, text in history
            if not secret_words.search(text) and not any(code in text.translate(BN_DIGITS) for code in secrets)]


def in_order(question, providers, share_facts):
    """The own small model first for a figure, and always when the owner has not allowed cloud models. It is the backup for advice,
    where it wrote wrong or empty answers in our hard test and the larger models did not."""
    from api.app.chat.understand import wants_figure
    if not share_facts or wants_figure(question):
        return providers
    return sorted(providers, key=lambda p: p.name in ('hisab', 'hisab_cpu'))


APNI = ((r"\b[Aa]pi?ni(?:'s|-r|r)\b|\b[Aa]p(?:nar|ner)\b|আপনার(?:কে)?", 'your'), (r'\b[Aa]pi?ni (?:has|have)\b', 'you have'), (r'\b[Aa]pi?ni is\b', 'you are'), (r'\b[Aa]pi?ni\b|\b[Aa]pnake\b|আপনাকে|আপনি', 'you'))


def plain_you(answer):
    """An English reply that still says "Apni has": the pronoun in English, a capital at the start of a sentence."""
    for a, b in APNI:
        answer = re.sub(a, b, answer)
    return re.sub(r'(^|[.!?]\s+|\n\W*)(you)', lambda x: x[1] + 'Y' + x[2][1:], answer)


IN_BANGLA = '\nসম্পূর্ণ উত্তর বাংলা অক্ষরে লিখুন। ইংরেজি অক্ষরে বাংলা লিখবেন না।'
IN_ENGLISH = '\nWrite the whole answer in English.'
NO_AMOUNTS = '\nDo not write any amount, limit, rate or threshold that is not given above. Say who can confirm it instead.'


def reply(question, history=(), facts='', share_facts=False, passages='', calls=None, detail=False):
    """Return (answer, provider name), or (None, None) when no provider gave a grounded answer in time.

    `passages` is public guide text, so every provider may see it. `calls` collects one entry per model call for the log."""
    deadline = time.monotonic() + (DETAIL_TOTAL_SECONDS if detail else TOTAL_SECONDS)
    # The last two exchanges are enough to follow "and last month?"; a long earlier reply is cut short.
    # A long answer would copy the last one, so it gets the owner's questions only.
    turns = [{'role': role, 'content': text[:400 if role == 'user' else 220]} for role, text in safe_history(history)[-4:]]
    if detail:  # as messages of their own, the model answered the older question instead of this one
        earlier = [t['content'] for t in turns if t['role'] == 'user' and t['content'][:300] != question[:300]]
        turns = [{'role': 'system', 'content': 'Asked earlier, already answered. Only for understanding words like "it"; do not answer these again: ' + ' | '.join(earlier)}] if earlier else []
    facts = facts if detail else relevant(facts, question)
    # A general question ("what is a guarantor?") gets the same answer for everyone, so the model is asked once a day.
    general = hashlib.sha256('\n'.join((question[:400], passages)).encode()).hexdigest() if passages and not facts and not turns and not detail else None
    if general and general in SAVED and time.time() - SAVED[general][0] < SAVED_SECONDS:
        return SAVED[general][1:]
    from api.app.chat.understand import language, normalize
    refused = None
    for depth, provider in enumerate(in_order(question, available(), share_facts)):
        sees_facts = bool(facts) and (provider.own or share_facts)
        shown = compact(facts, CPU_FACTS_CHARS) if provider.name == 'hisab_cpu' else facts
        system = system_prompt(question, shown if sees_facts else '', passages, detail)
        # Earlier messages can hold the owner's figures and customers, so they need the same consent as the books.
        messages = [{'role': 'system', 'content': system}, *(turns if provider.own or share_facts else []), {'role': 'user', 'content': question[:800] + REPLY_TAIL[language(question, normalize(question).split())]}]
        try:
            try:
                answer = model_attempt(provider, messages, deadline, detail, calls, depth)
            except RuntimeError as error:
                if str(error) != 'model':
                    raise
                answer = model_attempt(provider, messages, deadline, detail, calls, depth)  # retry once with the newly discovered model
        except (httpx.HTTPError, TimeoutError, RuntimeError, ValueError, KeyError, IndexError, TypeError) as error:
            if provider.own and isinstance(error, (httpx.TimeoutException, TimeoutError)):
                rest(provider, 300)  # a sleeping Space would cost every question the same wait; the other models answer meanwhile
            if time.monotonic() >= deadline:
                break
            continue
        if answer and REPLY_IN['en'] in system:
            answer = plain_you(answer)
        if answer and detail:
            answer = grounded_lines(tidy(answer, passages, REPLY_IN['en'] in system), (shown if sees_facts else '') + '\n' + passages, question)
            if answer and not blocked(answer, question):
                return answer, provider.name
            continue
        if answer and fits(answer, (shown if sees_facts else '') + '\n' + passages, question) and not blocked(answer, question):
            # The draft holds the owner's figures, so it goes to a cloud editor only when they allow cloud answers.
            if provider.own and POLISH and share_facts:
                answer = polish(question, answer, deadline + POLISH_SECONDS, calls, depth+1)
            if general:
                if len(SAVED) >= 500:
                    SAVED.clear()
                SAVED[general] = (time.time(), answer, provider.name)
            return answer, provider.name
        why = blocked(answer, question) if answer else 'empty'
        if not refused and why in (None, 'wrong script'):
            refused = provider, messages, shown if sees_facts else '', depth, NO_AMOUNTS if not why else IN_ENGLISH if REPLY_IN['en'] in system else IN_BANGLA
    if refused and deadline - time.monotonic() > 5:  # every reply held an unknown amount or came in the wrong script: ask once more and say so
        provider, messages, shown, depth, note = refused
        messages = [dict(messages[0], content=messages[0]['content'] + note), *messages[1:]]
        try:
            answer = model_attempt(provider, messages, deadline, detail, calls, depth)
        except (httpx.HTTPError, TimeoutError, RuntimeError, ValueError, KeyError, IndexError, TypeError):
            answer = None
        if answer and REPLY_IN['en'] in messages[0]['content']:
            answer = plain_you(answer)
        if answer and fits(answer, shown + '\n' + passages, question) and not blocked(answer, question):
            return answer, provider.name
    return None, None
