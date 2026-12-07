// SPDX-License-Identifier: AGPL-3.0-or-later
// Author text must not reach a forbidden function through a function-valued argument, a bound name, a symbol built
// from a string or a quoted symbol. Every case is compiled; a case that compiles is run on runtime-v3 with STACK's
// library and must not print, change global state or forge a grade. A refused case passes. This test never skips:
// without the staged runtime it fails.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {Worker, isMainThread, workerData, parentPort} from 'node:worker_threads';
const root = process.env.CTM_STACK_NATIVE_PACKAGE;
const cases = JSON.parse(fs.readFileSync(new URL('./author-safety-cases.json', import.meta.url)));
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
  assert.equal(results.simp, 'true', 'global simp changed');
  assert.ok(!/PWN/.test(results.grader), 'the grader was redefined: ' + results.grader);
  assert.ok(/\b10\b/.test(results.cases[0].value) && !/error|THROW/i.test(results.cases[0].value), 'a wrapped call must still run: ' + results.cases[0].value);
  assert.ok(refused.length >= 40, 'too few cases refused at build: ' + refused.length);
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
    cases.push({name, out, value: value.slice(0, 300)});
  }
  const simp = String(s.evaluate('simp'));
  const grader = String(s.evaluate('block([r],r:errcatch(ATAlgEquiv(x+1,1+x)),string(r))'));
  parentPort.postMessage({cases, simp, grader});
  process.exit(0);
}
