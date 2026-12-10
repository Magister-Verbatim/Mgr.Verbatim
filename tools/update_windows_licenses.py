"""Record license declarations from the pinned Windows wheels."""

import argparse
from email.parser import BytesParser
from hashlib import file_digest
import json
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
WHEEL_LICENSES = {
    'pyannote-audio': 'MIT', 'pyannote-core': 'MIT', 'pyannote-database': 'MIT',
    'pyannote-metrics': 'MIT', 'pyannote-pipeline': 'MIT', 'pyannoteai-sdk': 'MIT',
    'torchcodec': 'BSD-3-Clause',
}
TOOL_LICENSES = {
    'pyinstaller': ('GPL-2.0-or-later z wyjątkiem dla budowanych aplikacji. Wybrane pliki Apache-2.0.',
                    'https://pyinstaller.org/en/v{version}/license.html'),
    'pyinstaller-hooks-contrib': ('GPL-2.0-or-later. Haki dołączane do aplikacji Apache-2.0.',
                                  'https://github.com/pyinstaller/pyinstaller-hooks-contrib/blob/v{version}/LICENSE'),
}


def wheel_license(metadata):
    expression = metadata.get('License-Expression')
    if expression:
        return expression
    classifiers = [value.rsplit(' :: ', 1)[-1] for value in metadata.get_all('Classifier', [])
                   if value.startswith('License ::')]
    if classifiers:
        return ' / '.join(classifiers)
    license_text = (metadata.get('License') or '').strip()
    if license_text and len(license_text) <= 100 and license_text.upper() != 'UNKNOWN':
        return license_text
    name = metadata['Name'].lower()
    if name in WHEEL_LICENSES:
        return WHEEL_LICENSES[name]
    raise ValueError(f'Check the publisher license for {name} {metadata["Version"]}')


def generate(cache):
    lock = json.loads((ROOT / 'resources/windows-dependencies.lock.json').read_text(encoding='utf-8'))
    catalog = {}
    for row in lock['wheels'] + lock['cpu_wheels']:
        path = cache / row['file']
        with path.open('rb') as stream:
            if file_digest(stream, 'sha256').hexdigest() != row['sha256']:
                raise ValueError(f'Wrong wheel hash: {path.name}')
        with ZipFile(path) as archive:
            filename = next(name for name in archive.namelist() if name.endswith('.dist-info/METADATA'))
            metadata = BytesParser().parsebytes(archive.read(filename))
        name, version = metadata['Name'], metadata['Version']
        url = row['url'] if urlsplit(row['url']).hostname != 'files.pythonhosted.org' else f'https://pypi.org/project/{name}/{version}/'
        if name.lower() in TOOL_LICENSES:
            license_text, template = TOOL_LICENSES[name.lower()]
            url = template.format(version=version)
        else:
            license_text = wheel_license(metadata)
        catalog[row['file']] = {'name': name, 'version': version, 'license': license_text, 'source': url}
    (ROOT / 'resources/windows-wheel-licenses.json').write_text(
        json.dumps(catalog, ensure_ascii=False, indent=2) + '\n', encoding='utf-8',
    )


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('verified_cache', type=Path)
    generate(parser.parse_args().verified_cache)
