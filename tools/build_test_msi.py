"""Build the native Windows Installer package (Python 3.12).

No EXE bootstrap, certificate installation, exclusions or policy changes.
The application payload is copied unchanged. External cabinets keep MSI <2 GB.
"""
from __future__ import annotations
import concurrent.futures,hashlib,json,pathlib,shutil,struct,sys,uuid
import os
import subprocess
import msilib,msilib.schema,msilib.sequence
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'tools'))
from magister_verbatim import APP_NAME,PACKAGE_NAME,__version__,BUILD
from package_files import LEGAL_DOCS
WORK=ROOT.parent/'work/magister-verbatim-build'
DIST=ROOT.parent/'dist'/(PACKAGE_NAME+'-'+__version__)
QA='--qa' in sys.argv
ISOLATED='--isolated' in sys.argv
CPU_ONLY='--cpu-only' in sys.argv
OUT=(WORK/'native-msi-qa/package') if QA else (DIST/'test-msi')
NS=uuid.UUID('28c723e6-c2ad-4cab-8771-658c0bafd06e')
if ISOLATED:
    NS=uuid.uuid5(NS,'isolated-full-test/'+str(ROOT.parent))
PRODUCT='{'+str(uuid.uuid5(NS,('qa/' if QA else 'full/')+'product/'+__version__+('/cpu' if CPU_ONLY else ''))).upper()+'}'
INSTALLER_REVISION=1
NAME=PACKAGE_NAME+'-'+__version__+'-Setup-x64'
RELEASE='versions/'+__version__+'-'+BUILD

def uid(name):return '{'+str(uuid.uuid5(NS,('qa/' if QA else 'full/')+name)).upper()+'}'
def add(db,table,rows):
    if rows:msilib.add_data(db,table,rows)
def cabinet(args):
    target,files,signature=args
    stamp=target.with_suffix('.cab.inputs.sha256')
    if target.exists() and stamp.exists() and stamp.read_text()==signature:
        return str(target),target.stat().st_size
    msilib.FCICreate(str(target),[(str(p),name) for p,name in files])
    stamp.write_text(signature,encoding='ascii')
    return str(target),target.stat().st_size
def rtf(text):
    out=[]
    for c in text:
        n=ord(c)
        if c in '\\{}':out.append('\\'+c)
        elif c=='\n':out.append('\\par\n')
        elif n>127:out.append('\\u'+str(n if n<32768 else n-65536)+'?')
        elif c!='\r':out.append(c)
    return '{\\rtf1\\ansi\\deff0{\\fonttbl{\\f0 Tahoma;}}\\f0\\fs18 '+''.join(out)+'}'

def build_firewall_action(stage):
    compiler=pathlib.Path(os.environ['SystemRoot'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    executable=stage/'FirewallAction.exe'
    subprocess.run([
        str(compiler), '/nologo', '/target:exe', '/platform:x64', '/codepage:65001',
        f'/out:{executable}',
        f'/resource:{ROOT / "installer/firewall.ps1"},MagisterVerbatim.FirewallScript',
        str(ROOT/'installer/FirewallAction.cs'),
    ], check=True)
    return executable

def build():
    assert ('versions\\'+__version__+'-'+BUILD) in (ROOT/'installer/maintenance_msi.ps1').read_text(encoding='utf-8-sig'),'Installer firewall path differs from this release'
    OUT.mkdir(parents=True,exist_ok=True)
    stage=(WORK/'native-msi-qa/build') if QA else (WORK/'native-msi-build')
    stage.mkdir(parents=True,exist_ok=True)
    files=[]
    for name in ('maintenance_msi.ps1','cleanup.ps1'):
        # Stage the required UTF-8 BOM without rewriting tracked source files.
        target=stage/name
        target.write_bytes((ROOT/'installer'/name).read_text(encoding='utf-8-sig').encode('utf-8-sig'))
        files.append((target,pathlib.PurePosixPath(name)))
    files.append((ROOT/'resources/models.lock.json',pathlib.PurePosixPath('cleanup-models.lock.json')))
    for name in ('README.txt', *LEGAL_DOCS):
        source = ROOT / name
        if not QA and name in ('THIRD_PARTY.md', 'docs/DEPENDENCIES.md'):
            prefix = '../' if name.startswith('docs/') else ''
            text = source.read_text(encoding='utf-8')
            target = stage / source.name
            target.write_text(text.replace(f']({prefix}resources/', f']({prefix}{RELEASE}/_internal/resources/'),
                              encoding='utf-8')
            source = target
        files.append((source, pathlib.PurePosixPath(name)))
    if QA:
        p=stage/'synthetic.txt';p.write_text('Native MSI synthetic payload only.',encoding='utf8')
        files.append((p,pathlib.PurePosixPath(RELEASE)/'synthetic.txt'))
    else:
        app=DIST/'application'
        assert (app/'MagisterVerbatim.exe').is_file()
        assert (app/'cpu-only').is_file() == CPU_ONLY, 'Application and MSI must use the same compute variant'
        files.extend((p,pathlib.PurePosixPath(RELEASE)/p.relative_to(app).as_posix()) for p in sorted(app.rglob('*')) if p.is_file())
    msi=OUT/((PACKAGE_NAME+'-'+__version__+'-QA')+'.msi' if QA else NAME+'.msi')
    db=msilib.init_database(str(msi),msilib.schema,APP_NAME+' MSI QA' if QA or ISOLATED else APP_NAME,PRODUCT,__version__,'Piotr Lewulis')
    si=db.GetSummaryInformation(20);si.SetProperty(msilib.PID_TEMPLATE,'x64;1045');si.SetProperty(msilib.PID_CODEPAGE,1250);si.SetProperty(msilib.PID_WORDCOUNT,10 if QA else 2);si.SetProperty(msilib.PID_PAGECOUNT,500);si.Persist();si=None
    properties=[('ProductLanguage','1045'),('INSTALLLEVEL','1'),('DefaultUIFont','UiFont'),('ARPCOMMENTS','Pakiet do kontrolowanych testów funkcjonalnych.' if QA else 'Lokalna transkrypcja, kontrola i eksport wywiadów.'),
      ('UpgradeCode',uid('upgrade')),('MSIUSEREALADMINDETECTION','1'),('MsiLogging','voicewarmupx'),
      ('ErrorDialog','ErrorDlg'),('MAGISTERVERBATIMRMOPTION','Keep'),
      ('RESULTSROOT',str(WORK/'native-msi-qa/results') if QA else '[PersonalFolder]Magister Verbatim wyniki'),
      ('SecureCustomProperties','INSTALLDIR;MSIWORKDIR;CLEANUPHASH;USERDATAROOT;RESULTSROOT;QATESTPLAN;PREVIOUSVERSIONS;NEWERVERSIONDETECTED')]
    # ProductLanguage exists after init_database; update it instead of duplicate.
    view=db.OpenView("UPDATE `Property` SET `Value`='1045' WHERE `Property`='ProductLanguage'");view.Execute(None);view.Close()
    properties=[x for x in properties if x[0]!='ProductLanguage']
    if QA:properties += [('USERDATAROOT',str(WORK/'native-msi-qa/data')),('INSTALLDIR',str(WORK/'native-msi-qa/installed')+'\\'),('IS_QA','1')]
    else:properties += [('ALLUSERS','1')]
    if ISOLATED:
        properties += [('INSTALLDIR',str(ROOT.parent/'test-app')+'\\'),('USERDATAROOT',str(ROOT.parent/'test-data'))]
    add(db,'Property',properties)
    # The CPU and CUDA variants have different product codes and replace each
    # other transactionally, including between packages of the same version.
    add(db,'Upgrade',[(uid('upgrade'),None,__version__,None,1 if QA else 513,'ALL','PREVIOUSVERSIONS'),
                      (uid('upgrade'),__version__,None,None,258 if QA else 2,None,'NEWERVERSIONDETECTED')])
    add(db,'TextStyle',[('UiFont','Tahoma',9,None,0),('TitleFont','Tahoma',12,None,1)])
    dirs=[('TARGETDIR',None,'SourceDir')]
    if QA:dirs.append(('INSTALLDIR','TARGETDIR','QAMSI'))
    else:dirs += [('ProgramFiles64Folder','TARGETDIR','.'),('INSTALLDIR','ProgramFiles64Folder','MagisterVerbatim')]
    dir_ids={pathlib.PurePosixPath('.'):'INSTALLDIR'}
    for _,rel in files:
        for parent in reversed(rel.parents):
            if parent not in dir_ids:
                identifier='D'+hashlib.sha256(str(parent).encode()).hexdigest()[:28]
                dirs.append((identifier,dir_ids[parent.parent],parent.name));dir_ids[parent]=identifier
    if not QA and not ISOLATED:dirs += [('ProgramMenuFolder','TARGETDIR','.'),('StartGroup','ProgramMenuFolder',APP_NAME),('DesktopFolder','TARGETDIR','.')]
    add(db,'Directory',dirs)
    add(db,'Feature',[('Main',None,APP_NAME,'Aplikacja, silniki i dokumentacja',1,1,'INSTALLDIR',0)])
    components=[];feature_components=[];file_rows=[];hashes=[];registry_rows=[];groups=[];group=[];size=0;index={};manifest=[]
    for seq,(physical,rel) in enumerate(files,1):
        name='F'+str(seq);component='C'+str(seq);index[str(rel)]=(name,component)
        if size+physical.stat().st_size>1200*1024*1024 and group:groups.append(group);group=[];size=0
        group.append((physical,name));size+=physical.stat().st_size
        components.append((component,uid('component/'+str(rel)),dir_ids[rel.parent],256,None,name));feature_components.append(('Main',component))
        file_rows.append((name,component,rel.name,physical.stat().st_size,None,None,512,seq))
        md5=hashlib.md5();sha=hashlib.sha256()
        with physical.open('rb') as f:
            while chunk:=f.read(4*1024*1024):md5.update(chunk);sha.update(chunk)
        hashes.append((name,0,*struct.unpack('<4i',md5.digest())))
        manifest.append({'path':str(rel),'size':physical.stat().st_size,'sha256':sha.hexdigest()})
    if group:groups.append(group)
    for table,rows in [('Component',components),('FeatureComponents',feature_components),('File',file_rows),('MsiFileHash',hashes)]:add(db,table,rows)
    main_component=index['maintenance_msi.ps1'][1]
    if not QA and not ISOLATED:
        icon='MagisterVerbatim.ico'
        add(db,'Icon',[(icon,msilib.Binary(str(ROOT/'resources/branding/v1/icons/magister_verbatim.ico')))])
        add(db,'Property',[('ARPPRODUCTICON',icon)])
        gui,gc=index[RELEASE+'/MagisterVerbatim.exe'];prepare,_=index[RELEASE+'/MagisterVerbatim-Prepare.exe'];bootstrap,_=index[RELEASE+'/gui_bootstrap.pyc']
        rows=[('StartMain','StartGroup',APP_NAME,gc,'[#'+gui+']','"[#'+bootstrap+']" gui',APP_NAME,None,icon,0,1,'INSTALLDIR',None,None,None,None),
              ('DesktopMain','DesktopFolder',APP_NAME,gc,'[#'+gui+']','"[#'+bootstrap+']" gui',APP_NAME,None,icon,0,1,'INSTALLDIR',None,None,None,None),
              ('StartPrepare','StartGroup','Przygotowanie modeli',gc,'[#'+prepare+']','"[#'+bootstrap+']" prepare','Przygotowanie modeli',None,icon,0,1,'INSTALLDIR',None,None,None,None),
              ('StartRemove','StartGroup','Odinstaluj '+APP_NAME,main_component,'[System64Folder]msiexec.exe','/i '+PRODUCT,'Odinstaluj lub napraw '+APP_NAME,None,None,None,1,'INSTALLDIR',None,None,None,None)]
        for i,name in enumerate(('README.txt','Licencja.txt')):
            rows.append(('StartDoc'+str(i),'StartGroup','README i instrukcja' if i==0 else 'Licencja i cytowanie',main_component,'[#'+index[name][0]+']',None,None,None,None,None,1,'INSTALLDIR',None,None,None,None))
        add(db,'Shortcut',[row[:12] for row in rows])
        registry_rows=[('InstallLocation',2,r'Software\Lewulis\MagisterVerbatim MSI','InstallDir','[INSTALLDIR]',main_component)]
        add(db,'Registry',registry_rows)
    # Package-local script resources for pre-install/maintenance UI only.
    binary=[]
    sources=[('MaintenanceScript',ROOT/'installer/maintenance_msi.ps1'),('CleanupScript',ROOT/'installer/cleanup.ps1'),('ModelsRegistry',ROOT/'resources/models.lock.json')]
    for name,path in sources:
        target=stage/(name+'.data')
        if name=='ModelsRegistry':target.write_bytes(json.dumps(json.loads(path.read_text(encoding='utf-8-sig')),ensure_ascii=True).encode('ascii'))
        else:target.write_bytes(path.read_text(encoding='utf-8-sig').encode('utf-16le'))
        binary.append((name,msilib.Binary(str(target))))
    if not QA:
        binary.append(('FirewallAction',msilib.Binary(str(build_firewall_action(stage)))))
    add(db,'Binary',binary)
    js=(ROOT/'installer/msi_bootstrap.js').read_text(encoding='utf8')
    actions=[('PrepareWork',4133,None,js+'\nInitializeWork();'),('ConfigureRemoval',4133,None,js+'\nConfigureRemoval();'),('ClearWork',4133,None,js+'\nClearWork();'),
             ('SetPowerShell',51,'POWERSHELL_EXE','[System64Folder]WindowsPowerShell\\v1.0\\powershell.exe')]
    if not QA:actions += [('SetResultsRoot',51,'RESULTSROOT','[PersonalFolder]Magister Verbatim wyniki')]
    common=' -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "[INSTALLDIR]maintenance_msi.ps1" -SupportDir "[INSTALLDIR]." -AppDir "[INSTALLDIR]." -DataRoot "[USERDATAROOT]" -ResultsRoot "[RESULTSROOT]" -PlanFile "[MSIWORKDIR]\\plan.json" -ExpectedHash "[CLEANUPHASH]"'+(' -QATest' if QA else '')
    actions.append(('DeleteData',50+1024,'POWERSHELL_EXE',common+' -Action DeleteData'))
    if QA:
        actions += [('AddFirewall',50+1024,'POWERSHELL_EXE',common+' -Action AddFirewall'),
                    ('UndoFirewall',50+1024+256,'POWERSHELL_EXE',common+' -Action RemoveFirewall'),
                    ('RemoveFirewall',50+1024,'POWERSHELL_EXE',common+' -Action RemoveFirewall')]
    else:
        # Type 2 executes the MSI Binary stream. Only the rule target is formatted.
        install_root = '"[INSTALLDIR]' + RELEASE.replace('/', '\\') + '"'
        if CPU_ONLY:
            install_root += ' cpu'
        deferred = 2 + 1024 + 2048
        actions += [('AddFirewall',deferred,'FirewallAction','add '+install_root),
                    ('UndoFirewall',deferred+256,'FirewallAction','remove '+install_root),
                    ('RestoreFirewall',deferred+256,'FirewallAction','restore '+install_root),
                    ('RemoveFirewall',deferred,'FirewallAction','remove '+install_root)]
    add(db,'CustomAction',actions)
    execute=[x for x in msilib.sequence.InstallExecuteSequence if x[0] not in ('FindRelatedProducts','RemoveExistingProducts','LaunchConditions')]
    # Transactional major upgrade before the new payload is installed.
    # https://learn.microsoft.com/windows/win32/msi/removeexistingproducts-action
    execute += [('FindRelatedProducts',None,25),('LaunchConditions',None,100),('RemoveExistingProducts','PREVIOUSVERSIONS AND NOT Installed',1501),
                ('PrepareWork','NOT MSIWORKDIR',1010),('SetPowerShell',None,1020),('DeleteData','REMOVE="ALL" AND NOT UPGRADINGPRODUCTCODE',1901),('RemoveFirewall','REMOVE="ALL"',1902),
                ('UndoFirewall','NOT REMOVE' if QA else 'NOT REMOVE AND NOT Installed',4301),
                ('AddFirewall','NOT REMOVE',4302),('ClearWork',None,6800)]
    if not QA:
        execute.append(('RestoreFirewall','REMOVE="ALL"',1900))
    ui=[('FindRelatedProducts',None,25),('LaunchConditions',None,100),('CostInitialize',None,800),('FileCost',None,900),('CostFinalize',None,1000),('PrepareWork',None,1100),('MainDlg',None,1200),('ProgressDlg',None,1250),('ExecuteAction',None,1300),('ExitDlg','NOT BOOTSTRAPPED',-1)]
    if not QA:
        for name,n in [('SetResultsRoot',1002)]:execute.append((name,None,n));ui.append((name,None,n))
    add(db,'InstallExecuteSequence',execute);add(db,'InstallUISequence',ui)
    add(db,'AdminExecuteSequence',msilib.sequence.AdminExecuteSequence)
    add(db,'LaunchCondition',[('VersionNT64 AND VersionNT >= 603','Instalator jest przeznaczony dla Windows 10/11 x64.'),('NOT NEWERVERSIONDETECTED OR Installed','Jest już zainstalowana ta sama lub nowsza wersja '+APP_NAME+'.')])
    # Main native MSI dialog; the optional deletion dialog is a system WinForms UI.
    dlg=msilib.Dialog(db,'MainDlg',50,50,420,290,3,APP_NAME+' '+__version__+' — instalacja i odinstalowanie','Install','Install','Cancel')
    dlg.text('Title',18,15,384,27,3,'{\\TitleFont}'+APP_NAME+' '+__version__)
    dlg.text('Intro',18,52,384,58,3,('Pakiet do testów funkcjonalnych. ' if QA else '')+'Wybierz instalację / naprawę albo odinstalowanie. Instalacja zastępuje starszą zarejestrowaną wersję, zachowując materiały. Przy usuwaniu dane i transkrypcje są domyślnie zachowywane.')
    install=dlg.pushbutton('Install',18,130,184,32,3,'Zainstaluj / napraw','Remove')
    install.event('[REMOVE]','{}','1',1);install.event('[REINSTALL]','ALL','Installed',2);install.event('[REINSTALLMODE]','vomus','Installed',3);install.event('NewDialog','LicenceDlg','1',4)
    remove=dlg.pushbutton('Remove',218,130,184,32,3,'Odinstaluj','Cancel');remove.condition('Disable','NOT Installed')
    remove.event('DoAction','ConfigureRemoval','Installed',1)
    remove.event('[REMOVE]','ALL','Installed AND REMOVE_READY="1"',2)
    remove.event('EndDialog','Return','Installed AND REMOVE_READY="1"',3)
    dlg.text('Data',18,184,384,48,3,'Opcja odinstalowania pozwala osobno wybrać usunięcie modeli, danych roboczych i wskazanych folderów projektów. Sam program instaluje się w [INSTALLDIR].')
    cancel=dlg.pushbutton('Cancel',318,252,84,24,3,'Anuluj','Install');cancel.event('EndDialog','Exit')
    lic=msilib.Dialog(db,'LicenceDlg',50,50,420,360,3,APP_NAME+' — licencja','Text','Next','Cancel')
    license_and_notices='\n\n'.join((ROOT/name).read_text(encoding='utf-8-sig') for name in
                                  ('Licencja.txt','installer/DEPENDENCIES.txt'))
    lic.control('Text','ScrollableText',16,14,388,258,3,None,rtf(license_and_notices),'Accept',None)
    lic.checkbox('Accept',16,282,388,22,3,'ACCEPTLICENSE','Akceptuję warunki licencji','Next');add(db,'CheckBox',[('ACCEPTLICENSE','1')])
    nxt=lic.pushbutton('Next',308,322,96,24,3,'Instaluj','Back');nxt.condition('Disable','NOT ACCEPTLICENSE');nxt.condition('Enable','ACCEPTLICENSE="1"');nxt.event('EndDialog','Return')
    lic.pushbutton('Back',16,322,90,24,3,'Wstecz','Cancel').event('NewDialog','MainDlg')
    lic.pushbutton('Cancel',208,322,90,24,3,'Anuluj','Text').event('EndDialog','Exit')
    progress=msilib.Dialog(db,'ProgressDlg',50,50,420,170,1,APP_NAME+' — trwa instalacja','Cancel','Cancel','Cancel')
    progress.text('Title',18,18,384,26,3,'{\\TitleFont}Trwa wykonywanie operacji')
    progress.text('Info',18,52,384,32,3,'Kopiowanie plików może potrwać kilka minut. Pozostaw to okno otwarte.')
    progress.control('Bar','ProgressBar',18,94,384,18,65537,None,None,None,None)
    add(db,'EventMapping',[('ProgressDlg','Bar','SetProgress','Progress')])
    progress.pushbutton('Cancel',306,134,96,24,3,'Anuluj','Cancel').event('EndDialog','Exit')
    end=msilib.Dialog(db,'ExitDlg',50,50,420,190,3,APP_NAME+' — zakończono','Finish','Finish','Finish')
    end.text('Title',18,18,384,28,3,'{\\TitleFont}Operacja zakończona')
    end.text('Info',18,62,384,58,3,'Po instalacji otwórz „Przygotowanie modeli” z menu Start. Po odinstalowaniu pozostają dane wyłączone z usuwania. Szczegóły: README.txt.')
    end.pushbutton('Finish',306,146,96,24,3,'Zakończ','Finish').event('EndDialog','Return')
    error=msilib.Dialog(db,'ErrorDlg',50,50,420,200,65539,APP_NAME+' — komunikat instalatora','ErrorText',None,None)
    error.text('ErrorText',18,18,384,116,3,'[ErrorText]')
    for key,caption in [('Abort','Przerwij'),('Cancel','Anuluj'),('Ignore','Ignoruj'),('No','Nie'),('Ok','OK'),('Retry','Ponów'),('Yes','Tak')]:
        error.pushbutton('Error'+key,150,160,110,24,3,caption,None).event('EndDialog','Error'+key)
    for name,rm in [('FilesInUse',False),('MsiRMFilesInUse',True)]:
        dlg=msilib.Dialog(db,name,50,50,450,310,19,APP_NAME+' — pliki w użyciu','Choice' if rm else 'Retry','Continue' if rm else 'Retry','Cancel')
        dlg.text('Info',18,16,414,54,3,'Zapisz pracę i zamknij wymienione programy. Pliki wymagają aktualizacji. Anulowanie pozostawia dotychczasową instalację.')
        dlg.control('List','ListBox',18,76,414,118,7,'FileInUseProcess',None,None,None)
        if rm:
            dlg.control('Choice','RadioButtonGroup',18,202,414,50,3,'MAGISTERVERBATIMRMOPTION',None,'Continue',None)
            add(db,'RadioButton',[('MAGISTERVERBATIMRMOPTION',1,'Keep',0,0,410,20,'Nie zamykaj programów — może być wymagany restart',None),
                                  ('MAGISTERVERBATIMRMOPTION',2,'Close',0,24,410,20,'Zamknij programy i uruchom ponownie po instalacji',None)])
            button=dlg.pushbutton('Continue',204,270,108,24,3,'Kontynuuj','Cancel')
            button.event('RMShutdownAndRestart','0','MAGISTERVERBATIMRMOPTION="Close"',1);button.event('EndDialog','Return','1',2)
            dlg.pushbutton('Cancel',324,270,108,24,3,'Anuluj','Choice').event('EndDialog','Exit')
        else:
            dlg.pushbutton('Retry',84,270,108,24,3,'Sprawdź ponownie','Ignore').event('EndDialog','Retry')
            dlg.pushbutton('Ignore',204,270,108,24,3,'Kontynuuj','Cancel').event('EndDialog','Ignore')
            dlg.pushbutton('Cancel',324,270,108,24,3,'Anuluj','Retry').event('EndDialog','Exit')
    jobs=[];last=0
    for disk,g in enumerate(groups,1):
        path=OUT/f'MagisterVerbatim-data-{disk}.cab'
        entries=[(name,manifest[int(name[1:])-1]['sha256']) for _,name in g]
        signature=hashlib.sha256(json.dumps(entries,separators=(',',':')).encode()).hexdigest()
        last+=len(g);jobs.append((path,g,signature))
        add(db,'Media',[(disk,last,None,path.name,None,None)])
    from validate_msi_ui import validate
    validate(msi, db)
    db.Commit();db=None
    print('Building',len(files),'files in',len(jobs),'cabinets',flush=True)
    print(f'MAGISTER_VERBATIM_SETUP|cabinets|0|{len(jobs)}',flush=True)
    if QA:
        for count,job in enumerate(jobs,1):
            print('CAB',cabinet(job),flush=True)
            print(f'MAGISTER_VERBATIM_SETUP|cabinets|{count}|{len(jobs)}',flush=True)
    else:
        # A private pythonw host is also used for reproducible rebuilds. It
        # cannot bootstrap ProcessPool workers via --multiprocessing-fork.
        # FCI owns a separate cabinet context per call; no MSI DB is shared.
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            pending=[pool.submit(cabinet,job) for job in jobs]
            for count,future in enumerate(concurrent.futures.as_completed(pending),1):
                print('CAB',future.result(),flush=True)
                print(f'MAGISTER_VERBATIM_SETUP|cabinets|{count}|{len(jobs)}',flush=True)
    info={'version':__version__,'installer_revision':INSTALLER_REVISION,'engine_build':BUILD,'product_code':PRODUCT,'upgrade_code':uid('upgrade'),'qa':QA,'files':manifest,'cabinets':[]}
    for path,_,_ in jobs:
        with path.open('rb') as f:h=hashlib.file_digest(f,'sha256').hexdigest()
        info['cabinets'].append({'file':path.name,'size':path.stat().st_size,'sha256':h})
    (OUT/'payload-manifest.json').write_text(json.dumps(info,indent=2,ensure_ascii=False),encoding='utf8')
    for name in ('README.txt','Licencja.txt'):shutil.copy2(ROOT/name,OUT/name)
    print(msi,flush=True)
    return msi

if __name__=='__main__':build()
