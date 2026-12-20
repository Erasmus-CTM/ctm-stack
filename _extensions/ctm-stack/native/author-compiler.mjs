// SPDX-License-Identifier: AGPL-3.0-or-later AND GPL-3.0-or-later
// Derived from STACK (https://github.com/maths/moodle-qtype_stack, commit 33383047af39; copyright the University
// of Edinburgh, Aalto University and STACK's other contributors; STACK states GPL version 3 or later). See NOTICE.
// Scoped author/CASText frontend using pinned upstream JS grammar actions.
// Produces syntax IR for the Python PRT compiler and native programs for
// author expressions; it never evaluates author maths in JavaScript. The teacher code (question and feedback
// variables, every author expression) is compiled by teacher-code.mjs.
import {createHash} from 'node:crypto';
import castextParser from './castext-parser.cjs';
import {createTeacherCode,data,quote,withSemicolons as withSemicolonsOf,FUNCTION_OPTIONS as functionOptions} from './teacher-code.mjs';
export const FUNCTION_OPTIONS=functionOptions;
export const withSemicolons=withSemicolonsOf;
const bool=x=>x?'true':'false';
const map=pairs=>'["stack_map"'+Object.entries(pairs).map(([k,v])=>',['+quote(k)+','+v+']').join('')+']';
const scope=(locals,steps)=>'block(['+[...new Set(locals)].join(',')+'],'+steps.filter(Boolean).join(',')+')';
// With simp:false Maxima can leave a one-factor product, printed as e.g. "*"(1/4).
// Its value is its only factor. Use the display text just to skip the walk in the common case.
// Only rewrite multiplication nodes in the computed value, never a string or a learner's answer.
const algebraicDisplay='block([ctm_display:stack_dispvalue(ctm_tv)],if ssearch('+quote('"*"(')+',ctm_display)=false then ctm_display else '
  +'stack_dispvalue(scanmap(lambda([ctm_v],if not atom(ctm_v) and is(op(ctm_v)="*") and is(length(args(ctm_v))=1) '
  +'then first(args(ctm_v)) else ctm_v),ctm_tv,bottomup)))';
const dispvalue=(expression,algebraic)=>'block([simp:false,fpprintprec:12,ctm_tv],ctm_tv:'+expression
  +',if stringp(ctm_tv) then ctm_tv else '+(algebraic?algebraicDisplay:'stack_dispvalue(ctm_tv)')+')';
const exact=expression=>'block([ctm_print_value:'+expression+',fpprintprec:0],string(ctm_print_value))';
// A value that the build only previews (the review snapshot of what a node's arguments evaluate to, with the inputs unassigned): an
// argument that cannot be evaluated there (first(ans1) with ans1 still a symbol) is shown as its own text instead of ending the
// question. A node whose test simplifies is evaluated with simp:true, the way the response tree evaluates it (an integral of an
// unsimplified expression does not return in Maxima).
const preview=(value,text,simplified=false)=>'block([ctm_r],ctm_r:errcatch('+(simplified?'block([simp:true],'+exact(value)+')':exact(value))+'),'
  +'if ctm_r=[] then '+quote(text)+' else first(ctm_r))';
const ec=(expression,where)=>'_EC(errcatch('+expression+'),'+quote(where)+')';
function feedbackStyle(prt){
  const style=prt.feedbackstyle===undefined||prt.feedbackstyle===null||prt.feedbackstyle===''?1:Number(prt.feedbackstyle);
  if(![0,1,2,3].includes(style))fail('prt/'+prt.name,'unsupported feedback style '+prt.feedbackstyle);
  return style;
}
function fail(where,message){throw new Error(where+': '+message);}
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
// TeX commands that write into the page (links, ids, classes, styles, attributes), load code (\require, refused whole), or define something that MathJax keeps
// for every later formula of the page (a macro, an environment, a delimiter, a colour, a tag form, an option); the page neutralises them in every text that it
// typesets (ctm-stack.js, neutraliseTeX, the same list, which scripts/mathjax-defining-macros.mjs finds in the packages of MathJax 3 and 4), and a question
// that writes one in its own text is refused here.
// BEGIN generated-macros (scripts/mathjax-defining-macros.mjs, MathJax 3.2.2, 4.1.3; do not edit by hand)
// writing: href url cssId class style unicode data mmlToken csname bbox html[A-Za-z]* require
// defining: DeclareMathOperator DeclarePairedDelimiter DeclarePairedDelimiterX DeclarePairedDelimiterXPP DeclarePairedDelimiters DeclarePairedDelimitersX DeclarePairedDelimitersXPP Newextarrow Require begingroup begingroupSandbox colorlet def definecolor definecolorset edef endgroup futurelet gdef global let mathtoolsset newcolumntype newcommand newenvironment newgathered newtagform providecommand renewcommand renewenvironment renewgathered renewtagform require setOptions usetagform xdef
// environments: (none)
// mathjax: 3.2.2 4.1.3
const WRITING_TEX = "bbox|class|csname|cssId|data|href|html[A-Za-z]*|mmlToken|require|style|unicode|url";
const DEFINING_TEX = "DeclareMathOperator|DeclarePairedDelimiter|DeclarePairedDelimiterX|DeclarePairedDelimiterXPP|DeclarePairedDelimiters|DeclarePairedDelimitersX|DeclarePairedDelimitersXPP|Newextarrow|Require|begingroup|begingroupSandbox|colorlet|def|definecolor|definecolorset|edef|endgroup|futurelet|gdef|global|let|mathtoolsset|newcolumntype|newcommand|newenvironment|newgathered|newtagform|providecommand|renewcommand|renewenvironment|renewgathered|renewtagform|require|setOptions|usetagform|xdef";
const DEFINING_ENVIRONMENTS = "";
// END generated-macros
const UNSAFE_TEX=new RegExp('\\\\(?:(?:'+WRITING_TEX+'|'+DEFINING_TEX+')(?![A-Za-z])'+(DEFINING_ENVIRONMENTS?'|begin\\s*\\{\\s*(?:'+DEFINING_ENVIRONMENTS+')\\s*\\}':'')+')');
// The language codes that the [[lang]] blocks of a CASText write, in the order of their first use (lang/multilang.php languages_used for [[lang]] text:
// the codes of every block, lower case, `-` as `_`). A text that does not parse has none: casttext reports its error.
export function languagesUsed(text){
  const found=new Set();
  const walk=nodes=>{for(const n of nodes||[]){
    if(n?.kind==='CTPBlock'&&n.name==='lang'&&n.params?.code)for(const code of String(n.params.code.value).split(',')){const c=code.trim().toLowerCase().replace(/-/g,'_').trim();if(c)found.add(c);}
    if(Array.isArray(n?.children))walk(n.children);
  }};
  let tree;try{tree=castextParser.parse(String(text??''));}catch(error){return [];}
  walk(tree?.children||[]);
  return [...found];
}
// stack_multilang::pick_lang: the learner's language if the text uses it (or its first two letters, for a locale such as nb_NO), otherwise `other`,
// otherwise the first language used. The learner's language is the language of the page. Moodle writes Norwegian Bokmal `no`: a page in `nb` or `nn` also
// takes the blocks of `no`, and a page in `no` takes those of `nb`, before `other` (a block that names its own variety, `nn` on an `nn` page, wins first).
export function pickLanguage(languages,current){
  const learner=String(current||'en').trim().toLowerCase().replace(/-/g,'_');
  if(languages.includes(learner))return learner;
  // a tag that is not in the list loses its last subtag until one is (zh_hant_tw, zh_hant, zh)
  const parts=learner.split('_');
  for(let length=parts.length-1;length>=1;length--)if(languages.includes(parts.slice(0,length).join('_')))return parts.slice(0,length).join('_');
  const primary=parts[0];
  const norwegian=primary==='no'?['nb']:['nb','nn'].includes(primary)?['no']:[];
  const alias=norwegian.find(code=>languages.includes(code));
  if(alias)return alias;
  if(languages.includes('other'))return 'other';
  return languages[0];
}
export function compileIR(question,{includes={},language='en'}={}){
  const teacher=createTeacherCode({texCheck:text=>UNSAFE_TEX.exec(text)?.[0]??null,includes});
  const {keyval,operand,castextOperand,safeName}=teacher;
  const inputs=question.inputs.map(i=>safeName(i.name,'input'));
  inputs.forEach(n=>teacher.state.inputs.add(n));
  // The names the question binds decide whether e and i are the constants %e and %i in this question.
  teacher.prescan([question.variables,...question.prts.map(p=>p.feedbackvariables)]);
  // The question's option complexno decides it too: the engine's session runs make_complexJ(option), under which `i` is %i, and under `j`, `symi` and `symj` i is a plain
  // variable, in the author's code as in a learner's answer (question-engine.js: learnerSource). Under `j` the name j is %i in the session.
  if(['j','symi','symj'].includes(question.options?.complexno))teacher.state.noMap.add('i');
  const variables=keyval(question.variables,'question/variables',true,'question');
  // The statements that must run before the program is read (ordergreat, orderless, stack_reset_vars), qv first.
  const preamble=[...variables.preamble];
  // The language of the question (%_STACK_LANG): STACK collects the languages of the question text and picks one for the learner's language.
  const usedLanguages=languagesUsed(question.questiontext),selectedLanguage=usedLanguages.length?pickLanguage(usedLanguages,language):'en';
  const statics={},math=[],feedbackNames=new Set(),grading={},prts={};
  let staticIndex=0,boards=0;
  const parsonsBlocks=new Set();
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
    // The page typesets the text that the nodes write one after the other: a command can be written across nodes (`\hr[[escape]]ef{...}[[/escape]]`, with a comment or a todo
    // block between its letters, or with a [[define]] block, which writes nothing), and a block that is shown only sometimes (each branch of [[if]], [[elif]] and [[else]], an [[if]]
    // without [[else]], a [[lang]] block, a [[foreach]] that runs no or several times) decides what the text before it and the text after it are joined with. So the writing and defining
    // commands are looked for in every way that the static text can be joined: the walk keeps the set of the texts that can have been written so far (of each, only the last backslash and the letters after it, when they end the text, and nothing
    // otherwise: a command is found by what is written before the point of the join). A block that writes a value when the question runs (an expression, an input, a board)
    // stops the run: what a value writes is the page's to refuse (ctm-stack.js, CTMStackMathGuard), as tests/native_card_php_parity.py checks.
    const unsafeAcross=nodes=>{
      const TAIL=128,LIMIT=2048;
      let found=null,overflow=false;
      // What of the text so far can still be part of a command that the text after it finishes: a backslash and the letters after it, at the end of the text, or nothing. That is all that
      // UNSAFE_TEX can still extend while DEFINING_ENVIRONMENTS is empty (every command is a backslash and letters; a `\begin{environment}` is the only pattern that is not, and it
      // would need more: author-compiler.test.mjs fails when an environment is added, to bring this back). Texts that differ before it are one state.
      const rest=joined=>/\\[A-Za-z]*$/.exec(joined.slice(-TAIL))?.[0]??'';
      const join=(runs,text)=>{
        const out=new Set();
        for(const run of runs) {
          const joined=(run+text).replace(/\s+/g,' ');
          const hit=UNSAFE_TEX.exec(joined);
          if(hit&&!found)found=hit[0];
          out.add(rest(joined));
        }
        return out;
      };
      const union=sets=>{const out=new Set();for(const set of sets)for(const run of set)out.add(run);if(out.size>LIMIT)overflow=true;return out;};
      const fresh=()=>new Set(['']);
      const walk=(list,runs)=>{
        for(const n of list||[]) {
          if(found||overflow)return runs;
          if(n.kind==='CTPRaw'){runs=join(runs,n.value);continue;}
          if(n.kind!=='CTPBlock'){runs=fresh();continue;}
          if(['comment','todo','define'].includes(n.name))continue;
          if(n.name==='escape'){runs=join(runs,n.params?.value?String(n.params.value.value):String(n.children?.[0]?.value??''));continue;}
          if(['latex','raw','jsxgraph','parsons'].includes(n.name)){runs=fresh();continue;}
          if(n.name==='hint'&&n.params?.title)runs=join(runs,String(n.params.title.value)+'\u0000');
          if(n.name==='if') {
            // the children of the branches are in one list; ` branch lengths` says how many belong to each (a branch for each test, and the [[else]] when there is one)
            const lengths=Array.isArray(n.params?.[' branch lengths'])?n.params[' branch lengths']:[(n.children||[]).length];
            const tests=Array.isArray(n.params?.test)?n.params.test.length:1;
            const branches=[];let at=0;
            for(const length of lengths){branches.push((n.children||[]).slice(at,at+length));at+=length;}
            const results=branches.map(branch=>walk(branch,runs));
            if(lengths.length<=tests)results.push(runs);
            runs=union(results);continue;
          }
          if(n.name==='lang'){runs=union([runs,walk(n.children,runs)]);continue;}
          if(n.name==='foreach') {
            const results=[runs];let current=runs;
            for(let round=0;round<3;round++){current=walk(n.children,current);results.push(current);}
            runs=union(results);continue;
          }
          runs=walk(n.children,runs);
        }
        return runs;
      };
      walk(nodes,fresh());
      if(overflow&&!found)fail(where,'the text can be joined in too many ways for the check of the TeX commands across blocks: split it into shorter texts');
      return found;
    };
    const spanning=unsafeAcross(tree?.children||[]);
    if(spanning)fail(where,'the text writes the TeX command '+spanning+', which MathJax would turn into a link, an id, a class, a style, a loaded extension or a macro of the page');
    let count=0;
    // The names that [[define]] blocks of this text give a value: local to the evaluation of the text (the value they had is back when it ends).
    const defined=new Set();
    function list(nodes){return '["%root"'+nodes.map(n=>','+visit(n)).join('')+']';}
    function visit(n){
      if(++count>3000)fail(where,'CASText exceeds its node bound');
      if(n.kind==='CTPRaw'){
        // A [[define that is not a block of this syntax would be shown as text and define nothing.
        if(/\[\[\s*\/?\s*define\b/.test(n.value))fail(where,'a [[define block that does not parse: write it as [[define name="expression"/]]');
        const unsafe=UNSAFE_TEX.exec(n.value);
        if(unsafe)fail(where,'the text writes the TeX command '+unsafe[0]+', which MathJax would turn into a link, an id, a class, a style, a loaded extension or a macro of the page');
        return literal(n.value);
      }
      if(n.kind==='CTPIOBlock'&&n.channel==='facts'){
        // [[facts:name]] is a fixed text: stack_fact_sheets::display replaces it in the displayed text by renderer.php fact_sheet(),
        // a div with the sheet's title and text. A name that STACK has no sheet for is its validation error.
        const sheet=Object.hasOwn(data.factSheets,n.variable)?data.factSheets[n.variable]:null;
        if(!sheet)fail(where,'unknown fact sheet '+n.variable);
        return literal('<div class="factsheet"><h5>'+sheet.name+'</h5>'+sheet.fact+'</div>');
      }
      if(n.kind==='CTPIOBlock'){
        if(!['input','validation','feedback'].includes(n.channel))fail(where,'unsupported IO channel '+n.channel);
        if(n.channel==='feedback'?!question.prts.some(p=>p.name===n.variable)&&!(n.variable==='checker'&&question.checker):!inputs.includes(n.variable))fail(where,'unknown IO target '+n.variable);
        return '["ioblock",'+quote(n.channel)+','+quote(n.variable)+']';
      }
      if(n.kind!=='CTPBlock')fail(where,'unsupported CASText node '+n.kind);
      if(n.name==='comment')return '""';
      if(n.name==='escape'){
        // Literal text: the old value attribute or the block's own content.
        const value=n.params?.value,text=value?String(value.value):String(n.children[0]?.value??'');
        // The same refusal as for the text outside the block: the page typesets this text too.
        const unsafe=UNSAFE_TEX.exec(text);
        if(unsafe)fail(where,'the text writes the TeX command '+unsafe[0]+', which MathJax would turn into a link, an id, a class, a style, a loaded extension or a macro of the page');
        return literal(text);
      }
      if(n.name==='jsxgraph')return board(n,where);
      if(n.name==='parsons')return parsonsBlock(n,where);
      // [[define key="expression"/]] gives the name `key` the value of the expression where the block stands. The block itself is empty, and the
      // names are locals of one evaluation of the text: later blocks of the text read them, and the value they had is back when it ends.
      if(n.name==='define'){
        if(n.children?.length)fail(where,'[[define]] has no content: write it as [[define name="expression"/]]');
        const steps=[];
        for(const [key,param] of Object.entries(n.params||{})){
          safeName(key,where+'/define');
          if(inputs.includes(key))fail(where,'[[define]] writes the name of the input '+key);
          const parsed=operand(String(param.value),where+'/define/'+key);
          parsed.read.forEach(name=>readOutput.add(name));
          defined.add(key);
          steps.push(ec(key+':'+parsed.text,where+'/define'));
        }
        return '('+[...steps,'""'].join(',')+')';
      }
      // castext2/blocks/todo.block.php: a comment that the page does not show.
      if(n.name==='todo')return literal('<!--- stack_todo --->');
      // castext2/blocks/lang.block.php: the body is shown when is_lang(code) holds for one of the codes (stackmaxima.mac:3566,
      // %_STACK_LANG = code). The language is chosen once for the question (pickLanguage, of the languages that the question text uses and the
      // language of the page); a question text that uses none renders as `en`.
      if(n.name==='lang'){
        const code=n.params?.code;
        if(!code)fail(where,'The "lang"-block needs a code atribute with a singular code or a comma separated list of alternatives.');
        const wanted=String(code.value).split(',').map(c=>c.trim().toLowerCase().replace(/-/g,'_'));
        return wanted.includes(selectedLanguage)?list(n.children):'""';
      }
      // castext2/blocks/hint.block.php: a details element that the learner opens.
      if(n.name==='hint'){
        const title=n.params?.title;
        if(!title)fail(where,'Hint block requires a title parameter.');
        return '["%root",'+[literal('<details class="stack-hint"><summary class="btn btn-secondary" >'+String(title.value)+'</summary><div class="stack-hint-content">'),
          ...n.children.map(visit),literal('</div></details>')].join(',')+']';
      }
      if(n.name==='latex'||n.name==='raw'){
        const text=n.children.map(c=>c.value).join(''),parsed=castextOperand(text,where+'/'+n.name),value=parsed.text;
        parsed.read.forEach(key=>readOutput.add(key));
        // Names that the expression writes are local to its block (`simp` starts as the simp of the caller).
        const locals=parsed.written.map(name=>name+':'+name);
        const withLocals=expression=>locals.length?'block(['+locals.join(',')+'],'+expression+')':expression;
        const simp=parsed.simp;
        mathOutput.push(withLocals(mathOutput===math?exact(value):preview(value,text)));
        if(n.name==='raw'){
          // raw.block.php:41-100: the simplification that the expression forces is set while it is evaluated.
          const forced=simp.last===null?[]:['simp:'+bool(simp.last)];
          if(!forced.length&&!locals.length)return scope(['ctm_text'],[ec('ctm_text:'+value,where+'/raw'),'string(ctm_text)']);
          return scope(['ctm_text','_ct2_simp',...locals],['_ct2_simp:simp',...forced,ec('ctm_text:'+value,where+'/raw'),'ctm_text:string(ctm_text)','simp:_ct2_simp','ctm_text']);
        }
        const inMath=mathMode(source.slice(0,n.position.start.offset));
        // latex.block.php:35-104: a forced simp is set before the evaluation; a write of simp outside ev is read back after it.
        const forced=simp.last===null?[]:['simp:'+bool(simp.last)];
        const out=simp.outOfEv?['_ct2_simp:simp']:[];
        const simpArgument=simp.outOfEv||simp.last===null?'_ct2_simp':bool(simp.last);
        return scope(['_ct2_tmp','_ct2_simp',...locals],['_ct2_simp:simp','_ct2_tmp:'+quote(text),...forced,ec('_ct2_tmp:'+value,where+'/latex'),...out,
          'simp:false','_ct2_tmp:ct2_latex(_ct2_tmp,'+quote(inMath?'':'i')+','+simpArgument+')','simp:_ct2_simp','_ct2_tmp']);
      }
      if(n.name==='if'){
        const tests=Array.isArray(n.params.test)?n.params.test:[n.params.test];
        const lengths=n.params[' branch lengths']||[n.children.length];
        let index=0;const branches=lengths.map(length=>{const nodes=n.children.slice(index,index+length);index+=length;return list(nodes);});
        let expression=branches.length>tests.length?branches.at(-1):'""';
        for(let at=tests.length-1;at>=0;at--){
          const parsed=operand(tests[at].value,where+'/if'),condition=parsed.text;parsed.read.forEach(key=>readOutput.add(key));mathOutput.push(mathOutput===math?exact(condition):preview(condition,tests[at].value));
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
      // The question text, the general feedback, the specific feedback and a node's feedback show text to the learner; a
      // board needs a page to live in, so a note or an input's syntax hint (text that is used as a string) refuses it.
      if(!/^question\/(?:questiontext|generalfeedback|specificfeedback|prt\/[^/]+\/n\/[^/]+\/(?:true|false)feedback)$/.test(where))
        fail2('boards are supported in the question text, the general feedback, the specific feedback and the feedback of a response tree node, not in the question note or an input hint');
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

    // A STACK Parsons block (castext2/blocks/parsons.block.php): the drag-and-drop input of an input of the type parsons. The block
    // header is checked here (the rules of the block's validate()); the content (the steps) is Maxima's value of the author's own
    // text and is read when the question is seeded (question-engine.js). The shared widget of CTM Assessment makes the input.
    function parsonsBlock(n,where){
      const fail2=message=>fail(where,'Parsons block: '+message);
      if(where!=='question/questiontext')fail2('the block is supported in the question text only, not in feedback, a note or a hint');
      const units='vmin|vmax|rem|em|ex|px|cm|mm|in|pt|pc|ch|vh|vw|%';
      const length=new RegExp('^(?:[0-9]+|[0-9]*\\.[0-9]+)(?:'+units+')$');
      const params={};
      for(const [key,value] of Object.entries(n.params||{}))params[key]=String(value.value);
      const allowed=['input','width','height','aspect-ratio','clone','columns','rows','transpose','item-height','item-width','log'];
      for(const key of Object.keys(params)){
        if(['version','overridecss','overridejs','style'].includes(key))
          fail2('the '+key+' parameter is outside the supported subset: the block uses the one drag-and-drop widget of this build');
        if(!allowed.includes(key))fail2('unknown parameter '+key+' (supported: '+allowed.join(', ')+')');
      }
      if(!('input' in params))fail2('the input parameter is required: a block without an input records no answer');
      const spec=question.inputs.find(i=>i.name===params.input);
      if(!spec)fail2('input="'+params.input+'" names an input that this question does not have');
      if(spec.type!=='parsons')fail2('input '+params.input+' is a '+spec.type+' input; the block needs an input of the type parsons');
      if(parsonsBlocks.has(params.input))fail2('input '+params.input+' has more than one [[parsons]] block');
      parsonsBlocks.add(params.input);
      const whole=(key,max)=>{
        if(!(key in params))return null;
        if(!/^[0-9]{1,6}$/.test(params[key])||Number(params[key])<1)fail2('the value of '+key+' should be a positive integer');
        if(Number(params[key])>max)fail2(key+' may be at most '+max+' in this build');
        return Number(params[key]);
      };
      const columns=whole('columns',12),rows=whole('rows',30);
      if(rows!==null&&columns===null)fail2('when defining rows one must also define columns');
      if(columns!==null&&rows!==null&&columns*rows>240)fail2('the grid has too many cells (at most 240)');
      const flag=key=>{
        if(!(key in params))return false;
        if(!['true','false'].includes(params[key]))fail2(key+' must be one of "true" or "false"');
        return params[key]==='true';
      };
      const transpose=flag('transpose'),clone=flag('clone'),log=flag('log');
      const pixels=key=>{
        const value=whole(key,2000);
        if(value!==null&&value<20)fail2(key+' must be at least 20');
        return value;
      };
      const itemHeight=pixels('item-height'),itemWidth=pixels('item-width');
      for(const key of ['width','height'])if(key in params&&!length.test(params[key]))fail2(key+' needs a number and a CSS unit, for example 500px; found '+JSON.stringify(params[key]));
      if('aspect-ratio' in params){
        if(!/^[0-9]{1,4}(?:\.[0-9]{1,4})?(?:\s*\/\s*[0-9]{1,4}(?:\.[0-9]{1,4})?)?$/.test(params['aspect-ratio']))fail2('aspect-ratio must be a number or a fraction such as 4/3');
        if('width' in params&&'height' in params)fail2('when defining aspect-ratio one should only define width or height, not both');
        if(!('width' in params||'height' in params))fail2('when defining aspect-ratio one must define either the width or the height');
      }
      const code=[];
      for(const child of n.children){
        if(child.kind==='CTPRaw')code.push(literal(child.value));
        else if(child.kind==='CTPBlock'&&child.name==='raw')code.push(visit(child));
        else fail2('only text and {#...#} values are supported inside the block, found '+(child.name?'[['+child.name+']]':child.kind));
      }
      const meta={input:params.input,columns,rows,transpose,clone,log,itemHeight,itemWidth,width:params.width??null,height:params.height??null,aspect:params['aspect-ratio']??null};
      return '["parsons",'+quote(JSON.stringify(meta))+',["%root"'+code.map(part=>','+part).join('')+']]';
    }
    const body='castext_simplify('+list(tree.children)+')';
    return defined.size?scope([...defined].map(name=>name+':'+name),[body]):body;
  }
  // The message for a model answer of a Parsons input that is none of the three forms.
  const PARSONS_MODEL_ANSWER='The model answer of the Parsons input is malformed. It must be a list: [ta, steps] for a proof (ta is the correct ordering and steps are all the available steps), '
    +'[ta, steps, n] for a grouping (n columns), or [ta, steps, n, m] for matching and for a grid (n columns and m rows).';
  const inputTeachers={};
  for(const input of question.inputs){
    const teacher=operand(input.teacher,'input/'+input.name+'/teacher').text;
    // The model answer of a Parsons input is a list: [ta, steps] (an ordering), [ta, steps, columns] (a grouping) or [ta, steps, columns, rows]
    // (a grid). Its answer is what STACK's own parsons_answer, group_answer or match_answer make of it, chosen as STACK chooses: an answer whose
    // text starts with `[proof` is an ordering; any other one is a grouping with three elements and a grid with four, and anything else is
    // an incorrect model answer.
    inputTeachers[input.name]=input.type!=='parsons'?teacher:'block([ctm_ta,ctm_s],ctm_ta:'+teacher+',if not listp(ctm_ta) then error("'+PARSONS_MODEL_ANSWER+'")'
      +' else (ctm_s:string(ctm_ta), if slength(ctm_s)>=7 and substring(ctm_s,2,7)="proof" then apply(parsons_answer,ctm_ta)'
      +' elseif length(ctm_ta)=3 then apply(group_answer,[ctm_ta[1],ctm_ta[2]])'
      +' elseif length(ctm_ta)=4 then apply(match_answer,[ctm_ta[1],ctm_ta[2],ctm_ta[3]])'
      +' else error("'+PARSONS_MODEL_ANSWER+'")))';
  }
  for(const prt of question.prts){
    safeName(prt.name,'PRT',true);
    const fv=keyval(prt.feedbackvariables,'prt/'+prt.name+'/feedbackvariables',false,'feedback');
    // A feedback variable of the name of a question variable or an input is a copy that starts with that value; writing it
    // does not reach the question variable (the response tree is a function of them).
    // (simp is local to every response tree whatever the question variables wrote.)
    const inherited=fv.names.filter(n=>n!=='simp'&&(variables.names.includes(n)||inputs.includes(n)));
    const feedbackLocals=fv.names.filter(n=>n!=='simp').map(n=>inherited.includes(n)?n+':'+n:n);
    for(const statement of fv.preamble)if(!preamble.includes(statement))preamble.push(statement);
    fv.names.forEach(n=>feedbackNames.add(n));
    const snapshots={},feedbackMath=[],required=new Set(Object.keys(fv.references.read).filter(n=>inputs.includes(n))),parsedNodes={};
    for(const node of prt.nodes){
      const where='question/prt/'+prt.name+'/n/'+node.name;
      if(!data.answerTests[node.test]&&node.test!=='PythonChecker')fail(where,'unsupported native answer test '+node.test);
      const student=operand(node.student,where+'/student',false,true);
      const teacher=node.teacher?operand(node.teacher,where+'/teacher',false,true):{text:'""',read:new Set()};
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
      const simplified=!!traits?.simplify;
      snapshots[node.name]=map({student:preview(student.text,node.student,simplified),teacher:preview(teacher.text,node.teacher||'',simplified),
        options:node.test==='PythonChecker'?quote(node.options):options.text?preview(options.text,optionText,simplified):'""'});
    }
    prts[prt.name]={feedbackStatement:fv.tolerant,feedbackSteps:fv.tolerantSteps,feedbackNames:fv.names,feedbackFunctions:fv.functions,feedbackInherited:inherited,feedbackStyle:feedbackStyle(prt),required:inputs.filter(n=>required.has(n)),nodes:parsedNodes,defaultPenalty:question.penalty};
    // The review snapshot runs with the inputs unassigned; a feedback variable that needs an input's value fails there and stays unassigned.
    // The functions that the feedback variables define are local to these blocks (one local(...) per block), as they are in the response tree.
    const feedbackFunctions=fv.functions.length?['local('+fv.functions.join(',')+')']:[];
    grading[prt.name]=scope([...feedbackLocals,'simp','%ERR:["stack_map"]'],[...feedbackFunctions,'simp:'+bool(prt.autosimplify),fv.tolerant,'simp:false',map(snapshots)]);
    if(feedbackMath.length)math.push(scope([...feedbackLocals,'simp','%ERR:["stack_map"]'],[...feedbackFunctions,'simp:'+bool(prt.autosimplify),fv.tolerant,'['+feedbackMath.join(',')+']']));
  }
  // Ordering is applied when a symbol is read: one ordering statement per program, as Maxima allows.
  if(preamble.filter(p=>/^(ordergreat|orderless)\(/.test(p)).length>1)fail('question','more than one ordering statement (ordergreat or orderless)');
  variables.preamble=preamble;
  const texts={};for(const field of ['questiontext','generalfeedback','specificfeedback','questionnote'])texts[field]=casttext(question[field],'question/'+field);
  // An input's syntax hint is CASText (STACK evaluates it per variant): its value fills the box
  // (syntaxattribute 0) or is the placeholder (1). A matrix input's hint would fill its cells; not supported.
  for(const input of question.inputs)if(String(input.syntaxhint||'').trim()){
    if(input.type==='matrix')fail('input/'+input.name+'/syntaxhint','a syntax hint on a matrix input is not supported (STACK fills the cells with it)');
    texts['hint:'+input.name]=casttext(input.syntaxhint,'input/'+input.name+'/syntaxhint');
  }
  const testInputs='['+question.qtests.map(test=>{
    let permuted=false;
    const row=map(Object.fromEntries(Object.entries(test.inputs).map(([key,value])=>{
      if(value.startsWith('CT:'))fail('question test','CASText input needs a separate capability');
      if(value.startsWith('RAW:'))return [key,quote(value.slice(4))];
      // STACK evaluates a computed test input with simp:false and prints it with its own
      // stack_dispvalue (questiontest.php:215-290, _CS2dv); a literal 17.50 therefore reaches the input as 17.5.
      let parsed;
      try{parsed=operand(value,'question test',false,true,variables.names);}catch(error){return [key,quote(value)];}
      if(parsed.calls.has('random_permutation'))permuted=true;
      return [key,dispvalue(parsed.text,question.inputs.some(input=>input.name===key&&input.type==='algebraic'))];
    })));
    // questiontest.php::compute_response starts a seeded session for each case. Keep the draws
    // made by the question variables, then restore that state after all inputs in this case.
    return permuted?scope(['ctm_test_state:make_random_state(false)','ctm_test_result'],
      ['ctm_test_result:'+row,'set_random_state(ctm_test_state)','ctm_test_result']):row;
  }).join(',')+']';
  const authoredInputs='['+(question.native_test_inputs||[]).map(row=>map(Object.fromEntries(Object.entries(row).map(([key,value])=>{
    if(Object.hasOwn(value,'raw'))return [key,quote(value.raw)];
    const source=operand(value.expression,'authored test',false,true).text;
    return [key,/^[+-]?(?:\d+\.\d*|\.\d+)(?:[eE][+-]?\d+)?$/.test(source.trim())?quote(source.trim()):exact(source)];
  })))).join(',')+']';
  for(const input of question.inputs)if(input.type==='parsons'&&!parsonsBlocks.has(input.name))
    fail('question/questiontext','the input '+input.name+' is of the type parsons and the question text has no [[parsons input="'+input.name+'"]] block');
  return {schema:1,...(boards?{boards}:{}),...(parsonsBlocks.size?{parsonsInputs:[...parsonsBlocks]}:{}),variables,prts,texts,statics,inputTeachers,answerTests:data.answerTests,feedbackNames:[...feedbackNames],math:'flatten(['+math.join(',')+'])',grading:map(grading),testInputs,
    authoredInputs,language:{schema:1,stackRevision:data.stackRevision,language:'en',...(usedLanguages.length?{selected:selectedLanguage,used:usedLanguages}:{}),messages:data.messages,latexReplacements:latexReplacements()}};
}
