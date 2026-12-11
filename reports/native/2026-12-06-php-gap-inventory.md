# STACK PHP behaviour vs the ctm-stack native reimplementation: gap inventory

> **Review round of batch 7 (field `after_batch7b` of the JSON; ctm-stack `bcb0360505bc9c49b46385ef53fc71ccfe79ae39`, ctm-checkers `1b88c70eea8f6f3497314d597cc8e1b4164bedd6`, STACK pin `33383047af39c204bf4442802a058f8b918b2b1b`).** The round changed how the engine reads results, how it answers a learner's text that makes the runtime fail, how it runs the statements of feedback variables, how it reads the strings of an answer and a free text. All 2691 questions were measured again at seed 1: **2511 build, 2445 run, 2407 pass, the same as `after_batch7`, and the state of every question is the same**: no question that passed in an earlier column (`after_batch2` to `after_batch7`) is lost and none is gained. The free text now needs `manualgraded:false` to build (it is graded by hand by default); no question that builds has a free text input (the questions of the corpus that have one are refused for other reasons, such as `ascii`, `extractor` and `commonstring` blocks, or an explicit `manualgraded:true`), so no question moved from pass to not built. Eleven questions were reported as "Concurrent trusted Maxima calls are not supported", which is what a shared session says after the question before it timed out (nine of them pass, 43.1.2.6 and 43.1.4.4 do not pass in any column): they were measured again on a fresh session and the recorded rows are those. Two questions time out by themselves, 3.5.2.7 (the driver's 150 s) and 5.2.6 (the Maxima limit); both failed their own tests after batch 6f and neither passes in any column.
>
> **Follow-up (batch 7, branch `feature/stack-php-parity-7`; field `after_batch7` of the JSON).** The 104 own-test failures, the "Maxima could not evaluate" errors, the teacher-vector refusals and the response-tree faults that batch 6 left (191 questions that build and do not pass) were sorted by root cause, the causes fixed in the order of the questions they affect, and the inputs `freetext`, `singlechar`, `textarea`, `notes` and `varmatrix` and `texput` were added (`docs/native-authoring.qmd`, "Text and list inputs, `texput` and the tolerance of feedback variables"). Re-measured by `scripts/measure/` on all 2691 questions at seed 1: **2511 build (batch 6f: 2493), 2445 run (2406), 2407 pass (2302)**; every one of the 2302 that passed after batch 6f (and after batch 5, 6, 6b to 6e) passes now (`after_batch7.lost_from_baseline` is 0 for each earlier field), and 105 more pass (build +18, run +41; none stops building). Two questions that ran before and failed an own test stop at the 150 s limit now (3.5.2.7, 5.2.6): their test inputs are now admitted and ask Maxima for a result that does not return in time; they did not pass before either. The engine of the measurement is ctm-stack `320c93de39fa2874b236b63347f10dd66d40ee48` (the `native/` of that commit) with ctm-checkers `bea1558fe579c63ed014adbe4e6b3e419ed7726d`; native code changed only as described next. A second run of 22 questions (the ones that use the new inputs, and the ones that the first run had cut off: a calculation that timed out in the same session left the driver in a state that refused the next calls: "Concurrent trusted Maxima calls are not supported", a fault of the measurement script, not of a question) was made on the engine as committed, and its rows replace the first ones. The one change of `native/` between the two runs is that the byte length of a free text is counted with `TextEncoder` and not with `Buffer` (the page's worker has no `Buffer`; the browser test found it; Node gives the same lengths).
>
> What fixed the 105 (first error after batch 6f):
>
> | root cause | questions | what was done |
> |---|---|---|
> | the learner's answer was refused or read differently: relations (`<`, `>`, `<=`, `>=`, `#`), `!`, strings, calls of names of up to two characters, the apostrophe message; test inputs and teacher answers written with `ev(x, simp:true)`; the own tests then differed | 69 | the opt-in `extended` mode of the shared admission (ctm-checkers), `learnerSource` for the new node kinds (`compare`, `postfix`, `string`, vetted calls), `ev` flags of the form `name:value` are bindings of the flag and not writes, the text of a test input keeps the `%` of a constant that a question variable has the name of; the default boundary is unchanged and the new grammar is compared with PHP over 31 texts |
> | the teacher's answer scores below 1 on a tree (9.4.6 to 9.4.11 asks 2 significant figures of a full-precision model answer, 5.1.1.6, 3.1.1.4, ...): a CTM approval gate, not a behaviour of STACK | 11 | when the question's own XML tests pass, the shortfall is a build warning; with no test of its own the gate stays |
> | a statement of the feedback variables fails at run time (`apply` of a `true` where a list was expected, `args` of an atom, ...): the whole grade was aborted | 9 | each statement is recorded and the tree goes on; a fault of the runtime still stops it |
> | `texput(deltax, "\\delta x")` and the like | 7 | accepted as a statement of the variables only, the text through the TeX refusal of author text, undone with the program (isolation test) |
> | the five new input kinds | 5 | see the docs |
> | a wrong-answer probe (0 or 1) that the question's own tree cannot evaluate refused the build | 4 | a build warning |
>
> What is left: 104 questions that build and do not pass, and 180 that do not build. The 104, by cause:
>
> | root cause | questions | a defect of the native engine? |
> |---|---|---|
> | `plot(...)` (and `draw`) in the text or the variables: the runtime has no gnuplot ("CTM plotting unavailable; use JSXGraph") | 47 | by design |
> | an own test whose tree does not fire (no answer note at all): the printed value of a computed test input loses its trailing zeros, so a "decimal places" or "significant figures" message follows that a seed-dependent value triggers (14.2.1.7, 36.1.4.3, 36.1.6.1, 36.1.6.2, 36.1.5.3, 37.2.3.1, 37.3.2.1, 43.1.2.6, 43.2.1.1, 6.1.2.3, 6.2.2.2, 8.0.12, 9.3.4.6 (a boolean input given a value that is not `true` or `false`), ...); about 17 of them pass at seed 2 or 3 | 23 | no: the same texts are produced by the PHP classes for the same value |
> | an own test that a random draw at seed 1 makes degenerate (`n: rand(35)` draws 0 so that two different answers are equal, `3x(3x-3)` is not fully factored, ...) or whose expected note differs | 12 | no (the tests do not cover the draw) |
> | `load("simplification/stopex")`, `load("orthopoly")`, `ode2`: share files that the runtime does not have | 5 | by design |
> | the matrix teacher is beyond the shape bound (16 x 16, 64 cells) | 3 | bound of the engine |
> | Maxima timeout (43.1.4.4, 5.2.6, 3.5.2.7) or an incomplete result (8.0.24, 8.0.25, Set_Interval_1) | 6 | open |
> | the PythonChecker bytes bound | 2 | bound of the engine |
> | the expected answer note ends with `)` (AlgMap-2.4, AlgMap-8.3): the comparison of the PHP treats that as "any note may follow", and the note that is expected is then not found | 2 | no: the port of `test_answer_note` fails the same |
> | `CR-Diff-04-product-2.b`, `CR-Diff-08-parametrical-1.c`: a tree faults in the node (`integrate: variable must not be a number`, an array operator) | 2 | open |
> | `37.2.3.6`: a teacher's answer below 1 and no test of its own | 1 | gate kept |
> | `Notes`: its own test expects `NULL` and a tree reads a notes input | 1 | open |
>
> The 180 that do not build, by the first refusal: 33 `stack_include`, 29 units input or unit declarations, 23 CASText blocks (`javascript`, `ascii`, `extractor`, a `hint` in a text), 19 `parsons`, 14 questions with duplicate or dangling names (a broken export), 9 `equiv`, 9 `allowempty` on an algebraic input, 7 `stack_linear_algebra_declare`, 6 `validator`, 6 `manualgraded` (a switch of Moodle's attempt behaviour, refused on purpose), 6 written names that the runtime reserves (`sf`, `save`, `af`), 4 `#pm#`, 3 `simp` and 13 others, one each. Not done in batch 7: the leftover parsing details of the first list (`e`/`%e` leniency in a student answer, the `at` noun, the left grouping of a product, the decimals option); no question that remains was traced to them.
>
> `teacher-answer-clash` of the supplement is a deliberate refusal case of ctm-checkers, not a defect. The table of section 6.1 is the first measurement's and is not rewritten: dropdown, checkbox, radio and boolean (batch 5) and freetext, singlechar, textarea, notes and varmatrix (batch 7) are supported now.

> **Follow-up (batch 1, branch `feature/stack-php-parity-1`).** The measurement below was taken at ctm-stack `eaff656`. Batch 1 closes the silent differences of section 4 items for per-tree input gating, display options (not `decimals` `,` and `scientificnotation` `E`, which the build refuses), empty inputs, `syntaxhint`, `[[BASIC-*]]` forbidden words, XML test expectations, `showvalidation`/`mustverify`, untranslated messages, `hideanswer` (accepted) and embedded files; `foreach` is refused early with its name. Re-measured with the same method on the 634 questions that ran (533) or diverged at runtime (101), at seed 1:
>
> | | before | after |
> |---|---|---|
> | of the 533 that ran, still run | - | 533 (an earlier run of this branch had lost 2 that stopped on embedded file names with `^` or `..`, and a review change then made HELM 1.3.3.2 fail its own test 3 until computed test inputs were written as STACK writes them, `unary_minus_sort`; all three run again) |
> | of the 101 that diverged at runtime, now pass | 0 | 50 (their XML tests failed under the earlier comparison: empty or -1 expectations, penalty defaults, rounding) |
> | previously blocked, now run (only gate was a question option, `syntaxattribute` 1 or `showvalidation` 2) | 0 | 31 of 33 (one refused for `decimals` `,`, one fails its XML test on an input it reports as not numerical) |
>
> After the review of this batch: forbidden words now include the operators `(` `)` `[` `]` `{` `}` and `,` (HELM 1.3.3.2 and 1.3.3.3 forbid `(` and `)`; both still run), a test whose inputs are all empty and whose expected notes are all NULL does not pass (no corpus question has one), the question penalty and expected penalties near a third are fixed as STACK does (no corpus question has one), an SVG file is parsed and checked by namespace and element (79 of the 80 corpus questions with an SVG file are accepted; the one refused holds a `foreignObject`, as before), and two files of one name with different contents stop the build (none in the corpus).
>
> The 51 divergences that remain are not closed by batch 1 (38 XML-test failures of other causes, 8 "Maxima could not evaluate the question program", 2 teacher vectors, 3 others).

> **Follow-up (batch 4, branch `feature/stack-php-parity-4`; field `after_batch4` of the JSON).** Re-measured by `scripts/measure/` on all 2691 questions at seed 1: 1986 build (batch 3: 1358), 1947 run (1289), 1866 pass their own tests (1223); all 1223 that passed after batch 3 pass now (`after_batch4.lost_from_baseline` is 0; every question record carries `after_batch4` with `build`, `run`, `pass`, first `error`). Teacher code is compiled in Maxima as written (reassignment, function definitions, lambdas, calls through bound names, `ev` with flags and substitutions, `ordergreat`/`orderless`/`assume`/`declare`, `maplist` and callbacks) with the security checks done at run time and the orderings, context facts and hashed arrays of a question removed again after each evaluation (`tests/native/author-isolation.test.mjs`); PRT `feedbackstyle` 0 to 3 is imported. A first measurement of this branch gave 1986 / 1765 / 1667; the 221 questions that built and did not run were mostly programs with more than one `local(...)`, review snapshots that needed an input's value and numerical inputs with constants, fixed in the second half of the batch (functions of the question and of each tree in one `local(...)`, tolerant review snapshot, numerical inputs, `e` and `i` as binders). The 705 questions that still do not build are mostly JSXGraph in feedback (about 48), `stack_include` (24), LaTeX blocks that need evaluation, unsupported input types and options, and unsupported CASText blocks. Of the 2691 questions, 120 build and do not pass: 81 fail their own tests, 14 stop with "Maxima could not evaluate the question program", 8 fail the teacher-vector check, the rest are matrix bounds, response-tree faults and incomplete results; these are not analysed further here. A comparison of the acceptance of 2678 distinct question and feedback variable texts with the PHP check: both accept 2569, both refuse 75, PHP accepts and the engine refuses 34, the engine accepts and PHP refuses 0.

> **Follow-up (batch 5, branch `feature/stack-php-parity-5`; field `after_batch5` of the JSON).** Choice inputs, the numerical option set and `insertstars` 0 to 7 were added; re-measured on all 2691 questions at seed 1: **2320 build (batch 4b: 1986), 2231 run (1947), 2129 pass (1866)**; 334 more build, 263 more pass, and none of the 1866 that passed before is lost. Newly passing by the first gap of the old inventory: `IN-TYPE:dropdown` 92 of 127 blocked, `IN-TYPE:checkbox` 30 of 48, `IN-TYPE:boolean` 27 of 35, `IN-TYPE:radio` 13 of 16, `IN-OPT:mindp` 37 of 59, `IN-OPT:maxdp` 9 of 9, `IN-OPT:minsf` 4 of 6, `IN-OPT:rationalnum` 2 of 2, `IN:insertstars=5` 10 of 27, `=2` 5 of 7, `=3` 3 of 12; the rest of the gain comes from questions whose first gap was an input kind and whose next gaps were already closed (the table by first gap is in the JSON). 102 built questions run but fail their own tests and 89 stop in Maxima or at build; the first errors are the same families as before (a program that Maxima cannot evaluate, JSXGraph blocks outside the subset, `\begin` environments in LaTeX blocks, a teacher vector that does not score 1 on every tree). Known engine gaps in the choice corpus: `ev(..., simp)` with a local `simp`, a partial-credit teacher vector, and a teacher answer that is a list holding booleans. Not done in this batch: `allowwords`, `prt node names`, the units input and the trig-power star filter (025). The per-question rows carry `after_batch5` (`build`, `run`, `pass`, first `error`).

> **Follow-up (batch 6, branch `feature/stack-php-parity-6`; field `after_batch6` of the JSON).** Boards outside the question text, evaluation flags and simp writes in `{@expr, flags@}`, response trees whose first node is not named 0, the CASText blocks `facts`, `lang`, `hint` and `todo`, and the input option `allowwords` were added (`docs/native-authoring.qmd`, "CASText and trees (STACK PHP parity, batch 6)"); `not`, `and` and `or` evaluate in teacher code (they were logic nouns everywhere), `lsum` binds its variable, and an undefined function call no longer blocks a later `ordergreat` in the same worker. Re-measured on all 2691 questions at seed 1 at ctm-stack `08995f4` and ctm-checkers `bae97e0` (the engine commits are in `after_batch6.engine`): **2493 build (batch 5: 2320), 2406 run (2231), 2302 pass (2129)**; 173 more build, 175 more run, 173 more pass, and none of the 2129 that passed before is lost. Newly passing by the first error that they had after batch 5: JSXGraph blocks outside the question text 50, evaluation flags in `{@..@}` 36, `[[facts]]` 24, node names (first node not named 0, or an unreachable node) 31, nested writes and definitions in CASText 8, `allowwords` 7, a program that Maxima could not evaluate 8 (7 were the `not` in `sublist(l, lambda([e], not(e)))` and one was `lsum(i,i,L)`), the rest XML-test failures that the same changes fixed. The first measurement of this batch lost three questions: two (HELM 18.1.1.5 and 18.1.1.7) because the previous question of the same worker, newly able to build, left the property `noun` on `x` (`stack_dispvalue(x(y+1))`) and the guard of `ordergreat(x,y,u)` read that as a defined symbol; one (the library example `zero-product.xml`) because its test input `a=0 or b=0` evaluated to `false` once `or` stopped being a logic noun: test inputs keep the logic nouns (a deviation, kept). Both are fixed and the whole measurement was repeated. The JSXGraph question table of `native/jsxgraph.qmd` (44 questions of STACK's JSXGraph examples): 21 build (12), 20 of them pass all their own tests (12). `tests/native/parity.py` (35 corpus questions, Maxima 33 of 35): unchanged. 198 questions still stop the build (33 `stack_include`/`stack_unit_*` calls, 11 `[[include]]` blocks, 7 `texput`, 6 `stack_line`, the units, `parsons` and other input types, `define`, `textdownload`); 191 build and do not pass (104 own-test failures, 51 Maxima could not evaluate, of which most call `plot()`, which the native engine does not have). Not done in this batch: the units input, `[[include]]`, `ascii`, `extractor`, `filter`, `reveal`, `template`, `commonstring`, `textdownload`, `adapt*`, `geogebra`, `javascript`, `style`, `quid`, `foreach` and `define` blocks (refused with a reason). The per-question rows carry `after_batch6` (`build`, `run`, `pass`, first `error`).

> **Follow-up (batch 6, security review fixes; field `after_batch6b` of the JSON).** The review of batch 6 found that question variables alone could reach Lisp (a symbol built from data with `vconcat`, `concat`, `verbify`, ... or a function passed as the argument of `map`, `apply`, `sort`, ...), and that an input's `allowwords` could unlock a dangerous name. The compiler now refuses the builders and checks the function argument of every function that applies it, `%_C` refuses the same names at run time, and `allowwords` cannot unlock a name that the security map forbids or that the engine never runs (import, plan check, question engine, admission in Python and JavaScript). Re-measured on all 2691 questions at seed 1 at ctm-stack `c00d4e0` and ctm-checkers `ab89118` (in `after_batch6b.engine`; the compiler is that of `dbf7180`, `c00d4e0` changes the run-time call check and the page only): **2493 build, 2406 run, 2302 pass, the same counts as `after_batch6`; none of the 2302 that passed (nor of the 2129 of batch 5) is lost and none is gained**, and no question was refused because it relied on a now-refused dangerous construct. Two regressions that the review fixes had introduced were found on the way and fixed: `ev(x, simp)` in a question that also assigns `simp` (the flag became its value, AlgMap-5.1 at another seed) and a variable called `lambda`, whose name reaches `%_C` as a string (HELM 38.3.3.4 Radon-222 was the one question lost in the first full run). The per-question rows carry `after_batch6b` (`build`, `run`, `pass`, first `error`).

> **Follow-up (batch 6, second security review; field `after_batch6c` of the JSON).** The second review found that the written name of a function that changes the Maxima context (`stack_linear_algebra_declare`, `stack_unit_si_declare`, `stack_chemistry_declare`, `stack_matrix_col`, `stack_reset_vars`) was not refused, that the library's own functions (`listofunits`, `stackunits_make`, `ATUnitsFun`, `make_complexJ`, ...) left properties, values and declarations behind for the next question of the same worker, and that TeX such as `\href{javascript:...}` reached MathJax. The refusal lists now hold those names (`UNSAFE_WORDS`, `%_C`, ctm-checkers), the runtime restores what the library's functions change after every program (a first pass over them in each worker, about 1 s once, then a few milliseconds per program), the build refuses TeX that writes a link, id, class, style or extension, and the page neutralises the same commands in every text it typesets and loads MathJax with `ui/safe`. Re-measured on all 2691 questions at seed 1 at ctm-stack `8f4a3ef` and ctm-checkers `f2012e7` (in `after_batch6c.engine`): **2493 build, 2406 run, 2302 pass, the same counts as `after_batch6b`; none of the 2302 that passed (nor of the 2129 of batch 5) is lost and none is gained**; no question of the corpus uses a TeX command that the build now refuses (the one `\require` is `mhchem`, which stays) or the written name of a function that changes the context, and the eight questions that were already refused for calling `stack_linear_algebra_declare` or `stack_unit_si_declare` are refused with a different message. The per-question rows carry `after_batch6c` (`build`, `run`, `pass`, first `error`).

> **Follow-up (batch 6, third security review; field `after_batch6d` of the JSON).** The third review found that TeX which the build cannot read (a computed `{@s@}` such as `\href{javascript:...}{...}` in a `<pre class="mathjax_process">` or a `<code>`) reached the page's own MathJax, which has no `ui/safe` when Quarto's `html-math-method: mathjax` loads it, and that two kinds of state outlived the question in a worker: the properties that `declare(x, feature)` gives a symbol for `oddfun`, `evenfun`, `commutative`, `lassociative`, `rassociative`, `symmetric` and `antisymmetric`, and a library list that a question changed in place through a variable. The page now neutralises every text node, drops the classes that steer MathJax from author HTML and filters the TeX input jax of the page's MathJax for the math of a card; the runtime takes the state of every symbol of the Maxima package as the baseline when the session starts (the library files that load on first use are loaded first) and after every program puts back what differs and removes the symbols the program interned (a comparison of about 17 000 symbols: 20 to 25 ms per program, 0.1 s once per worker; the median of a trivial program went from 19 to 40 ms). Re-measured on all 2691 questions at seed 1 at ctm-stack `fa95c02` and ctm-checkers `8e47b71` (in `after_batch6d.engine`): **2493 build, 2406 run, 2302 pass, the same counts as `after_batch6c`; none of the 2302 that passed (nor of the 2129 of batch 5) is lost at any stage (build, run, pass) and none is gained**; the median question takes 2.5 s on two shards of one machine (a sample of 137 questions took a median of 2.0 s before the general layer). No program of the corpus opened a library file after the baseline. The per-question rows carry `after_batch6d` (`build`, `run`, `pass`, first `error`).

> **Follow-up (batch 6, fifth security review; field `after_batch6f` of the JSON).** The fifth review found that the text of a question reached the scripts of the Quarto page that holds the card (the cross-reference and footnote tooltips, Bootstrap's data API), that the list of TeX commands that define a macro was incomplete and that the page kept what a card defined, that a Quarto 1.11 page (MathJax 4 loaded with `defer` and no configuration) got no hook, that the choice of the MathJax could stall each card for 15 s, and that a copy of a place written by an author was taken for the card's own. The clean-up of author HTML is now an allow list (tags, attributes per tag, 36 classes, three roles, http, https and mailto links), the places of a card are made by the page from offsets that the engine records (`question_places` in the variant's `display`, for the SymPy backend too), the list of TeX commands is generated from MathJax 3.2.2 and 4.1.3 (`scripts/mathjax-defining-macros.mjs`) and the page restores the state of the TeX input jax after every formula of a card. `question-engine.js` changed (the offsets), so the corpus was measured again on all 2691 questions at seed 1 at ctm-stack `f9875f39aa13039a02a6aec95bfef2c2e2a2f5ee` and ctm-checkers `8e47b71` (in `after_batch6f.engine`): **2493 build, 2406 run, 2302 pass, the same counts as `after_batch6e`; no question is lost against `after_batch5`, `after_batch6`, `after_batch6b`, `after_batch6c`, `after_batch6d` or `after_batch6e` at build, run or pass, and none is gained**. No question of the corpus holds a place twice (checked on the text of all 2691). The one corpus use of `\require` (`\require{mhchem}`, in the one question of `Molar-mass.xml`) is in a question that does not build, and the build now refuses `\require` whatever it names. The per-question rows carry `after_batch6f`. `tests/native/parity.py` is unchanged (the 59 rows are identical apart from the folder prefix in three error texts) and `generate_native_corpus_page.py --check` passes. ctm-checkers is not changed and not re-pinned.

> **Follow-up (batch 6, sixth security review).** The sixth review found a freeze of the page for a card that names a package of MathJax that is loaded on demand (`prooftree`), a style that could cover the controls of other cards, labels that did not resolve between the formulas of one card, and a MathJax 4 test setup that WebKit could not run. Only browser code (`ctm-stack.js`, `ctm-stack.css`), tests, the workflow and documentation changed; no engine or compiler file (`author-compiler.mjs`, `teacher-code.mjs`, `direct-runtime.js`, `question-engine.js`, `compile-question.mjs`, the Python backends) changed, so the corpus is **not measured again**: `after_batch6f` (ctm-stack `f9875f39aa13039a02a6aec95bfef2c2e2a2f5ee`: 2493 build, 2406 run, 2302 pass, none lost) stands for the engine of this head.

> **Follow-up (batch 6, fourth security review; field `after_batch6e` of the JSON).** The fourth review found that the page that Quarto builds held the question text of the first variant (an `<img onerror>` ran at page load and a computed `{@t@}` with `\href{javascript:...}` stood in it for MathJax), that the MathJax filters were put in only after the first typesetting of the page and that a card that threw stopped the later ones, that hashed arrays of Maxima (`function_inverse` and the like) that a program changed through a variable outlived the question, and that a TeX macro defined in one card (`\def\pi{...}`) changed the math of the whole page. The page as built now holds no text of the question, `ctm-stack.js` puts the filters in synchronously when it runs and starts each card in a `try`, the general isolation layer also snapshots and restores hash tables, arrays and the gensyms that keep hashed arrays (and `*gensym-counter*`), and the build refuses (and the page neutralises) the TeX commands that define a macro. Re-measured on all 2691 questions at seed 1 at ctm-stack `c554fce` and ctm-checkers `8e47b71` (in `after_batch6e.engine`): **2493 build, 2406 run, 2302 pass, the same counts as `after_batch6d`; none of the 2302 that passed (nor of the 2129 of batch 5) is lost at build, run or pass, and none is gained**; no question of the corpus uses a macro-defining command. The per-question rows carry `after_batch6e`; the median question takes 3.2 s on two shards (2.5 s at `after_batch6d`; the machine also ran a browser test in the first part of this measurement). `tests/native/parity.py` is unchanged (the 59 Maxima rows are identical) and `generate_native_corpus_page.py --check` passes. ctm-checkers is not changed and not re-pinned.

> **Follow-up (batch 4b, branch `feature/stack-php-parity-4b`; field `after_batch4b` of the JSON).** Re-measured on all 2691 questions at seed 1 after the isolation and scope fixes: 1986 build, 1947 run, 1866 pass, the same counts as `after_batch4`; none of the 1866 (nor of the 1223 of batch 3) is lost and none is gained. The refusals of arrays and orderings on names that the runtime defines, the local feedback functions in the preparation snapshot and the per-call binding of `e` and `i` change no question of the corpus. The per-question rows carry `after_batch4b` (`build`, `run`, `pass`, first `error`).

> **Follow-up (batch 3, branch `feature/stack-php-parity-3`; field `after_batch3` of the JSON).** Re-measured by `scripts/measure/` on all 2691 questions at seed 1: 1358 build (batch 2: 1030), 1289 run (981), 1223 pass their own tests (924); all 924 that passed after batch 2 pass now. The answer tests `Diff`, `Int`, `Antidiff` and `AddConst`, the other answer tests of STACK's controller (not the units tests and `Validator`), `CasEqual` and the penalty of a branch are implemented as `prt.class.php` and `stack_ans_test_controller` do (`docs/native-authoring.qmd`, "Answer tests (STACK PHP parity, batch 3)"). Questions that carry the gap: `Diff`, `Int`, `Antidiff` or `AddConst` (273): 235 build, 230 run, 228 pass; the other answer tests (156): 40 build, 31 run, 29 pass (the units tests, 18 questions, still stop the build); `CasEqual` (103): 18 build, 14 run, 13 pass; a branch penalty (147): 46 build, 45 run, 41 pass. A question counts under each of its gaps and most of them carry several; the first gap decides in the list printed by `compare.py` (`AT:Diff` 146 blocked, 133 build, 131 pass; `AT:Int` 117, 101, 96; `PRT:branch-penalty` 66, 36, 31; `AT:CasEqual` 65, 16, 11). The gates that still block most of the rest are unchanged: variable reassignment (245), `ev` substitution (164), `simp` as a name (148), dropdown inputs (146), `mcq_correct` (105), `maxdp` and `mindp` (104, 96), `ordergreat` and other statement calls (101), nested assignments (93), `feedbackstyle` (92) and stored lambdas (82). Every question record of the JSON carries `after_batch2.pass` and `after_batch3` (`build`, `run`, `pass`, first `error`), so that "no question that passed before is lost" can be read from the committed data: 924 questions pass in batch 2, 0 of them fail now, and the measurement was repeated after the review fixes (reads of security-map variables refused, `ATValidator` and `ctm_` heads refused, one CAS session for all trees) with the same 1358 / 1289 / 1223. The answer-test results are checked against STACK's own table of 2480 expected results (`tests/native/answertest-php-fixtures.json.gz`, dumped from `tests/fixtures/answertestfixtures.class.php` and `equivfixtures.class.php` at the pin): of the 2285 rows of the tests that run, 2220 agree on score and note, none differs, 27 have no counterpart in a response tree (the controller's table runs the test with default options, or turns the texts into strings first), 34 are refused at build time (author text the native compiler does not accept: `assume`, `declare`, function definitions, `ev` flags) and 4 stop in runtime-v3 with "incomplete result" (noun integrals with infinite limits, which a stock Maxima answers at once); see `docs/native-authoring.qmd`, "Answer-test oracle".

> **Follow-up (batch 2, branch `feature/stack-php-parity-2`; field `after_batch2` of the JSON).** Re-measured by `scripts/measure/` on all 2691 questions at seed 1 (ctm-checkers `60a27fe`, ctm-stack: the commit after `2d35f35`): 1030 build (batch 1: 667), 981 run (an own-test failure still counts as run), 924 pass their own tests (batch 1: 614 of 667); all 614 that passed after batch 1 pass now. The author compiler's written-name rule (a name that a question or feedback variable, lambda parameter, iteration variable or block local writes must be an ordinary symbol) refuses, in this corpus, exactly these written names: `assume_pos` (`9.2.19 (Find coefficient x^k)`, `9.2.20 (Find a if know coef of x^k)`) and `fpprintprec` (`35.3.1.5 Circuits using probability`); each question is counted under the first refusal of its build. An earlier head of this batch (`4303bdc`: 1025, 976, 919) also refused `in` (`5.3.20`, `PT.5.3`), `constant` (`22.2.1.2`) and `powerdisp` (`1.1.6.1`, `3.2.5.4`); those names are no Maxima variable or a mathematical option an author may set, and are written again. `2.6.1.4 Distance between 2 points` still does not build (the plot option name `points` is used as a value in its question text). Closed in this batch: a missing statement separator in question or feedback variables (STACK's `parse_and_insert_missing_semicolons`) and the author function rule (STACK's teacher-level security map instead of a hand-made allowlist). Questions that carry the gap `AUTH:newline-terminated-statements(no ;)` (569): 206 build, 195 run, 191 pass; the rest also carry another gap. `FN:int` (230): 40 build, 37 run, 36 pass. `FN:solve` (118): 30 build, 7 run, 7 pass; the 23 that build and fail run into a Maxima evaluation difference of the transpiled program (not analysed). The question variable gates not closed in this batch (variable reassignment 245, `ev` substitution 164, `simp` 148, `ordergreat` and other statement calls 101, nested assignments 93, stored lambdas 82, names like `exp`, `i`, `var` and `maplist` calls) still block every question that carries them: the author side is still a transpiler of a bounded subset, see `docs/native-authoring.qmd`. Carry-overs closed: exact `mustverify` comparison, matrix inputs checked cell by cell, computed test inputs by `stack_dispvalue`. One example, `numerical-measurement.xml`, fails its own test 1 under STACK's rule (the test input `17.50` is written `17.5`); its input is now `RAW:17.50`.

Pin: moodle-qtype_stack `33383047af39c204bf4442802a058f8b918b2b1b` (STACK 4.14.x). Ours: ctm-stack `origin/main` eaff656 (native/ at that commit), ctm-checkers pinned at `8ece8a1` by `.github/pins.json` (its `importer.py`/`admission.js` are byte-identical to ctm-checkers main 8a7ecce). Runtime: staged runtime-v3. Generated 2026-12-06; raw per-question results: `php-gap-inventory.json` next to this file.

## 1. Headline numbers

* XML files scanned: 4214 (1296 contain only non-STACK Moodle questions (description 1198, multichoice, gapselect, essay, ...) and a further 243 only category entries; both out of scope; 2675 files hold the **2691** STACK questions).
* **Run now** (static front end passes, runtime-v3 seed 1 passes its own XML tests and the full-mark teacher check): **533** (19.8%).
* Build but diverge at runtime (XML tests of the question fail, learner input rejected, ...): **101** (3.8%). Statically blocked with a named reason: **2057** (76.4%).
* Of the 634 that get past the static front end, 84.1% also pass at runtime on seed 1.
* Caveat: "run" means build-time acceptance on seed 1 only (the same acceptance gate as `QuestionCompiler.seed`), not equivalence with STACK on every learner answer. Section 4 lists behaviours that differ silently even for questions counted as "run".

### By corpus

| corpus | questions | run now | build, diverge at runtime | blocked |
|---|---|---|---|---|
| ctm-checkers/top | 17 | 12 | 1 | 4 |
| ctm-checkers/corpus | 35 | 27 | 1 | 7 |
| ctm-checkers/corrected | 4 | 4 | 0 | 0 |
| ctm-checkers/probes | 8 | 6 | 1 | 1 |
| ctm-checkers/supplement | 9 | 6 | 2 | 1 |
| ctm-checkers/upstream | 3 | 1 | 0 | 2 |
| ctm-stack/native-questions | 2 | 1 | 1 | 0 |
| ctm-stack/native-questions/jsxgraph | 4 | 4 | 0 | 0 |
| stack-samplequestions/JSXGraph-behat.xml | 1 | 0 | 1 | 0 |
| stack-samplequestions/importtest | 27 | 3 | 0 | 24 |
| stack-samplequestions/stack-js | 1 | 0 | 0 | 1 |
| stack-samplequestions/stackdemo | 10 | 0 | 0 | 10 |
| stack-library/Algebra-Refresher | 148 | 100 | 4 | 44 |
| stack-library/Calculus-Refresher | 213 | 6 | 0 | 207 |
| stack-library/Doc-Examples | 71 | 4 | 1 | 66 |
| stack-library/Features | 34 | 2 | 0 | 32 |
| stack-library/HELM | 1231 | 169 | 68 | 994 |
| stack-library/Introductory-Mathematics | 679 | 160 | 12 | 507 |
| stack-library/Syntax_practice | 10 | 6 | 3 | 1 |
| stack-library/Templates | 6 | 0 | 0 | 6 |
| stack-library/Topics | 168 | 22 | 6 | 140 |
| stack-tests-fixtures | 10 | 0 | 0 | 10 |
| **total** | 2691 | 533 | 101 | 2057 |

Corpora: `ctm-checkers/*` = ctm-checkers examples/stack (top, upstream, corpus, corrected; `probes` and `supplement` are golden-table inputs, labelled separately); `ctm-stack/native-questions*` = ctm-stack native-questions/ (incl. jsxgraph/); `stack-library/*` = STACK `samplequestions/stacklibrary` (the only large real-question corpus); `stack-samplequestions/*` = STACK demo/import-test/JSXGraph/stack-js samples; `stack-tests-fixtures` = tests/behat XML (deliberately broken questions included). Note the 2 PythonChecker questions in ctm-checkers/ctm-stack need a block `checker:` from the .qmd and are counted as runtime failures here (parity.py supplies it for one).

### What would run if the top gaps were closed (greedy over gap families)

Questions counted as unblocked when every one of their gap families is closed; "estimated runnable" applies a static->runtime pass rate between the 71% measured in section 5 (lower bound: the cheapest gates) and the 84% baseline.

| close top-N families | questions statically unblocked | share of corpus | estimated runnable (x0.71 .. x0.84) |
|---|---|---|---|
| 0 | 533 | 19.8% | 533 .. 533 |
| 1 | 698 | 25.9% | 650 .. 672 |
| 2 | 871 | 32.4% | 773 .. 817 |
| 3 | 1095 | 40.7% | 932 .. 1005 |
| 5 | 1271 | 47.2% | 1057 .. 1153 |
| 8 | 1449 | 53.8% | 1183 .. 1302 |
| 10 | 1548 | 57.5% | 1254 .. 1386 |
| 15 | 1835 | 68.2% | 1457 .. 1627 |
| 20 | 2051 | 76.2% | 1611 .. 1808 |
| 30 | 2337 | 86.8% | 1814 .. 2048 |
| 40 | 2526 | 93.9% | 1948 .. 2207 |
| 60 | 2639 | 98.1% | 2028 .. 2302 |

Greedy order (marginal questions fully unblocked at each step):

| # | family | marginal | cumulative |
|---|---|---|---|
| 1 | AUTH:newline-terminated-statements(no ;) | +165 | 698 |
| 2 | FN:* author function allowlist | +173 | 871 |
| 3 | AT:Diff/Int/Antidiff/AddConst | +224 | 1095 |
| 4 | NAME:* variables named like built-ins (exp, i, e, var, ...) | +97 | 1192 |
| 5 | AUTH:function-definition f(x):=... | +79 | 1271 |
| 6 | IN-TYPE:dropdown/checkbox/radio | +75 | 1346 |
| 7 | PRT:branch-penalty | +56 | 1402 |
| 8 | AT:other answer tests | +47 | 1449 |
| 9 | AUTH:ev(...) argument forms (x=value, lists, flags) | +41 | 1490 |
| 10 | AUTH:statement-call ordergreat/orderless/declare/assume/texput | +58 | 1548 |
| 11 | AUTH:variable-reassigned | +48 | 1596 |
| 12 | NAME:simp (assigning simp in variables) | +74 | 1670 |
| 13 | IN-OPT:numerical dp/sf limits (mindp,maxdp,minsf,maxsf) | +47 | 1717 |
| 14 | IN:syntaxattribute!=0 | +72 | 1789 |
| 15 | AT:CasEqual | +46 | 1835 |
| 16 | AUTH:stored-lambda | +45 | 1880 |
| 17 | QOPT:question display options (multiplicationsign onum/cross, complexno, matrixparens, ...) | +45 | 1925 |
| 18 | JSX:jsxgraph beyond the supported subset | +44 | 1969 |
| 19 | AUTH:subst-rules | +44 | 2013 |
| 20 | RT:qtest-expectedpenalty-default-semantics(importer reads absent as 0, PHP as question penalty) | +38 | 2051 |
| 21 | AUTH:assignment-to-non-identifier (e.g. a[i]:..., chained a:b:c) | +31 | 2082 |
| 22 | PRT:root-node-not-0/duplicate-names | +31 | 2113 |
| 23 | AUTH:nested-assignment-or-function-definition | +25 | 2138 |
| 24 | AUTH:loop(for/while) | +34 | 2172 |
| 25 | AUTH:expression-position-holds-flags/multiple-statements | +31 | 2203 |

## 2. Top 15 gaps (ranked by questions blocked)

"blocked" = questions in which the gap is one of the blockers (a question usually has several; the first build error alone understates the work). "sole" = questions for which it is the only remaining blocker. "first" = questions whose first reported error is this gap today.

| rank | gap | blocked | sole | first | effort | delegate to STACK Maxima? |
|---|---|---|---|---|---|---|
| 1 | Author function allowlist (int, solve, mcq_*, maplist, rhs/lhs, rand_range, sconcat, args, zip_with, plot, binomial, coeff, ...) | 1063 | 137 | 171 | S per function, M for the batch (security review of side-effecting ones); `plot`/`thumbnailplot` L (needs file output + serving) | delegate to STACK Maxima library (all are in the pinned library); only the allowlist and `callbacks` set change |
| 2 | Newline-terminated statements in question/feedback variables (no `;`) | 569 | 165 | 345 | S | new small logic (retry-with-inserted-`;`; grammar already pinned); positions must be remapped like utils.php:252+ |
| 3 | Question variables named like constants/functions/flags (exp, i, e, var, alpha, lcm, sum, ...) | 351 | 54 | 62 | S-M (name mangling in compiler; keep `env`/feedback identity stable) | new compiler logic only |
| 4 | Answer tests Diff, Int, Antidiff, AddConst | 273 | 123 | 263 | S (gate + parity check; Diff/Int need `options` var so test options path prt_compiler.py:195-198) | delegate to Maxima (assessment.mac); no new logic |
| 5 | Reassigning a question variable (`ta:...; ta:ta+1`) | 245 | 8 | 40 | S-M | new compiler logic (SSA renaming or ordered emission) |
| 6 | User function definitions `f(x):=...` (and calls `f(3)`) | 222 | 21 | 56 | M (call graph + scoping + allowlist propagation; the FN:f/y/u/g/f1 rows are the same gap) | new compiler logic; execution delegates to Maxima |
| 7 | Choice inputs: dropdown, checkbox, radio | 214 | 24 | 191 | M (UI + response->value mapping + teacher-list parsing; three types share the base) | mostly new logic (PHP input classes); grading itself delegates to Maxima |
| 8 | `ev(expr, x=value)`, `ev(expr, [eqs])` and other ev argument forms | 191 | 13 | 60 | M | delegate to Maxima; add inspect-guard like subst |
| 9 | Other answer tests (NumSigFigs, SubstEquiv, String, StringSloppy, CompSquare, PartFrac, GT/GTE, PropLogic, EqualComAssRules, Equiv*, Units*, SysEquiv, Expanded, Levenshtein, SRegExp, ...) | 156 | 17 | 75 | S each; String/StringSloppy/SRegExp S-M (re-create preprepare), Units* M (need units input) | delegate to Maxima except preprepare wrapping |
| 10 | Syntax hint as placeholder (`syntaxattribute` 1/2) | 151 | 8 | 123 | S (UI) | new small UI logic |
| 11 | `simp:false` / `simp:true` assignments in question variables | 148 | 5 | 7 | M (must apply from that statement onward, also to texts and PRT feedback variables) | new compiler logic; Maxima does the work |
| 12 | Per-branch penalty (`truepenalty`/`falsepenalty`, may be a CAS expression) | 147 | 25 | 66 | S | new small logic in prt_compiler.py (Maxima codegen) |
| 13 | Declaration statements in variables: ordergreat/orderless/declare/assume/texput/stack_unit_si_declare/stack_reset_vars/... | 145 | 8 | 16 | M (each has global effect; one heap per variant keeps isolation) | delegate to Maxima; compiler must emit non-assignment statements |
| 14 | Numerical input validation options mindp/maxdp/minsf/maxsf (also novars, floatnum, intnum, rationalnum, realnum) | 121 | 11 | 74 | M | new logic (PHP validation reimplemented over raw text) |
| 15 | Answer test CasEqual | 103 | 8 | 65 | S | delegate to Maxima |

## 3. Full gap table

Every gap family with at least 4 blocked questions (smaller ones are in the JSON). Columns: feature; PHP location at the pin; our status with file:line; questions blocked; examples; rough effort (S under a day, M a few days, L a week or more); delegation.

| feature | PHP location | our status (file:line) | blocked (sole) | corpora | examples | effort | delegate? |
|---|---|---|---|---|---|---|---|
| Author function allowlist (int, solve, mcq_*, maplist, rhs/lhs, rand_range, sconcat, args, zip_with, plot, binomial, coeff, ...) | stack/cas/security-map.json (~690 student-safe `s`, ~536 teacher `?` functions) via stack/cas/cassecurity.class.php:249-300 | REJECTED with named reason: native/author-compiler.mjs:16-26 (about 95 names) and :76 "unsupported native author call X" | 1063 (137) | lib/HELM 488, lib/Introductory-Mathematics 272, lib/Calculus-Refresher 110 | course-b-nullspace, course-c-nullspace, Checkbox-(no-body-LaTeX), Dropdown-(shuffle) | S per function, M for the batch (security review of side-effecting ones); `plot`/`thumbnailplot` L (needs file output + serving) | delegate to STACK Maxima library (all are in the pinned library); only the allowlist and `callbacks` set change |
| Newline-terminated statements in question/feedback variables (no `;`) | stack/cas/keyval.class.php:134 -> stack/maximaparser/utils.php:231-250 (`tryinsert=EndToken`) | REJECTED: native/author-compiler.mjs:45-48 parse() calls the generated grammar without insertion ("Expected ... [;$]") | 569 (165) | lib/HELM 330, lib/Introductory-Mathematics 185, lib/Topics 18 | forbidden-variables-prts, bodmas, rounding-three-dp, Checkbox-(no-body-LaTeX) | S | new small logic (retry-with-inserted-`;`; grammar already pinned); positions must be remapped like utils.php:252+ |
| Question variables named like constants/functions/flags (exp, i, e, var, alpha, lcm, sum, ...) | STACK allows any non-forbidden name as a variable (cassecurity.class.php is_allowed_to_write) | REJECTED: native/author-compiler.mjs:37-41 safeName() reserves allowlisted functions, constants, ev-flags and every security-map function name | 351 (54) | lib/HELM 233, lib/Introductory-Mathematics 69, lib/Algebra-Refresher 26 | AlgMap-3-1, AlgMap-3-3, AlgMap-5-1, finite-author-helpers | S-M (name mangling in compiler; keep `env`/feedback identity stable) | new compiler logic only |
| Answer tests Diff, Int, Antidiff, AddConst | stack/answertest/controller.class.php:36-77,144-190; Maxima ATDiff/ATInt in stack/maxima/assessment.mac | REJECTED: ctm-checkers src/ctm_checkers/stack/importer.py:16-18 TESTS allowlist has 10 tests + PythonChecker; compiler-data.json answerTests (all 39) already lists them | 273 (123) | lib/Calculus-Refresher 178, lib/HELM 32, lib/Introductory-Mathematics 21 | CR-Diff-01-basic-1-b, CR-Diff-01-basic-1-e, CR-Diff-01-basic-1-f, CR-Diff-01-basic-1-h | S (gate + parity check; Diff/Int need `options` var so test options path prt_compiler.py:195-198) | delegate to Maxima (assessment.mac); no new logic |
| Reassigning a question variable (`ta:...; ta:ta+1`) | sequential keyval semantics | REJECTED: native/author-compiler.mjs:157 "reassigned question variable" | 245 (8) | lib/HELM 139, lib/Introductory-Mathematics 30, lib/Topics 23 | AlgMap-3-1, AlgMap-3-3, AlgMap-5-1, AlgMap-7-10 | S-M | new compiler logic (SSA renaming or ordered emission) |
| User function definitions `f(x):=...` (and calls `f(3)`) | keyval statements; teacher security allows user-defined functions (cassecurity.class.php:249-300) | REJECTED: native/author-compiler.mjs:110 "nested writes or function definitions require a separate capability", :155 only `name:expr` statements | 222 (21) | lib/HELM 148, lib/Introductory-Mathematics 51, lib/Topics 10 | stack-js-issue-specific-example-938, 95-Free-text_input_with_final_answer, Presenting_strings, Reveal_block_example | M (call graph + scoping + allowlist propagation; the FN:f/y/u/g/f1 rows are the same gap) | new compiler logic; execution delegates to Maxima |
| Choice inputs: dropdown, checkbox, radio | stack/input/dropdown/dropdown.class.php (shared choice base: teacher list [[value,correct,display]], shuffle, `nonotanswered`), checkbox/, radio/ | REJECTED: ctm-checkers src/ctm_checkers/stack/importer.py:19,178-179 INPUT_TYPES = algebraic, numerical, matrix; card has only text/matrix controls (native/question-engine.js:102-116) | 214 (24) | lib/HELM 122, lib/Introductory-Mathematics 70, lib/Features 8 | Checkbox-(no-body-LaTeX), Dropdown-(shuffle), Radio-(compact), Checkbox | M (UI + response->value mapping + teacher-list parsing; three types share the base) | mostly new logic (PHP input classes); grading itself delegates to Maxima |
| `ev(expr, x=value)`, `ev(expr, [eqs])` and other ev argument forms | Maxima `ev`; teacher security permits | REJECTED: native/author-compiler.mjs:87-89 only simp/numer/nouns/noeval or allowlisted function names (note `subst` guard at :90-103 shows the pattern to reuse) | 191 (13) | lib/HELM 85, lib/Introductory-Mathematics 78, lib/Topics 14 | 95-Free-text_input_with_final_answer, CR-Int-17-misc-11, Free-text_with_extractors, Free-text_with_multiple_extractors | M | delegate to Maxima; add inspect-guard like subst |
| Other answer tests (NumSigFigs, SubstEquiv, String, StringSloppy, CompSquare, PartFrac, GT/GTE, PropLogic, EqualComAssRules, Equiv*, Units*, SysEquiv, Expanded, Levenshtein, SRegExp, ...) | controller.class.php:36-77; String/StringSloppy/RegExp go through at_general_cas_preprepare.class.php:26-72 (PHP wraps sans/tans as strings) | REJECTED: ctm-checkers src/ctm_checkers/stack/importer.py:16-18; compiler-data.json knows all 39 but native/author-compiler.mjs:307 only checks that table; String* semantics (PHP preprepare) are not reproduced in prt_compiler.py:192-201 | 156 (17) | lib/HELM 75, lib/Introductory-Mathematics 35, lib/Doc-Examples 14 | AlgMap-3-1, 30_units_and_lab_data, 50_equivelence_reasoning, 90-Parsons-Proof-odd-iff-square-odd | S each; String/StringSloppy/SRegExp S-M (re-create preprepare), Units* M (need units input) | delegate to Maxima except preprepare wrapping |
| Syntax hint as placeholder (`syntaxattribute` 1/2) | stack/input/inputbase.class.php:101-102 (value vs placeholder) | REJECTED: ctm-checkers src/ctm_checkers/stack/importer.py:185. NOTE: with `syntaxattribute=0` the hint is accepted and then silently not shown (see silent list) | 151 (8) | lib/HELM 125, lib/Introductory-Mathematics 13, lib/Doc-Examples 12 | fb_unit_interactive_test, fb_vars_interactive_tryout, questions-MO-Meclib_tutorial, questions-MO-Meclib_tutorial | S (UI) | new small UI logic |
| `simp:false` / `simp:true` assignments in question variables | keyval statements evaluated in order with the simp switch live (keyval.class.php; stack_cas_session2) | REJECTED: native/author-compiler.mjs:37-40 (`simp` is an ev flag name); engine already keeps `simp` local (native/question-engine.js:145) | 148 (5) | lib/HELM 100, lib/Introductory-Mathematics 25, lib/Algebra-Refresher 11 | AlgMap-3-1, AlgMap-3-3, AlgMap-5-1, stack-js-issue-specific-example-938 | M (must apply from that statement onward, also to texts and PRT feedback variables) | new compiler logic; Maxima does the work |
| Per-branch penalty (`truepenalty`/`falsepenalty`, may be a CAS expression) | stack/prt.class.php:705-740 (empty -> question penalty; non-numeric -> _EC(errcatch(%PRT_PENALTY:..))) | REJECTED: ctm-checkers src/ctm_checkers/stack/importer.py:127-128 "branch-specific penalties are unsupported"; prt_compiler.py:212-214 applies one tree penalty in every branch | 147 (25) | lib/Introductory-Mathematics 56, lib/Topics 49, lib/HELM 36 | Limits_1, Reveal_block_example, MCQ_example_Remainder-Theorem-T-F, Checkbox_plots_in_options | S | new small logic in prt_compiler.py (Maxima codegen) |
| Declaration statements in variables: ordergreat/orderless/declare/assume/texput/stack_unit_si_declare/stack_reset_vars/... | keyval statements; side effects in the session | REJECTED: native/author-compiler.mjs:155 only `name:expression` assignments | 145 (8) | lib/HELM 107, lib/Introductory-Mathematics 16, lib/Topics 12 | stack-js-issue-specific-example-938, 30_units_and_lab_data, AlgMap-6-5, Circles_given_centres_Write_equation_o | M (each has global effect; one heap per variant keeps isolation) | delegate to Maxima; compiler must emit non-assignment statements |
| Numerical input validation options mindp/maxdp/minsf/maxsf (also novars, floatnum, intnum, rationalnum, realnum) | stack/input/numerical/numerical.class.php:47-48 + its validate (PHP code over the raw string) | REJECTED: ctm-checkers src/ctm_checkers/stack/importer.py:186 "input-specific options are unsupported" (only exact `hideanswer` is stripped, compiler.py:44-52) | 121 (11) | lib/HELM 108, lib/Introductory-Mathematics 5, lib/Features 3 | Numerical_input_min_sf, 30_units_and_lab_data, file_download, Topics_units_basic | M | new logic (PHP validation reimplemented over raw text) |
| Answer test CasEqual | controller.class.php:41,150; ATCasEqual (assessment.mac) | REJECTED: ctm-checkers src/ctm_checkers/stack/importer.py:16-18 | 103 (8) | lib/HELM 72, lib/Introductory-Mathematics 27, lib/Topics 3 | Checkbox_plots_in_options, 14-2-1-2-Mean-value-of-a-function, 16-1-1-5-Find-the-nth-term-of-a-sequen, 18-1-1-2-Find-values-of-a-function | S | delegate to Maxima |
| Question display options: multiplicationsign onum/cross/space, complexno j/symi/symj, inversetrig, logicsymbol, matrixparens, decimals, sqrtsign, scientificnotation | stack/options.class.php:34-127 (caskeys make_multsgn, make_complexJ, make_arccos, make_logic, lmxchar, texput_decimal, sqrtdispflag), applied at :222-230 | REJECTED unless default: ctm-checkers src/ctm_checkers/stack/importer.py:27-36 QUESTION_OPTIONS; the engine never sets them (native/question-engine.js:145-146 sets only simp/assume_pos/assume_real) | 100 (21) | lib/HELM 56, lib/Introductory-Mathematics 27, lib/Topics 7 | options, stack-js-issue-specific-example-938, 60_logic, HELM_17.2.3.11_Polar_curve_creation | S-M (emit the caskey calls before every program; plus student-side decimal comma) | delegate to Maxima (functions exist in the library) |
| Indexed/chained assignment (`a[i]:v`, `a:b:c`) | Maxima | REJECTED: native/author-compiler.mjs:155 | 99 (4) | lib/HELM 43, lib/Topics 18, lib/Doc-Examples 17 | 90-Parsons-Proof-odd-iff-square-odd, QA_04a_fb_q_unit_test_part_1, QA_05_fb_bar, fb_bar_name_unit_test | M | compiler logic |
| Assignments/definitions nested inside expressions (e.g. `block([..], a:3, ...)` bodies, `(a:1,b:2)`) | Maxima | REJECTED: native/author-compiler.mjs:110 | 93 (0) | lib/HELM 51, lib/Introductory-Mathematics 20, lib/Topics 15 | CR-Diff-07-implicit-2-a, CR-Diff-07-implicit-2-b, CR-Diff-07-implicit-2-e, CR-Int-17-misc-16 | M | compiler logic |
| PRT feedbackstyle 0 (formative), 2 (symbolic), 3 (symbolic with prefix) | stack/prt.class.php:131,141,356-361; renderer.php:514-541 | REJECTED: ctm-checkers src/ctm_checkers/stack/importer.py:146-147 only style 1 | 92 (0) | lib/HELM 60, lib/Doc-Examples 20, lib/Topics 8 | stack-js-issue-specific-example-938, 35_odd_even_functions, Free-text_with_extractors, QA_04a_fb_q_unit_test_part_1 | S-M (UI rendering of marks/feedback) | new UI logic |
| Stored lambdas / callbacks stored in variables | Maxima lambda values | REJECTED: native/author-compiler.mjs:80 "unsupported stored lambda: use an inline callback"; :62-65 callbacks | 82 (0) | lib/Introductory-Mathematics 48, lib/HELM 23, lib/Features 3 | Checkbox, 50_equivelence_reasoning, Reveal_block_example, Free-text_with_regex | M (needs an executable-authority design) | delegate to Maxima; new security design |
| insertstars modes 2-7 (single-char variables, spaces, no-user-functions) | stack/input/factory.class.php:225-250 bit flags (INSERT_STARS|SINGLE_CHAR|SPACES|FUNCTIONS) | REJECTED: ctm-checkers src/ctm_checkers/stack/importer.py:180-182; admission.js:235 accepts only 0/1 | 76 (2) | lib/Introductory-Mathematics 26, lib/Doc-Examples 20, lib/HELM 13 | Equiv-input-test-(compact), Algebraic-input, 30_units_and_lab_data, 50_equivelence_reasoning | M (learner-side parser work in admission.js) | new logic (admission grammar) |
| JSXGraph outside the supported subset (boards in feedback/general feedback, [[include]] inside boards, version/style params, ...) | stack/cas/castext2/blocks/jsxgraph.block.php | REJECTED: native/author-compiler.mjs:250-294 (board only in question text :252) | 74 (5) | lib/HELM 48, lib/Doc-Examples 24, lib/Introductory-Mathematics 1 | Author_quickstart_Line_parallel_to_gra, HELM_27.1.4.4_Integration_Over_Rectang, HELM_27.1.4.5_Integrations_Over_Rectan, HELM_27.2.1.2_Functions_as_Limits_of_I | M | new logic (frame per feedback block; `[[include]]` fetch) |
| Other input options: allowempty, validator, monospace, align, manualgraded, simp, nounits, nonotanswered, firstline, checkvars, ... | stack/input/inputbase.class.php:116-120,225-260,270-450 (31 option names); per-class lists | REJECTED: ctm-checkers src/ctm_checkers/stack/importer.py:186 (any non-empty options string except exactly `hideanswer`) | 61 (3) | lib/HELM 17, lib/Introductory-Mathematics 11, lib/Doc-Examples 10 | Algebraic-input-(with-simplification), 40-JSX_graph_interactive, 50_equivelence_reasoning, 95-Free-text_input_with_final_answer | S (monospace, align, manualgraded, hideanswer combos), M (allowempty, validator via validator.mac, checkvars) | mixed; validator delegates to Maxima |
| `subst` with rule lists / non-(new,old,expr) forms | Maxima | REJECTED: native/author-compiler.mjs:90-91 | 54 (13) | lib/HELM 34, lib/Topics 8, lib/Introductory-Mathematics 7 | 20_multiple_properties, 35_odd_even_functions, HELM_27.1.4.4_Integration_Over_Rectang, 12-2-1-2-stationary-points | M | delegate; extend guard |
| Expression positions (sans/tans/options/castext) holding flags or several statements | keyval-like parsing of node expressions | REJECTED: native/author-compiler.mjs:147 operand() | 53 (6) | lib/Introductory-Mathematics 36, lib/HELM 12, lib/Algebra-Refresher 2 | AlgMap-15-1, AlgMap-15-1, AlgMap-15-2, FAC_10.2.1_Find_parabola_and_hence_are | S-M | compiler logic |
| Other CASText blocks: [[include]], [[lang]], [[hint]], [[ascii]], [[commonstring]], [[extractor]], [[reveal]], [[todo]], [[define]], [[adapt*]], [[textdownload]], [[geogebra]], [[javascript]], ... | stack/cas/castext2/blocks/*.block.php (41 block classes at the pin) | REJECTED: compiler.py:84-88 allowlist (input, validation, feedback, if, elif, else, foreach, comment, escape, jsxgraph); author-compiler.mjs:246; NOTE `foreach` passes compiler.py but is rejected at native/author-compiler.mjs:246 | 52 (3) | lib/Doc-Examples 34, lib/Topics 9, lib/HELM 4 | stack-js-issue-specific-example-938, 95-Free-text_input_with_final_answer, CR-Int-17-misc-07, Adapt_button_block | S per simple block (hint, lang, ascii, todo, define), M (include, reveal, textdownload), L (geogebra, adapt*) | mostly new castext compilers; define/ascii/lang are tiny |
| Author-code construct AUTH:statement-call stack_include(...) | Maxima keyval/teacher security | REJECTED in native/author-compiler.mjs (see detail in JSON) | 48 (0) | lib/HELM 32, lib/Doc-Examples 15, stack-samplequestions/stackdemo 1 | 70_Drag_drop_Using_images, QA_04a_fb_q_unit_test_part_1, QA_05_fb_bar, fb_bar_name_unit_test | M | delegate to Maxima; compiler guard work |
| for/while loops in variables | Maxima | REJECTED: native/author-compiler.mjs:111 MPLoop | 42 (0) | lib/HELM 27, lib/Topics 14, stack-tests-fixtures/ 1 | HELM-31-3-E2-Differentiation-of-Data-S, HELM-32-4-E2-Explicit-Difference-Schem, HELM-32-4-E3-Crank-Nicolson-Scheme, HELM-32-5-E1-Wave-Equation,-Single-Tim | M | delegate to Maxima; compiler must allow + bound iterations |
| Question-test expectation semantics: empty `expectedpenalty` = question default penalty; `-1` = ignore; thirds fixing | stack/questiontestresult.php:160-230; questiontype.php:1027-1036 | DIFFERS (build gate): ctm-checkers src/ctm_checkers/stack/importer.py:259-263 reads absent/empty as 0.0; native/question-engine.js:343-348 strict compare | 39 (38) | lib/HELM 38, stack-samplequestions/JSXGraph-behat.xml 1 | JSXGraph-behat, 16-1-2-2-Arithmetic-sequence-a-and-d, 16-1-2-3-Geometric-sequence-a-and-r, 16-1-2-4-Find-geometric-series-from-a- | S | new small logic in importer + test comparison |
| Boolean input (true/false select) | stack/input/boolean/boolean.class.php | REJECTED: ctm-checkers src/ctm_checkers/stack/importer.py:19,178-179 | 39 (3) | lib/Introductory-Mathematics 15, lib/HELM 14, lib/Topics 6 | 35_odd_even_functions, Reveal_block_example, TrueORfalse, 12-5-1-5-Exercise-4 | S | new small logic |
| Callbacks outside the literal allowlist/lambda forms | Maxima | REJECTED: native/author-compiler.mjs:62-65 | 33 (0) | lib/Introductory-Mathematics 13, lib/HELM 9, lib/Topics 4 | 90-Parsons-Proof-odd-iff-square-odd, Parsons-2-Interchangable-order, Parsons-4-DAG-Proof, 12-2-2-3-Determine-local-minima-and-ma | M | as stored-lambda |
| Other input types (textarea, equiv, notes, singlechar, varmatrix, freetext, geogebra, json) | stack/input/*/ (21 classes at the pin) | REJECTED: ctm-checkers src/ctm_checkers/stack/importer.py:19,178-179 | 32 (5) | lib/Features 9, lib/Doc-Examples 8, lib/Topics 5 | Equiv-input-test-(compact), Single-char, 50_equivelence_reasoning, 95-Free-text_input_with_final_answer | M each (equiv/textarea need the reasoning-lines validation) | mixed |
| PRT whose first node is not named 0 (root = node nobody points to) | stack/questiontype.php:380-408 (roots computed by graph layout) | REJECTED: ctm-checkers src/ctm_checkers/stack/importer.py:121,144; prt_compiler.py:80 `start` defaults to "0" | 32 (12) | lib/HELM 16, lib/Introductory-Mathematics 14, stack-tests-fixtures/ 2 | 1-1-2-T2-Modulus, 1-5-2-10-Substitution, 1-5-2-4-Substitution, 1-5-2-5-Substitution | S | new small logic (root discovery) |
| Units input | stack/input/units/units.class.php + stack/maxima/stackunits.mac (ATUnits* at :387-389) | REJECTED: ctm-checkers src/ctm_checkers/stack/importer.py:19,178-179 | 27 (0) | lib/HELM 17, lib/Doc-Examples 4, lib/Features 3 | 30_units_and_lab_data, fb_unit_interactive_test, questions-MO-Meclib_tutorial, questions-MO-Meclib_tutorial | M-L (input parse/validate with units, `negpow`, sig-fig options; plus Units* answer tests) | mixed: Maxima stackunits.mac + PHP input class |
| Author-code construct AUTH:statement-call stack_include_contrib(...) | Maxima keyval/teacher security | REJECTED in native/author-compiler.mjs (see detail in JSON) | 27 (0) | lib/Topics 11, lib/Doc-Examples 8, lib/Templates 4 | 90-Parsons-Proof-odd-iff-square-odd, Drag_and_drop-1-grouping, Drag_and_drop-2-Grid, Drag_and_drop-3-Grid_with_index | M | delegate to Maxima; compiler guard work |
| [[feedback:prtX]]/[[input:x]] naming a PRT/input the question does not have | PHP renders the literal | REJECTED: native/author-compiler.mjs:215 | 26 (0) | lib/Calculus-Refresher 15, lib/Algebra-Refresher 8, lib/HELM 3 | Diagnostic_ALG-IPF_1, Diagnostic_ALG-IPF_2, Diagnostic_ALG-RPF_1, Diagnostic_ALG-RPF_2 | S | policy |
| Author-code construct AUTH:if-statement-in-variables | Maxima keyval/teacher security | REJECTED in native/author-compiler.mjs (see detail in JSON) | 26 (0) | lib/HELM 14, lib/Introductory-Mathematics 6, lib/Topics 5 | Circles_given_centres_Write_equation_o, HELM-30-1-E4-Problem-Condition, HELM-31-2-E4-Simpson-s-rule,-intervals, HELM-31-2-E5-Simpson-s-rule,-intervals | M | delegate to Maxima; compiler guard work |
| showvalidation=2 | input param | REJECTED: ctm-checkers src/ctm_checkers/stack/importer.py:191-192 accepts 0,1,3 | 25 (4) | lib/HELM 7, lib/Features 5, lib/Doc-Examples 4 | Numerical_input_min_sf, Checkbox-(no-body-LaTeX), Dropdown-(shuffle), Checkbox | S | UI |
| [[facts:name]] fact sheets | stack/mathsoutput/fact_sheets.class.php; renderer.php | REJECTED: native/author-compiler.mjs:214 "unsupported IO channel facts"; compiler.py:86 names `facts` | 25 (0) | lib/Calculus-Refresher 14, lib/Algebra-Refresher 8, lib/HELM 3 | Diagnostic_ALG-IPF_1, Diagnostic_ALG-IPF_2, Diagnostic_ALG-RPF_1, Diagnostic_ALG-RPF_2 | S-M (static HTML fragments ship with STACK) | new small logic (PHP-side content) |
| allowwords | cassecurity.class.php (allowed words) | REJECTED: ctm-checkers src/ctm_checkers/stack/importer.py:184 | 22 (1) | lib/HELM 14, lib/Introductory-Mathematics 3, lib/Doc-Examples 2 | stack-js-issue-specific-example-938, 40-JSX_graph_interactive, QA_04a_fb_q_unit_test_part_1, JSXGraph_and_validation_TECH_DEMO | S | new small logic in admission |
| PRT with unreachable nodes | PHP tolerates (layout warns) | REJECTED: ctm-checkers src/ctm_checkers/stack/importer.py:168 | 20 (0) | lib/HELM 10, lib/Introductory-Mathematics 8, lib/Doc-Examples 1 | FAC_3.2.3_Find_quartic_from_graph-not_, HELM-31-2-E4-Simpson-s-rule,-intervals, HELM-31-2-E5-Simpson-s-rule,-intervals, HELM-31-4-E1-Bisection-Method | S | remove check or prune |
| Parsons input (+ [[parsons]] block, parsons_decode) | stack/input/parsons/parsons.class.php, castext2/blocks/parsons.block.php | REJECTED: ctm-checkers src/ctm_checkers/stack/importer.py:178-179; native/author-compiler.mjs:246 for the block | 19 (0) | lib/Doc-Examples 8, lib/Templates 4, lib/Features 3 | 70_Drag_drop_Using_images, 90-Parsons-Proof-odd-iff-square-odd, Drag_and_drop-1-grouping, Drag_and_drop-2-Grid | L (drag/drop JS widget, JSON state, string-input based) | new logic + Maxima helpers (parsons_decode) |
| EqualComAss/FacForm/SingleFrac/LowestTerms on a non-input `sans` | PHP evaluates sans with simp=false from the input form | REJECTED: ctm-checkers src/ctm_checkers/stack/importer.py:250-253 (deliberate guard) | 18 (0) | lib/HELM 11, lib/Doc-Examples 2, stack-samplequestions/stackdemo 1 | 50_equivelence_reasoning, Free-text_manually_graded_with_equiv, equivalence_reasoning_example, Equiv_input_test_let_comma_or_pm | M | needs unsimplified-form evaluation of learner input |
| [[parsons]] block | castext2/blocks/parsons.block.php | REJECTED: compiler.py:84-88 | 18 (0) | lib/Doc-Examples 8, lib/Templates 4, lib/Features 3 | 70_Drag_drop_Using_images, 90-Parsons-Proof-odd-iff-square-odd, Drag_and_drop-1-grouping, Drag_and_drop-2-Grid | L | new logic |
| Runtime divergence RT:numerical-input-validation-differs(Enter a numerical answer) | - | DIFFERS at runtime (see JSON) | 17 (16) | lib/HELM 17 | 23-1-2-2-Task-Amp,-period-and-freq, 23-1-2-3-Task-Amp,-period-and-freq, 23-2-2-7-int-sin-nt-sin-mt, 23-2-6-1-fs-ex1-v2 | M | investigate |
| Runtime divergence RT:learner-expression-grammar(admission.js subset, e.g. inequalities) | - | DIFFERS at runtime (see JSON) | 15 (15) | lib/Topics 6, lib/HELM 5, lib/Algebra-Refresher 2 | Inequality_1, AlgMap-15-4, AlgMap-15-5, 1-1-2-T3-Factorial | M | investigate |
| Questions without any PRT (information/ungraded) | questiontype.php; allowed | REJECTED: ctm-checkers src/ctm_checkers/stack/importer.py:304 "requires response trees or a block checker" | 14 (0) | lib/Doc-Examples 7, lib/Introductory-Mathematics 4, lib/HELM 3 | Information-item, Presenting_strings, Blocks, Free-text_manually_graded_mathematical | S | policy decision (no grading) |
| Author-code construct AUTH:feedback-variable-collides-with-question-variable/input | Maxima keyval/teacher security | REJECTED in native/author-compiler.mjs (see detail in JSON) | 12 (0) | lib/HELM 6, lib/Doc-Examples 3, lib/Topics 2 | CR-Int-12-definite-1-f, fb_unit_test_suite, quiz-FBD-Workshop_2024, quiz-FBD-Workshop_2024 | M | delegate to Maxima; compiler guard work |
| Questions without inputs (or duplicate input names) | allowed | REJECTED: ctm-checkers src/ctm_checkers/stack/importer.py:236 | 12 (0) | lib/Doc-Examples 5, lib/Introductory-Mathematics 4, lib/HELM 3 | Information-item, Presenting_strings, Blocks, 1_Basic_non_bound_example_of_a_graph | S | policy decision |
| Author-code construct AUTH:maxima-parse-error(after newline-;-insertion) | Maxima keyval/teacher security | REJECTED in native/author-compiler.mjs (see detail in JSON) | 11 (2) | lib/HELM 8, lib/Algebra-Refresher 2, ck/corpus 1 | AlgMap-15-1, AlgMap-15-1, AlgMap-15-2, HELM-30-1-E4-Problem-Condition | M | delegate to Maxima; compiler guard work |
| Runtime divergence RT:maxima-could-not-evaluate-author-program(cause not surfaced) | - | DIFFERS at runtime (see JSON) | 8 (8) | lib/Introductory-Mathematics 8 | 1-1-13-(Factorising-coefficient-not-1-, 1-1-14-(Factorising-coefficient-not-1-, 1-1-8-(Factorising-coefficient-1-negat, 1-1-9-(Factorising-coefficient-1-posit | M | investigate |
| Runtime divergence RT:learner-function-allowlist(34 functions vs STACK student-allowed ~690) | - | DIFFERS at runtime (see JSON) | 5 (4) | lib/HELM 5 | 12-1-4-2-The-normal-line-to-a-sinusoid, 4-1-1-8-Task---find-inverse-trig-numb, 4-1-3-4-Find-angle-given-trig-values, 6-1-3-2-Exponential-growth-of-a-fuctio | M | investigate |
| Author-code construct AUTH:other-statement:MPOperation:= | Maxima keyval/teacher security | REJECTED in native/author-compiler.mjs (see detail in JSON) | 5 (0) | lib/HELM 5 | 13-6-3-4-T-Wallis-s-formula, 22-3-2-2-Pick-symmetric-matrices, 28-2-2-11-Third-vector-field-divergenc, 3-2-4-2-Using-the-Quadratic-Formula | M | delegate to Maxima; compiler guard work |
| Author compile: OTHER2:reserved or unsupported native name %eqn | - | REJECTED native/author-compiler.mjs | 5 (0) | lib/HELM 5 | 3-3-9-1-Factorise-cubic-given-factor-I, 3-3-9-2-Factorise-cubic-given-factor-I, 3-3-9-3-Factorise-cubic-given-factor-w, 3-3-9-4-Factorise-quartic-with-repeate | M | - |
| Author-code construct AUTH:other-statement:MPIdentifier | Maxima keyval/teacher security | REJECTED in native/author-compiler.mjs (see detail in JSON) | 5 (2) | lib/HELM 4, lib/Introductory-Mathematics 1 | 4-2-3-3-Tan-undefined, 9-5-2-2-Direction-ratios-and-cosines-i, 9-5-2-3-The-angle-between-a-vector-and, 9-5-3-7-Vector-equation-of-a-line-thro | M | delegate to Maxima; compiler guard work |
| Runtime divergence RT:blank-input-in-qtest(unattempted semantics) | - | DIFFERS at runtime (see JSON) | 4 (3) | lib/HELM 3, lib/Introductory-Mathematics 1 | 16-1-3-3-Write-out-terms-of-series, 16-3-1-4-Cubic-approximation, 1-4-1-15-Simplifying-algebraic-fractio, 6-1-8-(Find-centre,-radius-and-centre- | M | investigate |
| Author compile: OTHER2:unsupported quoted executable syntax | - | REJECTED native/author-compiler.mjs | 4 (0) | lib/Introductory-Mathematics 3, lib/Topics 1 | 8-2-13-(Which-are-correct-sigma-proper, 8-2-7-(Find-upper-lim-and-expr), 8-2-9-(Which-are-correct-sigma-notatio, Proof_gaps_induction_series | M | - |

### 3.1 Breakdown of the grouped families

* **FN:* author function allowlist**: int 230; solve 118; mcq_correct 105; maplist 76; rhs 69; apply 67; rand_range 65; plot 53; rand_selection 50; zip_with 47; simplify 43; sconcat 36; coeff 35; args 29
* **AT:other answer tests**: NumSigFigs 34; SubstEquiv 15; String 13; CompSquare 12; PartFrac 12; GT 11; GTE 10; PropLogic 10; EqualComAssRules 9; EquivFirst 6; UnitsStrict 5; Units 5; Expanded 4; StringSloppy 4
* **NAME:* variables named like built-ins (exp, i, e, var, ...)**: exp(variable named like a built-in/reserved word) 76; i(variable named like a built-in/reserved word) 70; var(variable named like a built-in/reserved word) 35; e(variable named like a built-in/reserved word) 31; alpha(variable named like a built-in/reserved word) 15; beta(variable named like a built-in/reserved word) 15; lcm(variable named like a built-in/reserved word) 11; rhs(variable named like a built-in/reserved word) 11; sum(variable named like a built-in/reserved word) 11; theta(variable named like a built-in/reserved word) 10; var1(variable named like a built-in/reserved word) 10; min(variable named like a built-in/reserved word) 10; factor(variable named like a built-in/reserved word) 10; gamma(variable named like a built-in/reserved word) 7
* **IN-TYPE:other (textarea, equiv, notes, singlechar, varmatrix, freetext, ...)**: freetext 10; equiv 9; textarea 5; notes 4; varmatrix 3; singlechar 2
* **IN-OPT:other input options**: nonotanswered 19; allowempty 10; monospace 7; latex 7; validator 6; manualgraded 6; firstline 4; simp 3; nounits 3; negpow 2; intnum 2; rationalnum 2; checkvars 2; feedback 1
* **CT:other CASText blocks (include, lang, hint, ascii, reveal, todo, define, ...)**: include 15; lang 12; hint 11; ascii 9; extractor 6; commonstring 4; define 4; reveal 3; todo 3; adapt 2; adaptauto 2; foreach 2; textdownload 2; javascript 1
* **QOPT:question display options (multiplicationsign onum/cross, complexno, matrixparens, ...)**: multiplicationsign=onum 42; multiplicationsign=cross 24; complexno=symi 14; matrixparens= 9; inversetrig=arccos 6; complexno=j 2; decimals=, 2; logicsymbol=symbol 2; sqrtsign=0 1
* **JSX:jsxgraph beyond the supported subset**: board-outside-question-text 58; inner-block-include 15; inner-block-comment 3;  {@...@} inside board code is not supported;  2;  stack_js.get_content, stack_js.register_vali 1; inner-block-quid 1;  TeX in board labels (MathJax) is not support 1
* **IN-TYPE:dropdown/checkbox/radio**: dropdown 146; checkbox 51; radio 19
* **AUTH:ev(...) argument forms (x=value, lists, flags)**: ev(expr, x=value) substitution form 164; ev-flag/function-name-not-allowlisted 26; ev(expr, [list of equations]) 16; ev-other-argument-form 14
* **AUTH:statement-call ordergreat/orderless/declare/assume/texput**: statement-call:ordergreat(...) 101; statement-call:stack_unit_si_declare(...) 15; statement-call:texput(...) 11; statement-call:stack_reset_vars(...) 10; statement-call:stack_linear_algebra_declare(...) 9; statement-call:orderless(...) 8; statement-call:assume(...) 5; statement-call:declare(...) 2; statement-call:stack_chemistry_declare(...) 1

### 3.2 First error each question reports today (what a build prints first)

| first reported gap family | questions |
|---|---|
| AUTH:newline-terminated-statements(no ;) | 345 |
| AT:Diff/Int/Antidiff/AddConst | 263 |
| IN-TYPE:dropdown/checkbox/radio | 191 |
| FN:* author function allowlist | 171 |
| IN:syntaxattribute!=0 | 123 |
| QOPT:question display options (multiplicationsign onum/cross, complexno, matrixparens, ...) | 100 |
| AT:other answer tests | 75 |
| IN-OPT:numerical dp/sf limits (mindp,maxdp,minsf,maxsf) | 74 |
| PRT:branch-penalty | 66 |
| AT:CasEqual | 65 |
| NAME:* variables named like built-ins (exp, i, e, var, ...) | 62 |
| AUTH:ev(...) argument forms (x=value, lists, flags) | 60 |
| AUTH:function-definition f(x):=... | 56 |
| IN:insertstars modes 2-7 | 47 |
| AUTH:variable-reassigned | 40 |
| RT:qtest-expectedpenalty-default-semantics(importer reads absent as 0, PHP as question penalty) | 38 |
| IN-TYPE:boolean | 35 |
| IN-TYPE:other (textarea, equiv, notes, singlechar, varmatrix, freetext, ...) | 25 |
| AUTH:assignment-to-non-identifier (e.g. a[i]:..., chained a:b:c) | 25 |
| IN-TYPE:units | 23 |
| AUTH:subst-rules | 22 |
| PRT:feedbackstyle | 20 |
| AUTH:expression-position-holds-flags/multiple-statements | 19 |
| IN-TYPE:parsons | 19 |
| IN:allowwords | 18 |

## 4. Silently ignored or differently-behaving features (correctness risks, highest priority)

These are features where the build does **not** stop with a named reason but native behaviour differs from STACK PHP at the pin. "q" = questions in the scanned corpus that use the feature; "run-now" = of those, questions that the build currently accepts (so the divergence would reach learners). Ordered by risk to learner-visible grading/display.

| # | divergence | PHP behaviour (location) | native behaviour (file:line) | q (run-now) | risk |
|---|---|---|---|---|---|
| 1 | Per-PRT input gating replaced by all-inputs-gating | A PRT is graded as soon as the inputs *it uses* are valid; other PRTs stay unattempted (`question.php:1308-1336` has_necessary_prt_inputs, `:1381-1410` get_prt_result) | `grade()` returns `status:invalid`, score 0, no PRT result unless **every** input is valid (native/question-engine.js:258,263). A learner who answers only part of a multi-part question gets nothing graded. | questions with >=2 inputs and >=2 PRTs: 148 of the 533 that run now | grading |
| 2 | Question display options never applied (multiplication sign, matrix parens, ...) | `stack_options` sets `make_multsgn`, `make_complexJ`, `make_arccos`, `make_logic`, `lmxchar`, `texput_decimal`, `sqrtdispflag` before every CAS session (`options.class.php:58-127`, applied `:222-230`); default `dot` | Engine sets only simp/assume_pos/assume_real (native/question-engine.js:145-146); `multiplicationsign`/`matrixparens` values are *accepted* by the importer (ctm-checkers src/ctm_checkers/stack/importer.py:27-36 comment: "the engine writes both its own way"). Measured on runtime-v3: unsimplified `2*3` renders `2\,3` (STACK default `2\cdot 3`), `2*x` renders `2\,x` (default `2\cdot x`), `none` renders `2 x`. `matrixparens "("` renders square brackets. | multiplicationsign=none 989 (190); default `dot` is every question that omits it; matrixparens `(` 3 | display (an unsimplified `2*3` reading as "23" is a maths-display bug) |
| 3 | `@@PLUGINFILE@@` images and embedded `<file>` data dropped | Moodle XML `<file>` (base64) + `@@PLUGINFILE@@/name` resolved by `stack_castext_file_filter` (`prt.class.php:~757`, `questiontype.php`) | No handling anywhere in ctm-stack or the importer (no occurrence of PLUGINFILE in `_extensions/ctm-stack`, `ctm_checkers/stack`): the `<img>` keeps a dead relative URL | questions with embedded files/PLUGINFILE refs: 129 / 127 (38 run now) | display (missing figures) |
| 4 | Empty `string` input is graded | blank -> `stack_input::BLANK`, not graded unless `allowempty` (`input/string/string.class.php:111,130`; `inputbase.class.php:762`) | `admit()` treats `""` as a value and grades it (native/question-engine.js:196-201, comment says deliberate for model answers) | string-type inputs: 20 (2) | grading |
| 5 | `syntaxhint` silently dropped | hint pre-fills the box (`syntaxattribute=0`) or is a placeholder (`1`) (`input/inputbase.class.php:101-102`) | importer keeps the field but nothing renders it (native/question-engine.js:102-116 emits an empty `<input>`; the importer only rejects `syntaxattribute!=0`, ctm-checkers src/ctm_checkers/stack/importer.py:185) | 228 (2) | usability (hint like `matrix(...)` or `[?,?]` missing) |
| 6 | `forbidwords` macros never match | `[[BASIC-ALGEBRA]]`, `[[BASIC-TRIG]]`, `[[BASIC-CALCULUS]]`, `[[BASIC-MATRIX]]` expand to function lists (`cas/cassecurity.class.php:62-90`); matching also covers keys/strings | tokens are split on commas/space and compared case-insensitively with identifier/call tokens only (ctm-checkers src/ctm_checkers/stack/importer.py:187, native/question-engine.js:214); a `[[...]]` token never matches, so the forbidden calls are *allowed* (they may still be rejected by the 34-function learner allowlist, with another message) | 53 (10) | grading (forbidden function accepted or generic message) |
| 7 | Learner function allowlist is far narrower than STACK student-allowed | student may call any `s` function of `security-map.json` (~690) (`cassecurity.class.php:249-300`) | `learnerSource` accepts 34 calls (native/question-engine.js:29-30,53); `admission.js` already admits 82, so 29 admitted functions (expand, factor, diff, float, num, denom, ratsimp, union, intersection, set, lcm, ...) are then rejected with "outside the native learner-call subset" | 5 XML-test failures directly; unknown beyond | grading (valid answers refused) |
| 8 | Learner grammar is a bounded subset | full generated PHP/JS grammar incl. inequalities, `!`, strings, `|`, `#`, `+-`, chained relations, insertstars 0-7 | `admission.js:5` "bounded grammar"; lexer `:76` has no `<`,`>`,`<=`,`>=`,`!`,`:`,`'`,`"`,`|`; `+-` -> unsupported (`:145`); chained equations unsupported (`:198`); 1200 chars/350 tokens/depth 40; `insertstars` only 0/1 (`:235`) | 15 XML-test failures (inequalities, sets, ...); `Inequality_1` fails all tests | grading (answers refused with a parse message) |
| 9 | Numerical input validation differs | `input/numerical/numerical.class.php` (accepts the teacher answer forms its own tests feed in) | native/question-engine.js:237 requires `numberp(ev(ctm_s,simp))`, answering "Enter a numerical answer" | 17 XML-test failures (inputs such as `ta1`, `ta1+1`) | grading |
| 10 | XML question-test expectations read differently | `expectedpenalty` empty = question default penalty, `-1` ignore, `expectedscore` -1 ignore, thirds fixed (`questiontestresult.php:160-230`, `questiontype.php:1027-1036`) | ctm-checkers src/ctm_checkers/stack/importer.py:259-263 `_number` -> 0.0; native/question-engine.js:343-348 strict compare; scores 0.3333333 vs 0.333 | 39 questions whose own XML tests fail (they block approval of every seed) | build gate (false rejections) |
| 11 | PRT score precision | `fix_to_continued_fraction($v,4)` (`prt.evaluatable.class.php:170`) | score/penalty rounded to 3 d.p. (prt_compiler.py:224-225); documented as deliberate (docs/native-authoring.qmd) | 1-2 thirds probes | display of 1/3, 2/3 marks |
| 12 | `showvalidation` 0/3 and `mustverify` 0 not honoured | validation text hidden / optional for these settings | importer maps `showvalidation` to a boolean (ctm-checkers src/ctm_checkers/stack/importer.py:202) and `mustverify` to a flag, but nothing in `native/*.js` or `ctm-stack.js` reads either; card always shows validation and always validates before grading | showvalidation=0 221 (6); mustverify=0 246 (9) | interaction |
| 13 | `hideanswer` dropped | hides the model answer (`inputbase.class.php:118,692`) | removed when it is the *whole* options string (compiler.py:44-52); the card never shows a model answer, so harmless; any other combination is rejected | 7 | none |
| 14 | `foreach` passes the early block check but fails later | supported block (`castext2/blocks/foreach.block.php`) | compiler.py:86 allowlists `foreach`; native/author-compiler.mjs:246 then rejects it ("unsupported native CASText block foreach"); docs say unsupported | 2 | misleading message only |
| 15 | Other question-level fields ignored | `questiondescription`, `variantsselectionseed`, `hidden`, `idnumber`, `stackversion` (version-dependent legacy handling) | not read by ctm-checkers src/ctm_checkers/stack/importer.py:229-275 | all | low |
| 16 | Feedback language is English only; untranslated STACK feedback keys stop grading | Moodle language packs; `[[lang]]` | `language:'en'` only in compiler-data.json; native/question-engine.js:92-96 throws "Unsupported native feedback" for a message key without a translation (instead of degrading) | unknown (no occurrence in the 634 built questions) | runtime error class |

## 5. Measured effect of closing the cheapest static gates (experiment X)

To check that "unblocked" really means "runs", the questions whose *only* blockers are answer-test names, author-function names or newline statements (616 questions) were pushed through the real native pipeline (Python PRT compiler, shared runtime-v3 session, `QuestionCompiler.seed(1)`: XML tests + full-mark teacher check) with three relaxations in a scratch copy: statements get `;` inserted at line ends (as PHP does), the importer's answer-test list is not applied (compiler-data.json already carries all 39), and the author function allowlist is widened to every `s` function of `security-map.json` except plot/apply/system-like names.
Result (616 questions): **436 run** (70.8% of all candidates; 79.7% of those that compile). 69 still fail to compile (functions that are not student-safe `s` entries or are user-defined: `rand_range`, `lowesttermsp`, `texboldatoms`, `u`/`f` definitions, ...). 111 compile but fail at runtime.
Runtime failure causes among the 111 that compile but do not run (a question may have several): 26x RT:maxima-could-not-evaluate-author-program(cause not surfaced); 20x RT:qtest-expectedpenalty-default-semantics(importer reads absent as 0, PHP as question penalty); 14x RT:other; 12x RT:blank-input-in-qtest(unattempted semantics); 11x RT:learner-input-rejected-other; 10x RT:graded-differently-score; 7x RT:teacher-answer-does-not-score-1; 5x RT:learner-function-allowlist(34 functions vs STACK student-allowed ~690).

Reading: most of the AT/FN/newline gaps are gates (the pinned Maxima library already implements the semantics), but about one in five of the questions they unlock then hits a *second-layer* divergence (section 4 and the RT:* rows of section 3). The "estimated runnable" column of section 1 therefore uses a factor of 0.71 (this experiment, lower bound) to 0.84 (baseline).

## 6. PHP feature surface vs native status (matrix)

Status: **supported**, **partial**, **rejected** (build stops with a named reason), **SILENT** (accepted, behaviour differs/ignored), **n/a**. Counts are STACK questions in the scanned corpus using the feature.

### 6.1 Input types, parameters and options

| feature | PHP location | status | ours | q |
|---|---|---|---|---|
| algebraic | input/algebraic/algebraic.class.php | supported | ctm-checkers src/ctm_checkers/stack/importer.py:19; native/question-engine.js:203-221 | 2066 |
| numerical | input/numerical/numerical.class.php | partial | native/question-engine.js:237 validation differs; options rejected ctm-checkers src/ctm_checkers/stack/importer.py:186 | 357 |
| matrix | input/matrix/matrix.class.php | supported (bounded) | ctm-checkers src/ctm_checkers/stack/importer.py:39-70,204-207 (`<matrix>` rows/cols extension, <=16x16, <=64 cells) | 181 |
| string | input/string/string.class.php | partial (empty graded, SILENT) | compiler.py:41-56 (imported as algebraic, type restored); native/question-engine.js:196-201 | 20 |
| dropdown / checkbox / radio | input/dropdown, checkbox, radio | rejected | ctm-checkers src/ctm_checkers/stack/importer.py:178-179 | 146 / 51 / 19 |
| boolean | input/boolean | rejected | ctm-checkers src/ctm_checkers/stack/importer.py:178-179 | 39 |
| units | input/units + stackunits.mac | rejected | ctm-checkers src/ctm_checkers/stack/importer.py:178-179 | 27 |
| parsons | input/parsons | rejected | ctm-checkers src/ctm_checkers/stack/importer.py:178-179 | 19 |
| textarea, equiv, notes, singlechar, varmatrix, freetext, geogebra, json | input/* | rejected | ctm-checkers src/ctm_checkers/stack/importer.py:178-179 | 5/9/4/2/3/10/0/0 |
| boxsize | factory.class.php:174-186 | supported | ctm-checkers src/ctm_checkers/stack/importer.py:188-190; native/question-engine.js:115 (cap 60) | - |
| strictsyntax | legacy param | rejected unless 1 | ctm-checkers src/ctm_checkers/stack/importer.py:183 | 0 |
| insertstars 0 / 1 | factory.class.php:225-250 | supported | admission.js:157-200 (`implied` rule); ctm-checkers src/ctm_checkers/stack/importer.py:180-182 | 2610 / 29 |
| insertstars 2,3,4,5,7 | factory.class.php:225-250 | rejected | ctm-checkers src/ctm_checkers/stack/importer.py:180-182; admission.js:235 | 7/17/4/46/3 |
| syntaxhint | inputbase.class.php:101 | SILENT (parsed, never shown) | native/question-engine.js:102-116 | 228 |
| syntaxattribute != 0 | inputbase.class.php:102 | rejected | ctm-checkers src/ctm_checkers/stack/importer.py:185 | 151 |
| forbidwords (plain words) | cassecurity.class.php | partial | ctm-checkers src/ctm_checkers/stack/importer.py:187; native/question-engine.js:214 | 587 |
| forbidwords macros [[BASIC-*]] | cassecurity.class.php:62-90 | SILENT (never match) | native/question-engine.js:214 | 53 |
| allowwords | cassecurity.class.php | rejected | ctm-checkers src/ctm_checkers/stack/importer.py:184 | 22 |
| forbidfloat | inputbase.class.php | supported (approximate) | native/question-engine.js:215 | 2400 |
| requirelowestterms / checkanswertype | inputbase.class.php | supported | native/question-engine.js:230-231 | 720 / 907 |
| mustverify=0 | inputbase.class.php | SILENT | nothing reads it | 246 |
| showvalidation 0 / 1 / 3 / 2 | inputbase.class.php | 0,1,3 accepted but SILENT; 2 rejected | ctm-checkers src/ctm_checkers/stack/importer.py:191-192,202 | 221 / 1012 / 1551 / 25 |
| options: hideanswer | inputbase.class.php:118,692 | supported only if it is the entire options string | compiler.py:44-52 | 7 |
| options: allowempty | inputbase.class.php:119,762 | rejected | ctm-checkers src/ctm_checkers/stack/importer.py:186 | 10 |
| options: mindp / maxdp / minsf / maxsf | numerical.class.php:47-48 ... | rejected | ctm-checkers src/ctm_checkers/stack/importer.py:186 | 96/104/12/7 |
| options: validator, feedback | inputbase.class.php:449-458; maxima/validator.mac | rejected | ctm-checkers src/ctm_checkers/stack/importer.py:186 | 6 / 1 |
| options: monospace, align, manualgraded, simp, nounits, negpow, intnum, rationalnum, checkvars, firstline, consolidatesubscripts, nonotanswered, latex, ... | inputbase.class.php:270-450 | rejected | ctm-checkers src/ctm_checkers/stack/importer.py:186 | see JSON (usage-counts) |
| options never seen in the corpus: novars, floatnum, realnum, rationalized, hideequiv, hidedomain, comments, assume_pos, assume_real, calculus, basen, mul | inputbase.class.php:270-450 | rejected | ctm-checkers src/ctm_checkers/stack/importer.py:186 | 0 |

### 6.2 Answer tests (all 39 at the pin: `answertest/controller.class.php:36-77`)

Implementation: every test runs in Maxima (`ATxxx` in `stack/maxima/assessment.mac`, `numericaltest.mac`, `stackmaxima.mac:1741-1883`, `stackunits.mac:387-389`) except String/StringSloppy/RegExp, whose operands PHP first stringifies (`at_general_cas_preprepare.class.php:26-72`). Native: the 10 tests below plus PythonChecker pass the importer (ctm-checkers src/ctm_checkers/stack/importer.py:16-18); `compiler-data.json` and `prt_compiler.py` already carry all 39.

| test | status | questions using it |
|---|---|---|
| AlgEquiv | supported | 2169 |
| AlgEquivNouns | rejected (importer.py:16-18) | 0 |
| EqualComAss | supported (only when sans is a bare input name, importer.py:250-253) | 307 |
| EqualComAssRules | rejected (importer.py:16-18) | 9 |
| CasEqual | rejected (importer.py:16-18) | 103 |
| SameType | supported | 2 |
| SubstEquiv | rejected (importer.py:16-18) | 15 |
| SysEquiv | rejected (importer.py:16-18) | 3 |
| Sets | supported | 21 |
| Expanded | rejected (importer.py:16-18) | 4 |
| FacForm | supported (only when sans is a bare input name, importer.py:250-253) | 48 |
| SingleFrac | supported (only when sans is a bare input name, importer.py:250-253) | 27 |
| PartFrac | rejected (importer.py:16-18) | 12 |
| CompSquare | rejected (importer.py:16-18) | 12 |
| PropLogic | rejected (importer.py:16-18) | 10 |
| Equiv | rejected (importer.py:16-18) | 1 |
| EquivFirst | rejected (importer.py:16-18) | 6 |
| GT | rejected (importer.py:16-18) | 11 |
| GTE | rejected (importer.py:16-18) | 10 |
| SigFigsStrict | rejected (importer.py:16-18) | 0 |
| NumAbsolute | supported | 64 |
| NumRelative | supported | 45 |
| NumSigFigs | rejected (importer.py:16-18) | 34 |
| NumDecPlaces | supported | 111 |
| NumDecPlacesWrong | rejected (importer.py:16-18) | 0 |
| Units | rejected (importer.py:16-18) | 5 |
| UnitsStrict | rejected (importer.py:16-18) | 5 |
| UnitsAbsolute | rejected (importer.py:16-18) | 2 |
| UnitsStrictAbsolute | rejected (importer.py:16-18) | 1 |
| UnitsRelative | rejected (importer.py:16-18) | 4 |
| UnitsStrictRelative | rejected (importer.py:16-18) | 1 |
| LowestTerms | supported (only when sans is a bare input name, importer.py:250-253) | 3 |
| Diff | rejected (importer.py:16-18) | 153 |
| Int | rejected (importer.py:16-18) | 121 |
| Antidiff | rejected (importer.py:16-18) | 0 |
| AddConst | rejected (importer.py:16-18) | 0 |
| String | rejected (importer.py:16-18) | 13 |
| StringSloppy | rejected (importer.py:16-18) | 4 |
| Levenshtein | rejected (importer.py:16-18) | 2 |
| SRegExp | rejected (importer.py:16-18) | 0 |
| Validator | rejected (importer.py:16-18) | 0 |
| PythonChecker (CTM extension, not in PHP) | supported | 7 |

### 6.3 PRT features

| feature | PHP | status | ours | q |
|---|---|---|---|---|
| node quiet | potentialresponsetreenode / prt.class.php | supported | prt_compiler.py:207-208 | 262 |
| score modes = + - | prt.class.php:732-748 | supported | importer.py:123-124; prt_compiler.py:211 | 597+620 |
| score mode `*`, score/penalty as CAS expressions | prt.class.php:700-748 | rejected | importer.py:99-106,123-124 | 0 seen |
| per-branch penalty | prt.class.php:705-740 | rejected | importer.py:127-128 | 147 |
| answernote (explicit and generated `prt1-2-T`) | prt.class.php | supported | prt_compiler.py:212 | - |
| feedbackvariables | prt.class.php | supported | author-compiler.mjs:301-304 | 309 |
| autosimplify=0 | prt.class.php | supported | prt_compiler.py:164 | 178 |
| feedbackstyle 0 / 2 / 3 | prt.class.php:131,356-361; renderer.php:514 | rejected | importer.py:146-147 | 5 / 84 / 9 |
| first node not named 0 | questiontype.php:380-408 | rejected | importer.py:121,144 | ~32 |
| multiple PRTs, weights `value` | prt.class.php | supported | question-engine.js:296-309 | - |
| PRT with unattempted inputs | question.php:1308 | SILENT (all-inputs gating) | question-engine.js:258,263 | 148 run-now questions |
| score/penalty rounding | prt.evaluatable.class.php:170 | SILENT (3 d.p.) | prt_compiler.py:224-225 | - |

### 6.4 Question-level options, variables, tests, seeds, security

| feature | PHP | status | ours | q |
|---|---|---|---|---|
| questionsimplify=0 | options.class.php:98-103 | supported | question-engine.js:145 | 177 |
| assumepositive / assumereal | options.class.php:106-119 | supported | question-engine.js:145-146 | 3 / 22 |
| multiplicationsign none | options.class.php:58-64 | SILENT (not applied) | importer.py:34; no `make_multsgn` call | 989 |
| multiplicationsign onum / cross / space | options.class.php:58-64 | rejected | importer.py:34 | 42 / 24 |
| complexno j / symi / symj | options.class.php:66-72 | rejected | importer.py:28 | 2 / 14 / 0 |
| inversetrig, logicsymbol, decimals, scientificnotation, sqrtsign | options.class.php:42-95 | rejected unless default | importer.py:27-36 | 6/2/2/0/1 |
| matrixparens `(` | options.class.php:122-128 | SILENT (rejected only for other values) | importer.py:35 | 3 |
| question variables: `name:expr;` statements | keyval.class.php | supported | author-compiler.mjs:150-164 | - |
| question variables: newline-terminated statements | maximaparser/utils.php:231-250 | rejected | author-compiler.mjs:45-48 | ~569 |
| question variables: functions, loops, if, includes, declarations, reassignment | keyval.class.php | rejected | author-compiler.mjs:110-111,155,157 | 189 fn defs; 52 loops; 64 include |
| rand*, random_permutation, rand_with_prohib ... | stack/maxima/* | supported (allowlisted subset) | author-compiler.mjs:23 | 2145 use rand* |
| seeds: deployedseed order, stack_randseed | questiontype.php; stack_randseed | supported | ctm_stack_native.py:197-216; tests/native/deployed-seeds.py | 2155 |
| qtest inputs / expectations | questiontest.php; questiontestresult.php:160-260 | partial | importer.py:254-263; question-engine.js:120-134,339-348 | 2644 |
| qtest CT: inputs | questiontest.php | rejected | author-compiler.mjs:325 | - |
| author security (teacher) | cassecurity.class.php:249-300 + security-map.json | different model: ~95-name allowlist | author-compiler.mjs:16-26,62-65,76 | - |
| learner security / admission | cassecurity.class.php; maximaparser; inputbase | different model: 34-call allowlist + bounded grammar | admission.js:5; question-engine.js:29-53 | - |
| plot() / stack_include / images / files | plot.php; keyval.class.php:134; file filter | rejected / SILENT (images) | author-compiler.mjs:76 (plot); no PLUGINFILE handling | plot 31; images 127 |

### 6.5 CASText blocks (`stack/cas/castext2/blocks/*.block.php`)

| block | status | questions |
|---|---|---|
| `[[validation]]` | supported (io block) | 2679 |
| `[[input]]` | supported (io block) | 2679 |
| `[[feedback]]` | supported (io block) | 2677 |
| `[[jsxgraph]]` | partial (question text only; subset of params; author-compiler.mjs:250-294) | 119 |
| `[[facts]]` | rejected (compiler.py:84-88; author-compiler.mjs:246) | 25 |
| `[[parsons]]` | rejected (compiler.py:84-88; author-compiler.mjs:246) | 19 |
| `[[include]]` | rejected (compiler.py:84-88; author-compiler.mjs:246) | 15 |
| `[[comment]]` | supported | 12 |
| `[[lang]]` | rejected (compiler.py:84-88; author-compiler.mjs:246) | 12 |
| `[[if]]` | supported | 11 |
| `[[hint]]` | rejected (compiler.py:84-88; author-compiler.mjs:246) | 11 |
| `[[escape]]` | supported | 9 |
| `[[ascii]]` | rejected (compiler.py:84-88; author-compiler.mjs:246) | 9 |
| `[[todo]]` | rejected (compiler.py:84-88; author-compiler.mjs:246) | 7 |
| `[[extractor]]` | rejected (compiler.py:84-88; author-compiler.mjs:246) | 6 |
| `[[else]]` | supported | 5 |
| `[[define]]` | rejected (compiler.py:84-88; author-compiler.mjs:246) | 4 |
| `[[commonstring]]` | rejected (compiler.py:84-88; author-compiler.mjs:246) | 4 |
| `[[reveal]]` | rejected (compiler.py:84-88; author-compiler.mjs:246) | 3 |
| `[[adaptauto]]` | rejected (compiler.py:84-88; author-compiler.mjs:246) | 2 |
| `[[foreach]]` | REJECTED at author-compiler.mjs:246 (but passes compiler.py:86) | 2 |
| `[[template]]` | rejected (compiler.py:84-88; author-compiler.mjs:246) | 2 |
| `[[textdownload]]` | rejected (compiler.py:84-88; author-compiler.mjs:246) | 2 |
| `[[style]]` | rejected (compiler.py:84-88; author-compiler.mjs:246) | 2 |
| `[[adapt]]` | rejected (compiler.py:84-88; author-compiler.mjs:246) | 2 |
| `[[javascript]]` | rejected (compiler.py:84-88; author-compiler.mjs:246) | 1 |
| `[[debug]]` | rejected (compiler.py:84-88; author-compiler.mjs:246) | 1 |
| `[[adaptbutton]]` | rejected (compiler.py:84-88; author-compiler.mjs:246) | 1 |
| `[[geogebra]]` | rejected (compiler.py:84-88; author-compiler.mjs:246) | 1 |
| `[[elif]]` | supported (as `if` branch) | 1 |
| `[[filter]]` | rejected (compiler.py:84-88; author-compiler.mjs:246) | 1 |
| `[[quid]]` | rejected (compiler.py:84-88; author-compiler.mjs:246) | 1 |
| `{@..@}` / `{#..#}` | supported (latex/raw blocks, author-compiler.mjs:226-234) | 2426 / 193 |
| PHP-only blocks never seen in the corpus (adapt*, cors, iframe, javascript, jsstring, script, style, template, demarkdown, ...) | rejected | 0-1 |

## 7. Method, scope and caveats

* **Corpus.** All `*.xml` under ctm-checkers `examples/stack` (all subfolders), ctm-stack `native-questions/`, and moodle-qtype_stack `samplequestions/` and `tests/behat/` (4214 XML files; each STACK question is one row; 1,296 files hold only non-STACK question types and 243 only category entries; both excluded). STACK's `doc/` has no XML export (its JSXGraph examples are in `samplequestions/stacklibrary/Doc-Examples/Specialist-Tools-Docs/JSXgraphs` and `samplequestions/stackdemo/40-JSX_graph_interactive.xml`). Also exist but were not run: YAML questions (`tests/fixtures/*.yml`, `api/`) and `.mbz` backups.
* **Pipeline.** (1) `compiler.model()` of ctm-stack with the importer's `_check` patched to *record* instead of raise, so every structural blocker is listed; (2) the pinned `author-compiler.mjs` copied with `fail()` made non-throwing and per-section try/catch (verified: pass/fail agrees with the real `compile_model` on 59 of 60 random questions; the one difference was a `question test` input fallback the real code swallows, now filtered out); statement lists get `;` inserted at line ends first so deeper blockers are visible; (3) the real Python PRT compiler plus `QuestionCompiler.seed(1)` in a shared runtime-v3 session for every question with no static blocker.
* **First vs all blockers.** The real build prints only the first blocker; "blocked" counts above use all blockers found. Blockers hidden behind an earlier parse failure are only found after the newline-`;` emulation, and runtime-only blockers of statically blocked questions are unknown, hence the 0.71-0.84 factor in section 1 (section 5 measures it for the cheapest gates).
* **Seed 1 only; reachable-statement coverage.** Differences that need other seeds or other learner inputs are not seen.
* **Not measured:** MathJax/LaTeX output equality for rendered text (section 4 item 2 is a spot measurement), the SymPy backend, PythonChecker questions' block checkers, the 2 PythonChecker questions need a `.qmd` `checker:`.
* **Measured on unmodified checkouts:** STACK at the pin, ctm-stack at `eaff656` and ctm-checkers at `8ece8a1`. The per-question rows are in `2026-12-06-php-gap-inventory.json.gz` (keys: group, file, question, status, first_blocker, first_gap, gaps, families, blockers, dynamic, experiment_x). The measurement scripts are not part of the repository.
