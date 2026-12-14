// SPDX-License-Identifier: AGPL-3.0-or-later
// The check that a build makes of the model answers of equivalence reasoning cells (native/equiv-build-check.mjs, which math-exercise runs with node): STACK's validation of
// each model answer and the model answer graded against itself. The real runtime-v4, the real admission bundle of ctm-checkers; it does not skip.
// Needs CTM_STACK_NATIVE_PACKAGE (staged runtime-v4) and CTM_CHECKERS_FOLDER (the built _extensions/ctm-checkers folder).
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
const root = process.env.CTM_STACK_NATIVE_PACKAGE, folder = process.env.CTM_CHECKERS_FOLDER || process.env.CTM_CHECKERS_EXTENSION;
assert.ok(root && fs.existsSync(root + '/package.json') && folder && fs.existsSync(path.join(folder, 'ctm-checkers-stack.js')), 'needs CTM_STACK_NATIVE_PACKAGE and CTM_CHECKERS_FOLDER; it does not skip');
const script = fileURLToPath(new URL('../../_extensions/ctm-stack/native/equiv-build-check.mjs', import.meta.url));
const bundle = path.join(folder, 'ctm-checkers-stack.js');
const check = (cells, extra = {}) => {
  const out = spawnSync(process.env.CTM_STACK_NODE || 'node', [script], {input: JSON.stringify({runtimeRoot: root, bundle, cells, ...extra}), encoding: 'utf8', timeout: 240000});
  return {status: out.status, body: JSON.parse(out.stdout || 'null'), stderr: out.stderr};
};
const cell = (name, lines, options = {}) => ({name, options, answer: lines});

test('good model answers have no problem, in one session for all the cells', () => {
  const result = check([
    cell('chain', ['x^2-5*x+6=0', '(x-2)*(x-3)=0', 'x=2 or x=3']),
    cell('commented', ['x^2-9=0', '"factorise the left side"', '(x-3)*(x+3)=0', 'x=3 or x=-3'], {comments: true}),
    cell('assume', ['x^2=9', 'x=3'], {assumepos: true}),
    cell('plusminus', ['x^2=4', 'x=+-2']),
    cell('expressions', ['(x+1)^2', '= (x+1)*(x+1)', '= x^2+2*x+1']),
    cell('empty options', ['x^2-1=0', '(x-1)*(x+1)=0', 'x=1 or x=-1'], []),
  ]);
  assert.deepEqual([result.status, result.body], [0, {problems: []}], result.stderr);
});

test('a model answer that STACK does not take as input, or that is not full marks against itself, is a problem with the reason', () => {
  const result = check([
    cell('system', ['[x+y=3,x-y=1]', '[x=2,y=1]']),
    cell('norealsolution', ['x^2=-1', 'false']),
    cell('repeats', ['x^2=9', 'x^2=9']),
    cell('mixed', ['x^2-1=0', '= (x-1)*(x+1)', 'x=1']),
    cell('fine', ['x^2=9', 'x=3 or x=-3']),
    cell('string', ['x^2=9', 'x=ascii(65)']),
    cell('lisp', ['x=1', ':lisp (quit)']),
    cell('wrongstep', ['x^2=4', 'x=2']),
    cell('blank', ['', '  ']),
  ]);
  assert.equal(result.status, 0, result.stderr);
  const by = {};
  for (const problem of result.body.problems) (by[problem.name] ||= []).push(problem.message);
  assert.deepEqual(Object.keys(by).sort(), ['blank', 'lisp', 'mixed', 'norealsolution', 'repeats', 'string', 'system', 'wrongstep']);
  assert.match(by.system[0], /does not take the model answer as input.*Lists are not allowed/);
  assert.match(by.norealsolution[0], /graded against itself does not have full marks: a step does not follow/);
  assert.match(by.repeats[0], /fewer than minlines 2 lines count/);
  assert.match(by.mixed[0], /does not take the model answer as input.*mix both/);
  assert.match(by.string[0], /does not take the model answer as input/);
  assert.match(by.string[0], /The function ascii makes a text/);
  assert.match(by.lisp[0], /does not take the model answer as input.*\(line 2:/);
  assert.match(by.wrongstep[0], /a step does not follow/);
  assert.match(by.blank[0], /is empty/);
});

test('the cell\'s own options apply to the model answer, as they do to a learner\'s answer', () => {
  // floats are refused by the cell that forbids them, a first line other than the model's would be asked for with firstline: the model's own is fine
  const result = check([cell('floats', ['2*x=1', 'x=0.5'], {forbidfloat: true}), cell('floatsok', ['2*x=1', 'x=0.5']), cell('first', ['x^2=4', 'x=2 or x=-2'], {firstline: true})]);
  assert.deepEqual(result.body.problems.map(problem => problem.name), ['floats']);
});

test('a request that is not valid, an admission of another STACK and a missing admission are errors with a status, never an empty verdict', () => {
  for (const request of [{cells: 'x'}, {runtimeRoot: root, bundle: '/nonexistent/ctm-checkers-stack.js', cells: []}, {runtimeRoot: root, bundle, cells: [{name: 'x', answer: 'x=1'}]}]) {
    const out = spawnSync(process.env.CTM_STACK_NODE || 'node', [script], {input: JSON.stringify(request), encoding: 'utf8', timeout: 120000});
    assert.notEqual(out.status, 0);
    assert.ok(JSON.parse(out.stdout).error);
  }
  const out = spawnSync(process.env.CTM_STACK_NODE || 'node', [script], {input: 'not json', encoding: 'utf8', timeout: 60000});
  assert.notEqual(out.status, 0);
  // an admission that is for another STACK than this ctm-stack's (the revision in the bundle changed) is refused
  const pin = fs.readFileSync(bundle, 'utf8').match(/[0-9a-f]{40}/g).find(revision => revision === fs.readFileSync(new URL('../../_extensions/ctm-stack/native/stack-pin.js', import.meta.url), 'utf8').match(/[0-9a-f]{40}/)[0]);
  assert.ok(pin, 'the bundle holds the revision of the pin');
  const folder = fs.mkdtempSync(path.join(os.tmpdir(), 'equiv-build-check-'));
  try {
    const other = path.join(folder, 'ctm-checkers-stack.js');
    fs.writeFileSync(other, fs.readFileSync(bundle, 'utf8').split(pin).join('0'.repeat(40)));
    const wrong = spawnSync(process.env.CTM_STACK_NODE || 'node', [script], {input: JSON.stringify({runtimeRoot: root, bundle: other, cells: []}), encoding: 'utf8', timeout: 120000});
    assert.notEqual(wrong.status, 0);
    assert.match(JSON.parse(wrong.stdout).error, /is for STACK 0{40}, this ctm-stack for /);
  } finally { fs.rmSync(folder, {recursive: true, force: true}); }
});
