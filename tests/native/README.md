# Native transport qualification

`accepted-programs.json.gz` freezes the **11 preparation programs and 316
controller programs** from the accepted production-profile build
[40244258581](https://github.com/Erasmus-CTM/stack-wasm-maxima/actions/runs/40244258581),
tested merge `d3ae000d86f165e537d08c0ec9d1ebf7724e6bd2` in
Erasmus-CTM/stack-wasm-maxima. Sources are `site/native/build-manifest.json`
and `test-results/milestone-three/browser.json` in its build artifact. Only
`expression` and `result` were retained, renamed `expression` and `expected`,
in that order. The decompressed fixture SHA-256 is
`d8221715e88e284f22f5ab62ac7dd7511c3b22d0a81947b55d2f0ab233eaff61`.
Compression uses gzip with mtime zero. Generated programs and the source
controller are AGPL-3.0-or-later; the pinned STACK library keeps the licence STACK states
(see `_extensions/ctm-stack/native/NOTICE`).

Both new transports must reproduce every complete JSON result exactly. The
earlier build already checked these programs against independent Maxima and
same-source native ECL references. This is **transport regression evidence**;
it is not fresh execution of the UI/controller, independent verification of
the mathematical grading rules, or Moodle PHP-controller compatibility.
The original same-source and independent-reference presentation classifications
remain in the runtime repository's acceptance evidence.

`gc-stress.mjs` sets GC_FREE_SPACE_DIVISOR=1000 before ECL starts and repeats
the eight exact previously failing `[1,1]`/`[2,2]` validations 400 times, then
replays all 327 programs. Its before/after GC counters must prove collection
occurred during the calls. It changes neither v3 bytes nor its normal startup
configuration and exposes no Lisp message endpoint.

`integration.mjs` also checks ordinary CAS errors, internal Lisp faults,
Unicode including a supplementary-plane character, worker replacement,
namespace clearing, a real unbounded loop, whole-batch cache hit/invalidation,
and rejection of a coherently forged STACK source inventory.
`session.test.mjs` supplies deterministic watchdog and stale-message controls.
`browser.py` serves a page without isolation headers, asserts that
SharedArrayBuffer is unavailable, and runs all 327 programs through the same
direct-call core. CI covers Node 22/24 and Chromium/Firefox/WebKit.

`parity.py` prepares ctm-checkers' example questions with both backends
(SymPy through `ctm_checkers.stack.variants`, Maxima through the native
producer), runs each seed's XML question tests and full-mark teacher vector,
and reports per question what each backend prepares (loads) and publishes
(every seed accepted), and where they differ: XML test verdicts, the
full-mark teacher vector and the number of accepted seeds, over the questions
on which both backends accept a seed (a backend that rejects every seed is a
gap, not a difference). A failure on one seed is that seed's rejection on both
sides. The seed sequences differ, so it is a per-backend conformance check
against STACK's own tests on each backend's seeds, not grading parity of
identical variants. The [2026-11 report](../../reports/2026-11-sympy-maxima-parity.md)
is its result for the switch of the default to Maxima.

`deployed-seeds.py` checks that a Moodle seed draws the same variant natively
as in STACK: for the XML's `<deployedseed>` entries it compares every question
variable of the native `prepare-seed` with a stock `maxima` that loads the
unchanged STACK library, calls `stack_randseed(seed)` and evaluates the same
variables (it needs `maxima` and `maxima-share`, and the STACK checkout; it runs
no PHP or Moodle). `test_deployed_seeds.py` covers the order in which the
producer proposes them.
