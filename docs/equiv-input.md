# Equivalence reasoning input (`equiv`)

STACK's equivalence reasoning input (`stack_equiv_input`) lets a learner write an argument line by line, each line a step, and shows
for every step whether it is equivalent to the one before. This note describes how the native engine and the pages that use it
(a STACK card of this extension, an `equiv` cell of math-exercise) check and grade it, where the runtime comes from in each, and what it costs to load.

## What the learner can write

One step on each line; blank lines are dropped.

| Line | Meaning |
|---|---|
| `x^2-1=0` | an expression or an equation |
| `= (x-1)*(x+1)` | a step that leaves the left side out: the line is a rewrite of the line before it |
| `let a=2` | gives a value to a variable |
| `"factorise the left side"` | a comment, only when the input has the option `comments` |
| `x=+-2` | plus or minus, on these lines only |

At most 200 lines, 32768 characters in all, no control characters. A comment is at most 200 characters of letters, digits, spaces and
`. , ; : ! ? ' ( ) [ ] + - = * / @`. The text of a line is never part of a program: see the data flow.

## Data flow

```
learner's lines
  -> shared admission (ctm-checkers, admission.js: admitEquiv)          the same file in every consumer; refuses what is not an expression
  -> equiv-engine.js: lineSource() from the admitted tree, one Maxima list, one quoted string (eval_string)
  -> Maxima (runtime-v3 with STACK's own library)
        per line   stack_validate_typeless([line], ..., Equiv = true)    one message list per line
        the list   stack_validate_typeless([list], ..., Equiv = false)
        argument   stack_eval_equiv_arg(list, showlogic, showdomain)     signs and domains, as TeX rows
        reasoning  stack_eval_arg_validationp(list)                      false: expressions and equations are mixed
        first line ATEqualComAss(first line, teacher's first line)       with the option firstline
  -> equiv-engine.js decode(): lines [{state, tex, symbol, domain, message}], messages, display
  -> the input widget (ctm-libs: ui/ctm-equiv-input.js) shows each line with its check
grade: ATEquiv (ATEquivFirst with firstline) on the answer and the model answer, as STACK's response tree calls it
```

* **Admission first.** Lisp (`:lisp`, `?name`), assignments (`a:3`), a second statement (`;`), a string with a quote in it, backticks, `@` outside
  a comment, deep or long text and control characters are refused before anything reaches Maxima, with a message on the line.
  The admission is the one that every input uses (`docs/shared-admission.md` of ctm-checkers); only the line kinds above are new.
* **One quoted string.** `validationProgram` and `gradeProgram` take the learner's list as one Maxima string (`eval_string("...")`,
  quote and backslash escaped). Nothing else of a program is made from learner text. The options of the input (`assume_pos`,
  `assume_real`, `calculus`, the number of variables to check) are written as `true`/`false` and a whole number, whatever the page sent.
* **No state between answers.** The options are local variables of the block that checks one answer, assigned after the model answer
  has been evaluated; `simp` is false for the answer. A check that sets `assume_pos` leaves nothing for the next one
  (`tests/native/test_equiv_input.py`, `tests/native/equiv-session.test.mjs`).
* **Verdicts are text.** TeX that Maxima returns is shown only inside the bounded TeX vocabulary of `feedback.js` (`safeMath`: no
  macro definitions, packages, links or HTML helpers, no `$` or display delimiters of its own) and only as TeX text for the page's
  typesetter; messages and comments are set as text. The widget never builds markup from them.
* **A wrong step is not an invalid input.** As in STACK, an input is invalid when a line is not an expression, when the list is not
  fit for the check (`Equiv_Illegal_*`, floats, a missing assignment), when expressions and equations are mixed, or when the first line is
  not the teacher's (`firstline`). A step that is not an equivalence is a valid answer that is marked down: the argument is shown with a
  red arrow where it breaks.

## Cards (`type: equiv` in a STACK question)

The input is `<input><type>equiv</type>` with the options `comments`, `firstline`, `hideequiv`, `hidedomain`, `assume_pos`,
`assume_real`, `calculus`, `allowempty`, `checkvars`, `align`, `monospace`, `hideanswer`, `nounits`; `consolidatesubscripts` and
`manualgraded` stop the build. The answer test `Equiv` or `EquivFirst` of a response tree grades it (STACK's own `atequiv.mac`), and its
feedback, the argument as TeX, is shown as display math. The card loads the widget and its messages (`ctm.equiv.use()` of ctm-libs)
only on a page that has such an input.

## math-exercise (`::: {.equiv #id}`)

math-exercise has no Maxima of its own. A page with an equivalence reasoning cell loads the same runtime package as the cards (nothing for
a page without one) and runs the same engine in `native/equiv-worker.js`, a sealed worker with three typed requests, `init`, `validate`
and `grade`. Differences from a STACK response tree: one node, `ATEquiv` or `ATEquivFirst`, and, unless the cell says `final=false`,
a check that the last line is equivalent to the last line of the model answer; the score is 0 or 1.

| Part | Where it comes from |
|---|---|
| widget, its messages and styles | ctm-libs (`ctm.equiv.use()`), pinned in `.github/pins.json` |
| line admission | ctm-checkers (`ctm-checkers-stack.js`) |
| engine, worker, client (`equiv-engine.js`, `equiv-worker.js`, `equiv-client.js`), English messages of STACK (`equiv-language.json`) | this extension, files of `native/`; the Lua filter of math-exercise registers them with `native/equiv-assets.lua` |
| runtime package | the staged runtime-v3: `CTM_STACK_NATIVE_PACKAGE`, else `_ctm-stack-native` in the project, else `native/runtime-v3` of this extension (`stage-native.py --download --output _ctm-stack-native`); `native/runtime-resources.py` lists its files and hash |

The page serves the runtime from its own folder (`site_libs`); the worker checks every file against the hash in `package.json` and
that file against the hash the page was built with. Nothing is fetched from another origin, so the page works offline once it is loaded.

## Size and loading

| | |
|---|---|
| staged package | about 43 MB, 79 runtime assets and 77 STACK files (1.1 MB) |
| `maxima.wasm` | 20.6 MB, about 3.6 MB gzipped |
| start of a Maxima heap | about 13 s in Node on a development machine; a browser is of the same order the first time and faster from the cache |

The runtime is requested when the first line is checked (not when the page loads), by one worker; the worker is released after two
minutes without a request, and a failure replaces it. A page with no equivalence cell carries none of these files in its dependency list;
`tests/browser/equiv.spec.mjs` of math-exercise checks that no request for them is made there.

## Differences from STACK

* A comment is limited to the character set above (STACK sends any text to the typesetter as it is).
* `let` needs `name = value`; `a:3`, `?`, a string with an odd number of quotes and control characters are refused.
* The check of the last line against the model answer in math-exercise (`final`) has no counterpart in a STACK response tree.
* A comment breaks the chain for STACK's own tests: `ATEquiv` gives false for an argument that has one (STACK's documentation of the input
  says that comments stop automatic marking). A card shows what STACK shows. A math-exercise cell grades the lines that are not comments
  and shows them in the argument it gives back.
* Messages of the validators are English in math-exercise cells (`equiv-language.json`); the widget's own labels and the words for the
  logical signs (`and`, `or`, ...) follow the page language (English, German, Norwegian).
* Where STACK's PHP admission differs from the shared admission (`docs/shared-admission.md` of ctm-checkers), the shared one is used.
