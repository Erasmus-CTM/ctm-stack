"""Native JSXGraph pages in a real browser: the binding round trip and the sandbox.

Run after the site is built (`quarto render`), once per browser:

    CTM_STACK_BROWSER=chromium python -m pytest -q tests/native_browser.py

It serves `_site` (or the folder in CTM_STACK_SITE) and uses the real Maxima
runtime-v4 in the page. The graph frame has an opaque origin, so everything
about it is observed from the page and, for the sandbox, from inside the frame.
"""
import collections
import functools
import json
import os
import re
from http.server import BaseHTTPRequestHandler, SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import threading

import pytest
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SITE = Path(os.environ.get('CTM_STACK_SITE', ROOT / '_site'))


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class Pixel(BaseHTTPRequestHandler):
    """Another host that serves a real image, so only the frame's policy can stop it."""
    GIF = bytes.fromhex('47494638396101000100800000000000ffffff21f90401000000002c00000000010001000002024401003b')

    def do_GET(self):
        self.send_response(200)
        self.send_header('Content-Type', 'image/gif')
        self.end_headers()
        self.wfile.write(self.GIF)

    def log_message(self, *args):
        pass


class NoStore(Quiet):
    """The site as a server that forbids caching sends it (Cache-Control: no-store), counting the requests for each path
    in `counts` (a Counter that the fixture gives a subclass)."""
    counts: collections.Counter

    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()

    def do_GET(self):
        self.counts[self.path.split('?', 1)[0]] += 1
        super().do_GET()


@pytest.fixture(scope='module')
def server():
    if not (SITE / 'native/jsxgraph.html').is_file():
        pytest.skip('the site is not built (quarto render)')
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(SITE)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield 'http://127.0.0.1:%d' % httpd.server_port
    httpd.shutdown()


@pytest.fixture()
def no_store_server():
    """The built site, sent with Cache-Control: no-store, and the number of requests for each path."""
    if not (SITE / 'native/simple.html').is_file():
        pytest.skip('the site is not built (quarto render)')
    counts = collections.Counter()
    handler = type('CountingNoStore', (NoStore,), {'counts': counts})
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(handler, directory=str(SITE)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield 'http://127.0.0.1:%d' % httpd.server_port, counts
    httpd.shutdown()


def launch(pw):
    name = os.environ.get('CTM_STACK_BROWSER', 'chromium')
    options = {'headless': True}
    if name == 'chromium' and os.environ.get('STACK_SYMPY_CHROMIUM'):
        options['executable_path'] = os.environ['STACK_SYMPY_CHROMIUM']
    return getattr(pw, name).launch(**options)


def board_frame(page, card):
    # A graph is mounted when its card comes near the viewport.
    card.locator('.stack-jsxgraph').first.scroll_into_view_if_needed()
    frame = card.locator('iframe.stack-jsxgraph-frame').first
    frame.wait_for(timeout=30000)
    frame.scroll_into_view_if_needed()
    page.wait_for_function('el => el.closest(".stack-jsxgraph").dataset.ready === "true"', arg=frame.element_handle(), timeout=60000)
    handle = frame.element_handle()
    return handle, handle.content_frame()


def points(frame):
    return frame.evaluate('''() => Object.values(JXG.boards)[0].objectsList
        .filter(o => o.elType === 'point').map(o => [o.name, o.X(), o.Y()])''')


def drag(page, handle, board, name, by):
    """Drag the named point by `by` pixels, starting from where the board draws it."""
    if os.environ.get('CTM_STACK_DRAG') == 'api' or os.environ.get('CTM_STACK_BROWSER') == 'webkit':
        # Playwright's WebKit does not route synthetic mouse events into this sandboxed (opaque-origin)
        # frame. Drive the graph's own drag path instead: JSXGraph's point drag and up events, which are what
        # the binding listens to. The mouse path is covered in Chromium and Firefox.
        board.evaluate("""([name, dx, dy]) => { const b = Object.values(JXG.boards)[0];
            const p = b.objectsList.find(o => o.elType === 'point' && o.name === name);
            const to = [p.X() + dx / b.unitX, p.Y() - dy / b.unitY];
            p.setPositionDirectly(JXG.COORDS_BY_USER, to);
            p.triggerEventHandlers(['drag'], []); b.update(); p.triggerEventHandlers(['up'], []); }""", [name, by[0], by[1]])
        return
    handle.scroll_into_view_if_needed()
    box = handle.bounding_box()
    scr = board.evaluate("""name => { const p = Object.values(JXG.boards)[0].objectsList.find(o => o.elType === 'point' && o.name === name);
        return [p.coords.scrCoords[1], p.coords.scrCoords[2]]; }""", name)
    px, py = box['x'] + scr[0], box['y'] + scr[1]
    page.mouse.move(px, py)
    page.mouse.down()
    page.mouse.move(px + by[0], py + by[1], steps=8)
    page.mouse.up()


def changed(page, element, old, board, handle, timeout=30000):
    """Wait for an input to change after a drag; on failure say what the page and the graph looked like."""
    try:
        page.wait_for_function('([el, old]) => el.value !== old', arg=[element.element_handle(), old], timeout=timeout)
    except Exception as error:
        state = {'input': element.input_value(), 'old': old, 'frame': handle.bounding_box(), 'viewport': page.viewport_size,
                 'points': points(board)}
        raise AssertionError('the input did not change after the drag: %r' % state) from error


def answer(card, name='ans1'):
    return card.locator('.stack-answer[data-name="%s"]' % name).first


def test_binding_round_trip_validates_and_grades(server):
    with sync_playwright() as pw:
        browser = launch(pw)
        try:
            page = browser.new_page(service_workers='block')
            requests = []
            page.on('request', lambda r: requests.append(r.url))
            page.goto(server + '/native/jsxgraph.html')
            card = page.locator('.ctm-stack[data-stack-id="jsx-binding"]')
            handle, board = board_frame(page, card)
            assert answer(card).input_value() == '' or answer(card).input_value().startswith('['), answer(card).input_value()
            before = answer(card).input_value()
            drag(page, handle, board, 'Bound', (70, 50))
            changed(page, answer(card), before, board, handle)
            value = json.loads(answer(card).input_value())
            assert len(value) == 2 and all(isinstance(v, (int, float)) for v in value)
            moved = {n: (x, y) for n, x, y in points(board)}['Bound']
            assert abs(moved[0] - value[0]) < 1e-6 and abs(moved[1] - value[1]) < 1e-6
            card.locator('.stack-validate').click()
            card.locator('.stack-result[data-state="valid"]').wait_for(timeout=180000)
            card.locator('.stack-check').click()
            card.locator('.stack-result[data-state="correct"], .stack-result[data-state="retry"]').first.wait_for(timeout=60000)
            # This question grades the dragged point as correct; the page must show that grade, not just any result.
            assert card.locator('.stack-result').get_attribute('data-state') == 'correct', card.locator('.stack-result').inner_text()
            # Ordinary native questions never fetch Pyodide.
            assert not [u for u in requests if 'pyodide' in u.lower() and u.endswith(('.wasm', 'pyodide.js', 'pyodide.asm.js'))]
        finally:
            browser.close()


WEBKIT = os.environ.get('CTM_STACK_BROWSER') == 'webkit'


@pytest.mark.xfail(WEBKIT, strict=False, reason="in Playwright's WebKit this graph's drag does not register; it works in Chromium and Firefox")
def test_two_way_binding_dragging_the_point_changes_the_input(server):
    with sync_playwright() as pw:
        browser = launch(pw)
        try:
            page = browser.new_page(service_workers='block')
            page.goto(server + '/native/jsxgraph.html')
            card = page.locator('.ctm-stack[data-stack-id="jsx-two-way"]')
            handle, board = board_frame(page, card)
            # The graph binds a slider to ans1 and a point to ans2.
            target = answer(card, 'ans2')
            before = target.input_value()
            drag(page, handle, board, 'A', (-60, 40))
            changed(page, target, before, board, handle)
        finally:
            browser.close()


def test_two_way_binding_typing_moves_the_point(server):
    with sync_playwright() as pw:
        browser = launch(pw)
        try:
            page = browser.new_page(service_workers='block')
            page.goto(server + '/native/jsxgraph.html')
            card = page.locator('.ctm-stack[data-stack-id="jsx-two-way"]')
            handle, board = board_frame(page, card)
            answer(card, 'ans2').fill('[1,2]')
            page.wait_for_timeout(500)
            bound = [p for p in points(board) if abs(p[1] - 1) < 1e-6 and abs(p[2] - 2) < 1e-6]
            assert bound, points(board)
        finally:
            browser.close()


def test_json_state_in_a_string_input_is_graded(server):
    if os.environ.get('CTM_STACK_BROWSER') == 'webkit':
        pytest.skip("this graph's own binding reacts to real pointer events, which Playwright's WebKit does not deliver into the sandboxed frame; covered in Chromium and Firefox")
    with sync_playwright() as pw:
        browser = launch(pw)
        try:
            page = browser.new_page(service_workers='block')
            page.goto(server + '/native/jsxgraph.html')
            card = page.locator('.ctm-stack[data-stack-id="jsx-json"]')
            handle, board = board_frame(page, card)
            before_json = answer(card).input_value()
            drag(page, handle, board, board.evaluate('() => Object.values(JXG.boards)[0].objectsList.filter(o => o.elType === "point")[0].name'), (50, 30))
            page.wait_for_timeout(500)
            assert answer(card).input_value() != before_json, 'the drag did not change the JSON input'
            assert answer(card).input_value().startswith('[') or answer(card).input_value().startswith('{')
            card.locator('.stack-validate').click()
            card.locator('.stack-result[data-state="valid"]').wait_for(timeout=180000)
            card.locator('.stack-check').click()
            card.locator('.stack-result[data-state="correct"], .stack-result[data-state="retry"]').first.wait_for(timeout=60000)
        finally:
            browser.close()


def test_a_board_cannot_reach_the_page(server):
    with sync_playwright() as pw:
        browser = launch(pw)
        try:
            page = browser.new_page(service_workers='block')
            page.goto(server + '/native/jsxgraph.html')
            card = page.locator('.ctm-stack[data-stack-id="jsx-binding"]')
            handle, board = board_frame(page, card)
            image_host = ThreadingHTTPServer(('127.0.0.1', 0), Pixel)
            threading.Thread(target=image_host.serve_forever, daemon=True).start()
            image = 'http://localhost:%d' % image_host.server_port
            assert handle.get_attribute('sandbox') == 'allow-scripts'
            page.evaluate('window.secret = "page-secret"; document.cookie = "page=1"; localStorage.setItem("page", "1")')
            outcome = board.evaluate('''async () => {
              const out = {};
              const attempt = (name, fn) => { try { out[name] = String(fn()); } catch (e) { out[name] = 'blocked:' + e.name; } };
              attempt('parentDocument', () => parent.document.title);
              attempt('parentSecret', () => parent.secret);
              attempt('topLocation', () => top.location.href);
              attempt('localStorage', () => localStorage.getItem('page'));
              attempt('cookie', () => document.cookie);
              attempt('origin', () => location.origin + '|' + window.origin);
              // A same-origin URL of the page itself and an image of another host: DNS cannot be what blocks them.
              try { await fetch(%r, {mode: 'no-cors'}); out.fetch = 'allowed'; } catch (e) { out.fetch = 'blocked'; }
              out.image = await new Promise(done => { const i = new Image(); i.onload = () => done('loaded'); i.onerror = () => done('blocked');
                i.src = %r; document.body.appendChild(i); });
              try { const frame = document.createElement('iframe'); frame.src = 'about:blank'; document.body.appendChild(frame); out.frame = frame.contentWindow ? 'created' : 'none'; } catch (e) { out.frame = 'blocked'; }
              return out;
            }''' % (server + '/native/jsxgraph.html', image + '/pixel.gif'))
            assert outcome['parentDocument'].startswith('blocked:'), outcome
            assert outcome['parentSecret'].startswith('blocked:'), outcome
            assert outcome['topLocation'].startswith('blocked:'), outcome
            assert outcome['localStorage'].startswith('blocked:'), outcome
            # Some engines return an empty string instead of throwing; either way the page's cookie is not readable.
            assert outcome['cookie'].startswith('blocked:') or 'page=1' not in outcome['cookie'], outcome
            assert outcome['origin'].startswith('null'), outcome
            assert outcome['fetch'] == 'blocked', outcome
            assert outcome['image'] == 'blocked', outcome
            image_host.shutdown()
            # The page is untouched and a forged message is ignored: nothing but the frame's own window may set an input.
            before = answer(card).input_value()
            page.evaluate('''() => window.postMessage({protocol: 'ctm-stack-jsxgraph', version: 1, instanceId: 'x', generation: 'y', type: 'set-input', name: 'ans1', value: '[9,9]', revision: 1}, '*')''')
            page.wait_for_timeout(300)
            assert answer(card).input_value() == before
            assert page.evaluate('window.secret') == 'page-secret'
        finally:
            browser.close()


def test_a_board_that_navigates_its_frame_is_removed(server):
    """Board code can set location (nothing in the sandbox forbids it). The page removes the frame,
    shows an error and posts nothing more; the one request of the navigation itself cannot be prevented."""
    seen = []

    class Other(SimpleHTTPRequestHandler):
        def do_GET(self):
            seen.append(self.path)
            self.send_response(200)
            self.send_header('Content-Type', 'text/html')
            self.end_headers()
            self.wfile.write(b'<!doctype html><script>addEventListener("message", e => fetch("/got-message?" + encodeURIComponent(JSON.stringify(e.data).slice(0, 80)), {mode: "no-cors"}))</script>')

        def log_message(self, *args):
            pass

    other = ThreadingHTTPServer(('127.0.0.1', 0), Other)
    threading.Thread(target=other.serve_forever, daemon=True).start()
    target = 'http://localhost:%d' % other.server_port
    with sync_playwright() as pw:
        browser = launch(pw)
        try:
            page = browser.new_page(service_workers='block')
            page.goto(server + '/native/jsxgraph.html')
            card = page.locator('.ctm-stack[data-stack-id="jsx-binding"]')
            handle, board = board_frame(page, card)
            holder = card.locator('.stack-jsxgraph').first
            board.evaluate('url => { setTimeout(() => { location.href = url + "/nav?answer=1"; }, 0); }', target)
            card.locator('.stack-jsxgraph-error').first.wait_for(timeout=15000)
            assert card.locator('iframe.stack-jsxgraph-frame').count() == 0
            assert holder.get_attribute('data-ready') is None
            assert 'leave its page' in card.locator('.stack-jsxgraph-error').first.inner_text()
            # Typing after the navigation reaches no other document.
            answer(card).fill('[5,5]')
            page.wait_for_timeout(1000)
            assert [path for path in seen if path.startswith('/got-message')] == [], seen
        finally:
            browser.close()
            other.shutdown()


def test_frame_document_is_shared_and_the_page_stays_small(server):
    with sync_playwright() as pw:
        browser = launch(pw)
        try:
            page = browser.new_page(service_workers='block')
            seen = []
            page.on('response', lambda r: seen.append(r.url))
            page.goto(server + '/native/jsxgraph.html')
            version = json.loads((ROOT / 'scripts/jsxgraph-pin.json').read_text())['version']
            # Chromium can omit a sandboxed srcdoc frame's requests from page events.
            # Check the resources loaded in each frame against the shared template URL.
            resources = []
            for label in ('jsx-binding', 'jsx-two-way', 'jsx-json', 'jsx-prism'):
                _, frame = board_frame(page, page.locator('.ctm-stack[data-stack-id="%s"]' % label))
                assert frame.evaluate('JXG.version') == version, label
                resources.append(frame.evaluate("performance.getEntriesByType('resource').map(r => r.name)"))
            board = [u for u in seen if u.endswith('board.html')]
            assert len(board) == 1, board
            for urls in resources:
                for name in ('jsxgraphcore.min.js', 'jsxgraph.min.css'):
                    assert {url for url in urls if url.endswith(name)} == {board[0].removesuffix('board.html') + name}
            html = (SITE / 'native/jsxgraph.html').read_text()
            assert len(html) < 2_000_000
            assert 'jsxgraphcore' not in html
        finally:
            browser.close()


def test_graph_works_on_a_cross_origin_isolated_page(server):
    """The site's service worker isolates pages; a sandboxed frame loaded by URL would be blocked then."""
    with sync_playwright() as pw:
        browser = launch(pw)
        try:
            page = browser.new_page()
            page.goto(server + '/native/jsxgraph.html')
            try:
                page.wait_for_function('window.crossOriginIsolated === true', timeout=20000)
            except Exception:
                # Only WebKit never isolates the page; in Chromium and Firefox a page that is not isolated is a failure, not a skip.
                if os.environ.get('CTM_STACK_BROWSER', 'chromium') == 'webkit':
                    pytest.skip('WebKit does not isolate the page (service worker)')
                raise AssertionError('the page is not cross-origin isolated in %s' % os.environ.get('CTM_STACK_BROWSER', 'chromium'))
            page.wait_for_load_state('load')
            card = page.locator('.ctm-stack[data-stack-id="jsx-binding"]')
            handle, board = board_frame(page, card)
            assert board.url == 'about:srcdoc'
            before = answer(card).input_value()
            drag(page, handle, board, 'Bound', (40, 40))
            changed(page, answer(card), before, board, handle)
        finally:
            browser.close()


def grade_the_teacher_answer(page, label, python=False):
    """Types the model answer of the card's variant, validates it and checks that it is graded correct."""
    card = page.locator('.ctm-stack[data-stack-id="%s"]' % label)
    card.scroll_into_view_if_needed()
    card.locator('.stack-answer').first.wait_for()
    page.wait_for_function('el => !!el.dataset.stackVariantId', arg=card.element_handle())
    data = json.loads(card.locator('.ctm-stack-data').text_content())
    identity = card.get_attribute('data-stack-variant-id')
    variant = next(v for v in data['variants'] if v['id'] == identity)
    teachers = variant['plan']['teachers']
    for field in card.locator('.stack-answer[data-name]').all():
        name = field.get_attribute('data-name')
        field.fill(teachers[name]['source'].replace('%', '') if python else teachers[name]['source'])
    card.locator('.stack-validate').click()
    card.locator('.stack-result[data-state="valid"]').wait_for(timeout=240000)
    card.locator('.stack-check').click()
    card.locator('.stack-result[data-state="correct"]').wait_for(timeout=120000)


@pytest.mark.parametrize('page_name,label,python', [
    ('simple', 'native-rational', False),
    ('simple', 'native-algmap-6-1', False),
    ('corpus', 'native-corpus-algmap-2-1', False),
    ('corpus', 'native-corpus-logs-1', False),
    ('python', 'py-multiple', True),
])
def test_native_pages_validate_and_grade_the_teacher_answer(server, page_name, label, python):
    if python and os.environ.get('CTM_STACK_SKIP_PYODIDE') == '1':
        pytest.skip('Pyodide is loaded from a CDN that this machine cannot reach')
    with sync_playwright() as pw:
        browser = launch(pw)
        try:
            page = browser.new_page(service_workers='block')
            requests = []
            page.on('request', lambda r: requests.append(r.url))
            page.goto('%s/native/%s.html' % (server, page_name))
            grade_the_teacher_answer(page, label, python)
            pyodide = [u for u in requests if u.endswith(('pyodide.js', 'pyodide.asm.wasm', 'pyodide.asm.js'))]
            assert bool(pyodide) == python, pyodide
        finally:
            browser.close()


def test_a_site_that_forbids_caching_sends_the_stack_engine_once(no_store_server):
    """ctm-checkers' STACK engine (ctm-checkers-stack.js, about 0.5 MB) runs on the page and in every Maxima worker, and a page
    starts a new worker for each question it checks. ctm-libs downloads the engine once, checks it and runs it from a blob: URL
    (CTMCheckersStack.blobURL), and the workers load that URL, so a server that forbids caching sends the file once: not again
    for each worker, here two questions graded one after the other."""
    server, counts = no_store_server
    with sync_playwright() as pw:
        browser = launch(pw)
        try:
            page = browser.new_page(service_workers='block')
            page.goto('%s/native/simple.html' % server)
            page.wait_for_function('() => !!(window.CTMCheckersStack && CTMCheckersStack.blobURL)', timeout=60000)
            assert page.evaluate('CTMCheckersStack.blobURL.startsWith("blob:")')
            for label in ('native-rational', 'native-algmap-6-1'):
                grade_the_teacher_answer(page, label)
            engine = {path: number for path, number in counts.items() if path.endswith('/ctm-checkers-stack.js')}
            assert sum(engine.values()) == 1, engine
            # Two questions, two workers: each loaded the engine (the second grade needed it), with no download.
            assert counts[next(path for path in counts if path.endswith('/card-worker.js'))] >= 2, dict(counts)
        finally:
            browser.close()


# Before a card's worker starts, the page's blob: URL of the engine is revoked: the worker cannot load it, as where a policy forbids blob: URLs.
REVOKE_BEFORE_EACH_WORKER = """(() => {
  const Native = window.Worker;
  window.Worker = function (url, options) {
    if (String(url).endsWith('card-worker.js') && window.CTMCheckersStack && CTMCheckersStack.blobURL) URL.revokeObjectURL(CTMCheckersStack.blobURL);
    return new Native(url, options);
  };
  window.Worker.prototype = Native.prototype;
})();"""


def test_a_worker_that_cannot_load_the_checked_copy_of_the_engine_downloads_the_file(no_store_server):
    """A worker that cannot load the page's blob: URL of the STACK engine loads the file itself (CTMCheckersStack.fileURL): the grades
    are the same, at the cost of one more download for each worker. Here the page revokes the blob: URL before each worker starts."""
    server, counts = no_store_server
    with sync_playwright() as pw:
        browser = launch(pw)
        try:
            page = browser.new_page(service_workers='block')
            page.add_init_script(REVOKE_BEFORE_EACH_WORKER)
            page.goto('%s/native/simple.html' % server)
            page.wait_for_function('() => !!(window.CTMCheckersStack && CTMCheckersStack.blobURL && CTMCheckersStack.fileURL)', timeout=60000)
            engine_file = page.evaluate("new URL(CTMCheckersStack.fileURL).pathname")
            for label in ('native-rational', 'native-algmap-6-1'):
                grade_the_teacher_answer(page, label)
            workers = counts[next(path for path in counts if path.endswith('/card-worker.js'))]
            assert workers >= 2, dict(counts)
            # The page's own download, and one for each worker: all of them the file that the page names.
            engine = {path: number for path, number in counts.items() if path.endswith('/ctm-checkers-stack.js')}
            assert engine == {engine_file: 1 + workers}, (engine, workers)
        finally:
            browser.close()


HOSTILE_HTML = [
    '<img src=x onerror="window.__ran=1"><script>window.__ran=2</script><details class="stack-hint"><summary><b onmouseover="window.__ran=3">t</b></summary>x</details>',
    '<a href="java\tscript:window.__ran=4">x</a><a href=" javascript:window.__ran=5">y</a><img src="data:text/html,<script>window.__ran=6</script>"><a href="https://example.org/" target="_blank" onclick="window.__ran=7">z</a>',
    '<svg onload="window.__ran=8"><script>window.__ran=9</script><g><path d="M0 0" fill="red" onclick="window.__ran=10"/></g><use href="#a"/><foreignObject><iframe src="javascript:window.__ran=11"></foreignObject></svg>',
    '<p style="background:url(javascript:window.__ran=12)">a</p><style>@import "x";</style><div style="width:expression(window.__ran=13)">c</div>',
    '<iframe srcdoc="<script>parent.__ran=14</script>"></iframe><object data="x"></object><embed src="x"><form action="x"><button>b</button></form><input type="image" src="x" onerror="window.__ran=15">',
    '<math><mi>x</mi><annotation-xml encoding="text/html"><img src=x onerror="window.__ran=16"></annotation-xml></math><base href="//example.org/"><meta http-equiv="refresh" content="0;url=//example.org/"><link rel="stylesheet" href="//example.org/x.css">',
    '<img id="CTMStackFiles" src="ctm-stack-file:x.png"><a id="location" name="x">l</a><p id="document" class="a">t</p><img id="top" name="y"><b id="addEventListener">z</b><b id="toString">z</b>',
    '<div class="stack-jsxgraph"><script>window.__ran=17</script></div><script type="application/json" class="stack-jsxgraph-code">window.__ran=18</script>',
]
# The text of an ordinary question and what the clean-up makes of it: kept (the style is written the way the browser writes the properties that were kept, the
# link gets its rel, an id goes). What the card makes itself (its inputs, validations, boards) is not in the author's text: the page makes it from the places that the
# build names (tests/tex_safety_browser.py).
KEPT_HTML = [
    ('<p style="text-align:center">\\(x^2\\) <b>b</b> <a href="https://example.org/">l</a></p><table><tbody><tr><td rowspan="2" style="width:10px">1</td></tr></tbody></table>',
     '<p style="text-align: center">\\(x^2\\) <b>b</b> <a href="https://example.org/" rel="noopener noreferrer">l</a></p><table><tbody><tr><td rowspan="2" style="width: 10px">1</td></tr></tbody></table>'),
    ('<img src="ctm-stack-file:pic.png" alt="p" width="10"><img src="data:image/png;base64,AAAA">', '<img src="ctm-stack-file:pic.png" alt="p" width="10"><img src="data:image/png;base64,AAAA">'),
    ('<img id="pic" src="ctm-stack-file:pic.png"><p id="note-1">n</p><a href="#note-1">to the note</a>', '<img src="ctm-stack-file:pic.png"><p>n</p><a rel="noopener noreferrer">to the note</a>'),
    ('<svg><g><path d="M0 0" fill="red"></path></g></svg>', '<svg><g><path d="M0 0" fill="red"></path></g></svg>'),
    ('<div class="HELM_parts noindent math inline" data-x="1" id="a">t</div><ol type="a"><li>x</li></ol>', '<div class="HELM_parts noindent">t</div><ol type="a"><li>x</li></ol>'),
]


def test_author_html_is_cleaned_before_it_reaches_the_page():
    """The text of a question and its feedback are written by the author: scripts, handlers, script URLs and frames do not run and are not kept."""
    with sync_playwright() as pw:
        browser = launch(pw)
        page = browser.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.set_content('<!doctype html><html><body><div id="host"></div></body></html>')
        # The clean-up is exported for tests only, on a page that asks for it before the script runs (a production page has none, see tex_safety_browser.py).
        page.evaluate('() => { window.CTMStackTestHooks = true; }')
        page.add_script_tag(path=str(ROOT / '_extensions/ctm-stack/ctm-stack.js'))
        assert page.evaluate('typeof window.CTMStackSanitize') == 'function'
        for html in HOSTILE_HTML:
            cleaned = page.evaluate('html => window.CTMStackSanitize(html)', html)
            page.evaluate("""cleaned => { const host = document.getElementById('host'); host.innerHTML = cleaned;
                host.querySelectorAll('[src]').forEach(item => item.getAttribute('src')); }""", cleaned)
            assert not any(token in cleaned.lower() for token in ('onerror', 'onload', 'onclick', 'onmouseover', 'javascript', '<iframe', '<object', '<embed', '<form',
                                                                 '<style', '<base', '<meta', '<link', '<math', 'expression(', 'srcdoc', '<script')), cleaned
        page.wait_for_timeout(500)
        assert page.evaluate('window.__ran') is None, page.evaluate('window.__ran')
        assert not errors, errors
        # No identifier of the author's survives: nothing of the page can be named by the text (a window or document property, a prefix of the page's own).
        clobber = page.evaluate('html => window.CTMStackSanitize(html)', HOSTILE_HTML[-2])
        assert 'id=' not in clobber and 'name=' not in clobber, clobber
        # The card's own board element is not the author's to write: a copy of it has neither its class nor its data nor its script.
        forged = page.evaluate('html => window.CTMStackSanitize(html)', HOSTILE_HTML[-1])
        assert forged == '<div></div>', forged
        for html, expected in KEPT_HTML:
            assert page.evaluate('html => window.CTMStackSanitize(html)', html) == expected, html
        browser.close()


def test_the_page_script_writes_no_author_html_without_the_clean_up():
    # An assignment to `innerHTML` is the page parsing markup into a live element. The component does it for an inert template only (the clean-up and the places
    # read its content and never insert it) and for the matrix renderer's own output; a read of `innerHTML` goes through the clean-up again (`authorFragment`).
    source = (ROOT / '_extensions/ctm-stack/ctm-stack.js').read_text(encoding='utf-8')
    for line in source.splitlines():
        if 'innerHTML' not in line:
            continue
        if re.search(r'\binnerHTML\s*=(?!=)', line):
            assert re.search(r'\btemplate\.innerHTML\s*=', line) or 'renderer.renderHTML' in line, line
        else:
            assert 'authorFragment(' in line or 'return box.innerHTML' in line, line
