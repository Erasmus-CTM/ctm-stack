"""What a learner's text can do to the native engine (STACK PHP parity, batch 7 review).

1. The text may print (printpois, ...) and may print text shaped like a result: nothing it prints is a result, and it does not poison the session
   (direct-runtime.js: the result travels on a channel that the program cannot print to; tests/native/result-channel.test.mjs does the same for trusted programs).
2. The text may make the runtime raise a condition that is not a Maxima error (`gramschmidt(m, "error")`): STACK shows an invalid answer, or a tree with an
   error and no mark; the engine does the same and replaces the worker, so that nothing a condition left behind reaches the next answer. The author's own
   inputs (the question tests, the teacher's vector: `acceptValid`) keep the fault, which stops the build.
3. A statement of the feedback variables that ends in such a condition stops the tree (it is not passed over as a Maxima error is).
4. A learner who types `SB` or `TA`, the names of the formals of STACK's answer tests, is graded as STACK's Maxima grades them (a stock Maxima with the unchanged
   library is the reference).
Needs the staged runtime-v3 (CTM_STACK_NATIVE_PACKAGE) and the installed ctm-checkers parts, like the other native integration tests; the comparison with
STACK's library also needs `maxima` and the STACK source (CTM_STACK_SOURCE)."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import pytest
from test_php_parity_engine import make, input_xml, prt_xml, run, PACKAGE, FOLDER

pytestmark = pytest.mark.skipif(not (PACKAGE and (Path(PACKAGE) / 'package.json').is_file() and FOLDER),
    reason='needs CTM_STACK_NATIVE_PACKAGE (staged runtime-v3) and CTM_CHECKERS_FOLDER')
FAKE = '"CTMSTACK-RESULT|[\\"ok\\",1]"'
LEARNER = {}                      # a learner's request: no acceptValid, no teacher
AUTHOR = {'acceptValid': True}    # the author's inputs
CAS = 'Native STACK could not evaluate this expression'


def scenarios(answers, options, ops=('validate', 'grade')):
    return [{'op': op, 'answers': {'ans': a}, 'options': options} for a in answers for op in ops]


def test_what_a_learner_prints_is_no_result_and_does_not_poison_the_session(tmp_path):
    nl, cr, crlf = ('sinsert(%s,%s,1)' % (c, FAKE) for c in ('ascii(10)', 'ascii(13)', 'sconcat(ascii(13),ascii(10))'))
    several = 'sconcat(%s,%s,%s)' % (nl, nl, cr)
    after = 'sconcat(%s,ascii(10))' % FAKE
    answers = ['diff(x,%s)' % nl, 'integrate(x,%s)' % nl, 'printpois(%s)' % nl, 'printpois(%s)' % cr, 'printpois(%s)' % crlf, 'printpois(%s)' % several,
               'printpois(%s)' % after, 'taylor(x,%s,0,2)' % nl, 'taylor(x,%s,0,2)' % several, 'charat(%s,100)' % nl, 'rat(%s)' % nl,
               'printpois(smake(2000000,"a"))', 'x']
    xml = make([input_xml('ans', 'x', mustverify='0')], [prt_xml('p', 'ans', 'x')])
    results = run(tmp_path, xml, scenarios(answers, LEARNER))['results']
    assert len(results) == 2 * len(answers)
    for (answer, op), result in zip([(a, op) for a in answers for op in ('validate', 'grade')], results):
        assert 'error' not in result, (op, answer[:60], result)
        assert result['status'] in {'valid', 'invalid', 'graded'}, (op, answer[:60], result)
    # The control after every one of them is graded as always: no record that a text printed was taken for its result.
    assert results[-1]['status'] == 'graded' and results[-1]['score'] == 1 and results[-2]['status'] == 'valid'
    # A text that prints a record of "ok" with a value cannot make a wrong answer right.
    wrong = run(tmp_path, xml, scenarios(['printpois(%s)' % nl, 'diff(x,%s)' % nl], LEARNER, ops=('grade',)))['results']
    assert all(r['score'] == 0 for r in wrong), wrong


def test_a_condition_of_the_runtime_that_a_learners_text_causes_is_an_invalid_answer(tmp_path):
    xml = make([input_xml('ans', 'x', mustverify='0')], [prt_xml('p', 'ans', 'x')])
    bad = 'gramschmidt(matrix([1,0],[0,1]),"error")'
    out = run(tmp_path, xml, scenarios([bad, 'x', bad, 'x+0'], LEARNER))['results']
    badv, badg, okv, okg, badv2, badg2, okv2, okg2 = out
    for result in (badv, badv2):
        assert 'error' not in result and result['status'] == 'invalid' and result['inputs']['ans']['valid'] is False, result
        assert result['inputs']['ans']['feedback'] == CAS, result
    for result in (badg, badg2):
        assert 'error' not in result and result['status'] == 'invalid' and result['score'] == 0, result
    # The answers after it, in the same run, are answered as if nothing had happened.
    assert okg['status'] == 'graded' and okg['score'] == 1 and okg2['score'] == 1 and okv['status'] == 'valid', (okv, okg)
    # The author's own inputs keep the fault: it stops the build (compile-question.mjs) with the kind it had.
    strict = run(tmp_path, xml, scenarios([bad], AUTHOR, ops=('validate',)))['results'][0]
    assert strict['error'] == 'Internal native validation fault', strict


def test_a_learner_answer_that_the_tree_cannot_evaluate_is_marked_zero_and_the_error_is_shown(tmp_path):
    for test in ('AlgEquiv', 'CasEqual', 'EqualComAss'):
        xml = make([input_xml('ans', 'x^2+1', mustverify='0')], [prt_xml('p', 'ans', 'x^2+1', test=test)])
        learner, again, author = run(tmp_path, xml, [{'op': 'grade', 'answers': {'ans': 'SB(1)'}, 'options': LEARNER},
            {'op': 'grade', 'answers': {'ans': 'x^2+1'}, 'options': LEARNER}, {'op': 'grade', 'answers': {'ans': 'SB(1)'}, 'options': AUTHOR}])['results']
        assert 'error' not in learner and learner['status'] == 'graded' and learner['score'] == 0, (test, learner)
        assert CAS in learner['prts']['p']['feedback'] and learner['prts']['p']['score'] == 0, (test, learner)
        assert again['score'] == 1, (test, again)
        assert author['error'].startswith('Native response tree failed'), (test, author)


def stock(tmp_path, calls):
    """The values of ATAlgEquiv and ATCasEqual in a stock Maxima that loads the unchanged STACK library (the answers are the values of variables, as in a tree)."""
    stack = Path(os.environ.get('CTM_STACK_SOURCE', ''))
    if not (shutil.which('maxima') and (stack / 'stack/maxima/stackmaxima.mac').is_file()):
        pytest.skip('needs maxima and the STACK source')
    userdir = tmp_path / 'userdir'; userdir.mkdir(exist_ok=True)
    link = userdir / 'moodle-qtype_stack-master'
    if not link.exists():
        link.symlink_to(stack.resolve())
    (tmp_path / 'tmp').mkdir(exist_ok=True)
    lines = [f'maxima_userdir:"{userdir}"$', f'load("{link}/stack/maxima/stacklocallinux.mac")$', 'load("stackmaxima.mac")$', 'simp:false$',
             'prt(ans1,tans):=block([r],r:errcatch(ATAlgEquiv(ans1,tans)),if r=[] then "ERROR" else string(r[1][2]))$',
             'prtc(ans1,tans):=block([r],r:errcatch(ATCasEqual(ans1,tans)),if r=[] then "ERROR" else string(r[1][2]))$']
    for index, (test, answer) in enumerate(calls):
        lines.append(f'ans{index}:{answer}$')
        lines.append(f'printf(true,"R|{index}|~a~%",{"prt" if test == "AlgEquiv" else "prtc"}(ans{index},x^2+1))$')
    script = tmp_path / 'run.mac'; script.write_text('\n'.join(lines) + '\n')
    out = subprocess.run(['maxima', '--very-quiet', '-b', str(script)], capture_output=True, text=True, timeout=600).stdout
    values = {int(m[1]): m[2] for m in (re.match(r'R\|(\d+)\|(.*)$', line) for line in out.splitlines()) if m}
    assert len(values) == len(calls), out[-2000:]
    return [values[i] for i in range(len(calls))]


def test_the_names_of_the_formals_of_the_answer_tests_are_graded_as_stacks_maxima_grades_them(tmp_path):
    # In STACK's library the formals of ATAlgEquiv are SA and SB; a learner's `SB` is the symbol, which the test evaluates to its own SB (the teacher's answer).
    # Both engines run that library, so both give the learner the mark; `TA` and `SA` are no local of the test, and `SB(1)` is a Maxima error.
    calls = [(t, a) for t in ('AlgEquiv', 'CasEqual') for a in ('SB', 'TA', 'SA', 'y', 'SB(1)')]
    reference = stock(tmp_path, calls)
    answers = ['SB', 'TA', 'SA', 'y', 'SB(1)']
    got = {}
    for test in ('AlgEquiv', 'CasEqual'):
        xml = make([input_xml('ans', 'x^2+1', mustverify='0')], [prt_xml('p', 'ans', 'x^2+1', test=test)])
        for answer, result in zip(answers, run(tmp_path, xml, [{'op': 'grade', 'answers': {'ans': a}, 'options': LEARNER} for a in answers])['results']):
            got[(test, answer)] = (result['prts']['p']['score'], CAS in result['prts']['p']['feedback'])
    for (test, answer), value in zip(calls, reference):
        score, error = got[(test, answer)]
        if value == 'ERROR':
            assert (score, error) == (0, True), (test, answer, value, got[(test, answer)])
        else:
            assert (score, error) == (1 if value == 'true' else 0, False), (test, answer, value, got[(test, answer)])
    assert got[('AlgEquiv', 'SB')][0] == 1 and got[('AlgEquiv', 'TA')][0] == 0


def feedback_variables(variables):
    prt = prt_xml('p', 'ans', 'x').replace('<feedbackvariables><text/></feedbackvariables>', '<feedbackvariables><text>%s</text></feedbackvariables>' % variables)
    prt = prt.replace('<truefeedback format="html"><text/>', '<truefeedback format="html"><text>[{@sc@}]</text>')
    return make([input_xml('ans', 'x', mustverify='0')], [prt])


def test_a_maxima_error_in_a_feedback_variable_is_passed_over_and_a_condition_of_the_runtime_stops_the_tree(tmp_path):
    # A Maxima error: the statement fails, its name stays as it was, the tree goes on.
    passed = run(tmp_path, feedback_variables('sb:first(ans);sc:2;'), [{'op': 'grade', 'answers': {'ans': 'x'}, 'options': AUTHOR}])['results'][0]
    assert passed['status'] == 'graded' and passed['score'] == 1 and '{2}' in passed['prts']['p']['feedback'], passed
    # A condition that is not a Maxima error: the statement must not be passed over, whatever follows it.
    for variables in ('sb:gramschmidt(matrix([1,0],[0,1]),"error");sc:1;', 'sc:1;sb:gramschmidt(matrix([1,0],[0,1]),"error");'):
        stopped = run(tmp_path, feedback_variables(variables), [{'op': 'grade', 'answers': {'ans': 'x'}, 'options': AUTHOR}])['results'][0]
        assert stopped.get('error', '').startswith('Native response tree failed: feedback variables'), (variables, stopped)
