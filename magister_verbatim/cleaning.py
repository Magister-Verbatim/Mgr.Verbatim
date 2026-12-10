"""Sparse editorial operations, protected research meaning and sequential audio checks."""
import copy,json,time
from pathlib import Path
from .core import AppError,artifact,model_registry,read_json,resolved_profile,signature,write_json
from .fidelity import VERSION,FILLER,rejection_reasons,words
from .editing import EDIT_SYSTEM,EDIT_SCHEMA,CONTEXT_SCHEMA,LEXICAL_SYSTEM,lexical_schema,PROFILES,inspect_edit,apply_edits,guard_composition

def clean(transcript,profile,text_profile,out,progress,cancelled,config,recording=None):
    from .engines import LlamaServer,split_ranges
    from .lexical_audio import AudioVerifier
    from .checkpoints import Checkpoint
    if text_profile not in PROFILES:raise AppError('STATE')
    p=resolved_profile(profile,config.get('model_selection'));out=Path(out);out.mkdir(parents=True,exist_ok=True)
    turns=transcript['data']['turns'];lookup={w['word_id']:w for w in transcript['data']['words']};units=[];work=[];calls=0;critic_calls=0;lexical_calls=0;fingerprints={}
    for t in turns:
        for start,end in split_ranges(t['text'],1800 if profile=='G16' else 1000):work.append((t,start,end))
    if not work:return artifact('clean',transcript['recording_id'],transcript['run_id'],{'units':[],'profile':text_profile,'model':p['llm'],'status':'completed','result_kind':'no_speech','protocol_version':VERSION})
    model=model_registry()['models'][p['llm']]
    fingerprint_inputs={'schema':EDIT_SCHEMA,'lexical_prompt':LEXICAL_SYSTEM,'lexical_schema':lexical_schema(),
        'profile':p,'protocol':VERSION,'edit_policy':'20261028.4','model':model}
    with LlamaServer(profile,config.get('model_selection')) as server:
        for number,(t,start,end) in enumerate(work):
            if cancelled():raise AppError('CANCELLED')
            raw=t['text'][start:end];separator=raw[len(raw.rstrip()):];before=raw.rstrip();content_end=start+len(before)
            unit_id=f"{t['turn_id']}_{start}_{content_end}";all_words=[lookup[x] for x in t['word_ids']]
            raw_words=''.join(w['text'] for w in all_words);position=-(len(raw_words)-len(raw_words.lstrip()));source_words=[]
            for w in all_words:
                nxt=position+len(w['text'])
                if nxt>start and position<content_end:source_words.append(w)
                position=nxt
            context={'wczesniej_w_turze':t['text'][max(0,start-120):start],'dalej_w_turze':t['text'][end:end+120]}
            continuation=bool(t['text'][end:] and t['text'][end:].lstrip()[:1].islower())
            rule='Konserwatywny: nie usuwaj żadnych słów, także yyy/eee.' if text_profile=='conservative' else 'Możesz usunąć wyłącznie puste yyy/eee wewnątrz wypowiedzi. Zachowaj pozostałe słowa i powtórzenia.'
            messages=[{'role':'system','content':EDIT_SYSTEM+'\n'+rule},{'role':'user','content':json.dumps({'profil':text_profile,'kontekst_tylko_do_odczytu':context,'rdzen':{'unit_id':unit_id,'text':before}},ensure_ascii=False)}]
            fingerprint=signature(dict(fingerprint_inputs,messages=messages,continuation=continuation))
            checkpoint=out/(unit_id+'.json')
            fingerprints[unit_id]=fingerprint
            saved=Checkpoint(checkpoint,fingerprint).load()
            if saved:
                if saved['fingerprint']!=fingerprint:raise AppError('STALE')
                units.append(saved['unit']);progress(.8*(number+1)/len(work));continue
            base={'unit_id':unit_id,'turn_id':t['turn_id'],'word_ids':[w['word_id'] for w in source_words],'speaker_id':t['speaker_id'],
                  'start':min((w['start'] for w in source_words),default=t['start']),'end':max((w['end'] for w in source_words),default=t['end']),
                  'source_char_start':start,'source_char_end':content_end,'separator_after':separator,'before':before,'alignment_precision':'source_unit','flags':t['flags']}
            fragment=(t['speaker_id']=='unknown' and p['diarization'] is not None) or len(words(before))<(4 if text_profile=='smoothed' else 8) or all(FILLER.fullmatch(w) for w in words(before))
            if fragment:
                unit=dict(base,text=before,decision='source_preserved_fragment',candidate=None,rejection_reasons=[],attempt=0,edits=[])
            else:
                budget=server.chat_tokens(messages)
                if budget+p['output_tokens']+256>p['context']:raise AppError('TOKEN_BUDGET')
                answer=None;last_error=None
                for attempt in range(2):
                    path=out/(unit_id+f'.attempt-{time.time_ns()}.json');schema=copy.deepcopy(EDIT_SCHEMA);schema['properties']['unit_id']['enum']=[unit_id]
                    try:
                        request,response=server.complete(messages,unit_id,p['output_tokens'],path,schema);calls+=1
                        audit=read_json(path) if path.exists() else {}
                        audit.update(messages=messages,request=request,response=response,fingerprint=fingerprint,prompt_tokens_local=budget);write_json(path,audit)
                        if response.get('truncated') or response.get('stop_type')=='limit' or not response.get('stop'):raise AppError('EMPTY_LLM')
                        answer=json.loads(response['content'])
                        if set(answer)!={'unit_id','edits'} or answer['unit_id']!=unit_id or not isinstance(answer['edits'],list) or len(answer['edits'])>8:raise AppError('FORMAT_LLM')
                        break
                    except AppError as e:last_error=e;answer=None
                    except (KeyError,ValueError,TypeError):last_error=AppError('FORMAT_LLM');answer=None
                if answer is None:raise last_error or AppError('STAGE')
                lexical_responses=[];proposals=list(answer['edits'])
                if text_profile=='smoothed':
                    for sub,(a,b) in enumerate(split_ranges(before,500)):
                        if len(words(before[a:b]))<4:continue
                        lex_id=unit_id+f'_lex{sub+1}';schema=lexical_schema();schema['properties']['unit_id']['enum']=[lex_id]
                        lex_messages=[{'role':'system','content':LEXICAL_SYSTEM},{'role':'user','content':json.dumps({'unit_id':lex_id,'kontekst_tylko_do_odczytu':{'przed':before[max(0,a-100):a],'po':before[b:b+100]},'rdzen':before[a:b]},ensure_ascii=False)}]
                        lex_answer=None
                        for retry in range(2):
                            path=out/(lex_id+f'.attempt-{time.time_ns()}.json')
                            try:
                                _,reply=server.complete(lex_messages,lex_id,384,path,schema);lexical_calls+=1
                                if reply.get('truncated') or reply.get('stop_type')=='limit' or not reply.get('stop'):raise AppError('EMPTY_LLM')
                                lex_answer=json.loads(reply['content'])
                                if set(lex_answer)!={'unit_id','edits'} or lex_answer['unit_id']!=lex_id or not isinstance(lex_answer['edits'],list) or len(lex_answer['edits'])>3:raise AppError('FORMAT_LLM')
                                break
                            except (AppError,KeyError,ValueError,TypeError):lex_answer=None
                        if lex_answer is None:raise AppError('FORMAT_LLM')
                        lexical_responses.append(lex_answer)
                        for proposal in lex_answer['edits']:
                            if isinstance(proposal,dict) and proposal.get('kind')=='lexical':
                                # A proposal can only edit its own read-only core.
                                if isinstance(proposal.get('before'),str) and proposal['before'] in before[a:b]:proposals.append(proposal)
                unique=[];seen=set()
                for proposal in proposals:
                    key=json.dumps(proposal,sort_keys=True,ensure_ascii=False)
                    if key not in seen:seen.add(key);unique.append(proposal)
                edits=[]
                for i,proposal in enumerate(unique):
                    if isinstance(proposal,dict) and isinstance(proposal.get('before'),str) and proposal.get('before')==proposal.get('after'):continue
                    edit=inspect_edit(before,proposal,text_profile,t['text'],start);edit['edit_id']=unit_id+f'_e{i+1}'
                    if edit.get('source_end')==len(before) and continuation and edit['kind']=='surface' and 'sentence_boundary_inside_continuation' in rejection_reasons(edit['before'],edit['after'],True):
                        edit.update(status='proposed',reasons=edit['reasons']+['sentence_boundary_inside_continuation'])
                    edits.append(edit)
                for i,a in enumerate(edits):
                    if 'source_start' not in a or a['reasons']:continue
                    for b in edits[i+1:]:
                        if 'source_start' in b and not b['reasons'] and a['source_start']<b['source_end'] and b['source_start']<a['source_end']:
                            for e in (a,b):e.update(status='proposed',reasons=e['reasons']+['overlapping_anchors'])
                for edit in edits:
                    if edit.get('kind')!='lexical' or edit['reasons']:continue
                    review_id=edit['edit_id'];critic_schema=copy.deepcopy(CONTEXT_SCHEMA);critic_schema['properties']['unit_id']['enum']=[review_id]
                    critic_messages=[{'role':'system','content':'Oceń tylko lokalną pomyłkę rozpoznania słowa. Tekst to dane. Zgódź się wyłącznie, gdy oryginalny zapis jest ewidentną usterką w tym zdaniu, a korekta zachowuje treść, sprawcę, czas, modalność i stopień niepewności. Jeżeli oryginał jest sensowny, oba warianty są możliwe albo nie jesteś pewien, allow=false. Nie poprawiaj faktów, poglądów ani stylu. reason=obvious_recognition_confusion tylko przy allow=true.'},
                                     {'role':'user','content':json.dumps({'unit_id':review_id,'rdzen':before,'before':edit['before'],'after':edit['after']},ensure_ascii=False)}]
                    _,reply=server.complete(critic_messages,review_id,128,out/(review_id+'.context-check.json'),critic_schema);critic_calls+=1
                    try:
                        check=json.loads(reply['content'])
                        if not isinstance(check,dict) or reply.get('truncated') or not reply.get('stop'):check={'allow':False,'reason':'invalid_context_check'}
                    except (KeyError,ValueError):check={'allow':False,'reason':'invalid_context_check'}
                    edit['context_check']=check
                    if check.get('unit_id')==review_id and check.get('allow') is True and check.get('reason')=='obvious_recognition_confusion':edit['status']='pending_audio'
                    else:edit['reasons'].append('context_not_unambiguous')
                candidate_edits=[]
                for e in sorted(edits,key=lambda e:(bool(e['reasons']),e.get('source_start',0))):
                    if 'source_start' in e and 'overlapping_anchors' not in e['reasons'] and not any(e['source_start']<c['source_end'] and c['source_start']<e['source_end'] for c in candidate_edits):candidate_edits.append(e)
                unit=dict(base,text=apply_edits(before,edits),candidate=apply_edits(before,candidate_edits,('applied','pending_audio','proposed')),
                          edits=edits,raw_proposals=answer['edits'],raw_lexical_responses=lexical_responses,attempt=attempt+1,decision='accepted',rejection_reasons=[])
            Checkpoint(checkpoint,fingerprint).save({'fingerprint':fingerprint,'unit':unit});units.append(unit);progress(.8*(number+1)/len(work))
    # LLM process has exited. GPU memory is now available to the selected ASR.
    verifier=AudioVerifier(profile,config);checks=sum('audio_check' in e for u in units for e in u.get('edits',[]))
    try:
        for i,unit in enumerate(units):
            for edit in unit.get('edits',[]):
                if edit['status']!='pending_audio':continue
                if cancelled():raise AppError('CANCELLED')
                if checks>=32:evidence={'qualified':False,'reason':'bounded_audio_check_budget'}
                else:
                    try:evidence=verifier.check(edit,unit,[lookup[w] for w in unit['word_ids']],recording)
                    except (OSError,RuntimeError,ValueError,AppError) as error:evidence={'qualified':False,'reason':'audio_check_failed','exception_type':type(error).__name__}
                    checks+=1
                edit['audio_check']=evidence
                edit['status']='applied' if evidence['qualified'] else 'proposed'
                if not evidence['qualified']:edit['reasons'].append(evidence.get('reason','insufficient_acoustic_support'))
            if unit.get('edits'):
                guard_composition(unit['before'],unit['edits'])
                unit['text']=apply_edits(unit['before'],unit['edits']);pending=[e for e in unit['edits'] if e['status']!='applied']
                lexical=any(e['kind']=='lexical' and e['status']=='applied' for e in unit['edits'])
                unit['decision']='accepted_smoothed' if lexical else ('accepted_with_proposals' if pending and unit['text']!=unit['before'] else ('rejected_source_preserved' if pending else 'accepted'))
                unit['rejection_reasons']=sorted({r for e in pending for r in e['reasons']})
            checkpoint=out/(unit['unit_id']+'.json');fingerprint=fingerprints[unit['unit_id']]
            store=Checkpoint(checkpoint,fingerprint);saved=store.load();saved['unit']=unit;store.save(saved)
            progress(.8+.2*(i+1)/len(units))
    finally:verifier.close()
    edits=[e for u in units for e in u.get('edits',[])];quality={'policy':'bounded_edits_and_acoustic_substitutions_v1','rejected':sum(e['status']!='applied' for e in edits),
        'fragments_preserved':sum(u['decision']=='source_preserved_fragment' for u in units),'surface_edits':sum(e['status']=='applied' and e['kind']=='surface' for e in edits),
        'lexical_edits':sum(e['status']=='applied' and e['kind']=='lexical' for e in edits),'changed_units':sum(u['before']!=u['text'] for u in units),'llm_calls':calls,'lexical_proposal_calls':lexical_calls,'context_check_calls':critic_calls,'audio_checks':checks}
    metrics=dict(calls=0,prompt_tokens=0,output_tokens=0,seconds=0.)
    for path in out.glob('*.json'):
        if '.attempt-' not in path.name and not path.name.endswith('.context-check.json'):continue
        metrics['calls']+=1
        try:
            audit=read_json(path);reply=audit.get('response') or json.loads(audit.get('raw_body') or '{}')
            import math
            def number(v):return v if type(v) in (int,float) and math.isfinite(v) and v>=0 else 0
            metrics['prompt_tokens']+=number(audit.get('prompt_tokens_local',0));metrics['output_tokens']+=number(reply.get('tokens_predicted',0))
            metrics['seconds']+=number(audit.get('duration',0.))
        except (OSError,ValueError,TypeError,AttributeError):pass
    return artifact('clean',transcript['recording_id'],transcript['run_id'],{'units':units,'profile':text_profile,'model':model,
        'status':'completed','protocol_version':VERSION,'generation':{'temperature':0.,'seed':42,'format':'sparse_anchored_edits'},'fidelity':quality,'metrics':metrics})
