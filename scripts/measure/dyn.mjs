import fs from 'node:fs';
import readline from 'node:readline';
import {QuestionCompiler} from '../../_extensions/ctm-stack/native/compile-question.mjs';
import {NodeMaximaSession} from '../../_extensions/ctm-stack/native/node-session.mjs';
import {DeadlineSessions} from './deadline.mjs';
const [,, input, output, shard, shards]=process.argv;
const out=fs.createWriteStream(output,{flags:'a'});
const root=process.env.CTM_STACK_NATIVE_PACKAGE;
if(!root)throw new Error('set CTM_STACK_NATIVE_PACKAGE to the native runtime package folder');
const deadline=Number(process.env.CTM_MEASURE_DEADLINE_MS||150000);
const sessions=new DeadlineSessions(()=>new NodeMaximaSession(root));
const lines=readline.createInterface({input:fs.createReadStream(input)});
let i=0,done=0;
for await(const line of lines){
  if(!line.trim())continue;
  if((i++)%Number(shards)!==Number(shard))continue;
  const row=JSON.parse(line);
  const res={key:row.key,group:row.group};
  const t0=Date.now();
  if(row.compile_error){res.error='compile: '+row.compile_error;out.write(JSON.stringify(res)+'\n');continue;}
  let c;
  try{
    c=await QuestionCompiler.open(row.request);
    try{
      // After the deadline the shared session is stopped and replaced (deadline.mjs), so that the next question does not meet the busy one.
      const rec=await sessions.run(session=>{c.session=session;return c.seed(1);},deadline);
      res.ok=true;res.unatt=rec.tests.teacher.unattempted;res.warn=rec.warnings;res.teacher=rec.tests.teacher.score;res.qtests=rec.tests.qtests.results.length;
      res.warnings=rec.tests.wrongProbes.filter(p=>p.warning).length;
      // What the question's own tests are evidence of (compile-question.mjs testEvidence): xml-mixed, xml-full-only or self-check-only.
      res.evidence=rec.tests.evidence?.kind;
      // A trivial answer that scores full marks and that no answer test called the teacher's: the question gives these marks as it is written (compile-question.mjs overmarkOrigin).
      if(rec.tests.overmark?.asAuthored?.length)res.overmarkAsAuthored=rec.tests.overmark.asAuthored.map(o=>({input:o.input,answer:o.answer,reason:o.reason}));
    }catch(e){
      res.ok=false;
      const m=String(e&&e.message||e);
      // A trivial answer (0 or 1) that scores full marks because an answer test returned true for it, and that no XML test expects: a distinct reason (a fault of the engine is
      // possible), with the evidence the question has. The answers are in `overmarked`; scripts/measure/oracle.py asks stock STACK about them.
      if(e&&e.code==='overmark-answertest'){res.reason='overmark-answertest';res.evidence=e.evidence;res.overmarked=e.overmarked;}
      res.error=m.slice(0,600);
      const j=m.indexOf('XML question tests failed: ');
      if(j>=0){
        try{
          const t=JSON.parse(m.slice(j+'XML question tests failed: '.length));
          res.failedTests=t.results.filter(r=>!r.passed).map(r=>({testcase:r.testcase,checks:r.checks.filter(x=>!x.passed).map(x=>({prt:x.prt,actual:{score:r.actual.prts?.[x.prt]?.score,penalty:r.actual.prts?.[x.prt]?.penalty,note:r.actual.prts?.[x.prt]?.note},status:r.actual.status,inputs:Object.fromEntries(Object.entries(r.actual.inputs||{}).map(([k,v])=>[k,v.valid===false?v.feedback:'valid']))}))}));
          res.nTests=t.results.length;
        }catch(x){res.error=m.slice(0,300);}
      }
    }
  }catch(e){res.ok=false;res.error='open: '+String(e&&e.message||e).slice(0,400);}
  finally{try{await c?.checker?.close();}catch(e){}}
  res.ms=Date.now()-t0;
  try{res.iso=await sessions.session.isolationStats();}catch(e){}
  out.write(JSON.stringify(res)+'\n');
  if(++done%30===0)await sessions.session.stop('periodic restart');
}
await sessions.session.stop();out.end();
process.exit(0);
