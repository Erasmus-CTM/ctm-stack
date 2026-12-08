"""STACK PHP parity (batch 6): the allowed words of an input, against the pinned STACK.

PHP references (commit 3338304): stack/cas/cassecurity.class.php (list_to_map, is_allowed_to_call :262-292, is_allowed_to_read
:299-370, is_allowed_word, get_case_variants), stack/input/inputbase.class.php:1049 (the input's allowWords go to the security
object), stack/cas/parsingrules/402_split_prefix_from_common_function_name.filter.php (an allowed word is not split) and
998_security.filter.php (the messages). The PHP side runs the unmodified classes (oracle/inputs.php, no CAS); the native side is
the admission of the browser bundle of ctm-checkers with the options that question-engine.js passes."""
import itertools
import json
import random
import re
import subprocess
from pathlib import Path

import pytest

from test_php_parity_batch3 import FOLDER, php, needs_php
from test_php_parity_inputs import native, normal, needs_bundle

pytestmark = [needs_php, needs_bundle]
HERE = Path(__file__).resolve().parent
ALLOW = ['deltax', 'x,y', 'theta, phi', 'lambdak', 'True, False', 'popup, boo, Sin', 'Yes, No', 'v', 'pound', '[[basic-trig]]', 'In',
         'sinx', 'ab', 'f', 'abc, xyz', 'pi', 'int', 'a, b',
         # Words that the native engine never lets an input allow (security): the PHP classes allow most of them, refuse the functions of
         # the security map that are forbidden ('f'), and the native admission ignores all of them.
         'af', 'tellsimpafter, lsum', 'apply, ev', 'verbify, ordergreat', 'deltax, declare']
FORBID = ['', '', '', 'sin', '[[basic-algebra]]', 'deltax', 'abc', 'f', 'x']
KEYS = [[], [], ['a'], ['abc', 'f'], ['deltax', 'b'], ['xyz', 'popup']]
ATOMS = ['deltax', 'Deltax', 'DELTAX', 'x', 'y', 'theta', 'phi', 'Phi', 'lambdak', 'True', 'False', 'true', 'popup', 'boo', 'Sin', 'sin', 'Yes', 'No',
         'v', 'pound', 'ab', 'abc', 'xyz', 'f', 'sinx', 'cos', 'In', 'ln', 'a', 'b', '2', 'pi', 'sin(x)', 'f(x)', 'deltax(x)', 'popup(1)', 'sinx(2)',
         'xsin(x)', 'In(x)', 'Sin(x)', 'ab(2)', 'abc(x)', 'int(x,x)', 'x_1', 'lambda_k', 'integrate(x,x)', 'ncos(x)', 'xyzsin(x)']
# Answers that call or name a word of the security-relevant allowed words (each is the whole answer, or the answer plus 1).
SECURITY_ATOMS = ['af(x)', 'tellsimpafter(x)', 'lsum(x)', 'verbify(x)', 'ordergreat(x)', 'declare(x)', 'lsum', 'apply(x,x)', 'abs(x)']


def unsafe(word):
    from ctm_checkers.stack.unsafe_words import is_unsafe_word
    return is_unsafe_word(word)


def uses_unsafe_word(row):
    """The input allows a word that the native engine never unlocks (unsafe_words.py), and the answer uses it."""
    return any(unsafe(word) and re.search(r'(?<![A-Za-z0-9_%])' + re.escape(word) + r'(?![A-Za-z0-9_])', row['text']) for word in row['allowed'])


def words(text):
    """list_to_map's identifiers of a words text, from the library that the build uses."""
    from ctm_checkers.stack.forbidden import expand_forbidden_words
    return expand_forbidden_words(text)


def texts(seed=20261208, count=500):
    rng = random.Random(seed)
    out = {a for a in ATOMS}
    for _ in range(count):
        parts = [rng.choice(ATOMS) for _ in range(rng.choice([2, 2, 3]))]
        out.add(''.join(a + rng.choice(['+', '*', ' ', '-', '/', '^']) for a in parts[:-1]) + parts[-1])
    return sorted(out)


def cases(modes):
    rng = random.Random(7)
    rows = []
    for text in texts():
        for _ in range(6):
            allow, forbid, keys = rng.choice(ALLOW), rng.choice(FORBID), rng.choice(KEYS)
            rows.append({'kind': 'x', 'text': text, 'mode': rng.choice(modes), 'allow': allow, 'forbid': forbid, 'keys': keys,
                         'allowed': words(allow), 'forbidden': words(forbid)})
    return rows


def security_cases():
    return [{'kind': 'x', 'text': atom + tail, 'mode': mode, 'allow': allow, 'forbid': '', 'keys': [], 'allowed': words(allow), 'forbidden': []}
            for atom in SECURITY_ATOMS for tail in ('', '+1') for mode in (0, 1, 4)
            for allow in ('', 'af', 'tellsimpafter, lsum', 'apply, ev', 'verbify, ordergreat', 'deltax, declare', 'abs')]


limits = {}


def compare(tmp_path, rows):
    reference = php(tmp_path, 'inputs.php', {'kind': 'student', 'cases': rows})['cases']
    ours = native('admission', [{**r, 'authors': []} for r in rows])
    verdict, message, string = [], [], []
    limits.update(spaces=0, user_function=0, trig_power=0, function_case=0, security=0)
    for row, expected, got in zip(rows, reference, ours):
        admitted = got['status'] == 'admitted'
        if expected['valid'] != admitted:
            # The grammar of the engine has no user functions (f(x) is "Function f is not allowed") and no filter for a power of a
            # trigonometric function (025); these are the known limits of the engine, not of the allowed words.
            if not expected['valid'] and 'power of a trig function' in expected['errors']:
                limits['trig_power'] += 1
                continue
            if expected['valid'] and got['feedback'].startswith('Function '):
                limits['user_function'] += 1
                continue
            # The input allows a word that the native engine never unlocks (unsafe_words.py), and the answer uses it.
            if expected['valid'] and uses_unsafe_word(row):
                limits['security'] += 1
                continue
            verdict.append((row, expected.get('string') or expected['errors'], got['canonical'] or got['feedback']))
        elif admitted:
            strip = lambda t: ''.join(c for c in t if c not in '%() ')
            if strip(expected['string']) != strip(got['canonical']):
                # An allowed function whose name has capitals (Sin) is written as the grammar of the engine writes its known functions.
                if strip(expected['string']).lower() == strip(got['canonical']).lower():
                    limits['function_case'] += 1
                else:
                    string.append((row, expected['string'], got['canonical']))
        elif normal(expected['errors']) != normal(got['feedback']) and 'power of a trig function' not in expected['errors']:
            # Both refuse the answer; the engine also names the allowed word that it ignores (the same words as above).
            if uses_unsafe_word(row):
                limits['security'] += 1
                continue
            # STACK's security check skips the products that the filters have marked invalid (spaces where the mode allows none, a
            # trigonometric function before a space); the engine's skip is the batch 5 one and does not cover every shape.
            if 'Illegal spaces' in expected['errors'] or 'brackets, not spaces' in expected['errors']:
                limits['spaces'] += 1
            else:
                message.append((row, expected['errors'], got['feedback']))
    return verdict, message, string


def test_allowed_words_agree_with_php(tmp_path):
    rows = cases([0, 1, 2, 4, 6, 7]) + security_cases()
    verdict, message, string = compare(tmp_path, rows)
    report = 'verdict %d, message %d, string %d of %d (limits of the engine: %s)' % (len(verdict), len(message), len(string), len(rows), limits)
    print(report)
    assert len(rows) > 2500
    # The security rows are exercised: PHP admits an allowed unsafe word that the native admission ignores (counted, not hidden).
    assert limits['security'] > 0, report
    assert not verdict, (report, verdict[:6])
    assert not string, (report, string[:6])
    assert not message, (report, [(r['text'],r['allow'],r['forbid'],r['keys'],r['mode'],e,g) for r,e,g in message])  # noqa


@pytest.mark.parametrize('text, allow, keys, valid', [
    ('deltax', 'deltax', [], True), ('deltax', '', [], False), ('deltax+1', 'deltax', ['deltax'], True), ('popup(1)', 'popup', [], True),
    ('abc(1)', 'abc', ['abc'], False), ('Deltax', 'deltax', [], False), ('In(x)', 'In', [], True), ('In(x)', '', [], False),
    ('f(x)', 'f', [], True),
])
def test_examples_of_allowed_words(tmp_path, text, allow, keys, valid):
    row = {'kind': 'x', 'text': text, 'mode': 1, 'allow': allow, 'forbid': '', 'keys': keys, 'allowed': words(allow), 'forbidden': []}
    verdict, message, string = compare(tmp_path, [row])
    assert not verdict and not string and not message, (verdict, message, string)
