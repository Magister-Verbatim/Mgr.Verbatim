// Native Windows Installer script action. No custom executable bootstrap.
function q(s) {return '"'+String(s).replace(/(\\*)"/g,'$1$1\\"').replace(/(\\+)$/,'$1$1')+'"';}
function prepare() {
 var fso=new ActiveXObject('Scripting.FileSystemObject');
 var dir=Session.Property('MSIWORKDIR');
 if(!dir) {
  dir=fso.BuildPath(Session.Property('TempFolder'),'MagisterVerbatim-msi-'+fso.GetTempName());fso.CreateFolder(dir);
  Session.Property('MSIWORKDIR')=dir;
  var files=[['MaintenanceScript','maintenance_msi.ps1',true],['CleanupScript','cleanup.ps1',true],['ModelsRegistry','cleanup-models.lock.json',false]];
  for(var i=0;i<files.length;i++) {
   var v=Session.Database.OpenView("SELECT `Data` FROM `Binary` WHERE `Name`='"+files[i][0]+"'");v.Execute();var r=v.Fetch();
   var text=r.ReadStream(1,1000000,files[i][2]?3:2);v.Close();
   var out=fso.CreateTextFile(fso.BuildPath(dir,files[i][1]),true,files[i][2]);out.Write(text);out.Close();
  }
  var out=fso.CreateTextFile(fso.BuildPath(dir,'plan.json'),true,true);
  // ConvertFrom-Json autodetection reads UTF-16 BOM; helper read uses UTF8, so
  // the initial plan is created by the PowerShell helper in UTF8 below.
  out.Write('{}');out.Close();
 }
 Session.Property('POWERSHELL_EXE')=Session.Property('System64Folder')+'WindowsPowerShell\\v1.0\\powershell.exe';
 return dir;
}
function run(action,dir) {
 var shell=new ActiveXObject('WScript.Shell');
 var args=q(Session.Property('POWERSHELL_EXE'))+' -NoProfile -NonInteractive -ExecutionPolicy Bypass -File '+q(dir+'\\maintenance_msi.ps1')+
  ' -Action '+action+' -SupportDir '+q(dir)+' -AppDir '+q(Session.Property('INSTALLDIR'))+
  ' -DataRoot '+q(Session.Property('USERDATAROOT'))+' -ResultsRoot '+q(Session.Property('RESULTSROOT'))+' -InitiatorSid '+q(Session.Property('UserSID'))+
  ' -PlanFile '+q(dir+'\\plan.json');
 if(Session.Property('CLEANUPHASH'))args+=' -ExpectedHash '+q(Session.Property('CLEANUPHASH'));
 if(Session.Property('IS_QA')=='1') {
  args+=' -QATest';if(Session.Property('QATESTPLAN'))args+=' -TestPlanFile '+q(Session.Property('QATESTPLAN'));
  if(Session.Property('QA_UI_REPORT'))args+=' -InspectUiFile '+q(Session.Property('QA_UI_REPORT'));
 }
 // Keep the console hidden without hiding the first WinForms plan dialog.
 // A hidden startup window (Run style 0) can make ShowDialog wait invisibly.
 if(action=='Configure') {
  args=args.replace(' -NoProfile',' -WindowStyle Hidden -NoProfile');
  return shell.Run(args,1,true);
 }
 return shell.Run(args,0,true);
}
function hashPlan(dir) {
 var fso=new ActiveXObject('Scripting.FileSystemObject');var stream=fso.OpenTextFile(dir+'\\plan.sha256',1,false,0);var hash=stream.ReadAll();stream.Close();Session.Property('CLEANUPHASH')=hash.replace(/\s/g,'');
 var root=fso.OpenTextFile(dir+'\\data-root.txt',1,false,-1);Session.Property('USERDATAROOT')=root.ReadAll();root.Close();
}
function InitializeWork() {
 var dir=prepare();if(!Session.Property('CLEANUPHASH')) {
  var rc=run('DefaultPlan',dir);if(rc!=0)throw new Error('Nie udało się przygotować planu konserwacji.');hashPlan(dir);
 }
}
function ConfigureRemoval() {
 var dir=prepare();Session.Property('REMOVE_READY')='';
 var rc=run('Configure',dir);if(rc==0){hashPlan(dir);Session.Property('REMOVE_READY')='1';}
}
function ClearWork() {
 // Delete only known files, then the empty private directory. Unknown files
 // or nested folders are left to Windows temporary-directory maintenance.
 var fso=new ActiveXObject('Scripting.FileSystemObject');var dir=Session.Property('MSIWORKDIR');
 var parent=fso.GetAbsolutePathName(Session.Property('TempFolder')).replace(/\\+$/,'').toLowerCase();
 if(!dir || fso.GetAbsolutePathName(dir).toLowerCase().indexOf(parent+'\\')!=0 || fso.GetFileName(dir).indexOf('MagisterVerbatim-msi-')!=0)return;
 var names=['maintenance_msi.ps1','cleanup.ps1','firewall.ps1','cleanup-models.lock.json','plan.json','plan.sha256','data-root.txt','selected-projects.txt','found-projects.txt','cleanup-error.txt','model-info.txt'];
 for(var i=0;i<names.length;i++){var p=fso.BuildPath(dir,names[i]);if(fso.FileExists(p))fso.DeleteFile(p,true);}
 var folder=fso.GetFolder(dir);if(folder.Files.Count==0 && folder.SubFolders.Count==0)fso.DeleteFolder(dir,false);
}
