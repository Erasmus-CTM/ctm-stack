"""STACK PHP parity (batch 1), build side: what the native frontend reads from the XML, without a Wasm startup.

PHP references (commit 3338304): stack/options.class.php (question options), stack/cas/cassecurity.class.php
(forbidden words), questiontype.php import_xml_input (input defaults), stack/input/inputbase.class.php (input
options allowempty, hideanswer), question files of the Moodle XML format (@@PLUGINFILE@@)."""
import base64
import importlib.util
import os
from pathlib import Path
import xml.etree.ElementTree as ET
import pytest

ROOT=Path(__file__).resolve().parents[2]
NATIVE=ROOT/'_extensions/ctm-stack/native'
spec=importlib.util.spec_from_file_location('native_frontend_php_parity',NATIVE/'compiler.py')
compiler=importlib.util.module_from_spec(spec);spec.loader.exec_module(compiler)
SOURCE=Path(os.environ.get('CTM_CHECKERS_SOURCE',ROOT/'_ctm-checkers-source'))/'examples/stack/polynomial-expansion.xml'
pytestmark=pytest.mark.skipif(not SOURCE.is_file(),reason='ctm-checkers source is absent; set CTM_CHECKERS_SOURCE')
PNG=b'\x89PNG\r\n\x1a\n'+b'\0'*32


def build(tmp_path,*,question=None,input=None,text=None,files=()):
    tree=ET.parse(SOURCE);element=tree.getroot().find('question')
    for key,value in (question or {}).items():
        node=element.find(key)
        if node is None:node=ET.SubElement(element,key)
        node.text=value
    first=element.find('input')
    for key,value in (input or {}).items():
        node=first.find(key)
        if node is None:node=ET.SubElement(first,key)
        node.text=value
    if text:element.find('questiontext/text').text+=text
    for name,data,extra in files:
        file=ET.SubElement(element.find('questiontext'),'file',{'name':name,'path':'/','encoding':'base64',**extra})
        file.text=base64.b64encode(data).decode()
    target=tmp_path/'question.xml';tree.write(target,encoding='unicode')
    files_out={}
    return compiler.model(target,element.findtext('name/text'),files_out=files_out)[0],files_out


def refuses(tmp_path,pattern,**kwargs):
    from ctm_checkers.stack.importer import UnsupportedQuestion
    with pytest.raises(UnsupportedQuestion,match=pattern):
        build(tmp_path,**kwargs)


def test_question_options_are_read_and_default_options_are_not_recorded(tmp_path):
    question,_=build(tmp_path)
    assert question['options']=={'multiplicationsign':'none'}   # the example sets this one; the others are defaults
    question,_=build(tmp_path,question={'multiplicationsign':'cross','complexno':'symj','matrixparens':'(','sqrtsign':'0'})
    assert question['options']=={'multiplicationsign':'cross','complexno':'symj','matrixparens':'(','sqrtsign':'0'}
    refuses(tmp_path,'does not apply it to the TeX',question={'decimals':','})
    refuses(tmp_path,'does not apply it to the TeX',question={'scientificnotation':'E'})
    refuses(tmp_path,'complexno',question={'complexno':'k'})


def test_forbidden_words_are_expanded_as_stack_does(tmp_path):
    question,_=build(tmp_path,input={'forbidwords':'[[BASIC-TRIG]], int, Sin'})
    words=question['inputs'][0]['forbiddenWords']
    assert 'atan2' in words and 'integrate' in words and 'nounint' in words and 'Sin' in words and 'sin' in words


def test_validation_defaults_of_stack(tmp_path):
    question,_=build(tmp_path)
    assert question['inputs'][0]['mustverify'] is True and question['inputs'][0]['showvalidation'] is True
    question,_=build(tmp_path,input={'showvalidation':'3','syntaxattribute':'1','syntaxhint':'a+b'})
    item=question['inputs'][0]
    assert item['validationstyle']==3 and item['syntaxattribute']==1 and item['syntaxhint']=='a+b'


def test_allowempty_is_for_string_algebraic_numerical_and_choice_inputs(tmp_path):
    # algebraic and numerical read an empty answer as EMPTYANSWER (batch 9); a matrix input does not yet
    for kind in ('algebraic','numerical'):
        question,_=build(tmp_path,input={'type':kind,'options':'allowempty'})
        assert question['inputs'][0]['inputoptions']=={'allowempty':True}
    refuses(tmp_path,'allowempty is supported on algebraic, numerical, string, free text, notes, Parsons and choice inputs only',input={'type':'matrix','options':'allowempty'})
    question,_=build(tmp_path,input={'type':'string','options':'allowempty,hideanswer'})
    assert question['inputs'][0]['inputoptions']=={'allowempty':True,'hideanswer':True}
    for kind, options in (('freetext', 'allowempty,manualgraded:false'), ('notes', 'allowempty')):
        question,_=build(tmp_path,input={'type':kind,'options':options})
        assert question['inputs'][0]['inputoptions']=={'allowempty':True}


def test_a_free_text_input_is_graded_by_hand_unless_the_question_says_manualgraded_false(tmp_path):
    # freetext.class.php: `manualgraded` is true by default for this input (question.php: such a question is not graded by the engine)
    refuses(tmp_path,"input option 'manualgraded' is unsupported",input={'type':'freetext','options':''})
    refuses(tmp_path,"input option 'manualgraded' is unsupported",input={'type':'freetext','options':'manualgraded:true'})
    refuses(tmp_path,"input option 'manualgraded' is unsupported",input={'type':'freetext','options':'hideanswer,manualgraded'})
    refuses(tmp_path,"input option 'manualgraded' is unsupported",input={'type':'algebraic','options':'manualgraded:true'})
    for kind in ('freetext','string'):
        question,_=build(tmp_path,input={'type':kind,'options':'manualgraded:false'})
        assert question['inputs'][0].get('inputoptions',{})=={}


def test_foreach_is_refused_early(tmp_path):
    refuses(tmp_path,'Unsupported native block.*foreach',text='[[foreach x="[1,2]"]]{@x@}[[/foreach]]')


def test_embedded_files_are_decoded_and_the_texts_point_to_them(tmp_path):
    question,files=build(tmp_path,text=' <img src="@@PLUGINFILE@@/pic.png"> <img src="@@PLUGINFILE@@/my%20pic.png">',
        files=[('pic.png',PNG,{}),('my pic.png',PNG+b'x',{})])
    published=[f['published'] for f in question['files']]
    assert len(published)==2 and set(published)==set(files)
    assert '@@PLUGINFILE@@' not in question['questiontext']
    assert all(compiler.FILE_PLACEHOLDER+name in question['questiontext'] for name in published)
    assert all(re.fullmatch(r'[0-9a-f]{8}-[A-Za-z0-9._-]+',name) for name in published)


import re  # noqa: E402


@pytest.mark.parametrize('name,data,extra,reason',[
    ('x/../y.png',PNG,{},'unsafe file name'),('a/b.png',PNG,{},'unsafe file name'),('x.exe',b'MZ',{},'not supported'),
    ('x.html',b'<p>',{},'not supported'),('x.png',b'not a png',{},'does not look like'),
    ('x.png',PNG,{'encoding':'quoted'},'only base64'),('x.png',PNG,{'path':'/sub/'},'folders'),
    ('x.svg',b'<svg><script>alert(1)</script></svg>',{},'not plain SVG'),
    ('x.png',b'\x89PNG\r\n\x1a\n'+b'0'*(2*1024*1024+1),{},'larger than'),
])
def test_unsafe_files_stop_the_build(tmp_path,name,data,extra,reason):
    refuses(tmp_path,reason,files=[(name,data,extra)])


def test_odd_file_names_are_sanitized_for_publication(tmp_path):
    question,files=build(tmp_path,text=' <img src="@@PLUGINFILE@@/a%5Eb..png"> <img src="@@PLUGINFILE@@/e^t.svg">',
        files=[('a^b..png',PNG,{}),('e^t.svg',b'<svg xmlns="http://www.w3.org/2000/svg"/>',{})])
    assert all(re.fullmatch(r'[0-9a-f]{8}-[A-Za-z0-9._-]+',n) and '..' not in n for n in files)
    assert '@@PLUGINFILE@@' not in question['questiontext']


def test_a_reference_to_a_missing_file_stops_the_build(tmp_path):
    refuses(tmp_path,'refers to a file',text=' <img src="@@PLUGINFILE@@/missing.png">')


def test_a_plain_svg_and_an_audio_file_are_accepted(tmp_path):
    question,files=build(tmp_path,files=[('a.svg',b'<svg xmlns="http://www.w3.org/2000/svg"/>',{}),('s.mp3',b'ID3\x04\0\0',{})])
    assert [f['type'] for f in question['files']]==['image/svg+xml','audio/mpeg']


SVG='<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" xmlns:s="http://www.w3.org/2000/svg">%s</svg>'
XHTML='xmlns:h="http://www.w3.org/1999/xhtml"'


@pytest.mark.parametrize('body',[
    '<script>alert(1)</script>',
    '<s:script>alert(document.domain)</s:script>',
    '<a xlink:href="&#106;avascript:alert(1)"><text y="20">x</text></a>',
    '<a href="jav&#x61;script:alert(1)"><text y="20">x</text></a>',
    '<h:div %s><h:img src="x" onerror="alert(1)"/></h:div>'%XHTML,
    '<h:script %s>alert(1)</h:script>'%XHTML,
    '<set attributeName="onmouseover" to="alert(1)"/>',
    '<a><animate attributeName="href" values="&#x6a;avascript:alert(1)"/><text y="20">x</text></a>',
    '<a><animate attributeName="xlink:href" values="javascript:alert(1)"/></a>',
    '<rect width="1" height="1" onclick="alert(1)"/>',
    '<rect width="1" height="1" ONLOAD="alert(1)"/>',
    '<foreignObject><p xmlns="http://www.w3.org/1999/xhtml">x</p></foreignObject>',
    '<image href="http://example.org/x.png"/>',
    '<use xlink:href="http://example.org/x.svg#a"/>',
    '<style>@import url(http://example.org/x.css);</style>',
    '<rect style="fill:url(http://example.org/x)"/>',
    '<iframe/>', '<audio/>', '<handler/>',
])
def test_an_svg_with_active_content_stops_the_build(tmp_path,body):
    refuses(tmp_path,'not plain SVG',files=[('x.svg',(SVG%body).encode(),{})])


def test_an_svg_with_an_entity_or_a_style_sheet_instruction_stops_the_build(tmp_path):
    refuses(tmp_path,'not plain SVG',files=[('x.svg',b'<?xml version="1.0"?><!DOCTYPE svg [<!ENTITY a "b">]>'+(SVG%'<text>&a;</text>').encode(),{})])
    refuses(tmp_path,'not plain SVG',files=[('x.svg',b'<?xml-stylesheet href="x.css"?>'+(SVG%'').encode(),{})])
    refuses(tmp_path,'not plain SVG',files=[('x.svg',b'<svg xmlns="http://www.w3.org/2000/svg"><g>',{})])


def test_an_inkscape_svg_with_metadata_is_accepted(tmp_path):
    body=('<defs/><sodipodi:namedview xmlns:sodipodi="http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd" '
          'xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" inkscape:zoom="2"/>'
          '<metadata><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns:dc="http://purl.org/dc/elements/1.1/">'
          '<dc:title>t</dc:title></rdf:RDF></metadata><g><path d="M0 0L1 1" style="fill:none;stroke:#000"/>'
          '<use xlink:href="#a"/><a xlink:href="https://example.org/"><text>x</text></a></g>')
    question,files=build(tmp_path,files=[('a.svg',(SVG%body).encode(),{})])
    assert [f['type'] for f in question['files']]==['image/svg+xml']


def test_two_files_of_one_name_with_different_contents_stop_the_build(tmp_path):
    refuses(tmp_path,'two files of this name have different contents',files=[('a.png',PNG,{}),('a.png',PNG+b'1',{})])


def test_two_files_of_one_name_with_the_same_contents_are_one_file(tmp_path):
    question,files=build(tmp_path,files=[('a.png',PNG,{}),('a.png',PNG,{})])
    assert len(question['files'])==1


def test_the_parity_report_names_no_folder_of_the_machine():
    spec=importlib.util.spec_from_file_location('native_parity_report',ROOT/'tests/native/parity.py')
    parity=importlib.util.module_from_spec(spec);spec.loader.exec_module(parity)
    text=parity.short('UnsupportedQuestion: Q: authoring names: /tmp/claude-0/-home-x/scratchpad/w1/ctm-checkers/examples/stack/corpus/Q-1.xml: Q: questionvariables/statement[3]: bad')
    assert text=='UnsupportedQuestion: Q: authoring names: examples/stack/corpus/Q-1.xml: Q: questionvariables/statement[3]: bad'
    assert parity.short('failed in /home/runner/work/x/y/file.py: boom')=='failed in file.py: boom'
