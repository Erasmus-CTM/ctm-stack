// SPDX-License-Identifier: AGPL-3.0-or-later
// A long-lived grader for tests/native/answertest_oracle.py: reads one JSON request per line on stdin
// ({request, seed, scenarios}, as php-parity-engine.mjs reads them) and writes one JSON result per line, all on one
// shared runtime-v4 session that is restarted every 20 requests and after a failure.
import readline from 'node:readline';
import {QuestionCompiler} from '../../_extensions/ctm-stack/native/compile-question.mjs';
import {NodeMaximaSession} from '../../_extensions/ctm-stack/native/node-session.mjs';
const root=process.env.CTM_STACK_NATIVE_PACKAGE;
if(!root)throw new Error('set CTM_STACK_NATIVE_PACKAGE to the native runtime package folder');
// One Maxima call is cut off after the session's default (30 s). A loaded CI runner needs longer for a few Equiv rows (the one with
// [assumepos] and x^2 = a^2-b took about a minute there); CTM_ANSWERTEST_CALL_TIMEOUT_S raises the limit for the run that sets it.
const callSeconds=Number(process.env.CTM_ANSWERTEST_CALL_TIMEOUT_S||0);
let shared=new NodeMaximaSession(root,callSeconds>0?{callTimeout:callSeconds*1000}:{}),served=0;
// The time of every Maxima call of a scenario is measured (the learner's page stops a single call after 30 s; native/learner-limits.json), and
// answertest_oracle.py reports the rows whose longest call is over that limit. The wrapper stays on the session when it is restarted.
let longest=0,total=0;
const evaluate=shared.evaluate.bind(shared);
shared.evaluate=async expression=>{
  const start=performance.now();
  try{return await evaluate(expression);}
  finally{const ms=performance.now()-start;total+=ms;longest=Math.max(longest,ms);}
};
for await(const line of readline.createInterface({input:process.stdin,crlfDelay:Infinity})){
  if(!line.trim())continue;
  const {request,seed,scenarios}=JSON.parse(line);
  let reply,c;
  try{
    c=await QuestionCompiler.open(request);
    c.session=shared;
    await shared.start();
    const plan=await c.engine.prepare(c.question,seed||1);
    const results=[],timings=[];
    for(const scenario of scenarios){
      longest=0;total=0;
      try{results.push(scenario.op==='tests'?await c.engine.tests(c.question,plan):await c.engine[scenario.op](c.question,plan,scenario.answers,scenario.options||{}));}
      catch(error){results.push({error:String(error.message||error)});}
      timings.push({longestCallMs:Math.round(longest),totalMs:Math.round(total)});
    }
    reply={results,timings};
  }catch(error){reply={error:String(error.message||error)};await shared.stop('failure').catch(()=>{});}
  finally{try{await c?.checker?.close();}catch(error){}}
  process.stdout.write(JSON.stringify(reply)+'\n');
  if(++served%20===0)await shared.stop('periodic restart').catch(()=>{});
}
await shared.stop().catch(()=>{});
process.exit(0);
