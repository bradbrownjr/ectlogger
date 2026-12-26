"""ARRL/NTS Radiogram formatter and tolerant importer.

format_nts_radiogram renders a Form instance (form_type == "RADIOGRAM") as the
exact plaintext an operator reads on the air: preamble line, address block,
exactly two BT breaks, 5-word-grouped body, signature. Ported from bpq-apps
apps/forms.py::format_nts_radiogram; the layout is the traffic-net sample in
RRI's guidelines of 27 Feb 2026 (sources in nts_text.py). A message filed
before that layout is shown in it too: its stored text and check stay as they
were, and only the preamble and address are drawn when it is read.

parse_nts_radiogram is the tolerant importer described in
TRAFFIC-HANDLING-DESIGN.md D5: it never raises except on empty or oversized
input, prefers the two BT breaks but falls back to positional heuristics when
they're missing or malformed, never trusts the stated check (always
recomputes with normalize_and_count), and is purely a parser -- it writes
nothing to the database. It reads the current layout and the one before it
(NR ahead of the number, TEL and EMAIL labels, a bare HHMM), which saved
copies and other programs still use.
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

from app.traffic.nts_text import (
    encode_nts_email,
    format_nts_check,
    format_nts_phone,
    format_nts_zip,
    format_text_5words,
    normalize_and_count,
    sanitize_nts_address,
)

# Hard failure cap per D5 ("Hard failure only on empty input or input above a
# size cap (32 KB)"). Everything else below this size parses to something.
MAX_IMPORT_SIZE = 32 * 1024

_CALLSIGN_RE = re.compile(r'^[A-Z]{1,2}\d[A-Z]{1,4}$')
_US_ZIP_RE = re.compile(r'^\d{5}(-\d{4})?$')
# The end of a city line: 06111, 21117-2345 or 21117 DASH 2345
_ZIP_AT_END_RE = re.compile(r'(?:^|\s)(\d{5})(?:(?:-|\s+DASH\s+)(\d{4}))?$', re.I)
_HHMM_RE = re.compile(r'^([01]\d|2[0-3])[0-5]\d$')
# 1830Z, 2215EDT, 2215L; without a zone it is UTC (MPG 1.1.7)
_TIME_FILED_RE = re.compile(r'^(\d{4})([A-Z]{1,4})?$', re.I)
_MONTHS = ('JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC')
# C is Certified, in use since 1 Jun 2025 (radiorelay.org, "Certified
# Radiogram Implementation").
_PRECEDENCE_LETTERS = {'R', 'W', 'P', 'E', 'C'}
# A preamble with no NR: number, precedence, any HX codes, then a call sign.
_PREAMBLE_RE = re.compile(
    r'^\s*\d+[A-Z]?\s+(?:TEST\s+)?(?:[RWPCE]|EMERGENCY)\s+(?:HX\S+\s+)*[A-Z]{1,2}\d[A-Z]{1,4}(?:/\S+)?\s', re.I)
_PHONE_LINE_RE = re.compile(r'^(?:TEL\b[.:]?\s*)?((?:\+?1[-. ])?(?:\(?\d{3}\)?[-. ]\s?)?\d{3}[-. ]\d{4}(?:\s+X\s*\d+)?)(?:\s+(.*))?$', re.I)
_EMAIL_LINE_RE = re.compile(r'^\S+(?:\s\S+)*\s(?:AT|ATSIGN)\s.*\sDOT\s\S+$|^[^\s@]+@\S+\.\S+$', re.I)

_ADDRESS_OPTIONAL_FIELDS = ('to_callsign', 'to_phone', 'to_email')


def _field_values(form) -> Dict[str, Any]:
    raw = getattr(form, 'field_values', None)
    if isinstance(raw, str):
        return json.loads(raw) if raw else {}
    return dict(raw or {})


def _decode_nts_email(text: str) -> str:
    """Best-effort inverse of nts_text.encode_nts_email, for import only.

    'USER ATSIGN EXAMPLE DOT COM' -> 'user@example.com', with AT read as well.
    Advisory: ambiguous if a name legitimately contains one of these words.
    """
    t = (text or '').strip()
    for word, mark in (('(?:ATSIGN|AT)', '@'), ('DOT', '.'), ('DASH', '-'), ('UNDERSCORE', '_'), ('PLUS', '+')):
        t = re.sub(r'\s+{}\s+'.format(word), mark, t, flags=re.I)
    return t.lower().strip()


# ========== format_nts_radiogram ==========

def format_nts_radiogram(form) -> str:
    """Render a RADIOGRAM Form as RRI/NTS plaintext.

    Reads the already-computed promoted columns (message_number, precedence,
    handling, station_of_origin, check_count, normalized_text) off the Form
    row rather than re-deriving them -- app/traffic/promote.py is the single
    place that computes them. Falls back to raw field_values only for a form
    that was never promoted (e.g. hand-built in a test).
    """
    values = _field_values(form)

    number = form.message_number or values.get('number') or ''

    precedence = form.precedence
    if not precedence:
        raw_prec = values.get('precedence', '') or ''
        precedence = raw_prec.split(' - ')[0].strip() if ' - ' in raw_prec else raw_prec
    precedence = (precedence or '').strip().upper()
    if precedence == 'E':
        precedence = 'EMERGENCY'  # always spelled out (MPG 1.1.2)

    handling = (form.handling or values.get('handling') or '').strip().upper()
    origin = (form.station_of_origin or values.get('station_of_origin') or '').strip().upper()

    body = form.normalized_text or normalize_and_count(values.get('text', ''))[0]
    check = form.check_count
    if check is None:
        check = normalize_and_count(values.get('text', ''))[1]

    place = sanitize_nts_address(values.get('place_of_origin', ''))

    filed_time = (values.get('filed_time') or '').strip()
    if not filed_time and form.filed_at:
        filed_time = form.filed_at.strftime('%H%M')
    if re.fullmatch(r'\d{4}', filed_time):
        filed_time += 'Z'  # the field is UTC (MPG 1.1.7)
    # Month and day with no leading zero (MPG 1.1.9)
    filed_date = '{} {}'.format(_MONTHS[form.filed_at.month - 1], form.filed_at.day) if form.filed_at else ''

    # No NR before the number (RRI 2026's sample)
    preamble_parts = [str(number), precedence]
    if handling:
        preamble_parts.append(handling)
    preamble_parts.extend([origin, format_nts_check(check, body), place, filed_time, filed_date])
    preamble = ' '.join(p for p in preamble_parts if p)

    lines = [preamble]

    # ---- Address block (no BT before it -- exactly two BTs total) ----
    to_name = sanitize_nts_address(values.get('to_name', ''))
    to_callsign = (values.get('to_callsign') or '').upper().strip()
    if to_callsign and to_name.upper().endswith(to_callsign):
        name_line = to_name
    else:
        name_line = '{} {}'.format(to_name, to_callsign).strip() if to_callsign else to_name
    lines.append(name_line)

    to_address = sanitize_nts_address(values.get('to_address', ''))
    if to_address:
        lines.append(to_address)

    to_cs = sanitize_nts_address(values.get('to_city_state', ''))
    to_zip = format_nts_zip(values.get('to_zip') or '')
    lines.append('{} {}'.format(to_cs, to_zip).strip())

    # On lines of their own with no TEL or EMAIL (MPG 1.2.4, RRI 2026)
    to_phone = (values.get('to_phone') or '').strip()
    if to_phone:
        lines.append(format_nts_phone(to_phone))

    to_email = (values.get('to_email') or '').strip()
    if to_email:
        lines.append(encode_nts_email(to_email))

    lines.append('BT')

    # Text in groups of 5 words per line for easy check verification.
    lines.append(format_text_5words(body))
    lines.append('BT')

    lines.append(sanitize_nts_address(values.get('signature') or ''))

    return '\n'.join(lines)


# ========== parse_nts_radiogram ==========

def _detect_radiogram_shape(lines: List[str]) -> Optional[int]:
    """Return the index of the first non-blank line if it looks like a
    radiogram preamble (starts with NR, or with a number, a precedence and a
    call sign), else None. Per D5: "a first line matching the preamble
    pattern... means radiogram."
    """
    for i, line in enumerate(lines):
        if line.strip():
            return i if re.match(r'^\s*NR\b', line, re.I) or _PREAMBLE_RE.match(line) else None
    return None


def _parse_preamble(line: str) -> Tuple[Dict[str, Any], List[str]]:
    tokens = line.split()
    warnings: List[str] = []
    result: Dict[str, Any] = {
        'number': None, 'precedence': None, 'handling': None,
        'station_of_origin': None, 'check_stated': None,
        'place_of_origin': None, 'filed_time': None, 'filed_date': None,
    }
    idx = 1 if tokens[0].upper() == 'NR' else 0
    if idx < len(tokens):
        result['number'] = tokens[idx]
        idx += 1
    if idx < len(tokens):
        if tokens[idx].upper() == 'TEST' and idx + 1 < len(tokens):
            idx += 1  # TEST R, an exercise message (MPG 1.1.2)
            warnings.append('the precedence is marked TEST: this is an exercise message')
        precedence = tokens[idx].upper()
        result['precedence'] = 'E' if precedence == 'EMERGENCY' else precedence
        idx += 1
    handling = []
    while idx < len(tokens) and tokens[idx].upper().startswith('HX'):
        handling.append(tokens[idx].upper())
        idx += 1
    result['handling'] = ' '.join(handling) or None
    if idx < len(tokens):
        result['station_of_origin'] = tokens[idx].upper()
        idx += 1
    # "9", "ARL 9", or "13/12" for a check corrected on the way, where the
    # second figure is the count (MPG 1.1.5)
    if idx + 1 < len(tokens) and tokens[idx].upper() == 'ARL':
        idx += 1
    if idx < len(tokens):
        check = re.fullmatch(r'(?:ARL)?(?:\d+/)?(\d+)', tokens[idx], re.I)
        if check:
            result['check_stated'] = int(check.group(1))
        else:
            warnings.append('preamble check field is not numeric: {!r}'.format(tokens[idx]))
        idx += 1
    tail = tokens[idx:]
    if len(tail) >= 2 and tail[-2].upper() in _MONTHS and tail[-1].isdigit():
        result['filed_date'] = ' '.join(tail[-2:])
        tail = tail[:-2]
        # The time filed is optional (MPG 1.1.7)
        time_filed = _TIME_FILED_RE.match(tail[-1]) if tail else None
        if time_filed:
            zone = (time_filed.group(2) or 'Z').upper()
            result['filed_time'] = time_filed.group(1) if zone in ('Z', 'UTC') else tail[-1].upper()
            tail = tail[:-1]
    elif tail:
        warnings.append('preamble is missing the date; place of origin may be misread')
    result['place_of_origin'] = ' '.join(tail) or None
    return result, warnings


def _read_phone_line(line: str) -> Optional[Tuple[str, str]]:
    """(phone, email or '') for an address line that holds a telephone number,
    with or without TEL, and maybe the email after it (RRI 2026's sample)."""
    match = _PHONE_LINE_RE.match(line)
    if match and (not match.group(2) or _EMAIL_LINE_RE.match(match.group(2))):
        return ' '.join(match.group(1).split()), match.group(2) or ''
    if re.match(r'^TEL\b', line, re.I):
        return line[3:].lstrip('.: ').strip(), ''
    return None


def _read_email_line(line: str) -> Optional[str]:
    """The email address on an address line, with or without EMAIL, or None."""
    if re.match(r'^EMAIL\b', line, re.I):
        return _decode_nts_email(line[5:].lstrip(': '))
    return _decode_nts_email(line) if _EMAIL_LINE_RE.match(line) else None


def _split_body_address_signature(lines: List[str], preamble_idx: int) -> Tuple[List[str], List[str], List[str], List[str], str]:
    """Split everything after the preamble into (address_lines, body_lines,
    signature_lines, warnings, source). Prefers the two BT breaks; falls back
    to positional heuristics when they're missing or malformed, per D5.

    RRI 2026 prints [TO], [FM] and [AR] beside the parts, and its Winlink
    template sends the signature between the address and the text, after [FM].
    """
    rest = [re.sub(r'\s*\[AR\]?\s*$', '', l, flags=re.I) for l in lines[preamble_idx + 1:]]
    marks = [re.sub(r'[\[\]\s]', '', l).upper() for l in rest]
    bt = [i for i, mark in enumerate(marks) if mark == 'BT']
    fm = marks.index('FM') if 'FM' in marks else None
    warnings: List[str] = []

    def part(start: int, end: Optional[int] = None) -> List[str]:
        end = len(rest) if end is None else end
        return [rest[i] for i in range(start, end) if marks[i] not in ('', 'TO', 'FM', 'AR', 'BT')]

    if bt and fm is not None and fm < bt[0]:
        return part(0, fm), part(bt[0] + 1, bt[1] if len(bt) > 1 else None), part(fm + 1, bt[0]), warnings, 'bt_block'
    if len(bt) >= 2:
        return part(0, bt[0]), part(bt[0] + 1, bt[1]), part(bt[1] + 1), warnings, 'bt_block'

    warnings.append('BT breaks missing or malformed; used positional heuristics')
    content = part(0)
    if len(content) < 2:
        return content, [], [], warnings, 'heuristic'

    # The address runs to the ZIP code and any phone or email line after it;
    # the last line is the signature, and the text is what lies between.
    middle = [l.strip() for l in content[:-1]]
    is_contact = [_read_phone_line(l) is not None or _read_email_line(l) is not None for l in middle]
    address_end = next((i for i, l in enumerate(middle) if i and _ZIP_AT_END_RE.search(l)), None)
    if address_end is None:
        address_end = next((i for i, contact in enumerate(is_contact) if contact), 0)
    while address_end + 1 < len(middle) and is_contact[address_end + 1]:
        address_end += 1
    return content[:address_end + 1], content[address_end + 1:-1], [content[-1]], warnings, 'heuristic'


def _parse_address_block(address_lines: List[str]) -> Tuple[Dict[str, Optional[str]], List[str], List[str]]:
    warnings: List[str] = []
    extra_lines: List[str] = []
    result: Dict[str, Optional[str]] = {
        'to_name': None, 'to_callsign': None, 'to_address': None,
        'to_city_state': None, 'to_zip': None, 'to_phone': None, 'to_email': None,
    }
    content: List[str] = []
    for raw in address_lines:
        line = raw.strip()
        if not line:
            continue
        if content:
            phone = _read_phone_line(line)
            if phone:
                result['to_phone'] = phone[0]
                if phone[1]:
                    result['to_email'] = _decode_nts_email(phone[1])
                continue
            email = _read_email_line(line)
            if email:
                result['to_email'] = email
                continue
        content.append(line)

    if content:
        first_tokens = content[0].split()
        if len(first_tokens) > 1 and _CALLSIGN_RE.match(first_tokens[-1].upper()):
            result['to_callsign'] = first_tokens[-1].upper()
            result['to_name'] = ' '.join(first_tokens[:-1])
        else:
            result['to_name'] = content[0]
        content = content[1:]

    # The city is the line that ends in a ZIP code. Lines before it are the
    # address, which may have an extra one for an institution (MPG 1.2.2) or
    # a title (RRI 2026).
    zip_line = next((i for i, line in enumerate(content) if _ZIP_AT_END_RE.search(line)), None)
    city_line = zip_line if zip_line is not None else min(1, len(content) - 1)
    if content:
        result['to_address'] = ' '.join(content[:city_line]) or None
        extra_lines = content[city_line + 1:]
        zip_code = _ZIP_AT_END_RE.search(content[city_line])
        if zip_code:
            result['to_zip'] = '-'.join(part for part in zip_code.groups() if part)
            result['to_city_state'] = content[city_line][:zip_code.start()].strip() or None
        else:
            result['to_city_state'] = content[city_line]
            warnings.append('no ZIP code found in address block')

    return result, warnings, extra_lines


def parse_nts_radiogram(text: str) -> Dict[str, Any]:
    """Tolerant, stateless radiogram parser. Writes nothing to the database.

    Returns a dict shaped {form_type, fields, check_stated, check_count,
    warnings, unparsed_lines[, raw_text]}. Each entry in `fields` carries
    value/source/confidence (see TRAFFIC-HANDLING-DESIGN.md D5). Raises only
    on empty input or input over the 32 KB cap; everything else parses to
    something, even if that something is form_type == "unknown".
    """
    if not text or not text.strip():
        raise ValueError('input is empty')
    if len(text.encode('utf-8')) > MAX_IMPORT_SIZE:
        raise ValueError('input exceeds the 32 KB import size cap')

    lines = text.replace('\r\n', '\n').replace('\r', '\n').split('\n')
    preamble_idx = _detect_radiogram_shape(lines)
    if preamble_idx is None:
        return {
            'form_type': 'unknown',
            'fields': {},
            'warnings': ['first non-blank line does not match a radiogram preamble (NR ...)'],
            'unparsed_lines': [l for l in lines if l.strip()],
            'raw_text': text,
        }

    fields: Dict[str, Dict[str, Any]] = {}
    warnings: List[str] = []

    def _set(name: str, value: Any, source: str, confidence: str) -> None:
        fields[name] = {'value': value, 'source': source, 'confidence': confidence}

    preamble, preamble_warnings = _parse_preamble(lines[preamble_idx])
    warnings.extend(preamble_warnings)
    preamble_confidence = 'low' if preamble_warnings else 'high'

    _set('number', preamble['number'], 'bt_block', preamble_confidence if preamble['number'] else 'low')

    prec = preamble['precedence']
    prec_confidence = 'high' if prec in _PRECEDENCE_LETTERS else 'low'
    if prec and prec not in _PRECEDENCE_LETTERS:
        warnings.append('precedence {!r} is not one of R/W/P/E/C'.format(prec))
    _set('precedence', prec, 'bt_block', prec_confidence)

    if preamble['handling']:
        _set('handling', preamble['handling'], 'bt_block', 'high')

    origin = preamble['station_of_origin']
    origin_confidence = 'high' if origin and _CALLSIGN_RE.match(origin) else 'low'
    if origin and origin_confidence == 'low':
        warnings.append('station_of_origin {!r} does not look like a callsign'.format(origin))
    _set('station_of_origin', origin, 'bt_block', origin_confidence)

    _set('place_of_origin', preamble['place_of_origin'], 'bt_block', preamble_confidence)

    filed_time = preamble['filed_time']
    time_confidence = 'high' if filed_time and _HHMM_RE.match(filed_time) else 'low'
    if filed_time and time_confidence == 'low':
        warnings.append('filed_time {!r} is not a UTC time (HHMM)'.format(filed_time))
    _set('filed_time', filed_time, 'bt_block', time_confidence)

    check_stated = preamble['check_stated']

    address_lines, body_lines, signature_lines, split_warnings, source = _split_body_address_signature(lines, preamble_idx)
    warnings.extend(split_warnings)

    address, address_warnings, extra_lines = _parse_address_block(address_lines)
    warnings.extend(address_warnings)
    # A radiogram-ICS213 has its subject on the line after the signature
    unparsed_lines = extra_lines + [l.strip() for l in signature_lines[1:]]

    for name in ('to_name', 'to_callsign', 'to_address', 'to_city_state', 'to_zip', 'to_phone', 'to_email'):
        value = address.get(name)
        if value:
            confidence = 'high'
            if name == 'to_zip' and not _US_ZIP_RE.match(value):
                warnings.append('to_zip {!r} does not look like a US ZIP'.format(value))
                confidence = 'low'
            elif name == 'to_callsign' and not _CALLSIGN_RE.match(value):
                warnings.append('to_callsign {!r} does not look like a callsign'.format(value))
                confidence = 'low'
            field_source = source
        elif name in _ADDRESS_OPTIONAL_FIELDS:
            confidence = 'high'  # legitimately absent, not a parse failure
            field_source = 'unparsed'
        else:
            confidence = 'low'
            field_source = 'unparsed'
            warnings.append('{} not found in address block'.format(name))
        _set(name, value, field_source, confidence)

    signature_value = signature_lines[0].strip() if signature_lines else None
    if not signature_value:
        warnings.append('signature not found')
    _set('signature', signature_value, source if signature_value else 'unparsed', 'high' if signature_value else 'low')

    body_raw = ' '.join(l.strip() for l in body_lines if l.strip())
    if body_raw:
        normalized_body, check_count = normalize_and_count(body_raw)
    else:
        normalized_body, check_count = '', 0
        warnings.append('message body not found')

    check_mismatch = check_stated is not None and check_stated != check_count
    if check_mismatch:
        warnings.append(
            'stated check {} does not match computed check {}; verify with the sending station'.format(
                check_stated, check_count
            )
        )
    text_source = source if body_raw else 'unparsed'
    _set('text', normalized_body, text_source, 'low' if (check_mismatch or not body_raw) else 'high')
    _set('check', check_count, text_source, 'low' if check_mismatch else 'high')

    return {
        'form_type': 'RADIOGRAM',
        'fields': fields,
        'check_stated': check_stated,
        'check_count': check_count,
        'warnings': warnings,
        'unparsed_lines': unparsed_lines,
    }
