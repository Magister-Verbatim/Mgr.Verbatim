"""Presentation-only utterances and explicit manual changes across old chunks."""
import re,copy
from .review_actions import matching_blocks,translate_range,rebase_applications
from .presentation import presentation_boundaries

def groups(data):
    found={}
    for i,c in enumerate(data['chunks']):
        match=re.fullmatch(r'(.+)_p(\d+)',c['id']);key=match[1] if match else c['id']
        found.setdefault(key,[]).append((int(match[2]) if match else i,i))
    return [[index for _,index in sorted(values)] for values in found.values()]

def combined(state,indices):return ''.join(state['reviews'][i]['text'] for i in indices)
def short_time(start,end):
    def stamp(t,decimal=False):
        if decimal:t=round(t,1)
        minutes=int(t)//60;seconds=t-minutes*60
        return f'{minutes:02d}:{seconds:04.1f}' if decimal else f'{minutes:02d}:{int(seconds):02d}'
    return stamp(start,True)+'–'+stamp(end,True) if int(start)==int(end) else stamp(start)+'–'+stamp(end)

def minimal(before,after):
    a=0
    while a<min(len(before),len(after)) and before[a]==after[a]:a+=1
    b=0
    while b<min(len(before)-a,len(after)-a) and before[-1-b]==after[-1-b]:b+=1
    return a,len(before)-b,after[a:len(after)-b if b else len(after)]

def proposal_label(edit):
    before,after=edit.get('before',''),edit.get('after','')
    if not isinstance(before,str) or not isinstance(after,str):return 'Nieprawidłowa propozycja'
    a,b,value=minimal(before,after)
    old=before[a:b]
    if old==',' and value=='.':return 'Interpunkcja: przecinek → kropka'
    return ('Wstaw: '+repr(value) if not old else 'Usuń: '+repr(old) if not value else repr(old)+' → '+repr(value))[:115]

def candidates(data,state,indices,edit,*,include_text=True):
    before,after=edit.get('before'),edit.get('after')
    if not isinstance(before,str) or not before or not isinstance(after,str) or before==after or edit.get('kind')=='invalid' or edit.get('status')=='applied':return []
    a,b,replacement=minimal(before,after);base=''.join(data['chunks'][i]['text'] for i in indices);current=combined(state,indices);plans=[];seen=set()
    blocks=None
    for match in re.finditer('(?='+re.escape(before)+')',base):
        origin=match.start();end=origin+len(before)
        # Cropped context is harmless only when the actual operation stays inside it.
        if origin and base[origin-1].isalnum() and before[0].isalnum() and a==0:continue
        if end<len(base) and base[end].isalnum() and before[-1].isalnum() and b==len(before):continue
        left,right=origin+a,origin+b
        if base==current:target=(left,right)
        else:
            if blocks is None:blocks=matching_blocks(base,current)
            if left==right:
                lo=max(0,left-20);hi=min(len(base),right+20)
                anchor=translate_range(base,current,lo,hi,blocks=blocks)
                target=(anchor[0]+left-lo,anchor[0]+left-lo) if anchor else None
            else:target=translate_range(base,current,left,right,blocks=blocks)
        if target is None:continue
        x,y=target
        if current[x:y]!=base[left:right] or (x,y) in seen:continue
        seen.add((x,y))
        plan=dict(start=x,end=y,before=current[x:y],after=replacement,edit_id=edit['edit_id'],reasons=list(edit.get('reasons',[])))
        if include_text:plan['text']=current[:x]+replacement+current[y:]
        plans.append(plan)
    return plans

def distribute(data,state,indices,text,key=None):
    """Preserve IDs/timeline; one atomic command updates only changed child rows."""
    old=combined(state,indices);offsets=[0]
    for i in indices:offsets.append(offsets[-1]+len(state['reviews'][i]['text']))
    bounds=presentation_boundaries(old,text,offsets);result={}
    for n,i in enumerate(indices):
        row=state['reviews'][i];value=text[bounds[n]:bounds[n+1]]
        if value==row['text']:continue
        changed=copy.deepcopy(row);changed['text']=value;changed['checked']=False
        changed['applied_edits']=rebase_applications(data['chunks'][i],row,value)
        if key and any(e['edit_id']==key for e in data['chunks'][i]['changes']):changed['applied_edits'][key]=dict(start=None,end=None)
        result[i]=changed
    return result

def cp_from_qt(text,position):
    return len(text.encode('utf-16-le')[:position*2].decode('utf-16-le',errors='ignore'))

def qt_from_cp(text,position):return len(text[:position].encode('utf-16-le'))//2
