// SPDX-License-Identifier: AGPL-3.0-or-later
import assert from 'node:assert/strict';
import {test} from 'node:test';
import {readFileSync} from 'node:fs';
import {compileIR} from '../../_extensions/ctm-stack/native/author-compiler.mjs';

function question(text, variables='x:1;') {
  return {variables, inputs: [], prts: [], qtests: [], questiontext: text,
    generalfeedback: '', specificfeedback: '', questionnote: ''};
}

function withTree(variables, feedbackvariables) {
  const model=question('{@a@}',variables);
  model.inputs=[{name:'ans',type:'algebraic',teacher:'a'}];
  model.prts=[{name:'prt1',autosimplify:true,feedbackvariables,nodes:[{name:'0',test:'AlgEquiv',student:'ans',teacher:'a',options:'',true:{},false:{}}]}];
  return model;
}

test('the base ten spellings compile as lg calls and leave strings intact', () => {
  const compiled=compileIR(question('', 'a:log10(log_10(pi)); b:"log10(x)";'));
  assert.ok(compiled.variables.statement.includes('lg((%_C(lg),lg(%pi,10)),10)'));
  assert.ok(compiled.variables.statement.includes('"log10(x)"'));
  for(const call of ['log10()', 'log_10(1,2)']){
    assert.throws(()=>compileIR(question('', 'a:'+call+';')),/needs one argument/);
  }
});

test('literal upstream markers cannot collide with compiler static strings', () => {
  const source='A sufficiently long static prefix {@x@} literal //CT2S0//';
  const compiled=compileIR(question(source));
  assert.ok(compiled.texts.questiontext.includes(' literal //CT2S0//'));
  assert.ok(Object.keys(compiled.statics).every(key=>!source.includes(key)));
  assert.ok(Object.keys(compiled.statics).every(key=>key.startsWith('//CTM_STATIC_')));
});

test('large exact author integers survive the JavaScript parser', () => {
  const value='90071992547409931234567890123456789';
  const compiled=compileIR(question('{@x@}', 'x:'+value+';'));
  assert.ok(compiled.variables.statement.includes(value));
});

test('absent feedback and question notes compile as empty strings', () => {
  const compiled=compileIR(question('Question {@x@}'));
  assert.equal(compiled.texts.generalfeedback,'""');
  assert.equal(compiled.texts.specificfeedback,'""');
  assert.equal(compiled.texts.questionnote,'""');
});

test('computed question-test inputs go through stack_dispvalue as STACK does', () => {
  const model=question('Question {@x@}');
  model.qtests=[{inputs:{ans:'17.50'}}];
  const compiled=compileIR(model);
  assert.ok(compiled.testInputs.includes('stack_dispvalue(ctm_tv)'));
  assert.ok(compiled.testInputs.includes('simp:false'));
  assert.ok(compiled.testInputs.includes('fpprintprec:12'));
  assert.ok(!compiled.testInputs.includes('unary_minus_sort'));
  model.qtests=[{inputs:{ans:'RAW:17.50'}}];
  assert.ok(compileIR(model).testInputs.includes('"17.50"'));
});

test('only the two XML permutation forms of question variables draw from the test state',()=>{
  const model=withTree('a:1;L:[1,2,3];S:x+y+z;','');
  const compiled=value=>compileIR({...model,qtests:[{inputs:{ans:value}}]}).testInputs;
  for(const value of ['random_permutation(L)','apply("+",random_permutation(args(S)))']){
    const code=compiled(value);
    assert.ok(code.includes('make_random_state(false)')&&code.includes('set_random_state(ctm_test_state)'));
    assert.ok(code.includes('random_permutation('));
    if(value.startsWith('apply'))assert.ok(code.includes('%_C(ctm_c)')&&code.includes('%_C(args)'));
    assert.equal(compiled('RAW:'+value),'[["stack_map",["ans",'+JSON.stringify(value)+']]]');
    assert.throws(()=>compileIR({...model,native_test_inputs:[{ans:{expression:value}}]}),/unsupported native author call random_permutation/);
  }
  // Unsupported or malformed test inputs still reach the learner parser as literal text.
  for(const value of ['random_permutation(ans)','random_permutation(missing)','random_permutation([1,2])',
    'random_permutation(L,L)','apply("*",random_permutation(args(S)))','apply("+",random_permutation(L))',
    'random_permutation(args(S))','rand(3)','random_subset(L,2)','map(random_permutation,[L])'])
    assert.equal(compiled(value),'[["stack_map",["ans",'+JSON.stringify(value)+']]]',value);
  assert.throws(()=>compileIR({...model,inputs:[{name:'ans',type:'algebraic',teacher:'random_permutation(L)'}]}),
    /unsupported native author call random_permutation/);
});

test('inline mathematics closes before the next expression', () => {
  for(const source of [String.raw`\({@x@}\) outside {@x@}`, '$ {@x@} $ outside {@x@}']) {
    const compiled=compileIR(question(source));
    assert.match(compiled.texts.questiontext,/ct2_latex\(_ct2_tmp,"",_ct2_simp\)/);
    assert.match(compiled.texts.questiontext,/ct2_latex\(_ct2_tmp,"i",_ct2_simp\)/);
  }
});

test('author execution and scope mutation fail closed', () => {
  for(const source of ['x:system("id");', 'x:load("evil");', 'x:kill(all);',
      'ctm_score:1;', 'x::1;', 'x:declare(y,integer);',
      'x:map(kill,[a]);', 'x:map(\'system,["id"]);', 'x:ctm_score;']) {
    assert.throws(()=>compileIR(question('{@x@}',source)),undefined,source);
  }
});

test('random callbacks are tracked for seeds and rejected in feedback',()=>{
  const compiled=compileIR(question('Question {@x@}','x:map(rand,[5,6]);'));
  assert.equal(compiled.variables.random,true);
  const model=question('Question {@x@}');
  model.prts=[{name:'p',feedbackvariables:'r:map(rand,[5]);',nodes:[]}];
  assert.throws(()=>compileIR(model),/random callbacks/);
});

test('strings cannot smuggle evaluator or random callbacks through pure calls',()=>{
  for(const source of ['a:subst("eval_string",sin,sin("2+3"));',
    'a:subst("parse_string",sin,sin("2+3"));',
    'a:subst("rand",sin,sin(5));','a:subst("random",sin,sin(5));',
    'a:map("eval_string",["2+3"]);','a:ev(1,parse_string);',
    'a:subst("unknown_function",sin,sin("2+3"));'])
    assert.throws(()=>compileIR(question('{@a@}',source)),/unsupported/);
});

test('function authority uses an explicit allowlist including every callback position',()=>{
  const lisp='"(progn (defun ctmx () 42) (ctmx))"';
  for(const source of [
    `s:[${lisp}];a:map(eval_string_lisp,s);`,
    `s:[${lisp},${lisp}];a:sort(s,eval_string_lisp);`,
    `a:map(?eval_string_lisp,[${lisp}]);`,
    `a:?eval_string_lisp(${lisp});`,
    `f:eval_string_lisp;a:map(f,[${lisp}]);`,
    `f:eval_string_lisp;a:f(${lisp});`,
    `f:[eval_string_lisp];a:map(first(f),[${lisp}]);`,
    `f:concat("eval_string","_lisp");a:map(f,[${lisp}]);`,
    `a:subst(eval_string_lisp,sin,sin(${lisp}));`,
    `a:map(subst,[[1,x,x]]);`,
    `a:ev(1,eval_string_lisp);`,
    `a:substinpart(eval_string_lisp,sin(${lisp}),0);`,
    `a:map(lambda([sin],map(sin,[${lisp}])),[eval_string_lisp]);`,
    `a:makelist(map(sin,[${lisp}]),sin,[eval_string_lisp]);`,
    `a:'map(sin,[1]);`,
    `numer:eval_string_lisp;a:ev(${lisp},numer);`,
    `a:map(lambda([numer],ev(${lisp},numer)),[eval_string_lisp]);`,
  ])assert.throws(()=>compileIR(question('{@a@}',source)),undefined,source);
});

test('author calls follow the teacher security rule of the pinned security map', () => {
  for(const ok of ['a:binomial(5,2);','a:partfrac(1/(x^2-1),x);','a:trigexpand(sin(2*x));','a:is_prime_like(3);'])
    assert.doesNotThrow(()=>compileIR(question('{@a@}',ok)),ok);
  for(const bad of ['a:system("ls");','a:load("x");','a:kill(all);','a:batch("x");','a:declare(x,integer);','a:eval_string_lisp("1");'])
    assert.throws(()=>compileIR(question('{@a@}',bad)),/unsupported native author call|reserved/,bad);
});

test('texput is a statement of the variables with a name and a TeX text written out', () => {
  for(const ok of ['texput(deltax,"\\\\delta x");a:deltax;','texput(vx,"\\\\underline{\\\\mathbf{x}}");a:vx;'])
    assert.doesNotThrow(()=>compileIR(question('{@a@}',ok)),ok);
  const compiled=compileIR(question('{@a@}','texput(deltax,"\\\\delta x");a:deltax;'));
  // a context statement of the question variables is the program's `context`, which runs before the other statements (whatever its place in the text)
  assert.ok(compiled.variables.context.includes('texput(deltax,"\\\\delta x")')&&!compiled.variables.statement.includes('texput'),compiled.variables.context);
  const late=compileIR(question('{@a@}','a:deltax;texput(deltax,"\\\\delta x");'));
  assert.equal(late.variables.context.replace(/question\/variables\/\d+/,'#'),compiled.variables.context.replace(/question\/variables\/\d+/,'#'));
  assert.ok(!late.variables.statement.includes('texput')&&late.variables.statement.includes('a:deltax'),late.variables.statement);
  // in the feedback variables of a tree too
  assert.doesNotThrow(()=>compileIR(withTree('a:1;','texput(zz,"\\\\zeta");sa:zz;')));
  // anywhere else, with an operator form, a computed name or text, a function of TeX, or TeX that MathJax would act on, it is refused
  for(const bad of ['a:texput(deltax,"\\\\delta x");','texput(deltax,"\\\\delta x",infix);','texput(deltax,lambda([ex],"x"));','texput(deltax,sconcat("a","b"));',
    'texput("deltax","d");','texput(f(x),"d");','texput(1,"d");','texput(deltax);','texput(ctm_x,"d");',
    'texput(zz,"\\\\href{javascript:alert(1)}{x}");','texput(zz,"\\\\require{html}");','texput(zz,"\\\\def\\\\a{b}");','texput(zz,"\\\\style{color:red}{x}");',
    'f(x):=texput(x,"d");','a:map(texput,[a]);','texput(eval_string,"d");','texput(zz,"d"),simp;'])
    assert.throws(()=>compileIR(question('{@a@}',bad)),/texput|unsupported|reserved|forbid|refus|security|simp/i,bad);
});

test('stack_unit_si_declare is a statement of the variables with its name and one value written out',()=>{
  for(const ok of ['stack_unit_si_declare(true);a:3*m;','stack_unit_si_declare(false);a:1;','stack_unit_si_declare(true);\nstack_unit_si_declare(false);a:1;'])
    assert.doesNotThrow(()=>compileIR(question('{@a@}',ok)),ok);
  const compiled=compileIR(question('{@a@}','stack_unit_si_declare(true);a:3*m;'));
  assert.ok(compiled.variables.context.includes('stack_unit_si_declare(true)')&&!compiled.variables.statement.includes('stack_unit_si_declare'),compiled.variables.context);
  // where it stands in the text does not matter: the context statements run first, in their order
  const late=compileIR(question('{@a@}','a:3*m;stack_unit_si_declare(true);stack_unit_si_declare(false);'));
  assert.ok(late.variables.context.indexOf('stack_unit_si_declare(true)')<late.variables.context.indexOf('stack_unit_si_declare(false)'),late.variables.context);
  assert.ok(late.variables.statement.includes('a:3*m')&&!late.variables.statement.includes('stack_unit_si_declare'),late.variables.statement);
  assert.equal(compileIR(question('{@a@}','a:1;')).variables.context,null);
  // in the feedback variables of a tree a statement keeps its place (the tree's own block)
  assert.match(compileIR(withTree('a:1;','sa:3*m;stack_unit_si_declare(true);')).prts.prt1.feedbackStatement,/sa:3\*m.*stack_unit_si_declare\(true\)/s);
  // the same as a feedback variable of a response tree
  assert.doesNotThrow(()=>compileIR(withTree('a:1;','stack_unit_si_declare(true);sa:3*m;')));
  // a computed value, a name that is a value, a call that is not a statement, and the other forms are refused
  for(const bad of ['stack_unit_si_declare(1);','stack_unit_si_declare(not(false));','stack_unit_si_declare(x);','stack_unit_si_declare();','stack_unit_si_declare(true,false);',
    'stack_unit_si_declare("true");','a:stack_unit_si_declare(true);','f(x):=stack_unit_si_declare(true);','a:map(stack_unit_si_declare,[true]);','a:apply(stack_unit_si_declare,[true]);',
    'f:stack_unit_si_declare;','stack_unit_si_declare(true),simp;','a:[stack_unit_si_declare(true)];','if x>0 then stack_unit_si_declare(true);',
    'stack_unit_si_declare:0;','stack_unit_si_declare(true)+1;','block([x],stack_unit_si_declare(true));','stack_unit_si_declare(if true then true else false);'])
    assert.throws(()=>compileIR(question('{@a@}',bad)),/stack_unit_si_declare|unsupported|reserved|forbid|refus|security|simp|statement/i,bad);
  assert.throws(()=>compileIR(withTree('a:1;','a:stack_unit_si_declare(true);')),/stack_unit_si_declare|unsupported|reserved|forbid|refus|security/i);
});

test('texput refuses every control character: C0 (tab and newline included), DEL and C1',()=>{
  for(const code of [0,8,9,10,11,13,27,31,127,128,133,159])
    assert.throws(()=>compileIR(question('{@a@}','texput(zz,"a'+String.fromCharCode(code)+'b");a:zz;')),/control characters/,'U+'+code.toString(16));
  for(const code of [32,160,0x2028,0x00e9]) assert.doesNotThrow(()=>compileIR(question('{@a@}','texput(zz,"a'+String.fromCharCode(code)+'b");a:zz;')),'U+'+code.toString(16));
  assert.throws(()=>compileIR(question('{@a@}','texput(zz,"'+'a'.repeat(501)+'");a:zz;')),/500 characters/);
});

test('definers whose effect no program end resets are refused in teacher code', () => {
  for(const bad of ['infix("+++");','prefix("pp");','postfix("qq");','nary("rr");','matchfix("<<",">>");','nofix("tt");',
    'let(aa*bb,cc);','a:letsimp(aa*bb);','remlet(aa*bb);','defstruct(pt(xx,yy));','array(bb,5);','use_fast_arrays:true;',
    'a:newcontext(cc);','tellsimp(sin(1),2);','defrule(r1,aa,bb);','gradef(ff(x),2*x);','define_variable(vv,1,integer);','mode_declare(a,fixnum);'])
    assert.throws(()=>compileIR(question('{@a@}',bad)),/unsupported|reserved|forbid|refus|security/i,bad);
  // a hashed array that the program creates is allowed: the end of the program removes it (author-isolation.test.mjs)
  assert.doesNotThrow(()=>compileIR(question('{@a@}','b[1]:2;a:b[1];')));
});

test('arrays and orderings on names that the runtime defines are refused', () => {
  for(const bad of ['ATAlgEquiv[1]:5;','stackmap_get[1]:5;','simp[1]:5;','all_ops[1]:1;','stackjson_stringify[1]:1;','ALL_TRANSP[zz]:6;','function_inverse[zz]:5;',
    'sin[2]:1;','ATAlgEquiv[n]:=n;','ctm_a[1]:1;','orderless(ATAlgEquiv);','ordergreat(simp);','orderless(stackmap_get);'])
    assert.throws(()=>compileIR(question('{@a@}',bad)),/runtime defines|orders symbols|reserved|unsupported|refus|must not|function definition names/i,bad);
  for(const ok of ['zz[1]:5;a:zz[1];','zf[n]:=n^2;','ordergreat(zi,zj);','orderless(%i);'])
    assert.doesNotThrow(()=>compileIR(question('{@a@}',ok)),ok);
});

test('e and i are constants except inside the call that binds them', () => {
  const text=compileIR(question('{@a@}','b:e^x;c:subst(e=2,e^x);d:ev(i+1,i=3);g:i^2;')).variables.statement;
  assert.match(text,/b:%e\^x/,'e outside a binding is %e');
  assert.match(text,/ctm_eqs:e=2,ctm_expr:e\^x/,'e inside subst(e=2, ...) stays the symbol');
  assert.match(text,/ev\(%_E\(i\+1\),i ?= ?3\)/,'i inside ev(..., i=3) stays the symbol');
  assert.match(text,/g:%i\^2/,'i outside a binding is %i');
});

test('a missing statement separator is inserted where the parser stops, as STACK does', () => {
  for(const source of ['a:1\nb:2\nc:a+b','a:1 b:2','a:1+\n2\nb:3']){
    const compiled=compileIR(question('{@b@}',source));
    assert.ok(compiled.variables.statement.includes('b:'),source);
  }
  assert.ok(compileIR(question('{@b@}','a:1\nb:2')).variables.statement.split('_EC(').length===3);
  assert.throws(()=>compileIR(question('{@b@}','a:1 ) b:2')),/unsupported Maxima syntax/);
});

test('a trailing comment after the last statement needs no separator and is accepted, as in STACK', () => {
  assert.doesNotThrow(()=>compileIR(question('{@b@}','a:1\nb:2\n/* trailing comment */')));
  assert.doesNotThrow(()=>compileIR(question('{@a@}','a:1\n/* trailing comment */')));
});

test('function values, bound names and head builders are refused (function-valued arguments reach no forbidden symbol)', () => {
  for(const bad of ['a:every(eval_string,["1"]);','a:makelist(g("1"),g,[eval_string]);','a:every(kill,[all]);',
    'a:verbify("eval_string");','a:ev(psubst([f=eval_string],f("1")));',"a:sublist_indices([1],'eval_string);",'a:every(?print,[1]);'])
    assert.throws(()=>compileIR(question('{@a@}',bad)),undefined,bad);
  assert.ok(compileIR(question('{@a@}','a:binomial(5,2);')).variables.statement.includes('%_C(binomial)'));
  assert.ok(!compileIR(question('{@a@}',"a:'int(x,x);")).variables.statement.includes('%_C('));
});

test('function values, lambdas and bound names compile and are checked on the callee value at run time', () => {
  const lisp='"(progn (defun ctmx () 42) (ctmx))"';
  for(const [source,needle] of [
    ['f:lambda([x],x+1);a:map(f,[1]);','%_C(f)'],
    ['a:map(lambda([g],g("1")),[1]);','%_C(g)'],
    ['a:apply(sin,[1]);','apply(sin,[1])'],
    ['f(x):=x^2;a:f(3);','%_C(f)'],
    ['b:sin;a:b(0);','%_C(b)'],
    ['a:assume(x>0);','%_C(assume)'],
    ['h(n):=(assume(n>0),n);a:h(x);','%_C(h)'],
    ['f:sconcat("eval_string","_lisp");a:map(f,['+lisp+']);','%_C(f)'],
  ]){
    const compiled=compileIR(question('{@a@}',source));
    assert.ok(compiled.variables.statement.includes(needle),source+' -> '+compiled.variables.statement);
  }
  // A function name given literally as the callee is refused at build as well.
  for(const bad of ['a:map("eval_string",["1"]);',"a:apply('eval_string,[\"1\"]);",'f:["eval_string_lisp"];a:map(first(f),['+lisp+']);'])
    assert.throws(()=>compileIR(question('{@a@}',bad)),undefined,bad);
});

test('defined functions are listed for the one local(...) of their block, not declared inside the statement', () => {
  const compiled=compileIR(question('{@a@}','f(x):=x^2;g(y):=y+1;a:f(g(3));'));
  assert.deepEqual(compiled.variables.functions,['f','g']);
  assert.ok(!compiled.variables.statement.includes('local('),compiled.variables.statement);
  // The response tree function declares the functions of its feedback variables.
  const prt=compileIR(withTree('a:1;','h(n):=n+1;sa:h(ans);')).prts.prt1;
  assert.deepEqual(prt.feedbackFunctions,['h']);
  assert.ok(!prt.feedbackStatement.includes('local('),prt.feedbackStatement);
});

test('the review snapshot tolerates feedback variables that need the value of an input', () => {
  const compiled=compileIR(withTree('a:1;','sa:first(ans);'));
  // A statement of the feedback variables that fails is recorded and the tree goes on: no final check of the errors.
  assert.ok(compiled.prts.prt1.feedbackStatement.includes('_EC(errcatch('));
  assert.ok(!compiled.prts.prt1.feedbackStatement.includes('native author definitions failed'));
  assert.ok(!compiled.grading.includes('native author definitions failed'),compiled.grading);
});

test('names are normalised before any security decision, and written names must be ordinary symbols', () => {
  for(const bad of ['a:every(ℯval_string,["1"]);','a:every(\'ℯval_string,["1"]);','a:ℯval_string("1");','a:some(ℯval_string,["1"]);','a:makelist(g("1"),g,[ℯval_string]);','a:every(ⅇval_string,[1]);','a:ℓisp(1);',
    'FORBIDDEN_SYMBOLS_SET:{};','values:1;','functions:1;','stardisp:true;','ratprint:false;','%ERR:1;','a:block([FORBIDDEN_SYMBOLS_SET:1],1);','a:map(lambda([values],1),[1]);'])
    assert.throws(()=>compileIR(question('{@a@}',bad)),undefined,bad);
  assert.doesNotThrow(()=>compileIR(question('{@ta@}','ta:1;sa:2;')));
  assert.doesNotThrow(()=>compileIR(question('{@a@}','a:ev(at(x+1,x=1));')));
  assert.doesNotThrow(()=>compileIR(question('{@a@}','a:plot(x,[x,0,1],[box,false]);')));
  assert.throws(()=>compileIR(question('{@a@}','a:plot(x,[x,0,1],[kill,false]);')));
  assert.throws(()=>compileIR(question('{@a@}','a:ev(at(f("1"),f=eval_string));')));
});

test('ordinary strings remain data in variables, answers, labels and lambda collections',()=>{
  for(const label of ['none','red','true','real','all','max','e','eval_string','eval_string_lisp']){
    const source=`s:["${label}"];a:map(lambda([t],t),s);b:subst("${label}",x,x);c:ev("${label}");`;
    const compiled=compileIR(question('{@a@}',source));
    assert.ok(compiled.variables.statement.includes('"'+label+'"'),label);
  }
  const model=question('Question {@"red"@}');model.inputs=[{name:'ans',teacher:'"none"'}];
  assert.equal(compileIR(model).inputTeachers.ans,'"none"');
});

function board(params, code='var b = JXG.JSXGraph.initBoard(divid); stack_jxg.bind_point(aRef, b.create("point",[0,0]));', type='algebraic') {
  const model = question('[[jsxgraph ' + params + ']]\n' + code + '\n[[/jsxgraph]] Q');
  model.inputs = [{name: 'ans1', type, teacher: '[0,0]'}];
  return model;
}

test('a JSXGraph block compiles to data, with its input binding and code', () => {
  const compiled = compileIR(board("input-ref-ans1='aRef' width='300px' height='200px'"));
  const text = compiled.texts.questiontext;
  assert.ok(text.includes('"jsxgraph"'));
  assert.ok(text.includes('aRef') && text.includes('300px') && text.includes('200px'));
  assert.ok(JSON.stringify(compiled).includes('stack_jxg.bind_point'));
});

test('a JSXGraph block can be bound to a string input', () => {
  assert.ok(compileIR(board("input-ref-ans1='aRef'", 'x', 'string')).texts.questiontext.includes('"jsxgraph"'));
});

test('JSXGraph blocks outside the supported subset fail with a precise reason', () => {
  const reasons = [
    ["input-ref-ans1='aRef' version='1.4.0'", undefined, /version parameter is outside the supported subset/],
    ["input-ref-ans1='aRef' overridejs='x'", undefined, /overridejs/],
    ["input-ref-ans2='aRef'", undefined, /names an input that this question does not have/],
    ["input-ref-ans1='aRef' width='wide'", undefined, /width needs a number and a CSS unit/],
    ["input-ref-ans1='aRef' bogus='1'", undefined, /unknown parameter bogus/],
    ["input-ref-ans1='stack_jxg'", undefined, /must name a new JavaScript variable/],
    ["input-ref-ans1='aRef'", 'import x from "y";', /ES module imports/],
    ["input-ref-ans1='aRef'", 'board.create("text",[0,0,"$x$"]); MathJax.typeset();', /MathJax/],
    ["input-ref-ans1='aRef'", 'stack_js.request_access_to_input(aRef); stack_js.get_iframe_id(1);', /stack_js\.get_iframe_id is not supported/],
    ["input-ref-ans1='aRef'", 'var a = {@x@};', /use \{#\.\.\.#\}/],
  ];
  for (const [params, code, pattern] of reasons) {
    assert.throws(() => compileIR(board(params, code)), pattern, params + ' ' + code);
  }
});

test('a JSXGraph block is allowed where the page shows text: question text, feedback of every kind and node feedback', () => {
  const code = '[[jsxgraph input-ref-ans1="aRef"]]var a = aRef;[[/jsxgraph]]';
  for (const field of ['generalfeedback', 'specificfeedback']) {
    const model = board("input-ref-ans1='aRef'");
    model[field] = code;
    const compiled = compileIR(model);
    assert.ok(compiled.texts[field].includes('"jsxgraph"'), field);
    assert.equal(compiled.boards, 2, field);
  }
  const model = board("input-ref-ans1='aRef'");
  model.prts = [{name: 'prt1', autosimplify: true, feedbackvariables: '', nodes: [{name: '0', test: 'AlgEquiv', student: 'ans1', teacher: '[0,0]',
    options: '', true: {feedback: code}, false: {feedback: code}}]}];
  const compiled = compileIR(model);
  assert.equal(compiled.boards, 3);
  assert.ok(JSON.stringify(compiled.prts).includes('jsxgraph'));
  // A board in the question text alone, or none, leaves the key out (the compiled text of other questions is unchanged).
  assert.equal(compileIR(question('{@x@}')).boards, undefined);
  // The binding is checked where the board is: an input that the question does not have.
  const bad = board("input-ref-ans1='aRef'");
  bad.generalfeedback = '[[jsxgraph input-ref-nope="aRef"]]var a = 1;[[/jsxgraph]]';
  assert.throws(() => compileIR(bad), /names an input that this question does not have/);
});

test('a JSXGraph block is refused in the question note and in an input hint', () => {
  const model = board("input-ref-ans1='aRef'");
  model.questionnote = '[[jsxgraph]]var a = 1;[[/jsxgraph]]';
  assert.throws(() => compileIR(model), /not in the question note or an input hint/);
  const hinted = board("input-ref-ans1='aRef'");
  hinted.inputs[0].syntaxhint = '[[jsxgraph]]var a = 1;[[/jsxgraph]]';
  assert.throws(() => compileIR(hinted), /not in the question note or an input hint/);
});

test('an escape block shows the text of a block without making one', () => {
  const compiled = compileIR(question('[[escape value="[[jsxgraph]]"/]]'));
  assert.ok(!compiled.texts.questiontext.includes('"jsxgraph"'));
});

test('a quote refuses calls that evaluate or build code, at any depth', () => {
  const gadget='map(op(at(f(1),f=sconcat("eval_","string"))),["x"])';
  for (const text of [`ta:'(${gadget});`, `ta:'((${gadget}));`, `ta:'([${gadget}]);`, `ta:'('(${gadget}));`, `ta:[1,'(${gadget})];`,
    `f:lambda([x],'(${gadget}));`, `ta:'(block([simp:true],${gadget}));`, `ta:'(op(at(f(1),f=sconcat("eval_","string"))));`])
    assert.throws(() => compileIR(question('{@ta@}', text)), /quoted executable syntax/, text);
  // The idioms of the library stay: a noun form with ev(...,simp) or a held sum.
  for (const text of ["n:3;wrongbase:['int(x^ev((n-1),simp),x)=1];", "ta:'(ev(1+1,numer,simp));", "ta:'sum(k,k,1,n);", "ta:'diff(x^2,x);"])
    assert.doesNotThrow(() => compileIR(question('{@x@}', text)), text);
  assert.doesNotThrow(() => compileIR(question('{@x@}', "n:3;ta3:'sum(ak,k,1,n)+ev(ak,k=n+1);")));
  for (const text of ["ta:'(ev(x,f=eval_string));", "ta:'(ev(x,eval_string));", "x:\"eval_string\";ta:'(ev(f(\"1\"),f=x));", "ta:'(ev(f(\"1\"),f=\"eval_string\"));"])
    assert.throws(() => compileIR(question('{@ta@}', text)), /quoted executable syntax|function-valued symbol/, text);
});

test('castext() in question variables is refused, not left as an unevaluated call', () => {
  assert.throws(() => compileIR(question('{@a@}', 'a:castext("one {@x@}");')), /castext\(\) in question or feedback variables/);
  assert.throws(() => compileIR(question('{@ta@}', 'ta:[[1,true,castext("one {@x@}")],[2,false]];')), /castext\(\)/);
});

test('a CASText expression takes evaluation flags and a simp write, and refuses what would write outside the question block', () => {
  const flagged=compileIR(question('{@x+1, simp@}')).texts.questiontext;
  assert.ok(flagged.includes('_ct2_simp') && /ev\(/.test(flagged), flagged);
  const write=compileIR(question('{@(simp:false, x+1)@}')).texts.questiontext;
  assert.ok(write.includes('_ct2_simp'), 'a write to simp is restored after the expression');
  for (const hostile of ['{@x, eval_string("1")@}', '{@f(x):=x@}', '{@castext@}', '{@map(castext,[x])@}', '{@x+1, simp, numer, ev(1,"a")@}']) {
    assert.throws(() => compileIR(question(hostile)), undefined, hostile);
  }
});

test('fact sheets, lang, hint and todo blocks compile to static text', () => {
  const compiled=compileIR(question('[[facts:alg_indices]] [[lang code="en"]]Hi[[/lang]][[lang code="fi"]]Moi[[/lang]] [[hint title="T"]]body[[/hint]] [[todo]]x[[/todo]]'));
  const text=compiled.texts.questiontext+Object.values(compiled.statics).join('');
  assert.ok(text.includes('factsheet') && text.includes('Hi') && !text.includes('Moi') && text.includes('stack-hint') && text.includes('stack_todo'), text);
  assert.throws(() => compileIR(question('[[facts:nonexistent_sheet]]')));
});

test('a flag that a program also assigns stays a bare flag name', () => {
  // ev(x,simp) with simp:false still simplifies: the flag is a property of the name, so it is not evaluated (not wrapped in ctm_bindcheck).
  const compiled = compileIR(question('{@ev(a/b, simp)@}', 'simp:true;a:4;b:6;simp:false;'));
  const text = compiled.variables.statement + compiled.texts.questiontext;
  assert.ok(/ev\(%_E\([^)]*\),simp\)/.test(text) && !/ctm_bindcheck\(simp\)/.test(text), text);
  const other = compileIR(question('{@ev(a/b, f)@}', 'f:[a=1];a:4;b:6;')).texts.questiontext + compileIR(question('{@ev(a/b, f)@}', 'f:[a=1];a:4;b:6;')).variables.statement;
  assert.ok(/ctm_bindcheck\(f\)/.test(other), 'a variable that holds equations is still checked when it is read');
});

test('not, and and or evaluate in the teacher variables and are logic nouns only in the operands of an answer test', () => {
  const model=withTree('a:true;b:sublist([true,false],lambda([e],not(e)));c:a and b;', '');
  model.prts[0].nodes[0].student='ans and a';
  const compiled=compileIR(model);
  assert.ok(!/noun(and|not|or)/.test(compiled.variables.statement), compiled.variables.statement);
  assert.ok(JSON.stringify(compiled.prts).includes('nounand'), 'at_general_cas.class.php:120-125 nounifies the operands of a test');
});

test('an evaluation flag keeps its value; a value that would run code is refused', () => {
  const text = source => compileIR(question(source, 'a:1;x:2;')).texts.questiontext;
  assert.ok(text('{@x+1, simp=false@}').includes('simp=false') && !text('{@x+1, simp=false@}').includes('simp=true'), 'simp=false must not become true');
  assert.ok(text('{@x+1, numer=1@}').includes('numer=1'));
  assert.ok(text('{@x+1, simp=-2@}').includes('simp=-2'));
  assert.ok(/simp="x"/.test(text('{@x+1, simp="x"@}')));
  assert.ok(/ctm_bindcheck|%_C\(ctm_v\)/.test(text('{@x+1, simp=a@}')), 'a variable value is checked when it is read');
  for (const hostile of ['{@x+1, simp=eval_string("1")@}', '{@x+1, simp=3+4@}', '{@x+1, simp=map(castext,[1])@}', '{@x+1, simp=[1]@}', '{@x+1, simp=lambda([u],u)@}'])
    assert.throws(() => compileIR(question(hostile, 'a:1;x:2;')), /an evaluation flag takes a truth value, a number, a string or a variable/, hostile);
});

test('TeX that writes into the page, loads code or defines a macro of the page is refused in a question text; the ordinary commands are not', () => {
  // The page neutralises the same commands in every text that it typesets (ctm-stack.js, UNSAFE_TEX); the build refuses what it can see.
  const refused = ['href{javascript:alert(1)}{x}', 'url{x}', 'cssId{a}{x}', 'class{a}{x}', 'style{color:red}{x}', 'unicode{x41}', 'data{a=b}{x}', 'mmlToken{mi}{x}', 'csname href\\endcsname', 'bbox[red]{x}', 'htmlClass{a}{x}',
    'require{html}', 'require{mhchem}', 'require{ams}', 'Require{x}', 'def\\pi{x}', 'gdef\\pi{x}', 'edef\\pi{x}', 'xdef\\pi{x}', 'let\\pi\\alpha', 'futurelet\\a\\b\\c', 'global\\def\\pi{x}', 'newcommand{\\pi}{x}', 'renewcommand{\\pi}{x}', 'providecommand{\\pi}{x}',
    'DeclareMathOperator{\\pi}{x}', 'newenvironment{a}{b}{c}', 'renewenvironment{a}{b}{c}', 'newcolumntype{a}{b}', 'Newextarrow{\\a}{1,2}{3}', 'setOptions[tex]{tags=all}', 'begingroup', 'endgroup',
    // mathtools, color and the tag forms: they define a delimiter, a colour, a tag form or an option that MathJax keeps for every later formula of the page
    'DeclarePairedDelimiter{\\a}{(}{)}', 'DeclarePairedDelimiterX{\\a}[1]{(}{)}{#1}', 'DeclarePairedDelimiterXPP{\\a}[1]{}{(}{)}{}{#1}', 'DeclarePairedDelimiters{\\a}{(}{)}',
    'newtagform{a}[]{(}{)}', 'renewtagform{a}[]{(}{)}', 'usetagform{a}', 'mathtoolsset{centercolon=true}', 'newgathered{a}{b}{c}{d}', 'renewgathered{a}{b}{c}{d}',
    'definecolor{red}{RGB}{0,128,0}', 'colorlet{a}{red}'];
  for (const command of refused) {
    for (const wrap of [text => '\\(\\' + text + '\\)', text => '$$\\' + text + '$$', text => '\\[\\' + text + '\\]'])
      assert.throws(() => compileIR(question(wrap(command))), /writes the TeX command/, command);
  }
  // Words that start like a refused command, and the commands that are ordinary, are not.
  for (const fine of ['\\left(x\\right)', '\\deg x', '\\det A', '\\defined', '\\letter', '\\globally', '\\classical', '\\datum', '\\urlx', '\\styles',
    '\\requirement', '\\newtag', '\\definite', '\\mathrm{d}x', '\\frac{1}{2}', '\\text{def}', '\\newline', '\\begin{matrix}1\\end{matrix}'])
    assert.doesNotThrow(() => compileIR(question('\\(' + fine + '\\)')), fine);
  // Every name that scripts/mathjax-defining-macros.mjs found in MathJax 3 and 4 is refused too (the list is generated from the packages, see the script).
  const generated = JSON.parse(readFileSync(new URL('../../scripts/mathjax-defining-macros.json', import.meta.url), 'utf8'));
  assert.ok(generated.defining.length >= 20 && generated.mathjax.length === 2, JSON.stringify(generated.mathjax));
  for (const name of generated.defining)
    assert.throws(() => compileIR(question('\\(\\' + name + '\\)')), /writes the TeX command/, name);
  // Also in the text of a feedback.
  const model = question('ok');
  model.inputs = [{name: 'ans', type: 'algebraic', teacher: 'a'}];
  model.generalfeedback = '\\(\\def\\pi{x}\\)';
  assert.throws(() => compileIR(model), /writes the TeX command/);
});

test('the walk across the blocks of a text keeps only a command that is open at the end of the text, which holds while no defining environment is refused', () => {
  // unsafeAcross (author-compiler.mjs) keeps, of the text written so far, a backslash and the letters after it, at the end. That is all that UNSAFE_TEX can still extend when it
  // holds no `\begin{environment}` alternative. Add a defining environment (scripts/mathjax-defining-macros.mjs finds one, DEFINING_ENVIRONMENTS is not empty) and the state must hold
  // the text from `\begin` too: revisit `rest` in unsafeAcross first, then change this test.
  const generated = JSON.parse(readFileSync(new URL('../../scripts/mathjax-defining-macros.json', import.meta.url), 'utf8'));
  assert.deepEqual(generated.definingEnvironments, [], 'a defining environment: revisit rest() in unsafeAcross');
  const source = readFileSync(new URL('../../_extensions/ctm-stack/native/author-compiler.mjs', import.meta.url), 'utf8');
  assert.match(source, /^const DEFINING_ENVIRONMENTS = "";$/m, 'a defining environment: revisit rest() in unsafeAcross');
});

test('a units question with a variable that has the name of a unit gets a warning of the build and nothing else',async()=>{
  const {unitNameWarnings}=await import('../../_extensions/ctm-stack/native/compile-question.mjs');
  const units={inputs:[{type:'units'}],prts:[],native:{compiled:{variables:{names:['m','kPa','a','ta','Hz','zz','mol','ms','x','Q']}},feedbackNames:['s','t1','K','kg']}};
  const said=unitNameWarnings(units);
  assert.deepEqual(said.map(w=>/"([^"]+)"/.exec(w)[1]),['Hz','K','kPa','kg','m','mol','ms','s']);
  assert.ok(said.every(w=>w.startsWith('the variable "')&&w.endsWith('rename the variable if that is not wanted')),said);
  // a question without units reads no unit, a units node alone makes the question one, and the names that are no unit symbol give no warning
  assert.deepEqual(unitNameWarnings({...units,inputs:[{type:'algebraic'}]}),[]);
  assert.equal(unitNameWarnings({...units,inputs:[{type:'algebraic'}],prts:[{nodes:[{test:'UnitsStrict'}]}]}).length,8);
  assert.deepEqual(unitNameWarnings({...units,native:{compiled:{variables:{names:['a','ta','zz','Q','x2']}},feedbackNames:['sa']}}),[]);
});

test('stack_linear_algebra_declare(true) is a statement of the variables, with the one argument true written out', () => {
  const compiled=compileIR(question('{@a@}','a:c(1,2);stack_linear_algebra_declare(true);'));
  assert.ok(compiled.variables.context.includes('stack_linear_algebra_declare(true)')&&!compiled.variables.statement.includes('stack_linear_algebra_declare'),compiled.variables.context);
  assert.deepEqual(compiled.variables.contexts,['linear algebra']);
  assert.doesNotThrow(()=>compileIR(withTree('a:1;','stack_linear_algebra_declare(true);sa:c(1,2);')));
  for(const bad of ['a:stack_linear_algebra_declare(true);','stack_linear_algebra_declare(false);','stack_linear_algebra_declare(a);','stack_linear_algebra_declare();',
    'stack_linear_algebra_declare(true,1);','a:[stack_linear_algebra_declare];','b:map(stack_linear_algebra_declare,[true]);','stack_linear_algebra_declare(x):=1;'])
    assert.throws(()=>compileIR(question('{@a@}',bad)),/stack_linear_algebra_declare|forbidden|function-valued|forbidden symbol/,bad);
});

test('a block may define a function that it declared with local() before the definition, and no other nested definition is read', () => {
  const ok='g(y):=block([a],local(f,h),f(x):=x+1,h(x):=2*x,f(y)+h(y));b:g(1);';
  assert.doesNotThrow(()=>compileIR(question('{@b@}',ok)));
  // the same inside an inner block, the inner definition itself containing a block with its own local functions
  assert.doesNotThrow(()=>compileIR(question('{@b@}','g(y):=block([],local(f),f(x):=block([],local(k),k(z):=z+1,k(x)),f(y));b:g(1);')));
  for(const bad of ['g(y):=block([a],f(x):=x+1,f(y));',                 // no local() at all: f would be a global function after the call
    'g(y):=block([a],f(x):=x+1,local(f),f(y));',                         // local() after the definition
    'g(y):=block([a],local(h),f(x):=x+1,f(y));',                         // local() of another name
    'g(y):=(f(x):=x+1,f(y));',                                           // not in a block
    'g(y):=block([a],local(f),if y>0 then f(x):=x+1,f(y));',             // not a statement of the block
    'g(y):=block([a],local(f),a:(f(x):=x+1),f(y));',
    'g(y):=lambda([z],block([],f(x):=1,f(z)));',
    'g(y):=block([a],local(f),f(x):=(h(z):=1,h(x)),f(y));',
    'g(y):=block([a:(f(x):=1)],local(f),f(y));'])                        // in the declaration list of the block
    assert.throws(()=>compileIR(question('{@b@}',bad)),/function definition inside a function definition/,bad);
});

test('a function that begins like a random draw is an ordinary function unless the library has the name', () => {
  assert.doesNotThrow(()=>compileIR(question('{@b@}','rand_matrix(n):=genmatrix(lambda([i,j],rand(3)),n,n);b:rand_matrix(2);')));
  assert.doesNotThrow(()=>compileIR(question('{@b@}','random_thing(n):=n;b:random_thing(2);')));
  for(const name of ['rand','rand_with_step','random_normal','multiselqn','randlist'])
    assert.throws(()=>compileIR(question('{@b@}',name+'(n):=n;')),/function definition names a function of the STACK library|forbidden|built-in/,name);
});

test('a file of the contributed code may give a symbol a function of TeX, a question may not', () => {
  const lambda='texput(aug_matrix,lambda([ex],block([ii],ii:length(args(ex)),sconcat("x",ii))));';
  assert.throws(()=>compileIR(question('{@a@}',lambda+'a:1;')),/texput is supported as texput\(name/);
  const compiled=compileIR(question('{@a@}','stack_include_contrib("t.mac");a:1;'),{includes:{'t.mac':lambda}});
  assert.ok(compiled.variables.context.includes('texput(aug_matrix,lambda('),compiled.variables.context);
  assert.ok(compiled.variables.context.includes('%_C'),'the calls of the function carry the run-time check: '+compiled.variables.context);
  // the function may not call what the author may not call, nor define a function
  assert.throws(()=>compileIR(question('{@a@}','stack_include_contrib("t.mac");a:1;'),{includes:{'t.mac':'texput(aug_matrix,lambda([ex],eval_string("1")));'}}),/forbidden|eval_string/);
  assert.throws(()=>compileIR(question('{@a@}','stack_include_contrib("t.mac");a:1;'),{includes:{'t.mac':'texput(aug_matrix,lambda([ex],block([],f(x):=1,1)));'}}));
  assert.throws(()=>compileIR(question('{@a@}','stack_include_contrib("t.mac");a:1;'),{includes:{'t.mac':'texput(ctm_x,lambda([ex],1));'}}),/ordinary symbol/);
});

test('the locals of the contributed files written %_si1 are names of the file\'s own', () => {
  const compiled=compileIR(question('{@a@}','stack_include_contrib("t.mac");a:f(2);'),{includes:{'t.mac':'f(%_si1):=block([%_si2],%_si2:%_si1+1,%_si2)$'}});
  assert.ok(!compiled.variables.statement.includes('%_si'),compiled.variables.statement);
  assert.throws(()=>compileIR(question('{@a@}','%_si1:2;')),/unsupported native name|written name/);
});

test('[[define]] gives a name a value for the text only, and refuses the names that a program may not write', () => {
  const compiled=compileIR(question('A [[define a="x+1"/]]{@a@} [[define b="2"/]]'));
  // both names are the locals of the evaluation of the text (the value they had is back when it ends), and the block itself is the empty string
  assert.ok(compiled.texts.questiontext.startsWith('block([a:a,b:b],castext_simplify('),compiled.texts.questiontext);
  assert.ok(compiled.texts.questiontext.includes('(_EC(errcatch(a:x+1),"question/questiontext/define"),"")'));
  for(const bad of ['[[define kill="1"/]]','[[define system="1"/]]','[[define _a="1"/]]','[[define a="kill(all)"/]]','[[define a="system(1)"/]]'])
    assert.throws(()=>compileIR(question(bad)),undefined,bad);
  const model=question('[[define ans="1"/]]');model.inputs=[{name:'ans',type:'algebraic',teacher:'x'}];
  assert.throws(()=>compileIR(model),/\[\[define\]\] writes the name of the input ans/);
});

test('[[define]] that does not parse, or that has content, is refused; the name of an empty answer is not written by a program or a define', () => {
  for(const [bad,message] of [['[[define a="1"]]',/a \[\[define block that does not parse/],['[[define a=1/]]',/a \[\[define block that does not parse/],
    ['[[define a="1"',/a \[\[define block that does not parse/],['[[define a="1"]]x[[/define]]',/\[\[define\]\] has no content/]])
    assert.throws(()=>compileIR(question(bad)),message,bad);
  assert.throws(()=>compileIR(question('[[define EMPTYANSWER="5"/]]')),/a written name must not be the name of an empty answer/);
  for(const variables of ['EMPTYANSWER:5;','EMPTYANSWER(x):=x;','f:lambda([EMPTYANSWER],EMPTYANSWER+1);','b:block([EMPTYANSWER],EMPTYANSWER:1,EMPTYANSWER);'])
    assert.throws(()=>compileIR(question('{@a@}',variables)),/name of an empty answer/,variables);
  // reading the name is fine: a tree tests the answer against it
  assert.doesNotThrow(()=>compileIR(withTree('a:1;','b:is(ans=EMPTYANSWER);')));
});

test('only the symbol a may be ordered with the library property matchdeclare', () => {
  const compiled=compileIR(question('{@a@}','ordergreat(a,b,c);'));
  assert.ok(compiled.variables.preamble?.some?.(x=>x.includes('delete(matchdeclare,delete(noun,properties(a)))'))||JSON.stringify(compiled.variables).includes('delete(matchdeclare,delete(noun,properties(a)))'));
  const other=JSON.stringify(compileIR(question('{@a@}','ordergreat(STACKNUM1,b);')).variables);
  assert.ok(other.includes('delete(noun,properties(STACKNUM1))')&&!other.includes('matchdeclare'),other);
});
