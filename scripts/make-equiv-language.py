#!/usr/bin/env python3
"""Writes native/equiv-language.json: the English messages of STACK's validators (the catalogue of compiler-data.json) and the text of the markers that its TeX holds (!OR!, !LEFTR!, ...) for the pages that check an
equivalence reasoning input without a compiled question (math-exercise). `--check` reports a file that differs from what compiler-data.json gives."""
import json
import sys
from pathlib import Path

NATIVE = Path(__file__).resolve().parents[1] / '_extensions/ctm-stack/native'


# The text that STACK's TeX markers become (the same table as latexReplacements() of author-compiler.mjs, which a test compares with this file).
MARKERS = [('ANDOR', 'equiv_ANDOR'), ('SAMEROOTS', 'equiv_SAMEROOTS'), ('MISSINGVAR', 'equiv_MISSINGVAR'), ('ASSUMEPOSVARS', 'equiv_ASSUMEPOSVARS'),
           ('ASSUMEPOSREALVARS', 'equiv_ASSUMEPOSREALVARS'), ('LET', 'equiv_LET'), ('AND', 'equiv_AND'), ('OR', 'equiv_OR'), ('NOT', 'equiv_NOT'),
           ('NAND', 'equiv_NAND'), ('NOR', 'equiv_NOR'), ('XOR', 'equiv_XOR'), ('XNOR', 'equiv_XNOR'), ('IMPLIES', 'equiv_IMPLIES'), ('BOOLTRUE', 'true'), ('BOOLFALSE', 'false')]


def replacements(messages):
    table = {'QMCHAR': '?', '!LEFTSQ!': '\\left[', '!LEFTR!': '\\left(', '!RIGHTSQ!': '\\right]', '!RIGHTR!': '\\right)'}
    for tag, key in MARKERS:
        table['!' + tag + '!'] = messages[key]
    return table


def render():
    data = json.loads((NATIVE / 'compiler-data.json').read_text())
    # STACK's messages, so the licence of compiler-data.json, which they come from (NOTICE).
    document = {'schema': 1, 'licence': data['licence'], 'stackRevision': data['stackRevision'], 'language': 'en', 'messages': data['messages'],
                'latexReplacements': replacements(data['messages'])}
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
