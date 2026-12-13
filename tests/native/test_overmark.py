"""The build's own check of a question (compile-question.mjs, QuestionCompiler.seed): a trivial answer that scores full marks is classified, not always a fault.

Besides the teacher's answer, the build grades the answers 0 and 1 of every algebraic input. When such an answer scores full marks, is not algebraically the
teacher's answer and no XML test of the question expects it, the trace of the grade says why:
  - `as-authored`: no answer test said that the answer is the teacher's (no tree reads the input, a test compares the input with itself, or the marks come through
    false branches with additive scoring that clamps at 1). The question gives the marks as it is written; the build continues and records a warning;
  - `overmark-answertest`: an answer test returned true for the input against something other than itself. A fault of the engine is possible: the build stops,
    unless an XML test expects the marks or the card names the answer in `accept-overmark`.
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
    """ans1 and ans2 are both 1 for the teacher; the tree p is satisfied when each of them is 0 or 1."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    prt = prt_xml('p', 'ans1*(ans1-1)*ans2*(ans2-1)', '0')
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


def test_accept_overmark_does_not_turn_an_as_authored_question_into_anything_else(tmp_path):
    record = backend_record(tmp_path, {}, 'x+1', 'ans1', 'ans1')
    assert [o['reason'] for o in record['tests']['overmark']['asAuthored']] == ['self-comparison'] * 2, record['tests'].get('overmark')


# ---- the shapes of the F05 sample: the question gives the marks as it is written (STACK gives them too) ----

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
    assert any('gives full marks to a trivial answer, as STACK does' in w and 'ans2' in w for w in record['warnings']), record['warnings']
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
    assert 'overmark-answertest' in record['error'] and 'of node 0 of q' in record['error'], record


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
