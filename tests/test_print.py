"""PDF, Word, EPUB and other formats print the question with room to write, and nothing of its grading data."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

import pytest

import ctm_parts

ROOT = Path(__file__).resolve().parents[1]
QUARTO = os.environ.get("QUARTO", "quarto")


def print_question(form: str, writer: str) -> str:
    result = subprocess.run([QUARTO, "pandoc", "lua", ROOT / "tests/print_question.lua", ROOT / "_extensions/ctm-stack", form, writer],
                            text=True, encoding="utf-8", capture_output=True, timeout=60)
    assert result.returncode == 0, result.stderr
    return result.stdout.replace("\\_", "_")


def test_every_kind_of_input_has_room_for_the_answer():
    text = print_question("gfm", "gfm-tex_math_gfm+tex_math_dollars")
    assert "SECRET" not in text
    for expected in ("**Not approved**", "**Title 𝒳**", "Price \\$5, $x^2$: `x+<y` " + "_" * 12 + " units ____\n", "It is (up $a$ / down) here.",
                     "- [ ] $b$ one\n\nand go on.", "**Proof**\n\n**Steps**\n\n- ____ First $p$\n- ____ **Second**", "| row | ", "    hint <1>\n",
                     "**Hint**\n\nThink.", "    _[code]\n", "*See the web page.*", 'src="files/0a1b2c3d-a.png"'):
        assert expected in text, expected + "\n" + text
    assert "No answer given" not in text and "fig-x" not in text and "thm-title" not in text and "callout" not in text
    # A matrix of a fixed size is empty; the size of a resizable one is not given away.
    assert text.count("bmatrix}") == 2 and "{" + "c" * 11 + "}" in text and "\n" + "_" * 20 + "\n" in text


def test_nothing_of_the_question_gets_lost_and_nothing_hidden_is_printed():
    text = print_question("gfm", "gfm-tex_math_gfm+tex_math_dollars")
    # An input in <pre>, in bold text, in a term and in a caption; an element with display: none is left out, with its input.
    for expected in ("    for i in range(_____):", "**Pick**\n\n- [ ] one\n- [ ] two\n\n**now**", "Term ☐ one, ☐ two", "Caption ______", "After the hidden part.\n", "Local picture"):
        assert expected in text, expected + "\n" + text
    # MathJax reads a formula over a <br> or an empty line.
    assert "$$\\begin{gathered} x = 1 \\\\\ny = 2 \\end{gathered}$$ and $$ a = 1\n+ b $$" in text, text
    # Also between $$ and $$, and an environment without delimiters. A single dollar sign is a dollar sign, and code stays code.
    assert "So $$c^2$$ costs \\$5. $$\\begin{aligned}d&=1\\end{aligned}$$ and \\$6" in text and "    $$e$$ \\(f\\)" in text, text
    assert "\ue000" not in text and "\ue001" not in text


def test_formulas_of_the_web_page_are_formulas_of_latex_and_no_other_command_runs():
    result = subprocess.run([QUARTO, "pandoc", "lua", ROOT / "tests/print_tex.lua", ROOT / "_extensions/ctm-stack"], text=True, encoding="utf-8",
                            capture_output=True, timeout=60)
    assert result.returncode == 0, result.stderr


def test_latex_gets_no_formula_that_stops_it_or_reads_a_file():
    text = print_question("latex", "latex")
    assert "SECRET" not in text
    assert "\\[\\begin{aligned}a&=b\\end{aligned}\\]" in text
    assert "\\input" not in text and "\\texttt{\\textbackslash{}input\\{/etc/passwd\\}}" in text and "^^" not in text
    assert "\\item[$\\square$]" in text and "\\(\\square\\) one" in text and "☐" not in text
    # A line to write on moves to the next row instead of into the margin, and a long sentence in a cell breaks its lines.
    assert "{\\raggedright" in text and "\\par}" in text and "\\real{0.7" in text


def test_fractions_and_fonts_of_maxima_are_formulas_in_every_format():
    # Word shows {{3}\\over{8}} and {\\it foo} as source, and a LaTeX class without old fonts stops on \\it.
    text = print_question("docx", "gfm-tex_math_gfm+tex_math_dollars")
    assert "${{\\frac{{3}}{{8}}}}\\cdot{4}$" in text and "${\\mathit{foo}}+{\\mathbf{A}}$" in text and "$\\text{so}$" in text, text
    result = subprocess.run([QUARTO, "pandoc", "-f", "markdown", "-t", "docx", "-o", os.devnull], text=True, encoding="utf-8", capture_output=True, timeout=60,
                            input=text[text.index("${{\\frac"):].split("\n")[0])
    assert "Could not convert" not in result.stderr, result.stderr


def test_a_slide_keeps_the_table():
    # Pandoc loses a table in a Div on a slide.
    assert not print_question("pptx", "native").startswith("[ Div")


def render(form: str, front: str = "", env: dict[str, str] | None = None) -> tuple[subprocess.CompletedProcess, str]:
    with tempfile.TemporaryDirectory() as folder:
        project = Path(folder)
        shutil.copytree(ROOT / "_extensions/ctm-stack", project / "_extensions/ctm-stack")
        ctm_parts.install(project)
        shutil.copy2(ROOT / "native-questions/fixed-matrix.xml", project / "question.xml")
        (project / "page.qmd").write_text("---\ntitle: Page\nfilters: [ctm-stack]\nstack: {cas: sympy}\n" + front + "---\n\nBefore.\n\n"
            "```{.stack-question}\n#| label: matrix\n#| file: question.xml\n#| question: A fixed matrix\n#| variants: 1\n#| feedback: false\n```\n\nAfter.\n",
            encoding="utf-8")
        result = subprocess.run([QUARTO, "render", "page.qmd", "--to", form], cwd=project, text=True, capture_output=True, timeout=180,
                                env={**ctm_parts.render_env(), "CTM_VARIANTS": "", **(env or {})})
        text = ""
        for file in project.glob("page.*"):
            if file.suffix in (".docx", ".epub"):
                with zipfile.ZipFile(file) as archive:
                    text = "".join(archive.read(n).decode("utf-8", "replace") for n in archive.namelist() if n.endswith(("xml", "html")))
            elif file.suffix in (".md", ".tex", ".ipynb"):
                text = file.read_text(encoding="utf-8")
        return result, text


OPTIONAL = "lang: de\nctm-assessment: {variants: {approval: optional}}\n"


@pytest.mark.parametrize("form", ["gfm", "latex", "docx", "epub", "ipynb"])
def test_a_page_prints_the_question_without_its_grading_data(form):
    result, text = render(form, OPTIONAL)
    assert result.returncode == 0, result.stderr
    assert "Enter a matrix equivalent to" in text and "Before" in text and "After" in text
    # The general feedback, the response tree and the options of the block.
    for hidden in ("Dimensions and corresponding entries must agree", "matrix([", "stack-question", "question.xml", "stack-validation"):
        assert hidden not in text, hidden


def test_an_unapproved_variant_is_named_and_stops_the_default_build():
    result, text = render("gfm", OPTIONAL)
    assert result.returncode == 0 and "**Nicht freigegeben**" in text, text
    result, text = render("gfm")
    assert result.returncode != 0 and "approved variant" in result.stderr


def project(folder, config, front=""):
    shutil.copytree(ROOT / "_extensions/ctm-stack", folder / "_extensions/ctm-stack")
    ctm_parts.install(folder)
    shutil.copy2(ROOT / "native-questions/fixed-matrix.xml", folder / "question.xml")
    (folder / "_quarto.yml").write_text(config)
    (folder / "page.qmd").write_text("---\ntitle: Page\n" + front + "---\n\n```{.stack-question}\n#| label: matrix\n#| file: question.xml\n"
        "#| question: A fixed matrix\n#| variants: 1\n#| feedback: false\n```\n")
    return subprocess.run([QUARTO, "render", "page.qmd", "--to", "gfm"], cwd=folder, text=True, capture_output=True, timeout=180,
                          env={**ctm_parts.render_env(), "CTM_VARIANTS": ""})


def test_a_page_that_sets_one_key_keeps_the_settings_of_the_project(tmp_path):
    # In Quarto's metadata the page's `stack:` replaces the project's.
    result = project(tmp_path, "filters: [ctm-stack]\nstack: {cas: sympy}\nctm-assessment: {variants: {approval: optional}}\n",
                     "stack: {save: none}\nctm-assessment: {lang: de}\n")
    assert result.returncode == 0, result.stderr
    assert "**Nicht freigegeben**" in (tmp_path / "page.md").read_text(encoding="utf-8")


def test_a_misspelt_approval_level_is_named(tmp_path):
    result = project(tmp_path, "filters: [ctm-stack]\nstack: {cas: sympy}\nctm-assessment: {variants: {approval: optionel}}\n")
    assert result.returncode != 0 and "variants.approval must be required, optional or agent (_quarto.yml)" in result.stderr, result.stderr


def test_a_book_finds_the_question_beside_its_chapter(tmp_path):
    # A Word book is one document of all chapters; the path is relative to the chapter, as in the web book.
    shutil.copytree(ROOT / "_extensions/ctm-stack", tmp_path / "_extensions/ctm-stack")
    ctm_parts.install(tmp_path)
    (tmp_path / "part/q").mkdir(parents=True)
    shutil.copy2(ROOT / "native-questions/fixed-matrix.xml", tmp_path / "part/q/question.xml")
    (tmp_path / "_quarto.yml").write_text("project: {type: book}\nbook: {title: Book, chapters: [index.qmd, part/one.qmd]}\nfilters: [ctm-stack]\n"
        "stack: {cas: sympy}\nctm-assessment: {variants: {approval: optional}}\nformat: {docx: default}\n")
    (tmp_path / "index.qmd").write_text("# Start\n")
    (tmp_path / "part/one.qmd").write_text("# One\n\n```{.stack-question}\n#| label: matrix\n#| file: q/question.xml\n#| question: A fixed matrix\n"
        "#| variants: 1\n#| feedback: false\n```\n")
    result = subprocess.run([QUARTO, "render"], cwd=tmp_path, text=True, capture_output=True, timeout=180, env={**ctm_parts.render_env(), "CTM_VARIANTS": ""})
    assert result.returncode == 0, result.stderr
    with zipfile.ZipFile(tmp_path / "_book/Book.docx") as archive:
        assert "Enter a matrix equivalent to" in archive.read("word/document.xml").decode()
