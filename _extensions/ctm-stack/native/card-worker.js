// SPDX-License-Identifier: AGPL-3.0-or-later
// One sealed question/variant per heap. Only typed card operations are exposed;
// raw Maxima/Lisp programs are never accepted from a card request.
'use strict';
importScripts('stack-pin.js','direct-runtime.js','browser-package.js','feedback.js','parsons-answer.js','question-engine.js','equiv-engine.js');
const send=self.postMessage.bind(self);
let configured=false,engine,session,question,variant,queue=Promise.resolve();
let active=0,sequence=0;
const checks=new Map();
// The STACK engine (ctm-checkers-stack.js) that the page passes: the blob: URL of the bytes that the page has downloaded and checked (no second
// download), or the URL it ran from. When this worker cannot load a blob: URL, the file's own URL (checkerFileURL), with one more download.
// Every URL must have the page's origin (a blob: URL that the page made has it).
async function importChecker(message){
  const urls=[message.checkerURL,message.checkerFileURL].filter(Boolean).map(url=>new URL(url,self.location.href));
  if(!urls.length||urls.some(url=>url.origin!==self.location.origin))throw new Error('Native admission must use the installed same-origin checker payload');
  for(let i=0;;i++){
    // Avoid a synchronous import of a revoked blob. Firefox may never return
    // from that import. Reading a live object URL makes no network request.
    if(urls[i].protocol==='blob:' && i+1<urls.length){
      try{if(!(await fetch(urls[i].href)).ok)continue;}
      catch{continue;}
    }
    try{importScripts(urls[i].href);return;}
    catch(error){if(i+1>=urls.length||!['NetworkError','SecurityError'].includes(error?.name))throw error;}
  }
}
function python(request){
  return new Promise((resolve,reject)=>{
    const call=++sequence;checks.set(call,{resolve,reject,id:active});
    send({id:active,type:'python-check',call,request});
  });
}
async function handle(message){
  active=message.id;
  try{
    let result;
    if(message.type==='init'){
      if(configured)throw new Error('Native card worker configuration is immutable');
      configured=true;
      await importChecker(message);
      if(!self.CTMCheckersStack?.admission||CTMCheckersStack.sha256!==message.question?.native?.checkerWheelSha256)throw new Error('Native plan and shared admission wheel differ');
      question=message.question;variant=message.variant;
      if(question.native.packageHash!==message.packageHash)throw new Error('Native plan and runtime package differ');
      engine=new CTMMaximaQuestions.Engine(expression=>session.evaluate(expression),CTMCheckersStack.admission,python);
      engine.check(question,variant);
      session=await CTMMaximaPackage.open(message);
      self.onmessage=receive;
      result={packageHash:session.packageHash||message.packageHash,maximaVersion:session.maximaVersion};
    }else{
      if(!engine||!session||!['validate','grade','tests'].includes(message.type))throw new Error('Unknown or uninitialized native card operation');
      const answers=message.answers;
      if(message.type!=='tests'&&(!answers||typeof answers!=='object'||Array.isArray(answers)||Object.values(answers).some(v=>typeof v!=='string')))throw new Error('Expected a named text-only answer mapping');
      const verified=message.verified;
      if(verified!==undefined&&(!Array.isArray(verified)||verified.length>64||verified.some(v=>typeof v!=='string')))throw new Error('Expected a list of verified input names');
      result=message.type==='tests'?await engine.tests(question,variant):await engine[message.type](question,variant,answers,message.type==='grade'?{verified:verified||[]}:{});
    }
    send({id:message.id,ok:true,result,retire:session?.retired===true});
  }catch(error){
    const kind=error.kind==='author'||error.kind==='cas'?'author':'runtime';
    send({id:message.id,ok:false,error:{kind,code:error.code||'maxima-card',message:String(error.message||error)},poisoned:kind==='runtime',retire:session?.retired===true});
  }
}
function receive({data}){
  if(data?.type==='python-result'){
    const check=checks.get(data.call);
    if(!check||check.id!==data.id||data.id!==active)return;
    checks.delete(data.call);
    if(data.ok===true)check.resolve(data.result);
    else check.reject(Object.assign(new Error(data.error?.message||'Python checker failed'),data.error||{kind:'runtime'}));
  }else queue=queue.then(()=>handle(data));
}
self.onmessage=receive;
