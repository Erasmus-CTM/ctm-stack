// SPDX-License-Identifier: AGPL-3.0-or-later
// Runs scenarios against the real native engine (Maxima runtime-v3) for tests/native/test_php_parity_engine.py.
// stdin: {request, seed, scenarios:[{op:'validate'|'grade'|'tests', answers, options}]}; stdout: JSON results.
// A scenario {op:'probe', expression} evaluates one Maxima expression in the session after the programs before it (state that outlives a program).
import {QuestionCompiler} from '../../_extensions/ctm-stack/native/compile-question.mjs';
let raw='';for await(const chunk of process.stdin)raw+=chunk;
const {request,seed,scenarios}=JSON.parse(raw);
const compiler=await QuestionCompiler.open(request);
try{
  await compiler.session.start();
  const question=compiler.question,plan=await compiler.engine.prepare(question,seed||1);
  const results=[];
  for(const scenario of scenarios){
    try{
      results.push(scenario.op==='probe'?await compiler.session.evaluate(scenario.expression):scenario.op==='seed'?await compiler.seed(seed||1):scenario.op==='tests'?await compiler.engine.tests(question,plan)
        :await compiler.engine[scenario.op](question,plan,scenario.answers,scenario.options||{}));
    }catch(error){results.push({error:String(error.message||error)});}
  }
  process.stdout.write(JSON.stringify({plan:{question_html:plan.question_html,generalfeedback_html:plan.generalfeedback_html,warnings:plan.warnings},results})+'\n');
}finally{await compiler.close();}
process.exit(0);
