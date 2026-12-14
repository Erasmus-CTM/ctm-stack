// SPDX-License-Identifier: AGPL-3.0-or-later
// native/learner-limits.json states the limits that a learner's page puts on one Maxima call (the build warns against it, the answer-test
// report lists against it, docs/native-authoring.qmd names it). It must equal the numbers that the two pages' code uses.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import test from 'node:test';

const read=name=>fs.readFileSync(new URL('../../_extensions/ctm-stack/'+name,import.meta.url),'utf8');
const limits=JSON.parse(read('native/learner-limits.json'));

test('the card limit is the timeout that the card backend gives a grade and a validation', () => {
  const calls=[...read('backends/maxima.js').matchAll(/rpc\(\{type:request\.type[^)]*\},(\d+)\)/g)].map(m=>Number(m[1]));
  assert.ok(calls.length>=1,'the card backend call was not found');
  for(const ms of calls)assert.equal(ms,limits.card.callSeconds*1000);
});

test('the equivalence input limits are the ones of its client', () => {
  const m=/CALL_MS=\{validate:(\d+),grade:(\d+)\}/.exec(read('native/equiv-client.js'));
  assert.ok(m,'CALL_MS was not found');
  assert.equal(Number(m[1]),limits.equivalenceInput.validateSeconds*1000);
  assert.equal(Number(m[2]),limits.equivalenceInput.gradeSeconds*1000);
});

test('the documentation states the three limits and the CI exception', () => {
  const docs=fs.readFileSync(new URL('../../docs/native-authoring.qmd',import.meta.url),'utf8');
  const section=docs.slice(docs.indexOf('{#learner-limits}'));
  assert.ok(section.length>0,'section learner-limits is missing');
  for(const text of [limits.card.callSeconds+' s',limits.equivalenceInput.validateSeconds+' s',limits.equivalenceInput.gradeSeconds+' s','CTM_ANSWERTEST_CALL_TIMEOUT_S','120 s'])
    assert.ok(section.includes(text),text);
});
