"""Deterministic limits on automatic editing, not a test of audio truth."""
import re

VERSION = '1.4'
WORD = re.compile(r"\w+(?:[’']\w+)*", re.UNICODE)
FILLER = re.compile(r'(?:y{2,}|e{2,})', re.IGNORECASE)
TERMINAL_COLLISION = re.compile(
    r'\.{4,}|(?<!\.)\.\s*\.(?!\.)|(?<!\.)\.(?!\.)\s*[!?…]|[!?…]\s*\.(?!\.)'
)


def words(text):
    return [m.group().casefold() for m in WORD.finditer(text)]


def terminal_collisions(text):
    return len(TERMINAL_COLLISION.findall(text))


def rejection_reasons(before, candidate, continuation=False):
    """Only punctuation/case/space and removable yyy/eee may pass unattended.

    Lexical proposals, including inflection, require human/audio review. Keep
    their actual text in the audit rather than silently repairing the output.
    """
    original = words(before)
    proposed = words(candidate)
    reasons = []
    # Validate in context: a locally valid trailing comma can collide with
    # punctuation immediately outside the model's anchor.
    malformed=r',\s*[,;:.!?]|[;:]\s*[,;:]'
    if len(re.findall(malformed,candidate))>len(re.findall(malformed,before)):
        reasons.append('punctuation_collision')
    if terminal_collisions(candidate) > terminal_collisions(before):
        reasons.append('terminal_punctuation_collision')
    lower_stop=r'(?<!\.)\.(?!\.)\s+[a-ząćęłńóśźż]'
    if len(re.findall(lower_stop,candidate))>len(re.findall(lower_stop,before)):
        reasons.append('sentence_boundary_before_lowercase')
    if original != proposed:
        without_fillers = [w for w in original if not FILLER.fullmatch(w)]
        if not without_fillers or proposed != without_fillers:
            reasons.append('lexical_change_requires_review')
    if re.findall(r'\d+(?:[.,:/-]\d+)*',before)!=re.findall(r'\d+(?:[.,:/-]\d+)*',candidate):
        reasons.append('numeric_notation_changed')
    quoted=r'"[^"\n]*"|„[^”]*”|«[^»]*»|`[^`]*`|\{[^}]*\}'
    if re.findall(quoted,before)!=re.findall(quoted,candidate):
        reasons.append('quoted_content_changed')
    # Removing the comma in "Nie, czekaj" reverses the instruction.
    negation=r'\bnie\b([^\w\s]*)'
    if re.findall(negation,before,re.I)!=re.findall(negation,candidate,re.I):
        reasons.append('negation_punctuation_changed')
    # Preserve quotes, code, explicit uncertainty and existing utterance ends.
    for marker in ('?', '…', '...', '[', ']', '{', '}', '"', '„', '”', '«', '»'):
        if before.count(marker) != candidate.count(marker):
            reasons.append('protected_marker_changed')
            break
    if continuation and not re.search(r'[.!?…][”»\"]?\s*$', before) and re.search(r'[.!?…][”»\"]?\s*$', candidate):
        reasons.append('sentence_boundary_inside_continuation')
    return reasons
