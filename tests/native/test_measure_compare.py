"""scripts/measure/compare.py: an engine over-mark (an answer test returned true for a trivial answer) is no pass, a question over-mark (the question gives the marks as it is
written) stays a pass and is counted apart, pass is reported by evidence kind, and the rows of the inventory keep their first six fields."""
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]


def measure(tmp_path):
    keys = [['f.xml', name] for name in ('sound', 'mixed', 'full', 'over', 'oldrow', 'failing', 'nobuild', 'qover', 'over2')]
    inventory = tmp_path / 'inv.json'
    inventory.write_text(json.dumps({'questions': [{'file': k[0], 'question': k[1], 'status': 'blocked', 'first_gap': 'g', 'gaps': ['g']} for k in keys]}))
    (tmp_path / 'requests.jsonl').write_text(''.join(json.dumps({'key': k, **({'compile_error': 'x'} if k[1] == 'nobuild' else {'request': {}})}) + '\n' for k in keys))
    rows = [{'key': keys[0], 'ok': True, 'evidence': 'self-check-only'}, {'key': keys[1], 'ok': True, 'evidence': 'xml-mixed'},
            {'key': keys[2], 'ok': True, 'evidence': 'xml-full-only'},
            {'key': keys[3], 'ok': False, 'reason': 'overmark-answertest', 'evidence': 'self-check-only', 'error': 'seed=1: overmark-answertest: the answer 0 to ans1 scores full marks'},
            {'key': keys[4], 'ok': True},                                     # a row of an earlier measurement: no evidence
            {'key': keys[5], 'ok': False, 'error': 'seed=1: XML question tests failed: {}', 'failedTests': [{}]},
            {'key': keys[7], 'ok': True, 'evidence': 'self-check-only', 'overmarkAsAuthored': [{'input': 'ans1', 'answer': '0', 'reason': 'self-comparison'}]},
            {'key': keys[8], 'ok': False, 'reason': 'overmark', 'evidence': 'xml-full-only', 'error': 'seed=1: overmark: ...'}]   # the reason of the first version of the gate
    (tmp_path / 'oracle.jsonl').write_text(json.dumps({'key': keys[3], 'class': 'answertest', 'status': 'stack-agrees'}) + '\n'
                                           + json.dumps({'key': keys[7], 'class': 'as-authored', 'status': 'engine-only'}) + '\n')
    (tmp_path / 'dyn-0.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in rows))
    return inventory


def test_overmarking_is_no_pass_and_pass_is_counted_by_evidence(tmp_path):
    inventory = measure(tmp_path)
    environment = {'AFTER_JSON': str(tmp_path / 'after.json'), 'AFTER_QUESTIONS': str(tmp_path / 'questions.json'), 'PATH': '/usr/bin:/bin'}
    out = subprocess.run([sys.executable, str(ROOT / 'scripts/measure/compare.py'), str(inventory), str(tmp_path)], capture_output=True, text=True, env=environment, check=True)
    summary = json.loads((tmp_path / 'after.json').read_text())
    assert summary['counts'] == {'questions': 9, 'build': 8, 'run': 8, 'pass': 5, 'fail_test': 1, 'fail_run': 0, 'fail_overmark_answertest': 2, 'pass_question_overmark': 1}, summary['counts']
    assert summary['pass_by_evidence'] == {'self-check-only': 2, 'xml-mixed': 1, 'xml-full-only': 1, 'unknown': 1}
    assert summary['question_overmark_reasons'] == {'self-comparison': 1}
    assert summary['engine_overmark_by_oracle'] == {'stack-agrees': 1, 'unconfirmed': 1}
    assert summary['question_overmark_by_oracle'] == {'engine-only': 1}           # the oracle covers the question over-marks too
    assert 'pass by evidence' in out.stdout
    rows = {row[1]: row for row in json.loads((tmp_path / 'questions.json').read_text())}
    assert rows['over'][:5] == ['f.xml', 'over', True, True, False] and rows['over'][5].startswith('seed=1: overmark-answertest') and rows['over'][6:] == ['self-check-only', 'engine-possible', 'stack-agrees']
    assert rows['sound'][:5] == ['f.xml', 'sound', True, True, True] and rows['sound'][6] == 'self-check-only'
    assert rows['over2'][7:] == ['engine-possible', 'unconfirmed'] and rows['qover'][4] is True and rows['qover'][7:] == ['question', 'engine-only']
    assert rows['sound'][7:] == ['', '']
    assert rows['oldrow'][6] == '' and rows['nobuild'][:5] == ['f.xml', 'nobuild', False, False, False]
    # a baseline that passed and now over-marks is reported as lost
    baseline = tmp_path / 'base.jsonl'; baseline.write_text(json.dumps({'key': ['f.xml', 'over'], 'ok': True}) + '\n')
    lost = subprocess.run([sys.executable, str(ROOT / 'scripts/measure/compare.py'), str(inventory), str(tmp_path), str(baseline)], capture_output=True, text=True, check=True).stdout
    assert 'passed in baseline, not now: 1' in lost and "'over'" in lost
