"""Continuous utterance UI over unchanged, independently saved source fragments."""
import copy,time
from html import escape
from PySide6 import QtCore as C,QtGui as G,QtWidgets as W
from .core import AppError
from .review_editor import ReviewEditor,ReviewTextEdit
from .review_state import DECISIONS, known_speakers, reviewed_speaker, storage_key, valid_speaker_name, validate
from .appearance import high_contrast
from .choice import ChoiceBox
from .review_spans import groups,combined,short_time,proposal_label,candidates,distribute,cp_from_qt,qt_from_cp,minimal
from .review_projection import Projection,user_ranges,user_deletions,GHOSTS
from .review_actions import translate_range
from .review_loops import LOOP_LABEL

class FragmentDelegate(W.QStyledItemDelegate):
    def paint(self,painter,option,index):
        excluded=index.data(C.Qt.ItemDataRole.UserRole+1)
        selected=bool(option.state & W.QStyle.StateFlag.State_Selected)
        if excluded and selected and not high_contrast():
            option=W.QStyleOptionViewItem(option)
            option.state &= ~W.QStyle.StateFlag.State_Selected
            super().paint(painter,option,index)
            painter.save();painter.setPen(G.QColor('#C77878'));painter.drawRect(option.rect.adjusted(0,0,-1,-1));painter.restore()
        else:super().paint(painter,option,index)

class GroupChange(G.QUndoCommand):
    def __init__(self,editor,changes,typing=False):
        super().__init__('Zmiana wypowiedzi');self.editor=editor;self.current=editor.current
        self.before={i:copy.deepcopy(editor.state['reviews'][i]) for i in changes};self.after=copy.deepcopy(changes);self.typing=typing;self.time=time.monotonic()
        for index,row in self.after.items():
            if row['text']!=self.before[index]['text']:row['checked']=False
    def id(self):return 30 if self.typing else -1
    def mergeWith(self,other):
        if not isinstance(other,GroupChange) or self.current!=other.current or other.time-self.time>1:return False
        for i,row in other.before.items():self.before.setdefault(i,row)
        self.after.update(copy.deepcopy(other.after));self.time=other.time;return True
    def apply(self,values):
        e=self.editor
        update_list=not self.typing or e.current!=self.current or bool(e.search.text())
        for i,row in values.items():
            value=copy.deepcopy(row)
            old=e.state['reviews'][i]
            update_list|=value['checked']!=old['checked']
            e.state['reviews'][i]=value
        e.current=self.current;e.state['position']=self.current;e.changed();e.show_fragment()
        if update_list:e.refresh_list()
    def redo(self):self.apply(self.after)
    def undo(self):self.apply(self.before)

class UtteranceEditor(ReviewEditor):
    def __init__(self,parent=None):
        super().__init__(parent);self._groups=[];self.audio_views={};self._group_for_index={}
        self.fragments.setItemDelegate(FragmentDelegate(self.fragments))
        self.utterances=W.QCheckBox('Wyświetlaj całe wypowiedzi');self.utterances.setChecked(True)
        self.utterances.toggled.connect(self.view_changed)
        self.neighbors=W.QLabel();self.neighbors.setWordWrap(True);self.neighbors.setTextFormat(C.Qt.TextFormat.PlainText)
        center = self.caption.parentWidget().layout()
        center.removeWidget(self.caption)
        caption_row = W.QHBoxLayout()
        caption_row.addWidget(self.caption, 1)
        self.assign_speaker_button = W.QPushButton('Przypisz mówcę…')
        self.assign_speaker_button.setToolTip('Przypisz mówcę tylko do tej wypowiedzi.')
        self.assign_speaker_button.clicked.connect(self.assign_speaker)
        self.assign_speaker_button.hide()
        caption_row.addWidget(self.assign_speaker_button)
        center.insertLayout(0, caption_row)
        self.neighbors.setMaximumHeight(65)
        center.insertWidget(1, self.neighbors)
        self.sentence_context = None
        self.sentence_panel = W.QWidget()
        sentence_layout = W.QVBoxLayout(self.sentence_panel)
        sentence_layout.setContentsMargins(0, 0, 0, 0)
        sentence_layout.setSpacing(2)
        sentence_actions = W.QHBoxLayout()
        sentence_actions.addWidget(W.QLabel('Kontekst ASR'), 1)
        self.sentence_play = W.QPushButton('Odsłuchaj zdanie')
        self.sentence_play.clicked.connect(self.play_sentence)
        sentence_actions.addWidget(self.sentence_play)
        sentence_layout.addLayout(sentence_actions)
        self.sentence_label = W.QTextBrowser()
        self.sentence_label.setAccessibleName('Kontekst ASR. Wybrany fragment jest pogrubiony.')
        self.sentence_label.setMaximumHeight(62)
        sentence_layout.addWidget(self.sentence_label)
        center.insertWidget(2, self.sentence_panel)
        self.sentence_panel.hide()
        self.speaker_labels = {}
        self.audio.player.positionChanged.connect(self.highlight_audio)
        self.checked.setTristate(True)
        self.checked.toggled.disconnect()
        self.checked.checkStateChanged.connect(lambda state:self.edit(checked=state==C.Qt.CheckState.Checked))
        self.high_contrast = high_contrast()
        root = self.layout()
        header = root.itemAt(0).layout()
        self.settings_button = W.QPushButton('Ustawienia kontroli…')
        header.addWidget(self.saved, 1)
        header.addWidget(self.settings_button)
        self.build_settings()
        self.context_toggle.setChecked(False)
        self.context.hide()
        tools = self.text_tools
        tools.insertStretch(0)
        self.show_suggestions = W.QCheckBox('Pokaż zmiany')
        self.show_suggestions.toggled.connect(self.refresh_suggestions)
        tools.insertWidget(1, self.show_suggestions)
        for index in range(2, tools.count()):
            button = tools.itemAt(index).widget()
            if button.text() == 'Cofnij':
                button.setText('Cofnij zmianę')
                button.setEnabled(False)
                self.undo.canUndoChanged.connect(button.setEnabled)
            elif button.text() == 'Ponów':
                button.setText('Ponów zmianę')
                button.setToolTip('Ponów cofniętą zmianę (Ctrl+Shift+Z)')
                button.setEnabled(False)
                self.undo.canRedoChanged.connect(button.setEnabled)
        text_layout = self.text.parentWidget().layout()
        self.views = W.QStackedWidget()
        text_layout.replaceWidget(self.text, self.views)
        self.views.addWidget(self.text)
        self.preview = ReviewTextEdit(self.undo)
        self.preview.setUndoRedoEnabled(False)
        self._projection=None;self._preview_updating=False;self._preview_caret=None
        self.preview.document().contentsChange.connect(self.preview_changed)
        self.preview.setAccessibleName('Edytowalny tekst z sugestiami. Przekreślenie oznacza usunięcie, podkreślenie sugerowane wstawienie, a niebieskie tło Twoją poprawkę.')
        self.preview.setToolTip('Możesz edytować tekst w tym widoku. Niebieskie tło oznacza Twoje poprawki.')
        self.views.addWidget(self.preview)
        self.restore.setToolTip('Przywraca automatyczny tekst widocznego fragmentu.')
        self.reject_suggestion = W.QPushButton('Odrzuć sugestię')
        self.reject_suggestion.clicked.connect(lambda: self.assess(DECISIONS.index('rejected')))
        self.suggestion_actions.insertWidget(1, self.reject_suggestion)
        self.next_suggestion=W.QPushButton('Następna sugestia')
        self.next_suggestion.clicked.connect(self.select_next_suggestion)
        self.suggestion_selection.addWidget(self.next_suggestion)
        self.proposal.currentIndexChanged.connect(self.focus_proposal)
        self.suggestion_toggle = W.QToolButton()
        self.suggestion_toggle.setText('Pokaż sugestie LLM')
        self.suggestion_toggle.setCheckable(True)
        self.suggestion_toggle.toggled.connect(self.update_suggestion_panel)
        tools.insertWidget(2, self.suggestion_toggle)
        self.suggestion_toggle.hide()
        self.suggestion_panel.hide()
        self.checked.hide()
        self.review_status = W.QLabel('Do odsłuchu')
        self.review_status.setAccessibleName('Stan odsłuchu')
        self.review_status.setWordWrap(True)
        self.undo_review = W.QPushButton('Cofnij potwierdzenie odsłuchu')
        self.undo_review.clicked.connect(lambda: self.edit(checked=False))
        self.exclude_fragment=W.QPushButton('Pomiń w eksporcie')
        self.exclude_fragment.setToolTip('Pomija widoczny fragment w dokumencie Word po kontroli. Możesz go później uwzględnić.')
        self.exclude_fragment.clicked.connect(self.toggle_excluded)
        scope_actions = W.QHBoxLayout()
        scope_actions.addWidget(self.review_status,1)
        scope_actions.addWidget(self.undo_review)
        scope_actions.addWidget(self.exclude_fragment)
        root.insertLayout(root.count()-1,scope_actions)
        self.finish_review.setObjectName('primary')
        self.heading.setWordWrap(False);self.heading.setSizePolicy(W.QSizePolicy.Policy.Ignored,W.QSizePolicy.Policy.Preferred)
        self.saved.setSizePolicy(W.QSizePolicy.Policy.Ignored,W.QSizePolicy.Policy.Preferred)

    def build_settings(self):
        self.settings_dialog = W.QDialog(self)
        self.settings_dialog.setWindowTitle('Ustawienia kontroli')
        self.settings_dialog.resize(560, 420)
        layout = W.QVBoxLayout(self.settings_dialog)
        for control, detail in (
            (self.utterances, 'Łączy odcinki tej samej wypowiedzi podczas edycji i odsłuchu. Wyłącz, aby sprawdzać krótsze fragmenty.'),
            (self.context_toggle, 'Pokazuje w bocznym panelu tekst przed redakcją i miejsca wymagające sprawdzenia.'),
        ):
            layout.addWidget(control)
            description = W.QLabel(detail)
            description.setWordWrap(True)
            layout.addWidget(description)
        self.context_toggle.setText('Pokaż tekst przed redakcją')
        assessment = W.QFormLayout()
        assessment.addRow('Ocena wybranej sugestii', self.decision)
        layout.addLayout(assessment)
        layout.addStretch()
        close = W.QDialogButtonBox(W.QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.settings_dialog.close)
        layout.addWidget(close)
        self.settings_button.clicked.connect(self.settings_dialog.show)
    def bind(self,data,store):
        if self.store and not self.release():
            store.close()
            return False
        self._groups=groups(data);self.audio_views={};self._group_for_index={}
        self.speaker_labels = known_speakers(data)
        for indices in self._groups:
            chunks=[data['chunks'][i] for i in indices];a=min(c['start'] for c in chunks);b=max(c['end'] for c in chunks)
            self.audio_views[tuple(indices)]=dict(start=a,end=b,time=short_time(a,b),id=chunks[0]['id'])
            self._group_for_index.update((i,indices) for i in indices)
        self._projection=None
        result=super().bind(data,store)
        if not data['chunks']:
            self.update_suggestion_panel()
            self.update_sentence_context(None)
            self.assign_speaker_button.hide()
            self._preview_updating=True
            try:self.preview.clear()
            finally:self._preview_updating=False
        return result
    def refresh_speaker_labels(self, data):
        if storage_key(data) != storage_key(self.data):
            raise AppError('REVIEW_MISMATCH')
        data = dict(data, audio=self.data['audio'], audio_integrity=self.data.get('audio_integrity'))
        state = validate(self.state, data, portable=True)
        self.store.state = validate(self.store.state, data, portable=True)
        self.store.data = self.data = data
        self.state = state
        self.speaker_labels = known_speakers(data)
        self.show_fragment()
        self.refresh_list()

    def update_suggestion_panel(self):
        has_edits = bool(self.data and self.data['chunks'] and self.edits())
        compact = self.height() < 560
        self.suggestion_toggle.setVisible(has_edits and compact)
        self.suggestion_toggle.setText('Zwiń sugestie LLM' if self.suggestion_toggle.isChecked() else 'Pokaż sugestie LLM')
        self.suggestion_panel.setVisible(has_edits and (not compact or self.suggestion_toggle.isChecked()))

    def clear_project(self):
        if not super().clear_project():return False
        self.update_sentence_context(None)
        self.update_suggestion_panel()
        self.assign_speaker_button.hide()
        self._preview_updating=True
        try:self.preview.clear();self._projection=None
        finally:self._preview_updating=False
        return True
    def indices(self):
        if not self.data:return []
        if not self.utterances.isChecked():return [self.current]
        return self._group_for_index.get(self.current,[self.current])
    def review_list_index(self):
        return self.indices()[0] if self.data else self.current
    def visible_selection(self):
        selected=self.fragments.currentItem()
        return selected is not None and selected.data(C.Qt.ItemDataRole.UserRole)==self.review_list_index()
    def speaker_name(self, index):
        return reviewed_speaker(self.data['chunks'][index], self.state['reviews'][index], self.speaker_labels)[1]

    def assign_speaker(self):
        if not self.store or self.store.readonly or not self.visible_selection():
            return
        if self.data['chunks'][self.current].get('speaker_id'):
            return

        store, current = self.store, self.current
        indices = self._group_for_index.get(current, [current])
        chunks = [self.data['chunks'][index] for index in indices]
        previous = self.state['reviews'][self.current].get('speaker_override')
        dialog = W.QDialog(self)
        dialog.setWindowTitle('Przypisz mówcę')
        layout = W.QVBoxLayout(dialog)
        interval = short_time(min(c['start'] for c in chunks), max(c['end'] for c in chunks))
        detail = W.QLabel(f'Wybierz mówcę dla wypowiedzi {interval}. Przypisanie zostanie zapisane w bieżącym wariancie i pojawi się w dokumencie Word.')
        detail.setWordWrap(True)
        layout.addWidget(detail)
        form = W.QFormLayout()
        layout.addLayout(form)

        choices = ChoiceBox()
        choices.addItem('Wybierz mówcę…')
        for speaker_id, label in self.speaker_labels.items():
            choices.addItem(label, {'speaker_id': speaker_id})
        known_names = {row['speaker_override']['name'] for row in self.state['reviews']
                       if 'name' in row.get('speaker_override', {})}
        for label in sorted(known_names, key=str.casefold):
            choices.addItem(label, {'name': label})
        custom = choices.count()
        choices.addItem('Wpisz nową nazwę…')
        if any(self.state['reviews'][index].get('speaker_override') for index in indices):
            automatic = choices.count()
            choices.addItem('Rozmówca nieustalony (oznaczenie automatyczne)')
        else:
            automatic = -1
        form.addRow('&Mówca', choices)
        name = W.QLineEdit()
        name.setMaxLength(80)
        name.setPlaceholderText('np. Badacz')
        form.addRow('&Nazwa mówcy', name)

        buttons = W.QDialogButtonBox()
        save = buttons.addButton('Zapisz przypisanie', W.QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton('Anuluj', W.QDialogButtonBox.ButtonRole.RejectRole)
        layout.addWidget(buttons)

        def update():
            index = choices.currentIndex()
            form.setRowVisible(name, index == custom)
            save.setEnabled(index > 0 and (index != custom or valid_speaker_name(name.text().strip())))

        choices.currentIndexChanged.connect(update)
        choices.activated.connect(lambda index: name.setFocus() if index == custom else None)
        name.textChanged.connect(update)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        choices.setCurrentIndex(max(0, choices.findData(previous)) if previous else 0)
        update()
        dialog.setMinimumWidth(390)
        choices.setFocus()
        if dialog.exec() != W.QDialog.DialogCode.Accepted:
            return
        if self.store is not store or self.current != current:
            return

        index = choices.currentIndex()
        if index == custom:
            assignment = {'name': name.text().strip()}
        elif index == automatic:
            assignment = None
        else:
            assignment = choices.currentData()
        changes = {}
        for index in indices:
            row = self.state['reviews'][index]
            if self.data['chunks'][index].get('speaker_id') or row.get('speaker_override') == assignment:
                continue
            updated = dict(row)
            if assignment is None:
                updated.pop('speaker_override', None)
            else:
                updated['speaker_override'] = assignment
            changes[index] = updated
        if changes:
            self.undo.push(GroupChange(self, changes))

    def edits(self):
        values={}
        for i in self.indices():
            for edit in self.data['chunks'][i]['changes']:values.setdefault(edit['edit_id'],edit)
        return list(values.values())
    def view_changed(self):
        if self.state:self.show_fragment();self.refresh_list()
    def refresh_list(self):
        if not self.data:return
        query=self.search.text().casefold();mode=self.filter.currentIndex();self.fragments.blockSignals(True);self.fragments.clear()
        visible=self._groups if self.utterances.isChecked() else [[i] for i in range(len(self.data['chunks']))]
        for number,indices in enumerate(visible,1):
            cs=[self.data['chunks'][i] for i in indices];rs=[self.state['reviews'][i] for i in indices]
            speaker = self.speaker_name(indices[0])
            if query and query not in (' '.join(r['text'] for r in rs)+' '+speaker+' '+short_time(min(c['start'] for c in cs),max(c['end'] for c in cs))).casefold():continue
            if mode==1 and all(r['checked'] or r.get('excluded',False) for r in rs):continue
            if mode==2 and not any(c['flags'] or c['changes'] or c['copies'] for c in cs):continue
            checked=sum(r['checked'] for r in rs);state='sprawdzone' if checked==len(rs) else f'częściowo {checked}/{len(rs)}' if checked else 'do odsłuchu'
            item=W.QListWidgetItem(f"{number}. {short_time(min(c['start'] for c in cs),max(c['end'] for c in cs))}\n{speaker} · {state}")
            excluded=sum(r.get('excluded',False) for r in rs)
            item.setData(C.Qt.ItemDataRole.UserRole+1,bool(excluded))
            if excluded:
                item.setText(item.text().rsplit(' · ',1)[0]+(' · usunięty z eksportu' if excluded==len(rs) else f' · pominięto {excluded}/{len(rs)} odcinków'))
                font=item.font();font.setStrikeOut(True);item.setFont(font)
                if not self.high_contrast:item.setBackground(G.QColor('#FBECEC'))
            elif checked == len(rs):
                item.setText(item.text()+' z nagraniem')
                if not self.high_contrast:
                    item.setBackground(G.QColor('#E8F3EC'))
            loop_flags = list(dict.fromkeys(flag for c in cs for flag in c['flags'] if flag.startswith(LOOP_LABEL)))
            if loop_flags:
                item.setText(item.text() + '\n' + LOOP_LABEL)
                item.setToolTip('\n'.join(loop_flags))
            item.setData(C.Qt.ItemDataRole.UserRole,indices[0]);self.fragments.addItem(item)
            if self.current in indices:self.fragments.setCurrentItem(item)
        selected_changed=False
        if self.fragments.count() and self.fragments.currentItem() is None:
            candidates=[self.fragments.item(i) for i in range(self.fragments.count())]
            item=next((entry for entry in candidates if entry.data(C.Qt.ItemDataRole.UserRole)>self.review_list_index()),
                      candidates[0])
            self.fragments.setCurrentItem(item)
            self.current=item.data(C.Qt.ItemDataRole.UserRole)
            self.state['position']=self.current
            selected_changed=True
        elif not self.fragments.count():
            self.audio.set_chunk(None)
        self.fragments.blockSignals(False)
        if self.visible_selection() and (selected_changed or self.audio.chunk is None):self.show_fragment()
        self.update_review_navigation()

    def update_review_navigation(self):
        if not self.state or not self.data or not self.data['chunks']:
            return
        indices = self.indices()
        checked = sum(self.state['reviews'][i]['checked'] for i in indices)
        total = len(indices)
        complete = bool(total and checked == total)
        excluded=bool(total and all(self.state['reviews'][i].get('excluded',False) for i in indices))
        any_excluded=any(self.state['reviews'][i].get('excluded',False) for i in indices)
        visible=self.visible_selection()
        self.review_status.setText('Sprawdzone z nagraniem' if complete else
                                   f'Sprawdzono {checked}/{total} odcinków' if checked else 'Do odsłuchu')
        if self.data.get('audio_integrity') in ('mismatch','unknown'):
            self.review_status.setText('Bieżące nagranie niepotwierdzone · widoczne wcześniejsze potwierdzenia')
        if excluded:self.review_status.setText('Pominięty w eksporcie')
        elif any_excluded:self.review_status.setText('Część wypowiedzi pominięta. Wyłącz grupowanie, aby zmienić pojedynczy fragment.')
        if not visible:self.review_status.setText('Brak fragmentów dla bieżącego filtra')
        self.exclude_fragment.setText('Uwzględnij w eksporcie' if excluded else 'Pomiń w eksporcie')
        writable=visible and not self.store.readonly
        unknown = bool(indices) and not self.data['chunks'][self.current].get('speaker_id')
        self.assign_speaker_button.setVisible(visible and unknown)
        self.assign_speaker_button.setEnabled(writable)
        if unknown:
            assigned = self.state['reviews'][self.current].get('speaker_override')
            self.assign_speaker_button.setText('Zmień przypisanie…' if assigned else 'Przypisz mówcę…')
        # Both direct selection and a rebuilt, filtered list reach this point.
        audio = self.audio_views.get(tuple(indices), self.data['chunks'][indices[0]]) if visible else None
        if self.audio.chunk is not audio:
            self.audio.set_chunk(audio)
        context = self.data['chunks'][indices[0]].get('sentence_context') if visible else None
        if context and len(indices) > 1:
            context = context.get('group')
        self.update_sentence_context(context)
        self.exclude_fragment.setEnabled(bool(total) and writable)
        for widget in (self.text,self.preview):widget.setReadOnly(not writable or any_excluded)
        self.note.setReadOnly(not writable)
        self.restore.setEnabled(writable and not any_excluded)
        self.checked.setEnabled(writable and self.can_confirm_audio())
        if not visible:
            self.apply_proposal.setEnabled(False);self.decision.setEnabled(False)
        self.undo_review.setVisible(bool(checked) and writable)
        has_next = any(self.fragments.item(i).data(C.Qt.ItemDataRole.UserRole) > self.review_list_index()
                       for i in range(self.fragments.count()))
        self.finish_review.setText('Potwierdź odsłuch i przejdź dalej' if has_next else 'Potwierdź odsłuch')
        self.finish_review.setEnabled(bool(total) and not complete and not any_excluded and writable and self.can_confirm_audio())

    def update_sentence_context(self, context):
        if context is not self.sentence_context:
            self.sentence_context = context
            self.sentence_panel.setVisible(bool(context))
            if context:
                before, selected, after = (context[key] for key in ('before', 'selected', 'after'))
                self.sentence_label.setHtml(escape(before) + '<a name="fragment"></a><b>' +
                                            escape(selected) + '</b>' + escape(after))
                self.sentence_label.scrollToAnchor('fragment')
                self.sentence_play.setText('Odsłuchaj zdanie' if context['complete'] else 'Odsłuchaj kontekst')
            else:
                self.sentence_label.clear()
        self.sentence_play.setEnabled(bool(context) and self.audio.availability == 'verified')

    def play_sentence(self):
        if self.sentence_context and self.visible_selection():
            self.audio.play_context(self.sentence_context)

    def toggle_excluded(self):
        if not self.store or self.store.readonly or not self.state:return
        self.edit(excluded=not all(self.state['reviews'][i].get('excluded',False) for i in self.indices()))

    def check_next(self):
        if self.store and not self.store.readonly and self.finish_review.isEnabled() and self.can_confirm_audio(recheck=True):
            super().check_next()
    def show_fragment(self):
        if not self.data or not self.data['chunks']:return
        self.updating=True;indices=self.indices();cs=[self.data['chunks'][i] for i in indices];rs=[self.state['reviews'][i] for i in indices]
        text=combined(self.state,indices);a=min(c['start'] for c in cs);b=max(c['end'] for c in cs)
        self.heading.setText(self.data['title']);self.heading.setToolTip(self.data['title'])
        self.caption.setText(f"{short_time(a,b)} · {self.speaker_name(indices[0])}"+(f" · {len(indices)} odcinki" if len(indices)==2 else f" · {len(indices)} odcinków" if len(indices)>2 else ''))
        other=[]
        for group in self._groups:
            if set(indices)&set(group):continue
            parts=[self.data['chunks'][i] for i in group];start=min(c['start'] for c in parts);end=max(c['end'] for c in parts)
            if start<b and end>a:
                other.append(f"{short_time(start,end)} · {self.speaker_name(group[0])}: {combined(self.state,group)[:130]}")
        context='Inne wypowiedzi w tym czasie:\n'+'\n'.join(other) if other else ''
        self.neighbors.setText(context);self.neighbors.setToolTip(context);self.neighbors.setVisible(bool(other))
        if self.text.toPlainText()!=text:
            position=self.text.textCursor().position();self.text.setPlainText(text);cursor=self.text.textCursor();cursor.setPosition(min(position,qt_from_cp(text,len(text))));self.text.setTextCursor(cursor)
        count=sum(r['checked'] for r in rs)
        self.checked.setCheckState(C.Qt.CheckState.Checked if count==len(rs) else C.Qt.CheckState.PartiallyChecked if count else C.Qt.CheckState.Unchecked)
        self.checked.setText('Wypowiedź sprawdzona z nagraniem' if len(indices)>1 else 'Odcinek sprawdzony z nagraniem')
        self.note.setText(self.state['reviews'][self.current]['note']);self.note.setToolTip('Prywatna uwaga do bieżącego fragmentu. Aby zmienić uwagi do poszczególnych odcinków, wyłącz grupowanie wypowiedzi.')
        edits=self.edits();selected=self.proposal.currentData() if self.proposal_chunk_id==tuple(indices) else None
        self.proposal.blockSignals(True);self.proposal.clear();self.proposal.addItem('Ocena całej wypowiedzi' if len(indices)>1 else 'Ocena całego odcinka',None)
        parts=['TEKST ROZPOZNANY Z NAGRANIA (ASR)',''.join(c['source'] for c in cs)]
        flags=sorted({f for c in cs for f in c['flags']})
        if flags:parts+=['MIEJSCA DO SPRAWDZENIA','\n'.join(flags)]
        for n,e in enumerate(edits,1):
            history=any(e['edit_id'] in r.get('applied_edits',{}) for r in rs)
            state=' · w wyniku automatycznym' if e.get('status')=='applied' else ' · zapisano ręcznie' if history else ''
            self.proposal.addItem(f'{n}. {proposal_label(e)}{state}',e['edit_id'])
        self.proposal.setCurrentIndex(max(0,self.proposal.findData(selected)));self.proposal.blockSignals(False);self.proposal_chunk_id=tuple(indices)
        self.context.setPlainText('\n\n'.join(parts));self.proposal.setEnabled(bool(edits));self.decision.setEnabled(bool(edits) and not self.store.readonly)
        self.updating=False;self.show_decision()
        self.update_suggestion_panel()
        self.update_review_navigation()
    def edit(self,typing=False,**values):
        if self.updating or not self.state or not self.state['reviews'] or self.store.readonly or not self.visible_selection():return
        if values.get('checked') is True and not self.can_confirm_audio(recheck=True):return
        indices=self.indices()
        changes={}
        if 'text' in values:
            original=combined(self.state,indices)
            changes=distribute(self.data,self.state,indices,values['text'])
            if changes:
                a,b,_=minimal(original,values['text'])
                overridden={e['edit_id'] for e in self.edits() if self.pending_suggestion(e)
                            and any(a<=p['end'] and p['start']<=b for p in self.proposal_ranges(e))}
                for i in indices:
                    keys=overridden & {e['edit_id'] for e in self.data['chunks'][i]['changes']}
                    if keys:
                        row=changes.setdefault(i,copy.deepcopy(self.state['reviews'][i]))
                        row['user_overrides']=sorted(set(row.get('user_overrides',[]))|keys)
        else:
            targets=indices if set(values)&{'checked','decision','excluded'} else [self.current]
            for i in targets:
                before=self.state['reviews'][i];after=dict(before,**values)
                if before!=after:changes[i]=after
        if changes:self.undo.push(GroupChange(self,changes,typing))
    def restore_text(self):
        if not self.data or not self.store or self.store.readonly or not self.visible_selection():return
        indices=self.indices();text=''.join(self.data['chunks'][i]['text'] for i in indices)
        changes=distribute(self.data,self.state,indices,text)
        for i in indices:
            if self.state['reviews'][i].get('user_overrides'):
                changes.setdefault(i,copy.deepcopy(self.state['reviews'][i]))['user_overrides']=[]
        if changes:self.undo.push(GroupChange(self,changes))
    def show_decision(self):
        if not self.state or self.updating:return
        key=self.proposal.currentData();values=[]
        for i in self.indices():
            row=self.state['reviews'][i]
            if key and not any(e['edit_id']==key for e in self.data['chunks'][i]['changes']):continue
            values.append(row.get('edit_decisions',{}).get(key,'not_assessed') if key else row['decision'])
        value=values[0] if values and len(set(values))==1 else 'uncertain'
        self.decision.blockSignals(True);self.decision.setCurrentIndex(DECISIONS.index(value));self.decision.blockSignals(False);self.update_proposal_action()
    def assess(self,index):
        if self.updating or not self.state or self.store.readonly:return
        key=self.proposal.currentData();value=DECISIONS[index]
        if not key:self.edit(decision=value);return
        changes={}
        for i in self.indices():
            if not any(e['edit_id']==key for e in self.data['chunks'][i]['changes']):continue
            row=self.state['reviews'][i];decisions=dict(row.get('edit_decisions',{}));decisions[key]=value
            if decisions!=row.get('edit_decisions',{}):changes[i]=dict(row,edit_decisions=decisions)
        if changes:self.undo.push(GroupChange(self,changes))
    def proposal_ranges(self, edit):
        return candidates(self.data, self.state, self.indices(), edit)

    def pending_suggestion(self, edit):
        key = edit['edit_id']
        rows = [self.state['reviews'][i] for i in self.indices()]
        return (edit.get('status') != 'applied' and edit.get('kind') != 'invalid'
                and not any(r.get('edit_decisions', {}).get(key)=='rejected'
                            or key in r.get('applied_edits', {}) or key in r.get('user_overrides',[]) for r in rows))

    def direct_proposal(self, edit, plans):
        if len(plans) != 1 or edit.get('precise_anchor') is False:
            return False
        if {'anchor_not_unique', 'partial_word_anchor'} & set(edit.get('reasons', ())):
            return False
        plan = plans[0]
        for other in self.edits():
            if other['edit_id'] == edit['edit_id'] or not self.pending_suggestion(other):
                continue
            for overlap in self.proposal_ranges(other):
                if plan['start'] <= overlap['end'] and overlap['start'] <= plan['end']:
                    return False
        return True

    def refresh_suggestions(self):
        active = self.show_suggestions.isChecked() and bool(self.state)
        was_preview = self.views.currentWidget() is self.preview
        source = self.preview if was_preview else self.text
        scroll = source.verticalScrollBar().value()
        self.views.setCurrentWidget(self.preview if active else self.text)
        if not active:
            if was_preview:
                self.text.verticalScrollBar().setValue(scroll)
            self.highlight_proposal()
            return
        original = combined(self.state, self.indices())
        visible = []
        for edit in self.edits():
            if self.pending_suggestion(edit):
                plans = self.proposal_ranges(edit)
                if self.direct_proposal(edit, plans):
                    visible.append(plans[0])
        old_projection=self._projection
        source_text=source.toPlainText();source_cursor=source.textCursor()
        def source_position(position):
            value=cp_from_qt(source_text,position)
            return old_projection.source_position(value) if was_preview and old_projection else value
        caret=source_position(source_cursor.position());anchor=source_position(source_cursor.anchor())
        if self._preview_caret is not None:caret=anchor=self._preview_caret
        automatic=''.join(self.data['chunks'][i]['text'] for i in self.indices())
        projection=Projection(original,user_deletions(automatic,original)+visible);self._projection=projection
        manual=user_ranges(automatic,original)
        plain = G.QTextCharFormat()
        removal = G.QTextCharFormat()
        removal.setFontStrikeOut(True)
        addition = G.QTextCharFormat()
        addition.setFontUnderline(True)
        user=G.QTextCharFormat();user.setFontUnderline(True)
        if not self.high_contrast:
            removal.setForeground(G.QColor('#8E2424'))
            removal.setBackground(G.QColor('#FBECEC'))
            addition.setForeground(G.QColor('#256347'))
            addition.setBackground(G.QColor('#E8F3EC'))
            user.setForeground(G.QColor('#17496B'));user.setBackground(G.QColor('#DCEFFD'))
        user_removed=G.QTextCharFormat(user);user_removed.setFontStrikeOut(True);user_removed.setFontUnderline(False)
        self._preview_updating=True
        try:
            self.preview.setPlainText(projection.display)
            cursor=self.preview.textCursor()
            def format_range(a,b,style):
                cursor.setPosition(qt_from_cp(projection.display,a))
                cursor.setPosition(qt_from_cp(projection.display,b),G.QTextCursor.MoveMode.KeepAnchor)
                cursor.setCharFormat(style)
            for run in projection.runs:
                style={'removal':removal,'addition':addition,'user_removal':user_removed}.get(run['kind'],plain)
                format_range(run['left'],run['right'],style)
                if run['kind'] not in GHOSTS:
                    for a,b in manual:
                        lo,hi=max(a,run['start']),min(b,run['end'])
                        if lo<hi:format_range(run['left']+lo-run['start'],run['left']+hi-run['start'],user)
            cursor.setPosition(qt_from_cp(projection.display,projection.display_position(anchor)))
            cursor.setPosition(qt_from_cp(projection.display,projection.display_position(caret)),G.QTextCursor.MoveMode.KeepAnchor)
            self.preview.setTextCursor(cursor)
        finally:self._preview_updating=False
        self.preview.verticalScrollBar().setValue(scroll)
        self.highlight_proposal()
        self.preview.setAccessibleDescription(
            f'Wyróżniono {len(visible)} sugestii. Twoje poprawki są niebieskie. Inne sugestie są na liście pod edytorem.')

    def preview_changed(self,position,removed,added):
        if self._preview_updating or self.updating or not self._projection or not (removed or added):return
        if not self.store or self.store.readonly or self.preview.isReadOnly():return
        old=self._projection.display;new=self.preview.toPlainText()
        if old==new:return
        a=cp_from_qt(old,position);b=cp_from_qt(old,position+removed)
        x=cp_from_qt(new,position);y=cp_from_qt(new,position+added)
        value,caret=self._projection.replace(a,b,new[x:y])
        self._preview_caret=caret
        try:
            self.edit(text=value,typing=True)
            # Removing a ghost may leave the saved text unchanged.
            if self.preview.toPlainText()!=self._projection.display:self.refresh_suggestions()
        finally:self._preview_caret=None

    def select_next_suggestion(self):
        count=self.proposal.count()-1
        if count:self.proposal.setCurrentIndex(self.proposal.currentIndex()%count+1);self.focus_proposal()

    def selected_ranges(self):
        key=self.proposal.currentData()
        edit=next((e for e in self.edits() if e['edit_id']==key),None)
        if not edit:return []
        if any(key in self.state['reviews'][i].get('user_overrides',[]) for i in self.indices()):return []
        plans=self.proposal_ranges(edit)
        if plans:return [(p['start'],p['end']) for p in plans]
        result=[];offset=0
        for i in self.indices():
            row=self.state['reviews'][i];record=row.get('applied_edits',{}).get(key)
            if record and record['start'] is not None:result.append((offset+record['start'],offset+record['end']))
            offset+=len(row['text'])
        if result:return result
        if edit.get('status')=='applied' and edit.get('after'):
            base=''.join(self.data['chunks'][i]['text'] for i in self.indices());current=combined(self.state,self.indices())
            start=0
            while (start:=base.find(edit['after'],start))>=0:
                target=translate_range(base,current,start,start+len(edit['after']))
                if target:result.append(target)
                start+=max(1,len(edit['after']))
        if result:return result
        offset=0
        for i in self.indices():
            row=self.state['reviews'][i]
            if any(e['edit_id']==key for e in self.data['chunks'][i]['changes']):result.append((offset,offset+len(row['text'])))
            offset+=len(row['text'])
        return result

    def highlight_proposal(self):
        if not self.state or not self.data:return
        ranges=self.selected_ranges();key=self.proposal.currentData()
        for widget in (self.text,self.preview):
            content=widget.toPlainText();selections=[]
            selected=ranges
            if widget is self.preview and self._projection:
                selected=[(self._projection.display_position(a),self._projection.display_position(b)) for a,b in ranges]
                selected += [(r['left'],r['right']) for r in self._projection.runs if key and r['plan'] and r['plan']['edit_id']==key]
            offset=0;audio=[]
            for i in self.indices():
                c=self.data['chunks'][i];end=offset+len(self.state['reviews'][i]['text'])
                if c['start']<=self.audio.player.position()/1000<c['end']:
                    a,b=offset,end
                    if widget is self.preview and self._projection:a,b=self._projection.display_position(a),self._projection.display_position(b)
                    audio.append((a,b))
                offset=end
            for a,b in audio:
                extra=W.QTextEdit.ExtraSelection();extra.cursor=widget.textCursor()
                extra.cursor.setPosition(qt_from_cp(content,a));extra.cursor.setPosition(qt_from_cp(content,b),G.QTextCursor.MoveMode.KeepAnchor)
                extra.format.setUnderlineStyle(G.QTextCharFormat.UnderlineStyle.DotLine)
                selections.append(extra)
            for a,b in selected:
                extra=W.QTextEdit.ExtraSelection();extra.cursor=widget.textCursor()
                extra.cursor.setPosition(qt_from_cp(content,a));extra.cursor.setPosition(qt_from_cp(content,b),G.QTextCursor.MoveMode.KeepAnchor)
                if not self.high_contrast:extra.format.setBackground(G.QColor('#FFF0AC'))
                extra.format.setUnderlineStyle(G.QTextCharFormat.UnderlineStyle.SingleUnderline)
                selections.append(extra)
            widget.setExtraSelections(selections)

    def focus_proposal(self):
        self.highlight_proposal()
        ranges=self.selected_ranges()
        if not ranges:return
        widget=self.views.currentWidget();position=ranges[0][0]
        if widget is self.preview and self._projection:position=self._projection.display_position(position)
        cursor=widget.textCursor();cursor.setPosition(qt_from_cp(widget.toPlainText(),position))
        widget.setTextCursor(cursor);widget.ensureCursorVisible()

    def update_proposal_action(self):
        edit=next((e for e in self.edits() if e['edit_id']==self.proposal.currentData()),None) if self.data else None
        enabled=bool(edit and self.store and not self.store.readonly and self.pending_suggestion(edit)
                     and not any(self.state['reviews'][i].get('excluded',False) for i in self.indices())
                     and edit.get('before')!=edit.get('after'))
        self.apply_proposal.setEnabled(enabled)
        self.reject_suggestion.setEnabled(enabled)
        self.show_suggestions.setEnabled(bool(self.state))
        self.next_suggestion.setEnabled(bool(self.edits()))
        plans = self.proposal_ranges(edit) if enabled else []
        direct = enabled and self.direct_proposal(edit, plans)
        self.apply_proposal.setText('Zastosuj sugestię' if direct or not enabled else 'Sprawdź miejsce zmiany…')
        message='Wybierz sugestię, którą chcesz zastosować.' if self.edits() else 'W tym fragmencie nie ma sugestii.'
        if direct:message='Sugestia ma jedno miejsce w bieżącym tekście.'
        elif enabled:message='Sprawdź kontekst i wskaż zakres zmiany.'
        elif edit and edit.get('status')=='applied':message='Zmiana jest już w wyniku automatycznym.'
        elif edit and any(edit['edit_id'] in self.state['reviews'][i].get('user_overrides',[]) for i in self.indices()):message='W tym miejscu obowiązuje Twoja poprawka.'
        self.proposal_status.setText(message)
        self.refresh_suggestions()
    def apply_selected_proposal(self):
        if not self.store or self.store.readonly or not self.state or not self.visible_selection():return
        if any(self.state['reviews'][i].get('excluded',False) for i in self.indices()):return
        edit=next((e for e in self.edits() if e['edit_id']==self.proposal.currentData()),None)
        if not edit or not self.pending_suggestion(edit):return
        data,state,store=self.data,self.state,self.store;indices=list(self.indices());original=combined(state,indices)
        plans = self.proposal_ranges(edit)
        plan = plans[0] if self.direct_proposal(edit, plans) else self.choose_application(edit, indices, plans)
        if plan is None:return
        if (self.data is not data or self.state is not state or self.store is not store or not self.visible_selection()
                or self.indices()!=indices or combined(state,indices)!=original):return
        exact = any((plan['start'],plan['end'],plan['text']) == (p['start'],p['end'],p['text']) for p in plans)
        changes = distribute(data,state,indices,plan['text'],edit['edit_id'] if exact else None)
        if exact and changes:
            key = edit['edit_id']
            prefix, _, _ = minimal(edit['before'], edit['after'])
            start = plan['start'] - prefix
            stop = start + len(edit['after'])
            offset = 0
            for i in indices:
                row = changes.get(i, state['reviews'][i])
                if any(e['edit_id']==key for e in data['chunks'][i]['changes']):
                    row = changes.setdefault(i, copy.deepcopy(row))
                    row['edit_decisions'][key] = 'accepted'
                    if offset <= start <= stop <= offset + len(row['text']) and plan['text'][start:stop] == edit['after']:
                        row['applied_edits'][key] = dict(start=start-offset, end=stop-offset)
                offset += len(row['text'])
        if changes:self.undo.push(GroupChange(self,changes))
    def choose_application(self,edit,indices,plans):
        original=combined(self.state,indices);dialog=W.QDialog(self);dialog.setWindowTitle('Zastosuj sugestię w wypowiedzi');dialog.resize(800,650)
        box=W.QVBoxLayout(dialog);info=W.QLabel(proposal_label(edit)+'\nWskaż miejsce i sprawdź podgląd zmiany.');info.setWordWrap(True);info.setTextFormat(C.Qt.TextFormat.PlainText);box.addWidget(info)
        choices=ChoiceBox();choices.addItem('Wskaż zakres ręcznie',None)
        for n,plan in enumerate(plans,1):choices.addItem(f"{n}. …{original[max(0,plan['start']-45):min(len(original),plan['end']+45)]}…",plan)
        box.addWidget(choices);box.addWidget(W.QLabel('Bieżący tekst — możesz zaznaczyć zakres do zmiany'))
        current=W.QPlainTextEdit(original);current.setReadOnly(True);box.addWidget(current,1)
        replacement=W.QPlainTextEdit();replacement.setMaximumHeight(80);box.addWidget(W.QLabel('Wstaw w wybranym miejscu'));box.addWidget(replacement)
        select=W.QPushButton('Użyj zaznaczonego zakresu');box.addWidget(select)
        preview=W.QPlainTextEdit();preview.setReadOnly(True);box.addWidget(W.QLabel('Wynik w całej wypowiedzi'));box.addWidget(preview,1)
        boundaries=W.QLabel('Odcinki objęte zmianą '+', '.join(self.data['chunks'][i]['time'] for i in indices));boundaries.setWordWrap(True);box.addWidget(boundaries)
        buttons=W.QDialogButtonBox();apply=buttons.addButton('Zastosuj zmianę',W.QDialogButtonBox.ButtonRole.AcceptRole);cancel=buttons.addButton('Anuluj',W.QDialogButtonBox.ButtonRole.RejectRole);cancel.setDefault(True);apply.setAutoDefault(False);box.addWidget(buttons)
        chosen={'range':None,'result':None}
        def update():
            target=chosen['range'];apply.setEnabled(target is not None)
            if target is not None:
                a,b=target;new=original[:a]+replacement.toPlainText()+original[b:];chosen['result']=dict(text=new,start=a,end=b);preview.setPlainText(new);apply.setEnabled(new!=original)
        def choice():
            plan=choices.currentData();select.setEnabled(plan is None)
            if plan:
                chosen['range']=(plan['start'],plan['end']);replacement.setPlainText(plan['after'])
                cursor=current.textCursor();cursor.setPosition(qt_from_cp(original,plan['start']));cursor.setPosition(qt_from_cp(original,plan['end']),G.QTextCursor.MoveMode.KeepAnchor);current.setTextCursor(cursor)
            else:
                chosen['range']=None;replacement.setPlainText(edit.get('after',''));preview.clear()
            update()
        def manual():
            cursor=current.textCursor();chosen['range']=(cp_from_qt(original,cursor.selectionStart()),cp_from_qt(original,cursor.selectionEnd()));update()
        choices.currentIndexChanged.connect(choice);select.clicked.connect(manual);replacement.textChanged.connect(update);buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject)
        select.setAutoDefault(False);choices.setCurrentIndex(1 if len(plans)==1 else 0);choice();cancel.setDefault(True);cancel.setFocus()
        return chosen['result'] if dialog.exec()==W.QDialog.DialogCode.Accepted else None
    def resizeEvent(self,event):
        super().resizeEvent(event)
        compact=self.height()<650
        self.setStyleSheet('QPushButton { padding: 3px 8px; } QComboBox, QLineEdit { padding: 3px; }' if compact else '')
        self.layout().setContentsMargins(6 if compact else 12,4 if compact else 12,6 if compact else 12,4 if compact else 12)
        self.layout().setSpacing(4 if compact else 6)
        self.update_suggestion_panel()
    def highlight_audio(self,position):
        self.highlight_proposal()
