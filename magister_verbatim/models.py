"""Pinned downloads. Imported for network operations only by Prepare.exe."""
from pathlib import Path
import hashlib, os, re, shutil, time
from .core import AppError, model_registry, model_root, model_selection, resolved_profile, read_json, write_json, signature
from . import BUILD, PACKAGE_NAME, __version__
DOWNLOAD_CHUNK=256*1024*1024
BIELIK_TERMS='https://www.bielik.ai/regulamin/'
BIELIK_NOTICE=('SpeakLeash podaje, że Bielik 3 jest dla osób pełnoletnich i nie wolno nim przetwarzać '
               'danych osobowych, także lokalnie. Nie przekazuj mu transkrypcji pozwalającej rozpoznać osobę, '
               'na przykład po nazwisku i miejscu pracy. Wybierz samą transkrypcję i ręczną korektę.')

def selected_keys(profile,selection=None):
    p=resolved_profile(profile,selection)
    return [p[k] for k in ('asr','diarization','llm') if p[k] is not None]

def checked_path(root, name):
    dest=(Path(root)/name).resolve()
    if not dest.is_relative_to(Path(root).resolve()):raise AppError('MODEL_HASH')
    return dest

def verify_file(path, spec, cancelled=lambda:False):
    if not path.is_file() or path.stat().st_size!=spec['size']:return None
    h=hashlib.sha256();g=hashlib.sha1() if not spec.get('sha256') else None
    if g:g.update(b'blob '+str(spec['size']).encode()+b'\0')
    with path.open('rb') as f:
        while b:=f.read(4*1024*1024):
            if cancelled():raise AppError('CANCELLED')
            h.update(b)
            if g:g.update(b)
    digest=h.hexdigest()
    if spec.get('sha256'):
        if digest!=spec['sha256']:return None
    elif spec.get('git_blob'):
        if not g or g.hexdigest()!=spec['git_blob']:return None
    else:raise AppError('MODEL_HASH')
    s=path.stat();return {'sha256':digest,'size':s.st_size,'mtime_ns':s.st_mtime_ns}

def status(profile,full=False,selection=None):
    selection = model_selection(profile, selection)
    root=model_root();state_path=root/'state.json'
    state=read_json(state_path) if state_path.exists() else {'files':{},'profiles':{}}
    missing=[]
    registry=model_registry()
    for key in selected_keys(profile,selection):
        for spec in registry['models'][key]['files']:
            rel=key+'/'+spec['path'];p=checked_path(root,rel);saved=state.get('files',{}).get(rel,{})
            s=p.stat() if p.exists() else None
            if full:
                ok=bool(verify_file(p,spec))
            else:ok=bool(s and saved.get('size')==s.st_size and saved.get('mtime_ns')==s.st_mtime_ns)
            if not ok:missing.append(rel)
    qualified_state=state.get('profiles',{}).get(qualification_key(profile,selection),{})
    qualified=qualified_state.get('self_test')=='passed' and qualified_state.get('build')==BUILD and qualified_state.get('profile_sha256')==profile_signature(profile,selection)
    return {'files_ready':not missing,'ready':not missing and qualified,'missing':missing,'self_test':qualified}

def readiness(profile, selection=None):
    """Report separately qualified ASR and full processing selections."""
    selection = model_selection(profile, selection)
    full = status(profile, selection=selection)
    base = full if not selection['llm'] else status(profile, selection=dict(selection, llm=None))
    return base, full

def _download_file(session,spec,dest,token,progress,cancelled,diagnostic,
                   max_attempts=64,max_stalls=8):
    """Resume durable bytes after transient failures; never log URLs or tokens."""
    import requests
    part=dest.with_name(dest.name+'.part');stalls=0
    # A crash after the final byte but before rename must not discard a valid file.
    complete=verify_file(part,spec,cancelled)
    if complete:
        part.replace(dest);s=dest.stat();return dict(complete,mtime_ns=s.st_mtime_ns)
    if part.exists() and part.stat().st_size>=spec['size']:part.unlink()
    for attempt in range(1,max_attempts+1):
        if cancelled():raise AppError('CANCELLED')
        offset=part.stat().st_size if part.exists() else 0
        if shutil.disk_usage(dest.parent).free < spec['size']-offset+1024**3:raise AppError('DISK')
        headers={'User-Agent':f'{PACKAGE_NAME}/{__version__}','Accept-Encoding':'identity'}
        if token:headers['Authorization']='Bearer '+token.strip()
        range_end=min(spec['size']-1,offset+DOWNLOAD_CHUNK-1) if spec['size']>DOWNLOAD_CHUNK else None
        if range_end is not None:headers['Range']=f'bytes={offset}-{range_end}'
        elif offset:headers['Range']=f'bytes={offset}-'
        reason='incomplete';http_status=None
        try:
            # A new URL request on each retry refreshes expiring CDN redirects.
            with session.get(spec['url'],params={'download':'true','magister_verbatim':str(time.time_ns())},
                             headers=headers,stream=True,timeout=(20,60)) as response:
                http_status=response.status_code
                if http_status in (401,403):
                    from urllib.parse import urlsplit
                    host=urlsplit(response.url).hostname or ''
                    # A forbidden signed CDN redirect can expire independently
                    # of the user's repository authorization.
                    if not response.history or host in ('huggingface.co','www.huggingface.co'):
                        diagnostic('failed','access',attempt,http_status,offset);raise AppError('ACCESS')
                    raise requests.ConnectionError('Expired download redirect')
                if http_status==429 or http_status in (408,425) or http_status>=500:
                    reason='http_transient';raise requests.ConnectionError('Transient download response')
                if 400<=http_status<500:
                    diagnostic('failed','http_status',attempt,http_status,offset);raise AppError('DOWNLOAD')
                response.raise_for_status()
                if http_status==206:
                    match=re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)',response.headers.get('Content-Range',''))
                    if not match or int(match[1])!=offset or int(match[3])!=spec['size'] or not offset<=int(match[2])<spec['size'] or (range_end is not None and int(match[2])>range_end):
                        reason='range';raise requests.ConnectionError('Invalid download range')
                elif http_status==200:
                    # Server ignored Range: replace the partial stream, never append.
                    offset=0
                else:
                    diagnostic('failed','http_status',attempt,http_status,offset);raise AppError('DOWNLOAD')
                count=offset;last=0
                with part.open('ab' if offset else 'wb') as f:
                    for block in response.iter_content(1024*1024):
                        if cancelled():raise AppError('CANCELLED')
                        if not block:continue
                        if count+len(block)>spec['size']:raise AppError('MODEL_HASH')
                        f.write(block);count+=len(block)
                        if time.monotonic()-last>.25:
                            progress(count,'download');last=time.monotonic()
                    f.flush();os.fsync(f.fileno())
                progress(count,'verify')
                valid=verify_file(part,spec,cancelled)
                if valid:
                    part.replace(dest);s=dest.stat();diagnostic('completed','verified',attempt,http_status,s.st_size)
                    return dict(valid,mtime_ns=s.st_mtime_ns)
                if part.stat().st_size>=spec['size']:
                    part.unlink();diagnostic('failed','hash',attempt,http_status,count);raise AppError('MODEL_HASH')
                if http_status==206 and count==int(match[2])+1:
                    # A complete bounded range is progress, not a network
                    # failure. Avoid giant CDN responses for multi-GB weights.
                    continue
        except requests.RequestException as error:
            if isinstance(error,requests.Timeout):reason='timeout'
            elif reason=='incomplete':reason='connection'
        except OSError as error:
            raise AppError('DISK' if getattr(error,'winerror',None)==112 or error.errno==28 else 'PERMISSION') from None
        after=part.stat().st_size if part.exists() else 0
        # Long progressing downloads may reconnect repeatedly. Bound both
        # non-progressing failures and the total number of reconnects.
        stalls=0 if after-offset>=1024*1024 else stalls+1
        diagnostic('retrying',reason,attempt,http_status,after)
        if stalls>=max_stalls or attempt==max_attempts:break
        delay=min(20,2**min(stalls+1,4))
        progress(after,'retry')
        deadline=time.monotonic()+delay
        while time.monotonic()<deadline:
            if cancelled():raise AppError('CANCELLED')
            time.sleep(min(.1,max(0,deadline-time.monotonic())))
    diagnostic('failed',reason,attempt,http_status,part.stat().st_size if part.exists() else 0)
    raise AppError('DOWNLOAD')

def download_models(profile,token,progress,cancelled=lambda:False,public_only=False,selection=None,*,only=None):
    import requests
    root=model_root();root.mkdir(parents=True,exist_ok=True)
    if str(root).startswith('\\\\'):raise AppError('INPUT')
    state_path=root/'state.json'
    state=read_json(state_path) if state_path.exists() else {'files':{},'profiles':{}}
    reg=model_registry();keys=[k for k in selected_keys(profile,selection)
                              if (only is None or k in only) and not (public_only and reg['models'][k]['gated'])]
    total=sum(f['size'] for k in keys for f in reg['models'][k]['files'])
    done=0
    with requests.Session() as session:
        for key in keys:
            model=reg['models'][key]
            for spec in model['files']:
                if cancelled():raise AppError('CANCELLED')
                rel=key+'/'+spec['path'];dest=checked_path(root,rel)
                progress(-1,'Sprawdzanie plików — '+key)
                valid=verify_file(dest,spec,cancelled)
                if not valid:
                    dest.parent.mkdir(parents=True,exist_ok=True)
                    def diagnostic(status,reason,attempt,http_status,received):
                        write_json(root/'download-status.json',{'component':key,'file':spec['path'],
                            'status':status,'reason':reason,'attempt':attempt,'http_status':http_status,
                            'received':received,'size':spec['size']})
                    def update(received,phase):
                        if phase=='verify':progress(-1,'Sprawdzanie sumy kontrolnej — '+key)
                        elif phase=='retry':progress((done+received)/total,'Połączenie przerwane. Wznawianie pobierania — '+key)
                        else:progress((done+received)/total,'Pobieranie: '+key)
                    valid=_download_file(session,spec,dest,token if model['gated'] else '',update,cancelled,diagnostic)
                state['files'][rel]=valid;done+=spec['size']
                write_json(state_path,state);progress(done/total,'Sprawdzono plik — '+key)
    qualifications=state.setdefault('profiles',{})
    key=qualification_key(profile,selection)
    if qualifications.get(key,{}).get('self_test')!='passed':
        qualifications[key]={'self_test':'pending'}
    write_json(state_path,state)

def mark_self_test(profile,passed,selection=None):
    p=model_root()/'state.json';state=read_json(p)
    state.setdefault('profiles',{})[qualification_key(profile,selection)]={'self_test':'passed' if passed else 'failed','build':BUILD,'profile_sha256':profile_signature(profile,selection)}
    write_json(p,state)

def profile_signature(profile,selection=None):
    reg=model_registry()
    return signature({'profile':resolved_profile(profile,selection),'models':{k:reg['models'][k] for k in selected_keys(profile,selection)}})

def qualification_key(profile,selection=None):return profile+'-'+profile_signature(profile,selection)[:20]

def model_requirements(profile, model):
    if profile in ('mac-cpu', 'mac-metal'):
        from .hardware import mac_model_ram
        memory = f"{mac_model_ram(model)} GB pamięci współdzielonej · Apple Silicon"
    elif profile == 'G16':
        memory = f"{model['vram_gb']} GB VRAM · NVIDIA CUDA"
    else:
        memory = f"{model['ram_gb']} GB RAM · CPU z AVX2"
    return f'Szacowane wymagania dla wybranego modelu: {memory}'

