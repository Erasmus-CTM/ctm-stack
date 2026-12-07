#!/usr/bin/env python3
"""Do the native runtime and a stock Maxima draw the same variant for a Moodle seed?

STACK starts a variant with `stack_randseed(seed)` and then evaluates the question
variables. For the XML questions' `<deployedseed>` entries (Moodle's own seeds), this
evaluates the question variables twice and compares every variable's value:

* native: `ctm_stack_native.NativeBackend` (runtime-v3, Maxima 5.49 on ECL) with the seed,
  the same `prepare-seed` step that proposals use;
* reference: a stock `maxima` binary (any Lisp) that loads the unchanged STACK
  library at the pinned revision, calls `stack_randseed(seed)` and evaluates the same
  question variables, as the PHP side of STACK does.

Values are compared as text with white space removed and the noun operators `nounand`, `nounor`,
`nounnot` written as `and`, `or`, `not` on both sides. A value that keeps a noun operator natively and still
differs, in a question without a random call, is listed as an operator difference: it is about how the
operator is evaluated, not about the draw, and it is not counted as equal. The summary counts raw and
distinct questions, seeds and values, for Moodle exports (every folder but the top one) and for the project
examples (the top folder, whose seeds were typed in) separately.

It needs `maxima` (with its share packages) on PATH and STACK's source tree. It does
not run PHP or Moodle. A question the native frontend does not prepare is counted, not
compared.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]


def deployed(path, name):
    for q in ET.parse(path).getroot().findall('question'):
        if q.get('type') == 'stack' and q.findtext('name/text') == name:
            return (q.findtext('questionvariables/text') or '', q.findtext('questionsimplify') != '0',
                    [int(d.text) for d in q.findall('deployedseed') if d.text and d.text.strip()])
    raise KeyError(name)


def native(path, name, seeds, runtime, folder):
    from ctm_stack_native import NativeBackend
    backend = NativeBackend(runtime_root=runtime, checker_folder=folder)
    try:
        backend.load_question(path, name, {})
        # `prepare-seed` evaluates the variables and nothing else (no tests), so a seed whose
        # XML tests fail is still compared: this is about the draw, not about the question.
        return {seed: backend._call({'type': 'prepare-seed', 'seed': seed}, 120)['record']['plan']['env'] for seed in seeds}
    finally:
        backend.close()


def reference(variables, simplify, seeds, names, stack, work):
    userdir = work / 'userdir'
    userdir.mkdir(exist_ok=True)
    link = userdir / 'moodle-qtype_stack-master'
    if not link.exists():
        link.symlink_to(stack.resolve())
    (work / 'tmp').mkdir(exist_ok=True)
    source = work / 'variables.mac'
    # STACK's parser inserts a missing statement separator where it stops (utils.php:231-260); the native
    # frontend does the same, so the reference reads the text with the separators written out.
    fixed = subprocess.run(['node', '--input-type=module', '-e',
        "import {withSemicolons} from %r; process.stdout.write(withSemicolons(JSON.parse(process.argv[1])))" % (ROOT / '_extensions/ctm-stack/native/author-compiler.mjs').as_uri(),
        json.dumps(variables)], capture_output=True, text=True, check=True).stdout
    source.write_text(fixed.rstrip().rstrip(';') + ';\n')
    lines = [f'maxima_userdir:"{userdir}"$', f'load("{link}/stack/maxima/stacklocallinux.mac")$', 'load("stackmaxima.mac")$']
    for seed in seeds:
        lines.append(f'stack_randseed({seed})$')
        lines.append(f'simp:{"true" if simplify else "false"}$')
        lines.append(f'batchload("{source}")$')
        for name in names:
            lines.append(f'printf(true,"RESULT|{seed}|{name}|~a~%",block([r:errcatch(string({name}))],if r=[] then "ERROR" else first(r)))$')
    script = work / 'run.mac'
    script.write_text('\n'.join(lines) + '\n')
    out = subprocess.run(['maxima', '--very-quiet', '-b', str(script)], capture_output=True, text=True, timeout=600).stdout
    values = {}
    for line in out.splitlines():
        match = re.match(r'RESULT\|(\d+)\|(\w+)\|(.*)$', line)
        if match:
            values.setdefault(int(match[1]), {})[match[2]] = match[3]
    return values


def plain(text):
    # STACK's PHP parser turns `and`, `or`, `not` into the noun operators the native frontend uses; a stock
    # Maxima evaluates the plain operators. Both sides are written with the plain names, then compared.
    return re.sub(r'\s+', '', re.sub(r'\bnoun(and|or|not)\b', r'\1', str(text)))


def same(a, b):
    return plain(a) == plain(b)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--checkers', type=Path, required=True)
    parser.add_argument('--runtime', type=Path, required=True)
    parser.add_argument('--sources', type=Path, required=True)
    parser.add_argument('--stack-source', type=Path, required=True, help='STACK checkout at the pinned revision')
    parser.add_argument('--folders', default='.,upstream,corpus,corrected')
    parser.add_argument('--seeds', type=int, default=3, help='deployed seeds per question')
    parser.add_argument('--only', help='comma-separated files (relative to --sources)')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    folder = args.checkers.resolve()
    descriptor = json.loads((folder / 'checkers.json').read_text())
    sys.path[:0] = [str(folder / descriptor['wheel']), str(folder / descriptor['parts']['stack']['wheel']),
                    str(folder / 'native-authoring'), str(ROOT / '_extensions/ctm-stack')]
    report = {'seedsPerQuestion': args.seeds, 'questions': []}
    for sub in args.folders.split(','):
        for path in sorted((args.sources / sub).glob('*.xml')):
            file = path.relative_to(args.sources).as_posix()
            if args.only and file not in args.only.split(','):
                continue
            for q in ET.parse(path).getroot().findall('question'):
                if q.get('type') != 'stack':
                    continue
                name = q.findtext('name/text')
                variables, simplify, seeds = deployed(path, name)
                # Folders other than the top one hold Moodle exports (their seeds are Moodle's own); the top folder's
                # project examples carry seeds somebody typed in.
                row = {'file': file, 'question': name, 'deployedSeeds': len(seeds), 'source': 'project' if sub == '.' else 'moodle'}
                row['identity'] = json.dumps([re.sub(r'\s+', '', variables), simplify])
                seeds = seeds[:args.seeds]
                if not seeds:
                    row['status'] = 'no deployed seeds'
                else:
                    try:
                        env = native(path, name, seeds, args.runtime.resolve(), folder)
                    except Exception as error:
                        row.update(status='not prepared natively', error=str(error)[:200])
                        env = None
                    if env is not None:
                        names = list(next(iter(env.values())))
                        with tempfile.TemporaryDirectory() as work:
                            expected = reference(variables, simplify, seeds, names, args.stack_source, Path(work))
                        differing = [{'seed': s, 'name': n, 'native': env[s].get(n), 'maxima': expected.get(s, {}).get(n)}
                                     for s in seeds for n in names
                                     if not same(env[s].get(n), expected.get(s, {}).get(n, ''))]
                        # A noun operator stays unevaluated natively (`nounnot (a nounand b)`), where a stock Maxima
                        # evaluates the plain operator. In a question without a random call that is a difference of
                        # operator evaluation, not of the draw: it is listed, not counted as equal, and does not fail.
                        operators = [] if re.search(r'\brand\w*', variables) else [
                            d for d in differing if re.search(r'\bnoun(and|or|not)\b', str(d['native']))]
                        mismatches = [d for d in differing if d not in operators]
                        row.update(status='compared', seeds=seeds, variables=names, mismatches=mismatches, operatorDifferences=operators,
                                   values={str(s): {n: plain(env[s].get(n)) for n in names
                                                    if not any(d['seed'] == s and d['name'] == n for d in operators)} for s in seeds})
                report['questions'].append(row)
                print(json.dumps({k: row[k] for k in ('file', 'status') if k in row} | {'mismatches': len(row.get('mismatches', []))}), flush=True)
    compared = [r for r in report['questions'] if r['status'] == 'compared' and r['variables']]

    def counts(rows):
        # Raw: every equal (question, seed, variable). Distinct: a question is its variables and `simp` setting
        # (a corrected copy of a corpus question is the same question), a seed and a value are counted once per question.
        seeds = {(r['identity'], s) for r in rows for s in r['seeds']}
        values = {(r['identity'], s, n, v) for r in rows for s, vs in r['values'].items() for n, v in vs.items()}
        return {'questions': len(rows), 'seeds': sum(len(r['seeds']) for r in rows),
                'variables': sum(len(vs) for r in rows for vs in r['values'].values()),
                'operatorDifferences': sum(len(r['operatorDifferences']) for r in rows),
                'distinctQuestions': len({r['identity'] for r in rows}), 'distinctSeeds': len(seeds),
                'distinctValues': len(values)}

    report['summary'] = {**counts(compared),
                         'moodle': counts([r for r in compared if r['source'] == 'moodle']),
                         'project': counts([r for r in compared if r['source'] == 'project']),
                         'compared': len(compared),
                         'mismatchedQuestions': [r['file'] for r in compared if r['mismatches']],
                         'notPreparedNatively': sum(r['status'] == 'not prepared natively' for r in report['questions']),
                         'noDeployedSeeds': sum(r['status'] == 'no deployed seeds' for r in report['questions'])}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=1) + '\n')
    print(json.dumps(report['summary']))
    raise SystemExit(1 if report['summary']['mismatchedQuestions'] else 0)


if __name__ == '__main__':
    main()
