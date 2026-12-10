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
    const r = admission.admitExpression(c.text, {insertstars: c.mode, questionVariables: c.keys || [], authorNames: c.authors || [], forbiddenWords: c.forbidden || [], allowedWords: c.allowed || [], extended: c.extended === true});
    return {status: r.status, canonical: r.canonical, feedback: r.feedback};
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
