"""The real controller against a future backend; no CAS or provider substitute."""
import json
import os
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

import ctm_parts

ROOT = Path(__file__).resolve().parents[1]


# Pages open with service workers blocked, as in ctm-libs' own browser tests: ctm-libs'
# runtime reloads a standalone page once when its cross-origin-isolation service worker
# becomes ready, which would race these interactions.

def browser_for(pw):
    name = os.getenv('CTM_STACK_BROWSER', 'chromium')
    options = {'headless': True}
    if name == 'chromium' and os.getenv('STACK_SYMPY_CHROMIUM'):
        options['executable_path'] = os.environ['STACK_SYMPY_CHROMIUM']
    return getattr(pw, name).launch(**options)


def mount(page, behavior='valid', *, stop_after=20, store=False, variants=1, changed_hash=False, radio=False, backend='future-backend'):
    field = '<input class="stack-answer" data-name="a">'
    if radio:
        field = (r'<div class="stack-answer stack-choice" data-choice="radio" data-name="a">'
                 r'<div class="option"><label><input type="radio" value="1">'
                 r'<span class="stack-choice-label">\(x^{2} + 3\)</span></label></div></div>')
    validation = '<span class="stack-validation" data-name="a"></span>'
    inputs = field + validation
    places = [{'start': 0, 'end': len(field), 'kind': 'input', 'name': 'a'}, {'start': len(field), 'end': len(inputs), 'kind': 'validation', 'name': 'a'}]
    data = {'version': 2, 'id': 'future-card', 'common': {'inputs': [{'name': 'a'}], 'qtests': [], 'checker': None},
            'backend': {'id': backend, 'question': {'opaque': 'question'}},
            'variants': [{'n': 7, 'id': 'seed=9', 'hash': '0123456789abcdef',
                          'display': {'question_html': inputs, 'question_places': places}, 'plan': {'opaque': 'plan'}}], 'review': False}
    if radio:
        data['common']['inputs'][0]['type'] = 'radio'
    if variants>1:
        import copy
        data['variants']=[dict(copy.deepcopy(data['variants'][0]),n=i+1,id='seed='+str(i+1),hash=('changed' if changed_hash else 'stable')+str(i+1)) for i in range(variants)]
    descriptor = {'id': backend, 'version': 'test', 'adapter': 'future-adapter.js', 'requires': {'isolation': False}}
    if behavior == 'warm':
        descriptor['warm'] = True
    page.set_content(f'<script type="application/json" class="ctm-stack-backend" data-backend="{backend}">'
        + json.dumps(descriptor) + f'</script><section class="ctm-stack" data-stack-id="future-card" data-backend="{backend}" '
        + 'data-lang="en" data-ctm-id="future-card" data-ctm-source="0123456789abcdef" data-stop-after="' + str(stop_after) + '">'
        + '<div class="stack-toolbar"><span class="stack-variant-number"></span><button class="stack-new-variant">New variant</button><span class="stack-variant-approval"></span></div><div class="stack-prompt">' + inputs + '</div><div class="stack-actions">'
        + '<button class="stack-validate">Validate</button><button class="stack-check" disabled>Check</button></div>'
        + '<div class="stack-result"></div><script type="application/json" class="ctm-stack-data">'
        + json.dumps(data) + '</script></section>')
    for file in ['ctm-locale.js', 'common.js', 'ctm-stack.js']:
        page.add_script_tag(path=str(ctm_parts.CTM_LIBS / 'locales' / file))
    page.evaluate('''({behavior, store, backend}) => {
      if (behavior === 'warm') document.querySelector('.ctm-stack').hidden = true;
      window.probe = {warm: [], requests: [], restarts: 0, stops: 0, results: [], clears: 0};
      window.mainPyodide = {publishedSentinel: true};
      // A MathJax 3 as the card requires it (its TeX input jax has the filter lists that the component puts its limits on) that typesets nothing.
      const jax = {name: 'TeX', preFilters: {add() {}}, postFilters: {add() {}}, parseOptions: {handlers: {map: new Map()}, options: {}, packageData: new Map(), tags: {}}};
      window.MathJax = {version: '3.2.2', startup: {promise: Promise.resolve(), document: {inputJax: [jax]}}, typesetPromise: async () => {}, typesetClear: () => {}};
      window.MathExerciseRuntime = {loadScript: async () => {}};
      window.CTMStackAdapters = {[backend]: () => ({
        isolationRequired: false, start: async () => {if(behavior==='startup-pending')await new Promise(resolve=>{probe.ready=resolve;});},
        warm: async request => probe.warm.push(request.reason),
        prefetch: async () => probe.warm.push('prefetch'),
        request: async request => {
          probe.requests.push(request);
          if (behavior === 'pending' || behavior === 'startup-pending') return new Promise(resolve => { probe.finish = resolve; });
          if (behavior === 'author' || behavior === 'runtime') return {ok:false,error:{kind:behavior,code:'controlled',message:'controlled failure'}};
          if (behavior === 'feedback-only' && request.type === 'grade') return {ok:true,result:{
            status:'graded',score:0,feedbackOnly:true,inputs:{a:{valid:true}},prts:{hint:{score:1,feedback:'Check the sign.'}}
          }};
          if (behavior === 'feedback-verify' && request.type === 'grade' && !request.verified.includes('a')) return {ok:true,result:{
            status:'graded',score:0,feedbackOnly:true,verify:true,inputs:{a:{valid:true,state:'valid'}},
            prts:{hint:{score:1,feedback:''}},unattempted:['mark']
          }};
          if (behavior === 'by-answer') {
            // `x+` is invalid, `x+2` earns half the marks, any other answer full marks; a Maxima card first shows how it read a new answer.
            const answer = request.answers.a;
            if (answer === 'x+') return {ok:true,result:{status:'invalid',score:0,inputs:{a:{valid:false,feedback:'The answer ends with an operator.'}},prts:{}}};
            if (request.type === 'validate') return {ok:true,result:{status:'valid',inputs:{a:{valid:true,latex:answer}}}};
            if (backend === 'maxima' && !request.verified.includes('a')) return {ok:true,result:{
              status:'graded',score:0,feedbackOnly:true,verify:true,inputs:{a:{valid:true,state:'valid',latex:answer}},prts:{},unattempted:['prt1']}};
            const score = answer === 'x+2' ? 0.5 : 1;
            return {ok:true,result:{status:'graded',score,inputs:{a:{valid:true,latex:answer}},
              prts:{prt1:{score,feedback:score < 1 ? 'Expand the second bracket too.' : 'Well done.'}}}};
          }
          return {ok:true,result:{status:request.type === 'grade' ? 'graded' : 'valid',score:1,inputs:{a:{valid:true,latex:request.answers.a}},prts:{}}};
        },
        stop: async () => { probe.stops++; probe.finish({ok:false,error:{kind:'runtime',code:'interrupt',message:'interrupted'}}); return {restarted:false}; },
        restart: async () => { probe.restarts++; behavior='valid'; }
      })};
      if (store===true) window.CTMStore = {register: options => {
        probe.storeOptions=options;
        return {restore:()=>{},changed:()=>{},flush:()=>{},result:value=>probe.results.push(value)};
      }};
    }''', {'behavior': behavior, 'store': store, 'backend': backend})
    if store=='real':
        page.add_script_tag(path=str(ctm_parts.CTM_LIBS/'ui/ctm-store.js'))
        page.add_script_tag(path=str(ctm_parts.CTM_LIBS/'ui/variants.js'))
    # Serve exact production bytes through a local route, with a real script URL.
    page.route('https://ctm.test/ctm-stack.js', lambda route: route.fulfill(content_type='application/javascript',
        body=(ROOT / '_extensions/ctm-stack/ctm-stack.js').read_text()))
    page.add_script_tag(url='https://ctm.test/ctm-stack.js')


def test_a_hidden_card_waits_for_view_or_focus_before_downloading():
    with sync_playwright() as pw:
        browser = browser_for(pw)
        try:
            page = browser.new_page(service_workers="block")
            page.clock.install()
            mount(page, behavior='warm')
            card = page.locator('.ctm-stack')
            page.clock.run_for(10000)
            assert page.evaluate('probe.warm') == []
            card.evaluate('card => card.hidden=false')
            page.wait_for_function("probe.warm.includes('view')")
            card.locator('.stack-answer').focus()
            page.wait_for_function("probe.warm.includes('focus')")
        finally:
            browser.close()


def test_future_backend_opaque_plans_and_store_result():
    with sync_playwright() as pw:
        browser = browser_for(pw)
        try:
            page = browser.new_page(service_workers="block")
            mount(page, store=True)
            page.locator('.stack-answer').fill('x+1')
            page.locator('.stack-validate').click()
            page.locator('.stack-result[data-state=valid]').wait_for()
            page.locator('.stack-check').click()
            page.locator('.stack-result[data-state=correct]').wait_for()
            requests = page.evaluate('probe.requests')
            assert [item['type'] for item in requests] == ['validate', 'grade']
            assert all(item['question'] == {'opaque': 'question'} and item['variant'] == {'opaque': 'plan'} for item in requests)
            assert all(item['answers'] == {'a': 'x+1'} for item in requests)
            assert page.evaluate('probe.results') == [{'score': 1, 'status': 'correct', 'variant': {'n': 7, 'id': 'seed=9', 'hash': '0123456789abcdef'}}]
            assert page.evaluate('probe.storeOptions.read()') == {'answers': {'a': 'x+1'}, 'matrices': {}}
            assert page.locator('.stack-answer').get_attribute('aria-describedby')
        finally:
            browser.close()


def test_feedback_only_shows_the_hint_without_displaying_or_saving_a_mark():
    with sync_playwright() as pw:
        browser = browser_for(pw)
        try:
            page = browser.new_page(service_workers="block")
            mount(page, behavior='feedback-only', store=True)
            page.locator('.stack-answer').fill('x+1')
            page.locator('.stack-validate').click()
            page.locator('.stack-result[data-state=valid]').wait_for()
            page.locator('.stack-check').click()
            page.locator('.stack-result[data-state=feedback] .stack-prt-feedback').wait_for()
            assert page.locator('.stack-result').inner_text().strip() == 'Check the sign.'
            assert page.locator('.stack-verdict').count() == 0
            assert page.evaluate('probe.results') == []
            assert page.evaluate('probe.storeOptions.read()')['answers'] == {'a': 'x+1'}
        finally:
            browser.close()


def test_feedback_only_prompts_for_verification_before_showing_or_saving_a_mark():
    with sync_playwright() as pw:
        browser = browser_for(pw)
        try:
            page = browser.new_page(service_workers="block")
            mount(page, behavior='feedback-verify', store=True, backend='maxima')
            page.locator('.stack-answer').fill('x+1')
            page.locator('.stack-check').click()
            page.locator('.stack-result[data-state=feedback] .stack-verdict').wait_for(timeout=5000)
            assert 'Check again' in page.locator('.stack-result').inner_text()
            assert page.evaluate('probe.results') == []
            page.locator('.stack-check').click()
            page.locator('.stack-result[data-state=correct]').wait_for(timeout=5000)
            assert page.evaluate('probe.requests.map(r => r.verified)') == [[], ['a']]
            assert page.evaluate('probe.results.map(r => r.status)') == ['correct']
        finally:
            browser.close()


def result_lines(page):
    """The paragraphs and blocks of the card's result box, in the order the learner reads them."""
    return page.evaluate("[...document.querySelector('.stack-result').children].map(el => el.className + ': ' + el.textContent.trim())")


@pytest.mark.parametrize('backend', ['future-backend', 'maxima'])
def test_an_invalid_answer_then_a_partial_mark_each_replace_what_was_shown(backend):
    # With Validate (SymPy and other backends) and with Check alone (Maxima, which first shows how it read a new answer): the message of
    # the invalid answer is shown and marked, then gone once the corrected answer is checked; the partial mark comes with its feedback, after
    # the verdict, and is the only result saved.
    native = backend == 'maxima'
    with sync_playwright() as pw:
        browser = browser_for(pw)
        try:
            page = browser.new_page(service_workers="block")
            mount(page, behavior='by-answer', store=True, backend=backend)
            answer, validation, check = page.locator('.stack-answer'), page.locator('.stack-validation'), page.locator('.stack-check')
            answer.fill('x+')
            page.locator('.stack-check' if native else '.stack-validate').click()
            page.locator('.stack-result[data-state=invalid]').wait_for(timeout=5000)
            assert result_lines(page) == ['stack-verdict: ' + ('Check the input and try again.' if native else
                                                               'Please correct the marked input and validate again.')]
            assert validation.inner_text() == ('This answer is invalid. ' if native else '') + 'The answer ends with an operator.'
            assert validation.get_attribute('data-state') == 'invalid' and answer.get_attribute('aria-invalid') == 'true'
            assert check.is_enabled() == native  # with Validate, Check waits for a valid answer
            answer.fill('x+2')
            if native:
                check.click()
                page.locator('.stack-result[data-state=feedback] .stack-verdict').wait_for(timeout=5000)
                assert 'Check again' in page.locator('.stack-result').inner_text()
            else:
                page.locator('.stack-validate').click()
                page.locator('.stack-result[data-state=valid]').wait_for(timeout=5000)
                assert check.is_enabled()
            assert answer.get_attribute('aria-invalid') == 'false' and 'operator' not in validation.inner_text()
            check.click()
            page.locator('.stack-result[data-state=retry] .stack-prt-feedback').wait_for(timeout=5000)
            assert result_lines(page) == ['stack-verdict: Partially correct (50%).', 'stack-prt-feedback: Expand the second bracket too.']
            assert 'operator' not in page.locator('.ctm-stack').inner_text()
            assert validation.get_attribute('data-state') == 'valid' and answer.get_attribute('aria-invalid') == 'false'
            requests = page.evaluate('probe.requests.map(r => [r.type, r.answers.a])')
            assert requests == ([['grade', 'x+'], ['grade', 'x+2'], ['grade', 'x+2']] if native else
                                [['validate', 'x+'], ['validate', 'x+2'], ['grade', 'x+2']])
            if native:
                assert page.evaluate('probe.requests.map(r => r.verified)') == [[], [], ['a']]
            # The invalid check of a Maxima card is saved as invalid; the reading of the corrected answer (feedback only) is not saved.
            saved = [(item['status'], item['score']) for item in page.evaluate('probe.results')]
            assert saved == ([('invalid', 0), ('partial', 0.5)] if native else [('partial', 0.5)])
        finally:
            browser.close()


def test_a_reload_after_a_revised_mark_restores_the_revised_answer_and_its_mark():
    with sync_playwright() as pw:
        browser = browser_for(pw)
        try:
            page = browser.new_page(service_workers="block")
            page.route('https://ctm.test/', lambda route: route.fulfill(body='<html></html>', content_type='text/html'))
            page.goto('https://ctm.test/')
            mount(page, behavior='by-answer', store='real')
            card = page.locator('.ctm-stack')
            record = ("() => Object.values(localStorage).map(s => {try{return JSON.parse(s)}catch(e){return null}})"
                      ".find(r => r && r.component === 'ctm-stack' && r.inputs)")
            for text, state, score in [('x+2', 'retry', 0.5), ('x^2+3*x+2', 'correct', 1)]:
                card.locator('.stack-answer').fill(text)
                card.locator('.stack-validate').click()
                card.locator('.stack-result[data-state=valid]').wait_for(timeout=5000)
                card.locator('.stack-check').click()
                card.locator(f'.stack-result[data-state={state}]').wait_for(timeout=5000)
                page.wait_for_function(f"(() => {{ const r = ({record})(); return r && r.result && r.result.score === {score}; }})()")
            saved = page.evaluate(record)
            assert saved['inputs']['answers'] == {'a': 'x^2+3*x+2'} and saved['result']['score'] == 1
            page.goto('https://ctm.test/')
            mount(page, behavior='by-answer', store='real')
            # The revised answer is back, with its mark kept in the record; the page asks for a fresh check before showing a mark.
            assert card.locator('.stack-answer').input_value() == 'x^2+3*x+2'
            assert page.evaluate(record)['result']['score'] == 1
            assert card.locator('.stack-check').is_disabled() and card.locator('.stack-result').inner_text().strip() == ''
            card.locator('.stack-validate').click()
            card.locator('.stack-result[data-state=valid]').wait_for(timeout=5000)
            card.locator('.stack-check').click()
            card.locator('.stack-result[data-state=correct]').wait_for(timeout=5000)
            assert page.evaluate('probe.requests.map(r => [r.type, r.answers.a])') == [['validate', 'x^2+3*x+2'], ['grade', 'x^2+3*x+2']]
        finally:
            browser.close()


def test_author_failure_keeps_session_and_runtime_failure_can_retry():
    with sync_playwright() as pw:
        browser = browser_for(pw)
        try:
            page = browser.new_page(service_workers="block")
            for kind in ['author', 'runtime']:
                mount(page, behavior=kind)
                page.locator('.stack-answer').fill('keep me')
                page.locator('.stack-validate').click()
                page.locator('.stack-result[data-state=error]').wait_for()
                assert page.locator('.stack-answer').input_value() == 'keep me'
                assert page.evaluate('probe.restarts') == 0
                assert page.locator('.stack-retry').count() == (kind == 'runtime')
                if kind == 'runtime':
                    page.locator('.stack-retry').click()
                    page.locator('.stack-result[data-state=valid]').wait_for()
                    assert page.evaluate('probe.restarts') == 1
        finally:
            browser.close()


def test_stop_routes_to_adapter_and_keeps_the_published_runtime():
    with sync_playwright() as pw:
        browser = browser_for(pw)
        try:
            page = browser.new_page(service_workers="block")
            mount(page, behavior='pending', stop_after=.01)
            page.locator('.stack-answer').fill('keep me')
            page.locator('.stack-validate').click()
            page.locator('.stack-stop').click()
            page.locator('.stack-result[data-state=error]').wait_for()
            assert page.locator('.stack-result').inner_text() == 'Stopped.'
            assert page.locator('.stack-answer').input_value() == 'keep me'
            assert page.evaluate('probe.stops') == 1
            assert page.evaluate('probe.restarts') == 0
            assert page.evaluate('mainPyodide.publishedSentinel') is True
        finally:
            browser.close()


def test_sympy_adapter_scopes_shared_stop_to_its_private_proxy():
    with sync_playwright() as pw:
        browser = browser_for(pw)
        try:
            page = browser.new_page(service_workers="block")
            for isolated in [False, True]:
                page.goto('about:blank')
                page.add_script_tag(path=str(ctm_parts.CTM_LIBS / 'runtime/pyodide-runtime.js'))
                page.add_script_tag(path=str(ROOT / '_extensions/ctm-stack/backends/sympy.js'))
                result = page.evaluate('''async isolated => {
                  Object.defineProperty(window,'crossOriginIsolated',{value:isolated,configurable:true});
                  const published={published:true}; window.mainPyodide=published;
                  const p={starts:[],restarts:0,interrupts:0,loaded:[],calls:[]};
                  window.CTMCheckersStack={marker:true};
                  MathExerciseRuntime.ensureCheckers=async(py,stack)=>{if(!stack.marker)throw Error('wrong part');};
                  MathExerciseRuntime.callCheckers=async(py,name,request)=>{p.calls.push({name,request});return JSON.stringify({ok:true,result:{status:'valid'}});};
                  window.CTMWorker={start:async options=>{
                    p.starts.push([options.publish,options.page]);
                    const py={loadPackage:async name=>p.loaded.push(name),interruptBuffer:isolated?new Int32Array(1):null,
                      interrupt:()=>{p.interrupts++;},clearInterrupt:()=>{},whenIdle:async()=>{},
                      restart:()=>{p.restarts++;const next=CTMWorker.start(options);options.onRestart(next);return next;}};
                    return py;
                  }};
                  const adapter=CTMStackAdapters.sympy();await adapter.start();
                  const before=await adapter.request({type:'validate',question:{opaque:1},variant:{opaque:2},answers:{a:'x'}});
                  const stopped=await adapter.stop('unit stop');await adapter.start();
                  return {...p,stopped,publishedUnchanged:mainPyodide===published,before};
                }''', isolated)
                assert result['publishedUnchanged'] is True
                assert result['starts'] == [[False, False]] * (1 if isolated else 2)
                assert result['interrupts'] == int(isolated)
                assert result['restarts'] == int(not isolated)
                assert result['stopped'] == {'restarted': not isolated}
                assert result['calls'] == [{'name': 'stack.validate', 'request': {'question': {'opaque': 1}, 'variant': {'opaque': 2}, 'answers': {'a': 'x'}}}]
        finally:
            browser.close()


def test_sympy_late_failed_startup_cannot_replace_the_retry_session():
    with sync_playwright() as pw:
        browser = browser_for(pw)
        try:
            page = browser.new_page(service_workers="block")
            page.add_script_tag(path=str(ROOT / '_extensions/ctm-stack/backends/sympy.js'))
            result = page.evaluate('''async () => {
              let finish, calls=0; const released=[];
              window.CTMCheckersStack={};
              window.MathExerciseRuntime={loadTimeout:20,ensureCheckers:async()=>{},callCheckers:async py=>JSON.stringify({ok:true,result:py.id})};
              window.CTMWorker={start:async()=>{
                const id=++calls;return {id,loadPackage:async()=>{if(id===1)await new Promise(resolve=>{finish=resolve;});},terminate:()=>released.push(id)};
              }};
              const adapter=CTMStackAdapters.sympy();let code;
              try {await adapter.start();}catch(error){code=error.code;}
              MathExerciseRuntime.loadTimeout=1000;
              await adapter.start();finish();await new Promise(resolve=>setTimeout(resolve,0));
              const reply=await adapter.request({type:'validate',question:{},variant:{},answers:{}});
              return {code,calls,released,reply};
            }''')
            assert result['code'] == 'pyodide-timeout'
            assert result['calls'] == 2
            assert result['released'] and set(result['released']) == {1}
            assert result['reply'] == {'ok': True, 'result': 2}
        finally:
            browser.close()


def test_loading_does_not_consume_the_calculation_stop_clock():
    with sync_playwright() as pw:
        browser = browser_for(pw)
        try:
            page = browser.new_page(service_workers="block")
            mount(page, behavior='startup-pending', stop_after=.01)
            page.locator('.stack-answer').fill('x')
            page.locator('.stack-validate').click()
            page.wait_for_function('typeof probe.ready === "function"')
            page.wait_for_timeout(50)
            assert page.locator('.stack-stop').count() == 0
            assert page.evaluate('probe.requests.length') == 0
            page.evaluate('probe.ready()')
            page.locator('.stack-stop').wait_for()
            page.locator('.stack-stop').click()
            page.locator('.stack-result[data-state=error]').wait_for()
        finally:
            browser.close()


def test_superseded_queued_request_never_reaches_a_backend():
    with sync_playwright() as pw:
        browser = browser_for(pw)
        try:
            page = browser.new_page(service_workers="block")
            mount(page, behavior='pending')
            answer = page.locator('.stack-answer')
            answer.fill('first')
            page.locator('.stack-validate').click()
            page.wait_for_function('probe.requests.length === 1')
            for value in ['superseded', 'latest']:
                answer.fill(value)
                page.locator('.stack-validate').dispatch_event('click')
            page.evaluate("probe.finish({ok:true,result:{status:'valid',inputs:{a:{valid:true,latex:'first'}}}})")
            page.wait_for_function('probe.requests.length === 2')
            assert [item['answers']['a'] for item in page.evaluate('probe.requests')] == ['first', 'latest']
            page.evaluate("probe.finish({ok:true,result:{status:'valid',inputs:{a:{valid:true,latex:'latest'}}}})")
            page.locator('.stack-result[data-state=valid]').wait_for()
            assert 'latest' in page.locator('.stack-validation').inner_text()
            assert page.locator('.stack-check').is_enabled()
        finally:
            browser.close()


def test_real_store_variant_rotation_confirmation_restore_and_changed_content():
    with sync_playwright() as pw:
        browser=browser_for(pw)
        try:
            page=browser.new_page(service_workers="block")
            page.route('https://ctm.test/',lambda route:route.fulfill(body='<html></html>',content_type='text/html'))
            page.goto('https://ctm.test/')
            mount(page,store='real',variants=3)
            card=page.locator('.ctm-stack')
            first=card.get_attribute('data-stack-variant-id')
            card.locator('.stack-answer').fill('saved answer')
            page.wait_for_timeout(350)
            page.once('dialog',lambda dialog:dialog.dismiss())
            assert card.locator('.stack-actions .stack-new-variant').is_visible()
            card.locator('.stack-new-variant').click()
            assert card.get_attribute('data-stack-variant-id')==first
            assert card.locator('.stack-answer').input_value()=='saved answer'
            page.once('dialog',lambda dialog:dialog.accept())
            card.locator('.stack-new-variant').click()
            second=card.get_attribute('data-stack-variant-id')
            assert second!=first and card.locator('.stack-answer').input_value()==''
            card.locator('.stack-new-variant').click()
            third=card.get_attribute('data-stack-variant-id')
            assert third not in (first,second)
            card.locator('.stack-answer').fill('keep this old answer')
            page.wait_for_timeout(350)
            page.goto('https://ctm.test/')
            mount(page,store='real',variants=3)
            assert card.get_attribute('data-stack-variant-id')==third
            assert card.locator('.stack-answer').input_value()=='keep this old answer'
            page.goto('https://ctm.test/')
            mount(page,store='real',variants=3,changed_hash=True)
            assert card.locator('.stack-answer').input_value()==''
            card.locator('.stack-withdrawn summary').click()
            assert 'keep this old answer' in card.locator('.stack-withdrawn').inner_text()
            card.locator('.stack-new-variant').click()
            assert card.locator('.stack-withdrawn').count()==0
            card.locator('.stack-answer').fill('previous version')
            page.wait_for_timeout(350)
            page.goto('https://ctm.test/')
            mount(page, store='real')
            assert card.locator('.stack-withdrawn').count() == 1
            assert card.locator('.stack-new-variant').is_visible()
            page.evaluate('CTMStore.clearPage()')
            assert card.locator('.stack-withdrawn').count() == 0
            assert card.locator('.stack-new-variant').is_hidden()
            assert card.locator('.stack-new-variant').is_disabled()
        finally:browser.close()


def test_export_keeps_the_choice_label_before_typesetting():
    with sync_playwright() as pw:
        browser = browser_for(pw)
        try:
            page = browser.new_page(service_workers='block')
            mount(page, store=True, radio=True)
            page.locator('.stack-choice input').check()
            page.locator('.stack-choice-label').evaluate("label => label.textContent = 'x2 + 3'")
            item = page.evaluate('probe.storeOptions.exportItem()')
            assert item['title'] == 'future-card'
            assert item['parts'][0]['text'] == r'\(x^{2} + 3\)'
        finally:
            browser.close()


def test_graph_sync_failure_does_not_grade_previous_input():
    with sync_playwright() as pw:
        browser = browser_for(pw)
        try:
            page = browser.new_page(service_workers="block")
            mount(page, store=True)
            page.locator('.stack-answer').fill('x+1')
            page.locator('.stack-validate').click()
            page.locator('.stack-result[data-state=valid]').wait_for()
            page.evaluate("""() => {
                const graph = document.createElement('div');
                graph.className = 'stack-jsxgraph';
                document.querySelector('.stack-prompt').append(graph);
                window.CTMStackBoards = {flush: async () => false};
            }""")
            page.locator('.stack-check').click()
            page.locator('.stack-result[data-state=error]').wait_for()
            assert page.evaluate('probe.requests.length') == 1
            assert page.evaluate('probe.results') == []
            page.evaluate('CTMStackBoards.flush = async () => true')
            page.locator('.stack-check').click()
            page.locator('.stack-result[data-state=correct]').wait_for()
            assert page.evaluate('probe.requests.length') == 2
        finally:
            browser.close()


def test_reset_invalidates_the_saved_grade_without_changing_variant():
    with sync_playwright() as pw:
        browser = browser_for(pw)
        try:
            page = browser.new_page(service_workers="block")
            page.route('https://ctm.test/', lambda route: route.fulfill(body='<html></html>', content_type='text/html'))
            page.goto('https://ctm.test/')
            mount(page, store='real', variants=3)
            card = page.locator('.ctm-stack')
            variant = card.get_attribute('data-stack-variant-id')
            card.locator('.stack-answer').fill('x+1')
            card.locator('.stack-validate').click()
            card.locator('.stack-result[data-state=valid]').wait_for()
            card.locator('.stack-check').click()
            card.locator('.stack-result[data-state=correct]').wait_for()
            record = "() => Object.values(localStorage).map(s => {try{return JSON.parse(s)}catch(e){return null}}).find(r => r && r.component === 'ctm-stack' && r.inputs)"
            assert page.evaluate(record)['result']['score'] == 1
            card.locator('.stack-reset').click()
            assert card.locator('.stack-answer').input_value() == ''
            saved = page.evaluate(record)
            assert saved is None or 'result' not in saved
            page.goto('https://ctm.test/')
            mount(page, store='real', variants=3)
            assert card.get_attribute('data-stack-variant-id') == variant
            assert card.locator('.stack-answer').input_value() == ''
        finally:
            browser.close()


def retry_card(name):
    field='<input class="stack-answer" data-name="a">'
    validation='<span class="stack-validation" data-name="a"></span>'
    html=field+validation
    places=[dict(start=0,end=len(field),kind='input',name='a'),dict(start=len(field),end=len(html),kind='validation',name='a')]
    payload={'version':2,'id':name,'common':{'inputs':[{'name':'a'}],'qtests':[],'checker':None},
             'backend':{'id':'sympy','question':{'name':name}},'review':False,
             'variants':[{'n':1,'id':'seed=1','hash':'0123456789abcdef','plan':{'id':name},
                          'display':{'question_html':html,'question_places':places}}]}
    return f'''<section class="ctm-stack" data-stack-id="{name}" data-backend="sympy" data-lang="en" data-stop-after="20">
      <div class="stack-prompt">{html}</div><div class="stack-actions">
      <button class="stack-validate">Validate</button><button class="stack-check" disabled>Check</button></div>
      <div class="stack-result"></div><script type="application/json" class="ctm-stack-data">{json.dumps(payload)}</script></section>'''


def test_retry_waits_for_the_other_cards_grade():
    with sync_playwright() as pw:
        browser = browser_for(pw)
        try:
            p=browser.new_page(service_workers='block')
            p.set_default_timeout(5000)
            errors=[]
            p.on('pageerror',lambda error:errors.append(str(error)))
            p.set_content('''<script type="application/json" class="ctm-stack-backend" data-backend="sympy">
             {"id":"sympy","version":"test","adapter":"backends/sympy.js","requires":{"isolation":false}}</script>'''+retry_card('one')+retry_card('two'))
            for f in ('ctm-locale.js','common.js','ctm-stack.js'):
                p.add_script_tag(path=str(ctm_parts.CTM_LIBS/'locales'/f))
            p.add_script_tag(path=str(ROOT/'_extensions/ctm-stack/backends/sympy.js'))
            p.evaluate("""() => {
              const jax={name:'TeX',preFilters:{add(){}},postFilters:{add(){}},
                 parseOptions:{handlers:{map:new Map()},options:{},packageData:new Map(),tags:{}}};
              window.MathJax={version:'3.2.2',startup:{promise:Promise.resolve(),document:{inputJax:[jax]}},
                typesetPromise:async()=>{},typesetClear:()=>{}};
              window.seen=[];window.CTMCheckersStack={};
              window.CTMWorker={start:async opts=>({
                loadPackage:async()=>{},terminate(){},
                restart(reason){
                  seen.push('restart');
                  if(this.cancel)this.cancel();
                  const ready=CTMWorker.start(opts);
                  opts.onRestart(ready);
                  return ready;
                }
              })};
              window.MathExerciseRuntime={loadTimeout:5000,loadScript:async()=>{},ensureCheckers:async()=>{},
                callCheckers:async(py,op,payload)=>{
                  const id=payload.question.name;
                  seen.push(id+' '+op);
                  if(id==='one'&&seen.length===1)throw new Error('transient failure');
                  if(id==='two'&&op==='stack.grade'){
                    await new Promise((resolve,reject)=>{
                      py.cancel=()=>reject(new Error('another card restarted this worker'));
                      window.complete=()=>{py.cancel=null;seen.push('two finished');resolve();};
                    });
                  }
                  return {ok:true,result:{status:op==='stack.grade'?'graded':'valid',score:1,
                    inputs:{a:{valid:true,latex:payload.answers.a}},prts:{}}};
                }};
            }""")
            p.route('https://ctm.test/ctm-stack.js',lambda r:r.fulfill(content_type='application/javascript',body=(ROOT/'_extensions/ctm-stack/ctm-stack.js').read_text()))
            p.add_script_tag(url='https://ctm.test/ctm-stack.js')
            a,b=[p.locator('.ctm-stack').nth(i) for i in range(2)]
            a.locator('.stack-answer').fill('1')
            a.locator('.stack-validate').click()
            a.locator('.stack-result[data-state=error]').wait_for()
            b.locator('.stack-answer').fill('2')
            b.locator('.stack-validate').click()
            b.locator('.stack-result[data-state=valid]').wait_for()
            b.locator('.stack-check').click()
            p.wait_for_function('!!window.complete')
            a.locator('.stack-retry').click()
            p.evaluate('complete()')
            a.locator('.stack-result[data-state=valid]').wait_for()
            data=p.evaluate("""()=>({seen,cards:[...document.querySelectorAll('.stack-result')].map(el=>[el.dataset.state,el.textContent])})""")
            assert not errors, errors
            assert data['cards'][1][0]=='correct', data
            assert data['seen'].count('two stack.grade')==1
            assert data['seen'].index('two finished')<data['seen'].index('one stack.validate',1)
        finally:
            browser.close()
