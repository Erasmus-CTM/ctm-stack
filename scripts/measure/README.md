# Measurement pipeline

These scripts reproduce the numbers in `reports/native/2026-12-06-php-gap-inventory.*`
(`after_batch1`, `after_batch2`, and so on up to `after_parsons`): for every question of a list of Moodle XML files, does the native
frontend build it, does it run on runtime-v3 at seed 1, and do its own XML tests and the teacher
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

The median is about 1.6 s per question. The sources are the ctm-checkers examples, ctm-stack's native
questions, STACK's `samplequestions` and its `tests/behat` files.
