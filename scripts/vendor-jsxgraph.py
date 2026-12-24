#!/usr/bin/env python3
"""Vendor JSXGraph from npm and the binding from the pinned STACK checkout.

    python scripts/vendor-jsxgraph.py /path/to/moodle-qtype_stack   # a checkout at the pin
    python scripts/vendor-jsxgraph.py /path/to/moodle-qtype_stack --check

To upgrade, check `npm view jsxgraph@latest version dist.integrity`, update
scripts/jsxgraph-pin.json, run this script and review the licences and NOTICE.
The core, stylesheet and licence texts are the original npm files under the
board's local names. Only the STACK binding is adapted to a classic script.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / '_extensions/ctm-stack/stack-board'
PIN = json.loads((ROOT / '_extensions/ctm-stack/native/stack-pin.json').read_text())['revision']
JSXGRAPH = json.loads((ROOT / 'scripts/jsxgraph-pin.json').read_text())
TARBALL = f"https://registry.npmjs.org/jsxgraph/-/jsxgraph-{JSXGRAPH['version']}.tgz"
NPM_FILES = {
    'jsxgraphcore.min.js': 'package/distrib/jsxgraphcore.js',
    'jsxgraph.min.css': 'package/distrib/jsxgraph.css',
    'LICENSE.MIT.txt': 'package/LICENSE.MIT',
    'COPYING.LGPL-3.0.txt': 'package/LICENSE.LGPL',
}
EXPORT = 'export const stack_jxg = {'
DEFAULT = 'export default stack_jxg;'


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def jsxgraph_files(tarball: Path | None) -> dict[str, bytes]:
    if tarball is None:
        with urllib.request.urlopen(TARBALL, timeout=120) as response:
            data = response.read()
    else:
        data = tarball.read_bytes()
    integrity = 'sha512-' + base64.b64encode(hashlib.sha512(data).digest()).decode('ascii')
    if integrity != JSXGRAPH['integrity']:
        sys.exit('JSXGraph npm tarball integrity mismatch')
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:gz') as archive:
        package = json.load(archive.extractfile('package/package.json'))
        if package['name'] != 'jsxgraph' or package['version'] != JSXGRAPH['version']:
            sys.exit('JSXGraph npm package differs from the pin')
        return {name: archive.extractfile(source).read() for name, source in NPM_FILES.items()}


def classic(source: str) -> str:
    """STACK's module text as a classic script that declares the global `stack_jxg`."""
    if source.count(EXPORT) != 1 or source.rstrip().count(DEFAULT) != 1 or not source.rstrip().endswith(DEFAULT):
        raise SystemExit('stackjsxgraph.js no longer has the expected two export statements')
    body = source.replace(EXPORT, 'const stack_jxg = {', 1).rstrip()[:-len(DEFAULT)].rstrip()
    return 'var stack_jxg = (function () {\n' + body + '\nreturn stack_jxg;\n})();\n'


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('stack', type=Path)
    parser.add_argument('--tarball', type=Path, help='use a local copy of the pinned npm tarball')
    parser.add_argument('--check', action='store_true', help='compare, do not write')
    args = parser.parse_args()
    revision = subprocess.check_output(['git', '-C', str(args.stack), 'rev-parse', 'HEAD'], text=True).strip()
    if revision != PIN:
        sys.exit(f'{args.stack} is at {revision}, not the pin {PIN}')
    binding = subprocess.check_output(['git', '-C', str(args.stack), 'show', PIN + ':corsscripts/stackjsxgraph.js'])
    derived = classic(binding.decode('utf-8')).encode('utf-8')
    files = jsxgraph_files(args.tarball)
    record = {'repository': 'maths/moodle-qtype_stack', 'revision': PIN, 'path': 'corsscripts/',
              'files': {'stackjsxgraph.js': {'sha256': sha(binding), 'bytes': len(binding)}},
              'derived': {'stackjsxgraph.classic.js': {'from': 'stackjsxgraph.js', 'sha256': sha(derived), 'bytes': len(derived),
                          'change': 'module exports dropped; the text is wrapped in a function returning stack_jxg, declared as a global'}},
              'jsxgraph': JSXGRAPH['version'],
              'npm': {'tarball': TARBALL, 'integrity': JSXGRAPH['integrity'],
                      'files': {name: {'from': NPM_FILES[name], 'sha256': sha(body), 'bytes': len(body)}
                                for name, body in files.items()}}}
    outputs = {**files, 'stackjsxgraph.classic.js': derived}
    pins = f"JSXGraph {JSXGRAPH['version']} and STACK {PIN}"
    if args.check:
        for name, body in outputs.items():
            if (TARGET / name).read_bytes() != body:
                sys.exit(f'{name} differs from the files generated from {pins}')
        if json.loads((TARGET / 'PROVENANCE.json').read_text()) != record:
            sys.exit(f'PROVENANCE.json differs from the record generated from {pins}')
        print('Board assets match', pins)
        return
    TARGET.mkdir(parents=True, exist_ok=True)
    for name, body in outputs.items():
        (TARGET / name).write_bytes(body)
    (TARGET / 'PROVENANCE.json').write_text(json.dumps(record, indent=1) + '\n')
    print('Vendored', pins)


if __name__ == '__main__':
    main()
