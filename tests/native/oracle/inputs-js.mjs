// The native side of test_php_parity_inputs.py: the admission that the browser bundle carries (insertstars modes) and the
// accuracy options of a numerical input of question-engine.js. Input on stdin: {kind, folder, cases}.
import fs from 'node:fs';
import vm from 'node:vm';
import {createRequire} from 'node:module';
const require = createRequire(import.meta.url);
const request = JSON.parse(fs.readFileSync(0, 'utf8'));
if (request.kind === 'admission') {
  const descriptor = JSON.parse(fs.readFileSync(request.folder + '/checkers.json', 'utf8'));
  const context = {};
  vm.runInNewContext(fs.readFileSync(request.folder + '/' + descriptor.parts.stack.script, 'utf8'), context, {timeout: 20000});
  const admission = context.CTMCheckersStack.admission;
  process.stdout.write(JSON.stringify(request.cases.map(c => {
    const r = admission.admitExpression(c.text, {insertstars: c.mode, questionVariables: c.keys || [], authorNames: c.authors || [], forbiddenWords: c.forbidden || [], allowedWords: c.allowed || [], extended: c.extended === true, units: (c.units === true || c.type === 'units') && c.nounits !== true, xMultiplication: c.xMultiplication ?? (c.type === 'numerical' || c.type === 'units')});
    return {status: r.status, canonical: r.canonical, feedback: r.feedback, notice: r.notice ?? ''};
  })));
} else if (request.kind === 'equiv') {
  // The lines of an equivalence reasoning response as the shared admission reads them (admitEquiv).
  const descriptor = JSON.parse(fs.readFileSync(request.folder + '/checkers.json', 'utf8'));
  const context = {};
  vm.runInNewContext(fs.readFileSync(request.folder + '/' + descriptor.parts.stack.script, 'utf8'), context, {timeout: 20000});
  const admission = context.CTMCheckersStack.admission;
  process.stdout.write(JSON.stringify(request.cases.map(c => {
    const r = admission.admitEquiv(c.text, {insertstars: c.mode ?? 0, comments: c.comments === true});
    return {status: r.status, feedback: r.feedback, lines: r.lines.map(l => ({kind: l.kind, status: l.status, canonical: l.canonical, feedback: l.feedback, raw: l.raw}))};
  })));
} else if (request.kind === 'callable') {
  // Which of the names can a learner call, as a call with one argument, in the native engine: the admission of the extended grammar and the
  // text that the engine writes for the answer (learnerSource) both take it.
  const engine = require('../../../_extensions/ctm-stack/native/question-engine.js');
  const context = {};
  const descriptor = JSON.parse(fs.readFileSync(request.folder + '/checkers.json', 'utf8'));
  vm.runInNewContext(fs.readFileSync(request.folder + '/' + descriptor.parts.stack.script, 'utf8'), context, {timeout: 20000});
  const admission = context.CTMCheckersStack.admission;
  process.stdout.write(JSON.stringify(request.cases.map(c => {
    const r = admission.admitExpression(c.name + '(1)', {insertstars: 0, extended: true});
    if (r.status !== 'admitted') return false;
    // a call of the function (an operator or the imaginary unit before a bracket is not one)
    if (r.tree.kind !== 'call' || (r.tree.value !== c.name && r.tree.value.toLowerCase() !== c.name.toLowerCase())) return false;
    try { engine.learnerSource(r.tree); return true; } catch (error) { return false; }
  })));
} else if (request.kind === 'strings') {
  // A student's text as the string of a text input (studentString) and as a string literal of an expression (learnerSource).
  const engine = require('../../../_extensions/ctm-stack/native/question-engine.js');
  const context = {};
  const descriptor = JSON.parse(fs.readFileSync(request.folder + '/checkers.json', 'utf8'));
  vm.runInNewContext(fs.readFileSync(request.folder + '/' + descriptor.parts.stack.script, 'utf8'), context, {timeout: 20000});
  const admission = context.CTMCheckersStack.admission;
  process.stdout.write(JSON.stringify(request.cases.map(c => {
    const r = admission.admitExpression(c.literal, {insertstars: 0, extended: true});
    return {text: engine.studentString(c.text), expression: r.status === 'admitted' ? engine.learnerSource(r.tree) : null, feedback: r.feedback};
  })));
} else {
  const engine = require('../../../_extensions/ctm-stack/native/question-engine.js');
  const context = {};
  const descriptor = JSON.parse(fs.readFileSync(request.folder + '/checkers.json', 'utf8'));
  vm.runInNewContext(fs.readFileSync(request.folder + '/' + descriptor.parts.stack.script, 'utf8'), context, {timeout: 20000});
  const admission = context.CTMCheckersStack.admission;
  process.stdout.write(JSON.stringify(request.cases.map(c => {
    const r = admission.admitExpression(c.text, {insertstars: 1});
    if (r.status !== 'admitted') return {admitted: false, feedback: r.feedback};
    const entry = {digits: engine.decimalDigits(r.tree), isInt: engine.integerAnswer(r.normalized)};
    return {admitted: true, digits: entry.digits, isInt: entry.isInt,
      errors: c.extra ? engine.numericalMessages(c.extra, entry, {float: c.flags?.floatnum, rational: c.flags?.rationalnum, real: c.flags?.realnum}, true) : null};
  })));
}
