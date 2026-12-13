"""Audit 2026-12-12 part 2: F14 (the language of the [[lang]] blocks), F15 ([[escape]] and the refusal of MathJax's writing and defining macros) and F16 (stack_seed).

F14. STACK collects the languages that the question text writes in [[lang]] blocks, and picks one for the learner (stack_multilang::pick_lang): the learner's language
if the text uses it, otherwise `other`, otherwise the first language used; a text with no [[lang]] block is `en`. The learner's language is the language of the page.
F15. The build refuses a text that writes \\href, \\style, \\def, ... in a question, inside [[escape]] too (both forms).
F16. The engine binds stack_seed to the seed of the variant right after stack_randseed. A learner may not write it.
Needs the staged runtime (CTM_STACK_NATIVE_PACKAGE) and CTM_CHECKERS_FOLDER, like test_php_parity_engine.py."""
import os
from pathlib import Path
import sys
import pytest

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = os.environ.get('CTM_STACK_NATIVE_PACKAGE')
FOLDER = os.environ.get('CTM_CHECKERS_FOLDER')
pytestmark = pytest.mark.skipif(not (PACKAGE and (Path(PACKAGE) / 'package.json').is_file() and FOLDER), reason='needs CTM_STACK_NATIVE_PACKAGE and CTM_CHECKERS_FOLDER')
sys.path.insert(0, str(ROOT / 'tests/native'))
from test_php_parity_engine import input_xml, prt_xml, make, run, compiler  # noqa: E402

FEEDBACK = '<truefeedback format="html"><text/></truefeedback>'


def lang_question(text, feedback=''):
    """The question text `text` (before the input), and the feedback of the true branch."""
    xml = make([input_xml('ans1', '2*x')], [prt_xml('p', 'ans1', '2*x')], text=text)
    return xml.replace(FEEDBACK, '<truefeedback format="html"><text>%s</text></truefeedback>' % feedback.replace('&', '&amp;').replace('<', '&lt;')) if feedback else xml


def shown(tmp_path, text, language, feedback=''):
    """(the question text that the build wrote, the feedback of the answer 2*x)."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    out = run(tmp_path, lang_question(text, feedback), [{'op': 'grade', 'answers': {'ans1': '2*x'}, 'options': {'acceptValid': True}}], language=language)
    return out['plan']['question_html'], out['results'][0]['prts']['p']['feedback']


OTHER = '[[lang code="fi"]]Derivoi.[[/lang]][[lang code="other"]]Differentiate.[[/lang]]'
OTHER_FEEDBACK = '[[lang code="fi"]]Oikein.[[/lang]][[lang code="other"]]Well done.[[/lang]]'
FIRST = '[[lang code="fi"]]Derivoi.[[/lang]][[lang code="sv"]]Derivera.[[/lang]]'
ENGLISH = '[[lang code="en"]]Differentiate.[[/lang]][[lang code="fi"]]Derivoi.[[/lang]]'


@pytest.mark.parametrize('language, text, wanted, absent', [
    ('en', OTHER, 'Differentiate.', 'Derivoi.'),                 # the audit: only fi and other
    (None, OTHER, 'Differentiate.', 'Derivoi.'),                 # no language given: en
    ('en', FIRST, 'Derivoi.', 'Derivera.'),                      # the audit: only fi and sv, the first one
    ('en', ENGLISH, 'Differentiate.', 'Derivoi.'),               # en is used and the learner's: unchanged
    (None, ENGLISH, 'Differentiate.', 'Derivoi.'),
    ('fi', ENGLISH, 'Derivoi.', 'Differentiate.'),               # the page is in a language that the text uses
    ('fi-FI', ENGLISH, 'Derivoi.', 'Differentiate.'),            # a locale of the language
    ('fi', OTHER, 'Derivoi.', 'Differentiate.'),
    ('sv', FIRST, 'Derivera.', 'Derivoi.'),
    ('de', FIRST, 'Derivoi.', 'Derivera.'),                      # not used, no other: the first language used
    ('de', ENGLISH, 'Differentiate.', 'Derivoi.'),               # (the first language of this text is en)
])
def test_the_language_of_the_question_is_chosen_once_as_stack_does(tmp_path, language, text, wanted, absent):
    html, _ = shown(tmp_path, text, language)
    assert wanted in html and absent not in html, (language, html)


def test_the_feedback_follows_the_language_of_the_question(tmp_path):
    """The language is chosen from the question text and is the same everywhere: the feedback of the other and the first language."""
    html, feedback = shown(tmp_path / 'a', OTHER, 'en', OTHER_FEEDBACK)
    assert 'Well done.' in feedback and 'Oikein.' not in feedback, (html, feedback)
    html, feedback = shown(tmp_path / 'b', OTHER, 'fi', OTHER_FEEDBACK)
    assert 'Oikein.' in feedback and 'Well done.' not in feedback, (html, feedback)


def test_a_question_text_without_lang_blocks_is_english_whatever_the_page_language(tmp_path):
    """stack_multilang collects the languages of the question text only: with none, %_STACK_LANG stays "en" (a lang block of the feedback needs en)."""
    for language in ('en', 'fi', None):
        _, feedback = shown(tmp_path / str(language), 'Plain.', language, OTHER_FEEDBACK.replace('"other"', '"en"'))
        assert 'Well done.' in feedback and 'Oikein.' not in feedback, (language, feedback)


# F15 --------------------------------------------------------------------------------------------------------------------------------------------------------

def build(tmp_path, text):
    tmp_path.mkdir(parents=True, exist_ok=True)
    path = tmp_path / 'question.xml'
    path.write_text(make([input_xml('ans1', '2*x')], [prt_xml('p', 'ans1', '2*x')], text=text))
    question, _ = compiler.model(path, 'Parity')
    return compiler.compile_model(question)


UNSAFE = [r'\href{javascript:window.__pwned=1}{\text{click}}', r'\style{background:red}{x}', r'\def\a{b}']


@pytest.mark.parametrize('tex', UNSAFE)
@pytest.mark.parametrize('form', ['plain', 'block', 'value'])
def test_the_build_refuses_the_writing_and_defining_macros_inside_escape_as_it_does_outside(tmp_path, tex, form):
    text = {'plain': r'\(%s\)', 'block': r'[[escape]]\(%s\)[[/escape]]', 'value': r'[[escape value="\(%s\)"/]]'}[form] % tex.replace('"', "'")
    with pytest.raises(ValueError, match=r'TeX command'):
        build(tmp_path, text)


def test_an_escape_without_such_a_command_still_builds(tmp_path):
    for text in (r'[[escape]]\(x^2\) {@x@}[[/escape]]', r'[[escape value="\(x^2\) {@x@}"/]]', r'\(\text{click}\)'):
        build(tmp_path / str(abs(hash(text))), text)


SPLIT = {
    'escape-block': r'\(\hr[[escape]]ef{javascript:window.__p=1}{x}[[/escape]]\)',
    'comment': r'\(\hr[[comment]]z[[/comment]]ef{javascript:window.__p=1}{x}\)',
    'escape-value': r'\(\hr[[escape value="ef{javascript:window.__p=1}{x}"/]]\)',
    'todo': r'\(\hr[[todo]]q[[/todo]]ef{javascript:1}{x}\)',
    'in-lang': r'[[lang code="en"]]\(\hr[[escape]]ef{javascript:1}{x}[[/escape]]\)[[/lang]]',
    'two-comments': r'\(\h[[comment]]a[[/comment]]r[[comment]]b[[/comment]]ef{javascript:1}{x}\)',
    'style-comment': r'\(\sty[[comment]]z[[/comment]]le{background:red}{x}\)',
    # a block that is shown only sometimes joins the text before it and the text after it with each of its branches, and with none
    'if-else': r'\([[if test="true"]]\hr[[else]]zz[[/if]]ef{javascript:window.__p=1}{x}\)',
    'if-elif': r'\([[if test="true"]]\hr[[elif test="false"]]q[[/if]]ef{javascript:window.__p=1}{x}\)',
    'if-else-branch': r'\(\hr[[if test="true"]]ef{javascript:1}{x}[[else]]zz[[/if]]\)',
    'else-branch': r'\(\hr[[if test="true"]]zz[[else]]ef{javascript:1}{x}[[/if]]\)',
    'elif-branch': r'\(\hr[[if test="true"]]zz[[elif test="false"]]ef{javascript:1}{x}[[else]]yy[[/if]]\)',
    'if-without-else': r'\(\hr[[if test="true"]]zz[[/if]]ef{javascript:window.__p=1}{x}\)',
    'comment-in-if': r'\(\hr[[if test="true"]][[comment]]c[[/comment]][[/if]]ef{javascript:window.__p=1}{x}\)',
    'lang-split': r'\(\hr[[lang code="fi"]]x[[/lang]]ef{javascript:window.__p=1}{x}\)',
    'lang-across': r'[[lang code="en"]]\(\hr[[/lang]][[lang code="en"]]ef{javascript:window.__p=1}{x}\)[[/lang]]',
    # [[define]] writes nothing: the text on both sides of it is one text
    'define-split': r'\(\hr[[define a="1"/]]ef{javascript:window.__p=1}{x}\)',
    'define-in-if': r'\(\hr[[if test="true"]][[define a="1"/]][[/if]]ef{javascript:window.__p=1}{x}\)',
    'hint-body': r'[[hint title="t"]]\(\hr[[comment]]x[[/comment]]ef{javascript:window.__p=1}{x}\)[[/hint]]',
    'def-split': r'\(\d[[comment]]x[[/comment]]ef\x{1}\)',
}


@pytest.mark.parametrize('name', sorted(SPLIT))
def test_a_command_written_across_the_nodes_of_a_text_is_refused_as_one_written_in_a_node(tmp_path, name):
    with pytest.raises(ValueError, match=r'TeX command'):
        build(tmp_path, SPLIT[name])


def test_a_text_that_only_looks_split_still_builds(tmp_path):
    for number, text in enumerate((r'\(\hr[[comment]]z[[/comment]]x\)', r'\(\text{h}[[escape]]ref[[/escape]]\)', r'\(a[[todo]]q[[/todo]]b\)', r'{@x@}\hr {@x@}ef', r'\(\hr{@x@}ef\)',
                                     r'\(\hr[[if test="true"]]x[[else]]y[[/if]]e\)', r'\(\h[[if test="true"]]a[[elif test="false"]]b[[else]]c[[/if]]r\)', r'\(\hr[[define a="1"/]]x\)', r'\(a[[if test="true"]]\hr[[/if]]{@x@}ef\)')):
        build(tmp_path / str(number), text)


IF_ELSE = '[[if test="true"]]A%d[[else]]B[[/if]]'
PLAIN = {
    # plausible templates: many blocks that are shown only sometimes and write plain text (no backslash joins them with what follows)
    'twelve-if-else': ''.join(IF_ELSE % k for k in range(12)),
    'seven-if-elif-else': ''.join('[[if test="true"]]a[[elif test="false"]]b[[else]]c[[/if]]' for k in range(7)),
    'table-of-twelve-checks': '<tr>' + ''.join('<td>[[if test="true"]]&#10003;[[else]]&#10007;[[/if]]</td>' for k in range(12)) + '</tr>',
    'forty-ifs': ''.join(IF_ELSE % k for k in range(40)),
    # the branches write TeX commands of their own: the part that can still join (the last backslash and its letters, at the end) is the same few texts
    'twelve-ifs-with-commands': r'\(x' + ''.join(r'[[if test="true"]]\alpha[[else]]\beta[[/if]] ' for k in range(12)) + r'\)',
    # a command that is closed (a backslash and a symbol, not letters) is not part of what can join: the state is empty whatever the blocks after it write
    'after-math-if-12': r'\(x\) ' + ''.join(IF_ELSE % k for k in range(12)),
    'after-math-checks-14': r'\(x\) ' + ''.join('[[if test="true"]]+[[else]]-[[/if]]' for k in range(14)),
    'after-math-letters-if-14': r'\(x\alpha\) ' + ''.join('[[if test="true"]]a[[else]]b[[/if]]' for k in range(14)),
}


@pytest.mark.parametrize('name', sorted(PLAIN))
def test_many_blocks_that_are_shown_only_sometimes_build_when_nothing_can_join_into_a_command(tmp_path, name):
    build(tmp_path, PLAIN[name])


def test_a_command_is_found_after_many_blocks_that_are_shown_only_sometimes(tmp_path):
    text = ''.join(IF_ELSE % k for k in range(12)) + r'\(\hr[[if test="true"]]zz[[/if]]ef{javascript:1}{x}\)' + ''.join(IF_ELSE % k for k in range(12))
    with pytest.raises(ValueError, match=r'TeX command'):
        build(tmp_path, text)


def test_a_text_that_can_be_joined_in_too_many_ways_is_still_refused_with_the_same_message(tmp_path):
    # every combination of the branches is another text that follows a backslash: more than the check keeps
    text = r'\(x' + '\\' + ''.join('[[if test="true"]]a[[else]]b[[/if]]' for k in range(12)) + r'\)'
    with pytest.raises(ValueError, match='too many ways'):
        build(tmp_path, text)
    build(tmp_path / 'fewer', r'\(x' + '\\' + ''.join('[[if test="true"]]a[[else]]b[[/if]]' for k in range(8)) + r'\)')


# F16 --------------------------------------------------------------------------------------------------------------------------------------------------------

def seed_question():
    xml = make([input_xml('ans1', 'ta')], [prt_xml('p', 'ans1', 'ta')], variables='n:mod(stack_seed,7)+1; ta:n;',
               text='Seed-based n = {@n@}, stack_seed = {@stack_seed@}')
    return xml


def test_stack_seed_is_the_seed_of_the_variant(tmp_path):
    """n:mod(stack_seed,7)+1 at the seed 12345 is 5 (mod(12345,7) is 4): the text shows it and the answer 5 is marked correct, 4 is not."""
    out = run(tmp_path, seed_question(), [{'op': 'grade', 'answers': {'ans1': '5'}, 'options': {'acceptValid': True}}, {'op': 'grade', 'answers': {'ans1': '4'}, 'options': {'acceptValid': True}}], seed=12345)
    assert 'n = \\({5}\\)' in out['plan']['question_html'] and 'stack_seed = \\({12345}\\)' in out['plan']['question_html'], out['plan']['question_html']
    right, wrong = out['results']
    assert right['score'] == 1 and wrong['score'] == 0, (right, wrong)


def test_stack_seed_follows_the_seed_and_leaves_nothing_behind(tmp_path):
    for seed, n in ((1, 2), (6, 7), (7, 1)):
        (tmp_path / str(seed)).mkdir()
        out = run(tmp_path / str(seed), seed_question(), [{'op': 'grade', 'answers': {'ans1': str(n)}, 'options': {'acceptValid': True}}], seed=seed)
        assert out['results'][0]['score'] == 1 and 'stack_seed = \\({%d}\\)' % seed in out['plan']['question_html'], (seed, out['plan']['question_html'])


def test_a_learner_may_not_write_stack_seed(tmp_path):
    """The security map gives it to the teacher's code only: the learner's text is refused, and no value of it reaches the grading."""
    xml = make([input_xml('ans1', 'ta', mustverify='0')], [prt_xml('p', 'ans1', 'ta')], variables='ta:4;')
    out = run(tmp_path, xml, [{'op': 'validate', 'answers': {'ans1': 'stack_seed'}}, {'op': 'grade', 'answers': {'ans1': 'stack_seed'}, 'options': {'acceptValid': True}},
                              {'op': 'validate', 'answers': {'ans1': 'stack_seed+1'}}], seed=3)['results']
    for result in (out[0], out[2]):
        assert result['inputs']['ans1']['valid'] is False and result['inputs']['ans1']['feedback'].startswith('Forbidden variable or constant'), result
    assert out[1]['score'] == 0, out[1]


def test_stack_seed_is_local_to_the_program_of_the_question(tmp_path):
    """The value ends with the evaluation: nothing of it stays in the session for the next question or the next program."""
    out = run(tmp_path, seed_question(), [{'op': 'grade', 'answers': {'ans1': '5'}, 'options': {'acceptValid': True}}, {'op': 'probe', 'expression': 'stack_seed'}], seed=12345)
    assert out['results'][0]['score'] == 1 and out['results'][1] == 'stack_seed', out['results']
