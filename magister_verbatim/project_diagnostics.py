"""Write a project-scoped ZIP containing JSON diagnostic data."""

import contextlib
import io
import json
import math
import os
import re
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from jsonschema.exceptions import ValidationError

from . import BUILD, __version__
from .core import AppError, error_code, now, read_json, signature
from .editing import PROFILES
from .pipeline import STAGES, project_file, project_snapshot, read_stage
from .project_catalog import read_project, transcription_lock
from .projects import project_guard
from .queue_state import saved_queues


CONFIG = (
    'language', 'channel', 'audio_stream', 'suppress_crosstalk', 'hardware_profile',
    'text_profile', 'text_profiles', 'clean_enabled', 'model_selection', 'glossary_selected',
)
PROJECTION = {
    'recording': ('duration', 'channels', 'sample_rate', 'audio_stream', 'transform',
                  'peak', 'crosstalk_processing', 'source_size'),
    'asr': ('words', 'segments', 'result_kind', 'model', 'device', 'compute_type', 'parameters',
            'confidence_kind', 'speaker_mode', 'audio_processing', 'engine', 'timestamp_precision',
            'decoder_diagnostics'),
    'diarization': ('regular', 'exclusive', 'model', 'parameters', 'result_kind', 'disabled'),
    'transcript_asr': ('words', 'turns', 'source_turns', 'speakers_by_first_occurrence',
                       'result_kind', 'speaker_mode', 'audio_processing', 'source_asr_artifact_id',
                       'copy_decisions', 'excluded_word_ids', 'assignment_rule'),
    'clean': ('units', 'profile', 'model', 'status', 'result_kind', 'protocol_version',
              'generation', 'fidelity', 'metrics', 'variants', 'profiles'),
}
PRIVATE_FIELDS = frozenset((
    'path', 'working_audio', 'review_audio', 'channel_audio', 'original_channel_audio', 'channel_inputs',
    'memory', 'memory_enabled', 'memory_snapshot', 'memory_calls', 'memory_added_tokens',
    'token', 'hf_token', 'authorization', 'glossary',
))
READ_ERRORS = (AppError, OSError, ValueError, KeyError, TypeError, AttributeError, ValidationError)


class ArchiveWriteError(RuntimeError):
    pass


def select(value, fields):
    return {key: value[key] for key in fields if key in value}


def diagnostic_values(value):
    if isinstance(value, dict):
        return {key: diagnostic_values(item) for key, item in value.items()
                if key not in PRIVATE_FIELDS and not key.endswith('_path')}
    if isinstance(value, list):
        return [diagnostic_values(item) for item in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def write_json(archive, name, value):
    try:
        with archive.open(name, 'w', force_zip64=True) as file:
            with io.TextIOWrapper(file, encoding='utf-8', newline='\n') as stream:
                json.dump(diagnostic_values(value), stream, ensure_ascii=False, allow_nan=False, indent=2)
                stream.write('\n')
    except OSError as error:
        raise ArchiveWriteError() from error


def write_checkpoints(archive, prefix, run, folder, files, fields):
    for path in files:
        try:
            source = project_file(run, path)
            if not source.is_relative_to(folder):
                continue
            saved = read_json(source)
            payload = saved['payload']
            if signature(payload) != saved['sha256']:
                continue
            value = select(payload['value'], fields)
        except READ_ERRORS:
            continue
        if value:
            write_json(archive, prefix + '/' + path.relative_to(folder).as_posix(), value)


def llm_trace(trace, legacy_memory):
    value = select(trace, ('status', 'http_status', 'prompt_tokens_local', 'duration'))
    messages = []
    examples_omitted = False
    for message in trace.get('messages', []):
        if not isinstance(message, dict) or not isinstance(message.get('content'), str):
            continue
        content = message['content']
        if message.get('role') == 'user':
            try:
                payload = json.loads(content)
            except ValueError:
                if legacy_memory:
                    content = ''
                    examples_omitted = True
            else:
                if isinstance(payload, dict) and 'pamiec_przykladow' in payload:
                    del payload['pamiec_przykladow']
                    content = json.dumps(payload, ensure_ascii=False)
                    examples_omitted = True
        messages.append(dict(role=message.get('role'), content=content))
    value['messages'] = messages
    request = trace.get('request', {})
    value['request'] = select(request, ('n_predict', 'temperature', 'seed', 'json_schema', 'stream'))
    if not legacy_memory and not examples_omitted and isinstance(request.get('prompt'), str):
        value['request']['prompt'] = request['prompt']
    response = trace.get('response')
    if not isinstance(response, dict) and isinstance(trace.get('raw_body'), str):
        try:
            response = json.loads(trace['raw_body'])
        except ValueError:
            if not legacy_memory and not examples_omitted:
                value['response_text'] = trace['raw_body']
    if isinstance(response, dict):
        fields = ('tokens_predicted', 'tokens_evaluated', 'truncated', 'stop', 'stop_type', 'timings')
        value['response'] = select(response, fields if examples_omitted else (*fields, 'content'))
    if examples_omitted or legacy_memory:
        value['legacy_examples_omitted'] = True
    return value


def run_files(archive, prefix, path, details):
    manifest, config = project_snapshot(path)
    data = manifest['data']
    details.update(run_id=manifest['run_id'], status=details.get('status') or data.get('status'),
                   application=config.get('application'), build=config.get('build'),
                   configuration=select(config, CONFIG))
    if not details.get('error_code') and data.get('error_code'):
        details['error_code'] = data['error_code']
    stages = data['stages']
    details['stages'] = {stage: select(stages[stage], ('status', 'started_at', 'ended_at', 'duration',
                                                       'error_code', 'reason', 'result_kind'))
                         for stage in STAGES if stage in stages}
    for stage in STAGES:
        entry = stages.get(stage)
        if not entry:
            continue
        try:
            stage_directory = project_file(path, entry['directory']) if entry.get('directory') else None
            if stage_directory and not stage_directory.is_relative_to(Path(path).resolve() / 'stages' / stage):
                raise AppError('STATE')
            if entry.get('status') == 'completed' and stage != 'export':
                result = read_stage(entry, path)
                kind = result['artifact_type']
                projection = dict(select(result, ('schema_version', 'artifact_type', 'artifact_id',
                                                  'recording_id', 'run_id', 'created_at', 'inputs')),
                                  data=select(result['data'], PROJECTION[kind]))
                write_json(archive, prefix + f'/{stage}.json', projection)
            if not stage_directory:
                continue
            error_file = project_file(path, stage_directory / 'error.json')
            if error_file.is_file():
                error = read_json(error_file)
                write_json(archive, prefix + f'/{stage}-error.json', select(error, ('error_code', 'exception_type')))
            if stage == 'asr' and entry.get('status') != 'completed':
                decoder = project_file(path, stage_directory / 'decoder')
                journals = sorted(item for item in decoder.glob('**/*.json')
                                  if re.fullmatch(r'[a-f0-9]{64}\.json|\d{8}\.json', item.name))
                write_checkpoints(archive, prefix + '/asr-postep', path, decoder, journals,
                                  ('segments', 'words', 'state', 'blocks', 'tokens'))
            if stage == 'clean':
                for variant in PROFILES:
                    folder = project_file(path, stage_directory / variant)
                    traces = sorted(folder.glob('*.json'))
                    if entry.get('status') != 'completed':
                        units = [trace for trace in traces if re.fullmatch(r'[A-Za-z0-9_-]+\.json', trace.name)]
                        write_checkpoints(archive, prefix + f'/llm/{variant}/postep', path, folder, units, ('unit',))
                    for trace in traces:
                        if not re.fullmatch(r'[A-Za-z0-9_-]+\.(?:attempt-[0-9]+|context-check)\.json', trace.name):
                            continue
                        try:
                            source = project_file(path, trace)
                            if not source.is_relative_to(folder):
                                raise AppError('STATE')
                            value = llm_trace(read_json(source), bool(config.get('memory_enabled')))
                        except READ_ERRORS:
                            details.setdefault('unavailable_traces', []).append(variant + '/' + trace.name)
                            continue
                        write_json(archive, prefix + f'/llm/{variant}/{trace.name}', value)
        except READ_ERRORS:
            details.setdefault('unavailable_stages', []).append(stage)


def write_project_archive(destination, *, project_id=None, legacy_run=None):
    destination = Path(destination)
    guard = transcription_lock(project_id) if project_id else contextlib.nullcontext()
    temporary = None
    try:
        with guard:
            name = Path(legacy_run).name if legacy_run else ''
            attempts = []
            recordings = {}
            if project_id:
                project = read_project(project_id)
                name = project['name']
                recordings = {row['row_id']: dict(id=row['row_id'], name=Path(row['path']).name,
                                                  audio_stream=row.get('stream'), channels=row.get('channels'))
                              for row in project['recordings']}
                for _, queue in saved_queues():
                    data = queue['data']
                    if data.get('project_id') != project_id:
                        continue
                    for index, entry in enumerate(data['jobs'], 1):
                        attempts.append((entry, dict(
                            select(entry, ('status', 'error_code', 'warning_code', 'stage')),
                            id=f"{queue['run_id']}-{index}", created_at=queue['created_at'],
                            recording=entry.get('row_id'), build=data.get('build'),
                            configuration=dict(select(data['configuration'], CONFIG),
                                               audio_stream=entry.get('audio_stream')))))
            elif legacy_run:
                attempts.append((dict(run=legacy_run), dict(id='legacy', recording='legacy')))
            else:
                raise AppError('PROJECT_MISSING')
            with tempfile.NamedTemporaryFile(dir=destination.parent, suffix='.zip', delete=False) as stream:
                temporary = Path(stream.name)
                with ZipFile(stream, 'w', compression=ZIP_DEFLATED) as archive:
                    summaries = []
                    for number, (entry, details) in enumerate(attempts, 1):
                        prefix = f'proby/{number:04d}'
                        first_file = len(archive.filelist)
                        row_id = details['recording']
                        if row_id and row_id not in recordings:
                            path = entry.get('source') or entry.get('run') or ''
                            recordings[row_id] = dict(id=row_id, name=Path(path).name,
                                                      audio_stream=entry.get('audio_stream'))
                        if entry.get('run'):
                            try:
                                with project_guard(entry['run']):
                                    run_files(archive, prefix, entry['run'], details)
                            except READ_ERRORS:
                                details['files_unavailable'] = True
                        summary_path = prefix + '/proba.json'
                        details['files'] = [row.filename for row in archive.filelist[first_file:]] + [summary_path]
                        write_json(archive, summary_path, details)
                        summaries.append(select(details, ('id', 'recording', 'status', 'error_code', 'warning_code', 'files')))
                    write_json(archive, 'spis.json', dict(
                        format='magister_verbatim.project_diagnostics', schema_version=1, created_at=now(),
                        application=__version__, build=BUILD, project=name, project_id=project_id,
                        recordings=list(recordings.values()), attempts=summaries))
            os.replace(temporary, destination)
    except ArchiveWriteError as error:
        raise AppError(error_code(error.__cause__, 'PROJECT_EXPORT')) from None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return str(destination)
