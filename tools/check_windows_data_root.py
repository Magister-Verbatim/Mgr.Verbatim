"""Exercise Windows startup registration without changing the user's registry."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import winreg

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from magister_verbatim import PRODUCT_ID, data_location
from magister_verbatim.core import AppError


class RegistrationTests(unittest.TestCase):
    def setUp(self):
        changes = ExitStack()
        self.addCleanup(changes.close)
        local = changes.enter_context(TemporaryDirectory())
        changes.enter_context(patch.dict(os.environ, LOCALAPPDATA=local))
        os.environ.pop('MAGISTER_VERBATIM_HOME', None)
        changes.enter_context(patch.object(winreg, 'CreateKeyEx'))
        self.write_key = changes.enter_context(patch.object(winreg, 'SetValueEx'))
        self.root = Path(local) / 'MagisterVerbatim'
        self.marker = self.root / '.magister-verbatim-data.json'
        data_location.register_root()
        self.owner = json.loads(self.marker.read_bytes())
        self.assertEqual(self.owner['application'], PRODUCT_ID)
        self.marker.unlink()
        self.write_key.reset_mock()

    def legacy_files(self):
        cache = self.root / 'cache/matplotlib'
        cache.mkdir(parents=True)
        font = cache / 'fontlist-v3.11.0.json'
        font.write_text('{}')
        run_id = 'run_' + 'a' * 32
        job = self.root / 'self_tests' / ('selftest_' + run_id[-12:])
        job.mkdir(parents=True)
        config = job / 'config.snapshot.json'
        config.write_text(json.dumps(dict(self_test=True, product_id=PRODUCT_ID, run_id=run_id)))
        (job / 'manifest.json').write_text(json.dumps(dict(artifact_type='manifest', run_id=run_id)))
        return font, config

    def denied(self):
        with self.assertRaises(AppError) as raised:
            data_location.register_root()
        self.assertEqual(raised.exception.code, 'DATA_ROOT')
        self.write_key.assert_not_called()

    def test_self_tests_and_font_cache_survive_registration_and_restart(self):
        files = self.legacy_files()
        before = [f.read_bytes() for f in files]
        with patch.object(data_location, '_folder_owner_sid', return_value=self.owner['user_sid']):
            data_location.register_root()
        self.assertEqual(json.loads(self.marker.read_bytes()), self.owner)
        with patch.object(data_location, '_startup_remnants', side_effect=AssertionError):
            data_location.register_root()
        self.assertEqual([f.read_bytes() for f in files], before)

    def test_unrelated_data_is_not_adopted(self):
        self.legacy_files()
        (self.root / 'notes.txt').touch()
        self.denied()
        self.assertFalse(self.marker.exists())

    def test_custom_path_is_not_adopted(self):
        self.legacy_files()
        with patch.dict(os.environ, MAGISTER_VERBATIM_HOME=str(self.root), LOCALAPPDATA=str(self.root.parent/'other')):
            self.denied()

    def test_other_account_is_not_adopted(self):
        self.legacy_files()
        with patch.object(data_location, '_folder_owner_sid', return_value='S-1-0-0'):
            self.denied()

    def test_marker_takes_precedence_over_remnants(self):
        self.legacy_files()
        for data in (b'{', json.dumps(dict(self.owner, user_sid='S-1-0-0')).encode()):
            self.marker.write_bytes(data)
            self.denied()
            self.assertEqual(self.marker.read_bytes(), data)

    def test_non_test_recording_is_not_adopted(self):
        _, config = self.legacy_files()
        cfg = json.loads(config.read_bytes())
        cfg['self_test'] = False
        config.write_text(json.dumps(cfg))
        with patch.object(data_location, '_folder_owner_sid', return_value=self.owner['user_sid']):
            self.denied()

    def test_cache_junction_is_not_adopted(self):
        import _winapi
        elsewhere = self.root.parent / 'other'
        elsewhere.mkdir()
        _winapi.CreateJunction(str(elsewhere), str(self.root / 'cache'))
        self.denied()
        self.assertEqual(list(elsewhere.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
