"""The repository's text says what the code does for a teacher or a student, not which review a change came from.

Tracked text names no review and no finding number: not the word for the review, alone or in the name of a test, and no label
such as a finding number in parentheses, a letter F, N or P with two digits, or F or S, a hyphen and two or three digits.
Folders that keep dated records as they were written are not read: reports/, docs/audits/ (the published comparison of the
compiler with STACK's own) and tests/compare-rendered/ (the expected differences between two renders of earlier commits). A
quoted name in code is not text: the compiler's cross-check gives its response trees a name that the compiled programs carry.
"""
from pathlib import Path
import re
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
HISTORY = ("reports/", "docs/audits/", "tests/compare-rendered/")
# Built from parts, so that this file does not match itself.
WORD = "aud" + "it"
PATTERNS = (
    re.compile(r"\b" + WORD + r"\b", re.IGNORECASE),
    re.compile(r"\btest_\w*" + WORD, re.IGNORECASE),
    re.compile(r"\(" + "[FNP]" + r"\d{2}\)"),
    re.compile(r"\b" + "[FNP]" + r"\d{2}\b"),
    re.compile(r"\b" + "[FS]-" + r"\d{2,3}\b"),
)
# 'name', "name" and 'name/...' in code: the name of a response tree of the cross-check.
CODE_NAME = re.compile(r"""(['"])""" + WORD + r"""(?=\1|/)""")


def labels(line):
    line = CODE_NAME.sub("", line)
    return [match.group(0) for pattern in PATTERNS for match in pattern.finditer(line)]


def tracked():
    listed = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True)
    if listed.returncode != 0:
        pytest.skip("needs a git checkout")
    return [name for name in listed.stdout.decode("utf-8").split("\0") if name]


def test_tracked_text_names_no_review_and_no_finding_number():
    found = []
    for name in tracked():
        path = ROOT / name
        if name.startswith(HISTORY) or not path.is_file():
            continue
        data = path.read_bytes()
        if b"\0" in data:
            continue  # binary, a compressed fixture
        for number, line in enumerate(data.decode("utf-8", errors="replace").splitlines(), 1):
            if labels(line):
                found.append(f"{name}:{number}: {line.strip()[:140]}")
    assert not found, "say what the code does instead:\n" + "\n".join(found)


def test_the_check_finds_each_kind_of_label_and_leaves_names_in_code():
    word, title = WORD, WORD.capitalize()
    for text in (title + " 2026-12-12, part 2: the language of the blocks", "the " + word + "'s cases", "(" + "F" + "14) The blocks",
                 "findings " + "F" + "03 and " + "F" + "04", "P" + "22: a build without AI feedback", "(" + "S-" + "15)", "F-" + "68",
                 "def test_the_cases_that_the_" + word + "_found(tmp_path):", "def test_" + word + "_inventory():"):
        assert labels(text), text
    for text in ("ResponseTree('" + word + "', nodes)", "'context' => '" + word + "/'.$id", "the notes under `docs/" + word + "s/`",
                 "local(ATAlgEquiv,ctm_prt_" + word + ")", "a hash f14a9c", "Ctrl+F1", "stack-s01.yml", "runtime-v4"):
        assert not labels(text), text
