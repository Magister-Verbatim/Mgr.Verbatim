# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
from importlib.metadata import distribution
import sys
from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata
root=Path(SPECPATH)
sys.path.insert(0, str(root/'tools'))
from package_files import runtime_paths, without_archived_wheel_notices
from prune_runtime import unused_qt, unused_sample

license_dir = Path(sys.argv[1])
cpu_only = '--cpu-only' in sys.argv[2:]
for name in ('torch', 'torchaudio'):
    variant = distribution(name).version.partition('+')[2]
    if not (variant == 'cpu' if cpu_only else variant.startswith('cu') and variant[2:].isdigit()):
        raise ValueError(f'{name} has the wrong compute variant for this build: {variant}')
datas = [(str(license_dir), 'resources/licenses')]
datas += [(str(path), path.parent.relative_to(root).as_posix()) for path in runtime_paths(root)]
for name in ['pyannote.audio','faster_whisper','lightning_fabric','pytorch_lightning','speechbrain','torchmetrics','asteroid_filterbanks','transformers']:
    datas+=collect_data_files(name)

for name in ['pyannote.audio','pyannote.core','pyannote.database','pyannote.metrics','pyannote.pipeline','faster-whisper','ctranslate2','torch','torchaudio','speechbrain','lightning','torchmetrics','transformers','tokenizers','safetensors','huggingface-hub']:
    try:datas+=copy_metadata(name)
    except Exception:pass
hidden=collect_submodules('magister_verbatim')+collect_submodules('pyannote.audio')+['scipy.special._ufuncs_cxx','scipy.linalg.cython_blas','scipy.linalg.cython_lapack']
hidden+=collect_submodules('transformers.models.wav2vec2')
hidden+=['PySide6.QtMultimedia']
cuda12_libraries = []
if not cpu_only:
    cuda12 = distribution('nvidia-cublas-cu12')
    cuda12_libraries = [
        (str(cuda12.locate_file(file)), 'nvidia/cublas/bin')
        for file in cuda12.files
        if file.name in ('cublas64_12.dll', 'cublasLt64_12.dll')
    ]
    assert len(cuda12_libraries) == 2, 'Incomplete CUDA 12 libraries for CTranslate2'
a=Analysis([str(root/'app_main.py')],pathex=[str(root)],binaries=cuda12_libraries,datas=datas,hiddenimports=hidden,
    excludes=['av','torchcodec','tkinter','matplotlib.tests','pytest','IPython','jupyter','notebook','triton','tensorboard','torchaudio.prototype','PySide6.QtWebEngineCore','PySide6.QtWebEngineWidgets','PySide6.QtQml','PySide6.QtQuick'],noarchive=False)
# Qt on Windows 11 imports the system ICU forwarding DLL. A developer PATH
# containing Poppler can otherwise inject an incompatible ICU with the same
# filename. Windows API-set forwarding DLLs must also remain system-provided.
a.binaries = [entry for entry in a.binaries if not (
    unused_qt(entry[0])
    or Path(entry[0]).name.lower().startswith(('api-ms-win-', 'ext-ms-win-'))
    or Path(entry[0]).name.lower() in ('icuuc.dll', 'icuin.dll', 'icuio.dll', 'icudt78.dll')
)]
a.datas = [entry for entry in without_archived_wheel_notices(a.datas)
    if not unused_sample(entry[0]) and not unused_qt(entry[0])]
pyz=PYZ(a.pure)
gui=EXE(pyz,a.scripts,[],exclude_binaries=True,name='MagisterVerbatim',console=False,disable_windowed_traceback=True)
worker=EXE(pyz,a.scripts,[],exclude_binaries=True,name='MagisterVerbatim-Worker',console=True)
prepare=EXE(pyz,a.scripts,[],exclude_binaries=True,name='MagisterVerbatim-Prepare',console=False,disable_windowed_traceback=True)
coll=COLLECT(gui,worker,prepare,a.binaries,a.datas,strip=False,upx=False,name='application')
