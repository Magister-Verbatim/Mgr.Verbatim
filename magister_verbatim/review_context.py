"""Read-only listening context from the original, word-aligned ASR stream."""
import re
from collections import defaultdict


_CLOSING_QUOTES = '''"”»’')]}'''
_INITIALS = re.compile(r'(?:[^\W\d_]\.)+$')
_ABBREVIATIONS = {
    'np.', 'm.in.', 'tj.', 'tzn.', 'tzw.', 'prof.', 'dr.', 'mgr.', 'ul.', 'godz.',
    'art.', 'ust.', 'pkt.', 'sygn.', 'poz.', 'nr.', 'mr.', 'mrs.', 'ms.',
}


def _ends_sentence(word):
    text = word['text'].strip().rstrip(_CLOSING_QUOTES)
    if not text.endswith(('.', '!', '?', '…')):
        return False
    return text.casefold() not in _ABBREVIATIONS and not _INITIALS.fullmatch(text)


def _context_for(track, first, last):
    def gap(index):
        return track[index]['start'] - track[index - 1]['end']

    left, right = first, last
    while left > 0 and not _ends_sentence(track[left - 1]) and gap(left) <= 2:
        if first - left >= 60 or track[first]['start'] - track[left - 1]['start'] > 40:
            break
        left -= 1
    while right + 1 < len(track) and not _ends_sentence(track[right]) and gap(right + 1) <= 2:
        if right - last >= 60 or track[right + 1]['end'] - track[last]['end'] > 40:
            break
        right += 1
    complete = (_ends_sentence(track[right]) and
                (left == 0 or _ends_sentence(track[left - 1]) or gap(left) > 2))
    if not complete or (left == first and right == last):
        # A standalone response or unpunctuated ASR still benefits from nearby speech.
        left, right = first, last
        while (left > 0 and first - left < 8 and gap(left) <= 2 and
               track[first]['start'] - track[left - 1]['start'] <= 5):
            left -= 1
        while (right + 1 < len(track) and right - last < 8 and gap(right + 1) <= 2 and
               track[right + 1]['end'] - track[last]['end'] <= 5):
            right += 1
        complete = complete and left == first and right == last

    parts = []
    for word in track[left:right + 1]:
        token = word['text'].strip()
        if parts and token and token[0] not in ',.:;!?…)]}”»' and not parts[-1].endswith(('(', '[', '{', '„', '«')):
            token = ' ' + token
        parts.append(token)
    selected = ''.join(parts[first - left:last - left + 1])
    before = ''.join(parts[:first - left]) + selected[:len(selected) - len(selected.lstrip())]
    start = track[left]['start']
    end = max(w['end'] for w in track[left:right + 1])
    if end > start and selected.strip():
        return dict(before=before, selected=selected.strip(), after=''.join(parts[last - left + 1:]),
                    start=start, end=end, complete=complete)
    return None


def sentence_contexts(chunks, words):
    """Align optional context to each presentation fragment; never cross microphone tracks."""
    tracks = defaultdict(list)
    positions = {}
    for word in words:
        channel = word.get('source_channel', word.get('channel_speaker'))
        track = tracks[channel]
        positions[word['word_id']] = (channel, len(track))
        track.append(word)

    def lookup(ids):
        if not 1 <= len(ids) <= 3:
            return None
        channel, first = positions[ids[0]]
        if any(positions[wid] != (channel, first + n) for n, wid in enumerate(ids)):
            return None
        return _context_for(tracks[channel], first, first + len(ids) - 1)

    contexts = [lookup(c['word_ids']) for c in chunks]
    turns = defaultdict(list)
    for i, chunk in enumerate(chunks):
        turns[chunk['source_turn_id']].append(i)
    for indices in turns.values():
        if 1 < len(indices) <= 3 and contexts[indices[0]]:
            group = lookup([wid for i in indices for wid in chunks[i]['word_ids']])
            if group:
                contexts[indices[0]]['group'] = group
    return contexts
