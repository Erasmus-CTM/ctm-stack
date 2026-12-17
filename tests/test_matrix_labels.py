"""The card passes every text of the shared matrix editor, in each language of the catalogue.

The editor (ctm-libs, ui/ctm-matrix-input.js) names its default texts in `defaults`; the card passes the
catalogue's translation of each one (ctm-stack.js, MATRIX_LABELS). A text that the card does not pass is
shown in English on a page in another language. This test needs no render."""
import json
import re

import ctm_parts

CARD = (ctm_parts.ROOT / "_extensions/ctm-stack/ctm-stack.js").read_text()
EDITOR = (ctm_parts.CTM_LIBS / "ui/ctm-matrix-input.js").read_text()
CATALOGUE = (ctm_parts.CTM_LIBS / "locales/ctm-stack.js").read_text()


def card_labels():
    body = re.search(r"var MATRIX_LABELS = \[(.*?)\];", CARD, re.S)
    assert body, "ctm-stack.js lists no MATRIX_LABELS"
    return re.findall(r"'([A-Za-z]+)'", body.group(1))


def editor_labels():
    body = re.search(r"var defaults = \{(.*?)\};", EDITOR, re.S)
    assert body, "the matrix editor lists no default labels"
    return re.findall(r"([A-Za-z]+):\s*'", body.group(1))


def catalogue():
    return json.loads(re.search(r"/\*BEGIN-JSON\*/(.*?)/\*END-JSON\*/", CATALOGUE, re.S).group(1))


def test_the_card_passes_every_label_the_editor_has():
    assert sorted(card_labels()) == sorted(editor_labels())


def test_every_language_has_every_label_and_the_cell_name_is_not_the_english_one():
    data = catalogue()
    english = data["en"]
    for language in data["$languages"]:
        for key in card_labels():
            assert key in data[language], (language, key)
        cell = data[language]["matrixCell"]["$t"]
        assert {"{name}", "{row}", "{column}"} <= set(re.findall(r"\{\w+\}", cell)), (language, cell)
        assert "Rows" not in cell and "Columns" not in cell, (language, cell)
        if language != "en":
            assert cell != english["matrixCell"]["$t"], language
            for key in ("matrixRow", "statusCorrect", "statusDependent", "statusPartial", "statusIncorrect", "statusInvalid", "statusError"):
                assert data[language][key] != english[key], (language, key)
