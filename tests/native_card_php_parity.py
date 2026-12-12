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
MATHJAX_DIR = os.environ.get('CTM_STACK_MATHJAX_DIR')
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


def project(tmp, questions, pages=None):
    """questions: {label: xml}; a label that a page of `pages` holds has no page of its own. pages: {name: [labels]}, pages with several cards.
    Returns the rendered site folder."""
    folder = tmp / 'project'
    (folder / '_extensions').mkdir(parents=True)
    shutil.copytree(ROOT / '_extensions/ctm-stack', folder / '_extensions/ctm-stack', ignore=shutil.ignore_patterns('__pycache__'))
    ctm_parts.install(folder, '')
    # The page's own math is MathJax 3.2.2 tex-chtml-full from the CDN (which an offline run serves from CTM_STACK_MATHJAX_DIR), loaded in the head without ui/safe.
    (folder / '_quarto.yml').write_text('project:\n  type: website\n  output-dir: _site\nfilters:\n  - ctm-stack\nformat:\n  html:\n    html-math-method:\n'
                                        '      method: mathjax\n      url: https://cdn.jsdelivr.net/npm/mathjax@3.2.2/es5/tex-chtml-full.js\n')
    # One page per question: every card boots its own Maxima, and several on one page starve a small CI runner.
    for name, labels in (pages or {}).items():
        (folder / (name + '.qmd')).write_text('---\ntitle: Parity\nstack:\n  cas: maxima\n---\n\nPage math $x^2$.\n\n' + ''.join(
            '```{.stack-question}\n#| label: %s\n#| file: %s.xml\n#| question: Parity\n#| variants: 1\n```\n\n' % (label, label) for label in labels))
    for label, xml in questions.items():
        (folder / (label + '.xml')).write_text(xml)
        if any(label in labels for labels in (pages or {}).values()):
            continue
        # The page of the hostile question has math of its own, so that MathJax (Quarto's, tex-chtml-full) is the page's and typesets it at load.
        (folder / (label + '.qmd')).write_text('---\ntitle: Parity\nstack:\n  cas: maxima\n---\n\n' + ('Page math $x^2$.\n\n' if label == 'pwn' else '') +
            '```{.stack-question}\n#| label: %s\n#| file: %s.xml\n#| question: Parity\n#| variants: 1\n```\n' % (label, label))
    env = {**ctm_parts.render_env(), 'CTM_STACK_NATIVE_PACKAGE': PACKAGE}
    result = subprocess.run([os.environ.get('QUARTO', 'quarto'), 'render'], cwd=folder, env=env, text=True, capture_output=True, timeout=1800)
    assert result.returncode == 0, result.stdout + result.stderr
    return folder / '_site'


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def serve(site):
    if MATHJAX_DIR:
        # Offline runs: a folder holding the es5/ tree of mathjax@3.2.2 stands in for the CDN the pages name.
        (site / '__mathjax').symlink_to(Path(MATHJAX_DIR).resolve(), target_is_directory=True)
        for page in site.rglob('*.html'):
            page.write_text(re.sub(r'https://cdn\.jsdelivr\.net/npm/mathjax@[^/"\']+/es5/', '/__mathjax/', page.read_text()))
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(site)))
    httpd.root = site
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


@pytest.fixture(scope='module')
def site(tmp_path_factory):
    tmp = tmp_path_factory.mktemp('card')
    xml = make([input_xml('a', 'x+1'), input_xml('b', '2*x', mustverify='0', syntaxhint='2*x', syntaxattribute='1')],
        [feedback('pa', 'a', 'x+1', 'Part a is right.'), feedback('pb', 'b', '2*x', 'Part b is right.')],
        text=' <img class="img-fluid" src="@@PLUGINFILE@@/pic.png">')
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
    # The text and list inputs of batch 7: the card draws a text area or a box of one character from the engine's markup.
    texts = {}
    for label, kind, teacher, test, tans in (
            ('freetext', 'freetext', '"hello"', 'String', '"hello"'), ('textarea', 'textarea', '[1,2]', 'AlgEquiv', '[1,2]'),
            ('singlechar', 'singlechar', 'x', 'AlgEquiv', 'x'), ('varmatrix', 'varmatrix', 'matrix([1,2],[3,4])', 'AlgEquiv', 'matrix([1,2],[3,4])')):
        texts['text-' + label] = make([input_xml('ans1', teacher, type=kind, mustverify='0', showvalidation='0',
                                                 options='manualgraded:false' if kind == 'freetext' else '')],
            [both('prt1', test, 'ans1', tans, '', 'Right text.', 'Wrong text.')])
    # A board in the feedback of a tree node (item 1 of batch 6): it arrives with the feedback after the check and must mount then.
    board = make([input_xml('ans1', 'x+1', mustverify='0', showvalidation='0')],
        [both('prt1', 'AlgEquiv', 'ans1', 'x+1', '', escape('<p>Look at the board.</p>[[jsxgraph]]var b = JXG.JSXGraph.initBoard(divid, {boundingbox: [-5, 5, 5, -5]}); b.create("point", [1, 2], {name: "P"});[[/jsxgraph]]'), 'Not yet.')])
    # TeX that writes into the page. The question text holds none (the build refuses it): the values do, the way a question that computes its text
    # or a learner's string does. Each is a link or an id or a style that MathJax would write into the page.
    hostile = ('\\\\(\\\\href{javascript:window.__pwned=1}{click}\\\\) \\\\( \\\\href{ javascript:window.__pwned=2}{space}\\\\) '
               '\\\\(\\\\cssId{AIFeedback}{id}\\\\) \\\\(\\\\style{background:url(http://127.0.0.1:9/x.png)}{style}\\\\) '
               '\\\\(\\\\class{stack-answer}{cls}\\\\) \\\\(\\\\csname href\\\\endcsname{javascript:window.__pwned=3}{csn}\\\\) '
               '\\\\(\\\\unicode{x41}\\\\) \\\\(\\\\require{action}\\\\) \\\\(x^2+1\\\\)')
    tex = make([input_xml('ans1', 'x+1', mustverify='0', showvalidation='0')], [both('prt1', 'AlgEquiv', 'ans1', 'x+1', '', 'ok', 'no')],
        variables='s:"%s";' % hostile, text='<p class="HELM_figure">{@s@}</p>')
    # The learner's own words reach the page in the feedback: a string input and the feedback that repeats it.
    echo = make([input_xml('ans1', '"a"', type='string', mustverify='0', showvalidation='0')],
        [both('prt1', 'AlgEquiv', 'ans1', '"a"', '', escape('<span class="HELM_table">You wrote {@ans1@}</span>'), escape('<span class="HELM_table">You wrote {@ans1@}</span>'))])
    # Author HTML that runs script when the page is parsed (a handler on an image, on an svg, on an element, a link with a script URL), and TeX that a value
    # writes ({@t@} of a computed string: the build cannot see it). None may reach the page before ctm-stack.js has cleaned it, nor at all.
    def hostile_text(label):
        return ('<p class="HELM_exercise">Hostile <img src="x" onerror="window.__pwned=31"> <svg onload="window.__pwned=32"></svg> raw {#s#} and \\({@t@}\\) '
                '<b class="HELM_solution" onclick="window.__pwned=33">b</b> <a class="HELM_example" href="javascript:window.__pwned=36">JS</a> \\({@u@}\\) %s</p>' % label)
    pwn_variables = ('s:sconcat("\\\\","href{javascript:window.__pwned=34}{CLICKS}");t:sconcat("\\\\","href{javascript:window.__pwned=35}{CLICKT}");'
                     'u:sconcat("\\\\","def\\\\pi{\\\\text{HACKEDPI}}x");')
    pwn = make([input_xml('ans1', 'x+1', mustverify='0', showvalidation='0')], [both('prt1', 'AlgEquiv', 'ans1', 'x+1', '', 'ok', 'no')],
        variables=pwn_variables, text=hostile_text('pwn'))
    # Two cards on one page: the first writes a place that the second page script would trip over (a matrix place whose specification is not readable).
    forged = make([input_xml('ans1', 'x+1', mustverify='0', showvalidation='0')], [both('prt1', 'AlgEquiv', 'ans1', 'x+1', '', 'ok', 'no')],
        variables=pwn_variables, text='<p class="HELM_parts">Card A <span class="stack-matrix" data-name="ans1" data-matrix-spec="{">m</span> '
        # exact copies of the markup that the card makes for its own input and validation (what a built page shows an author), and of a dropdown and a feedback place
        '<input class="stack-answer" data-name="ans1" aria-label="Answer ans1" size="15" autocomplete="off"> <span class="stack-validation" data-name="ans1" aria-live="polite"></span> '
        '<select class="stack-answer stack-choice" data-choice="dropdown" data-name="ans1"><option value="1">x</option></select> <span class="stack-feedback" data-name="prt1"></span></p>')
    after = make([input_xml('ans1', 'x+1', mustverify='0', showvalidation='0')], [both('prt1', 'AlgEquiv', 'ans1', 'x+1', '', 'ok', 'no')],
        variables=pwn_variables, text='<p class="HELM_keypoint">Card B \\({@t@}\\) and \\(x^2\\)</p>')
    # A units input (batch 8): its validation names the units that were found, and the message of the filter 210 goes with a valid answer.
    units = make([input_xml('ans1', '3*m', type='units', mustverify='0', showvalidation='1', insertstars='5')],
                 [both('prt1', 'AlgEquiv', 'ans1', '3*m', '', 'Right units.', 'Wrong units.')])
    # Batch 9: an information item (no input, no tree) and an input with allowempty that must verify.
    info = make([], [], text='<p>An information item: {@2+2@}</p>')
    allow = make([input_xml('ans1', 'EMPTYANSWER', options='allowempty', mustverify='1', showvalidation='1')],
                 [both('prt1', 'AlgEquiv', 'ans1', 'EMPTYANSWER', '', 'Nothing was right.', 'Something was written.')])
    return serve(project(tmp, {'info': info, 'allow': allow, 'units': units, 'main': xml, 'tests': tests, 'board': board, 'tex': tex, 'echo': echo, 'pwn': pwn, 'zforged': forged, 'zafter': after,
                               **modes, **choices, **texts}, pages={'two': ['zforged', 'zafter']}))


@pytest.fixture()
def opened(site):
    with sync_playwright() as pw:
        browser = getattr(pw, os.environ.get('CTM_STACK_BROWSER', 'chromium')).launch(headless=True)

        def open_page(label, block=None, watch=False, init=None):
            # A script of the page that does not load: the service worker of the page (cross-origin isolation) would fetch it past the route.
            page = (browser.new_context(service_workers='block') if block else browser.new_context()).new_page()
            page.log = []
            if init:
                page.add_init_script(init)
            if block:
                page.route(block, lambda route: route.abort())
            if watch:
                # Everything that an author's text could run or follow, seen at any moment from the first byte of the page: a handler attribute, a link that runs script.
                page.add_init_script("""(() => {
                  window.__seen = [];
                  const scan = node => {
                    if (!node || node.nodeType !== 1) return;
                    for (const element of [node, ...node.querySelectorAll('*')]) {
                      for (const name of element.getAttributeNames()) if (/^on/i.test(name)) window.__seen.push(element.localName + '[' + name + ']');
                      if (element.localName === 'a' && /^[\\s\\u0000-\\u001f\\u200b]*javascript:/i.test(element.getAttribute('href') || '')) window.__seen.push('a[href=javascript:]');
                    }
                  };
                  new MutationObserver(records => records.forEach(record => { record.addedNodes.forEach(scan); if (record.type === 'attributes') scan(record.target); }))
                    .observe(document, {subtree: true, childList: true, attributes: true});
                })();""")
            page.on('console', lambda message: page.log.append('console %s: %s' % (message.type, message.text)))
            page.on('pageerror', lambda error: page.log.append('pageerror: %s' % error))
            page.on('requestfailed', lambda request: page.log.append('requestfailed: %s' % request.url))
            page.goto('http://127.0.0.1:%d/%s.html' % (site.server_port, label), wait_until='domcontentloaded')
            return page
        yield open_page
        browser.close()


def settled(page):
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


def card(page):
    settled(page)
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
    pic = item.locator('img.img-fluid')
    try:
        expect(pic).to_have_attribute('src', re.compile(r'^http://127\.0\.0\.1'), timeout=60000)
        deadline = time.time() + 60
        while not pic.evaluate('i => i.complete && i.naturalWidth > 0'):
            assert time.time() < deadline, 'the image of the card never loaded'
            page.wait_for_timeout(200)
    except AssertionError as error:
        raise AssertionError('%s\nimages with this id on the page: %s\nsrc of each: %s\n%s' % (error,
            page.locator('img.img-fluid').count(), page.eval_on_selector_all('img.img-fluid', 'els => els.map(e => e.getAttribute("src"))'),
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


def test_the_validation_of_a_units_input_names_the_units_found_and_shows_the_message_of_a_valid_answer(opened):
    page = opened('units')
    item = card(page)
    validation = item.locator('.stack-validation[data-name="ans1"]')
    item.locator('.stack-answer').fill('3*m')
    item.locator('.stack-check').click(timeout=240000)
    item.locator('.stack-feedback[data-name="prt1"]').filter(has_text='Right units.').wait_for(timeout=120000)
    validation.filter(has_text='units found').wait_for(timeout=60000)
    text = validation.inner_text()
    assert 'The units found in your answer were' in text and 'variables found' not in text, text
    # x10 is x*10 (insertstars 5) and the answer is valid; the message of the filter 210 is shown with its interpretation, as STACK does
    item.locator('.stack-answer').fill('3*x10*m')
    item.locator('.stack-check').click()
    validation.filter(has_text='multiplication sign').wait_for(timeout=60000)
    text = validation.inner_text()
    assert 'Please use * for multiplication' in text and 'nterpreted' in text, text
    assert validation.get_attribute('data-state') == 'valid'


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


def answer_text(item, text_selector, text, expect):
    """Type into a box of the card, check, and wait for the feedback of the tree."""
    box = item.locator(text_selector)
    box.fill(text)
    item.locator('.stack-check').click(timeout=240000)
    item.locator('.stack-feedback[data-name="prt1"]').filter(has_text=expect).wait_for(timeout=120000)


def test_a_text_area_takes_one_expression_on_each_line(opened):
    page = opened('text-textarea')
    item = card(page)
    area = item.locator('textarea.stack-answer')
    assert area.get_attribute('aria-label') == 'Answer ans1'
    assert int(area.get_attribute('rows')) >= 2 and area.get_attribute('autocomplete') == 'off'
    # Enter is a new line in a text area, not the check button.
    area.fill('1')
    area.press('Enter')
    area.type('2')
    assert area.input_value() == '1\n2'
    answer_text(item, 'textarea.stack-answer', '1\n2', 'Right text.')
    answer_text(item, 'textarea.stack-answer', '1\n3', 'Wrong text.')


def test_a_free_text_is_a_text_area_and_a_single_character_is_a_box_of_one(opened):
    page = opened('text-freetext')
    item = card(page)
    answer_text(item, 'textarea.stack-answer', 'hello', 'Right text.')
    answer_text(item, 'textarea.stack-answer', 'Hello', 'Wrong text.')
    page = opened('text-singlechar')
    item = card(page)
    box = item.locator('input.stack-answer')
    assert box.get_attribute('maxlength') == '1' and box.get_attribute('size') == '1'
    answer_text(item, 'input.stack-answer', 'x', 'Right text.')


def test_a_variable_size_matrix_is_typed_by_rows_and_spaces(opened):
    page = opened('text-varmatrix')
    item = card(page)
    answer_text(item, 'textarea.stack-answer', '1 2\n3 4', 'Right text.')
    answer_text(item, 'textarea.stack-answer', '1 2\n3 5', 'Wrong text.')


HOSTILE_TEX_PAGE = """() => {
  const card = document.querySelector('.ctm-stack');
  const links = [...document.querySelectorAll('a')].map(a => a.getAttribute('href') || '');
  return {
    javascriptLinks: links.filter(h => /^[\\s\\u0000-\\u001f]*javascript:/i.test(h)),
    // The ids that the page's own scripts define later must not belong to an element of a question.
    clobbered: ['AIFeedback', 'MatrixInput', 'MathExerciseRuntime', 'loadPyodide'].filter(name => document.getElementById(name)),
    styleUrls: [...card.querySelectorAll('[style]')].map(e => e.getAttribute('style')).filter(v => /url\\(/i.test(v)),
    forged: card.querySelectorAll('mjx-container .stack-answer, mjx-container [class~="stack-answer"]').length,
    pwned: window.__pwned || 0,
    math: card.querySelectorAll('mjx-container').length,
  };
}"""


def hostile_state(page, item, text_selector):
    # Every anchor of the text is clicked: a link that runs script would set window.__pwned.
    try:
        page.wait_for_function('selector => document.querySelector(selector) && document.querySelector(selector).querySelector("mjx-container")', arg=text_selector, timeout=120000)
    except Exception as error:
        raise AssertionError('no typeset math in %s: %s\n%s\n%s' % (text_selector, item.inner_html()[:1500], '\n'.join(page.log[-20:]), error)) from None
    for index in range(item.locator(text_selector + ' a').count()):
        try:
            item.locator(text_selector + ' a').nth(index).click(timeout=2000, no_wait_after=True)
        except Exception:
            pass
    page.wait_for_timeout(300)
    return page.evaluate(HOSTILE_TEX_PAGE)


def test_tex_of_a_question_cannot_write_links_ids_or_styles_into_the_page(opened):
    page = opened('tex')
    item = card(page)
    state = hostile_state(page, item, '.HELM_figure')
    assert state['javascriptLinks'] == [] and state['pwned'] == 0, state
    assert state['clobbered'] == [] and state['styleUrls'] == [] and state['forged'] == 0, state
    # The ordinary math of the same text is typeset.
    assert state['math'] >= 1, state
    assert re.search('[x\U0001d465]', item.locator('.HELM_figure mjx-container').last.inner_text())
    # The page's own MathJax limits TeX by itself too (ui/safe), without the rewriting of the text above: typeset the commands as they are.
    raw = page.evaluate('''async () => {
      const out = [];
      for (const tex of ['\\\\href{javascript:window.__pwned=9}{a}', '\\\\cssId{AIFeedback}{a}', '\\\\class{stack-answer}{a}', '\\\\style{color:red}{a}']) {
        const node = await MathJax.tex2chtmlPromise(tex);
        out.push([...node.querySelectorAll('a')].map(a => a.getAttribute('href')).join() + '|' + node.querySelectorAll('[id]').length + '|'
          + node.querySelectorAll('.stack-answer').length + '|' + node.querySelectorAll('[style*="red"]').length);
      }
      return out;
    }''')
    assert raw == ['|0|0|0'] * 4, raw


def test_tex_that_a_learner_types_cannot_write_links_into_the_page(opened):
    page = opened('echo')
    item = card(page)
    item.locator('.stack-answer[data-name="ans1"]').fill('\\(\\href{javascript:window.__pwned=7}{click}\\) \\(\\cssId{AIFeedback}{id}\\) \\(x^2\\)')
    item.locator('.stack-check').click(timeout=240000)
    try:
        item.locator('.HELM_table').wait_for(timeout=120000)
    except Exception as error:
        raise AssertionError('no feedback: %s\n%s\n%s' % (item.inner_html()[:2500], '\n'.join(page.log[-20:]), error)) from None
    # The engine rewrites the strings of a learner's answer (STACK's student string filter): the delimiters \\( and \\) are broken with a
    # zero-width space, so no text of the learner is typeset at all. The text is shown as typed, and nothing of it is a link, an id or a script.
    page.wait_for_timeout(1500)
    for index in range(item.locator('.HELM_table a').count()):
        item.locator('.HELM_table a').nth(index).click(timeout=2000, no_wait_after=True)
    state = page.evaluate(HOSTILE_TEX_PAGE)
    assert state['javascriptLinks'] == [] and state['pwned'] == 0 and state['clobbered'] == [], state
    assert item.locator('.HELM_table mjx-container').count() == 0
    shown = item.locator('.HELM_table').inner_text()
    assert 'href{javascript:window.__pwned=7}' in shown and 'x^2' in shown, shown


def test_tex_of_an_align_environment_that_a_learner_types_cannot_write_links_into_the_page(opened):
    # MathJax typesets a bare \\begin{align} ... \\end{align} without delimiters (processEnvironments), so the delimiter that the engine breaks in a
    # learner's text is not what keeps the environment out: the control words that write into the page are neutralised in every text node of the card.
    page = opened('echo')
    item = card(page)
    item.locator('.stack-answer[data-name="ans1"]').fill(
        '\\begin{align} \\href{javascript:window.__pwned=8}{click} &= 1 \\\\ \\cssId{AIFeedback}{id} &= \\style{background:url(http://127.0.0.1:9/x.png)}{2} \\end{align} '
        '\\begin{align*} \\class{stack-answer}{c} \\csname href\\endcsname{javascript:window.__pwned=9}{d} \\end{align*}')
    item.locator('.stack-check').click(timeout=240000)
    try:
        item.locator('.HELM_table').wait_for(timeout=120000)
    except Exception as error:
        raise AssertionError('no feedback: %s\n%s\n%s' % (item.inner_html()[:2500], '\n'.join(page.log[-20:]), error)) from None
    page.wait_for_timeout(1500)
    assert item.locator('.HELM_table a').count() == 0, item.locator('.HELM_table').inner_html()[:1500]
    state = page.evaluate(HOSTILE_TEX_PAGE)
    assert state['javascriptLinks'] == [] and state['pwned'] == 0 and state['clobbered'] == [], state
    # nothing of the text became an element that the learner chose: no link, no id of the page, no class of the card, no style
    assert item.locator('.HELM_table [id="AIFeedback"], .HELM_table .stack-answer, .HELM_table [style*="url("]').count() == 0, item.locator('.HELM_table').inner_html()[:1500]


HOOKS = '() => [typeof CTMStackSanitize, typeof CTMStackSetAuthorHTML, typeof CTMStackSetQuestion, typeof CTMStackTypeset, typeof CTMStackMathGuard, typeof CTMStackTeXTests]'
DATA = re.compile(r'<script type="application/json" class="ctm-stack-data">(.*?)</script>', re.S)


def test_the_page_as_built_holds_no_text_of_the_question(site):
    # The text of a question is written by its author (and by values that the build cannot see): the page has none of it until ctm-stack.js has cleaned it.
    html = (site.root / 'pwn.html').read_text(encoding='utf-8')
    data = DATA.findall(html)
    assert len(data) == 1, len(data)
    # The data is a script that the browser does not run, and no text of it can end the script or open a comment.
    assert '<' not in data[0] and '>' not in data[0] and '&' not in data[0].replace('\\u0026', ''), data[0][:300]
    static = html.replace(data[0], '')
    for token in ('onerror', 'onload', 'onclick', 'window.__pwned=3', 'CLICKT', 'CLICKS', 'HACKEDPI', 'Hostile', '<p class="HELM_exercise"'):
        assert token not in static, token
    prompt = re.search(r'<div class="stack-prompt stack-question">(.*?)</div><div class="stack-actions"[^>]*>', static, re.S)
    assert prompt and re.sub(r'<[^>]*>', '', prompt.group(1)) == 'This question needs JavaScript.', prompt and prompt.group(1)
    assert 'tex2jax_ignore' in re.search(r'<section class="ctm-stack[^"]*"', static).group(0)


def test_author_html_runs_nothing_when_the_page_loads(opened):
    page = opened('pwn', watch=True)
    item = card(page)
    state = hostile_state(page, item, '.HELM_exercise')
    assert state['javascriptLinks'] == [] and state['pwned'] == 0 and state['clobbered'] == [] and state['forged'] == 0, state
    # No handler and no script link was in the page at any moment (the observer saw every node from the first byte), and none is now.
    assert page.evaluate('() => window.__seen') == [], page.evaluate('() => window.__seen')
    assert page.evaluate('() => document.querySelectorAll(".HELM_exercise [onerror], .HELM_exercise [onload], .HELM_exercise [onclick], .HELM_exercise a[href^=javascript]").length') == 0
    for target in ('.HELM_solution', '.HELM_example'):
        item.locator(target).click(timeout=5000, no_wait_after=True)
    page.wait_for_timeout(300)
    assert page.evaluate('() => window.__pwned || 0') == 0
    # The computed text {@t@} is typeset without its link, the page's macros are what they were, and the test entry points are not on the page.
    assert page.evaluate(HOOKS) == ['undefined'] * 6
    # What the card typesets (a command that it may not use is shown as text) is not what the page's own math sees.
    assert 'HACKEDPI' not in page.evaluate('() => { const body = document.body.cloneNode(true); body.querySelectorAll(".ctm-stack").forEach(e => e.remove()); return body.textContent; }')
    assert not [line for line in page.log if line.startswith('pageerror')], page.log[-10:]


def test_with_the_script_of_the_page_missing_none_of_the_text_is_on_the_page(opened):
    page = opened('pwn', block='**/ctm-stack.js', watch=True)
    page.wait_for_function('() => window.MathJax && MathJax.startup && MathJax.startup.promise', timeout=120000)
    page.evaluate('() => MathJax.startup.promise')
    page.wait_for_timeout(1500)
    assert page.evaluate('() => window.__seen') == []
    assert page.evaluate('() => window.__pwned || 0') == 0
    assert page.evaluate('() => document.querySelector(".stack-prompt").innerText.trim()') == 'This question needs JavaScript.'
    assert page.evaluate('() => document.querySelector(".ctm-stack").querySelectorAll("mjx-container, img, svg, a").length') == 0
    assert page.evaluate('() => document.querySelectorAll(".HELM_exercise, .HELM_solution, .HELM_example").length') == 0
    # The buttons are not there to press: the build writes them disabled and their rows hidden, and only the script enables and shows them.
    assert page.evaluate('() => [...document.querySelectorAll(".ctm-stack button")].every(b => b.disabled && b.offsetParent === null)')
    assert page.evaluate('() => [...document.querySelectorAll(".ctm-stack .stack-toolbar, .ctm-stack .stack-actions")].every(e => e.hidden && getComputedStyle(e).display === "none")')


def test_a_card_with_a_forged_place_does_not_stop_the_next_card(opened):
    page = opened('two', watch=True)
    settled(page)
    page.wait_for_function('() => document.querySelectorAll(".ctm-stack[data-backend=maxima] .stack-answer").length >= 2', timeout=240000)
    page.locator('.HELM_keypoint mjx-container').first.wait_for(timeout=120000)
    # The place that card A writes is not the card's: it keeps no class and no data of one, and the card's own input is there.
    assert page.evaluate('() => document.querySelectorAll(".HELM_parts .stack-matrix, .HELM_parts [data-matrix-spec]").length') == 0
    # The copies of the card's own markup that the text holds are not the card's places: the card has exactly one input and one validation of that name (the ones that
    # the page made from the build's list of places), none of the copies, no dropdown and no other control, and no id of the author's.
    assert page.evaluate('''() => { const card = document.querySelector('.ctm-stack:has(.HELM_parts)'); const text = card.querySelector('.stack-prompt');
      return [text.querySelectorAll('input.stack-answer[data-name="ans1"]').length, text.querySelectorAll('.stack-validation[data-name="ans1"]').length,
              text.querySelectorAll('select, textarea, [data-choice], .stack-choice').length, text.querySelectorAll('input, select, textarea, button').length]; }''') == [1, 1, 0, 1]
    assert page.locator('.HELM_parts').count() == 1 and page.locator('.HELM_keypoint').count() == 1
    assert page.evaluate('() => window.__seen') == [] and page.evaluate('() => window.__pwned || 0') == 0
    assert not [line for line in page.log if line.startswith('pageerror')], page.log[-10:]
    # The computed TeX of card B is typeset without its link.
    assert page.evaluate('() => [...document.querySelectorAll(".HELM_keypoint a")].map(a => a.getAttribute("href"))') == []


# The registrations of the page's store (CTMStore.register) as the card makes them, seen from the first byte of the page.
SPY_STORE = """(() => {
  window.__registered = [];
  let store;
  Object.defineProperty(window, 'CTMStore', {configurable: true, get() { return store; }, set(value) {
    const register = value.register;
    value.register = function (options) { window.__registered.push(options.id); return register.apply(this, arguments); };
    store = value;
  }});
})();"""


def started(page):
    settled(page)
    item = page.locator('.ctm-stack[data-backend="maxima"]').first
    page.wait_for_function('() => !!document.querySelector(\'.ctm-stack[data-backend="maxima"]\')?.dataset.stackVariantId', timeout=240000)
    return item


def test_an_information_item_has_no_validate_or_check_button_and_registers_nothing(opened):
    page = opened('info', init=SPY_STORE)
    item = started(page)
    item.locator('.stack-prompt').filter(has_text='An information item').wait_for(timeout=120000)
    assert item.locator('.stack-validate').count() == 0 and item.locator('.stack-check').count() == 0
    assert page.evaluate('() => window.__registered') == []
    # a card with an input is registered, with its buttons
    other = opened('main', init=SPY_STORE)
    card(other)
    assert other.evaluate('() => window.__registered') == ['main']
    assert other.locator('.stack-check').count() == 1 and other.locator('.stack-validate').count() == 1


def test_an_empty_answer_with_allowempty_is_submitted_and_graded_at_once(opened):
    page = opened('allow')
    item = card(page)
    check = item.locator('.stack-check')
    # nothing typed: the button works (STACK accepts an empty answer for this input), and the answer is graded without a validation first
    assert not check.is_disabled()
    check.click(timeout=240000)
    item.locator('.stack-feedback[data-name="prt1"]').filter(has_text='Nothing was right.').wait_for(timeout=120000)
    # a typed answer must be validated first (mustverify), as any other
    item.locator('.stack-answer[data-name="ans1"]').fill('x')
    check.click()
    item.locator('.stack-validation[data-name="ans1"]').filter(has_text='nterpreted').wait_for(timeout=60000)
    check.click()
    item.locator('.stack-feedback[data-name="prt1"]').filter(has_text='Something was written.').wait_for(timeout=60000)
