"""Which Python the build runs for STACK cards, and what it says when that Python is not usable.

The choice is a small Lua module (`python-command.lua`), run here with Quarto's own Lua. Windows cannot be run in this
test: its choice is checked by passing the operating-system name that Pandoc reports there (`mingw32`).
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

import ctm_parts

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "_extensions/ctm-stack/python-command.lua"
QUARTO = os.environ.get("QUARTO", "quarto")


def lua(tmp_path: Path, body: str) -> str:
    script = tmp_path / "check.lua"
    script.write_text("local m = dofile(" + json.dumps(str(MODULE)) + ")\n"
                      "local function env(t) return function(k) return t[k] end end\n" + body)
    done = subprocess.run([QUARTO, "pandoc", "lua", str(script)], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


@pytest.mark.parametrize("system, variables, expected", [
    ("linux", {}, "python3|nil"),
    ("darwin", {}, "python3|nil"),
    ("mingw32", {}, "python|nil"),
    ("linux", {"CTM_STACK_PYTHON": "/opt/py/bin/python"}, "/opt/py/bin/python|CTM_STACK_PYTHON"),
    ("mingw32", {"CTM_STACK_PYTHON": "C:\\Py\\python.exe"}, "C:\\Py\\python.exe|CTM_STACK_PYTHON"),
    ("linux", {"STACK_SYMPY_PYTHON": "/old/python"}, "/old/python|STACK_SYMPY_PYTHON"),
    ("mingw32", {"STACK_SYMPY_PYTHON": "/old/python"}, "/old/python|STACK_SYMPY_PYTHON"),
    ("linux", {"CTM_STACK_PYTHON": "/a", "STACK_SYMPY_PYTHON": "/b"}, "/a|CTM_STACK_PYTHON"),
    ("linux", {"CTM_STACK_PYTHON": "", "STACK_SYMPY_PYTHON": ""}, "python3|nil"),
    ("mingw32", {"CTM_STACK_PYTHON": ""}, "python|nil"),
])
def test_the_interpreter_choice(tmp_path, system, variables, expected):
    table = "{" + ", ".join("{} = {}".format(k, json.dumps(v)) for k, v in variables.items()) + "}"
    out = lua(tmp_path, "local p, s = m.choose(env(" + table + "), " + json.dumps(system) + ")\nprint(p .. '|' .. tostring(s))")
    assert out == expected


def test_the_default_is_what_math_exercise_uses():
    # math-exercise's rule: python on Windows, python3 elsewhere, after its own variable. The two must stay the same.
    text = (ROOT / "_extensions/ctm-stack/python-command.lua").read_text()
    assert "osName == 'mingw32' and 'python' or 'python3'" in text


def test_the_check_command_and_the_advice_name_the_interpreter_and_the_packages(tmp_path):
    out = lua(tmp_path, "print(m.checkCommand('python'))\nprint(m.advice('py', 'CTM_STACK_PYTHON'))\nprint(m.advice('python3', nil))")
    first, rest = out.split("\n", 1)
    assert first == 'python -c "import sympy, yaml; print(sympy.__version__)"'
    assert 'py -c "import sympy, yaml; print(sympy.__version__)"' in rest
    assert "(set by CTM_STACK_PYTHON)" in rest and "It should print 1.13.3" in rest
    assert "python3 -m pip install pyyaml sympy==1.13.3" in rest and "set CTM_STACK_PYTHON to its full path" in rest
    assert rest.count("(set by") == 1


def test_a_missing_python_or_a_missing_package_is_a_setup_problem_and_a_question_error_is_not(tmp_path):
    out = lua(tmp_path, "\n".join([
        "print(tostring(m.looksLikeSetup('posix_spawnp: does not exist')))",
        "print(tostring(m.looksLikeSetup('createProcess: does not exist (The system cannot find the file specified.)')))",
        "print(tostring(m.looksLikeSetup({output = ''})))",
        "print(tostring(m.looksLikeSetup({output = \"ModuleNotFoundError: No module named 'yaml'\"})))",
        "print(tostring(m.looksLikeSetup({output = 'The label \"t\" is used by more than one question'})))",
        "print(tostring(m.looksLikeSetup('ctm-checkers: the engine reported an unexpected state')))"]))
    assert out.split("\n") == ["true", "true", "true", "true", "false", "false"]


def test_a_python_that_ran_and_stopped_is_read_from_the_text_of_the_error(tmp_path):
    # ctm-stack.lua runs Python inside pandoc.system.with_environment, where a program that stops with an error code is an error whose text is
    # "Error running <program> (error code <n>): <what it printed>", not a table. Only a missing package (or nothing printed) is about Python
    # itself; "not found" in what a question's error says is not.
    out = lua(tmp_path, "\n".join([
        "print(tostring(m.looksLikeSetup(\"Error running python3 (error code 1): ctm-stack variants: No module named 'sympy'\\n\")))",
        "print(tostring(m.looksLikeSetup('Error running C:\\\\Program Files (x86)\\\\Python\\\\python.exe (error code 1): ModuleNotFoundError: yaml')))",
        "print(tostring(m.looksLikeSetup('Error running python (error code 1): <no output>')))",
        "print(tostring(m.looksLikeSetup('Error running python3 (error code 1): ctm-stack variants: the question \"Q\" was not found in q.xml')))",
        "print(tostring(m.looksLikeSetup('Error running python3 (error code 2): The label \"t\" is used by more than one question')))"]))
    assert out.split("\n") == ["true", "true", "true", "false", "false"]


def test_the_error_of_a_run_inside_a_changed_environment_is_text(tmp_path):
    # What the test above relies on: Pandoc turns the error of pandoc.pipe into text inside pandoc.system.with_environment.
    out = lua(tmp_path, "local ok, e = pcall(pandoc.system.with_environment, pandoc.system.environment(), function()\n"
                        "  return pandoc.pipe(" + json.dumps(sys.executable) + ", {'-c', 'import sys; sys.exit(3)'}, '') end)\n"
                        "print(type(e) ~= 'table', tostring(m.looksLikeSetup(e)))\nprint(tostring(e))")
    first, text = out.split("\n", 1)
    assert first == "true\ttrue", out
    assert text.startswith("Error running ") and "(error code 3): <no output>" in text, out


def test_a_path_with_a_space_is_quoted_so_that_the_command_can_be_pasted(tmp_path):
    path = "C:\\Program Files\\Python312\\python.exe"
    quoted = json.dumps(path)
    out = lua(tmp_path, "print(m.checkCommand(" + quoted + "))\nprint(m.advice(" + quoted + ", 'CTM_STACK_PYTHON'))")
    assert out.split("\n")[0] == '"' + path + '" -c "import sympy, yaml; print(sympy.__version__)"'
    assert '`"' + path + '" -m pip install pyyaml sympy==1.13.3`' in out


def test_a_page_built_with_a_python_that_does_not_exist_says_how_to_check_it(tmp_path):
    project = tmp_path / "course"
    shutil.copytree(ROOT / "_extensions/ctm-stack", project / "_extensions/ctm-stack")
    ctm_parts.install(project)
    (project / "_quarto.yml").write_text("project:\n  type: default\nfilters:\n  - ctm-stack\nstack:\n  cas: sympy\n")
    (project / "test.qmd").write_text("# T\n\n```{.stack-question}\n#| file: question.xml\n#| question: Q\n#| label: lonely\n```\n")
    env = dict(ctm_parts.render_env(), CTM_STACK_PYTHON=str(tmp_path / "no-such-python"))
    done = subprocess.run([QUARTO, "render", "test.qmd"], cwd=project, env=env, capture_output=True, text=True, timeout=300)
    log = done.stdout + done.stderr
    assert done.returncode != 0
    assert 'no-such-python -c "import sympy, yaml; print(sympy.__version__)"' in log, log
    assert "(set by CTM_STACK_PYTHON)" in log and "It should print 1.13.3" in log
