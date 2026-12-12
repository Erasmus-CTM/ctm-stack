#!/usr/bin/env python3
"""Writes native/equiv-language.json: the English messages of STACK's validators (the catalogue of compiler-data.json) for the pages that check an
equivalence reasoning input without a compiled question (math-exercise). `--check` reports a file that differs from what compiler-data.json gives."""
import json
import sys
from pathlib import Path

NATIVE = Path(__file__).resolve().parents[1] / '_extensions/ctm-stack/native'


def render():
    data = json.loads((NATIVE / 'compiler-data.json').read_text())
    document = {'schema': 1, 'stackRevision': data['stackRevision'], 'language': 'en', 'messages': data['messages']}
    return json.dumps(document, indent=1, sort_keys=True, ensure_ascii=False) + '\n'


if __name__ == '__main__':
    target = NATIVE / 'equiv-language.json'
    wanted = render()
    if '--check' in sys.argv[1:]:
        if not target.is_file() or target.read_text() != wanted:
            sys.exit('native/equiv-language.json differs from the messages of compiler-data.json: run scripts/make-equiv-language.py')
        print('equiv-language.json matches compiler-data.json')
    else:
        target.write_text(wanted)
        print('wrote', target)
