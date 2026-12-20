"""Maxima backend for the shared STACK variant/review producer.

The installed component owns the Node compiler. Shared authoring owns leases,
approval decisions, numbering and publication; this module supplies maths.
"""
import copy
import html
import importlib.util
import json
import os
from pathlib import Path
import queue
import re
import subprocess
import tempfile
import threading
import time
import sys

from ctm_variants.model import candidate, snapshot, classify, digest, VariantError

HERE=Path(__file__).resolve().parent
# A project's staged runtime-v4 (stage-native.py --download --output ...).
# Quarto neither renders nor copies a folder whose name starts with _.
PROJECT_PACKAGE='_ctm-stack-native'
spec=importlib.util.spec_from_file_location('_ctm_owned_maxima_compiler',HERE/'native/compiler.py')
compiler=importlib.util.module_from_spec(spec);spec.loader.exec_module(compiler)


def accepted_overmarks(value):
    """The answers that a card accepts to score full marks through an answer test: `[ans1=0, ans1=1]` (the answers that the build probes are 0 and 1)."""
    text=str(value).strip()
    if text.lower()=='false':return []
    items=[item.strip() for item in (text[1:-1] if text.startswith('[') and text.endswith(']') else text).split(',') if item.strip()]
    if not items or not all(re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*=[01]',item) for item in items):
        raise VariantError('accept-overmark names the answers that may score full marks: a list of input=answer with the answer 0 or 1, e.g. `accept-overmark: [ans1=0, ans1=1]`'
            +(' (the value true accepts nothing in particular: name the answers)' if text.lower()=='true' else ''))
    return sorted(set(items))


class NativeBackend:
    id='maxima'
    supports_authored_tests=True

    def __init__(self, *, runtime_root=None, checker_folder=None, cache=None, project_root=None, language=None):
        self.language=language
        self.project_root=Path(project_root or os.getcwd()).resolve()
        runtime_root=runtime_root or os.environ.get('CTM_STACK_NATIVE_PACKAGE')
        if not runtime_root:
            candidates=[self.project_root/PROJECT_PACKAGE,HERE/'native/runtime-v4']
            runtime_root=next((p for p in candidates if (p/'package.json').is_file()),candidates[0])
        self.runtime_root=Path(runtime_root).resolve()
        self.checker_folder=Path(checker_folder or os.environ.get('CTM_CHECKERS_FOLDER',HERE.parent/'ctm-checkers')).resolve()
        self.cache=cache
        self.child=None;self.sequence=0;self.records={}

    def __enter__(self):
        return self

    def __exit__(self,*args):
        self.close()

    def close(self):
        child=self.child;self.child=None
        if child is not None:
            try:
                child.stdin.close();child.wait(timeout=5)
            except (BrokenPipeError,subprocess.TimeoutExpired):
                child.kill();child.wait()
            finally:
                child.stdout.close()
        if hasattr(self,'temporary'):
            self.temporary.cleanup();del self.temporary
        if hasattr(self,'errors'):
            self.errors.close();del self.errors

    def require_package(self):
        if (self.runtime_root/'package.json').is_file():return
        def shown(path):
            try:relative=os.path.relpath(path,self.project_root)
            except ValueError:return path.as_posix()   # another Windows drive
            return path.as_posix() if relative.startswith('..') else Path(relative).as_posix()
        command=f'python {shown(HERE/"stage-native.py")} --download --output {PROJECT_PACKAGE}'
        named=os.environ.get('CTM_STACK_NATIVE_PACKAGE')
        raise VariantError('Stage the owned runtime-v4 package for cas: maxima'
            +(f' (CTM_STACK_NATIVE_PACKAGE names {named}, which holds none)' if named else '')
            +f': run `{command}` in the project folder, or set CTM_STACK_NATIVE_PACKAGE to a staged package;'
            ' or build with SymPy: `stack: cas: sympy` in the project or page settings (`#| cas: sympy` for one card)')

    def load_question(self,source,question_name,options,*,authored_tests=None):
        self.require_package()
        tests=authored_tests
        if tests is None and 'tests' in options:
            from ctm_checkers.math_exercise.authored import _tests
            tests=_tests(options['tests'])
        self.files={}
        question,self.source_hash=compiler.model(source,question_name,checker=options.get('checker'),
            checker_value=float(options.get('checker-value',1)),tests=tests,files_out=self.files)
        # `#| accept-overmark: [ans1=0, ans1=1]` on the card: these answers may score full marks through an answer test (a question that is a demonstration of a
        # binding and grades nothing). The question stays as written; the build records the answers. Only the answers that are named are accepted.
        if 'accept-overmark' in options:
            accepted=accepted_overmarks(options['accept-overmark'])
            # an answer of an input that the question does not have would never be probed: the option names nothing, and the card says so
            inputs={item['name'] for item in question.get('inputs',[])}
            unknown=sorted({item.split('=')[0] for item in accepted}-inputs)
            if unknown:
                raise VariantError('accept-overmark names '+', '.join(unknown)+', which '+('is not an input' if len(unknown)==1 else 'are not inputs')+' of the question (its inputs: '+(', '.join(sorted(inputs)) or 'none')+')')
            question['accept_overmark']=accepted
        self.source_question=question
        self._open(question)
        return question

    def _open(self,question):
        if self.child is not None:
            return
        self.require_package()
        import zipfile
        wheel,wheel_hash=compiler.checker_part(self.checker_folder)
        self.temporary=tempfile.TemporaryDirectory(prefix='ctm-native-admission-')
        with zipfile.ZipFile(wheel) as bundle:
            for filename in ['admission.js','admission-data.json']:
                Path(self.temporary.name,filename).write_bytes(bundle.read('ctm_checkers/stack/'+filename))
        self.errors=tempfile.TemporaryFile()
        try:
            self.child=subprocess.Popen([os.environ.get('CTM_STACK_NODE','node'),str(HERE/'native/compile-question.mjs'),'--server'],
                # Stay in the component supervisor's process group so its
                # aggregate deadline also retires this Node/Wasm descendant.
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.errors)
        except FileNotFoundError as error:
            self.close();raise VariantError('Native author builds require Node 22 or 24 (CTM_STACK_NODE)') from error
        self.messages=queue.Queue(maxsize=1)
        child=self.child
        def read():
            while True:
                line=child.stdout.readline(16*1024*1024+1)
                self.messages.put(line)
                if not line or len(line)>16*1024*1024:
                    return
        self.reader=threading.Thread(target=read,daemon=True);self.reader.start()
        compiled=compiler.compile_model(question,self.runtime_root,language=self.language)
        descriptor=json.loads((self.checker_folder/'checkers.json').read_text())
        base=(self.checker_folder/descriptor['wheel']).resolve()
        if not base.is_relative_to(self.checker_folder) or compiler.sha(base.read_bytes())!=descriptor['sha256']:
            raise VariantError('Checker wheel differs from its canonical descriptor')
        reply=self._call({'request':dict(schema=1,question=question,compiled=compiled,sourceSha256=self.source_hash,
            runtimeRoot=str(self.runtime_root),admissionRoot=self.temporary.name,checkerWheelSha256=wheel_hash,
            python={'executable':sys.executable,'paths':[str(base),str(wheel)],
                    'baseWheelSha256':descriptor['sha256'],'version':list(sys.version_info[:3])},
            cache=str(self.cache) if self.cache else None)},timeout=180)
        self.prepared_question=reply['question'];self.identity=reply['identity']
        try:
            compiler.check_host_sympy(self.identity.get('python'),sys.executable)
        except ValueError as error:
            self.close();raise VariantError(str(error)) from error

    def _call(self,message,timeout):
        self.sequence+=1;message=dict(message,id=self.sequence)
        try:
            self.child.stdin.write((json.dumps(message)+'\n').encode());self.child.stdin.flush()
            raw=self.messages.get(timeout=timeout)
        except (BrokenPipeError,queue.Empty) as error:
            self.close();raise VariantError('Native compiler stopped or exceeded its supervised deadline') from error
        if not raw:
            self.errors.seek(0);diagnostic=self.errors.read(8000).decode(errors='replace')
            raise VariantError(diagnostic or 'Native compiler exited without a response')
        if len(raw)>16*1024*1024:
            raise VariantError('Native compiler output exceeds 16 MiB')
        reply=json.loads(raw)
        if reply.get('id')!=self.sequence:
            raise VariantError('Malformed or stale native compiler response')
        if reply.get('ok') is not True:
            raise VariantError(str(reply.get('error',{}).get('message','Native compilation failed')))
        return reply

    def seed_record(self,question,seed,timeout=30,*,identity=None):
        if question!=self.source_question:raise VariantError('Native compiler question changed during resolution')
        if type(seed) is not int or not 1<=seed<=2147483647:raise VariantError('Invalid native seed')
        key=(seed,json.dumps(identity,sort_keys=True))
        if key not in self.records:
            deadline=time.monotonic()+timeout
            remaining=lambda:max(.01,deadline-time.monotonic())
            prepared=self._call({'type':'prepare-seed','seed':seed},remaining())['record']
            draft=self._candidate(question,prepared)
            assigned=identity or dict(n=None,id=draft['id'],hash=draft['hash'])
            if assigned.get('id')!=draft['id'] or assigned.get('hash')!=draft['hash']:
                raise VariantError('Assigned native candidate identity is stale')
            row=self._call({'type':'seed','seed':seed,'identity':assigned},remaining())['record']
            if self._candidate(question,row)['hash']!=draft['hash']:
                raise VariantError('Native preparation changed before candidate tests')
            if question.get('authored_tests'):
                row['tests']['authored']=copy.deepcopy(row['tests']['qtests']['authored'])
            self.records[key]=row
            for message in row.get('warnings',[]):
                print('ctm-stack: warning: seed='+str(seed)+': '+message,file=sys.stderr)
        return self._candidate(question,self.records[key])

    def _candidate(self,question,row):
        seed=row['seed'];plan=row['plan']
        grading={k:copy.deepcopy(v) for k,v in question.items() if k not in {
            'name','variables','questiontext','generalfeedback','specificfeedback','questionnote','deployedseeds','inputs','prts','qtests','authored_tests','native_test_inputs','accept_overmark'}}
        grading.update(component='ctm-stack',backend='maxima',stackRevision=self.prepared_question['native']['stackRevision'],
            runtimeHash=self.identity['packageHash'],compilerHash=self.identity['compilerHash'],admissionWheelHash=self.identity['checkerWheelSha256'])
        if self.prepared_question['native']['pythonGrading']:grading['python']=self.identity['python']
        # A custom checker may read any variable, including via iteration.
        # The display snapshot alone is outside the approval content hash.
        if question.get('checker') and plan['env']:
            grading['checkerVariables']=[[key, value] for key, value in plan['env'].items()]
        grading['inputs']=[]
        for inp in question['inputs']:
            item={k:copy.deepcopy(v) for k,v in inp.items() if k not in {'boxsize','syntaxhint','showvalidation'}}
            item['teacher']=plan['teachers'][inp['name']]['source'];grading['inputs'].append(item)
        grading['prts']=[]
        for prt in question['prts']:
            item={k:copy.deepcopy(v) for k,v in prt.items() if k not in {'nodes','feedbackvariables'}};item['nodes']=[]
            for node in prt['nodes']:
                resolved=copy.deepcopy(node);resolved.update(plan['approval']['grading'][prt['name']][node['name']])
                for branch in ['true','false']:
                    resolved[branch].pop('feedback',None)
                item['nodes'].append(resolved)
            grading['prts'].append(item)
        note=html.unescape(re.sub('<[^>]*>','',plan.get('questionnote_html',''))).strip()
        teacher={k:v['source'] for k,v in plan['teachers'].items()}
        return candidate('seed='+str(seed),snapshot(plan['approval']['math'],teacher,grading,plan['env']),note=note,
            data={'backend':'maxima','plan':copy.deepcopy(plan),'teacherInputs':row.get('teacherInputs',{})},tests=copy.deepcopy(row.get('tests',{})))

    def propose(self,question,count=25,*,start=1,retained=(),attempt_limit=5000,elapsed_limit=120,resolve_seed=None):
        deadline=time.monotonic()+elapsed_limit;records=[];skipped=[]
        notes={r['note'] for r in retained};known={r['id'] for r in retained}
        resolve_seed=resolve_seed or self.seed_record
        random=self.prepared_question['native']['compiled']['variables']['random']
        seed=start-1
        if notes and ('{@' not in question['questionnote'] and '{#' not in question['questionnote'] and '[[' not in question['questionnote']):
            return {'records':[],'skipped':[],'nextSeed':start}
        # The XML's deployed seeds (Moodle's own) come first, in XML order: `stack_randseed(seed)` is
        # the step STACK itself takes, and runtime-v4 draws the same variant for it (tests/native/deployed-seeds.py).
        # The owned sequence 1, 2, 3, ... follows, and carries on from the largest owned seed retained: the
        # caller's `start` follows the largest retained seed of any kind, which would jump to a deployed one.
        deployed=[]
        if random:
            for value in question.get('deployedseeds',[]):
                if type(value) is int and 1<=value<=2147483647 and value not in deployed:deployed.append(value)
        owned=[int(i[5:]) for i in known if i.startswith('seed=') and i[5:].isdigit() and int(i[5:]) not in deployed]
        first=max(owned,default=0)+1 if deployed else start
        tried=set();following=first;failed=[]
        for seed,is_owned in [*((d,False) for d in deployed),*((n,True) for n in range(first,first+attempt_limit))]:
            if time.monotonic()>deadline:
                raise VariantError('Native STACK variant generation exceeded its aggregate budget')
            if is_owned:following=seed+1
            if 'seed='+str(seed) in known or seed in tried:
                continue
            tried.add(seed)
            try:row=resolve_seed(question,seed)
            except VariantError as error:
                # A Moodle seed whose XML tests (or teacher vector) fail here is skipped and said so; the
                # owned sequence still raises, as before. Only that seed's own diagnostic is skipped, not a
                # stopped or timed-out compiler.
                if is_owned or not str(error).startswith('seed='+str(seed)+':'):raise
                failed.append(error)
                skipped.append({'id':'seed='+str(seed),'reason':'deployed seed skipped: '+str(error)[:300]})
                continue
            if row['note'] in notes:
                skipped.append({'id':row['id'],'reason':'repeated question note'})
            else:
                records.append(row);notes.add(row['note'])
            if len(records)==count or not random or not any(token in question['questionnote'] for token in ['{@','{#','[[']):
                break
        if failed and not records:raise failed[0]
        # The next owned seed, whether the batch ended on a deployed seed or an owned one.
        return {'records':records,'skipped':skipped,'nextSeed':following}

    def card_data(self,question,records,entries,*,identifier,review=False,identity_verifier=None):
        rows=classify(entries,records)['entries'];by_id={r['candidate']['id']:r for r in rows if r['candidate'] is not None}
        variants=[]
        for record in records:
            row=by_id.get(record['id']);approved=row is not None and row['state'] in ('current','moved') and row['entry']['status']=='approved'
            plan=copy.deepcopy(record['data']['plan'])
            if self.prepared_question['native']['python']:
                identity=dict(n=row['entry']['n'] if approved else None,id=record['id'],hash=record['hash'])
                plan.update(identity)
                verified=identity_verifier(question,plan['seed'],identity) if identity_verifier else self.seed_record(question,plan['seed'],identity=identity)
                if verified['hash']!=record['hash'] or verified['data']['plan']!=plan:
                    raise VariantError('Assigned native checker identity changed its frozen candidate')
            variants.append({'n':row['entry']['n'] if approved else None,'id':record['id'],'hash':record['hash'],
                'proposal':not approved,'reviewKey':digest([record['id'],record['hash']]),
                'display':{k:v for k,v in plan.items() if k.endswith('_html') or k=='question_places'},'plan':plan})
        return {'version':2,'id':identifier,'common':{'inputs':question['inputs'],'qtests':question['qtests'],
                **({'boards':True} if self.prepared_question['native']['compiled'].get('boards') else {}),
                'checker':{'source':question['checker'],'value':question.get('checker_value',1)} if question.get('checker') else None},
            'backend':{'id':'maxima','planSchema':1,'stackRevision':self.prepared_question['native']['stackRevision'],
                'runtimeHash':self.identity['packageHash'],'question':self.prepared_question},'variants':variants,'review':review}

    def file_resources(self):
        """The files embedded in the question, decoded into the project's build folder (.quarto/ctm-stack-files),
        as {'root', 'files'}; None for a question without files. A file's name holds the first 8 hex digits
        of its content hash, so the folder never serves stale content."""
        files=getattr(self,'files',None)
        if not files:return None
        root=self.project_root/'.quarto'/'ctm-stack-files'
        root.mkdir(parents=True,exist_ok=True)
        for name,data in files.items():
            if not re.fullmatch(r'[0-9a-f]{8}-[A-Za-z0-9._-]+',name):raise VariantError('Unsafe question file name')
            target=root/name
            if not target.is_file() or target.read_bytes()!=data:target.write_bytes(data)
        names=sorted(files)
        # A script that tells the card where each file is served (next to this script), one per question.
        tag=compiler.sha('\n'.join(names).encode())[:12]
        script=root/('files-'+tag+'.js')
        body=('// Files embedded in a question: published names and their URLs (generated by ctm-stack).\n'
              '(function(r){var f=r.CTMStackFiles=r.CTMStackFiles||{},b=document.currentScript.src;\n'
              +''.join('f[%s]=new URL(%s,b).href;\n'%((json.dumps(n),)*2) for n in names)+'})(globalThis);\n')
        if not script.is_file() or script.read_text()!=body:script.write_text(body)
        return {'root':str(root),'files':names,'script':script.name,'tag':tag}

    def runtime_resources(self):
        spec=json.loads((self.runtime_root/'package.json').read_text())
        notices=[]
        for name in ('LICENSES','BUILD-NOTICES.md','SITE-NOTICES-context.md','SOURCE-OFFER.txt'):
            source=self.runtime_root/name
            if source.is_file():notices.append(name)
            elif source.is_dir():
                notices.extend(p.relative_to(self.runtime_root).as_posix() for p in sorted(source.rglob('*')) if p.is_file())
        return {'root':str(self.runtime_root),'packageHash':self.identity['packageHash'],
            'files':['package.json']+['runtime/'+r['path'] for r in spec['runtimeAssets']]+['stack/'+r['path'] for r in spec['stackFiles']]+notices}
