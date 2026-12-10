"""Materialize the Windows package locally from verified upstream inputs."""

from concurrent.futures import ThreadPoolExecutor, as_completed
import argparse
import hashlib
from http.client import HTTPException
import json
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
from urllib.parse import urlsplit
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.package_files import windows_file_path

LOCK = json.loads((ROOT / 'resources/windows-dependencies.lock.json').read_text(encoding='utf-8'))


class DownloadError(RuntimeError):
    pass


def download_message(spec, error):
    cause = error.__cause__
    if isinstance(cause, HTTPError):
        reason = f'serwer zwrócił HTTP {cause.code}'
    else:
        if isinstance(cause, URLError):
            cause = cause.reason
        if isinstance(cause, socket.gaierror):
            reason = f'nie udało się rozpoznać adresu hosta (błąd {cause.errno})'
        elif isinstance(cause, TimeoutError):
            reason = 'przekroczono czas oczekiwania na połączenie lub dane'
        else:
            reason = ' '.join(str(cause).split())
    return f"Pakiet {spec['file']} z {urlsplit(spec['url']).hostname}. Powód: {reason.rstrip('.')}."


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def fetch_sized(spec, target, partial):
    """Read a large file in bounded ranges and verify its pinned digest."""
    total = spec['size']
    if partial.exists() and partial.stat().st_size >= total:
        partial.unlink()
    for attempt in range(4):
        try:
            offset = partial.stat().st_size if partial.exists() else 0
            print(f"Pobieranie: {spec['file']} ({offset // (1024**2)} / {total // (1024**2)} MiB)", flush=True)
            with partial.open('ab') as output:
                while offset < total:
                    end = min(offset + 32 * 1024**2, total) - 1
                    headers = {'User-Agent': 'MagisterVerbatim-Windows-Setup', 'Accept-Encoding': 'identity',
                               'Range': f'bytes={offset}-{end}'}
                    with urlopen(Request(spec['url'], headers=headers), timeout=45) as response:
                        expected = f'bytes {offset}-{end}/{total}'
                        if (urlsplit(response.url).scheme != 'https' or response.status != 206
                                or response.headers.get('Content-Range') != expected):
                            raise ValueError(f"Invalid download range for {spec['file']}")
                        remaining = end - offset + 1
                        while remaining:
                            block = response.read(min(remaining, 1024 * 1024))
                            if not block:
                                raise ValueError(f"Incomplete download range for {spec['file']}")
                            output.write(block)
                            remaining -= len(block)
                            offset += len(block)
            if digest(partial) != spec['sha256']:
                partial.unlink()
                raise ValueError(f"SHA-256 mismatch for {spec['file']}")
            partial.replace(target)
            return target
        except (OSError, HTTPException, ValueError) as error:
            if attempt == 3:
                raise DownloadError(f"Nie udało się pobrać i sprawdzić {spec['file']}") from error
            time.sleep(2 ** attempt)
    raise AssertionError('Unreachable')


def fetch(cache, spec):
    filename = spec['file']
    url = spec['url']
    if Path(filename).name != filename or urlsplit(url).scheme != 'https':
        raise ValueError(f'Invalid locked download {filename}')
    target = cache / filename
    if target.is_file() and digest(target) == spec['sha256']:
        return target
    partial = target.with_suffix(target.suffix + '.partial')
    size = spec.get('size')
    if partial.is_file() and (size is None or partial.stat().st_size == size) and digest(partial) == spec['sha256']:
        partial.replace(target)
        return target
    if size is not None:
        return fetch_sized(spec, target, partial)
    for attempt in range(4):
        offset = partial.stat().st_size if partial.exists() else 0
        headers = {'User-Agent': 'MagisterVerbatim-Windows-Setup', 'Accept-Encoding': 'identity'}
        if offset:
            headers['Range'] = f'bytes={offset}-'
        try:
            print(f'Pobieranie: {filename}', flush=True)
            with urlopen(Request(url, headers=headers), timeout=45) as response:
                if urlsplit(response.url).scheme != 'https':
                    raise ValueError(f'Insecure redirect for {filename}')
                append = offset and response.status == 206
                if append and not response.headers.get('Content-Range', '').startswith(f'bytes {offset}-'):
                    raise ValueError(f'Invalid byte range for {filename}')
                with partial.open('ab' if append else 'wb') as output:
                    shutil.copyfileobj(response, output, length=1024 * 1024)
            if digest(partial) != spec['sha256']:
                partial.unlink()
                raise ValueError(f'SHA-256 mismatch for {filename}')
            partial.replace(target)
            return target
        except (OSError, HTTPException, ValueError) as error:
            if attempt == 3:
                raise DownloadError(f'Nie udało się pobrać i sprawdzić {filename}') from error
            time.sleep(2 ** attempt)
    raise AssertionError('Unreachable')


def download_group(cache, specs, count, total, *, optional=False):
    complete = True
    with ThreadPoolExecutor(max_workers=6) as pool:
        pending = {pool.submit(fetch, cache, spec): spec for spec in specs}
        for result in as_completed(pending):
            try:
                result.result()
            except DownloadError as error:
                message = download_message(pending[result], error)
                if not optional:
                    print(f'MAGISTER_VERBATIM_SETUP|download-error|{message}', flush=True)
                    raise
                print(message, flush=True)
                if complete:
                    print(f'MAGISTER_VERBATIM_SETUP|cpu-fallback|{message}', flush=True)
                complete = False
            else:
                count += 1
                print(f'MAGISTER_VERBATIM_SETUP|packages|{count}|{total}', flush=True)
    return complete


def native_inputs(cache, specs):
    for spec in specs:
        target = ROOT / 'vendor' / spec['directory']
        target.mkdir(parents=True, exist_ok=True)
        with ZipFile(cache / spec['file']) as archive:
            for member in archive.infolist():
                name = Path(member.filename).name
                lower = name.lower()
                use = (
                    lower in {'ffmpeg.exe', 'ffprobe.exe', 'llama-server.exe'} or
                    lower.endswith('.dll') or
                    lower.startswith(('license', 'copying', 'notice'))
                )
                if member.is_dir() or not use:
                    continue
                with archive.open(member) as source, (target / name).open('wb') as output:
                    shutil.copyfileobj(source, output)
    decoder = ROOT / 'vendor/ffmpeg'
    version = subprocess.check_output([str(decoder / 'ffmpeg.exe'), '-version'], encoding='utf-8')
    notice = subprocess.check_output([str(decoder / 'ffmpeg.exe'), '-L'], encoding='utf-8')
    if '--enable-gpl' in version or '--enable-nonfree' in version or 'Lesser General Public License' not in notice:
        raise RuntimeError('Nieoczekiwana konfiguracja FFmpeg')
    (decoder / 'LICENSE-FFmpeg.txt').write_text(notice, encoding='utf-8')


def install_wheels(venv, requirements):
    python = venv / 'Scripts/python.exe'
    # Keep wheel contents and metadata intact, including deeply nested notices.
    subprocess.run([
        str(python), '-I', '-m', 'pip', '--isolated', '--disable-pip-version-check', 'install',
        '--prefix', str(windows_file_path(venv)), '--no-index', '--no-cache-dir',
        '--no-deps', '--require-hashes', '-r', str(requirements),
    ], check=True)


def build(cache, isolated, native, wheels, cpu_only):
    print('MAGISTER_VERBATIM_SETUP|dependencies', flush=True)
    # Reusing a work directory across profiles must not leave CUDA wheels in a CPU build.
    venv = ROOT.parent / ('build-env-cpu' if cpu_only else 'build-env')
    subprocess.run([sys.executable, '-I', '-m', 'venv', str(venv)], check=True)
    python = venv / 'Scripts/python.exe'
    requirements = ROOT.parent / 'verified-wheels.txt'
    requirements.write_text(''.join(
        f'{(cache / row["file"]).as_uri()} --hash=sha256:{row["sha256"]}\n'
        for row in wheels
    ), encoding='utf-8')
    install_wheels(venv, requirements)
    native_inputs(cache, native)
    subprocess.run(
        ['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File',
         str(ROOT / 'tools/generate_fixture.ps1')], check=True,
    )
    print('MAGISTER_VERBATIM_SETUP|application', flush=True)
    variant = ['--cpu-only'] if cpu_only else []
    subprocess.run([str(python), '-I', str(ROOT / 'tools/build_release.py'), '--application-only', *variant], check=True)
    print('MAGISTER_VERBATIM_SETUP|package', flush=True)
    command = [str(python), '-I', str(ROOT / 'tools/build_test_msi.py'), '--local-build', *variant]
    if isolated:
        command.append('--isolated')
    subprocess.run(command, check=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('cache', type=Path)
    parser.add_argument('--download-only', action='store_true')
    parser.add_argument('--isolated', action='store_true')
    parser.add_argument('--compute-mode', choices=('auto', 'cpu', 'gpu'), default='auto')
    args = parser.parse_args()
    cache = args.cache.resolve()
    cache.mkdir(parents=True, exist_ok=True)
    native = [spec for spec in LOCK['native'] if not spec.get('cuda_only')]
    wheels = [spec for spec in LOCK['wheels'] if not spec.get('cuda_only')]
    cuda_native = [spec for spec in LOCK['native'] if spec.get('cuda_only')]
    cuda_wheels = [spec for spec in LOCK['wheels'] if spec.get('cuda_only')]
    cpu_wheels = LOCK['cpu_wheels']
    common = native + wheels
    total = len(common) + (len(cpu_wheels) if args.compute_mode == 'cpu' else len(cuda_native) + len(cuda_wheels))
    print(f'MAGISTER_VERBATIM_SETUP|packages|0|{total}', flush=True)
    download_group(cache, common, 0, total)
    optional_cuda = args.compute_mode == 'auto'
    cuda_ready = (
        args.compute_mode != 'cpu'
        and download_group(cache, cuda_native, len(common), total, optional=optional_cuda)
        and download_group(cache, cuda_wheels, len(common) + len(cuda_native), total, optional=optional_cuda)
    )
    if cuda_ready:
        native += cuda_native
        wheels += cuda_wheels
    else:
        download_group(cache, cpu_wheels, len(common), len(common) + len(cpu_wheels))
        wheels += cpu_wheels
    if not args.download_only:
        build(cache, args.isolated, native, wheels, cpu_only=not cuda_ready)


if __name__ == '__main__':
    main()
