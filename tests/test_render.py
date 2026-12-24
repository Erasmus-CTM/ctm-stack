"""Exercise the actual Quarto filter, CLI and copied browser assets.

The site builds against CTM Assessment's parts (tests/ctm_parts.py): ctm-libs
and ctm-checkers installed in this repository (or named by
CTM_LIBS_EXTENSION / CTM_CHECKERS_EXTENSION), as a component development
build (CTM_COMPONENT_DEV=1); questions/ is ctm-checkers' examples/stack
(scripts/fetch-examples.py, Quarto's pre-render).
"""
from __future__ import annotations

from functools import cache
import html
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

import pytest

import ctm_parts
from rendered_html import Document


ROOT = Path(__file__).resolve().parents[1]
QUESTION = ROOT / "questions/polynomial-expansion.xml"


@cache
def render_site(project: Path = ROOT) -> Path:
    # One render per project in a test session (cached). The site has native
    # pages that Maxima prepares at build time, so a render takes minutes.
    # CI renders once (pytest tests), then runs the browser files in separate
    # processes against that output with CTM_STACK_REUSE_SITE=1.
    if os.environ.get("CTM_STACK_REUSE_SITE") == "1" and (project / "_site/index.html").is_file():
        return project / "_site"
    quarto = os.environ.get("QUARTO", "quarto")
    result = subprocess.run([quarto, "render"], cwd=project, env=ctm_parts.render_env(),
                            text=True, capture_output=True, timeout=5400)
    assert result.returncode == 0, result.stdout + "\n" + result.stderr
    return project / "_site"


def test_project_renders_cards_and_deployable_assets():
    site = render_site()
    total = 0
    for qmd in question_pages():
        page = site / qmd.relative_to(ROOT).with_suffix(".html")
        doc = Document(page.read_text())
        authored = question_blocks(qmd)
        cards = doc.find(css_class="ctm-stack")
        assert len(cards) == len(authored), qmd
        assert not doc.find(css_class="stack-diagnostic"), qmd
        total += len(cards)
        for card in cards:
            payloads = list(card.find("script", "ctm-stack-data"))
            assert len(payloads) == 1
            assert json.loads(payloads[0].text)["backend"]["question"]["name"]
        # Select the card controller itself. Its runtime, board and
        # equivalence helpers can all have a /ctm-stack- dependency path.
        page_scripts = [node.attrs['src'].split('?', 1)[0] for node in doc.find('script')
                        if node.attrs.get('src')]
        scripts = [src for src in page_scripts if "/ctm-stack-" in src and Path(src).name == "ctm-stack.js"]
        assert len(scripts) == 1, qmd
        asset = page.parent / scripts[0]
        assert asset.is_file(), asset
        for sibling in ("backends/sympy.js",):
            assert (asset.parent / sibling).is_file(), sibling
        # The grader's Python: ctm-libs' runtime and ctm-checkers' page scripts
        # with the STACK engine, in the head (the worker loads them by URL),
        # each with the wheel it installs.
        head_scripts = [Path(node.attrs["src"].split("?", 1)[0]).name for node in doc.find("script")
                        if node.attrs.get("src")]
        for script in ("pyodide-runtime.js", "ctm-checkers.js", "ctm-checkers-stack.js"):
            assert head_scripts.count(script) == 1, (qmd, script)
        assert head_scripts.index("ctm-checkers.js") < head_scripts.index("ctm-checkers-stack.js")
        assert head_scripts.index("ctm-checkers-stack.js") < head_scripts.index("ctm-stack.js")
        # Quarto may flatten registered scripts/stylesheets. Follow the HTML
        # references rather than assuming dependency-resource paths for them.
        editor_scripts = [src for src in page_scripts if Path(src).name == 'ctm-matrix-input.js']
        editor_styles = [node.attrs['href'].split('?', 1)[0] for node in doc.find('link')
                         if Path(node.attrs.get('href', '').split('?', 1)[0]).name == 'ctm-matrix-input.css']
        assert len(editor_scripts) == len(editor_styles) == 1
        assert page_scripts.index(editor_scripts[0]) < page_scripts.index(scripts[0])
        for reference in editor_scripts + editor_styles:
            deployed = page.parent / reference
            pinned = ctm_parts.CTM_LIBS / 'ui' / Path(reference).name
            assert deployed.is_file(), deployed
            assert deployed.read_bytes() == pinned.read_bytes(), deployed
    assert total > 0, "the published site should demonstrate at least one question"


def test_shared_matrix_editor_has_one_home():
    assert not (ROOT / '_extensions/ctm-stack/vendor').exists()
    assert (ctm_parts.CTM_LIBS / 'ui/ctm-matrix-input.js').is_file()


def question_blocks(qmd):
    # A displayed Markdown example may contain a question fence inside a longer
    # outer fence. Only top-level question fences produce live cards.
    blocks, current = [], []
    fence, question = None, False
    for line in qmd.read_text().splitlines():
        if fence is None:
            opening = re.fullmatch(r' {0,3}(`{3,}|~{3,})(.*)', line)
            if opening:
                fence = opening[1]
                question = bool(re.fullmatch(r'\{[^}]*\.stack-question[^}]*\}', opening[2].strip()))
                current = [line]
        else:
            current.append(line)
            closing = line.strip()
            if len(closing) >= len(fence) and set(closing) == {fence[0]}:
                if question:
                    blocks.append('\n'.join(current))
                fence = None
    return blocks


def question_pages():
    # Editorial pages may add, remove, reorder or move cards between sections.
    site = render_site()
    sources = [ROOT / page.relative_to(site).with_suffix(".qmd")
               for page in site.rglob("*.html")]
    return sorted(qmd for qmd in sources if qmd.is_file() and question_blocks(qmd))


def test_rendered_questions_show_authored_block_and_original_xml():
    site = render_site()
    for qmd in question_pages():
        doc = Document((site / qmd.relative_to(ROOT).with_suffix(".html")).read_text())
        groups = doc.find(css_class="stack-question-group")
        authored = question_blocks(qmd)
        assert len(groups) == len(authored)
        for group, block in zip(groups, authored):
            panels = list(group.find("details", "stack-source"))
            assert len(panels) == 2
            codes = [list(panel.find("code"))[0] for panel in panels]
            by_language = {code.attrs["class"]: code for code in codes}
            # Pandoc normalizes fence attributes; their order is not content.
            source = by_language["language-markdown"].text
            assert source.split("\n", 1)[1] == block.split("\n", 1)[1]
            assert set(re.findall(r'[#.][\w-]+', source.split("\n", 1)[0])) == set(
                re.findall(r'[#.][\w-]+', block.split("\n", 1)[0]))
            path = re.search(r"^#\| file: (.+)$", block, re.M).group(1)
            xml = by_language["language-xml"]
            # Pandoc code blocks add a terminal newline and may retain an
            # additional blank line already present in the source export.
            # Only display-terminal LF is normalized; all other content must
            # agree. Corpus byte provenance is checked independently by SHA.
            assert xml.text.rstrip("\n") == (qmd.parent / path).read_text().rstrip("\n"), path
            assert not list(xml.find("quiz")), "XML should be escaped as code"


def test_corpus_page_tracks_manifest_baseline_and_only_passing_cards():
    from scripts.generate_corpus_page import generate, teaching_source

    manifest = json.loads((ROOT / "questions/corpus/manifest.json").read_text())
    baseline = json.loads((ROOT / "questions/corpus/baseline.json").read_text())
    entries = manifest["questions"]
    reports = {row["id"]: row for row in baseline["questions"]}
    authored = (ROOT / "corpus.qmd").read_text()
    assert authored == generate(), "regenerate with python scripts/generate_corpus_page.py"
    output = (render_site() / "corpus.html").read_text()
    doc = Document(output)
    assert any(re.search(r'(?:^|/)corpus\.html$', a.attrs.get("href", ""))
               for nav in doc.find("nav") for a in nav.find("a"))
    assert {entry["id"] for entry in entries} == reports.keys()
    passing = [entry for entry in entries if reports[entry["id"]]["status"] == "qtests_pass"]
    # One markup-only teaching derivative is deliberately separate from the
    # unchanged-export baseline, where its original remains unsupported.
    assert len(doc.find("script", "ctm-stack-data")) == len(passing) + 1
    assert not doc.find(css_class="stack-diagnostic")
    panels = doc.find("details", "stack-source")
    assert len(panels) == 2 * (len(passing) + 1)
    assert all("open" not in panel.attrs for panel in panels)
    rendered_xml = [code.text for panel in panels for code in panel.find("code", "language-xml")]
    assert len(rendered_xml) == len(passing) + 1
    matrix_copy = ROOT / "questions/corrected/7-3-26-(Write-sim-eqns-with-matrices).xml"
    assert rendered_xml[0].rstrip("\n") == matrix_copy.read_text().rstrip("\n")
    for entry, source in zip(passing, rendered_xml[1:]):
        assert source.rstrip("\n") == (ROOT / teaching_source(entry)[0]).read_text().rstrip("\n"), entry["file"]
    for entry in entries:
        assert f'id="{entry["id"]}"' in output
        assert f'questions/corpus/{entry["file"]}' in output
        assert (render_site() / "questions/corpus" / entry["file"]).is_file()
    assert "CC BY-SA 4.0" in output
    assert 'id="sources"' in output
    assert (render_site() / "questions/corpus/manifest.json").is_file()
    assert (render_site() / "questions/corpus/baseline.json").is_file()


def test_unsupported_question_stops_quarto_build():
    # An independent project avoids mutating the built site's website cache.
    with tempfile.TemporaryDirectory(dir=ROOT, prefix="invalid_stack_") as temporary:
        project = Path(temporary)
        shutil.copytree(ROOT / "_extensions/ctm-stack", project / "_extensions/ctm-stack")
        ctm_parts.install(project)
        (project / "_quarto.yml").write_text("project:\n  type: default\nfilters:\n  - ctm-stack\n"
                                             "stack:\n  cas: sympy\n")
        (project / "test.qmd").write_text("```{.stack-question}\n#| file: missing.xml\n"
                                           "#| question: Missing\n#| label: missing\n```\n")
        result = subprocess.run([os.environ.get("QUARTO", "quarto"), "render"],
                                cwd=project, env=ctm_parts.render_env(), text=True, capture_output=True, timeout=60)
        assert result.returncode != 0, "unsupported XML silently rendered"
        assert "could not prepare missing.xml / Missing" in result.stdout + result.stderr, (
            result.stdout + "\n" + result.stderr)


def test_h1_failed_declarative_case_names_the_actual_test_in_quarto():
    code=_card().replace('```\n', '''#| checker: |
#|   def check(response, symbols):
#|       return bool(response["answers"]["ans"] == response["teacher"]["ans"])
#| tests:
#|   - name: H1_ASSERTION_VISIBLE_7419
#|     answers: {ans: 'raw("0")'}
#|     expect: correct
```\n''')
    result,_=_fixture_render(code)
    diagnostic=result.stdout+result.stderr
    assert result.returncode!=0
    assert 'H1_ASSERTION_VISIBLE_7419' in diagnostic,diagnostic


def _fixture_render(source: str, *, parts: bool = True, checkers: bool = True, owner: str = "",
                    filters: tuple[str, ...] = ("ctm-stack",),
                    files: dict[str, str | None] | None = None,
                    env: dict[str, str] | None = None,
                    cas: str | None = "sympy", timeout: int = 90) -> tuple[subprocess.CompletedProcess, str]:
    """Renders test.qmd in a project with ctm-stack and (`parts`) ctm-libs and
    (`checkers`) ctm-checkers, flat or under an `owner` folder as `quarto add` installs them;
    `files` are written last, so they can replace installed files. The project
    selects SymPy (`stack: cas:`) unless `cas` is None, the default (Maxima)."""
    with tempfile.TemporaryDirectory(dir=ROOT.parent, prefix="stack_feedback_render_") as temporary:
        project = Path(temporary)
        ext = project / "_extensions"
        ext.mkdir()
        shutil.copytree(ROOT / "_extensions/ctm-stack", ext / owner / "ctm-stack")
        if parts:
            ctm_parts.install(project, owner, checkers=checkers)
        (project / "_quarto.yml").write_text(
            "project:\n  type: default\n" + ("filters:\n" + "".join(
                f"  - {name}\n" for name in filters) if filters else "filters: []\n")
            + (f"stack:\n  cas: {cas}\n" if cas else ""))
        shutil.copy2(QUESTION, project / "question.xml")
        (project / "test.qmd").write_text(source)
        for name, content in (files or {}).items():
            destination = project / name
            if content is None:
                destination.unlink()
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(content)
        result = subprocess.run([os.environ.get("QUARTO", "quarto"), "render"], cwd=project,
                                env=env or ctm_parts.render_env(), text=True, capture_output=True, timeout=timeout)
        output = (project / "test.html").read_text() if (project / "test.html").exists() else ""
        return result, output


def _card(feedback: str = "", extra: str = "") -> str:
    return ("```{.stack-question}\n"
            "#| file: question.xml\n"
            "#| question: Expand a product (form-sensitive)\n"
            + ("" if "#| label:" in extra else "#| label: fixture-stack\n")
            + f"{feedback}{extra}```\n")


def _feedback_cards(output: str) -> list[dict]:
    return [json.loads(html.unescape(encoded)) for encoded in
            re.findall(r'data-stack-feedback="([^"]+)"', output)]


# The bootstrap (ctm-libs' file) still prints the .tar.gz; the messages of ctm-stack.lua print the .zip.
INSTALL = "quarto add https://erasmus-ctm.github.io/ctm-assessment/ctm-assessment.tar.gz"
INSTALL_ZIP = INSTALL.replace("ctm-assessment.tar.gz", "ctm-assessment.zip")


def test_feedback_false_is_optional_even_with_auto_default():
    result, output = _fixture_render("# Question\n\n" + _card("#| feedback: false\n"))
    assert result.returncode == 0, result.stdout + result.stderr
    assert "data-stack-feedback" not in output
    assert "feedback-core.js" not in output
    assert output.count("ctm-checkers-stack.js") == 1


@pytest.mark.parametrize("switch", ["CTM_FEEDBACK=off", "ai-feedback: enabled: false"])
def test_feedback_cards_in_a_build_without_ai(switch):
    # A build without AI feedback gives a feedback card none (no
    # data-stack-feedback, no feedback assets) and names it in its message.
    env, front = ctm_parts.render_env(), ""
    if switch.startswith("CTM_FEEDBACK"):
        env["CTM_FEEDBACK"] = "off"
    else:
        front = "---\nai-feedback:\n  enabled: false\n---\n"
    result, output = _fixture_render(front + "# Question\n\n" + _card("#| feedback: true\n"), env=env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "feedback-core.js" not in output
    assert "data-stack-feedback" not in output
    assert output.count('class="ctm-stack tex2jax_ignore mathjax_ignore"') == 1
    assert output.count("ctm-checkers-stack.js") == 1
    assert "ctm-stack feedback (#| feedback: true)" in result.stdout + result.stderr


def test_missing_ctm_assessment_stops_the_render_with_the_install_command():
    # ctm-stack is part of CTM Assessment: without the package (and outside a
    # component development build), or without ctm-libs, the bootstrap stops.
    production = {key: value for key, value in os.environ.items() if key != "CTM_COMPONENT_DEV"}
    result, _ = _fixture_render("# Question\n\n" + _card(), env=production)
    assert result.returncode != 0
    assert "ctm-stack is part of CTM Assessment, which is not installed" in result.stdout + result.stderr
    assert INSTALL in result.stdout + result.stderr
    result, _ = _fixture_render("# Question\n\n" + _card(), parts=False)
    assert result.returncode != 0
    assert "needs its library ctm-libs, which is not installed" in result.stdout + result.stderr
    # ctm-libs without ctm-checkers, the STACK engine's home.
    result, _ = _fixture_render("# Question\n\n" + _card(), checkers=False)
    assert result.returncode != 0
    assert "needs ctm-checkers, the checker library of CTM Assessment" in result.stdout + result.stderr


def test_an_older_ctm_assessment_stops_the_render_with_the_update_command():
    manifest = json.loads((ctm_parts.CTM_CHECKERS / "checkers.json").read_text())
    manifest["api"] = 1
    result, _ = _fixture_render("# Question\n\n" + _card(), files={
        "_extensions/ctm-checkers/checkers.json": json.dumps(manifest)})
    assert result.returncode != 0
    assert "needs ctm-checkers API 1.1" in result.stdout + result.stderr
    assert "Update CTM Assessment: " + INSTALL_ZIP in result.stdout + result.stderr
    # A ctm-checkers without the STACK engine (0.1).
    manifest = json.loads((ctm_parts.CTM_CHECKERS / "checkers.json").read_text())
    del manifest["parts"]
    result, _ = _fixture_render("# Question\n\n" + _card(), files={
        "_extensions/ctm-checkers/checkers.json": json.dumps(manifest)})
    assert result.returncode != 0
    assert "has no stack part (it comes with ctm-checkers 0.2)" in result.stdout + result.stderr


def test_default_maxima_drag_and_drop_input_with_an_older_ctm_libs_stops_the_render_with_the_update_command():
    # A ctm-libs from before the shared widget has no ctm.parsons.use: the build names the update, it does not stop with a Lua error.
    xml = (ROOT / "tests/fixtures/parsons-order.xml").read_text()
    source = ("```{.stack-question}\n#| file: parsons.xml\n#| question: Even sum proof\n#| label: parsons-old-libs\n```\n")
    env = ctm_parts.render_env()
    # (The Maxima default step of native-questions.yml selects this test and fails on a skip.)
    if not (env.get("CTM_STACK_NATIVE_PACKAGE") and (Path(env["CTM_STACK_NATIVE_PACKAGE"]) / "package.json").is_file()):
        pytest.skip("the default (Maxima) build needs a staged runtime-v4 and Node")
    control, _ = _fixture_render(source, cas="maxima", files={"parsons.xml": xml}, env=env, timeout=600)
    assert control.returncode == 0, control.stdout + control.stderr
    result, _ = _fixture_render(source, cas="maxima", env=env, timeout=600, files={
        "parsons.xml": xml, "_extensions/ctm-libs/lua/parsons.lua": "return function(ctm) return {} end"})
    log = result.stdout + result.stderr
    assert result.returncode != 0
    assert "Update CTM Assessment: " + INSTALL_ZIP in log, log
    # The message of the build, not a Lua error about a missing function or a nil module.
    assert not re.search(r"attempt to (call|index)", log), log


def test_default_maxima_prints_the_pictures_of_the_question_and_no_other_file_or_setting(tmp_path):
    # The text of a question can come from someone else. A printed file must not get another file of the author's computer or a value of its environment.
    env = {**ctm_parts.render_env(), "CTM_VARIANTS": "", "CTM_TEST_VALUE": "PRIVATE VALUE"}
    if not (env.get("CTM_STACK_NATIVE_PACKAGE") and (Path(env["CTM_STACK_NATIVE_PACKAGE"]) / "package.json").is_file()):
        pytest.skip("the default (Maxima) build needs a staged runtime-v4 and Node")
    page = tmp_path / "project"
    shutil.copytree(ROOT / "_extensions/ctm-stack", page / "_extensions/ctm-stack")
    ctm_parts.install(page)
    (tmp_path / "private.txt").write_text("PRIVATE FILE")
    (tmp_path / "private.png").write_text("PRIVATE FILE")
    picture = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
    text = ('<p><img src="@@PLUGINFILE@@/own.png" alt="own"> '
            + "".join(f'<img src="{source}" alt="alt{number}"> ' for number, source in enumerate((
                "ctm-stack-file:../../../private.png", f"ctm-stack-file:{tmp_path}/private.png", f"ctm-stack-file:{tmp_path}/private.txt", "../private.png", "https://example.org/a.TEX")))
            + '<code>{{&lt; env CTM_TEST_VALUE &gt;}}</code></p><pre>{{&lt; env CTM_TEST_VALUE &gt;}}</pre>')
    xml = (ROOT / "native-questions/fixed-matrix.xml").read_text(encoding="utf-8").replace("<p>Enter a matrix", text + "<p>Enter a matrix", 1)
    xml = xml.replace("</questiontext>", f'<file name="own.png" path="/" encoding="base64">{picture}</file></questiontext>', 1)
    (page / "question.xml").write_text(xml, encoding="utf-8")
    (page / "page.qmd").write_text("---\ntitle: Page\nfilters: [ctm-stack]\nstack: {cas: maxima}\nctm-assessment: {variants: {approval: optional}}\n---\n\n"
                                   "```{.stack-question}\n#| label: matrix\n#| file: question.xml\n#| question: A fixed matrix\n#| variants: 1\n```\n")
    result = subprocess.run([os.environ.get("QUARTO", "quarto"), "render", "page.qmd", "--to", "gfm"], cwd=page, text=True, capture_output=True, timeout=600, env=env)
    assert result.returncode == 0, result.stdout + result.stderr
    printed = (page / "page.md").read_text(encoding="utf-8")
    pictures = [file.name for file in (page / "page_files/ctm-stack").iterdir()]
    assert len(pictures) == 1 and pictures[0].endswith("-own.png") and f"page_files/ctm-stack/{pictures[0]}" in printed, (pictures, printed)
    assert all(f"alt{number}" in printed for number in range(5)) and "private" not in printed, printed
    assert result.stderr.count("is not printed: it is not in the question") == 5, result.stderr
    assert printed.count("{{< env CTM_TEST_VALUE >}}") == 2 and "PRIVATE" not in printed, printed


def test_shared_feedback_context_and_policy_are_emitted_once_per_page():
    source = ("---\nlang: de\n---\n"
              "# Exercise\n\nImplicit lesson context before the card.\n\n"
              "::: {.callout-note .ai-feedback-ignore}\nConfidential example answer in hidden callout.\n:::\n\n"
              + _card("#| feedback: true\n", "#| label: first-context\n#| feedback-language: es\n")
              + "\n::: {#explanation .ai-context}\nUse $x^2$ in this explicit context.\n:::\n\n"
              + _card("#| feedback: true\n", "#| context: explanation\n#| label: policy-key\n")
              + "\n" + _card("#| feedback: true\n", "#| label: no-context\n#| context: none\n"))
    # Flat or under an owner folder; alone, or after ctm-libs' own filter (as
    # the CTM Assessment package lists it), whose preparation ctm-stack repeats.
    for owner, filters in (("", ("ctm-stack",)),
                           ("Erasmus-CTM", ("ctm-stack",)),
                           ("", ("ctm-libs", "ctm-stack"))):
        result, output = _fixture_render(source, owner=owner, filters=filters)
        assert result.returncode == 0, result.stdout + result.stderr
        cards = _feedback_cards(output)
        assert len(cards) == 3
        assert output.count('feedback-core.js') == 1
        assert cards[0]["context"]["mode"] == "auto"
        assert "Implicit lesson context" in cards[0]["context"]["text"]
        assert "Confidential example answer" not in cards[0]["context"]["text"]
        assert cards[0]["language"] == "es"
        assert cards[0]["uiLanguage"] == "de"
        assert cards[1]["context"]["mode"] == "explicit"
        assert cards[1]["context"]["refs"] == "explanation"
        assert cards[1]["policySelection"]["exercise"] == "policy-key"
        assert cards[2]["context"]["mode"] == "none"
        assert "ai-feedback-ignore" in output
        assert "data-ai-feedback-context=&quot;" not in output
        assert "data-stack-feedback&quot;" not in output  # source panes are authored only


def test_named_policy_uses_shared_yaml_selection():
    source = ("---\nai-feedback:\n  page-policy-files: feedback/chapter.yml\n---\n"
              + _card("#| feedback: true\n", "#| label: expansion-practice\n#| feedback-policy: short-hints\n"))
    policy = ("ai-feedback:\n  policies:\n    course:\n"
              "      base-prompt: Preserve the course notation.\n"
              "      max-words: 120\n    short-hints:\n"
              "      extends: course\n      steps:\n"
              "        - step-prompt: Ask for the next step.\n")
    result, output = _fixture_render(source, files={"feedback/chapter.yml": policy})
    assert result.returncode == 0, result.stdout + result.stderr
    assert _feedback_cards(output)[0]["policySelection"] == {
        "exercise": "expansion-practice", "name": "short-hints"}
    assert "short-hints" in output  # shared policy payload is emitted on the page
    result, _ = _fixture_render(source.replace("short-hints", "missing"),
                                files={"feedback/chapter.yml": policy})
    assert result.returncode != 0
    assert "unknown feedback-policy missing" in result.stdout + result.stderr


@pytest.mark.parametrize("policy, diagnostic", [
    ("policies:\n    old:\n      prompt: Ask a question.", "base-prompt"),
    ("policies:\n    old:\n      steps:\n        - prompt: Ask a question.", "step-prompt"),
    ("integrations:\n    math-exercise:\n      max-words: 80", "only define policies"),
    ("policies:\n    child:\n      extends: missing", "Unknown parent"),
    ("policies:\n    a:\n      extends: b\n    b:\n      extends: a", "Circular"),
])
def test_invalid_shared_policies_stop_rendering(policy, diagnostic):
    source = ("---\nai-feedback:\n  page-policy-files: invalid.yml\n---\n"
              + _card("#| feedback: true\n"))
    result, _ = _fixture_render(source, files={"invalid.yml": "ai-feedback:\n  " + policy + "\n"})
    assert result.returncode != 0
    assert diagnostic in result.stdout + result.stderr


def interface_level() -> int:
    """The ctm-libs interface level that ctm-stack.lua asks the bootstrap for."""
    asked = re.findall(r"\('ctm-stack', \{api = (\d+)\}\)", (ROOT / '_extensions/ctm-stack/ctm-stack.lua').read_text(encoding='utf-8'))
    assert len(asked) == 1, asked
    return int(asked[0])


def _ctm_libs_at_level(level: int) -> str:
    """ctm-libs' lua/ctm.lua, saying that it offers the given interface level."""
    code = (ctm_parts.CTM_LIBS / 'lua/ctm.lua').read_text()
    changed, count = re.subn(r'\bapi = \d+\}', 'api = %d}' % level, code)
    assert count == 1, 'the level of ctm-libs is no longer written as `api = n}` in lua/ctm.lua'
    return changed


def test_the_filter_asks_ctm_libs_for_the_level_of_the_interfaces_it_uses():
    """Level 4 (ctm-libs' docs/api.md, "Interface levels") brought the `stack` settings section, the ctm-stack catalogue,
    ctm.assets, ctm.variants and ctm.matrix, which every card uses, and level 5 ctm.settings.declare, which every page calls:
    a ctm-libs below the level the filter asks for stops the render with the update command instead of failing on a missing function."""
    level = interface_level()
    assert level >= 4
    # The assets of an equivalence reasoning cell (math-exercise loads them) read `stack: runtime-url` with ctm.assets too.
    equiv = re.findall(r"\('ctm-stack', \{api = (\d+)\}\)", (ROOT / '_extensions/ctm-stack/native/equiv-assets.lua').read_text(encoding='utf-8'))
    assert len(equiv) == 1 and int(equiv[0]) >= 4, equiv
    result, _ = _fixture_render('# Question\n\n' + _card(), files={'_extensions/ctm-libs/lua/ctm.lua': _ctm_libs_at_level(level - 1)})
    log = result.stdout + result.stderr
    assert result.returncode != 0, log
    assert 'ctm-stack needs a newer ctm-libs than' in log and 'Update CTM Assessment: ' in log, log


def test_lua_shell_at_its_interface_level_reads_stack_settings_without_source_panels():
    source = ('---\nlang: en\nctm-assessment:\n  lang: de\n  stop-after: 9\n'
              'stack:\n  lang: nb\n  feedback: false\n---\n' + _card(extra='#| label: saved-stack\n'))
    # A ctm-libs at exactly the level that the filter asks for is enough.
    result, output = _fixture_render(source, files={'_extensions/ctm-libs/lua/ctm.lua': _ctm_libs_at_level(interface_level())})
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'Valider svar' in output and 'Sjekk svar' in output
    assert 'data-lang="nb"' in output and 'data-stop-after="9"' in output
    assert 'stack-source-panels' not in output
    assert 'data-stack-feedback' not in output
    assert 'data-ctm-id="saved-stack"' in output
    doc = Document(output)
    card = doc.find(css_class='ctm-stack')[0]
    payload = json.loads(list(card.find('script', 'ctm-stack-data'))[0].text)
    assert payload['version'] == 2 and payload['backend']['id'] == 'sympy'
    assert set(payload['common']) == {'inputs', 'qtests', 'checker', 'renderMode', 'reviewCatalog'}
    assert all({'n', 'id', 'hash', 'display', 'plan'} <= item.keys() for item in payload['variants'])
    descriptors = doc.find('script', 'ctm-stack-backend')
    assert len(descriptors) == 1
    descriptor = json.loads(descriptors[0].text)
    assert set(descriptor) == {'id', 'version', 'adapter', 'requires'}
    assert descriptor['adapter'] == 'backends/sympy.js'


def test_the_card_names_the_mathjax_of_the_shared_asset_list():
    """The MathJax that the card starts when the page has none (data-mathjax) comes from ctm-libs' asset list, the one place for
    the versions of every component's browser libraries. The filter keeps no address of its own to fall back on."""
    source = (ROOT / '_extensions/ctm-stack/ctm-stack.lua').read_text(encoding='utf-8')
    assert 'cdn.jsdelivr.net/npm/mathjax' not in source
    assets = json.loads((ctm_parts.CTM_LIBS / 'assets.json').read_text())
    # Another version in the list: the card follows it.
    assets['assets']['mathjax3']['version'] = '3.2.1'
    result, output = _fixture_render('# Question\n\n' + _card(), files={'_extensions/ctm-libs/assets.json': json.dumps(assets)})
    assert result.returncode == 0, result.stdout + result.stderr
    named = re.findall(r'<section class="ctm-stack[^"]*"[^>]*\sdata-mathjax="([^"]*)"', output)
    expected = assets['assets']['mathjax3']['cdn'].replace('{version}', '3.2.1') + 'es5/tex-chtml.js'
    assert named == [expected], named


def test_a_card_without_its_script_has_nothing_to_press_and_says_so_in_the_page_language():
    """The build writes the buttons disabled and their rows hidden (ctm-stack.js enables and shows them when the card is set up), and the notice that stands
    where the question will be is in the language of the page."""
    notices = {'en': 'This question needs JavaScript.', 'nb': 'Dette spørsmålet krever JavaScript.', 'de': 'Diese Aufgabe benötigt JavaScript.'}
    for language, notice in notices.items():
        result, output = _fixture_render('---\nlang: %s\nstack:\n  lang: %s\n---\n' % (language, language) + _card(extra='#| label: pending-%s\n' % language))
        assert result.returncode == 0, result.stdout + result.stderr
        assert '<p class="stack-pending" lang="%s">%s</p>' % (language, notice) in output, (language, re.findall(r'<p class="stack-pending"[^>]*>[^<]*</p>', output))
        assert re.search(r'<div class="stack-toolbar"[^>]*\shidden', output) and re.search(r'<div class="stack-actions"[^>]*\shidden', output), re.findall(r'<div class="stack-(?:toolbar|actions)[^>]*>', output)
        buttons = re.findall(r'<button type="button" class="stack-(?:new-variant|validate|check|tests)"[^>]*>', output)
        assert len(buttons) >= 3 and all(' disabled' in button for button in buttons), buttons


def test_maxima_selection_stops_at_build_without_a_runtime_fallback():
    env = {key: value for key, value in ctm_parts.render_env().items() if key != 'CTM_STACK_NATIVE_PACKAGE'}
    result, output = _fixture_render(_card(extra='#| cas: maxima\n'), env=env)
    assert result.returncode != 0
    assert 'Stage the owned runtime-v4 package' in result.stdout + result.stderr
    assert 'ctm-stack-data' not in output


def test_default_maxima_without_a_staged_runtime_stops_and_names_both_choices():
    env = {key: value for key, value in ctm_parts.render_env().items() if key != 'CTM_STACK_NATIVE_PACKAGE'}
    result, output = _fixture_render(_card(), env=env, cas=None)
    log = result.stdout + result.stderr
    assert result.returncode != 0
    assert 'python _extensions/ctm-stack/stage-native.py --download --output _ctm-stack-native' in log, log
    assert 'stack: cas: sympy' in log
    assert 'ctm-stack-data' not in output and 'data-backend="sympy"' not in output


def test_the_default_notice_is_only_an_info_line_in_a_strict_build_and_does_not_say_since_1_0():
    """A strict build (ctm-assessment: strict: true) stops on every quarto.log.warning; a page without `cas:` has nothing wrong."""
    source = (ROOT / "_extensions/ctm-stack/ctm-stack.lua").read_text(encoding="utf-8")
    assert "since 1.0" not in source
    assert "ctm.settings.strictWarnings and ctm.settings.strictWarnings() then quarto.log.info(message) else quarto.log.warning(message)" in source


def test_the_default_is_announced_once_per_page_at_a_level_quarto_shows():
    notice = 'STACK cards without `cas:` use Maxima'
    two = _card() + '\n' + _card(extra='#| label: second\n')
    env = {key: value for key, value in ctm_parts.render_env().items() if key != 'CTM_STACK_NATIVE_PACKAGE'}
    result, _ = _fixture_render(two, env=env, cas=None)
    log = result.stdout + result.stderr
    assert log.count(notice) == 1 and log.split(notice)[0].endswith('(W) ctm-stack: '), log
    # Named by the project, or by the card, nothing is announced.
    result, _ = _fixture_render(_card(), cas='sympy')
    assert notice not in result.stdout + result.stderr
    result, _ = _fixture_render(_card(extra='#| cas: sympy\n'), env=env, cas=None)
    assert notice not in result.stdout + result.stderr


def _course(project: Path, cas: str | None) -> Path:
    """A course project with one card without `cas:` (one variant), and `stack: cas:` if given."""
    shutil.copytree(ROOT / "_extensions/ctm-stack", project / "_extensions/ctm-stack")
    ctm_parts.install(project)
    (project / "_quarto.yml").write_text("project:\n  type: default\nfilters:\n  - ctm-stack\n"
                                         + (f"stack:\n  cas: {cas}\n" if cas else ""))
    shutil.copy2(QUESTION, project / "question.xml")
    (project / "test.qmd").write_text(_card(extra="#| variants: 1\n"))
    return project


def _variants(project: Path, *arguments: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-I", str(project / "_extensions/ctm-stack/question-variants.py"),
                           *arguments, "--project", str(project), "--file", "test.qmd", "--label", "fixture-stack"],
                          env=env or ctm_parts.render_env(), capture_output=True, text=True, timeout=330)


def _approve_first(project: Path) -> None:
    generated = _variants(project, "generate25more")
    assert generated.returncode == 0, generated.stderr
    response = json.loads(generated.stdout)
    record = response["records"][0]
    decision = project / "decision.json"
    decision.write_text(json.dumps({"version": 1, "label": "fixture-stack", "action": "decide",
        "baseHash": response["baseHash"], "manifest": "_variants/fixture-stack.yml",
        "decision": {"id": record["id"], "hash": record["hash"], "status": "approved", "by": "test"}}))
    # A person's click on the review page: the review server marks its child process so, and a plain
    # `apply` is refused in an agent session (tests/test_agent_approval.py).
    applied = _variants(project, "apply", str(decision), env=dict(ctm_parts.render_env(), CTM_VARIANTS_REVIEW_PAGE="1"))
    assert applied.returncode == 0, applied.stderr


def test_a_request_without_backend_uses_the_projects_cas_not_a_default(tmp_path):
    """A version-1 request without `backend` (the student export sends one) is
    resolved with `stack: cas:` as the build resolves it; neither side assumes."""
    block = _card(extra="#| variants: 1\n").split("\n")[1:-2]
    env = {key: value for key, value in ctm_parts.render_env().items() if key != "CTM_STACK_NATIVE_PACKAGE"}
    for cas in ("sympy", None):
        project = _course(tmp_path / str(cas), cas)
        request = {"version": 1, "action": "resolve", "source": "\n".join(block), "question": "",
                   "options": dict(line[3:].split(": ", 1) for line in block),
                   "projectRoot": str(project), "file": "test.qmd", "sourceFile": "test.qmd",
                   "label": "fixture-stack", "manifest": "_variants/fixture-stack.yml",
                   "approval": "required", "renderMode": "review"}
        result = subprocess.run([sys.executable, "-I", str(project / "_extensions/ctm-stack/question-variants.py"), "--stdin"],
                                input=json.dumps(request), env=env, capture_output=True, text=True, timeout=330)
        assert "backend mismatch" not in result.stderr, result.stderr
        if cas:
            assert result.returncode == 0, result.stderr
            assert json.loads(result.stdout)["payload"]["backend"]["id"] == "sympy"
        else:
            assert result.returncode != 0 and "Stage the owned runtime-v4 package" in result.stderr, result.stderr


def _export_student_previews(tmp_path: Path, cas: str | None, env: dict[str, str]) -> str:
    project = _course(tmp_path / "course", cas)
    assert _variants(project, "generate25more", env=env).returncode == 0
    review = _variants(project, "review", env=env)
    assert review.returncode == 0, review.stderr
    (tmp_path / "review.json").write_text(review.stdout)
    result = subprocess.run([sys.executable, "-I", str(project / "_extensions/ctm-stack/variants-review.py"),
        "--project", str(project), "--file", "test.qmd", "--label", "fixture-stack",
        "--export-student-previews", str(tmp_path / "students"), "--response-json", str(tmp_path / "review.json"),
        "--url-prefix", "students/fixture-stack"], env=env, capture_output=True, text=True, timeout=330)
    assert result.returncode == 0, result.stderr
    assert list(json.loads(result.stdout)["studentPreviews"]) == [record["id"] for record in json.loads(review.stdout)["records"]]
    return (tmp_path / "students/default/index.html").read_text()


def test_student_export_of_a_card_without_cas_follows_the_project_setting(tmp_path):
    page = _export_student_previews(tmp_path, "sympy", ctm_parts.render_env())
    assert 'data-backend="sympy"' in page and 'data-backend="maxima"' not in page


def test_student_export_of_a_card_without_cas_is_native_by_default(tmp_path):
    """The default path: no `stack: cas:` anywhere, so the export is Maxima's (the staged runtime-v4)."""
    runtime = os.environ.get("CTM_STACK_NATIVE_PACKAGE") or str(ROOT / ".cache/native-v4")
    if not (Path(runtime) / "package.json").is_file() or shutil.which(os.environ.get("CTM_STACK_NODE", "node")) is None:
        pytest.skip("the default (Maxima) export needs a staged runtime-v4 and Node")
    page = _export_student_previews(tmp_path, None, dict(ctm_parts.render_env(), CTM_STACK_NATIVE_PACKAGE=runtime))
    assert 'data-backend="maxima"' in page and 'data-backend="sympy"' not in page


def test_native_generation_offers_the_xmls_deployed_seeds_first(tmp_path):
    """Moodle's `<deployedseed>`s, in XML order, through the real producer; the owned sequence follows."""
    runtime = os.environ.get("CTM_STACK_NATIVE_PACKAGE") or str(ROOT / ".cache/native-v4")
    source = ROOT / "questions/corpus/AlgMap-4-1.xml"
    if not (Path(runtime) / "package.json").is_file() or shutil.which(os.environ.get("CTM_STACK_NODE", "node")) is None or not source.is_file():
        pytest.skip("needs a staged runtime-v4, Node and the corpus examples")
    import xml.etree.ElementTree as ET
    deployed = [int(d.text) for d in ET.parse(source).getroot().find("question").findall("deployedseed")]
    project = _course(tmp_path / "course", None)
    shutil.copy2(source, project / "question.xml")
    (project / "test.qmd").write_text(_card(extra="#| variants: 12\n").replace(
        "Expand a product (form-sensitive)", ET.parse(source).getroot().find("question").findtext("name/text")))
    env = dict(ctm_parts.render_env(), CTM_STACK_NATIVE_PACKAGE=runtime)
    first = _variants(project, "generate25more", env=env)
    assert first.returncode == 0, first.stderr
    ids = [record["id"] for record in json.loads(first.stdout)["records"]]
    assert ids[:len(deployed)] == [f"seed={seed}" for seed in deployed][:len(ids)], (ids, deployed)
    assert ids[len(deployed):] == [f"seed={n}" for n in range(1, 1 + len(ids) - len(deployed))], ids
    # More: the owned sequence goes on from 1, not after the largest deployed seed.
    more = _variants(project, "generate25more", env=env)
    assert more.returncode == 0, more.stderr
    later = [record["id"] for record in json.loads(more.stdout)["records"]]
    extra = [int(i[5:]) for i in later[len(ids):]]
    assert later[:len(ids)] == ids and extra[0] == len(ids) - len(deployed) + 1 and extra == sorted(extra) and extra[-1] < 1000, later


def test_sympy_approvals_under_the_maxima_default_name_stack_cas_sympy(tmp_path):
    """Upgrading: a card without `cas:` approved under SymPy builds with Maxima,
    which does not replay SymPy tapes; the stop says how to keep the approvals."""
    project = _course(tmp_path / "course", "sympy")
    _approve_first(project)
    env = ctm_parts.render_env()
    env.pop("CTM_VARIANTS", None)
    published = subprocess.run([os.environ.get("QUARTO", "quarto"), "render"], cwd=project, env=env,
                               capture_output=True, text=True, timeout=300)
    assert published.returncode == 0, published.stdout + published.stderr
    # The message, from the wrapper's own reading of the retained history.
    check = ("import importlib.util,json,sys\n"
             "spec=importlib.util.spec_from_file_location('qv',sys.argv[1]);m=importlib.util.module_from_spec(spec)\n"
             "spec.loader.exec_module(m);m.install_imports()\n"
             "print(m.sympy_approvals(json.loads(sys.argv[2]),ValueError(m.PUBLISH_GATE)))\n")
    payload = json.dumps({"projectRoot": str(project), "manifest": "_variants/fixture-stack.yml",
                          "label": "fixture-stack", "file": "test.qmd"})

    def hint_with(settings: str) -> str:
        (project / "_quarto.yml").write_text("project:\n  type: default\nfilters:\n  - ctm-stack\n" + settings)
        hint = subprocess.run([sys.executable, "-I", "-c", check, str(project / "_extensions/ctm-stack/question-variants.py"), payload],
                              env=env, capture_output=True, text=True, timeout=120)
        assert hint.returncode == 0, hint.stderr
        return hint.stdout

    # No setting: the default says so. An explicit `stack: cas: maxima` is not "the default".
    unset = hint_with("")
    assert "approved variants only for SymPy" in unset and "`stack: cas: sympy`" in unset, unset
    assert "has no `cas:`" in unset and "(the default from ctm-stack 1.0)" in unset, unset
    named = hint_with("stack:\n  cas: maxima\n")
    assert "approved variants only for SymPy" in named and "`stack: cas: sympy`" in named, named
    assert "this project sets `stack: cas: maxima`" in named and "default" not in named, named
    runtime = os.environ.get("CTM_STACK_NATIVE_PACKAGE") or str(ROOT / ".cache/native-v4")
    if not (Path(runtime) / "package.json").is_file() or shutil.which(os.environ.get("CTM_STACK_NODE", "node")) is None:
        pytest.skip("the default (Maxima) build needs a staged runtime-v4 and Node")
    (project / "_quarto.yml").write_text("project:\n  type: default\nfilters:\n  - ctm-stack\n")
    result = subprocess.run([os.environ.get("QUARTO", "quarto"), "render"], cwd=project,
                            env=dict(env, CTM_STACK_NATIVE_PACKAGE=runtime), capture_output=True, text=True, timeout=300)
    log = result.stdout + result.stderr
    assert result.returncode != 0
    assert "at least one current approved variant" in log and "approved variants only for SymPy" in log, log
    assert "set `stack: cas: sympy` in the project settings" in log, log


def test_feedback_auto_is_on_but_block_false_overrides_it():
    result, output = _fixture_render(_card() + '\n' + _card('#| feedback: false\n', '#| label: feedback-off\n'))
    assert result.returncode == 0, result.stdout + result.stderr
    assert len(_feedback_cards(output)) == 1
    assert 'ctm-locale-ctm-stack' in output


def test_stack_variant_publication_gate_and_retired_seed_are_explicit():
    env=ctm_parts.render_env()
    env.pop('CTM_VARIANTS',None)
    result,_=_fixture_render(_card(),env=env)
    assert result.returncode!=0
    assert 'at least one current approved' in result.stdout+result.stderr
    result,_=_fixture_render(_card(extra='#| seed: 17\n'))
    assert result.returncode!=0
    assert 'seed: was removed' in result.stdout+result.stderr


def test_review_payload_has_native_identities_without_a_selection_menu():
    result,output=_fixture_render(_card())
    assert result.returncode==0,result.stdout+result.stderr
    doc=Document(output)
    data=json.loads(doc.find('script','ctm-stack-data')[0].text)
    assert data['common']['renderMode']=='review'
    assert data['variants']
    assert all(v['n'] is None and v['proposal'] and len(v['hash'])==16 for v in data['variants'])
    assert not doc.find('select','stack-variant')
    assert len(doc.find('button','stack-new-variant'))==1


def test_readme_examples_render():
    """The README's card examples are what authors copy first; each renders."""
    snippets = [snippet for snippet in re.findall(r"````markdown\n(.*?)````", (ROOT / "README.md").read_text(), re.S)
                if "{.stack-question}" in snippet]
    assert len(snippets) >= 2
    for snippet in snippets:
        result, output = _fixture_render("# Example\n\n" + snippet,
                                         files={"questions/polynomial-expansion.xml": QUESTION.read_text()})
        assert result.returncode == 0, snippet + result.stdout + result.stderr
        assert len(Document(output).find(css_class="ctm-stack")) == 1, snippet
