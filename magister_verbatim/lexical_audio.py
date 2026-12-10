"""Bounded contrastive acoustic support for local word substitutions.

Teacher-forced token support is model evidence, not calibrated correctness.
The selected ASR is loaded only after the LLM has been unloaded from GPU.
"""
from .core import model_registry,model_root,resolved_profile
from .fidelity import WORD

class AudioVerifier:
    def __init__(self,profile,config):self.p=resolved_profile(profile,config.get('model_selection'));self.model=None;self.config=config
    def load(self):
        if model_registry()['models'][self.p['asr']].get('engine','whisper')!='whisper':return False
        if self.model is None:
            from .engines import cuda_libraries
            from faster_whisper import WhisperModel
            cuda_libraries();self.model=WhisperModel(str(model_root()/self.p['asr']),device=self.p['device'],compute_type=self.p['compute_type'],local_files_only=True,cpu_threads=4)
        return True
    def check(self,edit,unit,source_words,recording):
        if not recording:return {'qualified':False,'reason':'source_audio_unavailable'}
        if not self.load():return {'qualified':False,'reason':'contrastive_alignment_unavailable_for_selected_asr'}
        import soundfile as sf
        from faster_whisper.audio import pad_or_trim
        from faster_whisper.tokenizer import Tokenizer
        # Locate source words in the unmodified unit, not in the LLM output.
        raw=unit['before'];a=edit['source_start'];b=edit['source_end'];offset=0;located=[]
        for w in source_words:
            token=w['text'].strip();position=raw.find(token,offset)
            if position<0:continue
            located.append((position,position+len(token),w));offset=position+len(token)
        chosen=[i for i,(start,end,w) in enumerate(located) if end>a and start<b]
        if not chosen:return {'qualified':False,'reason':'source_alignment_unavailable'}
        first=max(0,min(chosen)-3);last=min(len(located),max(chosen)+4);context=located[first:last]
        phrase_start=context[0][0];phrase_end=context[-1][1]
        before=raw[phrase_start:phrase_end];after=before[:a-phrase_start]+edit['after']+before[b-phrase_start:]
        old=list(WORD.finditer(before));new=list(WORD.finditer(after));changed=[i for i,(x,y) in enumerate(zip(old,new)) if x.group().casefold()!=y.group().casefold()]
        if len(old)!=len(new) or len(changed)!=1:return {'qualified':False,'reason':'not_one_acoustic_word'}
        target=changed[0];begin=max(0.,context[0][2]['start']-.2);finish=context[-1][2]['end']+.2
        if finish-begin>12:return {'qualified':False,'reason':'acoustic_window_too_long'}
        data=recording['data'];paths={str(c['channel']):c['path'] for c in data.get('original_channel_audio',[])}
        channel=str(context[0][2].get('source_channel','working_mix'));path=paths.get(channel,data['working_audio'])
        with sf.SoundFile(path) as f:
            if f.samplerate!=16000:return {'qualified':False,'reason':'source_sample_rate'}
            f.seek(int(begin*16000));samples=f.read(int((finish-begin)*16000),dtype='float32')
        features=self.model.feature_extractor(samples);frames=features.shape[-1];encoded=self.model.encode(pad_or_trim(features))
        tokenizer=Tokenizer(self.model.hf_tokenizer,self.model.model.is_multilingual,task='transcribe',language=self.config.get('language','pl'))
        scores=[];aligned=[]
        for phrase in (before,after):
            result=self.model.find_alignment(tokenizer,[tokenizer.encode(' '+phrase)],encoded,frames)[0]
            lexical=[w for w in result if WORD.search(w['word'])]
            if len(lexical)!=len(old):return {'qualified':False,'reason':'acoustic_tokenization_mismatch'}
            item=lexical[target];scores.append(float(item['probability']));aligned.append({'start':begin+float(item['start']),'end':begin+float(item['end'])})
        ratio=scores[1]/max(scores[0],1e-8)
        # These explicit development cutoffs are a veto against incompatible
        # audio, not a claim of 95/99 percent transcription accuracy.
        qualified=scores[1]>=.2 and ratio>1. and abs(aligned[0]['start']-aligned[1]['start'])<=.25 and abs(aligned[0]['end']-aligned[1]['end'])<=.25
        return {'qualified':qualified,'method':'whisper_contrastive_alignment_v2','before_support':scores[0],'after_support':scores[1],'support_ratio':ratio,'alignment':aligned,'audio_start':begin,'audio_end':finish,'source_channel':channel,
                'rule':{'min_after_support':.2,'support_ratio_must_exceed':1.,'max_boundary_difference_seconds':.25},'human_verification':False}
    def close(self):
        self.model=None
        import gc
        gc.collect()
