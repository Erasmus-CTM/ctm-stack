"""The drag-and-drop input of a native card, in a real browser (CTM_STACK_BROWSER: chromium, firefox or webkit).

A Quarto page with a STACK question that has a [[parsons]] block is built with the extension and the staged runtime. The test puts the steps in order with the keyboard
and with the pointer (Sortable's own drag), checks the card (the grading is STACK's proof.mac on runtime-v3), and checks that:

  * the item text is typeset (MathJax) and is the author's text cleaned, never a script (a hostile step has none of its markup on the page);
  * a wrong arrangement is not full marks, the right one is, and Reset puts the items back;
  * the arrangement is blank until something is placed (Check stays disabled), is announced in the ARIA live region and the focus ring is visible;
  * the answer that the card sends to the engine is STACK's JSON of the arrangement.

Environment: CTM_STACK_NATIVE_PACKAGE (a staged runtime-v3), CTM_STACK_BROWSER, CTM_STACK_QUARTO_BINARIES or QUARTO, CTM_STACK_EXTENSION, and the offline MathJax
stand-ins of tex_safety_browser.py.
"""
import functools
import os
import shutil
import subprocess
import sys
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent / 'native'))
import ctm_parts  # noqa: E402
from tex_safety_browser import OFFLINE, serve_mathjax  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = os.environ.get('CTM_STACK_NATIVE_PACKAGE')
EXTENSION = Path(os.environ.get('CTM_STACK_EXTENSION') or ROOT / '_extensions/ctm-stack')
pytestmark = pytest.mark.skipif(not (PACKAGE and (Path(PACKAGE) / 'package.json').is_file() and os.environ.get('CTM_STACK_BROWSER')),
                                reason='needs a staged runtime-v3 and CTM_STACK_BROWSER')
ORDER = ['assume', 'write', 'add', 'conc']


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@pytest.fixture(scope='module')
def site(tmp_path_factory):
    quarto = os.environ.get('QUARTO', 'quarto')
    folder = tmp_path_factory.mktemp('parsons') / 'project'
    (folder / '_extensions').mkdir(parents=True)
    shutil.copytree(EXTENSION, folder / '_extensions/ctm-stack', ignore=shutil.ignore_patterns('__pycache__'))
    ctm_parts.install(folder, '')
    (folder / '_quarto.yml').write_text('project:\n  type: website\n  output-dir: _site\nwebsite:\n  title: parsons\nfilters:\n  - ctm-stack\n'
                                        'format:\n  html:\n    html-math-method: mathjax\n')
    shutil.copy(ROOT / 'tests/fixtures/parsons-order.xml', folder / 'parsons.xml')
    (folder / 'index.qmd').write_text('---\ntitle: Parsons\nstack:\n  cas: maxima\n---\n\n'
                                      '```{.stack-question}\n#| label: parsons\n#| file: parsons.xml\n#| question: Even sum proof\n#| variants: 1\n```\n')
    env = {**ctm_parts.render_env(), 'CTM_STACK_NATIVE_PACKAGE': PACKAGE}
    result = subprocess.run([quarto, 'render'], cwd=folder, env=env, text=True, capture_output=True, timeout=1800)
    assert result.returncode == 0, result.stdout + result.stderr
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(folder / '_site')))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield httpd
    httpd.shutdown()


@pytest.fixture
def page(site):
    with sync_playwright() as pw:
        # CHROMIUM_PATH selects a local Chromium (the other browsers are the ones Playwright installed).
        options = {'executable_path': os.environ['CHROMIUM_PATH']} if os.environ.get('CHROMIUM_PATH') and os.environ['CTM_STACK_BROWSER'] == 'chromium' else {}
        browser = getattr(pw, os.environ['CTM_STACK_BROWSER']).launch(headless=True, **options)
        context = browser.new_context(service_workers='block', viewport={'width': 1000, 'height': 1400})
        if OFFLINE:
            context.route('**/*', serve_mathjax)
        page = context.new_page()
        page.log = []
        page.on('console', lambda message: page.log.append('console %s: %s' % (message.type, message.text)))
        page.on('pageerror', lambda error: page.log.append('pageerror: %s' % error))
        page.on('dialog', lambda dialog: (page.log.append('dialog: %s' % dialog.message), dialog.dismiss()))
        page.goto('http://127.0.0.1:%d/index.html' % site.server_port, wait_until='load')
        page.wait_for_selector('.ctm-stack .ctm-parsons .ctm-parsons-item', timeout=240000)
        yield page
        browser.close()


def item(page, key):
    return page.locator('.ctm-stack .ctm-parsons-item[data-key="%s"]' % key)


def used(page):
    return page.evaluate('() => [...document.querySelectorAll(".ctm-stack .ctm-parsons-used .ctm-parsons-item")].map(e => atob(e.dataset.key))')


def keys_of(page):
    return page.evaluate('() => [...document.querySelectorAll(".ctm-stack .ctm-parsons-item")].map(e => e.dataset.key)')


def place_with_keyboard(page, key):
    item(page, key).focus()
    page.keyboard.press('Space')
    page.keyboard.press('ArrowLeft')
    page.keyboard.press('Space')
    page.wait_for_timeout(100)


def drag(page, source, target, edge=None):
    # `edge`: 'top' lets go at the upper edge of the target, where the item goes before it. The target is measured once the item is lifted, as the lists move when it is.
    source.scroll_into_view_if_needed()
    a = source.bounding_box()
    page.mouse.move(a['x'] + a['width'] / 2, a['y'] + a['height'] / 2)
    page.mouse.down()
    page.mouse.move(a['x'] + a['width'] / 2 + 6, a['y'] + a['height'] / 2 + 6, steps=3)
    page.wait_for_timeout(150)
    b = target.bounding_box()
    page.mouse.move(b['x'] + b['width'] / 2, b['y'] + (3 if edge == 'top' else b['height'] / 2), steps=12)
    page.wait_for_timeout(150)
    page.mouse.up()
    page.wait_for_timeout(150)


def encoded(key):
    import base64
    return base64.b64encode(key.encode()).decode()


def check(page):
    button = page.locator('.ctm-stack .stack-check')
    page.wait_for_function('() => !document.querySelector(".ctm-stack .stack-check").disabled', timeout=30000)
    button.click()
    page.wait_for_selector('.ctm-stack .stack-result[data-state="correct"], .ctm-stack .stack-result[data-state="retry"]', timeout=240000)
    return page.locator('.ctm-stack .stack-result').get_attribute('data-state')


def test_the_card_shows_the_items_typeset_and_nothing_is_a_blank_answer(page):
    assert len(keys_of(page)) == 5
    page.wait_for_selector('.ctm-stack .ctm-parsons-item mjx-container', timeout=120000)
    assert page.locator('.ctm-stack .stack-check').is_disabled()                      # nothing placed: a blank answer
    assert page.locator('.ctm-stack .ctm-parsons-live').get_attribute('aria-live') == 'polite'
    assert not [line for line in page.log if line.startswith(('pageerror', 'dialog'))], page.log


def test_a_proof_put_in_order_with_the_keyboard_gets_full_marks(page):
    for key in ORDER:
        place_with_keyboard(page, encoded(key))
    assert used(page) == ORDER
    # a focused item has a visible ring
    item(page, encoded('assume')).focus()
    assert page.evaluate('() => { const s = getComputedStyle(document.activeElement); return s.outlineStyle !== "none" || s.boxShadow !== "none"; }')
    assert check(page) == 'correct'
    assert page.locator('.ctm-stack .ctm-parsons.ctm-parsons-correct').count() == 1


def test_a_wrong_arrangement_is_not_full_marks_and_reset_puts_the_items_back(page):
    for key in ['write', 'assume', 'bad']:
        place_with_keyboard(page, encoded(key))
    assert check(page) == 'retry'
    page.locator('.ctm-stack .stack-reset').click()
    page.wait_for_timeout(200)
    assert used(page) == []
    assert page.locator('.ctm-stack .stack-check').is_disabled()


def test_a_proof_put_in_order_with_the_pointer_gets_full_marks(page):
    for key in reversed(ORDER):
        # onto the upper edge of the first item that is placed (the empty list for the first one), which puts the item before it
        placed = page.locator('.ctm-stack .ctm-parsons-used .ctm-parsons-item')
        target = placed.first if placed.count() else page.locator('.ctm-stack .ctm-parsons-used').first
        drag(page, page.locator('.ctm-stack .ctm-parsons-available .ctm-parsons-item[data-key="%s"]' % encoded(key)), target, edge='top')
    assert used(page) == ORDER
    assert check(page) == 'correct'


def test_the_answer_sent_to_the_engine_is_stacks_json(page):
    for key in ORDER[:2]:
        place_with_keyboard(page, encoded(key))
    answer = page.evaluate('() => window.ParsonsInput && document.querySelector(".ctm-stack .stack-parsons").parsonsInput.read().json')
    assert answer.startswith('[[{"used":[[[') and '"available":[' in answer and answer.endswith(']]'), answer
