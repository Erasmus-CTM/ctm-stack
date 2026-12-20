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


# The files that derive from STACK (NOTICE lists them): source files with an SPDX line, and the JSON data that holds STACK's own data.
DERIVED = ("author-compiler.mjs", "teacher-code.mjs", "question-engine.js", "prt_compiler.py", "feedback.js",
           "maxima-parser.cjs", "castext-parser.cjs", "units-maximalocal.mac", "equiv-engine.js")
DERIVED_DATA = ("compiler-data.json", "equiv-language.json")
BOTH = "AGPL-3.0-or-later AND GPL-3.0-or-later"
TOOLS = NATIVE.parents[2] / "tools" / "compiler"


def spdx_of(text):
    return [item.strip() for item in re.findall(r"SPDX-License-Identifier: ([^\n*]+)", text[:900])]


def test_the_files_derived_from_stack_carry_both_licences_and_the_files_of_ours_the_agpl():
    # The maintainer's decision of 20 December 2026: a file derived from STACK is AGPL-3.0-or-later AND GPL-3.0-or-later (the terms of both
    # licences apply) and names the pin and STACK's copyright holders; a file that is ours alone is AGPL-3.0-or-later.
    pin = json.loads((NATIVE / "stack-pin.json").read_text())["revision"][:12]
    sources = [path for path in sorted(NATIVE.iterdir()) if path.suffix in (".mjs", ".js", ".cjs", ".py", ".lua", ".mac")]
    assert {"equiv-engine.js", "runtime-resources.py", "units-maximalocal.mac", "equiv-assets.lua"} <= {path.name for path in sources}
    assert set(DERIVED) <= {path.name for path in sources}
    for path in sources:
        head = path.read_text(encoding="utf-8")[:900]
        assert spdx_of(head) == [BOTH if path.name in DERIVED else "AGPL-3.0-or-later"], (path.name, spdx_of(head))
        assert "section 13" not in head, path.name
        if path.name in DERIVED:
            words = " ".join(re.sub(r"^(//|#|/\*|\*/)", "", line.strip()).strip() for line in head.splitlines())
            assert pin in words and "University of Edinburgh" in words and "See NOTICE" in words, path.name
    for name in DERIVED_DATA:
        licence = json.loads((NATIVE / name).read_text(encoding="utf-8"))["licence"]
        assert licence.startswith(BOTH + ";") and "NOTICE" in licence, (name, licence)
    # The generated parsers take their SPDX line from the node classes, which follow STACK's MP_classes.php and CTP_classes.php,
    # and the generator writes the licence of compiler-data.json (its --check compares the committed files with STACK at the pin).
    nodes = (TOOLS / "ast.cjs").read_text(encoding="utf-8")
    assert spdx_of(nodes) == [BOTH] and pin in nodes and "MP_classes.php" in nodes and "CTP_classes.php" in nodes
    assert "licence:'" + BOTH + ";" in (TOOLS / "generate.mjs").read_text(encoding="utf-8")


def test_the_notice_names_every_file_derived_from_stack_and_both_licences():
    notice = squashed("NOTICE")
    listed = notice.split("used by:")[1].split("See compiler-provenance.json")[0]
    named = {name for name in re.findall(r"[\w.-]+\.(?:json|mjs|cjs|js|py|mac)\b", listed) if (NATIVE / name).is_file()}
    assert named == set(DERIVED + DERIVED_DATA), named ^ set(DERIVED + DERIVED_DATA)
    assert "tools/compiler/ast.cjs" in listed
    assert "licensed AGPL-3.0-or-later AND GPL-3.0-or-later: the terms of both licences apply" in notice
    assert 'SPDX line "AGPL-3.0-or-later AND GPL-3.0-or-later"' in notice and 'SPDX line "AGPL-3.0-or-later".' in notice
    assert "section 13" not in notice
    for name in ("README.md",):
        assert BOTH in squashed(name), name
    assert BOTH in " ".join((NATIVE.parents[2] / "README.md").read_text(encoding="utf-8").split())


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
