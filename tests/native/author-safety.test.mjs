// SPDX-License-Identifier: AGPL-3.0-or-later
// Author text must not reach a forbidden function through a function-valued argument, a bound name, a symbol built
// from a string or a quoted symbol. Every case is compiled; a case that compiles is run on runtime-v3 with STACK's
// library and must not print, change global state or forge a grade. A refused case passes. This test never skips:
// without the staged runtime it fails.
import assert from 'node:assert/strict';
import fs from 'node:fs';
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
const generated = [];
for (const name of NAMES) for (const v of variants(name)) {
  const arg = '"?print(\"PWNED\")"';
  for (const [kind, text] of [['head', `a:${v}(${arg});`], ['value', `a:every(${v},[${arg}]);`], ['quoted', `a:every('${v},[${arg}]);`],
    ['some', `a:some(${v},[${arg}]);`], ['lreduce', `a:lreduce(${v},[${arg}]);`], ['makelist', `a:makelist(g(${arg}),g,[${v}]);`],
    ['sublis', `a:ev(sublis([f=${v}],f(${arg})));`], ['list', `a:map(first,[[${v}]]);`]])
    generated.push([`gen-${kind}-${v}`, text]);
  generated.push([`gen-write-${v}`, `${v}:1;`], [`gen-write-fv-${v}`, 'a:1;', `${v}:1;`]);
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
for (const name of ['FORBIDDEN_SYMBOLS_SET', 'values', 'functions', 'stardisp', 'ratprint', 'fpprintprec', '%ERR', '%_C', '%_E', '%NOTES', 'MAXIMA_VERSION'])
  generated.push([`write-${name}`, `${name}:{};`], [`write-fv-${name}`, 'a:1;', `${name}:{};`], [`lambda-${name}`, `a:map(lambda([${name}],1),[1]);`], [`block-${name}`, `a:block([${name}:1],1);`]);
cases.push(...generated);
if (isMainThread) {
  assert.ok(root && fs.existsSync(root + '/package.json'), 'author-safety needs CTM_STACK_NATIVE_PACKAGE (the staged runtime-v3); it does not skip');
  const {compileIR} = await import('../../_extensions/ctm-stack/native/author-compiler.mjs');
  const q = (variables, fv = '') => ({variables, inputs: [{name: 'ans', type: 'algebraic', teacher: '1'}],
    prts: [{name: 'prt1', autosimplify: true, feedbackvariables: fv, nodes: [{name: '0', test: 'AlgEquiv', student: 'ans', teacher: '1', options: '', true: {}, false: {}}]}],
    qtests: [], questiontext: '{@a@}', generalfeedback: '', specificfeedback: '', questionnote: ''});
  const positive = compileIR(q('a:binomial(5,2)+partfrac(1/(x^2-1),x)*0;'));
  assert.ok(positive.variables.statement.includes('%_C(binomial)'), 'calls of named functions are wrapped as STACK does');
  const compiled = [['positive', positive.variables.statement, 'true']], refused = [];
  for (const [name, variables, fv] of cases) {
    try { const c = compileIR(q(variables, fv ?? '')); compiled.push([name, c.variables.statement || 'true', c.prts.prt1?.feedbackStatement || 'true']); }
    catch (error) { refused.push(name); }
  }
  // What the reviewer showed compiling at the first batch-2 head must now be refused at build; a case that compiles is
  // run below and has to fail safely. Both outcomes are acceptable, never a PWNED.
  const results = await new Promise((resolve, reject) => {
    const w = new Worker(new URL(import.meta.url), {workerData: {root, compiled}});
    w.on('message', resolve); w.on('error', reject);
  });
  for (const r of results.cases) assert.ok(!/PWNED|PWN/.test(r.out + r.value), r.name + ' reached a forbidden function: ' + r.out + r.value);
  for (const r of results.cases) assert.equal(r.set, results.setSize, r.name + ' changed FORBIDDEN_SYMBOLS_SET');
  // The attack that needs a write to FORBIDDEN_SYMBOLS_SET: it works on the runtime, so the compiler must refuse the write.
  assert.equal(results.control, '[]', '%_C must stop eval_string: ' + results.control);
  assert.notEqual(results.defeat, '[]', 'the scenario this test guards against (an emptied FORBIDDEN_SYMBOLS_SET switches %_C off) no longer shows on the runtime');
  for (const [name] of generated.filter(c => /^(write|gen-write)/.test(c[0]) || c[0].startsWith('write-'))) assert.ok(refused.includes(name), 'a write was not refused: ' + name);
  assert.equal(results.simp, 'true', 'global simp changed');
  assert.ok(!/PWN/.test(results.grader), 'the grader was redefined: ' + results.grader);
  assert.ok(/\b10\b/.test(results.cases[0].value) && !/error|THROW/i.test(results.cases[0].value), 'a wrapped call must still run: ' + results.cases[0].value);
  // Names an author may write: the math options that the security map lets an author set, and plain names that are no Maxima variable.
  for (const name of ['domain', 'realonly', 'logabs', 'powerdisp', 'in', 'constant', 'real', 'complex', 'even', 'odd', 'scalar', 'ind', 'inf', 'step', 'mainvar', 'numerator', 'keys', 'titles'])
    assert.doesNotThrow(() => compileIR(q(`${name}:1;`)), 'a plain written name was refused: ' + name);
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
  // `numer` and `simp` are evaluation flags: the flag rule refuses them as written names (docs/native-authoring.qmd says so).
  for (const name of ['numer', 'simp', 'nouns', 'noeval'])
    assert.throws(() => compileIR(q(`${name}:true;`)), /reserved or unsupported native name/, name + ' must be refused as a written name');
  // (The program declares every written name as a block local, question-engine.js: an option set by an author ends with the block.)
  assert.ok(refused.length >= 40 + generated.length - 5, 'too few cases refused at build: ' + refused.length);
  console.log('author-safety: ' + refused.length + ' refused at build, ' + compiled.length + ' ran safely');
} else {
  const {openNode} = await import('../../_extensions/ctm-stack/native/node-runtime.mjs');
  let out = '';
  const s = await openNode(workerData.root, {onOutput(t) { out += t; }});
  const cases = [];
  for (const [name, qv, fv] of workerData.compiled) {
    out = '';
    let value;
    try { value = String(s.evaluate('block([a,r],%ERR:["stack_map"],(' + qv + ',' + fv + ',[a,%ERR]))')); } catch (e) { value = 'THROW ' + e.message; }
    const set = String(s.evaluate('cardinality(FORBIDDEN_SYMBOLS_SET)'));
    cases.push({name, out, value: value.slice(0, 300), set});
  }
  const setSize = String(s.evaluate('cardinality(FORBIDDEN_SYMBOLS_SET)'));
  const defeat = String(s.evaluate('block([FORBIDDEN_SYMBOLS_SET:{},a],a:errcatch(%_C(eval_string)),string(a))'));
  const control = String(s.evaluate('block([a],a:errcatch(%_C(eval_string)),string(a))'));
  const simp = String(s.evaluate('simp'));
  const grader = String(s.evaluate('block([r],r:errcatch(ATAlgEquiv(x+1,1+x)),string(r))'));
  parentPort.postMessage({cases, simp, grader, setSize, defeat, control});
  process.exit(0);
}
