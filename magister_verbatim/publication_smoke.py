"""Synthetic CPU transcription and review checks for the native installers."""
import argparse
from contextlib import redirect_stdout, redirect_stderr
import json
import os
from pathlib import Path
import re
import sys
import zipfile

WAV = 'fixtures/publication.wav'
SELECTION = {'asr': 'whisper-tiny', 'diarization': None, 'llm': None}
CORRECTION = 'Próba ręcznej korekty Magister Verbatim.'
TOPICS = (r'\bprac\w*', r'\bzawod\w*', r'\blat\w*', r'\bczerw\w*')


def prepare_model(profile):
    from .models import download_models

    download_models(profile, '', lambda *_: None, public_only=True, selection=SELECTION)


def check_transcription(folder, profile, *, fixture=None, on_failure=None):
    from .core import AppError, home, resource, sha
    from .pipeline import Runner, create_job, stage_input
    from .project_diagnostics import write_project_archive
    from .security import deny_external_network

    deny_external_network()
    fixture = resource(WAV).resolve(strict=True) if fixture is None else fixture.resolve(strict=True)
    config = dict(hardware_profile=profile, model_selection=SELECTION, language='pl',
                  text_profile='conservative', clean_enabled=False, channel='mix',
                  speaker_names=['Osoba A', 'Osoba B'], glossary=[], self_test=True)
    job = create_job(fixture, home() / 'self_tests', config)
    try:
        Runner(lambda event: print(event['stage'], event['code'], flush=True)
               if event['code'] != 'progress' else None).run(job)
    except AppError:
        if on_failure is not None:
            on_failure(job)
        raise
    words = stage_input(job, 'asr')['data']['words']
    recognized = ' '.join(word['text'] for word in words).casefold()
    matches = sum(bool(re.search(topic, recognized)) for topic in TOPICS)
    # A technical smoke check for a completed ASR run. Fidelity requires a separate comparison.
    summary = f'Whisper tiny technical smoke: {len(words)} words, {matches} expected topics.'
    if len(words) < 10 or matches < 2:
        raise RuntimeError(summary)
    print(summary, flush=True)
    review_path = check_review(job, folder, write=True)
    protected = (fixture, job / 'config.snapshot.json', job / 'manifest.json', review_path, folder / 'kontrola.docx')
    before = [sha(path) for path in protected]

    damaged = folder / 'invalid.wav'
    damaged.write_bytes(b'Not a WAV')
    failed = create_job(damaged, home() / 'self_tests', config)
    try:
        Runner().run(failed)
    except AppError as error:
        if error.code != 'AUDIO':
            raise
    else:
        raise RuntimeError('The app accepted a damaged WAV.')
    report = folder / 'diagnostics.zip'
    write_project_archive(report, legacy_run=failed)
    with zipfile.ZipFile(report) as package:
        attempt = json.loads(package.read('spis.json'))['attempts'][0]
        if attempt.get('status') != 'failed' or attempt.get('error_code') != 'AUDIO':
            raise RuntimeError('Failed import is missing from the diagnostic archive.')
    if before != [sha(path) for path in protected]:
        raise RuntimeError('The failed import changed the completed project.')
    print('PASS CPU ASR, persisted review, DOCX and AUDIO failure', flush=True)
    return job


def check_review(job, folder, *, write=False):
    from .pipeline import review_inputs, verified_review_audio
    from .review import review_data
    from .review_export import export_docx
    from .review_store import ReviewStore

    def open_review():
        transcript, clean, config = review_inputs(job)
        data = review_data(transcript, clean, config, audio_checks=verified_review_audio(job, transcript, config))
        return data, ReviewStore(job, data)

    if write:
        _, store = open_review()
        try:
            if len(store.state['reviews']) < 2:
                raise RuntimeError('Expected at least two review fragments.')
            store.state['reviews'][0].update(text=CORRECTION, checked=True, note='Test zapisu')
            store.state['revision'] = 1
            store.save(store.state)
        finally:
            store.close()

    data, store = open_review()
    path = folder / 'kontrola.docx'
    try:
        row = store.state['reviews'][0]
        if (row['text'], row['checked'], row['note'], store.state['revision']) != (CORRECTION, True, 'Test zapisu', 1):
            raise RuntimeError('Reopening the project did not preserve the saved review.')
        export_docx(path, data, store.state)
    finally:
        store.close()
    with zipfile.ZipFile(path) as book:
        text = book.read('word/document.xml').decode('utf-8')
        if CORRECTION not in text or 'Kontrola częściowa' not in text:
            raise RuntimeError('The DOCX is missing the exact correction or partial review status.')
        if 'w:instr="PAGE"' not in book.read('word/footer1.xml').decode('utf-8'):
            raise RuntimeError('The DOCX footer is missing page numbering.')
    return store.path


def main():
    from .core import AppError, app_root, cpu_only_installation, home
    from .platform_runtime import MACOS, MAC_PROFILE

    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--prepare-model', action='store_true')
    args = parser.parse_args()
    packaged = (getattr(sys, 'frozen', False)
                or (MACOS and Path(sys.executable).resolve().is_relative_to(app_root() / 'python')))
    if not packaged or not os.environ.get('MAGISTER_VERBATIM_HOME'):
        parser.error('Use the installed application with an explicit dedicated data directory.')
    if not MACOS:
        prepare_executable = Path(sys.executable).stem.lower() == 'magisterverbatim-prepare'
        if prepare_executable != args.prepare_model or not cpu_only_installation():
            parser.error('Use the CPU installation and its model preparation executable to prepare the model.')
    if args.prepare_model and any(home().iterdir()):
        parser.error('Model preparation requires a new data directory.')
    args.output.mkdir(parents=True, exist_ok=False)
    profile = MAC_PROFILE if MACOS else 'C16'
    with (args.output / 'result.log').open('w', encoding='utf-8') as log:
        with redirect_stdout(log), redirect_stderr(log):
            try:
                if args.prepare_model:
                    prepare_model(profile)
                    print('PASS pinned model verified')
                else:
                    if not MACOS:
                        from .security import require_boundary
                        require_boundary()
                    check_transcription(args.output, profile)
            except Exception as error:
                # The runner can publish this log without paths, state or credentials.
                message = error.code if isinstance(error, AppError) else type(error).__name__
                print(f'FAIL {message}', flush=True)
                return 1
    return 0
