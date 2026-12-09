"""TeX of questions and learners on a page whose MathJax is the page's own: MathJax tex-chtml-full (no ui/safe) loaded before this component.

This is what Quarto's `html-math-method: mathjax` gives (the site's own `_quarto.yml` and tests/fixtures/browser/_quarto.yml use it): the page loads
MathJax, and ctm-stack.js finds it there and does not start its own. The text of a question, of a feedback and of a learner reaches MathJax through values
that the build cannot see (`{@s@}` of a question variable, the learner's own words), so it must not be able to write a link that runs script, an id,
a class, a style or an attribute into the page, wherever it sits: in a paragraph, in a <pre> or <code> that carries a class that MathJax processes,
in a text that this component set or that the page typeset itself.

No Maxima and no Quarto here: the page holds a card's frame (`.ctm-stack`) and the component's two entry points for text on a page (CTMStackSetAuthorHTML and
CTMStackTypeset). The test runs in the browsers that CI names:

    CTM_STACK_BROWSER=chromium python -m pytest -q tests/tex_safety_browser.py

MathJax comes from the CDN of the pages, or from CTM_STACK_MATHJAX_DIR (a folder holding the es5/ tree of mathjax@3.2.2) in an offline run.
"""
import functools
import json
import os
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import shutil
import threading

import pytest
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
# The test needs a browser that the caller names (CI runs it once per browser, after the browsers are installed); without one it is skipped.
pytestmark = pytest.mark.skipif(not os.environ.get('CTM_STACK_BROWSER'), reason='set CTM_STACK_BROWSER to chromium, firefox or webkit')
MATHJAX_DIR = os.environ.get('CTM_STACK_MATHJAX_DIR')
MATHJAX = '/__mathjax/es5/tex-chtml-full.js' if MATHJAX_DIR else 'https://cdn.jsdelivr.net/npm/mathjax@3.2.2/es5/tex-chtml-full.js'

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


def page_html(config=''):
    # The page loads MathJax first, as Quarto's pages do, then the component. The page's own MathJax is the production one: tex-chtml-full, no ui/safe.
    return ('<!doctype html><html><head><meta charset="utf-8"><title>tex</title><script>window.__pwned = 0;%s</script>'
            '<script src="%s"></script><script src="ctm-stack.js"></script></head>'
            '<body><div id="outside"></div><div class="ctm-stack" id="card" data-mathjax="%s"><div id="host"></div></div></body></html>') % (config, MATHJAX, MATHJAX)


@pytest.fixture(scope='module')
def site(tmp_path_factory):
    folder = tmp_path_factory.mktemp('tex')
    shutil.copy(ROOT / '_extensions/ctm-stack/ctm-stack.js', folder / 'ctm-stack.js')
    (folder / 'plain.html').write_text(page_html())
    # A page that configures which classes MathJax processes and ignores, and which tags it skips (a <code> that it does typeset).
    (folder / 'configured.html').write_text(page_html(
        'window.MathJax = {tex: {inlineMath: [["\\\\(", "\\\\)"]]}, options: {processHtmlClass: "page_process|mathjax_process", ignoreHtmlClass: "page_ignore", skipHtmlTags: ["script", "style"]}};'))
    if MATHJAX_DIR:
        (folder / '__mathjax').symlink_to(Path(MATHJAX_DIR).resolve(), target_is_directory=True)
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(folder)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield httpd
    httpd.shutdown()


@pytest.fixture()
def opened(site):
    with sync_playwright() as pw:
        browser = getattr(pw, os.environ.get('CTM_STACK_BROWSER', 'chromium')).launch(headless=True)

        def open_page(name):
            page = browser.new_page()
            page.log = []
            page.on('console', lambda message: page.log.append('console %s: %s' % (message.type, message.text)))
            page.on('pageerror', lambda error: page.log.append('pageerror: %s' % error))
            page.goto('http://127.0.0.1:%d/%s.html' % (site.server_port, name), wait_until='load')
            page.wait_for_function('() => window.MathJax && MathJax.startup && MathJax.startup.promise && typeof MathJax.typesetPromise === "function" && typeof CTMStackTypeset === "function"', timeout=120000)
            page.evaluate('() => MathJax.startup.promise')
            return page
        yield open_page
        browser.close()


STATE = """() => {
  const card = document.getElementById('card');
  const links = [...card.querySelectorAll('a')];
  const written = [...card.querySelectorAll('mjx-container *')];
  return {
    javascriptLinks: [...document.querySelectorAll('a')].map(a => a.getAttribute('href') || '').filter(h => /^[\\s\\u0000-\\u001f\\u200b]*javascript:/i.test(h)),
    links: links.length,
    // The ids that the page's own scripts define later, and any id that MathJax wrote for a command of an author.
    ids: [...card.querySelectorAll('mjx-container [id]')].map(e => e.id).filter(id => !/^mjx-/.test(id)),
    clobbered: ['AIFeedback', 'MatrixInput', 'MathExerciseRuntime', 'loadPyodide'].filter(name => document.getElementById(name)),
    styles: written.map(e => e.getAttribute('style') || '').filter(v => /url\\(|border|background/i.test(v)),
    classes: written.map(e => e.getAttribute('class') || '').filter(v => /stack-|ctm-/i.test(v)),
    data: written.flatMap(e => [...e.attributes].map(a => a.name)).filter(n => /^data-(?!mjx|latex)/i.test(n)),
    forged: card.querySelectorAll('.stack-answer, [class~="stack-answer"], mjx-container .stack-answer').length,
    math: card.querySelectorAll('mjx-container').length,
    pwned: window.__pwned || 0,
  };
}"""


def click_every_link(page):
    page.wait_for_timeout(200)
    for index in range(page.locator('#card a').count()):
        try:
            page.locator('#card a').nth(index).click(timeout=2000, no_wait_after=True)
        except Exception:
            pass
    page.wait_for_timeout(300)


def assert_clean(page, state, what):
    clicked = page.evaluate('() => window.__pwned || 0')
    assert state['javascriptLinks'] == [] and state['pwned'] == 0 and clicked == 0, (what, state, page.log[-10:])
    assert state['ids'] == [] and state['clobbered'] == [] and state['styles'] == [] and state['classes'] == [] and state['data'] == [] and state['forged'] == 0, (what, state)


def test_the_page_has_the_production_mathjax_without_ui_safe(opened):
    page = opened('plain')
    # The premise of the other tests: this MathJax writes what TeX asks it to write, outside a card.
    unsafe = page.evaluate('''async () => {
      const node = await MathJax.tex2chtmlPromise('\\\\href{javascript:window.__pwned=9}{a}');
      return [...node.querySelectorAll('a')].map(a => a.getAttribute('href'));
    }''')
    assert unsafe == ['javascript:window.__pwned=9'], unsafe
    assert page.evaluate('() => !!(MathJax.version && /^3\\./.test(MathJax.version))')


@pytest.mark.parametrize('name', ['plain', 'configured'])
@pytest.mark.parametrize('command', COMMANDS)
def test_a_value_that_holds_a_command_writes_nothing_into_the_page(opened, name, command):
    page = opened(name)
    scenarios = {
        # a paragraph of the text, set the way the card sets author text
        'paragraph': ('<p id="s">\\(' + command + '\\) \\(' + OKAY + '\\)</p>', None),
        # a <pre> and a <code> that carry the class that MathJax processes (the default one and the ones that the page configures)
        'pre-default': ('<pre class="mathjax_process">\\(' + command + '\\)</pre><p>\\(' + OKAY + '\\)</p>', None),
        'pre-tex2jax': ('<pre class="tex2jax_process">\\(' + command + '\\)</pre>', None),
        'code-page': ('<code class="page_process">\\(' + command + '\\)</code>', None),
        'code-upper': ('<code class="MathJax_Process">\\(' + command + '\\)</code>', None),
        'code-plain': ('<code>\\(' + command + '\\)</code>', None),
        'display': ('<div>\\[' + command + '\\]</div>', None),
        'feedback': ('<span class="stack-answer ok" data-name="ans1">\\(' + command + '\\)</span>', {'feedback': True}),
        'split': ('<p>\\(\\hre<!-- c -->f{javascript:window.__pwned=7}{x}\\) \\(\\h<wbr>ref{javascript:window.__pwned=8}{y}\\)</p>', None),
    }
    for label, (html, options) in scenarios.items():
        page.evaluate('([html, options]) => { const t = document.getElementById("host"); CTMStackSetAuthorHTML(t, html, options || undefined); return CTMStackTypeset(document.getElementById("card")); }', [html, options])
        click_every_link(page)
        assert_clean(page, page.evaluate(STATE), (name, label, command))
    assert page.evaluate(STATE)['math'] >= 1


def test_text_that_the_page_typesets_itself_gets_the_same_limits(opened):
    # The card's text is inserted without the component's own steps (the markup is the page's) and the page's MathJax typesets the card: the filters on
    # its TeX input jax are what limits the commands.
    page = opened('plain')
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
      return [...node.querySelectorAll('a')].map(a => a.getAttribute('href'));
    }''')
    assert outside == ['https://example.org/'], outside


def test_text_that_a_learner_types_and_a_card_writes_as_text(opened):
    page = opened('plain')
    page.evaluate('''([commands]) => {
      const host = document.getElementById('host');
      host.replaceChildren();
      for (const command of commands) { const p = document.createElement('p'); p.textContent = 'You wrote \\\\(' + command + '\\\\) and \\\\(x\\\\)'; host.appendChild(p); }
      return CTMStackTypeset(document.getElementById('card'));
    }''', [COMMANDS])
    click_every_link(page)
    assert_clean(page, page.evaluate(STATE), 'learner text')


def test_the_clean_up_removes_the_classes_that_steer_mathjax_and_the_card(opened):
    page = opened('configured')
    out = page.evaluate('''() => {
      const clean = (html, options) => { const box = document.createElement('div'); box.innerHTML = CTMStackSanitize(html, options); return box.firstElementChild; };
      const a = clean('<pre class="mathjax_process TeX2jax_ignore page_process page_ignore keep mjx-container MathJax_x stack-result ctm-card">x</pre>');
      const b = clean('<span class="stack-answer stack-choice other" data-name="ans1" data-choice="radio" data-matrix-spec="{}" data-k="v">x</span>');
      const c = clean('<span class="stack-answer stack-choice other" data-name="ans1" data-choice="radio" data-matrix-spec="{}" data-k="v">x</span>', {feedback: true});
      const d = clean('<div class="stack-comment">x</div>');
      return [a.getAttribute('class'), b.getAttribute('class') + '|' + b.getAttribute('data-name') + '|' + b.getAttribute('data-k'),
        c.getAttribute('class') + '|' + c.getAttribute('data-name') + '|' + c.getAttribute('data-choice') + '|' + c.getAttribute('data-k'), d.getAttribute('class')];
    }''')
    assert out == ['keep', 'stack-answer stack-choice other|ans1|v', 'other|null|null|v', 'stack-comment'], out
