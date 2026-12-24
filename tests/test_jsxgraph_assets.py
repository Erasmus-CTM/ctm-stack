"""The vendored JSXGraph files, the upstream XML copies and the generated pages match their records."""
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
JSX = ROOT / "_extensions/ctm-stack/stack-board"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_jsxgraph_and_licences_match_the_pinned_npm_release():
    record = json.loads((JSX / "PROVENANCE.json").read_text())
    pin = json.loads((ROOT / "scripts/jsxgraph-pin.json").read_text())
    version = pin["version"]
    assert record["jsxgraph"] == version
    npm = record["npm"]
    assert npm["tarball"] == f"https://registry.npmjs.org/jsxgraph/-/jsxgraph-{version}.tgz"
    assert npm["integrity"] == pin["integrity"]
    for name, source in {"jsxgraphcore.min.js": "distrib/jsxgraphcore.js", "jsxgraph.min.css": "distrib/jsxgraph.css",
                         "LICENSE.MIT.txt": "LICENSE.MIT", "COPYING.LGPL-3.0.txt": "LICENSE.LGPL"}.items():
        assert npm["files"][name] == {"from": "package/" + source, "sha256": sha(JSX / name),
                                     "bytes": (JSX / name).stat().st_size}, name
    for name in ("jsxgraphcore.min.js", "jsxgraph.min.css"):
        assert f"JSXGraph {version}" in (JSX / name).read_text()[:200], name
    for doc in (JSX / "NOTICE", ROOT / "native/jsxgraph.qmd", ROOT / "docs/native-authoring.qmd"):
        assert f"JSXGraph {version}" in doc.read_text(), doc


def test_vendor_rejects_an_unverified_tarball_before_reading_its_contents(tmp_path):
    vendor = runpy.run_path(str(ROOT / "scripts/vendor-jsxgraph.py"))
    tarball = tmp_path / "jsxgraph.tgz"
    tarball.write_bytes(b"unexpected download")
    with pytest.raises(SystemExit, match="npm tarball integrity mismatch"):
        vendor["jsxgraph_files"](tarball)


def test_only_the_binding_comes_from_the_stack_pin():
    record = json.loads((JSX / "PROVENANCE.json").read_text())
    pin = json.loads((ROOT / "_extensions/ctm-stack/native/stack-pin.json").read_text())["revision"]
    assert record["revision"] == pin
    assert set(record["files"]) == {"stackjsxgraph.js"}
    derived = record["derived"]["stackjsxgraph.classic.js"]
    assert sha(JSX / "stackjsxgraph.classic.js") == derived["sha256"]
    text = (JSX / "stackjsxgraph.classic.js").read_text()
    # The only change to STACK's file: no export statements, wrapped to declare the global.
    assert "export " not in text and "var stack_jxg = (function" in text
    assert len(text) - record["files"]["stackjsxgraph.js"]["bytes"] < 200


def test_every_board_file_is_listed_for_publishing():
    lua = (ROOT / "_extensions/ctm-stack/ctm-stack.lua").read_text()
    for name in ("board.html", "frame.js", "host.js", "jsxgraphcore.min.js", "jsxgraph.min.css", "stackjsxgraph.classic.js"):
        assert (JSX / name).is_file(), name
        assert name in lua, name


def test_frame_html_loads_only_local_files_and_has_no_inline_script():
    html = (JSX / "board.html").read_text()
    assert "<script>" not in html
    import re
    for src in re.findall(r'(?:src|href)="([^"]+)"', html):
        assert "://" not in src and not src.startswith("/"), src


def test_upstream_xml_copies_are_unchanged():
    folder = ROOT / "native-questions/jsxgraph"
    records = json.loads((folder / "SOURCES.json").read_text())
    assert len(records) >= 4
    for row in records:
        assert sha(folder / row["file"]) == row["sha256"], row["file"]
        assert row["commit"] == json.loads((ROOT / "_extensions/ctm-stack/native/stack-pin.json").read_text())["revision"]
    assert (folder / row["license_file"]).is_file()


def test_the_native_corpus_page_is_current():
    if not (ROOT / "questions/corpus/manifest.json").is_file():
        pytest.skip("the corpus is fetched by scripts/fetch-examples.py")
    result = subprocess.run([sys.executable, str(ROOT / "scripts/generate_native_corpus_page.py"), "--check"],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
