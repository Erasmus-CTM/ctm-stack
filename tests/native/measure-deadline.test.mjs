// SPDX-License-Identifier: AGPL-3.0-or-later
// The measurement driver (scripts/measure/dyn.mjs) after a question hits its deadline: the busy shared session is stopped and
// the next question runs on a new one, instead of failing with "Concurrent trusted Maxima calls are not supported".
import assert from 'node:assert/strict';
import {EventEmitter} from 'node:events';
import test from 'node:test';
import {NodeMaximaSession} from '../../_extensions/ctm-stack/native/node-session.mjs';
import {DeadlineSessions, DeadlineError} from '../../scripts/measure/deadline.mjs';

class FakeWorker extends EventEmitter {
  static instances = [];
  constructor() { super(); FakeWorker.instances.push(this); queueMicrotask(() => this.emit('message', {type: 'ready'})); }
  postMessage(value) { this.last = value; if (value.type === 'evaluate' && value.expression === 'quick') queueMicrotask(() => this.emit('message', {id: value.id, ok: true, result: 'done'})); }
  async terminate() { this.terminated = true; this.emit('exit', 1); }
}
const make = () => new NodeMaximaSession('/unused', {WorkerClass: FakeWorker, loadTimeout: 1000, callTimeout: 5000});

test('without the replacement a question after a deadline meets the busy session', async () => {
  const session = make();
  session.evaluate('slow').catch(() => {});
  await new Promise(resolve => setTimeout(resolve, 10));
  await assert.rejects(session.evaluate('quick'), /Concurrent trusted Maxima calls/);
  await session.stop();
});

test('after a deadline the session is stopped and the next question runs on a new one', async () => {
  FakeWorker.instances.length = 0;
  const sessions = new DeadlineSessions(make);
  const first = sessions.session;
  let late;
  await assert.rejects(sessions.run(session => { late = session; return session.evaluate('slow'); }, 30), error => error instanceof DeadlineError && /driver deadline 30 ms/.test(error.message));
  assert.notEqual(sessions.session, first);
  assert.equal(FakeWorker.instances[0].terminated, true, 'the busy worker is terminated');
  assert.equal(sessions.restarts, 1);
  // the next question works: no "Concurrent trusted Maxima calls"
  assert.equal(await sessions.run(session => session.evaluate('quick'), 1000), 'done');
  // the work of the first question, still running, cannot start a worker of its own
  const count = FakeWorker.instances.length;
  await assert.rejects(late.evaluate('quick'), /abandoned/);
  assert.equal(FakeWorker.instances.length, count);
  await sessions.session.stop();
});

test('an ordinary failure keeps the session', async () => {
  const sessions = new DeadlineSessions(make);
  const first = sessions.session;
  await assert.rejects(sessions.run(async () => { throw new Error('a question fault'); }, 1000), /a question fault/);
  assert.equal(sessions.session, first);
  assert.equal(sessions.restarts, 0);
  await first.stop();
});
