"""options.yml lists every option of ctm-stack that the code reads, and nothing else.

The `#|` lines of a card are read by ctm-stack.lua (`opts.name`, `bool(opts, 'name')` ...) and by the Python producer
(`options.get('name')`); the `stack:` metadata section is read with `ctm.settings.*`. All of it is compared with
`_extensions/ctm-stack/options.yml` in both directions, with the allowed values and literal defaults of the settings calls too.
"""
import copy
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import options_drift as drift  # noqa: E402

EXTENSION = ROOT / '_extensions' / 'ctm-stack'
LUA = ['_extensions/ctm-stack/ctm-stack.lua', '_extensions/ctm-stack/native/runtime-assets.lua']
PYTHON = ['_extensions/ctm-stack/*.py']
KEY = r'''["'](?P<key>[a-z][a-z-]*)["']'''

RULES = [
    drift.Rule(LUA, 'cell', r'\bopts\[' + KEY + r'\]'),
    drift.Rule(LUA, 'cell', r'\bopts\.(?P<key>[a-z][a-z-]*)\b'),
    drift.Rule(LUA, 'cell', r'\b(?:bool|integer)\(opts,\s*' + KEY),
    # ctm-libs reads the policy and context options of a card: ctm.feedback.selection / context
    drift.Rule(LUA, 'cell', r'\bfeedback\.selection\(block,selectionOpts\)', key='feedback-policy'),
    drift.Rule(LUA, 'cell', r'\bfeedback\.context\(block,opts,false\)', key='context'),
    drift.Rule(LUA, 'cell', r'\bfeedback\.context\(block,opts,false\)', key='feedback-context'),
    drift.Rule(PYTHON, 'cell', r'\boptions\.get\(\s*' + KEY),
    drift.Rule(PYTHON, 'cell', r'\boptions\[' + KEY + r'\]'),
    drift.Rule(PYTHON, 'cell', KEY + r'\s+(?:not\s+)?in\s+options\b'),
]
INTERNAL = {
    ('cell', None, 'python-checkers'),  # removed: the build stops and says to use checker
    ('cell', None, 'seed'),             # removed: the build stops and says to review variants
    # shared with the other components: declared by ctm-libs
    ('settings', 'stack', 'save'),
}
# Declared, but read by another repository's code (the variant producer of ctm-checkers builds the review card).
READ_ELSEWHERE = {('cell', None, 'review')}


def code():
    reads = drift.collect(ROOT, RULES)
    calls = drift.settings_calls(ROOT, LUA)
    reads += [drift.Read('settings', call.section, call.key, call.file, call.line) for call in calls]
    return reads, calls


@pytest.fixture(scope='module')
def state():
    reads, calls = code()
    return drift.load(EXTENSION / 'options.yml'), reads, calls


def test_the_file_matches_the_code_in_both_directions(state):
    data, reads, calls = state
    assert drift.compare(data, reads, calls, internal=INTERNAL, unread_ok=READ_ELSEWHERE) == []


def test_the_extraction_finds_the_options(state):
    _, reads, _ = state
    found = {(read.where, read.key) for read in reads}
    for expected in (('cell', 'label'), ('cell', 'cas'), ('cell', 'variants'), ('cell', 'diagnostics'), ('cell', 'checker'),
                     ('cell', 'checker-value'), ('cell', 'accept-overmark'), ('cell', 'tests'), ('cell', 'feedback-policy'),
                     ('cell', 'context'), ('settings', 'cas'), ('settings', 'runtime-url')):
        assert expected in found


def test_an_option_the_code_reads_but_the_file_lacks_is_reported(state):
    data, reads, calls = state
    data = copy.deepcopy(data)
    data['options'] = [o for o in data['options'] if not (o['where'] == 'settings' and o['key'] == 'runtime-url')]
    problems = drift.compare(data, reads, calls, internal=INTERNAL, unread_ok=READ_ELSEWHERE)
    assert any('`runtime-url`' in p and 'does not declare' in p for p in problems), problems


def test_a_declared_option_that_no_code_reads_is_reported(state):
    data, reads, calls = state
    data = copy.deepcopy(data)
    data['options'].append(dict(key='never-read', where='cell', type='string', description='Nothing reads this.', example='never-read: x'))
    problems = drift.compare(data, reads, calls, internal=INTERNAL, unread_ok=READ_ELSEWHERE)
    assert any('`never-read`' in p and 'no code reads' in p for p in problems), problems


def test_changed_values_and_defaults_of_a_setting_are_reported(state):
    data, reads, calls = state
    data = copy.deepcopy(data)
    for option in data['options']:
        if option['where'] == 'settings' and option['key'] == 'cas':
            option['values'] = ['maxima']
            option['default'] = 'sympy'
    problems = drift.compare(data, reads, calls, internal=INTERNAL, unread_ok=READ_ELSEWHERE)
    assert any('allows' in p and '`cas`' in p for p in problems), problems
    assert any('defaults to' in p and '`cas`' in p for p in problems), problems
