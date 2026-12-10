"""Verify packaged Python bytecode, not only the source-hash manifest."""
import json,marshal,pathlib,sys,types,hashlib
from collections import defaultdict
from zipfile import ZipFile
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from package_files import SOURCE_NOTICES_ARCHIVE, is_source_notice, runtime_paths, windows_file_path
from magister_verbatim import PACKAGE_NAME, __version__
APP=ROOT.parent/'dist'/(PACKAGE_NAME+'-'+__version__)/'application'

def structure(code):
    return (code.co_code,code.co_names,code.co_varnames,code.co_freevars,code.co_cellvars,code.co_argcount,
            code.co_posonlyargcount,code.co_kwonlyargcount,code.co_flags,
            tuple(structure(v) if isinstance(v,types.CodeType) else v for v in code.co_consts))

def verify():
    from PyInstaller.archive.readers import CArchiveReader
    archive=CArchiveReader(str(APP/'MagisterVerbatim-Worker.exe')).open_embedded_archive('PYZ.pyz')
    results={}
    for path in (ROOT/'magister_verbatim').glob('*.py'):
        name='magister_verbatim' if path.stem=='__init__' else 'magister_verbatim.'+path.stem
        source=structure(compile(path.read_text(encoding='utf8'),str(path),'exec'))
        gui=marshal.loads((APP/'_internal/magister_verbatim'/(path.stem+'.pyc')).read_bytes()[16:])
        results[name]=structure(archive.extract(name))==source and structure(gui)==source
    resources={}
    for path in runtime_paths(ROOT):
        rel=path.relative_to(ROOT);packaged=APP/'_internal'/rel
        resources[rel.as_posix()]=packaged.is_file() and hashlib.sha256(path.read_bytes()).digest()==hashlib.sha256(packaged.read_bytes()).digest()
    source_notices = windows_file_path(ROOT/'resources/licenses')
    packaged_notices = APP/'_internal/resources/licenses'
    archived_notices = defaultdict(list)
    for path in source_notices.rglob('*'):
        if not path.is_file():
            continue
        relative = path.relative_to(source_notices)
        if is_source_notice(relative):
            archived_notices[relative.parts[0]].append(relative)
        else:
            resources['resources/licenses/' + relative.as_posix()] = (packaged_notices / relative).is_file()
    for component, paths in archived_notices.items():
        with ZipFile(packaged_notices / component / SOURCE_NOTICES_ARCHIVE) as bundled:
            members = set(bundled.namelist())
            for relative in paths:
                member = relative.relative_to(component).as_posix()
                resources['resources/licenses/' + relative.as_posix()] = (
                    member in members and bundled.read(member) == (source_notices / relative).read_bytes()
                )
    passed=all(results.values()) and all(resources.values())
    report={'status':'passed' if passed else 'failed','modules':results,'resources':resources}
    (APP.parent/'bytecode-parity.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    if not passed:raise RuntimeError('Packaged code/resources differ: '+', '.join(k for k,v in {**results,**resources}.items() if not v))
    print('PASS worker and GUI bytecode parity:',len(results),'modules',flush=True)
    return report

if __name__=='__main__':verify()
