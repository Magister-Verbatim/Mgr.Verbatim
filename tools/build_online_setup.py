"""Export the public source archive and optionally build the online launcher."""

import argparse
import hashlib
import json
from pathlib import Path
import os
import shutil
import subprocess
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo
from package_files import APP_RESOURCES, ARTIFACT_SCHEMA, BRAND, LEGAL_DOCS, LEGAL_REGISTRIES

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from magister_verbatim import APP_NAME, PACKAGE_NAME, __version__
from update_public_dependencies import CATALOG, catalog

ROOT_FILES = (
    *APP_RESOURCES, *LEGAL_DOCS, *LEGAL_REGISTRIES, ARTIFACT_SCHEMA,
    'README.txt', 'docs/ARCHITECTURE.md',
    'MagisterVerbatim.spec', 'app_main.py', 'app_prepare.py', 'app_worker.py',
    'installer/OnlineSetup.cs', 'installer/OnlineSetup.manifest', 'installer/InstallationWorkspace.cs',
    'installer/prepare_windows.ps1', 'installer/maintenance_msi.ps1', 'installer/cleanup.ps1',
    'installer/FirewallAction.cs', 'installer/firewall.ps1', 'installer/msi_bootstrap.js',
    'tools/build_online_setup.py', 'tools/package_files.py', 'tools/prepare_windows.py',
    'tools/build_release.py', 'tools/build_test_msi.py', 'tools/validate_msi_ui.py',
    'tools/update_public_dependencies.py', 'tools/patch_decoder_dependency.py',
    'tools/trusted_gui.py', 'tools/generate_fixture.ps1', 'tools/verify_release_code.py',
    'tools/build_macos.py',
    'packaging/macos/requirements.txt', 'packaging/macos/requirements.lock.txt',
    'packaging/macos/requirements.hashes.json', 'tools/macos_wheel_lock.py', 'tools/build_sbom.py',
    'tools/build_macos_installer.py', 'packaging/macos/installer.m',
    'packaging/macos/install.sh', 'packaging/macos/launcher.c', 'packaging/macos/Diagnostyka-macOS.sh',
    'tools/prune_runtime.py', 'packaging/macos/THIRD-PARTY.txt', 'fixtures/README.md',
)


def source_paths():
    paths = [ROOT / name for name in ROOT_FILES]
    for pattern in ('magister_verbatim/*.py', 'resources/licenses/**/*', 'contracts/*.json', 'tools/check_*.py'):
        paths.extend(path for path in ROOT.glob(pattern) if path.is_file())
    return sorted(set(paths))


def legal_paths():
    legal_files = {*LEGAL_DOCS, *LEGAL_REGISTRIES, 'resources/models.lock.json'}
    return [path for path in source_paths()
            if (name := path.relative_to(ROOT).as_posix()) in legal_files or name.startswith('resources/licenses/')]


TEXT_SUFFIXES = {'.py', '.c', '.cs', '.ps1', '.sh', '.m', '.js', '.html', '.json', '.md', '.txt',
                 '.in', '.cff', '.yml', '.yaml', '.manifest', '.svg', '.qss', '.bsd', '.mpl2', '.external', '.spec'}


def source_bytes(path):
    """Public text uses LF; Windows PowerShell files retain their UTF-8 BOM."""
    data = path.read_bytes()
    if path.suffix.lower() in {'.png', '.ico'} or b'\0' in data:
        return data
    if path.suffix.lower() in TEXT_SUFFIXES or not path.suffix or path.name in {'LICENSE', '.gitignore', '.gitattributes'}:
        try:
            return path.read_text(encoding='utf-8-sig').encode('utf-8-sig' if path.suffix == '.ps1' else 'utf-8')
        except UnicodeDecodeError:
            # Preserve third-party character encodings, normalizing CRLF only.
            return data.replace(b'\r\n', b'\n')
    return data


def write_zip(archive, paths):
    with ZipFile(archive, 'w') as bundle:
        for path in paths:
            # Fixed ZIP timestamps make the source and notices reproducible.
            entry = ZipInfo(path.relative_to(ROOT).as_posix())
            entry.create_system = 3
            entry.external_attr = (0o100755 if path.suffix == '.sh' else 0o100644) << 16
            bundle.writestr(entry, source_bytes(path), compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(archive) as bundle:
        if damaged := bundle.testzip():
            raise RuntimeError(f'Invalid ZIP member: {damaged}')


def write_checksum(path):
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    line = f'{digest}  {path.name}\n'
    path.with_suffix(path.suffix + '.sha256').write_text(line, encoding='ascii')
    return line


def setup_catalogs(folder):
    resources = ROOT / 'resources'
    lock = json.loads((resources / 'windows-dependencies.lock.json').read_text(encoding='utf-8'))
    cache_files = [lock['python']['file'], 'vc_redist.x64.exe']
    all_wheels = lock['wheels'] + lock['cpu_wheels']
    cache_files.extend(row['file'] for row in lock['native'] + all_wheels)
    if any(Path(name).name != name or '/' in name or '\\' in name for name in cache_files):
        raise ValueError('Invalid locked cache filename')
    (folder / 'cache-files.txt').write_text('\n'.join(sorted(set(cache_files))) + '\n', encoding='utf-8')
    wheels = json.loads((resources / 'windows-wheel-licenses.json').read_text(encoding='utf-8'))
    if set(wheels) != {entry['file'] for entry in all_wheels}:
        raise ValueError('Update windows-wheel-licenses.json for the current dependency lock')
    if CATALOG.read_text(encoding='utf-8') != catalog():
        raise ValueError('Refresh docs/DEPENDENCIES.md before building the installer')
    license_text = (ROOT / 'Licencja.txt').read_text(encoding='utf-8')
    polish, separator, english = license_text.partition('\n----- English -----\n')
    canonical = (ROOT / 'LICENSE').read_text(encoding='utf-8').strip()
    copyright_notice = 'Copyright (c) 2026 Piotr Lewulis'
    if not separator or canonical not in english or copyright_notice not in polish:
        raise ValueError('Licencja.txt must include both languages and the complete standard MIT text')
    (folder / 'license-pl.txt').write_text(polish.strip() + '\n', encoding='utf-8')
    (folder / 'license-en.txt').write_text(english.strip() + '\n', encoding='utf-8')
    (folder / 'components.txt').write_bytes(source_bytes(ROOT / 'installer/DEPENDENCIES.txt'))
    write_zip(folder / 'licenses.zip', legal_paths())

    models = json.loads((resources / 'models.lock.json').read_text(encoding='utf-8'))['models']
    attributions = json.loads((resources / 'licenses/models/ATTRIBUTIONS.json').read_text(encoding='utf-8'))
    lines = [
        'Po instalacji pobierz wybrane modele w osobnym kreatorze. Każdy model ma własne warunki korzystania.',
        'Community-1 wymaga osobnej akceptacji warunków dostępu na Hugging Face i tokena odczytu. Możesz transkrybować i poprawiać tekst ręcznie bez instalowania modelu redakcji.',
        'Regulamin SpeakLeash dla Bielika zezwala na pracę z modelem osobom pełnoletnim i zabrania użycia go z danymi osobowymi, również lokalnie. Wybierz transkrypcję bez LLM, jeśli w treści wywiadu pojawiają się dane identyfikacyjne.\nhttps://www.bielik.ai/regulamin/',
    ]
    for heading, role in (('Rozpoznawanie mowy', 'asr'), ('Rozpoznawanie mówców', 'diarization'), ('Redakcja tekstu', 'llm')):
        lines.append(heading)
        for key, model in models.items():
            if model['role'] == role:
                info = attributions[key]
                urls = dict.fromkeys((info['download_repository'], info['source']))
                lines.append(f"{model['label']} · {info['license']}\n{info['authors']}\n" + '\n'.join(urls))
    (folder / 'models.txt').write_text('\n\n'.join(lines), encoding='utf-8')


def catalog_resources(folder):
    return [f'/resource:{folder / filename},MagisterVerbatim.{resource}' for filename, resource in (
        ('license-pl.txt', 'License'), ('license-en.txt', 'LicenseEnglish'),
        ('components.txt', 'Notices'), ('licenses.zip', 'LegalFiles'),
        ('models.txt', 'Models'), ('cache-files.txt', 'CacheFiles'),
    )]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('output', type=Path)
    parser.add_argument('--source-only', action='store_true')
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    stem = f'{PACKAGE_NAME}-{__version__}'
    readme = (ROOT / 'README.txt').read_text(encoding='utf-8-sig')
    if readme.splitlines()[0] != f'{APP_NAME} {__version__}':
        raise ValueError('README.txt must identify the version being built')
    with TemporaryDirectory(dir=output) as temp:
        temporary = Path(temp)
        archive = temporary / f'{stem}-source.zip'
        write_zip(archive, source_paths())
        sums = write_checksum(archive)
        if not args.source_only:
            sums += build_launcher(temporary, archive, stem)
            (temporary / 'SHA256SUMS.txt').write_text(sums, encoding='ascii')
        files = sorted(temporary.iterdir(), key=lambda path: (path.name == 'SHA256SUMS.txt', path.name))
        for path in files:
            if path.name == 'SHA256SUMS.txt' or path.name.startswith(stem + '-'):
                # A Windows temporary directory gives its children a private ACL.
                # Stage copies in the output directory so release files inherit its ACL.
                with NamedTemporaryFile(dir=output, delete=False) as stream:
                    staged = Path(stream.name)
                    try:
                        with path.open('rb') as source:
                            shutil.copyfileobj(source, stream)
                    except BaseException:
                        stream.close()
                        staged.unlink()
                        raise
                try:
                    staged.replace(output / path.name)
                finally:
                    staged.unlink(missing_ok=True)
                print(output / path.name, flush=True)


def build_launcher(temporary, archive, stem):
    compiler = Path(os.environ['SystemRoot']) / 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    executable = temporary / f'{stem}-Setup-x64.exe'
    setup_catalogs(temporary)
    subprocess.run([
        str(compiler), '/nologo', '/target:winexe', '/platform:x64', '/codepage:65001',
        '/reference:System.Windows.Forms.dll', '/reference:System.Drawing.dll',
        '/reference:System.IO.Compression.dll', f'/out:{executable}',
        f'/win32manifest:{ROOT / "installer/OnlineSetup.manifest"}',
        f'/win32icon:{ROOT / BRAND / "icons/magister_verbatim.ico"}',
        f'/resource:{archive},MagisterVerbatim.Source',
        *catalog_resources(temporary),
        f'/resource:{ROOT / BRAND / "png/magister_verbatim-mark-h128.png"},MagisterVerbatim.Mark',
        str(ROOT / 'installer/OnlineSetup.cs'),
        str(ROOT / 'installer/InstallationWorkspace.cs'),
    ], check=True)
    legal = temporary / f'{stem}-licencje.zip'
    (temporary / 'licenses.zip').replace(legal)
    return write_checksum(executable) + write_checksum(legal)


if __name__ == '__main__':
    main()
