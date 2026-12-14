#!/usr/bin/env python3
"""Mutation check of native/equiv-engine.js (the code that writes the learner's lines into a Maxima program, the options of the input, the session
variables of a check, the form of the last line, the lines that count, the check of the model answer and the TeX that the page typesets) and of the guards
of the same batch in feedback.js (safeMath), compile-question.mjs (the model answer of a card) and equiv-build-check.mjs (the model answer of a cell).
Each mutant is one change of one guard; the tests must fail on it.

  CTM_STACK_NATIVE_PACKAGE=<staged runtime-v4> CTM_ADMISSION_ROOT=<folder with admission.js> python scripts/mutate-equiv-engine.py [NAME ...]

The file is restored after every mutant (and at the end, whatever happens). A mutant that no test notices is reported as a survivor, with the reason
why it is equivalent or what test is missing. Exit status 1 when a survivor is not listed in EQUIVALENT."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / '_extensions/ctm-stack/native/equiv-engine.js'
NATIVE = ROOT / '_extensions/ctm-stack/native'
TESTS = [['node', 'tests/native/equiv-engine.test.mjs'], ['node', 'tests/native/equiv-session.test.mjs']]
# The tests of equiv-session.test.mjs that read a group of mutants first (node --test-name-pattern; a real runtime start and a few checks instead of the whole
# file): a mutant that these do not kill is run against the whole file before it is reported as a survivor.
GROUPS = [
    (('source-', 'comment-', 'line-from-raw', 'prefix-line', 'let-line', 'refused-lines', 'forbidfloat', 'comments-always-allowed', 'model-answer-without-comments', 'model-answer-fault'),
     ['hostile text is refused', 'comments are lines only', 'a model answer that is not valid', 'a chain of equivalent steps is valid']),
    (('bool-', 'flags-', 'insertstars-', 'checkvars-', 'options-of-the-page'), ['options that are not booleans', 'a chain of equivalent steps is valid']),
    (('assumptions-', 'session-not-reset', 'no-assumption-isolation', 'simp-on', 'faults-not-classified'), ['assume_pos changes', 'the assumptions of a check', 'hostile text is refused']),
    (('last-line-', 'result-not-checked', 'validity-not-checked', 'comments-not-ignored', 'invalid-answers-are-graded', 'blank-is-graded'),
     ['every step valid but', 'the check of the last line has', 'the check of a last line', 'comments are lines only', 'mixing reasoning', 'a blank answer', 'a step that is not an equivalence']),
    (('tex-', 'delimiters', 'vocabulary', 'argument-', 'markers-', 'plain-messages'), ['the markers of the domain', 'an expression chain shows', 'a step that is not an equivalence']),
    (('first-line-', 'minlines-', 'short-answer'), ['a one-line answer', 'a model answer of one expression', 'the first line is the model answer', 'a line cannot be repeated']),
    (('form-', 'repeat', 'start-', 'count-', 'short-reason'), ['the plus/minus is the same last line', 'a line that has the form of the line before it', 'a line cannot be repeated',
                                                               'the result written twice', 'lines that cannot be compared', 'a one-line answer',
                                                               'an earlier line again', 'starts at its result is refused']),
    (('text-',), ['a function that makes a text', 'a function that the admission does not know', 'the constant text symbols']),
    (('model-answer-',), ['the model answer graded against itself, as a build does']),
]


def session_patterns(name):
    for prefixes, patterns in GROUPS:
        if name.startswith(prefixes):
            return patterns
    return None


# The mutants of the other files, and the tests that must notice them: file -> tests
OTHER = {
    'feedback.js': [['node', 'tests/native/equiv-engine.test.mjs']],
    'equiv-build-check.mjs': [['node', 'tests/native/equiv-build-check.test.mjs']],
    'compile-question.mjs': [[sys.executable, '-m', 'pytest', '-q', '-x', 'tests/native/test_equiv_input.py', '-k', 'build_stops']],
}

# name: (old text, new text), or a list of such pairs that are all applied
MUTANTS = {
    # --- learner text into the program
    'source-unquoted-validate': ("source = 'eval_string(' + q.quote(admitted.source) + ')'", "source = 'eval_string(' + admitted.source + ')'"),
    'source-unquoted-grade': ("bool(options.calculus), 'ctm_s:eval_string(' + q.quote(admitted.source) + ')'", "bool(options.calculus), 'ctm_s:eval_string(' + admitted.source + ')'"),
    'source-unquoted-form': ("'ctm_s:eval_string(' + q.quote(admitted.source) + ')', 'simp:false', 'ctm_form:'", "'ctm_s:eval_string(' + admitted.source + ')', 'simp:false', 'ctm_form:'"),
    'comment-unescaped': ("return q.studentString(line.raw.slice(1, -1));", "return '\"' + line.raw.slice(1, -1) + '\"';"),
    'line-from-raw-text': ("    return source(line.tree);\n  }\n\n  // The answer of an equivalence", "    return line.raw;\n  }\n\n  // The answer of an equivalence"),
    'prefix-line-from-raw-text': ("return 'stackeq(' + source(line.tree) + ')';", "return 'stackeq(' + line.raw + ')';"),
    'let-line-from-raw-text': ("return 'stacklet(' + source(line.tree.children[0]) + ',' + source(line.tree.children[1]) + ')';", "return 'stacklet(' + line.raw + ')';"),
    'refused-lines-go-on': ("if (bad.length || result.lines.length === 0) return", "if (false) return"),
    'forbidfloat-ignored': ("if (options.forbidfloat && visit(tree)", "if (false && visit(tree)"),
    'comments-always-allowed-validate': ("comments: given.comments, forbidfloat: given.forbidfloat});\n      if (answer.status === 'blank') return {state", "comments: true, forbidfloat: given.forbidfloat});\n      if (answer.status === 'blank') return {state"),
    'comments-always-allowed-grade': ("comments: given.comments, forbidfloat: given.forbidfloat});\n      if (answer.status === 'blank') return {status", "comments: true, forbidfloat: given.forbidfloat});\n      if (answer.status === 'blank') return {status"),
    'model-answer-without-comments': ("{insertstars: o.insertstars, comments: true});\n      if (result.status !== 'admitted') throw authorFault", "{insertstars: o.insertstars, comments: o.comments});\n      if (result.status !== 'admitted') throw authorFault"),
    'model-answer-fault-is-the-learners': ("throw authorFault('The model answer of the equivalence reasoning input is not valid: '", "throw new Error('The model answer of the equivalence reasoning input is not valid: '"),
    # --- options
    'bool-written-raw': ("const bool = x => x ? 'true' : 'false';", "const bool = x => String(x);"),
    'flags-not-coerced': ("for (const key of FLAGS) out[key] = input[key] === true;", "for (const key of FLAGS) out[key] = input[key];"),
    'insertstars-not-bounded': ("out.insertstars = Number.isInteger(input.insertstars) && input.insertstars >= 0 && input.insertstars <= 5 ? input.insertstars : 0;", "out.insertstars = input.insertstars;"),
    'checkvars-not-bounded': ("out.checkvars = Number.isInteger(input.checkvars) && input.checkvars >= 0 && input.checkvars <= 20 ? input.checkvars : 0;", "out.checkvars = input.checkvars;"),
    'checkvars-written-raw': ("checkvars = Number.isInteger(options.checkvars) ? options.checkvars : 0;", "checkvars = options.checkvars;"),
    'options-of-the-page-not-read': ("const given = optionsOf(request.options), answer = admit(admission, request.answer, {insertstars: given.insertstars, comments: given.comments, forbidfloat: given.forbidfloat});\n      if (answer.status === 'blank') return {status", "const given = request.options, answer = admit(admission, request.answer, {insertstars: given.insertstars, comments: given.comments, forbidfloat: given.forbidfloat});\n      if (answer.status === 'blank') return {status"),
    # --- state between checks
    'assumptions-set-before-the-model-answer': ("'ctm_t:' + (options.teacher || '[]'), 'assume_pos:' + bool(options.assumepos), 'assume_real:' + bool(options.assumereal), 'stack_calculus:' + bool(options.calculus), 'simp:false',", "'assume_pos:' + bool(options.assumepos), 'assume_real:' + bool(options.assumereal), 'stack_calculus:' + bool(options.calculus), 'ctm_t:' + (options.teacher || '[]'), 'simp:false',"),
    'assumptions-global-in-validation': ("'ctm_res', 'ctm_arg', 'ctm_first', 'ctm_note', 'ctm_stream', 'ctm_line', 'assume_pos', 'assume_real', 'stack_calculus',", "'ctm_res', 'ctm_arg', 'ctm_first', 'ctm_note', 'ctm_stream', 'ctm_line',"),
    'assumptions-global-in-grade': ("'ctm_c', 'assume_pos', 'assume_real', 'stack_calculus', '%ERR", "'ctm_c', 'stack_calculus', '%ERR"),
    'session-not-reset': ("const wrap = inner => block(['simp:false', 'assume_pos:false', 'assume_real:false', 'stack_calculus:false',", "const wrap = inner => block(['simp:false',"),
    'no-assumption-isolation': [("'ctm_c', 'assume_pos', 'assume_real', 'stack_calculus', '%ERR", "'ctm_c', 'stack_calculus', '%ERR"), ("const wrap = inner => block(['simp:false', 'assume_pos:false', 'assume_real:false', 'stack_calculus:false',", "const wrap = inner => block(['simp:false',")],
    'simp-on-in-validation': ("'stack_calculus:' + bool(options.calculus), 'simp:false',\n      'ctm_r:ctm_classified_errcatch(' + block([], statements)", "'stack_calculus:' + bool(options.calculus), 'simp:true',\n      'ctm_r:ctm_classified_errcatch(' + block([], statements)"),
    'faults-not-classified': ("'ctm_r:ctm_classified_errcatch(' + block([], statements) + ')',", "'ctm_r:[\"ok\"," + "' + block([], statements) + ']',"),
    # --- grading
    'last-line-not-required': ("(o.final === 'none' || value.final === 'true')", "true"),
    'last-line-by-equivalence': ("ctm_c:errcatch(' + (final === 'equiv'", "ctm_c:errcatch(' + (final !== 'none'"),
    'last-line-form-result-read-as-equivalence': ("(final === 'equiv' ? 'first' : 'second')", "'first'"),
    'last-line-form-not-compared': ("'ATEqualComAss(' + FORM + '(last(' + lines('ctm_s') + ')),' + FORM + '(last(' + lines('ctm_t') + ')))'", "'ATEqualComAss(' + FORM + '(last(' + lines('ctm_t') + ')),' + FORM + '(last(' + lines('ctm_t') + ')))'"),
    'last-line-unknown-value-is-lenient': ("value === false ? 'none' : 'form'; }", "value === false ? 'none' : 'equiv'; }"),
    'last-line-true-is-none': ("value === 'form' ? value : value === false ? 'none' : 'form'", "value === 'form' ? value : value !== true ? 'none' : 'form'"),
    'last-line-comments-count': ("FORM + '(last(' + lines('ctm_s') + ')),'", "FORM + '(last(ctm_s)),'"),
    'last-line-error-is-lenient': ("'ctm_fin:if ctm_c=[] then false else is('", "'ctm_fin:if ctm_c=[] then true else is('"),
    'comments-not-ignored': ("ignoreComments: true", "ignoreComments: false"),
    'invalid-answers-are-graded': ("if (!checked.valid) return {status: 'invalid'", "if (false) return {status: 'invalid'"),
    'result-not-checked': ("const passed = value.valid === true && value.result === 'true' &&", "const passed = value.valid === true &&"),
    'validity-not-checked': ("const passed = value.valid === true && value.result === 'true' &&", "const passed = value.result === 'true' &&"),
    'blank-is-graded': ("if (answer.status === 'blank') return {status: 'blank', passed: false, score: 0, valid: false, input: null, argument: ''};", ""),
    # --- what the page typesets
    'tex-unchecked': ("return typeof text === 'string' && text.length <= 20000 && !BAD_TEX.test(text) && !!lib && typeof lib.safeMath === 'function' && lib.safeMath(text);", "return typeof text === 'string';"),
    'delimiters-allowed-in-tex': ("const BAD_TEX = /\\\\(?:[(\\[\\])])|\\$/;", "const BAD_TEX = /(?!)/;"),
    'vocabulary-not-checked': ("typeof lib.safeMath === 'function' && lib.safeMath(text);", "typeof lib.safeMath === 'function';"),
    'argument-tex-unchecked': ("return safeTeX(tex) ? {html:", "return true ? {html:"),
    'argument-html-unescaped': ("\\\\[' + escape(tex) + '\\\\]</span>'", "\\\\[' + tex + '\\\\]</span>'"),
    'tex-of-lines-unchecked': ("const tex = raw => { const out = tidy(String(raw ?? ''), context.compiled); return safeTeX(out) ? out : ''; };", "const tex = raw => tidy(String(raw ?? ''), context.compiled);"),
    # --- the fixes of the review: the markers of STACK's TeX, a test that fails, the argument that has two lines and starts right, TeX that is the learner's own
    'markers-not-replaced': ("const tidy = text => table.reduce((out, [key, value]) => out.split(key).join(String(value)), String(text));", "const tidy = text => String(text);"),
    'markers-not-replaced-in-the-argument-of-the-grade': ("const shown = found ? tidy(found[1]) : ''", "const shown = found ? found[1] : ''"),
    'fault-of-the-test-throws': ("if (value.internal) return ungraded;", "if (value.internal) throw Object.assign(new Error('x'), {kind: 'runtime', code: 'equiv-internal'});"),
    'fault-of-the-test-is-a-mark': ("const ungraded = {status: 'graded', passed: false, score: 0,", "const ungraded = {status: 'graded', passed: true, score: 1,"),
    'fault-of-the-count-is-not-seen': ("if (form.internal) return ungraded;", ""),
    'fault-of-the-count-throws': ("if (form.internal) return ungraded;", "if (form.internal) throw Object.assign(new Error('x'), {kind: 'runtime', code: 'equiv-internal'});"),
    'first-line-default-off': ("if (!o.firstlineGiven) o.firstline = steps >= 2;", "if (!o.firstlineGiven) o.firstline = false;"),
    'first-line-default-over-the-cell': ("if (!o.firstlineGiven) o.firstline = steps >= 2;", "o.firstline = steps >= 2;"),
    'first-line-default-even-for-one-line': ("if (!o.firstlineGiven) o.firstline = steps >= 2;", "if (!o.firstlineGiven) o.firstline = true;"),
    'minlines-default-zero': ("o.minlines = steps >= 2 ? 2 : 0;", "o.minlines = 0;"),
    'minlines-default-two-for-one-line': ("o.minlines = steps >= 2 ? 2 : 0;", "o.minlines = 2;"),
    'minlines-default-over-the-cell': ("if (o.minlines === null) o.minlines = steps >= 2 ? 2 : 0;", "o.minlines = steps >= 2 ? 2 : 0;"),
    'minlines-not-applied': ("if (steps < o.minlines) return", "if (false) return"),
    'minlines-counts-comments-of-the-answer': ("const steps = answer.lines.filter(line => line.kind !== 'comment').length;", "const steps = answer.lines.length;"),
    'minlines-counts-comments-of-the-model': ("steps = model.lines.filter(line => line.kind !== 'comment').length;", "steps = model.lines.length;"),
    'minlines-not-bounded': ("input.minlines >= 0 && input.minlines <= 20 ? input.minlines : null", "true ? input.minlines : null"),
    'short-answer-is-full-marks': ("passed: false, score: 0, valid: true, input: checked, argument: '', note: '', steps: null, last: null, short: true", "passed: true, score: 1, valid: true, input: checked, argument: '', note: '', steps: null, last: null, short: true"),
    'tex-of-the-learner-is-typeset': ("if (bad && TEXISH.test(String(line.raw))) out.plain = true;", ""),
    'tex-of-the-learner-only-with-a-dollar': ("const TEXISH = /[\\\\$]/;", "const TEXISH = /[$]/;"),
    'plain-messages-never': ("plainMessages: lines.some(line => line.plain === true)};", "plainMessages: false};"),
    # --- the second review: the form of the last line (the plus/minus, the inequalities), the lines that count, a text that a function makes, the model answer
    'form-plus-minus-not-written-out': ("',pm_replace(if safe_op(ctm_w)=\"stackeq\" then first(args(ctm_w)) else ctm_w),bottomup))'", "',(if safe_op(ctm_w)=\"stackeq\" then first(args(ctm_w)) else ctm_w),bottomup))'"),
    'form-unary-plus-kept': ("and safe_op(ctm_v)=\"+\" then first(args(ctm_v))", "and safe_op(ctm_v)=\"+\" then ctm_v"),
    'form-inequalities-not-turned': ("(safe_op(ctm_v)=\"<\" or safe_op(ctm_v)=\"<=\")", "false"),
    'form-less-than-only-strict': ("apply(if safe_op(ctm_v)=\"<\" then \">\" else \">=\",", "apply(\">\","),
    'form-inequality-sides-kept': ("[second(ctm_v),first(ctm_v)])", "[first(ctm_v),second(ctm_v)])"),
    'form-equation-mark-kept': ("pm_replace(if safe_op(ctm_w)=\"stackeq\" then first(args(ctm_w)) else ctm_w)", "pm_replace(ctm_w)"),
    'repeated-lines-count': ("if (!(form.distinct >= o.minlines)) return short('repeat');", ""),
    'repeated-lines-count-when-one-fewer': ("if (!(form.distinct >= o.minlines)) return short('repeat');", "if (!(form.distinct >= o.minlines - 1)) return short('repeat');"),
    'repeat-check-only-for-minlines-above-one': ("if (o.minlines > 0) {\n        const form", "if (o.minlines > 1) {\n        const form"),
    'start-at-the-result-is-allowed': ("if (o.final === 'form' && !o.firstline && o.minlines >= 2 && form.start === 'true') return short('start');", ""),
    'start-at-the-result-is-refused-with-firstline': ("if (o.final === 'form' && !o.firstline && o.minlines >= 2 && form.start === 'true')", "if (o.final === 'form' && o.minlines >= 2 && form.start === 'true')"),
    'start-at-the-result-is-refused-for-one-line': ("if (o.final === 'form' && !o.firstline && o.minlines >= 2 && form.start === 'true')", "if (o.final === 'form' && !o.firstline && form.start === 'true')"),
    'short-reason-is-always-few': ("last: null, short: true, reason, minlines", "last: null, short: true, reason: 'few', minlines"),
    'count-error-is-a-step': ("then true else is(second(ctm_c[1])=true))'", "then false else is(second(ctm_c[1])=true))'"),
    'count-compares-with-the-first-line': ("same('ctm_o', 'ctm_k')", "same('first(ctm_ls)', 'ctm_k')"),
    'count-never-moves-on': ("ctm_seen:endcons(ctm_k,ctm_seen)", "ctm_seen:ctm_seen"),
    'count-compares-with-the-line-before-only': ("for ctm_o in ctm_seen do", "for ctm_o in (if ctm_seen=[] then [] else [last(ctm_seen)]) do"),
    'count-compares-with-the-first-distinct-line-only': ("for ctm_o in ctm_seen do", "for ctm_o in (if ctm_seen=[] then [] else [first(ctm_seen)]) do"),
    'count-forgets-the-lines-that-are-found': ("ctm_n:ctm_n+1,ctm_seen:endcons(ctm_k,ctm_seen)", "ctm_n:ctm_n+1,ctm_seen:endcons(ctm_k,[])"),
    'start-refused-with-any-final': ("if (o.final === 'form' && !o.firstline", "if (!o.firstline"),
    'start-refused-with-final-equiv': ("if (o.final === 'form' && !o.firstline", "if (o.final !== 'none' && !o.firstline"),
    'start-refused-with-final-none': ("if (o.final === 'form' && !o.firstline", "if (o.final !== 'equiv' && !o.firstline"),
    'count-comments': ("'ctm_ls:' + expressions('ctm_s'), 'ctm_n:0'", "'ctm_ls:ctm_s', 'ctm_n:0'"),
    'start-not-compared-with-the-model': ("same('ctm_form(first(ctm_ls))', 'ctm_form(last(ctm_tl))')", "same('ctm_form(first(ctm_ls))', 'ctm_form(first(ctm_tl))')"),
    'text-in-a-line-is-not-looked-for': ("if not ctm_k then (' + hasText", "if false then (' + hasText"),
    'text-in-a-line-that-cannot-be-searched-is-fine': ("if ctm_x=[] or ctm_hits#[] then ctm_ls:endcons(' + q.quote(TEXT_IN_EXPRESSION)", "if ctm_hits#[] then ctm_ls:endcons(' + q.quote(TEXT_IN_EXPRESSION)"),
    'text-in-a-comment-is-refused': ("admitted.lines.map(line => bool(line.kind === 'comment')).join(',')", "admitted.lines.map(line => bool(false)).join(',')"),
    'model-answer-with-comments-off': ("comments: true};\n      const text = String(request.teacher ?? '');", "comments: false};\n      const text = String(request.teacher ?? '');"),
    'model-answer-is-not-validated': ("if (!checked.valid) {\n        const said", "if (false) {\n        const said"),
    'model-answer-is-not-graded': ("if (graded.status === 'graded' && graded.passed === true && graded.score === 1) return {ok: true, problems: []};", "return {ok: true, problems: []};"),
    'model-answer-needs-no-full-marks': ("graded.passed === true && graded.score === 1)", "graded.status === 'graded')"),
    'model-answer-blank-is-fine': ("if (checked.state === 'blank') throw authorFault('The model answer of the equivalence reasoning input is empty');", ""),
    'model-answer-reason-is-lost': ("return {ok: false, problems: ['the model answer graded against itself does not have full marks: ' + why]};", "return {ok: false, problems: ['the model answer graded against itself does not have full marks']};"),
    # --- feedback.js: a text that is not a formula
    'math-lone-backslash-is-fine': ("if (c === '\\\\') { if (++at >= text.length) return false; }", "if (c === '\\\\') { ++at; }", 'feedback.js'),
    'math-closing-brace-is-fine': ("else if (c === '}' && --depth < 0) return false;", "else if (c === '}') depth--;", 'feedback.js'),
    'math-opening-brace-is-fine': ("return depth === 0;", "return depth >= 0;", 'feedback.js'),
    'math-braces-not-checked': ("if (!balanced(text)) return false;", "", 'feedback.js'),
    # --- the model answer of a cell (equiv-build-check.mjs) and of a card (compile-question.mjs)
    'cell-problems-are-dropped': ("for (const message of result.problems) problems.push({name: cell.name, message});", "", 'equiv-build-check.mjs'),
    'cell-author-fault-is-dropped': ("problems.push({name: cell.name, message: error.message});", "", 'equiv-build-check.mjs'),
    'cell-fault-of-the-runtime-is-a-problem': ("if (error.kind !== 'author') throw error;", "", 'equiv-build-check.mjs'),
    'cell-options-are-not-used': ("options: cell.options}", "options: {}}", 'equiv-build-check.mjs'),
    'cell-wrong-stack-is-fine': ("if (admission.stackCommit !== pin) throw", "if (false) throw", 'equiv-build-check.mjs'),
    'cell-lines-are-not-joined-by-lines': ("cell.answer.join('\\n')", "cell.answer.join(' ')", 'equiv-build-check.mjs'),
    'card-model-answer-is-not-validated': ("if(!detail||detail.valid!==true)throw", "if(false)throw", 'compile-question.mjs'),
    'card-model-answer-with-no-verdict-is-valid': ("if(!detail||detail.valid!==true)throw", "if(detail&&detail.valid!==true)throw", 'compile-question.mjs'),
    'card-model-answers-of-no-input-are-checked': ("if(equivInputs.length) {\n      const checked", "if(false) {\n      const checked", 'compile-question.mjs'),
}
# Mutants that cannot change a verdict, with the reason.
EQUIVALENT = {
    'session-not-reset': 'the validation and grading programs bind assume_pos, assume_real and stack_calculus as locals of their own block, and set them before they are used',
    'assumptions-global-in-grade': 'the wrap of every program binds the three as locals too, and each program sets its own values first; the runtime also puts the symbols back '
                                   'to its baseline after every program (direct-runtime.js, the general layer of the isolation)',
    'no-assumption-isolation': 'both layers removed together: still no state is seen afterwards, because the runtime puts the baseline back after every program '
                               '(tests/native/equiv-session.test.mjs reads the three symbols after a check with every option on)',
    'faults-not-classified': 'every call of the validation program that can fail is inside its own errcatch (each line, the argument, the reasoning check); the classification '
                             'of the whole block only tells an internal fault from a user fault, and 66 hostile or odd answers give the same verdicts without it',
    'last-line-comments-count': 'the grade of a cell always runs with ignoreComments, which has taken the comments out of both arguments before the last line is read',
    'card-model-answer-with-no-verdict-is-valid': 'the engine answers every input of the question, so that an input without a verdict does not occur; the clause is a guard for an engine that would not',
    'cell-fault-of-the-runtime-is-a-problem': 'a fault that is not the author\'s comes only from the runtime (an internal fault of STACK\'s test); either way the build stops, as a status and an error or as a problem that names the cell and says the fault',
    'form-equation-mark-kept': 'STACK\'s ATEqualComAss already takes `stackeq(e)` for e (`ATEqualComAss(stackeq((x+1)^2),(x+1)^2)` is true in the runtime), so that taking the mark off in FORM changes no verdict; it is written out for the comparison by equivalence, which has no such rule',
    'validity-not-checked': 'ATEquiv returns result true only together with valid true (every early return of it is [false, false, ...])',
}


def run(command):
    # a machine that is busy takes long over a start of Maxima: a test that is cut off is not a test that failed
    try:
        return subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=10800)
    except subprocess.TimeoutExpired:
        raise SystemExit('a test run took more than 3 hours: ' + ' '.join(command))


def main(names):
    originals = {}
    results = {}
    try:
        for name in names or MUTANTS:
            pairs = MUTANTS[name] if isinstance(MUTANTS[name], list) else [MUTANTS[name]]
            # a pair is (old, new) in equiv-engine.js, or (old, new, file name) in another file of native/
            files = {pair[2] if len(pair) > 2 else TARGET.name for pair in pairs}
            if len(files) != 1:
                print(f'{name}: the pairs of a mutant are in one file')
                results[name] = 'stale'
                continue
            file = files.pop()
            path = TARGET if file == TARGET.name else NATIVE / file
            if path not in originals:
                originals[path] = path.read_bytes()
            text = originals[path].decode()
            counts = [text.count(pair[0]) for pair in pairs]
            if any(count != 1 for count in counts):
                print(f'{name}: the text to change occurs {counts} times; the mutant is out of date')
                results[name] = 'stale'
                continue
            mutated = text
            for pair in pairs:
                mutated = mutated.replace(pair[0], pair[1])
            path.write_text(mutated)
            killed = None
            try:
                if file == TARGET.name:
                    commands = [TESTS[0]]
                    patterns = session_patterns(name)
                    if patterns:
                        commands.append(['node'] + [arg for pattern in patterns for arg in ('--test-name-pattern', pattern)] + ['tests/native/equiv-session.test.mjs'])
                    commands.append(TESTS[1])
                else:
                    commands = OTHER[file]
                for command in commands:
                    if run(command).returncode != 0:
                        killed = next(part for part in command if part.startswith('tests/')).rsplit('/', 1)[-1]
                        break
            finally:
                path.write_bytes(originals[path])
            results[name] = killed or 'SURVIVED'
            print(f'{name}: {"killed by " + killed if killed else "SURVIVED (" + ("equivalent: " + EQUIVALENT[name] if name in EQUIVALENT else "NOT LISTED") + ")"}', flush=True)
    finally:
        for path, original in originals.items():
            path.write_bytes(original)
    equivalent = [n for n, r in results.items() if r == 'SURVIVED' and n in EQUIVALENT]
    survivors = [n for n, r in results.items() if r == 'SURVIVED' and n not in EQUIVALENT]
    stale = [n for n, r in results.items() if r == 'stale']
    killed = [n for n, r in results.items() if r not in ('SURVIVED', 'stale')]
    print(f'{len(results)} mutants: {len(killed)} killed, {len(equivalent)} equivalent, {len(survivors)} survivors, {len(stale)} stale')
    for name in survivors:
        print('SURVIVOR:', name)
    return 1 if survivors or stale else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
