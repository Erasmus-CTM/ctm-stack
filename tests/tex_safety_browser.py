"""TeX of questions and learners on a page whose MathJax is the page's own: MathJax tex-chtml-full (no ui/safe) loaded before this component.

This is what Quarto's `html-math-method: mathjax` gives (the site's own `_quarto.yml` and tests/fixtures/browser/_quarto.yml use it): the page loads
MathJax, and ctm-stack.js finds it there and does not start its own. The text of a question, of a feedback and of a learner reaches MathJax through values
that the build cannot see (`{@s@}` of a question variable, the learner's own words), so it must not be able to write a link that runs script, an id,
a class, a style or an attribute into the page, wherever it sits: in a paragraph, in a <pre> or <code> that carries a class that MathJax processes,
in a text that this component set or that the page typeset itself.

No Maxima and no Quarto here: the page holds a card's frame (`.ctm-stack`) and the component's entry points for text on a page (CTMStackSetAuthorHTML,
CTMStackTypeset, CTMStackSanitize and CTMStackMathGuard, which exist only on a page that sets window.CTMStackTestHooks before the script, as these pages do).
It also covers what a card holds when the page is loaded (the first typesetting of the page's own MathJax), the macros that a card defines (which must not
change the page's formulas) and the clean-up's treatment of the card's own places. The test runs in the browsers that CI names:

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


# Text that is in a card when the page is loaded, which the page's own MathJax finds when it typesets the page (the build writes none, but the filters must hold
# whatever the page does): commands that write into the page, a macro that it defines, and ordinary math.
STATIC = (r'<p id="static">\(\href{javascript:window.__pwned=21}{CLICK}\) \(\cssId{AIFeedback}{ID}\) \(\def\pi{\text{HACKEDPI}}x\) \(x^2\)</p>'
          r'<pre class="mathjax_process">\(\href{javascript:window.__pwned=22}{PRE}\)</pre>')


def page_html(config='', hooks=True, card_class='ctm-stack', host='', defer=False):
    # The page loads MathJax first, as Quarto's pages do, then the component. The page's own MathJax is the production one: tex-chtml-full, no ui/safe.
    # The page's own math (#outside) is what the macros of a card must not change.
    return ('<!doctype html><html><head><meta charset="utf-8"><title>tex</title><script>window.__pwned = 0;%s%s</script>'
            '<script %ssrc="%s"></script></head>'
            '<body><p id="outside">\\(\\pi\\) \\(\\alpha\\) \\(\\frac{1}{2}\\)</p>'
            '<div class="%s" id="card" data-mathjax="%s"><div id="host">%s</div></div>'
            '<div class="ctm-stack" id="card2" data-mathjax="%s"><div id="host2"></div></div>'
            '<script src="ctm-stack.js"></script></body></html>') % ('window.CTMStackTestHooks = true;' if hooks else '', config, 'defer ' if defer else '', MATHJAX, card_class, MATHJAX, host, MATHJAX)


def card_html(identifier, backend, question_html):
    """A card as the build writes it (ctm-stack.lua): its frame, a prompt that says it needs JavaScript, and its data; the stubs below stand in for ctm-libs."""
    payload = {'version': 2, 'id': identifier, 'common': {'inputs': [{'name': 'ans'}], 'renderMode': 'run'}, 'backend': {'question': {}},
               'variants': [{'n': 1, 'id': 'v1', 'hash': 'h1', 'display': {'question_html': question_html}, 'plan': {}}], 'review': False}
    data = json.dumps(payload).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    return ('<section class="ctm-stack tex2jax_ignore mathjax_ignore" id="%s" data-stack-id="%s" data-backend="%s" data-lang="en" data-stop-after="5" data-mathjax="%s">'
            '<div class="stack-toolbar"><span class="stack-variant-number"></span><button type="button" class="stack-new-variant">New</button><span class="stack-variant-approval"></span></div>'
            '<div class="stack-prompt stack-question"><p class="stack-pending">This question needs JavaScript.</p></div>'
            '<div class="stack-actions"><button type="button" class="stack-validate">V</button><button type="button" class="stack-check" disabled>C</button></div>'
            '<div class="stack-result" aria-live="polite"></div><div class="stack-generalfeedback" hidden></div>'
            '<script type="application/json" class="ctm-stack-data">%s</script></section>') % (identifier, identifier, backend, MATHJAX, data)


def cards_page():
    # Card a names a backend that the page does not describe, so its setup throws; card b is fine. Both hold hostile author text in their data.
    hostile = ('<p id="aq">A <img src="x" onerror="window.__pwned=41"> <span class="stack-answer stack-matrix" data-name="ans" data-matrix-spec="{">m</span></p>'
               '<input class="stack-answer" data-name="ans">')
    fine = '<p id="bq">B \\(x^2\\) \\(\\href{javascript:window.__pwned=42}{CLICK}\\) \\(\\def\\pi{\\text{HACKEDPI}}x\\)</p><input class="stack-answer" data-name="ans">'
    descriptor = '<script type="application/json" class="ctm-stack-backend" data-backend="stub">{"id":"stub","version":"1","adapter":"stub.js","requires":{"isolation":false}}</script>'
    return ('<!doctype html><html><head><meta charset="utf-8"><title>cards</title><script>window.__pwned = 0; window.CTMLocales = {format: function (component, key) { return key; }};</script>'
            '<script src="%s"></script></head><body><p id="outside">\\(\\pi\\)</p>%s%s%s<script src="ctm-stack.js"></script></body></html>') % (
        MATHJAX, descriptor, card_html('a', 'missing', hostile), card_html('b', 'stub', fine))


@pytest.fixture(scope='module')
def site(tmp_path_factory):
    folder = tmp_path_factory.mktemp('tex')
    shutil.copy(ROOT / '_extensions/ctm-stack/ctm-stack.js', folder / 'ctm-stack.js')
    (folder / 'plain.html').write_text(page_html())
    # A page that configures which classes MathJax processes and ignores, and which tags it skips (a <code> that it does typeset).
    (folder / 'configured.html').write_text(page_html(
        'window.MathJax = {tex: {inlineMath: [["\\\\(", "\\\\)"]]}, options: {processHtmlClass: "page_process|mathjax_process", ignoreHtmlClass: "page_ignore", skipHtmlTags: ["script", "style"]}};'))
    # Text that is in the card at load, in a page that MathJax typesets by itself when it is ready: the card holds back (the class that the build gives it),
    # a page that gives no such class, and a page whose MathJax is configured with other class names (so the class is no help and the filters are what holds).
    (folder / 'static.html').write_text(page_html(card_class='ctm-stack tex2jax_ignore mathjax_ignore', host=STATIC))
    (folder / 'static-bare.html').write_text(page_html(host=STATIC))
    (folder / 'static-configured.html').write_text(page_html(
        'window.MathJax = {tex: {inlineMath: [["\\\\(", "\\\\)"]]}, options: {processHtmlClass: "page_process", ignoreHtmlClass: "page_ignore"}};',
        card_class='ctm-stack tex2jax_ignore mathjax_ignore', host=STATIC))
    # MathJax loaded with `defer` (newer Quarto does): its script runs after the component's, which finds the page's configuration object only.
    (folder / 'static-deferred.html').write_text(page_html('window.MathJax = {tex: {inlineMath: [["\\\\(", "\\\\)"]]}};', host=STATIC, defer=True))
    (folder / 'static-deferred-configured.html').write_text(page_html(
        'window.MathJax = {tex: {inlineMath: [["\\\\(", "\\\\)"]]}, options: {processHtmlClass: "page_process", ignoreHtmlClass: "page_ignore"}};',
        card_class='ctm-stack tex2jax_ignore mathjax_ignore', host=STATIC, defer=True))
    (folder / 'nohooks.html').write_text(page_html(hooks=False))
    (folder / 'cards.html').write_text(cards_page())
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

        def open_page(name, hooks=True):
            page = browser.new_page()
            page.log = []
            page.on('console', lambda message: page.log.append('console %s: %s' % (message.type, message.text)))
            page.on('pageerror', lambda error: page.log.append('pageerror: %s' % error))
            page.goto('http://127.0.0.1:%d/%s.html' % (site.server_port, name), wait_until='load')
            page.wait_for_function('() => window.MathJax && MathJax.startup && MathJax.startup.promise && typeof MathJax.typesetPromise === "function"'
                                   + (' && typeof CTMStackTypeset === "function"' if hooks else ''), timeout=120000)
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
    out = page.evaluate("""() => {
      const clean = (html, options) => { const box = document.createElement('div'); box.innerHTML = CTMStackSanitize(html, options); return box.firstElementChild; };
      const places = {places: {inputs: ['ans1']}};
      const a = clean('<pre class="mathjax_process TeX2jax_ignore page_process page_ignore keep mjx-container MathJax_x stack-result ctm-card">x</pre>');
      // Without the places of the question, and in the feedback of a tree, none of the card's own classes and data survives.
      const html = '<span class="stack-answer stack-choice other" data-name="ans1" data-choice="radio" data-matrix-spec="{}" data-k="v">x</span>';
      const b = clean(html), c = clean(html, {feedback: true}), d = clean('<div class="stack-comment">x</div>');
      // The question text keeps the places that the build writes (the tag, the classes and the data of each, naming an input of the question).
      const kept = ['<input class="stack-answer" data-name="ans1" aria-label="Answer ans1" size="15" autocomplete="off">',
        '<select class="stack-answer stack-choice" data-choice="dropdown" data-name="ans1"><option value="1">x</option></select>',
        '<div class="stack-answer stack-choice" data-choice="radio" data-name="ans1" role="radiogroup"><div class="option"><label><input type="radio" value="1"> <span class="stack-choice-label">x</span></label></div></div>',
        '<span class="stack-answer stack-matrix" data-name="ans1" data-matrix-spec="{&quot;name&quot;:&quot;ans1&quot;}" role="group"></span>',
        '<span class="stack-validation" data-name="ans1" aria-live="polite"></span>', '<span class="stack-feedback" data-name="prt1"></span>'];
      const keptAs = kept.map(text => { const e = clean(text, places); return [/stack-/.test(e.className), e.hasAttribute('data-name'), /stack-/.test(clean(text).className), clean(text).hasAttribute('data-name')].join(); });
      // Not what an author writes that is not that: a specification that is not readable, one for another name, another name, another tag, a label outside a choice,
      // and the data of the card's own element.
      const forged = ['<span class="stack-answer stack-matrix" data-name="ans1" data-matrix-spec="{">m</span>', '<span class="stack-answer stack-matrix" data-name="zz" data-matrix-spec="{&quot;name&quot;:&quot;zz&quot;}">m</span>',
        '<span class="stack-answer stack-matrix" data-name="ans1" data-matrix-spec="{&quot;name&quot;:&quot;other&quot;}">m</span>', '<div class="stack-answer" data-name="ans1">d</div>', '<input class="stack-answer" data-name="nope">',
        '<span class="stack-answer stack-choice" data-choice="radio" data-name="ans1">s</span>', '<span class="stack-validation other" data-name="ans1">v</span>', '<b class="stack-choice-label">l</b>'].map(text => {
        const e = clean(text, places); return [e.getAttribute('class'), e.getAttribute('data-name'), e.getAttribute('data-choice'), e.getAttribute('data-matrix-spec')].join('|'); });
      const card = clean('<p class="x" data-ctm-id="a" data-stack-id="b" data-backend="maxima" data-ai-feedback-x="1" data-validation="x" data-mathjax="x" data-lang="x" data-keep="1">p</p>', places);
      return [a.getAttribute('class'), b.getAttribute('class') + '|' + b.getAttribute('data-name') + '|' + b.getAttribute('data-k'),
        c.getAttribute('class') + '|' + c.getAttribute('data-name') + '|' + c.getAttribute('data-choice') + '|' + c.getAttribute('data-k'), d.getAttribute('class'), keptAs, forged,
        [...card.getAttributeNames()].join()];
    }""")
    assert out[:4] == ['keep', 'other|null|v', 'other|null|null|v', 'stack-comment'], out
    assert out[4] == ['true,true,false,false'] * 6, out
    # class|data-name|data-choice|data-matrix-spec of each: nothing of a place is left (the validation's own other class stays)
    assert out[5] == ['|||'] * 6 + ['other|||', '|||'], out
    assert out[6] == 'class,data-keep', out


def test_the_exported_clean_up_neutralises_tex_too(opened):
    page = opened('plain')
    out = page.evaluate("() => CTMStackSanitize('<p>\\\\(\\\\href{javascript:window.__pwned=1}{x}\\\\) \\\\(\\\\def\\\\pi{y}\\\\) \\\\(x\\\\)</p>')")
    assert '\\href' not in out and '\\def' not in out and '\\​href' in out and '\\​def' in out and '\\(x\\)' in out, out


def test_the_test_entry_points_exist_only_on_a_page_that_asks_for_them(opened):
    page = opened('nohooks', hooks=False)
    assert page.evaluate('() => [typeof CTMStackSanitize, typeof CTMStackSetAuthorHTML, typeof CTMStackTypeset, typeof CTMStackMathGuard]') == ['undefined'] * 4
    assert page.evaluate('() => window.CTMStackTestHooks === undefined')


@pytest.mark.parametrize('name', ['static', 'static-bare', 'static-configured', 'static-deferred', 'static-deferred-configured'])
def test_text_that_a_card_holds_when_the_page_is_loaded_is_limited_in_the_first_typesetting(opened, name):
    # MathJax typesets the page by itself when it is ready, and the card holds raw TeX (the build writes none, but whatever the page does): the filters
    # went into the page's MathJax when the component's script ran, before that typesetting, so nothing that the card holds writes into the page.
    page = opened(name)
    page.evaluate('() => MathJax.startup.promise')
    click_every_link(page)
    state = page.evaluate(STATE)
    assert_clean(page, state, (name, 'first typesetting'))
    if name == 'static':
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


MACROS = [r'\def\pi{\text{HACKEDPI}}', r'\gdef\pi{\text{HACKEDPI}}', r'\edef\pi{\text{HACKEDPI}}', r'\xdef\pi{\text{HACKEDPI}}', r'\let\pi\alpha', r'\newcommand{\pi}{\text{HACKEDPI}}',
          r'\renewcommand{\pi}{\text{HACKEDPI}}', r'\providecommand{\R}{\text{HACKEDR}}', r'\DeclareMathOperator{\pi}{HACKEDPI}', r'\global\def\pi{\text{HACKEDPI}}',
          r'\begingroup\gdef\pi{\text{HACKEDPI}}\endgroup', r'\newenvironment{matrix}{\text{HACKEDENV}}{}', r'\renewenvironment{matrix}{\text{HACKEDENV}}{}',
          r'\futurelet\pi\alpha\beta', r'\def\x{HACKEDX}\x', r'\newcommand{\x}{HACKEDX}\x']


@pytest.mark.parametrize('name', ['plain', 'configured'])
def test_a_macro_that_a_card_defines_does_not_change_the_math_of_the_page(opened, name):
    page = opened(name)
    for macro in MACROS:
        page.evaluate('([html]) => { CTMStackSetAuthorHTML(document.getElementById("host"), html); return CTMStackTypeset(document.getElementById("card")); }',
                      ['<p>\\(' + macro + ' x\\) \\(\\pi\\)</p>'])
        # Another card, and the page's own formulas, typeset after the definition.
        page.evaluate("""async () => {
          CTMStackSetAuthorHTML(document.getElementById('host2'), '<p>\\\\(\\\\pi\\\\) \\\\(\\\\x\\\\) \\\\(\\\\R\\\\)</p>');
          await CTMStackTypeset(document.getElementById('card2'));
          const outside = document.getElementById('outside');
          MathJax.typesetClear([outside]);
          outside.innerHTML = '\\\\(\\\\pi\\\\) \\\\(\\\\alpha\\\\) \\\\(\\\\frac{1}{2}\\\\)';
          await MathJax.typesetPromise([outside]);
        }""")
        after = page.evaluate('() => [document.getElementById("outside").innerText, document.getElementById("card2").innerText, document.getElementById("card").innerText]')
        # (The card's own text shows what was written, as text: the definition is not made. The other card and the page must not show it.)
        assert 'HACKED' not in after[0] + after[1], (name, macro, after)


def test_a_card_that_cannot_start_is_an_error_state_and_the_other_cards_start(opened):
    page = opened('cards', hooks=False)
    # Card b is set up and typeset although card a (before it on the page) throws while it is set up; card a is an error state with none of its text.
    page.locator('#b .stack-prompt mjx-container').first.wait_for(timeout=60000)
    assert page.evaluate('() => document.getElementById("b").querySelector(".stack-answer[data-name=ans]") !== null')
    assert page.evaluate('() => document.getElementById("a").querySelector(".stack-result").dataset.state') == 'error'
    assert page.evaluate('() => document.querySelector("#a .stack-prompt").textContent.trim()') == ''
    assert page.evaluate('() => [...document.querySelectorAll("#a button")].every(b => b.disabled)')
    assert page.evaluate('() => document.querySelectorAll("#a img, #a .stack-matrix, #a [onerror]").length') == 0
    # Nothing of either card wrote into the page: no link that runs script, no macro of the page changed.
    assert page.evaluate('() => window.__pwned') == 0
    assert page.evaluate('() => [...document.querySelectorAll("a")].filter(a => /^\\s*javascript:/i.test(a.getAttribute("href") || "")).length') == 0
    page.evaluate('async () => { const outside = document.getElementById("outside"); MathJax.typesetClear([outside]); outside.innerHTML = "\\\\(\\\\pi\\\\)"; await MathJax.typesetPromise([outside]); }')
    assert 'HACKED' not in page.evaluate('() => document.getElementById("outside").innerText')
