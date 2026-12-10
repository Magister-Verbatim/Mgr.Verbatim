"""Filter unused Qt components and sample data from the installed application."""
import os
from pathlib import Path
import shutil
import sys
import sysconfig
from zipfile import ZipFile

UNUSED_QT = (
    'qtcanvaspainter', 'qtcharts', 'qtcoap', 'qtdatavisualization', 'qtgraphs',
    'qtgrpc', 'qthttpserver', 'qtlottie', 'qtmqtt', 'qtnetworkauth', 'qtpdf',
    'qtquick3d', 'qtquicktimeline',
    'libqpdf', 'qtwebengine', 'virtualkeyboard',
)
UNUSED_SAMPLES = (
    'matplotlib/mpl-data/sample_data', 'matplotlib/mpl-data/fonts/afm',
    'pyannote/audio/sample', 'sklearn/datasets/images',
)
QT_FFMPEG_LIBRARIES = (
    'libavcodec.61.dylib', 'libavformat.61.dylib', 'libavutil.59.dylib',
    'libswresample.5.dylib', 'libswscale.8.dylib',
)


def unused_qt(path):
    return any(name in str(path).lower() for name in UNUSED_QT)


def unused_sample(path):
    path = str(path).replace('\\', '/')
    return any(path == item or path.startswith(item + '/') for item in UNUSED_SAMPLES)


def replace_qt_ffmpeg(wheel):
    libraries = Path(sysconfig.get_path('purelib')) / 'PySide6/Qt/lib'
    with ZipFile(wheel) as archive:
        for name in QT_FFMPEG_LIBRARIES:
            target = libraries / name
            if not target.is_file():
                raise FileNotFoundError(target)
            # Keep both slices so installation needs no developer tools.
            binary = archive.read(f'PySide6/Qt/lib/{name}')
            # Some wheels provide both ABI and full-version names for the same library.
            family = name.split('.')[0]
            for original in libraries.glob(f'{family}.*.dylib'):
                original.write_bytes(binary)


def main():
    replace_qt_ffmpeg(Path(sys.argv[1]))
    packages = Path(sysconfig.get_path('purelib'))
    for relative in UNUSED_SAMPLES:
        path = packages / relative
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
    for directory, folders, files in os.walk(packages / 'PySide6'):
        for name in folders[:]:
            if unused_qt(name):
                path = Path(directory) / name
                if path.is_symlink():
                    path.unlink()
                else:
                    shutil.rmtree(path)
                folders.remove(name)
        for name in files:
            if unused_qt(name):
                (Path(directory) / name).unlink()


if __name__ == '__main__':
    main()
