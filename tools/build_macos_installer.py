"""Build the online installer for Apple Silicon."""
import hashlib
from pathlib import Path
import plistlib
from shlex import quote
import shutil
import sys

from build_macos import ROOT, check_minimum_os, run
from macos_wheel_lock import runtime_wheels
from package_files import APP_RESOURCES, ARTIFACT_SCHEMA

sys.path.insert(0, str(ROOT))
from magister_verbatim import PACKAGE_NAME, __version__

MAC = ROOT / 'packaging/macos'
PYTHON_URL = ('https://github.com/astral-sh/python-build-standalone/releases/download/20261026/'
              'cpython-3.12.16%2B20261026-aarch64-apple-darwin-install_only.tar.gz')
PYTHON_SHA256 = 'fbf4afef53c2a6b72bb741bc06d5671a9dfaf87bd84e5aa73ac9b3d0d589f14e'
FFMPEG_CLI_URL = ('https://github.com/jellyfin/jellyfin-ffmpeg/releases/download/v8.1.3-2/'
                  'jellyfin-ffmpeg_8.1.3-2_portable_macarm64-gpl.tar.xz')
FFMPEG_CLI_SHA256 = 'd898cc819e7c4e9219d6410ddbdaada0838f14bec6ff89e283639915394cb43f'
QT_FFMPEG_WHEEL = ('https://files.pythonhosted.org/packages/0b/4c/'
                   '5a1a8e0ad9171da89070a492b0217296203078475fb4c9ba2145f0e44b7f/'
                   'pyside6_addons-6.11.3-cp310-abi3-macosx_13_0_universal2.whl')
QT_FFMPEG_WHEEL_SHA256 = 'a9af3d2719578f2bb8899098754183d5bee9c8d707b777aac98e10f2e9e55002'


def make_template(template, icon):
    contents = template / 'Contents'
    executable = contents / 'MacOS' / 'MagisterVerbatim'
    executable.parent.mkdir(parents=True)
    resources = contents / 'Resources'
    resources.mkdir()
    run('clang', '-arch', 'arm64', '-mmacosx-version-min=14.0', '-O2',
        MAC / 'launcher.c', '-o', executable)
    shutil.copy2(icon, resources / 'MagisterVerbatim.icns')
    with (contents / 'Info.plist').open('wb') as stream:
        plistlib.dump({'CFBundlePackageType': 'APPL', 'CFBundleIdentifier': 'org.magisterverbatim.app',
                       'CFBundleName': 'Magister Verbatim', 'CFBundleExecutable': executable.name,
                       'CFBundleIconFile': 'MagisterVerbatim.icns', 'CFBundleVersion': __version__,
                       'CFBundleShortVersionString': __version__, 'LSMinimumSystemVersion': '14.0',
                       'NSHighResolutionCapable': True}, stream)

    files = [*APP_RESOURCES, ARTIFACT_SCHEMA, 'LICENSE', 'app_main.py', 'app_prepare.py',
             'app_worker.py', 'tools/patch_decoder_dependency.py']
    files += [file.relative_to(ROOT) for file in (ROOT / 'magister_verbatim').glob('*.py')]
    for name in files:
        target = resources / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, target)


def main():
    work, report, output = (Path(arg).resolve() for arg in sys.argv[1:])
    native = work / 'native'
    output.mkdir()
    stem = f'{PACKAGE_NAME}-{__version__}-macOS-arm64'
    stage = work / 'online-disk'
    stage.mkdir()
    app = stage / 'Install Magister Verbatim.app'
    executable = app / 'Contents/MacOS/InstallMagisterVerbatim'
    executable.parent.mkdir(parents=True)
    run('clang', '-arch', 'arm64', '-mmacosx-version-min=14.0', '-fobjc-arc', '-O2',
        MAC / 'installer.m', '-framework', 'AppKit', '-framework', 'Foundation', '-o', executable)
    resources = app / 'Contents/Resources'
    resources.mkdir()
    icon = native / 'MagisterVerbatim.icns'
    shutil.copy2(icon, resources / icon.name)
    with (app / 'Contents/Info.plist').open('wb') as stream:
        plistlib.dump({'CFBundlePackageType': 'APPL', 'CFBundleIdentifier': 'org.magisterverbatim.installer',
                       'CFBundleName': 'Install Magister Verbatim', 'CFBundleExecutable': executable.name,
                       'CFBundleIconFile': icon.name, 'CFBundleVersion': __version__,
                       'CFBundleShortVersionString': __version__, 'LSMinimumSystemVersion': '14.0',
                       'NSHighResolutionCapable': True}, stream)
    shutil.copy2(MAC / 'install.sh', resources)
    shutil.copy2(ROOT / 'tools/prune_runtime.py', resources)
    (resources / 'runtime-wheels.txt').write_text(runtime_wheels(report), encoding='ascii')
    settings = {
        'PYTHON_URL': PYTHON_URL,
        'PYTHON_SHA256': PYTHON_SHA256,
        'FFMPEG_CLI_URL': FFMPEG_CLI_URL,
        'FFMPEG_CLI_SHA256': FFMPEG_CLI_SHA256,
        'QT_FFMPEG_WHEEL': QT_FFMPEG_WHEEL,
        'QT_FFMPEG_WHEEL_SHA256': QT_FFMPEG_WHEEL_SHA256,
    }
    (resources / 'downloads.sh').write_text(
        ''.join(f'{key}={quote(value)}\n' for key, value in settings.items()), encoding='ascii')
    template = resources / 'AppTemplate'
    make_template(template, icon)
    data = template / 'Contents/Resources'
    shutil.copytree(native / 'llama', data / 'llama')
    (data / 'fixtures').mkdir(exist_ok=True)
    shutil.copy2(native / 'selftest.wav', data / 'fixtures/selftest.wav')
    notices = data / 'resources/licenses'
    shutil.copytree(native / 'notices', notices)
    for name in ('models', 'silero-vad'):
        shutil.copytree(ROOT / 'resources/licenses' / name, notices / name)
    run('codesign', '--force', '--deep', '--sign', '-', app)
    run('codesign', '--verify', '--deep', '--strict', app)
    check_minimum_os(app)
    for name, source in (
        ('README-macOS.md', ROOT / 'docs/MACOS.md'),
        ('THIRD-PARTY-macOS.txt', MAC / 'THIRD-PARTY.txt'),
        ('Diagnostyka-macOS.sh', MAC / 'Diagnostyka-macOS.sh'),
    ):
        shutil.copy2(source, stage / name)
        shutil.copy2(source, output / name)
    shutil.copy2(MAC / 'requirements.lock.txt', output / 'PYTHON-VERSIONS.txt')
    image = output / (stem + '-Setup.dmg')
    run('hdiutil', 'create', '-srcfolder', stage, '-volname', 'Instalacja Magister Verbatim',
        '-fs', 'HFS+', '-format', 'UDZO', image)
    sums = []
    for path in sorted(output.iterdir()):
        with path.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        sums.append(f'{digest}  {path.name}\n')
    (output / 'SHA256SUMS-macOS.txt').write_text(''.join(sums), encoding='ascii')
    print(image)


if __name__ == '__main__':
    main()
