"""Temporary diagnostics: why MathJax 4 does not start in WebKit (to be removed)."""
import functools, json, os, sys, threading, time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from playwright.sync_api import sync_playwright

URL = 'https://cdn.jsdelivr.net/npm/mathjax@4/tex-chtml.js'
PAGES = {
    'defer': '<script defer="" src="%s" type="text/javascript"></script>' % URL,
    'plain': '<script src="%s"></script>' % URL,
    'async': '<script async src="%s"></script>' % URL,
    'mj3': '<script src="https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-chtml-full.js"></script>',
}


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def run(pw, name, page_name, mode, wait):
    folder = Path(__file__).resolve().parent / '_diag_site'
    folder.mkdir(exist_ok=True)
    (folder / 'a.html').write_text('<!doctype html><html><head><meta charset="utf-8"><title>d</title>%s</head><body><p>\\(x\\)</p></body></html>' % PAGES[page_name])
    httpd = ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(folder)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    browser = getattr(pw, name).launch(headless=True)
    context = browser.new_context(service_workers='block')
    page = context.new_page()
    log = []
    t0 = time.time()
    stamp = lambda: '%5.1f' % (time.time() - t0)
    page.on('console', lambda m: log.append('%s console %s: %s' % (stamp(), m.type, m.text[:300])))
    page.on('pageerror', lambda e: log.append('%s pageerror: %s' % (stamp(), str(e)[:300])))
    page.on('requestfailed', lambda r: log.append('%s REQUESTFAILED %s %s' % (stamp(), r.url[:160], r.failure)))
    page.on('response', lambda r: log.append('%s RESPONSE %s %s %s' % (stamp(), r.status, r.url[:160], dict((k, v) for k, v in r.headers.items() if k in ('content-type', 'content-encoding', 'cache-control', 'location', 'access-control-allow-origin')))))
    page.on('request', lambda r: log.append('%s REQUEST %s' % (stamp(), r.url[:160])))
    if mode == 'continue':
        page.route('**/*', lambda route: route.continue_())
    elif mode == 'fetch':
        def fulfill(route):
            try:
                response = route.fetch()
                route.fulfill(response=response)
            except Exception as error:
                log.append('%s FETCHERROR %s %s' % (stamp(), route.request.url[:120], str(error)[:200]))
                route.abort()
        page.route('**/*', fulfill)
    print('=== %s / %s / route %s (%s %s)' % (name, page_name, mode, browser.browser_type.name, browser.version))
    try:
        page.goto('http://127.0.0.1:%d/a.html' % httpd.server_port, wait_until='load', timeout=60000)
        log.append('%s LOADED' % stamp())
    except Exception as error:
        log.append('%s GOTO ERROR %s' % (stamp(), str(error)[:200]))
    page.wait_for_timeout(wait * 1000)
    state = page.evaluate('''() => ({readyState: document.readyState, type: typeof window.MathJax, version: window.MathJax && MathJax.version,
      keys: window.MathJax ? Object.keys(MathJax).slice(0, 20) : null, startup: !!(window.MathJax && MathJax.startup), promise: !!(window.MathJax && MathJax.startup && MathJax.startup.promise),
      scripts: [...document.scripts].map(s => s.src), resources: performance.getEntriesByType('resource').map(e => [e.name.slice(0, 100), e.responseStatus, e.transferSize, e.initiatorType])})''')
    print(json.dumps(state))
    print('\n'.join(log[:60]))
    # The same file read by the page itself, and run
    probe = page.evaluate('''async (url) => {
      const out = {};
      try { const r = await fetch(url); out.status = r.status; out.type = r.headers.get('content-type'); out.url = r.url; const text = await r.text(); out.length = text.length;
        try { (0, eval)(text); out.eval = 'ok ' + typeof window.MathJax + ' ' + (window.MathJax && MathJax.version); } catch (error) { out.eval = 'ERROR ' + error + ' ' + String(error.stack).slice(0, 400); } }
      catch (error) { out.fetch = 'ERROR ' + error; }
      return out; }''', URL)
    print('in-page fetch + eval:', json.dumps(probe))
    browser.close()
    httpd.shutdown()


if __name__ == '__main__':
    with sync_playwright() as pw:
        for name in sys.argv[1:]:
            for page_name, mode in [('defer', 'none'), ('defer', 'continue'), ('defer', 'fetch'), ('plain', 'continue'), ('async', 'continue'), ('mj3', 'continue')]:
                try:
                    run(pw, name, page_name, mode, 15)
                except Exception as error:
                    print('DIAG ERROR', name, page_name, mode, str(error)[:300])
