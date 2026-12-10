import difflib
from functools import lru_cache

@lru_cache(maxsize=32)
def mapping_opcodes(before,after):
    """One alignment per text pair, shared by word flags and presentation."""
    return tuple(difflib.SequenceMatcher(None,before,after,autojunk=False).get_opcodes())

def diff(before,after):
    changes=[]
    for op,a,b,c,d in difflib.SequenceMatcher(None,before,after,autojunk=False).get_opcodes():
        if op=='equal':continue
        old,new=before[a:b],after[c:d]
        category='whitespace' if not (old+new).strip() else ('punctuation' if all(not x.isalnum() for x in old+new) else 'text')
        changes.append({'operation':op,'old_start':a,'old_end':b,'new_start':c,'new_end':d,
                        'before':old,'after':new,'category':category,'review':'not_reviewed'})
    if reconstruct(before,changes)!=after:raise ValueError('diff reconstruction failure')
    return changes

def reconstruct(before,changes):
    chunks=[];pos=0
    for c in changes:
        if c['old_start']<pos or before[c['old_start']:c['old_end']]!=c['before']:raise ValueError('invalid diff')
        chunks.extend([before[pos:c['old_start']],c['after']]);pos=c['old_end']
    chunks.append(before[pos:]);return ''.join(chunks)

def map_offset(before,after,offset):
    if before==after:return max(0,min(offset,len(after)))
    for op,a,b,c,d in mapping_opcodes(before,after):
        if a<=offset<=b:
            return c+min(offset-a,d-c) if op=='equal' else c
    return len(after)
