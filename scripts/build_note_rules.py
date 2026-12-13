"""Writes the note reader's word lists and patterns for the browser: python scripts/build_note_rules.py [--check]"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from api.app.note_reader import rules  # noqa: E402

path = ROOT / 'web' / 'src' / 'noteRules.json'
text = json.dumps(rules(), ensure_ascii=False, indent=1) + '\n'
if '--check' in sys.argv:
    if not path.exists() or path.read_text(encoding='utf-8') != text:
        sys.exit('web/src/noteRules.json is out of date: run python scripts/build_note_rules.py')
else:
    path.write_text(text, encoding='utf-8', newline='\n')
print('note rules up to date')
