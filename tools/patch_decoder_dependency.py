"""MIT faster-whisper adapter for internal prepared WAV; excludes GPL PyAV."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parents[1]
ORIGINAL_SHA256 = '60a1d8638f718cbf6d245aed3e5a5aa61c1f822a0b0fe9b48a7c928d47c23909'
ADAPTER = """# Magister Verbatim internal WAV adapter, 2026-10-22. MIT, see faster-whisper LICENSE.
# Original pad_or_trim retained verbatim. File decoding is limited to prepared PCM WAV.
import numpy as np
def decode_audio(input_file,sampling_rate=16000,split_stereo=False):
    import soundfile as sf
    audio,rate=sf.read(input_file,dtype='float32',always_2d=True)
    if rate!=sampling_rate:raise ValueError('Magister Verbatim expects a prepared WAV at the model sample rate')
    if split_stereo:
        if audio.shape[1]!=2:raise ValueError('Expected stereo')
        return audio[:,0],audio[:,1]
    return audio.mean(axis=1)

"""


def digest(data):
    return hashlib.sha256(data).hexdigest()


def patch(target, cache, notices):
    current = target.read_bytes()
    adapted = current.startswith(b'# Magister Verbatim internal WAV adapter')
    # The previous script used text mode, which can record CRLF in its cache.
    original = cache.read_bytes().replace(b'\r\n', b'\n') if adapted else current
    if digest(original) != ORIGINAL_SHA256:
        raise ValueError('Nieoczekiwana wersja oryginalnego audio.py.')
    replacement = ADAPTER.encode('utf-8') + original[original.index(b'def pad_or_trim'):]
    if adapted and current.replace(b'\r\n', b'\n') != replacement:
        raise ValueError('Nieoczekiwana zawartość istniejącej adaptacji audio.py.')

    if not adapted:
        cache.parent.mkdir(exist_ok=True)
        cache.write_bytes(original)
    (notices / 'faster-whisper-audio-original.py.txt').write_bytes(original)
    (notices / 'dependency.patch.json').write_text(json.dumps({
        'package': 'faster-whisper', 'version': '1.2.1', 'file': 'audio.py',
        'original_sha256': ORIGINAL_SHA256, 'patched_sha256': digest(replacement),
        'purpose': 'internal prepared WAV decoding without PyAV; pad_or_trim unchanged',
    }, indent=2), encoding='utf-8')
    if not adapted:
        with NamedTemporaryFile(dir=target.parent, delete=False) as stream:
            staged = Path(stream.name)
            try:
                stream.write(replacement)
                stream.close()
                staged.chmod(target.stat().st_mode)
                staged.replace(target)
            finally:
                stream.close()
                staged.unlink(missing_ok=True)


def main():
    spec = importlib.util.find_spec('faster_whisper')
    if spec is None or spec.origin is None:
        raise SystemExit('Nie znaleziono faster-whisper. Łatki nie zastosowano.')
    target = Path(spec.origin).parent / 'audio.py'
    cache = Path(sys.prefix) / 'magister-verbatim-build-notices/faster-whisper-original.py.txt'
    try:
        patch(target, cache, ROOT / 'resources')
    except (OSError, ValueError) as error:
        raise SystemExit(f'Nie przygotowano łatki faster-whisper: {error}') from error
    print('Internal WAV adapter ready')


if __name__ == '__main__':
    main()
