"""STACK PHP parity (batch 5): the multiple choice inputs (dropdown, checkbox, radio, boolean) on the real native engine.

PHP references (commit 3338304): stack/input/dropdown/dropdown.class.php (adapt_to_model_answer, key_order, render, response_to_contents,
get_input_ddl_value/key), checkbox/checkbox.class.php (contents_to_maxima, response_to_contents), radio/radio.class.php,
boolean/boolean.class.php, inputbase.class.php (blank responses, extra options), questiontest.php (compute_response). The tests need a
staged runtime-v4 (CTM_STACK_NATIVE_PACKAGE) and the installed ctm-checkers parts, like the other native integration tests."""
import json
import re

import pytest

from test_php_parity_engine import input_xml, prt_xml, make, run, compiler, pytestmark  # noqa: F401
import test_php_parity_batch3  # noqa: F401  (puts the ctm-checkers wheels on sys.path)

SHUFFLE=('p:sin(2*x);ta:[[diff(p,x),true],[p,false],[int(p,x),false],[cos(2*x)+c,false]];tac:diff(p,x);'
         'ta:random_permutation(ta);tao:[null,false,"None of these"];ta:append(ta,[tao]);')


def question(kind,variables,options='',prts=None,inputs=None,qtests='',**kw):
    return make(inputs or [input_xml('ans1','ta',type=kind,options=options,mustverify='0',showvalidation='0',**kw)],
        prts or [prt_xml('prt1','ans1','tac',test='AlgEquiv')],variables=variables,text='Choose.',qtests=qtests)


def options_of(html):
    return re.findall(r'<option value="([^"]*)">(.*?)</option>',html)


def test_dropdown_options_keys_and_shuffle_follow_the_variant(tmp_path):
    xml=question('dropdown',SHUFFLE)
    one,two=[run(tmp_path,xml,[{'op':'tests'}],seed=seed) for seed in (1,2)]
    for out in (one,two):
        listed=options_of(out['plan']['question_html'])
        assert listed[0]==('','(Clear my choice)') and [key for key,_ in listed]==['','1','2','3','4','5']
        assert listed[-1]==('5','None of these')
        assert '<select class="stack-answer stack-choice" data-choice="dropdown" data-name="ans1"' in out['plan']['question_html']
    # random_permutation follows the seed: the order of the first four options differs between the variants
    assert options_of(one['plan']['question_html'])!=options_of(two['plan']['question_html'])
    assert run(tmp_path,xml,[{'op':'tests'}],seed=1)['plan']==one['plan']


def test_dropdown_student_answer_is_the_value_of_the_chosen_option(tmp_path):
    xml=question('dropdown',SHUFFLE)
    out=run(tmp_path,xml,[{'op':'grade','answers':{'ans1':''}},{'op':'grade','answers':{'ans1':'0'}},{'op':'grade','answers':{'ans1':'9'}},
        {'op':'grade','answers':{'ans1':'x'}}],seed=3)
    plan=out['plan']['question_html']
    blank,zero,missing,text=out['results']
    assert blank['status']=='invalid' and blank['inputs']['ans1']['blank'] is True
    assert zero['inputs']['ans1']['blank'] is True
    assert missing['inputs']['ans1']['valid'] is False and missing['inputs']['ans1']['feedback']=='Invalid input.'
    assert text['inputs']['ans1']['valid'] is False
    # the correct key is whichever option holds 2*cos(2*x)
    keys=[key for key,_ in options_of(plan) if key]
    scores={}
    for key in keys:
        scores[key]=run(tmp_path,xml,[{'op':'grade','answers':{'ans1':key}}],seed=3)['results'][0]['score']
    assert sorted(scores.values())==[0,0,0,0,1]


def test_xml_tests_choose_by_value_and_pass(tmp_path):
    tests=''.join('<qtest><testcase>%d</testcase><testinput><name>ans1</name><value>%s</value></testinput><expected><name>prt1</name>'
        '<expectedscore>%s</expectedscore><expectedpenalty>%s</expectedpenalty><expectedanswernote>prt1-%s</expectedanswernote></expected></qtest>'%(i,v,s,p,n)
        for i,(v,s,p,n) in enumerate([('tac','1.0','0.0','T'),('p','0.0','0.1','F')],1))
    xml=question('dropdown',SHUFFLE,qtests=tests)
    result=run(tmp_path,xml,[{'op':'tests'}],seed=1)['results'][0]
    assert result['passed'] is True,result
    assert [row['actual']['score'] for row in result['results']] == [1, 0]


def test_empty_xml_tests_use_the_submitted_choice_keys_and_checkbox_list(tmp_path):
    # questiontest.php examines the named response. A dropdown or radio gives
    # its key, a checkbox its full list. One answered input keeps a test real.
    def case(number, **values):
        fields = ''.join('<testinput><name>%s</name><value>%s</value></testinput>' % item for item in values.items())
        return ('<qtest><testcase>%d</testcase>%s<expected><name>prt1</name>'
                '<expectedscore/><expectedpenalty/><expectedanswernote>NULL</expectedanswernote>'
                '</expected></qtest>') % (number, fields)
    tests = (case(1, ans1='x^2') + case(2, ans2='x^2') + case(3, ans3='[]') +
             case(4, ans3='[x^2]') + case(5, ans1='x^2', ans2='p'))
    xml = make([input_xml('ans1', 'ta', type='dropdown'), input_xml('ans2', 'ta', type='radio'),
                input_xml('ans3', 'ta', type='checkbox')], [prt_xml('prt1', '[ans1,ans2,ans3]', '[tac,tac,[tac]]')],
               variables=SHUFFLE, text=' [[input:ans2]] [[validation:ans2]] [[input:ans3]] [[validation:ans3]]', qtests=tests)
    result = run(tmp_path, xml, [{'op':'tests'}])['results'][0]
    rows = result['results']
    assert [row.get('empty', False) for row in rows] == [True, True, True, False, False]
    assert [row['passed'] for row in rows] == [False, False, False, True, True]
    assert all(row['actual']['prts'] == {} for row in rows)


def test_checkbox_answer_is_the_list_of_the_chosen_values(tmp_path):
    variables='ta:[[x^2-1,true],[x^2+1,false],[(x-1)*(x+1),true],[(x-i)*(x+i),false]];tac:[x^2-1,(x-1)*(x+1)];'
    xml=question('checkbox',variables,prts=[prt_xml('prt1','ans1','tac',test='AlgEquiv')])
    out=run(tmp_path,xml,[{'op':'grade','answers':{'ans1':'1,3'}},{'op':'grade','answers':{'ans1':'3,1'}},{'op':'grade','answers':{'ans1':'1'}},
        {'op':'grade','answers':{'ans1':''}}])
    right,again,partial,blank=out['results']
    assert right['score']==1 and again['score']==1 and partial['score']==0 and blank['status']=='invalid'
    html=out['plan']['question_html']
    assert html.count('<input type="checkbox"')==4 and 'role="group"' in html and 'data-choice="checkbox"' in html
    assert r'\(x^2-1\)' in html


def test_radio_has_a_not_answered_choice_unless_it_is_removed(tmp_path):
    variables='ta:[[1,true,"one"],[2,false,"two"],[3,false,"three <b>bold</b> <script>alert(1)</script>"]];tac:1;'
    xml=question('radio',variables,prts=[prt_xml('prt1','ans1','tac',test='AlgEquiv')])
    html=run(tmp_path,xml,[{'op':'validate','answers':{'ans1':'1'}}])['plan']['question_html']
    assert html.count('<input type="radio"')==4 and 'role="radiogroup"' in html and '(Clear my choice)' in html
    assert '<b>bold</b>' in html and '<script>' not in html and '&lt;script&gt;' in html
    plain=run(tmp_path,question('radio',variables,options='nonotanswered',prts=[prt_xml('prt1','ans1','tac',test='AlgEquiv')]),[{'op':'tests'}])['plan']['question_html']
    assert plain.count('<input type="radio"')==3 and '(Clear my choice)' not in plain


def test_boolean_input(tmp_path):
    xml=make([input_xml('ans1','true',type='boolean',mustverify='0',showvalidation='0')],[prt_xml('prt1','ans1','true')],variables='',text='T or F?')
    out=run(tmp_path,xml,[{'op':'grade','answers':{'ans1':'true'}},{'op':'grade','answers':{'ans1':'false'}},{'op':'grade','answers':{'ans1':''}},
        {'op':'grade','answers':{'ans1':'maybe'}}])
    right,wrong,blank,bad=out['results']
    assert right['score']==1 and wrong['score']==0 and blank['status']=='invalid' and bad['inputs']['ans1']['feedback']=='Invalid input.'
    assert options_of(out['plan']['question_html'])==[('false','False'),('true','True'),('','(Clear my choice)')]


def test_latex_display_comes_from_maxima(tmp_path):
    variables='ta:[[1,true,x^2/3],[2,false,sqrt(x)]];tac:1;'
    xml=question('radio',variables,options='LaTeXdisplaystyle',prts=[prt_xml('prt1','ans1','tac')])
    html=run(tmp_path,xml,[{'op':'tests'}])['plan']['question_html']
    assert r'\(\displaystyle \frac{x^2}{3}\)' in html and r'\sqrt{x}' in html


@pytest.mark.parametrize('hostile',['1; kill(all)','1,2','"1"','1\n2','1+1','%e','a b','1;2','(1)','١','＋１'])
def test_a_learner_chooses_a_key_and_never_sends_text_that_runs(tmp_path,hostile):
    # The learner's answer to a choice input is the key of an option (an integer in the list the author printed): any other text is not
    # an answer, and none of it reaches the program. The answer that grades is the value of the option, from the author's list.
    xml=question('dropdown',SHUFFLE)
    out=run(tmp_path,xml,[{'op':'grade','answers':{'ans1':hostile}},{'op':'grade','answers':{'ans1':'1'}}],seed=3)
    rejected,chosen=out['results']
    assert rejected['inputs']['ans1']['valid'] is False and rejected['inputs']['ans1']['feedback']=='Invalid input.'
    assert rejected['status']=='invalid' and chosen['inputs']['ans1']['valid'] is True


GADGET='map(op(at(f(1),f=sconcat("eval_","string"))),["?string\\\\-upcase(\\"pwned\\")"])'


@pytest.mark.parametrize('kind,variables,options',[
    ('dropdown',"ta:[['(block([simp:true],%s)),true],[2,false]];"%GADGET,''),
    ('dropdown',"ta:[['(%s),true],[2,false]];"%GADGET,''),
    ('radio',"ta:[[1,true,'(%s)],[2,false]];"%GADGET,'LaTeX'),
    ('radio',"ta:[[1,true,'((%s))],[2,false]];"%GADGET,'LaTeXdisplaystyle')])
def test_option_lists_that_hold_quoted_executable_code_are_refused(tmp_path,kind,variables,options):
    # Reviewer's reproducers: a quoted group keeps its calls unevaluated; the options of a choice input were printed and read again as code.
    xml=question(kind,variables,options=options)
    with pytest.raises(Exception,match='quoted executable'):
        run(tmp_path,xml,[{'op':'grade','answers':{'ans1':'1'}}])


def test_a_value_that_looks_like_code_is_data_in_a_choice(tmp_path):
    # A string that holds code is a string: the value of an option is the evaluated element of the author's list, never printed text read again.
    variables='ta:[["?string\\\\-upcase(\\"pwned\\")",true],[2,false]];'
    xml=question('dropdown',variables)
    out=run(tmp_path,xml,[{'op':'validate','answers':{'ans1':'1'}},{'op':'grade','answers':{'ans1':'1'}}])
    assert 'PWNED' not in json.dumps(out)
