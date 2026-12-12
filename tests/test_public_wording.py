"""Public text about the runtime and about variable names (audit 2026-12-12, F08 and F10)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT / '_extensions/ctm-stack/native'


def text(path):
    return ' '.join((ROOT / path).read_text(encoding='utf-8').split()) if path != 'reports/native/2026-12-06-php-gap-inventory.md' else (ROOT / path).read_text(encoding='utf-8')


def test_the_runtime_is_described_by_its_provenance_and_not_as_unchanged():
    for path in ('README.md', '_extensions/ctm-stack/native/README.md', '_extensions/ctm-stack/native/NOTICE'):
        body = text(path)
        assert "Gerbershagen's Emscripten port" in body and 'runtime/build/pins.json' in body and 'ECL overlay' in body, path
        assert 'against the unchanged **runtime-v3**' not in body and 'No upstream binary' not in body, path
    # the claim that is made: the STACK Maxima library is unchanged at the STACK pin; none about how the port differs from the official releases
    assert 'unchanged at the STACK pin' in text('README.md') and 'unchanged at the STACK pin' in text('_extensions/ctm-stack/native/README.md')


def test_the_gap_inventory_does_not_describe_how_another_implementation_names_variables():
    for line in text('reports/native/2026-12-06-php-gap-inventory.md').splitlines():
        if line.startswith('| Question variables named like constants/functions/flags'):
            assert 'is_allowed_to_write' not in line and 'STACK allows any' not in line, line
