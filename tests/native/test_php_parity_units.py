"""STACK PHP parity (batch 8): the units input and the units answer tests, against the pinned STACK.

PHP references (commit 3338304): stack/input/units/units.class.php (the options, the validation method `units` or `unitsnegpow`, forbidFloats
always false), stack/input/inputbase.class.php (validate_contents_filters: the filter 210 for the number and units inputs;
validate_student_response, validation_display: the accuracy messages come first), stack/cas/ast.container.class.php (the validation command),
stack/cas/casstring.units.class.php and cassecurity.class.php (the units that are readable), stack/cas/parsingrules/ 210, 410 and 998,
stack/question.php (a question with a units input or a Units* node declares the SI units, and its inputs read them unless they say `nounits`),
stack/maxima/stackunits.mac (stack_validate_units, run unchanged), tests/input_units_test.php (STACK's own tests of the input).

The admission of an answer is compared with the unmodified PHP classes (tests/native/oracle/inputs.php, no CAS). The tests of
tests/input_units_test.php are read out of that file by tests/native/oracle/units-expectations.php, which runs the test methods against recording
stand-ins (no Moodle, no CAS) and keeps every assertion about the state of the input: status, interpreted answer, displayed answer, errors and
variables. The native engine (runtime-v3 with STACK's Maxima library, run unchanged) is asked the same questions."""
import gzip
import json
import os
from pathlib import Path
import random
import re
import subprocess
import tempfile

import pytest

from test_php_parity_batch3 import FOLDER, php, needs_php, needs_runtime, STACK
from test_php_parity_engine import make, input_xml, prt_xml, run
from test_php_parity_inputs import native, normal, needs_bundle

HERE = Path(__file__).resolve().parent
EXPECTATIONS = HERE / 'input-units-php-expectations.json.gz'
pytestmark = [needs_php, needs_bundle]


def expectations():
    with gzip.open(EXPECTATIONS, 'rt', encoding='utf-8') as stream:
        return json.load(stream)


@needs_php
def test_the_expectations_are_the_ones_of_stacks_own_test_file(tmp_path):
    out = subprocess.run(['php', str(HERE / 'oracle/units-expectations.php'), str(STACK / 'tests/input_units_test.php'), str(tmp_path)],
                         capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr[-2000:]
    assert json.loads(json.dumps(json.loads(out.stdout), sort_keys=True)) == json.loads(json.dumps(expectations(), sort_keys=True))
    assert len(expectations()) == 94


# ---- admission: the filters 210, 402, 403, 410 and 998 with a units security -----------------------------------------------------

NUMBERS = ['9.81', '3', '0.5', '2.50', '10', '100', '523.2', '1', '0']
UNITS = ['m', 's', 'kg', 'mol', 'N', 'Pa', 'kPa', 'mmHg', 'hz', 'Hz', 'mols', 'moles', 'PA', 'Kg', 'KG', 'mS', 'MM', 'cal', 'Cal', 'torr', 'Torr',
         'day', 'days', 'hr', 'h', 'mi', 'ft', 'deg', 'rad', 'radian', 'amu', 'Da', 'ohm', 'Omega', 'x', 'y', 'foo', 'ta', 'V', 'A', 'K', 'uF', 'mu', 'ms',
         'min', 'dB', 'B', 'b', 'M', 'ml', 'L', 'l', 'kWh', 'kW', 'mm', 'cm']
OPERATORS = ['*', '/', '^', '', ' ', '+', '-', ' * ', '  ']


def answers(count, seed):
    rng = random.Random(seed)

    def piece():
        roll = rng.random()
        if roll < .35:
            return rng.choice(NUMBERS)
        if roll < .8:
            return rng.choice(UNITS)
        if roll < .85:
            return '10^' + rng.choice(['2', '-3', '(2)', 'n'])
        if roll < .9:
            return '(' + rng.choice(UNITS) + rng.choice(['*', '/']) + rng.choice(UNITS) + ')'
        return rng.choice(['x10', 'x', 'sin(2)', 'pi', 'e', '%pi', 'x*10^2', 'x 10^2'])

    def text():
        out = piece()
        for _ in range(rng.choice([1, 2, 2, 3, 3, 4, 5]) - 1):
            following, operator = piece(), rng.choice(OPERATORS)
            if operator in ('', ' ', '  ') and out[-1].isdigit() and following[0] in '.0123456789':
                operator = '*'
            out += operator + following
        return out
    return sorted({text() for _ in range(count)})


def known_difference(case, message):
    """What the shared parser is known to say differently (each is an invalid answer on both sides, or a lexer difference that the tests list).
    The verdict is compared by sort_rows before this is asked: only a row that STACK accepts and the native admission refuses can be skipped."""
    text = case['text']
    # The grammar of the engine says "Unexpected trailing text" for a name that ends in digits before a float in the modes that insert stars (STACK
    # accepts it there); the modes that do not insert stars say what STACK says (the missing star), except where STACK finds a space first (both refuse,
    # and the text of the space message shows the answer with the star that STACK has put before the point).
    if message.startswith('Unexpected trailing') or message.startswith('Function '):
        return True
    return bool(re.search(r'[A-Za-z]\d+\.\d', text)) and message.startswith(('You seem to be missing * characters', 'Illegal spaces'))


def spaces_not_accepted(case):
    """Modes 1 and 2 do not accept spaces: STACK's security check does not look inside the product that a fixed space marked invalid, so it says less."""
    return case['mode'] in (1, 2)


def select(tmp_path, cases):
    """Compare the admission of the native input with the unmodified PHP classes and sort the rows: `agree` (the verdict and the message, or the
    message of a valid answer, are the same), `skipped` (STACK accepts, the native admission refuses: a lexer difference that known_difference
    lists, and the rows of the modes that do not accept spaces where the native message says more) and `problems` (everything else; the native
    admission must never accept what STACK refuses)."""
    reference = php(tmp_path, 'inputs.php', {'kind': 'student', 'cases': cases})['cases']
    return sort_rows(cases, reference, native('admission', cases))


def sort_rows(cases, reference, ours):
    agree, skipped, problems = [], [], []
    for case, expected, got in zip(cases, reference, ours):
        admitted = got['status'] == 'admitted'
        shown = got['canonical'] or got['feedback']
        row = [case['text'], case['mode'], expected['valid'], normal(expected['errors'])]
        if expected['valid'] != admitted:
            # Only a row that STACK accepts and the native admission refuses may be skipped (a lexer difference); the native admission never accepts
            # what STACK refuses.
            if expected['valid'] and not admitted and known_difference(case, shown):
                skipped.append(row + [normal(got['feedback'])])
            else:
                problems.append((case['text'], case['mode'], expected['valid'], expected.get('string') or expected['errors'], shown))
        elif admitted and normal(expected['errors']) != normal(got['notice']):
            problems.append((case['text'], case['mode'], normal(expected['errors']), normal(got['notice'])))
        elif not admitted and normal(expected['errors']) != normal(got['feedback']):
            if known_difference(case, got['feedback']) or spaces_not_accepted(case) and normal(got['feedback']).startswith(normal(expected['errors'])):
                skipped.append(row + [normal(got['feedback'])])
            else:
                problems.append((case['text'], case['mode'], normal(expected['errors']), normal(got['feedback'])))
        else:
            agree.append(row)
    return agree, skipped, problems


def test_the_admission_of_a_units_answer_agrees_with_php(tmp_path):
    cases = [{'kind': 'x', 'text': text, 'mode': mode, 'type': 'units'} for text in answers(1200, 20261211) for mode in (0, 1, 5)]
    agree, skipped, problems = select(tmp_path, cases)
    assert not problems, problems[:5]
    assert len(agree) > 3000 and len(skipped) < len(agree) / 10, (len(agree), len(skipped))
    # a row that is skipped is one that STACK accepts and the native admission refuses, or one that both refuse with another text: the native admission
    # gives a message for every one of them
    assert all(row[4] for row in skipped), [row for row in skipped if not row[4]][:3]


def test_the_skip_filter_never_hides_an_answer_that_the_native_admission_accepts_and_stack_refuses():
    # The rows of a lexer difference ("Unexpected trailing text", a name that ends in digits before a float) may be skipped when STACK accepts them.
    # The same rows with the verdicts the other way round (STACK refuses, the native admission accepts) are problems, whatever the answer looks like.
    case = {'text': 'x10.5*m', 'mode': 0}
    refused = {'status': 'invalid', 'canonical': None, 'feedback': 'Unexpected trailing text', 'notice': ''}
    accepted = {'status': 'admitted', 'canonical': 'x10.5*m', 'feedback': '', 'notice': ''}
    valid, invalid = {'valid': True, 'errors': ''}, {'valid': False, 'errors': 'some message'}
    agree, skipped, problems = sort_rows([case], [valid], [refused])
    assert (len(agree), len(skipped), len(problems)) == (0, 1, 0)
    agree, skipped, problems = sort_rows([case], [invalid], [accepted])
    assert (len(agree), len(skipped), len(problems)) == (0, 0, 1)
    # a message that a valid answer carries is compared too
    agree, skipped, problems = sort_rows([case], [{'valid': True, 'errors': 'a notice'}], [accepted])
    assert len(problems) == 1


def test_a_name_that_ends_in_digits_before_a_decimal_point_is_not_read_as_a_number(tmp_path):
    # STACK reads ms0.5 as the name ms0 and the number .5 (m*s*0*.5 once the name is split), so a decimal point after the digits of a name makes no
    # number of its last digit. The native admission once accepted it in the modes that split the name (insertstars 2 and 5) and read m*s*0.5. With a
    # space elsewhere in the answer, STACK refuses it in the mode 2.
    texts = ['ms0.5', 'ab2.5', 'x1.5', '9.81 * ms0.5', '1 + ms0.5', 'a * ms0.5', 'hr/10 * moles9.81']
    cases = [{'kind': 'x', 'text': text, 'mode': mode, 'type': kind} for text in texts for mode in range(6) for kind in ('units', 'algebraic')]
    agree, skipped, problems = select(tmp_path, cases)
    assert not problems, problems[:5]
    ours = native('admission', cases)
    assert all(got['status'] != 'admitted' for case, got in zip(cases, ours) if re.search(r'[A-Za-z]\d+\.\d', case['text']))


def test_the_verdicts_for_a_name_with_digits_before_a_decimal_point_are_listed_for_every_input(tmp_path):
    # The rule is the one of every input, not only of the units input. It is compared here row by row, nothing is skipped without a look at the verdict:
    # the modes that insert stars (insertstars 1, 2, 4 and 5) are a verdict difference (STACK accepts, the native admission refuses with the trailing text);
    # the modes that do not (0 and 3) say what STACK says, the missing star, with the same text and the same suggestion.
    texts = ['x2.5', 'a1.5b', 'f1.5(x)', 'x2.5*y', 'ms0.5']
    cases = [{'kind': 'x', 'text': text, 'mode': mode, 'type': kind} for text in texts for mode in range(6) for kind in ('units', 'algebraic')]
    reference = php(tmp_path, 'inputs.php', {'kind': 'student', 'cases': cases})['cases']
    ours = native('admission', cases)
    seen = {'difference': 0, 'same': 0}
    for case, expected, got in zip(cases, reference, ours):
        assert got['status'] != 'admitted', (case, got)
        if case['mode'] in (0, 3):
            assert not expected['valid'] and normal(expected['errors']) == normal(got['feedback']), (case, expected['errors'], got['feedback'])
            assert normal(got['feedback']).startswith('You seem to be missing * characters. Perhaps you meant to type'), case
            seen['same'] += 1
        elif expected['valid']:
            assert normal(got['feedback']) == 'Unexpected trailing text', (case, got['feedback'])
            seen['difference'] += 1
        else:
            # STACK refuses it for another reason (a word that is no unit): the verdicts agree
            assert case['type'] == 'units', (case, expected)
    assert seen['same'] == 20 and seen['difference'] >= 28, seen
    assert all(expected['valid'] for case, expected in zip(cases, reference) if case['type'] == 'algebraic' and case['mode'] not in (0, 3))


def test_forbidden_and_allowed_words_question_names_and_a_unit_in_the_answer_agree_with_php(tmp_path):
    # The words that a units input forbids and allows, the names that the question defines and the option nounits, with a unit written in the answer: the
    # verdict and the message are compared with the reference classes.
    cases = []
    for text in ['m', '3*m', 'km', '3*km', 'kg', 's', 'mol', 'Hz', 'm/s', '3*kg*m/s^2']:
        for options in [{'forbid': 'm, kg, Hz'}, {'allow': 'm'}, {'keys': ['m', 'km', 's']}, {'forbid': 'km'}, {}]:
            cases.append({'kind': 'x', 'text': text, 'mode': 0, 'type': 'units', **options})
        cases.append({'kind': 'x', 'text': text, 'mode': 0, 'type': 'algebraic', 'units': True, 'nounits': True})
    reference = php(tmp_path, 'inputs.php', {'kind': 'student', 'cases': cases})['cases']
    # the native side takes the forbidden words as a list and the keys as the names of the question
    given = [{**case, 'forbidden': [w.strip() for w in case.get('forbid', '').split(',') if w.strip()],
              'allowed': [w.strip() for w in case.get('allow', '').split(',') if w.strip()], 'authors': case.get('keys', [])} for case in cases]
    ours = native('admission', given)
    for case, expected, got in zip(cases, reference, ours):
        assert expected['valid'] == (got['status'] == 'admitted'), (case, expected, got)
        assert normal(expected['errors']) == normal(got['feedback'] or got['notice']), (case, expected['errors'], got)
    # the cases do change the verdict (the forbidden words are refused, the others are read), so the comparison above checks something
    refused = {(c['text'], tuple(c.get('forbid', '').split(','))) for c, e in zip(cases, reference) if not e['valid'] and c.get('forbid')}
    assert ('m', ('m', ' kg', ' Hz')) in refused and ('km', ('m', ' kg', ' Hz')) not in refused
    assert [e['valid'] for c, e in zip(cases, reference) if c['text'] == 'm' and c.get('keys')] == [True]


def test_the_letter_x_as_a_multiplication_sign_follows_the_filter_210(tmp_path):
    # The filter marks x*10^k*? and x*10^k/? and x*10^k, and every name x10; the division chain nests to the left (a/b/c is (a/b)/c),
    # a product to the right, so x*10^2/m/s has no power of ten as the second factor of its first product and is let through.
    texts = ['523.2 x 10^2 m', '523.2x10^2m', '523.2 x 10^2 m/s', '523.2 x 10^2/m', '523.2*x*10^2/m/s', '523.2*x*10^2/m/s/h', '523.2*x*10^2/m*s', '523.2*x*10^2*m/s',
             '3*x10', '3 x10 m', 'x10', 'x10*m', 'x10^2*m', '5*x10*m', '3 x10^2 m', '3*x*10^n*m', '3*x*10^2', '3*x*(10^2)*m', '3*x*100*m', '2*x*10^2+m', '2*x*10^2*m+x10', '2 x10 x*10^2']
    cases = [{'kind': 'x', 'text': text, 'mode': mode, 'type': 'units'} for text in texts for mode in (0, 2, 5)]
    reference = php(tmp_path, 'inputs.php', {'kind': 'student', 'cases': cases})['cases']
    ours = native('admission', cases)
    for case, expected, got in zip(cases, reference, ours):
        assert expected['valid'] == (got['status'] == 'admitted'), (case, expected, got)
        # The message is compared on a valid answer too: the filter 410 splits the name x10 and the answer stays valid, with the message.
        assert normal(expected['errors']) == normal(got['feedback'] or got['notice']), (case, expected['errors'], got)
    # the first answer is refused with STACK's message, and the filter does refuse a good part of the list (the verdicts above equal STACK's)
    assert 'multiplication sign' in ours[0]['feedback']
    assert sum('multiplication sign' in got['feedback'] for got in ours) >= 15, [got['feedback'] for got in ours]


def test_a_number_input_applies_the_filter_210_as_well(tmp_path):
    cases = [{'kind': 'x', 'text': text, 'mode': 5, 'type': 'numerical'} for text in ['x10', '3*x*10^2', '3 x 10^2', '3*10^2', 'x']]
    reference = php(tmp_path, 'inputs.php', {'kind': 'student', 'cases': cases})['cases']
    ours = native('admission', cases)
    for case, expected, got in zip(cases, reference, ours):
        assert expected['valid'] == (got['status'] == 'admitted'), (case, expected, got)
        assert normal(expected['errors']) == normal(got['feedback'] or got['notice']), (case, expected['errors'], got)


# ---- the engine on the units input -------------------------------------------------------------------------------------------------

def field(row, name):
    item = row['expect'].get(name)
    return None if item is None else item['value']


def squeeze(text):
    return re.sub(r'\s+', '', text or '')


def mapping(value):
    # PHP writes an empty array as []
    return value if isinstance(value, dict) else {}


def zero_teacher(row):
    # The tests of STACK hand the text of the teacher's answer to the validation as it is; a question evaluates the teacher's answer with
    # its own simplification first, which would turn 0*s into 0 (an answer without units). Those questions do not simplify.
    return re.match(r'-?0(\.0*)?\*', row['teacher']) is not None


def group_key(row):
    options = mapping(row['options'])
    return (tuple(row['security']['keys']), options.get('simplify', True) is not False and not zero_teacher(row), json.dumps(options.get('decimals')))


# What the native engine says less or otherwise than STACK, for an answer that is invalid in both:
# - an answer with a plus-or-minus sign: the admission of the native input refuses `+-` before Maxima reads it (STACK reads it and the units code says that the error bounds are
#   not valid), so the display, the variables and the message differ;
# - an answer that the filter 210 marks and the filter 410 splits (x10 into x and 10): STACK keeps the message of the filter and goes on to ask Maxima, whose message follows
#   it; the native engine gives one of the two messages (the verdict is the same: the split leaves a variable x in the answer).
KNOWN_DIFFERENCES = {('test_validate_student_response_display_errors1', '9.81+-0.01m/s^2'): {'display', 'lvars', 'errors'},
                     ('test_validate_student_response_10x', '9.34x10^3.4'): {'errors'}}


def compare_rows(tmp_path):
    rows = [r for r in expectations() if 'expect' in r]
    groups = {}
    for row in rows:
        groups.setdefault(group_key(row), []).append(row)
    problems, compared = [], 0
    chunks = []
    for (keys, simplify, decimals), members in groups.items():
        if decimals != 'null':
            continue            # question option decimals: refused by the build (checked below)
        # a question holds at most 32 inputs
        chunks.extend((keys, simplify, members[at:at + 28]) for at in range(0, len(members), 28))
    for keys, simplify, members in chunks:
        inputs, prts, scenarios, wanted = [], [], [], []
        for index, row in enumerate(members):
            parameters = mapping(row['parameters'])
            if parameters.get('options') == 'mul':
                continue        # an option that STACK's input does not have (the constructor would refuse it); the test sets it after the construction
            name = 'i%d' % index
            options = parameters.get('options', '')
            extra = dict(insertstars=str(parameters.get('insertStars', 0)), mustverify='0', showvalidation='1', options=options, requirelowestterms='1')
            if parameters.get('sameType') is True:
                extra['checkanswertype'] = '1'
            inputs.append(input_xml(name, row['teacher'], type='units', **extra))
            prts.append(prt_xml('p%d' % index, name, row['teacher'], test='AlgEquiv'))
            scenarios.append({'op': 'validate', 'answers': {name: row['answers']['sans1']}, 'options': {'acceptValid': True}})
            wanted.append((name, row))
        variables = ''.join('%s:%s;' % (key, 5 + n) for n, key in enumerate(keys))
        xml = make(inputs, prts, variables=variables, simplify='1' if simplify else '0')
        results = run(Path(tempfile.mkdtemp(dir=tmp_path)), xml, scenarios)['results']
        for result, (name, row) in zip(results, wanted):
            got = result['inputs'][name]
            compared += 1
            where = (row['test'], row['answers']['sans1'])
            valid = got['valid'] is True
            if (field(row, 'status') in ('valid', 'score')) != valid:
                problems.append((where, 'status', field(row, 'status'), got))
                continue
            known = KNOWN_DIFFERENCES.get(where, set())
            if known:
                said = normal(re.sub(r'<[^>]*>', '', field(row, 'errors') or ''))
                if 'errors' in known and 'lvars' not in known and not (said.startswith(normal(got.get('feedback'))) or said.endswith(normal(got.get('feedback')))):
                    problems.append((where, 'errors', said, got.get('feedback')))
                continue
            # What STACK shows for an answer, also for an invalid one that Maxima could still read.
            if field(row, 'contentsdisplayed') is not None and got.get('latex'):
                shown = re.sub(r'^\\\[\s*|\s*\\\]$', '', field(row, 'contentsdisplayed'))
                if squeeze(shown) != squeeze(got['latex']):
                    problems.append((where, 'display', shown, got['latex']))
            if field(row, 'errors') is not None and normal(re.sub(r'<[^>]*>', '', field(row, 'errors'))) != normal(got.get('feedback')):
                problems.append((where, 'errors', field(row, 'errors'), got.get('feedback')))
            if field(row, 'lvars') is not None:
                shown = re.sub(r'^\\\(\s*|\s*\\\)\s*$', '', field(row, 'lvars'))
                if squeeze(shown) != squeeze(got.get('lvars')):
                    problems.append((where, 'lvars', shown, got.get('lvars')))
    return compared, problems


@needs_runtime
def test_the_tests_of_stack_for_the_units_input_on_the_native_engine(tmp_path):
    compared, problems = compare_rows(tmp_path)
    assert compared >= 80, compared
    assert not problems, problems[:8]


@needs_runtime
def test_the_message_of_the_filter_210_goes_with_a_valid_answer(tmp_path):
    # STACK shows the message of the filter 210 with an answer that the filter 410 has split (x10 is x*10) and that is still valid.
    inputs = [input_xml('u', '3*m', type='units', insertstars='5', mustverify='0', showvalidation='1'),
              input_xml('n', '3', type='numerical', insertstars='5', mustverify='0', showvalidation='1')]
    prts = [prt_xml('p', 'u', '3*m'), prt_xml('q', 'n', '3')]
    scenarios = [{'op': 'validate', 'answers': {'u': text, 'n': '3'}, 'options': {'acceptValid': True}} for text in ('3*x10*m', '3*x*10*m', '3 x10 m', '3*m')]
    scenarios.append({'op': 'validate', 'answers': {'u': '3*m', 'n': '3*x10'}, 'options': {'acceptValid': True}})
    results = run(tmp_path, make(inputs, prts), scenarios)['results']
    # a number input applies the filter as well: the answer has a variable, so it is invalid, and says both
    assert 'multiplication sign' in results[4]['inputs']['n']['feedback'] and 'variables' in results[4]['inputs']['n']['feedback'], results[4]['inputs']['n']
    said = [result['inputs']['u'] for result in results[:4]]
    message = 'Your answer appears to use the character "x" as a multiplication sign.'
    assert [normal(item['feedback']).startswith(message) for item in said] == [True, False, True, False], said
    # the answer is valid with the message (a variable x in a units answer is allowed), and the plain answer has none
    assert [item['valid'] for item in said] == [True, True, True, True], said
    assert not normal(said[3]['feedback']), said[3]
    assert message in normal(said[0]['feedback']) and 'Please use * for multiplication.' in normal(said[0]['feedback'])



if __name__ == '__main__':
    # python tests/native/test_php_parity_units.py GOLDEN.json.gz: the golden file of ctm-checkers (tests/stack/data/php-units-admission.json.gz):
    # the rows on which the native admission agrees with the unmodified PHP classes and the rows that are skipped, with what each side said.
    import sys
    texts = sorted(set(answers(1200, 20261211)) | set(answers(600, 7)) | {'523.2 x 10^2 m', 'x10', '3*x10', '3 x10 m', 'x10*m', 'x10^2*m', '5*x10*m', '3 x10^2 m', '3*x10^2*m'})
    cases = [{'kind': 'x', 'text': text, 'mode': mode, 'type': 'units'} for text in texts for mode in (0, 1, 2, 5)]
    with tempfile.TemporaryDirectory(dir=os.environ.get('CTM_TEST_TMP')) as folder:
        agree, skipped, problems = select(Path(folder), cases)
    assert not problems, problems[:5]
    with gzip.open(sys.argv[1], 'wt', encoding='utf-8') as stream:
        json.dump({'stack_commit': '33383047af39c204bf4442802a058f8b918b2b1b',
                   'note': 'rows of [answer, insertstars mode, valid, normalised messages] from the unmodified PHP input classes (stack_units_input, units security, '
                           'filters 210/402/403/410/998, no CAS), a valid answer carrying the message of the filter 210 where it has one; produced by '
                           'python tests/native/test_php_parity_units.py of ctm-stack. `skipped` rows add what the native admission said: STACK accepts and the '
                           'native admission refuses, or both refuse and the native message says more',
                   'rows': agree, 'skipped': skipped}, stream, separators=(',', ':'))


@needs_runtime
def test_a_units_input_allows_floats_whatever_forbidfloat_says_and_the_other_inputs_do_not(tmp_path):
    # stack_units_input::get_parameter: forbidFloats is false for the units input. The same option on an algebraic input of the question forbids them.
    inputs = [input_xml('u', '3*m', type='units', forbidfloat='1', mustverify='0'), input_xml('a', '3', forbidfloat='1', mustverify='0')]
    prts = [prt_xml('p', 'u', '3*m'), prt_xml('q', 'a', '3')]
    results = run(tmp_path, make(inputs, prts), [{'op': 'validate', 'answers': {'u': '9.81*m', 'a': '9.81'}, 'options': {'acceptValid': True}}])['results']
    seen = results[0]['inputs']
    assert seen['u']['valid'] is True and 'Floats' not in seen['u']['feedback'], seen['u']
    assert seen['a']['valid'] is False and seen['a']['feedback'] == 'Floats are not allowed', seen['a']


@needs_runtime
def test_the_statements_of_the_context_run_before_the_other_question_variables(tmp_path):
    # stack_unit_si_declare and texput are run before the other statements of the question variables, whatever their place: the TeX of an earlier
    # statement is written the way they ask.
    def shown(variables):
        xml = make([input_xml('b', '1')], [prt_xml('pb', 'b', '1')], variables=variables, text='[{#a#}]')
        return run(Path(tempfile.mkdtemp(dir=tmp_path)), xml, [])['plan']['question_html'].split('[')[-1].replace('\\\\', '\\')
    after, before = shown('a:tex1(3*km);stack_unit_si_declare(true);'), shown('stack_unit_si_declare(true);a:tex1(3*km);')
    assert after == before and '\\mathrm{k}\\mathrm{m}' in after, (after, before)
    assert '{\\it km}' in shown('a:tex1(3*km);')
    assert shown('a:tex1(3*km);texput(km,"KM");') == shown('texput(km,"KM");a:tex1(3*km);') and 'KM' in shown('a:tex1(3*km);texput(km,"KM");')
    # the other statements keep their place: a name that a statement defines is read by the ones after it
    assert 'KM' in shown('b1:3;texput(km,"KM");a:tex1(b1*km);')


@needs_runtime
def test_a_variable_that_has_the_name_of_a_unit_is_reported_by_the_build_of_a_units_question(tmp_path):
    def seed_warnings(variables, kind='units'):
        xml = make([input_xml('b', '3*m', type=kind)], [prt_xml('pb', 'b', '3*m')], variables=variables)
        record = run(Path(tempfile.mkdtemp(dir=tmp_path)), xml, [{'op': 'seed'}])['results'][0]
        return record.get('warnings', [])
    said = seed_warnings('s:5;kg:2;ta:1;')
    assert any('the variable "s" of the question has the name of a unit' in w for w in said) and any('"kg"' in w for w in said) and not any('"ta"' in w for w in said), said
    assert seed_warnings('ta:5;') == []
    assert not any('the name of a unit' in w for w in seed_warnings('s:5;', kind='algebraic'))


@needs_runtime
def test_a_response_tree_runs_units_absolute_with_the_option_simplified_which_the_table_of_the_controller_does_not(tmp_path):
    # The two UnitsAbsolute rows of the answer-test table that differ (KNOWN_DIFFERENCES of test_php_parity_batch3.py): the response tree of a question
    # writes ATUnitsAbsolute(sans, tans, ev(<option>,simp)) and runs it with simp:false; the option simplified that way orders its units unlike the
    # teacher's answer, and the test answers wrong_units (the table, which gives the option as written, answers compatible_units).
    inputs = [input_xml('a', '1.2*kN*ns/(mm*Hz)', type='units', mustverify='0')]
    prts = [prt_xml('p', 'a', '1.2*kN*ns/(mm*Hz)', test='UnitsAbsolute', testoptions='0.1*kN*ns/(mm*Hz)')]
    results = run(tmp_path, make(inputs, prts), [{'op': 'grade', 'answers': {'a': '1.1*Mg/10^6'}, 'options': {'acceptValid': True}}])['results']
    node = results[0]['prts']['p']
    assert 'ATUnits_SO_wrong_units' in json.dumps(node), node
    # and with a plain option the same question is graded by the units of the answer
    prts = [prt_xml('p', 'a', '1.2*kN*ns/(mm*Hz)', test='UnitsAbsolute', testoptions='0.1')]
    ok = run(tmp_path, make(inputs, prts), [{'op': 'grade', 'answers': {'a': '1.1*kN*ns/(mm*Hz)'}, 'options': {'acceptValid': True}}])['results'][0]['prts']['p']
    assert 'wrong_units' not in json.dumps(ok), ok
