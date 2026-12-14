# Measurement pipeline

These scripts reproduce the numbers in `reports/native/2026-12-06-php-gap-inventory.*`
(`after_batch1`, `after_batch2`, and so on up to `after_batch8`): for every question of a list of Moodle XML files, does the native
frontend build it, does it run on runtime-v4 at seed 1, and do its own XML tests and the teacher
full-mark check pass.

1. `python tools/build.py` in ctm-checkers (folder `_extensions/ctm-checkers`), and stage the native
   runtime package (`_extensions/ctm-stack/stage-native.py`); set `CTM_STACK_NATIVE_PACKAGE` to it, and
   `CTM_CHECKERS_EXTENSION`, `CTM_CHECKERS_SOURCE`, `CTM_COMPONENT_DEV=1` as the tests in `tests/native/` do.
   `mkrequests.py` reads the staged runtime package from `CTM_STACK_NATIVE_PACKAGE` (the library files that a question includes with `stack_include_contrib` are taken from it).
2. Write `OUT/keys.jsonl` (`{"key":[file,question]}` per line) and a `FILES.json` list `[{rel,path,group}]`
   of the XML files, then `python scripts/measure/mkrequests.py NATIVE_DIR CHECKERS_EXT OUT FILES.json`
   (a question whose build fails gets a `compile_error` row).
3. Keep the rows that have a `request` in `OUT/run.jsonl` and run, on two shards (the machine needs about
   2 CPUs and 7 GB), `node scripts/measure/dyn.mjs OUT/run.jsonl OUT/dyn-0.jsonl 0 2` and the same with `1 2`.
   One shared Maxima session is restarted every 30 questions; a question is cut off after 150 s.
4. `python scripts/measure/compare.py INVENTORY.json.gz OUT [BASELINE_DYN.jsonl ...]` (`AFTER_JSON` writes the summary, `AFTER_QUESTIONS` one row per question: build, run, pass, first error).

What `pass` checks: the question builds, runs at seed 1, its own XML tests pass, the teacher's answer scores full marks, and no trivial answer scores full marks through an answer
test without an XML test that expects it. The build grades the answers `0` and `1` of every algebraic input, skips one that is algebraically the teacher's answer, and, for one that
scores full marks, grades it again with other sampled answers (7, -3, 2/5, sqrt(2), zz+1, 11: up to five that the question can grade; dependence on the answer is what changes for these answers) and with the answer tests traced (each test is called through a wrapper that adds the printed values of all its
arguments, its options too, to the trace; `compile-question.mjs`, `tracedQuestion` and `overmarkOrigin`). The text of the variables of the question is never read for this. The engine has to show that no answer
test took part in the marks, and what it does not show is an engine over-mark:

- A **question over-mark** (`as-authored`): the marks and the visited nodes do not change with the answer, and every visited node whose arguments depend on the answer either compares two
  expressions that print the same (`self-comparison`; a property test such as LowestTerms is no such comparison) or leaves the marks as they are whatever it says (additive scoring that clamps at 1,
  `full-marks-without-a-true-test`); with no such node the answer is not read at all (`input-not-read`). The question stays `pass`; the row carries `overmarkAsAuthored` (input, answer, reason) and
  `compare.py` counts it in `pass_question_overmark` and `question_overmark_reasons`.
- An **engine over-mark** (`overmark-answertest`): everything else: an answer test returned true for arguments that depend on the answer and are not the same expression, the marks change with the
  answer, the marks hang on a false result, or the build could not trace it. A fault of the engine is possible, so the build stops
  with the reason `overmark-answertest` (state `fail-overmark-answertest`, counted in `fail_overmark_answertest`). `python scripts/measure/oracle.py STACK_CLONE FILES.json OUT` asks stock STACK
  (the PHP compile of the question with STACK's own classes, and stock Maxima; `php` and `maxima` on PATH) about every stopped answer and every answer of a question over-mark and writes `OUT/oracle.jsonl`:
  `stack-agrees` (STACK gives full marks too: the question is the cause), `engine-only` (STACK gives less: look into the engine) or `unconfirmed` (the oracle could not decide, or was not run);
  `compare.py` reads it (`engine_overmark_by_oracle` and `question_overmark_by_oracle`).

What `pass` does not check: that the other wrong answers score less than full marks, or that a question's tests are right. A question whose XML tests all expect full marks, or that has none,
gets no test of a wrong answer other than the probes, and `compare.py` reports the passing questions by the evidence they have (`xml-mixed`: some XML test expects less than full marks; `xml-full-only`:
every test expects full marks; `self-check-only`: no test). The rows of `dyn-*.jsonl` carry `evidence` (and `reason: "overmark-answertest"` for the stop); `AFTER_QUESTIONS` rows
have the evidence kind as a seventh field, the over-mark class (`question`, `engine-possible` or empty) as an eighth and the stock-STACK status as a ninth; `AFTER_JSON` has `pass_by_evidence`,
`pass_question_overmark` and `fail_overmark_answertest` as new fields. The first six fields of a row and the other keys keep their meaning.

The median is about 1.6 s per question. The sources are the ctm-checkers examples, ctm-stack's native
questions, STACK's `samplequestions` and its `tests/behat` files.
