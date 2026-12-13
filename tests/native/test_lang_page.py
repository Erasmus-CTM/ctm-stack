"""F14 through the Quarto filter: the [[lang]] blocks of a question follow the language tag of the page (`lang:` of the page, `stack: lang`), not the language of the
extension's own messages. A page in Finnish (the extension has no Finnish catalogue, so its messages are English) shows the Finnish block; a page in Norwegian Bokmal
(`nb`, which the extension's catalogue calls `nb`; Moodle's code is `no`) shows the `no` block. Needs quarto, the staged runtime (CTM_STACK_NATIVE_PACKAGE), the built
checkers (CTM_CHECKERS_EXTENSION) and ctm-libs (CTM_LIBS_EXTENSION), like tests/native/render-card.py."""
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import pytest

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = os.environ.get('CTM_STACK_NATIVE_PACKAGE')
CHECKERS = os.environ.get('CTM_CHECKERS_EXTENSION') or os.environ.get('CTM_CHECKERS_FOLDER')
LIBS = os.environ.get('CTM_LIBS_EXTENSION')
SOURCE = os.environ.get('CTM_CHECKERS_SOURCE', ROOT / '_ctm-checkers-source')
pytestmark = pytest.mark.skipif(not (shutil.which(os.environ.get('QUARTO', 'quarto')) and PACKAGE and (Path(PACKAGE) / 'package.json').is_file() and CHECKERS and LIBS
                                     and (Path(LIBS) / '_extension.yml').is_file() and (Path(SOURCE) / 'tools/build_authoring.py').is_file()), reason='needs quarto, CTM_STACK_NATIVE_PACKAGE, CTM_CHECKERS_EXTENSION and CTM_LIBS_EXTENSION')
sys.path.insert(0, str(ROOT / 'tests/native'))

TEXT = ('[[lang code="fi"]]Derivoi.[[/lang]][[lang code="no"]]Deriver.[[/lang]][[lang code="sv"]]Derivera.[[/lang]][[lang code="zh"]]Weifen.[[/lang]][[lang code="other"]]Differentiate.[[/lang]]')


def project(tmp_path):
    from test_php_parity_engine import input_xml, prt_xml, make
    shutil.copytree(ROOT / '_extensions/ctm-stack', tmp_path / '_extensions/ctm-stack')
    shutil.copytree(LIBS, tmp_path / '_extensions/ctm-libs')
    shutil.copytree(CHECKERS, tmp_path / '_extensions/ctm-checkers')
    # The native authoring distribution is installed beside the checkers, as .github/actions/ctm-dependencies does.
    if not (tmp_path / '_extensions/ctm-checkers/native-authoring').is_dir():
        subprocess.run([sys.executable, str(Path(SOURCE) / 'tools/build_authoring.py'), '--install-extension', str(tmp_path / '_extensions/ctm-checkers')], check=True, capture_output=True)
    shutil.copytree(PACKAGE, tmp_path / '_ctm-stack-native')
    (tmp_path / 'q.xml').write_text(make([input_xml('ans1', '2*x')], [prt_xml('p', 'ans1', '2*x')], text=TEXT))
    (tmp_path / '_quarto.yml').write_text('project:\n  type: default\nformat: html\nfilters:\n  - ctm-stack\n')
    card = '```{.stack-question}\n#| label: lang-card\n#| file: q.xml\n#| question: Parity\n#| variants: 1\n```\n'
    for name, header in {'fi': 'lang: fi', 'fi-fi': 'lang: fi-FI', 'nb': 'lang: nb', 'nn': 'lang: nn-NO', 'sv': 'lang: sv', 'de': 'lang: de', 'zh-hant': 'lang: zh-Hant-TW', 'plain': 'title: No language',
                         'stack': 'stack:\n  lang: sv'}.items():
        (tmp_path / (name + '.qmd')).write_text('---\n%s\n---\n\n%s' % (header, card))


def rendered(tmp_path):
    environment = {key: value for key, value in os.environ.items() if key != 'CTM_STACK_NATIVE_PACKAGE'}
    environment.update({'CTM_COMPONENT_DEV': '1', 'CTM_VARIANTS': 'review', 'CTM_STACK_PYTHON': os.environ.get('CTM_STACK_PYTHON', sys.executable)})
    done = subprocess.run([os.environ.get('QUARTO', 'quarto'), 'render'], cwd=tmp_path, env=environment, timeout=1500, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr[:2500]
    return {name: question_html((tmp_path / (name + '.html')).read_text()) for name in ('fi', 'fi-fi', 'nb', 'nn', 'sv', 'de', 'zh-hant', 'plain', 'stack')}


def question_html(page):
    """The question text of the first variant that the page's data holds (the page also carries the source of the question, which names every language)."""
    data = re.search(r'<script type="application/json" class="ctm-stack-data">(.*?)</script>', page, re.S).group(1)
    return json.loads(data.replace('\\u003c', '<').replace('\\u003e', '>').replace('\\u0026', '&'))['variants'][0]['display']['question_html']


def test_the_blocks_of_the_question_follow_the_language_tag_of_the_page(tmp_path):
    project(tmp_path)
    pages = rendered(tmp_path)
    words = {'Derivoi.': 'fi', 'Deriver.': 'no', 'Derivera.': 'sv', 'Weifen.': 'zh', 'Differentiate.': 'other'}
    shown = {name: sorted(code for word, code in words.items() if word in html) for name, html in pages.items()}
    assert shown == {'fi': ['fi'], 'fi-fi': ['fi'], 'nb': ['no'], 'nn': ['no'], 'sv': ['sv'], 'de': ['other'], 'zh-hant': ['zh'], 'plain': ['other'], 'stack': ['sv']}, shown
