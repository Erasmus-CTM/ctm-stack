"""A generated label names one review history for the whole project, so two questions may not share it.

SymPy cards (no staged Maxima runtime needed), the real filter and the real wrappers, against the installed ctm-checkers.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import ctm_parts
from test_agent_approval import CARD, LABEL, course, environment, export, generate, ok, person_approves

QUARTO = os.environ.get("QUARTO", "quarto")


def render(project: Path, page: str | None = None) -> subprocess.CompletedProcess:
    env = dict(environment(), CTM_STACK_PYTHON=sys.executable)
    return subprocess.run([QUARTO, "render", *([page] if page else [])], cwd=project, env=env, capture_output=True, text=True, timeout=600)


def test_two_pages_with_one_label_stop_the_build_before_any_history_is_changed(tmp_path):
    project = course(tmp_path)
    (project / "lessons").mkdir()
    (project / "lessons/second.qmd").write_text("# Second\n\n" + CARD.replace("file: question.xml", "file: ../question.xml")
                                                .replace("Expand a product (form-sensitive)", "Another question"))
    done = render(project)
    log = done.stdout + done.stderr
    assert done.returncode != 0, log
    assert f'The label "{LABEL}" is used by more than one question' in log, log
    assert "lessons/second.qmd (STACK question, line 3)" in log and "test.qmd (STACK question, line 3)" in log, log
    assert "Rename the label in one of them" in log and "No history was changed" in log
    assert not (project / "_variants").exists()


def test_the_same_card_on_several_pages_is_one_question(tmp_path):
    project = course(tmp_path)
    (project / "lessons").mkdir()
    (project / "lessons/copy.qmd").write_text("# Copy\n\n" + CARD.replace("file: question.xml", "file: ../question.xml"))
    generate(project)
    saved = json.loads((project / f"_variants/{LABEL}.yml").read_text())
    assert saved["owner"] == {"file": "lessons/copy.qmd", "component": "ctm-stack"}  # the first page in alphabetical order
    done = render(project, "lessons/copy.qmd")
    assert "more than one question" not in done.stdout + done.stderr, done.stdout + done.stderr


def test_a_math_exercise_and_a_stack_card_with_the_same_label_stop_the_build(tmp_path):
    project = course(tmp_path)
    (project / "math.qmd").write_text("# Math\n\n```{.math-exercise}\n#| label: " + LABEL + "\n#| variables: |\n#|   a = pick([1, 2])\n_[{@a@}]\n```\n")
    done = render(project, "test.qmd")
    log = done.stdout + done.stderr
    assert done.returncode != 0, log
    assert "math.qmd (math exercise, line 3)" in log and "test.qmd (STACK question, line 3)" in log, log
    assert not (project / "_variants").exists()


def test_different_labels_build_and_the_history_records_its_page(tmp_path):
    project = course(tmp_path)
    (project / "second.qmd").write_text("# Second\n\n" + CARD.replace("label: " + LABEL, "label: another-card"))
    generate(project)
    saved = json.loads((project / f"_variants/{LABEL}.yml").read_text())
    assert saved["owner"] == {"file": "test.qmd", "component": "ctm-stack"}
    done = render(project, "second.qmd")  # a different label: no clash with test.qmd
    assert done.returncode != 0 and "No history was changed" not in done.stdout + done.stderr
    assert "needs at least one current approved variant" in done.stdout + done.stderr


def test_a_history_from_before_pages_were_recorded_keeps_its_approvals_and_builds(tmp_path):
    project = course(tmp_path)
    generated = generate(project)
    person_approves(project, generated["records"][0], generated["baseHash"])
    path = project / f"_variants/{LABEL}.yml"
    saved = json.loads(path.read_text())
    assert saved["owner"]["file"] == "test.qmd"
    del saved["owner"]
    path.write_text(json.dumps(saved, indent=2) + "\n")
    before = path.read_bytes()
    done = render(project, "test.qmd")
    assert done.returncode == 0, done.stdout + done.stderr
    assert path.read_bytes() == before, "building must not change the history"
    # The next save adds the page, and the approval stays.
    again = export(project)
    assert again["proposals"]
    shutil.copy2(path, tmp_path / "kept.yml")
    after = json.loads(path.read_text())
    assert [entry["status"] for entry in after["decisions"]] == ["approved"]


def test_the_same_card_added_on_an_earlier_page_after_a_save_builds_on_both_pages(tmp_path):
    project = course(tmp_path)
    generated = generate(project)
    person_approves(project, generated["records"][0], generated["baseHash"])
    path = project / f"_variants/{LABEL}.yml"
    assert json.loads(path.read_text())["owner"]["file"] == "test.qmd"
    (project / "a-english.qmd").write_text("# English\n\n" + CARD)  # sorts before test.qmd
    done = render(project)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "more than one question" not in done.stdout + done.stderr
    assert json.loads(path.read_text())["owner"]["file"] == "test.qmd"


def test_a_page_that_is_no_longer_built_hands_its_history_over(tmp_path):
    project = course(tmp_path)
    generated = generate(project)
    person_approves(project, generated["records"][0], generated["baseHash"])
    (project / "_quarto.yml").write_text((project / "_quarto.yml").read_text().replace("project:\n  type: default\n",
                                          "project:\n  type: default\n  render: ['*.qmd', '!test.qmd']\n"))
    (project / "new.qmd").write_text("# New\n\n" + CARD)
    done = render(project)
    assert "more than one question" not in done.stdout + done.stderr, done.stdout + done.stderr
