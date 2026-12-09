(function () {
  'use strict';
  var current = document.currentScript;
  var backends = new Map();
  function t(card, key, args) {
    return window.CTMLocales.format('ctm-stack', key, card.dataset.lang || 'en', args || {});
  }
  // Texts of STACK's own validation display (lang/en/qtype_stack.php, GPL-3.0-or-later,
  // studentValidation_invalidAnswer and studentValidation_listofvariables). The catalogue
  // of ctm-libs may not hold them: the English text is the fallback.
  function tx(card, key, args, fallback) {
    var value = window.CTMLocales.format('ctm-stack', key, card.dataset.lang || 'en', args || {});
    return value === undefined ? fallback : value;
  }
  function backendFor(card) {
    var id = card.dataset.backend;
    if (backends.has(id)) return backends.get(id);
    var island = Array.from(document.querySelectorAll('script.ctm-stack-backend')).find(function (item) { return item.dataset.backend === id; });
    if (!island) throw new Error('Missing STACK backend descriptor: ' + id);
    var descriptor = JSON.parse(island.textContent);
    if (descriptor.id !== id || typeof descriptor.adapter !== 'string' || !descriptor.requires || typeof descriptor.requires.isolation !== 'boolean') {
      throw new Error('Invalid STACK backend descriptor');
    }
    var adapter = null, starting = null;
    var state = {queue: [], active: false, descriptor: descriptor};
    state.start = function () {
      if (!starting) starting = (async function () {
        if (descriptor.requires.isolation && !window.crossOriginIsolated) throw new Error('The backend requires cross-origin isolation.');
        await window.MathExerciseRuntime.loadScript(new URL(descriptor.adapter, current.src).href);
        var factory = (window.CTMStackAdapters || {})[id];
        if (typeof factory !== 'function') throw new Error('The backend adapter did not register: ' + id);
        adapter = factory(descriptor);
        for (var method of ['start', 'request', 'stop', 'restart']) if (typeof adapter[method] !== 'function') throw new Error('Invalid backend adapter: ' + method);
        if (typeof adapter.isolationRequired !== 'boolean' || adapter.isolationRequired !== descriptor.requires.isolation) throw new Error('Backend isolation requirement does not match its descriptor');
        await adapter.start();
        return adapter;
      })().catch(function (error) { starting = null; throw error; });
      return starting;
    };
    // Backends that start slowly (the native runtime) are warmed early: the
    // adapter's files are fetched while the page is idle, and the worker starts
    // when a card is in view for a moment or an input is focused. Never while a
    // request is running or queued, and never more than one worker.
    state.prefetch = function () {
      if (descriptor.warm !== true) return;
      state.start().then(function (a) { if (typeof a.prefetch === 'function') return a.prefetch(); }).catch(function () {});
    };
    state.warm = function (request) {
      if (descriptor.warm !== true || state.active || state.queue.length) return;
      state.start().then(function (a) {
        if (state.active || state.queue.length || typeof a.warm !== 'function') return;
        return a.warm(request);
      }).catch(function () {});
    };
    state.restart = async function (reason) {
      if (adapter && starting) await adapter.restart(reason); else { adapter = null; await state.start(); }
    };
    backends.set(id, state);
    return state;
  }
  // Requests superseded while queued never reach a backend. Loading and waiting
  // in this queue do not consume the calculation clock.
  function evaluate(card, payload, onSlow) {
    var state = backendFor(card), key = card.dataset.stackId + ':' + payload.type;
    return new Promise(function (resolve, reject) {
      state.queue = state.queue.filter(function (item) {
        if (item.key !== key) return true;
        item.resolve({superseded: true}); return false;
      });
      state.queue.push({key: key, resolve: resolve, reject: reject, payload: payload, card: card, onSlow: onSlow});
      pump(state);
    });
  }
  async function pump(state) {
    if (state.active) return;
    state.active = true;
    while (state.queue.length) {
      var job = state.queue.shift(), slowTimer, ceiling, cancelSlow, stopping, stopped = false, stopResult;
      try {
        var adapter = await state.start();
        // Backends may need a fresh question/variant heap. Its loading time
        // belongs before the calculation/Stop clock, just like initial start.
        if (typeof adapter.prepareRequest === 'function') await adapter.prepareRequest(job.payload);
        var ms = Number(job.card.dataset.stopAfter) * 1000;
        slowTimer = setTimeout(function () {
          cancelSlow = job.onSlow(function () {
            stopped = true;
            stopping = Promise.resolve(adapter.stop('Stopped by the learner')).then(function (result) { stopResult = result; });
            return stopping;
          });
        }, ms);
        var limit = new Promise(function (_, reject) {
          ceiling = setTimeout(function () {
            state.restart('Calculation ceiling').catch(function () {});
            reject({kind: 'runtime', code: 'stack-timeout', message: t(job.card, 'calculationTimeout'), restarted: true});
          }, Math.max(120000, ms * 6));
        });
        var response = await Promise.race([adapter.request(job.payload), limit]);
        if (stopped) {
          await stopping;
          throw {kind: 'runtime', code: 'stack-stopped', restarted: !!(stopResult && stopResult.restarted)};
        }
        if (!response || typeof response.ok !== 'boolean') throw new Error('Invalid backend response');
        if (!response.ok) {
          if (!response.error || !['author','runtime'].includes(response.error.kind) || typeof response.error.message !== 'string') throw new Error('Invalid backend error');
          throw response.error;
        }
        job.resolve(response.result);
      } catch (error) {
        if (stopped) {
          try { await stopping; } catch (_) {}
          error = {kind: 'runtime', code: 'stack-stopped', restarted: !!(stopResult && stopResult.restarted)};
        }
        job.reject(error);
      } finally {
        clearTimeout(slowTimer); clearTimeout(ceiling); if (cancelSlow) cancelSlow();
      }
    }
    state.active = false;
  }
  var mathQueue = Promise.resolve();
  var SAFE_MATHJAX = {allow: {URLs: 'safe', classes: 'none', cssIDs: 'none', styles: 'none'},
    safeProtocols: {http: true, https: true, file: false, javascript: false, data: false}};
  // The TeX that reaches MathJax is written by the author of a question or contains words of a learner. MathJax lets TeX write links (\href, \url),
  // ids, classes and styles into the page (a link with the scheme javascript: runs script when it is clicked, an id names a member of the window,
  // a style loads a url), set attributes (\data, \mmlToken, \bbox), load extensions (\require), build a command from text (\csname) and define or
  // redefine a macro or an environment, which MathJax keeps for every later formula of the page, outside the card too (\def, \gdef, \edef, \xdef, \let,
  // \futurelet, \global, \newcommand, \renewcommand, \providecommand, \DeclareMathOperator, \newenvironment, \renewenvironment, \newcolumntype,
  // \Newextarrow, \setOptions, and \begingroup and \endgroup, which scope them). Whatever MathJax's own configuration is (the page may have loaded it
  // before this component), the text that is typeset has none of them: the control word is written with a zero-width space after its backslash, which
  // TeX reads as another, undefined, command. \require stays for the extensions that only take TeX (mhchem is used by the chemistry questions of the
  // library). The build refuses such text in a question (author-compiler.mjs).
  var UNSAFE_TEX = new RegExp('\\\\(?:(?:href|url|cssId|class|style|unicode|data|mmlToken|csname|bbox|html[A-Za-z]*'
    + '|def|gdef|edef|xdef|let|futurelet|global|newcommand|renewcommand|providecommand|DeclareMathOperator|newenvironment|renewenvironment|newcolumntype|Newextarrow'
    + '|setOptions|begingroup|endgroup)(?![A-Za-z])'
    + '|require(?![A-Za-z])(?!\\s*\\{\\s*(?:ams|boldsymbol|braket|cancel|color|enclose|mathtools|mhchem|physics)\\s*\\}))', 'g');
  // The text that this component hands to MathJax is neutralised wherever it is: every text node of what is typeset, whatever its tag or class (MathJax
  // typesets inside a <pre> or <code> that has its processing class, and the page decides which classes those are), except the nodes that hold data for the
  // card's own scripts (a <script> or <style>, a <textarea>), which MathJax reads only when the page names a class for them and which no text of an author or a
  // learner can reach (the clean-up below drops them, and the classes that steer MathJax).
  var NO_TEX = {SCRIPT: 1, STYLE: 1, TEXTAREA: 1};
  function neutraliseText(text) {
    return text.replace(UNSAFE_TEX, function (word) { return '\\' + String.fromCharCode(0x200b) + word.slice(1); });
  }
  function neutraliseTeX(element) {
    // MathJax reads the text of an element without comments and soft breaks: a control word may be split by them.
    var comments = document.createTreeWalker(element, NodeFilter.SHOW_COMMENT), found = [];
    while (comments.nextNode()) found.push(comments.currentNode);
    found.forEach(function (node) { node.remove(); });
    element.querySelectorAll('wbr').forEach(function (node) { node.remove(); });
    element.normalize();
    var walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT, {acceptNode: function (node) {
      return node.parentNode && NO_TEX[node.parentNode.nodeName.toUpperCase()] ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT;
    }}), texts = [];
    while (walker.nextNode()) texts.push(walker.currentNode);
    texts.forEach(function (node) {
      var text = neutraliseText(node.nodeValue);
      if (text !== node.nodeValue) node.nodeValue = text;
    });
  }
  // The same limits inside the MathJax of the page, whoever loaded it. A page may have loaded MathJax without its ui/safe extension (Quarto's
  // html-math-method: mathjax loads tex-chtml-full), and ui/safe can only be added to a MathJax before it starts. So the TeX input jax gets two filters
  // of its own, which act on the math items that belong to a card (their text is inside a .ctm-stack) and on no other: before the TeX is read,
  // the control words above are neutralised in the very string that MathJax parses (whatever the page did to the text before, and
  // whoever asked MathJax to typeset it); after it is read, the tree that MathJax built loses every attribute that writes into the page, whichever command
  // wrote it: ids, classes, styles, sources, data attributes and every link that is not an equation reference.
  var KEEP_ID = /^mjx-eqn[:%\w.\-]*$/i, KEEP_HREF = /^#mjx-eqn[:%\w.\-]*$/i;
  function ofCard(item) {
    var node = item && item.start && item.start.node;
    var element = node && (node.nodeType === 1 ? node : node.parentElement);
    return !!(element && element.closest && element.closest('.ctm-stack'));
  }
  function guardTeX(args) {
    if (ofCard(args.math) && typeof args.math.math === 'string') args.math.math = neutraliseText(args.math.math);
  }
  function guardTree(args) {
    if (!ofCard(args.math)) return;
    var root = (args.data && args.data.root) || args.math.root;
    if (!root || typeof root.walkTree !== 'function') throw new Error('MathJax gave no tree to limit');
    root.walkTree(function (node) {
      var attributes = node.attributes && typeof node.attributes.getAllAttributes === 'function' ? node.attributes.getAllAttributes() : null;
      if (!attributes) return;
      Object.keys(attributes).forEach(function (name) {
        var value = String(attributes[name]);
        if (name === 'id' ? !KEEP_ID.test(value) : name === 'href' ? !KEEP_HREF.test(value)
          : /^(?:class|style|src|altimg|background|xlink:.*|on.*|xmlns.*)$/i.test(name) || /^data-(?!latex)/i.test(name)) delete attributes[name];
      });
    });
  }
  var guarded = typeof WeakSet === 'function' ? new WeakSet() : null;
  function guardMathJax(mj) {
    // Returns whether the filters are in place. Where the MathJax of the page is not a MathJax 3 with filter lists on its TeX input jax, they are
    // not and the neutralised text (neutraliseTeX, which runs before every typesetting of this component) is what holds.
    try {
      var document_ = mj && mj.startup && mj.startup.document;
      if (!document_ || !Array.isArray(document_.inputJax)) return false;
      if (guarded && guarded.has(document_)) return true;
      var jax = document_.inputJax.find(function (item) { return item && item.name === 'TeX'; });
      if (!jax || !jax.preFilters || typeof jax.preFilters.add !== 'function' || !jax.postFilters || typeof jax.postFilters.add !== 'function') return false;
      jax.preFilters.add(guardTeX, -10); jax.postFilters.add(guardTree, -10);
      if (guarded) guarded.add(document_);
      return true;
    } catch (error) { console.warn('CTM STACK math guard:', error); return false; }
  }
  function mathGuard() { return !!(window.MathJax && guardMathJax(window.MathJax)); }
  // A MathJax that the page has already loaded (Quarto loads it in the head, before this script runs at the end of the body) has made its document and its
  // TeX input jax by now and has not typeset the page yet (it does so when the page is ready): the filters are put in place now, synchronously, before any
  // text can be typeset. The cards also hold no text that MathJax would typeset until the filters are in (the class that the build gives them, see
  // releaseCard), whatever happens to the page's MathJax after this point.
  mathGuard();
  // A MathJax whose script has not run yet (the page loads it with `defer`, as newer Quarto does, or later) is still the page's configuration object: its
  // `startup.ready` hook, which MathJax calls when its components are loaded and before it queues the typesetting of the page, is wrapped, so that the
  // filters are in the moment its document and TeX input jax exist and before anything of the page is typeset.
  (function hookReady() {
    var config = window.MathJax;
    try {
      if (!config || typeof config !== 'object' || config.version || (config.startup && config.startup.document)) return;
      if (config.startup === undefined) config.startup = {};
      var previous = config.startup.ready;
      config.startup.ready = function () {
        var result = typeof previous === 'function' ? previous.apply(this, arguments) : window.MathJax.startup.defaultReady();
        guardMathJax(window.MathJax);
        return result;
      };
    } catch (error) { console.warn('CTM STACK math guard:', error); }
  })();
  // A MathJax that the page loads later, or that has not made its document yet, gets the filters as soon as it has started.
  (function watch() {
    var mj = window.MathJax;
    if (mj && mj.startup && mj.startup.promise && typeof mj.startup.promise.then === 'function') mj.startup.promise.then(function () { guardMathJax(window.MathJax); }, function () {});
    else if (document.readyState !== 'complete') window.addEventListener('load', function () {
      var late = window.MathJax;
      if (late && late.startup && late.startup.promise && typeof late.startup.promise.then === 'function') late.startup.promise.then(function () { guardMathJax(window.MathJax); }, function () {});
    }, {once: true});
  })();
  function mathJaxStarted() { return !!(window.MathJax && window.MathJax.startup && window.MathJax.startup.promise); }
  async function ensureMathJax() {
    var existing = document.querySelector('script[src*="mathjax"]');
    // A MathJax script of the page that has not run yet (it is loaded with `defer`, as newer Quarto does, and this script runs first): wait for it
    // rather than loading a second MathJax over it.
    if (existing && !mathJaxStarted()) await new Promise(function (resolve) {
      var timer = setInterval(function () { if (mathJaxStarted()) finish(); }, 25), limit = setTimeout(finish, 15000);
      function finish() { clearInterval(timer); clearTimeout(limit); existing.removeEventListener('error', finish); resolve(); }
      existing.addEventListener('error', finish);
    });
    if (window.MathJax && window.MathJax.startup && window.MathJax.startup.promise) await window.MathJax.startup.promise;
    if (!window.MathJax || !window.MathJax.typesetPromise) {
      // MathJax as this component starts it: its ui/safe extension limits what the TeX of a question may write into the page (a link that is not
      // http or https, an id, a class, a style). A page that already loaded MathJax keeps its configuration; the filters of guardMathJax and the
      // neutralised text limit the TeX of the cards in it in the same way.
      if (!window.MathJax) window.MathJax = {tex: {inlineMath: [['\\(', '\\)']], displayMath: [['\\[', '\\]']]},
        loader: {load: ['ui/safe']}, options: {safeOptions: SAFE_MATHJAX}};
      var card = document.querySelector('.ctm-stack');
      await window.MathExerciseRuntime.loadScript(existing ? existing.src : card.dataset.mathjax);
    }
    if (window.MathJax.startup) await window.MathJax.startup.promise;
    if (typeof window.MathJax.typesetPromise !== 'function') throw new Error('MathJax did not expose a typesetting API.');
    guardMathJax(window.MathJax);
    return window.MathJax;
  }
  function structuredMessage(card, item) {
    if (!item) return '';
    var args = Object.assign({}, item.args || {});
    Object.keys(args).forEach(function (key) {
      if (Array.isArray(args[key])) args[key] = args[key].map(function (value) {
        return value && typeof value.latex === 'string' ? '\\(' + value.latex + '\\)' : String(value);
      }).join(', ');
    });
    return window.CTMLocales.format('ctm-stack', item.code, card.dataset.lang, args) || item.text || '';
  }
  // Author HTML. The text of a question, its feedback and the feedback of its trees are written by the question's author, which the
  // page treats as untrusted: it is parsed into an inert template and only what is listed below is kept, then the nodes are moved into
  // the card (the text is never serialized and parsed again). Scripts, frames, objects, forms, styles and links to code are dropped, an
  // element that is not listed is replaced by its content, an attribute that is not listed is removed, and so is a URL that is not
  // an address of the page, a web address, a mail address, a file of the question (ctm-stack-file:) or, for an image, a small picture.
  // What the card itself writes (the inputs, the choices, the boards, the validation and feedback places) is on the lists.
  var SAFE_HTML = new Set(('a abbr address article aside audio b bdi bdo big blockquote br caption center cite code col colgroup dd del details dfn div dl dt '
    + 'em figcaption figure font footer h1 h2 h3 h4 h5 h6 header hr i img input ins kbd label legend li main mark nav ol option p pre q rp rt ruby s samp section '
    + 'select small source span strike strong sub summary sup table tbody td tfoot th thead time tr tt u ul var video wbr').split(' '));
  var DROP_HTML = new Set(('script style iframe frame frameset object embed applet link meta base template noscript form textarea button title head xmp '
    + 'plaintext noembed noframes math dialog portal slot canvas map area track param').split(' '));
  var SAFE_SVG = new Set(('svg g path circle ellipse line polyline polygon rect text tspan defs clippath lineargradient radialgradient stop title desc symbol').split(' '));
  var SAFE_ATTRIBUTES = new Set(('class title lang dir role alt width height colspan rowspan span align valign border cellpadding cellspacing frame rules bgcolor color size face '
    + 'start reversed value open scope headers abbr cite datetime type autocomplete placeholder checked controls loop muted preload maxlength').split(' '));
  var SAFE_SVG_ATTRIBUTES = new Set(('class width height viewbox x y x1 y1 x2 y2 cx cy r rx ry d points fill stroke stroke-width stroke-linecap stroke-linejoin stroke-miterlimit '
    + 'stroke-dasharray stroke-dashoffset stroke-opacity fill-opacity fill-rule clip-rule opacity transform font-family font-size font-style font-weight text-anchor '
    + 'dominant-baseline text-decoration paint-order offset stop-color stop-opacity gradientunits gradienttransform preserveaspectratio dx dy role').split(' '));
  var INVISIBLE = new RegExp('[\\x00-\\x20\\x7f-\\x9f]|[' + String.fromCharCode(0x200b) + '-' + String.fromCharCode(0x200f, 0x2028, 0x2029, 0xfeff) + ']', 'g');
  function plainValue(value) { return String(value).replace(INVISIBLE, '').toLowerCase(); }
  function safeURL(value, image) {
    var plain = plainValue(value), scheme = /^([a-z][a-z0-9+.\-]*):/.exec(plain);
    if (!scheme) return true;
    if (scheme[1] === 'ctm-stack-file') return true;
    if (scheme[1] === 'http' || scheme[1] === 'https') return true;
    if (!image && (scheme[1] === 'mailto' || scheme[1] === 'tel')) return true;
    return !!image && /^data:image\/(png|jpe?g|gif|webp)[;,]/.test(plain);
  }
  // An id is kept (a question's own anchors and `#id` selectors need it) unless it would name something of the page: the browser makes a window
  // property of every id, which hides a member of the window, of EventTarget or of Object that the page has not set as its own, so a name that the window
  // (its own properties and those of its interfaces) or the document has, or that starts with the page's own prefixes, is removed. The ids that
  // earlier text already put on the page are no such members (they are named properties, not own ones), so a card that renders again keeps its ids.
  function safeIdentifier(value) {
    // The page's own globals that scripts define later (the CTM components, the exercise and feedback runtimes, Pyodide and its page state, MathJax,
    // JSXGraph) are named by prefix: an element with such an id would stand in for the object before it exists.
    return /^[A-Za-z][A-Za-z0-9_\-]{0,63}$/.test(value)
      && !/^(ctm|stack|qpyodide|mathjax|jxg|jsxgraph|mathexercise|pyexercise|ai-?feedback|matrix-?input|pyodide|loadpyodide|mainpyodide|sre)/i.test(value)
      && !/^(RESULT|AUTO)$/.test(value)
      && ![window, Window.prototype, EventTarget.prototype, Object.prototype].some(function (owner) { return Object.prototype.hasOwnProperty.call(owner, value); }) && !(value in document);
  }
  function safeStyle(value) {
    var plain = plainValue(value);
    return !/[\\<>]|expression|javascript|vbscript|url\(|@import|behavior|binding|image-set|-webkit-image/.test(plain);
  }
  // Classes that steer MathJax or that name a place of the card are not the author's to set. MathJax typesets the content of a <pre> or a <code> that carries
  // its processing class and leaves alone what carries its ignore class, and the page configures their names; the card finds its own places (the inputs,
  // the validation and the feedback of a tree, the result, the buttons) by class, and an element of the author's with that class would stand in for it.
  // So the processing and ignore classes (the default ones and the ones that the page's MathJax is configured with, in any case), the classes of MathJax's own output and the
  // classes of the card's own parts are removed from the text of an author. What the build writes into the question text (the places of the inputs, of the
  // validation and of the feedback, and the boards) is on the list that the question text keeps, and only where it is what the build writes: an element
  // with such a class or such data (data-name, data-choice, data-matrix-spec) keeps them when it has the tag, the classes and the data that the build gives
  // that place and names an input of the question (and a matrix its specification, which must be readable); otherwise they are removed, whatever the
  // author wrote. The feedback of a tree has no such place. The data that the card's own element carries (data-ctm-*, data-stack-*, data-ai-*, data-backend,
  // data-validation, data-mathjax, data-lang) is not the author's either.
  var MATHJAX_CLASS = /^(?:mathjax_(?:process|ignore)|tex2jax_(?:process|ignore)|mathjax.*|mjx-.*)$/i;
  var CARD_CLASS = /^(?:ctm-.*|stack-(?:prompt|result|check|validate|actions|tests|new-variant|variant-.*|withdrawn|verdict|input-feedback|prt-feedback|diagnostic|source.*))$/;
  var PLACE_CLASS = /^(?:stack-(?:answer|matrix|choice|choice-label|validation|feedback))$/;
  var PLACE_DATA = /^data-(?:name|choice|matrix-spec)$/;
  var CARD_DATA = /^data-(?:ctm|stack|ai|backend|validation|mathjax|lang|stop)/;
  var PLACE_NAME = /^[A-Za-z][A-Za-z0-9_]{0,63}$/;
  // Whether an element is a place that the build wrote: `options.places` is {inputs: [the names of the inputs of the question]}. Without it, none is.
  function genuinePlace(element, options) {
    var places = options.places;
    if (options.feedback || !places || !places.inputs) return false;
    var tag = element.localName, kind = (element.getAttribute('class') || '').split(/\s+/).filter(Boolean).sort().join(' ');
    var name = element.getAttribute('data-name'), choice = element.getAttribute('data-choice');
    var named = typeof name === 'string' && PLACE_NAME.test(name) && places.inputs.indexOf(name) >= 0;
    switch (kind) {
      case 'stack-answer': return tag === 'input' && named;
      case 'stack-answer stack-choice':
        return named && (tag === 'select' ? choice === 'dropdown' || choice === 'boolean' : tag === 'div' && (choice === 'radio' || choice === 'checkbox'));
      case 'stack-answer stack-matrix':
        if (tag !== 'span' || !named) return false;
        try { var spec = JSON.parse(element.getAttribute('data-matrix-spec')); return !!spec && typeof spec === 'object' && spec.name === name; }
        catch (error) { return false; }
      case 'stack-validation': return tag === 'span' && named;
      case 'stack-feedback': return tag === 'span' && typeof name === 'string' && PLACE_NAME.test(name);
      case 'stack-choice-label': return tag === 'span' && !!element.closest('.stack-answer.stack-choice');
      default: return false;
    }
  }
  function configuredClasses() {
    var patterns = [];
    try {
      var mj = window.MathJax, sources = [];
      [mj && mj.config && mj.config.options, mj && mj.options, mj && mj.startup && mj.startup.document && mj.startup.document.options].forEach(function (options) {
        if (options) ['processHtmlClass', 'ignoreHtmlClass'].forEach(function (key) {
          if (typeof options[key] === 'string') sources.push(options[key]); else if (options[key] instanceof RegExp) sources.push(options[key].source);
        });
      });
      sources.forEach(function (source) { try { patterns.push(new RegExp('^(?:' + source + ')$', 'i')); } catch (error) { /* not a pattern */ } });
    } catch (error) { /* MathJax is not configured yet */ }
    return patterns;
  }
  function cleanClasses(value, place) {
    var configured = configuredClasses();
    return value.split(/\s+/).filter(function (token) {
      return token && !MATHJAX_CLASS.test(token) && !CARD_CLASS.test(token) && !(!place && PLACE_CLASS.test(token))
        && !configured.some(function (pattern) { return pattern.test(token); });
    }).join(' ');
  }
  function cleanAttributes(element, svg, options) {
    var tag = element.localName, place = !svg && genuinePlace(element, options);
    Array.from(element.attributes).forEach(function (attribute) {
      var name = attribute.name.toLowerCase(), value = attribute.value, keep = false;
      if (name === 'class') {
        var kept = cleanClasses(value, place);
        if (!kept) element.removeAttribute(attribute.name); else if (kept !== value) element.setAttribute(attribute.name, kept);
        return;
      }
      if (/^on/.test(name)) keep = false;
      else if (/^data-(?:mjx|latex)/.test(name) || CARD_DATA.test(name) || (!place && PLACE_DATA.test(name))) keep = false;
      else if (name === 'style') keep = safeStyle(value);
      else if (/^(data|aria)-[a-z0-9_.\-]*$/.test(name)) keep = true;
      else if (name === 'id') keep = !svg && safeIdentifier(value);
      else if (svg) keep = SAFE_SVG_ATTRIBUTES.has(name) && !/url\(|javascript|\\/i.test(value);
      else if (name === 'href') keep = tag === 'a' && safeURL(value, false);
      else if (name === 'src') keep = (tag === 'img' || tag === 'audio' || tag === 'video' || tag === 'source') && safeURL(value, tag === 'img');
      else if (name === 'poster') keep = tag === 'video' && safeURL(value, true);
      else if (name === 'type') keep = tag === 'input' ? /^(text|radio|checkbox)$/i.test(value) : /^[A-Za-z0-9_.\/+\-]{1,40}$/.test(value);
      else keep = SAFE_ATTRIBUTES.has(name);
      if (!keep) element.removeAttribute(attribute.name);
    });
    if (tag === 'a') { element.setAttribute('rel', 'noopener noreferrer'); if (element.getAttribute('target') !== '_blank') element.removeAttribute('target'); }
  }
  function cleanChildren(parent, options) {
    Array.from(parent.childNodes).forEach(function (node) {
      if (node.nodeType === 3) return;
      if (node.nodeType !== 1) { parent.removeChild(node); return; }
      var name = node.localName.toLowerCase(), namespace = node.namespaceURI;
      if (namespace === 'http://www.w3.org/2000/svg') {
        if (!SAFE_SVG.has(name)) { parent.removeChild(node); return; }
        cleanAttributes(node, true, options); cleanChildren(node, options); return;
      }
      if (namespace !== 'http://www.w3.org/1999/xhtml' || DROP_HTML.has(name)) { parent.removeChild(node); return; }
      if (!SAFE_HTML.has(name)) {
        cleanChildren(node, options);
        while (node.firstChild) parent.insertBefore(node.firstChild, node);
        parent.removeChild(node);
        return;
      }
      cleanAttributes(node, false, options); cleanChildren(node, options);
    });
  }
  // The data of a board is a script of type application/json that the card writes as the first child of a .stack-jsxgraph place. It is taken out of
  // the text before the clean-up (which drops every script) and a script of that kind is made again for each place that is still in the text.
  function cleanFragment(fragment, options) {
    options = options || {};
    var boards = new Map();
    fragment.querySelectorAll('div.stack-jsxgraph').forEach(function (board) {
      var script = board.querySelector(':scope > script.stack-jsxgraph-code[type="application/json"]');
      if (script) { boards.set(board, script.textContent); script.remove(); }
    });
    cleanChildren(fragment, options);
    boards.forEach(function (code, board) {
      if (!fragment.contains(board)) return;
      var script = document.createElement('script');
      script.type = 'application/json'; script.className = 'stack-jsxgraph-code'; script.textContent = code;
      board.insertBefore(script, board.firstChild);
    });
    return fragment;
  }
  function authorFragment(html, options) {
    var template = document.createElement('template');
    template.innerHTML = String(html === undefined || html === null ? '' : html);
    return cleanFragment(template.content, options);
  }
  // Sets the content of `target` to author HTML, cleaned as described above, and its TeX neutralised before the text is part of the page: whatever
  // typesets the page next (this component, or the page's own MathJax) reads the neutralised text. `options.feedback` is for the feedback of a tree.
  function setAuthorHTML(target, html, options) {
    var fragment = authorFragment(html, options);
    neutraliseTeX(fragment);
    target.replaceChildren(fragment);
  }
  // The entry points that the browser tests use (the text as a card puts it on the page, the typesetting that a card asks for, the clean-up alone, and the
  // state of the filters) exist only on a page that asks for them before this script runs (window.CTMStackTestHooks === true, which no author text or learner
  // text can set): a production page has none of them.
  if (window.CTMStackTestHooks === true) {
    window.CTMStackSanitize = function (html, options) {
      var fragment = authorFragment(html, options), box = document.createElement('div');
      neutraliseTeX(fragment); box.appendChild(fragment); return box.innerHTML;
    };
    window.CTMStackTypeset = function (element) { return math(element); };
    window.CTMStackSetAuthorHTML = setAuthorHTML;
    window.CTMStackMathGuard = mathGuard;
  }
  function prtFeedback(card, target, detail) {
    target.replaceChildren();
    if (!Array.isArray(detail.feedbackParts)) { setAuthorHTML(target, detail.feedback || '', {feedback: true}); return; }
    detail.feedbackParts.forEach(function (part, index) {
      if (index) target.appendChild(document.createTextNode(' '));
      if (typeof part.html === 'string') {
        var span = document.createElement('span'); setAuthorHTML(span, part.html, {feedback: true}); target.appendChild(span);
      } else if (part.message) target.appendChild(document.createTextNode(structuredMessage(card, part.message)));
    });
  }
  // Files embedded in the question are served beside the page by the build; the question text holds the
  // placeholder ctm-stack-file:<name> (no network, no Moodle URL), which is replaced by that URL.
  function resolveFiles(element) {
    var files = window.CTMStackFiles || {};
    element.querySelectorAll('[src^="ctm-stack-file:"],[href^="ctm-stack-file:"],[poster^="ctm-stack-file:"]').forEach(function (item) {
      ['src', 'href', 'poster'].forEach(function (attribute) {
        var value = item.getAttribute(attribute);
        if (value && value.indexOf('ctm-stack-file:') === 0) {
          var url = files[value.slice('ctm-stack-file:'.length)];
          if (url) item.setAttribute(attribute, url);
        }
      });
    });
  }
  // The class that the build gives a card (tex2jax_ignore, mathjax_ignore): MathJax leaves the card alone, whichever script asks it to typeset the page, until
  // the filters of guardMathJax are in the page's MathJax (ensureMathJax puts them in, then the class is removed and the card is typeset by this component).
  var HELD = ['tex2jax_ignore', 'mathjax_ignore'];
  function releaseCard(element) {
    var card = element && element.closest && element.closest('.ctm-stack');
    if (card) HELD.forEach(function (name) { card.classList.remove(name); });
  }
  function math(element) {
    resolveFiles(element);
    neutraliseTeX(element);
    // MathJax's document state is shared across cards and is not reentrant.
    mathQueue = mathQueue.catch(function () {}).then(async function () {
      var mj = await ensureMathJax();
      releaseCard(element);
      if (element.isConnected) await mj.typesetPromise([element]);
    }).catch(function (error) { console.warn('CTM STACK math display:', error); });
    return mathQueue;
  }

  function clearMath(element) {
    if (window.MathJax && typeof window.MathJax.typesetClear === 'function') {
      try { window.MathJax.typesetClear([element]); }
      catch (error) { console.warn('CTM STACK math cleanup:', error); }
    }
  }

  function message(container, text, state) {
    clearMath(container);
    container.replaceChildren();
    container.dataset.state = state || '';
    var line = document.createElement('p');
    line.textContent = text;
    container.appendChild(line);
    math(container);
  }

  function node(tag, className, value) {
    var element = document.createElement(tag);
    if (className) element.className = className;
    if (value != null) element.textContent = String(value);
    return element;
  }

  // One input's validation message as STACK's render_validation shows it. STACK's showvalidation:
  // 0 shows a message only for an invalid answer, 1 the interpretation and the variables found,
  // 2 the interpretation, 3 the interpretation alone (compact). A blank input shows nothing.
  function inputValidation(card, spec, name, detail, validation) {
    var mode = spec && spec.showvalidation === false ? 0 : spec && spec.validationstyle || 1;
    clearMath(validation);
    validation.dataset.state = detail.blank ? 'blank' : detail.valid ? 'valid' : 'invalid';
    validation.dataset.latex = detail.latex || '';
    var text = '';
    if (detail.blank) text = '';
    else if (detail.valid) {
      if (mode === 0) text = '';
      else if (mode === 3) text = detail.latex ? '\\(' + detail.latex + '\\)' : '';
      else {
        text = t(card, 'interpretedAs', {latex: detail.latex});
        if (mode === 1 && detail.lvars) text += ' ' + tx(card, 'variablesFound', {variables: '\\( ' + detail.lvars + ' \\)'},
          'The variables found in your answer were: \\( ' + detail.lvars + ' \\)');
      }
    } else {
      var reason = structuredMessage(card, detail.message) || detail.feedback || '';
      text = native(card) ? tx(card, 'invalidAnswer', {}, 'This answer is invalid.') + (reason ? ' ' + reason : '') : reason;
    }
    validation.textContent = text;
    math(validation);
  }
  // The answer of an input element. A multiple choice input is a drop-down list (its value is the key of the chosen option), a group of
  // radio buttons (the key of the checked one) or of checkboxes (the keys of the checked ones, in a list); the engine reads keys, never text.
  function answerOf(item) {
    var kind = item.dataset.choice;
    if (kind === 'radio') { var on = item.querySelector('input:checked'); return on ? on.value : ''; }
    if (kind === 'checkbox') return Array.prototype.map.call(item.querySelectorAll('input:checked'), function (box) { return box.value; }).join(',');
    return item.value;
  }
  function setAnswer(item, value) {
    var kind = item.dataset.choice, keys = String(value).split(',');
    if (kind === 'radio' || kind === 'checkbox') {
      item.querySelectorAll('input').forEach(function (box) { box.checked = value !== '' && (kind === 'radio' ? box.value === value : box.value !== '' && keys.indexOf(box.value) >= 0); });
    } else item.value = value;
  }
  function resetAnswer(item) {
    if (item.dataset.choice) setAnswer(item, ''); else item.value = item.defaultValue;
  }
  // The names that group radio buttons are one per card and input: two cards of a page may both have an input ans1.
  function groupChoices(card) {
    card.querySelectorAll('.stack-choice[data-choice="radio"]').forEach(function (group) {
      group.querySelectorAll('input[type="radio"]').forEach(function (button) { button.name = card.dataset.stackId + '-' + group.dataset.name; });
    });
  }
  function native(card) { return card.dataset.backend === 'maxima'; }

  function showGrade(card, result) {
    var output = card.querySelector('.stack-result');
    clearMath(output);
    output.replaceChildren();
    output.dataset.state = result.status === 'invalid' ? 'invalid' : result.score >= 1 ? 'correct' : 'retry';
    if (result.status === 'invalid') {
      output.appendChild(node('p', 'stack-verdict', native(card) && result.verify ? tx(card, 'validatedSubmitAgain', {},
        'Your answers are valid. Check them, then press Check again.') : t(card, 'checkInput')));
    } else {
      output.appendChild(node('p', 'stack-verdict', result.score >= 1 ? t(card, 'correct') :
        result.score > 0 ? t(card, 'partial', {pct: Math.round(result.score * 100)}) : t(card, 'retry')));
    }
    var inputResults = result.inputs || {};
    Object.keys(inputResults).forEach(function (name) {
      var detail = inputResults[name];
      var item = card.querySelector('.stack-answer[data-name="' + CSS.escape(name) + '"]');
      if (item) item.setAttribute('aria-invalid', detail.valid === false && !detail.blank ? 'true' : 'false');
      var validation = card.querySelector('.stack-validation[data-name="' + CSS.escape(name) + '"]');
      var spec = card.stackInputs && card.stackInputs[name];
      if (native(card) && validation) inputValidation(card, spec, name, detail, validation);
      else if (detail.feedback && validation) {
        clearMath(validation);
        validation.textContent = structuredMessage(card, detail.message) || detail.feedback;
      }
      else if (detail.feedback && !detail.blank) output.appendChild(node('p', 'stack-input-feedback', name + ': ' + detail.feedback));
    });
    Object.keys(result.prts || {}).forEach(function (name) {
      var detail = result.prts[name];
      if (detail.feedback) {
        // The Python CASText renderer has already enforced an HTML allowlist.
        var feedback = node('div', 'stack-prt-feedback');
        prtFeedback(card, feedback, detail);
        var inline = card.querySelector('.stack-feedback[data-name="' + CSS.escape(name) + '"]');
        if (inline) {
          clearMath(inline);
          prtFeedback(card, inline, detail);
        }
        else output.appendChild(feedback);
      }
    });
    math(card);
  }

  function showValidation(card, result) {
    var output = card.querySelector('.stack-result');
    clearMath(output);
    output.replaceChildren();
    output.dataset.state = result.status === 'valid' ? 'valid' : 'invalid';
    output.appendChild(node('p', 'stack-verdict', result.status === 'valid' ?
      t(card, 'validationReady') : t(card, 'validationInvalid')));
    Object.keys(result.inputs || {}).forEach(function (name) {
      var detail = result.inputs[name];
      var input = card.querySelector('.stack-answer[data-name="' + CSS.escape(name) + '"]');
      var validation = card.querySelector('.stack-validation[data-name="' + CSS.escape(name) + '"]');
      if (input) input.setAttribute('aria-invalid', detail.valid || detail.blank ? 'false' : 'true');
      if (!validation) {
        validation = node('span', 'stack-validation');
        output.appendChild(node('p', '', name + ': '));
        output.appendChild(validation);
      }
      if (native(card)) { inputValidation(card, card.stackInputs && card.stackInputs[name], name, detail, validation); return; }
      validation.dataset.state = detail.valid ? 'valid' : 'invalid';
      validation.dataset.latex = detail.latex || '';
      clearMath(validation);
      validation.textContent = detail.valid ? t(card, 'interpretedAs', {latex: detail.latex}) : structuredMessage(card, detail.message) || detail.feedback;
      math(validation);
    });
  }

  function showTests(card, result) {
    var output = card.querySelector('.stack-result');
    clearMath(output);
    output.replaceChildren();
    output.dataset.state = result.passed ? 'correct' : 'retry';
    output.appendChild(node('p', 'stack-verdict', result.passed ? t(card, 'testsPassed') : t(card, 'testsFailed')));
    var list = node('ul', 'stack-test-list');
    (result.results || []).forEach(function (test) {
      list.appendChild(node('li', '', (test.passed ? t(card, 'testPass') : t(card, 'testFail')) +
        ' · ' + t(card, 'testCase', {testcase: test.testcase, seed: test.seed})));
    });
    output.appendChild(list);
  }

  // The frozen question HTML is the learner's task. The card itself also
  // contains authored tests and the original XML in source panels.
  // The places that the build wrote into the question text are the inputs of the question (see genuinePlace).
  function placesOf(card) { return {inputs: card.stackInputs ? Object.keys(card.stackInputs) : []}; }
  function feedbackTask(card, variant) {
    var template = document.createElement('template');
    template.content.replaceChildren(authorFragment(variant.question_html, {places: placesOf(card)}));
    template.content.querySelectorAll('.stack-answer[data-name]').forEach(function (input) {
      input.replaceWith(document.createTextNode('[' + t(card, 'feedbackAnswer', {name: input.dataset.name}) + ']'));
    });
    template.content.querySelectorAll('.stack-validation, .stack-feedback').forEach(function (item) { item.remove(); });
    // A graph's code is data for its frame, not task text.
    template.content.querySelectorAll('.stack-jsxgraph').forEach(function (board) {
      board.replaceWith(document.createTextNode('[graph]'));
    });
    return window.AIFeedback.contextText(template.content);
  }

  function safeCheckEvidence(card, result) {
    var summary = { status: result.status === 'graded' ? 'graded' : 'invalid' };
    if (typeof result.score === 'number' && Number.isFinite(result.score)) summary.score = result.score;
    return [{ label: t(card, 'previousCheck'), text: JSON.stringify(summary) }];
  }

  function initialize(card) {
    var MatrixInput = window.MatrixInput;
    var storeHandle = null, restoring = false;
    var data = card.querySelector('script.ctm-stack-data');
    if (!data) return;
    var payload;
    try { payload = JSON.parse(data.textContent); }
    catch (error) {
      message(card.querySelector('.stack-result'), t(card, 'questionDataError'), 'error');
      return;
    }
    if (payload.version !== 2) { message(card.querySelector('.stack-result'), t(card, 'questionDataError'), 'error'); return; }
    var chooser = null, selectedIndex = 0, catalogReview = false;
    if(payload.common.renderMode === 'review') {
      var reviewKeys = new URLSearchParams(location.search).getAll('ctm-review');
      if(payload.common.reviewCatalog === true || reviewKeys.length) {
        if(reviewKeys.length!==1 || !/^[0-9a-f]{64}$/.test(reviewKeys[0]))throw new Error('Invalid review candidate selector.');
        var matches=payload.variants.filter(function(v){return v.reviewKey===reviewKeys[0];});
        if(matches.length!==1)throw new Error('Unknown or ambiguous review candidate selector.');
        payload.variants=matches;catalogReview=true;
      }
    }
    var version = 0;
    var validatedSnapshot = null;
    // STACK's mustverify: an input is scored only after the same text was validated (Moodle posts it
    // twice). The native card remembers, per input, the text that was last found valid.
    var lastValid = {};
    // STACK compares
    // the two as raw strings, `$validator === $this->contents_to_maxima($contents)` (input/inputbase.class.php:1010),
    // where the validator is the text the validation saw and the contents are the response as it was posted
    // (response_to_contents, :1754-1765, which does not trim): any difference, white space included, asks for
    // a new validation.
    function sameText(a, b) {
      return String(a) === String(b);
    }
    card.stackInputs = Object.fromEntries(payload.common.inputs.map(function (input) { return [input.name, input]; }));
    var checkedEvidence = null;
    var feedbackHandle = null;
    var matrixEditors = new Map();
    var check = card.querySelector('.stack-check');
    var validate = card.querySelector('.stack-validate');
    if (check) check.disabled = true;
    // A cell is written as the student typed it, so that the engine can check each cell on its own (STACK
    // validates a matrix input cell by cell). A cell that cannot be one entry (unbalanced parentheses, or a
    // comma, bracket or brace outside parentheses) becomes (), which the parser rejects.
    function cellSource(raw) {
      var depth = 0;
      for (var i = 0; i < raw.length; i++) {
        var ch = raw[i];
        if (ch === '(') depth++;
        else if (ch === ')') { if (--depth < 0) return '()'; }
        else if (ch === '[' || ch === ']' || ch === '{' || ch === '}' || ch === ',' && depth === 0) return '()';
      }
      return depth === 0 && raw.trim() ? raw.trim() : '()';
    }
    function readAnswers() {
      var answers = {};
      card.querySelectorAll('.stack-answer[data-name]').forEach(function (input) {
        var editor = matrixEditors.get(input);
        if (!editor) { answers[input.dataset.name] = answerOf(input); return; }
        var value = editor.read();
        // A matrix with every cell empty is a blank answer (STACK does not grade it).
        if (!value.raw.some(function (cell) { return cell.trim(); })) { answers[input.dataset.name] = ''; return; }
        var rows = [];
        for (var r = 0; r < value.rows; r++) {
          // Incomplete cells become () and are rejected by the bounded parser.
          rows.push('[' + value.raw.slice(r * value.cols, (r + 1) * value.cols)
            .map(cellSource).join(',') + ']');
        }
        answers[input.dataset.name] = 'matrix(' + rows.join(',') + ')';
      });
      return answers;
    }
    function hasAnswers() {
      return Array.from(card.querySelectorAll('.stack-answer[data-name]')).some(function(input){
        var editor=matrixEditors.get(input);
        return editor?editor.read().raw.some(function(value){return value.trim();}):answerOf(input).trim();
      });
    }
    function mountMatrices() {
      card.querySelectorAll('.stack-matrix[data-name]').forEach(function (host, index) {
        if (matrixEditors.has(host)) return;
        if (!MatrixInput) throw new Error(t(card, 'matrixMissing'));
        var renderer = MatrixInput.create({
          idPrefix: card.dataset.stackId + '-matrix-' + index,
          zeroDimensions: 'reject', maxEntries: 64,
          labels: Object.fromEntries(['matrixRows','matrixColumns','matrixAddRow','matrixRemoveRow','matrixAddColumn','matrixRemoveColumn','matrixSizeControls','emptyMatrix'].map(function (key) { return [key, t(card, key)]; })),
          onChange: function () { invalidate(); if (storeHandle && !restoring) storeHandle.changed(); }
        });
        // The specification is data of the place; a place that does not hold a readable one (the clean-up drops the places that are not the build's, so this
        // is a question that the engine itself made wrong) is removed and the rest of the card is mounted.
        try {
          host.innerHTML = renderer.renderHTML(JSON.parse(host.dataset.matrixSpec)).html;
          matrixEditors.set(host, renderer.mount(host));
        } catch (error) {
          console.warn('CTM STACK matrix input:', error);
          host.remove();
        }
      });
    }
    function destroyMatrices() {
      matrixEditors.forEach(function (editor) { editor.destroy(); });
      matrixEditors.clear();
    }
    function clearPresentation() {
      var output = card.querySelector('.stack-result');
      clearMath(output);
      output.replaceChildren();
      output.removeAttribute('data-state');
      matrixEditors.forEach(function (editor) { editor.setState({status: 'empty'}); });
      card.querySelectorAll('.stack-answer[data-name]').forEach(function (item) { item.removeAttribute('aria-invalid'); });
      card.querySelectorAll('.stack-validation, .stack-feedback').forEach(function (item) {
        clearMath(item);
        item.textContent = '';
        delete item.dataset.latex;
        delete item.dataset.state;
      });
    }
    function invalidate() {
      version++;
      validatedSnapshot = null;
      checkedEvidence = null;
      if (feedbackHandle) feedbackHandle.cancel({ clearOutput: true });
      if (check) check.disabled = native(card) ? !hasAnswers() : true;
      clearPresentation();
    }
    var variantAt = function () {
      return payload.variants[selectedIndex] || payload.variants[0];
    };
    function responseIdentity() {
      return JSON.stringify([version, variantAt().id, variantAt().hash, readAnswers()]);
    }
    // AI feedback is CTM Assessment's (ctm-libs, AIFeedback). A build without
    // AI (ai-feedback: enabled: false, CTM_FEEDBACK=off) loads none: the card
    // then has no Feedback button, and native checking works as always.
    var F = window.AIFeedback;
    if (card.hasAttribute('data-stack-feedback') && F) {
      var config;
      try { config = JSON.parse(card.dataset.stackFeedback); }
      catch (error) { config = {}; }
      var actions = card.querySelector('.stack-actions');
      var feedbackButton = node('button', 'stack-feedback-button ai-feedback-button',
        t(card, 'feedbackButton'));
      feedbackButton.type = 'button';
      var feedbackOutput = node('div', 'ai-feedback-output');
      feedbackOutput.setAttribute('aria-live', 'polite');
      if (actions) {
        actions.appendChild(feedbackButton);
        actions.after(feedbackOutput);
      } else card.append(feedbackButton, feedbackOutput);
      var gear = F.settingsButton(config.uiLanguage);
      if (actions) actions.appendChild(gear); else feedbackButton.after(gear);
      feedbackHandle = F.attach({
        id: 'stack-' + card.dataset.stackId,
        integration: 'stack',
        contextRefs: function () {
          return config.context && config.context.mode === 'explicit' ? config.context.refs : '';
        },
        policySelection: config.policySelection || {},
        uiLanguage: config.uiLanguage,
        button: feedbackButton,
        output: feedbackOutput,
        getRequest: function () {
          var answers = readAnswers();
          var names = Object.keys(answers);
          if (!Array.from(card.querySelectorAll('.stack-answer[data-name]')).some(function (input) {
            var editor = matrixEditors.get(input);
            return editor ? editor.read().raw.some(function (cell) { return cell.trim(); }) : answerOf(input).trim();
          })) {
            throw new Error(t(card, 'needAnswerFirst'));
          }
          var identity = responseIdentity();
          return {
            _responseIdentity: identity,
            profile: 'mathematics',
            task: feedbackTask(card, variantAt().display),
            responses: names.map(function (name) {
              return { id: name, label: name, value: answers[name], format: 'text' };
            }),
            materials: F.contextMaterials(config.context || {}),
            evidence: checkedEvidence && checkedEvidence.identity === identity ? checkedEvidence.summary : [],
            feedback: { language: config.language || config.uiLanguage || document.documentElement.lang || 'en' }
          };
        }
      });
    }
    function clear() {
      version++;
      validatedSnapshot = null;
      checkedEvidence = null;
      if (feedbackHandle) feedbackHandle.reset();
      lastValid = {};
      if (check) check.disabled = true;
      card.querySelectorAll('.stack-answer[data-name]').forEach(function (item) {
        var editor = matrixEditors.get(item);
        // A syntax hint with syntaxattribute 0 is the box's initial text.
        if (editor) editor.reset(); else resetAnswer(item);
        item.removeAttribute('aria-invalid');
      });
      var output = card.querySelector('.stack-result');
      clearMath(output);
      output.replaceChildren();
      output.removeAttribute('data-state');
      card.querySelectorAll('.stack-validation, .stack-feedback').forEach(function (item) {
        clearMath(item);
        item.textContent = '';
        delete item.dataset.latex;
        delete item.dataset.state;
      });
      // Inputs were set without events: graphs restart from their initial state.
      card.dispatchEvent(new CustomEvent('ctm-stack:answers-replaced', {detail: {reason: 'clear'}}));
    }
    function renderVariant() {
      var variant = variantAt();
      card.dataset.stackVariantId=variant.id;
      card.dataset.stackVariantHash=variant.hash;
      var prompt = card.querySelector('.stack-prompt');
      if (prompt && variant) {
        destroyMatrices();
        clearMath(prompt);
        setAuthorHTML(prompt, variant.display.question_html, {places: placesOf(card)});
        accessibility(); mountMatrices(); groupChoices(card);
        math(prompt);
      }
      clear();
      var number = card.querySelector('.stack-variant-number');
      if (number) number.textContent = variant.proposal ? t(card,'variantProposal') : t(card,'variantChoice',{n:variant.n});
      var approval = card.querySelector('.stack-variant-approval');
      if (approval) approval.textContent = variant.proposal ? t(card,'unapprovedVariant') : '';
      card.dispatchEvent(new CustomEvent('ctm-stack:variant-accepted',{bubbles:true,detail:{label:card.dataset.ctmId || payload.id,variant:identity()}}));
    }
    // The file registry's script loads after the body: resolve again when the page is complete.
    if (document.readyState === 'complete') resolveFiles(card); else window.addEventListener('load', function () { resolveFiles(card); });
    function answerChanged(event) {
      if (event.target.matches('.stack-answer[data-name]') || event.target.closest('.stack-choice[data-name]')) {
        invalidate();
        if (storeHandle && !restoring) storeHandle.changed();
      }
    }
    card.addEventListener('input', answerChanged);
    // A group of radio buttons or checkboxes reports a change on the element inside the group.
    card.addEventListener('change', function (event) { if (event.target.closest('.stack-choice[data-name]') && !event.target.matches('select')) answerChanged(event); });
    card.addEventListener('reset', function () { clear(); });
    async function act(type, button) {
      var resultBox = card.querySelector('.stack-result');
      // A graph's last change must be in its input before the answers are read.
      if (window.CTMStackBoards && card.querySelector('.stack-jsxgraph')) await window.CTMStackBoards.flush(card);
      if (type === 'grade') {
        checkedEvidence = null;
        if (feedbackHandle) feedbackHandle.reset('run');
      }
      var generation = version;
      var variant = variantAt();
      var answers = readAnswers();
      var snapshot = JSON.stringify(answers);
      if (type === 'grade' && !native(card) && validatedSnapshot !== snapshot) {
        if (check) check.disabled = true;
        message(resultBox, t(card, 'validateFirst'), 'invalid');
        return;
      }
      button.disabled = true;
      message(resultBox, type === 'grade' ? t(card, 'checking', {backend: card.dataset.backend}) :
        type === 'validate' ? t(card, 'parsing') : t(card, 'runningTests'), 'loading');
      try {
        var verified = native(card) ? Object.keys(answers).filter(function (name) { return answers[name] !== '' && lastValid[name] !== undefined && sameText(lastValid[name], answers[name]); }) : undefined;
        var result = await evaluate(card, {type: type, question: payload.backend.question, variant: variant.plan, answers: answers, verified: verified}, function (stop) {
          var button = node('button', 'stack-stop', t(card, 'stop')); button.type = 'button';
          button.addEventListener('click', function () { button.disabled = true; stop(); });
          card.querySelector('.stack-actions').appendChild(button);
          return function () { button.remove(); };
        });
        if (result && result.superseded) return;
        if (generation !== version || JSON.stringify(readAnswers()) !== snapshot) return;
        if (native(card) && result.inputs && type !== 'tests') {
          // The inputs found valid are verified for their current text (STACK's second post).
          Object.keys(answers).forEach(function (name) {
            if (result.inputs[name] && result.inputs[name].valid === true) lastValid[name] = answers[name]; else delete lastValid[name];
          });
        }
        if (type === 'grade') {
          showGrade(card, result);
          checkedEvidence = { identity: responseIdentity(), summary: safeCheckEvidence(card, result) };
          if (storeHandle) storeHandle.result({score: result.score, status: result.status === 'invalid' ? 'invalid' : result.score >= 1 ? 'correct' : result.score > 0 ? 'partial' : 'wrong', variant: identity()});
        }
        else if (type === 'validate') {
          showValidation(card, result);
          validatedSnapshot = result.status === 'valid' ? snapshot : null;
          if (check) check.disabled = native(card) ? !hasAnswers() : validatedSnapshot === null;
        } else showTests(card, result);
        if (type === 'grade' || type === 'validate') {
          matrixEditors.forEach(function (editor, host) {
            var detail = (result.inputs || {})[host.dataset.name];
            // Only an explicit Python answer test supplies vector assessment.
            // These colors explain its result; PRT branches still award credit.
            editor.setState(type === 'grade' && result.status === 'graded' && detail &&
              detail.valid !== false && detail.assessment ? detail.assessment :
              {status: detail && detail.valid === false ? 'invalid' : 'empty'});
          });
        }
      } catch (error) {
        if (generation === version) {
          if (error.code === 'stack-stopped') message(resultBox, t(card, error.restarted ? 'stoppedRestarted' : 'stoppedInterrupted'), 'error');
          else {
            message(resultBox, error.kind === 'author' ? t(card, 'authorError', {reason: error.message || String(error)}) : t(card, 'errorCheck', {reason: error.message || String(error)}), 'error');
            if (error.kind !== 'author') {
              var retry = node('button', 'stack-retry', t(card, 'retryButton')); retry.type = 'button';
              retry.addEventListener('click', async function () {
                retry.disabled = true;
                try { await backendFor(card).restart('Retry'); await act(type, button); }
                catch (reason) { message(resultBox, t(card, 'errorCheck', {reason: reason.message || String(reason)}), 'error'); }
              }); resultBox.appendChild(retry);
            }
          }
        }
      } finally {
        if (type === 'grade') button.disabled = native(card) ? !hasAnswers() : validatedSnapshot !== JSON.stringify(readAnswers());
        else button.disabled = false;
      }
    }
    (function warming() {
      var state = backendFor(card);
      if (state.descriptor.warm !== true) return;
      var idle = window.requestIdleCallback || function (f) { return setTimeout(f, 800); };
      // Not at once: a page left within seconds should not start a 45 MB download.
      setTimeout(function () { idle(function () { state.prefetch(); }, {timeout: 4000}); }, 5000);
      var warmNow = function (reason) {
        var value = variantAt();
        if (value && value.plan) state.warm({type: 'warm', reason: reason, question: payload.backend.question, variant: value.plan, answers: {}});
      };
      card.addEventListener('focusin', function () { warmNow('focus'); });
      if (window.IntersectionObserver) {
        var dwell = 0;
        new IntersectionObserver(function (entries) {
          clearTimeout(dwell);
          if (entries[entries.length - 1].isIntersecting) dwell = setTimeout(function () { warmNow('view'); }, 400);
        }, {threshold: 0.1}).observe(card);
      }
    })();
    if (check) check.addEventListener('click', function () { act('grade', check); });
    if (validate) validate.addEventListener('click', function () { act('validate', validate); });
    var tests = card.querySelector('.stack-tests');
    if (tests) tests.addEventListener('click', function () { act('tests', tests); });
    var actions = card.querySelector('.stack-actions');
    if (actions) {
      var reset = node('button', 'stack-reset', t(card, 'resetButton'));
      reset.type = 'button';
      reset.addEventListener('click', function () { clear(); if (storeHandle) storeHandle.flush(); });
      actions.appendChild(reset);
    }
    function identity() { var value = variantAt(); return value.proposal ? null : {n: value.n, id: value.id, hash: value.hash}; }
    function accessibility() {
      card.querySelectorAll('.stack-validation, .stack-feedback').forEach(function (item, index) { item.id = card.dataset.stackId + '-detail-' + index; });
      card.querySelectorAll('.stack-answer[data-name]').forEach(function (item) {
        var spec = payload.common.inputs.find(function (input) { return input.name === item.dataset.name; });
        var label = spec && spec.label || item.dataset.name;
        item.setAttribute('aria-label', t(card, 'feedbackAnswer', {name: label}));
        var details = Array.from(card.querySelectorAll('.stack-validation, .stack-feedback')).filter(function (detail) { return detail.dataset.name === item.dataset.name || detail.classList.contains('stack-feedback'); });
        if (details.length) item.setAttribute('aria-describedby', details.map(function (detail) { return detail.id; }).join(' '));
        if (item.dataset.matrixSpec) {
          try { var matrix = JSON.parse(item.dataset.matrixSpec); matrix.label = label; item.dataset.matrixSpec = JSON.stringify(matrix); }
          catch (error) { /* mountMatrices removes a place that has no readable specification */ }
        }
      });
    }
    function storedInputs() {
      var result = {answers: {}, matrices: {}};
      card.querySelectorAll('.stack-answer[data-name]').forEach(function (input) {
        var editor = matrixEditors.get(input);
        if (editor) result.matrices[input.dataset.name] = editor.read(); else result.answers[input.dataset.name] = answerOf(input);
      });
      return result;
    }
    accessibility(); mountMatrices();
    if (!catalogReview && window.CTMStore && card.dataset.ctmSource) {
      storeHandle = window.CTMStore.register({component: 'ctm-stack', id: card.dataset.ctmId, element: card,
        source: card.dataset.ctmSource, save: card.dataset.ctmSave !== 'false', variant: identity,
        allowProposals: true,
        proposal: function () {var value=variantAt();return value.proposal?{id:value.id,hash:value.hash}:undefined;},
        seen: function () {return chooser?chooser.seen():[];},
        choice: function () {return chooser?chooser.state():{variant:identity(),seen:[]};},
        variants: function () { return payload.variants; },
        read: storedInputs, write: function (value, meta) {
          restoring = true;
          try {
            if (meta.variant) {
              var index=payload.variants.findIndex(function(item){return item.hash===meta.variant.hash && (Number.isSafeInteger(meta.variant.n) && item.n===meta.variant.n || item.id===meta.variant.id);});
              if(index>=0 && index!==selectedIndex){selectedIndex=index;renderVariant();}
            }
            card.querySelectorAll('.stack-answer[data-name]').forEach(function (input) {
              var editor = matrixEditors.get(input);
              if (editor && value.matrices && value.matrices[input.dataset.name]) editor.write(value.matrices[input.dataset.name]);
              else if (!editor) setAnswer(input, (value.answers || {})[input.dataset.name] || '');
            }); invalidate();
            card.dispatchEvent(new CustomEvent('ctm-stack:answers-replaced', {detail: {reason: 'restore'}}));
          } finally { restoring = false; }
        }, clear: clear});
    }
    if (!catalogReview && window.CTMVariants && window.CTMStore && typeof window.CTMStore.seed==='function') {
      chooser=window.CTMVariants.create({label:card.dataset.ctmId || payload.id,variants:payload.variants,allowProposals:true,
        saved:storeHandle && storeHandle.restoreChoice ? storeHandle.restoreChoice() : null});
      selectedIndex=payload.variants.indexOf(chooser.current());
    } else if(payload.variants.length>1) throw new Error('Shared STACK variant selection is unavailable. Update CTM Assessment.');
    renderVariant();
    var restored=storeHandle && storeHandle.restore();
    if(restored && ['changed','withdrawn'].includes(restored.state)) {
      var old=node('details','stack-withdrawn');
      old.appendChild(node('summary','',t(card,'savedVariantUnavailable')));
      old.appendChild(node('pre','',JSON.stringify(restored.record.inputs,null,2)));
      card.querySelector('.stack-toolbar').after(old);
    } else if(storeHandle && chooser && storeHandle.choice) storeHandle.choice(chooser.state());
    var nextVariant=card.querySelector('.stack-new-variant');
    if(nextVariant){
      nextVariant.disabled=payload.variants.length<2 && !(restored && ['changed','withdrawn'].includes(restored.state));
      nextVariant.addEventListener('click',function(){
        if(hasAnswers() && !window.confirm(t(card,'confirmNewVariant')))return;
        if(storeHandle)storeHandle.flush();
        chooser.next();selectedIndex=payload.variants.indexOf(chooser.current());renderVariant();
        var old=card.querySelector('.stack-withdrawn');if(old)old.remove();
        if(storeHandle && storeHandle.choice)storeHandle.choice(chooser.state());
        var prompt=card.querySelector('.stack-prompt');prompt.tabIndex=-1;prompt.focus();
      });
    }
    card.addEventListener('keydown', function (event) {
      if (event.key !== 'Enter' || event.shiftKey || !event.target.closest('.stack-answer') || event.target.closest('.stack-choice')) return;
      event.preventDefault(); if (check && !check.disabled) act('grade', check); else if (validate && !validate.disabled) act('validate', validate);
    });
    math(card);
  }

  // A card that cannot be set up (its data, its places or its inputs are wrong) is an error state of its own, and the other cards of the page start as usual.
  function failCard(card, error) {
    console.warn('CTM STACK card:', error);
    try {
      card.querySelectorAll('button').forEach(function (button) { button.disabled = true; });
      var prompt = card.querySelector('.stack-prompt');
      if (prompt) prompt.replaceChildren();
      var result = card.querySelector('.stack-result');
      if (result) {
        result.replaceChildren();
        result.dataset.state = 'error';
        var line = document.createElement('p');
        line.textContent = window.CTMLocales.format('ctm-stack', 'questionDataError', card.dataset.lang || 'en', {}) || 'The question data could not be read.';
        result.appendChild(line);
      }
    } catch (again) { /* the card stays as it is */ }
  }
  document.querySelectorAll('.ctm-stack:not(.stack-diagnostic)').forEach(function (card) {
    try { initialize(card); } catch (error) { failCard(card, error); }
  });
})();
