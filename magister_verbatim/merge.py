from .core import artifact, AppError

def group_words(words,channel_mode,excluded=()):
    turns=[];channel_turns={}
    for w in words:
        if w['word_id'] in excluded:continue
        t=channel_turns.get(w['speaker_id']) if channel_mode else (turns[-1] if turns else None)
        if t is None or t['speaker_id']!=w['speaker_id'] or w['start']-t['end']>2.:
            t={'turn_id':f't{len(turns)+1:06}','speaker_id':w['speaker_id'],'start':w['start'],'end':w['end'],'word_ids':[],'flags':[],'text':''};turns.append(t)
            if channel_mode:channel_turns[w['speaker_id']]=t
        t['word_ids'].append(w['word_id']);t['end']=max(t['end'],w['end']);t['text']+=w['text'];t['flags']=sorted(set(t['flags'])|set(w['flags']))
    for t in turns:t['text']=t['text'].strip()
    if channel_mode:turns.sort(key=lambda t:(t['start'],t['end'],t['speaker_id']))
    for number,t in enumerate(turns,1):t['turn_id']=f't{number:06}'
    return turns

def merge(asr,diarization,recording=None,reduce_copies=True):
    source=asr['data'];intervals=sorted(diarization['data']['regular'],key=lambda x:x['start'])
    exclusive=sorted(diarization['data'].get('exclusive',[]),key=lambda x:x['start'])
    exclusive_cursor=0;exclusive_active=[]
    words=[];active=[];cursor=0;copy_events=[];excluded=set();copy_flags=set()
    if source.get('speaker_mode')=='declared_separate_channels':
        from .crosstalk import resolve_copies
        copy_events,excluded,copy_flags=resolve_copies(source,recording,reduce_copies)
    for original in source['words']:
        w=dict(original);a,b=w['start'],w['end']
        while cursor<len(intervals) and intervals[cursor]['start']<=b:
            active.append(intervals[cursor]);cursor+=1
        active=[x for x in active if x['end']>=a]
        scores={}
        for x in active:
            length=max(0.,min(b,x['end'])-max(a,x['start']))
            if a==b and x['start']<=a<=x['end']:length=.001
            if length:scores[x['speaker']]=scores.get(x['speaker'],0.)+length
        ranked=sorted(scores.items(),key=lambda x:(-x[1],x[0]));flags=[]
        duration=max(.001,b-a)
        if not ranked:speaker='unknown';flags.append('speaker_unknown')
        elif len(ranked)>1 and ranked[1][1]/max(ranked[0][1],.001)>.5:
            speaker='unknown';flags.extend(['speaker_conflict','detected_overlap'])
        else:
            speaker=ranked[0][0]
            if len(ranked)>1:flags.append('detected_overlap')
            if ranked[0][1]/duration<.5:flags.append('weak_time_alignment')
        # Community-1's exclusive timeline resolves one display speaker while
        # the regular timeline remains authoritative for overlap/uncertainty.
        while exclusive_cursor<len(exclusive) and exclusive[exclusive_cursor]['start']<=b:
            exclusive_active.append(exclusive[exclusive_cursor]);exclusive_cursor+=1
        exclusive_active=[x for x in exclusive_active if x['end']>=a]
        ex_scores={}
        for x in exclusive_active:
            length=max(0.,min(b,x['end'])-max(a,x['start']))
            if a==b and x['start']<=a<=x['end']:length=.001
            if length:ex_scores[x['speaker']]=ex_scores.get(x['speaker'],0.)+length
        ex_ranked=sorted(ex_scores.items(),key=lambda x:(-x[1],x[0]))
        if speaker=='unknown' and ex_ranked and ex_ranked[0][1]/duration>=.5:
            winner,coverage=ex_ranked[0]
            if (not ranked or winner in scores) and (len(ex_ranked)==1 or coverage>2*ex_ranked[1][1]):
                speaker=winner;flags.append('speaker_exclusive_assignment')
        if source.get('speaker_mode')=='declared_separate_channels' and w.get('channel_speaker'):
            speaker=w['channel_speaker']
            flags=[f for f in flags if f not in ('speaker_unknown','speaker_conflict','weak_time_alignment','speaker_exclusive_assignment')]
            flags.append('speaker_from_channel')
        if w.get('probability',1.)<.45:flags.append('asr_low_support')
        if w['word_id'] in copy_flags:flags.append('possible_channel_copy')
        if w['word_id'] in excluded:flags.append('excluded_acoustic_copy')
        w.update(speaker_id=speaker,speaker_candidates=[{'speaker_id':s,'overlap_seconds':v} for s,v in ranked],
                 exclusive_candidates=[{'speaker_id':s,'overlap_seconds':v} for s,v in ex_ranked],flags=flags)
        words.append(w)
    if [w['word_id'] for w in words]!=[w['word_id'] for w in source['words']]:raise AppError('STATE')
    channel_mode=source.get('speaker_mode')=='declared_separate_channels'
    source_turns=group_words(words,channel_mode);turns=group_words(words,channel_mode,excluded)
    speakers=[]
    for w in words:
        if w['speaker_id']!='unknown' and w['speaker_id'] not in speakers:speakers.append(w['speaker_id'])
    return artifact('transcript_asr',asr['recording_id'],asr['run_id'],
                    {'words':words,'turns':turns,'source_turns':source_turns,'speakers_by_first_occurrence':speakers,
                     'result_kind':source['result_kind'],'speaker_mode':source.get('speaker_mode','diarization'),
                     'audio_processing':source.get('audio_processing',{'method':'disabled'}),
                     'source_asr_artifact_id':asr['artifact_id'],'copy_decisions':copy_events,
                     'excluded_word_ids':sorted(excluded),
                     'review_audio':({'mix':recording['data']['working_audio'],**{str(c['channel']):c['path'] for c in recording['data'].get('original_channel_audio',[])}} if recording else {}),
                     'assignment_rule':'regular_overlap_exclusive_display_v3'})
