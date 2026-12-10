"""Check the public tree, local Markdown links, locks and read-only CI policy."""
import ast
import builtins
import json
from pathlib import PurePosixPath
import posixpath
import re
import subprocess
import symtable
from urllib.parse import unquote, urlsplit
import yaml
from build_online_setup import ROOT, source_paths, source_bytes
from check_source_package import check, file_problems
from update_public_dependencies import CATALOG, catalog
from macos_wheel_lock import wheel_lock


def local_links(path, text, names):
    problems = []
    for raw in re.findall(r'\[[^\]]*\]\(([^)]+)\)', text):
        target = raw.strip().strip('<>').split(' "', 1)[0]
        parsed = urlsplit(target)
        if parsed.scheme or target.startswith(('#', '//')):
            continue
        location = unquote(parsed.path)
        if not location:
            continue
        relative = posixpath.normpath(str(PurePosixPath(path).parent / location))
        if relative.startswith('../') or (relative not in names and not any(
                name.startswith(relative.rstrip('/') + '/') for name in names)):
            problems.append((str(path), 'missing_or_external_local_link', relative))
    return problems


def check_downloads(lock):
    problems = []
    for row in [lock['python']] + lock['native'] + lock['wheels'] + lock['cpu_wheels']:
        name = row['file']
        url = urlsplit(row['url'])
        if '/' in name or '\\' in name or name in ('.', '..'):
            problems.append((name, 'invalid_download_filename'))
        if url.scheme != 'https' or not url.netloc or url.username or url.password:
            problems.append((name, 'invalid_download_url'))
        if not re.fullmatch(r'[a-f0-9]{64}', row['sha256']):
            problems.append((name, 'invalid_download_hash'))
    return problems


def repository_paths():
    listing = subprocess.check_output([
        'git', '-C', str(ROOT), 'ls-files', '-z', '--cached', '--others', '--exclude-standard',
    ]).decode('utf-8')
    return sorted({ROOT / name for name in listing.split('\0') if name})


def missing_globals(name, text):
    module = symtable.symtable(text, name, 'exec')
    defined = set(dir(builtins)) | {'__file__', '__package__', '__spec__', '__loader__', '__annotations__'}
    defined.update(symbol.get_name() for symbol in module.get_symbols()
                   if symbol.is_assigned() or symbol.is_imported() or symbol.is_namespace())
    pending = [module]
    problems = []
    while pending:
        scope = pending.pop()
        pending.extend(scope.get_children())
        problems.extend((name, 'undefined_global', symbol.get_name()) for symbol in scope.get_symbols()
                        if symbol.is_global() and symbol.is_referenced() and symbol.get_name() not in defined)
    return problems


def main():
    check()
    wheel_lock()
    paths = repository_paths()
    names = {path.relative_to(ROOT).as_posix() for path in paths}
    archive_names = {path.relative_to(ROOT).as_posix() for path in source_paths()}
    problems = file_problems(paths)
    problems.extend((name, 'missing_repository_file') for name in archive_names - names)
    if problems:
        raise RuntimeError(str(problems))
    for path in paths:
        name = path.relative_to(ROOT).as_posix()
        if path.suffix == '.md':
            problems.extend(local_links(name, source_bytes(path).decode('utf-8'), names))
        if name in archive_names and path.suffix == '.md':
            problems.extend(local_links(name, source_bytes(path).decode('utf-8'), archive_names))
        if path.suffix in {'.py', '.spec'}:
            text = source_bytes(path).decode('utf-8-sig')
            ast.parse(text, filename=name)
            if name.startswith('magister_verbatim/'):
                problems.extend(missing_globals(name, text))
    lock = json.loads((ROOT / 'resources/windows-dependencies.lock.json').read_text(encoding='utf-8'))
    problems.extend(check_downloads(lock))
    if CATALOG.read_text(encoding='utf-8') != catalog():
        problems.append(('docs/DEPENDENCIES.md', 'download_catalog_is_stale'))
    licenses = json.loads((ROOT / 'resources/windows-wheel-licenses.json').read_text(encoding='utf-8'))
    if set(licenses) != {row['file'] for row in lock['wheels'] + lock['cpu_wheels']}:
        problems.append(('wheel_licenses', 'lock_mismatch'))
    if any(not row.get('license') or not row.get('source') for row in licenses.values()):
        problems.append(('wheel_licenses', 'missing_attribution'))
    models = json.loads((ROOT / 'resources/models.lock.json').read_text(encoding='utf-8'))['models']
    attributions = json.loads((ROOT / 'resources/licenses/models/ATTRIBUTIONS.json').read_text(encoding='utf-8'))
    if not set(models).issubset(attributions):
        problems.append(('models', 'missing_attribution'))
    workflows = {
        'ci.yml': {'push', 'pull_request', 'workflow_dispatch'},
        'macos.yml': {'push', 'workflow_dispatch'},
    }
    for name, events in workflows.items():
        path = ROOT / '.github/workflows' / name
        workflow = yaml.load(path.read_text(encoding='utf-8'), Loader=yaml.BaseLoader)
        if workflow.get('permissions') != {'contents': 'read'}:
            problems.append((name, 'excess_permissions'))
        if set(workflow.get('on', {})) != events:
            problems.append((name, 'unexpected_trigger'))
        push = workflow.get('on', {}).get('push') or {}
        if push != {'branches': ['main']}:
            problems.append((name, 'unexpected_push_refs'))
        for job in workflow['jobs'].values():
            for step in job['steps']:
                if step.get('continue-on-error') == 'true':
                    problems.append((name, 'optional_step'))
                action = step.get('uses')
                if action and not re.fullmatch(r'actions/[a-z-]+@[a-f0-9]{40}', action):
                    problems.append((name, 'unpinned_action'))
                if action and action.startswith('actions/checkout@') and step.get('with', {}).get('persist-credentials') != 'false':
                    problems.append((name, 'persisted_credentials'))
    for path in (ROOT / '.github/ISSUE_TEMPLATE').glob('*.yml'):
        yaml.safe_load(path.read_text(encoding='utf-8'))
    from magister_verbatim import __version__
    setup = (ROOT / 'installer/OnlineSetup.cs').read_text(encoding='utf-8')
    msi = (ROOT / 'tools/build_test_msi.py').read_text(encoding='utf-8')
    revision = re.search(r'^INSTALLER_REVISION=(\d+)$', msi, re.MULTILINE)
    product_version = re.search(
        rf'AssemblyInformationalVersion\("{re.escape(__version__)}\+setup\.\d{{8}}\.(\d+)"\)', setup,
    )
    if not revision or not product_version or product_version[1] != revision[1]:
        problems.append(('release', 'installer_revision_mismatch'))
    if problems:
        raise RuntimeError(str(problems))
    print(f'PASS repository: {len(paths)} files, links, source syntax, locks, attributions, pinned read-only CI')


if __name__ == '__main__':
    main()
