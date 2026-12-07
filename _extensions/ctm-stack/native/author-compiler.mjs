// SPDX-License-Identifier: AGPL-3.0-or-later AND GPL-3.0-or-later
// Scoped author/CASText frontend using pinned upstream JS grammar actions.
// Produces syntax IR for the Python PRT compiler and native programs for
// author expressions; it never evaluates author maths in JavaScript.
import fs from 'node:fs/promises';
import {createHash} from 'node:crypto';
import maximaParser from './maxima-parser.cjs';
import castextParser from './castext-parser.cjs';
const data=JSON.parse(await fs.readFile(new URL('./compiler-data.json',import.meta.url)));
const globals=JSON.parse(await fs.readFile(new URL('./maxima-globals.json',import.meta.url)));
// Written names the author may not use: every symbol bound in Maxima or in STACK's library (`maxima`, `stack` and
// `runtime` of maxima-globals.json; `modulus`, `ibase` and `obase` are in `runtime`), the option variables that stay
// unbound until set (`options`: lognumer, poly_*, romberg*, ...), the variables the security map forbids ('f'), and the
// option variables whose value Maxima applies as a function. The option variables the pinned security map lets an
// author set (variable feature 's') and domain are ordinary math options: they stay writable, as assume_pos is,
// because a question variable is a block local and the setting ends with the block.
const WRITE_FORBIDDEN=new Set([...globals.maxima,...globals.stack,...(globals.runtime||[])]);
for(const [name,entry] of Object.entries(data.security))if(entry.variable==='s'&&!entry.function)WRITE_FORBIDDEN.delete(name);
WRITE_FORBIDDEN.delete('domain');
// Option variables that stay unbound until set change every later evaluation, whatever the security map says of them.
for(const name of globals.options||[])WRITE_FORBIDDEN.add(name);
// Option variables whose value Maxima applies as a function: matrix_element_* (every matrix product, sum and transpose),
// errorfun and sortfun, logconcoeffp (logcontract's predicate), the linear solvers of the linearalgebra package. Set to a
// symbol such as eval_string, a later ordinary call would run it: no author may write one, whether the security map marks
// it 's' or omits it.
export const FUNCTION_OPTIONS=['matrix_element_mult','matrix_element_add','matrix_element_transpose','errorfun','sortfun',
  'logconcoeffp','linear_solver','modular_linear_solver'];
for(const name of FUNCTION_OPTIONS)WRITE_FORBIDDEN.add(name);
// The variables the pinned security map marks 'f' (`key`, `title`, `grid`, `_`, `__`, ...) are neither written nor read
// by an author of this engine (reads: see the identifier rule below; the option keywords of a plot list are exempt).
for(const [name,entry] of Object.entries(data.security))if(entry.variable==='f')WRITE_FORBIDDEN.add(name);
// STACK runs its 150_replace_unicode_letters before every security filter; so does this compiler: every identifier is
// normalised first and every decision, and the emitted text, use the normalised name.
const norm=value=>{let v=value;for(const [old,replacement] of data.replacements)if(v.includes(old))v=v.split(old).join(replacement);return v;};
const quote=s=>'"'+String(s).replace(/\\/g,'\\\\').replace(/"/g,'\\"')+'"';
const bool=x=>x?'true':'false';
const map=pairs=>'["stack_map"'+Object.entries(pairs).map(([k,v])=>',['+quote(k)+','+v+']').join('')+']';
const scope=(locals,steps)=>'block(['+[...new Set(locals)].join(',')+'],'+steps.filter(Boolean).join(',')+')';
const dispvalue=expression=>'block([simp:false,fpprintprec:12,ctm_tv],ctm_tv:'+expression+',if stringp(ctm_tv) then ctm_tv else stack_dispvalue(ctm_tv))';
const exact=expression=>'block([ctm_print_value:'+expression+',fpprintprec:0],string(ctm_print_value))';
const ec=(expression,where)=>'_EC(errcatch('+expression+'),'+quote(where)+')';
const functions=new Set(('sqrt sin cos tan sec csc cot sinh cosh tanh sech csch coth exp log ln abs '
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
const aliases=Object.assign(Object.create(null),{ln:'log',cosec:'csc',cosech:'csch',arcsin:'asin',arccos:'acos',arctan:'atan',
  arcsec:'asec',arccot:'acot',arccsc:'acsc',arcsinh:'asinh',arccosh:'acosh',arctanh:'atanh',arcsech:'asech',arccoth:'acoth',arccsch:'acsch',
  arccosec:'acsc',arsinh:'asinh',arcosh:'acosh',artanh:'atanh',arsech:'asech',arcoth:'acoth',arcsch:'acsch'});
const constants=new Map([['e','%e'],['pi','%pi'],['Pi','%pi'],['PI','%pi'],['i','%i']]);
// These forms evaluate function arguments or syntax. They are supported only as
// audited direct calls, never as callbacks hidden in a collection or variable.
const syntaxFunctions=new Set('map sort sublist apply subst substinpart ev at lambda block if makelist sum product'.split(' '));
const callbacks=new Set([...functions].filter(name=>!syntaxFunctions.has(name)));
const evaluationFlags=new Set(['simp','numer','nouns','noeval']);
// STACK's teacher-level function rule (cassecurity.class.php): a call is refused when the pinned security map
// marks its function 'f'; everything else is allowed. Three further refusals are ours, see docs/native-authoring.qmd:
// functions that change the Maxima context outside a block (contextvariable/blockexternal features), and functions
// that call a function named by their argument (argumentasfunction/mapfunction), whose argument this transpiler
// cannot yet check the way STACK's %_C does at run time.
// The symbols STACK's own Maxima library forbids at run time (utils.mac FORBIDDEN_SYMBOLS_SET, which %_C and
// %_E check) and the functions the security map marks 'f', plus the symbols that reach Lisp or change global state.
const FORBIDDEN_SYMBOLS=new Set(["%th", "adapth_depth", "alias", "aliases", "alphabetic", "appendfile", "apropos", "assume_external_byte_order", "backtrace", "batch", "barsplot", "batchload", "boxchar", "boxplot", "bug_report", "build_info", "catch", "chdir", "close", "closefile", "compfile", "compile", "compile_file", "concat", "current_let_rule_package", "data_file_name", "deactivate", "debugmode", "define", "define_variable", "del_cmd", "demo", "dependencies", "describe", "dimacs_export", "dimacs_import", "entermatrix", "error", "error_size", "error_syms", "errormsg", "eval_string", "example", "feature", "featurep", "features", "file_name", "file_output_append", "file_search", "file_search_demo", "file_search_lisp", "file_search_maxima", "file_search_tests", "file_search_usage", "file_type", "filename_merge", "flength", "FORBIDDEN_SYMBOLS_SET", "fortindent", "fortran", "fortspaces", "fposition", "freshline", "functions", "fundef", "funmake", "grind", "gnuplot_cmd", "gnuplot_file_name", "gnuplot_out_file", "gnuplot_preamble", "gnuplot_ps_term_command", "gnuplot_term", "inchar", "infeval", "infolists", "kill", "killcontext", "labels", "leftjust", "ldisp", "ldisplay", "lisp", "linechar", "linel", "linenum", "linsolvewarn", "load", "load_pathname", "loadfile", "loadprint", "macroexpand", "macroexpand1", "macroexpansion", "macros", "manual_demo", "maxima_tempdir", "maxima_userdir", "mkdir", "multiplot_mode", "myoptions", "newline", "nolabels", "opena", "opena_binary", "openr", "openr_binary", "openw", "openw_binary", "outchar", "packagefile", "parse_string", "pathname_directory", "pathname_name", "pathname_type", "pickapart", "piece", "playback", "plotdf", "print", "print_graph", "printf", "printfile", "prompt", "psfile", "quit", "read", "read_array", "read_binary_array", "read_binary_list", "read_binary_matrix", "read_hashed_array", "read_list", "read_matrix", "read_nested_list", "read_xpm", "readline", "readonly", "refcheck", "rembox", "remvalue", "remfunction", "reset", "rmxchar", "room", "run_testsuite", "run_viewer", "save", "savedef", "scatterplot", "starplot", "stemplot", "set_plot_option", "setup_autoload", "setcheck", "setcheckbreak", "setval", "showtime", "sparse6_export", "sparse6_import", "splice", "sprint", "status", "stringout", "supcontext", "system", "tcl_output", "terminal", "tex", "testsuite_files", "throw", "time", "timer", "timer_devalue", "timer_info", "to_lisp", "trace", "trace_options", "transcompile", "translate", "translate_file", "transrun", "ttyoff", "untimer", "untrace", "user_preamble", "values", "with_stdout", "write_binary_data", "write_data", "writefile", "%_ce_rem"]);
for(const [name,entry] of Object.entries(data.security))if(entry.function==='f')FORBIDDEN_SYMBOLS.add(name);
FORBIDDEN_SYMBOLS.add('ATValidator');
for(const name of ['eval_string','parse_string','kill','remvalue','reset','remfunction','remove','remarray','remrule','set_random_state','make_random_state','verbify','nounify','concat','funmake','define','compile','translate','apply','eval','buildq','killcontext','supcontext','activate','deactivate','declare','assume','forget','put','qput','alias','ordergreat','orderless','unorder','stack_randseed','remrule','depends','gensym','make_string_input_stream','make_string_output_stream','get_output_stream_string','prederror','sequal_lisp'])FORBIDDEN_SYMBOLS.add(name);
// Functions that build or replace the head of an expression from a value.
const HEAD_BUILDERS=new Set(['verbify','nounify','psubst','sublis','opsubst','substpart','buildq','apply1','apply2','applyb1','funmake','concat','scanmap','fullmap','fullmapl','maplist','matrixmap','outermap','apply']);
const PLOT_OPTIONS=new Set(['box','axes','grid','legend','xlabel','ylabel','style','color','nticks','logx','logy','xtics','ytics','same_xy','same_xyz']);
const lispLike=name=>/^\?|lisp|^eval_string|^parse_string|^ev_string|^to_lisp/i.test(name);
// Functions whose first argument is applied to the elements of a list, as map's is.
const REDUCERS=new Set(['lreduce','rreduce','tree_reduce','xreduce']);
const unsafeSymbol=name=>FORBIDDEN_SYMBOLS.has(name)||lispLike(name);
// Names the author's own text binds (question variables, inputs, lambda parameters, iteration variables, block locals):
// calling one of them would call whatever function it holds.
let authorNames=new Set();
function callRefusal(name){
  // Not in STACK's list, but reaches Lisp evaluation through Maxima's own function table.
  if(lispLike(name))return 'evaluates Lisp or Maxima text';
  // The compiler's own namespace, and the answer test that applies a function the teacher names (apply(SO,[SA]), stackmaxima.mac:1810).
  if(name.startsWith('ctm_'))return 'is an internal name of the native compiler';
  if(name==='ATValidator')return 'applies a function named by its argument';
  if(FORBIDDEN_SYMBOLS.has(name))return 'forbidden at run time by the STACK library (FORBIDDEN_SYMBOLS_SET) or by this compiler';
  if(HEAD_BUILDERS.has(name))return 'builds or replaces a function head from a value';
  const entry=data.security[name];
  if(!entry)return '';
  if(entry.function==='f')return 'forbidden by the security map';
  if(entry.contextvariable||entry.blockexternal)return 'changes the Maxima context outside the question block';
  if((entry.mapfunction||entry.argumentasfunction)&&!functions.has(name))return 'applies a function named by its argument';
  return '';
}
function fail(where,message){throw new Error(where+': '+message);}
function safeName(value,where,allowFunction=false){
  if(typeof value!=='string'||!/^[A-Za-z][A-Za-z0-9_]*$/.test(value)||value.startsWith('ctm_')||!allowFunction&&constants.has(value)
      ||!allowFunction&&(functions.has(aliases[value]||value)||evaluationFlags.has(value)||data.security[value]?.function)) fail(where,'reserved or unsupported native name '+value);
  // A written name (question or feedback variable, lambda parameter, iteration variable, block local) is a block local
  // of the program, and Maxima locals are dynamic: writing FORBIDDEN_SYMBOLS_SET, values, functions, ratprint, %ERR ...
  // would change what %_C and the grading code see. A written name must be an ordinary symbol that is no known
  // Maxima or STACK variable (maxima-globals.json), no function of the security map and no reserved word.
  if(!allowFunction&&(data.security[value]?.globalyforbiddenvariable||WRITE_FORBIDDEN.has(value)||FORBIDDEN_SYMBOLS.has(value)||lispLike(value)))
    fail(where,'a written name must not be a Maxima or STACK variable, a function name or a reserved word: '+value);
  return value;
}
function children(node){
  return Object.entries(node).filter(([k])=>!['kind','position'].includes(k)).flatMap(([,v])=>Array.isArray(v)?v:[v]).filter(v=>v&&typeof v==='object'&&typeof v.kind==='string');
}
function parse(source,where){
  if(typeof source!=='string'||source.length>20000) fail(where,'author expression exceeds its text bound');
  try{return maximaParser.parse(source);}catch(error){fail(where,'unsupported Maxima syntax: '+error.message);}
}
// STACK reads keyvals with parse_and_insert_missing_semicolons (utils.php:231-260): where the parser stops
// because a statement separator is missing, it inserts one before the token it stopped at and parses again.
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
// The keyval text as STACK's parser reads it, with the missing statement separators written out.
export function withSemicolons(source){return parseWithInsertedSemicolons(source,'keyval').source;}
function analyse(node,source,where,random=false){
  const read=new Set(),calls=new Set(),bound=new Set();let replacements=[],count=0,quoted=0;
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
  function callback(n){
    if(n.kind==='MPFunctionCall'&&n.name.kind==='MPIdentifier'&&n.name.value==='lambda')return;
    if(n.kind!=='MPIdentifier'||!callbacks.has(aliases[n.value]||n.value))fail(where,'unsupported native function argument: use an allowlisted function or inline lambda');
  }
  function inspect(expression,extra='true'){
    return 'local(ctm_inspect),ctm_inspect(ctm_e):=if atom(ctm_e) then true else ('
      +'if member(string(op(ctm_e)),['+[...syntaxFunctions,'ctm_inspect'].map(quote).join(',')+']) then error("unsupported syntax rewriting") else true,'
      +extra+',every(ctm_inspect,args(ctm_e))),ctm_inspect('+expression+')';
  }
  function visit(n,depth=0,asCallback=false){
    if(++count>2500||depth>100) fail(where,'author syntax exceeds its structural bound');
    if(n.kind==='MPFunctionCall'){
      if(n.name.kind!=='MPIdentifier') fail(where,'dynamic function calls require a separate capability');
      const target=aliases[n.name.value]||n.name.value;
      if(!random&&/^(rand|random|multiselqn)/.test(target)) fail(where,'unsupported native author call '+target);
      {const why=functions.has(target)?'':callRefusal(target);if(why)fail(where,'unsupported native author call '+target+': '+why);}
      // A bound name holds a value, possibly the name of a function: STACK catches the call at run time (%_C);
      // here it is refused, wherever the name was bound (question variable, input, lambda, iteration, block).
      // STACK's plot(expr, [x,a,b], [box,false], ...): the first item of an option list is a keyword, not a function value.
      if(target==='plot')for(const arg of n.args)if(arg.kind==='MPList'&&arg.items[0]?.kind==='MPIdentifier'&&PLOT_OPTIONS.has(arg.items[0].value))arg.items[0].plotOption=true;
      if(authorNames.has(n.name.value)||bound.has(n.name.value))fail(where,'a bound name is called as a function: '+n.name.value);
      if(target==='lambda'&&n.args[0]?.kind==='MPList')for(const p of n.args[0].items)if(p.kind==='MPIdentifier')bound.add(p.value);
      if(['makelist','sum','product','create_list'].includes(target)&&n.args[1]?.kind==='MPIdentifier')bound.add(n.args[1].value);
      if(target==='block'&&n.args[0]?.kind==='MPList')for(const p of n.args[0].items)if(p.kind==='MPIdentifier')bound.add(p.value);
      const callbackAt=target==='map'||REDUCERS.has(target)?0:target==='sort'&&n.args.length>1||target==='sublist'&&n.args.length>1?1:-1;
      if(callbackAt>=0)callback(n.args[callbackAt]);
      if(target==='lambda'){
        if(!asCallback||n.args.length!==2||n.args[0].kind!=='MPList')fail(where,'unsupported stored lambda: use an inline callback');
        for(const param of n.args[0].items){if(param.kind!=='MPIdentifier')fail(where,'unsupported lambda parameter');safeName(param.value,where);}
      }
      if(['makelist','sum','product'].includes(target)){
        if(n.args[1]?.kind!=='MPIdentifier')fail(where,'unsupported iteration variable');safeName(n.args[1].value,where);
      }
      if(target==='block'&&n.args[0]?.kind==='MPList')for(const param of n.args[0].items){if(param.kind!=='MPIdentifier')fail(where,'unsupported block binding');safeName(param.value,where);}
      if(target==='ev')for(const flag of n.args.slice(1)){
        if(flag.kind!=='MPIdentifier'||!callbacks.has(flag.value)&&!evaluationFlags.has(flag.value))fail(where,'unsupported native evaluation flag');
      }
      if(target==='subst'){
        if(n.args.length!==3)fail(where,'unsupported substitution rules: use subst(new,old,expression)');
        if(n.args[1].kind==='MPIdentifier'&&functions.has(n.args[1].value))callback(n.args[0]);
      }
      if(target==='substinpart'&&(n.args.length<3||n.args.slice(2).some(i=>!/^\d+$/.test(source.slice(i.position.start.offset,i.position.end.offset))||Number(source.slice(i.position.start.offset,i.position.end.offset))<1)))fail(where,'unsupported operator or dynamic part substitution');
      calls.add(target);
      if(aliases[n.name.value]) replacements.push([n.name.position.start.offset,n.name.position.end.offset,target]);
      for(const [at,arg] of n.args.entries())visit(arg,depth+1,at===callbackAt);
      // STACK's 996 filter: every call of a function the author names runs through %_C, which stops a forbidden symbol
      // at run time (utils.mac:256-260). Quoted (noun) calls are not wrapped, as there. The allowlisted pure
      // functions are exempt: nothing in them reaches a forbidden symbol.
      if(!quoted&&!functions.has(target)){replace(n,'(%_C('+target+'),'+render(n)+')');return;}
      if(target==='subst'){
        const args=n.args.map(render);
        replace(n,'block([ctm_new:'+args[0]+',ctm_old:'+args[1]+',ctm_expr:'+args[2]+'],'
          +inspect('ctm_expr','if is(equal(op(ctm_e),ctm_old)) and not member(ctm_new,'+callbackSymbols+') then error("unsupported function substitution") else true')
          +',subst(ctm_new,ctm_old,ctm_expr))');
      }
      if(target==='substinpart'){
        const args=n.args.map(render);
        replace(n,'block([ctm_new:'+args[0]+',ctm_expr:'+args[1]+'],'+inspect('ctm_expr')+',substinpart(ctm_new,ctm_expr,'+args.slice(2).join(',')+'))');
      }
      return;
    }
    if(n.kind==='MPOperation'&&n.op.startsWith(':')) fail(where,'nested writes or function definitions require a separate capability');
    if(n.kind==='MPLoop'||n.kind==='MPEvaluationFlag'||n.kind==='MPAnnotation') fail(where,'unsupported native author control construct '+n.kind);
    if(n.kind==='MPPrefixOp'&&['?','??',"''"].includes(n.op.trim())) fail(where,'Lisp escapes and dynamic evaluation are unsupported');
    if(n.kind==='MPPrefixOp'&&n.op.trim()==="'"&&n.rhs?.kind==='MPFunctionCall'&&syntaxFunctions.has(n.rhs.name?.value))fail(where,'unsupported quoted executable syntax');
    if(n.kind==='MPIdentifier'){
      // A symbol that STACK's library forbids, or a function name that is not one of the pure callbacks, is never a value:
      // passed to every, map, a lambda or ev it would be called, which no static check follows.
      if(unsafeSymbol(n.value))fail(where,'a forbidden or function-valued symbol is used as a value: '+n.value);
      // A variable that the pinned security map marks 'f' (key, title, `_`, `__`, ...) is refused when read, as when written;
      // only the option keywords that open a list argument of plot are exempt (marked above).
      if(!n.plotOption&&data.security[n.value]?.variable==='f')fail(where,'a variable that the security map forbids is read: '+n.value);
      {const entry=data.security[n.value];
       if(!n.plotOption&&entry&&entry.function&&!entry.variable&&!entry.constant&&!entry.evflag&&!functions.has(aliases[n.value]||n.value))
         fail(where,'a function name is used as a value: '+n.value);}
      // A function passed to map is still executable authority even though it
      // is not syntactically a call. Keep callback references in the same
      // pure-function subset and reserve the compiler's own local namespace.
      if(n.value.startsWith('ctm_'))
        fail(where,'unsupported native author function or internal reference '+n.value);
      if(functions.has(aliases[n.value]||n.value)){
        if(!random&&/^(rand|random|multiselqn)/.test(n.value))fail(where,'random callbacks are only supported in question variables');
        calls.add(aliases[n.value]||n.value);
        if(aliases[n.value])replacements.push([n.position.start.offset,n.position.end.offset,aliases[n.value]]);
      }
      read.add(n.value);
      if(constants.has(n.value)) replacements.push([n.position.start.offset,n.position.end.offset,constants.get(n.value)]);
      else if(/[^\x00-\x7f]/.test(n.value)){
        let value=n.value;for(const [old,replacement] of data.replacements)value=value.split(old).join(replacement);
        if(value!==n.value) replacements.push([n.position.start.offset,n.position.end.offset,value]);
      }
    }
    if(n.kind==='MPOperation'&&['and','or'].includes(n.op)){
      const start=n.lhs.position.end.offset,end=n.rhs.position.start.offset;
      replacements.push([start,end,source.slice(start,end).replace(new RegExp('\\b'+n.op+'\\b'),'noun'+n.op)]);
    }
    if(n.kind==='MPPrefixOp'&&n.op.trim()==='not'){
      const start=n.position.start.offset,end=n.rhs.position.start.offset;
      replacements.push([start,end,source.slice(start,end).replace(/\bnot\b/,'nounnot')]);
    }
    const q=n.kind==='MPPrefixOp'&&n.op.trim()==="'";
    if(q)quoted++;
    for(const child of children(n))visit(child,depth+1);
    if(q)quoted--;
  }
  visit(node);
  return {text:render(node),read,calls};
}
function operand(source,where,random=false){
  const root=parse(source,where),items=root.items.filter(i=>i.kind!=='MPComment');
  if(items.length!==1||items[0].kind!=='MPStatement'||items[0].flags.length)fail(where,'expected one author expression without evaluation flags');
  return analyse(items[0].expression,source,where,random);
}
function keyval(original,where,random=false){
  if(typeof original!=='string'||original.length>20000) fail(where,'author expression exceeds its text bound');
  const {root,source}=parseWithInsertedSemicolons(original,where),write=[],steps=[],called=new Set(),read=new Set();
  for(const [at,statement] of root.items.entries()){
    if(statement.kind==='MPComment')continue;
    const node=statement.expression;
    if(statement.kind!=='MPStatement'||statement.flags.length||node.kind!=='MPOperation'||node.op!==':'||node.lhs.kind!=='MPIdentifier')fail(where,'only scoped name:expression assignments are supported');
    const key=safeName(node.lhs.value,where);
    if(write.includes(key))fail(where,'reassigned question variable '+key);
    const rhs=analyse(node.rhs,source,where+'/'+key,random);
    rhs.calls.forEach(c=>called.add(c));rhs.read.forEach(n=>read.add(n));
    write.push(key);steps.push(ec(key+':'+rhs.text,where+'/'+at));
  }
  // A variable used as a function name could hold the name of any function; STACK catches that at run time (%_C).
  for(const name of called)if(write.includes(name)||authorNames.has(name))fail(where,'a question variable is also called as a function: '+name);
  return {names:write,random:[...called].some(c=>/^(rand|random|multiselqn)/.test(c)),statement:steps.length?'('+steps.join(',')+',if length(%ERR)>1 then error("native author definitions failed") else true)':null,
    references:{write:Object.fromEntries(write.map(n=>[n,true])),read:Object.fromEntries([...read].map(n=>[n,true]))}};
}
function latexReplacements(){
  const r={'QMCHAR':'?','!LEFTSQ!':'\\left[','!LEFTR!':'\\left(','!RIGHTSQ!':'\\right]','!RIGHTR!':'\\right)'};
  for(const [tag,key] of [['ANDOR','equiv_ANDOR'],['SAMEROOTS','equiv_SAMEROOTS'],['MISSINGVAR','equiv_MISSINGVAR'],['ASSUMEPOSVARS','equiv_ASSUMEPOSVARS'],
    ['ASSUMEPOSREALVARS','equiv_ASSUMEPOSREALVARS'],['LET','equiv_LET'],['AND','equiv_AND'],['OR','equiv_OR'],['NOT','equiv_NOT'],['NAND','equiv_NAND'],
    ['NOR','equiv_NOR'],['XOR','equiv_XOR'],['XNOR','equiv_XNOR'],['IMPLIES','equiv_IMPLIES'],['BOOLTRUE','true'],['BOOLFALSE','false']]){
    if(typeof data.messages[key]!=='string')fail('compiler data','missing language key '+key);
    r['!'+tag+'!']=data.messages[key];
  }
  return r;
}
function mathMode(source) {
  let mode=null;
  for(const match of source.matchAll(/\\[()[\]]|\$\$?/g)) {
    let escaped=0;for(let at=match.index-1;at>=0&&source[at]==='\\';at--)escaped++;
    if(escaped%2)continue;
    const token=match[0];
    if(token==='\\('||token==='\\[')mode=token;
    else if(token==='\\)'||token==='\\]')mode=null;
    else if(mode===token)mode=null;
    else if(mode===null)mode=token;
  }
  return mode!==null;
}
export function compileIR(question){
  authorNames=new Set();
  const inputs=question.inputs.map(i=>safeName(i.name,'input'));
  inputs.forEach(n=>authorNames.add(n));
  const variables=keyval(question.variables,'question/variables',true);
  variables.names.forEach(n=>authorNames.add(n));
  if(inputs.some(n=>variables.names.includes(n)))fail('question','question variables collide with inputs');
  const statics={},math=[],feedbackNames=new Set(),grading={},prts={};
  let staticIndex=0,boards=0;
  const sourceText=JSON.stringify(question);
  let prefix;
  for(let nonce=0;nonce<10;nonce++) {
    prefix='//CTM_STATIC_'+createHash('sha256').update(String(nonce)+sourceText).digest('hex').slice(0,16)+'_';
    if(!sourceText.includes(prefix))break;
    if(nonce===9)fail('CASText','cannot allocate collision-free static markers');
  }
  const literal=value=>{
    if(value.length<20)return quote(value);
    const key=prefix+(staticIndex++)+'//';statics[key]=value;return quote(key);
  };
  function casttext(source,where,mathOutput=math,readOutput=new Set()){
    if(typeof source!=='string'||source.length>200000)fail(where,'CASText exceeds its text bound');
    if(source==='')return '""';
    let tree;try{tree=castextParser.parse(source);}catch(error){fail(where,'unsupported CASText syntax: '+error.message);}
    let count=0;
    function list(nodes){return '["%root"'+nodes.map(n=>','+visit(n)).join('')+']';}
    function visit(n){
      if(++count>3000)fail(where,'CASText exceeds its node bound');
      if(n.kind==='CTPRaw')return literal(n.value);
      if(n.kind==='CTPIOBlock'){
        if(!['input','validation','feedback'].includes(n.channel))fail(where,'unsupported IO channel '+n.channel);
        if(n.channel==='feedback'?!question.prts.some(p=>p.name===n.variable)&&!(n.variable==='checker'&&question.checker):!inputs.includes(n.variable))fail(where,'unknown IO target '+n.variable);
        return '["ioblock",'+quote(n.channel)+','+quote(n.variable)+']';
      }
      if(n.kind!=='CTPBlock')fail(where,'unsupported CASText node '+n.kind);
      if(n.name==='comment')return '""';
      if(n.name==='escape'){
        // Literal text: the old value attribute or the block's own content.
        const value=n.params?.value;
        return literal(value?String(value.value):String(n.children[0]?.value??''));
      }
      if(n.name==='jsxgraph')return board(n,where);
      if(n.name==='latex'||n.name==='raw'){
        const text=n.children.map(c=>c.value).join(''),parsed=operand(text,where+'/'+n.name),value=parsed.text;
        parsed.read.forEach(key=>readOutput.add(key));
        mathOutput.push(exact(value));
        if(n.name==='raw')return scope(['ctm_text'],[ec('ctm_text:'+value,where+'/raw'),'string(ctm_text)']);
        const inMath=mathMode(source.slice(0,n.position.start.offset));
        return scope(['_ct2_tmp','_ct2_simp'],['_ct2_simp:simp','_ct2_tmp:'+quote(text),ec('_ct2_tmp:'+value,where+'/latex'),
          'simp:false','_ct2_tmp:ct2_latex(_ct2_tmp,'+quote(inMath?'':'i')+',_ct2_simp)','simp:_ct2_simp','_ct2_tmp']);
      }
      if(n.name==='if'){
        const tests=Array.isArray(n.params.test)?n.params.test:[n.params.test];
        const lengths=n.params[' branch lengths']||[n.children.length];
        let index=0;const branches=lengths.map(length=>{const nodes=n.children.slice(index,index+length);index+=length;return list(nodes);});
        let expression=branches.length>tests.length?branches.at(-1):'""';
        for(let at=tests.length-1;at>=0;at--){
          const parsed=operand(tests[at].value,where+'/if'),condition=parsed.text;parsed.read.forEach(key=>readOutput.add(key));mathOutput.push(exact(condition));
          expression='if ('+condition+') then '+branches[at]+' else '+expression;
        }
        return expression;
      }
      fail(where,'unsupported native CASText block '+n.name);
    }
    // A STACK JSXGraph block: the supported part of its parameters and code
    // is checked here; the board itself is built in the page's sandboxed frame.
    function board(n,where){
      const fail2=message=>fail(where,'JSXGraph block: '+message);
      if(where!=='question/questiontext')fail2('boards are supported in the question text only, not in feedback or the worked solution');
      const units='vmin|vmax|rem|em|ex|px|cm|mm|in|pt|pc|ch|vh|vw|%';
      const length=new RegExp('^(?:[0-9]+|[0-9]*\\.[0-9]+)(?:'+units+')$');
      const params={};
      for(const [key,value] of Object.entries(n.params||{}))params[key]=String(value.value);
      const allowed=['width','height','aspect-ratio'];
      const refs={};
      for(const [key,value] of Object.entries(params)){
        if(key.startsWith('input-ref-')){
          const input=key.slice('input-ref-'.length),spec=question.inputs.find(i=>i.name===input);
          if(!spec)fail2('input-ref-'+input+' names an input that this question does not have');
          if(!['algebraic','numerical','string'].includes(spec.type))fail2('input '+input+' is a '+spec.type+' input; only text inputs (algebraic, numerical, string) can be bound to a board');
          if(!/^[A-Za-z_$][A-Za-z0-9_$]{0,63}$/.test(value)||['stack_js','stack_jxg','JXG','divid','BOARDID','arguments','eval'].includes(value)||Object.values(refs).includes(value))
            fail2('input-ref-'+input+' must name a new JavaScript variable, not '+JSON.stringify(value));
          refs[input]=value;
        }else if(['version','overridecss','overridejs','style'].includes(key))
          fail2('the '+key+' parameter is outside the supported subset: boards use the one pinned JSXGraph of this build');
        else if(!allowed.includes(key))fail2('unknown parameter '+key+' (supported: '+allowed.join(', ')+', input-ref-<input>)');
      }
      for(const key of ['width','height'])if(key in params&&!length.test(params[key]))fail2(key+' needs a number and a CSS unit, for example 500px; found '+JSON.stringify(params[key]));
      if('aspect-ratio' in params){
        if(!/^[0-9]{1,4}(?:\.[0-9]{1,4})?(?:\s*\/\s*[0-9]{1,4}(?:\.[0-9]{1,4})?)?$/.test(params['aspect-ratio']))fail2('aspect-ratio must be a number or a fraction such as 4/3');
        if('width' in params&&'height' in params)fail2('width, height and aspect-ratio together over-define the size');
        if(!('width' in params||'height' in params))fail2('aspect-ratio needs a width or a height');
      }
      const code=[];
      let plain='';
      for(const child of n.children){
        if(child.kind==='CTPRaw'){code.push(literal(child.value));plain+=child.value;}
        else if(child.kind==='CTPBlock'&&child.name==='raw')code.push(visit(child));
        else if(child.kind==='CTPBlock'&&child.name==='latex')fail2('{@...@} inside board code is not supported; use {#...#} to insert a value');
        else fail2('only text and {#...#} values are supported inside the block, found '+(child.name?'[['+child.name+']]':child.kind));
      }
      // Comments and strings can mention these words; the check is deliberately plain.
      const stripped=plain.replace(/\/\*[\s\S]*?\*\//g,' ').replace(/(^|[^:])\/\/.*$/gm,'$1');
      if(/(^|[;{}\s])import\s*(?:[\w$*{'"(])/.test(stripped))fail2('ES module imports are not supported in board code');
      if(/(^|[^\w$.])(?:MathJax|useMathJax)\b/.test(stripped))fail2('TeX in board labels (MathJax) is not supported: the board frame loads no MathJax');
      const unsupported=[...new Set([...stripped.matchAll(/\bstack_js\s*\.\s*([A-Za-z_]\w*)/g)].map(m=>m[1]))].filter(name=>!['request_access_to_input','get_input_metadata','display_error'].includes(name));
      if(unsupported.length)fail2('stack_js.'+unsupported.join(', stack_js.')+' is not supported (supported: request_access_to_input, get_input_metadata, display_error)');
      const id='board'+(boards++);
      const meta={id,refs,width:params.width??null,height:params.height??null,aspect:params['aspect-ratio']??null};
      return '["jsxgraph",'+quote(JSON.stringify(meta))+',["%root"'+code.map(part=>','+part).join('')+']]';
    }
    return 'castext_simplify('+list(tree.children)+')';
  }
  const inputTeachers={};
  for(const input of question.inputs)inputTeachers[input.name]=operand(input.teacher,'input/'+input.name+'/teacher').text;
  for(const prt of question.prts){
    safeName(prt.name,'PRT',true);
    const fv=keyval(prt.feedbackvariables,'prt/'+prt.name+'/feedbackvariables');
    if(fv.names.some(n=>variables.names.includes(n)||inputs.includes(n)))fail('prt/'+prt.name,'feedback names collide with question variables or inputs');
    fv.names.forEach(n=>{feedbackNames.add(n);authorNames.add(n);});
    const snapshots={},feedbackMath=[],required=new Set(Object.keys(fv.references.read).filter(n=>inputs.includes(n))),parsedNodes={};
    for(const node of prt.nodes){
      const where='question/prt/'+prt.name+'/n/'+node.name;
      if(!data.answerTests[node.test]&&node.test!=='PythonChecker')fail(where,'unsupported native answer test '+node.test);
      const student=operand(node.student,where+'/student');
      const teacher=node.teacher?operand(node.teacher,where+'/teacher'):{text:'""',read:new Set()};
      // prt.class.php:641-648: STACK protects the names of two Maxima variables in the test options before parsing them.
      const optionText=node.options?node.options.split('assume_pos').join('assumepos').split('assume_real').join('assumereal'):'';
      // The options are part of the call only for a test that takes them (prt.class.php:615-624, controller.class.php:84-130):
      // always for a test that requires them, and when given for one that allows them. The call is ev(<options>,simp), so the
      // text is read as that call, with any further arguments the author wrote; every other test ignores its options.
      const traits=data.answerTests[node.test];
      const takesOptions=traits&&(traits.options===true||traits.options==='optional'&&optionText.trim()!=='');
      const options=takesOptions&&optionText.trim()!==''?operand('ev('+optionText+',simp)',where+'/options'):{text:'',read:new Set()};
      for(const part of [student,teacher,options])part.read.forEach(n=>{if(inputs.includes(n))required.add(n);});
      const value={student:student.text,teacher:teacher.text,options:options.text};
      // A branch penalty that is not a number is a CAS expression (prt.class.php:705-730, 803-830).
      for(const branch of ['true','false'])if(typeof node[branch].penalty==='string'){
        const penalty=operand(node[branch].penalty,where+'/'+branch+'penalty');
        penalty.read.forEach(n=>{if(inputs.includes(n))required.add(n);});
        value[branch+'Penalty']=penalty.text;
      }
      for(const branch of ['true','false'])value[branch+'Feedback']=node[branch].feedback?.trim()
        ?casttext(' '+node[branch].feedback,where+'/'+branch+'feedback',feedbackMath,required):null;
      parsedNodes[node.name]=value;
      snapshots[node.name]=map({student:exact(student.text),teacher:exact(teacher.text),
        options:node.test==='PythonChecker'?quote(node.options):options.text?exact(options.text):'""'});
    }
    prts[prt.name]={feedbackStatement:fv.statement,feedbackNames:fv.names,required:inputs.filter(n=>required.has(n)),nodes:parsedNodes,defaultPenalty:question.penalty};
    grading[prt.name]=scope([...fv.names,'simp'],['simp:'+bool(prt.autosimplify),fv.statement,'simp:false',map(snapshots)]);
    if(feedbackMath.length)math.push(scope([...fv.names,'simp'],['simp:'+bool(prt.autosimplify),fv.statement,'['+feedbackMath.join(',')+']']));
  }
  const texts={};for(const field of ['questiontext','generalfeedback','specificfeedback','questionnote'])texts[field]=casttext(question[field],'question/'+field);
  // An input's syntax hint is CASText (STACK evaluates it per variant): its value fills the box
  // (syntaxattribute 0) or is the placeholder (1). A matrix input's hint would fill its cells; not supported.
  for(const input of question.inputs)if(String(input.syntaxhint||'').trim()){
    if(input.type==='matrix')fail('input/'+input.name+'/syntaxhint','a syntax hint on a matrix input is not supported (STACK fills the cells with it)');
    texts['hint:'+input.name]=casttext(input.syntaxhint,'input/'+input.name+'/syntaxhint');
  }
  const testInputs='['+question.qtests.map(test=>map(Object.fromEntries(Object.entries(test.inputs).map(([key,value])=>{
    if(value.startsWith('CT:'))fail('question test','CASText input needs a separate capability');
    if(value.startsWith('RAW:'))return [key,quote(value.slice(4))];
    // STACK evaluates a computed test input with simp:false and prints it with its own
    // stack_dispvalue (questiontest.php:215-290, _CS2dv); a literal 17.50 therefore reaches the input as 17.5.
    let text;try{text=operand(value,'question test').text;}catch(error){return [key,quote(value)];}
    return [key,dispvalue(text)];
  })))).join(',')+']';
  const authoredInputs='['+(question.native_test_inputs||[]).map(row=>map(Object.fromEntries(Object.entries(row).map(([key,value])=>{
    if(Object.hasOwn(value,'raw'))return [key,quote(value.raw)];
    const source=operand(value.expression,'authored test').text;
    return [key,/^[+-]?(?:\d+\.\d*|\.\d+)(?:[eE][+-]?\d+)?$/.test(source.trim())?quote(source.trim()):exact(source)];
  })))).join(',')+']';
  return {schema:1,variables,prts,texts,statics,inputTeachers,answerTests:data.answerTests,feedbackNames:[...feedbackNames],math:'flatten(['+math.join(',')+'])',grading:map(grading),testInputs,
    authoredInputs,language:{schema:1,stackRevision:data.stackRevision,language:'en',messages:data.messages,latexReplacements:latexReplacements()}};
}
