"""STACK PHP parity (batch 3): answer tests and the penalty of a branch.

PHP references (commit 3338304): stack/answertest/controller.class.php (the table of answer tests and their option,
simplification and raw-argument rules, :38-130), stack/prt.class.php:603-637 (the call built for a node), :641-648 (the
protected option names), :705-730 and :803-830 (the penalty of a branch), stack/prt.evaluatable.class.php:158-164 (the
PRT's penalty). The PHP side runs the unmodified classes of the pinned STACK (tests/native/oracle/answertests.php, no
CAS); the native side is the real frontend and, where it grades, runtime-v3 with STACK's Maxima library. The fixtures of
STACK's own answer-test suite (tests/fixtures/answertestfixtures.class.php) are graded by the native engine in
`test_the_answer_test_fixtures_of_stack_...`."""
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import pytest

ROOT = Path(__file__).resolve().parents[2]
NATIVE = ROOT / '_extensions/ctm-stack/native'
HERE = Path(__file__).resolve().parent
PACKAGE = os.environ.get('CTM_STACK_NATIVE_PACKAGE')
FOLDER = os.environ.get('CTM_CHECKERS_FOLDER')
STACK = Path(os.environ.get('CTM_STACK_SOURCE', ROOT / '.cache/stack'))
# Nothing here skips on a missing tool in CI: the workflow checks that no test was skipped. A developer without PHP or the
# staged runtime sees the skips.
needs_php = pytest.mark.skipif(not (STACK / 'stack/answertest/controller.class.php').is_file(), reason='needs the STACK source (CTM_STACK_SOURCE)')
needs_runtime = pytest.mark.skipif(not (PACKAGE and (Path(PACKAGE) / 'package.json').is_file() and FOLDER),
                                   reason='needs CTM_STACK_NATIVE_PACKAGE (staged runtime-v3) and CTM_CHECKERS_FOLDER')
if FOLDER:
    _descriptor = json.loads((Path(FOLDER) / 'checkers.json').read_text())
    sys.path[:0] = [str(Path(FOLDER) / _descriptor['wheel']), str(Path(FOLDER) / _descriptor['parts']['stack']['wheel'])]
spec = importlib.util.spec_from_file_location('native_batch3_compiler', NATIVE / 'compiler.py')
compiler = importlib.util.module_from_spec(spec)
spec.loader.exec_module(compiler)
DATA = json.loads((NATIVE / 'compiler-data.json').read_text())['answerTests']


def php(tmp_path, script, payload):
    """Run a script of tests/native/oracle in PHP as run-adversarial.py does: STACK's API emulation, no database."""
    config = (STACK / 'api/config_sample.txt').read_text()
    for name, value in {'dirroot': str(STACK / 'api'), 'dataroot': str(tmp_path / 'data')}.items():
        config = re.sub(r'\$CFG->' + name + r'\s*=.*?;', lambda match: '$CFG->' + name + ' = ' + json.dumps(value) + ';', config)
    (tmp_path / 'config.php').write_text(config)
    (tmp_path / 'run').mkdir(exist_ok=True)
    out = subprocess.run(['php', str(HERE / 'oracle' / script), str(STACK)], input=json.dumps(payload), capture_output=True, text=True,
                         cwd=tmp_path / 'run', timeout=120)
    assert out.returncode == 0, out.stderr[-3000:]
    return json.loads(out.stdout)


def node_xml(test, sans, tans, options, *, true_penalty='', false_penalty=''):
    return ('<prt><name>p</name><value>1.0</value><autosimplify>1</autosimplify><feedbackstyle>1</feedbackstyle>'
            '<feedbackvariables><text/></feedbackvariables><node><name>0</name><answertest>%s</answertest><sans>%s</sans><tans>%s</tans>'
            '<testoptions>%s</testoptions><quiet>0</quiet><truescoremode>=</truescoremode><truescore>1</truescore><truepenalty>%s</truepenalty>'
            '<truenextnode>-1</truenextnode><trueanswernote>p-T</trueanswernote><truefeedback format="html"><text/></truefeedback>'
            '<falsescoremode>=</falsescoremode><falsescore>0</falsescore><falsepenalty>%s</falsepenalty><falsenextnode>-1</falsenextnode>'
            '<falseanswernote>p-F</falseanswernote><falsefeedback format="html"><text/></falsefeedback></node></prt>') % (
        test, sans, tans, options, true_penalty, false_penalty)


def native_call(tmp_path, test, sans, tans, options):
    """(simp setting, text of the answer-test call) in the program the native compiler writes for a one-node tree."""
    sys.path.insert(0, str(HERE))
    import test_php_parity_engine as engine
    xml = engine.make([engine.input_xml('ans1', 'x^2')], [node_xml(test, sans, tans, options)])
    path = tmp_path / 'q.xml'
    path.write_text(xml)
    question, _ = compiler.model(path, 'Parity')
    program = compiler.compile_model(question)['prts']['p']['def']
    at = program.index('ctm_classified_errcatch(') + len('ctm_classified_errcatch(')
    depth, end = 1, at
    while depth:
        depth += {'(': 1, ')': -1}.get(program[end], 0)
        end += 1
    simp = re.search(r'simp:(true|false),ctm_caught:ctm_classified_errcatch\($', program[:at])
    return simp.group(1), program[at:end - 1]


CONTROLLER_TESTS = ['AlgEquiv', 'AlgEquivNouns', 'EqualComAss', 'EqualComAssRules', 'CasEqual', 'SameType', 'SubstEquiv', 'SysEquiv',
                    'Sets', 'Expanded', 'FacForm', 'SingleFrac', 'PartFrac', 'CompSquare', 'PropLogic', 'Equiv', 'EquivFirst', 'GT',
                    'GTE', 'SigFigsStrict', 'NumAbsolute', 'NumRelative', 'NumSigFigs', 'NumDecPlaces', 'NumDecPlacesWrong', 'Units',
                    'UnitsStrict', 'UnitsAbsolute', 'UnitsStrictAbsolute', 'UnitsRelative', 'UnitsStrictRelative', 'LowestTerms',
                    'Diff', 'Int', 'Antidiff', 'AddConst', 'String', 'StringSloppy', 'Levenshtein', 'SRegExp', 'Validator']

UNSUPPORTED = {'Validator'}


@needs_php
def test_the_option_simplification_and_raw_rules_of_every_test_are_those_of_the_php_controller(tmp_path):
    report = php(tmp_path, 'answertests.php', {'nodes': []})['tests']
    assert sorted(report) == sorted(CONTROLLER_TESTS)
    for name, rules in report.items():
        assert DATA[name] == {'options': rules['options'], 'simplify': rules['simplify'], 'raw': rules['raw']}, name


@needs_php
def test_the_call_of_a_node_is_the_call_php_builds(tmp_path):
    nodes = []
    for name in CONTROLLER_TESTS:
        if name in UNSUPPORTED:
            continue
        for options in ('', 'x', '3', '[x,2]', '0.05', 'x, assume_pos', 'assume_real'):
            nodes.append({'test': name, 'sans': 'ans1', 'tans': 'x^2', 'options': options})
        nodes.append({'test': name, 'sans': 'ans1', 'tans': '', 'options': 'x'})
    calls = php(tmp_path, 'answertests.php', {'nodes': nodes})['calls']
    checked = refused = 0
    for row in calls:
        needs = DATA[row['test']]['options']
        required = needs is True or needs == 'optional' and row['options'].strip() != ''
        try:
            simp, call = native_call(tmp_path, row['test'], row['sans'], row['tans'], row['options'])
        except Exception as error:  # noqa: BLE001
            # A build error stands for PHP's: the options are missing, or the call ev(<options>,simp) does not read
            # (STACK's own compile throws "Error in ... answertest parameters"), or an evaluation flag of our own refusals.
            assert required and (row['options'].strip() == '' or 'flag' in str(error)), (row, str(error)[-300:])
            if row['options'].strip() == '':
                assert 'ev(,simp)' in row['call']
            refused += 1
            continue
        php_call = re.sub(r'\s+', '', row['call'])
        # Every ev call is compiled with its payload wrapped: ev(x,simp) becomes ev(%_E(x),simp); the comparison strips the wrapper.
        native = re.sub(r'\s+', '', call).replace('%_C', '')
        while re.search(r'%_E\([^()]*\)', native):
            native = re.sub(r'%_E\(([^()]*)\)', r'\1', native)
        # A flag that is neither a known evaluation flag nor a variable of the question is checked when the call runs (ctm_bindcheck).
        native = re.sub(r'ctm_bindcheck\(([^()]*)\)', r'\1', native)
        assert native == php_call, row
        assert simp == ('true' if DATA[row['test']]['simplify'] else 'false'), row
        checked += 1
    # Fewer options stop the build than before batch 4: an unknown symbol is an inert flag of ev now (assume_pos, a variable), only a missing option or a flag this engine refuses stops it.
    assert checked > 200 and refused >= 10


@needs_php
def test_missing_options_stop_the_build_as_stack_does(tmp_path):
    for test in ('Diff', 'Int', 'Antidiff', 'AddConst', 'NumSigFigs', 'NumAbsolute', 'PartFrac', 'SigFigsStrict'):
        with pytest.raises(Exception, match='options are required'):
            native_call(tmp_path, test, 'ans1', 'x^2', '')
    # optional options (SubstEquiv, Equiv, EquivFirst) are left out when empty; tests that take none ignore what is written
    assert native_call(tmp_path, 'Equiv', 'ans1', 'x^2', '')[1] == 'ATEquiv(ans1,x^2)'
    assert native_call(tmp_path, 'AlgEquiv', 'ans1', 'x^2', '[y,NOCONST]')[1] == 'ATAlgEquiv(ans1,x^2)'
    assert native_call(tmp_path, 'Int', 'ans1', '', 'x')[1].replace('%_E(x)', 'x') == 'ATInt(ans1,"",ev(x,simp))'


def fixture_subset():
    """A fixed, spread subset of the PHP table: about every eighth row of each test the native engine runs, and the first
    rows that must fail."""
    sys.path.insert(0, str(HERE))
    import answertest_oracle as oracle
    rows, seen, failing = [], {}, {}
    for row in oracle.load():
        if row['name'] in oracle.SKIPPED:
            continue
        index = seen[row['name']] = seen.get(row['name'], -1) + 1
        if row['score'] == -1:
            failing[row['name']] = failing.get(row['name'], 0) + 1
            if failing[row['name']] <= 1:
                rows.append(row)
        elif index % 8 == 0:
            rows.append(row)
    return rows


@needs_runtime
def test_the_answer_test_fixtures_of_stack_grade_on_the_native_engine_as_php_graded_them(tmp_path):
    sys.path.insert(0, str(HERE))
    import answertest_oracle as oracle
    rows = fixture_subset()
    assert len(rows) > 250
    try:
        outcomes = oracle.run_rows(rows, tmp_path)
    finally:
        if oracle.SERVER:
            oracle.SERVER[0].close()
    refusals = {tuple(row) for row in json.loads((HERE / 'answertest-expected-refusals.json').read_text())}
    bad, ok = [], 0
    for row, outcome in zip(rows, outcomes):
        status, why = oracle.verdict(row, outcome)
        key = (row['name'], row['options'], row['sans'], row['tans'])
        # Only a refusal at build time that is listed (docs/native-authoring.qmd: the author-side subset) is not a difference;
        # a different refusal, a difference or an error fails.
        listed = (status == 'error' and why.startswith('ValueError') and key in refusals) or key in KNOWN_DIFFERENCES
        if status in ('ok', 'na'):
            ok += 1
        elif not listed:
            bad.append((row['name'], row['options'], row['sans'], row['tans'], row['score'], row['note'], why))
    assert not bad, json.dumps(bad[:20], indent=1)
    assert ok >= SUBSET_OK_FLOOR, 'rows that agree: %d' % ok


SUBSET_OK_FLOOR = 293   # rows of the CI subset (299) that agree with PHP or have no counterpart in a tree; the other 6 are listed refusals


# Rows of the PHP table on which the native engine differs from PHP, with the reason (see docs/native-authoring.qmd).
# (name, options, student answer, teacher answer) of a row.
KNOWN_DIFFERENCES = {
    # runtime-v3 returns "an incomplete result" for these noun integrals with infinite limits; a stock Maxima with the same
    # library answers at once (expected scores 0, 1 and -3).
    ('AlgEquiv', '', 'F(xi)', 'int(f(x)*%e^(-i*x*xi), x, -inf, inf)'),
    ('AlgEquiv', '', 'int(f(x)*%e^(-i*x*xi), x, -inf, inf)', 'int(f(x)*%e^(-i*x*xi), x, -inf, inf)'),
    ('AlgEquiv', '', 'int(f(t)*%e^(-i*t*xi), t, -inf, inf)', 'int(f(x)*%e^(-i*x*xi), x, -inf, inf)'),
    # UnitsAbsolute with units in the option. The fixture is the table of the answer-test controller (stack/answertest/controller.class.php), which gives
    # the test its option as it is written. A response tree of a question runs the test with simp:false and the option simplified: the call is
    # ATUnitsAbsolute(sans, tans, ev(<option>,simp)) (prt.class.php:622-625 and 659-661; controller::simp is false for the test), and the option, simplified by
    # ev(,simp), orders its units as (kN*ns)/(Hz*mm) while the teacher's answer keeps its written order, so the test answers ATUnits_SO_wrong_units (the
    # table expects ATUnits_compatible_units kg). The same call without the ev(,simp) gives the expected result. The native engine follows the response
    # tree, so the verdict of these two rows is the one that a question gets and the table's is not.
    ('UnitsAbsolute', '0.1*kN*ns/(mm*Hz)', '1.1*Mg/10^6', '1.2*kN*ns/(mm*Hz)'),
    ('UnitsAbsolute', '0.09*kN*ns/(mm*Hz)', '1.1*Mg/10^6', '1.2*kN*ns/(mm*Hz)'),
}


@needs_runtime
def test_a_branch_penalty_reaches_the_graded_result(tmp_path):
    sys.path.insert(0, str(HERE))
    import test_php_parity_engine as engine
    xml = engine.make([engine.input_xml('a', 'x+1')], [
        node_xml('AlgEquiv', 'a', 'x+1', '', true_penalty='0', false_penalty='0.3'),
        node_xml('AlgEquiv', 'a', 'x+1', '', false_penalty='0.6').replace('<name>p</name>', '<name>q</name>'),
        node_xml('AlgEquiv', 'a', 'x+1', '', false_penalty='1/4').replace('<name>p</name>', '<name>r</name>')],
        penalty='0.1')
    wrong = {'op': 'grade', 'answers': {'a': 'x+2'}, 'options': {'acceptValid': True}}
    right = {'op': 'grade', 'answers': {'a': '1+x'}, 'options': {'acceptValid': True}}
    out = engine.run(tmp_path, xml, [wrong, right])['results']
    prts = out[0]['prts']
    # the false branch's own penalty; an empty branch penalty is the question's; an expression is evaluated in the CAS
    assert prts['p']['penalty'] == 0.3 and prts['q']['penalty'] == 0.6 and prts['r']['penalty'] == 0.25
    # STACK's PRT penalty is 0 when the score is 1 (prt.evaluatable.class.php:201-215)
    assert all(p['penalty'] == 0 for p in out[1]['prts'].values())


@needs_runtime
def test_a_penalty_that_is_not_a_number_is_an_error_of_the_tree_and_an_empty_one_is_the_questions(tmp_path):
    sys.path.insert(0, str(HERE))
    import test_php_parity_engine as engine
    xml = engine.make([engine.input_xml('a', 'x+1')], [node_xml('AlgEquiv', 'a', 'x+1', '', false_penalty='zz+1')], penalty='0.2')
    wrong = {'op': 'grade', 'answers': {'a': 'x+2'}, 'options': {'acceptValid': True}}
    right = {'op': 'grade', 'answers': {'a': '1+x'}, 'options': {'acceptValid': True}}
    failed, fine = engine.run(tmp_path, xml, [wrong, right])['results']
    assert 'not a number' in failed['error']       # prt.evaluatable.class.php:158-164 (prtruntimepenalty)
    assert fine['prts']['p']['score'] == 1 and fine['prts']['p']['penalty'] == 0   # the branch not taken is not evaluated
    xml = engine.make([engine.input_xml('a', 'x+1')], [node_xml('AlgEquiv', 'a', 'x+1', '')], penalty='0.2')
    assert engine.run(tmp_path, xml, [wrong])['results'][0]['prts']['p']['penalty'] == 0.2


@needs_runtime
def test_a_global_set_by_one_tree_reaches_the_later_trees_of_the_same_grading_only(tmp_path):
    # STACK instantiates one CAS session for all trees of a question (question.php:1416-1503), and ATEquiv with the option
    # `assumereal` writes the global assume_real (assessment.mac:2665): the next tree sees it. A later grading starts again.
    sys.path.insert(0, str(HERE))
    import test_php_parity_engine as engine
    inputs = [engine.input_xml('a', '[x=1]'), engine.input_xml('b', '[x^3=1,x=1]')]
    p = node_xml('Equiv', 'a', '[x=1]', 'assume_real')
    q = node_xml('Equiv', 'b', '[x^3=1,x=1]', '').replace('<name>p</name>', '<name>q</name>')
    scenario = {'op': 'grade', 'answers': {'a': '[x=1]', 'b': '[x^3=1,x=1]'}, 'options': {'acceptValid': True}}
    first = engine.run(tmp_path, engine.make(inputs, [p, q]), [scenario, scenario])['results']
    for result in first:
        assert result['prts']['q']['score'] == 1 and 'ASSUMEREALVARS' in str(result['prts']['q']['answerNotes'])
    second = engine.run(tmp_path, engine.make(inputs, [q, p]), [scenario, scenario])['results']
    for result in second:
        assert 'ASSUMEREALVARS' not in str(result['prts']['q']['answerNotes'])


@needs_php
def test_a_penalty_with_a_non_ascii_digit_is_a_build_error_as_it_is_no_number_in_php(tmp_path):
    # PHP's is_numeric() reads ASCII digits only; text that is no number is a CAS expression (prt.class.php:705-730), and
    # the Arabic-Indic digit three is no expression either.
    import test_php_parity_engine as engine
    for text in ('٣', '٣.5', '1٣'):
        xml = engine.make([engine.input_xml('ans1', 'x^2')], [node_xml('AlgEquiv', 'ans1', 'x^2', '', true_penalty=text)])
        path = tmp_path / 'q.xml'
        path.write_text(xml)
        with pytest.raises(ValueError, match='truepenalty: unsupported Maxima syntax'):
            question, _ = compiler.model(path, 'Parity')
            compiler.compile_model(question)
