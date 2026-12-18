// The actual host controller must distinguish acknowledgment, timeout and
// replacement. The fixture models an ordinary answer-bound diagram.
import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {readFileSync} from 'node:fs';

const source = readFileSync(new URL('../_extensions/ctm-stack/stack-board/host.js', import.meta.url), 'utf8');

function fixture(refs = {a: 'input-a'}) {
  const holder = {dataset: {}, isConnected: true, querySelector: () => ({
    textContent: JSON.stringify({version:1, code:'', refs, width:null, height:null, aspect:null})
  })};
  const card = {addEventListener() {}, querySelectorAll: selector =>
    selector.includes(':not') && holder.dataset.attached ? [] : [holder]};
  const document = {currentScript: {src:'https://example.invalid/host.js'}, readyState:'loading', addEventListener() {}};
  const context = vm.createContext({URL, document, console, setTimeout: (fn, ms) => setTimeout(fn, Math.min(ms, 15)), clearTimeout,
    window: {document, addEventListener(){}, MutationObserver: class {observe(){}}, IntersectionObserver: class {observe(){} unobserve(){}}}});
  vm.runInContext(source,context);
  const host = context.window.CTMStackBoards;
  const board = [...host.attach(card).boards][0];
  board.mount = () => {};
  return {host, card, board};
}

test('a display-only diagram does not delay answer checking', async () => {
  const {host,card} = fixture({});
  assert.equal(await host.flush(card),true);
});

test('an answer-bound diagram must be ready and acknowledge synchronization', async () => {
  const {host,card,board} = fixture();
  assert.equal(await host.flush(card),false);
  board.ready = true;
  board.post = () => {};
  assert.equal(await host.flush(card),false,'timeout cannot authorize a grade');
  board.instanceId = 'frame';
  board.post = data => {
    if (data.type === 'flush') board.receive({type:'flushed',requestId:data.requestId,instanceId:board.instanceId,generation:board.generation});
  };
  assert.equal(await host.flush(card),true);
});

test('replacement during synchronization does not authorize a grade', async () => {
  const {host,card,board} = fixture();
  board.ready = true;
  board.post = () => {};
  const pending = host.flush(card);
  board.dispose();
  assert.equal(await pending,false);
});
