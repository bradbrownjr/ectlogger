"""Each kind loads its targets and records, evaluates rows, and owns its writes and downloads."""
from fastapi import HTTPException

from app.teams.imports import assets, capabilities, equipment, members, past_activities, radio_plans, stations, sweeps

KINDS = {"members": members, "equipment": equipment, "stations": stations, "capabilities": capabilities,
         "assets": assets, "sweeps": sweeps, "radio_plans": radio_plans, "past_activities": past_activities}


def import_kind(name):
    if name not in KINDS:
        raise HTTPException(422, "Choose a kind of import this team can use.")
    return KINDS[name]
