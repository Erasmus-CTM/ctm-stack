// SPDX-License-Identifier: AGPL-3.0-or-later
// The Parsons (drag-and-drop) input of a native question: the strict reader of the learner's JSON, the [[parsons]] block, the build's refusals,
// the admission of an answer as one inert Maxima string, and the teacher answer. Nothing here runs Maxima.
import assert from 'node:assert/strict';
import test from 'node:test';
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import {compileIR} from '../../_extensions/ctm-stack/native/author-compiler.mjs';
const require = createRequire(import.meta.url);
const NativeParsons = require('../../_extensions/ctm-stack/native/parsons-answer.js');
const {Engine, maximaString} = require('../../_extensions/ctm-stack/native/question-engine.js');
const vectors = JSON.parse(readFileSync(new URL('./parsons-vectors.json', import.meta.url), 'utf8'));

// The same vectors are read by the shared widget (ctm-libs) and by ctm-checkers: the three refuse the same texts. Keep the files identical.
test('the shared vectors: this reader accepts and refuses what the editor and the grader do', () => {
  assert.ok(vectors.length >= 70);
  for (const vector of vectors) {
    const text = vector.pad ? vector.text.replace('{PAD}', 'x'.repeat(vector.pad)) : vector.text;
    let ok = true;
    try { NativeParsons.readAnswer(text, vector.spec); } catch (error) { ok = false; }
    assert.equal(ok, vector.ok, vector.name);
  }
});

const PROOF = {keys: ['a', 'b', 'c'], columns: 1, rows: null, clone: false, log: false};
test('the newest state is written again from what was read', () => {
  const read = NativeParsons.readAnswer('[[ {"available" : ["c"], "used":[[["a","b"]]]}, 5 ]]', PROOF);
  assert.equal(read.first, '[{"used":[[["a","b"]]],"available":["c"]},5]');
});

test('hostile answers are refused before anything is made of them', () => {
  const hostile = [
    '', '[]', '{}', 'null', '[[{"used":[[["a"]]],"available":[]},0]', '[[{"used":[[["a"]]],"available":[],"x":1},0]]',
    '[[{"used":[[["z"]]],"available":[]},0]]',                       // a key that is not the question's
    '[[{"used":[[["a","a"]]],"available":[]},0]]',                   // a repeated key
    '[[{"used":[[["a"]]],"available":["a"]},0]]',                    // in both lists
    '[[{"used":[[[1]]],"available":[]},0]]', '[[{"used":[[[null]]],"available":[]},0]]', '[[{"used":[[[["a"]]]],"available":[]},0]]',
    '[[{"used":[[["a"]]],"used":[[["b"]]],"available":[]},0]]',      // a repeated object key
    '[[{"used":[[["a"]]],"available":[]},0],[{"used":[[[]]],"available":["a","b","c"]},0]]',   // two states without log
    '[[{"used":[[["a\\"; stop();"]]],"available":[]},0]]', '[[{"used":[[["\\u0022$"]]],"available":[]},0]]',
    '[[{"used":[[[":lisp (quit)"]]],"available":[]},0]]', '[[{"used":[[["a"]]],"available":[]},-1]]', '[[{"used":[[["a"]]],"available":[]},"0"]]',
    '[[{"used":[[["a"]]],"available":[]},1e400]]', '[[{"used":[[["a"]]],"available":[]},0]]; $',
    '['.repeat(500) + ']'.repeat(500), '[[{"used":' + '['.repeat(40) + ']'.repeat(40) + ',"available":[]},0]]',
    '[[{"used":[[["' + 'a'.repeat(300000) + '"]]],"available":[]},0]]', 'x'.repeat(1 << 20),
  ];
  for (const text of hostile) assert.throws(() => NativeParsons.readAnswer(text, PROOF), undefined, text.slice(0, 60));
  assert.throws(() => NativeParsons.readAnswer('[[{"used":[[["__proto__"]]],"available":[]},0]]', {...PROOF, keys: ['a']}));
  assert.throws(() => NativeParsons.readAnswer('[[{"used":[[["constructor"]]],"available":[]},0]]', {...PROOF, keys: ['a']}));
});

test('the block: the widget specification of each mode, and what it refuses', () => {
  const proof = NativeParsons.blockSpec({input: 'ans1'}, '{"a":"First","b":"Second <i>step</i>","c":"Third"}');
  assert.equal(proof.mode, 'proof'); assert.equal(proof.columns, null, 'a proof has no columns: the widget shows STACK\'s header and names the list by it');
  assert.deepEqual(proof.items.map(i => i.key), ['a', 'b', 'c']); assert.equal(proof.items[1].text, 'Second <i>step</i>');
  const group = NativeParsons.blockSpec({input: 'ans1', columns: 2}, '{"a":"x","b":"y"}');
  assert.equal(group.mode, 'group'); assert.equal(group.columns, 2);
  const grid = NativeParsons.blockSpec({input: 'ans1', columns: 2, rows: 2, transpose: true, clone: true}, '{"a":"x","b":"y"}');
  assert.equal(grid.mode, 'grid'); assert.equal(grid.rows, 2); assert.equal(grid.transpose, true); assert.equal(grid.clone, true);
  const wrapped = NativeParsons.blockSpec({input: 'ans1', columns: 2}, JSON.stringify({steps: {a: 'x', b: 'y'}, headers: ['H1', 'H2'], available_header: 'Pool'}));
  assert.deepEqual(wrapped.headers, ['H1', 'H2']); assert.equal(wrapped.availableHeader, 'Pool');
  for (const [meta, content] of [
    [{input: 'ans1'}, ''], [{input: 'ans1'}, 'not json'], [{input: 'ans1'}, '[]'], [{input: 'ans1'}, '{}'],
    [{input: 'ans1'}, '{"1":"x","2":"y"}'],                            // keys that are all numbers
    [{input: 'ans1'}, '{"a":1}'], [{input: 'ans1'}, '{"a":"x","a":"y"}'], [{input: 'ans1'}, '{"a":{"b":"c"}}'],
    [{input: 'ans1', columns: 2}, JSON.stringify({steps: {a: 'x'}, headers: ['only one']})],
    [{input: 'ans1'}, JSON.stringify({steps: {a: 'x'}, options: {animation: 0}})],           // Sortable's own options are not passed on
  ]) assert.throws(() => NativeParsons.blockSpec(meta, content), undefined, JSON.stringify([meta, content]).slice(0, 80));
});

function parsonsQuestion(text, extra = {}) {
  return {variables: 'steps: ["a","b"];', inputs: [{name: 'ans1', type: 'parsons', teacher: '[["a"],["b"]]'}], prts: [], qtests: [], questiontext: text,
    generalfeedback: '', specificfeedback: '', questionnote: '', ...extra};
}
const BLOCK = '[[parsons input="ans1"]]{"a":"First","b":"Second"}[[/parsons]]';

test('a [[parsons]] block compiles, and the teacher answer is wrapped by the shape STACK reads it in', () => {
  const compiled = compileIR(parsonsQuestion(BLOCK));
  assert.deepEqual(compiled.parsonsInputs, ['ans1']);
  assert.match(JSON.stringify(compiled.texts.questiontext), /parsons/);
  assert.match(JSON.stringify(compiled), /parsons_answer/);
  assert.match(JSON.stringify(compiled), /group_answer/);
  assert.match(JSON.stringify(compiled), /match_answer/);
  // The ordering is chosen as STACK chooses it, by the text of the model answer starting with `[proof`; a list of two that is not a proof is no ordering.
  const teacher = compiled.inputTeachers.ans1;
  assert.match(teacher, /substring\(ctm_s,2,7\)="proof" then apply\(parsons_answer,ctm_ta\)/);
  assert.doesNotMatch(teacher, /length\(ctm_ta\)=2/);
  assert.match(teacher, /length\(ctm_ta\)=3 then apply\(group_answer/);
  assert.match(teacher, /length\(ctm_ta\)=4 then apply\(match_answer/);
  assert.match(teacher, /The model answer of the Parsons input is malformed/);
});

test('the build refuses by name what it does not implement', () => {
  const refused = (text, pattern, extra) => assert.throws(() => compileIR(parsonsQuestion(text, extra)), pattern, text);
  for (const option of ['version', 'overridecss', 'overridejs', 'style'])
    refused('[[parsons input="ans1" ' + option + '="x"]]{"a":"x","b":"y"}[[/parsons]]', new RegExp(option));
  refused('[[parsons input="ans1" bogus="1"]]{"a":"x","b":"y"}[[/parsons]]', /bogus/);
  refused('[[parsons]]{"a":"x","b":"y"}[[/parsons]]', /input/);
  refused('[[parsons input="ans2"]]{"a":"x","b":"y"}[[/parsons]]', /ans2/);
  refused('no block here', /ans1/);                                                              // an input of this type needs its block
  refused(BLOCK + BLOCK, /ans1/);                                                                // one block for each input
  refused('[[parsons input="ans1" columns="99"]]{"a":"x","b":"y"}[[/parsons]]', /columns/);
  refused('[[parsons input="ans1" transpose="maybe"]]{"a":"x","b":"y"}[[/parsons]]', /transpose/);
  refused('[[parsons input="ans1" item-height="5"]]{"a":"x","b":"y"}[[/parsons]]', /item-height/);
  refused('[[parsons input="ans1" width="1px; background:url(x)"]]{"a":"x","b":"y"}[[/parsons]]', /width/);
  refused('x', /parsons/, {inputs: [{name: 'ans1', type: 'algebraic', teacher: 'a'}], questiontext: BLOCK});     // the block names an input of another type
  refused(BLOCK, /question text|questiontext/, {questiontext: 'x', generalfeedback: BLOCK});
});

// The admission of an answer, with no Maxima: the learner's text is never part of a program.
function admitter(spec, inputoptions = {}) {
  const engine = new Engine(async () => '', {stackCommit: 'x'});
  engine.check = () => {};
  const question = {inputs: [{name: 'ans1', type: 'parsons', inputoptions}], native: {compiled: {}, feedbackNames: []}};
  const variant = {env: {}, parsons: {ans1: NativeParsons.blockSpec({input: 'ans1', ...spec}, '{"a":"x","b":"y","c":"z"}')}};
  return answer => engine.admit(question, variant, {ans1: answer});
}

test('an admitted answer is one Maxima string that holds the state, written again', () => {
  const admit = admitter({});
  const {admitted, inputs} = admit('[[{"used":[[["a","b"]]],"available":["c"]},7]]');
  assert.deepEqual(inputs, {});
  assert.equal(admitted.ans1.source, maximaString('[{"used":[[["a","b"]]],"available":["c"]},7]'));
  assert.match(admitted.ans1.source, /^"/);
});

test('answers that try to leave the string, run a program or overload the reader are refused or inert', () => {
  const admit = admitter({});
  for (const text of ['', '   ']) assert.equal(admit(text).inputs.ans1.blank, true);
  const results = [
    '"; stop(); "', 'a";quit();"', '$', '[[{"used":[[["a\\"$"]]],"available":[]},0]]', '[[{"used":[[[":lisp (quit)"]]],"available":[]},0]]',
    '[[{"used":[[["a"]]],"available":[]},0]]]', '[[{"used":[[["a"]]],"available":[]},0],[{"used":[[["a"]]],"available":[]},1]]',
    '[[{"used":[[["nokey"]]],"available":[]},0]]', '[[{"used":[[["a","a"]]],"available":["b","c"]},0]]',
    '[[{"used":[[["a"]]],"used":[[["b"]]],"available":[]},0]]', '[[{"used":[[[5]]],"available":[]},0]]',
    '[[{"used":[[["a"]]],"available":[]},0]]'.padEnd(5 << 20, ' ') + '1', '['.repeat(100000),
  ].map(text => admit(text));
  // Only the well-formed one of the list (the last but one is the same as the hostile first of its kind) may be admitted, as a plain string.
  for (const result of results) {
    if (result.admitted?.ans1) assert.equal(result.admitted.ans1.source, maximaString(result.admitted.ans1.raw));
    else assert.equal(result.inputs.ans1.valid, false);
  }
  assert.ok(results.slice(0, 5).concat(results.slice(5, 7), results.slice(7, 12)).every(r => r.inputs?.ans1?.valid === false));
  assert.equal(results[0].inputs.ans1.feedback, "Invalid state for Parson's input.");
});

test('allowempty makes the empty answer an answer; a grid takes one key a cell', () => {
  const empty = admitter({}, {allowempty: '1'})('');
  assert.equal(empty.admitted.ans1.source, '""');
  const grid = admitter({columns: 2, rows: 2});
  assert.equal(grid('[[{"used":[[["a"],[]],[[],["b"]]],"available":["c"]},0]]').inputs.ans1, undefined);
  assert.equal(grid('[[{"used":[[["a","b"],[]],[[],[]]],"available":["c"]},0]]').inputs.ans1.valid, false);
});

test('stack_include_contrib puts the statements of the file where the call stands, and only for the files the build read', () => {
  const library = 'lib_double(n) := 2*n;\nlib_use(n) := block([_i], _i: lib_double(n), _i + 1);\ns_test_case(lib_double(1), 2);\n';
  const model = parsonsQuestion(BLOCK, {variables: 'stack_include_contrib("lib.mac");\nsteps: ["a","b"];\nk: lib_use(3);'});
  const compiled = compileIR(model, {includes: {'lib.mac': library}});
  assert.match(JSON.stringify(compiled.variables), /lib_double/);
  assert.doesNotMatch(JSON.stringify(compiled.variables), /s_test_case/);
  assert.throws(() => compileIR(model, {includes: {}}), /lib\.mac/);                                           // the build has no such file
  assert.throws(() => compileIR(model, {includes: {'lib.mac': 'stack_include_contrib("lib.mac");'}}), /does not include/);   // no nesting
  assert.throws(() => compileIR(parsonsQuestion(BLOCK, {variables: 'x: 1; stack_include_contrib("lib.mac"), simp;'}), {includes: {'lib.mac': library}}), /stack_include_contrib/);
});
