// SPDX-License-Identifier: AGPL-3.0-or-later
// Scope checks on the real runtime (runtime-v3), never skipped:
//  * a function that the feedback variables of a response tree define ends with the preparation of the question;
//  * a hashed array that sits on the name of a library function is removed again without removing the function (the compiler
//    refuses such names; this checks the reset itself with a program that bypasses the compiler);
//  * e and i are the constants everywhere except inside the call that binds them.
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {Worker, isMainThread, workerData, parentPort} from 'node:worker_threads';
const root = process.env.CTM_STACK_NATIVE_PACKAGE;
const N = '../../_extensions/ctm-stack/native/';
const require = createRequire(import.meta.url);
const question = (variables, fv) => ({variables, inputs: [{name: 'ans', type: 'algebraic', teacher: 'ta'}],
  prts: [{name: 'prt1', autosimplify: true, feedbackvariables: fv, nodes: [{name: '0', test: 'AlgEquiv', student: 'ans', teacher: 'ta', options: '', true: {}, false: {}}]}],
  qtests: [], questiontext: '{@ta@}', generalfeedback: '', specificfeedback: '', questionnote: ''});
if (isMainThread) {
  assert.ok(root, 'author-scope needs CTM_STACK_NATIVE_PACKAGE; it does not skip');
  const {compileIR} = await import(N + 'author-compiler.mjs');
  const compiled = compileIR(question('ta:x^2;qf(t):=t+1;b:e^x;c:subst(e=2,e^x);d:ev(i+1,i=3);g:i^2;', 'fg(t):=t+100;r:fg(1);'));
  const result = await new Promise((resolve, reject) => {
    const w = new Worker(new URL(import.meta.url), {workerData: {root, compiled}});
    w.on('message', resolve); w.on('error', reject);
  });
  assert.equal(result.fg, 'fg(1)', 'a function of the feedback variables is still defined after the preparation: ' + result.fg);
  assert.equal(result.qf, 'qf(1)', 'a function of the question variables is still defined after the preparation: ' + result.qf);
  assert.equal(result.arrayThenAt, 'true', 'ATAlgEquiv no longer works after an array was made on its name: ' + result.arrayThenAt);
  assert.equal(result.simpAfter, 'true', 'simp is not true after an array was made on its name');
  assert.equal(result.b, '%e^x', 'e outside a binding is the constant: ' + result.b);
  assert.equal(result.c, '2^x', 'subst(e=2, e^x) binds the symbol: ' + result.c);
  assert.equal(result.d, '4', 'ev(i+1, i=3) binds the symbol: ' + result.d);
  assert.equal(result.g, '-1', 'i outside a binding is the constant: ' + result.g);
  console.log('author-scope ok', JSON.stringify(result));
} else {
  const {openNode} = await import(N + 'node-runtime.mjs');
  const {Engine} = require(N + 'question-engine.js');
  const STACK = require(N + 'stack-pin.js');
  const session = await openNode(workerData.root, {onOutput() {}});
  const engine = new Engine(x => session.evaluate(x), {stackCommit: STACK}, undefined);
  const q = {inputs: [{name: 'ans', type: 'algebraic', teacher: 'ta'}], simplify: true, assumepositive: false, assumereal: false, options: {}, prts: [], qtests: [], native_test_inputs: [],
    native: {schema: 1, stackRevision: STACK, questionHash: 'a'.repeat(64), compiled: {...workerData.compiled, prts: {}}, seed: 1}};
  const out = {};
  const ev = text => String(session.evaluate(text));
  // The names the program defines and the arrays it makes, written straight into the runtime like a program that skipped the compiler.
  ev('block([ATAlgEquiv,simp],ATAlgEquiv[1]:5,simp[1]:6,0)');
  out.arrayThenAt = ev('block([r],r:errcatch(ATAlgEquiv(x+1,1+x)),string(is(listp(r))))');
  out.simpAfter = ev('string(simp)');
  const program = engine.program(q, null, ['block([ctm_p:[b,c,d,g]],string(ctm_p))']);
  await engine.prepare(q, 1);
  out.fg = ev('block([fpprintprec:0],string(fg(1)))');
  out.qf = ev('block([fpprintprec:0],string(qf(1)))');
  const values = ev(program).replace(/^\[|\]$/g, '').split(',');
  [out.b, out.c, out.d, out.g] = values;
  parentPort.postMessage(out);
  process.exit(0);
}
