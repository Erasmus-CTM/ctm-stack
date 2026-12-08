"""The native card in a real browser: STACK's per-tree grading, mustverify, showvalidation, syntax hint, embedded files.

Builds a one-page project with the component under test (a Quarto render with the staged Maxima runtime:
CTM_STACK_NATIVE_PACKAGE, as CI's other native pages), serves it and drives the card with Playwright.

    CTM_STACK_BROWSER=chromium python -m pytest -q tests/native_card_php_parity.py
"""
from xml.sax.saxutils import escape
import base64
import functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import threading
import time
import zlib

import pytest
from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent / 'native'))
import ctm_parts  # noqa: E402
from test_php_parity_engine import input_xml, prt_xml, make  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = os.environ.get('CTM_STACK_NATIVE_PACKAGE')
pytestmark = pytest.mark.skipif(not (PACKAGE and (Path(PACKAGE) / 'package.json').is_file()), reason='needs a staged runtime-v3')


def png():
    def chunk(kind, data):
        body = kind + data
        return struct.pack('>I', len(data)) + body + struct.pack('>I', zlib.crc32(body))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 3, 2, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(b'\0' + b'\xff\0\0' * 3 + b'\0' + b'\0\xff\0' * 3)) + chunk(b'IEND', b''))


def feedback(name, sans, tans, text):
    return prt_xml(name, sans, tans).replace('<truefeedback format="html"><text/>',
        '<truefeedback format="html"><text>%s</text>' % text)


def both(name, test, sans, tans, options, true_text, false_text, false_penalty=''):
    """A tree of one node that runs `test` and gives a feedback text on each branch (the false branch may carry a penalty)."""
    xml = prt_xml(name, sans, tans, test=test).replace('<testoptions/>', '<testoptions>%s</testoptions>' % options)
    xml = xml.replace('<truefeedback format="html"><text/>', '<truefeedback format="html"><text>%s</text>' % true_text)
    xml = xml.replace('<falsefeedback format="html"><text/>', '<falsefeedback format="html"><text>%s</text>' % false_text)
    return xml.replace('<falsepenalty/>', '<falsepenalty>%s</falsepenalty>' % false_penalty)


def project(tmp, questions):
    """questions: {label: xml}. Returns the rendered site folder."""
    folder = tmp / 'project'
    (folder / '_extensions').mkdir(parents=True)
    shutil.copytree(ROOT / '_extensions/ctm-stack', folder / '_extensions/ctm-stack', ignore=shutil.ignore_patterns('__pycache__'))
    ctm_parts.install(folder, '')
    (folder / '_quarto.yml').write_text('project:\n  type: website\n  output-dir: _site\nfilters:\n  - ctm-stack\n')
    # One page per question: every card boots its own Maxima, and several on one page starve a small CI runner.
    for label, xml in questions.items():
        (folder / (label + '.xml')).write_text(xml)
        (folder / (label + '.qmd')).write_text('---\ntitle: Parity\nstack:\n  cas: maxima\n---\n\n'
            '```{.stack-question}\n#| label: %s\n#| file: %s.xml\n#| question: Parity\n#| variants: 1\n```\n' % (label, label))
    env = {**ctm_parts.render_env(), 'CTM_STACK_NATIVE_PACKAGE': PACKAGE}
    result = subprocess.run([os.environ.get('QUARTO', 'quarto'), 'render'], cwd=folder, env=env, text=True, capture_output=True, timeout=1800)
    assert result.returncode == 0, result.stdout + result.stderr
    return folder / '_site'


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def serve(site):
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(site)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


@pytest.fixture(scope='module')
def site(tmp_path_factory):
    tmp = tmp_path_factory.mktemp('card')
    xml = make([input_xml('a', 'x+1'), input_xml('b', '2*x', mustverify='0', syntaxhint='2*x', syntaxattribute='1')],
        [feedback('pa', 'a', 'x+1', 'Part a is right.'), feedback('pb', 'b', '2*x', 'Part b is right.')],
        text=' <img id="pic" src="@@PLUGINFILE@@/pic.png">')
    xml = xml.replace('</question>', '<questiontext-file/></question>')
    xml = xml.replace('<questiontext-file/>', '')
    xml = xml.replace('</questiontext>', '<file name="pic.png" path="/" encoding="base64">%s</file></questiontext>' % base64.b64encode(png()).decode(), 1)
    modes = {}
    for mode in ('0', '2', '3'):
        modes['mode' + mode] = make([input_xml('a', 'x+1', mustverify='0', showvalidation=mode)], [feedback('pa', 'a', 'x+1', 'ok')])
    tests = make([input_xml('a', '3*x^2', mustverify='0'), input_xml('b', '2*x', mustverify='0')],
        [both('pa', 'Diff', 'a', '3*x^2', 'x', 'Differentiated.', 'Not the derivative.', '0.25'),
         both('pb', 'CasEqual', 'b', '2*x', '', 'Same form.', 'Another form.', '1/4')])
    # The multiple choice inputs: the order of the options is the order of the list, so a key is the same on every browser.
    choices = {}
    for label, kind, teacher, options, test, tans in (
            ('dropdown', 'dropdown', 'ta', '', 'AlgEquiv', 'x+1'), ('radio', 'radio', 'ta', '', 'AlgEquiv', 'x+1'),
            ('checkbox', 'checkbox', 'ta', '', 'AlgEquiv', '[x+1,x+2]'), ('boolean', 'boolean', 'true', '', 'AlgEquiv', 'true')):
        variables = 'ta:[[x+1,true],[x+2,%s],[x+3,false]];' % ('true' if kind == 'checkbox' else 'false')
        choices['choice-' + label] = make([input_xml('ans1', teacher, type=kind, options=options, mustverify='0', showvalidation='0')],
            [both('prt1', test, 'ans1', tans, '', 'Right choice.', 'Wrong choice.')], variables=variables if kind != 'boolean' else '')
    # A board in the feedback of a tree node (item 1 of batch 6): it arrives with the feedback after the check and must mount then.
    board = make([input_xml('ans1', 'x+1', mustverify='0', showvalidation='0')],
        [both('prt1', 'AlgEquiv', 'ans1', 'x+1', '', escape('<p>Look at the board.</p>[[jsxgraph]]var b = JXG.JSXGraph.initBoard(divid, {boundingbox: [-5, 5, 5, -5]}); b.create("point", [1, 2], {name: "P"});[[/jsxgraph]]'), 'Not yet.')])
    return serve(project(tmp, {'main': xml, 'tests': tests, 'board': board, **modes, **choices}))


@pytest.fixture()
def opened(site):
    with sync_playwright() as pw:
        browser = getattr(pw, os.environ.get('CTM_STACK_BROWSER', 'chromium')).launch(headless=True)

        def open_page(label):
            page = browser.new_page()
            page.log = []
            page.on('console', lambda message: page.log.append('console %s: %s' % (message.type, message.text)))
            page.on('pageerror', lambda error: page.log.append('pageerror: %s' % error))
            page.on('requestfailed', lambda request: page.log.append('requestfailed: %s' % request.url))
            page.goto('http://127.0.0.1:%d/%s.html' % (site.server_port, label), wait_until='domcontentloaded')
            return page
        yield open_page
        browser.close()


def card(page):
    # The page reloads once while the service worker isolates it (ctm-libs' bounded COI protocol), unless something was touched first: let that
    # settle before the test touches anything, so no step runs on a document that is about to be replaced.
    # coi-serviceworker.js sets qpyodideCoiOutcome ("ready", then after the reload that did not isolate: "unavailable"). Only WebKit may end
    # unavailable (its reload never isolates the page); Chromium and Firefox must end crossOriginIsolated, and a page that is not fails with the state.
    engine = os.environ.get('CTM_STACK_BROWSER', 'chromium')
    condition = '() => window.crossOriginIsolated' + (' || window.qpyodideCoiOutcome === "unavailable"' if engine == 'webkit' else '')
    try:
        page.wait_for_function(condition, timeout=120000)
    except Exception as error:
        state = page.evaluate('() => [window.crossOriginIsolated, window.qpyodideCoiOutcome]')
        raise AssertionError('the page never settled its cross-origin isolation in %s (isolated, outcome) = %s: %s' % (engine, state, error)) from None
    item = page.locator('.ctm-stack[data-backend="maxima"]').first
    item.locator('.stack-answer').first.wait_for(timeout=240000)
    try:
        # By selector, not by a handle: the card element may be replaced while it starts.
        page.wait_for_function('() => !!document.querySelector(\'.ctm-stack[data-backend="maxima"]\')?.dataset.stackVariantId', timeout=240000)
    except Exception as error:
        raise AssertionError('the card never got a variant: %s\n%s\n%s' % (item.inner_text()[:600], '\n'.join(page.log[-30:]), error)) from None
    return item


def test_mustverify_per_tree_results_and_hint(opened):
    page = opened('main')
    item = card(page)
    b = item.locator('.stack-answer[data-name="b"]')
    assert b.get_attribute('placeholder') == '2*x' and b.input_value() == ''
    # The check button needs no earlier validation, only an answer.
    assert item.locator('.stack-check').is_disabled()
    item.locator('.stack-answer[data-name="b"]').fill('x*2')
    assert not item.locator('.stack-check').is_disabled()
    item.locator('.stack-check').click(timeout=240000)
    item.locator('.stack-feedback[data-name="pb"]').filter(has_text='Part b is right.').wait_for(timeout=120000)
    # a is blank: its tree is not graded, and it shows no message.
    assert item.locator('.stack-feedback[data-name="pa"]').inner_text().strip() == ''
    assert item.locator('.stack-validation[data-name="a"]').inner_text().strip() == ''
    # a needs verification (mustverify): the first check validates it, the second grades it.
    item.locator('.stack-answer[data-name="a"]').fill('1+x')
    item.locator('.stack-check').click()
    item.locator('.stack-validation[data-name="a"]').filter(has_text='nterpreted').wait_for(timeout=60000)
    assert 'The variables found in your answer were' in item.locator('.stack-validation[data-name="a"]').inner_text()
    assert item.locator('.stack-feedback[data-name="pa"]').inner_text().strip() == ''
    item.locator('.stack-check').click()
    item.locator('.stack-feedback[data-name="pa"]').filter(has_text='Part a is right.').wait_for(timeout=60000)
    # The comparison is on the raw text (inputbase.class.php:1010): white space alone asks for the validation again.
    item.locator('.stack-answer[data-name="a"]').fill('  1+x ')
    item.locator('.stack-check').click()
    item.locator('.stack-validation[data-name="a"]').filter(has_text='nterpreted').wait_for(timeout=60000)
    assert item.locator('.stack-feedback[data-name="pa"]').inner_text().strip() == ''
    item.locator('.stack-check').click()
    item.locator('.stack-feedback[data-name="pa"]').filter(has_text='Part a is right.').wait_for(timeout=60000)
    # Another text asks again too.
    item.locator('.stack-answer[data-name="a"]').fill('x+1')
    item.locator('.stack-check').click()
    item.locator('.stack-validation[data-name="a"]').filter(has_text='nterpreted').wait_for(timeout=60000)
    assert item.locator('.stack-feedback[data-name="pa"]').inner_text().strip() == ''


def test_an_embedded_file_is_served_beside_the_page(opened):
    page = opened('main')
    item = card(page)
    # The element that is asserted is the element that is waited for: the image of this card, found again by selector on every
    # poll (the card may re-render while it starts), and it must hold the served URL, not the placeholder, and be loaded.
    pic = item.locator('#pic')
    try:
        expect(pic).to_have_attribute('src', re.compile(r'^http://127\.0\.0\.1'), timeout=60000)
        deadline = time.time() + 60
        while not pic.evaluate('i => i.complete && i.naturalWidth > 0'):
            assert time.time() < deadline, 'the image of the card never loaded'
            page.wait_for_timeout(200)
    except AssertionError as error:
        raise AssertionError('%s\nimages with this id on the page: %s\nsrc of each: %s\n%s' % (error,
            page.locator('#pic').count(), page.eval_on_selector_all('#pic', 'els => els.map(e => e.getAttribute("src"))'),
            '\n'.join(page.log[-20:]))) from None


@pytest.mark.parametrize('mode', ['0', '2', '3'])
def test_showvalidation_modes(opened, mode):
    # 0: no message for a valid answer, 3: the interpretation alone, 2: the interpretation without the variables.
    if True:
        page = opened('mode' + mode)
        item = card(page)
        item.locator('.stack-answer').fill('1+x')
        item.locator('.stack-check').click(timeout=240000)
        item.locator('.stack-feedback[data-name="pa"]').filter(has_text='ok').wait_for(timeout=120000)
        text = item.locator('.stack-validation[data-name="a"]').inner_text()
        if mode == '0':
            assert text.strip() == ''
        else:
            assert 'variables found' not in text
            assert ('interpreted' in text.lower()) == (mode == '2')


def test_answer_tests_of_the_controller_and_branch_penalties_grade_in_the_card(opened):
    # Diff and CasEqual are tests that STACK's controller supplies (batch 3); each branch carries a penalty, which STACK's
    # PRT assigns when the branch is taken (a number or an expression: 1/4). The card shows the feedback of the branch taken.
    page = opened('tests')
    item = card(page)
    item.locator('.stack-answer[data-name="a"]').fill('3*x^2')
    item.locator('.stack-answer[data-name="b"]').fill('2*x')
    item.locator('.stack-check').click(timeout=240000)
    item.locator('.stack-feedback[data-name="pa"]').filter(has_text='Differentiated.').wait_for(timeout=120000)
    item.locator('.stack-feedback[data-name="pb"]').filter(has_text='Same form.').wait_for(timeout=60000)
    item.locator('.stack-answer[data-name="a"]').fill('x^4/4')
    item.locator('.stack-answer[data-name="b"]').fill('x+x')
    item.locator('.stack-check').click()
    item.locator('.stack-feedback[data-name="pa"]').filter(has_text='Not the derivative.').wait_for(timeout=120000)
    item.locator('.stack-feedback[data-name="pb"]').filter(has_text='Another form.').wait_for(timeout=60000)


def test_a_board_in_the_feedback_of_a_tree_node_mounts_after_the_check(opened):
    page = opened('board')
    item = card(page)
    assert item.locator('.stack-jsxgraph').count() == 0
    item.locator('.stack-answer[data-name="ans1"]').fill('1+x')
    item.locator('.stack-check').click(timeout=240000)
    item.locator('.stack-feedback[data-name="prt1"]').filter(has_text='Look at the board.').wait_for(timeout=120000)
    board = item.locator('.stack-jsxgraph').first
    board.wait_for(timeout=60000)
    frame = board.locator('iframe.stack-jsxgraph-frame').first
    frame.wait_for(timeout=60000)
    frame.scroll_into_view_if_needed()  # a board mounts when it comes near the viewport
    try:
        page.wait_for_function('el => el.closest(".stack-jsxgraph").dataset.ready === "true"', arg=frame.element_handle(), timeout=60000)
    except Exception as error:
        state = page.evaluate('() => [...document.querySelectorAll(".stack-jsxgraph")].map(h => [JSON.stringify(h.dataset), h.querySelector("iframe") && h.querySelector("iframe").outerHTML.slice(0, 300)])')
        raise AssertionError('the board in the feedback never got ready: %s\n%s\n%s' % (error, state, '\n'.join(l for l in page.log if 'mathjax' not in l)[-1500:])) from None
    assert not [line for line in page.log if line.startswith('pageerror')], page.log[-10:]


def choose(item, label_text):
    """Check the card with the answer that is already chosen and return the feedback of the tree."""
    item.locator('.stack-check').click(timeout=240000)
    return item.locator('.stack-feedback[data-name="prt1"]').filter(has_text=label_text)


def test_a_dropdown_is_a_select_whose_options_are_keys(opened):
    page = opened('choice-dropdown')
    item = card(page)
    select = item.locator('select.stack-answer.stack-choice[data-choice="dropdown"]')
    assert select.get_attribute('aria-label') == 'Answer ans1'
    assert select.locator('option').evaluate_all('o => o.map(e => [e.value, e.textContent])') == [
        ['', '(Clear my choice)'], ['1', 'x+1'], ['2', 'x+2'], ['3', 'x+3']]
    # Nothing is chosen: the check button waits for an answer.
    assert item.locator('.stack-check').is_disabled()
    select.select_option(label='x+2')
    choose(item, 'Wrong choice.').wait_for(timeout=120000)
    select.select_option(label='x+1')
    choose(item, 'Right choice.').wait_for(timeout=120000)


def test_radio_buttons_are_one_group_of_labelled_inputs(opened):
    page = opened('choice-radio')
    item = card(page)
    group = item.locator('.stack-answer.stack-choice[data-choice="radio"]')
    assert group.get_attribute('role') == 'radiogroup'
    radios = group.locator('input[type="radio"]')
    assert radios.evaluate_all('r => r.map(e => e.value)') == ['', '1', '2', '3']
    # Every button is inside its label, so a click on the text chooses it, and all share one name.
    assert radios.evaluate_all('r => new Set(r.map(e => e.name)).size') == 1
    assert radios.evaluate_all('r => r.every(e => e.closest("label"))')
    radios.nth(2).check()
    choose(item, 'Wrong choice.').wait_for(timeout=120000)
    radios.nth(1).check()
    assert radios.nth(2).is_checked() is False
    choose(item, 'Right choice.').wait_for(timeout=120000)


def test_checkboxes_answer_with_the_list_of_the_chosen_options(opened):
    page = opened('choice-checkbox')
    item = card(page)
    group = item.locator('.stack-answer.stack-choice[data-choice="checkbox"]')
    assert group.get_attribute('role') == 'group'
    boxes = group.locator('input[type="checkbox"]')
    assert boxes.evaluate_all('r => r.map(e => e.value)') == ['1', '2', '3']
    boxes.nth(0).check()
    boxes.nth(2).check()
    choose(item, 'Wrong choice.').wait_for(timeout=120000)
    boxes.nth(2).uncheck()
    boxes.nth(1).check()
    choose(item, 'Right choice.').wait_for(timeout=120000)


def test_a_boolean_input_offers_false_true_and_no_choice(opened):
    page = opened('choice-boolean')
    item = card(page)
    select = item.locator('select.stack-answer.stack-choice[data-choice="boolean"]')
    assert select.locator('option').evaluate_all('o => o.map(e => [e.value, e.textContent])') == [
        ['false', 'False'], ['true', 'True'], ['', '(Clear my choice)']]
    select.select_option(value='false')
    choose(item, 'Wrong choice.').wait_for(timeout=120000)
    select.select_option(value='true')
    choose(item, 'Right choice.').wait_for(timeout=120000)
