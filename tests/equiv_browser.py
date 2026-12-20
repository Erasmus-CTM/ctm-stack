"""The equivalence reasoning input of a native card, in a real browser (CTM_STACK_BROWSER: chromium, firefox or webkit).

A Quarto page with a STACK question that has an `equiv` input is built with the extension and the staged runtime. The tests write an argument line by line
(the keyboard of a learner), check the card (STACK's own ATEquiv on runtime-v4) and check that:

  * a chain of equivalent steps has full marks, with the argument and the signs of STACK in the feedback, and a wrong step is a valid answer that is marked down,
    with the argument that shows where it breaks (a red arrow);
  * lines that are not input (Lisp, an assignment) are refused with a message on the line before anything is sent to Maxima, and nothing of the answer's text is
    ever markup on the page (the text of a line, the message of a line and a comment are set as text);
  * the runtime comes from the page's own server and every other origin is refused (the page works offline once it is loaded);
  * on a phone (Pixel 7, iPhone 13) and on a desktop the boxes are 16px or more with targets of 44px and the page does not scroll sideways;
  * a page that lacks the widget shows a visible notice in place of the input, and the card stays usable otherwise;
  * two equivalence reasoning cells with different options (as math-exercise has them, sharing the page's one equivalence worker) and a native
    card, checked in turn and at the same time, each give the verdict that a fresh page gives for that cell or card alone.

Environment: CTM_STACK_NATIVE_PACKAGE (a staged runtime-v4), CTM_STACK_BROWSER, QUARTO, CTM_STACK_EXTENSION, CTM_LIBS_EXTENSION and CTM_CHECKERS_EXTENSION, and the
offline MathJax stand-ins of tex_safety_browser.py. CTM_EQUIV_SHOTS names a folder where the screenshots of the card are saved.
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
SHOTS = os.environ.get('CTM_EQUIV_SHOTS')
pytestmark = pytest.mark.skipif(not (PACKAGE and (Path(PACKAGE) / 'package.json').is_file() and os.environ.get('CTM_STACK_BROWSER')),
                                reason='needs a staged runtime-v4 and CTM_STACK_BROWSER')
CHAIN = ['x^2-1=0', '(x-1)*(x+1)=0', 'x=1 or x=-1']
FIXTURE = (ROOT / 'tests/fixtures/equiv-chain.xml').read_text()


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@pytest.fixture(scope='module')
def site(tmp_path_factory):
    quarto = os.environ.get('QUARTO', 'quarto')
    folder = tmp_path_factory.mktemp('equiv') / 'project'
    (folder / '_extensions').mkdir(parents=True)
    shutil.copytree(EXTENSION, folder / '_extensions/ctm-stack', ignore=shutil.ignore_patterns('__pycache__'))
    ctm_parts.install(folder, '')
    (folder / '_quarto.yml').write_text('project:\n  type: website\n  output-dir: _site\nwebsite:\n  title: equiv\nfilters:\n  - ctm-stack\n'
                                        'format:\n  html:\n    html-math-method: mathjax\n')
    (folder / 'equiv.xml').write_text(FIXTURE)
    (folder / 'index.qmd').write_text('---\ntitle: Equivalence reasoning\nstack:\n  cas: maxima\n---\n\n'
                                      '```{.stack-question}\n#| label: equiv\n#| file: equiv.xml\n#| question: Solve a quadratic in steps\n#| variants: 1\n```\n')
    env = {**ctm_parts.render_env(), 'CTM_STACK_NATIVE_PACKAGE': PACKAGE}
    result = subprocess.run([quarto, 'render'], cwd=folder, env=env, text=True, capture_output=True, timeout=1800)
    assert result.returncode == 0, result.stdout + result.stderr
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(folder / '_site')))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield httpd
    httpd.shutdown()


def open_page(site, device=None, width=1000, abort=None, ready='.ctm-stack .ctm-equiv .ctm-equiv-input'):
    """A page of the built site in the browser selected by CTM_STACK_BROWSER; `device` is a Playwright device, `abort` a pattern of requests that fail."""
    with sync_playwright() as pw:
        options = {'executable_path': os.environ['CHROMIUM_PATH']} if os.environ.get('CHROMIUM_PATH') and os.environ['CTM_STACK_BROWSER'] == 'chromium' else {}
        browser = getattr(pw, os.environ['CTM_STACK_BROWSER']).launch(headless=True, **options)
        descriptor = dict(pw.devices[device]) if device else {}
        descriptor.pop('default_browser_type', None)
        if os.environ['CTM_STACK_BROWSER'] == 'firefox':
            descriptor.pop('is_mobile', None)
        descriptor.setdefault('viewport', {'width': width, 'height': 1400})
        context = browser.new_context(service_workers='block', **descriptor)
        page = context.new_page()
        page.outside = []
        origin = 'http://127.0.0.1:%d' % site.server_port
        page.on('request', lambda request: page.outside.append(request.url) if not request.url.startswith((origin, 'data:', 'blob:')) else None)
        if OFFLINE:
            context.route('**/*', serve_mathjax)
        if abort:
            context.route(abort, lambda route: route.abort())
        page.log = []
        page.on('console', lambda message: page.log.append('console %s: %s' % (message.type, message.text)))
        page.on('pageerror', lambda error: page.log.append('pageerror: %s' % error))
        page.on('dialog', lambda dialog: (page.log.append('dialog: %s' % dialog.message), dialog.dismiss()))
        page.goto(origin + '/index.html', wait_until='load')
        page.wait_for_selector(ready, timeout=240000)
        yield page
        browser.close()


@pytest.fixture
def page(site):
    yield from open_page(site)


def write(page, lines):
    """What a learner does: the first box is emptied, then each line is typed and Enter starts the next."""
    while page.locator('.ctm-stack .ctm-equiv-input').count() > 1:
        page.locator('.ctm-stack .ctm-equiv-remove').last.click()
    box = page.locator('.ctm-stack .ctm-equiv-input').first
    box.click()
    box.fill('')
    for index, text in enumerate(lines):
        page.keyboard.type(text, delay=2)
        if index < len(lines) - 1:
            page.keyboard.press('Enter')


def check(page):
    page.wait_for_function('() => !document.querySelector(".ctm-stack .stack-check").disabled', timeout=30000)
    page.locator('.ctm-stack .stack-check').click()
    page.wait_for_selector('.ctm-stack .stack-result[data-state]:not([data-state="loading"])', timeout=240000)
    # The input is verified first (STACK's mustverify): the card says so and the learner presses Check again.
    if 'press Check again' in page.locator('.ctm-stack .stack-result').inner_text():
        page.locator('.ctm-stack .stack-check').click()
        page.wait_for_function('() => { const r = document.querySelector(".ctm-stack .stack-result"); return r.dataset.state && r.dataset.state !== "loading" && !/press Check again/.test(r.innerText); }', timeout=240000)
    return page.locator('.ctm-stack .stack-result').get_attribute('data-state')


def validate(page):
    page.wait_for_function('() => !document.querySelector(".ctm-stack .stack-validate").disabled', timeout=30000)
    page.locator('.ctm-stack .stack-validate').click()


def problems(page):
    return [line for line in page.log if line.startswith(('pageerror', 'dialog'))]


def shot(page, name):
    if SHOTS:
        Path(SHOTS).mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(Path(SHOTS) / name), full_page=True)


@pytest.fixture(scope='module')
def kinds_site(tmp_path_factory):
    """A page of three cards: a text area, a radio choice and an equivalence reasoning input (the keys that check, from each)."""
    quarto = os.environ.get('QUARTO', 'quarto')
    folder = tmp_path_factory.mktemp('kinds') / 'project'
    (folder / '_extensions').mkdir(parents=True)
    shutil.copytree(EXTENSION, folder / '_extensions/ctm-stack', ignore=shutil.ignore_patterns('__pycache__'))
    ctm_parts.install(folder, '')
    (folder / '_quarto.yml').write_text('project:\n  type: website\n  output-dir: _site\nwebsite:\n  title: keys\nfilters:\n  - ctm-stack\n'
                                        'format:\n  html:\n    html-math-method: mathjax\n')
    page = '---\ntitle: Keys\nstack:\n  cas: maxima\n---\n\n'
    for label, name, source in (('k-area', 'Text area', 'input-textarea.xml'), ('k-radio', 'Radio', 'input-radio.xml'), ('k-equiv', 'Solve a quadratic in steps', 'equiv-chain.xml')):
        (folder / source).write_text((ROOT / 'tests/fixtures' / source).read_text())
        page += '```{.stack-question}\n#| label: %s\n#| file: %s\n#| question: %s\n#| variants: 1\n```\n\n' % (label, source, name)
    (folder / 'index.qmd').write_text(page)
    env = {**ctm_parts.render_env(), 'CTM_STACK_NATIVE_PACKAGE': PACKAGE}
    result = subprocess.run([quarto, 'render'], cwd=folder, env=env, text=True, capture_output=True, timeout=1800)
    assert result.returncode == 0, result.stdout + result.stderr
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(folder / '_site')))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield httpd
    httpd.shutdown()


@pytest.fixture
def kinds(kinds_site):
    yield from open_page(kinds_site, ready='.ctm-stack[data-stack-id="k-equiv"] .ctm-equiv-input')


def states_of(page, label):
    return page.evaluate("label => (window.__states || {})[label] || []", label)


def watch(page, label):
    page.evaluate("""label => {
        window.__states = window.__states || {};
        window.__states[label] = [];
        const box = document.querySelector('.ctm-stack[data-stack-id="' + label + '"] .stack-result');
        new MutationObserver(() => window.__states[label].push(box.dataset.state || '')).observe(box, {attributes: true, attributeFilter: ['data-state']});
    }""", label)


def settled(page, label):
    page.wait_for_function("""label => { const r = document.querySelector('.ctm-stack[data-stack-id="' + label + '"] .stack-result'); return r.dataset.state && r.dataset.state !== 'loading'; }""", arg=label, timeout=240000)
    page.wait_for_timeout(500)


# What a math-exercise page with equivalence reasoning cells loads from this extension (native/equiv-assets.lua), without that extension: the
# client and the worker of the cells, and the identity of the runtime package, which a cell passes to CTMEquivRuntime.open.
EQUIV_CELLS = """
function Pandoc(doc)
  local folder = pandoc.path.join({quarto.project.directory, '_extensions', 'ctm-stack'})
  local hash = dofile(pandoc.path.join({folder, 'native', 'equiv-assets.lua'}))({folder = folder, project = quarto.project.directory})
  doc.blocks:insert(pandoc.RawBlock('html', '<script>window.equivPackageHash = "' .. hash .. '";</script>'))
  return doc
end
"""
# Two cells with the same lines and model answer: A assumes positive variables and allows calculus, B has the default options, so that
# x^2=4 to x=2 is an equivalence for A only.
CELL = {'answer': 'x^2=4\nx=2', 'teacher': 'x^2=4\nx=2'}
CELLS = {'A': {'assumepos': True, 'calculus': True}, 'B': {}}


@pytest.fixture(scope='module')
def mixed_site(tmp_path_factory):
    """A page with a native card (equivalence reasoning, graded in the card's worker) and the two cells above (graded in the page's one
    equivalence worker, which the first check starts)."""
    quarto = os.environ.get('QUARTO', 'quarto')
    folder = tmp_path_factory.mktemp('mixed') / 'project'
    (folder / '_extensions').mkdir(parents=True)
    shutil.copytree(EXTENSION, folder / '_extensions/ctm-stack', ignore=shutil.ignore_patterns('__pycache__'))
    ctm_parts.install(folder, '')
    (folder / '_quarto.yml').write_text('project:\n  type: website\n  output-dir: _site\nwebsite:\n  title: mixed\nfilters:\n  - ctm-stack\n  - cells.lua\n'
                                        'format:\n  html:\n    html-math-method: mathjax\n')
    (folder / 'cells.lua').write_text(EQUIV_CELLS)
    (folder / 'equiv.xml').write_text(FIXTURE)
    (folder / 'index.qmd').write_text('---\ntitle: Cells and a card\nstack:\n  cas: maxima\n---\n\n'
                                      '```{.stack-question}\n#| label: equiv\n#| file: equiv.xml\n#| question: Solve a quadratic in steps\n#| variants: 1\n```\n')
    env = {**ctm_parts.render_env(), 'CTM_STACK_NATIVE_PACKAGE': PACKAGE}
    result = subprocess.run([quarto, 'render'], cwd=folder, env=env, text=True, capture_output=True, timeout=1800)
    assert result.returncode == 0, result.stdout + result.stderr
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(folder / '_site')))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield httpd
    httpd.shutdown()


def count_workers(page):
    page.evaluate("""() => { window.__workers = []; window.Worker = new Proxy(window.Worker, {construct(target, args) {
        window.__workers.push(String(args[0])); return new target(...args); }}); }""")


def start_cell(page, name):
    """A cell's check as math-exercise makes it (the page's shared client), not awaited: its verdict is read with verdict()."""
    page.evaluate("""([name, cell, options]) => {
        window.__cells = window.__cells || {};
        window.__cells[name] = CTMEquivRuntime.open({packageHash: window.equivPackageHash}).grade({...cell, options}).catch(error => ({error: String(error)}));
    }""", [name, CELL, CELLS[name]])


def verdict(page, name):
    return page.evaluate('name => window.__cells[name]', name)


def grade_cell(page, name):
    start_cell(page, name)
    return verdict(page, name)


def card_verdict(page):
    return check(page), page.locator('.ctm-stack .stack-result .stack-verdict').first.inner_text()


def test_two_equivalence_cells_and_a_native_card_checked_in_turn_give_the_verdicts_of_a_fresh_page(mixed_site):
    # Each alone on a fresh page: the verdict to expect.
    alone = {}
    for name in CELLS:
        for page in open_page(mixed_site):
            alone[name] = grade_cell(page, name)
            assert not problems(page), page.log
    assert 'error' not in alone['A'] and 'error' not in alone['B'], alone
    assert (alone['A']['passed'], alone['A']['score']) == (True, 1)
    assert (alone['B']['status'], alone['B']['passed'], alone['B']['score']) == ('graded', False, 0)
    for page in open_page(mixed_site):
        write(page, CHAIN)
        card_right = card_verdict(page)
        write(page, ['x^2-1=0', 'x=1'])
        card_wrong = card_verdict(page)
        assert not problems(page), page.log
    assert card_right[0] == 'correct' and card_wrong[0] != 'correct', (card_right, card_wrong)

    # All on one page, one after the other and at the same time: A, the card, B, A while the card is checked, B and A together, B.
    for page in open_page(mixed_site):
        count_workers(page)
        seen = [('A', grade_cell(page, 'A'))]
        write(page, CHAIN)
        assert card_verdict(page) == card_right
        seen.append(('B', grade_cell(page, 'B')))
        start_cell(page, 'A')
        write(page, ['x^2-1=0', 'x=1'])
        assert card_verdict(page) == card_wrong
        seen.append(('A', verdict(page, 'A')))
        start_cell(page, 'B')
        start_cell(page, 'A')
        seen += [('B', verdict(page, 'B')), ('A', verdict(page, 'A'))]
        seen.append(('B', grade_cell(page, 'B')))
        for number, (name, found) in enumerate(seen):
            assert found == alone[name], (number, name, found, alone[name])
        assert not any(found['passed'] or found['score'] for name, found in seen if name == 'B')
        # One equivalence worker for both cells (the card has its own).
        assert sum(url.endswith('/equiv-worker.js') for url in page.evaluate('window.__workers')) == 1, page.evaluate('window.__workers')
        assert not problems(page), page.log


def test_export_reads_live_answers_and_restores_unfinished_lines(kinds):
    page = kinds
    area = page.locator('[data-stack-id="k-area"] textarea.stack-answer')
    area.fill('x+\n  11')
    choice = page.locator('[data-stack-id="k-radio"] input[type="radio"]').last
    choice.check()
    lines = page.locator('[data-stack-id="k-equiv"] .ctm-equiv-input')
    lines.first.fill('x^2-1=0')
    lines.first.press('Enter')
    lines.nth(1).press('Enter')
    lines.nth(2).fill(' (x-1)*(x+1)=0 ')
    exported = page.evaluate('CTMExport.open().markdown')
    assert exported.index('k-area') < exported.index('k-radio') < exported.index('k-equiv')
    assert 'x+\n  11' in exported and 'x^2-1=0\n\n (x-1)*(x+1)=0 ' in exported
    assert '2' in exported.split('k-radio')[1].split('k-equiv')[0]
    page.reload()
    lines.nth(2).wait_for()
    assert lines.nth(1).input_value() == ''
    assert lines.nth(2).input_value() == ' (x-1)*(x+1)=0 '
    assert area.input_value() == 'x+\n  11' and choice.is_checked()
    page.evaluate('CTMStore.setEnabled(false)')
    area.fill('unsaved notes')
    assert 'unsaved notes' in page.evaluate('CTMExport.open().html')
    assert not page.evaluate("localStorage.getItem(CTMStore.key('k-area'))")
    assert not problems(page), page.log


def test_ctrl_and_cmd_enter_check_once_from_a_text_area_a_choice_and_an_equivalence_line(kinds):
    page = kinds
    # a text area: Enter and Shift+Enter write a new line, Ctrl+Enter (and Cmd+Enter) act, and a quick second press runs no second action
    area = page.locator('.ctm-stack[data-stack-id="k-area"] textarea.stack-answer')
    area.fill('x=1')
    watch(page, 'k-area')
    area.focus()
    assert area.get_attribute('aria-keyshortcuts') == 'Control+Enter Meta+Enter'
    page.keyboard.press('Enter')
    page.keyboard.press('Shift+Enter')
    page.keyboard.press('Control+Alt+Enter')
    page.wait_for_timeout(300)
    assert area.input_value().count('\n') == 2 and states_of(page, 'k-area') == []
    page.keyboard.press('Control+Enter')
    page.keyboard.press('Meta+Enter')
    settled(page, 'k-area')
    assert states_of(page, 'k-area').count('loading') == 1, states_of(page, 'k-area')
    assert states_of(page, 'k-area')[-1] != 'loading'
    # a radio choice: Enter does nothing, Ctrl+Enter acts once, and the value stays
    radio = page.locator('.ctm-stack[data-stack-id="k-radio"] input[type="radio"]').first
    radio.check()
    watch(page, 'k-radio')
    radio.focus()
    assert radio.get_attribute('aria-keyshortcuts') == 'Control+Enter Meta+Enter'
    page.keyboard.press('Enter')
    page.wait_for_timeout(300)
    assert states_of(page, 'k-radio') == []
    page.keyboard.press('Control+Enter')
    page.keyboard.press('Control+Enter')
    settled(page, 'k-radio')
    assert states_of(page, 'k-radio').count('loading') == 1, states_of(page, 'k-radio')
    assert radio.is_checked()
    # an equivalence reasoning line: Enter starts a new line and checks nothing, Ctrl+Enter acts once, adding no line
    box = page.locator('.ctm-stack[data-stack-id="k-equiv"] .ctm-equiv-input').first
    box.click()
    box.fill('x^2-1=0')
    watch(page, 'k-equiv')
    assert box.get_attribute('aria-keyshortcuts') == 'Control+Enter Meta+Enter'
    page.keyboard.press('Enter')
    page.wait_for_timeout(300)
    assert page.locator('.ctm-stack[data-stack-id="k-equiv"] .ctm-equiv-input').count() == 2 and states_of(page, 'k-equiv') == []
    page.keyboard.type('(x-1)*(x+1)=0', delay=2)
    page.keyboard.press('Control+Enter')
    page.keyboard.press('Control+Enter')
    settled(page, 'k-equiv')
    assert page.locator('.ctm-stack[data-stack-id="k-equiv"] .ctm-equiv-input').count() == 2
    assert states_of(page, 'k-equiv').count('loading') == 1, states_of(page, 'k-equiv')
    assert not problems(page), page.log


def test_a_chain_of_equivalent_steps_has_full_marks_with_the_argument_of_stack(page):
    assert page.locator('.ctm-stack .stack-check').is_disabled()                          # nothing written: a blank answer
    write(page, CHAIN)
    assert page.locator('.ctm-stack .ctm-equiv-input').count() == 3
    assert check(page) == 'correct'
    page.wait_for_selector('.ctm-stack .ctm-equiv-row[data-state="valid"]', timeout=120000)
    # STACK shows the argument of a correct answer too: every step has the green sign of an equivalence and none is red
    page.wait_for_selector('.ctm-stack .stack-prt-feedback mjx-container mjx-mtable', timeout=120000)
    shown = page.locator('.ctm-stack .stack-prt-feedback').first.inner_html()
    assert 'color: green' in shown and 'color: red' not in shown
    assert page.locator('.ctm-stack .ctm-equiv-row[data-state="valid"]').count() == 3
    shot(page, 'card-v2-correct-desktop.png')
    assert not problems(page), page.log


def test_a_wrong_step_is_a_valid_answer_that_is_marked_down_and_shows_where_it_breaks(page):
    write(page, ['x^2-1=0', 'x=1'])
    assert check(page) in ('retry', 'incorrect', 'wrong')
    # the argument of STACK's test: a table of the lines with the sign of each step, typeset from TeX by MathJax; the wrong step has the red sign
    page.wait_for_selector('.ctm-stack .stack-prt-feedback mjx-container mjx-mtable', timeout=120000)
    argument = page.locator('.ctm-stack .stack-prt-feedback').first
    assert 'color: red' in argument.inner_html() and 'mjx-c21D0' in argument.inner_html()          # the sign of an implication that holds one way only
    assert argument.locator('script, img, iframe, a').count() == 0
    shot(page, 'card-v2-wrong-step-desktop.png')
    assert not problems(page), page.log


def test_lines_that_are_not_input_are_refused_with_a_message_on_the_line(page):
    write(page, ['x^2-1=0', ':lisp (print 1)', 'x=1'])
    validate(page)
    page.wait_for_selector('.ctm-stack .ctm-equiv-row[data-state="invalid"]', timeout=240000)
    assert page.locator('.ctm-stack .ctm-equiv-row[data-state="invalid"] .ctm-equiv-message').first.text_content().strip()
    assert page.locator('.ctm-stack .stack-result[data-state="correct"]').count() == 0
    # the text of a line is never markup
    write(page, ['<img src=x onerror="window.pwned=1">'])
    validate(page)
    page.wait_for_selector('.ctm-stack .ctm-equiv-row[data-state="invalid"]', timeout=240000)
    assert page.locator('.ctm-stack .ctm-equiv img').count() == 0 and page.evaluate('() => window.pwned') is None
    assert not [line for line in problems(page) if 'dialog' in line], page.log


def test_the_runtime_comes_from_the_pages_server_and_every_other_origin_is_refused(page):
    write(page, CHAIN)
    assert check(page) == 'correct'
    assert all('mathjax' in url.lower() for url in page.outside), page.outside     # only the course page's own maths renderer (served locally in the tests)


@pytest.mark.parametrize('device,width', [('Pixel 7', None), ('iPhone 13', None), (None, 1280)])
def test_the_boxes_fit_a_phone_and_a_desktop(site, device, width):
    for page in open_page(site, device=device, width=width or 1000):
        write(page, CHAIN[:2])
        sizes = page.evaluate("""() => [...document.querySelectorAll('.ctm-stack .ctm-equiv-input, .ctm-stack .ctm-equiv-button')].map(n => {
            const box = n.getBoundingClientRect(), style = getComputedStyle(n); return [n.className, parseFloat(style.fontSize), box.width, box.height]; })""")
        assert sizes, 'no boxes'
        assert all(font >= 16 and height >= 43.5 for _, font, _, height in sizes), sizes
        assert page.evaluate('() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1'), 'sideways scroll'
        page.locator('.ctm-stack .ctm-equiv-input').nth(1).press('End')
        page.keyboard.press('Enter')
        page.keyboard.type('x=1 or x=-1', delay=2)
        assert check(page) == 'correct'
        assert page.evaluate('() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1'), 'sideways scroll after the check'
        shot(page, 'card-v2-%s.png' % (device.replace(' ', '-').lower() if device else 'desktop'))
        assert not problems(page), page.log


def test_a_page_without_the_widget_says_so_in_place_of_the_input(site):
    for page in open_page(site, ready='.ctm-stack .stack-parsons-missing', abort='**/ctm-equiv-input*.js'):
        notice = page.locator('.ctm-stack .stack-parsons-missing')
        assert notice.count() == 1 and notice.get_attribute('role') == 'alert'
        assert 'Update CTM Assessment' in notice.text_content(), notice.text_content()
        assert page.locator('.ctm-stack .stack-equiv').count() == 0
        assert page.locator('.ctm-stack .stack-check').is_disabled()


def test_a_refusal_that_echoes_tex_of_the_learner_is_plain_text_not_typeset(page):
    write(page, ['x^2-1=0', 'x+y z\\(q\\)=0'])
    validate(page)
    page.wait_for_selector('.ctm-stack .ctm-equiv-row[data-state="invalid"] .ctm-equiv-message', timeout=240000)
    message = page.locator('.ctm-stack .ctm-equiv-row[data-state="invalid"] .ctm-equiv-message').first
    assert message.locator('mjx-container, math, .katex').count() == 0, message.inner_html()
    assert '\\(q\\)' in message.text_content(), message.text_content()          # the learner's own delimiters, shown as they are written
    assert not problems(page), page.log


def test_no_green_tick_beside_a_step_that_is_marked_wrong(page):
    write(page, ['x^2-1=0', 'x=1'])
    check(page)
    page.wait_for_selector('.ctm-stack .ctm-equiv-row[data-step="wrong"]', timeout=120000)
    row = page.locator('.ctm-stack .ctm-equiv-row[data-step="wrong"]').first
    assert row.locator('.ctm-equiv-mark').evaluate('node => getComputedStyle(node).visibility') == 'hidden'
    assert 'mjx-c21D0' in row.inner_html(), 'the red arrow stays'
    assert page.locator('.ctm-stack .ctm-equiv-row[data-step="wrong"]').count() == 1
    assert page.locator('.ctm-stack .ctm-equiv-row[data-state="valid"]:not([data-step="wrong"]) .ctm-equiv-mark').first.evaluate('node => getComputedStyle(node).visibility') == 'visible'


def test_an_expression_chain_shows_its_check_mark_and_a_domain_shows_in_full(page):
    write(page, ['(x+1)^2', '= x^2+2*x+1'])
    validate(page)
    page.wait_for_selector('.ctm-stack .ctm-equiv-row[data-state="valid"]', timeout=240000)
    page.wait_for_function('() => document.querySelectorAll(".ctm-stack .ctm-equiv-row mjx-container").length >= 2', timeout=60000)
    rows = page.locator('.ctm-stack .ctm-equiv-row')
    assert 'mjx-c2713' in rows.nth(1).inner_html(), 'the check mark of an expression step'
    assert 'untranslated' not in page.locator('.ctm-stack').inner_text().lower()
    write(page, ['1/x=1', 'x=1'])
    validate(page)
    page.wait_for_selector('.ctm-stack .ctm-equiv-row[data-state="valid"]', timeout=240000)
    page.wait_for_function('() => { const d = document.querySelector(".ctm-stack .ctm-equiv-row .ctm-equiv-domain mjx-container"); return d && d.innerHTML.includes("mjx-c2209"); }', timeout=60000)
    assert not problems(page), page.log


def test_a_line_that_takes_too_long_to_check_says_it_is_too_large(site):
    for page in open_page(site):
        page.evaluate("""() => {
            const post = Worker.prototype.postMessage, wait = window.setTimeout;
            Worker.prototype.postMessage = function (message, ...rest) { if (window.__drop && message && message.type === 'validate') return; return post.call(this, message, ...rest); };
            window.setTimeout = function (handler, ms, ...rest) { return wait.call(window, handler, window.__drop && ms === 30000 ? 50 : ms, ...rest); };
        }""")
        write(page, ['x^2-1=0', 'x=1'])
        validate(page)
        page.wait_for_selector('.ctm-stack .stack-result[data-state]:not([data-state="loading"])', timeout=240000)
        page.evaluate('() => { window.__drop = true; }')
        page.locator('.ctm-stack .ctm-equiv-input').first.type(' ')
        validate(page)
        page.wait_for_function('() => /too large to check/.test(document.querySelector(".ctm-stack .stack-result").innerText)', timeout=60000)
        assert 'timed out' not in page.locator('.ctm-stack .stack-result').inner_text().lower()
