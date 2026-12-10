param([Parameter(Mandatory=$true)][string]$InstallRoot,[switch]$Remove,[switch]$Restore,[switch]$CpuOnly)
$ErrorActionPreference='Stop'
$group='MagisterVerbatim local processing'
$root=[IO.Path]::GetFullPath($InstallRoot)
$files=@('MagisterVerbatim.exe','MagisterVerbatim-Worker.exe','llama-cpu\llama-server.exe','ffmpeg\ffmpeg.exe','ffmpeg\ffprobe.exe')
if(-not $CpuOnly) { $files += 'llama-cuda\llama-server.exe' }
if(-not $Remove -and -not $Restore) {
    foreach($file in $files) {
        if(-not (Test-Path -LiteralPath (Join-Path $root $file) -PathType Leaf)) { throw 'Missing application binary' }
    }
    $profiles=@(Get-NetFirewallProfile -PolicyStore ActiveStore)
    if($profiles.Count -ne 3 -or @($profiles | Where-Object { $_.Enabled -ne 'True' }).Count -gt 0) {
        throw 'Windows Firewall profile disabled; enable it in Windows settings.'
    }
}
$existing=@(Get-NetFirewallRule -Group $group -ErrorAction SilentlyContinue)
foreach($file in $files) {
    $program=Join-Path $root $file
    $rules=$existing | Where-Object {
        $filter=$_ | Get-NetFirewallApplicationFilter
        $filter.Program -eq $program
    }
    foreach($direction in @('Inbound','Outbound')) {
        $previous=$rules | Where-Object { $_.Direction -eq $direction }
        if(-not $Remove) {
            # Keep the existing protection until its replacement is available.
            New-NetFirewallRule -DisplayName ("Magister Verbatim $file $direction") -Group $group -Direction $direction -Action Block -Enabled True -Profile Any -Program $program | Out-Null
        }
        if($previous) { $previous | Remove-NetFirewallRule }
    }
}
