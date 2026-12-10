"""Files shared by the installer source archive and the Windows build."""

import os
from pathlib import Path, PureWindowsPath

BRAND = 'resources/branding/v1'
APP_RESOURCES = (
    'README.md', 'README.en.md', 'CITATION.cff', 'BUILDING.md', 'CHANGELOG.md',
    'RELEASE_NOTES.md', 'SUPPORT.md', 'THIRD_PARTY.md', 'docs/MACOS.md',
    'docs/PRIVACY.md', 'docs/USER_GUIDE.md', 'fixtures/publication.wav',
    'resources/review.html', 'resources/review.js', 'resources/models.lock.json',
    'resources/backend.variant.json', f'{BRAND}/theme.qss',
    f'{BRAND}/icons/magister_verbatim.ico', f'{BRAND}/icons/magister_verbatim-app-32.png',
    f'{BRAND}/svg/magister_verbatim-mark-micro-navy.svg',
    f'{BRAND}/png/magister_verbatim-mark-h128.png',
)
LEGAL_DOCS = (
    'LICENSE', 'Licencja.txt', 'THIRD_PARTY.md', 'docs/DEPENDENCIES.md',
    'docs/BUNDLED_COMPONENTS.json', 'installer/DEPENDENCIES.txt',
)
LEGAL_REGISTRIES = (
    'resources/windows-dependencies.lock.json', 'resources/windows-wheel-licenses.json',
)
ARTIFACT_SCHEMA = 'contracts/artifact.schema.json'
SOURCE_NOTICES_ARCHIVE = 'source-notices.zip'


def runtime_paths(root):
    return [root / name for name in (
        *APP_RESOURCES, *LEGAL_REGISTRIES, ARTIFACT_SCHEMA, 'fixtures/selftest.wav',
        'resources/faster-whisper-audio-original.py.txt', 'resources/dependency.patch.json',
    )]


def windows_file_path(path):
    """Use the Win32 extended namespace for Python file operations."""
    absolute = os.path.abspath(path)
    if absolute.startswith('\\\\?\\'):
        return Path(absolute)
    if absolute.startswith('\\\\'):
        return Path('\\\\?\\UNC\\' + absolute[2:])
    return Path('\\\\?\\' + absolute)


def is_wheel_notice(relative):
    parts = relative.parts
    return (
        bool(parts) and parts[0].lower().endswith('.dist-info')
        and any(marker in part.lower() for part in parts[1:] for marker in ('license', 'copying', 'notice'))
    )


def without_archived_wheel_notices(datas):
    # Apply to Analysis.datas. PyInstaller can add metadata through hooks and
    # implicit discovery even when the spec provides its own metadata entries.
    return [entry for entry in datas if not is_wheel_notice(PureWindowsPath(entry[0]))]


def is_source_notice(relative):
    # The source tree stores upstream wheel notice trees in <component>/licenses.
    return relative.parts[1:2] == ('licenses',)
