"""The report of the answer-test grader lists the rows that a learner could not finish (tests/native/answertest_oracle.py).

CI lets the grader run one Maxima call for 120 s (CTM_ANSWERTEST_CALL_TIMEOUT_S), a learner's card stops one after 30 s
(native/learner-limits.json). A row over the learner's limit passes the run and is listed in answertest-timing.md/.json,
with the limits of each path and the reason for the 120 s."""
import json
import re
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import answertest_oracle as oracle  # noqa: E402
from test_php_parity_batch3 import needs_runtime  # noqa: E402,F401

LIMITS = json.loads((ROOT / '_extensions/ctm-stack/native/learner-limits.json').read_text())
ROW = {'name': 'Equiv', 'options': '[assumepos]', 'sans': 'x^2 = a^2-b, x = sqrt(a^2-b)', 'tans': 'x', 'score': 1, 'note': ''}


def record(ms, batch=1, group=1, row=ROW):
    return {'row': row, 'ms': ms, 'batch': batch, 'group': group}


def test_a_row_alone_over_the_card_limit_is_listed_with_its_time():
    alone, shared = oracle.over_limit([record(31000), record(29999, group=2), record(30000, group=3), record(None, group=4)], LIMITS)
    assert [r['ms'] for r in alone] == [31000] and shared == []
    markdown, data = oracle.timing_report([record(31000)], {'CTM_ANSWERTEST_CALL_TIMEOUT_S': '120'}, LIMITS)
    section = markdown.split("## Rows over the learner's limit (30 s for a card)")[1].split('##')[0]
    assert 'Equiv' in section and '[assumepos]' in section and '31.0 s' in section and 'None.' not in section
    assert data['overLearnerLimit'] == [{'name': 'Equiv', 'options': '[assumepos]', 'sans': ROW['sans'], 'tans': 'x', 'ms': 31000, 'limitSeconds': 30}]


def test_a_run_without_a_slow_row_says_none():
    markdown, data = oracle.timing_report([record(12000), record(300, group=2)], {}, LIMITS)
    assert markdown.split("## Rows over the learner's limit (30 s for a card)")[1].split('##')[0].strip() == 'None.'
    assert data['overLearnerLimit'] == [] and data['rowsTimed'] == 2


def test_a_slow_batch_of_several_rows_is_listed_apart_because_its_slow_row_is_not_known():
    rows = [record(40000, batch=3, group=7), record(40000, batch=3, group=7), record(40000, batch=3, group=7)]
    alone, shared = oracle.over_limit(rows, LIMITS)
    assert alone == [] and len(shared) == 1 and len(shared[0]) == 3
    markdown, data = oracle.timing_report(rows, {}, LIMITS)
    assert 'None.' in markdown.split("## Rows over the learner's limit (30 s for a card)")[1].split('##')[0]
    assert 'Batches over the learner' in markdown and '(batch of 3)' in markdown
    assert data['batchesOverLearnerLimit'][0]['rows'] == 3


def test_the_report_states_the_limit_of_each_path_and_why_ci_uses_120_seconds():
    markdown, data = oracle.timing_report([record(1000)], {'CTM_ANSWERTEST_CALL_TIMEOUT_S': '120'}, LIMITS)
    assert '**30 s** for a STACK card' in markdown
    assert '**30 s** to validate and **60 s** to grade for an equivalence reasoning input' in markdown
    assert 'This run lets the grader spend 120 s on one Maxima call' in markdown
    assert re.search(r'timed out at random on a loaded runner', markdown) and 'passes the run and is listed below' in markdown
    assert data['ciCallLimitSeconds'] == 120.0 and data['limits'] == LIMITS


def test_the_report_files_are_written_only_when_a_folder_is_named(tmp_path, monkeypatch):
    monkeypatch.delenv('CTM_ANSWERTEST_TIMING_DIR', raising=False)
    assert oracle.write_timing_report(records=[record(1000)]) is None
    folder = tmp_path / 'out'
    oracle.write_timing_report(str(folder), [record(31000)])
    assert 'Equiv' in (folder / 'answertest-timing.md').read_text()
    assert json.loads((folder / 'answertest-timing.json').read_text())['overLearnerLimit'][0]['ms'] == 31000


def test_the_parity_job_keeps_the_120_second_call_limit_and_uploads_the_report():
    workflow = (ROOT / '.github/workflows/native-questions.yml').read_text()
    parity = workflow.split('\n  parity:')[1].split('\n  deployed-seeds:')[0]
    assert re.search(r"CTM_ANSWERTEST_CALL_TIMEOUT_S: '?120'?", parity)
    assert 'CTM_ANSWERTEST_TIMING_DIR' in parity
    assert 'answertest-timing.md' in parity and 'GITHUB_STEP_SUMMARY' in parity
    assert re.search(r'upload-artifact@v4[\s\S]*answertest-timing', parity)


@needs_runtime
def test_the_grader_times_each_row_it_grades(tmp_path):
    rows = [row for row in oracle.load() if row['name'] == 'AlgEquiv' and row['score'] == 1 and row['sans'].strip() and row['tans'].strip() and not row['options']][:3]
    oracle.SERVER.clear()
    before = len(oracle.RECORDS)
    try:
        outcomes = oracle.run_rows(rows, tmp_path)
    finally:
        if oracle.SERVER:
            oracle.SERVER[0].close()
            oracle.SERVER.clear()
    assert all(isinstance(o.get('ms'), int) and o['ms'] > 0 and o['batch'] == 3 for o in outcomes), outcomes
    assert len(oracle.RECORDS) == before + 3


def test_the_slowest_rows_show_a_batch_once():
    rows = [record(9000, batch=3, group=1) for _ in range(3)] + [record(5000, batch=1, group=2)]
    markdown, _ = oracle.timing_report(rows, {}, LIMITS)
    slowest = markdown.split('## The ten slowest rows')[1]
    assert slowest.count('(batch of 3)') == 1 and slowest.count('5.0 s') == 1
