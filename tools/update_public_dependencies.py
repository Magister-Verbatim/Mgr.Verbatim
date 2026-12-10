"""Render the GitHub download catalog from the installer and model locks."""
import argparse
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / 'docs/DEPENDENCIES.md'
VC_REDIST_URL = 'https://aka.ms/vc14/vc_redist.x64.exe'


def load(name):
    return json.loads((ROOT / name).read_text(encoding='utf-8'))


def row(*columns):
    return '| ' + ' | '.join(str(value).replace('|', '\\|').replace('\n', ' ') for value in columns) + ' |'


def catalog():
    lock = load('resources/windows-dependencies.lock.json')
    wheels = load('resources/windows-wheel-licenses.json')
    models = load('resources/models.lock.json')['models']
    credits = load('resources/licenses/models/ATTRIBUTIONS.json')
    downloads = lock['wheels'] + lock['cpu_wheels']
    assert set(wheels) == {item['file'] for item in downloads}
    assert set(credits) == set(models)
    out = [
        '# Pobrania Magister Verbatim dla Windows x64',
        '',
        'Wykaz powstaje z blokad instalatora i kreatora modeli. Każdy odsyłacz „Pobranie” wskazuje URL używany przez program. '
        'Serwer może przekierować pobranie do swojej infrastruktury. Sumy SHA-256 i identyfikatory Git blob są w przypiętych blokadach.',
        '',
        'Oddzielny [wykaz składników pośrednich](BUNDLED_COMPONENTS.json) obejmuje między innymi biblioteki wewnątrz kół, '
        'silników i środowiska wykonawczego. Wyjaśnienie zakresu i odsyłacze do pełnych not są w [THIRD_PARTY.md](../THIRD_PARTY.md).',
        '',
        '## Instalator i budowa lokalna',
        '',
        '[Blokada Windows oraz SHA-256](../resources/windows-dependencies.lock.json). Pakiety oznaczone „budowa” mogą być potrzebne '
        'w środowisku przygotowania, choć nie trafiają do programu jako jego silniki, np. PyAV i TorchCodec.',
        '',
        row('Składnik', 'Wersja', 'Licencja lub warunki dostawcy', 'Artefakt i pobranie', 'Informacje dostawcy'),
        row('---', '---', '---', '---', '---'),
    ]
    native_metadata = {
        'python': ('CPython od Astral', '3.12.16 / 20261026', 'PSF-2.0 i noty składników',
                   'https://github.com/astral-sh/python-build-standalone/releases/tag/20261026'),
        'ffmpeg': ('FFmpeg i ffprobe CLI', 'n8.1.3-27-g8dca1586f4', 'LGPL z --enable-version3 i noty składników',
                   'https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/tag/autobuild-2026-10-31-12-59'),
        'cudart-llama-bin-win-cuda-13.4-x64.zip': ('CUDA dla llama.cpp', '13.4', 'Warunki NVIDIA CUDA',
                                                'https://docs.nvidia.com/cuda/archive/13.4.1/eula/index.html'),
        'llama-b11815-bin-win-cpu-x64.zip': ('llama.cpp CPU', 'b11815', 'MIT i noty składników',
                                           'https://github.com/ggml-org/llama.cpp/releases/tag/b11815'),
        'llama-b11815-bin-win-cuda-13.4-x64.zip': ('llama.cpp CUDA', 'b11815 / CUDA 13.4',
            'MIT, warunki komponentów i NVIDIA CUDA', 'https://github.com/ggml-org/llama.cpp/releases/tag/b11815'),
    }
    for item in [lock['python'], *lock['native']]:
        name, version, terms, source = native_metadata[item['name']]
        out.append(row(name, version, terms, f"`{item['file']}` · [Pobranie]({item['url']})", f'[Źródło]({source})'))
    out.append(row('Microsoft Visual C++ Redistributable x64', 'aktualny kanał Microsoft',
                   'Warunki Microsoft, pobranie warunkowe i weryfikacja Authenticode', f'[Pobranie]({VC_REDIST_URL})',
                   '[Warunki](https://visualstudio.microsoft.com/license-terms/vs2026-ga-visualcpp-v14-redist-runtime/)'))
    for item in sorted(downloads, key=lambda item: wheels[item['file']]['name'].casefold()):
        info = wheels[item['file']]
        suffix = ' (budowa)' if info['name'].lower() in ('av','torchcodec') else ''
        out.append(row(info['name']+suffix, info['version'], info['license'],
                       f"`{item['file']}` · [Pobranie]({item['url']})", f"[Źródło]({info['source']})"))

    out += ['', '## Kreator modeli', '',
            '[Blokada modeli](../resources/models.lock.json) · [Teksty i atrybucje](../resources/licenses/models). '
            'Kreator pobiera wybrane modele. Dostęp do Community-1 wymaga osobnej decyzji dostawcy i tokena odczytu. '
            'Dla Bielika 3 obowiązuje dodatkowy [regulamin SpeakLeash](https://www.bielik.ai/regulamin/).', '',
            row('Model', 'Rewizja', 'Autor i konwersja', 'Licencja', 'Źródło i pliki pobierane'),
            row('---', '---', '---', '---', '---')]
    for key, model in models.items():
        info = credits[key]
        links = [f"[Autor lub model bazowy]({info['source']})", f"[Repozytorium pobrania]({info['download_repository']})"]
        links.extend(f"[{spec['path']}]({spec['url']})" for spec in model['files'])
        out.append(row(model['label'], f"`{model['revision']}`", info['authors'], info['license'], ' · '.join(links)))
    return '\n'.join(out)+'\n'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    expected = catalog()
    if args.check:
        if CATALOG.read_text(encoding='utf-8') != expected:
            raise SystemExit('Refresh docs/DEPENDENCIES.md with tools/update_public_dependencies.py')
    else:
        CATALOG.write_text(expected, encoding='utf-8', newline='\n')
