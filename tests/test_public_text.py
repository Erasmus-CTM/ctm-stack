"""The repository's text says what the code does for a teacher or a student, not which review a change came from.

Tracked text names no review and no finding number: not the word for the review (also with -s, -ed or -ing), alone or in the
name of a test, and no label of a finding (a letter F, N or P with two digits, or F or S, a hyphen and two or three digits) in
parentheses, after the word "finding", or at the head of a line. Such a label elsewhere is ordinary text, as the name of a
function key or of a percentile of timings.

Not read: the folders that keep dated records as they were written (reports/, the published comparison of the compiler with
STACK's own under docs/, and tests/compare-rendered/, the expected differences between two renders of earlier commits), and the
files that are vendored or generated from upstream sources (a minified library, the parsers and data generated from STACK). The
path of that folder under docs/, where the site's configuration and pages need it, and a quoted name in code, are not text: the
compiler's cross-check gives its response trees a name that the compiled programs carry. The changelog and the README do not
need the path, so there it counts as text.
"""
from pathlib import Path
import re
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
# Built from parts, so that this file does not match itself.
WORD = "aud" + "it"
HISTORY = ("reports/", "docs/" + WORD + "s/", "tests/compare-rendered/")
GENERATED = tuple("_extensions/ctm-stack/native/" + name for name in (
    "castext-parser.cjs", "maxima-parser.cjs", "compiler-data.json", "equiv-language.json", "maxima-globals.json"))
LABEL = r"(?:[FNP]\d{2}|[FS]-\d{2,3})"
PATTERNS = (
    re.compile(r"\b" + WORD + r"(?:s|ed|ing)?\b", re.IGNORECASE),
    re.compile(r"\btest_\w*" + WORD, re.IGNORECASE),
    re.compile(r"\(\s*" + LABEL + r"\b"),
    re.compile(r"\bfindings?\s+" + LABEL + r"\b", re.IGNORECASE),
    re.compile(r"^[\s#/*>|'\"-]*" + LABEL + r":"),
)
# 'name', "name" and 'name/...' in code: the name of a response tree of the cross-check.
CODE_NAME = re.compile(r"""(['"])""" + WORD + r"""(?=\1|/)""")
# The folder under docs/ that keeps the published comparison, and a link to it from a page in docs/.
FOLDER = re.compile(r"(?:\bdocs/|\]\()" + WORD + r"s/")
# The files that say what changed in words, where the path of that folder counts as text.
PROSE = ("CHANGELOG.md", "README.md")


def labels(line, name=""):
    line = CODE_NAME.sub("", line)
    if name not in PROSE:
        line = FOLDER.sub("", line)
    return [match.group(0) for pattern in PATTERNS for match in pattern.finditer(line)]


def read(name):
    return not (name.startswith(HISTORY) or name in GENERATED or name.endswith(".min.js") or "/vendor/" in "/" + name)


def tracked():
    listed = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True)
    if listed.returncode != 0:
        pytest.skip("needs a git checkout")
    return [name for name in listed.stdout.decode("utf-8").split("\0") if name]


def test_tracked_text_names_no_review_and_no_finding_number():
    found = []
    for name in tracked():
        path = ROOT / name
        if not read(name) or not path.is_file():
            continue
        data = path.read_bytes()
        if b"\0" in data:
            continue  # binary, a compressed fixture
        for number, line in enumerate(data.decode("utf-8", errors="replace").splitlines(), 1):
            if labels(line, name):
                found.append(f"{name}:{number}: {line.strip()[:140]}")
    assert not found, "say what the code does instead:\n" + "\n".join(found)


def test_the_check_finds_each_kind_of_label_and_leaves_names_in_code():
    word, title = WORD, WORD.capitalize()
    for text in (title + " 2026-12-12, part 2: the language of the blocks", "the " + word + "'s cases", "Use the " + word + "ed STACK pin",
                 title + "s of the compiler", "while " + word + "ing the parser", "(" + "F" + "14) The blocks", "(" + "P" + "01, " + "P" + "02)",
                 "findings " + "F" + "03 and " + "F" + "04", "the finding " + "F-" + "68", "P" + "22: a build without AI feedback",
                 "# " + "N" + "09: the seed", "- " + "F" + "14: the blocks", "(" + "S-" + "15)",
                 "def test_the_cases_that_the_" + word + "_found(tmp_path):", "def test_" + word + "_inventory():"):
        assert labels(text), text
    for text in ("ResponseTree('" + word + "', nodes)", "'context' => '" + word + "/'.$id", "the notes under `docs/" + word + "s/`",
                 "      - 'docs/" + word + "s/**'", "The [cross-check](" + word + "s/upstream-compiler-2026-10-27.md) provides two",
                 "local(ATAlgEquiv,ctm_prt_" + word + ")", "a hash f14a9c", "Ctrl+F1", "stack-s01.yml", "runtime-v4",
                 "Press " + "F" + "12 to open the developer tools", "a " + "P" + "95 of 2 s", "the key " + "F-" + "12",
                 "Ctrl+" + "F" + "12: the developer tools"):
        assert not labels(text), text
    # The changelog and the README name no such folder.
    for name in PROSE:
        assert labels("The notes under `docs/" + word + "s/` moved", name) and labels("[the cross-check](docs/" + word + "s/x.md)", name)


def test_vendored_and_generated_files_are_not_read():
    for name in GENERATED + ("_extensions/ctm-stack/stack-board/jsxgraphcore.min.js", "native/vendor/lib.js", "reports/native/x.md",
                             "docs/" + WORD + "s/upstream-compiler-2026-10-27.md"):
        assert not read(name), name
    for name in ("CHANGELOG.md", "tests/test_notice.py", "_extensions/ctm-stack/native/question-engine.js", "docs/authoring.qmd"):
        assert read(name), name
