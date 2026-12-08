"""Teacher code and learner answers on the real native engine (Maxima runtime-v3).

Four faults that showed in the measurement of questions that build but do not run: a function defined by the question or
feedback variables (Maxima accepts one local(...) call per block), a feedback variable that needs the value of an input (the
review snapshot runs with the inputs unassigned), the form of a learner's answer (a product or a sum of more than two terms is
one product or one sum, as typed) and a numerical input (constants are numbers, variables are not). The tests need a staged
runtime-v3 (CTM_STACK_NATIVE_PACKAGE) and the installed ctm-checkers parts, like the other native integration tests."""
import os
from pathlib import Path
import pytest
from test_php_parity_engine import make,input_xml,prt_xml,run

PACKAGE=os.environ.get('CTM_STACK_NATIVE_PACKAGE')
pytestmark=pytest.mark.skipif(not(PACKAGE and (Path(PACKAGE)/'package.json').is_file() and os.environ.get('CTM_CHECKERS_FOLDER')),
    reason='needs CTM_STACK_NATIVE_PACKAGE (staged runtime-v3) and CTM_CHECKERS_FOLDER')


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


def test_a_teacher_answer_written_as_a_computation_is_evaluated_with_the_simplification_of_the_question(tmp_path):
    # int(...) of an unsimplified expression does not return in Maxima; the teacher's answer is evaluated as the question
    # variables are, and the learner's answer is then checked against it.
    xml=make([input_xml('ans','int(x*cos(3*x),x)+c')],[prt_xml('p','ans','int(x*cos(3*x),x)+c')])
    out=run(tmp_path,xml,[{'op':'validate','answers':{'ans':'x*sin(3*x)/3+cos(3*x)/9+c'}}])['results'][0]
    assert out['inputs']['ans']['valid'] is True
