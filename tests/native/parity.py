#!/usr/bin/env python3
"""Per-backend conformance of SymPy and Maxima over shared STACK example questions.

For every STACK question in the given XML files, prepare seeds 1..N with each
backend through its own producer entry (`ctm_checkers.stack.variants` for
SymPy, `ctm_stack_native.NativeBackend` for Maxima), run the XML question tests
and the full-mark teacher vector, and compare the verdicts. The two backends
own different seed sequences, so a seed is compared by verdict, not by value:
each backend is checked against STACK on its own variants, not on identical ones.
An XML test's expectation is STACK's own result, so a passing test agrees
with STACK. The one question that needs a block `checker:` gets the one this
site's examples.qmd gives it; no other block options are supplied.

A question is *prepared* by a backend when it loads and instantiates without an error that
concerns the whole question, and *publishable* when every seed 1..N is also accepted (the XML
tests and the full-mark teacher vector pass), as a build needs. A seed that fails is that seed's
rejection, on both sides. `differences` lists, for questions both backends accept at least one
seed of: the XML tests whose verdicts differ, `teacher` (the full-mark vector is not 1 on one
side) and `seeds accepted` (different counts). A backend that rejects every seed is a gap in what it
prepares and is not a difference.
"""
import argparse
import json
import multiprocessing
from pathlib import Path
import re
import sys
import time
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
# examples.qmd's block checker for its python-multiple card.
CHECKERS = {'python-checker.xml': '''def check(response, symbols):
    student = response["answers"]["ans"]
    divisor = response["variables"]["d"]
    if student.is_Integer is not True:
        return {"valid": False, "feedback": "Enter an integer value."}
    correct = student > 0 and student % divisor == 0
    return {"correct": bool(correct),
            "feedback": "" if correct else "Use a positive integer multiple of the given number."}
'''}


def local_paths(text):
    """The report is committed: a path of the machine that ran it becomes a path inside the repository
    (examples/..., or the file's name) and never names a folder of that machine."""
    text = re.sub(r'(?:/[^\s:/]+)+/(examples/stack/[^\s:]+)', r'\1', text)
    return re.sub(r'/(?:tmp|home|root|Users|var|private|mnt|opt|usr)(?:/[^\s:/]+)*/([^\s:/]+)', r'\1', text)


def short(error):
    text = local_paths(str(error).strip())
    return text.split(': {')[0][:600] if 'question tests failed' in text else text[:600]


def sympy_child(path, name, seeds, connection, checker=None):
    from ctm_checkers.stack.importer import import_xml
    from ctm_checkers.stack.names import preflight_names
    from ctm_checkers.stack.engine import instantiate, run_question_tests
    from ctm_checkers.stack.check import preflight
    from ctm_checkers.stack.variants import seed_record
    row = {'prepared': False, 'seeds': []}
    try:
        question = next(q for q in import_xml(path, checker=checker) if q['name'] == name)
        preflight_names(question, source=path)
        row['tests'] = [t['testcase'] for t in question.get('qtests', [])]
        for seed in seeds:
            # A failure on one seed is that seed's rejection, as on the Maxima side.
            item = {'seed': seed}
            try:
                variant = instantiate(question, seed)
                preflight(question, [variant])
                tests = run_question_tests(question, variants=[variant])
                item['tests'] = {r['testcase']: r['passed'] for r in tests['results']}
                item['detail'] = {r['testcase']: [{'prt': c['prt'], 'expected': c['expected'], 'actual': c['actual']}
                                                  for c in r['checks'] if not c['passed']]
                                  for r in tests['results'] if not r['passed']}
            except Exception as error:
                item['accepted'] = False; item['rejected'] = type(error).__name__ + ': ' + short(error)
                row['seeds'].append(item)
                continue
            try:
                record = seed_record(question, seed)
                item['teacher'] = record['tests']['teacher']['score']
                item['accepted'] = True
            except Exception as error:
                item['accepted'] = False; item['rejected'] = short(error)
            row['seeds'].append(item)
        row['prepared'] = True
    except Exception as error:
        row['error'] = type(error).__name__ + ': ' + short(error)
    connection.send(row); connection.close()


def run_sympy(path, name, seeds, timeout, checker=None):
    context = multiprocessing.get_context('fork')
    receiver, sender = context.Pipe(duplex=False)
    child = context.Process(target=sympy_child, args=(path, name, seeds, sender, checker))
    child.start(); sender.close()
    try:
        if not receiver.poll(timeout):
            return {'prepared': False, 'error': f'SymPy exceeded {timeout} s', 'seeds': []}
        return receiver.recv()
    except EOFError:
        return {'prepared': False, 'error': 'SymPy child exited', 'seeds': []}
    finally:
        if child.is_alive(): child.kill()
        child.join(5)


def run_maxima(path, name, seeds, runtime, folder, checker=None):
    from ctm_stack_native import NativeBackend
    row = {'prepared': False, 'seeds': []}
    backend = None
    try:
        for seed in seeds:
            if backend is None:
                backend = NativeBackend(runtime_root=runtime, checker_folder=folder)
                question = backend.load_question(path, name, {'checker': checker} if checker else {})
                row['tests'] = [t['testcase'] for t in question.get('qtests', [])]
            item = {'seed': seed}
            try:
                record = backend.seed_record(question, seed)
                item.update(accepted=True, teacher=record['tests']['teacher']['score'],
                            tests={r['testcase']: r['passed'] for r in record['tests']['qtests']['results']})
            except Exception as error:
                # A failed seed ends the native compiler process.
                backend.close(); backend = None
                text = str(error); item.update(accepted=False, rejected=short(error))
                match = re.search(r'XML question tests failed: (\{.*\})\s*$', text, re.S)
                if match:
                    results = json.loads(match[1])['results']
                    item['tests'] = {r['testcase']: r['passed'] for r in results}
                    item['detail'] = {r['testcase']: [
                        {'prt': c['prt'], 'actual': {k: r['actual']['prts'].get(c['prt'], {}).get(k)
                                                     for k in ('score', 'penalty', 'note')}}
                        for c in r['checks'] if not c['passed']] for r in results if not r['passed']}
            row['seeds'].append(item)
        row['prepared'] = True
    except Exception as error:
        row['error'] = type(error).__name__ + ': ' + short(error)
    finally:
        if backend is not None: backend.close()
    return row


def summary(row):
    if not row['prepared']:
        return {'prepared': False, 'testsPassed': None, 'teacherFull': None}
    seeds = [s for s in row['seeds'] if 'tests' in s]
    names = row.get('tests', [])
    passed = {t: bool(seeds) and len(seeds) == len(row['seeds']) and all(s['tests'].get(t) for s in seeds) for t in names}
    return {'prepared': True, 'tests': len(names), 'testsPassed': sum(passed.values()), 'passed': passed,
            'seedsAccepted': sum(s['accepted'] for s in row['seeds']), 'seeds': len(row['seeds']),
            'teacherFull': all(s.get('teacher') == 1 for s in row['seeds'])}


def verdict_differences(ss, ms):
    """Where two prepared backends differ: XML test numbers, then `teacher` (full-mark vector
    not 1 on one side only, when both accepted every seed) and `seeds` (a different number of accepted seeds)."""
    # A backend that rejects every seed does not prepare the question for a build: a capability gap, not a verdict.
    if not (ss['prepared'] and ms['prepared']) or 0 in (ss['seedsAccepted'], ms['seedsAccepted']):
        return []
    found = [str(t) for t in ss['passed'] if t in ms['passed'] and ss['passed'][t] != ms['passed'][t]]
    if ss['teacherFull'] != ms['teacherFull'] and all(r['seedsAccepted'] == r['seeds'] for r in (ss, ms)):
        found.append('teacher')
    if ss['seedsAccepted'] != ms['seedsAccepted']:
        found.append('seeds accepted')
    return found


def reason(error):
    text = re.sub(r'^(ValueError|UnsupportedQuestion): (Native compiler: )?', '', error)
    text = re.sub(r'authoring names: \S+: ', '', text).split(' Expected ')[0]
    text = re.sub(r'<(\w+)>', r'`<\1>`', text)
    return text.replace('|', '\\|')[:110]


def cell(row, backend):
    result = row['summary'][backend]
    if not result['prepared']:
        return 'not prepared: ' + reason(row[backend].get('error', ''))
    seeds = row[backend]['seeds']
    if result['seedsAccepted'] == 0:
        return 'rejects every seed: ' + reason(next((x['rejected'] for x in seeds if x.get('rejected')), ''))
    text = f"{result['testsPassed']}/{result['tests']}"
    if result['seedsAccepted'] < result['seeds']:
        text += f" ({result['seedsAccepted']}/{result['seeds']} seeds accepted)"
    elif not result['teacherFull']:
        text += ' (teacher < 1)'
    return text


def markdown(report):
    """The per-question table of the report."""
    lines = ['| Question | File | SymPy XML tests | Maxima XML tests | Differences (XML tests, teacher vector, seeds accepted) |', '|---|---|---|---|---|']
    for row in report['questions']:
        lines.append(f"| {row['question']} | `{row['file']}` | {cell(row, 'sympy')} | {cell(row, 'maxima')} | "
                     + (', '.join(row['summary']['differences']) or '–') + ' |')
    return '\n'.join(lines) + '\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--checkers', type=Path, required=True)
    parser.add_argument('--runtime', type=Path, required=True)
    parser.add_argument('--sources', type=Path, required=True, help="ctm-checkers' examples/stack")
    parser.add_argument('--folders', default='.,upstream,corpus,corrected',
                        help='comma-separated folders under --sources (default: the site set)')
    parser.add_argument('--only', help='comma-separated files (relative to --sources) to run')
    parser.add_argument('--seeds', type=int, default=3)
    parser.add_argument('--timeout', type=int, default=300, help='SymPy seconds per question')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--markdown', type=Path, help='also write the per-question table')
    parser.add_argument('--table-only', action='store_true', help='write --markdown from an existing --output')
    args = parser.parse_args(); folder = args.checkers.resolve()
    if args.table_only:
        stored = json.loads(args.output.read_text())
        for row in stored['questions']:
            row['summary']['differences'] = verdict_differences(row['summary']['sympy'], row['summary']['maxima'])
        args.output.write_text(json.dumps(stored, indent=1) + '\n')
        args.markdown.write_text(markdown(stored))
        return
    descriptor = json.loads((folder / 'checkers.json').read_text())
    sys.path[:0] = [str(folder / descriptor['wheel']), str(folder / descriptor['parts']['stack']['wheel']),
                    str(folder / 'native-authoring'), str(ROOT / '_extensions/ctm-stack')]
    import sympy
    seeds = list(range(1, args.seeds + 1))
    report = {'schema': 1, 'seeds': seeds, 'sympy': sympy.__version__, 'node': None,
              'checkers': descriptor.get('version'), 'questions': []}
    started = time.monotonic()
    for sub in args.folders.split(','):
        for path in sorted((args.sources / sub).glob('*.xml')):
            names = [q.findtext('name/text') for q in ET.parse(path).getroot().findall('question')
                     if q.get('type') == 'stack']
            for name in names:
                file = path.relative_to(args.sources).as_posix()
                if args.only and file not in args.only.split(','):
                    continue
                checker = CHECKERS.get(file)
                s = run_sympy(path, name, seeds, args.timeout, checker)
                m = run_maxima(path, name, seeds, args.runtime.resolve(), folder, checker)
                ss, ms = summary(s), summary(m)
                differences = verdict_differences(ss, ms)
                row = {'file': file, 'question': name, 'checker': bool(checker), 'sympy': s, 'maxima': m,
                       'summary': {'sympy': ss, 'maxima': ms, 'differences': differences}}
                report['questions'].append(row)
                print(json.dumps({'file': file, 'question': name,
                                  'sympy': {k: ss[k] for k in ('prepared', 'testsPassed', 'teacherFull')} | {'tests': ss.get('tests'), 'error': s.get('error', '')[:160]},
                                  'maxima': {k: ms[k] for k in ('prepared', 'testsPassed', 'teacherFull')} | {'tests': ms.get('tests'), 'error': m.get('error', '')[:160]},
                                  'differences': differences}), flush=True)
    import subprocess
    report['node'] = subprocess.check_output(['node', '--version'], text=True).strip()
    report['seconds'] = round(time.monotonic() - started)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=1) + '\n')
    if args.markdown:
        args.markdown.write_text(markdown(report))


if __name__ == '__main__':
    main()
