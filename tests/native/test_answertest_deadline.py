"""The limits of the answer-test grader (tests/native/answertest_oracle.py, answertest-server.mjs): one Maxima call is cut off after the
session's 30 s unless CTM_ANSWERTEST_CALL_TIMEOUT_S raises it for a run (CI does, for the slow Equiv rows); a batch is cut off 90 s after that
limit at the earliest, so a slow call ends as its own error before the batch deadline does."""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


def test_a_batch_may_take_120_seconds_and_more_than_one_raised_call_limit():
    import answertest_oracle as oracle
    assert oracle.batch_deadline({}) == 120
    assert oracle.batch_deadline({'CTM_ANSWERTEST_CALL_TIMEOUT_S': ''}) == 120
    assert oracle.batch_deadline({'CTM_ANSWERTEST_CALL_TIMEOUT_S': '30'}) == 120
    assert oracle.batch_deadline({'CTM_ANSWERTEST_CALL_TIMEOUT_S': '120'}) == 210


def test_the_server_reads_the_call_limit_from_the_variable_and_keeps_the_session_default_without_it():
    text = (HERE / 'answertest-server.mjs').read_text()
    assert 'CTM_ANSWERTEST_CALL_TIMEOUT_S' in text
    assert re.search(r'new NodeMaximaSession\(root,callSeconds>0\?\{callTimeout:callSeconds\*1000\}:\{\}\)', text)


def test_ci_gives_the_parity_shards_the_longer_call_limit():
    workflow = (HERE.parents[1] / '.github/workflows/native-questions.yml').read_text()
    assert re.search(r"CTM_ANSWERTEST_CALL_TIMEOUT_S: '?120'?", workflow)
