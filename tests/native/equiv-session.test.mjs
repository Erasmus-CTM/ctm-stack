// SPDX-License-Identifier: AGPL-3.0-or-later
// The checks of a page without a STACK question (equiv-engine.js `create`, what equiv-worker.js runs) on the real runtime-v4: validation, grading,
// the options, the model answer, hostile text, and that one answer leaves nothing for the next. One session for all the cases.
// Needs CTM_STACK_NATIVE_PACKAGE (staged runtime-v4) and CTM_ADMISSION_ROOT (the folder with admission.js and admission-data.json); it does not skip.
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

test('the language file is the catalogue of the pinned STACK, with its licence', () => {
  const data = JSON.parse(fs.readFileSync(new URL(native + 'compiler-data.json', import.meta.url), 'utf8'));
  assert.deepEqual({...language, latexReplacements: undefined},
    {schema: 1, licence: data.licence, stackRevision: data.stackRevision, language: 'en', messages: data.messages, latexReplacements: undefined});
  assert.ok(language.licence.startsWith('AGPL-3.0-or-later AND GPL-3.0-or-later;'), 'STACK\'s messages: both licences (NOTICE)');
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

// Trivial arguments (the audit of 2026-12-12, F02): the first line of a correct argument is equivalent to its last, so a check of the last line by
// equivalence took the first line written again. The default is the form of the model answer's last line (up to commutativity and associativity), and a line
// that is the line before it written again is no line of the argument (the second review: `minlines` counts the lines that are new in form).
// [what, answer, model answer, why it has no marks]: 'last' the last line is not the model answer's, 'repeat' the argument has lines that only repeat.
const TRIVIAL = [
  ['the given first line restated', 'x^2-5*x+6=0\nx^2-5*x+6=0', 'x^2-5*x+6=0\n(x-2)*(x-3)=0\nx=2 or x=3', 'repeat'],
  ['one rewrite that solves nothing (the sides turned)', '2*x+3=7\n7=2*x+3', '2*x+3=7\n2*x=4\nx=2', 'repeat'],
  ['a rewrite of the first line', 'x^2-1=0\nx^2=1', MODEL, 'last'],
  ['an expression written again', '(x+1)^2\n(x+1)^2', '(x+1)^2\n(x+1)*(x+1)\nx^2+2*x+1', 'repeat'],
  ['a step on the way that is not the end', 'x^2-1=0\n(x-1)*(x+1)=0', MODEL, 'last'],
  ['the last line is the model answer\'s first', 'x^2-1=0\nx^2-1=0\nx^2-1=0', MODEL, 'repeat'],
  ['an inequality written the other way round', '2*x+1>5\n5<2*x+1', '2*x+1>5\n2*x>4\nx>2', 'repeat'],
];
for (const [what, answer, teacher, why] of TRIVIAL) {
  test('an argument that does not come to the form of the model answer is not full marks: ' + what, async () => {
    const graded = await grade(answer, {}, teacher);
    assert.equal(graded.status, 'graded');
    assert.equal(graded.passed, false);
    assert.equal(graded.score, 0);
    if (why === 'last') {
      assert.equal(graded.last, false, 'every step is an equivalence, the last line is not the model answer\'s');
      // final=none is the author's choice to ask for the steps only, final=equiv the earlier check by equivalence: both take it, which is why neither is the default
      assert.equal((await grade(answer, {final: 'equiv'}, teacher)).passed, true);
      assert.equal((await grade(answer, {final: false}, teacher)).passed, true);
    } else {
      assert.deepEqual([graded.short, graded.reason, graded.last], [true, 'repeat', null], 'the line that repeats is no line, so the argument is too short');
      // a line that only repeats is no step whatever the check of the last line says
      assert.equal((await grade(answer, {final: 'equiv'}, teacher)).passed, false);
      assert.equal((await grade(answer, {final: false}, teacher)).passed, false);
    }
  });
}

test('the model answers, and an argument that comes to the same form up to commutativity and associativity, are full marks', async () => {
  for (const [, , teacher] of TRIVIAL) assert.equal((await grade(teacher, {}, teacher)).score, 1, teacher);
  const reorder = await grade('x^2-1=0\n(x-1)*(x+1)=0\nx=-1 or x=1', {}, MODEL);
  assert.deepEqual([reorder.passed, reorder.last], [true, true]);
  assert.equal((await grade('x^2-5*x+6=0\nx=3 or x=2', {}, 'x^2-5*x+6=0\n(x-2)*(x-3)=0\nx=2 or x=3')).passed, true, 'a step less than the model answer, the same end');
  assert.equal((await grade('(x+1)^2\n1+2*x+x^2', {}, '(x+1)^2\n(x+1)*(x+1)\nx^2+2*x+1')).passed, true, 'the terms in another order');
});

test('the check of the last line has three values: form (default), equiv and none', async () => {
  const teacher = 'x^2-1=0\nx=1 or x=-1';
  assert.deepEqual([(await grade('x^2-1=0\nx^2=1', {final: 'form'}, teacher)).passed, (await grade('x^2-1=0\nx^2=1', {final: true}, teacher)).passed], [false, false]);
  assert.equal((await grade('x^2-1=0\nx^2=1', {final: 'equiv'}, teacher)).passed, true);
  // an unknown value is the strict check, and the three values are all that the grade reports: with none, no verdict on the last line
  assert.equal((await grade('x^2-1=0\nx^2=1', {final: 'x;:lisp'}, teacher)).passed, false);
  assert.equal((await grade('x^2-1=0\nx^2=1', {final: 'none'}, teacher)).last, null);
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
  assert.deepEqual(o, {comments: false, firstline: false, hideequiv: true, hidedomain: false, assumepos: false, assumereal: false, calculus: false, forbidfloat: false, final: 'form', firstlineGiven: false, minlines: null, insertstars: 0, checkvars: 0});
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
  // (the last line is the form of the model's, a cell that only asks for the value says final=equiv)
  const loose = await grade('x=1+1', {final: 'equiv'}, 'x=2');
  assert.deepEqual([loose.status, loose.passed], ['graded', true]);
  assert.equal((await grade('x=1+1', {}, 'x=2')).passed, false, 'the last line has the form of the model answer\'s by default');
  // a comment of the model is no line of the argument: one expression line asks for one line
  const commented = await grade('x=2', {comments: true}, '"the answer"\nx=2');
  assert.deepEqual([commented.status, commented.passed], ['graded', true]);
});

// ---- the second review of the batch
const QUADRATIC = 'x^2-5*x+6=0\n(x-2)*(x-3)=0\nx=2 or x=3';
const NINE = 'x^2=9\nx=3 or x=-3';

test('a line that has the form of the line before it does not count: the result written twice is not an argument (firstline=false, the example equiv-anystart)', async () => {
  const twice = await grade('x=3 or x=-3\nx=3 or x=-3', {firstline: false}, NINE);
  assert.deepEqual([twice.status, twice.passed, twice.score, twice.short, twice.reason], ['graded', false, 0, true, 'repeat']);
  // in another order of the parts, the same line
  assert.equal((await grade('x=-3 or x=3\nx=3 or x=-3', {firstline: false}, NINE)).passed, false);
  // the argument that starts at its result, goes elsewhere and comes back is not an argument that starts anywhere: its first line already is the result
  const back = await grade('x=3 or x=-3\nx^2=9\nx=3 or x=-3', {firstline: false}, NINE);
  assert.deepEqual([back.passed, back.short, back.reason], [false, true, 'start']);
  // a comment between the two is not a line that counts (the lines that count are the lines that are not comments)
  const commented = await grade('x=3 or x=-3\n"a note"\nx=-3 or x=3', {firstline: false, comments: true}, NINE);
  assert.deepEqual([commented.passed, commented.short, commented.reason], [false, true, 'repeat']);
  // with a start of its own the argument is the model answer's, or another one that is right
  for (const answer of ['x^2=9\nx=3 or x=-3', 'x^2-9=0\nx=3 or x=-3', '(x-3)*(x+3)=0\nx=3 or x=-3']) assert.equal((await grade(answer, {firstline: false}, NINE)).passed, true, answer);
  // the author who asks for the result alone (minlines=0) has it
  assert.equal((await grade('x=3 or x=-3', {firstline: false, minlines: 0}, NINE)).passed, true);
  // and so does a cell of one line for a model answer of one line
  assert.equal((await grade('x=3 or x=-3', {}, 'x=3 or x=-3')).passed, true);
});

test('a line cannot be repeated to make an argument as long as minlines asks (minlines=3)', async () => {
  for (const answer of ['x^2-5*x+6=0\nx=2 or x=3\nx=2 or x=3', 'x^2-5*x+6=0\nx^2-5*x+6=0\nx=2 or x=3', 'x^2-5*x+6=0\n0=x^2-5*x+6\nx=2 or x=3', 'x^2-5*x+6=0\nx=3 or x=2\nx=2 or x=3']) {
    const graded = await grade(answer, {minlines: 3}, QUADRATIC);
    assert.deepEqual([graded.passed, graded.score, graded.short, graded.reason, graded.minlines], [false, 0, true, 'repeat', 3], answer);
  }
  // three lines that are three lines, and the lines of an argument with comments between them
  assert.equal((await grade(QUADRATIC, {minlines: 3}, QUADRATIC)).passed, true);
  assert.equal((await grade('x^2-5*x+6=0\n"factor"\n(x-2)*(x-3)=0\n"read off the roots"\nx=3 or x=2', {minlines: 3, comments: true}, QUADRATIC)).passed, true);
  // fewer lines than asked says so as before
  assert.equal((await grade('x^2-5*x+6=0\nx=2 or x=3', {minlines: 3}, QUADRATIC)).reason, 'few');
  // a line that is the line before it with other terms is a new line (a rewrite that is no repetition in form)
  assert.equal((await grade('(x+1)^2\n(x+1)*(x+1)\nx^2+2*x+1', {minlines: 3}, '(x+1)^2\n(x+1)*(x+1)\nx^2+2*x+1')).passed, true);
});

test('a line that is an earlier line again (not only the line just before it) does not count either (minlines=3)', async () => {
  // the review of round 3: A, B, A, B has two lines that count, not four
  for (const answer of ['x^2-5*x+6=0\nx=2 or x=3\nx^2-5*x+6=0\nx=2 or x=3', 'x^2-5*x+6=0\nx=2 or x=3\n0=x^2-5*x+6\nx=3 or x=2', 'x^2-5*x+6=0\nx=2 or x=3\nx^2-5*x+6=0']) {
    const graded = await grade(answer, {minlines: 3, final: 'none'}, QUADRATIC);
    assert.deepEqual([graded.passed, graded.score, graded.short, graded.reason, graded.minlines], [false, 0, true, 'repeat', 3], answer);
  }
  // and with the default check of the last line, the same argument ends at the result
  const abab = await grade('x^2-5*x+6=0\nx=2 or x=3\nx^2-5*x+6=0\nx=2 or x=3', {minlines: 3}, QUADRATIC);
  assert.deepEqual([abab.passed, abab.short, abab.reason], [false, true, 'repeat']);
  // an argument that goes back to an earlier line is not refused for that: it has the lines that count, and they are enough
  const back = await grade('x^2-5*x+6=0\n(x-2)*(x-3)=0\nx^2-5*x+6=0\n(x-2)*(x-3)=0\nx=2 or x=3', {minlines: 3}, QUADRATIC);
  assert.deepEqual([back.passed, back.score, back.short], [true, 1, undefined]);
  assert.equal((await grade('x^2=9\nx^2-9=0\nx^2=9\nx=3 or x=-3', {}, NINE)).passed, true, 'two lines are asked for, and there are three that count');
  // a comment between the lines does not make a line of one that is an earlier line
  const commented = await grade('x^2-5*x+6=0\n"a note"\nx=2 or x=3\n"another"\nx^2-5*x+6=0', {minlines: 3, comments: true, final: 'none'}, QUADRATIC);
  assert.deepEqual([commented.passed, commented.reason], [false, 'repeat']);
});

test('the constant text symbols (space, newline, tab) are no part of a line: `space` is a text that the check of the lines refuses, the others are forbidden constants', async () => {
  for (const answer of ['x=space', 'x=2\nx=space', 'x=newline', 'x=tab']) {
    const checked = await validate(answer, {}, 'x=2');
    assert.equal(checked.valid, false, answer);
    assert.ok(checked.lines.some(line => line.state === 'invalid' && line.message), answer);
  }
});

test('an argument that starts at its result is refused only where the last line is checked by form (final=form); with final=equiv or none it is the lines it asks for', async () => {
  const REVERSE = '(x+1)^2\n=x^2+2*x+1';
  // final=form (the default): the argument that starts at the model answer's last line is not an argument of the exercise
  const reverseForm = await grade('x^2+2*x+1\n=(x+1)^2', {firstline: false}, REVERSE);
  assert.deepEqual([reverseForm.passed, reverseForm.short, reverseForm.reason], [false, true, 'start']);
  const nineForm = await grade('x=3 or x=-3\nx^2=9', {firstline: false}, NINE);
  assert.deepEqual([nineForm.passed, nineForm.short, nineForm.reason], [false, true, 'start']);
  // final=equiv: the reverse chain is the same chain read the other way, and has full marks
  for (const final of ['equiv', 'none']) {
    const reverse = await grade('x^2+2*x+1\n=(x+1)^2', {firstline: false, final}, REVERSE);
    assert.deepEqual([final, reverse.status, reverse.passed, reverse.score, reverse.short], [final, 'graded', true, 1, undefined]);
    // the line that is the result, then the equation that it solves: as good as the other direction (x^2=9 then x^2-9=0 has full marks)
    assert.equal((await grade('x=3 or x=-3\nx^2=9', {firstline: false, final}, NINE)).passed, true, final);
    assert.equal((await grade('x^2=9\nx^2-9=0', {firstline: false, final}, NINE)).passed, true, final);
    // what repeats is still not a line, whatever the check of the last line says
    const twice = await grade('x=3 or x=-3\nx=-3 or x=3', {firstline: false, final}, NINE);
    assert.deepEqual([twice.passed, twice.reason], [false, 'repeat'], final);
  }
});

test('the result written twice is not full marks, for each kind of cell of the examples (default cells, firstline, comments, assume_pos, any start)', async () => {
  const cells = [
    ['equiv-chain', QUADRATIC, {}, 'x=2 or x=3'],
    ['equiv-firstline', 'x^2-4=0\n(x-2)*(x+2)=0\nx=2 or x=-2', {firstline: true}, 'x=2 or x=-2'],
    ['equiv-comments', 'x^2-9=0\n"factorise the left side"\n(x-3)*(x+3)=0\nx=3 or x=-3', {comments: true}, 'x=3 or x=-3'],
    ['equiv-assume-pos', 'x^2=9\nx=3', {assumepos: true}, 'x=3'],
    ['equiv-wrong-step', 'x^2=4\nx=2 or x=-2', {}, 'x=2 or x=-2'],
    ['equiv-mixed', 'x^2+2*x+1\n(x+1)^2', {}, '(x+1)^2'],
    ['equiv-anystart', NINE, {firstline: false}, 'x=3 or x=-3'],
  ];
  for (const [label, model, options, result] of cells) {
    assert.equal((await grade(model, options, model)).passed, true, label + ': the model answer');
    const twice = await grade(result + '\n' + result, options, model);
    assert.equal(twice.passed, false, label + ': the result twice');
    assert.equal(twice.score, 0, label);
  }
});

test('the plus/minus is the same last line as its alternatives, in both directions, and the inequalities as written either way round (the form of the last line)', async () => {
  const square = 'x^2=4\nx=2 or x=-2';
  assert.equal((await grade('x^2=4\nx=+-2', {}, square)).passed, true, 'x=+-2 for x=2 or x=-2');
  assert.equal((await grade(square, {}, 'x^2=4\nx=+-2')).passed, true, 'x=2 or x=-2 for x=+-2');
  assert.equal((await grade('x^2=4\nx=+-2', {}, 'x^2=4\nx=+-2')).passed, true);
  assert.equal((await grade('x^2=4\nx=-2 or x=2', {}, 'x^2=4\nx=+-2')).passed, true);
  assert.equal((await grade('x^2=2\nx=+-sqrt(2)', {}, 'x^2=2\nx=sqrt(2) or x=-sqrt(2)')).passed, true, 'x=+-sqrt(2)');
  assert.equal((await grade('x^2=2\nx=-sqrt(2) or x=sqrt(2)', {}, 'x^2=2\nx=+-sqrt(2)')).passed, true);
  assert.equal((await grade('x^2=4\nx=+-3', {}, 'x^2=4\nx=+-2')).passed, false, 'another value is not the same line');
  const linear = '2*x+1>5\n2*x>4\nx>2', ge = '2*x>=4\nx>=2', range = '(x-2)*(x-5)<0\nx>2 and x<5';
  assert.equal((await grade('2*x+1>5\n2<x', {}, linear)).passed, true, '2<x for x>2');
  assert.equal((await grade('2*x>=4\n2<=x', {}, ge)).passed, true, '2<=x for x>=2');
  assert.equal((await grade('(x-2)*(x-5)<0\n2<x and x<5', {}, range)).passed, true, '2<x and x<5');
  assert.equal((await grade('(x-2)*(x-5)<0\nx<5 and x>2', {}, range)).passed, true);
  assert.equal((await grade('(x-2)*(x-5)<0\n5>x and 2<x', {}, range)).passed, true);
  assert.equal((await grade(range, {}, '(x-2)*(x-5)<0\n2<x and x<5')).passed, true, 'and the other way round');
  for (const [answer, teacher] of [['2*x+1>5\nx<2', linear], ['2*x>=4\nx>2', ge], ['2*x>=4\nx<=2', ge], ['(x-2)*(x-5)<0\nx>2 and x>5', range]])
    assert.equal((await grade(answer, {}, teacher)).passed, false, answer);
  // what the form check does not take for the same line: 0.5 and 1/2, 2^(1/2) and sqrt(2) (documented in docs/equiv-input.md), and the check by equivalence does
  assert.equal((await grade('2*x=1\nx=0.5', {}, '2*x=1\nx=1/2')).passed, false);
  assert.equal((await grade('2*x=1\nx=0.5', {final: 'equiv'}, '2*x=1\nx=1/2')).passed, true);
  assert.equal((await grade('x^2=2\nx=2^(1/2) or x=-2^(1/2)', {}, 'x^2=2\nx=sqrt(2) or x=-sqrt(2)')).passed, false);
  // the trivial arguments of the first audit are still not full marks with the written-out form
  for (const [, answer, teacher] of TRIVIAL) assert.equal((await grade(answer, {}, teacher)).passed, false, answer);
});

test('a last line written as `= expression` is the same line as the expression, in the answer and in the model answer', async () => {
  const chain = 'x^2+2*x+1\n(x+1)^2';
  assert.equal((await grade('x^2+2*x+1\n= (x+1)^2', {}, chain)).passed, true);
  assert.equal((await grade(chain, {}, 'x^2+2*x+1\n= (x+1)^2')).passed, true);
  assert.equal((await grade('x^2+2*x+1\n= (x+1)^2', {}, 'x^2+2*x+1\n= (x+1)^2')).passed, true);
  // and a line that is written as `= expression` repeats the line before it when it is that line
  assert.equal((await grade('x^2+2*x+1\n= x^2+2*x+1\n= (x+1)^2', {minlines: 3}, 'x^2+2*x+1\n= (x+1)*(x+1)\n= (x+1)^2')).short, true);
});

test('the check of a last line that cannot be compared is no mark (the guard of ctm_fin)', async () => {
  // ATEqualComAss of the last lines fails (the program is changed to make it raise an error): the argument is graded, its steps are right, and the last line is not
  const failing = equiv.create(expression => session.evaluate(/ctm_fin/.test(expression) ? expression.replace('ATEqualComAss(', 'error("the comparison fails",') : expression), admission, language);
  const graded = await failing.grade({answer: MODEL, teacher: MODEL, options: {}});
  assert.deepEqual([graded.steps, graded.last, graded.passed, graded.score], [true, false, false, 0]);
  // and the same program unchanged is full marks
  assert.equal((await grade(MODEL)).passed, true);
});

test('lines that cannot be compared with the line before them do not count as steps (the form comparison fails closed)', async () => {
  // every ATEqualComAss of the count of lines fails: no line is known to differ from the one before it, so the argument has one line that counts and is short
  const failing = equiv.create(expression => session.evaluate(/ctm_form:/.test(expression) ? expression.split('ATEqualComAss(').join('error("the comparison fails",') : expression), admission, language);
  const graded = await failing.grade({answer: MODEL, teacher: MODEL, options: {}});
  assert.deepEqual([graded.short, graded.reason, graded.passed, graded.score], [true, 'repeat', false, 0]);
  assert.equal((await grade(MODEL)).passed, true);
});

test('a function that makes a text is refused in a line, in every place of a line, whatever the cell says about comments', async () => {
  for (const comments of [false, true]) {
    for (const line of ['x+ascii(65)=0', 'ascii(65)', 'x=ascii(92)', 'ascii(123)=ascii(125)']) {
      const answer = 'x^2-5*x+6=0\n' + line + '\nx=2 or x=3';
      const checked = await validate(answer, {comments}, QUADRATIC);
      assert.equal(checked.valid, false, line);
      assert.equal(checked.lines[1].state, 'invalid', line);
      assert.match(checked.lines[1].message, /ascii makes a text/, line);
      assert.equal(checked.lines[0].state, 'valid');
      const graded = await grade(answer, {comments}, QUADRATIC);
      assert.deepEqual([graded.status, graded.passed, graded.score], ['invalid', false, 0], line);
    }
  }
  // a text that is only a comment is a comment, with the option, and a line of the argument that is a text is not
  assert.equal((await validate('x^2-5*x+6=0\n"factor"\nx=2 or x=3', {comments: true}, QUADRATIC)).valid, true);
});

test('a line that cannot be searched for a text is not taken for a line without one', async () => {
  // the search of the value of each line fails (the program is changed to make scanmap raise an error): the lines are refused, not passed unread
  const failing = equiv.create(expression => session.evaluate(/ctm_hits/.test(expression) ? expression.replace('scanmap(', 'error("the search fails",') : expression), admission, language);
  const checked = await failing.validate({answer: QUADRATIC, teacher: QUADRATIC, options: {}});
  assert.equal(checked.valid, false);
  assert.match(checked.lines[0].message, /A text in quotes is a comment/);
  // and the same program unchanged takes the lines
  assert.equal((await validate(QUADRATIC, {}, QUADRATIC)).valid, true);
});

test('a function that the admission does not know to make a text is stopped by the check of the lines that the CAS has evaluated', async () => {
  // `f` is admitted as an unknown function; the tree is written as a call of ascii, as a function that is missing from the list of the admission would be
  const renamed = {...admission, admitEquiv: (text, options) => {
    const result = admission.admitEquiv(text, options);
    const walk = node => { if (node && node.kind === 'call' && node.value === 'f') node.value = 'ascii'; for (const child of node?.children || []) walk(child); };
    result.lines.forEach(line => walk(line.tree));
    return result;
  }};
  const other = equiv.create(expression => session.evaluate(expression), renamed, language);
  for (const line of ['x+f(65)=0', 'f(65)', '= f(92)+x', 'x=f(123)', 'f(123)=f(125)']) {
    const checked = await other.validate({answer: 'x^2-5*x+6=0\n' + line, teacher: QUADRATIC, options: {}});
    assert.equal(checked.valid, false, line);
    assert.equal(checked.lines[1].state, 'invalid', line);
    assert.match(checked.lines[1].message, /A text in quotes is a comment/, line);
    assert.equal((await other.grade({answer: 'x^2-5*x+6=0\n' + line + '\nx=2 or x=3', teacher: QUADRATIC, options: {}})).status, 'invalid', line);
  }
  // the comment of a cell that has comments is not such a line
  const commented = await other.validate({answer: 'x^2-5*x+6=0\n"a comment"', teacher: QUADRATIC, options: {comments: true}});
  assert.equal(commented.lines[1].state, 'comment');
});

test('the model answer graded against itself, as a build does: full marks, or the problems that stop it', async () => {
  assert.deepEqual(await run.selfCheck({teacher: MODEL, options: {}}), {ok: true, problems: []});
  assert.equal((await run.selfCheck({teacher: QUADRATIC, options: {minlines: 3, final: 'form'}})).ok, true);
  assert.equal((await run.selfCheck({teacher: '(x+1)^2\n= (x+1)*(x+1)\n= x^2+2*x+1', options: {}})).ok, true);
  assert.equal((await run.selfCheck({teacher: 'x^2=9\n"take the root"\nx=3 or x=-3', options: {}})).ok, true, 'a comment of the model answer is read');
  // STACK refuses a list in an argument: the systems of equations of the review
  const system = await run.selfCheck({teacher: '[x+y=3,x-y=1]\n[x=2,y=1]', options: {}});
  assert.equal(system.ok, false);
  assert.match(system.problems[0], /does not take the model answer as input/);
  assert.match(system.problems[0], /Lists are not allowed/);
  // STACK's ATEquiv does not take x^2=-1 to false (no real solution)
  const none = await run.selfCheck({teacher: 'x^2=-1\nfalse', options: {}});
  assert.equal(none.ok, false);
  assert.match(none.problems[0], /graded against itself does not have full marks: a step does not follow/);
  // a model answer that repeats a line has fewer lines than it asks the learner for
  const same = await run.selfCheck({teacher: 'x^2=9\nx^2=9', options: {}});
  assert.equal(same.ok, false);
  assert.match(same.problems[0], /fewer than minlines 2 lines count/);
  // a model answer that the admission refuses is no input: a problem that says why (a build reads it with the admission first, and says the line)
  const hostile = await run.selfCheck({teacher: 'x=1\n:lisp (quit)', options: {}});
  assert.equal(hostile.ok, false);
  assert.match(hostile.problems[0], /does not take the model answer as input.*\(line 2:/);
  // and an empty one is the author's fault, as for a check
  await assert.rejects(() => run.selfCheck({teacher: '  ', options: {}}), error => error.kind === 'author' && /is empty/.test(error.message));
  // an option that the learner cannot meet: floats are forbidden and the model answer has one
  assert.equal((await run.selfCheck({teacher: '2*x=1\nx=0.5', options: {forbidfloat: true}})).ok, false);
});
