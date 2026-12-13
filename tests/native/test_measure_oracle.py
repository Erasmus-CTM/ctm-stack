"""scripts/measure/oracle.py: what stock STACK (its PHP compile of the question and stock Maxima, no part of this engine) does with a trivial answer that the engine's
build stopped on. Needs `php`, `maxima` on PATH and STACK's source (CTM_STACK_SOURCE or .cache/stack)."""
import importlib.util
import os
from pathlib import Path
import shutil
import sys
import pytest

ROOT = Path(__file__).resolve().parents[2]
STACK = Path(os.environ.get('CTM_STACK_SOURCE', ROOT / '.cache/stack'))
sys.path.insert(0, str(ROOT / 'tests/native'))
spec = importlib.util.spec_from_file_location('measure_oracle', ROOT / 'scripts/measure/oracle.py')
oracle = importlib.util.module_from_spec(spec)
spec.loader.exec_module(oracle)


def test_the_verdict_compares_the_engine_with_stock_stack():
    assert oracle.verdict([1, 1], [1, 1]) == 'stack-agrees'
    assert oracle.verdict([1, 1], [1, 0]) == 'engine-only'
    assert oracle.verdict([1], [0.5]) == 'engine-only'
    assert oracle.verdict([1], [None]) == 'unconfirmed'
    assert oracle.verdict([], []) == 'unconfirmed'


needs = pytest.mark.skipif(not (shutil.which('php') and shutil.which('maxima') and (STACK / 'api/config_sample.txt').is_file()),
                           reason='needs php, maxima and STACK source (CTM_STACK_SOURCE)')


def question(tmp_path, sans, tans, teacher='1'):
    from test_php_parity_engine import input_xml, prt_xml, make
    path = tmp_path / 'q.xml'
    path.write_text(make([input_xml('ans1', teacher)], [prt_xml('p', sans, tans)]))
    return path


@needs
def test_stock_stack_gives_full_marks_where_an_answer_test_says_the_answer_is_the_teachers(tmp_path):
    compiled = oracle.compile_question(STACK, question(tmp_path, 'ans1*(ans1-1)', '0'), 'Parity', tmp_path / 'w')
    probes = [('ans1', '0'), ('ans1', '2')]
    scores = oracle.stack_scores(STACK, tmp_path / 'w', compiled, probes)
    assert scores == [1, 0], scores                                     # x(x-1)=0 has the root 0; 2 is no root
    assert oracle.verdict([1, 1], scores) == 'engine-only'
    assert oracle.verdict([1], scores[:1]) == 'stack-agrees'


@needs
def test_stock_stack_marks_a_trivial_answer_down_where_the_tree_compares_with_the_teachers_expression(tmp_path):
    compiled = oracle.compile_question(STACK, question(tmp_path, 'ans1', 'x+1', 'x+1'), 'Parity', tmp_path / 'w')
    scores = oracle.stack_scores(STACK, tmp_path / 'w', compiled, [('ans1', '0')])
    assert scores == [0] and oracle.verdict([1], scores) == 'engine-only'


@needs
def test_the_oracle_writes_one_row_per_engine_overmark_for_compare_py(tmp_path):
    import json
    path = question(tmp_path, 'ans1*(ans1-1)', '0')
    measure = tmp_path / 'm'
    measure.mkdir()
    files = tmp_path / 'files.json'
    files.write_text(json.dumps([{'rel': 'q.xml', 'path': str(path), 'group': 'g'}]))
    rows = [{'key': ['q.xml', 'Parity'], 'ok': False, 'reason': 'overmark-answertest', 'overmarked': [{'input': 'ans1', 'answer': '0'}]},
            {'key': ['q.xml', 'Parity'], 'ok': True}]
    (measure / 'dyn-0.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in rows))
    oracle.main(str(STACK), str(files), str(measure))
    written = [json.loads(line) for line in (measure / 'oracle.jsonl').read_text().splitlines()]
    assert [(r['key'], r['class'], r['status']) for r in written] == [(['q.xml', 'Parity'], 'answertest', 'stack-agrees')], written


@needs
def test_the_oracle_checks_the_question_over_marks_too_and_says_where_the_engine_is_alone(tmp_path):
    """A row that the build let through as the question's own (`overmarkAsAuthored`) is asked as well: stock STACK agrees where the tree compares the answer with itself, and the row is
    `engine-only` where STACK marks the answer down (a classification that the engine got wrong)."""
    import json
    measure = tmp_path / 'm'
    measure.mkdir()
    (tmp_path / 'a').mkdir()
    (tmp_path / 'b').mkdir()
    paths = {'self.xml': question(tmp_path / 'a', 'ans1', 'ans1'), 'down.xml': question(tmp_path / 'b', 'ans1', 'x+1', 'x+1')}
    files = tmp_path / 'files.json'
    files.write_text(json.dumps([{'rel': name, 'path': str(path), 'group': 'g'} for name, path in paths.items()]))
    claimed = [{'input': 'ans1', 'answer': '0', 'reason': 'self-comparison'}]
    rows = [{'key': [name, 'Parity'], 'ok': True, 'overmarkAsAuthored': claimed} for name in paths] + [{'key': ['plain.xml', 'Parity'], 'ok': True}]
    (measure / 'dyn-0.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in rows))
    oracle.main(str(STACK), str(files), str(measure))
    written = {r['key'][0]: (r['class'], r['status']) for r in map(json.loads, (measure / 'oracle.jsonl').read_text().splitlines())}
    assert written == {'self.xml': ('as-authored', 'stack-agrees'), 'down.xml': ('as-authored', 'engine-only')}, written
