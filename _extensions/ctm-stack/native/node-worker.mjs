// SPDX-License-Identifier: AGPL-3.0-or-later
import {parentPort, workerData} from 'node:worker_threads';
import {openNode} from './node-runtime.mjs';

let session, tail = '';
function failure(error) {
  return {kind: error.kind || 'runtime', code: error.code || 'maxima-runtime', message: String(error.message || error)};
}
try {
  session = await openNode(workerData.root, {gcFreeSpaceDivisor: workerData.gcFreeSpaceDivisor,
    onOutput(text) { tail = (tail + text).slice(-4000); }});
  parentPort.postMessage({type: 'ready', packageHash: session.packageHash,
    adapterHash: session.adapterHash, maximaVersion: session.maximaVersion, manifest: session.manifest});
} catch (error) {
  parentPort.postMessage({type: 'failed', error: failure(error), tail}); parentPort.close();
}
if (session) parentPort.on('message', message => {
  try {
    // The counters of the isolation layer (direct-runtime.js) are the only thing but a program that this worker answers for.
    if (message.type === 'isolation-stats') { parentPort.postMessage({id: message.id, ok: true, result: session.isolationStats()}); return; }
    if (message.type !== 'evaluate') throw new Error('Unknown trusted build operation');
    const result = session.evaluate(message.expression);
    // `retire`: a condition of the runtime was caught while a learner's text ran; the answer is good, the worker is replaced before the next program.
    parentPort.postMessage({id: message.id, ok: true, result, heapBytes: session.heapBytes(), retire: session.retired});
  } catch (error) {
    parentPort.postMessage({id: message.id, ok: false, error: failure(error), poisoned: session.poisoned, retire: session.retired});
  }
});
