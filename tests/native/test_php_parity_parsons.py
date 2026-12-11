"""STACK PHP parity: the Parsons (drag-and-drop) input on the real native engine (Maxima runtime-v3).

PHP references (the pinned source): stack/input/parsons/parsons.class.php (a JSON input: the state of the browser is `[[{"used": ..., "available": ...}, time]]`,
the teacher answer is `[ta, steps]` for an ordering, three elements for a grouping and four for matching or a grid, the message `Invalid state for Parson's input.`),
stack/maxima/proof.mac (parsons_decode, parsons_answer, group_answer, match_answer) and contrib/prooflib.mac and matchlib.mac (stack_include_contrib). The tests need a
staged runtime-v3 (CTM_STACK_NATIVE_PACKAGE) and the installed ctm-checkers parts, like the other native integration tests; the STACK samples are read from
CTM_STACK_SOURCE (a checkout of the pinned source) and skipped without it."""
import base64
import json
import os
from pathlib import Path

import pytest
from test_php_parity_engine import run

PACKAGE = os.environ.get('CTM_STACK_NATIVE_PACKAGE')
SOURCE = os.environ.get('CTM_STACK_SOURCE')
pytestmark = pytest.mark.skipif(not (PACKAGE and (Path(PACKAGE) / 'package.json').is_file() and os.environ.get('CTM_CHECKERS_FOLDER')),
                                reason='needs CTM_STACK_NATIVE_PACKAGE (staged runtime-v3) and CTM_CHECKERS_FOLDER')
FIXTURE = Path(__file__).resolve().parents[1] / 'fixtures/parsons-order.xml'
STEPS = ['assume', 'write', 'add', 'conc', 'bad']


def b64(key):
    return base64.b64encode(key.encode()).decode()


def state(used, available=(), stamp=0):
    return json.dumps([[{'used': [[[b64(k) for k in used]]], 'available': [b64(k) for k in available]}, stamp]], separators=(',', ':'))


def question(**changes):
    xml = FIXTURE.read_text().replace('<text>Even sum proof</text>', '<text>Parity</text>', 1)
    for old, new in changes.items():
        xml = xml.replace(old, new)
    return xml


def grade(tmp_path, answers, xml=None):
    return run(tmp_path, xml or question(), [{'op': 'grade', 'answers': {'ans1': a}} for a in answers])['results']


def test_an_ordering_is_graded_by_proof_mac_and_the_distance_decides(tmp_path):
    right, other_order, short, wrong_step = grade(tmp_path, [
        state(['assume', 'write', 'add', 'conc'], ['bad']), state(['write', 'assume', 'add', 'conc'], ['bad']),
        state(['assume', 'write', 'add'], ['conc', 'bad']), state(['assume', 'write', 'add', 'bad'], ['conc'])])
    assert right['score'] == 1 and right['inputs']['ans1']['valid'] is True
    assert other_order['score'] == 0 and short['score'] == 0 and wrong_step['score'] == 0


def test_the_state_that_the_browser_sends_is_read_strictly(tmp_path):
    invalid = ['', 'x', '[]', '[[{"used":[[["' + b64('assume') + '"]]],"available":[]},0]', '{"used":1}',
               json.dumps([[{'used': [[[b64('nokey')]]], 'available': []}, 0]]),                              # a key that is not the question's
               json.dumps([[{'used': [[[b64('assume'), b64('assume')]]], 'available': []}, 0]]),            # a key twice
               json.dumps([[{'used': [[[1]]], 'available': []}, 0]]), json.dumps([[{'used': [[[None]]], 'available': []}, 0]]),
               '[[{"used":[[["%s"]]],"used":[[["%s"]]],"available":[]},0]]' % (b64('assume'), b64('write')),     # an object key twice
               state(['assume']) + ' ; stop();', '"$ ; :lisp (quit)', '[[{"used":[[["\\"; stop(); \\""]]],"available":[]},0]]', '\\' * 50, '[' * 5000,
               'a' * 400000]
    results = grade(tmp_path, invalid[1:])
    for text, result in zip(invalid[1:], results):
        detail = result['inputs']['ans1']
        assert detail['valid'] is False and result['score'] == 0, text[:60]
        assert detail['feedback'] == "Invalid state for Parson's input.", (text[:60], detail)
    blank, = grade(tmp_path, [''])
    assert blank['inputs']['ans1']['blank'] is True and blank['status'] == 'invalid'


def test_allowempty_reads_an_empty_arrangement_as_an_answer(tmp_path):
    xml = question(**{'<options></options>': '<options>allowempty</options>'})
    blank, = grade(tmp_path, [''], xml)
    assert blank['inputs']['ans1'].get('blank') is not True and blank['score'] == 0
    # What the card sends for an emptied arrangement with allowempty: STACK's JSON state with an empty `used` (a PRT that decodes it works on it).
    emptied, = grade(tmp_path, [state([], STEPS)], xml)
    assert emptied['inputs']['ans1']['valid'] is True and emptied['score'] == 0, emptied['inputs']
    # Without the option the same state is an answer too (the card only sends it when something is placed or the option is set).


def test_the_model_answer_is_an_ordering_when_it_starts_with_proof_as_stack_reads_it(tmp_path):
    # STACK (parsons.class.php) takes `[proof...` for an ordering whatever else it has; any other model answer is a grouping with three elements, a grid with
    # four, and otherwise "incorrect model answer". A list of two that is not a proof was an ordering here.
    for teacher in ('[ta, proof_steps]', '[proof_c("assume", "write", "add", "conc"), proof_steps]'):
        seeded, = run(tmp_path, question(**{'<tans>[ta, proof_steps]</tans>': '<tans>%s</tans>' % teacher}), [{'op': 'seed'}])['results']
        assert seeded['tests']['teacher']['score'] == 1, teacher
    for teacher in ('[["assume", "write", "add", "conc"], proof_steps]', '[ta]', '[ta, proof_steps, 3, 2, 1]'):
        with pytest.raises(AssertionError, match='could not evaluate the question program'):
            run(tmp_path, question(**{'<tans>[ta, proof_steps]</tans>': '<tans>%s</tans>' % teacher}), [{'op': 'seed'}])


def test_the_question_and_its_own_tests_run_and_the_model_answer_has_full_marks(tmp_path):
    seeded, = run(tmp_path, question(), [{'op': 'seed'}])['results']
    assert seeded['tests']['teacher']['score'] == 1


@pytest.mark.skipif(not SOURCE, reason='needs CTM_STACK_SOURCE (the pinned STACK source)')
@pytest.mark.parametrize('sample', [
    'Doc-Examples/Specialist-Tools-Docs/ParsonsProof/Parsons-1-minimal.xml',
    'Doc-Examples/Specialist-Tools-Docs/ParsonsProof/Parsons-4-DAG-Proof.xml',
    'Doc-Examples/Specialist-Tools-Docs/Drag-and-drop/Drag_and_drop-1-grouping.xml',
    'Doc-Examples/Specialist-Tools-Docs/Drag-and-drop/Drag_and_drop-2-Grid.xml',
    'Doc-Examples/Specialist-Tools-Docs/Drag-and-drop/Drag_and_drop-3-Grid_with_index.xml',
    'Templates/Parsons-Proof/Parsons-proof-template.xml'])
def test_stacks_own_parsons_samples_pass_their_own_tests(tmp_path, sample):
    import re
    text = (Path(SOURCE) / 'samplequestions/stacklibrary' / sample).read_text()
    text = re.sub(r'(<question type="stack">\s*<name>\s*<text>).*?(</text>)', r'\1Parity\2', text, count=1, flags=re.S)
    seeded, = run(tmp_path, text, [{'op': 'seed'}])['results']
    assert seeded['tests']['teacher']['score'] == 1
