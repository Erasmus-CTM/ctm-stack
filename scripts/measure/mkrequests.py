import sys,json,hashlib,os,zipfile,importlib.util
# usage: mkrequests.py NATIVE_DIR CHECKERS_EXTENSION_DIR OUTDIR FILE_LIST.json  (OUTDIR/keys.jsonl holds {key:[file,question]} rows)
NATIVE=sys.argv[1]            # .../_extensions/ctm-stack/native
folder=sys.argv[2]            # ctm-checkers _extensions/ctm-checkers
outdir=sys.argv[3]
d=json.load(open(folder+'/checkers.json'))
base=os.path.join(folder,d['wheel']);stack=os.path.join(folder,d['parts']['stack']['wheel'])
sys.path[:0]=[base,stack]
spec=importlib.util.spec_from_file_location('cp',NATIVE+'/compiler.py');cp=importlib.util.module_from_spec(spec);spec.loader.exec_module(cp)
outdir=os.path.abspath(outdir)
adm=outdir+'/admission';os.makedirs(adm,exist_ok=True)
with zipfile.ZipFile(stack) as z:
    for f in ['admission.js','admission-data.json']:open(adm+'/'+f,'wb').write(z.read('ctm_checkers/stack/'+f))
sha=lambda p:hashlib.sha256(open(p,'rb').read()).hexdigest()
lst={g['rel']:g['path'] for g in json.load(open(sys.argv[4]))}   # [{rel,path,group}] of the XML files
keys=[json.loads(l)['key'] for l in open(outdir+'/keys.jsonl')]
out=open(outdir+'/requests.jsonl','w');n=bad=0
for key in keys:
    rel,name=key
    path=lst[rel]
    row={'key':key}
    try:
        files={}
        try: q,h=cp.model(path,name,files_out=files)
        except TypeError: q,h=cp.model(path,name)
        compiled=cp.compile_model(q,os.environ['CTM_STACK_NATIVE_PACKAGE'])
        row['request']=dict(schema=1,question=q,compiled=compiled,sourceSha256=h,runtimeRoot=os.environ['CTM_STACK_NATIVE_PACKAGE'],
            admissionRoot=adm,checkerWheelSha256=sha(stack),
            python={'executable':sys.executable,'paths':[base,stack],'baseWheelSha256':d['sha256'],'version':list(sys.version_info[:3])},cache=None)
        row['nfiles']=len(files); n+=1
    except Exception as e:
        row['compile_error']=type(e).__name__+': '+str(e)[-400:]; bad+=1
    out.write(json.dumps(row)+'\n')
print(n,bad)
