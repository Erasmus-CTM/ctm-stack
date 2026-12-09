// SPDX-License-Identifier: AGPL-3.0-or-later
// The lists of names that the run time refuses (native/direct-runtime.js) are written by this script from native/teacher-code.mjs, where the
// compiler refuses the same names at build time.
//   node scripts/native-unsafe-symbols.mjs --write     rewrites the generated block of direct-runtime.js
//   node scripts/native-unsafe-symbols.mjs --check     fails when the block is stale (CI, tests/native/author-safety.test.mjs)
//   ... --checkers FILE [--check]                       writes (or checks) the Python module of ctm-checkers that lists the names that no
//                                                       input's allowed words may unlock (stack/unsafe_words.py)
import fs from 'node:fs';
import {UNSAFE_CALL, UNSAFE_CALLEE, UNSAFE_BIND, UNSAFE_WORDS} from '../_extensions/ctm-stack/native/teacher-code.mjs';
const check = process.argv.includes('--check');
// The names of those lists that the security map lets a program read as a variable: a variable may be called lambda (the rate of a
// distribution), and the library hands the name of every variable of an answer to %_C as a string.
const security = JSON.parse(fs.readFileSync(new URL('../_extensions/ctm-stack/native/compiler-data.json', import.meta.url), 'utf8')).security;
const UNSAFE_VALUE_OK = [...new Set([...UNSAFE_CALL, ...UNSAFE_CALLEE])].filter(name => {
  const entry = security[name]; return !!entry && (entry.variable === 's' || entry.constant === 's');
}).sort();
const target = new URL('../_extensions/ctm-stack/native/direct-runtime.js', import.meta.url);
const begin = '  // BEGIN GENERATED UNSAFE NAMES (scripts/native-unsafe-symbols.mjs)\n', end = '  // END GENERATED UNSAFE NAMES\n';
for (const name of [...UNSAFE_CALL, ...UNSAFE_CALLEE, ...UNSAFE_BIND, ...UNSAFE_WORDS]) if (/["\\\s]/.test(name)) throw new Error('A name that cannot be written in a Maxima string: ' + name);
const wrap = (name, list, indent = '  ', open = 'const ' + name + ' = [', close = '];') => {
  const out = [indent + open];
  let line = indent + ' ';
  for (const item of list) { const piece = ' ' + JSON.stringify(item) + ','; if (line.length + piece.length > 150) { out.push(line); line = indent + ' '; } line += piece; }
  out.push(line, indent + close);
  return out.join('\n') + '\n';
};
const block = begin + wrap('UNSAFE_CALL', UNSAFE_CALL) + wrap('UNSAFE_CALLEE', UNSAFE_CALLEE) + wrap('UNSAFE_BIND', UNSAFE_BIND) + wrap('UNSAFE_VALUE_OK', UNSAFE_VALUE_OK) + end;
const text = fs.readFileSync(target, 'utf8');
const from = text.indexOf(begin), to = text.indexOf(end);
if (from < 0 || to < from) throw new Error('direct-runtime.js has no generated block');
const next = text.slice(0, from) + block + text.slice(to + end.length);
let stale = false;
if (check) { if (next !== text) { console.error('direct-runtime.js: the generated unsafe names are stale; run node scripts/native-unsafe-symbols.mjs --write'); stale = true; } }
else if (process.argv.includes('--write')) fs.writeFileSync(target, next);

const at = process.argv.indexOf('--checkers');
if (at > 0) {
  const file = process.argv[at + 1];
  const py = ['"""The names that no input\'s allowed words may unlock (written by ctm-stack, scripts/native-unsafe-symbols.mjs: do not edit).',
    '',
    'The native engine runs the learner\'s symbols inside the program of the question. A name that the engine refuses to call (a function of the',
    'security map that is forbidden, a function that reaches Lisp, changes the global state of the session, builds a symbol or a call from data, or',
    'applies or evaluates its argument), or a name that holds the state of the library or of the compiler, must not become a name that a learner',
    'can type, whatever an author writes in the allowed words of an input. The import refuses a question whose input allows one (is_unsafe_word),',
    'and the admission of an answer ignores such a word, in Python and in JavaScript (admission-data.json holds the same list).',
    '"""',
    '',
    'import re',
    '',
    'UNSAFE_WORDS = frozenset((',
    ...UNSAFE_WORDS.map(word => '    ' + JSON.stringify(word).replace(/^"|"$/g, "'") + ','),
    '))',
    '',
    "_COMPILER_PREFIX = re.compile(r'^(?:ctm_|%_)')",
    "_LISP_LIKE = re.compile(r'^\\?|lisp|^eval_string|^parse_string|^ev_string|^to_lisp', re.IGNORECASE)",
    '',
    '',
    'def is_unsafe_word(word: str) -> bool:',
    '    """Whether an allowed word names something that the native engine never lets a program call or a learner supply."""',
    '    return word in UNSAFE_WORDS or bool(_COMPILER_PREFIX.search(word) or _LISP_LIKE.search(word))',
    ''].join('\n');
  if (check) { if (!fs.existsSync(file) || fs.readFileSync(file, 'utf8') !== py) { console.error(file + ' is stale; run node scripts/native-unsafe-symbols.mjs --checkers ' + file); stale = true; } }
  else fs.writeFileSync(file, py);
}
if (stale) process.exit(1);
