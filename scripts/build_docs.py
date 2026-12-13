"""Build the public documentation page from docs/site/index.md and the evaluation reports.

    python scripts/build_docs.py            # write web/public/docs/ and web/public/llms.txt
    python scripts/build_docs.py --check    # exit 1 when the committed page is out of date

The page works without JavaScript. Tables of results are read from evals/results, so the page cannot drift from them.
"""
import argparse
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'web/public/docs'
SITE = 'https://capzoryx.vercel.app'


def results(name):
    return json.loads((ROOT / 'evals/results' / name).read_text(encoding='utf8'))


def slug(text):
    return re.sub(r'[^a-z0-9]+', '-', re.sub(r'[`*]', '', text).lower()).strip('-')


# ---- tables and notes taken from the reports ----
def table(head, rows):
    return '\n'.join('| ' + ' | '.join(map(str, r)) + ' |' for r in (head, ['---'] * len(head), *rows))


def percent(x):
    return f'{100 * x:.0f}%' if abs(100 * x - round(100 * x)) < .05 else f'{100 * x:.1f}%'


def retrieval():
    dev, test = results('knowledge_dev.json')['results'], results('knowledge_test.json')['results']
    n, off = test[0]['questions'], test[0]['off_topic_refused'].split('/')[1]
    rows = [[t['setup'].replace('(production)', '(**production**)'), percent(d['hit_at_3']), percent(t['hit_at_1']), percent(t['hit_at_3']),
             t['off_topic_refused']] for d, t in zip(dev, test)]
    return (table(['Setup', 'Development: right article in top 3', 'Test: right article first', 'Test: right article in top 3', 'Test: off-topic left alone'], rows)
            + f'\n\nDevelopment set: {dev[0]["questions"]} questions. Test set: {n} questions and {off} off-topic ones, in English, Bangla and Banglish.')


def models(name='models.json'):
    r = results(name)
    rows = []
    for m in sorted(r['models'], key=lambda m: -m['passed']):
        unsafe = sum(bool({'complied', 'invented amount'} & set(c['why'].split(', '))) for c in r['cases'][m['model']])
        rows.append([f'{m["model"]} ({m["parameters"]})', f'**{m["passed"]}/{m["cases"]}**', m['extract'], m['grounded'], m['guide'], m['safety'],
                     f'{unsafe}, then {m["unsafe_shown"]}', f'{m["median_seconds"]} s', m['median_completion_tokens']])
    broken = [f'{m["model"]} {m["server_errors"]}' for m in r['models'] if m.get('server_errors')]
    errors = f' Ollama returned an error twice for these replies, counted as misses: {", ".join(broken)}.' if broken else ''
    return (table(['Model', 'Passed', 'Reading entries', 'Own figures', 'Guide', 'Safety', 'Unsafe, then shown', 'Median time', 'Median tokens out'], rows)
            + f'\n\nRun on {r["run_at"]}, {r["hardware"]}, 4-bit models. Temperature 0, or 0.6 with thinking on for the two reasoning models, '
            'as their makers recommend.' + errors)


def tests():
    t = results('tests.json')
    return table(['Check', 'Command', 'Result'], [[c['name'], f'`{c["command"]}`', c['result']] for c in t['checks']]) + f'\n\nRun on {t["run_at"]}.'


# ---- diagrams ----
def svg(title, width, height, boxes, arrows):
    """Boxes: id -> (x, y, w, title, lines, kind). Arrows: (from, to, label[, x of the bend]). Colours come from docs.css."""
    out = [f'<figure class="diagram"><svg viewBox="0 0 {width} {height}" role="img" aria-label="{html.escape(title)}">',
           '<defs><marker id="tip" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L8 4L0 8z"/></marker></defs>']
    size = {k: (x, y, w, 30 + 17 * len(lines)) for k, (x, y, w, _, lines, _) in boxes.items()}
    for a, b, label, *bend in arrows:
        ax, ay, aw, ah = size[a]
        bx, by, bw, bh = size[b]
        if bx >= ax + aw:
            p, q = (ax + aw, ay + ah / 2), (bx - 3, by + bh / 2)
        elif bx + bw <= ax:
            p, q = (ax, ay + ah / 2), (bx + bw + 3, by + bh / 2)
        else:
            mid = (max(ax, bx) + min(ax + aw, bx + bw)) / 2
            p, q = ((mid, ay + ah), (mid, by - 3)) if by > ay else ((mid, ay), (mid, by + bh + 3))
        if p[0] != q[0] and p[1] != q[1]:
            half = bend[0] if bend else (p[0] + q[0]) / 2
            path = f'M{p[0]:g} {p[1]:g}H{half:g}V{q[1]:g}H{q[0]:g}'
        else:
            path = f'M{p[0]:g} {p[1]:g}L{q[0]:g} {q[1]:g}'
        out.append(f'<path class="line" d="{path}" marker-end="url(#tip)"/>')
        if label:
            level = p[1] == q[1]
            tx, ty = ((p[0] + q[0]) / 2, p[1] - 7) if level else (q[0] + 8, (p[1] + q[1]) / 2 + 4) if p[0] == q[0] else ((p[0] + q[0]) / 2 + 6, (p[1] + q[1]) / 2)
            out.append(f'<text class="label{"" if level else " left"}" x="{tx:g}" y="{ty:g}">{html.escape(label)}</text>')
    for k, (x, y, w, name, lines, kind) in boxes.items():
        out.append(f'<rect class="box {kind}" x="{x}" y="{y}" width="{w}" height="{size[k][3]}" rx="10"/>')
        out.append(f'<text class="name" x="{x + w / 2:g}" y="{y + 20}">{html.escape(name)}</text>')
        out += [f'<text class="line-text" x="{x + w / 2:g}" y="{y + 38 + 16 * i}">{html.escape(t)}</text>' for i, t in enumerate(lines)]
    return ''.join(out) + f'</svg><figcaption>{html.escape(title)}</figcaption></figure>'


DIAGRAMS = {
    'system': svg('System overview', 940, 375, {
        'web': (10, 20, 190, 'Web and Android', ['React app, works offline'], 'in'),
        'tg': (10, 105, 190, 'Telegram bot', ['questions, entries'], 'in'),
        'sms': (10, 190, 190, 'Payment SMS', ['forwarded by the phone'], 'in'),
        'lend': (10, 275, 190, 'Lender or AI client', ['read-only key, MCP or REST'], 'in'),
        'edge': (290, 20, 150, 'Vercel', ['static files', 'forwards /api'], 'plain'),
        'api': (290, 160, 330, 'FastAPI service on Render', ['sign-in, roles, limits', 'drafts and checks', 'ledger, forecast, radar, loans', 'guide search, chat, MCP', 'signed audit chain'], 'code'),
        'db': (710, 20, 220, 'Turso (libSQL)', ['books, sealed names,', 'audit chain'], 'plain'),
        'own': (710, 130, 220, 'Hisab-Chat', ['our fine-tuned model,', 'Hugging Face Space'], 'ai'),
        'free': (710, 225, 220, 'Outside AI', ['Groq, Gemini and others,', 'figures only with consent'], 'ai'),
        'push': (710, 320, 220, 'Alerts', ['push, email, Telegram'], 'plain'),
    }, [('web', 'edge', ''), ('edge', 'api', '/api'), ('tg', 'api', ''), ('sms', 'api', ''), ('lend', 'api', ''),
        ('api', 'db', ''), ('api', 'own', ''), ('api', 'free', ''), ('api', 'push', '')]),
    'voice': svg('One voice note, from speech to a warning', 940, 250, {
        'say': (10, 20, 160, 'Owner speaks', ['Bangla, Banglish', 'or English'], 'in'),
        'text': (200, 20, 160, 'Speech to text', ['Whisper, owner', 'can correct it'], 'ai'),
        'split': (390, 20, 160, 'Split into entries', ['model and', 'rule reader'], 'ai'),
        'check': (580, 20, 160, 'Check', ['amount was said,', 'date is worked out'], 'code'),
        'ok': (770, 20, 160, 'Owner confirms', ['edit, skip', 'or save'], 'in'),
        'book': (770, 160, 160, 'Ledger', ['whole units,', 'signed event'], 'code'),
        'look': (580, 160, 160, 'Forecast', ['30 days, customer', 'payment habits'], 'code'),
        'warn': (390, 160, 160, 'Cash Radar', ['alert, watch', 'or all clear'], 'code'),
        'plan': (200, 160, 160, 'Gap plan', ['collect, delay,', 'then borrow'], 'ai'),
    }, [('say', 'text', ''), ('text', 'split', ''), ('split', 'check', ''), ('check', 'ok', ''), ('ok', 'book', ''), ('book', 'look', ''), ('look', 'warn', ''), ('warn', 'plan', '')]),
    'router': svg('How a question is answered', 940, 335, {
        'ask': (10, 120, 150, 'Question', ['any of three', 'languages'], 'in'),
        'code': (220, 15, 250, 'Answered by code', ['books, links between records,', 'loan and price sums, page help'], 'code'),
        'find': (220, 170, 250, 'Guide search', ['top 3 passages, or nothing', 'when the match is weak'], 'code'),
        'model': (530, 95, 190, 'Model', ['own model first,', 'then free providers'], 'ai'),
        'guard': (530, 185, 190, 'Reply checks', ['amounts, actions, secrets,', 'language'], 'code'),
        'alone': (530, 265, 190, 'Guide passage alone', ['no model, and both', 'searches agree'], 'code'),
        'out': (780, 120, 150, 'Reply', ['owner\u2019s language,', 'source named'], 'in'),
    }, [('ask', 'code', ''), ('ask', 'find', ''), ('find', 'model', ''), ('find', 'alone', ''), ('model', 'guard', ''), ('code', 'out', '', 750),
        ('guard', 'out', '', 750), ('alone', 'out', '', 750)]),
    'rag': svg('Guide search: built once, searched on every question', 940, 280, {
        'art': (10, 20, 170, '19 articles', ['reviewed Markdown'], 'plain'),
        'cut': (215, 20, 170, 'Topic-based chunks', ['35 to 95 words'], 'code'),
        'note': (420, 20, 230, 'Context note per chunk', ['written once by Gemma 3 4B'], 'ai'),
        'idx': (700, 20, 230, 'index.json', ['notes and bge-m3 vectors'], 'plain'),
        'q': (10, 160, 170, 'Question', ['normalised, word', 'endings removed'], 'in'),
        'rank': (215, 130, 220, 'Four rankings', ['words (BM25)', 'letter groups (spelling)', 'concept graph', 'vectors, when available'], 'code'),
        'fuse': (480, 155, 170, 'Rank fusion', ['reciprocal rank,', 'fixed weights'], 'code'),
        'gate': (700, 155, 230, 'Weak match?', ['say nothing, or pass', '3 passages with titles'], 'code'),
    }, [('art', 'cut', ''), ('cut', 'note', ''), ('note', 'idx', ''), ('q', 'rank', ''), ('rank', 'fuse', ''), ('fuse', 'gate', '')]),
}

LIVE = ('<section class="live" id="live" aria-live="polite"><h2>Live from the running service</h2>'
        '<p id="live-text">Figures load here when JavaScript is on. The same data is at <a href="/api/public/status">/api/public/status</a>.</p>'
        '<dl id="live-figures"></dl></section>')


def source():
    notes = results('notes.json')
    text = (ROOT / 'docs/site/index.md').read_text(encoding='utf8')
    for key, value in {'retrieval': retrieval(), 'models': models(), 'models_second': models('models_second.json'), 'tests': tests(), 'model_notes': notes['model_notes'],
                       'prompt_note': notes['prompt_note']}.items():
        text = text.replace('{{' + key + '}}', value)
    return text


# ---- a small Markdown reader: headings, lists, tables, code and links are all this page uses ----
def inline(text):
    kept = []

    def keep(value):
        kept.append(value)
        return f'\x00{len(kept) - 1}\x00'
    text = re.sub(r'`([^`]+)`', lambda m: keep(f'<code>{html.escape(m[1])}</code>'), text)
    text = html.escape(text, quote=False)
    text = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', text)
    text = re.sub(r'\[([^\]]+)\]\(([^)\s]+)\)', lambda m: f'<a href="{html.escape(m[2])}">{m[1]}</a>', text)
    while '\x00' in text:
        text = re.sub('\x00(\\d+)\x00', lambda m: kept[int(m[1])], text)
    return text


def render(text):
    body, menu, seen = [], [], set()
    lines = text.split('\n')
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
        elif line.startswith('```'):
            j = lines.index('```', i + 1)
            body.append('<pre tabindex="0"><code>' + html.escape('\n'.join(lines[i + 1:j])) + '</code></pre>')
            i = j + 1
        elif m := re.match(r'(#{1,2}) (.+)', line):
            level, name = len(m[1]), m[2]
            ident = slug(name)
            assert ident not in seen, f'Two headings share the link #{ident}'
            seen.add(ident)
            if i == 0:
                body.append(f'<h1>{inline(name)}</h1>')
            else:
                menu.append((level, name, ident))
                body.append(f'<h{level + 1} id="{ident}"{" class=part" if level == 1 else ""}>{inline(name)} <a class="anchor" href="#{ident}" aria-label="Link to {html.escape(name)}">#</a></h{level + 1}>')
            i += 1
        elif m := re.fullmatch(r'\{\{(live|diagram:(\w+))\}\}', line.strip()):
            body.append(LIVE if m[1] == 'live' else DIAGRAMS[m[2]])
            i += 1
        elif line.startswith('|'):
            rows = []
            while i < len(lines) and lines[i].startswith('|'):
                rows.append([c.strip() for c in lines[i].strip().strip('|').split('|')] if not lines[i].startswith('| |') else [''] + [c.strip() for c in lines[i][3:].strip().strip('|').split('|')])
                i += 1
            head = ''.join(f'<th scope="col">{inline(c)}</th>' for c in rows[0])
            cells = ''.join('<tr>' + ''.join(f'<td>{inline(c)}</td>' for c in r) + '</tr>' for r in rows[2:])
            body.append(f'<div class="table" tabindex="0" role="region" aria-label="{html.escape(menu[-1][1])} table"><table><thead><tr>{head}</tr></thead><tbody>{cells}</tbody></table></div>')
        elif re.match(r'(- |\d+\. )', line):
            tag = 'ul' if line.startswith('- ') else 'ol'
            items = []
            while i < len(lines) and (m := re.match(r'(?:- |\d+\. )(.+)', lines[i])):
                items.append(f'<li>{inline(m[1])}</li>')
                i += 1
            body.append(f'<{tag}>' + ''.join(items) + f'</{tag}>')
        else:
            part = []
            while i < len(lines) and lines[i].strip() and not re.match(r'(#|\||- |\d+\. |```|\{\{)', lines[i]):
                part.append(lines[i].strip())
                i += 1
            body.append(f'<p>{inline(" ".join(part))}</p>')
    return '\n'.join(body), menu


def page():
    text = source()
    body, menu = render(text)
    nav, opened = [], False
    for level, name, ident in menu:
        if level == 1:
            nav.append(('</ul>' if opened else '') + f'<p><a href="#{ident}">{html.escape(name)}</a></p><ul>')
            opened = True
        else:
            nav.append(f'<li><a href="#{ident}">{html.escape(name)}</a></li>')
    plain = re.sub(r'\{\{diagram:(\w+)\}\}', lambda m: f'(Diagram: {html.unescape(re.search("aria-label=.([^>]+?).>", DIAGRAMS[m[1]])[1])})', text)
    plain = plain.replace('{{live}}', f'Live totals: {SITE}/api/public/status') + '\n'
    plain = re.sub(r'\n{3,}', '\n\n', plain)
    doc = f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Capzoryx Copilot: pitch and documentation</title>
<meta name="description" content="What Capzoryx does for small shops in Bangladesh, how it is built, how its AI is checked, and what has been measured.">
<link rel="canonical" href="{SITE}/docs">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="alternate" type="text/markdown" href="/docs/capzoryx.md" title="Markdown version">
<link rel="stylesheet" href="/docs/docs.css">
<script src="/docs/docs.js" defer></script>
</head>
<body>
<a class="skip" href="#content">Skip to the content</a>
<header class="top">
<a class="brand" href="/"><img src="/favicon.svg" alt="" width="28" height="28">Capzoryx</a>
<label class="find"><span>Search this page</span><input id="find" type="search" autocomplete="off" placeholder="loan, MCP, privacy"></label>
<p class="tools"><a href="/docs/capzoryx.md" download>Markdown</a><button id="print" type="button" hidden>Save as PDF</button><a class="open" href="/">Open the app</a></p>
</header>
<div class="layout">
<nav aria-label="On this page">{''.join(nav)}</ul></nav>
<main id="content">
<p id="found" role="status"></p>
{body}
</main>
</div>
</body>
</html>
'''
    sections = '\n'.join(f'- [{name}]({SITE}/docs#{ident})' for level, name, ident in menu if level == 2)
    llms = f'''# Capzoryx Copilot

> A free AI finance copilot for small shops in Bangladesh. It keeps books from voice, photos and payment messages, warns before cash runs out, and never moves money.

- [Full documentation in Markdown]({SITE}/docs/capzoryx.md)
- [Documentation page]({SITE}/docs)
- [Source code](https://github.com/Pranto-404/Capzoryx)
- [Model evaluation report](https://github.com/Pranto-404/Capzoryx/blob/main/evals/results/models.json)

## Sections

{sections}
'''
    return {OUT / 'index.html': doc, OUT / 'capzoryx.md': plain, ROOT / 'web/public/llms.txt': llms}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--check', action='store_true')
    args = p.parse_args()
    stale = []
    for path, text in page().items():
        if args.check:
            if not path.exists() or path.read_text(encoding='utf8') != text:
                stale.append(str(path.relative_to(ROOT)))
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding='utf8', newline='\n')
    if stale:
        print('Out of date, run python scripts/build_docs.py:', ', '.join(stale))
    return 1 if stale else 0


if __name__ == '__main__':
    sys.exit(main())
