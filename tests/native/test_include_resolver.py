"""stack_include("<address>") and [[include src="<address>" /]]: the build resolves an address to a file of the pinned STACK release.

The mechanism is the one of stack_include_contrib (the text of the file comes from the runtime package, checked against the hashes of
stack-files.json; at most 8 files; no nesting; compiled as trusted code with the two relaxations of teacher-code.mjs). An address is only a way to name
the path of a file of the STACK repository; nothing is fetched, at build or at run time, and the branch or commit of the address does not select a
version. Refusals: another scheme, host or repository, an address that is not plain, a path with no hash, text that is not of the kind."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
NATIVE = ROOT / '_extensions/ctm-stack/native'
spec = importlib.util.spec_from_file_location('native_include_controls', NATIVE / 'compiler.py')
compiler = importlib.util.module_from_spec(spec)
spec.loader.exec_module(compiler)

RAW = 'https://raw.githubusercontent.com/maths/moodle-qtype_stack/'
PROOF = 'stack/maxima/contrib/prooflib.mac'


@pytest.mark.parametrize('address', [
    RAW + 'master/' + PROOF,
    RAW + '33383047af39c204bf4442802a058f8b918b2b1b/' + PROOF,
    RAW + 'feature/some-branch/' + PROOF,                       # a branch name holds slashes
    RAW + 'refs/heads/dev/' + PROOF,
    'https://github.com/maths/moodle-qtype_stack/blob/master/' + PROOF,
    'https://github.com/maths/moodle-qtype_stack/raw/v4.9.0/' + PROOF,
    'contrib://prooflib.mac',
    'contribl://prooflib.mac',
])
def test_an_address_of_the_stack_repository_names_the_file_of_the_pinned_release(address):
    assert compiler.include_path(address) == PROOF


@pytest.mark.parametrize('address,reason', [
    ('http://raw.githubusercontent.com/maths/moodle-qtype_stack/master/' + PROOF, 'scheme "http"'),
    ('ftp://raw.githubusercontent.com/maths/moodle-qtype_stack/master/' + PROOF, 'scheme "ftp"'),
    ('file:///etc/passwd', 'empty segment'),
    ('prooflib.mac', 'no scheme'),
    ('//raw.githubusercontent.com/maths/moodle-qtype_stack/master/' + PROOF, 'no scheme'),
    ('https://example.org/maths/moodle-qtype_stack/master/' + PROOF, 'host "example.org"'),
    ('https://raw.githubusercontent.com.evil.org/maths/moodle-qtype_stack/master/' + PROOF, 'host'),
    ('https://gist.githubusercontent.com/maths/moodle-qtype_stack/master/' + PROOF, 'host'),
    # a host that only ENDS in an allowed host is another host
    ('https://evilgithub.com/maths/moodle-qtype_stack/blob/master/' + PROOF, 'host "evilgithub.com"'),
    ('https://notraw.githubusercontent.com/maths/moodle-qtype_stack/master/' + PROOF, 'host "notraw.githubusercontent.com"'),
    ('https://xgithub.com/maths/moodle-qtype_stack/raw/master/' + PROOF, 'host'),
    # the ref is a segment that every address has: the path may not start right after the repository
    (RAW + PROOF, 'names no file'),
    ('https://github.com/maths/moodle-qtype_stack/blob/' + PROOF, 'names no file'),
    ('https://github.com/maths/moodle-qtype_stack/raw/' + PROOF, 'names no file'),
    ('https://raw.githubusercontent.com/mkraska/meclib/master/meclib.mac', 'repository "mkraska/meclib"'),
    ('https://raw.githubusercontent.com/maths/moodle-qtype_stack-fork/master/' + PROOF, 'repository'),
    ('https://raw.githubusercontent.com/Maths/moodle-qtype_stack/master/' + PROOF, 'repository'),
    ('https://github.com/mkraska/meclib/blob/master/meclib.mac', 'repository'),
    ('https://github.com/maths/moodle-qtype_stack/tree/master/' + PROOF, 'not the address of a file'),
    ('https://github.com/maths/moodle-qtype_stack/', 'empty segment'),
    ('https://raw.githubusercontent.com/maths/moodle-qtype_stack/master/stack/maxima/contrib/../stackmaxima.mac', 'dot'),
    ('https://raw.githubusercontent.com/maths/moodle-qtype_stack/master/stack/maxima/contrib/./prooflib.mac', 'dot'),
    ('https://raw.githubusercontent.com/maths/moodle-qtype_stack/../../' + PROOF, 'dot'),
    ('contrib://../prooflib.mac', 'dot'),
    ('contrib:///etc/passwd', 'empty segment'),
    ('contrib://~/prooflib.mac', 'not plain'),
    ('contrib://prooflib.mac?x=1', 'not plain'),
    (RAW + 'master/' + PROOF + '?raw=true', 'not plain'),
    (RAW + 'master/' + PROOF + '#L1', 'not plain'),
    (RAW + 'master/stack/maxima/contrib/%2e%2e/stackmaxima.mac', 'not plain'),
    ('https://user@raw.githubusercontent.com/maths/moodle-qtype_stack/master/' + PROOF, 'not plain'),
    ('https://user:pw@raw.githubusercontent.com/maths/moodle-qtype_stack/master/' + PROOF, 'not plain'),
    ('https://raw.githubusercontent.com:8443/maths/moodle-qtype_stack/master/' + PROOF, 'host'),
    (RAW + 'master\\' + PROOF, 'not plain'),
    (RAW + 'master/' + PROOF + ' ', 'not plain'),
    (RAW + 'master/stack/maxima/contrib/nothere.mac', 'hash'),
    (RAW + 'master/stack/maxima/contrib/prooflib.mac.bak', 'hash'),
    ('contrib://nothere.mac', 'hash'),
    ('', 'empty'),
    ('https://raw.githubusercontent.com/maths/moodle-qtype_stack/' + 'a/' * 250 + PROOF, 'longer than 400'),
])
def test_an_address_that_is_not_a_file_of_the_pinned_release_is_refused_with_the_reason(address, reason):
    with pytest.raises(compiler.IncludeRefused, match=reason):
        compiler.include_path(address)


def test_the_branch_of_an_address_does_not_select_the_version():
    # The content is the pinned release's, whatever the ref of the address says: the text is read once, from the hash list's file.
    paths = {compiler.include_path(RAW + ref + '/' + PROOF) for ref in ['master', 'dev', 'v1.0', '0' * 40, 'feature/x/y']}
    assert paths == {PROOF}


def test_an_address_in_the_feedback_variables_of_a_tree_is_read_like_one_in_the_question_variables(tmp_path):
    root, index = fragment_package(tmp_path, {PROOF: 'prooflib_marker:1;'})
    other = 'https://example.org/prooflib.mac'
    question_data = {'variables': '', 'prts': [{'name': 'a', 'feedbackvariables': 'stack_include("%s");' % (RAW + 'dev/' + PROOF)},
                                                {'name': 'b', 'feedbackvariables': 'stack_include("%s");stack_include_contrib("prooflib.mac");' % other}]}
    found = compiler.contrib_files(question_data, root, index)
    assert found[RAW + 'dev/' + PROOF] == 'prooflib_marker:1;'
    assert found[other]['refused'].startswith('the host "example.org" is not read')
    assert found['prooflib.mac'] == 'prooflib_marker:1;'
    # the same address in the question variables only is found too, and a question without any include gives nothing
    assert compiler.contrib_files({'variables': 'stack_include("%s");' % (RAW + 'dev/' + PROOF), 'prts': [{'name': 'a', 'feedbackvariables': ''}]}, root, index) == {RAW + 'dev/' + PROOF: 'prooflib_marker:1;'}
    assert compiler.contrib_files({'variables': '', 'prts': [{'name': 'a', 'feedbackvariables': ''}]}, root, index) == {}


def _package():
    root = os.environ.get('CTM_STACK_NATIVE_PACKAGE')
    if not root or not (Path(root) / 'stack' / PROOF).is_file():
        pytest.skip('set CTM_STACK_NATIVE_PACKAGE to the staged native runtime package')
    return Path(root)


def test_stack_include_reads_the_file_the_way_stack_include_contrib_does():
    root = _package()
    variables = 'stack_include_contrib("prooflib.mac");stack_include("%s");stack_include("https://example.org/prooflib.mac");' % (RAW + 'dev/' + PROOF)
    found = compiler.contrib_files({'variables': variables, 'prts': []}, root)
    assert found['prooflib.mac'] == found[RAW + 'dev/' + PROOF] and 'proof_assessment' in found['prooflib.mac']
    assert found['https://example.org/prooflib.mac']['refused'].startswith('the host "example.org" is not read')


def test_stack_include_is_for_the_code_of_the_contributed_folder_only():
    root = _package()
    for address, reason in [(RAW + 'master/stack/maxima/stackmaxima.mac', 'not Maxima code of stack/maxima/contrib/'),
                            (RAW + 'master/stack/maxima/contrib/prooflib_test.mac', 'not Maxima code'),
                            ('contrib://s_test.mac', 'hash')]:
        found = compiler.contrib_files({'variables': 'stack_include("%s");' % address, 'prts': []}, root)
        assert reason in found[address]['refused'], (address, found)


def test_a_file_that_differs_from_its_hash_is_not_included(tmp_path):
    root = _package()
    copy = tmp_path / 'package' / 'stack' / 'stack/maxima/contrib'
    copy.mkdir(parents=True)
    (copy / 'prooflib.mac').write_bytes((root / 'stack' / PROOF).read_bytes() + b'\nx:1;')
    with pytest.raises(ValueError, match='differs from the STACK source'):
        compiler.contrib_files({'variables': 'stack_include("contrib://prooflib.mac");', 'prts': []}, tmp_path / 'package')


# ---- [[include src="..." /]]: the text of a fragment, with an index that holds a fragment (the pinned release holds no CASText file) ---------------------

def fragment_package(tmp_path, files):
    index, root = {}, tmp_path / 'package'
    for path, text in files.items():
        data = text.encode('utf-8')
        (root / 'stack' / path).parent.mkdir(parents=True, exist_ok=True)
        (root / 'stack' / path).write_bytes(data)
        index[path] = {'path': path, 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
    return root, index


def question(text, **more):
    return {'name': 'Q', 'questiontext': text, 'generalfeedback': '', 'specificfeedback': '', 'questionnote': '', 'prts': [
        {'name': 'prt1', 'nodes': [{'true': {'feedback': more.get('true', '')}, 'false': {'feedback': more.get('false', '')}}]}], **{k: v for k, v in more.items() if k in ('generalfeedback',)}}


pytest.importorskip('ctm_checkers.stack.importer')
from ctm_checkers.stack.importer import UnsupportedQuestion  # noqa: E402

FRAGMENT = 'stack/castext/help.txt'


def test_a_fragment_replaces_its_block_in_every_text_of_the_question(tmp_path):
    root, index = fragment_package(tmp_path, {FRAGMENT: '<b>Hint</b> \\(x^2\\) {@a@}'})
    address = RAW + 'dev/' + FRAGMENT
    q = question('Before [[include src="%s" /]] after [[input:ans1]]' % address, true='Yes [[include src="%s"/]]' % address,
                 generalfeedback='[[include src="%s" /]]' % address)
    compiler.castext_includes(q, root, index)
    assert q['questiontext'] == 'Before <b>Hint</b> \\(x^2\\) {@a@} after [[input:ans1]]'
    assert q['prts'][0]['nodes'][0]['true']['feedback'] == 'Yes <b>Hint</b> \\(x^2\\) {@a@}'
    assert q['generalfeedback'] == '<b>Hint</b> \\(x^2\\) {@a@}'
    # a question without a block is left as it is
    plain = question('No block')
    assert compiler.castext_includes(plain, root, index) == question('No block')


@pytest.mark.parametrize('block,reason', [
    ('[[include src="https://example.org/x.txt" /]]', 'host "example.org"'),
    ('[[include src="https://raw.githubusercontent.com/mkraska/meclib/master/meclib.js" /]]', 'repository "mkraska/meclib"'),
    ('[[include src="contrib://../x.txt" /]]', 'dot'),
    ('[[include src="%s?x=1" /]]' % (RAW + 'dev/' + FRAGMENT), 'not plain'),
    ('[[include src="%s" /]]' % (RAW + 'dev/stack/castext/other.txt'), 'hash'),
    ('[[include src="%s" /]]' % (RAW + 'dev/' + PROOF), 'not a text fragment'),
    ('[[include src="%s" /]]' % (RAW + 'dev/stack/castext/nested.txt'), 'holds no [[ block'),
    ('[[include src=%s /]]' % (RAW + 'dev/' + FRAGMENT), 'one quoted address'),
    ('[[include src="%s"]]' % (RAW + 'dev/' + FRAGMENT), 'one quoted address'),
    ('[[ include src="%s" ]][[/include]]' % (RAW + 'dev/' + FRAGMENT), 'one quoted address'),
    ('[[include src="%s" other="1" /]]' % (RAW + 'dev/' + FRAGMENT), 'one quoted address'),
    ('[[include/]]', 'one quoted address'),
])
def test_a_block_that_does_not_name_a_fragment_of_the_pinned_release_is_refused(tmp_path, block, reason):
    root, index = fragment_package(tmp_path, {FRAGMENT: 'text', PROOF: 'code', 'stack/castext/nested.txt': '[[include src="contrib://a.txt" /]]'})
    with pytest.raises(UnsupportedQuestion, match=reason.replace('[', r'\[')):
        compiler.castext_includes(question(block), root, index)


def test_at_most_eight_blocks(tmp_path):
    root, index = fragment_package(tmp_path, {FRAGMENT: 'x'})
    block = '[[include src="%s" /]]' % (RAW + 'dev/' + FRAGMENT)
    compiler.castext_includes(question(block * 8), root, index)
    with pytest.raises(UnsupportedQuestion, match='at most 8'):
        compiler.castext_includes(question(block * 9), root, index)


def test_a_fragment_that_differs_from_its_hash_is_not_included(tmp_path):
    root, index = fragment_package(tmp_path, {FRAGMENT: 'text'})
    (root / 'stack' / FRAGMENT).write_bytes(b'other text')
    with pytest.raises(ValueError, match='differs from the STACK source'):
        compiler.castext_includes(question('[[include src="%s" /]]' % (RAW + 'dev/' + FRAGMENT)), root, index)


def test_the_hash_the_size_and_the_bound_of_a_file_each_stop_it(tmp_path):
    address = '[[include src="%s" /]]' % (RAW + 'dev/' + FRAGMENT)
    # the same size, other bytes: only the hash tells
    root, index = fragment_package(tmp_path / 'a', {FRAGMENT: 'text'})
    (root / 'stack' / FRAGMENT).write_bytes(b'tex!')
    with pytest.raises(ValueError, match='differs from the STACK source'):
        compiler.castext_includes(question(address), root, index)
    # the right bytes, a size that the list does not record: only the size tells
    root, index = fragment_package(tmp_path / 'b', {FRAGMENT: 'text'})
    index[FRAGMENT]['bytes'] = 5
    with pytest.raises(ValueError, match='differs from the STACK source'):
        compiler.castext_includes(question(address), root, index)
    # a file over the bound, with a list that records it as it is
    root, index = fragment_package(tmp_path / 'c', {FRAGMENT: 'x' * 65537})
    with pytest.raises(ValueError, match='differs from the STACK source'):
        compiler.castext_includes(question(address), root, index)
    root, index = fragment_package(tmp_path / 'd', {FRAGMENT: 'x' * 65536})
    assert compiler.castext_includes(question(address), root, index)['questiontext'] == 'x' * 65536


def test_the_pinned_release_holds_no_castext_fragment_so_a_real_build_refuses_every_block():
    index = compiler.pinned_files()
    assert not [p for p in index if compiler.CASTEXT_FILE.fullmatch(p)], 'a text fragment is now in stack-files.json: review the include documentation'
    with pytest.raises(UnsupportedQuestion, match='hash'):
        compiler.castext_includes(question('[[include src="%s" /]]' % (RAW + 'master/stack/castext/help.txt')))


# ---- the text of a fragment goes through what any author CASText goes through --------------------------------------------------------------------------

def model_of(tmp_path, text, root=None, index=None):
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    from test_php_parity_engine import make, input_xml, prt_xml
    path = tmp_path / 'q.xml'
    path.write_text(make([input_xml('ans1', '1')], [prt_xml('prt1', 'ans1', '1')], text=text))
    question, _ = compiler.model(path, 'Parity')
    if root is not None:
        compiler.castext_includes(question, root, index, 'Parity')
    return question


def compile_ir(question):
    import subprocess
    result = subprocess.run([os.environ.get('CTM_STACK_NODE', 'node'), str(NATIVE / 'compile-question.mjs'), '--compile-ir'],
                            input=json.dumps({'question': question, 'includes': {}}), capture_output=True, text=True, timeout=60)
    return result


@pytest.mark.parametrize('fragment', [
    '<b>x</b> \\(y^2\\) {@1+1@} text',
])
def test_an_included_fragment_compiles_as_the_text_of_the_question_does(tmp_path, fragment):
    root, index = fragment_package(tmp_path, {FRAGMENT: fragment})
    address = RAW + 'dev/' + FRAGMENT
    included = model_of(tmp_path, 'A [[include src="%s" /]] B' % address, root, index)
    direct = model_of(tmp_path, 'A ' + fragment + ' B')
    assert included['questiontext'] == direct['questiontext']
    one, two = compile_ir(included), compile_ir(direct)
    assert one.returncode == 0 and two.returncode == 0, (one.stderr[-500:], two.stderr[-500:])
    assert one.stdout == two.stdout


@pytest.mark.parametrize('fragment,message', [
    ('{@eval_string("1")@}', 'evaluates Lisp or Maxima text'),
    ('{@system("id")@}', 'system'),
    ('{@stack_include("https://example.org/x.mac")@}', 'stack_include'),
    ('{@stack_unit_si_declare(true)@}', 'stack_unit_si_declare'),
    ('\\(\\href{javascript:alert(1)}{x}\\)', 'TeX'),
    ('\\(\\require{ams}\\)', 'TeX'),
    ('\\(\\unicode{x41}\\)', 'TeX'),
    ('\\(\\def\\a{b}\\)', 'TeX'),
])
def test_an_included_fragment_meets_the_guards_of_the_texts_of_the_question(tmp_path, fragment, message):
    root, index = fragment_package(tmp_path, {FRAGMENT: fragment})
    address = RAW + 'dev/' + FRAGMENT
    direct = compile_ir(model_of(tmp_path, 'A ' + fragment + ' B'))
    assert direct.returncode != 0, 'the guard does not stop this text in a question text of its own: ' + fragment
    included = compile_ir(model_of(tmp_path, 'A [[include src="%s" /]] B' % address, root, index))
    assert included.returncode != 0 and message.lower() in included.stderr.lower(), (fragment, included.stderr[-400:])
    assert message.lower() in direct.stderr.lower(), direct.stderr[-400:]


@pytest.mark.parametrize('wrap', ['[[comment]]%s[[/comment]]', '[[escape]]%s[[/escape]]'])
def test_an_include_inside_a_comment_or_an_escape_is_the_text_of_that_block_and_cannot_close_it(tmp_path, wrap):
    # The block is expanded as the text that stands there: the fragment of the file holds no [[ block, so it cannot end the comment or the escape.
    root, index = fragment_package(tmp_path, {FRAGMENT: 'plain <b>x</b>', 'stack/castext/closing.txt': '[[/comment]][[/escape]] <script>1</script>'})
    included = model_of(tmp_path, 'A ' + wrap % ('[[include src="%s" /]]' % (RAW + 'dev/' + FRAGMENT)) + ' B', root, index)
    assert wrap % 'plain <b>x</b>' in included['questiontext'] and compile_ir(included).returncode == 0
    with pytest.raises(UnsupportedQuestion, match='no \\[\\[ block of its own'):
        model_of(tmp_path, 'A ' + wrap % '[[include src="%s" /]]' % (RAW + 'dev/stack/castext/closing.txt'), root, index)


def test_an_include_block_that_no_build_expanded_is_refused_by_the_compiler(tmp_path):
    result = compile_ir(model_of(tmp_path, 'A [[include src="contrib://prooflib.mac" /]] B'))
    assert result.returncode != 0 and 'include' in result.stderr.lower(), result.stderr[-400:]
