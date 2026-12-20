"""The staging tool's own guards (_extensions/ctm-stack/stage-native.py).

Staging itself, from a checkout and from a source tarball, is the
native-questions workflow's step; these checks need no network.
"""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
import hashlib
import json
import os
import runpy
import subprocess
import sys
import tempfile
import urllib.request

import pytest

import ctm_parts


ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "_extensions/ctm-stack/stage-native.py"
RELEASE = Path(os.environ.get("CTM_STACK_RELEASE", ROOT / ".cache/release"))
STACK_SOURCE = Path(os.environ.get("CTM_STACK_SOURCE", ROOT / ".cache/stack"))


def test_downloads_follow_redirects_only_to_github_over_https():
    handler = runpy.run_path(str(TOOL))["GitHubRedirects"]()
    request = urllib.request.Request("https://github.com/Erasmus-CTM/stack-wasm-maxima/releases/download/runtime-v4/x")
    for url in ("https://release-assets.githubusercontent.com/x", "https://objects.githubusercontent.com/x",
                "https://codeload.github.com/x"):
        assert handler.redirect_request(request, None, 302, "Found", {}, url) is not None
    for url in ("https://example.org/x", "http://github.com/x", "https://github.com.example.org/x"):
        with pytest.raises(OSError, match="only HTTPS to GitHub hosts"):
            handler.redirect_request(request, None, 302, "Found", {}, url)


def test_a_tarfile_without_extraction_filters_stops_naming_the_patch_levels(tmp_path):
    code = ("import runpy,sys,tarfile\ndel tarfile.data_filter\ntool,output=sys.argv[1:]\n"
            "sys.argv=['stage-native.py','--download','--output',output]\n"
            "runpy.run_path(tool,run_name='__main__')\n")
    result = subprocess.run([sys.executable, "-I", "-c", code, str(TOOL), str(tmp_path / "out")],
                            capture_output=True, text=True, timeout=60)
    assert result.returncode != 0
    assert "needs Python 3.9.17, 3.10.12, 3.11.4 or 3.12+" in result.stderr, result.stderr
    assert not (tmp_path / "out").exists()


@pytest.mark.skipif(not (RELEASE / "maxima-runtime-v4.tar.gz").is_file(), reason="needs the runtime-v4 release files in .cache/release")
def test_failed_staging_leaves_no_folder_and_an_existing_one_is_never_used(tmp_path):
    broken = tmp_path / "stack.tar.gz"
    broken.write_bytes(b"not a tarball")
    output = tmp_path / "new/parents/package"
    result = subprocess.run([sys.executable, str(TOOL), "--release", str(RELEASE), "--stack-source", str(broken),
                             "--output", str(output)], capture_output=True, text=True, timeout=120)
    assert result.returncode != 0
    assert not (tmp_path / "new").exists() and sorted(tmp_path.iterdir()) == [broken]
    # A folder that appears after the first check is refused at the claim.
    claimed = tmp_path / "claimed"
    claimed.mkdir()
    (claimed / "keep").write_text("")
    with pytest.raises(ValueError, match="never overwritten"):
        runpy.run_path(str(TOOL))["stage"](RELEASE, broken, claimed)
    assert [path.name for path in claimed.iterdir()] == ["keep"]


# The tarball and download guards, with a local server and tarballs built here.
import http.server
import io
import tarfile
import threading
import time


def _tool():
    return runpy.run_path(str(TOOL))


def _tarball(path, members):
    with tarfile.open(path, "w:gz") as bundle:
        for name, body in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(body)
            bundle.addfile(info, io.BytesIO(body))
    return path


def _inventory(files):
    return [{"path": name, "bytes": len(body), "sha256": ""} for name, body in files.items()]


def test_archive_files_reads_only_inventory_members_of_the_inventory_size(tmp_path):
    tool = _tool()
    good = {"stack/maxima/a.mac": b"a:1;", "stack/maxima/b.lisp": b"(b)"}
    prefixed = {"moodle-qtype_stack-x/" + name: body for name, body in good.items()}
    assert tool["archive_files"](_tarball(tmp_path / "ok.tgz", prefixed), _inventory(good)) == list(good.items())
    extra = _tarball(tmp_path / "extra.tgz", prefixed | {"moodle-qtype_stack-x/stack/maxima/c.mac": b"c:2;"})
    with pytest.raises(ValueError, match="not in the source inventory: moodle-qtype_stack-x/stack/maxima/c.mac"):
        tool["archive_files"](extra, _inventory(good))
    bigger = _tarball(tmp_path / "bigger.tgz", dict(prefixed, **{"moodle-qtype_stack-x/stack/maxima/a.mac": b"a:1;" * 1000}))
    with pytest.raises(ValueError, match="differs in size from the source inventory: .*a.mac"):
        tool["archive_files"](bigger, _inventory(good))
    duplicated = tmp_path / "dup.tgz"
    with tarfile.open(duplicated, "w:gz") as bundle:
        for _ in range(2):
            info = tarfile.TarInfo("moodle-qtype_stack-x/stack/maxima/a.mac")
            info.size = 4
            bundle.addfile(info, io.BytesIO(b"a:1;"))
    with pytest.raises(ValueError, match="not in the source inventory"):
        tool["archive_files"](duplicated, _inventory({"stack/maxima/a.mac": b"a:1;"}))
    missing = _tarball(tmp_path / "missing.tgz", {"moodle-qtype_stack-x/stack/maxima/a.mac": b"a:1;"})
    with pytest.raises(ValueError, match="differs from the committed source inventory"):
        tool["archive_files"](missing, _inventory(good))


def test_archive_files_bounds_the_unpacked_size_and_member_count(tmp_path):
    tool = _tool()
    archive = _tarball(tmp_path / "many.tgz", {f"x/docs/{n}.txt": b"0123456789" for n in range(20)})
    tool["archive_files"].__globals__["ARCHIVE_LIMIT"] = 100
    with pytest.raises(ValueError, match="larger than a STACK source tree"):
        tool["archive_files"](archive, [])
    tool["archive_files"].__globals__["ARCHIVE_LIMIT"] = 10**9
    tool["archive_files"].__globals__["ARCHIVE_MEMBERS"] = 5
    with pytest.raises(ValueError, match="larger than a STACK source tree"):
        tool["archive_files"](archive, [])


class _Server:
    """Serves one canned misbehaviour of a download."""

    def __init__(self, behaviour):
        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Length", "1000")
                self.end_headers()
                try:
                    if behaviour == "truncated":
                        self.wfile.write(b"x" * 10)
                    else:
                        for _ in range(1000):
                            self.wfile.write(b"x"); self.wfile.flush(); time.sleep(0.05)
                except OSError:
                    pass
                self.close_connection = True

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}/file"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def __enter__(self):
        return self.url

    def __exit__(self, *exc):
        self.server.shutdown(); self.server.server_close()


def test_a_truncated_download_is_a_clean_error(tmp_path):
    download = _tool()["download"]
    with _Server("truncated") as url, pytest.raises(OSError, match=r"could not download .*IncompleteRead"):
        download(url, tmp_path / "f")


def test_a_download_that_trickles_stops_at_the_total_deadline(tmp_path):
    download = _tool()["download"]
    started = time.monotonic()
    with _Server("trickle") as url, pytest.raises(OSError, match="not complete within the time allowed"):
        download(url, tmp_path / "f", deadline=time.monotonic() + 1)
    assert time.monotonic() - started < 20


@pytest.mark.parametrize("behaviour", ["truncated", "trickle"])
def test_a_failed_download_leaves_no_folders_behind(tmp_path, monkeypatch, behaviour):
    tool = _tool()
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(scratch))
    monkeypatch.setattr(sys, "argv", ["stage-native.py", "--release", str(tmp_path), "--download", "--output", str(tmp_path / "out/pkg")])
    with _Server(behaviour) as url:
        tool["main"].__globals__.update(STACK_TARBALL=url, DOWNLOAD_SECONDS=1)
        with pytest.raises(SystemExit, match="stage-native: could not download"):
            tool["main"]()
    assert list(scratch.iterdir()) == [] and not (tmp_path / "out").exists()


GOOD_UNITS = ("/* generated */\n"
              + "".join("%s:[a, b, 10^3, \"\\\\mathrm{m}\"]$\n" % name for name in (
                  "stack_unit_si_prefix_code", "stack_unit_si_prefix_multiplier", "stack_unit_si_prefix_tex", "stack_unit_si_unit_code",
                  "stack_unit_si_unit_conversions", "stack_unit_si_unit_tex", "stack_unit_other_unit_code", "stack_unit_other_unit_conversions",
                  "stack_unit_other_unit_tex")))
BAD_UNITS = [
    GOOD_UNITS + "stack_unit_extra:[1]$\n",                                                  # a tenth line
    GOOD_UNITS.replace("stack_unit_si_unit_tex:[a, b, 10^3, \"\\\\mathrm{m}\"]$", "stack_unit_si_unit_tex:[a]$ load(\"/etc/passwd\")$"),
    GOOD_UNITS.replace("stack_unit_si_unit_tex:", "stack_unit_si_unit_tex :"),
    GOOD_UNITS.replace("stack_unit_si_unit_tex:[a, b, 10^3, \"\\\\mathrm{m}\"]$", "stack_unit_si_unit_tex:[a];"),
    GOOD_UNITS.replace("stack_unit_si_unit_tex:[a, b, 10^3, \"\\\\mathrm{m}\"]$", ":lisp (quit)"),
    GOOD_UNITS.replace("stack_unit_si_unit_tex", "stack_unit_si_unit_code"),                # a name twice, one missing
    GOOD_UNITS.replace("stack_unit_si_unit_tex:[a, b, 10^3, \"\\\\mathrm{m}\"]$\n", ""),    # eight lines
    GOOD_UNITS.replace("[a, b, 10^3, \"\\\\mathrm{m}\"]$", "[a, b]$ x:1$", 1),
]
# a call, a Lisp form, a comment or a character that Maxima reads as more than arithmetic inside a list: each line is one list assignment of the right name
HIDDEN = ['[a, system("id")]$', '[a], ?system("id"), [b]$', '[a, load("/tmp/x.lisp")]$', '[a, f (b)]$', "[a, 'b]$", '[a, b:1]$', '[a, ?b]$', '[a, b /* "x" */]$',
          '[a, sys\\tem("id")]$', '[a, "x]$', '[a, #b]$', '[a, b!]$', '[a, b = c]$']
BAD_UNITS += [GOOD_UNITS.replace('stack_unit_si_unit_tex:[a, b, 10^3, "\\\\mathrm{m}"]$', 'stack_unit_si_unit_tex:' + body) for body in HIDDEN]
# what the strings of the real file hold is not read as code: parentheses, colons, quotes and question marks inside a string
STRINGS_UNITS = GOOD_UNITS.replace('"\\\\mathrm{m}"]$', '"\\\\left(m\\\\right)", "a:b?c\'d", 4.2*J, (kg*m)/s^2, 1.602177e-19*J, 10^(-6)]$', 1)


def test_the_units_file_is_read_as_nine_list_assignments_and_nothing_else_by_both_stagers(tmp_path):
    unit_statements = runpy.run_path(str(TOOL))["unit_statements"]
    assert len(unit_statements(GOOD_UNITS)) == 9 and len(unit_statements(STRINGS_UNITS)) == 9
    assert len(unit_statements((ROOT / "_extensions/ctm-stack/native/units-maximalocal.mac").read_text())) == 9
    startup = (ROOT / "_extensions/ctm-stack/native/startup.mjs").as_uri()
    program = ("import {unitStatements} from %r;\nconst [good, strings, ...bad] = JSON.parse(process.argv[1]);\n"
               "const out = [unitStatements(good).length, unitStatements(strings).length];\nfor (const text of bad) { try { unitStatements(text); out.push('read'); } catch (error) { out.push('refused'); } }\n"
               "console.log(JSON.stringify(out));\n" % startup)
    out = subprocess.run(["node", "--input-type=module", "-e", program, json.dumps([GOOD_UNITS, STRINGS_UNITS, *BAD_UNITS])], capture_output=True, text=True, check=True)
    assert json.loads(out.stdout) == [9, 9] + ["refused"] * len(BAD_UNITS), out.stdout
    for text in BAD_UNITS:
        with pytest.raises(SystemExit, match="nine list assignments"):
            unit_statements(text)


def test_a_runtime_asset_path_is_judged_as_text_whatever_the_system():
    unsafe = runpy.run_path(str(TOOL))["unsafe_asset_path"]
    # a nested path of the manifest is fine (a Windows runner writes it with backslashes once it is a Path; the text is what counts)
    assert not unsafe("lib/maxima/share/x.wasm")
    for raw in ("/etc/passwd", "../x", "a/../../x", "a\\b", "C:\\x", "a/..", 7):
        assert unsafe(raw), raw


# The licence texts and the source offer of a staged package: the runtime serves Maxima (GPL version 2), ECL (LGPL-2.1-or-later) and STACK's
# Maxima library (STACK's COPYING.txt: GPL version 3), so the package carries their texts and the offer of the runtime's sources.
LICENCE_FILES = [name for _, name, _ in runpy.run_path(str(TOOL))["LICENCE_TEXTS"]]
TITLES = {"LICENSES/LGPL-2.1-or-later.txt": ("GNU LESSER GENERAL PUBLIC LICENSE", "Version 2.1, February 1999"),
          "LICENSES/ECL-LICENSE.txt": ("ECL is free software", "GNU Lesser General Public"),
          "LICENSES/GPL-2.0-only.txt": ("GNU GENERAL PUBLIC LICENSE", "Version 2, June 1991"),
          "LICENSES/Maxima-COPYING.txt": ("Maxima", "Version 2, June 1991"),
          "LICENSES/GPL-3.0-or-later.txt": ("GNU GENERAL PUBLIC LICENSE", "Version 3, 29 June 2007")}


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _squashed(path):
    return " ".join(path.read_text(encoding="utf-8", errors="replace").split())


def _served(package):
    """The files that a page serves from the package, as math-exercise's cells (native/runtime-resources.py) and as a card (ctm_stack_native.py)."""
    cells = runpy.run_path(str(ROOT / "_extensions/ctm-stack/native/runtime-resources.py"))["resources"](package)["files"]
    sys.path[:0] = [str(ctm_parts.CTM_CHECKERS / "native-authoring"), str(ROOT / "_extensions/ctm-stack")]
    try:
        from ctm_stack_native import NativeBackend
    finally:
        del sys.path[:2]
    card = NativeBackend.runtime_resources(SimpleNamespace(runtime_root=package, identity={"packageHash": "p"}))["files"]
    assert card == cells
    return cells


def _assert_licences_and_offer(package, pin, record):
    for name in LICENCE_FILES:
        assert (package / name).is_file(), name
    for name, words in TITLES.items():
        text = _squashed(package / name)
        assert all(word in text for word in words), (name, words)
    offer = (package / "SOURCE-OFFER.txt").read_text()
    sources = "maxima-" + pin["tag"] + "-sources.tar.gz"
    assert "https://github.com/" + pin["repository"] + "/releases/tag/" + pin["tag"] + "\n" in offer
    assert "Source archive: " + sources + "\nSHA-256: " + record["files"][sources]["sha256"] + "\n" in offer
    stack = json.loads((ROOT / "_extensions/ctm-stack/native/stack-pin.json").read_text())["revision"]
    assert "https://github.com/maths/moodle-qtype_stack/tree/" + stack in offer
    served = _served(package)
    licences = [path.relative_to(package).as_posix() for path in sorted((package / "LICENSES").rglob("*")) if path.is_file()]
    assert set(licences + ["BUILD-NOTICES.md", "SOURCE-OFFER.txt"]) <= set(served), set(licences) - set(served)


@pytest.mark.skipif(not ((RELEASE / "maxima-runtime-v4.tar.gz").is_file() and (STACK_SOURCE / ".git").exists()),
                    reason="needs the runtime-v4 release files in .cache/release (or CTM_STACK_RELEASE) and STACK's source (.cache/stack or CTM_STACK_SOURCE)")
def test_the_staged_runtime_v4_carries_the_licence_texts_of_ecl_maxima_and_stack_and_the_source_offer(tmp_path):
    package = tmp_path / "package"
    subprocess.run([sys.executable, str(TOOL), "--release", str(RELEASE), "--stack-source", str(STACK_SOURCE), "--output", str(package)],
                   check=True, capture_output=True, text=True, timeout=600)
    pin = json.loads((ROOT / "_extensions/ctm-stack/native/release.json").read_text())
    record = json.loads((RELEASE / pin["record"]).read_bytes())
    _assert_licences_and_offer(package, pin, record)
    # The upstream notices that the release keeps beside the texts (ECL's and Maxima's own COPYING files).
    assert (package / "LICENSES/upstream/ecl/COPYING").is_file() and (package / "LICENSES/upstream/maxima/COPYING").is_file()


def _texts():
    """Each licence file that the runtime archive must hold, with the words that the staging tool looks for in it."""
    return {name: (" ".join(words) + "\n").encode() for _, name, words in _tool()["LICENCE_TEXTS"]}


def _release_fixture(tmp_path, texts=None, sources=True):
    """A small release of the shape of runtime-v4 (one runtime file), the STACK library as a source tarball, and a native folder whose
    release.json pins the release. `texts` are the licence files of the runtime archive (by default each with the words that it must hold)."""
    tool = _tool()
    real = ROOT / "_extensions/ctm-stack/native"
    native = tmp_path / "native"
    native.mkdir()
    for name in ("stack-pin.json", "classified-errcatch.lisp", "units-maximalocal.mac"):
        (native / name).write_bytes((real / name).read_bytes())
    if texts is None:
        texts = _texts()
    asset = b"\0asm"
    manifest = json.dumps({"runtimeAssets": [{"path": "maxima.wasm", "bytes": len(asset), "sha256": _sha(asset)}],
                           "startupAdapter": {"content": ""}}).encode()
    release = tmp_path / "release"
    release.mkdir()
    archive = _tarball(release / "maxima-runtime-v4.tar.gz", {"manifest.json": manifest, "runtime/maxima.wasm": asset, **texts}).read_bytes()
    files = {"maxima-runtime-v4.tar.gz": {"sha256": _sha(archive), "bytes": len(archive)}}
    if sources:
        files["maxima-runtime-v4-sources.tar.gz"] = {"sha256": "5" * 64, "bytes": 1}
    record = json.dumps({"tag": "runtime-v4", "compilerProfile": "ecl-oz-maxima-oz", "runtimeManifestSha256": _sha(manifest), "files": files}).encode()
    (release / "maxima-runtime-v4.json").write_bytes(record)
    (native / "release.json").write_text(json.dumps({"schema": 1, "repository": "Example/runtime-releases", "tag": "runtime-v4",
                                                     "record": "maxima-runtime-v4.json", "recordSha256": _sha(record)}))
    library = b"stackmaximaversion:2025010100$\n"
    (native / "stack-files.json").write_text(json.dumps({"revision": tool["STACK"], "files": [
        {"path": "stack/maxima/stackmaxima.mac", "bytes": len(library), "sha256": _sha(library)}]}))
    stack = _tarball(tmp_path / "stack.tar.gz", {"moodle-qtype_stack-x/stack/maxima/stackmaxima.mac": library})
    tool["stage"].__globals__["NATIVE"] = native
    return tool, release, stack, json.loads((native / "release.json").read_text()), json.loads(record)


def test_staging_keeps_the_licence_texts_and_writes_the_source_offer_of_the_pinned_release(tmp_path):
    tool, release, stack, pin, record = _release_fixture(tmp_path)
    tool["stage"](release, stack, tmp_path / "package")
    package = tmp_path / "package"
    for name, body in _texts().items():
        assert (package / name).read_bytes() == body, name
    offer = (package / "SOURCE-OFFER.txt").read_text()
    assert offer.startswith("Runtime-v4 source archives, exact build recipe and licence notices:\n"
                            "https://github.com/Example/runtime-releases/releases/tag/runtime-v4\n"
                            "Source archive: maxima-runtime-v4-sources.tar.gz\nSHA-256: " + "5" * 64 + "\n"), offer
    served = _served(package)
    assert set(LICENCE_FILES) | {"SOURCE-OFFER.txt"} <= set(served)


@pytest.mark.parametrize("missing", LICENCE_FILES)
def test_a_runtime_archive_without_a_licence_text_is_not_staged(tmp_path, missing):
    texts = {name: body for name, body in _texts().items() if name != missing}
    tool, release, stack, *_ = _release_fixture(tmp_path, texts)
    with pytest.raises(ValueError, match="Runtime archive has no licence text of .*: " + missing.replace(".", r"\.") + " is missing"):
        tool["stage"](release, stack, tmp_path / "out" / "package")
    assert not (tmp_path / "out").exists()


def test_a_licence_file_that_holds_another_text_is_not_staged(tmp_path):
    texts = _texts()
    # The text of the GPL version 3 in place of Maxima's version 2.
    texts["LICENSES/GPL-2.0-only.txt"] = texts["LICENSES/GPL-3.0-or-later.txt"]
    tool, release, stack, *_ = _release_fixture(tmp_path, texts)
    with pytest.raises(ValueError, match=r'Maxima \(GPL-2.0\): LICENSES/GPL-2.0-only.txt does not say "Version 2, June 1991"'):
        tool["stage"](release, stack, tmp_path / "package")
    assert not (tmp_path / "package").exists()


def test_a_release_without_its_source_archive_is_not_staged(tmp_path):
    tool, release, stack, *_ = _release_fixture(tmp_path, sources=False)
    with pytest.raises(ValueError, match="names no source archive maxima-runtime-v4-sources.tar.gz"):
        tool["stage"](release, stack, tmp_path / "package")
    assert not (tmp_path / "package").exists()
