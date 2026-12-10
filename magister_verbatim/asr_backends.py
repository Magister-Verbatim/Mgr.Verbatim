"""Offline ASR adapters with source-aligned words and bounded audio windows."""
import math,os,dataclasses
from types import SimpleNamespace as NS
from .core import AppError,signature,sha

def asr_capabilities(model):
    engine=model.get('engine','whisper')
    return {'hotwords':engine=='whisper','polish_only':engine=='wav2vec2'}

def validate_asr_options(config,model):
    options=asr_capabilities(model)
    if options['polish_only'] and config.get('language','pl')!='pl':
        raise AppError('MODEL_LANGUAGE')
    if config.get('glossary') and not options['hotwords']:
        raise AppError('MODEL_GLOSSARY')
    return options

def window_journal(adapter,path,params,cancelled):
    if not getattr(adapter,'checkpoint_root',None):return None
    from .checkpoints import WindowJournal
    fingerprint=signature(dict(audio=sha(path),params=params,engine=type(adapter).__name__))
    return WindowJournal(adapter.checkpoint_root/(fingerprint+'.json'),fingerprint,cancelled)

def pack_segment(value):
    return dict(words=[vars(w) for w in value.words],text=value.text,start=value.start,end=value.end,
                avg_logprob=value.avg_logprob,no_speech_prob=value.no_speech_prob)

def unpack_segment(value):return NS(**dict(value,words=[NS(**w) for w in value['words']]))

def diagnostic_value(value):
    """VAD uses +inf for an unbounded window; JSON artifacts forbid NaN/inf."""
    if dataclasses.is_dataclass(value):value=dataclasses.asdict(value)
    elif hasattr(value,'_asdict'):value=value._asdict()
    if isinstance(value,dict):return {k:diagnostic_value(v) for k,v in value.items()}
    if isinstance(value,(tuple,list)):return [diagnostic_value(v) for v in value]
    if isinstance(value,float) and not math.isfinite(value):return str(value)
    return value

def segment(words,start,end):
    return NS(words=words,text=''.join(w.word for w in words).strip(),start=start,end=end,avg_logprob=0.,no_speech_prob=0.)

def speech_windows(path,seconds,cancelled):
    import soundfile as sf
    from faster_whisper.vad import get_speech_timestamps,VadOptions
    with sf.SoundFile(path) as audio:
        if audio.samplerate!=16000 or audio.channels!=1:raise AppError('AUDIO')
        core=int(seconds*16000);pad=8000
        for start in range(0,len(audio),core):
            if cancelled():raise AppError('CANCELLED')
            left=max(0,start-pad);right=min(len(audio),start+core+pad)
            audio.seek(left);samples=audio.read(right-left,dtype='float32')
            spans=get_speech_timestamps(samples,VadOptions(min_speech_duration_ms=150,min_silence_duration_ms=350,speech_pad_ms=150))
            for span in spans:
                a,b=span['start'],span['end']
                yield samples[a:b],(left+a)/16000,start/16000,min(len(audio),start+core)/16000

class Whisper:
    timestamp_precision='word_model'
    def __init__(self,path,p):
        from faster_whisper import WhisperModel
        self.model=WhisperModel(str(path),device=p['device'],compute_type=p['compute_type'],local_files_only=True,cpu_threads=min(8,os.cpu_count() or 4),num_workers=1)
    def transcribe(self,path,params,cancelled):
        if getattr(self,'checkpoint_root',None):
            from types import MethodType
            from .checkpoints import WhisperJournal
            from .whisper_resume import generate_segments
            self.model._magister_verbatim_journal=WhisperJournal(self.checkpoint_root/(sha(path)+'.json'),cancelled)
            self.model.generate_segments=MethodType(generate_segments,self.model)
        result,info=self.model.transcribe(path,**params)
        self.last_diagnostics={key:getattr(info,key,None) for key in ('duration','duration_after_vad','language','language_probability')}
        for key in ('transcription_options','vad_options'):
            value=getattr(info,key,None)
            self.last_diagnostics[key]=diagnostic_value(value)
        for value in result:
            if cancelled():raise AppError('CANCELLED')
            yield value

class Wav2Vec:
    timestamp_precision='ctc_frame_alignment'
    def __init__(self,path,p):
        import torch
        from transformers.models.wav2vec2.feature_extraction_wav2vec2 import Wav2Vec2FeatureExtractor
        from transformers.models.wav2vec2.tokenization_wav2vec2 import Wav2Vec2CTCTokenizer
        from transformers.models.wav2vec2.modeling_wav2vec2 import Wav2Vec2ForCTC
        self.torch=torch;self.device=p['device'];torch.set_num_threads(min(8,os.cpu_count() or 4))
        self.feature=Wav2Vec2FeatureExtractor.from_pretrained(str(path),local_files_only=True)
        self.tokenizer=Wav2Vec2CTCTokenizer.from_pretrained(str(path),local_files_only=True)
        self.model=Wav2Vec2ForCTC.from_pretrained(str(path),local_files_only=True,weights_only=True).to(self.device).eval()
        self.ratio=self.model.config.inputs_to_logits_ratio/16000
    def transcribe(self,path,params,cancelled):
        if params.get('language')!='pl':raise AppError('MODEL_LANGUAGE')
        journal=window_journal(self,path,params,cancelled)
        for samples,offset,core_start,core_end in speech_windows(path,12,cancelled):
            key=signature([offset,core_start,core_end,len(samples)]);cached=journal.get(key) if journal else None
            if cached is not None:
                if cached['words']:yield unpack_segment(cached)
                continue
            with self.torch.inference_mode():
                inputs=self.feature(samples,sampling_rate=16000,return_tensors='pt')
                logits=self.model(**{k:v.to(self.device) for k,v in inputs.items()}).logits[0]
                ids=logits.argmax(-1);confidence=logits.softmax(-1).max(-1).values.cpu()
                decoded=self.tokenizer.decode(ids.cpu().tolist(),output_word_offsets=True)
            words=[]
            for item in decoded.word_offsets:
                a,b=item['start_offset'],item['end_offset'];start=offset+a*self.ratio;end=offset+b*self.ratio
                if not core_start<=(start+end)/2<core_end:continue
                words.append(NS(word=' '+item['word'],start=start,end=end,probability=float(confidence[a:b].mean()) if b>a else 0.))
            value=segment(words,words[0].start if words else offset,words[-1].end if words else offset)
            if journal:journal.put(key,pack_segment(value))
            if words:yield value

def load_asr(path,model,p):
    engine=model.get('engine','whisper')
    adapters={'whisper':Whisper,'wav2vec2':Wav2Vec}
    if engine not in adapters:raise AppError('MODEL_MISSING')
    return adapters[engine](path,p)
