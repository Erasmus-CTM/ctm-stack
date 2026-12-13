// SPDX-License-Identifier: AGPL-3.0-or-later
// The page side of the equivalence worker (equiv-client.js) with a worker that never answers: the limits of a check of lines and of a grade, and the code that
// a host reads to say that a line is too large to check. No runtime is needed.
import assert from 'node:assert/strict';
import test from 'node:test';
import {createRequire} from 'node:module';
const require = createRequire(import.meta.url);

class FakeWorker {
  static all = [];
  constructor(url) { this.url = String(url); this.sent = []; this.terminated = false; FakeWorker.all.push(this); }
  postMessage(message) { this.sent.push(message); }
  terminate() { this.terminated = true; }
  answer(id, result = {}) { this.onmessage({data: {id, ok: true, result}}); }
}
globalThis.Worker = FakeWorker;
require('../../_extensions/ctm-stack/native/equiv-client.js');
const hash = 'a'.repeat(64);
const flush = async () => { for (let i = 0; i < 5; i++) await Promise.resolve(); };

async function started(timers) {
  FakeWorker.all.length = 0;
  const client = globalThis.CTMEquivRuntime.create({base: 'http://localhost/native/', packageHash: hash, checker: {scriptURL: 'http://localhost/checkers.js'}});
  const first = client.validate({answer: 'x=1'});
  await flush();
  const worker = FakeWorker.all.at(-1);
  worker.answer(worker.sent[0].id);
  await flush();
  return {client, worker, first};
}

test('a check of the lines of an answer is given 30 seconds, and the error says that the line is too large (code equiv-call-timeout)', async t => {
  t.mock.timers.enable({apis: ['setTimeout']});
  const {worker, first} = await started();
  const settled = first.then(() => 'answered', error => error.code);
  t.mock.timers.tick(29000);
  await flush();
  assert.equal(worker.terminated, false, 'still running at 29 seconds');
  t.mock.timers.tick(2000);
  await flush();
  assert.equal(worker.terminated, true, 'the heap is replaced at 30 seconds');
  assert.equal(await settled, 'equiv-call-timeout');
});

test('a grade is given 60 seconds', async t => {
  t.mock.timers.enable({apis: ['setTimeout']});
  const {client, worker, first} = await started();
  worker.answer(worker.sent[1].id, {state: 'valid'});
  await first;
  const grading = client.grade({answer: 'x=1'});
  const settled = grading.then(() => 'answered', error => error.code);
  await flush();
  t.mock.timers.tick(31000);
  await flush();
  assert.equal(worker.terminated, false, 'a grade is still running at 31 seconds');
  t.mock.timers.tick(30000);
  await flush();
  assert.equal(worker.terminated, true);
  assert.equal(await settled, 'equiv-call-timeout');
});
