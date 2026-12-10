"""Build a standalone application, notices and Windows installer; bulk models download separately."""

import argparse
import csv
import importlib.metadata as metadata
from io import StringIO
import json
import pathlib
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from magister_verbatim import PACKAGE_NAME, __version__
from tools.package_files import SOURCE_NOTICES_ARCHIVE, is_source_notice, is_wheel_notice, windows_file_path
WORK=ROOT.parent/'work'/'magister-verbatim-build'
DIST=ROOT.parent/'dist'/(PACKAGE_NAME+'-'+__version__)

def archive_wheel_notices(distribution, target):
    wheel_root = windows_file_path(distribution.locate_file(''))
    # importlib.metadata.files may filter out paths that fail a legacy exists() check.
    records = csv.reader(StringIO(distribution.read_text('RECORD') or ''))
    paths = {pathlib.PurePosixPath(row[0]) for row in records if row}
    wheel_notices = sorted(
        path for path in paths
        if is_wheel_notice(path) and '..' not in path.parts
    )
    if not wheel_notices:
        return
    target.parent.mkdir(exist_ok=True)
    # Keep upstream notice paths inside the archive, away from MSI path limits.
    with ZipFile(target, 'w', ZIP_DEFLATED) as archive:
        for path in wheel_notices:
            archive.write(wheel_root / path, path.as_posix())


def copy_source_notices(source, target):
    source = windows_file_path(source)

    def archived_entries(directory, names):
        relative = pathlib.Path(directory).relative_to(source)
        return [name for name in names if is_source_notice(relative / name)]

    shutil.copytree(source, target, ignore=archived_entries)
    for folder in sorted(source.glob('*/licenses')):
        if folder.is_dir():
            with ZipFile(target / folder.parent.name / SOURCE_NOTICES_ARCHIVE, 'w', ZIP_DEFLATED) as archive:
                for path in sorted(folder.rglob('*')):
                    if path.is_file():
                        archive.write(path, path.relative_to(folder.parent).as_posix())


def notices(target):
    copy_source_notices(ROOT/'resources/licenses', target)
    shutil.copy2(pathlib.Path(sys.base_prefix)/'LICENSE.txt',target/'CPython-3.12-LICENSE.txt')
    import soundfile
    snd=target/'libsndfile';snd.mkdir(exist_ok=True)
    shutil.copy2(pathlib.Path(soundfile.__file__).parent/'_soundfile_data/COPYING',snd/'COPYING')
    (snd/'SOURCE.txt').write_text('Bundled libsndfile '+soundfile.__libsndfile_version__+'; LGPL 2.1 or later.\nCorresponding upstream source and build instructions:\nhttps://github.com/libsndfile/libsndfile/tree/'+soundfile.__libsndfile_version__+'\nSoundFile wheel build scripts: https://github.com/bastibe/python-soundfile/tree/0.13.1\n',encoding='utf8')
    rows=[]
    for distribution in sorted(metadata.distributions(), key=lambda item: item.metadata['Name'].lower()):
        name = distribution.metadata['Name']
        if name.lower() in ('av', 'torchcodec'):
            continue
        documented = target / name
        archive_wheel_notices(distribution, documented / 'wheel-notices.zip')
        files = sorted(path.relative_to(target).as_posix() for path in documented.rglob('*') if path.is_file())
        rows.append({
            'name': name,
            'version': distribution.version,
            'license': distribution.metadata.get('License-Expression') or distribution.metadata.get('License', 'See package notices'),
            'files': files,
        })
    (target/'components.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')

def build_application(cpu_only=False):
    DIST.mkdir(parents=True,exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable,str(ROOT/'tools/patch_decoder_dependency.py')],check=True)
    with TemporaryDirectory(dir=WORK) as temporary:
        licenses = pathlib.Path(temporary) / 'licenses'
        notices(licenses)
        subprocess.run([
            sys.executable, '-m', 'PyInstaller', '--noconfirm', '--distpath', str(DIST),
            '--workpath', str(WORK/'pyinstaller'), str(ROOT/'MagisterVerbatim.spec'), '--', str(licenses),
            *(['--cpu-only'] if cpu_only else []),
        ], cwd=ROOT, check=True)
    app=DIST/'application'
    engines=['llama-cpu','ffmpeg'] if cpu_only else ['llama-cpu','llama-cuda','ffmpeg']
    if cpu_only:
        (app/'cpu-only').touch()
    print(f'MAGISTER_VERBATIM_SETUP|application-copy|0|{len(engines)}',flush=True)
    for count,folder in enumerate(engines,1):
        dst=app/folder;dst.mkdir(exist_ok=True)
        # Only inference runtime, server and licenses; omit unrelated download tools.
        for src in (ROOT/'vendor'/folder).iterdir():
            if src.is_file() and (src.suffix.lower() in ('.dll',) or src.name in ('llama-server.exe','ffmpeg.exe','ffprobe.exe') or any(x in src.name.lower() for x in ('license','copying','notice'))):shutil.copy2(src,dst/src.name)
        print(f'MAGISTER_VERBATIM_SETUP|application-copy|{count}|{len(engines)}',flush=True)
    subprocess.run([sys.executable,str(ROOT/'tools/trusted_gui.py')],check=True)
    subprocess.run([sys.executable, str(ROOT/'tools/verify_release_code.py')], check=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--application-only', action='store_true')
    parser.add_argument('--cpu-only', action='store_true')
    args = parser.parse_args()
    build_application(args.cpu_only)
    if not args.application_only:
        variant = ['--cpu-only'] if args.cpu_only else []
        subprocess.run([sys.executable, str(ROOT/'tools/build_test_msi.py'), '--local-build', *variant], check=True)
