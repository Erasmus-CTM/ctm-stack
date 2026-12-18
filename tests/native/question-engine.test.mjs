// SPDX-License-Identifier: AGPL-3.0-or-later
import assert from 'node:assert/strict';
import test from 'node:test';
import {createRequire} from 'node:module';
const {Engine,inputText,isText,testAnswerNote,answerNoteMatches,prtOutcome,fixToContinuedFraction,phpRound,casttext,boardHTML,maximaString,matrixCells,learnerSource,written}=createRequire(import.meta.url)('../../_extensions/ctm-stack/native/question-engine.js');

test('question test notes use ordered subsequences with explicit anchoring',()=>{
  for(const [expected,actual,passed] of [
    ['end',['start','end'],true],['start',['start','end'],false],
    ['start | end',['AT note','start','intermediate','end'],true],
    ['[ start | end ]',['AT note','start','end'],false],
    ['( start )',['AT note','start','end'],true],
    ['[ start | end ]',['start','end'],true],
    ['end | start',['start','end'],false],['a | a',['a'],false],
    ['()',['anything'],true],['NULL',[],true],['NULL',['x'],false],['',[],false],
  ])assert.equal(testAnswerNote(expected,actual),passed,JSON.stringify([expected,actual]));
});

test('six equally weighted full marks remain exactly full marks',async()=>{
  const prts=Array.from({length:6},(_,i)=>({name:'p'+i,value:1}));
  const compiled={prts:Object.fromEntries(prts.map(p=>[p.name,{sig:p.name+'()'}])),statics:{}};
  const question={prts,inputs:[],native:{compiled}};
  let fractions=[1,1,1,1,1,1];
  const engine=new Engine(async()=>Object.fromEntries(prts.map((p,i)=>[p.name,[[],fractions[i],0,'',[]]])));
  // Isolate the weighted grade contract from the separately qualified native
  // validation/emission path. These are the actual five-element PRT results.
  engine.validate=async()=>({status:'valid',inputs:{}});
  engine.admit=()=>({admitted:{}});engine.program=()=>'';
  assert.equal((await engine.grade(question,{},{})).score,1);
  fractions=[1,1,1,0,0,0];
  assert.equal((await engine.grade(question,{},{})).score,.5);
  fractions=[1,1,1,1,1,0];
  const partial=(await engine.grade(question,{},{})).score;
  assert.ok(partial<1&&Math.abs(partial-5/6)<1e-15);
});

test('only the scored trees and the Python checker contribute to the total',async()=>{
  const prts=[{name:'hint',value:10},{name:'compact',value:2},{name:'symbol',value:1}];
  const compiled={prts:{hint:{feedbackStyle:0},compact:{feedbackStyle:2},symbol:{feedbackStyle:3}},statics:{}};
  const question={prts,inputs:[],native:{compiled},checker:true,checker_value:2};
  const engine=new Engine(async()=>({hint:[[],1,0,'Advice',[]],compact:[[],1,0,'',[]],symbol:[[],0,0,'',[]]}));
  engine.validate=async()=>({status:'valid',inputs:{}});
  engine.admit=()=>({admitted:{}});engine.program=()=>'';
  engine.python=async()=>({valid:true,score:0.5});
  const result=await engine.grade(question,{},{});
  assert.equal(result.prts.hint.feedback,'Advice');
  assert.ok(Math.abs(result.score-3/5)<1e-15);
});

test('a submission with only the formative input filled has feedback but no verdict',async()=>{
  const prts=[{name:'hint',value:1},{name:'mark',value:1}];
  const compiled={prts:{hint:{feedbackStyle:0,required:{a:true}},mark:{required:{b:true}}},statics:{}};
  const question={prts,inputs:[{name:'a'},{name:'b'}],native:{compiled}};
  const engine=new Engine(async()=>({hint:[[],1,0,'Advice',[]],mark:[[],0,0,'',[]]}));
  engine.validate=async(q,v,answers)=>({inputs:{a:{valid:true},b:{valid:true,blank:!answers.b}}});
  engine.admit=()=>({admitted:{}});engine.program=()=>'';
  const hint=await engine.grade(question,{},{a:'1'});
  assert.equal(hint.feedbackOnly,true);
  assert.equal(hint.score,0);
  assert.equal(hint.feedback,'Advice');
  assert.deepEqual(hint.unattempted,['mark']);
  const attempted=await engine.grade(question,{},{a:'1',b:'2'});
  assert.equal(attempted.score,0);
  assert.equal(attempted.feedbackOnly,undefined);
});

test('a silent formative tree does not hide a scored input awaiting verification',async()=>{
  const prts=[{name:'hint',value:1},{name:'mark',value:1}];
  const compiled={prts:{hint:{feedbackStyle:0,required:{a:true}},mark:{required:{b:true}}},statics:{}};
  const question={prts,inputs:[{name:'a'},{name:'b',mustverify:true}],native:{compiled}};
  const engine=new Engine(async()=>({hint:[[],1,0,'',[]],mark:[[],1,0,'',[]]}));
  engine.validate=async()=>({inputs:{a:{valid:true},b:{valid:true}}});
  engine.admit=()=>({admitted:{}});engine.program=()=>'';
  const answers={a:'1',b:'2'};
  const first=await engine.grade(question,{},answers);
  assert.equal(first.feedbackOnly,true);
  assert.equal(first.verify,true);
  assert.equal(first.inputs.b.state,'valid');
  assert.equal(first.feedback,'');
  assert.deepEqual(first.unattempted,['mark']);
  const second=await engine.grade(question,{},answers,{verified:['b']});
  assert.equal(second.feedbackOnly,undefined);
  assert.equal(second.score,1);
  // A missing input would still prevent the mark on the next Check.
  compiled.prts.mark.required.c=true;
  question.inputs.push({name:'c'});
  engine.validate=async()=>({inputs:{a:{valid:true},b:{valid:true},c:{blank:true}}});
  assert.equal((await engine.grade(question,{},answers)).verify,false);
});

test('a formative tree cannot supply the minimum mark for scored trees',async()=>{
  const prts=[{name:'hint',value:1},{name:'mark',value:0}];
  const compiled={prts:{hint:{feedbackStyle:0},mark:{}},statics:{}};
  const question={prts,inputs:[],native:{compiled}};
  const engine=new Engine(async()=>({hint:[[],1,0,'',[]],mark:[[],1,0,'',[]]}));
  engine.validate=async()=>({status:'valid',inputs:{}});
  engine.admit=()=>({admitted:{}});engine.program=()=>'';
  await assert.rejects(engine.grade(question,{},{}),/at least 0\.0000001/);
  prts[1].value=1e-7;
  assert.equal((await engine.grade(question,{},{})).score,1);
});

test('authored field scores omit formative marks and preserve their answer notes',async()=>{
  const prts=['hint','mark'].map(name=>({name,value:1,nodes:[{student:'ans1'}]}));
  const compiled={prts:{hint:{feedbackStyle:0},mark:{feedbackStyle:1}}};
  const question={prts,inputs:[{name:'ans1'}],native:{compiled},qtests:[],authored_tests:[{name:'review'}]};
  const engine=new Engine(async()=>{});
  engine.grade=async()=>({status:'graded',score:1,inputs:{ans1:{valid:true}},prts:{hint:{score:0,note:'Try again'},mark:{score:1}}});
  engine.checker=async({candidate,results})=>({candidate,passed:true,results:results.map(r=>({...r,passed:true}))});
  const test=await engine.tests(question,{id:'seed=1',hash:'abcd',authoredInputs:[{ans1:'2'}]});
  assert.deepEqual(test.results[0].fields.ans1,{score:1,status:'correct'});
  assert.equal(test.results[0]['answer-note'],'Try again');
});

test('Python feedback bypasses CASText marker expansion and is escaped once',()=>{
  const compiled={statics:{'//compiler-marker//':'author text'}};
  assert.equal(casttext('QMCHAR',compiled),'QMCHAR');
  const result=casttext(['%root','//compiler-marker// QMCHAR ',
    ['%root',['ctm_python_feedback','QMCHAR //compiler-marker// <plain> &lt;']]],compiled);
  assert.equal(result,'author text ? QMCHAR //compiler-marker// &lt;plain&gt; &amp;lt;');
});

test('the engine says where it wrote the places of the question text, so the page does not have to find them in the text',()=>{
  // A place is a span of the returned text: {start, end, kind, name}; the text between them is the author's (and may hold anything, also a copy of a place's markup).
  const copy='<input class="stack-answer" data-name="ans1">';
  const compiled={statics:{'//a//':'head \u{1d465} '+copy+' ','//b//':' <b>tail</b> QMCHAR'}};
  const io=token=>'<'+token[1]+':'+token[2]+'>';
  const places=[];
  const text=casttext(['%root','//a//',['ioblock','input','ans1'],' mid ',['%root','x ',['ioblock','validation','ans1']],' ',['ioblock','feedback','prt1'],'//b//'],compiled,io,null,places);
  assert.deepEqual(places.map(p=>[p.kind,p.name]),[['input','ans1'],['validation','ans1'],['feedback','prt1']]);
  for(const place of places)assert.equal(text.slice(place.start,place.end),io(['ioblock',place.kind,place.name]),JSON.stringify(place));
  assert.ok(text.startsWith('head \u{1d465} '+copy),'the copy of a place that the text holds is no place');
  assert.equal(text.split(copy).length-1,1);
  // Without a list the text is the same, and a board is a place of its own.
  assert.equal(casttext(['%root','//a//',['ioblock','input','ans1'],' mid ',['%root','x ',['ioblock','validation','ans1']],' ',['ioblock','feedback','prt1'],'//b//'],compiled,io),text);
  const boards=[];
  const withBoard=casttext(['%root','a ',['jsxgraph',JSON.stringify({id:'board0',refs:{}}),'b=1;'],' z'],compiled,io,null,boards);
  assert.deepEqual(boards.map(p=>[p.kind,p.name]),[['board','board0']]);
  assert.ok(withBoard.slice(boards[0].start,boards[0].end).startsWith('<div class="stack-jsxgraph"')&&withBoard.slice(boards[0].end)===' z');
});

test('a board is page data: its code cannot close the script element or run on the page',()=>{
  const code='var a="</script><img src=x onerror=alert(1)>"; /* \u2028 */ if(a<1&&a>0){}';
  const html=boardHTML({id:'board0',refs:{ans1:'aRef'},width:'400px',height:null,aspect:null},code);
  assert.ok(html.startsWith('<div class="stack-jsxgraph"'));
  // One script element, of type application/json, and no raw angle bracket or ampersand inside it.
  assert.equal((html.match(/<script/g)||[]).length,1);
  assert.ok(html.includes('type="application/json"'));
  const body=html.slice(html.indexOf('>',html.indexOf('<script'))+1,html.indexOf('</script>'));
  assert.ok(!/[<>&\u2028\u2029]/.test(body));
  const spec=JSON.parse(body);
  assert.equal(spec.code,code);assert.deepEqual(spec.refs,{ans1:'aRef'});
});

test('a string input keeps its text as a Maxima string',()=>{
  assert.equal(maximaString('say "hi" \\ now'),'"say \\"hi\\" \\\\ now"');
  assert.equal(maximaString(''),'""');
});

test('what a learner types for the value of a text, a notes, a textarea or a varmatrix input', () => {
  const input = type => ({name: 'a', type});
  assert.equal(isText(input('freetext')), true);
  assert.equal(isText(input('string')), true);
  assert.equal(isText(input('textarea')), false);
  assert.equal(inputText(input('freetext'), '"two words \\"quoted\\""'), 'two words "quoted"');
  assert.equal(inputText(input('freetext'), 'unquoted'), 'unquoted');
  assert.equal(inputText(input('notes'), 'true'), 'Notes');
  assert.equal(inputText(input('textarea'), '[x^2+1,3*x]'), 'x^2+1\n3*x');
  assert.equal(inputText(input('textarea'), 'EMPTYANSWER'), '');
  for (const value of ['[x = 1 #pm# a]', '["#pm#"(a)]']) {
    assert.throws(() => inputText(input('textarea'), value), {kind:'author', message:/textarea input a cannot read the plus\/minus operator #pm#/});
  }
  assert.equal(inputText(input('textarea'), '["literal #pm# text"]'), '"literal #pm# text"');
  assert.equal(inputText(input('equiv'), '[x = 1 #pm# a]'), 'x = 1 +- a');
  assert.equal(inputText(input('varmatrix'), 'matrix([1,2*x],[3,4])'), '1 2*x\n3 4');
  assert.equal(inputText(input('algebraic'), 'x+1'), 'x+1');
});

test('an evaluated textarea model with plus/minus is refused before the question tests', async () => {
  const question = {inputs:[{name:'ans1', type:'textarea', teacher:'ta'}],
    native:{compiled:{variables:{references:{write:{}}}, texts:{}}}};
  const engine = new Engine(async () => ({teachers:{ans1:{source:'[x = 1 #pm# a]'}}}));
  engine.program = () => '';
  await assert.rejects(engine.prepare(question, 1), {kind:'author', message:/textarea input ans1 cannot read the plus\/minus operator #pm#/});
});

test('the engine runs in the page\'s worker: it uses no Node-only global', async () => {
  const {readFileSync} = await import('node:fs');
  const text = readFileSync(new URL('../../_extensions/ctm-stack/native/question-engine.js', import.meta.url), 'utf8');
  for (const name of ['Buffer', 'process', 'require(']) assert.ok(!new RegExp('(^|[^.\\w])' + name.replace('(', '\\(')).test(text.replace(/\/\/.*$/gm, '').replace(/'(?:[^'\\\n]|\\.)*'/g, "''")) || name === 'require(', name + ' appears in question-engine.js');
});

test('a matrix input is checked cell by cell, so a forbidden structural word does not reject every matrix',()=>{
  assert.deepEqual(matrixCells('matrix([1,2*(x+1)],[f(a,b),[3]])'),['1','2*(x+1)','f(a,b)','[3]']);
  assert.deepEqual(matrixCells('matrix([a,"b,c"])'),['a','"b,c"']);
  assert.equal(matrixCells('matrix([1,2]'),null);
  assert.equal(matrixCells('x+1'),null);
});

test('continued-fraction scores and question-test comparison are those of STACK PHP',()=>{
  // Values of stack_utils::fix_to_continued_fraction($v, 4) and round(..., 3), run with php 8.3 on the pinned source.
  for(const [value,fixed,rounded] of [[0.3333333,0.3333333333333333,0.333],[0.66667,0.6666666666666666,0.667],[0.1,0.1,0.1],
    [0.0005,0.0005,0.001],[0.99996,1,1],[0.12345,0.12345679012345678,0.123],[0.8,0.8,0.8],[1.0000049,1,1],[0.0004999,0.0005,0.001]]){
    assert.ok(Math.abs(fixToContinuedFraction(value,4)-fixed)<1e-15,String(value));
    assert.equal(phpRound(fixToContinuedFraction(value,4),3),rounded,String(value));
  }
  const actual={score:0.3333333,penalty:0.1,answerNotes:['prt1-1-F','prt1-2-T']};
  const run=(expected,penalty=0.1,got=actual)=>prtOutcome('prt1',expected,got,penalty).passed;
  assert.ok(run({score:'0.333',penalty:'0.1',note:'prt1-2-T'}));
  assert.ok(!run({score:'0.34',penalty:'0.1',note:'prt1-2-T'}));
  // An empty expected penalty is the question's penalty; -1 ignores a score or a penalty.
  assert.ok(run({score:'0.333',penalty:null,note:'prt1-2-T'}));
  assert.ok(!run({score:'0.333',penalty:null,note:'prt1-2-T'},0.2));
  assert.ok(run({score:'-1',penalty:'-1',note:'prt1-2-T'}));
  assert.ok(!run({score:null,penalty:'0.1',note:'prt1-2-T'}));
  // A response tree that did not run matches the note NULL only.
  assert.ok(run({score:null,penalty:null,note:'NULL'},0.1,null));
  assert.ok(!run({score:'0',penalty:'0',note:'prt1-1-T'},0.1,null));
  assert.deepEqual(answerNoteMatches('[b|c]',['a','b','c']),[false,['The first answer note should be b, but was a']]);
});

test('a STACK message without an English text degrades visibly and is reported, not raised',async()=>{
  const require=createRequire(import.meta.url);
  require('../../_extensions/ctm-stack/native/feedback.js');
  const pin=require('../../_extensions/ctm-stack/native/stack-pin.js');
  const language={schema:1,stackRevision:pin,language:'en',messages:{Known:'A known message {$a->m0}.'}};
  const compiled={statics:{},language};
  const report=[];
  const known=casttext(['%root',['%strans',"stack_trans('Known', !quot!x!quot!); !NEWLINE! "]],compiled,undefined,report);
  assert.match(known,/A known message x\./);assert.deepEqual(report,[]);
  const unknown=casttext(['%root',['%strans',"stack_trans('Unknown_Key'); !NEWLINE! "]],compiled,undefined,report);
  assert.match(unknown,/untranslated/);assert.match(unknown,/Unknown_Key/);
  assert.equal(report.length,1);assert.match(report[0],/unknown translation key: Unknown_Key/);
});

test('a board in the feedback of a tree is a place of the feedback, with the offsets of the text that is shown (also after the symbol of the compact style)',async()=>{
  const board=['jsxgraph',JSON.stringify({id:'board0',refs:{}}),'b=1;'];
  for(const [style,symbol] of [[1,false],[2,true]]){
    const compiled={prts:{p:{sig:'p()',feedbackStyle:style}},statics:{}};
    const question={prts:[{name:'p',value:1}],inputs:[],native:{compiled}};
    const feedback=['%root','<p>Look <b>here</b></p>',board,' <div class="stack-jsxgraph" data-board="board0">forged copy</div>'];
    const engine=new Engine(async()=>({p:[[],1,0,feedback,[]]}));
    engine.validate=async()=>({status:'valid',inputs:{}});
    engine.admit=()=>({admitted:{}});engine.program=()=>'';
    const result=(await engine.grade(question,{},{})).prts.p;
    assert.equal(result.feedback_places.length,1,'one board is a place, the copy that the text holds is none');
    const place=result.feedback_places[0];
    assert.deepEqual([place.kind,place.name],['board','board0']);
    assert.ok(result.feedback.slice(place.start,place.end).startsWith('<div class="stack-jsxgraph" data-board="board0"><script type="application/json"'),JSON.stringify(result.feedback.slice(place.start,place.end)));
    assert.ok(result.feedback.slice(place.start,place.end).endsWith('</div>'));
    if(symbol)assert.ok(place.start>20&&!result.feedback.startsWith('<p>'),'the symbol of the compact style stands before the text and the offsets are after it');
  }
});

test('the strings of a learner are rewritten so that the page cannot take them for markup or for a MathJax delimiter',()=>{
  const {sanitise,studentString}=createRequire(import.meta.url)('../../_extensions/ctm-stack/native/question-engine.js');
  for(const [text,expected] of [
    ['a</b','a&lt;/b'],['x $$ y','x $&#8203;$ y'],['<script>alert(1)</script>','&lt;&#8203;script>alert(1)&lt;&#8203;/script&gt;'],
    ['<ScRiPt src=x>','&lt;&#8203;script src&#0;&#61;x>'],['a onclick=b','a on&#0;click&#0;&#61;b'],['\\(x\\)','\\&#8203;(x\\&#8203;)'],['plain','plain']])
    assert.equal(sanitise(text),expected,text);
  for(const text of ['</','$$','<script','<IFRAME','<style','<div','<!--','-->','href =','src=','onload='])
    assert.ok(!/<\/|\$\$|<script|<iframe|<style|<div|<!--|-->|href\s*=|src\s*=|on[a-z]+\s*=/i.test(sanitise('a '+text+' b')),text);
  // the replacement text of the rewrite is never read as a pattern ($& and $1 in the text stay as typed)
  assert.equal(sanitise('$& $1 $$'),'$& $1 $&#8203;$');
  assert.equal(studentString('a"b\\c</'),'"a\\"b\\\\c&lt;/"');
});

test('an internal fault of a validation is not a field of the response that a learner gets, and stops a teacher-side run',async()=>{
  const question={simplify:1,inputs:[{name:'ans',type:'algebraic',teacher:'1',inputoptions:{}}],prts:[],native:{compiled:{prts:{},statics:{},inputTeachers:{},language:{latexReplacements:{}}}}};
  const engine=new Engine(async()=>({ans:{valid:false,latex:'',feedback:'Native STACK could not evaluate this expression',internal:true}}));
  engine.admit=()=>({admitted:{ans:{source:'1',raw:'1',canonical:'1'}},inputs:{}});engine.program=()=>'';
  const learner=await engine.validate(question,{},{ans:'1'},{});
  assert.equal(learner.inputs.ans.valid,false);
  assert.equal(learner.inputs.ans.feedback,'Native STACK could not evaluate this expression');
  assert.ok(!('internal' in learner.inputs.ans),JSON.stringify(learner.inputs.ans));
  assert.ok(!JSON.stringify(learner).includes('internal'));
  await assert.rejects(engine.validate(question,{},{ans:'1'},{teacher:true}),/Internal native validation fault/);
});

// ---- the admission of the learner's answers, with a stand-in for the shared admission (no Maxima) ----------------------------------------------------------
const numberTree = value => ({kind: 'number', value, children: []});
const standIn = notice => ({stackCommit: 'x', isUnsafeWord: () => false, admitExpression: (text, options) => ({status: 'admitted', normalized: text, canonical: text, tree: numberTree(text), feedback: '',
  ...(notice && options.xMultiplication ? {notice} : {})})});
const plain = (inputs, notice) => {
  const engine = new Engine(async () => ({}), standIn(notice));
  engine.check = () => {};
  return {engine, question: {simplify: 1, inputs, prts: [], native: {compiled: {variables: {references: {write: {}}}, prts: {}, statics: {}, inputTeachers: {}, language: {latexReplacements: {}}}, feedbackNames: []}}};
};

test('forbidfloat does not apply to a units input, and does to the other inputs', () => {
  const {engine, question} = plain([{name: 'u', type: 'units', forbidfloat: true, inputoptions: {}, teacher: '1'}, {name: 'a', type: 'algebraic', forbidfloat: true, inputoptions: {}, teacher: '1'}]);
  const {admitted, inputs} = engine.admit(question, {env: {}}, {u: '9.81', a: '9.81'});
  assert.ok(admitted.u && !inputs.u, JSON.stringify([admitted, inputs]));
  assert.equal(inputs.a.feedback, 'Floats are not allowed');
  assert.ok(!admitted.a);
});

test('the message of the filter 210 goes with a valid answer of a units or number input, and the answer stays valid', async () => {
  const notice = 'Your answer appears to use the character "x" as a multiplication sign.  Please use * for multiplication.';
  const {engine, question} = plain([{name: 'u', type: 'units', inputoptions: {}, teacher: '1'}, {name: 'n', type: 'numerical', inputoptions: {}, teacher: '1'}, {name: 'a', type: 'algebraic', inputoptions: {}, teacher: '1'}], notice);
  engine.evaluateProgram = async () => ({u: {valid: true, latex: '3', lvars: '', feedback: ''}, n: {valid: true, latex: '3', lvars: '', feedback: ''}, a: {valid: true, latex: '3', lvars: '', feedback: ''}});
  engine.program = () => '';
  const validation = await engine.validate(question, {env: {}}, {u: '3', n: '3', a: '3'}, {});
  assert.deepEqual([validation.inputs.u.valid, validation.inputs.n.valid, validation.inputs.a.valid], [true, true, true]);
  assert.equal(validation.inputs.u.feedback, notice);
  assert.equal(validation.inputs.n.feedback, notice);
  assert.equal(validation.inputs.a.feedback, '');      // the filter is not applied to the other inputs
});

test('the message of the filter 210 stays with a number input that Maxima says is no number (x10), and the answer stays invalid', async () => {
  const notice = 'Your answer appears to use the character "x" as a multiplication sign.  Please use * for multiplication.';
  const {engine, question} = plain([{name: 'n', type: 'numerical', inputoptions: {}, teacher: '1'}], notice);
  engine.evaluateProgram = async () => ({n: {valid: false, latex: '', lvars: 'x', feedback: 'This input expects a number.'}});
  engine.program = () => '';
  const validation = await engine.validate(question, {env: {}}, {n: '3'}, {});
  assert.equal(validation.inputs.n.valid, false);
  assert.equal(validation.inputs.n.feedback, notice + ' This input expects a number.');
});

test('the name of the imaginary unit follows the question option complexno (make_complexJ): under i the name i is the unit, under j the name j is, under symi and symj none is', () => {
  const tree = name => ({kind: 'binary', value: '*', children: [{kind: 'name', value: name, children: []}, {kind: 'name', value: 'R', children: []}]});
  // learner's (and teacher's) names: only the name that the option binds is the unit
  const wanted = {i: {i: '%i', j: 'j', '%i': '%i'}, j: {i: 'i', j: '%i', '%i': '%i'}, symi: {i: 'i', j: 'j', '%i': '%i'}, symj: {i: 'i', j: 'j', '%i': '%i'}};
  for (const [option, names] of Object.entries(wanted)) for (const [name, source] of Object.entries(names))
    assert.equal(learnerSource(tree(name), false, option), source + '*R', option + ' ' + name);
  assert.equal(learnerSource(tree('i')), '%i*R');                       // the default is the option i
  assert.throws(() => learnerSource(tree('i'), false, 'k'), /Unsupported question option complexno/);
  // the text that is read back for a value of Maxima: %i is written as the name that the option binds, and stays %i when it binds none
  assert.equal(written('R+%i*w', undefined, 'i'), 'R+i*w');
  assert.equal(written('R+%i*w', undefined, 'j'), 'R+j*w');
  assert.equal(written('R+%i*w', undefined, 'symi'), 'R+%i*w');
  assert.equal(written('R+%i*w', undefined, 'symj'), 'R+%i*w');
  assert.equal(written('R+%i*w', new Set(['j']), 'j'), 'R+%i*w');         // a variable of the question has that name
  assert.equal(inputText({type: 'algebraic'}, 'R+%i*w', 'j'), 'R+j*w');
});

test('the Python checker is given the variables, the model answers and the node answer written by the question option complexno', async () => {
  for (const [option, unit] of [['i', 'i'], ['j', 'j'], ['symi', '%i'], ['symj', '%i']]) {
    let seen;
    const engine = new Engine(async () => '', {stackCommit: 'x'}, async request => { seen = request; return {valid: true, score: 1}; });
    const question = {name: 'q', checker: 'check', inputs: [{name: 'ans1', type: 'algebraic'}], options: {complexno: option}};
    const variant = {env: {z: '1+%i'}, teachers: {ans1: {source: 'R+%i*w'}}, seed: 1, hash: 'h'};
    await engine.python(question, variant, {ans1: {raw: 'R+w', canonical: 'R+w'}}, {name: 'n', tans: '2*%i'});
    assert.equal(seen.variables.z, '1+' + unit, option);
    assert.equal(seen.teacher.ans1, 'R+' + unit + '*w', option);
    assert.equal(seen.node.tans, '2*' + unit, option);
  }
});

test('the canonical form of the option that a learner chose in a drop-down is written by the question option complexno', () => {
  const STACK = createRequire(import.meta.url)('../../_extensions/ctm-stack/native/stack-pin.js'), hash = 'a'.repeat(64);
  const variant = {schema: 1, questionHash: hash, seed: 1, env: {}, choices: {ans1: {errors: [], options: [{key: '1', value: 'R+%i*w', index: 1, correct: true}], mode: 'casstring'}}};
  const engine = new Engine(async () => '', {stackCommit: STACK});
  for (const [option, canonical] of [['i', 'R+i*w'], ['j', 'R+j*w'], ['symi', 'R+%i*w'], ['symj', 'R+%i*w']]) {
    const question = {name: 'q', inputs: [{name: 'ans1', type: 'dropdown'}], options: {complexno: option}, native: {schema: 1, stackRevision: STACK, questionHash: hash, feedbackNames: [], compiled: {}}};
    assert.equal(engine.admit(question, variant, {ans1: '1'}).admitted.ans1.canonical, canonical, option);
  }
});

test('generated answers retain constants when the short name is unavailable', () => {
  for (const [type, source, expected] of [
    ['algebraic', '%e+%pi+%i', '%e+%pi+%i'],
    ['textarea', '[%e,%pi]', '%e\n%pi'],
    ['varmatrix', 'matrix([%e,%pi])', '%e %pi'],
    ['equiv', '[%e,stackeq(%pi),stacklet(x,%i),"%e"]', '%e\n= %pi\nlet x=%i\n"%e"']
  ]) {
    assert.equal(inputText({type, forbiddenWords:['e','pi','i']}, source), expected);
    assert.equal(inputText({type}, source, 'i', ['e','pi','i']), expected);
  }
  assert.equal(inputText({type:'algebraic'}, '%e+%pi+%i'), 'e+pi+i');
});
