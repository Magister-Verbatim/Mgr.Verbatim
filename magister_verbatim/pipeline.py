from __future__ import annotations
import hashlib, json, os, re, subprocess, sys, threading, time
from contextlib import nullcontext
from pathlib import Path
from . import __version__, BUILD, PRODUCT_ID
from .core import AppError, artifact, app_root, candidate_model_root, error_code, home, job_lock, model_registry, now, read_json, require_local, sha, signature, uid, validate_artifact, write_json
from .processes import ProcessJob
from .platform_runtime import MACOS, subprocess_options

STAGES=['import','asr','diarization','merge','clean','export']

def selected_text_profiles(config):
    from .editing import PROFILES
    if not config.get('clean_enabled',True):return []
    selected=config.get('text_profiles',[config.get('text_profile','conservative')])
    if not isinstance(selected,list) or not selected or any(p not in PROFILES for p in selected):raise AppError('TEXT_PROFILES')
    return list(dict.fromkeys(selected))

def clean_variants(transcript,recording,config,out,progress,cancelled):
    """Share immutable ASR; isolate each profile's prompts and checkpoints."""
    from .engines import clean
    profiles=selected_text_profiles(config);variants={}
    for index,profile in enumerate(profiles):
        if cancelled():raise AppError('CANCELLED')
        folder=Path(out)/profile;folder.mkdir(parents=True,exist_ok=True)
        cfg=dict(config,text_profile=profile)
        variants[profile]=clean(transcript,config['hardware_profile'],profile,folder,
            lambda value,i=index:progress((i+value)/len(profiles)),cancelled,cfg,recording)
        validate_artifact(variants[profile])
    if not variants:raise AppError('TEXT_PROFILES')
    if len(variants)==1:return next(iter(variants.values()))
    return artifact('clean',transcript['recording_id'],transcript['run_id'],
                    {'variants':variants,'profiles':profiles,'status':'completed'})

def create_job(source,output_root,configuration,*,expected_source_hash=None):
    selected_text_profiles(configuration)
    from .asr_backends import validate_asr_options
    from .core import job_models
    models=model_registry()
    selection=job_models(configuration)
    validate_asr_options(configuration,models['models'][selection['asr']])
    source=require_local(source);folder=Path(output_root).resolve()
    if str(folder).startswith('\\\\'):raise AppError('INPUT')
    source_hash=sha(source)
    if expected_source_hash is not None and source_hash!=expected_source_hash:
        raise AppError('SOURCE_CHANGED')
    folder.mkdir(parents=True,exist_ok=True)
    run_id=uid('run');recording_id='rec_'+source_hash[:24]
    stem = source.stem[:70]
    if MACOS:
        stem = stem.replace(':', '_').encode('utf-8')[:200].decode('utf-8', errors='ignore')
    run=folder/(stem+'_'+run_id[-12:]);run.mkdir(exist_ok=False)
    config=dict(configuration,source_path=str(source),source_sha256=source_hash,
                recording_id=recording_id,run_id=run_id,application=__version__,build=BUILD,product_id=PRODUCT_ID,
                models=models,protocol_version='1.2',model_selection=selection)
    write_json(run/'config.snapshot.json',config)
    manifest=artifact('manifest',recording_id,run_id,{'configuration':config,'configuration_sha256':signature(config),
                      'stages':{},'status':'queued','requested_outputs':['ASR','CLEAN','CHANGES'] if config.get('clean_enabled',True) else ['ASR'],
                      'products':{},'created_at':now()})
    validate_artifact(manifest);write_json(run/'manifest.json',manifest)
    return run

def command(stage,run,output,*,test_model_root=None,socket_dir=None):
    args=['--stage',stage,'--run',str(run),'--output',str(output)]
    if test_model_root is not None:args+=['--test-model-root',str(test_model_root)]
    if socket_dir is not None:args+=['--socket-dir',str(socket_dir)]
    from .security import restricted_command
    if getattr(sys, 'frozen', False):
        if MACOS:
            return restricted_command([sys.executable, '--worker', *args], socket_dir=socket_dir)
        return [str(app_root()/'MagisterVerbatim-Worker.exe'), *args]
    return restricted_command([sys.executable, '-X', 'utf8', str(app_root()/'app_worker.py'), *args], socket_dir=socket_dir)

class Runner:
    def __init__(self,callback=lambda e:None):
        self.callback=callback;self.cancel_event=threading.Event();self.active=None;self.guard=None
        self.pause_event=threading.Event();self.current_run=None
        self.pause_lock=threading.Lock()
    def pause(self):
        with self.pause_lock:
            if self.current_run is not None:
                write_json(self.current_run/'pause.request.json',dict(requested_at=now()))
            self.pause_event.set()
    def cancel(self):
        self.cancel_event.set()
        guard=self.guard
        if guard is not None:guard.close()
    def cancelled(self):return self.cancel_event.is_set()
    def event(self,code,stage='',**kw):
        from .core import safe_event
        self.callback(safe_event(code,stage,**kw))
    def run(self,run):
        run=Path(run)
        try:
            with job_lock(home()/'activity.lock'),job_lock(run/'run.lock'):return self._run_locked(run)
        finally:
            with self.pause_lock:self.current_run=None
    def _run_locked(self,run):
        request=run/'pause.request.json'
        with self.pause_lock:
            request.unlink(missing_ok=True)
            if self.pause_event.is_set():write_json(request,dict(requested_at=now()))
            self.current_run=run
        manifest_path=run/'manifest.json';m=read_json(manifest_path);d=m['data'];config=read_json(run/'config.snapshot.json')
        from .models import status
        model_state=status(config['hardware_profile'],selection=config.get('model_selection'))
        if not model_state['files_ready'] or (not model_state['ready'] and not config.get('self_test')):raise AppError('MODEL_MISSING')
        if signature(config)!=d['configuration_sha256'] or config!=d['configuration'] or config['models']!=model_registry() or config['build']!=BUILD:raise AppError('STALE')
        if sha(require_local(config['source_path']))!=config['source_sha256']:raise AppError('STALE')
        d['status']='running';d.pop('error_code',None);write_json(manifest_path,m)
        try:
            for stage in STAGES:
                if self.cancelled():raise AppError('CANCELLED')
                if self.pause_event.is_set():raise AppError('PAUSED')
                if stage=='clean' and not config.get('clean_enabled',True):
                    d['stages'][stage]={'status':'skipped','reason':'user_selected_asr_only'};write_json(manifest_path,m);continue
                upstream=[{'stage':s,'sha256':d['stages'][s].get('sha256')} for s in STAGES[:STAGES.index(stage)] if d['stages'].get(s,{}).get('status')=='completed']
                inputs={'configuration':config,'stage':stage,'upstream':upstream}
                if stage=='export':
                    from .export import EXPORT_POLICY
                    inputs['export_policy']=EXPORT_POLICY
                sig=signature(inputs)
                old=d['stages'].get(stage,{})
                if old.get('status')=='completed' and old.get('signature')==sig:
                    p=project_file(run,old['artifact'])
                    if p.exists() and sha(p)==old.get('sha256'):
                        value=read_json(p);validate_artifact(value)
                        extras=old.get('files',{})
                        verified_paths={project_file(run,path):digest for path,digest in extras.items()}
                        if all(path.is_file() and sha(path)==digest for path,digest in verified_paths.items()):
                            self.event('cached',stage,status='completed');continue
                stage_dir=Path(old['directory']) if stage in ('clean','asr') and old.get('signature')==sig and old.get('directory') else run/'stages'/stage/uid('stage')
                stage_dir=project_file(run,stage_dir)
                if not stage_dir.is_relative_to(run.resolve()/'stages'/stage):raise AppError('STATE')
                stage_dir.mkdir(parents=True,exist_ok=True)
                entry={'status':'running','signature':sig,'directory':project_relative(run,stage_dir),'started_at':now()}
                d['stages'][stage]=entry;write_json(manifest_path,m)
                self.event('stage_started',stage,status='running')
                result_path=stage_dir/'result.json';error_path=stage_dir/'error.json'
                if error_path.exists():error_path.unlink()
                started=time.monotonic()
                test_root=candidate_model_root() if config.get('self_test') else None
                socket_scope = nullcontext()
                if MACOS and stage == 'clean':
                    from .macos_network import private_socket_directory
                    socket_scope = private_socket_directory()
                with socket_scope as socket_dir:
                    self.active=subprocess.Popen(command(stage,run,stage_dir,test_model_root=test_root,socket_dir=socket_dir),
                                                 stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,stdin=subprocess.DEVNULL,
                                                 text=True,encoding='utf-8',errors='replace',
                                                 env=os.environ.copy(), **subprocess_options(process_group=True))
                    with ProcessJob(self.active) as guard:
                        self.guard=guard
                        if self.cancelled():guard.close()
                        for line in self.active.stdout:
                            try:
                                e=json.loads(line)
                                if isinstance(e,dict) and e.get('code') in ('progress','stage_complete','stage_error'):
                                    self.event(e['code'],stage,**{k:e[k] for k in ('progress','error_code') if k in e})
                            except (ValueError,TypeError):pass
                        self.active.wait()
                        self.active.stdout.close()
                self.guard=None
                if self.cancelled():raise AppError('CANCELLED')
                if self.active.returncode:
                    code=read_json(error_path).get('error_code','STAGE') if error_path.exists() else 'STAGE'
                    raise AppError(code)
                if not result_path.exists():raise AppError('STATE')
                value=read_json(result_path);validate_artifact(value)
                extra={}
                if stage=='import':
                    audio=value['data']['working_audio'];extra[audio]=sha(project_file(run,audio))
                    for channel_audio in value['data'].get('channel_audio',[]):extra[channel_audio['path']]=channel_audio['sha256']
                    for channel_audio in value['data'].get('original_channel_audio',[]):extra[channel_audio['path']]=channel_audio['sha256']
                if stage=='asr':
                    for channel_audio in value['data'].get('channel_inputs',[]):extra[channel_audio['path']]=channel_audio['sha256']
                if stage=='export':
                    for path in value['data']['products'].values():
                        extra[path]=sha(project_file(run,path))
                    d['products']=value['data']['products']
                entry.update(status='completed',artifact=project_relative(run,result_path),sha256=sha(result_path),files=extra,
                             ended_at=now(),duration=time.monotonic()-started)
                if stage=='asr':entry['result_kind']=value['data'].get('result_kind')
                write_json(manifest_path,m);self.event('stage_complete',stage,status='completed',duration=entry['duration'])
                if self.pause_event.is_set():raise AppError('PAUSED')
            d['status']='completed';d['ended_at']=now();write_json(manifest_path,m);self.event('job_complete',status='completed')
            return m
        except Exception as e:
            code=error_code(e)
            if 'stage' in locals() and stage in d['stages'] and d['stages'][stage].get('status')=='running':
                d['stages'][stage].update(status='paused' if code=='PAUSED' else 'cancelled' if code=='CANCELLED' else 'failed',error_code=code,ended_at=now())
            d['status']='paused' if code=='PAUSED' else 'cancelled' if code=='CANCELLED' else ('partial' if any(x.get('status')=='completed' for x in d['stages'].values()) else 'failed')
            d['error_code']=code;write_json(manifest_path,m);self.event('job_error',status=d['status'],error_code=code)
            raise AppError(code) from None
        finally:
            if self.guard:self.guard.close();self.guard=None
            self.active=None

def _legacy_stage_root(path):
    parts = path.parts
    matches = [
        index for index in range(1, len(parts) - 2)
        if parts[index].lower() == 'stages' and parts[index+1].lower() in STAGES
        and re.fullmatch(r'stage_[0-9a-f]+', parts[index+2], re.IGNORECASE)
    ]
    if len(matches) != 1:
        raise AppError('STATE')
    return Path(*parts[:matches[0]])


def project_file(run, path, *, legacy_root=None):
    root=Path(run).resolve()
    candidate=Path(path)
    if (not candidate.parts or '..' in candidate.parts or candidate.drive and not candidate.is_absolute()
            or str(candidate).startswith('\\\\') or any(':' in part for part in candidate.parts[bool(candidate.drive):])):
        raise AppError('STATE')
    if candidate.is_absolute():
        if not candidate.is_relative_to(root):
            old_root = _legacy_stage_root(candidate)
            if legacy_root is not None and old_root != legacy_root:
                raise AppError('STATE')
            candidate = root / candidate.relative_to(old_root)
    else:
        if candidate.anchor:
            raise AppError('STATE')
        candidate = root / candidate
    resolved=candidate.resolve()
    if not resolved.is_relative_to(root) or resolved == root:
        raise AppError('STATE')
    return resolved


def project_relative(run,path):
    root=Path(run).resolve()
    absolute=Path(path).resolve()
    if not absolute.is_relative_to(root) or absolute == root:
        raise AppError('STATE')
    return absolute.relative_to(root).as_posix()


def map_artifact_paths(value, mapper):
    """Convert paths at the storage boundary; the engines use local paths."""
    data=value['data'].copy()
    if value['artifact_type']=='recording':
        data['working_audio']=mapper(data['working_audio'])
        for key in ('channel_audio','original_channel_audio'):
            if key in data:
                data[key]=[dict(item,path=mapper(item['path'])) for item in data[key]]
    if value['artifact_type']=='asr' and 'channel_inputs' in data:
        data['channel_inputs']=[dict(item,path=mapper(item['path'])) for item in data['channel_inputs']]
    if value['artifact_type']=='transcript_asr' and 'review_audio' in data:
        data['review_audio']={channel:mapper(path) for channel,path in data['review_audio'].items()}
    if value['artifact_type']=='manifest' and 'products' in data:
        data['products']={key:mapper(path) for key,path in data['products'].items()}
    return dict(value,data=data)


def read_stage(entry,run=None):
    if entry.get('status')!='completed' or not entry.get('artifact'):
        raise AppError('STATE')
    original=Path(entry['artifact'])
    legacy_root=None
    if run is not None and original.is_absolute() and not original.is_relative_to(Path(run).resolve()):
        legacy_root=_legacy_stage_root(original)
        if entry.get('directory') and original.parent != Path(entry['directory']):
            raise AppError('STATE')
    path=project_file(run,original,legacy_root=legacy_root) if run is not None else original
    if not path.is_file():
        raise AppError('STATE')
    # Parse the same bytes that were verified, so replacement between reads
    # cannot substitute unchecked content.
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=entry['sha256']:
        raise AppError('STATE')
    text=raw.decode('utf-8')
    del raw
    value=json.loads(text)
    del text
    validate_artifact(value)
    return (map_artifact_paths(value, lambda name:str(project_file(run,name,legacy_root=legacy_root)))
            if run is not None else value)

def stage_input(run,stage):
    manifest=read_json(Path(run)/'manifest.json')
    return read_stage(manifest['data']['stages'].get(stage,{}),run)

def technical_report(run):
    m=read_json(Path(run)/'manifest.json');d=m['data']
    config=d['configuration']
    # Deliberate allow-list: no paths, source filenames, prompts or transcript.
    return {'schema_version':'1.0','application':config.get('application'),'build':config.get('build'),
            'report_application':__version__,'report_build':BUILD,
            'profile':config['hardware_profile'],'text_profile':config['text_profile'],
            'text_profiles':selected_text_profiles(config),
            'status':d['status'],'error_code':d.get('error_code'),
            'stages':{k:{f:v[f] for f in ('status','duration','error_code') if f in v} for k,v in d['stages'].items()}}

def project_snapshot(run):
    """Read the original project identity and configuration independently of its stages."""
    run=Path(run)
    m=read_json(project_file(run,'manifest.json'));config=read_json(project_file(run,'config.snapshot.json'))
    # This field was absent in older projects and is immaterial for reopening.
    validate_artifact(dict(m,data={'requested_outputs':[],**m['data']}))
    if (m['artifact_type']!='manifest' or not isinstance(config,dict)
            or not isinstance(m['data']['stages'],dict)
            or config!=m['data']['configuration'] or signature(config)!=m['data']['configuration_sha256']
            or any(config.get(key,m[key])!=m[key] for key in ('run_id','recording_id'))):
        raise AppError('STATE')
    return m,config

def review_inputs(run):
    """Validated completed artifacts, without models or rewriting history."""
    run=Path(run)
    m,config=project_snapshot(run)
    stages=m['data']['stages']
    transcript=read_stage(stages.get('merge',{}),run)
    clean_entry=stages.get('clean',{})
    clean=read_stage(clean_entry,run) if clean_entry.get('status')=='completed' else None
    if any(a['recording_id']!=m['recording_id'] or a['run_id']!=m['run_id'] for a in [transcript]+([clean] if clean else [])):raise AppError('STATE')
    try:
        names=read_json(project_file(run,'manual_review/speaker_names.json'))
    except FileNotFoundError:
        return transcript,clean,config
    except (ValueError,OSError):
        raise AppError('STATE') from None
    if not isinstance(names,list) or len(names)!=2 or any(not isinstance(name,str) or not name.strip() for name in names):
        raise AppError('STATE')
    return transcript,clean,dict(config,speaker_names=names)

def verified_review_audio(run, transcript, config, *, for_html=False):
    """Check the bytes of each source against the recording that fed the merge."""
    from .audio import AUDIO_BLOCK_SIZE, audio_file_identity

    channels = transcript['data'].get('review_audio', {})
    if not channels:
        return {}
    root = Path(run).resolve()
    manifest = read_json(root / 'manifest.json')
    import_entry = manifest['data']['stages'].get('import', {})
    lineage = {(entry['artifact_id'], entry['sha256']) for entry in transcript['inputs']}
    possible_audio = {}

    def get_recording(entry, require_lineage):
        try:
            recording = read_stage(entry, root)
        except (AppError, OSError, ValueError):
            return None
        reference = recording['artifact_id'], entry['sha256']
        if (recording['artifact_type'] != 'recording'
                or recording['run_id'] != manifest['run_id']
                or recording['recording_id'] != manifest['recording_id']
                or recording['data']['source_sha256'] != config['source_sha256']
                or require_lineage and reference not in lineage):
            return None
        return recording['data']

    recording = get_recording(import_entry, bool(lineage))
    if recording is None and lineage:
        for directory in {Path(path).parent for path in channels.values()}:
            if not directory.is_relative_to(root / 'stages' / 'import'):
                continue
            candidate = directory / 'result.json'
            try:
                checksum = sha(project_file(root, candidate))
            except (AppError, OSError):
                continue
            if checksum not in {digest for _, digest in lineage}:
                continue
            recording = get_recording(dict(status='completed', artifact=str(candidate), sha256=checksum), True)
            if recording is not None:
                break
    if recording is not None:
        possible_audio['mix'] = recording['working_audio'], recording.get('working_sha256')
        possible_audio.update((str(item['channel']), (item['path'], item['sha256']))
                              for item in recording.get('original_channel_audio', ()))

    checks = {}
    for channel, path in channels.items():
        expected_path, digest = possible_audio.get(channel, (None, None))
        if Path(path) != Path(expected_path or '.') or not re.fullmatch(r'[0-9a-f]{64}', digest or ''):
            checks[channel] = {'status': 'unknown'}
            continue
        blocks = [] if for_html else None
        try:
            identity = audio_file_identity(path, digest, block_hashes=blocks)
        except OSError:
            checks[channel] = {'status': 'missing'}
        except AppError as error:
            checks[channel] = {'status': 'mismatch' if error.code == 'REVIEW_AUDIO_CHANGED' else 'unknown'}
        else:
            checks[channel] = {'status': 'verified', 'sha256': digest, 'identity': identity}
            if blocks is not None:
                checks[channel]['browser_file'] = {
                    'size': identity[2], 'block_size': AUDIO_BLOCK_SIZE, 'blocks': blocks,
                }
    return checks

def regenerate_exports(run,names=None,*,expected_names=None):
    """Regenerate outputs and commit an approved name change under the run lock."""
    from .export import export_all,EXPORT_POLICY
    run=Path(run)
    with job_lock(run/'run.lock'):
        transcript,clean,config=review_inputs(run)
        config=dict(config,export_application=__version__,export_build=BUILD,export_policy=EXPORT_POLICY)
        if expected_names is not None and config.get('speaker_names',['Rozmówca 1','Rozmówca 2'])!=expected_names:
            raise AppError('REVIEW_CONFLICT')
        if names is not None:
            if len(names)!=2 or any(not isinstance(n,str) or not n.strip() for n in names):raise AppError('INPUT')
            config['speaker_names']=[n.strip() for n in names]
        out=run/'manual_exports'/uid('revision')
        checks=verified_review_audio(run,transcript,config,for_html=True)
        result=export_all(transcript,clean,config,out,audio_checks=checks)
        write_json(out/'result.json',map_artifact_paths(result,lambda name:project_relative(run,name)))
        if expected_names is not None and names is not None:
            write_json(project_file(run,'manual_review/speaker_names.json'),config['speaker_names'])
        return out/'exports'
