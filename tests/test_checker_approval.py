"""An approval must cover variables visible to a Python checker."""
from pathlib import Path
from types import SimpleNamespace
import ctm_parts


def test_custom_checker_variables_are_part_of_approval(monkeypatch):
    monkeypatch.syspath_prepend(str(ctm_parts.CTM_CHECKERS / "native-authoring"))
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / '_extensions/ctm-stack'))
    from ctm_stack_native import NativeBackend
    from ctm_variants.model import decide, classify

    def record(value, checker=True, reverse=False):
        ctx = SimpleNamespace(
            prepared_question={'native': {'stackRevision': 'test', 'pythonGrading': checker}},
            identity={'packageHash': 'test', 'compilerHash': 'test', 'checkerWheelSha256': 'test', 'python': {}})
        q = {'prts': [], 'inputs': []}
        if checker:
            q['checker'] = 'def check(response, symbols):\n    return response["variables"]["threshold"] > 0'
        variables = {'threshold': value, 'second': '2'}
        plan = {'env': dict(reversed(list(variables.items()))) if reverse else variables, 'approval': {'math': []}, 'teachers': {}}
        return NativeBackend._candidate(ctx, q, {'seed': 1, 'plan': plan, 'tests': {'passed': True}})

    first = record('1')
    history = decide([], [first], first['id'], 'approved', agent='test', reason='Test fixture')
    assert classify(history, [record('-1')])['entries'][0]['state'] == 'changed'
    assert classify(history, [record('1')])['entries'][0]['state'] == 'current'
    assert classify(history, [record('1', reverse=True)])['entries'][0]['state'] == 'changed'
    assert record('1', False)['hash'] == record('-1', False)['hash']
