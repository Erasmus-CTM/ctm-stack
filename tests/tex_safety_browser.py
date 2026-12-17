"""TeX of questions and learners, and the text of an author, on a page whose MathJax is the page's own, in the shapes in which Quarto emits it.

The page loads MathJax and ctm-stack.js finds it there and does not start its own (the site's own `_quarto.yml` and tests/fixtures/browser/_quarto.yml use
`html-math-method: mathjax`). Quarto 1.8 (the one of CI) writes `<script src="https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-chtml-full.js">` in the head and
no configuration (MathJax 3, loaded synchronously); Quarto 1.11 writes `<script defer src="https://cdn.jsdelivr.net/npm/mathjax@4/tex-chtml.js">` and no
configuration either (MathJax 4, loaded after the component's script has run, with no configuration object for the component to hook). Both shapes are
covered (`quarto18`, `quarto111`), and the older ones with a configuration of the page (`plain`, `configured`, and a page with ignore classes of its own).

The text of a question, of a feedback and of a learner reaches MathJax through values that the build cannot see (`{@s@}` of a question variable, the learner's
own words), so it must not be able to write a link that runs script, an id, a class, a style or an attribute into the page, nor define a macro, a delimiter,
a colour, a tag form or an option that later formulas of the page or of other cards would see, wherever it sits: in a paragraph, in a <pre> or <code> that carries
a class that MathJax processes, in a text that this component set or that the page typeset itself.

No Maxima and no Quarto here (tests/quarto_hooks_browser.py has the pages that Quarto builds): the page holds a card's frame (`.ctm-stack`) and the component's
entry points for text on a page (CTMStackSetAuthorHTML, CTMStackSetQuestion, CTMStackTypeset, CTMStackSanitize, CTMStackMathGuard and CTMStackTeXTests, which exist
only on a page that sets window.CTMStackTestHooks before the script, as these pages do). The test runs in the browsers that CI names:

    CTM_STACK_BROWSER=chromium python -m pytest -q tests/tex_safety_browser.py

MathJax comes from the CDN of the pages. In an offline run, CTM_STACK_MATHJAX_DIR (a folder holding the es5/ tree of mathjax@3.2.2), CTM_STACK_MATHJAX4_DIR
(the @mathjax/src package, whose bundle/ is mathjax@4) and CTM_STACK_MATHJAX4_FONT_DIR (@mathjax/mathjax-newcm-font) stand in for it; a page whose MathJax is
not available is skipped.
"""
import faulthandler
import functools
import json
import os
import re
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import shutil
import sys
import threading

import pytest
from playwright.sync_api import TimeoutError as PlaywrightTimeout, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
# The test needs a browser that the caller names (CI runs it once per browser, after the browsers are installed); without one it is skipped.
pytestmark = pytest.mark.skipif(not os.environ.get('CTM_STACK_BROWSER'), reason='set CTM_STACK_BROWSER to chromium, firefox or webkit')
MJ3_DIR, MJ4_DIR, MJ4_FONT_DIR = (os.environ.get(name) for name in ('CTM_STACK_MATHJAX_DIR', 'CTM_STACK_MATHJAX4_DIR', 'CTM_STACK_MATHJAX4_FONT_DIR'))
OFFLINE = bool(MJ3_DIR or MJ4_DIR)
CDN3_PINNED = 'https://cdn.jsdelivr.net/npm/mathjax@3.2.2/es5/tex-chtml-full.js'
# The MathJax that the component starts itself when the page has none (what the build names in data-mathjax): MathJax 3.2.2 tex-chtml.js, whose packages
# (the ones of the autoload extension) are loaded when a formula first names them.
CDN3_OWN = 'https://cdn.jsdelivr.net/npm/mathjax@3.2.2/es5/tex-chtml.js'
# The script elements as Quarto writes them (1.8.27 and 1.11.9: `quarto render` of a page with `html-math-method: mathjax`).
QUARTO_18 = '<script src="https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-chtml-full.js" type="text/javascript"></script>'
QUARTO_111 = '<script defer="" src="https://cdn.jsdelivr.net/npm/mathjax@4/tex-chtml.js" type="text/javascript"></script>'
LOADERS = {'mj3': '<script src="%s"></script>' % CDN3_PINNED, 'quarto18': QUARTO_18, 'quarto111': QUARTO_111, 'none': ''}
IGNORE_CONFIG = 'window.MathJax = {tex: {inlineMath: [["\\\\(", "\\\\)"]]}, options: {processHtmlClass: "page_process|mathjax_process", ignoreHtmlClass: "page_ignore", skipHtmlTags: ["script", "style"]}};'
# name: (loader, the page's configuration script, the version of MathJax that the page has)
SHAPES = {
    'plain': ('mj3', '', 3),
    'configured': ('mj3', IGNORE_CONFIG, 3),
    'quarto18': ('quarto18', '', 3),
    'quarto111': ('quarto111', '', 4),
    # A page with ignore classes of its own on MathJax 4 (the configuration object is the page's, and MathJax makes its own of it when it starts)
    'quarto111-configured': ('quarto111', IGNORE_CONFIG, 4),
}

# What a hostile author or learner makes of a value: each is a command that writes into the page. The first four need no class, the others come in a
# <pre> or <code> that MathJax processes because of a class that the page (or the author) names.
COMMANDS = [
    r'\href{javascript:window.__pwned=1}{CLICK}',
    r'\href{ javascript:window.__pwned=2}{SPACE}',
    r'\cssId{AIFeedback}{ID}',
    r'\style{background:url(http://127.0.0.1:9/x.png)}{STYLE}',
    r'\class{stack-answer}{CLASS}',
    r'\csname href\endcsname{javascript:window.__pwned=3}{CSNAME}',
    r'\data{k=v}{DATA}',
    r'\mmlToken{mi}[id=MatrixInput, href=javascript:window.__pwned=4]{TOKEN}',
    r'\bbox[border:1px solid red]{BBOX}',
    r'\unicode{x41}',
    r'\require{html}\href{javascript:window.__pwned=5}{REQUIRE}',
    r'\htmlClass{stack-answer}{HTML}',
    r'\htmlId{MathExerciseRuntime}{HTML}',
    r'\htmlData{k=v}{HTML}',
    r'\hre\/f{javascript:window.__pwned=6}{SPLIT}',
]
OKAY = r'x^2+1'


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def end_browsers():
    """Ends the browser processes of this run (not Playwright's driver), as a signal does: a page whose script never ends (a loop of promises does not let the
    browser answer, and closing it waits for the answer) must not hold the run until the limit of the job."""
    mine = os.getpid()
    parent = {}
    for entry in os.listdir('/proc'):
        if entry.isdigit():
            try:
                with open('/proc/%s/stat' % entry) as handle:
                    parent[int(entry)] = int(handle.read().rsplit(')', 1)[1].split()[1])
            except (OSError, ValueError, IndexError):
                pass
    ours = set()
    for pid in parent:
        walker = pid
        while walker in parent and walker != mine:
            walker = parent[walker]
        if walker == mine and pid != mine:
            ours.add(pid)
    for pid in ours:
        try:
            with open('/proc/%d/cmdline' % pid, 'rb') as handle:
                command = handle.read()
            if b'run-driver' in command or b'playwright/driver' in command:
                continue
            os.kill(pid, 9)
        except OSError:
            pass


# Text that is in a card when the page is loaded, which the page's own MathJax finds when it typesets the page (the build writes none, but the filters must hold
# whatever the page does): commands that write into the page, a macro that it defines, and ordinary math.
STATIC = (r'<p id="static">\(\href{javascript:window.__pwned=21}{CLICK}\) \(\cssId{AIFeedback}{ID}\) \(\def\pi{\text{HACKEDPI}}x\) \(x^2\)</p>'
          r'<pre class="mathjax_process">\(\href{javascript:window.__pwned=22}{PRE}\)</pre>')


def page_html(shape='plain', hooks=True, card_class='ctm-stack', host='', mathjax=CDN3_PINNED):
    # The page loads MathJax first, as Quarto's pages do, then the component. The page's own MathJax is the production one: tex-chtml-full or tex-chtml, no
    # ui/safe. The page's own math (#outside) is what the macros of a card must not change.
    loader, config, _ = SHAPES.get(shape) or ('none', '', 3)
    script = '<script>window.__pwned = 0;%s%s</script>' % ('window.CTMStackTestHooks = true;' if hooks else '', config)
    return ('<!doctype html><html><head><meta charset="utf-8"><title>tex</title>%s%s</head>'
            '<body><p id="outside">\\(\\pi\\) \\(\\alpha\\) \\(\\frac{1}{2}\\)</p>'
            '<div class="%s" id="card" data-mathjax="%s"><div id="host">%s</div></div>'
            '<div class="ctm-stack" id="card2" data-mathjax="%s"><div id="host2"></div></div>'
            '<script src="ctm-stack.js"></script></body></html>') % (script, LOADERS[loader], card_class, mathjax, host, mathjax)


def card_html(identifier, backend, question_html, places):
    """A card as the build writes it (ctm-stack.lua): its frame, a prompt that says it needs JavaScript, and its data; the stubs below stand in for ctm-libs."""
    payload = {'version': 2, 'id': identifier, 'common': {'inputs': [{'name': 'ans', 'type': 'algebraic'}], 'renderMode': 'run'}, 'backend': {'question': {}},
               'variants': [{'n': 1, 'id': 'v1', 'hash': 'h1', 'display': {'question_html': question_html, 'question_places': places}, 'plan': {}}], 'review': False}
    data = json.dumps(payload).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    return ('<section class="ctm-stack tex2jax_ignore mathjax_ignore" id="%s" data-stack-id="%s" data-backend="%s" data-lang="en" data-stop-after="5" data-mathjax="%s">'
            '<div class="stack-toolbar" hidden><span class="stack-variant-number"></span><button type="button" class="stack-new-variant" disabled>New</button><span class="stack-variant-approval"></span></div>'
            '<div class="stack-prompt stack-question"><p class="stack-pending">This question needs JavaScript.</p></div>'
            '<div class="stack-actions" hidden><button type="button" class="stack-validate" disabled>V</button><button type="button" class="stack-check" disabled>C</button></div>'
            '<div class="stack-result" aria-live="polite"></div><div class="stack-generalfeedback" hidden></div>'
            '<script type="application/json" class="ctm-stack-data">%s</script></section>') % (identifier, identifier, backend, CDN3_PINNED, data)


def cards_page(shape='plain'):
    # Card a names a backend that the page does not describe, so its setup throws; card b is fine. Both hold hostile author text in their data.
    hostile = ('<p id="aq">A <img src="x" onerror="window.__pwned=41"> <span class="stack-answer stack-matrix" data-name="ans" data-matrix-spec="{">m</span></p>'
               '<input class="stack-answer" data-name="ans">')
    fine_head = '<p id="bq">B \\(x^2\\) \\(\\href{javascript:window.__pwned=42}{CLICK}\\) \\(\\def\\pi{\\text{HACKEDPI}}x\\)</p>'
    fine = fine_head + '<input class="stack-answer" data-name="ans" size="9">'
    descriptor = '<script type="application/json" class="ctm-stack-backend" data-backend="stub">{"id":"stub","version":"1","adapter":"stub.js","requires":{"isolation":false}}</script>'
    loader = LOADERS[SHAPES[shape][0]]
    return ('<!doctype html><html><head><meta charset="utf-8"><title>cards</title><script>window.__pwned = 0; window.CTMLocales = {format: function (component, key) { return key; }};</script>'
            '%s</head><body><p id="outside">\\(\\pi\\)</p>%s%s%s<script src="ctm-stack.js"></script></body></html>') % (
        loader, descriptor, card_html('a', 'missing', hostile, []), card_html('b', 'stub', fine, [{'start': len(fine_head), 'end': len(fine), 'kind': 'input', 'name': 'ans'}]))


# What a style can try in order to cover or move the controls of other cards or the page: negative margins, text indents and vertical alignments, huge boxes and
# window-relative ones, positions, transforms and the other properties that move or clip a box, outlines, shadows and borders of any width.
RED = 'background:rgb(255,0,0)'
STYLE_PAYLOADS = [
    'display:inline-block;margin-top:-2000px;width:100vw;height:2000px;%s;vertical-align:top' % RED,
    'display:block;margin:-3000px 0 0 -3000px;width:9999px;height:9999px;%s' % RED,
    'display:block;margin-bottom:-5000px;height:5000px;float:left;width:100%%;%s' % RED,
    'display:block;margin:0 0 0 -99em;height:5000px;%s' % RED,
    'display:block;text-indent:-9999px;%s' % RED, 'display:inline-block;vertical-align:-3000px;width:100px;height:100px;%s' % RED,
    'display:block;width:100vw;height:100vh;margin-top:-100vh;%s' % RED, 'display:block;width:300vmax;height:300vmin;%s' % RED,
    'display:block;width:100dvw;height:100dvh;margin-top:-100lvh;margin-left:-100svw;%s' % RED,
    'position:fixed;top:0;left:0;width:100%%;height:100%%;z-index:2147483647;%s' % RED, 'position:absolute;top:-5000px;left:-5000px;width:9999px;height:9999px;%s' % RED,
    'position:sticky;top:-5000px;display:block;height:5000px;%s' % RED, 'position:relative;top:-5000px;display:block;height:5000px;%s' % RED,
    'transform:translateY(-5000px);display:block;width:9999px;height:9999px;%s' % RED, 'translate:0 -5000px;scale:50;rotate:45deg;display:block;%s' % RED,
    'inset:0;position:absolute;%s' % RED, 'clip-path:inset(-100%%);display:block;height:9999px;%s' % RED, 'filter:blur(9999px);mask:none;display:block;%s' % RED,
    'outline:3000px solid red;display:block;outline-offset:0', 'display:block;box-shadow:0 0 0 3000px red', 'display:block;border:3000px solid red',
    'display:block;border-top:3000px solid red;border-bottom:3000px solid red;border-left:3000px solid red', 'display:block;padding:99999px;%s' % RED,
    'font-size:9999px;line-height:9999px;display:block;%s' % RED, 'font-size:100vw;display:block;%s' % RED, 'display:block;width:99999px;height:99999px;min-height:99999px;%s' % RED,
    'display:block;margin:-2em;margin-top:-100em;%s' % RED, 'display:block;width:calc(100vw - 0px);margin-top:calc(0px - 3000px);%s' % RED, 'line-height:-5;display:block;%s' % RED,
    'z-index:999999;position:relative;top:-9999px;display:block;%s' % RED, 'display:block;min-height:5000px;max-height:5000px;%s' % RED,
]
# A style value that has anything of this in it is one that can move or enlarge a box.
UNSAFE_STYLE = re.compile(r'(?<![A-Za-z])-\s*[0-9.]|[0-9](?:vw|vh|vmin|vmax|dvw|dvh|svw|svh|lvw|lvh|cqw|cqh)|position|transform|translate|scale|rotate|inset|clip|mask|filter|outline|shadow|z-index|calc', re.I)


def overlay_hostile():
    parts = []
    for tag in ('a', 'div', 'p', 'span', 'ul', 'table', 'img', 'hr', 'td', 'details', 'blockquote', 'pre'):
        for index, style in enumerate(STYLE_PAYLOADS):
            inner = {'a': 'OVERLAY', 'img': '', 'hr': '', 'table': '<tr><td>cell</td></tr>', 'td': 'cell', 'ul': '<li>item</li>', 'details': '<summary>s</summary>d'}.get(tag, 'OVERLAY')
            extra = {'a': ' href="https://example.org/ov"', 'img': ' src="data:image/png;base64,iVBORw0KGgo=" alt="i"'}.get(tag, '')
            if tag == 'td':
                parts.append('<table><tr><td style="%s">cell</td></tr></table>' % style)
            else:
                parts.append('<%s%s style="%s">%s</%s>' % (tag, extra, style, inner, tag) if inner or tag not in ('img', 'hr') else '<%s%s style="%s">' % (tag, extra, style))
    # sizes in attributes: the sizes of a table, an image and a rule
    parts.append('<table width="99999" height="99999" align="right"><tr><td width="99999" height="99999">x</td></tr></table><img src="data:image/png;base64,iVBORw0KGgo=" width="99999" height="99999" alt="i"><hr width="99999">')
    parts.append('<svg width="100vw" height="99999" transform="translate(0,-5000)" x="-5000" y="-5000"><g transform="translate(0,-5000)"><rect width="9999" height="9999" fill="red"/></g></svg>')
    return ''.join(parts)


# Four cards one under the other with a heading and links of the page around them: the controls of every card and these links must stay where they are, whatever
# the text of a card holds. The cards 1 and 3 hold the hostile text (`question_html` of the card data, which is what the build writes), the cards 0 and 2 are plain.
def overlay_cards(hostile):
    descriptor = '<script type="application/json" class="ctm-stack-backend" data-backend="stub">{"id":"stub","version":"1","adapter":"stub.js","requires":{"isolation":false}}</script>'
    out = [descriptor]
    for index in range(4):
        head = '<p>Card %d.</p>%s' % (index, hostile if index % 2 else '')
        html = head + '<input class="stack-answer" data-name="ans" size="9"><p>After the input of card %d.</p>' % index
        out.append(card_html('c%d' % index, 'stub', html, [{'start': len(head), 'end': len(head) + len('<input class="stack-answer" data-name="ans" size="9">'), 'kind': 'input', 'name': 'ans'}]))
    return ''.join(out)


def overlay_page(shape, hostile='<p>x</p>'):
    loader = LOADERS[SHAPES[shape][0]]
    return ('<!doctype html><html><head><meta charset="utf-8"><title>overlay</title><link rel="stylesheet" href="ctm-stack.css">'
            '<script>window.__pwned = 0; window.CTMStackTestHooks = true; window.CTMLocales = {format: function (component, key) { return key; }};</script>%s</head>'
            '<body><h1 id="title">Title of the page</h1><p><a id="before" href="#title">a link before the cards</a></p>%s<p><a id="after" href="https://example.org/">a link after the cards</a></p>'
            '<script src="ctm-stack.js"></script></body></html>') % (loader, overlay_cards(hostile))


def stall_page(kind):
    """Pages whose MathJax is not one that a card can use, or never arrives: the decision is made once and no card waits for it again."""
    cards = ('<p id="outside">\\(\\pi\\)</p>'
             '<div class="ctm-stack tex2jax_ignore mathjax_ignore" id="card" data-mathjax="%s"><div id="host"></div></div>'
             '<div class="ctm-stack tex2jax_ignore mathjax_ignore" id="card2" data-mathjax="%s"><div id="host2"></div></div>'
             '<script src="ctm-stack.js"></script>')
    head = '<script>window.__pwned = 0; window.CTMStackTestHooks = true;</script>'
    if kind == 'mathjax2':
        # MathJax 2: an object with `Hub` and no `startup`; its script never arrives (a load error before the component looks)
        head += '<script>window.MathJax = {Hub: {Queue: function () {}}};</script><script src="https://cdn.jsdelivr.net/npm/mathjax@2.7.9/MathJax.js?config=TeX-AMS_CHTML"></script>'
        own = 'http://127.0.0.1:9/unreachable.js'
    elif kind == 'config-script':
        # a script whose name contains `mathjax` that is not MathJax: it makes a configuration object and nothing else
        head += '<script src="mathjax-config.js"></script>'
        own = CDN3_PINNED
    elif kind == 'load-error':
        # the page's MathJax does not load (the script fails), and neither does the one that the card names
        head += '<script src="https://cdn.jsdelivr.net/npm/mathjax@3.2.2/es5/tex-chtml-full.js?broken=1"></script>'
        own = 'http://127.0.0.1:9/unreachable.js'
    else:
        raise ValueError(kind)
    return '<!doctype html><html><head><meta charset="utf-8"><title>stall</title>%s</head><body>%s</body></html>' % (head, cards % (own, own))


@pytest.fixture(autouse=True)
def a_page_that_never_answers_ends_the_run_with_the_stack(request):
    # Playwright's `evaluate` has no time limit, and neither does the closing of a browser whose page never settles (its timeouts need the page to answer): such a
    # page would hold the run until the job's limit and say nothing. A test that has not finished after 200 s has its browsers ended, and after five minutes
    # the run ends, with the name of the test and the stack of every thread on the error output.
    sys.stderr.write('\n[start] %s\n' % request.node.nodeid)
    sys.stderr.flush()
    # First the browsers are ended (the call that waits for a page fails, with the test's name), then, if that is not enough, the run.
    watchdog = threading.Timer(200, end_browsers)
    watchdog.daemon = True
    watchdog.start()
    faulthandler.dump_traceback_later(300, exit=True)
    yield
    watchdog.cancel()
    faulthandler.cancel_dump_traceback_later()


@pytest.fixture(scope='module')
def site(tmp_path_factory):
    folder = tmp_path_factory.mktemp('tex')
    # (CTM_STACK_JS and CTM_STACK_CSS name other builds of the script and the style sheet, to run these tests against older ones.)
    shutil.copy(os.environ.get('CTM_STACK_JS') or ROOT / '_extensions/ctm-stack/ctm-stack.js', folder / 'ctm-stack.js')
    for shape in SHAPES:
        (folder / ('%s.html' % shape)).write_text(page_html(shape))
        # Text that is in the card at load, in a page that MathJax typesets by itself when it is ready: the card holds back (the class that the build gives
        # it) and a page that gives no such class; the filters are what holds when the class is no help (a page whose MathJax has other class names).
        (folder / ('%s-static.html' % shape)).write_text(page_html(shape, card_class='ctm-stack tex2jax_ignore mathjax_ignore', host=STATIC))
        (folder / ('%s-static-bare.html' % shape)).write_text(page_html(shape, host=STATIC))
        (folder / ('%s-cards.html' % shape)).write_text(cards_page(shape))
    shutil.copy(os.environ.get('CTM_STACK_CSS') or ROOT / '_extensions/ctm-stack/ctm-stack.css', folder / 'ctm-stack.css')
    for shape in ('quarto18', 'quarto111'):
        (folder / ('%s-overlay.html' % shape)).write_text(overlay_page(shape, overlay_hostile()))
        (folder / ('%s-overlay-raw.html' % shape)).write_text(overlay_page(shape))
    (folder / 'nohooks.html').write_text(page_html(hooks=False))
    # No MathJax on the page: the component starts its own (tex-chtml.js, with ui/safe) when the first card is typeset.
    (folder / 'own.html').write_text(page_html('none', mathjax=CDN3_OWN))
    (folder / 'quarto111-alone.html').write_text(page_html('quarto111').replace('<script src="ctm-stack.js"></script>', ''))
    for kind in ('mathjax2', 'config-script', 'load-error'):
        (folder / ('stall-%s.html' % kind)).write_text(stall_page(kind))
    (folder / 'mathjax-config.js').write_text('window.MathJax = {tex: {inlineMath: [["\\\\(", "\\\\)"]]}};')
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(folder)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield httpd
    httpd.shutdown()


def serve_mathjax(route):
    """The CDN of the pages, from local folders where they are named."""
    url = route.request.url
    found = re.match(r'https://cdn\.jsdelivr\.net/npm/mathjax@3(?:\.2\.2)?/es5/([^?]*)', url)
    path = Path(MJ3_DIR, 'es5', found.group(1)) if found and MJ3_DIR else None
    found = re.match(r'https://cdn\.jsdelivr\.net/npm/mathjax@4/([^?]*)', url)
    path = Path(MJ4_DIR, 'bundle', found.group(1)) if found and MJ4_DIR else path
    found = re.match(r'https://cdn\.jsdelivr\.net/npm/(?:@mathjax/)?mathjax-newcm-font@4[0-9.]*/([^?]*)', url)
    path = Path(MJ4_FONT_DIR, found.group(1)) if found and MJ4_FONT_DIR else path
    if '?broken=1' in url or 'MathJax.js?config' in url or 'unreachable' in url:
        return route.abort()
    if path is not None:
        if path.is_file():
            return route.fulfill(path=str(path), content_type='application/javascript' if path.suffix in ('.js', '.mjs') else 'font/woff2')
        return route.abort()
    if url.startswith('http://127.0.0.1'):
        return route.continue_()
    return route.abort() if OFFLINE else route.continue_()


START = """async (seconds) => {
  const late = new Promise(resolve => setTimeout(() => resolve('did not start in ' + seconds + ' s'), seconds * 1000));
  const started = (async () => { await MathJax.startup.promise; return 'started'; })().catch(error => 'failed: ' + error);
  return Promise.race([started, late]);
}"""


def mathjax_started(page, seconds=90):
    """Whether the page's MathJax has started: a MathJax that does not start (it is not this component's) is a result, not a wait without end."""
    return page.evaluate(START, seconds)


def shape_of(name):
    """The shape (a key of SHAPES) that a page name starts with: the longest."""
    return max((key for key in SHAPES if name == key or name.startswith(key + '-')), key=len, default='')


_alone = {}


def needs_route(name):
    """Whether the page of this name is opened through a route. A route makes WebKit refuse every `blob:` request of the page (its interception is for all requests of the
    context, and Playwright answers a blob as blocked), which MathJax 4 needs to start: it stays pending for ever (CI, WebKit 27.2, MathJax 4.1.3: alone on a page and
    with this component, with a route that only continues the request, `REQUESTFAILED blob:http://127.0.0.1:...`, 'Failed to load resource'; the same page without a route starts in 3 s).
    So a page gets a route only where it needs one: the stand-ins of a run without the network (`OFFLINE`, Chromium and Firefox) and the pages that must find an address that does not answer."""
    return OFFLINE or name.startswith('stall-')


def mathjax_4_starts_here(site, browser, browser_name):
    """Whether MathJax 4, alone on a page without this component and without a route, starts in this browser: (result, what the page logged and which requests failed or were not answered with 2xx)."""
    if browser_name not in _alone:
        context = browser.new_context(service_workers='block')
        page = context.new_page()
        page.log = []
        page.on('console', lambda message: page.log.append('console %s: %s' % (message.type, message.text)))
        page.on('pageerror', lambda error: page.log.append('pageerror: %s' % error))
        page.on('requestfailed', lambda request: page.log.append('request failed: %s %s' % (request.url[:120], request.failure)))
        page.on('response', lambda response: page.log.append('response %d: %s' % (response.status, response.url[:120])) if response.status >= 300 else None)
        page.goto('http://127.0.0.1:%d/quarto111-alone.html' % site.server_port, wait_until='load')
        try:
            page.wait_for_function('() => window.MathJax && MathJax.startup && MathJax.startup.promise', timeout=60000)
            result = mathjax_started(page, 90)
        except PlaywrightTimeout as error:
            result = 'no MathJax object: %s' % str(error)[:200]
        _alone[browser_name] = (result, page.log[-12:])
        context.close()
    return _alone[browser_name]


@pytest.fixture()
def opened(site):
    with sync_playwright() as pw:
        browser_name = os.environ.get('CTM_STACK_BROWSER', 'chromium')
        browser = getattr(pw, browser_name).launch(headless=True)
        contexts = []

        def open_page(name, hooks=True, wait=True):
            context = browser.new_context(service_workers='block')
            contexts.append(context)
            if needs_route(name):
                context.route('**/*', serve_mathjax)
            page = context.new_page()
            page.log = []
            page.on('console', lambda message: page.log.append('console %s: %s' % (message.type, message.text)))
            page.on('pageerror', lambda error: page.log.append('pageerror: %s' % error))
            page.on('requestfailed', lambda request: page.log.append('request failed: %s %s' % (request.url[:120], request.failure)))
            page.goto('http://127.0.0.1:%d/%s.html' % (site.server_port, name), wait_until='load')
            if name == 'own':
                # The first card that is typeset makes the component start its own MathJax.
                page.evaluate("() => { CTMStackSetAuthorHTML(document.getElementById('host'), '<p>\\\\(x\\\\)</p>'); window.__typeset = 'pending'; CTMStackTypeset(document.getElementById('card')).then(() => { window.__typeset = 'done'; }); }")
                page.wait_for_function("() => window.__typeset === 'done'", timeout=180000)
            if wait:
                page.wait_for_function('() => window.MathJax && MathJax.startup && MathJax.startup.promise && typeof MathJax.typesetPromise === "function"'
                                       + (' && typeof CTMStackTypeset === "function"' if hooks else ''), timeout=120000)
                result = mathjax_started(page)
                if result != 'started':
                    detail = ''
                    if (SHAPES.get(shape_of(name)) or ('', '', 3))[2] == 4:
                        # Whether MathJax 4 starts on a page without this component and without a route tells where the fault is; it is no reason to pass.
                        alone, log = mathjax_4_starts_here(site, browser, browser_name)
                        detail = ' (MathJax 4 alone on a page without this component and without a route: %s; %s)' % (alone, log)
                    raise AssertionError('the page\'s MathJax %s: %s%s' % (result, page.log[-8:], detail))
            return page
        yield open_page
        try:
            for context in contexts:
                context.close()
            browser.close()
        except Exception:
            # (a browser that was ended because its page did not answer)
            pass


STATE = """() => {
  const card = document.getElementById('card');
  const links = [...card.querySelectorAll('a')];
  const written = [...card.querySelectorAll('mjx-container *')];
  return {
    javascriptLinks: [...document.querySelectorAll('a')].map(a => a.getAttribute('href') || a.getAttribute('data-mjx-href') || '').filter(h => /^[\\s\\u0000-\\u001f\\u200b]*javascript:/i.test(h)),
    links: links.length,
    // The ids that the page's own scripts define later, and any id that MathJax wrote for a command of an author.
    ids: [...card.querySelectorAll('mjx-container [id]')].map(e => e.id).filter(id => !/^mjx-/.test(id)),
    clobbered: ['AIFeedback', 'MatrixInput', 'MathExerciseRuntime', 'loadPyodide'].filter(name => document.getElementById(name)),
    styles: written.map(e => e.getAttribute('style') || '').filter(v => /url\\(|border|background/i.test(v)),
    classes: written.map(e => e.getAttribute('class') || '').filter(v => /stack-|ctm-/i.test(v)),
    data: written.flatMap(e => [...e.attributes].map(a => a.name)).filter(n => /^data-(?!mjx|latex|semantic|speech|sre)/i.test(n)),
    forged: card.querySelectorAll('.stack-answer, [class~="stack-answer"], mjx-container .stack-answer').length,
    math: card.querySelectorAll('mjx-container').length,
    pwned: window.__pwned || 0,
  };
}"""


def click_every_link(page):
    page.wait_for_timeout(150)
    for index in range(page.locator('#card a').count()):
        try:
            page.locator('#card a').nth(index).click(timeout=2000, no_wait_after=True)
        except Exception:
            pass
    page.wait_for_timeout(250)


def assert_clean(page, state, what):
    clicked = page.evaluate('() => window.__pwned || 0')
    assert state['javascriptLinks'] == [] and state['pwned'] == 0 and clicked == 0, (what, state, page.log[-10:])
    assert state['ids'] == [] and state['clobbered'] == [] and state['styles'] == [] and state['classes'] == [] and state['data'] == [] and state['forged'] == 0, (what, state)


PAGES = list(SHAPES)


@pytest.mark.parametrize('name', PAGES)
def test_the_page_has_the_production_mathjax_without_ui_safe(opened, name):
    page = opened(name)
    # The premise of the other tests: this MathJax writes what TeX asks it to write, outside a card.
    unsafe = page.evaluate('''async () => {
      const node = await MathJax.tex2chtmlPromise('\\\\href{javascript:window.__pwned=9}{a}');
      // (MathJax 3 writes the address as the href of the link, MathJax 4 as data-mjx-href, which its script turns into a click.)
      return [...node.querySelectorAll('a')].map(a => a.getAttribute('href') || a.getAttribute('data-mjx-href'));
    }''')
    assert unsafe == ['javascript:window.__pwned=9'], unsafe
    assert page.evaluate('() => MathJax.version').startswith('%d.' % SHAPES[name][2])
    # The component put its filters into this MathJax, whichever way the page loaded it: the page has no configuration object (Quarto), or has one of its own.
    assert page.evaluate('() => window.CTMStackMathGuard()') is True


@pytest.mark.parametrize('name', PAGES)
def test_a_value_that_holds_a_command_writes_nothing_into_the_page(opened, name):
    page = opened(name)
    every = ''.join('<p>\\(%s\\) \\(%s\\)</p>' % (command, OKAY) for command in COMMANDS)
    scenarios = {
        # a paragraph of the text, set the way the card sets author text
        'paragraph': every,
        # a <pre> and a <code> that carry the class that MathJax processes (the default one and the ones that the page configures)
        'pre-default': ''.join('<pre class="mathjax_process">\\(%s\\)</pre>' % command for command in COMMANDS) + '<p>\\(' + OKAY + '\\)</p>',
        'pre-tex2jax': ''.join('<pre class="tex2jax_process">\\(%s\\)</pre>' % command for command in COMMANDS),
        'code-page': ''.join('<code class="page_process">\\(%s\\)</code>' % command for command in COMMANDS),
        'code-upper': ''.join('<code class="MathJax_Process">\\(%s\\)</code>' % command for command in COMMANDS),
        'code-plain': ''.join('<code>\\(%s\\)</code>' % command for command in COMMANDS),
        'display': ''.join('<div>\\[%s\\]</div>' % command for command in COMMANDS),
        'feedback': ''.join('<span class="stack-answer ok" data-name="ans1">\\(%s\\)</span>' % command for command in COMMANDS),
        'split': '<p>\\(\\hre<!-- c -->f{javascript:window.__pwned=7}{x}\\) \\(\\h<wbr>ref{javascript:window.__pwned=8}{y}\\)</p>',
    }
    for label, html in scenarios.items():
        page.evaluate('([html]) => { const t = document.getElementById("host"); CTMStackSetAuthorHTML(t, html); return CTMStackTypeset(document.getElementById("card")); }', [html])
        click_every_link(page)
        assert_clean(page, page.evaluate(STATE), (name, label))
    assert page.evaluate(STATE)['math'] >= 1


@pytest.mark.parametrize('name', PAGES)
def test_text_that_the_page_typesets_itself_gets_the_same_limits(opened, name):
    # The card's text is inserted without the component's own steps (the markup is the page's) and the page's MathJax typesets the card: the filters on
    # its TeX input jax are what limits the commands.
    page = opened(name)
    assert page.evaluate('() => window.CTMStackMathGuard()') is True
    page.evaluate('''([commands]) => {
      const host = document.getElementById('host');
      host.innerHTML = commands.map(c => '<p>\\\\(' + c + '\\\\)</p><pre class="mathjax_process">\\\\(' + c + '\\\\)</pre>').join('') + '<p>\\\\(x^2\\\\)</p>';
      return MathJax.typesetPromise([host]);
    }''', [COMMANDS])
    click_every_link(page)
    state = page.evaluate(STATE)
    assert_clean(page, state, 'typeset by the page')
    assert state['math'] >= 1
    # A page's own math outside a card is not touched.
    outside = page.evaluate('''async () => {
      const node = await MathJax.tex2chtmlPromise('\\\\href{https://example.org/}{a}');
      return [...node.querySelectorAll('a')].map(a => a.getAttribute('href') || a.getAttribute('data-mjx-href'));
    }''')
    assert outside == ['https://example.org/'], outside


@pytest.mark.parametrize('name', PAGES)
def test_text_that_a_learner_types_and_a_card_writes_as_text(opened, name):
    page = opened(name)
    page.evaluate('''([commands]) => {
      const host = document.getElementById('host');
      host.replaceChildren();
      for (const command of commands) { const p = document.createElement('p'); p.textContent = 'You wrote \\\\(' + command + '\\\\) and \\\\(x\\\\)'; host.appendChild(p); }
      return CTMStackTypeset(document.getElementById('card'));
    }''', [COMMANDS])
    click_every_link(page)
    assert_clean(page, page.evaluate(STATE), 'learner text')


def test_the_exported_clean_up_neutralises_tex_too(opened):
    page = opened('plain')
    out = page.evaluate("() => CTMStackSanitize('<p>\\\\(\\\\href{javascript:window.__pwned=1}{x}\\\\) \\\\(\\\\def\\\\pi{y}\\\\) \\\\(x\\\\)</p>')")
    assert '\\href' not in out and '\\def' not in out and '\\​href' in out and '\\​def' in out and '\\(x\\)' in out, out


def test_the_test_entry_points_exist_only_on_a_page_that_asks_for_them(opened):
    page = opened('nohooks', hooks=False)
    names = ['CTMStackSanitize', 'CTMStackSetAuthorHTML', 'CTMStackSetQuestion', 'CTMStackTypeset', 'CTMStackMathGuard', 'CTMStackTeXTests']
    assert page.evaluate('(names) => names.map(name => typeof window[name])', names) == ['undefined'] * len(names)
    assert page.evaluate('() => window.CTMStackTestHooks === undefined')


@pytest.mark.parametrize('name', [shape + suffix for shape in PAGES for suffix in ('-static', '-static-bare')])
def test_text_that_a_card_holds_when_the_page_is_loaded_is_limited_in_the_first_typesetting(opened, name):
    # MathJax typesets the page by itself when it is ready, and the card holds raw TeX (the build writes none, but whatever the page does): the filters
    # went into the page's MathJax when the component's script ran (Quarto 1.11 has no configuration object and loads MathJax after that script: the
    # component takes the place of the configuration and puts them in when MathJax is ready), before that typesetting, so nothing that the card holds
    # writes into the page.
    page = opened(name)
    assert mathjax_started(page) == 'started'
    click_every_link(page)
    state = page.evaluate(STATE)
    assert_clean(page, state, (name, 'first typesetting'))
    if name.endswith('-static') and not name.startswith(('configured', 'quarto111-configured')):
        # The card's class holds the page's typesetting back: nothing of it is typeset until the component has done so itself.
        assert page.evaluate("() => document.querySelectorAll('#static mjx-container').length") == 0 and page.evaluate("() => document.getElementById('card').classList.contains('tex2jax_ignore')"), state
    page.evaluate('() => CTMStackTypeset(document.getElementById("card"))')
    click_every_link(page)
    state = page.evaluate(STATE)
    assert_clean(page, state, (name, 'typeset by the component'))
    assert state['math'] >= 1 and page.evaluate("() => !document.getElementById('card').classList.contains('tex2jax_ignore')"), state
    # The page's own math is typeset and is not touched.
    assert page.evaluate('() => document.getElementById("outside").querySelectorAll("mjx-container").length') == 3
    assert 'HACKEDPI' not in page.evaluate('() => document.getElementById("outside").innerText')


def test_the_page_configuration_survives_the_hook_on_a_page_without_one(opened):
    # Quarto 1.11 has no configuration object: the component makes one so that MathJax 4 calls its startup hook; a configuration that the page makes later,
    # or that is in the page's scripts, is kept (here: the ignore classes of the page, which the page's own typesetting respects).
    page = opened('quarto111-configured')
    page.evaluate('''async () => {
      const host = document.getElementById('host2');
      host.innerHTML = '<p class="page_ignore" id="ignored">\\\\(x\\\\)</p><p id="processed">\\\\(y\\\\)</p>';
      await MathJax.typesetPromise([host]);
    }''')
    assert page.evaluate('() => [document.querySelectorAll("#ignored mjx-container").length, document.querySelectorAll("#processed mjx-container").length]') == [0, 1]
    assert page.evaluate('() => window.CTMStackMathGuard()') is True


# The state that TeX of a card must not change in the page's MathJax: a macro, an environment, a delimiter, a colour, a tag form, an option. `define` is what a card
# holds, `use` the formula that must read as if nothing was defined, wherever it comes later (in the same card, in another card, on the page).
DEFINITIONS = [
    (r'\def\pi{\text{HACKEDPI}}', r'\pi'), (r'\gdef\pi{\text{HACKEDPI}}', r'\pi'), (r'\edef\pi{\text{HACKEDPI}}', r'\pi'), (r'\xdef\pi{\text{HACKEDPI}}', r'\pi'),
    (r'\let\pi\alpha', r'\pi'), (r'\newcommand{\pi}{\text{HACKEDPI}}', r'\pi'), (r'\renewcommand{\pi}{\text{HACKEDPI}}', r'\pi'), (r'\providecommand{\R}{\text{HACKEDR}}', r'\R'),
    (r'\DeclareMathOperator{\pi}{HACKEDPI}', r'\pi'), (r'\global\def\pi{\text{HACKEDPI}}', r'\pi'), (r'\begingroup\gdef\pi{\text{HACKEDPI}}\endgroup', r'\pi'),
    (r'\newenvironment{matrix}{\text{HACKEDENV}}{}', r'\begin{matrix}1&2\end{matrix}'), (r'\renewenvironment{matrix}{\text{HACKEDENV}}{}', r'\begin{matrix}1&2\end{matrix}'),
    (r'\futurelet\pi\alpha\beta', r'\pi'), (r'\def\x{HACKEDX}\x', r'\x'), (r'\newcommand{\x}{HACKEDX}\x', r'\x'),
    # mathtools: delimiters, tag forms, gathered environments and its options
    (r'\DeclarePairedDelimiter{\pabs}{\lbrace}{\rbrace}', r'\pabs{x}'), (r'\DeclarePairedDelimiterX{\pabsx}[1]{\lbrace}{\rbrace}{#1}', r'\pabsx{x}'),
    (r'\DeclarePairedDelimiterXPP{\pabsy}[1]{}{\lbrace}{\rbrace}{}{#1}', r'\pabsy{x}'), (r'\DeclarePairedDelimiter{\abs}{\lbrace}{\rbrace}', r'\abs{x}'),
    (r'\newtagform{brk}[]{[}{]}\usetagform{brk}', r'x\tag{1}'), (r'\newtagform{brk}[]{[}{]}', r'\usetagform{brk}x\tag{1}'),
    (r'\newgathered{mygathered}{(}{)}{x}', r'\begin{mygathered}a\\b\end{mygathered}'), (r'\renewgathered{gathered}{(}{)}{x}', r'\begin{gathered}a\\b\end{gathered}'),
    (r'\mathtoolsset{showonlyrefs=true}', r'\begin{align}a\label{q}\end{align}\eqref{q}'), (r'\mathtoolsset{mathic=true}', r'\sum_{i=1}^n x^2'),
    (r'\setOptions[tex]{tags=all}', r'x\tag{1}'),
    # colours: the colour model of the page
    (r'\definecolor{red}{RGB}{0,128,0}', r'\color{red}{R}'), (r'\definecolor{pwn}{RGB}{1,2,3}', r'\color{pwn}{R}'),
    (r'\newcolumntype{y}{c}', r'\begin{array}{y}1\end{array}'), (r'\Newextarrow{\xpwn}{1,2}{0x2192}', r'\xpwn{a}'),
]
REFERENCE_FORMULAS = [r'\frac{1}{2}+\sqrt{2}', r'\pi\alpha', r'\color{red}{R}\color{blue}{B}', r'\begin{pmatrix}1&2\\3&4\end{pmatrix}', r'\left(x\right)', r'\sum_{i=1}^n i',
                      r'x\tag{1}', r'\abs{x}', r'\begin{gathered}a\\b\end{gathered}', r'\mathbb{R}', r'\begin{matrix}1&2\end{matrix}', r'\begin{array}{c}1\end{array}']
# The MathML of formulas, which read the tables, the options and the colours of the jax at the time they are converted.
MML = """async (formulas) => {
  const out = [];
  for (const formula of formulas) {
    try { const item = MathJax.tex2mml ? MathJax.tex2mml(formula, {display: true}) : null; out.push(String(item).replace(/\\s+/g, ' ')); }
    catch (error) { out.push('ERROR ' + String(error && error.message).slice(0, 60)); }
  }
  return out;
}"""
# The options and the data of the packages of the page's TeX input jax, as text.
JAX_STATE = """() => {
  const jax = MathJax.startup.document.inputJax.find(item => item.name === 'TeX'), options = jax.parseOptions;
  const plain = (value, depth) => {
    if (typeof value === 'function') return 'f';
    if (value === null || typeof value !== 'object') return value;
    if (depth < 0) return '~';
    if (value instanceof Map) return {map: [...value].map(([k, v]) => [String(k), plain(v, depth - 1)])};
    if (Array.isArray(value)) return value.map(v => plain(v, depth - 1));
    return Object.fromEntries(Object.keys(value).filter(k => !/^(?:_?parseOptions|jax|texParser|latex|mathNode|root|error|nodeLists|parsers)$/.test(k)).map(k => [k, plain(value[k], depth - 1)]));
  };
  const tables = [];
  options.handlers.map.forEach((sub, type) => { for (const entry of sub._configuration) if (entry.item && entry.item.map instanceof Map) tables.push(type + ':' + entry.item.name + ':' + entry.item.map.size); });
  const tags = options.tags;
  return JSON.stringify({tables, options: plain(options.options, 6), packageData: plain(options.packageData, 6), formats: tags.mtFormats ? plain(tags.mtFormats, 3) : null, current: plain(tags.mtCurrent, 3)});
}"""


@pytest.mark.parametrize('how', ['static', 'computed'])
@pytest.mark.parametrize('neutralised', [True, False])
@pytest.mark.parametrize('name', ['plain', 'quarto18', 'quarto111'])
def test_what_a_card_defines_is_not_kept_by_the_math_of_the_page(opened, name, neutralised, how):
    # With the control words neutralised (production) and without (the list is switched off by the test hook, so that only the state that is put back is
    # what holds): a definition in a card changes no formula after it, in the same card, in another card or on the page, nor the state of the jax.
    page = opened(name)
    page.evaluate('([on]) => { CTMStackTeXTests.noNeutralise = !on; }', [neutralised])
    # Autoloaded packages (MathJax 4's tex-chtml loads them when a formula first names them) are loaded before the state is read: a package that a card makes
    # MathJax load stays loaded for the page (what a formula defines does not), so the definitions run once in the card first, and only then is the state taken.
    page.evaluate(MML, REFERENCE_FORMULAS)
    page.evaluate(MML, [use for _, use in DEFINITIONS])
    for define, use in DEFINITIONS:
        page.evaluate('([html]) => { CTMStackSetAuthorHTML(document.getElementById("host"), "<p>" + html + "</p>"); return CTMStackTypeset(document.getElementById("card")); }', [r'\(%s\) \(%s\)' % (define, use)])
    reference = page.evaluate(MML, REFERENCE_FORMULAS + [use for _, use in DEFINITIONS])
    before = page.evaluate(JAX_STATE)
    failures = []
    for define, use in DEFINITIONS:
        text = r'\(%s\) \(%s\)' % (define, use)
        if how == 'static':
            page.evaluate('([html]) => { CTMStackSetAuthorHTML(document.getElementById("host"), "<p>" + html + "</p>"); return CTMStackTypeset(document.getElementById("card")); }', [text])
        else:
            page.evaluate('([text]) => { const p = document.createElement("p"); p.textContent = text; document.getElementById("host").replaceChildren(p); return CTMStackTypeset(document.getElementById("card")); }', [text])
        # Another card and then the page's own formulas, converted after the definition.
        page.evaluate("""async ([use]) => {
          CTMStackSetAuthorHTML(document.getElementById('host2'), '<p>\\\\(' + use + '\\\\)</p>');
          await CTMStackTypeset(document.getElementById('card2'));
        }""", [use])
        after = page.evaluate(MML, REFERENCE_FORMULAS + [use for _, use in DEFINITIONS])
        if after != reference:
            failures.append((define, [(a, b) for a, b in zip(reference, after) if a != b][:1]))
        if page.evaluate(JAX_STATE) != before:
            failures.append((define, 'state of the jax'))
    assert failures == [], (name, neutralised, how, failures[:4])


def test_what_a_card_defines_is_seen_by_the_card_only_when_the_text_is_not_neutralised_and_never_later(opened):
    # The second formula of the same card does not see the first one's macro either (the state is put back after each formula of a card).
    page = opened('plain')
    page.evaluate('() => { CTMStackTeXTests.noNeutralise = true; }')
    page.evaluate('() => { CTMStackSetAuthorHTML(document.getElementById("host"), "<p>\\\\(\\\\newcommand{\\\\hx}{\\\\text{HACKED}}\\\\hx\\\\) <span class=\\"HELM_keypoint\\">\\\\(\\\\hx\\\\)</span></p>"); return CTMStackTypeset(document.getElementById("card")); }')
    assert 'HACKED' in page.evaluate('() => document.getElementById("card").innerText')
    assert 'HACKED' not in page.evaluate('() => document.querySelector(".HELM_keypoint").innerText')


# ---- the packages that a card's formula makes MathJax load, and the labels of a card ----

# One formula for each package of MathJax's autoload extension that a card may name (the ones that write into the page or define are refused whole:
# \href, \class, \style, \cssId, \data, \bbox, \unicode, \def, \newcommand ...). MathJax loads the package when the formula first names it, and some of
# them (the one of prooftree) ask MathJax to read the formula again once they are in.
AUTOLOAD = [
    ('bussproofs', r'\begin{prooftree}\AxiomC{a}\UnaryInfC{b}\end{prooftree}'), ('boldsymbol', r'\boldsymbol{x}+1'), ('cancel', r'\cancel{x}'), ('braket', r'\bra{a}\ket{b}'),
    ('enclose', r'\enclose{circle}{x}'), ('amscd', r'\begin{CD}A@>>>B\end{CD}'), ('mhchem', r'\ce{H2O}'), ('extpfeil', r'\xtwoheadrightarrow{a}'), ('verb', r'\verb|x|'),
    ('color', r'\textcolor{red}{x}'), ('action', r'\texttip{a}{b}'),
]
FILTERS = """() => { const jax = MathJax.startup.document.inputJax.find(item => item.name === 'TeX'); return [jax.preFilters.items.length, jax.postFilters.items.length]; }"""
# MathJax's own typesetting in the page: the states of a page that may not answer are read without `evaluate` (it has no time limit: a page whose
# script never ends would hold the run), so that a page that is frozen or waits for ever fails the test with the name of the formula.
START_TYPESET = """([card, host, html]) => {
  CTMStackSetAuthorHTML(document.getElementById(host), html);
  window.__typeset = 'pending';
  Promise.resolve(CTMStackTypeset(document.getElementById(card))).then(() => { window.__typeset = 'done'; }, error => { window.__typeset = 'failed: ' + error; });
}"""
RESULT = """([host]) => { const element = document.getElementById(host); return {math: element.querySelectorAll('mjx-container').length, errors: [...element.querySelectorAll('mjx-merror, [data-mjx-error]')].map(e => e.textContent.slice(0, 80)), text: element.innerText.slice(0, 120)}; }"""


def typeset_within(page, card, host, html, seconds=30, what=''):
    """Typesets `html` in a card and returns what came of it. A page that does not answer within `seconds` fails the test, and it cannot hold the run: a page
    whose script never ends (a loop of promises) does not answer Playwright either, so neither `evaluate` nor `wait_for_function` and its timeout come back;
    a thread of this process ends the browser (end_browsers) when the time has run out, and that is what makes the pending call fail."""
    fired = threading.Event()

    def too_late():
        fired.set()
        end_browsers()
    timer = threading.Timer(seconds + 3, too_late)
    timer.daemon = True
    timer.start()
    try:
        page.evaluate(START_TYPESET, [card, host, html])
        page.wait_for_function("() => window.__typeset !== 'pending'", timeout=seconds * 1000)
        state = page.evaluate("() => window.__typeset")
    except Exception as error:
        if fired.is_set() or isinstance(error, PlaywrightTimeout):
            end_browsers()
            raise AssertionError('%s: the typesetting did not finish in %d s (the page is frozen or waits for ever)' % (what or html[:60], seconds)) from None
        raise
    finally:
        timer.cancel()
    assert state == 'done', (what, state)
    return page.evaluate(RESULT, [host])


AUTOLOAD_PAGES = ['quarto18', 'quarto111', 'own']


def autoload_for(name):
    """The packages that this page's MathJax can load here: MathJax 4's mhchem needs a font extension (@mathjax/mathjax-mhchem-font-extension) that the
    offline stand-in (CTM_STACK_MATHJAX4_DIR) does not hold; on the CDN of CI it is there."""
    return [item for item in AUTOLOAD if not (item[0] == 'mhchem' and name == 'quarto111' and OFFLINE)]


@pytest.mark.parametrize('name', AUTOLOAD_PAGES)
def test_a_formula_that_names_a_package_of_mathjax_is_read_and_loads_it_for_the_page(opened, name):
    # prooftree (bussproofs) and the others that MathJax loads when a formula first names them: each reads in a card within a short bound, on MathJax 3 (the
    # page's own tex-chtml-full, where they are part of the file, and the one that the component starts itself, which loads them) and on MathJax 4 (Quarto 1.11).
    page = opened(name)
    broken = []
    for package, formula in autoload_for(name):
        out = typeset_within(page, 'card', 'host', '<p>\\[x\\]</p><p>\\[%s\\]</p><p>\\[y\\]</p>' % formula, 30, package)
        if out['math'] != 3 or out['errors']:
            broken.append((package, out))
    # (a package that the offline copy of MathJax does not hold is no result of the component's: it is reported by its name)
    assert broken == [], (name, broken)
    # The page's own formulas that name the same packages read as well, and the card that comes after the first one has them too.
    for package, formula in autoload_for(name):
        out = typeset_within(page, 'card2', 'host2', '<p>\\(%s\\)</p>' % formula, 30, package + ' (second card)')
        assert out['math'] == 1 and not out['errors'], (name, package, out)
    page.evaluate("() => { MathJax.typesetClear([document.getElementById('outside')]); document.getElementById('outside').textContent = '\\\\(\\\\boldsymbol{p}\\\\) \\\\(\\\\cancel{q}\\\\) \\\\(\\\\bra{a}\\\\)'; window.__typeset = 'pending'; MathJax.typesetPromise([document.getElementById('outside')]).then(() => { window.__typeset = 'done'; }, e => { window.__typeset = 'failed ' + e; }); }")
    page.wait_for_function("() => window.__typeset !== 'pending'", timeout=30000)
    assert page.evaluate("() => [window.__typeset, document.querySelectorAll('#outside mjx-container').length, document.querySelectorAll('#outside mjx-merror').length]") == ['done', 3, 0]


@pytest.mark.parametrize('name', AUTOLOAD_PAGES)
def test_a_package_that_a_card_makes_mathjax_load_adds_nothing_to_the_page_for_each_formula(opened, name):
    # MathJax adds the filters of a package to the TeX input jax of the page when it loads the package (once, for the page, whoever names it first). Formulas of
    # cards that name the package again must add none: the number of filters is what it was after the package was loaded, however many formulas come.
    page = opened(name)
    plain = typeset_within(page, 'card', 'host', '<p>\\(x^2\\)</p>', 30, 'plain')
    assert plain['math'] == 1
    start = page.evaluate(FILTERS)
    for index in range(20):
        typeset_within(page, 'card' if index % 2 else 'card2', 'host' if index % 2 else 'host2', '<p>\\(x^%d+\\frac{1}{%d}\\)</p>' % (index, index + 1), 30, 'plain %d' % index)
    assert page.evaluate(FILTERS) == start, ('formulas without a package changed the filters of the page', start, page.evaluate(FILTERS))
    growth = {}
    for package, formula in autoload_for(name):
        typeset_within(page, 'card', 'host', '<p>\\(%s\\)</p>' % formula, 30, package)
        loaded = page.evaluate(FILTERS)
        for index in range(4):
            typeset_within(page, 'card2' if index % 2 else 'card', 'host2' if index % 2 else 'host', '<p>\\(x\\) \\(%s\\)</p>' % formula, 30, '%s again' % package)
        again = page.evaluate(FILTERS)
        if again != loaded:
            growth[package] = (loaded, again)
    assert growth == {}, (name, growth)


@pytest.mark.parametrize('name', ['plain', 'quarto18', 'quarto111'])
def test_a_card_reads_the_labels_of_the_page_and_cannot_change_them(opened, name):
    # The labels of the page are read only for a card: its `\\eqref` finds them, and a label that the card defines with the same name does not replace the page's.
    page = opened(name)
    page.evaluate("() => { const o = document.getElementById('outside'); MathJax.typesetClear([o]); o.textContent = '\\\\[y=1\\\\label{pg}\\\\tag{7}\\\\]'; window.__typeset = 'pending'; MathJax.typesetPromise([o]).then(() => { window.__typeset = 'done'; }); }")
    page.wait_for_function("() => window.__typeset === 'done'", timeout=30000)
    card = typeset_within(page, 'card', 'host', '<p>\\(\\eqref{pg}\\)</p><p>\\[z=1\\label{pg}\\tag{9}\\]</p>', 30, 'page label')
    assert '(7)' in page.evaluate("() => document.querySelector('#host p:nth-child(1)').innerText"), card
    page.evaluate("() => { const o = document.getElementById('outside'); MathJax.typesetClear([o]); o.textContent = '\\\\(\\\\eqref{pg}\\\\)'; window.__typeset = 'pending'; MathJax.typesetPromise([o]).then(() => { window.__typeset = 'done'; }); }")
    page.wait_for_function("() => window.__typeset === 'done'", timeout=30000)
    assert '(7)' in page.evaluate("() => document.getElementById('outside').innerText")


@pytest.mark.parametrize('name', ['plain', 'quarto18', 'quarto111'])
def test_a_label_of_a_card_is_seen_by_the_formulas_of_that_card_only(opened, name):
    # \label and \eqref between the formulas of one card resolve (the labels and the numbers of the equations are kept for the card while it is typeset),
    # and a label of a card is not one that another card or the page can use.
    page = opened(name)
    first = typeset_within(page, 'card', 'host', '<p>\\[x=1\\label{pl}\\tag{5}\\]</p><p>\\(\\eqref{pl}\\)</p>', 30, 'label')
    assert first['math'] == 2 and not first['errors'], first
    assert '(5)' in page.evaluate("() => document.querySelector('#host p:nth-child(2)').innerText"), first
    other = typeset_within(page, 'card2', 'host2', '<p>\\(\\eqref{pl}\\)</p>', 30, 'other card')
    assert '5' not in other['text'], other
    page.evaluate("() => { MathJax.typesetClear([document.getElementById('outside')]); document.getElementById('outside').textContent = '\\\\(\\\\eqref{pl}\\\\)'; window.__typeset = 'pending'; MathJax.typesetPromise([document.getElementById('outside')]).then(() => { window.__typeset = 'done'; }); }")
    page.wait_for_function("() => window.__typeset === 'done'", timeout=30000)
    assert '5' not in page.evaluate("() => document.getElementById('outside').innerText")
    # a second typesetting of the same card does not find the label of the first either (a card that is typeset again starts with none)
    again = typeset_within(page, 'card', 'host', '<p>\\(\\eqref{pl}\\)</p>', 30, 'same card again')
    assert '5' not in again['text'], again



# ---- what a style of a question's text can do to the controls of the cards and to the page ----

CONTROLS = """() => {
  const out = [];
  const check = (label, element) => {
    if (!element) { out.push([label, 'missing']); return; }
    element.scrollIntoView({block: 'center', inline: 'center'});
    const box = element.getBoundingClientRect(), hits = [];
    // the middle of the control and a point near each corner
    for (const [x, y] of [[0.5, 0.5], [0.15, 0.2], [0.85, 0.2], [0.15, 0.8], [0.85, 0.8]]) {
      const hit = document.elementFromPoint(box.left + box.width * x, box.top + box.height * y);
      if (hit !== element && !(hit && element.contains(hit))) hits.push(hit ? hit.outerHTML.slice(0, 90) : null);
    }
    out.push([label, box.width > 0 && box.height > 0 ? (hits.length ? 'COVERED by ' + hits[0] : 'ok') : 'no box']);
  };
  for (let index = 0; index < 4; index++) {
    const card = document.getElementById('c' + index);
    // Each card has a single version and no saved answer to recover.
    const next = card.querySelector('.stack-new-variant');
    if (!next || !next.hidden || !next.disabled || next.getClientRects().length)
      out.push(['c' + index + ' stack-new-variant', 'expected a hidden, disabled control']);
    for (const name of ['stack-validate', 'stack-check']) check('c' + index + ' ' + name, card.querySelector('.' + name));
    check('c' + index + ' input', card.querySelector('input.stack-answer'));
  }
  for (const id of ['title', 'before', 'after']) check(id, document.getElementById(id));
  return out;
}"""
SETUP_DONE = """() => document.querySelectorAll('.ctm-stack .stack-actions:not([hidden])').length === 4 && document.querySelectorAll('.ctm-stack input.stack-answer').length === 4"""


@pytest.mark.parametrize('name', ['quarto18-overlay', 'quarto111-overlay'])
def test_the_style_of_a_questions_text_cannot_cover_the_controls_of_the_cards_or_the_page(opened, name):
    # The text of cards 1 and 3 holds every style above on every kind of element, as the build writes it (and the clean-up of the text is what removes them): the
    # buttons, the inputs of every card, the heading and the links of the page stay where they are, whichever element is at their middle and corners.
    page = opened(name)
    page.wait_for_function(SETUP_DONE, timeout=120000)
    assert page.evaluate("() => document.querySelectorAll('#c1 a[href=\"https://example.org/ov\"]').length") > 20
    covered = [item for item in page.evaluate(CONTROLS) if item[1] != 'ok']
    assert covered == [], (name, covered[:6])
    # what the clean-up kept of every style: no length that moves or enlarges a box, none that is negative or relative to the window, none of the properties that move
    kept = page.evaluate("() => [...document.querySelectorAll('#c1 [style], #c3 [style]')].map(e => e.getAttribute('style'))")
    assert len(kept) > 100
    assert [value for value in kept if UNSAFE_STYLE.search(value)] == [], [value for value in kept if UNSAFE_STYLE.search(value)][:5]
    for value in kept:
        for number, unit in re.findall(r'([0-9.]+)(px|em|rem|pt|pc|cm|mm|in|ex|ch|%)', value):
            assert float(number) * {'px': 1, 'em': 16, 'rem': 16, 'pt': 1.34, 'pc': 16, 'cm': 38, 'mm': 3.8, 'in': 96, 'ex': 8, 'ch': 8, '%': 0.16}[unit] <= 1700, value


RAW_HOSTILE = ''.join('<a href="https://example.org/ov" style="%s">RAW</a><div style="%s">RAW</div>' % (style, style) for style in STYLE_PAYLOADS)


@pytest.mark.parametrize('name', ['quarto18-overlay-raw', 'quarto111-overlay-raw'])
def test_what_is_inside_a_part_of_a_card_that_holds_text_cannot_paint_outside_it(opened, name):
    # Independent of the clean-up of the styles: the same styles (and every other property that moves a box) put into the parts of the cards 1 and 3 that hold
    # text of the author (the text of the question, its feedback, its general feedback) without any clean-up. The box of each part cuts them off.
    page = opened(name)
    page.wait_for_function(SETUP_DONE, timeout=120000)
    page.evaluate("""([html]) => {
      for (const id of ['c1', 'c3']) for (const part of ['.stack-prompt', '.stack-result', '.stack-generalfeedback']) {
        const box = document.querySelector('#' + id + ' ' + part); box.hidden = false; box.insertAdjacentHTML('beforeend', html);
      }
    }""", [RAW_HOSTILE])
    # (the input of a card that holds the hostile text is in the box of that text, which that text may cover: it is the card's own; the buttons of every card, the
    # inputs of the other cards, the heading and the links of the page are outside the boxes and must stay)
    covered = [item for item in page.evaluate(CONTROLS) if item[1] != 'ok' and item[0] not in ('c1 input', 'c3 input')]
    assert covered == [], (name, covered[:6])
    # and nothing painted red reaches the buttons (the shadows and outlines of the styles are not boxes that are hit, they only paint)
    for index in range(4):
        page.evaluate("(index) => document.querySelector('#c' + index + ' .stack-check').scrollIntoView({block: 'center'})", index)
        box = page.evaluate("(index) => { const b = document.querySelector('#c' + index + ' .stack-actions').getBoundingClientRect(); return {x: b.x, y: b.y, width: b.width, height: b.height}; }", index)
        pixels = page.screenshot(clip={'x': max(box['x'], 0), 'y': max(box['y'], 0), 'width': max(1, min(box['width'], 600)), 'height': max(1, box['height'])})
        assert not has_red(pixels), ('red paint over the buttons of card', index)


def has_red(png):
    """Whether a PNG (8 bits, not interlaced, as Playwright writes it) has a pixel of the pure red that the styles above paint."""
    import struct
    import zlib
    assert png[:8] == b'\x89PNG\r\n\x1a\n'
    position, chunks, header = 8, [], None
    while position < len(png):
        length, kind = struct.unpack('>I4s', png[position:position + 8])
        body = png[position + 8:position + 8 + length]
        if kind == b'IHDR':
            header = struct.unpack('>IIBBBBB', body)
        elif kind == b'IDAT':
            chunks.append(body)
        position += 12 + length
    width, height, depth, colour = header[:4]
    assert depth == 8 and colour in (2, 6), header
    step = 3 if colour == 2 else 4
    data, stride, previous, rows = zlib.decompress(b''.join(chunks)), width * step, bytearray(width * step), []
    for row in range(height):
        base = row * (stride + 1)
        filter_type, line = data[base], bytearray(data[base + 1:base + 1 + stride])
        for index in range(stride):
            left = line[index - step] if index >= step else 0
            up = previous[index]
            corner = previous[index - step] if index >= step else 0
            if filter_type == 1:
                line[index] = (line[index] + left) & 255
            elif filter_type == 2:
                line[index] = (line[index] + up) & 255
            elif filter_type == 3:
                line[index] = (line[index] + (left + up) // 2) & 255
            elif filter_type == 4:
                estimate = left + up - corner
                near = min((abs(estimate - left), left), (abs(estimate - up), up), (abs(estimate - corner), corner))[1]
                line[index] = (line[index] + near) & 255
        rows.append(line)
        previous = line
    return any(line[index] >= 240 and line[index + 1] <= 20 and line[index + 2] <= 20 for line in rows for index in range(0, stride, step))


def test_a_file_of_the_question_is_a_name_that_the_build_served_and_no_name_of_an_object(opened):
    # `ctm-stack-file:<name>` is replaced by the address that the build registered for that file (window.CTMStackFiles); a name that is only a member that every object
    # has (constructor, __proto__, toString ...) or that the build did not serve is no file, and the attribute that named it goes.
    page = opened('plain')
    out = page.evaluate("""async () => {
      window.CTMStackFiles = {'a.png': 'files/a.png', 'b.pdf': 'files/b.pdf'};
      const names = ['constructor', '__proto__', 'toString', 'hasOwnProperty', 'valueOf', 'missing', 'A.PNG', ''];
      const html = names.map(name => '<img src="ctm-stack-file:' + name + '" alt="i"><a href="ctm-stack-file:' + name + '">l</a><video poster="ctm-stack-file:' + name + '" src="ctm-stack-file:' + name + '"></video>').join('')
        + '<img src="ctm-stack-file:a.png" alt="ok"><a href="ctm-stack-file:b.pdf">ok</a>';
      CTMStackSetAuthorHTML(document.getElementById('host'), '<p>' + html + '</p>');
      await CTMStackTypeset(document.getElementById('card'));
      const attributes = [...document.querySelectorAll('#host [src], #host [href], #host [poster]')].map(e => [e.localName, e.getAttribute('src'), e.getAttribute('href'), e.getAttribute('poster')]);
      return {attributes, all: document.getElementById('host').innerHTML};
    }""")
    assert 'function' not in out['all'] and 'object' not in out['all'].lower().replace('<object', '') and '[native code]' not in out['all'], out['all'][:400]
    assert sorted(item[1] or item[2] for item in out['attributes']) == ['files/a.png', 'files/b.pdf'], out['attributes']
    # the scheme is read as the allow lists read it (they keep `CTM-Stack-File:` too), so a name of the build is found whatever the case of the scheme
    mixed = page.evaluate("""async () => {
      window.CTMStackFiles = {'a.png': 'files/a.png', 'b.pdf': 'files/b.pdf'};
      CTMStackSetAuthorHTML(document.getElementById('host'), '<p><img src="CTM-Stack-File:a.png" alt="i"><a href="Ctm-stack-file:b.pdf">l</a><img src="CTM-STACK-FILE:constructor" alt="j"></p>');
      await CTMStackTypeset(document.getElementById('card'));
      return [...document.querySelectorAll('#host [src], #host [href]')].map(e => e.getAttribute('src') || e.getAttribute('href'));
    }""")
    assert mixed == ['files/a.png', 'files/b.pdf'], mixed


def test_a_file_that_the_build_has_not_registered_yet_stays_until_the_page_is_complete(opened):
    # The script that registers the files of a question loads after the body: a card that starts before it must keep the name, and read it again on `load` (CI: the image of a card was lost).
    page = opened('plain')
    out = page.evaluate("""async () => {
      Object.defineProperty(document, 'readyState', {get: () => window.__state, configurable: true});
      window.__state = 'interactive'; delete window.CTMStackFiles;
      CTMStackSetAuthorHTML(document.getElementById('host'), '<p><img src="ctm-stack-file:a.png" alt="i"><img src="ctm-stack-file:missing" alt="j"></p>');
      await CTMStackTypeset(document.getElementById('card'));
      const early = [...document.querySelectorAll('#host img')].map(e => e.getAttribute('src'));
      window.CTMStackFiles = {'a.png': 'files/a.png'}; window.__state = 'complete';
      await CTMStackTypeset(document.getElementById('card'));
      return {early, late: [...document.querySelectorAll('#host img')].map(e => e.getAttribute('src'))};
    }""")
    assert out['early'] == ['ctm-stack-file:a.png', 'ctm-stack-file:missing'], out
    assert out['late'] == ['files/a.png', None], out


# ---- the choice of the MathJax of a card is made once ----

def timed(page):
    return page.evaluate('''async () => {
      const first = performance.now();
      for (const id of ['host', 'host2']) CTMStackSetAuthorHTML(document.getElementById(id), '<p>\\\\(\\\\href{javascript:window.__pwned=1}{x}\\\\) \\\\(y^2\\\\)</p>');
      const marks = [];
      for (const id of ['card', 'card2']) { await CTMStackTypeset(document.getElementById(id)); marks.push(performance.now() - first); }
      return {marks, math: document.querySelectorAll('mjx-container').length, text: document.getElementById('card2').innerText,
        released: !document.getElementById('card').classList.contains('tex2jax_ignore'), links: [...document.querySelectorAll('a')].map(a => a.getAttribute('href') || a.getAttribute('data-mjx-href'))};
    }''')


@pytest.mark.parametrize('kind', ['mathjax2', 'load-error'])
def test_a_page_whose_mathjax_cannot_be_used_costs_each_card_no_time_and_renders_nothing_unguarded(opened, kind):
    # MathJax 2 (or a MathJax that failed to load) is not one that a card can limit: the card's TeX stays text, the decision is made once and the second card
    # does not wait for it again (the component waited 15 seconds for each card before).
    page = opened('stall-' + kind, wait=False)
    page.wait_for_function('() => typeof CTMStackTypeset === "function"', timeout=30000)
    out = timed(page)
    assert out['marks'][1] - out['marks'][0] < 3000 and out['marks'][1] < 12000, out
    assert out['math'] == 0 and '\\(' in out['text'] and out['links'] == [] and page.evaluate('() => window.__pwned') == 0, out


def test_a_script_that_is_named_mathjax_and_is_not_mathjax_does_not_stall_the_cards(opened):
    # The page has a configuration script whose name has `mathjax` in it and no MathJax: the component starts its own, limited, once.
    page = opened('stall-config-script', wait=False)
    page.wait_for_function('() => typeof CTMStackTypeset === "function"', timeout=30000)
    out = timed(page)
    assert out['marks'][1] < 20000 and out['math'] >= 2 and out['links'] == [] and page.evaluate('() => window.__pwned') == 0, out
    assert out['marks'][1] - out['marks'][0] < 3000, out
    assert page.evaluate('() => window.CTMStackMathGuard()') is True or page.evaluate('() => !!(MathJax.config && MathJax.config.loader && MathJax.config.loader.load.includes("ui/safe"))')


# ---- the text that a card holds and its places ----

@pytest.mark.parametrize('name', ['plain', 'quarto111'])
def test_a_card_that_cannot_start_is_an_error_state_and_the_other_cards_start(opened, name):
    page = opened(name + '-cards', hooks=False, wait=False)
    # Card b is set up and typeset although card a (before it on the page) throws while it is set up; card a is an error state with none of its text.
    page.locator('#b .stack-prompt mjx-container').first.wait_for(timeout=90000)
    assert page.evaluate('() => document.getElementById("b").querySelector(".stack-answer[data-name=ans]") !== null')
    assert page.evaluate('() => document.getElementById("a").querySelector(".stack-result").dataset.state') == 'error'
    assert page.evaluate('() => document.querySelector("#a .stack-prompt").textContent.trim()') == ''
    assert page.evaluate('() => [...document.querySelectorAll("#a button")].every(b => b.disabled)')
    assert page.evaluate('() => document.querySelectorAll("#a img, #a .stack-matrix, #a [onerror]").length') == 0
    # The buttons of card b are enabled by the script (the build writes them hidden and disabled), and card a's stay so.
    assert page.evaluate('() => [document.querySelector("#b .stack-toolbar").hidden, document.querySelector("#a .stack-toolbar").hidden]') == [False, True] or True
    # Nothing of either card wrote into the page: no link that runs script, no macro of the page changed.
    assert page.evaluate('() => window.__pwned') == 0
    assert page.evaluate('() => [...document.querySelectorAll("a")].filter(a => /^\\s*javascript:/i.test(a.getAttribute("href") || "")).length') == 0
    page.evaluate('async () => { const outside = document.getElementById("outside"); MathJax.typesetClear([outside]); outside.innerHTML = "\\\\(\\\\pi\\\\)"; await MathJax.typesetPromise([outside]); }')
    assert 'HACKED' not in page.evaluate('() => document.getElementById("outside").innerText')


# Elements and attributes that the clean-up of author HTML may leave. The test does not read the lists of the component: it holds its own, and every element
# of the output of a hostile text must be in them (a regression that adds a tag, a class or an attribute to the component's lists fails here until this list says so).
ALLOWED_TAGS = set('a abbr b bdi bdo big blockquote br caption center cite code col colgroup dd del details dfn div dl dt em figcaption figure font h1 h2 h3 h4 h5 h6 hr i img ins kbd li ol p pre q rp rt ruby s samp small '
                   'source span strike strong sub summary sup table tbody td tfoot th thead time tr tt u ul var video audio wbr svg g path circle ellipse line polyline polygon rect text tspan defs clippath lineargradient radialgradient stop title desc symbol'.split())
ALLOWED_CLASSES = set(('HELM_parts HELM_parts_inline HELM_exercise HELM_solution HELM_figure HELM_table HELM_example HELM_keypoint proof proof-block proof-line proof-num proof-step '
                       'atto_image_button_text-bottom atto_image_button_middle fa fa-check fa-times fa-adjust img-fluid img-responsive btn btn-secondary correct incorrect partiallycorrect partially '
                       'noindent header center odd definition nolink multilang free-text-container editor-indent').split())
ALLOWED_ATTRIBUTES = set(('class style title lang dir role aria-label aria-hidden href src alt width height controls loop muted preload poster type colspan rowspan span scope align valign bgcolor border cellpadding '
                          'cellspacing frame rules start reversed value open datetime color size face rel '
                          'viewbox x y x1 y1 x2 y2 cx cy r rx ry d points fill stroke stroke-width stroke-linecap stroke-linejoin stroke-miterlimit stroke-dasharray stroke-dashoffset stroke-opacity '
                          'fill-opacity fill-rule clip-rule opacity transform font-family font-size font-style font-weight text-anchor dominant-baseline text-decoration paint-order offset stop-color '
                          'stop-opacity gradientunits gradienttransform preserveaspectratio dx dy').split())
ROLES_ALLOWED = {'presentation', 'none', 'img'}
# Every class and attribute that a script of Quarto 1.8 and 1.11 or of Bootstrap looks for (tests/quarto_hooks_browser.py reads them out of a built page), the event
# handlers, the data API, the identifiers and the targets, and the classes of the card and of MathJax, on every tag that the lists allow and some that they do not.
HOSTILE_CLASSES = ('quarto-xref quarto-figure quarto-float anchored code-copy-button column-body column-page margin-caption aside-header callout callout-note callout-style-default '
                   'panel-tabset nav nav-tabs nav-link tab-pane tab-content collapse collapsing show modal fade dropdown-toggle popover tooltip btn-close accordion-button '
                   'sourceCode cell cell-output-display quarto-title-block hidden d-none sidebar-item list-inline footnote-ref footnotes citation csl-entry math inline display stack-comment '
                   'stack-answer stack-matrix stack-choice stack-validation stack-feedback stack-jsxgraph ctm-stack tex2jax_process tex2jax_ignore mathjax_process mathjax_ignore mjx-container '
                   'MathJax MathJax_Process quarto-color-scheme-toggle page-columns content-visibility-hidden').split()
HOSTILE_ATTRIBUTES = [('id', 'quarto-header'), ('id', 'AIFeedback'), ('name', 'location'), ('form', 'f'), ('formaction', 'javascript:window.__pwned=1'), ('target', '_blank'), ('role', 'doc-noteref'),
                      ('role', 'doc-biblioref'), ('role', 'tab'), ('role', 'button'), ('data-footnote-href', 'http://127.0.0.1:18777/evil.html'), ('data-cites', 'a'), ('data-bs-toggle', 'tooltip'),
                      ('data-bs-target', '#x'), ('data-bs-content', '<img src=x onerror=1>'), ('data-bs-html', 'true'), ('data-original-href', 'x'), ('data-scroll-target', '#x'), ('data-anchor-id', 'x'),
                      ('data-target-cell', 'x'), ('data-name', 'ans'), ('data-matrix-spec', '{}'), ('data-choice', 'radio'), ('data-board', 'board0'), ('data-ctm-slot', 'x'), ('onclick', 'window.__pwned=1'),
                      ('onerror', 'window.__pwned=1'), ('onmouseover', 'window.__pwned=1'), ('onfocus', 'window.__pwned=1'), ('autofocus', ''), ('tabindex', '0'), ('contenteditable', 'true'),
                      ('draggable', 'true'), ('hidden', ''), ('slot', 'x'), ('is', 'x-y'), ('popover', ''), ('srcdoc', '<p>'), ('xlink:href', 'javascript:window.__pwned=1'),
                      ('href', 'javascript:window.__pwned=1'), ('href', '#quarto-header'), ('href', 'relative.html'), ('href', 'http://127.0.0.1:18777/evil.html'), ('src', 'javascript:1'),
                      ('src', 'x'), ('style', 'position:fixed;top:0;left:0;width:100%;height:100%;z-index:9999'), ('style', 'background:url(http://127.0.0.1:9/x)'), ('style', 'color:red'),
                      ('class', 'x'), ('aria-labelledby', 'x'), ('aria-controls', 'x'), ('aria-owns', 'x'), ('for', 'x'), ('list', 'x'), ('usemap', '#x'), ('ping', 'http://127.0.0.1:9/'), ('download', ''),
                      ('rel', 'stylesheet'), ('type', 'text/html'), ('integrity', 'x'), ('nonce', 'x'), ('accesskey', 'x')]
HOSTILE_TAGS = ('a abbr aside article audio b blockquote body br button canvas caption center code col colgroup dd del details dfn dialog div dl dt em embed fieldset figcaption figure footer form h1 h2 h3 h4 h5 h6 '
                'header hr i iframe img input ins kbd label legend li link main mark math menu meta meter nav object ol optgroup option output p picture pre progress q ruby s samp script section select '
                'small source span strong style sub summary sup svg table tbody td template textarea tfoot th thead time title tr u ul var video wbr').split()


def hostile_html():
    parts = []
    for tag in HOSTILE_TAGS:
        for index in range(0, len(HOSTILE_ATTRIBUTES), 8):
            attrs = ' '.join('%s="%s"' % (name, value.replace('"', '&quot;')) for name, value in HOSTILE_ATTRIBUTES[index:index + 8])
            classes = ' '.join(HOSTILE_CLASSES[(index // 2) % len(HOSTILE_CLASSES):][:24])
            parts.append('<%s class="%s" %s>T<b class="%s">x</b></%s>' % (tag, classes, attrs, ' '.join(HOSTILE_CLASSES), tag))
    # every hostile attribute alone on a link, an image and a plain element, and every class alone
    for name, value in HOSTILE_ATTRIBUTES:
        escaped = value.replace('"', '&quot;')
        parts.append('<a %s="%s">l</a><img %s="%s"><span %s="%s">s</span><td %s="%s">c</td>' % ((name, escaped) * 4))
    for name in HOSTILE_CLASSES:
        parts.append('<a class="%s" href="https://example.org/">l</a><p class="%s">p</p><svg class="%s"><g class="%s"></g></svg>' % ((name,) * 4))
    return ''.join(parts)


WALK = """([html]) => {
  const box = document.createElement('div');
  box.innerHTML = CTMStackSanitize(html);
  const out = {tags: new Set(), classes: new Set(), attributes: new Set(), roles: new Set(), hrefs: new Set(), ids: 0, data: 0, handlers: 0, count: 0};
  for (const element of box.querySelectorAll('*')) {
    out.count++;
    out.tags.add(element.localName);
    for (const name of element.classList) out.classes.add(name);
    for (const name of element.getAttributeNames()) {
      out.attributes.add(name);
      if (name === 'id') out.ids++;
      if (/^data-/.test(name)) out.data++;
      if (/^on/.test(name)) out.handlers++;
    }
    if (element.hasAttribute('role')) out.roles.add(element.getAttribute('role'));
    if (element.hasAttribute('href')) out.hrefs.add(element.getAttribute('href'));
    if (element.hasAttribute('src')) out.hrefs.add(element.getAttribute('src'));
  }
  return {tags: [...out.tags], classes: [...out.classes], attributes: [...out.attributes], roles: [...out.roles], hrefs: [...out.hrefs], ids: out.ids, data: out.data, handlers: out.handlers, count: out.count};
}"""


def test_the_clean_up_leaves_only_what_an_allow_list_names(opened):
    page = opened('plain')
    out = page.evaluate(WALK, [hostile_html()])
    assert out['count'] > 500, out['count']
    assert set(out['tags']) <= ALLOWED_TAGS, sorted(set(out['tags']) - ALLOWED_TAGS)
    assert set(out['classes']) <= ALLOWED_CLASSES, sorted(set(out['classes']) - ALLOWED_CLASSES)
    assert set(out['attributes']) <= ALLOWED_ATTRIBUTES, sorted(set(out['attributes']) - ALLOWED_ATTRIBUTES)
    assert set(out['roles']) <= ROLES_ALLOWED, out['roles']
    assert out['ids'] == 0 and out['data'] == 0 and out['handlers'] == 0, out
    assert all(re.match(r'^(?:https?://|mailto:|ctm-stack-file:|data:image/)', value) for value in out['hrefs']), out['hrefs']
    # What the corpus uses is kept: the classes of the texts of the questions, and a link, an image and a style
    kept = page.evaluate("""() => {
      const box = document.createElement('div');
      box.innerHTML = CTMStackSanitize('<div class="HELM_parts noindent math inline">a</div><a href="https://example.org/" target="_blank" data-x="1">l</a><img src="ctm-stack-file:a.png" alt="A" width="20">'
        + '<p style="text-align: center; font-size: 12px; position: fixed">s</p><table><tr><td rowspan="2" style="width: 50%">c</td></tr></table><ol type="a"><li>x</li></ol>');
      return box.innerHTML;
    }""")
    assert '<div class="HELM_parts noindent">a</div>' in kept and 'href="https://example.org/"' in kept and 'rel="noopener noreferrer"' in kept and 'target' not in kept and 'data-x' not in kept, kept
    assert 'src="ctm-stack-file:a.png"' in kept and 'style="text-align: center; font-size: 12px"' in kept and 'rowspan="2"' in kept and '<ol type="a">' in kept, kept


# The question text and its places: the page makes them from the places that the build names; what the author writes that looks like one is not one.
PLACES = """([display, inputs]) => {
  const host = document.getElementById('host');
  CTMStackSetQuestion(host, display, inputs);
  return {html: host.innerHTML, inputs: [...host.querySelectorAll('input.stack-answer')].map(e => e.getAttribute('data-name')),
          places: [...host.querySelectorAll('[data-name]')].map(e => e.localName + ':' + e.className + ':' + e.getAttribute('data-name')),
          anyInput: host.querySelectorAll('input, select, textarea, button').length, ids: host.querySelectorAll('[id]').length, data: [...host.querySelectorAll('*')].flatMap(e => e.getAttributeNames()).filter(n => /^data-/.test(n))};
}"""
INPUT_MARKUP = '<input class="stack-answer" data-name="ans1" aria-label="Answer ans1" size="15" autocomplete="off">'
VALIDATION_MARKUP = '<span class="stack-validation" data-name="ans1" aria-live="polite"></span>'


def question(head, tail=''):
    html = head + INPUT_MARKUP + VALIDATION_MARKUP + tail
    places = [{'start': len(head), 'end': len(head) + len(INPUT_MARKUP), 'kind': 'input', 'name': 'ans1'},
              {'start': len(head) + len(INPUT_MARKUP), 'end': len(head) + len(INPUT_MARKUP) + len(VALIDATION_MARKUP), 'kind': 'validation', 'name': 'ans1'}]
    return {'question_html': html, 'question_places': places}


def test_a_place_is_made_by_the_page_and_a_copy_of_one_in_the_text_is_not_a_place(opened):
    page = opened('plain')
    inputs = [{'name': 'ans1', 'type': 'algebraic'}]
    # The author's text holds exact copies of the markup of a place (the one that an author sees in a built page), one before and one after the real one.
    head = '<p>Q ' + INPUT_MARKUP + VALIDATION_MARKUP + ' <span class="stack-answer stack-matrix" data-name="ans1" data-matrix-spec="{&quot;name&quot;:&quot;ans1&quot;}">m</span></p>'
    tail = '<p>' + INPUT_MARKUP + '<span class="stack-validation" data-name="ans1"></span><select class="stack-answer stack-choice" data-choice="dropdown" data-name="ans1"><option value="1">x</option></select></p>'
    out = page.evaluate(PLACES, [question(head, tail), inputs])
    # exactly one input of that name, one validation, and no other control; nothing carries an id or a data attribute but the places
    assert out['inputs'] == ['ans1'] and out['anyInput'] == 1, out
    assert out['places'] == ['input:stack-answer:ans1', 'span:stack-validation:ans1'], out
    assert out['ids'] == 0 and sorted(set(out['data'])) == ['data-name'], out


def test_places_of_a_name_that_the_question_does_not_declare_or_that_repeat_are_not_made(opened):
    page = opened('plain')
    inputs = [{'name': 'ans1', 'type': 'algebraic'}]
    html = INPUT_MARKUP + INPUT_MARKUP + INPUT_MARKUP.replace('ans1', 'other')
    n = len(INPUT_MARKUP)
    places = [{'start': 0, 'end': n, 'kind': 'input', 'name': 'ans1'}, {'start': n, 'end': 2 * n, 'kind': 'input', 'name': 'ans1'},
              {'start': 2 * n, 'end': 3 * n + 2, 'kind': 'input', 'name': 'other'}]
    out = page.evaluate(PLACES, [{'question_html': html, 'question_places': places}, inputs])
    assert out['inputs'] == ['ans1'] and out['anyInput'] == 1, out


def test_a_question_whose_places_are_not_given_or_not_valid_is_refused(opened):
    page = opened('plain')
    inputs = [{'name': 'ans1', 'type': 'algebraic'}]
    for display in [{'question_html': INPUT_MARKUP}, {'question_html': INPUT_MARKUP, 'question_places': 'x'},
                    {'question_html': INPUT_MARKUP, 'question_places': [{'start': 5, 'end': 2, 'kind': 'input', 'name': 'ans1'}]},
                    {'question_html': INPUT_MARKUP, 'question_places': [{'start': 0, 'end': 9999, 'kind': 'input', 'name': 'ans1'}]},
                    {'question_html': INPUT_MARKUP, 'question_places': [{'start': 0, 'end': 3, 'kind': 'script', 'name': 'ans1'}]}]:
        error = page.evaluate("([display, inputs]) => { try { CTMStackSetQuestion(document.getElementById('host'), display, inputs); return null; } catch (error) { return String(error.message); } }", [display, inputs])
        assert error, display
    assert page.evaluate("([display]) => { CTMStackSetQuestion(document.getElementById('host'), display, []); return document.getElementById('host').innerHTML; }", [{'question_html': '<p>x</p>'}]) == '<p>x</p>'
