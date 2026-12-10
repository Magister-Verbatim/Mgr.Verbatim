import argparse,contextlib,sys
from pathlib import Path
from .core import AppError, emit, read_json, validate_artifact, write_json


class StageInputs:
    """Verify consumed artifacts and record their direct lineage."""

    TYPES = {'import': 'recording', 'asr': 'asr', 'diarization': 'diarization',
             'merge': 'transcript_asr', 'clean': 'clean'}

    def __init__(self, run):
        self.run = Path(run)
        manifest = read_json(Path(run) / 'manifest.json')
        self.stages = manifest['data']['stages']
        self.identity = manifest['run_id'], manifest['recording_id']
        self.references = {}

    def read(self, stage):
        from .pipeline import read_stage

        entry = self.stages.get(stage, {})
        value = read_stage(entry,self.run)
        if (value['run_id'], value['recording_id']) != self.identity or value['artifact_type'] != self.TYPES[stage]:
            raise AppError('STATE')
        self.references[stage] = {'artifact_id': value['artifact_id'], 'sha256': entry['sha256']}
        return value

    def lineage(self):
        return list(self.references.values())

def main(argv=None, *, raise_failures=False):
    if '--privacy-self-test' in (argv or sys.argv[1:]):
        import json,socket
        from .security import firewall_status
        if not getattr(sys,'frozen',False):return 2
        result={'firewall':firewall_status(),'python_socket_guard':False,'probes':[]}
        # Deliberately before installing the Python guard: test the OS boundary.
        # TCP handshake only, no application payload, credentials or user data.
        for family,address in [(socket.AF_INET,('1.1.1.1',443)),(socket.AF_INET6,('2606:4700:4700::1111',443,0,0))]:
            with socket.socket(family,socket.SOCK_STREAM) as s:
                s.settimeout(3)
                try:s.connect(address);entry={'family':family.name,'connected':True}
                except OSError as e:entry={'family':family.name,'connected':False,'error':e.winerror if hasattr(e,'winerror') else e.errno}
                result['probes'].append(entry)
        print(json.dumps(result),flush=True)
        return 0 if result['firewall']['ready'] and not any(x['connected'] for x in result['probes']) else 1
    parser=argparse.ArgumentParser();parser.add_argument('--stage',required=True);parser.add_argument('--run',required=True);parser.add_argument('--output',required=True)
    parser.add_argument('--test-model-root')
    parser.add_argument('--socket-dir')
    args=parser.parse_args(argv);out=Path(args.output).resolve();run=Path(args.run).resolve()
    model_scope=contextlib.ExitStack()
    try:
        from .security import require_boundary
        require_boundary(socket_dir=args.socket_dir)
        from .hardware import preflight
        from .pipeline import map_artifact_paths, project_relative
        portable=out.is_relative_to(run)
        config=read_json(Path(args.run)/'config.snapshot.json');profile=config['hardware_profile']
        if args.test_model_root:
            from .core import home,use_candidate_models
            if config.get('self_test') is not True or not run.is_relative_to((home()/'self_tests').resolve()):
                raise AppError('STATE')
            model_scope.enter_context(use_candidate_models(args.test_model_root))
        inputs=StageInputs(args.run)
        progress=lambda x:emit('progress',args.stage,progress=round(float(x),4))
        def cancelled():
            if args.stage in ('asr','clean') and (Path(args.run)/'pause.request.json').exists():raise AppError('PAUSED')
            return False
        if args.stage in ('asr','diarization','clean'):preflight(profile,args.stage,config.get('model_selection'))
        if args.stage=='import':
            from .audio import prepare
            result=prepare(config['source_path'],out,config,config['recording_id'],config['run_id'],config['source_sha256'],progress,cancelled,
                           project=run if portable else None)
        elif args.stage=='asr':
            from .engines import transcribe
            result=transcribe(inputs.read('import'),profile,config,progress,cancelled,out)
        elif args.stage=='diarization':
            from .engines import diarize
            result=diarize(inputs.read('import'),inputs.read('asr'),profile,progress,cancelled,config)
        elif args.stage=='merge':
            from .merge import merge
            result=merge(inputs.read('asr'),inputs.read('diarization'),inputs.read('import'),config.get('suppress_crosstalk',True))
        elif args.stage=='clean':
            from .pipeline import clean_variants
            result=clean_variants(inputs.read('merge'),inputs.read('import'),config,out,progress,cancelled)
        elif args.stage=='export':
            from .export import export_all
            from .pipeline import verified_review_audio
            clean=inputs.read('clean') if config.get('clean_enabled',True) else None
            transcript=inputs.read('merge')
            checks=verified_review_audio(run,transcript,config,for_html=True)
            result=export_all(transcript,clean,config,out,audio_checks=checks)
        else:raise AppError('STATE')
        result['inputs']=inputs.lineage()
        if portable:
            result=map_artifact_paths(result,lambda path:project_relative(run,path))
        validate_artifact(result);write_json(out/'result.json',result);emit('stage_complete',args.stage,status='completed');return 0
    except BaseException as e:
        if raise_failures:
            raise
        from .core import error_code
        code=error_code(e)
        # No traceback or exception message in technical output.
        write_json(out/'error.json',{'error_code':code,'exception_type':type(e).__name__})
        emit('stage_error',args.stage,error_code=code,exception_type=type(e).__name__);return 1
    finally:
        model_scope.close()

if __name__=='__main__':raise SystemExit(main())
