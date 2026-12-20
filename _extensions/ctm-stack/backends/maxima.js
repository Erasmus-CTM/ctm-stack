// SPDX-License-Identifier: AGPL-3.0-or-later
// Page-side owner of a sealed, non-isolated native worker. Failed requests are
// never replayed; a new question/variant always starts with a fresh Wasm heap.
(function(root){
  'use strict';
  const registry=root.CTMStackAdapters=root.CTMStackAdapters||{};
  // The STACK engine for a worker (CTMCheckersStack of ctm-libs): its blob: URL, the bytes that the page has downloaded once and checked, so
  // that a worker loads it without a download, also from a server that forbids caching; else the URL it ran from (an older ctm-libs, or a page
  // that could not run it from a blob: URL). `file` is the file's own URL, which a worker loads only when it cannot load the blob: URL.
  function checkerURLs(checker){
    const url=checker?.blobURL||checker?.scriptURL;
    return {url,file:checker?.fileURL&&checker.fileURL!==url?checker.fileURL:undefined};
  }
  registry.maxima=function(descriptor){
    let child,ready,key,lastRequest,python,epoch=0,sequence=0,lastCheck=0,idleTimer=0,starting=false;
    const pending=new Map();
    // One worker at a time, and it goes after IDLE_MS without a request: a page
    // with many cards never holds more than one Wasm heap, and a card left alone
    // gives its memory back. The next request starts a worker again from the
    // page's copy of the runtime files.
    const IDLE_MS=Number(descriptor.idleMs)>0?Number(descriptor.idleMs):120000;
    function touch(){
      clearTimeout(idleTimer);
      // A worker that is still starting (Pyodide may take 180 s) is busy, not idle.
      idleTimer=setTimeout(()=>{if(!starting&&!pending.size&&child)retire('Idle native runtime released');else touch();},IDLE_MS);
    }
    const fault=(message,code='maxima-runtime')=>Object.assign(new Error(message),{kind:'runtime',code});
    // The folder of the runtime files: the copy in the page’s dependencies, or the one shared
    // copy that `stack: runtime-url:` names. The shared copy must come from the page's own site; the files are checked against the
    // package hash of the page (browser-package.js) either way.
    function runtimeFolder(base){
      if(!descriptor.runtimeURL)return root.CTMMaximaFiles?.folder||new URL('runtime-v4/',base);
      const page=root.document?.baseURI||root.location?.href;
      let folder=null;
      try{folder=new URL(descriptor.runtimeURL,page);}catch(_){folder=null;}
      if(!folder||!root.location||folder.origin!==root.location.origin)throw fault('The shared Maxima runtime must come from the same site as the page','maxima-runtime-origin');
      return folder;
    }
    function retire(reason){
      epoch++;starting=false;clearTimeout(idleTimer);const old=child;child=null;ready=null;key=null;lastCheck=0;
      for(const item of pending.values()){clearTimeout(item.timer);item.reject(reason instanceof Error?reason:fault(String(reason)));}
      pending.clear();old?.terminate();
      if(python){python.terminate(reason);python=null;}
    }
    function rpc(message,timeout,files){
      return new Promise((resolve,reject)=>{
        const id=++sequence;
        const timer=setTimeout(()=>{
          root.CTMMaximaFiles?.discard(files);
          retire(fault(message.type==='init'?'Maxima loading timed out':'Maxima calculation timed out',message.type==='init'?'maxima-load-timeout':'maxima-call-timeout'));
        },timeout);
        pending.set(id,{resolve,reject,timer,type:message.type,files});
        // Count the download against the same startup deadline. Stop and
        // variant changes remove this id before a new heap can be started.
        function send(packageFiles){
          if(!pending.has(id))return;
          try{child.postMessage({...message,id,packageFiles});}catch(error){retire(fault(error.message||'Native worker could not accept the request'));}
        }
        if(files)files.then(send);else send();
      });
    }
    async function prepareRequest(request){
      lastRequest=request;
      const identity=JSON.stringify([request.question?.native?.questionHash,request.variant?.questionHash,request.variant?.seed,request.variant?.n,request.variant?.id,request.variant?.hash]);
      if(ready&&key===identity){touch();return ready;}
      retire('Native question or variant changed');key=identity;
      const current=epoch;
      const base=root.CTMStackNativeAssets,checker=root.CTMCheckersStack,checkerAt=checkerURLs(checker);
      if(!base||!checkerAt.url)throw fault('Native runtime assets or shared admission are missing on this page');
      const folder=runtimeFolder(base);
      child=new Worker(new URL('card-worker.js',base));
      child.onmessage=({data})=>{
        if(current!==epoch)return;
        if(data?.type==='python-check'){
          const item=pending.get(data.id),request=data.request;
          const testResults=request?.operation==='test-results';
          if(!item||!['grade','tests'].includes(item.type)||!Number.isSafeInteger(data.call)||data.call!==lastCheck+1||!python
            ||request?.backend!=='maxima'||(testResults
              ?item.type!=='tests'||request.candidate?.id!==lastRequest.variant.id||request.candidate?.hash!==lastRequest.variant.hash||JSON.stringify(request.tests)!==JSON.stringify(lastRequest.question.authored_tests)
              :request.checker!==(lastRequest.question.checker||'')||request.variant?.id!==(lastRequest.variant.id||'seed='+lastRequest.variant.seed)
                ||request.variant.n!==(lastRequest.variant.n??null)||request.variant.hash!==lastRequest.variant.hash)){
            retire(fault('Malformed or stale PythonChecker continuation'));return;
          }
          lastCheck=data.call;
          Promise.resolve(root.MathExerciseRuntime.callCheckers(python,testResults?'stack.test-results':'stack.check',request,root.CTMCheckersStack)).then(reply=>{
            if(current!==epoch||!pending.has(data.id))return;
            const result=typeof reply==='string'?JSON.parse(reply):reply;
            child.postMessage({id:data.id,call:data.call,type:'python-result',ok:result.ok,
              result:result.result,error:result.errorDetail||{kind:'author',message:result.error||'Python checker failed'}});
          }).catch(error=>{if(current===epoch)retire(fault(error.message||'Python checker runtime failed'));});
          return;
        }
        if(!data||typeof data!=='object'||typeof data.ok!=='boolean'){
          retire(fault('Malformed native worker response'));return;
        }
        const item=pending.get(data.id);
        if(!item){retire(fault('Unexpected native worker response'));return;}
        clearTimeout(item.timer);pending.delete(data.id);
        if(data.ok===true){
          item.resolve(data.result);
          // A condition of the runtime was caught while a learner's text ran (direct-runtime.js, session.retired): the answer stands, and the next request starts a fresh heap.
          if(data.retire===true)retire('Native heap replaced');
        }
        else{
          if(!data.error||!['author','runtime'].includes(data.error.kind)||typeof data.error.message!=='string'){
            item.reject(fault('Malformed native worker error'));retire(fault('Malformed native worker error'));return;
          }
          const error=Object.assign(new Error(data.error?.message||'Native worker failed'),data.error||{});
          // Never pin an invalid manifest or asset after a failed startup.
          if(item.type==='init')root.CTMMaximaFiles?.discard(item.files);
          item.reject(error);
          if(data.poisoned||data.retire===true)retire(error);
        }
      };
      child.onerror=event=>{if(current===epoch)retire(fault(event.message||'Native worker failed'));};
      const native=rpc({type:'init',baseURL:folder.href,packageHash:descriptor.runtimeHash,
        checkerURL:checkerAt.url,checkerFileURL:checkerAt.file,question:request.question,variant:request.variant},180000,prefetch());
      const checked=async()=>{
        if(!request.question.native.python)return;
        const R=root.MathExerciseRuntime,W=root.CTMWorker;
        if(!R||!W)throw fault('Python checker assets are missing');
        if(root.CTMCheckers?.sha256!==request.question.native.pythonBaseWheelSha256)throw fault('Native checker plan and base Python wheel differ');
        let timer;
        const loading=(async()=>{
          const py=await W.start({indexURL:R.indexURL,publish:false,page:false,loadTimeout:R.loadTimeout});
          const live=()=>{if(current!==epoch){py.terminate('Native checker startup superseded');throw fault('Native checker startup superseded');}};
          live();python=py;
          await py.loadPackage('sympy');live();
          await R.ensureCheckers(py,checker);live();
          const observed=await py.runPythonAsync('__import__("sympy").__version__');live();
          const expected=request.question.native.pythonIdentity?.browserSympyVersion;
          if(typeof expected!=='string'||observed!==expected)throw fault('Native checker plan and browser SymPy version differ','python-checker-identity');
        })();
        const limit=new Promise((_,reject)=>{timer=setTimeout(()=>reject(fault('Python checker loading timed out','python-checker-load-timeout')),R.loadTimeout);});
        try{await Promise.race([loading,limit]);}finally{clearTimeout(timer);}
      };
      ready=Promise.all([native,checked()]).catch(error=>{
          if(current===epoch)retire(error);throw error;
        });
      // Startup counts as busy until it settles; the idle time then runs from that moment.
      starting=true;touch();
      const settled=()=>{if(current===epoch){starting=false;touch();}};
      ready.then(settled,settled);
      return ready;
    }
    function prefetch(){
      const base=root.CTMStackNativeAssets;
      return base&&root.CTMMaximaFiles?.get(runtimeFolder(base),descriptor.runtimeHash);
    }
    // Start the worker for a card before its first request, unless a request is
    // already running: a warm-up never takes the worker from a learner's check.
    async function warm(request){
      if(pending.size&&ready)return;
      // A question with a PythonChecker loads Pyodide too: that waits for the learner (focus or a check),
      // so a page where such a card is only in view downloads no Python.
      if(request.question?.native?.python&&request.reason!=='focus')return prefetch();
      try{await prepareRequest(request);}catch(_){}
    }
    return {
      isolationRequired:false,
      start:async()=>{},
      prepareRequest,
      prefetch,
      warm,
      request:async request=>{
        try{
          await prepareRequest(request);
          if(!['validate','grade','tests'].includes(request.type))throw fault('Unknown native card request');
          return {ok:true,result:await rpc({type:request.type,answers:request.answers||{},verified:request.verified},30000)};
        }catch(error){return {ok:false,error:{kind:error.kind==='author'?'author':'runtime',code:error.code||'maxima-card',message:String(error.message||error),restarted:false}};}
      },
      stop:async reason=>{retire(reason||'Stopped by the learner');return {restarted:false};},
      restart:async reason=>{const request=lastRequest;retire(reason||'Native runtime restart');if(request)await prepareRequest(request);}
    };
  };
})(globalThis);
