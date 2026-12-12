"""The staging tool's own guards (_extensions/ctm-stack/stage-native.py).

Staging itself, from a checkout and from a source tarball, is the
native-questions workflow's step; these checks need no network.
"""
from __future__ import annotations

from pathlib import Path
import json
import runpy
import subprocess
import sys
import tempfile
import urllib.request

import pytest


ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "_extensions/ctm-stack/stage-native.py"
RELEASE = ROOT / ".cache/release"


def test_downloads_follow_redirects_only_to_github_over_https():
    handler = runpy.run_path(str(TOOL))["GitHubRedirects"]()
    request = urllib.request.Request("https://github.com/Erasmus-CTM/stack-wasm-maxima/releases/download/runtime-v3/x")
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


@pytest.mark.skipif(not (RELEASE / "maxima-runtime-v3.tar.gz").is_file(), reason="needs the runtime-v3 release files in .cache/release")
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
