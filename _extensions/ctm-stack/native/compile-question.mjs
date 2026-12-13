// SPDX-License-Identifier: AGPL-3.0-or-later
// Trusted author-build stdin only. Every computed value/test comes from v3.
import fs from 'node:fs/promises';
import path from 'node:path';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
import readline from 'node:readline';
import './feedback.js';
import './parsons-answer.js';
import questionEngine from './question-engine.js';
import {UNSAFE_TEX} from './author-compiler.mjs';
import {loadPackage,sha256} from './node-runtime.mjs';
import {NodeMaximaSession} from './node-session.mjs';
import {adapterHash} from './build-runner.mjs';
import {compileIR} from './author-compiler.mjs';
import {pythonChecker} from './python-checker.mjs';
import {UNITS} from './startup.mjs';

function canonical(value) {
  if(Array.isArray(value))return '['+value.map(canonical).join(',')+']';
  if(value&&typeof value==='object')return '{'+Object.keys(value).sort().map(k=>JSON.stringify(k)+':'+canonical(value[k])).join(',')+'}';
  return JSON.stringify(value);
}
// The symbols of the units that the answers of a units question read (startup.mjs: the lists of the units file): the SI units with and without a prefix, and the others.
function unitSymbols() {
  const list = name => (UNITS.find(line => line.startsWith(name + ':')) || '').replace(/^[^\[]*\[|\]\$$/g, '').split(',').map(item => item.trim()).filter(Boolean);
  const symbols = new Set(list('stack_unit_other_unit_code'));
  for (const unit of list('stack_unit_si_unit_code')) { symbols.add(unit); for (const prefix of list('stack_unit_si_prefix_code')) symbols.add(prefix + unit); }
  return symbols;
}
// A variable of the question that has the name of a unit (m, s, A, T ...) in a question that reads units: an answer that writes the name is read as the unit.
// Reported to the author as a warning of the build (nothing is refused).
export function unitNameWarnings(question) {
  if (!questionEngine.questionUnits(question)) return [];
  const names = [...new Set([...(question.native?.compiled?.variables?.names || []), ...(question.native?.feedbackNames || [])])];
  const symbols = unitSymbols();
  return names.filter(name => symbols.has(name)).sort().map(name => 'the variable "' + name + '" of the question has the name of a unit, and an answer that is read with units and writes "' + name
    + '" is read as that unit; rename the variable if that is not wanted');
}
// The text that the page typesets, as the learner sees it (the tags and the comments of the shown HTML are not text): a writing or defining TeX command that the question's own text
// does not write, but that its values do (a string that an expression returns, texts that join), is found in the text of the question as it is shown.
export function unsafeShownTex(html) {
  const text=String(html??'').replace(/<!--[\s\S]*?-->/g,'').replace(/<[^>]*>/g,'');
  return UNSAFE_TEX.exec(text)?.[0]??null;
}
function checkShown(seed,fields) {
  for(const [name,html] of Object.entries(fields)) {
    const command=unsafeShownTex(html);
    if(command)throw Object.assign(new Error('seed='+seed+': the '+name+' as it is shown writes the TeX command '+command+', which MathJax would turn into a link, an id, a class, a style, a loaded extension or a macro of the page'),{code:'unsafe-tex',field:name});
  }
}
// What the question's own XML tests are evidence of (recorded for every seed; scripts/measure reports "pass" by it):
//   xml-mixed      some test expects less than full marks from a response tree (the question says what a wrong answer is worth),
//   xml-full-only  there are tests and every one of them expects full marks,
//   self-check-only  there is no test: only the build's own check (the teacher's answer scores full marks, and the probes below) stands.
export function testEvidence(question) {
  const tests=question.qtests||[];
  const below=tests.filter(t=>Object.values(t.expected||{}).some(e=>e&&typeof e.score==='number'&&e.score>=0&&e.score<1-1e-8)).length;
  return {kind:!tests.length?'self-check-only':below?'xml-mixed':'xml-full-only',qtests:tests.length,belowFull:below};
}
// Whether an XML test of the question expects full marks from the inputs: every response tree of the question scores 1 for them.
export function fullMarksTest(question,plan,inputs) {
  const same=(a,b)=>String(a??'').replace(/\s+/g,'')===String(b??'').replace(/\s+/g,'');
  const names=question.prts.map(p=>p.name);
  return (question.qtests||[]).some((t,index)=>names.length&&names.every(n=>t.expected?.[n]?.score===1)
    &&question.inputs.every(input=>same(plan.testInputs?.[index]?.[input.name],inputs[input.name])));
}
// What a full-marks probe says about the question (the probe is an answer, 0 or 1, that scores full marks and that no XML test of the question expects).
// The grade returns the trace of each response tree: the result of the answer test of every node that was visited. The walk below follows the question's own
// branches with those results. In a tree that scores 1:
//   answertest   a visited node whose answer test returned true compared the probed input (or an expression made of it) with something other than itself:
//                the engine's answer test said that the answer is the teacher's, so a fault of the engine is possible (reported as the stop `overmark-answertest`),
//   as-authored  there is no such node: no test of any tree reads the input (`input-not-read`), a test compares the input with itself (`self-comparison`),
//                or the marks come through false branches (additive scoring that clamps at 1, `full-marks-without-a-true-test`). The question gives these marks to
//                the answer as it is written; the build reports it with the evidence.
// A question with a block checker is read as answertest: the checker reads every input.
const words=(text,name)=>new RegExp('(?<![\\w%])'+name+'(?![\\w])').test(text);
export function overmarkOrigin(question,result,input) {
  if(question.checker)return {class:'answertest',reason:'checker'};
  const squash=text=>String(text??'').replace(/\s+/g,'');
  const origins=[];
  for(const prt of question.prts||[]) {
    const run=result.prts?.[prt.name];
    if(!run||Math.abs(run.score-1)>=1e-8||!(prt.value>0))continue;
    // The feedback variables that the tree defines, by the text that they are made of (a variable made of the input is the input).
    const defined={};
    for(const statement of String(prt.feedbackvariables||'').split(/[;$]/)) {
      const match=/^\s*([A-Za-z_][\w]*)\s*:(?!=)\s*([\s\S]*?)\s*$/.exec(statement);
      if(match)defined[match[1]]=match[2];
    }
    const expand=text=>{let out=String(text??'');for(let round=0;round<6;round++){const next=out.replace(/(?<![\w%])([A-Za-z_]\w*)(?![\w(])/g,(all,name)=>name in defined?(/^[\w%.]+$/.test(defined[name])?defined[name]:'('+defined[name]+')'):all);if(next===out)break;out=next;}return out;};
    const nodes=prt.nodes||[],byName=new Map(nodes.map(n=>[String(n.name),n]));
    const targets=new Set(nodes.flatMap(n=>[n.true,n.false]).map(b=>b&&b.next).filter(next=>next!==-1&&next!==undefined&&next!==null).map(String));
    let current=nodes.find(n=>!targets.has(String(n.name)))||nodes[0];
    const visited=[];
    for(const entry of run.path||[]) {
      if(!current)break;
      const outcome=Array.isArray(entry)&&entry[1]===true;
      visited.push({node:current,outcome});
      const next=(outcome?current.true:current.false)?.next;
      current=next===-1||next===undefined||next===null?null:byName.get(String(next));
    }
    const reads=nodes.some(n=>[n.student,n.teacher,n.options].some(text=>words(expand(text),input)));
    const compared=visited.filter(v=>v.outcome&&[v.node.student,v.node.teacher].some(text=>words(expand(text),input)));
    const other=compared.find(v=>squash(expand(v.node.student))!==squash(expand(v.node.teacher)));
    if(other)origins.push({class:'answertest',prt:prt.name,node:String(other.node.name),test:other.node.test,reason:'answer-test-true'});
    else if(compared.length)origins.push({class:'as-authored',prt:prt.name,reason:'self-comparison'});
    else origins.push({class:'as-authored',prt:prt.name,reason:reads?'full-marks-without-a-true-test':'input-not-read'});
  }
  const bad=origins.find(o=>o.class==='answertest');
  return bad?{...bad,prts:origins}:{class:'as-authored',reason:origins[0]?.reason||'input-not-read',prts:origins};
}
function validSeed(seed) { if(!Number.isInteger(seed)||seed<1||seed>2147483647) throw new Error('Native seeds must be integers from 1 to 2147483647'); }

export class QuestionCompiler {
  static async open(request) {
    if (!request || request.schema!==1 || !/^[a-f0-9]{64}$/.test(request.checkerWheelSha256)
        || !/^[a-f0-9]{64}$/.test(request.sourceSha256)) throw new Error('Expected an installed STACK wheel hash and XML source hash');
    const installed=await loadPackage(request.runtimeRoot);
    const require=createRequire(import.meta.url);
    const admission=require(path.join(request.admissionRoot,'admission.js'))(
      JSON.parse(await fs.readFile(path.join(request.admissionRoot,'admission-data.json'))));
    const sources=await Promise.all(['question-engine.js','feedback.js','parsons-answer.js','author-compiler.mjs','teacher-code.mjs','maxima-parser.cjs','castext-parser.cjs',
      'compiler-data.json','maxima-globals.json','compiler-provenance.json','stack-pin.json','stack-pin.js','prt_compiler.py','python-checker.py','python-checker.mjs','compile-question.mjs'].map(async name=>[name,sha256(await fs.readFile(new URL(name,import.meta.url)))]));
    const identity={schema:1,packageHash:installed.packageHash,transportHash:await adapterHash(),
      compilerHash:sha256(JSON.stringify(sources)),checkerWheelSha256:request.checkerWheelSha256,node:process.versions.node};
    const question={...request.question};delete question.native;
    const compiled=request.compiled;
    if(!compiled||compiled.schema!==1||!compiled.prts||Object.values(compiled.prts).some(p=>typeof p.def!=='string'))throw new Error('A prepared Python compiler plan is required');
    const usesPython=!!question.checker||!!question.authored_tests||Object.values(compiled.prts).some(p=>p.continuations);
    const checker=usesPython?pythonChecker(request.python||{}):undefined;
    if(usesPython){
      if(!/^[a-f0-9]{64}$/.test(request.python?.baseWheelSha256))throw new Error('Python continuation needs the installed base checker wheel identity');
      const actual=await checker.identity();
      if(JSON.stringify(actual.version)!==JSON.stringify(request.python.version)){await checker.close();throw new Error('Python checker interpreter identity differs');}
      // Host and browser must use the same SymPy version. The browser measures
      // its loaded package before accepting any request; a runtime upgrade
      // therefore needs a matching host rebuild and fresh approval.
      identity.python={baseWheelSha256:request.python.baseWheelSha256,...actual,browserSympyVersion:actual.sympyVersion};
    }
    const questionHash=sha256(canonical({question,compiled,sourceSha256:request.sourceSha256,
      packageHash:identity.packageHash,compilerHash:identity.compilerHash,checkerWheelSha256:identity.checkerWheelSha256,python:identity.python||null}));
    question.native={schema:1,stackRevision:admission.stackCommit,questionHash,compiled,
      checkerWheelSha256:identity.checkerWheelSha256,feedbackNames:compiled.feedbackNames,packageHash:identity.packageHash,
      python:usesPython,pythonGrading:!!question.checker||Object.values(compiled.prts).some(p=>p.continuations),
      pythonBaseWheelSha256:identity.python?.baseWheelSha256,pythonIdentity:identity.python};
    const self=new QuestionCompiler();
    Object.assign(self,{question,identity,checker,cache:request.cache});
    self.session=new NodeMaximaSession(request.runtimeRoot);
    self.engine=new questionEngine.Engine(expression=>self.session.evaluate(expression),admission,
      checker);
    return self;
  }
  // Whether the answer (a number written out: 0 or 1) is algebraically the teacher's answer of the input in this variant (ATAlgEquiv in the
  // question's own session). A probe that equals the teacher's answer is no wrong answer. When Maxima cannot decide it, it is not the same.
  async sameAsTeacher(plan,input,answer) {
    const teacher=this.question.native.compiled.inputTeachers?.[input.name]??input.teacher;
    // STACK's own algebraic equivalence (ATAlgEquiv(student, teacher): [no error, equal, note, feedback]); not is(equal(...)) or ratsimp, which stop the runtime on an expression that they cannot decide.
    const test='block([ctm_r],[(ctm_r:errcatch(ATAlgEquiv('+answer+',ev('+teacher+',simp))),if ctm_r=[] or not listp(first(ctm_r)) then "no" else if second(first(ctm_r))=true then "yes" else "no")])';
    try {
      const rows=await this.engine.evaluateProgram(this.engine.program(this.question,plan,['simp:false',test]));
      return Array.isArray(rows)&&rows[0]==='yes';
    } catch(error) {
      if(error.code!=='maxima-question'||error.kind!=='author')throw error;
      return false;
    }
  }
  async plan(seed){validSeed(seed);await this.session.start();return {seed,plan:await this.engine.prepare(this.question,seed)};}
  async seed(seed,assigned) {
    validSeed(seed);
    if(assigned!==undefined&&assigned!==null){
      if(Object.keys(assigned).sort().join(',')!=='hash,id,n'||assigned.id!=='seed='+seed||!/^[a-f0-9]{16}$/.test(assigned.hash)
        ||assigned.n!==null&&(!Number.isSafeInteger(assigned.n)||assigned.n<1))throw new Error('Invalid assigned native checker identity');
    }
    if(this.question.authored_tests&&!assigned)throw new Error('Authored tests require the current candidate id/hash');
    const {question,identity}=this;
    const key=sha256(canonical({identity,questionHash:question.native.questionHash,seed,assigned:assigned||null}));
    const filename=this.cache&&path.join(this.cache,key+'.json');
    if(filename) {
      try {
        const hit=JSON.parse(await fs.readFile(filename));
        if(hit.key===key && canonical(hit.identity)===canonical(identity) && hit.record?.seed===seed
            && hit.record.plan?.questionHash===question.native.questionHash
            && hit.resultHash===sha256(canonical(hit.record))) return {...hit.record,cacheHit:true};
      } catch(error) { if(error.code!=='ENOENT'&&!(error instanceof SyntaxError))throw error; }
    }
    await this.session.start();
    const plan=await this.engine.prepare(question,seed);
    if(assigned)Object.assign(plan,assigned);
    checkShown(seed,{'question text':plan.question_html,'general feedback':plan.generalfeedback_html,'specific feedback':plan.specificfeedback_html,'question note':plan.questionnote_html});
    const tests=await this.engine.tests(question,plan);
    if(!tests.passed)throw new Error('seed='+seed+': XML question tests failed: '+JSON.stringify(tests));
    const names=new Set(question.prts.map(p=>p.name));
    const full=question.qtests.findIndex(t=>[...names].every(n=>t.expected[n]?.score===1));
    const teacherInputs=full<0?Object.fromEntries(Object.entries(plan.teachers).map(([k,v])=>[k,plan.choices?.[k]?questionEngine.teacherChoice(question.inputs.find(i=>i.name===k),plan.choices[k]):questionEngine.inputText(question.inputs.find(i=>i.name===k),v.source,questionEngine.questionOptions(question).complexno)])):plan.testInputs[full];
    const teacher=await this.engine.grade(question,plan,teacherInputs,{acceptValid:true,teacher:true});
    checkShown(seed,Object.fromEntries(Object.entries(teacher.prts||{}).map(([name,p])=>['feedback of '+name,p.feedback])));
    // The teacher's answer must be graded. When it scores below full marks, the build is refused unless the question's own XML tests
    // pass and at least one of them is there: the question then states what it awards (a teacher's answer worth part of the marks
    // is how some questions are written), the shortfall is reported with the build's warnings and the question runs as written.
    const graded=teacher.status==='graded'&&!teacher.unattempted?.length;
    const shortfall=Object.entries(teacher.prts||{}).filter(([,p])=>p.score!==1).map(([n,p])=>n+' '+p.score);
    // An information item (no response tree, no block checker) has nothing to grade: STACK shows its text and no mark.
    const informationItem=!question.prts.length&&!question.checker;
    if(!informationItem&&(!graded||(Math.abs(teacher.score-1)>1e-8||shortfall.length)&&!question.qtests.length))throw new Error('seed='+seed+': native teacher vector must score 1 on every PRT');
    const teacherWarning=!informationItem&&(Math.abs(teacher.score-1)>1e-8||shortfall.length)?['seed='+seed+': the teacher\'s answer does not score 1 on every response tree ('+(shortfall.join(', ')||teacher.score)+'); the question\'s own tests pass']:[];
    const probes=[],probeWarnings=[],evidence=testEvidence(question),overmarked=[];
    for(const input of question.inputs)if(input.type==='algebraic')for(const answer of ['0','1']) {
      if(answer===teacherInputs[input.name])continue;
      // An answer that is algebraically the teacher's answer (a model answer 2/2, x-x, cos(0)) is no wrong answer: it is not asked.
      if(await this.sameAsTeacher(plan,input,answer)){probes.push({input:input.name,answer,skipped:'algebraically the teacher answer'});continue;}
      // A probe is evidence for the author. A response tree of the question that cannot evaluate its own arguments for the
      // answer (a function of the feedback variables that needs a list, given 0) is reported as a warning; a fault of the runtime still stops the build.
      let result;
      const given={...teacherInputs,[input.name]:answer};
      try {result=await this.engine.grade(question,plan,given,{acceptValid:true,teacher:true});}
      catch(error) {
        if(error.code!=='maxima-question'||error.kind!=='author')throw error;
        probeWarnings.push('seed='+seed+': a response tree of the question cannot grade the answer '+answer+' to '+input.name+' ('+error.message+')');
        probes.push({input:input.name,answer,error:error.message,warning:true});
        continue;
      }
      // A wrong answer that scores full marks is either what the question says (as-authored: no answer test said that the answer is the teacher's; STACK gives these
      // marks too) or a fault of the engine that is possible (answertest), unless an XML test of the question expects those marks for it.
      const full=result.status==='graded'&&Math.abs(result.score-1)<1e-8;
      const expected=full&&fullMarksTest(question,plan,given);
      const origin=full&&!expected?overmarkOrigin(question,result,input.name):null;
      if(origin)overmarked.push({input:input.name,answer,class:origin.class,reason:origin.reason,...(origin.prt?{prt:origin.prt,node:origin.node,test:origin.test}:{})});
      probes.push({input:input.name,answer,result,warning:full&&!expected,...(origin?{overmark:origin.class,overmarkReason:origin.reason}:{}),...(expected?{expectedByTest:true}:{})});
    }
    const asAuthored=overmarked.filter(o=>o.class==='as-authored'),answerTest=overmarked.filter(o=>o.class==='answertest');
    const named=list=>list.map(o=>'the answer '+o.answer+' to '+o.input).join(', ');
    if(asAuthored.length)probeWarnings.push('seed='+seed+': the question gives full marks to a trivial answer, as STACK does ('+asAuthored.map(o=>'the answer '+o.answer+' to '+o.input+': '+o.reason).join(', ')+'; evidence: '+evidence.kind+')');
    const accepted=answerTest.filter(o=>(question.accept_overmark||[]).includes(o.input+'='+o.answer)),refused=answerTest.filter(o=>!accepted.includes(o));
    if(accepted.length)probeWarnings.push('seed='+seed+': '+named(accepted)+' scores full marks through an answer test (accepted by the card option accept-overmark; evidence: '+evidence.kind+')');
    if(refused.length) {
      const error=new Error('seed='+seed+': overmark-answertest: '+refused.map(o=>'the answer '+o.answer+' to '+o.input+' ('+(o.test||o.reason)+(o.prt?' of node '+o.node+' of '+o.prt:'')+' returned true)').join(', ')
        +' scores full marks because an answer test said that it is the teacher\'s answer, and no XML test of the question expects it (evidence: '+evidence.kind+'); add a question test that expects it, fix the response trees, or name the answer in the card option accept-overmark');
      error.code='overmark-answertest';error.evidence=evidence.kind;error.overmarked=refused;
      throw error;
    }
    // Messages of STACK that this build has no English text for: shown visibly on the card, reported to the build.
    const warnings=[...new Set([...teacherWarning,...unitNameWarnings(question),...probeWarnings,...(plan.warnings||[]),...tests.results.flatMap(r=>r.actual?.warnings||[]),...(teacher.warnings||[]),...probes.flatMap(p=>p.result?.warnings||[])])];
    const record={seed,plan,teacherInputs,...(warnings.length?{warnings}:{}),tests:{passed:true,qtests:tests,teacher,evidence,wrongProbes:probes,...(overmarked.length?{overmark:{asAuthored,answerTest:accepted}}:{}),...(this.checker?{checkerProcess:this.checker.stats()}:{} )}};
    if(filename) {
      await fs.mkdir(this.cache,{recursive:true});
      const temp=filename+'.'+process.pid+'.tmp';
      try {await fs.writeFile(temp,JSON.stringify({key,identity,record,resultHash:sha256(canonical(record))})+'\n',{flag:'wx'});await fs.rename(temp,filename);}
      finally {await fs.rm(temp,{force:true});}
    }
    return {...record,cacheHit:false};
  }
  async close() {await this.checker?.close();await this.session.stop();}
}
export async function prepare(request) {
  if(!Array.isArray(request.seeds)||!request.seeds.length||request.seeds.length>100)throw new Error('Expected 1–100 native seeds');
  request.seeds.forEach(validSeed);
  const compiler=await QuestionCompiler.open(request);
  try {
    const records=[];for(const seed of request.seeds)records.push(await compiler.seed(seed));
    return {schema:1,identity:compiler.identity,question:compiler.question,records};
  } finally {await compiler.close();}
}
async function server() {
  let compiler,sequence=0;
  const lines=readline.createInterface({input:process.stdin,crlfDelay:Infinity});
  try {
    for await(const line of lines) {
      if(line.length>16*1024*1024)throw new Error('Native compiler message exceeds 16 MiB');
      const message=JSON.parse(line);
      if(message.id!==++sequence)throw new Error('Native compiler request sequence differs');
      if(!compiler) {
        compiler=await QuestionCompiler.open(message.request);
        // Source-loaded runtime startup is separate from a seed's calculation
        // deadline. The component's init request has its own loading budget.
        await compiler.session.start();
        process.stdout.write(JSON.stringify({id:message.id,ok:true,identity:compiler.identity,question:compiler.question})+'\n');
      } else if(message.type==='prepare-seed') {
        process.stdout.write(JSON.stringify({id:message.id,ok:true,record:await compiler.plan(message.seed)})+'\n');
      } else if(message.type==='seed') {
        process.stdout.write(JSON.stringify({id:message.id,ok:true,record:await compiler.seed(message.seed,message.identity)})+'\n');
      } else throw new Error('Unexpected native compiler operation');
    }
  } finally {
    // A failed seed must close the stdin reader too. Otherwise Node keeps the
    // pipe alive after reporting the author error, and the parent can only
    // observe a misleading deadline rather than the actual test diagnostic.
    lines.close();process.stdin.pause();
    await compiler?.close();
  }
}
if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url)) {
  try {
    if(process.argv.includes('--server'))await server();
    else {
      let raw='';for await(const chunk of process.stdin){raw+=chunk;if(raw.length>16*1024*1024)throw new Error('Native preparation request exceeds 16 MiB');}
      const request=JSON.parse(raw);
      process.stdout.write(JSON.stringify(process.argv.includes('--compile-ir')?compileIR(request.question,{includes:request.includes||{},language:request.language||'en'}):await prepare(request))+'\n');
    }
  } catch(error){process.stderr.write('Native compiler: '+error.message+'\n');process.exitCode=1;}
}
