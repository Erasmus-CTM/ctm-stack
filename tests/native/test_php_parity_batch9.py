"""STACK PHP parity (batch 9): small features that blocked questions from building or running, on the real native engine (runtime-v3).

PHP references (the pinned source): stack/input/inputbase.class.php (response_to_contents: an empty answer of an input with the option
allowempty is EMPTYANSWER, validate_student_response: that state is valid and shows nothing), question.php (a question without input and
response tree is an information item). The tests need a staged runtime-v3 (CTM_STACK_NATIVE_PACKAGE) and the installed ctm-checkers parts,
like the other native integration tests."""
import os
from pathlib import Path
import pytest
from test_php_parity_engine import make, input_xml, prt_xml, run
from test_php_parity_batch3 import php, STACK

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


def test_only_a_question_with_no_input_and_no_tree_is_an_information_item(tmp_path):
    # An input that no tree reads, and a tree that no input feeds, are not information items: the import refuses them as before.
    for xml, message in ((make([input_xml('ans', 'x')], []), 'requires response trees or a block checker'),
                         (make([], [prt_xml('p', 'ans', 'x')]), 'requires unique inputs')):
        with pytest.raises(Exception, match=message):
            run(tmp_path, xml, [{'op': 'seed'}])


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
    # (the mutant that reads the text as a name shows its preview: the latex of the name)
    assert shown['inputs']['ans']['valid'] is True and shown['inputs']['ans']['latex'] == '' and shown['inputs']['ans']['feedback'] == ''
    plain, = run(tmp_path, make([input_xml('ans', 'x', mustverify='0')], [prt_xml('p', 'ans', 'x')]), [{'op': 'validate', 'answers': {'ans': 'x'}}])['results']
    assert plain['inputs']['ans']['latex'] != ''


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
    # [[define key="expression"/]] assigns where the block stands and is empty. The value is that of one evaluation of the text: the next text of
    # the question reads the question variable again, and `simp` is the one of the program.
    xml = make([input_xml('ans', 'x', mustverify='0')], [prt_xml('p', 'ans', 'x')], variables='a:1; s:2+3;',
               text='{@a@}[[define a="a+10" b="a*2"/]]|{@a@}|{@b@}|{@2+3@}[[define simp="false"/]]{@2+3@}')
    xml = xml.replace('<generalfeedback format="html"><text/></generalfeedback>', '<generalfeedback format="html"><text>{@a@} {@2+3@}</text></generalfeedback>')
    out = run(tmp_path, xml, [{'op': 'seed'}])
    html = out['plan']['question_html']
    assert '\\({1}\\)|\\({11}\\)|\\({22}\\)|\\({5}\\)\\({2+3}\\)' in html, html
    # a text that has no define sees the question variable and the program's simp again
    assert out['plan']['generalfeedback_html'] == '\\({1}\\) \\({5}\\)'   # simp is the program's again
    refused = [('[[define ans="1"/]]', 'writes the name of the input ans'),
               ('[[define ibase="16"/]]', 'a written name must not be .*ibase'),
               ('[[define EMPTYANSWER="5"/]]', 'a written name must not be the name of an empty answer'),
               ('[[define a="eval_string(1)"/]]', 'eval_string'),
               ('[[define a="1"]]', 'a \\[\\[define block that does not parse')]
    for text, message in refused:
        with pytest.raises(Exception, match=message):
            run(tmp_path, make([input_xml('ans', 'x', mustverify='0')], [prt_xml('p', 'ans', 'x')], text=text), [{'op': 'seed'}])


def test_an_empty_answer_with_allowempty_is_graded_at_once_even_when_the_input_must_verify(tmp_path):
    # inputbase::validate_student_response: an empty answer of an input with allowempty has the state SCORE whatever mustverify says.
    xml = make([input_xml('ans', 'EMPTYANSWER', options='allowempty', mustverify='1')], [prt_xml('p', 'ans', 'EMPTYANSWER')])
    empty, typed = run(tmp_path, xml, [{'op': 'grade', 'answers': {'ans': ''}}, {'op': 'grade', 'answers': {'ans': 'EMPTYANSWER'}}])['results']
    assert empty['score'] == 1 and empty['status'] != 'invalid' and empty['inputs']['ans']['state'] == 'score'
    assert typed['score'] == 1
    # a typed answer of the same input still has to be validated first
    xml = make([input_xml('ans', 'x', options='allowempty', mustverify='1')], [prt_xml('p', 'ans', 'x')])
    first, again = run(tmp_path, xml, [{'op': 'grade', 'answers': {'ans': 'x'}}, {'op': 'grade', 'answers': {'ans': 'x'}, 'options': {'verified': True}}])['results']
    assert first['inputs']['ans']['state'] == 'valid' and first['score'] == 0 and again['score'] == 1


def test_the_name_emptyanswer_is_not_written_by_a_program(tmp_path):
    for variables in ('EMPTYANSWER:5;', 'EMPTYANSWER(x):=x;', 'f:lambda([EMPTYANSWER],EMPTYANSWER+1);', 'b:block([EMPTYANSWER],EMPTYANSWER:1,EMPTYANSWER);'):
        xml = make([input_xml('ans', '5', options='allowempty', mustverify='0')], [prt_xml('p', 'ans', '5')], variables=variables)
        with pytest.raises(Exception, match='name of an empty answer'):
            run(tmp_path, xml, [{'op': 'seed'}])


def test_ordering_a_symbol_with_a_property_other_than_the_one_of_a_is_refused(tmp_path):
    # `a` is the one symbol that the contributed files order and that carries the library's property matchdeclare; the other pattern variables of the
    # library (STACKNUM1, ...) carry it too, and ordering them is refused like any symbol that the runtime defines.
    xml = make([input_xml('ans', 'x', mustverify='0')], [prt_xml('p', 'ans', 'x')], variables='ordergreat(STACKNUM1,b);')
    with pytest.raises(AssertionError, match='Maxima could not evaluate the question program'):
        run(tmp_path, xml, [{'op': 'seed'}])


@pytest.mark.skipif(not (STACK / 'stack/input/inputbase.class.php').is_file(), reason='needs the STACK source (CTM_STACK_SOURCE)')
def test_the_text_emptyanswer_is_a_blank_answer_without_allowempty_as_in_the_php_input(tmp_path):
    # The PHP side runs the unmodified input classes (tests/native/oracle/inputs.php, kind blank): without the option, an empty text and the text
    # EMPTYANSWER are blank; with it, neither is. The name is compared as typed: with a space before or after it, the text is not blank, and
    # with the option the answer is then the expression EMPTYANSWER (validated and shown like any name), not the empty answer.
    texts = ('', 'EMPTYANSWER', ' EMPTYANSWER', 'EMPTYANSWER ', '  ', 'x', '1')
    cases = [{'type': kind, 'text': text, 'allowempty': allow} for kind in ('algebraic', 'numerical', 'units') for allow in (False, True)
             if not (kind == 'units' and allow) for text in texts]
    reference = php(tmp_path, 'inputs.php', {'kind': 'blank', 'cases': cases})['cases']
    for (kind, allow), start in {(c['type'], c['allowempty']): n for n, c in reversed(list(enumerate(cases)))}.items():
        group, expected = cases[start:start + len(texts)], reference[start:start + len(texts)]
        xml = make([input_xml('ans', '1', type=kind, options='allowempty' if allow else '', mustverify='0')], [prt_xml('p', 'ans', '1')])
        results = run(tmp_path, xml, [{'op': 'validate', 'answers': {'ans': case['text']}} for case in group])['results']
        for case, want, got in zip(group, expected, results):
            assert bool(got['inputs']['ans'].get('blank')) == want['blank'], (case, want, got['inputs']['ans'])
            if allow and case['text'] in (' EMPTYANSWER', 'EMPTYANSWER '):
                assert got['inputs']['ans']['valid'] is True and got['inputs']['ans']['latex'] != '', (case, got['inputs']['ans'])
            if allow and case['text'] in ('', '  ', 'EMPTYANSWER'):
                assert got['inputs']['ans']['valid'] is True and got['inputs']['ans']['latex'] == '', (case, got['inputs']['ans'])
