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
        assert not re.search(r"STACK[^.]{0,40}GPL-3\.0-or-later", text), name
    assert "units-maximalocal.mac" in squashed("NOTICE")
