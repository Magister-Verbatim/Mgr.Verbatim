"""Self-contained offline review: all text chunks, audio, edits and DOCX revisions."""
import base64,json
from collections import defaultdict
from pathlib import Path
from .core import AppError,atomic_bytes,require_local,resource,signature
from .review_loops import loop_warnings
from .review_context import sentence_contexts

# Legacy review files include the original flag labels in their fingerprints.
FLAG_LABELS={'asr_low_support':'ASR: słabsze rozpoznanie słów',
    'speaker_unknown':'Nieustalony głos','speaker_conflict':'Niepewny głos',
    'weak_time_alignment':'Niepewne dopasowanie czasu','detected_overlap':'Nakładanie głosów',
    'possible_channel_copy':'Możliwy przesłuch między mikrofonami'}
DISPLAY_FLAGS={
    'ASR: słabsze rozpoznanie słów':'ASR: słowa rozpoznane z mniejszą pewnością',
    'Nieustalony głos':'Nie rozpoznano mówcy',
    'Niepewny głos':'Niepewne przypisanie mówcy',
    'Niepewne dopasowanie czasu':'Niepewny znacznik czasu',
    'Nakładanie głosów':'Możliwa równoczesna mowa',
    'Możliwy przesłuch między mikrofonami':'Możliwe powtórzenie między mikrofonami',
}

def review_data(transcript,clean,config,*,audio_checks=None):
    from .export import assembled_turns,name_for,timestamp
    from .presentation import chunks
    from .editing import PROFILES
    source=transcript if clean else dict(transcript,data=dict(transcript['data'],turns=transcript['data'].get('source_turns',transcript['data']['turns'])))
    words={w['word_id']:w for w in transcript['data']['words']}
    edits_by_turn=defaultdict(list)
    for unit in (clean or {}).get('data',{}).get('units',[]):
        proposals=unit.get('edits',[])
        if 'edits' not in unit and (unit['before']!=unit['text'] or unit.get('candidate')):
            proposals=[dict(edit_id=unit['unit_id']+'_legacy',before=unit['before'],after=unit.get('candidate') or unit['text'],
                status='proposed' if unit.get('decision')=='rejected_source_preserved' else 'applied',source_start=0,source_end=len(unit['before']))]
        for edit in proposals:
            a=edit.get('source_start');b=edit.get('source_end')
            precise=isinstance(a,int) and isinstance(b,int) and 0<=a<b<=len(unit['before'])
            if not precise:a,b=0,len(unit['before'])
            edits_by_turn[unit['turn_id']].append(dict(edit,turn_id=unit['turn_id'],a=unit.get('source_char_start',0)+a,
                b=unit.get('source_char_start',0)+b,precise_anchor=precise))
    copy_decisions=transcript['data'].get('copy_decisions',[])
    copies_by_word=defaultdict(list)
    for index,decision in enumerate(copy_decisions):
        for word_id in set(decision.get('retained_word_ids',[])+decision.get('excluded_word_ids',[])):
            copies_by_word[word_id].append(index)
    items=[]
    projected_chunks=list(chunks(assembled_turns(source,clean),source))
    for chunk in projected_chunks:
        flags=sorted({f for wid in chunk['word_ids'] for f in words[wid].get('flags',[]) if f in FLAG_LABELS})
        changes=[e for e in edits_by_turn.get(chunk['source_turn_id'],()) if e['b']>chunk['source_char_start'] and e['a']<chunk['source_char_end']]
        copy_indices={index for word_id in chunk['word_ids'] for index in copies_by_word.get(word_id,())}
        copies=[copy_decisions[index] for index in sorted(copy_indices)]
        speaker_id=chunk.get('speaker_id') or 'unknown'
        items.append(dict(id=chunk['chunk_id'],start=chunk['start'],end=chunk['end'],time=timestamp(chunk['start'])+'–'+timestamp(chunk['end']),
            speaker=name_for(speaker_id,transcript,config),text=chunk['text'],source=chunk['source_text'],
            flags=[FLAG_LABELS[f] for f in flags],asr=bool('asr_low_support' in flags),changes=changes,copies=copies))
    audio=transcript['data'].get('review_audio',{});fallback=Path(config.get('source_path',''))
    sources=[]
    qualified=[]
    for channel,path in (audio or {'mix':str(fallback)}).items():
        try:uri=require_local(path).as_uri()
        except (AppError,OSError):continue
        source=dict(label='miks' if channel=='mix' else 'mikrofon '+str(int(channel)+1),url=uri)
        sources.append(source)
        check=(audio_checks or {}).get(channel,{})
        if check.get('status')=='verified':
            item=dict(source,sha256=check['sha256'],identity=check['identity'])
            if 'browser_file' in check:
                item['browser_file']=dict(check['browser_file'],filename=Path(path).name,path_hint=str(path))
            qualified.append(item)
    result=dict(schema_version='2.0',title=Path(config['source_path']).stem,source_artifact_id=transcript['artifact_id'],
        clean_artifact_id=(clean or {}).get('artifact_id'),profile=config.get('text_profile') if clean else 'ASR',chunks=items,audio=sources)
    result['profile_label']=PROFILES.get(result['profile'],'ASR — bez redakcji LLM')
    result['fingerprint']=signature(result)
    result['content_fingerprint']=signature({
        'source_artifact_id':result['source_artifact_id'],'clean_artifact_id':result['clean_artifact_id'],
        'profile':result['profile'],'chunks':[{k:v for k,v in c.items() if k!='speaker'} for c in items],
    })
    # Formatting metadata must not change the identity of a saved correction.
    loop_flags = loop_warnings(transcript['data']['words'])
    contexts = sentence_contexts(projected_chunks, transcript['data']['words'])
    for item, chunk, context in zip(items, projected_chunks, contexts):
        item['flags']=[DISPLAY_FLAGS[flag] for flag in item['flags']]
        item['flags'].extend(dict.fromkeys(loop_flags[wid] for wid in chunk['word_ids'] if wid in loop_flags))
        if context:
            item['sentence_context'] = context
        speaker_id=chunk.get('speaker_id')
        if speaker_id and speaker_id!='unknown':
            item['speaker_id']=speaker_id
    result['run_id']=transcript['run_id']
    if audio_checks is not None:
        states={check['status'] for check in audio_checks.values()}
        result['audio_integrity']=next((s for s in ('mismatch','unknown','missing') if s in states),
                                      'verified' if states else 'unknown')
        result['audio']=qualified
    return result

def write_review(path,transcript,clean,config,*,audio_checks=None):
    view=review_data(transcript,clean,config,audio_checks=audio_checks)
    view['audio']=[dict(item['browser_file'],label=item['label'])
                   for item in view['audio'] if 'browser_file' in item]
    data=json.dumps(view,ensure_ascii=False).replace('<','\\u003c').replace('\u2028','\\u2028').replace('\u2029','\\u2029')
    template=resource('resources/review.html').read_text(encoding='utf8')
    script=resource('resources/review.js').read_text(encoding='utf8')
    mark = resource('resources/branding/v1/svg/magister_verbatim-mark-micro-navy.svg')
    icon = base64.b64encode(mark.read_bytes()).decode('ascii') if mark.is_file() else ''
    page=template.replace('/*MAGISTER_VERBATIM_MARK*/',icon).replace('/*MAGISTER_VERBATIM_SCRIPT*/',script).replace('/*MAGISTER_VERBATIM_DATA*/',data)
    atomic_bytes(path,page.encode('utf8'))
