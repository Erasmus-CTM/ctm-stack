"""What stock STACK does with the trivial answers that score full marks in the engine's build: the ones that stopped it (reason overmark-answertest) and the ones that it
let through as the question's own (`overmarkAsAuthored`: the question gives them as written).

usage: python scripts/measure/oracle.py STACK_CLONE FILES.json MEASURE_DIR

Needs `php`, `maxima` (stock, with the libraries of the STACK clone), and a clone of STACK (the pin of this repository: `.cache/stack` in CI). For every row of
MEASURE_DIR/dyn-*.jsonl with `reason: overmark-answertest` or with `overmarkAsAuthored` the question is compiled with STACK's own PHP classes (oracle.php, no CAS) and its
variables, teacher's answers and response trees run in stock Maxima at seed 1, once with the teacher's answers and once for every answer that the engine's build named (the other
inputs keep the teacher's answers). The row written to MEASURE_DIR/oracle.jsonl has the key, the class of the build (`answertest` or `as-authored`) and the status
  stack-agrees   every named answer scores full marks in stock STACK too (the engine is not at fault; the question gives them),
  engine-only    some named answer scores less than full marks in stock STACK (a fault of the engine to look into, also for an answer that the build called as-authored),
  unconfirmed    the oracle could not decide (no tool, a question that STACK's compile or Maxima rejects, an error): nothing is claimed.
compare.py reads the file."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent


def verdict(engine_scores, stack_scores):
    """`stack-agrees`, `engine-only` or `unconfirmed` from the scores of the same answers in the engine (always 1 here) and in stock STACK (None: it could not say)."""
    if not stack_scores or any(score is None for score in stack_scores):
        return 'unconfirmed'
    return 'engine-only' if any(score < 1 - 1e-8 and engine > 1 - 1e-8 for engine, score in zip(engine_scores, stack_scores)) else 'stack-agrees'


def compile_question(stack, xml, name, work):
    work.mkdir(parents=True, exist_ok=True)
    config = (Path(stack) / 'api/config_sample.txt').read_text()
    for key, value in {'dirroot': str(Path(stack) / 'api'), 'dataroot': str(work / 'data')}.items():
        config = re.sub(r'\$CFG->' + key + r'\s*=.*?;', lambda match: '$CFG->' + key + ' = ' + json.dumps(value) + ';', config)
    (work / 'config.php').write_text(config)
    (work / 'run').mkdir(exist_ok=True)
    done = subprocess.run(['php', str(HERE / 'oracle.php'), str(Path(stack).resolve()), str(Path(xml).resolve()), name], capture_output=True, text=True, cwd=work / 'run', timeout=120)
    if done.returncode:
        raise RuntimeError(done.stderr[-500:] or 'php failed')
    return json.loads(done.stdout)


def maxima_script(stack, work, compiled, probes, seed=1):
    """The Maxima source: the question's variables, then every response tree once for the teacher's answers (index 0) and once for each probe (input, answer)."""
    userdir = work / 'userdir'
    userdir.mkdir(exist_ok=True)
    link = userdir / 'moodle-qtype_stack-master'
    if not link.exists():
        link.symlink_to(Path(stack).resolve())
    lines = ['maxima_userdir:"%s"$' % userdir, 'load("%s/stack/maxima/stacklocallinux.mac")$' % link, 'load("stackmaxima.mac")$',
             'make_complexJ("%s")$' % (compiled.get('complexno') or 'i'), 'stack_randseed(%d)$' % seed, 'simp:true$']
    if compiled['variables']:
        lines.append(compiled['variables'] + '$')
    lines += [tree['def'] + '$' for tree in compiled['trees'].values()]
    lines.append('simp:false$')
    teacher = compiled['teacher']
    for index, probe in enumerate([None] + list(probes)):
        assigns = ['%s:ev(%s,simp)' % (name, source) for name, source in teacher.items()]
        if probe:
            assigns.append('%s:%s' % probe)
        for name, tree in compiled['trees'].items():
            lines.append('block([%s],%s,ctm_r:errcatch(%s),printf(true,"R|%d|%s|~a~%%",if ctm_r=[] then "ERR" else string(second(first(ctm_r)))))$'
                         % (','.join(list(teacher) + ['ctm_r']), ','.join(assigns), tree['sig'], index, name))
    return '\n'.join(lines) + '\n'


def stack_scores(stack, work, compiled, probes):
    """The overall score of each probe in stock STACK (None where a tree gave an error), weighted by the values of the trees."""
    script = work / 'oracle.mac'
    script.write_text(maxima_script(stack, work, compiled, probes))
    out = subprocess.run(['maxima', '--very-quiet', '-b', str(script)], capture_output=True, text=True, timeout=600).stdout
    rows = {}
    for line in out.splitlines():
        if line.startswith('R|'):
            _, index, tree, value = line.split('|', 3)
            rows.setdefault(int(index), {})[tree] = value
    values = {name: tree['value'] for name, tree in compiled['trees'].items()}
    scores = []
    for index in range(1, len(probes) + 1):
        try:
            total = sum(values[name] * float(rows[index][name]) for name in values) / sum(values.values())
        except (KeyError, ValueError, ZeroDivisionError):
            total = None
        scores.append(total)
    return scores


def main(stack, files, measure):
    if not (shutil.which('php') and shutil.which('maxima')):
        sys.exit('oracle.py needs php and maxima on PATH')
    paths = {row['rel']: row['path'] for row in json.loads(Path(files).read_text())}
    out = open(Path(measure) / 'oracle.jsonl', 'w')
    for name in sorted(os.listdir(measure)):
        if not (name.startswith('dyn-') and name.endswith('.jsonl')):
            continue
        for line in open(Path(measure) / name):
            row = json.loads(line)
            named, kind = (row.get('overmarked'), 'answertest') if row.get('reason') == 'overmark-answertest' else (row.get('overmarkAsAuthored'), 'as-authored')
            if not named:
                continue
            key = row['key']
            status, detail = 'unconfirmed', ''
            try:
                with tempfile.TemporaryDirectory(prefix='oracle-') as temporary:
                    work = Path(temporary)
                    compiled = compile_question(stack, paths[key[0]], key[1], work)
                    probes = [(o['input'], o['answer']) for o in named]
                    scores = stack_scores(stack, work, compiled, probes)
                    status, detail = verdict([1] * len(probes), scores), scores
            except Exception as error:
                detail = str(error)[:200]
            out.write(json.dumps({'key': key, 'class': kind, 'status': status, 'stackScores': detail}) + '\n')
    out.close()


if __name__ == '__main__':
    main(*sys.argv[1:4])
