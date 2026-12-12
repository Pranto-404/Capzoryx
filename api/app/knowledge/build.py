"""Rebuild index.json: one context note per chunk and one vector per chunk, both from local Ollama models.

    python -m api.app.knowledge.build --context-model gemma3:4b --embed-model bge-m3

The notes are committed, so a reviewer can read them in the diff and production never calls a model to index.
"""
import argparse
import json

import httpx

from api.app import knowledge

ASK = ('Document title: {title}\nAll sections: {sections}\n\nHere is one passage from the section "{section}":\n{text}\n\n'
       'Write one plain English sentence of at most 25 words that places this passage inside the document, so a search '
       'engine can find it. Name the topic and the question it answers. Add no facts or numbers that are not in the passage. '
       'Reply with the sentence only.')


def write_context(url, model, chunk):
    a = knowledge.articles()[chunk.article]
    prompt = ASK.format(title=a.title, sections='; '.join(h for h, _ in a.sections), section=chunk.section, text=chunk.text)
    answer = httpx.post(url + '/api/chat', timeout=180, json={'model': model, 'stream': False, 'think': False,
                        'messages': [{'role': 'user', 'content': prompt}], 'options': {'temperature': 0, 'seed': 7, 'num_predict': 80}})
    answer.raise_for_status()
    note = ' '.join(answer.json()['message']['content'].split()).strip('"')
    from api.app.chat.llm import numbers
    if not note or len(note.split()) > 45 or not numbers(note) <= numbers(chunk.text):
        return f'This passage from "{a.title}" explains {chunk.section.lower()}.'
    return note


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--url', default='http://127.0.0.1:11434')
    p.add_argument('--context-model', default='gemma3:4b')
    p.add_argument('--embed-model', default='bge-m3')
    args = p.parse_args()
    chunks = knowledge.cut()
    contexts = {c.id: write_context(args.url, args.context_model, c) for c in chunks}
    texts = [f'{c.title}. {c.section}. {contexts[c.id]} {c.text}' for c in chunks]
    vectors = knowledge.embed(texts, args.embed_model, args.url, timeout=300)
    data = dict(context_model=args.context_model, embed_model=args.embed_model, contexts=contexts,
                vectors={c.id: knowledge.pack(v) for c, v in zip(chunks, vectors)})
    (knowledge.HERE / 'index.json').write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf8', newline='\n')
    print(len(chunks), 'chunks')


if __name__ == '__main__':
    main()
