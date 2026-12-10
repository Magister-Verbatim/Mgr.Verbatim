"""Speaker activity gating on a fixed timeline, with original audio retained."""
from pathlib import Path
import contextlib
import numpy as np
import soundfile as sf
from .core import AppError,sha

def copy_frame(own,other,ratio):
    if len(own)<2:return False
    own=own.astype('float64');other=other.astype('float64')
    a=float(np.sqrt(np.mean(own**2)));b=float(np.sqrt(np.mean(other**2)))
    if b<=.002 or a>=ratio*b:return False
    if a<1e-9:return True
    own-=own.mean();other-=other.mean();den=float(np.linalg.norm(own)*np.linalg.norm(other))
    return bool(den>1e-12 and abs(float(own@other)/den)>=.98)


def speaker_activity_inputs(channels,diarization,out,cancelled):
    """Use acoustic speaker activity to avoid transcribing a microphone's bleed.

    Map diarized voices to microphones by measured energy on exclusive turns,
    then retain both channels wherever regular diarization detects overlap.
    This does not compare/deduplicate the words "tak"/"nie" or other text.
    """
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    arrays=[]
    for entry in channels:
        signal,sr=sf.read(entry['path'],dtype='float32')
        if sr!=16000:raise AppError('STATE')
        arrays.append(signal)
    if len(arrays)!=2 or len(arrays[0])!=len(arrays[1]):raise AppError('STATE')
    regular=diarization['regular'];voices=sorted({i['speaker'] for i in regular})
    if len(voices)!=2:return None
    calibration=diarization.get('exclusive') or regular;scores={s:0. for s in voices}
    for interval in calibration:
        a=max(0,int(interval['start']*16000));b=min(len(arrays[0]),int(interval['end']*16000))
        if b<=a:continue
        rms=[float(np.sqrt(np.mean(x[a:b].astype('float64')**2))) for x in arrays]
        scores[interval['speaker']]+=(b-a)/16000*float(np.log((rms[0]+1e-8)/(rms[1]+1e-8)))
    mapping={voices[0]:'0',voices[1]:'1'} if scores[voices[0]]>scores[voices[1]] else {voices[0]:'1',voices[1]:'0'}
    if abs(scores[voices[0]]-scores[voices[1]])<1.:return None
    padding=.15;result=[];retained=[];suppressed=[]
    active=[np.zeros(len(arrays[0]),dtype=bool) for _ in range(2)]
    for interval in regular:
        a=max(0,int(interval['start']*16000));b=min(len(arrays[0]),int(interval['end']*16000))
        if b>a:active[int(mapping[interval['speaker']])][a:b]=True
    unknown=~(active[0]|active[1])
    for number,signal in enumerate(arrays):
        if cancelled():raise AppError('CANCELLED')
        # Restore the 0.1.5 activity rule, but keep unclassified gaps instead
        # of treating them as silence. Both voices are kept during detected
        # overlap, irrespective of their relative level.
        gain=(active[number]|unknown).astype('float32')
        for a in range(0,len(signal),800):
            b=min(len(signal),a+800)
            if np.all(gain[a:b]):continue
            own=float(np.sqrt(np.mean(signal[a:b].astype('float64')**2)))
            other=float(np.sqrt(np.mean(arrays[1-number][a:b].astype('float64')**2)))
            # A substantial microphone signal vetoes a diarization cut.
            # This is more permissive than the 0.1.5 rescue ratio of 2.
            if own>.002 and own>=.25*other:gain[a:b]=1.
        # Preserve an onset/offset margin around independent speech. Ramps
        # must not eat the first/last phoneme of a rescued short response.
        kept_edges=np.flatnonzero(np.diff(np.r_[0.,gain,0.]))
        for a,b in zip(kept_edges[::2],kept_edges[1::2]):gain[max(0,a-2400):min(len(gain),b+2400)]=1.
        removed=np.flatnonzero(np.diff(np.r_[0.,1.-gain,0.]))
        suppressed.extend({'channel':str(number),'start':a/16000,'end':b/16000}
                          for a,b in zip(removed[::2],removed[1::2]))
        # 5 ms ramps reduce clicks without moving or shortening the timeline.
        edges=np.flatnonzero(np.diff(np.r_[0.,gain,0.]))
        for a,b in zip(edges[::2],edges[1::2]):
            ramp=min(80,(b-a)//2)
            if ramp:
                gain[a:a+ramp]=np.linspace(0,1,ramp);gain[b-ramp:b]=np.linspace(1,0,ramp)
        target=out/f'speaker-channel-{number}.wav';sf.write(target,signal*gain,16000,subtype='FLOAT')
        result.append({'path':str(target),'sha256':sha(target),'channel':str(number)})
        retained.append(float(np.count_nonzero(gain))/16000)
    mapped={key:[dict(i,speaker='CHANNEL_'+mapping[i['speaker']]) for i in diarization.get(key,[])] for key in ('regular','exclusive')}
    return result,{'method':'speaker_activity_channels_v3','mapping':mapping,'calibration_log_energy_scores':scores,
                   'retained_seconds':retained,'rescue_own_to_other_ratio':.25,'rescue_rms_floor':.002,
                   'frame_ms':50,'ramp_ms':5,'keep_margin_ms':150,'suppressed_intervals':suppressed,
                   'regular':mapped['regular'],'exclusive':mapped['exclusive'],
                   'unclassified_audio_preserved':True,
                   'limitation':'Activity-based suppression can miss very quiet overlap not detected by diarization. Detected overlap, unclassified intervals and original channels are preserved. Disable suppression to compare the original channels.'}


def prepare_channel_inputs(channels,out,cancelled,ratio=.08):
    out=Path(out);intervals=[];counts=[0,0];total=0;previous=[1.,1.]
    with contextlib.ExitStack() as stack:
        readers=[stack.enter_context(sf.SoundFile(c['path'])) for c in channels]
        if len(readers)!=2 or any(r.samplerate!=16000 or r.channels!=1 for r in readers):raise AppError('STATE')
        targets=[out/f'asr-channel-{i}.wav' for i in range(2)]
        writers=[stack.enter_context(sf.SoundFile(p,'w',samplerate=16000,channels=1,subtype='FLOAT')) for p in targets]
        while True:
            if cancelled():raise AppError('CANCELLED')
            blocks=[r.read(800,dtype='float32') for r in readers]
            if len(blocks[0])!=len(blocks[1]):raise AppError('STATE')
            if not len(blocks[0]):break
            rms=[float(np.sqrt(np.mean(b.astype('float64')**2))) for b in blocks]
            for i in range(2):
                gated=copy_frame(blocks[i],blocks[1-i],ratio)
                gain=0. if gated else 1.;block=blocks[i].copy();ramp=min(80,len(block))
                block[:ramp]*=np.linspace(previous[i],gain,ramp,dtype='float32');block[ramp:]*=gain;previous[i]=gain
                if gated:
                    counts[i]+=len(block);start=total/16000;end=(total+len(block))/16000
                    if intervals and intervals[-1]['channel']==str(i) and intervals[-1]['end']==start:intervals[-1]['end']=end
                    else:intervals.append({'channel':str(i),'start':start,'end':end})
                writers[i].write(block)
            total+=len(blocks[0])
    return ([{'path':str(p),'sha256':sha(p),'channel':str(i)} for i,p in enumerate(targets)],
            {'method':'acoustic_linked_gate_v2','ratio':ratio,'min_abs_correlation':.98,'active_rms':.002,'frame_ms':50,'ramp_ms':5,
             'attenuated_seconds':[v/16000 for v in counts],'intervals':intervals,
             'limitation':'Only a strongly correlated weaker signal is gated; independent quiet voices and original channels are preserved.'})
