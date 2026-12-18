// SPDX-License-Identifier: AGPL-3.0-or-later
// The page keeps immutable files for both kinds of Maxima worker. Each
// worker verifies the package and its files, then builds its own heap.
(function(root){
  'use strict';
  const script=root.document?.currentScript;
  const shared=script?.dataset.runtimeUrl;
  const folder=script && new URL(shared||'runtime-v4/',shared?root.document.baseURI:script.src);
  const downloads=new Map();

  function get(dir,hash){
    if(typeof root.fetch!=='function')return null;
    if(dir.origin!==root.location?.origin||!dir.pathname.endsWith('/'))throw new Error('Maxima files must come from a folder on the same site');
    const key=dir.href+'#'+hash;
    if(downloads.has(key))return downloads.get(key);
    const stopper=typeof AbortController==='function'?new AbortController():null;
    const signal=stopper?{signal:stopper.signal}:{};
    const loading=(async()=>{
      const manifest=new URL('package.json',dir);
      const response=await root.fetch(manifest,signal);
      if(!response.ok)throw new Error('Native package HTTP '+response.status);
      const files=new Map();
      if(response.clone)files.set(manifest.href,await response.clone().blob());
      const spec=await response.json();
      const urls=(prefix,list)=>list.map(item=>{
        const url=new URL(prefix+item.path,dir);
        if(!url.href.startsWith(dir.href+prefix))throw new Error('Unexpected Maxima file path');
        return url.href;
      });
      // Start the large files first. Missing files can still be fetched and
      // verified directly by the worker.
      const queue=[...new Set([...urls('runtime/',spec.runtimeAssets.sort((a,b)=>b.bytes-a.bytes)),...urls('stack/',spec.stackFiles)])];
      async function lane(){
        while(queue.length&&!stopper?.signal.aborted){
          const url=queue.shift();
          try{
            const response=await root.fetch(url,signal);
            if(response.ok)files.set(url,await response.blob());
          }catch(_){}
        }
      }
      await Promise.all([lane(),lane(),lane(),lane()]);
      return files;
    })().catch(()=>{discard(loading);});
    downloads.set(key,loading);
    // Cancel unfinished transfers on navigation. A completed package stays
    // available if the browser restores the page from its back/forward cache.
    if(stopper&&typeof root.addEventListener==='function'){
      const hide=()=>{
        stopper.abort();discard(loading);
        root.addEventListener('pageshow',event=>{if(event.persisted)get(dir,hash);},{once:true});
      };
      root.addEventListener('pagehide',hide,{once:true});
      loading.then(()=>root.removeEventListener('pagehide',hide));
    }
    return loading;
  }

  function discard(loading){
    if(!loading)return;
    for(const [key,current] of downloads)if(current===loading)downloads.delete(key);
  }

  root.CTMMaximaFiles=Object.freeze({folder,get,discard});
})(globalThis);
