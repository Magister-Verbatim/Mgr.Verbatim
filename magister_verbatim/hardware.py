import ctypes, platform, shutil, subprocess
from .core import AppError, cpu_only_installation
from .platform_runtime import MACOS, MAC_PROFILE, MAC_PROFILES

def processor_name():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as key:
            return winreg.QueryValueEx(key, 'ProcessorNameString')[0].strip()
    except OSError:
        return platform.processor()

class Memory(ctypes.Structure):
    _fields_=[('length',ctypes.c_ulong),('load',ctypes.c_ulong),('total',ctypes.c_ulonglong),
              ('available',ctypes.c_ulonglong),('page',ctypes.c_ulonglong),('freepage',ctypes.c_ulonglong),
              ('virt',ctypes.c_ulonglong),('freevirt',ctypes.c_ulonglong),('ext',ctypes.c_ulonglong)]

def supports_avx2():
    return bool(ctypes.windll.kernel32.IsProcessorFeaturePresent(40))

def require_supported_cpu():
    if MACOS:
        version = platform.mac_ver()[0].split('.')
        if platform.machine() != 'arm64' or len(version) < 2 or tuple(map(int, version[:2])) < (14, 0):
            raise AppError('MAC_PLATFORM')
    elif not supports_avx2():
        raise AppError('AVX2')


def detect():
    import psutil
    if MACOS:
        memory = psutil.virtual_memory()
        return dict(system='Darwin', os_version=platform.mac_ver()[0], architecture=platform.machine(),
                    cpu=platform.processor() or 'Apple Silicon', cores=psutil.cpu_count(logical=False),
                    ram_total=memory.total, ram_available=memory.available, gpus=[], recommended=MAC_PROFILE)
    m=Memory();m.length=ctypes.sizeof(m);ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    result={'system':platform.system(),'os_version':platform.version(),'architecture':platform.machine(),
            'cpu':processor_name(),'cores':psutil.cpu_count(logical=False),
            'ram_total':m.total,'ram_available':m.available,'recommended':'C16',
            'avx2':supports_avx2(),'gpus':[]}
    if cpu_only_installation():
        return result
    exe=shutil.which('nvidia-smi') or r'C:\Windows\System32\nvidia-smi.exe'
    try:
        r=subprocess.run([exe,'--query-gpu=name,memory.total,memory.free,driver_version','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=15,creationflags=subprocess.CREATE_NO_WINDOW)
        for line in r.stdout.splitlines():
            n,total,free,driver=[x.strip() for x in line.split(',')]
            result['gpus'].append({'name':n,'total_mib':int(total),'free_mib':int(free),'driver':driver})
    except (OSError,ValueError,subprocess.TimeoutExpired): pass
    result['recommended']='G16' if any(g['total_mib']>=15500 for g in result['gpus']) and m.total>=30*1024**3 else 'C16'
    return result

def mac_model_ram(model):
    # The Windows catalog includes the Windows runtime's baseline memory.
    # These are initial estimates for the three smaller Whisper variants.
    light = {'Systran/faster-whisper-tiny': 4, 'Systran/faster-whisper-base': 5,
             'Systran/faster-whisper-small': 6}
    return light.get(model.get('repo'), model['ram_gb'])


def preflight(profile,stage,selection=None):
    from .core import resolved_profile,model_registry
    if profile == 'G16' and cpu_only_installation():
        raise AppError('CUDA_NOT_INSTALLED')
    p=resolved_profile(profile,selection);role={'clean':'llm','asr':'asr','diarization':'diarization'}[stage]
    if p[role] is None:return {}
    model=model_registry()['models'][p[role]]
    h=detect()
    if MACOS:
        require_supported_cpu()
        if profile not in MAC_PROFILES:
            raise AppError('MAC_PLATFORM')
        # macOS reports unified memory. Check the selected model, rather than a fixed GPU VRAM threshold.
        memory = mac_model_ram(model)
        required = max(1.5, memory * (0.75 if stage == 'clean' else 0.5))
        if h['ram_total'] < memory*1024**3 or h['ram_available'] < required*1024**3:
            raise AppError('RAM')
        return h
    if not h['avx2']: raise AppError('AVX2')
    if h['ram_total']<7*1024**3: raise AppError('RAM')
    need=(max(4,model['ram_gb']*.5) if stage=='clean' and profile=='C16' else 3)*1024**3
    if h['ram_available']<need: raise AppError('RAM')
    if profile=='G16':
        required=max(1,model['vram_gb'])*950
        if not any(g['total_mib']>=required for g in h['gpus']): raise AppError('GPU')
        if not any(g['free_mib']>=required*.85 for g in h['gpus']): raise AppError('GPU')
    return h
