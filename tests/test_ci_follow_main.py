"""ctm-stack pins no other Erasmus-CTM repository: CI builds against the current main of ctm-libs and
ctm-checkers (resolved once, logged), and a CTM-Review-Refs trailer selects other commits for review."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
ACTION = (ROOT / '.github/actions/ctm-dependencies/action.yml').read_text()
SITE = (ROOT / '.github/workflows/site.yml').read_text()


def test_there_is_no_pin_file_and_nothing_reads_one():
    assert not (ROOT / '.github/pins.json').exists()
    for path in [ROOT / '.github/actions/ctm-dependencies/action.yml', ROOT / 'scripts/fetch-examples.py', ROOT / 'scripts/check-host-sympy.py',
                 ROOT / 'tests/ctm_parts.py', ROOT / 'README.md', *(ROOT / '.github/workflows').glob('*.yml')]:
        assert '.github/pins.json' not in path.read_text(), path
        assert 'steps.pins' not in path.read_text(), path


def test_the_compliance_job_calls_the_reusable_workflow_at_main():
    assert re.search(r'uses: Erasmus-CTM/ctm-checkers/\.github/workflows/native-stack\.yml@main\s*$', SITE, re.M)
    assert not re.search(r'native-stack\.yml@[0-9a-f]{40}', SITE)
    assert 'The compliance job calls the workflow of that ctm-checkers commit' not in SITE


def test_every_erasmus_ctm_checkout_follows_main_unless_a_review_ref_names_a_commit():
    lines = ACTION.splitlines()
    for number, line in enumerate(lines):
        if 'repository: Erasmus-CTM/' in line:
            ref = next(x for x in lines[number:number + 3] if x.strip().startswith('ref:'))
            assert re.search(r'ref: (main|\$\{\{ steps\.refs\.outputs\.ctm-(libs|checkers) \}\})$', ref.strip()), ref
    assert 'git ls-remote' in ACTION and 'refs/heads/main' in ACTION


def test_a_review_ref_still_selects_the_commit():
    assert "steps.review.outputs['ctm-libs']" in ACTION and "steps.review.outputs['ctm-checkers']" in ACTION
    assert 'CTM-Review-Refs' in ACTION


def test_the_resolved_commits_are_logged():
    assert 'GITHUB_STEP_SUMMARY' in ACTION
    for name in ('ctm-libs', 'ctm-checkers', 'ctm-assessment'):
        assert f'- {name}' in ACTION
