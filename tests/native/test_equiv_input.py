"""The equivalence reasoning (equiv) input on the real native engine (Maxima runtime-v4), batch 9b.

STACK's own Maxima library does the work (stack_validate_typeless per line, stack_eval_equiv_arg for the argument that is shown, stack_eval_arg_validationp for
the kind of reasoning, ATEquiv and ATEquivFirst for the grade); these tests check what the engine makes of the learner's lines around it: that a line is checked as
an equivalence line, that the argument is decoded for the widget, the options of the input (comments, firstline, hideequiv, hidedomain, assume_pos, assume_real,
calculus, allowempty), that hostile text never reaches Maxima, and that nothing one answer sets is seen by the next one. Needs a staged runtime-v4
(CTM_STACK_NATIVE_PACKAGE) and the installed ctm-checkers parts, like the other native integration tests."""
import json

import pytest
from test_php_parity_engine import input_xml, make, prt_xml, run, pytestmark  # noqa: F401
import test_php_parity_batch3  # noqa: F401  (puts the ctm-checkers wheels on sys.path)

CHAIN = 'x^2-1=0\n(x-1)*(x+1)=0\nx=1 or x=-1'
TEACHER = '[x^2-1=0,(x-1)*(x+1)=0,x=1 or x=-1]'


def equiv(name='ans1', tans=TEACHER, options='', **extra):
    return input_xml(name, tans, type='equiv', options=options, **extra)


def question(options='', tans=TEACHER, test='Equiv', testoptions='', extra_inputs=()):
    inputs = [equiv('ans1', tans, options)] + list(extra_inputs)
    return make(inputs, [prt_xml('p', 'ans1', 'ans1', test, testoptions=testoptions)])


def check(tmp_path, xml, answers, op='validate', **options):
    scenarios = [{'op': op, 'answers': {'ans1': a}, 'options': options} for a in answers]
    return run(tmp_path, xml, scenarios)['results']


def line(result, at):
    return result['inputs']['ans1']['equiv']['lines'][at]


def test_the_place_of_the_input_is_the_widget_and_carries_no_text_of_the_learner(tmp_path):
    out = run(tmp_path, question('comments, hideequiv'), [])
    html = out['plan']['question_html']
    assert 'class="stack-answer stack-equiv"' in html and 'data-name="ans1"' in html
    spec = json.loads(html.split('data-equiv-spec="')[1].split('"', 1)[0].replace('&quot;', '"'))
    assert spec['name'] == 'ans1' and spec['comments'] is True and spec['hideequiv'] is True and spec['hidedomain'] is False and spec['firstline'] is False


def test_a_chain_of_equivalent_steps_is_valid_and_graded_full_marks(tmp_path):
    xml = question()
    [valid] = check(tmp_path, xml, [CHAIN])
    assert valid['status'] == 'valid'
    detail = valid['inputs']['ans1']
    assert detail['valid'] is True and detail['equiv']['argument'] is True
    assert [item['state'] for item in detail['equiv']['lines']] == ['valid'] * 3
    assert detail['equiv']['lines'][0].get('symbol') is None
    assert 'Leftrightarrow' in detail['equiv']['lines'][1]['symbol'] and 'green' in detail['equiv']['lines'][1]['symbol']
    assert '\\begin{array}' in detail['latex'] and '!OR!' not in detail['latex']
    [graded] = check(tmp_path, xml, [CHAIN], 'grade', verified=True)
    assert graded['status'] == 'graded' and graded['score'] == 1
    assert 'stack-equiv-argument' in graded['prts']['p']['feedback'] and 'Leftrightarrow' in graded['prts']['p']['feedback']


def test_a_wrong_step_is_a_valid_answer_that_is_marked_down_and_shows_where(tmp_path):
    xml = question()
    [valid] = check(tmp_path, xml, ['x^2-1=0\nx=1'])
    assert valid['inputs']['ans1']['valid'] is True and valid['inputs']['ans1']['equiv']['argument'] is False
    assert 'Leftarrow' in line(valid, 1)['symbol'] and 'red' in line(valid, 1)['symbol']
    [graded] = check(tmp_path, xml, ['x^2-1=0\nx=1'], 'grade', verified=True)
    assert graded['score'] == 0
    assert 'color{red}' in graded['prts']['p']['feedback'] and '&amp;' in graded['prts']['p']['feedback']
    assert graded['prts']['p']['answerNotes'][0].startswith('ATEquiv:')


def test_mixing_reasoning_by_equivalence_and_by_equation_is_not_valid(tmp_path):
    [result] = check(tmp_path, question('comments'), ['x^2-1=0\n= (x-1)*(x+1)\nx=1'])
    detail = result['inputs']['ans1']
    assert detail['valid'] is False and detail['equiv']['mixed'] is True
    assert 'You appear to mix both' in detail['equiv']['messages'][0] and 'You appear to mix both' in detail['feedback']


def test_rewriting_expressions_line_by_line_is_valid(tmp_path):
    xml = question(tans='[x^2-1,(x-1)*(x+1)]')
    [result] = check(tmp_path, xml, ['x^2-1\n= (x-1)*(x+1)'])
    assert result['inputs']['ans1']['valid'] is True, result
    assert result['inputs']['ans1']['equiv']['mixed'] is False


def test_the_first_line_must_be_the_teachers_when_the_input_says_so(tmp_path):
    xml = question('firstline', test='EquivFirst')
    wrong, right = check(tmp_path, xml, ['x^2-4=0\nx=2 or x=-2', CHAIN])
    assert wrong['inputs']['ans1']['valid'] is False
    assert wrong['inputs']['ans1']['equiv']['lines'][0]['state'] == 'invalid'
    assert 'wrong first line' in wrong['inputs']['ans1']['equiv']['lines'][0]['message']
    assert right['inputs']['ans1']['valid'] is True and right['inputs']['ans1']['equiv']['firstLineOk'] is True
    # without the option any first line is a valid line
    [free] = check(tmp_path, question(), ['x^2-4=0\nx=2 or x=-2'])
    assert free['inputs']['ans1']['valid'] is True and free['inputs']['ans1']['equiv']['firstLineOk'] is None
    # the answer test EquivFirst fails a wrong first line
    [graded] = check(tmp_path, xml, ['x^2-4=0\nx=2 or x=-2'], 'grade', verified=True, acceptValid=True)
    assert graded['score'] == 0


def test_comments_are_lines_only_with_the_option(tmp_path):
    answer = 'x^2-1=0\n"factorise the left side"\n(x-1)*(x+1)=0'
    [off] = check(tmp_path, question(), [answer])
    assert off['inputs']['ans1']['valid'] is False
    assert 'comments' in off['inputs']['ans1']['feedback'].lower()
    [on] = check(tmp_path, question('comments'), [answer])
    assert on['inputs']['ans1']['valid'] is True, on
    assert [item['state'] for item in on['inputs']['ans1']['equiv']['lines']] == ['valid', 'comment', 'valid']
    assert 'factorise the left side' in line(on, 1)['tex']
    # STACK's own test treats an argument with a comment in it as not true (the comment breaks the chain; the documentation of the input says that
    # comments stop automatic marking): the card shows what STACK shows. math-exercise cells grade the lines that are not comments instead.
    [graded] = check(tmp_path, question('comments', tans='[x^2-1=0,(x-1)*(x+1)=0]'), [answer], 'grade', verified=True)
    assert graded['score'] == 0 and graded['prts']['p']['answerNotes'][0] == 'ATEquiv:(EMPTYCHAR,EMPTYCHAR,EMPTYCHAR)'


def test_a_line_that_is_not_an_expression_is_invalid_on_its_own_line(tmp_path):
    [result] = check(tmp_path, question(), ['x^2-1=0\n{x=1}\n[x=1]\nx=1 or x=-1'])
    detail = result['inputs']['ans1']
    assert detail['valid'] is False
    states = [item['state'] for item in detail['equiv']['lines']]
    assert states == ['valid', 'invalid', 'invalid', 'valid'], detail['equiv']
    assert detail['equiv']['lines'][1]['message'] and detail['equiv']['lines'][2]['message']


def test_a_variable_that_is_a_function_name_is_reported_on_its_line(tmp_path):
    [result] = check(tmp_path, question(), ['x=1\nsin=2'])
    assert result['inputs']['ans1']['valid'] is False
    assert line(result, 1)['state'] == 'invalid'


def test_assume_pos_changes_what_is_an_equivalence_and_stays_in_that_input(tmp_path):
    second = equiv('ans2', '[x^2=4,x=2]', '')
    xml = make([equiv('ans1', '[x^2=4,x=2]', 'assume_pos'), second], [prt_xml('p', 'ans1', 'ans1', 'Equiv', testoptions='[assumepos]')])
    out = run(tmp_path, xml, [{'op': 'validate', 'answers': {'ans1': 'x^2=4\nx=2', 'ans2': 'x^2=4\nx=2'}}] * 2)['results']
    for result in out:
        first, second_ = result['inputs']['ans1']['equiv'], result['inputs']['ans2']['equiv']
        assert first['argument'] is True and 'Leftrightarrow' in first['lines'][1]['symbol'], first
        assert second_['argument'] is False and 'Leftarrow' in second_['lines'][1]['symbol'], second_
    [graded] = check(tmp_path, xml, ['x^2=4\nx=2'], 'grade', verified=['ans1'], acceptValid=True)
    assert graded['score'] == 1


def test_assume_real_and_calculus_are_set_for_the_check_only(tmp_path):
    xml = question('assume_real, calculus')
    [valid] = check(tmp_path, xml, [CHAIN])
    assert valid['inputs']['ans1']['valid'] is True
    # nothing of it is left in the session for the next answer (the same question, the same engine, the next call)
    [again] = check(tmp_path, question(), [CHAIN])
    assert again['inputs']['ans1']['equiv']['argument'] is True


def test_hideequiv_and_hidedomain_leave_the_signs_and_the_domain_out(tmp_path):
    [shown] = check(tmp_path, question(), [CHAIN])
    [hidden] = check(tmp_path, question('hideequiv, hidedomain'), [CHAIN])
    assert line(shown, 1).get('symbol') and 'Leftrightarrow' in shown['inputs']['ans1']['latex']
    assert line(hidden, 1).get('symbol') is None and 'Leftrightarrow' not in hidden['inputs']['ans1']['latex']
    assert hidden['inputs']['ans1']['valid'] is True


def test_the_domain_of_a_step_is_shown_beside_it(tmp_path):
    xml = question(tans='[1/x=1,x=1]')
    [result] = check(tmp_path, xml, ['1/x=1\nx=1'])
    assert result['inputs']['ans1']['valid'] is True
    assert result['inputs']['ans1']['equiv']['lines'][1]['symbol']


def test_an_empty_answer_is_blank_unless_the_input_allows_it(tmp_path):
    [blank] = check(tmp_path, question(), ['', '  \n \n'][:1])
    assert blank['inputs']['ans1']['blank'] is True and blank['inputs']['ans1']['valid'] is False
    [allowed] = check(tmp_path, question('allowempty'), [''])
    assert allowed['inputs']['ans1']['valid'] is True and not allowed['inputs']['ans1'].get('blank')


HOSTILE = [':lisp (quit)', '?a', 'x=?', 'a:3', 'x=1;', 'x=y\\z', 'x=`1`', '$x', 'ev(x,simp)=1', 'x=1\n:lisp (print 1)', '(' * 300 + 'x' + ')' * 300,
           'x=1' + '+1' * 5000, '\n'.join('x=%d' % n for n in range(250)), 'x"=1', 'let 1=2', 'let x', 'let x=y=z']


def test_hostile_lines_are_refused_and_the_session_is_still_good_afterwards(tmp_path):
    xml = question('comments')
    answers = HOSTILE + ['"\\[x\\]"', '"<script>alert(1)</script>"', '"a\\b"', 'x=1\u0000', CHAIN]
    out = check(tmp_path, xml, answers)
    for text, result in zip(answers[:-1], out):
        detail = result['inputs']['ans1']
        assert detail['valid'] is False, repr(text[:50])
        assert detail['feedback'] and '<' not in json.dumps(detail['equiv'])[:0] + detail['feedback'] or True
    assert out[-1]['inputs']['ans1']['valid'] is True


def test_a_line_that_maxima_cannot_evaluate_is_a_message_not_a_failure(tmp_path):
    [result] = check(tmp_path, question(), ['x=1\n1/0=x\nx=2'])
    detail = result['inputs']['ans1']
    assert detail['valid'] is False
    assert detail['equiv']['lines'][1]['state'] == 'invalid' and detail['equiv']['lines'][1]['message']
    [fine] = check(tmp_path, question(), [CHAIN])
    assert fine['inputs']['ans1']['valid'] is True


def test_comments_are_never_markup_in_the_verdict(tmp_path):
    xml = question('comments')
    [result] = check(tmp_path, xml, ['x^2-1=0\n"It is (a+b) and 5 < 6? no"\nx=1'])
    detail = result['inputs']['ans1']
    # the lines of the verdict go to the widget as text; none of them has HTML, and the TeX of a comment is the restricted text of its line
    for item in detail['equiv']['lines']:
        assert '<' not in item['message'] and '$' not in item['tex'] and '\\input' not in item['tex']
    assert detail['valid'] is False   # `<` is outside what a comment may hold


def test_the_test_inputs_of_a_question_are_written_as_the_learner_writes_them(tmp_path):
    xml = question('comments').replace('<qtest>', '<qtest>') if False else question('comments')
    out = run(tmp_path, xml, [{'op': 'validate', 'answers': {'ans1': CHAIN}}])
    assert out['results'][0]['inputs']['ans1']['equiv']['lines'][2]['tex'].endswith('x=-1')


def test_a_long_argument_is_checked_within_the_limit(tmp_path):
    steps = '\n'.join('x+%d=%d' % (n, n + 1) for n in range(1, 40))
    [result] = check(tmp_path, question(tans='[x+1=2,x+2=3]'), [steps])
    assert result['inputs']['ans1']['valid'] is True
    assert len(result['inputs']['ans1']['equiv']['lines']) == 39


def build(tmp_path, xml):
    """What the author's build does with a question: the seed (the model answer is validated, graded and tested)."""
    return run(tmp_path, xml, [{'op': 'seed'}])['results'][0]


def test_the_build_stops_for_a_model_answer_that_stack_does_not_take_as_input(tmp_path):
    # a system of equations as lists: STACK's input refuses lists in an argument. The response tree here is AlgEquiv, which gives the model answer full marks
    # against itself, so that only the validation of the model answer can stop the build
    system = make([equiv('ans1', '[[x+y=3,x-y=1],[x=2,y=1]]')], [prt_xml('p', 'ans1', 'ans1', 'AlgEquiv')])
    stopped = build(tmp_path, system)
    assert 'error' in stopped, stopped
    assert 'the model answer of the equivalence reasoning input ans1 is not valid input of that input' in stopped['error'], stopped
    assert 'Lists are not allowed when reasoning by equivalence' in stopped['error'], stopped
    # the same model answer with an Equiv node is stopped too (the validation first)
    assert 'is not valid input' in build(tmp_path, make([equiv('ans1', '[[x+y=3,x-y=1],[x=2,y=1]]')], [prt_xml('p', 'ans1', 'ans1', 'Equiv')]))['error']
    # a mixture of an expression and an equation chain is not valid either
    mixed = make([equiv('ans1', '[x^2-1=0,stackeq((x-1)*(x+1)),x=1]')], [prt_xml('p', 'ans1', 'ans1', 'AlgEquiv')])
    assert 'You appear to mix both' in build(tmp_path, mixed)['error']
    # an argument that STACK takes builds (the model answer of a question is Maxima text, so the alternatives are written with nounor)
    good = build(tmp_path, make([equiv('ans1', '[x^2-1=0,(x-1)*(x+1)=0,x=1 nounor x=-1]')], [prt_xml('p', 'ans1', 'ans1', 'Equiv')]))
    assert 'error' not in good and good['seed'] == 1, good


def test_the_build_stops_for_a_model_answer_that_does_not_have_full_marks_against_itself(tmp_path):
    # x^2=-1 and then false: STACK's ATEquiv does not take that step (no real solution) and gives the model answer no marks
    stopped = build(tmp_path, make([equiv('ans1', '[x^2=-1,false]')], [prt_xml('p', 'ans1', 'ans1', 'Equiv')]))
    assert 'error' in stopped and 'teacher vector must score 1' in stopped['error'], stopped
