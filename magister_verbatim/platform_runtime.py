"""Process and file primitives shared by the Windows and macOS builds."""
import contextlib
import errno
import os
import subprocess
import sys
from pathlib import Path


MACOS = sys.platform == 'darwin'
MAC_PROFILES = {'mac-cpu': 'Procesor (Apple Silicon)', 'mac-metal': 'Apple Metal (redakcja LLM)'}
MAC_PROFILE = next(iter(MAC_PROFILES))


def subprocess_options(*, process_group=False):
    if os.name == 'nt':
        return {'creationflags': subprocess.CREATE_NO_WINDOW}
    return {'start_new_session': True} if process_group else {}


@contextlib.contextmanager
def posix_lock(path, *, shared=False, create=True):
    import fcntl
    from .core import AppError

    path = Path(path)
    flags = os.O_RDWR | os.O_NOFOLLOW
    if create:
        path.parent.mkdir(parents=True, exist_ok=True)
        flags |= os.O_CREAT
    try:
        fd = os.open(path, flags, 0o600)
    except OSError as error:
        raise AppError('PERMISSION') from error
    try:
        operation = fcntl.LOCK_SH if shared else fcntl.LOCK_EX
        try:
            fcntl.flock(fd, operation | fcntl.LOCK_NB)
        except OSError as error:
            code = 'BUSY' if error.errno in (errno.EACCES, errno.EAGAIN) else 'PERMISSION'
            raise AppError(code) from error
        yield
    finally:
        os.close(fd)
