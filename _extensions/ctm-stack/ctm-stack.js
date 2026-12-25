(function () {
  'use strict';
  var current = document.currentScript;
  var backends = new Map();
  function t(card, key, args) {
    return window.CTMLocales.format('ctm-stack', key, card.dataset.lang || 'en', args || {});
  }
  var MATRIX_LABELS = ['matrixRows', 'matrixColumns', 'matrixAddRow', 'matrixRemoveRow', 'matrixAddColumn', 'matrixRemoveColumn', 'matrixSizeControls', 'emptyMatrix',
    'matrixCell', 'matrixRow', 'matrixColumn', 'matrixCellStatus', 'statusCorrect', 'statusDependent', 'statusPartial', 'statusIncorrect', 'statusInvalid', 'statusError'];
  function matrixLabels(card) {
    var table = window.CTMLocales.table('ctm-stack', card.dataset.lang || 'en');
    return Object.fromEntries(MATRIX_LABELS.map(function (key) { return [key, table[key]]; }));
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
    // Start preparing Maxima when a card stays in view or receives focus.
    // A reader who never reaches a card need not download its runtime.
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
  function evaluate(card, payload, onSlow, retry) {
    var state = backendFor(card), key = card.dataset.stackId + ':' + payload.type;
    return new Promise(function (resolve, reject) {
      state.queue = state.queue.filter(function (item) {
        if (item.key !== key) return true;
        item.resolve({superseded: true}); return false;
      });
      state.queue.push({key: key, resolve: resolve, reject: reject, payload: payload, card: card, onSlow: onSlow, retry: retry});
      pump(state);
    });
  }
  async function pump(state) {
    if (state.active) return;
    state.active = true;
    while (state.queue.length) {
      let job = state.queue.shift(), slowTimer, ceiling, cancelSlow, stopping, stopped = false, stopResult, restarting;
      try {
        // A restart affects every card using this backend. Wait for the
        // active calculation to finish before restarting for this job.
        if (job.retry) await state.restart('Retry');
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
        // The check of the lines of an equivalence reasoning answer is short work on a line that a person can read: one that takes longer than half a
        // minute is too large, and says so (the text of the equiv catalogue), not the generic message of the calculation.
        var linesCheck = job.payload.type === 'validate' && !!job.card.querySelector('.stack-equiv');
        var limit = new Promise(function (_, reject) {
          ceiling = setTimeout(function () {
            restarting = state.restart('Calculation ceiling').catch(function () {});
            reject({kind: 'runtime', code: 'stack-timeout', message: t(job.card, 'calculationTimeout'), restarted: true, tooLarge: linesCheck});
          }, linesCheck ? 30000 : Math.max(120000, ms * 6));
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
        if (restarting) await restarting;
      }
    }
    state.active = false;
  }
  var mathQueue = Promise.resolve();
  var SAFE_MATHJAX = {allow: {URLs: 'safe', classes: 'none', cssIDs: 'none', styles: 'none'},
    safeProtocols: {http: true, https: true, file: false, javascript: false, data: false}};
  // The TeX that reaches MathJax is written by the author of a question or contains words of a learner. MathJax lets TeX write links (\href, \url),
  // ids, classes and styles into the page (a link with the scheme javascript: runs script when it is clicked, an id names a member of the window,
  // a style loads a url), set attributes (\data, \mmlToken, \bbox), load extensions (\require, which is refused whole), build a command from text
  // (\csname) and define or redefine something that MathJax keeps for every later formula of the page, outside the card too: a macro, an environment, a
  // delimiter, a colour, a tag form, an option (\def, \newcommand, \DeclarePairedDelimiter, \definecolor, \newtagform, \mathtoolsset, \setOptions,
  // \begingroup ...). The control words that define are listed by scripts/mathjax-defining-macros.mjs, which finds them in the packages of MathJax 3 and 4
  // (every macro and every environment of every TeX package is converted with a set of arguments and the state of the TeX input jax is compared before and
  // after), and the block below is what it writes. Whatever MathJax's own configuration is (the page may have loaded it before this component), the text
  // that is typeset has none of them: the control word is written with a zero-width space after its backslash, which TeX reads as another, undefined,
  // command. This list is one defence; the other does not depend on it: the state of the TeX input jax is kept before each formula of a card and put back
  // right after it (snapshotTeX and restoreTeX below). The build refuses such text in a question (author-compiler.mjs, the same list).
  // BEGIN generated-macros (scripts/mathjax-defining-macros.mjs, MathJax 3.2.2, 4.1.3; do not edit by hand)
  // writing: href url cssId class style unicode data mmlToken csname bbox html[A-Za-z]* require
  // defining: DeclareMathOperator DeclarePairedDelimiter DeclarePairedDelimiterX DeclarePairedDelimiterXPP DeclarePairedDelimiters DeclarePairedDelimitersX DeclarePairedDelimitersXPP Newextarrow Require begingroup begingroupSandbox colorlet def definecolor definecolorset edef endgroup futurelet gdef global let mathtoolsset newcolumntype newcommand newenvironment newgathered newtagform providecommand renewcommand renewenvironment renewgathered renewtagform require setOptions usetagform xdef
  // environments: (none)
  // mathjax: 3.2.2 4.1.3
  var WRITING_TEX = "bbox|class|csname|cssId|data|href|html[A-Za-z]*|mmlToken|require|style|unicode|url";
  var DEFINING_TEX = "DeclareMathOperator|DeclarePairedDelimiter|DeclarePairedDelimiterX|DeclarePairedDelimiterXPP|DeclarePairedDelimiters|DeclarePairedDelimitersX|DeclarePairedDelimitersXPP|Newextarrow|Require|begingroup|begingroupSandbox|colorlet|def|definecolor|definecolorset|edef|endgroup|futurelet|gdef|global|let|mathtoolsset|newcolumntype|newcommand|newenvironment|newgathered|newtagform|providecommand|renewcommand|renewenvironment|renewgathered|renewtagform|require|setOptions|usetagform|xdef";
  var DEFINING_ENVIRONMENTS = "";
  // END generated-macros
  var UNSAFE_TEX = new RegExp('\\\\(?:(?:' + WRITING_TEX + '|' + DEFINING_TEX + ')(?![A-Za-z])'
    + (DEFINING_ENVIRONMENTS ? '|begin\\s*\\{\\s*(?:' + DEFINING_ENVIRONMENTS + ')\\s*\\}' : '') + ')', 'g');
  // The text that this component hands to MathJax is neutralised wherever it is: every text node of what is typeset, whatever its tag or class (MathJax
  // typesets inside a <pre> or <code> that has its processing class, and the page decides which classes those are), except the nodes that hold data for the
  // card's own scripts (a <script> or <style>, a <textarea>), which MathJax reads only when the page names a class for them and which no text of an author or a
  // learner can reach (the clean-up below drops them, and the classes that steer MathJax).
  var NO_TEX = {SCRIPT: 1, STYLE: 1, TEXTAREA: 1};
  function neutraliseText(text) {
    if (texTests.noNeutralise) return text;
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
  // The state of the TeX input jax is kept before each formula of a card is read and put back right after it (the filters run one directly after the
  // other, inside one synchronous conversion: nothing of the page is typeset in between). A formula whose conversion stopped before its post filter ran
  // is put back by the next one, and at the end of the card's typesetting (math()). What the formulas of one card may share while it is typeset, its
  // labels and equation numbers (`\label`, `\eqref`), is kept from the first formula of the card to the end of its typesetting (texCard), and is put back
  // then: another card, and the page, never see it.
  var texState = null, texCard = null;
  var texTests = {noNeutralise: false};
  function putBack() { var state = texState; texState = null; restoreTeX(state, 'formula'); }
  function endCard() { var card = texCard; texCard = null; if (card) restoreTeX(card.state, 'card'); }
  function cardOf(item) {
    var node = item && item.start && item.start.node;
    var element = node && (node.nodeType === 1 ? node : node.parentElement);
    return element && element.closest ? element.closest('.ctm-stack') : null;
  }
  function guardTeX(args) {
    putBack();
    var card = cardOf(args.math);
    if (texCard && texCard.element !== card) endCard();
    if (!card) return;
    if (typeof args.math.math === 'string') args.math.math = neutraliseText(args.math.math);
    texState = snapshotTeX(args.data);
    if (!texState) throw new Error('The TeX state of MathJax cannot be kept, so the formula is not read.');
    if (!texCard) texCard = {element: card, state: texState};
  }
  function guardTree(args) {
    if (!cardOf(args.math)) return;
    putBack();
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
  // BEGIN tex-state (scripts/mathjax-defining-macros.mjs runs this section against MathJax 3 and 4, so that it holds nothing but the two functions below)
  // The state that TeX of a card could leave in the page's MathJax whatever macro does it, and put back after the card is typeset: the tables of macros,
  // environments, delimiters and characters that the TeX input jax looks in (a `\newcommand` or `\DeclarePairedDelimiter` adds to them), its options
  // (`\setOptions`, `\mathtoolsset`), the data of its packages (the colours of `\definecolor`) and its tag counters, labels and tag forms (`\newtagform`).
  // The names of the macros that do this are refused as well (UNSAFE_TEX); this does not depend on that list. `null` when the jax has none of this to
  // look at (`options` is the jax's parseOptions), and then the cards' math is not typeset.
  // Not part of it is what says that a package of MathJax is loaded: the list of packages that `\require` and the autoload extension keep (the
  // packageData entry `require`) and the autoload tables that lose a name when its package is loaded. That only grows, is what any page that uses the
  // package has, and a formula that is read again after MathJax loaded a package for it (it retries it, which is why a formula that names a package of
  // the autoload extension is read two or three times) must find the package in place. The state that a package adds to the jax when it is loaded is
  // kept as well (guardPackages puts the state of the formula back before the package is added and takes it again after).
  function snapshotTeX(options) {
    var handlers = options && options.handlers && options.handlers.map;
    if (!options || !handlers || typeof handlers.forEach !== 'function' || !options.options || typeof options.options !== 'object') return null;
    var tables = new Map(), budget = {left: 400000}, seen = new Map(), lists = [], subs = new Map(handlers);
    handlers.forEach(function (sub) {
      // The maps that a sub handler looks in, and its fallbacks, are lists that a package may add to (MathJax 4's \begingroup puts new maps in them).
      ['_configuration', '_fallback'].forEach(function (name) {
        var list = sub && sub[name];
        if (list && Array.isArray(list.items)) lists.push({list: list, items: list.items.slice()});
      });
      var list = sub && sub._configuration;
      if (!list || typeof list[Symbol.iterator] !== 'function') return;
      for (var entry of list) {
        var table = entry && entry.item && entry.item.map;
        if (table instanceof Map && !tables.has(table) && !/^autoload-/.test(String(entry.item.name))) tables.set(table, new Map(table));
      }
    });
    function plain(value) {
      var proto = Object.getPrototypeOf(value);
      return proto === Object.prototype || proto === null;
    }
    // A container is copied with what it holds: maps, sets, arrays and plain objects as deep as they go (to 8 levels), and an instance of a class (a colour
    // model, the tags object) with its own properties, but not the instances inside it (they are the jax, the document, the tree). A map may leave keys out (`skip`).
    function capture(value, depth, instances, skip) {
      if (value === null || typeof value !== 'object' || depth < 0) return {value: value};
      if (seen.has(value)) return seen.get(value);
      var kind = value instanceof Map ? 'map' : value instanceof Set ? 'set' : Array.isArray(value) ? 'array' : plain(value) ? 'object' : instances > 0 ? 'instance' : null;
      if (!kind || (typeof Node !== 'undefined' && value instanceof Node) || value === window) return {value: value};
      if (--budget.left < 0) throw new Error('The TeX state is too large to keep.');
      var node = {kind: kind, target: value};
      seen.set(value, node);
      var below = kind === 'instance' ? 0 : instances;
      if (kind === 'map') {
        node.skip = skip || null;
        node.order = Array.from(value.keys());
        node.entries = Array.from(value).filter(function (entry) { return !(skip && skip.has(entry[0])); }).map(function (entry) { return [entry[0], capture(entry[1], depth - 1, below)]; });
      }
      else if (kind === 'set') node.entries = Array.from(value);
      else if (kind === 'array') node.entries = value.map(function (item) { return capture(item, depth - 1, below); });
      else node.entries = Object.keys(value).map(function (key) { return [key, capture(value[key], depth - 1, below)]; });
      return node;
    }
    var state = {tables: tables, lists: lists, handlers: handlers, subs: subs, options: capture(options.options, 8, 1),
      packages: options.packageData instanceof Map ? capture(options.packageData, 8, 1, new Set(['require'])) : null,
      tags: options.tags && typeof options.tags === 'object' ? capture(options.tags, 6, 1) : null,
      // (the column types that \newcolumntype adds, in MathJax 4)
      columns: options.columnParser && typeof options.columnParser === 'object' ? capture(options.columnParser, 4, 1) : null};
    return state;
  }
  // Puts the state back. `scope` is 'formula' (what a formula of a card changed, except what the formulas of one card share: the labels, the ids and the
  // counter of the equations), 'card' (that alone) or nothing (all of it).
  function restoreTeX(state, scope) {
    if (!state) return;
    var done = new Set(), shared = new Set(['allLabels', 'allIds', 'allCounter', 'counter']);
    function bring(node, skip) {
      if (!node.kind) return node.value;
      if (done.has(node)) return node.target;
      done.add(node);
      var target = node.target;
      if (node.kind === 'map') {
        // (the keys that are left out keep the value that they have now, and their place)
        var left = new Map();
        if (node.skip) node.skip.forEach(function (key) { if (target.has(key)) left.set(key, target.get(key)); });
        target.clear();
        var kept = new Map(node.entries);
        node.order.forEach(function (key) { if (left.has(key)) target.set(key, left.get(key)); else if (kept.has(key)) target.set(key, bring(kept.get(key))); });
        left.forEach(function (value, key) { if (!target.has(key)) target.set(key, value); });
      }
      else if (node.kind === 'set') { target.clear(); node.entries.forEach(function (item) { target.add(item); }); }
      else if (node.kind === 'array') { target.length = 0; node.entries.forEach(function (item) { target.push(bring(item)); }); }
      else {
        var keep = new Set(node.entries.map(function (entry) { return entry[0]; }));
        Object.keys(target).forEach(function (key) { if (!keep.has(key) && !(skip && skip.has(key))) delete target[key]; });
        node.entries.forEach(function (entry) {
          if (skip && skip.has(entry[0])) return;
          var value = bring(entry[1]); if (target[entry[0]] !== value) target[entry[0]] = value;
        });
      }
      return target;
    }
    if (scope === 'card') {
      var tags = state.tags;
      if (tags && tags.kind === 'instance') tags.entries.forEach(function (entry) {
        if (!shared.has(entry[0])) return;
        var value = bring(entry[1]); if (tags.target[entry[0]] !== value) tags.target[entry[0]] = value;
      });
      return;
    }
    // The handlers first (the lists of maps that a package added to are put back before the tables of the maps are).
    var same = state.handlers.size === state.subs.size;
    if (same) state.subs.forEach(function (sub, type) { if (state.handlers.get(type) !== sub) same = false; });
    if (!same) { state.handlers.clear(); state.subs.forEach(function (sub, type) { state.handlers.set(type, sub); }); }
    state.lists.forEach(function (entry) {
      var items = entry.list.items, equal = items.length === entry.items.length;
      if (equal) for (var i = 0; i < items.length; i++) if (items[i] !== entry.items[i]) { equal = false; break; }
      if (!equal) { items.length = 0; entry.items.forEach(function (item) { items.push(item); }); }
    });
    state.tables.forEach(function (copy, table) {
      var alike = table.size === copy.size;
      if (alike) copy.forEach(function (value, key) { if (!table.has(key) || table.get(key) !== value) alike = false; });
      if (alike) return;
      table.clear();
      copy.forEach(function (value, key) { table.set(key, value); });
    });
    [state.options, state.packages, state.columns].forEach(function (node) { if (node) bring(node); });
    if (state.tags) bring(state.tags, scope === 'formula' ? shared : null);
  }
  // END tex-state
  // A package that MathJax adds to its TeX input jax while a formula of a card is read (the autoload extension loads the package of a command that the page
  // did not name before: \boldsymbol, \cancel, \bra, \enclose, a CD, a prooftree, and MathJax 4 loads the packages of a page that way) is the page's from then
  // on, whoever's formula it was: the state that the formula changed before the package is added is put back, the package is added to the state that the
  // page has, and the state that is put back after the formula is the one with the package in it. (Putting back the state from before the package would
  // take the package from the jax while MathJax's own list says that it is loaded, and MathJax would add it again for every formula that names it, each
  // time with its filters, or, for a package that asks to read the formula again, never finish.)
  function guardPackages(jax) {
    var configuration = jax.configuration;
    if (!configuration || typeof configuration.add !== 'function' || configuration.add.ctmStackHook) return;
    var add = configuration.add;
    var hook = function () {
      if (!texState) return add.apply(this, arguments);
      restoreTeX(texState, 'formula');
      try { return add.apply(this, arguments); }
      finally {
        var state = snapshotTeX(jax.parseOptions);
        if (!state) throw new Error('The TeX state of MathJax cannot be kept, so the formula is not read.');
        texState = state;
      }
    };
    hook.ctmStackHook = true;
    configuration.add = hook;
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
      if (!snapshotTeX(jax.parseOptions)) return false;
      jax.preFilters.add(guardTeX, -10); jax.postFilters.add(guardTree, -10);
      guardPackages(jax);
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
  // A MathJax whose script has not run yet (the page loads it with `defer`, as newer Quarto does, or with `async`) is still the page's configuration object
  // or nothing at all: the hook `startup.ready`, which MathJax calls when its components are loaded and before it queues the typesetting of the page, is put
  // on the configuration object (a new one if the page made none: Quarto 1.11 emits the script and no configuration), so that the filters are in the moment
  // its document and TeX input jax exist and before anything of the page is typeset. A configuration that the page assigns later, whole, is hooked as it is
  // assigned, and the object that MathJax makes of it (it assigns `window.MathJax` once more) takes the place of the accessor that does this.
  function readyHook(config) {
    if (!config.startup || typeof config.startup !== 'object') config.startup = {};
    var previous = config.startup.ready;
    if (typeof previous === 'function' && previous.ctmStackHook) return;
    var hook = function () {
      var result = typeof previous === 'function' ? previous.apply(this, arguments) : window.MathJax.startup.defaultReady();
      guardMathJax(window.MathJax);
      return result;
    };
    hook.ctmStackHook = true;
    config.startup.ready = hook;
  }
  (function hookReady() {
    try {
      var present = window.MathJax;
      if (present && typeof present === 'object') {
        if (!present.version && !(present.startup && present.startup.document)) readyHook(present);
        return;
      }
      // Nothing yet, and a MathJax script that has not run: take the place of the page's configuration until MathJax replaces it.
      if (present !== undefined || !document.querySelector('script[src*="mathjax" i]')) return;
      var held;
      Object.defineProperty(window, 'MathJax', {configurable: true, enumerable: true,
        get: function () { return held; },
        set: function (value) {
          held = value;
          if (value && typeof value === 'object' && !value.version && !(value.startup && value.startup.document)) { try { readyHook(value); } catch (error) { console.warn('CTM STACK math guard:', error); } }
          else Object.defineProperty(window, 'MathJax', {configurable: true, enumerable: true, writable: true, value: value});
        }});
      window.MathJax = {};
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
  function mathJaxStarted() { return !!(window.MathJax && window.MathJax.startup && window.MathJax.startup.promise && typeof window.MathJax.startup.promise.then === 'function'); }
  function mathJaxScripts() {
    return Array.from(document.querySelectorAll('script[src]')).filter(function (script) { return /mathjax/i.test(script.getAttribute('src')); });
  }
  // Waits until MathJax has started, or until it is clear that it will not: every script of the page that names MathJax has loaded or failed, or the page has loaded
  // completely (every script, `defer` and `async` ones too, has run or failed by then), or a ceiling that is long and counted once.
  function mathJaxSettled() {
    return new Promise(function (resolve) {
      var scripts = mathJaxScripts(), open = scripts.length, timer = null, limit = null, finished = false;
      function finish() {
        if (finished) return;
        finished = true; clearInterval(timer); clearTimeout(limit); window.removeEventListener('load', finish);
        scripts.forEach(function (script) { script.removeEventListener('load', reported); script.removeEventListener('error', reported); });
        resolve();
      }
      function reported() { if (--open <= 0) setTimeout(finish, 0); }
      if (mathJaxStarted() || !scripts.length) { finish(); return; }
      scripts.forEach(function (script) { script.addEventListener('load', reported); script.addEventListener('error', reported); });
      window.addEventListener('load', finish, {once: true});
      if (document.readyState === 'complete') { finish(); return; }
      timer = setInterval(function () { if (mathJaxStarted()) finish(); }, 25);
      limit = setTimeout(finish, 60000);
    });
  }
  // MathJax as this component starts it: its ui/safe extension limits what the TeX of a question may write into the page (a link that is not http or https,
  // an id, a class, a style). A configuration that the page made (or that readyHook made) is kept and given the extension.
  function startOwnMathJax() {
    var config = window.MathJax;
    if (!config || typeof config !== 'object') config = window.MathJax = {};
    if (!config.tex) config.tex = {inlineMath: [['\\(', '\\)']], displayMath: [['\\[', '\\]']]};
    if (!config.loader || typeof config.loader !== 'object') config.loader = {};
    if (!Array.isArray(config.loader.load)) config.loader.load = [];
    if (config.loader.load.indexOf('ui/safe') < 0) config.loader.load.push('ui/safe');
    if (!config.options || typeof config.options !== 'object') config.options = {};
    if (!config.options.safeOptions) config.options.safeOptions = SAFE_MATHJAX;
    readyHook(config);
    var card = document.querySelector('.ctm-stack');
    var runtime = window.MathExerciseRuntime;
    if (runtime && typeof runtime.loadScript === 'function') return runtime.loadScript(card.dataset.mathjax);
    return new Promise(function (resolve, reject) {
      var script = document.createElement('script');
      script.src = card.dataset.mathjax; script.async = true;
      script.onload = function () { resolve(); };
      script.onerror = function () { reject(new Error('MathJax did not load.')); };
      document.head.appendChild(script);
    });
  }
  // The MathJax that the cards use is decided once (the first card asks, every card gets the same answer, a failure too) and a card never waits for it again.
  // The math of a card is typeset only by a MathJax that is limited: one that this component started with ui/safe, or one whose TeX input jax has the filters of
  // guardMathJax. Any other MathJax of the page (MathJax 2, one whose script failed and left a configuration only) is not used for a card: its TeX stays text.
  // A promise that MathJax makes, with a ceiling: a MathJax that never answers (a script that did not load all of itself, a font that never arrives) costs a
  // card this long and no more, and its math stays text.
  function within(promise, milliseconds, what) {
    return new Promise(function (resolve, reject) {
      var timer = setTimeout(function () { reject(new Error(what + ' did not finish in ' + Math.round(milliseconds / 1000) + ' s')); }, milliseconds);
      Promise.resolve(promise).then(function (value) { clearTimeout(timer); resolve(value); }, function (error) { clearTimeout(timer); reject(error); });
    });
  }
  var mathJaxChoice = null;
  function ensureMathJax() {
    if (!mathJaxChoice) mathJaxChoice = (async function () {
      await mathJaxSettled();
      var own = false;
      if (!mathJaxStarted()) {
        var present = window.MathJax;
        if (present && typeof present === 'object' && (present.version || present.Hub || (present.startup && present.startup.document))) throw new Error('The MathJax of this page is not one that this card can limit.');
        await startOwnMathJax();
        own = true;
      }
      await within(window.MathJax.startup.promise, 120000, 'The start of MathJax');
      if (typeof window.MathJax.typesetPromise !== 'function') throw new Error('MathJax did not expose a typesetting API.');
      if (!guardMathJax(window.MathJax) && !own) throw new Error('The MathJax of this page has no filters that this card can use.');
      return window.MathJax;
    })();
    return mathJaxChoice;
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
  // Author HTML. The text of a question, its feedback and the feedback of its trees are written by the question's author, which the page treats as
  // untrusted. Everything is an allow list and a name that is not on a list is removed (fail closed): the text is parsed into an inert template,
  // every element is kept, unwrapped (its content stays) or removed (with its content) by its tag, and every attribute of a kept element is kept only
  // if it is on that element's list and its value has the form that the list names. Nothing of the text is ever serialized and parsed again.
  //
  // What the page's own scripts do with an element is why the lists are short. Quarto's scripts (and Bootstrap's data API) find their elements by
  // class (a.quarto-xref, .code-copy-button, [class*="column-"], .anchored, ...), by role (a[role=doc-noteref], a[role=doc-biblioref]), by data
  // attributes (data-bs-toggle, data-bs-target, data-bs-content, data-footnote-href, data-cites, data-scroll-target, data-original-href, ...), by id
  // (#quarto-header, anchors, TOC targets) and by tag (aside, mark, a), and act on them: a.quarto-xref fetches its href and puts the page that it gets
  // into a tooltip as HTML. So an element of the author's keeps no id, no data attribute, no name, no form or target attribute and no event handler;
  // keeps only a role that does nothing (ROLES); keeps only the classes of SAFE_CLASSES, which nothing on a page selects (tests/quarto_hooks_browser.py
  // checks every selector that the scripts of a built page use against a hostile text, in the Quarto of CI and in a newer one); and keeps a link only
  // if it goes to a web address, a mail address or a file of the question. The tags that Quarto's layout and search scripts act on (aside, main, nav,
  // header, footer, section, article, mark) and the form elements are not kept.
  //
  // The places of the card (the inputs, the validations, the feedback of a tree, the boards) are not in the author's text: the build says where each one
  // stands (`question_places`) and the page makes it itself (questionFragment, makePlace).
  var SAFE_HTML = new Set(('a abbr b bdi bdo big blockquote br caption center cite code col colgroup dd del details dfn div dl dt em figcaption figure font '
    + 'h1 h2 h3 h4 h5 h6 hr i img ins kbd li ol p pre q rp rt ruby s samp small source span strike strong sub summary sup table tbody td tfoot th thead time tr tt '
    + 'u ul var video audio wbr').split(' '));
  var DROP_HTML = new Set(('script style iframe frame frameset object embed applet link meta base template noscript form textarea button title head xmp '
    + 'plaintext noembed noframes math dialog portal slot canvas map area track param select option optgroup datalist input keygen').split(' '));
  var SAFE_SVG = new Set(('svg g path circle ellipse line polyline polygon rect text tspan defs clippath lineargradient radialgradient stop title desc symbol').split(' '));
  var SAFE_SVG_ATTRIBUTES = new Set(('width height viewbox x y x1 y1 x2 y2 cx cy r rx ry d points fill stroke stroke-width stroke-linecap stroke-linejoin stroke-miterlimit '
    + 'stroke-dasharray stroke-dashoffset stroke-opacity fill-opacity fill-rule clip-rule opacity transform font-family font-size font-style font-weight text-anchor '
    + 'dominant-baseline text-decoration paint-order offset stop-color stop-opacity gradientunits gradienttransform preserveaspectratio dx dy').split(' '));
  // The classes of the texts of the corpus (the 2691 questions: question text, feedback, hints, [[facts]]) and of STACK's own markup that style something
  // and that nothing selects: HELM_* (the HELM workbooks' layout), proof*, atto_image_button_* (the editor's image alignment), fa* (icons, where the page has
  // an icon font), img-fluid and img-responsive, btn and btn-secondary (the title of a [[hint]]), correct, incorrect and partiallycorrect (STACK's feedback
  // symbols) and the plain words below. The classes `math`, `inline` and `display` of the corpus are not kept: pandoc's and Quarto's own scripts find the
  // elements that carry `math` (to typeset them with KaTeX), and MathJax needs none of them. No class of the card (stack-*, ctm-*), of MathJax (mjx-*,
  // MathJax*, the processing and ignore classes) or of Quarto and Bootstrap that does something is on the list.
  var SAFE_CLASSES = new Set(('HELM_parts HELM_parts_inline HELM_exercise HELM_solution HELM_figure HELM_table HELM_example HELM_keypoint '
    + 'proof proof-block proof-line proof-num proof-step atto_image_button_text-bottom atto_image_button_middle fa fa-check fa-times fa-adjust '
    + 'img-fluid img-responsive btn btn-secondary correct incorrect partiallycorrect partially noindent header center odd definition nolink multilang '
    + 'free-text-container editor-indent').split(' '));
  // Roles that do nothing (Quarto looks for doc-noteref, doc-biblioref, doc-toc and others; Bootstrap-style widgets for tab, tablist, dialog, ...).
  var ROLES = new Set(['presentation', 'none', 'img']);
  var WEB_URL = /^(?:https?:\/\/|mailto:|ctm-stack-file:)/i, IMAGE_URL = /^(?:https?:\/\/|ctm-stack-file:|data:image\/(?:png|jpe?g|gif|webp)[;,])/i;
  // A value with a control character or a space inside the scheme could be read by the browser as another scheme: it is not kept at all.
  function urlValue(value, pattern) {
    var text = String(value).replace(/^[\u0000-\u0020]+|[\u0000-\u0020]+$/g, '');
    return /[\u0000-\u001f\u007f-\u009f\u2028\u2029]/.test(text) || !pattern.test(text) || text.length > 100000 ? null : text;
  }
  var COLOR = /^(?:#[0-9a-f]{3,8}|rgba?\(\s*[0-9.]+%?\s*(?:,\s*[0-9.]+%?\s*){2,3}\)|hsla?\(\s*[0-9.]+(?:deg)?\s*,\s*[0-9.]+%\s*,\s*[0-9.]+%\s*(?:,\s*[0-9.]+%?\s*)?\)|[a-z]{3,24})$/i;
  // A length in a style is bounded and is never negative, and is never relative to the window (vw, vh, vmin, vmax and the dynamic, large and small ones,
  // container units): a style is there to set text and tables, and a length that moves a box (a negative margin, a text indent, a vertical align) or makes it
  // larger than a page lets an element of one question paint over the controls of another card or over the page. `max` is the largest value in px
  // (1em, 1rem and the like count 16), `percent` the largest percentage. 0 needs no unit; `words` are the keywords that the property takes besides.
  var UNIT_PX = {px: 1, pt: 4 / 3, pc: 16, cm: 96 / 2.54, mm: 96 / 25.4, 'in': 96, em: 16, rem: 16, ex: 8, ch: 8};
  var LENGTH_VALUE = /^([0-9]{1,6}(?:\.[0-9]{1,6})?|\.[0-9]{1,6})(px|pt|pc|cm|mm|in|em|rem|ex|ch|%)?$/i;
  function lengthIn(text, options) {
    var found = LENGTH_VALUE.exec(text);
    if (!found) return !!(options.words && options.words.test(text));
    var number = Number(found[1]), unit = found[2] ? found[2].toLowerCase() : '';
    if (!unit) return number === 0 || !!options.number && number <= options.number;
    return unit === '%' ? number <= (options.percent === undefined ? 0 : options.percent) : number * UNIT_PX[unit] <= options.max;
  }
  function lengthRule(options) {
    return {test: function (value) {
      var parts = String(value).split(' ');
      return parts.length <= (options.many || 1) && parts.every(function (part) { return lengthIn(part, options); });
    }};
  }
  var SIZE = {max: 1600, percent: 100, words: /^auto$/i}, SIZE_NONE = {max: 1600, percent: 100, words: /^(?:auto|none)$/i};
  var SPACE = {max: 320, percent: 100}, MARGIN = {max: 320, percent: 100, words: /^auto$/i};
  var FONT_SIZE = {max: 96, percent: 600, words: /^(?:xx-small|x-small|small|medium|large|x-large|xx-large|smaller|larger)$/i};
  var VERTICAL = {max: 96, percent: 400, words: /^(?:baseline|top|middle|bottom|sub|super|text-top|text-bottom)$/i};
  var LINE_HEIGHT = {max: 96, percent: 500, number: 5, words: /^normal$/i};
  var WORD = function (words) { return new RegExp('^(?:' + words + ')$', 'i'); };
  var BORDER_WIDTH = {max: 20, words: /^(?:thin|medium|thick)$/i}, BORDER_STYLE = WORD('none|solid|dashed|dotted|double|hidden');
  var BORDER = {test: function (value) {
    var seen = {width: 0, style: 0, color: 0}, parts = String(value).replace(/\([^)]*\)/g, function (call) { return call.replace(/ /g, ''); }).split(' ');
    return parts.length <= 3 && parts.every(function (part) {
      var kind = BORDER_STYLE.test(part) ? 'style' : COLOR.test(part) && !/^(?:thin|medium|thick)$/i.test(part) && !LENGTH_VALUE.test(part) ? 'color' : lengthIn(part, BORDER_WIDTH) ? 'width' : null;
      return kind && !seen[kind]++;
    });
  }};
  // The properties that a style attribute may set, each with the values it may take. No position, no z-index, no overflow, no content, no cursor, no
  // transform (or translate, scale, rotate), no inset, no clip-path, mask, filter, outline or box-shadow, no url(), no var(), no custom property, no
  // !important, and no length that is negative, that is relative to the window or that is larger than the rule says (above). Together with the boxes that
  // hold the text of a question (ctm-stack.css: they cut off what is outside them), a style cannot cover or move the page's own controls or load anything.
  var STYLE_PROPERTIES = {
    'text-align': WORD('left|right|center|justify|start|end'), 'vertical-align': lengthRule(VERTICAL),
    'font-size': lengthRule(FONT_SIZE),
    'font-weight': WORD('normal|bold|bolder|lighter|[1-9]00'), 'font-style': WORD('normal|italic|oblique'),
    'font-family': /^(?:'[A-Za-z0-9 \-]{1,40}'|"[A-Za-z0-9 \-]{1,40}"|[A-Za-z0-9\-]{1,40})(?:\s*,\s*(?:'[A-Za-z0-9 \-]{1,40}'|"[A-Za-z0-9 \-]{1,40}"|[A-Za-z0-9\-]{1,40})){0,5}$/,
    'color': COLOR, 'background': COLOR, 'background-color': COLOR,
    'width': lengthRule(SIZE), 'height': lengthRule(SIZE), 'min-width': lengthRule(SIZE), 'max-width': lengthRule(SIZE_NONE), 'min-height': lengthRule(SIZE), 'max-height': lengthRule(SIZE_NONE),
    'margin': lengthRule(Object.assign({many: 4}, MARGIN)), 'padding': lengthRule(Object.assign({many: 4}, SPACE)),
    'margin-left': lengthRule(MARGIN), 'margin-right': lengthRule(MARGIN), 'margin-top': lengthRule(MARGIN), 'margin-bottom': lengthRule(MARGIN),
    'padding-left': lengthRule(SPACE), 'padding-right': lengthRule(SPACE), 'padding-top': lengthRule(SPACE), 'padding-bottom': lengthRule(SPACE),
    'display': WORD('block|inline|inline-block|none|table|table-row|table-cell|list-item'), 'float': WORD('left|right|none'), 'clear': WORD('left|right|both|none'),
    'list-style': /^(?:(?:none|disc|circle|square|decimal|lower-alpha|upper-alpha|lower-roman|upper-roman|lower-latin|upper-latin|inside|outside)(?: |$)){1,3}$/i, 'list-style-type': WORD('none|disc|circle|square|decimal|lower-alpha|upper-alpha|lower-roman|upper-roman|lower-latin|upper-latin'),
    'border': BORDER, 'border-top': BORDER, 'border-bottom': BORDER, 'border-left': BORDER, 'border-right': BORDER,
    'line-height': lengthRule(LINE_HEIGHT), 'white-space': WORD('normal|nowrap|pre|pre-wrap|pre-line'),
    'text-decoration': WORD('none|underline|overline|line-through|(?:underline|overline|line-through)(?: (?:underline|overline|line-through))*'), 'text-indent': lengthRule({max: 320, percent: 50}),
    'counter-reset': /^[a-z][a-z0-9_-]{0,30}(?: -?[0-9]{1,3})?$/i,
  };
  function cleanStyle(value) {
    // A comment, an escape, a markup character, a brace, `!important` or a function other than calc and the colours makes the whole attribute go (calc is
    // read, and no property takes it: its value is dropped alone).
    var plain = String(value).replace(/(?:calc|rgba?|hsla?)\([^()]*\)/gi, '');
    if (/[\\<>@{}!()]|\/\*|expression/i.test(plain)) return null;
    var kept = [];
    String(value).split(';').forEach(function (declaration) {
      var at = declaration.indexOf(':');
      if (at < 0) return;
      var name = declaration.slice(0, at).trim().toLowerCase(), text = declaration.slice(at + 1).trim().replace(/\s+/g, ' ');
      if (Object.prototype.hasOwnProperty.call(STYLE_PROPERTIES, name) && STYLE_PROPERTIES[name].test(text) && !/url|var|attr|env|image|expression/i.test(text)) kept.push(name + ': ' + text);
    });
    return kept.length ? kept.join('; ') : null;
  }
  function cleanClassList(value) {
    var seen = new Set();
    value.split(/\s+/).forEach(function (token) { if (SAFE_CLASSES.has(token)) seen.add(token); });
    return seen.size ? Array.from(seen).join(' ') : null;
  }
  var DIMENSION = {test: function (value) { return /^[0-9]{1,4}(?:\.[0-9]{1,6})?%?$/.test(value) && (/%$/.test(value) ? parseFloat(value) <= 100 : parseFloat(value) <= 1600); }}, COUNT = /^[0-9]{1,3}$/, ALIGN = WORD('left|right|center|justify|top|middle|bottom|baseline'), PLAIN = /^[^\u0000-\u001f\u007f-\u009f<>]{0,500}$/;
  var MEDIA_TYPE = /^(?:audio|video)\/[A-Za-z0-9.+\-]{1,40}$/;
  // The attributes of each tag. A value is a function that returns the value to keep (or null to drop it). The attributes every element may have
  // (class, style, title, lang, dir, role, aria-label, aria-hidden) are in GLOBAL_ATTRIBUTES; nothing else is.
  var yes = function (value) { return value === '' ? '' : null; };
  var GLOBAL_ATTRIBUTES = {
    class: cleanClassList, style: cleanStyle, title: function (v) { return PLAIN.test(v) ? v : null; },
    lang: function (v) { return /^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{1,8}){0,3}$/.test(v) ? v : null; },
    dir: function (v) { return /^(?:ltr|rtl|auto)$/i.test(v) ? v.toLowerCase() : null; },
    role: function (v) { return ROLES.has(v.toLowerCase()) ? v.toLowerCase() : null; },
    'aria-label': function (v) { return PLAIN.test(v) ? v : null; }, 'aria-hidden': function (v) { return /^(?:true|false)$/.test(v) ? v : null; },
  };
  var CELL = {colspan: COUNT, rowspan: COUNT, span: COUNT, scope: WORD('row|col|rowgroup|colgroup'), align: ALIGN, valign: ALIGN, bgcolor: COLOR, width: DIMENSION, height: DIMENSION};
  var TAG_ATTRIBUTES = {
    a: {href: function (v) { return urlValue(v, WEB_URL); }},
    img: {src: function (v) { return urlValue(v, IMAGE_URL); }, alt: PLAIN, width: DIMENSION, height: DIMENSION},
    audio: {src: function (v) { return urlValue(v, WEB_URL); }, controls: yes, loop: yes, muted: yes, preload: WORD('none|metadata|auto')},
    video: {src: function (v) { return urlValue(v, WEB_URL); }, poster: function (v) { return urlValue(v, IMAGE_URL); }, controls: yes, loop: yes, muted: yes, preload: WORD('none|metadata|auto'), width: DIMENSION, height: DIMENSION},
    source: {src: function (v) { return urlValue(v, WEB_URL); }, type: MEDIA_TYPE},
    table: {border: COUNT, cellpadding: COUNT, cellspacing: COUNT, frame: WORD('void|above|below|hsides|lhs|rhs|vsides|box|border'), rules: WORD('none|groups|rows|cols|all'), bgcolor: COLOR, width: DIMENSION, align: ALIGN},
    td: CELL, th: CELL, col: CELL, colgroup: CELL, tr: {align: ALIGN, valign: ALIGN, bgcolor: COLOR}, thead: {align: ALIGN, valign: ALIGN}, tbody: {align: ALIGN, valign: ALIGN}, tfoot: {align: ALIGN, valign: ALIGN},
    ol: {start: /^-?[0-9]{1,6}$/, reversed: yes, type: /^[1aAiI]$/}, ul: {type: WORD('disc|circle|square')}, li: {value: /^-?[0-9]{1,6}$/, type: /^[1aAiI]$/},
    details: {open: yes}, time: {datetime: /^[0-9TZ:.+\- ]{1,40}$/}, del: {datetime: /^[0-9TZ:.+\- ]{1,40}$/}, ins: {datetime: /^[0-9TZ:.+\- ]{1,40}$/},
    font: {color: COLOR, size: /^[+-]?[1-7]$/, face: /^[A-Za-z0-9 ,\-]{1,80}$/},
    p: {align: ALIGN}, div: {align: ALIGN}, h1: {align: ALIGN}, h2: {align: ALIGN}, h3: {align: ALIGN}, h4: {align: ALIGN}, h5: {align: ALIGN}, h6: {align: ALIGN}, hr: {width: DIMENSION, align: ALIGN},
  };
  // A value is read with its runs of white space (a line break inside an alt text, a space after a number) as one space and without the ones at its ends, and
  // the form that the rule names is what is kept: the rule sees nothing else, so a value that is not that form (a control character, a scheme that is
  // not on a list) is removed whole.
  function checkValue(rule, value) {
    value = value.replace(/[\t\n\f\r ]+/g, ' ').replace(/^ | $/g, '');
    if (typeof rule === 'function') return rule(value);
    return rule.test(value) ? value : null;
  }
  function cleanAttributes(element, svg) {
    var tag = element.localName, own = !svg && Object.prototype.hasOwnProperty.call(TAG_ATTRIBUTES, tag) ? TAG_ATTRIBUTES[tag] : {};
    Array.from(element.attributes).forEach(function (attribute) {
      var name = attribute.name.toLowerCase(), value = attribute.value, kept = null;
      // Only a plain name is looked up (the parser lower-cases the names of an HTML element; an SVG element keeps viewBox and the like): a name with a
      // namespace or any other character is removed.
      if (!/^[a-z][a-z0-9\-]*$/.test(name)) kept = null;
      else if (svg) {
        if (name === 'class') kept = cleanClassList(value);
        else if (name === 'role') kept = GLOBAL_ATTRIBUTES.role(value);
        // (the size of the drawing is bounded like any box, and the drawing itself is not moved on the page: whatever is drawn stays inside its svg element)
        else if (tag === 'svg' && /^(?:transform|gradienttransform|x|y|dx|dy)$/.test(name)) kept = null;
        else if (tag === 'svg' && (name === 'width' || name === 'height')) kept = DIMENSION.test(value.replace(/px$/i, '')) ? value : null;
        else kept = SAFE_SVG_ATTRIBUTES.has(name) && /^[A-Za-z0-9\s.,#%()+\-:'_]*$/.test(value) && !/url\(|javascript/i.test(value) ? value : null;
      } else if (Object.prototype.hasOwnProperty.call(GLOBAL_ATTRIBUTES, name)) kept = checkValue(GLOBAL_ATTRIBUTES[name], value);
      else if (Object.prototype.hasOwnProperty.call(own, name)) kept = checkValue(own[name], value);
      if (kept === null) element.removeAttribute(attribute.name);
      else if (kept !== value) element.setAttribute(attribute.name, kept);
    });
    if (tag === 'a') element.setAttribute('rel', 'noopener noreferrer');
  }
  function cleanChildren(parent) {
    Array.from(parent.childNodes).forEach(function (node) {
      if (node.nodeType === 3) return;
      if (node.nodeType !== 1) { parent.removeChild(node); return; }
      var name = node.localName.toLowerCase(), namespace = node.namespaceURI;
      if (namespace === 'http://www.w3.org/2000/svg') {
        if (!SAFE_SVG.has(name)) { parent.removeChild(node); return; }
        cleanAttributes(node, true);
        node = remake(parent, node, document.createElementNS(namespace, node.localName));
        cleanChildren(node); return;
      }
      if (namespace !== 'http://www.w3.org/1999/xhtml' || DROP_HTML.has(name)) { parent.removeChild(node); return; }
      if (!SAFE_HTML.has(name)) {
        cleanChildren(node);
        while (node.firstChild) parent.insertBefore(node.firstChild, node);
        parent.removeChild(node);
        return;
      }
      cleanAttributes(node, false);
      cleanChildren(remake(parent, node, document.createElement(name)));
    });
  }
  // The element is made again, as a plain element of the page's document with the attributes that were kept: an element that the parser made keeps state of its own that
  // no attribute shows (a value of `is`, which a serializer writes back out), and nothing of the text's choosing is left on it.
  var remade = null;
  function remake(parent, node, plain) {
    if (remade) remade.set(node, plain);
    Array.from(node.attributes).forEach(function (attribute) { try { plain.setAttribute(attribute.name, attribute.value); } catch (error) { /* a name that cannot be set is not kept */ } });
    while (node.firstChild) plain.appendChild(node.firstChild);
    parent.replaceChild(plain, node);
    return plain;
  }
  function cleanFragment(fragment) {
    cleanChildren(fragment);
    return fragment;
  }
  function authorFragment(html) {
    var template = document.createElement('template');
    template.innerHTML = String(html === undefined || html === null ? '' : html);
    return cleanFragment(template.content);
  }
  // Sets the content of `target` to author HTML, cleaned as described above, and its TeX neutralised before the text is part of the page: whatever
  // typesets the page next (this component, or the page's own MathJax) reads the neutralised text.
  function setAuthorHTML(target, html) {
    var fragment = authorFragment(html);
    neutraliseTeX(fragment);
    target.replaceChildren(fragment);
  }

  // The question text and its places. `display` is {question_html, question_places}: the text as the build wrote it (the author's HTML with the engine's
  // own markup where the places are) and where each place is in it, {start, end, kind, name}. The text between the places is cleaned as author HTML. A place
  // is not taken from the text: the page makes it from what the engine wrote there, which it reads as data (makePlace), after checking it against the
  // question's own inputs; an element of the text that looks like a place has no class, no data and no name of one and is not one. The places are
  // put where they stand by a marker element that carries a random token which the page makes when it sets the text (the text was fixed when the page
  // was built and cannot contain it). `spec` is {inputs: {name: the declared input}}.
  var PLACE_KINDS = {input: 1, validation: 1, feedback: 1, board: 1}, PLACE_NAME = /^[A-Za-z][A-Za-z0-9_]{0,63}$/;
  function placeList(display, spec) {
    var html = String(display && display.question_html != null ? display.question_html : ''), list = display && display.question_places, last = 0, seen = new Set(), out = [];
    if (list === undefined || list === null) {
      if (Object.keys(spec.inputs).length) throw new Error('The question data holds no places for its inputs.');
      return {html: html, places: []};
    }
    if (!Array.isArray(list) || list.length > 1000) throw new Error('The places of the question text are not a list.');
    list.forEach(function (item) {
      if (!item || typeof item !== 'object' || !Number.isSafeInteger(item.start) || !Number.isSafeInteger(item.end) || item.start < last || item.end < item.start || item.end > html.length
        || !Object.prototype.hasOwnProperty.call(PLACE_KINDS, item.kind) || typeof item.name !== 'string' || !(item.kind === 'board' ? /^board[0-9]+$/ : PLACE_NAME).test(item.name)) {
        throw new Error('A place of the question text is malformed.');
      }
      last = item.end;
      var key = item.kind + ':' + item.name;
      // One place of each kind for each name; one that names no input of the question is not made.
      if (seen.has(key)) return;
      seen.add(key);
      if ((item.kind === 'input' || item.kind === 'validation') && !Object.prototype.hasOwnProperty.call(spec.inputs, item.name)) return;
      out.push({start: item.start, end: item.end, kind: item.kind, name: item.name});
    });
    return {html: html, places: out};
  }
  function randomToken() {
    var bytes = new Uint8Array(12);
    if (window.crypto && window.crypto.getRandomValues) window.crypto.getRandomValues(bytes);
    else for (var i = 0; i < bytes.length; i++) bytes[i] = Math.floor(Math.random() * 256);
    return Array.from(bytes, function (b) { return ('0' + b.toString(16)).slice(-2); }).join('');
  }
  function questionFragment(spec, display) {
    var parsed = placeList(display, spec), token = randomToken(), pieces = [], at = 0, markups = [];
    parsed.places.forEach(function (place, index) {
      pieces.push(parsed.html.slice(at, place.start), '<span data-ctm-slot="' + token + '-' + index + '"></span>');
      markups.push(parsed.html.slice(place.start, place.end));
      at = place.end;
    });
    pieces.push(parsed.html.slice(at));
    var template = document.createElement('template'), slots = new Map();
    template.innerHTML = pieces.join('');
    template.content.querySelectorAll('span[data-ctm-slot]').forEach(function (element) {
      var found = /^([0-9a-f]{24})-([0-9]{1,4})$/.exec(element.getAttribute('data-ctm-slot') || '');
      if (found && found[1] === token && Number(found[2]) < parsed.places.length && !slots.has(Number(found[2]))) slots.set(Number(found[2]), element);
    });
    remade = new Map();
    try { cleanFragment(template.content); } finally { var made_ = remade; remade = null; }
    slots.forEach(function (element, index) {
      // A marker that the clean-up removed with its parent has no place; one that is in the text (the clean-up made it again) is replaced by the place that the page makes.
      element = made_.get(element) || element;
      if (!template.content.contains(element)) return;
      var made = null;
      try { made = makePlace(spec, parsed.places[index], markups[index]); } catch (error) { console.warn('CTM STACK place:', error); }
      if (made) element.replaceWith(made); else element.remove();
    });
    return template.content;
  }
  function setQuestionHTML(target, spec, display) {
    var fragment = questionFragment(spec, display);
    neutraliseTeX(fragment);
    target.replaceChildren(fragment);
  }
  function element(tag, className, attributes) {
    var made = document.createElement(tag);
    if (className) made.className = className;
    Object.keys(attributes || {}).forEach(function (name) { made.setAttribute(name, attributes[name]); });
    return made;
  }
  // The text that the engine wrote for a place, as data: one element, which is read and never inserted.
  function placeSource(markup) {
    var template = document.createElement('template');
    template.innerHTML = markup;
    var nodes = Array.from(template.content.childNodes);
    return nodes.length === 1 && nodes[0].nodeType === 1 ? nodes[0] : null;
  }
  function classes(source) { return (source.getAttribute('class') || '').split(/\s+/).filter(Boolean).sort().join(' '); }
  // The classes of a text input that its options give (align:right, monospace): only these two may come with stack-answer, and are copied as they are.
  var ANSWER_STYLES = {'stack-answer': 'stack-answer', 'stack-align-right stack-answer': 'stack-align-right stack-answer', 'stack-answer stack-monospace': 'stack-answer stack-monospace',
    'stack-align-right stack-answer stack-monospace': 'stack-align-right stack-answer stack-monospace'};
  function answerStyle(kind) { return Object.prototype.hasOwnProperty.call(ANSWER_STYLES, kind) ? ANSWER_STYLES[kind] : null; }
  function integerIn(value, low, high, fallback) {
    var number = /^[0-9]{1,4}$/.test(String(value)) ? Number(value) : NaN;
    return number >= low && number <= high ? number : fallback;
  }
  function makePlace(spec, place, markup) {
    var source = placeSource(markup), name = place.name, declared = spec.inputs[name];
    if (!source) return null;
    var tag = source.localName, kind = classes(source);
    if (place.kind === 'validation') {
      return tag === 'span' && kind === 'stack-validation' && source.getAttribute('data-name') === name ? element('span', 'stack-validation', {'data-name': name, 'aria-live': 'polite'}) : null;
    }
    if (place.kind === 'feedback') {
      return tag === 'span' && kind === 'stack-feedback' && source.getAttribute('data-name') === name ? element('span', 'stack-feedback', {'data-name': name}) : null;
    }
    if (place.kind === 'board') {
      var script = source.querySelector(':scope > script.stack-jsxgraph-code[type="application/json"]'), note = source.querySelector(':scope > p.stack-jsxgraph-note');
      if (tag !== 'div' || kind !== 'stack-jsxgraph' || source.getAttribute('data-board') !== name || !script) return null;
      var board = element('div', 'stack-jsxgraph', {'data-board': name}), data = document.createElement('script');
      data.type = 'application/json'; data.className = 'stack-jsxgraph-code'; data.textContent = script.textContent;
      board.appendChild(data);
      board.appendChild(element('p', 'stack-jsxgraph-note')).textContent = note ? note.textContent : '';
      return board;
    }
    // An input. What the engine wrote must be what the question's input of that type is shown as.
    var type = declared && declared.type, choice = source.getAttribute('data-choice');
    if (source.getAttribute('data-name') !== name) return null;
    if (tag === 'span' && kind === 'stack-input-error' && (type === 'dropdown' || type === 'checkbox' || type === 'radio')) {
      var failure = element('span', 'stack-input-error', {'data-name': name, role: 'alert'});
      failure.textContent = source.textContent; return failure;
    }
    if (tag === 'span' && kind === 'stack-answer stack-matrix' && type === 'matrix') {
      var matrix;
      try { matrix = JSON.parse(source.getAttribute('data-matrix-spec')); } catch (error) { return null; }
      if (!matrix || typeof matrix !== 'object' || matrix.name !== name) return null;
      return element('span', 'stack-answer stack-matrix', {'data-name': name, 'data-matrix-spec': JSON.stringify(matrix), role: 'group'});
    }
    if (tag === 'span' && kind === 'stack-answer stack-parsons' && type === 'parsons') {
      // The widget's own specification: the text is read as data and checked again when the editor is mounted (normalizeSpec).
      var parsons, text = source.getAttribute('data-parsons-spec') || '';
      if (text.length > 400000) return null;
      try { parsons = JSON.parse(text); } catch (error) { return null; }
      if (!parsons || typeof parsons !== 'object' || Array.isArray(parsons) || parsons.name !== name) return null;
      return element('span', 'stack-answer stack-parsons', {'data-name': name, 'data-parsons-spec': JSON.stringify(parsons), role: 'group'});
    }
    if (tag === 'span' && kind === 'stack-answer stack-equiv' && type === 'equiv') {
      // The widget's specification, rebuilt from the few things the engine writes (never taken over whole).
      var equiv, equivText = source.getAttribute('data-equiv-spec') || '';
      if (equivText.length > 2000) return null;
      try { equiv = JSON.parse(equivText); } catch (error) { return null; }
      if (!equiv || typeof equiv !== 'object' || Array.isArray(equiv) || equiv.name !== name) return null;
      return element('span', 'stack-answer stack-equiv', {'data-name': name, role: 'group',
        'data-equiv-spec': JSON.stringify({name: name, monospace: equiv.monospace === true, align: equiv.align === 'right' ? 'right' : 'left'})});
    }
    if (tag === 'select' && kind === 'stack-answer stack-choice' && (choice === 'dropdown' && type === 'dropdown' || choice === 'boolean' && type === 'boolean')) {
      var select = element('select', 'stack-answer stack-choice', {'data-choice': choice, 'data-name': name});
      Array.from(source.children).forEach(function (item) {
        if (item.localName !== 'option' || !/^[A-Za-z0-9_]{0,20}$/.test(item.getAttribute('value') || '')) return;
        var option = element('option', '', {value: item.getAttribute('value') || ''});
        option.textContent = item.textContent; select.appendChild(option);
      });
      return select;
    }
    if (tag === 'div' && kind === 'stack-answer stack-choice' && (choice === 'radio' || choice === 'checkbox') && type === choice) {
      var group = element('div', 'stack-answer stack-choice', {'data-choice': choice, 'data-name': name, role: choice === 'radio' ? 'radiogroup' : 'group'});
      Array.from(source.children).forEach(function (item) {
        var input = item.querySelector('label > input'), label = item.querySelector('label > span.stack-choice-label');
        if (item.localName !== 'div' || classes(item) !== 'option' || !input || !label || input.getAttribute('type') !== choice || !/^[0-9]{0,6}$/.test(input.getAttribute('value') || '')) return;
        var row = element('div', 'option'), wrap = document.createElement('label'), box = element('input', '', {type: choice, value: input.getAttribute('value') || ''}), text = element('span', 'stack-choice-label');
        text.appendChild(authorFragment(label.innerHTML));
        wrap.appendChild(box); wrap.appendChild(document.createTextNode(' ')); wrap.appendChild(text); row.appendChild(wrap); group.appendChild(row);
      });
      return group;
    }
    // The multi-line inputs (free text, text area, notes, variable-size matrix): a text area of bounded size, its hint as the text or the placeholder.
    if (tag === 'textarea' && answerStyle(kind) && (type === 'freetext' || type === 'textarea' || type === 'notes' || type === 'varmatrix')) {
      var area = element('textarea', answerStyle(kind), {'data-name': name, rows: String(integerIn(source.getAttribute('rows'), 2, 40, 5)), cols: String(integerIn(source.getAttribute('cols'), 10, 120, 40)),
        autocomplete: 'off', spellcheck: 'false'});
      var areaHint = source.getAttribute('placeholder');
      if (areaHint !== null && areaHint.length <= 2000) area.setAttribute('placeholder', areaHint);
      if (source.textContent.length <= 2000) area.textContent = source.textContent;
      return area;
    }
    if (tag === 'input' && answerStyle(kind) && type !== 'matrix' && type !== 'dropdown' && type !== 'checkbox' && type !== 'radio' && type !== 'boolean'
        && type !== 'freetext' && type !== 'textarea' && type !== 'notes' && type !== 'varmatrix') {
      var field = element('input', answerStyle(kind), {'data-name': name, size: String(integerIn(source.getAttribute('size'), 1, 60, 15)), autocomplete: 'off'});
      if (type === 'singlechar') field.setAttribute('maxlength', '1');
      ['placeholder', 'value'].forEach(function (attribute) {
        var hint = source.getAttribute(attribute);
        if (hint !== null && hint.length <= 2000) field.setAttribute(attribute, hint);
      });
      return field;
    }
    return null;
  }
  // The entry points that the browser tests use (the text as a card puts it on the page, the typesetting that a card asks for, the clean-up alone, and the
  // state of the filters) exist only on a page that asks for them before this script runs (window.CTMStackTestHooks === true, which no author text or learner
  // text can set): a production page has none of them.
  if (window.CTMStackTestHooks === true) {
    window.CTMStackSanitize = function (html) {
      var fragment = authorFragment(html), box = document.createElement('div');
      neutraliseTeX(fragment); box.appendChild(fragment); return box.innerHTML;
    };
    window.CTMStackTypeset = function (element) { return math(element); };
    window.CTMStackSetAuthorHTML = setAuthorHTML;
    // (target, display, inputs): the question text as a card sets it, `inputs` the card's declared inputs.
    window.CTMStackSetQuestion = function (target, display, inputs) {
      setQuestionHTML(target, {inputs: Object.fromEntries((inputs || []).map(function (input) { return [input.name, input]; }))}, display);
    };
    window.CTMStackMathGuard = mathGuard;
    // Switches the neutralising of the control words off, so that a test can show that the state of the TeX input jax is kept without it.
    window.CTMStackTeXTests = texTests;
  }
  // The feedback of a tree: author HTML, and the boards that the engine wrote into it (`feedback_places`, the same form as the places of the question text,
  // of which only the boards are made here: the inputs, validations and feedbacks of the question are places of its text only). A list that is not valid is not
  // used and the feedback is cleaned as plain author HTML, which has no board.
  function setFeedbackHTML(target, html, places) {
    var boards = Array.isArray(places) ? places.filter(function (place) { return place && place.kind === 'board'; }) : [];
    if (boards.length) {
      try {
        var fragment = questionFragment({inputs: {}}, {question_html: html, question_places: boards});
        neutraliseTeX(fragment);
        target.replaceChildren(fragment);
        return;
      } catch (error) { console.warn('CTM STACK feedback places:', error); }
    }
    setAuthorHTML(target, html);
  }
  function prtFeedback(card, target, detail) {
    target.replaceChildren();
    if (!Array.isArray(detail.feedbackParts)) { setFeedbackHTML(target, detail.feedback || '', detail.feedback_places); return; }
    detail.feedbackParts.forEach(function (part, index) {
      if (index) target.appendChild(document.createTextNode(' '));
      if (typeof part.html === 'string') {
        var span = document.createElement('span'); setAuthorHTML(span, part.html); target.appendChild(span);
      } else if (part.message) target.appendChild(document.createTextNode(structuredMessage(card, part.message)));
    });
  }
  // Files embedded in the question are served beside the page by the build; the question text holds the
  // placeholder ctm-stack-file:<name> (no network, no Moodle URL), which is replaced by that URL.
  function resolveFiles(element) {
    var files = window.CTMStackFiles && typeof window.CTMStackFiles === 'object' ? window.CTMStackFiles : {};
    element.querySelectorAll('[src^="ctm-stack-file:" i],[href^="ctm-stack-file:" i],[poster^="ctm-stack-file:" i]').forEach(function (item) {
      ['src', 'href', 'poster'].forEach(function (attribute) {
        var value = item.getAttribute(attribute);
        // (the scheme is read as the allow lists read it, whatever its case)
        if (value && value.slice(0, 15).toLowerCase() === 'ctm-stack-file:') {
          // A name is a file that the build served (an own property of the table, whose value is its address): any other name (`constructor`, `__proto__`,
          // a name that the build did not serve) is no file, and the attribute goes. The table is written by a script that loads after the body, so
          // before the page is complete a name that is not there yet stays as it is and is read again on `load`.
          var name = value.slice('ctm-stack-file:'.length), url = Object.prototype.hasOwnProperty.call(files, name) ? files[name] : null;
          if (typeof url === 'string' && url) item.setAttribute(attribute, url); else if (document.readyState === 'complete') item.removeAttribute(attribute);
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
      try { if (element.isConnected) await within(mj.typesetPromise([element]), 120000, 'The typesetting of a card'); }
      finally { putBack(); endCard(); }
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
    // The lines of an argument are shown, each with its own check, by the input itself: a valid answer needs no second display here.
    if (spec && spec.type === 'equiv' && detail.valid) mode = 0;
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
        // The units input names the units that were found (studentValidation_listofunits), the others the variables (studentValidation_listofvariables).
        if (mode === 1 && detail.lvars) text += ' ' + (spec && spec.type === 'units'
          ? tx(card, 'unitsFound', {units: '\\( ' + detail.lvars + ' \\)'}, 'The units found in your answer were: \\( ' + detail.lvars + ' \\)')
          : tx(card, 'variablesFound', {variables: '\\( ' + detail.lvars + ' \\)'}, 'The variables found in your answer were: \\( ' + detail.lvars + ' \\)'));
      }
      // STACK shows the errors of an answer with its interpretation whatever the status (inputbase::render_validation), when the validation is shown at all
      // (a message that goes with a valid answer: the letter x used as a multiplication sign, the notice of a notes input).
      if (mode !== 0 && detail.feedback) text = (text ? text + ' ' : '') + detail.feedback;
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
  var choiceLabels = new WeakMap();
  function choiceLabel(choice) {
    return choiceLabels.get(choice) || choice.textContent.trim()
      || choice.closest('label')?.querySelector('.stack-choice-label')?.textContent.trim() || '';
  }
  function groupChoices(card) {
    // Keep the original maths for copying. MathJax replaces the TeX in a
    // radio button or checkbox label with glyphs when it typesets the card.
    card.querySelectorAll('.stack-choice input').forEach(function (input) {
      var label = input.closest('label').cloneNode(true);
      label.querySelectorAll('sup, sub').forEach(function (part) {
        part.replaceWith((part.localName === 'sup' ? '^' : '_') + '{' + part.textContent + '}');
      });
      choiceLabels.set(input, label.textContent.trim());
    });
    // Two cards on a page may both have a radio group called ans1.
    card.querySelectorAll('.stack-choice[data-choice="radio"]').forEach(function (group) {
      group.querySelectorAll('input[type="radio"]').forEach(function (button) { button.name = card.dataset.stackId + '-' + group.dataset.name; });
    });
  }
  function native(card) { return card.dataset.backend === 'maxima'; }

  function showGrade(card, result) {
    var output = card.querySelector('.stack-result');
    clearMath(output);
    output.replaceChildren();
    output.dataset.state = result.status === 'invalid' ? 'invalid' : result.feedbackOnly ? 'feedback' : result.score >= 1 ? 'correct' : 'retry';
    if (native(card) && result.verify) {
      output.appendChild(node('p', 'stack-verdict', tx(card, 'validatedSubmitAgain', {},
        'Your answers are valid. Check them, then press Check again.')));
    } else if (result.status === 'invalid') {
      output.appendChild(node('p', 'stack-verdict', t(card, 'checkInput')));
    } else if (!result.feedbackOnly) {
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
  // The places of the question text are the inputs of the question that the build declared (see questionFragment).
  function specOf(card) { return {inputs: card.stackInputs || {}}; }
  function feedbackTask(card, variant) {
    var template = document.createElement('template');
    template.content.replaceChildren(questionFragment(specOf(card), variant));
    template.content.querySelectorAll('.stack-answer[data-name]').forEach(function (input) {
      var label = '[' + t(card, 'feedbackAnswer', {name: input.dataset.name}) + ']';
      var options = Array.from(input.querySelectorAll('option, input')).filter(function (choice) {
        return choice.value !== '';
      }).map(choiceLabel).filter(Boolean);
      if (input.dataset.parsonsSpec) {
        var items = JSON.parse(input.dataset.parsonsSpec).items;
        if (Array.isArray(items)) options = items.map(function (item) {
          var step = document.createElement('template');
          if (typeof item?.text === 'string') step.content.append(authorFragment(item.text));
          return window.AIFeedback.contextText(step.content);
        }).filter(Boolean).sort();
      }
      input.replaceWith(document.createTextNode(label + (options.length ? ' (' + options.join(' | ') + ')' : '')));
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
    // The drag-and-drop inputs (ctm-libs' shared widget): their editors by host.
    var parsonsEditors = new Map();
    // The equivalence reasoning inputs (ctm-libs' shared widget): their editors by host.
    var equivEditors = new Map();
    var check = card.querySelector('.stack-check');
    var validate = card.querySelector('.stack-validate');
    // An information item (no input and no response tree) has nothing to validate or to check: the card shows its text, and it records no result.
    var informationItem = native(card) && !payload.common.inputs.length && !payload.common.checker
      && !!(payload.backend && payload.backend.question && Array.isArray(payload.backend.question.prts) && !payload.backend.question.prts.length);
    if (informationItem) {
      [check, validate].forEach(function (button) { if (button) button.remove(); });
      check = null; validate = null;
    }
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
        var editor = matrixEditors.get(input), arranged = parsonsEditors.get(input), argued = equivEditors.get(input);
        if (argued) { answers[input.dataset.name] = argued.read().text; return; }
        // STACK's JSON of the arrangement, as the editor writes it. Nothing placed is a blank answer, unless the input has the option allowempty:
        // then the arrangement is still an answer, the JSON state with an empty `used`, as STACK's widget submits it.
        if (arranged) { var state = arranged.read(); answers[input.dataset.name] = parsonsFilled(state) || parsonsAllowsEmpty(input.dataset.name) ? state.json : ''; return; }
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
        var editor=matrixEditors.get(input), arranged=parsonsEditors.get(input), argued=equivEditors.get(input);
        if(argued)return argued.read().text.trim()!=='';
        if(arranged)return parsonsFilled(arranged.read());
        return editor?editor.read().raw.some(function(value){return value.trim();}):answerOf(input).trim();
      });
    }
    // What can be sent to be graded: an answer, or, with an input that has allowempty, an empty answer (an arrangement with nothing placed, an empty
    // box: STACK accepts an empty answer then).
    function canSubmit() {
      return hasAnswers() || Array.from(card.querySelectorAll('.stack-answer[data-name]')).some(function (input) {
        return parsonsAllowsEmpty(input.dataset.name);
      });
    }
    function parsonsAllowsEmpty(name) {
      var declared = card.stackInputs && card.stackInputs[name], value = declared && declared.inputoptions && declared.inputoptions.allowempty;
      return value !== undefined && value !== null && value !== false && value !== '' && value !== '0';
    }
    function parsonsFilled(state) {
      return state.used.some(function (column) { return column.some(function (cell) { return cell.length > 0; }); });
    }
    // The item text is the author's HTML as the build wrote it: cleaned as every author text of the card is, its TeX neutralised, then typeset.
    // What a screen reader is told for the text is what it was before it is typeset (the glyphs of MathJax make poor words): kept in data-text (without the delimiters of the formulas), which the widget reads.
    function parsonsContent(element, text) {
      element.replaceChildren(authorFragment(text));
      neutraliseTeX(element);
      element.setAttribute('data-text', (element.textContent || '').replace(/\\[()[\]]|\$/g, '').replace(/\s+/g, ' ').trim());
      math(element);
    }
    // A place that cannot be an input is a notice that the learner sees (the card has nothing to type into otherwise), in the language of the card.
    function parsonsNotice(host, key, fallback) {
      var note = document.createElement('p');
      note.className = 'stack-parsons-missing'; note.setAttribute('role', 'alert');
      note.textContent = tx(card, key, {}, fallback);
      host.replaceWith(note);
    }
    function mountParsons() {
      card.querySelectorAll('.stack-parsons[data-name]').forEach(function (host, index) {
        if (parsonsEditors.has(host)) return;
        if (!window.ParsonsInput || !window.Sortable) {
          console.warn('CTM STACK drag-and-drop input: the shared widget of ctm-libs is not loaded. Update CTM Assessment.');
          parsonsNotice(host, 'parsonsMissing', 'The drag-and-drop input could not load. Update CTM Assessment.');
          return;
        }
        try {
          var table = {};
          try { table = window.CTMLocales.table('parsons', card.dataset.lang || 'en'); } catch (error) { /* the widget's own English text */ }
          var factory = window.ParsonsInput.create({
            idPrefix: card.dataset.stackId + '-parsons-' + index, labels: table, renderContent: parsonsContent,
            onChange: function () { invalidate(); if (storeHandle && !restoring) storeHandle.changed(); }
          });
          parsonsEditors.set(host, factory.mount(host, JSON.parse(host.dataset.parsonsSpec)));
        } catch (error) {
          console.warn('CTM STACK drag-and-drop input:', error);
          parsonsNotice(host, 'questionDataError', 'The question data could not be read.');
        }
      });
    }
    // The TeX of a verdict is typeset by the card's own path (the same limits as every formula of the card), never as markup.
    function equivTeX(element, tex) {
      element.textContent = '\\(' + tex + '\\)';
      math(element);
    }
    function mountEquiv() {
      card.querySelectorAll('.stack-equiv[data-name]').forEach(function (host, index) {
        if (equivEditors.has(host)) return;
        if (!window.EquivInput) {
          console.warn('CTM STACK equivalence reasoning input: the shared widget of ctm-libs is not loaded. Update CTM Assessment.');
          parsonsNotice(host, 'equivMissing', 'The equivalence reasoning input could not load. Update CTM Assessment.');
          return;
        }
        try {
          var table = {};
          try { table = window.CTMLocales.table('equiv', card.dataset.lang || 'en'); } catch (error) { /* the widget's own English text */ }
          var factory = window.EquivInput.create({labels: table, renderTeX: equivTeX,
            onChange: function () { invalidate(); if (storeHandle && !restoring) storeHandle.changed(); }});
          var spec = JSON.parse(host.dataset.equivSpec);
          equivEditors.set(host, factory.mount(host, spec));
        } catch (error) {
          console.warn('CTM STACK equivalence reasoning input:', error);
          parsonsNotice(host, 'questionDataError', 'The question data could not be read.');
        }
      });
    }
    // The verdict of the engine for one input: the check of each line and of the answer as a whole.
    function showEquiv(editor, detail) {
      if (!detail) return;
      var verdict = detail.equiv;
      if (detail.blank || !verdict) { editor.setValidation({seq: editor.seq, state: detail.blank ? 'blank' : 'error', lines: [], messages: []}); return; }
      editor.setValidation({seq: editor.seq, state: detail.valid ? 'valid' : 'invalid', lines: verdict.lines, messages: verdict.messages, plainMessages: verdict.plainMessages === true});
    }
    function mountMatrices() {
      card.querySelectorAll('.stack-matrix[data-name]').forEach(function (host, index) {
        if (matrixEditors.has(host)) return;
        if (!MatrixInput) throw new Error(t(card, 'matrixMissing'));
        var renderer = MatrixInput.create({
          idPrefix: card.dataset.stackId + '-matrix-' + index,
          zeroDimensions: 'reject', maxEntries: 64,
          // The texts of the matrix editor: the size controls, the cell name and the status texts. A message with
          // arguments (matrixCell, matrixCellStatus) is passed as the catalogue's function, which the editor calls.
          labels: matrixLabels(card),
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
      parsonsEditors.forEach(function (editor) { editor.destroy(); });
      parsonsEditors.clear();
      equivEditors.forEach(function (editor) { editor.destroy(); });
      equivEditors.clear();
    }
    function clearPresentation() {
      var output = card.querySelector('.stack-result');
      clearMath(output);
      output.replaceChildren();
      output.removeAttribute('data-state');
      matrixEditors.forEach(function (editor) { editor.setState({status: 'empty'}); });
      parsonsEditors.forEach(parsonsStatus.bind(null, null));
      card.querySelectorAll('.stack-answer[data-name]').forEach(function (item) { item.removeAttribute('aria-invalid'); });
      card.querySelectorAll('.stack-validation, .stack-feedback').forEach(function (item) {
        clearMath(item);
        item.textContent = '';
        delete item.dataset.latex;
        delete item.dataset.state;
      });
    }
    // The presentation of the editor after a check: its colour (correct, partial, incorrect, invalid) or none.
    function parsonsStatus(status, editor) {
      var items = {};
      (editor.keys || []).forEach(function (key) { items[key] = undefined; });
      editor.setState({status: status || '', items: items});
    }
    function invalidate() {
      version++;
      validatedSnapshot = null;
      checkedEvidence = null;
      if (feedbackHandle) feedbackHandle.cancel({ clearOutput: true });
      if (check) check.disabled = native(card) ? !canSubmit() : true;
      clearPresentation();
    }
    var variantAt = function () {
      return payload.variants[selectedIndex] || payload.variants[0];
    };
    function responseIdentity() {
      return JSON.stringify([version, variantAt().id, variantAt().hash, readAnswers()]);
    }
    function visibleAnswer(input) {
      var editor = parsonsEditors.get(input);
      if (editor) return editor.answerText();
      return Array.from(input.querySelectorAll('option:checked, input:checked'), choiceLabel).filter(Boolean).join('\n');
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
          if (!canSubmit()) {
            throw new Error(t(card, 'needAnswerFirst'));
          }
          var identity = responseIdentity();
          return {
            _responseIdentity: identity,
            profile: 'mathematics',
            task: feedbackTask(card, variantAt().display),
            responses: Array.from(card.querySelectorAll('.stack-answer[data-name]'), function (input) {
              var name = input.dataset.name, value = answers[name];
              if (value && (input.dataset.choice || parsonsEditors.has(input))) value = visibleAnswer(input);
              return { id: name, label: name, value: value, format: 'text' };
            }),
            materials: F.contextMaterials(config.context || {}, card),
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
        var editor = matrixEditors.get(item) || parsonsEditors.get(item), argued = equivEditors.get(item);
        // A syntax hint with syntaxattribute 0 is the box's initial text.
        if (argued || editor) {
          var kept = restoring; restoring = true;
          try {
            if (argued) argued.write('', {silent: true});
            else editor.reset();
          } finally { restoring = kept; }
        } else resetAnswer(item);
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
        setQuestionHTML(prompt, specOf(card), variant.display);
        accessibility(); mountMatrices(); mountParsons(); mountEquiv(); groupChoices(card);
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
    function resetAnswers() {
      clear();
      if (storeHandle) { storeHandle.changed(); storeHandle.flush(); }
    }
    card.addEventListener('reset', resetAnswers);
    // The number of actions that are running. A key pressed while one runs is ignored (see keyAction), so a quick second press never starts a
    // second action over the first or replaces the grade with a validation. A click is not ignored: a newer click supersedes an older one.
    var running = 0;
    async function act(type, button, retrying) {
      running++;
      try { await runAction(type, button, retrying); } finally { running--; }
    }
    async function runAction(type, button, retrying) {
      var resultBox = card.querySelector('.stack-result');
      // A graph's last change must be in its input before the answers are read.
      if (card.querySelector('.stack-jsxgraph')) {
        var synced = false;
        try { synced = window.CTMStackBoards && await window.CTMStackBoards.flush(card); }
        catch (error) { /* report a failed synchronization, never grade stale values */ }
        if (!synced) {
          message(resultBox, t(card, 'errorCheck', {reason: 'The interactive graph is not ready. Wait for it to load and try again.'}), 'error');
          return;
        }
      }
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
        }, retrying);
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
          checkedEvidence = result.feedbackOnly ? null : { identity: responseIdentity(), summary: safeCheckEvidence(card, result) };
          if (storeHandle && !result.feedbackOnly) storeHandle.result({score: result.score, status: result.status === 'invalid' ? 'invalid' : result.score >= 1 ? 'correct' : result.score > 0 ? 'partial' : 'wrong', variant: identity()});
        }
        else if (type === 'validate') {
          showValidation(card, result);
          validatedSnapshot = result.status === 'valid' ? snapshot : null;
          if (check) check.disabled = native(card) ? !canSubmit() : validatedSnapshot === null;
        } else showTests(card, result);
        if (type === 'grade' || type === 'validate') {
          matrixEditors.forEach(function (editor, host) {
            var detail = (result.inputs || {})[host.dataset.name];
            // Only an explicit Python answer test supplies vector assessment.
            // These colors explain its result; PRT branches still award credit.
            editor.setState(type === 'grade' && result.status === 'graded' && !result.feedbackOnly && detail &&
              detail.valid !== false && detail.assessment ? detail.assessment :
              {status: detail && detail.valid === false ? 'invalid' : 'empty'});
          });
          equivEditors.forEach(function (editor, host) { showEquiv(editor, (result.inputs || {})[host.dataset.name]); });
          parsonsEditors.forEach(function (editor, host) {
            var detail = (result.inputs || {})[host.dataset.name];
            // One drag-and-drop input and no other: the mark of the question is the mark of the arrangement.
            var alone = payload.common.inputs.length === 1 && typeof result.score === 'number' && !result.feedbackOnly;
            parsonsStatus(detail && detail.valid === false ? 'invalid' : type === 'grade' && result.status === 'graded' && alone
              ? (result.score >= 1 ? 'correct' : result.score > 0 ? 'partial' : 'incorrect') : null, editor);
          });
        }
      } catch (error) {
        if (generation === version) {
          if (error.code === 'stack-stopped') message(resultBox, t(card, error.restarted ? 'stoppedRestarted' : 'stoppedInterrupted'), 'error');
          else if (error.code === 'stack-timeout' && error.tooLarge === true) {
            var words = ''; try { words = window.CTMLocales.table('equiv', card.dataset.lang || 'en').checkTooLarge; } catch (reason) { /* the English text below */ }
            message(resultBox, words || 'This line is too large to check. Make it shorter or simpler, and check again.', 'error');
          } else {
            message(resultBox, error.kind === 'author' ? t(card, 'authorError', {reason: error.message || String(error)}) : t(card, 'errorCheck', {reason: error.message || String(error)}), 'error');
            if (error.kind !== 'author') {
              var retry = node('button', 'stack-retry', t(card, 'retryButton')); retry.type = 'button';
              retry.addEventListener('click', async function () {
                retry.disabled = true;
                try { await act(type, button, true); }
                catch (reason) { message(resultBox, t(card, 'errorCheck', {reason: reason.message || String(reason)}), 'error'); }
              }); resultBox.appendChild(retry);
            }
          }
        }
      } finally {
        if (type === 'grade') button.disabled = native(card) ? !canSubmit() : validatedSnapshot !== JSON.stringify(readAnswers());
        else button.disabled = false;
      }
    }
    (function warming() {
      var state = backendFor(card);
      if (state.descriptor.warm !== true) return;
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
      reset.addEventListener('click', resetAnswers);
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
        if (item.dataset.parsonsSpec) {
          try { var arrangement = JSON.parse(item.dataset.parsonsSpec); arrangement.label = label; item.dataset.parsonsSpec = JSON.stringify(arrangement); }
          catch (error) { /* mountParsons removes a place that has no readable specification */ }
        }
        if (item.dataset.matrixSpec) {
          try { var matrix = JSON.parse(item.dataset.matrixSpec); matrix.label = label; item.dataset.matrixSpec = JSON.stringify(matrix); }
          catch (error) { /* mountMatrices removes a place that has no readable specification */ }
        }
      });
    }
    function storedInputs() {
      var result = {answers: {}, matrices: {}};
      if (parsonsEditors.size) result.parsons = {};
      card.querySelectorAll('.stack-answer[data-name]').forEach(function (input) {
        var editor = matrixEditors.get(input), arranged = parsonsEditors.get(input), argued = equivEditors.get(input);
        if (argued) result.answers[input.dataset.name] = argued.read().rows.join('\n');
        else if (arranged) result.parsons[input.dataset.name] = arranged.read().json;
        else if (editor) result.matrices[input.dataset.name] = editor.read(); else result.answers[input.dataset.name] = answerOf(input);
      });
      return result;
    }
    // Read live answers even when the learner has turned saving off. The
    // checker trims lines and replaces incomplete matrix entries, so its
    // representation would lose work in progress.
    function exportItem() {
      var inputs = storedInputs(), parts = [];
      card.querySelectorAll('.stack-answer[data-name]').forEach(function (input) {
        var name = input.dataset.name, value = inputs.answers[name];
        if (matrixEditors.has(input)) {
          var matrix = inputs.matrices[name], rows = [];
          for (var r = 0; r < matrix.rows; r++) {
            rows.push('[' + matrix.raw.slice(r * matrix.cols, (r + 1) * matrix.cols).join(', ') + ']');
          }
          value = '[' + rows.join(', ') + ']';
        } else if (parsonsEditors.has(input)) {
          var editor = parsonsEditors.get(input);
          value = editor.answerText ? visibleAnswer(input) : inputs.parsons[name];
        } else if (input.dataset.choice && value) {
          value = visibleAnswer(input);
        }
        parts.push({kind: 'answer', label: input.getAttribute('aria-label') || name, text: value});
      });
      return {title: card.dataset.ctmId || card.dataset.stackId, parts: parts};
    }
    function forgetSaved() {
      var old = card.querySelector('.stack-withdrawn');
      if (old) old.remove();
      if (nextVariant && payload.variants.length < 2) nextVariant.hidden = nextVariant.disabled = true;
    }
    accessibility(); mountMatrices(); mountParsons(); mountEquiv();
    if (!catalogReview && !informationItem && window.CTMStore && card.dataset.ctmSource) {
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
              var editor = matrixEditors.get(input), arranged = parsonsEditors.get(input), argued = equivEditors.get(input);
              if (argued) {
                var text = (value.answers || {})[input.dataset.name];
                if (typeof text === 'string') { try { argued.write(text, {silent: true}); } catch (error) { console.warn('CTM STACK equivalence reasoning input:', error); } }
              } else if (arranged) {
                // A saved arrangement that the editor does not accept (the question changed) leaves the editor as it is.
                var saved = value.parsons && value.parsons[input.dataset.name];
                if (typeof saved === 'string') { try { arranged.write(saved); } catch (error) { console.warn('CTM STACK drag-and-drop input:', error); } }
              } else if (editor && value.matrices && value.matrices[input.dataset.name]) editor.write(value.matrices[input.dataset.name]);
              else if (!editor) setAnswer(input, (value.answers || {})[input.dataset.name] || '');
            }); invalidate();
            card.dispatchEvent(new CustomEvent('ctm-stack:answers-replaced', {detail: {reason: 'restore'}}));
          } finally { restoring = false; }
        }, clear: clear, forget: forgetSaved, exportItem: exportItem});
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
      if(actions)actions.appendChild(nextVariant);
      nextVariant.classList.add('ctm-version-switch');
      nextVariant.disabled=payload.variants.length<2 && !(restored && ['changed','withdrawn'].includes(restored.state));
      nextVariant.hidden=nextVariant.disabled || catalogReview;
      nextVariant.addEventListener('click',function(){
        if(hasAnswers() && !window.confirm(t(card,'confirmNewVariant')))return;
        if(storeHandle)storeHandle.flush();
        chooser.next();selectedIndex=payload.variants.indexOf(chooser.current());renderVariant();
        forgetSaved();
        if(storeHandle && storeHandle.choice)storeHandle.choice(chooser.state());
        var prompt=card.querySelector('.stack-prompt');prompt.tabIndex=-1;prompt.focus();
      });
    }
    // The keys that check. One guard for both: no action while an input method is composing (isComposing or keyCode 229) and none with Alt.
    function checkKey(event) {
      return event.key === 'Enter' && !event.altKey && !event.isComposing && event.keyCode !== 229 && !!event.target.closest && !!event.target.closest('.stack-answer');
    }
    function keyAction() { if (running > 0) return; if (check && !check.disabled) act('grade', check); else if (validate && !validate.disabled) act('validate', validate); }
    // Enter checks from a one-line input only (a text area, a choice, an equivalence reasoning line and a drag-and-drop item keep Enter for themselves).
    card.addEventListener('keydown', function (event) {
      if (!checkKey(event) || event.shiftKey || event.ctrlKey || event.metaKey || event.target.closest('.stack-choice') || event.target.closest('.stack-equiv') || event.target.closest('.stack-parsons') || event.target.localName === 'textarea') return;
      event.preventDefault(); keyAction();
    });
    // Ctrl+Enter (Cmd+Enter on a Mac) does what Enter does from every answer input, a text area, a choice, an equivalence reasoning line and a
    // drag-and-drop item included (Enter itself keeps its meaning there: a new line, choosing, picking up). It is taken before the input sees the key,
    // so one press is one action.
    card.addEventListener('keydown', function (event) {
      if (!checkKey(event) || !(event.ctrlKey || event.metaKey) || event.target.closest('button, a, summary')) return;
      event.preventDefault(); event.stopPropagation();
      keyAction();
    }, true);
    // The inputs say so, from their first focus (equivalence reasoning lines are made later).
    card.addEventListener('focusin', function (event) {
      var target = event.target;
      if (!target || !target.closest || !target.closest('.stack-answer') || target.hasAttribute('aria-keyshortcuts')) return;
      var item = target.closest('.ctm-parsons-item') ? target : null;
      if (!item && !target.matches('input, textarea, select')) return;
      var plain = !item && target.localName === 'input' && !/^(radio|checkbox)$/.test(target.type) && !target.closest('.stack-choice') && !target.closest('.stack-equiv');
      target.setAttribute('aria-keyshortcuts', plain ? 'Enter Control+Enter Meta+Enter' : 'Control+Enter Meta+Enter');
    });
    // The build wrote the toolbar and the buttons hidden, and the buttons disabled (a page whose script does not run has nothing to press): the card is set up.
    if (validate) validate.disabled = false;
    if (tests) tests.disabled = false;
    card.querySelectorAll('.stack-toolbar, .stack-actions').forEach(function (part) { part.hidden = false; });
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
  // The drag-and-drop input is added to a page after this script (only a page with such an input has it), so a card that holds one is set up when the page has been parsed.
  function wantsParsons(card) {
    var data = card.querySelector('script.ctm-stack-data');
    return !!data && /"type"\s*:\s*"parsons"/.test(data.textContent || '');
  }
  // The same for the equivalence reasoning input.
  function wantsEquiv(card) {
    var data = card.querySelector('script.ctm-stack-data');
    return !!data && /"type"\s*:\s*"equiv"/.test(data.textContent || '');
  }
  document.querySelectorAll('.ctm-stack:not(.stack-diagnostic)').forEach(function (card) {
    var start = function () { try { initialize(card); } catch (error) { failCard(card, error); } };
    // The widget's scripts come after this one in the page and run before the document is parsed to its end, so DOMContentLoaded is the time (not the
    // load of every image and font).
    if (document.readyState === 'loading' && (!window.ParsonsInput && wantsParsons(card) || !window.EquivInput && wantsEquiv(card))) document.addEventListener('DOMContentLoaded', start, {once: true});
    else start();
  });
})();
