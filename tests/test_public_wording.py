"""Public text about the runtime (where Maxima and ECL come from) and about the names of question variables."""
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


def test_no_public_text_says_how_stack_handles_names_or_that_the_build_does_what_stack_does():
    """The text of the repository says what the native code does. It does not describe how another implementation binds or reads the names of variables, and the build's
    warning about a question that gives full marks as written does not claim that STACK does the same (the oracle reports that, per question, in the measurement)."""
    import re
    pattern = re.compile(r"STACK's session setup|bound in STACK|wins in both|STACK gives these marks too")
    found = []
    files = [ROOT / 'CHANGELOG.md', ROOT / 'README.md', *sorted((ROOT / 'docs').glob('*.qmd')), *sorted((ROOT / 'native').glob('*.qmd')), *sorted(NATIVE.glob('*.mjs')), *sorted(NATIVE.glob('*.js')),
             ROOT / '_extensions/ctm-stack/ctm_stack_native.py', ROOT / 'scripts/measure/README.md']
    for path in files:
        if path.is_file():
            for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
                if pattern.search(line):
                    found.append((str(path.relative_to(ROOT)), number, line.strip()[:160]))
    assert not found, found
    # the warning of the build says what the engine observed
    source = (NATIVE / 'compile-question.mjs').read_text(encoding='utf-8')
    assert 'no answer test approved a trivial answer among the sampled answers, and the question gives it full marks as written' in source and 'as STACK does' not in source
