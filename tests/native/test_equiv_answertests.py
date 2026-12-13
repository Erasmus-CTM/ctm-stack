"""The answer tests Equiv and EquivFirst on the native engine, against the table of STACK's own answer-test suite (batch 9b).

The table is tests/native/answertest-php-fixtures.json.gz (the fixtures of stack/tests/fixtures/answertestfixtures.class.php with the
score and the answer note that PHP gave): every one of its rows for the two tests is graded by the real native engine (Maxima runtime-v3
and STACK's own atequiv.mac) and compared with the table, not only the every-eighth-row subset that test_php_parity_batch3.py runs. A row
that differs is listed in DIFFERENT with the reason; the build refuses a row whose answer uses stackeq (the author-side subset), and that
row is listed in answertest-expected-refusals.json."""
import json
import os
import sys
from pathlib import Path

import pytest
from test_php_parity_batch3 import needs_runtime  # noqa: F401  (also puts the ctm-checkers wheels on sys.path)

HERE = Path(__file__).resolve().parent
TESTS = ('Equiv', 'EquivFirst')
# Rows on which the native engine differs from the table: (options, student answer, teacher answer) -> reason. None at present.
DIFFERENT = {}


def rows():
    sys.path.insert(0, str(HERE))
    import answertest_oracle as oracle
    return [row for row in oracle.load() if row['name'] in TESTS]


def test_the_table_has_the_rows_of_both_tests():
    found = rows()
    assert {r['name'] for r in found} == set(TESTS)
    assert len([r for r in found if r['name'] == 'Equiv']) >= 180 and len([r for r in found if r['name'] == 'EquivFirst']) >= 10


@needs_runtime
def test_every_row_of_equiv_and_equivfirst_grades_as_php_graded_it(tmp_path):
    sys.path.insert(0, str(HERE))
    import answertest_oracle as oracle
    found = rows()
    # A test that ran before in the same process closed the grader it used and left it listed: this one starts its own.
    oracle.SERVER.clear()
    try:
        outcomes = oracle.run_rows(found, tmp_path)
    finally:
        if oracle.SERVER:
            oracle.SERVER[0].close()
            oracle.SERVER.clear()
    refusals = {tuple(row) for row in json.loads((HERE / 'answertest-expected-refusals.json').read_text())}
    bad, agree, refused = [], 0, 0
    for row, outcome in zip(found, outcomes):
        status, why = oracle.verdict(row, outcome)
        key = (row['name'], row['options'], row['sans'], row['tans'])
        if status in ('ok', 'na'):
            agree += 1
        elif status == 'error' and why.startswith('ValueError') and key in refusals:
            refused += 1
        elif (row['options'], row['sans'], row['tans']) in DIFFERENT:
            continue
        else:
            bad.append((row['name'], row['options'], row['sans'], row['tans'], row['score'], row['note'], why))
    assert not bad, json.dumps(bad[:20], indent=1)
    assert agree + refused + len(DIFFERENT) == len(found)
    print('Equiv/EquivFirst rows: %d, agree: %d, refused at build (listed): %d, differ: %d' % (len(found), agree, refused, len(DIFFERENT)))
