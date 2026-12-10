"""Exercise the locked-wheel install and PyInstaller build under legacy MAX_PATH."""

from importlib.metadata import PathDistribution
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from build_release import archive_wheel_notices, copy_source_notices
from package_files import SOURCE_NOTICES_ARCHIVE, windows_file_path
from prepare_windows import digest, install_wheels


def check_pyinstaller(work, site_packages, wheel_notice, deep):
    script = work / 'application.py'
    script.write_text(
        'from importlib.metadata import version\n'
        'import path_test\n'
        'assert path_test.MARKER == "wheel imports"\n'
        'assert version("path-test") == "1.0"\n', encoding='utf-8',
    )
    source_notice = work / 'LICENSE.txt'
    source_notice.write_text('Notice added by a PyInstaller hook.\n', encoding='utf-8')
    hooks = work / 'hooks'
    hooks.mkdir()
    directory = Path(deep).parent.as_posix()
    (hooks / 'hook-path_test.py').write_text(
        f'datas = [({str(source_notice)!r}, {directory!r})]\n', encoding='utf-8',
    )
    spec = work / 'application.spec'
    spec.write_text(f'''
import sys
from pathlib import PureWindowsPath
sys.path.insert(0, {str(Path(__file__).parent)!r})
sys.path.insert(0, {str(site_packages)!r})
from package_files import without_archived_wheel_notices

a = Analysis([{str(script)!r}], pathex=[{str(site_packages)!r}],
             hookspath=[{str(hooks)!r}],
             datas=[({str(wheel_notice)!r}, 'resources/licenses/path-test')])
assert any(PureWindowsPath(entry[0]) == PureWindowsPath({deep!r}) for entry in a.datas)
a.datas = without_archived_wheel_notices(a.datas)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='application')
COLLECT(exe, a.binaries, a.datas, name='application')
''', encoding='utf-8')
    dist = work / 'dist'
    subprocess.run([
        sys.executable, '-I', '-m', 'PyInstaller', '--noconfirm', '--distpath', str(dist),
        '--workpath', str(work / 'work'), str(spec),
    ], check=True)
    application = dist / 'application'
    internal = application / '_internal'
    assert not (internal / Path(deep).parts[0] / 'licenses').exists()
    assert (internal / 'resources/licenses/path-test/wheel-notices.zip').read_bytes() == wheel_notice.read_bytes()
    subprocess.run([str(application / 'application.exe')], check=True)


def check(work):
    info = 'path_test-1.0.dist-info'
    deep = f'{info}/licenses/{"kineto" * 18}/{"dynolog" * 16}/LICENSE.txt'
    licenses = {deep: 'Deep upstream license.\n', f'{info}/licenses/other/LICENSE.txt': 'Other license.\n'}
    wheel = work / 'path_test-1.0-py3-none-any.whl'
    entries = {
        'path_test/__init__.py': 'MARKER = "wheel imports"\n',
        f'{info}/METADATA': 'Metadata-Version: 2.4\nName: path-test\nVersion: 1.0\nLicense-Expression: MIT\n',
        f'{info}/WHEEL': 'Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n',
        **licenses,
    }
    entries[f'{info}/RECORD'] = ''.join(f'{name},,\n' for name in (*entries, f'{info}/RECORD'))
    with ZipFile(wheel, 'w') as archive:
        for name, content in entries.items():
            archive.writestr(name, content)
    requirements = work / 'verified-wheels.txt'
    requirements.write_text(f'{wheel.as_uri()} --hash=sha256:{digest(wheel)}\n', encoding='utf-8')

    environment = work / 'build-env'
    try:
        subprocess.run([sys.executable, '-I', '-m', 'venv', str(environment)], check=True)
        install_wheels(environment, requirements)
        subprocess.run([
            str(environment / 'Scripts/python.exe'), '-I', '-c',
            'import path_test; assert path_test.MARKER == "wheel imports"',
        ], check=True)

        site_packages = environment / 'Lib/site-packages'
        path = site_packages / deep
        assert len(str(path)) > 260, path
        try:
            path.stat()
        except OSError as error:
            assert error.winerror in {2, 3, 206}, error
        else:
            raise RuntimeError('Test requires the legacy Windows path limit')
        assert windows_file_path(path).read_bytes() == licenses[deep].encode()

        target = work / 'path-test' / 'wheel-notices.zip'
        archive_wheel_notices(PathDistribution(site_packages / info), target)
        with ZipFile(target) as archive:
            assert set(archive.namelist()) == set(licenses)
            for name, content in licenses.items():
                assert archive.read(name) == content.encode(), name

        tracked = environment / 'tracked-notices'
        member = deep.split('/', 1)[1]
        tracked_file = windows_file_path(tracked) / 'path-test' / member
        tracked_file.parent.mkdir(parents=True)
        tracked_file.write_bytes(b'Tracked copy of the upstream license.\n')
        destination = work / 'packaged-notices'
        copy_source_notices(tracked, destination)
        component = destination / 'path-test'
        assert not (component / 'licenses').exists()
        with ZipFile(component / SOURCE_NOTICES_ARCHIVE) as archive:
            assert archive.namelist() == [member]
            assert archive.read(member) == tracked_file.read_bytes()
        check_pyinstaller(work, site_packages, target, deep)
    finally:
        if environment.is_dir():
            shutil.rmtree(windows_file_path(environment))


if __name__ == '__main__':
    with TemporaryDirectory(prefix='mv wheel test ') as directory:
        check(Path(directory))
    print('PASS wheel install and PyInstaller packaging with the legacy Windows path limit')
