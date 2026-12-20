#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The files of the owned Maxima runtime package (runtime-v4) that a page serves, for a consumer that is not a STACK card (math-exercise's equivalence
reasoning cell). Standard library only: no checker wheel, no producer. Prints {root, packageHash, files} as JSON, the same record that ctm_stack_native.py's
NativeBackend.runtime_resources() gives a card (the runtime that the page loads is the one whose package.json has that hash).

  python runtime-resources.py PROJECT_FOLDER

The package is CTM_STACK_NATIVE_PACKAGE, else PROJECT_FOLDER/_ctm-stack-native, else native/runtime-v4 beside this file."""
import hashlib
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT_PACKAGE = '_ctm-stack-native'


def locate(project):
    named = os.environ.get('CTM_STACK_NATIVE_PACKAGE')
    candidates = [Path(named)] if named else [Path(project) / PROJECT_PACKAGE, HERE / 'runtime-v4']
    for candidate in candidates:
        if (candidate / 'package.json').is_file():
            return candidate.resolve()
    sys.exit('Stage the owned runtime-v4 package for the equivalence reasoning input: run `python %s --download --output %s` in the project folder, '
             'or set CTM_STACK_NATIVE_PACKAGE to a staged package%s' % (
                 (HERE.parent / 'stage-native.py').as_posix(), PROJECT_PACKAGE, ' (it names %s, which holds none)' % named if named else ''))


def resources(root):
    document = (root / 'package.json').read_bytes()
    spec = json.loads(document)
    notices = []
    for name in ('LICENSES', 'BUILD-NOTICES.md', 'SITE-NOTICES-context.md', 'SOURCE-OFFER.txt'):
        source = root / name
        if source.is_file():
            notices.append(name)
        elif source.is_dir():
            notices.extend(path.relative_to(root).as_posix() for path in sorted(source.rglob('*')) if path.is_file())
    return {'root': str(root), 'packageHash': hashlib.sha256(document).hexdigest(),
            'files': ['package.json'] + ['runtime/' + r['path'] for r in spec['runtimeAssets']] + ['stack/' + r['path'] for r in spec['stackFiles']] + notices}


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('usage: runtime-resources.py PROJECT_FOLDER')
    print(json.dumps(resources(locate(sys.argv[1]))))
