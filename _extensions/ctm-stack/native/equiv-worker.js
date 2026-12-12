// SPDX-License-Identifier: AGPL-3.0-or-later
// The sealed worker of a page that has equivalence reasoning inputs but no STACK question (math-exercise's cells): one Maxima heap with STACK's own
// library, and three typed requests, init, validate and grade. A request carries the learner's lines, the author's model answer and the options of
// the input as data; no program text is accepted from the page. The learner's lines are read by the shared admission (the same-origin checker payload)
// and written into the program from the admitted trees only (equiv-engine.js).
'use strict';
importScripts('stack-pin.js','direct-runtime.js','browser-package.js','feedback.js','question-engine.js','equiv-engine.js');
const send=self.postMessage.bind(self);
let configured=false,runtime,session,queue=Promise.resolve();
const LIMIT=40000;
function text(value,name){
  if(typeof value!=='string'||value.length>LIMIT)throw new Error('Expected '+name+' as text of at most '+LIMIT+' characters');
  return value;
}
async function handle(message){
  try{
    let result;
    if(message.type==='init'){
      if(configured)throw new Error('Native equivalence worker configuration is immutable');
      configured=true;
      const checker=new URL(message.checkerURL,self.location.href),language=new URL(message.languageURL,self.location.href);
      if(checker.origin!==self.location.origin||language.origin!==self.location.origin)throw new Error('Native admission and messages must be same-origin payloads');
      importScripts(checker.href);
      if(!self.CTMCheckersStack?.admission||CTMCheckersStack.admission.stackCommit!==self.CTMStackRevision)throw new Error('Shared admission does not match native STACK');
      const response=await fetch(language);
      if(!response.ok)throw new Error('Native messages HTTP '+response.status);
      const messages=await response.json();
      if(!messages||messages.schema!==1||messages.stackRevision!==self.CTMStackRevision)throw new Error('Wrong native messages');
      session=await CTMMaximaPackage.open(message);
      // Opening the package let the runtime's own start-up code take over self.onmessage: the page's requests are received again here.
      self.onmessage=receive;
      runtime=CTMEquivEngine.create(expression=>session.evaluate(expression),CTMCheckersStack.admission,messages);
      result={packageHash:session.packageHash||message.packageHash,maximaVersion:session.maximaVersion};
    }else{
      if(!runtime||!['validate','grade'].includes(message.type))throw new Error('Unknown or uninitialized equivalence operation');
      const request=message.request;
      if(!request||typeof request!=='object'||Array.isArray(request))throw new Error('Expected a request object');
      result=await runtime[message.type]({answer:text(request.answer,'the answer'),teacher:text(request.teacher,'the model answer'),options:request.options});
    }
    send({id:message.id,ok:true,result,retire:session?.retired===true});
  }catch(error){
    const kind=error.kind==='author'||error.kind==='cas'?'author':'runtime';
    send({id:message.id,ok:false,error:{kind,code:error.code||'equiv-worker',message:String(error.message||error)},poisoned:kind==='runtime',retire:session?.retired===true});
  }
}
function receive({data}){queue=queue.then(()=>handle(data));}
self.onmessage=receive;
