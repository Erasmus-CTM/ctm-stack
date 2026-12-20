// SPDX-License-Identifier: AGPL-3.0-or-later AND GPL-3.0-or-later
// Derived from STACK (https://github.com/maths/moodle-qtype_stack, commit 33383047af39; copyright the University
// of Edinburgh, Aalto University and STACK's other contributors; STACK states GPL version 3 or later). See NOTICE.
// Shared Node/browser execution of native compiled PRT and CASText programs.
// No SymPy preparation, independent response-tree walker or grading fallback.
(function (root) {
  'use strict';
  const STACK = typeof module==='object'&&module.exports?require('./stack-pin.js'):root.CTMStackRevision;
  const own = (o, k) => Object.prototype.hasOwnProperty.call(o, k);
  // The reader of a Parsons answer and of the content of a [[parsons]] block (parsons-answer.js, loaded before this file).
  const parsonsLib = () => root.NativeParsons || (typeof require === 'function' ? require('./parsons-answer.js') : null);
  // The equivalence reasoning input (equiv-engine.js, loaded after this file; the page's worker imports it, Node requires it).
  const equivLib = () => root.CTMEquivEngine || (typeof require === 'function' ? require('./equiv-engine.js') : null);
  const escape = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[c]));
  function fault(message, kind = 'author') { return Object.assign(new Error(message), {kind, code: 'maxima-question'}); }
  function name(value) {
    if (typeof value !== 'string' || !(/^[A-Za-z][A-Za-z0-9_]*$/.test(value) || /^%[A-Za-z][A-Za-z0-9]*$/.test(value)) || value.startsWith('ctm_')) throw fault('Unsafe native variable name');
    return value;
  }
  // Maxima strings use literal control characters, not JSON's \n/\u escapes.
  function quote(value) {
    const parts = String(value).split(/([\x00-\x1f\x7f])/).filter(Boolean).map(s =>
      /^[\x00-\x1f\x7f]$/.test(s) ? 'ascii(' + s.charCodeAt(0) + ')' : JSON.stringify(s));
    return parts.length > 1 ? 'sconcat(' + parts.join(',') + ')' : parts[0] || '""';
  }
  const bool = x => x ? 'true' : 'false';
  const CAS_ERROR = 'Native STACK could not evaluate this expression';
  // STACK questiontype.php and question.php::grade_response exclude formative trees from both
  // the available and the earned marks. They still run for feedback and XML question tests.
  const feedbackStyle = (question, prt) => question.native?.compiled?.prts?.[prt.name]?.feedbackStyle ?? prt.feedbackstyle ?? 1;
  const scoringPrts = question => (question.prts || []).filter(p => feedbackStyle(question, p) !== 0);
  // The symbol of the compact (2) and symbolic (3) feedback styles: the class of the score is correct, incorrect or
  // partiallycorrect (Moodle's graded states, with the thresholds 0.000001 and 0.999999).
  const scoreSymbol = fraction => {
    const kind = fraction <= 0.000001 ? ['incorrect', 'red', '\u2717', 'Incorrect'] : fraction >= 0.999999 ? ['correct', 'green', '\u2713', 'Correct']
      : ['partiallycorrect', 'orange', '\u25D0', 'Partially correct'];
    return '<span class="' + kind[0] + '"><span style="font-size: 1.5em; color:' + kind[1] + ';" role="img" aria-label="' + kind[3] + '">' + kind[2] + '</span></span>';
  };
  const map = pairs => '["stack_map"' + pairs.map(([k, v]) => ',[' + quote(k) + ',' + v + ']').join('') + ']';
  const block = (locals, values) => 'block([' + [...new Set(locals)].join(',') + '],' + values.filter(Boolean).join(',') + ')';
  const exact=expression=>'block([ctm_print_value:'+expression+',fpprintprec:0],string(ctm_print_value))';
  const evaluate = source => 'eval_string(' + quote(source) + ')';
  // assessment.mac::numerical_not_alg_equiv tries substitutions that can lie outside the domain.
  // cassession2.class.php drops the diagnostic and the following marker. Match only a known pair
  // on adjacent lines of stack_validate's own output. Maxima print adds a trailing space.
  const probeMarkers = '[' + Array.from({length:11}, (_, i) => quote('STACK: ignore previous error. (' + (i+1) + ') ')).join(',') + ']';
  const readValidationLine = 'if slength(ctm_line)>0 then ctm_lines:endcons(ctm_line,ctm_lines)';
  const readTypeCheckLine = 'if member(ctm_previous,["log: encountered log(0).","expt: undefined: 0 to a negative exponent."])'
    + ' and member(ctm_line,' + probeMarkers + ') then ctm_lines:reverse(rest(reverse(ctm_lines))) else '
    + readValidationLine + ',ctm_previous:ctm_line';
  const aliases = Object.assign(Object.create(null), {ln: 'log', cosec: 'csc', cosech: 'csch',
    arcsin:'asin', arccos:'acos', arctan:'atan', arcsec:'asec', arccot:'acot', arccsc:'acsc',
    arcsinh:'asinh', arccosh:'acosh', arctanh:'atanh', arcsech:'asech', arccoth:'acoth', arccsch:'acsch',
    arccosec:'acsc', arsinh:'asinh', arcosh:'acosh', artanh:'atanh', arsech:'asech', arcoth:'acoth', arcsch:'acsch'});
  const calls = new Set(('sqrt sin cos tan sec csc cot sinh cosh tanh sech csch coth exp log abs ' +
    'asin acos atan asec acsc acot asinh acosh atanh asech acsch acoth gcd mod matrix').split(' '));
  const constants = new Map([['pi','%pi'],['%pi','%pi'],['e','%e'],['%e','%e'],['%i','%i']]);
  // The name that a learner (and a teacher) writes for the imaginary unit, by the question's option complexno (the session runs make_complexJ(option)):
  // under `i` the name i is %i; under `j` the name j is %i and i is a plain variable; under `symi` and `symj` the unit is written %i, and i and j are
  // plain variables. A name that the option does not bind is read as typed.
  const UNIT_NAME = {i: 'i', j: 'j', symi: null, symj: null};
  const unitName = complexno => { if (!Object.hasOwn(UNIT_NAME, complexno)) throw fault('Unsupported question option complexno: ' + complexno); return UNIT_NAME[complexno]; };
  // Convert native display vocabulary, preserving quoted string contents.
  // `keep`: the names of the question's variables. A constant whose name is the name of one of them stays written with its %, so that the
  // text keeps the author's variable and the constant apart.
  // `complexno`: the question's option, which says how the imaginary unit is written: %i is written as the name that the option binds to it (i, j) and stays %i
  // when the option binds none (symi, symj) or when a variable of the question has that name.
  const written=(text,keep,complexno='i')=>text.replace(/"(?:\\.|[^"\\])*"|%pi\b|%e\b|%i\b|\bnoun(?:and|or|not)\b/g,token=>{
    if(token.startsWith('"'))return token;
    if(token==='%i'){const unit=unitName(complexno);return unit===null||keep&&keep.has(unit)?token:unit;}
    return keep&&token[0]==='%'&&keep.has(token.slice(1))?token:token.replace(/^%/,'').replace(/^noun/,'');
  });
  // The operators that a composed matrix(...) text contributes by its own structure.
  const STRUCTURAL_OPERATORS = ['(', ')', '[', ']', '{', '}', ','];
  // The cells of a composed matrix([a,b],[c,d]) text (the card writes it, an XML test input is one), or null.
  function matrixCells(text) {
    const split = (body) => {
      const parts = []; let depth = 0, from = 0, quoted = false;
      for (let at = 0; at < body.length; at++) {
        const ch = body[at];
        if (quoted) { if (ch === '\\') at++; else if (ch === '"') quoted = false; continue; }
        if (ch === '"') quoted = true;
        else if ('([{'.includes(ch)) depth++;
        else if (')]}'.includes(ch)) { if (--depth < 0) return null; }
        else if (ch === ',' && depth === 0) { parts.push(body.slice(from, at)); from = at + 1; }
      }
      if (depth !== 0 || quoted) return null;
      parts.push(body.slice(from));
      return parts;
    };
    const match = /^matrix\s*\(([\s\S]*)\)$/.exec(text.trim());
    const rows = match && split(match[1]);
    if (!rows) return null;
    const cells = [];
    for (const row of rows) {
      const inner = /^\s*\[([\s\S]*)\]\s*$/.exec(row);
      const parts = inner && split(inner[1]);
      if (!parts) return null;
      cells.push(...parts);
    }
    return cells;
  }
  // The Maxima text of an admitted learner expression, built from the admitted tree only. Binary arithmetic is written with
  // the parentheses its precedence and associativity need and no more, so that Maxima reads a*b*c and a+b+c as one product and
  // one sum (a parenthesis around a left operand would make it a product of a product, which the answer tests that look at the
  // form of the answer, and an author's feedback variables, take apart differently). Every other construct keeps its own
  // parentheses.
  const ARITHMETIC = {'+':10,'-':10,'*':20,'/':20,'^':30,'**':30};
  const RELATIONS = ['<', '>', '<=', '>=', '#'];
  // The names of at most two characters that the runtime itself defines (a function, a macro, an alias or a function of the Maxima language: `apropos("")` on
  // runtime-v4). STACK lets a student call any name of at most two characters (`In` apart), so a call of one of them would run the runtime's function. The engine
  // refuses the ones of UNVETTED_SHORT_CALLS (`at` and `ev` apply bindings or evaluate, `is` and `go` are language forms, `ed`, `cv`, `dv` and `mi` are not
  // functions that a question uses) and applies the others as typed. tests/native/learner-source.test.mjs lists the runtime's names again and fails when this list is not that list.
  const RUNTIME_SHORT_NAMES = ['JF', 'at', 'cf', 'cv', 'dv', 'ed', 'ev', 'gd', 'go', 'is', 'km', 'lg', 'ln', 'mi', 'op', 'pi'];
  const UNVETTED_SHORT_CALLS = new Set(['at', 'cv', 'dv', 'ed', 'ev', 'go', 'is', 'mi']);
  // Names of at most two characters that Maxima reads as an operator or as the imaginary unit and not as the name of a function: before a
  // bracket they are not a call, and the student policy refuses them (`i(1)`, `in(1)`, `or(1)`).
  const NOT_FUNCTION_NAMES = new Set(['i', 'in', 'or']);
  // The shared grammar protects log10 from implicit multiplication even in insertstars
  // modes 6 and 7. Use that name for STACK's log_10 call token before admission, keeping
  // quoted text and other names intact. A space after '(' preserves the input length limit.
  function base10Arguments(raw, options) {
    if (!/log_?10 *\(/.test(raw)) return [raw, options];
    const {forbiddenWords, questionVariables, authorNames} = options;
    const reserved = word => forbiddenWords.includes(word) || questionVariables.includes(word) || authorNames.includes(word);
    const text = raw.replace(/"(?:[^"\\]|\\.)*"|[%_A-Za-z][%_A-Za-z0-9]*(?: *\()?/g, token =>
      /^log_10 *\($/.test(token) ? token.replace('log_10','log10') + ' ' : token);
    // Both the spelling the learner used and the function that will run must be permitted.
    if (reserved('lg') || reserved('log10') || (text !== raw && reserved('log_10'))) {
      return [text, {...options, forbiddenWords:[...forbiddenWords, 'log10', 'log_10']}];
    }
    return [text, options];
  }
  // The display form of a float (filter 910_inert_float_for_display): dispdp(x, places) keeps the digits that the learner typed (9.8100), displaysci(m, places, power) a
  // float with an exponent. Only a units input is shown this way for now (the others print the value, as before).
  function inertFloat(text) {
    const raw = text.toLowerCase();
    const dp = raw.includes('.') ? raw.split('.')[1].split('e')[0].length : 0;
    if (!raw.includes('e')) return 'dispdp(' + text + ',' + dp + ')';
    const [mantissa, power] = raw.split('e');
    return 'displaysci(' + mantissa + ',' + dp + ',' + parseInt(power, 10) + ')';
  }
  function learnerSource(tree, display = false, complexno = 'i') {
    let count = 0;
    const unit = unitName(complexno);
    // Returns [text, precedence]; an atom has the precedence 100.
    function visit(n, depth) {
      if (!n || ++count > 700 || depth > 350 || !Array.isArray(n.children)) throw fault('Malformed admitted expression', 'runtime');
      const children = n.children.map(c => visit(c, depth + 1));
      const texts = children.map(c => c[0]);
      if (n.kind === 'number' && /^(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?$/.test(n.value)) return [display && /[.eE]/.test(n.value) ? inertFloat(n.value) : n.value, 100];
      if (n.kind === 'name' && /^%?[A-Za-z_][A-Za-z_0-9]*$/.test(n.value)) return [constants.get(n.value) || (n.value === unit ? '%i' : n.value), 100];
      if (n.kind === 'boolean' && ['true','false'].includes(n.value)) return [n.value, 100];
      if (n.kind === 'unary' && ['+','-'].includes(n.value) && children.length === 1) return ['(' + n.value + (children[0][1] < 100 ? '(' + texts[0] + ')' : texts[0]) + ')', 100];
      // The plus/minus of an equivalence reasoning line (the operator #pm# of the library; only the admission of those lines yields it).
      if (n.kind === 'unary' && n.value === '+-' && children.length === 1) return ['(#pm# ' + (children[0][1] < 100 ? '(' + texts[0] + ')' : texts[0]) + ')', 100];
      if (n.kind === 'binary' && n.value === '+-' && children.length === 2) return ['(' + children.map(c => c[1] < 100 ? '(' + c[0] + ')' : c[0]).join(' #pm# ') + ')', 100];
      if (n.kind === 'binary' && Object.hasOwn(ARITHMETIC, n.value) && children.length === 2) {
        const precedence = ARITHMETIC[n.value], power = precedence === 30;
        // The left operand of a power and the right operand of every other operator need parentheses at equal precedence.
        const side = (child, strict) => child[1] < precedence || strict && child[1] === precedence ? '(' + child[0] + ')' : child[0];
        return [side(children[0], power) + (n.value === '**' ? '^' : n.value) + side(children[1], !power), precedence];
      }
      if (n.kind === 'equation' && children.length === 2) return ['(' + texts.join('=') + ')', 100];
      if (n.kind === 'logical' && ['not','and','or','xor','xnor','implies'].includes(n.value)) {
        const op = ['not','and','or'].includes(n.value) ? 'noun' + n.value : n.value;
        if (n.value === 'not' && children.length === 1) return ['(' + op + ' ' + texts[0] + ')', 100];
        if (children.length === 2) return ['(' + texts.join(' ' + op + ' ') + ')', 100];
      }
      if (n.kind === 'list' || n.kind === 'set') return [(n.kind === 'list' ? '[' : '{') + texts.join(',') + (n.kind === 'list' ? ']' : '}'), 100];
      // The relations and the postfix factorial of the extended grammar (STACK's student grammar: x<2, 3<=y, x#1, n!, n!!), and a string literal
      // (the lexer of the admission reads exactly "([^"\\]|\\.)*", so the text is one Maxima string).
      if (n.kind === 'compare' && RELATIONS.includes(n.value) && children.length === 2) return ['(' + texts.join(n.value) + ')', 100];
      if (n.kind === 'postfix' && ['!', '!!'].includes(n.value) && children.length === 1) return [(children[0][1] < 100 ? '(' + texts[0] + ')' : texts[0]) + n.value, 100];
      if (n.kind === 'string' && /^"(?:[^"\\]|\\.)*"$/.test(n.value)) return [studentString(n.value.slice(1, -1).replace(/\\(.)/g, '$1')), 100];
      if (n.kind === 'call' && calls.has(aliases[n.value] || n.value)) return [(aliases[n.value] || n.value) + '(' + texts.join(',') + ')', 100];
      // A call that the extended grammar approved (a function that STACK lets a student call and that the refusal lists of the engine do not hold,
      // or a name of at most two characters that nothing defines): the function is applied as typed. The names of at most two characters that the
      // runtime defines and that STACK does not let students use stay refused (tests/native/learner-source.test.mjs checks the runtime's own list).
      if (n.kind === 'call' && n.policy === true && /^[A-Za-z][A-Za-z0-9_]*$/.test(n.value) && !UNVETTED_SHORT_CALLS.has(n.value) && !NOT_FUNCTION_NAMES.has(n.value)) {
        if (n.value === 'log10' || n.value === 'log_10') {
          if (texts.length !== 1) throw fault(n.value + ' needs one argument', 'learner');
          return ['lg(' + texts[0] + ',10)', 100];
        }
        return [n.value + '(' + texts.join(',') + ')', 100];
      }
      // Syntax admission alone does not authorize helper calls or indexing.
      throw fault('This expression is outside the native learner-call subset', 'learner');
    }
    return visit(tree, 0)[0];
  }
  function tidy(value, compiled) {
    for (const [key, text] of Object.entries(compiled.language.latexReplacements)) value = value.split(key).join(text);
    return value.replace(/\n /g, '').replace(/\n/g, '').replace(/ {4}/g, ' ').replace(/ {3}/g, ' ').replace(/ {2}/g, ' ');
  }
  // A STACK string input is text, not an expression: one Maxima string literal.
  const maximaString = text => '"' + String(text).replace(/\\/g, '\\\\').replace(/"/g, '\\"') + '"';
  // What a student's text becomes before it is a string of the engine's programs (the rewriting that the shared string filter of STACK
  // applies to the strings of a student's answer): the character sequences that open a script, a tag, a comment, a handler attribute or
  // a MathJax delimiter in the page that shows the answer are broken with a zero-width space or an entity. The replacements run in this
  // order and a case-insensitive match is replaced by the lower-case text.
  const SANITISE = [['\\[', '\\&#8203;['], ['\\]', '\\&#8203;]'], ['\\(', '\\&#8203;('], ['\\)', '\\&#8203;)'], ['$$', '$&#8203;$']].map(([from, to]) => [from, to, false])
    .concat([['<script', '&lt;&#8203;script'], ['</script>', '&lt;&#8203;/script&gt;'], ['<iframe', '&lt;&#8203;iframe'], ['</iframe>', '&lt;&#8203;/iframe&gt;'],
      ['<style', '&lt;&#8203;style'], ['</style>', '&lt;&#8203;/style&gt;'], ['<div', '&lt;&#8203;div'], ['</div>', '&lt;&#8203;/div&gt;'],
      ['/>', '/&gt;'], ['</', '&lt;/'], ['<!--', '&lt;!--'], ['-->', '--&gt;']].map(([from, to]) => [from, to, true]));
  const SANITISE_ATTRIBUTES = [[/(on)([a-z]+[ \t\n\r\f\v]*)(=)/gi, (m, a, b) => 'on&#0;' + b + '&#0;&#61;'],
    [/(href)([ \t\n\r\f\v]*)(=)/gi, (m, a, b) => 'href&#0;' + b + '&#61;'], [/(src)([ \t\n\r\f\v]*)(=)/gi, (m, a, b) => 'src&#0;' + b + '&#61;']];
  const sanitise = text => {
    let value = String(text);
    for (const [from, to, insensitive] of SANITISE)
      value = insensitive ? value.replace(new RegExp(from.replace(/[.*+?^${}()|[\]\\\/-]/g, '\\$&'), 'gi'), () => to) : value.split(from).join(to);
    for (const [pattern, replace] of SANITISE_ATTRIBUTES) value = value.replace(pattern, replace);
    return value;
  };
  const studentString = text => maximaString(sanitise(text));
  const textLatex = text => '\\texttt{' + String(text).slice(0, 80).replace(/[\\{}$&#^_%~]/g, c =>
    ({'\\':'\\textbackslash{}','^':'\\textasciicircum{}','~':'\\textasciitilde{}'}[c] || '\\' + c)).replace(/\s/g, ' ') + (String(text).length > 80 ? '\\ldots' : '') + '}';
  // A board's code travels as data in a script element that is never run;
  // the page puts it into its sandboxed frame.
  function boardHTML(meta, code) {
    if (!meta || typeof meta !== 'object' || typeof meta.id !== 'string' || !/^board[0-9]+$/.test(meta.id) || typeof code !== 'string') throw fault('Malformed native board', 'runtime');
    const data = JSON.stringify({version: 1, code, refs: meta.refs || {}, width: meta.width ?? null, height: meta.height ?? null, aspect: meta.aspect ?? null})
      .replace(/[<>&\u2028\u2029]/g, c => '\\u' + c.charCodeAt(0).toString(16).padStart(4, '0'));
    return '<div class="stack-jsxgraph" data-board="' + meta.id + '"><script type="application/json" class="stack-jsxgraph-code">' + data
      + '</script><p class="stack-jsxgraph-note">This question has an interactive graph; it needs JavaScript.</p></div>';
  }
  // The place of a Parsons input: the specification of the widget is data of the place (the page reads it, checks it again and makes the widget).
  function parsonsHTML(inputName, spec) {
    const data = {name: inputName, ...spec};
    return '<span class="stack-answer stack-parsons" data-name="' + escape(inputName) + '" data-parsons-spec="' + escape(JSON.stringify(data)) + '" role="group" aria-label="Answer ' + escape(inputName) + '"></span>';
  }
  // `places`, when given, receives where the engine wrote the places of the question's inputs, validations, feedbacks and boards into the text
  // that it returns: {start, end, kind, name} (kind input, validation, feedback or board; offsets into the returned text, in UTF-16 units). The page
  // takes its places from this list and from nothing the text itself says (ctm-stack.js, questionFragment): a text that an author wrote and that
  // looks like a place is text.
  function casttext(value, compiled, io = token => '[[' + token[1] + ':' + token[2] + ']]', report = null, places = null, collected = null) {
    const unmask=s=>s.replace(/QMCHAR/g,'?');
    let nodes = 0;
    // `at` is where the returned text begins in the whole text (null inside a board's code, which has no places).
    function render(v, depth, masked = false, at = null) {
      if (++nodes > 10000 || depth > 64) throw fault('Native CASText output exceeded its bound');
      if (typeof v === 'string') {
        for (const [key, text] of Object.entries(compiled.statics)) v = v.split(key).join(text);
        return masked?unmask(v):v;
      }
      if (!Array.isArray(v)) throw fault('Malformed native CASText output', 'runtime');
      if (v[0] === '%root') {
        let position = at, text = '';
        for (const child of v.slice(1)) {
          const part = render(child, depth + 1, true, position);
          text += part;
          if (position !== null) position += part.length;
        }
        return text;
      }
      if (v[0] === 'ctm_python_feedback' && v.length === 2 && typeof v[1] === 'string') return escape(v[1]);
      if (v[0] === 'smlt' && v.length === 2) { const text=tidy(v[1], compiled); return masked?unmask(text):text; }
      if (v[0] === 'ioblock' && v.length === 3) {
        // The input of the type parsons is made by its [[parsons]] block, where the block stands; this place holds nothing.
        if (v[1] === 'input' && compiled.parsonsInputs?.includes(v[2])) return '';
        const text=io(v), shown = masked?unmask(text):text;
        if (places && at !== null) places.push({start: at, end: at + shown.length, kind: String(v[1]), name: String(v[2])});
        return shown;
      }
      if (v[0] === 'jsxgraph' && v.length === 3 && typeof v[1] === 'string') {
        let meta; try { meta = JSON.parse(v[1]); } catch (error) { throw fault('Malformed native board', 'runtime'); }
        const board = boardHTML(meta, render(v[2], depth + 1, true));
        if (places && at !== null) places.push({start: at, end: at + board.length, kind: 'board', name: meta.id});
        return board;
      }
      if (v[0] === 'parsons' && v.length === 3 && typeof v[1] === 'string') {
        let meta; try { meta = JSON.parse(v[1]); } catch (error) { throw fault('Malformed native Parsons block', 'runtime'); }
        if (!collected || at === null) throw fault('A Parsons block is supported in the question text only');
        let spec; const lib = parsonsLib();
        try { spec = lib.blockSpec(meta, render(v[2], depth + 1, true)); }
        catch (error) { throw fault('Parsons block (input ' + meta.input + '): ' + error.message); }
        if (own(collected, meta.input)) throw fault('The input ' + meta.input + ' has more than one Parsons block');
        collected[meta.input] = spec;
        const html = parsonsHTML(meta.input, spec);
        if (places) places.push({start: at, end: at + html.length, kind: 'input', name: meta.input});
        return html;
      }
      if (v[0] === '%strans' && v.length === 2) {
        if (!root.NativeFeedback) throw fault('Native feedback formatter is missing', 'runtime');
        // The argument that the answer tests Equiv and EquivFirst show is TeX, not the protocol text.
        const argument = typeof v[1] === 'string' && v[1].includes('\\begin{array}') ? equivLib().argumentFeedback(v[1], tidy, compiled) : null;
        if (argument) return masked ? unmask(argument.html) : argument.html;
        const description = root.NativeFeedback.describe(v[1], compiled.language);
        // A message STACK sends that this build has no English text for is shown as it is (the key and its
        // arguments, visibly marked), never raised at grading time; the build reports it.
        if (!description.translated && report) report.push('Untranslated STACK feedback (' + description.reason + '): ' + v[1]);
        return masked?unmask(description.html):description.html;
      }
      throw fault('Unsupported compiled CASText output block: ' + v[0]);
    }
    return render(value, 0, false, places ? 0 : null);
  }

  // ---- STACK's multiple choice inputs: dropdown, checkbox, radio (stack/input/dropdown/dropdown.class.php and its two
  // subclasses) and boolean. The teacher's answer is a list [[value, correct(, display)], ...]; the learner chooses by
  // the key of an option (1, 2, ...), and the answer of the input is the value of the option (a list of them for checkbox).
  const CHOICE_TYPES = ['dropdown', 'checkbox', 'radio'];
  // stack_utils::next_element and list_to_array_workhorse (not recursive): the items of a printed list, split at the
  // commas outside brackets.
  function nextElement(list, delimiter) {
    if (list === '') return null;
    if (list.trim().startsWith('"')) {
      let found = false;
      for (let at = list.indexOf('"') + 1; at < list.length; at++) {
        if (list[at] === '"' && list[at - 1] !== '\\') found = true;
        if (found && list[at] === delimiter) return list.slice(0, at);
      }
      return list;
    }
    const nesting = [0, 0, 0];
    for (let at = 0; at < list.length; at++) {
      const open = '[({'.indexOf(list[at]), close = '])}'.indexOf(list[at]);
      if (open >= 0) nesting[open]++;
      else if (close >= 0) nesting[close]--;
      else if (list[at] === delimiter && !nesting[0] && !nesting[1] && !nesting[2]) return list.slice(0, at);
    }
    return !nesting[0] && !nesting[1] && !nesting[2] ? list : null;
  }
  function listToArray(text) {
    let list = text.trim();
    list = list.length < 2 ? '' : list.slice(1, list.length - 1);
    const items = [];
    for (let item = nextElement(list, ','); item !== null; item = nextElement(list, ',')) {
      items.push(item);
      list = list.slice(item.length + 1);
    }
    return items;
  }
  // The inputs that hold text, not an expression (a Maxima string: stack_string_input, stack_freetext_input), and the inputs
  // whose answer is written on several lines (stack_textarea_input: a list of expressions, stack_varmatrix_input: a matrix).
  const TEXT_INPUTS = ['string', 'freetext', 'parsons'], LINE_INPUTS = ['textarea', 'varmatrix', 'equiv'];
  const isText = input => TEXT_INPUTS.includes(input.type);
  // The inputs that read an empty answer as the name EMPTYANSWER when they have the option allowempty (the others: see the branches of `admit`).
  const EMPTY_ANSWER_INPUTS = ['algebraic', 'numerical'];
  // The inputs for which the text EMPTYANSWER is a blank answer when the input has no allowempty (the answer of an empty input is that name).
  const EMPTY_NAME_BLANK_INPUTS = [...EMPTY_ANSWER_INPUTS, 'units'];
  // The length in bytes, as PHP's strlen counts it (the page's worker has no Buffer).
  const byteLength = text => new TextEncoder().encode(text).length;
  const FREETEXT_LIMIT = 4096, LINES_LIMIT = 200, CELLS_LIMIT = 256;
  // The place of an equivalence reasoning input: the specification of the widget (ctm-libs, ui/ctm-equiv-input.js) is data of the place.
  function equivHTML(input) {
    const options = input.inputoptions || {};
    const data = {name: input.name, monospace: phpTruthy(options.monospace), align: options.align === 'right' || options.align === 2 || options.align === '2' ? 'right' : 'left',
      comments: phpTruthy(options.comments), hideequiv: phpTruthy(options.hideequiv), hidedomain: phpTruthy(options.hidedomain), firstline: phpTruthy(options.firstline)};
    return '<span class="stack-answer stack-equiv" data-name="' + escape(input.name) + '" data-equiv-spec="' + escape(JSON.stringify(data)) + '" role="group" aria-label="Answer ' + escape(input.name) + '"></span>';
  }
  // The plus/minus of an equivalence line in the value of a test input: the operator #pm# (`a #pm# 2`, or the call `"#pm#"(2)` of the prefix form), and
  // `+(-5)`, which is what the author's `+-5` is when the author's text is read as Maxima reads it. The learner writes `a +- 2`, `+-2`.
  function plusMinusText(text) {
    const call = '"#pm#"(', close = (from) => {
      let depth = 1, quoted = false;
      for (let i = from; i < text.length; i++) {
        const c = text[i];
        if (quoted) { if (c === '\\') i++; else if (c === '"') quoted = false; } else if (c === '"') quoted = true; else if (c === '(') depth++; else if (c === ')' && --depth === 0) return i;
      }
      return -1;
    };
    for (let at = text.indexOf(call); at >= 0; at = text.indexOf(call, at + 1)) {
      const end = close(at + call.length);
      if (end < 0) return text;
      text = text.slice(0, at) + '+-(' + plusMinusText(text.slice(at + call.length, end)) + ')' + text.slice(end + 1);
    }
    const prefix = /(^|[=<>(,]|\bor\b|\band\b)(\s*)\+\(-/g;
    for (let found = prefix.exec(text); found; found = prefix.exec(text)) {
      const plus = found.index + found[0].length - 3, end = close(plus + 2);
      if (end < 0) break;
      text = text.slice(0, plus) + '+-' + text.slice(plus + 3, end) + text.slice(end + 1);
      prefix.lastIndex = found.index;
    }
    return text.replace(/ #pm# /g, ' +- ');
  }
  // A textarea uses ordinary expression admission. Only equivalence lines can read
  // STACK's plus/minus operator. A quoted string containing its name is still text.
  function checkTextareaValue(input, text) {
    if (!text.includes('#pm#')) return;
    const expression = text.replace(/"(?:\\.|[^"\\])*"/g, (s, i) =>
      s === '"#pm#"' && text[i + s.length] === '(' ? '#pm#' : '""');
    if (expression.includes('#pm#')) throw fault('The textarea input ' + input.name + ' cannot read the plus/minus operator #pm#. Only equivalence reasoning inputs support it.');
  }
  // What a learner types for the Maxima value `source` of an input of the given type (the model answer, a test input).
  function inputText(input, source, complexno = 'i', variables = []) {
    const keep = new Set([...variables, ...(input.forbiddenWords || [])]);
    const text = String(source).trim();
    if (input.type === 'equiv') {
      // A line is an expression, `= expression` (stackeq: the learner left out the left side), `let name = value` (stacklet), or a comment in quotes.
      if (text === 'EMPTYANSWER') return '';
      return listToArray(text).map(item => {
        const line = item.trim(), prefix = /^stackeq\(([\s\S]*)\)$/.exec(line), let_ = /^stacklet\(([^,()]+),([\s\S]*)\)$/.exec(line);
        return prefix ? '= ' + written(prefix[1].trim(), keep, complexno) : let_ ? 'let ' + written(let_[1].trim(), keep, complexno) + '=' + written(let_[2].trim(), keep, complexno) : /^"(?:\\.|[^"\\])*"$/.test(line) ? line : plusMinusText(written(line, keep, complexno));
      }).join('\n');
    }
    if (isText(input)) return /^"(?:\\.|[^"\\])*"$/.test(text) ? text.slice(1, -1).replace(/\\(.)/g, '$1') : text;
    if (input.type === 'notes') return 'Notes';
    if (input.type === 'textarea') {
      checkTextareaValue(input, text);
      return text === 'EMPTYANSWER' ? '' : listToArray(text).map(item => written(item.trim(), keep, complexno)).join('\n');
    }
    if (input.type === 'varmatrix') {
      const inner = /^matrix\(([\s\S]*)\)$/.exec(text);
      if (!inner) return written(text, keep, complexno);
      return listToArray('[' + inner[1] + ']').map(row => listToArray(row.trim()).map(cell => written(cell.trim(), keep, complexno).replace(/\s+/g, '')).join(' ')).join('\n');
    }
    return written(text, keep, complexno);
  }
  // stack_utils::all_substring_strings
  function substringStrings(text) {
    const strings = []; let inside = false, slash = false, begin = -1;
    for (let at = 0; at < text.length; at++) {
      const c = text[at];
      if (inside) {
        if (c === '"' && !slash) { inside = false; strings.push(text.slice(begin, at)); }
        else if (c === '\\') slash = !slash;
        else if (slash) slash = false;
      } else if (c === '"') { inside = true; slash = false; begin = at + 1; }
    }
    return strings;
  }
  const maximaStringContent = text => text.slice(1, -1).replace(/\\\\|\\"/g, m => m === '\\\\' ? '\\' : '"');
  // The expression as STACK shows it to a student when it is not displayed by TeX (get_inputform of the printed value): the
  // noun forms of the logic and set operators and a quoted function name lose their marks.
  function inputForm(text) {
    return text.replace(/"(?:\\.|[^"\\])*"|[^"]+/g, part => part.startsWith('"') ? part
      : part.replace(/(^|[^A-Za-z0-9_%])'(?=[A-Za-z])/g, '$1').replace(/\bnoun(and|or|not)\b/g, '$1')
        .replace(/%(union|intersection)\b/g, '$1').replace(/ # /g, '#').replace(/([0-9])[eE]([+-]?[0-9])/g, '$1E$2'));
  }
  const phpTruthy = value => value !== false && value !== '' && value !== '0' && value != null;
  // A printed value that is run as a program again (the value of an option, the display of an option): the author's data, never
  // the learner's text. A name that could reach the system, a Lisp call or a string made into code stops it.
  const CHOICE_FORBIDDEN = /(^|[^A-Za-z0-9_])(?:eval_string|parse_string|batchload|batch|load|loadfile|system|lisp|to_lisp|compile_file|translate_file|with_stdout|openr|openw|opena|read|apply|funmake|define|kill|remvalue|stringout|save|plot2d|plot3d|draw|printf|print|error|errcatch|catch|throw)\s*\(|\?/;
  // The printed value of a chosen option (only _INPUT_STRING and the canonical form read it, never a program): length and control characters.
  function choiceShown(text) {
    if (/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/.test(text) || text.length > 8192) throw fault('A choice of the input is not a value that may be shown', 'author');
    return text;
  }
  function choiceText(text) {
    const outside = text.replace(/"(?:\\.|[^"\\])*"/g, '""');
    if (CHOICE_FORBIDDEN.test(outside) || /[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/.test(text) || text.length > 8192) throw fault('A choice of the input is not an expression that may be evaluated', 'author');
    return text;
  }
  // adapt_to_model_answer: the options of a choice input from the printed teacher's answer. `input.choice` holds
  // the display mode and whether "not answered" is offered. Returns {options: [{key, value, display, correct, latex?}],
  // errors, teacher, notanswered, correct}.
  function choiceModel(input, source) {
    const allowEmpty = phpTruthy(input.inputoptions?.allowempty), checkbox = input.type === 'checkbox';
    const mode = input.choice?.display || 'casstring';
    const result = {options: [], errors: [], teacher: '', teacherDisplay: '', notanswered: '(Clear my choice)', mode, correct: 0};
    let text = source;
    const strings = substringStrings(text);
    strings.forEach((string, key) => { text = text.split('"' + string + '"').join('[STR:' + key + ']'); });
    const items = listToArray(text);
    const bad = () => result.errors.push('The model answer field for this input is malformed: ' + source + '. ');
    if (!items.length) { bad(); result.teacher = '[ERR]'; return result; }
    const seen = new Set(), correct = [], correctDisplay = [], values = [];
    let position = 0;
    for (const distractor of items) {
      position++;
      const value = listToArray(distractor).map(item => item.replace(/\[STR:([0-9]+)\]/g, (m, key) => strings[Number(key)] === undefined ? m : '"' + strings[Number(key)] + '"'));
      if (value.length < 2) { bad(); continue; }
      if (seen.has(value[0])) result.errors.push('Duplicate values have been found when generating the input options. ');
      seen.add(value[0]);
      const item = {value: value[0], display: value.length > 2 ? value[2] : value[0], correct: value[1].trim() === 'true', index: position, displayAt: value.length > 2 ? 3 : 1};
      if (item.display.startsWith('["%root",')) throw fault('A choice label written with castext() is not supported by the native engine yet', 'author');
      if (item.correct) { result.correct++; correct.push(item.value); correctDisplay.push(item.display); }
      if (item.value === 'notanswered') {
        let label = item.display === 'notanswered' ? result.notanswered : item.display;
        if (label.startsWith('"')) label = label.slice(1, -1);
        result.notanswered = label;
      } else values.push(item);
    }
    if (!checkbox && !result.correct && !allowEmpty) { result.errors.push('The teacher did not indicate at least one correct answer. '); return result; }
    // Keys 1, 2, ... in the order of the list; "not answered" has the key '' and comes first (key_order).
    values.forEach((item, at) => { item.key = String(at + 1); });
    result.options = values;
    if (!result.correct && allowEmpty) { result.teacher = checkbox ? '[EMPTYANSWER]' : 'EMPTYANSWER'; }
    else result.teacher = checkbox ? '[' + correct.join(',') + ']' : correct[0];
    result.teacherDisplay = correctDisplay;
    result.notAnsweredValue = allowEmpty ? 'EMPTYANSWER' : '';
    return result;
  }
  // The displayed form of an option that is not TeX: a string as it is, an expression in code (casstring), as the display
  // mode of the input says for the others (set later, the TeX comes from Maxima).
  function choiceLabels(model) {
    const needTeX = [];
    for (const item of model.options) {
      const display = item.display.trim();
      if (display.startsWith('"')) item.label = maximaStringContent(display);
      else if (model.mode === 'casstring') item.label = inputForm(display);
      else { item.label = null; needTeX.push(item); }
    }
    return needTeX;
  }
  function choiceTeX(item, tex, mode) {
    return mode === 'LaTeXdisplay' ? '\\[' + tex + '\\]' : mode === 'LaTeXdisplaystyle' ? '\\(\\displaystyle ' + tex + '\\)' : '\\(' + tex + '\\)';
  }
  // The HTML of an option's label: the author's text may carry modest markup and entities, and nothing that runs.
  const LABEL_TAGS = new Set(['b', 'i', 'em', 'strong', 'u', 's', 'sub', 'sup', 'code', 'kbd', 'br', 'span', 'small', 'p', 'ul', 'ol', 'li', 'div']);
  function labelHTML(text) {
    return String(text).replace(/<(\/?)([A-Za-z][A-Za-z0-9]*)\b[^>]*>|&(?!(?:#[0-9]+|#x[0-9A-Fa-f]+|[A-Za-z][A-Za-z0-9]*);)|[<>"]/g, (m, slash, tag) => {
      if (tag) return LABEL_TAGS.has(tag.toLowerCase()) ? '<' + slash + tag.toLowerCase() + '>' : m.replace(/</g, '&lt;').replace(/>/g, '&gt;');
      return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[m];
    });
  }
  // The text of an option of a drop-down list (a text, not markup: html_writer::select).
  const optionText = text => String(text).replace(/&(?!(?:#[0-9]+|#x[0-9A-Fa-f]+|[A-Za-z][A-Za-z0-9]*);)/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  // The key of the option that has this printed value (get_input_ddl_key compares the texts, and PHP compares two numeric
  // texts as numbers); null when the value is not an option.
  function choiceKey(model, text) {
    const numeric = t => /^\s*[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\s*$/.test(t);
    const same = (a, b) => a === b || numeric(a) && numeric(b) && Number(a) === Number(b);
    if (text === 'EMPTYANSWER') return '';
    const found = model.options.find(item => same(item.value, text) || same(item.value, '"' + text + '"'));
    return found ? found.key : null;
  }
  // A printed answer (a test input, the teacher's vector) as the learner's choice: the key, or the keys of a checkbox.
  function choiceAnswer(input, model, text) {
    if (!model || model.errors.length) return '';
    if (input.type === 'checkbox') {
      const trimmed = text.trim();
      if (trimmed === '' || trimmed === '[]') return '';
      return listToArray(trimmed).map(item => choiceKey(model, item)).filter(key => key !== null && key !== '').join(',');
    }
    return choiceKey(model, text) ?? '';
  }
  // The input as the question text shows it. The names that group radio buttons are made by the card: they must not collide
  // between cards.
  function choiceHTMLInput(input, model, safe) {
    const label = 'aria-label="Answer ' + safe + '"';
    if (model.errors.length) return '<span class="stack-input-error" data-name="' + safe + '" role="alert">' + escape(model.errors.join(' ')) + '</span>';
    const options = model.options;
    if (input.type === 'dropdown') {
      return '<select class="stack-answer stack-choice" data-choice="dropdown" data-name="' + safe + '" ' + label + '>'
        + (input.choice?.notanswered === false ? '' : '<option value="">' + optionText(model.notanswered) + '</option>')
        + options.map(item => '<option value="' + item.key + '">' + optionText(item.html) + '</option>').join('') + '</select>';
    }
    const kind = input.type === 'checkbox' ? 'checkbox' : 'radio';
    const entries = [];
    if (kind === 'radio' && input.choice?.notanswered !== false) entries.push(['', model.notanswered]);
    for (const item of options) entries.push([item.key, item.html]);
    return '<div class="stack-answer stack-choice" data-choice="' + kind + '" data-name="' + safe + '" role="' + (kind === 'radio' ? 'radiogroup' : 'group') + '" ' + label + '>'
      + entries.map(([key, html]) => '<div class="option"><label><input type="' + kind + '" value="' + key + '"> <span class="stack-choice-label">' + labelHTML(html) + '</span></label></div>').join('') + '</div>';
  }
  // The learner's choice that is the teacher's answer (the first correct option, the correct options of a checkbox).
  function teacherChoice(input, model) {
    const correct = model.options.filter(item => item.correct);
    return input.type === 'checkbox' ? correct.map(item => item.key).join(',') : correct.length ? correct[0].key : '';
  }
  // The Maxima variable that holds the evaluated list of options of a choice input in the program (the values of the options are never
  // printed and read again: an option is `ctm_choice_k[index][1]`, its display `...[3]`).
  // question.php (get_cached 'units'): a question is in units mode when one of its inputs is a units input or one of the response tree nodes uses a Units* answer test.
  // The mode declares the units of the SI system for the session (stack_unit_si_declare(true), before the question variables) and lets the answers of every input
  // that does not say `nounits` read the units.
  const questionUnits = question => (question.inputs || []).some(i => i.type === 'units') || (question.prts || []).some(p => (p.nodes || []).some(n => /^Units/.test(n.test || '')));
  const choiceVariable = (question, input) => 'ctm_choice_' + question.inputs.findIndex(i => i.name === input.name);
  const choiceValue = (variable, item) => variable + '[' + item.index + '][1]';
  // The value of the chosen options as an expression of the program: the value of the option, a list of them for a checkbox.
  function choiceExpression(input, model, variable, items) {
    if (input.type === 'checkbox') return '[' + items.map(item => choiceValue(variable, item)).join(',') + ']';
    return items.length ? choiceValue(variable, items[0]) : 'EMPTYANSWER';
  }
  function choiceTeacherExpression(input, model, variable) {
    const correct = model.options.filter(item => item.correct);
    return input.type === 'checkbox' && !correct.length ? '[EMPTYANSWER]' : choiceExpression(input, model, variable, correct);
  }
  const BOOLEAN = [['false', 'False'], ['true', 'True'], ['', '(Clear my choice)']];

  // ---- The accuracy options of a numerical input (mindp, maxdp, minsf, maxsf, intnum): stack_ast_container_silent::get_decimal_digits and
  // is_int, and inputbase::validation_display. They look at the answer as it was typed (the parsed answer, not its value).
  // The text of a node as STACK prints it: no spaces, nothing but the characters of the answer.
  function plainText(n) {
    const child = i => plainText(n.children[i]);
    if (['number', 'name', 'boolean'].includes(n.kind)) return n.value;
    if (n.kind === 'unary') return n.value + child(0);
    if (n.kind === 'binary') return child(0) + (n.value === '**' ? '^' : n.value) + child(1);
    if (n.kind === 'call') return n.value + '(' + n.children.map(plainText).join(',') + ')';
    if (n.kind === 'list') return '[' + n.children.map(plainText).join(',') + ']';
    if (n.kind === 'set') return '{' + n.children.map(plainText).join(',') + '}';
    if (n.kind === 'index') return child(0) + '[' + child(1) + ']';
    if (n.kind === 'equation') return child(0) + '=' + child(1);
    if (n.kind === 'logical') return n.children.length === 1 ? n.value + ' ' + child(0) : child(0) + ' ' + n.value + ' ' + child(1);
    return '';
  }
  function decimalDigits(tree) {
    let root = tree;
    // The first numerical part: signs, the numerator of a fraction and the first factor of a product are looked through.
    for (;;) {
      if (root.kind === 'unary' && root.children.length === 1) root = root.children[0];
      else if (root.kind === 'binary' && (root.value === '*' || root.value === '/')) root = root.children[0];
      else break;
    }
    let leading = 0, indefinite = 0, trailing = 0, meaningful = 0, places = 0, front = true, scientific = false;
    for (const c of plainText(root)) {
      if (!front && /[0-9]/.test(c)) places++;
      if (c.toLowerCase() === 'e') {
        if (meaningful + leading + indefinite > 0) scientific = true;
        else continue;
      }
      if (c === '0') {
        if (meaningful === 0) leading++;
        else if (front) indefinite++;
        else if (meaningful > 0) { meaningful += 1 + indefinite + trailing; indefinite = 0; trailing = 0; }
        else trailing++;
      } else if ((c === '-' || c === '+') && meaningful === 0) continue;
      else if (c === '.' && front) { front = false; meaningful += indefinite; indefinite = 0; leading = 0; }
      else if (/[0-9]/.test(c)) { meaningful += indefinite + 1; indefinite = 0; }
      else if (meaningful + leading + indefinite > 0) break;
    }
    const digits = {decimalplaces: places};
    if (meaningful === 0) digits.lowerbound = digits.upperbound = Math.max(1, leading);
    else if (!front) digits.lowerbound = digits.upperbound = meaningful;
    else { digits.lowerbound = meaningful; digits.upperbound = meaningful + indefinite; }
    return digits;
  }
  // PHP's comparison of two option texts (numeric strings, or false): numbers compare as numbers, false is a boolean.
  const phpNumber = value => typeof value === 'string' && /^\s*[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?\s*$/.test(value) ? Number(value) : null;
  const looseEqual = (a, b) => typeof a === 'boolean' || typeof b === 'boolean' ? phpTruthy(a === undefined ? false : a) === phpTruthy(b === undefined ? false : b) : phpNumber(a) !== null && phpNumber(a) === phpNumber(b);
  // The messages of the accuracy options for an answer that is valid so far, in the order of validation_display.
  // stack_ast_container_silent::is_int: the answer, as typed, is an integer with an optional sign.
  const integerAnswer = text => /^\s*[+-]?\s*[0-9]+\s*$/.test(text);
  function numericalMessages(options, entry, flags, valid) {
    const messages = [];
    const flag = name => phpTruthy(options[name]);
    if (flag('floatnum') && flags.float === 'false') messages.push('This input expects a floating point number.');
    if (flag('intnum') && !entry.isInt) messages.push('This input expects an explicit integer.');
    const read = name => options[name] === undefined ? false : options[name];
    const mindp = read('mindp'), maxdp = read('maxdp'), minsf = read('minsf'), maxsf = read('maxsf');
    if (phpTruthy(mindp) || phpTruthy(maxdp) || phpTruthy(minsf) || phpTruthy(maxsf)) {
      const f = entry.digits;
      let checked = false;
      const lt = (n, value) => n < phpNumber(value), gt = (n, value) => n > phpNumber(value);
      if (typeof mindp !== 'boolean' && typeof maxdp !== 'boolean' && looseEqual(mindp, maxdp)) {
        checked = true;
        if (lt(f.decimalplaces, mindp) || gt(f.decimalplaces, maxdp)) messages.push('You must supply exactly \\( ' + mindp + ' \\) decimal places.');
      }
      // The second test of STACK reads minsf twice (the PHP source compares minsf with itself, and then minsf with maxsf).
      if (typeof minsf !== 'boolean' && looseEqual(minsf, maxsf)) {
        checked = true;
        if (lt(f.upperbound, minsf) || gt(f.lowerbound, maxsf)) messages.push('You must supply exactly \\( ' + minsf + ' \\) significant figures.');
      }
      if (!checked && typeof mindp !== 'boolean' && lt(f.decimalplaces, mindp)) messages.push('You must supply at least \\( ' + mindp + ' \\) decimal places.');
      if (!checked && typeof maxdp !== 'boolean' && gt(f.decimalplaces, maxdp)) messages.push('You must supply at most \\( ' + maxdp + ' \\) decimal places.');
      if (!checked && typeof minsf !== 'boolean' && lt(f.upperbound, minsf)) messages.push('You must supply at least \\( ' + minsf + ' \\) significant figures.');
      if (!checked && typeof maxsf !== 'boolean' && gt(f.lowerbound, maxsf)) messages.push('You must supply at most \\( ' + maxsf + ' \\) significant figures.');
    }
    if (flag('rationalnum') && flags.rational === 'false') messages.push('This input expects a fraction or rational number.');
    if (flag('realnum') && valid && messages.length === 0 && flags.real !== 'true') messages.push('This input expects a real number.');
    return messages;
  }
  // The cosmetic options of a text input: `align:right` (STACK's class algebraic-units-right, algebraic-right) and `monospace` (input-monospace).
  function answerClasses(input) {
    const options = input.inputoptions || {};
    return ['stack-answer', options.align === 'right' ? 'stack-align-right' : '', phpTruthy(options.monospace) ? 'stack-monospace' : ''].filter(Boolean).join(' ');
  }
  // A plain grid uses the evaluated model's dimensions. CTM's sizing element can let the learner resize either axis.
  function matrixBounds(input, shape) {
    return input.matrix || Object.fromEntries(['rows','cols'].map((axis, at) =>
      [axis,{auto:false,initial:shape[at],min:shape[at],max:shape[at]}]));
  }
  function matrixSizeError(bounds, shape) {
    for (const [index, axis] of ['rows','cols'].entries()) {
      const {min,max} = bounds[axis];  // The importer requires min = initial = max for a fixed axis.
      if (!Number.isSafeInteger(shape?.[index]) || shape[index] < min || shape[index] > max)
        return 'The number of ' + (axis === 'rows' ? 'rows' : 'columns') + ' must be ' + (min === max ? min : 'between ' + min + ' and ' + max) + '.';
    }
    return '';
  }
  function inputHTML(token, question, teachers, hints = {}, choices = {}) {
    const channel = token[1], key = token[2], safe = escape(key);
    const input = question.inputs.find(i => i.name === key);
    if (channel === 'feedback' && (question.prts.some(p => p.name === key)||key==='checker'&&question.checker)) return '<span class="stack-feedback" data-name="' + safe + '"></span>';
    if (!input) throw fault('Unknown native CASText input: ' + key);
    if (channel === 'validation') return '<span class="stack-validation" data-name="' + safe + '" aria-live="polite"></span>';
    if (channel !== 'input') throw fault('Unsupported native CASText input channel: ' + channel);
    if (input.type === 'matrix') {
      const spec = {name: key, ...matrixBounds(input, teachers[key].shape)};
      return '<span class="stack-answer stack-matrix" data-name="' + safe + '" data-matrix-spec="' + escape(JSON.stringify(spec)) + '" role="group" aria-label="Answer ' + safe + '"></span>';
    }
    if (CHOICE_TYPES.includes(input.type)) return choiceHTMLInput(input, choices[key], safe);
    if (input.type === 'equiv') return equivHTML(input);
    if (input.type === 'singlechar') return '<input class="stack-answer" data-name="' + safe + '" aria-label="Answer ' + safe + '" size="1" maxlength="1" autocomplete="off" spellcheck="false">';
    if (['freetext', 'textarea', 'notes', 'varmatrix'].includes(input.type)) {
      // The model answer of a variable-size matrix is a matrix (stack_varmatrix_input::adapt_to_model_answer also reads column vectors c(...),
      // row vectors r(...) and augmented matrices; this engine does not).
      if (input.type === 'varmatrix' && teachers[key].type !== 'matrix')
        throw fault('The model answer of the variable-size matrix input ' + key + ' is not a matrix: the native engine reads matrix(...) only, not c(...), r(...) or aug_matrix(...)');
      // The syntax hint fills the box (syntaxattribute 0) or is the placeholder (1); the box is as wide as boxsize says, with the rows of the hint.
      const hint = hints[key] || '', rows = Math.min(40, Math.max(input.type === 'notes' ? 3 : 5, String(hint).split('\n').length + (input.type === 'freetext' ? 3 : 1)));
      const cols = Math.min(120, Math.max(20, input.boxsize)), placeholder = input.syntaxattribute === 1 && hint ? ' placeholder="' + escape(hint) + '"' : '';
      return '<textarea class="' + answerClasses(input) + '" data-name="' + safe + '" aria-label="Answer ' + safe + '" rows="' + rows + '" cols="' + cols + '" autocomplete="off" spellcheck="false"' + placeholder + '>'
        + (input.syntaxattribute === 1 ? '' : escape(hint)) + '</textarea>';
    }
    if (input.type === 'boolean') {
      // stack_boolean_input::get_choices: false, true and "not answered", the last one selected when nothing was chosen.
      return '<select class="stack-answer stack-choice" data-choice="boolean" data-name="' + safe + '" aria-label="Answer ' + safe + '">'
        + BOOLEAN.map(([value, text]) => '<option value="' + value + '">' + text + '</option>').join('') + '</select>';
    }
    // The syntax hint: syntaxattribute 0 fills the box, 1 is the placeholder (inputbase::render_html).
    const hint = hints[key] ? ' ' + (input.syntaxattribute === 1 ? 'placeholder' : 'value') + '="' + escape(hints[key]) + '"' : '';
    return '<input class="' + answerClasses(input) + '" data-name="' + safe + '" aria-label="Answer ' + safe + '" size="' + Math.min(60, Math.max(1, input.boxsize)) + '" autocomplete="off"' + hint + '>';
  }
  function typeOf(expression) {
    return 'if matrixp(' + expression + ') then "matrix" else if listp(' + expression + ') then "list" else if setp(' + expression + ') then "set" else if equationp(' + expression + ') then "equation" else "scalar"';
  }
  // stack_utils::rational_approximation / fix_to_continued_fraction (stack/utils.class.php).
  function rationalApproximation(n, accuracy) {
    accuracy = Math.pow(10, -accuracy);
    const sign = n < 0 ? -1 : 1;
    n = Math.abs(n);
    if (Math.floor(n) === n) return [sign * n, 1];
    let p0 = 1, q0 = 0, p1 = Math.floor(n), q1 = 1, x1 = n, steps = 0;
    while (steps < 100) {
      steps++;
      if (Math.abs(p1 / q1 - n) <= accuracy) break;
      const fraction = x1 - Math.floor(x1);
      if (fraction === 0) break;
      x1 = 1 / fraction;
      const a = Math.floor(x1), p2 = a * p1 + p0, q2 = a * q1 + q0;
      p0 = p1; q0 = q1; p1 = p2; q1 = q2;
    }
    return [sign * p1, q1];
  }
  function fixToContinuedFraction(n, accuracy = 4) {
    if (!Number.isFinite(n)) return n;
    const [p, q] = rationalApproximation(n, accuracy);
    return p / q;
  }
  // PHP's round(): half away from zero, on the shortest decimal form of the number.
  function phpRound(value, digits = 3) {
    if (!Number.isFinite(value) || value === 0) return value;
    const text = String(Math.abs(value));
    if (/e/.test(text)) return Math.abs(value) < Math.pow(10, -digits - 1) ? 0 : value;
    return Math.sign(value) * Number(Math.round(Number(text + 'e' + digits)) + 'e-' + digits);
  }
  const roundPrtScore = value => phpRound(fixToContinuedFraction(value, 4), 3);
  // questiontestresult::test_answer_note: [matches, reasons].
  function answerNoteMatches(expected, actual) {
    expected = expected.trim(); actual = [...actual];
    if (expected === '') return [false, ['The expected answer note is empty']];
    if (expected === '()') return [true, []];
    if (!actual.length) return expected === 'NULL' ? [true, []] : [false, ['The expected answer note is not NULL, but no answer note was given']];
    if (expected === 'NULL') return [false, ['The expected answer note is NULL, but the answer note was ' + actual.at(-1)]];
    const last = actual.at(-1);
    let start = false, end = true;
    if (expected.startsWith('[')) { start = true; expected = expected.slice(1); }
    if (expected.startsWith('(')) expected = expected.slice(1);
    if (expected.endsWith(']')) expected = expected.slice(0, -1);
    if (expected.endsWith(')')) { end = false; expected = expected.slice(0, -1); }
    const wanted = expected.split('|').map(n => n.trim()), messages = [];
    if (start && wanted[0] !== actual[0]) messages.push('The first answer note should be ' + wanted[0] + ', but was ' + actual[0]);
    if (end && wanted.at(-1) !== last) messages.push('The last answer note should be ' + wanted.at(-1) + ', but was ' + last);
    if (messages.length) return [false, messages];
    for (const note of wanted) {
      const found = actual.findIndex(n => n.trim() === note);
      if (found < 0) messages.push('The answer note ' + note + ' was expected but did not occur');
      else actual = actual.slice(found + 1);
    }
    return [!messages.length, messages];
  }
  function emptyTestCase(responses, inputs, expected, given = responses) {
    // questiontest.php reads the named response before its validation field.
    // Dropdown and radio submit a key (empty for an unknown option). A
    // checkbox submits the original list under its name unless it is empty.
    for (const input of inputs) {
      const key = typeof input === 'string' ? input : input.name;
      const row = input.type === 'dropdown' || input.type === 'radio' ? responses : given;
      if (!row || !own(row, key)) continue;
      const value = row[key];
      if (input.type === 'checkbox' && value === '[]') continue;
      if (String(value ?? '') !== '') return false;
    }
    return Object.values(expected || {}).every(wanted => (typeof wanted === 'string' ? wanted : wanted.note) === 'NULL');
  }
  const testAnswerNote = (expected, actual) => answerNoteMatches(expected, actual)[0];
  // questiontestresult::get_prt_states for one PRT. `expected` is {score, penalty, note}
  // (null score or penalty when the XML left it empty), `actual` null for a PRT that was not evaluated.
  function prtOutcome(prtName, expected, actual, questionPenalty) {
    const reasons = [], tolerance = 10e-6;
    const wantedScore = expected.score == null ? null : roundPrtScore(Number(expected.score));
    const wantedPenalty = expected.penalty == null ? null : roundPrtScore(Number(expected.penalty));
    const score = actual && actual.score != null ? roundPrtScore(actual.score) : null;
    const penalty = actual && actual.penalty != null ? roundPrtScore(actual.penalty) : null;
    if ((wantedScore === null) !== (score === null) || Math.abs((wantedScore || 0) - (score || 0)) > tolerance) {
      if (wantedScore !== -1) reasons.push('score');
    }
    const wanted = wantedPenalty !== null ? wantedPenalty : questionPenalty;
    const note = expected.note || '';
    if (note !== 'NULL' && note !== prtName + '-bail' && (penalty === null || Math.abs((wanted || 0) - penalty) > tolerance) && wanted !== -1) reasons.push('penalty');
    const [matches, messages] = answerNoteMatches(note, actual ? actual.answerNotes : []);
    if (!matches) reasons.push('answer note: ' + messages.join(' '));
    return {passed: !reasons.length, reasons};
  }
  // The question options of STACK (stack_options): the value that applies when the question does not set one,
  // and the commands that stack_options::get_cas_commands runs before each CAS session. The first six are
  // functions of stackmaxima.mac (they change the session's display), sqrtsign and matrixparens are variables.
  const OPTION_DEFAULTS = {decimals: '.', scientificnotation: '*10', multiplicationsign: 'dot', complexno: 'i',
    inversetrig: 'cos-1', logicsymbol: 'lang', sqrtsign: '1', matrixparens: '['};
  const OPTION_VALUES = {decimals: ['.', ','], scientificnotation: ['*10', 'E'], multiplicationsign: ['dot', 'cross', 'onum', 'none', 'space'],
    complexno: ['i', 'j', 'symi', 'symj'], inversetrig: ['cos-1', 'acos', 'arccos', 'arsinh'], logicsymbol: ['lang', 'symbol'],
    sqrtsign: ['1', '0'], matrixparens: ['[', '(', '', '{', '|']};
  function questionOptions(question) {
    const options = {...OPTION_DEFAULTS};
    for (const [key, value] of Object.entries(question.options || {})) {
      if (!own(OPTION_VALUES, key) || !OPTION_VALUES[key].includes(value)) throw fault('Unsupported question option ' + key + ': ' + value);
      options[key] = value;
    }
    return options;
  }
  const optionCommands = o => ['texput_decimal(' + quote(o.decimals) + ')', 'texput_scientificnotation(' + quote(o.scientificnotation) + ')',
    'make_multsgn(' + quote(o.multiplicationsign) + ')', 'make_complexJ(' + quote(o.complexno) + ')',
    'make_arccos(' + quote(o.inversetrig) + ')', 'make_logic(' + quote(o.logicsymbol) + ')'];
  class Engine {
    constructor(evaluateProgram, admission, checker) { this.evaluateProgram = evaluateProgram; this.admission = admission; this.checker=checker; }
    check(question, variant) {
      if (!question || question.native?.schema !== 1 || question.native.stackRevision !== STACK || !/^[a-f0-9]{64}$/.test(question.native.questionHash)) throw fault('Malformed native question plan');
      if (variant && (variant.schema !== 1 || variant.questionHash !== question.native.questionHash || !Number.isInteger(variant.seed) || variant.seed < 1 || variant.seed > 2147483647)) throw fault('Stale native variant plan');
      if (!this.admission || this.admission.stackCommit !== STACK) throw fault('Shared admission does not match native STACK');
      // An input's allowed words never unlock a name that the engine refuses to run (the program of the question calls what a learner types).
      for (const input of question.inputs || []) {
        if (!input.allowedWords?.length) continue;
        if (typeof this.admission.isUnsafeWord !== 'function') throw fault('Shared admission does not name the words that no input may allow');
        const unsafe = input.allowedWords.find(word => this.admission.isUnsafeWord(word));
        if (unsafe !== undefined) throw fault('The allowed word ' + JSON.stringify(unsafe) + ' of the input ' + JSON.stringify(input.name) + ' names a function or a variable that the native engine never runs');
      }
    }
    program(question, variant, expressions) {
      this.check(question, variant);
      const c = question.native.compiled, options = questionOptions(question);
      const engineLocals = ['simp:' + bool(question.simplify), 'assume_pos:' + bool(question.assumepositive),
        'assume_real:' + bool(question.assumereal), 'stack_calculus:false', 'sqrtdispflag:' + bool(options.sqrtsign === '1'),
        'lmxchar:' + quote(options.matrixparens), '%ERR:["stack_map"]', '%NOTES:["stack_map"]', '%FEEDBACK:["stack_map"]',
        '%stmt:"ctm-question"', '_INPUT_STRING:["stack_map"]', 'stack_seed', ...question.inputs.map(i => name(i.name))];
      // A question variable of the name of one of the program's own locals (simp, assume_pos, ...) is that local: the
      // author's assignment changes it for the rest of the program, and it ends with the block.
      const taken = new Set(engineLocals.map(l => l.split(':')[0]));
      const locals = [...engineLocals, ...Object.keys(c.variables.references.write).filter(n => !taken.has(n)).map(name)];
      const functions=Object.values(c.prts).map(p => {
        const identifier=p.function||p.sig.split('(')[0];
        if(!/^[A-Za-z][A-Za-z0-9_]*$/.test(identifier))throw fault('Malformed compiled PRT function');
        return identifier;
      });
      // One local(...) call: Maxima accepts one per block. It holds the response tree functions and the functions that the question variables define.
      const localFunctions = [...functions, ...(c.variables.functions || [])];
      const setup = localFunctions.length?['local('+localFunctions.join(',')+')']:[];
      // The evaluated options of each choice input, bound after the question variables (the author's own evaluation, once per program).
      const unitsDeclaration = questionUnits(question) ? ['stack_unit_si_declare(true)'] : [];
      const bindings = question.inputs.filter(i => CHOICE_TYPES.includes(i.type)).map(i => choiceVariable(question, i));
      const bound = question.inputs.filter(i => CHOICE_TYPES.includes(i.type)).map(i => choiceVariable(question, i) + ':' + (c.inputTeachers?.[i.name] ?? i.teacher));
      locals.push(...bindings);
      if (variant) {
        // Recreate native values/structure from the owned seed. Printed env
        // text is evidence for the checker, never a native state checkpoint.
        setup.push('stack_randseed('+variant.seed+')','stack_seed:'+variant.seed,...optionCommands(options),...unitsDeclaration,c.variables.context,c.variables.statement,...bound);
      } else setup.push('stack_randseed(' + question.native.seed + ')', 'stack_seed:' + question.native.seed, ...optionCommands(options), ...unitsDeclaration, c.variables.context, c.variables.statement, ...bound);
      const text = block(locals, [...setup, ...Object.values(c.prts).map(p => p.def), ...expressions]);
      // ordergreat, orderless and stack_reset_vars act on the symbols that are read after them (Maxima aliases a symbol when
      // it is read), and this program runs them before everything else: the rest of the program is read afterwards.
      const preamble = c.variables.preamble || [];
      return preamble.length ? '(' + preamble.join(',') + ',eval_string(' + quote(text) + '))' : text;
    }
    // The options of every choice input of the question: choiceModel on the teacher's answer, and for the options that are shown as TeX the
    // TeX of their display, from a second program of the same variant (STACK asks the CAS for it after the question variables).
    async choices(question, teachers) {
      const models = {}, needed = [];
      for (const input of question.inputs) {
        if (!CHOICE_TYPES.includes(input.type)) continue;
        const model = models[input.name] = choiceModel(input, teachers[input.name].source);
        for (const item of model.options) { choiceText(item.value); choiceText(item.display); }
        for (const item of choiceLabels(model)) needed.push([input.name, item]);
      }
      if (needed.length) {
        const c = question.native.compiled;
        // The display of an option is the evaluated third element of the author's own list, never its printed text read again.
        const tex = 'block([ctm_t],[' + needed.map(([name, item]) => {
          const input = question.inputs.find(i => i.name === name);
          return '(ctm_t:errcatch(tex1(' + choiceVariable(question, input) + '[' + item.index + '][' + item.displayAt + '])),if ctm_t=[] then "" else ctm_t[1])';
        }).join(',') + '])';
        const rows = await this.evaluateProgram(this.program(question, null, ['simp:false', tex]));
        if (!Array.isArray(rows) || rows.length !== needed.length) throw fault('Native choice display did not return its TeX', 'runtime');
        needed.forEach(([name, item], at) => {
          if (rows[at] === '') models[name].errors.push('The display of the option ' + item.display + ' could not be evaluated. ');
          else item.html = choiceTeX(item, tidy(String(rows[at]), c), models[name].mode);
        });
      }
      for (const input of question.inputs) {
        const model = models[input.name];
        if (!model) continue;
        for (const item of model.options) if (item.html === undefined) {
          const plain = item.label ?? '';
          item.html = input.type === 'dropdown' || item.display.trim().startsWith('"') ? plain : '<code>' + escape(plain) + '</code>';
        }
      }
      return models;
    }
    async prepare(question, seed, numericalResponses = null) {
      if (!Number.isInteger(seed) || seed < 1 || seed > 2147483647) throw fault('Invalid native seed');
      question = {...question, native: {...question.native, seed}};
      const c = question.native.compiled, complexno = questionOptions(question).complexno;
      const teacherSource=i=>c.inputTeachers?.[i.name]??i.teacher;
      // question.php::get_correct_response uses the display value. Keep the exact model
      // for snapshots and checkers, and print displaydp with its trailing zeros for the
      // numerical response. Use the same evaluated value for both representations.
      const teacherValue = input => {
        const source = teacherSource(input);
        if (!numericalResponses || input.type !== 'numerical') return exact(source);
        return 'block([ctm_print_value:' + source + ',fpprintprec:0],if safe_op(ctm_print_value)="displaydp"'
          + ' then [string(ctm_print_value),stack_dispvalue(ctm_print_value)] else string(ctm_print_value))';
      };
      const teachers = map(question.inputs.map(i => [i.name, map([['source',teacherValue(i)], ['type',typeOf(teacherSource(i))],
        ['shape','if matrixp(' + teacherSource(i) + ') then matrix_size(' + teacherSource(i) + ') else []']]) ]));
      const expression = map([['env',map(Object.keys(c.variables.references.write).map(n => [n,exact(name(n))]))],
        ['teachers',teachers], ['texts',map(Object.entries(c.texts))],
        ['math',c.math], ['grading',c.grading],
        ['testInputs',block(['simp',...question.inputs.map(i => name(i.name))], [
          ...question.inputs.map(i => name(i.name) + ':' + teacherSource(i)), 'simp:false', c.testInputs])],
        ['authoredInputs',block(['simp',...question.inputs.map(i => name(i.name))],[
          ...question.inputs.map(i => name(i.name)+':'+teacherSource(i)),'simp:false',c.authoredInputs||'[]'])]]);
      const prepared = await this.evaluateProgram(this.program(question, null, [expression]));
      // Only the build needs the response. Leave the published plan identical to preparation.
      if (numericalResponses) for (const [key, teacher] of Object.entries(prepared.teachers)) {
        if (!Array.isArray(teacher.source)) continue;
        const [source, response] = teacher.source;
        teacher.source = source;
        numericalResponses.set(key, response);
      }
      // A full-mark test can replace the model response when grading the teacher vector.
      // Check the evaluated model itself even in that case.
      for (const input of question.inputs) if (input.type === 'textarea') checkTextareaValue(input, prepared.teachers[input.name].source);
      for (const input of question.inputs) if (input.type === 'matrix') {
        const shape = prepared.teachers[input.name].shape;
        if (!Array.isArray(shape) || shape.length !== 2 || shape.some(n => !Number.isSafeInteger(n) || n < 1 || n > 16) || shape[0]*shape[1] > 64) throw fault('Native matrix teacher exceeds its shape bound');
        const error = matrixSizeError(matrixBounds(input, shape), shape);
        if (error) throw fault('The model answer for ' + input.name + ' does not fit the matrix input. ' + error);
      }
      const variant = {schema:1, questionHash:question.native.questionHash, seed, env:prepared.env,
        teachers:prepared.teachers, testInputs:prepared.testInputs, authoredInputs:prepared.authoredInputs,
        approval:{math:prepared.math,grading:prepared.grading}};
      // The choices of the multiple choice inputs (the options and what each of them is worth) from the printed teacher's answers.
      const choices = await this.choices(question, prepared.teachers);
      if (Object.keys(choices).length) variant.choices = choices;
      // A choice input takes the key of an option: a test input, which is the value of an option, becomes that key.
      const answer = (index, key, value, raw) => {
        const input = question.inputs.find(i => i.name === key);
        if (input && CHOICE_TYPES.includes(input.type)) return choiceAnswer(input, choices[key], value);
        // A test input of a text or a multi-line input is the value that the test names, written as the learner writes it.
        // A notes test supplies the text itself. Only a model answer uses the placeholder "Notes".
        if (input?.type === 'notes') return value;
        if (input && !raw && (isText(input) || LINE_INPUTS.includes(input.type))) return inputText(input, value, complexno, Object.keys(prepared.env));
        // Keep explicit Maxima constants when a shorthand such as e is forbidden.
        // A literal RAW response still goes through validation exactly as supplied.
        return raw ? value : written(value, new Set([...Object.keys(prepared.env), ...(input?.forbiddenWords || [])]), complexno);
      };
      variant.testInputs=prepared.testInputs.map((row,index)=>Object.fromEntries(Object.entries(row).map(([key,value])=>
        [key,answer(index,key,value,question.qtests[index].inputs[key]?.startsWith('RAW:'))])));
      // Keep the supplied values too. A checkbox test reports its list even when no option matches.
      variant.testInputsGiven = prepared.testInputs;
      variant.authoredInputs=prepared.authoredInputs.map((row,index)=>Object.fromEntries(Object.entries(row).map(([key,value])=>
        [key,answer(index,key,value,Object.hasOwn(question.native_test_inputs[index][key],'raw'))])));
      const hints = {}, report = [];
      for (const [field, value] of Object.entries(prepared.texts))
        if (field.startsWith('hint:')) hints[field.slice(5)] = casttext(value, c, undefined, report);
      for (const [field, value] of Object.entries(prepared.texts)) {
        if (field.startsWith('hint:')) continue;
        const target = {questiontext:'question_html', generalfeedback:'generalfeedback_html',
          specificfeedback:'specificfeedback_html', questionnote:'questionnote_html'}[field];
        // The places of the question text (where its inputs, validations, feedbacks and boards stand in `question_html`) travel beside it.
        const places = field === 'questiontext' ? [] : null, collected = field === 'questiontext' ? {} : null;
        variant[target] = casttext(value, c, t => inputHTML(t, question, prepared.teachers, hints, choices), report, places, collected);
        if (places) variant.question_places = places;
        if (collected && Object.keys(collected).length) variant.parsons = collected;
      }
      if (report.length) variant.warnings = [...new Set(report)];
      return variant;
    }
    // `blank` lists the inputs STACK treats as not answered (stack_input::BLANK): an empty answer is
    // not graded and shows no message. A string input is blank when its text is only white space,
    // unless the input has the option allowempty (then the empty text is the answer).
    admit(question, variant, answers, options = {}) {
      this.check(question, variant);
      const c = question.native.compiled, admitted = {}, inputs = {}, blank = new Set(), complexno = questionOptions(question).complexno;
      const questionVariables = Object.keys(variant.env), authorNames = [...questionVariables, ...question.native.feedbackNames];
      // The security of an input (inputbase::validate_student_response): a units input, and every input of a units question that does not say `nounits`, reads the units;
      // the filter 210 (x used as a multiplication sign) is applied to the number inputs and the units input (validate_contents_filters).
      const inUnits = questionUnits(question);
      const unitsOf = input => input.type === 'units' || inUnits && !phpTruthy(input.inputoptions?.nounits);
      const xOf = input => input.type === 'numerical' || input.type === 'units';
      // One expression that a learner wrote (a line of a textarea, a cell of a variable-size matrix, an answer): {feedback} or {source, canonical}.
      const one = (input, raw) => {
        const result = this.admission.admitExpression(...base10Arguments(raw, {insertstars:input.insertstars,questionVariables,authorNames,forbiddenWords:input.forbiddenWords || [],allowedWords:input.allowedWords || [],extended:true,units:unitsOf(input),xMultiplication:xOf(input)}));
        if (result.status !== 'admitted') return {feedback:result.feedback};
        try {
          const source = learnerSource(result.tree, false, complexno), visit = n => [n, ...n.children.flatMap(visit)];
          if (input.forbidfloat && visit(result.tree).some(n => n.kind === 'number' && /[.eE]/.test(n.value))) return {feedback:'Floats are not allowed'};
          return {source, canonical:result.canonical, tree:result.tree};
        } catch (error) { if (error.kind !== 'learner') throw error; return {feedback:error.message}; }
      };
      const unreadable = text => text.length > 32768 || /[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/.test(text);
      for (const input of question.inputs) {
        if (input.type === 'parsons') {
          // STACK's Parsons input is a JSON text (stack_parsons_input extends stack_json_input). The text is read strictly (well-formed, only the keys
          // of the block, the shape of its mode, bounded) and the response tree is given the newest state, written again from what was read, as one
          // Maxima string: the learner's text itself is never part of a program.
          const text = String(answers[input.name] ?? ''), spec = variant.parsons?.[input.name];
          if (!spec) throw fault('The question has no Parsons block for the input ' + input.name);
          const allowEmpty = phpTruthy(input.inputoptions?.allowempty);
          if (text.trim() === '' && !allowEmpty) { blank.add(input.name); inputs[input.name] = {valid:false,blank:true,latex:'',feedback:''}; continue; }
          if (text.trim() === '') { admitted[input.name] = {source:'""',raw:'',canonical:''}; continue; }
          try {
            const read = parsonsLib().readAnswer(text, {keys: spec.items.map(item => item.key), columns: spec.columns, rows: spec.mode === 'grid' ? spec.rows : null, clone: spec.clone, log: spec.log});
            admitted[input.name] = {source:maximaString(read.first),raw:read.first,canonical:read.first};
          } catch (error) { inputs[input.name] = {valid:false,latex:'',feedback:"Invalid state for Parson's input."}; }
          continue;
        }
        if (isText(input) || input.type === 'notes') {
          // Text is kept as typed. STACK accepts notes for display but never evaluates a tree
          // that reads them, so keep them out of both the CAS and the checker inputs.
          const text = String(answers[input.name] ?? '');
          const allowEmpty = phpTruthy(input.inputoptions?.allowempty) || (!!options.teacher && input.type !== 'notes');
          if (text.trim() === '' && !allowEmpty) { blank.add(input.name); inputs[input.name] = {valid:false,blank:true,latex:'',feedback:''}; }
          else if (unreadable(text)) inputs[input.name] = {valid:false,latex:'',feedback:'This text is too long or has control characters'};
          else if (input.type === 'freetext' && byteLength(maximaString(text)) > FREETEXT_LIMIT)
            // The length of STACK's value of the answer: the Maxima string, with its quotes and escapes.
            inputs[input.name] = {valid:false,latex:'',feedback:'Your answer should not be more than ' + FREETEXT_LIMIT + ' characters long. It is currently ' + byteLength(maximaString(text)) + ' characters.'};
          else if (input.type === 'notes') inputs[input.name] = {valid:true,latex:textLatex(text),feedback:'(This input is not assessed automatically by STACK.)'};
          else admitted[input.name] = {source:studentString(text),raw:text,canonical:text};
          continue;
        }
        if (input.type === 'equiv') {
          // The lines of an argument (stack_equiv_input: a textarea of lines that may also be comments, `= expression`, `let name = value`):
          // admitted by the shared admission, written from the admitted trees only (equiv-engine.js).
          const options = input.inputoptions || {};
          const result = equivLib().admit(this.admission, answers[input.name], {insertstars:input.insertstars, questionVariables, authorNames, forbiddenWords:input.forbiddenWords || [],
            allowedWords:input.allowedWords || [], comments:phpTruthy(options.comments), forbidfloat:input.forbidfloat, complexno});
          if (result.status === 'blank') {
            // An empty answer is no answer, or, with the option allowempty, the answer EMPTYANSWER (as a text input's).
            if (phpTruthy(options.allowempty)) admitted[input.name] = {source:'EMPTYANSWER',expression:true,raw:'',canonical:'EMPTYANSWER',empty:true,emptyAnswer:true};
            else { blank.add(input.name); inputs[input.name] = {valid:false,blank:true,latex:'',feedback:''}; }
          } else if (result.status === 'invalid') {
            const verdict = equivLib().refused(result);
            inputs[input.name] = {valid:false,latex:'',feedback:[...verdict.messages, ...verdict.lines.map(line => line.message).filter(Boolean)].join(' '),equiv:verdict};
          } else admitted[input.name] = {source:result.source,raw:result.raw,canonical:result.canonical,equiv:result};
          continue;
        }
        if (input.type === 'textarea') {
          // Every non-empty line is an expression; the answer is the list of them (stack_textarea_input::response_to_contents).
          const text = String(answers[input.name] ?? ''), lines = text.split('\n').map(line => line.trim()).filter(line => line !== '');
          if (!lines.length) { blank.add(input.name); inputs[input.name] = {valid:false,blank:true,latex:'',feedback:''}; continue; }
          if (lines.length > LINES_LIMIT || text.length > 32768) { inputs[input.name] = {valid:false,latex:'',feedback:'This text is too long or has control characters'}; continue; }
          const parts = lines.map(line => one(input, line)), bad = parts.filter(part => part.feedback);
          if (bad.length) inputs[input.name] = {valid:false,latex:'',feedback:[...new Set(bad.map(part => part.feedback))].join(' ')};
          else admitted[input.name] = {source:'[' + parts.map(part => part.source).join(',') + ']',raw:lines.join('\n'),canonical:'[' + parts.map(part => part.canonical).join(',') + ']'};
          continue;
        }
        if (input.type === 'varmatrix') {
          // Every non-empty line is a row, its entries are separated by spaces; a short row is filled with ? (QMCHAR), as stack_varmatrix_input does.
          const text = String(answers[input.name] ?? ''), rows = text.split('\n').map(line => line.trim()).filter(line => line !== '').map(line => line.split(/\s+/));
          const width = Math.max(0, ...rows.map(row => row.length));
          const blankCell = cell => cell === '' || cell === '?' || cell === 'null';
          if (!rows.length || rows.every(row => row.every(blankCell))) { blank.add(input.name); inputs[input.name] = {valid:false,blank:true,latex:'',feedback:''}; continue; }
          if (rows.length * width > CELLS_LIMIT || text.length > 32768) { inputs[input.name] = {valid:false,latex:'',feedback:'This text is too long or has control characters'}; continue; }
          const cells = rows.map(row => [...row, ...Array(width - row.length).fill('?')].map(cell => cell === '?' ? {source:'QMCHAR',canonical:'?'} : Object.assign(one(input, cell), {text:cell})));
          const bad = cells.flat().filter(cell => cell.feedback);
          if (bad.length) {
            // A cell that holds a comma is answered as STACK answers it (stackCas_unencpsulated_varmatrix, stackCas_varmatrix_eg): the text of the
            // cell and the same text with spaces for its commas, each as a highlighted example. The engine escapes the angle brackets that remain.
            const example = text => '<span class="stacksyntaxexample">' + sanitise(text).replace(/</g, '&lt;').replace(/>/g, '&gt;') + '</span>';
            const messages = [...new Set(bad.flatMap(cell => /^A comma in your expression/.test(cell.feedback)
              ? ['In a matrix of variable size <b>use spaces to separate items</b>, not a comma.', 'E.g. ' + example(String(cell.text).replace(/,/g, ' ')) + ' rather than ' + example(cell.text) + '.']
              : [cell.feedback]))];
            inputs[input.name] = {valid:false,latex:'',feedback:messages.join(' ')};
          } else admitted[input.name] = {source:'matrix(' + cells.map(row => '[' + row.map(cell => cell.source).join(',') + ']').join(',') + ')',raw:rows.map(row => row.join(' ')).join('\n'),
            canonical:'matrix(' + cells.map(row => '[' + row.map(cell => cell.canonical).join(',') + ']').join(',') + ')'};
          continue;
        }
        const raw = String(answers[input.name] ?? '').trim();
        // The name EMPTYANSWER is compared as typed, with no trimming (is_blank_response): the text with a space around it is an expression like any other.
        const typedName = String(answers[input.name] ?? '') === 'EMPTYANSWER';
        let feedback = '';
        // stack_singlechar_input::extra_validation: one character (PHP counts bytes).
        if (input.type === 'singlechar' && raw && byteLength(raw) > 1) { inputs[input.name] = {valid:false,latex:'',feedback:'You can only enter a single character here.'}; continue; }
        if (input.type === 'boolean') {
          // stack_boolean_input: true, false or nothing (an empty choice is blank, or the answer EMPTYANSWER with allowempty).
          const allowEmpty = phpTruthy(input.inputoptions?.allowempty);
          if (raw === '' && !allowEmpty) { blank.add(input.name); inputs[input.name] = {valid:false,blank:true,latex:'',feedback:''}; }
          else if (!['true', 'false', ''].includes(raw)) inputs[input.name] = {valid:false,latex:'',feedback:'Invalid input.'};
          else admitted[input.name] = {source: raw || 'EMPTYANSWER', raw, canonical: raw || 'EMPTYANSWER'};
          continue;
        }
        if (CHOICE_TYPES.includes(input.type)) {
          // The learner sends the key of an option (the keys of the options for a checkbox), never an expression: the
          // answer is the value that the teacher gave that option.
          const model = variant.choices?.[input.name], allowEmpty = phpTruthy(input.inputoptions?.allowempty), checkbox = input.type === 'checkbox';
          if (!model || model.errors.length) { inputs[input.name] = {valid:false,latex:'',feedback:model ? model.errors.join(' ') : 'No choices were provided for this drop-down.'}; continue; }
          const given = checkbox ? (raw === '' ? [] : raw.split(',').map(k => k.trim())) : [raw];
          if (given.some(k => !/^[0-9]*$/.test(k))) { inputs[input.name] = {valid:false,latex:'',feedback:'Invalid input.'}; continue; }
          const chosen = checkbox ? model.options.filter(item => given.includes(item.key)) : given[0] === '' || Number(given[0]) === 0 ? [] : model.options.filter(item => item.key === String(Number(given[0])));
          if (!chosen.length && !allowEmpty) {
            if (!checkbox && given[0] !== '' && Number(given[0]) !== 0) inputs[input.name] = {valid:false,latex:'',feedback:'Invalid input.'};
            else { blank.add(input.name); inputs[input.name] = {valid:false,blank:true,latex:'',feedback:''}; }
            continue;
          }
          const shown = choiceShown(checkbox ? '[' + chosen.map(item => item.value).join(',') + ']' : chosen.length ? chosen[0].value : 'EMPTYANSWER');
          const source = choiceExpression(input, model, choiceVariable(question, input), chosen);
          admitted[input.name] = {source, expression: true, raw: shown, canonical: written(shown, undefined, complexno)};
          continue;
        }
        // inputbase::response_to_contents: an empty answer of an algebraic or numerical input with the option allowempty is the answer
        // EMPTYANSWER (a name, which a response tree may test), valid and shown with no message; the text EMPTYANSWER is the same (only exactly as typed).
        if (EMPTY_ANSWER_INPUTS.includes(input.type) && phpTruthy(input.inputoptions?.allowempty) && (raw === '' || typedName)) {
          admitted[input.name] = {source:'EMPTYANSWER',expression:true,raw:'',canonical:'EMPTYANSWER',emptyAnswer:true};
          continue;
        }
        if (!raw || (typedName && EMPTY_NAME_BLANK_INPUTS.includes(input.type))) { blank.add(input.name); inputs[input.name] = {valid:false,blank:true,latex:'',feedback:''}; continue; }
        // STACK validates a matrix input cell by cell (input/matrix/matrix.class.php:310-335), so the structure of
        // the composed matrix(...) text (its parentheses, brackets and commas) is not the student's own and
        // never counts as a forbidden operator; each cell is checked with all the forbidden words.
        const forbiddenWords = input.forbiddenWords || [];
        const structural = input.type === 'matrix' ? forbiddenWords.filter(word => STRUCTURAL_OPERATORS.includes(word)) : [];
        const cells = structural.length ? matrixCells(raw) : null;
        const checkOptions = {insertstars:input.insertstars,questionVariables,authorNames,forbiddenWords:cells ? forbiddenWords.filter(word => !STRUCTURAL_OPERATORS.includes(word)) : forbiddenWords,allowedWords:input.allowedWords || [],units:unitsOf(input),xMultiplication:xOf(input)};
        let result = this.admission.admitExpression(...base10Arguments(raw, {...checkOptions, extended: true}));
        if (result.status === 'admitted' && cells) {
          const rejected = cells.map(cell => this.admission.admitExpression(...base10Arguments(cell, {...checkOptions, forbiddenWords, extended: true}))).filter(r => r.status !== 'admitted');
          if (rejected.length) result = {...result, status:rejected[0].status, feedback:[...new Set(rejected.map(r => r.feedback))].join(' ')};
        }
        if (result.status !== 'admitted') feedback = result.feedback;
        else {
          try {
            const source = learnerSource(result.tree, false, complexno);
            const visit = n => [n, ...n.children.flatMap(visit)];
            const nodes = visit(result.tree);
            // A units input always allows floats (stack_units_input::get_parameter: forbidFloats is false).
            if (input.forbidfloat && input.type !== 'units' && nodes.some(n => n.kind === 'number' && /[.eE]/.test(n.value))) feedback = 'Floats are not allowed';
            else admitted[input.name] = {source,raw,canonical:result.canonical,
              // the message of the filter 210 that goes with a valid answer (the answer is valid and carries it)
              ...(result.notice ? {notice: result.notice} : {}),
              ...(input.type === 'numerical' || input.type === 'units' ? {digits: decimalDigits(result.tree), isInt: integerAnswer(result.normalized)} : {}),
              // The display of a units answer keeps the digits that were typed (9.8100).
              ...(input.type === 'units' ? {display: learnerSource(result.tree, true, complexno)} : {})};
          } catch (error) { if (error.kind !== 'learner') throw error; feedback = error.message; }
        }
        if (feedback) inputs[input.name] = {valid:false,latex:'',feedback};
      }
      return {admitted,inputs,blank};
    }
    // A learner's answer (no `acceptValid`, no `teacher`: those are the author's inputs, the question tests and the teacher's vector) may make the runtime
    // raise a condition that is not a Maxima error (a function that a student may call, given an argument it does not read). STACK shows the same as
    // any other error of the CAS: an invalid answer, or a response tree with an error and no mark. The author's inputs keep the fault, which stops the build.
    async validate(question, variant, answers, options = {}) {
      const learner = !options.acceptValid && !options.teacher;
      const {admitted, inputs} = this.admit(question, variant, answers, options);
      const rows = [], warnings = [];
      for (const input of question.inputs) {
        const entry = admitted[input.name]; if (!entry) continue;
        if (input.type === 'parsons') { inputs[input.name] = {valid:true,latex:'',feedback:''}; continue; }
        if (isText(input)) { inputs[input.name] = {valid:true,latex:textLatex(entry.raw),feedback:''}; continue; }
        if (input.type === 'equiv') {
          if (entry.empty) { inputs[input.name] = {valid:true,latex:'',feedback:''}; continue; }
          const options = input.inputoptions || {};
          rows.push([input.name, equivLib().validationProgram(entry.equiv, {lowestterms:input.requirelowestterms === true, checkvars:Number(options.checkvars) || 0,
            hideequiv:phpTruthy(options.hideequiv), hidedomain:phpTruthy(options.hidedomain), firstline:phpTruthy(options.firstline), assumepos:phpTruthy(options.assume_pos),
            assumereal:phpTruthy(options.assume_real), calculus:phpTruthy(options.calculus),
            teacher:block(['simp:' + bool(question.simplify)], [question.native.compiled.inputTeachers?.[input.name]??input.teacher])})]);
          continue;
        }
        if (entry.emptyAnswer) { inputs[input.name] = {valid:true,latex:'',feedback:''}; continue; }
        // A units input is checked by stack_validate_units (ast.container.class.php: the command of the validation methods `units` and `unitsnegpow`, run with the
        // spaces of products written as STACK writes them), whose value, stackunits(number, units), is the answer that is shown and whose variables are the units found.
        const units = input.type === 'units';
        const validation = units
          ? '(make_multsgn("space"),ctm_x:stack_validate_units([ctm_s],' + bool(input.requirelowestterms) + ',ctm_t,' + (phpTruthy(input.inputoptions?.negpow) ? '"negpow"' : '"inline"') + '))'
          : (input.checkanswertype ? 'stack_validate' : 'stack_validate_typeless') + '([ctm_s],'
          + bool(input.requirelowestterms) + ',ctm_t,0' + (input.checkanswertype ? '' : ',false') + ')';
        const filename = '"/ctm/tmp/native-validation.txt"';
        const checks = ['ctm_s:' + (entry.expression ? entry.source : evaluate(entry.source)), 'with_stdout(' + filename + ',' + validation + ')',
          'ctm_stream:openr(' + filename + ')', 'ctm_line:readline(ctm_stream)',
          'while not is(ctm_line=false) do (' + (!units && input.checkanswertype ? readTypeCheckLine : readValidationLine) + ',ctm_line:readline(ctm_stream))',
          'close(ctm_stream)'];
        // A numerical input takes no variables (its "novars" option); constants such as pi and expressions such as sqrt(2) are numbers.
        if (input.type === 'numerical') checks.push('if ctm_lines#[] then ctm_lines:endcons("This input expects a number.",ctm_lines) '
          + 'else if stack_validate_listofvars(ctm_s)#[] then ctm_lines:endcons("This input expects a number, and so may not contain variables.",ctm_lines)');
        if (input.type === 'matrix' || input.type === 'varmatrix') checks.push('if not matrixp(ctm_s) then ctm_lines:endcons("Enter a matrix",ctm_lines)');
        if (units) {
          // stack_validate_units gives false when its argument cannot be simplified; the display is then taken from a second run on the answer written with the
          // inert floats of the display (dispdp), as the display of an input is (inputbase::validate_student_response: the inert display form).
          checks.push('if ctm_x=false then ctm_lines:endcons("Native STACK could not evaluate this expression",ctm_lines)',
            'ctm_xd:ctm_x',
            'if ctm_x#false then (ctm_d:errcatch(with_stdout(' + filename + ',(make_multsgn("space"),stack_validate_units([' + evaluate(entry.display) + '],'
              + bool(input.requirelowestterms) + ',ctm_t,' + (phpTruthy(input.inputoptions?.negpow) ? '"negpow"' : '"inline"') + ')))),if ctm_d#[] then ctm_xd:ctm_d[1])');
        }
        checks.push('if length(%ERR)>1 then ctm_lines:endcons("Native STACK could not evaluate this expression",ctm_lines)',
          map([...(input.type === 'numerical' ? [['float', 'if ctm_lines=[] or ctm_lines=["This input expects a number, and so may not contain variables."] then string(simp_floatnump(ctm_s)) else ""'],
              ['rational', 'if ctm_lines=[] or ctm_lines=["This input expects a number, and so may not contain variables."] then string(rational_numberp(ctm_s)) else ""'],
              ['real', 'if ctm_lines=[] or ctm_lines=["This input expects a number, and so may not contain variables."] then string(real_numberp(ctm_s)) else ""']] : []),
            ...(input.type === 'matrix' ? [['shape', 'if ctm_lines=[] then matrix_size(ctm_s) else []']] : []),
            ['valid','is(ctm_lines=[])'], ['latex',units ? 'if ctm_x#false then tex1(ctm_xd) else ""' : 'if ctm_lines=[] then tex1(ctm_s) else ""'],
            ['lvars',units ? 'if ctm_x#false and stack_validate_listofvars(ctm_x)#[] then tex1(stack_validate_listofvars(ctm_x)) else ""'
              : 'if ctm_lines=[] and stack_validate_listofvars(ctm_s)#[] then tex1(stack_validate_listofvars(ctm_s)) else ""'],
            ['feedback','simplode(ctm_lines," ")']]));
        rows.push([input.name, block(['ctm_s','ctm_t','ctm_r','ctm_lines:[]','ctm_stream','ctm_line','ctm_previous:false','ctm_x:false','ctm_xd','ctm_d',
          '%ERR:["stack_map"]','%NOTES:["stack_map"]','%FEEDBACK:["stack_map"]'], [
          // The teacher's answer is evaluated as the question evaluates its values (with the simplification of the question);
          // the answer is then checked against it with simp:false.
          'ctm_t:' + (variant.choices?.[input.name]
            // The type of a choice is the type of its first correct value (STACK takes the teacher's value of the input, not the list of options).
            ? choiceTeacherExpression(input, variant.choices[input.name], choiceVariable(question, input))
            : block(['simp:' + bool(question.simplify)], [question.native.compiled.inputTeachers?.[input.name]??input.teacher])), 'simp:false',
          'ctm_r:ctm_classified_errcatch(' + block([],checks) + ')',
          'if ctm_r[1]="ok" then ctm_r[2] else ' + map([['valid','false'],['latex','""'],
            ['feedback',(learner ? '' : 'if ctm_r[1]="internal" then "Internal native validation fault" else ') + '"Native STACK could not evaluate this expression"'],
            ['internal','is(ctm_r[1]="internal")']])])]);
      }
      if (rows.length) {
        const evaluated = await this.evaluateProgram(this.program(question, variant, [map(rows)]));
        for (const [key, value] of Object.entries(evaluated)) {
          if (value.internal && !learner) throw fault('Internal native validation fault', 'runtime');
          delete value.internal;      // a marker for this check; a learner's response does not carry it
          const kind = question.inputs.find(i => i.name === key);
          if (kind?.type === 'matrix') {
            // XML and authored tests submit expressions directly, without going through the grid editor.
            const error = value.valid && matrixSizeError(matrixBounds(kind, variant.teachers[key].shape), value.shape);
            delete value.shape;
            if (error) Object.assign(value, {valid:false, latex:'', lvars:'', feedback:error});
          }
          if (kind?.type === 'equiv') {
            const options = kind.inputoptions || {};
            const verdict = equivLib().decode(admitted[key].equiv, value, {options:{hideequiv:phpTruthy(options.hideequiv), hidedomain:phpTruthy(options.hidedomain), firstline:phpTruthy(options.firstline)},
              language:question.native.compiled.language, tidy, compiled:question.native.compiled, warnings});
            inputs[key] = {valid:verdict.valid, latex:verdict.display, feedback:[...verdict.messages, ...verdict.lines.map(line => line.message).filter(Boolean)].join(' '), equiv:verdict};
            continue;
          }
          value.latex = tidy(value.latex, question.native.compiled);
          // STACK's validators send their messages as stack_trans protocol text; show the English message
          // (a key without a text is shown as it is and reported).
          value.feedback = String(value.feedback || '').replace(/stack_trans\('[A-Za-z0-9_]+'(?:\s*,\s*!quot!.*?!quot!)*\);\s*!NEWLINE!/gs, call => {
            if (!root.NativeFeedback) return call;
            const description = root.NativeFeedback.describe(call, question.native.compiled.language);
            if (!description.translated) (warnings.push('Untranslated STACK feedback (' + description.reason + '): ' + call));
            return description.translated ? description.text : description.html.replace(/<[^>]*>/g, '');
          }).trim();
          value.lvars = tidy(value.lvars || '', question.native.compiled);
          const spec = question.inputs.find(i => i.name === key);
          if (spec?.type === 'units' && admitted[key]) {
            // inputbase::validation_display: the accuracy options come first, and the messages of the library (stack_validate_units) after them.
            const extra = numericalMessages(spec.inputoptions || {}, admitted[key], value, value.valid === true);
            const notice = admitted[key].notice ? [admitted[key].notice] : [];
            if (extra.length) Object.assign(value, {valid:false, feedback:[...extra, ...notice, value.feedback].filter(Boolean).join(' ')});
            else if (notice.length) value.feedback = [...notice, value.feedback].filter(Boolean).join(' ');
          }
          if (spec?.type === 'numerical' && admitted[key]) {
            // The accuracy options (inputbase::validation_display): the checks that follow the "novars" check, which do not stop at it. When Maxima says that the
            // input expects a number the answer is no number and the options have nothing to check; the message of the filter 210 (`x10`) still goes with it.
            const extra = value.feedback === 'This input expects a number.' ? [] : numericalMessages(spec.inputoptions || {}, admitted[key], value, value.valid === true);
            const notice = admitted[key].notice ? [admitted[key].notice] : [];
            if (extra.length) Object.assign(value, {valid:false, latex:'', feedback:[...notice, value.feedback, ...extra].filter(Boolean).join(' ')});
            else if (notice.length) value.feedback = [...notice, value.feedback].filter(Boolean).join(' ');
          }
          inputs[key] = value;
        }
      }
      const valid = question.inputs.every(i => inputs[i.name]?.valid === true);
      for (const input of question.inputs) inputs[input.name].status = inputs[input.name].blank ? 'blank' : inputs[input.name].valid ? 'valid' : 'invalid';
      return {status:valid ? 'valid' : 'invalid', inputs, ...(warnings.length?{warnings}:{}), feedback:valid ? 'Review the parsed answers' : 'Correct invalid answers before grading'};
    }
    // Grading follows stack_question: each response tree is evaluated only when every input it reads
    // has the status SCORE (has_necessary_prt_inputs). An input is blank, invalid, valid (a mustverify
    // input whose current text was not validated before: STACK validates it first) or scored.
    // options.verified is the names of the inputs whose current text was validated (or true for all),
    // options.acceptValid accepts valid inputs as scored (question tests, acceptvalid in STACK).
    async grade(question, variant, answers, options = {}) {
      const learner = !options.acceptValid && !options.teacher;
      const validation = await this.validate(question, variant, answers, options);
      const {admitted} = this.admit(question, variant, answers, options);
      const c = question.native.compiled;
      const verified = options.verified === true ? true : new Set(options.verified || []);
      const state = {};
      for (const input of question.inputs) {
        const detail = validation.inputs[input.name];
        state[input.name] = detail.blank ? 'blank' : !detail.valid || input.type === 'notes' ? 'invalid'
          : input.mustverify && !options.acceptValid && verified !== true && !verified.has(input.name) && !admitted[input.name]?.emptyAnswer ? 'valid' : 'score';
        detail.state = state[input.name];
      }
      const readable = p => Object.keys(c.prts[p.name].required || {}).every(n => state[n] === 'score');
      const evaluating = question.prts.filter(readable), unattempted = question.prts.filter(p => !readable(p)).map(p => p.name);
      const everything = question.inputs.every(i => state[i.name] === 'score');
      const checkerRuns = !!question.checker && everything;
      if (!evaluating.length && !checkerRuns) {
        // A displayed note does not prevent a second submission of a separate mustverify answer.
        const invalid = question.inputs.some(i => state[i.name] === 'invalid' && !validation.inputs[i.name].valid);
        const verify = !invalid && question.inputs.some(i => state[i.name] === 'valid');
        const message = invalid ? 'Check your answers before grading' : verify ? 'Check your answers, then submit again' : 'Enter an answer';
        return {status:'invalid',score:0,inputs:validation.inputs,prts:{},unattempted,verify,feedback:message};
      }
      const scored = Object.entries(admitted).filter(([k]) => state[k] === 'score');
      const evaluated = Object.fromEntries(evaluating.map(p => [p.name, c.prts[p.name]]));
      const expressions = ['simp:false', ...scored.map(([k,v]) => name(k) + ':' + (v.expression ? v.source : evaluate(v.source))),
        '_INPUT_STRING:' + map(scored.map(([k,v]) => [k,quote(v.raw)])),
        map(Object.entries(evaluated).map(([k,p]) => [k,p.sig]))];
      let results;
      const invalid=(result,key)=>{
        for(const detail of Object.values(validation.inputs))delete detail.assessment;
        if(key)Object.assign(validation.inputs[key],{valid:false,feedback:result.feedback||'Invalid answer'});
        const prts=key?{}:{checker:{score:0,penalty:0,feedback:escape(result.feedback||'Invalid answer'),notes:[],answerNotes:[],note:'',path:[]}};
        return {status:'invalid',score:0,inputs:validation.inputs,prts,feedback:result.feedback||'Invalid answer'};
      };
      if(Object.values(evaluated).some(p=>p.continuations)){
        results={};
        const setup=expressions.slice(0,-1);
        for(const [name,p] of Object.entries(evaluated)){
          let raw=await this.evaluateProgram(this.program(question,variant,[...setup,p.sig]));
          let calls=0;
          while(Array.isArray(raw)&&raw[0]==='CTM_PYTHON'){
            const descriptor=p.continuations?.[raw[1]];
            if(!descriptor||typeof raw[2]!=='string'||typeof raw[3]!=='string'||++calls>Object.keys(p.continuations).length)throw fault('Malformed PythonChecker continuation','runtime');
            const response=await this.python(question,variant,admitted,{sans:descriptor.sans,tans:raw[3],options:descriptor.options});
            const node=question.prts.find(tree=>tree.name===name).nodes.find(n=>n.name===raw[1]);
            if(!response.valid)return invalid(node.quiet?{...response,feedback:'Invalid answer'}:response,descriptor.sans);
            if(!node.quiet)for(const [key,value] of Object.entries(response.assessment||{}))validation.inputs[key].assessment=value;
            const feedback=node.quiet?'':response.feedback||'';
            const call=p.function+'('+[...p.callArguments,quote(raw[2]),'['+bool(response.status==='correct')+','+quote(feedback)+']'].join(',')+')';
            raw=await this.evaluateProgram(this.program(question,variant,[...setup,call]));
          }
          results[name]=raw;
        }
      }else results = await this.evaluateProgram(this.program(question, variant, expressions));
      const prts = {}, report = [...(validation.warnings || [])];
      for (const prt of evaluating) {
        const raw = results[prt.name];
        if(Array.isArray(raw)&&raw[0]==='CTM_PRT_ERROR'){
          if(!learner)throw fault('Native response tree failed: '+raw[2]+' of tree '+prt.name,raw[1]==='internal'?'runtime':'author');
          // A learner's answer that the tree cannot evaluate (the tree passed the author's own answers when the question was built): no mark, and the error is shown.
          prts[prt.name]={score:0,penalty:0,feedback:escape(CAS_ERROR),feedback_places:[],notes:[],answerNotes:['ctm-cas-error'],note:'',path:[]};
          continue;
        }
        if (!Array.isArray(raw) || raw.length !== 5 || typeof raw[1] !== 'number') throw fault('Native PRT did not return its result: ' + prt.name);
        // prt.evaluatable.class.php:158-164: a penalty that is not a number is an error of the tree (prtruntimepenalty).
        if (typeof raw[2] !== 'number') throw fault('The penalty of the response tree is not a number: ' + prt.name, 'author');
        // stack_prt_evaluatable::unpack reads the score and the penalty as continued fractions of accuracy 4.
        const [path, , , feedback, notes] = raw, fraction = fixToContinuedFraction(raw[1], 4), penalty = fixToContinuedFraction(raw[2], 4);
        const answerNotes=path.flatMap((test,index)=>[test[2],notes[index]].filter(n=>typeof n==='string'&&n.trim()).map(n=>n.trim()));
        // Feedback style of the tree: 0 formative and 1 standard show the feedback of the visited nodes (the standard
        // statement of the question is not rendered by this engine), 2 compact puts a symbol of the score before it and 3 is
        // the symbol alone.
        const style = feedbackStyle(question, prt);
        // The boards in the feedback travel as places beside it, as the places of the question text do (the page makes a board from them and from nothing else).
        let feedbackPlaces = [], shown = casttext(feedback,c,undefined,report,feedbackPlaces);
        if (style === 2 || style === 3) {
          const symbol = scoreSymbol(fraction);
          if (style === 2) feedbackPlaces = feedbackPlaces.map(place => ({...place, start: place.start + symbol.length, end: place.end + symbol.length}));
          else feedbackPlaces = [];
          shown = symbol + (style === 2 ? shown : '');
        }
        prts[prt.name] = {score:fraction, penalty:fraction === 1 ? 0 : penalty,
          feedback:shown, feedback_places:feedbackPlaces.filter(place => place.kind === 'board'), notes, answerNotes, note:notes.join(' | '), path};
      }
      if(checkerRuns){
        const result=await this.python(question,variant,admitted);
        if(!result.valid)return invalid(result);
        for(const [key,value] of Object.entries(result.assessment||{}))validation.inputs[key].assessment=value;
        prts.checker={score:result.score,penalty:0,feedback:escape(result.feedback||''),notes:[],answerNotes:[],note:'',path:[],show_score:result.show_score};
      }
      const weighted=scoringPrts(question);
      if(question.checker)weighted.push({name:'checker',value:question.checker_value||1});
      const total=weighted.reduce((sum,p)=>sum+p.value,0);
      // STACK questiontype.php rejects a total below 0.0000001 unless every tree is formative.
      if(!Number.isFinite(total))throw fault('The total marks available for the question must be finite.');
      if(!question.checker&&weighted.length&&total<1e-7)throw fault('The scored response trees must be worth at least 0.0000001 marks in total.');
      let score=0;
      // Six equal full-mark PRTs otherwise sum to 0.9999999999999999 in
      // JavaScript, making the common card display "partial, 100%". Preserve
      // exact full-mark semantics independently of weighted float arithmetic.
      if(total>0){
        const full=weighted.every(p=>p.value===0||prts[p.name]?.score===1);
        for(const p of weighted)score+=(prts[p.name]?.score??0)*p.value/total;
        score=full?1:Math.min(1-Number.EPSILON,Math.max(0,score));
      }
      // PHP gives zero marks when only formative trees ran. Keep that total for question tests,
      // but there is no verdict to show or save until a scored tree or the checker has run.
      const feedbackOnly=!weighted.some(p=>own(prts,p.name));
      // A hint can run on the first Check while a scored tree still needs verification.
      // Prompt for another Check only if it can actually unlock a mark.
      const verify=feedbackOnly&&weighted.some(p=>{
        const required=question.checker&&p.name==='checker'?question.inputs.map(i=>i.name):Object.keys(c.prts[p.name].required||{});
        return required.some(n=>state[n]==='valid')&&required.every(n=>state[n]==='score'||state[n]==='valid');
      });
      return {status:'graded',score,...(feedbackOnly?{feedbackOnly:true,verify}:{}),inputs:validation.inputs,prts,...(report.length?{warnings:[...new Set(report)]}:{}),unattempted:question.checker&&!checkerRuns?[...unattempted,'checker']:unattempted,
        feedback:Object.values(prts).map(p => p.feedback).filter(Boolean).join(' ')};
    }
    async python(question,variant,admitted,node){
      const complexno=questionOptions(question).complexno;
      if(typeof this.checker!=='function')throw fault('Python checker runtime is missing','runtime');
      const request={checker:question.checker||'',questionName:question.name,backend:'maxima',
        inputs:Object.fromEntries(question.inputs.filter(i=>admitted[i.name]).map(i=>[i.name,{type:i.type,raw:admitted[i.name].raw,canonical:admitted[i.name].canonical}])),
        variables:Object.fromEntries(Object.entries(variant.env).map(([k,v])=>[k,written(v,undefined,complexno)])),
        teacher:Object.fromEntries(Object.entries(variant.teachers).map(([k,v])=>[k,written(v.source,undefined,complexno)])),
        assumptions:{positive:!!question.assumepositive,real:!!question.assumereal},
        variant:{n:variant.n??null,id:variant.id||'seed='+variant.seed,hash:variant.hash}};
      if(node)request.node={...node,tans:written(node.tans,undefined,complexno)};
      const result=await this.checker(request);
      if(!result||typeof result.valid!=='boolean'||result.valid&&(!Number.isFinite(result.score)||result.score<0||result.score>1))throw fault('Malformed Python checker result','runtime');
      return result;
    }
    async tests(question, variant) {
      const results = [];let authored;
      for (const [index,test] of question.qtests.entries()) {
        // A question test accepts valid inputs as scored (acceptvalid) and compares as
        // stack_question_test_result does: scores and penalties as continued fractions rounded to three places.
        const actual = await this.grade(question,variant,variant.testInputs[index],{acceptValid:true});
        const checks = Object.entries(test.expected).map(([key,wanted]) => {
          const p = actual.prts[key];
          const outcome = prtOutcome(key,wanted,p?{score:p.score,penalty:p.penalty,answerNotes:p.answerNotes}:null,question.penalty??0.1);
          return {prt:key,passed:outcome.passed,reasons:outcome.reasons};
        });
        // STACK (questiontest.php process_results): a test whose inputs are all empty and whose expected
        // answer notes are all NULL does not pass.
        const empty = emptyTestCase(variant.testInputs[index],question.inputs,test.expected,variant.testInputsGiven?.[index]);
        results.push({testcase:test.testcase,seed:variant.seed,passed:checks.every(c => c.passed) && !empty,checks,actual,...(empty?{empty:true}:{})});
      }
      if(question.authored_tests){
        const outcomes=[];
        const scored=scoringPrts(question);
        const verdict=score=>score>=1-1e-9?'correct':score<=1e-9?'wrong':'partial';
        const candidate={id:variant.id,hash:variant.hash};
        for(const [index,answers] of variant.authoredInputs.entries()){
          const grade=await this.grade(question,variant,answers,{acceptValid:true}),fields={};
          for(const input of question.inputs){
            if(!grade.inputs[input.name]?.valid){fields[input.name]={status:'invalid'};continue;}
            const direct=scored.filter(p=>p.nodes.every(n=>n.student===input.name));
            const weight=direct.reduce((s,p)=>s+p.value,0);
            if(weight&&grade.status==='graded'){
              const score=direct.reduce((s,p)=>s+p.value*(grade.prts[p.name]?.score??0),0)/weight;
              fields[input.name]={score,status:verdict(score)};
            }
          }
          outcomes.push({name:question.authored_tests[index].name,declaration:question.authored_tests[index],candidate,status:grade.status==='graded'?verdict(grade.score):grade.status,score:grade.score,
            fields,'answer-note':Object.values(grade.prts).map(p=>p.note).filter(Boolean).join(' | ')});
        }
        if(typeof this.checker!=='function')throw fault('Authored test expectation checker is missing','runtime');
        const verified=await this.checker({operation:'test-results',backend:'maxima',questionName:question.name,
          candidate,tests:question.authored_tests,fields:question.inputs.map(i=>i.name),results:outcomes});
        if(JSON.stringify(verified?.candidate)!==JSON.stringify(candidate)||verified?.passed!==true||!Array.isArray(verified.results)||verified.results.length!==outcomes.length)throw fault('Malformed native authored-test verification','runtime');
        if(verified.results.some((row,index)=>row.name!==question.authored_tests[index].name||JSON.stringify(row.declaration)!==JSON.stringify(question.authored_tests[index])||JSON.stringify(row.candidate)!==JSON.stringify(candidate)))throw fault('Stale native authored-test verification','runtime');
        authored=verified;
        for(const row of verified.results)results.push({...row,testcase:'authored: '+row.name,seed:variant.seed});
      }
      return {passed:results.every(r => r.passed),results,...(authored?{authored}:{})};
    }
  }
  const api = {sanitise,studentString,RUNTIME_SHORT_NAMES,UNVETTED_SHORT_CALLS,Engine,scoringPrts,inputText,isText,numericalMessages,decimalDigits,integerAnswer,teacherChoice,choiceModel,choiceLabels,choiceAnswer,listToArray,learnerSource,base10Arguments,questionUnits,matrixCells,casttext,quote,testAnswerNote,answerNoteMatches,prtOutcome,emptyTestCase,fixToContinuedFraction,phpRound,written,questionOptions,boardHTML,maximaString,tidy,optionCommands,OPTION_DEFAULTS};
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.CTMMaximaQuestions = api;
})(globalThis);
