param(
    [Parameter(Mandatory = $true)][string]$Cache,
    [string]$InstallDirectory,
    [ValidateSet('auto', 'cpu', 'gpu')][string]$ComputeMode = 'auto',
    [switch]$PrepareOnly,
    [switch]$Isolated,
    [switch]$Launcher
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$root = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$job = [IO.Path]::GetFullPath((Join-Path $root '..'))
if ($InstallDirectory) {
    if ($InstallDirectory -notmatch '^[A-Za-z]:[\\/]') { throw 'Podaj pelna sciezke do folderu instalacji na dysku.' }
    $InstallDirectory = [IO.Path]::GetFullPath($InstallDirectory).TrimEnd('\')
    if ($InstallDirectory.Length -eq 2 -or (Test-Path -LiteralPath $InstallDirectory -PathType Leaf)) {
        throw 'Wybierz folder przeznaczony na program.'
    }
    if ($InstallDirectory.Equals($job, [StringComparison]::OrdinalIgnoreCase) -or
        $InstallDirectory.StartsWith($job + '\', [StringComparison]::OrdinalIgnoreCase)) {
        throw 'Wybierz folder poza katalogiem roboczym instalatora.'
    }
    if (-not $PrepareOnly -and (Test-Path -LiteralPath $InstallDirectory -PathType Container) -and
        (Get-ChildItem -LiteralPath $InstallDirectory -Force | Select-Object -First 1)) {
        $registered = Get-ItemPropertyValue -LiteralPath 'HKLM:\SOFTWARE\Lewulis\MagisterVerbatim MSI' -Name InstallDir -ErrorAction SilentlyContinue
        if (-not $registered -or $InstallDirectory -ine [IO.Path]::GetFullPath($registered).TrimEnd('\')) {
            throw 'Przy pierwszej instalacji wybierz nowy lub pusty folder.'
        }
    }
}
Start-Transcript -LiteralPath (Join-Path $job 'prepare.log') | Out-Null
$lock = Get-Content -LiteralPath (Join-Path $root 'resources/windows-dependencies.lock.json') -Raw | ConvertFrom-Json
$Cache = [IO.Path]::GetFullPath($Cache)
New-Item -ItemType Directory -Path $Cache -Force | Out-Null
$archive = Join-Path $Cache $lock.python.file

function Invoke-Checked($File, $Arguments) {
    & $File @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$([IO.Path]::GetFileName($File)) returned $LASTEXITCODE." }
}

function Get-Sha256($Path) {
    $stream = [IO.File]::OpenRead($Path)
    $sha = [Security.Cryptography.SHA256]::Create()
    try { return [BitConverter]::ToString($sha.ComputeHash($stream)).Replace('-','') }
    finally { $sha.Dispose(); $stream.Dispose() }
}

function Wait-Installation($Activity, $LogFile) {
    # Keep the launcher as the only installation progress window. Read the verbose
    # MSI log incrementally; stage names are stable MSI action identifiers.
    $reader = $null
    $copyReported = $false
    $configurationReported = $false
    try {
        do {
            $finished = $Activity.WaitForExit(750)
            if (-not $reader -and [IO.File]::Exists($LogFile)) {
                try {
                    $stream = [IO.File]::Open($LogFile, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::ReadWrite)
                    $reader = [IO.StreamReader]::new($stream, [Text.Encoding]::Unicode, $true)
                }
                catch [IO.IOException] { }
            }
            if ($reader) {
                $messages = $reader.ReadToEnd()
                if (-not $copyReported -and $messages -match 'Doing action: InstallFiles') {
                    Write-Output 'MAGISTER_VERBATIM_SETUP|install-files'
                    $copyReported = $true
                }
                if (-not $configurationReported -and $messages -match 'Doing action: (AddFirewall|CreateShortcuts|InstallFinalize)') {
                    Write-Output 'MAGISTER_VERBATIM_SETUP|install-configure'
                    $configurationReported = $true
                }
            }
        } while (-not $finished)
        $Activity.WaitForExit()
    }
    finally { if ($reader) { $reader.Dispose() } }
}

function Install-VisualRuntimeIfNeeded {
    $runtime = Get-ItemProperty -LiteralPath 'HKLM:\SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64' -ErrorAction SilentlyContinue
    if ($runtime.Installed -eq 1 -and [version]($runtime.Version.TrimStart('v')) -ge [version]'14.51.36247.0') { return }
    Write-Output 'MAGISTER_VERBATIM_SETUP|microsoft'
    $redist = Join-Path $Cache 'vc_redist.x64.exe'
    Invoke-Checked curl.exe @('-fLsS','--retry','3','--proto','=https','--proto-redir','=https','-o',$redist,'https://aka.ms/vc14/vc_redist.x64.exe')
    $signature = Get-AuthenticodeSignature -LiteralPath $redist
    if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch '^CN=Microsoft Corporation,') {
        throw 'Nie mozna potwierdzic podpisu Microsoft Visual C++ Redistributable.'
    }
    Write-Host 'Otwieram oficjalny instalator Microsoft Visual C++ Runtime. Przeczytaj jego warunki i zakoncz instalacje.'
    $process = Start-Process -FilePath $redist -ArgumentList '/install','/norestart' -Wait -PassThru
    if ($process.ExitCode -eq 3010) { throw 'Microsoft Visual C++ wymaga ponownego uruchomienia systemu przed instalacja Magister Verbatim.' }
    if ($process.ExitCode -ne 0) { throw "Microsoft Visual C++ Runtime: $($process.ExitCode)." }
}

Write-Output 'MAGISTER_VERBATIM_SETUP|python'
if (-not (Test-Path -LiteralPath $archive -PathType Leaf) -or (Get-Sha256 $archive) -ne $lock.python.sha256) {
    $pending = $archive + '.pending'
    Invoke-Checked curl.exe @('-fLsS','--retry','3','--proto','=https','--proto-redir','=https','-o',$pending,$lock.python.url)
    if ((Get-Sha256 $pending) -ne $lock.python.sha256) { throw 'Nieprawidlowa suma archiwum CPython.' }
    Move-Item -LiteralPath $pending -Destination $archive -Force
}
if (-not $PrepareOnly) { Install-VisualRuntimeIfNeeded }
Invoke-Checked tar.exe @('-xf',$archive,'-C',$job)
$python = Join-Path $job 'python/python.exe'
Write-Host 'Przygotowanie plikow Magister Verbatim. Pierwszy przebieg pobiera kilka GB.'
$argsForPython = @('-I','-X','utf8',(Join-Path $root 'tools/prepare_windows.py'),$Cache,'--compute-mode',$ComputeMode.ToLowerInvariant())
if ($Isolated) { $argsForPython += '--isolated' }
Invoke-Checked $python $argsForPython

$msi = Join-Path $job 'dist/Magister-Verbatim-0.7.2/test-msi/Magister-Verbatim-0.7.2-Setup-x64.msi'
if (-not (Test-Path -LiteralPath $msi -PathType Leaf)) { throw 'Brak wygenerowanego MSI.' }
Write-Host "Pakiet przygotowany: $msi"
if ($PrepareOnly) { exit 0 }
$argsForMsi = '/i "' + $msi + '" /norestart /L*v "' + (Join-Path $job 'msi.log') + '"'
if ($InstallDirectory) { $argsForMsi += ' INSTALLDIR="' + $InstallDirectory + '"' }
$windowsInstaller = Join-Path $env:SystemRoot 'System32/msiexec.exe'
if ($Launcher) {
    $argsForMsi += ' /qn MAGISTERVERBATIMRMOPTION=Keep'
    $manifest = Get-Content -LiteralPath (Join-Path (Split-Path -Parent $msi) 'payload-manifest.json') -Raw | ConvertFrom-Json
    $productCode = ([guid]$manifest.product_code).ToString('B').ToUpperInvariant()
    $key = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\' + $productCode
    if (Test-Path -LiteralPath $key) { $argsForMsi += ' REINSTALL=ALL REINSTALLMODE=vamus' }
    Write-Output 'MAGISTER_VERBATIM_SETUP|uac'
    Write-Host 'Uruchamianie MSI. Windows może pokazać monit administratora.'
    $startInfo = New-Object Diagnostics.ProcessStartInfo($windowsInstaller,$argsForMsi)
    $startInfo.UseShellExecute = $true
    $startInfo.Verb = 'runas'
    $startInfo.WindowStyle = [Diagnostics.ProcessWindowStyle]::Hidden
    try { $activity = [Diagnostics.Process]::Start($startInfo) }
    catch {
        $errorCause = $_.Exception
        while ($errorCause -and $errorCause -isnot [ComponentModel.Win32Exception]) { $errorCause = $errorCause.InnerException }
        if ($errorCause -and $errorCause.NativeErrorCode -gt 0) {
            $nativeCode = $errorCause.NativeErrorCode
            Write-Host "Etap uruchamiania MSI: Win32 $nativeCode."
            exit $nativeCode
        }
        throw
    }
}
else {
    $activity = Start-Process -FilePath $windowsInstaller -ArgumentList $argsForMsi -PassThru
}
Write-Output 'MAGISTER_VERBATIM_SETUP|install'
Wait-Installation $activity (Join-Path $job 'msi.log')
$msiCode = $activity.ExitCode
Write-Host "Etap Windows Installer: kod MSI $msiCode. Dziennik: $job\msi.log"
# 1223 is reserved for refusal to start MSI. A running MSI reports 1602.
if ($msiCode -eq 1223) { exit 1 }
exit $msiCode
