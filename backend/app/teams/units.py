"""Keep the team's unit tree within its configured levels."""
from datetime import date

from fastapi import HTTPException
from sqlalchemy import or_, select

from app.models import TeamUnit, TeamUnitAssignment


async def get_team_unit(db, team_id: int, unit_id: int) -> TeamUnit:
    unit = await db.get(TeamUnit, unit_id)
    if unit is None or unit.team_id != team_id:
        raise HTTPException(404, "Unit not found.")
    return unit


async def place_unit(db, team_id: int, parent_id: int | None, level_count: int, unit: TeamUnit | None = None) -> int:
    """Validate a parent and return the level, updating descendant levels on a move."""
    level = 0
    if parent_id is not None:
        parent = await get_team_unit(db, team_id, parent_id)
        if parent.archived_at is not None:
            raise HTTPException(400, "Choose a unit that has not been archived.")
        level = parent.level + 1

    placements = []
    if unit is not None:
        children: dict[int, list[TeamUnit]] = {}
        for child in (await db.scalars(select(TeamUnit).where(TeamUnit.team_id == team_id))).all():
            children.setdefault(child.parent_id, []).append(child)

        # Moving a unit moves its whole branch and cannot turn that branch into a loop.
        stack = [(unit, level)]
        visited = set()
        while stack:
            child, child_level = stack.pop()
            if child.id == parent_id or child.id in visited:
                raise HTTPException(400, "A unit cannot be under itself or one of its units.")
            visited.add(child.id)
            placements.append((child, child_level))
            stack.extend((descendant, child_level + 1) for descendant in children.get(child.id, []))

    if level >= level_count or any(
        child_level >= level_count for child, child_level in placements if child.archived_at is None
    ):
        raise HTTPException(400, "This move exceeds the team's unit levels.")
    for child, child_level in placements:
        if child is not unit and child.level != child_level:
            child.version += 1
        child.level = child_level
    return level


async def check_unit_archive(db, unit: TeamUnit, today: date) -> None:
    """Keep a unit open while it has open assignments or unarchived children."""
    assignments = select(TeamUnitAssignment.id).where(
        TeamUnitAssignment.unit_id == unit.id,
        or_(TeamUnitAssignment.ends_on.is_(None), TeamUnitAssignment.ends_on >= today),
    )
    children = select(TeamUnit.id).where(TeamUnit.parent_id == unit.id, TeamUnit.archived_at.is_(None))
    if await db.scalar(select(or_(assignments.exists(), children.exists()))):
        raise HTTPException(409, "Move the assigned members and archive or move the units below this one first.")
