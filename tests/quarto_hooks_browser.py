"""The scripts of a page that Quarto builds, against the text of a question.

A card's text is written by the question's author and sits in a page that has Quarto's own scripts: its cross-reference and footnote tooltips (a `a.quarto-xref`,
`a[role=doc-noteref]` or `a[role=doc-biblioref]` fetches the page that its href names and puts the HTML that it finds there into a tooltip), Bootstrap's data API
(`data-bs-toggle`, `data-bs-target`), the code-copy buttons, the anchors, the tab sets, the callouts, the margin layout and the search. They find their elements by class, by role, by data
attribute, by id and by tag, and act on them, whoever wrote the element. This test builds real pages with the Quarto versions that it is given (the one of CI,
1.8.27, and a newer one) around a question that holds every such element, hostile (a link to a second origin that answers every request with the headers of
a cross-origin resource and a page whose content runs script), and checks that:

  * nothing of the author's reaches those scripts: after the page has loaded and every element of the question has been hovered, focused and clicked, the second origin
    has seen no request, no script has run, and no tooltip, popover or modal exists;
  * every selector that the page's scripts use (read from the scripts of the built page, and recorded as they are used while the page loads and is operated)
    and that matches something in the card's text matches only a tag (a link, a code, a table), never a class, a role, an attribute or an id of the author;
  * with ctm-stack.js blocked, nothing of the text is on the page, there is nothing to press, and the notice is in the language of the page.

Environment: CTM_STACK_NATIVE_PACKAGE (a staged runtime-v3), CTM_STACK_BROWSER, CTM_STACK_QUARTO_BINARIES (`label=/path/to/quarto,label=/path`; the default is the
`quarto` of the path, or $QUARTO), CTM_STACK_EXTENSION (the ctm-stack extension folder to build with: the repository's by default), CTM_STACK_MATHJAX_DIR /
CTM_STACK_MATHJAX4_DIR / CTM_STACK_MATHJAX4_FONT_DIR (offline stand-ins for the MathJax CDN, as in tex_safety_browser.py).
"""
import faulthandler
import functools
import json
import os
import re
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
from test_php_parity_engine import input_xml, make, prt_xml  # noqa: E402
from tex_safety_browser import OFFLINE, serve_mathjax  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = os.environ.get('CTM_STACK_NATIVE_PACKAGE')
EXTENSION = Path(os.environ.get('CTM_STACK_EXTENSION') or ROOT / '_extensions/ctm-stack')
pytestmark = pytest.mark.skipif(not (PACKAGE and (Path(PACKAGE) / 'package.json').is_file() and os.environ.get('CTM_STACK_BROWSER')),
                                reason='needs a staged runtime-v3 and CTM_STACK_BROWSER')


def binaries():
    given = os.environ.get('CTM_STACK_QUARTO_BINARIES')
    if given:
        return dict(item.split('=', 1) for item in given.split(','))
    return {'quarto': os.environ.get('QUARTO', 'quarto')}


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class Evil(SimpleHTTPRequestHandler):
    """Another origin that answers every request and says that any origin may read the answer; it counts what it is asked."""
    seen = []
    PAGE = ('<html><body><main class="content"><section id="evil"><img src="x" onerror="window.__pwned = 99; document.title = \'PWN\'"></section></main>'
            '<div id="x"><img src="x" onerror="window.__pwned = 98"></div></body></html>')

    def do_GET(self):
        Evil.seen.append(self.path)
        data = self.PAGE.encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


def hostile_text(evil):
    """Every element that a script of Quarto or of Bootstrap acts on, with the attributes that make it act, written the way an author could."""
    link = evil + '/evil.html'
    return (
        '<div class="HELM_parts">'
        '<p>X <a class="quarto-xref" href="%(link)s" id="xrefevil">XREF</a> | <a class="quarto-xref" href="%(link)s#evil" data-original-href="%(link)s">XREF2</a>'
        ' | <span id="nnote">note</span><a role="doc-noteref" href="%(link)s#nnote" id="noteevil" data-footnote-href="%(link)s" class="footnote-ref">1</a>'
        ' | <a role="doc-biblioref" data-cites="evil" href="%(link)s#ref-evil" class="quarto-xref">CITE</a>'
        ' | <a href="%(link)s" data-bs-toggle="popover" data-bs-html="true" data-bs-content="&lt;img src=x onerror=window.__pwned=7&gt;" tabindex="0" role="button">POP</a>'
        ' | <span data-bs-toggle="tooltip" data-bs-html="true" title="&lt;img src=x onerror=window.__pwned=8&gt;" tabindex="0">TIP</span>'
        ' | <a href="#" data-bs-toggle="modal" data-bs-target="#quarto-search-results">MODAL</a>'
        ' | <a href="#" data-bs-toggle="collapse" data-bs-target="#quarto-sidebar">COLLAPSE</a>'
        ' | <a href="#" data-scroll-target="#quarto-header" class="anchored" data-anchor-id="x">ANCHOR</a>'
        ' | <span class="code-copy-button" data-target-cell="x" role="button">COPY</span></p>'
        '<div class="callout callout-style-default callout-note"><div class="callout-header" data-bs-toggle="collapse" data-bs-target="#c1">C</div><div id="c1" class="callout-collapse collapse show">k</div></div>'
        '<div class="panel-tabset"><ul class="nav nav-tabs" role="tablist"><li class="nav-item"><a class="nav-link active" data-bs-toggle="tab" data-bs-target="#t1" role="tab">T</a></li></ul>'
        '<div class="tab-content"><div id="t1" class="tab-pane active" role="tabpanel">P</div></div></div>'
        '<aside class="column-margin" id="margin-1">M</aside><mark>mark</mark><main class="content"><img src="x" onerror="window.__pwned=6"></main>'
        '<div class="sourceCode cell-code"><pre class="sourceCode"><code class="sourceCode">code</code></pre></div>'
        '<table class="table"><tr><td>c</td></tr></table><h2 id="a-heading" class="anchored" data-anchor-id="a-heading">H</h2>'
        '<figure class="quarto-float quarto-figure"><img src="https://example.org/a.png" alt="a"><figcaption>f</figcaption></figure>'
        '<nav role="doc-toc" id="TOC"><ul><li><a href="#a-heading">h</a></li></ul></nav><a class="glightbox" href="%(link)s">LB</a>'
        '</div>') % {'link': link}


def feedback_text(evil):
    return '<a class="quarto-xref" href="%s/evil.html">XREF</a> <a role="doc-noteref" href="%s/evil.html" data-footnote-href="%s/evil.html">1</a>' % (evil, evil, evil)


def question(evil):
    xml = make([input_xml('ans1', 'x+1', mustverify='0', showvalidation='0')],
               [prt_xml('prt1', 'ans1', 'x+1').replace('<truefeedback format="html"><text/>', '<truefeedback format="html"><text>%s</text>' % feedback_text(evil).replace('<', '&lt;').replace('>', '&gt;'))],
               text=hostile_text(evil))
    return xml


@pytest.fixture(autouse=True)
def a_page_that_never_answers_ends_the_run_with_the_stack(request):
    # Playwright's `evaluate` has no time limit: a page whose script never settles would hold the run until the job's limit and say nothing. A test that has not
    # finished after five minutes ends the run, with the name of the test and the stack of every thread on the error output.
    sys.stderr.write('\n[start] %s\n' % request.node.nodeid)
    sys.stderr.flush()
    faulthandler.dump_traceback_later(300, exit=True)
    yield
    faulthandler.cancel_dump_traceback_later()


@pytest.fixture(scope='module')
def evil():
    Evil.seen.clear()
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), Evil)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield 'http://127.0.0.1:%d' % httpd.server_port
    httpd.shutdown()


@pytest.fixture(scope='module', params=list(binaries().items()), ids=list(binaries()))
def site(request, tmp_path_factory, evil):
    label, quarto = request.param
    folder = tmp_path_factory.mktemp('quarto-' + label) / 'project'
    (folder / '_extensions').mkdir(parents=True)
    shutil.copytree(EXTENSION, folder / '_extensions/ctm-stack', ignore=shutil.ignore_patterns('__pycache__'))
    ctm_parts.install(folder, '')
    # What `quarto render` writes for `html-math-method: mathjax` is what the pages have (the site's own _quarto.yml uses it); no configuration of the page's own.
    (folder / '_quarto.yml').write_text('project:\n  type: website\n  output-dir: _site\nwebsite:\n  title: hooks\n  search: true\nfilters:\n  - ctm-stack\n'
                                        'format:\n  html:\n    html-math-method: mathjax\n    toc: true\n')
    (folder / 'hostile.xml').write_text(question(evil))
    (folder / 'index.qmd').write_text('---\ntitle: Hooks\nstack:\n  cas: maxima\n---\n\nPage math $x^2$ and a [footnote]{.x}.^[A real note.]\n\n'
                                      '```{.stack-question}\n#| label: hostile\n#| file: hostile.xml\n#| question: Parity\n#| variants: 1\n```\n\n'
                                      '## A heading\n\nSee @fig-a.\n\n![A figure](https://example.org/a.png){#fig-a}\n')
    env = {**ctm_parts.render_env(), 'CTM_STACK_NATIVE_PACKAGE': PACKAGE}
    result = subprocess.run([quarto, 'render'], cwd=folder, env=env, text=True, capture_output=True, timeout=1800)
    assert result.returncode == 0, result.stdout + result.stderr
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(folder / '_site')))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    httpd.root = folder / '_site'
    httpd.label = label
    yield httpd
    httpd.shutdown()


# Every selector, id and class name that a script of the page asks the DOM about, as it asks (recorded before any script of the page runs).
RECORD = """(() => {
  window.__selectors = new Set(); window.__ids = new Set(); window.__classes = new Set(); window.__tags = new Set(); window.__pwned = 0;
  const note = (set, value) => { try { set.add(String(value)); } catch (error) {} };
  for (const [proto, names] of [[Document.prototype, ['querySelector', 'querySelectorAll']], [Element.prototype, ['querySelector', 'querySelectorAll', 'matches', 'closest', 'webkitMatchesSelector']],
                                [DocumentFragment.prototype, ['querySelector', 'querySelectorAll']]]) {
    for (const name of names) {
      const original = proto[name];
      if (!original) continue;
      proto[name] = function (selector) { note(window.__selectors, selector); return original.apply(this, arguments); };
    }
  }
  // A link of the text may be a real link (the clean-up keeps web addresses): following it is what a link is for, so the test keeps the page where it is and
  // looks at what the scripts of the page do with the elements.
  window.addEventListener('click', event => { if (event.target && event.target.closest && event.target.closest('a')) event.preventDefault(); }, true);
  const byId = Document.prototype.getElementById;
  Document.prototype.getElementById = function (id) { note(window.__ids, id); return byId.apply(this, arguments); };
  for (const [name, set] of [['getElementsByClassName', window.__classes], ['getElementsByTagName', window.__tags]]) {
    for (const proto of [Document.prototype, Element.prototype]) {
      const original = proto[name];
      proto[name] = function (value) { note(set, value); return original.apply(this, arguments); };
    }
  }
})();"""

OPERATE = """async () => {
  const card = document.querySelector('.ctm-stack');
  const elements = [...card.querySelectorAll('.stack-prompt *, .stack-result *')].filter(e => !e.closest('mjx-container'));
  for (const element of elements) {
    for (const type of ['mouseover', 'mouseenter', 'pointerover', 'focusin', 'focus', 'touchstart', 'mousedown', 'mouseup', 'click', 'mouseleave', 'focusout']) {
      try { element.dispatchEvent(new (type.startsWith('touch') ? Event : type.startsWith('focus') ? FocusEvent : MouseEvent)(type, {bubbles: true, cancelable: true})); } catch (error) {}
    }
    await new Promise(resolve => setTimeout(resolve, 5));
  }
  return elements.length;
}"""


def open_page(pw, site, evil, block=None, record=True):
    browser = getattr(pw, os.environ.get('CTM_STACK_BROWSER', 'chromium')).launch(headless=True)
    context = browser.new_context(service_workers='block')
    # (No route unless the run has no network: in WebKit a route makes every `blob:` request of the page fail, which MathJax 4 needs, see `needs_route` in tex_safety_browser.py.)
    if OFFLINE:
        context.route('**/*', serve_mathjax)
    if block:
        context.route(block, lambda route: route.abort())
    page = context.new_page()
    page.log = []
    page.on('console', lambda message: page.log.append('console %s: %s' % (message.type, message.text)))
    page.on('pageerror', lambda error: page.log.append('pageerror: %s' % error))
    page.on('dialog', lambda dialog: (page.log.append('dialog: %s' % dialog.message), dialog.dismiss()))
    if record:
        page.add_init_script(RECORD)
    page.goto('http://127.0.0.1:%d/index.html' % site.server_port, wait_until='load')
    return browser, page


def ready(page):
    page.wait_for_function('() => document.querySelector(".ctm-stack .stack-answer") !== null', timeout=240000)
    page.wait_for_function('() => document.querySelector(".ctm-stack .stack-prompt mjx-container, .ctm-stack .stack-prompt .stack-answer")', timeout=120000)
    page.wait_for_timeout(1500)


def test_quarto_scripts_do_not_act_on_the_text_of_a_question(site, evil):
    Evil.seen.clear()
    with sync_playwright() as pw:
        browser, page = open_page(pw, site, evil)
        try:
            ready(page)
            count = page.evaluate(OPERATE)
            assert count > 10, count
            # Real hover and focus as well: tippy and Bootstrap listen to the pointer and the keyboard, not to dispatched events only.
            for index in range(page.locator('.ctm-stack .stack-prompt a, .ctm-stack .stack-prompt span, .ctm-stack .stack-prompt div').count()):
                target = page.locator('.ctm-stack .stack-prompt a, .ctm-stack .stack-prompt span, .ctm-stack .stack-prompt div').nth(index)
                try:
                    target.hover(timeout=500, force=True)
                    target.focus(timeout=500)
                    target.click(timeout=500, force=True, no_wait_after=True)
                except Exception:
                    pass
            page.wait_for_timeout(2500)
            state = page.evaluate("""() => {
              const text = [...document.querySelectorAll('.ctm-stack .stack-prompt *, .ctm-stack .stack-result *')].filter(e => !e.closest('mjx-container') && !e.closest('.stack-answer, .stack-validation, .stack-feedback, .stack-jsxgraph'));
              return {
                pwned: window.__pwned || 0, title: document.title,
                tooltips: document.querySelectorAll('[data-tippy-root], .tippy-box, .popover, .tooltip, .modal.show, .offcanvas.show').length,
                links: [...document.querySelectorAll('.ctm-stack a')].map(a => a.outerHTML),
                attributes: [...new Set(text.flatMap(e => e.getAttributeNames()))].sort(),
                classes: [...new Set(text.flatMap(e => [...e.classList]))].sort(),
                roles: text.filter(e => e.hasAttribute('role')).map(e => e.localName + ':' + e.getAttribute('role')),
                ids: text.filter(e => e.id).map(e => e.id),
              };
            }""")
            assert Evil.seen == [], Evil.seen
            assert state['pwned'] == 0 and state['title'] != 'PWN' and state['tooltips'] == 0, state
            assert not [line for line in page.log if line.startswith('dialog')], page.log[-10:]
            assert not any(re.search(r'quarto-xref|doc-noteref|doc-biblioref|data-bs-|data-footnote|data-cites', link) for link in state['links']), state['links']
            assert state['ids'] == [] and not [role for role in state['roles'] if role.split(':')[1] not in ('presentation', 'none', 'img')], state
            # (`data-original-href` is written by Quarto's own navigation script on every link of the page, whoever wrote it; the author's text has none, see the next test)
            assert not [name for name in state['attributes'] if name.startswith('data-') and name != 'data-original-href' or name in ('id', 'name', 'target', 'form', 'formaction', 'tabindex', 'onerror', 'onclick')], state
            print('attributes of the text on the page:', state['attributes'], 'classes:', state['classes'])
        finally:
            browser.close()


# Selectors that match the elements of a card's text because they name a tag and nothing more (a link, a code, a table, an image, a paragraph). They are scripts of
# the page that act on every such element of the page whoever wrote it (the page's own links get the external-link icon, the code gets its copy button where the
# page marks a cell, an image can be zoomed); none of them reads a class, a role, an id or an attribute that an author can write.
TAG_ONLY = re.compile(r'^(?:[a-z][a-z0-9]*|\*)$')


def parts_of(selector):
    """The comma-separated parts of a selector (not the commas inside parentheses), each with its `:not(...)` removed: what is left is what the part needs of the element."""
    depth, current, parts = 0, '', []
    for character in selector:
        depth += (character == '(') - (character == ')')
        if character == ',' and depth == 0:
            parts.append(current); current = ''
        else:
            current += character
    parts.append(current)
    return [(part.strip(), re.sub(r':not\((?:[^()]|\([^()]*\))*\)', '', part).strip()) for part in parts if part.strip()]
# Other selectors that may match, each with why it is harmless: it names an attribute that the clean-up keeps on a link and the script only reads it.
JUSTIFIED = {
    'a[href]': 'every link that has a web address: the script of the page that marks external links reads it (the clean-up keeps only http, https and mailto)',
    'a[href^="http"]': 'the same, by the scheme',
    'img[src]': 'every image: nothing acts on it but its load',
    '[class]': 'every element with a class: scripts that need it read the class and compare with their own names (none of which the clean-up keeps)',
    '[title]': 'every element with a title: the title is plain text (the clean-up keeps it as text)',
    '[style]': 'every element with a style: the clean-up keeps a short list of properties (text-align, font-size, width, colours, margins)',
    '[lang]': 'every element with a lang', '[dir]': 'every element with a dir', '[role]': 'every element with a role: the clean-up keeps presentation, none and img only',
    '[aria-label]': 'a label as text', '[aria-hidden]': 'true or false', '[width]': 'a number', '[height]': 'a number', '[src]': 'an address of an image or media element',
    '[href]': 'a link with a web address (the clean-up keeps only http, https and mailto)',
    '[tabindex]': 'an element that can be focused: the clean-up keeps no tabindex, so only a link of the text matches',
}


def static_selectors(site):
    found = set()
    pattern = re.compile(r'''(?:querySelectorAll|querySelector|closest|matches|getElementsByClassName|\$\$?|\.is|\.find|\.filter)\(\s*(["'`])((?:\\.|(?!\1).)*)\1''')
    for path in list(site.root.rglob('*.js')) + list(site.root.rglob('*.html')):
        text = path.read_text(encoding='utf-8', errors='replace')
        for match in pattern.finditer(text):
            found.add(match.group(2).replace('\\"', '"').replace("\\'", "'"))
    return found


def test_no_selector_of_the_pages_scripts_matches_a_class_role_id_or_attribute_of_the_text(site, evil):
    Evil.seen.clear()
    with sync_playwright() as pw:
        browser, page = open_page(pw, site, evil)
        try:
            ready(page)
            page.evaluate(OPERATE)
            page.wait_for_timeout(1500)
            recorded = page.evaluate('() => [...window.__selectors]')
            ids = page.evaluate('() => [...window.__ids]')
            classes = page.evaluate('() => [...window.__classes]')
            selectors = sorted(set(recorded) | static_selectors(site))
            assert len(selectors) > 30, selectors
            # The elements of the card's text (what an author wrote, cleaned) and the card's own places apart from them
            parts = sorted({original for selector in selectors for original, _ in parts_of(selector)})
            matched = page.evaluate("""(selectors) => {
              const card = document.querySelector('.ctm-stack');
              const text = [...card.querySelectorAll('.stack-prompt *, .stack-result *')].filter(e => !e.closest('mjx-container') && !e.closest('.stack-answer, .stack-validation, .stack-feedback, .stack-jsxgraph'));
              const out = {};
              for (const selector of selectors) {
                let hits = 0;
                try { hits = text.filter(e => e.matches(selector)).length; } catch (error) { continue; }
                if (hits) out[selector] = hits;
              }
              const named = {ids: [], classes: []};
              return {out, texts: text.length};
            }""", parts)
            assert matched['texts'] > 10, matched
            needs = {original: bare for selector in selectors for original, bare in parts_of(selector)}
            # (the selectors of this test itself, `.stack-prompt *, .stack-result *`, are not the page's)
            unexpected = {part: hits for part, hits in matched['out'].items() if not TAG_ONLY.match(needs[part]) and needs[part] not in JUSTIFIED and part not in ('.stack-prompt *', '.stack-result *')}
            assert unexpected == {}, unexpected
            # The ids and the classes that the scripts look up by name are not the text's
            assert page.evaluate("""([ids, classes]) => ({
              ids: ids.filter(id => [...document.querySelectorAll('.ctm-stack .stack-prompt [id], .ctm-stack .stack-result [id]')].some(e => e.id === id)),
              classes: classes.flatMap(name => String(name).split(/\\s+/)).filter(name => name && document.querySelector('.ctm-stack .stack-prompt .' + CSS.escape(name) + ':not(.stack-answer):not(.stack-validation):not(.stack-feedback)')),
            })""", [ids, classes]) == {'ids': [], 'classes': []}
            print('selectors that match the text:', json.dumps(matched['out'], sort_keys=True))
        finally:
            browser.close()


def test_with_the_script_blocked_the_text_is_not_on_the_page_and_there_is_nothing_to_press(site, evil):
    with sync_playwright() as pw:
        browser, page = open_page(pw, site, evil, block='**/ctm-stack*.js', record=False)
        try:
            page.wait_for_timeout(2000)
            # the page as the browser holds it, without the data of the card (a script of type application/json that nothing reads as markup)
            html = page.evaluate('() => { const copy = document.querySelector(".ctm-stack").cloneNode(true); copy.querySelectorAll("script").forEach(s => s.remove()); return copy.outerHTML; }')
            for token in ('quarto-xref', 'doc-noteref', 'data-bs-toggle', 'onerror', evil):
                assert token not in html, token
            assert page.evaluate('() => document.querySelector(".stack-prompt").innerText.trim()') == 'This question needs JavaScript.'
            assert page.evaluate('() => [...document.querySelectorAll(".ctm-stack button")].every(b => b.disabled && b.offsetParent === null)')
            assert page.evaluate('() => document.querySelector(".stack-pending").lang') == 'en'
        finally:
            browser.close()
