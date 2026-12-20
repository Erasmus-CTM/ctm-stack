"""tools/stack-sympy-inventory.py: the STACK cards of a course written for stack-sympy, and what each one must change for ctm-stack.

The fixture course (tests/fixtures/stack-sympy-course) has old cards (a seed, no label, python-checkers, a misspelt option, the engine
left to the default, a block with braces and no dot), cards that are already moved, a label that two questions use, the same card on two
pages, an example of a card inside a longer fence, a page in a folder that Quarto does not build, a README that Quarto leaves out of the
project, and a page whose cards are in files that it includes ({{< include >}}), one of them included by the other.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools/stack-sympy-inventory.py"
COURSE = ROOT / "tests/fixtures/stack-sympy-course"


def run(*arguments, cwd=None, tool=TOOL) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(tool), *map(str, arguments)], cwd=cwd, capture_output=True, text=True, encoding="utf-8", timeout=60)


def inventory(path=COURSE) -> tuple[int, dict]:
    done = run("--json", path)
    return done.returncode, json.loads(done.stdout)


def cards(result: dict) -> dict:
    """The cards by the file and line they are written on (an included file, or the page)."""
    return {(card["included"] or entry["page"], card["line"]): card for entry in result["pages"] for card in entry["cards"]}


def changes(card: dict) -> str:
    return "\n".join(card["changes"])


def test_the_fixture_course_lists_every_card_with_its_options_and_needs_changes():
    status, result = inventory()
    assert status == 1
    found = cards(result)
    # _drafts/ is not built by Quarto, nor is README.md or a file that no page includes (_parts/_unused.qmd, named only in an escaped
    # example), and the example inside the longer fence is not a card. The cards of week 3 are in the files that it includes.
    assert sorted(found) == [("_parts/_card.qmd", 3), ("_parts/_note.qmd", 3), ("review/copy.qmd", 5), ("week1.qmd", 7), ("week1.qmd", 15),
                             ("week1.qmd", 36), ("week2.qmd", 9), ("week2.qmd", 18)]
    assert [(card["label"], card["seed"], card["pythonCheckers"]) for card in found.values()] == [
        ("w2-expand", None, False), (None, "4", False), ("w1-basis", "1", True), ("w1-braces", None, False), ("w2-expand", None, False), ("w1-basis", None, False),
        ("w3-limit", "3", True), ("w3-note", None, False)]
    assert [entry["page"] for entry in result["pages"]] == ["review/copy.qmd", "week1.qmd", "week2.qmd", "week3.qmd"]
    assert result["cards"] == 8 and result["needChanges"] == 5
    assert result["optionsFile"].replace("\\", "/").endswith("_extensions/ctm-stack/options.yml")


def test_each_card_names_the_restrictions_it_hits():
    found = cards(inventory()[1])
    old = changes(found[("week1.qmd", 7)])
    assert "remove `seed:`" in old and "add a `label:`" in old
    assert "built with Maxima now: set `stack: cas: sympy` in _quarto.yml" in old
    checked = changes(found[("week1.qmd", 15)])
    assert "replace `python-checkers:` with `checker:`" in checked
    assert "`#| feedbak` is not an option of ctm-stack (did you mean `feedback`?)" in checked
    # seed and python-checkers have their own advice, not that of an unknown option
    assert "`#| seed` is not" not in checked and "`#| python-checkers` is not" not in checked
    assert "the label `w1-basis` is also used by another question (week2.qmd:18)" in checked
    assert "the label `w1-basis` is also used by another question (week1.qmd:15)" in changes(found[("week2.qmd", 18)])
    assert "write ```{.stack-question}" in changes(found[("week1.qmd", 36)])
    # SymPy chosen in the page's header (week2) and in the folder's _metadata.yml (review); the same card on two pages shares its label
    assert found[("week2.qmd", 9)]["changes"] == [] and found[("review/copy.qmd", 5)]["changes"] == []
    # An included card has the restrictions of a card on the page, and the engine of the page that includes it.
    included = changes(found[("_parts/_card.qmd", 3)])
    assert "remove `seed:`" in included and "replace `python-checkers:`" in included and "built with Maxima now" in included
    assert found[("_parts/_note.qmd", 3)]["changes"] == []


def test_the_report_counts_the_cards_of_each_page_and_points_to_the_guide():
    done = run(COURSE)
    assert done.returncode == 1, done.stderr
    lines = done.stdout.splitlines()
    assert "week1.qmd: 3 cards (seed: 2, label: 2, python-checkers: 1); 3 need changes" in lines
    assert "review/copy.qmd: 1 card (seed: 0, label: 1, python-checkers: 0); nothing to change" in lines
    assert "  line 7: label (none), seed 4, python-checkers no" in lines
    assert "week3.qmd: 2 cards (seed: 1, label: 2, python-checkers: 1); 1 needs changes" in lines
    assert "  line 3 of _parts/_card.qmd: label w3-limit, seed 3, python-checkers yes" in lines
    assert lines[-1] == ('4 pages, 8 cards (seed: 3, label: 7, python-checkers: 2); 5 cards need changes. '
                         'See the authoring guide of ctm-stack, "Moving an older stack-sympy course".')


def test_a_course_that_has_moved_needs_nothing_and_exits_zero(tmp_path):
    course = tmp_path / "course"
    shutil.copytree(COURSE, course)
    for page in ("week1.qmd", "week2.qmd", "week3.qmd"):
        (course / page).unlink()
    done = run(course)
    assert done.returncode == 0, done.stdout
    assert done.stdout.splitlines()[-1] == "1 page, 1 card (seed: 0, label: 1, python-checkers: 0); no card needs a change."
    (course / "review/copy.qmd").unlink()
    done = run(course)
    assert done.returncode == 0 and done.stdout.strip() == "No STACK cards were found."


def test_a_page_given_alone_uses_its_project_settings_and_a_missing_path_is_an_error():
    status, result = inventory(COURSE / "review/copy.qmd")
    assert status == 0 and [entry["page"] for entry in result["pages"]] == ["copy.qmd"]
    done = run(COURSE / "no-such-page.qmd")
    assert done.returncode == 2 and "not found" in done.stderr


def test_a_card_in_an_included_file_is_listed_under_each_page_that_includes_it(tmp_path):
    # A course whose only STACK card is in a file that Quarto includes: the build of the page stops on `seed:`, so the list must name it.
    course = tmp_path / "course"
    (course / "_parts").mkdir(parents=True)
    (course / "_quarto.yml").write_text("project:\n  type: website\n", encoding="utf-8")
    (course / "_parts/_card.qmd").write_text("Text\n\n```{.stack-question}\n#| label: kept\n#| file: q.xml\n#| question: Q\n#| seed: 2\n"
                                             "#| python-checkers: |\n#|   def check(a):\n#|       return True\n```\n", encoding="utf-8")
    (course / "index.qmd").write_text("# Home\n\n{{< include _parts/_card.qmd >}}\n\n{{< include _parts/_missing.qmd >}}\n", encoding="utf-8")
    status, result = inventory(course)
    assert status == 1
    assert [(entry["page"], [(card["included"], card["line"], card["label"]) for card in entry["cards"]]) for entry in result["pages"]] == [
        ("index.qmd", [("_parts/_card.qmd", 3, "kept")])]
    assert "remove `seed:`" in changes(result["pages"][0]["cards"][0]) and "replace `python-checkers:`" in changes(result["pages"][0]["cards"][0])
    done = run(course)
    assert "index.qmd: 1 card (seed: 1, label: 1, python-checkers: 1); 1 needs changes" in done.stdout.splitlines()
    assert "  line 3 of _parts/_card.qmd: label kept, seed 2, python-checkers yes" in done.stdout.splitlines()
    # The same card included by another page is the same question; included twice on one page, its label is used twice there.
    (course / "other.qmd").write_text("# Other\n\n{{< include /_parts/_card.qmd >}}\n", encoding="utf-8")
    (course / "twice.qmd").write_text("# Twice\n\n{{< include _parts/_card.qmd >}}\n\n{{< include '_parts/_card.qmd' >}}\n", encoding="utf-8")
    found = {(entry["page"], number): card for entry in inventory(course)[1]["pages"] for number, card in enumerate(entry["cards"])}
    assert sorted(found) == [("index.qmd", 0), ("other.qmd", 0), ("twice.qmd", 0), ("twice.qmd", 1)]
    assert "also used by another question" not in changes(found[("index.qmd", 0)]) + changes(found[("other.qmd", 0)])
    assert "the label `kept` is also used by another question (twice.qmd (_parts/_card.qmd:3))" in changes(found[("twice.qmd", 0)])


def test_readme_files_are_not_pages_but_a_file_given_by_name_is_read(tmp_path):
    # Quarto leaves README.md, README.qmd and README.Rmd out of a project; .Rmd pages are built.
    course = tmp_path / "course"
    (course / "notes").mkdir(parents=True)
    card = "```{.stack-question}\n#| seed: 1\n```\n"
    for name in ("README.md", "README.qmd", "notes/README.Rmd", "notes/week.Rmd"):
        (course / name).write_text("# Page\n\n" + card, encoding="utf-8")
    status, result = inventory(course)
    assert status == 1 and [entry["page"] for entry in result["pages"]] == ["notes/week.Rmd"]
    status, result = inventory(course / "README.md")
    assert status == 1 and [entry["page"] for entry in result["pages"]] == ["README.md"]


def test_the_folders_that_quarto_leaves_out_are_not_read(tmp_path):
    # Quarto leaves out what is in folders named node_modules, renv, packrat, rsconnect, venv or env, at any depth, and only those:
    # a folder with another name is built, also a Python environment (pyvenv.cfg) with another name.
    course = tmp_path / "course"
    card = "# Page\n\n```{.stack-question}\n#| seed: 1\n```\n"
    for name in ("node_modules/pkg/doc.md", "renv/lib/doc.md", "packrat/doc.qmd", "rsconnect/doc.md", "venv/doc.md", "notes/env/doc.md",
                 "envs/doc.md", "python/doc.md", "index.qmd"):
        (course / name).parent.mkdir(parents=True, exist_ok=True)
        (course / name).write_text(card, encoding="utf-8")
    (course / "python/pyvenv.cfg").write_text("home = /usr/bin\n", encoding="utf-8")
    (course / "_quarto.yml").write_text("project:\n  type: default\n", encoding="utf-8")
    status, result = inventory(course)
    read = [entry["page"] for entry in result["pages"]]
    assert status == 1 and read == ["envs/doc.md", "index.qmd", "python/doc.md"]
    quarto = shutil.which("quarto")
    if quarto:  # the same pages as the project's inputs in Quarto's own view
        done = subprocess.run([quarto, "inspect", str(course)], capture_output=True, text=True, encoding="utf-8", timeout=120)
        assert done.returncode == 0, done.stderr
        inputs = json.loads(done.stdout)["files"]["input"]
        assert sorted(Path(name).resolve().relative_to(course.resolve()).as_posix() for name in inputs) == read


def test_a_math_exercise_with_the_label_of_a_card_is_another_question(tmp_path):
    course = tmp_path / "course"
    course.mkdir()
    (course / "_quarto.yml").write_text("project:\n  type: default\nstack:\n  cas: sympy\n", encoding="utf-8")
    (course / "a.qmd").write_text("# A\n\n```{.stack-question}\n#| label: shared\n#| file: q.xml\n#| question: Q\n```\n", encoding="utf-8")
    (course / "b.qmd").write_text("# B\n\n```{.math-exercise}\n#| label: shared\nx\n```\n", encoding="utf-8")
    (course / "c.qmd").write_text("# C\n\n```{.stack-question}\n#| label: twice\n#| file: q.xml\n#| question: Q\n```\n\n"
                                  "```{.stack-question}\n#| label: twice\n#| file: q.xml\n#| question: Q\n```\n", encoding="utf-8")
    status, result = inventory(course)
    found = cards(result)
    assert status == 1
    assert "also used by another question (b.qmd:3)" in changes(found[("a.qmd", 3)])
    # the same card twice on one page: a page may not show two cards with one label
    assert "(c.qmd:9)" in changes(found[("c.qmd", 3)]) and "(c.qmd:3)" in changes(found[("c.qmd", 9)])


def test_without_an_options_file_the_option_names_are_not_checked_and_it_says_so(tmp_path):
    alone = tmp_path / "download" / "stack-sympy-inventory.py"
    alone.parent.mkdir()
    shutil.copyfile(TOOL, alone)
    done = run(COURSE, tool=alone)
    assert done.returncode == 1
    assert done.stdout.startswith("Option names were not checked: no options.yml of ctm-stack was found")
    assert "feedbak" not in done.stdout and "remove `seed:`" in done.stdout


def older_options(course: Path) -> Path:
    """An options.yml of an older ctm-stack installed in the course: it does not list `feedback`."""
    options = course / "_extensions/ctm-stack/options.yml"
    options.parent.mkdir(parents=True)
    options.write_text("options:\n" + "".join(f"  - key: {key}\n    where: cell\n" for key in ("label", "file", "question", "variants")),
                       encoding="utf-8")
    return options


def test_the_option_names_are_those_of_the_checkout_before_those_installed_in_the_course(tmp_path):
    course = tmp_path / "course"
    shutil.copytree(COURSE, course)
    older_options(course)
    status, result = inventory(course)
    assert result["ownOptions"] and result["optionsFile"] == str(ROOT / "_extensions/ctm-stack/options.yml")
    assert "`#| feedbak` is not an option of ctm-stack (did you mean `feedback`?)" in changes(cards(result)[("week1.qmd", 15)])
    assert not run(course).stdout.startswith("Option names")


def test_a_file_downloaded_alone_uses_the_options_installed_in_the_course_and_says_so(tmp_path):
    alone = tmp_path / "download" / "stack-sympy-inventory.py"
    alone.parent.mkdir()
    shutil.copyfile(TOOL, alone)
    course = tmp_path / "course"
    shutil.copytree(COURSE, course)
    options = older_options(course)
    done = run(course, tool=alone)
    assert done.returncode == 1
    assert done.stdout.splitlines()[0] == f"Option names are those of the ctm-stack installed in the course ({options}), which may be older than this file."
    # That list has no `feedback`, so the misspelling is reported without a suggestion.
    assert "`#| feedbak` is not an option of ctm-stack and is ignored" in done.stdout


def test_without_pyyaml_the_engine_is_read_from_the_usual_layout(monkeypatch):
    spec = importlib.util.spec_from_file_location("stack_sympy_inventory", TOOL)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    monkeypatch.setitem(sys.modules, "yaml", None)  # `import yaml` raises ImportError
    assert tool.stack_cas("project:\n  type: website\nstack:\n  source-panels: true\n  cas: sympy # keep it\nformat: html\n") == "sympy"
    assert tool.stack_cas("stack: {cas: 'maxima', lang: nb}\n") == "maxima"
    assert tool.stack_cas("project:\n  type: website\nstack:\n  lang: nb\nformat:\n  cas: sympy\n") is None
    assert tool.stack_cas("title: T\n") is None


def test_the_restrictions_are_those_of_the_filter():
    # If the filter changes what it refuses, the inventory must change with it.
    lua = (ROOT / "_extensions/ctm-stack/ctm-stack.lua").read_text(encoding="utf-8")
    assert "fail('python-checkers: was removed" in lua and "fail('seed: was removed" in lua
    assert "opts.label:match('^[%w][%w_.-]*$') or opts.label:find('..',1,true)" in lua
    assert "fail('#| file: is required')" in lua and "fail('#| question: is required')" in lua
    assert "fail('only #| key: value options are allowed')" in lua
    assert "{default='maxima'}" in lua


def test_the_authoring_guide_starts_the_move_with_the_inventory():
    guide = (ROOT / "docs/authoring.qmd").read_text(encoding="utf-8")
    move = guide[guide.index("### Moving an older stack-sympy course"):]
    first = move[move.index("\n1. "):move.index("\n2. ")]
    assert "stack-sympy-inventory.py" in first
    # The command for Windows, where Python is `python` or `py`, and what the inventory does not read.
    assert "python stack-sympy-inventory.py ." in first and "`.ipynb`" in first and "`node_modules`" in first
