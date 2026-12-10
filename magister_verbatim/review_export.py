"""Shareable DOCX: current text and explicit verification only, never audit."""
import re
from itertools import groupby

from .review_state import historical_audio, known_speakers, reviewed_speaker, validate, scope
from .core import now
from . import APP_NAME

def export_docx(path,data,state):
    from docx.shared import Pt, RGBColor
    from .export import new_document,save_docx,timestamp
    state=validate(state,data);info=scope(state,data=data)
    doc=new_document('Transkrypcja po kontroli',info['label'])
    # python-docx's stock template includes bibliography customXml. It is not
    # needed in a shareable transcript; remove the relationship and orphan part.
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    for rel_id,rel in list(doc.part.rels.items()):
        if rel.reltype==RT.CUSTOM_XML:doc.part.drop_rel(rel_id)
    # new_document uses a small, fixed template; do not clone a source DOCX.
    doc.core_properties.title=data['title']
    doc.core_properties.author=APP_NAME
    doc.core_properties.subject='Tekst po kontroli i zakres potwierdzonego odsłuchu'
    doc.core_properties.comments=''
    doc.add_paragraph(data['title'],'Title')
    doc.add_paragraph(f"Wariant: {data.get('profile_label',data['profile'])} · Rewizja: {state['revision']} · Eksport: {now()[:10]}")
    doc.add_paragraph('Znacznik „sprawdzono z nagraniem” oznacza, że osoba kontrolująca porównała dany fragment z nagraniem.')
    historical = historical_audio(data)
    labels = known_speakers(data)
    def speaker_key(pair):
        chunk, row = pair
        key, _ = reviewed_speaker(chunk, row, labels)
        return key or (chunk['id'],)

    pairs = zip(data['chunks'], state['reviews'])
    # Group before excluding rows so an omitted speaker still separates turns.
    for _, group in groupby(pairs, key=speaker_key):
        included = []
        parts = []
        previous_turn = None
        for chunk, row in group:
            if row['excluded']:
                previous_turn = None
                continue
            included.append((chunk, row))
            source_turn = re.sub(r'_p[0-9]+$', '', chunk['id'])
            text = row['text']
            # Slices of one source turn already carry their boundary whitespace.
            if text and source_turn == previous_turn:
                parts[-1].append(text)
            else:
                parts.append([text or '[Tekst usunięty podczas kontroli]'])
            previous_turn = source_turn if text else None
        if not included:
            continue

        start = min(chunk['start'] for chunk, _ in included)
        end = max(chunk['end'] for chunk, _ in included)
        checked = 0 if historical else sum(row['checked'] for _, row in included)
        total = len(included)
        if checked == total:
            status = 'sprawdzono z nagraniem'
        elif checked:
            status = f'sprawdzono z nagraniem {checked} z {total} odcinków'
        else:
            status = 'bez potwierdzenia odsłuchu'

        _, speaker = reviewed_speaker(*included[0], labels)
        heading = doc.add_heading(speaker, level=2)
        heading.paragraph_format.space_after = Pt(0)
        timing = doc.add_paragraph()
        timing.paragraph_format.keep_with_next = True
        timing.paragraph_format.space_after = Pt(4)
        label = timing.add_run(f'{timestamp(start)}–{timestamp(end)} · {status}')
        label.font.size = Pt(9)
        label.font.color.rgb = RGBColor.from_string('606870')
        doc.add_paragraph(' '.join(text for part in parts if (text := ''.join(part).strip())))
    save_docx(doc,path)
    return str(path)
