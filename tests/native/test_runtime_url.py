"""`stack: runtime-url:` keeps the 45 MB Maxima runtime out of a site and points the pages at one shared copy.

Without it a page copies the runtime next to itself (`runtime-v4/` inside the page's libs folder). With it the page carries only the
small files of this extension, and the card's backend descriptor names the shared folder. Only a path on the same site is accepted.
Needs quarto, the staged runtime (CTM_STACK_NATIVE_PACKAGE), the built checkers (CTM_CHECKERS_EXTENSION) and ctm-libs (CTM_LIBS_EXTENSION),
like tests/native/test_lang_page.py.
"""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = os.environ.get('CTM_STACK_NATIVE_PACKAGE')
CHECKERS = os.environ.get('CTM_CHECKERS_EXTENSION') or os.environ.get('CTM_CHECKERS_FOLDER')
LIBS = os.environ.get('CTM_LIBS_EXTENSION')
SOURCE = os.environ.get('CTM_CHECKERS_SOURCE', ROOT / '_ctm-checkers-source')
pytestmark = pytest.mark.skipif(not (shutil.which(os.environ.get('QUARTO', 'quarto')) and PACKAGE and (Path(PACKAGE) / 'package.json').is_file() and CHECKERS and LIBS
                                     and (Path(LIBS) / '_extension.yml').is_file() and (Path(SOURCE) / 'tools/build_authoring.py').is_file()),
                                reason='needs quarto, CTM_STACK_NATIVE_PACKAGE, CTM_CHECKERS_EXTENSION and CTM_LIBS_EXTENSION')
sys.path.insert(0, str(ROOT / 'tests/native'))

CARD = '```{.stack-question}\n#| label: shared-card\n#| file: q.xml\n#| question: Parity\n#| variants: 1\n```\n'


def project(tmp_path):
    from test_php_parity_engine import input_xml, prt_xml, make
    shutil.copytree(ROOT / '_extensions/ctm-stack', tmp_path / '_extensions/ctm-stack')
    shutil.copytree(LIBS, tmp_path / '_extensions/ctm-libs')
    shutil.copytree(CHECKERS, tmp_path / '_extensions/ctm-checkers')
    if not (tmp_path / '_extensions/ctm-checkers/native-authoring').is_dir():
        subprocess.run([sys.executable, str(Path(SOURCE) / 'tools/build_authoring.py'), '--install-extension', str(tmp_path / '_extensions/ctm-checkers')],
                       check=True, capture_output=True)
    shutil.copytree(PACKAGE, tmp_path / '_ctm-stack-native')
    (tmp_path / 'q.xml').write_text(make([input_xml('ans1', '2*x')], [prt_xml('p', 'ans1', '2*x')], text='Differentiate.'))
    (tmp_path / '_quarto.yml').write_text('project:\n  type: default\nformat: html\nfilters:\n  - ctm-stack\n')


def page(tmp_path, name, settings):
    (tmp_path / (name + '.qmd')).write_text('---\ntitle: %s\n%s---\n\n%s' % (name, settings, CARD))


def render(tmp_path, name):
    environment = {key: value for key, value in os.environ.items() if key != 'CTM_STACK_NATIVE_PACKAGE'}
    environment.update({'CTM_COMPONENT_DEV': '1', 'CTM_VARIANTS': 'review', 'CTM_STACK_PYTHON': os.environ.get('CTM_STACK_PYTHON', sys.executable)})
    return subprocess.run([os.environ.get('QUARTO', 'quarto'), 'render', name + '.qmd'], cwd=tmp_path, env=environment, timeout=1500, capture_output=True, text=True)


def descriptor(tmp_path, name):
    html = (tmp_path / (name + '.html')).read_text()
    return json.loads(re.search(r'<script type="application/json" class="ctm-stack-backend" data-backend="maxima">(.*?)</script>', html, re.S).group(1))


def test_a_page_copies_the_runtime_unless_it_names_a_shared_one(tmp_path):
    project(tmp_path)
    # Register the same assets that a math-exercise equivalence cell uses,
    # without requiring the separate exercise extension in this project.
    (tmp_path / 'equiv.lua').write_text('''
function Pandoc(doc)
  local folder = pandoc.path.join({quarto.project.directory, '_extensions', 'ctm-stack'})
  local register = dofile(pandoc.path.join({folder, 'native', 'equiv-assets.lua'}))
  register({folder = folder, project = quarto.project.directory})
end
''')
    with (tmp_path / '_quarto.yml').open('a') as config:
        config.write('  - equiv.lua\n')
    page(tmp_path, 'own', '')
    page(tmp_path, 'shared', 'stack:\n  runtime-url: ../shared/maxima-runtime-v4/\n')
    done = render(tmp_path, 'own')
    assert done.returncode == 0, done.stderr[:2500]
    own_copy = list(tmp_path.glob('own_files/**/runtime-v4/package.json'))
    assert len(own_copy) == 1, 'the page copies the runtime next to itself'
    # with its notices: the licence texts of ECL, Maxima and STACK, the build notices and the offer of the runtime's sources
    copy = own_copy[0].parent
    for name in ('LICENSES/ECL-LICENSE.txt', 'LICENSES/LGPL-2.1-or-later.txt', 'LICENSES/Maxima-COPYING.txt', 'LICENSES/GPL-2.0-only.txt',
                 'LICENSES/GPL-3.0-or-later.txt', 'BUILD-NOTICES.md', 'SOURCE-OFFER.txt'):
        assert (copy / name).is_file(), name
    assert 'runtimeURL' not in descriptor(tmp_path, 'own')
    assert list(tmp_path.glob('own_files/**/equiv-worker.js'))
    assert (tmp_path / 'own.html').read_text().count('runtime-files.js') == 1

    done = render(tmp_path, 'shared')
    assert done.returncode == 0, done.stderr[:2500]
    assert not list(tmp_path.glob('shared_files/**/runtime-v4')), 'a shared runtime is not copied into the site'
    assert list(tmp_path.glob('shared_files/**/card-worker.js')), 'the small files of the extension still come with the page'
    assert list(tmp_path.glob('shared_files/**/equiv-worker.js'))
    html = (tmp_path / 'shared.html').read_text()
    assert html.count('runtime-files.js') == 1
    assert 'data-runtime-url="../shared/maxima-runtime-v4/"' in html
    found = descriptor(tmp_path, 'shared')
    assert found['runtimeURL'] == '../shared/maxima-runtime-v4/'
    assert re.fullmatch(r'[a-f0-9]{64}', found['runtimeHash']), 'the page still carries the hash that the browser checks the files against'
    assert found['runtimeHash'] == descriptor(tmp_path, 'own')['runtimeHash'], 'both pages check the same runtime package'


@pytest.mark.parametrize('value', ['https://elsewhere.test/maxima/', '//elsewhere.test/maxima/', 'no-slash-at-the-end', '../a//b/', 'a b/', '/runtime/?x=1/'])
def test_only_a_folder_path_on_the_same_site_is_accepted(tmp_path, value):
    project(tmp_path)
    page(tmp_path, 'bad', 'stack:\n  runtime-url: "%s"\n' % value)
    done = render(tmp_path, 'bad')
    assert done.returncode != 0
    assert 'stack: runtime-url must be a folder on this site' in done.stderr, done.stderr[:2000]
    assert not (tmp_path / 'bad.html').exists()
