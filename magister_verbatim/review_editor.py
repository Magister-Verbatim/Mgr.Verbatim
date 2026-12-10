"""Native, per-fragment manual review with project autosave and undo history."""
import copy,time
from PySide6 import QtCore as C,QtGui as G,QtWidgets as W
from .appearance import high_contrast
from .choice import ChoiceBox
from .core import AppError,MESSAGES
from .review_state import validate,scope,DECISIONS
from .review_actions import proposal_plan,manual_status,rebase_applications
from .tasks import Task

DECISION_LABELS=['Bez oceny','Akceptuję','Odrzucam','Nierozstrzygnięte']

class ReviewTextEdit(W.QPlainTextEdit):
    def __init__(self,history):
        super().__init__();self.history=history;self.setUndoRedoEnabled(False)
        if not high_contrast():
            palette = self.palette()
            for group in (G.QPalette.ColorGroup.Active, G.QPalette.ColorGroup.Inactive):
                palette.setColor(group, G.QPalette.ColorRole.Base, G.QColor('#FFFFFF'))
                palette.setColor(group, G.QPalette.ColorRole.Text, G.QColor('#182635'))
                palette.setColor(group, G.QPalette.ColorRole.Highlight, G.QColor('#DDEBF3'))
                palette.setColor(group, G.QPalette.ColorRole.HighlightedText, G.QColor('#182635'))
            self.setPalette(palette)
    def keyPressEvent(self,event):
        if event.matches(G.QKeySequence.StandardKey.Undo):
            self.history.undo();event.accept();return
        if event.matches(G.QKeySequence.StandardKey.Redo):
            self.history.redo();event.accept();return
        super().keyPressEvent(event)

class ReviewCheckBox(W.QCheckBox):
    def nextCheckState(self):
        # Partial is a summary of child rows, never an extra user click state.
        self.setCheckState(C.Qt.CheckState.Unchecked if self.checkState()==C.Qt.CheckState.Checked else C.Qt.CheckState.Checked)

class Change(G.QUndoCommand):
    def __init__(self,editor,index,before,after,typing=False,*,verified_import=False):
        super().__init__('Zmiana fragmentu');self.editor=editor;self.index=index
        self.before=copy.deepcopy(before);self.after=copy.deepcopy(after);self.typing=typing;self.time=time.monotonic()
        if not verified_import and self.before['text']!=self.after['text']:self.after['checked']=False
    def id(self):return 1 if self.typing else -1
    def mergeWith(self,other):
        if not isinstance(other,Change) or self.index!=other.index or other.time-self.time>1.0:return False
        self.after=copy.deepcopy(other.after);self.time=other.time;return True
    def apply(self,value):
        e=self.editor;old=e.state['reviews'][self.index];row=copy.deepcopy(value)
        moved=e.current!=self.index
        e.state['reviews'][self.index]=row;e.current=self.index;e.state['position']=self.index
        e.changed();e.show_fragment()
        if moved or not self.typing or e.search.text() or old['checked']!=row['checked']:
            e.refresh_list()
    def redo(self):self.apply(self.after)
    def undo(self):self.apply(self.before)

class ReviewEditor(W.QWidget):
    changed_scope=C.Signal(str)
    def __init__(self,parent=None):
        super().__init__(parent);self.store=None;self.data=None;self.state=None;self.current=0
        self.saving=None;self.dirty=False;self.saving_revision=-1;self.save_error=None;self.updating=False;self.proposal_chunk_id=None
        self.undo=G.QUndoStack(self);self.undo.setUndoLimit(500)
        self.timer=C.QTimer(self);self.timer.setSingleShot(True);self.timer.setInterval(500);self.timer.timeout.connect(self.save)
        box=W.QVBoxLayout(self);box.setContentsMargins(12,12,12,12)
        bar=W.QHBoxLayout();box.addLayout(bar)
        self.heading=W.QLabel('Otwórz projekt, aby rozpocząć kontrolę.');self.heading.setWordWrap(True);bar.addWidget(self.heading,1)
        self.context_preference=None
        self.context_toggle=W.QCheckBox('Pokaż tekst przed redakcją');self.context_toggle.setChecked(True);self.context_toggle.clicked.connect(lambda checked:setattr(self,'context_preference',checked));bar.addWidget(self.context_toggle)
        tools=W.QHBoxLayout();box.addLayout(tools);self.text_tools=tools
        self.saved=W.QLabel('');self.saved.setAccessibleName('Stan zapisu');tools.addWidget(self.saved,1)
        for label,method,shortcut in [('Cofnij',self.undo.undo,'Ctrl+Z'),('Ponów',self.undo.redo,'Ctrl+Shift+Z')]:
            b=W.QPushButton(label);b.clicked.connect(method);tools.addWidget(b)
            action=G.QAction(self);action.setShortcut(shortcut);action.setShortcutContext(C.Qt.ShortcutContext.WidgetWithChildrenShortcut);action.triggered.connect(method);self.addAction(action)
        self.split=W.QSplitter();self.split.setMinimumHeight(345)
        scroll=W.QScrollArea();scroll.setWidgetResizable(True);scroll.setFrameShape(W.QFrame.Shape.NoFrame);scroll.setWidget(self.split);box.addWidget(scroll,1)
        left=W.QWidget();ll=W.QVBoxLayout(left);ll.setContentsMargins(0,0,0,0)
        self.search=W.QLineEdit();self.search.setPlaceholderText('Wyszukaj tekst lub znacznik czasu');self.search.setAccessibleName('Szukaj fragmentu');ll.addWidget(self.search)
        self.filter=ChoiceBox();self.filter.addItems(['Wszystkie fragmenty','Bez potwierdzenia odsłuchu','Z ostrzeżeniami lub sugestiami']);self.filter.setAccessibleName('Filtr fragmentów');ll.addWidget(self.filter)
        self.fragments=W.QListWidget();self.fragments.setWordWrap(True);self.fragments.setAccessibleName('Fragmenty nagrania');ll.addWidget(self.fragments,1);self.split.addWidget(left)
        center=W.QWidget();cl=W.QVBoxLayout(center);cl.setContentsMargins(4,0,4,0)
        self.caption=W.QLabel();self.caption.setWordWrap(True);cl.addWidget(self.caption)
        self.text=ReviewTextEdit(self.undo);self.text.setMinimumSize(180,100)
        self.text.setAccessibleName('Tekst transkrypcji');cl.addWidget(self.text,1)
        self.restore=W.QPushButton('Przywróć tekst automatyczny');self.restore.clicked.connect(self.restore_text);cl.addWidget(self.restore)
        self.checked=ReviewCheckBox('Sprawdziłem z nagraniem');self.checked.setToolTip('Potwierdzenie, że porównano bieżący tekst z nagraniem.')
        self.note=W.QLineEdit();label=W.QLabel('Prywatne uwagi');label.setBuddy(self.note);cl.addWidget(label);cl.addWidget(self.note)
        self.split.addWidget(center)
        self.context=W.QPlainTextEdit();self.context.setReadOnly(True);self.context.setAccessibleName('Tekst przed redakcją, ostrzeżenia i sugestie');self.split.addWidget(self.context)
        self.split.setStretchFactor(1,3);self.split.setSizes([210,560,310])
        self.suggestion_panel = W.QWidget()
        suggestions = W.QVBoxLayout(self.suggestion_panel)
        suggestions.setContentsMargins(0, 0, 0, 0)
        box.addWidget(self.suggestion_panel)
        assess=W.QHBoxLayout();suggestions.addLayout(assess);self.suggestion_selection=assess
        label=W.QLabel('Propozycje');assess.addWidget(label)
        self.proposal=ChoiceBox();label.setBuddy(self.proposal);assess.addWidget(self.proposal,1)
        self.decision=ChoiceBox();self.decision.addItems(DECISION_LABELS);self.decision.setAccessibleName('Ocena wybranej sugestii');self.decision.setToolTip('Wybierz ocenę sugestii. Aby zaktualizować tekst, kliknij „Zastosuj sugestię…”.');assess.addWidget(self.decision)
        apply_row=W.QHBoxLayout();suggestions.addLayout(apply_row);self.suggestion_actions=apply_row
        self.apply_proposal=W.QPushButton('Zastosuj sugestię…');self.apply_proposal.clicked.connect(self.apply_selected_proposal);apply_row.addWidget(self.apply_proposal)
        self.proposal_status=W.QLabel();self.proposal_status.setWordWrap(True);self.proposal_status.setAccessibleName('Stan sugestii');apply_row.addWidget(self.proposal_status,1)
        from .review_audio import ReviewAudio
        self.audio=ReviewAudio(self);box.addWidget(self.audio)
        self.audio.availability_changed.connect(self.audio_availability_changed)
        nav=W.QHBoxLayout();box.addLayout(nav);nav.addWidget(self.checked);nav.addStretch()
        for label,callback in [('Poprzedni fragment',lambda:self.navigate(-1)),('Następny fragment',lambda:self.navigate(1))]:
            b=W.QPushButton(label);b.clicked.connect(callback);nav.addWidget(b)
        self.finish_review=W.QPushButton('Potwierdź odsłuch i przejdź dalej')
        self.finish_review.clicked.connect(self.check_next);nav.addWidget(self.finish_review)
        self.search.textChanged.connect(self.refresh_list);self.filter.currentIndexChanged.connect(self.refresh_list)
        self.fragments.currentItemChanged.connect(self.selected)
        self.text.textChanged.connect(self.text_changed);self.note.textEdited.connect(lambda value:self.edit(note=value))
        self.checked.toggled.connect(lambda value:self.edit(checked=value))
        self.proposal.currentIndexChanged.connect(self.show_decision);self.decision.currentIndexChanged.connect(self.assess)
        self.context_toggle.toggled.connect(self.context.setVisible)
        for key,callback in [('Ctrl+Return',self.check_next),('Alt+Right',lambda:self.navigate(1)),('Alt+Left',lambda:self.navigate(-1)),('Ctrl+Space',self.audio.toggle),('Ctrl+S',self.save)]:
            a=G.QAction(self);a.setShortcut(key);a.setShortcutContext(C.Qt.ShortcutContext.WidgetWithChildrenShortcut);a.triggered.connect(callback);self.addAction(a)
        self.setEnabled(False)
        for widget in (self.heading,self.caption,self.saved):widget.setTextFormat(C.Qt.TextFormat.PlainText)
    def bind(self,data,store):
        if self.store and not self.release():store.close();return False
        self.data=data;self.store=store;self.state=copy.deepcopy(store.state);self.current=self.state.get('position',0)
        self.undo.clear();self.dirty=False;self.save_error=None;self.proposal_chunk_id=None;self.setEnabled(bool(data['chunks']))
        if not data['chunks']:
            self.heading.setText(data['title']+' · brak rozpoznanej mowy');self.text.clear();self.context.clear();self.caption.clear()
        self.text.setReadOnly(store.readonly);self.note.setReadOnly(store.readonly)
        for w in (self.checked,self.restore,self.decision):w.setEnabled(not store.readonly)
        self.saved.setText('Wynik jest otwarty do edycji w innym oknie. Tutaj możesz go przeglądać.' if store.readonly else
            store.recovery_message or 'Zapisano w projekcie')
        self.expected_audio_integrity=data.get('audio_integrity')
        self.audio.set_sources(data['audio']);self.show_fragment();self.refresh_list();self.emit_scope();return True
    def emit_scope(self):
        if self.state:self.changed_scope.emit(scope(self.state,data=self.data)['label'])
    def audio_availability_changed(self,status):
        if self.store is None or self.data is None or 'audio_integrity' not in self.data:return
        if status=='mismatch':
            self.data['audio_integrity']='mismatch'
        elif self.expected_audio_integrity=='verified' and self.data['audio_integrity']!='mismatch':
            self.data['audio_integrity']=status
        self.checked.setEnabled(self.can_confirm_audio() and not self.store.readonly)
        self.show_fragment();self.emit_scope()
    def can_confirm_audio(self, *, recheck=False):
        if 'audio_integrity' not in self.data:return True
        if self.data['audio_integrity']!='verified' or self.audio.availability!='verified':return False
        if recheck:return self.audio.verified_source(self.audio.source.currentData())
        return True
    def refresh_list(self):
        if not self.data:return
        query=self.search.text().casefold();mode=self.filter.currentIndex();self.fragments.blockSignals(True);self.fragments.clear()
        for i,(c,r) in enumerate(zip(self.data['chunks'],self.state['reviews'])):
            if query and query not in (r['text']+' '+c['time']+' '+c['speaker']).casefold():continue
            if mode==1 and r['checked'] or mode==2 and not (c['flags'] or c['changes'] or c['copies']):continue
            item=W.QListWidgetItem(f"{i+1}. {c['time']}\n{c['speaker']} · "+('sprawdzone' if r['checked'] else 'do odsłuchu'))
            item.setData(C.Qt.ItemDataRole.UserRole,i);self.fragments.addItem(item)
            if i==self.current:self.fragments.setCurrentItem(item)
        self.fragments.blockSignals(False)
    def selected(self,item,*args):
        if item and self.state and not self.updating:
            self.current=item.data(C.Qt.ItemDataRole.UserRole);self.state['position']=self.current
            self.show_fragment();self.changed()
    def show_fragment(self):
        if not self.data or not self.data['chunks']:return
        self.updating=True
        c=self.data['chunks'][self.current];r=self.state['reviews'][self.current]
        self.heading.setText(self.data['title']+' · '+self.data['profile_label'])
        self.caption.setText(f"Fragment {self.current+1}/{len(self.data['chunks'])} · {c['time']} · {c['speaker']}")
        if self.text.toPlainText()!=r['text']:
            position=self.text.textCursor().position();self.text.setPlainText(r['text']);cursor=self.text.textCursor();cursor.setPosition(min(position,len(r['text'])));self.text.setTextCursor(cursor)
        self.checked.setChecked(r['checked']);self.note.setText(r['note'])
        parts=['TEKST PRZED REDAKCJĄ',c['source']]
        if c['flags']:parts+=['MIEJSCA DO SPRAWDZENIA','\n'.join(c['flags'])]
        selected=self.proposal.currentData() if self.proposal_chunk_id==c['id'] else None
        self.proposal.blockSignals(True);self.proposal.clear();self.proposal.addItem('Wszystkie zmiany — wybierz sugestię, aby ją zastosować',None)
        for n,e in enumerate(c['changes'],1):
            manual=manual_status(c,r,e['edit_id'])
            label=('Zastosowano do bieżącego tekstu ręcznie' if manual=='applied' else
                   'Sugestię zastosowano ręcznie, a tekst później edytowano' if manual=='changed' else
                   'Sugestię zastosowano w wyniku automatycznym' if e['status']=='applied' else 'Sugestię pominięto w wyniku automatycznym')
            parts += [f"{n}. "+label,
                'Przed: '+str(e.get('before','')),'Sugerowany tekst: '+str(e.get('after',''))]
            self.proposal.addItem(f"{n}. {str(e.get('before',''))[:55]} → {str(e.get('after',''))[:55]}",e['edit_id'])
        self.proposal.setCurrentIndex(max(0,self.proposal.findData(selected)));self.proposal.blockSignals(False);self.proposal_chunk_id=c['id']
        for e in c['copies']:parts += ['KOPIE MIĘDZY KANAŁAMI',str(e.get('text',''))+' · '+str(e.get('status',''))]
        self.context.setPlainText('\n\n'.join(parts));self.proposal.setEnabled(bool(c['changes']))
        self.decision.setEnabled(bool(c['changes']) and not self.store.readonly)
        self.updating=False;self.show_decision()
        # Do not interrupt playback on each typed character or checkbox operation.
        if self.audio.chunk is not c:self.audio.set_chunk(c)
    def text_changed(self):
        if not self.updating:self.edit(text=self.text.toPlainText(),typing=True)
    def edit(self,typing=False,**values):
        if self.updating or not self.state or not self.state['reviews'] or self.store.readonly:return
        if values.get('checked') is True and not self.can_confirm_audio(recheck=True):return
        before=self.state['reviews'][self.current];after=dict(before,**values)
        if after['text']!=before['text']:
            after['checked']=False
            if 'applied_edits' not in values:after['applied_edits']=rebase_applications(self.data['chunks'][self.current],before,after['text'])
        if before!=after:self.undo.push(Change(self,self.current,before,after,typing))
    def restore_text(self):self.edit(text=self.data['chunks'][self.current]['text'])
    def show_decision(self):
        if not self.state or self.updating:return
        r=self.state['reviews'][self.current];key=self.proposal.currentData()
        value=r.get('edit_decisions',{}).get(key,'not_assessed') if key else r['decision']
        self.decision.blockSignals(True);self.decision.setCurrentIndex(DECISIONS.index(value));self.decision.blockSignals(False)
        self.update_proposal_action()
    def update_proposal_action(self):
        if not self.data or not self.state or not self.data['chunks']:
            self.apply_proposal.setEnabled(False);self.proposal_status.clear();return
        if not self.data['chunks'][self.current]['changes']:
            self.apply_proposal.setEnabled(False);self.proposal_status.setText('W tym fragmencie nie ma sugestii do zastosowania.');return
        plan=proposal_plan(self.data['chunks'][self.current],self.state['reviews'][self.current],self.proposal.currentData())
        readonly=not self.store or self.store.readonly
        self.apply_proposal.setEnabled(plan['eligible'] and not readonly)
        self.proposal_status.setText('Tylko odczyt — nie można zmienić tekstu.' if readonly else plan['message'])
    def confirm_proposal(self,plan):
        dialog=W.QDialog(self);dialog.setWindowTitle('Zastosować wybraną sugestię?');dialog.resize(660,500)
        box=W.QVBoxLayout(dialog)
        info=W.QLabel('Sprawdź sugestię z nagraniem. Po zatwierdzeniu zmieni się tekst w Kontroli.');info.setWordWrap(True);box.addWidget(info)
        change=W.QLabel('Zmiana: '+plan['before']+' → '+(plan['after'] or '[usunięcie]'));change.setTextFormat(C.Qt.TextFormat.PlainText);change.setWordWrap(True);box.addWidget(change)
        if plan['reasons']:
            warning=W.QLabel('Program pominął tę sugestię przy redakcji automatycznej. Przed zastosowaniem sprawdź, czy zachowuje sens wypowiedzi.');warning.setWordWrap(True);box.addWidget(warning)
        for label,text in [('Przed — bieżący tekst',self.state['reviews'][self.current]['text']),('Po zastosowaniu',plan['text'])]:
            box.addWidget(W.QLabel(label));view=W.QPlainTextEdit();view.setReadOnly(True);view.setPlainText(text);view.setAccessibleName(label);box.addWidget(view,1)
        footer=W.QLabel('Po zmianie odsłuchaj fragment ponownie, aby potwierdzić zgodność nowego tekstu z nagraniem. Zmianę możesz cofnąć.');footer.setWordWrap(True);box.addWidget(footer)
        buttons=W.QDialogButtonBox();apply=buttons.addButton('Zastosuj sugestię',W.QDialogButtonBox.ButtonRole.AcceptRole);cancel=buttons.addButton('Anuluj',W.QDialogButtonBox.ButtonRole.RejectRole);cancel.setDefault(True);apply.setAutoDefault(False)
        buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);box.addWidget(buttons)
        return dialog.exec()==W.QDialog.DialogCode.Accepted
    def apply_selected_proposal(self):
        if not self.store or self.store.readonly or not self.state:return
        data_snapshot=self.data;state_snapshot=self.state;store_snapshot=self.store
        index=self.current;chunk=self.data['chunks'][index];row=self.state['reviews'][index];key=self.proposal.currentData();plan=proposal_plan(chunk,row,key)
        if not plan['eligible']:self.update_proposal_action();return
        original=row['text']
        if not self.confirm_proposal(plan):return
        if self.data is not data_snapshot or self.state is not state_snapshot or self.store is not store_snapshot:
            self.update_proposal_action();return
        current=self.state['reviews'][index]
        if self.current!=index or current['text']!=original or proposal_plan(chunk,current,key)!=plan:
            self.update_proposal_action();return
        applications=rebase_applications(chunk,current,plan['text'])
        applications[key]=dict(start=plan['start'],end=plan['start']+len(plan['after']))
        self.edit(text=plan['text'],applied_edits=applications)
    def assess(self,index):
        if self.updating or not self.state:return
        key=self.proposal.currentData();value=DECISIONS[index]
        if key:
            decisions=dict(self.state['reviews'][self.current].get('edit_decisions',{}));decisions[key]=value;self.edit(edit_decisions=decisions)
        else:self.edit(decision=value)
    def review_list_index(self):
        return self.current
    def navigate(self,step):
        if not self.state:return
        visible=[self.fragments.item(i).data(C.Qt.ItemDataRole.UserRole) for i in range(self.fragments.count())]
        if not visible:return
        current=self.review_list_index()
        index=visible.index(current) if current in visible else (-1 if step>0 else len(visible))
        index=max(0,min(len(visible)-1,index+step));self.current=visible[index];self.state['position']=self.current
        self.show_fragment();self.refresh_list();self.changed()
    def check_next(self):
        if not self.state or not self.state['reviews']:return
        # Capture the next visible index before the unchecked filter removes this row.
        visible=[self.fragments.item(i).data(C.Qt.ItemDataRole.UserRole) for i in range(self.fragments.count())]
        current=self.review_list_index()
        if current not in visible:return
        next_index=next((i for i in visible if i>current),self.current)
        self.edit(checked=True);self.current=next_index;self.state['position']=next_index
        self.show_fragment();self.refresh_list();self.changed()
    def changed(self):
        self.emit_scope()
        if self.store.readonly:return
        self.state['revision']+=1;self.dirty=True;self.saved.setText('Niezapisane zmiany…');self.timer.start()
    def save(self):
        if not self.store or self.store.readonly or not self.dirty or self.saving:return
        snapshot=copy.deepcopy(self.state);self.saving_revision=snapshot['revision'];self.saved.setText('Zapisywanie…')
        self.saving=Task(lambda:self.store.save(snapshot),self);task=self.saving
        self.saving.finished.connect(lambda:self.saved_result(task));self.saving.start()
    def saved_result(self,finished_task=None):
        task=self.saving
        if not task or finished_task is not None and finished_task is not task:return
        self.saving=None;self.save_error=task.error
        if task.error:self.saved.setText('Nie zapisano. '+MESSAGES.get(task.error,MESSAGES['REVIEW_SAVE']))
        else:
            self.dirty=self.state['revision']!=self.saving_revision
            self.saved.setText('Niezapisane zmiany…' if self.dirty else 'Zapisano w projekcie')
            if self.dirty:self.timer.start()
        task.deleteLater()
    def flush(self):
        self.timer.stop()
        if self.saving:
            self.saving.wait();self.saved_result()
        if self.dirty and not self.store.readonly:
            self.save()
            if self.saving:self.saving.wait();self.saved_result()
        if self.dirty:
            W.QMessageBox.warning(self,'Poprawki pozostają w edytorze','Nie udało się zapisać poprawek. Ponów zapis albo zapisz kopię JSON w widoku Eksport. Projekt pozostaje otwarty.');return False
        return True
    def release(self):
        if not self.store:return True
        if not self.flush():return False
        self.audio.player.stop();self.store.close();self.store=None;return True
    def clear_project(self):
        if not self.release():return False
        self.updating=True
        self.timer.stop();self.undo.clear();self.data=None;self.state=None;self.dirty=False
        self.audio.set_sources([]);self.audio.chunk=None
        self.proposal_chunk_id=None;self.proposal_status.clear();self.apply_proposal.setEnabled(False)
        self.fragments.clear();self.text.clear();self.note.clear();self.context.clear();self.caption.clear();self.proposal.clear()
        self.checked.setChecked(False);self.saved.clear();self.heading.setText('Otwórz projekt, aby rozpocząć kontrolę.')
        self.updating=False;self.setEnabled(False);return True
    def import_state(self,value):
        if not self.store or self.store.readonly:raise AppError('BUSY')
        value=validate(value,self.data)
        self.undo.beginMacro('Wczytaj zapis kontroli')
        for i,(before,after) in enumerate(zip(self.state['reviews'],value['reviews'])):
            if before!=after:
                # Validated import already binds the declaration to this exact source.
                self.undo.push(Change(self,i,before,after,verified_import=True))
        self.undo.endMacro();self.state['revision']=max(value['revision'],self.state['revision'])
        self.current=value.get('position',0);self.state['position']=self.current;self.changed();self.show_fragment();self.refresh_list()
    def resizeEvent(self,event):
        super().resizeEvent(event)
        narrow=self.width()<950
        self.split.setOrientation(C.Qt.Orientation.Vertical if self.width()<700 else C.Qt.Orientation.Horizontal)
        if self.context_preference is None:self.context_toggle.setChecked(not narrow)
