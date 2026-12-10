"""Editable suggestion presentation; ghost text never becomes saved text implicitly."""
from difflib import SequenceMatcher


def user_ranges(automatic, current):
    return [(c, d) for op, a, b, c, d in
            SequenceMatcher(None, automatic, current, autojunk=False).get_opcodes()
            if op != 'equal' and c != d]


def user_deletions(automatic, current):
    return [dict(start=c,end=c,after=automatic[a:b],edit_id=None,kind='user_removal')
            for op,a,b,c,d in SequenceMatcher(None,automatic,current,autojunk=False).get_opcodes()
            if op in ('delete','replace')]


GHOSTS=('addition','user_removal')


class Projection:
    def __init__(self, text, plans):
        self.text = text
        self.runs = []
        self.display = ''
        offset = 0
        for plan in sorted(plans, key=lambda p: p['start']):
            a, b = plan['start'], plan['end']
            if a < offset:
                continue
            self.append(text[offset:a], offset, a, 'plain')
            self.append(text[a:b], a, b, 'removal', plan)
            self.append(plan['after'], a, b, plan.get('kind','addition'), plan)
            offset = b
        self.append(text[offset:], offset, len(text), 'plain')

    def append(self, value, start, end, kind, plan=None):
        if value:
            self.runs.append(dict(value=value, start=start, end=end, kind=kind,
                                  left=len(self.display), right=len(self.display)+len(value),
                                  plan=plan))
            self.display += value

    def source_position(self, position):
        for run in self.runs:
            if run['left'] <= position < run['right']:
                return (run['end'] if run['kind'] in GHOSTS else
                        run['start'] + position - run['left'])
        return len(self.text)

    def display_position(self, position):
        for run in self.runs:
            if run['kind'] not in GHOSTS and run['start'] <= position <= run['end']:
                return run['left'] + position - run['start']
        return len(self.display)

    def replace(self, start, end, inserted):
        # Editing inside a green proposal explicitly chooses the user's variant
        # of that proposal, replacing its red source, rather than saving both.
        for run in self.runs:
            if (run['kind'] in GHOSTS and run['left'] <= start <= end <= run['right']
                    and (run['kind']=='addition' or start!=end or run['left']<start<run['right'])):
                a, b = start-run['left'], end-run['left']
                value = run['value'][:a] + inserted + run['value'][b:]
                x, y = run['start'], run['end']
                return self.text[:x]+value+self.text[y:], x+a+len(inserted)
        a, b = self.source_position(start), self.source_position(end)
        for run in self.runs:
            if run['kind'] in GHOSTS and start < run['right'] and end > run['left']:
                a, b = min(a, run['start']), max(b, run['end'])
        return self.text[:a]+inserted+self.text[b:], a+len(inserted)
