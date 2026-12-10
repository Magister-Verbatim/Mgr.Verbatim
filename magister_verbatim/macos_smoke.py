"""Smoke checks for the packaged Apple Silicon preview using only synthetic audio."""
import argparse
import json

from .publication_smoke import WAV, check_transcription
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory


def smoke_command(*args):
    from .core import app_root

    entry = [] if getattr(sys, 'frozen', False) else [str(app_root() / 'app_main.py')]
    return [sys.executable, *entry, '--macos-check', *args]


def check_network(fixture=None):
    from .macos_network import private_socket_directory
    from .platform_runtime import subprocess_options
    from .security import restricted_command

    with private_socket_directory() as allowed, private_socket_directory() as other:
        sibling = str(Path(other) / 'control.sock')
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            listener.bind(sibling)
            listener.listen(1)
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as control:
                control.settimeout(2)
                control.connect(sibling)
                listener.accept()[0].close()
            print('CONTROL: sibling socket accepts connections', flush=True)
            args = smoke_command('--inside-boundary', '--sibling', sibling)
            subprocess.run(restricted_command(args), check=True, timeout=30)
            args += ['--socket-dir', allowed]
            if fixture is not None:
                args += ['--llm-fixture', str(fixture)]
            subprocess.run(restricted_command(args, socket_dir=allowed), check=True, timeout=360,
                           **subprocess_options())


def inside_boundary(args):
    from .macos_network import expect_denial
    from .security import require_boundary

    require_boundary(socket_dir=args.socket_dir)
    if args.sibling is not None:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as peer:
            peer.settimeout(2)
            expect_denial(lambda: peer.connect(args.sibling), 'Unix connect outside the worker directory')
    print('Sandbox passed (' + ('private Unix socket' if args.socket_dir else 'no IPC') + ')', flush=True)
    if args.llm_fixture is not None:
        check_llama(args.llm_fixture)
    return 0


def check_llama(fixture):
    from .engines import LlamaServer
    from .platform_runtime import MAC_PROFILE

    schema = {
        'type': 'object',
        'properties': {'unit_id': {'enum': ['smoke']}, 'text': {'enum': ['OK']}},
        'required': ['unit_id', 'text'],
        'additionalProperties': False,
    }
    with LlamaServer(MAC_PROFILE, {'llm': 'bielik-4.5B'}, model_file=fixture) as server:
        denied = server.session.post(server.url('/tokenize'), json={'content': 'smoke'},
                                     headers={'Authorization': 'Bearer invalid'}, timeout=5)
        if denied.status_code != 401:
            raise RuntimeError('The local API did not reject an invalid key.')
        _, response = server.complete([{'role': 'user', 'content': 'Return the requested JSON.'}],
                                      'smoke', 128, schema=schema)
        if json.loads(response['content']) != {'unit_id': 'smoke', 'text': 'OK'}:
            raise RuntimeError('The local model did not return the expected JSON.')
    print('Authenticated local inference passed', flush=True)


def check_ui(folder):
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    os.environ.setdefault('QT_MEDIA_BACKEND', 'ffmpeg')
    from PySide6 import QtCore, QtMultimedia, QtWidgets
    from . import APP_NAME, __version__
    from .appearance import apply_appearance
    from .core import resource
    from .desktop import MainWindow
    from .gui import init_fonts
    from .prepare_gui import PrepareWindow
    from .platform_runtime import MAC_PROFILES

    readme = resource('README.md').read_text(encoding='utf-8-sig')
    if readme.splitlines()[:1] != [f'# {APP_NAME} {__version__}']:
        raise RuntimeError('The installed README does not identify this app version.')

    app = QtWidgets.QApplication(sys.argv[:1])
    init_fonts()
    apply_appearance(app)
    media_log = []
    QtCore.QLoggingCategory.setFilterRules('qt.multimedia.ffmpeg=true')
    previous_handler = QtCore.qInstallMessageHandler(
        lambda mode, context, message: media_log.append(message)
        if context.category == 'qt.multimedia.ffmpeg' else None)
    output = QtMultimedia.QAudioOutput()
    player = QtMultimedia.QMediaPlayer()
    player.setAudioOutput(output)
    event_loop = QtCore.QEventLoop()
    player.mediaStatusChanged.connect(lambda status: event_loop.quit()
                                      if status in (player.MediaStatus.LoadedMedia, player.MediaStatus.InvalidMedia)
                                      else None)
    player.setSource(QtCore.QUrl.fromLocalFile(str(resource('fixtures/selftest.wav'))))
    if player.mediaStatus() == player.MediaStatus.LoadingMedia:
        QtCore.QTimer.singleShot(10000, event_loop.quit)
        event_loop.exec()
    QtCore.qInstallMessageHandler(previous_handler)
    if player.mediaStatus() != player.MediaStatus.LoadedMedia or player.duration() <= 0:
        raise RuntimeError(f'Qt Multimedia could not load the WAV fixture: {player.errorString()}')
    if not any('FFmpeg version 7.1.5' in message for message in media_log):
        raise RuntimeError(f'Qt Multimedia did not load FFmpeg 7.1.5: {media_log}')
    player.setPlaybackRate(0.75)
    if player.playbackRate() != 0.75:
        raise RuntimeError('Qt Multimedia did not retain the playback rate.')
    desktop, models = MainWindow(), PrepareWindow()
    def options(box):
        return {box.itemData(i) for i in range(box.count())}
    if options(desktop.hardware) != set(MAC_PROFILES) or options(models.profile) != set(MAC_PROFILES):
        raise RuntimeError('The Mac processing profiles are missing.')
    for window, name in ((desktop, 'main'), (models, 'models')):
        window.resize(1024, 700)
        window.show()
        app.processEvents()
        if not window.grab().save(str(folder / f'{name}.png')):
            raise RuntimeError(f'Could not capture {name} window.')
        window.close()


def diagnose_export(job):
    from .core import home, read_json, resource, sha
    from .worker import main as run_worker

    job = job.resolve()
    fixture = resource(WAV).resolve(strict=True)
    if job.parent != home().resolve() / 'self_tests':
        raise RuntimeError('Expected a synthetic job in the self-test directory.')
    config = read_json(job / 'config.snapshot.json')
    if (config.get('self_test') is not True or config.get('source_path') != str(fixture)
            or config.get('source_sha256') != sha(fixture)):
        raise RuntimeError('Expected the bundled synthetic recording.')
    with TemporaryDirectory(prefix='smoke-', dir=job / 'stages' / 'export') as output:
        return run_worker(['--stage', 'export', '--run', str(job), '--output', output],
                          raise_failures=True)


def report_stage_failure(job):
    from .core import read_json
    from .pipeline import project_file
    from .security import restricted_command

    stages = read_json(job / 'manifest.json')['data']['stages']
    for stage, entry in stages.items():
        if entry['status'] != 'failed':
            continue
        path = project_file(job, entry['directory']) / 'error.json'
        error = read_json(path) if path.is_file() else {}
        print(f"Synthetic {stage} failed: {entry['error_code']} ({error.get('exception_type', 'no worker report')})",
              flush=True)
        if stage == 'export':
            print('Replaying synthetic export in the sandbox to report the original error.', flush=True)
            command = restricted_command(smoke_command('--diagnose-export', str(job)))
            result = subprocess.run(command, timeout=60, check=False)
            if result.returncode == 0:
                print('The synthetic export replay succeeded.', flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--inside-boundary', action='store_true')
    parser.add_argument('--network-only', action='store_true')
    parser.add_argument('--socket-dir', type=Path)
    parser.add_argument('--sibling')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--llm-fixture', type=Path)
    parser.add_argument('--diagnose-export', type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if sys.platform != 'darwin':
        parser.error('These checks require macOS.')
    if args.inside_boundary:
        return inside_boundary(args)
    if args.network_only:
        check_network()
        return 0
    from .core import app_root
    if not (getattr(sys, 'frozen', False)
            or Path(sys.executable).resolve().is_relative_to(app_root() / 'python')):
        parser.error('Run these checks using the packaged or installed .app.')
    if args.diagnose_export is not None:
        return diagnose_export(args.diagnose_export)
    if args.output is None or args.llm_fixture is None:
        parser.error('--output and --llm-fixture are required')
    fixture = args.llm_fixture.resolve(strict=True)
    args.output.mkdir(parents=True, exist_ok=True)

    from .hardware import require_supported_cpu

    require_supported_cpu()
    check_network(fixture)
    check_llama(fixture)
    import ctranslate2
    from onnxruntime import get_available_providers
    import torch
    from pyannote.audio.core.io import Audio
    from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor

    if ('int8' not in ctranslate2.get_supported_compute_types('cpu')
            or 'CPUExecutionProvider' not in get_available_providers()):
        raise RuntimeError('The native ASR CPU backends are missing.')
    if Wav2Vec2Processor is None or Wav2Vec2ForCTC is None:
        raise RuntimeError('The wav2vec dependencies are missing.')
    waveform, rate = Audio(sample_rate=16000)({'waveform': torch.zeros((1, 32000)), 'sample_rate': 32000})
    if tuple(waveform.shape) != (1, 16000) or rate != 16000:
        raise RuntimeError('The pyannote in-memory audio path is unavailable.')
    from .platform_runtime import MAC_PROFILE

    check_transcription(args.output, MAC_PROFILE, on_failure=report_stage_failure)
    check_ui(args.output)
    print('Apple Silicon bundle checks passed', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
