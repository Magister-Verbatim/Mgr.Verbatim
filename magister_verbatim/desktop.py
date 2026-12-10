"""Project-oriented desktop shell; transcription engines remain unchanged."""
import copy,os,re
from datetime import datetime
from pathlib import Path
from PySide6 import QtCore as C,QtGui as G,QtWidgets as W
from . import APP_NAME,__version__,BUILD
from .core import AppError,MESSAGES,cpu_only_installation,error_code,home,job_lock,read_json,resource,write_json,settings
from .gui import CoreWindow,JobThread,RecordingsList,safe_dialog,STAGE_NAMES
from .appearance import BrandLockup, high_contrast
from .choice import ChoiceBox
from .platform_runtime import MACOS, MAC_PROFILES, MAC_PROFILE
from .tasks import Task
from .review_utterance import UtteranceEditor as ReviewEditor
from .review_store import ReviewHistoryConflict,ReviewStore
from .review_state import scope,storage_key,validate
from .pipeline import project_snapshot,review_inputs,regenerate_exports,verified_review_audio
from .projects import hidden_projects,set_project_hidden,set_projects_hidden,project_key,project_guard,project_missing,recycle_plan,recycle_project
from .project_catalog import create_project, edit_recordings, latest_recordings, list_projects, read_project, rename_project
from .queue_state import pending, saved_queues

RECORDING_STATUS = {
    'queued':'Oczekuje na transkrypcję', 'running':'Trwa przetwarzanie',
    'paused':'Wstrzymano', 'completed':'Ukończono', 'partial':'Wynik częściowy',
    'failed':'Błąd transkrypcji', 'cancelled':'Anulowano',
}

def open_local_path(path):
    if MACOS:
        G.QDesktopServices.openUrl(C.QUrl.fromLocalFile(str(path)))
    else:
        os.startfile(path)


def label(text):
    w=W.QLabel(text);w.setWordWrap(True);w.setTextFormat(C.Qt.TextFormat.PlainText);return w

class StatusLabel(W.QLabel):
    """One bounded line; full plain text remains accessible in the tooltip."""
    def __init__(self,text):
        super().__init__();self.full_text='';self.setTextFormat(C.Qt.TextFormat.PlainText)
        self.setSizePolicy(W.QSizePolicy.Policy.Ignored,W.QSizePolicy.Policy.Fixed)
        self.setText(text)
    def setText(self,text):
        self.full_text=str(text);self.setToolTip(self.full_text);self.setAccessibleName(self.full_text)
        self.setFixedHeight(self.fontMetrics().height()+8);self.render_text()
    def render_text(self):
        super().setText(self.fontMetrics().elidedText(self.full_text,C.Qt.TextElideMode.ElideMiddle,max(20,self.width())))
    def resizeEvent(self,event):super().resizeEvent(event);self.render_text()

def _review_variants(run):
    from .review import review_data
    t,c,cfg=review_inputs(run)
    variants=c['data']['variants'] if c and 'variants' in c['data'] else {c['data']['profile'] if c else 'ASR':c}
    audio_checks=verified_review_audio(run,t,cfg)
    return {p:review_data(t,clean,dict(cfg,text_profile=p),audio_checks=audio_checks) for p,clean in variants.items()}

class MainWindow(CoreWindow):
    def __init__(self):
        W.QMainWindow.__init__(self)
        self.setWindowTitle(f'{APP_NAME} {__version__} — transkrypcja i kontrola');self.resize(1200,820);self.setMinimumSize(760,560)
        self.thread=None;self.last_run=None;self.last_exports=None;self.prepare_process=None;self.processing=False
        self.prepared_stamp=settings().get('models_prepared_at');self.tasks=[];self.refreshing=False;self.probing=False
        self.asr_ready = self.llm_ready = False
        self.prefer_clean = False
        self.review_run=None;self.variants={};self.active_run=None;self.exports_by_run={};self.load_request=0
        self.projects_request=0;self.project_mutation=False
        self.step_dialog = None
        self.loading_review = None
        self.renaming_speakers = False
        self.active_project_id=None;self.project_runs={};self.queue_error=''
        self.paused_queue=None;self.close_after_pause=False
        self.recent_path=home()/'projects.json'
        try:self.recent=[p for p in read_json(self.recent_path) if isinstance(p,str)][:80]
        except Exception:self.recent=[]
        central=W.QWidget();outer=W.QVBoxLayout(central);outer.setContentsMargins(18,12,18,10);self.setCentralWidget(central)
        header=W.QHBoxLayout();outer.addLayout(header)
        self.brand = BrandLockup()
        header.addWidget(self.brand)
        header.addStretch(1)
        self.readme_button = W.QPushButton('Wyświetl instrukcję')
        self.readme_button.clicked.connect(self.open_readme)
        header.addWidget(self.readme_button)
        self.prepare_button=W.QPushButton('Modele…');self.prepare_button.clicked.connect(self.launch_prepare);header.addWidget(self.prepare_button)
        self.exit_button=W.QPushButton('Zamknij');self.exit_button.clicked.connect(self.close);header.addWidget(self.exit_button)
        self.tabs=W.QTabWidget();outer.addWidget(self.tabs,1)
        self.projects_page=W.QWidget();self.transcription_page=W.QWidget();self.control_page=W.QWidget();self.export_page=W.QWidget()
        for page,name in [(self.projects_page,'Projekty'),(self.transcription_page,'Transkrypcja'),(self.control_page,'Kontrola'),(self.export_page,'Eksport')]:self.tabs.addTab(page,name)
        self.build_projects();self.build_transcription();self.build_control();self.build_export()
        self.tabs.tabBar().tabBarClicked.connect(self.tab_clicked)
        self.tabs.tabBar().installEventFilter(self)
        footer=W.QHBoxLayout();outer.addLayout(footer)
        self.stage_status='';self.state=StatusLabel('Utwórz nowy projekt lub wczytaj folder zapisanego wyniku.');footer.addWidget(self.state,1)
        version=W.QLabel(__version__);version.setObjectName('muted')
        version.setAccessibleName(f'Wersja {__version__}')
        version.setToolTip(f'Kompilacja silnika {BUILD}');footer.addWidget(version)
        self.progress=W.QProgressBar();self.progress.setValue(0);self.progress.setMaximumHeight(20);self.progress.hide();outer.addWidget(self.progress)
        self.timer=C.QTimer(self);self.timer.timeout.connect(self.refresh);self.timer.start(3000)
        self.prepare_poll=C.QTimer(self);self.prepare_poll.timeout.connect(self.prepare_finished);self.prepare_poll.setInterval(250)
        for key,fn in [('Ctrl+O',self.open_project),('Ctrl+N',self.new_project)]:
            a=G.QAction(self);a.setShortcut(key);a.triggered.connect(fn);self.addAction(a)
        self.update_workflow()
        self.refresh_projects();self.refresh();self.restore_queue()
    def task(self,work,success,description=None,failed=None):
        if description:self.state.setText(description)
        task=Task(work,self);self.tasks.append(task)
        failure=failed or (lambda code:safe_dialog(self,AppError(code)))
        def completed(result):
            try:success(result)
            except Exception as error:
                failure(error_code(error))
        task.succeeded.connect(completed)
        task.failed.connect(failure)
        task.finished.connect(lambda:self.task_done(task));task.start();return task
    def task_done(self,task):
        if task in self.tasks:self.tasks.remove(task)
        task.deleteLater()
    def build_projects(self):
        box=W.QVBoxLayout(self.projects_page);row=W.QHBoxLayout();box.addLayout(row)
        self.new_project_button=W.QPushButton('Nowy projekt…');self.new_project_button.setObjectName('primary')
        self.new_project_button.clicked.connect(self.new_project);row.addWidget(self.new_project_button)
        self.to_transcription=W.QPushButton('Przejdź do transkrypcji')
        self.to_transcription.clicked.connect(self.open_transcription);row.addWidget(self.to_transcription)
        self.project_to_control = W.QPushButton('Przejdź do kontroli')
        self.project_to_control.clicked.connect(self.open_review)
        row.addWidget(self.project_to_control)
        self.project_to_export = W.QPushButton('Przejdź do eksportu')
        self.project_to_export.clicked.connect(self.open_project_export)
        row.addWidget(self.project_to_export)
        row.addStretch()
        self.empty_projects = W.QWidget()
        empty = W.QHBoxLayout(self.empty_projects)
        if not high_contrast():
            mark = W.QLabel()
            mark.setPixmap(G.QPixmap(str(resource('resources/branding/v1/icons/magister_verbatim-app-32.png'))))
            empty.addWidget(mark)
        empty.addWidget(label('Utwórz projekt, aby rozpocząć, lub wczytaj folder zapisanego wyniku.'), 1)
        box.addWidget(self.empty_projects)
        self.empty_projects.hide()
        self.projects=W.QTreeWidget();self.projects.setHeaderLabels(['Projekt i wyniki','Przetwarzanie','Kontrola']);self.projects.setAlternatingRowColors(True)
        self.projects.setSelectionMode(W.QAbstractItemView.SelectionMode.ExtendedSelection)
        self.projects.setAccessibleName('Lista projektów i wyników. Użyj Ctrl lub Shift, aby zaznaczyć kilka wierszy.')
        self.projects.setColumnWidth(0,390);self.projects.setColumnWidth(1,180);box.addWidget(self.projects,1)
        self.selection_label=label('');box.addWidget(self.selection_label)
        self.selection_label.setToolTip('Użyj Ctrl lub Shift, aby zaznaczyć kilka wierszy.')
        self.projects.itemSelectionChanged.connect(self.select_project);self.projects.itemDoubleClicked.connect(lambda *_:self.open_review())
        row=W.QHBoxLayout();box.addLayout(row)
        self.load_result_button = W.QPushButton('Wczytaj folder zapisanego wyniku…')
        self.load_result_button.setToolTip('Wskaż folder jednej próby transkrypcji zawierający manifest.json.')
        self.load_result_button.clicked.connect(self.open_project)
        row.addWidget(self.load_result_button)
        self.open_button=W.QPushButton('Otwórz folder wyników transkrypcji');self.open_button.clicked.connect(self.open_results);row.addWidget(self.open_button)
        row.addStretch()
        row = W.QHBoxLayout()
        box.addLayout(row)
        self.resume_button=W.QPushButton('Wznów przetwarzanie');self.resume_button.clicked.connect(self.resume_job);row.addWidget(self.resume_button)
        self.rename_project_button = W.QPushButton('Zmień nazwę projektu…')
        self.rename_project_button.clicked.connect(self.change_project_name)
        row.addWidget(self.rename_project_button)
        self.remove_project_button=W.QPushButton('Usuń…')
        self.remove_project_menu=W.QMenu(self.remove_project_button)
        self.trash_project_action=self.remove_project_menu.addAction('Przenieś foldery projektów do Kosza…');self.trash_project_action.triggered.connect(self.trash_project)
        self.remove_project_menu.addSeparator()
        self.hide_project_action=self.remove_project_menu.addAction('Usuń tylko wpis z listy');self.hide_project_action.triggered.connect(self.hide_project)
        self.remove_project_button.setMenu(self.remove_project_menu);self.remove_project_button.setToolTip('Usuń wpis z listy albo przenieś folder wyników i poprawek do Kosza.');row.addWidget(self.remove_project_button)
        row.addStretch()
        self.update_actions()

    def open_readme(self):
        try:
            markdown = resource('README.md').read_text(encoding='utf-8-sig')
        except (OSError, UnicodeError):
            W.QMessageBox.warning(self, 'Instrukcja', 'Nie można odczytać instrukcji dołączonej do tej wersji programu.')
            return

        dialog = W.QDialog(self)
        dialog.setWindowTitle(f'Instrukcja — {APP_NAME} {__version__}')
        dialog.resize(780, 640)
        layout = W.QVBoxLayout(dialog)
        browser = W.QTextBrowser()
        browser.setAccessibleName('Treść instrukcji')
        browser.setOpenLinks(False)
        browser.setMarkdown(markdown)
        layout.addWidget(browser)
        buttons = W.QDialogButtonBox()
        buttons.addButton('Zamknij', W.QDialogButtonBox.ButtonRole.RejectRole)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        headings = {}
        block = browser.document().firstBlock()
        while block.isValid():
            if block.blockFormat().headingLevel():
                anchor = re.sub(r'[^\w -]', '', block.text().lower()).replace(' ', '-')
                headings.setdefault(anchor, block)
            block = block.next()

        def open_link(url):
            if url.isRelative() and not url.path() and url.hasFragment():
                heading = headings.get(url.fragment())
                if heading is not None:
                    browser.setTextCursor(G.QTextCursor(heading))
                    position = browser.document().documentLayout().blockBoundingRect(heading).top()
                    browser.verticalScrollBar().setValue(round(position))
                return
            if url.isRelative():
                root = resource('README.md').parent.resolve()
                target = (root / url.path()).resolve()
                if target.is_relative_to(root) and target.suffix in ('.md', '.cff') and target.is_file():
                    local_url = C.QUrl.fromLocalFile(str(target))
                    local_url.setFragment(url.fragment())
                    G.QDesktopServices.openUrl(local_url)
                return
            if url.scheme() in ('http', 'https'):
                G.QDesktopServices.openUrl(url)

        browser.anchorClicked.connect(open_link)
        dialog.exec()
        dialog.deleteLater()

    def build_transcription(self):
        box=W.QVBoxLayout(self.transcription_page)
        context=W.QHBoxLayout();box.addLayout(context)
        self.transcription_context=label('Wybierz projekt, aby dodać nagrania.')
        context.addWidget(self.transcription_context,1)
        self.choose_project = W.QPushButton('Przejdź do projektów')
        self.choose_project.clicked.connect(lambda:self.tabs.setCurrentWidget(self.projects_page))
        context.addWidget(self.choose_project)
        self.transcription_tools = W.QWidget()
        box.addWidget(self.transcription_tools, 1)
        box = W.QVBoxLayout(self.transcription_tools)
        box.setContentsMargins(0, 0, 0, 0)
        model_row = W.QHBoxLayout()
        box.addLayout(model_row)
        self.ready=label('Sprawdzanie modeli…')
        model_row.addWidget(self.ready, 1)
        self.retry_models = W.QPushButton('Sprawdź ponownie')
        self.retry_models.clicked.connect(self.refresh)
        model_row.addWidget(self.retry_models)
        self.retry_models.hide()
        splitter=W.QSplitter();box.addWidget(splitter,1);self.transcription_split=splitter
        self.inputs=W.QWidget();left=W.QVBoxLayout(self.inputs);left.setContentsMargins(0,0,8,0)
        row=W.QHBoxLayout();left.addLayout(row)
        self.add_button=W.QPushButton('Dodaj nagrania…');self.add_button.clicked.connect(self.add_files);row.addWidget(self.add_button)
        self.change_track=W.QPushButton('Zmień ścieżkę…')
        self.change_track.setToolTip('Wybierz ścieżkę dźwiękową w zaznaczonym nagraniu.')
        self.change_track.clicked.connect(self.change_recording_track);row.addWidget(self.change_track)
        self.remove_recordings=W.QPushButton('Usuń z listy')
        self.remove_recordings.clicked.connect(self.remove_sources);row.addWidget(self.remove_recordings)
        self.remove_recordings.setToolTip('Usuń nagranie z tej listy. Zapisane próby i wyniki będą dostępne w projekcie.')
        self.files=RecordingsList();self.files.files_dropped.connect(self.add_paths);self.files.setSelectionMode(W.QAbstractItemView.SelectionMode.ExtendedSelection);left.addWidget(self.files,1)
        self.files.setAccessibleName('Nagrania w projekcie')
        left.addWidget(label('Przeciągnij tutaj pliki WAV, MP3, M4A lub MP4.'))
        splitter.addWidget(self.inputs)
        scroll=W.QScrollArea();scroll.setWidgetResizable(True);scroll.setFrameShape(W.QFrame.Shape.NoFrame);self.formbox=W.QWidget();scroll.setWidget(self.formbox);splitter.addWidget(scroll)
        form=W.QFormLayout(self.formbox);form.setFieldGrowthPolicy(W.QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow);form.setRowWrapPolicy(W.QFormLayout.RowWrapPolicy.WrapLongRows)
        self.clean_enabled=W.QCheckBox('Redaguj tekst modelem językowym (LLM)');form.addRow(self.clean_enabled)
        self.clean_enabled.setObjectName('llmToggle')
        self.llm_hint = label('')
        self.llm_hint.setObjectName('muted')
        form.addRow(self.llm_hint)
        self.llm_terms=W.QLabel();self.llm_terms.setWordWrap(True);self.llm_terms.setOpenExternalLinks(True)
        self.llm_terms.hide();form.addRow(self.llm_terms)
        self.clean_enabled.toggled.connect(self.clean_mode_changed)
        self.clean_enabled.toggled.connect(self.remember_clean_mode)
        self.profile_box=W.QGroupBox('Warianty redakcji');profiles=W.QVBoxLayout(self.profile_box);self.profile_checks={}
        self.profile_box.setObjectName('llmVariants')
        profiles.setSpacing(2)
        profiles.setSizeConstraint(W.QLayout.SizeConstraint.SetMinimumSize)
        from .editing import PROFILES
        for key,name in PROFILES.items():
            check=W.QCheckBox(name);check.setChecked(key=='conservative')
            check.setMinimumHeight(28);profiles.addWidget(check);self.profile_checks[key]=check
        form.addRow(self.profile_box)
        self.clean_enabled.setToolTip('Wyłącz, aby zapisać tekst bez automatycznej redakcji.')
        self.output=W.QLineEdit(str(Path.home()/'Documents/Magister Verbatim wyniki'));choose=W.QPushButton('Wybierz…');choose.clicked.connect(self.pick_output);row=W.QHBoxLayout();row.addWidget(self.output,1);row.addWidget(choose);form.addRow('Folder wyników',row)
        self.advanced=W.QToolButton();self.advanced.setText('Dodatkowe ustawienia');self.advanced.setCheckable(True)
        self.advanced.setToolButtonStyle(C.Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.advanced.setArrowType(C.Qt.ArrowType.RightArrow)
        self.advanced_content=W.QWidget();detail=W.QFormLayout(self.advanced_content);detail.setRowWrapPolicy(W.QFormLayout.RowWrapPolicy.WrapLongRows)
        self.advanced.toggled.connect(self.advanced_content.setVisible)
        self.advanced.toggled.connect(lambda expanded:self.advanced.setArrowType(C.Qt.ArrowType.DownArrow if expanded else C.Qt.ArrowType.RightArrow))
        self.advanced_content.hide()
        self.hardware = ChoiceBox()
        profiles = MAC_PROFILES if MACOS else {'C16': 'Procesor (CPU)', 'G16': 'GPU (CUDA)'}
        if cpu_only_installation():
            del profiles['G16']
        for key, name in profiles.items():
            self.hardware.addItem(name, key)
        default = MAC_PROFILE if MACOS else 'C16'
        self.hardware.setCurrentIndex(max(0, self.hardware.findData(settings().get('hardware_profile', default))))
        self.hardware.currentIndexChanged.connect(self.hardware_changed)
        self.hardware.setMinimumWidth(max(self.hardware.fontMetrics().horizontalAdvance(name) for name in profiles.values()) + 54)
        self.hardware.setAccessibleName('Urządzenie do transkrypcji')
        model_row.insertWidget(0, self.hardware)
        self.language=ChoiceBox();self.language.addItem('Polski','pl');self.language.addItem('Angielski (tryb eksperymentalny)','en');self.language.currentIndexChanged.connect(self.language_changed);form.addRow('Język nagrania',self.language)
        self.speaker1=W.QLineEdit('Rozmówca 1');self.speaker2=W.QLineEdit('Rozmówca 2');detail.addRow('Nazwa pierwszego mówcy',self.speaker1);detail.addRow('Nazwa drugiego mówcy',self.speaker2)
        detail.addRow(label('Nazwy odpowiadają kolejności pierwszych wypowiedzi. Możesz je zmienić po transkrypcji.'))
        self.channel=ChoiceBox()
        for name,value in [('Wspólny miks','mix'),('Lewy (kanał 1)','0'),('Prawy (kanał 2)','1'),('Osobne mikrofony stereo','separate')]:self.channel.addItem(name,value)
        form.addRow('Tryb dźwięku',self.channel)
        self.channel.setToolTip('Dla wspólnego nagrania rozmowy użyj „Wspólny miks”. Tryb osobnych mikrofonów wybierz, gdy każdy rozmówca ma własny kanał stereo.')
        self.crosstalk=W.QCheckBox('Ogranicz powtórzenia między kanałami');self.crosstalk.setChecked(True);self.crosstalk.setEnabled(False)
        self.crosstalk.setToolTip('Jeśli mikrofony zarejestrowały ten sam głos, program ogranicza powtórzenia w transkrypcji. Przy bardzo cichym głosie warto porównać wynik po wyłączeniu opcji.');detail.addRow(self.crosstalk)
        self.channel.currentIndexChanged.connect(lambda:self.crosstalk.setEnabled(self.channel.currentData()=='separate'))
        self.glossary=W.QLineEdit();self.glossary_browse=W.QPushButton('Wybierz…');self.glossary_browse.clicked.connect(self.pick_glossary);row=W.QHBoxLayout();row.addWidget(self.glossary,1);row.addWidget(self.glossary_browse);detail.addRow('Słownik terminów (TXT)',row)
        self.asr_options_status=label('');form.addRow(self.asr_options_status)
        form.addRow(self.advanced);form.addRow(self.advanced_content)
        splitter.setSizes([560,500])
        self.transcription_actions=W.QGridLayout();box.addLayout(self.transcription_actions)
        self.start=W.QPushButton('Transkrybuj oczekujące nagrania');self.start.setObjectName('primary');self.start.clicked.connect(self.start_jobs)
        self.retry_recording=W.QPushButton('Ponów transkrypcję')
        self.retry_recording.clicked.connect(self.retry_selected_recording)
        self.cancel=W.QPushButton('Anuluj transkrypcję');self.cancel.setEnabled(False);self.cancel.clicked.connect(self.cancel_jobs)
        self.pause_button=W.QPushButton('Wstrzymaj transkrypcję');self.pause_button.setEnabled(False);self.pause_button.clicked.connect(self.toggle_pause)
        self.to_control = W.QPushButton('Otwórz w Kontroli')
        self.to_control.clicked.connect(self.open_queued_review)
        self.transcription_start_actions = W.QHBoxLayout()
        self.transcription_start_actions.addWidget(self.start)
        self.transcription_start_actions.addWidget(self.pause_button)
        self.transcription_end_actions = W.QHBoxLayout()
        self.transcription_end_actions.addWidget(self.retry_recording)
        self.transcription_end_actions.addWidget(self.cancel)
        self.transcription_end_actions.addStretch()
        self.transcription_end_actions.addWidget(self.to_control)
        self.reflow_transcription_actions()
        self.files.itemSelectionChanged.connect(self.update_queue_review)
        self.recording_feedback=label('')
        box.addWidget(self.recording_feedback)
        self.update_queue_review()
        self.update_transcription_availability()
    def build_control(self):
        box=W.QVBoxLayout(self.control_page);box.setContentsMargins(0,4,0,0)
        self.control_hint = label('')
        self.control_hint.setContentsMargins(9, 3, 9, 3)
        box.addWidget(self.control_hint)
        row=W.QHBoxLayout();box.addLayout(row);row.addWidget(label('Wariant'))
        self.variant=ChoiceBox();self.variant.setAccessibleName('Wariant kontroli');row.addWidget(self.variant,1);self.variant.currentIndexChanged.connect(self.change_variant)
        self.names_button = W.QPushButton('Zmień nazwy rozmówców…')
        self.names_button.setToolTip('Zmień podpisy dwóch rozmówców w całym otwartym wyniku.')
        self.names_button.clicked.connect(self.rename_speakers)
        row.addWidget(self.names_button)
        self.editor=ReviewEditor();box.addWidget(self.editor,1);self.editor.changed_scope.connect(self.update_scope)
        row = W.QHBoxLayout()
        box.addLayout(row)
        self.control_scope = label('')
        row.addWidget(self.control_scope, 1)
        self.to_export = W.QPushButton('Przejdź do eksportu')
        self.to_export.clicked.connect(self.open_controlled_export)
        row.addWidget(self.to_export)
        self.to_export.hide()
    def build_export(self):
        box=W.QVBoxLayout(self.export_page)
        self.export_context=label('');box.addWidget(self.export_context)
        document=W.QGroupBox('Dokument po kontroli');self.export_document=document
        document_layout=W.QVBoxLayout(document);box.addWidget(document)
        self.export_scope=label('');document_layout.addWidget(self.export_scope)
        row=W.QHBoxLayout();document_layout.addLayout(row)
        self.docx_button=W.QPushButton('Zapisz dokument Word…');self.docx_button.setObjectName('primary');self.docx_button.clicked.connect(self.export_docx);row.addWidget(self.docx_button)
        self.docx_button.setToolTip('Dokument zawiera bieżący tekst i informację o fragmentach sprawdzonych z nagraniem.')
        self.last_document=None
        self.document_task=None
        self.show_document=W.QPushButton('Otwórz dokument');self.show_document.hide();self.show_document.clicked.connect(lambda:open_local_path(self.last_document));row.addWidget(self.show_document)
        self.show_folder=W.QPushButton('Pokaż w folderze');self.show_folder.hide();self.show_folder.clicked.connect(lambda:open_local_path(Path(self.last_document).parent));row.addWidget(self.show_folder)
        row.addStretch()
        self.last_export_label=StatusLabel('');self.last_export_label.hide();document_layout.addWidget(self.last_export_label)
        diagnostics=W.QGroupBox('Dane projektu');box.addWidget(diagnostics)
        diagnostics_layout=W.QVBoxLayout(diagnostics)
        self.data_project=ChoiceBox();self.data_project.setAccessibleName('Projekt do eksportu')
        self.data_project.setSizeAdjustPolicy(W.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.data_project.setMinimumContentsLength(24)
        diagnostics_layout.addWidget(self.data_project)
        diagnostics_layout.addWidget(label('Zapisz ZIP z wynikami modeli, ustawieniami i informacjami o błędach. Pakiet może zawierać tekst rozmowy. Bez nagrań audio.'))
        self.export_data_button=W.QPushButton('Eksportuj dane projektu…')
        self.export_data_button.clicked.connect(self.save_project_data)
        self.data_project.currentIndexChanged.connect(self.update_data_export)
        diagnostics_layout.addWidget(self.export_data_button,alignment=C.Qt.AlignmentFlag.AlignLeft)
        self.exporting_data=False
        self.update_data_export()
        additional=W.QPushButton('Więcej opcji eksportu');other=W.QMenu(additional)
        self.backup_button=other.addAction('Zapisz prywatną kopię poprawek (JSON)…',self.backup)
        self.import_button=other.addAction('Wczytaj kopię poprawek (JSON)…',self.import_review)
        self.regenerate=other.addAction('Odtwórz wyniki automatyczne i panel HTML…',self.regenerate_project)
        other.addSeparator();other.addAction('Zapisz raport techniczny (JSON)…',self.save_report)
        additional.setMenu(other);box.addWidget(additional,alignment=C.Qt.AlignmentFlag.AlignLeft);box.addStretch()
        self.update_scope('')

    def review_ready(self):
        return bool(self.review_run and self.editor.store and self.editor.state is not None)

    def workflow_hint(self, page):
        project_prompt = 'otwórz lub utwórz projekt w zakładce „Projekty”.'
        if page is self.transcription_page and not self.active_project_id:
            return f'Aby przejść do transkrypcji, {project_prompt}'
        if page is self.control_page and not self.review_ready():
            if self.loading_review is not None:
                return 'Trwa otwieranie wyniku…'
            if not (self.active_project_id or self.selected_project_id() or self.last_run):
                return f'Aby przejść do kontroli, {project_prompt}'
            return 'Wybierz gotowy wynik i kliknij „Przejdź do kontroli” w zakładce „Projekty” lub „Otwórz w Kontroli” w zakładce „Transkrypcja”.'
        if page is self.export_page and not (self.review_ready() or self.data_project.currentData()):
            if not self.active_project_id:
                return f'Aby przejść do eksportu, {project_prompt}'
            return 'Wybierz projekt do eksportu danych lub otwórz gotowy wynik w „Kontroli”, aby zapisać dokument Word.'
        return ''

    def update_workflow(self):
        self.transcription_tools.setEnabled(bool(self.active_project_id))
        self.choose_project.setText('Wybierz inny projekt' if self.active_project_id else 'Przejdź do projektów')
        if not self.active_project_id:
            self.transcription_context.setText(self.workflow_hint(self.transcription_page))
        message = self.workflow_hint(self.control_page)
        self.control_hint.setText(message)
        self.control_hint.setVisible(bool(message))
        ready = self.review_ready()
        self.export_context.setText(
            self.editor.data['title']+' · '+self.editor.data['profile_label'] if ready else
            self.workflow_hint(self.export_page) or 'Otwórz gotowy wynik w „Kontroli”, aby zapisać dokument Word.'
        )
        self.variant.setEnabled(ready)
        self.names_button.setEnabled(ready and not self.editor.store.readonly
                                     and len(self.editor.speaker_labels) == 2
                                     and not self.project_mutation and not self.renaming_speakers
                                     and self.review_run != self.active_run)
        for page in (self.transcription_page, self.control_page, self.export_page):
            self.tabs.setTabToolTip(self.tabs.indexOf(page), self.workflow_hint(page))

    def tab_clicked(self, index):
        C.QTimer.singleShot(0, lambda: self.show_step_hint(index))

    def eventFilter(self, watched, event):
        if (hasattr(self, 'tabs') and watched is self.tabs.tabBar()
                and event.type() == C.QEvent.Type.KeyPress
                and event.key() in (C.Qt.Key.Key_Return, C.Qt.Key.Key_Enter, C.Qt.Key.Key_Space)
                and self.show_step_hint(self.tabs.currentIndex())):
            return True
        return super().eventFilter(watched, event)

    def show_step_hint(self, index):
        if index != self.tabs.currentIndex():
            return False
        page = self.tabs.widget(index)
        if page in (self.projects_page, self.transcription_page) and self.loading_review is not None:
            self.load_request += 1
            self.loading_review = None
            self.update_workflow()
            if self.state.full_text == 'Otwieranie zapisanych wyników…':
                self.state.setText('')
        message = self.workflow_hint(page)
        if not message or self.project_mutation or self.loading_review is not None:
            return False
        if self.step_dialog is None:
            dialog = W.QDialog(self)
            dialog.setWindowTitle(self.tabs.tabText(index))
            layout = W.QVBoxLayout(dialog)
            text = label(message)
            text.setMinimumWidth(280)
            text.setMaximumWidth(420)
            layout.addWidget(text)
            buttons = W.QDialogButtonBox(W.QDialogButtonBox.StandardButton.Ok)
            buttons.accepted.connect(dialog.accept)
            layout.addWidget(buttons)
            buttons.button(W.QDialogButtonBox.StandardButton.Ok).setFocus()
            self.step_dialog = dialog
            def finished(_result):
                self.step_dialog = None
                self.tabs.tabBar().setFocus()
                dialog.deleteLater()
            dialog.finished.connect(finished)
            dialog.open()
        return True

    def refresh(self):
        if self.refreshing:return
        self.refreshing=True;profile=self.hardware.currentData()
        def work():
            from .models import readiness
            from .core import model_selection
            saved = settings()
            selection = model_selection(profile)
            base, full = readiness(profile, selection)
            return saved, selection, base, full
        def done(result):
            self.refreshing=False
            saved, selection, base, full = result
            stamp=saved.get('models_prepared_at')
            if stamp!=self.prepared_stamp:
                self.prepared_stamp=stamp;self.hardware.setCurrentIndex(max(0,self.hardware.findData(saved.get('hardware_profile','C16'))))
            if profile != self.hardware.currentData():
                self.refresh()
                return
            self.asr_ready = base['ready']
            self.llm_ready = bool(selection['llm'] and full['ready'])
            if not self.asr_ready:
                text = ('Modele są pobrane. Otwórz „Modele” i sprawdź ich działanie.'
                        if base['files_ready'] else 'Otwórz „Modele”, aby przygotować pliki potrzebne do transkrypcji.')
            elif self.llm_ready:
                text = 'Modele gotowe do transkrypcji i redakcji.'
            elif selection['llm']:
                text = 'Rozpoznawanie mowy jest gotowe. Model językowy do redakcji możesz przygotować w oknie „Modele”.'
            else:
                text = 'Rozpoznawanie mowy jest gotowe. Redakcja tekstu jest wyłączona.'
            self.ready.setText(text)
            self.retry_models.hide()
            self.update_transcription_availability()
        def failed(code):
            self.refreshing = False
            self.asr_ready = self.llm_ready = False
            self.ready.setText('Nie udało się sprawdzić modeli. Wybierz „Sprawdź ponownie” lub otwórz „Modele”.')
            self.retry_models.show()
            self.update_transcription_availability()
        self.task(work,done,failed=failed)

    def remember_clean_mode(self, enabled):
        if self.clean_enabled.isEnabled():
            self.prefer_clean = enabled

    def hardware_changed(self):
        self.asr_ready = self.llm_ready = False
        self.ready.setText('Sprawdzanie modeli…')
        self.update_transcription_availability()
        self.refresh()

    def language_changed(self):
        self.update_transcription_availability()

    def configured_asr_options(self):
        from .asr_backends import asr_capabilities
        from .core import model_registry,model_selection
        selection=model_selection(self.hardware.currentData())
        return asr_capabilities(model_registry()['models'][selection['asr']])

    def update_transcription_availability(self):
        try:options=self.configured_asr_options()
        except AppError:options=None
        available=bool(self.active_project_id and not self.processing and not self.probing and not self.project_mutation)
        self.start.setEnabled(available and self.asr_ready and bool(self.new_sources()))
        self.add_button.setEnabled(available)
        self.files.setAcceptDrops(available)
        self.update_queue_review()
        # Keep the hardware selector usable when only the other profile is ready.
        self.formbox.setEnabled(not self.processing)
        self.profile_box.setEnabled(False)
        can_clean = self.asr_ready and self.llm_ready and self.language.currentData() == 'pl'
        self.clean_enabled.setEnabled(can_clean)
        with C.QSignalBlocker(self.clean_enabled):
            self.clean_enabled.setChecked(can_clean and self.prefer_clean)
        self.clean_mode_changed(self.clean_enabled.isChecked())
        from .core import model_selection
        from .models import BIELIK_NOTICE,BIELIK_TERMS
        llm=(model_selection(self.hardware.currentData())['llm'] or '') if options else ''
        if not self.asr_ready:
            hint = 'Najpierw przygotuj model rozpoznawania mowy w oknie „Modele…”.'
        elif not llm:
            hint = 'Redakcja LLM jest niedostępna. Model możesz wybrać w oknie „Modele…”.'
        elif not self.llm_ready:
            hint = 'Przygotuj wybrany model językowy w oknie „Modele…”.'
        elif self.language.currentData() != 'pl':
            hint = 'Redakcja LLM jest dostępna dla nagrań w języku polskim.'
        else:
            hint = ''
        self.llm_hint.setText(hint)
        self.llm_hint.setVisible(bool(hint))
        self.llm_terms.setText(BIELIK_NOTICE+f' <a href="{BIELIK_TERMS}">Regulamin SpeakLeash</a>')
        self.llm_terms.setVisible(llm.startswith('bielik-') and self.clean_enabled.isChecked())
        for widget in (self.output, self.advanced, self.language):
            widget.setEnabled(self.asr_ready)
        self.language.model().item(self.language.findData('en')).setEnabled(not options or not options['polish_only'])
        has_glossary=bool(options and options['hotwords'])
        self.glossary.setEnabled(has_glossary and self.asr_ready)
        self.glossary_browse.setEnabled(has_glossary and self.asr_ready)
        hints=[]
        if options and not has_glossary:hints.append('Wybrany model nie obsługuje słownika TXT.')
        if options and options['polish_only']:hints.append('Wav2Vec2 rozpoznaje tylko język polski.')
        self.asr_options_status.setText(' '.join(hints));self.asr_options_status.setVisible(bool(hints))
        self.language.setToolTip(' '.join(hints))
        self.prepare_button.setEnabled(not self.processing and self.prepare_process is None)

    def project_name_dialog(self, title, action, name=''):
        dialog = W.QInputDialog(self)
        dialog.setWindowTitle(title)
        dialog.setLabelText('Nazwa projektu')
        dialog.setTextValue(name)
        dialog.setOkButtonText(action)
        dialog.setCancelButtonText('Anuluj')
        return dialog

    def new_project(self):
        if self.processing or self.probing or self.project_mutation:
            return
        dialog = self.project_name_dialog('Nowy projekt', 'Utwórz projekt')
        while dialog.exec():
            try:
                project = create_project(dialog.textValue())
            except Exception as error:
                safe_dialog(self, error)
                if error_code(error) in ('PROJECT_NAME', 'PROJECT_NAME_TAKEN'):
                    continue
                return
            self.tabs.setCurrentWidget(self.projects_page)
            self.refresh_projects([project['id']])
            self.state.setText('Utworzono projekt „'+project['name']+'”. Wybierz „Przejdź do transkrypcji”, aby dodać nagrania.')
            return

    def change_project_name(self):
        items = self.selected_project_items()
        role = C.Qt.ItemDataRole.UserRole
        if (len(items) != 1 or items[0].data(0, role)[0] is not None
                or self.processing or self.probing or self.project_mutation):
            return
        project_id = items[0].data(0, role+1)
        try:
            old_name = read_project(project_id)['name']
        except Exception as error:
            safe_dialog(self, error)
            return
        dialog = self.project_name_dialog('Zmień nazwę projektu', 'Zapisz nazwę', old_name)
        while dialog.exec():
            try:
                project = rename_project(project_id, dialog.textValue(), expected_name=old_name)
            except Exception as error:
                safe_dialog(self, error)
                if error_code(error) in ('PROJECT_NAME', 'PROJECT_NAME_TAKEN'):
                    continue
                return
            name = project['name']
            if self.active_project_id == project_id:
                self.transcription_context.setText('Projekt — '+name)
            self.refresh_projects([project_id])
            self.state.setText('Zapisano nazwę projektu „'+name+'”.')
            return

    def selected_project_id(self):
        items = self.selected_project_items()
        return items[0].data(0,C.Qt.ItemDataRole.UserRole+1) if len(items)==1 else None

    def open_transcription(self):
        project_id = self.selected_project_id()
        if not project_id or self.processing or self.probing or self.project_mutation:
            return
        try:
            project = read_project(project_id)
            if (self.review_run and project_id != self.active_project_id
                    and self.project_runs.get(project_key(self.review_run)) != project_id
                    and not self.clear_project_view(self.review_run)):
                return
            self.load_request += 1
            self.loading_review = None
            self.show_recordings(project)
        except Exception as error:
            safe_dialog(self, error)
            return
        self.state.setText('Otwarto projekt „'+project['name']+'”.')
        self.tabs.setCurrentWidget(self.transcription_page)

    def show_recordings(self, project):
        self.active_project_id = project['id']
        self.update_workflow()
        self.transcription_context.setText('Projekt — '+project['name'])
        role = C.Qt.ItemDataRole.UserRole
        current = self.files.currentItem()
        selected = current.data(role)['row_id'] if current else None
        history = latest_recordings(project['id'], saved_queues())
        with C.QSignalBlocker(self.files):
            self.files.clear()
            for source in project['recordings']:
                attempt = history.get(source['row_id'],{})
                row = W.QListWidgetItem()
                row.setData(role,source)
                row.setData(role+1,attempt.get('run'))
                row.setData(role+2,attempt.get('review_run'))
                self.set_recording_status(row, attempt.get('status'),
                                          attempt.get('error_code') or attempt.get('warning_code', ''),
                                          attempt.get('stage',''))
                self.files.addItem(row)
                if source['row_id']==selected:self.files.setCurrentItem(row)
        self.restore_queue()
        self.update_transcription_availability()

    def queued_result(self):
        items = self.files.selectedItems()
        if len(items)==1 and not self.project_mutation:
            return items[0].data(C.Qt.ItemDataRole.UserRole+2)

    def update_queue_review(self):
        role = C.Qt.ItemDataRole.UserRole
        items = self.files.selectedItems()
        available = bool(self.active_project_id and not (self.processing or self.probing or self.project_mutation))
        self.to_control.setVisible(bool(self.queued_result()))
        self.remove_recordings.setEnabled(available and bool(items) and all(item.data(role+3)!='paused' for item in items))
        status = items[0].data(role+3) if len(items)==1 else None
        self.change_track.setEnabled(available and len(items)==1 and status!='paused')
        self.retry_recording.setEnabled(available and self.asr_ready and status in ('failed','partial','cancelled','completed'))
        detail = items[0].data(role+4) if len(items)==1 else ''
        self.recording_feedback.setText(detail or '')
        self.recording_feedback.setVisible(bool(detail))

    def set_recording_status(self, item, status, code='', stage=''):
        role = C.Qt.ItemDataRole.UserRole
        source = item.data(role)
        name = Path(source['path']).name
        suffix = 'Nie rozpoznano mowy' if code=='NO_SPEECH' else RECORDING_STATUS.get(status, RECORDING_STATUS['queued'])
        item.setText(f'{name} · {suffix}')
        detail = ''
        if code and code not in ('PAUSED','CANCELLED'):
            operation = STAGE_NAMES.get(stage)
            message = MESSAGES.get(code, MESSAGES['STAGE'])
            detail = f'{name} — {operation}. {message}' if operation else f'{name} — {message}'
        item.setToolTip(source['path']+('\n'+detail if detail else ''))
        item.setData(role+3,status)
        item.setData(role+4,detail)

    def new_sources(self):
        role=C.Qt.ItemDataRole.UserRole
        return [self.files.item(row).data(role) for row in range(self.files.count())
                if self.files.item(row).data(role+3) is None]

    def remove_sources(self):
        if not self.active_project_id or self.processing or self.probing:
            return
        role = C.Qt.ItemDataRole.UserRole
        rows = [item.data(role)['row_id'] for item in self.files.selectedItems() if item.data(role+3)!='paused']
        if not rows:
            return
        try:
            project = edit_recordings(self.active_project_id, remove=rows)
        except Exception as error:
            safe_dialog(self,error)
            return
        self.show_recordings(project)
        self.refresh_projects()

    def open_queued_review(self):
        path = self.queued_result()
        if path:
            self.load_project(path)

    def open_controlled_export(self):
        if self.review_run and self.editor.state and self.editor.flush():
            project_id = self.project_runs.get(project_key(self.review_run))
            self.choose_export_project(('named',project_id) if project_id else ('run',self.review_run))
            self.tabs.setCurrentWidget(self.export_page)

    def select_audio_stream(self,path,streams,selected=None):
        if len(streams)==1:
            return streams[0]
        labels=[f"Ścieżka {s['index']} · {s['codec']} · kanały {s['channels']}" for s in streams]
        initial=next((i for i,stream in enumerate(streams) if stream['index']==selected),0)
        choice,ok=W.QInputDialog.getItem(self,'Wybierz ścieżkę dźwiękową',Path(path).name,labels,initial,False)
        return streams[labels.index(choice)] if ok else None

    def change_recording_track(self):
        items=self.files.selectedItems()
        if len(items)!=1 or not self.change_track.isEnabled():
            return
        from .audio import probe
        project_id=self.active_project_id
        row=items[0].data(C.Qt.ItemDataRole.UserRole)
        self.probing=True
        self.update_actions()

        def finish():
            self.probing=False
            self.update_actions()

        def done(streams):
            try:
                if not streams:raise AppError('NO_AUDIO_TRACK')
                selected=self.select_audio_stream(row['path'],streams,row.get('stream'))
                if selected:
                    project=edit_recordings(project_id,stream_update=(row['row_id'],selected))
                    self.show_recordings(project)
                    self.state.setText('Zapisano wybór ścieżki dźwiękowej.')
            except Exception as error:safe_dialog(self,error)
            finally:finish()

        def failed(code):
            finish()
            safe_dialog(self,AppError(code))

        self.task(lambda:probe(row['path']),done,'Odczytywanie ścieżek dźwiękowych…',failed)

    def add_paths(self,paths):
        project_id = self.active_project_id
        if not paths or not project_id or self.probing or self.processing or self.project_mutation:
            return
        self.probing=True
        self.update_actions()
        self.update_transcription_availability()
        self.progress.setRange(0,0)
        self.progress.show()

        def work():
            from .audio import probe
            rows=[]
            for path in paths:
                try:rows.append((path,probe(path),None))
                except Exception as error:rows.append((path,None,error_code(error,'AUDIO')))
            return rows

        def finish():
            self.probing=False
            self.progress.hide()
            self.progress.setRange(0,100)
            self.update_actions()
            self.update_transcription_availability()

        def done(rows):
            recordings=[]
            errors=[]
            for path,streams,error in rows:
                name = Path(path).name
                if error or not streams:
                    errors.append(name+' — '+MESSAGES.get(error or 'NO_AUDIO_TRACK', MESSAGES['AUDIO']))
                    continue
                stream=self.select_audio_stream(path,streams)
                if stream:
                    recordings.append(dict(path=str(Path(path).resolve()), stream=stream['index'], channels=stream['channels']))
            try:
                if recordings:
                    project = edit_recordings(project_id, add=recordings)
                    self.show_recordings(project)
                    self.refresh_projects()
            except Exception as error:
                finish()
                safe_dialog(self,error)
                return
            finish()
            if errors:
                dialog=W.QMessageBox(self)
                dialog.setWindowTitle('Nie udało się dodać wszystkich nagrań')
                dialog.setIcon(W.QMessageBox.Icon.Warning)
                dialog.setTextFormat(C.Qt.TextFormat.PlainText)
                dialog.setText(errors[0] if len(errors)==1 else f'Nie dodano nagrań: {len(errors)}. Sprawdź szczegóły.')
                dialog.setDetailedText('\n'.join(errors))
                dialog.exec()
            if recordings:
                self.state.setText(f'Dodano nagrania: {len(recordings)}. Sprawdź ustawienia i rozpocznij transkrypcję.')

        def failed(code):
            finish()
            safe_dialog(self,AppError(code))

        self.task(work,done,'Sprawdzanie dodawanych nagrań…',failed)

    def start_jobs(self):
        self.start_recordings(self.new_sources())

    def retry_selected_recording(self):
        items = self.files.selectedItems()
        if len(items)==1 and self.retry_recording.isEnabled():
            self.start_recordings([items[0].data(C.Qt.ItemDataRole.UserRole)])

    def start_recordings(self,sources):
        if not sources or not self.active_project_id or not self.asr_ready or self.processing or self.probing or self.project_mutation:
            return
        self.queue_error=''
        configuration = self.configuration()
        glossary_path=self.glossary.text().strip() if self.glossary.isEnabled() else ''
        configuration['glossary_selected']=bool(glossary_path)
        self.state.setText('Sprawdzanie gotowości do transkrypcji…')
        self.launch_thread(JobThread(sources,self.output.text().strip(),configuration,
                                     parent=self,project_id=self.active_project_id,
                                     glossary_path=glossary_path))

    def set_busy(self,busy):
        self.processing=busy
        self.inputs.setEnabled(not busy)
        self.update_transcription_availability()
        has_worker=busy and self.thread is not None
        self.cancel.setEnabled(has_worker);self.progress.setRange(0,0 if busy else 100);self.progress.setVisible(busy);self.update_actions()
        self.pause_button.setEnabled(has_worker or (not busy and bool(self.paused_queue)))
        self.pause_button.setText('Wstrzymaj transkrypcję' if busy else 'Wznów transkrypcję' if self.paused_queue else 'Wstrzymaj transkrypcję')
    def project_pending(self):
        return [row for row in pending() if row[2]['data'].get('project_id')==self.active_project_id]

    def restore_queue(self):
        rows=self.project_pending()
        self.paused_queue=rows[0][1] if rows else None
        self.pause_button.setText('Wznów transkrypcję' if rows else 'Wstrzymaj transkrypcję')
        self.pause_button.setEnabled(bool(rows))
        if rows:
            text='Transkrypcję wstrzymano. Możesz ją wznowić.' if rows[0][2]['data']['status']=='paused' else 'Transkrypcję przerwano. Możesz wznowić ją od zapisanego miejsca.'
            self.state.setText(text)
    def toggle_pause(self):
        if self.thread and self.thread.isRunning():
            try:self.thread.pause()
            except Exception as e:safe_dialog(self,e);self.close_after_pause=False;return
            self.pause_button.setText('Zapisywanie postępu…');self.pause_button.setEnabled(False)
            self.state.setText('Program zapisze postęp po przetworzeniu bieżącego fragmentu.');return
        if self.processing or self.probing or self.project_mutation:return
        rows=self.project_pending()
        if not rows:
            self.restore_queue();return
        selected=rows[0][1]
        if len(rows)>1:
            choices={}
            for timestamp,path,queue in rows:
                first=queue['data'].get('jobs',[{}])
                first=first[0] if first else {}
                name=Path(first.get('source') or first.get('run') or path).name
                when=datetime.fromtimestamp(timestamp).strftime('%Y-%m-%d %H:%M')
                state='wstrzymana' if queue['data']['status']=='paused' else 'przerwana'
                suffix=' · inna kompilacja' if queue['data'].get('build')!=BUILD else ''
                choices[f'{when} · {name} · {state}{suffix} · {Path(path).stem}']=path
            option,ok=W.QInputDialog.getItem(self,'Wznowienie transkrypcji','Wybierz transkrypcję do wznowienia.',list(choices),0,False)
            if not ok:return
            selected=choices[option]
        self.resume_queue(selected)
    def resume_queue(self,path):
        from .queue_state import RESUMABLE,load
        from .core import RETIRED_ASR
        try:
            with job_lock(Path(path).with_suffix('.lock')):
                queue=load(path)
                data=queue['data'];cfg=data['configuration']
                if data.get('status') not in RESUMABLE:raise AppError('STATE')
                retired=cfg.get('model_selection',{}).get('asr')==RETIRED_ASR
                previous_build=data.get('build')!=BUILD or data.get('prepared') is False or cfg.get('memory_enabled')
                sources=[]
                if retired or previous_build:
                    for job in data['jobs']:
                        if job['status']=='completed':continue
                        source,stream=job.get('source'),job.get('audio_stream')
                        if not source and job.get('run'):
                            _,old=project_snapshot(job['run'])
                            source,stream=old['source_path'],old.get('audio_stream')
                        if source:sources.append(dict(path=source,stream=stream,row_id=job.get('row_id','')))
            project_id=data.get('project_id')
            if project_id and self.active_project_id!=project_id:
                self.show_recordings(read_project(project_id))
                self.tabs.setCurrentWidget(self.transcription_page)
            if retired or previous_build:
                if not sources:raise AppError('STATE')
                if retired:
                    self.restart_retired_asr(cfg,sources,data['output'],project_id=project_id,
                                             restarts_queue=queue['run_id'])
                else:
                    self.restart_old_queue(cfg,sources,data['output'],project_id=project_id,
                                            restarts_queue=queue['run_id'])
                return
        except Exception as error:
            safe_dialog(self,error)
            self.restore_queue()
            return
        self.queue_error=''
        self.launch_thread(JobThread([],None,{},parent=self,queue_path=path))
        self.state.setText('Wznawianie zapisanej kolejki…')

    def restart_old_queue(self, config, sources, output, project_id=None, restarts_queue=None):
        decision=W.QMessageBox.question(self,'Ponowić transkrypcję?',
            'Poprzednia próba pochodzi z innej kompilacji lub zatrzymała się podczas przygotowania. '
            'Czy rozpocząć nową próbę dla nagrań bez ukończonego wyniku?')
        if decision!=W.QMessageBox.StandardButton.Yes:return
        self.restart_recordings(config,sources,output,project_id,restarts_queue)

    def restart_recordings(self, config, sources, output, project_id, restarts_queue):
        if not project_id:
            name='Ponowiona kolejka — '+Path(sources[0]['path']).stem[:90]
            project=create_project(name)
            project=edit_recordings(project['id'],add=(
                dict(path=row['path'],stream=row.get('stream')) for row in sources))
            project_id=project['id']
            sources=project['recordings']
            self.show_recordings(project)
            self.refresh_projects([project_id])
            self.tabs.setCurrentWidget(self.transcription_page)
        elif any(not row.get('row_id') for row in sources):
            project=read_project(project_id)
            bindings={(row['path'],row.get('stream')):row for row in project['recordings']}
            missing=[dict(path=row['path'],stream=row.get('stream')) for row in sources
                     if not row.get('row_id') and (row['path'],row.get('stream')) not in bindings]
            if missing:
                project=edit_recordings(project_id,add=missing)
                bindings={(row['path'],row.get('stream')):row for row in project['recordings']}
            sources=[row if row.get('row_id') else bindings[(row['path'],row.get('stream'))] for row in sources]
            self.show_recordings(project)
            self.tabs.setCurrentWidget(self.transcription_page)
        config={key:value for key,value in config.items() if key not in (
            'memory_enabled','memory_snapshot','source_path','source_sha256','recording_id','run_id',
            'audio_stream','application','build','models','protocol_version')}
        self.queue_error=''
        self.launch_thread(JobThread(sources,output,config,parent=self,project_id=project_id,
                                     restarts_queue=restarts_queue))

    def restart_retired_asr(self, config, sources, output, project_id=None, restarts_queue=None):
        from .asr_backends import validate_asr_options
        from .core import model_registry,model_selection,job_models,settings
        from .models import status
        hardware=settings().get('hardware_profile',config['hardware_profile'])
        registry=model_registry()['models']
        preferred=model_selection(hardware)
        choices={model['label']:key for key,model in registry.items() if model['role']=='asr'}
        label,accepted=W.QInputDialog.getItem(self,'Wycofany model Parakeet',
            'Wybierz model do nowego zadania. Dawne wyniki, poprawki i kolejka zostaną zachowane.',
            list(choices),list(choices.values()).index(preferred['asr']),False)
        if not accepted:return
        selection=dict(preferred,asr=choices[label])
        config=dict(config,hardware_profile=hardware,model_selection=selection,self_test=False)
        if not selection['llm']:config['clean_enabled']=False
        config['model_selection']=job_models(config)
        validate_asr_options(config,registry[selection['asr']])
        if not status(hardware,selection=config['model_selection'])['ready']:
            raise AppError('MODEL_MISSING')
        self.restart_recordings(config,sources,output,project_id,restarts_queue)
    def remember(self,path):
        set_project_hidden(path,False)
        path=str(Path(path).resolve());self.recent=[path]+[p for p in self.recent if p!=path];self.recent=self.recent[:80]
        snapshot=list(self.recent);write_json(self.recent_path,snapshot)
    def open_project(self):
        if self.project_mutation:return
        path=W.QFileDialog.getExistingDirectory(self,'Wczytaj folder zapisanego wyniku')
        if path:self.load_project(path)
    def load_project(self,path, *, export=False):
        if self.project_mutation:return
        if self.editor.store and not self.editor.flush():return
        self.load_request+=1;request=self.load_request
        self.loading_review = request
        self.update_workflow()
        def read_project():
            with project_guard(path):
                manifest,_=project_snapshot(path)
                if manifest['data']['stages'].get('merge',{}).get('status')!='completed':return None
                return _review_variants(path)
        def finish():
            if request != self.load_request:
                return False
            self.loading_review = None
            self.update_workflow()
            return True
        def loaded(variants):
            if finish():
                self.loaded_project(path, variants, export=export)
        def failed(code):
            if finish():
                self.state.setText('Nie udało się otworzyć wyniku.')
                safe_dialog(self, AppError(code))
        self.task(read_project, loaded, 'Otwieranie zapisanych wyników…', failed)
    def loaded_project(self,path,variants, *, export=False):
        try:
            with project_guard(path):
                if not Path(path).is_dir():raise AppError('PROJECT_CHANGED')
                if variants is not None:
                    self.bind_loaded_project(path,variants, export=export)
                    return
                if self.review_run and not self.clear_project_view(self.review_run):return
                self.last_run=str(path);self.remember(path)
                self.tabs.setCurrentWidget(self.projects_page);self.refresh_projects([str(path)])
                self.state.setText('Otwarto nieukończony wynik. Kontrola będzie dostępna po przypisaniu wypowiedzi.')
        except Exception as e:safe_dialog(self,e)
    def bind_loaded_project(self,path,variants, *, export=False):
        if self.editor.store and not self.editor.release():return
        self.set_last_document(None)
        self.review_run=str(path);self.last_run=str(path);self.variants=variants;self.remember(path)
        self.variant.blockSignals(True);self.variant.clear()
        for key,data in variants.items():self.variant.addItem(data['profile_label'],key)
        self.variant.blockSignals(False)
        self.change_variant()
        if self.review_ready():
            if export:
                self.open_controlled_export()
            else:
                self.tabs.setCurrentWidget(self.control_page)
            self.refresh_projects([str(path)])
            if not self.processing:
                self.state.setText('Otwarto wynik do eksportu.' if export else 'Otwarto wynik w Kontroli.')
    def change_variant(self):
        key=self.variant.currentData()
        if key not in self.variants:return
        if self.editor.store and not self.editor.flush():
            self.restore_variant_selection();return
        try:
            data=self.variants[key]
            if self.editor.store and self.editor.store.path.parent==Path(self.review_run)/'manual_review'/storage_key(data):return
            try:
                store=ReviewStore(self.review_run,data)
            except ReviewHistoryConflict as conflict:
                choices={f'Rewizja {revision} · {identity}':identity for identity,revision in conflict.choices}
                selected,ok=W.QInputDialog.getItem(self,'Zachowane poprawki',
                    'Wybierz zgodny zapis do otwarcia. Wszystkie wcześniejsze zapisy pozostaną w projekcie.',
                    list(choices),0,False)
                if not ok:
                    self.restore_variant_selection()
                    return
                store=ReviewStore(self.review_run,data,legacy_choice=choices[selected])
            try:
                if not self.editor.bind(data,store):
                    self.restore_variant_selection();return
            except Exception:
                if self.editor.store is store:self.editor.clear_project()
                else:store.close()
                raise
            self.set_last_document(None)
            self.update_scope(scope(self.editor.state,data=data)['label'])
        except Exception as e:
            self.restore_variant_selection()
            safe_dialog(self,e)
    def restore_variant_selection(self):
        active=self.editor.data['profile'] if self.editor.store else None
        with C.QSignalBlocker(self.variant):self.variant.setCurrentIndex(self.variant.findData(active) if active else -1)
        if active is None:
            self.set_last_document(None)
            self.editor.clear_project();self.update_scope('')
    def open_review(self):
        if self.last_run:self.load_project(self.last_run)

    def open_project_export(self):
        if not self.project_to_export.isEnabled():
            return
        path = self.last_run
        project_id = self.selected_project_id()
        if path and self.project_to_control.isEnabled():
            if (self.loading_review is None and self.review_ready()
                    and project_key(path) == project_key(self.review_run)):
                self.open_controlled_export()
            else:
                self.load_project(path, export=True)
            return
        if not self.clear_project_view(self.review_run):
            return
        self.choose_export_project(('named', project_id) if project_id else ('run', path))
        self.tabs.setCurrentWidget(self.export_page)
    def selected_project_items(self):
        return [item for item in self.projects.selectedItems() if item.data(0,C.Qt.ItemDataRole.UserRole)]
    def selected_project_paths(self):
        role=C.Qt.ItemDataRole.UserRole
        return [item.data(0,role)[0] for item in self.selected_project_items() if item.data(0,role)[0]]

    def project_item_key(self, item):
        role=C.Qt.ItemDataRole.UserRole
        path=item.data(0,role)[0]
        return project_key(path) if path else item.data(0,role+1)

    def remove_project_rows(self,paths,clear_selection=False):
        removed={project_key(path) for path in paths}
        remaining=[self.project_item_key(item) for item in self.selected_project_items()
                   if self.project_item_key(item) not in removed]
        self.refresh_projects([] if clear_selection else remaining)

    def refresh_projects(self,select_paths=None):
        paths=list(self.recent)
        self.projects_request+=1
        request=self.projects_request

        def work():
            hidden=hidden_projects()
            named=list_projects()
            project_by_run={}
            known_paths={project_key(path) for path in paths}
            for _,queue in saved_queues():
                owner=queue['data'].get('project_id')
                for job in queue['data']['jobs']:
                    path=job.get('run')
                    if not isinstance(path,str):continue
                    key=project_key(path)
                    if owner:project_by_run[key]=owner
                    if key not in known_paths:
                        paths.append(path)
                        known_paths.add(key)
            rows=[]
            for path in paths:
                key=project_key(path)
                if key in hidden:continue
                try:
                    m=read_json(Path(path)/'manifest.json');d=m['data'];cfg=d['configuration'];stages=d['stages']
                    status=RECORDING_STATUS.get(d['status'],'Nieznany stan')
                    if d['status']=='running' and path!=self.active_run:status='Przetwarzanie rozpoczęte'
                    controls={}
                    for saved in (Path(path)/'manual_review').glob('*/current.json'):
                        try:
                            state=read_json(saved)
                            if state.get('kind')=='manual_review_separate_revision' and saved.parent.name in (
                                    state.get('fingerprint'),storage_key(dict(state,run_id=m['run_id']))):
                                profile=state.get('profile','');stamp=state.get('saved_at','')
                                if profile not in controls or stamp>controls[profile][0]:controls[profile]=(stamp,scope(state))
                        except (OSError,ValueError,KeyError,TypeError,AppError):
                            continue
                    control=' · '.join(f"{name}: {info['checked']}/{info['total']}" for name,(_,info) in controls.items())
                    rows.append((path,Path(cfg['source_path']).name,status,
                                 stages.get('merge',{}).get('status')=='completed',control,m.get('created_at','')))
                except (OSError,ValueError,KeyError,TypeError,AppError):
                    try:status='Nie znaleziono folderu wyników' if project_missing(path) else 'Nie można odczytać wyniku'
                    except AppError:status='Brak dostępu do folderu wyników'
                    rows.append((path,Path(path).name,status,False,'',''))
            return named,rows,project_by_run

        def done(result):
            if request!=self.projects_request:return
            named,rows,self.project_runs=result
            role=C.Qt.ItemDataRole.UserRole
            selected={self.project_item_key(item) for item in self.selected_project_items()} if select_paths is None else {
                path if path.startswith('project_') else project_key(path) for path in select_paths}
            current=self.projects.currentItem()
            current_key=self.project_item_key(current) if current and select_paths is None else None
            expanded={self.project_item_key(self.projects.topLevelItem(i))
                      for i in range(self.projects.topLevelItemCount()) if self.projects.topLevelItem(i).isExpanded()}
            scroll=self.projects.verticalScrollBar().value()
            focus=None
            parents={}
            export_choices=[]
            with C.QSignalBlocker(self.projects):
                self.projects.clear()
                for project in named:
                    project_id=project['id']
                    item=W.QTreeWidgetItem([project['name'],f"Nagrania: {len(project['recordings'])}",''])
                    item.setData(0,role,(None,False));item.setData(0,role+1,project_id)
                    self.projects.addTopLevelItem(item)
                    parents[project_id]=item
                    export_choices.append((project['name'],('named',project_id)))
                    if project_id in selected:
                        item.setSelected(True)
                        if focus is None:focus=item
                    if project_id==current_key:focus=item
                for path,name,status,ready,control,stamp in rows:
                    key=project_key(path)
                    owner=self.project_runs.get(key)
                    parent=parents.get(owner)
                    review=scope(self.editor.state,data=self.editor.data)['label'] if path==self.review_run and self.editor.state else control or ('Dostępna' if ready else '')
                    if parent and stamp:
                        try:when=datetime.fromisoformat(stamp).astimezone().strftime('%d.%m.%Y %H:%M:%S')
                        except ValueError:when=''
                        if when:name+=' · '+when
                    item=W.QTreeWidgetItem([name,status,review])
                    item.setData(0,role,(path,ready));item.setToolTip(0,path)
                    if parent:
                        item.setData(0,role+1,owner)
                        parent.addChild(item)
                    else:
                        self.projects.addTopLevelItem(item)
                        export_choices.append((name,('run',path)))
                    if key in selected:
                        item.setSelected(True)
                        if parent:parent.setExpanded(True)
                        if focus is None:focus=item
                    if key==current_key:focus=item
                for project_id in expanded & parents.keys():
                    parents[project_id].setExpanded(True)
                if focus:self.projects.setCurrentItem(focus,0,C.QItemSelectionModel.SelectionFlag.NoUpdate)
                self.projects.verticalScrollBar().setValue(scroll)
            self.empty_projects.setVisible(not bool(named or rows))
            self.refresh_export_choices(export_choices)
            if select_paths is None:self.update_actions()
            else:self.select_project()
        self.task(work,done)

    def select_project(self,*args):
        self.update_actions()
        project_id=self.selected_project_id()
        if project_id or self.last_run:
            self.choose_export_project(('named',project_id) if project_id else ('run',self.last_run))

    def update_actions(self):
        if not hasattr(self,'remove_project_button'):return
        items=self.selected_project_items();count=len(items);item=items[0] if count==1 else None
        self.last_run=item.data(0,C.Qt.ItemDataRole.UserRole)[0] if item else None
        ready=bool(item and item.data(0,C.Qt.ItemDataRole.UserRole)[1]) and not self.project_mutation
        busy=self.processing or self.probing or self.project_mutation
        project_id=self.selected_project_id()
        self.new_project_button.setEnabled(not busy)
        self.to_transcription.setEnabled(bool(project_id) and not busy)
        self.project_to_control.setEnabled(ready)
        self.project_to_export.setEnabled(not self.project_mutation and
                                          (ready or (bool(project_id or self.last_run) and not self.processing)))
        self.load_result_button.setEnabled(not self.project_mutation)
        self.open_button.setEnabled(bool(self.last_run))
        self.resume_button.setEnabled(bool(self.last_run) and not busy)
        self.rename_project_button.setEnabled(bool(project_id) and self.last_run is None and not busy)
        self.remove_project_button.setEnabled(bool(count) and len(self.selected_project_paths())==count and not busy)
        self.remove_project_button.setText(f'Usuń ({count})…' if count>1 else 'Usuń…')
        self.selection_label.setText(f'Zaznaczono: {count}' if count else 'Wybierz projekt lub rozwiń go i wybierz wynik.')
        if hasattr(self,'data_project'):
            self.update_data_export()
        if hasattr(self,'recording_feedback'):self.update_transcription_availability()
    def clear_project_view(self,path):
        if self.review_run and project_key(self.review_run)==project_key(path):
            if not self.editor.clear_project():return False
            self.review_run=None;self.variants={};self.variant.blockSignals(True);self.variant.clear();self.variant.blockSignals(False)
            self.set_last_document(None);self.update_scope('')
        self.load_request+=1
        self.loading_review = None
        self.update_workflow()
        return True
    def hide_project(self):
        paths=self.selected_project_paths()
        if not paths or self.processing or self.project_mutation:return
        if self.review_run and project_key(self.review_run) in {project_key(p) for p in paths} and self.editor.store and not self.editor.flush():return
        try:set_projects_hidden(paths,True)
        except Exception as e:safe_dialog(self,e);return
        for path in paths:self.clear_project_view(path)
        self.remove_project_rows(paths,clear_selection=True)
        self.state.setText(f'Usunięto z listy projektów: {len(paths)}. Pliki pozostają na dysku. Aby przywrócić wpis, wybierz „Wczytaj folder zapisanego wyniku…”.')
    def project_mutation_finished(self):
        self.project_mutation=False;self.control_page.setEnabled(True);self.export_page.setEnabled(True);self.update_actions()
    def trash_project(self):
        paths=self.selected_project_paths()
        if not paths or self.processing or self.project_mutation:return
        if self.tasks:
            self.state.setText('Trwa odczyt lub zapis. Zaczekaj na zakończenie operacji i ponów przeniesienie do Kosza.');return
        if self.editor.store and not self.editor.flush():return
        self.project_mutation=True;self.control_page.setEnabled(False);self.export_page.setEnabled(False);self.update_actions()
        def failed(code):
            self.project_mutation_finished();self.refresh_projects();safe_dialog(self,AppError(code))
        def work():
            plans=[];missing=[];errors=[]
            for path in paths:
                try:plans.append(recycle_plan(path))
                except AppError as error:
                    if error.code=='PROJECT_MISSING':missing.append(path)
                    else:errors.append((path,error.code))
            return plans,missing,errors
        def prepared(result):
            plans,missing,errors=result
            if errors and not plans and not missing:
                self.project_mutation_finished();self.project_errors('Nie przeniesiono żadnego projektu',errors);return
            if not plans:self.execute_project_trash([],missing,errors)
            else:self.confirm_project_trash(plans,missing,errors)
        self.task(work,prepared,'Sprawdzanie zaznaczonych projektów…',failed)
    def project_errors(self,title,errors):
        dialog=W.QMessageBox(self);dialog.setWindowTitle(title);dialog.setIcon(W.QMessageBox.Icon.Warning);dialog.setTextFormat(C.Qt.TextFormat.PlainText)
        dialog.setText(title+'. Pozostałe foldery i pliki są zachowane.')
        details='\n\n'.join(path+'\n'+MESSAGES.get(code,MESSAGES['STAGE']) for path,code in errors)
        dialog.setInformativeText(details if len(errors)==1 else f'Projektów wymagających sprawdzenia: {len(errors)}. Pełna lista jest w szczegółach.');dialog.setDetailedText(details);dialog.exec()
    def confirm_project_trash(self,plans,missing=None,skipped=None):
        if isinstance(plans,dict):plans=[plans]
        missing=list(missing or []);skipped=list(skipped or [])
        dialog=W.QMessageBox(self);dialog.setWindowTitle('Usunąć zaznaczone projekty?');dialog.setIcon(W.QMessageBox.Icon.Warning if plans else W.QMessageBox.Icon.Information);dialog.setTextFormat(C.Qt.TextFormat.PlainText)
        paths=[plan['path'] for plan in plans]
        text=(f'Do Kosza trafią foldery projektów: {len(plans)}, wraz z wynikami, eksportami i poprawkami.\n\n'+'\n\n'.join(paths[:3])) if paths else 'Nie znaleziono folderów wyników w zapisanych lokalizacjach. Możesz usunąć ich wpisy z listy.'
        if missing:text+=f'\n\nNieaktualne wpisy: {len(missing)}. Zostaną usunięte tylko z listy. Jeżeli foldery przeniesiono gdzie indziej, pozostaną w nowych lokalizacjach.'
        if skipped:text+=f'\n\nNie można usunąć {len(skipped)} lokalizacji. Te wpisy i foldery pozostaną zachowane; przyczyny są w szczegółach.'
        dialog.setText(text)
        details=('FOLDERY DO KOSZA\n'+'\n'.join(paths) if paths else '')+('\n\nBRAK FOLDERÓW — USUNIĘCIE WPISÓW Z LISTY\n'+'\n'.join(missing) if missing else '')
        if skipped:details+='\n\nPOMINIĘTE LOKALIZACJE\n'+'\n\n'.join(path+'\n'+MESSAGES.get(code,MESSAGES['STAGE']) for path,code in skipped)
        if len(paths)+len(missing)>1 or skipped:dialog.setDetailedText(details)
        dialog.setInformativeText(f"Plików do Kosza: {sum(p['files'] for p in plans)} · rozmiar: {sum(p['bytes'] for p in plans)/1048576:.1f} MB\n\nŹródłowe nagrania poza folderami projektów pozostaną na miejscu. Przeniesione foldery można przywrócić z Kosza Windows." if paths else 'Możesz też anulować i otworzyć projekt w jego nowej lokalizacji.')
        confirm=dialog.addButton('Przenieś do Kosza' if paths else 'Usuń wpisy z listy',W.QMessageBox.ButtonRole.DestructiveRole);cancel=dialog.addButton('Anuluj',W.QMessageBox.ButtonRole.RejectRole);dialog.setDefaultButton(cancel);dialog.setEscapeButton(cancel)
        dialog.exec()
        if dialog.clickedButton()!=confirm:self.project_mutation_finished();self.state.setText('Anulowano. Projekt pozostaje na miejscu.');return
        self.execute_project_trash(plans,missing,skipped)
    def execute_project_trash(self,plans,missing=None,skipped=None):
        if isinstance(plans,dict):plans=[plans]
        missing=list(missing or []);skipped=list(skipped or [])
        for path in [p['path'] for p in plans]+missing:
            if not self.clear_project_view(path):self.project_mutation_finished();return
        def work():
            moved=[];stale=[];errors=list(skipped)
            for plan in plans:
                try:recycle_project(plan);moved.append(plan['path'])
                except AppError as error:errors.append((plan['path'],error.code))
                except Exception:errors.append((plan['path'],'PROJECT_TRASH'))
            for path in missing:
                try:
                    if project_missing(path):stale.append(path)
                    else:errors.append((path,'PROJECT_CHANGED'))
                except AppError as error:errors.append((path,error.code))
            try:set_projects_hidden(moved+stale,True);hidden=True
            except Exception:hidden=False
            if not hidden:
                errors.extend((path,'PERMISSION') for path in stale);stale=[]
            return dict(moved=moved,stale=stale,errors=errors,hidden=hidden)
        def done(result):
            self.remove_project_rows(result['moved']+result['stale']);self.project_mutation_finished()
            if not result['hidden']:self.refresh_projects()
            self.state.setText(f"Do Kosza: {len(result['moved'])} folderów. Usunięto nieaktualnych wpisów: {len(result['stale'])}."+(' Nie udało się odświeżyć listy. Nieaktualne wpisy możesz usunąć osobno.' if not result['hidden'] else ''))
            if result['errors']:self.project_errors('Nie ukończono wszystkich operacji',result['errors'])
        def failed(code):
            self.project_mutation_finished();self.refresh_projects();safe_dialog(self,AppError(code))
        self.task(work,done,'Przenoszenie projektu do Kosza…',failed)
    def on_created(self,path,row_id):
        self.active_run=path
        self.remember(path)
        self.refresh_projects()
        role=C.Qt.ItemDataRole.UserRole
        for index in range(self.files.count()):
            item=self.files.item(index)
            if row_id and item.data(role)['row_id']==row_id:
                self.set_recording_status(item,'running')
                item.setData(role+1,path)
                break
        self.update_queue_review()

    def on_entry_changed(self,row_id,status,code,stage):
        role=C.Qt.ItemDataRole.UserRole
        for index in range(self.files.count()):
            item=self.files.item(index)
            if not row_id or item.data(role)['row_id']!=row_id:continue
            self.set_recording_status(item,status,code,stage)
            if (status=='failed' or code=='NO_SPEECH') and code:
                self.queue_error=item.data(role+4)
                if not self.files.selectedItems():self.files.setCurrentItem(item)
            self.update_queue_review()
            return
        if code and status=='failed':
            self.on_failure(code)

    def on_failure(self,code):
        self.queue_error=MESSAGES.get(code,MESSAGES['STAGE'])
        self.state.setText(self.queue_error)

    def on_event(self,event):
        super().on_event(event)
        code=event.get('code');stage=STAGE_NAMES.get(event.get('stage'),event.get('stage',''))
        if code in ('stage_started','cached','progress','stage_complete') and self.pause_button.isEnabled():
            self.stage_status=stage+(' · odczytano zapisany wynik' if code=='cached' else '')
            self.state.setText(self.stage_status)
            self.progress.setFormat('Postęp etapu %p%')

    def on_finished(self,path,status,available):
        self.active_run=None
        role=C.Qt.ItemDataRole.UserRole
        for index in range(self.files.count()):
            item=self.files.item(index)
            if item.data(role+1)==path:
                if available:item.setData(role+2,path)
                self.set_recording_status(item,status)
                break
        self.update_queue_review()
        self.refresh_projects()

    def finished(self):
        thread=self.thread
        self.thread=None
        paused=thread is not None and thread.paused and thread.outcome=='paused'
        self.paused_queue=thread.queue_path if paused else None
        self.set_busy(False);self.active_run=None;self.refresh_projects()
        if self.active_project_id:
            try:self.show_recordings(read_project(self.active_project_id))
            except (AppError,OSError) as error:safe_dialog(self,error)
        else:self.restore_queue()
        if paused:
            self.state.setText(MESSAGES['PAUSED'])
        elif self.queue_error:
            self.state.setText(self.queue_error)
        elif thread and thread.outcome=='completed':
            self.state.setText('Zakończono transkrypcję. Wyniki znajdziesz w karcie „Projekty”.')
        elif thread and thread.outcome=='cancelled':
            self.state.setText('Anulowano transkrypcję. Sprawdź zapisane wyniki w karcie „Projekty”.')
        else:
            self.state.setText('Nie ukończono wszystkich nagrań. Wybierz nagranie, aby zobaczyć szczegóły.')
        if thread:thread.deleteLater()
        if paused and self.close_after_pause:self.timer.stop();C.QTimer.singleShot(0,self.close_when_ready)
        else:self.close_after_pause=False
    def close_when_ready(self):
        if self.tasks:C.QTimer.singleShot(100,self.close_when_ready);return
        self.close_after_pause=False;self.close()
    def resume_job(self):
        if self.processing or self.project_mutation:return
        path=self.last_run
        if not path:return
        from .queue_state import pending
        for _,queue_path,q in pending():
            if any(x.get('run')==path for x in q['data']['jobs']):
                self.resume_queue(queue_path);return
        project_id=self.selected_project_id()
        self.set_busy(True)
        def resume(cfg):
            from .core import RETIRED_ASR
            output=str(Path(path).parent)
            if cfg.get('build')==BUILD and not cfg.get('memory_enabled') and cfg.get('model_selection',{}).get('asr')!=RETIRED_ASR:
                self.queue_error=''
                self.launch_thread(JobThread([],output,cfg,resume=path,parent=self,project_id=project_id))
                return
            self.set_busy(False)
            sources=[dict(path=cfg['source_path'],stream=cfg.get('audio_stream'))]
            try:
                if cfg.get('model_selection',{}).get('asr')==RETIRED_ASR:
                    self.restart_retired_asr(cfg,sources,output,project_id=project_id)
                else:
                    self.restart_old_queue(cfg,sources,output,project_id=project_id)
            except Exception as error:safe_dialog(self,error)
        self.task(lambda:project_snapshot(path)[1],resume,'Odczytywanie danych zapisanej próby…',
                  lambda code:(self.set_busy(False),safe_dialog(self,AppError(code))))
    def open_results(self):
        if self.last_run:open_local_path(self.last_run)

    def choose_export_project(self, choice):
        for index in range(self.data_project.count()):
            if self.data_project.itemData(index)==choice:
                self.data_project.setCurrentIndex(index)
                return

    def refresh_export_choices(self, choices):
        current=self.data_project.currentData()
        with C.QSignalBlocker(self.data_project):
            self.data_project.clear()
            for name,choice in choices:
                self.data_project.addItem(name,choice)
            self.data_project.setPlaceholderText('Wybierz projekt' if choices else 'Brak projektów do eksportu')
            self.data_project.setCurrentIndex(-1)
            if current is not None:self.choose_export_project(current)
        self.update_data_export()

    def update_data_export(self):
        self.export_data_button.setEnabled(bool(self.data_project.currentData()) and
                                           not (self.processing or self.project_mutation or self.exporting_data))
        if hasattr(self, 'regenerate'):
            self.update_workflow()

    def save_project_data(self):
        selection=self.data_project.currentData()
        if not selection or not self.export_data_button.isEnabled():
            return
        dialog=W.QFileDialog(self,'Eksportuj dane projektu')
        dialog.setAcceptMode(W.QFileDialog.AcceptMode.AcceptSave)
        dialog.setNameFilter('Archiwum ZIP (*.zip)')
        dialog.setDefaultSuffix('zip')
        dialog.selectFile('Magister-Verbatim-dane-projektu.zip')
        if not dialog.exec():
            return
        from .project_diagnostics import write_project_archive
        kind, identity=selection
        options={'project_id':identity} if kind=='named' else {'legacy_run':identity}
        path=dialog.selectedFiles()[0]
        self.exporting_data=True
        self.update_data_export()

        def finish():
            self.exporting_data=False
            self.update_data_export()

        def done(saved):
            finish()
            self.state.setText('Zapisano dane projektu — '+saved)

        def failed(code):
            finish()
            self.state.setText('Nie udało się zapisać danych projektu.')
            safe_dialog(self,AppError(code))

        self.task(lambda:write_project_archive(path,**options),done,'Zapisywanie danych projektu…',failed)

    def update_scope(self,text):
        if not hasattr(self,'export_scope'):return
        ready=self.review_ready()
        self.export_scope.setText(text)
        self.export_scope.setVisible(bool(text))
        self.control_scope.setText(text)
        self.control_scope.setVisible(bool(text))
        self.to_export.setVisible(ready)
        complete = ready and scope(self.editor.state,data=self.editor.data)['full']
        if (self.to_export.objectName() == 'primary') != complete:
            self.to_export.setObjectName('primary' if complete else 'secondary')
            self.to_export.style().unpolish(self.to_export)
            self.to_export.style().polish(self.to_export)
        self.export_document.setEnabled(ready)
        self.docx_button.setEnabled(ready and self.document_task is not self.editor.store)
        self.backup_button.setEnabled(ready)
        self.import_button.setEnabled(ready and not self.editor.store.readonly)
        self.regenerate.setEnabled(ready)
        self.update_workflow()
    def set_last_document(self,path):
        self.last_document=str(path) if path and Path(path).is_file() else None
        available=self.last_document is not None
        for button in (self.show_document,self.show_folder):
            button.setVisible(available);button.setEnabled(available)
        self.last_export_label.setText('Zapisano: '+self.last_document if available else '')
        self.last_export_label.setVisible(available)
    def export_docx(self):
        store=self.editor.store
        if not store or self.document_task is store or not self.editor.state or not self.editor.flush():return
        path,_=W.QFileDialog.getSaveFileName(self,'Zapisz dokument Word po kontroli',str(Path(self.review_run)/f"06_PO_KONTROLI_{self.editor.data['profile']}_{self.editor.state['revision']:03d}.docx"),'Dokument Word (*.docx)')
        if not path or self.editor.store is not store:return
        from .review_export import export_docx
        data=copy.deepcopy(self.editor.data);state=copy.deepcopy(self.editor.state);self.docx_button.setEnabled(False)
        self.document_task=store
        def finish():
            if self.document_task is store:self.document_task=None
            if self.editor.store is not store:return False
            self.docx_button.setEnabled(True)
            return True
        def done(path):
            if finish():
                self.set_last_document(path);self.state.setText('Zapisano dokument Word.')
        def failed(code):
            if finish():safe_dialog(self,AppError(code))
        self.task(lambda:export_docx(path,data,state),done,'Zapisywanie dokumentu Word…',failed)
    def backup(self):
        if not self.editor.state:return
        path,_=W.QFileDialog.getSaveFileName(self,'Zapisz prywatną kopię kontroli','MAGISTER_VERBATIM_kontrola.json','JSON (*.json)')
        if path:
            state=copy.deepcopy(self.editor.state);self.task(lambda:write_json(path,state),lambda _:self.state.setText('Zapisano kopię JSON: '+path),'Zapisywanie kopii…')
    def import_review(self):
        store=self.editor.store
        if not store or store.readonly or self.project_mutation:return
        path,_=W.QFileDialog.getOpenFileName(self,'Wczytaj zgodny zapis kontroli','','JSON (*.json)')
        if not path or self.editor.store is not store:return
        def loaded(value):
            if self.editor.store is not store or self.project_mutation:return
            try:
                value=validate(value,self.editor.data,portable=True)
                if W.QMessageBox.question(self,'Wczytaj kontrolę','Zastąpić bieżące poprawki zapisem JSON? Operację można cofnąć.')==W.QMessageBox.StandardButton.Yes:
                    if self.editor.store is store and not self.project_mutation:self.editor.import_state(value)
            except Exception as e:safe_dialog(self,e)
        self.task(lambda:read_json(path),loaded,'Odczytywanie zapisu kontroli…')
    def regenerate_project(self):
        path=self.review_run
        if not path:return
        answer=W.QMessageBox.question(self,'Nowa rewizja eksportów','Odtworzyć pliki z zapisanego wyniku automatycznego? Jeśli masz poprawki w starszym panelu HTML, zapisz je najpierw w pliku JSON. Bieżące poprawki możesz zapisać przez „Zapisz dokument Word…”.')
        if answer!=W.QMessageBox.StandardButton.Yes:return
        self.task(lambda:regenerate_exports(path),lambda folder:self.state.setText('Nowa rewizja: '+str(folder)),'Odtwarzanie plików z zapisanych wyników…')
    def rename_speakers(self):
        if not self.names_button.isEnabled() or not self.editor.flush():
            return
        path = self.review_run
        self.renaming_speakers = True
        self.update_workflow()
        self.task(lambda: review_inputs(path), lambda result: self.names_dialog(path, result),
                  'Odczytywanie przykładów wypowiedzi…', self.rename_failed)

    def rename_failed(self, code):
        self.renaming_speakers = False
        self.update_workflow()
        self.state.setText('Nie udało się odświeżyć nazw rozmówców.')
        safe_dialog(self, AppError(code))

    def names_dialog(self,path,result):
        if self.review_run != path or not self.review_ready():
            self.renaming_speakers = False
            self.update_workflow()
            return
        transcript,_,cfg=result
        dialog=W.QDialog(self);dialog.setWindowTitle('Nazwy rozmówców w tym nagraniu');dialog.resize(610,420)
        box=W.QVBoxLayout(dialog);fields=[]
        scroll = W.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(W.QFrame.Shape.NoFrame)
        examples_widget = W.QWidget()
        form = W.QVBoxLayout(examples_widget)
        scroll.setWidget(examples_widget)
        box.addWidget(scroll, 1)
        opened_names=list(cfg.get('speaker_names',['Rozmówca 1','Rozmówca 2']))
        speakers=transcript['data']['speakers_by_first_occurrence']
        if len(speakers) != 2:
            self.rename_failed('STATE')
            return
        for i, speaker in enumerate(speakers):
            examples = [turn['text'][:220] for turn in transcript['data']['turns'] if turn['speaker_id'] == speaker][:2]
            field = W.QLineEdit(opened_names[i])
            name = W.QLabel(f'Nazwa rozmówcy {i+1}')
            name.setBuddy(field)
            fields.append(field)
            form.addWidget(name)
            form.addWidget(field)
            form.addWidget(label('\n'.join(examples)))
        form.addStretch()
        swap=W.QPushButton('Zamień nazwy mówców');swap.clicked.connect(lambda:self.swap_names(fields));box.addWidget(swap)
        box.addWidget(label('Nazwy mówców zostaną zapisane w nowej wersji plików wyników. Dotychczasowe poprawki będą dostępne w Kontroli.'))
        buttons=W.QDialogButtonBox(W.QDialogButtonBox.StandardButton.Save|W.QDialogButtonBox.StandardButton.Cancel);buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);box.addWidget(buttons)
        save = buttons.button(W.QDialogButtonBox.StandardButton.Save)
        def update_save():
            names = [field.text().strip() for field in fields]
            save.setEnabled(all(names) and names != opened_names)
        for field in fields:
            field.textChanged.connect(update_save)
        update_save()
        if (dialog.exec() != W.QDialog.DialogCode.Accepted or self.review_run != path
                or not self.review_ready() or not self.editor.flush()):
            self.renaming_speakers = False
            self.update_workflow()
            self.state.setText('')
            return
        names = [field.text().strip() for field in fields]
        def work():
            folder = regenerate_exports(path, names, expected_names=opened_names)
            return folder, _review_variants(path)
        self.task(work, lambda result: self.speakers_renamed(path, *result),
                  'Zapisywanie nazw rozmówców…', self.rename_failed)

    def speakers_renamed(self, path, folder, variants):
        self.renaming_speakers = False
        self.update_workflow()
        if self.review_run == path and self.review_ready():
            if not self.editor.flush():
                self.state.setText('Zapisano nazwy. Zapisz poprawki i otwórz wynik ponownie, aby odświeżyć podpisy.')
                return
            profile = self.editor.data['profile']
            self.editor.refresh_speaker_labels(variants[profile])
            self.variants = variants
            self.set_last_document(None)
            self.update_scope(scope(self.editor.state, data=self.editor.data)['label'])
        self.state.setText('Zapisano nazwy rozmówców. Nowe pliki: '+str(folder))
    def save_report(self):
        path,_=W.QFileDialog.getSaveFileName(self,'Raport techniczny bez treści wywiadu','MAGISTER_VERBATIM_raport.json','JSON (*.json)')
        if not path:return
        run=self.review_run or self.last_run
        def work():
            from .pipeline import technical_report
            from .hardware import detect
            report=technical_report(run) if run else dict(application=__version__,build=BUILD,status='no_job')
            h=detect();report['hardware']={k:h[k] for k in ('os_version','architecture','cpu','cores','ram_total','gpus')};write_json(path,report)
        self.task(work,lambda _:self.state.setText('Zapisano raport: '+path),'Przygotowywanie raportu technicznego…')
    def closeEvent(self,event):
        if self.editor.store and not self.editor.flush():event.ignore();return
        if self.tasks:
            self.state.setText('Trwa zapis lub odczyt. Zaczekaj na zakończenie operacji przed zamknięciem.');event.ignore();return
        if self.thread and self.thread.isRunning():
            box=W.QMessageBox(self);box.setWindowTitle('Trwa transkrypcja');box.setText('Zapisać postęp transkrypcji przed zamknięciem programu?')
            pause=box.addButton('Zapisz postęp i zamknij',W.QMessageBox.ButtonRole.AcceptRole)
            stay=box.addButton('Pozostań w programie',W.QMessageBox.ButtonRole.RejectRole);box.setDefaultButton(stay);box.exec()
            if box.clickedButton() is pause:self.close_after_pause=True;self.toggle_pause()
            event.ignore();return
        self.timer.stop();self.prepare_poll.stop();self.editor.release();event.accept()
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'brand') and (not event.oldSize().isValid() or (event.oldSize().width()<950)!=(self.width()<950)):
            self.brand.set_compact(self.width()<950)
        if hasattr(self,'transcription_split') and (event.oldSize().width()<900)!=(self.width()<900):
            self.transcription_split.setSizes([self.width()//3,2*self.width()//3])
        if hasattr(self, 'transcription_end_actions') and (event.oldSize().width()<950)!=(self.width()<950):
            self.reflow_transcription_actions()

    def reflow_transcription_actions(self):
        layout = self.transcription_actions
        layout.removeItem(self.transcription_start_actions)
        layout.removeItem(self.transcription_end_actions)
        if self.width() >= 950:
            layout.addLayout(self.transcription_start_actions, 0, 0)
            layout.addLayout(self.transcription_end_actions, 0, 1)
            layout.setColumnStretch(1, 1)
        else:
            layout.addLayout(self.transcription_start_actions, 0, 0, alignment=C.Qt.AlignmentFlag.AlignLeft)
            layout.addLayout(self.transcription_end_actions, 1, 0)
            layout.setColumnStretch(1, 0)
