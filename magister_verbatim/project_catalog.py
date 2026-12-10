"""Named projects and their recordings, independent of result folders."""

import contextlib
import re
import stat
import unicodedata
from pathlib import Path

from .core import AppError, home, job_lock, now, read_json, uid, write_json

PROJECT_ID = re.compile(r'project_[0-9a-f]{32}')
RESERVED_NAME = re.compile(r'CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³]')


def _anchor(project_id):
    if not isinstance(project_id, str) or not PROJECT_ID.fullmatch(project_id):
        raise AppError('PROJECT_MANIFEST')
    root = home() / 'named-projects'
    _plain(root, stat.S_ISDIR)
    return root / project_id


def _plain(path, kind):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    if not kind(info.st_mode) or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise AppError('PROJECT_MANIFEST')
    return True


def _name_key(name):
    return unicodedata.normalize('NFC', name.strip()).casefold()


def _folder_name(name):
    name = unicodedata.normalize('NFC', name.strip())
    if (not name or len(name) > 120 or len(name.encode('utf-8')) > 255 or name.endswith('.')
            or re.search(r'[<>:"/\\|?*\x00-\x1f]', name)
            or RESERVED_NAME.fullmatch(name.partition('.')[0].rstrip().upper())):
        raise AppError('PROJECT_NAME')
    return name


def _manifest_path(anchor):
    # The ID and lock paths are stable. The directory name is authoritative
    # so a rename needs only one filesystem operation.
    legacy = anchor.with_suffix('.json')
    paths = []
    if _plain(anchor, stat.S_ISDIR):
        for folder in anchor.iterdir():
            if folder.is_dir() and _plain(folder, stat.S_ISDIR):
                manifest = folder / 'project.json'
                if _plain(manifest, stat.S_ISREG):
                    paths.append(manifest)
    if _plain(legacy, stat.S_ISREG):
        paths.append(legacy)
    if len(paths) > 1:
        raise AppError('PROJECT_MANIFEST')
    if not paths:
        raise AppError('PROJECT_MISSING')
    return paths[0]


def _read_project(anchor, path):
    try:
        project = read_json(path)
        if (project['schema_version'] != 1 or project['id'] != anchor.name
                or not isinstance(project['name'], str) or not isinstance(project['created_at'], str)
                or not isinstance(project['recordings'], list)):
            raise ValueError(anchor.name)
        for row in project['recordings']:
            if not isinstance(row['path'], str) or not isinstance(row['row_id'], str):
                raise ValueError(anchor.name)
        if path.parent != anchor.parent:
            project['name'] = unicodedata.normalize('NFC', path.parent.name)
        return project
    except (ValueError, KeyError, TypeError):
        raise AppError('PROJECT_MANIFEST') from None


def read_project(project_id):
    anchor = _anchor(project_id)
    try:
        return _read_project(anchor, _manifest_path(anchor))
    except FileNotFoundError:
        # A concurrent rename can move the manifest between lookup and read.
        pass
    except AppError as error:
        if error.code != 'PROJECT_MISSING':
            raise
    return _read_project(anchor, _manifest_path(anchor))


def _project_ids(root):
    if not _plain(root, stat.S_ISDIR):
        return set()
    return {path.name for path in root.glob('project_*') if PROJECT_ID.fullmatch(path.name)} | {
        path.stem for path in root.glob('project_*.json') if PROJECT_ID.fullmatch(path.stem)}


def list_projects():
    projects = []
    for project_id in _project_ids(home() / 'named-projects'):
        try:
            projects.append(read_project(project_id))
        except (AppError, OSError):
            continue
    return sorted(projects, key=lambda project: (project.get('created_at', ''), project['id']), reverse=True)


def _check_name(name, anchor):
    key = _name_key(name)
    if any(project['id'] != anchor.name and _name_key(project['name']) == key
           for project in list_projects()):
        raise AppError('PROJECT_NAME_TAKEN')


def create_project(name):
    name = _folder_name(name)
    anchor = _anchor(uid('project'))
    with job_lock(anchor.parent / 'catalog.lock'):
        _check_name(name, anchor)
        anchor.mkdir()
        folder = anchor / name
        try:
            folder.mkdir()
            project = dict(schema_version=1, id=anchor.name, name=name, created_at=now(), recordings=[])
            write_json(folder / 'project.json', project)
        except Exception:
            with contextlib.suppress(OSError):
                folder.rmdir()
                anchor.rmdir()
            raise
    return project


def rename_project(project_id, name, *, expected_name=None):
    name = _folder_name(name)
    anchor = _anchor(project_id)
    with job_lock(anchor.parent / 'catalog.lock'), job_lock(anchor.with_suffix('.lock')):
        path = _manifest_path(anchor)
        project = _read_project(anchor, path)
        old_name = project['name']
        if expected_name is not None and old_name != expected_name:
            raise AppError('PROJECT_CHANGED')
        legacy = path.parent == anchor.parent
        if not legacy and name == old_name:
            return project
        _check_name(name, anchor)
        folder = anchor / name
        if legacy:
            if not _plain(anchor, stat.S_ISDIR):
                anchor.mkdir()
            # The old manifest is still valid until this move succeeds. An empty
            # directory after interruption can be reused on retry.
            if not _plain(folder, stat.S_ISDIR):
                folder.mkdir()
            if any(folder.iterdir()):
                raise AppError('PROJECT_NAME_TAKEN')
            path.rename(folder / 'project.json')
        else:
            if _plain(folder, stat.S_ISDIR) and not folder.samefile(path.parent):
                raise AppError('PROJECT_NAME_TAKEN')
            path.parent.rename(folder)
        project['name'] = name
        return project


def edit_recordings(project_id, *, add=(), remove=(), stream_update=None):
    anchor = _anchor(project_id)
    with job_lock(anchor.with_suffix('.lock')):
        path = _manifest_path(anchor)
        project = _read_project(anchor, path)
        removed = set(remove)
        rows = [row for row in project['recordings'] if row['row_id'] not in removed]
        if stream_update:
            row_id, stream = stream_update
            row = next((item for item in rows if item['row_id'] == row_id), None)
            if row is None:
                raise AppError('PROJECT_CHANGED')
            row.update(stream=stream['index'], channels=stream['channels'])
        rows.extend(dict(row, row_id=uid('entry')) for row in add)
        project['recordings'] = rows
        write_json(path, project)
    return project


def transcription_lock(project_id):
    return job_lock(_anchor(project_id).with_suffix('.transcription.lock'))


def latest_recordings(project_id, queues):
    latest = {}
    for path, queue in queues:
        data = queue['data']
        if data.get('project_id') != project_id:
            continue
        for entry in data['jobs']:
            row_id = entry.get('row_id')
            if not row_id:
                continue
            if data.get('prepared') is False and entry.get('stage')=='preflight':
                # Older builds saved configuration failures before attempting any recording.
                continue
            previous = latest.get(row_id, {})
            status = entry['status']
            if status in ('queued', 'running') and data.get('status') in ('paused', 'interrupted', 'running'):
                status = 'paused'
            latest[row_id] = dict(entry, status=status, queue_path=path,
                                  review_run=previous.get('review_run'))
            if entry.get('run'):
                try:
                    manifest = read_json(Path(entry['run']) / 'manifest.json')['data']
                    if manifest['stages'].get('merge', {}).get('status') == 'completed':
                        latest[row_id]['review_run'] = entry['run']
                except (OSError, ValueError, TypeError, KeyError):
                    pass
    return latest
