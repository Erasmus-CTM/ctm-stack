// SPDX-License-Identifier: AGPL-3.0-or-later
// Isolation between two questions that share one Maxima worker. The first question writes, orders, assumes, declares,
// defines, fills hashed arrays and changes simp; the second question, compiled and run afterwards in the same worker, must see none of it.
// Runs on the staged runtime-v3 and never skips.
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {Worker, isMainThread, workerData, parentPort} from 'node:worker_threads';
const root = process.env.CTM_STACK_NATIVE_PACKAGE;
const N = '../../_extensions/ctm-stack/native/';
const require = createRequire(import.meta.url);
const question = (variables, show) => ({variables, inputs: [{name: 'ans', type: 'algebraic', teacher: '1'}], prts: [], qtests: [],
  questiontext: '{@a@}', generalfeedback: '', specificfeedback: '', questionnote: '', show});
if (isMainThread) {
  assert.ok(root, 'author-isolation needs CTM_STACK_NATIVE_PACKAGE; it does not skip');
  const {compileIR} = await import(N + 'author-compiler.mjs');
  const programs = [
    // first question: changes everything a question may change
    ['first', 'ordergreat(zi,zj);assume(zx>0);dw:assume(zy>0);hw(n):=(assume(zz>0),n);dz:hw(1);declare(zn,integer);declare(zk,even);zf(x):=x+1;zg:lambda([x],x+2);zv:5;zb[1]:7;zb[2]:8;zc[3]:9;simp:false;exp:3;e:4;a:zf(zv)+zg(1)+zi+zj;b:zx+zn+zk;a0:stack_dispvalue(zq0(zi+1));'],
    // second question: observes
    ['second', 'a1:zf(2);a2:zv;a3:zi+zj;a4:1;a5:is(zx>0);a12:is(zy>0);a13:is(zz>0);a6:sin(%pi*zn);a7:cos(%pi*zk);a8:exp+e;a9:1+1;a10:sin(0);a11:zg(1);a14:zb[1];a15:zb[2]+zc[3];'],
    // third question: orders the name that the first one called as an undefined function (the call leaves the property `noun` on the symbol; the 18.1 library
    // questions follow one that calls x(y+1) and order x, y, u): it must run.
    ['third', 'ordergreat(zq0,zr);a:1'],
    // Fourth and fifth: a rule that a question installs through a callee that the build cannot see (a string held in a variable) must be stopped
    // by the run-time check of the callee and leave no rule behind: sin(zq) stays sin(zq) afterwards.
    ['attack', 'fn:"tellsimpafter";a:apply(fn,[sin(zq),0]);'],
    ['attack-map', 'fn:"tellsimpafter";a:map(fn,[sin(zq)]);'],
    ['after-attack', 'a1:sin(zq);a2:zq+1;'],
  ].map(([name, v]) => [name, compileIR(question(v)), v]);
  const result = await new Promise((resolve, reject) => {
    const w = new Worker(new URL(import.meta.url), {workerData: {root, programs: programs.map(([n, c]) => [n, c]),
      constantPrograms: ['ordergreat(i,j,k);a:1', 'orderless(i,j);a:1', 'ordergreat(Pi,PI);a:1', 'ordergreat(stack_unit_si_prefix_code,URL_BASE);a:1', 'orderless(PLOT_SIZE,MAXIMA_VERSION_STR);a:1'].map(t => [t, compileIR(question(t))])}});
    w.on('message', resolve); w.on('error', reject);
  });
  assert.ok(result.attack.err >= 2 && result['attack-map'].err >= 2, 'a callee through a variable was not stopped at run time: ' + JSON.stringify([result.attack, result['attack-map']]));
  assert.equal(result['after-attack'].a1, 'sin(zq)', 'a rule installed through a variable callee is still in force: ' + JSON.stringify(result['after-attack']));
  // What the build refuses before it can run: a callee built from data, whatever name it builds.
  for (const text of ['vb:vconcat(verb,ify);es:apply(vb,[sconcat("eval_","string")]);ap:vconcat(app,ly);a:apply(ap,[es,[sconcat("?print(",1234567,")")]]);',
    'ap:vconcat(app,ly); a:apply(ap,[vconcat(tell,simpafter),[sin(q),0]]);']) assert.throws(() => compileIR(question(text)), /vconcat/, text);
  assert.equal(result.first.err, 1, 'the first question ran with errors: ' + JSON.stringify(result.first));
  const s = result.second;
  assert.equal(s.err, 1, 'the second question ran with errors: ' + JSON.stringify(s));
  assert.equal(s.a1, 'zf(2)', 'a function defined by the first question is still defined');
  assert.equal(s.a2, 'zv', 'a variable of the first question is still set');
  assert.equal(s.a3, 'zj+zi', 'the ordering of the first question is still in force (default order is descending): ' + s.a3);
  assert.equal(s.a5, 'unknown', 'an assumption of the first question is still in force');
  assert.equal(s.a12, 'unknown', 'an assumption made by a nested assume is still in force');
  assert.equal(s.a13, 'unknown', 'an assumption made inside a function is still in force');
  assert.equal(s.a6, 'sin(%pi*zn)', 'a declaration of the first question is still in force');
  assert.equal(s.a7, 'cos(%pi*zk)', 'a declaration of the first question is still in force');
  assert.equal(s.a8, 'exp+%e', 'a written name of the first question is still set: ' + s.a8);
  assert.equal(s.a9, '2', 'simp of the first question is still off');
  assert.equal(s.a11, 'zg(1)', 'a lambda of the first question is still bound');
  assert.equal(s.a14, 'zb[1]', 'a hashed array made by the first question (zb[1]:7) is still there: ' + s.a14);
  assert.equal(s.a15, 'zc[3]+zb[2]', 'a hashed array made by the first question is still there: ' + s.a15);
  assert.equal(result.constantsBefore, '[%e,%i,%pi,%pi,%pi]');
  for (const [text, value] of result.constants) assert.equal(value, result.constantsBefore, 'after ' + text + ' the constants e, i, pi, Pi, PI are bound as before: ' + value);
  assert.ok(result.library.includes('file:////ctm/plots/') && result.library.includes('true'), 'a library value was lost to an ordering: ' + result.library);
  assert.equal(result.restored, result.library, 'a killed library value is not bound again');
  assert.ok(result.refused.includes('ordergreat(stack_unit_si_prefix_code,URL_BASE);a:1'), 'the ordering of library symbols was not refused: ' + JSON.stringify(result.refused));
  assert.equal(result.after.simp, 'true');
  assert.equal(result.after.baseline, 'true', 'the library facts present at start were lost');
  console.log('author-isolation ok', JSON.stringify(result.first), JSON.stringify(s));
} else {
  const {openNode} = await import(N + 'node-runtime.mjs');
  const {Engine} = require(N + 'question-engine.js');
  const STACK = require(N + 'stack-pin.js');
  const session = await openNode(workerData.root, {onOutput() {}});
  const engine = new Engine(x => session.evaluate(x), {stackCommit: STACK}, undefined);
  const out = {};
  const base = String(session.evaluate('block([p],p:facts(),string(p))'));
  for (const [name, compiled] of workerData.programs) {
    const names = Object.keys(compiled.variables.references.write);
    const q = {inputs: [{name: 'ans', type: 'algebraic', teacher: '1'}], simplify: true, assumepositive: false, assumereal: false, options: {}, prts: [],
      native: {schema: 1, stackRevision: STACK, questionHash: 'a'.repeat(64), compiled: {...compiled, prts: {}}, seed: 1}};
    const exact = n => 'block([ctm_p:' + n + ',fpprintprec:0],string(ctm_p))';
    const body = 'sconcat(' + names.map(n => exact(n) + ',"|"').join(',') + ',length(%ERR))';
    let raw;
    // A program that a run-time check stops ends with an error of the session: the question is refused, nothing else.
    try { raw = String(session.evaluate(engine.program(q, null, [body]))); }
    catch (error) { if (!name.startsWith('attack')) throw error; out[name] = {raw: 'stopped', err: 99}; continue; }
    const values = raw.split('|');
    const row = {raw};
    // values are printed in program order of `names`; positions are matched by name, expressions with commas are not used here
    names.forEach((n, i) => { row[n] = values[i]; });
    row.err = Number(values[values.length - 1]);
    out[name] = row;
  }
  const rest = k => String(session.evaluate(k));
  // An ordering of the constants (ordergreat(i,j,k), orderless(i,j)) is ended with kill, which removes the bindings that the runtime
  // starts with: the programs that follow must read e, i, pi, Pi and PI as before.
  const constants = 'string([e,i,pi,Pi,PI])';
  const before = String(session.evaluate(constants));
  for (const text of ['ordergreat(i,j,k);a:1', 'orderless(i,j);a:1', 'ordergreat(Pi,PI);a:1', 'ordergreat(stack_unit_si_prefix_code,URL_BASE);a:1', 'orderless(PLOT_SIZE,MAXIMA_VERSION_STR);a:1']) {
    const compiled = workerData.constantPrograms.find(([t]) => t === text)[1];
    const q = {inputs: [{name: 'ans', type: 'algebraic', teacher: '1'}], simplify: true, assumepositive: false, assumereal: false, options: {}, prts: [],
      native: {schema: 1, stackRevision: STACK, questionHash: 'a'.repeat(64), compiled: {...compiled, prts: {}}, seed: 1}};
    // A program that orders a symbol of the library stops (the runtime refuses it); what matters is that the worker is unchanged afterwards.
    try { session.evaluate(engine.program(q, null, ['1'])); } catch (error) { (out.refused = out.refused || []).push(text); }
    out.constants = (out.constants || []).concat([[text, String(session.evaluate(constants))]]);
  }
  out.constantsBefore = before;
  const library = 'string([URL_BASE,PLOT_SIZE,MAXIMA_VERSION_STR,is(length(stack_unit_si_prefix_code)>0),listp(stack_unit_si_unit_code)])';
  out.library = String(session.evaluate(library));
  // The backstop: a baseline value that kill removed is bound again by the end of the program, whatever removed it.
  session.evaluate('block([],ordergreat(URL_BASE,PLOT_SIZE),kill(URL_BASE,PLOT_SIZE),ctm_isolation_end())');
  out.restored = String(session.evaluate(library));
  out.after = {simp: rest('simp'), baseline: String(session.evaluate('block([p],p:facts(),is(string(p)=' + JSON.stringify(base) + '))'))};
  parentPort.postMessage(out);
  process.exit(0);
}

