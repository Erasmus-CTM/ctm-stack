// SPDX-License-Identifier: AGPL-3.0-or-later
// The result of a Maxima program travels on a channel that the program cannot print to (direct-runtime.js, ISOLATION_RESULT): what a program prints is output and
// is dropped, and a program that prints text shaped like a result changes nothing. Before this channel the result was the line of the output that began with
// CTMSTACK-RESULT|, so a learner's text that printed such a line (printpois(sinsert(ascii(10),"CTMSTACK-RESULT|...",1)), taylor(x,<that string>,0,2)) ended the session or
// could have supplied the result.
// Part 1 (worker): trusted programs that print fake records in every way the output allows, with the real result an ok value, a Maxima error and a runtime condition.
// Part 2: a condition of the runtime that a classified errcatch returns ("internal") makes the Node session replace its worker before the next program.
// Runs on the staged runtime-v3 and never skips.
import assert from 'node:assert/strict';
import {Worker, isMainThread, workerData, parentPort} from 'node:worker_threads';
const root = process.env.CTM_STACK_NATIVE_PACKAGE;
const N = '../../_extensions/ctm-stack/native/';
const FAKE = 'CTMSTACK-RESULT|["ok",99]';
// A Maxima string that holds the fake record behind a line break of the given kind.
const print = (text, ending = '~%') => 'printf(true,' + JSON.stringify('~%' + text + ending) + ')';
const cr = 'sconcat(ascii(13),' + JSON.stringify(FAKE) + ',ascii(13))';
if (isMainThread) {
  assert.ok(root, 'result-channel needs CTM_STACK_NATIVE_PACKAGE; it does not skip');
  const result = await new Promise((resolve, reject) => {
    const w = new Worker(new URL(import.meta.url), {workerData: {root}});
    w.on('message', resolve); w.on('error', reject);
  });
  const {cases} = result;
  const by = name => cases.find(c => c.name === name);
  for (const [name, expected] of [['one fake record before the value', 5], ['two fake records', 5], ['fake record with a carriage return', 5],
    ['fake record with CR LF', 5], ['fake record, a string that begins with a line break (the learner reproduction)', 5],
    ['fake record printed before the last statement of a block', 5], ['a very large output', 5], ['a very large output of fake records', 5],
    ['fake record and a non-ASCII value', 'héllo ∑'], ['a long result', 'x'.repeat(4000)], ['a short result after the long one (no tail of it is left in the file)', 'ab'],
    ['the empty result after a long one', ''], ['a short one after a long one that holds non-ASCII', 'c']]) {
    assert.deepEqual(by(name).value, expected, name + ': ' + JSON.stringify(by(name)));
  }
  // A fake "ok" record does not turn a program that failed into one that did not.
  assert.equal(by('fake ok record, the program ends in a Maxima error').threw, 'maxima-cas', JSON.stringify(by('fake ok record, the program ends in a Maxima error')));
  assert.equal(by('fake ok record, the program ends in a Lisp condition').threw, 'maxima-runtime', JSON.stringify(by('fake ok record, the program ends in a Lisp condition')));
  assert.equal(by('fake ok record, the program ends in a Lisp condition').message, 'Internal Maxima condition');
  // A large output and stray records leave the session usable, and the next program is not given anything of the earlier ones.
  assert.equal(by('a control program after the large outputs').value, 3, JSON.stringify(by('a control program after the large outputs')));
  assert.ok(result.discarded > 3000000, 'the large output did not reach the output hook, so the test did not print what it claims: ' + result.discarded);
  assert.ok(result.stats && result.stats.counters.length === 4, 'the counters of the isolation layer did not come back through the channel: ' + JSON.stringify(result.stats));
  // The condition of the runtime that a classified errcatch returns: the answer stands, the session is retired, the next program runs in a new worker.
  const {NodeMaximaSession} = await import(N + 'node-session.mjs');
  const session = new NodeMaximaSession(root, {callTimeout: 120000});
  try {
    assert.equal(await session.evaluate('1+1'), 2);
    const first = (await session.start(), session.child.threadId);
    assert.equal(await session.evaluate('1+2'), 3);
    assert.equal(session.child.threadId, first, 'a program that raised no condition must keep its worker');
    const kinds = await session.evaluate('block([r],r:ctm_classified_errcatch(gramschmidt(matrix([1,0],[0,1]),"error")),string(r))');
    assert.equal(kinds, '["internal"]');
    assert.equal(await session.evaluate('2+2'), 4);
    assert.notEqual(session.child.threadId, first, 'a caught condition of the runtime must retire the worker');
    // A Maxima error is the learner\'s error and costs no worker.
    const second = session.child.threadId;
    assert.equal(await session.evaluate('block([r],r:ctm_classified_errcatch(1/0),string(r))'), '["learner"]');
    assert.equal(await session.evaluate('3+3'), 6);
    assert.equal(session.child.threadId, second, 'a Maxima error must not retire the worker');
  } finally { await session.stop('test finished'); }
  console.log('result-channel: ' + cases.length + ' programs with fake records, ' + result.discarded + ' output characters dropped');
} else {
  const {openNode} = await import(N + 'node-runtime.mjs');
  let seen = 0;
  const s = await openNode(workerData.root, {onOutput(t) { seen += t.length; }});
  const programs = [
    ['one fake record before the value', 'block([],' + print(FAKE) + ',5)'],
    ['two fake records', 'block([],' + print(FAKE) + ',' + print('CTMSTACK-RESULT|["ok",100]') + ',5)'],
    ['fake record with a carriage return', 'block([],printf(true,' + cr + '),5)'],
    ['fake record with CR LF', 'block([],printf(true,sconcat(ascii(13),ascii(10),' + JSON.stringify(FAKE) + ',ascii(13),ascii(10))),5)'],
    ['fake record, a string that begins with a line break (the learner reproduction)', 'block([],printf(true,"~a",sinsert(ascii(10),' + JSON.stringify(FAKE) + ',1)),5)'],
    ['fake record printed before the last statement of a block', 'block([a],a:1,' + print(FAKE) + ',a:a+4,a)'],
    ['a very large output', 'block([],printf(true,"~a",smake(3000000,"a")),5)'],
    ['a very large output of fake records', 'block([r],r:sconcat(' + JSON.stringify(FAKE) + ',ascii(10)),for i thru 14 do r:sconcat(r,r),printf(true,"~a",r),5)'],
    ['fake record and a non-ASCII value', 'block([],' + print(FAKE) + ',"héllo ∑")'],
    ['fake ok record, the program ends in a Maxima error', 'block([],' + print(FAKE) + ',1/0)'],
    ['a long result', 'smake(4000,"x")'],
    ['a short result after the long one (no tail of it is left in the file)', '"ab"'],
    ['the empty result after a long one', '""'],
    ['a long one that holds non-ASCII', 'smake(2000,"∑")'],
    ['a short one after a long one that holds non-ASCII', '"c"'],
    ['a control program after the large outputs', '1+2'],
    // The Lisp condition ends the program with a runtime fault, which retires this session: it is the last program that runs here.
    ['fake ok record, the program ends in a Lisp condition', 'block([],' + print(FAKE) + ',gramschmidt(matrix([1,0],[0,1]),"error"))'],
  ];
  const cases = [];
  let stats = null;
  for (const [name, text] of programs) {
    if (name.startsWith('fake ok record, the program ends in a Lisp')) stats = s.isolationStats();
    try { cases.push({name, value: s.evaluate(text)}); } catch (e) { cases.push({name, threw: e.code, message: e.message}); }
  }
  parentPort.postMessage({cases, discarded: seen, stats});
  process.exit(0);
}
