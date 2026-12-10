"""Exact, user-confirmed proposal application; automatic editing is unchanged."""
import difflib

MESSAGES={
    'select':'Wybierz sugestię z listy.',
    'automatic':'Sugestię zastosowano w wyniku automatycznym. Bieżący tekst możesz edytować ręcznie.',
    'applied':'Zastosowano sugestię. Aby ją wycofać, kliknij „Cofnij zmianę”.',
    'invalid':'Program nie może zastosować tej sugestii. Wprowadź poprawkę ręcznie.',
    'anchor':'Program nie może jednoznacznie wskazać zakresu sugestii. Wprowadź poprawkę ręcznie.',
    'fragment':'Sugestia wykracza poza bieżący fragment. Wprowadź poprawkę ręcznie.',
    'changed':'Program nie znalazł jednego miejsca dla tej sugestii. Wprowadź poprawkę ręcznie.',
}

def matching_blocks(before,after):
    return difflib.SequenceMatcher(None,before,after,autojunk=False).get_matching_blocks()

def translate_range(before,after,start,end,*,blocks=None):
    """Move an intact, nonempty range only through an exact equal block."""
    if before==after:return start,end
    if start==end:return None
    for a,b,size in matching_blocks(before,after) if blocks is None else blocks:
        if size and a<=start<end<=a+size:return b+start-a,b+end-a
    return None

def rebase_applications(chunk,row,text):
    result={};edits={e['edit_id']:e for e in chunk['changes']}
    blocks=None
    for key,record in row.get('applied_edits',{}).items():
        start,end=record['start'],record['end'];target=None
        if start is not None and key in edits and row['text'][start:end]==edits[key]['after']:
            if blocks is None and row['text']!=text:
                blocks=matching_blocks(row['text'],text)
            target=translate_range(row['text'],text,start,end,blocks=blocks)
        result[key]=dict(start=target[0] if target else None,end=target[1] if target else None)
    return result

def manual_status(chunk,row,key):
    record=row.get('applied_edits',{}).get(key)
    if record is None:return None
    edit=next((e for e in chunk['changes'] if e['edit_id']==key),None)
    if (edit and record['start'] is not None
            and row['text'][record['start']:record['end']]==edit['after']):return 'applied'
    return 'changed'

def proposal_plan(chunk,row,key):
    def blocked(reason):return dict(eligible=False,reason=reason,message=MESSAGES[reason])
    if not key:return blocked('select')
    edit=next((e for e in chunk['changes'] if e['edit_id']==key),None)
    if not edit:return blocked('select')
    if edit.get('status')=='applied':return blocked('automatic')
    if manual_status(chunk,row,key)=='applied':return blocked('applied')
    before,after=edit.get('before'),edit.get('after')
    if not isinstance(before,str) or not before or not isinstance(after,str) or before==after or edit.get('kind')=='invalid':return blocked('invalid')
    if edit.get('precise_anchor') is False or {'anchor_not_unique','partial_word_anchor'} & set(edit.get('reasons',[])):return blocked('anchor')
    base=chunk['text'];current=row['text']
    if base.count(before)!=1 or base.find(before,base.find(before)+1)>=0:return blocked('fragment' if before not in base else 'anchor')
    a=base.index(before);b=a+len(before)
    if ((a and base[a-1].isalnum() and before[0].isalnum())
            or (b<len(base) and base[b].isalnum() and before[-1].isalnum())):return blocked('anchor')
    target=translate_range(base,current,a,b)
    if current.count(before)!=1 or current.find(before,current.find(before)+1)>=0 or target is None:return blocked('changed')
    start,end=target
    if current[start:end]!=before:return blocked('changed')
    return dict(eligible=True,edit_id=key,start=start,end=end,before=before,after=after,
                text=current[:start]+after+current[end:],
                message='Sprawdź podgląd sugerowanej zmiany.',
                reasons=list(edit.get('reasons',[])))
