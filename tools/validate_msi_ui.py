"""Validate native MSI dialog tab order before publishing an installer.

Read-only database checks. --preview additionally asks Windows Installer to
render every dialog using its authoring preview API; it executes no actions.
"""
from __future__ import annotations
import argparse
import ctypes
from ctypes import wintypes
import json
from pathlib import Path
import time
import msilib


def rows(db, sql, count):
    view = db.OpenView(sql)
    view.Execute(None)
    output = []
    while record := view.Fetch():
        output.append(tuple(record.GetString(i) for i in range(1, count + 1)))
    view.Close()
    return output


def validate(path, database=None):
    db = database or msilib.OpenDatabase(str(path), msilib.MSIDBOPEN_READONLY)
    dialogs = rows(db, 'SELECT `Dialog`, `Control_First`, `Control_Default`, `Control_Cancel` FROM `Dialog`', 4)
    controls = rows(db, 'SELECT `Dialog_`, `Control`, `Type`, `Control_Next` FROM `Control`', 4)
    properties=dict(rows(db,'SELECT `Property`, `Value` FROM `Property`',2))
    assert properties.get('ErrorDialog') in {d[0] for d in dialogs}, 'Missing ErrorDialog'
    assert {'FilesInUse','MsiRMFilesInUse'} <= {d[0] for d in dialogs}
    for name, first, default, cancel in dialogs:
        items = {control: (kind, nxt) for dialog, control, kind, nxt in controls if dialog == name}
        for target in (first, default, cancel):
            assert not target or target in items, (name, 'missing control', target)
        if name==properties['ErrorDialog']:
            assert first=='ErrorText' and items[first][0]=='Text'
            attributes=dict(rows(db,'SELECT `Dialog`, `Attributes` FROM `Dialog`',2))
            assert int(attributes[name]) & 65536
            events=rows(db,'SELECT `Dialog_`, `Control_`, `Event`, `Argument` FROM `ControlEvent`',4)
            for suffix in ('Abort','Cancel','Ignore','No','Ok','Retry','Yes'):
                key='Error'+suffix
                assert items[key]==('PushButton','')
                assert (name,key,'EndDialog',key) in events
            continue
        assert items[first][0] != 'Text', (name, 'first control is static text', first)
        links = {control: nxt for control, (_, nxt) in items.items() if nxt}
        assert first in links, (name, 'first control is outside tab cycle', first)
        current, visited = first, set()
        while current not in visited:
            visited.add(current)
            assert current in links, (name, 'broken tab chain', current)
            current = links[current]
        assert current == first and visited == set(links), (name, 'tab order must form one loop', visited, links)
        for control, (kind, _) in items.items():
            if kind in {'PushButton', 'CheckBox', 'ScrollableText'}:
                assert control in visited, (name, 'interactive control missing from cycle', control)
    return [d[0] for d in dialogs]


def preview(path, dialogs, log):
    msi = ctypes.WinDLL('msi')
    msi.MsiOpenDatabaseW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.POINTER(wintypes.UINT)]
    msi.MsiEnableUIPreview.argtypes = [wintypes.UINT, ctypes.POINTER(wintypes.UINT)]
    msi.MsiPreviewDialogW.argtypes = [wintypes.UINT, wintypes.LPCWSTR]
    msi.MsiCloseHandle.argtypes = [wintypes.UINT]
    msi.MsiEnableLogW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.DWORD]
    user = ctypes.WinDLL('user32')
    db, ui = wintypes.UINT(), wintypes.UINT()
    log.parent.mkdir(parents=True, exist_ok=True)
    assert msi.MsiEnableLogW(0x3FFF, str(log), 0) == 0
    assert msi.MsiOpenDatabaseW(str(path), None, ctypes.byref(db)) == 0
    results = []
    try:
        assert msi.MsiEnableUIPreview(db, ctypes.byref(ui)) == 0
        for name in dialogs:
            code = msi.MsiPreviewDialogW(ui, name)
            assert code == 0, (name, 'native preview failed', code)
            # Process the preview's own messages so Windows constructs controls.
            deadline = time.monotonic() + 0.25
            message = wintypes.MSG()
            while time.monotonic() < deadline:
                while user.PeekMessageW(ctypes.byref(message), None, 0, 0, 1):
                    user.TranslateMessage(ctypes.byref(message))
                    user.DispatchMessageW(ctypes.byref(message))
                time.sleep(.01)
            results.append({'dialog': name, 'native_preview_exit': code})
            print('PASS native preview', name, flush=True)
    finally:
        if ui.value: msi.MsiCloseHandle(ui)
        if db.value: msi.MsiCloseHandle(db)
        msi.MsiEnableLogW(0, None, 0)
    text = log.read_text(encoding='utf-16', errors='replace')
    import re
    assert not re.search(r'Note:\s+1:\s+28(?:0[89]|[1-8]\d)\b', text), 'Native MSI UI diagnostic error; inspect preview log'
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('msi', type=Path)
    parser.add_argument('--preview', action='store_true')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    path = args.msi.resolve()
    dialogs = validate(path)
    print('PASS dialog tab cycles:', ', '.join(dialogs), flush=True)
    report = {'msi': str(path), 'single_tab_cycle_per_dialog': True, 'dialogs': dialogs}
    if args.preview:
        log = (args.output or path.with_suffix('.ui.json')).resolve().with_suffix('.preview.log')
        report['native_preview'] = preview(path, dialogs, log)
    if args.output:
        args.output.write_text(json.dumps(report, indent=2), encoding='utf8')


if __name__ == '__main__':
    main()
