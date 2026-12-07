"""Question display options: the native engine against a stock Maxima that loads the unchanged STACK library.

STACK runs stack_options::get_cas_commands before each CAS session (stack/options.class.php, commit 3338304):
make_multsgn, make_complexJ, make_arccos, make_logic, texput_decimal, texput_scientificnotation as function calls
with the option's value as a string, and sqrtdispflag and lmxchar as variables. The reference session here runs
exactly those commands and prints tex1 of each expression with simp:false; the native engine renders the same
expressions in a question's text ({@...@}). The options decimals ',' and scientificnotation 'E' are not in the list: the owned runtime does not apply them
(stock Maxima writes 2{,}5, the runtime 2.5), so the build refuses them (compiler.py). Needs `maxima` on PATH, STACK's source (.cache/stack or CTM_STACK_SOURCE)
and the staged runtime (CTM_STACK_NATIVE_PACKAGE), like deployed-seeds.py."""
import importlib.util
import os
from pathlib import Path
import re
import shutil
import subprocess
import pytest

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = os.environ.get('CTM_STACK_NATIVE_PACKAGE')
STACK = Path(os.environ.get('CTM_STACK_SOURCE', ROOT / '.cache/stack'))
pytestmark = pytest.mark.skipif(not (shutil.which('maxima') and (STACK / 'stack/maxima/stackmaxima.mac').is_file()
    and PACKAGE and (Path(PACKAGE) / 'package.json').is_file()), reason='needs maxima, the STACK source and the staged runtime')
import sys  # noqa: E402
sys.path.insert(0, str(ROOT / 'tests/native'))
from test_php_parity_engine import input_xml, prt_xml, make, run  # noqa: E402

EXPRESSIONS = ['2*3', '2*x', 'x*y', '2.5*3', 'matrix([1,2],[3,4])', '%i*x', 'acos(x)', 'asinh(x)', 'sqrt(x)', 'a nounand b',
               'a nounor b', '1.5', '2^3*y']
SETTERS = {'decimals': 'texput_decimal', 'scientificnotation': 'texput_scientificnotation', 'multiplicationsign': 'make_multsgn',
           'complexno': 'make_complexJ', 'inversetrig': 'make_arccos', 'logicsymbol': 'make_logic'}
DEFAULTS = {'decimals': '.', 'scientificnotation': '*10', 'multiplicationsign': 'dot', 'complexno': 'i', 'inversetrig': 'cos-1',
            'logicsymbol': 'lang', 'sqrtsign': '1', 'matrixparens': '['}
CASES = [{}, {'multiplicationsign': 'cross'}, {'multiplicationsign': 'onum'}, {'multiplicationsign': 'none'}, {'multiplicationsign': 'space'},
         {'complexno': 'j'}, {'complexno': 'symi'}, {'complexno': 'symj'},
         {'inversetrig': 'acos'}, {'inversetrig': 'arccos'}, {'inversetrig': 'arsinh'}, {'logicsymbol': 'symbol'},
         {'sqrtsign': '0'}, {'matrixparens': '('}, {'matrixparens': ''}, {'matrixparens': '{'}, {'matrixparens': '|'}]


def stock(tmp_path, options):
    """tex1 of each expression in a stock Maxima session that runs get_cas_commands for these options."""
    userdir = tmp_path / 'userdir'; userdir.mkdir(exist_ok=True)
    link = userdir / 'moodle-qtype_stack-master'
    if not link.exists():
        link.symlink_to(STACK.resolve())
    (tmp_path / 'tmp').mkdir(exist_ok=True)
    chosen = {**DEFAULTS, **options}
    commands = [f'{SETTERS[k]}("{chosen[k]}")$' for k in SETTERS]
    commands += [f'sqrtdispflag:{"true" if chosen["sqrtsign"] == "1" else "false"}$', f'lmxchar:"{chosen["matrixparens"]}"$', 'simp:false$']
    lines = [f'maxima_userdir:"{userdir}"$', f'load("{link}/stack/maxima/stacklocallinux.mac")$', 'load("stackmaxima.mac")$', *commands]
    for index, expression in enumerate(EXPRESSIONS):
        lines.append(f'printf(true,"R|{index}|~a~%",block([r:errcatch(tex1({expression}))],if r=[] then "ERROR" else first(r)))$')
    script = tmp_path / 'run.mac'; script.write_text('\n'.join(lines) + '\n')
    out = subprocess.run(['maxima', '--very-quiet', '-b', str(script)], capture_output=True, text=True, timeout=600).stdout
    values = {int(m[1]): m[2] for m in (re.match(r'R\|(\d+)\|(.*)$', line) for line in out.splitlines()) if m}
    assert len(values) == len(EXPRESSIONS), out[-2000:]
    # STACK's PHP replaces the language markers of the logical operators; the engine does so from its catalogue (English).
    words = {'!AND!': 'and', '!OR!': 'or', '!NOT!': 'not'}
    return [re.sub(r'\s+', '', re.sub('!AND!|!OR!|!NOT!', lambda m: words[m[0]], values[i])) for i in range(len(EXPRESSIONS))]


def native(tmp_path, options):
    text = ''.join(' [[%d]]\\({@e%d@}\\)' % (i, i) for i in range(len(EXPRESSIONS)))
    variables = ''.join(f'e{i}:{e};' for i, e in enumerate(EXPRESSIONS))
    xml = make([input_xml('a', '1')], [prt_xml('pa', 'a', '1')], variables=variables, text=text, simplify='0',
               options=''.join(f'<{k}>{v}</{k}>' for k, v in options.items()))
    html = run(tmp_path, xml, [])['plan']['question_html']
    found = dict(re.findall(r'\[\[(\d+)\]\]\\\(\{(.*?)\}\\\)', html, re.S))
    assert len(found) == len(EXPRESSIONS), html
    return [re.sub(r'\s+', '', found[str(i)]) for i in range(len(EXPRESSIONS))]


@pytest.mark.parametrize('options', CASES, ids=lambda o: ','.join(f'{k}={v}' for k, v in o.items()) or 'defaults')
def test_native_tex_equals_stock_stack_maxima(tmp_path, options):
    assert native(tmp_path, options) == stock(tmp_path, options)
