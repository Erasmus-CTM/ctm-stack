"""The places of a SymPy card's question text are given beside the text (`display.question_places`), as the native engine gives them, in UTF-16 units."""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load():
    spec = importlib.util.spec_from_file_location('question_variants', ROOT / '_extensions/ctm-stack/question-variants.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


INPUT = '<input class="stack-answer" data-name="ans1" aria-label="Answer ans1" size="15" autocomplete="off">'
VALIDATION = '<span class="stack-validation" data-name="ans1" aria-live="polite"></span>'
FEEDBACK = '<span class="stack-feedback" data-name="prt1"></span>'


def units(text):
    return text.encode('utf-16-le')


def test_places_are_found_where_the_renderer_wrote_them_and_counted_in_utf16_units():
    module = load()
    html = '<p>\U0001d465 plus ' + INPUT + ' ' + VALIDATION + '</p><p>&lt;input class="stack-answer" data-name="fake"&gt;</p>' + FEEDBACK
    payload = {'variants': [{'display': {'question_html': html}}, {'display': {'question_html': '<p>no input</p>'}}]}
    result = module.with_places({'payloadJSON': json.dumps(payload), 'other': 1})
    assert result['other'] == 1
    variants = json.loads(result['payloadJSON'])['variants']
    places = variants[0]['display']['question_places']
    assert [(place['kind'], place['name']) for place in places] == [('input', 'ans1'), ('validation', 'ans1'), ('feedback', 'prt1')]
    raw = units(html)
    for place, markup in zip(places, (INPUT, VALIDATION, FEEDBACK)):
        assert raw[2 * place['start']:2 * place['end']] == units(markup), place
    assert variants[1]['display']['question_places'] == []


def test_a_payload_that_has_its_places_is_left_as_it_is():
    module = load()
    given = {'variants': [{'display': {'question_html': INPUT, 'question_places': [{'start': 0, 'end': 1, 'kind': 'input', 'name': 'x'}]}}]}
    result = {'payloadJSON': json.dumps(given)}
    assert module.with_places(result) is result
    assert module.with_places({'no': 'payload'}) == {'no': 'payload'}
