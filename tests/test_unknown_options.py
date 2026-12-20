"""A misspelt `#|` option of a card, or a misspelt key under `stack:`, is reported, and a strict build stops on it.

`#| feedbak: false` was ignored without a word: the card was built with its Feedback button. The names that count are the
`where: cell` and `where: settings` entries of `_extensions/ctm-stack/options.yml`, read by `option-names.lua`. ctm-stack warns
about a card's options itself; ctm-libs warns about the keys of the `stack:` section once ctm-stack names its own
(`ctm.settings.declare`). A strict build (`ctm-assessment: strict: true`, with ctm-libs' last filter) stops on every warning.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest
import yaml

import ctm_parts
from test_render import ROOT, _approve_first, _card, _course, _fixture_render

STRICT_FILTERS = ("ctm-stack", "_extensions/ctm-libs/ctm-libs-end.lua")
STRICT = "---\nctm-assessment:\n  strict: true\n---\n"
STOPPED = "strict: true stops the render"


def log(result) -> str:
    return result.stdout + result.stderr


OPTIONS = ROOT / "_extensions/ctm-stack/options.yml"


def option_names(tmp_path: Path, body: str) -> str:
    """Runs `body` with `m`, option-names.lua, and `text`, options.yml, in Quarto's own Lua; returns what it prints."""
    script = tmp_path / "option-names-check.lua"
    script.write_text("local m = dofile(" + json.dumps(str(ROOT / "_extensions/ctm-stack/option-names.lua")) + ")\n"
                      "local f = assert(io.open(" + json.dumps(str(OPTIONS)) + ")); local text = f:read('*a'); f:close()\n" + body)
    done = subprocess.run([os.environ.get("QUARTO", "quarto"), "pandoc", "lua", str(script)], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


def test_option_names_reads_the_cell_and_settings_keys_of_options_yml(tmp_path):
    listed = yaml.safe_load(OPTIONS.read_text())["options"]
    cell = sorted({option["key"] for option in listed if option["where"] == "cell"})
    settings = sorted({option["key"] for option in listed if option["where"] == "settings" and option.get("section", "stack") == "stack"})
    out = option_names(tmp_path, "local keys = {}; for key in pairs(m.cellKeys(text)) do keys[#keys + 1] = key end; table.sort(keys)\n"
                                 "print(table.concat(keys, ',')); print(table.concat(m.settingsKeys(text, 'stack'), ','))")
    assert out.split("\n") == [",".join(cell), ",".join(settings)]
    # The same file with Windows line ends (a course copied from Windows and built elsewhere, where Lua keeps the `\r`) reads the same.
    out = option_names(tmp_path, "text = text:gsub('\\r?\\n', '\\r\\n'); assert(text:find('\\r\\n', 1, true))\n"
                                 "local keys = {}; for key in pairs(m.cellKeys(text)) do keys[#keys + 1] = key end; table.sort(keys)\n"
                                 "print(table.concat(keys, ',')); print(table.concat(m.settingsKeys(text, 'stack'), ','))")
    assert out.split("\n") == [",".join(cell), ",".join(settings)]


def test_option_names_suggests_a_near_option_and_names_the_unknown_ones_in_order(tmp_path):
    out = option_names(tmp_path, "for _, o in ipairs(m.unknown({label = 'x', feedbak = 'false', colour = 'red', varaints = '3', fil = 'q.xml'}, text)) do\n"
                                 "  print(o.name .. '=' .. tostring(o.suggestion)) end")
    assert out.split("\n") == ["colour=nil", "feedbak=feedback", "fil=file", "varaints=variants"]
    # An unreadable list names nothing rather than every option.
    assert option_names(tmp_path, "print(#m.unknown({feedbak = 'false'}, ''))") == "0"


@pytest.fixture(scope="module")
def approved(tmp_path_factory) -> Path:
    """A course with one SymPy card whose one variant a person approved, so that a strict build of it has nothing else to warn about."""
    project = _course(tmp_path_factory.mktemp("approved-course"), "sympy")
    _approve_first(project)
    return project


def strict_build(approved: Path, folder: Path, options: str = "", stack: str = "", before=None) -> subprocess.CompletedProcess:
    """A strict build (ctm-assessment: strict: true, with ctm-libs' last filter) of a copy of the approved course,
    with more `#|` options on its card and more keys under `stack:`; `before(folder)` may change the copy first."""
    shutil.copytree(approved, folder)
    if before:
        before(folder)
    (folder / "_quarto.yml").write_text("project:\n  type: default\nfilters:\n" + "".join("  - %s\n" % name for name in STRICT_FILTERS)
                                        + "ctm-assessment:\n  strict: true\nstack:\n  cas: sympy\n" + stack)
    (folder / "test.qmd").write_text(_card(extra="#| variants: 1\n" + options))
    env = {key: value for key, value in ctm_parts.render_env().items() if key != "CTM_VARIANTS"}
    return subprocess.run([os.environ.get("QUARTO", "quarto"), "render", "test.qmd"], cwd=folder, env=env,
                          capture_output=True, text=True, timeout=300)


def test_a_strict_build_of_the_approved_course_passes(approved, tmp_path):
    """The control: without a misspelt option, the strict build of this course passes."""
    result = strict_build(approved, tmp_path / "plain")
    assert result.returncode == 0, log(result)
    assert STOPPED not in log(result), log(result)
    assert (tmp_path / "plain/test.html").read_text().count("ctm-stack-data") == 1


def test_a_misspelt_option_warns_and_names_the_option_it_looks_like():
    result, output = _fixture_render("# Question\n\n" + _card("#| feedbak: false\n"))
    assert result.returncode == 0, log(result)
    assert ("ctm-stack: fixture-stack: `#| feedbak` is not an option of ctm-stack (did you mean `feedback`?) and is ignored."
            in log(result)), log(result)
    # Outside a strict build the card is still built, without the option.
    assert output.count("ctm-stack-data") == 1


def test_an_option_unlike_every_listed_one_is_named_without_a_suggestion():
    result, _ = _fixture_render("# Question\n\n" + _card("#| colour: red\n"))
    assert result.returncode == 0, log(result)
    assert "`#| colour` is not an option of ctm-stack and is ignored." in log(result), log(result)


def test_a_strict_build_stops_on_a_misspelt_option(approved, tmp_path):
    result = strict_build(approved, tmp_path / "misspelt", "#| feedbak: false\n")
    assert result.returncode != 0, log(result)
    assert "`#| feedbak` is not an option of ctm-stack (did you mean `feedback`?)" in log(result), log(result)
    assert STOPPED in log(result), log(result)


def test_a_strict_build_of_a_card_with_listed_options_passes(approved, tmp_path):
    result = strict_build(approved, tmp_path / "listed", "#| feedback: false\n#| source-panels: true\n")
    assert result.returncode == 0, log(result)
    assert "is not an option of ctm-stack" not in log(result) and STOPPED not in log(result), log(result)


def test_a_misspelt_key_under_stack_warns_and_stops_a_strict_build(approved, tmp_path):
    result, _ = _fixture_render("---\nstack:\n  sorce-panels: true\n---\n# Question\n\n" + _card())
    assert result.returncode == 0, log(result)
    assert "stack: unknown option sorce-panels" in log(result), log(result)
    # The message lists the keys that are known: the shared ones and those of options.yml.
    known = log(result).split("stack: unknown option sorce-panels", 1)[1].split("\n", 1)[0]
    assert "Known options: stop-after, lang, save" in known and "source-panels" in known, known
    result = strict_build(approved, tmp_path / "setting", stack="  sorce-panels: true\n")
    assert result.returncode != 0, log(result)
    assert "stack: unknown option sorce-panels" in log(result) and STOPPED in log(result), log(result)


def test_an_options_yml_with_windows_line_ends_gives_the_same_strict_build(approved, tmp_path):
    """A course copied from Windows may have options.yml with `\\r\\n` line ends. Its settings and options are known all the same:
    the strict build passes with keys under `stack:`, and still stops on a misspelt option."""
    def crlf(folder: Path) -> None:
        options = folder / "_extensions/ctm-stack/options.yml"
        options.write_bytes(options.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    stack = "  source-panels: false\n  feedback: auto\n"
    result = strict_build(approved, tmp_path / "windows", "#| source-panels: true\n", stack=stack, before=crlf)
    assert result.returncode == 0, log(result)
    assert "unknown option" not in log(result) and STOPPED not in log(result), log(result)
    result = strict_build(approved, tmp_path / "windows-misspelt", "#| feedbak: false\n", stack=stack, before=crlf)
    assert result.returncode != 0 and "`#| feedbak` is not an option of ctm-stack (did you mean `feedback`?)" in log(result), log(result)


def test_an_options_yml_that_names_no_option_warns_about_nothing(approved, tmp_path):
    """If options.yml lists nothing (a damaged installation), the build says nothing rather than calling every key unknown."""
    def empty(folder: Path) -> None:
        (folder / "_extensions/ctm-stack/options.yml").write_text("options: []\n", encoding="utf-8")
    result = strict_build(approved, tmp_path / "empty", "#| source-panels: true\n", stack="  source-panels: false\n", before=empty)
    assert result.returncode == 0, log(result)
    assert "unknown option" not in log(result) and "is not an option" not in log(result) and STOPPED not in log(result), log(result)


def test_every_setting_that_options_yml_lists_passes_a_strict_build(approved, tmp_path):
    """Each `where: settings` key of options.yml, written as its example shows, and the shared keys, are known."""
    listed = [option for option in yaml.safe_load((ROOT / "_extensions/ctm-stack/options.yml").read_text())["options"]
              if option["where"] == "settings"]
    assert {option["key"] for option in listed} >= {"cas", "validation", "feedback", "source-panels", "runtime-url"}
    settings = "".join("  " + option["example"] + "\n" for option in listed if option["key"] != "cas")
    result = strict_build(approved, tmp_path / "settings", stack="  lang: en\n  stop-after: 3\n  save: answers\n" + settings)
    assert result.returncode == 0, log(result)
    assert "unknown option" not in log(result) and STOPPED not in log(result), log(result)
