"""Teacher code and learner answers on the real native engine (Maxima runtime-v4).

Four faults that showed in the measurement of questions that build but do not run: a function defined by the question or
feedback variables (Maxima accepts one local(...) call per block), a feedback variable that needs the value of an input (the
review snapshot runs with the inputs unassigned), the form of a learner's answer (a product or a sum of more than two terms is
one product or one sum, as typed) and a numerical input (constants are numbers, variables are not). The tests need a staged
runtime-v4 (CTM_STACK_NATIVE_PACKAGE) and the installed ctm-checkers parts, like the other native integration tests."""
import os
from pathlib import Path
import pytest
from test_php_parity_engine import make,input_xml,prt_xml,run

PACKAGE=os.environ.get('CTM_STACK_NATIVE_PACKAGE')
pytestmark=pytest.mark.skipif(not(PACKAGE and (Path(PACKAGE)/'package.json').is_file() and os.environ.get('CTM_CHECKERS_FOLDER')),
    reason='needs CTM_STACK_NATIVE_PACKAGE (staged runtime-v4) and CTM_CHECKERS_FOLDER')


def with_feedback_variables(prt,text):
    return prt.replace('<feedbackvariables><text/></feedbackvariables>','<feedbackvariables><text>%s</text></feedbackvariables>'%text)


def test_functions_defined_by_question_and_feedback_variables_run(tmp_path):
    variables='f(x):=x^2+1;\nta:f(3);'
    prt=with_feedback_variables(prt_xml('p','g(ans)','ta'),'g(n):=n;')
    xml=make([input_xml('ans','ta')],[prt],variables=variables)
    out=run(tmp_path,xml,[{'op':'grade','answers':{'ans':'10'},'options':{'acceptValid':True}},
                          {'op':'grade','answers':{'ans':'11'},'options':{'acceptValid':True}}])['results']
    right,wrong=out
    assert right['score']==1 and wrong['score']==0


def test_a_feedback_variable_that_needs_the_value_of_an_input_does_not_stop_the_question(tmp_path):
    # The review snapshot of the tree runs with ans unassigned: first(ans) has nothing to take the first of there.
    prt=with_feedback_variables(prt_xml('p','sa','ta'),'sa:first(ans);')
    xml=make([input_xml('ans','ta')],[prt],variables='ta:1;')
    out=run(tmp_path,xml,[{'op':'grade','answers':{'ans':'[1,2]'},'options':{'acceptValid':True}},
                          {'op':'grade','answers':{'ans':'[2,1]'},'options':{'acceptValid':True}}])['results']
    right,wrong=out
    assert right['score']==1 and wrong['score']==0


def test_a_feedback_variable_that_fails_at_run_time_leaves_the_rest_of_the_tree_running(tmp_path):
    # Each statement of the feedback variables is evaluated on its own: the one that fails is recorded (first(1) has no first
    # element) and the tree grades with the others. The check of the answer does not depend on the failed statement.
    prt=with_feedback_variables(prt_xml('p','good','ta'),'bad:first(1);\ngood:ans+1;')
    xml=make([input_xml('ans','ta-1')],[prt],variables='ta:5;')
    right,wrong=run(tmp_path,xml,[{'op':'grade','answers':{'ans':'4'},'options':{'acceptValid':True}},
                                  {'op':'grade','answers':{'ans':'3'},'options':{'acceptValid':True}}])['results']
    assert right['score']==1 and wrong['score']==0


def test_a_product_and_a_sum_of_three_terms_are_read_as_typed(tmp_path):
    # n counts the factors of the learner's product: a*b*c is one product of three, not a product of a product and a factor.
    # The trees do not simplify, so the form that the learner typed is the form that the feedback variables see.
    def unsimplified(text):
        return text.replace('<autosimplify>1</autosimplify>','<autosimplify>0</autosimplify>')
    prt=unsimplified(with_feedback_variables(prt_xml('p','n','3'),'n:length(args(ans));'))
    prt2=unsimplified(with_feedback_variables(prt_xml('q','m','3'),'m:length(args(sum));'))
    xml=make([input_xml('ans','a*b*c',mustverify='0'),input_xml('sum','a+b+c',mustverify='0')],[prt,prt2],simplify='0')
    out=run(tmp_path,xml,[{'op':'grade','answers':{'ans':'a*b*c','sum':'a+b+c'},'options':{'acceptValid':True}},
                          {'op':'grade','answers':{'ans':'a*(b*c)','sum':'a-(b-c)'},'options':{'acceptValid':True}}])['results']
    typed,grouped=out
    assert typed['prts']['p']['score']==1 and typed['prts']['q']['score']==1
    assert grouped['prts']['p']['score']==0 and grouped['prts']['q']['score']==0


def test_the_same_form_test_accepts_the_answer_typed_as_the_teacher_wrote_it(tmp_path):
    prt=prt_xml('p','ans','ta',test='CasEqual')
    xml=make([input_xml('ans','ta',mustverify='0')],[prt],variables='ta:7*a^3*b^3;')
    out=run(tmp_path,xml,[{'op':'grade','answers':{'ans':'7*a^3*b^3'},'options':{'acceptValid':True}}])['results'][0]
    assert out['score']==1


def test_a_numerical_input_takes_constants_and_refuses_variables(tmp_path):
    xml=make([input_xml('ans','2*%pi',type='numerical')],[prt_xml('p','ans','2*%pi')])
    ok,bad=run(tmp_path,xml,[{'op':'validate','answers':{'ans':'sqrt(2)*pi'}},{'op':'validate','answers':{'ans':'2*x'}}])['results']
    assert ok['inputs']['ans']['valid'] is True
    assert bad['inputs']['ans']['valid'] is False
    assert bad['inputs']['ans']['feedback']=='This input expects a number, and so may not contain variables.'


def test_displaydp_numerical_teacher_uses_stack_display_value_without_changing_the_model(tmp_path):
    # The printed value must retain the zeroes that the numerical input requires.
    # dispdp can also be hidden behind a question variable, as in a computed model.
    options='mindp:4,maxdp:4'
    xml=make([input_xml('a','dispdp(-1.389,4)',type='numerical',options=options),
              input_xml('b','ta',type='numerical',options=options),
              input_xml('c','dispdp(7,0)',type='numerical'),
              input_xml('d','%pi',type='numerical')],
             [prt_xml('pa','a','-1.389'),prt_xml('pb','b','0'),
              prt_xml('pc','c','7'),prt_xml('pd','d','%pi')],variables='ta:dispdp(0,4);')
    record,learner=run(tmp_path,xml,[{'op':'seed'},
        {'op':'validate','answers':{'a':'displaydp(-1.389,4)','b':'0','c':'7','d':'pi'}}])['results']
    assert 'error' not in record,record
    assert record['teacherInputs']=={'a':'-1.3890','b':'0.0000','c':'7','d':'pi'}
    assert record['plan']['teachers']['a']=={'source':'displaydp(-1.389,4)','type':'scalar','shape':[]}
    assert record['tests']['teacher']['score']==1
    assert learner['inputs']['a']['valid'] is False
    assert learner['inputs']['b']['valid'] is False


def test_displaydp_teacher_keeps_the_full_mark_xml_example(tmp_path):
    test=('<qtest><testcase>1</testcase><testinput><name>ans</name><value>RAW:1.20</value></testinput>'
          '<expected><name>p</name><expectedscore>1</expectedscore><expectedpenalty>0</expectedpenalty>'
          '<expectedanswernote>p-T</expectedanswernote></expected></qtest>')
    xml=make([input_xml('ans','dispdp(1.2,4)',type='numerical')],[prt_xml('p','ans','1.2')],qtests=test)
    record=run(tmp_path,xml,[{'op':'seed'}])['results'][0]
    assert 'error' not in record,record
    assert record['teacherInputs']=={'ans':'1.20'}
    assert record['tests']['teacher']['score']==1


def test_a_teacher_answer_written_as_a_computation_is_evaluated_with_the_simplification_of_the_question(tmp_path):
    # int(...) of an unsimplified expression does not return in Maxima; the teacher's answer is evaluated as the question
    # variables are, and the learner's answer is then checked against it.
    xml=make([input_xml('ans','int(x*cos(3*x),x)+c')],[prt_xml('p','ans','int(x*cos(3*x),x)+c')])
    out=run(tmp_path,xml,[{'op':'validate','answers':{'ans':'x*sin(3*x)/3+cos(3*x)/9+c'}}])['results'][0]
    assert out['inputs']['ans']['valid'] is True


def test_a_teacher_answer_worth_part_of_the_marks_builds_when_the_questions_own_tests_pass(tmp_path):
    # A question whose first node awards 0.5 for the teacher's answer: the build keeps it, with a warning, when its XML tests pass.
    # Without a test of its own to say what the question awards, the full-mark gate still refuses it.
    prt=prt_xml('p','ans','ta').replace('<truescore>1</truescore>','<truescore>0.5</truescore>')
    test=('<qtest><testcase>1</testcase><testinput><name>ans</name><value>3</value></testinput><expected><name>p</name>'
        '<expectedscore>0.5</expectedscore><expectedpenalty>0.1</expectedpenalty><expectedanswernote>p-T</expectedanswernote></expected></qtest>')
    kept=run(tmp_path,make([input_xml('ans','ta')],[prt],variables='ta:3;',qtests=test),[{'op':'seed'}])['results'][0]
    assert 'error' not in kept and any('does not score 1' in w and 'p 0.5' in w for w in kept['warnings'])
    refused=run(tmp_path,make([input_xml('ans','ta')],[prt],variables='ta:3;'),[{'op':'seed'}])['results'][0]
    assert 'native teacher vector must score 1' in refused['error']


def test_texput_gives_a_symbol_its_tex_in_the_question_and_not_in_the_next_one(tmp_path):
    # The rule is a statement of the question variables; the question shows the symbol with it.
    first=make([input_xml('ans','ta')],[prt_xml('p','ans','ta')],variables='texput(deltax,"\\\\delta x");ta:deltax;',text='Show {@deltax@} and {@2*deltax@}.')
    plan=run(tmp_path,first,[])['plan']
    assert '\\delta x' in plan['question_html'] and 'deltax' not in plan['question_html'].replace('\\delta x',''),plan['question_html']
    # The same question without the rule writes the name.
    plain=make([input_xml('ans','ta')],[prt_xml('p','ans','ta')],variables='ta:deltax;',text='Show {@deltax@}.')
    assert 'deltax' in run(tmp_path,plain,[])['plan']['question_html']


def test_a_test_input_that_uses_the_name_of_a_question_variable_that_holds_a_constant_grades_as_the_teachers_answer(tmp_path):
    # With e:%e a test input written with e is the value of the question's variable, and the test grades it like the teacher's answer.
    test=('<qtest><testcase>1</testcase><testinput><name>ans</name><value>2*e</value></testinput><expected><name>p</name>'
        '<expectedscore>1</expectedscore><expectedpenalty>0</expectedpenalty><expectedanswernote>p-T</expectedanswernote></expected></qtest>')
    xml=make([input_xml('ans','ta')],[prt_xml('p','ans','ta')],variables='e:%e;ta:2*e;',qtests=test)
    out=run(tmp_path,xml,[{'op':'seed'}])['results'][0]
    assert 'error' not in out,out


def test_a_wrong_answer_probe_that_the_response_tree_cannot_evaluate_is_a_warning_not_a_refusal(tmp_path):
    # The probes 0 and 1 are evidence for the author. first(ans) has no first element of 0: the tree cannot grade it, the build goes on.
    xml=make([input_xml('ans','[1,2]')],[prt_xml('p','first(ans)','1')])
    out=run(tmp_path,xml,[{'op':'seed'}])['results'][0]
    assert 'error' not in out,out
    assert any('cannot grade the answer 0 to ans' in w for w in out['warnings']),out.get('warnings')
    assert all(p['warning'] for p in out['tests']['wrongProbes'] if 'error' in p)
