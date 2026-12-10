"""Explicit local data roots and per-user registration, outside relocated data."""
import os,re,stat
from pathlib import Path
from . import PRODUCT_ID
from .core import AppError, read_json, write_json
from .platform_runtime import MACOS

def _default_root():
    if MACOS:
        return Path.home() / 'Library' / 'Application Support' / 'MagisterVerbatim'
    return Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'MagisterVerbatim'


def resolve_root():
    raw = os.environ.get('MAGISTER_VERBATIM_HOME', str(_default_root()))
    if not raw or not raw.strip() or not Path(raw).is_absolute() or raw.startswith(('\\\\','//')) or '://' in raw:raise AppError('DATA_ROOT')
    if os.name=='nt' and (not re.match(r'^[A-Za-z]:[\\/]',raw) or ':' in raw[2:] or re.search(r'[. ]([\\/]|$)',raw)):raise AppError('DATA_ROOT')
    path=Path(raw).absolute()
    for ancestor in (path,*path.parents):
        if ancestor.exists() and (ancestor.is_symlink() or getattr(ancestor,'is_junction',lambda:False)()):raise AppError('DATA_ROOT')
    path=path.resolve()
    if os.name=='nt':
        import ctypes
        if ctypes.windll.kernel32.GetDriveTypeW(str(path.anchor))==4:raise AppError('DATA_ROOT')
        for key in ('WINDIR','ProgramFiles','ProgramFiles(x86)'):
            if os.environ.get(key) and path.is_relative_to(Path(os.environ[key]).resolve()):raise AppError('DATA_ROOT')
    protected=[Path(path.anchor),Path.home()]+[Path(os.environ[k]) for k in ('LOCALAPPDATA','APPDATA','ProgramFiles','ProgramFiles(x86)','ProgramData','WINDIR','TEMP') if os.environ.get(k)]
    protected += [Path.home()/n for n in ('Desktop','Documents','Downloads','Pictures','Music','Videos')]
    if any(path==p.resolve() or path in p.resolve().parents for p in protected):raise AppError('DATA_ROOT')
    return path

def _folder_owner_sid(path):
    """Read the NTFS owner of a legacy data folder before adopting it."""
    import ctypes
    from ctypes import wintypes

    adv = ctypes.WinDLL('advapi32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    pointer = ctypes.c_void_p
    adv.GetNamedSecurityInfoW.argtypes = [wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD,
                                         ctypes.POINTER(pointer), pointer, pointer, pointer, ctypes.POINTER(pointer)]
    adv.ConvertSidToStringSidW.argtypes = [pointer, ctypes.POINTER(wintypes.LPWSTR)]
    kernel.LocalFree.argtypes = [pointer]
    kernel.LocalFree.restype = pointer
    owner, descriptor = pointer(), pointer()
    # SE_FILE_OBJECT, OWNER_SECURITY_INFORMATION
    if adv.GetNamedSecurityInfoW(str(path), 1, 1, ctypes.byref(owner), None, None, None, ctypes.byref(descriptor)):
        return None
    try:
        value = wintypes.LPWSTR()
        if not owner or not adv.ConvertSidToStringSidW(owner, ctypes.byref(value)):
            return None
        try:
            return value.value
        finally:
            kernel.LocalFree(ctypes.cast(value, pointer))
    finally:
        kernel.LocalFree(descriptor)


def _plain_directory(path):
    info = path.lstat()
    return stat.S_ISDIR(info.st_mode) and not info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT


def _plain_file(path):
    info = path.lstat()
    return stat.S_ISREG(info.st_mode) and not info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT


def _legacy_self_test(folder):
    if not re.fullmatch(r'selftest_[0-9a-f]{12}', folder.name) or not _plain_directory(folder):
        return False
    config, manifest = folder / 'config.snapshot.json', folder / 'manifest.json'
    if not _plain_file(config) or not _plain_file(manifest):
        return False
    cfg, job = read_json(config), read_json(manifest)
    if not isinstance(cfg, dict) or not isinstance(job, dict):
        return False
    run_id = cfg.get('run_id')
    return (cfg.get('product_id') == PRODUCT_ID and cfg.get('self_test') is True
            and isinstance(run_id, str) and re.fullmatch(r'run_[0-9a-f]{32}', run_id) is not None
            and folder.name == 'selftest_' + run_id[-12:]
            and job.get('artifact_type') == 'manifest' and job.get('run_id') == run_id)


def _startup_remnants(path, entries, user_sid):
    if path != _default_root().resolve() or {p.name for p in entries} - {'cache', 'self_tests'}:
        return False
    try:
        if not all(_plain_directory(p) for p in entries):
            return False
        if entries == [path / 'cache'] and not any(entries[0].iterdir()):
            return True  # Also accepted by installations predating self-test recovery.
        if _folder_owner_sid(path) != user_sid:
            return False
        for folder in entries:
            if folder.name == 'self_tests':
                if not all(_legacy_self_test(job) for job in folder.iterdir()):
                    return False
            else:
                for cache in folder.iterdir():
                    if cache.name != 'matplotlib' or not _plain_directory(cache):
                        return False
                    if not all(re.fullmatch(r'fontlist-v\d+(?:\.\d+)*\.json', f.name) and _plain_file(f)
                               for f in cache.iterdir()):
                        return False
    except (OSError, ValueError):
        return False
    return True


def register_root():
    """Called by interactive app startup, never by an elevated cleanup worker."""
    if os.name!='nt':return
    import winreg,ctypes
    from ctypes import wintypes
    path=resolve_root()
    token=wintypes.HANDLE();adv=ctypes.WinDLL('advapi32',use_last_error=True);kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    adv.OpenProcessToken.argtypes=[wintypes.HANDLE,wintypes.DWORD,ctypes.POINTER(wintypes.HANDLE)]
    kernel.GetCurrentProcess.restype=wintypes.HANDLE
    if not adv.OpenProcessToken(kernel.GetCurrentProcess(),8,ctypes.byref(token)):raise AppError('PERMISSION')
    try:
        size=wintypes.DWORD();adv.GetTokenInformation(token,1,None,0,ctypes.byref(size));buf=ctypes.create_string_buffer(size.value)
        if not adv.GetTokenInformation(token,1,buf,size,ctypes.byref(size)):raise AppError('PERMISSION')
        sid=ctypes.cast(buf,ctypes.POINTER(ctypes.c_void_p))[0];string=wintypes.LPWSTR()
        adv.ConvertSidToStringSidW.argtypes=[ctypes.c_void_p,ctypes.POINTER(wintypes.LPWSTR)]
        if not adv.ConvertSidToStringSidW(sid,ctypes.byref(string)):raise AppError('PERMISSION')
        try:user_sid=string.value
        finally:kernel.LocalFree(ctypes.cast(string,ctypes.c_void_p))
    finally:kernel.CloseHandle(token)
    marker = path / '.magister-verbatim-data.json'
    owner = dict(application=PRODUCT_ID,schema_version='1.0',user_sid=user_sid)
    entries = list(path.iterdir()) if path.is_dir() else []
    if marker in entries:
        try:
            if not _plain_file(marker) or read_json(marker) != owner:
                raise AppError('DATA_ROOT')
        except (OSError, ValueError):
            raise AppError('DATA_ROOT') from None
    elif entries and not _startup_remnants(path, entries, user_sid):
        raise AppError('DATA_ROOT')
    else:
        path.mkdir(parents=True,exist_ok=True)
        write_json(marker,owner)
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER,r'Software\Lewulis\MagisterVerbatim\DataLocation',0,winreg.KEY_WRITE) as key:
        winreg.SetValueEx(key,'DataRoot',0,winreg.REG_SZ,str(path));winreg.SetValueEx(key,'UserSid',0,winreg.REG_SZ,user_sid)
