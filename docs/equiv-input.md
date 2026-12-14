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

A line is an expression of the CAS, never a text: a function that makes a text (`ascii(65)` is `"A"`, `concat`, `printf`, `tex`, `sconcat`,
`sdowncase`, ...) is refused in a line, whatever the input says about comments, and a line that is a text after the CAS has evaluated it is refused too (the
program that checks the lines looks for texts in the value of every line that is not a comment). A comment is the quoted text that the input allows, and nothing else.
The messages that STACK sends for a line are typeset only when they are a formula (a lone backslash or braces that do not match are not).

At most 200 lines, 32768 characters in all, no control characters. A comment is at most 200 characters of letters, digits, spaces and
`. , ; : ! ? ' ( ) [ ] + - = * / @`. The text of a line is never part of a program: see the data flow.

## Data flow

```
learner's lines
  -> shared admission (ctm-checkers, admission.js: admitEquiv)          the same file in every consumer; refuses what is not an expression
  -> equiv-engine.js: lineSource() from the admitted tree, one Maxima list, one quoted string (eval_string)
  -> Maxima (runtime-v4 with STACK's own library)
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
and `grade`. Differences from a STACK response tree: one node, `ATEquiv` or `ATEquivFirst`, and, unless the cell says `final=none`
or `final=equiv`, a check that the last line is the last line of the model answer in form (STACK's `ATEqualComAss`: the same expression up to the order of
terms and factors, of the operands of `and`/`or` and of the sides of an equation); the score is 0 or 1.

An argument is more than its result, so a cell asks for one by default. When the model answer has two lines that are not comments or more:

* the first line of the answer must be the model answer's first line (`ATEquivFirst`, STACK's own test, in place of `ATEquiv`; a wrong first line is marked on
  the line, "You have used the wrong first line in your argument!"), and
* the answer must have at least two lines that are not comments (`minlines`; a shorter answer is a valid answer that gets no marks, and says so), and
* the last line must be the model answer's last line **in form**, not only equivalent to it (`final`, below).

A line that has the form of a line before it, the line just before it or an earlier one (the same line in another order of terms or factors, with the sides of an
equation turned, with the operands of `and`/`or` in another order, with an inequality turned the other way), is that line written again and does not count toward
`minlines`: an argument cannot be made as long as the cell asks by writing a line again, next to itself or later (`A`, `B`, `A`, `B` has two lines that count). Only the
lines that count are counted: an argument that comes back to an earlier line is not refused for that, and has full marks when the lines that count are as many as the
cell asks for and every step and the last line are right. Only the exact restatements are caught, up to the order of terms and factors, the sides, the plus/minus and
the direction of an inequality: a rewrite that changes the line in a trivial way (`+0`, `4/2` for `2`, `1*x` for `x`, `x=2 or false`) is another line, and counts as a
step. (A cell that needs a particular step asks for it with a model answer that has the step and `firstline`, or with a test of its own.)
With `firstline=false` (the cell lets an argument start anywhere) and `final=form` (the default), an argument that already starts with the form of the model answer's
last line, the result, is not an argument of the exercise either: it gets no marks and the message says that it starts with the result. With `final=equiv` or
`final=none` this check is not made: such a cell does not ask for the form of the last line, and an argument that starts at the model answer's last line and comes
to another equivalent line (the reverse chain `x^2+2*x+1`, `=(x+1)^2` against the model answer `(x+1)^2`, `=x^2+2*x+1`; `x=3 or x=-3`, `x^2=9` against `x^2=9`,
`x=3 or x=-3`) is graded as any other argument of equivalent lines: it has the lines that it asks for. (A cell that asks for the model answer's own first line
with `firstline`, the default for a model answer of two lines or more, cannot start at the result.) The verdict of such an answer has `short: true` and a `reason`: `few` (fewer
lines than `minlines`), `repeat` (lines that only repeat a line before them) or `start` (the argument starts with the result); the widget has a message for each.
A model answer is read in the same way: a build stops for a model answer with lines that repeat, see "The model answer at the build".

The check of the last line is by form because the first line of a correct argument is equivalent to its last: with every check by equivalence, an answer that
writes the given first line again (`x^2-5*x+6=0` twice), or rewrites it once without solving anything (`2*x+3=7`, `7=2*x+3`), has full marks. By form, those answers
are valid arguments that do not come to the model answer, and get no marks: the verdict of the grade has `last: false`. `x=3 or x=2` still ends the argument of the model
answer `x=2 or x=3`. The option `final` has three values: `form` (the default; `true` is the same), `equiv` (the last line is equivalent to the model answer's last
line, which a restated first line is: only for a cell that checks something else as well) and `none` (not checked; `false` is the same). Another value is `form`.
A model answer of one line asks for form too (`x=2` is not `x=1+1` until the cell says `final=equiv`).

What the form of a last line leaves out, so that the same answer written in another notation is the same line: the plus/minus written out (`x=+-2` is `x=2 or x=-2`,
`x=+-sqrt(2)` is `x=sqrt(2) or x=-sqrt(2)`, in both directions), and every inequality turned one way (`2<x` is `x>2`, `2<=x` is `x>=2`, also inside `and` and `or`:
`2<x and x<5` is `x>2 and x<5`). What stays a difference of form, because it is another way of writing a number and not the same way turned round: a decimal and a
fraction (`0.5` is not `1/2`), a power and a root (`2^(1/2)` is not `sqrt(2)`). The message of an answer whose last line is not in the form of the exercise says that the
form matters and gives these two examples; a cell that accepts every equivalent result says `final=equiv`.

One step from the first line to the result has full marks: an answer of the given line and the model answer's last line, when STACK's `ATEquiv` takes the step, is a
complete argument, as it is for STACK (`minlines` counts the lines, it does not ask for more steps than the exercise needs). A cell that asks for a particular
step asks for it with a model answer that has the step and `firstline` (the first line), or with a test of the author's own.

The author turns the first off with `firstline=false` and sets the second with `minlines=0` (or another number, 0 to 20). `allowempty` is not an option of a cell: an
empty answer is not graded, and the build stops if a cell asks for it. A model answer of one line asks for
neither of these two. (A cell that did not say asked for neither before this check was added: a one-line answer, the result alone, had full marks.) The options of the
cell are only read by the cell: a STACK question of a card has its own response tree and its own options.

The lines that count are found by the program `formProgram` of the engine: it compares each line with every line that counts before it, by form, with the same normalisation as the
last line. A comparison that fails (the comparison of STACK raises an error for a line) is read as "the same line", so that a line that cannot be compared is not a step.

If STACK's answer test itself fails on an answer that the input admitted (a fault of the test, not of the lines), the answer has no marks and the cell says
that it could not be graded; the worker is not harmed.

## The model answer at the build

A model answer that no learner could answer in full is an author's error, and a build says so:

* a **card** (`type: equiv`): the model answer is validated as input of the input (its lines, the kind of reasoning, STACK's own validation: a system of equations as lists
  is not an argument, a chain that mixes an expression chain and an equation chain is not one) before the response tree is run on it. The answer test `Equiv` or `EquivFirst`
  must give the model answer full marks, as for every input. The build stops with the line and STACK's message.
* a **cell** of math-exercise: `native/equiv-build-check.mjs`, run with node by the Lua filter once per page, starts one Maxima session and, for every cell, validates the
  model answer as the cell's input and grades it against itself (`selfCheck` of the engine, with the options of the cell): it must have full marks. The build stops with the
  name of the cell and the reason: STACK does not take the model answer as input (the line and the message), it has fewer lines that count than `minlines`, it starts with its own
  last line under `firstline=false` and `final=form`, a step does not follow (STACK's `ATEquiv`), or its last line is not its own last line in form. Without node 20 or later the build stops
  with a message that says so (`MATH_EXERCISE_NODE` names the node to use); a build that cannot check a model answer is not a build that has checked it.
  The check costs about 15 seconds for the first cell of a page (the start of the Maxima session) and about 3 to 4 seconds for each further cell (six cells took 36 seconds).

| Part | Where it comes from |
|---|---|
| widget, its messages and styles | ctm-libs (`ctm.equiv.use()`), pinned in `.github/pins.json` |
| line admission | ctm-checkers (`ctm-checkers-stack.js`) |
| engine, worker, client (`equiv-engine.js`, `equiv-worker.js`, `equiv-client.js`), English messages of STACK (`equiv-language.json`) | this extension, files of `native/`; the Lua filter of math-exercise registers them with `native/equiv-assets.lua` (which also returns the folder of the runtime package for the build check) |
| the check of the model answers at the build | this extension, `native/equiv-build-check.mjs` (node, `NodeMaximaSession`) |
| runtime package | the staged runtime-v4: `CTM_STACK_NATIVE_PACKAGE`, else `_ctm-stack-native` in the project, else `native/runtime-v4` of this extension (`stage-native.py --download --output _ctm-stack-native`); `native/runtime-resources.py` lists its files and hash |

The page serves the runtime from its own folder (`site_libs`); the worker checks every file against the hash in `package.json` and
that file against the hash the page was built with. Nothing is fetched from another origin, so the page works offline once it is loaded.

## Size and loading

| | |
|---|---|
| staged package | about 47 MB, 79 runtime assets and 77 STACK files (1.1 MB) |
| `maxima.wasm` | 21.6 MB, about 3.7 MB gzipped |
| what a page downloads at the first check | about 26 MB uncompressed (the runtime files that the page serves), about 4 MB when the server compresses (gzip or brotli) |
| start of a Maxima heap | about 13 s in Node on a development machine; a browser is of the same order the first time and faster from the cache |

The runtime is requested when the first line is checked (not when the page loads), by one worker; the worker is released after two
minutes without a request, and a failure replaces it. The 4 MB assumes a server that compresses what it sends: GitHub Pages and the usual web servers do,
a plain file share or `python -m http.server` do not, and then a learner downloads the 26 MB. For an exam, serve the site from a server that compresses (and
open the page once before the exam so that the browser has the runtime in its cache); the page does not need the network after that. A page with a
STACK card and an equivalence cell carries the runtime twice in `site_libs` (the dependency of the card and the dependency of the cell, `ctm-stack-equiv-<version>`,
have their own names) and downloads the copy that the first check uses; keep the two on separate pages where the size matters. A page with no equivalence cell carries none of these files in its dependency list;
`tests/browser/equiv.spec.mjs` of math-exercise checks that no request for them is made there.

## Differences from STACK

* A comment is limited to the character set above (STACK sends any text to the typesetter as it is).
* `let` needs `name = value`, also after a leading `=` (`= let x=1` is refused, as STACK refuses it); `a:3`, `?`, a string with an odd number of quotes and
  control characters are refused.
* A tab inside a line (not the white space that is trimmed at its ends) is refused, between the parts of an expression too (`x<TAB>+1`, `=<TAB>3x`; the message is the shared admission's "CAS commands may not
  contain the following characters: \t"). STACK reads a tab as white space: it admits `x<TAB>+1` with every `insertstars` value and `=<TAB>3x` with the values 3 to 7. This
  is an accepted refusal (it errs on the side of refusing), and every other input of the shared admission refuses a tab in the same way. It is not changed here.
* A text in quotes is a comment, and a comment is a line of its own: inside an expression (`x+"ab"=0`) it is refused, where STACK accepts it and cannot
  grade it. A number in scientific notation (`1e10`, `2.5E-3`) is refused with STACK's own `displaysci` message.
* The lines that the shared admission accepts and STACK refuses, the only ones (`tests/native/test_php_parity_equiv.py` asserts the direction): with `insertstars` 5,
  an operator word without its right-hand side (`x and`, read as `x*and`; the same for every input of the shared admission). The power of a trigonometric
  function (`cos^2 x`) is refused, as STACK refuses it. Everything else that STACK refuses is refused here.
* The widget says when the lines are checked: when the learner asks for the check (a card: Validate or Check; a cell: Check), not while typing.
* The check of the last line against the model answer in math-exercise (`final`, by form unless the cell says otherwise) has no counterpart in a STACK response tree.
* A comment breaks the chain for STACK's own tests: `ATEquiv` gives false for an argument that has one (STACK's documentation of the input
  says that comments stop automatic marking). A card shows what STACK shows. A math-exercise cell grades the lines that are not comments
  and shows them in the argument it gives back.
* Messages of the validators are English in math-exercise cells (`equiv-language.json`); the widget's own labels and the words for the
  logical signs (`and`, `or`, ...) follow the page language (English, German, Norwegian).
* Where STACK's PHP admission differs from the shared admission (`docs/shared-admission.md` of ctm-checkers), the shared one is used.
