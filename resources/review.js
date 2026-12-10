/* Offline only. No libraries, telemetry, remote fonts or network requests. */
const Review = (() => {
  const xml = s => String(s).replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\ufffe\uffff]/g, '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;').replace(/'/g,'&apos;');
  const fresh = data => ({schema_version:'2.0',kind:'manual_review_separate_revision',fingerprint:data.fingerprint,
    ...(data.content_fingerprint ? {content_fingerprint:data.content_fingerprint} : {}),
    source_artifact_id:data.source_artifact_id,clean_artifact_id:data.clean_artifact_id,profile:data.profile,revision:0,
    reviews:data.chunks.map(c=>({chunk_id:c.id,text:c.text,checked:false,decision:'not_assessed',note:'',applied_edits:{},excluded:false,user_overrides:[]}))});
  function knownSpeakers(data) {
    return new Map(data.chunks.filter(chunk => chunk.speaker_id).map(chunk => [chunk.speaker_id, chunk.speaker]));
  }
  function reviewedSpeaker(chunk, row, labels) {
    const assignment = row.speaker_override;
    if (assignment?.name) return [JSON.stringify(['manual', assignment.name]), assignment.name];
    const id = assignment?.speaker_id || chunk.speaker_id;
    return [id ? JSON.stringify(['id', id]) : null, id ? labels.get(id) : chunk.speaker];
  }
  function validSpeakerName(name) {
    return typeof name === 'string' && name.length > 0 && Array.from(name).length <= 80
      && name === name.trim() && !/[\u0000-\u001f\u007f-\u009f\u2028\u2029\ud800-\udfff\ufffe\uffff]/u.test(name);
  }
  function validate(value,data) {
    const content=value?.content_fingerprint;
    const sameContent=typeof content==='string' && content===data.content_fingerprint;
    if (!value || value.kind!=='manual_review_separate_revision' || value.schema_version!=='2.0' || (content!=null && !sameContent) || (value.fingerprint!==data.fingerprint && !sameContent) || value.profile!==data.profile || value.source_artifact_id!==data.source_artifact_id || value.clean_artifact_id!==data.clean_artifact_id || !Array.isArray(value.reviews) || value.reviews.length!==data.chunks.length || !Number.isSafeInteger(value.revision) || value.revision<0) throw Error('Ten zapis kontroli dotyczy innego wyniku lub jest niekompletny. Stary panel i JSON pozostają zachowane.');
    const safe=fresh(data), labels=knownSpeakers(data);safe.revision=value.revision;
    safe.reviews=value.reviews.map((r,i)=>{
      if (!r || r.chunk_id!==data.chunks[i].id || typeof r.text!=='string' || typeof r.note!=='string' || typeof r.checked!=='boolean' || !['not_assessed','accepted','rejected','uncertain'].includes(r.decision)) throw Error('Nieprawidłowy fragment w zapisie kontroli.');
      const decisions=r.edit_decisions||{},ids=new Set((data.chunks[i].changes||[]).map(e=>e.edit_id));
      if(typeof decisions!=='object'||Array.isArray(decisions)||Object.entries(decisions).some(([k,v])=>!ids.has(k)||!['not_assessed','accepted','rejected','uncertain'].includes(v)))throw Error('Nieprawidłowe oceny propozycji.');
      const applications=r.applied_edits??{},chars=Array.from(r.text),edits=new Map((data.chunks[i].changes||[]).map(e=>[e.edit_id,e]));
      if(typeof applications!=='object'||applications===null||Array.isArray(applications)||Object.entries(applications).some(([k,v])=>{
        if(!edits.has(k)||edits.get(k).status==='applied'||!v||typeof v!=='object'||Array.isArray(v)||Object.keys(v).sort().join(',')!=='end,start')return true;
        if(v.start===null&&v.end===null)return false;
        return !Number.isSafeInteger(v.start)||!Number.isSafeInteger(v.end)||v.start<0||v.start>v.end||v.end>chars.length||chars.slice(v.start,v.end).join('')!==edits.get(k).after;
      }))throw Error('Nieprawidłowy zapis zastosowania propozycji.');
      if(('excluded' in r&&typeof r.excluded!=='boolean')||('user_overrides' in r&&!Array.isArray(r.user_overrides))||(r.user_overrides??[]).some(k=>typeof k!=='string'||!ids.has(k)))throw Error('Nieprawidłowy zapis wykluczenia lub poprawek użytkownika.');
      const result = {chunk_id:r.chunk_id,text:r.text,checked:r.checked,decision:r.decision,note:r.note,edit_decisions:{...decisions},applied_edits:JSON.parse(JSON.stringify(applications)),excluded:r.excluded??false,user_overrides:[...(r.user_overrides??[])]};
      if ('speaker_override' in r) {
        const assignment = r.speaker_override;
        const keys = assignment && typeof assignment === 'object' ? Object.keys(assignment) : [];
        const valid = keys.length === 1 && (
          keys[0] === 'speaker_id' && labels.has(assignment.speaker_id) ||
          keys[0] === 'name' && validSpeakerName(assignment.name));
        if (!valid || data.chunks[i].speaker_id) throw Error('Nieprawidłowe przypisanie mówcy.');
        result.speaker_override = {...assignment};
      }
      return result;
    });return safe;
  }
  function edit(state,index,text) { const r=state.reviews[index];if(r.text!==text){r.text=text;r.checked=false;for(const key of Object.keys(r.applied_edits||{}))r.applied_edits[key]={start:null,end:null};} }
  function applicationLabel(e,r){const record=(r.applied_edits||{})[e.edit_id];return record?(record.start===null?'Sugestię zastosowano ręcznie, a tekst później edytowano':'Zastosowano do bieżącego tekstu ręcznie'):(e.status==='applied'?'Sugestię zastosowano w wyniku automatycznym':'Sugestię pominięto w wyniku automatycznym');}
  function historicalAudio(data){return ['mismatch','unknown'].includes(data.audio_integrity);}
  function scope(state,data={}) {
    const rows=state.reviews.filter(r=>!r.excluded),total=rows.length,excluded=state.reviews.length-total;
    const saved=rows.filter(r=>r.checked).length,checked=historicalAudio(data)?0:saved;
    const audio=historicalAudio(data)?' · Nagranie niezweryfikowane. Zachowane deklaracje historyczne: '+saved:
      data.audio_integrity==='missing'?' · Źródło niedostępne. Pokazano zachowane deklaracje.':'';
    return {total,checked,excluded,full:total>0&&checked===total,
      label:(total>0&&checked===total?'Sprawdzono całą transkrypcję z nagraniem':checked?'Kontrola częściowa — sprawdzono '+checked+' z '+total+' fragmentów z nagraniem':'Bez potwierdzenia odsłuchu — 0 z '+total+' fragmentów')+(excluded?' · Pominięto w eksporcie: '+excluded:'')+audio};
  }
  function zip(files) {
    const encoder=new TextEncoder(),local=[],central=[];let offset=0;
    const u16=(a,n)=>a.push(n&255,(n>>>8)&255),u32=(a,n)=>a.push(n&255,(n>>>8)&255,(n>>>16)&255,(n>>>24)&255);
    const crc=bytes=>{let c=0xffffffff;for(const b of bytes){c^=b;for(let j=0;j<8;j++)c=(c>>>1)^((c&1)?0xedb88320:0);}return (c^0xffffffff)>>>0;};
    for(const [name,text] of Object.entries(files)){
      const n=encoder.encode(name),b=encoder.encode(text),h=[],c=[],sum=crc(b);
      u32(h,0x04034b50);[20,0x800,0,0,33].forEach(v=>u16(h,v));[sum,b.length,b.length].forEach(v=>u32(h,v));u16(h,n.length);u16(h,0);
      const head=Uint8Array.from(h);local.push(head,n,b);
      u32(c,0x02014b50);[20,20,0x800,0,0,33].forEach(v=>u16(c,v));[sum,b.length,b.length].forEach(v=>u32(c,v));[n.length,0,0,0,0].forEach(v=>u16(c,v));u32(c,0);u32(c,offset);central.push(Uint8Array.from(c),n);offset+=head.length+n.length+b.length;
    }
    const size=central.reduce((n,b)=>n+b.length,0),end=[];u32(end,0x06054b50);[0,0,Object.keys(files).length,Object.keys(files).length].forEach(v=>u16(end,v));u32(end,size);u32(end,offset);u16(end,0);
    const result=new Uint8Array(offset+size+end.length);let p=0;for(const b of [...local,...central,Uint8Array.from(end)]){result.set(b,p);p+=b.length;}return result;
  }
  function docx(data,state,date=new Date()) {
    state=validate(state,data);const info=scope(state,data),ns='http://schemas.openxmlformats.org/wordprocessingml/2006/main';
    const run=(s,bold=false)=>'<w:r>'+(bold?'<w:rPr><w:b/></w:rPr>':'')+'<w:t xml:space="preserve">'+xml(s)+'</w:t></w:r>';
    const para=(text,style='Normal')=>'<w:p><w:pPr><w:pStyle w:val="'+style+'"/></w:pPr>'+String(text).split(/\r?\n/).map(x=>run(x)).join('<w:r><w:br/></w:r>')+'</w:p>';
    let body=para('Transkrypcja po kontroli','Title')+para(data.title,'Subtitle')+para(info.label,'Heading1')+para('Wariant: '+(data.profile_label||data.profile)+' · Rewizja: '+state.revision+' · Eksport: '+date.toISOString().slice(0,10))+para('Znacznik „sprawdzono z nagraniem” oznacza, że osoba kontrolująca porównała dany fragment z nagraniem.');
    const timestamp = time => {
      const seconds = Math.max(0, Math.trunc(time));
      const hours = Math.floor(seconds / 3600);
      const minutes = Math.floor(seconds / 60) % 60;
      const fields = hours ? [hours, minutes, seconds % 60] : [minutes, seconds % 60];
      return fields.map(value => String(value).padStart(2, '0')).join(':');
    };
    const historical = historicalAudio(data), labels = knownSpeakers(data);
    let speaker = null, speakerLabel, start, end, total = 0, checked = 0;
    let parts = [], previousTurn = null;
    function writeBlock() {
      if (!total) return;
      const status = checked === total ? 'sprawdzono z nagraniem' :
        checked ? 'sprawdzono z nagraniem ' + checked + ' z ' + total + ' odcinków' : 'bez potwierdzenia odsłuchu';
      body += para(speakerLabel, 'Heading2');
      body += para(timestamp(start) + '–' + timestamp(end) + ' · ' + status, 'Fragment');
      body += para(parts.map(part => part.join('').trim()).filter(Boolean).join(' '));
      total = checked = 0;
      parts = [];
      previousTurn = null;
    }
    data.chunks.forEach((chunk, index) => {
      const row = state.reviews[index];
      const [nextSpeaker, label] = reviewedSpeaker(chunk, row, labels);
      if (!nextSpeaker || nextSpeaker !== speaker) writeBlock();
      speaker = nextSpeaker;
      if (row.excluded) {
        previousTurn = null;
        return;
      }
      if (!total) {
        speakerLabel = label;
        start = chunk.start;
        end = chunk.end;
      } else {
        start = Math.min(start, chunk.start);
        end = Math.max(end, chunk.end);
      }
      total++;
      if (row.checked && !historical) checked++;

      const sourceTurn = chunk.id.replace(/_p[0-9]+$/, '');
      if (row.text && sourceTurn === previousTurn) {
        parts[parts.length - 1].push(row.text);
      } else {
        parts.push([row.text || '[Tekst usunięty podczas kontroli]']);
      }
      previousTurn = row.text ? sourceTurn : null;
    });
    writeBlock();
    const contentTypes='<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/><Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/><Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/></Types>';
    const rels='<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">';
    const style=(id,name,size,{outline='',color='000000',before=160,after=80}={})=>'<w:style w:type="paragraph" w:styleId="'+id+'"><w:name w:val="'+name+'"/><w:basedOn w:val="Normal"/><w:pPr><w:keepNext/><w:spacing w:before="'+before+'" w:after="'+after+'"/>'+outline+'</w:pPr><w:rPr><w:color w:val="'+color+'"/><w:sz w:val="'+size+'"/></w:rPr></w:style>';
    return zip({'[Content_Types].xml':contentTypes,
      '_rels/.rels':rels+'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/></Relationships>',
      'word/document.xml':'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document xmlns:w="'+ns+'"><w:body>'+body+'<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134"/></w:sectPr></w:body></w:document>',
      'word/styles.xml':'<?xml version="1.0" encoding="UTF-8"?><w:styles xmlns:w="'+ns+'"><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri"/><w:sz w:val="22"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="120" w:line="276" w:lineRule="auto"/><w:widowControl/></w:pPr></w:pPrDefault></w:docDefaults><w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'+style('Title','Title',36)+style('Subtitle','Subtitle',24)+style('Heading1','Heading 1',26)+style('Heading2','Heading 2',24,{outline:'<w:outlineLvl w:val="1"/>',after:0})+style('Fragment','Fragment',18,{color:'606870',before:0})+'</w:styles>',
      'word/_rels/document.xml.rels':rels+'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>',
      'docProps/core.xml':'<?xml version="1.0" encoding="UTF-8"?><cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>'+xml(data.title)+'</dc:title><dc:creator>Magister Verbatim — eksport kontroli człowieka</dc:creator><dc:description>'+xml(info.label)+'</dc:description></cp:coreProperties>'});
  }
  async function matchesAudio(file, expected, cancelled) {
    const {size, block_size: blockSize, blocks} = expected;
    if (size <= 0 || size !== file.size || blockSize <= 0 || blocks.length !== Math.ceil(size / blockSize)) return false;
    for (let index = 0; index < blocks.length; index++) {
      if (cancelled()) return false;
      const start = index * blockSize;
      const block = await file.slice(start, start + blockSize).arrayBuffer();
      const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', block));
      const hex = Array.from(digest, byte => byte.toString(16).padStart(2, '0')).join('');
      if (hex !== blocks[index]) return false;
    }
    return true;
  }
  return {xml,fresh,validate,edit,scope,zip,docx,applicationLabel,knownSpeakers,reviewedSpeaker,matchesAudio};
})();
if(typeof module!=='undefined')module.exports=Review;
if(typeof document!=='undefined')(() => {
  const $=id=>document.getElementById(id),data=JSON.parse($('review-data').textContent),key='MAGISTER_VERBATIM-review-'+data.fingerprint;
  let state=Review.fresh(data),current=0,visible=[],begin=0,end=0,playRequest=0,restored=null,displayed=null;
  let verifiedAudio = null, verificationRequest = 0;
  const canConfirm = () => !!verifiedAudio && data.audio_integrity === 'verified';
  const reviewData = () => canConfirm() ? data :
    {...data, audio_integrity: data.audio_integrity === 'mismatch' ? 'mismatch' : 'unknown'};
  const speakerLabels=Review.knownSpeakers(data);
  const speakerName=index=>Review.reviewedSpeaker(data.chunks[index],state.reviews[index],speakerLabels)[1];
  const message=text=>$('message').textContent=text;
  const autosave=$('draft-autosave'),loadDraft=$('draft-load'),deleteDraft=$('draft-delete'),saved=$('saved');
  function draftButtons(exists){
    loadDraft.hidden=!exists||autosave.checked;
    deleteDraft.hidden=!exists;
  }
  function inspectDraft(){
    try {
      const exists=localStorage.getItem(key)!==null;
      draftButtons(exists);
      saved.textContent=exists?'W tej przeglądarce jest zapisany szkic z treścią rozmowy. Możesz go wczytać lub usunąć.':'';
    } catch(e) {
      autosave.disabled=true;
      saved.textContent='Pamięć przeglądarki jest niedostępna. Możesz zapisać kopię JSON.';
    }
  }
  function writeDraft(){
    if(!autosave.checked)return;
    try {
      localStorage.setItem(key,JSON.stringify(state));
      draftButtons(true);
      saved.textContent='Szkic zawiera treść rozmowy i pozostaje w tej przeglądarce do usunięcia.';
    } catch(e) {
      autosave.checked=false;
      inspectDraft();
      saved.textContent='Nie zapisano szkicu w przeglądarce. Zapisz kopię JSON.';
    }
  }
  autosave.checked=false;
  inspectDraft();
  autosave.onchange=()=>{
    if(!autosave.checked){inspectDraft();return;}
    if(!loadDraft.hidden&&!confirm('Zastąpić zapisany szkic bieżącymi poprawkami?')){
      autosave.checked=false;
      return;
    }
    writeDraft();
  };
  loadDraft.onclick=()=>{
    try {
      const raw=localStorage.getItem(key);
      if(raw===null){inspectDraft();return;}
      const loaded=Review.validate(JSON.parse(raw),data);
      if(confirm('Zastąpić bieżące poprawki szkicem z tej przeglądarki?'))replaceState(loaded);
    } catch(e) {message('Nie odczytano szkicu. Możesz wczytać kopię JSON.');}
  };
  deleteDraft.onclick=()=>{
    if(!confirm('Usunąć szkic poprawek z tej przeglądarki? Pobrane kopie trzeba usunąć osobno.'))return;
    autosave.checked=false;
    try {
      localStorage.removeItem(key);
      draftButtons(false);
      saved.textContent='Usunięto szkic i wyłączono autozapis. Bieżące poprawki możesz zapisać jako JSON.';
    } catch(e) {saved.textContent='Nie udało się usunąć szkicu. Sprawdź dane witryn w przeglądarce.';}
  };
  window.addEventListener('storage',event=>{
    if((event.key===key&&event.newValue===null)||event.key===null){
      autosave.checked=false;
      inspectDraft();
    } else if(event.key===key&&!autosave.checked)inspectDraft();
  });
  function syncRestore(){
    if(restored&&(restored.state!==state||restored.after!==JSON.stringify(state.reviews[restored.index])))restored=null;
    $('undo-restore').disabled=!restored;
  }
  function persist(){writeDraft();syncRestore();status();}
  function replaceState(loaded){
    loaded.revision=Math.max(loaded.revision,state.revision);
    state=loaded;restored=null;persist();list();
    message('Wczytano poprawki i potwierdzenia odsłuchu.');
  }
  function status(){const s=Review.scope(state,reviewData());$('status').textContent=s.label;$('export').disabled=!s.total;}
  const option=(value,label)=>{const o=document.createElement('option');o.value=value;o.textContent=label;return o;};
  function list(nextMatch=false){const mode=$('filter').value;visible=data.chunks.map((c,i)=>i).filter(i=>{const c=data.chunks[i];return mode==='all'||mode==='attention'&&(c.flags.length||c.changes.length||c.copies.length)||mode==='asr'&&c.asr||mode==='llm'&&c.changes.length||mode==='unchecked'&&(!canConfirm()||!state.reviews[i].checked);});
    $('jump').replaceChildren(...visible.map(i=>option(i,(i+1)+'. '+data.chunks[i].time+' · '+speakerName(i))));
    if(!visible.includes(current))current=(nextMatch?visible.find(index=>index>current):undefined)??visible[0]??-1;show();}
  function info(text){return '<span tabindex="0" class="info" data-help="'+Review.xml(text)+'">i</span>';}
  function stopPlayback(){
    ++playRequest;begin=0;end=0;
    const player=$('audio');
    player.pause();
    if(player.getAttribute('src')){player.removeAttribute('src');player.load();}
    $('playing').textContent='';
  }
  function clearAudio() {
    const previous = verifiedAudio;
    verifiedAudio = null;
    stopPlayback();
    if (previous) URL.revokeObjectURL(previous.url);
  }
  function audioStatus(text) {
    $('audio-status').textContent = text;
    status();
    list();
  }
  const track = $('track'), picker = $('audio-file'), chooseAudio = $('choose-audio');
  track.replaceChildren(...data.audio.map((source, index) => option(index, source.label + ' · ' + source.filename)));
  const selectedTrack = () => data.audio[track.selectedIndex];
  function showAudioPath() {
    $('audio-path').textContent = selectedTrack() ? 'Zapisana lokalizacja: ' + selectedTrack().path_hint : '';
  }
  track.disabled = chooseAudio.disabled = !data.audio.length;
  track.onchange = () => {
    ++verificationRequest;
    clearAudio();
    showAudioPath();
    audioStatus('Wybierz plik odpowiadający wybranej ścieżce.');
  };
  chooseAudio.onclick = () => picker.click();
  picker.onchange = async () => {
    const file = picker.files[0], expected = selectedTrack();
    picker.value = '';
    if (!file || !expected) return;
    const request = ++verificationRequest;
    const cancelled = () => request !== verificationRequest;
    clearAudio();
    audioStatus('Sprawdzam zgodność pliku z nagraniem…');
    try {
      if (!globalThis.crypto?.subtle) throw Error('Web Crypto');
      const matches = await Review.matchesAudio(file, expected, cancelled);
      if (cancelled()) return;
      if (!matches) {
        audioStatus('Plik różni się od zapisanego nagrania. Wybierz właściwy plik.');
        return;
      }
      verifiedAudio = {label: expected.label, url: URL.createObjectURL(file)};
      audioStatus(canConfirm() ? 'Plik jest zgodny. Możesz potwierdzać odsłuch.' :
        'Plik jest zgodny dla tej ścieżki. Aby potwierdzać odsłuch, odtwórz panel w Magister Verbatim po przywróceniu wszystkich nagrań.');
    } catch (error) {
      if (!cancelled()) audioStatus('Nie udało się zweryfikować pliku. Skorzystaj z „Kontroli” w MagisterVerbatim.');
    }
  };
  function show(){
    if(displayed!==current){stopPlayback();displayed=current;}
    const c=data.chunks[current],r=state.reviews[current],p=visible.indexOf(current);$('previous').disabled=p<=0;$('next').disabled=p<0||p===visible.length-1;$('jump').value=current;
    $('position').textContent=visible.length?(p+1)+' / '+visible.length:'';
    if(!c){$('fragment').textContent='Brak fragmentów w tym widoku.';return;}
    const esc=Review.xml, context=c.sentence_context;
    $('fragment').innerHTML='<h2>'+esc(c.time+' · '+speakerName(current))+'</h2><div>'+c.flags.map(t=>'<span class="badge '+(t.startsWith('ASR:')?'asr':'')+'">'+esc(t)+'</span>').join('')+(c.changes.length?'<span class="badge llm">Redakcja LLM · '+c.changes.length+'</span>':'')+(c.copies.length?'<span class="badge">Możliwe powtórzenia między kanałami</span>':'')+'</div>'+
      (c.asr?'<p class="muted">ASR wskazał słabsze wsparcie rozpoznania. To sygnał do odsłuchu; nie dowód, że słowo zostało pominięte.</p>':'')+
      (context?'<div class="diff"><strong>Kontekst nagrania (ASR)</strong><div class="source">'+
        esc(context.before)+'<mark>'+esc(context.selected)+'</mark>'+esc(context.after)+'</div></div>':'')+
      '<div class="row" id="play-buttons"></div><label for="text"><strong>Tekst po Twoich poprawkach</strong></label><textarea id="text" rows="7"></textarea>'+
      (r.excluded?'<p class="muted">Ten fragment jest pominięty w DOCX.</p>':'')+
      '<div class="row"><button id="restore">Przywróć tekst automatyczny</button><span class="muted">Po edycji odsłuchaj fragment ponownie, aby potwierdzić jego zgodność z nagraniem.</span></div>'+
      '<details><summary>Źródłowy tekst ASR</summary><p class="source">'+esc(c.source)+'</p></details>'+
      (c.changes.length?'<details open><summary>Zmiany i propozycje LLM</summary>'+c.changes.map(e=>'<div class="diff" id="'+esc(e.edit_id)+'"><strong>'+esc(Review.applicationLabel(e,r))+'</strong><br>Przed: <del>'+esc(e.before||'∅')+'</del><br>Po / propozycja: <ins>'+esc(e.after||'∅')+'</ins>'+(e.precise_anchor===false?'<br><small>Brak dokładnego dopasowania; propozycja pokazana w kontekście wypowiedzi.</small>':'')+'</div>').join('')+'</details>':'')+
      (c.copies.length?'<details><summary>Decyzje o kopiach między kanałami</summary>'+c.copies.map(e=>'<p>'+esc(e.text)+' — '+(e.status==='applied'?'jedną kopię pominięto w CLEAN':'obie kopie pozostawiono')+'</p>').join('')+'</details>':'')+
      '<div class="row"><label><input id="checked" type="checkbox"> Sprawdziłem ten fragment z nagraniem</label>'+info('Deklarujesz, że porównałeś cały widoczny fragment tekstu z nagraniem. Dopiero ten wybór daje w DOCX status „sprawdzono z nagraniem”. Samo odtwarzanie ani ocena LLM go nie nadaje.')+'</div>'+
      (c.changes.length?'<div class="row"><label>Moja ocena propozycji LLM <select id="decision"><option value="not_assessed">Bez oceny</option><option value="accepted">Akceptuję</option><option value="rejected">Odrzucam</option><option value="uncertain">Nierozstrzygnięte</option></select></label>'+info('Ocena dotyczy pokazanych zmian i propozycji LLM. Nie potwierdza odsłuchu i sama nie zmienia tekstu. Treść do DOCX popraw bezpośrednio w polu tekstowym.')+'</div>':'')+
      '<label>Uwagi do kontroli <input id="note" class="note" type="text"></label>';
    $('text').value=r.text;$('checked').checked=canConfirm()&&r.checked;
    $('checked').disabled=!canConfirm();$('note').value=r.note;
    if($('decision')){$('decision').value=r.decision;$('decision').onchange=()=>{r.decision=$('decision').value;persist();};}
    $('text').oninput=()=>{Review.edit(state,current,$('text').value);$('checked').checked=r.checked;for(const e of c.changes){const node=$(e.edit_id);if(node)node.querySelector('strong').textContent=Review.applicationLabel(e,r);}persist();};
    $('checked').onchange=()=>{
      if(!canConfirm())return;
      r.checked=$('checked').checked;
      persist();
      if($('filter').value==='unchecked')list(true);
    };$('note').oninput=()=>{r.note=$('note').value;persist();};
    $('restore').onclick=()=>{
      if(r.text===c.text)return;
      const before=JSON.stringify(r);
      Review.edit(state,current,c.text);
      restored={state,index:current,before,after:JSON.stringify(r)};
      persist();show();
    };
    if(verifiedAudio){const b=document.createElement('button');b.textContent='Odsłuch: '+verifiedAudio.label;b.onclick=()=>play(verifiedAudio,c);$('play-buttons').append(b);}
    if(context){
      const button=document.createElement('button');
      button.textContent=context.complete?'Odsłuchaj całe zdanie':'Odsłuchaj kontekst';
      button.disabled=!verifiedAudio;
      button.onclick=()=>play(verifiedAudio,c,context);
      $('play-buttons').append(button);
    }
  }
  function play(source,c,context){
    const player=$('audio'),request=++playRequest;
    player.pause();
    begin=context?context.start:Math.max(0,c.start-1.2);
    end=context?context.end:c.end+1.2;
    const label=context?(context.complete?'Całe zdanie':'Kontekst'):'Odsłuch: '+c.time;
    $('playing').textContent=label+' · '+source.label;
    const go=()=>{if(request!==playRequest||c!==data.chunks[current]||player.getAttribute('src')!==source.url)return;player.currentTime=begin;player.play().catch(()=>message('Kliknij przycisk odtwarzania i sprawdź, czy przeglądarka ma dostęp do pliku nagrania.'));};
    if(player.getAttribute('src')!==source.url){player.src=source.url;player.addEventListener('loadedmetadata',go,{once:true});player.load();}else go();}
  $('audio').addEventListener('timeupdate',()=>{const p=$('audio');if(end&&p.currentTime>=end){if($('loop').checked){p.currentTime=begin;}else p.pause();}});
  $('audio').addEventListener('ended',()=>{if($('loop').checked&&end){$('audio').currentTime=begin;$('audio').play().catch(()=>{});}});
  $('audio').addEventListener('error',()=>{
    if (!verifiedAudio || $('audio').getAttribute('src') !== verifiedAudio.url) return;
    clearAudio();
    audioStatus('Nie udało się odtworzyć sprawdzonego pliku. Wybierz go ponownie lub użyj „Kontroli” w MagisterVerbatim.');
  });
  $('filter').onchange=()=>list();$('jump').onchange=()=>{current=Number($('jump').value);show();};
  $('undo-restore').onclick=()=>{
    syncRestore();
    if(!restored)return;
    current=restored.index;
    state.reviews[current]=JSON.parse(restored.before);
    restored=null;
    persist();list();
  };
  $('previous').onclick=()=>{current=visible[visible.indexOf(current)-1];show();};$('next').onclick=()=>{current=visible[visible.indexOf(current)+1];show();};
  function download(bytes,name,type){const url=URL.createObjectURL(new Blob([bytes],{type})),a=document.createElement('a');a.href=url;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),60000);}
  const stamp=()=>new Date().toISOString().replace(/[-:]/g,'').replace(/\.\d+Z/,'Z');
  $('save').onclick=()=>{download(JSON.stringify({...state,saved_at:new Date().toISOString()},null,2),'MAGISTER_VERBATIM_kontrola_'+data.profile+'_'+stamp()+'.json','application/json');message('Kopia poprawek jest gotowa. Sprawdź pliki pobrane w przeglądarce.');};
  $('export').onclick=()=>{try{state.revision++;persist();const name='06_PO_KONTROLI_'+data.profile+'_'+String(state.revision).padStart(3,'0')+'_'+stamp()+'.docx';const currentData=reviewData();download(Review.docx(currentData,state),name,'application/vnd.openxmlformats-officedocument.wordprocessingml.document');message('Dokument Word — '+name+'. Zapisz w wybranym folderze lub znajdź w Pobranych. '+Review.scope(state,currentData).label+'.');}catch(e){message('Nie udało się przygotować dokumentu Word. Zapisz kopię poprawek w pliku JSON.');}};
  $('load').onclick=()=>$('import').click();$('import').onchange=async()=>{const file=$('import').files[0];if(!file)return;try{const loaded=Review.validate(JSON.parse(await file.text()),data);if(!confirm('Zastąpić bieżący szkic poprawkami z wybranego pliku?'))return;replaceState(loaded);}catch(e){message(e.message); }finally{$('import').value='';}};
  function anchor(){let id;try{id=decodeURIComponent(location.hash.slice(1));}catch(e){return;}const i=data.chunks.findIndex(c=>c.id===id||c.changes.some(e=>e.edit_id===id));if(i>=0){$('filter').value='all';current=i;list();}}
  $('document').textContent=data.title+' · wariant: '+(data.profile_label||data.profile);showAudioPath();
  audioStatus(data.audio.length ? 'Wybierz i sprawdź plik przed potwierdzeniem odsłuchu.' :
    'Brak pliku z sumą kontrolną. Otwórz wynik w „Kontroli” w Magister Verbatim.');
  anchor();window.addEventListener('hashchange',anchor);
})();
