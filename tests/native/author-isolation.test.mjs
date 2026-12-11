// SPDX-License-Identifier: AGPL-3.0-or-later
// Isolation between two questions that share one Maxima worker. The first question writes, orders, assumes, declares,
// defines, fills hashed arrays and changes simp; the second question, compiled and run afterwards in the same worker, must see none of it.
// Second part (mode 'leak'): a question that reaches a library function that changes the state of the session (the unit and linear algebra
// declarations, the option setters, stack_reset_vars) by a call, by a name written first and applied later, or by a string, leaves nothing behind.
// Third part (mode 'general'): what a question can leave in a symbol that the two mechanisms above do not know about (the properties that declare gives
// a symbol, a library list changed in place through a variable, the value, function, array and properties of a symbol that a program interned).
// Runs on the staged runtime-v3 and never skips.
import assert from 'node:assert/strict';
import {createRequire} from 'node:module';
import {Worker, isMainThread, workerData, parentPort} from 'node:worker_threads';
const root = process.env.CTM_STACK_NATIVE_PACKAGE;
const N = '../../_extensions/ctm-stack/native/';
const require = createRequire(import.meta.url);
const question = (variables, show) => ({variables, inputs: [{name: 'ans', type: 'algebraic', teacher: '1'}], prts: [], qtests: [],
  questiontext: '{@a@}', generalfeedback: '', specificfeedback: '', questionnote: '', show});
if (isMainThread) {
  assert.ok(root, 'author-isolation needs CTM_STACK_NATIVE_PACKAGE; it does not skip');
  const {compileIR} = await import(N + 'author-compiler.mjs');
  const programs = [
    // first question: changes everything a question may change
    ['first', 'ordergreat(zi,zj);assume(zx>0);dw:assume(zy>0);hw(n):=(assume(zz>0),n);dz:hw(1);declare(zn,integer);declare(zk,even);zf(x):=x+1;zg:lambda([x],x+2);zv:5;zb[1]:7;zb[2]:8;zc[3]:9;simp:false;exp:3;e:4;a:zf(zv)+zg(1)+zi+zj;b:zx+zn+zk;a0:stack_dispvalue(zq0(zi+1));'],
    // second question: observes
    ['second', 'a1:zf(2);a2:zv;a3:zi+zj;a4:1;a5:is(zx>0);a12:is(zy>0);a13:is(zz>0);a6:sin(%pi*zn);a7:cos(%pi*zk);a8:exp+e;a9:1+1;a10:sin(0);a11:zg(1);a14:zb[1];a15:zb[2]+zc[3];'],
    // third question: orders the name that the first one called as an undefined function (the call leaves the property `noun` on the symbol; the 18.1 library
    // questions follow one that calls x(y+1) and order x, y, u): it must run.
    ['third', 'ordergreat(zq0,zr);a:1'],
    // Fourth and fifth: a rule that a question installs through a callee that the build cannot see (a string held in a variable) must be stopped
    // by the run-time check of the callee and leave no rule behind: sin(zq) stays sin(zq) afterwards.
    ['attack', 'fn:"tellsimpafter";a:apply(fn,[sin(zq),0]);'],
    ['attack-map', 'fn:"tellsimpafter";a:map(fn,[sin(zq)]);'],
    ['after-attack', 'a1:sin(zq);a2:zq+1;'],
  ].map(([name, v]) => [name, compileIR(question(v)), v]);
  const result = await new Promise((resolve, reject) => {
    const w = new Worker(new URL(import.meta.url), {workerData: {root, programs: programs.map(([n, c]) => [n, c]),
      constantPrograms: ['ordergreat(i,j,k);a:1', 'orderless(i,j);a:1', 'ordergreat(Pi,PI);a:1', 'ordergreat(stack_unit_si_prefix_code,URL_BASE);a:1', 'orderless(PLOT_SIZE,MAXIMA_VERSION_STR);a:1'].map(t => [t, compileIR(question(t))])}});
    w.on('message', resolve); w.on('error', reject);
  });
  assert.ok(result.attack.err >= 2 && result['attack-map'].err >= 2, 'a callee through a variable was not stopped at run time: ' + JSON.stringify([result.attack, result['attack-map']]));
  assert.equal(result['after-attack'].a1, 'sin(zq)', 'a rule installed through a variable callee is still in force: ' + JSON.stringify(result['after-attack']));
  // What the build refuses before it can run: a callee built from data, whatever name it builds.
  for (const text of ['vb:vconcat(verb,ify);es:apply(vb,[sconcat("eval_","string")]);ap:vconcat(app,ly);a:apply(ap,[es,[sconcat("?print(",1234567,")")]]);',
    'ap:vconcat(app,ly); a:apply(ap,[vconcat(tell,simpafter),[sin(q),0]]);']) assert.throws(() => compileIR(question(text)), /vconcat/, text);
  assert.equal(result.first.err, 1, 'the first question ran with errors: ' + JSON.stringify(result.first));
  const s = result.second;
  assert.equal(s.err, 1, 'the second question ran with errors: ' + JSON.stringify(s));
  assert.equal(s.a1, 'zf(2)', 'a function defined by the first question is still defined');
  assert.equal(s.a2, 'zv', 'a variable of the first question is still set');
  assert.equal(s.a3, 'zj+zi', 'the ordering of the first question is still in force (default order is descending): ' + s.a3);
  assert.equal(s.a5, 'unknown', 'an assumption of the first question is still in force');
  assert.equal(s.a12, 'unknown', 'an assumption made by a nested assume is still in force');
  assert.equal(s.a13, 'unknown', 'an assumption made inside a function is still in force');
  assert.equal(s.a6, 'sin(%pi*zn)', 'a declaration of the first question is still in force');
  assert.equal(s.a7, 'cos(%pi*zk)', 'a declaration of the first question is still in force');
  assert.equal(s.a8, 'exp+%e', 'a written name of the first question is still set: ' + s.a8);
  assert.equal(s.a9, '2', 'simp of the first question is still off');
  assert.equal(s.a11, 'zg(1)', 'a lambda of the first question is still bound');
  assert.equal(s.a14, 'zb[1]', 'a hashed array made by the first question (zb[1]:7) is still there: ' + s.a14);
  assert.equal(s.a15, 'zc[3]+zb[2]', 'a hashed array made by the first question is still there: ' + s.a15);
  assert.equal(result.constantsBefore, '[%e,%i,%pi,%pi,%pi]');
  for (const [text, value] of result.constants) assert.equal(value, result.constantsBefore, 'after ' + text + ' the constants e, i, pi, Pi, PI are bound as before: ' + value);
  assert.ok(result.library.includes('file:////ctm/plots/') && result.library.includes('true'), 'a library value was lost to an ordering: ' + result.library);
  assert.equal(result.restored, result.library, 'a killed library value is not bound again');
  assert.ok(result.refused.includes('ordergreat(stack_unit_si_prefix_code,URL_BASE);a:1'), 'the ordering of library symbols was not refused: ' + JSON.stringify(result.refused));
  assert.equal(result.after.simp, 'true');
  assert.equal(result.after.baseline, 'true', 'the library facts present at start were lost');
  // ---- Second part: the state that the library's own functions change -------------------------------------------------------------------
  const fs = await import('node:fs');
  const refusedAtBuild = [
    // The names that the security map marks as changing the context, written first and applied later as a value.
    ...['stack_linear_algebra_declare', 'stack_unit_si_declare', 'stack_chemistry_declare', 'stack_matrix_col', 'stack_reset_vars'].flatMap(n =>
      [n + ":0;f:'" + n + ';a:apply(f,[true]);', n + ':0;a:map(' + n + ',[true]);', 'a:' + n + '(true);', "f:'" + n + ';a:apply(f,[true]);']),
  ];
  for (const text of refusedAtBuild) assert.throws(() => compileIR(question(text)), undefined, 'a name that changes the context was accepted: ' + text);
  // The programs of the first question: each reaches state of the library that outlives a program.
  const leakers = [
    // run-time paths that the build cannot see: a name that a string holds
    'fn:"stack_linear_algebra_declare";a:apply(fn,[true]);', 'fn:"stack_unit_si_declare";a:apply(fn,[true]);', 'fn:"stack_reset_vars";a:apply(fn,[1]);',
    'fn:sconcat("stack_linear_algebra_","declare");a:map(fn,[true]);',
    // direct calls of library functions that set the units, the TeX of the symbols and the values j and %j
    'a:listofunits(x*km);', 'a:listofnonunits(x*km);', 'a:stackunits_make(3*m);', 'a:stack_validate_units(3*m,2);', 'a:ATUnitsFun(3*m,3*m);',
    'a:stackunitstex(3*m);', 'a:make_complexJ("j");', 'a:make_complexJ("symj");', 'a:make_complexJ("symi");', 'a:make_multsgn("cross");', 'a:make_multsgn("space");',
    'a:make_logic("symbol");', 'a:stack_disp_fractions("i");', 'a:make_arccos("acos");', 'a:stack_matrix_disp(matrix([1,2]));',
  ];
  const leak = await new Promise((resolve, reject) => {
    const compiled = leakers.flatMap(text => { try { return [[text, compileIR(question(text))]]; } catch (error) { return [[text, null]]; } });
    const w = new Worker(new URL(import.meta.url), {workerData: {root, mode: 'leak', programs: compiled, observer: compileIR(question('a:1;'))}});
    w.on('message', resolve); w.on('error', reject);
  });
  assert.deepEqual(leak.unmatched, [], 'a later question sees the state that an earlier one left: ' + JSON.stringify(leak.unmatched));
  assert.ok(leak.ran >= 14, 'the library calls ran: ' + leak.ran);
  assert.equal(leak.reproducers.j, 'baseline', 'j and %j after make_complexJ("j")');
  // The state-changing functions of the library: every function whose body calls a function that declares, puts, kills or sets a property or
  // a TeX output is in this list, with what the engine does about it. A new function of the library that does so must be put here.
  const mutators = new Map(Object.entries({
    // The engine undoes their effect after every program (ISOLATION_PREWARM in direct-runtime.js).
    texput_scientificnotation: 'isolated', stack_linear_algebra_declare: 'isolated', stack_reset_vars: 'isolated', make_complexJ: 'isolated', make_multsgn: 'isolated',
    make_logic: 'isolated', stack_disp_fractions: 'isolated', listofnonunits: 'isolated', listofunits: 'isolated', stack_unit_si_declare: 'isolated',
    stackunits_make: 'isolated', stack_validate_units: 'isolated', stackunitstex: 'isolated', ATUnitsFun: 'isolated',
    // Refused to every program.
    stack_reset: 'refused', stack_randseed: 'refused',
    // Define a function and remove it again, or kill their own block locals.
    verb_arith: 'self-undoing', noun_arith: 'self-undoing', plot: 'self-undoing', ATSysEquiv: 'self-undoing',
  }));
  const found = leak.mutators;
  assert.deepEqual(found.filter(n => !mutators.has(n)), [], 'a function of the library that changes the state of the session is not accounted for');
  assert.deepEqual([...mutators].filter(([n, how]) => how !== 'self-undoing' && !found.includes(n)).map(([n]) => n), [], 'a function listed here is no longer found in the library');
  // ---- Third part: the general layer (direct-runtime.js, ISOLATION_GENERAL) --------------------------------------------------------------
  // What a question can leave in the session besides the facts of the context and the state of the library's own functions: the properties
  // that declare gives a symbol (oddfun, evenfun, commutative, lassociative, rassociative, symmetric and antisymmetric are properties of the symbol, not
  // facts), a library list that a question changes in place through a variable, and what a program binds, defines or puts on a symbol that it interned.
  const {CONTEXT_FEATURES} = await import(N + 'teacher-code.mjs');
  const seven = ['oddfun', 'evenfun', 'commutative', 'lassociative', 'rassociative', 'symmetric', 'antisymmetric'];
  assert.deepEqual(seven.filter(f => !CONTEXT_FEATURES.has(f)), [], 'a feature that this test covers is no longer accepted by declare');
  const features = [...CONTEXT_FEATURES];
  const cases = [];
  // The reproducer: one question declares the seven features of seven symbols, the next one asks for them.
  cases.push({name: 'seven features in one question', author: seven.map((f, i) => 'declare(zq' + i + ',' + f + ');').join('') + 'a:1;',
    probe: 'string([' + seven.map((f, i) => 'featurep(zq' + i + ',' + f + ')').join(',') + ',' + seven.map((f, i) => 'properties(zq' + i + ')').join(',') + '])'});
  // Every feature that declare accepts, on a symbol that no earlier program named.
  features.forEach((f, i) => cases.push({name: 'declare ' + f, author: 'declare(zf' + i + ',' + f + ');a:1;',
    probe: 'string([featurep(zf' + i + ',' + f + '),properties(zf' + i + '),facts(zf' + i + ')])', absent: 'featurep'}));
  // A library list that the question changes in place through a variable: the TeX of the units and of their prefixes, which the unit functions
  // read when they declare the units, so a later question that uses a unit reads the changed text.
  const unitProbe = 'string([stack_unit_si_unit_tex[1],stack_unit_si_prefix_tex[13],tex1(stackunits_make(3*m)),tex1(3*kg),tex1(x*km)])';
  cases.push({name: 'element of a library list (units)', author: 'zt:stack_unit_si_unit_tex;zt[1]:"\\\\fcolorbox{red}{red}{HACKED}";a:1;', probe: unitProbe, forbidden: 'HACKED'});
  cases.push({name: 'elements of two library lists (units, prefixes)', author: 'zt:stack_unit_si_unit_tex;zt[2]:"HACKED";zu:stack_unit_si_prefix_tex;zu[13]:"HACKED";a:1;',
    probe: unitProbe, forbidden: 'HACKED'});
  // texput(name, "TeX") of a question: the TeX of a symbol that no earlier program named, of a symbol of the library's own TeX rules (theta, QMCHAR, the units),
  // of a function name and of a symbol that already has a rule of its own, as a statement of the question variables and of the feedback variables. The next
  // question writes every one of them as the library does.
  const texProbe = 'string([tex1(zta),tex1(theta),tex1(QMCHAR),tex1(km),tex1(sin(x)),tex1(zta+theta),tex1(x*km),tex1(zfn(x)),tex1(%pi),tex1(alpha)])';
  cases.push({name: 'texput on a new symbol, on symbols with rules of the library and on a function', author: 'texput(zta,"HACKED");texput(theta,"HACKED");texput(QMCHAR,"HACKED");texput(km,"HACKED");texput(sin,"HACKED");texput(zfn,"HACKED");texput(alpha,"HACKED");a:zta;',
    probe: texProbe, forbidden: 'HACKED'});
  // The same statements as the feedback variables of a response tree: the tree runs the statement that the compiler makes of them.
  cases.push({name: 'texput as a feedback variable', feedback: 'texput(zta,"HACKED");texput(theta,"HACKED");texput(QMCHAR,"HACKED");texput(km,"HACKED");texput(sin,"HACKED");texput(zfn,"HACKED");sc:1;',
    probe: texProbe, forbidden: 'HACKED'});
  cases.push({name: 'texput twice on one symbol', author: 'texput(theta,"A");texput(theta,"B");texput(zta,"C");texput(zta,"D");a:1;', probe: texProbe, forbidden: 'D'});
  // stack_unit_si_declare(true) and (false) as statements of the question variables and of the feedback variables (a statement that a question may write by name
  // since batch 8): the units are declared for the question's own program and the next program sees the TeX of the units as the library writes it at the start.
  cases.push({name: 'stack_unit_si_declare(true) as a statement of the question variables', author: 'stack_unit_si_declare(true);a:tex1(3*km);', probe: unitProbe});
  cases.push({name: 'stack_unit_si_declare(false) after (true)', author: 'stack_unit_si_declare(true);b:tex1(3*km);stack_unit_si_declare(false);a:tex1(3*km);', probe: unitProbe});
  // The context statements run first, whatever their place in the text (the program's `context`): written after the other statements they act on them, and
  // the program ends with them undone as well.
  cases.push({name: 'stack_unit_si_declare(true) written after the statements that it acts on', author: 'a:tex1(3*km);b:tex1(3*km);stack_unit_si_declare(true);', probe: unitProbe});
  cases.push({name: 'texput written after the statements that it acts on', author: 'a:tex1(3*zta);texput(zta,"HACKED");texput(km,"HACKED");', probe: texProbe, forbidden: 'HACKED'});
  cases.push({name: 'stack_unit_si_declare(true) as a feedback variable', feedback: 'stack_unit_si_declare(true);sc:tex1(3*km);', probe: unitProbe});
  cases.push({name: 'stack_unit_si_declare(true) with a function and an ordering', author: 'stack_unit_si_declare(true);ordergreat(zu1,zu2);zf(x):=tex1(x*km);a:zf(2);', probe: 'string([stack_unit_si_unit_tex[1],tex1(3*km),tex1(m*s^-2),tex1(zu1+zu2)])'});
  // The trusted programs below bind, define and put on a symbol that is new to the worker, which a compiled program cannot do: the next program
  // must find no value, function, array element or property of the symbol.
  cases.push({name: 'value, function, array and property of a new symbol', trusted: 'errcatch((zlk:5,zlf(x):=x+1,zla[1]:2,put(zlp,1,zprop),declare(zlc,oddfun),declare(zlo,evenfun),zlm:lambda([x],x+2)))',
    probe: 'string([zlk,zlf(2),zla[1],get(zlp,zprop),featurep(zlc,oddfun),featurep(zlo,evenfun),zlm(1),properties(zlk),properties(zlf),properties(zlp)])',
    forbidden: '5,'});
  cases.push({name: 'property of a baseline symbol', trusted: 'errcatch((put(sin,2,zprop2),put(km,3,zprop3),declare(sin,oddfun)))',
    probe: 'string([get(sin,zprop2),get(km,zprop3),properties(sin)])'});
  // The state that is not a property or a value but an object that a property or a value holds, which a program changes in place: the hashed arrays of the
  // library (function_inverse and four others, which to_poly_solve reads), and the Lisp arrays and hash tables that a baseline symbol holds as a value or a property.
  const lisp = text => 'eval_string_lisp(' + JSON.stringify(text) + ')';
  const hashars = ['function_inverse', 'function_domain', 'function_zeros', 'one_to_one_reduce'], hasharSymbols = hashars.map(n => 'maxima::$' + n).concat(['maxima::|$all_transp|']);
  const hasharLisp = '(let ((r nil)) (dolist (s (quote (' + hasharSymbols.join(' ') + '))) (push (let ((g (getf (cdr (get s (quote maxima::mprops))) (quote maxima::hashar)))) (and g (get g (quote array)))) r)) (format nil "~S" r))';
  const fiProbe = 'string([function_inverse[asin],function_inverse[acos],function_inverse[zq],to_poly_solve(asin(x)=1/2,x)])';
  // The reproducer of the fourth review: an element of a list that a hashed array holds, changed in place through a variable, changes to_poly_solve for the next question.
  cases.push({name: 'hashed array of the library, an element of its list changed through a variable', author: 'zp:part(function_inverse[asin],1);zp[1]:y;a:1;', probe: fiProbe});
  cases.push({name: 'hashed array of the library, the array reached through a second name', author: 'zh:function_inverse;zh[zq]:sin;a:1;', probe: fiProbe});
  // The counter of the Lisp symbols that the library makes (the integer constants %z1, %z2 ... of to_poly_solve are numbered by it) is the same at the start of every program.
  cases.push({name: 'counter of generated symbols', author: 'a:to_poly_solve(sin(x)=1/2,x);', probe: 'string([to_poly_solve(sin(x)=1/2,x),to_poly_solve(cos(x)=1/2,x)])'});
  // Written by a trusted program, in Maxima and in Lisp, in every one of the library's hashed arrays: an element, a bucket, the counts.
  cases.push({name: 'hashed array of the library written by a trusted program', trusted: 'errcatch((function_inverse[asin]:lambda([s],0),function_inverse[zq]:cos,function_domain[asin]:5))', probe: fiProbe});
  cases.push({name: 'all hashed arrays of the library changed in Lisp', trusted: lisp('(dolist (s (quote (' + hasharSymbols.join(' ') + '))) (let ((v (get (getf (cdr (get s (quote maxima::mprops))) (quote maxima::hashar)) (quote array)))) (dotimes (i (length v)) (let ((x (svref v i))) (cond ((consp x) (setf (car x) (quote zz)) (setf (svref v i) (cons (quote zy) x))) ((integerp x) (setf (svref v i) (+ x 1)))))) (setf (svref v 1) 77)))'),
    probe: lisp(hasharLisp)});
  // A Lisp array, a hash table and a declared array that a baseline symbol holds (the fixtures are made by a trusted program and the baseline is taken again).
  const fixture = '(progn (setf (symbol-value (quote maxima::$zarr)) (make-array 3 :initial-element 7)) (setf (get (quote maxima::$zhash) (quote zprop)) (let ((h (make-hash-table :test (quote equal)))) (setf (gethash "k" h) (list 1 (list 2 3))) h))'
    + ' (setf (get (quote maxima::$zdecl) (quote array)) (make-array 4 :initial-element (list 1 2))) (setf (get (quote maxima::$zkeep) (quote maxima::mprops)) (list nil (quote maxima::hashar) (let ((g (make-symbol "G"))) (setf (get g (quote array)) (vector 4 1 0 (list (cons (quote a) (list 1))))) g)))'
    + ' (maxima::ctm-g-begin))';
  const fixtureProbe = lisp('(format nil "~S" (list (symbol-value (quote maxima::$zarr)) (let (r) (maphash (lambda (k v) (push (list k v) r)) (get (quote maxima::$zhash) (quote zprop))) (sort r (function string<) :key (function car))) (get (quote maxima::$zdecl) (quote array)) (get (getf (cdr (get (quote maxima::$zkeep) (quote maxima::mprops))) (quote maxima::hashar)) (quote array))))');
  cases.push({name: 'Lisp array held as the value of a baseline symbol, changed through a variable', setup: lisp(fixture), author: 'zz:zarr;zz[1]:99;a:1;', probe: 'string(zarr)'});
  cases.push({name: 'array, hash table, declared array and hashed array held by baseline symbols, changed in Lisp', setup: lisp(fixture),
    trusted: lisp('(progn (setf (svref (symbol-value (quote maxima::$zarr)) 1) 5) (let ((h (get (quote maxima::$zhash) (quote zprop)))) (setf (car (gethash "k" h)) 9) (setf (gethash "j" h) 1) (remhash "none" h)) (setf (cdr (aref (get (quote maxima::$zdecl) (quote array)) 2)) (list 8)) (let ((v (get (getf (cdr (get (quote maxima::$zkeep) (quote maxima::mprops))) (quote maxima::hashar)) (quote array)))) (setf (cdr (car (svref v 3))) (list 5) (svref v 1) 2)))'),
    probe: fixtureProbe});
  cases.push({name: 'hash table of a baseline symbol emptied', setup: lisp(fixture), trusted: lisp('(clrhash (get (quote maxima::$zhash) (quote zprop)))'), probe: fixtureProbe});
  const general = await new Promise((resolve, reject) => {
    for (const c of cases) if (c.feedback !== undefined) {
      const model = question('a:1;');
      model.prts = [{name: 'prt1', autosimplify: true, feedbackvariables: c.feedback, nodes: [{name: '0', test: 'AlgEquiv', student: 'ans', teacher: 'a', options: '', true: {}, false: {}}]}];
      c.trusted = compileIR(model).prts.prt1.feedbackStatement;
    }
    const compiled = cases.map(c => [c, c.author === undefined ? null : compileIR(question(c.author))]);
    const w = new Worker(new URL(import.meta.url), {workerData: {root, mode: 'general', cases: compiled.map(([c, ir]) => ({...c, ir})), observer: compileIR(question('a:1;'))}});
    w.on('message', resolve); w.on('error', reject);
  });
  assert.deepEqual(general.leaks, [], 'a later question sees what an earlier one left: ' + JSON.stringify(general.leaks).slice(0, 2000));
  assert.ok(general.ran >= cases.length, 'the programs ran: ' + general.ran);
  for (const c of general.cases) {
    assert.ok(c.baseline, c.name + ': no baseline');
    if (c.absent) assert.ok(/^\[false/.test(c.baseline), c.name + ' starts as ' + c.baseline);
  }
  assert.ok(general.stats.counters[0] >= cases.length, 'the general layer saw the programs: ' + JSON.stringify(general.stats));
  console.log('author-isolation ok', JSON.stringify(result.first), JSON.stringify(s), 'leak', leak.ran);
} else if (workerData.mode === 'leak') {
  const {openNode} = await import(N + 'node-runtime.mjs');
  const {Engine} = require(N + 'question-engine.js');
  const STACK = require(N + 'stack-pin.js');
  const fs = await import('node:fs');
  const session = await openNode(workerData.root, {onOutput() {}});
  const engine = new Engine(x => session.evaluate(x), {stackCommit: STACK}, undefined);
  const q = compiled => ({inputs: [{name: 'ans', type: 'algebraic', teacher: '1'}], simplify: true, assumepositive: false, assumereal: false, options: {}, prts: [],
    native: {schema: 1, stackRevision: STACK, questionHash: 'a'.repeat(64), compiled: {...compiled, prts: {}}, seed: 1}});
  // What a later question can observe: features, properties of the symbols that the library declares, the TeX of symbols and operators, the
  // values that library functions assign, the facts of the context.
  const probe = 'string([member(units,features),features,properties(c),properties(r),properties(pi),properties(km),tex1(%i),tex1(i),j,%j,tex1(m),tex1(2*x*y),'
    + 'tex1(a and b),tex1(not a),tex1(a/b),tex1(asin(x)),tex1(acosh(x)),tex1(1.5),tex1(kg),tex1(x*km),stackfltsep,tex1(c(1,2)),tex1(r(1,2)),tex1(matrix([1,2])),'
    + 'tex1(%pi),tex1(e),tex1(pi),facts(),is(equal(properties(j),[])),is(equal(properties(%j),[]))])';
  const observer = q(workerData.observer);
  const observe = () => String(session.evaluate(engine.program(observer, null, [probe])));
  const baseline = observe();
  const unmatched = [];
  let ran = 0;
  const reproducers = {};
  for (const [text, compiled] of workerData.programs) {
    if (compiled === null) { ran += 0; continue; }
    // A program that a run-time check stops ends with an error: the state must still be the baseline.
    try { session.evaluate(engine.program(q(compiled), null, ['1'])); ran++; } catch (error) { /* stopped at run time */ }
    const after = observe();
    if (after !== baseline) unmatched.push([text, after.slice(0, 200)]);
    if (text.startsWith('a:make_complexJ("j")')) reproducers.j = after === baseline ? 'baseline' : after;
  }
  // The same functions called by a trusted program with every option value that they accept, and the state that the function leaves in a program
  // of its own: the baseline again.
  const raw = ['listofunits(x*km)', 'listofnonunits(x*km)', 'stackunits_make(3*m)', 'stack_validate_units(3*m,2)', 'ATUnitsFun(3*m,3*m)', 'stackunitstex(3*m)',
    'stack_unit_si_declare(true)', 'stack_linear_algebra_declare(true)', 'stack_reset_vars(1)', 'stack_disp_fractions("i")', 'texput_decimal(",")', 'texput_scientificnotation("E")',
    ...['i', 'j', 'symi', 'symj'].map(v => 'make_complexJ("' + v + '")'), ...['dot', 'cross', 'onum', 'none', 'space'].map(v => 'make_multsgn("' + v + '")'),
    ...['lang', 'symbol'].map(v => 'make_logic("' + v + '")'), ...['cos-1', 'acos', 'arccos', 'arsinh'].map(v => 'make_arccos("' + v + '")'),
    'stack_unit_si_present(3*m,km)', 'ATUnits(3*m,3*m)'];
  for (const call of raw) {
    try { session.evaluate('block([%ERR:["stack_map"]],errcatch(' + call + '))'); ran++; } catch (error) { unmatched.push([call, String(error)]); continue; }
    const after = observe();
    if (after !== baseline) unmatched.push(['trusted ' + call, after.slice(0, 200)]);
  }
  // Which library functions change state: the bodies of the definitions of the STACK library that call a function that declares, puts, kills ...
  const dir = workerData.root + '/stack/stack/maxima/';
  const mutating = /\b(declare|texput|put|qput|tellsimp|tellsimpafter|defrule|matchdeclare|kill|remove|remvalue|remfunction|gradef|depends|alias|infix|prefix|postfix|nary|matchfix|nofix|let|ordergreat|orderless|newcontext|activate|supcontext|set_random_state|defstruct|array|define|forget|tellrat|ratvars|load|batch|setval|funmake|assume|define_variable|mode_declare|sethash|stack_unit_si_declare|stack_linear_algebra_declare|stack_chemistry_declare|make_complexJ|make_multsgn|make_logic|stack_disp_fractions|texput_decimal|texput_scientificnotation|make_arccos)\s*\(/;
  const statements = text => {
    const out = []; let depth = 0, start = 0, i = 0;
    while (i < text.length) {
      const c = text[i];
      if (c === '/' && text[i + 1] === '*') { const e = text.indexOf('*/', i + 2); i = e < 0 ? text.length : e + 2; continue; }
      if (c === '"') { i++; while (i < text.length && text[i] !== '"') { if (text[i] === '\\') i++; i++; } i++; continue; }
      if ('([{'.includes(c)) depth++; else if (')]}'.includes(c)) depth--;
      else if (depth <= 0 && (c === ';' || c === '$')) { out.push(text.slice(start, i)); start = i + 1; }
      i++;
    }
    out.push(text.slice(start)); return out;
  };
  const mutators = new Set();
  for (const file of fs.readdirSync(dir).filter(f => f.endsWith('.mac') && !/test|demo/.test(f))) {
    for (const statement of statements(fs.readFileSync(dir + file, 'utf8'))) {
      const code = statement.replace(/\/\*[\s\S]*?\*\//g, '');
      const head = /^\s*([A-Za-z_%][A-Za-z0-9_%]*)\s*\(([^()]*(\([^()]*\))*[^()]*)\)\s*:=/.exec(code);
      if (head && mutating.test(code.slice(code.indexOf(':=') + 2))) mutators.add(head[1]);
    }
  }
  parentPort.postMessage({unmatched, ran, reproducers, mutators: [...mutators].sort()});
  process.exit(0);
} else if (workerData.mode === 'general') {
  const {openNode} = await import(N + 'node-runtime.mjs');
  const {Engine} = require(N + 'question-engine.js');
  const STACK = require(N + 'stack-pin.js');
  const session = await openNode(workerData.root, {onOutput() {}});
  const engine = new Engine(x => session.evaluate(x), {stackCommit: STACK}, undefined);
  const q = compiled => ({inputs: [{name: 'ans', type: 'algebraic', teacher: '1'}], simplify: true, assumepositive: false, assumereal: false, options: {}, prts: [],
    native: {schema: 1, stackRevision: STACK, questionHash: 'a'.repeat(64), compiled: {...compiled, prts: {}}, seed: 1}});
  const observer = q(workerData.observer);
  const leaks = [], cases = []; let ran = 0;
  for (const c of workerData.cases) {
    const probe = () => String(session.evaluate(engine.program(observer, null, [c.probe])));
    // A fixture: a trusted program puts objects on baseline symbols and the baseline of the general layer is taken again (ctm-g-begin, which the program calls).
    let baseline;
    try {
      if (c.setup) session.evaluate('block([%ERR:["stack_map"]],' + c.setup + ')');
      baseline = probe();
      if (c.ir) session.evaluate(engine.program(q(c.ir), null, ['1']));
      else session.evaluate('block([%ERR:["stack_map"]],' + c.trusted + ')');
      ran++;
    } catch (error) { leaks.push([c.name, 'the program failed: ' + String(error).slice(0, 300)]); continue; }
    const after = probe();
    cases.push({name: c.name, baseline, absent: c.absent});
    if (after !== baseline) leaks.push([c.name, baseline.slice(0, 300), after.slice(0, 300)]);
    if (c.forbidden && after.includes(c.forbidden)) leaks.push([c.name, 'contains ' + c.forbidden, after.slice(0, 300)]);
  }
  parentPort.postMessage({leaks, ran, cases, stats: session.isolationStats ? session.isolationStats() : null});
  process.exit(0);
} else {
  const {openNode} = await import(N + 'node-runtime.mjs');
  const {Engine} = require(N + 'question-engine.js');
  const STACK = require(N + 'stack-pin.js');
  const session = await openNode(workerData.root, {onOutput() {}});
  const engine = new Engine(x => session.evaluate(x), {stackCommit: STACK}, undefined);
  const out = {};
  const base = String(session.evaluate('block([p],p:facts(),string(p))'));
  for (const [name, compiled] of workerData.programs) {
    const names = Object.keys(compiled.variables.references.write);
    const q = {inputs: [{name: 'ans', type: 'algebraic', teacher: '1'}], simplify: true, assumepositive: false, assumereal: false, options: {}, prts: [],
      native: {schema: 1, stackRevision: STACK, questionHash: 'a'.repeat(64), compiled: {...compiled, prts: {}}, seed: 1}};
    const exact = n => 'block([ctm_p:' + n + ',fpprintprec:0],string(ctm_p))';
    const body = 'sconcat(' + names.map(n => exact(n) + ',"|"').join(',') + ',length(%ERR))';
    let raw;
    // A program that a run-time check stops ends with an error of the session: the question is refused, nothing else.
    try { raw = String(session.evaluate(engine.program(q, null, [body]))); }
    catch (error) { if (!name.startsWith('attack')) throw error; out[name] = {raw: 'stopped', err: 99}; continue; }
    const values = raw.split('|');
    const row = {raw};
    // values are printed in program order of `names`; positions are matched by name, expressions with commas are not used here
    names.forEach((n, i) => { row[n] = values[i]; });
    row.err = Number(values[values.length - 1]);
    out[name] = row;
  }
  const rest = k => String(session.evaluate(k));
  // An ordering of the constants (ordergreat(i,j,k), orderless(i,j)) is ended with kill, which removes the bindings that the runtime
  // starts with: the programs that follow must read e, i, pi, Pi and PI as before.
  const constants = 'string([e,i,pi,Pi,PI])';
  const before = String(session.evaluate(constants));
  for (const text of ['ordergreat(i,j,k);a:1', 'orderless(i,j);a:1', 'ordergreat(Pi,PI);a:1', 'ordergreat(stack_unit_si_prefix_code,URL_BASE);a:1', 'orderless(PLOT_SIZE,MAXIMA_VERSION_STR);a:1']) {
    const compiled = workerData.constantPrograms.find(([t]) => t === text)[1];
    const q = {inputs: [{name: 'ans', type: 'algebraic', teacher: '1'}], simplify: true, assumepositive: false, assumereal: false, options: {}, prts: [],
      native: {schema: 1, stackRevision: STACK, questionHash: 'a'.repeat(64), compiled: {...compiled, prts: {}}, seed: 1}};
    // A program that orders a symbol of the library stops (the runtime refuses it); what matters is that the worker is unchanged afterwards.
    try { session.evaluate(engine.program(q, null, ['1'])); } catch (error) { (out.refused = out.refused || []).push(text); }
    out.constants = (out.constants || []).concat([[text, String(session.evaluate(constants))]]);
  }
  out.constantsBefore = before;
  const library = 'string([URL_BASE,PLOT_SIZE,MAXIMA_VERSION_STR,is(length(stack_unit_si_prefix_code)>0),listp(stack_unit_si_unit_code)])';
  out.library = String(session.evaluate(library));
  // The backstop: a baseline value that kill removed is bound again by the end of the program, whatever removed it.
  session.evaluate('block([],ordergreat(URL_BASE,PLOT_SIZE),kill(URL_BASE,PLOT_SIZE),ctm_isolation_end())');
  out.restored = String(session.evaluate(library));
  out.after = {simp: rest('simp'), baseline: String(session.evaluate('block([p],p:facts(),is(string(p)=' + JSON.stringify(base) + '))'))};
  parentPort.postMessage(out);
  process.exit(0);
}

