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
    empty, typed, other, shown = run(tmp_path, xml, [{'op': 'grade', 'answers': {'ans': ''}, 'options': {'acceptValid': True}},
                                                     {'op': 'grade', 'answers': {'ans': 'EMPTYANSWER'}, 'options': {'acceptValid': True}},
                                                     {'op': 'grade', 'answers': {'ans': 'x'}, 'options': {'acceptValid': True}},
                                                     {'op': 'validate', 'answers': {'ans': 'EMPTYANSWER'}}])['results']
    assert empty['score'] == 1 and typed['score'] == 1 and other['score'] == 0
    # the text EMPTYANSWER is the empty answer: valid, nothing shown (not the preview of a name)
    assert shown['inputs']['ans'] == {'valid': True, 'latex': '', 'feedback': ''}


def test_an_empty_answer_without_the_option_is_blank(tmp_path):
    xml = make([input_xml('ans', 'x', mustverify='0')], [prt_xml('p', 'ans', 'x')])
    blank, = run(tmp_path, xml, [{'op': 'grade', 'answers': {'ans': ''}, 'options': {'acceptValid': True}}])['results']
    assert blank['inputs']['ans']['blank'] is True and blank['prts'] == {}


def test_a_numerical_input_with_allowempty_reads_an_empty_answer_as_emptyanswer(tmp_path):
    xml = make([input_xml('ans', '2', type='numerical', options='allowempty', mustverify='0')], [prt_xml('p', 'ans', '2', test='NumAbsolute', testoptions='0.1')])
    empty, = run(tmp_path, xml, [{'op': 'validate', 'answers': {'ans': ''}}])['results']
    assert empty['inputs']['ans']['valid'] is True and empty['inputs']['ans']['feedback'] == ''


def test_an_ordering_of_a_symbol_that_the_library_declares_a_pattern_variable_leaves_its_property_in_place(tmp_path):
    # `a` carries the property matchdeclare in the runtime (the trigonometric simplifier): ordergreat(a,b,c) is refused for a symbol with
    # any other property, but not for this one, and the end of the ordering (kill) leaves the symbol as the library has it.
    xml = make([input_xml('ans', 'a', mustverify='0')], [prt_xml('p', 'ans', 'a')], variables='ordergreat(a,b,c);')
    first, props, again, props2 = run(tmp_path, xml, [{'op': 'seed'}, {'op': 'probe', 'expression': 'string(properties(a))'},
                                                       {'op': 'seed'}, {'op': 'probe', 'expression': 'string(properties(a))'}])['results']
    assert 'error' not in first and first['tests']['teacher']['score'] == 1
    assert props == '[matchdeclare]' and props2 == '[matchdeclare]'
    assert 'error' not in again


def test_an_ordering_of_a_symbol_with_a_value_of_the_library_is_still_refused(tmp_path):
    xml = make([input_xml('ans', 'a', mustverify='0')], [prt_xml('p', 'ans', 'a')], variables='ordergreat(URL_BASE,b);')
    with pytest.raises(AssertionError, match='Maxima could not evaluate the question program'):
        run(tmp_path, xml, [{'op': 'seed'}])


def test_stack_linear_algebra_declare_writes_c_and_r_as_vectors_and_is_undone_after_the_program(tmp_path):
    # linearalgebra_core.mac: texput of c and r with stack_matrix_disp, and declare([c,r],nonscalar).
    text = ' {@c(1,2,3)@} {@r(4,5)@}'
    declared = make([input_xml('ans', 'x', mustverify='0')], [prt_xml('p', 'ans', 'x')], variables='stack_linear_algebra_declare(true);', text=text)
    plain = make([input_xml('ans', 'x', mustverify='0')], [prt_xml('p', 'ans', 'x')], variables='', text=text)
    html = run(tmp_path, declared, [{'op': 'seed'}])['plan']['question_html']
    assert r'\({\left[\begin{array}{c} 1 \\ 2 \\ 3 \end{array}\right]}\)' in html
    assert r'\({\left[\begin{array}{cc} 4 & 5 \end{array}\right]}\)' in html
    # the next question of the same worker writes them as functions again
    plain_html = run(tmp_path, plain, [{'op': 'seed'}])['plan']['question_html']
    assert r'\({c\left(1 , 2 , 3\right)}\)' in plain_html and 'array' not in plain_html


def test_a_question_that_includes_matrix_mac_runs(tmp_path):
    # matrix.mac: texput of aug_matrix with a function of TeX, functions that define local functions in a block, and the locals written %_si1.
    xml = make([input_xml('ans', 'x', mustverify='0')], [prt_xml('p', 'ans', 'x')],
               variables='stack_include_contrib("matrix.mac");A:matrix([1,2],[3,4]);B:aug_matrix(A,matrix([5],[6]));s:mat_disp_eqns(A,matrix([5],[6]),[x,y]);',
               text=' {@B@} {@s@}')
    seed, = run(tmp_path, xml, [{'op': 'seed'}])['results']
    assert 'error' not in seed
    html = run(tmp_path, xml, [{'op': 'seed'}])['plan']['question_html']
    assert r'\begin{array}' in html and '5' in html and '6' in html


def test_the_define_block_gives_a_name_a_value_for_the_rest_of_its_text_only(tmp_path):
    # castext2/blocks/define.block.php: key="expression" assigns where the block stands, the block is empty. The value is that of one evaluation of
    # the text: the next text of the question reads the question variable again, and `simp` is the one of the program.
    xml = make([input_xml('ans', 'x', mustverify='0')], [prt_xml('p', 'ans', 'x')], variables='a:1; s:2+3;',
               text='{@a@}[[define a="a+10" b="a*2"/]]|{@a@}|{@b@}|{@2+3@}[[define simp="false"/]]{@2+3@}')
    xml = xml.replace('<generalfeedback format="html"><text/></generalfeedback>', '<generalfeedback format="html"><text>{@a@} {@2+3@}</text></generalfeedback>')
    out = run(tmp_path, xml, [{'op': 'seed'}])
    html = out['plan']['question_html']
    assert '\\({1}\\)|\\({11}\\)|\\({22}\\)|\\({5}\\)\\({2+3}\\)' in html, html
    # a text that has no define sees the question variable and the program's simp again
    assert out['plan']['generalfeedback_html'] == '\\({1}\\) \\({5}\\)'   # simp is the program's again
    refused = [make([input_xml('ans', 'x', mustverify='0')], [prt_xml('p', 'ans', 'x')], text='[[define ans="1"/]]'),
               make([input_xml('ans', 'x', mustverify='0')], [prt_xml('p', 'ans', 'x')], text='[[define ibase="16"/]]'),
               make([input_xml('ans', 'x', mustverify='0')], [prt_xml('p', 'ans', 'x')], text='[[define a="eval_string(1)"/]]')]
    for text in refused:
        with pytest.raises(Exception):
            run(tmp_path, text, [{'op': 'seed'}])
