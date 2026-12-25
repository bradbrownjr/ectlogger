"""A team's exercises for a year (app/teams/exercises.py)."""
import csv
import io
from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response

from app import schemas as S
from app.routers.teams_core import Db, Viewer, _team_for
from app.routers.teams_export import download_headers
from app.teams import access as A
from app.teams import exercises as X
from app.teams.maintenance import local_day
from app.utils_csv import spreadsheet_cell

router = APIRouter()
EXERCISES = "/{team_id}/exercises"
Kind = Literal["planned", "board", "net"]
Year = Annotated[int | None, Query(ge=2000, le=2100)]


async def _read(db, team_id, user, year, rule):
    team, access = await _team_for(db, team_id, user, rule)
    instant = datetime.now(timezone.utc)
    data = await X.year_page(db, team, access, user, year or local_day(instant, access.team_timezone).year, instant)
    A.note_support_read(db, access, user, team, "exercises", rule=rule)
    await db.commit()
    return team, data


@router.get(EXERCISES, response_model=S.ExerciseYear)
async def read_exercises(team_id: int, db: Db, user: Viewer, year: Year = None):
    """The team's exercises that year, with its counties' for a section's leadership."""
    return (await _read(db, team_id, user, year, A.may_see_exercises))[1]


@router.get(EXERCISES + ".csv")
async def exercises_csv(team_id: int, db: Db, user: Viewer, year: Year = None):
    """A section's year as a spreadsheet, one row an exercise."""
    team, data = await _read(db, team_id, user, year, A.may_see_section_exercises)
    buffer = io.StringIO(newline="")
    csv.writer(buffer).writerows([spreadsheet_cell(value) for value in row] for row in X.csv_rows(data))
    return Response(buffer.getvalue().encode("utf-8-sig"), media_type="text/csv",
                    headers=download_headers(team, f"exercises-{data.year}-{{day}}.csv"))


@router.get(EXERCISES + "/{kind}/{target_id}", response_model=S.ExerciseEditor)
async def read_exercise(team_id: int, kind: Kind, target_id: int, db: Db, user: Viewer):
    """The details of one, for someone who may change them."""
    _, access = await _team_for(db, team_id, user, A.may_see_exercises)
    return await X.details(db, access, kind, target_id)


@router.put(EXERCISES + "/{kind}/{target_id}", response_model=S.ExerciseEditor)
async def save_exercise(team_id: int, kind: Kind, target_id: int, data: S.ExerciseChange, db: Db, user: Viewer):
    """Save its type, how people took part, messages, and whether it counts as an exercise."""
    _, access = await _team_for(db, team_id, user, A.may_see_exercises, write=True)
    await X.save_details(db, access, user, kind, target_id, data)
    result = await X.details(db, access, kind, target_id)
    await db.commit()
    return result
