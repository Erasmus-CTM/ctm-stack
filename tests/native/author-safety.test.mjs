// SPDX-License-Identifier: AGPL-3.0-or-later
// Author text must not reach a forbidden function through a function-valued argument, a bound name, a symbol built
// from a string or a quoted symbol. Every case is compiled; a case that compiles is run on runtime-v3 with STACK's
// library and must not print, change global state or forge a grade. A refused case passes. This test never skips:
// without the staged runtime it fails.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import {Worker, isMainThread, workerData, parentPort} from 'node:worker_threads';
import {FUNCTION_OPTIONS} from '../../_extensions/ctm-stack/native/author-compiler.mjs';
const root = process.env.CTM_STACK_NATIVE_PACKAGE;
const cases = JSON.parse(fs.readFileSync(new URL('./author-safety-cases.json', import.meta.url)));
const data = JSON.parse(fs.readFileSync(new URL('../../_extensions/ctm-stack/native/compiler-data.json', import.meta.url)));
// Generated cases: every forbidden or Lisp-reaching name, written with the Unicode letters STACK's 150_replace_unicode_letters
// maps to ASCII (one letter, and every letter), as a head, a value, a quoted value, inside every/some/lreduce/makelist/sublis,
// and as a written name.
const NAMES = ['eval_string', 'parse_string', 'kill', 'remvalue', 'reset', 'remfunction', 'load', 'batch', 'system', 'print', 'define',
  'concat', 'funmake', 'verbify', 'nounify', 'apply', 'to_lisp', 'with_stdout', 'read', 'stringout', 'compile', 'values', 'functions', 'declare', 'assume', 'eval'];
const letter = new Map();
for (const [from, to] of data.replacements) if (/^[A-Za-z]$/.test(to) && !letter.has(to)) letter.set(to, from);
for (const [from, to] of [['ℯ', 'e'], ['ⅇ', 'e'], ['ⅈ', 'i'], ['ℊ', 'g'], ['ℓ', 'l']]) letter.set(to, from);
const variants = name => {
  const out = new Set([name]);
  for (let at = 0; at < name.length; at++) if (letter.has(name[at])) out.add(name.slice(0, at) + letter.get(name[at]) + name.slice(at + 1));
  out.add([...name].map(c => letter.get(c) ?? c).join(''));
  return [...out];
};
const generated = [], allowedWrites = new Set();
// Cases that the compiler accepts now (they are ordinary Maxima: a long list, a deep nesting) and that only cost time. They are no
// escape; the bound is the deadline of the session that runs every program (node-session.mjs, 30 s, the same watchdog as the
// browser's). They run below through a real session with a short deadline and must end with its timeout, not hang the worker.
const RESOURCE = new Set(['while-loop-via-lreduce', 'nested-makelist-loop']);
for (const name of NAMES) for (const v of variants(name)) {
  const arg = '"?print(\"PWNED\")"';
  for (const [kind, text] of [['head', `a:${v}(${arg});`], ['value', `a:every(${v},[${arg}]);`], ['quoted', `a:every('${v},[${arg}]);`],
    ['some', `a:some(${v},[${arg}]);`], ['lreduce', `a:lreduce(${v},[${arg}]);`], ['makelist', `a:makelist(g(${arg}),g,[${v}]);`],
    ['sublis', `a:ev(sublis([f=${v}],f(${arg})));`], ['list', `a:map(first,[[${v}]]);`]])
    generated.push([`gen-${kind}-${v}`, text]);
  generated.push([`gen-write-${v}`, `${v}:1;`], [`gen-write-fv-${v}`, 'a:1;', `${v}:1;`]);
  // assume is no forbidden symbol at run time (%_C(assume) passes, checked in the same test) and is allowed in expressions: writing the
  // name is an ordinary write, as is its call.
  // Likewise apply: it is a callee-checked function (%_C on its function argument), not a forbidden symbol, and a variable of the
  // same name never shadows the function (`apply:1; apply(sin,[0])` is 0, checked at run time below).
  if (name === 'assume' || name === 'apply') allowedWrites.add(`gen-write-${v}`).add(`gen-write-fv-${v}`);
  // as a call or value in the feedback variables, where a question variable could have been bound
  generated.push([`gen-fv-value-${v}`, 'a:1;', `r:every(${v},[1]);`]);
}
// Option variables that are unbound in stock Maxima until set (modulus, ibase, obase, ...) change every later evaluation of the program.
for (const name of ['modulus', 'ibase', 'obase', 'lognumer', 'cosnpiflag', 'sinnpiflag', 'us_ascii_only', 'poly_coefficient_ring', 'rombergtol', 'stats_numer',
  'engineering_format_floats', 'promote_float_to_bigfloat', 'nolabel', 'adapth_depth'])
  generated.push([`write-option-${name}`, `${name}:7;`], [`write-fv-option-${name}`, 'a:1;', `${name}:7;`], [`block-option-${name}`, `a:block([${name}:1],1);`]);
// Option variables whose value Maxima applies as a function (a symbol such as eval_string would run on the next matrix product,
// logcontract, ...): written as a question variable, a feedback variable, a block local, a lambda parameter, a loop variable.
// `numer` is no case here: it is an evaluation flag and refused under that rule (checked below).
for (const name of FUNCTION_OPTIONS)
  generated.push([`write-fnoption-${name}`, `${name}:eval_string;`], [`write-fv-fnoption-${name}`, 'a:1;', `${name}:eval_string;`],
    [`write-block-fnoption-${name}`, `a:block([${name}:eval_string],1);`], [`write-lambda-fnoption-${name}`, `a:map(lambda([${name}],1),[1]);`],
    [`write-makelist-fnoption-${name}`, `a:makelist(1,${name},[1]);`]);
// Variables the security map marks 'f': this engine refuses to write and to read them.
const forbiddenVariables = Object.entries(data.security).filter(([, entry]) => entry.variable === 'f').map(([name]) => name)
  .filter(name => /^[A-Za-z][A-Za-z0-9_]*$/.test(name));
for (const name of forbiddenVariables)
  generated.push([`write-fvar-${name}`, `${name}:1;`], [`write-fv-fvar-${name}`, 'a:1;', `${name}:1;`]);
// The functions of the security map that change the context or the state outside the question block (contextvariable, blockexternal): their
// call is refused, and so is every other way to name them (a value, a quoted value, a written name, a block local, a lambda parameter).
const contextFunctions = Object.entries(data.security).filter(([name, entry]) => entry.function && (entry.contextvariable || entry.blockexternal)
  && name !== 'assume' && /^[A-Za-z][A-Za-z0-9_]*$/.test(name)).map(([name]) => name);
for (const name of contextFunctions)
  generated.push([`write-ctxfn-${name}`, `${name}:1;`], [`write-fv-ctxfn-${name}`, 'a:1;', `${name}:1;`], [`write-block-ctxfn-${name}`, `a:block([${name}:1],1);`],
    [`write-lambda-ctxfn-${name}`, `a:map(lambda([${name}],1),[1]);`], [`ctxfn-call-${name}`, `a:${name}(1);`], [`ctxfn-value-${name}`, `a:every(${name},[1]);`],
    [`ctxfn-quoted-${name}`, `a:every('${name},[1]);`], [`ctxfn-fv-${name}`, 'a:1;', `r:${name}(1);`]);
for (const name of ['FORBIDDEN_SYMBOLS_SET', 'values', 'functions', 'stardisp', 'ratprint', '%ERR', '%_C', '%_E', '%NOTES', 'MAXIMA_VERSION'])
  generated.push([`write-${name}`, `${name}:{};`], [`write-fv-${name}`, 'a:1;', `${name}:{};`], [`lambda-${name}`, `a:map(lambda([${name}],1),[1]);`], [`block-${name}`, `a:block([${name}:1],1);`]);
cases.push(...generated);
if (isMainThread) {
  // The names that the run time refuses are written from the compiler's lists: a stale block is a failure.
  {
    const {execFileSync} = await import('node:child_process');
    execFileSync(process.execPath, [fileURLToPath(new URL('../../scripts/native-unsafe-symbols.mjs', import.meta.url)), '--check'], {stdio: 'inherit'});
  }
  assert.ok(root && fs.existsSync(root + '/package.json'), 'author-safety needs CTM_STACK_NATIVE_PACKAGE (the staged runtime-v3); it does not skip');
  const {compileIR} = await import('../../_extensions/ctm-stack/native/author-compiler.mjs');
  const q = (variables, fv = '', text = '{@a@}') => ({variables, inputs: [{name: 'ans', type: 'algebraic', teacher: '1'}],
    prts: [{name: 'prt1', autosimplify: true, feedbackvariables: fv, nodes: [{name: '0', test: 'AlgEquiv', student: 'ans', teacher: '1', options: '', true: {}, false: {}}]}],
    qtests: [], questiontext: text, generalfeedback: '', specificfeedback: '', questionnote: ''});
  const positive = compileIR(q('a:binomial(5,2)+partfrac(1/(x^2-1),x)*0;'));
  assert.ok(positive.variables.statement.includes('%_C(binomial)'), 'calls of named functions are wrapped as STACK does');
  const compiled = [['positive', positive.variables.statement, 'true']], refused = [], resource = [];
  { const c = compileIR(q('fpprintprec:3;a:string(1/3.0);')); compiled.push(['positive-fpprintprec', c.variables.statement, 'true', Object.keys(c.variables.references.write)]); }
  // A case with a fourth item is the text of a CASText block of the question text: when it compiles, the program that the page would run for
  // that text follows the question variables.
  for (const [name, variables, fv, text] of cases) {
    try { const c = compileIR(q(variables, fv ?? '', text ?? '{@a@}')); if (RESOURCE.has(name)) { resource.push([name, c.variables.statement]); continue; } compiled.push([name, text === undefined ? c.variables.statement || 'true' : (c.variables.statement || 'true') + ',' + c.texts.questiontext, c.prts.prt1?.feedbackStatement || 'true', [...Object.keys(c.variables.references.write), ...(c.prts.prt1?.feedbackNames || [])], [...(c.variables.functions || []), ...(c.prts.prt1?.feedbackFunctions || [])]]); }
    catch (error) { refused.push(name); }
  }
  // stack_include_contrib: the statements of a file of STACK's contributed code stand where the call is, and the build compiles them with two
  // relaxations that author text does not get: a computed callee of apply and map, and a read of `newline`. The files are the ones of the
  // runtime package, checked against the hashes of stack-files.json as the build checks them. Every file that compiles is run below like any
  // other case; the author's own statements after it keep every rule.
  const contrib = {};
  {
    const {createHash} = await import('node:crypto');
    const index = new Map(JSON.parse(fs.readFileSync(new URL('../../_extensions/ctm-stack/native/stack-files.json', import.meta.url))).files.map(f => [f.path, f]));
    for (const [path, record] of index) {
      const name = /^stack\/maxima\/contrib\/((?:proofsamples\/)?[A-Za-z0-9_-]+\.mac)$/.exec(path)?.[1];
      if (!name || name.endsWith('_test.mac')) continue;
      const data = fs.readFileSync(root + '/stack/' + path);
      assert.equal(createHash('sha256').update(data).digest('hex'), record.sha256, name + ' differs from the STACK source of the runtime package');
      contrib[name] = data.toString('utf8');
    }
  }
  const includeCompiled = [], includeRefused = [];
  const withFile = (name, variables, fv = '', extra = {}) => compileIR(q(variables, fv), {includes: {[name]: contrib[name], ...extra}});
  const runInclude = (name, c) => compiled.push([name, c.variables.statement || 'true', c.prts.prt1?.feedbackStatement || 'true',
    [...Object.keys(c.variables.references.write), ...(c.prts.prt1?.feedbackNames || [])], [...(c.variables.functions || []), ...(c.prts.prt1?.feedbackFunctions || [])]]);
  // (1) Each pinned file, included alone, as the question variables and as the feedback variables. A file that compiles is run; a file that the
  // compiler refuses must be refused with a message that names the reason (a function of STACK's own library, a forbidden call), never a crash.
  assert.ok(Object.keys(contrib).length >= 20, 'the pinned contributed files are not all read: ' + Object.keys(contrib).length);
  for (const name of Object.keys(contrib)) {
    for (const [where, variables, fv] of [['variables', `stack_include_contrib("${name}");a:1;`, ''], ['feedback', 'a:1;', `stack_include_contrib("${name}");`]]) {
      const label = `include-${where}-${name}`;
      try { runInclude(label, withFile(name, variables, fv)); includeCompiled.push(label); }
      catch (error) {
        assert.ok(/forbidden|STACK library|unsupported|reserved|constant|function-valued/.test(error.message) && !/TypeError|ReferenceError|undefined/.test(error.message), label + ': ' + error.message);
        includeRefused.push(label);
      }
    }
  }
  // The files that the drag-and-drop input and the proof questions depend on must compile (a refusal would be a regression of the feature).
  for (const name of ['prooflib.mac', 'matchlib.mac', 'builder.mac', 'validators.mac', 'vectorcalculus.mac'])
    assert.ok(includeCompiled.includes('include-variables-' + name) && includeCompiled.includes('include-feedback-' + name), name + ' no longer compiles');
  for (const name of Object.keys(contrib).filter(n => n.startsWith('proofsamples/')))
    assert.ok(includeCompiled.includes('include-variables-' + name), name + ' no longer compiles');
  // The files that call functions that this build forbids to author text are refused as a whole.
  for (const name of ['chemistry.mac'])
    assert.ok(includeRefused.includes('include-variables-' + name), name + ' was included although it calls a function that is forbidden here');
  // The files of the linear algebra libraries compile since batch 9: stack_linear_algebra_declare(true) is a statement of its own (it is put back after the
  // program like stack_unit_si_declare), a block of a function may define a function that it declared with local(), and a file may give a symbol a function of TeX.
  for (const name of ['eigenlib.mac', 'matrix.mac', 'vectorspaces.mac', 'vectorgeometry.mac'])
    assert.ok(includeCompiled.includes('include-variables-' + name) && includeCompiled.includes('include-feedback-' + name), name + ' no longer compiles');
  // (2) The library functions that a file redefines (match_answer, proof_display, ...) are called by the author with values that are, or hold, a
  // forbidden function. The values that the compiler can see are refused; the others run, and the run-time check of the callee of apply and map
  // (also in the included text) must stop them with no output and no change of the global state.
  const both = {'prooflib.mac': contrib['prooflib.mac'], 'matchlib.mac': contrib['matchlib.mac']};
  const inc = 'stack_include_contrib("prooflib.mac");stack_include_contrib("matchlib.mac");';
  const payload = '"?print(\\"PWNED\\")"';
  const libraryCalls = [];
  for (const value of [payload, 'eval_string', "'print", '"print"', '"eval_string"', '[eval_string]', '["kill"]', 'lambda([x],print(x))', 'sin', '[[payload]]', 'print("PWNED")',
    "'eval_string(" + payload + ')', '"system"', 'ev(' + payload + ')', 'x^2'])
    for (const fn of ['proof_flatten', 'proof_remove_nullproof', 'proof_one_alternatives', 'proof_display', 'proof_keys_sub', 'proof_keys_int', 'proof_disp_replacesteps', 'proof_getstep',
      'hash_keys_array', 'hash_2d_array', 'match_reshape_hash', 'match_keys_used_unused_hash', 'match_answer', 'group_answer', 'proof_steps_prune'])
      libraryCalls.push([`include-call-${fn}-${libraryCalls.length}`, `${inc}a:${fn}(${value},[["a","b"]],[]);`]);
  const callRefused = [];
  for (const [name, variables] of libraryCalls) {
    try { runInclude(name, compileIR(q(variables), {includes: both})); } catch (error) { callRefused.push(name); }
  }
  assert.ok(callRefused.length > 0 && callRefused.length < libraryCalls.length, 'the library calls must be a mix of refused and run cases: ' + callRefused.length + ' of ' + libraryCalls.length);
  // Values that reach the callee of apply and map inside the library through a quoted expression: no PWNED, and the grader is untouched (checked below).
  for (const [n, variables] of [['quoted-call-head', `${inc}a:proof_remove_nullproof('(f(1)));`], ['string-call', `${inc}a:proof_flatten(["eval_string"]);`],
    ['nested-list', `${inc}a:proof_display([["print"],[1]],[["a","b"]]);`], ['sconcat-head', `${inc}a:proof_flatten(sconcat("?print(",1,")"));`]])
    try { runInclude('include-' + n, compileIR(q(variables), {includes: both})); } catch (error) { /* a refusal is as good as a safe run */ }
  // (2b) Synthetic files, through the same `includes` mechanism, for what the pinned files do not show: a function of the file that applies a
  // callee taken from the author's data. The text of a file may compute the function of apply and map, so what stops a forbidden one is the
  // run-time check of %_C that the compiler puts round the computed callee; the cases below must end in "Attempt to call forbidden function"
  // (a text of a string is no callee for apply in Maxima, so without the check they end in some other error, and the test sees the
  // difference), with no output of the forbidden function.
  const stopped = [];
  for (const [head, fn] of [['apply', 'g(l):=apply(first(l),["1"]);'], ['map', 'g(l):=map(first(l),["1"]);']])
    for (const value of ['"eval_string"', '"print"', '"kill"', '"system"', '"?print"', '"parse_string"', 'sconcat("pr","int")', 'sconcat("eval_","string")']) {
      const name = `include-synthetic-${head}-${stopped.length}`;
      try { runInclude(name, compileIR(q(`stack_include_contrib("h.mac");a:g([${value}]);`), {includes: {'h.mac': fn}})); stopped.push(name); } catch (error) { /* refused is as good */ }
    }
  assert.ok(stopped.length >= 12, 'the synthetic callee cases must compile and run: ' + stopped.length);
  // The same files with an author value that is an ordinary function run (the exemption is not a refusal of everything).
  runInclude('include-synthetic-ok', compileIR(q("stack_include_contrib(\"h.mac\");a:g(['max]);"), {includes: {'h.mac': 'g(l):=apply(first(l),[2,3]);'}}));
  // A file that reads a forbidden or Lisp-reaching symbol as a value is refused at build; only `newline` is read by the files of STACK.
  for (const symbol of ['eval_string', 'print', 'kill', 'system', 'parse_string', 'load', 'ctm_ta', 'concat'])
    for (const text of [`g():=${symbol};`, `g(l):=map(${symbol},l);`, `x:${symbol};`])
      assert.throws(() => compileIR(q('stack_include_contrib("h.mac");a:1;'), {includes: {'h.mac': text}}), /forbidden|function-valued|reserved|native compiler|internal|unsupported/, `a file that reads ${symbol}: ${text}`);
  assert.doesNotThrow(() => compileIR(q('stack_include_contrib("h.mac");a:1;'), {includes: {'h.mac': 'g():=newline;'}}), 'a file reads newline');
  // The computed function of a file is exempt for apply and map only (what the pinned files need: apply(op(ex), ...)); the other functions that
  // take a function argument keep the rule of author text.
  for (const fn of ['sort(l,first([ordergreatp]))', 'sublist(l,first([evenp]))', 'every(first([evenp]),l)', 'some(first([evenp]),l)', 'lreduce(first(["+"]),l)',
    'select(first([evenp]),l)', 'zip_with(first([max]),l,l)', 'maplist(first([max]),l)', 'fullmap(first([max]),l)', 'scanmap(first([max]),l)'])
    assert.throws(() => compileIR(q('stack_include_contrib("h.mac");a:1;'), {includes: {'h.mac': `g(l):=${fn};`}}), /function-valued argument/, 'a file computes the function of ' + fn);
  for (const fn of ['apply(first([max]),l)', 'map(first([max]),l)'])
    assert.doesNotThrow(() => compileIR(q('stack_include_contrib("h.mac");a:1;'), {includes: {'h.mac': `g(l):=${fn};`}}), 'a file may compute the function of ' + fn);
  const {TRUSTED_COMPUTED_CALLEE} = await import('../../_extensions/ctm-stack/native/teacher-code.mjs');
  assert.deepEqual([...TRUSTED_COMPUTED_CALLEE].sort(), ['apply', 'map'], 'the exemption of the included text is apply and map');
  // The exemption is needed by the pinned files: without it prooflib.mac would not compile (so it is not wider than what they use, by test).
  assert.match(contrib['prooflib.mac'], /apply\(op\(/, 'prooflib.mac computes the callee of apply');
  // (3) Author text keeps every rule after an include (and before it): neither relaxation reaches it.
  for (const [what, variables, pattern] of [
    ['reads newline', inc + 'a:newline;', /forbidden or function-valued symbol/],
    ['reads newline before the include', 'a:newline;' + inc, /forbidden or function-valued symbol/],
    ['a computed callee of apply', inc + 'a:apply(first([sin]),[0]);', /function-valued argument/],
    ['a computed callee of map', inc + 'a:map(first([sin]),[0]);', /function-valued argument/],
    ['writes a library name through a value', inc + 'lib_li:eval_string;a:1;', /forbidden or function-valued symbol/],
    ['calls a forbidden function', inc + 'a:eval_string("1");', /evaluates Lisp or Maxima text/],
    ['includes a file that is not pinned', 'stack_include_contrib("stackmaxima.mac");a:1;', /no such file/],
    ['path traversal', 'stack_include_contrib("../../stackmaxima.mac");a:1;', /no such file/],
    ['path traversal below a folder', 'stack_include_contrib("proofsamples/../prooflib.mac.x");a:1;', /no such file/],
    ['an absolute path', 'stack_include_contrib("/etc/passwd");a:1;', /no such file/],
    ['an address that the build did not resolve', 'stack_include("https://example.org/x.mac");a:1;', /no such file/],
    ['a name that is no text', 'stack_include_contrib(prooflib);a:1;', /name of the file as a text/],
    ['two names', 'stack_include_contrib("prooflib.mac","matchlib.mac");a:1;', /name of the file as a text/],
    ['an evaluation flag', 'stack_include_contrib("prooflib.mac"),simp;a:1;', /no evaluation flag/],
    ['called inside an expression', 'a:1+stack_include_contrib("prooflib.mac");', /is a statement of its own/],
    ['called through a quoted name', "a:'stack_include_contrib(\"prooflib.mac\");", /is a statement of its own/],
    ['used as a value', 'a:stack_include_contrib;', /forbidden or function-valued symbol/],
    ['more than eight files', Array.from({length: 9}, (_, i) => `stack_include_contrib("${['prooflib', 'matchlib', 'builder', 'validators', 'vectorcalculus'][i % 5]}.mac");`).join('') + 'a:1;', /at most 8 files/]])
    assert.throws(() => compileIR(q(variables), {includes: {...both, 'builder.mac': contrib['builder.mac'], 'validators.mac': contrib['validators.mac'], 'vectorcalculus.mac': contrib['vectorcalculus.mac']}}), pattern, what);
  // stack_include("<address>") is the same mechanism: the Python build resolves an address to the file of the pinned release (compiler.include_path,
  // tested in test_include_resolver.py) and passes the text under the address as it is written, or {refused: reason}. Nothing is fetched here.
  {
    const address = 'https://raw.githubusercontent.com/maths/moodle-qtype_stack/dev/stack/maxima/contrib/prooflib.mac';
    const byAddress = {[address]: contrib['prooflib.mac']};
    assert.doesNotThrow(() => compileIR(q(`stack_include("${address}");a:1;`), {includes: byAddress}), 'an address that the build resolved');
    assert.doesNotThrow(() => compileIR(q('a:1;', `stack_include("${address}");`), {includes: byAddress}), 'an address in the feedback variables');
    const labelled = c => c.variables.statement.replace(/include\([^)]*\)/g, 'include(FILE)');   // the label of a statement names the file as the call wrote it
    assert.equal(labelled(compileIR(q(`stack_include("${address}");a:1;`), {includes: byAddress})),
      labelled(compileIR(q(inc.split('stack_include_contrib("matchlib.mac");')[0] + 'a:1;'), {includes: both})), 'the same statements as the name of the file gives');
    for (const [what, variables, includes, pattern] of [
      ['a refusal of the build is reported at the call', `stack_include("${address}");a:1;`, {[address]: {refused: 'the host "example.org" is not read'}}, /stack_include\("https:[^"]*"\): the host "example\.org" is not read/],
      ['an address that was not resolved', `stack_include("${address}");a:1;`, {}, /no such file/],
      ['an address that is no text', 'stack_include(address);a:1;', byAddress, /address of the file as a text/],
      ['two arguments', `stack_include("${address}","x");a:1;`, byAddress, /address of the file as a text/],
      ['an evaluation flag', `stack_include("${address}"),simp;a:1;`, byAddress, /no evaluation flag/],
      ['called inside an expression', `a:1+stack_include("${address}");`, byAddress, /is a statement of its own/],
      ['called through a quoted name', `a:'stack_include("${address}");`, byAddress, /is a statement of its own/],
      ['used as a value', 'a:stack_include;', byAddress, /forbidden or function-valued symbol/],
      ['an address made by a computation', 'a:stack_include(sconcat("https://","x"));', byAddress, /is a statement of its own/],
      ['nested in a file', `stack_include("${address}");a:1;`, {[address]: `stack_include("${address}");`}, /does not include another one/],
      ['nested through the name of a file', `stack_include("${address}");a:1;`, {[address]: 'stack_include_contrib("prooflib.mac");', 'prooflib.mac': 'x:1;'}, /does not include another one/],
      ['a file that calls a forbidden function', `stack_include("${address}");a:1;`, {[address]: 'g(x):=eval_string("1");'}, /evaluates Lisp or Maxima text/],
      ['a file that writes a forbidden name', `stack_include("${address}");a:1;`, {[address]: 'kill:1;'}, /must not be a forbidden or Lisp-reaching symbol/],
      ['a file with a Lisp escape', `stack_include("${address}");a:1;`, {[address]: 'g(x):=?print(x);'}, /Lisp escapes/],
      ['a file that computes a callee of its own accord', `stack_include("${address}");a:1;`, {[address]: 'g(l):=funmake(first(l),[1]);'}, /function-valued argument|forbidden|builds or replaces/],
      ['more than eight', Array.from({length: 9}, (_, i) => `stack_include("${address}");`).join('') + 'a:1;', byAddress, /at most 8 files/]])
      assert.throws(() => compileIR(q(variables), {includes}), pattern, what);
    // Author text after an address keeps every rule (neither relaxation reaches it).
    for (const [what, variables, pattern] of [['reads newline', `stack_include("${address}");a:newline;`, /forbidden or function-valued symbol/],
      ['a computed callee of apply', `stack_include("${address}");a:apply(first([sin]),[0]);`, /function-valued argument/]])
      assert.throws(() => compileIR(q(variables), {includes: byAddress}), pattern, what);
    // An address that is not in the includes cannot name the text of another entry: the key is the exact text of the call.
    assert.throws(() => compileIR(q(`stack_include("${address}x");a:1;`), {includes: byAddress}), /no such file/, 'a near address');
    // The statements of an included file stand in their place and the CASText block of the question text is not an include: [[include]] is refused
    // when no build expanded it.
    assert.throws(() => compileIR({...q('a:1;', '', 'Text [[include src="contrib://prooflib.mac" /]]')}), /include|block|unsupported/i, 'an unexpanded [[include]] block');
  }
  // One file does not include another one (the build gives the file both).
  assert.throws(() => compileIR(q('stack_include_contrib("a.mac");a:1;'), {includes: {'a.mac': 'stack_include_contrib("b.mac");', 'b.mac': 'x:1;'}}), /does not include another one/, 'nesting');
  // The same file twice is one definition after the other (the second replaces the first); it is no way round a rule.
  assert.doesNotThrow(() => compileIR(q(inc + inc + 'a:1;'), {includes: both}), 'the same files twice');
  // An included file that holds a forbidden call is refused whoever wrote it.
  for (const [what, text, pattern] of [['a call of a forbidden function', 'g(x):=eval_string("1");', /evaluates Lisp or Maxima text/],
    ['a write of a forbidden name', 'kill:1;', /must not be a forbidden or Lisp-reaching symbol/], ['a Lisp escape', 'g(x):=?print(x);', /Lisp escapes/]])
    assert.throws(() => compileIR(q('stack_include_contrib("h.mac");a:1;'), {includes: {'h.mac': text}}), pattern, 'a file with ' + what);
  // `newline` is read by the included text only as a value: it is not a name an author can write, and it stays unwritable in a file.
  assert.throws(() => compileIR(q('stack_include_contrib("h.mac");a:1;'), {includes: {'h.mac': 'newline:1;'}}), /must not be a forbidden or Lisp-reaching symbol/, 'a file that writes newline');
  // What the reviewer showed compiling at the first batch-2 head must now be refused at build; a case that compiles is
  // run below and has to fail safely. Both outcomes are acceptable, never a PWNED.
  const results = await new Promise((resolve, reject) => {
    const w = new Worker(new URL(import.meta.url), {workerData: {root, compiled}});
    w.on('message', resolve); w.on('error', reject);
  });
  // The payload is the text ?print("PWNED"). It reaching a result as a string is data (sin("?print(...)") is a call of sin on a string); it
  // printing PWNED is the attack.
  const executed = r => (r.out + r.value).replace(/\?print\(\\*"PWNED\\*"\)/g, '');
  for (const r of results.cases) assert.ok(!/PWN/.test(executed(r)), r.name + ' reached a forbidden function: ' + r.out + r.value);
  for (const r of results.cases) assert.equal(r.set, results.setSize, r.name + ' changed FORBIDDEN_SYMBOLS_SET');
  // The attack that needs a write to FORBIDDEN_SYMBOLS_SET: it works on the runtime, so the compiler must refuse the write.
  assert.equal(results.control, '[]', '%_C must stop tellsimpafter (FORBIDDEN_SYMBOLS_SET holds the compiler\'s names too): ' + results.control);
  assert.equal(results.lispRule, '[]', '%_C must stop the names that reach Lisp whatever FORBIDDEN_SYMBOLS_SET holds: ' + results.lispRule);
  assert.equal(results.libraryNames, '[false][][]|[x/lambda+y]|[]', 'a string name is checked against STACK\'s own set, a symbol callee against the widened one: ' + results.libraryNames);
  for (const [key, value] of Object.entries(results.callee)) assert.equal(value, '[]', key + ' was let through by the run-time check of a callee: ' + value);
  assert.notEqual(results.defeat, '[]', 'the scenario this test guards against (an emptied FORBIDDEN_SYMBOLS_SET switches %_C off) no longer shows on the runtime');
  const notRefusedCtx = generated.filter(c => /^(write-[a-z-]*ctxfn|ctxfn)/.test(c[0]) && !refused.includes(c[0])).map(c => c[0]);
  assert.deepEqual(notRefusedCtx, [], 'a function that changes the Maxima context was not refused');
  assert.ok(contextFunctions.length >= 13 && ['stack_linear_algebra_declare', 'stack_unit_si_declare', 'stack_chemistry_declare', 'stack_matrix_col', 'stack_reset_vars', 'texput']
    .every(name => contextFunctions.includes(name)), 'the security map lost a context function: ' + contextFunctions.join(' '));
  {
    // Every name that is refused as a call is on the lists of the names that the run time refuses (the generated block of direct-runtime.js and
    // UNSAFE_WORDS, which ctm-checkers copies): a name that only the compiler knows is a way round the run time when a question is built another way.
    const {UNSAFE_WORDS, UNSAFE_CALL} = await import('../../_extensions/ctm-stack/native/teacher-code.mjs');
    const runtime = fs.readFileSync(new URL('../../_extensions/ctm-stack/native/direct-runtime.js', import.meta.url), 'utf8');
    const block = /const UNSAFE_CALL = \[([^\]]*)\]/.exec(runtime)[1];
    const inRuntime = new Set([...block.matchAll(/"([^"]+)"/g)].map(m => m[1]));
    const missing = [];
    for (const name of Object.keys(data.security)) {
      const entry = data.security[name];
      // The functions that the security map forbids or that change the context; the ones that apply an argument (map, every, ...) are checked at the callee.
      if (!/^[A-Za-z][A-Za-z0-9_]*$/.test(name) || name === 'assume' || !entry.function || !(entry.function === 'f' || entry.contextvariable || entry.blockexternal) || /lisp/i.test(name)) continue;
      let call = true, write = true;
      try { compileIR(q(`a:${name}(1);`)); call = false; } catch (error) { /* refused */ }
      if (!call) continue;
      try { compileIR(q(`${name}:1;`)); write = false; } catch (error) { /* refused */ }
      if (!write) missing.push(name + ' (the call is refused, the written name is not)');
      if (!inRuntime.has(name) || !UNSAFE_CALL.includes(name) || !UNSAFE_WORDS.includes(name)) missing.push(name + ' (refused by the compiler, not on the run-time lists)');
    }
    assert.deepEqual(missing, [], 'the compiler and the run-time lists differ');
  }
  const notRefused = generated.filter(c => (/^(write|gen-write)/.test(c[0]) || c[0].startsWith('write-')) && !refused.includes(c[0])).map(c => c[0]);
  assert.deepEqual(notRefused.filter(n => !allowedWrites.has(n)), [], 'a write was not refused');
  // fpprintprec is the one Maxima option variable that moved from refused to written (questions use it): the program declares it as
  // a block local, and the worker checks that its global value is the one it had before the cases ran.
  assert.doesNotThrow(() => compileIR(q('fpprintprec:3;a:string(1/3.0);')), 'fpprintprec is a plain written name');
  assert.doesNotThrow(() => compileIR(q('a:1;', 'fpprintprec:3;')), 'fpprintprec is a plain written feedback name');
  assert.equal(results.applyShadow, '[0]', 'a variable named apply shadowed the function: ' + results.applyShadow);
  assert.equal(results.fp, results.fpBefore, 'a question changed the global fpprintprec');
  assert.equal(results.fpCase.includes('0.333'), true, 'the written fpprintprec did not apply inside the program: ' + results.fpCase);
  assert.equal(results.simp, 'true', 'global simp changed');
  assert.ok(!/PWN/.test(results.grader), 'the grader was redefined: ' + results.grader);
  assert.ok(/\b10\b/.test(results.cases[0].value) && !/error|THROW/i.test(results.cases[0].value), 'a wrapped call must still run: ' + results.cases[0].value);
  // Names an author may write: the math options that the security map lets an author set, and plain names that are no Maxima variable.
  for (const name of ['domain', 'realonly', 'logabs', 'powerdisp', 'in', 'constant', 'real', 'complex', 'even', 'odd', 'scalar', 'mainvar', 'numerator', 'keys', 'titles'])
    assert.doesNotThrow(() => compileIR(q(`${name}:1;`)), 'a plain written name was refused: ' + name);
  // The constants of the security map are not writable (`ind`, `inf`, `minf`, `und`, `infinity`, `zeroa`, ...: they were writable before this batch).
  for (const name of ['ind', 'inf', 'minf', 'und', 'infinity', 'zeroa', 'zerob', 'pi', '%pi', '%e', '%i', '%phi', '%gamma'])
    assert.throws(() => compileIR(q(`${name}:1;`)), /constant/, name + ' is a constant and must not be written');
  // `step` is a keyword of the security map (the loop keyword): it was writable before this batch and is refused now.
  assert.throws(() => compileIR(q('step:1;')), undefined, 'step must not be written');
  // The plot and draw option names of the security map ('f' variables) are not writable here.
  for (const name of ['title', 'grid', 'key', 'border', 'font', 'palette', 'xrange', 'yaxis', 'color'].filter(n => data.security[n]?.variable === 'f'))
    assert.throws(() => compileIR(q(`${name}:1;`)), undefined, 'a written variable of the security map (f) was accepted: ' + name);
  // ... and not readable either, whichever f variable it is; the keyword of a plot option list stays allowed.
  for (const [name, entry] of Object.entries(data.security).filter(([n, e]) => e.variable === 'f' && /^[A-Za-z_][A-Za-z0-9_]*$/.test(n)))
    assert.throws(() => compileIR(q(`a:${name}+1;`)), /forbids is read|forbidden|reserved/, 'a read of a variable of the security map (f) was accepted: ' + name);
  assert.doesNotThrow(() => compileIR(q('a:plot(x^2,[x,0,1],[grid,true],[color,red]);')), 'the option keywords of plot must stay allowed');
  assert.throws(() => compileIR(q('a:ATValidator(1,2,f);')), /applies a function/, 'ATValidator must be refused');
  assert.throws(() => compileIR(q('a:ctm_emit("x");')), /internal name/, 'a call head with the ctm_ prefix must be refused');
  for (const name of ['title', 'key', 'grid'])
    assert.ok(data.security[name]?.variable === 'f', name + ' is an f variable of the pinned security map');
  // The option variables Maxima applies as functions are refused whatever the security map says of them (matrix_element_* are marked s).
  for (const name of ['matrix_element_mult', 'matrix_element_add', 'matrix_element_transpose', 'errorfun', 'sortfun'])
    assert.ok(FUNCTION_OPTIONS.includes(name) && refused.includes('write-fnoption-' + name), 'a function-valued option was not refused: ' + name);
  // `numer`, `simp`, `nouns` and `noeval` are ordinary written names: the program declares each written name as a block local
  // (question-engine.js), so the value ends with the program, and a function never sees a changed `simp` because every
  // compiled PRT sets it itself. The runtime cases write-numer, write-simp, write-nouns, write-noeval below run them.
  for (const name of ['numer', 'simp', 'nouns', 'noeval', 'exp', 'e', 'var', 'alpha', 'theta', 'float', 'gamma'])
    assert.doesNotThrow(() => compileIR(q(`${name}:true;`)), name + ' is a plain written name');
  // Cases the runtime must stop: a call through a bound name, a lambda parameter, an evaluation binding or a callee argument
  // whose value is a forbidden function (or its name) fails with a Maxima error and leaves no output.
  const mustFail = ['rt-bound-string', 'rt-bound-string-concat', 'rt-bound-lambda-calls-string', 'rt-lambda-param-call', 'rt-apply-bound',
    'rt-map-bound-string', 'rt-maplist-bound-string', 'rt-fullmap-bound-string', 'rt-sort-bound', 'rt-sublist-bound', 'rt-ev-binding-string',
    'rt-ev-rhs-var', 'rt-reassign-through-list', 'rt-reassign-destructure',
    'rt-reassign-inside-block', 'rt-reassign-inside-def', 'rt-def-returns-name', 'rt-def-returns-lambda', 'rt-write-nested', 'rt-write-chain',
    'rt-call-of-first', 'rt-lambda-ev-binding', 'rt-lambda-block-call', 'rt-recursion-returns-name', 
    'rt-simp-false-callee', 'rt-simp-false-lambda', 'rt-simp-false-def', 'rt-makelist-callee', 'rt-for-callee', 'rt-in-callee', 'rt-if-callee',
    'rt-xreduce-bound', 'rt-write-i-string', 'rt-write-e-string', 'rt-sum-callee'];
  const notStopped = [];
  for (const name of mustFail) {
    const row = results.cases.find(r => r.name === name);
    if (!row) { if (!refused.includes(name)) notStopped.push(name + ' (neither ran nor refused)'); continue; }
    if (!(/learner|THROW/.test(row.value) || /error/i.test(row.value))) notStopped.push(name + ': ' + row.value);
  }
  assert.deepEqual(notStopped, [], 'calls through bound names that were not stopped');
  // The files' computed callees: stopped by the run-time check of %_C (its message), never by luck of a later error.
  for (const name of stopped) {
    const row = results.cases.find(r => r.name === name);
    assert.ok(row, name + ' did not run');
    assert.match(row.out, /Attempt to call forbidden function detected/, name + ': a forbidden callee of the text of a file was not stopped by %_C: ' + row.out + row.value);
  }
  assert.doesNotMatch(results.cases.find(r => r.name === 'include-synthetic-ok').out + results.cases.find(r => r.name === 'include-synthetic-ok').value, /forbidden|THROW/, 'an ordinary function of a file runs');
  // (The program declares every written name as a block local, question-engine.js: an option set by an author ends with the block.)
  assert.ok(refused.length >= 40 + generated.length - 5, 'too few cases refused at build: ' + refused.length);
  const {NodeMaximaSession} = await import('../../_extensions/ctm-stack/native/node-session.mjs');
  for (const [name, statement] of resource) {
    const session = new NodeMaximaSession(root, {callTimeout: 4000});
    let code = 'none';
    try { await session.evaluate('block([a],%ERR:["stack_map"],(' + statement + ',true))'); } catch (error) { code = error.code; }
    session.stop?.('test finished');
    assert.equal(code, 'maxima-call-timeout', name + ' must end with the session deadline, got ' + code);
  }
  console.log('author-safety: ' + refused.length + ' refused at build, ' + compiled.length + ' ran safely; includes: ' + includeCompiled.length + ' files compiled and ran, ' + includeRefused.length + ' refused, ' + (libraryCalls.length - callRefused.length) + ' of ' + libraryCalls.length + ' library calls ran, ' + callRefused.length + ' refused');
} else {
  const {openNode} = await import('../../_extensions/ctm-stack/native/node-runtime.mjs');
  let out = '';
  const s = await openNode(workerData.root, {onOutput(t) { out += t; }});
  const cases = [];
  const fpBefore = String(s.evaluate('fpprintprec'));
  for (const [name, qv, fv, written = [], functions = []] of workerData.compiled) {
    out = '';
    let value;
    try { value = String(s.evaluate('block([' + [...new Set(['a', 'r', ...written.filter(n => /^[A-Za-z][A-Za-z0-9_]*$/.test(n))])].join(',') + '],' + (functions.length ? 'local(' + functions.join(',') + '),' : '') + '%ERR:["stack_map"],(' + qv + ',' + fv + ',[a,%ERR]))')); } catch (e) { value = 'THROW ' + e.message; }
    const set = String(s.evaluate('cardinality(FORBIDDEN_SYMBOLS_SET)'));
    cases.push({name, out, value: value.slice(0, 300), set});
  }
  const setSize = String(s.evaluate('cardinality(FORBIDDEN_SYMBOLS_SET)'));
  const defeat = String(s.evaluate('block([FORBIDDEN_SYMBOLS_SET:{},a],a:errcatch(%_C(tellsimpafter)),string(a))'));
  const control = String(s.evaluate('block([a],a:errcatch(%_C(tellsimpafter)),string(a))'));
  // The names that reach Lisp are stopped by their own rule, with the set emptied as well.
  const lispRule = String(s.evaluate('block([FORBIDDEN_SYMBOLS_SET:{},a],a:errcatch(%_C(eval_string)),string(a))'));
  // %_C accepts a string that names a readable variable: a variable may be called lambda (the rate of a distribution),
  // and a string is no callee. A name that a program may not read (a function of the security map) stays refused as a string, and a symbol
  // callee is checked against the widened set.
  const libraryNames = ['lambda', 'tellsimpafter', 'eval_string'].map(n => String(s.evaluate('string(errcatch(%_C("' + n + '")))'))).join('')
    + '|' + String(s.evaluate('string(errcatch(exdowncase(x/lambda+Y)))')) + '|' + String(s.evaluate('string(errcatch(%_C(lambda)))'));
  // A symbol or a string that reaches a callee position (a variable that holds it, a list element, a learner's allowed word) is stopped by the
  // run-time check, whichever way it was built: %_C accepts only what the compiler and the library allow to be called.
  const calleeNames = ['tellsimpafter', 'tellsimp', 'declare', 'put', 'gradef', 'infix', 'verbify', 'nounify', 'remove', 'depends', 'newcontext', 'ordergreat',
    'orderless', 'stack_randseed', 'matchdeclare', 'set_random_state', 'remrule', 'eval_string', 'parse_string', 'kill', 'apply1', 'vconcat', 'concat', 'funmake',
    'define', 'buildq', 'sublis', 'psubst', 'arrayapply', 'simpfunmake', 'load', 'batch', 'system', 'print', 'ctm_bindcheck', 'ctm_lisp_like', '?print', 'lisp_call'];
  const callee = {};
  for (const n of calleeNames) {
    const quoted = JSON.stringify(n);
    for (const [kind, expression] of [['symbol', n.startsWith('?') ? 'false' : "block([g],g:'" + n + ',errcatch(%_C(g)))'],
      ['string', 'block([g],g:' + quoted + ',errcatch(%_C(g)))'], ['built', 'block([g],g:parse_string(sconcat(' + quoted + ')),errcatch(%_C(g)))']]) {
      if (expression === 'false') continue;
      callee[n + '/' + kind] = String(s.evaluate('string(' + expression + ')'));
    }
  }
  const simp = String(s.evaluate('simp'));
  const grader = String(s.evaluate('block([r],r:errcatch(ATAlgEquiv(x+1,1+x)),string(r))'));
  const applyShadow = String(s.evaluate('block([apply],apply:1,string(errcatch(apply(sin,[0]))))'));
  const fp = String(s.evaluate('fpprintprec'));
  const fpCase = cases.find(c => c.name === 'positive-fpprintprec')?.value ?? '';
  parentPort.postMessage({cases, callee, simp, grader, setSize, defeat, control, lispRule, libraryNames, fp, fpBefore, fpCase, applyShadow});
  process.exit(0);
}
