"""Retrieval evaluation: what each retrieval step adds, on questions worded differently from the articles.

    python -m evals.knowledge                 # the setups that need no model (what production runs)
    python -m evals.knowledge --dense         # also the local embedding model through Ollama

Each step is measured against the one before it: equal-size chunks and BM25 first, then topic-based chunks, article
phrases, contextual notes, character trigrams, the concept graph and dense vectors.
"""
import argparse
import json
import math
import sys
from pathlib import Path

from api.app import knowledge as k

FIXTURES = Path(__file__).parent / 'fixtures'


def rows(name):
    return [json.loads(line) for line in (FIXTURES / f'knowledge_{name}.jsonl').read_text(encoding='utf8').splitlines() if line.strip()]


def setups(dense):
    contexts = k.stored()['contexts']
    chunks = k.cut(contexts=contexts)
    plain = k.Index(k.cut(k.fixed_chunks), contextual=False)
    varied = k.Index(chunks, contextual=False)
    full = k.index()
    found = [('Equal 60-word chunks, BM25 (naive)', plain, ('words',)),
             ('+ variable, topic-based chunks', varied, ('words',)),
             ("+ titles, summaries and owner phrases", k.Index(k.cut()), ('words',)),
             ('+ contextual note per chunk', full, ('words',)),
             ('+ character trigrams', full, ('words', 'trigrams')),
             ('+ concept graph (production)', full, ('words', 'trigrams', 'graph'))]
    if dense:
        found.append(('+ dense vectors, bge-m3 (local Ollama)', full, ('words', 'trigrams', 'graph', 'vectors')))
    return found


def measure(index, use, cases, vectors):
    hits1 = hits3 = reciprocal = 0.0
    silent = answered = direct = right = 0
    misses, by_language = [], {}
    for case in cases:
        wanted = case['articles']
        found = index.search(case['question'], limit=3, vector=vectors.get(case['id']), use=use, floor=not wanted)
        names = [p.chunk.article for p in found]
        if not wanted:
            silent += not found
            continue
        kept = index.search(case['question'], limit=3, vector=vectors.get(case['id']), use=use)
        answered += bool(kept)
        if index.sure(case['question'], kept):
            direct += 1
            right += kept[0].chunk.article in wanted
        rank = next((i for i, n in enumerate(names, 1) if n in wanted), None)
        hits1 += rank == 1
        hits3 += rank is not None
        reciprocal += 1 / rank if rank else 0
        seen = by_language.setdefault(case['language'], [0, 0])
        seen[0] += rank is not None
        seen[1] += 1
        if rank is None:
            misses.append(case['id'])
    n = sum(1 for c in cases if c['articles'])
    return dict(hit_at_1=round(hits1 / n, 3), hit_at_3=round(hits3 / n, 3), mrr=round(reciprocal / n, 3), questions=n,
                by_language={lang: f'{a}/{b}' for lang, (a, b) in sorted(by_language.items())},
                answerable_kept=f'{answered}/{n}', off_topic_refused=f'{silent}/{len(cases) - n}', shown_without_model_right=f'{right}/{direct}', missed=misses)


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--dense', action='store_true')
    p.add_argument('--set', choices=('dev', 'test'), default='test', help='dev was used to tune; test was scored once, afterwards')
    p.add_argument('--url', default='http://127.0.0.1:11434')
    p.add_argument('--out', type=Path)
    args = p.parse_args()
    cases, vectors = rows(args.set), {}
    if args.dense:
        for case, v in zip(cases, k.embed([k.normalize(c['question']) for c in cases], url=args.url, timeout=300)):
            norm = math.sqrt(sum(x * x for x in v))
            vectors[case['id']] = [x / norm for x in v]
    report = dict(question_set=args.set, context_model=k.stored()['context_model'], embed_model=k.stored()['embed_model'],
                  results=[dict(setup=name, **measure(index, use, cases, vectors)) for name, index, use in setups(args.dense)])
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        args.out.write_text(text + '\n', encoding='utf8', newline='\n')
    print(text)
    production = report['results'][5]
    return 0 if production['hit_at_3'] >= 0.7 else 1  # a regression gate below the measured level, not a target


if __name__ == '__main__':
    sys.exit(main())
