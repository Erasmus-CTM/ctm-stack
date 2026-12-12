"""STACK PHP parity (batch 9): small features that blocked questions from building or running, on the real native engine (runtime-v3).

PHP references (the pinned source): stack/input/inputbase.class.php (response_to_contents: an empty answer of an input with the option
allowempty is EMPTYANSWER, validate_student_response: that state is valid and shows nothing), question.php (a question without input and
response tree is an information item). The tests need a staged runtime-v3 (CTM_STACK_NATIVE_PACKAGE) and the installed ctm-checkers parts,
like the other native integration tests."""
import os
from pathlib import Path
import pytest
from test_php_parity_engine import make, input_xml, prt_xml, run

PACKAGE = os.environ.get('CTM_STACK_NATIVE_PACKAGE')
pytestmark = pytest.mark.skipif(not (PACKAGE and (Path(PACKAGE) / 'package.json').is_file() and os.environ.get('CTM_CHECKERS_FOLDER')),
                                reason='needs CTM_STACK_NATIVE_PACKAGE (staged runtime-v3) and CTM_CHECKERS_FOLDER')


def test_an_information_item_builds_and_runs_without_inputs_and_trees(tmp_path):
    xml = make([], [], text='Only text: {@1+1@}.')
    seed, = run(tmp_path, xml, [{'op': 'seed'}])['results']
    assert 'error' not in seed
    assert seed['tests']['teacher']['unattempted'] == [] and seed['tests']['teacher']['score'] == 0
    out = run(tmp_path, xml, [{'op': 'grade', 'answers': {}}])
    assert 'Only text: \\({2}\\).' in out['plan']['question_html']


def test_a_question_with_inputs_and_no_tree_is_still_one_of_stack(tmp_path):
    # An input that no tree reads is never graded; the build does not need a tree.
    xml = make([input_xml('ans', 'x')], [])
    seed, = run(tmp_path, xml, [{'op': 'seed'}])['results']
    assert 'error' not in seed


def allow_empty(**extra):
    return make([input_xml('ans', 'x', options='allowempty', mustverify='0', **extra), input_xml('other', 'y', mustverify='0')],
                [prt_xml('p', 'ans', 'x'), prt_xml('q', 'other', 'y')],
                variables='')


def test_an_empty_algebraic_answer_with_allowempty_is_the_name_emptyanswer(tmp_path):
    out = run(tmp_path, allow_empty(), [
        {'op': 'validate', 'answers': {'ans': '', 'other': 'y'}},
        {'op': 'grade', 'answers': {'ans': '', 'other': 'y'}, 'options': {'acceptValid': True}},
        {'op': 'grade', 'answers': {'ans': 'x', 'other': 'y'}, 'options': {'acceptValid': True}},
        {'op': 'grade', 'answers': {'ans': '', 'other': ''}, 'options': {'acceptValid': True}},
    ])['results']
    empty, graded_empty, graded, both_empty = out
    # valid, no message, nothing to show (render_validation returns '' for an empty answer of such an input)
    assert empty['inputs']['ans']['valid'] is True and empty['inputs']['ans']['feedback'] == '' and empty['inputs']['ans']['latex'] == ''
    # the tree is graded: EMPTYANSWER is not x
    assert graded_empty['prts']['p']['score'] == 0 and graded_empty['prts']['q']['score'] == 1 and graded_empty['unattempted'] == []
    assert graded['score'] == 1
    # the input without the option stays blank, and its tree is not attempted
    assert both_empty['inputs']['other']['blank'] is True and both_empty['unattempted'] == ['q'] and both_empty['prts']['p']['score'] == 0


def test_a_tree_can_test_for_emptyanswer_and_the_teacher_may_give_it(tmp_path):
    prt = prt_xml('p', 'is(ans=EMPTYANSWER)', 'true', test='AlgEquiv')
    xml = make([input_xml('ans', 'EMPTYANSWER', options='allowempty', mustverify='0')], [prt])
    seed, = run(tmp_path, xml, [{'op': 'seed'}])['results']
    assert 'error' not in seed and seed['tests']['teacher']['score'] == 1
    empty, typed, other = run(tmp_path, xml, [{'op': 'grade', 'answers': {'ans': ''}, 'options': {'acceptValid': True}},
                                              {'op': 'grade', 'answers': {'ans': 'EMPTYANSWER'}, 'options': {'acceptValid': True}},
                                              {'op': 'grade', 'answers': {'ans': 'x'}, 'options': {'acceptValid': True}}])['results']
    assert empty['score'] == 1 and typed['score'] == 1 and other['score'] == 0


def test_an_empty_answer_without_the_option_is_blank(tmp_path):
    xml = make([input_xml('ans', 'x', mustverify='0')], [prt_xml('p', 'ans', 'x')])
    blank, = run(tmp_path, xml, [{'op': 'grade', 'answers': {'ans': ''}, 'options': {'acceptValid': True}}])['results']
    assert blank['inputs']['ans']['blank'] is True and blank['prts'] == {}


def test_a_numerical_input_with_allowempty_reads_an_empty_answer_as_emptyanswer(tmp_path):
    xml = make([input_xml('ans', '2', type='numerical', options='allowempty', mustverify='0')], [prt_xml('p', 'ans', '2', test='NumAbsolute', testoptions='0.1')])
    empty, = run(tmp_path, xml, [{'op': 'validate', 'answers': {'ans': ''}}])['results']
    assert empty['inputs']['ans']['valid'] is True and empty['inputs']['ans']['feedback'] == ''
