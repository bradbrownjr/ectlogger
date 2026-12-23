"""A team's radio plans: the channels and other methods it agreed to use, in
PACE order, kept between incidents (TEAM-ACTIVATION-CALLOUTS.md 5.14).

One record, read by the plan page, the printed card, a net's frequency list
and later the ICS-205. Who may read and change it is access.py;
Written by routers/teams_radio_plans.py and, drafts only, by the CSV import
(teams/imports/radio_plans.py), both through the functions here.

- Editing an adopted plan writes a draft beside it. The adopted version stays
  in force until the draft is adopted, then becomes "replaced".
- A version holds its own copy of each channel's settings
  (TeamRadioPlanEntry.channel), taken when the draft is saved, so what someone
  reads is what they adopt. Editing or merging the shared frequency never
  changes it; the page says when the shared entry reads differently
  (shared_now).
- Whether two lines share a dependency or a channel is worked out where it is
  shown (frontend/src/utils/radioPlan.ts). It is a note, so nothing here
  refuses it.
"""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, Iterable, List, Optional

from fastapi import HTTPException
from sqlalchemy import delete, func, select, update

from app import schemas as S
from app.models import Frequency, TeamOpenAction, TeamRadioPlan, TeamRadioPlanEntry, TeamRadioPlanVersion
from app.services.channel_plan import PLAN_ROLES
from app.services.frequency_merge import MERGE_FIELDS
from app.teams.people import account_label

# Everything a person can tell two shared entries apart by.
CHANNEL_FIELDS = MERGE_FIELDS
TEXT_FIELDS = ("name", "purpose", "start_when", "if_unheard", "switch_authority")
ENTRY_FIELDS = ("role", "kind", "detail", "depends_on", "switch_when", "tested_on", "test_result")


def now():
    return datetime.now(timezone.utc)


def channel_of(frequency: Frequency) -> dict:
    """A shared entry's settings, blank as null."""
    return {name: getattr(frequency, name) or None for name in CHANNEL_FIELDS}


def role_rank(role: str) -> int:
    return PLAN_ROLES.index(role)


# ========== READS ==========

@dataclass
class Plan:
    """A plan with every version loaded, and the entries of those asked for."""
    row: TeamRadioPlan
    versions: List[TeamRadioPlanVersion] = field(default_factory=list)
    entries: Dict[int, List[TeamRadioPlanEntry]] = field(default_factory=dict)

    def _in_state(self, state) -> Optional[TeamRadioPlanVersion]:
        return next((v for v in self.versions if v.state == state), None)

    @property
    def adopted(self):
        return self._in_state("adopted")

    @property
    def draft(self):
        return self._in_state("draft")

    @property
    def earlier(self):
        """Replaced versions, newest first."""
        return sorted((v for v in self.versions if v.state == "replaced"), key=lambda v: -v.number)

    @property
    def name(self) -> str:
        return (self.adopted or self.draft).name


async def entries_of(db, version_ids: Iterable[int]) -> Dict[int, List[TeamRadioPlanEntry]]:
    grouped: Dict[int, List[TeamRadioPlanEntry]] = {}
    for entry in await db.scalars(select(TeamRadioPlanEntry)
                                  .where(TeamRadioPlanEntry.version_id.in_(list(version_ids)))
                                  .order_by(TeamRadioPlanEntry.position, TeamRadioPlanEntry.id)):
        grouped.setdefault(entry.version_id, []).append(entry)
    return grouped


async def load_plans(db, team_id: int, plan_id: Optional[int] = None) -> List[Plan]:
    """The team's plans by name, with the entries of the versions in force and in draft."""
    query = select(TeamRadioPlan).where(TeamRadioPlan.team_id == team_id)
    if plan_id is not None:
        query = query.where(TeamRadioPlan.id == plan_id)
    plans = {row.id: Plan(row) for row in await db.scalars(query)}
    if not plans:
        return []
    for version in await db.scalars(select(TeamRadioPlanVersion).where(TeamRadioPlanVersion.plan_id.in_(plans))):
        plans[version.plan_id].versions.append(version)
    shown = {v.id: p for p in plans.values() for v in (p.adopted, p.draft) if v is not None}
    for version_id, entries in (await entries_of(db, shown)).items():
        shown[version_id].entries[version_id] = entries
    return sorted(plans.values(), key=lambda p: (p.name.casefold(), p.row.id))


async def shared_frequencies(db, entries: Iterable[TeamRadioPlanEntry]) -> Dict[int, Frequency]:
    ids = {e.frequency_id for e in entries if e.frequency_id is not None}
    if not ids:
        return {}
    return {f.id: f for f in await db.scalars(select(Frequency).where(Frequency.id.in_(ids)))}


def entry_response(entry: TeamRadioPlanEntry, shared: Dict[int, Frequency]) -> S.RadioPlanEntryResponse:
    live = shared.get(entry.frequency_id)
    live_channel = channel_of(live) if live is not None else None
    return S.RadioPlanEntryResponse(
        id=entry.id, frequency_id=live.id if live is not None else None, channel=entry.channel,
        shared_now=live_channel if live_channel != entry.channel else None,
        not_shared=entry.kind == "radio" and live is None,
        **{name: getattr(entry, name) for name in ENTRY_FIELDS},
    )


def version_response(version, entries, shared, *, team_timezone: str, people: bool) -> S.RadioPlanVersionResponse:
    """people: the viewer may see the team's directory, so who adopted it too."""
    return S.RadioPlanVersionResponse(
        id=version.id, number=version.number, state=version.state, windows=version.windows,
        timezone=version.timezone or team_timezone, approved_by=version.approved_by, adopted_at=version.adopted_at,
        adopted_by=version.adopted_by_label if people else None, updated_at=version.updated_at, version=version.version,
        entries=[entry_response(e, shared) for e in entries],
        **{name: getattr(version, name) for name in TEXT_FIELDS},
    )


# ========== CHANNELS FOR A NET'S LIST ==========

async def net_channels(db, team_id: int):
    """The adopted plans' radio channels: [(shared Frequency, [(plan name,
    role)], changed)]. A frequency appears once, at its best role; within a
    role, by plan name and the plan's own order. Methods that aren't radio,
    and lines whose shared entry is gone, have nothing to select."""
    lines = []
    for plan in await load_plans(db, team_id):
        if plan.row.archived_at is None and plan.adopted is not None:
            lines += [(plan, entry) for entry in plan.entries.get(plan.adopted.id, [])]
    shared = await shared_frequencies(db, [entry for _, entry in lines])
    # Stable, so plan and line order hold inside each role.
    lines.sort(key=lambda line: role_rank(line[1].role))
    found: Dict[int, tuple] = {}
    for plan, entry in lines:
        frequency = shared.get(entry.frequency_id)
        if frequency is None:
            continue
        _, uses, _ = found.setdefault(frequency.id, (frequency, [], False))
        if (plan.name, entry.role) not in uses:
            uses.append((plan.name, entry.role))
        if channel_of(frequency) != entry.channel:
            found[frequency.id] = (frequency, uses, True)
    return list(found.values())


# ========== WRITES (the caller holds the team's write lock) ==========

async def new_plan(db, team_id: int, user) -> Plan:
    """A plan with no versions yet: write_draft gives it its first."""
    row = TeamRadioPlan(team_id=team_id, created_at=now(), created_by_id=user.id, version=1)
    db.add(row)
    await db.flush()
    return Plan(row)


def history_details(plan_id: int, version) -> dict:
    """Team history details: which plan and version, never what it says."""
    return {"plan_id": plan_id, "name": version.name, "number": version.number}


async def _entry_rows(db, plan: Plan, items: List[S.RadioPlanEntryInput]) -> List[TeamRadioPlanEntry]:
    """New rows for a draft, in PACE order and the order given inside a role."""
    wanted = {item.frequency_id for item in items if item.frequency_id is not None}
    frequencies = {f.id: f for f in await db.scalars(select(Frequency).where(Frequency.id.in_(wanted)))} if wanted else {}
    # Lines whose shared entry was deleted keep the settings this plan already saved.
    saved = {e.id: e.channel for entries in plan.entries.values() for e in entries if e.kind == "radio"}
    rows = []
    for position, item in enumerate(sorted(items, key=lambda i: role_rank(i.role))):
        channel = None
        if item.frequency_id is not None:
            if item.frequency_id not in frequencies:
                raise HTTPException(400, "One of these frequencies is no longer in the shared list. Choose another.")
            channel = channel_of(frequencies[item.frequency_id])
        elif item.kind == "radio":
            channel = saved.get(item.id)
            if channel is None:
                raise HTTPException(400, "Choose a frequency for each radio line.")
        rows.append(TeamRadioPlanEntry(position=position, frequency_id=item.frequency_id, channel=channel,
                                       **{name: getattr(item, name) for name in ENTRY_FIELDS}))
    return rows


async def write_draft(db, plan: Plan, content: S.RadioPlanContent, user) -> TeamRadioPlanVersion:
    """Save the whole draft, starting one when the plan has none."""
    rows = await _entry_rows(db, plan, content.entries)
    draft = plan.draft
    if draft is None:
        draft = TeamRadioPlanVersion(plan_id=plan.row.id, state="draft", version=0,
                                     number=max((v.number for v in plan.versions), default=0) + 1)
        db.add(draft)
    for name in TEXT_FIELDS:
        setattr(draft, name, getattr(content, name))
    draft.windows = [w.model_dump() for w in content.windows]
    draft.updated_at, draft.updated_by_id = now(), user.id
    draft.version += 1
    await db.flush()
    await _delete_entries(db, [draft.id])
    for row in rows:
        row.version_id = draft.id
    db.add_all(rows)
    await db.flush()
    return draft


async def adopt(db, plan: Plan, user, *, approved_by: Optional[str], team_timezone: str) -> TeamRadioPlanVersion:
    """Put the draft in force as it was saved, and set the earlier version aside."""
    draft, before = plan.draft, plan.adopted
    if before is not None:
        before.state = "replaced"
        await db.flush()  # at most one adopted version, at every moment
    draft.state = "adopted"
    draft.timezone, draft.approved_by = team_timezone, approved_by
    draft.adopted_at, draft.adopted_by_id, draft.adopted_by_label = now(), user.id, account_label(user)
    draft.version += 1
    await db.flush()
    return draft


async def _delete_entries(db, version_ids):
    # Explicit: SQLite does not enforce the ON DELETE CASCADE here.
    await db.execute(delete(TeamRadioPlanEntry).where(TeamRadioPlanEntry.version_id.in_(version_ids))
                     .execution_options(synchronize_session=False))


async def discard_draft(db, plan: Plan) -> bool:
    """Delete the draft, and the plan with it when it never had another
    version. Returns whether the plan is gone."""
    await _delete_entries(db, [plan.draft.id])
    await db.delete(plan.draft)
    await db.flush()
    if len(plan.versions) > 1:
        return False
    await db.execute(update(TeamOpenAction).where(TeamOpenAction.radio_plan_id == plan.row.id)
                     .values(radio_plan_id=None))
    await db.delete(plan.row)
    return True


async def archived_count(db, team_id: int) -> int:
    return await db.scalar(select(func.count(TeamRadioPlan.id)).where(
        TeamRadioPlan.team_id == team_id, TeamRadioPlan.archived_at.is_not(None)))
