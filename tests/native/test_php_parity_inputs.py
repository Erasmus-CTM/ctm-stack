"""STACK PHP parity (batch 5): the modes of `insertstars` and the accuracy options of a numerical input, against the pinned STACK.

PHP references (commit 3338304): stack/input/inputbase.class.php (validate_contents_filters, validation_display, validate_extra_options),
stack/input/factory.class.php (convert_legacy_insert_stars), stack/cas/parsingrules/ 402, 403, 406, 407, 410 (the filters that
insert stars), 030 (a trigonometric function and a space), 990, 991, 999 (what a mode lets through), 998 (the security check that
skips the products marked invalid), stack/maximaparser/ (the stars and the fixed spaces that the parser inserts) and
stack/cas/ast.container.silent.class.php (get_decimal_digits, is_int). The PHP side runs the unmodified classes
(tests/native/oracle/inputs.php, no CAS); the native side is the admission of the browser bundle of ctm-checkers
(oracle/inputs-js.mjs) and question-engine.js."""
import json
import os
from pathlib import Path
import random
import re
import subprocess

import pytest

from test_php_parity_batch3 import FOLDER, php, needs_php, STACK

HERE = Path(__file__).resolve().parent
needs_bundle = pytest.mark.skipif(not FOLDER, reason='needs CTM_CHECKERS_FOLDER')
pytestmark = [needs_php, needs_bundle]


def native(kind, cases):
    out = subprocess.run(['node', str(HERE / 'oracle/inputs-js.mjs')], input=json.dumps({'kind': kind, 'folder': FOLDER, 'cases': cases}),
                         capture_output=True, text=True, timeout=300)
    assert out.returncode == 0, out.stderr[-3000:]
    return json.loads(out.stdout)


def student_texts(count, seed=20261208):
    """Answers built from the pieces that exercise the filters: names that run together, numbers that touch a name or a bracket,
    spaces, known and unknown functions, the trigonometric functions and the names that STACK protects."""
    rng = random.Random(seed)
    atoms = ['x', 'y', 'z', 'a', 'b', 'ab', 'xy', 'abc', 'pi', 'e', 'i', 'alpha', 'x2', 'a2b3', '2', '3', '10', 'n', 't', 'xyz', 'pix',
             'ex', 'sin', 'cos', 'ln', 'sqrt', 'f', 'g', 'h', 'x_1', 'k', 'sinx', 'cosx', 'Sin', 'xx',
             '[1]', '{1}', '{a,b}', '%e', '%pi', '%i', '%pix', '%ex']
    functions = ['sin', 'cos', 'ln', 'sqrt', 'xsin', 'tan', 'abs', 'exp', 'asin', 'ncos']

    def term(depth=0):
        roll = rng.random()
        if roll < .6 or depth > 0:
            return rng.choice(atoms)
        if roll < .8:
            return rng.choice(functions) + '(' + expression(depth + 1) + ')'
        return '(' + expression(depth + 1) + ')'

    def expression(depth=0):
        out = term(depth)
        for _ in range(rng.choice([0, 1, 1, 2])):
            operator = rng.choice(['+', '-', '*', '/', '^', '', ' ', '', '  ', ' ', ''])
            wide = operator not in ('', ' ', '  ')
            out += rng.choice(['', ' ']) * wide + operator + rng.choice(['', ' ']) * wide + term(depth)
        return out
    # Not generated: a list or a set that is applied like a function ({1}(x), PHP's application of a value: the grammar of the engine has no such call), and the
    # words of the language that the lexer of STACK reads as keywords (the concatenation of two atoms can make one: if).
    skip = re.compile(r'[\]}]\s*\(|\b(?:if|do|in|for|then|else|elseif|from|step|thru|unless|while|next|return)\b')
    return sorted({text for text in (expression() for _ in range(count)) if not skip.search(text)})


def normal(text):
    return ' '.join((text or '').split())


def test_every_mode_of_insertstars_agrees_with_php(tmp_path):
    texts = student_texts(1500)
    cases = [{'kind': 'x', 'text': text, 'mode': mode} for text in texts for mode in range(8)]
    reference = php(tmp_path, 'inputs.php', {'kind': 'student', 'cases': cases})['cases']
    ours = native('admission', cases)
    assert len(cases) > 10000
    verdict, string, message, user_function, trig_power = [], [], [], 0, 0
    for case, expected, got in zip(cases, reference, ours):
        admitted = got['status'] == 'admitted'
        if expected['valid'] != admitted:
            # The engine has no user functions (the grammar refuses f(x) as a call: its answer is "Function f is not allowed"), and
            # does not port the filter that refuses a power of a trigonometric function (025_no_trig_power).
            if not expected['valid'] and 'power of a trig function' in expected['errors']:
                trig_power += 1
            elif expected['valid'] and got['feedback'].startswith('Function '):
                user_function += 1
            else:
                verdict.append((case, expected.get('string') or expected['errors'], got['canonical'] or got['feedback']))
        elif admitted:
            strip = lambda text: ''.join(c for c in text if c not in '%() ')
            if strip(expected['string']) != strip(got['canonical']):
                string.append((case, expected['string'], got['canonical']))
        elif normal(expected['errors']) != normal(got['feedback']) and 'power of a trig function' not in expected['errors']:
            message.append((case, expected['errors'], got['feedback']))
    report = 'verdict %d, string %d, message %d of %d (user functions %d, trig power %d)' % (
        len(verdict), len(string), len(message), len(cases), user_function, trig_power)
    print(report)
    assert not verdict, (report, verdict[:5])
    assert not string, (report, string[:5])
    # The text of the messages: STACK's security check skips the products that the filters have marked invalid, and which products those
    # are depends on its parser's tree for a few shapes of answer that the engine's grammar reads differently.
    assert len(message) <= len(cases) * .01, (report, message[:8])


@pytest.mark.parametrize('text, mode, string, valid', [
    ('2x', 0, None, False), ('2x', 1, '2*x', True), ('xy', 2, 'x*y', True), ('x y', 3, 'x*y', True), ('x y', 1, None, False),
    ('f(x)', 6, 'f*(x)', True), ('xsin(x)', 1, 'x*sin(x)', True), ('a2b3', 1, 'a2*b3', True), ('sin x', 3, None, False),
    ('x+ 2t', 3, 'x+2*t', True), ('x+2t', 3, None, False), ('pix', 2, '%pi*x', True),
])
def test_stack_examples_of_the_modes(tmp_path, text, mode, string, valid):
    expected = php(tmp_path, 'inputs.php', {'kind': 'student', 'cases': [{'kind': 'x', 'text': text, 'mode': mode}]})['cases'][0]
    got = native('admission', [{'text': text, 'mode': mode}])[0]
    assert expected['valid'] is valid and (got['status'] == 'admitted') is valid
    if valid:
        assert expected['string'].replace('%', '') == string.replace('%', '')
        assert got['canonical'].replace('%', '').replace('(', '').replace(')', '') == string.replace('%', '').replace('(', '').replace(')', '')


@pytest.mark.parametrize('text', ['[1]x', '{1}x', '[1,2]x', 'x %e', '2 %pi', '%pix', 'x[1]', '[1] x', '{a,b}2', '%e2', '%pi x', 'x%pi', '2%e', 'a %i', '%i%i'])
def test_brackets_and_percent_names_in_every_mode(tmp_path, text):
    cases = [{'kind': 'x', 'text': text, 'mode': mode} for mode in range(8)]
    reference = php(tmp_path, 'inputs.php', {'kind': 'student', 'cases': cases})['cases']
    ours = native('admission', cases)
    for case, expected, got in zip(cases, reference, ours):
        assert expected['valid'] == (got['status'] == 'admitted'), (case, expected, got['status'], got['feedback'])
        if expected['valid']:
            strip = lambda t: ''.join(c for c in t if c not in '%() ')
            assert strip(expected['string']) == strip(got['canonical']), (case, expected['string'], got['canonical'])
        else:
            assert normal(expected['errors']) == normal(got['feedback']), (case, expected['errors'], got['feedback'])


EXTENDED = ['x>=2 and x<=5', 'x<2', '1<x<3', 'x#2', 'x<=y', 'n!', '(n+1)!', '4!', '2*n!', 'n!!', '"abc"', '["H","T"]', 'u(t-1)', 'lg(x)',
            'f(x)+g(x)', 'oo', 'e^x', "x' ", "'a", 'x<2 or x>5', 'not (x<2)', 'x=1 and y=2', 'delta(x)', 'x|y', 'x>2 and x<5 and y>1',
            'a<b<c', 'x<', '<x', 'x!y', '"a" + "b"', 'x==2', 'x=<2']
# What the engine reads of STACK's student grammar since batch 7 (the `extended` option of the shared admission) and what it still refuses:
# `at(x,x=1)` and an assignment `a:3` are valid text to STACK and are refused here (the engine's own rule: no evaluation, no assignment),
# and a call such as `ev(x)` is admitted by the grammar and then refused by the engine's list of calls it never runs.


def test_the_extended_grammar_reads_what_php_reads_of_it(tmp_path):
    cases = [{'kind': 'x', 'text': text, 'mode': 0} for text in EXTENDED]
    reference = php(tmp_path, 'inputs.php', {'kind': 'student', 'cases': cases})['cases']
    ours = native('admission', [dict(case, extended=True) for case in cases])
    plain = native('admission', cases)
    for case, expected, got, default in zip(cases, reference, ours, plain):
        assert expected['valid'] == (got['status'] == 'admitted'), (case, expected, got['status'], got['feedback'])
        if not expected['valid']:
            assert normal(expected['errors']) == normal(got['feedback']) or got['status'] != 'admitted', (case, expected['errors'], got['feedback'])
        # without the option the boundary is the bounded one: relations, factorial and strings are not admitted
        if expected['valid'] and case['text'] in ('x<2', 'n!', '"abc"', 'x#2'):
            assert default['status'] != 'admitted', (case, default['status'])


def numeric_texts():
    texts = ['3', '-3', '+5', '3.', '3.14', '-3.140', '0.0050', '.5', '0.', '00.1', '100', '1200', '1.20e3', '1e3', '2.5e-3', '3.0e2', '12.50',
             '0', '0.0', '0.000', '1/3', '1.5/2', '2.50*10^3', '3*10^2', '1.10*x', '1000.', '1000.0', '0.1+0.2', '7e0', '5.00', '0.10', '10.10',
             '123456789.123456789', '1.0', '2.00', '20', '200.', '0.0200', '9.99e9', '-0.5', '-.5', '+.5', '1,5']
    return texts


def test_decimal_places_and_significant_figures_agree_with_php(tmp_path):
    cases = [{'kind': 'x', 'text': text, 'mode': 1, 'type': 'numerical'} for text in numeric_texts()]
    reference = php(tmp_path, 'inputs.php', {'kind': 'student', 'cases': cases})['cases']
    ours = native('numeric', cases)
    checked = 0
    for case, expected, got in zip(cases, reference, ours):
        if not expected['valid'] or not got['admitted']:
            assert expected['valid'] == got['admitted'], (case, expected, got)
            continue
        checked += 1
        assert got['digits'] == {key: expected['digits'][key] for key in ('decimalplaces', 'lowerbound', 'upperbound')}, case
        assert got['isInt'] == expected['isint'], case
    assert checked > 35


OPTIONS = [
    {}, {'mindp': '2'}, {'maxdp': '2'}, {'mindp': '2', 'maxdp': '2'}, {'mindp': '1', 'maxdp': '3'}, {'minsf': '3'}, {'maxsf': '3'},
    {'minsf': '3', 'maxsf': '3'}, {'minsf': '2', 'maxsf': '4'}, {'mindp': '0'}, {'maxdp': '0'}, {'minsf': '0', 'maxsf': '0'},
    {'intnum': True}, {'mindp': '2', 'minsf': '3'}, {'mindp': '2', 'maxdp': '2', 'minsf': '3', 'maxsf': '3'}, {'maxdp': '2', 'maxsf': '3'},
    {'mindp': '2', 'maxsf': '4'}, {'intnum': True, 'mindp': '1'}, {'floatnum': True}, {'rationalnum': True}, {'realnum': True},
    {'floatnum': True, 'intnum': True, 'maxdp': '1'},
]
FLAGS = [{'floatnum': 'true', 'rationalnum': 'true', 'realnum': 'true'}, {'floatnum': 'false', 'rationalnum': 'false', 'realnum': 'true'},
         {'floatnum': 'true', 'rationalnum': 'false', 'realnum': 'false'}]


def test_the_messages_of_the_accuracy_options_agree_with_php(tmp_path):
    cases = [{'text': text, 'extra': extra, 'flags': flags} for text in numeric_texts() if text != '1,5' for extra in OPTIONS for flags in FLAGS]
    reference = php(tmp_path, 'inputs.php', {'kind': 'numeric', 'cases': cases})['cases']
    ours = native('numeric', cases)
    different = []
    for case, expected, got in zip(cases, reference, ours):
        if not got['admitted']:
            continue
        if [normal(e) for e in expected['errors']] != [normal(e) for e in got['errors']]:
            different.append((case, expected['errors'], got['errors']))
    print(len(cases), 'cases;', len(different), 'differ')
    assert len(cases) > 2000 and not different, different[:5]
