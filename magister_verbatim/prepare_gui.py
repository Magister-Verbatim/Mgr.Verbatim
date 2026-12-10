"""The only shipped component permitted to download public packages/models."""
import json,sys,threading
from PySide6 import QtCore as C,QtGui as G,QtWidgets as W
from . import APP_NAME, __version__
from .core import AppError,MESSAGES,cpu_only_installation,home,job_lock,model_registry,model_selection,now,resource,save_settings,settings,use_candidate_models
from .hardware import detect, require_supported_cpu
from .platform_runtime import MACOS, MAC_PROFILES
from .gui import safe_dialog,STAGE_NAMES,init_fonts
from .models import download_models, mark_self_test, model_requirements
from .pipeline import Runner,create_job
from .appearance import apply_appearance, BrandLockup
from .choice import ChoiceBox

class PrepareThread(C.QThread):
    update=C.Signal(float,str);failed=C.Signal(str);ready=C.Signal(str)
    def __init__(self,profile,token,root,selection,parent=None):
        super().__init__(parent);self.profile=profile;self.token=token;self.root=root;self.selection=selection;self.stop=threading.Event();self.runner=None
        self.asr_passed = False;self.server=None
        self.commit_lock=threading.Lock()
    def cancel(self):
        with self.commit_lock:self.stop.set()
        runner=self.runner;server=self.server
        if runner:runner.cancel()
        if server:server.cancel()
    def test_selection(self, selection):
        from .pipeline import stage_input
        if self.stop.is_set():
            raise AppError('CANCELLED')
        config = dict(hardware_profile=self.profile, text_profile='conservative', language='pl',
                      clean_enabled=bool(selection['llm']), speaker_names=['Osoba A', 'Osoba B'],
                      channel='mix', glossary=[], self_test=True, model_selection=selection)
        run = create_job(resource('fixtures/selftest.wav'), home()/'self_tests', config)

        def event(value):
            stage = STAGE_NAMES.get(value.get('stage', ''), 'Autotest')
            self.update.emit(value.get('progress', -1), 'Autotest: '+stage)

        self.update.emit(-1, 'Sprawdzanie lokalnych modeli. Może potrwać kilka minut.')
        self.runner = Runner(event)
        self.runner.run(run)
        if len(stage_input(run, 'asr')['data']['words']) < 10:
            raise AppError('STATE')
        if selection['diarization'] and not stage_input(run, 'diarization')['data']['regular']:
            raise AppError('STATE')
        if selection['llm']:
            if not stage_input(run, 'clean')['data']['units']:
                raise AppError('STATE')
            # A mono run without diarization has unknown speakers, so the
            # fidelity guard preserves it. Exercise the selected LLM explicitly.
            from .engines import LlamaServer
            with job_lock(home()/'activity.lock'):
                server=LlamaServer(self.profile,self.selection);self.server=server
                try:
                    if self.stop.is_set():server.cancel();raise AppError('CANCELLED')
                    with server:
                        _,response=server.complete([{'role':'user','content':'Zwróć w polu text dokładnie: To jest próba lokalnego modelu.'}],'model_self_test',128)
                        reply=json.loads(response.get('content',''))
                        if reply.get('unit_id')!='model_self_test' or not reply.get('text'):raise AppError('STATE')
                finally:self.server=None
        if self.stop.is_set():
            raise AppError('CANCELLED')
        with job_lock(home()/'activity.lock'):
            mark_self_test(self.profile, True, selection)

    def run(self):
        try:
            require_supported_cpu()
            base = dict(self.selection, llm=None)
            with use_candidate_models(self.root) as root:
                with job_lock(home()/'activity.lock'):
                    download_models(self.profile, self.token, self.update.emit, self.stop.is_set, selection=base)
                self.token = ''
                self.test_selection(base)
                self.asr_passed = True
                if self.selection['llm']:
                    with job_lock(home()/'activity.lock'):
                        download_models(self.profile, '', self.update.emit, self.stop.is_set,
                                        selection=self.selection, only={self.selection['llm']})
                    self.test_selection(self.selection)
                with self.commit_lock,job_lock(home()/'activity.lock'):
                    if self.stop.is_set():raise AppError('CANCELLED')
                    save_settings(dict(settings(),model_root=str(root),hardware_profile=self.profile,
                                       model_selection=self.selection,models_prepared_at=now()))
            self.ready.emit(self.profile)
        except Exception as e:
            self.failed.emit('CANCELLED' if self.stop.is_set() else e.code if isinstance(e,AppError) else 'STAGE')
        finally:self.token=''

class PrepareWindow(W.QMainWindow):
    def __init__(self):
        super().__init__();self.setWindowTitle(f'{APP_NAME} {__version__} — przygotowanie modeli');self.resize(910,820);self.thread=None;self.prepared=False
        outer=W.QWidget();layout=W.QVBoxLayout(outer);layout.setContentsMargins(16,12,16,12);self.setCentralWidget(outer)
        scroll=W.QScrollArea();scroll.setWidgetResizable(True);scroll.setFrameShape(W.QFrame.Shape.NoFrame);layout.addWidget(scroll,1)
        widget=W.QWidget();box=W.QVBoxLayout(widget);box.setContentsMargins(12,12,12,12);box.setSpacing(12);scroll.setWidget(widget)
        box.addWidget(BrandLockup())
        title=W.QLabel('Przygotowanie modeli');title.setObjectName('sectionTitle');box.addWidget(title)
        note=W.QLabel('Pobierz modele i sprawdź ich działanie. Po tym kroku możesz transkrybować nagrania bez połączenia z Internetem.');note.setWordWrap(True);box.addWidget(note)
        group=W.QGroupBox('Urządzenie i folder modeli');form=W.QFormLayout(group);box.addWidget(group);self.group=group
        h = detect()
        self.profile = ChoiceBox()
        cpu = h['cpu'] or 'nie wykryto nazwy CPU'
        ram = f"{h['ram_total']/1024**3:.0f} GB RAM" if h['ram_total'] else 'RAM niewykryty'
        if MACOS:
            for key, name in MAC_PROFILES.items():
                self.profile.addItem(name, key)
        else:
            self.profile.addItem(f'Procesor i pamięć RAM (wykryto {cpu}, {ram})', 'C16')
            cards = ', '.join(f"{g['name']}, {g['total_mib']/1024:.0f} GB VRAM" for g in h['gpus'])
            cpu_only = cpu_only_installation()
            gpu_label = ('CUDA pominięta przy instalacji' if cpu_only
                         else f"Karta graficzna (CUDA, {cards or 'nie wykryto karty NVIDIA'})")
            self.profile.addItem(gpu_label, 'G16')
        self.profile.setSizeAdjustPolicy(W.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.profile.setMinimumContentsLength(27)
        if not MACOS:
            self.profile.model().item(1).setEnabled(bool(h['gpus']))
        index = self.profile.findData(settings().get('hardware_profile', h['recommended']))
        self.profile.setCurrentIndex(1 if index == 1 and (MACOS or h['gpus']) else 0)
        form.addRow('Obliczenia', self.profile)
        self.registry = model_registry()
        chosen = model_selection(self.profile.currentData())
        self.asr=ChoiceBox();self.llm=ChoiceBox()
        self.more_models = W.QCheckBox('Pokaż więcej modeli rozpoznawania mowy')
        self.load_asr(chosen['asr'])
        self.llm.addItem('Bez instalacji LLM', None)
        for key, model in self.registry['models'].items():
            if model['role'] == 'llm':
                self.llm.addItem(model['label'], key)
        self.llm.setCurrentIndex(self.llm.findData(chosen['llm']))
        for combo in (self.asr,self.llm):combo.setSizeAdjustPolicy(W.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon);combo.setMinimumContentsLength(32)
        self.asr_req = W.QLabel(); self.asr_req.setWordWrap(True)
        self.llm_req = W.QLabel(); self.llm_req.setWordWrap(True)
        form.addRow('Model rozpoznawania mowy (ASR)', self.asr)
        form.addRow(self.asr_req)
        form.addRow(self.more_models)
        form.addRow('Model językowy do redakcji (LLM)', self.llm)
        form.addRow(self.llm_req)
        self.model_terms=W.QLabel();self.model_terms.setWordWrap(True);self.model_terms.setOpenExternalLinks(True)
        form.addRow(self.model_terms)
        notices=W.QPushButton('Licencje i źródła modeli')
        notices.clicked.connect(lambda:G.QDesktopServices.openUrl(C.QUrl.fromLocalFile(str(resource('resources/licenses/models/README.txt')))))
        form.addRow(notices)
        self.diarization=W.QCheckBox('Pobierz Community-1 do rozpoznawania mówców');self.diarization.setChecked(bool(chosen['diarization']));form.addRow(self.diarization)
        hint = 'Karta NVIDIA wymaga zgodnego sterownika i wolnej pamięci graficznej. Program korzysta też z pamięci RAM.'
        if MACOS:
            hint = f'Apple Silicon · {ram}. Metal przyspiesza lokalną redakcję LLM. Rozpoznawanie mowy i mówców korzysta z procesora.'
        elif cpu_only:
            hint = 'Zainstalowano wersję CPU. Aby włączyć obsługę CUDA, uruchom instalator ponownie i wybierz „GPU (wymaga CUDA)”.'
        elif not h['gpus']:
            hint = 'Nie wykryto zgodnej karty NVIDIA. Wybierz obliczenia na procesorze.'
        summary = W.QLabel(hint); summary.setWordWrap(True); form.addRow(summary)
        self.location=W.QLineEdit(settings()['model_root']);choose=W.QPushButton('Wybierz…');choose.clicked.connect(self.choose_folder);row=W.QHBoxLayout();row.addWidget(self.location);row.addWidget(choose);form.addRow('Modele',row)
        self.size=W.QLabel();self.size.setWordWrap(True);form.addRow(self.size)
        access=W.QGroupBox('Dostęp do modelu rozpoznawania mówców');af=W.QVBoxLayout(access);box.addWidget(access);self.access=access
        label=W.QLabel('1. Zaloguj się do Hugging Face i zaakceptuj warunki Community-1.\n'
                       '2. Utwórz token odczytu z dostępem do modelu i wklej go poniżej.\n'
                       'Pole można zostawić puste, gdy pliki Community-1 są kompletne.');label.setWordWrap(True);af.addWidget(label)
        links=W.QHBoxLayout();terms=W.QPushButton('Warunki modelu');terms.clicked.connect(lambda:G.QDesktopServices.openUrl(C.QUrl('https://huggingface.co/pyannote/speaker-diarization-community-1')));links.addWidget(terms)
        tokens=W.QPushButton('Utwórz token z uprawnieniem odczytu');tokens.clicked.connect(lambda:G.QDesktopServices.openUrl(C.QUrl('https://huggingface.co/settings/tokens')));links.addWidget(tokens);links.addStretch();af.addLayout(links)
        self.token=W.QLineEdit();self.token.setEchoMode(W.QLineEdit.EchoMode.Password);self.token.setPlaceholderText('Token dostępu Hugging Face');af.addWidget(self.token)
        self.more_models.toggled.connect(lambda: self.load_asr(self.asr.currentData()))
        self.profile.currentIndexChanged.connect(self.update_size);self.asr.currentIndexChanged.connect(self.update_size);self.llm.currentIndexChanged.connect(self.update_size);self.diarization.toggled.connect(self.update_size);self.update_size()
        box.addStretch()
        self.progress=W.QProgressBar();self.progress.setRange(0,100);self.progress.setValue(0);layout.addWidget(self.progress)
        self.message=W.QLabel('Modele zostaną pobrane i sprawdzone.');self.message.setWordWrap(True);layout.addWidget(self.message)
        row=W.QHBoxLayout();self.start=W.QPushButton('Przygotuj i sprawdź modele');self.start.setObjectName('primary');self.start.clicked.connect(self.begin);row.addWidget(self.start)
        self.cancel=W.QPushButton('Anuluj');self.cancel.setEnabled(False);self.cancel.clicked.connect(self.cancel_operation);row.addWidget(self.cancel);row.addStretch();layout.addLayout(row)
    def choose_folder(self):
        p=W.QFileDialog.getExistingDirectory(self,'Folder modeli',self.location.text())
        if p:self.location.setText(p)
    def load_asr(self, current):
        basic = ('whisper-tiny', 'whisper-base', 'whisper-small') if MACOS else ('whisper-small', 'asr-C16', 'asr-G16')
        keys = basic if not self.more_models.isChecked() else tuple(
            k for k, model in self.registry['models'].items() if model['role']=='asr')
        if current and current not in keys:
            keys += (current,)
        self.asr.blockSignals(True)
        self.asr.clear()
        for key in keys:
            label = self.registry['models'][key]['label']
            if key in ('whisper-tiny', 'whisper-base'):
                label += ' — do wypróbowania, może gubić negacje i liczby'
            self.asr.addItem(label, key)
        self.asr.setCurrentIndex(max(0, self.asr.findData(current)))
        self.asr.blockSignals(False)
        if hasattr(self, 'token'):
            self.update_size()
    def update_size(self):
        from .models import BIELIK_NOTICE,BIELIK_TERMS,selected_keys
        profile = self.profile.currentData()
        total = sum(f['size'] for k in selected_keys(profile,self.selection()) for f in self.registry['models'][k]['files'])
        self.size.setText(f'Wymagana przestrzeń dyskowa dla wybranych modeli: około {total/10**9:.2f} GB')
        self.asr_req.setText(model_requirements(profile, self.registry['models'][self.asr.currentData()]))
        llm = self.llm.currentData()
        self.llm_req.setText(model_requirements(profile, self.registry['models'][llm]) if llm else 'Samo rozpoznawanie mowy')
        self.model_terms.setText(BIELIK_NOTICE+f' <a href="{BIELIK_TERMS}">Regulamin SpeakLeash</a>')
        self.model_terms.setVisible(bool(llm and llm.startswith('bielik-')))
        self.profile.setToolTip(self.profile.currentText())
        self.access.setVisible(self.diarization.isChecked())
        if not self.diarization.isChecked():self.token.clear()
    def selection(self):
        return {'asr':self.asr.currentData(),'llm':self.llm.currentData(),'diarization':'diarization' if self.diarization.isChecked() else None}
    def begin(self):
        try:
            if str(self.location.text()).startswith('\\\\'):raise AppError('INPUT')
            token=self.token.text();self.token.clear();self.prepared=False;self.thread=PrepareThread(self.profile.currentData(),token,self.location.text(),self.selection(),self)
            self.thread.update.connect(self.update);self.thread.failed.connect(self.failed);self.thread.ready.connect(self.ready);self.thread.finished.connect(self.finished)
            self.group.setEnabled(False);self.access.setEnabled(False);self.start.setEnabled(False);self.cancel.setEnabled(True);self.thread.start()
        except Exception as e:safe_dialog(self,e)
    def update(self,p,text):
        self.progress.setRange(0,0 if p<0 else 100)
        if p>=0:self.progress.setValue(round(p*100))
        self.message.setText(text)
    def failed(self,code):
        self.progress.setRange(0,100)
        message = MESSAGES.get(code, MESSAGES['STAGE'])+' Kod: '+code
        if code == 'ACCESS':
            message += ' Użyj tokenu z uprawnieniem odczytu z konta, na którym zaakceptowano warunki Community-1.'
        if self.thread and self.thread.asr_passed:
            message += ' Dotychczasowe ustawienia są aktywne. Aby użyć sprawdzonego modelu rozpoznawania mowy, wybierz „Bez instalacji LLM” i ponów przygotowanie.'
        self.message.setText(message)
    def ready(self,profile):
        self.prepared=True;self.progress.setRange(0,100);self.progress.setValue(100);self.message.setText('Modele są gotowe')
    def finished(self):
        self.group.setEnabled(True);self.access.setEnabled(True);self.start.setEnabled(True);self.cancel.setEnabled(False)
        if self.prepared:
            W.QMessageBox.information(self,APP_NAME,'Modele są gotowe',W.QMessageBox.StandardButton.Ok)
            self.close()
    def cancel_operation(self):
        if self.thread:self.thread.cancel();self.message.setText('Anulowanie przygotowania. Sprawdzone pliki zostaną zachowane.')
    def closeEvent(self,event):
        if self.thread and self.thread.isRunning():
            self.thread.cancel();self.thread.wait(5000)
            if self.thread.isRunning():event.ignore();return
        event.accept()

def main():
    from .data_location import register_root
    app=W.QApplication(sys.argv);init_fonts();apply_appearance(app)
    try:register_root()
    except Exception as e:safe_dialog(None,e);return 1
    window=PrepareWindow();window.show()
    if '--screenshot' in sys.argv:
        destination=sys.argv[sys.argv.index('--screenshot')+1]
        C.QTimer.singleShot(400,lambda:(window.grab().save(destination),app.quit()))
    return app.exec()
