"""The question option `complexno`: how a learner's and a teacher's `i` and `j` are read, against a stock Maxima that loads the unchanged STACK library.

The engine runs `make_complexJ(option)` of the library in its session, and reads the names as follows. Under `i` the name i is %i. Under `j` the name j is %i
and i is a plain variable. Under `symi` and `symj` the imaginary unit is written %i, and i and j are plain variables. The oracle of this test is a stock Maxima that
loads the library and runs the same call. The engine must read a learner's text, and write a teacher's answer and the test inputs, by the same rule: the answer R+i*w*L is not the model answer R+j*w*L when the
question's option is j, and the preview shows i. Needs `maxima` on PATH, STACK's source (CTM_STACK_SOURCE) and the staged runtime (CTM_STACK_NATIVE_PACKAGE)."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import pytest

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = os.environ.get('CTM_STACK_NATIVE_PACKAGE')
STACK = Path(os.environ.get('CTM_STACK_SOURCE', ROOT / '.cache/stack'))
FOLDER = os.environ.get('CTM_CHECKERS_FOLDER')
pytestmark = pytest.mark.skipif(not (shutil.which('maxima') and (STACK / 'stack/maxima/stackmaxima.mac').is_file() and FOLDER
    and PACKAGE and (Path(PACKAGE) / 'package.json').is_file()), reason='needs maxima, the STACK source, the staged runtime and CTM_CHECKERS_FOLDER')
sys.path.insert(0, str(ROOT / 'tests/native'))
from test_php_parity_engine import input_xml, prt_xml, make, run  # noqa: E402

OPTIONS = ['i', 'j', 'symi', 'symj']
# (the model answer, the learner's answers): what the learner types, and what the author wrote as the model answer.
CASES = [
    ('R+j*w*L', ['R+i*w*L', 'R+j*w*L', 'R+%i*w*L', 'R+w*L*j', 'R+i*w*L+j-j', 'R+%j*w*L']),
    ('i*R', ['j*R', 'i*R', '%i*R', 'R*i', 'i*R+j']),
    ('R+%i*w*L', ['R+i*w*L', 'R+j*w*L', 'R+%i*w*L']),
]


def stock(tmp_path, option, pairs):
    """For each (answer, model): the value of ATAlgEquiv and the TeX of the answer (simp:false), after make_complexJ(option) in a stock Maxima session."""
    userdir = tmp_path / 'userdir'; userdir.mkdir(exist_ok=True)
    link = userdir / 'moodle-qtype_stack-master'
    if not link.exists():
        link.symlink_to(STACK.resolve())
    (tmp_path / 'tmp').mkdir(exist_ok=True)
    lines = [f'maxima_userdir:"{userdir}"$', f'load("{link}/stack/maxima/stacklocallinux.mac")$', 'load("stackmaxima.mac")$', f'make_complexJ("{option}")$', 'make_multsgn("dot")$']
    for index, (answer, model) in enumerate(pairs):
        lines.append(f'printf(true,"R|{index}|~a|~a~%",string(second(ATAlgEquiv({answer},{model}))),block([simp:false,r],r:errcatch(tex1({answer})),if r=[] then "ERROR" else first(r)))$')
    script = tmp_path / 'run.mac'; script.write_text('\n'.join(lines) + '\n')
    out = subprocess.run(['maxima', '--very-quiet', '-b', str(script)], capture_output=True, text=True, timeout=600).stdout
    values = {int(m[1]): (m[2], re.sub(r'\s+', '', m[3])) for m in (re.match(r'R\|(\d+)\|([^|]*)\|(.*)$', line) for line in out.splitlines()) if m}
    assert len(values) == len(pairs), out[-2000:]
    return [values[i] for i in range(len(pairs))]


def engine(tmp_path, option, model, answers):
    xml = make([input_xml('ans1', model)], [prt_xml('p', 'ans1', model)], options='<complexno>%s</complexno>' % option)
    scenarios = [step for answer in answers for step in ({'op': 'validate', 'answers': {'ans1': answer}}, {'op': 'grade', 'answers': {'ans1': answer}, 'options': {'acceptValid': True}})]
    results = run(tmp_path, xml, scenarios)['results']
    return [(results[2 * k]['inputs']['ans1'], results[2 * k + 1]) for k in range(len(answers))]


@pytest.mark.parametrize('option', OPTIONS)
def test_the_marks_and_the_preview_follow_the_option_as_stock_maxima_does(tmp_path, option):
    for index, (model, answers) in enumerate(CASES):
        ours = engine(tmp_path / ('e%d' % index), option, model, answers) if (tmp_path / ('e%d' % index)).mkdir() is None else None
        pairs = [(answer, model) for answer in answers]
        (tmp_path / ('s%d' % index)).mkdir()
        reference = stock(tmp_path / ('s%d' % index), option, pairs)
        for answer, (validation, graded), (equal, tex) in zip(answers, ours, reference):
            context = (option, model, answer, validation, graded.get('score'), equal, tex)
            assert validation['valid'] is True, context
            assert graded['score'] == (1 if equal == 'true' else 0), context
            assert re.sub(r'\s+', '', validation['latex']) == tex, context


def test_with_complexno_j_an_answer_with_i_scores_0_and_its_preview_shows_i(tmp_path):
    """complexno j: the answer R+i*w*L against the model answer R+j*w*L scores 0 and the preview shows i; j*R against i*R scores 0."""
    plain, = engine(tmp_path / 'a', 'j', 'R+j*w*L', ['R+i*w*L']) if (tmp_path / 'a').mkdir() is None else None
    assert plain[1]['score'] == 0 and plain[0]['latex'].replace(' ', '') == 'R+i\\cdotw\\cdotL', plain
    assert 'i' in plain[0]['lvars'] and 'mathrm' not in plain[0]['latex']
    unit, = engine(tmp_path / 'b', 'j', 'R+j*w*L', ['R+j*w*L']) if (tmp_path / 'b').mkdir() is None else None
    assert unit[1]['score'] == 1 and '\\mathrm{j}' in unit[0]['latex'], unit
    product, = engine(tmp_path / 'c', 'j', 'i*R', ['j*R']) if (tmp_path / 'c').mkdir() is None else None
    assert product[1]['score'] == 0, product


def test_the_default_option_reads_i_as_the_unit_as_before(tmp_path):
    for option in ('i',):
        (tmp_path / option).mkdir()
        same, other = engine(tmp_path / option, option, 'R+i*w*L', ['R+i*w*L', 'R+j*w*L'])
        assert same[1]['score'] == 1 and '\\mathrm{i}' in same[0]['latex'], same
        assert other[1]['score'] == 0 and 'j' in other[0]['latex'] and 'mathrm' not in other[0]['latex'], other


@pytest.mark.parametrize('option, model, unit', [('j', 'R+j*w*L', 'j'), ('symi', 'R+%i*w*L', '%i'), ('symj', 'R+%i*w*L', '%i'), ('i', 'R+i*w*L', 'i')])
def test_the_inputs_of_the_question_tests_are_read_with_the_option(tmp_path, option, model, unit):
    """A test input is a value of Maxima (j is %i under the option j) that the engine writes as a learner would write it; i is the unit only under i."""
    def qtest(number, answer, score, note):
        return ('<qtest><testcase>%d</testcase><testinput><name>ans1</name><value>%s</value></testinput><expected><name>p</name>'
                '<expectedscore>%s</expectedscore><expectedpenalty>%s</expectedpenalty><expectedanswernote>%s</expectedanswernote></expected></qtest>'
                % (number, answer, score, '0' if score == '1' else '', note))
    other = 'R+j*w*L' if option == 'i' else 'R+i*w*L'
    xml = make([input_xml('ans1', model)], [prt_xml('p', 'ans1', model)], options='<complexno>%s</complexno>' % option,
               qtests=qtest(1, model, '1', 'p-T') + qtest(2, other, '0', 'p-F'))
    result = run(tmp_path, xml, [{'op': 'tests'}])['results'][0]
    assert result['passed'] is True, result
    assert [r['actual']['prts']['p']['score'] for r in result['results']] == [1, 0], result


def other_input(tmp_path, option, kind, model, answer, qtests=''):
    xml = make([input_xml('ans1', model, type=kind)], [prt_xml('p', 'ans1', model)], options='<complexno>%s</complexno>' % option, qtests=qtests)
    return run(tmp_path, xml, [{'op': 'grade', 'answers': {'ans1': answer}, 'options': {'acceptValid': True}}])['results'][0]


@pytest.mark.parametrize('kind, model, same, other', [
    ('textarea', '[R+j*w*L]', 'R+j*w*L', 'R+i*w*L'),
    ('varmatrix', 'matrix([R+j*w*L])', 'R+j*w*L', 'R+i*w*L'),
])
def test_the_lines_and_the_cells_of_a_text_area_and_a_matrix_follow_the_option(tmp_path, kind, model, same, other):
    """Under complexno j the learner's j is the unit and i is a plain name, in each line of a text area and each cell of a variable-size matrix."""
    (tmp_path / 'a').mkdir(); (tmp_path / 'b').mkdir()
    assert other_input(tmp_path / 'a', 'j', kind, model, same)['score'] == 1
    assert other_input(tmp_path / 'b', 'j', kind, model, other)['score'] == 0


def test_the_test_inputs_of_a_text_area_follow_the_option(tmp_path):
    def qtest(number, answer, score, note):
        return ('<qtest><testcase>%d</testcase><testinput><name>ans1</name><value>%s</value></testinput><expected><name>p</name>'
                '<expectedscore>%s</expectedscore><expectedpenalty>%s</expectedpenalty><expectedanswernote>%s</expectedanswernote></expected></qtest>'
                % (number, answer, score, '0' if score == '1' else '', note))
    xml = make([input_xml('ans1', '[R+j*w*L]', type='textarea')], [prt_xml('p', 'ans1', '[R+j*w*L]')], options='<complexno>j</complexno>',
               qtests=qtest(1, '[R+j*w*L]', '1', 'p-T') + qtest(2, '[R+i*w*L]', '0', 'p-F'))
    result = run(tmp_path, xml, [{'op': 'tests'}])['results'][0]
    assert result['passed'] is True and [r['actual']['prts']['p']['score'] for r in result['results']] == [1, 0], result


@pytest.mark.parametrize('option, model', [('j', 'R+j*w*L'), ('symi', 'R+%i*w*L'), ('symj', 'R+%i*w*L'), ('i', 'R+i*w*L')])
def test_the_build_writes_the_teachers_answer_with_the_option(tmp_path, option, model):
    """The build grades the teacher's answer as a learner would type it: under every option it scores full marks (the seed has no XML test that states it)."""
    xml = make([input_xml('ans1', model)], [prt_xml('p', 'ans1', model)], options='<complexno>%s</complexno>' % option)
    record = run(tmp_path, xml, [{'op': 'seed'}])['results'][0]
    assert 'error' not in record, record
    assert record['tests']['teacher']['score'] == 1 and record['tests']['evidence']['kind'] == 'self-check-only', record['tests']['teacher']
