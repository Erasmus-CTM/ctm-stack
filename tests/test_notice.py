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
               "maxima-parser.cjs", "castext-parser.cjs", "units-maximalocal.mac", "equiv-engine.js")
    sources = [path for path in sorted(NATIVE.iterdir()) if path.suffix in (".mjs", ".js", ".cjs", ".py", ".lua", ".mac")]
    assert {"equiv-engine.js", "runtime-resources.py", "units-maximalocal.mac", "equiv-assets.lua"} <= {path.name for path in sources}
    for path in sources:
        head = path.read_text(encoding="utf-8")[:900]
        spdx = re.findall(r"SPDX-License-Identifier: ([^\n*]+)", head)
        assert [item.strip() for item in spdx] == ["AGPL-3.0-or-later"], (path.name, spdx)
        assert "section 13" not in head, path.name
        if path.name in derived:
            words = " ".join(re.sub(r"^(//|#|/\*|\*/)", "", line.strip()).strip() for line in head.splitlines())
            assert pin in words and "University of Edinburgh" in words and "See NOTICE" in words, path.name
    data = json.loads((NATIVE / "compiler-data.json").read_text(encoding="utf-8"))
    assert data["licence"].startswith("AGPL-3.0-or-later"), data["licence"]
    notice = squashed("NOTICE")
    assert "AGPL-3.0-or-later AND GPL-3.0-or-later" not in notice and "section 13" not in notice


def test_the_notice_names_the_runtime_that_the_release_record_pins():
    """Every line of the native NOTICE and README that names the runtime says runtime-v4 (release.json) and its Maxima and ECL."""
    tag = json.loads((NATIVE / "release.json").read_text())["tag"]
    assert tag == "runtime-v4"
    notice, readme = squashed("NOTICE"), squashed("README.md")
    for text in (notice, readme):
        assert "runtime-v4" in text and "5.50.0_88_g81ab11aba" in text and "26.5.5" in text and "issue 860" in text
        assert not re.search(r"runtime-v3|\bv3 pin|5\.49|26\.3\.27", text)
    assert "81ab11abad30e2888be76083c4c533f71a7d0752" in notice and "b32625bd4044b14eb73ddd32b01dd05359163f25" in notice
    assert "https://github.com/maths" in notice and "https:#" not in notice


def test_no_url_in_a_native_header_is_misspelled():
    for path in NATIVE.iterdir():
        if path.suffix in (".mjs", ".js", ".cjs", ".py", ".lua", ".mac"):
            assert "https:#" not in path.read_text(encoding="utf-8"), path.name


def test_the_extension_folder_ships_the_agpl_licence_of_the_repository():
    folder = (NATIVE.parents[0] / "LICENSE").read_text(encoding="utf-8")
    assert "GNU AFFERO GENERAL PUBLIC LICENSE" in folder and "Version 3, 19 November 2007" in folder
    assert folder == (NATIVE.parents[2] / "LICENSE").read_text(encoding="utf-8")
    assert "_extensions/ctm-stack/LICENSE" in squashed("NOTICE")


def test_the_notice_names_the_equiv_engine_and_the_language_data_that_carry_stack_text():
    notice = squashed("NOTICE")
    assert "equiv-engine.js" in notice and "equivfirstline" in notice and "equivmixedreasoning" in notice
    assert "equiv-language.json" in notice
    assert "the line before it)" not in (NATIVE / "equiv-engine.js").read_text(encoding="utf-8")
