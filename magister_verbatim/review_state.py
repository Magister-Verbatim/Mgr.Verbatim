"""Manual review semantics shared by the native UI, storage and export."""
from copy import deepcopy
from .core import AppError, signature

DECISIONS=('not_assessed','accepted','rejected','uncertain')

def storage_key(data):
    if data.get('run_id') and data.get('content_fingerprint'):
        return signature(['manual_review',data['run_id'],data['profile'],data['content_fingerprint']])
    return data['fingerprint']

def fresh(data):
    state=dict(schema_version='2.0',kind='manual_review_separate_revision',fingerprint=data['fingerprint'],
        source_artifact_id=data['source_artifact_id'],clean_artifact_id=data['clean_artifact_id'],profile=data['profile'],
        revision=0,position=0,reviews=[dict(chunk_id=c['id'],text=c['text'],checked=False,
            decision='not_assessed',note='',edit_decisions={},applied_edits={},excluded=False,user_overrides=[]) for c in data['chunks']])
    if 'content_fingerprint' in data:state['content_fingerprint']=data['content_fingerprint']
    return state

def known_speakers(data):
    return {chunk['speaker_id']: chunk['speaker'] for chunk in data['chunks'] if chunk.get('speaker_id')}


def valid_speaker_name(name):
    if not isinstance(name, str) or not 0 < len(name) <= 80 or name != name.strip():
        return False
    return not any(code < 32 or 127 <= code <= 159 or 0xD800 <= code <= 0xDFFF
                   or code in (0x2028, 0x2029, 0xFFFE, 0xFFFF) for code in map(ord, name))


def reviewed_speaker(chunk, row, labels):
    override = row.get('speaker_override')
    if override:
        if 'speaker_id' in override:
            speaker_id = override['speaker_id']
            return speaker_id, labels[speaker_id]
        name = override['name']
        return ('manual', name), name
    return chunk.get('speaker_id'), chunk['speaker']


def validate(value,data,*,portable=False):
    error=AppError('REVIEW_MISMATCH')
    if not isinstance(value,dict):raise error
    content=value.get('content_fingerprint')
    if content is not None and content!=data.get('content_fingerprint'):raise error
    if value.get('fingerprint')!=data['fingerprint'] and not (portable and content is not None):raise error
    if any(value.get(k)!=v for k,v in dict(schema_version='2.0',kind='manual_review_separate_revision',
            source_artifact_id=data['source_artifact_id'],
            clean_artifact_id=data['clean_artifact_id'],profile=data['profile']).items()):raise error
    if type(value.get('revision')) is not int or value['revision']<0:raise error
    rows=value.get('reviews')
    if not isinstance(rows,list) or len(rows)!=len(data['chunks']):raise error
    result=fresh(data);result['revision']=value['revision']
    position=value.get('position',0)
    if type(position) is not int or not 0<=position<max(1,len(rows)):raise error
    result['position']=position
    labels = known_speakers(data)
    for i,(r,c) in enumerate(zip(rows,data['chunks'])):
        if not isinstance(r,dict) or r.get('chunk_id')!=c['id'] or type(r.get('checked')) is not bool:raise error
        if not isinstance(r.get('text'),str) or not isinstance(r.get('note'),str) or r.get('decision') not in DECISIONS:raise error
        edits={e['edit_id']:e for e in c['changes']}
        decisions=r.get('edit_decisions',{})
        if not isinstance(decisions,dict) or any(k not in edits or v not in DECISIONS for k,v in decisions.items()):raise error
        result['reviews'][i]={k:r[k] for k in ('chunk_id','text','checked','decision','note')}
        result['reviews'][i]['edit_decisions']=dict(decisions)
        applications=r.get('applied_edits',{})
        if not isinstance(applications,dict):raise error
        for key,record in applications.items():
            if key not in edits or edits[key].get('status')=='applied' or not isinstance(record,dict) or set(record)!={'start','end'}:raise error
            a,b=record['start'],record['end']
            if a is None and b is None:continue
            if type(a) is not int or type(b) is not int or not 0<=a<=b<=len(r['text']):raise error
            if r['text'][a:b]!=edits[key]['after']:raise error
        result['reviews'][i]['applied_edits']=deepcopy(applications)
        if type(r.get('excluded',False)) is not bool:raise error
        result['reviews'][i]['excluded']=r.get('excluded',False)
        overrides=r.get('user_overrides',[])
        if not isinstance(overrides,list) or any(not isinstance(k,str) or k not in edits for k in overrides):raise error
        result['reviews'][i]['user_overrides']=list(dict.fromkeys(overrides))
        if 'speaker_override' in r:
            assignment = r['speaker_override']
            if not isinstance(assignment, dict) or c.get('speaker_id'):
                raise error
            if assignment.keys() == {'speaker_id'}:
                speaker_id = assignment['speaker_id']
                if not isinstance(speaker_id, str) or speaker_id not in labels:
                    raise error
            elif assignment.keys() != {'name'} or not valid_speaker_name(assignment['name']):
                raise error
            result['reviews'][i]['speaker_override'] = dict(assignment)
    return result

def historical_audio(data):
    return (data or {}).get('audio_integrity') in ('mismatch','unknown')

def scope(state, *, data=None):
    rows=[r for r in state['reviews'] if not r.get('excluded',False)]
    excluded=len(state['reviews'])-len(rows)
    total=len(rows);saved=sum(r['checked'] for r in rows);checked=0 if historical_audio(data) else saved
    label=(f'Sprawdzono całą transkrypcję z nagraniem ({checked}/{total})' if total and checked==total else
        f'Kontrola częściowa — sprawdzono {checked} z {total} fragmentów z nagraniem' if checked else
        f'Bez potwierdzenia odsłuchu — 0 z {total} fragmentów')
    if excluded:label+=f' · Pominięto w eksporcie: {excluded}'
    if historical_audio(data):
        label+=f' · Bieżące nagranie niepotwierdzone. Wcześniejsze potwierdzenia: {saved}'
    elif (data or {}).get('audio_integrity')=='missing':
        label+=' · Nagranie niedostępne. Pokazano wcześniej zapisane potwierdzenia.'
    return dict(total=total,checked=checked,excluded=excluded,full=bool(total and checked==total),label=label)
