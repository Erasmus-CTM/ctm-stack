// SPDX-License-Identifier: AGPL-3.0-or-later
// The check that a build makes of the model answers of equivalence reasoning cells (math-exercise's `::: {.equiv}`), in the Maxima runtime of this extension:
// STACK's own validation of each model answer (its lines, the kind of reasoning) and the model answer graded against itself, which must have full marks
// (equiv-engine.js `selfCheck`). A model answer that fails either could never be answered in full, so the build stops. One Maxima session for all the cells.
//
// Standard input: {"runtimeRoot": <the staged runtime-v3 package>, "bundle": <path of ctm-checkers-stack.js, the shared admission>, "cells": [{"name",
// "options": {the options of the cell}, "answer": [the lines of the model answer]}]}. Standard output: {"problems": [{"name", "message"}]}; a fault of the
// runtime itself is {"error": <message>} and a non-zero status.
import fs from 'node:fs';
import vm from 'node:vm';
import {createRequire} from 'node:module';
import {NodeMaximaSession} from './node-session.mjs';

const require = createRequire(import.meta.url);
globalThis.CTMMaximaQuestions = require('./question-engine.js');
require('./feedback.js');
const equiv = require('./equiv-engine.js');
const pin = require('./stack-pin.js');

let raw = '';
for await (const chunk of process.stdin) { raw += chunk; if (raw.length > 4 * 1024 * 1024) throw new Error('The request is longer than 4 MiB'); }
let session;
try {
  const request = JSON.parse(raw);
  if (typeof request.runtimeRoot !== 'string' || typeof request.bundle !== 'string' || !Array.isArray(request.cells)) throw new Error('Expected runtimeRoot, bundle and cells');
  const context = {};
  context.globalThis = context;
  context.self = context;
  vm.createContext(context);
  vm.runInContext(fs.readFileSync(request.bundle, 'utf8'), context, {filename: 'ctm-checkers-stack.js'});
  const admission = context.CTMCheckersStack && context.CTMCheckersStack.admission;
  if (!admission || typeof admission.admitEquiv !== 'function') throw new Error('The admission of ctm-checkers has no admitEquiv (an older ctm-checkers)');
  if (admission.stackCommit !== pin) throw new Error('The admission of ctm-checkers is for STACK ' + admission.stackCommit + ', this ctm-stack for ' + pin);
  const language = JSON.parse(fs.readFileSync(new URL('./equiv-language.json', import.meta.url), 'utf8'));
  session = new NodeMaximaSession(request.runtimeRoot);
  const run = equiv.create(expression => session.evaluate(expression), admission, language);
  const problems = [];
  for (const cell of request.cells) {
    if (!cell || typeof cell.name !== 'string' || !Array.isArray(cell.answer) || cell.answer.some(line => typeof line !== 'string')) throw new Error('Expected cells with a name and the lines of the model answer');
    try {
      const result = await run.selfCheck({teacher: cell.answer.join('\n'), options: cell.options});
      for (const message of result.problems) problems.push({name: cell.name, message});
    } catch (error) {
      if (error.kind !== 'author') throw error;
      problems.push({name: cell.name, message: error.message});
    }
  }
  process.stdout.write(JSON.stringify({problems}));
} catch (error) {
  process.stdout.write(JSON.stringify({error: String(error && error.message || error)}));
  process.exitCode = 1;
} finally {
  if (session) await session.stop().catch(() => {});
}
process.exit(process.exitCode || 0);
