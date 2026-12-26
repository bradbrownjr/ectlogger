"""
The NTS text rules (app/traffic/nts_text.py). The cases in
fixtures/nts_text_vectors.json are written from the documents that module
names, not from its output, and frontend/src/utils/ntsText.test.ts runs the
same file so the live preview and the stored text agree.
"""
import json
from pathlib import Path

import pytest

from app.traffic.nts_text import (
    count_nts_check,
    encode_nts_email,
    format_nts_check,
    format_nts_phone,
    format_nts_zip,
    normalize_and_count,
    normalize_nts_text,
    sanitize_nts_address,
)

VECTORS = json.loads((Path(__file__).parent / "fixtures" / "nts_text_vectors.json").read_text())


@pytest.mark.parametrize("vector", VECTORS, ids=lambda v: v["raw"][:30])
def test_normalize_nts_text(vector):
    assert normalize_nts_text(vector["raw"]) == vector["expected_normalized"]


@pytest.mark.parametrize("vector", VECTORS, ids=lambda v: v["raw"][:30])
def test_normalized_text_is_left_alone(vector):
    """Re-saving a draft or importing a copy must not change it again."""
    assert normalize_nts_text(vector["expected_normalized"]) == vector["expected_normalized"]


@pytest.mark.parametrize("text, check", [
    # MPG 1.3.4's own examples
    ("145R67", 1), ("34TH/CMD", 1), ("X 73", 2), ("555 5678", 2), ("ARL SIXTY", 2),
    ("301 555 3456", 3), ("55 DASH 56XA", 3), ("ARL SIXTY SEVEN", 3),
    # A long run of digits is one group, whatever its length
    ("123456", 1), ("", 0),
])
def test_check_counts_groups(text, check):
    assert count_nts_check(text) == check


def test_check_counts_what_is_sent():
    assert normalize_and_count("Wow! Great, right.") == ("WOW EXCLAMATION GREAT COMMA RIGHT", 5)


def test_check_says_arl_when_the_text_holds_one():
    text, check = normalize_and_count("ARL 46 love Mom")
    assert format_nts_check(check, text) == "ARL 5"
    assert format_nts_check(9, "A PLAIN TEXT") == "9"
    # Only the word itself
    assert format_nts_check(2, "HELLO EARL") == "2"


@pytest.mark.parametrize("raw, expected", [
    ("(207) 555-1212", "207 555 1212"), ("+1 207 555 1212", "207 555 1212"), ("555-1212", "555 1212"),
    ("833-377-0722 x700", "833 377 0722 X 700"), ("833 377 0722 ext. 700", "833 377 0722 X 700"),
    ("020 7946 0958", "020 7946 0958"), ("", ""),
])
def test_phone(raw, expected):
    assert format_nts_phone(raw) == expected


@pytest.mark.parametrize("raw, expected", [
    ("06111", "06111"), ("21117-2345", "21117 DASH 2345"), ("K1A 0B1", "K1A 0B1"), ("", ""),
])
def test_zip(raw, expected):
    assert format_nts_zip(raw) == expected


def test_address_and_email():
    assert sanitize_nts_address("St. John's, Apt #5-B c/o O’Brien & Sons") == "ST JOHNS APT NR 5 DASH B C/O OBRIEN AND SONS"
    assert encode_nts_email("jim_k@radio-relay.org") == "JIM UNDERSCORE K ATSIGN RADIO DASH RELAY DOT ORG"
