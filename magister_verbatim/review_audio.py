"""Local-only playback of the preserved project timeline and original channels."""
from PySide6 import QtCore as C,QtWidgets as W
from PySide6.QtMultimedia import QMediaPlayer,QAudioOutput,QMediaDevices
from .audio import audio_file_identity
from .choice import ChoiceBox
from .core import AppError, require_local
from .review_spans import short_time

class ReviewAudio(W.QWidget):
    availability_changed=C.Signal(str)

    def __init__(self,parent=None):
        super().__init__(parent)
        self.player=QMediaPlayer(self);self.output=QAudioOutput(self);self.player.setAudioOutput(self.output)
        self.devices=QMediaDevices(self);self.devices.audioOutputsChanged.connect(self.refresh_devices)
        self.begin=0;self.end=0;self.playing_requested=False;self.chunk=None
        self.context_range = None
        self.availability='missing';self.source_error=''
        box=W.QVBoxLayout(self);box.setContentsMargins(0,0,0,0)
        row=W.QHBoxLayout();box.addLayout(row)
        self.play=W.QPushButton('Odtwórz lub wstrzymaj');self.play.clicked.connect(self.toggle);row.addWidget(self.play)
        self.back=W.QPushButton('−5 s');self.back.clicked.connect(lambda:self.player.setPosition(max(self.begin,self.player.position()-5000)));row.addWidget(self.back)
        self.source=ChoiceBox();self.source.setAccessibleName('Ścieżka do odsłuchu');self.source.currentIndexChanged.connect(self.change_source);row.addWidget(self.source,1)
        self.source.setSizeAdjustPolicy(W.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.source.setMinimumContentsLength(12)
        self.loop=W.QCheckBox('Powtarzaj fragment');row.addWidget(self.loop)
        self.speed = ChoiceBox()
        speed_label = W.QLabel('Prędkość odtwarzania')
        speed_label.setBuddy(self.speed)
        self.speed.setAccessibleName(speed_label.text())
        for rate in (0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0):
            self.speed.addItem(f'{rate:g}'.replace('.', ',')+'×', rate)
        self.speed.setCurrentIndex(self.speed.findData(1.0))
        self.speed.currentIndexChanged.connect(lambda: self.player.setPlaybackRate(self.speed.currentData()))
        row.addWidget(speed_label)
        row.addWidget(self.speed)
        self.speed.setEnabled(False)
        second=W.QHBoxLayout();box.addLayout(second)
        self.seek=W.QSlider(C.Qt.Orientation.Horizontal);self.seek.setAccessibleName('Pozycja w nagraniu');self.seek.sliderMoved.connect(self.player.setPosition);second.addWidget(self.seek,1)
        self.device=ChoiceBox();self.device.setAccessibleName('Urządzenie odtwarzania');self.device.currentIndexChanged.connect(self.set_device);self.device.setMaximumWidth(220);second.addWidget(self.device)
        self.status=W.QLabel('Wybierz fragment do odsłuchu.');self.status.setWordWrap(True);box.addWidget(self.status)
        self.player.positionChanged.connect(self.position_changed)
        self.player.durationChanged.connect(lambda n:self.seek.setRange(self.begin,min(self.end,n) if n else self.end))
        self.player.mediaStatusChanged.connect(self.media_status)
        self.player.errorOccurred.connect(self.media_error)
        self.refresh_devices()
    def refresh_devices(self):
        previous=self.output.device().id();self.player.pause()
        self.device.blockSignals(True);self.device.clear()
        outputs=QMediaDevices.audioOutputs()
        for device in outputs:self.device.addItem(device.description(),device)
        index=next((i for i,d in enumerate(outputs) if d.id()==previous),0)
        self.device.setCurrentIndex(index);self.device.blockSignals(False);self.set_device()
        if not outputs:self.status.setText('Brak urządzenia dźwiękowego. Podłącz słuchawki lub głośniki.')
    def set_device(self):
        device=self.device.currentData()
        if device is not None:self.player.pause();self.output.setDevice(device)
    def set_sources(self,sources):
        self.source.blockSignals(True);self.source.clear()
        for entry in sources:
            url=C.QUrl(entry['url'])
            if not url.isLocalFile():continue
            try:path=require_local(url.toLocalFile())
            except Exception:continue
            self.source.addItem(entry['label'],dict(entry,path=str(path)))
        self.source.blockSignals(False)
        self.change_source()

    def update_status(self):
        if self.source_error:
            self.status.setText(self.source_error)
        elif self.context_range is not None:
            context = self.context_range
            label = 'Zdanie' if context['complete'] else 'Kontekst'
            self.status.setText(label + ' ' + short_time(context['start'], context['end']))
        elif self.chunk:
            self.status.setText('Odcinek '+self.chunk['time']+' · z dodatkowym kontekstem ±1,2 s')
        else:
            self.status.setText('Wybierz fragment do odsłuchu.')

    def set_availability(self, status, message=''):
        self.availability=status;self.source_error=message
        for widget in (self.play,self.seek,self.back,self.loop,self.speed):
            widget.setEnabled(status=='verified')
        self.update_status()
        self.availability_changed.emit(status)

    def invalidate(self, status, message):
        self.playing_requested=False
        self.availability=status
        self.player.stop()
        self.player.setSource(C.QUrl())
        self.set_availability(status, message)

    def set_chunk(self,chunk):
        self.playing_requested=False;self.player.pause();self.chunk=chunk
        self.context_range = None
        self.play.setEnabled(bool(chunk) and self.availability=='verified')
        if chunk is None:
            self.begin=self.end=0
            self.seek.setRange(0,0)
            self.update_status()
            return
        self.set_range(chunk['start'] - 1.2, chunk['end'] + 1.2)

    def set_range(self, start, end):
        self.begin = max(0, round(start * 1000))
        self.end = round(end * 1000)
        self.seek.setRange(self.begin, self.end)
        self.player.setPosition(self.begin)
        self.update_status()

    def play_context(self, context):
        if context['end'] <= context['start'] or not self.can_play():
            return
        self.player.pause()
        self.context_range = context
        self.set_range(context['start'], context['end'])
        self.playing_requested = True
        self.player.play()

    def verified_source(self, entry):
        try:
            identity=audio_file_identity(entry['path'],entry.get('sha256'),entry.get('identity'))
        except AppError as error:
            if error.code=='REVIEW_AUDIO_CHANGED':
                self.invalidate('mismatch','Nagranie zmieniło się od ostatniego zapisu. Program pokazuje wcześniej zapisane poprawki i potwierdzenia.')
            else:
                self.invalidate('missing','Nagranie jest niedostępne. Sprawdź lokalizację pliku.')
            return False
        except OSError:
            self.invalidate('missing','Nagranie jest niedostępne. Sprawdź lokalizację pliku.')
            return False
        if entry.get('identity')!=identity:
            entry['identity']=identity
            self.source.setItemData(self.source.currentIndex(),entry)
        return True

    def change_source(self):
        self.playing_requested=False;self.availability='loading'
        self.player.stop();self.player.setSource(C.QUrl())
        entry=self.source.currentData()
        if not entry:
            self.set_availability('missing','Nie znaleziono nagrania. Nadal możesz edytować tekst.')
            return
        if self.verified_source(entry):
            self.set_availability('verified')
            self.player.setSource(C.QUrl.fromLocalFile(entry['path']))
            self.player.setPosition(self.begin)

    def can_play(self):
        entry = self.source.currentData()
        return bool(self.chunk and entry and self.availability == 'verified'
                    and not self.player.source().isEmpty() and self.verified_source(entry))

    def toggle(self):
        if not self.can_play():return
        if self.player.playbackState()==QMediaPlayer.PlaybackState.PlayingState:
            self.playing_requested=False;self.player.pause();return
        if self.player.position()<self.begin or self.player.position()>=self.end:self.player.setPosition(self.begin)
        self.playing_requested=True
        self.player.play()
    def position_changed(self,position):
        if not self.seek.isSliderDown():self.seek.setValue(position)
        if self.availability=='verified' and self.end and position>=self.end and self.player.playbackState()==QMediaPlayer.PlaybackState.PlayingState:
            if self.loop.isChecked():self.player.setPosition(self.begin)
            elif self.context_range is not None:
                self.set_chunk(self.chunk)
            else:self.playing_requested=False;self.player.pause()

    def media_error(self,*args):
        if self.availability=='verified':
            self.invalidate('missing','Nie udało się odtworzyć nagrania. Sprawdź plik oraz głośniki lub słuchawki.')

    def media_status(self,status):
        if self.availability!='verified':return
        if status==QMediaPlayer.MediaStatus.LoadedMedia:self.player.setPosition(self.begin)
        if status==QMediaPlayer.MediaStatus.EndOfMedia and self.playing_requested and self.loop.isChecked():
            self.player.setPosition(self.begin);self.player.play()
        elif status==QMediaPlayer.MediaStatus.EndOfMedia and self.context_range is not None:
            self.set_chunk(self.chunk)
