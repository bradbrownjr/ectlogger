"""Retention (TEAM-MANAGEMENT-NOTES.md section 8): removes only what a team's own
settings name, once a day, and clears a former member's contact details on
request.

What each rule covers, and nothing else:
- retention.closed_application_days: declined and withdrawn applications.
  Approved ones stay, as the record of how someone joined; pending ones are
  still open.
- retention.draft_application_days: applications still in draft.
- retention.former_contact_days: the contact details of a record in stage
  "historical". Name, callsigns, stage, dates, unit number, appointments,
  unit assignments and the team history stay. Values of the team's own
  fields marked contact_detail go with them, and so do the contact answers
  in the person's applications; other team fields stay.
- retention.import_source_days: a committed or reversed import's original
  cells and applied changes (imports/service.py::purge_imports). Its counts
  and row outcomes stay. An import left as a draft is deleted after 14 days
  whatever the setting.
- retention.tag_whereabouts_days (kept unless the team sets a number): after
  a board closes, remove location references, place text, tasks and all event notes. Keep participation.
  The same number of days after a callout closes, remove the notes on its
  calls and answers. Who was called, when, and what they answered stay.

A current member's record, the team history, and anything outside Teams are
never touched. A removed value is never written to the history.

Training records, level sign-offs and certificate files are never removed by
the job: they stay when a member leaves, as issued items do. Staff delete a
former member's training only when the member asks, by ticking "Also delete
their training records and certificates" while removing contact details
(delete_training; Brad, 2026-12-15).
"""
import asyncio
import json
from datetime import date, datetime, timedelta, timezone
from typing import Dict, Optional

from sqlalchemy import and_, delete, func, or_, select, update

from app.models import (
    Team, TeamActivitySeries, TeamApplication, TeamCallout, TeamCalloutAnswer, TeamCalloutAttempt, TeamMemberInvite,
    TeamMemberProfile, TeamMembership, TeamMemberTag, TeamMemberTagEvent, TeamPlannedActivity, TeamPolicySetting,
    TeamTagBoard, TextReply,
)
from app.teams.custom_fields import clear_contact_values, has_contact_values
from app.teams.deletion import purge_due_teams
from app.teams.history import record_team_history
from app.teams.invites import record_invite_history
from app.teams.locks import lock_team
from app.teams.policy import REGISTER, RETENTION_KEYS

# Who the history names for a change nobody made by hand.
RETENTION_ACTOR = "ECTLogger"

# The profile columns that hold a former member's contact details. Cleared to
# null; the member's sharing choices are not contact details and stay.
CONTACT_COLUMNS = ("email", "phone_cell", "phone_home", "ok_to_text", "ok_to_call", "address", "town", "county", "winlink_address",
                   "packet_address", "ham_extensions", "post_offices")


def has_contact_details(membership, profile) -> bool:
    """True while the team still holds, or shows, any contact detail on the
    record's profile. A linked record in account mode shows the account's
    address, so it counts until clearing sets it to "own". Invites are
    checked separately (_invite_holds_address)."""
    if profile is None:
        return False
    if profile.email_mode == "account" and membership.user_id is not None:
        return True
    return any(getattr(profile, column) not in (None, "") for column in CONTACT_COLUMNS)


def _invite_holds_address(membership_id, now):
    """An invite to the record that still holds an address, or is still open.
    The invite dialog takes an address the profile may never have had, so a
    record with an empty profile can still hold one here."""
    return select(TeamMemberInvite.id).where(
        TeamMemberInvite.membership_id == membership_id,
        or_(TeamMemberInvite.email != "",
            and_(TeamMemberInvite.used_at.is_(None), TeamMemberInvite.revoked_at.is_(None),
                 TeamMemberInvite.expires_at > now)),
    ).limit(1)


async def _applications_with_contact(db, membership) -> list:
    """[(application, answers)] still holding contact answers: the one that
    made this record, and any other the same person sent the team. A draft is
    the applicant's own and is never looked at."""
    mine = TeamApplication.membership_id == membership.id
    if membership.user_id is not None:
        mine = or_(mine, TeamApplication.user_id == membership.user_id)
    rows = await db.scalars(select(TeamApplication).where(
        TeamApplication.team_id == membership.team_id, TeamApplication.submitted_at.is_not(None), mine))
    found = [(row, json.loads(row.answers)) for row in rows]
    return [(row, answers) for row, answers in found if answers.get("contact", {}).get("values")]


async def contact_left(db, membership, profile) -> bool:
    """Whether clear_contact_details would find anything to clear."""
    return (has_contact_details(membership, profile)
            or await db.scalar(_invite_holds_address(membership.id, datetime.now(timezone.utc))) is not None
            or await has_contact_values(db, membership.id)
            or bool(await _applications_with_contact(db, membership)))


async def clear_contact_details(db, membership, profile, actor, *, how: str) -> bool:
    """Clear a former member's contact details and revoke their open invites.
    Adds the history rows to the caller's transaction and returns False, with
    no change and no history, when nothing is left to clear (so a cleared
    record is not cleared twice). The caller checks the record is historical
    and who may do it. `actor` is None for the retention job."""
    now = datetime.now(timezone.utc)
    if not await contact_left(db, membership, profile):
        return False
    for column in CONTACT_COLUMNS:
        setattr(profile, column, None)
    # Their application keeps its other answers, as the record of how they joined.
    for application, answers in await _applications_with_contact(db, membership):
        answers["contact"]["values"] = {}
        application.answers = json.dumps(answers)
    # Team fields the team marked as contact details go too; the others stay, like skills.
    await clear_contact_values(db, membership.id)
    # A linked record in account mode follows the account's address; own mode
    # with no address holds nothing.
    profile.email_mode = "own"
    profile.version += 1
    profile.updated_at, profile.updated_by_id = now, actor.id if actor is not None else None
    label = None if actor is not None else RETENTION_ACTOR
    # An invite to an address the team no longer holds should not stay usable.
    open_invites = await db.scalars(select(TeamMemberInvite).where(
        TeamMemberInvite.membership_id == membership.id, TeamMemberInvite.used_at.is_(None),
        TeamMemberInvite.revoked_at.is_(None), TeamMemberInvite.expires_at > now,
    ))
    for invite in open_invites:
        invite.revoked_at = now
        record_invite_history(db, membership, invite, "invite.revoked", actor, actor_label=label,
                              reason="contact_cleared")
    # Every invite to this record kept the address it was sent to; blank it too,
    # or clearing the profile would leave the address on the invite rows.
    for invite in await db.scalars(select(TeamMemberInvite).where(TeamMemberInvite.membership_id == membership.id)):
        invite.email = ""
    record_team_history(db, membership.team_id, "member.contact_cleared", actor, membership, {"how": how},
                        actor_label=label)
    return True


async def holds_training(db, membership_id: int) -> bool:
    """Whether the record still holds any training record or level sign-off
    (a certificate is always on a record), so staff can delete them on the
    member's request (delete_training)."""
    from app.models import TeamTrainingLevelRecord, TeamTrainingRecord
    for model in (TeamTrainingRecord, TeamTrainingLevelRecord):
        if await db.scalar(select(model.id).where(model.membership_id == membership_id).limit(1)) is not None:
            return True
    return False


async def delete_training(db, membership, actor):
    """Delete a former member's training records, level sign-offs and the
    records' certificate files, at the member's request. Adds the deletes and
    one history row (counts only) to the caller's transaction, and returns
    (counts, certificate paths): the caller unlinks the paths after the
    commit (library.remove_files). Nothing to delete writes no history.
    The caller checks the record is historical and who may do it."""
    from app.models import TeamTrainingLevelRecord, TeamTrainingRecord
    from app.teams import training as T
    records = (await db.scalars(select(TeamTrainingRecord).where(
        TeamTrainingRecord.membership_id == membership.id))).all()
    levels = (await db.scalars(select(TeamTrainingLevelRecord.id).where(
        TeamTrainingLevelRecord.membership_id == membership.id))).all()
    paths = [p for p in (T.certificate_path(membership.team_id, r) for r in records) if p is not None]
    counts = {"records": len(records), "levels": len(levels), "certificates": len(paths)}
    if records:
        await db.execute(delete(TeamTrainingRecord).where(TeamTrainingRecord.membership_id == membership.id))
    if levels:
        await db.execute(delete(TeamTrainingLevelRecord).where(TeamTrainingLevelRecord.membership_id == membership.id))
    if records or levels:
        record_team_history(db, membership.team_id, "member.training_deleted", actor, membership, dict(counts))
    return counts, paths


def _days(value) -> Optional[int]:
    """A setting's number of days, or None for keep. Anything that is not a
    positive whole number counts as keep, so a bad stored value deletes nothing."""
    return value if type(value) is int and value > 0 else None


def _former_since(membership) -> Optional[date]:
    """When the record became historical: its historical date, else the day
    its stage last changed. None when neither is known; nothing is guessed."""
    if membership.historical_on is not None:
        return membership.historical_on
    if membership.stage_changed_at is not None:
        return membership.stage_changed_at.astimezone(timezone.utc).date()
    return None


async def _team_settings(db, team_id: int) -> Dict[str, object]:
    """{retention key: days or None} for one team, read inside that team's
    lock. A key with no row reads as its register default, the same as
    policy.settings_dict."""
    rows = await db.execute(select(TeamPolicySetting.key, TeamPolicySetting.value)
                            .where(TeamPolicySetting.team_id == team_id, TeamPolicySetting.key.in_(RETENTION_KEYS)))
    return {key: json.loads(value) for key, value in rows}


async def _clear_tag_whereabouts(db, team_id, cutoff, counts):
    """Section 8: the clock starts at board close, even for a visit still
    open. Check for non-null fields so subsequent passes only count new
    material, e.g. a note on a late assisted departure."""
    boards = select(TeamTagBoard.id).where(
        TeamTagBoard.team_id == team_id, TeamTagBoard.closed_at <= cutoff)
    cleared = await db.execute(update(TeamMemberTag).where(
        TeamMemberTag.board_id.in_(boards),
        or_(TeamMemberTag.place_text.is_not(None), TeamMemberTag.location_id.is_not(None),
            TeamMemberTag.task_label.is_not(None), TeamMemberTag.expected_in_at.is_not(None)),
    ).values(place_text=None, location_id=None, task_label=None, expected_in_at=None))
    # A meeting's own place says where its attendees were. Its notes are the
    # meeting's record and stay.
    await db.execute(update(TeamTagBoard).where(
        TeamTagBoard.id.in_(boards),
        or_(TeamTagBoard.place_text.is_not(None), TeamTagBoard.location_id.is_not(None)),
    ).values(place_text=None, location_id=None))
    # The plan it was started from holds the same place, as does a date that
    # passed without being started. A series still repeating keeps its place.
    plan = TeamPlannedActivity
    await db.execute(update(plan).where(
        plan.team_id == team_id, or_(plan.board_id.in_(boards), plan.board_id.is_(None) & (plan.ends_at <= cutoff)),
        or_(plan.place_text.is_not(None), plan.location_id.is_not(None)),
    ).values(place_text=None, location_id=None))
    await db.execute(update(TeamActivitySeries).where(
        TeamActivitySeries.team_id == team_id, TeamActivitySeries.ended_at <= cutoff,
        or_(TeamActivitySeries.place_text.is_not(None), TeamActivitySeries.location_id.is_not(None)),
    ).values(place_text=None, location_id=None))
    # A handover belongs directly to the board. Joining through a visit
    # would leave its briefing behind.
    notes = await db.execute(update(TeamMemberTagEvent).where(
        TeamMemberTagEvent.board_id.in_(boards), TeamMemberTagEvent.note.is_not(None)
    ).values(note=None))
    if cleared.rowcount:
        counts["tag_whereabouts_cleared"] = cleared.rowcount
    if notes.rowcount:
        counts["tag_notes_cleared"] = notes.rowcount


async def _clear_callout_notes(db, team_id, cutoff, counts):
    """Notes on calls and answers, and the words of texts sent back, once the callout has been closed that long.
    Reopening one clears closed_at, so its clock starts over at the next close."""
    closed = select(TeamCallout.id).where(TeamCallout.team_id == team_id, TeamCallout.closed_at <= cutoff)
    cleared = 0
    for model in (TeamCalloutAttempt, TeamCalloutAnswer, TextReply):
        result = await db.execute(update(model).where(
            model.callout_id.in_(closed), model.note.is_not(None)).values(note=None))
        cleared += result.rowcount or 0
    if cleared:
        counts["callout_notes_cleared"] = cleared


async def _apply_to_team(db, team_id: int, settings: Dict[str, object], now: datetime) -> Dict[str, int]:
    def days(key):
        return _days(settings[key] if key in settings else REGISTER[key].default)

    counts = {"applications_deleted": 0, "drafts_deleted": 0, "contacts_cleared": 0, "imports_purged": 0}

    closed = days("retention.closed_application_days")
    if closed is not None:
        # Declined: when it was decided. Withdrawn: when it was withdrawn, which
        # is its last update (a withdrawal sets no decision time).
        when = func.coalesce(TeamApplication.decided_at, TeamApplication.updated_at, TeamApplication.created_at)
        result = await db.execute(delete(TeamApplication).where(
            TeamApplication.team_id == team_id, TeamApplication.status.in_(("declined", "withdrawn")),
            when < now - timedelta(days=closed)))
        counts["applications_deleted"] = result.rowcount or 0

    drafts = days("retention.draft_application_days")
    if drafts is not None:
        when = func.coalesce(TeamApplication.updated_at, TeamApplication.created_at)
        result = await db.execute(delete(TeamApplication).where(
            TeamApplication.team_id == team_id, TeamApplication.status == "draft",
            when < now - timedelta(days=drafts)))
        counts["drafts_deleted"] = result.rowcount or 0

    former = days("retention.former_contact_days")
    cleared = []
    if former is not None:
        today = now.astimezone(timezone.utc).date()
        rows = await db.execute(
            select(TeamMembership, TeamMemberProfile)
            .join(TeamMemberProfile, TeamMemberProfile.membership_id == TeamMembership.id)
            .where(TeamMembership.team_id == team_id, TeamMembership.stage == "historical"))
        for membership, profile in rows.all():
            since = _former_since(membership)
            if since is None or (today - since).days < former:
                continue
            if await clear_contact_details(db, membership, profile, None, how="retention"):
                cleared.append(membership)
        counts["contacts_cleared"] = len(cleared)

    from app.teams.imports.service import purge_imports
    counts["imports_purged"] = await purge_imports(db, team_id, days("retention.import_source_days"), now)

    whereabouts = days("retention.tag_whereabouts_days")
    if whereabouts is not None:
        cutoff = now - timedelta(days=whereabouts)
        await _clear_tag_whereabouts(db, team_id, cutoff, counts)
        await _clear_callout_notes(db, team_id, cutoff, counts)

    if any(counts.values()):
        record_team_history(db, team_id, "retention.applied", None, None, dict(counts), actor_label=RETENTION_ACTOR)
    return counts


async def apply_retention(db, now: Optional[datetime] = None) -> Dict[int, Dict[str, int]]:
    """Apply every team's retention settings as of `now` and commit.
    Returns {team_id: counts} for each team where anything was removed.
    Archived teams are included: archiving is not a reason to keep personal
    details. One team failing is logged and rolled back without stopping the
    others."""
    from app.logger import logger

    now = now or datetime.now(timezone.utc)
    team_ids = (await db.scalars(select(Team.id).order_by(Team.id))).all()
    result: Dict[int, Dict[str, int]] = {}
    for team_id in team_ids:
        try:
            # One transaction per team: take its write lock, the same one a
            # manager's change takes, then read its settings and records as
            # they are now. A setting changed while an earlier team was being
            # processed is honoured, and no member can be made current again
            # between the read and the clearing.
            if await lock_team(db, team_id) is None:
                await db.rollback()
                continue  # deleted since the list was read
            counts = await _apply_to_team(db, team_id, await _team_settings(db, team_id), now)
            await db.commit()
        except Exception as exc:
            await db.rollback()
            logger.error("TEAMS", f"Retention failed for team {team_id}: {exc}")
            continue
        if any(counts.values()):
            result[team_id] = counts
    return result


class TeamRetentionService:
    """Once a day in the web service: apply_retention, then teams/deletion.py. Same shape as
    app.audit.AuditPruneService."""

    INTERVAL_SECONDS = 24 * 3600

    def __init__(self):
        self._task = None

    async def start(self):
        if self._task is None:
            self._task = asyncio.create_task(self._run_loop())

    async def stop(self):
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _run_loop(self):
        from app.database import AsyncSessionLocal
        from app.logger import logger

        await asyncio.sleep(120)
        while True:
            try:
                async with AsyncSessionLocal() as db:
                    result = await apply_retention(db)
                if result:
                    logger.info("TEAMS", f"Retention applied to {len(result)} team(s)")
                async with AsyncSessionLocal() as db:
                    gone = await purge_due_teams(db)
                if gone:
                    logger.info("TEAMS", f"Deleted {len(gone)} team(s) after the grace period")
            except Exception as exc:
                logger.error("TEAMS", f"Team retention failed: {exc}")
            await asyncio.sleep(self.INTERVAL_SECONDS)


team_retention_service = TeamRetentionService()
