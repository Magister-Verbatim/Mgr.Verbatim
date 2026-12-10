"""Identity and approval checks for the macOS CPython 3.12 arm64 wheels."""
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
MAC = ROOT / 'packaging/macos'
BUILD_ONLY = {'av', 'torchcodec'}


def wheel_lock():
    versions = {}
    for line in (MAC / 'requirements.lock.txt').read_text(encoding='utf-8').splitlines():
        if line and not line.startswith('#'):
            name, version = line.split('==', 1)
            if name in versions:
                raise ValueError(f'Duplicate macOS requirement: {name}')
            versions[name] = version

    def unique(pairs):
        values = dict(pairs)
        if len(values) != len(pairs):
            raise ValueError('Duplicate entry in the macOS hash lock.')
        return values

    approved = json.loads((MAC / 'requirements.hashes.json').read_text(encoding='utf-8'),
                          object_pairs_hook=unique)
    if approved.keys() != versions.keys():
        raise ValueError(f'macOS requirements and hash lock disagree: {sorted(approved.keys() ^ versions.keys())}')
    for name, row in approved.items():
        file = row['file']
        if (row['version'] != versions[name] or not re.fullmatch(r'[A-Za-z0-9._+-]+\.whl', file)
                or not file.casefold().startswith(f"{name.replace('-', '_')}-{row['version']}-".casefold())
                or not re.fullmatch(r'[0-9a-f]{64}', row['sha256'])):
            raise ValueError(f'Invalid approved macOS wheel: {name}')
    return approved


def runtime_wheels(report):
    approved = wheel_lock()
    found = {}
    for entry in json.loads(report.read_text(encoding='utf-8'))['install']:
        meta = entry['metadata']
        name = re.sub(r'[-_.]+', '-', meta['name']).lower()
        pin = approved.get(name)
        info = entry['download_info']
        url = info['url']
        location = urlsplit(url)
        checksum = info['archive_info']['hashes']['sha256']
        filename = location.path.rsplit('/', 1)[-1]
        if (name in found or pin is None or meta['version'] != pin['version']
                or filename != pin['file'] or checksum != pin['sha256']
                or location.scheme != 'https' or location.netloc != 'files.pythonhosted.org'
                or location.query or location.fragment):
            raise ValueError(f'Unexpected runtime wheel for {name}.')
        found[name] = f'{url} --hash=sha256:{checksum}'
    if found.keys() != approved.keys():
        raise ValueError(f'macOS wheel report differs from the lock: {sorted(found.keys() ^ approved.keys())}')
    return ''.join(found[name] + '\n' for name in sorted(found.keys() - BUILD_ONLY))
