"""Native question build frontend: structural XML + Node compiler + runtime-v3.

No SymPy expression evaluation, browser or authored grading fallback runs here.
The caller supplies installed checker wheels and staged, verified owned assets.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import zipfile
import importlib.util
import sys
import ast

HERE = Path(__file__).resolve().parent
STACK = json.loads((HERE/'stack-pin.json').read_text())['revision']


def sha(body):
    return hashlib.sha256(body).hexdigest()


def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True)


# Files embedded in a Moodle XML question (<file name= path="/" encoding="base64">), referred to in the
# texts as @@PLUGINFILE@@/name. Only the types below are decoded; nothing is fetched from a network.
FILE_TYPES={'png':'image/png','jpg':'image/jpeg','jpeg':'image/jpeg','gif':'image/gif','webp':'image/webp','bmp':'image/bmp',
    'svg':'image/svg+xml','mp3':'audio/mpeg','wav':'audio/wav','ogg':'audio/ogg','oga':'audio/ogg','m4a':'audio/mp4',
    'mp4':'video/mp4','webm':'video/webm','ogv':'video/ogg'}
FILE_MAGIC={'png':[b'\x89PNG\r\n\x1a\n'],'jpg':[b'\xff\xd8\xff'],'jpeg':[b'\xff\xd8\xff'],'gif':[b'GIF87a',b'GIF89a'],'bmp':[b'BM'],
    'webp':[b'RIFF'],'wav':[b'RIFF'],'ogg':[b'OggS'],'oga':[b'OggS'],'ogv':[b'OggS'],'mp3':[b'ID3',b'\xff\xfb',b'\xff\xf3',b'\xff\xf2']}
FILE_LIMIT=2*1024*1024
FILES_LIMIT=8*1024*1024
FILE_PLACEHOLDER='ctm-stack-file:'


SVG_NS = 'http://www.w3.org/2000/svg'
# Static SVG only: shapes, text, paint servers, clipping, filters, animation of presentation attributes.
SVG_ELEMENTS = frozenset("""svg g defs symbol use path rect circle ellipse line polyline polygon text tspan textPath title desc metadata
    linearGradient radialGradient stop pattern clipPath mask marker image switch view a style
    filter feBlend feColorMatrix feComponentTransfer feComposite feConvolveMatrix feDiffuseLighting feDisplacementMap
    feDistantLight feDropShadow feFlood feFuncA feFuncB feFuncG feFuncR feGaussianBlur feImage feMerge feMergeNode
    feMorphology feOffset fePointLight feSpecularLighting feSpotLight feTile feTurbulence
    animate set animateTransform animateMotion mpath""".split())
# Editor and licence metadata (Inkscape, RDF, Dublin Core, Creative Commons): inert, and only scanned for script URLs.
SVG_INERT_NAMESPACES = frozenset((
    'http://www.inkscape.org/namespaces/inkscape', 'http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd',
    'http://www.w3.org/1999/02/22-rdf-syntax-ns#', 'http://purl.org/dc/elements/1.1/', 'http://creativecommons.org/ns#',
    'http://web.resource.org/cc/', 'http://purl.org/dc/terms/', 'http://www.w3.org/2000/xmlns/'))
SVG_LINKS = ('href', 'src')
SVG_ANIMATIONS = frozenset(('animate', 'set', 'animateTransform', 'animateMotion'))


def svg_problem(data):
    """Why an SVG file cannot be published as it is, or '': the file is parsed as XML and every element and
    attribute is checked, after the parser has decoded entities and namespace prefixes. Allowed: the static
    SVG elements above, in the SVG namespace; no script, foreignObject or other embedded document; no
    attribute that names an event; links only to a fragment (#id) or an image data URL (an `a` may also link
    to http or https); no animation of an event attribute or a link; styles without imports or external URLs."""
    from xml.etree import ElementTree as ET
    lowered = data.lower()
    if b'<!entity' in lowered or b'<?xml-stylesheet' in lowered:
        return 'entity declarations and style sheet instructions are not supported'
    try:
        root = ET.fromstring(data)
    except ET.ParseError as error:
        return 'not well-formed XML: ' + str(error)

    def clean(value):
        return re.sub(r'[\x00-\x20\x7f]+', '', value).lower()

    def style_problem(text):
        text = clean(text)
        if re.search(r'@import|javascript:|expression\(|behavior:|-moz-binding', text):
            return 'a style that imports or runs something'
        if re.search(r'url\(["\']?(?!#|data:image/(png|jpeg|gif|webp)[;,])', text):
            return 'a style with an external URL'
        return ''
    for item in root.iter():
        if not isinstance(item.tag, str):
            return 'a comment or processing instruction inside the file'
        namespace, local = item.tag[1:].split('}', 1) if item.tag.startswith('{') else ('', item.tag)
        if namespace in SVG_INERT_NAMESPACES:
            for key, value in item.attrib.items():
                if re.search(r'javascript:|vbscript:|data:text|data:application', clean(value)):
                    return 'a script URL in ' + key
            if re.search(r'javascript:|vbscript:', clean(item.text or '')):
                return 'a script URL in ' + local
            continue
        if namespace != SVG_NS:
            return 'the element ' + item.tag + ' is not in the SVG namespace'
        if local not in SVG_ELEMENTS:
            return 'the element <' + local + '> is not supported'
        if local == 'style':
            problem = style_problem(item.text or '')
            if problem:
                return problem
        for key, value in item.attrib.items():
            # An attribute of another namespace (editor data) does nothing in a browser; its name and value are still checked.
            attribute = key.split('}', 1)[1] if key.startswith('{') else key
            lower = attribute.lower()
            if lower.startswith('on'):
                return 'the event attribute ' + attribute
            if re.search(r'javascript:|vbscript:|data:text|data:application', clean(value)):
                return 'a script URL in ' + attribute
            if lower == 'style':
                problem = style_problem(value)
                if problem:
                    return problem
            if lower in SVG_LINKS:
                target = clean(value)
                if not (target.startswith('#') or re.match(r'data:image/(png|jpeg|gif|webp)[;,]', target)
                        or (local == 'a' and re.match(r'https?://', target))):
                    return 'a link in ' + attribute + ' that is not a fragment or an image'
            if local in SVG_ANIMATIONS and lower == 'attributename':
                target = clean(value).rpartition(':')[2]
                if target.startswith('on') or target in SVG_LINKS:
                    return 'an animation of ' + value
    return ''


def question_files(element, question_name):
    """The files embedded in a <question>: {published name: (original name, bytes, type)}.

    Stops the build for an unsafe name, a type Moodle does not serve as an image or media file, a
    size over the limit, or data that is not base64 or does not look like its type."""
    import base64
    import binascii
    from xml.etree import ElementTree as ET
    from ctm_checkers.stack.importer import UnsupportedQuestion
    found={};total=0
    for item in element.iter('file'):
        name=(item.get('name') or '').strip()
        where='file['+name+']'
        def refuse(reason):
            raise UnsupportedQuestion(question_name,where,reason)
        if item.get('encoding','base64')!='base64':refuse('only base64 files are supported')
        if item.get('path','/') not in ('/',''):refuse('files in folders are not supported (path '+repr(item.get('path'))+')')
        # The name is only a label: the file is published under a name of letters, digits, dot, dash and underscore.
        if not name or len(name)>255 or re.search(r'[\x00-\x1f\x7f/\\]',name) or name in ('.','..'):
            refuse('unsafe file name '+repr(name)+' (no path separators or control characters)')
        extension=name.rsplit('.',1)[-1].lower() if '.' in name else ''
        if extension not in FILE_TYPES:refuse('file type .'+extension+' is not supported (images and audio/video that Moodle serves: '+', '.join(sorted(FILE_TYPES))+')')
        try:data=base64.b64decode(''.join((item.text or '').split()),validate=True)
        except (binascii.Error,ValueError):refuse('the file data is not valid base64')
        if len(data)>FILE_LIMIT:refuse('the file is larger than '+str(FILE_LIMIT//1024//1024)+' MiB')
        total+=len(data)
        if total>FILES_LIMIT:refuse('the question files are larger than '+str(FILES_LIMIT//1024//1024)+' MiB together')
        magic=FILE_MAGIC.get(extension)
        if magic and not any(data.startswith(m) for m in magic):refuse('the data does not look like a '+extension+' file')
        if extension=='webp' and data[8:12]!=b'WEBP' or extension=='wav' and data[8:12]!=b'WAVE':refuse('the data does not look like a '+extension+' file')
        if extension=='svg':
            problem=svg_problem(data)
            if problem:refuse('the SVG file is not plain SVG ('+problem+')')
        if name in found and found[name][1]!=data:
            refuse('two files of this name have different contents')
        published=hashlib.sha256(data).hexdigest()[:8]+'-'+re.sub(r'\.{2,}','.',re.sub(r'[^A-Za-z0-9._-]','_',name))[-100:]
        found[name]=(published,data,FILE_TYPES[extension])
    return found


def rewrite_files(value, files, question_name):
    """Replace @@PLUGINFILE@@/name by the published placeholder in every text of the model."""
    from urllib.parse import unquote
    from ctm_checkers.stack.importer import UnsupportedQuestion
    def one(match):
        name=unquote(match.group(1))
        if name not in files:
            raise UnsupportedQuestion(question_name,'@@PLUGINFILE@@/'+name,'the text refers to a file that the question does not hold')
        return FILE_PLACEHOLDER+files[name][0]
    if isinstance(value,str):return re.sub(r'@@PLUGINFILE@@/([^"\'\s<>)?#]+)',one,value)
    if isinstance(value,list):return [rewrite_files(v,files,question_name) for v in value]
    if isinstance(value,dict):return {k:rewrite_files(v,files,question_name) for k,v in value.items()}
    return value


def model(source, question_name, *, checker=None, checker_value=1, tests=None, files_out=None):
    # This importer is structural; its package root is deliberately lazy.
    from ctm_checkers.stack.importer import import_xml, UnsupportedQuestion
    from xml.etree import ElementTree as ET
    raw = Path(source).read_bytes()
    if len(raw)>8*1024*1024:
        raise ValueError('Native question XML exceeds 8 MiB')
    tree = ET.fromstring(raw)
    selected = [q for q in tree.findall('question') if q.get('type')=='stack' and q.findtext('name/text')==question_name]
    if len(selected)!=1:
        raise ValueError('STACK XML must contain exactly one selected question')
    # STACK `string` inputs carry text that is not a mathematical expression
    # (for example the JSON a board stores). The structural importer knows
    # algebraic inputs only: import those as algebraic and restore the type.
    strings=set()
    for element in selected[0].findall('input'):
        kind=element.find('type')
        if kind is not None and (kind.text or '').strip()=='string':
            strings.add((element.findtext('name') or '').strip());kind.text='algebraic'
    # native=True: the importer reads every question option of STACK (applied by the engine before
    # each CAS session), syntaxattribute 1, showvalidation 2 and the input options hideanswer and
    # allowempty. hideanswer only hides the model answer; this card never shows one, so it needs no effect.
    question = import_xml('<quiz>'+ET.tostring(selected[0],encoding='unicode')+'</quiz>',
                          checker=checker,checker_value=checker_value,tests=tests,native=True)[0]
    from ctm_checkers.stack.forbidden import expand_forbidden_words, unsafe_allowed_words
    from ctm_checkers.stack.unsafe_words import is_unsafe_word
    # texput_decimal and texput_scientificnotation change STACK's TeX of floats through a Lisp-level hook
    # (?texnumformat). A stock Maxima that loads the STACK library writes 1{,}5 for decimals ',', the owned
    # runtime-v3 still writes 1.5 (tests/native/test_options_oracle.py), so these two options would differ silently.
    for option in ('decimals','scientificnotation'):
        if option in question.get('options',{}):
            raise UnsupportedQuestion(question_name,'question/'+option,
                'the question option '+option+' is '+repr(question['options'][option])+'; the owned Maxima runtime does not apply it to the TeX '
                'of numbers as STACK does, so the native engine does not support it yet (use cas: sympy only if its engine supports the option)')
    files=question_files(selected[0],question_name)
    if files:
        question=rewrite_files(question,files,question_name)
        question['files']=[{'name':name,'published':published,'type':kind,'sha256':hashlib.sha256(data).hexdigest(),'size':len(data)}
            for name,(published,data,kind) in sorted(files.items())]
        if files_out is not None:files_out.update({published:data for published,data,kind in files.values()})
    elif any('@@PLUGINFILE@@' in str(v) for v in question.values()) or '@@PLUGINFILE@@' in json.dumps(question):
        raise UnsupportedQuestion(question_name,'@@PLUGINFILE@@','the text refers to a file that the question does not hold')
    for item in question['inputs']:
        if item['name'] in strings:item['type']='string'
        # The identifiers the forbidden words stand for, exactly as STACK expands them (cassecurity list_to_map).
        item['forbiddenWords']=expand_forbidden_words(item['forbidwords'])
        # The allowed words are read by the same list_to_map (stack_cas_security::set_allowedwords); the key stays out of a model without them.
        if item.get('allowwords'):
            unsafe=unsafe_allowed_words(item['allowwords'])
            if unsafe:raise UnsupportedQuestion(question_name,'input['+item['name']+']/allowwords',
                'the allowed word '+repr(unsafe[0])+' is not supported: it names a function or a variable that the native engine never runs')
            item['allowedWords']=[word for word in expand_forbidden_words(item['allowwords']) if not is_unsafe_word(word)]
        if item.get('inputoptions',{}).get('allowempty') and item['type'] not in ('string','freetext','notes','dropdown','checkbox','radio','boolean','parsons'):
            raise UnsupportedQuestion(question_name,'input['+item['name']+']/options',
                'the input option allowempty is supported on string, free text, notes and choice inputs only: the native engine does not yet read an empty '
                +item['type']+' answer as a value (STACK reads it as EMPTYANSWER)')
    if tests is not None:
        if not isinstance(tests,list) or not tests or len(tests)>100:raise ValueError('Native tests require 1–100 declarative cases')
        names=[item['name'] for item in question['inputs']]
        prepared=[]
        for case in tests:
            values=case.get('answers') if isinstance(case,dict) else None
            if isinstance(values,list):
                if len(values)!=len(names):raise ValueError('Native test answer count differs from inputs')
                values=dict(zip(names,values))
            if not isinstance(values,dict) or set(values)!=set(names):raise ValueError('Native tests require answers keyed by every input')
            row={}
            for key,value in values.items():
                if value is None or isinstance(value,bool):raise ValueError('Native test answers require expressions or raw text')
                text=str(value)
                if text.strip().startswith('raw('):
                    parsed=ast.parse(text,mode='eval').body
                    if not(isinstance(parsed,ast.Call) and isinstance(parsed.func,ast.Name) and parsed.func.id=='raw'
                        and len(parsed.args)==1 and not parsed.keywords and isinstance(parsed.args[0],ast.Constant)
                        and isinstance(parsed.args[0].value,str)):raise ValueError('raw() requires one literal string')
                    row[key]={'raw':parsed.args[0].value}
                else:row[key]={'expression':text}
            prepared.append(row)
        question['native_test_inputs']=prepared
    if len(question['inputs'])>32 or len(question['prts'])>32 or sum(len(p['nodes']) for p in question['prts'])>256:
        raise UnsupportedQuestion(question_name,'native plan','Question exceeds native structural bounds')
    texts = [question.get(k,'') for k in ['questiontext','generalfeedback','specificfeedback','questionnote']]
    texts += [n[b]['feedback'] for p in question['prts'] for n in p['nodes'] for b in ['true','false']]
    for text in texts:
        blocks = re.findall(r'\[\[\s*/?\s*([A-Za-z][\w-]*)(?=[:\s/\]])',text)
        unsupported = set(blocks)-{'input','validation','feedback','if','elif','else','comment','escape','jsxgraph','parsons','facts','lang','todo','hint'}
        if unsupported:
            raise UnsupportedQuestion(question_name,'CASText','Unsupported native block(s): '+', '.join(sorted(unsupported)))
    return question, sha(raw)


def checker_part(folder):
    folder = Path(folder).resolve()
    descriptor = json.loads((folder/'checkers.json').read_text())
    part = descriptor['parts']['stack']; wheel = (folder/part['wheel']).resolve()
    if not wheel.is_relative_to(folder) or sha(wheel.read_bytes())!=part['sha256']:
        raise ValueError('STACK wheel differs from its canonical descriptor')
    return wheel, part['sha256']


def pyodide_sympy(libs=None):
    """ctm-libs' record of its Pyodide's SymPy, {pyodide, sympy, path}, or None.

    The ctm-libs installed beside this component is the runtime the page loads;
    CTM_LIBS_EXTENSION (component development builds) comes after it. A ctm-libs
    that predates the record (runtime/pyodide-sympy.json) gives None.
    """
    extensions = next((path for path in HERE.parents if path.name == '_extensions'), None)
    candidates = [libs] if libs else [HERE.parent.parent/'ctm-libs']
    if not libs and extensions is not None:
        candidates += [extensions/'ctm-libs', *sorted(extensions.glob('*/ctm-libs'))]
    if not libs and os.environ.get('CTM_LIBS_EXTENSION'):
        candidates.append(Path(os.environ['CTM_LIBS_EXTENSION']))
    for folder in dict.fromkeys(Path(c) for c in candidates):
        path = folder/'runtime/pyodide-sympy.json'
        if path.is_file():
            record = json.loads(path.read_text())
            if not (isinstance(record.get('pyodide'), str) and isinstance(record.get('sympy'), str)):
                raise ValueError(f'{path} records no Pyodide and SymPy versions')
            return {'pyodide': record['pyodide'], 'sympy': record['sympy'], 'path': str(path)}
    return None


def check_host_sympy(python, executable, libs=None):
    """Stop a Python build whose host SymPy the learner's browser would refuse.

    `python` is the checker identity (its sympyVersion is the host's). The
    browser compares its Pyodide SymPy with the recorded one and fails closed
    (python-checker-identity); this reports the same mismatch at build time.
    """
    record = pyodide_sympy(libs)
    host = (python or {}).get('sympyVersion')
    if record is None or host is None or host == record['sympy']:
        return
    raise ValueError(
        f"Host SymPy {host} differs from SymPy {record['sympy']}, which ctm-libs' Pyodide {record['pyodide']} "
        f"runs in the browser ({record['path']}). Learners' browsers would refuse this PythonChecker question "
        f"(python-checker-identity). Install the pinned version in the build's Python: "
        f"\"{executable}\" -m pip install 'sympy=={record['sympy']}'")


INCLUDE_CALL=re.compile(r'stack_include_contrib\(\s*"([^"\\]{1,80})"\s*\)')


def contrib_files(question, runtime_root=None):
    """The files of STACK's contributed code that the question includes (stack_include_contrib("file.mac")): {name: text}.

    STACK puts the statements of the file where the call stands. The files are the ones of the STACK source that the runtime package
    holds, checked against the hashes of stack-files.json; a name that is not one of them is left out and the compiler refuses the
    call by name. Test files and files of other folders than contrib/ and contrib/proofsamples/ are not included."""
    names=set()
    for text in [question.get('variables') or '']+[p.get('feedbackvariables') or '' for p in question.get('prts',[])]:
        names.update(INCLUDE_CALL.findall(text))
    if not names:return {}
    root=Path(runtime_root or os.environ.get('CTM_STACK_NATIVE_PACKAGE') or '')
    index={f['path']:f for f in json.loads((HERE/'stack-files.json').read_text())['files']}
    found={}
    for name in sorted(names):
        path='stack/maxima/contrib/'+name
        if not re.fullmatch(r'[A-Za-z0-9_]+(?:/[A-Za-z0-9_-]+)?\.mac',name) or name.endswith('_test.mac') or path not in index:continue
        record=index[path]
        file=root/'stack'/path
        if not file.is_file():
            raise ValueError('stack_include_contrib("'+name+'"): the runtime package at '+str(root)+' does not hold the file of STACK')
        data=file.read_bytes()
        if len(data)>65536 or len(data)!=record['bytes'] or sha(data)!=record['sha256']:
            raise ValueError('stack_include_contrib("'+name+'"): the file differs from the STACK source of the runtime package')
        found[name]=data.decode('utf-8')
    return found


def compile_model(question, runtime_root=None):
    """Parse with upstream JS grammar actions; emit the PRTs in Python."""
    result=subprocess.run([os.environ.get('CTM_STACK_NODE','node'),'--max-old-space-size=256',
        str(HERE/'compile-question.mjs'),'--compile-ir'],input=json.dumps({'question':question,'includes':contrib_files(question,runtime_root)}),
        capture_output=True,text=True,timeout=30)
    if result.returncode:
        raise ValueError(result.stderr[-8000:] or 'Native author parsing failed')
    if len(result.stdout)>16*1024*1024:
        raise ValueError('Native compiler IR exceeds 16 MiB')
    filename=HERE/'prt_compiler.py'
    module_name='_ctm_owned_prt_'+sha(filename.read_bytes())[:16]
    if module_name not in sys.modules:
        spec=importlib.util.spec_from_file_location(module_name,filename)
        module=importlib.util.module_from_spec(spec);sys.modules[module_name]=module;spec.loader.exec_module(module)
    return sys.modules[module_name].compile_ir(question,json.loads(result.stdout))


def prepare_question(source, question_name, seeds, *, runtime_root, checker_folder, cache=None,
                     checker=None, checker_value=1, tests=None):
    seeds=list(seeds)
    if not 1<=len(seeds)<=100:raise ValueError('Expected 1–100 native seeds')
    # Reuse the same two-phase candidate/identity flow as the installed producer.
    spec=importlib.util.spec_from_file_location('_ctm_native_prepare_backend',HERE.parent/'ctm_stack_native.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    options={'checker':checker,'checker-value':checker_value} if checker else {}
    with module.NativeBackend(runtime_root=runtime_root,checker_folder=checker_folder,cache=cache) as backend:
        question=backend.load_question(source,question_name,options,authored_tests=tests)
        records=[]
        for seed in seeds:
            backend.seed_record(question,seed)
            records.append(backend.records[(seed,json.dumps(None))])
        return {'schema':1,'identity':backend.identity,'question':backend.prepared_question,'records':records}
