"""Offline regression checks for punctuation in automatic editing."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from magister_verbatim.editing import apply_edits, guard_composition, inspect_edit
from magister_verbatim.fidelity import rejection_reasons


def surface(text, before, after):
    return inspect_edit(text, dict(kind='surface', before=before, after=after), 'conservative')


class FidelityChecks(unittest.TestCase):
    def test_existing_stop_outside_anchor(self):
        text = 'Zapłacono 17 złotych. Potem wyszliśmy.'
        edit = surface(text, 'złotych', 'złotych.')
        self.assertEqual(edit['status'], 'proposed')
        self.assertIn('terminal_punctuation_collision', edit['reasons'])
        self.assertEqual(apply_edits(text, [edit]), text)

    def test_punctuation_and_existing_asr_marks(self):
        for text in ('Czekaj... Potem wyszliśmy', 'Widać np. Koty i psy',
                     'Naprawdę?! Tak!?', 'Uszkodzony zapis.. Potem wyszliśmy'):
            with self.subTest(text=text):
                self.assertEqual(surface(text, text, text + '.')['status'],
                                 'proposed' if text.endswith('?') else 'applied')
        for mark in ('..', '. .', '.?', '?.', '!.', '.!', '.…', '….', '....'):
            with self.subTest(mark=mark):
                self.assertIn('terminal_punctuation_collision',
                              rejection_reasons('Koniec', 'Koniec' + mark))

    def test_negation_still_requires_review(self):
        edit = surface('Nie, czekaj', 'Nie, czekaj', 'Nie czekaj')
        self.assertEqual(edit['status'], 'proposed')
        self.assertIn('negation_punctuation_changed', edit['reasons'])

    def test_adjacent_edits_checked_together(self):
        text = 'Zapłacono 17 złotych Potem wyszliśmy'
        edits = [surface(text, 'złotych', 'złotych.'),
                 surface(text, ' Potem', '. Potem')]
        self.assertEqual([x['status'] for x in edits], ['applied', 'applied'])
        guard_composition(text, edits)
        self.assertEqual([x['status'] for x in edits], ['applied', 'proposed'])
        self.assertIn('combined_edit_guard', edits[1]['reasons'])
        self.assertEqual(apply_edits(text, edits), 'Zapłacono 17 złotych. Potem wyszliśmy')


    def test_removed_collision_does_not_hide_new_one(self):
        text = 'Wstęp.. Zapłacono 17 złotych Potem wyszliśmy'
        edits = [surface(text, 'Wstęp..', 'Wstęp.'),
                 surface(text, 'złotych', 'złotych.'),
                 surface(text, ' Potem', '. Potem')]
        self.assertEqual([x['status'] for x in edits], ['applied', 'applied', 'applied'])
        guard_composition(text, edits)
        self.assertEqual([x['status'] for x in edits], ['applied', 'applied', 'proposed'])
        self.assertIn('terminal_punctuation_collision', edits[2]['reasons'])


if __name__ == '__main__':
    unittest.main()
