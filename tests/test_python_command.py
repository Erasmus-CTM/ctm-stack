"""Which Python the build runs for STACK cards, and what it says when that Python is not usable.

The choice is a small Lua module (`python-command.lua`), run here with Quarto's own Lua, for every operating system by passing the
name that Pandoc reports (`mingw32` on Windows). The tests at the end build a page for real on the system that runs them: CI runs this
file on Linux (site.yml) and on Windows (windows.yml), where the build runs `python` and a Python may be in a folder whose name has a space.
"""
from __future__ import annotations

import ast
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

import ctm_parts
from rendered_html import Document

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "_extensions/ctm-stack/python-command.lua"
# The full path of Quarto, found once with the PATH that the tests start with (on Windows it may be quarto.cmd, which a program name
# without its extension does not start); every call below uses it, also when a test puts another folder first on the PATH.
QUARTO = shutil.which(os.environ.get("QUARTO", "quarto")) or os.environ.get("QUARTO", "quarto")


def lua(tmp_path: Path, body: str) -> str:
    script = tmp_path / "check.lua"
    script.write_text("local m = dofile(" + json.dumps(str(MODULE)) + ")\n"
                      "local function env(t) return function(k) return t[k] end end\n" + body)
    done = subprocess.run([QUARTO, "pandoc", "lua", str(script)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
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
        "print(tostring(m.looksLikeSetup('Error running python3 (error code 2): The label \"t\" is used by more than one question')))",
        # ctm_checkers comes with CTM Assessment, not from pip; a negative code is a program that the system stopped (here with nothing printed).
        "print(tostring(m.looksLikeSetup(\"Error running python3 (error code 1): ctm-stack variants: No module named 'ctm_checkers'\")))",
        "print(tostring(m.looksLikeSetup('Error running python3 (error code -9): <no output>')))",
        "print(tostring(m.looksLikeSetup({error_code = -9, output = ''})))",
        "print(tostring(m.looksLikeSetup(\"Error running python3 (error code 1): ModuleNotFoundError: No module named 'sympy.core'\")))"]))
    assert out.split("\n") == ["true", "true", "true", "false", "false", "false", "false", "false", "true"]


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


# The build for real, on the system that runs the test: CI runs this file on Linux (site.yml) and on Windows (windows.yml), where the build
# must run `python`. A SymPy card needs neither Node nor the Maxima runtime.
DEFAULT = "python" if sys.platform == "win32" else "python3"
QUESTION = ROOT / "questions/polynomial-expansion.xml"


def sympy_course(tmp_path: Path) -> Path:
    project = tmp_path / "course"
    shutil.copytree(ROOT / "_extensions/ctm-stack", project / "_extensions/ctm-stack")
    ctm_parts.install(project)
    (project / "_quarto.yml").write_text("project:\n  type: default\nfilters:\n  - ctm-stack\nstack:\n  cas: sympy\n", encoding="utf-8")
    shutil.copyfile(QUESTION, project / "question.xml")
    (project / "test.qmd").write_text("# T\n\n```{.stack-question}\n#| file: question.xml\n#| question: Expand a product (form-sensitive)\n"
                                      "#| label: chosen-python\n#| variants: 1\n```\n", encoding="utf-8")
    return project


def build(project: Path, **variables: str) -> subprocess.CompletedProcess:
    # Neither variable is set unless the test sets it, so that the build chooses as it does for a teacher who set nothing.
    env = {key: value for key, value in ctm_parts.render_env().items() if key not in ("CTM_STACK_PYTHON", "STACK_SYMPY_PYTHON")}
    env.update(variables)
    return subprocess.run([QUARTO, "render", "test.qmd"], cwd=project, env=env,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)


def virtual_environment(folder: Path, packages_of_this_python: bool = False) -> Path:
    """A Python without pip in `folder`; with SymPy and PyYAML only if asked (those of the Python that runs the test). Returns the program.

    On Windows its folder of programs has python.exe and no python3.exe.
    """
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(folder)], check=True, capture_output=True, timeout=300)
    python = folder / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if packages_of_this_python:
        import sympy, yaml  # noqa: E401  (the test's own Python has them: requirements.txt)
        site = subprocess.run([str(python), "-c", "import sysconfig; print(sysconfig.get_path('purelib'))"],
                              check=True, capture_output=True, text=True, timeout=60).stdout.strip()
        Path(site).mkdir(parents=True, exist_ok=True)
        # A .pth file is read also with -I (the build runs Python isolated), unlike PYTHONPATH.
        (Path(site) / "ctm-test-packages.pth").write_text(
            "".join(str(Path(module.__file__).resolve().parents[1]) + "\n" for module in (sympy, yaml)), encoding="utf-8")
    return python


def with_first_on_path(python: Path) -> str:
    return str(python.parent) + os.pathsep + os.environ.get("PATH", "")


def assert_the_card_was_built(project: Path, log: str) -> None:
    doc = Document((project / "test.html").read_text(encoding="utf-8"))
    cards = doc.find(css_class="ctm-stack")
    assert len(cards) == 1 and not doc.find(css_class="stack-diagnostic"), log
    payload = json.loads(next(cards[0].find("script", "ctm-stack-data")).text)
    assert payload["backend"]["question"]["name"] == "Expand a product (form-sensitive)"


def test_with_nothing_set_the_build_runs_python_on_windows_and_python3_elsewhere(tmp_path):
    # The first `python` and `python3` on the PATH are those of a Python without SymPy, so the build stops, and its advice names the program
    # that it ran. (On Windows a build that ran `python3` would find another Python, or none: either way this advice would not be printed.)
    bare = virtual_environment(tmp_path / "bare")
    done = build(sympy_course(tmp_path), PATH=with_first_on_path(bare))
    log = done.stdout + done.stderr
    assert done.returncode != 0, log
    assert "No module named" in log, log
    assert "The build used `" + DEFAULT + "`. To check it" in log, log
    assert DEFAULT + ' -c "import sympy, yaml; print(sympy.__version__)"' in log
    assert "(set by" not in log


def test_with_nothing_set_the_build_prepares_the_card_with_the_python_on_the_path(tmp_path):
    found = shutil.which(DEFAULT)
    if not found or subprocess.run([found, "-c", "import sympy, yaml"], capture_output=True, timeout=120).returncode != 0:
        # windows.yml installs them for the runner's `python`, and says so: there this test must run.
        assert os.environ.get("CTM_STACK_REQUIRE_DEFAULT_PYTHON") != "1", "`" + DEFAULT + "` on the PATH has no SymPy and PyYAML"
        pytest.skip("`" + DEFAULT + "` on the PATH has no SymPy and PyYAML")
    project = sympy_course(tmp_path)
    done = build(project)
    log = done.stdout + done.stderr
    assert done.returncode == 0, log
    assert_the_card_was_built(project, log)


def test_ctm_stack_python_in_a_folder_whose_name_has_a_space_prepares_the_card(tmp_path):
    # The Python on the PATH has no SymPy, so only the Python that CTM_STACK_PYTHON names can build the card. It also runs the worker of the
    # build (question-variants.py starts itself again with the same program).
    python = virtual_environment(tmp_path / "Python with spaces" / "env", packages_of_this_python=True)
    bare = virtual_environment(tmp_path / "bare")
    project = sympy_course(tmp_path)
    done = build(project, CTM_STACK_PYTHON=str(python), PATH=with_first_on_path(bare))
    log = done.stdout + done.stderr
    assert done.returncode == 0, log
    assert_the_card_was_built(project, log)


def test_a_windows_runner_builds_with_this_file_and_nothing_set():
    import yaml
    workflow = yaml.safe_load((ROOT / ".github/workflows/windows.yml").read_text(encoding="utf-8"))
    job = workflow["jobs"]["windows"]
    assert job["runs-on"].startswith("windows-")
    steps = job["steps"]
    assert any(step.get("with", {}).get("python-version") == "3.12" for step in steps)
    assert any(str(step.get("with", {}).get("version")) == "1.8.27" for step in steps if "quarto-actions/setup" in step.get("uses", ""))
    runs = [step for step in steps if "tests/test_python_command.py" in step.get("run", "")]
    assert len(runs) == 1 and runs[0]["env"]["CTM_STACK_REQUIRE_DEFAULT_PYTHON"] == "1"
    text = (ROOT / ".github/workflows/windows.yml").read_text(encoding="utf-8")
    assert "CTM_STACK_PYTHON:" not in text and "STACK_SYMPY_PYTHON" not in text


def local_imports(*names: str) -> set[str]:
    """The modules of tests/ that pytest imports to collect these files (conftest.py included), and what they import in turn."""
    tests, found, todo = ROOT / "tests", set(), list(names)
    while todo:
        name = todo.pop()
        if name in found:
            continue
        found.add(name)
        for node in ast.walk(ast.parse((tests / (name + ".py")).read_text(encoding="utf-8"))):
            imported = ([alias.name for alias in node.names] if isinstance(node, ast.Import)
                        else [node.module] if isinstance(node, ast.ImportFrom) and node.module and not node.level else [])
            todo += [module.split(".")[0] for module in imported if (tests / (module.split(".")[0] + ".py")).is_file()]
    return found


def test_a_change_to_any_module_that_the_windows_run_imports_starts_it():
    # A change that breaks the collection of this file on Windows must run windows.yml on the pull request.
    import yaml
    workflow = yaml.safe_load((ROOT / ".github/workflows/windows.yml").read_text(encoding="utf-8"))
    triggers = workflow.get(True, workflow.get("on"))  # YAML 1.1 reads the key `on` as true
    paths = set(triggers["pull_request"]["paths"])
    modules = local_imports("test_python_command", "conftest")
    assert {"test_python_command", "conftest", "test_render", "ctm_parts", "rendered_html"} <= modules
    assert {"tests/" + module + ".py" for module in modules} <= paths, sorted({"tests/" + m + ".py" for m in modules} - paths)
