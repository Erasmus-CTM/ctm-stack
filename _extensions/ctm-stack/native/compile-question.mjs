// SPDX-License-Identifier: AGPL-3.0-or-later
// Trusted author-build stdin only. Every computed value/test comes from v3.
import fs from 'node:fs/promises';
import {readFileSync} from 'node:fs';
import path from 'node:path';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
import readline from 'node:readline';
import './feedback.js';
import './parsons-answer.js';
import questionEngine from './question-engine.js';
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
// What an approval and the question hash record of the Python checker: the checker wheel and the SymPy version (the browser must run the same one).
// The host Python version is left out on purpose. It does not change what the browser runs, so a patch update of the build machine's Python must not
// make approved variants stale. `actual.version` (the interpreter's own report) is only compared with the one the host asked for, in open().
export function pythonIdentity(baseWheelSha256,actual) {
  return {baseWheelSha256,sympyVersion:actual.sympyVersion,browserSympyVersion:actual.sympyVersion};
}
export function questionHashOf({question,compiled,sourceSha256,identity}) {
  return sha256(canonical({question,compiled,sourceSha256,
    packageHash:identity.packageHash,compilerHash:identity.compilerHash,checkerWheelSha256:identity.checkerWheelSha256,python:identity.python||null}));
}
// The limits a learner's page puts on one Maxima call (learner-limits.json; tests/native/learner-limits.test.mjs keeps it equal to the numbers
// in backends/maxima.js and native/equiv-client.js). The build warns when one grading call of a question takes more than buildWarnFraction of
// the card's limit: a grade that slow can time out on a slower or busier machine than the author's.
export const LEARNER_LIMITS=JSON.parse(readFileSync(new URL('./learner-limits.json',import.meta.url),'utf8'));
export const GRADE_WARN_MS=LEARNER_LIMITS.card.callSeconds*LEARNER_LIMITS.buildWarnFraction*1000;
const seconds=ms=>(ms/1000).toFixed(1);
// One warning per kind of call (the slowest of them): [{phase, ms}] of the Maxima calls that graded the question's teacher answer, probes and tests.
export function slowGradeWarnings(question,seed,calls) {
  const slowest=new Map();
  for(const {phase,ms} of calls)if(ms>GRADE_WARN_MS&&(slowest.get(phase)||0)<ms)slowest.set(phase,ms);
  const trees=(question.prts||[]).map(p=>p.name);
  const where=trees.length===1?' (response tree '+trees[0]+(question.prts[0].nodes?.length===1?', node '+question.prts[0].nodes[0].name:'')+')':trees.length?' (response trees '+trees.join(', ')+')':'';
  return [...slowest].map(([phase,ms])=>'seed='+seed+': question "'+(question.name||'')+'": grading '+phase+' took '+seconds(ms)+' s'+where
    +'; a learner\'s card stops a grade after '+LEARNER_LIMITS.card.callSeconds+' s, so a slower or busier machine can time out on it (this build warns above '+seconds(GRADE_WARN_MS)+' s)');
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
// What the question's own XML tests are evidence of (recorded for every seed; scripts/measure reports "pass" by it):
//   xml-mixed      some test expects less than full marks from a scored response tree (the question says what a wrong answer is worth),
//   xml-full-only  there are tests and every one of them expects full marks,
//   self-check-only  there is no test: only the build's own check (the teacher's answer scores full marks, and the probes below) stands.
export function testEvidence(question) {
  const tests=question.qtests||[];
  const scored=questionEngine.scoringPrts(question);
  const below=tests.filter(t=>scored.some(p=>{
    const score=t.expected?.[p.name]?.score;
    return typeof score==='number'&&score>=0&&score<1-1e-8;
  })).length;
  return {kind:!tests.length?'self-check-only':below?'xml-mixed':'xml-full-only',qtests:tests.length,belowFull:below};
}
// A full-credit XML example needs at least one scored tree. All expected tree results,
// including the formative ones, still have to pass the question's own tests.
function fullMarksExample(question, matches=()=>true) {
  const scored=questionEngine.scoringPrts(question);
  if(!scored.length)return -1;
  return (question.qtests||[]).findIndex((t,index)=>scored.every(p=>t.expected?.[p.name]?.score===1)&&matches(index));
}
export function fullMarksTest(question,plan,inputs) {
  const same=(a,b)=>String(a??'').replace(/\s+/g,'')===String(b??'').replace(/\s+/g,'');
  return fullMarksExample(question,index=>question.inputs.every(input=>same(plan.testInputs?.[index]?.[input.name],inputs[input.name])))>=0;
}
// What a full-marks probe says about the question (the probe is an answer, 0 or 1, that scores full marks and that no XML test of the question expects).
// A question gives full marks as it is written (`as-authored`) only when the engine shows that no answer test took part in them; whatever the engine does not show is
// `answertest` (a fault of the engine is possible: the build stops). The question's text is never read for this: every statement below comes from regrades.
//   The grade is run again for the probe and for other answers of the same input, sampled (7, -3, 2/5, sqrt(2), zz+1, 11: none of them the teacher's or the probe; up to five that
//   the question can grade; what depends on the answer is what changes for these answers only), with every answer test called through a wrapper (tracedQuestion) that adds the
//   printed values of ALL its arguments (its options too) to the trace of the node; an argument that holds the name of an input depends on the answer too (a quoted input prints as its name). A response tree that scores 1 for the probe is
//     answertest   - if the marks, or the nodes that were visited and their results, change with the other answers (`answer-dependent`: the input is read and the answer decides);
//                  - if a visited node returned true, depends on the answer (its arguments change with the other answers) and is no identity (`answer-test-true`: the engine said that
//                    the answer is the teacher's; an identity is a test of AlgEquiv kind whose two arguments print the same, and a property test such as LowestTerms is none);
//                  - if a visited node that depends on the answer returned false, and some verdict of the nodes that depend on the answer (every node that was not visited is open too)
//                    gives less than full marks (`answer-test-false`: the marks hang on a verdict of the engine that could be wrong);
//                  - if the build could not trace it or the marks are not numbers (`unproven`);
//                  - for a question with a block checker (`checker`);
//     as-authored  - otherwise: `self-comparison` (an identity returned true), `full-marks-without-a-true-test` (full marks whatever the nodes that depend on the answer say:
//                    additive scoring that clamps at 1) or `input-not-read` (no visited node has an argument that depends on the answer).
// The nodes of the trace are found by walking the question's own branches with the results of the nodes (the root is the node that no branch leads to).
const IDENTITY_TESTS = new Set(['AlgEquiv', 'AlgEquivNouns', 'EqualComAss', 'CasEqual', 'SubstEquiv', 'Sets', 'SameType', 'SysEquiv']);
// The other answers: written numbers, so that every algebraic input reads them.
// A rational answer whose digits are small, one that is no ratio of integers, and one that holds a name that no question has; the sampled answers are all that is known
// about the dependence of the arguments on the answer. The first three that grade are read first; a candidate that the question cannot grade (it needs a number) is left out.
export const OTHER_ANSWERS = ['7', '-3', '2/5', 'sqrt(2)', 'zz+1', '11'];
export const OTHER_ANSWERS_USED = 5;
// ctm_probe_at(ATTest, s, t, ...) is ATTest(s, t, ...) with the printed value of EVERY argument (the options of the test too) added to its result:
// [valid, result, note, feedback, string(s), string(t), ...]. The test is called first, as the tree calls it; the arguments are printed after it, in a block that sets
// every variable that changes how Maxima prints to its default (the author's code may have set it: the variables of the question are locals of the same block). An argument is printed
// as it is, not evaluated again (makelist over the elements of the list, not map: map would evaluate each element once more, run a side effect twice and turn a quoted input into its value; not makelist over an index, which does not work while the tree has `simp` off), so a
// quoted input prints as its name, and the walk takes a printed name of an input for a dependence.
const PRINT_FLAGS = ['fpprintprec:0', 'stringdisp:false', 'lispdisp:false', 'display2d:false', 'powerdisp:false', 'pfeformat:false', 'exptdispflag:true', 'sqrtdispflag:true', '%edispflag:false'];
const PROBE_FUNCTION = 'ctm_probe_at(ctm_f,[ctm_r]):=block([ctm_v],ctm_v:apply(ctm_f,ctm_r),if listp(ctm_v) then append(ctm_v,block([' + PRINT_FLAGS.join(',') + '],makelist(string(ctm_e),ctm_e,ctm_r))) else ctm_v)';
// The question with the answer tests of every scored tree called through ctm_probe_at (null when the build cannot: a Python continuation, or a tree whose text is not
// the text of this compiler). Used by the build alone: the program of the page never sees it.
export function tracedQuestion(question) {
  const compiled = question.native?.compiled;
  if (!compiled?.prts || question.checker) return null;
  const scored = new Set(questionEngine.scoringPrts(question).map(p=>p.name));
  const prts = {};
  let first = true;
  for (const [name, tree] of Object.entries(compiled.prts)) {
    const model = (question.prts || []).find(t => t.name === name);
    if (model && !scored.has(name)) { prts[name]=tree; continue; }
    if (tree.continuations || !model || typeof tree.def !== 'string') return null;
    let count = 0;
    const def = tree.def.replace(/ctm_classified_errcatch\(AT([A-Za-z]\w*)\(/g, (all, test) => { count++; return 'ctm_classified_errcatch(ctm_probe_at(AT' + test + ','; });
    if (count !== (model.nodes || []).length) return null;
    prts[name] = {...tree, def: first ? '(' + PROBE_FUNCTION + ',' + def + ')' : def};
    first = false;
  }
  return {...question, native: {...question.native, compiled: {...compiled, prts}}};
}
const NUMBER = /^\s*([-+]?\d+(?:\.\d*)?|[-+]?\.\d+)(?:\s*\/\s*(\d+(?:\.\d*)?))?\s*$/;
function scoreNumber(text) {
  const match = NUMBER.exec(String(text ?? ''));
  if (!match) return null;
  const value = match[2] === undefined ? Number(match[1]) : Number(match[1]) / Number(match[2]);
  return Number.isFinite(value) ? value : null;
}
// The nodes of a tree that the trace of a grade visited, with their results and the printed arguments of their tests; null when the trace does not fit the tree.
function visitedNodes(prt, run) {
  const nodes = prt.nodes || [], byName = new Map(nodes.map(n => [String(n.name), n]));
  const targets = new Set(nodes.flatMap(n => [n.true, n.false]).map(b => b && b.next).filter(next => next !== -1 && next !== undefined && next !== null).map(String));
  let current = nodes.find(n => !targets.has(String(n.name))) || nodes[0];
  const visited = [];
  for (const entry of run?.path || []) {
    if (!current || !Array.isArray(entry) || typeof entry[1] !== 'boolean') return null;
    visited.push({node: current, outcome: entry[1], args: entry.length >= 6 && entry.slice(4).every(text => typeof text === 'string') ? entry.slice(4) : null});
    const next = (entry[1] ? current.true : current.false)?.next;
    current = next === -1 || next === undefined || next === null ? null : byName.get(String(next));
  }
  return visited.length ? visited : null;
}
// Whether every completion of the tree scores 1 when the nodes in `fixed` (name -> result) keep their result and every other node may say true or false (null: the marks are not numbers or
// the tree is too large to count).
function allCompletionsScoreFull(prt, fixed) {
  const nodes = prt.nodes || [], byName = new Map(nodes.map(n => [String(n.name), n]));
  const targets = new Set(nodes.flatMap(n => [n.true, n.false]).map(b => b && b.next).filter(next => next !== -1 && next !== undefined && next !== null).map(String));
  const root = nodes.find(n => !targets.has(String(n.name))) || nodes[0];
  let steps = 0, bad = false, full = true;
  const walk = (node, score) => {
    if (bad || ++steps > 4096) { bad = true; return; }
    if (!node) { if (Math.round(Math.max(0, Math.min(1, score)) * 1000) / 1000 !== 1) full = false; return; }
    for (const result of fixed.has(String(node.name)) ? [fixed.get(String(node.name))] : [true, false]) {
      const branch = result ? node.true : node.false, delta = scoreNumber(branch?.score);
      if (!branch || delta === null || !['=', '+', '-', '*'].includes(branch.mode)) { bad = true; return; }
      const next = branch.next === -1 || branch.next === undefined || branch.next === null ? null : byName.get(String(branch.next));
      walk(next, branch.mode === '=' ? delta : branch.mode === '+' ? score + delta : branch.mode === '-' ? score - delta : score * delta);
    }
  };
  walk(root, 0);
  return bad ? null : full;
}
// probe: the traced grade of the probe; others: the traced grades of the other answers of the same input. Every one is the result of Engine.grade (tracedQuestion).
export function overmarkOrigin(question, probe, others) {
  if (question.checker) return {class: 'answertest', reason: 'checker'};
  const unproven = (prt, detail) => ({class: 'answertest', prt, reason: 'unproven', detail});
  if (!probe || !Array.isArray(others) || others.length < 2 || others.some(o => !o)) return {class: 'answertest', reason: 'unproven', detail: 'the answer tests could not be traced', prts: []};
  const origins = [];
  const names = (question.inputs || []).map(input => String(input.name).replace(/[^A-Za-z0-9_]/g, '')).filter(Boolean);
  const mentions = names.length ? new RegExp('(?<![A-Za-z0-9_%])(?:' + names.join('|') + ')(?![A-Za-z0-9_])') : /(?!)/;
  for (const prt of questionEngine.scoringPrts(question)) {
    const run = probe.prts?.[prt.name];
    if (!run || Math.abs(run.score - 1) >= 1e-8 || !(prt.value > 0)) continue;
    const seen = visitedNodes(prt, run), runs = others.map(o => o.prts?.[prt.name]), around = runs.map(r => r && visitedNodes(prt, r));
    if (!seen || around.some(w => !w) || runs.some(r => !r || typeof r.score !== 'number')) { origins.push(unproven(prt.name, 'the trace does not fit the tree')); continue; }
    if (seen.some(v => !v.args) || around.some(w => w.some(v => !v.args))) { origins.push(unproven(prt.name, 'an answer test of the tree was not traced')); continue; }
    // the marks and the nodes that were visited, with their results, are the same for every answer: the answer does not decide
    const differs = around.map((w, i) => Math.abs(runs[i].score - run.score) >= 1e-8 || w.length !== seen.length || w.some((v, k) => String(v.node.name) !== String(seen[k].node.name) || v.outcome !== seen[k].outcome));
    if (differs.some(Boolean)) {
      const w = around[differs.indexOf(true)], at = seen.findIndex((v, k) => !w[k] || String(w[k].node.name) !== String(v.node.name) || w[k].outcome !== v.outcome);
      const where = seen[at >= 0 ? at : seen.length - 1];
      origins.push({class: 'answertest', prt: prt.name, node: String(where.node.name), test: where.node.test, reason: 'answer-dependent'});
      continue;
    }
    // An argument depends on the answer when it prints differently for another answer, or when it holds the name of an input (a quoted input prints as its name and the test
    // reads the answer when it evaluates it). Every argument counts, the options of a test too.
    const reads = v => v.args.some(text => mentions.test(text));
    const depends = seen.map((v, k) => reads(v) || around.some(w => w[k].args.length !== v.args.length || w[k].args.some((text, i) => text !== v.args[i])));
    const identity = seen.map(v => v.outcome && !reads(v) && v.args[0] === v.args[1] && IDENTITY_TESTS.has(v.node.test));
    const wrong = seen.findIndex((v, k) => v.outcome && !identity[k] && depends[k]);
    if (wrong >= 0) { origins.push({class: 'answertest', prt: prt.name, node: String(seen[wrong].node.name), test: seen[wrong].node.test, reason: 'answer-test-true'}); continue; }
    const open = seen.map((v, k) => !v.outcome && depends[k]);
    if (open.some(Boolean)) {
      const first = open.indexOf(true);
      const fixed = new Map(seen.filter((v, k) => !open[k]).map(v => [String(v.node.name), v.outcome]));
      const full = allCompletionsScoreFull(prt, fixed);
      if (full === null) { origins.push(unproven(prt.name, 'the marks of the tree are not numbers')); continue; }
      if (!full) { origins.push({class: 'answertest', prt: prt.name, node: String(seen[first].node.name), test: seen[first].node.test, reason: 'answer-test-false'}); continue; }
      origins.push({class: 'as-authored', prt: prt.name, reason: 'full-marks-without-a-true-test'});
    } else origins.push({class: 'as-authored', prt: prt.name, reason: identity.some((same, k) => same && depends[k]) ? 'self-comparison' : 'input-not-read'});
  }
  const bad = origins.find(o => o.class === 'answertest');
  return bad ? {...bad, prts: origins} : {class: 'as-authored', reason: origins[0]?.reason || 'input-not-read', prts: origins};
}
function validSeed(seed) { if(!Number.isInteger(seed)||seed<1||seed>2147483647) throw new Error('Native seeds must be integers from 1 to 2147483647'); }

export class QuestionCompiler {
  // `clock` (milliseconds, monotonic) is injectable so that a test measures a slow grade without waiting for one.
  static async open(request,{clock=()=>performance.now()}={}) {
    if (!request || request.schema!==1 || !/^[a-f0-9]{64}$/.test(request.checkerWheelSha256)
        || !/^[a-f0-9]{64}$/.test(request.sourceSha256)) throw new Error('Expected an installed STACK wheel hash and XML source hash');
    const installed=await loadPackage(request.runtimeRoot);
    const require=createRequire(import.meta.url);
    const admission=require(path.join(request.admissionRoot,'admission.js'))(
      JSON.parse(await fs.readFile(path.join(request.admissionRoot,'admission-data.json'))));
    const sources=await Promise.all(['question-engine.js','equiv-engine.js','feedback.js','parsons-answer.js','author-compiler.mjs','teacher-code.mjs','maxima-parser.cjs','castext-parser.cjs',
      'compiler-data.json','learner-limits.json','maxima-globals.json','compiler-provenance.json','stack-pin.json','stack-pin.js','prt_compiler.py','python-checker.py','python-checker.mjs','compile-question.mjs'].map(async name=>[name,sha256(await fs.readFile(new URL(name,import.meta.url)))]));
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
      identity.python=pythonIdentity(request.python.baseWheelSha256,actual);
    }
    const questionHash=questionHashOf({question,compiled,sourceSha256:request.sourceSha256,identity});
    question.native={schema:1,stackRevision:admission.stackCommit,questionHash,compiled,
      checkerWheelSha256:identity.checkerWheelSha256,feedbackNames:compiled.feedbackNames,packageHash:identity.packageHash,
      python:usesPython,pythonGrading:!!question.checker||Object.values(compiled.prts).some(p=>p.continuations),
      pythonBaseWheelSha256:identity.python?.baseWheelSha256,pythonIdentity:identity.python};
    const self=new QuestionCompiler();
    Object.assign(self,{question,identity,checker,cache:request.cache,clock,phase:null,slowCalls:[]});
    self.session=new NodeMaximaSession(request.runtimeRoot);
    self.engine=new questionEngine.Engine(expression=>self.timed(expression),admission,
      checker);
    return self;
  }
  // Every Maxima call of the engine goes through here. A call made while `phase` names what it grades (during()) is timed; the slow ones are reported by slowGradeWarnings.
  async timed(expression) {
    const phase=this.phase;
    if(!phase)return this.session.evaluate(expression);
    const start=this.clock();
    try {return await this.session.evaluate(expression);}
    finally {const ms=this.clock()-start;if(ms>GRADE_WARN_MS)this.slowCalls.push({phase,ms});}
  }
  async during(phase,run) {
    const before=this.phase;this.phase=phase;
    try {return await run();} finally {this.phase=before;}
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
  // The classification of a full-marks probe (overmarkOrigin): the probe and some other sampled answers are graded again with the answer tests traced. What cannot be traced or graded is not proven.
  async traceOrigin(question,plan,teacherInputs,input,answer,result) {
    if(question.checker)return overmarkOrigin(question);
    const traced=tracedQuestion(question);
    if(!traced)return overmarkOrigin(question,null,null);
    const grade=async value=>{
      try {
        const regraded=await this.engine.grade(traced,plan,{...teacherInputs,[input]:value},{acceptValid:true,teacher:true});
        return regraded.status==='graded'?regraded:null;
      } catch(error) {
        if(error.code!=='maxima-question'||error.kind!=='author')throw error;
        return null;
      }
    };
    const probe=await grade(answer);
    // the traced grade must be the grade that was made
    const same=probe&&questionEngine.scoringPrts(question).every(p=>probe.prts?.[p.name]?.score===result.prts?.[p.name]?.score&&JSON.stringify((probe.prts?.[p.name]?.path||[]).map(e=>e[1]))===JSON.stringify((result.prts?.[p.name]?.path||[]).map(e=>e[1])));
    const others=[];
    for(const value of OTHER_ANSWERS) {
      if(others.filter(Boolean).length===OTHER_ANSWERS_USED)break;
      if(value===answer||value===teacherInputs[input])continue;
      others.push(await grade(value));
    }
    // an answer that the question cannot grade says nothing about the dependence: it is left out when three others are there
    const graded=others.filter(Boolean);
    return overmarkOrigin(question,same?probe:null,graded.length>=3?graded:others);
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
    this.slowCalls.length=0;
    const full=fullMarksExample(question),numericalResponses=full<0?new Map():null;
    const plan=await this.engine.prepare(question,seed,numericalResponses);
    if(assigned)Object.assign(plan,assigned);
    const tests=await this.during('the question\'s own tests',()=>this.engine.tests(question,plan));
    if(!tests.passed)throw new Error('seed='+seed+': XML question tests failed: '+JSON.stringify(tests));
    const teacherInputs=full<0?Object.fromEntries(Object.entries(plan.teachers).map(([k,v])=>{
      const input=question.inputs.find(i=>i.name===k);
      return [k,plan.choices?.[k]?questionEngine.teacherChoice(input,plan.choices[k])
        :questionEngine.inputText(input,numericalResponses.get(k)??v.source,questionEngine.questionOptions(question).complexno,Object.keys(plan.env))];
    })):plan.testInputs[full];
    // The model answer of an equivalence reasoning input is read as a learner's answer is: its lines, the kind of reasoning (an expression chain or an equation
    // chain, not both), the first line, STACK's own validation. A model answer that STACK refuses as input could never be typed, whatever a response tree
    // makes of it (the grade of the model answer against itself below is that of the tree: an Equiv or EquivFirst node that does not give it full marks stops the build).
    const equivInputs=question.inputs.filter(input=>input.type==='equiv');
    if(equivInputs.length) {
      const checked=await this.engine.validate(question,plan,teacherInputs,{teacher:true});
      for(const input of equivInputs) {
        const detail=checked.inputs?.[input.name];
        if(!detail||detail.valid!==true)throw new Error('seed='+seed+': the model answer of the equivalence reasoning input '+input.name+' is not valid input of that input'
          +' (STACK says: '+(String(detail?.feedback||'').trim()||'no verdict')+')');
      }
    }
    const teacher=await this.during('the teacher\'s answer',()=>this.engine.grade(question,plan,teacherInputs,{acceptValid:true,teacher:true}));
    // The teacher's answer must be graded. When it scores below full marks, the build is refused unless the question's own XML tests
    // pass and at least one of them is there: the question then states what it awards (a teacher's answer worth part of the marks
    // is how some questions are written), the shortfall is reported with the build's warnings and the question runs as written.
    const scoredNames=new Set(questionEngine.scoringPrts(question).map(p=>p.name));
    if(question.checker)scoredNames.add('checker');
    const graded=teacher.status==='graded'&&!teacher.unattempted?.some(name=>scoredNames.has(name));
    const shortfall=Object.entries(teacher.prts||{}).filter(([n,p])=>scoredNames.has(n)&&p.score!==1).map(([n,p])=>n+' '+p.score);
    // Information items and questions with only formative trees have no marks to earn.
    const belowFull=scoredNames.size>0&&(Math.abs(teacher.score-1)>1e-8||shortfall.length>0);
    if(((question.prts.length||question.checker)&&!graded)||(belowFull&&!question.qtests.length))throw new Error('seed='+seed+': native teacher vector must score 1 on every scored PRT');
    const teacherWarning=belowFull?['seed='+seed+': the teacher\'s answer does not score 1 on every scored response tree ('+(shortfall.join(', ')||teacher.score)+'); the question\'s own tests pass']:[];
    const probes=[],probeWarnings=[],evidence=testEvidence(question),overmarked=[];
    for(const input of question.inputs)if(input.type==='algebraic')for(const answer of ['0','1']) {
      if(answer===teacherInputs[input.name])continue;
      // An answer that is algebraically the teacher's answer (a model answer 2/2, x-x, cos(0)) is no wrong answer: it is not asked.
      if(await this.sameAsTeacher(plan,input,answer)){probes.push({input:input.name,answer,skipped:'algebraically the teacher answer'});continue;}
      // A probe is evidence for the author. A response tree of the question that cannot evaluate its own arguments for the
      // answer (a function of the feedback variables that needs a list, given 0) is reported as a warning; a fault of the runtime still stops the build.
      let result;
      const given={...teacherInputs,[input.name]:answer};
      try {result=await this.during('the answer '+answer+' to '+input.name,()=>this.engine.grade(question,plan,given,{acceptValid:true,teacher:true}));}
      catch(error) {
        if(error.code!=='maxima-question'||error.kind!=='author')throw error;
        probeWarnings.push('seed='+seed+': a response tree of the question cannot grade the answer '+answer+' to '+input.name+' ('+error.message+')');
        probes.push({input:input.name,answer,error:error.message,warning:true});
        continue;
      }
      // A wrong answer that scores full marks is either what the question says (as-authored: the engine showed that no answer test took part in the marks) or a fault of the engine
      // that is possible (answertest: everything that it did not show), unless an XML test of the question expects those marks for it.
      const full=result.status==='graded'&&Math.abs(result.score-1)<1e-8;
      const expected=full&&fullMarksTest(question,plan,given);
      const origin=full&&!expected?await this.traceOrigin(question,plan,teacherInputs,input.name,answer,result):null;
      if(origin)overmarked.push({input:input.name,answer,class:origin.class,reason:origin.reason,...(origin.prt?{prt:origin.prt,node:origin.node,test:origin.test}:{}),...(origin.detail?{detail:origin.detail}:{})});
      probes.push({input:input.name,answer,result,warning:full&&!expected,...(origin?{overmark:origin.class,overmarkReason:origin.reason}:{}),...(expected?{expectedByTest:true}:{})});
    }
    const asAuthored=overmarked.filter(o=>o.class==='as-authored'),answerTest=overmarked.filter(o=>o.class==='answertest');
    const named=list=>list.map(o=>'the answer '+o.answer+' to '+o.input).join(', ');
    if(asAuthored.length)probeWarnings.push('seed='+seed+': no answer test approved a trivial answer among the sampled answers, and the question gives it full marks as written ('+asAuthored.map(o=>'the answer '+o.answer+' to '+o.input+': '+o.reason).join(', ')+'; evidence: '+evidence.kind+')');
    const accepted=answerTest.filter(o=>(question.accept_overmark||[]).includes(o.input+'='+o.answer)),refused=answerTest.filter(o=>!accepted.includes(o));
    if(accepted.length)probeWarnings.push('seed='+seed+': '+named(accepted)+' scores full marks through an answer test (accepted by the card option accept-overmark; evidence: '+evidence.kind+')');
    if(refused.length) {
      const why=o=>o.reason==='answer-test-true'?(o.test+' of node '+o.node+' of '+o.prt+' returned true for it')
        :o.reason==='answer-test-false'?(o.test+' of node '+o.node+' of '+o.prt+' returned false and the marks hang on that result')
        :o.reason==='answer-dependent'?('the marks of '+o.prt+' change with the answer, at node '+o.node+' ('+o.test+')')
        :o.reason==='checker'?'the question has a block checker, which reads every input'
        :'the build could not show that no answer test took part'+(o.detail?': '+o.detail:'');
      const error=new Error('seed='+seed+': overmark-answertest: '+refused.map(o=>'the answer '+o.answer+' to '+o.input+' ('+why(o)+')').join(', ')
        +' scores full marks and the build could not show that the question gives them as written; no XML test of the question expects it (evidence: '+evidence.kind+'); add a question test that expects it, fix the response trees, or name the answer in the card option accept-overmark');
      error.code='overmark-answertest';error.evidence=evidence.kind;error.overmarked=refused;
      throw error;
    }
    // Messages of STACK that this build has no English text for: shown visibly on the card, reported to the build.
    const warnings=[...new Set([...teacherWarning,...slowGradeWarnings(question,seed,this.slowCalls),...unitNameWarnings(question),...probeWarnings,...(plan.warnings||[]),...tests.results.flatMap(r=>r.actual?.warnings||[]),...(teacher.warnings||[]),...probes.flatMap(p=>p.result?.warnings||[])])];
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
