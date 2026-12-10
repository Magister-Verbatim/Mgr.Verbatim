"""One writer per project/variant, atomic current and previous revisions."""
from copy import deepcopy
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re

from .core import AppError, atomic_bytes, job_lock, now, uid, write_json
from .projects import project_guard
from .review_state import fresh, storage_key, validate


class ReviewHistoryConflict(AppError):
    def __init__(self, candidates):
        super().__init__('REVIEW_HISTORY')
        self.choices = [(item.path.parent.name, item.state['revision']) for item in candidates]


@dataclass
class Revision:
    path: Path
    state: dict
    digest: str
    current: bytes | None


def _read(path):
    if path.is_symlink() or path.is_junction():
        raise AppError('REVIEW_SAVE')
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def _digest(raw):
    return None if raw is None else hashlib.sha256(raw).hexdigest()


class ReviewStore:
    def __init__(self, run, data, *, legacy_choice=None):
        self.data = data
        self.run = Path(run)
        self.root = self.run / 'manual_review'
        self.folder = self.root / storage_key(data)
        self.path = self.folder / 'current.json'
        self.previous = self.folder / 'previous.json'
        self.lock = self.legacy_lock = None
        self.readonly = self.recovered = False
        self.recovery_message = ''
        self.revision = None
        self.lease = project_guard(run)
        self.lease.__enter__()
        try:
            if not self.run.is_dir():
                raise AppError('PROJECT_CHANGED')
            for directory in (self.root, self.folder):
                self._check_directory(directory)
            self.lock = self._lock(self.folder)
            revision = self._load(self.folder)
            if revision is None and self.folder.name != self.data['fingerprint']:
                revision = self._legacy_revision(legacy_choice)
            self.expected = _digest(revision.current) if revision and revision.path.parent == self.folder else None
            self.revision = revision
            self.state = revision.state if revision else fresh(data)
            if revision and revision.path.name == 'previous.json':
                self.recovered = True
                self.recovery_message = (
                    'Brak bieżącego zapisu. Odzyskano poprzednią poprawną rewizję.' if revision.current is None
                    else 'Odzyskano poprzednią poprawną rewizję. Zachowano uszkodzony zapis.'
                )
                if revision.path.parent == self.folder and revision.current is not None and not self.readonly:
                    atomic_bytes(self.folder / (uid('unreadable') + '.json'), revision.current)
            elif revision and revision.path.parent != self.folder:
                self.recovery_message = 'Wczytano zapisane poprawki do tego wyniku.'
        except Exception:
            self.close()
            raise

    @staticmethod
    def _check_directory(path):
        if path.is_symlink() or path.is_junction():
            raise AppError('REVIEW_SAVE')

    def _lock(self, folder):
        self._check_directory(folder)
        lock_path = folder / 'review.lock'
        if lock_path.is_symlink():
            raise AppError('REVIEW_SAVE')
        lock = job_lock(lock_path)
        try:
            lock.__enter__()
        except AppError as error:
            if error.code != 'BUSY':
                raise
            self.readonly = True
            return None
        return lock

    def _load(self, folder, *, legacy=False, strict=True):
        self._check_directory(folder)
        current = _read(folder / 'current.json')
        has_files = current is not None
        for name in ('current.json', 'previous.json'):
            path = folder / name
            raw = current if name == 'current.json' else _read(path)
            if raw is None:
                continue
            has_files = True
            try:
                value = json.loads(raw.decode('utf-8'))
                if legacy and (not isinstance(value, dict) or value.get('fingerprint') != folder.name):
                    continue
                state = validate(value, self.data, portable=True)
            except (ValueError, TypeError, AppError):
                continue
            return Revision(path, state, _digest(raw), current)
        if has_files and strict:
            raise AppError('REVIEW_SAVE')
        return None

    def _legacy_revision(self, choice):
        exact = self.root / self.data['fingerprint']
        candidates = []
        for folder in sorted(self.root.iterdir()):
            if folder == self.folder or not re.fullmatch('[0-9a-f]{64}', folder.name):
                continue
            if folder.is_symlink() or folder.is_junction() or not folder.is_dir():
                continue
            revision = self._load(folder, legacy=True, strict=folder == exact)
            if revision is not None:
                candidates.append(revision)
        if choice is None:
            if not candidates:
                return None
            selected = next((item for item in candidates if item.path.parent == exact), candidates[0])
            if any(item.state != selected.state for item in candidates):
                raise ReviewHistoryConflict(candidates)
        else:
            selected = next((item for item in candidates if item.path.parent.name == choice), None)
            if selected is None:
                raise AppError('REVIEW_CONFLICT')
        if not self.readonly:
            self.legacy_lock = self._lock(selected.path.parent)
        checked = self._load(selected.path.parent, legacy=True)
        if checked != selected:
            raise AppError('REVIEW_CONFLICT')
        return checked

    def save(self, state):
        if self.readonly:
            raise AppError('BUSY')
        state = validate(state, self.data)
        self._check_directory(self.root)
        self._check_directory(self.folder)
        current = _read(self.path)
        if _digest(current) != self.expected:
            raise AppError('REVIEW_CONFLICT')
        loaded = self.revision
        if loaded and loaded.path != self.path:
            self._check_directory(loaded.path.parent)
            if _digest(_read(loaded.path)) != loaded.digest:
                raise AppError('REVIEW_CONFLICT')
            if loaded.path.parent != self.folder:
                if _read(loaded.path.parent / 'current.json') != loaded.current:
                    raise AppError('REVIEW_CONFLICT')
                write_json(self.previous, self.state)
        elif current is not None:
            validate(json.loads(current.decode('utf-8')), self.data, portable=True)
            atomic_bytes(self.previous, current)
        state['saved_at'] = now()
        write_json(self.path, state)
        self.expected = _digest(_read(self.path))
        self.recovered = False
        self.revision = None
        self.state = deepcopy(state)
        return state

    def close(self):
        for field in ('legacy_lock', 'lock', 'lease'):
            guard = getattr(self, field)
            if guard is not None:
                guard.__exit__(None, None, None)
                setattr(self, field, None)
