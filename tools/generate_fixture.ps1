$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$fixtureRoot = Join-Path $PSScriptRoot '..\fixtures'
New-Item -ItemType Directory -Force -Path $fixtureRoot | Out-Null
$target = [System.IO.Path]::GetFullPath((Join-Path $fixtureRoot 'selftest.wav'))
$speech = New-Object System.Speech.Synthesis.SpeechSynthesizer
$format = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
try {
    $speech.SetOutputToWaveFile($target, $format)
    try { $speech.SelectVoice('Microsoft Paulina Desktop') } catch {}
    $speech.Speak('Dzień dobry. Rozmawiamy o pracy zawodowej. Jak długo pracuje pan w tym zawodzie?')
    try { $speech.SelectVoice('Microsoft Adam') } catch { try { $speech.SelectVoice('Microsoft Zira Desktop') } catch {} }
    $speech.Speak('Pracuję od piętnastu lat. To było w maju, nie, właściwie w czerwcu. Chyba był to dobry wybór.')
    try { $speech.SelectVoice('Microsoft Paulina Desktop') } catch {}
    $speech.Speak('Czy chciałby pan coś dodać?')
    try { $speech.SelectVoice('Microsoft Adam') } catch { try { $speech.SelectVoice('Microsoft Zira Desktop') } catch {} }
    $speech.Speak('Tak. Nie wszystko było łatwe, ale jestem zadowolony. To moja odpowiedź.')
} finally { $speech.Dispose() }
Get-Item -LiteralPath $target | Select-Object Name,Length
