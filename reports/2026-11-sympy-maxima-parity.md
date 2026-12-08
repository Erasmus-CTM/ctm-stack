# SymPy and Maxima: per-backend conformance before the default switch

Run on 2026-11-19 for CTM Assessment 1.0.0, on branch `claude/nice-dirac-uz5r4x` from `main` at
[`7b68ec8`](https://github.com/Erasmus-CTM/ctm-stack/commit/7b68ec8), with the dependency commits of
this branch's `.github/pins.json`: ctm-libs `972cae3`, ctm-checkers `4cff6aa` (0.12.0.dev0) and the
umbrella `8a779d4` (the pins have since moved to the review set, ctm-libs `3916076`, ctm-checkers `8ece8a1`, umbrella `e2c6345`; this check was not re-run on them, CI runs the native suite on them). Decision D4 of the
[Release 1.0 plan](https://github.com/Erasmus-CTM/ctm-assessment/blob/claude/nice-dirac-uz5r4x/docs/consolidation/2026-11-release-1.0-plan.md)
(19 Nov 2026) is `cas: maxima` by default in online builds; this check was its condition, that no
unexplained verdict difference remains on the questions both backends prepare. It shows none, and the
default is switched (`_extensions/ctm-stack/ctm-stack.lua`).

**Dated record.** The counts and the table in this report are those of the 19 Nov run (and its 6 Dec repeat) on the engine of that time. The current figures are in [`reports/native/parity.md`](native/parity.md) and `parity.json`, rerun after STACK PHP parity batch 5, and are printed on the [native corpus page](../native/corpus.qmd); where this report says that a question is not prepared by Maxima, read that table.

Terms. A backend *prepares* a question when it loads it and instantiates it without an error about the
whole question; a question is *publishable* by a backend when, besides, every seed 1–3 is accepted (the
XML question tests and the full-mark teacher vector pass), which is what a build needs. The two differ: Maxima
prepares `Inequality_1` but rejects every one of its seeds, so no build of it can publish.

**What this check is, and is not.** It is a per-backend conformance check: each backend prepares
the example questions and runs STACK's own XML question tests, and the full-mark teacher vector, on
its own seeds (1–3). The backends own different seed sequences and draw different variants, so the
check compares, per question, whether each backend passes STACK's tests; it is not grading parity of
identical variants. No variant was graded by both backends, and no learner answer beyond the XML
tests was compared. The file name (`…-parity.md`) and the harness name (`tests/native/parity.py`)
predate this wording.

The default no longer publishes six example questions that SymPy publishes; a build with them stops
and says to choose `cas: sympy`: `course-b-nullspace`, `course-c-nullspace`, `finite-collections`,
`finite-author-helpers`, `upstream/bodmas` and `upstream/rounding-three-dp` (reasons below).

## Setup

Local, without GitHub Actions: Node 22.23.5 (CI 22.16.0), Python 3.13.18 (CI 3.12), SymPy 1.13.3,
Quarto 1.8.27, PHP 8.3.6, Linux with four cores. ctm-libs and ctm-checkers were exported at the pins
(`git archive`) into `_ctm-libs-source/` and `_ctm-checkers-source/` and installed as
`.github/actions/ctm-dependencies` does (`quarto add`, `tools/build_authoring.py
--install-extension`; the bootstrap is byte-identical to ctm-libs'), with `CTM_LIBS_EXTENSION`,
`CTM_CHECKERS_EXTENSION`, `CTM_CHECKERS_SOURCE` and `CTM_COMPONENT_DEV=1` set.

runtime-v3 was staged as `native-questions.yml` does. The release record's SHA-256 is
`c508649d6b6bea2f4df8de9632525ebaa0e4b1504a9782ddf6b10b14d165692c`, the value of
`native/release.json`; STACK is at `33383047af39c204bf4442802a058f8b918b2b1b`.

```sh
curl -sSfLO https://github.com/Erasmus-CTM/stack-wasm-maxima/releases/download/runtime-v3/maxima-runtime-v3.json   # in .cache/release
curl -sSfLO https://github.com/Erasmus-CTM/stack-wasm-maxima/releases/download/runtime-v3/maxima-runtime-v3.tar.gz
git clone https://github.com/maths/moodle-qtype_stack.git .cache/stack
git -C .cache/stack checkout --detach 33383047af39c204bf4442802a058f8b918b2b1b
python _extensions/ctm-stack/stage-native.py --release .cache/release --stack-source .cache/stack --output .cache/native-v3
```

The new `--download` mode staged a byte-identical package (`diff -r`) from the release and a
`git archive` tarball of the same commit. Its own download of GitHub's source tarball
(`codeload.github.com`) could not be tried: this machine's network refuses that host.

## Native question suite

Every step of `native-questions.yml` was run with these commands, in Chromium only:

| Step | Result |
|---|---|
| `node tools/compiler/generate.mjs .cache/stack --check` | passed |
| `pytest tests/native/test_prt_compiler.py test_compiler_frontend.py test_host_sympy.py` | 17 passed |
| `author-compiler`, `pin`, `card-adapter`, `question-engine`, `python-checker` (`node tests/native/*.test.mjs`) | all passed |
| `function-security.mjs`, `exact-replay.mjs` | passed (13 security cases) |
| `prt-audit.mjs` (Python emitter) | 2,572 verdict assignments passed |
| `continuation-audit.py` / `.mjs` | 34 cases passed |
| `oracle/run-adversarial.py` (upstream PHP compiler, PHP 8.3.6) | 2,572 graph verdicts, 0 mismatches, 0 question-test rounding mismatches |
| `producer-integration.py` | 7 checks passed |
| `families.py` | 6 families, 20 XML tests and teacher vectors passed |
| `python-integration.py`, `python-budget.py` | passed (5 cases; 2 budget samples within 30 s) |
| `render-card.py`, `render-python-card.py` | rendered; the native card now uses the default and the project's `_ctm-stack-native/` |
| `card-browser.py --browser chromium` | 9 checks passed |
| `python-card-browser.py --browser chromium` | **not passed here**: the card's Pyodide comes from `cdn.jsdelivr.net`, which this machine's network refuses |
| Firefox and WebKit | not run: no such browsers are installed here |

From `native-foundation.yml`: `session.test.mjs` passed and `integration.mjs` replayed all 327
programs exactly. The repository's `pytest tests` (the site render with SymPy cards, and the new test that the default
stops without a staged runtime) passed: 75 tests on 19 November, 95 on 6 December after this
branch's review fixes (no skips; a count that changes as tests are added). `scripts/check-host-sympy.py --libs _ctm-libs-source`
passed at the new ctm-libs pin.
The site's browser checks need Pyodide and were not run.

## Per-backend conformance

`tests/native/parity.py` prepares every STACK question of ctm-checkers' `examples/stack/` (the folders
this site copies: the top level, `upstream/`, `corpus/` and `corrected/`; 59 files, one question each)
with both backends: SymPy through `ctm_checkers.stack.variants.seed_record`, Maxima through
`ctm_stack_native.NativeBackend`, the producers of a real build. For seeds 1–3 of each backend it runs
the XML question tests and the full-mark teacher vector. The backends own different seed sequences, so
each backend's verdicts against STACK's expectations are compared, not values or the grading of a
shared variant. An XML test's expectation is STACK's own result. The one question
that needs a block `checker:` (`python-checker.xml`) gets the one `examples.qmd` gives it.

```sh
python tests/native/parity.py --checkers "$CTM_CHECKERS_EXTENSION" --runtime .cache/native-v3 \
  --sources _ctm-checkers-source/examples/stack --seeds 3 \
  --output test-results/native-questions/parity.json --markdown parity.md
```

The full run, repeated on 2026-12-06 with the harness as changed below (same pins, same machine),
took 1,123 s. Its first version, run on 19 November, ended a SymPy question at the first exception on any
seed ("not prepared"); a failure on one seed is now that seed's rejection on both sides, which is how a
question rejected on every seed shows (below). The table's last column also lists the teacher vector and
the number of accepted seeds when they differ, not only the XML tests. It covers questions on which both
backends accept at least one seed; a backend that rejects every seed prepares the question for no build,
which is a gap, not a difference. Seed acceptance and teacher vectors are compared, but not the learner
answers beyond STACK's own XML tests.

| | SymPy | Maxima |
|---|---|---|
| Questions prepared (of 59) | 53 | 46 |
| Publishable on seeds 1–3 (every seed accepted, XML tests and teacher vector) | 47 | 45 |
| XML tests passing on every seed (questions with an accepted seed) | 158 of 160 | 139 of 139 |
| Publishable by both | 41 (131 XML tests) | |
| Publishable by this backend only | 6 | 3, and `AlgMap-8-10` on seeds 1–3 only (below) |
| Publishable by neither | 8 | |

**Questions on which both backends accept a seed and the results differ: one, explained.** In `corpus/AlgMap-8-10.xml`
SymPy fails tests 1 and 2 on seeds 2 and 3 (expected `1-0-T`, actual `1-0-F | 1-1-F`; one of three seeds
accepted), and Maxima passes all four on its seeds 1–3. The seeds are not the same variants: SymPy's seeds 2 and 3 draw a
teacher answer with no denominator (`6*(x+y)`, `4*(x+y)`), Maxima's seeds 1–3 all draw fractions. Native
Maxima seed 14 draws `6*y+6*t`, and STACK's own `ATSingleFrac` in runtime-v3 then gives the same result
as SymPy: tests 1 and 2 fail with `1-0-F | 1-1-F`, tests 3 and 4 pass. Two separate things are on record and
neither is a result of this harness. The [rational audit](rational-audit.md) records only that CTM's SymPy
adapter leaves test mismatches on its seed 1856951054 of this question. The seed-14 observation is one native
run made for this report, outside `parity.py` (which runs seeds 1–3): it shows that the upstream tests fail
on such a variant under STACK's own `SingleFrac` test in runtime-v3, not that they fail in Moodle. A build
rejects such a seed on either backend, so neither can publish a full batch of this question; Maxima's
three seeds are only the first three. This is not a backend difference.

On the other 41 questions where both backends are publishable, no XML test, teacher vector or seed
acceptance differs, each on its own backend's seeds.

Each backend stops the build, with a diagnostic, for the questions it does not prepare or whose seeds it
rejects; neither substitutes the other. Publishable by SymPy only: the two null-space questions
(`nullspace_basis` is a ctm-checkers author function, not STACK's), the two collection questions (an input
named `sequence` collides with a native function), and the two HELM samples, whose question variables omit
semicolons between lines (CTM's native frontend requires the semicolons). Publishable by Maxima only
(three, apart from that): `7.3.26` (an HTML `style` attribute, which SymPy rejects on every seed), `AlgMap-12.1` and
`Matrices_find det 2*2` (author syntax the SymPy engine lacks), whose XML tests pass natively; and,
on seeds 1–3 only, `AlgMap-8-10`, above. Prepared but not publishable: `Inequality_1` by Maxima, whose
inequality answers the shared learner admission refuses, so every native seed is rejected and the build
stops. Publishable by neither: that one, and `AlgMap-3.1` (`EqualComAssRules`), `AlgMap-3.3` and
`AlgMap-5.1` (assigning `simp`), `AlgMap-7.10` (a reassigned variable), `AlgMap-15.1` (`?` syntax),
`Limits_1` (branch penalties) and `Numerical input (min sf)` (input options).

Under the new default, the six SymPy-only questions (`course-b-nullspace`, `course-c-nullspace`,
`finite-collections`, `finite-author-helpers`, `upstream/bodmas`, `upstream/rounding-three-dp`) stop a
build with the hint to choose `cas: sympy`. The site sets `stack: cas: sympy`, so its pages are
unchanged. A course whose cards have no `cas:` and whose variants were approved under SymPy also
stops publishing under the default, since Maxima does not replay SymPy approvals: set
`stack: cas: sympy` before upgrading, or review the variants again under Maxima.

| Question | File | SymPy XML tests | Maxima XML tests | Differences (XML tests, teacher vector, seeds accepted) |
|---|---|---|---|---|
| Boolean equivalence | `boolean-equivalence.xml` | 4/4 | 4/4 | – |
| Bounded matrices | `bounded-matrices.xml` | 2/2 | 2/2 | – |
| A basis for the null space of B | `course-b-nullspace.xml` | 5/5 | not prepared: input/ans/teacher: unsupported native author call nullspace_basis | – |
| Rank and pivot columns of B | `course-b-rank-pivots.xml` | 4/4 | 4/4 | – |
| A basis for the null space of C | `course-c-nullspace.xml` | 9/9 | not prepared: input/ans/teacher: unsupported native author call nullspace_basis | – |
| A nonidentity integer matrix with determinant one | `determinant-one.xml` | 7/7 | 7/7 | – |
| Finite author helpers | `finite-author-helpers.xml` | 4/4 | not prepared: input: reserved or unsupported native name sequence | – |
| Finite scalar collections | `finite-collections.xml` | 4/4 | not prepared: input: reserved or unsupported native name sequence | – |
| Hyperbolic equivalence | `hyperbolic-equivalence.xml` | 4/4 | 4/4 | – |
| Nested finite collections | `nested-collections.xml` | 4/4 | 4/4 | – |
| Rectangle and triangle measurements | `numerical-measurement.xml` | 3/3 | 3/3 | – |
| Expand a product (form-sensitive) | `polynomial-expansion.xml` | 3/3 | 3/3 | – |
| A positive integer multiple (PythonChecker) | `python-checker.xml` | 4/4 | 4/4 | – |
| Equivalent rational expression | `rational-equivalence.xml` | 3/3 | 3/3 | – |
| Hermitian symmetry and positive definiteness separately | `symmetric-positive-definite-prt.xml` | 14/14 | 14/14 | – |
| A positive definite matrix | `symmetric-positive-definite.xml` | 14/14 | 14/14 | – |
| Zero product equations | `zero-product.xml` | 4/4 | 4/4 | – |
| AlgMap-6.1 | `upstream/algmap-6-1.xml` | 2/2 | 2/2 | – |
| 1.1.4.T2 BODMAS | `upstream/bodmas.xml` | 1/1 | not prepared: question/variables: unsupported Maxima syntax: | – |
| 1.1.3.T1 Rounding to n Decimal Places | `upstream/rounding-three-dp.xml` | 2/2 | not prepared: question/variables: unsupported Maxima syntax: | – |
| 7.3.26 (Write sim. eqns. with matrices) | `corpus/7-3-26-(Write-sim-eqns-with-matrices).xml` | rejects every seed: 7.3.26 (Write sim. eqns. with matrices): questiontext: unsupported HTML attribute 'style' on `<ul>` | 1/1 | – |
| AlgMap-1.5 | `corpus/AlgMap-1-5.xml` | 2/2 | 2/2 | – |
| AlgMap-1.6 | `corpus/AlgMap-1-6.xml` | 2/2 | 2/2 | – |
| AlgMap-10.1 | `corpus/AlgMap-10-1.xml` | 2/2 | 2/2 | – |
| AlgMap-11.1 | `corpus/AlgMap-11-1.xml` | 1/1 | 1/1 | – |
| AlgMap-11.8 | `corpus/AlgMap-11-8.xml` | 2/2 | 2/2 | – |
| AlgMap-12.1 | `corpus/AlgMap-12-1.xml` | not prepared: AlgMap-12.1: AlgMap-12.1: questionvariables/statement[3]: Unexpected character '.' (U+002E) at position 1 | 1/1 | – |
| AlgMap-13.1 | `corpus/AlgMap-13-1-.xml` | 2/2 | 2/2 | – |
| AlgMap-14.1 | `corpus/AlgMap-14-1.xml` | 3/3 | 3/3 | – |
| AlgMap-15.1 | `corpus/AlgMap-15-1.xml` | rejects every seed: AlgMap-15.1: instantiation: Unexpected character '?' (U+003F) at position 1 | not prepared: question/prt/prt1/n/0/student: unsupported Maxima syntax: | – |
| AlgMap-2.1 | `corpus/AlgMap-2-1.xml` | 2/2 | 2/2 | – |
| AlgMap-2.5 | `corpus/AlgMap-2-5.xml` | 2/2 | 2/2 | – |
| AlgMap-3.1 | `corpus/AlgMap-3-1.xml` | not prepared: AlgMap-3.1: prt[prt1]/node[0]/answertest: unsupported answer test 'EqualComAssRules' | not prepared: AlgMap-3.1: prt[prt1]/node[0]/answertest: unsupported answer test 'EqualComAssRules' | – |
| AlgMap-3.3 | `corpus/AlgMap-3-3.xml` | rejects every seed: AlgMap-3.3: questionvariables[simp]: reassigned variable is unsupported | not prepared: question/variables: reserved or unsupported native name simp | – |
| AlgMap-4.1 | `corpus/AlgMap-4-1.xml` | 2/2 | 2/2 | – |
| AlgMap-4.13 | `corpus/AlgMap-4-13.xml` | 4/4 | 4/4 | – |
| AlgMap-5.1 | `corpus/AlgMap-5-1.xml` | rejects every seed: AlgMap-5.1: questionvariables[simp]: reassigned variable is unsupported | not prepared: question/variables: reserved or unsupported native name simp | – |
| AlgMap-6.4 | `corpus/AlgMap-6-4.xml` | 3/3 | 3/3 | – |
| AlgMap-6.7 | `corpus/AlgMap-6-7.xml` | 2/2 | 2/2 | – |
| AlgMap-7.1 | `corpus/AlgMap-7-1.xml` | 2/2 | 2/2 | – |
| AlgMap-7.10 | `corpus/AlgMap-7-10.xml` | rejects every seed: AlgMap-7.10: questionvariables[ta]: reassigned variable is unsupported | not prepared: question/variables: reassigned question variable ta | – |
| AlgMap-8.10 | `corpus/AlgMap-8-10.xml` | 2/4 (1/3 seeds accepted) | 4/4 | 1, 2, seeds accepted |
| AlgMap-8.5 | `corpus/AlgMap-8-5.xml` | 4/4 | 4/4 | – |
| AlgMap-9.1 | `corpus/AlgMap-9-1.xml` | 1/1 | 1/1 | – |
| AlgMap-9.6 | `corpus/AlgMap-9-6.xml` | 1/1 | 1/1 | – |
| Complex_Convert_1 | `corpus/Complex_Convert_1.xml` | 2/2 | 2/2 | – |
| Inequality_1 | `corpus/Inequality_1.xml` | not prepared: Inequality_1: Inequality_1: questionvariables/statement[5]: Unexpected character '>' (U+003E) at position 1 | rejects every seed: Native compiler: seed=1: XML question tests failed | – |
| Limits_1 | `corpus/Limits_1.xml` | not prepared: Limits_1: prt[Result]/node[0]/truepenalty: branch-specific penalties are unsupported | not prepared: Limits_1: prt[Result]/node[0]/truepenalty: branch-specific penalties are unsupported | – |
| LinearAlgebra_elementary_1 | `corpus/LinearAlgebra_elementary_1.xml` | 2/2 | 2/2 | – |
| LinearAlgebra_elementary_2 | `corpus/LinearAlgebra_elementary_2.xml` | 2/2 | 2/2 | – |
| LinearAlgebra_elementary_3 | `corpus/LinearAlgebra_elementary_3.xml` | 2/2 | 2/2 | – |
| LinearAlgebra_elementary_4 | `corpus/LinearAlgebra_elementary_4.xml` | 2/2 | 2/2 | – |
| Logs_1 | `corpus/Logs_1.xml` | 3/3 | 3/3 | – |
| Matrices_find det 2*2 | `corpus/Matrices_find-det-2-2.xml` | not prepared: Matrices_find det 2*2: Matrices_find det 2*2: questionvariables/statement[5]: Function determinant is not allo | 2/2 | – |
| Numerical input (min sf) | `corpus/Numerical_input_min_sf.xml` | not prepared: Numerical input (min sf): input[ans1]/options: input-specific options are unsupported | not prepared: Numerical input (min sf): input[ans1]/options: input-specific options are unsupported | – |
| 7.3.26 (Write sim. eqns. with matrices) (presentation teaching copy) | `corrected/7-3-26-(Write-sim-eqns-with-matrices).xml` | 1/1 | 1/1 | – |
| AlgMap-1.5 (corrected teaching copy) | `corrected/AlgMap-1-5.xml` | 2/2 | 2/2 | – |
| AlgMap-2.5 (corrected teaching copy) | `corrected/AlgMap-2-5.xml` | 3/3 | 3/3 | – |
| AlgMap-6.4 (corrected teaching copy) | `corrected/AlgMap-6-4.xml` | 3/3 | 3/3 | – |

## Moodle's deployed seeds

Added on 6 December (decision of the owner). STACK starts a variant with `stack_randseed(seed)` (PHP
`cassession2.class.php`, which then evaluates the question variables); the native runtime does the same,
so a seed N of a question's `<deployedseed>` list should draw the variant Moodle drew. The producer now offers
those seeds first, in XML order, then its own sequence (`NativeBackend.propose`; SymPy keeps its own
seeds, which never reproduced Moodle's).

Evidence, from `tests/native/deployed-seeds.py`: for the first three deployed seeds of every example
question that native Maxima prepares and that has any, the native `prepare-seed` and a stock Maxima 5.46
(SBCL, Ubuntu's package) with the unchanged STACK library at `33383047af39c204bf4442802a058f8b918b2b1b`
(`stack_randseed(seed)`, then the question variables, with `simp` as the question sets it) give the same
value, with no mismatch. Counted by what is independent:

| | questions | seeds | question-variable values |
|---|---|---|---|
| compared, raw (35 questions, 3 seeds each) | 35 | 105 | 486 |
| equal, raw | 35 | 105 | 483 |
| equal, distinct | 32 | 96 | 417 |
| of which Moodle exports (`upstream/`, `corpus/`, `corrected/`), raw, all equal | 28 | 84 | 444 |
| of which Moodle exports, distinct | 25 | 75 | 378 |
| of which project examples (top folder), distinct, equal | 7 | 21 | 39 |

"Distinct" counts a question once by its question variables and `simp` setting (the three `corrected/` teaching
copies of `7.3.26`, `AlgMap-1.5` and `AlgMap-2.5` have the variables and seeds of their `corpus/` originals) and
a value once per question and seed. The strongest evidence is the Moodle column: 25 distinct questions, 75
seeds that Moodle itself drew, 378 values. The seven project examples (`finite-*`, `hyperbolic-equivalence`,
`nested-collections`, `numerical-measurement`, `polynomial-expansion`, `rational-equivalence`, `zero-product`) carry
seeds 17, 29 and 47 that were typed in, not Moodle's, and several of their variables are not random; they show
that the two evaluations agree, not that Moodle's draw is reproduced. Non-random variables (`v:x`) are
counted in the values.

Three values differ and are not counted as equal: `ta:not(a and b)` of `boolean-equivalence.xml` (a project
example without a random call, so it does not depend on the draw) stays `not (a and b)` natively, with the
noun operators, where a stock Maxima evaluates the plain operators to `not a or not b`.

Values are compared after writing the noun operators STACK uses for `and`, `or` and `not` (`nounand` and the
like) as the plain names on both sides. An earlier version skipped every value that contained the text `noun`,
which dropped `Inequality_1`'s `correctanswer`, `wronganswer1` and `wronganswer2`; those depend on the random
`n1` and `n2`, and they now compare equal on all three seeds. Seeds 1, 2, 3 and 14 of `polynomial-expansion.xml` were
checked by hand the same way. Native is Maxima 5.49 on ECL, so the draw does not depend on the Lisp or on 5.46
against 5.49.

The comparison is of the draw only: `prepare-seed` runs no XML question tests, so a seed whose tests fail is still
compared. `Inequality_1` is such a question: native Maxima prepares it, compares equal on its three deployed
seeds, and rejects every seed in its XML tests, so no build of it publishes. `NativeBackend.propose` skips a
deployed seed that fails its tests and says so in the batch's skipped list.

Not shown: no PHP and no Moodle ran, so the evidence is for the Maxima step, not for a Moodle
attempt's other state; the Moodle servers' own Maxima version is unknown (the same draw on 5.46/SBCL and
5.49/ECL is what is shown); questions the native frontend does not prepare (10 with deployed seeds)
are not covered; and a seed is compared by its question variables, not by rendered text or grading.

## S-8: full GC stress

**Passed.** `node tests/native/gc-stress.mjs .cache/native-v3 test-results/native/programs.json
test-results/native/gc-stress.json`, the step `native-foundation.yml` runs for runtime and staging
changes, against the staged package above: GC_FREE_SPACE_DIVISOR 1000, the eight previously failing
`[1,1]`/`[2,2]` validations 400 times (3,200 calls), then all 327 replay programs, with no deviation.
The GC counters went from `[48, 0, false]` before to `[3457338200, 61742, true]` after, so collection
occurred during the calls. It took 2,711 s (startup 105 s), on a machine running the parity check and
the site tests at the same time.

## Not run or blocked

- `stage-native.py --download` against `codeload.github.com` (refused by this machine's network);
  the tarball path was checked with a local `git archive` of the pinned commit, and CI now checks it
  the same way.
- `python-card-browser.py` and the site's browser tests (Pyodide from `cdn.jsdelivr.net` is refused
  here), and every browser test in Firefox and WebKit.
- The check covers the example questions' own XML tests and teacher vectors on three seeds per
  backend, each on its own variants: not the same variants on both backends or arbitrary learner
  answers. Moodle's deployed seeds are compared on question variables only, above, against a stock
  Maxima, not against PHP or Moodle.
