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


# Only a run for main publishes the site, with the Actions deploy of GitHub Pages (no push to a gh-pages
# branch). Branches and pull requests build and test it, and nothing else. All sites of the organisation share
# one browser origin, so a page from a branch must never be published next to the real site.
def _deploy_job():
    import yaml
    workflow = yaml.safe_load(SITE)
    return workflow, workflow['jobs']['deploy']


def test_only_a_run_for_main_can_deploy_and_only_the_deploy_job_can_write_pages():
    workflow, deploy = _deploy_job()
    condition = deploy['if']
    assert condition.startswith("github.event_name == 'push' && github.ref == 'refs/heads/main'"), condition
    assert '||' not in condition
    assert 'pull_request' not in condition and 'head_ref' not in condition and 'feature/' not in condition
    # every permissions entry is a mapping (a word such as write-all would grant everything)
    assert workflow['permissions'] == {'contents': 'read'}
    for name, job in workflow['jobs'].items():
        if 'permissions' in job:
            assert isinstance(job['permissions'], dict), name
        if name != 'deploy':
            assert not {'pages', 'id-token'} & set(job.get('permissions', {})), name
            assert job.get('permissions', {}).get('contents', 'read') == 'read', name
    assert deploy['permissions'] == {'pages': 'write', 'id-token': 'write'}
    assert deploy['environment']['name'] == 'github-pages'
    uses = [step.get('uses', '') for step in deploy['steps']]
    assert any(u.startswith('actions/deploy-pages@') for u in uses)
    assert not any(u.startswith('actions/checkout@') for u in uses)


def test_the_whole_site_is_the_pages_artifact_and_nothing_is_pushed_to_a_branch():
    _, deploy = _deploy_job()
    uploads = [s for s in deploy['steps'] if s.get('uses', '').startswith('actions/upload-pages-artifact@')]
    deploys = [s for s in deploy['steps'] if s.get('uses', '').startswith('actions/deploy-pages@')]
    assert len(uploads) == 1 and uploads[0]['with']['path'] == './publish-site'
    assert len(deploys) == 1
    # a re-run makes its own artifact: the name carries the attempt, and both steps use the same name
    assert '${{ github.run_attempt }}' in uploads[0]['with']['name']
    assert uploads[0]['with']['name'] == deploys[0]['with']['artifact_name']
    assert uploads[0]['uses'].endswith('@v5') and deploys[0]['uses'].endswith('@v5')
    assert SITE.count('upload-pages-artifact') == 1
    for workflow in (ROOT / '.github/workflows').glob('*.yml'):
        text = workflow.read_text()
        for word in ('peaceiris', 'actions-gh-pages', 'publish_branch', 'keep_files', 'gh-pages'):
            assert word not in text, (workflow.name, word)
        if workflow.name != 'site.yml':
            for word in ('deploy-pages', 'upload-pages-artifact', 'pages: write', 'id-token: write'):
                assert word not in text, (workflow.name, word)
    assert 'previews' not in SITE and 'head_ref' not in SITE


def test_a_deploy_of_an_older_commit_is_skipped():
    _, deploy = _deploy_job()
    steps = deploy['steps']
    first = steps[0]
    assert 'git ls-remote' in first['run'] and 'refs/heads/main' in first['run'] and 'GITHUB_SHA' in first['run']
    # a head that cannot be read fails the job; it must not look like "main moved on"
    run = first['run']
    assert 'test -n "$head" || { echo "::error::could not read the head of main"; exit 1; }' in run
    assert run.index('test -n "$head"') < run.index('if [ "$head" = "$GITHUB_SHA" ]')
    assert 'secrets' not in first['run'] and 'token' not in first['run'].lower()
    for step in steps[1:]:
        assert step['if'] == "steps.head.outputs.current == 'true'", step['name']
