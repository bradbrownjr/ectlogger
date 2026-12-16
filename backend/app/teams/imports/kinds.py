"""Each kind loads its targets and records, evaluates rows, and owns its writes and downloads."""
from fastapi import HTTPException

from app.teams.imports import capabilities, equipment, members, stations

KINDS = {"members": members, "equipment": equipment, "stations": stations, "capabilities": capabilities}


def import_kind(name):
    if name not in KINDS:
        raise HTTPException(422, "Choose a kind of import this team can use.")
    return KINDS[name]
