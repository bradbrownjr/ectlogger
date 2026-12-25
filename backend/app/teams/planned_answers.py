"""Who's coming to a planned activity: Going, Maybe or Can't make it (Brad,
2026-12-24).

- Each member answers for themselves, and may change it until it starts.
- An answer is for the time it was given for. Moving the activity keeps the
  answers and shows them apart, so nobody is counted at a time they never saw;
  moved back, they count again.
- It is a plan and nothing more: no tag, no hours and no attendance come of it.

teams/planned.py calls this. All writes run under the team lock.
"""
from collections import Counter

from fastapi import HTTPException
from sqlalchemy import delete, func, select

from app.models import TeamExercise, TeamMemberProfile, TeamMembership, TeamPlannedActivity, TeamPlannedAnswer, User
from app.teams import access as A
from app.teams.constants import TEAMMATE_STAGES
from app.teams.members import now
from app.teams.people import display_callsign, display_name

ANSWERS = ("going", "maybe", "no")


def _of_teammates(*columns):
    """Somebody who left the team isn't coming as a member."""
    return select(*columns).join(TeamMembership, TeamMembership.id == TeamPlannedAnswer.membership_id).where(
        TeamMembership.stage.in_(TEAMMATE_STAGES))


async def summaries(db, access, plans):
    """{plan id: how many of each answer, and the viewer's own}."""
    found = {plan.id: dict(answers=Counter(), my_answer=None) for plan in plans}
    starts = {plan.id: plan.starts_at for plan in plans}
    for row in await db.scalars(_of_teammates(TeamPlannedAnswer).where(TeamPlannedAnswer.planned_id.in_(found))):
        current = row.starts_at == starts[row.planned_id]
        if current:
            found[row.planned_id]["answers"][row.answer] += 1
        if row.membership_id == access.membership_id:
            found[row.planned_id]["my_answer"] = dict(answer=row.answer, current=current)
    return {key: dict(value, answers={kind: value["answers"][kind] for kind in ANSWERS}) for key, value in found.items()}


async def who(db, access, plan):
    """Everyone who answered, by name, and how many teammates have no answer yet."""
    rows = (await db.execute(
        _of_teammates(TeamPlannedAnswer, TeamMembership, User, TeamMemberProfile)
        .outerjoin(User, User.id == TeamMembership.user_id)
        .outerjoin(TeamMemberProfile, TeamMemberProfile.membership_id == TeamMembership.id)
        .where(TeamPlannedAnswer.planned_id == plan.id))).all()
    people = [dict(membership_id=member.id, name=display_name(member, user, profile),
                   callsign=display_callsign(member, user, profile), answer=row.answer,
                   current=row.starts_at == plan.starts_at) for row, member, user, profile in rows]
    people.sort(key=lambda person: ((person["name"] or person["callsign"] or "").casefold(), person["membership_id"]))
    team = await db.scalar(select(func.count(TeamMembership.id)).where(
        TeamMembership.team_id == access.team_id, TeamMembership.stage.in_(TEAMMATE_STAGES)))
    return people, team - sum(person["current"] for person in people)


async def answer(db, access, plan, value):
    """The viewer's own answer, or None to take it back."""
    if not A.may_answer_planned_activity(access, plan):
        raise HTTPException(403, "Only the team's members can answer.")
    if plan.board_id is not None:
        raise HTTPException(409, "This has already started.")
    if plan.cancelled_at is not None:
        raise HTTPException(409, "This date is cancelled.")
    if plan.ends_at <= now():
        raise HTTPException(409, "This date has passed.")
    row = await db.scalar(select(TeamPlannedAnswer).where(
        TeamPlannedAnswer.planned_id == plan.id, TeamPlannedAnswer.membership_id == access.membership_id))
    if value is None:
        if row is not None:
            await db.delete(row)
    else:
        if row is None:
            row = TeamPlannedAnswer(planned_id=plan.id, membership_id=access.membership_id)
            db.add(row)
        row.answer, row.starts_at, row.answered_at = value, plan.starts_at, now()
    await db.flush()


async def drop_plan(db, plan):
    """Delete a plan with its answers and exercise details. SQLite doesn't enforce the foreign key,
    and it reuses ids, so an answer left behind would turn up on a later plan."""
    await db.execute(delete(TeamPlannedAnswer).where(TeamPlannedAnswer.planned_id == plan.id))
    await db.execute(delete(TeamExercise).where(TeamExercise.planned_id == plan.id))
    await db.delete(plan)


async def not_coming(db, plan):
    """Members who said they can't make this time: they get no reminder."""
    return set((await db.scalars(select(TeamPlannedAnswer.membership_id).where(
        TeamPlannedAnswer.planned_id == plan.id, TeamPlannedAnswer.answer == "no",
        TeamPlannedAnswer.starts_at == plan.starts_at))).all())


async def own_download(db, membership_id):
    """The member's answers for "Download my record"."""
    rows = await db.execute(
        select(TeamPlannedAnswer, TeamPlannedActivity.name)
        .join(TeamPlannedActivity, TeamPlannedActivity.id == TeamPlannedAnswer.planned_id)
        .where(TeamPlannedAnswer.membership_id == membership_id).order_by(TeamPlannedAnswer.starts_at, TeamPlannedAnswer.id))
    return [dict(activity=name, starts_at=row.starts_at, answer=row.answer, answered_at=row.answered_at)
            for row, name in rows]
