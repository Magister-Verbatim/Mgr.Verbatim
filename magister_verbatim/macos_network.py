"""System network policy for Mac workers and native helpers."""
import errno
import os
from pathlib import Path
import socket
import stat
from tempfile import TemporaryDirectory

from .core import AppError


_SANDBOX = Path('/usr/bin/sandbox-exec')
_TMP = Path('/private/tmp')
_DENIED = {errno.EACCES, errno.EPERM}
_DENY_IPC = '''
(version 1)
(allow default)
(deny network*)
'''
_PRIVATE_UNIX = '''
(allow network-bind network-inbound
  (local unix-socket (subpath (param "MV_SOCKET_DIR"))))
(allow network-outbound
  (remote unix-socket (subpath (param "MV_SOCKET_DIR"))))
'''
_active = False
worker_socket_dir = None


def private_socket_directory():
    # sockaddr_un on macOS only has room for a short path.
    return TemporaryDirectory(prefix='mv-', dir=_TMP)


def checked_directory(directory):
    path = Path(directory)
    if path.parent != _TMP or not path.name.startswith('mv-'):
        raise AppError('MAC_NETWORK')
    try:
        info = path.lstat()
    except OSError as error:
        raise AppError('MAC_NETWORK') from error
    if not stat.S_ISDIR(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o700 or info.st_uid != os.getuid():
        raise AppError('MAC_NETWORK')
    return path


def restricted_command(args, socket_dir=None):
    if _active:
        return args
    if not _SANDBOX.is_file():
        raise AppError('MAC_NETWORK')
    if socket_dir is None:
        return [str(_SANDBOX), '-p', _DENY_IPC, *args]
    directory = checked_directory(socket_dir)
    return [str(_SANDBOX), '-D', f'MV_SOCKET_DIR={directory}',
            '-p', _DENY_IPC + _PRIVATE_UNIX, *args]


def expect_denial(operation, description, *, unsupported=False):
    try:
        operation()
    except OSError as error:
        if error.errno in _DENIED or (unsupported and error.errno == errno.EAFNOSUPPORT):
            return
        raise AppError('MAC_NETWORK', f'{description}: unexpected errno {error.errno}') from error
    raise AppError('MAC_NETWORK', f'{description}: permitted')


def ip_operation(family, kind, method, address):
    with socket.socket(family, kind) as peer:
        peer.setblocking(False)
        getattr(peer, method)(address)


def unix_bind(path):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as peer:
        peer.bind(str(path))


def require_boundary(socket_dir=None):
    global _active, worker_socket_dir
    for family, wildcard, loopback, outside in (
        (socket.AF_INET, ('0.0.0.0', 0), ('127.0.0.1', 443), ('192.0.2.1', 443)),
        (socket.AF_INET6, ('::', 0), ('::1', 443), ('2001:db8::1', 443)),
    ):
        for kind in (socket.SOCK_STREAM, socket.SOCK_DGRAM):
            for method, address in (('bind', wildcard), ('connect', loopback), ('connect', outside)):
                expect_denial(lambda: ip_operation(family, kind, method, address),
                              f'{family.name} {kind.name} {method} {address[0]}',
                              unsupported=family == socket.AF_INET6)
    with private_socket_directory() as sibling:
        expect_denial(lambda: unix_bind(Path(sibling) / 'probe.sock'), 'Unix bind outside the worker directory')
    if socket_dir is not None:
        socket_dir = checked_directory(socket_dir)
        probe = socket_dir / 'probe.sock'
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
                server.bind(str(probe))
                server.listen(1)
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
                    client.settimeout(2)
                    client.connect(str(probe))
        except OSError as error:
            raise AppError('MAC_NETWORK', 'Unix IPC inside the worker directory failed') from error
        finally:
            probe.unlink(missing_ok=True)
    worker_socket_dir = socket_dir
    _active = True
