"""Build a deterministic CycloneDX inventory for one Magister Verbatim candidate."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import quote, unquote, urlsplit

from build_macos import LLAMA_COMMIT, LLAMA_TAG
from build_macos_installer import (
    FFMPEG_CLI_SHA256, FFMPEG_CLI_URL, PYTHON_SHA256, PYTHON_URL,
    QT_FFMPEG_WHEEL, QT_FFMPEG_WHEEL_SHA256,
)
from macos_wheel_lock import BUILD_ONLY, ROOT, wheel_lock

sys.path.insert(0, str(ROOT))
from magister_verbatim import APP_NAME, __version__

WINDOWS_BUILD_ONLY = BUILD_ONLY | {
    'altgraph', 'pefile', 'pyinstaller',
    'pyinstaller-hooks-contrib', 'pywin32-ctypes',
}
PLATFORMS = ('windows-x64', 'macos-arm64')


def data(path):
    return json.loads((ROOT / path).read_text(encoding='utf-8'))


def canonical(name):
    return re.sub(r'[-_.]+', '-', name).lower()


def properties(values):
    return [{'name': f'mv:{key}', 'value': str(value)} for key, value in sorted(values.items())]


def component(ref, name, version, *, kind='library', delivery, license=None,
              purl=None, hashes=(), url=None, **extra):
    result = {'type': kind, 'bom-ref': ref, 'name': name, 'version': version,
              'properties': properties(dict(delivery=delivery, **extra))}
    if license:
        result['licenses'] = [{'license': {'name': license}}]
    if purl:
        result['purl'] = purl
    if hashes:
        result['hashes'] = [{'alg': 'SHA-256', 'content': value} for value in hashes]
    if url:
        result['externalReferences'] = [{'type': 'distribution', 'url': url}]
    return result


def purl(package_type, name, version):
    return f'pkg:{package_type}/{quote(name, safe="/")}@{quote(version, safe="")}'


def native(ref, name, version, license, url, checksum=None, delivery='download-during-install'):
    return component(ref, name, version, kind='application', delivery=delivery, license=license,
                     purl=purl('generic', canonical(name), version), url=url,
                     hashes=[checksum] if checksum else [])


def windows_components(licenses):
    lock = data('resources/windows-dependencies.lock.json')
    wheels = {}
    components = []
    for row in lock['wheels'] + lock['cpu_wheels']:
        credit = licenses[row['file']]
        name = canonical(credit['name'])
        version = credit['version']
        variant = 'cpu' if row in lock['cpu_wheels'] else 'cuda' if row.get('cuda_only') else 'all'
        delivery = 'build-only' if name in WINDOWS_BUILD_ONLY else 'download-during-install'
        wheels[row['file']] = variant
        components.append(component('wheel:'+row['file'], name, version, delivery=delivery,
                                    backend=variant, purl=purl('pypi', name, version),
                                    license=credit['license'], hashes=[row['sha256']], url=row['url']))
    native_entries = {
        'ffmpeg': ('ffmpeg-cli', 'n8.1.3-27-g8dca1586f4', 'LGPL with upstream notices'),
        'llama-b11815-bin-win-cpu-x64.zip': ('llama.cpp-cpu', LLAMA_TAG, 'MIT'),
        'llama-b11815-bin-win-cuda-13.4-x64.zip': ('llama.cpp-cuda', LLAMA_TAG, 'MIT'),
        'cudart-llama-bin-win-cuda-13.4-x64.zip': ('nvidia-cuda-runtime', '13.4', 'NVIDIA CUDA terms'),
        'python': ('cpython', '3.12.16+20261026', 'PSF-2.0'),
    }
    for row in [lock['python'], *lock['native']]:
        name, version, license = native_entries[row['name']]
        item = native('native:'+row['name'], name, version, license, row['url'], row['sha256'])
        item['properties'] += properties({'backend': 'cuda' if row.get('cuda_only') else 'all'})
        components.append(item)
    return components, wheels


def macos_components(licenses):
    exact_licenses = {(canonical(row['name']), row['version']): row['license'] for row in licenses.values()}
    wheels = wheel_lock()
    items = [
        component('wheel:'+row['file'], name, row['version'],
                  delivery='build-only' if name in BUILD_ONLY else 'download-during-install',
                  purl=purl('pypi', name, row['version']), license=exact_licenses.get((name, row['version'])),
                  hashes=[row['sha256']],
                  url=f'https://pypi.org/project/{name}/{row["version"]}/')
        for name, row in wheels.items()
    ]
    items.extend([
        native('native:cpython', 'cpython', '3.12.16+20261026', 'PSF-2.0', PYTHON_URL, PYTHON_SHA256),
        native('native:ffmpeg-cli', 'ffmpeg-cli', '8.1.3-2', 'GPL with upstream notices', FFMPEG_CLI_URL, FFMPEG_CLI_SHA256),
        native('native:qt-ffmpeg', 'qt-ffmpeg', '7.1.5', 'LGPL-2.1-or-later', QT_FFMPEG_WHEEL, QT_FFMPEG_WHEEL_SHA256),
        native('native:llama', 'llama.cpp', LLAMA_TAG, 'MIT',
               f'https://github.com/ggml-org/llama.cpp/tree/{LLAMA_COMMIT}', delivery='bundled'),
    ])
    return items, {row['file']: 'all' for row in wheels.values()}


def known_wheel_contents(wheels):
    for row in data('docs/BUNDLED_COMPONENTS.json')['components']:
        files = {unquote(urlsplit(url).path.rsplit('/', 1)[-1]) for url in row['references']}
        matches = sorted(files & wheels.keys())
        if matches:
            yield component('notice:'+row['id'], row['name'], row['version'], license=row['license'],
                            delivery='documented-wheel-content', url=row['references'][0],
                            **{'parent-wheels': ','.join(matches), 'source-scope': row['delivery']})


def model_components():
    for key, model in data('resources/models.lock.json')['models'].items():
        repo = model['repo']
        revision = model['revision']
        ref = 'model:'+key
        parent = component(ref, model['label'], revision, kind='machine-learning-model',
                           delivery='download-on-demand', license=model.get('license'),
                           purl=purl('huggingface', repo, revision), url=f'https://huggingface.co/{repo}')
        parent['components'] = [
            component(ref+':'+item['path'], item['path'], revision, kind='file',
                      delivery='download-on-demand', url=item['url'],
                      hashes=[item['sha256']] if item.get('sha256') else [],
                      **({'git-blob': item['git_blob']} if item.get('git_blob') else {}))
            for item in sorted(model['files'], key=lambda item: item['path'])
        ]
        yield parent


def candidate_files(platform, directory):
    manifest = 'SHA256SUMS.txt' if platform == 'windows-x64' else 'SHA256SUMS-macOS.txt'
    commit = (directory / 'BUILD-COMMIT.txt').read_text(encoding='ascii').strip()
    if not re.fullmatch(r'[0-9a-f]{40}', commit):
        raise ValueError('BUILD-COMMIT.txt does not identify a full Git commit.')
    rows = {}
    for line in (directory / manifest).read_text(encoding='utf-8-sig').splitlines():
        match = re.fullmatch(r'([A-Fa-f0-9]{64})  ([^/\\:]+)', line)
        if not match:
            raise ValueError(f'Invalid checksum row: {line!r}')
        checksum, name = match.groups()
        if name in ('.', '..', manifest, 'BUILD-COMMIT.txt') or name.casefold() in rows:
            raise ValueError(f'Invalid or repeated candidate file: {name}')
        path = directory / name
        if not path.is_file() or path.is_symlink():
            raise ValueError(f'Missing or linked candidate file: {name}')
        with path.open('rb') as stream:
            actual = hashlib.file_digest(stream, 'sha256').hexdigest()
        if actual != checksum.lower():
            raise ValueError(f'Checksum mismatch: {name}')
        rows[name.casefold()] = (name, actual)
    suffix = '-Setup-x64.exe' if platform == 'windows-x64' else '-macOS-arm64-Setup.dmg'
    installer = f'Magister-Verbatim-{__version__}{suffix}'
    required = {installer.casefold()}
    if platform == 'windows-x64':
        required.update(f'magister-verbatim-{__version__}-{x}.zip' for x in ('source', 'licencje'))
    if required - rows.keys():
        raise ValueError(f'Candidate manifest is incomplete: {sorted(required - rows.keys())}')
    bundled = [component('candidate:'+name, name, __version__, kind='file', delivery='bundled',
                         hashes=[sha]) for name, sha in sorted(rows.values())]
    return installer, rows[installer.casefold()][1], commit, bundled


def verify_checkout(commit):
    def git(*args):
        return subprocess.check_output(['git', '-C', str(ROOT), *args], text=True).strip()

    if git('rev-parse', 'HEAD') != commit or git('status', '--porcelain', '--untracked-files=no'):
        raise ValueError('Check out the exact candidate commit with a clean tracked tree.')
    git('ls-files', '--error-unmatch', 'tools/build_sbom.py')


def bom(platform, directory=None):
    licenses = data('resources/windows-wheel-licenses.json')
    components, wheels = windows_components(licenses) if platform == 'windows-x64' else macos_components(licenses)
    components.extend(known_wheel_contents(wheels))
    components.extend(model_components())
    product = {'type': 'application', 'bom-ref': 'magister-verbatim', 'name': APP_NAME,
               'version': __version__, 'licenses': [{'license': {'id': 'MIT'}}]}
    metadata = {'component': product}
    info = {'platform': platform, 'inventory': 'pinned-inputs-and-documented-wheel-content'}
    if directory is not None:
        installer, checksum, commit, delivered = candidate_files(platform, directory)
        verify_checkout(commit)
        product['hashes'] = [{'alg': 'SHA-256', 'content': checksum}]
        components.extend(delivered)
        info.update(candidate=installer, **{'build-commit': commit})
    metadata['properties'] = properties(info)
    return {'$schema': 'http://cyclonedx.org/schema/bom-1.5.schema.json', 'bomFormat': 'CycloneDX',
            'specVersion': '1.5', 'version': 1, 'metadata': metadata,
            'components': sorted(components, key=lambda row: row['bom-ref'])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('platform', choices=PLATFORMS)
    parser.add_argument('output', type=Path)
    parser.add_argument('--candidate', type=Path, help='verify the existing release checksums and bind the inventory to a candidate')
    args = parser.parse_args()
    result = bom(args.platform, args.candidate)
    args.output.write_text(json.dumps(result, indent=2, ensure_ascii=False)+'\n', encoding='utf-8', newline='\n')


if __name__ == '__main__':
    main()
