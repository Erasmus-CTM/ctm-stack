"""PDF, Word, EPUB and other formats print the question with room to write, and nothing of its grading data."""
from __future__ import annotations

import http.server
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading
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
    assert "\\input" not in text and "\\texttt{\\textbackslash input\\{/etc/passwd\\}}" in text and "^^" not in text
    assert "\\item[$\\square$]" in text and "\\(\\square\\) one" in text and "☐" not in text
    # A line to write on moves to the next row instead of into the margin, and a long sentence in a cell breaks its lines.
    assert "{\\raggedright" in text and "\\par}" in text and "\\real{0.5" in text


def test_fractions_and_fonts_of_maxima_are_formulas_in_every_format():
    # Word shows {{3}\\over{8}} and {\\it foo} as source, and a LaTeX class without old fonts stops on \\it.
    text = print_question("docx", "gfm-tex_math_gfm+tex_math_dollars")
    assert "${{\\frac{{3}}{{8}}}}\\cdot{4}$" in text and "${\\mathit{foo}}+{\\mathbf{A}}$" in text and "$\\text{so}$" in text, text
    result = subprocess.run([QUARTO, "pandoc", "-f", "markdown", "-t", "docx", "-o", os.devnull], text=True, encoding="utf-8", capture_output=True, timeout=60,
                            input=text[text.index("${{\\frac"):].split("\n")[0])
    assert "Could not convert" not in result.stderr, result.stderr


def print_html(html: str, form: str = "gfm") -> tuple[str, str]:
    writer = "gfm-tex_math_gfm+tex_math_dollars" if form == "gfm" else form
    result = subprocess.run([QUARTO, "pandoc", "lua", ROOT / "tests/print_html.lua", ROOT / "_extensions/ctm-stack", form, writer], input=html,
                            text=True, encoding="utf-8", capture_output=True, timeout=60)
    assert result.returncode == 0, result.stderr
    return result.stdout.replace("\\_", "_"), result.stderr


LINE = "_" * 15


def test_hidden_text_is_left_out_and_nothing_after_it():
    # The forms of an attribute, an element without an end tag, one that never has one, and a comment.
    text, log = print_html("<ul><li>One<li style=\"display:none\">HIDDEN<li>Two</ul><div style='display:none'>HIDDEN</div><div style=display:none>HIDDEN</div>"
                           '<div title="a > b" STYLE = "display : none">HIDDEN</div><input type="button" style="display:none"><!-- <p style="display:none"> --><p>Three [[input:a]].</p>')
    assert "HIDDEN" not in text and "- One\n- Two\n" in text and f"Three {LINE}." in text and not log, text + log
    text, log = print_html('<p>One</p><span style="display:none">open<p>Two [[input:a]]</p>')
    assert f"Two {LINE}" in text and "has no end" in log, text + log
    text, _ = print_html('<div style="display: none">Shown<div style="display: none">HIDDEN</div>')
    assert "Shown" in text and "HIDDEN" not in text, text
    # The page drops a style with `!`, and takes the last of two values. The browser ends a <p> at the end of the text.
    text, log = print_html('<div style="display:none !important">One [[input:a]]</div><p style="display: none; display: block">Two</p><p style="display:none">HIDDEN')
    assert f"One {LINE}" in text and "Two" in text and "HIDDEN" not in text and not log, text + log


def test_what_the_web_page_removes_is_not_printed():
    source = (ROOT / "_extensions/ctm-stack/ctm-stack.js").read_text(encoding="utf-8")
    printed = (ROOT / "_extensions/ctm-stack/print-question.lua").read_text(encoding="utf-8")
    for index, name in ((1, "DROP_HTML"), (2, "SAFE_HTML")):
        words = "".join(re.findall(r"'([^']*)'", source[source.index(f"var {name} ="):].split(".split(")[0]))
        assert sorted(words.split()) == sorted(printed.split("for name in ([[")[index].split("]])")[0].split()), name
    text, log = print_html('<p>One</p><noscript>HIDDEN</noscript><template>HIDDEN</template><object>HIDDEN</object><button>HIDDEN</button><title>HIDDEN</title>'
                           '<script>if (a<b && "</p>") HIDDEN</script><link href="x"><p>Two [[input:a]]</p>')
    assert "HIDDEN" not in text and f"Two {LINE}" in text and not log, text + log


def test_no_page_from_the_web_is_put_into_the_file():
    # Pandoc's reader downloads the page of an <iframe>, also from a server that only the author's computer reaches.
    asked = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            asked.append(self.path)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"<p>HIDDEN</p>")

        def log_message(self, *arguments):
            pass

    with http.server.HTTPServer(("127.0.0.1", 0), Handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        address = f"http://127.0.0.1:{server.server_port}/page"
        texts = [print_html(html)[0] for html in (f'<p>One</p><iframe src="{address}"></iframe><p>Two</p>', f'<p>One</p><iframe src="{address}"><p>Two</p>')]
        server.shutdown()
    assert not asked and all("One" in text and "HIDDEN" not in text for text in texts), (asked, texts)


# Code of a program in every place of a question from which it could reach the file as code.
HOSTILE = (r"""<pre>a\n\end {verbatim}\n\input{x}\n\end{lstlisting}\n\input{x}\n\end{frame}</pre><p><code>\end{lstlisting}\input{x}</code></p>"""
           r"""<p>\(\operatorname{\text{" #read("x") "}}\) \(\mathrm{\operatorname{\text{\textbackslash}}}\text{ #read(1) }\)</p>"""
           r"""<table><tr onclick="alert(1)"><td rowspan="2" data-typst:fill='red)[x], [#read("x")], table.cell(fill: red' onclick="alert(1)">A</td><td>B</td></tr>"""
           r"""<tr><td style="color: red">C</td></tr></table><p>\[x=1\] {#eq-a&gt;#read("x")&lt;b}</p>""").replace("\\n", "\n")


def test_no_text_of_a_question_is_code_of_latex_or_typst():
    text, _ = print_html(HOSTILE, "latex")
    assert not re.search(r"\\(input|end ?\{(verbatim|lstlisting|frame)|begin\{(verbatim|lstlisting))", text) and "\\textbackslash end \\{verbatim\\}" in text, text
    text, log = print_html(HOSTILE, "typst")
    # Without the escaped characters, the strings and the code in backticks, no # is left but those of the tables and blocks.
    rest = re.sub(r"```.*?```|`[^`]*`", "", re.sub(r'"(\\.|[^"\\])*"', "", re.sub(r"\\[#\"]", "", text)), flags=re.S)
    assert set(re.findall(r"#[\w.]*", rest)) <= {"#block", "#figure", "#table"} and "fill" not in rest and "[A], [B]" in re.sub(r"\s+", " ", rest).replace("rowspan: 2)[A]", "[A]"), text
    assert "Typst must not run" in log, log
    assert "onclick" not in print_html(HOSTILE)[0] and "onclick" not in print_html(HOSTILE, "html")[0]


def test_a_code_block_of_latex_keeps_its_lines():
    text, _ = print_html("<pre>[1]\n* a  b\n\n  c</pre>", "latex")
    assert "{[}1{]}\\\\\n{}* a ~b\\\\\n\\strut ~\\\\\n\\strut ~~c}" in text, text


def test_a_table_keeps_its_labels_and_stays_on_the_page():
    head = ('<table><tr><th rowspan="2">Force</th><th colspan="2">Part</th></tr><tr><th>x</th><th>y</th></tr>'
            '<tr><td>F</td><td>[[input:a]]</td><td>[[input:b]]</td></tr></table>')
    rows = [[cell.strip() for cell in line.strip("|").split("|")] for line in print_html(head)[0].splitlines() if line.startswith("|")]
    assert rows[0] == ["Force", "Part", ""] and rows[2:] == [["", "x", "y"], ["F", LINE, LINE]], rows
    # In LaTeX a column without a width does not break its lines, and a cell of two rows in it is as wide as the page.
    sentence = "A box slides down a rough plane that makes an angle with the horizontal, and the coefficient of friction is one half."
    for table in (f'<table><tr><td colspan="2">{sentence}</td></tr><tr><td>a</td><td>[[input:a]]</td></tr></table>',
                  '<table><tr><td rowspan="2">Force</td><td>[[input:a]]</td></tr><tr><td>[[input:b]]</td></tr></table>',
                  "<table><tr>" + "".join(f"<td>[[input:a{number}]]</td>" for number in range(7)) + "</tr></table>"):
        text, _ = print_html(table, "latex")
        assert "\\real{" in text and "\\else\\linewidth\\fi}{0.4pt}" in text and "____" not in text, text
    # A cell that one from above pushes to the right, and end tags that are left out.
    for table in ('<table><tr><td rowspan="3">Figure</td></tr><tr><td>Speed [[input:a]]</td></tr><tr><td>Time [[input:b]]</td></tr></table>',
                  "<dl><dt>Figure</dt><dd><table><tr><td>Speed [[input:a]]<td>Time [[input:b]]</tr></table></dd></dl>"):
        text, _ = print_html(table)
        assert all(part in text for part in ("Figure", f"Speed {LINE}", f"Time {LINE}")), text
    # The author's widths stay when the lines to write on fit into them.
    cells = "<tr><td>x</td><td>[[input:a]]</td></tr></table>"
    text, _ = print_html('<table><colgroup><col style="width: 30%"><col style="width: 70%"></colgroup>' + cells, "latex")
    assert "\\real{0.3000}" in text and "\\linewidth\\fi}{0.4pt}" in text, text
    text, _ = print_html('<table><colgroup><col style="width: 90%"><col style="width: 10%"></colgroup>' + cells, "latex")
    assert "\\real{0.1000}" not in text and "\\linewidth\\fi}{0.4pt}" in text, text
    text, _ = print_html("<table><tr><td>[[input:a]]</td><td>\\(f(x)=" + "+".join(f"a_{{{n}}}x^{{{n}}}" for n in range(16)) + "\\)</td></tr></table>", "latex")
    assert "\\real{" in text, text
    # LaTeX has no table in a table.
    text, _ = print_html("<table><caption>Start [[input:b]]</caption><tr><td><table><tr><td>a</td><td>[[input:a]]</td></tr></table></td><td>The figure</td></tr></table>", "latex")
    assert text.count("\\begin{longtable}") == 1 and "The figure" in text and text.count(LINE) == 2 and "Start" in text, text


def test_text_that_pandoc_reads_in_another_way_than_a_browser():
    text, _ = print_html("<p>Press <kbd>Enter</p><p><mark>a</p><p>b</mark> <q>c</q></p><p>\\(2\\times\\)3 and <code>\\(x^2\\)</code></p>")
    assert "Press Enter" in text and "b “c”" in text and "$2\\times$" in text and "3 and `\\(x^2\\)`" in text, text


def test_a_formula_runs_nothing_in_typst():
    for formula in (r"\operatorname{\text{\" #read(1) \"}}", r"\operatorname{\setminus}\text{ #read(1) }\operatorname{\setminus}", r"\phantom{\text{] #read(1) #hide[}}",
                    r"\phantom{a_{\text{] #read(1) #hide[}}}", r"\mathop{\mbox{ std }}", r"\mathrel{\mbox{std}}", r"\boxed{\text{\" #read(1) \"}}"):
        text, _ = print_html(f"<p>\\({formula.replace(chr(92) + chr(34), chr(34))}\\)</p>", "typst")
        # Code (`...`) and strings run nothing.
        rest = re.sub(r'`[^`]*`|\\.|"[^"]*"', "", text.replace("#block[", "").replace("#box(stroke: black", ""))
        assert "#" not in rest and "std" not in rest, (formula, text)
    text, log = print_html("<p>\\(\\phantom{-}1\\mathop{x}\\) \\(\\begin{bmatrix}1&2\\\\ \\end{bmatrix}\\) \\(\\operatorname{adj}(A)\\\n B\\)</p>", "typst")
    assert "`" not in text and 'mat(delim: "[", 1, 2; #none)' in text and '"adj"' in text and not log, text + log


def test_code_drawings_and_dollar_signs():
    text, log = print_html('<pre>f([[steps:s]])</pre><p><code>g([[input:c]])</code> costs $$5 <b>or</b> more.</p><svg viewBox="0 0 1 1" width="12"><text>5 cm</text></svg>')
    assert "    f(" + "_" * 20 + ")" in text and "- ____ First step\n- ____ Second step" in text and f"`g({LINE})`" in text, text
    assert "\\$\\$5 **or** more" in text and 'src="data:image/svg+xml;base64,' in text and 'width="12"' in text and not log, text + log
    text, log = print_html("<p>See <svg><text>5 cm</text></svg></p>", "latex")
    assert "includegraphics" not in text and "is not printed in a PDF" in log, text + log


def test_self_closing_drawing_keeps_text_and_the_next_drawing():
    html = '<svg width="9"/>Between two drawings.<svg width="12"><text>drawing</text></svg>After both.'
    text, log = print_html(html)
    assert "Between two drawings." in text and "After both." in text
    assert text.count('src="data:image/svg+xml;base64,') == 2 and not log
    text, _ = print_html(html, "latex")
    assert "Between two drawings." in text and "After both." in text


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


def test_a_misspelt_setting_is_named(tmp_path):
    result = project(tmp_path, "filters: [ctm-stack]\nstack: {cas: sympy}\nctm-assessment: {variants: {approval: optional}}\n", "stack: {savee: none}\n")
    assert result.returncode == 0 and "stack: unknown option savee (page.qmd) is ignored. Known options: " in result.stderr, result.stderr


def test_a_strict_build_stops_on_a_warning(tmp_path):
    result = project(tmp_path, "filters: [ctm-stack, _extensions/ctm-libs/ctm-libs-end.lua]\nstack: {cas: sympy, sav: none}\n"
                     "ctm-assessment: {strict: true, variants: {approval: optional}}\n")
    assert result.returncode != 0 and "stack: unknown option sav (_quarto.yml) is ignored" in result.stderr, result.stderr
    assert "strict: true stops the render" in result.stderr, result.stderr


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
