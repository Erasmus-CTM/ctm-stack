#!/usr/bin/env python3
"""Stage a verified local runtime-v4 release and exact source-loaded STACK.

The release files come from stack-wasm-maxima's GitHub Release and STACK from
the pinned revision, as a Git checkout or a GitHub source tarball. Hashes are
checked before extraction; staging builds nothing and needs no browser.
`--download` fetches what is not given locally and prints the staged folder:

    python _extensions/ctm-stack/stage-native.py --download --output _ctm-stack-native

Integrity rests on the pinned hashes, which every downloaded byte is checked
against; downloads are also bounded in size and follow redirects only to
GitHub's own hosts. It needs Python 3.9.17, 3.10.12, 3.11.4 or 3.12+, whose
tarfile has extraction filters.
"""
import argparse
import hashlib
import http.client
import io
import json
import os
import re
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.parse
import urllib.request

NATIVE = Path(__file__).resolve().parent / 'native'
STACK = json.loads((NATIVE / 'stack-pin.json').read_text())['revision']
STACK_TARBALL = 'https://codeload.github.com/maths/moodle-qtype_stack/tar.gz/' + STACK
# Release downloads redirect to GitHub's asset hosts; nothing else is followed.
HOSTS = {'github.com', 'codeload.github.com', 'objects.githubusercontent.com', 'release-assets.githubusercontent.com'}
# Far above the largest file (STACK's source tarball, about 52 MB).
DOWNLOAD_LIMIT = 256 * 1024 * 1024
# One deadline for all downloads of a run (a server that trickles bytes never trips the per-socket timeout).
DOWNLOAD_SECONDS = 900
# What a STACK source tarball may unpack to: its largest known size is about 160 MB.
ARCHIVE_LIMIT = 1024 * 1024 * 1024
ARCHIVE_MEMBERS = 100_000
FILTERS = ('needs Python 3.9.17, 3.10.12, 3.11.4 or 3.12+ (tarfile extraction filters); this is Python '
           + '.'.join(map(str, sys.version_info[:3])))
# The licence texts that the package must carry for what it serves, from the runtime archive (copied unchanged): whose they are, the file, and
# words of the text itself. ECL is LGPL-2.1-or-later, Maxima's COPYING holds the GPL version 2 (as do the headers of STACK's Maxima library),
# and STACK's COPYING.txt is the GPL version 3 (native/NOTICE quotes what each says).
LICENCE_TEXTS = (
    ('ECL', 'LICENSES/ECL-LICENSE.txt', ('ECL is free software', 'GNU Lesser General Public')),
    ('ECL (LGPL-2.1)', 'LICENSES/LGPL-2.1-or-later.txt', ('GNU LESSER GENERAL PUBLIC LICENSE', 'Version 2.1, February 1999')),
    ('Maxima', 'LICENSES/Maxima-COPYING.txt', ('Maxima', 'GNU GENERAL PUBLIC LICENSE', 'Version 2, June 1991')),
    ('Maxima (GPL-2.0)', 'LICENSES/GPL-2.0-only.txt', ('GNU GENERAL PUBLIC LICENSE', 'Version 2, June 1991')),
    ('STACK (GPL-3.0)', 'LICENSES/GPL-3.0-or-later.txt', ('GNU GENERAL PUBLIC LICENSE', 'Version 3, 29 June 2007')),
    ('the build of the runtime', 'BUILD-NOTICES.md', ('LICENSES', 'source')),
)


# The same rule as unitLine of startup.mjs: a list of numbers, names, strings and the arithmetic of the units; outside the strings no name followed by `(`,
# no comment and none of the characters that Maxima reads as more than arithmetic (`?`, `:`, `'`, backslash, `!`, `#`, `@`, backquote, `<`, `>`, `=`).
UNIT_LINE = re.compile(r'stack_unit_(?:si_prefix_(?:code|multiplier|tex)|si_unit_(?:code|conversions|tex)|other_unit_(?:code|conversions|tex)):\[([^$;\n]*)\]\$')
UNIT_STRING = re.compile(r'"(?:[^"\\]|\\.)*"')
UNIT_ARITHMETIC = re.compile(r'[0-9A-Za-z_%\s,.+\-*/^()\[\]]*')
UNIT_CALL = re.compile(r'[A-Za-z_%][A-Za-z0-9_%]*\s*\(')


def unit_line(line):
    found = UNIT_LINE.fullmatch(line)
    if not found:
        return False
    outside = UNIT_STRING.sub('', found.group(1))
    return bool(UNIT_ARITHMETIC.fullmatch(outside)) and not UNIT_CALL.search(outside) and '/*' not in outside


def unit_statements(text):
    """The nine list assignments of native/units-maximalocal.mac, one per line and nothing else (the same rule as unitStatements of startup.mjs)."""
    lines = [line for line in re.sub(r'\A/\*.*?\*/\n', '', text, count=1, flags=re.S).split('\n') if line != '']
    if len(lines) != 9 or len({line.split(':')[0] for line in lines}) != 9 or not all(unit_line(line) for line in lines):
        raise SystemExit('units-maximalocal.mac: expected the nine list assignments of the units, one per line, and nothing else')
    return lines


def digest(data):
    return hashlib.sha256(data).hexdigest()


def check_licence_texts(unpacked):
    """The runtime archive holds the licence text of each part that the package serves (LICENCE_TEXTS), or nothing is staged."""
    for whose, name, words in LICENCE_TEXTS:
        path = unpacked / name
        text = ' '.join(path.read_text(encoding='utf-8', errors='replace').split()) if path.is_file() else ''
        if not text:
            raise ValueError('Runtime archive has no licence text of ' + whose + ': ' + name + ' is missing')
        for word in words:
            if word not in text:
                raise ValueError('Runtime archive has no licence text of ' + whose + ': ' + name + ' does not say "' + word + '"')


def source_offer(pin, record):
    """SOURCE-OFFER.txt: where the release named in release.json (repository, tag) offers its sources, and the hash of its source archive."""
    tag = pin['tag']
    name = 'maxima-' + tag + '-sources.tar.gz'
    sources = record['files'].get(name) or {}
    if not re.fullmatch(r'[0-9a-f]{64}', str(sources.get('sha256', ''))):
        raise ValueError('Runtime release record names no source archive ' + name + ' with its SHA-256; a runtime is not staged without its source offer')
    return (tag[:1].upper() + tag[1:] + ' source archives, exact build recipe and licence notices:\n'
            'https://github.com/' + pin['repository'] + '/releases/tag/' + tag + '\n'
            'Source archive: ' + name + '\n'
            'SHA-256: ' + sources['sha256'] + '\n'
            'STACK source revision (STACK states GPL version 3 or later): ' + STACK + '\n'
            'https://github.com/maths/moodle-qtype_stack/tree/' + STACK + '\n')


def unsafe_asset_path(raw):
    """A path of a runtime asset in the manifest is written with '/', relative, and stays inside the runtime folder; read as text, so that
    a Windows runner (whose Path writes '\\') reads it as every other system does."""
    if not isinstance(raw, str):
        return True
    path = PurePosixPath(raw)
    return path.is_absolute() or '..' in path.parts or '\\' in raw


def git_files(stack):
    """Exact Git blobs, rather than a possibly edited worktree."""
    names = subprocess.check_output(['git', '-C', str(stack), 'ls-tree', '-r', '--name-only', STACK, 'stack/maxima'], text=True).splitlines()
    for name in names:
        if PurePosixPath(name).suffix in ('.mac', '.lisp'):
            yield name, subprocess.check_output(['git', '-C', str(stack), 'show', STACK + ':' + name])


def archive_files(archive, inventory):
    """The STACK library from a `git archive` tarball (GitHub's source tarball).

    Only the inventory's files are read, each after its name and size are checked
    against the inventory; the tarball's total unpacked size is bounded.
    """
    expected = {item['path']: item for item in inventory}
    found = {}
    total = 0
    with tarfile.open(archive) as bundle:
        # `git archive` records its commit in the global pax header.
        commit = bundle.pax_headers.get('comment')
        if commit is not None and commit != STACK:
            raise ValueError('STACK source tarball is of commit ' + commit + ', not the pinned revision')
        for count, member in enumerate(bundle, 1):
            total += member.size
            if count > ARCHIVE_MEMBERS or total > ARCHIVE_LIMIT:
                raise ValueError('STACK source tarball is larger than a STACK source tree can be')
            parts = PurePosixPath(member.name).parts
            if len(parts) < 3 or parts[1:3] != ('stack', 'maxima') or PurePosixPath(member.name).suffix not in ('.mac', '.lisp'):
                continue
            if not member.isfile() or '..' in parts:
                raise ValueError('Unsafe STACK source tarball member: ' + member.name)
            name = '/'.join(parts[1:])
            if name not in expected or name in found:
                raise ValueError('STACK source tarball member is not in the source inventory: ' + member.name)
            if member.size != expected[name]['bytes']:
                raise ValueError('STACK source tarball member differs in size from the source inventory: ' + member.name)
            found[name] = bundle.extractfile(member).read(member.size)
    if set(found) != set(expected):
        raise ValueError('STACK library differs from the committed source inventory')
    return [(item['path'], found[item['path']]) for item in inventory]


class GitHubRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, url):
        target = urllib.parse.urlsplit(url)
        if target.scheme != 'https' or target.hostname not in HOSTS:
            raise OSError('refusing a redirect to ' + target.scheme + '://' + str(target.hostname) + ' (only HTTPS to GitHub hosts)')
        return super().redirect_request(request, fp, code, message, headers, url)


def download(url, target, deadline=None):
    """One file, within DOWNLOAD_LIMIT bytes and before the monotonic `deadline`."""
    if deadline is None:
        deadline = time.monotonic() + DOWNLOAD_SECONDS
    try:
        with urllib.request.build_opener(GitHubRedirects).open(url, timeout=min(120, max(1, deadline - time.monotonic()))) as response, \
                open(target, 'wb') as file:
            length = int(response.headers.get('Content-Length') or 0)
            if length > DOWNLOAD_LIMIT:
                raise OSError('larger than ' + str(DOWNLOAD_LIMIT // (1024 * 1024)) + ' MiB')
            total = 0
            # read1: one socket read at a time, so the deadline is checked as bytes trickle in.
            while chunk := response.read1(65536):
                total += len(chunk)
                if total > DOWNLOAD_LIMIT:
                    raise OSError('larger than ' + str(DOWNLOAD_LIMIT // (1024 * 1024)) + ' MiB')
                if time.monotonic() > deadline:
                    raise OSError('not complete within the time allowed for the downloads')
                file.write(chunk)
            if length and total != length:
                raise http.client.IncompleteRead(b'', length - total)
    except (OSError, http.client.HTTPException) as error:
        # An incomplete or malformed response (http.client errors are not OSErrors) is a download failure too.
        raise OSError('could not download ' + url + ': ' + (type(error).__name__ + ': ' if not isinstance(error, OSError) else '') + str(error)) from error


def fetch(work, release, stack):
    """Download the release files and STACK source that were not given."""
    pin = json.loads((NATIVE / 'release.json').read_bytes())
    deadline = time.monotonic() + DOWNLOAD_SECONDS
    if release is None:
        release = work / 'release'; release.mkdir()
        base = 'https://github.com/' + pin['repository'] + '/releases/download/' + pin['tag'] + '/'
        for name in (pin['record'], 'maxima-runtime-v4.tar.gz'):
            print('Downloading ' + base + name, file=sys.stderr)
            download(base + name, release / name, deadline)
    if stack is None:
        stack = work / 'stack.tar.gz'
        print('Downloading ' + STACK_TARBALL, file=sys.stderr)
        download(STACK_TARBALL, stack, deadline)
    return release, stack


def stage(release, stack, output):
    pin = json.loads((NATIVE / 'release.json').read_bytes())
    encoded = (release / pin['record']).read_bytes()
    if digest(encoded) != pin['recordSha256']:
        raise ValueError('Runtime release record differs from the v3 pin')
    record = json.loads(encoded)
    if record['tag'] != 'runtime-v4' or record['compilerProfile'] != 'ecl-oz-maxima-oz':
        raise ValueError('Wrong runtime release or compiler profile')
    archive = release / 'maxima-runtime-v4.tar.gz'
    # Extract the verified bytes themselves, never the file a second time.
    archive_bytes = archive.read_bytes()
    if record['files'][archive.name] != {'sha256': digest(archive_bytes), 'bytes': len(archive_bytes)}:
        raise ValueError('Runtime archive differs from its release record')
    if stack.is_dir():
        actual = subprocess.check_output(['git', '-C', str(stack), 'rev-parse', 'HEAD'], text=True).strip()
        if actual != STACK:
            raise ValueError('STACK checkout must identify the exact pinned revision')
    # Parents this run creates are removed again if staging fails.
    created = [parent for parent in output.parents if not parent.exists()][::-1]
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        # mkdir is the atomic claim: a folder that appeared since is never used.
        output.mkdir()
    except FileExistsError:
        remove(created)
        raise ValueError('Choose a fresh output directory; an existing runtime package is never overwritten') from None
    try:
        build(stack, output, pin, encoded, record, archive_bytes)
    except BaseException:
        shutil.rmtree(output, ignore_errors=True)
        remove(created)
        raise


def remove(created):
    for parent in reversed(created):
        try:
            parent.rmdir()
        except OSError:
            break


def build(stack, output, pin, encoded, record, archive_bytes):
    offer = source_offer(pin, record)
    with tempfile.TemporaryDirectory(dir=output.parent) as temporary:
        work = Path(temporary)
        unpacked = work / 'release'
        unpacked.mkdir()
        with tarfile.open(fileobj=io.BytesIO(archive_bytes)) as bundle:
            members = bundle.getmembers()
            for member in members:
                p = Path(member.name)
                if p.is_absolute() or '..' in p.parts or not (member.isfile() or member.isdir()):
                    raise ValueError('Unsafe runtime archive member')
            bundle.extractall(unpacked, filter='data')
        manifest_bytes = (unpacked / 'manifest.json').read_bytes()
        if digest(manifest_bytes) != record['runtimeManifestSha256']:
            raise ValueError('Runtime manifest differs from the release record')
        manifest = json.loads(manifest_bytes)
        check_licence_texts(unpacked)
        package = work / 'package'
        package.mkdir()
        shutil.copytree(unpacked / 'runtime', package / 'runtime')
        for item in manifest['runtimeAssets']:
            if unsafe_asset_path(item['path']):
                raise ValueError('Unsafe runtime asset path')
            p = Path(item['path'])
            body = (package / 'runtime' / p).read_bytes()
            if len(body) != item['bytes'] or digest(body) != item['sha256']:
                raise ValueError('Runtime asset differs from its manifest: ' + str(p))
        expected_stack = json.loads((NATIVE / 'stack-files.json').read_bytes())
        stack_files = []
        for name, body in (git_files(stack) if stack.is_dir() else archive_files(stack, expected_stack['files'])):
            target = package / 'stack' / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(body)
            stack_files.append({'path': name, 'bytes': len(body), 'sha256': digest(body)})
        if stack_files != expected_stack['files'] or STACK != expected_stack['revision']:
            raise ValueError('STACK library differs from the committed source inventory')
        library = (package / 'stack/stack/maxima/stackmaxima.mac').read_text()
        import re
        version = re.search(r'stackmaximaversion:(\d+)', library)[1]
        classified = (NATIVE / 'classified-errcatch.lisp').read_text().strip()
        startup = manifest['startupAdapter']['content'] + '\n'.join([
            'ctm_emit(s):=printf(true,"~%~a~%",s)$', 'display2d:false$',
            'maxima_userdir:"/ctm"$',
            'load("/ctm/moodle-qtype_stack-master/stack/maxima/stacklocallinux.mac")$',
            *unit_statements((NATIVE / 'units-maximalocal.mac').read_text()),
            'display2d:false$', 'linel:1000000$', ':lisp ' + classified,
            'ctm_emit(sconcat("CTMSTACK-READY|",stackmaximaversion,"|",MAXIMA_VERSION_STR))$', '',
        ])
        spec = {'schema': 1, 'runtimeTag': record['tag'], 'releaseRecordSha256': pin['recordSha256'],
                'runtimeManifestSha256': record['runtimeManifestSha256'], 'runtimeAssets': manifest['runtimeAssets'],
                'stackFiles': stack_files, 'startup': startup,
                'manifest': {'stackRevision': STACK, 'stackLibraryVersion': version,
                             'runtimeAssets': manifest['runtimeAssets']}}
        (package / 'package.json').write_text(json.dumps(spec, indent=2) + '\n')
        # Retain the original GPL/LGPL source offer and licence information.
        for name in ('LICENSES', 'BUILD-NOTICES.md', 'SITE-NOTICES-context.md'):
            source = unpacked / name
            if source.is_dir(): shutil.copytree(source, package / name)
            elif source.is_file(): shutil.copy2(source, package / name)
        (package / pin['record']).write_bytes(encoded)
        (package / 'release-manifest.json').write_bytes(manifest_bytes)
        (package / 'SOURCE-OFFER.txt').write_text(offer)
        # Into the claimed folder; package.json, which marks a staged package, last.
        for entry in sorted(package.iterdir(), key=lambda path: path.name == 'package.json'):
            os.rename(entry, output / entry.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--release', type=Path, help='folder with maxima-runtime-v4.json and maxima-runtime-v4.tar.gz')
    parser.add_argument('--stack-source', type=Path, help='STACK Git checkout or source tarball at the pinned revision')
    parser.add_argument('--download', action='store_true', help='download the release files and STACK source not given')
    parser.add_argument('--output', type=Path, required=True, help='a new folder for the staged package')
    args = parser.parse_args()
    if not args.download and (args.release is None or args.stack_source is None):
        parser.error('give --release and --stack-source, or --download')
    if not hasattr(tarfile, 'data_filter'):
        raise SystemExit('stage-native: ' + FILTERS)
    output = args.output.resolve()
    if output.exists():
        raise SystemExit('stage-native: ' + str(output) + ' exists; choose a new folder (a staged package is never overwritten)')
    try:
        with tempfile.TemporaryDirectory(prefix='ctm-stack-native-download-') as temporary:
            release, stack = fetch(Path(temporary), args.release and args.release.resolve(),
                                   args.stack_source and args.stack_source.resolve())
            stage(release, stack, output)
    except (OSError, ValueError, KeyError, tarfile.TarError, subprocess.CalledProcessError) as error:
        raise SystemExit('stage-native: ' + str(error)) from error
    print(output)


if __name__ == '__main__':
    main()
