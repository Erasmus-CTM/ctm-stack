#!/usr/bin/env python3
"""STACK-owned bootstrap to the canonical native variants adapter."""
import sys
if __name__ == '__main__' and not sys.flags.isolated:
    import os
    os.execv(sys.executable,[sys.executable,'-I',__file__]+sys.argv[1:])
import hashlib,json,os,re
from pathlib import Path
HERE=Path(__file__).resolve().parent
INSTALL="Install CTM Assessment's native authoring distribution alongside ctm-checkers."

def _folders():
    paths = [HERE.parent / "ctm-checkers"]
    extensions = next((path for path in HERE.parents if path.name == "_extensions"), None)
    if extensions is not None:
        paths += [extensions / "ctm-checkers"] + sorted(extensions.glob("*/ctm-checkers"))
    return list(dict.fromkeys(paths))

def _verify_native(path):
    path = path.resolve()
    manifest = json.loads((path / "native.json").read_text(encoding="utf-8"))
    if manifest.get("version") != 1 or manifest.get("kind") != "native-authoring" or not isinstance(manifest.get("files"), dict):
        raise ValueError("invalid native authoring manifest")
    actual = set()
    for file in path.rglob("*"):
        if file.is_symlink():
            raise ValueError("native authoring source must not contain symlinks")
        if not file.is_file():
            continue
        name = file.relative_to(path).as_posix()
        if name == "native.json" or (file.suffix == ".pyc" and file.parent.name == "__pycache__"):
            continue
        if file.is_symlink() or file.resolve().is_relative_to(path) is False:
            raise ValueError("native authoring source must stay inside its installation")
        actual.add(name)
    if actual != set(manifest["files"]):
        raise ValueError("native authoring file set differs from its manifest")
    for name, expected in manifest["files"].items():
        file = path / name
        if not file.resolve().is_relative_to(path):
            raise ValueError("native authoring path escapes its installation")
        data = file.read_bytes()
        if expected != {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}:
            raise ValueError("native authoring source differs from its manifest: " + name)
    return path

def install_imports():
    """Resolve only explicit/canonical installations before trusted imports."""
    wheel = Path(os.environ["CTM_CHECKERS_WHEEL"]).resolve() if os.environ.get("CTM_CHECKERS_WHEEL") else None
    native = Path(os.environ["CTM_VARIANTS_NATIVE"]).resolve() if os.environ.get("CTM_VARIANTS_NATIVE") else None
    for folder in _folders():
        if not folder.is_dir():
            continue
        if wheel is None and (folder / "checkers.json").is_file():
            descriptor = json.loads((folder / "checkers.json").read_text(encoding="utf-8"))
            candidate = (folder / descriptor["wheel"]).resolve()
            if not candidate.is_relative_to(folder.resolve()):
                raise ValueError("checker wheel path escapes its installation")
            if candidate.is_file():
                wheel = candidate
        if native is None and (folder / "native-authoring" / "native.json").is_file():
            native = folder / "native-authoring"
    if wheel is None or not wheel.is_file() or native is None:
        raise ValueError(INSTALL)
    descriptor = json.loads((wheel.parent / "checkers.json").read_text(encoding="utf-8"))
    if ((wheel.parent / descriptor["wheel"]).resolve() != wheel
            or descriptor.get("sha256") != hashlib.sha256(wheel.read_bytes()).hexdigest()):
        raise ValueError("checker wheel differs from its canonical descriptor")
    native = _verify_native(native)
    part=descriptor['parts']['stack']
    stack=(wheel.parent/part['wheel']).resolve()
    if not stack.is_relative_to(wheel.parent) or hashlib.sha256(stack.read_bytes()).hexdigest()!=part['sha256']:
        raise ValueError('STACK wheel differs from its canonical descriptor')
    sys.path[:0] = [str(wheel),str(stack),str(native),str(HERE)]

def supervised(raw, *, timeout=300, worker_args=()):
    """Bound the whole request, including stalled input, bootstrap and teardown.

    raw=None passes the real stdin descriptor to the isolated worker, so reading
    a caller that never closes its pipe is covered by the same outer deadline.
    Byte requests remain available to component callers and focused contracts.
    """
    import signal
    import subprocess
    import tempfile
    import threading
    import time
    output_limit = 16 * 1024 * 1024
    deadline = time.monotonic() + timeout
    reason = []

    def kill(child):
        if os.name != "nt":
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass  # Child exited between the deadline and group cleanup.
        else:
            try:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(child.pid)], timeout=2,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
            except (OSError, subprocess.TimeoutExpired):
                pass
            finally:
                try:
                    child.kill()
                except ProcessLookupError:
                    pass

    # Files avoid unbounded communicate() buffers. The watcher aborts a worker
    # crossing the aggregate output budget; the returned buffers are capped.
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
        child = subprocess.Popen([sys.executable, "-I", str(Path(__file__).resolve()), "--stdin", "--worker", *worker_args],
            stdin=sys.stdin.buffer if raw is None else subprocess.PIPE,
            stdout=output, stderr=errors, start_new_session=os.name != "nt")
        def watch():
            while True:
                if os.fstat(output.fileno()).st_size + os.fstat(errors.fileno()).st_size > output_limit:
                    reason.append("total native request output budget exceeded")
                    kill(child)
                    return
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    reason.append("total native request time budget exceeded")
                    kill(child)
                    return
                try:
                    child.wait(timeout=min(0.05, remaining))
                    if os.fstat(output.fileno()).st_size + os.fstat(errors.fileno()).st_size > output_limit:
                        reason.append("total native request output budget exceeded")
                    return
                except subprocess.TimeoutExpired:
                    pass
        watcher = threading.Thread(target=watch, name="ctm-native-request-budget", daemon=True)
        watcher.start()
        try:
            child.communicate(raw)
        finally:
            if child.stdin is not None:
                child.stdin.close()
            watcher.join()
            if os.name != "nt":
                kill(child)  # Also retire author-created descendants on success.
        output.seek(0)
        errors.seek(0)
        stdout = output.read(output_limit)
        stderr = errors.read(max(0, output_limit - len(stdout)))
        if reason:
            return 1, b"", stderr + ("ctm-stack variants: " + reason[0] + "\n").encode()
        return child.returncode, stdout, stderr

def parse_source(source):
    from ctm_variants.stack_component import parse_source as parse
    return parse(source)

def current_source(payload):
    from ctm_variants.stack_component import current_source as fresh
    return fresh(payload)

def request(payload):
    from ctm_variants.stack_component import request as resolve
    options,_ = parse_source(payload.get('source',''))
    # The filter always names the backend. Another caller (the student export)
    # gets the project's `stack: cas:` here, never a default of its own; the
    # component would otherwise assume SymPy against the Maxima default.
    if 'cas' not in options and 'backend' not in payload:
        payload = dict(payload, backend=configured_backend(payload))
    if options.get('cas',payload.get('backend','maxima')) == 'maxima':
        from ctm_stack_native import NativeBackend
        folder = next((p for p in _folders() if (p/'checkers.json').is_file()), None)
        if os.environ.get('CTM_CHECKERS_WHEEL'):
            folder = Path(os.environ['CTM_CHECKERS_WHEEL']).resolve().parent
        try:
            backend = NativeBackend(checker_folder=folder,project_root=payload.get('projectRoot'),language=payload.get('language'))
            result = resolve(payload,backend=backend)
            # Embedded question files are decoded at build time; the page's filter adds them to the site.
            files = backend.file_resources()
            if files and isinstance(result,dict):result = dict(result,nativeFiles=files)
            return result
        except Exception as error:
            hint = 'cas' not in options and sympy_approvals(payload, error)
            if hint:
                raise ValueError(str(error) + hint) from error
            raise
    if 'accept-overmark' in options:
        raise ValueError('accept-overmark belongs to cas: maxima (it names answers that the Maxima build checks); this card builds with SymPy, which does not check them: remove the option or build with cas: maxima')
    return with_places(resolve(payload))

# The places of a question text (its inputs, validations and feedback) are given by the build, beside the text: the page makes them itself and takes none
# from the text (ctm-stack.js, questionFragment). The Maxima engine writes them as it writes the text. The SymPy renderer writes the text from a source
# whose HTML it has restricted to a few tags and to the attributes class, title and href, so that no text of an author can contain a data-name
# attribute: every tag below that carries one is a place that the renderer wrote.
SYMPY_PLACES=(('input',re.compile(r'<input class="stack-answer" data-name="([A-Za-z][A-Za-z0-9_]*)"[^<>]*>')),
    ('input',re.compile(r'<span class="stack-answer stack-matrix" data-name="([A-Za-z][A-Za-z0-9_]*)"[^<>]*></span>')),
    ('validation',re.compile(r'<span class="stack-validation" data-name="([A-Za-z][A-Za-z0-9_]*)"[^<>]*></span>')),
    ('feedback',re.compile(r'<span class="stack-feedback" data-name="([A-Za-z][A-Za-z0-9_]*)"[^<>]*></span>')))

def sympy_places(html):
    found=sorted((m.start(),m.end(),kind,m.group(1)) for kind,pattern in SYMPY_PLACES for m in pattern.finditer(html))
    return [{'start':a,'end':b,'kind':kind,'name':name} for a,b,kind,name in found]

def with_places(result):
    """The payload of a SymPy card with `display.question_places` (UTF-16 offsets, as the page counts them); a payload that has them is left as it is."""
    if not isinstance(result,dict) or not isinstance(result.get('payloadJSON'),str):return result
    payload=json.loads(result['payloadJSON'])
    changed=False
    for variant in payload.get('variants',[]):
        display=variant.get('display',{})
        if 'question_places' in display or not isinstance(display.get('question_html'),str):continue
        html=display['question_html']
        # JavaScript counts UTF-16 units, Python code points: the offsets are converted.
        units=lambda text:len(text.encode('utf-16-le'))//2
        display['question_places']=[dict(place,start=units(html[:place['start']]),end=units(html[:place['end']])) for place in sympy_places(html)]
        changed=True
    return dict(result,payloadJSON=json.dumps(payload,ensure_ascii=False,separators=(',',':'))) if changed else result

PUBLISH_GATE = 'required variants publishing needs at least one current approved variant'

def sympy_approvals(payload, error):
    """Name the setting when only SymPy approvals keep a card publishing.

    A card without `cas:` builds with Maxima, the default. Its
    SymPy replay tapes are kept but never replayed under Maxima, so a course
    reviewed under SymPy loses every current approval on upgrade.
    """
    if PUBLISH_GATE not in str(error):
        return None
    try:
        from ctm_variants import history
        from ctm_variants.producer import inside
        value, _ = history.load(inside(payload['projectRoot'], payload['manifest']), payload['label'])
    except Exception:
        return None
    approved = {entry['snapshot'].get('grading', {}).get('backend')
                for entry in value['decisions'] if entry['status'] == 'approved'}
    if 'sympy' not in approved or 'maxima' in approved:
        return None
    try:
        backend, named = configured_cas(payload)
        explicit = named and backend == 'maxima'
    except Exception:
        explicit = None
    if explicit:
        why = 'and this project sets `stack: cas: maxima`, so the card builds with Maxima, which does not replay SymPy approvals.'
    elif explicit is None:
        why = 'and this card builds with Maxima, which does not replay SymPy approvals.'
    else:
        why = ('and this card has no `cas:`, so it builds with Maxima (the default from ctm-stack 1.0),'
               ' which does not replay SymPy approvals.')
    return ('. ' + payload['manifest'] + ' has approved variants only for SymPy, ' + why +
        ' To keep them, set `stack: cas: sympy` in the project settings (or `#| cas: sympy` on the card);'
        ' otherwise generate and review its variants again under Maxima (a move to Maxima is one-way)')

def configured_backend(payload):
    return configured_cas(payload)[0]

def configured_cas(payload):
    """(backend, whether a `stack: cas:` setting names it).

    Resolve file-command defaults with the same ctm-libs settings reader.

    Quarto supplies merged metadata; the canonical reader restores individual
    settings hidden by a nearer section map. Do not infer the engine from a
    downloaded decision or a retained replay tape.
    """
    return cas_of(read_settings(payload,['stack']))

def cas_of(settings):
    entry=settings.get('settings',{}).get('stack',{}).get('cas')
    backend=entry.get('value','maxima') if entry else 'maxima'
    if backend not in ('sympy','maxima'):raise ValueError('stack.cas must be sympy or maxima')
    return backend, bool(entry)

def configured_approval(payload, environ=None):
    """The page's publish level: `required`, `agent` or `optional`.

    The same answer as ctm-libs gives the build (`ctm.variants.approval()`): the
    environment variable CTM_VARIANTS (required, agent or optional; `review` names a
    render mode, not a level), else `ctm-assessment: variants: approval:`, else `required`.
    """
    return approval_of(read_settings(payload,['ctm-assessment']),environ)

def approval_of(settings, environ=None):
    from ctm_variants.history import APPROVAL_LEVELS
    named=(os.environ if environ is None else environ).get('CTM_VARIANTS') or None
    if named is not None and named!='review' and named not in APPROVAL_LEVELS:
        raise ValueError('CTM_VARIANTS must be '+', '.join(APPROVAL_LEVELS)+' or review.')
    if named in APPROVAL_LEVELS:return named
    entry=settings.get('settings',{}).get('ctm-assessment',{}).get('variants.approval')
    level=entry.get('value','required') if entry else 'required'
    if level not in APPROVAL_LEVELS:raise ValueError('ctm-assessment: variants.approval must be '+', '.join(APPROVAL_LEVELS))
    return level

def read_settings(payload, sections):
    """The output of ctm-libs' settings reader for the page of `payload` (`projectRoot`, `file`)."""
    import subprocess
    cli=os.environ.get('CTM_VARIANTS_QUARTO','quarto')
    root=Path(payload['projectRoot']).resolve()
    source=(root/payload['file']).resolve()
    inspection=json.loads(subprocess.check_output([cli,'inspect',str(source)],cwd=root,timeout=30))
    formats=inspection.get('formats',{})
    html=next((value for key,value in formats.items() if key=='html' or value.get('identifier',{}).get('base-format')=='html'),{})
    metadata=html.get('metadata',{})
    project=inspection.get('project',{})
    configuration=project.get('config',{})
    defaults=configuration.get('profile',{})
    profiles=os.environ.get('QUARTO_PROFILE')
    profiles=profiles.split(',') if profiles else defaults.get('default',[]) if isinstance(defaults,dict) else []
    if isinstance(profiles,str):profiles=[profiles]
    # Installed flat and owner-prefixed layouts both use ctm-libs' own reader.
    candidates=[HERE.parent/'ctm-libs']
    for parent in [root,*source.parents]:
        ext=parent/'_extensions'
        candidates += [ext/'ctm-libs',*sorted(ext.glob('*/ctm-libs'))]
        if parent==root:break
    library=next((folder for folder in candidates if (folder/'read-settings.ts').is_file()),None)
    if library is None:raise ValueError('Install ctm-libs to resolve the authored STACK backend')
    settings=json.loads(subprocess.check_output([cli,'run',str(library/'read-settings.ts')],cwd=root,
        input=json.dumps({'projectDirectory':project.get('dir',str(root)),'inputFile':str(source),
            'profiles':profiles,'sections':sections,'documentMeta':{name:metadata.get(name,{}) for name in sections}}).encode(),timeout=30))
    if settings.get('errors'):raise ValueError('; '.join(settings['errors']))
    return settings

AGENT_COMMANDS = ("agent-export", "agent-decide", "agent-approve-again")
FILE_COMMANDS = ("generate25more", "review", "resolve", "apply") + AGENT_COMMANDS

def file_request(payload, command, from_review_page=False):
    """Build the same version-1 request from current source and explicit files.

    Downloaded review records, source text and project selectors are never
    authoritative. Only the original lease and explicit decisions are carried
    into a fresh component request. The page's publish level (`required`, `agent`
    or `optional`) is the one the build uses, not a fixed one. The agent commands
    take no request file at all: the records are resolved here, from the current source.
    """
    import re
    from ctm_variants import history
    from ctm_variants.review import _path
    project = str(Path(payload["projectRoot"]).resolve())
    label = payload["label"]
    manifest = payload.get("manifest")
    if manifest is None:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", label) or ".." in label:
            raise ValueError("this label needs an explicit --manifest path inside the project")
        manifest = "_variants/" + label + ".yml"
    path = _path(project, manifest)
    manifest = path.relative_to(Path(project)).as_posix()
    file = _path(project, payload["file"]).relative_to(Path(project)).as_posix()
    request_payload = current_source({"projectRoot": project, "file": file,
        "sourceFile": file, "label": label, "manifest": manifest, "version": 1,
        "approval": "required", "renderMode": "review"})
    settings = read_settings(request_payload, ['stack', 'ctm-assessment'])
    request_payload['approval'] = approval_of(settings)
    if 'cas' not in request_payload['options']:
        request_payload['backend']=cas_of(settings)[0]
    value, lease = history.load(path, label)
    if command == "generate25more":
        expected = payload.get("expectedBaseHash", lease)
        if expected != lease:
            raise ValueError("manifest changed; rebuild review before generating more proposals")
        return dict(request_payload, action="generate", baseHash=expected)
    if command == "resolve":
        return dict(request_payload, action="resolve")
    if command == "review" or command in AGENT_COMMANDS:
        if lease is None or not value["proposals"]:
            raise ValueError("no retained proposals; run generate25more before reviewing decisions")
        return dict(request_payload, action="resolve")
    if command != "apply":
        raise ValueError("unknown file authoring command")
    downloaded_path = Path(payload["requestFile"])
    if not downloaded_path.is_file() or downloaded_path.stat().st_size > 1024 * 1024:
        raise ValueError("downloaded decision request must be a file of at most 1 MiB")
    downloaded = json.loads(downloaded_path.read_text(encoding="utf-8"))
    if (type(downloaded) is not dict or type(downloaded.get("version")) is not int
            or downloaded["version"] != 1 or downloaded.get("label") != label
            or downloaded.get("action") not in ("decide", "decide-many")
            or "baseHash" not in downloaded):
        raise ValueError("downloaded request needs this label, version 1, explicit decisions and its original baseHash")
    if not isinstance(downloaded.get("manifest"), str) or _path(project, downloaded["manifest"]) != path:
        raise ValueError("downloaded manifest differs from the selected --manifest")
    action = downloaded["action"]
    if not from_review_page:
        # A downloaded decision file records a person's decision.
        from ctm_variants.agent import refuse_person_request
        refuse_person_request({"action": action}, os.environ)
    key = "decision" if action == "decide" else "decisions"
    return dict(request_payload, action=action, baseHash=downloaded["baseHash"],
                **{key: downloaded.get(key)})

AGENT_HELP = """
review by an agent (no API key: the agent is the one who runs these commands, and its decisions are
recorded as the agent's, with its name and a reason for each).

An agent records decisions only with agent-decide or agent-approve-again. Never run `apply`,
never apply a review page download and never tick the pull request checklist: those record a
person's decision, and `apply` refuses when CLAUDECODE or AI_AGENT is set. Never edit the
files in _variants/ by hand. The records are resolved from the current source by these commands;
there is no request file to write.

  1. Export the proposals as JSON, with what the review page shows (values, model answer,
     question text, feedback, test results, earlier decisions) and the question's template:
       question-variants.py agent-export --project . --file PAGE.qmd --label LABEL --output proposals.json
  2. Judge every proposal with canDecide true. The export lists what to judge ("judge").
     Write decisions.json (id, hash and baseHash are copied from the export):
       {"version": 1, "baseHash": "<baseHash of proposals.json>",
        "decisions": [{"id": "...", "hash": "...", "status": "approved" or "rejected",
                       "reason": "one or two sentences"}]}
     A reason is required for every decision, approvals too. A variant whose tests did not pass
     cannot be approved. Nothing is recorded unless every decision in the file is valid.
  3. Record the decisions:
       question-variants.py agent-decide --project . --file PAGE.qmd --label LABEL \\
           --agent "Claude Opus 5.5 via Claude Code" --decisions decisions.json
  Also: agent-approve-again --agent NAME [--reason TEXT] approves again every changed variant
  whose model answers are unchanged and whose tests pass, as the agent's. It does not read the changed
  text: use it to renew approvals after an update of a dependency, not to judge new content.

A person's decision on the same variant always wins. The review page marks the agent's decisions,
so that a person can override them. The page publishes them only at `ctm-assessment: variants:
approval: agent` (or `optional`); at the default, `required`, a person still has to approve.
"""

QUESTION_VARIABLES_LIMIT = 20000

def question_variables(payload):
    """The XML's `questionvariables` of the selected question: the random ranges of the template."""
    import xml.etree.ElementTree as ET
    try:
        root = Path(payload["projectRoot"]).resolve()
        xml = (root / Path(payload.get("sourceFile", payload["file"])).parent / payload["options"]["file"]).resolve()
        xml.relative_to(root)
        if xml.stat().st_size > 8 * 1024 * 1024:
            return None
        for question in ET.parse(xml).getroot().iter("question"):
            if question.get("type") == "stack" and question.findtext("name/text") == payload["options"].get("question"):
                text = question.findtext("questionvariables/text")
                return text[:QUESTION_VARIABLES_LIMIT] if text and text.strip() else None
    except (OSError, ValueError, KeyError, ET.ParseError):
        return None
    return None

def agent_command(command, given, payload):
    """Run agent-export, agent-decide or agent-approve-again on the records resolved from the current source."""
    from ctm_variants import agent
    resolved = request(payload)
    level = payload["approval"]
    if command == "agent-export":
        template = agent.template_from(payload)
        if template is not None:
            variables = question_variables(payload)
            if variables:
                template = dict(template, questionvariables=variables)
        export = agent.export_proposals(resolved, template=template)
        export["approval"] = level
        if not given.get("outputFile"):
            return export
        Path(given["outputFile"]).write_text(agent.dump(export), encoding="utf-8")
        return {"exported": len(resolved["records"]), "file": given["outputFile"], "baseHash": resolved["baseHash"],
                "needDecision": export["counts"]["needDecision"], "approval": level}
    name = given["agent"]
    if command == "agent-approve-again":
        base, selections = agent.approve_again_selections(resolved, name, reason=given.get("reason"))
    else:
        decisions = Path(given["decisionsFile"])
        if not decisions.is_file() or decisions.stat().st_size > 1024 * 1024:
            raise ValueError("the decisions file must be a file of at most 1 MiB")
        base, selections = agent.decision_selections(resolved, json.loads(decisions.read_text(encoding="utf-8")), name)
    try:
        after = request(dict(payload, action="decide-many", baseHash=base, decisions=selections))
    except Exception as error:
        if any(text in str(error) for text in ("lease", "manifest changed", "manifest is locked")):
            raise ValueError("{}; export again and decide again, nothing was recorded".format(error)) from error
        raise
    result = agent.summary(after, selections, agent.agent_name(name))
    result["approval"] = level
    if level == "required":
        result["note"] = ("approval is required on this page: a person still has to approve these variants "
                          "(or set ctm-assessment: variants: approval: agent) before they publish")
    return result

def review_html(result, payload, connected_endpoint=None):
    """Use the shared review UI, prefilled for this explicit local operation."""
    from ctm_variants.review import document
    page = document(result, approval=payload.get("approval", "required"), connected_endpoint=connected_endpoint)
    # The existing disconnected UI accepts project/manifest text controls. Keep
    # its exported decision protocol unchanged; --file supplies source context
    # when a downloaded request is applied through this component wrapper.
    defaults = json.dumps({"root": payload["projectRoot"], "path": payload["manifest"]},
                          ensure_ascii=True).replace("<", "\\u003c")
    script = "<script>Object.entries(" + defaults + ").forEach(([id,value])=>{document.getElementById(id).value=value;});</script>"
    return page.rsplit("</html>", 1)[0] + script + "</html>"

def main(argv=None):
    import argparse
    import contextlib
    parser = argparse.ArgumentParser(description=__doc__, epilog=AGENT_HELP,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", nargs="?", choices=FILE_COMMANDS,
                        help="generate25more, review, resolve and apply (a person's downloaded decisions), or, for an AI agent, "
                             "agent-export, agent-decide and agent-approve-again (see below)")
    parser.add_argument("request_file", nargs="?", type=Path, help="downloaded decision JSON for apply")
    parser.add_argument("--stdin", action="store_true", help="read the version-1 JSON request")
    parser.add_argument("--errors-to-stdout", action="store_true", help="include the bounded build diagnostic in pandoc.pipe failures")
    parser.add_argument("--project", type=Path, help="course project root for file authoring")
    parser.add_argument("--file", help="authored source file inside the project")
    parser.add_argument("--label", help="unique authored exercise label")
    parser.add_argument("--manifest", help="manifest inside the project (default: _variants/LABEL.yml)")
    parser.add_argument("--base-hash", help="expected manifest lease for generate25more (64 hex characters, or null)")
    parser.add_argument("--html", type=Path, help="write a disconnected review HTML file")
    parser.add_argument("--connected-endpoint", help=argparse.SUPPRESS)
    agent = parser.add_argument_group("review by an agent")
    agent.add_argument("--agent", metavar="NAME", help="name of the model or tool that decides, e.g. 'Claude Opus 5.5 via Claude Code' (agent-decide, agent-approve-again)")
    agent.add_argument("--decisions", type=Path, metavar="FILE", help="the agent's decisions as JSON (agent-decide)")
    agent.add_argument("--output", type=Path, metavar="FILE", help="write the export here (agent-export; default: standard output)")
    agent.add_argument("--reason", help="reason recorded by agent-approve-again")
    # Set by the review server, which handles a person's click on the review page. The decisions of
    # a plain `apply` are refused in an agent session; this is not a lock, a person's click is the decision.
    parser.add_argument("--from-review-page", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--file-command", choices=FILE_COMMANDS, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.command in AGENT_COMMANDS:
        if args.command != "agent-export" and not args.agent:
            parser.error(args.command + " needs --agent NAME")
        if args.command == "agent-decide" and args.decisions is None:
            parser.error("agent-decide needs --decisions FILE")
        if args.command != "agent-decide" and args.decisions is not None:
            parser.error("--decisions goes with agent-decide")
        if args.command == "agent-export" and (args.agent or args.reason):
            parser.error("agent-export takes no --agent or --reason")
        if args.command == "agent-decide" and args.reason:
            parser.error("--reason goes with agent-approve-again")
        if args.output is not None and args.command != "agent-export":
            parser.error("--output goes with agent-export")
        if args.html is not None or args.request_file is not None or args.connected_endpoint is not None:
            parser.error("the agent commands take no request file, --html or --connected-endpoint")
    elif any(value is not None for value in (args.agent, args.decisions, args.output, args.reason)) and not args.stdin:
        parser.error("--agent, --decisions, --output and --reason belong to the agent commands")
    if args.from_review_page and args.command != "apply" and not args.worker:
        parser.error("--from-review-page belongs to apply")
    if args.stdin:
        if args.command or args.request_file or any(value is not None for value in (args.project, args.file, args.label, args.manifest)):
            parser.error("choose --stdin or a file authoring command")
    elif (args.command is None or args.project is None or not args.file or not args.label
          or args.worker or args.file_command):
        parser.error("file authoring needs --project, --file, --label and generate25more, review, resolve or apply")
    if args.command == "apply" and args.request_file is None:
        parser.error("apply needs a downloaded decision JSON file")
    if args.command not in (None, "apply") and args.request_file is not None:
        parser.error("only apply accepts a downloaded decision JSON file")
    if args.base_hash is not None:
        import re
        if args.command != "generate25more" or (args.base_hash != "null" and not re.fullmatch(r"[0-9a-f]{64}", args.base_hash)):
            parser.error("--base-hash requires generate25more and a 64-character hex lease or null")
    try:
        if args.stdin and args.worker:
            raw = sys.stdin.buffer.read(1024 * 1024 + 1)
        elif args.stdin:
            raw = None  # The supervised worker owns the potentially stalled read.
        else:
            payload = {"projectRoot": str(args.project.resolve()), "file": args.file,
                       "label": args.label, "manifest": args.manifest}
            if args.base_hash is not None:
                payload["expectedBaseHash"] = None if args.base_hash == "null" else args.base_hash
            if args.request_file is not None:
                payload["requestFile"] = str(args.request_file.resolve())
            if args.command in AGENT_COMMANDS:
                for key, value in (("agent", args.agent), ("reason", args.reason)):
                    if value is not None:
                        payload[key] = value
                for key, value in (("decisionsFile", args.decisions), ("outputFile", args.output)):
                    if value is not None:
                        payload[key] = str(value.resolve())
            raw = json.dumps(payload, ensure_ascii=True, allow_nan=False).encode()
        if raw is not None and len(raw) > 1024 * 1024:
            raise ValueError("component variants request exceeds byte limit")
        if not args.worker:
            worker_args = ["--file-command", args.command] if args.command else []
            if args.from_review_page:
                worker_args.append("--from-review-page")
            if args.html is not None:
                worker_args += ["--html", str(args.html.resolve())]
            if args.connected_endpoint is not None:
                worker_args += ["--connected-endpoint", args.connected_endpoint]
            code, stdout, stderr = supervised(raw, worker_args=worker_args)
            sys.stdout.buffer.write(stdout)
            sys.stderr.buffer.write(stderr)
            if code and args.errors_to_stdout:
                diagnostic=next((line for line in reversed(stderr.splitlines()) if line.startswith(b'ctm-stack variants: ')),None)
                if diagnostic:
                    sys.stdout.buffer.write(diagnostic.decode('utf-8',errors='replace')[:4096].encode('utf-8')+b'\n')
            return code
        install_imports()
        agent_output = None
        with contextlib.redirect_stdout(sys.stderr):
            payload = json.loads(raw)
            given = payload
            request_file = payload.get("requestFile") if args.file_command else None
            if args.file_command:
                payload = file_request(payload, args.file_command, from_review_page=args.from_review_page)
            else:
                # A plain decide request records a person's decision: not from an agent session.
                from ctm_variants.agent import refuse_person_request
                refuse_person_request(payload, os.environ)
            if args.file_command in AGENT_COMMANDS:
                from ctm_variants import agent
                if given.get("outputFile"):
                    from ctm_variants.review import _path
                    protected = {_path(payload["projectRoot"], payload["manifest"]), _path(payload["projectRoot"], payload["sourceFile"])}
                    if given.get("decisionsFile"):
                        protected.add(Path(given["decisionsFile"]).resolve())
                    output = Path(given["outputFile"]).resolve()
                    if output in protected or (output.exists() and not output.is_file()):
                        raise ValueError("the export must not replace the source, the manifest or the decisions, and must be a file")
                    output.parent.mkdir(parents=True, exist_ok=True)
                agent_output = agent.dump(agent_command(args.file_command, given, payload))
            if agent_output is None:
                if args.html is not None:
                    from ctm_variants.review import _path
                    protected = {_path(payload["projectRoot"], payload["manifest"]),
                                 _path(payload["projectRoot"], payload.get("sourceFile", payload["file"]))}
                    if request_file:
                        protected.add(Path(request_file).resolve())
                    if args.html.resolve() in protected:
                        raise ValueError("review HTML must not replace source, manifest or downloaded decisions")
                    args.html.parent.mkdir(parents=True, exist_ok=True)
                    if args.html.exists() and not args.html.is_file():
                        raise ValueError("review HTML output must be a file")
                result = request(payload)
                if args.html is not None:
                    try:
                        args.html.write_text(review_html(result, payload, args.connected_endpoint), encoding="utf-8")
                    except OSError as error:
                        raise ValueError("variant operation completed but review HTML could not be written; run review --html again: " + str(error)) from error
        if agent_output is not None:
            sys.stdout.write(agent_output)
            return 0
        print(json.dumps(result, ensure_ascii=True, allow_nan=False))
        return 0
    except Exception as error:
        print("ctm-stack variants: " + str(error), file=sys.stderr)
        return 1

if __name__ == '__main__':
    sys.exit(main())
