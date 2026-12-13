// Where a full-marks probe comes from (compile-question.mjs overmarkOrigin): no runtime needed. The trace of the grade is built by hand,
// so that an answer test that is forced to return true (an engine fault that no real question shows) is stopped.
import assert from 'node:assert/strict';
import test from 'node:test';
import {overmarkOrigin} from '../../_extensions/ctm-stack/native/compile-question.mjs';

const side=(next,score=1)=>({mode:'=',score,next});
const node=(name,student,teacher,t,f,test='AlgEquiv')=>({name,test,student,teacher,options:'',true:t,false:f});
const prt=(nodes,feedbackvariables='')=>({name:'p',value:1,feedbackvariables,nodes});
const grade=(path,score=1)=>({prts:{p:{score,path:path.map(outcome=>[true,outcome,'',''])}}});

test('an answer test that returned true for the input against another expression is an answertest overmark (the engine said it)', () => {
  const question={prts:[prt([node(0,'ans1','x+1',side(-1),side(-1,0))])]};
  const origin=overmarkOrigin(question,grade([true]),'ans1');
  assert.equal(origin.class,'answertest');
  assert.equal(origin.node,'0');assert.equal(origin.prt,'p');
});

test('the same node that returned false (the marks come from a false branch) is as-authored', () => {
  const question={prts:[prt([node(0,'ans1','x+1',side(-1,0),side(-1,1))])]};
  assert.deepEqual(overmarkOrigin(question,grade([false]),'ans1').class,'as-authored');
  assert.equal(overmarkOrigin(question,grade([false]),'ans1').reason,'full-marks-without-a-true-test');
});

test('an input that no node reads is input-not-read; a node that compares the input with itself is self-comparison', () => {
  assert.equal(overmarkOrigin({prts:[prt([node(0,'ans2','x',side(-1),side(-1,0))])]},grade([true]),'ans1').reason,'input-not-read');
  const same={prts:[prt([node(0,'ans1','ans1',side(-1),side(-1,0))])]};
  assert.equal(overmarkOrigin(same,grade([true]),'ans1').reason,'self-comparison');
  assert.equal(overmarkOrigin({prts:[prt([node(0,'ans1','ans1 ',side(-1),side(-1,0))])]},grade([true]),'ans1').reason,'self-comparison');
});

test('a feedback variable made of the input is the input; one made of another expression is not', () => {
  const made=question=>overmarkOrigin(question,grade([true]),'ans1');
  assert.equal(made({prts:[prt([node(0,'fv','ans1',side(-1),side(-1,0))],'fv:ans1;')]}).reason,'self-comparison');
  assert.equal(made({prts:[prt([node(0,'fv','x+1',side(-1),side(-1,0))],'fv:ans1^2;')]}).class,'answertest');
  assert.equal(made({prts:[prt([node(0,'fv','x+1',side(-1),side(-1,0))],'fv:ans2;')]}).reason,'input-not-read');
});

test('the walk follows the branches of the trace: a node that was not visited does not count, and the root is the node no branch leads to', () => {
  // node 1 would say that ans1 is x+1, but the trace goes 0 (false) -> 2
  const nodes=[node(0,'ans2','y',side(1),side(2,0)),node(1,'ans1','x+1',side(-1),side(-1,0)),node(2,'ans2','z',side(-1),side(-1,1))];
  assert.equal(overmarkOrigin({prts:[prt(nodes)]},grade([false,false]),'ans1').class,'as-authored');
  assert.equal(overmarkOrigin({prts:[prt(nodes)]},grade([true,true]),'ans1').class,'answertest');
  // the roots need not be the node named 0
  const shifted=[node(7,'ans2','y',side(-1),side(-1,0)),node(5,'ans1','x+1',side(7),side(-1,0))];
  assert.equal(overmarkOrigin({prts:[prt(shifted)]},grade([true,false]),'ans1').class,'answertest');
});

test('only a tree that scored 1 is asked, and a block checker is read as an answertest overmark', () => {
  const question={prts:[prt([node(0,'ans1','x+1',side(-1),side(-1,0))]),{...prt([node(0,'ans1','ans1',side(-1),side(-1,0))]),name:'q'}]};
  const result={prts:{p:{score:0,path:[[true,true,'','']]},q:{score:1,path:[[true,true,'','']]}}};
  assert.equal(overmarkOrigin(question,result,'ans1').reason,'self-comparison');
  assert.equal(overmarkOrigin({...question,checker:'x'},result,'ans1').reason,'checker');
});

test('a tree that is worth nothing is not asked', () => {
  const question={prts:[{...prt([node(0,'ans1','x+1',side(-1),side(-1,0))]),value:0},{...prt([node(0,'ans2','x',side(-1),side(-1,0))]),name:'q'}]};
  const result={prts:{p:{score:1,path:[[true,true,'','']]},q:{score:1,path:[[true,true,'','']]}}};
  assert.equal(overmarkOrigin(question,result,'ans1').class,'as-authored');
  assert.equal(overmarkOrigin(question,result,'ans1').reason,'input-not-read');
});

test('the input is a name, not a part of another name, and the options of a test read it too', () => {
  assert.equal(overmarkOrigin({prts:[prt([node(0,'ans10','x',side(-1),side(-1,0))])]},grade([true]),'ans1').reason,'input-not-read');
  assert.equal(overmarkOrigin({prts:[prt([node(0,'xans1','x',side(-1),side(-1,0))])]},grade([true]),'ans1').reason,'input-not-read');
  assert.equal(overmarkOrigin({prts:[prt([node(0,'ans1','x+1',side(-1),side(-1,0))])]},grade([true]),'ans1').class,'answertest');
  const options={prts:[prt([{...node(0,'x','y',side(-1),side(-1,0)),options:'ans1'}])]};
  assert.equal(overmarkOrigin(options,grade([true]),'ans1').reason,'full-marks-without-a-true-test');
});
