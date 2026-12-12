// SPDX-License-Identifier: AGPL-3.0-or-later AND GPL-3.0-or-later
// The equivalence reasoning input of STACK (stack_equiv_input) for the native engine: the learner's lines are admitted by the shared admission
// (ctm-checkers, admitEquiv), written as one Maxima list from the admitted trees only, checked line by line and as an argument by STACK's own
// Maxima library (stack_validate_typeless, stack_eval_equiv_arg, stack_eval_arg_validationp, ATEquiv, ATEquivFirst), and the verdict is decoded
// into data for the page's input widget (ctm-libs' ui/ctm-equiv-input.js). No learner text ever becomes part of a program except through
// learnerSource (the admitted tree) and studentString (a comment, a string literal). Shared by the question engine (ctm-stack cards) and by the
// equivalence worker (math-exercise cells).
(function (root) {
  'use strict';
  const Q = () => root.CTMMaximaQuestions || require('./question-engine.js');
  const FILE = '"/ctm/tmp/native-equiv.txt"';
  const CAS_ERROR = 'Native STACK could not evaluate this expression';
  // stack_string('equivfirstline') and stack_string('equivmixedreasoning') of the pinned STACK (lang/en/qtype_stack.php).
  const FIRST_LINE = 'You have used the wrong first line in your argument!';
  const MIXED = 'When reasoning by equivalence either (i) rewrite expressions, or (ii) rewrite equations step by step.  You appear to mix both, which is invalid.';
  const LAST_LINE = 'The last line of your argument is not the last line of the expected answer, up to the order of terms and factors.';
  const bool = x => x ? 'true' : 'false';
  const phpTruthy = value => value === true || (typeof value === 'string' && value !== '' && value !== '0' && value !== 'false') || (typeof value === 'number' && value !== 0);
  const map = pairs => '["stack_map"' + pairs.map(([k, v]) => ',[' + Q().quote(k) + ',' + v + ']').join('') + ']';
  const block = (locals, values) => 'block([' + [...new Set(locals)].join(',') + '],' + values.filter(Boolean).join(',') + ')';
  // The TeX of a verdict comes from the CAS and goes to the page's typesetter. It is shown only when it is inside the bounded display vocabulary
  // of feedback.js (safeMath: no macro definitions, packages, URLs, HTML helpers, no `$` or display delimiters of its own), whatever the CAS wrote.
  const feedbackLib = () => root.NativeFeedback || (typeof require === 'function' ? (require('./feedback.js'), root.NativeFeedback) : null);
  const BAD_TEX = /\\(?:[(\[\])])|\$/;
  const safeTeX = text => {
    const lib = feedbackLib();
    return typeof text === 'string' && text.length <= 20000 && !BAD_TEX.test(text) && !!lib && typeof lib.safeMath === 'function' && lib.safeMath(text);
  };
  const escape = text => String(text).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  // The feedback of the answer tests Equiv and EquivFirst is the argument as TeX: `\[\begin{array}{lll} ... \end{array}\]` (stack/maxima/atequiv.mac). It is shown
  // as display math, its markers (!OR!, ...) replaced; text that is not that, or that leaves the vocabulary, is not taken for it (null).
  function argumentFeedback(raw, tidy, compiled) {
    const found = /^\s*\\\[(\\begin\{array\}\{[lrc]+\}[\s\S]*\\end\{array\})\\\]\s*$/.exec(String(raw));
    if (!found || raw.length > 40000) return null;
    const tex = tidy(found[1], compiled);
    return safeTeX(tex) ? {html: '<span class="stack-native-feedback stack-equiv-argument">\\[' + escape(tex) + '\\]</span>', text: '\\[' + tex + '\\]'} : null;
  }

  // One line of the learner's answer as Maxima text, from the admitted tree.
  function lineSource(line, options) {
    const q = Q(), visit = n => [n, ...n.children.flatMap(visit)];
    const source = tree => {
      if (options.forbidfloat && visit(tree).some(n => n.kind === 'number' && /[.eE]/.test(n.value))) { const e = new Error('Floats are not allowed'); e.kind = 'learner'; throw e; }
      return q.learnerSource(tree);
    };
    if (line.kind === 'comment') return q.studentString(line.raw.slice(1, -1));
    if (line.kind === 'prefixEquals') return 'stackeq(' + source(line.tree) + ')';
    if (line.kind === 'let') {
      if (line.tree.kind !== 'equation' || line.tree.children.length !== 2) { const e = new Error('Malformed let line'); e.kind = 'runtime'; throw e; }
      return 'stacklet(' + source(line.tree.children[0]) + ',' + source(line.tree.children[1]) + ')';
    }
    return source(line.tree);
  }

  // The answer of an equivalence reasoning input. `options`: {insertstars, questionVariables, authorNames, forbiddenWords, allowedWords, comments, forbidfloat}.
  // Returns {status: 'blank'}, {status: 'invalid', feedback, lines} or {status: 'admitted', lines, source, raw, canonical}; a line is
  // {index, raw, kind, status, feedback, canonical, source}.
  function admit(admission, text, options = {}) {
    if (typeof admission?.admitEquiv !== 'function') { const e = new Error('The shared admission has no equivalence reasoning lines'); e.kind = 'runtime'; throw e; }
    const result = admission.admitEquiv(String(text ?? ''), {insertstars: options.insertstars || 0, questionVariables: options.questionVariables || [],
      authorNames: options.authorNames || [], forbiddenWords: options.forbiddenWords || [], allowedWords: options.allowedWords || [], comments: options.comments === true});
    if (result.status === 'blank') return {status: 'blank', lines: [], feedback: ''};
    const lines = result.lines.map(line => {
      const out = {index: line.index, raw: line.raw, kind: line.kind, status: line.status, feedback: line.feedback || '', canonical: line.canonical};
      if (line.status !== 'admitted') return out;
      try { out.source = lineSource(line, options); } catch (error) {
        if (error.kind !== 'learner') throw error;
        out.status = 'invalid'; out.feedback = error.message;
      }
      return out;
    });
    const bad = lines.filter(line => line.status !== 'admitted');
    if (bad.length || result.lines.length === 0) return {status: 'invalid', lines, feedback: result.status === 'invalid' && !result.lines.length ? result.feedback : [...new Set(bad.map(line => line.feedback))].join(' ')};
    return {status: 'admitted', lines, source: '[' + lines.map(line => line.source).join(',') + ']', raw: lines.map(line => line.raw).join('\n'),
      canonical: '[' + lines.map(line => line.canonical).join(',') + ']'};
  }

  const readInto = target => ['ctm_stream:openr(' + FILE + ')', 'ctm_line:readline(ctm_stream)',
    'while not is(ctm_line=false) do (if slength(ctm_line)>0 then ' + target + ':endcons(ctm_line,' + target + '),ctm_line:readline(ctm_stream))', 'close(ctm_stream)'];

  // The Maxima program that checks an admitted answer: every line with stack_validate_typeless (as an equivalence line), the list as a whole, and,
  // when everything is free of messages, the displayed argument (stack_eval_equiv_arg: the equivalence signs and the natural domains) and the
  // check of the kind of reasoning (stack_eval_arg_validationp). `evaluate`: how the engine writes learner source for Maxima (eval_string(...)).
  // Options: teacher (Maxima text of the teacher's list, or nothing), lowestterms, checkvars, hideequiv, hidedomain, firstline, assumepos,
  // assumereal, calculus. Returns the text of a Maxima expression whose value is a stack_map.
  function validationProgram(admitted, options = {}) {
    const q = Q(), source = 'eval_string(' + q.quote(admitted.source) + ')';
    const lowest = bool(options.lowestterms), checkvars = Number.isInteger(options.checkvars) ? options.checkvars : 0;
    const validate = flag => 'ctm_x:errcatch(with_stdout(' + FILE + ',stack_validate_typeless([' + (flag ? 'ctm_e' : 'ctm_s') + '],' + lowest + ',ctm_t,' + checkvars + ',' + bool(flag) + ')))';
    const statements = [
      'ctm_s:' + source, 'ctm_all:[]',
      'for ctm_e in ctm_s do (ctm_ls:[],' + validate(true) + ',' + readInto('ctm_ls').join(',')
        + ',if ctm_x=[] then ctm_ls:endcons(' + q.quote(CAS_ERROR) + ',ctm_ls),ctm_tx:errcatch(tex1(ctm_e)),'
        + 'ctm_all:endcons([simplode(ctm_ls," "),if ctm_tx=[] then "" else ctm_tx[1]],ctm_all))',
      'ctm_ls:[]', validate(false), ...readInto('ctm_ls'), 'if ctm_x=[] then ctm_ls:endcons(' + q.quote(CAS_ERROR) + ',ctm_ls)', 'ctm_whole:simplode(ctm_ls," ")',
      'ctm_ok:is(slength(ctm_whole)=0)',
      'for ctm_w in ctm_all do (if slength(first(ctm_w))>0 or slength(second(ctm_w))=0 then ctm_ok:false)',
      'ctm_rows:[]', 'ctm_disp:""', 'ctm_res:"unknown"', 'ctm_arg:"unknown"', 'ctm_first:"unknown"', 'ctm_note:""',
      'if ctm_ok then (ctm_A:errcatch(stack_eval_equiv_arg(ctm_s,' + bool(!options.hideequiv) + ',' + bool(!options.hidedomain) + ',false,false)),'
        + 'if ctm_A#[] then (ctm_A:ctm_A[1],ctm_res:string(first(ctm_A)),ctm_note:sconcat(third(ctm_A)),'
        + 'ctm_x:errcatch(map(lambda([ctm_w],map(tex1,args(ctm_w))),args(second(ctm_A)))),if ctm_x#[] then ctm_rows:ctm_x[1],'
        + 'ctm_x:errcatch(tex1(second(ctm_A))),if ctm_x#[] then ctm_disp:ctm_x[1]),'
        + 'ctm_x:errcatch(stack_eval_arg_validationp(ctm_s)),if ctm_x#[] then ctm_arg:string(ctm_x[1]))',
    ];
    if (options.firstline) statements.push('if ctm_ok and listp(ctm_t) and length(ctm_t)>0 then (ctm_x:errcatch(second(ATEqualComAss(ctm_s[1],ctm_t[1]))),if ctm_x#[] then ctm_first:string(ctm_x[1]))');
    statements.push(map([['ok', 'ctm_ok'], ['lines', 'ctm_all'], ['whole', 'ctm_whole'], ['rows', 'ctm_rows'], ['display', 'ctm_disp'], ['argument', 'ctm_res'],
      ['reasoning', 'ctm_arg'], ['firstline', 'ctm_first'], ['note', 'ctm_note']]));
    return block(['ctm_s', 'ctm_t', 'ctm_r', 'ctm_all', 'ctm_w', 'ctm_e', 'ctm_x', 'ctm_tx', 'ctm_ls', 'ctm_whole', 'ctm_ok', 'ctm_A', 'ctm_rows', 'ctm_disp',
      'ctm_res', 'ctm_arg', 'ctm_first', 'ctm_note', 'ctm_stream', 'ctm_line', 'assume_pos', 'assume_real', 'stack_calculus',
      '%ERR:["stack_map"]', '%NOTES:["stack_map"]', '%FEEDBACK:["stack_map"]'], [
      // The teacher's answer is evaluated as the question evaluates it; the options of the input apply to the answer's checks only.
      'ctm_t:' + (options.teacher || '[]'), 'assume_pos:' + bool(options.assumepos), 'assume_real:' + bool(options.assumereal), 'stack_calculus:' + bool(options.calculus), 'simp:false',
      'ctm_r:ctm_classified_errcatch(' + block([], statements) + ')',
      'if ctm_r[1]="ok" then ctm_r[2] else ' + map([['ok', 'false'], ['lines', '[]'], ['whole', q.quote(CAS_ERROR)], ['rows', '[]'], ['display', '""'], ['argument', '"unknown"'],
        ['reasoning', '"unknown"'], ['firstline', '"unknown"'], ['note', '""'], ['internal', 'is(ctm_r[1]="internal")']])]);
  }

  // The check of the last line (`final`): 'form' (the default) the last line of the answer is the last line of the model answer up to commutativity and
  // associativity (STACK's ATEqualComAss), so that an argument that stops anywhere but at the model answer's form (the first line written again, one
  // rewrite that solves nothing) is not an answer; 'equiv' the two last lines are equivalent (a line that is equivalent to the model answer's last line
  // is enough, which the first line of every correct argument is, so a cell that asks for this alone takes the restated first line); 'none' no check.
  // `false` is 'none' and `true` is 'form'; a value that is none of these is 'form' (the strict one).
  function finalOf(value) { return value === 'equiv' || value === 'none' || value === 'form' ? value : value === false ? 'none' : 'form'; }

  // The grade of an answer: STACK's own test ATEquiv (or ATEquivFirst, which also checks the first line), as the node of a response tree calls it,
  // (with `ignoreComments`: of the lines that are not comments) and, unless `final` is 'none', the last line against the last line of the teacher's argument
  // (see finalOf). Returns the text of a Maxima expression whose value is a stack_map.
  function gradeProgram(admitted, options = {}) {
    const q = Q(), name = options.firstline ? 'ATEquivFirst' : 'ATEquiv', final = finalOf(options.final);
    const opts = '[' + [options.assumepos && 'assumepos', options.assumereal && 'assumereal', options.calculus && 'calculus'].filter(Boolean).join(',') + ']';
    // The last line that is an expression (a comment is a string), without the mark that it was written as `= expression`.
    const strip = 'lambda([ctm_w],if safe_op(ctm_w)="stackeq" then first(args(ctm_w)) else ctm_w)';
    const lines = list => 'sublist(' + list + ',lambda([ctm_w],not stringp(ctm_w)))';
    return block(['ctm_s', 'ctm_t', 'ctm_r', 'ctm_at', 'ctm_fin', 'ctm_c', 'assume_pos', 'assume_real', 'stack_calculus', '%ERR:["stack_map"]', '%NOTES:["stack_map"]', '%FEEDBACK:["stack_map"]'], [
      'ctm_t:' + (options.teacher || '[]'), 'assume_pos:' + bool(options.assumepos), 'assume_real:' + bool(options.assumereal), 'stack_calculus:' + bool(options.calculus), 'ctm_s:eval_string(' + q.quote(admitted.source) + ')', 'simp:false',
      // STACK's tests treat an argument with comments as not true (a comment breaks the chain); `ignoreComments` grades the lines that are not comments.
      ...(options.ignoreComments ? ['ctm_s:' + lines('ctm_s'), 'ctm_t:' + lines('ctm_t')] : []),
      'ctm_r:ctm_classified_errcatch(block([],ctm_at:' + name + '(ctm_s,ctm_t,' + opts + '),ctm_fin:true,'
        + (final === 'none' ? '' : 'if ctm_at[1] and ctm_at[2]=true and listp(ctm_t) and length(ctm_t)>0 then (ctm_c:errcatch(' + (final === 'equiv'
          ? 'stack_eval_equiv_arg([' + strip + '(last(' + lines('ctm_s') + ')),' + strip + '(last(' + lines('ctm_t') + '))],true,true,false,false)'
          : 'ATEqualComAss(' + strip + '(last(' + lines('ctm_s') + ')),' + strip + '(last(' + lines('ctm_t') + ')))') + '),'
          + 'ctm_fin:if ctm_c=[] then false else is(' + (final === 'equiv' ? 'first' : 'second') + '(ctm_c[1])=true)),')
        + map([['valid', 'is(ctm_at[1]=true)'], ['result', 'string(ctm_at[2])'], ['note', 'sconcat(ctm_at[3])'], ['feedback', 'sconcat(ctm_at[4])'], ['final', 'string(ctm_fin)']]) + '))',
      'if ctm_r[1]="ok" then ctm_r[2] else ' + map([['valid', 'false'], ['result', '"false"'], ['note', '""'], ['feedback', '""'], ['final', '"false"'], ['internal', 'is(ctm_r[1]="internal")']])]);
  }

  // STACK's validators send their messages as stack_trans protocol text; show the English message. `language` is the pinned catalogue
  // ({schema, stackRevision, language: 'en', messages}). A key without a text is shown as it is and reported through `report`.
  function translate(text, language, report) {
    return String(text || '').replace(/stack_trans\('[A-Za-z0-9_]+'(?:\s*,\s*!quot!.*?!quot!)*\);\s*!NEWLINE!/gs, call => {
      if (!root.NativeFeedback || !language) return call;
      const description = root.NativeFeedback.describe(call, language);
      if (!description.translated && report) report.push('Untranslated STACK feedback (' + description.reason + '): ' + call);
      return description.translated ? description.text : description.html.replace(/<[^>]*>/g, '');
    }).trim();
  }

  // The verdict of validationProgram for the widget: {valid, state, lines: [{state, tex, symbol, domain, message}], messages, display, rows, ...}.
  // `admitted`: the result of admit (status 'admitted'), `value`: what the program returned, `context`: {options, language, tidy}.
  function decode(admitted, value, context = {}) {
    const options = context.options || {}, tidy = context.tidy || (text => text), report = context.warnings;
    const text = raw => translate(raw, context.language, report);
    const tex = raw => { const out = tidy(String(raw ?? ''), context.compiled); return safeTeX(out) ? out : ''; };
    const lines = admitted.lines.map((line, at) => {
      const row = Array.isArray(value.lines) ? value.lines[at] : null;
      const message = row ? text(row[0]) : '';
      return {state: message ? 'invalid' : line.kind === 'comment' ? 'comment' : 'valid', tex: row ? tex(row[1]) : '', message};
    });
    const rows = Array.isArray(value.rows) ? value.rows : [];
    // The rows of the argument: [sign, line, domain], or [line, domain] when the signs are hidden. Each cell is TeX of the CAS.
    if (value.ok === true && rows.length === lines.length) rows.forEach((row, at) => {
      const cells = row.map(tex), shown = options.hideequiv ? [null, ...cells] : cells;
      if (shown[0] !== null && shown[0].trim()) lines[at].symbol = shown[0];
      if (shown[1]) lines[at].tex = shown[1];
      if (shown[2] && shown[2].trim() && !options.hidedomain) lines[at].domain = shown[2];
    });
    const messages = [];
    if (value.whole) messages.push(text(value.whole));
    let valid = value.ok === true && !messages.length;
    let wrongFirst = false, mixed = false;
    if (options.firstline && value.firstline === 'false') { valid = false; wrongFirst = true; if (lines[0]) { lines[0].state = 'invalid'; lines[0].message = FIRST_LINE; } }
    if (value.reasoning === 'false') { valid = false; mixed = true; messages.push(MIXED); }
    if (lines.some(line => line.state === 'invalid')) valid = false;
    return {valid, state: valid ? 'valid' : 'invalid', lines, messages, display: value.ok === true ? tex(value.display) : '', argument: value.argument === 'true' ? true : value.argument === 'false' ? false : null,
      firstLineOk: options.firstline ? !wrongFirst : null, mixed, note: String(value.note || '')};
  }

  // The verdict of a response that did not get as far as Maxima: the lines with the messages of the admission. A message echoes the learner's words,
  // so a line whose text holds a backslash or a dollar sign (TeX of the learner's own) is shown as plain text, never typeset (`plain` of the line,
  // `plainMessages` of the answer, which the widget of ctm-libs reads).
  const TEXISH = /[\\$]/;
  function refused(admitted) {
    const lines = admitted.lines.map(line => {
      const bad = line.status !== 'admitted', out = {state: bad ? 'invalid' : (line.kind === 'comment' ? 'comment' : 'valid'), tex: '', message: bad ? line.feedback : ''};
      if (bad && TEXISH.test(String(line.raw))) out.plain = true;
      return out;
    });
    return {valid: false, state: 'invalid', lines, messages: lines.every(line => !line.message) && admitted.feedback ? [admitted.feedback] : [], display: '', argument: null, firstLineOk: null, mixed: false, note: '',
      plainMessages: lines.some(line => line.plain === true)};
  }

  // ---- The checks of a page without a STACK question (math-exercise's equivalence reasoning cell): the same programs, in a session with the defaults of a
  // question (the options of a STACK question that is not written), asked in typed requests that carry the learner's text and the author's model answer.
  const FLAGS = ['comments', 'firstline', 'hideequiv', 'hidedomain', 'assumepos', 'assumereal', 'calculus', 'forbidfloat'];
  function optionsOf(given) {
    const input = given && typeof given === 'object' ? given : {}, out = {};
    for (const key of FLAGS) out[key] = input[key] === true;
    out.final = finalOf(input.final);
    // Not given (null): the defaults of `create` apply, from the model answer: with two lines or more the first line of the answer must be the first line of
    // the model answer and the answer must have two lines at least (an argument is more than its result).
    out.firstlineGiven = typeof input.firstline === 'boolean';
    out.minlines = Number.isInteger(input.minlines) && input.minlines >= 0 && input.minlines <= 20 ? input.minlines : null;
    out.insertstars = Number.isInteger(input.insertstars) && input.insertstars >= 0 && input.insertstars <= 5 ? input.insertstars : 0;
    out.checkvars = Number.isInteger(input.checkvars) && input.checkvars >= 0 && input.checkvars <= 20 ? input.checkvars : 0;
    return out;
  }
  function authorFault(message) { return Object.assign(new Error(message), {kind: 'author', code: 'equiv-author'}); }
  function create(evaluate, admission, language) {
    const q = Q(), defaults = q.OPTION_DEFAULTS;
    // The markers of the TeX of STACK (!LEFTR!, !OR!, ...) become what the card's engine makes of them: the table of the language file.
    const table = language && language.latexReplacements && typeof language.latexReplacements === 'object' ? Object.entries(language.latexReplacements) : [];
    const tidy = text => table.reduce((out, [key, value]) => out.split(key).join(String(value)), String(text));
    const wrap = inner => block(['simp:false', 'assume_pos:false', 'assume_real:false', 'stack_calculus:false', 'sqrtdispflag:' + bool(defaults.sqrtsign === '1'),
      'lmxchar:' + q.quote(defaults.matrixparens), '%ERR:["stack_map"]', '%NOTES:["stack_map"]', '%FEEDBACK:["stack_map"]', '%stmt:"ctm-equiv"', '_INPUT_STRING:["stack_map"]'],
      ['stack_randseed(1)', ...q.optionCommands(defaults), inner]);
    // The model answer is the author's: it is read by the same admission, comments allowed, and a fault in it is the author's.
    function teacher(text, o) {
      const result = admit(admission, text, {insertstars: o.insertstars, comments: true});
      if (result.status !== 'admitted') throw authorFault('The model answer of the equivalence reasoning input is not valid: ' + (result.feedback || 'it is empty') + (result.lines && result.lines.length ? ' (line ' + (result.lines.findIndex(line => line.status !== 'admitted') + 1) + ')' : ''));
      return result;
    }
    // The options as the cell has them: the defaults that come from the model answer (the author turns them off with firstline: false, minlines: 0).
    function resolve(request, model) {
      const o = optionsOf(request.options), steps = model.lines.filter(line => line.kind !== 'comment').length;
      if (!o.firstlineGiven) o.firstline = steps >= 2;
      if (o.minlines === null) o.minlines = steps >= 2 ? 2 : 0;
      return o;
    }
    async function validate(request) {
      const given = optionsOf(request.options), answer = admit(admission, request.answer, {insertstars: given.insertstars, comments: given.comments, forbidfloat: given.forbidfloat});
      if (answer.status === 'blank') return {state: 'blank', valid: false, lines: [], messages: [], display: '', argument: null, firstLineOk: null, mixed: false, note: ''};
      if (answer.status === 'invalid') return refused(answer);
      const model = teacher(request.teacher, given), o = resolve(request, model);
      const value = await evaluate(wrap(validationProgram(answer, {...o, lowestterms: false, teacher: model.source})));
      if (value.internal) throw Object.assign(new Error('Internal native validation fault'), {kind: 'runtime', code: 'equiv-internal'});
      return decode(answer, value, {options: o, language, tidy, compiled: {}});
    }
    // The answer of a cell that could not be graded by STACK's test (a fault of the test itself on a line that the input admitted): no mark, and a message
    // that says so, never a fault of the runtime (the worker is not harmed by one answer).
    const UNGRADED = 'This argument could not be graded. Check each line again.';
    async function grade(request) {
      const given = optionsOf(request.options), answer = admit(admission, request.answer, {insertstars: given.insertstars, comments: given.comments, forbidfloat: given.forbidfloat});
      if (answer.status === 'blank') return {status: 'blank', passed: false, score: 0, valid: false, input: null, argument: ''};
      if (answer.status === 'invalid') return {status: 'invalid', passed: false, score: 0, valid: false, input: refused(answer), argument: ''};
      const model = teacher(request.teacher, given), o = resolve(request, model), ta = model.source;
      // The answer must be valid input (line by line, and the kind of reasoning) before it is graded, as a STACK input is.
      const checked = decode(answer, await evaluate(wrap(validationProgram(answer, {...o, lowestterms: false, teacher: ta}))), {options: o, language, tidy, compiled: {}});
      if (!checked.valid) return {status: 'invalid', passed: false, score: 0, valid: false, input: checked, argument: ''};
      // An argument has the lines that the exercise asks for (by default two when the model answer has two or more: the starting expression and what it comes to).
      const steps = answer.lines.filter(line => line.kind !== 'comment').length;
      if (steps < o.minlines) return {status: 'graded', passed: false, score: 0, valid: true, input: checked, argument: '', note: '', steps: null, last: null, short: true, minlines: o.minlines};
      const value = await evaluate(wrap(gradeProgram(answer, {...o, teacher: ta, ignoreComments: true})));
      if (value.internal) return {status: 'graded', passed: false, score: 0, valid: true, input: checked, argument: '', note: '', steps: null, last: null, ungraded: true, message: UNGRADED};
      const found = /^\s*\\\[([\s\S]*)\\\]\s*$/.exec(String(value.feedback || ''));
      const shown = found ? tidy(found[1]) : '', argument = found && safeTeX(shown) ? shown : '';
      const passed = value.valid === true && value.result === 'true' && (o.final === 'none' || value.final === 'true');
      return {status: 'graded', passed, score: passed ? 1 : 0, valid: true, input: checked, argument, note: String(value.note || ''),
        steps: value.result === 'true', last: o.final === 'none' ? null : value.final === 'true'};
    }
    return {validate, grade};
  }

  const api = {create, optionsOf, admit, validationProgram, gradeProgram, decode, refused, translate, safeTeX, argumentFeedback, FIRST_LINE, MIXED, LAST_LINE, CAS_ERROR};
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.CTMEquivEngine = api;
})(globalThis);
