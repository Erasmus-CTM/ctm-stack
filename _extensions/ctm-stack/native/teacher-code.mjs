// SPDX-License-Identifier: AGPL-3.0-or-later AND GPL-3.0-or-later
// Derived from STACK (https://github.com/maths/moodle-qtype_stack, commit 33383047af39; copyright the University
// of Edinburgh, Aalto University and STACK's other contributors; STACK states GPL version 3 or later). See NOTICE.
// Teacher code of a question: question variables, feedback variables and every author expression. The frontend reads it
// with the pinned upstream JS grammar and writes the Maxima text of the native program; it never evaluates author
// maths in JavaScript. Calls follow STACK's call modification (996): every call of a function the author names runs
// through %_C, which stops a forbidden symbol at run time. What this compiler adds to that rule, and why, is written
// next to each refusal and in docs/native-authoring.qmd ("Teacher code").
import fs from 'node:fs/promises';
import maximaParser from './maxima-parser.cjs';
export const data=JSON.parse(await fs.readFile(new URL('./compiler-data.json',import.meta.url)));
const globals=JSON.parse(await fs.readFile(new URL('./maxima-globals.json',import.meta.url)));

// ---------------------------------------------------------------------------------------------------------------------
// Names
// ---------------------------------------------------------------------------------------------------------------------
// STACK runs its 150_replace_unicode_letters before every security filter; so does this compiler: every identifier is
// normalised first and every decision, and the emitted text, use the normalised name.
export const norm=value=>{let v=value;for(const [old,replacement] of data.replacements)if(v.includes(old))v=v.split(old).join(replacement);return v;};
export const quote=s=>'"'+String(s).replace(/\\/g,'\\\\').replace(/"/g,'\\"')+'"';

// Option variables whose value Maxima applies as a function: matrix_element_* (every matrix product, sum and transpose),
// errorfun and sortfun, logconcoeffp (logcontract's predicate), the linear solvers of the linearalgebra package. Set to a
// symbol such as eval_string, a later ordinary call would run it: no author may write one.
export const FUNCTION_OPTIONS=['matrix_element_mult','matrix_element_add','matrix_element_transpose','errorfun','sortfun',
  'logconcoeffp','linear_solver','modular_linear_solver'];
// The symbols STACK's own Maxima library forbids at run time (utils.mac FORBIDDEN_SYMBOLS_SET, which %_C and %_E check) and
// the functions the security map marks 'f', plus the symbols that reach Lisp or change global state.
export const FORBIDDEN_SYMBOLS=new Set(["%th", "adapth_depth", "alias", "aliases", "alphabetic", "appendfile", "apropos", "assume_external_byte_order", "backtrace", "batch", "barsplot", "batchload", "boxchar", "boxplot", "bug_report", "build_info", "catch", "chdir", "close", "closefile", "compfile", "compile", "compile_file", "concat", "current_let_rule_package", "data_file_name", "deactivate", "debugmode", "define", "define_variable", "del_cmd", "demo", "dependencies", "describe", "dimacs_export", "dimacs_import", "entermatrix", "error", "error_size", "error_syms", "errormsg", "eval_string", "example", "feature", "featurep", "features", "file_name", "file_output_append", "file_search", "file_search_demo", "file_search_lisp", "file_search_maxima", "file_search_tests", "file_search_usage", "file_type", "filename_merge", "flength", "FORBIDDEN_SYMBOLS_SET", "fortindent", "fortran", "fortspaces", "fposition", "freshline", "functions", "fundef", "funmake", "grind", "gnuplot_cmd", "gnuplot_file_name", "gnuplot_out_file", "gnuplot_preamble", "gnuplot_ps_term_command", "gnuplot_term", "inchar", "infeval", "infolists", "kill", "killcontext", "labels", "leftjust", "ldisp", "ldisplay", "lisp", "linechar", "linel", "linenum", "linsolvewarn", "load", "load_pathname", "loadfile", "loadprint", "macroexpand", "macroexpand1", "macroexpansion", "macros", "manual_demo", "maxima_tempdir", "maxima_userdir", "mkdir", "multiplot_mode", "myoptions", "newline", "nolabels", "opena", "opena_binary", "openr", "openr_binary", "openw", "openw_binary", "outchar", "packagefile", "parse_string", "pathname_directory", "pathname_name", "pathname_type", "pickapart", "piece", "playback", "plotdf", "print", "print_graph", "printf", "printfile", "prompt", "psfile", "quit", "read", "read_array", "read_binary_array", "read_binary_list", "read_binary_matrix", "read_hashed_array", "read_list", "read_matrix", "read_nested_list", "read_xpm", "readline", "readonly", "refcheck", "rembox", "remvalue", "remfunction", "reset", "rmxchar", "room", "run_testsuite", "run_viewer", "save", "savedef", "scatterplot", "starplot", "stemplot", "set_plot_option", "setup_autoload", "setcheck", "setcheckbreak", "setval", "showtime", "sparse6_export", "sparse6_import", "splice", "sprint", "status", "stringout", "supcontext", "system", "tcl_output", "terminal", "tex", "testsuite_files", "throw", "time", "timer", "timer_devalue", "timer_info", "to_lisp", "trace", "trace_options", "transcompile", "translate", "translate_file", "transrun", "ttyoff", "untimer", "untrace", "user_preamble", "values", "with_stdout", "write_binary_data", "write_data", "writefile", "%_ce_rem"]);
for(const [name,entry] of Object.entries(data.security))if(entry.function==='f')FORBIDDEN_SYMBOLS.add(name);
FORBIDDEN_SYMBOLS.add('ATValidator');
// Further symbols of this engine that no author text may name: they change or read global state that outlives the
// program (kill, reset, remove, remrule, depends, put, qput, alias, ...), build a symbol or a head from text (verbify,
// nounify, concat, funmake, define, buildq ...), evaluate text (eval_string, parse_string, string streams), or touch the
// engine's own random state. ordergreat, orderless, assume and declare are statements of their own (see CONTEXT).
for(const name of ['eval_string','parse_string','kill','remvalue','reset','remfunction','remove','remarray','remrule','set_random_state','make_random_state','verbify','nounify','concat','funmake','define','compile','translate','eval','buildq','killcontext','supcontext','activate','deactivate','forget','put','qput','alias','stack_randseed','remrule','depends','gensym','make_string_input_stream','make_string_output_stream','get_output_stream_string','prederror','sequal_lisp'])FORBIDDEN_SYMBOLS.add(name);
// Context statements: they change the Maxima context or the ordering of symbols, which outlive the question program.
// They are accepted only as statements of the question or feedback variables, and the session ends every program with
// ctm_isolation_end (direct-runtime.js), which undoes them.
const CONTEXT_ORDER=new Set(['ordergreat','orderless']);
// Features that declare(x,feature) may give a symbol. constant, integer, noninteger, even, odd, rational, irrational, real, imaginary,
// complex, increasing, decreasing and posfun are facts of the Maxima context (facts()), which ctm_isolation_end forgets at the end of
// every program. commutative, lassociative, rassociative, symmetric, antisymmetric, evenfun and oddfun are properties of the symbol,
// not facts: the general layer of direct-runtime.js removes them, because it compares the property list of every symbol of the session
// with its baseline after every program and removes the symbols that the program interned. The other features (linear, additive,
// evfun, mainvar, ...) stay refused.
export const CONTEXT_FEATURES=new Set(['constant','integer','noninteger','even','odd','rational','irrational','real','imaginary','complex',
  'increasing','decreasing','posfun','commutative','lassociative','rassociative','symmetric','antisymmetric','evenfun','oddfun']);
// assume(...) may be called anywhere (its facts are forgotten with the rest, see above); the ordering functions and declare act on
// symbols and are statements of the question and feedback variables only.
for(const name of [...CONTEXT_ORDER,'declare'])FORBIDDEN_SYMBOLS.add(name);
// Definers whose effect lives in a table of the Maxima session that no program end resets reliably: operator definitions
// (they change the parser and the printer), let rules, structures, array declarations and rule definitions. Teacher code
// cannot call them, so a question cannot leave one behind for the next question in the same worker.
for(const name of ['nary','prefix','postfix','matchfix','nofix','infix','let','letsimp','remlet','defstruct','array','use_fast_arrays','newcontext','tellsimp','tellsimpafter','defrule','gradef','matchdeclare','define_variable','mode_declare','modedeclare','sethash','remarray','let_rule_packages','default_let_rule_package','linenum','setcheck'])FORBIDDEN_SYMBOLS.add(name);
// Functions that build or replace the head of an expression from a value: a symbol they put at the head is not seen by
// the call wrapper. (The functions that STACK's 996 handles through their function argument, map, maplist, apply, fullmap,
// fullmapl, matrixmap, outermap, scanmap and sublist, check that argument at run time here too.)
// vconcat is STACK's checked concat (utils.mac): it stops only the symbols of FORBIDDEN_SYMBOLS_SET, so it builds any other
// symbol (tellsimpafter, declare, infix, ...). simpfunmake and simpfuncall build a call from a symbol and arguments, safer_subst and
// subst_parallel substitute into the head of a call, applyb2 applies a rule: the result is evaluated when the variable that holds it is read.
const HEAD_BUILDERS=new Set(['verbify','nounify','psubst','sublis','opsubst','substpart','buildq','apply1','apply2','applyb1','applyb2','funmake','concat',
  'vconcat','simpfunmake','simpfuncall','safer_subst','subst_parallel']);
// Functions that read or write the files, the loaded packages, the plot driver or the session of the runtime, or that set a property,
// an option, a rule or a table that nothing resets at the end of the program (tellrat, ratvars, numerval, the finite-field tables, ...).
// A question has no use for them, and the runtime has the names in FORBIDDEN_SYMBOLS_SET (direct-runtime.js).
for(const name of ['aload_mac','load_package','file_search1','herald_package','setup_autoload_macro','directory','writebyte','break','help','ed','gnuplot_send',
  'controlw','reset_verbosely','declare_index_properties','declare_linear_operator','define_opproperty','deftaylor','ef_set_again','ef_set_data','ef_unset',
  'gf_make_arrays','gf_make_logs','gf_set','gf_set_again','gf_set_data','gf_unset','numerval','ratvars','ratweight','tellrat','untellrat','quad_control',
  'remove_index_properties','remove_plot_option','texinit','timer_reset','stack_reset','STACK_SETUP','mminusbp134','trace_it','untrace_it','request_rational_matrix','texput','texput_decimal','texput_scientificnotation',
  'set_plot_option','arraysetapply','herald_package','kill','reset'])FORBIDDEN_SYMBOLS.add(name);
for(const name of HEAD_BUILDERS)FORBIDDEN_SYMBOLS.add(name);
// Functions that the security map marks as changing the Maxima context or the state of the session (contextvariable, blockexternal:
// texput and its relatives, the declare functions of the unit, linear algebra and chemistry libraries, stack_reset_vars, tellsimp ...) and
// the include functions. assume has a statement of its own (CONTEXT above), declare, ordergreat and orderless are listed above. A name that
// callRefusal refuses is also an unwritable name and a name that the run time refuses (UNSAFE_CALL below, written into direct-runtime.js):
// a program that wrote such a name could otherwise hand the name to a call as a value, which only the run time sees.
for(const [name,entry] of Object.entries(data.security))
  if(entry.function&&(entry.contextvariable||entry.blockexternal)&&name!=='assume')FORBIDDEN_SYMBOLS.add(name);
for(const name of ['stack_include','stack_include_contrib'])FORBIDDEN_SYMBOLS.add(name);
const lispLike=name=>/^\?|lisp|^eval_string|^parse_string|^ev_string|^to_lisp/i.test(name);
const unsafeSymbol=name=>FORBIDDEN_SYMBOLS.has(name)||lispLike(name);

// Written names. A written name (question or feedback variable, lambda parameter, iteration variable, block local, function
// parameter) is a block local of the program, and Maxima locals are dynamic. The names below stay unwritable because the
// program, the library or Maxima itself would read them as something other than a value of this question:
//  * the symbols above and the variables that the security map marks 'f' (plot and draw options, `_`, `__`, ...);
//  * constants (%pi, inf, true, ...): Maxima refuses the assignment anyway;
//  * the option variables Maxima applies as a function (FUNCTION_OPTIONS);
//  * ibase and obase: every number the engine prints and reads back changes meaning;
//  * names with the prefix ctm_ (the compiler's own namespace).
// Every other name is an ordinary symbol, whatever Maxima or the library bind to it: the program declares it as a block
// local, so the value ends with the block, and a function of the same name stays a function (a variable never shadows the
// function of the same name: `sin:cos; sin(0)` is 0).
const WRITE_DENIED=new Set([...FUNCTION_OPTIONS,'ibase','obase']);
for(const [name,entry] of Object.entries(data.security))
  if(entry.variable==='f'||entry.globalyforbiddenvariable||entry.constant||entry.keyword&&!entry.specialallowvariable||entry.operator)WRITE_DENIED.add(name);
// The variables that the STACK library keeps its own state in (%ERR, FORBIDDEN_SYMBOLS_SET, MAXIMA_VERSION, ...), the option
// variables that the runtime and its packages leave unbound until set (modulus, poly_*, ibase, lognumer, ...): this engine does
// not let a question write them. The library reads the first by name on every call, and the second change the arithmetic of the
// whole program, including the response trees and the program's own result. `debug` is the one name of the library's list that
// questions use as a plain variable; it is a block local like every written name.
for(const name of [...globals.stack,...globals.runtime,...globals.options])if(name!=='debug')WRITE_DENIED.add(name);
// The other option variables that Maxima binds (fpprintprec, domain, logabs, ...) are ordinary names here: the program declares
// every written name as a block local, so the value ends with the program; those that name a function are in FUNCTION_OPTIONS.
// Names of functions that an author may not define: every function of the pinned security map (built-in or not), the pure
// functions of this compiler, and the functions that the run-time checks call.
const PROTECTED_FUNCTIONS=new Set(globals.protectedFunctions);
// Names that the runtime already defines as a function, macro or array (libraryNames, dumped from runtime-v4 with the STACK library
// loaded), the functions of the security map and the compiler's helper functions, and the variables Maxima, the library and the
// options bind. A question may not give such a name an array (b[i]:x, b[n]:=...) or an ordering: the array or the ordering would sit
// on a symbol of the library, and the end of the program could not tell it from the library's own definition.
const LIBRARY_FUNCTIONS=new Set([...globals.libraryNames,...globals.protectedFunctions,...Object.entries(data.security).filter(([,entry])=>entry.function).map(([name])=>name)]);
const LIBRARY_VARIABLES=new Set([...globals.maxima,...globals.stack,...globals.runtime,...globals.options]);
const NEUTRAL_SYMBOLS=new Set(['e','i','pi','Pi','PI','%e','%i','%pi']);
const libraryName=name=>!NEUTRAL_SYMBOLS.has(name)&&(LIBRARY_FUNCTIONS.has(name)||LIBRARY_VARIABLES.has(name)||FORBIDDEN_SYMBOLS.has(name)||/^ctm_/.test(name));

export const constants=new Map([['e','%e'],['pi','%pi'],['Pi','%pi'],['PI','%pi'],['i','%i']]);
// pi, Pi and PI stay the constant; e and i are plain symbols when the question binds them (see prescan).
const CONSTANT_WRITES=new Set(['pi','%pi','Pi','PI']);
export const functions=new Set(('sqrt sin cos tan sec csc cot sinh cosh tanh sech csch coth exp log ln abs '
  +'asin acos atan asec acsc acot asinh acosh atanh asech acsch acoth cosec cosech gcd mod matrix '
  +'diff integrate sum product expand factor ratsimp cancel ev float floor ceiling round truncate '
  +'min max lcm num denom part length first second third last rest reverse append endcons cons '
  +'makelist map lambda block if listp matrixp setp numberp integerp equal is subst substinpart '
  +'set setify listify union intersection setdifference member subsetp cardinality sort '
  +'determinant rank transpose invert ident zeromatrix diag_matrix echelon charpoly '
  +'rand rand_with_step rand_with_prohib random_subset random_permutation '
  +'decimalplaces dispdp displaydp significantfigures dispsf '
  // Data-only helpers for string inputs that carry JSON (STACK's own stackmap functions).
  +'stackjson_parse stackmap_get sublist').split(' '));
export const aliases=Object.assign(Object.create(null),{ln:'log',cosec:'csc',cosech:'csch',arcsin:'asin',arccos:'acos',arctan:'atan',
  arcsec:'asec',arccot:'acot',arccsc:'acsc',arcsinh:'asinh',arccosh:'acosh',arctanh:'atanh',arcsech:'asech',arccoth:'acoth',arccsch:'acsch',
  arccosec:'acsc',arsinh:'asinh',arcosh:'acosh',artanh:'atanh',arsech:'asech',arcoth:'acoth',arcsch:'acsch'});
// Forms that evaluate their arguments or rewrite syntax.
const syntaxFunctions=new Set('map sort sublist apply subst substinpart ev at lambda block if makelist sum product'.split(' '));
const callbacks=new Set([...functions].filter(name=>!syntaxFunctions.has(name)));
const evaluationFlags=new Set(['simp','numer','nouns','noeval']);
// Calls whose function argument STACK's 996 checks with %_C (the `mapfunction` and `argumentasfunction` features of the
// security map) and the position of that argument. The reducers and sort take their function the same way, and so do the predicate
// calls and the library functions that apply their argument inside the library (survey of the runtime: every function that calls
// its argument as a function, see tests/native/author-safety.test.mjs). Every function of this table is a function that the program
// may call by its own name only: it is never itself the function argument of another (CALLEE_ONLY below), because the call that it
// makes is not seen by the call wrapper.
export const CALLEE_ARGUMENT=new Map([['map',0],['maplist',0],['apply',0],['fullmap',0],['fullmapl',0],['matrixmap',0],['outermap',0],
  ['scanmap',0],['sublist',1],['sort',1],['lreduce',0],['rreduce',0],['tree_reduce',0],['xreduce',0],
  ['every',0],['some',0],['sublist_indices',1],['zip_with',0],['zip_with_matrix',0],['table_zip_with',0],['mat_function',0],['matrixfun',0],
  ['all_listp',0],['any_listp',0],['addmatrices',0],['find_root',0],['bf_find_root',0],['select_apply',0],['compose_functions',0],
  ['select',0],['extract_matching_parts',0],['poismap',2],['genmatrix',0],['romberg',0],['quad_qag',0],['quad_qags',0],['quad_qagi',0],['quad_qawc',0],
  ['quad_qawf',0],['quad_qawo',0],['quad_qaws',0]]);
// The functions whose function argument may be computed (a call or an index, `apply(op(ex),...)`) in the text of a file of STACK's contributed
// code that stack_include_contrib expands, and nowhere else: author text never gets this. The value is still checked at run time (%_C).
export const TRUSTED_COMPUTED_CALLEE=new Set(['apply','map']);
// Functions that evaluate or rewrite their arguments, apply a rule or run a form: fine as the head of a call that the compiler reads,
// never as a value that reaches a call (a function argument, a binding of ev or at, the head of f(x)(y)).
const SYNTAX_ONLY=['ev','at','subst','substinpart','ratsubst','lratsubst','fullratsubst','local','block','lambda','errcatch','catch','throw','funcall','sum','product',
  'makelist','create_list','lsum','makeset','prog1','eval_when','tr_ev'];
// Heads that evaluate, apply, substitute or build code: refused inside a quote (sum and product hold a summand and stay).
const QUOTED_EXECUTABLE=new Set([...syntaxFunctions].filter(name=>!['sum','product'].includes(name)).concat([...HEAD_BUILDERS],[...CALLEE_ARGUMENT.keys()],
  'op','errcatch','catch','throw','funcall','eval_string','parse_string','define','local','ratsubst','sublis','psubst','fullmap','at','ev','lambda','block','if','map','apply'));
// The names that no function value may be at run time: the symbols above plus every function that applies a function or evaluates
// a form. The call wrapper of a function value (%_C) refuses them; a literal call of one of them is read by the compiler instead.
export const CALLEE_ONLY=new Set([...CALLEE_ARGUMENT.keys(),...SYNTAX_ONLY,...syntaxFunctions]);
// The position of the function argument of a call to `name` with `count` arguments, or -1. find_root takes the function as its first
// argument in the form find_root(f, a, b) and an expression in x in find_root(expr, x, a, b); a bare symbol is applied in both forms
// (find_root(f, x, a, b) calls f), so the first argument is checked in both and an expression is checked when the call runs.
const EXPRESSION_OR_FUNCTION=new Set(['find_root','bf_find_root','romberg','quad_qag','quad_qags','quad_qagi','quad_qawc','quad_qawf','quad_qawo','quad_qaws']);
const calleePosition=(name,count)=>{
  if(!CALLEE_ARGUMENT.has(name))return -1;
  const at=CALLEE_ARGUMENT.get(name);
  if(count<=at)return -1;
  return at;
};
// Calls that bind the name of their second argument to every item of a list or a range while they evaluate their first.
const BINDERS=['makelist','sum','product','create_list','lsum','makeset'];
// What the run time refuses (direct-runtime.js defines %_C and FORBIDDEN_SYMBOLS_SET from these lists; tests/native/author-safety.test.mjs checks that they
// agree, and `node scripts/native-unsafe-symbols.mjs --write` rewrites them). UNSAFE_CALL: no program calls these, by name or through a value.
// UNSAFE_CALLEE: functions that apply or evaluate, which a program calls by name but never receives as a function value.
// UNSAFE_BIND: names that no equation of ev or at may bind (the option variables that Maxima applies as functions, ibase and obase).
export const UNSAFE_CALL=[...FORBIDDEN_SYMBOLS].sort();
export const UNSAFE_CALLEE=[...CALLEE_ONLY].filter(name=>!FORBIDDEN_SYMBOLS.has(name)).sort();
export const UNSAFE_BIND=[...FUNCTION_OPTIONS,'ibase','obase'].sort();
// The names that no input's allowed words may unlock: a learner who may type one of them supplies a symbol that a question's program can apply
// or evaluate. The calls above, the variables that hold the library's state, the names of the compiler, and the names that reach Lisp.
// ctm-checkers holds the same list (stack/unsafe_words.py, written by scripts/native-unsafe-symbols.mjs) and checks it on import and at admission.
// Library functions that change the state of the session (units, TeX output, the values j and %j, the matrix display). A program may call them: the
// engine puts that state back after every program (ISOLATION_PREWARM in direct-runtime.js). A word that a learner may type is not one of them.
export const STATE_FUNCTIONS=['listofunits','listofnonunits','stackunits_make','stack_validate_units','ATUnitsFun','stackunitstex','make_complexJ','make_multsgn',
  'make_logic','make_arccos','stack_disp_fractions','stack_matrix_disp','stack_unit_si_present'];
export const UNSAFE_WORDS=[...new Set([...UNSAFE_CALL,...UNSAFE_CALLEE,...UNSAFE_BIND,...STATE_FUNCTIONS,...globals.stack,...globals.runtime,...globals.options])].sort();
export const unsafeWord=word=>typeof word==='string'&&(UNSAFE_WORDS.includes(word)||/^(ctm_|%_)/.test(word)||lispLike(word));
const PLOT_OPTIONS=new Set(['box','axes','grid','legend','xlabel','ylabel','style','color','nticks','logx','logy','xtics','ytics','same_xy','same_xyz']);

function fail(where,message){throw new Error(where+': '+message);}
function children(node){
  return Object.entries(node).filter(([k])=>!['kind','position'].includes(k)).flatMap(([,v])=>Array.isArray(v)?v:[v]).filter(v=>v&&typeof v==='object'&&typeof v.kind==='string');
}
function parse(source,where){
  if(typeof source!=='string'||source.length>20000) fail(where,'author expression exceeds its text bound');
  try{return maximaParser.parse(source);}catch(error){fail(where,'unsupported Maxima syntax: '+error.message);}
}
// This engine reads keyval text with missing statement separators written out: where the parser stops because a separator
// is missing, one is inserted before the token it stopped at and the text is parsed again.
function parseWithInsertedSemicolons(source,where){
  let text=source;
  for(let inserted=0;inserted<2000;inserted++){
    try{return {root:maximaParser.parse(text),source:text};}
    catch(error){
      const at=error.location?.start?.offset;
      const wants=Array.isArray(error.expected)&&error.expected.some(e=>e.type==='class'&&String(e.parts?.join?.('')||e.description||'').includes(';'));
      if(!wants||typeof at!=='number'||at<=0||at>text.length)fail(where,'unsupported Maxima syntax: '+error.message);
      text=text.slice(0,at)+';'+text.slice(at);
    }
  }
  fail(where,'author text exceeds its statement bound');
}
// The keyval text with the missing statement separators written out.
export function withSemicolons(source){return parseWithInsertedSemicolons(source,'keyval').source;}

// The function-definition name of a definition `f(x):=...` or `f[n]:=...`, else null.
function definitionName(lhs){
  if(lhs.kind==='MPFunctionCall'&&lhs.name.kind==='MPIdentifier')return lhs.name;
  if(lhs.kind==='MPIndexing'&&lhs.target.kind==='MPIdentifier')return lhs.target;
  return null;
}

// ---------------------------------------------------------------------------------------------------------------------
// The teacher-code compiler of one question
// ---------------------------------------------------------------------------------------------------------------------
export function createTeacherCode({texCheck=()=>null,includes={}}={}){
  // State of the question being compiled.
  const state={inputs:new Set(),variableNames:new Set(),functionNames:new Set(),noMap:new Set()};

  // Why a written variable name is refused, or ''.
  function writeRefusal(value){
    // A name that begins with % is an ordinary name when it is letters and digits only (%eqn); %_C, %ERR and the other names of
    // the library's own state are not (underscore, or in the lists of maxima-globals.json).
    if(typeof value!=='string'||!(/^[A-Za-z][A-Za-z0-9_]*$/.test(value)||/^%[A-Za-z][A-Za-z0-9]*$/.test(value)))return 'unsupported native name';
    if(value.startsWith('ctm_'))return 'a name of the native compiler';
    if(value==='EMPTYANSWER')return 'the name of an empty answer (a response tree reads it)';
    if((value==='Pi'||value==='PI')&&state.noMap.has(value))return unsafeSymbol(value)?'a forbidden or Lisp-reaching symbol':'';
    if(CONSTANT_WRITES.has(value)||data.security[value]?.constant)return 'a constant';
    if(unsafeSymbol(value))return 'a forbidden or Lisp-reaching symbol';
    if(WRITE_DENIED.has(value))return FUNCTION_OPTIONS.includes(value)?'an option variable that Maxima applies as a function'
      :'a variable of the plot and draw options, a library state variable or an option that changes all arithmetic';
    return '';
  }
  // A written name: question or feedback variable, lambda parameter, iteration variable, block local, function parameter.
  function safeName(value,where,allowFunction=false){
    if(allowFunction){
      // The name of a response tree: a plain identifier of the compiler's namespace.
      if(typeof value!=='string'||!/^[A-Za-z][A-Za-z0-9_]*$/.test(value)||value.startsWith('ctm_')) fail(where,'reserved or unsupported native name '+value);
      return value;
    }
    const why=writeRefusal(value);
    if(why)fail(where,'a written name must not be '+why+': '+value);
    return value;
  }
  // A function name an author defines.
  function functionDefinitionRefusal(value){
    if(typeof value!=='string'||!/^[A-Za-z][A-Za-z0-9_]*$/.test(value)||value.startsWith('ctm_'))return 'unsupported native name';
    if(unsafeSymbol(value)||HEAD_BUILDERS.has(value))return 'a forbidden symbol';
    if(value==='EMPTYANSWER')return 'the name of an empty answer';
    if(constants.has(value)&&!state.noMap.has(value))return 'a constant of the engine';
    if(functions.has(aliases[value]||value)||evaluationFlags.has(value)||syntaxFunctions.has(value)||CALLEE_ARGUMENT.has(value))return 'a built-in function';
    const entry=data.security[value];
    if(entry&&(entry['built-in']||entry.function==='f'))return 'a built-in function of Maxima or of the STACK library';
    if(PROTECTED_FUNCTIONS.has(value))return 'a function that the run-time checks call';
    // The functions of the random draws are refused by their names in the library (rand, rand_with_step, random_normal, multiselqn, ...); a name that only
    // begins like them (a question's own rand_matrix) is an ordinary function.
    if(/^(AT|stack_|stackmap_|stackjson_|ct2_|castext_|sconcat|_)/.test(value)||/^(rand|random|multisel)/.test(value)&&libraryName(value))return 'a function of the STACK library';
    if(state.inputs.has(value))return 'an input';
    return '';
  }

  // Why calling `name` is refused, or ''.
  function callRefusal(name){
    // Not in STACK's list, but reaches Lisp evaluation through Maxima's own function table.
    if(lispLike(name))return 'evaluates Lisp or Maxima text';
    // The compiler's own namespace, and the answer test that applies a function the teacher names (apply(SO,[SA]), stackmaxima.mac:1810).
    if(name.startsWith('ctm_'))return 'is an internal name of the native compiler';
    if(name==='ATValidator')return 'applies a function named by its argument';
    if(name==='stack_include'||name==='stack_include_contrib')return 'is a statement of its own: it stands alone as a statement of the question or feedback variables, with the address (or the name) of a file of the pinned STACK release as a text';
    if(FORBIDDEN_SYMBOLS.has(name))return 'forbidden at run time by the STACK library (FORBIDDEN_SYMBOLS_SET) or by this compiler';
    if(HEAD_BUILDERS.has(name))return 'builds or replaces a function head from a value';
    if(name==='assume')return '';
    const entry=data.security[name];
    if(!entry)return '';
    if(entry.function==='f')return 'forbidden by the security map';
    if(entry.contextvariable||entry.blockexternal)return 'changes the Maxima context outside the question block';
    return '';
  }

  // The names an author binds anywhere in the question text. `e` and `i` are the constants %e and %i unless the question
  // binds them (assignment, function or lambda parameter, block local, iteration or loop variable, symbol of ordergreat):
  // then the name is an ordinary symbol everywhere in this question.
  // A name that begins with an underscore (a block's local) is a name of the file's own: it becomes one with a prefix (the name is
  // written outside strings and comments only), as the compiler's rules for names ask. The same for `li`, the name of a function of Maxima
  // that the file uses as a local.
  function libraryText(text){
    // The locals that STACK's tool writes into a library file as %_si1, %_si2, ... (a name of the file's own, too) become lib_psi1, ...
    return text.replace(/"(?:[^"\\]|\\[\s\S])*"|\/\*[\s\S]*?\*\/|(?<![A-Za-z0-9_%])_([A-Za-z0-9]+)|(?<![A-Za-z0-9_%])(li)(?![A-Za-z0-9_(])|(?<![A-Za-z0-9_%])%_si([0-9]+)(?![A-Za-z0-9_])/g,
      (all,id,symbol,si)=>id?'lib_'+id:symbol?'lib_'+symbol:si?'lib_psi'+si:all);
  }
  function prescan(texts){
    const bound=new Set(['e','i','Pi','PI']);
    const found=new Set();
    const note=n=>{if(n&&n.kind==='MPIdentifier'){const v=norm(n.value);if(bound.has(v))found.add(v);}};
    const binder=n=>{
      if(!n)return;
      if(n.kind==='MPIdentifier')note(n);
      else if(n.kind==='MPIndexing')binder(n.target);
      else if(n.kind==='MPList')n.items.forEach(binder);
      else if(n.kind==='MPOperation'&&n.op===':')binder(n.lhs);
    };
    const walk=n=>{
      if(!n||typeof n!=='object')return;
      if(n.kind==='MPOperation'&&n.op===':'){binder(n.lhs);}
      if(n.kind==='MPOperation'&&n.op===':='){const l=n.lhs;if(l.kind==='MPFunctionCall')l.args.forEach(binder);if(l.kind==='MPIndexing')l.indices.forEach(binder);}
      if(n.kind==='MPFunctionCall'&&n.name.kind==='MPIdentifier'){
        const name=norm(n.name.value);
        if(name==='lambda'&&n.args[0]?.kind==='MPList')n.args[0].items.forEach(binder);
        if(name==='block'&&n.args[0]?.kind==='MPList')n.args[0].items.forEach(binder);
        if(BINDERS.includes(name))binder(n.args[1]);
        if(CONTEXT_ORDER.has(name))n.args.forEach(binder);
      }
      if(n.kind==='MPLoop')for(const bit of n.configuration||[])if(bit.mode==='for')binder(bit.parameter);
      children(n).forEach(walk);
    };
    for(const text of [...texts,...Object.values(includes).map(file=>typeof file==='string'?libraryText(file):null)]){
      if(typeof text!=='string'||!text.trim())continue;
      let root;try{root=parseWithInsertedSemicolons(text,'prescan').root;}catch(error){continue;}
      root.items.forEach(walk);
    }
    for(const v of found)state.noMap.add(v);
  }

  // `where` names the text for errors. Returns the Maxima text of one expression and what it reads, calls, writes and defines.
  function analyse(node,source,where,random=false,options={}){
    const read=new Set(),calls=new Set(),written=new Set(),defined=new Set();let replacements=[],count=0,quoted=0;
    const callbackSymbols='['+[...callbacks].filter(name=>random||!/^(rand|random|multiselqn)/.test(name)).map(name=>"'"+name).join(',')+']';
    // Invariant: after this walk every MPIdentifier of the tree (call heads included) holds its normalised name, the text
    // that will be emitted for it is that same name, and every check below reads the node's value. An identifier whose
    // normalisation would introduce anything but letters, digits, `_` or `%` is refused (it would change the syntax).
    (function normalise(n){
      if(n&&typeof n==='object'&&n.kind==='MPIdentifier'){
        const value=norm(n.value);
        if(value!==n.value){
          if(!/^[\p{L}\p{N}_%]+$/u.test(value))fail(where,'unsupported character in a name: '+n.value);
          replacements.push([n.position.start.offset,n.position.end.offset,value]);n.value=value;
        }
      }
      for(const child of children(n))normalise(child);
    })(node);
    function render(n){
      const start=n.position.start.offset,end=n.position.end.offset;
      let text=source.slice(start,end);
      for(const [a,b,value] of replacements.filter(([a,b])=>a>=start&&b<=end).sort((a,b)=>b[0]-a[0]))text=text.slice(0,a-start)+value+text.slice(b-start);
      return text;
    }
    function replace(n,text){
      const a=n.position.start.offset,b=n.position.end.offset;
      replacements=replacements.filter(([start,end])=>start<a||end>b);replacements.push([a,b,text]);
    }
    const isLambda=n=>n.kind==='MPFunctionCall'&&n.name.kind==='MPIdentifier'&&n.name.value==='lambda';
    const pure=n=>n.kind==='MPIdentifier'&&callbacks.has(aliases[n.value]||n.value);
    function inspect(expression,extra='true'){
      return 'local(ctm_inspect),ctm_inspect(ctm_e):=if atom(ctm_e) then true else ('
        +'if member(string(op(ctm_e)),['+[...syntaxFunctions,'ctm_inspect'].map(quote).join(',')+']) then error("unsupported syntax rewriting") else true,'
        +extra+',every(ctm_inspect,args(ctm_e))),ctm_inspect('+expression+')';
    }
    function writeName(identifier,why){
      const name=safeName(identifier.value,where);
      if(state.inputs.has(name)&&!options.allowInputWrites)fail(where,'an input is written: '+name);
      written.add(name);
    }
    // The base identifier(s) of an assignment target.
    function target(lhs,depth){
      if(lhs.kind==='MPIdentifier'){writeName(lhs);return;}
      if(lhs.kind==='MPIndexing'&&lhs.target.kind==='MPIdentifier'){
        if(libraryName(lhs.target.value))fail(where,'an array is written on a name that the runtime defines: '+lhs.target.value);
        writeName(lhs.target);
        for(const index of lhs.indices)for(const item of index.items)visit(item,depth+1);
        return;
      }
      if(lhs.kind==='MPList'&&lhs.items.length){for(const item of lhs.items)target(item,depth+1);return;}
      fail(where,'unsupported assignment target');
    }
    // Parameters of a function definition, a lambda or a block: identifiers, `name:value` (block), `[rest]`.
    function parameters(items,depth,allowInit=false){
      for(const item of items){
        if(item.kind==='MPIdentifier'){safeName(item.value,where);continue;}
        if(item.kind==='MPList'&&item.items.length===1&&item.items[0].kind==='MPIdentifier'){safeName(item.items[0].value,where);continue;}
        if(allowInit&&item.kind==='MPOperation'&&item.op===':'&&item.lhs.kind==='MPIdentifier'){safeName(item.lhs.value,where);visit(item.rhs,depth+1);continue;}
        fail(where,'unsupported parameter');
      }
    }
    // A name with the evflag property is a flag to ev whatever the program bound it to (ev(x,simp) with simp:false still simplifies,
    // and the value is never read), so it stays a bare name: wrapping it would evaluate it. Any other name is plain only if the
    // program neither assigns nor writes it.
    const propertyFlag=f=>f.kind==='MPIdentifier'&&(evaluationFlags.has(f.value)||(data.security[f.value]?.evflag&&data.security[f.value].evflag!=='f'));
    const plainFlag=f=>propertyFlag(f)||f.kind==='MPIdentifier'&&!state.variableNames.has(f.value)&&!written.has(f.value)
      &&(callbacks.has(f.value)||(data.security[f.value]?.evfun&&data.security[f.value].evfun!=='f'));
    function evFlag(flag,depth){
      // A flag of ev: an evaluation flag or function the security map allows, a pure callback, a variable of the author
      // (it holds equations), or an equation or a list of equations (a substitution).
      if(flag.kind==='MPIdentifier'){
        const entry=data.security[flag.value];
        if(callbacks.has(flag.value)||evaluationFlags.has(flag.value)||state.variableNames.has(flag.value)||written.has(flag.value))return flag;
        if(entry&&(entry.evflag&&entry.evflag!=='f'||entry.evfun&&entry.evfun!=='f'))return flag;
        // A symbol that no rule names is inert as a flag (ev(1,eval_string) does nothing), but never a symbol that this
        // engine refuses to call or to write.
        if(!callRefusal(flag.value)&&!HEAD_BUILDERS.has(flag.value)&&!writeRefusal(flag.value))return flag;
        fail(where,'unsupported native evaluation flag');
      }
      // A call as a flag (ev(r,solve(eq,r))) is evaluated as every call is: it is compiled by the rules for calls.
      if(flag.kind==='MPFunctionCall')return flag;
      // A list element that holds an equation (ev(f,solutions[1])).
      if(flag.kind==='MPIndexing'&&(flag.target.kind==='MPIdentifier'||flag.target.kind==='MPFunctionCall'))return flag;
      if(flag.kind==='MPOperation'&&(flag.op==='='||flag.op===':')){
        // The left side is bound while the payload is evaluated: a name the author may not write is refused here as
        // in every other place, and a call on the left side (f(x)=...) is a pattern, not a call.
        const lhs=flag.lhs;
        if(lhs.kind==='MPIdentifier'){
          if(!evaluationFlags.has(lhs.value)&&!(data.security[lhs.value]?.evflag&&data.security[lhs.value].evflag!=='f')){
            const why=writeRefusal(lhs.value);
            if(why&&!(why==='a constant'))fail(where,'an evaluation binding names '+why+': '+lhs.value);
            if(why==='a constant'&&CONSTANT_WRITES.has(lhs.value))fail(where,'an evaluation binding names a constant: '+lhs.value);
          }
        }else if(lhs.kind==='MPFunctionCall'&&lhs.name.kind==='MPIdentifier'){
          const why=callRefusal(lhs.name.value);
          if(why)fail(where,'an evaluation binding names a forbidden function '+lhs.name.value+': '+why);
        }else if(lhs.kind==='MPIndexing'&&lhs.target.kind==='MPIdentifier'){
          const why=writeRefusal(lhs.target.value);
          if(why)fail(where,'an evaluation binding names '+why+': '+lhs.target.value);
        }else fail(where,'unsupported native evaluation binding');
        return flag;
      }
      if(flag.kind==='MPList'){for(const item of flag.items)evFlag(item,depth);return flag;}
      fail(where,'unsupported native evaluation flag');
    }
    // Run-time check of the value that an evaluation binding gives to a name: a symbol such as eval_string bound to a call
    // head would be called when the payload is evaluated (ev(foo(x),foo=eval_string)).
    function checkedValue(text,node){
      if(node.kind==='MPInteger'||node.kind==='MPFloat'||node.kind==='MPString'||node.kind==='MPBoolean')return text;
      return 'block([ctm_v],ctm_v:('+text+'),%_C(ctm_v),ctm_v)';
    }
    function visit(n,depth=0,asCallback=false){
      if(++count>2500||depth>100) fail(where,'author syntax exceeds its structural bound');
      if(n.kind==='MPFunctionCall')return call(n,depth,asCallback);
      if(n.kind==='MPOperation'&&n.op===':'){
        target(n.lhs,depth);
        visit(n.rhs,depth+1);
        return;
      }
      if(n.kind==='MPOperation'&&n.op===':='){
        const name=definitionName(n.lhs);
        if(!name)fail(where,'unsupported function definition');
        const why=functionDefinitionRefusal(name.value);
        if(why)fail(where,'a function definition names '+why+': '+name.value);
        if(n.lhs.kind==='MPIndexing'&&libraryName(name.value))fail(where,'an array is defined on a name that the runtime defines: '+name.value);
        // A definition inside the right side of a definition would define a global function at the call, outside local(): it is accepted
        // only as a statement of a block that has declared its name with local() before it (a function that is local to the call).
        if(nestedDefinitionOutsideLocal(n.rhs))fail(where,'a function definition inside a function definition (accepted only as a statement of a block after local(name))');
        if(options.noDefinitions)fail(where,'a function is defined here, where only expressions are supported');
        defined.add(name.value);
        if(n.lhs.kind==='MPFunctionCall')parameters(n.lhs.args,depth);
        else for(const index of n.lhs.indices)parameters(index.items,depth);
        visit(n.rhs,depth+1);
        return;
      }
      if(n.kind==='MPOperation'&&(n.op==='::'||n.op==='::=')) fail(where,'macro and indirect assignments are not supported');
      if(n.kind==='MPLoop'){
        for(const bit of n.configuration||[]){
          if(bit.mode==='for'){
            const p=bit.parameter;
            if(p.kind==='MPIdentifier')safeName(p.value,where);
            else if(p.kind==='MPOperation'&&p.op===':'&&p.lhs.kind==='MPIdentifier'){safeName(p.lhs.value,where);visit(p.rhs,depth+1);}
            else fail(where,'unsupported loop variable');
          }else visit(bit.parameter,depth+1);
        }
        visit(n.body,depth+1);
        return;
      }
      if(n.kind==='MPEvaluationFlag'||n.kind==='MPAnnotation') fail(where,'unsupported native author control construct '+n.kind);
      if(n.kind==='MPPrefixOp'&&['?','??',"''"].includes(n.op.trim())) fail(where,'Lisp escapes and dynamic evaluation are unsupported');
      if(n.kind==='MPPrefixOp'&&n.op.trim()==="'"&&n.rhs?.kind==='MPFunctionCall'&&syntaxFunctions.has(n.rhs.name?.value)
        // 'sum and 'product hold a sum: the summand is compiled like every expression (its calls carry %_C, which runs again when the sum is evaluated).
        &&!['sum','product'].includes(n.rhs.name?.value))fail(where,'unsupported quoted executable syntax');
      if(n.kind==='MPIdentifier'){
        // A symbol that STACK's library forbids is never a value: passed to every, map, a lambda or ev it would be called.
        // `newline` (the text of one line break) is read by the files of STACK's contributed code that is included.
        if(unsafeSymbol(n.value)&&!(options.trusted&&n.value==='newline'))fail(where,'a forbidden or function-valued symbol is used as a value: '+n.value);
        // castext is refused as a call head (above); the bare name is refused too, so map(castext,...) and apply(castext,...) cannot reach it.
        if(norm(n.value)==='castext')fail(where,'castext is not supported by the native engine (its text is not evaluated here), not even as a value');
        // A variable that the pinned security map marks 'f' (key, title, `_`, `__`, ...) is refused when read, as when written;
        // only the option keywords that open a list argument of plot are exempt (marked below).
        if(!n.plotOption&&data.security[n.value]?.variable==='f')fail(where,'a variable that the security map forbids is read: '+n.value);
        {const entry=data.security[n.value];
         if(!n.plotOption&&entry&&entry.function&&!entry.variable&&!entry.constant&&!entry.evflag&&!functions.has(aliases[n.value]||n.value)&&!state.variableNames.has(n.value)&&!written.has(n.value)
             &&(callRefusal(n.value)||CALLEE_ARGUMENT.has(n.value)||HEAD_BUILDERS.has(n.value)))
           fail(where,'a function name is used as a value: '+n.value);}
        if(n.value.startsWith('ctm_'))
          fail(where,'unsupported native author function or internal reference '+n.value);
        if(functions.has(aliases[n.value]||n.value)){
          if(!random&&/^(rand|random|multiselqn)/.test(n.value))fail(where,'random callbacks are only supported in question variables');
          calls.add(aliases[n.value]||n.value);
          if(aliases[n.value])replacements.push([n.position.start.offset,n.position.end.offset,aliases[n.value]]);
        }
        read.add(n.value);
        if(constants.has(n.value)&&!state.noMap.has(n.value)&&!PLAIN_SCOPE.get(norm(n.value))) replacements.push([n.position.start.offset,n.position.end.offset,constants.get(n.value)]);
        return;
      }
      // at_general_cas.class.php:120-125 gives the operands of an answer test the logic nouns (set_nounify(2)); the teacher's own code (question
      // and feedback variables, CASText) is written to Maxima as it is (ast.container.silent.class.php: nounify is null), so `not`, `and`
      // and `or` evaluate there.
      if(options.logicnoun&&n.kind==='MPOperation'&&['and','or'].includes(n.op)){
        const start=n.lhs.position.end.offset,end=n.rhs.position.start.offset;
        replacements.push([start,end,source.slice(start,end).replace(new RegExp('\\b'+n.op+'\\b'),'noun'+n.op)]);
      }
      if(options.logicnoun&&n.kind==='MPPrefixOp'&&n.op.trim()==='not'){
        const start=n.position.start.offset,end=n.rhs.position.start.offset;
        replacements.push([start,end,source.slice(start,end).replace(/\bnot\b/,'nounnot')]);
      }
      const q=n.kind==='MPPrefixOp'&&n.op.trim()==="'";
      if(q)quoted++;
      for(const child of children(n))visit(child,depth+1);
      if(q)quoted--;
    }
    // True when a function definition stands anywhere but directly in the statements of a block that names the function in an earlier local(...)
    // of that block: such a definition is local to the call of the block (Maxima restores the function when the block ends).
    function nestedDefinitionOutsideLocal(n){
      if(n.kind==='MPOperation'&&n.op===':=')return true;
      if(n.kind==='MPFunctionCall'&&n.name.kind==='MPIdentifier'&&norm(n.name.value)==='block'){
        const locals=new Set();
        const [declared,...statements]=n.args;
        if(declared&&nestedDefinitionOutsideLocal(declared))return true;
        for(const statement of statements){
          if(statement.kind==='MPFunctionCall'&&statement.name.kind==='MPIdentifier'&&norm(statement.name.value)==='local'){
            for(const item of statement.args)if(item.kind==='MPIdentifier')locals.add(norm(item.value));
            continue;
          }
          if(statement.kind==='MPOperation'&&statement.op===':='){
            const defined=statement.lhs.kind==='MPFunctionCall'&&statement.lhs.name.kind==='MPIdentifier'?norm(statement.lhs.name.value):null;
            if(defined===null||!locals.has(defined)||nestedDefinitionOutsideLocal(statement.rhs))return true;
            continue;
          }
          if(nestedDefinitionOutsideLocal(statement))return true;
        }
        return false;
      }
      return children(n).some(nestedDefinitionOutsideLocal);
    }
    // The text of an argument that is a function to apply: kept as it is when it is a pure callback or a lambda written in
    // place, else it is evaluated once into a local and checked by %_C before the call (996: apply(foo(),...) =>
    // block([_tmp],_tmp:foo(),%_C(_tmp),apply(_tmp,...))).
    // The left side of a substitution or of an evaluation binding (ev(x,i=i0), subst(e=2,x), at(x,e=2)) names a symbol that the
    // equation gives a value to. Inside that call the name stays the symbol: the runtime holds e, i and pi as variables whose
    // values are %e, %i and %pi, so `e` evaluates to %e wherever it is not bound, and the binding then acts on the symbol. The
    // rest of the question is not affected.
    const PLAIN_SCOPE=new Map();
    function bindingNames(args){
      const names=[];
      const one=a=>{
        if(a&&a.kind==='MPOperation'&&(a.op==='='||a.op===':')&&a.lhs.kind==='MPIdentifier'&&constants.has(norm(a.lhs.value)))names.push(norm(a.lhs.value));
        else if(a&&a.kind==='MPList')a.items.forEach(one);
      };
      args.forEach(one);
      return names;
    }
    function call(n,depth,asCallback){
      if(n.name.kind==='MPIdentifier'&&norm(n.name.value)==='castext')fail(where,'castext() in question or feedback variables is not supported by the native engine (its text is not evaluated here)');
      if(quoted>0){
        // Nothing inside a quote is rewritten, and a quoted expression is evaluated later (ev, an answer test, a text): a call that builds or
        // runs code, or whose head is not a plain name, is refused at any depth of a quote, whatever groups or lists surround it.
        if(n.name?.kind!=='MPIdentifier')fail(where,'unsupported quoted executable syntax: the head of a quoted call is not a name');
        const head=norm(n.name.value);
        // ev(expr,simp) inside a noun form ('int(x^ev(n-1,simp),x)) is an idiom of the library's questions: its flags must be plain evaluation flags.
        if(head==='ev'){
          // A flag is a plain evaluation flag, or a binding name=value whose value holds no call and no string (ev(ak,k=n+1)); a bound name is never
          // the head of a call of the evaluated expression, so a binding can change a value and never a function that is called.
          const bound=new Set(),walk=(node,visitor)=>{visitor(node);for(const child of children(node))walk(child,visitor);};
          for(const flag of n.args.slice(1)){
            if(flag.kind==='MPIdentifier'){
              const entry=data.security[norm(flag.value)];
              if(evaluationFlags.has(norm(flag.value))||(entry?.evflag&&entry.evflag!=='f'))continue;
            }else if(flag.kind==='MPOperation'&&flag.op==='='&&flag.lhs.kind==='MPIdentifier'){
              let plain=true;
              walk(flag.rhs,node=>{if(node.kind==='MPFunctionCall'||node.kind==='MPString')plain=false;});
              if(plain){bound.add(norm(flag.lhs.value));continue;}
            }
            fail(where,'unsupported quoted executable syntax: ev with a flag that is not a plain evaluation flag or a binding to a value');
          }
          walk(n.args[0]??n,node=>{if(node.kind==='MPFunctionCall'&&node.name.kind==='MPIdentifier'&&bound.has(norm(node.name.value)))fail(where,'unsupported quoted executable syntax: ev binds the name of a function that it calls');});
        }else if(QUOTED_EXECUTABLE.has(head))fail(where,'unsupported quoted executable syntax: '+head);
      }
      const binders=n.name.kind==='MPIdentifier'&&['ev','subst','at'].includes(norm(n.name.value))?bindingNames(n.args):[];
      for(const name of binders)PLAIN_SCOPE.set(name,(PLAIN_SCOPE.get(name)||0)+1);
      try{return callInner(n,depth,asCallback);}
      finally{for(const name of binders)PLAIN_SCOPE.set(name,PLAIN_SCOPE.get(name)-1);}
    }
    function callInner(n,depth,asCallback){
      const head=n.name;
      if(head.kind==='MPFunctionCall'){
        // f(x)(y): STACK's pattern (%_C(f),%_C(f(x)),f(x)(y)), with the head evaluated once into a local.
        visit(head,depth+1);
        for(const arg of n.args)visit(arg,depth+1);
        replace(n,'block([ctm_h],ctm_h:'+render(head)+',%_C(ctm_h),ctm_h('+n.args.map(render).join(',')+'))');
        return;
      }
      if(head.kind!=='MPIdentifier') fail(where,'dynamic function calls require a separate capability');
      // STACK filter 002_log_candy turns these two one-argument calls into lg(argument,10).
      // Only the parsed call changes. Its argument still goes through the ordinary compiler.
      const base10=head.value==='log10'||head.value==='log_10';
      if(base10&&n.args.length!==1)fail(where,head.value+' needs one argument');
      const target=base10?'lg':aliases[head.value]||head.value;
      if(!random&&/^(rand|random|multiselqn)/.test(target)&&n!==options.xmlPermutation)
        fail(where,'unsupported native author call '+target);
      const refusal=functions.has(target)?'':callRefusal(target);
      if(refusal)fail(where,'unsupported native author call '+target+': '+refusal);
      // An input holds the learner's text; calling it would apply learner text as a function.
      if(state.inputs.has(head.value)||base10&&state.inputs.has(target))fail(where,'an input is called as a function: '+head.value);
      // plot(expr, [x,a,b], [box,false], ...): the first item of an option list is a keyword, not a function value.
      if(target==='plot')for(const arg of n.args)if(arg.kind==='MPList'&&arg.items[0]?.kind==='MPIdentifier'&&PLOT_OPTIONS.has(arg.items[0].value))arg.items[0].plotOption=true;
      // Names a lambda, block, iteration or loop binds are written names.
      if(target==='lambda'){
        if(n.args[0]?.kind!=='MPList')fail(where,'unsupported lambda parameters');
        parameters(n.args[0].items,depth);
        for(const arg of n.args.slice(1))visit(arg,depth+1);
        calls.add('lambda');return;
      }
      if(target==='block'){
        // block(s:0, ...) without a list of locals: every argument is a statement.
        const locals=n.args[0]?.kind==='MPList';
        if(locals)parameters(n.args[0].items,depth,true);
        for(const arg of locals?n.args.slice(1):n.args)visit(arg,depth+1);
        calls.add('block');return;
      }
      // makelist(expr,n) makes n copies; the other forms name an iteration variable.
      if(BINDERS.includes(target)&&n.args.length>=2&&!(target==='makelist'&&n.args.length===2)){
        // The second argument names the variable that the call binds to every item (a name that the program or the runtime reads
        // as something other than a value is refused here as it is where it is written). makeset binds a list of names.
        const names=target==='makeset'?(n.args[1]?.kind==='MPList'&&n.args[1].items.length?n.args[1].items:null):[n.args[1]];
        if(!names||names.some(x=>x?.kind!=='MPIdentifier'))fail(where,'unsupported iteration variable');
        for(const x of names)safeName(x.value,where);
      }
      if(target==='ev'){
        // 995 and 996: ev(p,flags) => ev(%_E(p),flags); a payload that calls functions is evaluated first with the simp of the
        // call (iss824). Every flag is checked, every binding value is checked at run time.
        if(n.args.length<1)fail(where,'ev needs an expression');
        const payload=n.args[0];
        for(const flag of n.args.slice(1))evFlag(flag,depth);
        // `name:value` as a flag binds the name for this evaluation only (ev(x,simp:true)): it is no write of the program, so only the
        // value is visited (the name was checked by evFlag, as the left side of name=value is).
        for(const [at,arg] of n.args.entries())visit(at>0&&arg.kind==='MPOperation'&&arg.op===':'&&arg.lhs.kind==='MPIdentifier'?arg.rhs:arg,depth+1);
        const flags=n.args.slice(1).map(flag=>{
          // A flag that is no literal equation (a variable that holds equations, an index, a call) binds names to values that the compiler does not
          // read: ctm_bindcheck stops a bound name or a value that no program may use.
          const one=f=>f.kind==='MPOperation'&&(f.op==='='||f.op===':')?render(f.lhs)+f.op+checkedValue(render(f.rhs),f.rhs):f.kind==='MPList'?'['+f.items.map(one).join(',')+']'
            :plainFlag(f)?render(f):'ctm_bindcheck('+render(f)+')';
          return one(flag);
        });
        let simpArg=null;
        for(const flag of n.args.slice(1)){
          if(flag.kind==='MPIdentifier'&&flag.value==='simp')simpArg='true';
          else if(flag.kind==='MPOperation'&&(flag.op===':'||flag.op==='=')&&flag.lhs.kind==='MPIdentifier'&&flag.lhs.value==='simp')simpArg=render(flag.rhs);
        }
        const hasCalls=containsCall(payload);
        calls.add('ev');
        const tail=(inner)=>'ev(%_E('+inner+')'+flags.map(f=>','+f).join('')+')';
        if(!hasCalls){replace(n,tail(render(payload)));return;}
        replace(n,simpArg===null
          ?'block([%_sev_e],%_sev_e:'+render(payload)+',ev(%_E(%_sev_e)'+flags.map(f=>','+f).join('')+'))'
          :'block([%_sev_e,%_sev_s],%_sev_s:simp,simp:'+simpArg+',%_sev_e:'+render(payload)+',simp:%_sev_s,ev(%_E(%_sev_e)'+flags.map(f=>','+f).join('')+'))');
        return;
      }
      if(target==='at'&&!quoted){
        // at(expr, eqs) binds the names of the equations while it evaluates expr, as ev does: the names and the values are checked as ev's.
        if(n.args.length!==2)fail(where,'at takes an expression and equations');
        evFlag(n.args[1],depth);
        for(const arg of n.args)visit(arg,depth+1);
        calls.add('at');
        const eqs=n.args[1];
        const bound=f=>f.kind==='MPOperation'&&(f.op==='='||f.op===':')?render(f.lhs)+'='+checkedValue(render(f.rhs),f.rhs):f.kind==='MPList'?'['+f.items.map(bound).join(',')+']':'ctm_bindcheck('+render(f)+')';
        replace(n,'%_E(at('+render(n.args[0])+','+bound(eqs)+'))');return;
      }
      if(target==='subst'){
        if(n.args.length!==2&&n.args.length!==3)fail(where,'unsupported substitution rules: use subst(new,old,expression) or subst(old=new,expression)');
        if(n.args.length===3&&n.args[1].kind==='MPIdentifier'&&functions.has(n.args[1].value)&&!pure(n.args[0])&&!isLambda(n.args[0]))fail(where,'unsupported function substitution');
        for(const arg of n.args)visit(arg,depth+1);
        calls.add('subst');
        const args=n.args.map(render);
        if(n.args.length===3){
          replace(n,'block([ctm_new:'+args[0]+',ctm_old:'+args[1]+',ctm_expr:'+args[2]+'],'
            +inspect('ctm_expr','if is(equal(op(ctm_e),ctm_old)) and not member(ctm_new,'+callbackSymbols+') then error("unsupported function substitution") else true')
            +',subst(ctm_new,ctm_old,ctm_expr))');
        }else{
          replace(n,'block([ctm_eqs:'+args[0]+',ctm_expr:'+args[1]+'],ctm_eqs:if listp(ctm_eqs) then ctm_eqs else [ctm_eqs],'
            +inspect('ctm_expr','if some(lambda([ctm_q],is(equal(op(ctm_e),lhs(ctm_q))) and not member(rhs(ctm_q),'+callbackSymbols+')),ctm_eqs) then error("unsupported function substitution") else true')
            +',subst(ctm_eqs,ctm_expr))');
        }
        return;
      }
      if(target==='substinpart'&&(n.args.length<3||n.args.slice(2).some(i=>!/^\d+$/.test(source.slice(i.position.start.offset,i.position.end.offset))||Number(source.slice(i.position.start.offset,i.position.end.offset))<1)))fail(where,'unsupported operator or dynamic part substitution');
      calls.add(target);
      if(aliases[head.value]) replacements.push([head.position.start.offset,head.position.end.offset,target]);
      const calleeAt=calleePosition(target,n.args.length);
      for(const arg of n.args)visit(arg,depth+1);
      if(base10)replace(n,'lg('+render(n.args[0])+',10)');
      // Quoted (noun) calls are not wrapped, as in 996. The allowlisted pure functions are exempt: nothing in them reaches a
      // forbidden symbol.
      let text=null;
      if(calleeAt>=0){
        const callee=n.args[calleeAt];
        if(!pure(callee)&&!isLambda(callee)&&!quoted){
          // The function that a call applies is a lambda written in place, the name of a function, a quoted name, a string that names an
          // operator, or a variable that holds one of these; its value is checked at run time. A call, an index or any other expression is
          // refused: it could build the function from data (and the value of a symbol that it builds is not read before the call).
          const named=callee.kind==='MPIdentifier'?norm(callee.value):callee.kind==='MPString'?norm(String(callee.value))
            :callee.kind==='MPPrefixOp'&&callee.op.trim()==="'"&&callee.rhs?.kind==='MPIdentifier'?norm(callee.rhs.value):null;
          if(named===null&&!(options.trusted&&TRUSTED_COMPUTED_CALLEE.has(target))&&!EXPRESSION_OR_FUNCTION.has(target))fail(where,'unsupported function-valued argument of '+target+': it must be a lambda, the name of a function, a quoted name, a string or a variable');
          // A name that the question binds is a variable, and what it holds is checked below at run time; any other name is read as the
          // function that it names: the call that it would make must be one that a program may write.
          const variable=named===null||callee.kind==='MPIdentifier'&&(state.variableNames.has(named)||written.has(named)||state.inputs.has(named));
          if(named!==null&&state.inputs.has(named)&&callee.kind==='MPIdentifier')fail(where,'an input is used as a function: '+named);
          if(!variable&&(callRefusal(named)||HEAD_BUILDERS.has(named)||CALLEE_ONLY.has(named)||unsafeSymbol(named)))
            fail(where,'unsupported function-valued argument of '+target+': '+named+' is not a function that a program may apply');
          const args=n.args.map(render);
          if(callee.kind==='MPIdentifier'){
            // %_C(f) sees the value of f: a symbol or the name of one in a string is stopped there.
            text='(%_C('+render(callee)+'),'+render(head)+'('+args.join(',')+'))';
          }else{
            const rest=args.map((a,i)=>i===calleeAt?'ctm_c':a);
            text='block([ctm_c],ctm_c:'+args[calleeAt]+',%_C(ctm_c),'+render(head)+'('+rest.join(',')+'))';
          }
        }
      }
      // A function that applies or evaluates (CALLEE_ONLY) is called by its own name with the argument checks above; STACK's wrapper on its
      // head would refuse it, as it refuses its name as a function value.
      if(!quoted&&!functions.has(target)&&!CALLEE_ONLY.has(target)){replace(n,'(%_C('+target+'),'+(text||render(n))+')');return;}
      if(text&&!quoted){replace(n,text);return;}
      if(target==='substinpart'){
        const args=n.args.map(render);
        replace(n,'block([ctm_new:'+args[0]+',ctm_expr:'+args[1]+'],'+inspect('ctm_expr')+',substinpart(ctm_new,ctm_expr,'+args.slice(2).join(',')+'))');
      }
    }
    function containsCall(n){
      if(n.kind==='MPFunctionCall')return true;
      return children(n).some(containsCall);
    }
    visit(node);
    return {text:render(node),read,calls,written,defined};
  }

  // Only this exact call in an XML test may shuffle a question variable or the terms of a sum.
  // All arguments and the outer apply still go through the usual call and callback checks.
  function xmlTestPermutation(expr,names){
    const call=(node,name,count)=>node.kind==='MPFunctionCall'&&node.name.kind==='MPIdentifier'&&node.name.value===name&&node.args.length===count;
    const sum=call(expr,'apply',2)&&expr.args[0].kind==='MPString'&&expr.args[0].value==='+';
    const permutation=sum?expr.args[1]:expr;
    if(!call(permutation,'random_permutation',1))return null;
    const value=permutation.args[0];
    if(sum&&!call(value,'args',1))return null;
    const ref=sum?value.args[0]:value;
    return ref.kind==='MPIdentifier'&&names.includes(ref.value)&&!state.inputs.has(ref.value)?permutation:null;
  }

  // One author expression (answer-test arguments, input teachers, CASText blocks, options): no assignments or
  // definitions of its own.
  function operand(source,where,random=false,logicnoun=false,xmlVariables=null){
    const root=parse(source,where),items=root.items.filter(i=>i.kind!=='MPComment');
    if(items.length!==1||items[0].kind!=='MPStatement'||items[0].flags.length)fail(where,'expected one author expression without evaluation flags');
    const expr=items[0].expression,xmlPermutation=xmlVariables&&xmlTestPermutation(expr,xmlVariables);
    const found=analyse(expr,source,where,random,{noDefinitions:true,logicnoun,xmlPermutation});
    if(found.written.size||found.defined.size)fail(where,'nested writes or function definitions require a separate capability');
    return found;
  }

  // The evaluation flag of a statement (`expression, simp=false;`) as the argument of ev that 995 builds from it.
  function evaluationFlag(flag,where,source){
    if(flag.kind!=='MPEvaluationFlag'||flag.identifier?.kind!=='MPIdentifier')fail(where,'unsupported evaluation flag');
    const f=norm(flag.identifier.value);
    if(!evaluationFlags.has(f)&&!callbacks.has(f)&&!(data.security[f]?.evflag&&data.security[f].evflag!=='f')&&!(data.security[f]?.evfun&&data.security[f].evfun!=='f')
      &&(callRefusal(f)||HEAD_BUILDERS.has(f)||writeRefusal(f)))
      fail(where,'unsupported native evaluation flag '+f);
    // The value of the flag is what ev binds the name to: a truth value (a flag without a value is true), a number, a string, or a variable
    // (read like every other name and checked at run time). Any other expression is not read here, and is refused rather than read as true.
    const v=flag.value;
    if(!v)return f+'=true';
    const at=node=>source.slice(node.position.start.offset,node.position.end.offset);
    if(v.kind==='MPBoolean')return f+'='+String(v.value);
    if(['MPInteger','MPFloat','MPString'].includes(v.kind))return f+'='+at(v);
    if(v.kind==='MPPrefixOp'&&['-','+'].includes(v.op.trim())&&['MPInteger','MPFloat'].includes(v.rhs?.kind))return f+'='+at(v);
    if(v.kind==='MPIdentifier'){
      const found=analyse(v,source,where,false,{noDefinitions:true});
      return f+'=block([ctm_v],ctm_v:('+found.text+'),%_C(ctm_v),ctm_v)';
    }
    fail(where,'an evaluation flag takes a truth value, a number, a string or a variable as its value: '+f+'=...');
  }

  // The expression of a CASText `{@...@}` or `{#...#}` block (castext2 blocks/latex.block.php:35-46, raw.block.php:41-46): one
  // statement whose evaluation flags are the arguments of ev (stack_ast_container::make_from_teacher_source), so
  // `{@x, simp=false@}` is ev(x, simp=false). The value goes through the same checks as every author expression (995, 996).
  // What it writes is returned and never reaches the question: the block declares those names local (dynamic locals, as
  // every written name of a program is), where STACK lets the write stay in the session. `simp` is the exception worth
  // having: identify_simplification_modifications (ast.container.class.php:360-409) reads `simp` from the expression to decide how the
  // value is simplified and printed; `last` is the value that is last written or given as a flag, `outOfEv` whether it is
  // written outside an ev call (the value then leaves the block as the global simp).
  function castextOperand(source,where){
    const root=parse(source,where),items=root.items.filter(i=>i.kind!=='MPComment');
    if(items.length!==1||items[0].kind!=='MPStatement')fail(where,'expected one author expression');
    const statement=items[0],flags=statement.flags.map(flag=>evaluationFlag(flag,where,source));
    const found=analyse(statement.expression,source,where,false,{noDefinitions:true});
    if(found.defined.size)fail(where,'function definitions in a CASText block are not supported');
    const simp={last:null,outOfEv:false,modified:false};
    const isEv=p=>p&&p.kind==='MPFunctionCall'&&p.name.kind==='MPIdentifier'&&p.name.value==='ev';
    const seek=(n,parent,grand)=>{
      if(n.kind==='MPIdentifier'&&n.value==='simp'){
        if(parent&&parent.kind==='MPOperation'&&(parent.op===':'||parent.op==='=')&&parent.lhs===n){
          simp.modified=true;
          if(parent.rhs.kind==='MPBoolean')simp.last=!!parent.rhs.value;
        }
        if(isEv(parent)&&parent.args.indexOf(n)>0)simp.last=true;
        if(parent&&parent.kind==='MPOperation'&&parent.op===':'&&parent.lhs===n&&!isEv(grand))simp.outOfEv=true;
      }
      for(const child of children(n))seek(child,n,parent);
    };
    seek(statement.expression,null,null);
    for(const flag of statement.flags)if(flag.identifier.value==='simp'){
      simp.modified=true;
      if(!flag.value)simp.last=true;else if(flag.value.kind==='MPBoolean')simp.last=!!flag.value.value;
    }
    const text=flags.length?'ev(%_E('+found.text+'),'+flags.join(',')+')':found.text;
    return {text,read:found.read,calls:found.calls,written:[...found.written],simp};
  }

  // Question or feedback variables. `kind` is 'question' or 'feedback'. Returns the compiled statement and its references.
  function keyval(original,where,random=false,kind='question'){
    if(typeof original!=='string'||original.length>20000) fail(where,'author expression exceeds its text bound');
    const parsed=parseWithInsertedSemicolons(original,where);
    const write=[],steps=[],pieces=[],preamble=[],hoisted=[],called=new Set(),read=new Set(),defined=[],contexts=new Set();
    const addWrite=name=>{if(!write.includes(name))write.push(name);};
    // Each statement is kept as its text and its label as well (`tolerantSteps`), for the response tree, which classifies a failure statement by statement.
    const push=(text,label)=>{steps.push(ec(text,label));pieces.push([text,label]);};
    // The statements of the question variables that run before the others, whatever their place in the text: stack_unit_si_declare and texput, which read nothing
    // from the question (a name and a text, or one truth value, written out). They are kept apart as `context`, which the program runs first; every other
    // statement keeps its place.
    const first=(text,label)=>{if(kind==='question'){hoisted.push(ec(text,label));pieces.push([text,label]);}else push(text,label);};
    let source=parsed.source;
    const flagOf=flag=>evaluationFlag(flag,where,source);
    // stack_include_contrib("file.mac") is a statement of its own. STACK puts the statements of the file in its place (the text of the file
    // is the build's, from the STACK source of the runtime: the Python build reads it, checks it against the hashes of the runtime package and
    // passes it as `includes`); here they are compiled as the statements of the author are. A statement that only tests the library
    // (s_test_case) does nothing in a question and is left out. A file does not include another one.
    const queue=parsed.root.items.map((statement,at)=>({statement,at,source:parsed.source,where,included:null}));
    let included=0;
    for(let position=0;position<queue.length;position++){
      const {statement,at,source:entrySource,included:file}=queue[position],here=file?where+'/include('+file+')':where;
      source=entrySource;
      if(statement.kind==='MPComment')continue;
      if(statement.kind!=='MPStatement')fail(here,'unsupported statement');
      const node=statement.expression,label=here+'/'+at;
      if(node.kind==='MPFunctionCall'&&node.name.kind==='MPIdentifier'&&norm(node.name.value)==='s_test_case'&&file)continue;
      if(node.kind==='MPFunctionCall'&&node.name.kind==='MPIdentifier'&&['stack_include','stack_include_contrib'].includes(norm(node.name.value))){
        // stack_include("<address>") and stack_include_contrib("file.mac") are one mechanism. The Python build resolves an address to the file of the pinned
        // STACK release (compiler.include_path) and passes the text under the address as it is written, or {refused: reason}; no address is fetched.
        const call=norm(node.name.value);
        if(file)fail(here,call+': a file that is included does not include another one');
        if(statement.flags.length||node.args.length!==1||node.args[0].kind!=='MPString')fail(here,call+' takes the '+(call==='stack_include'?'address of the file':'name of the file')+' as a text, and no evaluation flag');
        const name=String(node.args[0].value);
        const entry=Object.hasOwn(includes,name)?includes[name]:undefined;
        if(entry&&typeof entry==='object'&&typeof entry.refused==='string')fail(here,call+'("'+name.slice(0,120)+'"): '+entry.refused);
        if(typeof entry!=='string')fail(here,call+'("'+name.slice(0,120)+'"): this build has no such file of STACK\'s contributed code');
        if(++included>8)fail(here,call+': at most 8 files');
        const renamed=libraryText(entry);
        const text=parseWithInsertedSemicolons(renamed,here+'/'+name);
        queue.splice(position+1,0,...text.root.items.map((inner,index)=>({statement:inner,at:index,source:text.source,where,included:name.replace(/[^A-Za-z0-9._\/:-]/g,'_')})));
        continue;
      }
      // Statements that change the Maxima context or the ordering of symbols: ordergreat, orderless, assume, declare
      // and stack_reset_vars. They are statements of the question or feedback variables only, and the session ends every
      // program with ctm_isolation_end (direct-runtime.js), which undoes them.
      if(node.kind==='MPFunctionCall'&&node.name.kind==='MPIdentifier'){
        const head=norm(node.name.value);
        if(['assume','declare','stack_reset_vars','texput','stack_unit_si_declare','stack_linear_algebra_declare',...CONTEXT_ORDER].includes(head)){
          if(statement.flags.length)fail(where,head+' takes no evaluation flags');
          if(head==='stack_unit_si_declare'){
            // stack_unit_si_declare(true) or (false): the units of the SI system, and how they are written. Only as a statement of the question or
            // feedback variables, with the name written out and one value written out (no variable, no computed value): the name of this function is
            // refused as a value everywhere else (it changes the TeX of every symbol, which the session undoes at the end of the program: direct-runtime.js).
            if(node.args.length!==1||node.args[0].kind!=='MPBoolean')fail(where,'stack_unit_si_declare is supported as stack_unit_si_declare(true) or stack_unit_si_declare(false) (a computed value is not supported)');
            contexts.add('units');first('stack_unit_si_declare('+(node.args[0].value?'true':'false')+')',label);continue;
          }
          if(head==='stack_linear_algebra_declare'){
            // stack_linear_algebra_declare(true): the TeX of the column and row vectors c(...) and r(...) (texput of c and r) and their declaration as nonscalar. A statement
            // of the question or feedback variables with the argument true written out, like stack_unit_si_declare: the name of the function is refused as a value everywhere
            // else. What it sets (the TeX properties of c and r, the declaration) is put back after the program: direct-runtime.js runs it in ISOLATION_PREWARM.
            if(node.args.length!==1||node.args[0].kind!=='MPBoolean'||node.args[0].value!==true)fail(where,'stack_linear_algebra_declare is supported as stack_linear_algebra_declare(true) (a computed value is not supported)');
            contexts.add('linear algebra');first('stack_linear_algebra_declare(true)',label);continue;
          }
          if(head==='texput'){
            // texput(name,"TeX"): the TeX that a symbol is written with. A statement of the question or feedback variables with the name of an
            // ordinary symbol and a TeX text written out, and nothing else (no function of TeX, no operator form, no name from a variable). The
            // text is checked as any other TeX of an author (the build refuses what MathJax would turn into a link, an id, a class, a style, a
            // loaded extension or a definition), and the property that it puts on the symbol is undone with the program (direct-runtime.js).
            const [target,text]=node.args;
            if(file&&node.args.length===2&&target.kind==='MPIdentifier'&&text.kind==='MPFunctionCall'&&text.name.kind==='MPIdentifier'&&norm(text.name.value)==='lambda'){
              // A file of STACK's contributed code (included by its hash) gives a symbol a function of TeX: texput(aug_matrix, lambda([ex], ...)). The function is
              // compiled like any other lambda of the file, so its calls carry the run-time checks; the property that texput puts on the symbol is undone with the program.
              const name=norm(target.value);
              if(!/^[A-Za-z][A-Za-z0-9_]*$/.test(name)||name.startsWith('ctm_')||unsafeSymbol(name))fail(where,'texput names an ordinary symbol');
              const found=analyse(text,source,where+'/texput',random,{noDefinitions:true});
              // The names that the function writes are the locals of its own block (the file is the one of the pinned release, checked by its hash).
              if(found.defined.size)fail(where,'the function of TeX of texput defines no function');
              found.calls.forEach(c=>called.add(c));found.read.forEach(n=>read.add(n));
              contexts.add('tex');first('texput('+name+','+found.text+')',label);continue;
            }
            if(node.args.length!==2||target.kind!=='MPIdentifier'||text.kind!=='MPString')
              fail(where,'texput is supported as texput(name, "TeX") with a name and a text written out (a function of TeX, an operator form and a computed text are not supported)');
            const name=norm(target.value);
            if(!/^[A-Za-z][A-Za-z0-9_]*$/.test(name)||name.startsWith('ctm_')||unsafeSymbol(name))fail(where,'texput names an ordinary symbol');
            const tex=String(text.value);
            if(tex.length>500||/[\u0000-\u001f\u007f-\u009f]/.test(tex))fail(where,'texput: the TeX text is longer than 500 characters or holds control characters');
            const unsafe=texCheck(tex);
            if(unsafe)fail(where,'texput writes the TeX command '+unsafe+', which MathJax would turn into a link, an id, a class, a style, a loaded extension or a macro of the page');
            contexts.add('tex');first('texput('+name+','+quote(tex)+')',label);continue;
          }
          if(CONTEXT_ORDER.has(head)){
            for(const arg of node.args){
              const name=arg.kind==='MPIdentifier'?norm(arg.value):'';
              if(!name||name.startsWith('ctm_')||unsafeSymbol(name)||libraryName(name)||(writeRefusal(name)&&!['%i','%e','%pi'].includes(name)))fail(where,head+' orders symbols that are given by name, and not names that the runtime defines');
            }
            // A symbol with a value, a function or any property of the runtime or of STACK's library is never ordered: the end of the ordering (kill)
            // would remove it. The check runs at the start of the program, on the runtime that runs it (properties does not evaluate its argument).
            // The property `noun` alone does not count: calling an undefined function (`x(y+1)` in an earlier question of the worker) leaves it on the symbol,
            // which carries no value, function or fact for kill to remove. The property `matchdeclare` of the one symbol `a` (the library's pattern variable, which the
            // trigonometric simplifier declares) does not count either: the general layer of direct-runtime.js puts the property list of a baseline symbol back after the program.
            for(const arg of node.args){
              const name=norm(arg.value);
              // Only the symbol `a` (the pattern variable that the contributed files order) may keep its property matchdeclare; for any other symbol it counts.
              if(!['e','i','pi','Pi','PI','%e','%i','%pi'].includes(name))preamble.push('if '+(name==='a'?'delete(matchdeclare,delete(noun,properties(a)))':'delete(noun,properties('+name+'))')+'#[] then error("an ordered symbol is already defined by the runtime")');
            }
            contexts.add('order');preamble.push(head+'('+node.args.map(a=>norm(a.value)).join(',')+')');continue;
          }
          if(head==='stack_reset_vars'){
            if(node.args.length>1)fail(where,'stack_reset_vars takes one argument');
            contexts.add('order');preamble.push('stack_reset_vars(true)');continue;
          }
          if(head==='declare'){
            const feature=node.args[1];
            if(node.args.length!==2||feature.kind!=='MPIdentifier'||!CONTEXT_FEATURES.has(feature.value))
              fail(where,'declare is supported for one symbol or a list of symbols with a feature that the Maxima context holds ('+[...CONTEXT_FEATURES].join(', ')+')');
            const list=node.args[0].kind==='MPList',symbols=list?node.args[0].items:[node.args[0]];
            const names=symbols.map(s=>{
              const name=s.kind==='MPIdentifier'?norm(s.value):'';
              if(!/^[A-Za-z][A-Za-z0-9_]*$/.test(name)||name.startsWith('ctm_')||unsafeSymbol(name))fail(where,'declare names ordinary symbols');
              return name;
            });
            contexts.add('facts');push('declare('+(list?'['+names.join(',')+']':names[0])+','+feature.value+')',label);continue;
          }
          // assume(...): comparisons, analysed like any other expression.
          const parts=node.args.map((arg,index)=>{
            const found=analyse(arg,source,where+'/'+index,random,{noDefinitions:true});
            if(found.written.size||found.defined.size)fail(where,'assume takes conditions only');
            found.calls.forEach(c=>called.add(c));found.read.forEach(n=>read.add(n));
            return found.text;
          });
          contexts.add('facts');push('assume('+parts.join(',')+')',label);continue;
        }
      }
      const found=analyse(node,source,where+'/'+(node.kind==='MPOperation'&&node.lhs?.kind==='MPIdentifier'?node.lhs.value:at),random,{allowInputWrites:kind==='feedback',trusted:!!file});
      found.calls.forEach(c=>called.add(c));found.read.forEach(n=>read.add(n));
      for(const name of found.written){addWrite(name);state.variableNames.add(name);}
      for(const name of found.defined){if(!defined.includes(name))defined.push(name);state.functionNames.add(name);}
      let text=found.text;
      if(statement.flags.length){
        // 995: `statement, flag;` is ev(value, flag=true); the value of an assignment is what is evaluated.
        const flags=statement.flags.map(flagOf);
        if(node.kind==='MPOperation'&&node.op===':'&&node.lhs.kind==='MPIdentifier'){
          const rhs=analyse(node.rhs,source,where+'/'+node.lhs.value,random,{noDefinitions:true});
          text=norm(node.lhs.value)+':ev(%_E('+rhs.text+'),'+flags.join(',')+')';
        }else text='ev(%_E('+text+'),'+flags.join(',')+')';
      }
      push(text,label);
    }
    // A function defined by the author is local to the program: its definition ends with the block, as a variable's value does.
    // `functions` lists them. The statement does not declare them: Maxima accepts one local(...) call per block, and only as a
    // statement of the block itself, so the program (question variables) and the response tree function (feedback variables)
    // declare them in the one local(...) of their own block.
    return {names:write,functions:defined,contexts:[...contexts],preamble,
      context:hoisted.length?'('+hoisted.join(',')+',if length(%ERR)>1 then error("native author definitions failed") else true)':null,random:[...called].some(c=>/^(rand|random|multiselqn)/.test(c)),
      statement:steps.length?'('+steps.join(',')+',if length(%ERR)>1 then error("native author definitions failed") else true)':null,
      // The same statements without the final check: a statement that fails leaves its names unassigned. Used where the program
      // only previews what the author's arguments evaluate to while the inputs are still unassigned.
      tolerant:steps.length?'('+steps.join(',')+',true)':null,
      tolerantSteps:pieces,
      references:{write:Object.fromEntries(write.map(n=>[n,true])),read:Object.fromEntries([...read].map(n=>[n,true]))}};
  }
  function ec(expression,where){return '_EC(errcatch('+expression+'),'+quote(where)+')';}

  return {state,keyval,operand,castextOperand,analyse,safeName,prescan,writeRefusal};
}
