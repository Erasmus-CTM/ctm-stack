# SymPy and Maxima: per-backend conformance before the default switch

Run on 2026-11-19 for CTM Assessment 1.0.0, on branch `claude/nice-dirac-uz5r4x` from `main` at
[`7b68ec8`](https://github.com/Erasmus-CTM/ctm-stack/commit/7b68ec8), with the dependency commits of
this branch's `.github/pins.json`: ctm-libs `972cae3`, ctm-checkers `4cff6aa` (0.12.0.dev0) and the
umbrella `8a779d4`. The owner's decision is that native Maxima becomes the default for online builds
once this check shows no unexplained verdict difference on the questions both backends prepare. It
shows none, so the default is switched (`_extensions/ctm-stack/ctm-stack.lua`).

**What this check is, and is not.** It is a per-backend conformance check: each backend prepares
the example questions and runs STACK's own XML question tests, and the full-mark teacher vector, on
its own seeds (1–3). The backends own different seed sequences and draw different variants, so the
check compares, per question, whether each backend passes STACK's tests; it is not grading parity of
identical variants. No variant was graded by both backends, and no learner answer beyond the XML
tests was compared. The file name (`…-parity.md`) and the harness name (`tests/native/parity.py`)
predate this wording.

The default no longer prepares six example questions that SymPy prepares; a build with them stops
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
stops without a staged runtime) passed: 75 tests. `scripts/check-host-sympy.py --libs _ctm-libs-source`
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

The full run took 1,183 s. `python-checker.xml` was then rerun on its own (`--only python-checker.xml`)
once the harness supplied its checker; its row below is that run.

| | SymPy | Maxima |
|---|---|---|
| Questions prepared (of 59) | 48 | 46 |
| All three seeds accepted (XML tests and teacher vector) | 47 | 45 |
| XML tests passing on every seed | 158 of 160 | 139 of 142 |
| Prepared by both | 42 (135 XML tests) | |
| Prepared by this backend only | 6 | 4 |
| Prepared by neither | 7 | |

**Questions both prepare where the backends' XML test results differ: one, explained.** In `corpus/AlgMap-8-10.xml`
SymPy fails tests 1 and 2 on seeds 2 and 3 (expected `1-0-T`, actual `1-0-F | 1-1-F`), and Maxima
passes all four on its seeds 1–3. The seeds are not the same variants: SymPy's seeds 2 and 3 draw a
teacher answer with no denominator (`6*(x+y)`, `4*(x+y)`), Maxima's seeds 1–3 all draw fractions. Native
Maxima seed 14 draws `6*y+6*t`, and STACK's own `ATSingleFrac` in runtime-v3 then gives the same result
as SymPy: tests 1 and 2 fail with `1-0-F | 1-1-F`, tests 3 and 4 pass. The upstream question's own
tests fail for such variants in STACK too, as the [rational audit](rational-audit.md) recorded; both
backends reject those seeds at build time. This is not a backend difference.

No other XML test, teacher vector or seed acceptance differs on the 42 questions both prepare, each
on its own backend's seeds.

Each backend stops the build, with a diagnostic, for the questions it does not prepare; neither
substitutes the other. Prepared by SymPy only: the two null-space questions (`nullspace_basis` is a
ctm-checkers author function, not STACK's), the two collection questions (an input named `sequence`
collides with a native function), and the two HELM samples, whose question variables omit semicolons
between lines (STACK inserts them; the native frontend does not yet). Prepared by Maxima only:
`7.3.26` (an HTML `style` attribute), `AlgMap-12.1` and `Matrices_find det 2*2` (author syntax the SymPy
engine lacks), whose XML tests pass natively, and `Inequality_1`, whose inequality answers the shared
learner admission refuses, so every native seed is rejected and the build stops. Neither prepares
`AlgMap-3.1` (`EqualComAssRules`), `AlgMap-3.3` and `AlgMap-5.1` (assigning `simp`), `AlgMap-7.10` (a
reassigned variable), `AlgMap-15.1` (`?` syntax), `Limits_1` (branch penalties) or
`Numerical input (min sf)` (input options).

Under the new default, the six SymPy-only questions (`course-b-nullspace`, `course-c-nullspace`,
`finite-collections`, `finite-author-helpers`, `upstream/bodmas`, `upstream/rounding-three-dp`) stop a
build with the hint to choose `cas: sympy`. The site sets `stack: cas: sympy`, so its pages are
unchanged. A course whose cards have no `cas:` and whose variants were approved under SymPy also
stops publishing under the default, since Maxima does not replay SymPy approvals: set
`stack: cas: sympy` before upgrading, or review the variants again under Maxima.

| Question | File | SymPy XML tests (its seeds) | Maxima XML tests (its seeds) | XML tests whose results differ |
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
| 7.3.26 (Write sim. eqns. with matrices) | `corpus/7-3-26-(Write-sim-eqns-with-matrices).xml` | not prepared: 7.3.26 (Write sim. eqns. with matrices): questiontext: unsupported HTML attribute 'style' on <ul> | 1/1 | – |
| AlgMap-1.5 | `corpus/AlgMap-1-5.xml` | 2/2 | 2/2 | – |
| AlgMap-1.6 | `corpus/AlgMap-1-6.xml` | 2/2 | 2/2 | – |
| AlgMap-10.1 | `corpus/AlgMap-10-1.xml` | 2/2 | 2/2 | – |
| AlgMap-11.1 | `corpus/AlgMap-11-1.xml` | 1/1 | 1/1 | – |
| AlgMap-11.8 | `corpus/AlgMap-11-8.xml` | 2/2 | 2/2 | – |
| AlgMap-12.1 | `corpus/AlgMap-12-1.xml` | not prepared: AlgMap-12.1: AlgMap-12.1: questionvariables/statement[3]: Unexpected character '.' (U+002E) at position 1 | 1/1 | – |
| AlgMap-13.1 | `corpus/AlgMap-13-1-.xml` | 2/2 | 2/2 | – |
| AlgMap-14.1 | `corpus/AlgMap-14-1.xml` | 3/3 | 3/3 | – |
| AlgMap-15.1 | `corpus/AlgMap-15-1.xml` | not prepared: AlgMap-15.1: instantiation: Unexpected character '?' (U+003F) at position 1 | not prepared: question/prt/prt1/n/0/student: unsupported Maxima syntax: | – |
| AlgMap-2.1 | `corpus/AlgMap-2-1.xml` | 2/2 | 2/2 | – |
| AlgMap-2.5 | `corpus/AlgMap-2-5.xml` | 2/2 | 2/2 | – |
| AlgMap-3.1 | `corpus/AlgMap-3-1.xml` | not prepared: AlgMap-3.1: prt[prt1]/node[0]/answertest: unsupported answer test 'EqualComAssRules' | not prepared: AlgMap-3.1: prt[prt1]/node[0]/answertest: unsupported answer test 'EqualComAssRules' | – |
| AlgMap-3.3 | `corpus/AlgMap-3-3.xml` | not prepared: AlgMap-3.3: questionvariables[simp]: reassigned variable is unsupported | not prepared: question/variables: reserved or unsupported native name simp | – |
| AlgMap-4.1 | `corpus/AlgMap-4-1.xml` | 2/2 | 2/2 | – |
| AlgMap-4.13 | `corpus/AlgMap-4-13.xml` | 4/4 | 4/4 | – |
| AlgMap-5.1 | `corpus/AlgMap-5-1.xml` | not prepared: AlgMap-5.1: questionvariables[simp]: reassigned variable is unsupported | not prepared: question/variables: reserved or unsupported native name simp | – |
| AlgMap-6.4 | `corpus/AlgMap-6-4.xml` | 3/3 | 3/3 | – |
| AlgMap-6.7 | `corpus/AlgMap-6-7.xml` | 2/2 | 2/2 | – |
| AlgMap-7.1 | `corpus/AlgMap-7-1.xml` | 2/2 | 2/2 | – |
| AlgMap-7.10 | `corpus/AlgMap-7-10.xml` | not prepared: AlgMap-7.10: questionvariables[ta]: reassigned variable is unsupported | not prepared: question/variables: reassigned question variable ta | – |
| AlgMap-8.10 | `corpus/AlgMap-8-10.xml` | 2/4 (1/3 seeds accepted) | 4/4 | 1, 2 |
| AlgMap-8.5 | `corpus/AlgMap-8-5.xml` | 4/4 | 4/4 | – |
| AlgMap-9.1 | `corpus/AlgMap-9-1.xml` | 1/1 | 1/1 | – |
| AlgMap-9.6 | `corpus/AlgMap-9-6.xml` | 1/1 | 1/1 | – |
| Complex_Convert_1 | `corpus/Complex_Convert_1.xml` | 2/2 | 2/2 | – |
| Inequality_1 | `corpus/Inequality_1.xml` | not prepared: Inequality_1: Inequality_1: questionvariables/statement[5]: Unexpected character '>' (U+003E) at position 1 | 0/3 (0/3 seeds accepted) | – |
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
  backend, each on its own variants: not the same variants on both backends, arbitrary learner answers
  or Moodle's deployed seeds.
