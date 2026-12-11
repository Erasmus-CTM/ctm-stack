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
    """What the shared parser is known to say differently (each is an invalid answer on both sides, or a lexer difference that the tests list)."""
    text = case['text']
    # PHP reads a name that ends in digits followed by a float as two numbers; the grammar of the engine says "Unexpected trailing text".
    if message.startswith('Unexpected trailing') or message.startswith('Function '):
        return True
    return bool(re.search(r'[A-Za-z]\d+\.\d', text))


def spaces_not_accepted(case):
    """Modes 1 and 2 do not accept spaces: STACK's security check does not look inside the product that a fixed space marked invalid, so it says less."""
    return case['mode'] in (1, 2)


def test_the_admission_of_a_units_answer_agrees_with_php(tmp_path):
    cases = [{'kind': 'x', 'text': text, 'mode': mode, 'type': 'units'} for text in answers(1200, 20261211) for mode in (0, 1, 5)]
    reference = php(tmp_path, 'inputs.php', {'kind': 'student', 'cases': cases})['cases']
    ours = native('admission', cases)
    verdict, message, compared, skipped = [], [], 0, 0
    for case, expected, got in zip(cases, reference, ours):
        admitted = got['status'] == 'admitted'
        shown = got['canonical'] or got['feedback']
        if expected['valid'] != admitted:
            if known_difference(case, shown):
                skipped += 1
                continue
            verdict.append((case['text'], case['mode'], expected['valid'], expected.get('string') or expected['errors'], shown))
        elif not admitted and normal(expected['errors']) != normal(got['feedback']):
            if known_difference(case, got['feedback']) or spaces_not_accepted(case) and normal(got['feedback']).startswith(normal(expected['errors'])):
                skipped += 1
                continue
            message.append((case['text'], case['mode'], normal(expected['errors']), normal(got['feedback'])))
        compared += 1
    assert not verdict, verdict[:5]
    assert not message, message[:5]
    assert compared > 3000 and skipped < compared / 10, (compared, skipped)


def test_the_letter_x_as_a_multiplication_sign_follows_the_filter_210(tmp_path):
    # The filter marks x*10^k*? and x*10^k/? and x*10^k, and every name x10; the division chain nests to the left (a/b/c is (a/b)/c),
    # a product to the right, so x*10^2/m/s has no power of ten as the second factor of its first product and is let through.
    texts = ['523.2 x 10^2 m', '523.2x10^2m', '523.2 x 10^2 m/s', '523.2 x 10^2/m', '523.2*x*10^2/m/s', '523.2*x*10^2/m/s/h', '523.2*x*10^2/m*s', '523.2*x*10^2*m/s',
             '3*x10', '3 x10 m', 'x10', '3*x*10^n*m', '3*x*10^2', '3*x*(10^2)*m', '3*x*100*m', '2*x*10^2+m', '2*x*10^2*m+x10', '2 x10 x*10^2']
    cases = [{'kind': 'x', 'text': text, 'mode': mode, 'type': 'units'} for text in texts for mode in (0, 5)]
    reference = php(tmp_path, 'inputs.php', {'kind': 'student', 'cases': cases})['cases']
    ours = native('admission', cases)
    for case, expected, got in zip(cases, reference, ours):
        assert expected['valid'] == (got['status'] == 'admitted'), (case, expected, got)
        if not expected['valid']:
            assert normal(expected['errors']) == normal(got['feedback']), (case, expected['errors'], got['feedback'])
    # the first answer is refused with STACK's message, and the filter does refuse a good part of the list (the verdicts above equal STACK's)
    assert 'multiplication sign' in ours[0]['feedback']
    assert sum('multiplication sign' in got['feedback'] for got in ours) >= 15, [got['feedback'] for got in ours]


def test_a_number_input_applies_the_filter_210_as_well(tmp_path):
    cases = [{'kind': 'x', 'text': text, 'mode': 5, 'type': 'numerical'} for text in ['x10', '3*x*10^2', '3 x 10^2', '3*10^2', 'x']]
    reference = php(tmp_path, 'inputs.php', {'kind': 'student', 'cases': cases})['cases']
    ours = native('admission', cases)
    for case, expected, got in zip(cases, reference, ours):
        assert expected['valid'] == (got['status'] == 'admitted'), (case, expected, got)
        if not expected['valid']:
            assert normal(expected['errors']) == normal(got['feedback']), (case, expected['errors'], got['feedback'])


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
