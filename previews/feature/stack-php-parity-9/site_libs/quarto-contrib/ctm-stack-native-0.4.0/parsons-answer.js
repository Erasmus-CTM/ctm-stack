// SPDX-License-Identifier: AGPL-3.0-or-later
// The Parsons (drag-and-drop) input of a native question: what a [[parsons]] block shows (blockSpec) and the strict reader of the
// learner's answer (readAnswer). Nothing here runs Maxima. The answer is STACK's JSON text:
//   [[{"used": USED, "available": [key, ...]}, TIMESTAMP], ...]          (states, newest first)
//   USED[column][row] is a list of keys: an ordering 1 x 1 x any, a grouping n x 1 x any, a grid n x m x (0 or 1).
// The reader is the same one that the shared widget (ctm-libs, ctm-parsons-input.js) and ctm-checkers (ctm_checkers.parsons.answer)
// have; tests/native/parsons-vectors.json is the list of cases that all three must agree on.
(function (scope) {
  'use strict';
  const LIMITS = {items: 400, columns: 12, rows: 30, cells: 240, keyLength: 200, textLength: 20000, states: 200, usedTotal: 400,
    chars: 262144, depth: 8, timestamp: 99999999999, content: 1048576};
  const has = (object, key) => Object.prototype.hasOwnProperty.call(object, key);
  function fail(message) { throw new Error(message); }

  // JSON in which a repeated key of an object is an error, with bounds on the length and the depth.
  function strictParse(text, maxChars) {
    if (typeof text !== 'string') fail('the answer is not text');
    if (text.length > (maxChars || LIMITS.chars)) fail('the answer is too long');
    let pos = 0;
    const space = () => { while (pos < text.length && ' \t\n\r'.indexOf(text.charAt(pos)) >= 0) pos++; };
    function string() {
      const start = pos++;
      while (pos < text.length) {
        const ch = text.charAt(pos);
        if (ch === '\\') pos += 2;
        else if (ch === '"') { pos++; try { return JSON.parse(text.slice(start, pos)); } catch (error) { fail('a string of the answer is not well-formed'); } }
        else pos++;
      }
      return fail('a string of the answer is not closed');
    }
    function value(depth) {
      if (depth > LIMITS.depth) fail('the answer is nested too deeply');
      space();
      const c = text.charAt(pos);
      if (c === '{') {
        pos++; const object = Object.create(null); space();
        if (text.charAt(pos) === '}') { pos++; return object; }
        for (;;) {
          space();
          if (text.charAt(pos) !== '"') fail('an object key must be a string');
          const key = string();
          if (has(object, key)) fail('the answer repeats the key ' + JSON.stringify(key.slice(0, 40)));
          space();
          if (text.charAt(pos++) !== ':') fail('a colon is missing');
          object[key] = value(depth + 1); space();
          const d = text.charAt(pos++);
          if (d === '}') return object;
          if (d !== ',') fail('a comma or } is missing');
        }
      }
      if (c === '[') {
        pos++; const list = []; space();
        if (text.charAt(pos) === ']') { pos++; return list; }
        for (;;) {
          list.push(value(depth + 1)); space();
          const e = text.charAt(pos++);
          if (e === ']') return list;
          if (e !== ',') fail('a comma or ] is missing');
        }
      }
      if (c === '"') return string();
      const m = /^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?/.exec(text.slice(pos, pos + 40));
      if (m) { pos += m[0].length; return Number(m[0]); }
      if (text.substr(pos, 4) === 'true') { pos += 4; return true; }
      if (text.substr(pos, 5) === 'false') { pos += 5; return false; }
      if (text.substr(pos, 4) === 'null') { pos += 4; return null; }
      return fail('the answer is not well-formed JSON');
    }
    const result = value(0); space();
    if (pos !== text.length) fail('the answer has text after the JSON');
    return result;
  }

  // The answer of a learner. `spec` is what the question fixes: keys (the item keys), columns, rows, clone, log.
  // Returns {states: [{used, available, ts}], first} where `first` is the text of the newest state, [{"used":...,"available":...},ts]:
  // that, and nothing else, is what a response tree reads. Unknown keys, repeated keys (not in clone mode), a wrong shape, values that
  // are not text and sizes beyond the bounds are errors; an answer may leave items out.
  function readAnswer(text, spec) {
    const known = Object.create(null);
    spec.keys.forEach(key => { known[key] = true; });
    const columns = spec.columns || 1, rows = spec.rows || null, grid = rows !== null;
    const parsed = strictParse(text, spec.maxChars);
    if (!Array.isArray(parsed) || !parsed.length) fail('the answer must be a list of states');
    if (parsed.length > (spec.log ? LIMITS.states : 1)) fail(spec.log ? 'the answer has too many states' : 'the answer must hold exactly one state');
    const states = parsed.map(entry => {
      if (!Array.isArray(entry) || entry.length !== 2) fail('a state is a list of an object and a timestamp');
      const body = entry[0], ts = entry[1];
      if (!body || typeof body !== 'object' || Array.isArray(body)) fail('a state needs an object');
      const names = Object.keys(body).sort();
      if (names.length !== 2 || names[0] !== 'available' || names[1] !== 'used') fail('a state object has exactly the keys used and available');
      if (!Number.isInteger(ts) || ts < 0 || ts > LIMITS.timestamp) fail('the timestamp must be a whole number of seconds');
      const seen = Object.create(null);
      let total = 0;
      function keyList(list, where, max) {
        if (!Array.isArray(list)) fail(where + ' must be a list');
        if (list.length > max) fail(where + ' is too long');
        list.forEach(k => {
          if (typeof k !== 'string') fail(where + ' may hold text keys only');
          if (k.length > LIMITS.keyLength) fail('a key is too long');
          if (!known[k]) fail('unknown key ' + JSON.stringify(k.slice(0, 40)));
          if (!spec.clone) { if (seen[k]) fail('the key ' + JSON.stringify(k.slice(0, 40)) + ' is used twice'); seen[k] = true; }
        });
        return list.slice();
      }
      let used = body.used;
      if (!Array.isArray(used) || used.length !== columns) fail('used must have ' + columns + ' column' + (columns === 1 ? '' : 's'));
      used = used.map(column => {
        const expected = grid ? rows : 1;
        if (!Array.isArray(column) || column.length !== expected) fail('every column of used must have ' + expected + (grid ? ' cells' : ' list'));
        return column.map(cell => {
          const list = keyList(cell, 'a list of used', grid ? 1 : (spec.clone ? LIMITS.usedTotal : spec.keys.length));
          total += list.length;
          return list;
        });
      });
      if (total > LIMITS.usedTotal) fail('too many used items');
      return {used, available: keyList(body.available, 'available', LIMITS.usedTotal), ts};
    });
    const newest = states[0];
    return {states, first: JSON.stringify([{used: newest.used, available: newest.available}, newest.ts])};
  }

  // What the content of a [[parsons]] block says, as a specification of the input (the data that the page needs to make it).
  // `meta` is what the build read from the header of the block; `content` is the text of the block after the author's {#...#} values were
  // evaluated: JSON, either {"key": "text", ...}, a text that holds [["key", "text"], ...] (what parsons_encode and match_encode return), or
  // {"steps": ..., "headers": [...], "available_header": "...", "index": [...]} with the steps in one of those forms.
  function blockSpec(meta, content) {
    if (typeof content !== 'string' || content.length > LIMITS.content) fail('the content of the block is not text or is too long');
    let value = strictParse(content.trim(), LIMITS.content);
    const wrapperKeys = ['steps', 'options', 'headers', 'index', 'available_header'];
    let headers, availableHeader, index;
    const stepsOf = candidate => {
      if (typeof candidate === 'string') candidate = strictParse(candidate.trim(), LIMITS.content);
      return candidate;
    };
    value = stepsOf(value);
    if (value && typeof value === 'object' && !Array.isArray(value)) {
      const keys = Object.keys(value);
      if (keys.includes('steps') && keys.every(k => wrapperKeys.includes(k))) {
        if (has(value, 'options') && !(value.options && typeof value.options === 'object' && !Array.isArray(value.options) && !Object.keys(value.options).length))
          fail('the options of the block (Sortable options) are not supported in this build');
        headers = value.headers; availableHeader = value.available_header; index = value.index;
        value = stepsOf(value.steps);
      }
    }
    const items = [];
    if (Array.isArray(value)) {
      value.forEach(pair => {
        if (!Array.isArray(pair) || pair.length < 2 || typeof pair[0] !== 'string' || typeof pair[1] !== 'string') fail('every step is a list of a key and a text, both text');
        items.push({key: pair[0], text: pair[1]});
      });
    } else if (value && typeof value === 'object') {
      Object.keys(value).forEach(key => {
        if (typeof value[key] !== 'string') fail('the text of the step ' + JSON.stringify(key.slice(0, 40)) + ' is not text');
        items.push({key, text: value[key]});
      });
    } else fail('the steps must be a JSON object of keys and texts or a list of [key, text] pairs');
    if (!items.length || items.length > LIMITS.items) fail('the block needs 1 to ' + LIMITS.items + ' steps');
    const seen = Object.create(null);
    items.forEach(item => {
      if (!item.key || item.key.length > LIMITS.keyLength) fail('every key of a step has 1 to ' + LIMITS.keyLength + ' characters');
      if (seen[item.key]) fail('the key ' + JSON.stringify(item.key.slice(0, 40)) + ' is used for two steps');
      seen[item.key] = true;
      if (item.text.length > LIMITS.textLength) fail('the text of a step is too long');
    });
    if (items.every(item => /^[0-9]+$/.test(item.key)) && !Array.isArray(value)) fail('the keys of the steps cannot all be numbers');
    const columns = meta.columns || 1, rows = meta.rows || null;
    const mode = !meta.columns ? 'proof' : rows === null ? 'group' : 'grid';
    const texts = (list, where) => {
      if (!Array.isArray(list) || list.some(t => typeof t !== 'string' || t.length > LIMITS.textLength)) fail(where + ' must be a list of texts');
      return list;
    };
    if (headers !== undefined) {
      texts(headers, 'headers');
      if (headers.length !== columns) fail(mode === 'proof' ? 'the headers of a proof are a list of one text' : 'headers: one text for each of the ' + columns + ' columns');
    }
    if (availableHeader !== undefined) {
      if (Array.isArray(availableHeader) && availableHeader.length === 1) availableHeader = availableHeader[0];
      if (typeof availableHeader !== 'string' || availableHeader.length > LIMITS.textLength) fail('available_header must be a text');
    }
    if (index !== undefined) {
      if (mode !== 'grid') fail('an index needs both columns and rows');
      texts(index, 'index');
      if (index.length !== rows + 1) fail('index: one text for the corner and each of the ' + rows + ' rows');
    }
    // A proof has no columns: the widget shows its header "Construct your solution here:" and names its list by it, unless the block gives headers of its own.
    return {mode, columns: mode === 'proof' ? null : columns, rows, transpose: !!meta.transpose, clone: !!meta.clone, log: !!meta.log, items,
      ...(headers !== undefined ? {headers: headers.slice()} : {}), ...(availableHeader !== undefined ? {availableHeader} : {}),
      ...(index !== undefined ? {index: index.slice()} : {}),
      itemHeight: meta.itemHeight ?? null, itemWidth: meta.itemWidth ?? null, width: meta.width ?? null, height: meta.height ?? null, aspectRatio: meta.aspect ?? null};
  }

  const api = Object.freeze({LIMITS, strictParse, readAnswer, blockSpec});
  if (typeof module === 'object' && module.exports) module.exports = api;
  else scope.NativeParsons = api;
})(typeof globalThis !== 'undefined' ? globalThis : this);
