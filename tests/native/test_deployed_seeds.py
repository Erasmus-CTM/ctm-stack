"""Deployed seeds first, then the owned sequence (NativeBackend.propose), without a Wasm startup.

The equality of a seed's variant with STACK's is `deployed-seeds.py`'s evidence (it needs the runtime
and a stock Maxima); this is the proposal order and its continuation.
"""
import json
import os
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
folder = Path(os.environ.get('CTM_CHECKERS_EXTENSION', ROOT / '_extensions/ctm-checkers'))
if not (folder / 'native-authoring').is_dir():
    pytest.skip('ctm-checkers is not installed (CTM_CHECKERS_EXTENSION)', allow_module_level=True)
sys.path[:0] = [str(folder / 'native-authoring'), str(ROOT / '_extensions/ctm-stack')]
from ctm_stack_native import NativeBackend  # noqa: E402


def backend(random=True):
    value = object.__new__(NativeBackend)
    value.prepared_question = {'native': {'compiled': {'variables': {'random': random}}}}
    return value


def run(deployed, retained=(), count=3, random=True, note='{@a@}'):
    tried = []

    def resolve(question, seed):
        tried.append(seed)
        return {'id': f'seed={seed}', 'note': f'note {seed}'}

    kept = [{'id': f'seed={seed}', 'note': f'note {seed}'} for seed in retained]
    # The shared component starts after the largest retained seed of any kind.
    result = backend(random).propose({'questionnote': note, 'deployedseeds': deployed}, count,
                                     start=max(retained, default=0) + 1, retained=kept, resolve_seed=resolve)
    assert [r['id'] for r in result['records']] == [f'seed={seed}' for seed in tried]
    return tried, result['nextSeed']


def test_deployed_seeds_come_first_in_xml_order_then_the_owned_sequence():
    assert run([300, 100, 200], count=5) == ([300, 100, 200, 1, 2], 3)
    assert run([300, 100, 200], count=2) == ([300, 100], 1)


def test_a_later_batch_continues_the_owned_sequence_not_after_a_deployed_seed():
    assert run([300, 100, 200], retained=[300, 100, 200, 1, 2], count=2) == ([3, 4], 5)
    assert run([300, 100, 200], retained=[300, 1, 2], count=3) == ([100, 200, 3], 4)


def test_a_history_without_deployed_seeds_is_offered_them_next_and_loses_nothing():
    assert run([300], retained=[1, 2, 3], count=2) == ([300, 4], 5)


def test_unusable_and_repeated_deployed_seeds_are_ignored():
    assert run([0, 5, 5, 2**31, -3], count=3) == ([5, 1, 2], 3)
    assert run([2], count=3) == ([2, 1, 3], 4)


def test_without_deployed_seeds_or_random_variables_nothing_changes():
    assert run([], count=3) == ([1, 2, 3], 4)
    assert run([], retained=[1, 2], count=2) == ([3, 4], 5)
    assert run([300], count=3, random=False) == ([1], 2)


def propose_failing(deployed, failing, count=3, owned_fail=False):
    from ctm_variants.model import VariantError

    def resolve(question, seed):
        if seed in failing or (owned_fail and seed < 100):
            raise VariantError(f'seed={seed}: XML question tests failed: {{}}')
        return {'id': f'seed={seed}', 'note': f'note {seed}'}

    return backend().propose({'questionnote': '{@a@}', 'deployedseeds': deployed}, count, resolve_seed=resolve)


def test_a_deployed_seed_that_fails_its_tests_is_skipped_with_a_diagnostic_and_generation_continues():
    result = propose_failing([300, 100, 200], failing={100}, count=3)
    assert [r['id'] for r in result['records']] == ['seed=300', 'seed=200', 'seed=1']
    assert [(s['id'], 'XML question tests failed' in s['reason']) for s in result['skipped']] == [('seed=100', True)]
    assert result['skipped'][0]['reason'].startswith('deployed seed skipped')
    assert result['nextSeed'] == 2


def test_failing_owned_seeds_or_an_unrelated_compiler_failure_still_raise():
    from ctm_variants.model import VariantError
    with pytest.raises(VariantError, match='seed=1:'):
        propose_failing([300], failing=set(), owned_fail=True)
    with pytest.raises(VariantError, match='seed=1:'):
        propose_failing([300, 200], failing={300, 200}, owned_fail=True)

    def stopped(question, seed):
        raise VariantError('Native compiler stopped or exceeded its supervised deadline')
    with pytest.raises(VariantError, match='stopped'):
        backend().propose({'questionnote': '{@a@}', 'deployedseeds': [300]}, 2, resolve_seed=stopped)
