// SPDX-License-Identifier: AGPL-3.0-or-later
// What an approval and the question hash record of the Python checker: the checker wheel and the SymPy version, not the host Python version.
import assert from 'node:assert/strict';
import test from 'node:test';
import {pythonIdentity,questionHashOf} from '../../_extensions/ctm-stack/native/compile-question.mjs';

const WHEEL='b'.repeat(64);
const hashFor=(wheel,actual,more={})=>{
  const python=pythonIdentity(wheel,actual);
  return {python,hash:questionHashOf({question:{name:'q'},compiled:{schema:1},sourceSha256:'c'.repeat(64),
    identity:{packageHash:'p',compilerHash:'k',checkerWheelSha256:'w',python,...more}})};
};
const approved=hashFor(WHEEL,{version:[3,12,3],sympyVersion:'1.13.3'});

test('the recorded identity holds the wheel and SymPy, and no Python version',()=>{
  assert.deepEqual(approved.python,{baseWheelSha256:WHEEL,sympyVersion:'1.13.3',browserSympyVersion:'1.13.3'});
});
test('an approval made under Python 3.12.3 stays current under 3.12.9 and 3.13.1',()=>{
  for(const version of [[3,12,9],[3,13,1]]){
    const later=hashFor(WHEEL,{version,sympyVersion:'1.13.3'});
    assert.deepEqual(later.python,approved.python);
    assert.equal(later.hash,approved.hash);
  }
});
test('a changed checker wheel or SymPy version makes it stale',()=>{
  assert.notDeepEqual(hashFor('d'.repeat(64),{version:[3,12,3],sympyVersion:'1.13.3'}).python,approved.python);
  assert.notEqual(hashFor('d'.repeat(64),{version:[3,12,3],sympyVersion:'1.13.3'}).hash,approved.hash);
  const other=hashFor(WHEEL,{version:[3,12,3],sympyVersion:'1.14.0'});
  assert.notDeepEqual(other.python,approved.python);
  assert.notEqual(other.hash,approved.hash);
});
