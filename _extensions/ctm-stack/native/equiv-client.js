// SPDX-License-Identifier: AGPL-3.0-or-later
// The page side of the equivalence worker: one worker at a time, started when the first request is made (a page that never checks an argument downloads
// nothing of the runtime), released after IDLE_MS without a request, and replaced after a failure. A failed request is never replayed. Used by
// math-exercise's equivalence reasoning cells; the runtime is the package that this extension serves (nothing is fetched from another origin).
(function(root){
  'use strict';
  // The folder that serves this script: the worker is beside it.
  const HOME=root.document&&root.document.currentScript&&root.document.currentScript.src?new URL('./',root.document.currentScript.src).href:null;
  const clients=new Map();
  // A check of the lines (validate) is short work on a line that a learner can read; a line that takes longer is too large. The grade has more room.
  const IDLE_MS=120000,INIT_MS=180000,CALL_MS={validate:30000,grade:60000};
  const fault=(message,code='equiv-runtime')=>Object.assign(new Error(message),{kind:'runtime',code});
  // The STACK engine for the worker (CTMCheckersStack of ctm-libs): its blob: URL, the bytes that the page has downloaded once and checked, so
  // that the worker loads it without a download, also from a server that forbids caching; else the URL it ran from (an older ctm-libs, or a
  // page that could not run it from a blob: URL). `file` is the file's own URL, which the worker loads only when it cannot load the blob: URL.
  function checkerURLs(checker){
    const url=checker?.blobURL||checker?.scriptURL;
    return {url,file:checker?.fileURL&&checker.fileURL!==url?checker.fileURL:undefined};
  }
  function open(config){
    let child=null,ready=null,sequence=0,epoch=0,retired=0,idle=0;
    const pending=new Map();
    const base=config.base||HOME;
    function retire(reason){
      retired++;epoch++;clearTimeout(idle);const old=child;child=null;ready=null;
      for(const item of pending.values()){clearTimeout(item.timer);item.reject(reason instanceof Error?reason:fault(String(reason)));}
      pending.clear();if(old)old.terminate();
    }
    function touch(){clearTimeout(idle);idle=setTimeout(()=>{if(pending.size)touch();else if(child)retire('Idle equivalence runtime released');},IDLE_MS);}
    function rpc(message,timeout,files){
      return new Promise((resolve,reject)=>{
        const id=++sequence,timer=setTimeout(()=>{
          root.CTMMaximaFiles?.discard(files);
          retire(fault(message.type==='init'?'Maxima loading timed out':'Maxima calculation timed out',message.type==='init'?'equiv-load-timeout':'equiv-call-timeout'));
        },timeout);
        pending.set(id,{resolve,reject,timer,files});
        function send(packageFiles){
          // Stop or a timeout may have replaced the worker during download.
          if(!pending.has(id))return;
          try{child.postMessage({...message,id,packageFiles});}catch(error){retire(fault(error.message||'The equivalence worker could not accept the request'));}
        }
        if(files)files.then(send);else send();
      });
    }
    function start(){
      if(ready)return ready;
      // Read when the worker starts, not when the client is made: ctm-libs runs the STACK engine after the page's own scripts.
      const checkerAt=checkerURLs(config.checker||root.CTMCheckersStack);
      if(!base||!checkerAt.url||!/^[a-f0-9]{64}$/.test(config.packageHash||''))throw fault('The equivalence runtime, the shared admission or the package identity is missing on this page');
      const folder=root.CTMMaximaFiles?.folder||new URL('runtime-v4/',base);
      const files=root.CTMMaximaFiles?.get(folder,config.packageHash);
      const current=++epoch;
      child=new Worker(new URL('equiv-worker.js',base));
      child.onmessage=({data})=>{
        if(current!==epoch)return;
        if(!data||typeof data!=='object'||typeof data.ok!=='boolean'){retire(fault('Malformed equivalence worker response'));return;}
        const item=pending.get(data.id);
        if(!item){retire(fault('Unexpected equivalence worker response'));return;}
        clearTimeout(item.timer);pending.delete(data.id);
        if(data.ok===true){item.resolve(data.result);if(data.retire===true)retire('Equivalence heap replaced');return;}
        root.CTMMaximaFiles?.discard(item.files);
        if(!data.error||!['author','runtime'].includes(data.error.kind)||typeof data.error.message!=='string'){item.reject(fault('Malformed equivalence worker error'));retire(fault('Malformed equivalence worker error'));return;}
        item.reject(Object.assign(new Error(data.error.message),data.error));
        if(data.poisoned||data.retire===true)retire(Object.assign(new Error(data.error.message),data.error));
      };
      child.onerror=event=>{if(current===epoch)retire(fault(event.message||'The equivalence worker failed'));};
      ready=rpc({type:'init',baseURL:folder.href,packageHash:config.packageHash,checkerURL:checkerAt.url,checkerFileURL:checkerAt.file,languageURL:new URL('equiv-language.json',base).href},INIT_MS,files)
        .catch(error=>{if(current===epoch)retire(error);throw error;});
      touch();
      return ready;
    }
    async function call(type,request){
      const generation=retired;
      // A check before the STACK engine has run waits for it (MathExerciseRuntime.whenCheckers of ctm-libs, where the page has it).
      if(!ready&&!config.checker&&typeof root.MathExerciseRuntime?.whenCheckers==='function')await root.MathExerciseRuntime.whenCheckers();
      if(generation!==retired)throw fault('Stopped before the engine was ready');
      await start();
      if(generation!==retired)throw fault('Stopped before the worker was ready');
      touch();
      return rpc({type,request},CALL_MS[type]||60000);
    }
    return {
      validate:request=>call('validate',request),
      grade:request=>call('grade',request),
      // The learner stops a check that takes too long: the heap is replaced at the next request.
      stop:reason=>retire(reason||'Stopped by the learner'),
      get running(){return !!child;}
    };
  }
  // One client (one worker, one heap) per runtime package for the whole page: the cells of a page share it.
  function shared(config){
    const key=String(config&&config.packageHash);
    if(!clients.has(key))clients.set(key,open(config));
    return clients.get(key);
  }
  root.CTMEquivRuntime=Object.freeze({open:shared,create:open});
})(globalThis);
