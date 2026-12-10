"""Regression checks for read-only context and loop warnings in Kontrola."""

import copy
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import wave

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from magister_verbatim.merge import group_words
from magister_verbatim.review import review_data
from magister_verbatim.review_context import sentence_contexts
from magister_verbatim.review_loops import loop_warnings
from magister_verbatim.review_state import fresh, validate

BASE_FINGERPRINT = '01d07cda31c1b72c1e8e7345dfac31c54176886358016e28c5be258384996fd3'
BASE_CONTENT_FINGERPRINT = 'ceba3e88f1750a1f62f3ccc4a448a2b50597f0878fd4b30845eac4e474f379d0'


def transcript():
    words = []

    def word(text, start, end, speaker, segment):
        words.append(dict(word_id=f'w{len(words):04}', text=' ' + text, start=start,
                          end=end, speaker_id=speaker, segment_id=segment,
                          source_channel='working_mix', flags=[]))

    word('Wstęp.', 0.1, 0.7, 'A', 's1')
    word('To', 2.0, 2.9, 'A', 's2')
    word('jest', 2.9, 3.6, 'A', 's2')
    word('próba', 3.6, 3.9, 'unknown', 's2')
    word('dla', 3.9, 4.8, 'B', 's2')
    word('programu?', 4.8, 6.0, 'B', 's2')
    phrase = 'gdy tylko znowu zobaczę ten sygnał'.split()
    for index, token in enumerate(phrase * 5):
        # Model aligns the tail of the generated loop to the same instant.
        start = 10 + min(index, 6) / 4
        end = 10 + min(index + 1, 6) / 4
        word(token, start, end, 'A', 's3')
    word('Tak,', 19.0, 19.25, 'B', 's4')
    word('tak.', 19.25, 19.5, 'B', 's4')
    return dict(artifact_id='transcript_fixture', run_id='run_fixture',
                data=dict(words=words, turns=group_words(words, False),
                          speakers_by_first_occurrence=['A', 'B']))


class ReviewChecks(unittest.TestCase):
    def setUp(self):
        self.transcript = transcript()
        # A non-audio suffix keeps the baseline independent of files in the CWD.
        self.config = {'source_path': 'synthetic-context-review.invalid'}
        self.view = review_data(self.transcript, None, self.config)

    def test_existing_manual_review(self):
        # Reference signatures produced by 0.6.1 before context/loop annotations.
        self.assertEqual(self.view['fingerprint'], BASE_FINGERPRINT)
        self.assertEqual(self.view['content_fingerprint'], BASE_CONTENT_FINGERPRINT)
        state = fresh(self.view)
        row = next(r for r in state['reviews'] if r['text'] == 'próba')
        row.update(text='próba ręczna', checked=True, note='Zapis badacza')
        self.assertEqual(validate(state, self.view), state)
        original = transcript()
        self.assertEqual(self.transcript, original)

    def test_warnings_only_on_loop(self):
        flagged = [c for c in self.view['chunks']
                   if any('Możliwe zapętlenie ASR' in flag for flag in c['flags'])]
        expected = [c for c in self.view['chunks'] if c['source'].startswith('gdy tylko')]
        self.assertTrue(expected)
        self.assertEqual(flagged, expected)
        warning = next(f for f in flagged[0]['flags'] if 'Możliwe zapętlenie ASR' in f)
        self.assertIn('5', warning)
        self.assertIn('24', warning)

    def test_loops_across_gaps_speakers_and_channels_do_not_count(self):
        phrase = 'czy to jest powtórzenie'.split()
        for boundary in ('gap', 'speaker_id', 'source_channel'):
            with self.subTest(boundary=boundary):
                words = []
                for i, token in enumerate(phrase * 4):
                    start = i / 4 + (4 if boundary == 'gap' and i >= 8 else 0)
                    item = dict(word_id=str(i), text=token, start=start, end=start + .25)
                    if boundary != 'gap':
                        item[boundary] = 'first' if i < 8 else 'second'
                    words.append(item)
                self.assertEqual(loop_warnings(words), {})
        untimed = [dict(word_id=str(i), text=token) for i, token in enumerate(phrase * 4)]
        self.assertEqual(set(loop_warnings(untimed)), {w['word_id'] for w in untimed})
        self.assertFalse(loop_warnings(untimed[:8]))

    def test_unpunctuated_context_stays_on_its_track_and_side_of_a_pause(self):
        words = [
            dict(word_id='a0', text='wcześniej', start=0, end=1, source_channel='left'),
            dict(word_id='a1', text='początek', start=8, end=8.5, source_channel='left'),
            dict(word_id='b1', text='inny', start=8.5, end=9, source_channel='right'),
            dict(word_id='a2', text='środek', start=9, end=10, source_channel='left'),
            dict(word_id='a3', text='koniec', start=10, end=11, source_channel='left'),
        ]
        context, = sentence_contexts([dict(word_ids=['a2'], source_turn_id='t1')], words)
        self.assertEqual(context['before'] + context['selected'] + context['after'], 'początek środek koniec')
        self.assertEqual((context['start'], context['end'], context['complete']), (8, 11, False))

    def test_context_playback_keeps_selection_and_manual_edits(self):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PySide6.QtMultimedia import QMediaPlayer
        from PySide6.QtWidgets import QApplication
        from magister_verbatim.core import sha
        from magister_verbatim.audio import audio_file_identity
        from magister_verbatim.review_utterance import UtteranceEditor

        app = QApplication.instance() or QApplication([])
        with TemporaryDirectory() as folder:
            path = Path(folder, 'sample.wav').resolve()
            with wave.open(str(path), 'wb') as audio:
                audio.setparams((1, 2, 8000, 0, 'NONE', 'not compressed'))
                audio.writeframes(bytes(20 * 8000 * 2))
            digest = sha(path)
            checks = {'mix': dict(status='verified', sha256=digest,
                                  identity=audio_file_identity(path, digest))}
            data = review_data(self.transcript, None, {'source_path': str(path)}, audio_checks=checks)
            state = fresh(data)
            position = next(i for i, r in enumerate(state['reviews']) if r['text'] == 'próba')
            state['position'] = position
            state['reviews'][position].update(text='poprawka ręczna', note='Do wyjaśnienia')
            editor = UtteranceEditor()
            store = SimpleNamespace(state=state, readonly=False, recovery_message='', close=lambda: None)
            try:
                self.assertTrue(editor.bind(data, store))
                before = copy.deepcopy(editor.state)
                self.assertEqual(editor.text.toPlainText(), 'poprawka ręczna')
                self.assertFalse(editor.sentence_panel.isHidden())
                self.assertTrue(editor.sentence_label.isReadOnly())
                self.assertEqual(editor.sentence_label.toPlainText(), 'To jest próba dla programu?')
                ordinary = editor.audio.begin, editor.audio.end
                with patch.object(editor.audio, 'verified_source', return_value=False), \
                        patch.object(editor.audio.player, 'play') as play:
                    editor.sentence_play.click()
                    play.assert_not_called()
                with patch.object(editor.audio.player, 'play') as play:
                    editor.sentence_play.click()
                    play.assert_called_once()
                self.assertEqual((editor.audio.begin, editor.audio.end), (2000, 6000))
                with patch.object(editor.audio.player, 'playbackState', return_value=QMediaPlayer.PlaybackState.PlayingState):
                    editor.audio.position_changed(editor.audio.end)
                self.assertEqual((editor.audio.begin, editor.audio.end), ordinary)
                self.assertEqual(editor.current, position)
                self.assertEqual(editor.state, before)
                with patch.object(editor.audio.player, 'play'):
                    editor.sentence_play.click()
                    editor.fragments.setCurrentRow(editor.fragments.currentRow() + 1)
                self.assertNotEqual(editor.current, position)
                self.assertIsNone(editor.audio.context_range)
                self.assertEqual(editor.state['reviews'], before['reviews'])
            finally:
                # Row navigation schedules a position save; this store is in memory.
                editor.timer.stop()
                editor.dirty = False
                editor.clear_project()
                editor.deleteLater()
                app.processEvents()


if __name__ == '__main__':
    unittest.main()
