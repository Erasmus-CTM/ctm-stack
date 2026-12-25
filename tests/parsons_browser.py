"""The drag-and-drop input of a native card, in a real browser (CTM_STACK_BROWSER: chromium, firefox or webkit).

A Quarto page with a STACK question that has a [[parsons]] block is built with the extension and the staged runtime. The test puts the steps in order with the keyboard
and with the pointer (Sortable's own drag), checks the card (the grading is STACK's proof.mac on runtime-v4), and checks that:

  * the item text is typeset (MathJax) and is the author's text cleaned, never a script (a hostile step has none of its markup on the page);
  * a wrong arrangement is not full marks, the right one is, and Reset puts the items back;
  * the arrangement is blank until something is placed (Check stays disabled), is announced in the ARIA live region and the focus ring is visible;
  * the answer that the card sends to the engine is STACK's JSON of the arrangement;
  * a proof is STACK's one ordered list: its header is "Construct your solution here:", the list is named by it, the announcements use it, and the screen-reader
    text of a step is the author's text, not the glyphs that the typesetting made of it;
  * an input with allowempty grades the emptied arrangement (the JSON state with nothing placed) and does not treat it as blank;
  * a page that lacks the widget shows a visible, translated notice in place of the input, and the card stays usable otherwise.

Environment: CTM_STACK_NATIVE_PACKAGE (a staged runtime-v4), CTM_STACK_BROWSER, CTM_STACK_QUARTO_BINARIES or QUARTO, CTM_STACK_EXTENSION, and the offline MathJax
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
from playwright.sync_api import TimeoutError as BrowserTimeout, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent / 'native'))
import ctm_parts  # noqa: E402
from tex_safety_browser import OFFLINE, serve_mathjax  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = os.environ.get('CTM_STACK_NATIVE_PACKAGE')
EXTENSION = Path(os.environ.get('CTM_STACK_EXTENSION') or ROOT / '_extensions/ctm-stack')
pytestmark = pytest.mark.skipif(not (PACKAGE and (Path(PACKAGE) / 'package.json').is_file() and os.environ.get('CTM_STACK_BROWSER')),
                                reason='needs a staged runtime-v4 and CTM_STACK_BROWSER')
ORDER = ['assume', 'write', 'add', 'conc']


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def build(tmp_path_factory, name, source):
    quarto = os.environ.get('QUARTO', 'quarto')
    folder = tmp_path_factory.mktemp(name) / 'project'
    (folder / '_extensions').mkdir(parents=True)
    shutil.copytree(EXTENSION, folder / '_extensions/ctm-stack', ignore=shutil.ignore_patterns('__pycache__'))
    ctm_parts.install(folder, '')
    (folder / '_quarto.yml').write_text('project:\n  type: website\n  output-dir: _site\nwebsite:\n  title: parsons\nfilters:\n  - ctm-stack\n'
                                        'format:\n  html:\n    html-math-method: mathjax\n')
    (folder / 'parsons.xml').write_text(source)
    (folder / 'index.qmd').write_text('---\ntitle: Parsons\nstack:\n  cas: maxima\n---\n\n'
                                      '```{.stack-question}\n#| label: parsons\n#| file: parsons.xml\n#| question: Even sum proof\n#| variants: 1\n```\n')
    env = {**ctm_parts.render_env(), 'CTM_STACK_NATIVE_PACKAGE': PACKAGE}
    result = subprocess.run([quarto, 'render'], cwd=folder, env=env, text=True, capture_output=True, timeout=1800)
    assert result.returncode == 0, result.stdout + result.stderr
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(folder / '_site')))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


FIXTURE = (ROOT / 'tests/fixtures/parsons-order.xml').read_text()


@pytest.fixture(scope='module')
def site(tmp_path_factory):
    httpd = build(tmp_path_factory, 'parsons', FIXTURE)
    yield httpd
    httpd.shutdown()


@pytest.fixture(scope='module')
def empty_site(tmp_path_factory):
    assert '<options></options>' in FIXTURE
    httpd = build(tmp_path_factory, 'parsons-empty', FIXTURE.replace('<options></options>', '<options>allowempty</options>'))
    yield httpd
    httpd.shutdown()


def open_page(site, ready='.ctm-stack .ctm-parsons .ctm-parsons-item', abort=None):
    """A page of the built site in the browser selected by CTM_STACK_BROWSER; `abort` is a pattern of requests that fail (the widget script)."""
    with sync_playwright() as pw:
        # CHROMIUM_PATH selects a local Chromium (the other browsers are the ones Playwright installed).
        options = {'executable_path': os.environ['CHROMIUM_PATH']} if os.environ.get('CHROMIUM_PATH') and os.environ['CTM_STACK_BROWSER'] == 'chromium' else {}
        browser = getattr(pw, os.environ['CTM_STACK_BROWSER']).launch(headless=True, **options)
        context = browser.new_context(service_workers='block', viewport={'width': 1000, 'height': 1400})
        if OFFLINE:
            context.route('**/*', serve_mathjax)
        if abort:
            context.route(abort, lambda route: route.abort())
        page = context.new_page()
        page.log = []
        page.on('console', lambda message: page.log.append('console %s: %s' % (message.type, message.text)))
        page.on('pageerror', lambda error: page.log.append('pageerror: %s' % error))
        page.on('dialog', lambda dialog: (page.log.append('dialog: %s' % dialog.message), dialog.dismiss()))
        page.goto('http://127.0.0.1:%d/index.html' % site.server_port, wait_until='load')
        page.wait_for_selector(ready, timeout=240000)
        yield page
        browser.close()


@pytest.fixture
def page(site):
    yield from open_page(site)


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
    result = page.locator('.ctm-stack .stack-result')
    try:
        page.wait_for_selector('.ctm-stack .stack-result[data-state="correct"], .ctm-stack .stack-result[data-state="retry"]', timeout=240000)
    except BrowserTimeout:
        pytest.fail(f"STACK gave no grading verdict. Result: {result.text_content()!r}. Browser log: {page.log[-10:]}", pytrace=False)
    return result.get_attribute('data-state')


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


def test_export_preserves_the_placed_text_and_clear_removes_the_saved_proof(page):
    for key in ['write', 'assume']:
        place_with_keyboard(page, encoded(key))
    text = [item(page, encoded(key)).get_attribute('data-text') for key in ['write', 'assume']]
    assert '\n'.join(text) in page.evaluate('CTMExport.open().markdown')
    page.evaluate('CTMStore.clearPage()')
    page.wait_for_timeout(400)
    assert used(page) == []
    assert not page.evaluate("localStorage.getItem(CTMStore.key('parsons'))")


def test_a_wrong_arrangement_is_not_full_marks_and_reset_puts_the_items_back(page):
    for key in ['write', 'assume', 'bad']:
        place_with_keyboard(page, encoded(key))
    assert check(page) == 'retry'
    page.locator('.ctm-stack .stack-reset').click()
    page.wait_for_timeout(200)
    assert used(page) == []
    assert page.locator('.ctm-stack .stack-check').is_disabled()


def watch_states(page):
    """Records every state the result box goes through, so a test can count the actions a key started."""
    page.evaluate("""() => {
        window.__states = [];
        const box = document.querySelector('.ctm-stack .stack-result');
        new MutationObserver(() => window.__states.push(box.dataset.state || '')).observe(box, {attributes: true, attributeFilter: ['data-state']});
    }""")


def test_enter_picks_an_item_up_and_does_not_check_while_ctrl_or_cmd_enter_checks_once(page):
    for key in ORDER:
        place_with_keyboard(page, encoded(key))
    watch_states(page)
    first = item(page, encoded(ORDER[0]))
    first.focus()
    assert first.get_attribute('aria-keyshortcuts') == 'Control+Enter Meta+Enter'
    page.keyboard.press('Enter')                        # the item's own key: picks it up, no check
    page.keyboard.press('Escape')
    page.wait_for_timeout(500)
    assert page.evaluate('() => window.__states') == []
    page.keyboard.press('Control+Enter')                # one check, and the second quick press is ignored while it runs
    page.keyboard.press('Meta+Enter')
    page.wait_for_selector('.ctm-stack .stack-result[data-state="correct"]', timeout=240000)
    page.wait_for_timeout(500)
    states = page.evaluate('() => window.__states')
    assert states.count('loading') == 1 and states[-1] == 'correct', states
    assert not [line for line in page.log if line.startswith(('pageerror', 'dialog'))], page.log


def typeset_and_still(page):
    """Waits until MathJax has typeset the items and the lists have stopped moving.

    The items are typeset after the page loads, and that changes their heights and so the positions of both lists. A drag that starts
    during it is measured against boxes that are about to move: on WebKit the first drop is then sometimes lost (the first item of
    the proof never reached the list). Every other test of this file waits for the typeset items too."""
    page.wait_for_selector('.ctm-stack .ctm-parsons-item mjx-container', timeout=120000)
    page.evaluate('() => window.MathJax && MathJax.startup && MathJax.startup.promise')
    page.wait_for_function("""() => new Promise(resolve => {
        const boxes = () => [...document.querySelectorAll('.ctm-stack .ctm-parsons-item, .ctm-stack .ctm-parsons-used')]
          .map(e => { const r = e.getBoundingClientRect(); return [r.x, r.y, r.width, r.height].map(Math.round).join(','); }).join(';');
        const before = boxes();
        requestAnimationFrame(() => requestAnimationFrame(() => resolve(boxes() === before)));
      })""", timeout=30000)


def test_a_proof_put_in_order_with_the_pointer_gets_full_marks(page):
    typeset_and_still(page)
    for placed_so_far, key in enumerate(reversed(ORDER)):
        # onto the upper edge of the first item that is placed (the empty list for the first one), which puts the item before it
        placed = page.locator('.ctm-stack .ctm-parsons-used .ctm-parsons-item')
        target = placed.first if placed.count() else page.locator('.ctm-stack .ctm-parsons-used').first
        drag(page, page.locator('.ctm-stack .ctm-parsons-available .ctm-parsons-item[data-key="%s"]' % encoded(key)), target, edge='top')
        # The drop is done when the list holds one more item; the next drag is measured after that, not after a fixed pause.
        page.wait_for_function('n => document.querySelectorAll(".ctm-stack .ctm-parsons-used .ctm-parsons-item").length === n', arg=placed_so_far + 1, timeout=10000)
        typeset_and_still(page)
    assert used(page) == ORDER
    assert check(page) == 'correct'


def test_the_answer_sent_to_the_engine_is_stacks_json(page):
    for key in ORDER[:2]:
        place_with_keyboard(page, encoded(key))
    answer = page.evaluate('() => window.ParsonsInput && document.querySelector(".ctm-stack .stack-parsons").parsonsInput.read().json')
    assert answer.startswith('[[{"used":[[[') and '"available":[' in answer and answer.endswith(']]'), answer


def test_a_proof_is_one_ordered_list_with_stacks_header_name_and_announcements(page):
    # The engine's spec for a proof has no column count, so the widget is in its proof mode (one ordered list), not a group of one column.
    spec = page.evaluate('() => JSON.parse(document.querySelector(".ctm-stack .stack-parsons").dataset.parsonsSpec)')
    assert spec.get('mode') == 'proof' and not spec.get('columns'), spec
    root = page.locator('.ctm-stack .ctm-parsons').first
    assert root.get_attribute('data-mode') == 'proof'
    header = page.locator('.ctm-stack .ctm-parsons-head').first.text_content().strip()
    assert header == 'Construct your solution here:', header
    assert page.locator('.ctm-stack .ctm-parsons-used').first.get_attribute('aria-label') == header
    # a move is announced with the list's name, not "column 1"
    page.wait_for_selector('.ctm-stack .ctm-parsons-item mjx-container', timeout=120000)
    place_with_keyboard(page, encoded('assume'))
    page.wait_for_function('() => document.querySelector(".ctm-stack .ctm-parsons-live").textContent.length > 0')
    announcement = page.locator('.ctm-stack .ctm-parsons-live').text_content()
    assert 'Construct your solution here' in announcement and 'column 1' not in announcement.lower(), announcement
    assert not [line for line in page.log if line.startswith(('pageerror', 'dialog'))], page.log


def test_the_header_of_a_proof_is_translated_by_the_catalogue_the_card_loads(page):
    # The widget takes the text of the card's language from the catalogue of the page (the card passes its table, `data-lang`).
    assert page.evaluate('() => window.CTMLocales.table("parsons", "nb").usedHeader') == 'Bygg løsningen din her:'
    assert page.evaluate('() => window.CTMLocales.table("parsons", "en").usedHeader') == 'Construct your solution here:'
    assert page.evaluate('() => window.CTMLocales.table("ctm-stack", "nb").parsonsMissing').startswith('Dra-og-slipp')


def test_the_text_that_a_screen_reader_gets_is_the_authors_text_not_the_typeset_glyphs(page):
    page.wait_for_selector('.ctm-stack .ctm-parsons-item mjx-container', timeout=120000)
    rows = page.evaluate('() => [...document.querySelectorAll(".ctm-stack .ctm-parsons-item")].map(e => [e.getAttribute("data-text"), e.textContent.replace(/\\s+/g, " ").trim()])')
    assert all(text for text, _ in rows), rows
    # data-text is the text of the step as it was before MathJax replaced the formulas, without the delimiters of the formulas, while the live text now holds the glyphs
    by_start = {text.split()[0]: (text, live) for text, live in rows}
    assert by_start['Let'][0] == 'Let m and n be even numbers.', rows
    assert all('mjx' not in text.lower() for text, _ in rows), rows
    assert any(text != live for text, live in rows), rows
    page.wait_for_selector('.ctm-stack .ctm-parsons-item mjx-container', timeout=120000)
    place_with_keyboard(page, encoded('assume'))
    assert 'Let m and n be even numbers.' in page.locator('.ctm-stack .ctm-parsons-live').text_content()


def test_an_emptied_arrangement_is_an_answer_when_the_input_allows_it(empty_site):
    for page in open_page(empty_site):
        page.wait_for_function('() => !document.querySelector(".ctm-stack .stack-check").disabled', timeout=30000)   # nothing placed, and Check is there
        sent = page.evaluate('() => document.querySelector(".ctm-stack .stack-parsons").parsonsInput.read().json')
        assert sent.startswith('[[{"used":') and '"available":[' in sent, sent
        assert check(page) == 'retry'                                                    # graded (nothing placed earns nothing), not "answer first"
        text = page.locator('.ctm-stack .stack-result').text_content()
        assert 'Invalid' not in text and 'could not' not in text.lower(), text
        assert not [line for line in page.log if line.startswith(('pageerror', 'dialog'))], page.log


def test_without_allowempty_nothing_placed_is_still_blank(page):
    assert page.locator('.ctm-stack .stack-check').is_disabled()


def test_a_page_without_the_widget_says_so_in_place_of_the_input(site):
    # The widget script fails to load (an older CTM Assessment, a blocked file): the learner sees a notice, the page does not fail.
    for page in open_page(site, ready='.ctm-stack .stack-parsons-missing', abort='**/ctm-parsons-input*.js'):
        notice = page.locator('.ctm-stack .stack-parsons-missing')
        assert notice.count() == 1 and notice.get_attribute('role') == 'alert'
        assert 'Update CTM Assessment' in notice.text_content(), notice.text_content()
        assert page.locator('.ctm-stack .stack-parsons').count() == 0
        assert not [line for line in page.log if line.startswith(('pageerror', 'dialog'))], page.log
        assert page.locator('.ctm-stack .stack-check').is_disabled()                      # there is no answer to send
