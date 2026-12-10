from __future__ import annotations
import contextlib,os,sys
from pathlib import Path
from PySide6 import QtCore as C,QtGui as G,QtWidgets as W
from . import APP_DESCRIPTION,APP_NAME,BUILD,__version__
from .core import AppError,MESSAGES,app_root,artifact,error_code,home,read_json,uid
from .pipeline import Runner,create_job
from .platform_runtime import MACOS, subprocess_options

STAGE_NAMES={'preflight':'Sprawdzanie gotowości','import':'Przygotowanie nagrania','asr':'Rozpoznawanie mowy',
             'diarization':'Rozpoznawanie mówców','merge':'Przypisywanie wypowiedzi',
             'clean':'Redakcja tekstu','export':'Zapisywanie wyników'}

def init_fonts():
    # Qt offscreen and restricted desktops may expose no system font database.
    # Load the Windows font locally; it is not copied or redistributed.
    for name in ('segoeui.ttf','segoeuib.ttf','segoeuis.ttf'):
        p=Path(os.environ.get('WINDIR',r'C:\Windows'))/'Fonts'/name
        if p.is_file():G.QFontDatabase.addApplicationFont(str(p))

def safe_dialog(parent,error):
    code=error_code(error)
    dialog=W.QMessageBox(parent)
    dialog.setWindowTitle(APP_NAME)
    dialog.setIcon(W.QMessageBox.Icon.Warning)
    dialog.setTextFormat(C.Qt.TextFormat.PlainText)
    dialog.setText(MESSAGES.get(code,MESSAGES['STAGE']))
    dialog.setDetailedText('Kod błędu '+code)
    dialog.exec()

def start_prepare():
    import subprocess
    if getattr(sys, 'frozen', False):
        args = [sys.executable, '--prepare-models'] if MACOS else [str(app_root()/'MagisterVerbatim-Prepare.exe')]
    else:
        args = [sys.executable, str(app_root()/'app_prepare.py')]
    return subprocess.Popen(args, **subprocess_options())

class RecordingsList(W.QListWidget):
    files_dropped=C.Signal(list)
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setDragDropMode(W.QAbstractItemView.DragDropMode.DropOnly)
        self.setDefaultDropAction(C.Qt.DropAction.CopyAction)
    @staticmethod
    def local_recordings(mime):
        paths=[]
        for url in mime.urls():
            if not url.isLocalFile():continue
            path=url.toLocalFile()
            if path.startswith('\\\\'):continue
            p=Path(path)
            if p.suffix.lower() in {'.wav','.mp3','.m4a','.mp4'} and p.is_file():paths.append(path)
        return paths
    def dragEnterEvent(self,event):
        if self.local_recordings(event.mimeData()):
            event.setDropAction(C.Qt.DropAction.CopyAction);event.accept()
        else:event.ignore()
    def dragMoveEvent(self,event):self.dragEnterEvent(event)
    def dropEvent(self,event):
        paths=self.local_recordings(event.mimeData())
        if paths:
            event.setDropAction(C.Qt.DropAction.CopyAction);event.accept();self.files_dropped.emit(paths)
        else:event.ignore()

def prepare_configuration(config, output, glossary_path):
    from .asr_backends import validate_asr_options
    from .core import job_models, model_registry
    from .models import status
    from .pipeline import selected_text_profiles
    from .security import require_windows_firewall

    output_path = Path(output)
    if not output_path.is_absolute() or str(output).startswith(('//', '\\\\')) or output_path.is_file():
        raise AppError('OUTPUT_FOLDER')
    selected_text_profiles(config)
    if not MACOS and getattr(sys, 'frozen', False):
        require_windows_firewall()
    config = dict(config, model_selection=job_models(config))
    options = validate_asr_options(config, model_registry()['models'][config['model_selection']['asr']])
    if not status(config['hardware_profile'], selection=config['model_selection'])['ready']:
        raise AppError('MODEL_MISSING')
    if glossary_path:
        if not options['hotwords']:
            raise AppError('MODEL_GLOSSARY')
        try:
            with open(glossary_path, encoding='utf-8-sig') as stream:
                text = stream.read(20001)
        except (OSError, UnicodeError):
            raise AppError('GLOSSARY_FILE') from None
        if len(text) > 20000:
            raise AppError('GLOSSARY_SIZE')
        config['glossary'] = [line.strip() for line in text.splitlines()
                              if line.strip() and not line.startswith('#')]
    return config


class JobThread(C.QThread):
    event = C.Signal(dict)
    job_created = C.Signal(str, str)
    job_finished = C.Signal(str, str, bool)
    failure = C.Signal(str)
    entry_changed = C.Signal(str, str, str, str)

    def __init__(self, sources, output, config, resume=None, parent=None, queue_path=None,
                 project_id=None, glossary_path='', restarts_queue=None):
        super().__init__(parent)
        self.sources, self.output, self.config = sources, output, config
        self.resume, self.queue_path, self.project_id = resume, queue_path, project_id
        self.glossary_path = glossary_path
        self.restarts_queue = restarts_queue
        self.runner = Runner(self.event.emit)
        self.queue_id = uid('queue')
        self.paused = False
        self.outcome = None

    def cancel(self):
        self.runner.cancel()

    def pause(self):
        self.runner.pause()

    def run(self):
        try:
            self.run_queue()
        except Exception as error:
            self.paused = False
            self.outcome = 'failed'
            self.failure.emit(error_code(error))

    def run_queue(self):
        from .project_catalog import transcription_lock
        from .queue_state import RESUMABLE, load, save
        from .core import job_lock

        path = Path(self.queue_path) if self.queue_path else home() / 'queues' / (self.queue_id + '.json')
        with contextlib.ExitStack() as guards:
            guards.enter_context(job_lock(path.with_suffix('.lock')))
            if self.queue_path:
                queue = load(path)
                data = queue['data']
                if data.get('build') != BUILD or data['configuration'].get('memory_enabled'):
                    raise AppError('STALE')
                if data.get('status') not in RESUMABLE:
                    raise AppError('STATE')
                self.project_id = data.get('project_id')
                self.config = data['configuration']
                self.output = data['output']
            else:
                entries = [dict(source=row['path'], source_sha256=row.get('sha256'),
                                audio_stream=row.get('stream'), row_id=row.get('row_id', ''),
                                status='queued') for row in self.sources]
                if self.resume:
                    entries = [dict(run=self.resume, status='queued')]
                queue = artifact('queue', 'queue', self.queue_id, dict(
                    jobs=entries, configuration=self.config, output=self.output, build=BUILD,
                    project_id=self.project_id, status='running', prepared=bool(self.resume),
                    restarts_queue=self.restarts_queue))
            if self.project_id:
                guards.enter_context(transcription_lock(self.project_id))
            if not self.queue_path:
                if not self.resume:
                    self.config = prepare_configuration(self.config, self.output, self.glossary_path)
                    queue['data']['configuration'] = self.config
                    queue['data']['prepared'] = True
                self.queue_path = str(path)
            elif data.get('prepared') is False:
                raise AppError('STALE')
            self.process_entries(queue, path, save)

    def emit_entry(self, entry):
        self.entry_changed.emit(entry.get('row_id', ''), entry['status'],
                                entry.get('error_code') or entry.get('warning_code', ''),
                                entry.get('stage', ''))

    def process_entries(self, queue, path, save):
        from .core import require_local, sha

        entries = queue['data']['jobs']
        queue['data']['status'] = 'running'
        save(path, queue)
        for entry in entries:
            self.emit_entry(entry)
        for entry in entries:
            if entry['status'] in ('completed', 'failed', 'cancelled'):
                continue
            if self.runner.pause_event.is_set():
                self.paused = True
                break
            if self.runner.cancelled():
                entry['status'] = 'cancelled'
                self.emit_entry(entry)
                continue
            run = None
            available = False
            try:
                if entry.get('run'):
                    run = Path(entry['run'])
                else:
                    try:
                        observed = sha(require_local(entry['source']))
                    except (OSError, AppError):
                        raise AppError('SOURCE_UNAVAILABLE') from None
                    if entry.get('source_sha256') and entry['source_sha256'] != observed:
                        raise AppError('SOURCE_CHANGED')
                    entry['source_sha256'] = observed
                    config = dict(self.config, audio_stream=entry.get('audio_stream'))
                    run = create_job(entry['source'], self.output, config, expected_source_hash=observed)
                entry.pop('error_code', None)
                entry.pop('warning_code', None)
                entry.pop('stage', None)
                entry.update(run=str(run), status='running')
                save(path, queue)
                self.job_created.emit(str(run), entry.get('row_id', ''))
                manifest = self.runner.run(run)['data']
                stages = manifest['stages']
                available = stages.get('merge', {}).get('status') == 'completed'
                entry['status'] = manifest['status']
                if stages.get('asr', {}).get('result_kind') == 'no_speech':
                    entry.update(warning_code='NO_SPEECH', stage='asr')
            except Exception as error:
                code = error_code(error)
                stage = 'preflight'
                if run:
                    stage = ''
                    with contextlib.suppress(OSError, ValueError, KeyError, TypeError):
                        stages = read_json(run / 'manifest.json')['data']['stages']
                        stage = next((name for name, value in stages.items() if value.get('error_code') == code), '')
                        available = stages.get('merge', {}).get('status') == 'completed'
                state = {'PAUSED': 'paused', 'CANCELLED': 'cancelled'}.get(code, 'failed')
                entry.update(status=state, error_code=code, stage=stage)
                if state == 'paused':
                    self.paused = True
                if code in ('DISK', 'MODEL_HASH', 'MODEL_MISSING', 'FIREWALL', 'FIREWALL_DISABLED', 'FIREWALL_UNAVAILABLE'):
                    self.runner.cancel_event.set()
            save(path, queue)
            if run:
                self.job_finished.emit(str(run), entry['status'], available)
            self.emit_entry(entry)
            if self.paused:
                break
        queue['data']['status'] = 'paused' if self.paused else 'cancelled' if self.runner.cancelled() else 'completed'
        save(path, queue)
        self.outcome = queue['data']['status']
        if self.outcome == 'completed' and any(entry['status'] == 'failed' for entry in entries):
            self.outcome = 'partial'


class CoreWindow(W.QMainWindow):
    def launch_prepare(self):
        self.prepare_process=start_prepare();self.prepare_button.setEnabled(False);self.prepare_poll.start()
        if hasattr(self,'setup_models'):self.setup_models.setEnabled(False)
    def prepare_finished(self):
        if self.prepare_process is None or self.prepare_process.poll() is not None:
            self.prepare_poll.stop();self.prepare_process=None;self.prepare_button.setEnabled(not (self.thread and self.thread.isRunning()));self.refresh()
            if hasattr(self,'setup_models'):self.setup_models.setEnabled(not self.processing)
    def clean_mode_changed(self,enabled):
        self.profile_box.setEnabled(enabled)
    def add_files(self):
        paths,_=W.QFileDialog.getOpenFileNames(self,'Dodaj nagrania','','Nagrania (*.wav *.mp3 *.m4a *.mp4)')
        self.add_paths(paths)
    def pick_glossary(self):
        p,_=W.QFileDialog.getOpenFileName(self,'Słownik terminów','','Tekst UTF-8 (*.txt)')
        if p:self.glossary.setText(p)
    def pick_output(self):
        p=W.QFileDialog.getExistingDirectory(self,'Katalog wyników',self.output.text())
        if p:self.output.setText(p)
    def configuration(self):
        selected=[key for key,box in self.profile_checks.items() if box.isChecked()]
        return {'hardware_profile':self.hardware.currentData(),'text_profile':(selected or ['conservative'])[0],
                'text_profiles':selected if self.clean_enabled.isChecked() else [],
                'clean_enabled':self.clean_enabled.isChecked(),'language':self.language.currentData(),
                'speaker_names':[self.speaker1.text().strip() or 'Rozmówca 1',self.speaker2.text().strip() or 'Rozmówca 2'],
                 'channel':self.channel.currentData(),'suppress_crosstalk':self.crosstalk.isChecked(),'glossary':[]}
    def launch_thread(self,thread):
        self.thread=thread;self.set_busy(True);thread.event.connect(self.on_event);thread.job_created.connect(self.on_created)
        thread.entry_changed.connect(self.on_entry_changed)
        thread.job_finished.connect(self.on_finished);thread.failure.connect(self.on_failure);thread.finished.connect(self.finished);thread.start()
    def on_event(self,e):
        stage=e.get('stage','');label=STAGE_NAMES.get(stage,stage)
        if 'progress' in e:self.progress.setRange(0,100);self.progress.setValue(round(e['progress']*100))
        if e.get('code')=='stage_started':self.progress.setRange(0,0);self.state.setText(label+'…')
        elif e.get('code')=='cached':self.state.setText(label+' · użyto zgodnego, zachowanego wyniku')
    def on_failure(self,code):self.state.setText(MESSAGES.get(code,MESSAGES['STAGE'])+' Kod: '+code)
    def cancel_jobs(self):
        if self.thread:self.thread.cancel();self.state.setText('Anulowanie. Ukończone wyniki pozostają zapisane…')
    @staticmethod
    def swap_names(fields):
        first,second=[f.text() for f in fields];fields[0].setText(second);fields[1].setText(first)

def __getattr__(name):
    if name == 'MainWindow':
        from .desktop import MainWindow
        return MainWindow
    raise AttributeError(name)

def main(argv=None):
    from .desktop import MainWindow
    from .appearance import apply_appearance
    from .security import deny_external_network
    if MACOS:
        os.environ['QT_FFMPEG_PROTOCOL_WHITELIST'] = 'file,pipe'
    app=W.QApplication(sys.argv)
    app.setApplicationDisplayName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setProperty('applicationDescription', APP_DESCRIPTION)
    init_fonts();apply_appearance(app)
    from .data_location import register_root
    try:
        if MACOS:
            from .hardware import require_supported_cpu
            require_supported_cpu()
        register_root()
        deny_external_network()
    except Exception as error:
        safe_dialog(None, error)
        return 1
    window=MainWindow();window.show()
    if '--screenshot' in sys.argv:
        destination=sys.argv[sys.argv.index('--screenshot')+1]
        C.QTimer.singleShot(400,lambda:(window.grab().save(destination),app.quit()))
    return app.exec()
