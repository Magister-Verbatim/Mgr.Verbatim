"""Project visibility and guarded, reversible project trash operations."""
import contextlib
import ctypes
import hashlib
import os
import re
import stat
import tempfile
import unicodedata
from pathlib import Path
from .core import AppError, app_root, home, job_lock, model_root, read_json, sha, signature, write_json


def project_key(path):
    return os.path.normcase(str(Path(path).resolve()))


def hidden_projects():
    path = home() / 'hidden-projects.json'
    if not path.exists():
        return {}
    value = read_json(path)
    if not isinstance(value, dict) or any(not isinstance(k, str) or not isinstance(v, str) for k, v in value.items()):
        raise AppError('STATE')
    return value


def set_project_hidden(path, hidden):
    set_projects_hidden([path],hidden)


def set_projects_hidden(paths, hidden):
    # Read under the lock so another app window cannot lose a previous dismissal.
    with job_lock(home() / 'projects-list.lock'):
        value = hidden_projects()
        for path in paths:
            key = project_key(path)
            if hidden:
                value[key] = str(Path(path).resolve())
            else:
                value.pop(key, None)
        write_json(home() / 'hidden-projects.json', value)


def project_missing(path):
    """Absence is distinct from an inaccessible or newly recreated location."""
    try:Path(path).lstat()
    except FileNotFoundError:return True
    except OSError:raise AppError('PROJECT_ACCESS') from None
    return False


@contextlib.contextmanager
def project_guard(path, exclusive=False):
    """Shared handles for readers/writers; an exclusive handle for recycling.

    The guard lives outside the project so it can stay held during its move.
    Its identity does not depend on MAGISTER_VERBATIM_HOME, which may vary per process.
    """
    from ctypes import wintypes as T
    folder = Path(tempfile.gettempdir()) / 'MagisterVerbatim-project-locks'
    folder.mkdir(exist_ok=True)
    if folder.is_symlink() or folder.is_junction():
        raise AppError('PERMISSION')
    key = project_key(path)
    if os.name != 'nt':
        # The default macOS volume can resolve differently cased spellings to the same folder.
        key = unicodedata.normalize('NFC', key).casefold()
    lock = folder / (hashlib.sha256(key.encode('utf8')).hexdigest() + '.lock')
    if os.name != 'nt':
        from .platform_runtime import posix_lock
        with posix_lock(lock, shared=not exclusive):
            yield
        return
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateFileW.argtypes = [T.LPCWSTR, T.DWORD, T.DWORD, ctypes.c_void_p, T.DWORD, T.DWORD, T.HANDLE]
    kernel.CreateFileW.restype = T.HANDLE
    kernel.CloseHandle.argtypes = [T.HANDLE]
    handle = kernel.CreateFileW(str(lock), 0x80000000, 0 if exclusive else 1, None, 4, 0x00200000, None)
    if handle == ctypes.c_void_p(-1).value:
        raise AppError('BUSY' if ctypes.get_last_error() in (32, 33) else 'PERMISSION')
    try:
        yield
    finally:
        kernel.CloseHandle(handle)


def _plain_path(path):
    if os.name != 'nt':
        return _plain_macos_path(path)
    return _plain_windows_path(path)


def _plain_macos_path(path):
    from PySide6.QtCore import QStorageInfo
    path = Path(path)
    if not path.is_absolute() or '..' in path.parts:
        raise AppError('PROJECT_PATH')
    for parent in (path, *path.parents):
        if stat.S_ISLNK(parent.lstat().st_mode):
            raise AppError('PROJECT_PATH')
    path = path.resolve(strict=True)
    volume = QStorageInfo(str(path))
    filesystem = bytes(volume.fileSystemType()).lower()
    if not path.is_dir() or not volume.isReady() or filesystem not in (b'apfs', b'hfs', b'exfat', b'msdos'):
        raise AppError('PROJECT_PATH')
    system = [Path(p) for p in ('/Applications', '/Library', '/System', '/usr', '/bin', '/sbin',
                               '/private/etc', '/private/var', '/Volumes')]
    install = app_root().parents[1] if app_root().name == 'MacOS' else app_root()
    protected = [Path('/'), Path(volume.rootPath()), Path.home(), home(), model_root(),
                 install, Path(tempfile.gettempdir()).resolve(), *system]
    protected += [Path.home()/name for name in ('Desktop', 'Documents', 'Downloads', 'Pictures',
                                                'Music', 'Movies', 'Library', '.Trash')]
    # Match the protected locations even when a case-insensitive volume
    # accepts a different spelling of the same path.
    def key(item):
        return Path(unicodedata.normalize('NFC', str(item.resolve())).casefold())
    candidate = key(path)
    if (any(key(p).is_relative_to(candidate) for p in protected)
            or any(candidate.is_relative_to(key(p)) for p in system[:-1])
            or candidate.is_relative_to(key(Path.home()/'.Trash'))):
        raise AppError('PROJECT_PATH')
    return path


def _plain_windows_path(path):
    raw = str(path)
    if not re.match(r'^[A-Za-z]:[\\/]', raw) or ':' in raw[2:] or re.search(r'[. ]([\\/]|$)', raw):
        raise AppError('PROJECT_PATH')
    path = Path(raw).absolute()
    for parent in (path, *path.parents):
        if parent.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise AppError('PROJECT_PATH')
    path = path.resolve(strict=True)
    if not path.is_dir() or ctypes.windll.kernel32.GetDriveTypeW(str(path.anchor)) != 3:
        raise AppError('PROJECT_PATH')
    # Never recycle a data root, installation, model store, or a user/system root.
    protected = [Path(path.anchor), Path.home(), home(), model_root(), app_root(), Path(tempfile.gettempdir())]
    protected += [Path.home() / name for name in ('Desktop', 'Documents', 'Downloads', 'Pictures', 'Music', 'Videos')]
    protected += [Path(os.environ[k]) for k in ('LOCALAPPDATA', 'APPDATA', 'ProgramData', 'WINDIR', 'ProgramFiles', 'ProgramFiles(x86)') if os.environ.get(k)]
    if any(p.resolve() == path or p.resolve().is_relative_to(path) for p in protected):
        raise AppError('PROJECT_PATH')
    for key in ('WINDIR', 'ProgramFiles', 'ProgramFiles(x86)'):
        if os.environ.get(key) and path.is_relative_to(Path(os.environ[key]).resolve()):
            raise AppError('PROJECT_PATH')
    return path


def recycle_plan(path):
    """Read-only preview. Rechecked immediately before the confirmed operation."""
    try:
        try:path = _plain_path(path)
        except FileNotFoundError:raise AppError('PROJECT_MISSING') from None
        except PermissionError:raise AppError('PROJECT_ACCESS') from None
        if next(path.iterdir(),None) is None:
            info=path.stat()
            return dict(path=str(path),kind='empty_folder',directory_id=[info.st_dev,info.st_ino],
                        fingerprint=signature([info.st_mtime_ns]),run_id=None,source=None,
                        manifest=None,configuration=None,locks=[],files=0,bytes=0)
        try:
            manifest = read_json(path / 'manifest.json')
            config = read_json(path / 'config.snapshot.json')
        except FileNotFoundError:raise AppError('PROJECT_MANIFEST') from None
        except (ValueError,UnicodeError):raise AppError('PROJECT_MANIFEST') from None
        if not isinstance(manifest,dict) or not isinstance(config,dict) or not isinstance(manifest.get('data'),dict):raise AppError('PROJECT_MANIFEST')
        if (manifest.get('artifact_type') != 'manifest' or config != manifest['data']['configuration']
                or signature(config) != manifest['data']['configuration_sha256']
                or config['run_id'] != manifest['run_id'] or config['recording_id'] != manifest['recording_id']):
            raise AppError('PROJECT_MANIFEST')
        if not Path(config['source_path']).is_absolute():raise AppError('PROJECT_MANIFEST')
        source = Path(config['source_path']).resolve()
        if source == path or source.is_relative_to(path):
            raise AppError('PROJECT_SOURCE')
        entries = []
        file_count = 0
        locks = []
        def scan_error(error):
            raise AppError('PROJECT_ACCESS' if isinstance(error,PermissionError) else 'PROJECT_CHANGED')
        for base, dirs, files in os.walk(path, followlinks=False, onerror=scan_error):
            file_count += len(files)
            for name in sorted(dirs + files):
                item = Path(base) / name
                info = item.lstat()
                if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                    raise AppError('PROJECT_PATH')
                if item.name == 'manifest.json' and item.parent != path:
                    # Export provenance also uses this filename. An independent run
                    # has a configuration snapshot or a typed project manifest.
                    if (item.parent/'config.snapshot.json').is_file():raise AppError('PROJECT_NESTED')
                    try:nested=read_json(item)
                    except (ValueError,UnicodeError):nested={}
                    if (isinstance(nested,dict) and nested.get('artifact_type')=='manifest'
                            and isinstance(nested.get('data'),dict) and 'configuration_sha256' in nested['data']):raise AppError('PROJECT_NESTED')
                if item.name == 'config.snapshot.json' and item.parent != path:
                    raise AppError('PROJECT_NESTED')
                relative = item.relative_to(path).as_posix()
                if item.name in ('run.lock', 'review.lock'):
                    locks.append(relative)
                    continue
                entries.append((relative, info.st_size if item.is_file() else 0, info.st_mtime_ns))
        return dict(path=str(path), run_id=config['run_id'], source=str(source),
                    fingerprint=signature(sorted(entries)), manifest=sha(path / 'manifest.json'),
                    configuration=sha(path / 'config.snapshot.json'), locks=sorted(locks),
                    files=file_count, bytes=sum(x[1] for x in entries))
    except AppError:
        raise
    except PermissionError:
        raise AppError('PROJECT_ACCESS') from None
    except FileNotFoundError:
        raise AppError('PROJECT_CHANGED') from None
    except (ValueError, KeyError, TypeError):
        raise AppError('PROJECT_MANIFEST') from None
    except OSError:
        raise AppError('PROJECT_PATH') from None


@contextlib.contextmanager
def _recycle_lock(path):
    """Probe legacy locks without creating or rewriting their files."""
    if os.name != 'nt':
        from .platform_runtime import posix_lock
        with posix_lock(path, create=False):
            yield
        return
    import msvcrt
    from ctypes import wintypes as T
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateFileW.argtypes = [T.LPCWSTR, T.DWORD, T.DWORD, ctypes.c_void_p, T.DWORD, T.DWORD, T.HANDLE]
    kernel.CreateFileW.restype = T.HANDLE
    kernel.CloseHandle.argtypes = [T.HANDLE]
    handle = kernel.CreateFileW(str(path), 0xC0000000, 7, None, 3, 0, None)
    if handle == ctypes.c_void_p(-1).value:
        raise AppError('BUSY')
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDWR | os.O_BINARY)
    except Exception:
        kernel.CloseHandle(handle)
        raise
    with os.fdopen(fd, 'r+b', buffering=0) as stream:
        try:
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        except OSError:
            raise AppError('BUSY') from None
        try:
            yield
        finally:
            stream.seek(0)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)


def recycle_project(plan):
    """Recycle exactly the reviewed folder. There is no permanent-delete fallback."""
    from PySide6.QtCore import QFile
    path = Path(plan['path'])
    with project_guard(path, exclusive=True):
        current = recycle_plan(path)
        if current != plan:
            raise AppError('PROJECT_CHANGED')
        with contextlib.ExitStack() as stack:
            for relative in current['locks']:
                stack.enter_context(_recycle_lock(path / relative))
        # Windows cannot recycle a directory while our child-file handles are open.
        # The external exclusive lease stays held throughout the actual move;
        # processing and every editor (including readonly editors) use shared leases.
        if recycle_plan(path) != plan:
            raise AppError('PROJECT_CHANGED')
        item=QFile(path.as_posix())
        if not item.moveToTrash() or path.exists():
            raise AppError('PROJECT_TRASH',item.errorString())
        return dict(path=str(path), trash_path=item.fileName())
