"""STACK PHP parity (batch 1) against the real native engine (Maxima runtime-v4).

PHP references (commit 3338304): question.php (has_necessary_prt_inputs, get_prt_result), stack/options.class.php
(get_cas_commands), stack/input/inputbase.class.php (blank, mustverify, syntax hint), stack/cas/cassecurity.class.php
(forbidden words), stack/questiontestresult.php (test comparison). The tests need a staged runtime-v4
(CTM_STACK_NATIVE_PACKAGE) and the installed ctm-checkers parts, like the other native integration tests."""
import hashlib
import re
import importlib.util
import inspect
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile
from xml.sax.saxutils import escape
import pytest

ROOT=Path(__file__).resolve().parents[2]
NATIVE=ROOT/'_extensions/ctm-stack/native'
PACKAGE=os.environ.get('CTM_STACK_NATIVE_PACKAGE')
FOLDER=os.environ.get('CTM_CHECKERS_FOLDER')
pytestmark=pytest.mark.skipif(not(PACKAGE and (Path(PACKAGE)/'package.json').is_file() and FOLDER),
    reason='needs CTM_STACK_NATIVE_PACKAGE (staged runtime-v4) and CTM_CHECKERS_FOLDER')
spec=importlib.util.spec_from_file_location('native_php_parity_engine',NATIVE/'compiler.py')
compiler=importlib.util.module_from_spec(spec);spec.loader.exec_module(compiler)


def input_xml(name,tans,type='algebraic',**extra):
    fields=dict(boxsize='15',strictsyntax='1',insertstars='0',syntaxhint='',syntaxattribute='0',forbidwords='',allowwords='',
        forbidfloat='0',requirelowestterms='0',checkanswertype='0',mustverify='1',showvalidation='1',options='')
    fields.update(extra)
    return '<input><name>%s</name><type>%s</type><tans>%s</tans>%s</input>'%(name,type,escape(tans),
        ''.join('<%s>%s</%s>'%(k,escape(v),k) for k,v in fields.items()))


def prt_xml(name,sans,tans,test='AlgEquiv',penalty=None,testoptions=''):
    return ('<prt><name>%s</name><value>1.0</value><autosimplify>1</autosimplify><feedbackstyle>1</feedbackstyle>'
        '<feedbackvariables><text/></feedbackvariables><node><name>0</name><answertest>%s</answertest><sans>%s</sans><tans>%s</tans>'
        '%s<quiet>0</quiet><truescoremode>=</truescoremode><truescore>1</truescore><truepenalty/><truenextnode>-1</truenextnode>'
        '<trueanswernote>%s-T</trueanswernote><truefeedback format="html"><text/></truefeedback><falsescoremode>=</falsescoremode>'
        '<falsescore>0</falsescore><falsepenalty/><falsenextnode>-1</falsenextnode><falseanswernote>%s-F</falseanswernote>'
        '<falsefeedback format="html"><text/></falsefeedback></node></prt>')%(name,test,sans,escape(tans),'<testoptions>%s</testoptions>'%escape(testoptions) if testoptions else '<testoptions/>',name,name)


def question_xml(inputs,prts,*,text='',variables='',options='',qtests='',penalty='0.1',simplify='1'):
    body=''.join('[[input:%s]] [[validation:%s]] [[feedback:%s]] '%(n,n,p) for n,p in inputs)
    return ('<quiz><question type="stack"><name><text>Parity</text></name><questiontext format="html"><text>%s</text></questiontext>'
        '<generalfeedback format="html"><text/></generalfeedback><defaultgrade>1</defaultgrade><penalty>%s</penalty><hidden>0</hidden>'
        '<stackversion><text>2021072200</text></stackversion><questionvariables><text>%s</text></questionvariables>'
        '<specificfeedback format="html"><text/></specificfeedback><questionnote format="moodle_auto_format"><text/></questionnote>'
        '<questionsimplify>%s</questionsimplify><assumepositive>0</assumepositive><assumereal>0</assumereal>%s%s%s</question></quiz>')%(
        escape(body+text),penalty,escape(variables),simplify,options,'%INPUTS%%PRTS%','%QTESTS%')


def make(inputs,prts,**kwargs):
    names=[re.search('<name>(.*?)</name>',i).group(1) for i in inputs]
    labels=[re.search('<name>(.*?)</name>',p).group(1) for p in prts]
    xml=question_xml(list(zip(names,labels)),prts,**kwargs)
    xml=xml.replace('%INPUTS%%PRTS%',''.join(inputs)+''.join(prts)).replace('%QTESTS%',kwargs.get('qtests',''))
    return xml


def run(tmp_path,xml,scenarios,seed=1,language=None):
    # The request is what NativeBackend sends the compiler (compile-question.mjs); scenarios run on the same engine.
    path=tmp_path/'question.xml';path.write_text(xml)
    from ctm_checkers.stack.importer import import_xml  # noqa: F401  (the frontend imports it)
    question,source=compiler.model(path,'Parity')
    # The language reaches the compiler when this checkout's compile_model takes one. A checkout that does not (a build before the change that added it) compiles without it,
    # so that a test of the language fails there for its own reason (the block that is shown), not for an argument that the function does not know.
    takes_language='language' in inspect.signature(compiler.compile_model).parameters
    compiled=compiler.compile_model(question,**({'language':language} if language and takes_language else {}))
    folder=Path(FOLDER).resolve()
    descriptor=json.loads((folder/'checkers.json').read_text())
    wheel,wheel_hash=compiler.checker_part(folder)
    admission=tmp_path/'admission';admission.mkdir(exist_ok=True)
    with zipfile.ZipFile(wheel) as bundle:
        for name in ('admission.js','admission-data.json'):(admission/name).write_bytes(bundle.read('ctm_checkers/stack/'+name))
    request=dict(schema=1,question=question,compiled=compiled,sourceSha256=source,runtimeRoot=str(Path(PACKAGE).resolve()),
        admissionRoot=str(admission),checkerWheelSha256=wheel_hash,
        python={'executable':sys.executable,'paths':[str(folder/descriptor['wheel']),str(wheel)],
                'baseWheelSha256':descriptor['sha256'],'version':list(sys.version_info[:3])},cache=None)
    child=subprocess.run([os.environ.get('CTM_STACK_NODE','node'),str(ROOT/'tests/native/php-parity-engine.mjs')],
        input=json.dumps(dict(request=request,seed=seed,scenarios=scenarios)),capture_output=True,text=True,timeout=300)
    assert child.returncode==0,child.stderr[-3000:]
    return json.loads(child.stdout)


TWO=lambda **kw:make([input_xml('a','x+1',**kw.get('a',{})),input_xml('b','2*x',mustverify='0',**kw.get('b',{}))],
    [prt_xml('pa','a','x+1'),prt_xml('pb','b','2*x')])


@pytest.mark.skipif(not os.environ.get('CTM_STACK_SOURCE'), reason='needs the pinned STACK sample questions')
def test_helm_logarithms_build_with_the_base_ten_notation_in_the_prompt(tmp_path):
    # STACK 002_log_candy.filter.php and tests/fixtures/inputfixtures.class.php:641-642
    # read both log10(x) and log_10(x) as lg(x,10), in author code and in answers.
    path = Path(os.environ['CTM_STACK_SOURCE']) / 'samplequestions/stacklibrary/HELM' / (
        'Course_quiz_6_4-the-logarithmic-function/top/Default-for-6-4/6-4-4-4-Exercises.xml')
    xml = path.read_text().replace('<text>6.4.4.4 Exercises</text>', '<text>Parity</text>')
    answers = {'ans1': 'log_10(pi)', 'ans2': '-4*log10(3)', 'ans3': 'lg(139/7-pi,10)'}
    seed, grade = run(tmp_path, xml, [
        {'op': 'seed'}, {'op': 'grade', 'answers': answers, 'options': {'verified': True}},
    ])['results']
    assert 'error' not in seed, seed
    assert [row['actual']['score'] for row in seed['tests']['qtests']['results']] == [1, 0]
    assert grade['score'] == 1 and grade['unattempted'] == []


@pytest.mark.skipif(not os.environ.get('CTM_CHECKERS_SOURCE'), reason='needs the STACK teaching corpus')
def test_published_algmap_accepts_equivalent_base_ten_answers(tmp_path):
    path = Path(os.environ['CTM_CHECKERS_SOURCE']) / 'examples/stack/corpus/AlgMap-1-6.xml'
    xml = path.read_text().replace('<text>AlgMap-1.6</text>', '<text>Parity</text>')
    # Seed 1 asks for the exponent 12. The answer test is AlgEquiv.
    answers = ['12', 'log10(1000000000000)', 'log_10(1000000000000)', 'lg(1000000000000,10)', 'log10(100)']
    results = run(tmp_path, xml, [
        {'op': 'grade', 'answers': {'ans': value}, 'options': {'verified': True}} for value in answers
    ])['results']
    assert all(row['inputs']['ans']['valid'] for row in results), results
    assert [row['score'] for row in results] == [1, 1, 1, 1, 0]


@pytest.mark.skipif(not os.environ.get('CTM_STACK_SOURCE'), reason='needs the pinned STACK sample questions')
def test_formative_tree_keeps_its_result_without_changing_the_question_mark(tmp_path):
    # STACK questiontype.php normalises the marks over even, odd, oddeven and unique (1,1,2,1).
    # question.php grade_response skips poly, even though it has a value of 1 in the XML.
    path = Path(os.environ['CTM_STACK_SOURCE']) / 'samplequestions/stackdemo/35_odd_even_functions.xml'
    xml = path.read_text().replace('<text>Odd and even functions</text>', '<text>Parity</text>')
    tests, probe = run(tmp_path, xml, [
        {'op': 'tests'},
        {'op': 'grade', 'answers': {'ans1': 'x^3', 'ans2': 'x^4', 'ans3': '1', 'ans4': 'true'},
         'options': {'acceptValid': True}},
    ])['results']
    assert tests['passed'], tests
    first, second = [row['actual'] for row in tests['results']]
    assert first['score'] == 1 and first['prts']['poly']['score'] == 0
    assert second['score'] == pytest.approx(0.2) and second['prts']['poly']['score'] == 1
    assert probe['score'] == pytest.approx(0.8) and probe['prts']['oddeven']['score'] == 0.5


def test_all_formative_trees_give_feedback_without_awarding_marks(tmp_path):
    tree = prt_xml('p', 'ans1', '2').replace('<feedbackstyle>1', '<feedbackstyle>0')
    tree = tree.replace('<truefeedback format="html"><text/>', '<truefeedback format="html"><text>Well done</text>')
    xml = make([input_xml('ans1', '2')], [tree])
    seed, wrong = run(tmp_path, xml, [
        {'op': 'seed'}, {'op': 'grade', 'answers': {'ans1': '3'}, 'options': {'acceptValid': True}},
    ])['results']
    assert 'error' not in seed, seed
    teacher = seed['tests']['teacher']
    assert teacher['feedbackOnly'] and teacher['score'] == 0 and teacher['prts']['p']['score'] == 1
    assert 'Well done' in teacher['feedback']
    assert wrong['feedbackOnly'] and wrong['score'] == 0 and wrong['prts']['p']['score'] == 0


def test_a_blank_input_leaves_its_tree_unattempted_and_the_others_graded(tmp_path):
    xml=TWO(a={'mustverify':'0'})
    out=run(tmp_path,xml,[
        {'op':'grade','answers':{'a':'','b':'x*2'}},
        {'op':'grade','answers':{'a':'x+','b':'x*2'}},
        {'op':'grade','answers':{'a':'1+x','b':'x*2'}},
        {'op':'grade','answers':{'a':'','b':''}},
    ])['results']
    blank,invalid,both,none=out
    assert blank['status']=='graded' and blank['score']==0.5 and list(blank['prts'])==['pb'] and blank['unattempted']==['pa']
    assert blank['inputs']['a']['blank'] is True and blank['inputs']['a']['feedback']==''
    assert invalid['status']=='graded' and invalid['score']==0.5 and invalid['inputs']['a']['valid'] is False and invalid['unattempted']==['pa']
    assert both['score']==1 and both['unattempted']==[]
    assert none['status']=='invalid' and none['score']==0 and none['prts']=={}


def test_mustverify_needs_the_text_to_be_validated_first(tmp_path):
    out=run(tmp_path,TWO(),[
        {'op':'grade','answers':{'a':'1+x','b':'x*2'}},
        {'op':'grade','answers':{'a':'1+x','b':'x*2'},'options':{'verified':['a']}},
        {'op':'grade','answers':{'a':'1+x','b':'x*2'},'options':{'acceptValid':True}},
    ])['results']
    first,second,accepted=out
    assert first['score']==0.5 and first['unattempted']==['pa'] and first['inputs']['a']['state']=='valid'
    assert second['score']==1 and second['inputs']['a']['state']=='score'
    assert accepted['score']==1


def test_when_nothing_can_be_graded_the_answer_is_not_graded_and_asks_for_verification(tmp_path):
    xml=make([input_xml('a','x+1')],[prt_xml('pa','a','x+1')])
    first,second=run(tmp_path,xml,[{'op':'grade','answers':{'a':'1+x'}},{'op':'grade','answers':{'a':'1+x'},'options':{'verified':['a']}}])['results']
    assert first['status']=='invalid' and first['verify'] is True and first['prts']=={}
    assert second['status']=='graded' and second['score']==1


def test_a_tree_without_inputs_is_always_evaluated(tmp_path):
    prt=prt_xml('constant','1','1')
    xml=make([input_xml('a','x+1')],[prt_xml('pa','a','x+1')]).replace('</question>',prt+'</question>').replace('</question>','</question>')
    out=run(tmp_path,xml,[{'op':'grade','answers':{'a':''}}])['results'][0]
    assert 'constant' in out['prts'] and out['unattempted']==['pa']


def test_question_options_change_the_tex_as_in_stock_stack(tmp_path):
    # The question variable is not simplified, so its product keeps the multiplication sign of the option.
    # Expected TeX is that of STACK's Maxima library run with the option's setter (make_multsgn etc.).
    def question(options):
        return make([input_xml('a','1')],[prt_xml('pa','a','1')],variables='p:2*3;q:2*x;M:matrix([1,2],[3,4]);z:%i*x;',
            text=' {@p@} {@q@} {@M@} {@z@}',options=options,simplify='0')
    cases={'':(r'2\cdot 3',r'2\cdot x',r'\left[\begin{array}',r'\mathrm{i}'),
        '<multiplicationsign>cross</multiplicationsign>':(r'2\times 3',r'2\times x',None,None),
        '<multiplicationsign>none</multiplicationsign>':(r'2 3',r'2 x',None,None),
        '<matrixparens>(</matrixparens>':(None,None,r'\left(\begin{array}',None),
        '<complexno>j</complexno>':(None,None,None,r'\mathrm{j}')}
    scenarios=[{'op':'validate','answers':{'a':'1'}}]
    for options,expected in cases.items():
        html_text=run(tmp_path,question(options),scenarios)['plan']['question_html']
        compact=html_text.replace(' ','')
        for fragment in expected:
            if fragment:assert fragment.replace(' ','') in compact,(options,fragment,html_text)


def test_the_same_options_do_not_leak_between_questions(tmp_path):
    xml=make([input_xml('a','1')],[prt_xml('pa','a','1')],variables='p:2*3;',text=' {@p@}',
        options='<multiplicationsign>cross</multiplicationsign>',simplify='0')
    assert r'\times' in run(tmp_path,xml,[])['plan']['question_html']
    xml=make([input_xml('a','1')],[prt_xml('pa','a','1')],variables='p:2*3;',text=' {@p@}',simplify='0')
    assert r'\cdot' in run(tmp_path,xml,[])['plan']['question_html']


def test_string_input_blank_unless_allowempty(tmp_path):
    xml=make([input_xml('s','""',type='string',options='allowempty'),input_xml('t','"abc"',type='string')],
        [prt_xml('ps','s','""',test='AlgEquiv'),prt_xml('pt','t','"abc"',test='AlgEquiv')])
    out=run(tmp_path,xml,[{'op':'grade','answers':{'s':'','t':'  '},'options':{'verified':True}},
        {'op':'grade','answers':{'s':'','t':'abc'},'options':{'verified':True}}])['results']
    assert out[0]['inputs']['t']['blank'] is True and out[0]['unattempted']==['pt'] and 'ps' in out[0]['prts']
    assert out[1]['score']==1


def test_forbidden_words_follow_stack(tmp_path):
    xml=make([input_xml('a','x',forbidwords='[[BASIC-TRIG]], int, +')],[prt_xml('pa','a','x')])
    out=run(tmp_path,xml,[{'op':'validate','answers':{'a':'sin(x)'}},{'op':'validate','answers':{'a':'SIN(x)'}},
        {'op':'validate','answers':{'a':'x+1'}},{'op':'validate','answers':{'a':'x'}}])['results']
    assert 'Forbidden function: sin.' in out[0]['inputs']['a']['feedback']
    assert out[2]['inputs']['a']['valid'] is False and 'Forbidden operator: +.' in out[2]['inputs']['a']['feedback']
    assert out[3]['inputs']['a']['valid'] is True


def test_matrix_input_is_checked_per_cell_when_structural_words_are_forbidden(tmp_path):
    # input/matrix/matrix.class.php:310-335 validates each cell; the composed matrix(...) text is not checked.
    xml=make([input_xml('a','matrix([1,2],[3,4])',type='matrix',forbidwords='(, ), [, ], ,')],[prt_xml('pa','a','matrix([1,2],[3,4])')])
    out=run(tmp_path,xml,[{'op':'validate','answers':{'a':'matrix([1,2],[3,4])'}},
        {'op':'validate','answers':{'a':'matrix([1,2*(x+1)],[3,4])'}},
        {'op':'validate','answers':{'a':'matrix([1,sin(x)],[3,4])'}}])['results']
    assert out[0]['inputs']['a']['valid'] is True
    assert out[1]['inputs']['a']['valid'] is False and 'Forbidden operator' in out[1]['inputs']['a']['feedback']
    assert out[2]['inputs']['a']['valid'] is False


def test_fixed_matrix_uses_the_evaluated_model_size_for_answers_and_question_tests(tmp_path):
    test=('<qtest><testcase>1</testcase><testinput><name>a</name><value>matrix([1,2])</value></testinput>'
        '<expected><name>pa</name><expectedscore>0</expectedscore><expectedpenalty>0.1</expectedpenalty>'
        '<expectedanswernote>pa-F</expectedanswernote></expected></qtest>')
    xml=make([input_xml('a','M',type='matrix',mustverify='0')],[prt_xml('pa','a','M')],
        variables='M:matrix([1,2],[3,4]);',qtests=test)
    short,correct,tests=run(tmp_path,xml,[
        {'op':'grade','answers':{'a':'matrix([1],[3])'}},
        {'op':'grade','answers':{'a':'matrix([1,2],[3,4])'}},
        {'op':'tests'}])['results']
    assert short['status']=='invalid' and short['unattempted']==['pa'] and not short['prts']
    assert 'columns must be 2' in short['inputs']['a']['feedback']
    assert correct['status']=='graded' and correct['score']==1
    # A missing row cannot earn a wrong-answer penalty on a fixed grid.
    result=tests['results'][0]
    assert not tests['passed'] and not result['passed']
    assert result['actual']['unattempted']==['pa'] and 'rows must be 2' in result['actual']['inputs']['a']['feedback']


def test_matrix_resize_limits_are_independent_of_the_correct_answer(tmp_path):
    bounds=('<matrix><rows initial="1" min="1" max="1" resizable="0"/>'
        '<cols initial="1" min="1" max="3" resizable="1"/></matrix>')
    grid=input_xml('a','M',type='matrix',mustverify='0').replace('</input>',bounds+'</input>')
    xml=make([grid],[prt_xml('pa','a','M')],variables='M:matrix([1,2]);')
    answers=['matrix([1])','matrix([1,2])','matrix([1,2,3])','matrix([1,2,3,4])','matrix([1],[2])']
    low,correct,high,wide,tall=run(tmp_path,xml,[{'op':'grade','answers':{'a':a}} for a in answers])['results']
    for wrong in (low,high):
        assert wrong['status']=='graded' and wrong['score']==0 and wrong['prts']['pa']['penalty']==0.1
    assert correct['status']=='graded' and correct['score']==1
    assert wide['status']=='invalid' and 'columns must be between 1 and 3' in wide['inputs']['a']['feedback']
    assert tall['status']=='invalid' and 'rows must be 1' in tall['inputs']['a']['feedback']

    impossible=xml.replace('M:matrix([1,2]);','M:matrix([1,2],[3,4]);')
    with pytest.raises(AssertionError,match='The model answer for a does not fit the matrix input'):
        run(tmp_path,impossible,[])


def test_a_failed_substitution_in_the_type_check_keeps_real_validation_errors(tmp_path):
    # numerical_not_alg_equiv first tries x=2. Only this probe is outside the domain of the model.
    model='log(abs(x-2))'
    xml=make([input_xml('a',model,checkanswertype='1',requirelowestterms='1',mustverify='0')],
        [prt_xml('pa','a',model)])
    answers=['0','1/2',model,'2/4','1/0','log(0)']
    zero,half,correct,uncancelled,division,logarithm=run(tmp_path,xml,
        [{'op':'grade','answers':{'a':a}} for a in answers])['results']
    for wrong in (zero,half):
        assert wrong['status']=='graded' and wrong['prts']['pa']['score']==0
        assert wrong['prts']['pa']['penalty']==0.1 and wrong['inputs']['a']['feedback']==''
    assert correct['status']=='graded' and correct['score']==1
    for bad in (uncancelled,division,logarithm):
        assert bad['status']=='invalid' and bad['unattempted']==['pa'] and bad['inputs']['a']['feedback']
    assert 'lowest terms' in uncancelled['inputs']['a']['feedback']
    assert 'log(0)' not in uncancelled['inputs']['a']['feedback']
    assert 'ignore previous error' not in uncancelled['inputs']['a']['feedback']


def test_computed_integral_displays_a_single_fraction_without_a_quoted_product(tmp_path):
    # The unsimplified result in Maxima can contain a product with the sole factor 1/4.
    def case(index,value):
        return ('<qtest><testcase>%s</testcase><testinput><name>a</name><value>%s</value></testinput>'
            '<expected><name>pa</name><expectedscore>1</expectedscore><expectedpenalty>0</expectedpenalty>'
            '<expectedanswernote>pa-T</expectedanswernote></expected></qtest>')%(index,value)
    model='int(p,x,1,5)'
    quoted='("*"(1/4))'
    qtests=case(1,model)+case(2,'RAW:'+quoted)+case(3,json.dumps(quoted))+case(4,'25*log(5)-12')
    xml=make([input_xml('a',model,forbidwords='int',checkanswertype='1',requirelowestterms='1')],
        [prt_xml('pa','a',model)],variables='p:2*x*log(x);',qtests=qtests)
    tests,learner=run(tmp_path,xml,[{'op':'tests'},{'op':'validate','answers':{'a':quoted}}])['results']
    computed,raw,string,ordinary=tests['results']
    assert computed['passed'] and ordinary['passed'] and computed['actual']['score']==1
    assert learner['status']=='invalid'
    for text in (raw,string):
        assert not text['passed'] and text['actual']['status']=='invalid'
        assert learner['inputs']['a']['feedback']==text['actual']['inputs']['a']['feedback']


def test_syntax_hint_is_the_value_or_the_placeholder(tmp_path):
    for attribute,name in (('0','value'),('1','placeholder')):
        xml=make([input_xml('a','x',syntaxhint='a "+" b',syntaxattribute=attribute)],[prt_xml('pa','a','x')])
        html_text=run(tmp_path,xml,[])['plan']['question_html']
        assert name+'="a &quot;+&quot; b"' in html_text,(attribute,html_text)


def test_question_tests_compare_as_stack_does(tmp_path):
    def qtest(score,penalty,note,answer='x+1'):
        return ('<qtest><testcase>1</testcase><testinput><name>a</name><value>%s</value></testinput><expected><name>pa</name>'
            '<expectedscore>%s</expectedscore><expectedpenalty>%s</expectedpenalty><expectedanswernote>%s</expectedanswernote></expected></qtest>')%(answer,score,penalty,note)
    def verdict(tests,penalty='0.1'):
        xml=make([input_xml('a','x+1')],[prt_xml('pa','a','x+1')],qtests=tests,penalty=penalty)
        return run(tmp_path,xml,[{'op':'tests'}])['results'][0]['passed']
    assert verdict(qtest('1','0','pa-T'))
    # An empty expected penalty is the question's penalty (0.1), and a tree that scores 1 has penalty 0: PHP fails it too.
    assert not verdict(qtest('1','','pa-T'))
    assert not verdict(qtest('0.5','0','pa-T'))
    assert verdict(qtest('-1','-1','pa-T'))                    # -1 ignores the score and the penalty
    assert verdict(qtest('0','','pa-F',answer='x+2'))          # the question's default penalty 0.1 applies
    assert not verdict(qtest('0','0','pa-F',answer='x+2'))
    assert verdict(qtest('0','0.2','pa-F',answer='x+2'),penalty='0.2')
    # Moodle stores a fraction near a third as 0.3333333 and STACK does the same for the question penalty
    # and the expected penalty (stack_utils::fix_approximate_thirds), so these two are equal.
    assert verdict(qtest('0','0.34','pa-F',answer='x+2'),penalty='0.33')
    # (An empty expected penalty is the question penalty, 0.3333333, not rounded: STACK compares it with the rounded 0.333 and fails.)
    assert not verdict(qtest('0','','pa-F',answer='x+2'),penalty='0.33')
    # A test whose inputs are all empty and whose expected notes are all NULL does not pass (emptytestcase);
    # with a note that is not NULL it is a real test of a blank answer.
    assert not verdict(qtest('0','0','NULL',answer=''))
    assert not verdict(qtest('','','NULL',answer=''))


def test_validator_messages_are_english_text_not_the_protocol(tmp_path):
    xml = make([input_xml('a', '1/2', requirelowestterms='1', checkanswertype='1')], [prt_xml('pa', 'a', '1/2')])
    out = run(tmp_path, xml, [{'op': 'validate', 'answers': {'a': '2/4'}}, {'op': 'validate', 'answers': {'a': 'x+'}}])['results']
    assert 'lowest terms' in out[0]['inputs']['a']['feedback'] and 'stack_trans' not in out[0]['inputs']['a']['feedback']
    assert 'stack_trans' not in out[1]['inputs']['a']['feedback'] and out[1]['inputs']['a']['feedback']


def test_a_computed_test_input_is_written_as_stack_writes_it(tmp_path):
    # stack_dispvalue sorts the unary minus: a stock Maxima writes `x^2+6*x+(-4)*x` for the unsimplified
    # `x^2 + m*x - n*x`, STACK writes `x^2+6*x-4*x`. With brackets forbidden the first form would be refused.
    def qtest(value):
        return ('<qtest><testcase>1</testcase><testinput><name>a</name><value>%s</value></testinput><expected><name>pa</name>'
            '<expectedscore>1</expectedscore><expectedpenalty>0</expectedpenalty><expectedanswernote>pa-T</expectedanswernote></expected></qtest>')%value
    xml=make([input_xml('a','x^2+2*x',forbidwords='(, )')],[prt_xml('pa','a','x^2+2*x')],variables='m:6; n:4;',qtests=qtest('x^2 + m*x - n*x'))
    result=run(tmp_path,xml,[{'op':'tests'}])['results'][0]
    assert result['passed'], result


def test_xml_permutations_start_at_the_same_point_after_the_question_draws(tmp_path):
    # Each compute_response in questiontest.php has a new session under the same seed.
    def case(index,a='L',b='S'):
        return ('<qtest><testcase>%s</testcase><testinput><name>a</name><value>%s</value></testinput>'
            '<testinput><name>b</name><value>%s</value></testinput>'%(index,a,b)+''.join(
            '<expected><name>%s</name><expectedscore>1</expectedscore><expectedpenalty>0</expectedpenalty>'
            '<expectedanswernote>%s-T</expectedanswernote></expected>'%(p,p) for p in ('pa','pb'))+'</qtest>')
    tests=case(1)+case(2,a='random_permutation(L)')+case(3,b='apply("+",random_permutation(args(S)))')+case(4)
    xml=make([input_xml('a','L'),input_xml('b','S')],
        [prt_xml('pa','setify(a)','setify(L)'),prt_xml('pb','b','S')],
        variables='d:rand(15);n1:rand(10);n2:rand(8);n3:rand(6);L:[11,22,33];S:x+y+z;',qtests=tests)
    seed,=run(tmp_path,xml,[{'op':'seed'}])['results']
    assert 'error' not in seed,seed
    assert seed['tests']['qtests']['passed']
    before,shuffled_list,shuffled_sum,after=seed['plan']['testInputs']
    assert before==after and before['a']=='[11,22,33]'
    assert shuffled_list==dict(before,a='[22,33,11]')
    terms=before['b'].split('+')
    assert shuffled_sum==dict(before,b='+'.join(terms[1:]+terms[:1]))


def test_prt_xml_keeps_the_empty_options_element_that_other_tests_fill_in():
    # tests/native_card_php_parity.py fills the options of a node by replacing this exact element
    assert '<testoptions/>' in prt_xml('a', 'b', 'c')
    assert '<testoptions>x&lt;1</testoptions>' in prt_xml('a', 'b', 'c', testoptions='x<1')


@pytest.mark.skipif(not os.environ.get('CTM_STACK_SOURCE'), reason='needs the STACK teaching corpus')
def test_xml_constant_keeps_its_percent_when_the_short_name_is_forbidden(tmp_path):
    path = Path(os.environ['CTM_STACK_SOURCE']) / 'samplequestions/stacklibrary/HELM' / (
        'Course_quiz_6_2-the-hyperbolic-functions/top/Default-for-6-2/6-2-2-2-cosh^2-sinh^2.xml')
    xml = path.read_text().replace('<text>6.2.2.2 cosh^2-sinh^2</text>', '<text>Parity</text>')
    seed, bare = run(tmp_path, xml, [
        {'op': 'seed'}, {'op': 'grade', 'answers': {'ans3': 'e'}, 'options': {'verified': True}},
    ])['results']
    assert 'error' not in seed, seed
    assert [row['actual']['score'] for row in seed['tests']['qtests']['results']] == [1, 0]
    assert 'prt3' in bare['unattempted']


def test_model_constant_without_an_xml_example_uses_the_allowed_name(tmp_path):
    xml = make([input_xml('a', '%e', forbidwords='e')], [prt_xml('pa', 'a', '%e')])
    seed, allowed, forbidden = run(tmp_path, xml, [
        {'op': 'seed'},
        {'op': 'grade', 'answers': {'a': '%e'}, 'options': {'verified': True}},
        {'op': 'grade', 'answers': {'a': 'e'}, 'options': {'verified': True}},
    ])['results']
    assert 'error' not in seed, seed
    assert allowed['score'] == 1
    assert 'pa' in forbidden['unattempted']
