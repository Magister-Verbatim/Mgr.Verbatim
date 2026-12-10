"""Regenerable exports, source-based timestamps and a complete literal diff."""
import csv, io
import unicodedata
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from . import APP_NAME, __version__, BUILD
from .core import AppError, artifact, atomic_bytes, write_json
from .audit import diff, map_offset

EXPORT_POLICY='2.1-verified-html-audio'

def csv_text(value):
    """CSV transport only; never mutate the literal project/JSON values."""
    if not isinstance(value,str):return value
    normalized=unicodedata.normalize('NFKC',value)
    if normalized.startswith(('\t','\r','\n')) or normalized.lstrip().startswith(('=','+','-','@')):
        return 'Tekst: '+value
    return value

def timestamp(t):
    t=max(0,int(t));h,t=divmod(t,3600);m,s=divmod(t,60)
    return f'{h:02}:{m:02}:{s:02}' if h else f'{m:02}:{s:02}'

def name_for(speaker,transcript,config):
    if speaker=='unknown':return 'Rozmówca nieustalony'
    speakers=transcript['data']['speakers_by_first_occurrence']
    try:return config.get('speaker_names',['Rozmówca 1','Rozmówca 2'])[speakers.index(speaker)]
    except (ValueError,IndexError):return speaker

def review_spans(turn,transcript,*,lookup=None):
    """Localize evidence flags; never label an entire long turn as doubtful."""
    if lookup is None:
        lookup={w['word_id']:w for w in transcript['data']['words']}
    original=turn['source_text'];text=turn['text'];offset=0;spans=[]
    for wid in turn['word_ids']:
        word=lookup[wid];raw=word['text'];token=raw.strip()
        pos=original.find(token,offset)
        if pos<0:continue
        end=pos+len(token);offset=end
        flags=set(word.get('flags',[]));labels=[]
        if 'asr_low_support' in flags:labels.append('tekst?')
        if 'possible_channel_copy' in flags:labels.append('przesłuch?')
        if flags & {'speaker_unknown','speaker_conflict','weak_time_alignment'}:labels.append('głos?')
        if 'detected_overlap' in flags:labels.append('nakładanie')
        if not labels:continue
        a=map_offset(original,text,pos);b=map_offset(original,text,end)
        if spans and spans[-1]['labels']==labels and not text[spans[-1]['end']:a].strip():
            spans[-1]['end']=b;spans[-1]['word_ids'].append(wid)
        else:spans.append({'start':a,'end':b,'labels':labels,'word_ids':[wid]})
    return spans

def marked_text(turn,start=0,end=None):
    text=turn['text'];end=len(text) if end is None else end;parts=[];position=start
    for span in sorted(turn.get('review_spans',[]),key=lambda s:s['end']):
        boundary=span['end']
        # Legacy/rejected proposals must never split a word in TXT or DOCX.
        while 0<boundary<len(text) and text[boundary-1].isalnum() and text[boundary].isalnum():boundary+=1
        if boundary<position:continue
        if start<boundary<=end:
            parts.extend([text[position:boundary],' ['+', '.join(span['labels'])+']']);position=boundary
    parts.append(text[position:end]);return ''.join(parts)

def index_units(clean):
    by_turn=defaultdict(list)
    if clean:
        for unit in clean['data']['units']:
            by_turn[unit['turn_id']].append(unit)
    return by_turn

def assembled_turns(transcript,clean=None):
    result=[];units_by_turn=index_units(clean)
    for t in transcript['data']['turns']:
        value=dict(t)
        if clean:
            units=sorted(units_by_turn.get(t['turn_id'],[]),key=lambda u:u['source_char_start'])
            if not units or ''.join(u['before']+u.get('separator_after','') for u in units)!=t['text']:raise AppError('STATE')
            value['text']=''.join(u['text']+u.get('separator_after','') for u in units)
        value['source_text']=t['text'];result.append(value)
    return result

def editorial_spans(turn,clean,*,units=None):
    if units is None:
        units=(unit for unit in clean['data']['units'] if unit['turn_id']==turn['turn_id']) if clean else ()
    result=[]
    for unit in units:
        for edit in unit.get('edits',[]):
            if edit.get('kind')!='lexical' or 'source_start' not in edit:continue
            # Invalid model output belongs in the audit, not as a spurious
            # linguistic warning in the transcript body.
            if edit.get('status')!='applied' and edit.get('reasons'):continue
            a=unit['source_char_start']+edit['source_start'];b=unit['source_char_start']+edit['source_end']
            a=map_offset(turn['source_text'],turn['text'],a);b=map_offset(turn['source_text'],turn['text'],b)
            result.append({'start':a,'end':b,'labels':['korekta' if edit['status']=='applied' else 'sprawdź'],
                'word_ids':unit['word_ids'],'edit_id':edit['edit_id'],'human_review':'not_reviewed'})
    return result

def new_document(title,subtitle):
    from docx import Document
    from docx.shared import Cm,Pt,RGBColor
    doc=Document();section=doc.sections[0]
    properties=doc.core_properties
    properties.author=APP_NAME
    properties.comments=properties.keywords=properties.last_modified_by=''
    properties.created=properties.modified=datetime.now(timezone.utc)
    properties.revision=1
    from docx.oxml.ns import qn
    for element in list(doc.styles.element.iter(qn('w:pBdr'))):element.getparent().remove(element)
    section.page_width=Cm(21);section.page_height=Cm(29.7)
    section.top_margin=Cm(1.8);section.bottom_margin=Cm(1.8);section.left_margin=Cm(1.4);section.right_margin=Cm(1.5)
    for name in ('Normal','Title','Subtitle','Heading 1','Heading 2'):
        s=doc.styles[name];s.font.name='Calibri';s.font.color.rgb=RGBColor(0,0,0)
    normal=doc.styles['Normal'];normal.font.size=Pt(11);normal.paragraph_format.space_after=Pt(5);normal.paragraph_format.line_spacing=1.15
    doc.styles['Title'].font.size=Pt(20);doc.add_paragraph(title,style='Title')
    doc.add_paragraph(subtitle)
    footer=section.footer.paragraphs[0]
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE');footer._p.append(field)
    return doc

def save_docx(doc,path):
    buffer=io.BytesIO();doc.save(buffer);atomic_bytes(path,buffer.getvalue())

def review_link(paragraph,edit_id):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.opc.constants import RELATIONSHIP_TYPE
    link=OxmlElement('w:hyperlink');link.set(qn('r:id'),paragraph.part.relate_to('05_KONTROLA.html#'+edit_id,RELATIONSHIP_TYPE.HYPERLINK,is_external=True))
    run=OxmlElement('w:r');properties=OxmlElement('w:rPr');position=OxmlElement('w:vertAlign');position.set(qn('w:val'),'superscript');properties.append(position)
    size=OxmlElement('w:sz');size.set(qn('w:val'),'16');properties.append(size);run.append(properties);text=OxmlElement('w:t');text.text=' [↗]';run.append(text);link.append(run);paragraph._p.append(link)

def transcript_docx(path,title,turns,transcript,config,variant,quality=None):
    from docx.shared import Cm,Pt,RGBColor
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from .editing import PROFILES
    profile=PROFILES.get(config['text_profile'],config['text_profile'])
    subtitle=f'{variant} · wynik automatyczny · bez potwierdzenia odsłuchu\n{APP_NAME} {__version__} build {BUILD}'
    if variant=='CLEAN':subtitle+=' · profil '+profile
    doc=new_document(title,subtitle)
    if transcript['data'].get('speaker_mode')=='declared_separate_channels':
        doc.add_paragraph('Każdy kanał rozpoznano osobno w trybie „Osobne mikrofony stereo”. Nazwa mówcy odpowiada kanałowi nagrania.')
    doc.add_paragraph('Oznaczenia: [tekst?] — słowa rozpoznane z mniejszą pewnością; [głos?] — niepewne przypisanie mówcy; [nakładanie] — możliwa równoczesna mowa; [przesłuch?] — możliwe powtórzenie między kanałami; [korekta] — automatyczna korekta słowa; [sprawdź] — propozycja do kontroli. Rejestr z odtwarzaniem audio: 05_KONTROLA.html. Brak oznaczenia nie potwierdza zgodności z nagraniem.')
    copies=sum(e['status']=='applied' for e in transcript['data'].get('copy_decisions',[]))
    if copies and variant=='CLEAN':doc.add_paragraph(f'W wyniku redakcji pominięto powtórzenia między kanałami: {copies}. Wszystkie pierwotne słowa ASR i decyzje zachowano w projekcie oraz audycie źródła.')
    if quality and variant=='CLEAN':
        doc.add_paragraph(f"Korekty słów zastosowane automatycznie: {quality.get('lexical_edits',0)}; propozycje pozostawione do kontroli: {quality.get('rejected',0)}. Zmiany wprowadzono automatycznie. W rejestrze zmian znajdziesz tekst przed redakcją i powody zmian.")
    # A hanging paragraph puts its small time anchor in the left gutter.
    # Consecutive source turns remain separate in JSON, but share the speaker
    # label and flowing body here. Never merge across another speaker.
    body=None;previous_speaker=None
    def paragraph(tick,new_speaker):
        p=doc.add_paragraph();fmt=p.paragraph_format
        fmt.left_indent=Cm(1.65);fmt.first_line_indent=Cm(-1.65);fmt.tab_stops.add_tab_stop(Cm(1.65))
        fmt.space_before=Pt(7 if new_speaker else 0);fmt.space_after=Pt(0);fmt.widow_control=True
        time_run=p.add_run(timestamp(tick) if tick is not None else '')
        time_run.font.size=Pt(8);time_run.font.color.rgb=RGBColor.from_string('929AA3')
        p.add_run('\t');return p
    from .presentation import chunks
    markers=[];last_anchor=None
    for turn in chunks(turns,transcript):
        text=turn['text']
        if not text.strip():continue
        changed=turn['speaker_id']!=previous_speaker
        new_anchor=last_anchor is None or int(turn['start']//30)>int(last_anchor//30)
        if body is None or changed or new_anchor:
            body=paragraph(turn['start'],changed);last_anchor=turn['start']
            markers.append({'time':turn['start'],'turn_id':turn['source_turn_id'],'chunk_id':turn['chunk_id'],
                'word_id':turn['word_ids'][0],'source_char':turn['source_char_start'],
                'target_char':turn['target_char_start'],'display_boundary':turn['target_char_start'],'precision':'source_word_start'})
        elif body.text and not body.text.endswith((' ','\t')) and not text.startswith(' '):body.add_run(' ')
        if changed:body.add_run(name_for(turn['speaker_id'],transcript,config)+': ').bold=True
        body.add_run(marked_text(turn))
        for edit_id in dict.fromkeys(s['edit_id'] for s in turn.get('review_spans',[]) if s.get('edit_id')):review_link(body,edit_id)
        previous_speaker=turn['speaker_id']
    if not turns:doc.add_paragraph('Model nie rozpoznał mowy w tym nagraniu. Odsłuchaj plik i sprawdź ustawienia transkrypcji.')
    save_docx(doc,path);return markers

def write_export_manifest(folder,transcript,clean,config,products):
    # The full reproducibility snapshot is stored by the processing pipeline.
    fields=('hardware_profile','text_profile','text_profiles','clean_enabled','language','speaker_names','channel')
    provenance={'schema_version':'1.0','export_application':__version__,'export_build':BUILD,
                'export_policy':EXPORT_POLICY,'configuration':{key:config[key] for key in fields if key in config},
                'source_artifact_id':transcript['artifact_id'],'clean_artifact_id':clean['artifact_id'] if clean else None,
                'verification':'automatic','products':{key:Path(path).relative_to(folder).as_posix()
                                                       for key,path in products.items()}}
    manifest=folder/'manifest.json'
    write_json(manifest,provenance);products['provenance']=str(manifest)


def export_all(transcript,clean,config,out,*,audio_checks=None):
    if clean and 'variants' in clean['data']:return export_variants(transcript,clean,config,out,audio_checks=audio_checks)
    out=Path(out)/'exports';out.mkdir(parents=True,exist_ok=True)
    title=Path(config['source_path']).stem;products={}
    raw_source=dict(transcript,data=dict(transcript['data'],turns=transcript['data'].get('source_turns',transcript['data']['turns'])))
    raw=assembled_turns(raw_source)
    words={word['word_id']:word for word in transcript['data']['words']}
    units_by_turn=index_units(clean)
    for prefix,variant,turns in [('01_ASR','ASR',raw)]+([('02_CLEAN_'+config['text_profile'],'CLEAN',assembled_turns(transcript,clean))] if clean else []):
        doc=out/(prefix+'.docx')
        display_source=raw_source if variant=='ASR' else transcript
        for turn in turns:
            units=units_by_turn.get(turn['turn_id'],()) if variant=='CLEAN' else ()
            turn['review_spans']=sorted(review_spans(turn,transcript,lookup=words)+editorial_spans(turn,clean,units=units),key=lambda s:(s['end'],s['start']))
        quality=clean['data'].get('fidelity',{}) if clean else {}
        markers=transcript_docx(doc,title,turns,display_source,config,variant,quality);products[prefix+'_docx']=str(doc)
        from .presentation import chunks
        presentation=chunks(turns,display_source)
        text='\n\n'.join(f"[{timestamp(t['start'])}] {name_for(t['speaker_id'],transcript,config)}: {marked_text(t)}" for t in presentation if t['text'].strip())
        atomic_bytes(out/(prefix+'.txt'),(f'{title}\n{variant} — automatyczny, bez potwierdzenia odsłuchu\n\n'+text+'\n').encode('utf-8'))
        products[prefix+'_txt']=str(out/(prefix+'.txt'))
        value={'schema_version':'1.0','recording_id':transcript['recording_id'],'run_id':transcript['run_id'],
               'variant':variant,'verification':'automatic','profile':config['text_profile'] if clean and variant=='CLEAN' else None,
               'turns':turns,'presentation_chunks':presentation,'layout_markers':markers,'source_artifact_id':transcript['artifact_id'],'quality_control':quality if variant=='CLEAN' else {},
               'copy_decisions':transcript['data'].get('copy_decisions',[]),'excluded_word_ids':transcript['data'].get('excluded_word_ids',[]) if variant=='CLEAN' else [],
               'speaker_mode':transcript['data'].get('speaker_mode','diarization'),'audio_processing':transcript['data'].get('audio_processing',{})}
        write_json(out/(prefix+'.json'),value);products[prefix+'_json']=str(out/(prefix+'.json'))
    if clean:
        audit=[];rows=[]
        for unit in clean['data']['units']:
            changes=diff(unit['before'],unit['text'])
            decision=unit.get('decision','accepted');candidate=unit.get('candidate')
            audit.append(dict(unit_id=unit['unit_id'],turn_id=unit['turn_id'],start=unit['start'],end=unit['end'],
                              speaker_id=unit['speaker_id'],before=unit['before'],after=unit['text'],changes=changes,
                              decision=decision,candidate=candidate,rejection_reasons=unit.get('rejection_reasons',[]),
                              edits=unit.get('edits',[]),word_ids=unit.get('word_ids',[]),alignment_precision=unit.get('alignment_precision','source_unit'),human_review='not_reviewed',
                              candidate_changes=diff(unit['before'],candidate) if candidate is not None else []))
            for i,c in enumerate(changes):rows.append({'change_id':unit['unit_id']+f'_{i+1}',
                    'unit_id':unit['unit_id'],'start':unit['start'],'end':unit['end'],
                    'speaker':name_for(unit['speaker_id'],transcript,config),'operation':c['operation'],
                    'before':c['before'],'after':c['after'],'category':c['category'],'review':'not_reviewed',
                    'decision':decision,'rejection_reasons':''})
            if decision in ('rejected_source_preserved','accepted_with_proposals') and not unit.get('edits'):
                rows.append({'change_id':unit['unit_id']+'_rejected','unit_id':unit['unit_id'],'start':unit['start'],'end':unit['end'],
                             'speaker':name_for(unit['speaker_id'],transcript,config),'operation':'proposal_rejected','before':unit['before'],
                             'after':candidate,'category':'requires_review','review':'not_reviewed','decision':decision,
                             'rejection_reasons':'; '.join(unit.get('rejection_reasons',[]))})
            for edit in unit.get('edits',[]):
                if edit['status']=='applied':continue
                rows.append({'change_id':edit['edit_id'],'unit_id':unit['unit_id'],'start':unit['start'],'end':unit['end'],
                    'speaker':name_for(unit['speaker_id'],transcript,config),'operation':'proposal_rejected','before':edit.get('before',''),'after':edit.get('after',''),
                    'category':'lexical_proposal' if edit.get('kind')=='lexical' else 'requires_review','review':'not_reviewed','decision':'source_preserved',
                    'rejection_reasons':'; '.join(edit.get('reasons',[]))})
        value=artifact('changes',transcript['recording_id'],transcript['run_id'],
                       {'units':audit,'profile':config['text_profile'],'algorithm':'difflib_sequence_matcher_literal_v1',
                        'fidelity':clean['data'].get('fidelity',{})})
        write_json(out/'03_ZMIANY.json',value);products['changes_json']=str(out/'03_ZMIANY.json')
        stream=io.StringIO(newline='');fields=['change_id','unit_id','start','end','speaker','operation','before','after','category','review','decision','rejection_reasons']
        writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader()
        writer.writerows({key:csv_text(value) for key,value in row.items()} for row in rows)
        atomic_bytes(out/'03_ZMIANY.csv',stream.getvalue().encode('utf-8-sig'));products['changes_csv']=str(out/'03_ZMIANY.csv')
        doc=new_document(title+' Rejestr zmian','Rejestr pokazuje automatycznie wprowadzone zmiany i pominięte sugestie modelu językowego. Zgodność tekstu z nagraniem możesz potwierdzić w Kontroli.')
        doc.add_paragraph(f"Profil: {config['text_profile']}. Jednostek: {len(audit)}. Operacji: {len(rows)}. Pełne wejścia i odpowiedzi modelu pozostają w prywatnym projekcie.")
        table=doc.add_table(rows=1,cols=4);table.autofit=False
        from docx.shared import Cm
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        for column,width in zip(table.columns,[3.2,3.8,5.55,5.55]):column.width=Cm(width)
        borders=OxmlElement('w:tblBorders')
        for edge in ('top','left','bottom','right','insideH','insideV'):
            e=OxmlElement('w:'+edge);e.set(qn('w:val'),'single');e.set(qn('w:sz'),'4');e.set(qn('w:color'),'D9D9D9');borders.append(e)
        table._tbl.tblPr.append(borders)
        for cell,label in zip(table.rows[0].cells,['Czas i rozmówca','Operacja','Przed','Po']):cell.text=label
        for row in rows:
            cells=table.add_row().cells
            for cell,text in zip(cells,[timestamp(row['start'])+'\n'+row['speaker'],row['operation']+'\n'+row['change_id']+'\n'+row['rejection_reasons'],row['before'] or '∅',row['after'] or '∅']):cell.text=text
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        header=OxmlElement('w:tblHeader');table.rows[0]._tr.get_or_add_trPr().append(header)
        for cell in table.rows[0].cells:
            shading=OxmlElement('w:shd');shading.set(qn('w:fill'),'E7ECF0');cell._tc.get_or_add_tcPr().append(shading)
            for run in cell.paragraphs[0].runs:run.bold=True
        if not rows:doc.add_paragraph('Model językowy nie zmienił tekstu. Jakość transkrypcji możesz sprawdzić w Kontroli.')
        save_docx(doc,out/'03_ZMIANY.docx');products['changes_docx']=str(out/'03_ZMIANY.docx')
    write_json(out/'04_AUDYT_ZRODLA.json',{'source_asr_artifact_id':transcript['data'].get('source_asr_artifact_id'),
        'source_word_count':len(transcript['data']['words']),'presented_word_count':sum(len(t['word_ids']) for t in transcript['data']['turns']),
        'words':transcript['data']['words'],'source_turns':transcript['data'].get('source_turns',transcript['data']['turns']),
        'excluded_word_ids':transcript['data'].get('excluded_word_ids',[]),'copy_decisions':transcript['data'].get('copy_decisions',[]),'human_review':'not_reviewed'})
    products['source_decisions_json']=str(out/'04_AUDYT_ZRODLA.json')
    from .review import write_review
    write_review(out/'05_KONTROLA.html',transcript,clean,config,audio_checks=audio_checks);products['review_html']=str(out/'05_KONTROLA.html')
    write_export_manifest(out,transcript,clean,config,products)
    return artifact('manifest',transcript['recording_id'],transcript['run_id'],
                    {'configuration':config,'stages':{},'status':'completed',
                     'requested_outputs':['ASR','CLEAN','CHANGES'] if clean else ['ASR'],'products':products})

def export_variants(transcript,clean,config,out,*,audio_checks=None):
    import html
    from .editing import PROFILES
    folder=Path(out)/'exports';folder.mkdir(parents=True,exist_ok=True)
    index=folder/'05_KONTROLA.html';products={'review_html':str(index)};links=[]
    for profile in clean['data']['profiles']:
        result=export_all(transcript,clean['data']['variants'][profile],dict(config,text_profile=profile),folder/profile,
                          audio_checks=audio_checks)
        products.update({profile+'_'+key:value for key,value in result['data']['products'].items()})
        links.append('<li><a href="'+profile+'/exports/05_KONTROLA.html">'+html.escape(PROFILES[profile])+'</a></li>')
    atomic_bytes(index,('''<!doctype html><html lang="pl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Wybierz wariant do kontroli</title><style>body{font:18px/1.6 system-ui;max-width:760px;margin:40px auto;padding:20px;color:#182635}li{margin:18px 0}</style><h1>Wybierz wariant do kontroli</h1><p>Warianty mają ten sam tekst przed redakcją. Poprawki i potwierdzenia odsłuchu zapisują się osobno dla każdego wariantu.</p><ul>'''+''.join(links)+'</ul></html>').encode('utf8'))
    write_export_manifest(folder,transcript,clean,config,products)
    return artifact('manifest',transcript['recording_id'],transcript['run_id'],{'configuration':config,'stages':{},'status':'completed','requested_outputs':['ASR','CLEAN','CHANGES'],'products':products})
