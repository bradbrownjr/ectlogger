"""Background check steps on a member's record, and the team's setting for them.

Cumberland County EMA's "Background Check Authorization Form" asks for a name,
a date of birth, previous names, a signature and a date. The member prints,
signs and sends it; the agency keeps it. ECTLogger never stores the form, a
scan of it, the date of birth, or any detail of a result (Brad, 2026-12-16).
What the record holds is the step, the date of each step, and which served
agency checked.

Steps (constants.BACKGROUND_CHECK): "not_started"; "sent" (the team gave the
member the form); "submitted" (the member returned it to the agency);
"approved"; and "unknown" for a record nobody has set. There is no "not
approved" step: the app never records a criminal history outcome, so a check
that does not clear is handled by the lead as any other change of stage.

The team setting "Members need a background check" (background_check.required,
off by default) decides whether anything is asked of anyone. When it is off the
steps are information only. When it is on:

- the member gets an action item while their step is unknown, not_started or
  sent, and a quiet one while it is submitted (routers/teams_attention.py);
- roster staff get a roster view and a Needs attention row;
- a step never blocks a check-in, a deployment, a net role or a callout.

It applies to teammates only: active, reserve and trainee records.

Renewal: with background_check.renew_months set, an approved record is due again
on its approved date plus that many months (blank: never). An approved record
with no approved date has no renewal date, so it is never called due: a fact
nobody recorded is not invented.

Who may set what is in access.py (the BACKGROUND group, may_mark_background_submitted).
A member whose approved check is due again may also say "I sent the form": the
step becomes "submitted" with the new date, and the approved date stays as
history until staff approve again.

SUBMIT_DAY_SLACK_DAYS: a member's "I sent the form" may carry the day on their
own calendar as the submitted date. The server takes it only within a day of
today's UTC date (their local day can differ by that much) and otherwise uses
today's UTC date when none is sent.
"""
import calendar
import json
from dataclasses import dataclass
from datetime import date
from typing import Dict, Optional

from sqlalchemy import select

from app.teams.constants import TEAMMATE_STAGES
from app.teams.policy import REGISTER

REQUIRED_KEY = "background_check.required"
AGENCY_KEY = "background_check.agency_id"
FORM_KEY = "background_check.form_id"
RENEW_KEY = "background_check.renew_months"
SETTING_KEYS = (REQUIRED_KEY, AGENCY_KEY, FORM_KEY, RENEW_KEY)

# How far a member's own submitted date may be from today's UTC date.
SUBMIT_DAY_SLACK_DAYS = 1

# Months between approval and the next check, when the team sets one.
RENEW_MONTHS_MIN, RENEW_MONTHS_MAX = 1, 120

# Every record field of the background check. The first is the step; the date
# of each step has a column of its own (the approved date is the older
# background_check_on).
STEP_FIELD = "background_check"
STEP_DATE_FIELDS = {
    "sent": "background_check_sent_on",
    "submitted": "background_check_submitted_on",
    "approved": "background_check_on",
}
AGENCY_FIELD = "background_check_agency_id"
RECORD_FIELDS = (STEP_FIELD, *STEP_DATE_FIELDS.values(), AGENCY_FIELD)

# What a step is called, the same words the roster, the export and the import use.
STEP_LABELS = {
    "unknown": "Unknown", "not_started": "Not started", "sent": "Sent", "submitted": "Submitted", "approved": "Approved",
}
# The old yes/no/unknown answers an import file or an old export may still hold.
LEGACY_ANSWERS = {"yes": "approved", "no": "not_started"}


@dataclass(frozen=True)
class BackgroundSettings:
    required: bool = False
    agency_id: Optional[int] = None
    form_id: Optional[int] = None
    renew_months: Optional[int] = None


def _whole(value) -> Optional[int]:
    """A stored whole number, or None: a bool or anything else counts as unset."""
    return value if type(value) is int and value > 0 else None


def settings_from(values: Dict[str, object]) -> BackgroundSettings:
    """The setting from {key: value} (a key left out reads its register default)."""
    def read(key):
        return values.get(key, REGISTER[key].default)
    return BackgroundSettings(
        required=read(REQUIRED_KEY) is True, agency_id=_whole(read(AGENCY_KEY)), form_id=_whole(read(FORM_KEY)),
        renew_months=_whole(read(RENEW_KEY)))


async def load_settings(db, team_id: int) -> BackgroundSettings:
    """The team's background check setting, from its rows."""
    from app.models import TeamPolicySetting
    rows = await db.execute(select(TeamPolicySetting.key, TeamPolicySetting.value).where(
        TeamPolicySetting.team_id == team_id, TeamPolicySetting.key.in_(SETTING_KEYS)))
    return settings_from({key: json.loads(value) for key, value in rows})


def add_months(day: date, months: int) -> date:
    """The same day of the month `months` later; a 31st lands on the month's last day."""
    index = day.month - 1 + months
    year, month = day.year + index // 12, index % 12 + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def renewal_due_on(step: Optional[str], approved_on: Optional[date], renew_months: Optional[int]) -> Optional[date]:
    """The day an approved record is due again, or None when it has none."""
    if step != "approved" or approved_on is None or renew_months is None:
        return None
    return add_months(approved_on, renew_months)


def need(step: Optional[str], approved_on: Optional[date], stage: Optional[str], settings: BackgroundSettings,
         today: date) -> Optional[str]:
    """Why a record still needs a background check: its step ("unknown",
    "not_started", "sent", "submitted"), or "renewal" for an approved record
    past its renewal date. None when the team asks nothing, the record is not a
    teammate's, or the check is done."""
    if not settings.required or stage not in TEAMMATE_STAGES:
        return None
    if step == "approved":
        due = renewal_due_on(step, approved_on, settings.renew_months)
        return "renewal" if due is not None and today >= due else None
    return step if step in STEP_LABELS else "unknown"


def fill_step_defaults(profile, values: Dict[str, object], today: date, settings: BackgroundSettings,
                       agency_ok) -> Dict[str, object]:
    """What a change of step fills in when the request did not say: the new
    step's date as today, and for approved the team's agency when the record
    names none. Applied to an edit only, never an import (an import brings
    the dates the file holds, and a file's missing date stays missing).
    agency_ok: whether the team's agency is still active."""
    step = values.get(STEP_FIELD)
    if step is None or step == profile.background_check:
        return {}
    filled = {}
    date_field = STEP_DATE_FIELDS.get(step)
    if date_field and date_field not in values and getattr(profile, date_field) is None:
        filled[date_field] = today
    if (step == "approved" and AGENCY_FIELD not in values and profile.background_check_agency_id is None
            and settings.agency_id is not None and agency_ok):
        filled[AGENCY_FIELD] = settings.agency_id
    return filled


# ========== WHAT THE TEAM'S AGENCY AND FORM ARE, FOR ONE VIEWER ==========

async def active_agency(db, team_id: int, agency_id: Optional[int]):
    """The team's served agency with this id, or None when there is none, it
    belongs to another team, or it was archived (a setting that points at one
    reads as unset rather than naming an agency the team stopped using)."""
    from app.models import TeamServedAgency
    if agency_id is None:
        return None
    agency = await db.get(TeamServedAgency, agency_id)
    return agency if agency is not None and agency.team_id == team_id and agency.archived_at is None else None


async def readable_form(db, team_id: int, form_id: Optional[int], access):
    """The blank form's library item when this viewer may read it, else None.
    A staff-only or draft item is never offered to a member as their form."""
    from app.models import TeamLibraryItem
    if form_id is None:
        return None
    item = await db.get(TeamLibraryItem, form_id)
    if item is None or item.team_id != team_id:
        return None
    from app.teams import access as A
    return item if A.may_read_library_item(access, item) else None


async def detail_for(db, team_id: int, profile, target, access, settings: BackgroundSettings, today: date) -> dict:
    """The member page's two extra keys, for a viewer who reads the record's
    background group: the Checked by agency's name, and what the setting asks
    of this record."""
    from app.models import TeamServedAgency
    from app.teams import access as A
    result = {}
    if profile is None:
        return result
    if profile.background_check_agency_id is not None:
        checked_by = await db.get(TeamServedAgency, profile.background_check_agency_id)
        if checked_by is not None and checked_by.team_id == team_id:
            result["background_check_agency"] = checked_by.name
    renewal_due = need(profile.background_check, profile.background_check_on, target.stage, settings, today) == "renewal"
    info = {"required": settings.required,
            "may_submit": A.may_mark_background_submitted(access, target, profile.background_check, settings.required,
                                                          renewal_due)}
    if settings.required and target.stage in TEAMMATE_STAGES:
        info["needed"] = need(profile.background_check, profile.background_check_on, target.stage, settings, today)
        info["renew_months"] = settings.renew_months
        due = renewal_due_on(profile.background_check, profile.background_check_on, settings.renew_months)
        info["renewal_due_on"] = due
        agency = await active_agency(db, team_id, settings.agency_id)
        info["agency"] = agency.name if agency is not None else None
        form = await readable_form(db, team_id, settings.form_id, access)
        if form is not None:
            info["form"] = {"id": form.id, "kind": form.kind, "title": form.title}
    result["background_check_info"] = info
    return result
