"""The team administrator's Getting started checklist, computed from the
team's real records on every read. Nothing is stored: a step is done when
the thing it asks for exists, so deleting it un-ticks it and a team that did
the work before this panel existed starts with those steps ticked.

Who sees it is access.py::may_see_getting_started (the team's administrator,
team not archived). The step keys are the frontend's
(frontend/src/utils/teamGettingStarted.ts holds the wording and the links).
"""
from sqlalchemy import func, select

from app.models import (
    Team, TeamGrant, TeamLibraryItem, TeamMemberInvite, TeamMembership, TeamSectionLink, TeamServedAgency,
)
from app.teams.constants import TEAMMATE_STAGES

# Section link statuses that count as "asked or linked" (declined and ended do not).
LINK_OPEN = ("pending", "active")


async def getting_started_steps(db, team: Team, viewer_membership_id, *, manage_agencies: bool = False,
                                manage_training: bool = False) -> list[dict]:
    """[{key, done}] in the order the panel shows them. A section team has no
    "link_section" step: it is the team others link to. "add_agency" is
    there only for a viewer who may add one (access.may_manage_agencies,
    which every team administrator may); it is done while the team has an
    agency that is not archived. "choose_training" likewise only for a viewer
    who may manage the team's training (access.may_manage_training); it is
    done once the team chose a starting point, "Start blank" included."""
    # Teammates other than the viewer, and whether any has an account.
    others = (TeamMembership.team_id == team.id, TeamMembership.id != viewer_membership_id)
    has_member = await db.scalar(
        select(TeamMembership.id).where(*others, TeamMembership.stage.in_(TEAMMATE_STAGES)).limit(1)
    ) is not None
    has_account = await db.scalar(
        select(TeamMembership.id).where(*others, TeamMembership.user_id.is_not(None)).limit(1)
    ) is not None
    has_invite = await db.scalar(
        select(TeamMemberInvite.id).join(TeamMembership, TeamMembership.id == TeamMemberInvite.membership_id)
        .where(TeamMembership.team_id == team.id).limit(1)
    ) is not None

    # A live grant held by anyone but the team's founder. When the founder is
    # unknown (their account was deleted), the first live grant is theirs.
    grants = (await db.execute(
        select(TeamGrant.id, TeamMembership.user_id).join(TeamMembership, TeamMembership.id == TeamGrant.membership_id)
        .where(TeamMembership.team_id == team.id, TeamGrant.revoked_at.is_(None))
    )).all()
    if team.created_by_id is None:
        named = len(grants) > 1
    else:
        named = any(user_id != team.created_by_id for _, user_id in grants)

    steps = [
        {"key": "add_members", "done": has_member},
        {"key": "invite_members", "done": has_account or has_invite},
        {"key": "name_manager", "done": named},
    ]
    if team.kind == "team":
        linked = await db.scalar(
            select(TeamSectionLink.id).where(
                TeamSectionLink.team_id == team.id, TeamSectionLink.status.in_(LINK_OPEN),
            ).limit(1)
        ) is not None
        steps.append({"key": "link_section", "done": linked})
    if manage_agencies:
        has_agency = await db.scalar(select(TeamServedAgency.id).where(
            TeamServedAgency.team_id == team.id, TeamServedAgency.archived_at.is_(None)).limit(1)) is not None
        steps.append({"key": "add_agency", "done": has_agency})
    if manage_training:
        from app.teams.training import START_KEY, training_settings
        steps.append({"key": "choose_training", "done": (await training_settings(db, team.id))[START_KEY] is not None})
    has_library = await db.scalar(select(func.count(TeamLibraryItem.id)).where(TeamLibraryItem.team_id == team.id)) > 0
    steps.append({"key": "add_library", "done": has_library})
    return steps
