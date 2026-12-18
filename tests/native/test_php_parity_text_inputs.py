"""STACK PHP parity (batch 7): the text and list inputs on the real native engine (Maxima runtime-v4).

PHP references (the pinned source): stack/input/freetext (4096 characters, the value is a Maxima string), singlechar (one character,
`You can only enter a single character here.`), textarea (one expression on each non-empty line, the value is a list), notes (always
valid, never assessed, `(This input is not assessed automatically by STACK.)`) and varmatrix (a row on each line, the entries of a row
separated by spaces, a comma is refused). The tests need a staged runtime-v4 (CTM_STACK_NATIVE_PACKAGE) and the installed ctm-checkers
parts, like the other native integration tests."""
import os
from pathlib import Path
import pytest
from test_php_parity_engine import make, input_xml, prt_xml, run

PACKAGE = os.environ.get('CTM_STACK_NATIVE_PACKAGE')
pytestmark = pytest.mark.skipif(not (PACKAGE and (Path(PACKAGE) / 'package.json').is_file() and os.environ.get('CTM_CHECKERS_FOLDER')),
                                reason='needs CTM_STACK_NATIVE_PACKAGE (staged runtime-v4) and CTM_CHECKERS_FOLDER')


def one(tmp_path, kind, teacher, test, answers, *, sans='ans', tans=None, variables='', options='', ops=('validate',)):
    xml = make([input_xml('ans', teacher, type=kind, mustverify='0', showvalidation='1', options=options)],
               [prt_xml('p', sans, tans or teacher, test=test)], variables=variables)
    return run(tmp_path, xml, [{'op': op, 'answers': {'ans': a}, 'options': {'acceptValid': True}} for a in answers for op in ops])['results']


def test_a_single_character_input_refuses_a_second_character(tmp_path):
    ok, two, empty = one(tmp_path, 'singlechar', 'x', 'AlgEquiv', ['x', 'xy', ''])
    assert ok['inputs']['ans']['valid'] is True
    assert two['inputs']['ans']['valid'] is False and 'You can only enter a single character here.' in two['inputs']['ans']['feedback']
    assert empty['inputs']['ans']['valid'] is False or empty['status'] != 'valid'
    right, wrong = one(tmp_path, 'singlechar', 'x', 'AlgEquiv', ['x', 'y'], ops=('grade',))
    assert right['score'] == 1 and wrong['score'] == 0


def test_a_free_text_input_is_a_string_of_at_most_4096_characters(tmp_path):
    # STACK measures the value of the answer, the Maxima string with its quotes and the escapes of a backslash and of a quote
    # (freetext extra_validation: strlen of the converted text): 4094 characters are 4096, 4095 are 4097.
    ok, edge, over, escaped = one(tmp_path, 'freetext', '"hello"', 'String', ['hello', 'a' * 4094, 'a' * 4095, 'a' * 2047 + '"' * 2047],
                                  tans='"hello"', options='manualgraded:false')
    assert ok['inputs']['ans']['valid'] is True and edge['inputs']['ans']['valid'] is True
    assert over['inputs']['ans']['valid'] is False
    assert 'Your answer should not be more than 4096 characters long. It is currently 4097 characters.' in over['inputs']['ans']['feedback']
    assert 'It is currently 6143 characters.' in escaped['inputs']['ans']['feedback']
    long, = one(tmp_path, 'freetext', '"hello"', 'String', ['a' * 4097], tans='"hello"', options='manualgraded:false')
    assert 'It is currently 4099 characters.' in long['inputs']['ans']['feedback']
    right, wrong = one(tmp_path, 'freetext', '"hello"', 'String', ['hello', 'Hello'], tans='"hello"', ops=('grade',), options='manualgraded:false')
    assert right['score'] == 1 and wrong['score'] == 0


def test_a_text_area_is_the_list_of_its_non_empty_lines(tmp_path):
    right, other, blank_lines = one(tmp_path, 'textarea', '[1,2]', 'AlgEquiv', ['1\n2', '1\n3', '1\n\n2\n'], ops=('grade',))
    assert right['score'] == 1 and other['score'] == 0
    assert blank_lines['score'] == 1                     # the empty lines are not entries
    bad, = one(tmp_path, 'textarea', '[1,2]', 'AlgEquiv', ['1\nx+'], ops=('validate',))
    assert bad['inputs']['ans']['valid'] is False


def test_a_variable_size_matrix_is_read_by_rows_and_spaces(tmp_path):
    right, wrong = one(tmp_path, 'varmatrix', 'matrix([1,2],[3,4])', 'AlgEquiv', ['1 2\n3 4', '1 2\n3 5'], ops=('grade',))
    assert right['score'] == 1 and wrong['score'] == 0
    comma, = one(tmp_path, 'varmatrix', 'matrix([1,2],[3,4])', 'AlgEquiv', ['1,2\n3 4'])
    assert comma['inputs']['ans']['valid'] is False
    # stackCas_unencpsulated_varmatrix and stackCas_varmatrix_eg (the English strings of the pinned STACK)
    assert comma['inputs']['ans']['feedback'].strip() == (
        'In a matrix of variable size <b>use spaces to separate items</b>, not a comma. '
        'E.g. <span class="stacksyntaxexample">1 2</span> rather than <span class="stacksyntaxexample">1,2</span>.')


def test_a_notes_input_is_always_valid_and_never_assessed(tmp_path):
    xml = make([input_xml('ans', 'x'), input_xml('n', 'true', type='notes', mustverify='0')],
               [prt_xml('p', 'ans', 'x')], text=' [[input:n]] [[validation:n]]')
    answers = {'ans': 'x', 'n': 'any text at all'}
    shown, pending, graded = run(tmp_path, xml, [
        {'op': 'validate', 'answers': answers},
        {'op': 'grade', 'answers': answers},
        {'op': 'grade', 'answers': answers, 'options': {'verified': ['ans']}},
    ])['results']
    assert shown['inputs']['n']['valid'] is True
    assert '(This input is not assessed automatically by STACK.)' in shown['inputs']['n']['feedback']
    assert pending['verify'] is True
    assert graded['score'] == 1 and graded['inputs']['n']['state'] == 'invalid'


def test_a_tree_requiring_notes_never_runs(tmp_path):
    # STACK's Notes.xml supplies free writing and expects no result from AlgEquiv(ans1, true).
    xml = make([input_xml('ans1', 'true', type='notes')], [prt_xml('prt1', 'ans1', 'true')],
               qtests='<qtest><testcase>1</testcase><description/>'
                      '<testinput><name>ans1</name><value>We can add in anything.</value></testinput>'
                      '<expected><name>prt1</name><expectedscore/><expectedpenalty/>'
                      '<expectedanswernote>NULL</expectedanswernote></expected></qtest>')
    tests, zero, one, teacher = run(tmp_path, xml, [
        {'op': 'tests'},
        {'op': 'grade', 'answers': {'ans1': '0'}, 'options': {'verified': True}},
        {'op': 'grade', 'answers': {'ans1': '1'}, 'options': {'acceptValid': True}},
        {'op': 'grade', 'answers': {'ans1': 'Notes'}, 'options': {'acceptValid': True, 'teacher': True}},
    ])['results']
    assert tests['passed']
    actual = tests['results'][0]['actual']
    assert 'We can add in anything.' in actual['inputs']['ans1']['latex']
    for result in (actual, zero, one, teacher):
        assert result['status'] == 'invalid' and result['score'] == 0
        assert result['prts'] == {} and result['unattempted'] == ['prt1']
        assert result['inputs']['ans1']['state'] == 'invalid' and not result['verify']
