// The text that the engine writes for an admitted learner answer (learnerSource) must be read by Maxima, with simp:false, as the
// same expression tree as the answer the learner typed. Needs CTM_STACK_NATIVE_PACKAGE (staged runtime-v4) and CTM_ADMISSION_ROOT
// (the folder with admission.js and admission-data.json of the installed ctm-checkers); it does not skip.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {createRequire} from 'node:module';
import {Worker, isMainThread, workerData, parentPort} from 'node:worker_threads';
const root = process.env.CTM_STACK_NATIVE_PACKAGE, admissionRoot = process.env.CTM_ADMISSION_ROOT;
const here = path.dirname(new URL(import.meta.url).pathname);
if (isMainThread) {
  assert.ok(root && fs.existsSync(root + '/package.json') && admissionRoot && fs.existsSync(admissionRoot + '/admission.js'),
    'learner-source needs CTM_STACK_NATIVE_PACKAGE and CTM_ADMISSION_ROOT; it does not skip');
  const require = createRequire(import.meta.url);
  const {learnerSource} = require('../../_extensions/ctm-stack/native/question-engine.js');
  const admission = require(path.join(admissionRoot, 'admission.js'))(JSON.parse(fs.readFileSync(path.join(admissionRoot, 'admission-data.json'))));
  // An input that allows a word that the engine never runs is refused when the plan is checked (question-engine.js), and the admission names those words.
  {
    const {Engine} = require('../../_extensions/ctm-stack/native/question-engine.js'), STACK = require('../../_extensions/ctm-stack/native/stack-pin.js');
    const data = JSON.parse(fs.readFileSync(path.join(admissionRoot, 'admission-data.json')));
    const plan = allowed => ({inputs: [{name: 'ans', type: 'algebraic', allowedWords: allowed}], native: {schema: 1, stackRevision: STACK, questionHash: 'a'.repeat(64)}});
    const engine = new Engine(async () => '', admission);
    // STACK's filter 002 runs before implicit multiplication and preserves the word restrictions.
    const read = (raw, settings = {}, names = []) => {
      const q = plan([]);
      Object.assign(q.inputs[0], settings);
      Object.assign(q.native, {feedbackNames:names, compiled:{}});
      const v = {schema:1, seed:1, env:{}, questionHash:q.native.questionHash};
      return engine.admit(q, v, {ans:raw}).admitted.ans;
    };
    for (let insertstars=0; insertstars<=7; insertstars++) {
      const raw='log_10(log10(x))';
      const admitted=read(raw,{insertstars});
      assert.equal(admitted.source,'lg(lg(x,10),10)');
      assert.equal(admitted.raw,raw);
    }
    for (const name of ['log_10','log10']) {
      for (const word of [name,'lg']) {
        assert.equal(read(name+'(x)',{forbiddenWords:[word],allowedWords:[name]}),undefined);
        assert.equal(read(name+'(x)',{},[word]),undefined);
      }
      assert.equal(read(name+'(x,y)'),undefined);
      assert.equal(read(name+'()'),undefined);
    }
    assert.equal(read('"log_10(x)"').source,'"log_10(x)"');
    assert.equal(read('log_2(x)'),undefined);
    assert.doesNotThrow(() => engine.check(plan(['deltax', 'abs'])));
    for (const word of ['af', 'tellsimpafter', 'lsum', 'apply', 'ctm_x', '%_C', 'eval_string', '?x'])
      assert.throws(() => engine.check(plan(['deltax', word])), /names a function or a variable that the native engine never runs/, word);
    assert.throws(() => new Engine(async () => '', {stackCommit: STACK}).check(plan(['deltax'])), /does not name the words/);
    assert.doesNotThrow(() => new Engine(async () => '', {stackCommit: STACK}).check(plan([])));
    assert.ok(data.UNSAFE_WORDS.includes('lsum') && data.FORBIDDEN_FUNCTIONS.includes('af'));
    // The admission data of ctm-checkers is written from the compiler's list: they are the same list.
    const {UNSAFE_WORDS} = await import('../../_extensions/ctm-stack/native/teacher-code.mjs');
    assert.deepEqual(data.UNSAFE_WORDS, UNSAFE_WORDS, 'the unsafe words of ctm-checkers are not the compiler\'s (node scripts/native-unsafe-symbols.mjs --checkers, then rebuild ctm-checkers)');
    // The admission ignores such a word: the answer is read as if it were not allowed.
    for (const [answer, word] of [['af(x)', 'af'], ['tellsimpafter(x)', 'tellsimpafter'], ['lsum(x)', 'lsum']])
      assert.notEqual(admission.admitExpression(answer, {allowedWords: [word]}).status, 'admitted', answer);
  }
  let seed = 12345;
  const rnd = n => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed % n; };
  const atom = () => ['a', 'b', 'c', 'x', 'y', '2', '3', '0.5', '10'][rnd(9)];
  const gen = depth => {
    if (depth <= 0) return atom();
    const k = rnd(14);
    const g = () => gen(depth - 1);
    if (k < 3) return g() + '+' + g() + (rnd(2) ? '+' + g() : '');
    if (k < 5) return g() + '*' + g() + (rnd(2) ? '*' + g() : '');
    if (k === 5) return g() + '-' + g() + (rnd(2) ? '-' + g() : '');
    if (k === 6) return g() + '/' + g() + (rnd(3) ? '' : '/' + g());
    if (k === 7) return g() + '^' + g() + (rnd(3) ? '' : '^' + g());
    if (k === 8) return '-' + g();
    if (k === 9) return '(' + g() + ')';
    if (k === 10) return ['sin', 'cos', 'exp', 'sqrt', 'log', 'abs'][rnd(6)] + '(' + g() + ')';
    if (k === 11) return (rnd(2) ? '[' : '{') + g() + ',' + g() + ',' + g() + (rnd(2) ? ']' : '}').replace(/^.*$/, m => m);
    if (k === 12) return g() + '=' + g();
    return 'matrix([' + g() + ',' + g() + '],[' + g() + ',' + g() + '])';
  };
  const corpus = ['a*b*c', 'a+b+c', 'a*(b*c)', '(a*b)*c', 'a-(b-c)', 'a-b-c', 'a/b/c', 'a/(b/c)', '2^3^4', '(2^3)^4', '-a*b', '-(a*b)', '-(a+b)', '-a^2', '(-a)^2',
    'a*b*c*d*e', '1+2+3+4', 'a+(b+c)+d', 'x^2-2*x+1', '-x-y-z', 'a*b/c*d', 'a*(b+c)*d', '(a+b)*(c+d)*(e+f)', 'sin(a+b+c)*cos(a*b*c)', '[a+b+c,a*b*c]', '{a,b,a*b*c}',
    'a+b+c=a*b*c', 'matrix([a,b,c],[1,2,3])', '3-2-1', '2*3*4', '-2-3', 'a^-b', 'a*-b', '1/2*3', '1/(2*3)', 'sqrt(a*b*c)', 'abs(-a-b-c)'];
  // The grammar the engine admits beyond the shared one (option `extended`, as STACK's own filters read it): relations,
  // factorial, strings and the calls of names that STACK lets a student call (names of one or two letters, and every name
  // of its map that is not forbidden). The default grammar still refuses them, so the shared golden vectors do not move.
  const extra = ['a<b', 'a<=b', 'a>=b', 'x>3', 'a#b', 'a+1<b*2', '(a<b)', '5!', 'n!', '(n+1)!', 'n!!', '2*n!', '"abc"', '"a b"', 'u(t)', 'f(x+1)', 'G(x,y)', 'lg(x)', 'u(t)*2',
    'f(g(x))', 'x(t)', 'a<b+c', '-a<b'];
  for (const raw of extra)
    assert.notEqual(admission.admitExpression(raw, {insertstars: 0, questionVariables: [], authorNames: [], forbiddenWords: []}).status, 'admitted', 'not extended: ' + raw);
  const answers = [...corpus, ...extra];
  while (answers.length < 420) answers.push(gen(1 + rnd(3)));
  const pairs = [];
  for (const raw of answers) {
    const r = admission.admitExpression(raw, {insertstars: 0, questionVariables: [], authorNames: [], forbiddenWords: [], extended: true});
    if (r.status !== 'admitted') { assert.ok(!extra.includes(raw), 'the extended grammar refused ' + raw + ': ' + JSON.stringify(r)); continue; }
    let text;
    try { text = learnerSource(r.tree); } catch (e) { continue; }
    pairs.push([raw, text]);
  }
  assert.ok(pairs.length >= 200, 'too few admitted answers: ' + pairs.length);
  const {results, shortNames} = await new Promise((resolve, reject) => {
    const w = new Worker(new URL(import.meta.url), {workerData: {root, pairs}});
    w.on('message', resolve); w.on('error', reject);
  });
  // The names of at most two characters that the runtime defines itself: the engine's list must be that list (a name that a library update added
  // would be a function that a learner can call and that nobody vetted), and the refused ones are refused, the others applied as typed.
  {
    const {RUNTIME_SHORT_NAMES, UNVETTED_SHORT_CALLS} = require('../../_extensions/ctm-stack/native/question-engine.js');
    assert.deepEqual([...shortNames].sort(), [...RUNTIME_SHORT_NAMES].sort(), 'the runtime defines other names of at most two characters than question-engine.js lists (RUNTIME_SHORT_NAMES)');
    for (const name of UNVETTED_SHORT_CALLS) assert.ok(RUNTIME_SHORT_NAMES.includes(name), name);
    for (const name of RUNTIME_SHORT_NAMES) {
      const r = admission.admitExpression(name + '(x)', {insertstars: 0, questionVariables: [], authorNames: [], forbiddenWords: [], extended: true});
      if (r.status !== 'admitted') continue;   // the shared admission does not read it as a call
      if (UNVETTED_SHORT_CALLS.has(name)) assert.throws(() => learnerSource(r.tree), /outside the native learner-call subset/, name);
      else assert.equal(learnerSource(r.tree), (name === 'ln' ? 'log' : name) + '(x)', name);   // ln is STACK's name of log
    }
  }
  // The admitted tree has no node for a parenthesis: an operand that the learner grouped on the left of the same operator, as in
  // (a*b)*c, is written as the n-ary a*b*c. That is the only difference allowed, and only where the two texts differ in their
  // parentheses alone.
  const plain = t => t.replace(/[()]/g, '');
  const grouped = results.filter(r => r.same === false && /\(/.test(r.raw) && plain(r.a) === plain(r.b));
  const differ = results.filter(r => r.same === false && !grouped.includes(r));
  assert.ok(grouped.every(r => /^\(|[*+(]\(/.test(r.raw)), 'only grouped operands may differ');
  assert.deepEqual(differ, [], differ.length + ' of ' + results.length + ' answers were written as a different tree');
  assert.ok(results.filter(r => r.same === true).length >= 190, 'too few answers compared');
  console.log('learner-source: ' + results.length + ' admitted answers, ' + results.filter(r => r.same).length + ' compared equal, ' + results.filter(r => r.same === null).length + ' not read by Maxima, ' + grouped.length + ' with a left-grouped operand written n-ary');
} else {
  const {openNode} = await import('../../_extensions/ctm-stack/native/node-runtime.mjs');
  const s = await openNode(workerData.root, {onOutput() {}});
  const q = t => '"' + t.replace(/\\/g, '\\\\').replace(/"/g, '\\"') + '"';
  const out = [];
  for (const [raw, text] of workerData.pairs) {
    // string() of an unsimplified tree shows every grouping that is in the tree, so equal strings are equal trees.
    const one = t => 'block([simp:false,r],r:errcatch(string(eval_string(' + q(t) + '))),if r=[] then "ERR" else first(r))';
    let a, b;
    try { a = String(s.evaluate(one(raw))); b = String(s.evaluate(one(text))); } catch (e) { out.push({raw, text, same: null}); continue; }
    out.push(a === '"ERR"' || a === 'ERR' ? {raw, text, a, same: null} : {raw, text, a, b, same: a === b});
  }
  // The names of at most two characters that the runtime defines as a function, a macro, an alias or an expression function (operators and verbs apart).
  const listing = String(s.evaluate('block([r:[]],for s in apropos("") do if symbolp(s) and slength(string(s))<=2 then (if ?fboundp(s)#false or ?mget(s,?mexpr)#false or ?mget(s,?mmacro)#false or ?get(s,?mfexpr\\*)#false or ?get(s,?alias)#false then r:endcons(string(s),r)),simplode(r," "))'));
  const shortNames = listing.split(' ').filter(name => /^[A-Za-z][A-Za-z0-9]?$/.test(name));
  parentPort.postMessage({results: out, shortNames});
}
