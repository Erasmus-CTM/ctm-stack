#!/usr/bin/env node
// The TeX control words that change what MathJax keeps for later formulas, found in MathJax itself.
//
// A card's math must not leave anything behind in the page's MathJax: a macro, an environment, a delimiter, a colour, a tag form or an option that one card
// defines would change the formulas of the page and of the other cards. ctm-stack.js refuses such text two ways: it neutralises the control words that this
// script lists (neutraliseTeX) and, whatever the list holds, it keeps the TeX input jax's state before each formula of a card and puts it back right after it
// (snapshotTeX/restoreTeX). The author compiler refuses the same words in a question (author-compiler.mjs). This script makes the list instead of a person:
//
//   * it loads every TeX package of MathJax 3 and of MathJax 4 (every directory of input/tex that has a configuration),
//   * it takes the name of every macro and of every environment that those packages define,
//   * it converts each name with a set of arguments and looks at the state of the TeX input jax afterwards (the tables of every map, the options, the data
//     of the packages, the tag state) and at a battery of reference formulas: a name that changes either is a defining name,
//   * it puts the state back with the very code that ctm-stack.js ships (the section between BEGIN tex-state and END tex-state) and checks that the
//     fingerprint and the battery are the same as before the probe: the state that a defining name changes is state that the shipped code restores,
//   * and it writes the names into the two generated blocks, one in ctm-stack.js and one in native/author-compiler.mjs.
//
// node scripts/mathjax-defining-macros.mjs --write   runs the probe and makes the blocks and scripts/mathjax-defining-macros.json (needs the MathJax packages)
// node scripts/mathjax-defining-macros.mjs --check   fails when the blocks of the two files and the json do not agree (no MathJax needed)
// node scripts/mathjax-defining-macros.mjs --check --probe   also runs the probe (a few minutes) and fails when MathJax gives other names than the json holds
// The MathJax packages are found through MATHJAX3_DIR (the mathjax-full package) and MATHJAX4_DIR (the @mathjax/src package), or in the node_modules of
// the repository, or of $MATHJAX_PREFIX.
import {readFileSync, writeFileSync, existsSync, readdirSync} from 'node:fs';
import {dirname, join, resolve} from 'node:path';
import {fileURLToPath, pathToFileURL} from 'node:url';
import {createRequire} from 'node:module';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const FILES = {
  page: join(root, '_extensions/ctm-stack/ctm-stack.js'),
  compiler: join(root, '_extensions/ctm-stack/native/author-compiler.mjs'),
  json: join(root, 'scripts/mathjax-defining-macros.json'),
};
const BEGIN = '// BEGIN generated-macros', END = '// END generated-macros';
// The control words that write into the page or load code, which no card needs: kept by hand, they are not state that a probe finds. `require` is refused
// whole (it loads a file by name), `html[A-Za-z]*` is the family of the HTML extension (\\htmlClass, \\htmlId ...).
const WRITING = ['href', 'url', 'cssId', 'class', 'style', 'unicode', 'data', 'mmlToken', 'csname', 'bbox', 'html[A-Za-z]*', 'require'];
// The names that stay whatever the probe finds: those that were refused before this script existed, and those that mathtools, color and the loader define in
// versions or configurations that the probe does not load (a name that a later MathJax drops is still refused in the text of a question). They are
// names that define a macro, an environment, a delimiter, a colour, a tag form or an option, or load a file.
const KEPT = ['def', 'gdef', 'edef', 'xdef', 'let', 'futurelet', 'global', 'newcommand', 'renewcommand', 'providecommand', 'DeclareMathOperator',
  'newenvironment', 'renewenvironment', 'newcolumntype', 'Newextarrow', 'setOptions', 'begingroup', 'endgroup',
  'DeclarePairedDelimiter', 'DeclarePairedDelimiterX', 'DeclarePairedDelimiterXPP', 'DeclarePairedDelimiters', 'DeclarePairedDelimitersX', 'DeclarePairedDelimitersXPP',
  'newtagform', 'renewtagform', 'usetagform', 'mathtoolsset', 'newgathered', 'renewgathered', 'definecolor', 'definecolorset', 'colorlet', 'Require'];

function find(name, variable, relative) {
  const candidates = [process.env[variable], join(root, 'node_modules', relative), process.env.MATHJAX_PREFIX && join(process.env.MATHJAX_PREFIX, 'node_modules', relative),
    join('/home/claude/math-exercise/node_modules', relative)].filter(Boolean);
  return candidates.find(path => existsSync(join(path, 'package.json')));
}

function between(text, from, to) {
  const start = text.indexOf(from), end = text.indexOf(to, start + 1);
  if (start < 0 || end < 0) throw new Error(`${from} ... ${to} not found`);
  return [start, end, text.slice(start, end)];
}

// The shipped snapshot and restore functions, taken from ctm-stack.js.
function shipped() {
  const [, , section] = between(readFileSync(FILES.page, 'utf8'), '// BEGIN tex-state', '// END tex-state');
  const factory = new Function('window', 'Node', section + '\nreturn {snapshotTeX, restoreTeX};');
  return factory({}, undefined);
}

const REFERENCE = ['\\frac{1}{2}+\\sqrt{2}', '\\pi\\alpha', '\\color{red}{R}\\color{blue}{B}', '\\begin{pmatrix}1&2\\\\3&4\\end{pmatrix}', '\\left(x\\right)',
  '\\sum_{i=1}^n i', '\\text{abc}', '\\vec{v}', '\\ce{H2O}', '\\abs{x}', '\\qty(x)', '\\mathbb{R}', '\\begin{align*}a&=b\\\\c&=d\\end{align*}', 'x\\tag{1}',
  '\\bigl\\lvert x\\bigr\\rvert', '\\begin{gathered}a\\\\b\\end{gathered}', '\\begin{cases}1&x\\\\2&y\\end{cases}', '\\operatorname{sin}x', '\\boldsymbol{x}\\hat{y}',
  '\\cancel{x}', '\\bra{a}\\ket{b}', '\\mathrm{d}x\\,\\partial', '\\binom{n}{k}', '\\overbrace{a}^{b}', 'a\\mathbin{b}c', '\\begin{array}{cc}1&2\\end{array}'];
const ARGUMENTS = (name) => [
  `\\${name}`, `\\${name}{a}`, `\\${name}{a}{b}`, `\\${name}{\\zz}{a}`, `\\${name}{\\zz}{\\lbrace}{\\rbrace}`, `\\${name}{\\zz}[1]{(}{)}{#1}`, `\\${name}{red}{RGB}{0,128,0}`,
  `\\${name}\\zz{PWN}`, `\\${name}[o]{x}{y}`, `\\${name}{\\zz}[1]{#1}`, `\\${name}{pwn}{<}{>}`, `\\${name}{pwn}[b]{<}{>}`, `\\${name}{key=value}`, `\\${name}{pwn}`,
  `\\${name}{pwn}{#1}{#2}`, `\\${name}{pwn}{<}{>}{x}`, `\\${name}{\\zz}[1]{}{<}{>}{}{#1}`, `\\${name}{\\zz}[1][d]{}{<}{>}{}{#1}`, `\\${name}{centercolon=true}`, `\\${name}{multlinegap=2em}`, `\\${name}{pwn}[]{(}{)}`, `\\${name}[tex]{tags=all}`, `\\${name}{pwn}{<}{>}{x}{y}`, `\\${name}\\zz=\\alpha`, `\\text{\\${name}{a}{b}}`, `\\text{\\${name}\\zz{PWN}}`, `\\${name}{\\zz}{\\alpha}\\zz`, `x\\${name}{x}^{y}_{z}`];
// Definitions that a name may need to be there before it can change anything (use a tag form, rename something that exists).
const PRELUDE = '\\newtagform{pwn}[]{[}{]}\\newcommand{\\zz}{a}\\newenvironment{pwn}{}{}\\newgathered{pwn}{<}{>}{x}\\DeclarePairedDelimiter{\\pwn}{(}{)}\\definecolor{pwn}{RGB}{1,2,3}';
const ENVIRONMENT = (name) => [`\\begin{${name}}a\\end{${name}}`, `\\begin{${name}}{a}{b}a\\end{${name}}`, `\\begin{${name}}[a]a&b\\end{${name}}`, `\\begin{${name}}{c}a&b\\\\c&d\\end{${name}}`,
  `\\begin{${name}}{pwn}{<}{>}\\end{${name}}`];

async function load(version, directory) {
  const major = version === '3' ? 3 : 4;
  const base = major === 3 ? join(directory, 'js') : join(directory, 'mjs');
  const url = (path) => pathToFileURL(join(base, path)).href;
  const requireFrom = createRequire(import.meta.url);
  const mod = async (path) => major === 3 ? requireFrom(join(base, path)) : import(url(path));
  const {mathjax} = await mod('mathjax.js');
  const {TeX} = await mod('input/tex.js');
  const {liteAdaptor} = await mod('adaptors/liteAdaptor.js');
  const {RegisterHTMLHandler} = await mod('handlers/html.js');
  const {CHTML} = await mod('output/chtml.js');
  const {STATE} = await mod('core/MathItem.js');
  const {SerializedMmlVisitor} = await mod('core/MmlTree/SerializedMmlVisitor.js');
  const {ConfigurationHandler} = await mod('input/tex/Configuration.js');
  const {MapHandler} = await mod('input/tex/MapHandler.js');
  const packages = [];
  for (const entry of readdirSync(join(base, 'input/tex'), {withFileTypes: true})) {
    if (!entry.isDirectory()) continue;
    const config = readdirSync(join(base, 'input/tex', entry.name)).find(file => /Configuration\.js$/.test(file));
    if (config) { await mod(`input/tex/${entry.name}/${config}`); packages.push(entry.name); }
  }
  RegisterHTMLHandler(liteAdaptor());
  const names = Array.from(ConfigurationHandler.keys()).filter(name => name !== 'colorv2' && (ConfigurationHandler.get(name) || {}).parser === 'tex');
  const tex = new TeX({packages: names, tags: 'ams'});
  const document = mathjax.document('', {InputJax: tex, OutputJax: new CHTML()});
  const visitor = new SerializedMmlVisitor();
  const convert = (text) => {
    try { return visitor.visitTree(document.convert(text, {display: true, end: STATE.COMPILED})).replace(/\s+/g, ' '); }
    catch (error) { return 'ERR ' + String(error && error.message).slice(0, 60); }
  };
  const macros = new Set(), environments = new Set();
  for (const key of ConfigurationHandler.keys()) {
    const handler = (ConfigurationHandler.get(key) || {}).handler || {};
    for (const [type, maps] of Object.entries(handler)) for (const mapName of maps) {
      const map = MapHandler.getMap(mapName);
      if (!map || !(map.map instanceof Map)) continue;
      if (type === 'macro') for (const name of map.map.keys()) { if (/^[A-Za-z]+$/.test(name)) macros.add(name); }
      if (type === 'environment') for (const name of map.map.keys()) environments.add(name);
    }
  }
  return {version: major === 3 ? '3' : '4', tex, convert, macros: [...macros].sort(), environments: [...environments].sort(), packages: names, directories: packages};
}

// What a parse itself sets and clears again (the error flag, the tree being built, the parse state of the text-mode parser that textmacros keeps; its tables are the ones of the main parser): not state that a formula leaves for the next one.
const TRANSIENT = new Set(['error', 'root', 'nodeLists', 'parsers', 'current', 'parseOptions', '_parseOptions', 'jax', 'latex', 'mathNode', 'texParser']);
// The equation counter, the labels and the ids of the tags change with every formula that is numbered; they are put back as well (restoreTeX) but a formula
// that only numbers its equations is not a defining name.
const COUNTERS = new Set(['counter', 'allCounter', 'ids', 'labels', 'allIds', 'allLabels', 'currentTag', 'history', 'label', 'env', 'tag', 'tagId', 'redo', 'refUpdate', 'stack']);
function difference(was, now) {
  const before = was.split('\n#\n'), after = now.split('\n#\n');
  const part = before.findIndex((text, index) => text !== after[index]);
  if (part < 0) return null;
  let at = 0; while (at < before[part].length && before[part][at] === after[part][at]) at++;
  return `${['maps', 'options', 'packageData', 'tags', 'columns'][part]} near ${JSON.stringify(before[part].slice(Math.max(0, at - 30), at + 50))} became ${JSON.stringify(after[part].slice(Math.max(0, at - 30), at + 80))}`;
}
function fingerprint(options) {
  const seen = new WeakSet();
  const describe = (value, depth) => {
    if (typeof value === 'function') return 'f';
    if (value === null || typeof value !== 'object') return JSON.stringify(value);
    if (seen.has(value) || depth < 0) return '~';
    seen.add(value);
    if (value instanceof Map) return 'M{' + [...value].map(([key, item]) => describe(key, depth - 1) + ':' + describe(item, depth - 1)).sort().join(',') + '}';
    if (value instanceof Set) return 'S{' + [...value].map(item => describe(item, depth - 1)).sort().join(',') + '}';
    if (Array.isArray(value)) return '[' + value.map(item => describe(item, depth - 1)).join(',') + ']';
    return '{' + Object.keys(value).filter(key => !TRANSIENT.has(key)).sort().map(key => key + ':' + describe(value[key], depth - 1)).join(',') + '}';
  };
  const tables = [];
  options.handlers.map.forEach((sub, type) => {
    // (The tables of the autoload extension and the record of what is required are the page's loading of packages, not state of a formula: they are not put back, see `restoreTeX`.)
    for (const entry of sub._configuration) if (entry.item && entry.item.map instanceof Map && !/^autoload-/.test(entry.item.name)) tables.push(type + ':' + entry.item.name + ':' + [...entry.item.map.keys()].sort().join(' '));
  });
  const tags = {};
  for (const key of Object.keys(options.tags)) { if (COUNTERS.has(key)) continue; const value = options.tags[key]; if (value === null || typeof value !== 'object' || value instanceof Map || value instanceof Set || Array.isArray(value) || Object.getPrototypeOf(value) === Object.prototype) tags[key] = value; }
  const columns = options.columnParser && options.columnParser.columnHandler ? Object.keys(options.columnParser.columnHandler).sort().join('') : '';
  return [tables.join('\n'), describe(options.options, 8), describe(Object.fromEntries(Object.entries(options.packageData instanceof Map ? Object.fromEntries(options.packageData) : options.packageData).filter(([key]) => key !== 'require')), 8), describe(tags, 6), columns].join('\n#\n');
}

async function probe(jax, code) {
  const {snapshotTeX, restoreTeX} = code;
  const options = jax.tex.parseOptions;
  // The first conversions create state of their own (the packages that keep data per typesetting): the baseline is taken after them.
  REFERENCE.forEach(text => jax.convert(text));
  const battery = REFERENCE.map(jax.convert);
  const baseline = {fingerprint: fingerprint(options), battery};
  const verify = () => {
    const now = fingerprint(options);
    if (now !== baseline.fingerprint) {
      const was = baseline.fingerprint.split('\n#\n'), is = now.split('\n#\n');
      const part = was.findIndex((text, index) => text !== is[index]);
      let at = 0; while (at < was[part].length && was[part][at] === is[part][at]) at++;
      return `fingerprint part ${['maps', 'options', 'packageData', 'tags', 'columns'][part]} near: ${JSON.stringify(was[part].slice(Math.max(0, at - 40), at + 60))} became ${JSON.stringify(is[part].slice(Math.max(0, at - 40), at + 100))}`;
    }
    const battery = REFERENCE.findIndex((text, index) => jax.convert(text) !== baseline.battery[index]);
    return battery < 0 ? null : 'battery:' + REFERENCE[battery];
  };
  const defining = {macros: new Set(), environments: new Set()}, incomplete = [];
  // After each template the fingerprint is compared and a short part of the battery is converted; after each name (all its templates) the whole battery.
  const quick = [0, 2, 4, 9, 10, 12, 14].map(index => REFERENCE[index]).map(text => [text, baseline.battery[REFERENCE.indexOf(text)]]);
  const run = (kind, name, texts) => {
    for (const text of texts) {
      const state = snapshotTeX(options);
      if (!state) throw new Error('snapshotTeX returned nothing');
      jax.convert(text);
      const now = fingerprint(options);
      const changed = now !== baseline.fingerprint || quick.some(([formula, expected]) => jax.convert(formula) !== expected);
      if (changed && process.env.MJ_WHY && process.env.MJ_WHY.split(',').includes(name)) console.log('WHY', name, JSON.stringify(text), difference(baseline.fingerprint, now) || 'battery');
      restoreTeX(state);
      if (changed) defining[kind].add(name);
      // The same after the definitions of PRELUDE (the fingerprint only): what a name changes once there is something for it to change.
      const setup = snapshotTeX(options);
      jax.convert(PRELUDE);
      const prepared = fingerprint(options);
      jax.convert(text);
      if (fingerprint(options) !== prepared) defining[kind].add(name);
      restoreTeX(setup);
    }
    const problem = verify();
    if (problem) { incomplete.push({kind, name, problem}); throw new Error(`The state that ${name} changes is not put back (${problem}).`); }
  };
  const only = process.env.MJ_ONLY ? new Set(process.env.MJ_ONLY.split(',')) : null;
  for (const name of jax.macros) if (!only || only.has(name)) run('macros', name, ARGUMENTS(name));
  for (const name of jax.environments) if (!only || only.has(name)) run('environments', name, ENVIRONMENT(name));
  return {macros: [...defining.macros].sort(), environments: [...defining.environments].sort(), incomplete};
}

function regexSource(names, escape) {
  return names.slice().sort().map(name => escape ? name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') : name).join('|');
}

function blocks(data) {
  const words = [...new Set([...KEPT, ...data.defining])].sort();
  const environments = data.definingEnvironments;
  const lines = [
    `${BEGIN} (scripts/mathjax-defining-macros.mjs, MathJax ${data.mathjax.join(', ')}; do not edit by hand)`,
    `// writing: ${WRITING.join(' ')}`,
    `// defining: ${words.join(' ')}`,
    `// environments: ${environments.join(' ') || '(none)'}`,
    `// mathjax: ${data.mathjax.join(' ')}`,
    `const WRITING_TEX = ${JSON.stringify(regexSource(WRITING, false))};`,
    `const DEFINING_TEX = ${JSON.stringify(regexSource(words, true))};`,
    `const DEFINING_ENVIRONMENTS = ${JSON.stringify(regexSource(environments, true))};`,
    END,
  ];
  return lines;
}

function rewrite(file, lines, indent, keyword) {
  const text = readFileSync(file, 'utf8');
  const [start, end] = between(text, BEGIN, END);
  return text.slice(0, start) + lines.map((line, index) => (index ? indent : '') + line.replace(/^const /, keyword + ' ')).join('\n') + text.slice(end + END.length);
}

function parseBlock(file) {
  const [, , block] = between(readFileSync(file, 'utf8'), BEGIN, END);
  const get = (name) => { const match = block.match(new RegExp(name + ' = ("(?:[^"\\\\]|\\\\.)*");')); return match ? JSON.parse(match[1]) : null; };
  return {writing: get('WRITING_TEX'), defining: get('DEFINING_TEX'), environments: get('DEFINING_ENVIRONMENTS')};
}

async function main() {
  const mode = process.argv.includes('--write') ? 'write' : process.argv.includes('--check') ? 'check' : null;
  if (!mode) { console.error('usage: mathjax-defining-macros.mjs --write | --check [--probe]'); process.exit(2); }
  const probing = mode === 'write' || process.argv.includes('--probe');
  const dir3 = find('3', 'MATHJAX3_DIR', 'mathjax-full'), dir4 = find('4', 'MATHJAX4_DIR', '@mathjax/src');
  const stored = existsSync(FILES.json) ? JSON.parse(readFileSync(FILES.json, 'utf8')) : null;
  if (probing && (!dir3 || !dir4)) { console.error('mathjax-full and @mathjax/src are needed (MATHJAX3_DIR, MATHJAX4_DIR)'); process.exit(2); }
  if (!probing && !stored) { console.error('no json'); process.exit(1); }
  let data = stored;
  if (probing) {
    const code = shipped();
    const found = {macros: new Set(), environments: new Set()}, versions = [], counts = {};
    for (const [version, directory] of [['3', dir3], ['4', dir4]]) {
      const installed = JSON.parse(readFileSync(join(directory, 'package.json'), 'utf8')).version;
      const jax = await load(version, directory);
      const result = await probe(jax, code);
      result.macros.forEach(name => found.macros.add(name));
      result.environments.forEach(name => found.environments.add(name));
      versions.push(installed);
      counts[installed] = {names: jax.macros.length, environments: jax.environments.length, packages: jax.packages, defining: result.macros.length, definingEnvironments: result.environments.length};
      console.log(`MathJax ${installed}: ${jax.macros.length} macros, ${jax.environments.length} environments, ${jax.packages.length} packages; ${result.macros.length} macros and ${result.environments.length} environments change state`);
    }
    data = {generator: 'scripts/mathjax-defining-macros.mjs', mathjax: versions, counts, defining: [...found.macros].sort(), definingEnvironments: [...found.environments].sort()};
  }
  if (process.env.MJ_ONLY) { console.log(JSON.stringify({defining: data.defining, environments: data.definingEnvironments})); return; }
  const lines = blocks(data);
  const page = rewrite(FILES.page, lines, '  ', 'var'), compiler = rewrite(FILES.compiler, lines, '', 'const');
  const json = JSON.stringify(data, null, 1) + '\n';
  if (mode === 'write') {
    writeFileSync(FILES.page, page); writeFileSync(FILES.compiler, compiler); writeFileSync(FILES.json, json);
    console.log(`written: ${data.defining.length} defining macros, ${data.definingEnvironments.length} environments`);
    return;
  }
  const problems = [];
  if (readFileSync(FILES.page, 'utf8') !== page) problems.push(FILES.page);
  if (readFileSync(FILES.compiler, 'utf8') !== compiler) problems.push(FILES.compiler);
  if (probing && readFileSync(FILES.json, 'utf8') !== json) problems.push(FILES.json);
  const a = parseBlock(FILES.page), b = parseBlock(FILES.compiler);
  if (JSON.stringify(a) !== JSON.stringify(b)) problems.push('the blocks of ctm-stack.js and author-compiler.mjs differ');
  if (problems.length) { console.error('Out of date (run node scripts/mathjax-defining-macros.mjs --write):\n' + problems.join('\n')); process.exit(1); }
  console.log(probing ? 'The generated macro lists are what MathJax gives.' : 'The generated macro lists agree with the json.');
}
main().catch(error => { console.error(error); process.exit(1); });
