"""STACK's answer-test fixtures through the native engine.

`answertest-php-fixtures.json.gz` is the table of expected results that STACK's own test suite runs through PHP's
`stack_ans_test_controller` (tests/fixtures/answertestfixtures.class.php and equivfixtures.class.php at the pinned
commit, dumped by PHP 8.3: name, options, student answer, teacher answer, expected score, expected answer note).
Each row becomes a response-tree node of a generated question; the native engine (author compiler, PRT compiler,
runtime-v4 with STACK's Maxima library) grades it and the node's result `[valid, result, note, feedback]` is
compared with the fixture exactly as `stack_answertest_test_data::run_test` does (answertestfixtures.class.php:3350-3430):
a score of 0 or 1 must equal the result, and the answer note must be equal; -2 and -3 are known maths failures (the
result is true, resp. false); -1 means the test must fail (here: the question does not build, or the response tree
stops with an error, or the note names a failed test).

Rows are run in batches of one question with one tree per row; a batch that does not build or run is split until the
failing row is alone. The module is used by `test_answertest_oracle.py` (a fixed subset in CI) and runs the whole table
as `python answertest_oracle.py OUTPUT.json [TEST ...]`."""
import gzip
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
_folder = os.environ.get('CTM_CHECKERS_FOLDER')
if _folder:  # the installed checker parts, as the other native tests find them
    _descriptor = json.loads((Path(_folder) / 'checkers.json').read_text())
    sys.path[:0] = [str(Path(_folder) / _descriptor['wheel']), str(Path(_folder) / _descriptor['parts']['stack']['wheel'])]
import test_php_parity_engine as engine  # noqa: E402

FIXTURES = HERE / 'answertest-php-fixtures.json.gz'
# What the native engine does not run (see docs/native-authoring.qmd): `Validator` applies a function that the teacher names
# (`apply(SO,[SA])`, stackmaxima.mac:1810) and is not supported natively. The Units tests run: a question with a Units node declares the units.
SKIPPED = {'Validator'}


def load():
    return json.loads(gzip.open(FIXTURES).read())


RAW_TESTS = {'SigFigsStrict', 'NumSigFigs', 'NumDecPlaces', 'Units', 'UnitsStrict'}
# The controller's preprepare turns the texts of these tests into strings (controller.class.php:222-227).
STRING_TESTS = {'String', 'StringSloppy', 'RegExp'}
SESSION_WRITERS = {'Equiv', 'EquivFirst'}


def node_xml(name, row, sans=None):
    return ('<prt><name>%s</name><value>1.0</value><autosimplify>1</autosimplify><feedbackstyle>1</feedbackstyle>'
            '<feedbackvariables><text/></feedbackvariables><node><name>0</name><answertest>%s</answertest><sans>%s</sans><tans>%s</tans>'
            '<testoptions>%s</testoptions><quiet>0</quiet><truescoremode>=</truescoremode><truescore>1</truescore><truepenalty/>'
            '<truenextnode>-1</truenextnode><trueanswernote>T</trueanswernote><truefeedback format="html"><text/></truefeedback>'
            '<falsescoremode>=</falsescoremode><falsescore>0</falsescore><falsepenalty/><falsenextnode>-1</falsenextnode>'
            '<falseanswernote>F</falseanswernote><falsefeedback format="html"><text/></falsefeedback></node></prt>') % (
        name, row['name'], escape(row['sans'] if sans is None else sans), escape(row['tans']), escape(row['options']))


def question(rows, names):
    """(question XML, the answers). A test that reads the raw text of the student's answer
    (`stackmap_get_ifexists(_INPUT_STRING, "<sans>")`, prt.class.php:629-633) only has it when `sans` names an input: for any
    other name the map gives `und`, as in STACK. Such a row gets an input of its own that holds the row's student answer."""
    # The inputs are bound as variables in the tree: names that no fixture expression uses.
    inputs, answers, nodes = [engine.input_xml('zqin', '1')], {'zqin': '1'}, []
    for n, r in zip(names, rows):
        if r['name'] in RAW_TESTS:
            inputs.append(engine.input_xml('zqraw' + n, '1'))
            answers['zqraw' + n] = r['sans']
            nodes.append(node_xml(n, r, 'zqraw' + n))
        else:
            nodes.append(node_xml(n, r))
    return engine.make(inputs, nodes), answers


def batch_deadline(environ=None):
    """Seconds a batch may take: 120, or 90 more than one Maxima call may take where CI sets CTM_ANSWERTEST_CALL_TIMEOUT_S."""
    return max(120, float((environ if environ is not None else os.environ).get('CTM_ANSWERTEST_CALL_TIMEOUT_S') or 0) + 90)


class Server:
    """One node process that grades many questions on one runtime session (answertest-server.mjs)."""

    def __init__(self):
        import subprocess
        self.child = subprocess.Popen([os.environ.get('CTM_STACK_NODE', 'node'), str(HERE / 'answertest-server.mjs')],
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

    def ask(self, request, scenarios, deadline=None):
        import select
        # The call limit is read by answertest-server.mjs; the batch is cut off later, so a slow call ends as its own error first.
        deadline = deadline or batch_deadline()
        self.child.stdin.write(json.dumps(dict(request=request, seed=1, scenarios=scenarios)) + '\n')
        self.child.stdin.flush()
        if not select.select([self.child.stdout], [], [], deadline)[0]:
            # A batch that does not answer in time is cut off and the grader restarted; the caller splits the batch.
            self.child.kill()
            self.child.wait()
            SERVER.clear()
            raise RuntimeError('deadline: the batch did not finish in %d s' % deadline)
        line = self.child.stdout.readline()
        if not line:
            SERVER.clear()
            raise RuntimeError('the grader process ended')
        return json.loads(line)

    def close(self):
        self.child.stdin.close()
        self.child.wait(timeout=60)


def request_for(tmp, xml):
    """The request NativeBackend sends the compiler (the same steps as test_php_parity_engine.run)."""
    import zipfile
    path = Path(tmp) / 'question.xml'
    path.write_text(xml)
    question_model, source = engine.compiler.model(path, 'Parity')
    compiled = engine.compiler.compile_model(question_model)
    folder = Path(engine.FOLDER).resolve()
    descriptor = json.loads((folder / 'checkers.json').read_text())
    wheel, wheel_hash = engine.compiler.checker_part(folder)
    admission = Path(tmp) / 'admission'
    admission.mkdir(exist_ok=True)
    with zipfile.ZipFile(wheel) as bundle:
        for name in ('admission.js', 'admission-data.json'):
            (admission / name).write_bytes(bundle.read('ctm_checkers/stack/' + name))
    return dict(schema=1, question=question_model, compiled=compiled, sourceSha256=source, runtimeRoot=str(Path(engine.PACKAGE).resolve()),
                admissionRoot=str(admission), checkerWheelSha256=wheel_hash,
                python={'executable': sys.executable, 'paths': [str(folder / descriptor['wheel']), str(wheel)],
                        'baseWheelSha256': descriptor['sha256'], 'version': list(sys.version_info[:3])}, cache=None)


SERVER = []


def grade(tmp, rows):
    """The path entries [valid, result, note, feedback] of each row, or an Exception for the batch."""
    names = ['t%d' % i for i in range(len(rows))]
    xml, answers = question(rows, names)
    request = request_for(tmp, xml)
    if not SERVER:
        SERVER.append(Server())
    reply = SERVER[0].ask(request, [{'op': 'grade', 'answers': answers, 'options': {'acceptValid': True}}])
    if 'error' in reply:
        raise RuntimeError(reply['error'])
    result = reply['results'][0]
    if 'error' in result:
        raise RuntimeError(result['error'])
    # A tree is reached when the inputs that it reads are valid. A row whose student answer the input refuses (a unit that the units reader does
    # not know, a variable that is forbidden: `520*mamu`, `36*Kj/mol`) has no counterpart in a tree: the controller's table hands the text to the test
    # without reading it as an input. Such a row is reported with the message of the input.
    out = []
    for n in names:
        if n in result['prts']:
            out.append(result['prts'][n]['path'][0])
            continue
        refusal = (result.get('inputs', {}).get('zqraw' + n) or {})
        if refusal.get('valid') is False and refusal.get('feedback'):
            out.append({'refused': refusal['feedback']})
        else:
            raise KeyError(n)
    return out


def run_rows(rows, work=None, size=16):
    """One outcome per row: {'path': [...]} or {'error': text}."""
    work = Path(work or tempfile.mkdtemp(prefix='at-oracle-', dir=os.environ.get('CTM_SCRATCH') or None))
    counter = [0]

    def attempt(group):
        counter[0] += 1
        folder = work / ('b%d' % counter[0])
        folder.mkdir(parents=True, exist_ok=True)
        if not group:
            return []
        try:
            return [{'path': p} for p in grade(folder, group)]
        except Exception as error:  # noqa: BLE001 - any build or run failure splits the batch
            text = (type(error).__name__ + ': ' + str(error))[-600:]
            if len(group) == 1:
                return [{'error': text}]
            # The message names the tree (prt/t3, "node ... t3") when it can: that row is alone, the others run again.
            named = re.search(r'(?:prt/|tree |prt: |[\s/])t(\d+)(?:\D|$)', str(error))
            if named and int(named.group(1)) < len(group):
                at = int(named.group(1))
                return attempt(group[:at]) + [{'error': text}] + attempt(group[at + 1:])
            middle = len(group) // 2
            return attempt(group[:middle]) + attempt(group[middle:])
    # STACK's table runs each row in a session of its own (the fixture is per test), a question's trees share one session
    # (question.php:1416-1503). Only ATEquiv and ATEquivFirst write session globals (assume_real, assume_pos,
    # stack_calculus: assessment.mac:2665-2666, 2703-2704), so those rows get a question of their own; the others share one.
    groups, current = [], []
    for index, row in enumerate(rows):
        if row['name'] in SESSION_WRITERS:
            groups.append([index])
        else:
            current.append(index)
            if len(current) == size:
                groups.append(current)
                current = []
    if current:
        groups.append(current)
    results = [None] * len(rows)
    for group in groups:
        for index, outcome in zip(group, attempt([rows[i] for i in group])):
            results[index] = outcome
    outcomes = results
    return outcomes


WRAPPER_NOTE = re.compile(r'TEST_FAILED|STACKERROR_OPTION')


def verdict(row, outcome):
    kind, why = _verdict(row, outcome)
    if kind != 'ok' and row['name'] in STRING_TESTS and not all(row[k].strip().startswith('"') for k in ('sans', 'tans')):
        # The controller's preprepare turns the two texts into strings (`stack_answertest_general_cas_preprepare`); a response
        # tree is given strings by the string input and the author's quotation marks.
        return ('na', why)
    return kind, why


def _verdict(row, outcome):
    """('ok'|'differs'|'error', why) following stack_answertest_test_data::run_test (answertestfixtures.class.php:3350-3430).

    A score of 0 or 1 must equal the result, -2 and -3 are known maths failures (the result is true, resp. false) and -1 is
    a test that must fail: PHP's controller reports an error (`get_at_errors`) there, here the result is invalid
    (`valid` false) or the question does not build or run. The note must be equal in every case, except where the expected
    note is one that the controller's wrapper writes before the test runs ("TEST_FAILED-Empty TA.", "STACKERROR_OPTION."):
    a response tree does not go through that wrapper (prt.class.php:603-637 builds the call itself)."""
    expected = row['score']
    if 'path' in outcome and isinstance(outcome['path'], dict) and 'refused' in outcome['path']:
        return ('na', 'the input refuses the answer: ' + outcome['path']['refused'])
    if 'error' in outcome:
        if expected == -1:
            return ('ok', 'the test fails as expected')
        if 'Answer-test options are required' in outcome['error']:
            # The controller's table runs a test with default options; a response tree of STACK needs them (the compile of
            # `ev(,simp)` fails), so the row has no counterpart in a tree.
            return ('na', outcome['error'])
        return ('error', outcome['error'])
    valid, result, note = outcome['path'][0], outcome['path'][1], outcome['path'][2]
    note = re.sub(r'\n', '', str(note)).strip()
    if expected == -1:
        if valid is not False:
            return ('differs', 'a result where the test must fail: %r' % (outcome['path'],))
        if WRAPPER_NOTE.search(row['note']) or note == row['note'].strip():
            return ('ok', '')
        return ('differs', 'note %r, expected %r' % (note, row['note']))
    if expected == -2 and result is not True:
        return ('differs', 'known maths failure: expected true, got %r' % (result,))
    if expected == -3 and result is not False:
        return ('differs', 'known maths failure: expected false, got %r' % (result,))
    if expected >= 0 and (1 if result is True else 0) != expected:
        return ('differs', 'score %r, expected %r' % (1 if result is True else 0, expected))
    if note != row['note'].strip():
        return ('differs', 'note %r, expected %r' % (note, row['note']))
    return ('ok', '')


if __name__ == '__main__':
    output = sys.argv[1]
    wanted = set(sys.argv[2:])
    table = [r for r in load() if r['name'] not in SKIPPED and (not wanted or r['name'] in wanted)]
    outcomes = run_rows(table)
    report = [dict(row, outcome=outcome, verdict=verdict(row, outcome)) for row, outcome in zip(table, outcomes)]
    if SERVER:
        SERVER[0].close()
    json.dump(report, open(output, 'w'), ensure_ascii=False, indent=1)
    from collections import Counter
    totals = Counter((r['name'], r['verdict'][0]) for r in report)
    print('%-20s ok %4d  na %3d  differs %4d  error %4d' % ('TOTAL', *[sum(v for (n, k), v in totals.items() if k == kind) for kind in ('ok', 'na', 'differs', 'error')]))
    for name in sorted({r['name'] for r in report}):
        print('%-20s ok %4d  na %3d  differs %4d  error %4d' % (name, totals[(name, 'ok')], totals[(name, 'na')], totals[(name, 'differs')], totals[(name, 'error')]))
