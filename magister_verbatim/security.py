"""Application-local privacy controls. OS firewall is mandatory when installed."""
import ipaddress, json, os, socket, subprocess, sys
from pathlib import Path
from .core import AppError, app_root, cpu_only_installation
from .platform_runtime import MACOS

GROUP='MagisterVerbatim local processing'
BINARIES=('MagisterVerbatim.exe','MagisterVerbatim-Worker.exe',r'llama-cpu\llama-server.exe',r'ffmpeg\ffmpeg.exe',r'ffmpeg\ffprobe.exe')

def offline_environment():
    from .core import home
    cache=home()/'cache';cache.mkdir(exist_ok=True)
    os.environ['MPLCONFIGDIR']=str(cache/'matplotlib')
    for k,v in {'HF_HUB_OFFLINE':'1','HF_HUB_DISABLE_TELEMETRY':'1',
                'TRANSFORMERS_OFFLINE':'1','PYANNOTE_METRICS_ENABLED':'0',
                'DO_NOT_TRACK':'1','TOKENIZERS_PARALLELISM':'false',
                'HF_HUB_DISABLE_PROGRESS_BARS':'1'}.items(): os.environ[k]=v
    for k in ('HF_TOKEN','HUGGING_FACE_HUB_TOKEN','OPENAI_API_KEY'):
        os.environ.pop(k,None)

def deny_external_network():
    offline_environment()
    def local(host):
        if host in (None,''): return True
        if isinstance(host,bytes): host=host.decode('ascii',errors='replace')
        try: return ipaddress.ip_address(host).is_loopback
        except ValueError: return host=='localhost'
    old_connect=socket.socket.connect;old_connect_ex=socket.socket.connect_ex;old_gai=socket.getaddrinfo
    def connect(s,address):
        if s.family in (socket.AF_INET,socket.AF_INET6) and not local(address[0]): raise AppError('NETWORK')
        return old_connect(s,address)
    def connect_ex(s,address):
        if s.family in (socket.AF_INET,socket.AF_INET6) and not local(address[0]): return 10013
        return old_connect_ex(s,address)
    def gai(host,*a,**kw):
        if not local(host): raise AppError('NETWORK')
        return old_gai(host,*a,**kw)
    def blocked(*a,**kw): raise AppError('NETWORK')
    socket.socket.connect=connect;socket.socket.connect_ex=connect_ex;socket.getaddrinfo=gai
    socket.gethostbyname=blocked;socket.gethostbyname_ex=blocked

def firewall_status():
    if not getattr(sys,'frozen',False): return {'ready':False,'reason':'development'}
    script=r'''
$ErrorActionPreference='Stop'
$profiles=@(Get-NetFirewallProfile -PolicyStore ActiveStore)
if (@($profiles | Where-Object { $_.Enabled -eq 'False' }).Count -gt 0) {
    @{enabled=$false; coverage=@()} | ConvertTo-Json -Compress
    return
}
if ($profiles.Count -ne 3 -or @($profiles | Where-Object { $_.Enabled -ne 'True' }).Count -ne 0) {
    throw 'Windows Firewall profiles unavailable'
}
$rules=Get-NetFirewallRule -PolicyStore ActiveStore | Where-Object {
    $_.Group -eq 'MagisterVerbatim local processing' -and
    $_.Enabled -eq 'True' -and $_.Action -eq 'Block' -and $_.Profile -eq 'Any'
}
$coverage=@(foreach ($rule in $rules) {
    $port=$rule | Get-NetFirewallPortFilter
    $address=$rule | Get-NetFirewallAddressFilter
    if ($port.Protocol -eq 'Any' -and $port.LocalPort -eq 'Any' -and $port.RemotePort -eq 'Any' -and
        ($address.LocalAddress -join ',') -eq 'Any' -and ($address.RemoteAddress -join ',') -eq 'Any') {
        @{program=($rule | Get-NetFirewallApplicationFilter).Program; direction=$rule.Direction.ToString()}
    }
})
@{ enabled=$true; coverage=$coverage } | ConvertTo-Json -Compress -Depth 3
'''
    try:
        # A mandatory OS check must not execute a PATH replacement or load
        # incompatible PowerShell 7 modules inherited from a calling terminal.
        import ctypes
        system=ctypes.create_unicode_buffer(32768)
        size=ctypes.windll.kernel32.GetSystemDirectoryW(system,len(system))
        if not 0<size<len(system):raise OSError('Windows system directory unavailable')
        shell=Path(system.value)/'WindowsPowerShell/v1.0/powershell.exe'
        environment=dict(os.environ,PSModulePath=str(shell.parent/'Modules'))
        r=subprocess.run([str(shell),'-NoProfile','-NonInteractive','-Command',script],env=environment,
                         capture_output=True,text=True,timeout=30,creationflags=subprocess.CREATE_NO_WINDOW)
        r.check_returncode()
        d=json.loads(r.stdout)
        if d.get('enabled') is False:
            return {'ready':False,'reason':'profiles_disabled'}
        if d.get('enabled') is not True:
            return {'ready':False,'reason':'unavailable'}
        coverage={(str(Path(x['program'])).casefold(),x['direction']) for x in d['coverage']}
        expected=[app_root()/p for p in BINARIES]
        if not cpu_only_installation():
            expected.append(app_root()/'llama-cuda/llama-server.exe')
        ready=all(p.is_file() and
            all((str(p).casefold(),direction) in coverage for direction in ('Inbound','Outbound')) for p in expected)
        return {'ready':ready,'reason':'ready' if ready else 'rules'}
    except Exception: return {'ready':False,'reason':'unavailable'}

def require_windows_firewall():
    status=firewall_status()
    if not status['ready']:
        code={'profiles_disabled':'FIREWALL_DISABLED','unavailable':'FIREWALL_UNAVAILABLE'}
        raise AppError(code.get(status['reason'],'FIREWALL'))


def restricted_command(args, *, socket_dir=None):
    if MACOS:
        from .macos_network import restricted_command as mac_command
        return mac_command(args, socket_dir)
    return args


def require_boundary(*, socket_dir=None):
    if MACOS:
        from .macos_network import require_boundary as require_mac_boundary
        require_mac_boundary(socket_dir)
    elif getattr(sys,'frozen',False):
        require_windows_firewall()
    deny_external_network()

