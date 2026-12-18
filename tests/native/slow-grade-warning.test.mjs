// SPDX-License-Identifier: AGPL-3.0-or-later
// The build warns the author when one grading call of a question takes more than half of a learner's card limit (15 s of the 30 s).
// No runtime and no waiting: the session is a stub and the clock is a counter that the stub advances.
import assert from 'node:assert/strict';
import test from 'node:test';
import {QuestionCompiler,slowGradeWarnings,GRADE_WARN_MS,LEARNER_LIMITS} from '../../_extensions/ctm-stack/native/compile-question.mjs';

const question=()=>({name:'Slow question',inputs:[{type:'algebraic',name:'ans1'}],qtests:[],accept_overmark:[],
  prts:[{name:'prt1',value:1,nodes:[{name:'0'}]}],native:{questionHash:'h',compiled:{inputTeachers:{}}}});

// A compiler whose Maxima calls take the number of milliseconds that `takes(phase)` gives; `clock.t` is the fake time.
function compiler(takes,q=question()) {
  const clock={t:0};
  const c=Object.assign(Object.create(QuestionCompiler.prototype),{question:q,identity:{},clock:()=>clock.t,phase:null,slowCalls:[]});
  c.session={start:async()=>{},evaluate:async()=>{clock.t+=takes(c.phase);return 'done';}};
  c.engine={
    // the calls outside grading (the variables of the question, the check against the teacher's answer) go through the same wrapper
    prepare:async()=>{await c.timed('p');return {env:{},teachers:{ans1:{source:'x'}},testInputs:[]};},
    tests:async()=>{await c.timed('t');return {passed:true,results:[]};},
    // the teacher's answer scores 1, the probes 0
    grade:async(_q,_p,answers)=>{await c.timed('g');return {status:'graded',score:answers.ans1==='x'?1:0,prts:{prt1:{score:answers.ans1==='x'?1:0}}};},
    evaluateProgram:async()=>{await c.timed('p');return ['no'];},program:()=>'p',
  };
  return c;
}

test('the limit of the card is 30 s and the build warns above half of it', () => {
  assert.equal(LEARNER_LIMITS.card.callSeconds,30);
  assert.equal(GRADE_WARN_MS,15000);
});

test('a grade of the teacher answer that takes more than 15 s is a build warning that names the question, the tree and the time', async () => {
  const c=compiler(phase=>phase==='the teacher\'s answer'?17400:10);
  const record=await c.seed(1);
  assert.equal(record.warnings.length,1);
  const [warning]=record.warnings;
  assert.match(warning,/seed=1/);
  assert.match(warning,/question "Slow question"/);
  assert.match(warning,/grading the teacher's answer took 17\.4 s/);
  assert.match(warning,/response tree prt1, node 0/);
  assert.match(warning,/stops a grade after 30 s/);
});

test('exactly 15 s and faster grades give no warning', async () => {
  for(const ms of [14999,15000]) {
    const record=await compiler(()=>ms).seed(1);
    assert.equal(record.warnings,undefined,ms+' ms');
  }
  assert.equal((await compiler(()=>15001).seed(1)).warnings.length>0,true);
});

test('a slow probe grade names the answer and the input; calls outside grading (preparation) are not timed', async () => {
  const c=compiler(phase=>phase&&phase.startsWith('the answer 0')?20000:phase===null?60000:5);
  const record=await c.seed(1);
  assert.equal(record.warnings.length,1);
  assert.match(record.warnings[0],/grading the answer 0 to ans1 took 20\.0 s/);
});

test('slow calls of a kind give one warning, with the slowest time; a slow own test is named as such', () => {
  const q=question();
  q.prts.push({name:'prt2',value:1,nodes:[{name:'0'},{name:'1'}]});
  const warnings=slowGradeWarnings(q,3,[{phase:'the question\'s own tests',ms:16000},{phase:'the question\'s own tests',ms:21000},{phase:'the teacher\'s answer',ms:900}]);
  assert.equal(warnings.length,1);
  assert.match(warnings[0],/grading the question's own tests took 21\.0 s/);
  assert.match(warnings[0],/response trees prt1, prt2/);
});
