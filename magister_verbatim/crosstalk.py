"""Exclude only documented long, simultaneous acoustic copies from the view.

Original ASR words and original microphone audio always remain unchanged.
The cutoffs are an experimental decision policy, never calibrated accuracy.
"""
import collections,re

POLICY='aligned_acoustic_copy_v2'
def normalized(text):return re.sub(r'\W+','',text.casefold())

def acoustic_evidence(left,right,sample_rate):
    import numpy as np
    from scipy.signal import correlate,correlation_lags,coherence,welch,butter,sosfiltfilt,hilbert
    n=min(len(left),len(right))
    if n<sample_rate*.35:return {'qualified':False,'reason':'short_audio'}
    # A short bounded lag search accommodates propagation and recorder delay.
    x=np.asarray(left[:n:4],dtype='float64');y=np.asarray(right[:n:4],dtype='float64')
    x-=x.mean();y-=y.mean();sr=sample_rate/4
    corr=correlate(x,y,mode='full',method='fft');lags=correlation_lags(len(x),len(y),mode='full')
    selected=np.flatnonzero(abs(lags)<=round(.04*sr));index=selected[np.argmax(abs(corr[selected]))];lag=int(lags[index])
    if lag>0:x=x[lag:];y=y[:-lag]
    elif lag<0:x=x[:lag];y=y[-lag:]
    xx=float(x@x);yy=float(y@y);xy=float(x@y)
    if min(xx,yy)<1e-12:return {'qualified':False,'reason':'no_signal'}
    r=xy/(xx*yy)**.5;ratio=(max(xx,yy)/min(xx,yy))**.5;strong='0' if xx>yy else '1'
    residual=(max(0.,1-r*r))**.5
    # Do not treat quiet but independent simultaneous speech as a copy.
    frame=max(1,round(.1*sr));usable=min(len(x),len(y))//frame*frame
    rmsx=np.sqrt(np.mean(x[:usable].reshape(-1,frame)**2,axis=1));rmsy=np.sqrt(np.mean(y[:usable].reshape(-1,frame)**2,axis=1))
    dominant=(rmsx>4*rmsy) if strong=='0' else (rmsy>4*rmsx)
    dominance_fraction=float(dominant.mean())
    # Room paths colour the spectrum, so waveform correlation alone can miss
    # a copy. Compare frequency coherence with deliberately misaligned audio.
    # This alternative is used ONLY for long matching word/time sequences.
    freq,coh=coherence(x,y,fs=sr,nperseg=256)
    _,px=welch(x,fs=sr,nperseg=256);_,py=welch(y,fs=sr,nperseg=256)
    band=(freq>=200)&(freq<=1700);weight=np.minimum(px,py)[band]+1e-20
    spectral=float(np.average(coh[band],weights=weight));controls=[]
    for seconds in (.25,.5,.75):
        _,control=coherence(x,np.roll(y,round(seconds*sr)),fs=sr,nperseg=256)
        controls.append(float(np.average(control[band],weights=weight)))
    advantage=spectral/max(max(controls),.005)
    sos=butter(3,[200,1700],btype='bandpass',fs=sr,output='sos');envelopes=[]
    step=round(.01*sr)
    for signal in (x,y):
        env=np.abs(hilbert(sosfiltfilt(sos,signal)));count=len(env)//step*step
        envelopes.append(env[:count].reshape(-1,step).mean(axis=1))
    envelope=float(np.corrcoef(*envelopes)[0,1])
    direct=abs(r)>=.96 and residual<=.28
    coloured=spectral>=.12 and advantage>=5 and envelope>=.3
    qualified=ratio>=4 and dominance_fraction>=.85 and (direct or coloured)
    return {'qualified':qualified,'correlation':float(r),'lag_seconds':lag/sr,'rms_ratio':ratio,
            'residual_ratio':residual,'dominance_fraction':dominance_fraction,'strong_channel':strong,
            'spectral_coherence':spectral,'shifted_coherence_controls':controls,'coherence_advantage':advantage,'envelope_correlation':envelope,
            'rule':{'min_abs_correlation':.96,'min_rms_ratio':4.,'max_residual_ratio':.28,'min_dominance_fraction':.85,'max_lag_seconds':.04,
                'alternative_min_coherence':.12,'min_coherence_advantage':5,'min_envelope_correlation':.3}}

def candidates(words):
    channels={c:[w for w in words if str(w.get('source_channel'))==c] for c in ('0','1')}
    a,b=channels['0'],channels['1'];index=collections.defaultdict(list)
    aa=[normalized(w['text']) for w in a];bb=[normalized(w['text']) for w in b]
    for j in range(len(b)-4):index[tuple(bb[j:j+5])].append(j)
    spans=[];covered=set()
    for i in range(len(a)-4):
        for j in index.get(tuple(aa[i:i+5]),[]):
            if (i,j) in covered or abs(a[i]['start']-b[j]['start'])>.6:continue
            size=0
            while i+size<len(a) and j+size<len(b) and aa[i+size]==bb[j+size] and abs(a[i+size]['start']-b[j+size]['start'])<=.65:
                size+=1
            if size<5:continue
            for k in range(size):covered.add((i+k,j+k))
            text=''.join(w['text'] for w in a[i:i+size]).strip()
            if len(set(aa[i:i+size]))<4 or len(text)<25:continue
            spans.append((a[i:i+size],b[j:j+size]))
    return spans

def resolve_copies(data,recording=None,apply=True):
    from .core import signature
    events=[];excluded=set();retained=set();flagged=set();paths={}
    if recording:paths={str(c['channel']):c['path'] for c in recording['data'].get('original_channel_audio',[])}
    for left,right in candidates(data['words']):
        first=min(left[0]['start'],right[0]['start']);last=max(left[-1]['end'],right[-1]['end'])
        evidence={'qualified':False,'reason':'source_audio_unavailable'}
        if set(paths)=={'0','1'}:
            import soundfile as sf
            signals=[];sr=16000
            for ch in ('0','1'):
                with sf.SoundFile(paths[ch]) as f:
                    if f.samplerate!=16000 or f.channels!=1:raise ValueError('Invalid source microphone audio')
                    f.seek(max(0,int((first-.05)*sr)));signals.append(f.read(int((last-first+.1)*sr),dtype='float32'))
            evidence=acoustic_evidence(*signals,sr)
        ids=[[w['word_id'] for w in source] for source in (left,right)]
        gaps=[abs(a['start']-b['start']) for a,b in zip(left,right)]
        tightly_aligned=max(gaps)<=.12 and sum(gaps)/len(gaps)<=.04
        if evidence.get('qualified') and abs(evidence.get('correlation',0))<.96 and not tightly_aligned:
            evidence['qualified']=False;evidence['reason']='word_times_not_tightly_aligned'
        evidence['word_time_gaps']=gaps
        chosen=int(evidence.get('strong_channel','0'));status='applied' if evidence['qualified'] and apply else 'proposed'
        removed=ids[1-chosen] if status=='applied' else []
        # An already retained source cannot become the excluded side of a
        # second decision, and an excluded source cannot justify another cut.
        if set(ids[chosen])&excluded or set(removed)&retained:status='proposed';removed=[]
        event={'decision_id':'d_'+signature(ids)[:16],'kind':'cross_channel_copy','status':status,
               'human_review':'not_reviewed','start':first,'end':last,'text':''.join(w['text'] for w in left).strip(),
               'source_word_ids':ids,'retained_word_ids':ids[chosen] if removed else [],'excluded_word_ids':removed,
               'evidence':evidence,'policy':POLICY,'reduction_enabled':apply}
        events.append(event);excluded.update(removed);retained.update(event['retained_word_ids']);flagged.update(ids[0]+ids[1])
    return events,excluded,flagged
