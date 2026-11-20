"""The staging tool's own guards (_extensions/ctm-stack/stage-native.py).

Staging itself, from a checkout and from a source tarball, is the
native-questions workflow's step; these checks need no network.
"""
from __future__ import annotations

from pathlib import Path
import runpy
import subprocess
import sys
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
