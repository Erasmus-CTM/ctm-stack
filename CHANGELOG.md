# Changes

## Unreleased (1.0.0)

For CTM Assessment 1.0.0. `_extension.yml` still says 0.4.0; the release step sets 1.0.0.

- Native Maxima is the default for online builds: a block without `cas:` uses the owned runtime-v3 with source-loaded STACK. SymPy stays selectable (`#| cas: sympy`, or `stack: cas: sympy` in the settings); this site and its browser tests select it. Without a staged runtime the build stops, naming the staging command and `stack: cas: sympy`; it never falls back to SymPy. STACK cards are not part of offline or exam builds. The switch passed a SymPy–Maxima parity check over ctm-checkers' example questions (`tests/native/parity.py`, [report](reports/2026-11-sympy-maxima-parity.md)).
- The extension ships its staging tool, `_extensions/ctm-stack/stage-native.py` (`scripts/stage-native.py` runs it). `--download --output _ctm-stack-native` fetches the runtime-v3 release and STACK's source tarball at the pin, verifies them against `native/release.json` and the source inventory, and prints the staged folder. The native producer uses `_ctm-stack-native/` in the project when `CTM_STACK_NATIVE_PACKAGE` is unset.
- M4c: native questions are prepared and graded with runtime-v3: the pinned JavaScript grammar frontend, a Python PRT compiler (checked with upstream PHP's against an independent reference) and a sealed card worker with a fresh heap per variant (#39).
- M4d: XML `PythonChecker` nodes, block `checker:` and declarative `tests:` run in native questions through compiled Maxima continuations and the shared `stack.check` contract (#40).
- #41: the build host's SymPy (`requirements.txt`, `sympy==1.13.3`) follows the SymPy of ctm-libs' pinned Pyodide (0.28.3), which ctm-libs records in `runtime/pyodide-sympy.json`. `scripts/check-host-sympy.py` and the `host-sympy.yml` workflow fail a pull request whose host pin, README or authoring guide names another version, so a native PythonChecker question cannot be built against a SymPy the browser refuses (`python-checker-identity`). ctm-libs is pinned at a commit with the record. The native build also stops a question with PythonCheckers or declarative tests when the build's SymPy differs from that record, naming both versions and the `pip install` command, instead of publishing a card the browser refuses.

- H1: block `checker:` and declarative `tests:` use the shared checker runner. `checker-value` weights the implicit `checker` response tree. XML nodes select the block predicate or the shared matrix library; the filename/registry API is removed. The author guides and examples use the new contract.

- Rename the component and repository to ctm-stack; authors keep `.stack-question`.
- Prepare backend data through ctm-checkers and build the card shell in Lua.
- Use an unpublished CTMWorker behind the page-side backend contract. Stop and restart target that backend only; loading and queued time do not consume the calculation ceiling.
- Use shared settings, the six-language catalogue, matrix input and optional answer-store integration. Source panels are off by default.
- STACK gets its own feedback integration. Feedback defaults to `auto`, like math-exercise; `feedback: false` and no-AI builds suppress it.
- CI pins ctm-libs 972cae3, ctm-checkers 4cff6aa and the umbrella 8a779d4, the commits CTM Assessment ships.
