// SPDX-License-Identifier: AGPL-3.0-or-later AND GPL-3.0-or-later
// Derived from STACK (https://github.com/maths/moodle-qtype_stack, commit 33383047af39; copyright the University of Edinburgh, Aalto University and
// STACK's other contributors): two messages of lang/en/qtype_stack.php are carried verbatim (equivfirstline, equivmixedreasoning). See NOTICE.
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
  // A text inside an expression is no mathematics (the admission refuses `"a"+x` and the calls that make a text; this is the message of the check that
  // looks at what the CAS made of a line, which refuses a text that came from a function the admission does not know of).
  const TEXT_IN_EXPRESSION = 'A text in quotes is a comment, and a comment is a line of its own: it cannot be part of an expression.';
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
      return q.learnerSource(tree, false, options.complexno || 'i');
    };
    if (line.kind === 'comment') return q.studentString(line.raw.slice(1, -1));
    if (line.kind === 'prefixEquals') return 'stackeq(' + source(line.tree) + ')';
    if (line.kind === 'let') {
      if (line.tree.kind !== 'equation' || line.tree.children.length !== 2) { const e = new Error('Malformed let line'); e.kind = 'runtime'; throw e; }
      return 'stacklet(' + source(line.tree.children[0]) + ',' + source(line.tree.children[1]) + ')';
    }
    return source(line.tree);
  }

  // The answer of an equivalence reasoning input. `options`: {insertstars, questionVariables, authorNames, forbiddenWords, allowedWords, comments, forbidfloat,
  // complexno} (complexno: the question's option, the name that is written for the imaginary unit; i when it is left out).
  // Returns {status: 'blank'}, {status: 'invalid', feedback, lines} or {status: 'admitted', lines, source, raw, canonical}; a line is
  // {index, raw, kind, status, feedback, canonical, source}.
  function admit(admission, text, options = {}) {
    if (typeof admission?.admitEquiv !== 'function') { const e = new Error('The shared admission has no equivalence reasoning lines'); e.kind = 'runtime'; throw e; }
    const raw = String(text ?? '');
    const args = Q().base10Arguments(raw, {insertstars: options.insertstars || 0, questionVariables: options.questionVariables || [],
      authorNames: options.authorNames || [], forbiddenWords: options.forbiddenWords || [], allowedWords: options.allowedWords || [], comments: options.comments === true});
    const result = admission.admitEquiv(...args);
    if (result.status === 'blank') return {status: 'blank', lines: [], feedback: ''};
    const original = args[0] === raw ? null : raw.split('\n').map(s=>s.trim()).filter(Boolean);
    const lines = result.lines.map((line, index) => {
      const out = {index: line.index, raw: original ? original[index] : line.raw, kind: line.kind, status: line.status, feedback: line.feedback || '', canonical: line.canonical};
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
    // Which lines are comments (a comment is a text, and the only line that may be one): every other line must be free of texts once the CAS has
    // evaluated it, whatever function made them (ascii(65) is "A").
    const comments = '[' + admitted.lines.map(line => bool(line.kind === 'comment')).join(',') + ']';
    const hasText = 'ctm_hits:[],ctm_x:errcatch(scanmap(lambda([ctm_v],(if stringp(ctm_v) then ctm_hits:cons(1,ctm_hits),ctm_v)),ctm_e,bottomup))';
    const statements = [
      'ctm_s:' + source, 'ctm_all:[]', 'ctm_ks:' + comments,
      'for ctm_e in ctm_s do (ctm_k:first(ctm_ks),ctm_ks:rest(ctm_ks),ctm_ls:[],' + validate(true) + ',' + readInto('ctm_ls').join(',')
        + ',if ctm_x=[] then ctm_ls:endcons(' + q.quote(CAS_ERROR) + ',ctm_ls),'
        + 'if not ctm_k then (' + hasText + ',if ctm_x=[] or ctm_hits#[] then ctm_ls:endcons(' + q.quote(TEXT_IN_EXPRESSION) + ',ctm_ls)),'
        + 'ctm_tx:errcatch(tex1(ctm_e)),'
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
    return block(['ctm_s', 'ctm_t', 'ctm_r', 'ctm_all', 'ctm_w', 'ctm_e', 'ctm_ks', 'ctm_k', 'ctm_hits', 'ctm_v', 'ctm_x', 'ctm_tx', 'ctm_ls', 'ctm_whole', 'ctm_ok', 'ctm_A', 'ctm_rows', 'ctm_disp',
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

  // The form of a line, for the comparison by form (the last line against the model answer's, a line against a line before it): without the mark that
  // the line was written as `= expression`; with the plus/minus written out as `or` (STACK's pm_replace: `x=+-2` is `x=2 or x=-2`), the unary plus that
  // that leaves (+2) taken away; and every inequality turned the same way (`2<x` is `x>2`, `2<=x` is `x>=2`, also inside `and` and `or`). What
  // remains different is a difference of form that is not a difference of notation, 0.5 and 1/2, 2^(1/2) and sqrt(2) (docs/equiv-input.md).
  const FORM_STEP = 'lambda([ctm_v],if not atom(ctm_v) and length(args(ctm_v))=1 and safe_op(ctm_v)="+" then first(args(ctm_v))'
    + ' elseif not atom(ctm_v) and length(args(ctm_v))=2 and (safe_op(ctm_v)="<" or safe_op(ctm_v)="<=") then apply(if safe_op(ctm_v)="<" then ">" else ">=",[second(ctm_v),first(ctm_v)])'
    + ' else ctm_v)';
  const FORM = 'lambda([ctm_w],scanmap(' + FORM_STEP + ',pm_replace(if safe_op(ctm_w)="stackeq" then first(args(ctm_w)) else ctm_w),bottomup))';
  // The lines that are expressions (a comment is a string).
  const expressions = list => 'sublist(' + list + ',lambda([ctm_w],not stringp(ctm_w)))';

  // The grade of an answer: STACK's own test ATEquiv (or ATEquivFirst, which also checks the first line), as the node of a response tree calls it,
  // (with `ignoreComments`: of the lines that are not comments) and, unless `final` is 'none', the last line against the last line of the teacher's argument
  // (see finalOf). Returns the text of a Maxima expression whose value is a stack_map.
  function gradeProgram(admitted, options = {}) {
    const q = Q(), name = options.firstline ? 'ATEquivFirst' : 'ATEquiv', final = finalOf(options.final);
    const opts = '[' + [options.assumepos && 'assumepos', options.assumereal && 'assumereal', options.calculus && 'calculus'].filter(Boolean).join(',') + ']';
    // The last line that is an expression (a comment is a string), without the mark that it was written as `= expression` (for the check by equivalence),
    // or in its form (FORM: for the check by form).
    const strip = 'lambda([ctm_w],if safe_op(ctm_w)="stackeq" then first(args(ctm_w)) else ctm_w)';
    const lines = expressions;
    return block(['ctm_s', 'ctm_t', 'ctm_r', 'ctm_at', 'ctm_fin', 'ctm_c', 'assume_pos', 'assume_real', 'stack_calculus', '%ERR:["stack_map"]', '%NOTES:["stack_map"]', '%FEEDBACK:["stack_map"]'], [
      'ctm_t:' + (options.teacher || '[]'), 'assume_pos:' + bool(options.assumepos), 'assume_real:' + bool(options.assumereal), 'stack_calculus:' + bool(options.calculus), 'ctm_s:eval_string(' + q.quote(admitted.source) + ')', 'simp:false',
      // STACK's tests treat an argument with comments as not true (a comment breaks the chain); `ignoreComments` grades the lines that are not comments.
      ...(options.ignoreComments ? ['ctm_s:' + lines('ctm_s'), 'ctm_t:' + lines('ctm_t')] : []),
      'ctm_r:ctm_classified_errcatch(block([],ctm_at:' + name + '(ctm_s,ctm_t,' + opts + '),ctm_fin:true,'
        + (final === 'none' ? '' : 'if ctm_at[1] and ctm_at[2]=true and listp(ctm_t) and length(ctm_t)>0 then (ctm_c:errcatch(' + (final === 'equiv'
          ? 'stack_eval_equiv_arg([' + strip + '(last(' + lines('ctm_s') + ')),' + strip + '(last(' + lines('ctm_t') + '))],true,true,false,false)'
          : 'ATEqualComAss(' + FORM + '(last(' + lines('ctm_s') + ')),' + FORM + '(last(' + lines('ctm_t') + ')))') + '),'
          + 'ctm_fin:if ctm_c=[] then false else is(' + (final === 'equiv' ? 'first' : 'second') + '(ctm_c[1])=true)),')
        + map([['valid', 'is(ctm_at[1]=true)'], ['result', 'string(ctm_at[2])'], ['note', 'sconcat(ctm_at[3])'], ['feedback', 'sconcat(ctm_at[4])'], ['final', 'string(ctm_fin)']]) + '))',
      'if ctm_r[1]="ok" then ctm_r[2] else ' + map([['valid', 'false'], ['result', '"false"'], ['note', '""'], ['feedback', '""'], ['final', '"false"'], ['internal', 'is(ctm_r[1]="internal")']])]);
  }

  // What an argument has of lines that count (the lines that are not comments): a line that has the form (FORM, ATEqualComAss) of a line before it (the line
  // just before it or an earlier one) is that line written again, in another order of terms or with its sides turned, and does not count, so that an argument
  // cannot be made as long as the exercise asks by repeating a line. Only the number of the lines that count is read: an argument that comes back to an
  // earlier line is not refused, it has the lines that it has. `distinct` is the number of lines that count; `start` is whether the first line already has the
  // form of the last line of the model answer (an argument that starts at its result). Returns the text of a Maxima expression whose value is a stack_map.
  function formProgram(admitted, options = {}) {
    const q = Q();
    // A comparison that fails is read as "the same": a line that STACK cannot compare with a line before it does not count as a step of its own.
    const same = (a, b) => '(ctm_c:errcatch(ATEqualComAss(' + a + ',' + b + ')),if ctm_c=[] then true else is(second(ctm_c[1])=true))';
    const statements = ['ctm_ls:' + expressions('ctm_s'), 'ctm_n:0', 'ctm_seen:[]',
      'for ctm_w in ctm_ls do (ctm_k:ctm_form(ctm_w),ctm_dup:false,'
        + 'for ctm_o in ctm_seen do (if not ctm_dup and ' + same('ctm_o', 'ctm_k') + ' then ctm_dup:true),'
        + 'if not ctm_dup then (ctm_n:ctm_n+1,ctm_seen:endcons(ctm_k,ctm_seen)))',
      'ctm_start:false', 'ctm_tl:' + expressions('ctm_t'),
      'if length(ctm_ls)>0 and length(ctm_tl)>0 then ctm_start:' + same('ctm_form(first(ctm_ls))', 'ctm_form(last(ctm_tl))'),
      map([['distinct', 'ctm_n'], ['start', 'string(ctm_start)']])];
    return block(['ctm_s', 'ctm_t', 'ctm_r', 'ctm_ls', 'ctm_tl', 'ctm_w', 'ctm_n', 'ctm_seen', 'ctm_dup', 'ctm_o', 'ctm_k', 'ctm_c', 'ctm_start', 'ctm_form', 'assume_pos', 'assume_real', 'stack_calculus',
      '%ERR:["stack_map"]', '%NOTES:["stack_map"]', '%FEEDBACK:["stack_map"]'], [
      'ctm_t:' + (options.teacher || '[]'), 'assume_pos:' + bool(options.assumepos), 'assume_real:' + bool(options.assumereal), 'stack_calculus:' + bool(options.calculus),
      'ctm_s:eval_string(' + q.quote(admitted.source) + ')', 'simp:false', 'ctm_form:' + FORM,
      'ctm_r:ctm_classified_errcatch(block([],' + statements.join(',') + '))',
      'if ctm_r[1]="ok" then ctm_r[2] else ' + map([['distinct', '0'], ['start', '"false"'], ['internal', 'is(ctm_r[1]="internal")']])]);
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
      // A line that is a line before it written again (in form) is not one of them, and an argument that asks for a start of its own (firstline=false) and
      // checks its last line by form (`final`: form) does not start at the result: it is `reason` that says which (`few`: fewer lines than asked, `repeat`:
      // lines that repeat, `start`: it starts at the result). With `final=equiv` or `none` an argument may start at the result: it is the lines it asks for.
      const steps = answer.lines.filter(line => line.kind !== 'comment').length;
      const ungraded = {status: 'graded', passed: false, score: 0, valid: true, input: checked, argument: '', note: '', steps: null, last: null, ungraded: true, message: UNGRADED};
      const short = reason => ({status: 'graded', passed: false, score: 0, valid: true, input: checked, argument: '', note: '', steps: null, last: null, short: true, reason, minlines: o.minlines});
      if (steps < o.minlines) return short('few');
      if (o.minlines > 0) {
        const form = await evaluate(wrap(formProgram(answer, {...o, teacher: ta})));
        if (form.internal) return ungraded;
        if (!(form.distinct >= o.minlines)) return short('repeat');
        if (o.final === 'form' && !o.firstline && o.minlines >= 2 && form.start === 'true') return short('start');
      }
      const value = await evaluate(wrap(gradeProgram(answer, {...o, teacher: ta, ignoreComments: true})));
      if (value.internal) return ungraded;
      const found = /^\s*\\\[([\s\S]*)\\\]\s*$/.exec(String(value.feedback || ''));
      const shown = found ? tidy(found[1]) : '', argument = found && safeTeX(shown) ? shown : '';
      const passed = value.valid === true && value.result === 'true' && (o.final === 'none' || value.final === 'true');
      return {status: 'graded', passed, score: passed ? 1 : 0, valid: true, input: checked, argument, note: String(value.note || ''),
        steps: value.result === 'true', last: o.final === 'none' ? null : value.final === 'true'};
    }
    // The model answer as a build reads it (the author's, so not the learner's checks only): STACK's own validation of its lines, and the model answer graded
    // against itself, which must have full marks, or the exercise could never be answered in full. `request`: {teacher: the lines as one text, options}. The
    // model answer is read with comments allowed, as it is when it is graded. A model answer that the admission refuses is the author's fault, thrown as the
    // checks throw it. Returns {ok: true} or {ok: false, problems: [text]}: the lines that STACK refuses with its messages, or what the grade says.
    async function selfCheck(request) {
      const options = {...(request.options && typeof request.options === 'object' && !Array.isArray(request.options) ? request.options : {}), comments: true};
      const text = String(request.teacher ?? '');
      const checked = await validate({answer: text, teacher: text, options});
      if (checked.state === 'blank') throw authorFault('The model answer of the equivalence reasoning input is empty');
      if (!checked.valid) {
        const said = [...checked.lines.map((line, at) => line.message ? 'line ' + (at + 1) + ': ' + line.message : ''), ...checked.messages].filter(Boolean);
        return {ok: false, problems: ['STACK does not take the model answer as input of an equivalence reasoning input' + (said.length ? ' (' + said.join(' ') + ')' : '')]};
      }
      const graded = await grade({answer: text, teacher: text, options});
      if (graded.status === 'graded' && graded.passed === true && graded.score === 1) return {ok: true, problems: []};
      const why = graded.ungraded ? 'STACK\'s test could not grade it'
        : graded.short ? (graded.reason === 'few' ? 'it has fewer lines than the cell asks for (minlines ' + graded.minlines + ')'
          : graded.reason === 'start' ? 'it starts with its own last line, and the cell lets an argument start anywhere (firstline=false) and checks the last line in form (final=form)'
          : 'it has lines that only repeat a line before them, so that fewer than minlines ' + graded.minlines + ' lines count')
        : graded.steps === false ? 'a step does not follow from the line before it, as STACK\'s ATEquiv judges steps (the argument shown has the red arrow)'
        : graded.last === false ? 'its last line is not the last line of the model answer in form'
        : 'it is not full marks (' + graded.status + ')';
      return {ok: false, problems: ['the model answer graded against itself does not have full marks: ' + why]};
    }
    return {validate, grade, selfCheck};
  }

  const api = {create, optionsOf, admit, validationProgram, gradeProgram, formProgram, decode, refused, translate, safeTeX, argumentFeedback, FIRST_LINE, MIXED, LAST_LINE, CAS_ERROR};
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.CTMEquivEngine = api;
})(globalThis);
