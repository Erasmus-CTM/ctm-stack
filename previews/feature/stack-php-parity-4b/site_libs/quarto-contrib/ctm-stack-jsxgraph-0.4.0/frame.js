// SPDX-License-Identifier: AGPL-3.0-or-later
// The board side of a STACK JSXGraph block. It runs inside the sandboxed frame
// `board.html` (sandbox="allow-scripts", no allow-same-origin): an opaque origin
// that cannot reach the question page. The page sends the author's code and the
// bound inputs as data by postMessage; this file runs that code with the
// pinned JSXGraph and STACK's binding library, and sends input values back.
// The question page (host.js) validates every message it receives.
(function (scope) {
  'use strict';
  const PROTOCOL = 'ctm-stack-jsxgraph', VERSION = 1;
  const NAME = /^[A-Za-z][A-Za-z0-9_]{0,63}$/;
  const REFERENCE = /^[A-Za-z_$][A-Za-z0-9_$]{0,63}$/;
  const RESERVED = new Set(['stack_js', 'stack_jxg', 'JXG', 'divid', 'BOARDID', 'arguments', 'eval']);
  const MAX_VALUE = 32768, MAX_CODE = 200000, MAX_INPUTS = 32;
  const plain = value => value !== null && typeof value === 'object' && !Array.isArray(value);
  const instanceId = scope.crypto && scope.crypto.randomUUID ? scope.crypto.randomUUID()
    : Date.now().toString(36) + '-' + Math.random().toString(36).slice(2);
  const parent = scope.parent;
  let generation = null, started = false, timer = null;
  const mirrors = new Map(), known = new Map(), revisions = new Map();
  let allowed = new Set(), applying = false;

  function post(data) { parent.postMessage({protocol: PROTOCOL, version: VERSION, instanceId, generation, ...data}, '*'); }
  function showError(message) {
    const text = String(message && message.message || message).slice(0, 2000);
    let target = scope.document.querySelector('.ctm-stack-jsxgraph-error');
    if (!target) {
      target = scope.document.createElement('pre');
      target.className = 'ctm-stack-jsxgraph-error';
      target.setAttribute('role', 'alert');
      scope.document.body.appendChild(target);
    }
    target.textContent = text;
    post({type: 'error', message: text});
  }
  function name(value) {
    if (typeof value !== 'string' || !NAME.test(value) || !allowed.has(value)) throw new Error('STACK input is not bound to this board: ' + String(value).slice(0, 64));
    return value;
  }
  function mirror(input) {
    input = name(input);
    if (mirrors.has(input)) return mirrors.get(input);
    const element = scope.document.createElement('input');
    element.type = 'hidden';
    element.id = input;
    element.value = known.get(input) || '';
    // STACK's bindings read these from the input they are given.
    element.dataset.stackInputDecimalSeparator = '.';
    element.dataset.stackInputListSeparator = ',';
    scope.document.body.appendChild(element);
    mirrors.set(input, element);
    element.addEventListener('change', () => {
      if (applying) return;
      const value = element.value;
      if (typeof value !== 'string' || value.length > MAX_VALUE) { showError('The graphical response is longer than the input allows.'); return; }
      if (known.get(input) === value) return;
      known.set(input, value);
      post({type: 'set-input', name: input, value, revision: revisions.get(input)});
    });
    return element;
  }
  function apply(inputs) {
    for (const input of allowed) {
      const row = inputs[input];
      if (!plain(row) || typeof row.value !== 'string' || row.value.length > MAX_VALUE || !Number.isSafeInteger(row.revision)) continue;
      revisions.set(input, row.revision);
      if (known.get(input) === row.value) continue;
      known.set(input, row.value);
      const element = mirrors.get(input);
      if (element && element.value !== row.value) {
        applying = true;
        try { element.value = row.value; element.dispatchEvent(new Event('change')); } finally { applying = false; }
      }
    }
  }
  const stack_js = Object.freeze({
    // The subset of STACK-JS that boards need. Anything else is a build error.
    request_access_to_input: async function (input) { return mirror(input).id; },
    get_input_metadata: function (input) {
      mirror(input);
      return {inputType: 'algebraic', decimalSeparator: '.', listSeparator: ','};
    },
    display_error: showError,
  });

  function start(data) {
    if (started) return;
    if (typeof data.generation !== 'string' || data.generation.length > 128 ||
        typeof data.code !== 'string' || data.code.length > MAX_CODE || !plain(data.refs) || !plain(data.inputs)) return;
    const inputs = Object.keys(data.refs);
    const refs = inputs.map(input => data.refs[input]);
    if (inputs.length > MAX_INPUTS || !inputs.every(input => NAME.test(input) && plain(data.inputs[input])) ||
        !refs.every(ref => typeof ref === 'string' && REFERENCE.test(ref) && !RESERVED.has(ref)) || new Set(refs).size !== refs.length) return;
    started = true;
    clearInterval(timer);
    generation = data.generation;
    allowed = new Set(inputs);
    apply(data.inputs);
    run(data.code, inputs, refs).then(() => post({type: 'ready'}), error => showError(error));
  }
  async function run(code, inputs, refs) {
    if (!scope.JXG || !scope.stack_jxg) throw new Error('JSXGraph did not load.');
    // STACK runs the block's code after the promises of its input references.
    const body = '"use strict";var divid="jxgbox";var BOARDID=divid;\n' + code;
    let author;
    try { author = new Function('stack_js', 'stack_jxg', 'JXG', ...refs, body); }
    catch (error) { throw new Error('The graph code has a syntax error: ' + error.message); }
    const ids = await Promise.all(inputs.map(input => stack_js.request_access_to_input(input, true)));
    try { author(stack_js, scope.stack_jxg, scope.JXG, ...ids); }
    catch (error) { throw new Error('The graph code failed: ' + (error && error.message || error)); }
  }

  scope.addEventListener('message', event => {
    const data = event.data;
    if (event.source !== parent || !plain(data) || data.protocol !== PROTOCOL || data.version !== VERSION || data.instanceId !== instanceId) return;
    if (data.type === 'init') start(data);
    else if (!started || data.generation !== generation) return;
    else if (data.type === 'state' && plain(data.inputs)) apply(data.inputs);
    else if (data.type === 'flush' && typeof data.requestId === 'string' && data.requestId.length <= 128) {
      // Every change was posted when it happened, so replying now orders this
      // answer after them.
      post({type: 'flushed', requestId: data.requestId});
    }
  });
  scope.addEventListener('error', event => showError(event.message || 'The graph code failed.'));
  scope.addEventListener('unhandledrejection', event => showError(event.reason || 'The graph code failed.'));
  // The frame announces itself until the page answers with the board's data.
  const waiting = Date.now();
  timer = setInterval(() => {
    if (Date.now() - waiting > 15000) { clearInterval(timer); showError('The graph did not connect to its question.'); return; }
    post({type: 'hello'});
  }, 250);
  post({type: 'hello'});
})(window);
