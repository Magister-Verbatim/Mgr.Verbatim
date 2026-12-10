"""Identify unusually long, consecutive repetitions in the original ASR words."""
import re
from collections import Counter, defaultdict


LOOP_LABEL = 'Możliwe zapętlenie ASR'
MAX_PHRASE_WORDS = 12
MIN_COPIES = 4
MIN_REPEATED_WORDS = 12
_EDGE_PUNCTUATION = re.compile(r'^\W+|\W+$')


def _warn_in_run(words, warnings):
    tokens = [_EDGE_PUNCTUATION.sub('', word['text'].strip().casefold()) for word in words]
    start = 0
    while start + MIN_REPEATED_WORDS <= len(tokens):
        max_width = min(MAX_PHRASE_WORDS, (len(tokens) - start) // MIN_COPIES)
        for width in range(1, max_width + 1):
            phrase = tokens[start:start + width]
            if tokens[start + width:start + 2 * width] != phrase:
                continue
            end = start + 2 * width
            while end < len(tokens) and tokens[end] == tokens[end - width]:
                end += 1
            copies = (end - start) // width
            if copies < MIN_COPIES or copies * width < MIN_REPEATED_WORDS:
                continue

            # Quote a clause boundary if it occurs inside the repeated cycle.
            offset = next((i for i in range(1, width)
                           if words[start + i - 1]['text'].rstrip().endswith((',', '.', '!', '?', ';', ':'))
                           and (end - start - i) // width >= MIN_COPIES), 0)
            excerpt = ' '.join(tokens[start + offset:start + offset + width])
            copies = (end - start - offset) // width
            reason = f'{LOOP_LABEL} — „{excerpt}” występuje {copies} razy z rzędu.'
            repeated = words[start:end]
            instants = Counter(w['start'] for w in repeated
                               if w.get('start') is not None and w['start'] == w.get('end'))
            if instants:
                instant, count = instants.most_common(1)[0]
                if count >= MIN_COPIES:
                    minutes, centiseconds = divmod(round(instant * 100), 6000)
                    seconds, fraction = divmod(centiseconds, 100)
                    stamp = f'{minutes:02}:{seconds:02},{fraction:02}'
                    reason += f' Przy {count} słowach w tej serii początek i koniec przypadają na {stamp}.'
            warnings.update((w['word_id'], reason) for w in repeated)
            start = end
            break
        else:
            start += 1


def loop_warnings(words):
    """Map only the repeated word IDs to evidence, before review fragmentation."""
    warnings = {}
    channels = defaultdict(list)
    for word in words:
        if not any(char.isalnum() for char in word['text']):
            continue
        run = channels[word.get('source_channel', word.get('channel_speaker'))]
        if run:
            previous = run[-1]
            gap = (word.get('start') is not None and previous.get('end') is not None
                   and word['start'] - previous['end'] > 2)
            if gap or word.get('speaker_id') != previous.get('speaker_id'):
                _warn_in_run(run, warnings)
                run.clear()
        run.append(word)
    for run in channels.values():
        _warn_in_run(run, warnings)
    return warnings
