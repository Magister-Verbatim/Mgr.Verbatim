param(
    [Parameter(Mandatory=$true)][ValidateSet('Discover','Inspect','Validate','Remove')][string]$Mode,
    [Parameter(Mandatory=$true)][string]$DataRoot,
    [Parameter(Mandatory=$true)][string]$RegistryFile,
    [string]$ProjectsFile='', [string]$SelectionFile='', [string]$Candidate='', [string]$OutputFile='',
    [string]$ErrorFile='', [string]$ResultsRoot='', [string]$InstallRoot='', [string]$ModelInfoFile=''
)
$ErrorActionPreference='Stop'
$utf8=New-Object Text.UTF8Encoding($true)
function Full-Path([string]$Path) {
    if([string]::IsNullOrWhiteSpace($Path) -or $Path -notmatch '^[a-zA-Z]:[\\/]' -or $Path.Substring(2).Contains(':') -or $Path -match '[. ]([\\/]|$)') { throw 'Wymagany jest lokalny, bezwzględny katalog bez nietypowych końcówek nazw.' }
    $full=[IO.Path]::GetFullPath($Path)
    if($full -eq [IO.Path]::GetPathRoot($full)) { return $full }
    return $full.TrimEnd('\')
}
function Is-In([string]$Path,[string]$Parent) {
    return $Path.Equals($Parent,[StringComparison]::OrdinalIgnoreCase) -or $Path.StartsWith($Parent.TrimEnd('\')+'\',[StringComparison]::OrdinalIgnoreCase)
}
function Assert-Root([string]$Path) {
    $p=Full-Path $Path
    $blocked=@([IO.Path]::GetPathRoot($p),$env:USERPROFILE,$env:LOCALAPPDATA,$env:APPDATA,$env:ProgramFiles,${env:ProgramFiles(x86)},$env:ProgramData,$env:WINDIR,$env:TEMP)
    foreach($name in @('Desktop','Documents','Downloads','Pictures','Music','Videos')) { $blocked+=Join-Path $env:USERPROFILE $name }
    foreach($b in $blocked) { if($b -and (Is-In (Full-Path $b) $p)) { throw ('Chroniony katalog nie może być usunięty: '+$p) } }
    foreach($b in @($env:WINDIR,$env:ProgramFiles,${env:ProgramFiles(x86)})){if($b -and (Is-In $p (Full-Path $b))){throw ('Chroniona lokalizacja systemowa: '+$p)}}
    if(([IO.DriveInfo]::new([IO.Path]::GetPathRoot($p))).DriveType -eq [IO.DriveType]::Network){throw 'Wymagany jest lokalny dysk.'}
    return $p
}
function Assert-NoLink([string]$Path,[switch]$Tree) {
    $p=Full-Path $Path
    $ancestor=$p
    while($ancestor) {
        if(Test-Path -LiteralPath $ancestor) {
            $item=Get-Item -LiteralPath $ancestor -Force
            if($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw ('Katalog lub plik zawiera łącze; pozostawiono dane: '+$ancestor) }
        }
        $parent=[IO.Path]::GetDirectoryName($ancestor)
        if($parent -eq $ancestor) { break };$ancestor=$parent
    }
    if($Tree -and (Test-Path -LiteralPath $p -PathType Container)) {
        $pending=New-Object 'Collections.Generic.Stack[string]';$pending.Push($p)
        while($pending.Count) {
            foreach($child in Get-ChildItem -LiteralPath $pending.Pop() -Force) {
                if($child.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw ('Folder zawiera łącze; pozostawiono dane: '+$child.FullName) }
                if($child.PSIsContainer) { $pending.Push($child.FullName) }
            }
        }
    }
}
function Read-Json([string]$Path) { return (Get-Content -LiteralPath $Path -Raw -Encoding UTF8 | ConvertFrom-Json) }
function Get-ScopeHash($Targets,$ObservedDirectories) {
    $hash=[Security.Cryptography.SHA256]::Create()
    try {
        $rows=@(foreach($path in $Targets.files+$Targets.directories+@($ObservedDirectories)) {
            Assert-NoLink $path
            $item=Get-Item -LiteralPath $path -Force
            $length=if($item.PSIsContainer){0}else{$item.Length}
            "$path|$($item.PSIsContainer)|$($item.CreationTimeUtc.Ticks)|$($item.LastWriteTimeUtc.Ticks)|$length"
        })
        return [BitConverter]::ToString($hash.ComputeHash([Text.Encoding]::UTF8.GetBytes(($rows -join "`n")))).Replace('-','')
    } finally {$hash.Dispose()}
}
function Get-ProjectDirectories([string]$Root) {
    $pending=New-Object 'Collections.Generic.Stack[string]'
    $pending.Push($Root)
    while($pending.Count) {
        $directory=$pending.Pop()
        Assert-NoLink $directory
        $directory
        foreach($item in Get-ChildItem -LiteralPath $directory -Force) {
            if($item.Attributes -band [IO.FileAttributes]::ReparsePoint){throw ('Folder zawiera łącze: '+$item.FullName)}
            if($item.PSIsContainer){$pending.Push($item.FullName)}
        }
    }
}
function Project-Path([string]$Path) {
    $p=Assert-Root $Path;Assert-NoLink $p -Tree
    $m=Read-Json (Join-Path $p 'manifest.json');$c=Read-Json (Join-Path $p 'config.snapshot.json')
    if($m.artifact_type -ne 'manifest' -or $m.schema_version -ne '1.0' -or $c.protocol_version -ne '1.2' -or $c.product_id -cne 'MAGISTER_VERBATIM' -or $m.data.configuration.product_id -cne $c.product_id -or $c.application -notmatch '^\d+\.\d+\.\d+' -or $c.run_id -notmatch '^run_[a-f0-9]+$' -or $c.recording_id -notmatch '^rec_[a-f0-9]+$' -or $c.source_sha256 -notmatch '^[a-f0-9]{64}$' -or $m.run_id -ne $c.run_id -or $m.recording_id -ne $c.recording_id) { throw ('To nie jest folder projektu Magister Verbatim: '+$p) }
    return $p
}
function Get-ProjectFiles([string]$Root) {
    $manifest=Read-Json (Join-Path $Root 'manifest.json')
    Join-Path $Root 'manifest.json'
    Join-Path $Root 'config.snapshot.json'
    $runLock=Join-Path $Root 'run.lock'
    if(Test-Path -LiteralPath $runLock -PathType Leaf) { $runLock }

    foreach($stage in $manifest.data.stages.PSObject.Properties) {
        if($stage.Name -cnotmatch '^(import|asr|diarization|merge|clean|export)$'){continue}
        $entry=$stage.Value
        $paths=@{}
        if($entry.artifact -and $entry.sha256){$paths[[string]$entry.artifact]=[string]$entry.sha256}
        foreach($file in $entry.files.PSObject.Properties){$paths[$file.Name]=[string]$file.Value}
        $directory=$entry.directory -replace '/','\'
        $prefix='stages\'+$stage.Name+'\'
        if($directory -match '^[a-zA-Z]:\\'){
            if(-not (Is-In $directory $Root)){continue}
            $directory=$directory.Substring($Root.Length+1)
        }
        if($directory -cnotmatch ('^'+[regex]::Escape($prefix)+'stage_[a-f0-9]+$')){continue}
        $stageRoot=Join-Path $Root $directory
        foreach($name in $paths.Keys){
            if($paths[$name] -cnotmatch '^[a-f0-9]{64}$'){continue}
            $relative=$name.Replace('/','\')
            try {
                $candidate=if([IO.Path]::IsPathRooted($relative)){Full-Path $relative}else{Full-Path (Join-Path $Root $relative)}
            } catch {continue}
            if(-not (Is-In $candidate $stageRoot) -or -not (Test-Path -LiteralPath $candidate -PathType Leaf)){continue}
            Assert-NoLink $candidate
            if((Get-FileHash -LiteralPath $candidate -Algorithm SHA256).Hash -ieq $paths[$name]){
                $candidate
            }
        }
    }
    $reviewRoot=Join-Path $Root 'manual_review'
    if(Test-Path -LiteralPath $reviewRoot -PathType Container){
        foreach($folder in Get-ChildItem -LiteralPath $reviewRoot -Directory -Force){
            if($folder.Name -cnotmatch '^[a-f0-9]{64}$'){continue}
            $recognized=$false
            foreach($name in @('current.json','previous.json')){
                $path=Join-Path $folder.FullName $name
                if(-not (Test-Path -LiteralPath $path -PathType Leaf)){continue}
                try {$revision=Read-Json $path} catch {continue}
                if($revision.kind -ceq 'manual_review_separate_revision' -and $revision.fingerprint -cmatch '^[a-f0-9]{64}$' -and $null -ne $revision.reviews){
                    $recognized=$true
                    $path
                }
            }
            $lock=Join-Path $folder.FullName 'review.lock'
            if($recognized -and (Test-Path -LiteralPath $lock -PathType Leaf)){$lock}
        }
    }
}
function Write-Paths($Paths) {
    if(-not $OutputFile) { throw 'Brak pliku wyniku kontroli.' }
    [IO.File]::WriteAllLines($OutputFile,[string[]]@($Paths),$utf8)
}
function Inspect-Projects([string]$Path) {
    $p=Assert-Root $Path;Assert-NoLink $p
    if(Test-Path -LiteralPath (Join-Path $p 'manifest.json') -PathType Leaf) { return @(Project-Path $p) }
    $found=@()
    foreach($child in Get-ChildItem -LiteralPath $p -Directory -Force) {
        if(Test-Path -LiteralPath (Join-Path $child.FullName 'manifest.json') -PathType Leaf) {
            try { $found+=Project-Path $child.FullName } catch { }
        }
    }
    if(-not $found.Count) { throw 'Wybierz folder projektu z manifest.json albo folder wyników zawierający takie projekty.' }
    return $found
}
try {
    $data=Full-Path $DataRoot
    if($Mode -eq 'Inspect') { Write-Paths @(Inspect-Projects $Candidate);exit 0 }
    if($Mode -eq 'Discover') {
        if($ModelInfoFile) {
            $external=''
            try { $s=Read-Json (Join-Path $data 'settings.json');if($s.model_root){$r=Full-Path $s.model_root;if(-not (Is-In $r $data)){$external=$r}} } catch { }
            [IO.File]::WriteAllText($ModelInfoFile,$external,$utf8)
        }
        $found=@()
        if(-not $ResultsRoot) { $ResultsRoot=Join-Path $env:USERPROFILE 'Documents\Magister Verbatim wyniki' }
        if(Test-Path -LiteralPath $ResultsRoot -PathType Container) { try { $found+=Inspect-Projects $ResultsRoot } catch { } }
        $queues=Join-Path $data 'queues'
        if(Test-Path -LiteralPath $queues -PathType Container) {
            Assert-NoLink $queues
            foreach($file in Get-ChildItem -LiteralPath $queues -Filter '*.json' -File) {
                try {
                    Assert-NoLink $file.FullName
                    $queue=Read-Json $file.FullName
                    if($queue.queue) { $queue=$queue.queue }
                    if($queue.artifact_type -eq 'queue') { foreach($job in $queue.data.jobs) { if($job.run) { try { $found+=Project-Path $job.run } catch { } } } }
                } catch { }
            }
        }
        $recent=Join-Path $data 'projects.json'
        if(Test-Path -LiteralPath $recent -PathType Leaf) {
            try {
                Assert-NoLink $recent
                foreach($path in @(Read-Json $recent)) {
                    if($path -is [string]) { try { $found+=Project-Path $path } catch { } }
                }
            } catch { }
        }
        Write-Paths @($found | Sort-Object -Unique);exit 0
    }
    $data=Assert-Root $data;Assert-NoLink $data
    if(Test-Path -LiteralPath $data -PathType Container) {
        $standard=Full-Path (Join-Path $env:LOCALAPPDATA 'MagisterVerbatim')
        if($data -ne $standard -or @(Get-ChildItem -LiteralPath $data -Force).Count -gt 0) {
            $owned=$false
            $marker=Join-Path $data '.magister-verbatim-data.json'
            if(Test-Path -LiteralPath $marker -PathType Leaf){
                Assert-NoLink $marker
                $owner=Read-Json $marker
                $owned=$owner.application -ceq 'MAGISTER_VERBATIM' -and $owner.schema_version -eq '1.0' -and $owner.user_sid -eq [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
            }
            if(-not $owned){throw 'Katalog nie ma potwierdzonej własności Magister Verbatim.'}
        }
    }
    $selection=if($SelectionFile){Read-Json $SelectionFile}
    $projects=@(foreach($p in $selection.projects){Project-Path $p})
    if($ProjectsFile) { foreach($line in [IO.File]::ReadAllLines($ProjectsFile,[Text.Encoding]::UTF8)) { if($line.Trim()) { $projects+=Project-Path $line.Trim() } } }
    $projects=@($projects | Sort-Object -Unique)
    $protected=@(foreach($p in $selection.protected_projects){Project-Path $p})
    $originals=@(foreach($p in $projects+$protected) {
        $original=(Read-Json (Join-Path $p 'config.snapshot.json')).source_path
        if($original){Full-Path $original}
    })
    $projectFiles=@();$projectDirs=@()
    foreach($p in $projects) {
        if((Is-In $data $p) -or @($protected | Where-Object { (Is-In $_ $p) -or (Is-In $p $_) }).Count) {
            throw ('Zakres usuwania obejmuje chroniony projekt, nagranie lub katalog danych: '+$p)
        }
        foreach($directory in Get-ProjectDirectories $p) {
            if($directory -ne $p -and (Test-Path -LiteralPath (Join-Path $directory 'manifest.json') -PathType Leaf) -and
               (Test-Path -LiteralPath (Join-Path $directory 'config.snapshot.json') -PathType Leaf)) {
                throw ('Folder projektu zawiera odrębny projekt: '+$directory)
            }
            $projectDirs+=$directory
        }
        $projectFiles+=@(Get-ProjectFiles $p)
    }
    if($InstallRoot) {
        $installation=Full-Path $InstallRoot
        foreach($process in Get-Process -Name 'MagisterVerbatim','MagisterVerbatim-Prepare','MagisterVerbatim-Worker','llama-server','ffmpeg','ffprobe' -ErrorAction SilentlyContinue) {
            if($process.Path -and (Is-In (Full-Path $process.Path) $installation)) { throw 'Zamknij Magister Verbatim i kreator modeli przed usunięciem danych.' }
        }
    }
    $modelFiles=@();$modelDirs=@();$modelRoot=''
    $settingsPath=Join-Path $data 'settings.json'
    if(Test-Path -LiteralPath $settingsPath -PathType Leaf) {
        Assert-NoLink $settingsPath
        $settings=Read-Json $settingsPath
        if($settings.model_root) { $modelRoot=Assert-Root $settings.model_root }
    }
    if(-not $modelRoot){$modelRoot=Join-Path $data 'models'}
    if(Test-Path -LiteralPath $modelRoot -PathType Container) {
        Assert-NoLink $modelRoot
        $statePath=Join-Path $modelRoot 'state.json'
        if((Test-Path -LiteralPath $statePath -PathType Leaf) -or $modelRoot -ne (Join-Path $data 'models')) {
            Assert-NoLink $statePath
            $state=Read-Json $statePath
            if($null -eq $state.files -or $null -eq $state.profiles) { throw 'Nie można potwierdzić własności katalogu modeli. Dane pozostawiono.' }
        }
        $registry=Read-Json $RegistryFile
        foreach($model in $registry.models.PSObject.Properties) {
            foreach($spec in $model.Value.files) {
                $modelPath=Full-Path (Join-Path $modelRoot ($model.Name+'\'+$spec.path.Replace('/','\')))
                if(-not (Is-In $modelPath $modelRoot) -or $modelPath -eq $modelRoot) { throw 'Nieprawidłowa ścieżka modelu.' }
                foreach($p in @($modelPath,($modelPath+'.part'))) {
                    if(Test-Path -LiteralPath $p -PathType Leaf) { Assert-NoLink $p;$modelFiles+=$p }
                }
                $parent=[IO.Path]::GetDirectoryName($modelPath)
                while($parent -and (Is-In $parent $modelRoot)) { $modelDirs+=$parent;if($parent -eq $modelRoot){break};$parent=[IO.Path]::GetDirectoryName($parent) }
            }
        }
        foreach($name in @('state.json','download-status.json')) { $p=Join-Path $modelRoot $name;if(Test-Path -LiteralPath $p -PathType Leaf){Assert-NoLink $p;$modelFiles+=$p} }
    }
    # Wersja 0.7.2 nie tworzy plików Analityka. Usuwamy je, jeśli pozostały w katalogu danych.
    $appNames=@('settings.json','projects.json','hidden-projects.json','analytics.preferences.json',
                'activity.lock','projects-list.lock','.magister-verbatim-data.json',
                'analytics\Analityka.sqlite','analytics\Analityka.sqlite-wal','analytics\Analityka.sqlite-shm',
                'analytics\Analityka.sqlite-journal')
    $appFiles=@(foreach($name in $appNames) {
        $path=Join-Path $data $name
        if(Test-Path -LiteralPath $path -PathType Leaf){Assert-NoLink $path;$path}
    })
    $appDirs=@($modelDirs)
    foreach($relative in @('queues','named-projects','cache\matplotlib')) {
        $folder=Join-Path $data $relative
        if(-not (Test-Path -LiteralPath $folder -PathType Container)){continue}
        Assert-NoLink $folder
        $pattern=switch($relative) {
            'queues' {'^queue_[a-f0-9]+(\.previous\.json|\.json|\.lock)$'}
            'named-projects' {'^(?:project_[a-f0-9]{32}(\.json|\.lock|\.transcription\.lock)|catalog\.lock)$'}
            default {'^fontlist-v[0-9]+\.json$'}
        }
        $appFiles+=@(Get-ChildItem -LiteralPath $folder -File -Force | Where-Object Name -Match $pattern | ForEach-Object {
            Assert-NoLink $_.FullName
            $_.FullName
        })
        if($relative -eq 'named-projects') {
            foreach($project in Get-ChildItem -LiteralPath $folder -Directory -Force | Where-Object Name -CMatch '^project_[a-f0-9]{32}$') {
                Assert-NoLink $project.FullName
                foreach($named in Get-ChildItem -LiteralPath $project.FullName -Directory -Force) {
                    Assert-NoLink $named.FullName
                    $manifest=Join-Path $named.FullName 'project.json'
                    if(-not (Test-Path -LiteralPath $manifest -PathType Leaf)){continue}
                    Assert-NoLink $manifest
                    try{$item=Read-Json $manifest}catch{continue}
                    if($item.schema_version -ne 1 -or $item.id -cne $project.Name){continue}
                    $appFiles+=$manifest
                    $appDirs+=$named.FullName
                }
                $appDirs+=$project.FullName
            }
        }
        $appDirs+=$folder
    }
    $files=@($projectFiles+$appFiles+$modelFiles | Sort-Object -Unique | Where-Object {
        $target=$_
        $target -notin $originals -and -not @($protected | Where-Object {Is-In $target $_}).Count
    })
    $directories=@()
    $appDirs+=@('analytics','cache' | ForEach-Object {Join-Path $data $_})+@($data)+$projectDirs
    foreach($path in @($appDirs | Sort-Object -Unique | Sort-Object -Property @{Expression={$_.Length};Descending=$true},@{Expression={$_}})) {
        if(-not (Test-Path -LiteralPath $path -PathType Container)){continue}
        if(@($protected | Where-Object {Is-In $path $_}).Count){continue}
        Assert-NoLink $path
        $children=@(Get-ChildItem -LiteralPath $path -Force)
        if(($path -notin $projectDirs -or $path -in $projects -or $children.Count -gt 0) -and
           -not @($children | Where-Object FullName -NotIn ($files+$directories)).Count){
            $directories+=$path
        }
    }
    $targets=@{files=$files;directories=@($directories | Sort-Object -Unique | Sort-Object -Property @{Expression={$_.Length};Descending=$true},@{Expression={$_}})}
    $observed=@($projectDirs | Sort-Object -Unique)
    $scopeHash=Get-ScopeHash $targets $observed
    if(($Mode -eq 'Remove' -or $selection.scope_sha256) -and $scopeHash -cne $selection.scope_sha256) {
        throw 'Zakres danych zmienił się po potwierdzeniu. Dane pozostawiono.'
    }
    if($Mode -eq 'Validate') {
        if($OutputFile){
            [IO.File]::WriteAllText($OutputFile,(@{targets=$targets;scope_sha256=$scopeHash;model_root=$modelRoot} | ConvertTo-Json -Depth 5),$utf8)
        }
        exit 0
    }
    # Refuse removal during a native review or pipeline operation. Hold all
    # locks through deletion; locking failures leave the entire scope intact.
    $held=New-Object 'Collections.Generic.List[IO.FileStream]'
    try {
        $lockPaths=@((Join-Path $data 'activity.lock'))+@($files | Where-Object {$_ -match '\\(run|review|queue_[a-f0-9]+|project_[a-f0-9]{32}(\.transcription)?|analytics\.preferences|projects-list)\.lock$'})
        foreach($lockPath in @($lockPaths | Sort-Object -Unique)) {
            if(-not (Test-Path -LiteralPath $lockPath -PathType Leaf)){continue}
            Assert-NoLink $lockPath
            $stream=New-Object IO.FileStream($lockPath,[IO.FileMode]::Open,[IO.FileAccess]::ReadWrite,([IO.FileShare]::ReadWrite -bor [IO.FileShare]::Delete))
            $held.Add($stream);$stream.Lock(0,1)
        }
        if((Get-ScopeHash $targets $observed) -cne $scopeHash){throw 'Zakres danych zmienił się po uzyskaniu blokady. Dane pozostawiono.'}
        $marker=Join-Path $data '.magister-verbatim-data.json'
        foreach($p in @($files | Where-Object {$_ -ne $marker})+@($files | Where-Object {$_ -eq $marker})) {
            Assert-NoLink $p
            if(-not (Test-Path -LiteralPath $p -PathType Leaf)){throw ('Zmienił się plik przeznaczony do usunięcia: '+$p)}
            Remove-Item -LiteralPath $p -Force
        }
        foreach($p in $targets.directories) {
            Assert-NoLink $p
            [IO.Directory]::Delete($p,$false)
        }
    } finally {
        foreach($stream in $held){$stream.Dispose()}
    }
    exit 0
} catch {
    if($ErrorFile) { [IO.File]::WriteAllText($ErrorFile,$_.Exception.Message,$utf8) }
    Write-Error 'Nie udało się zweryfikować lub usunąć wszystkich wybranych danych. Sprawdź komunikat w kreatorze.' -ErrorAction Continue
    exit 1
}
