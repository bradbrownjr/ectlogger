"""What a typed title says about who leads a county team.

Titles are free text (TeamAppointment). ARRL's names are Emergency Coordinator
and Assistant Emergency Coordinator (July 2025 ARES Plan, "ARES Staff
Positions"); teams also write EC, AEC, Asst EC, Deputy EC. A district's or
section's coordinator is not a county's. A title grants nothing: this only says
who a section means by "County leaders", and whom a county sheet lists as EC.

frontend/src/utils/countySheets.ts isEc follows the same rule, with the same
table of spellings in its test.
"""
import re

from app.teams.setup import is_backup_title

_COORDINATOR = r"(?:emergency coordinator|ec)"
_HELPS = r"(?:assistant|asst|associate|deputy|alternate|alt|vice)"
_ASSISTANT = re.compile(rf"\baec\b|\b{_HELPS} (?:county |ares |races )*{_COORDINATOR}\b")
_EC = re.compile(rf"\b{_COORDINATOR}\b")
# Over more than a county, or no longer held whatever its dates say.
_NOT_THIS = re.compile(r"\b(?:district|section|state|division|dec|sec|adec|asec|former|past|retired|emeritus)\b")


def _words(title):
    return " ".join(re.sub(r"[^a-z0-9]+", " ", title.casefold()).split())


def is_assistant_title(title) -> bool:
    said = _words(title)
    return _ASSISTANT.search(said) is not None and _NOT_THIS.search(said) is None


def is_ec_title(title) -> bool:
    """The county's own Emergency Coordinator, however it is written."""
    said = _words(title)
    return _EC.search(said) is not None and _ASSISTANT.search(said) is None and _NOT_THIS.search(said) is None


def is_county_leader_title(title) -> bool:
    return is_ec_title(title) or is_assistant_title(title) or is_backup_title(title)
