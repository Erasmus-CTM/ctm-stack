#!/usr/bin/env python3
"""Mutation check of native/equiv-engine.js: the code that writes the learner's lines into a Maxima program, the options of the input, the session
variables of a check and the TeX that the page typesets. Each mutant is one change of one guard; the tests must fail on it.

  CTM_STACK_NATIVE_PACKAGE=<staged runtime-v3> CTM_ADMISSION_ROOT=<folder with admission.js> python scripts/mutate-equiv-engine.py [NAME ...]

The file is restored after every mutant (and at the end, whatever happens). A mutant that no test notices is reported as a survivor, with the reason
why it is equivalent or what test is missing. Exit status 1 when a survivor is not listed in EQUIVALENT."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / '_extensions/ctm-stack/native/equiv-engine.js'
TESTS = [['node', 'tests/native/equiv-engine.test.mjs'], ['node', 'tests/native/equiv-session.test.mjs']]

# name: (old text, new text), or a list of such pairs that are all applied
MUTANTS = {
    # --- learner text into the program
    'source-unquoted-validate': ("source = 'eval_string(' + q.quote(admitted.source) + ')'", "source = 'eval_string(' + admitted.source + ')'"),
    'source-unquoted-grade': ("'ctm_s:eval_string(' + q.quote(admitted.source) + ')'", "'ctm_s:eval_string(' + admitted.source + ')'"),
    'comment-unescaped': ("return q.studentString(line.raw.slice(1, -1));", "return '\"' + line.raw.slice(1, -1) + '\"';"),
    'line-from-raw-text': ("    return source(line.tree);\n  }\n\n  // The answer of an equivalence", "    return line.raw;\n  }\n\n  // The answer of an equivalence"),
    'prefix-line-from-raw-text': ("return 'stackeq(' + source(line.tree) + ')';", "return 'stackeq(' + line.raw + ')';"),
    'let-line-from-raw-text': ("return 'stacklet(' + source(line.tree.children[0]) + ',' + source(line.tree.children[1]) + ')';", "return 'stacklet(' + line.raw + ')';"),
    'refused-lines-go-on': ("if (bad.length || result.lines.length === 0) return", "if (false) return"),
    'forbidfloat-ignored': ("if (options.forbidfloat && visit(tree)", "if (false && visit(tree)"),
    'comments-always-allowed-validate': ("comments: given.comments, forbidfloat: given.forbidfloat});\n      if (answer.status === 'blank') return {state", "comments: true, forbidfloat: given.forbidfloat});\n      if (answer.status === 'blank') return {state"),
    'comments-always-allowed-grade': ("comments: given.comments, forbidfloat: given.forbidfloat});\n      if (answer.status === 'blank') return {status", "comments: true, forbidfloat: given.forbidfloat});\n      if (answer.status === 'blank') return {status"),
    'model-answer-without-comments': ("{insertstars: o.insertstars, comments: true});\n      if (result.status !== 'admitted') throw authorFault", "{insertstars: o.insertstars, comments: o.comments});\n      if (result.status !== 'admitted') throw authorFault"),
    'model-answer-fault-is-the-learners': ("throw authorFault('The model answer", "throw new Error('The model answer"),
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
    'last-line-form-not-compared': ("'ATEqualComAss(' + strip + '(last(' + lines('ctm_s') + ')),' + strip + '(last(' + lines('ctm_t') + ')))'", "'ATEqualComAss(' + strip + '(last(' + lines('ctm_t') + ')),' + strip + '(last(' + lines('ctm_t') + ')))'"),
    'last-line-unknown-value-is-lenient': ("value === false ? 'none' : 'form'; }", "value === false ? 'none' : 'equiv'; }"),
    'last-line-true-is-none': ("value === 'form' ? value : value === false ? 'none' : 'form'", "value === 'form' ? value : value !== true ? 'none' : 'form'"),
    'last-line-comments-count': ("strip + '(last(' + lines('ctm_s') + ')),' + strip + '(last(' + lines('ctm_t') + ')))'", "strip + '(last(ctm_s)),' + strip + '(last(' + lines('ctm_t') + ')))'"),
    'comments-not-ignored': ("ignoreComments: true", "ignoreComments: false"),
    'invalid-answers-are-graded': ("if (!checked.valid) return {status: 'invalid'", "if (false) return {status: 'invalid'"),
    'result-not-checked': ("const passed = value.valid === true && value.result === 'true' &&", "const passed = value.valid === true &&"),
    'last-line-comments-count': 'the grade of a cell always runs with ignoreComments, which has taken the comments out of both arguments before the last line is read',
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
    'fault-of-the-test-throws': ("if (value.internal) return {status: 'graded', passed: false, score: 0, valid: true, input: checked, argument: '', note: '', steps: null, last: null, ungraded: true, message: UNGRADED};", "if (value.internal) throw Object.assign(new Error('x'), {kind: 'runtime', code: 'equiv-internal'});"),
    'fault-of-the-test-is-a-mark': ("if (value.internal) return {status: 'graded', passed: false, score: 0,", "if (value.internal) return {status: 'graded', passed: true, score: 1,"),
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
    'validity-not-checked': 'ATEquiv returns result true only together with valid true (every early return of it is [false, false, ...])',
}


def run(command):
    return subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=900)


def main(names):
    original = TARGET.read_bytes()
    text = original.decode()
    results = {}
    try:
        for name in names or MUTANTS:
            pairs = MUTANTS[name] if isinstance(MUTANTS[name], list) else [MUTANTS[name]]
            counts = [text.count(old) for old, _ in pairs]
            if any(count != 1 for count in counts):
                print(f'{name}: the text to change occurs {counts} times; the mutant is out of date')
                results[name] = 'stale'
                continue
            mutated = text
            for old, new in pairs:
                mutated = mutated.replace(old, new)
            TARGET.write_text(mutated)
            killed = None
            for command in TESTS:
                if run(command).returncode != 0:
                    killed = command[1].rsplit('/', 1)[-1]
                    break
            results[name] = killed or 'SURVIVED'
            print(f'{name}: {"killed by " + killed if killed else "SURVIVED"}', flush=True)
    finally:
        TARGET.write_bytes(original)
    survivors = [n for n, r in results.items() if r == 'SURVIVED' and n not in EQUIVALENT]
    stale = [n for n, r in results.items() if r == 'stale']
    print(f'{len(results)} mutants: {sum(1 for r in results.values() if r not in ("SURVIVED", "stale"))} killed, {len(survivors)} survived, {len(stale)} stale')
    return 1 if survivors or stale else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
