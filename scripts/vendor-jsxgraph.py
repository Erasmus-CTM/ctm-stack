#!/usr/bin/env python3
"""Vendor STACK's JSXGraph files at the pinned revision into the extension.

    python scripts/vendor-jsxgraph.py /path/to/moodle-qtype_stack   # a checkout at the pin
    python scripts/vendor-jsxgraph.py /path/to/moodle-qtype_stack --check

Three files of STACK's `corsscripts/` are copied byte for byte
(`jsxgraphcore.min.js`, `jsxgraph.min.css`, `stackjsxgraph.js`). The board
frame loads scripts with plain `<script src>`, so STACK's ES-module binding
library is wrapped in one mechanical step: its two `export` statements are
dropped and the text is wrapped in a function that returns `stack_jxg`, which
the frame declares as a global. Nothing else changes. The derived file and
every hash are recorded in `PROVENANCE.json`; `tests/test_jsxgraph_assets.py`
checks the files against it.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / '_extensions/ctm-stack/stack-board'
PIN = json.loads((ROOT / '_extensions/ctm-stack/native/stack-pin.json').read_text())['revision']
COPIED = ['jsxgraphcore.min.js', 'jsxgraph.min.css', 'stackjsxgraph.js']
EXPORT = 'export const stack_jxg = {'
DEFAULT = 'export default stack_jxg;'


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def classic(source: str) -> str:
    """STACK's module text as a classic script that declares the global `stack_jxg`."""
    if source.count(EXPORT) != 1 or source.rstrip().count(DEFAULT) != 1 or not source.rstrip().endswith(DEFAULT):
        raise SystemExit('stackjsxgraph.js no longer has the expected two export statements')
    body = source.replace(EXPORT, 'const stack_jxg = {', 1).rstrip()[:-len(DEFAULT)].rstrip()
    return 'var stack_jxg = (function () {\n' + body + '\nreturn stack_jxg;\n})();\n'


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('stack', type=Path)
    parser.add_argument('--check', action='store_true', help='compare, do not write')
    args = parser.parse_args()
    revision = subprocess.check_output(['git', '-C', str(args.stack), 'rev-parse', 'HEAD'], text=True).strip()
    if revision != PIN:
        sys.exit(f'{args.stack} is at {revision}, not the pin {PIN}')
    source = args.stack / 'corsscripts'
    files = {name: (source / name).read_bytes() for name in COPIED}
    derived = classic(files['stackjsxgraph.js'].decode('utf-8')).encode('utf-8')
    record = {'repository': 'maths/moodle-qtype_stack', 'revision': PIN, 'path': 'corsscripts/',
              'files': {name: {'sha256': sha(body), 'bytes': len(body)} for name, body in files.items()},
              'derived': {'stackjsxgraph.classic.js': {'from': 'stackjsxgraph.js', 'sha256': sha(derived), 'bytes': len(derived),
                          'change': 'module exports dropped; the text is wrapped in a function returning stack_jxg, declared as a global'}},
              'jsxgraph': '1.12.2'}
    outputs = {**files, 'stackjsxgraph.classic.js': derived}
    del outputs['stackjsxgraph.js']  # the module text is only an input of the derivation
    if args.check:
        for name, body in outputs.items():
            if (TARGET / name).read_bytes() != body:
                sys.exit(f'{name} differs from the pinned STACK files')
        if json.loads((TARGET / 'PROVENANCE.json').read_text()) != record:
            sys.exit('PROVENANCE.json differs from the pinned STACK files')
        print('jsxgraph assets match', PIN)
        return
    TARGET.mkdir(parents=True, exist_ok=True)
    for name, body in outputs.items():
        (TARGET / name).write_bytes(body)
    (TARGET / 'PROVENANCE.json').write_text(json.dumps(record, indent=1) + '\n')
    print('vendored', PIN)


if __name__ == '__main__':
    main()
