// SPDX-License-Identifier: AGPL-3.0-or-later
// The equivalence reasoning input of the native engine (equiv-engine.js), without a CAS: what the learner's lines become, what is refused before
// anything reaches Maxima, the programs that are built from the admitted lines (the learner's text is only ever inside one quoted string), and
// the decoding of a verdict. The shared admission is read from CTM_ADMISSION_ROOT (the folder with admission.js and admission-data.json of the
// installed ctm-checkers), or, for a developer, from CTM_CHECKERS_SOURCE; it does not skip.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import {createRequire} from 'node:module';
const require = createRequire(import.meta.url);
const native = '../../_extensions/ctm-stack/native/';
const questions = require(native + 'question-engine.js');
globalThis.CTMMaximaQuestions = questions;
const equiv = require(native + 'equiv-engine.js');
require(native + 'feedback.js');
const folder = process.env.CTM_ADMISSION_ROOT || (process.env.CTM_CHECKERS_SOURCE && path.join(process.env.CTM_CHECKERS_SOURCE, 'src/ctm_checkers/stack'));
assert.ok(folder && fs.existsSync(path.join(folder, 'admission.js')), 'needs CTM_ADMISSION_ROOT (or CTM_CHECKERS_SOURCE); it does not skip');
const admission = require(path.join(folder, 'admission.js'))(JSON.parse(fs.readFileSync(path.join(folder, 'admission-data.json'))));
const admit = (text, options = {}) => equiv.admit(admission, text, options);

test('the lines of an argument are written from the admitted trees', () => {
  const result = admit('x^2-1=0\n(x-1)*(x+1)=0\nx=1 or x=-1');
  assert.equal(result.status, 'admitted');
  assert.equal(result.source, '[(x^2-1=0),((x-1)*(x+1)=0),((x=1) nounor (x=(-1)))]');
  assert.equal(result.raw, 'x^2-1=0\n(x-1)*(x+1)=0\nx=1 or x=-1');
});

test('base ten logarithms keep the typed lines and the permission to call lg', () => {
  const text='log_10(x)\n= log10(x)';
  const result=admit(text);
  assert.equal(result.raw,text);
  assert.equal(result.source,'[lg(x,10),stackeq(lg(x,10))]');
  assert.equal(admit(text,{forbiddenWords:['lg']}).status,'invalid');
});

test('blank lines are dropped, an empty answer is blank', () => {
  assert.equal(admit('').status, 'blank');
  assert.equal(admit('  \n \n').status, 'blank');
  assert.equal(admit('\n x=1 \n\n x=2 ').source, '[(x=1),(x=2)]');
});

test('a line that starts with = leaves the left side out, let gives a value, a comment is a string', () => {
  const result = admit('x^2-1\n= (x-1)*(x+1)\nlet a=2\n"factorise"', {comments: true});
  assert.equal(result.status, 'admitted');
  assert.equal(result.source, '[x^2-1,stackeq((x-1)*(x+1)),stacklet(a,2),"factorise"]');
  assert.deepEqual(result.lines.map(line => line.kind), ['expression', 'prefixEquals', 'let', 'comment']);
});

test('plus or minus is written as the operator of the library, on these lines only', () => {
  assert.equal(admit('x=+-2').source, '[(x=(#pm# 2))]');
  assert.equal(admit('x=1+-2*y').source, '[(x=(1 #pm# (2*y)))]');
  assert.equal(admit('+-x+1').source, '[(#pm# x)+1]');
});

test('comments need the option and a plain text', () => {
  assert.match(admit('x=1\n"a comment"').lines[1].feedback, /comments/i);
  assert.equal(admit('x=1\n"a comment"', {comments: true}).status, 'admitted');
  assert.equal(admit('x=1\n"ä å é: (see 1+2)"', {comments: true}).status, 'admitted');
  for (const text of ['"a\\b"', '"{x}"', '"$x$"', '"50%"', '"a_b"', '"#"', '"a^b"', '"~"', '"<b>"', '"&"', '"a"b"', '"' + 'a'.repeat(201) + '"'])
    assert.equal(admit('x=1\n' + text, {comments: true}).status, 'invalid', text);
});

test('hostile lines are refused and give no source', () => {
  const hostile = [':lisp (quit)', '?a', 'x=?', 'a:3', 'x=1;', 'x=y\\z', 'x=`1`', 'x=@', '$x', '(' .repeat(400) + 'x' + ')'.repeat(400),
    'x=' + '1+'.repeat(20000) + '1', 'x=1\n:lisp (quit)', 'ev(x,simp)=1', 'x=1\u0000', 'x=1\u000b', 'x"=1'];
  for (const text of hostile) {
    const result = admit(text, {comments: true});
    assert.notEqual(result.status, 'admitted', JSON.stringify(text.slice(0, 40)));
    assert.equal(result.source, undefined);
  }
  assert.equal(admit('x=1\n'.repeat(201)).status, 'invalid');
  assert.equal(admit('x'.repeat(32769)).status, 'invalid');
});

test('a float is refused when the input forbids them, on its line', () => {
  const result = admit('x=1\nx=2.5', {forbidfloat: true});
  assert.equal(result.status, 'invalid');
  assert.equal(result.lines[1].feedback, 'Floats are not allowed');
  assert.equal(result.lines[0].status, 'admitted');
  assert.equal(admit('x=2.5').status, 'admitted');
});

// A program is text: the learner's source may only be inside the one string that eval_string reads, and the quote of that string is escaped.
function strings(program) {
  const found = []; let at = 0, outside = '';
  while (at < program.length) {
    if (program[at] === '"') {
      let end = at + 1;
      while (end < program.length && program[end] !== '"') end += program[end] === '\\' ? 2 : 1;
      found.push(program.slice(at + 1, end)); at = end + 1;
    } else outside += program[at++];
  }
  return {found, outside};
}

test('the learner\'s text is inside one quoted string of the program, whatever it holds', () => {
  const hostile = '1"); :lisp (quit); ("\\';
  const admitted = {source: '[' + hostile + ']', lines: []};
  for (const program of [equiv.validationProgram(admitted, {teacher: '[]'}), equiv.gradeProgram(admitted, {teacher: '[]'})]) {
    const {found, outside} = strings(program);
    assert.equal(found.filter(text => text.includes('quit')).length, 1, 'once');
    assert.ok(!outside.includes('quit'), 'never outside a string');
    assert.ok(found.find(text => text.includes('quit')).includes('\\"'), 'the quote is escaped');
    assert.ok(!/ctm_(?:s|e):[^,]*\bquit\b/.test(outside));
  }
});

test('the options of the input become assignments of the session, and only boolean ones', () => {
  const admitted = {source: '[(x=1)]', lines: []};
  const on = equiv.validationProgram(admitted, {assumepos: true, assumereal: true, calculus: true, teacher: '[]'});
  assert.match(on, /assume_pos:true,assume_real:true,stack_calculus:true/);
  const off = equiv.validationProgram(admitted, {assumepos: 'yes; :lisp', assumereal: 0, calculus: undefined, teacher: '[]'});
  assert.match(off, /assume_pos:true,assume_real:false,stack_calculus:false/, 'any value is a boolean, never text of the program');
  assert.ok(!off.includes(':lisp'));
  const grade = equiv.gradeProgram(admitted, {assumepos: true, firstline: true, teacher: '[x=1]'});
  assert.match(grade, /ATEquivFirst\(ctm_s,ctm_t,\[assumepos\]\)/);
  assert.match(equiv.gradeProgram(admitted, {calculus: true, assumereal: true, teacher: '[x=1]'}), /ATEquiv\(ctm_s,ctm_t,\[assumereal,calculus\]\)/);
  assert.match(equiv.gradeProgram(admitted, {teacher: '[x=1]'}), /ATEquiv\(ctm_s,ctm_t,\[\]\)/);
  // the check of the last line: by form unless the cell says otherwise (an equivalent last line is what every argument's first line is)
  const none = equiv.gradeProgram(admitted, {final: false, teacher: '[x=1]'}), byForm = equiv.gradeProgram(admitted, {teacher: '[x=1]'}), byEquiv = equiv.gradeProgram(admitted, {final: 'equiv', teacher: '[x=1]'});
  assert.ok(!none.includes('stack_eval_equiv_arg') && !none.includes('ATEqualComAss'));
  assert.ok(byForm.includes('ATEqualComAss(') && !byForm.includes('stack_eval_equiv_arg'));
  assert.ok(byEquiv.includes('stack_eval_equiv_arg') && !byEquiv.includes('ATEqualComAss'));
  assert.ok(equiv.gradeProgram(admitted, {final: 'form', teacher: '[x=1]'}).includes('ATEqualComAss('));
  assert.ok(equiv.gradeProgram(admitted, {final: 'x;:lisp', teacher: '[x=1]'}).includes('ATEqualComAss('), 'a value that is not known is the strict one');
  assert.ok(!equiv.gradeProgram(admitted, {final: 'x;:lisp', teacher: '[x=1]'}).includes(':lisp'));
  // the number of variables to check is a whole number
  assert.match(equiv.validationProgram(admitted, {checkvars: 2, teacher: '[]'}), /,ctm_t,2,/);
  assert.match(equiv.validationProgram(admitted, {checkvars: '1;:lisp', teacher: '[]'}), /,ctm_t,0,/);
});

test('the answer is checked with simp:false, after the teacher is evaluated, with the options of the input local to the check', () => {
  const program = equiv.validationProgram({source: '[(x=1)]', lines: []}, {assumepos: true, teacher: 'block([simp:true],[x=1])'});
  assert.ok(program.indexOf('ctm_t:block([simp:true]') < program.indexOf('assume_pos:true'), 'the teacher first');
  assert.ok(program.indexOf('assume_pos:true') < program.indexOf('simp:false'));
  assert.ok(program.startsWith('block([') && program.includes('assume_pos,assume_real,stack_calculus'), 'the three are locals of the block');
});

const language = {schema: 1, stackRevision: require(native + 'stack-pin.js'), language: 'en', messages: {}, latexReplacements: {'!OR!': 'or', '!AND!': 'and'}};
const admitted = admit('x^2-1=0\nx=1 or x=-1');
const verdict = (extra = {}) => ({ok: true, lines: [['', 'x^2-1=0'], ['', 'x=1\\,{\\text{ !OR! }}\\, x=-1']], whole: '', rows: [[' ', 'x^2-1=0', ' '], ['\\color{green}{\\Leftrightarrow}', 'x=1\\,{\\text{ !OR! }}\\, x=-1', ' ']],
  display: '\\begin{array}{lll} &x^2-1=0& \\cr \\end{array}', argument: 'true', reasoning: 'true', firstline: 'unknown', note: '', ...extra});
const tidy = (text, compiled) => Object.entries(compiled.language.latexReplacements).reduce((out, [key, value]) => out.split(key).join(value), text);
const decode = (value, options = {}) => equiv.decode(admitted, value, {options, language: undefined, tidy, compiled: {language}});

test('a valid argument is decoded into the lines of the widget', () => {
  const result = decode(verdict());
  assert.equal(result.valid, true);
  assert.deepEqual(result.lines.map(line => line.state), ['valid', 'valid']);
  assert.equal(result.lines[1].symbol, '\\color{green}{\\Leftrightarrow}');
  assert.equal(result.lines[1].tex, 'x=1\\,{\\text{ or }}\\, x=-1');
  assert.equal(result.lines[0].symbol, undefined, 'the first line has no sign');
  assert.equal(result.lines[0].domain, undefined);
  assert.equal(result.argument, true);
});

test('a step that is not an equivalence is shown and still valid input; mixing both kinds of reasoning is not valid', () => {
  assert.equal(decode(verdict({argument: 'false'})).valid, true);
  const mixed = decode(verdict({reasoning: 'false'}));
  assert.equal(mixed.valid, false);
  assert.equal(mixed.mixed, true);
  assert.match(mixed.messages[0], /You appear to mix both/);
});

test('the first line is checked only when the input asks for it', () => {
  assert.equal(decode(verdict({firstline: 'false'})).valid, true);
  const wrong = decode(verdict({firstline: 'false'}), {firstline: true});
  assert.equal(wrong.valid, false);
  assert.equal(wrong.lines[0].state, 'invalid');
  assert.match(wrong.lines[0].message, /wrong first line/);
  assert.equal(decode(verdict({firstline: 'true'}), {firstline: true}).valid, true);
});

test('a message of a line makes the answer not valid; the messages of the protocol are read in English', () => {
  const text = "stack_trans('Equiv_Illegal_set');!NEWLINE!";
  const real = require(native + 'compiler-data.json');
  const withMessages = {schema: 1, stackRevision: language.stackRevision, language: 'en', messages: real.messages, latexReplacements: {}};
  const result = equiv.decode(admitted, verdict({ok: false, lines: [['', 'x^2-1=0'], [text, 'x']], rows: []}), {options: {}, language: withMessages, tidy, compiled: {language}});
  assert.equal(result.valid, false);
  assert.equal(result.lines[1].state, 'invalid');
  assert.ok(result.lines[1].message.length > 5 && !result.lines[1].message.includes('stack_trans'));
});

test('the signs and the domain are hidden when the input says so', () => {
  const result = decode(verdict({rows: [['x^2-1=0', ' '], ['x=1\\,{\\text{ !OR! }}\\, x=-1', ' ']]}), {hideequiv: true, hidedomain: true});
  assert.equal(result.lines[1].symbol, undefined);
  assert.equal(result.lines[1].tex, 'x=1\\,{\\text{ or }}\\, x=-1');
});

test('TeX that leaves the vocabulary of the card is not shown, whatever the CAS wrote', () => {
  const hostile = ['\\input{/etc/passwd}', '\\href{javascript:alert(1)}{x}', '\\unicode{x}', '\\def\\a{b}', '\\write18{x}', 'a $ b', '\\(x\\)', '\\[x\\]', '\\csname x\\endcsname', 'x\u0000'];
  for (const text of hostile) {
    assert.equal(equiv.safeTeX(text), false, text);
    const result = decode(verdict({lines: [['', text], ['', 'x']], rows: [], display: text}));
    assert.equal(result.lines[0].tex, '', text);
    assert.equal(result.display, '', text);
  }
  assert.equal(equiv.safeTeX('\\begin{array}{lll} &x& \\cr \\color{green}{\\Leftrightarrow}&y& \\cr \\end{array}'), true);
  assert.equal(equiv.safeTeX('\\begin{align}x\\end{align}'), false);
});

test('the argument that the answer tests show is display math, and only that', () => {
  const arrays = '\\[\\begin{array}{lll} &x^2-1=0& \\cr \\color{red}{\\Leftarrow}&x=1\\,{\\text{ !OR! }}\\, y& \\cr \\end{array}\\]';
  const shown = equiv.argumentFeedback(arrays, tidy, {language});
  assert.ok(shown.html.startsWith('<span class="stack-native-feedback stack-equiv-argument">\\['));
  assert.ok(shown.html.includes('&amp;x^2-1=0&amp;') && shown.html.includes('or') && !shown.html.includes('!OR!'));
  assert.ok(!/<[a-z]/.test(shown.html.replace(/^<span[^>]*>/, '')), 'no markup inside');
  for (const text of ['x=1', "stack_trans('ATEquiv');!NEWLINE!", '\\[\\input{a}\\]', '\\[\\begin{array}{l}\\input{a}\\end{array}\\]', '\\[\\begin{array}{l}x\\end{array}\\]<script>', '\\[\\begin{array}{l}$x$\\end{array}\\]'])
    assert.equal(equiv.argumentFeedback(text, tidy, {language}), null, text);
  assert.equal(equiv.argumentFeedback('\\[\\begin{array}{l}' + 'x'.repeat(50000) + '\\end{array}\\]', tidy, {language}), null);
});

test('test inputs of an equivalence reasoning input are written as the learner writes them', () => {
  const input = {name: 'ans1', type: 'equiv'};
  assert.equal(questions.inputText(input, '[x^2-1=0,stackeq((x-1)*(x+1)),stacklet(a,2),"a comment",x=1 nounor x=-1]'),
    'x^2-1=0\n= (x-1)*(x+1)\nlet a=2\n"a comment"\nx=1 or x=-1');
  assert.equal(questions.inputText(input, 'EMPTYANSWER'), '');
});

test('the name of the imaginary unit in the lines of an argument follows the question option complexno, in the answer and in a test input', () => {
  const lines = 'i^2=-1\nj^2=-1\n= j*i\nlet k=j';
  // under i (the default, also when the option is left out) the name i is the unit and j is a plain name; under j the other way round; under symi and symj neither is
  assert.equal(admit(lines).source, '[(%i^2=(-1)),(j^2=(-1)),stackeq(j*%i),stacklet(k,j)]');
  assert.equal(admit(lines, {complexno: 'i'}).source, admit(lines).source);
  assert.equal(admit(lines, {complexno: 'j'}).source, '[(i^2=(-1)),(%i^2=(-1)),stackeq(%i*i),stacklet(k,%i)]');
  assert.equal(admit(lines, {complexno: 'symi'}).source, '[(i^2=(-1)),(j^2=(-1)),stackeq(j*i),stacklet(k,j)]');
  assert.equal(admit(lines, {complexno: 'symj'}).source, admit(lines, {complexno: 'symi'}).source);
  assert.throws(() => admit(lines, {complexno: 'k'}), /Unsupported question option complexno/);
  // the model answer of the question, as the learner types it
  const input = {name: 'ans1', type: 'equiv'}, model = '[%i^2=(-1),stackeq(%i*2),stacklet(k,%i),x=%i nounor x=2]';
  assert.equal(questions.inputText(input, model), 'i^2=(-1)\n= i*2\nlet k=i\nx=i or x=2');
  assert.equal(questions.inputText(input, model, 'j'), 'j^2=(-1)\n= j*2\nlet k=j\nx=j or x=2');
  assert.equal(questions.inputText(input, model, 'symi'), '%i^2=(-1)\n= %i*2\nlet k=%i\nx=%i or x=2');
});

test('the engine hands the question option complexno to the lines of an equivalence reasoning input', () => {
  const STACK = require(native + 'stack-pin.js'), hash = 'a'.repeat(64);
  const variant = {schema: 1, questionHash: hash, seed: 1, env: {}};
  const engine = new questions.Engine(async () => '', admission);
  for (const [option, source] of [['i', '[(%i^2=(-1)),(j^2=(-1))]'], ['j', '[(i^2=(-1)),(%i^2=(-1))]'], ['symi', '[(i^2=(-1)),(j^2=(-1))]']]) {
    const question = {name: 'q', inputs: [{name: 'ans1', type: 'equiv', insertstars: 0}], options: {complexno: option},
      native: {schema: 1, stackRevision: STACK, questionHash: hash, feedbackNames: [], compiled: {}}};
    const {admitted} = engine.admit(question, variant, {ans1: 'i^2=-1\nj^2=-1'});
    assert.equal(admitted.ans1.source, source, option);
  }
});

test('a tab inside a line is refused (an accepted difference from STACK, which reads it as white space: docs/equiv-input.md)', () => {
  for (const text of ['x\t+1', '=\t3x', 'x\t+\t1']) for (const insertstars of [0, 5]) {
    const result = admit(text, {insertstars});
    assert.equal(result.status, 'invalid', JSON.stringify([text, insertstars]));
    assert.match(result.feedback, /may not contain the following characters/);
  }
  assert.equal(admit('x +1', {insertstars: 5}).status, 'admitted');
});

test('the feedback module of the pin exports the vocabulary check that the verdicts go through', () => {
  assert.equal(typeof globalThis.NativeFeedback.safeMath, 'function');
  assert.equal(globalThis.NativeFeedback.safeMath('\\cr'), true, 'the row break of STACK\'s argument display');
  assert.equal(globalThis.NativeFeedback.safeMath('\\input{x}'), false);
});

test('TeX with a lone backslash or braces that do not match is not a formula (ascii(92) is a backslash, ascii(123) a brace)', () => {
  const safe = globalThis.NativeFeedback.safeMath;
  for (const text of ['\\', 'x=\\', 'a\\', '{', '}', 'x{', 'x}', '}{', '{{x}', 'x\\\\\\']) assert.equal(safe(text), false, JSON.stringify(text));
  for (const text of ['\\{x\\}', '\\frac{1}{2}', '{{x}}', 'x\\\\y', '\\left\\{ x \\right\\}', 'x\\ y', '\\begin{array}{lll} &x& \\cr \\end{array}', '']) assert.equal(safe(text), true, JSON.stringify(text));
  // it is what the verdicts go through: a line that the CAS gave as such TeX has no TeX
  for (const text of ['x=\\', 'a{b', '}']) {
    assert.equal(equiv.safeTeX(text), false, text);
    const result = decode(verdict({lines: [['', text], ['', 'x']], rows: [], display: text}));
    assert.equal(result.lines[0].tex, '', text);
    assert.equal(result.display, '', text);
  }
  // and the catalogue of the pin has no text that it would refuse (the messages are TeX only in their formulas)
  const real = require(native + 'compiler-data.json');
  for (const [key, message] of Object.entries(real.messages)) assert.equal(safe(String(message).replace(/\{\$a->m[0-7]\}/g, 'X')), true, key);
});

test('a comment is a quoted string of the program whatever it holds (a quote or a backslash cannot end it), even if an admission let one through', () => {
  // The shared admission refuses a quote or a backslash in a comment; the engine does not rely on that: it writes the comment as a string literal itself.
  const hostile = 'a"); system("id"); ("b\\c';
  const fake = {admitEquiv: () => ({status: 'admitted', lines: [{index: 0, raw: '"' + hostile + '"', kind: 'comment', status: 'admitted', canonical: '"x"'}]})};
  const result = equiv.admit(fake, 'ignored', {comments: true});
  assert.equal(result.status, 'admitted');
  assert.equal(result.source, '[' + questions.studentString(hostile) + ']');
  // the whole text is one string: no quote of it is left open or unescaped, and no backslash escapes the closing quote
  const body = result.source.slice(2, -2);
  assert.ok(!/(^|[^\\])(\\\\)*"/.test(body), body);
  assert.match(equiv.validationProgram(result, {}), /eval_string\("\[\\"/);
});

test('the value of a test input with a plus/minus is written as a learner writes it, and the admission reads it', () => {
  const input = {name: 'ans1', type: 'equiv'};
  const text = questions.inputText(input, '[(x-a)^2 = 4,x-a = "#pm#"(2),x = a #pm# 2,y = "#pm#"(sqrt(2)+3),x-3 = +(-5),z = +(-(a+1)),x = a+2 nounor x = a-2,w = b+(-5)]');
  assert.equal(text, '(x-a)^2 = 4\nx-a = +-(2)\nx = a +- 2\ny = +-(sqrt(2)+3)\nx-3 = +-5\nz = +-(a+1)\nx = a+2 or x = a-2\nw = b+(-5)');
  for (const line of text.split('\n')) assert.equal(admit(line).status, 'admitted', line);
});

// ---- faults, messages and options of the check (stub of the CAS: the verdicts are written here)
const stubVerdict = {ok: true, lines: [['', 'x=1'], ['', 'x=1']], whole: '', rows: [[' ', 'x=1', ' '], ['\\color{green}{\\Leftrightarrow}', 'x=1', ' ']], display: '', argument: 'true', reasoning: 'true', firstline: 'true', note: ''};
// (the program of the lines that count, formProgram, is the one with the variable ctm_form: the stub says that every line counts and the argument does not start at its result)
const stubbed = reply => equiv.create(async program => /stack_validate_typeless/.test(program) ? stubVerdict : /ctm_form:/.test(program) ? {distinct: 99, start: 'false'} : reply(program), admission, {schema: 1, language: 'en', messages: {}, latexReplacements: {'!LEFTSQ!': '\\left[', '!RIGHTR!': '\\right)', '!OR!': 'or'}});

test('a fault of the answer test on an admitted answer is no mark and a message, never a fault of the worker', async () => {
  const run = stubbed(() => ({internal: true}));
  const graded = await run.grade({answer: 'x=1\nx=1', teacher: 'x=1\nx=1', options: {}});
  assert.deepEqual([graded.status, graded.passed, graded.score, graded.ungraded], ['graded', false, 0, true]);
  assert.match(graded.message, /could not be graded/);
  assert.ok(graded.input.valid, 'the lines themselves are valid input');
  // a fault of the validation program is still the engine's
  const broken = equiv.create(async () => ({internal: true}), admission, {messages: {}, latexReplacements: {}});
  await assert.rejects(() => broken.validate({answer: 'x=1\nx=1', teacher: 'x=1\nx=1', options: {}}), error => error.code === 'equiv-internal');
});

test('a fault of the count of the lines that count is no mark and a message too, and the lines that repeat are a reason of their own', async () => {
  const language = {schema: 1, language: 'en', messages: {}, latexReplacements: {}};
  const faulty = equiv.create(async program => /stack_validate_typeless/.test(program) ? stubVerdict : /ctm_form:/.test(program) ? {internal: true} : {valid: true, result: 'true', final: 'true'}, admission, language);
  const graded = await faulty.grade({answer: 'x=1\nx=1', teacher: 'x=1\nx=1', options: {}});
  assert.deepEqual([graded.status, graded.passed, graded.score, graded.ungraded], ['graded', false, 0, true]);
  // the lines are counted for every cell that asks for a line (minlines 1 too): a fault of the count is not read as "the lines are as many as asked"
  const one = await faulty.grade({answer: 'x=1', teacher: 'x=1\nx=1', options: {minlines: 1}});
  assert.deepEqual([one.status, one.passed, one.ungraded], ['graded', false, true]);
  const reasons = [];
  for (const [form, answer, options] of [[{distinct: 1, start: 'false'}, 'x=1\nx=1', {}], [{distinct: 2, start: 'true'}, 'x=1\nx=1', {firstline: false}], [{distinct: 2, start: 'true'}, 'x=1\nx=1', {firstline: true}], [{distinct: 2, start: 'true'}, 'x=1\nx=1', {firstline: false, minlines: 1}]]) {
    const run = equiv.create(async program => /stack_validate_typeless/.test(program) ? stubVerdict : /ctm_form:/.test(program) ? form : {valid: true, result: 'true', final: 'true'}, admission, language);
    const result = await run.grade({answer, teacher: 'x=1\nx=1', options});
    reasons.push(result.short ? result.reason : result.passed ? 'full' : 'no');
  }
  assert.deepEqual(reasons, ['repeat', 'start', 'full', 'full']);
});

test('the markers of the TeX of STACK are replaced in the verdicts of a page without a question (the same table as the card)', async () => {
  const marked = {...stubVerdict, rows: [[' ', 'x=1', '{\\color{blue}{!LEFTSQ!0,!RIGHTR!}}'], ['\\color{green}{\\Leftrightarrow}', 'x=1 !OR! x=2', ' ']], display: ''};
  const run = equiv.create(async () => marked, admission, {messages: {}, latexReplacements: {'!LEFTSQ!': '\\left[', '!RIGHTR!': '\\right)', '!OR!': 'or'}});
  const verdict = await run.validate({answer: 'x=1\nx=1', teacher: 'x=1\nx=1', options: {}});
  assert.equal(verdict.lines[0].domain, '{\\color{blue}{\\left[0,\\right)}}');
  assert.equal(verdict.lines[1].tex, 'x=1 or x=2');
  assert.ok(!JSON.stringify(verdict).includes('!LEFT'), 'no marker is left');
});

test('the language file of the page and the compiler of the card make the same replacements', () => {
  return import('../../_extensions/ctm-stack/native/author-compiler.mjs').then(module => {
    const file = JSON.parse(fs.readFileSync(new URL(native + 'equiv-language.json', import.meta.url), 'utf8'));
    const compiled = module.compileIR({variables: 'x:1;', inputs: [], prts: [], qtests: [], questiontext: 'a', generalfeedback: '', specificfeedback: '', questionnote: ''});
    assert.deepEqual(file.latexReplacements, compiled.language.latexReplacements);
  });
});

test('an answer with fewer lines than the model answer, and one that starts elsewhere, are not full marks unless the cell turns that off', async () => {
  const seen = [];
  const run = stubbed(program => { seen.push(program); return {valid: true, result: 'true', note: '', feedback: '', final: 'true'}; });
  const model = 'x^2=4\nx=2 or x=-2';
  const short = await run.grade({answer: 'x^2=4', teacher: model, options: {}});
  assert.deepEqual([short.status, short.passed, short.score, short.short], ['graded', false, 0, true]);
  assert.ok(!seen.some(program => /ATEquiv/.test(program)), 'a short answer is not graded by the test');
  assert.equal((await run.grade({answer: 'x^2=4', teacher: model, options: {minlines: 0}})).passed, true, 'the cell may turn the minimum off');
  assert.equal((await run.grade({answer: 'x^2=4\nx=2 or x=-2', teacher: model, options: {}})).passed, true);
  assert.equal((await run.grade({answer: '"a comment"\nx^2=4', teacher: model, options: {comments: true}})).short, true, 'a comment is no line of the argument');
  assert.equal((await run.grade({answer: 'x=2', teacher: 'x=2', options: {}})).passed, true, 'a model answer of one line asks for one');
  assert.equal((await run.grade({answer: 'x^2=4', teacher: model, options: {minlines: 3}})).minlines, 3);
  // the first line: on by default for a model answer of two lines or more, off when the cell says so
  assert.ok(seen.some(program => /ATEquivFirst/.test(program)));
  seen.length = 0;
  await run.grade({answer: 'x^2=4\nx=2 or x=-2', teacher: model, options: {firstline: false}});
  assert.ok(seen.some(program => /ATEquiv\(/.test(program)) && !seen.some(program => /ATEquivFirst/.test(program)));
});

test('a refusal that echoes TeX of the learner is shown as plain text', () => {
  const refusedTeX = admit('x+\\(y\\)');
  const verdict = equiv.refused(refusedTeX);
  assert.equal(refusedTeX.status, 'invalid');
  assert.equal(verdict.lines[0].plain, true);
  assert.equal(verdict.plainMessages, true);
  const ordinary = equiv.refused(admit('x+'));
  assert.equal(ordinary.lines[0].plain, undefined);
  assert.equal(ordinary.plainMessages, false);
});

test('minlines is a whole number from 0 to 20, and anything else leaves the default of the model answer', () => {
  for (const given of [-1, 21, 99, 2.5, '2', null, undefined, true]) assert.equal(equiv.optionsOf({minlines: given}).minlines, null, String(given));
  for (const given of [0, 1, 2, 20]) assert.equal(equiv.optionsOf({minlines: given}).minlines, given);
  assert.equal(equiv.optionsOf({firstline: false}).firstlineGiven, true);
  assert.equal(equiv.optionsOf({firstline: 'false'}).firstlineGiven, false);
});
