"""Check the public source allowlist without printing possible private values."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess
from zipfile import ZipFile

from build_online_setup import ROOT, legal_paths, source_paths, source_bytes, TEXT_SUFFIXES

from magister_verbatim import PACKAGE_NAME, __version__

SYNTHETIC_WAV = 'fixtures/publication.wav'
SYNTHETIC_WAV_SHA256 = '78dad6d29ce8f9aa9faccf970db417cddae9127ed9ad6ee2316f40a909dd508a'

PATTERNS={
    'local_user_path':re.compile(r'(?i)(?:[A-Z]:[\\/]Users[\\/]|/Users/|/home/)[A-Za-z0-9_.-]+'),
    'credential':re.compile(r'(?<!\w)(?:sk-[A-Za-z0-9_-]{24,}|hf_[A-Za-z0-9]{24,})'),
    'github_credential':re.compile(r'(?<!\w)(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})'),
    'aws_access_key':re.compile(r'(?<!\w)(?:AKIA|ASIA)[0-9A-Z]{16}(?!\w)'),
    'private_key':re.compile(r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----'),
}


def sensitive_markers(text):
    return [label for label,pattern in PATTERNS.items() if pattern.search(text)]


def file_problems(paths):
    problems = []
    for path in paths:
        relative = path.relative_to(ROOT).as_posix()
        if not path.is_file():
            problems.append((relative, 'missing'))
            continue
        if path.is_symlink() or not path.resolve().is_relative_to(ROOT):
            problems.append((relative, 'source_link_outside_tree'))
            continue
        if path.stat().st_size >= 50 * 1024 * 1024:
            problems.append((relative, 'large_git_file'))
        if relative == SYNTHETIC_WAV:
            if sha256(path) != SYNTHETIC_WAV_SHA256:
                problems.append((relative, 'unexpected_synthetic_wav'))
        elif path.suffix.lower() in ('.wav', '.mp3', '.mp4', '.gguf', '.safetensors', '.sqlite',
                                   '.db', '.exe', '.dll', '.msi', '.cab', '.zip'):
            problems.append((relative, 'private_or_binary_payload'))
        if path.suffix.lower() in TEXT_SUFFIXES or not path.suffix or path.name in {'.gitignore', '.gitattributes'}:
            text = path.read_bytes().decode('utf-8-sig', errors='replace')
            problems.extend((relative, label) for label in sensitive_markers(text))
    return problems


def sha256(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def checksum_line(path):
    return f'{sha256(path)}  {path.name}\n'


def check_zip(archive, paths):
    expected = {p.relative_to(ROOT).as_posix(): p for p in paths}
    with ZipFile(archive) as bundle:
        if sorted(bundle.namelist()) != sorted(expected):
            raise ValueError(f'{archive.name}: file list differs from the build manifest')
        if damaged := bundle.testzip():
            raise ValueError(f'{archive.name}: invalid ZIP member {damaged}')
        for name, path in expected.items():
            if bundle.read(name) != source_bytes(path):
                raise ValueError(f'{archive.name}: source mismatch for {name}')
    if archive.with_suffix('.zip.sha256').read_text(encoding='ascii') != checksum_line(archive):
        raise ValueError(f'{archive.name}: SHA-256 mismatch')


def embedded_hashes(installer):
    command = r'''$ErrorActionPreference='Stop'
$assembly=[Reflection.Assembly]::Load([IO.File]::ReadAllBytes($env:MAGISTER_VERBATIM_CHECK_INSTALLER))
foreach ($name in 'MagisterVerbatim.Source','MagisterVerbatim.LegalFiles') {
    $stream=$assembly.GetManifestResourceStream($name)
    if ($null -eq $stream) { throw "Missing resource $name" }
    $hasher=[Security.Cryptography.SHA256]::Create()
    try { [Console]::WriteLine([BitConverter]::ToString($hasher.ComputeHash($stream)).Replace('-','').ToLowerInvariant()) }
    finally { $stream.Dispose(); $hasher.Dispose() }
}
'''
    powershell = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    result = subprocess.run([str(powershell), '-NoProfile', '-NonInteractive', '-Command', command],
                            env=dict(os.environ, MAGISTER_VERBATIM_CHECK_INSTALLER=str(installer.resolve())),
                            capture_output=True, text=True, check=True)
    return result.stdout.splitlines()


def check(archive=None, installer=None):
    paths = source_paths()
    problems = file_problems(paths)
    if problems:
        raise RuntimeError(str(problems))
    if archive:
        check_zip(archive, paths)
    if installer:
        legal = archive.parent / f'{PACKAGE_NAME}-{__version__}-licencje.zip'
        check_zip(legal, legal_paths())
        expected = [archive, installer, legal]
        sums = ''.join(checksum_line(path) for path in expected)
        if installer.with_suffix('.exe.sha256').read_text(encoding='ascii') != checksum_line(installer):
            raise ValueError(f'{installer.name}: SHA-256 mismatch')
        if (archive.parent / 'SHA256SUMS.txt').read_text(encoding='ascii') != sums:
            raise ValueError('SHA256SUMS.txt does not match the release files')
        if embedded_hashes(installer) != [sha256(archive), sha256(legal)]:
            raise ValueError('Installer resources do not match the source and legal archives')
    print(f'PASS installer source package: {len(paths)} files')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path, nargs='?')
    parser.add_argument('--installer', type=Path)
    arguments = parser.parse_args()
    if arguments.installer and arguments.archive is None:
        parser.error('--installer requires a source archive')
    check(arguments.archive, arguments.installer)
