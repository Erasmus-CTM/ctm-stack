// SPDX-License-Identifier: AGPL-3.0-or-later
// The question-page side of STACK JSXGraph blocks. The build leaves a
// `.stack-jsxgraph` placeholder in the question text, holding the board's code
// as data. When the placeholder nears the viewport this file loads the one
// shared frame document (board.html) in an iframe with sandbox="allow-scripts"
// (no allow-same-origin: the board cannot reach this page), sends the code and
// the bound inputs by postMessage, and copies the board's input changes into
// the card's text inputs. Everything it receives from a board is untrusted
// and validated: source window, protocol, instance, generation, input names
// and sizes. It never runs board code and never inserts board text as HTML.
(function (scope) {
  'use strict';
  const PROTOCOL = 'ctm-stack-jsxgraph', VERSION = 1;
  const NAME = /^[A-Za-z][A-Za-z0-9_]{0,63}$/;
  const LENGTH = /^(?:\d+|\d*\.\d+)(?:px|em|rem|%|vw|vh|cm|mm|in|pt|pc|ch|ex|vmin|vmax)$/;
  const RATIO = /^\d{1,4}(?:\.\d{1,4})?(?:\s*\/\s*\d{1,4}(?:\.\d{1,4})?)?$/;
  const MAX_VALUE = 32768, MAX_CODE = 200000, MAX_INPUTS = 32, MAX_MESSAGES_PER_SECOND = 2000;
  const boardURL = new URL('board.html', document.currentScript.src).href;
  const plain = value => value !== null && typeof value === 'object' && !Array.isArray(value);
  const boards = new Set(), cards = new WeakMap();
  let applying = false, visible = null;
  const nonce = () => scope.crypto && scope.crypto.randomUUID ? scope.crypto.randomUUID()
    : Date.now().toString(36) + '-' + Math.random().toString(36).slice(2);

  function parseSpec(holder) {
    const script = holder.querySelector('script.stack-jsxgraph-code');
    const spec = JSON.parse(script.textContent);
    const inputs = Object.keys(spec.refs || {});
    if (!plain(spec) || spec.version !== 1 || typeof spec.code !== 'string' || spec.code.length > MAX_CODE || !plain(spec.refs) ||
        inputs.length > MAX_INPUTS || !inputs.every(name => NAME.test(name) && typeof spec.refs[name] === 'string') ||
        ![spec.width, spec.height].every(value => value === null || LENGTH.test(value)) ||
        !(spec.aspect === null || typeof spec.aspect === 'string' && RATIO.test(spec.aspect))) throw new Error('Invalid graph description');
    return spec;
  }

  // The frame document is one file for the whole site. The page fetches it
  // once and gives it to each frame as `srcdoc`: a frame navigated by URL would
  // be refused on a page that the ctm-libs service worker has made
  // cross-origin isolated (its response carries no embedder policy), while a
  // srcdoc document inherits the page's policy. Script and style addresses are
  // made absolute first, so no base URL is needed.
  let template = null;
  function loadTemplate() {
    if (!template) {
      template = scope.fetch(boardURL).then(response => {
        if (!response.ok) throw new Error('The graph frame could not be loaded (HTTP ' + response.status + ').');
        return response.text();
      }).then(text => {
        const document = new scope.DOMParser().parseFromString(text, 'text/html');
        for (const node of document.querySelectorAll('script[src], link[href]')) {
          const attribute = node.hasAttribute('src') ? 'src' : 'href';
          const address = new URL(node.getAttribute(attribute), boardURL);
          if (address.origin !== new URL(boardURL).origin) throw new Error('The graph frame must load its files from this site.');
          node.setAttribute(attribute, address.href);
        }
        // The frame may run scripts of this site and the author's code, and
        // nothing else: no network, no forms, no nested frames.
        const origin = new URL(boardURL).origin;
        const policy = scope.document.createElement('meta');
        policy.httpEquiv = 'Content-Security-Policy';
        policy.content = "default-src 'none'; script-src " + origin + " 'unsafe-eval'; style-src " + origin +
          " 'unsafe-inline'; img-src " + origin + " data: blob:; font-src " + origin + " data:; connect-src 'none'; " +
          "form-action 'none'; base-uri 'none'; frame-src 'none'; object-src 'none'";
        document.head.insertBefore(policy, document.head.firstChild);
        return '<!doctype html>\n' + document.documentElement.outerHTML;
      });
      template.catch(() => { template = null; });
    }
    return template;
  }

  class Board {
    constructor(card, holder) {
      this.card = card; this.holder = holder; this.frame = null; this.error = null;
      this.instanceId = null; this.generation = nonce(); this.ready = false; this.dirty = false;
      this.revisions = new Map(); this.posted = new Map(); this.flushes = new Map();
      this.window = 0; this.count = 0; this.loads = 0;
      this.spec = parseSpec(holder);
      this.names = Object.keys(this.spec.refs);
      this.names.forEach(name => this.revisions.set(name, 0));
    }
    input(name) {
      const found = Array.from(this.card.querySelectorAll('.stack-answer[data-name]')).filter(item => item.dataset.name === name);
      if (found.length !== 1 || found[0].tagName !== 'INPUT') throw new Error('The graph needs the text input ' + name + '.');
      return found[0];
    }
    snapshot() {
      return Object.fromEntries(this.names.map(name => {
        const value = this.input(name).value;
        if (value.length > MAX_VALUE) throw new Error('The answer is longer than a graph can take.');
        return [name, {value, revision: this.revisions.get(name)}];
      }));
    }
    post(data) {
      // Only while the frame is still its original document: after it navigates, nothing more is sent.
      if (this.frame && this.frame.contentWindow && this.instanceId && this.loads <= 1) {
        this.frame.contentWindow.postMessage({protocol: PROTOCOL, version: VERSION, instanceId: this.instanceId,
          generation: this.generation, ...data}, '*');
      }
    }
    mount() {
      if (this.frame || this.holder.dataset.mounted) return;
      this.holder.dataset.mounted = 'true';
      try { this.names.forEach(name => this.input(name)); }
      catch (error) { this.show(error.message); return; }
      const frame = scope.document.createElement('iframe');
      // The sandbox is the whole security boundary: scripts may run, but the
      // document has an opaque origin, so it cannot read this page, its
      // storage or cookies, or navigate it.
      frame.setAttribute('sandbox', 'allow-scripts');
      frame.setAttribute('referrerpolicy', 'no-referrer');
      frame.setAttribute('title', 'Interactive graph');
      frame.setAttribute('scrolling', 'no');
      frame.className = 'stack-jsxgraph-frame';
      const style = frame.style;
      style.border = '0'; style.maxWidth = '100%';
      style.width = this.spec.width || (this.spec.aspect ? '100%' : '500px');
      if (this.spec.aspect) style.aspectRatio = this.spec.aspect;
      if (this.spec.height || !this.spec.aspect) style.height = this.spec.height || '400px';
      this.frame = frame;
      this.holder.appendChild(frame);
      // The first load of the assigned document is the board; a second load means board code navigated the
      // frame. The frame is then removed and nothing more is posted to it.
      frame.addEventListener('load', () => {
        if (this.frame !== frame || !this.armed) return;
        if (++this.loads > 1) this.navigated();
      });
      loadTemplate().then(html => { if (this.frame === frame) { this.armed = true; this.loads = 0; frame.srcdoc = html; } },
        error => { if (this.frame === frame) this.show(error.message); });
    }
    navigated() {
      if (this.frame) { this.frame.remove(); this.frame = null; }
      for (const done of this.flushes.values()) done(false);
      this.flushes.clear();
      this.instanceId = null; this.ready = false; this.armed = false;
      delete this.holder.dataset.ready;
      this.show('The graph tried to leave its page and was removed.');
    }
    show(message) {
      if (!this.error) {
        this.error = scope.document.createElement('p');
        this.error.className = 'stack-jsxgraph-error';
        this.error.setAttribute('role', 'alert');
        this.holder.appendChild(this.error);
      }
      this.error.textContent = String(message).slice(0, 2000);
    }
    receive(data) {
      const now = Date.now();
      if (now - this.window > 1000) { this.window = now; this.count = 0; }
      if (++this.count > MAX_MESSAGES_PER_SECOND) return;
      if (data.type === 'hello') {
        // The first frame document of this mount identifies itself; a later
        // document (a navigation inside the frame) cannot take the board over.
        if (this.instanceId || typeof data.instanceId !== 'string' || data.instanceId.length > 128) return;
        this.instanceId = data.instanceId;
        try { this.post({type: 'init', code: this.spec.code, refs: this.spec.refs, inputs: this.snapshot()}); }
        catch (error) { this.show(error.message); }
        return;
      }
      if (data.instanceId !== this.instanceId || data.generation !== this.generation) return;
      if (data.type === 'ready') { this.ready = true; this.frame.dataset.ready = 'true'; this.holder.dataset.ready = 'true'; return; }
      if (data.type === 'error') {
        this.ready = false;
        for (const done of this.flushes.values()) done(false);
        this.flushes.clear();
        if (typeof data.message === 'string') this.show(data.message);
        return;
      }
      if (data.type === 'flushed') {
        const done = typeof data.requestId === 'string' ? this.flushes.get(data.requestId) : null;
        if (done) { this.flushes.delete(data.requestId); done(true); }
        return;
      }
      if (data.type !== 'set-input') return;
      const name = data.name;
      if (typeof name !== 'string' || !this.revisions.has(name) || typeof data.value !== 'string' || data.value.length > MAX_VALUE) return;
      // A typed edit made after the board last heard from this page wins.
      if (data.revision !== this.revisions.get(name)) { this.sync(); return; }
      let target;
      try { target = this.input(name); } catch (error) { this.show(error.message); return; }
      if (target.disabled || target.hasAttribute('readonly')) return;
      this.dirty = true;
      if (target.value === data.value) return;
      applying = true;
      try {
        target.value = data.value;
        target.dispatchEvent(new Event('input', {bubbles: true}));
        target.dispatchEvent(new Event('change', {bubbles: true}));
      } finally { applying = false; }
      this.posted.set(name, data.value);
    }
    sync() {
      if (!this.ready && !this.instanceId) return;
      try { this.post({type: 'state', inputs: this.snapshot()}); } catch (error) { this.show(error.message); }
    }
    typed(name) {
      this.dirty = true;
      this.revisions.set(name, this.revisions.get(name) + 1);
      this.sync();
    }
    flush() {
      // A display-only graph cannot change an answer. An answer-producing
      // graph must acknowledge its latest state before the card grades.
      if (!this.names.length) return Promise.resolve(true);
      if (!this.ready) { this.mount(); return Promise.resolve(false); }
      return new Promise(resolve => {
        const requestId = nonce(), timer = setTimeout(() => { this.flushes.delete(requestId); resolve(false); }, 2000);
        this.flushes.set(requestId, ok => { clearTimeout(timer); resolve(ok === true); });
        this.post({type: 'flush', requestId});
      });
    }
    dispose() {
      boards.delete(this);
      if (visible) visible.unobserve(this.holder);
      for (const done of this.flushes.values()) done(false);
      this.flushes.clear();
      if (this.frame) { this.frame.remove(); this.frame = null; }
      if (this.error) { this.error.remove(); this.error = null; }
      this.instanceId = null; this.ready = false;
    }
    reload() {
      for (const done of this.flushes.values()) done(false);
      this.flushes.clear();
      // A fresh frame document restores the author's initial geometry.
      if (this.frame) { this.frame.remove(); this.frame = null; }
      if (this.error) { this.error.remove(); this.error = null; }
      delete this.holder.dataset.mounted; delete this.holder.dataset.ready;
      this.instanceId = null; this.ready = false; this.armed = false; this.dirty = false; this.generation = nonce();
      this.names.forEach(name => this.revisions.set(name, this.revisions.get(name) + 1));
      this.mount();
    }
  }

  scope.addEventListener('message', event => {
    const data = event.data;
    if (!plain(data) || data.protocol !== PROTOCOL || data.version !== VERSION) return;
    for (const board of boards) if (board.frame && event.source === board.frame.contentWindow) { board.receive(data); return; }
  });

  function observe(board) {
    if (!visible) {
      if (typeof scope.IntersectionObserver !== 'function') { board.mount(); return; }
      visible = new scope.IntersectionObserver(entries => {
        for (const entry of entries) if (entry.isIntersecting) {
          for (const board of boards) if (board.holder === entry.target) { board.mount(); visible.unobserve(entry.target); }
        }
      }, {rootMargin: '300px'});
    }
    visible.observe(board.holder);
  }

  function scan(card) {
    const state = cards.get(card);
    for (const board of Array.from(state.boards)) if (!board.holder.isConnected) { board.dispose(); state.boards.delete(board); }
    for (const holder of card.querySelectorAll('.stack-jsxgraph:not([data-attached])')) {
      holder.dataset.attached = 'true';
      let board;
      try { board = new Board(card, holder); }
      catch (error) {
        const message = scope.document.createElement('p');
        message.className = 'stack-jsxgraph-error'; message.setAttribute('role', 'alert'); message.textContent = error.message;
        holder.appendChild(message); continue;
      }
      state.boards.add(board); boards.add(board); observe(board);
    }
  }

  function attach(card) {
    if (cards.has(card)) return cards.get(card);
    const state = {boards: new Set()};
    cards.set(card, state);
    let queued = false;
    const later = () => {
      if (queued) return;
      queued = true;
      scope.requestAnimationFrame(() => { queued = false; scan(card); });
    };
    // The whole card: a board can come with the feedback of a response tree, which the page puts into the
    // prompt (an inline feedback place) or into the result area after grading.
    new scope.MutationObserver(later).observe(card, {childList: true, subtree: true});
    card.addEventListener('input', event => {
      const target = event.target;
      if (applying || !target.matches || !target.matches('.stack-answer[data-name]')) return;
      for (const board of state.boards) if (board.revisions.has(target.dataset.name)) board.typed(target.dataset.name);
    });
    // The card sets answers without input events when it clears or restores them.
    card.addEventListener('ctm-stack:answers-replaced', event => {
      const reason = event.detail && event.detail.reason;
      for (const board of state.boards) {
        if (!board.holder.isConnected) continue;
        if (reason === 'clear' && board.dirty) board.reload();
        else if (reason === 'restore') { board.names.forEach(name => board.revisions.set(name, board.revisions.get(name) + 1)); board.sync(); }
      }
    });
    scan(card);
    return state;
  }

  // Waits (briefly) until what the boards of a card have changed is in its inputs.
  function flush(card) {
    const state = cards.get(card) || attach(card);
    scan(card);
    const active = Array.from(state.boards).filter(board => board.holder.isConnected);
    // A failed construction in the question cannot certify its inputs.
    const failed = Array.from(card.querySelectorAll('.stack-prompt .stack-jsxgraph')).some(holder =>
      !active.some(board => board.holder === holder));
    if (failed) return Promise.resolve(false);
    return Promise.all(active.map(board => board.flush())).then(results => results.every(Boolean));
  }

  scope.CTMStackBoards = Object.freeze({attach, flush, boardURL});
  const start = () => document.querySelectorAll('.ctm-stack').forEach(attach);
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})(window);
