"""Durable queue state; pending sources and configuration survive application exit."""
import json
from pathlib import Path
from .core import home,read_json,write_json,atomic_bytes,signature,AppError

RESUMABLE = frozenset(('running','paused','interrupted'))

def save(path,value):
    path=Path(path)
    if path.exists():
        try:
            raw=path.read_bytes()
            old=json.loads(raw.decode('utf-8'))
            if old['sha256']==signature(old['queue']):atomic_bytes(path.with_suffix('.previous.json'),raw)
        except (ValueError,KeyError,TypeError):pass
    write_json(path,dict(queue=value,sha256=signature(value)))

def load(path):
    path=Path(path)
    for candidate in (path,path.with_suffix('.previous.json')):
        try:
            value=read_json(candidate)
            if value['sha256']==signature(value['queue']):return value['queue']
        except (OSError,ValueError,KeyError,TypeError):pass
    raise AppError('STATE')

def saved_queues():
    rows = []
    paths={path.with_name(path.name.removesuffix('.previous.json')+'.json') if path.name.endswith('.previous.json') else path
           for path in (home()/'queues').glob('queue_*.json')}
    for path in paths:
        try:
            try:
                q=load(path)
            except AppError:
                # Older project lists also referred to queues saved before checksums.
                q=read_json(path)
            if q.get('artifact_type') == 'queue' and isinstance(q['data']['jobs'], list):
                rows.append((str(path), q))
        except (AppError,OSError,KeyError,TypeError,AttributeError):continue
    return sorted(rows, key=lambda row: (row[1].get('created_at', ''), row[0]))


def pending():
    rows = []
    queues = saved_queues()
    restarted = {queue['data'].get('restarts_queue') for _, queue in queues}
    for path, queue in queues:
        if queue['data'].get('status') in RESUMABLE and queue['run_id'] not in restarted:
            file = Path(path)
            try:
                stamp = (file if file.is_file() else file.with_suffix('.previous.json')).stat().st_mtime
            except OSError:
                continue
            rows.append((stamp, path, queue))
    return sorted(rows,reverse=True)
