"""Private, versioned files and content-free errors shared by every module."""
from __future__ import annotations
import contextlib, datetime, errno, hashlib, json, os, tempfile, uuid
from contextvars import ContextVar
from pathlib import Path

class AppError(Exception):
    def __init__(self, code, message=''):
        self.code=code
        super().__init__(message or MESSAGES.get(code, 'Operacja nie została ukończona. Kod: '+code))

MESSAGES={
 'PROJECT_NAME':'Wpisz nazwę projektu od 1 do 120 znaków, która może być nazwą folderu na Windows i macOS.',
 'PROJECT_NAME_TAKEN':'Ta nazwa projektu jest już zajęta. Wpisz inną nazwę.',
 'PROJECT_EXPORT':'Nie udało się zapisać archiwum ZIP. Wybierz dostępny folder i spróbuj ponownie.',
 'PAUSED':'Wstrzymano transkrypcję i zapisano jej postęp. Możesz zamknąć program lub wznowić przetwarzanie.',
 'PROJECT_MISSING':'Nie znaleziono folderu w zapisanej lokalizacji. Mógł zostać przeniesiony lub usunięty; można usunąć nieaktualny wpis z listy.',
 'PROJECT_ACCESS':'Program nie ma dostępu do folderu lub jego plików. Sprawdź uprawnienia i ponów operację.',
 'PROJECT_MANIFEST':'Program nie mógł zweryfikować plików wyników. Możesz usunąć sam wpis z listy.',
 'PROJECT_NESTED':'Ten folder zawiera też wyniki innego projektu. Wybierz osobno folder każdego projektu.',
 'PROJECT_PATH':'Tego folderu nie można przenieść do Kosza. Otwórz właściwy folder wyników na dysku lokalnym lub usuń tylko wpis z listy.',
 'PROJECT_SOURCE':'W folderze projektu znajduje się źródłowe nagranie. Aby je zachować, program nie przeniesie tego folderu do Kosza. Możesz usunąć sam wpis z listy.',
 'PROJECT_CHANGED':'Zawartość projektu zmieniła się od wyświetlenia potwierdzenia. Sprawdź projekt i ponów operację.',
 'PROJECT_TRASH':'Nie udało się przenieść projektu do Kosza. Zamknij okna używające jego plików i sprawdź dostępność Kosza. Pliki możesz pozostawić na dysku i usunąć sam wpis z listy.',
 'REVIEW_MISMATCH':'Zapis kontroli dotyczy innej wersji tekstu. Otwórz właściwy wariant transkrypcji i spróbuj ponownie.',
 'REVIEW_SAVE':'Nie udało się zapisać poprawek. Ponów zapis lub zapisz kopię JSON w innym folderze.',
 'REVIEW_CONFLICT':'Zapis kontroli zmienił się w innym oknie lub programie. Zachowaj kopię JSON i ponownie otwórz projekt.',
 'DATA_ROOT':'Nie można otworzyć folderu danych Magister Verbatim. Wymagany jest pusty folder lokalny lub folder danych należący do tego konta.',
 'TEXT_PROFILES':'Wybierz co najmniej jeden wariant redakcji lub wyłącz redakcję modelem językowym.',
 'NETWORK':'Ten etap działa lokalnie. Modele można pobrać w oknie „Modele”.',
 'FIREWALL':'Brakuje wymaganych reguł Zapory Windows. Uruchom instalator jako administrator i wybierz naprawę.',
 'FIREWALL_DISABLED':'Co najmniej jeden profil Zapory Windows jest wyłączony. Włącz Zaporę Windows dla wszystkich profili lub skontaktuj się z administratorem.',
 'FIREWALL_UNAVAILABLE':'Nie można odczytać stanu Zapory Windows. Sprawdź dostępność jej usługi lub skontaktuj się z administratorem.',
 'MAC_PLATFORM':'Ten wariant wymaga Maca z Apple Silicon i systemem macOS 14 lub nowszym.',
 'MAC_NETWORK':'Nie udało się potwierdzić systemowej blokady sieci dla przetwarzania nagrań w macOS.',
 'MODEL_MISSING':'Brakuje przygotowanych modeli dla wybranych ustawień. Otwórz „Modele” i przygotuj je lub zmień model.',
 'MODEL_RETIRED':'Parakeet jest niedostępny. Wybierz model rozpoznawania mowy oferowany w oknie „Modele”.',
 'MODEL_LANGUAGE':'Wav2Vec2 rozpoznaje tylko mowę po polsku. Wybierz język polski lub użyj modelu Whisper.',
 'MODEL_GLOSSARY':'Wybrany model nie obsługuje słownika. Wybierz Whisper lub wyczyść pole słownika.',
 'MODEL_HASH':'Plik modelu jest niekompletny lub zmieniony. Otwórz „Modele” i przygotuj go ponownie.',
 'ACCESS':'Nie udało się pobrać modelu. Sprawdź token dostępu i upewnij się, że na tej samej stronie konta zaakceptowano warunki modelu.',
 'DOWNLOAD':'Nie udało się dokończyć pobierania. Sprawdź połączenie i wznów przygotowanie modeli, aby wykorzystać pobrane pliki.',
 'INPUT':'Wskaż istniejący lokalny plik WAV, MP3, M4A lub MP4.',
 'SOURCE_UNAVAILABLE':'Nie można otworzyć pliku nagrania. Sprawdź, czy nadal jest w tej lokalizacji i masz do niego dostęp.',
 'SOURCE_CHANGED':'Plik nagrania zmienił się od poprzedniej próby. Ponów transkrypcję, aby użyć jego aktualnej wersji.',
 'AUDIO':'Nie udało się odczytać dźwięku. Sprawdź, czy plik odtwarza się poprawnie.',
 'AUDIO_TIMEOUT':'Odczyt nagrania trwał zbyt długo. Sprawdź, czy dysk z nagraniem jest dostępny, i ponów próbę.',
 'NO_AUDIO_TRACK':'Plik nie zawiera ścieżki dźwiękowej. Wybierz plik z nagraniem.',
 'AUDIO_TRACK':'Nie znaleziono wybranej ścieżki dźwiękowej. Wybierz nagranie i użyj „Zmień ścieżkę…”, a następnie ponów transkrypcję.',
 'AUDIO_CHANNEL':'Nagranie nie ma wybranego kanału. Wybierz „Wspólny miks” lub dostępny kanał i ponów transkrypcję.',
 'CHANNELS':'Po zmiksowaniu kanały niemal się znoszą. Wybierz lewy lub prawy kanał i ponów transkrypcję.',
 'STEREO_REQUIRED':'Tryb „Osobne mikrofony stereo” wymaga dwóch kanałów. Wybierz „Wspólny miks” lub jeden kanał i ponów transkrypcję.',
 'NO_SPEECH':'Model nie rozpoznał mowy. Odsłuchaj nagranie i sprawdź język oraz tryb audio. Jeśli rozmowa jest słyszalna, popraw ustawienia i ponów transkrypcję.',
 'OUTPUT_FOLDER':'Wskaż folder wyników na dysku lokalnym i ponów transkrypcję.',
 'GLOSSARY_FILE':'Nie udało się odczytać słownika. Wybierz dostępny plik TXT zapisany w UTF-8.',
 'GLOSSARY_SIZE':'Słownik przekracza 20 000 znaków. Skróć plik lub wyczyść pole słownika.',
 'DISK':'Na dysku zabrakło wolnego miejsca. Zwolnij miejsce lub wybierz inny folder wyników, a następnie ponów transkrypcję.',
 'RAM':'Brakuje pamięci RAM. Zamknij inne programy lub wybierz mniejszy model i ponów transkrypcję.',
 'AVX2':'Ten procesor nie udostępnia instrukcji AVX2. Magister Verbatim wymaga procesora z obsługą AVX2.',
 'GPU':'Wybrany model wymaga karty graficznej obsługującej CUDA z odpowiednią ilością wolnej pamięci VRAM i aktualnego sterownika. Wybierz mniejszy model albo obliczenia CPU.',
 'CUDA_NOT_INSTALLED':'Magister Verbatim zainstalowano w trybie CPU. Aby użyć CUDA, uruchom instalator ponownie, gdy pobranie pakietów CUDA będzie możliwe.',
 'EMPTY_LLM':'Model językowy zwrócił pustą lub niepełną odpowiedź. Otwórz rozpoznany tekst w Kontroli lub ponów redakcję.',
 'FORMAT_LLM':'Program nie mógł odczytać odpowiedzi modelu językowego. Otwórz rozpoznany tekst w Kontroli lub zapisz dane projektu do diagnozy.',
 'TOKEN_BUDGET':'Fragment był za długi dla modelu językowego. Możesz otworzyć rozpoznany tekst w Kontroli lub ponowić bez redakcji.',
 'STALE':'Zapis próby jest niezgodny z bieżącym nagraniem, ustawieniami lub wersją programu. Rozpocznij nową próbę.',
 'CANCELLED':'Zadanie anulowano. Ukończone etapy pozostają dostępne.',
 'BUSY':'Ten projekt lub plik jest już używany. Odczekaj chwilę albo zamknij inne okno Magister Verbatim i ponów próbę.',
 'STATE':'Program nie mógł odczytać zapisanego wyniku. Sprawdź, czy folder zawiera komplet plików.',
 'PERMISSION':'Nie można odczytać lub zapisać pliku. Zamknij programy używające pliku lub wybierz dostępny folder.',
 'STAGE':'Nie udało się ukończyć tego etapu. Sprawdź ustawienia nagrania i ponów próbę. Jeśli błąd się powtórzy, wyeksportuj dane projektu.',
}

def error_code(error, fallback='STAGE'):
    if isinstance(error, AppError):
        return error.code
    if isinstance(error, OSError):
        if error.errno == errno.ENOSPC or getattr(error, 'winerror', None) in (39, 112):
            return 'DISK'
        if isinstance(error, PermissionError):
            return 'PERMISSION'
    return fallback

def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def uid(prefix): return prefix+'_'+uuid.uuid4().hex
def sha(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for b in iter(lambda:f.read(4*1024*1024),b''): h.update(b)
    return h.hexdigest()
def signature(obj):
    return hashlib.sha256(json.dumps(obj,ensure_ascii=False,sort_keys=True,allow_nan=False).encode('utf-8')).hexdigest()
def read_json(path):
    with open(path,encoding='utf-8') as f: return json.load(f)
def atomic_bytes(path, data):
    path=Path(path);tmp=None
    try:
        path.parent.mkdir(parents=True,exist_ok=True)
        fd,tmp=tempfile.mkstemp(prefix='._pending_',dir=path.parent)
        with os.fdopen(fd,'wb') as f:
            f.write(data); f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    except OSError as e:
        if tmp:
            with contextlib.suppress(OSError): os.unlink(tmp)
        raise AppError('DISK' if getattr(e,'winerror',None)==112 or e.errno==28 else 'PERMISSION') from None
def write_json(path,obj):
    atomic_bytes(path,(json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+'\n').encode('utf-8'))
def artifact(kind, recording_id, run_id, data, inputs=None):
    return dict(schema_version='1.0',artifact_type=kind,artifact_id=uid(kind),
                recording_id=recording_id,run_id=run_id,created_at=now(),inputs=inputs or [],data=data)
def app_root():
    import sys
    return Path(sys.executable).parent if getattr(sys,'frozen',False) else Path(__file__).resolve().parents[1]
def cpu_only_installation():
    from .platform_runtime import MACOS
    return not MACOS and (app_root()/'cpu-only').is_file()
def resource(name):
    import sys
    return Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parents[1])) / name
def home():
    # An explicit location is a supported user preference, never inferred from projects.
    from .data_location import resolve_root
    path=resolve_root()
    path.mkdir(parents=True,exist_ok=True);return path
def settings():
    p=home()/'settings.json'
    from .platform_runtime import MACOS, MAC_PROFILE
    values = read_json(p) if p.exists() else {'hardware_profile':MAC_PROFILE if MACOS else 'C16','model_root':str(home()/'models')}
    if values.get('hardware_profile') == 'G16' and cpu_only_installation():
        values['hardware_profile'] = 'C16'
    return values
def save_settings(obj): write_json(home()/'settings.json',obj)
_candidate_models = ContextVar('magister_verbatim_candidate_models', default=None)

def candidate_model_root():
    return _candidate_models.get()

@contextlib.contextmanager
def use_candidate_models(root):
    directory=Path(root)
    if not directory.is_absolute() or str(directory).startswith('\\\\'):raise AppError('INPUT')
    directory=directory.resolve()
    if str(directory).startswith('\\\\'):raise AppError('INPUT')
    token=_candidate_models.set(directory)
    try:yield directory
    finally:_candidate_models.reset(token)

def model_root(): return candidate_model_root() or Path(settings()['model_root'])
def model_registry():
    from .platform_runtime import MACOS
    registry = read_json(resource('resources/models.lock.json'))
    if MACOS:
        default = dict(device='cpu', compute_type='int8', asr='whisper-tiny',
                       llm=None, diarization=None)
        registry['profiles'].update({
            'mac-cpu': dict(default, context=4096, output_tokens=1024),
            'mac-metal': dict(default, context=8192, output_tokens=2048),
        })
    return registry

RETIRED_ASR='parakeet-v3'

def model_selection(profile, selection=None):
    from .platform_runtime import MACOS, MAC_PROFILES
    if MACOS and profile not in MAC_PROFILES:
        raise AppError('MAC_PLATFORM')
    reg=model_registry();base=reg['profiles'][profile]
    # Keep resolving explicit selections from earlier runs against the same profiles.
    chosen=selection if selection is not None else {'llm': None, **settings().get('model_selection', {})}
    result={role:chosen.get(role,base[role]) for role in ('asr','llm','diarization')}
    if result['asr']==RETIRED_ASR:
        if selection is not None:raise AppError('MODEL_RETIRED')
        result['asr']=base['asr']
    for role,key in result.items():
        if key is None and role in ('diarization', 'llm'):continue
        if key not in reg['models'] or reg['models'][key].get('role',role)!=role:raise AppError('MODEL_MISSING')
    return result

def job_models(configuration):
    selection = model_selection(configuration['hardware_profile'], configuration.get('model_selection'))
    if not configuration.get('clean_enabled', True):
        selection['llm'] = None
    elif selection['llm'] is None:
        raise AppError('MODEL_MISSING')
    return selection

def resolved_profile(profile, selection=None):
    return dict(model_registry()['profiles'][profile],**model_selection(profile,selection))
def safe_event(code,stage='',**kw):
    # Only these fields may reach technical logs or stdout.
    event={'time':now(),'code':code,'stage':stage}
    for k in ('progress','job_id','status','duration','error_code','exception_type'):
        if k in kw: event[k]=kw[k]
    return event
def emit(code,stage='',**kw):
    import sys
    if sys.stdout: print(json.dumps(safe_event(code,stage,**kw),ensure_ascii=False),flush=True)
def require_local(path):
    p=Path(path)
    if str(path).startswith(('\\\\','//')) or '://' in str(path): raise AppError('INPUT')
    p=p.resolve(strict=True)
    if str(p).startswith('\\\\') or not p.is_file() or p.suffix.lower() not in ('.wav','.mp3','.m4a','.mp4'): raise AppError('INPUT')
    return p

@contextlib.contextmanager
def job_lock(path):
    p=Path(path)
    if p.name=='run.lock':
        from .projects import project_guard
        with project_guard(p.parent):
            if not p.parent.is_dir():raise AppError('PROJECT_CHANGED')
            with _file_lock(p):yield
    else:
        with _file_lock(p):yield

@contextlib.contextmanager
def _file_lock(path):
    if os.name != 'nt':
        from .platform_runtime import posix_lock
        with posix_lock(path):
            yield
        return
    import msvcrt
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    f=open(p,'a+b'); f.seek(0);f.write(b'0');f.flush();f.seek(0)
    try: msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
    except OSError:
        f.close();raise AppError('BUSY') from None
    try: yield
    finally:
        f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1);f.close()

def validate_artifact(value):
    import jsonschema, math
    schema=read_json(resource('contracts/artifact.schema.json'))
    jsonschema.Draft202012Validator(schema).validate(value)
    data=value['data']
    def finite(obj):
        if isinstance(obj,float) and not math.isfinite(obj):raise AppError('STATE')
        if isinstance(obj,dict):
            for v in obj.values():finite(v)
            if 'start' in obj and 'end' in obj:
                if not isinstance(obj['start'],(int,float)) or not isinstance(obj['end'],(int,float)) or obj['start']<0 or obj['end']<obj['start']:raise AppError('STATE')
        elif isinstance(obj,list):
            for v in obj:finite(v)
    finite(data)
    if 'variants' in data:
        from .pipeline import selected_text_profiles
        expected=selected_text_profiles({'text_profiles':data.get('profiles',[])})
        if set(expected)!=set(data['variants']):raise AppError('STATE')
        for profile,variant in data['variants'].items():
            validate_artifact(variant)
            if variant['data'].get('profile')!=profile or variant['recording_id']!=value['recording_id'] or variant['run_id']!=value['run_id']:raise AppError('STATE')
    for key,id_key in [('words','word_id'),('segments','segment_id'),('turns','turn_id'),('units','unit_id')]:
        if key in data:
            ids=[x.get(id_key) for x in data[key]]
            if None in ids or len(ids)!=len(set(ids)):raise AppError('STATE')
    if 'words' in data:
        words=data['words'];known={w['word_id'] for w in words}
        if any(b['start']<a['start'] for a,b in zip(words,words[1:])):raise AppError('STATE')
        if 'turns' in data:
            if 'source_turns' in data:
                source_ids=[wid for t in data['source_turns'] for wid in t['word_ids']]
                if len(source_ids)!=len(known) or set(source_ids)!=known:raise AppError('STATE')
            used=[wid for t in data['turns'] for wid in t['word_ids']]
            if data.get('speaker_mode')=='declared_separate_channels':
                excluded=data.get('excluded_word_ids',[])
                documented=[wid for e in data.get('copy_decisions',[]) if e['status']=='applied' for wid in e['excluded_word_ids']]
                if len(excluded)!=len(set(excluded)) or set(excluded)!=set(documented) or not set(excluded)<=known:raise AppError('STATE')
                if len(used)!=len(set(used)) or set(used)!=known-set(excluded):raise AppError('STATE')
                if any(not e['evidence'].get('qualified') or not e['retained_word_ids'] or set(e['retained_word_ids'])&set(excluded) for e in data.get('copy_decisions',[]) if e['status']=='applied'):raise AppError('STATE')
            elif used!=[w['word_id'] for w in words]:raise AppError('STATE')
        if 'segments' in data:
            used=[wid for s in data['segments'] for wid in s['word_ids']]
            if data.get('speaker_mode')=='declared_separate_channels':
                if len(used)!=len(words) or set(used)!=known:raise AppError('STATE')
            elif used!=[w['word_id'] for w in words]:raise AppError('STATE')

