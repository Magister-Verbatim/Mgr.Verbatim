"""Verify project-folder renames without changing saved run and queue paths."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from magister_verbatim.core import AppError, now, uid, write_json
from magister_verbatim import project_catalog as catalog
from magister_verbatim import queue_state


class ProjectNames(unittest.TestCase):
    def setUp(self):
        self.data = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.object(catalog, 'home', return_value=self.data))
        self.enterContext(patch.object(queue_state, 'home', return_value=self.data))
        self.projects = self.data / 'named-projects'

    def assert_error(self, code, operation, *args, **kwargs):
        with self.assertRaises(AppError) as caught:
            operation(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)

    def test_move_entire_folder_and_keep_recordings(self):
        project = catalog.create_project('Badanie pierwsze')
        project_id = project['id']
        parent = self.projects / project_id
        old = parent / project['name']
        (old / 'notes.txt').write_text('notes', encoding='utf-8')
        source = str(self.data / 'rec.wav')
        project = catalog.edit_recordings(project_id, add=[dict(path=source)])
        name = 'Badanie: drugie'
        self.assert_error('PROJECT_NAME', catalog.rename_project, project_id, name)
        name = 'Badanie drugie'
        updated = catalog.rename_project(project_id, name, expected_name=project['name'])
        self.assertFalse(old.exists())
        self.assertEqual((parent / name / 'notes.txt').read_text(encoding='utf-8'), 'notes')
        self.assertEqual(catalog.read_project(project_id), updated)
        self.assertEqual(updated['recordings'], project['recordings'])
        uppercase = name.upper()
        catalog.rename_project(project_id, uppercase)
        self.assertEqual(catalog.read_project(project_id)['name'], uppercase)

    def test_uniqueness_and_validation(self):
        project = catalog.create_project('  Żółć  ')
        other = catalog.create_project('Inny')
        self.assertEqual(project['name'], 'Żółć')
        self.assert_error('PROJECT_NAME_TAKEN', catalog.create_project, 'z\u0307o\u0301łc\u0301')
        self.assert_error('PROJECT_NAME_TAKEN', catalog.rename_project, other['id'], ' żÓŁĆ ')
        self.assert_error('PROJECT_CHANGED', catalog.rename_project, other['id'], 'Nowa', expected_name='Stara')
        for invalid in ('', '.', '..', 'NUL.txt', 'LPT²', 'COM1 .txt', 'bad\\name', 'bad/name', 'bad|name',
                        'bad\x00name', 'final.', 'a'*121, 'ą'*100+'📁'*14):
            with self.subTest(invalid=invalid):
                self.assert_error('PROJECT_NAME', catalog.create_project, invalid)
        self.assertEqual(catalog.read_project(other['id']), other)

    def test_existing_folder_is_never_replaced(self):
        project = catalog.create_project('First')
        collision = self.projects / project['id'] / 'Second'
        collision.mkdir()
        self.assert_error('PROJECT_NAME_TAKEN', catalog.rename_project, project['id'], 'Second')
        self.assertTrue(collision.is_dir())
        self.assertEqual(catalog.read_project(project['id']), project)

    def test_existing_duplicate_projects_can_be_given_unique_names(self):
        first_id, second_id = uid('project'), uid('project')
        for project_id in (first_id, second_id):
            write_json(self.projects / (project_id+'.json'),
                       dict(schema_version=1, id=project_id, name='Wspólny', created_at=now(), recordings=[]))
        self.assertEqual({project['id'] for project in catalog.list_projects()}, {first_id, second_id})
        self.assert_error('PROJECT_NAME_TAKEN', catalog.create_project, 'WSPÓLNY')
        catalog.rename_project(first_id, 'Odrębny')
        self.assertEqual({project['name'] for project in catalog.list_projects()}, {'Wspólny', 'Odrębny'})

    def test_migrate_legacy_manifest_keep_old_queue_and_retry_failed_move(self):
        project_id = uid('project')
        legacy = self.projects / (project_id+'.json')
        source = str(self.data / 'rec.wav')
        run = self.data / 'outputs' / 'rec_0123456789ab'
        queue_id = uid('queue')
        queue = dict(artifact_type='queue', run_id=queue_id, created_at=now(),
                     data=dict(project_id=project_id, status='paused', output=str(run.parent),
                               jobs=[dict(row_id='entry_test', source=source, run=str(run), status='paused')]))
        queue_file = self.data / 'queues' / (queue_id+'.json')
        queue_state.save(queue_file, queue)
        write_json(run / 'manifest.json', dict(data=dict(stages=dict(merge=dict(status='completed')))))
        manifest = dict(schema_version=1, id=project_id, name='Stary / projekt', created_at=now(),
                        recordings=[dict(path=source, row_id='entry_test')])
        write_json(legacy, manifest)
        self.assertEqual(catalog.list_projects(), [manifest])
        with patch.object(Path, 'rename', side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                catalog.rename_project(project_id, 'Nowa nazwa')
        self.assertEqual(catalog.read_project(project_id), manifest)
        catalog.rename_project(project_id, 'Nowa nazwa')
        self.assertFalse(legacy.exists())
        self.assertEqual(catalog.read_project(project_id), dict(manifest, name='Nowa nazwa'))
        self.assertEqual(queue_state.load(queue_file), queue)
        self.assertEqual(queue_state.pending()[0][2], queue)
        self.assertEqual(catalog.latest_recordings(project_id, queue_state.saved_queues())
                         ['entry_test']['review_run'], str(run))


if __name__ == '__main__':
    unittest.main()
