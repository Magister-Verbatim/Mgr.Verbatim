#!/usr/bin/env python3
"""Prepare native installer assets on Apple Silicon."""
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import wave

ROOT = Path(__file__).resolve().parents[1]
MINIMUM_OS = (14, 0)
LLAMA_TAG = 'b11815'
LLAMA_COMMIT = '7170cad4d02f7907517613931840cbb2367399a3'
JOBS = str(min(8, os.cpu_count() or 2))


def run(*args, cwd=ROOT, **kwargs):
    return subprocess.run(list(map(str, args)), cwd=cwd, check=True, **kwargs)


def runtime_notices(native):
    notices = native / 'notices'
    qt = notices / 'Qt'
    qt.mkdir()
    for name in ('LGPL-3.0-only.txt', 'GPL-3.0-only.txt'):
        shutil.copy2(ROOT / 'resources/licenses/Qt' / name, qt)
    ffmpeg_license = ROOT / 'resources/licenses/QtMultimedia-6.12.1/src/3rdparty/ffmpeg/LICENSE.LGPL-2.1-or-later.txt'
    shutil.copy2(ffmpeg_license, qt)
    shutil.copytree(ROOT / 'resources/licenses/libsndfile', notices / 'libsndfile')
    shutil.copy2(ROOT / 'packaging/macos/THIRD-PARTY.txt', notices / 'THIRD-PARTY-macOS.txt')


def llama(work, native):
    source = work / 'llama.cpp'
    run('git', 'clone', '--depth=1', '--branch', LLAMA_TAG,
        'https://github.com/ggml-org/llama.cpp.git', source)
    current = run('git', 'rev-parse', 'HEAD', cwd=source, capture_output=True, text=True)
    if current.stdout.strip() != LLAMA_COMMIT:
        raise ValueError('Unexpected llama.cpp commit')
    build = work / 'llama-build'
    run('cmake', '-S', source, '-B', build, '-DCMAKE_BUILD_TYPE=Release',
        '-DCMAKE_OSX_ARCHITECTURES=arm64', '-DCMAKE_OSX_DEPLOYMENT_TARGET=14.0',
        '-DBUILD_SHARED_LIBS=OFF', '-DGGML_NATIVE=OFF', '-DGGML_OPENMP=OFF',
        '-DGGML_METAL=ON', '-DGGML_METAL_EMBED_LIBRARY=ON', '-DGGML_METAL_MACOSX_VERSION_MIN=14.0',
        '-DLLAMA_BUILD_SERVER=ON', '-DLLAMA_BUILD_EXAMPLES=OFF', '-DLLAMA_BUILD_TESTS=OFF',
        # Magister Verbatim uses the server API with --no-webui.
        '-DLLAMA_BUILD_UI=OFF', '-DLLAMA_USE_PREBUILT_UI=OFF',
        # The private Unix socket uses plain HTTP.
        '-DLLAMA_CURL=OFF', '-DLLAMA_OPENSSL=OFF')
    run('cmake', '--build', build, '--parallel', JOBS, '--target', 'llama-server')
    shutil.copy2(build / 'bin' / 'llama-server', native / 'llama')
    notices = native / 'notices' / 'llama.cpp'
    notices.mkdir()
    shutil.copy2(source / 'LICENSE', notices)
    (notices / 'SOURCE.txt').write_text(
        f'https://github.com/ggml-org/llama.cpp/tree/{LLAMA_COMMIT}\n', encoding='utf-8')


def fixture(work, native):
    speech = (
        ('pl+f3', 'Dzień dobry. Rozmawiamy o pracy zawodowej. Jak długo pracuje pan w tym zawodzie?'),
        ('pl+m3', 'Pracuję od piętnastu lat. To było w maju, nie, właściwie w czerwcu. Chyba był to dobry wybór.'),
        ('pl+f3', 'Czy chciałby pan coś dodać? Na przykład krótko opowiedzieć o swoim doświadczeniu?'),
        ('pl+m3', 'Tak. Nie wszystko było łatwe, ale jestem zadowolony. To moja odpowiedź. Dziękuję za rozmowę.'),
    )
    with wave.open(str(native / 'selftest.wav'), 'wb') as recording:
        recording.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
        for index, (voice, sentence) in enumerate(speech):
            sample = work / f'voice{index}.wav'
            converted = work / f'voice{index}-16k.wav'
            run('espeak-ng', '-v', voice, '-s', '135', '-w', sample, sentence)
            run('/usr/bin/afconvert', '-f', 'WAVE', '-d', 'LEI16@16000', '-c', '1', sample, converted)
            with wave.open(str(converted), 'rb') as voice_file:
                if voice_file.getparams()[:3] != (1, 2, 16000):
                    raise ValueError(f'Unexpected synthetic audio format: {converted.name}')
                frames = voice_file.readframes(voice_file.getnframes())
            # Keep utterances apart for the partial-review check.
            recording.writeframes(frames + bytes(4 * 16000 * 2))


def app_icon(work, native):
    source = ROOT / 'resources/branding/v1/png/magister_verbatim-mark-h128.png'
    icons = work / 'MagisterVerbatim.iconset'
    icons.mkdir()
    for size in (16, 32, 128, 256, 512):
        for suffix, px in (('', size), ('@2x', 2 * size)):
            run('sips', '-z', px, px, source, '--out', icons / f'icon_{size}x{size}{suffix}.png',
                stdout=subprocess.DEVNULL)
    run('iconutil', '-c', 'icns', icons, '-o', native / 'MagisterVerbatim.icns')


def check_minimum_os(bundle):
    signature = {bytes.fromhex(value) for value in ('cffaedfe', 'feedfacf', 'cafebabe', 'cafebabf')}
    problems = []
    for file in sorted(bundle.rglob('*')):
        if not file.is_file() or file.is_symlink():
            continue
        with file.open('rb') as stream:
            if stream.read(4) not in signature:
                continue
        arches = run('lipo', '-archs', file, capture_output=True, text=True).stdout.split()
        if 'arm64' not in arches:
            problems.append(f'No arm64 code: {file.relative_to(bundle)}')
            continue
        commands = run('otool', '-arch', 'arm64', '-l', file, capture_output=True, text=True).stdout
        versions = re.findall(r'^\s*minos (\d+(?:\.\d+){0,2})\s*$', commands, flags=re.MULTILINE)
        versions += re.findall(r'cmd LC_VERSION_MIN_MACOSX\s+cmdsize \d+\s+version (\d+(?:\.\d+){0,2})', commands)
        if file.parent == bundle / 'Contents/MacOS' and not versions:
            problems.append(f'Missing macOS deployment target: {file.relative_to(bundle)}')
        for version in versions:
            parts = tuple(map(int, version.split('.')))
            if (parts + (0, 0))[:3] > (*MINIMUM_OS, 0):
                problems.append(f'Requires macOS {version}: {file.relative_to(bundle)}')
    if problems:
        raise ValueError('\n'.join(problems))


def main():
    if platform.system() != 'Darwin' or platform.machine() != 'arm64' or sys.version_info[:2] != (3, 12):
        raise SystemExit('Build on Apple Silicon with CPython 3.12.')
    if len(sys.argv) != 2:
        raise SystemExit('Usage: python tools/build_macos.py <empty-build-directory>')
    work = Path(sys.argv[1]).resolve()
    work.mkdir(parents=True, exist_ok=True)
    if any(work.iterdir()):
        raise SystemExit('Build directory must be empty.')
    os.environ['MACOSX_DEPLOYMENT_TARGET'] = '14.0'
    native = work / 'native'
    for folder in ('llama', 'notices'):
        (native / folder).mkdir(parents=True)
    runtime_notices(native)
    llama(work, native)
    fixture(work, native)
    app_icon(work, native)


if __name__ == '__main__':
    main()
