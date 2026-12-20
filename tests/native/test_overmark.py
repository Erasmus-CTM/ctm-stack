"""The build's own check of a question (compile-question.mjs, QuestionCompiler.seed): a trivial answer that scores full marks is classified, not always a fault.

Besides the teacher's answer, the build grades the answers 0 and 1 of every algebraic input. When such an answer scores full marks, is not algebraically the
teacher's answer and no XML test of the question expects it, the build grades it again with other sampled answers and with the answer tests traced, and the engine has
to show that no answer test took part in the marks:
  - `as-authored`: the marks and the nodes that were visited do not change with the answer, and every node that was visited and depends on the answer either compares
    two expressions that print the same (an identity) or leaves the marks as they are whatever it says (additive scoring that clamps at 1). The question gives the marks
    as it is written; the build continues and records a warning;
  - `overmark-answertest`: everything else (an answer test returned true for the input against something other than itself, the marks change with the answer, a property
    test such as LowestTerms said true, the marks hang on a false result, the build could not trace it). A fault of the engine is possible: the build stops,
    unless an XML test expects the marks or the card names the answer in `accept-overmark`. The text of the question's variables is never read for this.
The record of a seed names the evidence that the question's XML tests give: `xml-mixed` (some test expects less than full marks), `xml-full-only` (every test
expects full marks) and `self-check-only` (no test). Needs the staged runtime (CTM_STACK_NATIVE_PACKAGE) and CTM_CHECKERS_FOLDER, like test_php_parity_engine.py."""
import os
from pathlib import Path
import sys
import pytest

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = os.environ.get('CTM_STACK_NATIVE_PACKAGE')
FOLDER = os.environ.get('CTM_CHECKERS_FOLDER')
pytestmark = pytest.mark.skipif(not (PACKAGE and (Path(PACKAGE) / 'package.json').is_file() and FOLDER), reason='needs CTM_STACK_NATIVE_PACKAGE and CTM_CHECKERS_FOLDER')
sys.path.insert(0, str(ROOT / 'tests/native'))
from test_php_parity_engine import input_xml, prt_xml, make, run  # noqa: E402


def qtest(number, answer, score, note=None):
    note = note or ('p-T' if score == '1' else 'p-F')
    return ('<qtest><testcase>%d</testcase><testinput><name>ans1</name><value>%s</value></testinput><expected><name>p</name>'
            '<expectedscore>%s</expectedscore><expectedpenalty>%s</expectedpenalty><expectedanswernote>%s</expectedanswernote></expected></qtest>'
            % (number, answer, score, '0' if score == '1' else '', note))


def seed(tmp_path, teacher, sans, tans, tests=''):
    """The record of seed 1 or {'error': message}; prts are named p, node 0."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    xml = make([input_xml('ans1', teacher)], [prt_xml('p', sans, tans)], qtests=tests)
    return run(tmp_path, xml, [{'op': 'seed'}])['results'][0]


def probes(record):
    return {(p['input'], p['answer']): p for p in record['tests']['wrongProbes']}


def test_full_mark_xml_examples_can_score_zero_on_a_formative_tree(tmp_path):
    # The model answer 1/2 and both probes 0 and 1 are roots. An extra hint has no marks.
    hint = prt_xml('hint', 'ans1', '2').replace('<feedbackstyle>1', '<feedbackstyle>0')
    expected_hint = ('<expected><name>hint</name><expectedscore>0</expectedscore><expectedpenalty>0.1</expectedpenalty>'
                     '<expectedanswernote>hint-F</expectedanswernote></expected>')
    tests = ''.join(qtest(i, answer, '1').replace('</qtest>', expected_hint + '</qtest>')
                    for i, answer in enumerate(['0', '1'], 1))
    xml = make([input_xml('ans1', '1/2')], [prt_xml('p', 'ans1*(ans1-1)*(2*ans1-1)', '0'), hint],
               text='[[feedback:hint]]', qtests=tests)
    record = run(tmp_path, xml, [{'op': 'seed'}])['results'][0]
    assert 'error' not in record, record
    assert record['teacherInputs'] == {'ans1': '0'}
    assert record['tests']['evidence'] == {'kind': 'xml-full-only', 'qtests': 2, 'belowFull': 0}
    assert probes(record)[('ans1', '1')]['expectedByTest'] is True
    for row in record['tests']['qtests']['results']:
        assert row['passed'] and {check['prt'] for check in row['checks']} == {'p', 'hint'}


def test_a_wrong_answer_that_an_answer_test_calls_the_teachers_stops_the_build(tmp_path):
    result = seed(tmp_path, '1', 'ans1*(ans1-1)', '0')                # AlgEquiv(ans1*(ans1-1),0) is true for the answer 0: the engine's answer test said so
    assert 'overmark-answertest' in result['error'] and 'the answer 0 to ans1' in result['error'] and 'self-check-only' in result['error'], result


def test_the_evidence_is_named_in_the_stop(tmp_path):
    only_full = seed(tmp_path / 'a', '1', 'ans1*(ans1-1)', '0', qtest(1, '1', '1'))
    assert 'overmark-answertest' in only_full['error'] and 'xml-full-only' in only_full['error'], only_full
    mixed = seed(tmp_path / 'b', '1', 'ans1*(ans1-1)', '0', qtest(1, '1', '1') + qtest(2, '2', '0'))
    assert 'overmark-answertest' in mixed['error'] and 'xml-mixed' in mixed['error'], mixed


def test_a_test_that_expects_the_marks_makes_the_probe_an_expected_answer(tmp_path):
    # x(x-1)=0 has two roots: 1 is the teacher's answer and 0 is a right answer too, stated by a test.
    record = seed(tmp_path / 'a', '1', 'ans1*(ans1-1)', '0', qtest(1, '1', '1') + qtest(2, '0', '1') + qtest(3, '2', '0'))
    assert 'error' not in record, record
    assert record['tests']['evidence'] == {'kind': 'xml-mixed', 'qtests': 3, 'belowFull': 1}
    zero = probes(record)[('ans1', '0')]
    assert zero['expectedByTest'] is True and zero['warning'] is False
    only_full = seed(tmp_path / 'b', '1', 'ans1*(ans1-1)', '0', qtest(1, '1', '1') + qtest(2, '0', '1'))
    assert 'error' not in only_full and only_full['tests']['evidence']['kind'] == 'xml-full-only', only_full


def test_a_test_for_another_answer_does_not_expect_the_probe(tmp_path):
    # a test for the answer 0.0 expects full marks, but the probe is the answer 0:
    # the written inputs of the test decide (whitespace apart): a test for 0.0 is not a test for 0.
    result = seed(tmp_path, '1', 'ans1*(ans1-1)', '0', qtest(1, '1', '1') + qtest(2, '0.0', '1'))
    assert 'overmark' in result['error'], result


def test_an_answer_that_is_algebraically_the_teachers_answer_is_not_a_wrong_answer(tmp_path):
    model = '(x+1)^2-x^2-2*x'
    record = seed(tmp_path, model, 'ans1', model)                      # the probe 1 is the model answer, written another way
    assert 'error' not in record, record
    skipped = probes(record)[('ans1', '1')]
    assert skipped == {'input': 'ans1', 'answer': '1', 'skipped': 'algebraically the teacher answer'}, skipped
    assert record['tests']['evidence']['kind'] == 'self-check-only'
    zero = probes(record)[('ans1', '0')]
    assert zero['warning'] is False and zero['result']['score'] == 0


def test_a_sound_question_without_tests_builds_and_is_self_check_only(tmp_path):
    record = seed(tmp_path, 'x+1', 'ans1', 'x+1')
    assert 'error' not in record and record['tests']['evidence'] == {'kind': 'self-check-only', 'qtests': 0, 'belowFull': 0}, record
    assert all(p['warning'] is False for p in record['tests']['wrongProbes'])


def test_a_zero_teacher_answer_is_not_probed_with_itself(tmp_path):
    record = seed(tmp_path, '0', 'ans1', '0')
    assert 'error' not in record and ('ans1', '0') not in probes(record) and ('ans1', '1') in probes(record), record


def test_a_probe_with_partial_marks_is_not_over_marking(tmp_path):
    # the false branch gives 0.75: below full marks, so the probe is a wrong answer that is rightly marked down
    tmp_path.mkdir(parents=True, exist_ok=True)
    prt = prt_xml('p', 'ans1', 'x+1').replace('<falsescore>0</falsescore>', '<falsescore>0.75</falsescore>')
    record = run(tmp_path, make([input_xml('ans1', 'x+1')], [prt]), [{'op': 'seed'}])['results'][0]
    assert 'error' not in record, record
    zero = probes(record)[('ans1', '0')]
    assert zero['warning'] is False and abs(zero['result']['score'] - 0.75) < 1e-9, zero


def two_inputs(tmp_path, tests):
    """ans1 and ans2 are both 1 for the teacher; the tree p is satisfied when each of them is 0 or 1 (a sum: with a product, the other answer would make it 0)."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    prt = prt_xml('p', 'ans1*(ans1-1)+ans2*(ans2-1)', '0')
    return run(tmp_path, make([input_xml('ans1', '1'), input_xml('ans2', '1')], [prt], qtests=tests), [{'op': 'seed'}])['results'][0]


def qtest_two(number, first, second):
    return ('<qtest><testcase>%d</testcase><testinput><name>ans1</name><value>%s</value></testinput><testinput><name>ans2</name><value>%s</value></testinput>'
            '<expected><name>p</name><expectedscore>1</expectedscore><expectedpenalty>0</expectedpenalty><expectedanswernote>p-T</expectedanswernote></expected></qtest>'
            % (number, first, second))


def test_a_test_expects_a_probe_only_when_it_gives_every_input_of_it(tmp_path):
    # the probes are (ans1=0, ans2=1) and (ans1=1, ans2=0); the test (0, 0) agrees with each of them in one input only
    result = two_inputs(tmp_path / 'a', qtest_two(1, '1', '1') + qtest_two(2, '0', '0'))
    assert 'overmark' in result['error'], result
    record = two_inputs(tmp_path / 'b', qtest_two(1, '1', '1') + qtest_two(2, '0', '1') + qtest_two(3, '1', '0'))
    assert 'error' not in record and all(p['warning'] is False for p in record['tests']['wrongProbes']), record


def test_a_test_that_leaves_a_response_tree_out_does_not_expect_the_probe(tmp_path):
    # two trees mark ans1; the test for the answer 0 names the tree p only, so it does not say that 0 scores full marks in q
    def expected(name):
        return ('<expected><name>%s</name><expectedscore>1</expectedscore><expectedpenalty>0</expectedpenalty><expectedanswernote>%s-T</expectedanswernote></expected>'
                % (name, name))
    def test(number, answer, names):
        return ('<qtest><testcase>%d</testcase><testinput><name>ans1</name><value>%s</value></testinput>%s</qtest>'
                % (number, answer, ''.join(expected(n) for n in names)))
    tmp_path.mkdir(parents=True, exist_ok=True)
    xml = make([input_xml('ans1', '1')], [prt_xml('p', 'ans1*(ans1-1)', '0'), prt_xml('q', 'ans1*(ans1-1)', '0')],
               qtests=test(1, '1', 'pq') + test(2, '0', 'p'))
    result = run(tmp_path, xml, [{'op': 'seed'}])['results'][0]
    assert 'overmark' in result.get('error', ''), result


def backend_record(tmp_path, options, teacher='1', sans='ans1*(ans1-1)', tans='0'):
    """The record of seed 1 of a question whose tree says that the answers 0 and 1 are the teacher's, built through NativeBackend with the options of a card; raises what the build raises."""
    sys.path.insert(0, str(ROOT / '_extensions/ctm-stack'))
    authoring = Path(os.environ.get('CTM_CHECKERS_SOURCE', ROOT / '_ctm-checkers-source')) / 'authoring'
    if authoring.is_dir():
        sys.path.insert(0, str(authoring))
    from ctm_stack_native import NativeBackend
    tmp_path.mkdir(parents=True, exist_ok=True)
    path = tmp_path / 'question.xml'
    path.write_text(make([input_xml('ans1', teacher)], [prt_xml('p', sans, tans)]))
    with NativeBackend(runtime_root=PACKAGE, checker_folder=FOLDER, project_root=str(tmp_path)) as backend:
        question = backend.load_question(path, 'Parity', options)
        backend.seed_record(question, 1)
        return next(iter(backend.records.values()))


def test_the_card_option_accept_overmark_names_the_answers_that_an_answer_test_may_accept(tmp_path):
    """A question that is a demonstration (it grades nothing) says which answers: `#| accept-overmark: [ans1=0, ans1=1]`. The answers are still reported."""
    with pytest.raises(Exception, match='overmark-answertest'):
        backend_record(tmp_path / 'a', {})
    with pytest.raises(Exception, match='overmark-answertest'):
        backend_record(tmp_path / 'b', {'accept-overmark': 'false'})
    with pytest.raises(Exception, match='overmark-answertest'):
        backend_record(tmp_path / 'c', {'accept-overmark': '[ans1=1]'})            # the answer 0 is not named
    record = backend_record(tmp_path / 'd', {'accept-overmark': '[ans1=0]'})
    assert any('the answer 0 to ans1 scores full marks through an answer test (accepted by the card option accept-overmark' in w for w in record['warnings']), record.get('warnings')
    assert record['tests']['overmark']['answerTest'][0]['answer'] == '0'
    assert record['tests']['evidence']['kind'] == 'self-check-only'


def test_accept_overmark_that_names_nothing_that_can_be_probed_is_refused(tmp_path):
    for value in ('true', '', '[ans1]', '[ans1=2]', '[1=0]'):
        with pytest.raises(Exception, match='accept-overmark names the answers'):
            backend_record(tmp_path / ('v%d' % len(value)), {'accept-overmark': value})


def test_accept_overmark_that_names_an_input_the_question_does_not_have_is_refused(tmp_path):
    """An answer of an input that does not exist is never probed: the option would accept nothing, and a misspelt name would look as if it had worked."""
    for number, value in enumerate(('[ans2=0]', '[ans1=0, ans2=1]', '[Ans1=0]')):
        with pytest.raises(Exception, match=r'accept-overmark names .*(is not an input|are not inputs) of the question \(its inputs: ans1\)'):
            backend_record(tmp_path / ('n%d' % number), {'accept-overmark': value})


def test_accept_overmark_does_not_turn_an_as_authored_question_into_anything_else(tmp_path):
    record = backend_record(tmp_path, {}, 'x+1', 'ans1', 'ans1')
    assert [o['reason'] for o in record['tests']['overmark']['asAuthored']] == ['self-comparison'] * 2, record['tests'].get('overmark')


# ---- the shapes of the measured sample: the question gives the marks as it is written ----

def node(name, test, sans, tans, true, false):
    """One node; true and false are (mode, score, next node or -1)."""
    def side(label, spec):
        mode, score, nxt = spec
        return (f'<{label}scoremode>{mode}</{label}scoremode><{label}score>{score}</{label}score><{label}penalty/><{label}nextnode>{nxt}</{label}nextnode>'
                f'<{label}answernote>p-{name}-{label[0].upper()}</{label}answernote><{label}feedback format="html"><text/></{label}feedback>')
    return ('<node><name>%s</name><answertest>%s</answertest><sans>%s</sans><tans>%s</tans><testoptions/><quiet>0</quiet>%s%s</node>'
            % (name, test, sans, tans, side('true', true), side('false', false)))


def tree(name, nodes, variables=''):
    return ('<prt><name>%s</name><value>1.0</value><autosimplify>1</autosimplify><feedbackstyle>1</feedbackstyle>'
            '<feedbackvariables><text>%s</text></feedbackvariables>%s</prt>' % (name, variables, ''.join(nodes)))


def built(tmp_path, inputs, prts, tests=''):
    tmp_path.mkdir(parents=True, exist_ok=True)
    return run(tmp_path, make(inputs, prts, qtests=tests), [{'op': 'seed'}])['results'][0]


def as_authored(record):
    return {(o['input'], o['answer']): o['reason'] for o in record['tests']['overmark']['asAuthored']}


def test_an_input_that_no_tree_reads_gives_full_marks_as_authored(tmp_path):
    # PT.2.11 and the checkanswertype shapes: the tree grades ans1 only, and ans2 is never read
    record = built(tmp_path, [input_xml('ans1', 'x+1'), input_xml('ans2', 'x+2')], [prt_xml('p', 'ans1', 'x+1')])
    assert 'error' not in record, record
    assert as_authored(record) == {('ans2', '0'): 'input-not-read', ('ans2', '1'): 'input-not-read'}, record['tests']['overmark']
    assert all(p['warning'] is False for p in record['tests']['wrongProbes'] if p['input'] == 'ans1')
    assert any('no answer test approved a trivial answer among the sampled answers, and the question gives it full marks as written' in w and 'ans2' in w for w in record['warnings']), record['warnings']
    assert record['tests']['evidence']['kind'] == 'self-check-only'


def test_a_test_that_compares_the_input_with_itself_gives_full_marks_as_authored(tmp_path):
    # "Two-way binding": AlgEquiv(ans1,ans1)
    record = built(tmp_path, [input_xml('ans1', 'x+1')], [prt_xml('p', 'ans1', 'ans1')])
    assert 'error' not in record, record
    assert as_authored(record) == {('ans1', '0'): 'self-comparison', ('ans1', '1'): 'self-comparison'}, record['tests']['overmark']
    # the same through a feedback variable that is made of the input
    through = built(tmp_path / 'v', [input_xml('ans1', 'x+1')], [tree('p', [node(0, 'AlgEquiv', 'fv', 'ans1', ('=', 1, -1), ('=', 0, -1))], 'fv:ans1;')])
    assert 'error' not in through and set(as_authored(through).values()) == {'self-comparison'}, through


def test_additive_scoring_that_clamps_gives_full_marks_through_false_branches_as_authored(tmp_path):
    # PT.2.11, PT.2.3.23 and PT.5.3.19: every node adds marks, and the false branches add enough to reach 1 (the score is clamped to 1)
    nodes = [node(0, 'AlgEquiv', 'ans1', 'x+1', ('+', '0.5', 1), ('+', '0.6', 1)), node(1, 'AlgEquiv', 'ans1', 'x+2', ('+', '0.5', -1), ('+', '0.6', -1))]
    record = built(tmp_path, [input_xml('ans1', 'x+1')], [tree('p', nodes)])
    assert 'error' not in record, record
    assert as_authored(record) == {('ans1', '0'): 'full-marks-without-a-true-test', ('ans1', '1'): 'full-marks-without-a-true-test'}, record['tests']['overmark']
    zero = probes(record)[('ans1', '0')]
    assert zero['warning'] is True and zero['overmark'] == 'as-authored' and zero['result']['prts']['p']['score'] == 1


def test_a_true_answer_test_on_the_input_in_another_tree_is_an_answertest_overmark(tmp_path):
    # p ignores ans1 (as authored), q says that ans1*(ans1-1) is 0: the stop names the tree that did
    record = built(tmp_path, [input_xml('ans1', '1')], [prt_xml('p', 'x', 'x'), prt_xml('q', 'ans1*(ans1-1)', '0')])
    assert 'overmark-answertest' in record['error'] and 'the marks of q change with the answer' in record['error'], record


def test_one_answer_test_overmark_stops_the_build_among_as_authored_ones(tmp_path):
    record = built(tmp_path, [input_xml('ans1', '1'), input_xml('ans2', '1')], [prt_xml('p', 'ans1*(ans1-1)', '0')])
    assert 'overmark-answertest' in record['error'] and 'ans1' in record['error'] and 'ans2' not in record['error'], record


def test_a_sympy_card_refuses_accept_overmark_and_a_maxima_card_does_not(tmp_path):
    """The option names answers that the Maxima build checks; the SymPy build does not check them, so a card that builds with SymPy refuses it instead of ignoring it."""
    import importlib.util
    authoring = Path(os.environ.get('CTM_CHECKERS_SOURCE', ROOT / '_ctm-checkers-source')) / 'authoring'
    if authoring.is_dir():
        sys.path.insert(0, str(authoring))
    sys.path.insert(0, str(ROOT / '_extensions/ctm-stack'))
    spec = importlib.util.spec_from_file_location('question_variants', ROOT / '_extensions/ctm-stack/question-variants.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    source = '#| cas: sympy\n#| accept-overmark: [ans1=0]\n#| file: question.xml\n'
    with pytest.raises(ValueError, match='accept-overmark belongs to cas: maxima'):
        module.request({'source': source, 'projectRoot': str(tmp_path)})
    with pytest.raises(ValueError, match='accept-overmark belongs to cas: maxima'):
        module.request({'source': '#| accept-overmark: [ans1=0]\n#| file: question.xml\n', 'backend': 'sympy', 'projectRoot': str(tmp_path)})


# ---- shapes that hide the answer from a reader of the text of the variables: the engine's trace is what decides ----
T = ('=', 1, -1)
F = ('=', 0, -1)
HIDDEN = {
    'chain7': ('a1:ans1*(ans1-1); a2:a1; a3:a2; a4:a3; a5:a4; a6:a5; a7:a6;', 'a7', '0', 'AlgEquiv'),
    'comment': ('/* the answer */ sa:ans1*(ans1-1);', 'sa', '0', 'AlgEquiv'),
    'newline': ('sa:ans1*(ans1-1)\nsb:sa', 'sb', '0', 'AlgEquiv'),
    'list-assignment': ('[sa,sb]:[ans1*(ans1-1),1];', 'sa', '0', 'AlgEquiv'),
    'redefinition': ('sa:ans1; sa:sa*(sa-1);', 'sa', '0', 'AlgEquiv'),
    'substitution': ('fv:ans1*(ans1-1);', 'fv', '0', 'SubstEquiv'),
    'property-test': ('', 'ans1', 'ans1', 'LowestTerms'),
}


@pytest.mark.parametrize('name', sorted(HIDDEN))
def test_an_answer_test_overmark_that_the_text_of_the_variables_hides_stops_the_build(tmp_path, name):
    variables, sans, tans, test = HIDDEN[name]
    record = built(tmp_path, [input_xml('ans1', '1')], [tree('p', [node(0, test, sans, tans, T, F)], variables)])
    assert 'overmark-answertest' in record.get('error', ''), record
    assert 'the answer 0 to ans1' in record['error'], record


def test_a_guard_node_before_the_node_that_reads_the_answer_does_not_hide_it(tmp_path):
    record = built(tmp_path, [input_xml('ans1', '1')], [tree('p', [node(0, 'AlgEquiv', '1', '1', ('=', 0, 1), F), node(1, 'AlgEquiv', 'ans1*(ans1-1)', '0', T, F)])])
    assert 'overmark-answertest' in record.get('error', ''), record


def test_one_tree_that_compares_the_answer_with_itself_does_not_hide_another_tree_that_reads_it(tmp_path):
    record = built(tmp_path, [input_xml('ans1', '1')], [tree('p', [node(0, 'AlgEquiv', 'ans1', 'ans1', T, F)]),
                                                      tree('q', [node(0, 'AlgEquiv', 'g', '0', T, F)], '/**/g:ans1*(ans1-1);')])
    assert 'overmark-answertest' in record.get('error', '') and 'q' in record['error'], record


def test_the_same_verdict_of_a_property_test_is_an_answertest_with_the_teacher_answer_as_the_second_argument_too(tmp_path):
    for number, tans in enumerate(('ans1', '1')):
        record = built(tmp_path / str(number), [input_xml('ans1', '1')], [tree('p', [node(0, 'LowestTerms', 'ans1', tans, T, F)])])
        assert 'overmark-answertest' in record.get('error', '') and 'LowestTerms' in record['error'], record


def test_full_marks_from_a_false_result_that_the_marks_hang_on_are_an_answertest_overmark(tmp_path):
    # the first node's false result gives full marks, and a true result of it would lead to a node that gives none to this answer: the marks hang on what the engine says
    record = built(tmp_path, [input_xml('ans1', 'x+1')], [tree('p', [node(0, 'AlgEquiv', 'ans1', 'x+1', ('=', 1, 1), ('=', 1, -1)), node(1, 'AlgEquiv', 'ans1', 'x+1', ('=', 1, -1), ('=', 0, -1))])])
    assert 'overmark-answertest' in record.get('error', '') and 'returned false' in record['error'], record



# ---- what the trace has to see: every printed argument of a test (its options too), the input behind a quoted name, the print variables of the author, the answers that are sampled ----
def with_options(xml, options):
    return xml.replace('<testoptions/>', '<testoptions>%s</testoptions>' % options)


def hidden_in_the_arguments(name):
    """(inputs, trees) of the shapes in which the answer is read where the first two printed arguments do not show it."""
    one = [input_xml('ans1', '5')]
    shapes = {
        # the tolerance (third argument) reads the answer, and the test says true for every answer that is sampled
        'options-true': (one, [tree('p', [with_options(node(0, 'NumAbsolute', '5', '6', T, F), '2+ans1^2')])]),
        # the tolerance reads the answer, the test says false, and the marks hang on that
        'options-false': (one, [tree('p', [with_options(node(0, 'NumAbsolute', '5', '6', F, T), 'ans1^2/1000')])]),
        # a real comparison of the answer, written in the options: the arguments that are printed first do not change
        'options-compare': (one, [tree('p', [with_options(node(0, 'NumAbsolute', '0', '0', T, F), 'ans1*(ans1-1)*(ans1-5)+1/10')])]),
        # the options are a call of the author's function that reads the answer
        'options-function': (one, [tree('p', [with_options(node(0, 'NumAbsolute', '5', '6', T, F), 'f()')], 'f():=2+ans1^2;')]),
        # a second input decides through the options of a tree that reads the first
        'options-second-input': ([input_xml('ans1', '5'), input_xml('ans2', '5')], [tree('p', [with_options(node(0, 'NumAbsolute', 'ans1', '5', T, F), '1+ans2^2')])]),
        # the quoted input: printed as its name (not evaluated again), which the walk takes for a read of the input
        'quoted-in-a-variable': (one, [tree('p', [node(0, 'GT', 'sa', '-10', T, F)], "sa:'(ans1);")]),
        'quoted-in-a-variable-false': (one, [tree('p', [node(0, 'AlgEquiv', 'sa', '100', F, T)], "sa:'(ans1);")]),
        'quoted-in-the-node': (one, [tree('p', [node(0, 'GT', "'(ans1)", '-10', T, F)])]),
        # the author's print variable: a float that prints as 1.0e+3 for every answer
        'print-precision-2': (one, [tree('p', [node(0, 'GT', 'sa', '0', T, F)], 'fpprintprec:2; sa:float(ans1)+1000.0;')]),
        'print-precision-1': (one, [tree('p', [node(0, 'GT', 'sa', '0', T, F)], 'fpprintprec:1; sa:float(ans1)+1000.0;')]),
        'print-precision-unset': (one, [tree('p', [node(0, 'GT', 'sa', '0', T, F)], 'sa:float(ans1)+1000.0;')]),
        # a polynomial that vanishes at 0, 1, the teacher's answer and the rational answers of the sample: only an answer that is no rational number shows it
        'vanishes-at-the-rational-answers': (one, [tree('p', [node(0, 'AlgEquiv', 'ans1*(ans1-1)*(ans1-7)*(ans1+3)*(5*ans1-2)*(ans1-5)*(ans1-11)', '0', T, F)])]),
        # the same, where the answers of the sample that are no integers (sqrt(2), zz+1) change nothing: the test says true for all of them and only the printed options differ
        'options-numeric-only': (one, [tree('p', [with_options(node(0, 'NumAbsolute', '5', '6', T, F), '1+(if numberp(ans1) then ans1^2 else 0)')])]),
        'print-precision-numeric-only': (one, [tree('p', [node(0, 'GT', 'sa', '0', T, F)], 'fpprintprec:2; sa:if numberp(ans1) then float(ans1)+1000.0 else 1005.0;')]),
        # the plain control
        'plain': (one, [tree('p', [node(0, 'GT', 'ans1', '-10', T, F)])]),
    }
    return shapes[name]


@pytest.mark.parametrize('name', ['options-true', 'options-false', 'options-compare', 'options-function', 'options-second-input', 'quoted-in-a-variable',
                                  'quoted-in-a-variable-false', 'quoted-in-the-node', 'print-precision-2', 'print-precision-1', 'print-precision-unset',
                                  'options-numeric-only', 'print-precision-numeric-only', 'vanishes-at-the-rational-answers', 'plain'])
def test_an_answer_that_is_read_where_the_first_two_printed_arguments_do_not_show_it_stops_the_build(tmp_path, name):
    inputs, trees = hidden_in_the_arguments(name)
    record = built(tmp_path, inputs, trees)
    assert 'overmark-answertest' in record.get('error', ''), record
    assert 'the answer 0 to ans1' in record['error'], record
    # no answer of this question is given as the question's own: nothing is recorded as as-authored
    assert 'as-authored' not in record['error'], record


def test_the_arguments_of_a_test_are_printed_without_being_evaluated_again(tmp_path):
    # A quoted argument whose value is an error when it is evaluated, which only the answer test's own errcatch survives. The trace prints the argument as it is: it must not stop the
    # build with the error of a second evaluation, and the build goes on as it did before the arguments were printed (as-authored where the engine shows that, and no stop here: the
    # input ans1 is not read by any tree, and ans2 is only compared with the teacher's answer; the test GT of the tree p is false for the quoted argument and the false branch gives the marks).
    two = [input_xml('ans1', '5'), input_xml('ans2', '3')]
    for name, argument in (('quoted-error', "'(first([]))"), ('control', 'first([0])')):
        record = built(tmp_path / name, two, [tree('p', [node(0, 'GT', argument, '0', F, T)]), tree('q', [node(0, 'AlgEquiv', 'ans2', '3', T, F)])])
        assert 'error' not in record, (name, record)
        # the answers 0 and 1 of ans1 are given as the question is written, and the engine shows why: no test reads ans1
        assert [(o['input'], o['answer'], o['reason']) for o in record['tests']['overmark']['asAuthored']] == [('ans1', '0', 'input-not-read'), ('ans1', '1', 'input-not-read')], (name, record)


def test_the_trace_is_made_while_the_tree_has_simp_off_after_a_test_that_leaves_it_off(tmp_path):
    # The tree sets simp off before it calls a test, LowestTerms leaves it off, and the wrapper prints the arguments in that state: the trace has to be made (the stop names the test
    # that said true) and not fail with "could not be traced". A stop is the result of every trace that fails too, so the message is what is looked at.
    record = built(tmp_path, [input_xml('ans1', '5')], [tree('p', [node(0, 'LowestTerms', 'ans1', 'ans1', T, F)])])
    error = record.get('error', '')
    assert 'LowestTerms of node 0 of p returned true for it' in error and 'could not be traced' not in error, record
