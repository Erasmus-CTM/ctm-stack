// SPDX-License-Identifier: AGPL-3.0-or-later
// The checks of a page without a STACK question (equiv-engine.js `create`, what equiv-worker.js runs) on the real runtime-v3: validation, grading,
// the options, the model answer, hostile text, and that one answer leaves nothing for the next. One session for all the cases.
// Needs CTM_STACK_NATIVE_PACKAGE (staged runtime-v3) and CTM_ADMISSION_ROOT (the folder with admission.js and admission-data.json); it does not skip.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import {createRequire} from 'node:module';
import {NodeMaximaSession} from '../../_extensions/ctm-stack/native/node-session.mjs';
const require = createRequire(import.meta.url);
const native = '../../_extensions/ctm-stack/native/';
const root = process.env.CTM_STACK_NATIVE_PACKAGE, folder = process.env.CTM_ADMISSION_ROOT || (process.env.CTM_CHECKERS_SOURCE && path.join(process.env.CTM_CHECKERS_SOURCE, 'src/ctm_checkers/stack'));
assert.ok(root && fs.existsSync(root + '/package.json') && folder && fs.existsSync(folder + '/admission.js'), 'needs CTM_STACK_NATIVE_PACKAGE and CTM_ADMISSION_ROOT; it does not skip');
globalThis.CTMMaximaQuestions = require(native + 'question-engine.js');
const equiv = require(native + 'equiv-engine.js');
const admission = require(path.join(folder, 'admission.js'))(JSON.parse(fs.readFileSync(path.join(folder, 'admission-data.json'))));
const language = JSON.parse(fs.readFileSync(new URL(native + 'equiv-language.json', import.meta.url), 'utf8'));
const session = new NodeMaximaSession(root);
const run = equiv.create(expression => session.evaluate(expression), admission, language);
test.after(async () => { await session.stop(); });

const MODEL = 'x^2-1=0\n(x-1)*(x+1)=0\nx=1 or x=-1';
const validate = (answer, options, teacher = MODEL) => run.validate({answer, teacher, options});
const grade = (answer, options, teacher = MODEL) => run.grade({answer, teacher, options});

test('the language file is the catalogue of the pinned STACK', () => {
  const data = JSON.parse(fs.readFileSync(new URL(native + 'compiler-data.json', import.meta.url), 'utf8'));
  assert.deepEqual({...language, latexReplacements: undefined}, {schema: 1, stackRevision: data.stackRevision, language: 'en', messages: data.messages, latexReplacements: undefined});
  assert.equal(language.latexReplacements['!LEFTSQ!'], '\\left[', 'and the words of the markers of its TeX');
  assert.equal(language.stackRevision, require(native + 'stack-pin.js'));
});

test('a chain of equivalent steps is valid and full marks', async () => {
  const checked = await validate(MODEL);
  assert.equal(checked.valid, true);
  assert.deepEqual(checked.lines.map(line => line.state), ['valid', 'valid', 'valid']);
  assert.match(checked.lines[1].symbol, /green.*Leftrightarrow/);
  const graded = await grade(MODEL);
  assert.deepEqual([graded.status, graded.passed, graded.score, graded.steps, graded.last], ['graded', true, 1, true, true]);
  assert.match(graded.argument, /^\\begin\{array\}/);
});

test('a step that is not an equivalence is a valid answer with no marks, and the argument shows where it breaks', async () => {
  const answer = 'x^2-1=0\nx=1';
  assert.equal((await validate(answer)).valid, true);
  const graded = await grade(answer);
  assert.deepEqual([graded.status, graded.passed, graded.score, graded.steps], ['graded', false, 0, false]);
  assert.match(graded.argument, /red.*Leftarrow/);
  assert.match(graded.note, /^ATEquivFirst:/, 'the first line is checked by default (the model answer has more than one line)');
});

test('every step valid but a last line that is not the model answer\'s is not full marks, unless the cell says final=false', async () => {
  const answer = 'x^2-1=0\nx=1 or x=-1', teacher = 'x^2-1=0\nx=1 or x=-1 or x=2';
  const graded = await grade(answer, {}, teacher);
  assert.deepEqual([graded.steps, graded.last, graded.passed], [true, false, false]);
  const free = await grade(answer, {final: false}, teacher);
  assert.deepEqual([free.steps, free.last, free.passed], [true, null, true]);
  assert.equal((await grade('x^2-1=0\nx=-1 or x=1', {}, MODEL)).passed, true, 'the same last line, written the other way round');
});

test('mixing reasoning by equivalence with rewriting is not valid input, and is not graded', async () => {
  const answer = 'x^2-1=0\n= (x-1)*(x+1)\nx=1';
  const checked = await validate(answer);
  assert.equal(checked.valid, false);
  assert.equal(checked.mixed, true);
  assert.match(checked.messages[0], /mix both/);
  const graded = await grade(answer);
  assert.deepEqual([graded.status, graded.passed, graded.score], ['invalid', false, 0]);
});

test('the first line is the model answer\'s when the cell says firstline', async () => {
  const other = 'x^2-4=0\nx=2 or x=-2';
  assert.equal((await validate(other, {firstline: false})).valid, true);
  const checked = await validate(other, {firstline: true});
  assert.equal(checked.valid, false);
  assert.equal(checked.lines[0].state, 'invalid');
  assert.match(checked.lines[0].message, /wrong first line/);
  assert.equal((await grade(MODEL, {firstline: true})).passed, true);
  assert.equal((await grade(other, {firstline: true})).passed, false);
});

test('comments are lines only with the option, and the verdict shows them as comments', async () => {
  const answer = 'x^2-1=0\n"factorise the left side"\n(x-1)*(x+1)=0';
  const refused = await validate(answer);
  assert.equal(refused.valid, false);
  assert.match(refused.lines[1].message, /comment/i);
  const allowed = await validate(answer, {comments: true});
  assert.equal(allowed.valid, true);
  assert.deepEqual(allowed.lines.map(line => line.state), ['valid', 'comment', 'valid']);
  assert.equal((await grade(answer, {comments: true}, 'x^2-1=0\n(x-1)*(x+1)=0')).passed, true);
  // Grading reads the lines as the validation does: without the option a comment is not graded, whatever the model answer holds.
  const graded = await grade(answer, {}, 'x^2-1=0\n(x-1)*(x+1)=0');
  assert.deepEqual([graded.status, graded.passed, graded.score], ['invalid', false, 0]);
  // The model answer is the author's: its comments are read whether or not the learner may write any.
  const commented = await grade('x^2-1=0\n(x-1)*(x+1)=0', {}, 'x^2-1=0\n"factorise"\n(x-1)*(x+1)=0');
  assert.deepEqual([commented.status, commented.passed], ['graded', true]);
});

test('assume_pos changes what is an equivalence for that check only', async () => {
  const answer = 'x^2=4\nx=2', teacher = 'x^2=4\nx=2';
  assert.equal((await grade(answer, {}, teacher)).passed, false);
  assert.equal((await grade(answer, {assumepos: true}, teacher)).passed, true);
  assert.equal((await grade(answer, {}, teacher)).passed, false, 'nothing of the option is left for the next check');
  const on = await validate(answer, {assumepos: true, hideequiv: false});
  assert.match(on.lines[1].symbol, /Leftrightarrow/);
  const off = await validate(answer, {});
  assert.match(off.lines[1].symbol, /Leftarrow/);
  assert.doesNotMatch(off.lines[1].symbol, /Leftrightarrow/);
});

test('the assumptions of a check are not left in the session', async () => {
  await grade('x^2=4\nx=2', {assumepos: true, assumereal: true, calculus: true}, 'x^2=4\nx=2');
  await validate('x^2=4\nx=2', {assumepos: true, assumereal: true, calculus: true});
  // asked outside any check: what a later program that sets nothing of its own would see
  assert.doesNotMatch(String(await session.evaluate('string([assume_pos,assume_real,stack_calculus])')), /true/);
});

test('hideequiv and hidedomain leave the signs and the domains out of the lines', async () => {
  const hidden = await validate(MODEL, {hideequiv: true, hidedomain: true});
  assert.equal(hidden.valid, true);
  assert.deepEqual(hidden.lines.map(line => line.symbol), [undefined, undefined, undefined]);
  assert.doesNotMatch(hidden.display, /Leftrightarrow/);
});

test('hostile text is refused before Maxima, the session is still good, and a line that Maxima cannot evaluate is a message', async () => {
  for (const text of [':lisp (quit)', '?a', 'a:3', 'x=1;', 'x=`1`', 'ev(x,simp)=1', '(' .repeat(300) + 'x' + ')'.repeat(300), 'x=1\n:lisp (print 1)', 'x"=1']) {
    const checked = await validate(text, {comments: true});
    assert.equal(checked.valid, false, text.slice(0, 30));
    assert.equal((await grade(text, {comments: true})).passed, false);
  }
  const checked = await validate('x=1\n1/0=x\nx=2');
  assert.equal(checked.valid, false);
  assert.equal(checked.lines[1].state, 'invalid');
  assert.ok(checked.lines[1].message);
  assert.equal((await grade(MODEL)).passed, true);
});

test('a blank answer is blank', async () => {
  assert.deepEqual([(await validate('  \n')).state, (await grade('')).status], ['blank', 'blank']);
});

test('a model answer that is not valid is the author\'s fault, not the learner\'s', async () => {
  await assert.rejects(() => grade(MODEL, {}, 'x=1\n:lisp (quit)'), error => error.kind === 'author' && /model answer/.test(error.message));
  await assert.rejects(() => validate(MODEL, {}, ''), error => error.kind === 'author');
});

test('options that are not booleans or small whole numbers are not taken for them', async () => {
  const o = equiv.optionsOf({comments: 'true', firstline: 1, assumepos: 'x;:lisp', checkvars: '1', insertstars: 9, final: 0, hideequiv: true});
  assert.deepEqual(o, {comments: false, firstline: false, hideequiv: true, hidedomain: false, assumepos: false, assumereal: false, calculus: false, forbidfloat: false, final: true, firstlineGiven: false, minlines: null, insertstars: 0, checkvars: 0});
});

test('an expression chain shows its check marks, and a domain is shown in full (the display vocabulary has \\checkmark and \\not)', async () => {
  const chain = '(x+1)^2\n= x^2+2*x+1';
  const checked = await validate(chain, {}, chain);
  assert.equal(checked.valid, true);
  assert.equal(checked.lines[1].symbol, '\\color{green}{\\checkmark}');
  assert.equal(checked.lines[1].tex, '=x^2+2\\cdot x+1');
  assert.match(checked.display, /checkmark/);
  const graded = await grade(chain, {}, chain);
  assert.deepEqual([graded.passed, graded.steps, graded.last], [true, true, true]);
  assert.match(graded.argument, /checkmark/);
  const domain = await validate('1/x=1\nx=1', {}, '1/x=1\nx=1');
  assert.match(domain.lines[0].domain, /\\not\\in/);
  assert.match((await grade('1/x=1\nx=1', {}, '1/x=1\nx=1')).argument, /\\not\\in/);
});

test('the markers of the domain are the words of the page (the brackets of an interval), in the lines, the display and the argument of the grade', async () => {
  const answer = 'sqrt(x)=2\nx=4', checked = await validate(answer, {}, answer);
  assert.match(checked.lines[0].domain, /\\left\[ 0,\\, \\infty \\right\)/);
  assert.ok(!JSON.stringify(checked).includes('!LEFT') && !JSON.stringify(checked).includes('!RIGHT'));
  const graded = await grade(answer, {}, answer);
  assert.ok(graded.argument.includes('\\left[') && !graded.argument.includes('!LEFT'));
});

test('a one-line answer is not full marks for an argument; the first line is the model answer\'s; the cell may turn both off', async () => {
  const model = 'sqrt(x)=2\nx=4';
  const one = await grade('sqrt(x)=2', {}, model);
  assert.deepEqual([one.status, one.passed, one.score, one.short], ['graded', false, 0, true]);
  const result = await grade('x=4', {}, model);
  assert.deepEqual([result.status, result.passed, result.score], ['invalid', false, 0], 'only the result, a first line that is not the exercise\'s');
  assert.match(result.input.lines[0].message, /wrong first line/);
  const free = await grade('x=4', {firstline: false, minlines: 0}, model);
  assert.deepEqual([free.status, free.passed], ['graded', true], 'with both off the result alone is what the test sees (the behaviour before the defaults)');
  assert.equal((await grade('x=4', {firstline: false, minlines: 0}, 'x=4')).passed, true);
  assert.equal((await grade(model, {}, model)).passed, true);
});

test('a model answer of one expression asks for neither the first line nor a second line, whatever comments it holds', async () => {
  // the first line of the answer is only checked against a model of two lines or more: `1+1` is another first line than `2`, and an equivalent one
  const loose = await grade('x=1+1', {}, 'x=2');
  assert.deepEqual([loose.status, loose.passed], ['graded', true]);
  // a comment of the model is no line of the argument: one expression line asks for one line
  const commented = await grade('x=2', {comments: true}, '"the answer"\nx=2');
  assert.deepEqual([commented.status, commented.passed], ['graded', true]);
});
