from __future__ import annotations
import contextlib, importlib.util, json, os, secrets, socket, subprocess, threading, time
from collections import OrderedDict
from functools import cached_property
from pathlib import Path
from .core import AppError, app_root, artifact, model_registry, model_root, resolved_profile, read_json, resource, write_json
from .platform_runtime import MACOS, subprocess_options
from .security import restricted_command

DLL_HANDLES=[]
def cuda_libraries():
    if os.name != 'nt':
        return
    spec=importlib.util.find_spec('torch')
    candidates=[Path(spec.origin).parent/'lib'] if spec and spec.origin else []
    # PyTorch uses CUDA 13 while the Windows CTranslate2 wheel uses cuBLAS 12.
    if spec and spec.origin:
        candidates.append(Path(spec.origin).parent.parent/'nvidia/cublas/bin')
    for p in candidates:
        if p.is_dir():
            DLL_HANDLES.append(os.add_dll_directory(str(p)))
            os.environ['PATH']=str(p)+os.pathsep+os.environ.get('PATH','')

def transcribe(recording,profile,config,progress,cancelled,out=None):
    cuda_libraries()
    from .asr_backends import load_asr,validate_asr_options
    p=resolved_profile(profile,config.get('model_selection'))
    data=recording['data']
    model_def=model_registry()['models'][p['asr']]
    validate_asr_options(config,model_def)
    params={'language':config.get('language','pl'),'beam_size':5,'word_timestamps':True,
            'condition_on_previous_text':False,'vad_filter':True,
            'vad_parameters':{'min_silence_duration_ms':500},'temperature':0.0}
    if config.get('glossary'):params['hotwords']='; '.join(config['glossary'])
    engine=model_def.get('engine','whisper')
    if engine!='whisper':params={'language':config.get('language','pl'),'vad_filter':True,'window_seconds':12,'context_padding_seconds':.5,'decoding':'greedy_ctc','hotwords_supported':False}
    words=[];segments=[];channel_inputs=None;channel_activity=None;diagnostics=[]
    if data['peak']>0 and p['diarization'] and config.get('channel')=='separate' and config.get('suppress_crosstalk',True) and out is not None:
        from .stereo import speaker_activity_inputs
        from .checkpoints import Checkpoint
        from .core import signature,sha
        prep=Checkpoint(Path(out)/'channel-preparation.json',signature(dict(recording=recording,profile=profile,config=config)))
        saved=prep.load()
        if saved and all(Path(p).is_file() and sha(p)==h for p,h in saved['files'].items()):prepared=saved['prepared']
        else:
            # Diarization is one indivisible engine operation: finish it before pausing.
            acoustic=diarize(recording,{'data':{'result_kind':'speech'}},profile,lambda x:progress(x*.15),lambda:False,config)
            prepared=speaker_activity_inputs(data['original_channel_audio'],acoustic['data'],out,lambda:False)
            prep.save(dict(prepared=prepared,files={x['path']:sha(x['path']) for x in (prepared[0] if prepared else [])}))
        if prepared:channel_inputs,channel_activity=prepared
    if data['peak']>0:
        model=load_asr(model_root()/p['asr'],model_def,p)
        if out is not None:model.checkpoint_root=Path(out)/'decoder'
        sources=(channel_inputs or data.get('channel_audio',[])) if config.get('channel')=='separate' else [{'path':data['working_audio'],'channel':'working_mix'}]
        if not sources:raise AppError('STATE')
        for number,audio_source in enumerate(sources):
            result=model.transcribe(audio_source['path'],params,cancelled)
            for seg in result:
                if cancelled():raise AppError('CANCELLED')
                sid=f's{len(segments)+1:06}';items=[]
                if seg.text.strip() and not seg.words:raise AppError('STATE')
                for word in seg.words or []:
                    item={'start':float(word.start),'end':float(word.end),'text':word.word,
                          'probability':float(word.probability),'source_channel':audio_source['channel']}
                    if config.get('channel')=='separate':item['channel_speaker']='CHANNEL_'+audio_source['channel']
                    words.append(item);items.append(item)
                segments.append({'start':float(seg.start),'end':float(seg.end),'text':seg.text,'items':items,
                                 'source_channel':audio_source['channel'],'avg_logprob':float(seg.avg_logprob),'no_speech_prob':float(seg.no_speech_prob),
                                 'decoder_seek':getattr(seg,'seek',None)})
                fraction=(number+float(seg.end)/max(1.,data['duration']))/len(sources)
                progress(min(.99,.15+.85*fraction if channel_activity else fraction))
            diagnostics.append(dict(getattr(model,'last_diagnostics',{}),source_channel=audio_source['channel']))
        words.sort(key=lambda w:(w['start'],w['end'],w['source_channel']))
        for number,word in enumerate(words,1):word['word_id']=f'w{number:07}'
        segments.sort(key=lambda s:(s['start'],s['end'],s['source_channel']))
        for number,segment in enumerate(segments,1):
            segment['segment_id']=f's{number:06}';items=segment.pop('items');segment['word_ids']=[w['word_id'] for w in items]
            for word in items:word['segment_id']=segment['segment_id']
    progress(1.)
    return artifact('asr',recording['recording_id'],recording['run_id'],
                    {'words':words,'segments':segments,'result_kind':'speech' if words else 'no_speech',
                     'model':model_def,'device':p['device'],'compute_type':'float32' if engine=='wav2vec2' else p['compute_type'],'parameters':params,
                     'confidence_kind':'ctc_frame_posterior' if engine=='wav2vec2' else 'whisper_word_probability',
                     'speaker_mode':'declared_separate_channels' if config.get('channel')=='separate' else ('diarization' if p['diarization'] else 'unassigned'),
                     'audio_processing':channel_activity or data.get('crosstalk_processing',{'method':'disabled'}),
                     'engine':model_def.get('engine','whisper'),'timestamp_precision':getattr(model,'timestamp_precision','word_model') if data['peak']>0 else None,
                     'channel_inputs':channel_inputs or [],'decoder_diagnostics':diagnostics})

def diarize(recording,asr,profile,progress,cancelled,config=None):
    p=resolved_profile(profile,(config or {}).get('model_selection'))
    if asr['data']['result_kind']=='no_speech':
        return artifact('diarization',recording['recording_id'],recording['run_id'],{'regular':[],'exclusive':[],'model':p['diarization'],'result_kind':'no_speech'})
    if asr['data'].get('speaker_mode')=='declared_separate_channels':
        activity=asr['data'].get('audio_processing',{})
        regular=activity.get('regular') or [{'start':s['start'],'end':s['end'],'speaker':'CHANNEL_'+s['source_channel']} for s in asr['data']['segments']]
        return artifact('diarization',recording['recording_id'],recording['run_id'],
                        {'regular':regular,'exclusive':activity.get('exclusive',[]),'model':{'method':'declared_separate_channels'},'parameters':{'source':'user_selected_stereo_microphones'}})
    if p['diarization'] is None:
        progress(1.)
        return artifact('diarization',recording['recording_id'],recording['run_id'],
                        {'regular':[],'exclusive':[],'model':None,'disabled':True,'parameters':{'source':'user_disabled_diarization'}})
    cuda_libraries()
    import torch, soundfile as sf
    from pyannote.audio import Pipeline
    from pyannote.audio.core.task import Specifications,Problem,Resolution
    signal,sr=sf.read(recording['data']['working_audio'],dtype='float32',always_2d=True)
    waveform=torch.from_numpy(signal.T.copy())
    model_dir=model_root()/p['diarization']
    # Only the three metadata types present in the pinned official checkpoints.
    # Keep PyTorch weights_only enabled rather than enabling arbitrary pickle.
    with torch.serialization.safe_globals([Specifications,Problem,Resolution]):
        pipeline=Pipeline.from_pretrained(str(model_dir/'config.yaml'))
    pipeline.to(torch.device(p['device']))
    def hook(step_name,step_artifact=None,file=None,total=None,completed=None,**kw):
        if cancelled():raise AppError('CANCELLED')
        if total and completed is not None:progress(min(.98,completed/total))
    result=pipeline({'waveform':waveform,'sample_rate':sr},num_speakers=2,hook=hook)
    def intervals(annotation):
        if annotation is None:return []
        return [{'start':float(s.start),'end':float(s.end),'speaker':str(label)} for s,_,label in annotation.itertracks(yield_label=True)]
    regular=intervals(getattr(result,'speaker_diarization',result))
    exclusive=intervals(getattr(result,'exclusive_speaker_diarization',None))
    progress(1.)
    return artifact('diarization',recording['recording_id'],recording['run_id'],
                    {'regular':regular,'exclusive':exclusive,'model':model_registry()['models'][p['diarization']],
                     'parameters':{'num_speakers':2,'device':p['device']}})

class LlamaServer:
    def __init__(self,profile,selection=None,*,model_file=None):
        self.profile=profile;self.selection=selection;self.process=None;self.key=secrets.token_hex(24);self.port=None
        self.model_file = model_file
        self._socket_path = None
        self._socket_scope = contextlib.ExitStack()
        self._prompts=OrderedDict()
        self._cancelled=threading.Event()
    def cancel(self):
        self._cancelled.set()
        process=self.process
        if process and process.poll() is None:
            with contextlib.suppress(OSError):process.terminate()
    @cached_property
    def profile_config(self):
        return resolved_profile(self.profile,self.selection)
    def __enter__(self):
        root=app_root();p=self.profile_config
        if MACOS:
            server = resource('llama/llama-server')
            if not server.is_file():
                server = root/'vendor'/'llama'/'llama-server'
            if not server.is_file():
                raise AppError('MODEL_MISSING')
        else:
            folder='llama-cuda' if self.profile=='G16' else 'llama-cpu'
            directory=root/folder
            if not directory.exists():
                variant_path=resource('resources/backend.variant.json')
                variant=read_json(variant_path).get('cuda','llama-cuda') if variant_path.exists() else 'llama-cuda'
                directory=root/'vendor'/(variant if self.profile=='G16' else 'llama-cpu')
            found=list(directory.rglob('llama-server.exe'))
            if len(found)!=1:raise AppError('MODEL_MISSING')
            server = found[0]
        model = self.model_file
        if model is None:
            spec = model_registry()['models'][p['llm']]
            model = model_root() / p['llm'] / spec['filename']
        args=[str(server),'--model',str(model),
              '--ctx-size',str(p['context']),'--parallel','1',
              '--api-key',self.key,'--n-gpu-layers','99' if self.profile in ('G16', 'mac-metal') else '0',
              '--threads',str(min(8,os.cpu_count() or 4)),'--no-webui','--jinja','--log-disable']
        try:
            socket_dir = None
            if MACOS:
                import httpx
                from .macos_network import private_socket_directory, worker_socket_dir

                socket_dir = worker_socket_dir
                if socket_dir is None:
                    # The model wizard runs outside the sandbox so it can download.
                    socket_dir = Path(self._socket_scope.enter_context(private_socket_directory()))
                self._socket_path = socket_dir / (secrets.token_hex(8) + '.sock')
                args += ['--host', str(self._socket_path)]
                transport = httpx.HTTPTransport(uds=str(self._socket_path), trust_env=False)
                self.session = httpx.Client(transport=transport, trust_env=False)
                request_error = httpx.RequestError
            else:
                import requests

                with socket.socket() as s:s.bind(('127.0.0.1',0));self.port=s.getsockname()[1]
                args += ['--host', '127.0.0.1', '--port', str(self.port)]
                self.session=requests.Session();self.session.trust_env=False
                request_error = requests.RequestException
            self.session.headers['Authorization']='Bearer '+self.key
            command = restricted_command(args, socket_dir=socket_dir)
            self.process=subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                                          cwd=server.parent, **subprocess_options())
            start=time.monotonic()
            while time.monotonic()-start<240:
                if self._cancelled.is_set():raise AppError('CANCELLED')
                if self.process.poll() is not None:raise AppError('STAGE')
                try:
                    if self.session.get(self.url('/health'),timeout=2).status_code==200:return self
                except request_error:pass
                time.sleep(.25)
            raise AppError('STAGE')
        except BaseException:
            self.__exit__(None,None,None)
            raise
    def url(self,path):
        return ('http://localhost' if MACOS else f'http://127.0.0.1:{self.port}') + path
    def template_messages(self,messages):
        # Mistral v0.3 expects user/assistant alternation; preserve the full
        # editorial instruction by prepending it to the first user message.
        key=self.profile_config['llm']
        if key.startswith('mistral') and messages and messages[0]['role']=='system':
            rest=[dict(m) for m in messages[1:]]
            if rest and rest[0]['role']=='user':rest[0]['content']=messages[0]['content']+'\n\n'+rest[0]['content']
            else:rest.insert(0,{'role':'user','content':messages[0]['content']})
            return rest
        return messages
    def tokens(self,text):
        r=self.session.post(self.url('/tokenize'),json={'content':text,'add_special':False,'parse_special':True},timeout=30)
        r.raise_for_status();return len(r.json()['tokens'])
    def prepare_prompt(self,messages):
        key=json.dumps(messages,ensure_ascii=False)
        if key in self._prompts:
            self._prompts.move_to_end(key)
            return self._prompts[key]
        r=self.session.post(self.url('/apply-template'),json={'messages':self.template_messages(messages),'add_generation_prompt':True},timeout=30)
        r.raise_for_status();prompt=r.json()['prompt']
        prepared=(prompt,self.tokens(prompt))
        if len(key)+len(prompt)<=128*1024:
            self._prompts[key]=prepared
            if len(self._prompts)>8:self._prompts.popitem(last=False)
        return prepared
    def chat_tokens(self,messages):
        return self.prepare_prompt(messages)[1]
    def complete(self,messages,unit_id,max_tokens,audit_path=None,schema=None):
        if self._cancelled.is_set():raise AppError('CANCELLED')
        schema=schema or {'type':'object','properties':{'unit_id':{'type':'string','enum':[unit_id]},'text':{'type':'string','minLength':1}},
                'required':['unit_id','text'],'additionalProperties':False}
        # Native completion applies grammar only to generated text. The chat
        # endpoint in this pinned backend incorrectly applies it to the
        # Bielik assistant prefix and returns HTTP 400.
        prompt,prompt_tokens=self.prepare_prompt(messages)
        if prompt_tokens+max_tokens+256>self.profile_config['context']:raise AppError('TOKEN_BUDGET')
        payload={'prompt':prompt,'n_predict':max_tokens,'temperature':0.0,'seed':42,'json_schema':schema,'stream':False}
        if audit_path:write_json(audit_path,{'messages':messages,'request':payload,'status':'started'})
        started=time.monotonic();r=self.session.post(self.url('/completion'),json=payload,timeout=(15,1800))
        if audit_path:write_json(audit_path,{'messages':messages,'request':payload,'http_status':r.status_code,'raw_body':r.text,'status':'received','prompt_tokens_local':prompt_tokens,'duration':time.monotonic()-started})
        r.raise_for_status()
        response=r.json();return payload,response
    def __exit__(self,*args):
        self._prompts.clear()
        try:
            if self.process:
                if self.process.poll() is None:
                    with contextlib.suppress(OSError):self.process.terminate()
                with contextlib.suppress(subprocess.TimeoutExpired):self.process.wait(10)
                if self.process.poll() is None:self.process.kill();self.process.wait()
        finally:
            with self._socket_scope:
                if self._socket_path is not None:
                    self._socket_path.unlink(missing_ok=True)
                if hasattr(self,'session'):self.session.close()

def split_ranges(text,limit=1200):
    """Lossless split, preferring sentence boundaries, with exact original offsets."""
    import re
    result=[];start=0
    while start<len(text):
        end=min(len(text),start+limit)
        if end<len(text):
            matches=list(re.finditer(r'[.!?…][\s]+',text[start:end]))
            if matches and matches[-1].end()>limit//3:end=start+matches[-1].end()
            else:
                space=text.rfind(' ',start+limit//3,end)
                if space>start:end=space+1
        result.append((start,end));start=end
    return result

def clean(transcript,profile,text_profile,out,progress,cancelled,config,recording=None):
    from .cleaning import clean as run
    return run(transcript,profile,text_profile,out,progress,cancelled,config,recording)
