"""NTS radiogram text rules: punctuation, the check, and address lines.

Ported from bpq-apps apps/forms.py (c2f6ed5; see PROVENANCE.md), and checked
against the documents themselves on 2026-12-25:

- RRI 2026: "Guidelines for Origination, Relay and Delivery of
  Radiogram-ICS213 Messages", approved 27 Feb 2026 (nts2.arrl.org/ics-213).
  Followed wherever it says something.
- MPG: ARRL NTS Methods and Practices Guidelines, chapter 1, v1.04
  (arrl.org MPG104A.pdf), where RRI 2026 is silent.
- ARL v3.0: "ARL Numbered Radiogram Texts", 7 Oct 2025.

frontend/src/utils/ntsText.ts is the same rules for the live preview. Both
run tests/fixtures/nts_text_vectors.json, so a change goes in both.
"""

import re
import unicodedata
from typing import Tuple

# Punctuation that is a group of its own. X is the period only, and other
# punctuation is spelled out (MPG 1.3.1, RRI 2026: "COMMA").
SPELLED_PUNCTUATION: Tuple[Tuple[str, str], ...] = (
    ('.', 'X'), ('?', 'QUERY'), ('!', 'EXCLAMATION'), (',', 'COMMA'),
    (':', 'COLON'), (';', 'SEMICOLON'), ('-', 'DASH'), ('&', 'AND'), ('@', 'AT'),
    ('%', 'PERCENT'), ('+', 'PLUS'), ('=', 'EQUALS'), ('$', 'DOLLARSIGN'),
)

# Inside an email address (RRI 2026: "ATSIGN", "DOT", "DASH"; MPG 1.3.2).
_SPELLED_EMAIL: Tuple[Tuple[str, str], ...] = (
    ('@', 'ATSIGN'), ('.', 'DOT'), ('-', 'DASH'), ('_', 'UNDERSCORE'), ('+', 'PLUS'),
)

_EMAIL_RE = re.compile(r'[A-Z0-9_.+-]+@[A-Z0-9_-]+(?:\.[A-Z0-9_-]+)+')
# 207-555-1212, (207) 555-1212, 207.555.1212, +1 207 555 1212
_PHONE_RE = re.compile(r'(?:\+1[-. ]?)?(?<![0-9])\(?([0-9]{3})\)?[-. ] ?([0-9]{3})[-. ]([0-9]{4})(?![0-9])')
_LOCAL_PHONE_RE = re.compile(r'(?<![0-9-])([0-9]{3})-([0-9]{4})(?![0-9-])')
_EXTENSION_RE = re.compile(r'^(.*[0-9)])\s*(?:X|EXT\.?)\s*([0-9]+)$')

_ONES = ('', 'ONE', 'TWO', 'THREE', 'FOUR', 'FIVE', 'SIX', 'SEVEN', 'EIGHT', 'NINE',
         'TEN', 'ELEVEN', 'TWELVE', 'THIRTEEN', 'FOURTEEN', 'FIFTEEN', 'SIXTEEN',
         'SEVENTEEN', 'EIGHTEEN', 'NINETEEN')
_TENS = ('', '', 'TWENTY', 'THIRTY', 'FORTY', 'FIFTY', 'SIXTY', 'SEVENTY', 'EIGHTY', 'NINETY')

_LOOKALIKES = str.maketrans({
    '\u2018': "'", '\u2019': "'", '\u201c': '"', '\u201d': '"',
    '\u2010': '-', '\u2011': '-', '\u2012': '-', '\u2013': '-', '\u2014': '-', '\u2212': '-',
    '\u2044': '/',
})


def _plain_upper(text: str) -> str:
    """Capitals with accents off and a phone keyboard's curly quotes and long
    dashes made plain, so no letter is dropped as punctuation (JOSÉ -> JOSE)."""
    text = re.sub('([0-9])(?=[\u00bc-\u00be\u2150-\u215e])', r'\1 ', text or '')  # 5½ is 5 1/2, not 51/2
    decomposed = unicodedata.normalize('NFKD', text)
    return ''.join(c for c in decomposed if not unicodedata.category(c).startswith('M')).translate(_LOOKALIKES).upper()


def _number_words(n: int) -> str:
    """46 -> FORTY SIX."""
    return _ONES[n] if n < 20 else '{} {}'.format(_TENS[n // 10], _ONES[n % 10]).strip()


def normalize_nts_text(text: str) -> str:
    """The text as radiogram groups.

    A period is X (never the last group), a question mark QUERY, other
    punctuation its name; a decimal point between digits is R; "..." is QUOTE
    ... UNQUOTE and (...) PAREN ... UNPAREN; an apostrophe is dropped; #5 is
    NR 5; a slash stays in its group; an email address is spelled with ATSIGN
    and DOT; ARL 46 is ARL FORTY SIX (MPG 1.3.1-1.3.3, RRI 2026, ARL v3.0).
    Text already in this form comes back unchanged.
    """
    t = _plain_upper(text)
    t = _EMAIL_RE.sub(lambda m: ' {} '.format(encode_nts_email(m.group(0))), t)
    # No hyphens in telephone numbers (MPG 1.2.4, 1.3.1)
    t = _PHONE_RE.sub(r' \1 \2 \3 ', t)
    t = _LOCAL_PHONE_RE.sub(r'\1 \2', t)
    t = re.sub(r'(^|\s)\.(?=[0-9])', r'\g<1>0R', t)  # .5 -> 0R5, not X 5
    t = re.sub(r'([0-9])\.(?=[0-9])', r'\1R', t)
    t = re.sub(r'(^|[\s(])"', r'\1 QUOTE ', t).replace('"', ' UNQUOTE ')
    t = t.replace('(', ' PAREN ').replace(')', ' UNPAREN ').replace("'", '')
    t = re.sub(r'#\s*(?=[0-9])', ' NR ', t)
    for mark, word in SPELLED_PUNCTUATION:
        t = t.replace(mark, ' {} '.format(word))
    words = re.sub(r'[^A-Z0-9/\s]', ' ', t).split()

    groups = []
    for i, word in enumerate(words):
        if i and words[i - 1] == 'ARL' and re.fullmatch(r'[0-9]{1,2}', word) and int(word):
            groups.extend(_number_words(int(word)).split())
        elif not (word == 'X' and groups and groups[-1] == 'X'):
            groups.append(word)
    while groups and groups[-1] == 'X':
        groups.pop()
    return ' '.join(groups)


def count_nts_check(normalized: str) -> int:
    """The number of groups in normalized text, whatever their length
    (MPG 1.3.4)."""
    return len(normalized.split())


def format_nts_check(count, normalized: str) -> str:
    """The check as the preamble gives it: "9", or "ARL 9" when the text
    holds an ARL numbered text (MPG 1.1.5, ARL v3.0)."""
    return 'ARL {}'.format(count) if 'ARL' in (normalized or '').split() else str(count)


def normalize_and_count(text: str) -> Tuple[str, int]:
    """Normalize, then count, in that order: the check counts what is sent,
    X and QUERY included."""
    normalized = normalize_nts_text(text)
    return normalized, count_nts_check(normalized)


def encode_nts_email(addr: str) -> str:
    """user@example.com -> USER ATSIGN EXAMPLE DOT COM"""
    t = _plain_upper(addr)
    for mark, word in _SPELLED_EMAIL:
        t = t.replace(mark, ' {} '.format(word))
    return ' '.join(t.split())


def format_nts_phone(ph: str) -> str:
    """(207) 555-1212 -> 207 555 1212 (MPG 1.2.4); an extension follows X, as
    in RRI 2026's sample. Any other shape keeps its own grouping."""
    t = _plain_upper(ph).strip()
    extension = _EXTENSION_RE.match(t)
    suffix = ''
    if extension:
        t, suffix = extension.group(1), ' X {}'.format(extension.group(2))
    digits = re.sub(r'[^0-9]', '', t)
    if len(digits) == 11 and digits[0] == '1':
        digits = digits[1:]
    if len(digits) == 10:
        return '{} {} {}{}'.format(digits[:3], digits[3:6], digits[6:], suffix)
    if len(digits) == 7:
        return '{} {}{}'.format(digits[:3], digits[3:], suffix)
    return ' '.join(re.sub(r'[^A-Z0-9\s]', ' ', t).split()) + suffix


def format_nts_zip(code: str) -> str:
    """21117-2345 -> 21117 DASH 2345. A postal code from another country is
    written as posted, without punctuation (MPG 1.2.3)."""
    t = _plain_upper(code)
    nine = re.fullmatch(r'\s*([0-9]{5})\s*-?\s*([0-9]{4})\s*', t)
    return '{} DASH {}'.format(*nine.groups()) if nine else ' '.join(re.sub(r'[^A-Z0-9\s]', ' ', t).split())


def sanitize_nts_address(text: str) -> str:
    """An address or signature line without punctuation (MPG 1.2.6): a needed
    hyphen is DASH, # is NR, a slash may stay."""
    t = re.sub(r'#\s*', ' NR ', _plain_upper(text)).replace("'", '').replace('&', ' AND ')
    t = re.sub(r'([A-Z0-9])\s*-\s*(?=[A-Z0-9])', r'\1 DASH ', t)
    return ' '.join(re.sub(r'[^A-Z0-9/\s]', ' ', t).split())


def format_text_5words(text: str) -> str:
    """Five groups to a line, for checking the count."""
    words = text.split()
    return '\n'.join(' '.join(words[i:i + 5]) for i in range(0, len(words), 5))
