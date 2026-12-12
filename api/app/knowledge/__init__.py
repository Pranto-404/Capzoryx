"""Retrieval over Capzoryx's own help and small-business finance articles.

How a question finds its passage:
  1. Articles are cut at topic changes, not every N words (`variable_chunks`).
  2. Each chunk is indexed together with a short note saying which article it belongs to and what it covers
     (contextual retrieval), plus the Bangla and Banglish phrases owners use for that topic.
  3. Up to four rankings are merged by reciprocal rank: BM25 on words, cosine on character trigrams (typos, Banglish
     spelling), a walk over the concept graph (chunks that share concepts with the question), and, when a local
     Ollama server is configured, dense vectors.
  4. A question whose best match is too weak returns nothing, so the assistant can say it does not know.

`index.json` is built by `python -m api.app.knowledge.build`. Nothing here reads a workspace: these are public articles.
"""
import base64
import json
import math
import os
import re
import struct
import unicodedata
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple
from urllib.parse import urlsplit

import httpx

HERE = Path(__file__).parent
TRANSPORT = None  # tests inject an httpx.MockTransport
BANGLA_DIGITS = str.maketrans('০১২৩৪৫৬৭৮৯', '0123456789')
STOP = set("""a an the is are was were be been do does did of to in on at for and or but if so it its this that these those i me my we
our you your he she they them what which who when where why how can could should would will shall may with from by as about than then
there here have has had not no yes please tell explain mean means kindly
ki keno kivabe kibhabe kemne koto kto ami amar amake apni apnar tumi tomar er e ta te ke theke hoy hobe holo ache ase ar o na jonno
korbo kori korte kore jabe dibo
কি কী কেন কীভাবে কিভাবে কত আমি আমার আমাকে আপনি আপনার এর টা তে কে থেকে হয় হবে হলো আছে আর ও না জন্য করব করি করতে করে যাবে এই""".split())
RRF = 60
WORD_FLOOR = 5.0  # best BM25 score; below it (and below the vector floor) the question is treated as off topic
SPELLING_FLOOR = 0.2  # a weaker word match is kept when the spelling overlap is at least this
VECTOR_FLOOR = 0.49  # best cosine with bge-m3; all floors were set on evals/fixtures/knowledge_dev.jsonl


class Chunk(NamedTuple):
    id: str
    article: str
    title: str
    section: str
    text: str
    context: str


class Passage(NamedTuple):
    chunk: Chunk
    score: float


def normalize(text):
    text = unicodedata.normalize('NFKC', text).translate(BANGLA_DIGITS).casefold()
    return ' '.join(''.join(c if unicodedata.category(c)[0] in 'LMN' or c == '%' else ' ' for c in text).split())


BN_ENDINGS = ('গুলোর', 'গুলো', 'দেরকে', 'দের', 'টাকে', 'টার', 'টি', 'টা', 'কে', 'ের', 'তে', 'রা', 'র', 'ে', 'ও')


def stem(word):
    if not word.isascii():
        for end in BN_ENDINGS:  # ব্যাংকের, ব্যাংকে, ব্যাংক are one word to a reader
            left = len(word) - len(end)
            if word.endswith(end) and (left >= 3 or left == 2 and len(end) > 1):  # ঋণের -> ঋণ
                return word[:-len(end)]
        return word
    for end in ('ments', 'ment', 'ings', 'ing', 'ies', 'ied', 'es', 'ed', 's', 'ly'):
        if word.isascii() and word.endswith(end) and len(word) - len(end) >= 4:
            return word[:-len(end)]
    return word


def tokens(text):
    return [stem(w) for w in normalize(text).split() if w not in STOP]


def trigrams(text):
    return Counter(g for w in tokens(text) for g in ((f' {w} '[i:i + 3]) for i in range(len(w))))


def cosine(a, b):
    if not a or not b:
        return 0.0
    dot = sum(v * b.get(k, 0) for k, v in a.items())
    return dot / math.sqrt(sum(v * v for v in a.values()) * sum(v * v for v in b.values()))


def sentences(text):
    return [s for s in re.split(r'(?<=[.!?।])\s+', ' '.join(text.split())) if s]


def variable_chunks(text, smallest=35, largest=95):
    """Cut where neighbouring sentences have least in common, inside size limits. A short section stays whole."""
    parts = sentences(text)
    if len(text.split()) <= largest:
        return [' '.join(parts)]
    links = [cosine(trigrams(a), trigrams(b)) for a, b in zip(parts, parts[1:])]
    size = [len(p.split()) for p in parts]
    options = [i for i in range(len(links)) if sum(size[:i + 1]) >= smallest and sum(size[i + 1:]) >= smallest]
    if not options:
        return [' '.join(parts)]
    cut = min(options, key=lambda i: (links[i], abs(sum(size[:i + 1]) - sum(size) / 2)))
    return (variable_chunks(' '.join(parts[:cut + 1]), smallest, largest)
            + variable_chunks(' '.join(parts[cut + 1:]), smallest, largest))


def fixed_chunks(text, words=60):
    """Plain equal-size chunks; kept only as the baseline that evals/knowledge.py compares against."""
    parts = text.split()
    return [' '.join(parts[i:i + words]) for i in range(0, len(parts), words)]


class Article(NamedTuple):
    slug: str
    title: str
    concepts: tuple
    ask: str
    bn: str
    sections: tuple


@lru_cache(maxsize=1)
def articles():
    out = {}
    for path in sorted((HERE / 'articles').glob('*.md')):
        _, head, body = path.read_text(encoding='utf8').split('---\n', 2)
        meta = dict(line.split(': ', 1) for line in head.strip().splitlines())
        sections = tuple((h.strip(), t.strip()) for h, t in re.findall(r'^## (.+?)\n(.*?)(?=^## |\Z)', body, re.M | re.S))
        out[path.stem] = Article(path.stem, meta['title'], tuple(c.strip() for c in meta['concepts'].split(',')),
                                 meta['ask'], meta['bn'], sections)
    return out


def cut(cutter=variable_chunks, contexts=None):
    chunks = []
    for a in articles().values():
        for section, text in a.sections:
            for part in cutter(text):
                identity = f'{a.slug}#{sum(c.article == a.slug for c in chunks) + 1}'
                chunks.append(Chunk(identity, a.slug, a.title, section, part, (contexts or {}).get(identity, '')))
    return chunks


class Index:
    """Word, trigram and concept-graph rankings over one set of chunks. `contextual=False` is the evaluation baseline."""

    def __init__(self, chunks, contextual=True, vectors=None):
        self.chunks = chunks
        self.vectors = vectors or {}
        self.texts = []
        for c in chunks:
            a = articles()[c.article]
            self.texts.append(f'{c.title}. {c.section}. {c.context} {a.ask} {a.bn} {c.text}' if contextual else c.text)
        self.terms = [Counter(tokens(t)) for t in self.texts]
        self.owners = defaultdict(set)  # word -> articles named by it; a long word that names one article is a match on its own
        for a in articles().values():
            for t in tokens(' '.join((a.title, a.ask, *a.concepts))):
                self.owners[t].add(a.slug)
        self.phrases = {(frozenset(tokens(p)), a.slug) for a in articles().values() for p in a.ask.split(',')}  # questions written with the article
        self.grams = [trigrams(t) for t in self.texts]
        self.seen = Counter(t for doc in self.terms for t in doc)
        self.average = sum(sum(d.values()) for d in self.terms) / len(chunks)
        # Concept graph: concept -> chunks that use it, and concept -> concepts found next to it in a chunk.
        self.concepts = {k: set(tokens(k)) for a in articles().values() for k in a.concepts}
        self.members, self.near = defaultdict(set), defaultdict(Counter)
        for i, c in enumerate(chunks):
            words = set(tokens(c.text + ' ' + c.title + ' ' + c.section))
            found = [k for k, need in self.concepts.items() if need and need <= words]
            for k in found:
                self.members[k].add(i)
                self.near[k].update(x for x in found if x != k)

    def idf(self, term):
        n = self.seen.get(term, 0)
        return math.log(1 + (len(self.chunks) - n + 0.5) / (n + 0.5))

    def by_words(self, question, k1=1.4, b=0.6):
        scores = {}
        for i, doc in enumerate(self.terms):
            length = k1 * (1 - b + b * sum(doc.values()) / self.average)
            s = sum(self.idf(t) * doc[t] * (k1 + 1) / (doc[t] + length) for t in set(question) if t in doc)
            if s:
                scores[i] = s
        return scores

    def by_trigrams(self, text):
        q = trigrams(text)
        return {i: s for i, g in enumerate(self.grams) if (s := cosine(q, g)) > 0.05}

    def by_graph(self, question):
        """Concepts named in the question score their chunks; concepts one step away add a smaller amount."""
        have, scores = set(question), defaultdict(float)
        for k, need in self.concepts.items():
            if not need or not need <= have:
                continue
            for i in self.members[k]:
                scores[i] += 1 / len(self.members[k])
            total = sum(self.near[k].values())
            for other, n in self.near[k].items():
                for i in self.members[other]:
                    scores[i] += 0.3 * n / total / len(self.members[other])
        return dict(scores)

    def by_vectors(self, vector):
        return {i: sum(x * y for x, y in zip(vector, self.vectors[c.id])) for i, c in enumerate(self.chunks) if c.id in self.vectors}

    def search(self, text, limit=3, vector=None, use=('words', 'trigrams', 'graph', 'vectors'), floor=True):
        question = tokens(text)
        if not question:
            return []
        words = self.by_words(question)
        near = self.by_vectors(vector) if 'vectors' in use and vector else {}
        spelled = self.by_trigrams(text) if 'trigrams' in use else {}
        strength = max(words.values(), default=0)
        known = (strength >= WORD_FLOOR or strength >= WORD_FLOOR * 0.6 and max(spelled.values(), default=0) >= SPELLING_FLOOR
                 or max(near.values(), default=0) >= VECTOR_FLOOR
                 or 'trigrams' in use and any(len(t) >= 5 and len(self.owners.get(t, ())) == 1 for t in question))
        if floor and not known:
            return []
        rankings = [(1.0, words)]
        if spelled:
            rankings.append((0.8, spelled))
        if 'graph' in use:
            rankings.append((0.5, self.by_graph(question)))
        if near:
            rankings.append((1.2, near))
        merged = defaultdict(float)
        for weight, scores in rankings:
            for rank, i in enumerate(sorted(scores, key=lambda i: (-scores[i], i))[:20]):
                merged[i] += weight / (RRF + rank)
        best = sorted(merged, key=lambda i: (-merged[i], i))[:limit]
        return [Passage(self.chunks[i], round(merged[i], 5)) for i in best]

    def sure(self, text, passages):
        """True when words and spelling both rank the same article first. Only then is a passage shown without a model."""
        asked = tokens(text)
        words, spelled = self.by_words(asked), self.by_trigrams(text)
        if not passages or not words or not spelled or len(asked) == 2 and not all(self.seen[t] for t in asked):
            return False  # "the capital of Peru" shares one word with working capital and nothing else
        if (frozenset(asked), passages[0].chunk.article) in self.phrases:
            return True
        tops = {self.chunks[max(s, key=lambda i: (s[i], -i))].article for s in (words, spelled)}
        return tops == {passages[0].chunk.article}


def pack(vector):
    """A unit vector as base64 int8, small enough to keep in the repository."""
    norm = math.sqrt(sum(x * x for x in vector)) or 1
    return base64.b64encode(struct.pack(f'{len(vector)}b', *(max(-127, min(127, round(x / norm * 127 * 4))) for x in vector))).decode()


def unpack(text):
    raw = base64.b64decode(text)
    values = struct.unpack(f'{len(raw)}b', raw)
    norm = math.sqrt(sum(v * v for v in values)) or 1
    return [v / norm for v in values]


@lru_cache(maxsize=1)
def stored():
    return json.loads((HERE / 'index.json').read_text(encoding='utf8'))


@lru_cache(maxsize=1)
def index():
    data = stored()
    return Index(cut(contexts=data['contexts']), vectors={k: unpack(v) for k, v in data['vectors'].items()})


def ollama_url():
    """Dense search needs a local Ollama server. Only a loopback address is accepted."""
    url = os.getenv('CAPZORYX_KNOWLEDGE_OLLAMA_URL', '').strip().rstrip('/')
    parts = urlsplit(url) if url else None
    return url if parts and parts.scheme == 'http' and parts.hostname in ('127.0.0.1', 'localhost', '::1') else ''


def embed(texts, model=None, url=None, timeout=20):
    with httpx.Client(transport=TRANSPORT, trust_env=False, timeout=timeout) as client:
        answer = client.post((url or ollama_url()) + '/api/embed', json={'model': model or stored()['embed_model'], 'input': texts})
        answer.raise_for_status()
        return answer.json()['embeddings']


@lru_cache(maxsize=512)
def _search(text, dense):
    vector = None
    if dense:
        try:
            raw = embed([text], timeout=4)[0]
            norm = math.sqrt(sum(x * x for x in raw)) or 1
            vector = [x / norm for x in raw]
        except (httpx.HTTPError, ValueError, KeyError, IndexError):
            vector = None
    return tuple(index().search(text, vector=vector))


def search(text, limit=3):
    return list(_search(normalize(text), bool(ollama_url())))[:limit]


def prompt(passages):
    """Passages for a model, numbered so the answer can be traced."""
    return '\n'.join(f'[{n}] {p.chunk.title}, {p.chunk.section}: {p.chunk.text}' for n, p in enumerate(passages, 1))


SOURCE = {'en': 'Source: Capzoryx guide, "{title}"', 'bl': 'Sutro: Capzoryx guide, "{title}"', 'bn': 'সূত্র: Capzoryx গাইড, "{title}"'}


def direct_answer(passages, lang='en'):
    """The answer when no model is available: the passage itself in English, the article's reviewed summary in Bangla."""
    top = passages[0].chunk
    body = top.text if lang == 'en' else articles()[top.article].bn
    return body + '\n' + SOURCE[lang].format(title=top.title)
