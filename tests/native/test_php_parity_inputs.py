"""STACK PHP parity (batch 5): the modes of `insertstars` and the accuracy options of a numerical input, against the pinned STACK.

PHP references (commit 3338304): stack/input/inputbase.class.php (validate_contents_filters, validation_display, validate_extra_options),
stack/input/factory.class.php (convert_legacy_insert_stars), stack/cas/parsingrules/ 402, 403, 406, 407, 410 (the filters that
insert stars), 030 (a trigonometric function and a space), 990, 991, 999 (what a mode lets through), 998 (the security check that
skips the products marked invalid), stack/maximaparser/ (the stars and the fixed spaces that the parser inserts) and
stack/cas/ast.container.silent.class.php (get_decimal_digits, is_int). The PHP side runs the unmodified classes
(tests/native/oracle/inputs.php, no CAS); the native side is the admission of the browser bundle of ctm-checkers
(oracle/inputs-js.mjs) and question-engine.js."""
import ast
import json
import os
from pathlib import Path
import random
import re
import subprocess
import sys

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
    verdict, string, message, user_function = [], [], [], 0
    for case, expected, got in zip(cases, reference, ours):
        admitted = got['status'] == 'admitted'
        if expected['valid'] != admitted:
            # The engine has no user functions (the grammar refuses f(x) as a call: its answer is "Function f is not allowed"). Nothing else
            # is skipped: the answers that PHP refuses as the power of a trigonometric function (025_no_trig_power) must be refused too.
            if expected['valid'] and got['feedback'].startswith('Function '):
                user_function += 1
            else:
                verdict.append((case, expected.get('string') or expected['errors'], got['canonical'] or got['feedback']))
        elif admitted:
            strip = lambda text: ''.join(c for c in text if c not in '%() ')
            if strip(expected['string']) != strip(got['canonical']):
                string.append((case, expected['string'], got['canonical']))
        elif normal(expected['errors']) != normal(got['feedback']):
            message.append((case, expected['errors'], got['feedback']))
    report = 'verdict %d, string %d, message %d of %d (user functions %d)' % (
        len(verdict), len(string), len(message), len(cases), user_function)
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
# `at(x,x=1)` is valid text to STACK's student policy (its security map lists `at` for teachers; a name of at most two characters is open
# to a student) and an assignment `a:3` is valid text to STACK; both are refused here (the engine's own rule: no evaluation, no
# assignment, and a list of short calls it never runs). A call such as `ev(x)` is admitted by the grammar and then refused by that list.
# The answers that STACK refuses are compared message by message. These are the ones whose message differs, and why: the messages of the
# shared admission's parser for text that is not an expression at all name the character or the missing part, where STACK's parser lists
# what it expected; the shared admission serves other checkers, whose answers it reads in the same way.
KNOWN_MESSAGE_DIFFERENCES = {
    'x|y': ('Unknown operator: |.', "Unexpected character '|' (U+007C) at position 1"),
    'x<': ("'", 'Expected an expression'),
    '<x': ('Expected "(", "[", "{", "|", "ATOM", "PREFIX_OP", received "', 'Expected an expression'),
    'x!y': ('You seem to be missing * characters. Perhaps you meant to type x!*y.', 'Unexpected trailing text'),
    'x==2': ('Unknown operator: ==.', 'Expected an expression'),
    'x=<2': ('Non-strict inequalities e.g. \\( \\leq \\) or \\( \\geq \\) must be entered as =. You have =', 'Expected an expression'),
}


def test_the_extended_grammar_reads_what_php_reads_of_it(tmp_path):
    cases = [{'kind': 'x', 'text': text, 'mode': 0} for text in EXTENDED]
    reference = php(tmp_path, 'inputs.php', {'kind': 'student', 'cases': cases})['cases']
    ours = native('admission', [dict(case, extended=True) for case in cases])
    plain = native('admission', cases)
    for case, expected, got, default in zip(cases, reference, ours, plain):
        assert expected['valid'] == (got['status'] == 'admitted'), (case, expected, got['status'], got['feedback'])
        if not expected['valid']:
            known = KNOWN_MESSAGE_DIFFERENCES.get(case['text'])
            if known:
                # a named difference stays exactly what is recorded: if it closes or moves, the record has to follow
                assert (normal(expected['errors']), normal(got['feedback'])) == known, (case, expected['errors'], got['feedback'])
            else:
                assert normal(expected['errors']) == normal(got['feedback']), (case, expected['errors'], got['feedback'])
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


STRINGS = ['a</b', 'x $$ y', '<script>alert(1)</script>', '<ScRiPt src=x>', 'say \\[ a \\] \\( b \\)', 'a onclick=b', 'onerror = 1', 'href=x', 'SRC =y',
           '<!-- c -->', 'a/>b', '<div>', '</DIV>', '<style>', '</Style>', '<IFRAME>', '</iframe>', 'a"b', 'a\\b', 'a\\[b', 'plain', 'caf\u00e9 \u00e9',
           'on click =', 'onload=1 src =2 href = 3', '$$ x $$', '\\\\[', 'a\\"<script', 'one</two></three>']


def test_the_strings_of_a_students_answer_are_rewritten_as_php_rewrites_them(tmp_path):
    """STACK's filter 997_string_security (stack_string_sanitise) on the strings of a student's answer: a text input's value and a string
    literal in an expression (a `</`, a `$$`, a `<script`, an attribute such as onclick=) are broken before the answer is shown."""
    def literal(text):
        return '"' + text.replace('\\', '\\\\').replace('"', '\\"') + '"'
    cases = [{'kind': 'x', 'text': literal(text), 'mode': 0} for text in STRINGS]
    reference = php(tmp_path, 'inputs.php', {'kind': 'student', 'cases': cases})['cases']
    ours = native('strings', [{'text': text, 'literal': literal(text)} for text in STRINGS])
    for text, expected, got in zip(STRINGS, reference, ours):
        assert expected['valid'], (text, expected)
        assert got['text'] == expected['string'], (text, expected['string'], got['text'])
        if text.isascii():
            assert got['expression'] == expected['string'], (text, expected['string'], got['expression'])
        else:
            # known difference: the shared admission refuses a character outside ASCII, in a string literal as anywhere in an expression
            assert got['expression'] is None and 'CAS commands may not contain the following characters' in got['feedback'], got
    # the answers that the page would otherwise take as markup or as a MathJax delimiter
    shown = ' '.join(got['text'] for got in ours)
    for danger in ('</', '$$', '<script', '<div', '<style', '<iframe', '<!--', 'onclick=', 'href='):
        assert danger not in shown.lower(), danger


def test_every_name_that_a_learner_may_call_is_one_that_stacks_student_policy_allows(tmp_path):
    """M4 of the batch 7 review: the names of the calls that the engine runs for a learner (the extended grammar of the admission and
    `learnerSource`) against the call policy of the pinned STACK (cassecurity::is_allowed_to_call for a student: the security map, the
    names of at most two characters, `In`). No name may be callable here and refused there; the other direction is the engine's
    own smaller list (the names that it never runs, the unsafe words, the eight short calls without a vetted meaning)."""
    import string
    security = json.loads((STACK / 'stack/cas/security-map.json').read_text())
    short = [a + b for a in string.ascii_letters for b in ['', *string.ascii_letters + string.digits + '_']]
    names = sorted({*security, *short, 'In', 'lg', 'ln', 'JF', 'ev', 'at', 'is', 'go'})
    names = [name for name in names if re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*', name)]
    cases = [{'name': name} for name in names]
    ours = native('callable', cases)
    # STACK's security check reads the second argument of the functions that take a function (map, ...): a call with two arguments is asked
    reference = php(tmp_path, 'inputs.php', {'kind': 'student', 'cases': [{'kind': 'x', 'text': name + '(1,1)', 'mode': 0} for name in names]})['cases']
    engine = {name for name, ok in zip(names, ours) if ok}
    stack = {name for name, row in zip(names, reference) if row['valid']}
    print(len(names), 'names; the engine runs', len(engine), '; the student policy of STACK allows', len(stack))
    assert engine and len(engine) > 100
    assert not engine - stack, sorted(engine - stack)
    # the names of the security map's function:'s' that the engine does not run are the unsafe words and the unvetted short calls
    assert engine >= {'sin', 'cos', 'log', 'sqrt', 'abs', 'gcd', 'matrix'}
    assert not engine & {'In', 'gramschmidt_unsafe', 'at', 'ev', 'go', 'cv', 'dv', 'ed', 'mi', 'is'}


TRIG_POWER_TEXTS = ['sin^2(x)', 'sin^-2(x)', '2sin^2(x)', '3 sin^2(x)', 'sin^y(x)', 'x^sin^y(x)', 'cos^2(x)+tan^2(x)', 'cos^2(x)+cos^2(y)', 'sin^2(x)+1',
                    'sin^2(x)=1-cos^2(x)', 'sinh^2(x)', 'sec^2(x)', 'sin^2(x)/y', 'sin^2(x)^2', 'sin^2(x)*y', 'sin^(2)(x)', 'sin^2 (x)', 'sin^y(x)^2',
                    'sin^y(x)(z)', 'sin^y(x) (z)', 'sin^y(x)!', 'sin^y(x) and z', 'not sin^2(x)', 'not sin^y(x)', 'sin**2(x)', 'sin**y(x)',
                    'a^sin^2(x)', 'a^b^sin^2(x)', '(a+sin)^2(x)', 'sin(x)^2', 'sin^y+1', 'sin^y*(x)', '2(x)', 'sin^2(x)+cos x', 'cos x+sin^2(x)', 'sin[1]^2(x)', 'sin [1]^2(x)', 'sin[x]^2(x)', 'sin[1]^y(x)',
                    'sin^(cos^y(x))^2(z)']


def test_the_power_of_a_trigonometric_function_agrees_with_php_in_every_mode(tmp_path):
    """The filter 025_no_trig_power: the verdict and the message of every text and every mode are PHP's (nothing is skipped)."""
    cases = [{'kind': 'x', 'text': text, 'mode': mode, 'extended': True} for text in TRIG_POWER_TEXTS for mode in range(8)]
    reference = php(tmp_path, 'inputs.php', {'kind': 'student', 'cases': cases})['cases']
    ours = native('admission', cases)
    refused = 0
    for case, expected, got in zip(cases, reference, ours):
        if expected['valid'] and got['feedback'].startswith('Function '):
            continue                                # the one known limit of the sweep above: the grammar has no user functions
        assert expected['valid'] == (got['status'] == 'admitted'), (case, expected, got['status'], got['feedback'])
        if not expected['valid'] and 'power of a trig function' in expected['errors']:
            refused += 1
            # The sentences about the trigonometric functions, in their order, are PHP's (the other messages are compared by the sweep above).
            sentences = lambda text: re.findall(r'You cannot take a power of a trig function by writing \w+\^\.', normal(text))
            assert sentences(expected['errors']) == sentences(got['feedback']), (case, expected['errors'], got['feedback'])
            assert normal(expected['errors']).split('You cannot take a power')[1:] == normal(got['feedback']).split('You cannot take a power')[1:], (case, expected['errors'], got['feedback'])
    assert refused > 100


PYTHON_READER = r"""
import json, sys
sys.path[:0] = sys.argv[1:]                              # the wheels of the build under test, before any copy of ctm_checkers that the interpreter has
from ctm_checkers.stack import engine, expressions
out = []
for case in json.load(sys.stdin):
    try:
        engine._parse_answer({'insertstars': case['mode'], 'allowwords': []}, case['text'], {}, {'prts': []})
        out.append(['admitted', ''])
    except expressions.InvalidAnswer as error:
        out.append(['invalid', str(error)])
    except expressions.Unsupported as error:
        out.append(['unsupported', str(error)])
print(json.dumps(out))
"""


def python_reader(cases):
    """The verdict and the message of the Python reader (ctm_checkers.stack.engine._parse_answer, which answers a learner of a `cas: sympy` card) for each case."""
    descriptor = json.loads((Path(FOLDER) / 'checkers.json').read_text())
    wheels = [str(Path(FOLDER) / descriptor['wheel']), str(Path(FOLDER) / descriptor['parts']['stack']['wheel'])]
    out = subprocess.run([sys.executable, '-I', '-c', PYTHON_READER, *wheels], input=json.dumps(cases), capture_output=True, text=True, timeout=600)
    assert out.returncode == 0, out.stderr[-3000:]
    return json.loads(out.stdout)


# PHP admits these (text, insertstars) and the Python reader refuses them: a name followed by a bracket in the modes that split a name into letters, and the factorial.
KNOWN_PYTHON_REFUSALS = {
    ('3  x(sin/ h2)', 5), ('ab(pix)', 2), ('ab(pix)', 5),
    ('not sin^y(x)', 2), ('not sin^y(x)', 5), ('sin**y(x)', 2),
    ('sin**y(x)', 5), ('sin[1]^y(x)', 2), ('sin[1]^y(x)', 5),
    ('sin^y(x) and z', 2), ('sin^y(x) and z', 5), ('sin^y(x)(z)', 2),
    ('sin^y(x)(z)', 5), ('sin^y(x)**2', 2), ('sin^y(x)**2', 5),
    ('sin^y(x)[1]', 2), ('sin^y(x)[1]', 5), ('sin^y(x)^2', 2),
    ('sin^y(x)^2', 5), ('x2 t(abc* 2)', 5),
    ('sin^y(x)!', 2), ('sin^y(x)!', 5), ('sin^y(x)!', 7)}


PYTHON_EXTENDED = ['sin**2(x)', 'sin**y(x)', 'not sin^2(x)', 'not sin^y(x)', 'sin^y(x)(z)', 'sin^y(x)[1]', 'sin^y(x)^2', 'sin^y(x)**2', 'sin^y(x) and z']


def test_the_python_reader_agrees_with_php_on_what_it_reads(tmp_path):
    """The Python reader answers the learners of `cas: sympy` cards, so its verdict and its messages are PHP's too, over the same answers and every mode as the
    native sweep above. The verdict of every case is compared. The messages of the cases that both refuse are compared in two parts only: the sentences about the power of a
    trigonometric function and the text with the stars that the reader inserted (`Perhaps you meant to type ...`); the other messages are not (the Python reader and the PHP CAS
    each give messages about forbidden names, or about the brackets that follow a trigonometric function, that the other does not).
    The one known difference of the verdict is listed below, case by case (KNOWN_PYTHON_REFUSALS): PHP admits these answers and the Python reader refuses them. In the modes that split a
    name into letters (insertstars 2 and 5) a name followed by a bracket (`ab(pix)`, `sin^y(x)^2`: y is followed by the bracket) is read by PHP as the product of the letters and the
    bracket, and the Python grammar reads it as the call of a function that it does not know (`Function ab is not allowed`); and the grammar has no token for `!`
    (`sin^y(x)!`). The test fails when a case leaves the list or enters it."""
    texts = sorted(set(student_texts(300) + TRIG_POWER_TEXTS + PYTHON_EXTENDED))
    cases = [{'kind': 'x', 'text': text, 'mode': mode} for text in texts for mode in range(8)]
    reference = php(tmp_path, 'inputs.php', {'kind': 'student', 'cases': cases})['cases']
    ours = python_reader(cases)
    compared = refused = hinted = 0
    squash = lambda text: ''.join(normal(text).split())
    sentences = lambda text: re.findall(r'You cannot take a power of a trig function by writing \w+\^\.', normal(text))
    hints = lambda text: re.findall(r'Perhaps you meant to type (.*?)\.(?= [A-Z]|$)', normal(text))     # the text with the stars that the reader inserted
    differences = set()
    for case, expected, (status, message) in zip(cases, reference, ours):
        assert status != 'unsupported', (case, message)
        if expected['valid'] and status == 'invalid':
            assert message.startswith(('Function ', 'Unexpected character')), (case, message)
            differences.add((case['text'], case['mode']))                   # the known difference of the verdict, case by case
            continue
        assert expected['valid'] == (status == 'admitted'), (case, expected, status, message)
        compared += 1
        if status == 'invalid' and message.startswith(('Function ', 'Unexpected character')):
            continue                                     # both refuse; this message of the Python reader has no counterpart in PHP's
        if status == 'admitted':
            continue
        assert sentences(expected['errors']) == sentences(message), (case, expected['errors'], message)
        refused += 'power of a trig function' in expected['errors']
        hinted += bool(hints(expected['errors']))
        assert [squash(h) for h in hints(expected['errors'])] == [squash(h) for h in hints(message)], (case, expected['errors'], message)
    assert differences == KNOWN_PYTHON_REFUSALS, (sorted(differences - KNOWN_PYTHON_REFUSALS), sorted(KNOWN_PYTHON_REFUSALS - differences))
    assert compared > 2500 and refused > 100 and hinted > 100, (compared, refused, hinted)


def test_no_php_parity_test_skips_the_power_of_a_trigonometric_function():
    """The class must stay inside the comparison: a counter, a skip or an exemption for it in a parity test is a failure.

    Three checks. The lines: a counter of the class, or a line that names its message and skips, continues, filters or exempts (a rule that says `in was`, a `.find(...)` of the
    message). The filters: a pattern, a membership test or a string method with the name of sin, cos or tan in its text (a pre-filter of the generated lines). The places: the message of the class is written only in the tests that compare it with PHP's, whatever a line says, so that an exemption in any other
    syntax, in any other function or at the top of a module, is found."""
    marker = 'power of a trig' + ' function'                       # (spelled in pieces so that this test does not find itself)
    counter = 'trig_' + 'power'
    comparisons = {'test_the_power_of_a_trigonometric_function_agrees_with_php_in_every_mode', 'test_the_python_reader_agrees_with_php_on_what_it_reads',
                   'test_the_direction_check_sees_a_line_that_native_accepts_and_stack_refuses'}
    names = '(?<![A-Za-z])(' + 'sin|cos|tan' + ')'                    # (in pieces, like the marker)
    named = re.compile(names + '(?![A-Za-z])')
    powered = re.compile(names + r'\s*(\^|\*\*|\\\^)')
    skipping = re.compile(r'not in expected|continue|limits\[|lambda[^:]*:.*\sin\s|\bin was\b|\.find\(|\.index\(|\.count\(|\bpass\b')
    found = []
    for path in sorted(HERE.glob('test_php_parity*.py')):
        source = path.read_text(encoding='utf-8')
        for number, line in enumerate(source.splitlines(), 1):
            if re.search(r'\b' + counter + r'\b', line) or (marker in line and skipping.search(line)):
                found.append((path.name, number, line.strip()))
        tree = ast.parse(source)
        inside = {id(node): function.name for function in ast.walk(tree) if isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)) for node in ast.walk(function)}
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and marker in node.value and inside.get(id(node)) not in comparisons:
                found.append((path.name, node.lineno, 'the message of the class is written outside the tests that compare it with PHP: ' + repr(inside.get(id(node)))))
        # a pre-filter of the generated lines by the name of the functions (`re.search(r'(sin|cos|tan)\^', text)`, `'sin^' in text`, `text.find('cos**')`), whatever the line says
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) and node.func.value.id == 're':
                values, pattern = [a.value for a in node.args if isinstance(a, ast.Constant) and isinstance(a.value, str)], named              # a pattern with the name
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in {'find', 'index', 'count', 'startswith', 'endswith', 'replace', 'split', 'partition'}:
                values, pattern = [a.value for a in node.args if isinstance(a, ast.Constant) and isinstance(a.value, str)], powered     # a text with the name and a power
            elif isinstance(node, ast.Compare) and any(isinstance(op, (ast.In, ast.NotIn)) for op in node.ops):
                values, pattern = [a.value for a in [node.left, *node.comparators] if isinstance(a, ast.Constant) and isinstance(a.value, str)], powered
            else:
                continue
            if any(pattern.search(re.sub(r'\\.', ' ', value)) for value in values):
                found.append((path.name, node.lineno, 'a filter on the name of a trigonometric function'))
    assert not found, found
