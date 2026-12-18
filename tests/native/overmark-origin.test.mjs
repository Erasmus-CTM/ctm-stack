// Where a full-marks probe comes from (compile-question.mjs overmarkOrigin, tracedQuestion): no runtime needed. The traces of the grades are built by hand
// (an entry is [valid, result, note, feedback, printed sans, printed tans, printed options...], as the traced answer tests return them), so that an answer test that is forced to
// return true (an engine fault that no real question shows) is stopped. tests/native/test_overmark.py builds real questions of these shapes.
import assert from 'node:assert/strict';
import test from 'node:test';
import {fullMarksTest,testEvidence,overmarkOrigin,tracedQuestion,OTHER_ANSWERS} from '../../_extensions/ctm-stack/native/compile-question.mjs';

const side=(next,score=1,mode='=')=>({mode,score,next});
const node=(name,t,f,test='AlgEquiv')=>({name,test,student:'s',teacher:'t',options:'',true:t,false:f});
const prt=(nodes,name='p',value=1)=>({name,value,nodes});
// entries: [outcome, sans, tans] per visited node
const grade=(entries,score=1,name='p')=>({prts:{[name]:{score,path:entries.map(([outcome,s,t,...more])=>[true,outcome,'','',s,t,...more])}}});
// the probe and three other answers: `entries` for each
const origin=(question,probe,...others)=>overmarkOrigin(question,probe,others.length?others:[probe,probe,probe]);
const one=prt([node(0,side(-1),side(-1,0))]);

test('full-credit examples and evidence use the scored trees, with no automatic match for an empty set',()=>{
  const hint={...one,name:'hint',feedbackstyle:0};
  const question={inputs:[{name:'x'}],prts:[one,hint],qtests:[{expected:{p:{score:1},hint:{score:0}}}]};
  const plan={testInputs:[{x:'1'}]};
  assert.equal(fullMarksTest(question,plan,{x:'1'}),true);
  assert.equal(fullMarksTest(question,plan,{x:'0'}),false);
  assert.equal(testEvidence(question).kind,'xml-full-only');
  question.qtests[0].expected.p.score=0.5;
  assert.equal(fullMarksTest(question,plan,{x:'1'}),false);
  assert.equal(testEvidence(question).belowFull,1);
  question.prts=[hint];
  question.qtests[0].expected.hint.score=1;
  assert.equal(fullMarksTest(question,plan,{x:'1'}),false);
  assert.equal(testEvidence(question).belowFull,0);
});

test('a formative outcome cannot cause an overmark or hide a scored overmark',()=>{
  const question={prts:[{...one,name:'hint',feedbackstyle:0},one]};
  const run=(hint,mark)=>({prts:{hint:grade([[hint,'a','b']]).prts.p,p:grade([[mark,'c','d']]).prts.p}});
  const probe=run(true,true);
  assert.equal(origin(question,probe,run(false,true),run(false,true)).class,'as-authored');
  const scored=origin(question,probe,run(false,false),run(false,false));
  assert.equal(scored.class,'answertest');
  assert.equal(scored.prt,'p');
});

test('a test that returned true for arguments that depend on the answer, and that are not the same expression, is an answertest overmark (the engine said it)', () => {
  const result=origin({prts:[one]},grade([[true,'0','x+1']]),grade([[true,'7','x+1']]),grade([[true,'-3','x+1']]),grade([[true,'2/5','x+1']]));
  assert.equal(result.class,'answertest');assert.equal(result.reason,'answer-test-true');
  assert.equal(result.node,'0');assert.equal(result.prt,'p');assert.equal(result.test,'AlgEquiv');
});

test('the marks or the nodes that change with the answer are answer-dependent, as is any change of the result of a node', () => {
  const question={prts:[one]};
  assert.equal(origin(question,grade([[true,'0','0*(0-1)']]),grade([[false,'7','42']]),grade([[false,'-3','12']]),grade([[false,'2/5','x']])).reason,'answer-dependent');
  assert.equal(origin(question,grade([[true,'0','0']]),grade([[true,'7','7']],0),grade([[true,'-3','-3']]),grade([[true,'2/5','2/5']])).reason,'answer-dependent');
  // one of the other answers is enough
  assert.equal(origin(question,grade([[true,'0','0']]),grade([[true,'7','7']]),grade([[true,'-3','-3']]),grade([[false,'2/5','2/5']])).class,'answertest');
});

test('an identity of an equality test is self-comparison; the same arguments of a property test (LowestTerms) are not an identity', () => {
  const same=(test,...answers)=>origin({prts:[prt([node(0,side(-1),side(-1,0),test)])]},grade([[true,'0','0']]),...answers.map(a=>grade([[true,a,a]])));
  assert.equal(same('AlgEquiv','7','-3','2/5').reason,'self-comparison');
  assert.equal(same('AlgEquiv','7','-3','2/5').class,'as-authored');
  for(const test of ['CasEqual','EqualComAss','SubstEquiv','Sets','SameType'])assert.equal(same(test,'7','-3','2/5').reason,'self-comparison',test);
  const property=same('LowestTerms','7','-3','2/5');
  assert.equal(property.class,'answertest');assert.equal(property.reason,'answer-test-true');assert.equal(property.test,'LowestTerms');
  assert.equal(same('Expanded','7','-3','2/5').class,'answertest');
  // the arguments print differently: no identity
  assert.equal(origin({prts:[one]},grade([[true,'0','0.0']]),grade([[true,'7','7.0']]),grade([[true,'-3','-3.0']]),grade([[true,'2/5','0.4']])).class,'answertest');
});

test('arguments that do not change with the answer are not read from the answer: input-not-read, true or false', () => {
  assert.equal(origin({prts:[one]},grade([[true,'x','x+1']])).reason,'input-not-read');
  // two expressions that print the same but do not depend on the answer are no comparison of the answer with itself
  assert.equal(origin({prts:[one]},grade([[true,'x+1','x+1']])).reason,'input-not-read');
  assert.equal(origin({prts:[one]},grade([[true,'x','x+1']])).class,'as-authored');
  assert.equal(origin({prts:[one]},grade([[false,'x','x+1']])).reason,'input-not-read');
});

test('a false result on arguments that depend on the answer, with full marks for every completion of the tree, is full-marks-without-a-true-test', () => {
  // additive scoring that clamps: every node adds at least 0.5, and two nodes reach 1 whatever they say
  const nodes=[{...node(0,side(1,0.5,'+'),side(1,0.6,'+'))},{...node(1,side(-1,0.5,'+'),side(-1,0.6,'+'))}];
  const trace=(a)=>grade([[false,a,'x+1'],[false,a,'x+2']]);
  const result=origin({prts:[prt(nodes)]},trace('0'),trace('7'),trace('-3'),trace('2/5'));
  assert.equal(result.class,'as-authored');assert.equal(result.reason,'full-marks-without-a-true-test');
  // the same tree with 0.2 on the first false branch: one verdict of the engine gives less than full marks, so the marks hang on it
  const hang=[{...nodes[0],false:side(1,0.2,'+')},{...nodes[1],false:side(-1,0.9,'+')}];
  const stopped=origin({prts:[prt(hang)]},trace('0'),trace('7'),trace('-3'),trace('2/5'));
  assert.equal(stopped.class,'answertest');assert.equal(stopped.reason,'answer-test-false');assert.equal(stopped.node,'0');
  assert.equal(origin({prts:[prt(nodes)]},grade([[false,'0','x'],[false,'0','y']],1),grade([[false,'7','x'],[false,'7','y']]),grade([[false,'-3','x'],[false,'-3','y']])).class,'as-authored');
});

test('a node that was not visited is open: the engine could have said something else at a false result that leads to it', () => {
  // node 0 (false: 1 mark) or true (leads to node 1, which gives 0): the false result of the node that reads the answer carries the marks
  const nodes=[node(0,side(1,1),side(-1,1)),node(1,side(-1,0),side(-1,0))];
  const trace=a=>grade([[false,a,'x+1']]);
  const result=origin({prts:[prt(nodes)]},trace('0'),trace('7'),trace('-3'),trace('2/5'));
  assert.equal(result.class,'answertest');assert.equal(result.reason,'answer-test-false');
});

test('the walk follows the branches of the trace: the root is the node that no branch leads to, whatever its name', () => {
  // 5 -> (false) 7; the second entry of the trace is the result of node 7
  const nodes=[node(7,side(-1,0),side(-1,1)),node(5,side(7,0),side(7,1))];
  const trace=(a,b)=>grade([[false,'x','y'],[true,a,b]]);
  // node 7 returned true: its arguments depend on the answer and differ: the engine's verdict
  const hit=origin({prts:[prt(nodes)]},trace('0','x+1'),trace('7','x+1'),trace('-3','x+1'),trace('2/5','x+1'));
  assert.equal(hit.node,'7');assert.equal(hit.class,'answertest');
});

test('only a tree that scored 1 is asked; a tree that is worth nothing is not asked; a block checker is an answertest overmark', () => {
  const question={prts:[prt([node(0,side(-1),side(-1,0))],'p'),prt([node(0,side(-1),side(-1,0))],'q')]};
  const probe={prts:{p:{score:0,path:[[true,true,'','','0','x']]},q:{score:1,path:[[true,true,'','','x','y']]}}};
  assert.equal(origin(question,probe).reason,'input-not-read');
  assert.equal(origin(question,probe).prts.length,1);
  assert.equal(overmarkOrigin({...question,checker:'x'},probe,[probe,probe,probe]).reason,'checker');
  const zero={prts:[prt([node(0,side(-1),side(-1,0))],'p',0)]};
  assert.equal(origin(zero,grade([[true,'0','x']])).class,'as-authored');
});

test('what the build could not trace is not proven: an answertest overmark', () => {
  const question={prts:[one]};
  const probe=grade([[true,'x','y']]);
  assert.equal(overmarkOrigin(question,null,[probe,probe,probe]).reason,'unproven');
  assert.equal(overmarkOrigin(question,probe,[probe,probe]).class,'as-authored');
  assert.equal(overmarkOrigin(question,probe,[probe]).reason,'unproven');
  assert.equal(overmarkOrigin(question,probe,[probe,probe,null]).reason,'unproven');
  const untraced={prts:{p:{score:1,path:[[true,true,'','']]}}};              // an entry without the printed arguments
  assert.equal(overmarkOrigin(question,untraced,[untraced,untraced,untraced]).reason,'unproven');
  const other=prt([node(0,side(-1),side(-1,0))],'q');                         // a trace that does not fit the tree
  assert.equal(overmarkOrigin({prts:[other]},grade([[true,'x','y'],[true,'x','y']],1,'q'),[probe,probe,probe]).reason,'unproven');
  // marks that are not numbers cannot be counted
  const nodes=[node(0,side(-1,'sc'),side(-1,'sc'))];
  const trace=a=>grade([[false,a,'x']]);
  assert.equal(origin({prts:[prt(nodes)]},trace('0'),trace('7'),trace('-3'),trace('2/5')).reason,'unproven');
});

test('tracedQuestion calls every answer test through the wrapper and refuses what it cannot read', () => {
  const def='ctm_prt_p(a):=block([],if is(ctm_active="0") then (ctm_caught:ctm_classified_errcatch(ATAlgEquiv(a,x+1)),ctm_test:ctm_caught[2]),1)';
  const made=(extra={},prts=[{name:'p',nodes:[{name:0}]}])=>({prts,native:{compiled:{prts:{p:{def,sig:'ctm_prt_p(a)',...extra}}}}});
  const traced=tracedQuestion(made());
  assert.match(traced.native.compiled.prts.p.def,/^\(ctm_probe_at\(ctm_f,\[ctm_r\]\):=/);
  assert.match(traced.native.compiled.prts.p.def,/ctm_classified_errcatch\(ctm_probe_at\(ATAlgEquiv,a,x\+1\)\)/);
  assert.equal(made().native.compiled.prts.p.def,def);                          // the question itself is unchanged
  assert.equal(tracedQuestion({...made(),checker:'x'}),null);
  assert.equal(tracedQuestion(made({continuations:{0:{}}})),null);
  const mixed=made();
  mixed.prts.unshift({name:'hint',feedbackstyle:0});
  const hint={feedbackStyle:0,continuations:{0:{}},def:'hint()'};
  mixed.native.compiled.prts={hint,...mixed.native.compiled.prts};
  const tracedMixed=tracedQuestion(mixed);
  assert.equal(tracedMixed.native.compiled.prts.hint,hint);
  assert.match(tracedMixed.native.compiled.prts.p.def,/ctm_probe_at\(ATAlgEquiv/);
  assert.equal(tracedQuestion(made({},[{name:'p',nodes:[{name:0},{name:1}]}])),null);   // two nodes, one answer test: not the text of this compiler
});

test('a tree that is worth nothing does not decide, whatever its trace says', () => {
  const zero={prts:[prt([node(0,side(-1),side(-1,0))],'p',0),prt([node(0,side(-1),side(-1,0))],'q')]};
  const probe={prts:{p:{score:1,path:[[true,true,'','','0','x+1']]},q:{score:1,path:[[true,true,'','','x','y']]}}};
  const other=a=>({prts:{p:{score:1,path:[[true,true,'','',a,'x+1']]},q:{score:1,path:[[true,true,'','','x','y']]}}});
  assert.equal(overmarkOrigin(zero,probe,[other('7'),other('-3'),other('2/5')]).class,'as-authored');
});

test('the result of a node that is not true or false is not a trace that fits the tree', () => {
  const bad={prts:{p:{score:1,path:[[true,'yes','','','x','y']]}}};
  assert.equal(overmarkOrigin({prts:[one]},bad,[bad,bad,bad]).reason,'unproven');
});

test('the walk takes the branch of the result: true and false lead to different nodes', () => {
  // node 5: true ends the tree, false goes to node 7; the trace says false, then node 7 (true, arguments that change with the answer)
  const nodes=[node(7,side(-1,1),side(-1,0)),node(5,side(-1,0),side(7,0))];
  const trace=(a)=>grade([[false,'x','y'],[true,a,'x+1']]);
  const hit=origin({prts:[prt(nodes)]},trace('0'),trace('7'),trace('-3'),trace('2/5'));
  assert.equal(hit.node,'7');assert.equal(hit.reason,'answer-test-true');
});

test('another answer that visits fewer nodes, with the same results, is a different trace', () => {
  const nodes=[node(0,side(1,0.5,'+'),side(1,0.6,'+')),node(1,side(-1,0.5,'+'),side(-1,0.6,'+'))];
  const probe=grade([[false,'0','x'],[false,'0','y']]),short=grade([[false,'7','x']]);
  assert.equal(origin({prts:[prt(nodes)]},probe,short,probe,probe).reason,'answer-dependent');
});

test('the second argument alone can depend on the answer', () => {
  const trace=b=>grade([[true,'x',b]]);
  assert.equal(origin({prts:[one]},trace('0'),trace('7'),trace('-3'),trace('2/5')).reason,'answer-test-true');
  assert.equal(origin({prts:[one]},grade([[true,'0','x']]),grade([[true,'7','x']]),grade([[true,'-3','x']]),grade([[true,'2/5','x']])).reason,'answer-test-true');
});

test('a tree too large to count is not proven; marks that round to 1 are full marks', () => {
  const chain=Array.from({length:13},(v,k)=>node(k,side(k+1<13?k+1:-1,0.5,'+'),side(k+1<13?k+1:-1,0.6,'+')));
  chain[12]={...chain[12],true:side(-1,0.5,'+'),false:side(-1,0.6,'+')};
  const trace=a=>grade(Array.from({length:13},()=>[false,a,'x']));
  assert.equal(origin({prts:[prt(chain)]},trace('0'),trace('7'),trace('-3'),trace('2/5')).reason,'unproven');
  const near=[node(0,side(-1,0.9996),side(-1,0.9996))];
  assert.equal(origin({prts:[prt(near)]},grade([[false,'0','x']]),grade([[false,'7','x']]),grade([[false,'-3','x']]),grade([[false,'2/5','x']])).class,'as-authored');
});

test('a node that does not depend on the answer keeps its result when the others are open', () => {
  // node 0 does not read the answer (true here); its false result would give nothing. Node 1 reads it (false here) and both its results give full marks.
  const nodes=[node(0,side(1,1),side(-1,0)),node(1,side(-1,1),side(-1,1))];
  const trace=a=>grade([[true,'x','x+1'],[false,a,'y']]);
  const result=origin({prts:[prt(nodes)]},trace('0'),trace('7'),trace('-3'),trace('2/5'));
  assert.equal(result.class,'as-authored');assert.equal(result.reason,'full-marks-without-a-true-test');
});

test('an argument after the second (the options of the test) that depends on the answer makes the node depend on it', () => {
  const question={prts:[one],inputs:[{name:'ans1'}]};
  // the first two arguments are the same for every answer, the options are not: a true result is then the engine's say on the answer
  const result=origin(question,grade([[true,'5','6','2']]),grade([[true,'5','6','51']]),grade([[true,'5','6','7']]),grade([[true,'5','6','-3']]));
  assert.equal(result.class,'answertest');assert.equal(result.reason,'answer-test-true');assert.equal(result.test,'AlgEquiv');
  // the options print the same for every answer: the answer is not read
  assert.equal(origin(question,grade([[true,'5','6','2']]),grade([[true,'5','6','2']]),grade([[true,'5','6','2']])).reason,'input-not-read');
  // a different number of arguments is a different trace
  assert.equal(origin(question,grade([[true,'5','6','2']]),grade([[true,'5','6']]),grade([[true,'5','6']])).class,'answertest');
  // a false result on options that depend on the answer is open as any other
  const hang=prt([node(0,side(-1,0),side(-1,1))]);
  const stopped=origin({prts:[hang],inputs:[{name:'ans1'}]},grade([[false,'5','6','2']]),grade([[false,'5','6','51']]),grade([[false,'5','6','7']]));
  assert.equal(stopped.class,'answertest');assert.equal(stopped.reason,'answer-test-false');
});

test('an entry with fewer than two printed arguments is no trace of the test', () => {
  const question={prts:[one],inputs:[{name:'ans1'}]};
  const short=text=>({prts:{p:{score:1,path:[[true,true,'','',text]]}}});
  const result=origin(question,short('0'),short('7'),short('-3'));
  assert.equal(result.class,'answertest');assert.equal(result.reason,'unproven');
});

test('an argument that holds the name of an input depends on the answer, a quoted input too, and it is no identity', () => {
  const question={prts:[one],inputs:[{name:'ans1'},{name:'ans2'}]};
  for(const printed of ['ans1',"'ans1",'f(ans1)+1','2*ans2','(ans1)']) {
    const result=origin(question,grade([[true,printed,'-10']]),grade([[true,printed,'-10']]),grade([[true,printed,'-10']]));
    assert.equal(result.class,'answertest',printed);assert.equal(result.reason,'answer-test-true',printed);
  }
  // the same text on both sides is no comparison of the answer with itself, when it is the name of the input that the test evaluates
  assert.equal(origin(question,grade([[true,'ans1','ans1']]),grade([[true,'ans1','ans1']]),grade([[true,'ans1','ans1']])).class,'answertest');
  // a name that holds the name of an input is another name: no dependence
  for(const printed of ['ans10','xans1','ans1x','my_ans1','%ans1','sans1'])
    assert.equal(origin(question,grade([[true,printed,'-10']]),grade([[true,printed,'-10']]),grade([[true,printed,'-10']])).reason,'input-not-read',printed);
  // without a list of inputs (a question of the older shape) the names are not looked for
  assert.equal(origin({prts:[one]},grade([[true,'ans1','-10']]),grade([[true,'ans1','-10']]),grade([[true,'ans1','-10']])).reason,'input-not-read');
});

test('the wrapper of the trace prints every argument in a block that sets the print variables, after the test has run', () => {
  const traced=tracedQuestion({name:'q',prts:[{name:'p',nodes:[{name:0}]}],native:{compiled:{prts:{p:{def:'x:ctm_classified_errcatch(ATAlgEquiv(a,b));'}}}}});
  const def=traced.native.compiled.prts.p.def;
  assert.match(def,/ctm_probe_at\(ctm_f,\[ctm_r\]\):=block\(\[ctm_v\],ctm_v:apply\(ctm_f,ctm_r\),if listp\(ctm_v\) then append\(ctm_v,block\(\[fpprintprec:0,stringdisp:false,/);
  // each argument is printed by makelist over the list of the arguments: map(string,ctm_r) would evaluate the arguments once more (a side effect twice, a quoted input turned into its value), and makelist over an index does not work while the tree has simp off (the tree sets it before it calls a test)
  assert.match(def,/makelist\(string\(ctm_e\),ctm_e,ctm_r\)/);
  assert.doesNotMatch(def,/map\(|ctm_r\[/);
  assert.match(def,/ctm_classified_errcatch\(ctm_probe_at\(ATAlgEquiv,a,b\)\)/);
  assert.equal(OTHER_ANSWERS.slice(0,3).join(),'7,-3,2/5');
  // a rational answer, an answer that is no rational number and one that holds a name of its own
  assert.ok(OTHER_ANSWERS.includes('sqrt(2)')&&OTHER_ANSWERS.some(answer=>/[a-z]/.test(answer)&&!answer.startsWith('sqrt')));
});
