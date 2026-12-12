"""The native NOTICE states STACK's licence as STACK's own texts state it (no behaviour is tested)."""
import json
import re
from pathlib import Path

NATIVE = Path(__file__).resolve().parents[1] / "_extensions" / "ctm-stack" / "native"


def squashed(name):
    return " ".join((NATIVE / name).read_text(encoding="utf-8").split())


def test_notice_quotes_the_upstream_licence_statements_and_names_the_pin():
    notice = squashed("NOTICE")
    pin = json.loads((NATIVE / "stack-pin.json").read_text())["revision"]
    assert pin in notice
    # COPYING.txt and the Readme: version 3; the PHP headers: version 3 or any later version; the Maxima headers: version two.
    assert "Version 3, 29 June 2007" in notice
    assert "either version 3 of the License, or (at your option) any later version" in notice
    assert "GNU General Public License version two" in notice
    assert "Copyright (C) 2014 Chris Sangwin" in notice
    # The shipped COPYING-STACK.txt is that GPL text, and the quoted words are in STACK's headers.
    assert "Version 3, 29 June 2007" in (NATIVE / "COPYING-STACK.txt").read_text(encoding="utf-8")


def test_notice_does_not_call_stack_gpl_3_or_later_without_saying_what_the_upstream_says():
    for name in ("NOTICE", "README.md"):
        text = squashed(name)
        assert not re.search(r"STACK[^.]{0,40}(?<!A)GPL-3\.0-or-later", text), name
    assert "units-maximalocal.mac" in squashed("NOTICE")


def test_every_native_file_of_ours_is_marked_agpl_and_the_derived_ones_name_the_pin():
    # AC's decision: all of CTM is AGPL-3.0-or-later; STACK stays attributed (pin, copyright holders) and COPYING-STACK.txt
    # keeps STACK's own text. No file combines two licences any more.
    pin = json.loads((NATIVE / "stack-pin.json").read_text())["revision"][:12]
    derived = ("author-compiler.mjs", "teacher-code.mjs", "question-engine.js", "prt_compiler.py", "feedback.js",
               "maxima-parser.cjs", "castext-parser.cjs")
    for path in sorted(NATIVE.iterdir()):
        if path.suffix not in (".mjs", ".js", ".cjs", ".py"):
            continue
        head = path.read_text(encoding="utf-8")[:700]
        spdx = re.findall(r"SPDX-License-Identifier: (.+)", head)
        assert spdx == ["AGPL-3.0-or-later"], (path.name, spdx)
        assert "section 13" not in head, path.name
        if path.name in derived:
            words = " ".join(re.sub(r"^(//|#)", "", line).strip() for line in head.splitlines())
            assert pin in words and "University of Edinburgh" in words and "See NOTICE" in words, path.name
    data = json.loads((NATIVE / "compiler-data.json").read_text(encoding="utf-8"))
    assert data["licence"].startswith("AGPL-3.0-or-later"), data["licence"]
    notice = squashed("NOTICE")
    assert "AGPL-3.0-or-later AND GPL-3.0-or-later" not in notice and "section 13" not in notice
