param(
 [Parameter(Mandatory=$true)][ValidateSet('DefaultPlan','Configure','AddFirewall','RemoveFirewall','DeleteData')][string]$Action,
 [Parameter(Mandatory=$true)][string]$SupportDir,
 [string]$AppDir='', [string]$DataRoot='', [string]$ResultsRoot='',
 [string]$PlanFile='', [string]$ExpectedHash='', [string]$InitiatorSid='',
 [string]$TestPlanFile='', [string]$InspectUiFile='', [switch]$QATest
)
$ErrorActionPreference='Stop'
$utf8=New-Object Text.UTF8Encoding($true)
$helper=Join-Path $SupportDir 'cleanup.ps1'
$registry=Join-Path $SupportDir 'cleanup-models.lock.json'
$ps=Join-Path $PSHOME 'powershell.exe'
$stateDir=if($PlanFile){Split-Path -Parent $PlanFile}else{$SupportDir}
$releaseDirectory='versions\0.7.2-20261209.1'
function Get-Sha256([string]$Path) {
 $stream=[IO.File]::OpenRead($Path);$hasher=[Security.Cryptography.SHA256]::Create()
 try{return [BitConverter]::ToString($hasher.ComputeHash($stream)).Replace('-','')}
 finally{$stream.Dispose();$hasher.Dispose()}
}
function Get-DataCandidates {
 $currentSid=[Security.Principal.WindowsIdentity]::GetCurrent().User.Value
 if(-not $script:InitiatorSid){$script:InitiatorSid=$currentSid}
 if($InitiatorSid -notmatch '^S-1-5-21-[0-9-]+$' -or $currentSid -ne $InitiatorSid){throw 'Nie można potwierdzić użytkownika inicjującego konserwację. Dane pozostawiono.'}
 $profile=(Get-ItemProperty -LiteralPath ('Registry::HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Windows NT\CurrentVersion\ProfileList\'+$InitiatorSid)).ProfileImagePath
 $hive='Registry::HKEY_USERS\'+$InitiatorSid
 $shell=Get-ItemProperty -LiteralPath ($hive+'\Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders')
 $local=([string]$shell.'Local AppData').Replace('%USERPROFILE%',$profile)
 if(-not $local -or $local.Contains('%')){throw 'Nie można ustalić katalogu danych właściwego użytkownika.'}
 $roots=New-Object 'Collections.Generic.List[string]'
 if($DataRoot){$roots.Add($DataRoot)}
 $value=[Environment]::GetEnvironmentVariable('MAGISTER_VERBATIM_HOME','Process')
 $present=Test-Path Env:MAGISTER_VERBATIM_HOME
 if($present){
  if([string]::IsNullOrWhiteSpace($value) -or $value -notmatch '^[a-zA-Z]:[\\/]'){throw 'Nieprawidłowy MAGISTER_VERBATIM_HOME. Dane pozostawiono; popraw zmienną przed konserwacją.'}
  $roots.Add($value)
 }
 $saved=Get-ItemProperty -LiteralPath ($hive+'\Software\Lewulis\MagisterVerbatim\DataLocation') -ErrorAction SilentlyContinue
 if($saved -and $saved.UserSid -eq $InitiatorSid -and $saved.DataRoot){$roots.Add([string]$saved.DataRoot)}
 if(-not $roots.Count){$roots.Add((Join-Path $local 'MagisterVerbatim'))}
 return @($roots | Select-Object -Unique)
}
function Resolve-DataRoot {
 if($QATest -and $DataRoot){return}
 $script:dataCandidates=@(Get-DataCandidates)
 $script:DataRoot=$dataCandidates[0]
 if($Action -eq 'DefaultPlan' -and $dataCandidates.Count -gt 1){$script:DataRoot=$dataCandidates[0]}
}
function Invoke-Check([string]$Mode,[string]$Candidate='', [string[]]$Projects=@(), [string[]]$Protected=@(), [string]$ScopeHash='') {
 $selected=Join-Path $stateDir 'selected-projects.txt'
 $output=Join-Path $stateDir 'found-projects.txt';$errorFile=Join-Path $stateDir 'cleanup-error.txt'
 $arg=@('-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass','-File',$helper,'-Mode',$Mode,'-DataRoot',$DataRoot,'-RegistryFile',$registry,'-OutputFile',$output,'-ErrorFile',$errorFile,'-ModelInfoFile',(Join-Path $stateDir 'model-info.txt'))
 if($Mode -in @('Validate','Remove')){
  $selection=@{projects=@($Projects);protected_projects=@($Protected);scope_sha256=$ScopeHash}
  [IO.File]::WriteAllText($selected,($selection | ConvertTo-Json -Depth 5),$utf8)
  $arg+=@('-SelectionFile',$selected)
 }
 if($Candidate){$arg+=@('-Candidate',$Candidate)}
 if($ResultsRoot){$arg+=@('-ResultsRoot',$ResultsRoot)}
 if($AppDir -and $Mode -in @('Validate','Remove')){$arg+=@('-InstallRoot',(Join-Path $AppDir $releaseDirectory))}
 foreach($path in @($output,$errorFile)){if(Test-Path -LiteralPath $path){Remove-Item -LiteralPath $path}}
 & $ps @arg | Out-Null
 if($LASTEXITCODE -ne 0){if(Test-Path -LiteralPath $errorFile){throw [IO.File]::ReadAllText($errorFile)};throw 'Nie udało się zweryfikować danych.'}
 if($Mode -eq 'Validate'){return ([IO.File]::ReadAllText($output,[Text.Encoding]::UTF8) | ConvertFrom-Json)}
 if(Test-Path -LiteralPath $output){return @([IO.File]::ReadAllLines($output,[Text.Encoding]::UTF8))}
 return @()
}
function Write-Plan([bool]$Delete,[string[]]$Projects=@(),[string[]]$Protected=@(),$Scope=$null) {
 $settings=Join-Path $DataRoot 'settings.json'
 $settingsHash=if(Test-Path -LiteralPath $settings -PathType Leaf){Get-Sha256 $settings}else{''}
 $object=@{delete_data=$Delete;data_root=$DataRoot;projects=@();protected_projects=@();
           targets=@{files=@();directories=@()};scope_sha256='';initiator_sid=$InitiatorSid;settings_sha256=$settingsHash}
 if($Delete){
  if(-not $Scope.scope_sha256){throw 'Brak potwierdzonego zakresu usuwania. Dane pozostawiono.'}
  $object.projects=@($Projects);$object.protected_projects=@($Protected)
  $object.targets=$Scope.targets;$object.scope_sha256=$Scope.scope_sha256
 }
 [IO.File]::WriteAllText($PlanFile,($object | ConvertTo-Json -Depth 5),$utf8)
 [IO.File]::WriteAllText((Join-Path $stateDir 'plan.sha256'),(Get-Sha256 $PlanFile),[Text.Encoding]::ASCII)
 [IO.File]::WriteAllText((Join-Path $stateDir 'data-root.txt'),$DataRoot,[Text.Encoding]::Unicode)
}
function Read-Plan {
 if(-not $ExpectedHash -or (Get-Sha256 $PlanFile) -ne $ExpectedHash){throw 'Plan usuwania zmienił się po potwierdzeniu. Dane pozostawiono.'}
 $plan=Get-Content -LiteralPath $PlanFile -Raw -Encoding UTF8 | ConvertFrom-Json
 if(-not $QATest -and $plan.initiator_sid -ne [Security.Principal.WindowsIdentity]::GetCurrent().User.Value){throw 'Inny kontekst użytkownika niż w zatwierdzonym planie. Dane pozostawiono.'}
 if([IO.Path]::GetFullPath($plan.data_root).TrimEnd('\') -ne [IO.Path]::GetFullPath($DataRoot).TrimEnd('\')){throw 'Plan dotyczy innego katalogu danych.'}
 if($plan.delete_data){
  if($plan.scope_sha256 -cnotmatch '^[0-9A-F]{64}$'){throw 'Brak potwierdzonego zakresu usuwania. Dane pozostawiono.'}
  $settings=Join-Path $DataRoot 'settings.json'
  $settingsHash=if(Test-Path -LiteralPath $settings -PathType Leaf){Get-Sha256 $settings}else{''}
  if($settingsHash -ne $plan.settings_sha256){throw 'Ustawienia lokalizacji modeli zmieniły się po potwierdzeniu. Dane pozostawiono.'}
 }
 return $plan
}
function Configure-Removal {
 if($QATest -and $TestPlanFile) {
  $test=Get-Content -LiteralPath $TestPlanFile -Raw -Encoding UTF8 | ConvertFrom-Json
  if($test.delete_data){
   $scope=Invoke-Check 'Validate' '' @($test.projects) @($test.protected_projects | Where-Object {$_})
   Write-Plan $true @($test.projects) @($test.protected_projects | Where-Object {$_}) $scope
  }else{Write-Plan $false}
  return
 }
 Add-Type -AssemblyName System.Windows.Forms
 Add-Type -AssemblyName System.Drawing
 [Windows.Forms.Application]::EnableVisualStyles()
 # When requested, let the user review the current data root.
 $pick=New-Object Windows.Forms.Form;$pick.Text='Magister Verbatim — folder danych';$pick.ClientSize=New-Object Drawing.Size(760,220);$pick.StartPosition='CenterScreen'
 $pick.Font=New-Object Drawing.Font('Segoe UI',10)
 $explain=New-Object Windows.Forms.Label;$explain.SetBounds(18,16,724,56)
 $explain.Text=if($dataCandidates.Count -gt 1){'Program wykrył kilka folderów danych. Wybierz folder, który chcesz uwzględnić przy odinstalowaniu.'}else{'Sprawdź folder danych Magister Verbatim.'};$pick.Controls.Add($explain)
 $roots=New-Object Windows.Forms.ComboBox;$roots.SetBounds(18,80,600,28);foreach($root in $dataCandidates){$null=$roots.Items.Add($root)};$roots.Text=$DataRoot;$pick.Controls.Add($roots)
 $browseRoot=New-Object Windows.Forms.Button;$browseRoot.SetBounds(628,78,114,28);$browseRoot.Text='Wybierz…';$pick.Controls.Add($browseRoot)
 $browseRoot.Add_Click({$browser=New-Object Windows.Forms.FolderBrowserDialog;if($browser.ShowDialog() -eq 'OK'){$roots.Text=$browser.SelectedPath};$browser.Dispose()})
 $next=New-Object Windows.Forms.Button;$next.SetBounds(500,164,114,30);$next.Text='Dalej';$pick.Controls.Add($next)
 $next.Add_Click({if($roots.Text -match '^[a-zA-Z]:[\\/]' -and -not [string]::IsNullOrWhiteSpace($roots.Text)){$pick.DialogResult='OK';$pick.Close()}else{[Windows.Forms.MessageBox]::Show('Wymagany jest lokalny katalog bezwzględny.') | Out-Null}})
 $back=New-Object Windows.Forms.Button;$back.SetBounds(628,164,114,30);$back.Text='Anuluj';$back.DialogResult='Cancel';$pick.Controls.Add($back)
 $pick.AcceptButton=$next;$pick.CancelButton=$back
 if($QATest -and $InspectUiFile){
  $pick.Text='Magister Verbatim — TEST widoczności (bez usuwania)'
  $pickTimer=New-Object Windows.Forms.Timer;$pickTimer.Interval=900
  $pickTimer.Add_Tick({
   $pickTimer.Stop();$process=[Diagnostics.Process]::GetCurrentProcess();$process.Refresh()
   $nativeVisible=$process.MainWindowHandle -ne [IntPtr]::Zero
   @{native_visible=$nativeVisible;data_root=$roots.Text} | ConvertTo-Json | Set-Content -LiteralPath ($InspectUiFile+'.location.json') -Encoding UTF8
   $pick.DialogResult=if($nativeVisible){'OK'}else{'Cancel'};$pick.Close()
  })
  $pick.Add_Shown({$pickTimer.Start()})
 }
 if($pick.ShowDialog() -ne 'OK'){$pick.Dispose();exit 2};$script:DataRoot=[IO.Path]::GetFullPath($roots.Text).TrimEnd('\');$pick.Dispose()
 $form=New-Object Windows.Forms.Form;$form.Text='Magister Verbatim — odinstalowanie';$form.ClientSize=New-Object Drawing.Size(780,510);$form.StartPosition='CenterScreen';$form.MinimumSize=$form.Size;$form.MaximizeBox=$false
 $form.Font=New-Object Drawing.Font('Segoe UI',10)
 $title=New-Object Windows.Forms.Label;$title.SetBounds(18,14,740,36);$title.Text='Domyślnie usuwany jest tylko program. Modele, projekty i transkrypcje pozostają.';$form.Controls.Add($title)
 $check=New-Object Windows.Forms.CheckBox;$check.SetBounds(18,52,740,38);$check.Text='Usuń także dane aplikacji, modele oraz całe foldery projektów z poniższej listy';$check.Checked=$false;$form.Controls.Add($check)
 $info=New-Object Windows.Forms.Label;$info.SetBounds(36,94,720,62);$info.Text='Folder danych — '+$DataRoot+"`r`n"+'Po zaznaczeniu opcji zobaczysz zakres dodatkowego usuwania.';$form.Controls.Add($info)
 $list=New-Object Windows.Forms.ListBox;$list.SetBounds(18,164,740,240);$list.HorizontalScrollbar=$true;$list.Enabled=$false;$form.Controls.Add($list)
 foreach($p in @(Invoke-Check 'Discover')){if($p -and -not $list.Items.Contains($p)){$null=$list.Items.Add($p)}}
 $modelInfo=Join-Path $stateDir 'model-info.txt'
 if(Test-Path -LiteralPath $modelInfo){$model=[IO.File]::ReadAllText($modelInfo);if($model){$info.Text+="`r`nModele poza danymi: "+$model+' (tylko pliki Magister Verbatim).'}}
 $add=New-Object Windows.Forms.Button;$add.SetBounds(18,412,190,28);$add.Text='Dodaj folder…';$add.Enabled=$false;$form.Controls.Add($add)
 $keep=New-Object Windows.Forms.Button;$keep.SetBounds(220,412,190,28);$keep.Text='Zachowaj wybrany folder';$keep.Enabled=$false;$form.Controls.Add($keep)
 $protected=New-Object 'Collections.Generic.List[string]'
 $check.Add_CheckedChanged({$list.Enabled=$check.Checked;$add.Enabled=$check.Checked;$keep.Enabled=$check.Checked})
 $keep.Add_Click({if($list.SelectedIndex -ge 0){$protected.Add([string]$list.SelectedItem);$list.Items.RemoveAt($list.SelectedIndex)}})
 $add.Add_Click({
  $browser=New-Object Windows.Forms.FolderBrowserDialog;$browser.Description='Wybierz projekt Magister Verbatim albo folder wyników';$browser.ShowNewFolderButton=$false
  if($browser.ShowDialog() -eq 'OK') {
   try{
    foreach($p in @(Invoke-Check 'Inspect' $browser.SelectedPath)){
     if($p -and -not $list.Items.Contains($p)){
      $kept=@($protected | Where-Object {$_ -eq $p})
      foreach($item in $kept){$null=$protected.Remove($item)}
      $null=$list.Items.Add($p)
     }
    }
   }catch{[Windows.Forms.MessageBox]::Show($_.Exception.Message,'Kontrola folderu') | Out-Null}
  }
  $browser.Dispose()
 })
 $ok=New-Object Windows.Forms.Button;$ok.SetBounds(516,464,118,30);$ok.Text='Odinstaluj';$form.Controls.Add($ok);$form.AcceptButton=$ok
 $cancel=New-Object Windows.Forms.Button;$cancel.SetBounds(644,464,114,30);$cancel.Text='Anuluj';$cancel.DialogResult='Cancel';$form.Controls.Add($cancel);$form.CancelButton=$cancel
 $ok.Add_Click({
  try {
   $projects=@($list.Items | ForEach-Object {[string]$_})
   if($check.Checked){
    $scope=Invoke-Check 'Validate' '' $projects $protected.ToArray()
    $preview=New-Object Windows.Forms.Form
    $preview.Text='Potwierdzenie usunięcia danych'
    $preview.StartPosition='CenterParent'
    $preview.ClientSize=New-Object Drawing.Size(760,420)
    $items=New-Object Windows.Forms.TextBox
    $items.SetBounds(16,16,728,344)
    $items.Multiline=$true;$items.ReadOnly=$true;$items.ScrollBars='Both';$items.WordWrap=$false
    $items.Lines=[string[]](@('Pliki przeznaczone do usunięcia:')+@($scope.targets.files)+
     @('','Katalogi do usunięcia po opróżnieniu:')+@($scope.targets.directories)+
     @('','Szkice z treścią rozmów usuń osobno w panelu HTML lub w danych witryn przeglądarki.'))
    $preview.Controls.Add($items)
    $approve=New-Object Windows.Forms.Button;$approve.Text='Usuń dane';$approve.DialogResult='OK';$approve.SetBounds(494,376,120,30)
    $back=New-Object Windows.Forms.Button;$back.Text='Anuluj';$back.DialogResult='Cancel';$back.SetBounds(624,376,120,30)
    $preview.Controls.Add($approve);$preview.Controls.Add($back);$preview.CancelButton=$back;$preview.ActiveControl=$back
    try{if($preview.ShowDialog($form) -ne 'OK'){return}}finally{$preview.Dispose()}
    Write-Plan $true $projects $protected.ToArray() $scope
   }else{
    Write-Plan $false
   }
   $form.DialogResult='OK';$form.Close()
  }catch{[Windows.Forms.MessageBox]::Show($_.Exception.Message,'Dane pozostawiono') | Out-Null}
 })
 if($QATest -and $InspectUiFile){
  $form.Text='Magister Verbatim — TEST widoczności (bez usuwania)'
  $timer=New-Object Windows.Forms.Timer;$timer.Interval=600
  $timer.Add_Tick({$timer.Stop();$bitmap=New-Object Drawing.Bitmap($form.Width,$form.Height);$form.DrawToBitmap($bitmap,(New-Object Drawing.Rectangle(0,0,$form.Width,$form.Height)));$bitmap.Save($InspectUiFile);$bitmap.Dispose();$process=[Diagnostics.Process]::GetCurrentProcess();$process.Refresh();@{native_visible=($process.MainWindowHandle -ne [IntPtr]::Zero);buttons_visible=($form.ClientRectangle.Contains($ok.Bounds) -and $form.ClientRectangle.Contains($cancel.Bounds));delete_checked=$check.Checked;list_enabled=$list.Enabled;project_count=$list.Items.Count} | ConvertTo-Json | Set-Content -LiteralPath ($InspectUiFile+'.json') -Encoding UTF8;$form.DialogResult='Cancel';$form.Close()})
  $form.Add_Shown({$timer.Start()})
 }
 try{if($form.ShowDialog() -ne 'OK'){exit 2}}finally{$form.Dispose()}
}
try {
 if($Action -in @('DefaultPlan','Configure')){Resolve-DataRoot}
 if($AppDir){$AppDir=[IO.Path]::GetFullPath($AppDir).TrimEnd('\')}
 if($QATest -and $AppDir){
  $context=@{action=$Action;identity=[Security.Principal.WindowsIdentity]::GetCurrent().Name;sid=[Security.Principal.WindowsIdentity]::GetCurrent().User.Value;bits64=[Environment]::Is64BitProcess}
  $context | ConvertTo-Json -Compress | Add-Content -LiteralPath (Join-Path (Split-Path -Parent $AppDir) 'qa-maintenance-context.jsonl') -Encoding UTF8
 }
 switch($Action) {
  'DefaultPlan' {if($QATest -and $TestPlanFile){Configure-Removal}else{Write-Plan $false}}
  'Configure' {Configure-Removal}
  {$_ -in @('AddFirewall','RemoveFirewall')} {if(-not $QATest){throw 'Use the firewall action embedded in the MSI.'}}
  'DeleteData' {$plan=Read-Plan;if($plan.delete_data){$null=Invoke-Check 'Remove' '' @($plan.projects) @($plan.protected_projects) $plan.scope_sha256}}
 }
 exit 0
} catch {
 [Console]::Error.WriteLine($_.Exception.Message)
 if($Action -eq 'Configure'){Add-Type -AssemblyName System.Windows.Forms;[Windows.Forms.MessageBox]::Show($_.Exception.Message,'Magister Verbatim — operacja nieukończona') | Out-Null}
 exit 1
}
