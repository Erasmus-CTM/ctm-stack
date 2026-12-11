"""Structural input and author-service diagnostics, without a Wasm startup."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET
import pytest

ROOT=Path(__file__).resolve().parents[2]
NATIVE=ROOT/'_extensions/ctm-stack/native'
spec=importlib.util.spec_from_file_location('native_frontend_controls',NATIVE/'compiler.py')
compiler=importlib.util.module_from_spec(spec);spec.loader.exec_module(compiler)


def test_nested_list_text_is_not_mistaken_for_a_castext_block(tmp_path):
    source=Path(os.environ.get('CTM_CHECKERS_SOURCE',ROOT/'_ctm-checkers-source'))/'examples/stack/polynomial-expansion.xml'
    if not source.is_file():
        pytest.skip('ctm-checkers source is absent; set CTM_CHECKERS_SOURCE to its checkout for XML frontend tests')
    tree=ET.parse(source)
    question=tree.getroot().find('question')
    question.find('questiontext/text').text=r'Compare \([[a,b],[c,d]]\). [[input:ans]] [[validation:ans]]'
    target=tmp_path/'question.xml';tree.write(target,encoding='unicode')
    model,_=compiler.model(target,question.findtext('name/text'))
    assert '[[a,b]' in model['questiontext']


def test_failed_server_request_exits_even_when_the_input_pipe_stays_open():
    child=subprocess.Popen([os.environ.get('CTM_STACK_NODE','node'),str(NATIVE/'compile-question.mjs'),'--server'],
        stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    try:
        child.stdin.write((json.dumps({'id':1,'request':{'schema':999}})+'\n').encode())
        child.stdin.flush()
        assert child.wait(timeout=5)==1
        assert b'Expected an installed STACK wheel hash' in child.stderr.read()
        assert child.stdout.read()==b''
    finally:
        if child.poll() is None:child.kill();child.wait()
        child.stdin.close();child.stdout.close();child.stderr.close()


@pytest.mark.parametrize('words',['af','tellsimpafter','deltax, lsum','apply','ctm_x'])
def test_an_allowed_word_that_names_something_the_engine_never_runs_stops_the_build(tmp_path,words):
    source=Path(os.environ.get('CTM_CHECKERS_SOURCE',ROOT/'_ctm-checkers-source'))/'examples/stack/polynomial-expansion.xml'
    if not source.is_file():
        pytest.skip('ctm-checkers source is absent; set CTM_CHECKERS_SOURCE to its checkout for XML frontend tests')
    tree=ET.parse(source)
    question=tree.getroot().find('question')
    question.find('input/allowwords').text=words
    target=tmp_path/'question.xml';tree.write(target,encoding='unicode')
    with pytest.raises(Exception,match='is not supported: it names a function or a variable that the native engine never runs'):
        compiler.model(target,question.findtext('name/text'))


def _package():
    root=os.environ.get('CTM_STACK_NATIVE_PACKAGE')
    if not root or not (Path(root)/'stack/stack/maxima/contrib/prooflib.mac').is_file():
        pytest.skip('set CTM_STACK_NATIVE_PACKAGE to the staged native runtime package')
    return Path(root)


def test_included_contrib_files_are_the_ones_of_the_runtime_package(tmp_path):
    root=_package()
    assert compiler.contrib_files({'variables':'x:1;'},root)=={}
    found=compiler.contrib_files({'variables':'stack_include_contrib("prooflib.mac");','prts':[]},root)
    assert list(found)==['prooflib.mac'] and 'proof_assessment' in found['prooflib.mac']
    # a name that is not a file of the package, a test file and a path out of the folder are left out (the compiler then refuses the call by name)
    for name in ['nothere.mac','prooflib_test.mac','../proof.mac','a/b/c.mac','proof lib.mac']:
        assert compiler.contrib_files({'variables':'stack_include_contrib("%s");'%name,'prts':[]},root)=={},name
    # a file that is not the one of the pinned STACK source is refused
    copy=tmp_path/'package'
    target=copy/'stack/stack/maxima/contrib'
    target.mkdir(parents=True)
    (target/'prooflib.mac').write_bytes((root/'stack/stack/maxima/contrib/prooflib.mac').read_bytes()+b'\n')
    with pytest.raises(ValueError,match='differs from the STACK source'):
        compiler.contrib_files({'variables':'stack_include_contrib("prooflib.mac");','prts':[]},copy)
