// SPDX-License-Identifier: AGPL-3.0-or-later
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import vm from 'node:vm';
import test from 'node:test';

const code=await fs.readFile(new URL('../../_extensions/ctm-stack/backends/maxima.js',import.meta.url),'utf8');
const filesCode=await fs.readFile(new URL('../../_extensions/ctm-stack/native/runtime-files.js',import.meta.url),'utf8');
const equivCode=await fs.readFile(new URL('../../_extensions/ctm-stack/native/equiv-client.js',import.meta.url),'utf8');
const tick=()=>new Promise(resolve=>setImmediate(resolve));
function setup(overrides={},descriptor={}){
  const workers=[],timers=new Map();let timer=0;
  class Worker {
    constructor(url){this.url=String(url);this.sent=[];workers.push(this);}
    postMessage(message){this.sent.push(message);}
    terminate(){this.terminated=true;}
    reply(message){this.onmessage({data:{id:this.sent.at(-1).id,...message}});}
  }
  const context={URL,Worker,CTMStackNativeAssets:'https://course.test/native/',
    location:{href:'https://course.test/docs/stack/page.html',origin:'https://course.test'},
    CTMCheckersStack:{scriptURL:'https://course.test/checkers.js'},
    setTimeout(fn,ms){const id=++timer;timers.set(id,{fn,ms});return id;},
    clearTimeout(id){timers.delete(id);}};
  Object.assign(context,overrides);
  vm.runInNewContext(filesCode,context);
  vm.runInNewContext(code,context);
  return {adapter:context.CTMStackAdapters.maxima({runtimeHash:'a'.repeat(64),...descriptor}),workers,timers,context};
}
function request(seed=1){return {type:'grade',question:{native:{questionHash:'q'}},
  variant:{questionHash:'q',seed},answers:{ans:'x+1'}};}
async function initialize(probe,seed=1){
  const preparing=probe.adapter.prepareRequest(request(seed));
  probe.workers.at(-1).reply({ok:true,result:{ready:true}});await preparing;
}

test('variant changes retire the previous heap and never send raw programs',async()=>{
  const p=setup();await initialize(p);const old=p.workers[0];
  const response=p.adapter.request(request());await tick();
  assert.equal(old.sent.at(-1).type,'grade');
  assert.equal(old.sent.at(-1).expression,undefined);
  old.reply({ok:true,result:{score:1}});assert.equal((await response).result.score,1);
  await initialize(p,2);assert.equal(old.terminated,true);assert.equal(p.workers.length,2);
  assert.equal(p.workers[1].sent.length,1);
});

test('native Python continuations use a private runtime and are never replayed',async()=>{
  const py={loadPackage:async()=>{},runPythonAsync:async()=> '1.13.3',terminate(){this.terminated=true;}},calls=[];
  const p=setup({CTMCheckers:{sha256:'b'.repeat(64)},CTMWorker:{start:async options=>{assert.equal(options.publish,false);assert.equal(options.page,false);return py;}},
    MathExerciseRuntime:{loadTimeout:1000,indexURL:'/py/',ensureCheckers:async()=>{},
      callCheckers:async(runtime,operation,request)=>{calls.push({runtime,operation,request});return {ok:true,result:{valid:true,status:'correct',score:1}};}}});
  const req=request();Object.assign(req.question.native,{python:true,pythonBaseWheelSha256:'b'.repeat(64),pythonIdentity:{browserSympyVersion:'1.13.3'}});
  req.question.checker='def check(response, symbols): return True';
  const ready=p.adapter.prepareRequest(req),child=p.workers[0];child.reply({ok:true,result:{ready:true}});await ready;
  const outcome=p.adapter.request(req);await tick();
  const callback={id:child.sent.at(-1).id,type:'python-check',call:1,request:{backend:'maxima',checker:req.question.checker,variant:{n:null,id:'seed=1'}}};
  child.onmessage({data:callback});await tick();
  assert.equal(calls.length,1);assert.equal(calls[0].operation,'stack.check');assert.equal(calls[0].runtime,py);
  assert.equal(child.sent.at(-1).type,'python-result');
  // A duplicate callback is a protocol fault, not another Python invocation.
  child.onmessage({data:callback});
  assert.equal((await outcome).error.kind,'runtime');assert.equal(calls.length,1);
  assert.equal(child.terminated,true);assert.equal(py.terminated,true);
});

test('Stop retires loading and ignores late replies',async()=>{
  const p=setup(),loading=p.adapter.prepareRequest(request()),old=p.workers[0];
  const rejected=assert.rejects(loading,/Stopped/);
  await p.adapter.stop();await rejected;old.reply({ok:true,result:{ready:true}});
  assert.equal(old.terminated,true);await initialize(p,2);assert.equal(p.workers.length,2);
});

test('a changed or absent browser SymPy identity retires both heaps before grading',async()=>{
  for(const expected of ['1.13.3',undefined]){
    const py={loadPackage:async()=>{},runPythonAsync:async()=> 'different',terminate(){this.terminated=true;}};
    const p=setup({CTMCheckers:{sha256:'b'.repeat(64)},CTMWorker:{start:async()=>py},
      MathExerciseRuntime:{loadTimeout:1000,indexURL:'/py/',ensureCheckers:async()=>{}}});
    const req=request();Object.assign(req.question.native,{python:true,pythonBaseWheelSha256:'b'.repeat(64),pythonIdentity:{browserSympyVersion:expected}});
    const loading=p.adapter.prepareRequest(req);p.workers[0].reply({ok:true,result:{ready:true}});
    await assert.rejects(loading,error=>error.code==='python-checker-identity');
    assert.equal(py.terminated,true);assert.equal(p.workers[0].terminated,true);
    assert.equal(p.workers[0].sent.some(m=>m.type==='grade'),false);
  }
});

test('load timeout and calculation timeout are separate, with no automatic replay',async()=>{
  const p=setup(),loading=p.adapter.prepareRequest(request());
  const rejected=assert.rejects(loading,error=>error.code==='maxima-load-timeout');
  assert.equal([...p.timers.values()][0].ms,180000);
  [...p.timers.values()][0].fn();await rejected;assert.equal(p.workers[0].terminated,true);
  await initialize(p);const response=p.adapter.request(request());await tick();
  const calculation=[...p.timers.values()].find(t=>t.ms===30000);assert.ok(calculation);
  calculation.fn();const failure=await response;
  assert.equal(failure.error.code,'maxima-call-timeout');assert.equal(failure.error.restarted,false);
  assert.equal(p.workers.length,2);assert.equal(p.workers[1].sent.filter(m=>m.type==='grade').length,1);
});

test('author failure keeps the heap; internal failure retires it',async()=>{
  const p=setup();await initialize(p);const child=p.workers[0];
  const first=p.adapter.request(request());await tick();
  child.reply({ok:false,error:{kind:'author',message:'bad author expression'},poisoned:false});
  assert.equal((await first).error.kind,'author');assert.equal(child.terminated,undefined);
  const second=p.adapter.request(request());await tick();
  child.reply({ok:false,error:{kind:'runtime',message:'native failure'},poisoned:true});
  assert.equal((await second).error.kind,'runtime');assert.equal(child.terminated,true);
});

test('a stale response cannot satisfy the new worker generation',async()=>{
  const p=setup();await initialize(p);const old=p.workers[0];
  await initialize(p,2);const response=p.adapter.request(request(2));await tick();
  old.reply({ok:true,result:{score:99}});
  p.workers[1].reply({ok:true,result:{score:.5}});
  assert.equal((await response).result.score,.5);
});

test('malformed worker messages fail closed and retire the heap',async()=>{
  const p=setup(),loading=p.adapter.prepareRequest(request()),child=p.workers[0];
  const rejected=assert.rejects(loading,/Malformed/);
  child.onmessage({data:null});await rejected;
  assert.equal(child.terminated,true);await initialize(p,2);
});

test('a changed assigned identity replaces a sealed heap even for the same seed',async()=>{
  const p=setup();await initialize(p);const old=p.workers[0];
  const req=request();Object.assign(req.variant,{n:7,id:'seed=1',hash:'b'.repeat(16)});
  const loading=p.adapter.prepareRequest(req);
  assert.equal(old.terminated,true);assert.equal(p.workers.length,2);
  p.workers[1].reply({ok:true,result:{ready:true}});await loading;
});

test('warm-up starts the worker early, never takes it from a running request, and an idle worker is released',async()=>{
  const p=setup();
  const warming=p.adapter.warm(request(1));p.workers[0].reply({ok:true,result:{ready:true}});await warming;
  assert.equal(p.workers.length,1);
  // The request for the same card reuses the warm worker.
  const same=p.adapter.prepareRequest(request(1));await same;assert.equal(p.workers.length,1);
  // A running request keeps the worker: a warm-up for another card does nothing.
  const running=p.adapter.request(request(1));await tick();
  await p.adapter.warm(request(2));assert.equal(p.workers.length,1);assert.equal(p.workers[0].terminated,undefined);
  p.workers[0].reply({ok:true,result:{score:1}});await running;
  // After the idle time the worker is terminated; one more request starts a new one.
  const idle=[...p.timers.values()].find(t=>t.ms===120000);assert.ok(idle,'an idle timer is set');
  idle.fn();assert.equal(p.workers[0].terminated,true);
  const again=p.adapter.prepareRequest(request(1));p.workers[1].reply({ok:true,result:{ready:true}});await again;
  assert.equal(p.workers.length,2);
});

test('the idle timer does not release a worker whose Python is still loading',async()=>{
  let finish;const slow=new Promise(resolve=>{finish=resolve;});
  const py={loadPackage:()=>slow,runPythonAsync:async()=>'1.13.3',terminate(){this.terminated=true;}};
  const p=setup({CTMCheckers:{sha256:'b'.repeat(64)},CTMWorker:{start:async()=>py},
    MathExerciseRuntime:{loadTimeout:1000,indexURL:'/py/',ensureCheckers:async()=>{}}});
  const req=request();Object.assign(req.question.native,{python:true,pythonBaseWheelSha256:'b'.repeat(64),pythonIdentity:{browserSympyVersion:'1.13.3'}});
  const loading=p.adapter.prepareRequest(req);
  p.workers[0].reply({ok:true,result:{ready:true}});await tick();await tick();
  // Maxima is up and no request is pending, but Pyodide is still loading: not idle.
  const idle=[...p.timers.values()].find(t=>t.ms===120000);assert.ok(idle,'an idle timer is set at the start');
  idle.fn();assert.equal(p.workers[0].terminated,undefined,'a worker that is still starting is not released');
  finish();await loading;await tick();
  const later=[...p.timers.values()].filter(t=>t.ms===120000).pop();assert.ok(later,'the idle time runs again once startup settled');
  later.fn();assert.equal(p.workers[0].terminated,true);
});

test('prefetch reads the package files once, a few at a time, and starts no worker',async()=>{
  const seen=[];
  const spec={runtimeAssets:[{path:'maxima.wasm',bytes:9},{path:'maxima.js',bytes:1}],stackFiles:[{path:'a.mac',bytes:1}]};
  const p=setup({fetch:async url=>{seen.push(String(url));return {ok:true,json:async()=>spec,arrayBuffer:async()=>new ArrayBuffer(1)};}});
  await p.adapter.prefetch();await p.adapter.prefetch();
  assert.equal(p.workers.length,0);
  assert.equal(seen.filter(u=>u.endsWith('package.json')).length,1);
  assert.deepEqual(seen.filter(u=>!u.endsWith('package.json')).map(u=>u.split('/').slice(-2).join('/')),['runtime/maxima.wasm','runtime/maxima.js','stack/a.mac']);
});

test('a page restored from the back/forward cache fetches again after a pagehide abort',async()=>{
  const seen=[],listeners={};
  const spec={runtimeAssets:[{path:'maxima.wasm',bytes:9}],stackFiles:[]};
  class Controller{constructor(){this.signal={aborted:false};}abort(){this.signal.aborted=true;}}
  const p=setup({AbortController:Controller,addEventListener:(name,fn)=>{(listeners[name]||=[]).push(fn);},removeEventListener(){},
    fetch:async(url,options)=>{seen.push(String(url));if(options?.signal?.aborted)throw new Error('aborted');return {ok:true,json:async()=>spec,arrayBuffer:async()=>new ArrayBuffer(1)};}});
  const pending=p.adapter.prefetch();const first=seen.length;
  listeners.pagehide.forEach(fn=>fn());await pending;
  listeners.pageshow.forEach(fn=>fn({persisted:false}));await tick();assert.equal(seen.length,first,'an ordinary pageshow does not refetch');
  listeners.pageshow.forEach(fn=>fn({persisted:true}));await tick();await tick();
  assert.ok(seen.length>first,'the restored page fetches the runtime files again');
});

test('a warm-up for a PythonChecker question waits for focus, so viewing it loads no Python',async()=>{
  const p=setup();const req=request(1);req.question.native.python=true;
  await p.adapter.warm({...req,reason:'view'});assert.equal(p.workers.length,0);
});

test('the runtime folder is the page\'s own copy unless stack: runtime-url names a shared one',async()=>{
  const own=setup();await initialize(own);
  assert.equal(own.workers[0].sent[0].baseURL,'https://course.test/native/runtime-v4/');
  const shared=setup({}, {runtimeURL:'../../runtime/maxima-runtime-v4/'});await initialize(shared);
  // The worker code still comes with the page; only the runtime files come from the shared folder.
  assert.equal(shared.workers[0].url,'https://course.test/native/card-worker.js');
  assert.equal(shared.workers[0].sent[0].baseURL,'https://course.test/runtime/maxima-runtime-v4/');
  assert.equal(shared.workers[0].sent[0].packageHash,'a'.repeat(64));
});

test('a shared runtime from another site is refused before any worker starts',async()=>{
  for(const runtimeURL of ['https://elsewhere.test/runtime/','//elsewhere.test/runtime/']){
    const p=setup({}, {runtimeURL});
    await assert.rejects(p.adapter.prepareRequest(request()),error=>error.code==='maxima-runtime-origin');
    assert.equal(p.workers.length,0);
  }
  // A page without a location cannot say which site it is on: the shared runtime is refused too.
  const p=setup({location:undefined}, {runtimeURL:'/runtime/'});
  await assert.rejects(p.adapter.prepareRequest(request()),error=>error.code==='maxima-runtime-origin');
});

test('the warm-up downloads read the shared runtime folder',async()=>{
  const urls=[];
  const p=setup({fetch:async url=>{urls.push(String(url));return {ok:true,json:async()=>({runtimeAssets:[{path:'a.wasm',bytes:2}],stackFiles:[{path:'s.mac'}]}),arrayBuffer:async()=>new ArrayBuffer(0)};}},
    {runtimeURL:'/runtime/maxima-runtime-v4/'});
  await p.adapter.prefetch();
  assert.equal(urls[0],'https://course.test/runtime/maxima-runtime-v4/package.json');
  assert.ok(urls.includes('https://course.test/runtime/maxima-runtime-v4/runtime/a.wasm'));
  assert.ok(urls.includes('https://course.test/runtime/maxima-runtime-v4/stack/s.mac'));
});

test('an active warm-up supplies one verified package to successive independent heaps',async()=>{
  const seen=[];
  let release;
  const wait=new Promise(resolve=>{release=resolve;});
  const spec={runtimeAssets:[{path:'maxima.wasm',bytes:3}],stackFiles:[]};
  const p=setup({fetch:async url=>{
    seen.push(String(url));
    if(String(url).endsWith('package.json'))return Response.json(spec);
    await wait;return new Response('abc');
  }});
  const warming=p.adapter.prefetch(),preparing=p.adapter.prepareRequest(request(1));
  const first=p.workers[0];
  assert.equal(first.sent.length,0);
  release();await warming;await tick();
  const files=first.sent[0].packageFiles;
  assert.deepEqual(JSON.parse(await files.get('https://course.test/native/runtime-v4/package.json').text()),spec);
  assert.equal(await files.get('https://course.test/native/runtime-v4/runtime/maxima.wasm').text(),'abc');
  first.reply({ok:true,result:{ready:true}});await preparing;
  const next=p.adapter.prepareRequest(request(2));await tick();
  assert.equal(first.terminated,true);
  assert.equal(p.workers[1].sent[0].packageFiles,files);
  p.workers[1].reply({ok:true,result:{ready:true}});await next;
  assert.equal(seen.length,2);
});

test('stop during prefetch cannot initialize a different card with a stale request',async()=>{
  let release;
  const wait=new Promise(resolve=>{release=resolve;});
  const p=setup({fetch:async()=>{await wait;return Response.json({runtimeAssets:[],stackFiles:[]});}});
  const loading=p.adapter.prepareRequest(request(1));
  const rejected=assert.rejects(loading,/Stopped/);
  await p.adapter.stop();await rejected;
  const next=p.adapter.prepareRequest(request(2));
  release();await p.adapter.prefetch();await tick();
  assert.equal(p.workers[0].sent.length,0);
  assert.equal(p.workers[1].sent.length,1);
  assert.equal(p.workers[1].sent[0].variant.seed,2);
  p.workers[1].reply({ok:true,result:{ready:true}});await next;
});

test('a failed package check can be retried with refreshed files',async()=>{
  let attempts=0;
  const p=setup({fetch:async()=>{
    attempts++;
    return Response.json({runtimeAssets:[],stackFiles:[]});
  }});
  const first=p.adapter.prepareRequest(request());
  const rejected=assert.rejects(first,/hash mismatch/);
  await p.adapter.prefetch();await tick();
  p.workers[0].reply({ok:false,poisoned:true,error:{kind:'runtime',message:'Native package hash mismatch'}});
  await rejected;
  const next=p.adapter.prepareRequest(request());
  await p.adapter.prefetch();await tick();
  p.workers[1].reply({ok:true,result:{ready:true}});await next;
  assert.equal(attempts,2);
});


test('a completed package survives a trip through the back/forward cache',async()=>{
  const listeners=new Map();
  let calls=0;
  const p=setup({AbortController,addEventListener:(name,fn)=>listeners.set(name,fn),
    removeEventListener:name=>listeners.delete(name),
    fetch:async()=>{calls++;return Response.json({runtimeAssets:[],stackFiles:[]});}});
  await p.adapter.prefetch();
  listeners.get('pagehide')?.();
  listeners.get('pageshow')?.({persisted:true});
  await p.adapter.prefetch();
  assert.equal(calls,1);
});

test('a card and an equivalence exercise share one download across independent workers in either order',async()=>{
  for(const first of ['card','equiv']){
    const seen=[];
    const p=setup({
      document:{currentScript:{src:'https://course.test/files/runtime-files.js',dataset:{}}},
      fetch:async url=>{
        seen.push(String(url));
        return String(url).endsWith('package.json')
          ? Response.json({runtimeAssets:[{path:'maxima.wasm',bytes:3}],stackFiles:[]})
          : new Response('abc');
      }
    });
    vm.runInNewContext(equivCode,p.context);
    const client=p.context.CTMEquivRuntime.create({base:'https://course.test/equiv/',packageHash:'a'.repeat(64)});
    assert.equal(seen.length,0);
    if(first==='card')p.adapter.prefetch();
    const checking=client.grade({answer:'x=2'});
    const loading=p.adapter.prepareRequest(request(1));
    await p.adapter.prefetch();await tick();
    const [equiv,card]=p.workers;
    assert.ok(equiv.url.endsWith('equiv-worker.js'));
    assert.ok(card.url.endsWith('card-worker.js'));
    const files=equiv.sent[0].packageFiles;
    assert.equal(card.sent[0].packageFiles,files);
    assert.equal(equiv.sent[0].baseURL,'https://course.test/files/runtime-v4/');
    assert.equal(card.sent[0].baseURL,equiv.sent[0].baseURL);
    equiv.reply({ok:true});card.reply({ok:true});await loading;await tick();
    equiv.reply({ok:true,result:{passed:true}});assert.equal((await checking).passed,true);
    client.stop();
    const next=client.validate({answer:'x=3'});await tick();
    assert.ok(equiv.terminated);
    assert.equal(p.workers[2].sent[0].packageFiles,files);
    p.workers[2].reply({ok:true});await tick();
    p.workers[2].reply({ok:true,result:{valid:true}});assert.equal((await next).valid,true);
    assert.equal(seen.length,2);
  }
});

test('stopping a pending equivalence download never sends the old request to the next worker',async()=>{
  let release;
  const wait=new Promise(resolve=>{release=resolve;});
  const p=setup({fetch:async()=>{await wait;return Response.json({runtimeAssets:[],stackFiles:[]});}});
  vm.runInNewContext(equivCode,p.context);
  const client=p.context.CTMEquivRuntime.create({base:'https://course.test/native/',packageHash:'a'.repeat(64)});
  const stopped=assert.rejects(client.grade({answer:'old'}),/Stopped/);
  client.stop();await stopped;
  const next=client.grade({answer:'new'});
  release();await p.adapter.prefetch();await tick();
  assert.equal(p.workers[0].sent.length,0);
  assert.equal(p.workers[1].sent.length,1);
  p.workers[1].reply({ok:true});await tick();
  assert.equal(p.workers[1].sent[1].request.answer,'new');
  p.workers[1].reply({ok:true});await next;
});

// The STACK engine (ctm-checkers-stack.js) in a worker. ctm-libs downloads it once for the page, checks it and runs it from a blob: URL
// (CTMCheckersStack.blobURL), which has the page's origin: a worker that loads that URL needs no second download, also from a server that
// forbids caching. CTMCheckersStack.fileURL is the file's own URL, for a worker that cannot load the blob: URL.
const BLOB='blob:https://course.test/5f0c',FILE='https://course.test/site_libs/ctm-checkers-stack-0/ctm-checkers-stack.js';
const ENGINES=[
  [{blobURL:BLOB,scriptURL:BLOB,fileURL:FILE},{checkerURL:BLOB,checkerFileURL:FILE}],
  // ctm-libs could not run it from a blob: URL and ran the file: one URL and no fallback.
  [{scriptURL:FILE,fileURL:FILE},{checkerURL:FILE,checkerFileURL:undefined}],
  // A ctm-libs from before the blob: URL.
  [{scriptURL:'https://course.test/checkers.js'},{checkerURL:'https://course.test/checkers.js',checkerFileURL:undefined}],
];

test('a card worker is given the STACK engine\'s blob: URL, and the file\'s own URL only as a fallback',async()=>{
  for(const [engine,expected] of ENGINES){
    const p=setup({CTMCheckersStack:engine});await initialize(p);
    const init=p.workers[0].sent[0];
    assert.equal(init.type,'init');
    assert.deepEqual([init.checkerURL,init.checkerFileURL],[expected.checkerURL,expected.checkerFileURL]);
  }
});

test('an equivalence worker is given the STACK engine\'s blob: URL too, read when it starts',async()=>{
  for(const [engine,expected] of ENGINES){
    const p=setup({CTMCheckersStack:undefined});
    let ran;
    // The engine runs after the page's own scripts: a check before that waits for it (MathExerciseRuntime.whenCheckers of ctm-libs).
    p.context.MathExerciseRuntime={whenCheckers:()=>new Promise(resolve=>{ran=resolve;})};
    vm.runInNewContext(equivCode,p.context);
    const client=p.context.CTMEquivRuntime.create({base:'https://course.test/native/',packageHash:'a'.repeat(64)});
    const checking=client.validate({answer:'x=1'});await tick();
    assert.equal(p.workers.length,0,'no worker before the engine has run');
    p.context.CTMCheckersStack=engine;ran();
    await p.adapter.prefetch();await tick();
    const init=p.workers[0].sent[0];
    assert.equal(init.type,'init');
    assert.deepEqual([init.checkerURL,init.checkerFileURL],[expected.checkerURL,expected.checkerFileURL]);
    p.workers[0].reply({ok:true});await tick();
    p.workers[0].reply({ok:true,result:{valid:true}});assert.equal((await checking).valid,true);
  }
});

// The worker scripts themselves, in a context of their own: `importScripts` records what it is asked to load, and fails for the blob: URL
// when the test says so, as a browser does for a URL it cannot load (a NetworkError).
const NATIVE=new URL('../../_extensions/ctm-stack/native/',import.meta.url);
async function workerScript(name,blobFails){
  const imported=[],posted=[];
  const context=vm.createContext({URL,Error,Promise,Object,Array,JSON,String,Map,
    location:new URL('https://course.test/site_libs/ctm-stack-native-0/'+name),
    postMessage:message=>posted.push(message),
    fetch:async url=>{
      if(url===BLOB&&blobFails==='revoked')throw new TypeError('Object URL no longer available');
      return {ok:true,json:async()=>({schema:1,stackRevision:'rev'})};
    },
    CTMStackRevision:'rev',
    CTMMaximaQuestions:{Engine:class{check(){}}},
    CTMMaximaPackage:{open:async message=>({packageHash:message.packageHash,maximaVersion:'5.47.0'})},
    CTMEquivEngine:{create:()=>({})},
    importScripts(...urls){
      for(const url of urls){
        imported.push(url);
        if(url.startsWith('blob:')&&blobFails)throw Object.assign(new Error('The script at '+url+' failed to load.'),{name:blobFails});
        if(url===BLOB||url===FILE)context.CTMCheckersStack={admission:{stackCommit:'rev'},sha256:'w'.repeat(64)};
      }
    }});
  context.self=context;
  vm.runInContext(await fs.readFile(new URL(name,NATIVE),'utf8'),context);
  return {context,imported:()=>imported.filter(url=>url===BLOB||url===FILE||url.startsWith('https://elsewhere')),posted};
}
async function init(script,urls){
  script.context.onmessage({data:{type:'init',id:1,packageHash:'p'.repeat(64),...urls,languageURL:'https://course.test/equiv-language.json',
    question:{native:{checkerWheelSha256:'w'.repeat(64),packageHash:'p'.repeat(64)}},variant:{}}});
  for(let i=0;i<10;i++)await tick();
  return script.posted.find(message=>message.id===1);
}

test('the workers load the STACK engine from the blob: URL, and from the file only when the blob: URL cannot be loaded',async()=>{
  for(const name of ['card-worker.js','equiv-worker.js']){
    let script=await workerScript(name,null);
    assert.equal((await init(script,{checkerURL:BLOB,checkerFileURL:FILE})).ok,true,name);
    assert.deepEqual(script.imported(),[BLOB],name+': one load, from the blob: URL');
    script=await workerScript(name,'revoked');
    assert.equal((await init(script,{checkerURL:BLOB,checkerFileURL:FILE})).ok,true,name);
    assert.deepEqual(script.imported(),[FILE],name+': do not import a revoked object URL');
    script=await workerScript(name,'NetworkError');
    assert.equal((await init(script,{checkerURL:BLOB,checkerFileURL:FILE})).ok,true,name);
    assert.deepEqual(script.imported(),[BLOB,FILE],name+': the file after a blob: URL that could not load');
    // An engine that loaded but failed is not run twice.
    script=await workerScript(name,'TypeError');
    const failed=await init(script,{checkerURL:BLOB,checkerFileURL:FILE});
    assert.equal(failed.ok,false,name);assert.deepEqual(script.imported(),[BLOB],name);
    // Only the page's own origin.
    script=await workerScript(name,null);
    const foreign=await init(script,{checkerURL:BLOB,checkerFileURL:'https://elsewhere.test/ctm-checkers-stack.js'});
    assert.equal(foreign.ok,false,name);assert.match(foreign.error.message,/same-origin/,name);assert.deepEqual(script.imported(),[],name);
  }
});

test('Stop cancels an answer still waiting for the engine without losing the next one',async()=>{
  const p=setup({CTMCheckersStack:undefined});
  let release;
  const loading=new Promise(resolve=>{release=resolve;});
  p.context.MathExerciseRuntime={whenCheckers:()=>loading};
  vm.runInNewContext(equivCode,p.context);
  const client=p.context.CTMEquivRuntime.create({base:'https://course.test/native/',packageHash:'a'.repeat(64)});
  const old=assert.rejects(client.grade({answer:'old'}),/Stopped/);
  client.stop();
  const next=client.grade({answer:'new'});
  p.context.CTMCheckersStack=ENGINES[0][0];release();
  await old;await p.adapter.prefetch();await tick();
  p.workers[0].reply({ok:true});await tick();
  assert.deepEqual(Array.from(p.workers[0].sent.slice(1),row=>row.request.answer),['new']);
  p.workers[0].reply({ok:true,result:{valid:true}});
  assert.equal((await next).valid,true);
  client.stop();
});
