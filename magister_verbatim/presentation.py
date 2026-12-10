"""Chronological view fragments, independent of immutable source turns."""
import bisect,math
from .audit import mapping_opcodes

def presentation_boundaries(original,text,offsets):
    """Right-biased shared boundaries: insertions belong to the preceding slice.

    This is deliberately separate from word annotation mapping. Endpoints span
    the entire accepted text, including insertions before/after the source.
    """
    if original==text:
        result=[0]
        for offset in offsets[1:-1]:
            result.append(max(result[-1],offset) if 0<=offset<=len(text) else result[-1])
        return result+[len(text)]
    ops=mapping_opcodes(original,text)
    result=[0]
    for offset in offsets[1:-1]:
        candidates=[]
        for tag,a,b,c,d in ops:
            if a<=offset<=b:
                if tag=='equal':value=c+offset-a
                elif a==b:value=d
                else:value=c+round((offset-a)*(d-c)/(b-a))
                candidates.append(value)
        result.append(max(result[-1],max(candidates,default=result[-1])))
    return result+[len(text)]

def chunks(turns,transcript):
    words={w['word_id']:w for w in transcript['data']['words']}
    end=max((t['end'] for t in turns),default=0)
    breaks=sorted(set([float(x) for x in range(0,math.ceil(end)+31,30)]+[float(t[k]) for t in turns for k in ('start','end')]))
    output=[]
    for turn in turns:
        original=turn['source_text'];text=turn['text'];located=[];offset=0
        for wid in turn['word_ids']:
            w=words[wid];token=w['text'].strip();position=original.find(token,offset)
            if position<0:position=offset
            located.append((position,w));offset=position+len(token)
        groups=[]
        for position,w in located:
            index=bisect.bisect_right(breaks,w['start'])
            if not groups or groups[-1][0]!=index:groups.append((index,[]))
            groups[-1][1].append((position,w))
        offsets=[0]+[items[0][0] for _,items in groups[1:]]+[len(original)]
        boundaries=presentation_boundaries(original,text,offsets)
        for i,(_,items) in enumerate(groups):
            source_a=0 if i==0 else items[0][0];source_b=groups[i+1][1][0][0] if i+1<len(groups) else len(original)
            a,b=boundaries[i:i+2]
            ids=[w['word_id'] for _,w in items];id_set=set(ids);spans=[]
            for span in turn.get('review_spans',[]):
                if span['end']>a and span['start']<b:
                    spans.append(dict(span,start=max(a,span['start'])-a,end=min(b,span['end'])-a,word_ids=[wid for wid in span['word_ids'] if wid in id_set]))
            output.append(dict(turn,chunk_id=turn['turn_id']+f'_p{i+1}',source_turn_id=turn['turn_id'],
                start=items[0][1]['start'],end=max(w['end'] for _,w in items),word_ids=ids,
                source_char_start=source_a,source_char_end=source_b,target_char_start=a,target_char_end=b,
                source_text=original[source_a:source_b],text=text[a:b],review_spans=spans))
    output.sort(key=lambda c:(c['start'],c['source_turn_id'],c['source_char_start']))
    return output
