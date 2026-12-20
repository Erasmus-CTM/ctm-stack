"""tools/stack-sympy-inventory.py: the STACK cards of a course written for stack-sympy, and what each one must change for ctm-stack.

The fixture course (tests/fixtures/stack-sympy-course) has old cards (a seed, no label, python-checkers, a misspelt option, the engine
left to the default, a block with braces and no dot), cards that are already moved, a label that two questions use, the same card on two
pages, an example of a card inside a longer fence, and a page in a folder that Quarto does not build.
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
    return {(entry["page"], card["line"]): card for entry in result["pages"] for card in entry["cards"]}


def changes(card: dict) -> str:
    return "\n".join(card["changes"])


def test_the_fixture_course_lists_every_card_with_its_options_and_needs_changes():
    status, result = inventory()
    assert status == 1
    found = cards(result)
    # _drafts/ is not built by Quarto, and the example inside the longer fence is not a card.
    assert sorted(found) == [("review/copy.qmd", 5), ("week1.qmd", 7), ("week1.qmd", 15), ("week1.qmd", 36), ("week2.qmd", 9), ("week2.qmd", 18)]
    assert [(card["label"], card["seed"], card["pythonCheckers"]) for card in found.values()] == [
        ("w2-expand", None, False), (None, "4", False), ("w1-basis", "1", True), ("w1-braces", None, False), ("w2-expand", None, False), ("w1-basis", None, False)]
    assert result["cards"] == 6 and result["needChanges"] == 4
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


def test_the_report_counts_the_cards_of_each_page_and_points_to_the_guide():
    done = run(COURSE)
    assert done.returncode == 1, done.stderr
    lines = done.stdout.splitlines()
    assert "week1.qmd: 3 cards (seed: 2, label: 2, python-checkers: 1); 3 need changes" in lines
    assert "review/copy.qmd: 1 card (seed: 0, label: 1, python-checkers: 0); nothing to change" in lines
    assert "  line 7: label (none), seed 4, python-checkers no" in lines
    assert lines[-1] == ('3 pages, 6 cards (seed: 2, label: 5, python-checkers: 1); 4 cards need changes. '
                         'See the authoring guide of ctm-stack, "Moving an older stack-sympy course".')


def test_a_course_that_has_moved_needs_nothing_and_exits_zero(tmp_path):
    course = tmp_path / "course"
    shutil.copytree(COURSE, course)
    for page in ("week1.qmd", "week2.qmd"):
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
