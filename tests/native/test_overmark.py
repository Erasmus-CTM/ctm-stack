"""The build's own check of a question (compile-question.mjs, QuestionCompiler.seed): a wrong answer that scores full marks is a fault.

Besides the teacher's answer, the build grades the answers 0 and 1 of every algebraic input. Such an answer that scores full marks, that is not algebraically the
teacher's answer and that no XML test of the question expects to score full marks, stops the build with the reason `overmark`. The record of a seed names the
evidence that the question's XML tests give: `xml-mixed` (some test expects less than full marks), `xml-full-only` (every test expects full marks) and
`self-check-only` (no test). Needs the staged runtime (CTM_STACK_NATIVE_PACKAGE) and CTM_CHECKERS_FOLDER, like test_php_parity_engine.py."""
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


def test_a_wrong_answer_with_full_marks_and_no_test_stops_the_build(tmp_path):
    result = seed(tmp_path, 'x+1', 'ans1', 'ans1')                    # a response tree that scores every answer full marks
    assert 'overmark' in result['error'] and 'the answer 0 to ans1' in result['error'] and 'self-check-only' in result['error'], result


def test_the_evidence_is_named_in_the_stop(tmp_path):
    only_full = seed(tmp_path / 'a', '1', 'ans1*(ans1-1)', '0', qtest(1, '1', '1'))
    assert 'overmark' in only_full['error'] and 'xml-full-only' in only_full['error'], only_full
    mixed = seed(tmp_path / 'b', '1', 'ans1*(ans1-1)', '0', qtest(1, '1', '1') + qtest(2, '2', '0'))
    assert 'overmark' in mixed['error'] and 'xml-mixed' in mixed['error'], mixed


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


def backend_record(tmp_path, options):
    """The record of seed 1 of a question that scores every answer full marks, built through NativeBackend with the options of a card; raises what the build raises."""
    sys.path.insert(0, str(ROOT / '_extensions/ctm-stack'))
    authoring = Path(os.environ.get('CTM_CHECKERS_SOURCE', ROOT / '_ctm-checkers-source')) / 'authoring'
    if authoring.is_dir():
        sys.path.insert(0, str(authoring))
    from ctm_stack_native import NativeBackend
    tmp_path.mkdir(parents=True, exist_ok=True)
    path = tmp_path / 'question.xml'
    path.write_text(make([input_xml('ans1', 'x+1')], [prt_xml('p', 'ans1', 'ans1')]))
    with NativeBackend(runtime_root=PACKAGE, checker_folder=FOLDER, project_root=str(tmp_path)) as backend:
        question = backend.load_question(path, 'Parity', options)
        backend.seed_record(question, 1)
        return next(iter(backend.records.values()))


def test_the_card_option_accept_overmark_turns_the_failure_into_a_warning(tmp_path):
    """A question that is a demonstration (it grades nothing) says so on its card: `#| accept-overmark: true`. The answers are still reported."""
    with pytest.raises(Exception, match='overmark'):
        backend_record(tmp_path / 'a', {})
    with pytest.raises(Exception, match='overmark'):
        backend_record(tmp_path / 'b', {'accept-overmark': 'false'})
    record = backend_record(tmp_path / 'c', {'accept-overmark': 'true'})
    assert any('scores full marks (accepted by the card option accept-overmark' in w for w in record['warnings']), record.get('warnings')
    assert record['tests']['evidence']['kind'] == 'self-check-only'
