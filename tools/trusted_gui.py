"""Assemble the private CPython host used by the unprivileged GUI."""
import importlib._bootstrap_external as pyc,pathlib,shutil,sys
from PyInstaller.archive.readers import CArchiveReader
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from magister_verbatim import PACKAGE_NAME, __version__
APP=ROOT.parent/'dist'/(PACKAGE_NAME+'-'+__version__)/'application'
INTERNAL=APP/'_internal'

def assemble():
    archive=CArchiveReader(str(APP/'MagisterVerbatim-Worker.exe')).open_embedded_archive('PYZ.pyz')
    count=0
    for name,entry in archive.toc.items():
        kind=entry[0];parts=name.split('.')
        if kind==3:
            INTERNAL.joinpath(*parts).mkdir(parents=True,exist_ok=True);continue
        if kind not in (0,1):continue
        target=INTERNAL.joinpath(*parts,'__init__.pyc') if kind==1 else INTERNAL.joinpath(*parts).with_suffix('.pyc')
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(pyc._code_to_timestamp_pyc(archive.extract(name),mtime=0,source_size=0));count+=1
    runtime=pathlib.Path(sys.base_prefix)
    # PyInstaller keeps a few bootstrap stdlib modules outside PYZ. Provide
    # the complete matching private stdlib for the regular CPython host.
    shutil.copytree(runtime/'Lib',INTERNAL/'stdlib',dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns('site-packages','__pycache__','test','tests','idlelib','tkinter','ensurepip'))
    if (runtime/'DLLs').exists():shutil.copytree(runtime/'DLLs',INTERNAL/'stdlib-dlls',dirs_exist_ok=True)
    for name in ['MagisterVerbatim.exe','MagisterVerbatim-Prepare.exe']:shutil.copy2(runtime/'pythonw.exe',APP/name)
    shutil.copy2(runtime/'python312.dll',APP/'python312.dll')
    for name in ['vcruntime140.dll','vcruntime140_1.dll']:
        if (runtime/name).exists():shutil.copy2(runtime/name,APP/name)
    (APP/'python312._pth').write_text('_internal/stdlib\n_internal/stdlib-dlls\n_internal/base_library.zip\n_internal\n.\n',encoding='ascii')
    bootstrap='''import os,sys,subprocess
from pathlib import Path
root=Path(sys.executable).parent
sys.frozen=True
sys._MEIPASS=str(root/'_internal')
dll_handles=[]
for folder in [root,root/'_internal',root/'_internal/stdlib-dlls',root/'_internal/PySide6',root/'_internal/shiboken6']:
    if folder.is_dir():dll_handles.append(os.add_dll_directory(str(folder)))
os.environ['QT_PLUGIN_PATH']=str(root/'_internal/PySide6/plugins')
role=sys.argv.pop(1) if len(sys.argv)>1 else 'gui'
if sys.argv[1:2] == ['--publication-check']:
    from magister_verbatim.publication_smoke import main
    sys.argv.pop(1)
else:
    from magister_verbatim import gui
    def launch_prepare():
        return subprocess.Popen([str(root/'MagisterVerbatim-Prepare.exe'),str(root/'gui_bootstrap.pyc'),'prepare'],creationflags=subprocess.CREATE_NO_WINDOW)
    gui.start_prepare=launch_prepare
    if role=='prepare':
        from magister_verbatim.prepare_gui import main
    else:main=gui.main
raise SystemExit(main())
'''
    (APP/'gui_bootstrap.pyc').write_bytes(pyc._code_to_timestamp_pyc(compile(bootstrap,'gui_bootstrap.py','exec'),mtime=0,source_size=0))
    (APP/'GUI_RUNTIME.txt').write_text('Magister Verbatim GUI runs through a private CPython interpreter. For the source-based installer, the interpreter archive is checked against its pinned SHA-256 before use. CPython license: _internal/resources/licenses/CPython-3.12-LICENSE.txt.\n',encoding='utf8')
    # SciPy's array API imports backend namespaces dynamically. PyInstaller's
    # static graph omits e.g. its numpy.fft adapter; keep this small pure-Python
    # compatibility tree available to both the GUI host and frozen worker.
    import scipy
    shutil.copytree(pathlib.Path(scipy.__file__).parent/'_external',INTERNAL/'scipy/_external',dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__','tests'))
    print('Assembled private CPython runtime;',count,'Python modules')

if __name__=='__main__':assemble()
