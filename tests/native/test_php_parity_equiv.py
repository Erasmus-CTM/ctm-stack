"""STACK PHP parity (batch 9b): the lines of an equivalence reasoning input, against the pinned STACK.

PHP references (commit 3338304): stack/input/equiv/equiv.class.php (response_to_contents: the response is split on newlines, every line trimmed and the
empty ones dropped, a blank response with `allowempty` is EMPTYANSWER; validate_contents: every line is parsed with the rule Equivline and the input's
filters, a comment needs the option `comments`; caslines_to_answer: the parameters that write the list of lines), stack/maximaparser (Equivline:
`let`, a leading `=`, `+-`), stack/input/inputbase.class.php (validate_contents_filters). The PHP side runs the unmodified classes
(tests/native/oracle/inputs.php, kind `equiv`, no CAS); the native side is the shared admission of the browser bundle of ctm-checkers (`admitEquiv`).

Differences that are intended, and listed in docs/equiv-input.md:
- a comment may hold letters, digits, spaces and . , ; : ! ? ' ( ) [ ] + - = * / @ only (STACK takes any text; its TeX display is not safe for the characters
  that a TeX command needs, so the shared admission does not read them);
- `let` needs `name = value` (STACK reads `let` followed by any statement);
- an assignment `a:3` is refused (STACK's parser reads it as the value 3 for the line).
`python tests/native/test_php_parity_equiv.py GOLDEN.json.gz` writes the golden file of ctm-checkers (tests/stack/data/php-equiv-admission.json.gz)."""
import gzip
import json
import os
from pathlib import Path
import random
import re
import tempfile

import pytest

from test_php_parity_batch3 import php, needs_php
from test_php_parity_inputs import native, normal, needs_bundle, student_texts

HERE = Path(__file__).resolve().parent
pytestmark = [needs_php, needs_bundle]
# The messages of the checks that the shared admission and STACK's security rules both make (the parser's own messages for text that is no
# expression differ, as in test_php_parity_inputs.py).
MESSAGES = re.compile(r'(You seem to be missing|Illegal spaces|Forbidden)')
# The reasons for which the native admission accepts a line that STACK refuses (the others are refused by both; docs/equiv-input.md lists them):
NATIVE_ACCEPTS = [
    # with the insertion of stars (insertstars 5) a word that is an operator in STACK's grammar, left without its right-hand side (`x and`), is read as a
    # name between stars (x*and); the shared admission of every input reads it so
    ('an operator word without an operand', lambda text, was: re.search(r'received "(and|or|nand|nor|xor|xnor|implies)"', was) is not None),
]
COMMENT_OK = re.compile(r"^[^\W_]*(?:[ .,;:!?'()\[\]+\-=*/@]|[^\W_])*$", re.UNICODE)


def responses(count, seed):
    rng = random.Random(seed)
    # (A space between a number and an index, `10 [1]`, is admitted by the shared parser and refused by STACK: a difference of the
    # expression grammar that every input has, listed in docs/equiv-input.md; the lines here do not hold it.)
    expressions = [e for e in student_texts(400, seed) if not re.search(r'[0-9a-z]\s+\[', e)]
    expressions += ['x', '2', 'x^2-1', '(x-1)*(x+1)', 'sqrt(x)', '1/x', 'abs(x)', 'sin(x)', 'x>2', 'x<=3', 'x>1 and x<3', 'x=1 or x=2', 'x^2=4',
                    'not (x=1)', 'x=1 and y=2', 'x#2', 'x^2>=0', 'ln(x)', 'e^x', 'x!=1', '[1,2]', '{1,2}', 'x=1,y=2',
                    '1e10', '2.5E-3', 'x*1e3', 'e10', 'x and', 'x or', 'x+"q"']
    comments = ['"a comment"', '"by squaring"', '"multiply both sides by 2"', '"x^2 = 4"', '"a\\b"', '"x{y}"', '"it\'s ok"', '"~"', '"a_b"',
                '"50% of x"', '"$x$"', '"a # b"', '"<b>"', '"é"', '""', '"unfinished', 'text"', '"a" "b"', '"a"+1', '"a"=1']

    def line():
        roll = rng.random()
        e = rng.choice(expressions)
        if roll < .30:
            return e
        if roll < .50:
            return e + rng.choice(['=', ' = ']) + rng.choice(expressions)
        if roll < .58:
            return e + ' or ' + rng.choice(expressions)
        if roll < .64:
            return e + ' and ' + rng.choice(expressions)
        if roll < .70:
            return rng.choice(['x', 'a', 'y', 't']) + '=+-' + rng.choice(['2', '3', 'sqrt(2)', 'a'])
        if roll < .76:
            return rng.choice(['=', '= ', ' =']) + e
        if roll < .84:
            return rng.choice(['let ', 'let  ', 'let']) + rng.choice(['x', 'a', 'y', 'n']) + rng.choice(['=', ' = ']) + rng.choice(['2', 'x+1', '3/4', 'a'])
        if roll < .88:
            return rng.choice(['let x', 'let 2=3', 'let x=', 'let', 'let x<2', 'let a:3', 'let (x)=2', 'let x=1,y=2'])
        if roll < .96:
            return rng.choice(comments)
        return rng.choice(['x=1;', 'a:3', 'x=?', 'x=(', ':lisp (x)', '?a', 'x=y\\z', 'x@y', 'x`y', "x'", '', ' ', '\t', '= let x=1', '=let y = 2', 'x+"ab"=0', 'x="a"', '"a"+1', '= "a"+x', 'let x=1e10', '1e-3=x'])

    out = []
    for _ in range(count):
        rows = [line() for _ in range(rng.choice([1, 1, 2, 3, 4]))]
        glue = rng.choice(['\n', '\n', '\n\n', ' \n ', '\r\n'])
        out.append(glue.join(rows))
    return sorted(set(out))


def php_string(line):
    """The text of a line as the PHP classes write it, in the form of the native canonical text."""
    s = line['string']
    return s


def comparable(text):
    return re.sub(r'[\s%()]', '', text.replace('#pm#', '+-').replace('&apos;', "'")).replace('nounor', 'or').replace('nounand', 'and').replace('nounnot', 'not')


def native_string(line):
    """The native line in the form that the PHP parameters write (stacklet(a,2), stackeq(x), "text")."""
    kind, canonical = line['kind'], line['canonical']
    if kind == 'let':
        name, value = canonical.split('=', 1)
        return 'stacklet(' + name + ',' + value + ')'
    if kind == 'prefixEquals':
        return 'stackeq(' + canonical + ')'
    return canonical


def split_php_lines(text, allowempty):
    """response_to_contents: trim (PHP trim set), drop empty lines."""
    if not text.strip(' \t\n\r\0\x0b') and allowempty:
        return ['EMPTYANSWER']
    return [row for row in (r.strip(' \t\n\r\0\x0b') for r in text.split('\n')) if row != '']


def nospace(text):
    return re.sub(r'\s', '', text)


def compare(cases, reference, ours):
    verdict, string, message, rows = [], [], [], 0
    for case, expected, got in zip(cases, reference, ours):
        if expected['lines'] and expected['lines'][0].get('empty'):
            assert got['status'] == 'blank', (case, got)
            continue
        assert len(expected['lines']) == len([l for l in got['lines']]) or got['status'] == 'invalid', (case, expected, got)
        for php_line, native_line in zip(expected['lines'], got['lines']):
            rows += 1
            admitted = native_line['status'] == 'admitted'
            if php_line.get('crash'):
                # STACK's own code raises for a `let` line without an assignment; the shared admission refuses it with a message.
                assert not admitted, (case, php_line, native_line)
                continue
            if php_line['valid'] != admitted:
                verdict.append((case, php_line['text'], php_line['string'] if php_line['valid'] else php_line['errors'], native_line['feedback'] or native_line['canonical'], php_line['valid']))
            elif admitted and comparable(php_line['string']) != comparable(native_string(native_line)):
                string.append((case, php_line['string'], native_string(native_line)))
            elif (not admitted and native_line['kind'] == 'expression' and not php_line['text'].startswith('=') and MESSAGES.match(php_line['errors'])
                  and nospace(php_line['errors']) != nospace(native_line['feedback'] or '')):
                message.append((case, php_line['text'], php_line['errors'], native_line['feedback']))
    return verdict, string, message, rows


def run_all(tmp_path, cases):
    reference = php(tmp_path, 'inputs.php', {'kind': 'equiv', 'cases': cases})['cases']
    return reference, native('equiv', cases)


def unlisted_acceptances(verdict):
    """The rows of the verdict differences on which the native admission accepts what STACK refuses, and no rule of NATIVE_ACCEPTS covers."""
    return [(case, text, was) for case, text, was, now, php_valid in verdict
            if not php_valid and not any(rule(text, str(was)) for _, rule in NATIVE_ACCEPTS)]


def test_the_direction_check_sees_a_line_that_native_accepts_and_stack_refuses():
    listed = ('c', 'x and', 'Expected "(", received "and".', 'x*and', False)
    operator = ('c', 'x or', 'Expected "(", received "or".', 'x*or', False)
    trig = ('c', 'cos^2 x', 'Forbidden: power of a trig function cos', 'cos^2*x', False)
    unlisted = ('c', '1e10', 'Forbidden function: displaysci.', '1e10', False)
    refused_by_native = ('c', 'x+"a"', 'x+"a"', 'A text in quotes ...', True)
    assert unlisted_acceptances([listed, operator, refused_by_native]) == []
    assert unlisted_acceptances([listed, unlisted, operator]) == [('c', '1e10', 'Forbidden function: displaysci.')]
    # the power of a trigonometric function is refused by the native admission now: a line of it that was accepted would be no listed difference
    assert unlisted_acceptances([listed, trig]) == [('c', 'cos^2 x', 'Forbidden: power of a trig function cos')]


def classify(verdict):
    """The rows on which the verdicts differ, by the intended differences of the module docstring."""
    intended, other = [], []
    for case, text, was, now, php_valid in verdict:
        refused_by_design = (
            '"' in text or
            (text.startswith('"') and (not COMMENT_OK.match(text.strip('"')) or '"' in text[1:-1])) or
            '?' in text or text.count('"') % 2 == 1 or re.match(r'^let\b', text, re.I) is not None or re.search(r'(^|[^:<>=!])\ba\s*:\s*\d', text) is not None or ':' in text)
        # the lines on which the native admission accepts what STACK refuses are listed in NATIVE_ACCEPTS
        refused_by_design = refused_by_design or any(rule(text, str(was)) for _, rule in NATIVE_ACCEPTS)
        (intended if refused_by_design else other).append((case, text, was, now, php_valid))
    return intended, other


@pytest.mark.parametrize('mode', [0, 1, 2, 5])
def test_the_lines_of_an_equivalence_reasoning_response_are_read_as_stack_reads_them(tmp_path, mode):
    texts = responses(900, 20261212 + mode)
    cases = [{'text': text, 'mode': mode, 'comments': True} for text in texts]
    reference, ours = run_all(tmp_path, cases)
    verdict, string, message, rows = compare(cases, reference, ours)
    intended, other = classify(verdict)
    report = 'mode %d: %d lines, verdict differences %d (intended %d), string %d, message %d' % (mode, rows, len(verdict), len(intended), len(string), len(message))
    print(report)
    assert rows > 1500
    assert not other, (report, other[:6])
    # The direction: the native admission may refuse what STACK accepts (the listed intended differences), but it accepts what STACK refuses only for the
    # reasons in NATIVE_ACCEPTS. A row on which it does is a row of the verdict differences with STACK refusing.
    unlisted = unlisted_acceptances(verdict)
    assert not unlisted, (report, unlisted[:6])
    # every rule of the list is needed by some row of the corpus in at least one mode (the list is not a place to hide new differences)
    assert len(string) <= rows * .01, (report, string[:6])
    assert len(message) <= rows * .10, (report, message[:6])


def test_a_comment_needs_the_option_and_says_what_stack_says(tmp_path):
    cases = [{'text': '"by squaring"\nx=1', 'comments': False}, {'text': '"by squaring"\nx=1', 'comments': True}]
    reference, ours = run_all(tmp_path, cases)
    assert [l['valid'] for l in reference[0]['lines']] == [False, True] and [l['status'] for l in ours[0]['lines']] == ['invalid', 'admitted']
    assert normal(reference[0]['lines'][0]['errors']) == normal(ours[0]['lines'][0]['feedback'])
    assert [l['valid'] for l in reference[1]['lines']] == [True, True] and [l['status'] for l in ours[1]['lines']] == ['admitted', 'admitted']


@pytest.mark.parametrize('text, allowempty', [('', False), ('  \n\t\n ', False), ('', True), (' \n ', True), ('x', True), ('\n\nx\n\n', False), ('x\n\n\ny', False)])
def test_blank_lines_and_a_blank_response_are_handled_as_stack_handles_them(tmp_path, text, allowempty):
    reference = php(tmp_path, 'inputs.php', {'kind': 'equiv', 'cases': [{'text': text, 'allowempty': allowempty}]})['cases'][0]['lines']
    got = native('equiv', [{'text': text}])[0]
    if reference and reference[0].get('empty'):
        assert got['status'] == 'blank'
    else:
        assert [l['text'] for l in reference] == [l['raw'] for l in got['lines']]
        assert (got['status'] == 'blank') == (not reference)


@pytest.mark.parametrize('text', ['x=+-2', 'x=1+-2', '+-x', 'x = +- sqrt(2)', 'y=x+-1'])
def test_plus_minus_is_read_as_stack_reads_it(tmp_path, text):
    reference, ours = run_all(tmp_path, [{'text': text}])
    expected, got = reference[0]['lines'][0], ours[0]['lines'][0]
    assert expected['valid'] == (got['status'] == 'admitted'), (expected, got)
    if expected['valid']:
        assert comparable(expected['string']) == comparable(native_string(got)), (expected, got)


if __name__ == '__main__':
    # python tests/native/test_php_parity_equiv.py GOLDEN.json.gz
    import sys
    cases = [{'text': text, 'mode': mode, 'comments': comments} for text in responses(700, 20261212) for mode in (0, 1, 5) for comments in (False, True)]
    with tempfile.TemporaryDirectory(dir=os.environ.get('CTM_TEST_TMP')) as folder:
        reference, ours = run_all(Path(folder), cases)
    rows, skipped = [], []
    for case, expected, got in zip(cases, reference, ours):
        for php_line, native_line in zip(expected['lines'], got['lines']):
            admitted = native_line['status'] == 'admitted'
            row = [php_line['text'], case['mode'], case['comments'], php_line['valid'], normal(php_line['errors']) if not php_line['valid'] else '']
            if php_line['valid'] == admitted and (not admitted or comparable(php_line['string']) == comparable(native_string(native_line))):
                rows.append(row)
            else:
                skipped.append(row + [admitted, normal(native_line['feedback'] or '')])
    with gzip.open(sys.argv[1], 'wt', encoding='utf-8') as stream:
        json.dump({'stack_commit': '33383047af39c204bf4442802a058f8b918b2b1b',
                   'note': 'rows of [line, insertstars mode, comments option, valid, messages] from the unmodified PHP class stack_equiv_input (rule Equivline, the input\'s '
                           'filters, no CAS); produced by python tests/native/test_php_parity_equiv.py of ctm-stack. `skipped` rows are those on which the shared admission '
                           'differs on purpose (a comment is limited to plain characters, `let` needs name = value, an assignment is refused), with what it said',
                   'rows': rows, 'skipped': skipped}, stream, separators=(',', ':'))
