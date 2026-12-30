"""The team home page's Needs attention panel (TEAM-MANAGEMENT-NOTES.md 5.1).

One read, computed from the records themselves each time, never a stored
list: clearing an item where it is fixed (deciding an application,
confirming a record, changing a library item's review date) clears it here.
Each row is shown only to whoever may act on it, decided by the
attention_* rules in app/teams/access.py. Rows for later phases (coverage)
are added with those phases.
"""
from datetime import timedelta

from fastapi import APIRouter
from sqlalchemy import func, select

from app import schemas as S
from app.models import (
    TeamApplication, TeamAsset, TeamAssetDonation, TeamChangeRequest, TeamLibraryItem, TeamMemberInvite,
    TeamMembership,
)
from app.routers.teams_core import Db, SignedIn, _team_for
from app.teams import access as A
from app.teams.admin_requests import candidates
from app.teams.administrators import live_administrators
from app.teams import background_check as BG
from app.teams import custody as C
from app.teams import guides as G
from app.teams import library_versions as V
from app.teams import maintenance as M
from app.teams import open_actions
from app.teams import sweeps as W
from app.teams import ownership as O
from app.teams import training as T
from app.teams.constants import TEAMMATE_STAGES
from app.teams.members import load_team_targets
from app.teams.review import DUE, OVERDUE, period_days, review_settings, review_status, soon_days, today_utc, utc_day
from app.teams.update_requests import ask_status

router = APIRouter()

# Rows on the same day keep this order.
KIND_ORDER = ("second_admin", "own_asked", "own_review", "own_background_check", "equipment_acknowledge", "own_equipment_overdue", "reviews",
              "applications", "change_requests", "claims", "training", "background_checks", "equipment_overdue",
              "equipment_to_recover", "form_8282", "grant_inventory", "library_review",
              "own_maintenance", "maintenance_overdue", "maintenance_failed_blocking", "antenna_sweep_needed", "antenna_sweep_review",
              "kit_guide_review", "kit_guide_problems", "library_confirm", "own_action_overdue", "actions_overdue")


@router.get("/{team_id}/attention", response_model=S.TeamAttentionResponse, response_model_exclude_none=True)
async def attention(team_id: int, db: Db, user: SignedIn):
    """What the signed-in viewer may act on, soonest first. An empty list
    means the app shows no panel. A hidden team the viewer can't see is a
    404, as everywhere else; a support administrator may act on nothing, so
    gets an empty list and no support read is logged."""
    team, access = await _team_for(db, team_id, user)
    settings = await review_settings(db, team.id)
    period, soon, today = period_days(settings), soon_days(settings), today_utc()
    items = []

    # ---------- One administrator, and somebody who could be the second ----------
    if A.may_manage_grants(access) and len(await live_administrators(db, team.id)) == 1 and await candidates(db, team.id):
        items.append(S.TeamAttentionItem(kind="second_admin"))

    # ---------- Applications waiting for a decision ----------
    if A.attention_applications(access):
        count, oldest = (await db.execute(select(func.count(TeamApplication.id), func.min(TeamApplication.submitted_at))
                                          .where(TeamApplication.team_id == team.id,
                                                 TeamApplication.status == "pending"))).one()
        if count:
            items.append(S.TeamAttentionItem(kind="applications", count=count, on=utc_day(oldest)))

    # ---------- Records: change requests, held account links, reviews ----------
    # Only roster staff and members can act on any record, so nobody else
    # loads the roster.
    targets = await load_team_targets(db, team.id) if access.is_roster_staff or access.membership_id else {}

    def target(membership_id):
        found = targets.get(membership_id)
        return found[3] if found else None

    if access.is_roster_staff:
        changes = (await db.execute(
            select(TeamChangeRequest.membership_id, TeamChangeRequest.requested_at)
            .join(TeamMembership, TeamMembership.id == TeamChangeRequest.membership_id)
            .where(TeamMembership.team_id == team.id, TeamChangeRequest.status == "pending"))).all()
        dates = [utc_day(at) for mid, at in changes if target(mid) and A.attention_change_request(access, target(mid))]
        if dates:
            items.append(S.TeamAttentionItem(kind="change_requests", count=len(dates), on=min(dates)))

        claims = (await db.execute(
            select(TeamMemberInvite.membership_id, TeamMemberInvite.used_at)
            .join(TeamMembership, TeamMembership.id == TeamMemberInvite.membership_id)
            .where(TeamMembership.team_id == team.id, TeamMemberInvite.claim_status == "held"))).all()
        dates = [utc_day(at) for mid, at in claims if target(mid) and A.attention_claim(access, target(mid))]
        if dates:
            items.append(S.TeamAttentionItem(kind="claims", count=len(dates), on=min(dates)))

    # ---------- A lead asked this member to check their record ----------
    asked = next((row[0] for row in targets.values()
                  if A.attention_own_review(access, row[3]) and ask_status(row[0])), None)
    if asked is not None:
        items.append(S.TeamAttentionItem(kind="own_asked", on=utc_day(asked.update_asked_at), membership_id=asked.id))

    if period is not None:
        overdue = due_soon = 0
        earliest = None
        for membership, _, _, member_target, *_ in targets.values():
            status, due_on = review_status(membership, period, soon, today)
            if status is None:
                continue
            if asked is None and A.attention_own_review(access, member_target):
                items.append(S.TeamAttentionItem(kind="own_review", status=status, on=due_on,
                                                 membership_id=membership.id))
            if A.attention_record_review(access, member_target):
                overdue += status == OVERDUE
                due_soon += status == DUE
                earliest = due_on if earliest is None else min(earliest, due_on)
        if overdue or due_soon:
            items.append(S.TeamAttentionItem(kind="reviews", overdue=overdue, due_soon=due_soon,
                                             count=overdue + due_soon, on=earliest))

    # ---------- Training: members missing required courses or due for renewal ----------
    # Teammates only (trainee, active, reserve), each counted by staff over
    # their record. Only once the team has chosen its training.
    if access.is_roster_staff and (await T.training_settings(db, team.id))[T.START_KEY] is not None:
        mine = [mid for mid, (membership, _, _, member_target, *_r) in targets.items()
                if membership.stage in TEAMMATE_STAGES and A.attention_training(access, member_target)]
        if mine:
            reqs = await T.requirements(db, team.id)
            infos = T.course_infos(await T.own_courses(db, team.id))
            records = await T.records_for(db, mine)
            missing = due = needing = 0
            earliest = None
            for mid in mine:
                held = records.get(mid, [])
                summary = T.member_summary(reqs, held, infos, today, soon)
                missing += bool(summary["missing"])
                due += bool(summary["due_soon"])
                needing += bool(summary["missing"] or summary["due_soon"])
                for ref in summary["due_soon"]:
                    ends = T.expires_on(T.newest([r for r in held if T.course_ref(r) == ref]), infos[ref].renewal_months)
                    earliest = ends if earliest is None else min(earliest, ends)
            if needing:
                items.append(S.TeamAttentionItem(kind="training", count=needing, missing=missing,
                                                 due_soon=due, on=earliest))

    # ---------- Background check: only once the team asks for one (teams/background_check.py) ----------
    # The member's own action item, and for staff the count of records in their scope that still
    # need one, by why. Nothing here blocks anything.
    background = await BG.load_settings(db, team.id)
    if background.required:
        own = targets.get(access.membership_id) if access.membership_id is not None else None
        if own is not None and A.attention_own_background(access, own[3]):
            membership, _, profile = own[:3]
            reason = BG.need(profile.background_check if profile else None, profile.background_check_on if profile else None,
                             membership.stage, background, today)
            if reason is not None:
                agency = await BG.active_agency(db, team.id, background.agency_id)
                form = await BG.readable_form(db, team.id, background.form_id, access)
                due = BG.renewal_due_on(profile.background_check, profile.background_check_on, background.renew_months)
                items.append(S.TeamAttentionItem(
                    kind="own_background_check", step=reason, membership_id=membership.id, on=due if reason == "renewal" else None,
                    agency=agency.name if agency is not None else None,
                    item_id=form.id if form is not None else None, item_kind=form.kind if form is not None else None,
                    title=form.title if form is not None else None))
        if access.is_roster_staff:
            steps = {}
            for membership, _, profile, member_target, *_r in targets.values():
                if not A.attention_background(access, member_target):
                    continue
                reason = BG.need(profile.background_check if profile else None, profile.background_check_on if profile else None,
                                 membership.stage, background, today)
                if reason is not None:
                    steps[reason] = steps.get(reason, 0) + 1
            if steps:
                items.append(S.TeamAttentionItem(kind="background_checks", count=sum(steps.values()), steps=steps))

    # ---------- Library items due for review ----------
    library = (await db.scalars(select(TeamLibraryItem).where(
        TeamLibraryItem.team_id == team.id, TeamLibraryItem.review_on.is_not(None),
        TeamLibraryItem.review_on <= today + timedelta(days=soon)))).all()
    for item in library:
        if A.attention_library_review(access, item):
            items.append(S.TeamAttentionItem(
                kind="library_review", status=OVERDUE if item.review_on < today else DUE, on=item.review_on,
                item_id=item.id, item_kind=item.kind, title=item.title))

    # ---------- Library items the viewer is asked to confirm they have read ----------
    asking = [item for item in await db.scalars(select(TeamLibraryItem).where(
        TeamLibraryItem.team_id == team.id, TeamLibraryItem.confirm_requested.is_(True)))
        if A.may_confirm_library_item(access, item)]
    if asking:
        confirmed = await V.confirmations_of(db, asking, access.membership_id)
        items.extend(S.TeamAttentionItem(kind="library_confirm", item_id=item.id, item_kind=item.kind, title=item.title)
                     for item in asking if item.id not in confirmed)

    # ---------- Open actions past their due date (teams/open_actions.py) ----------
    if access.is_teammate:
        late = await open_actions.overdue(db, access)
        items.extend(S.TeamAttentionItem(kind="own_action_overdue", item_id=row.id, title=row.what, status=OVERDUE,
                                         on=row.due_on) for row in late if A.attention_own_open_action(access, row))
        if late and A.attention_open_actions(access):
            items.append(S.TeamAttentionItem(kind="actions_overdue", count=len(late), on=late[0].due_on))

    # ---------- Equipment custody (teams/custody.py) ----------
    # Shown, never acted on: a due date passing, a pending acknowledgment or a
    # holder leaving the team changes nobody's custody. Only the top of each
    # kit is held (its contents go with it), so each handoff counts once.
    mine = access.membership_id if A.attention_own_equipment(access, access.membership_id) else None
    custodian = A.attention_equipment_custody(access)
    if mine is not None or custodian:
        held = (await db.scalars(select(TeamAsset).where(
            TeamAsset.team_id == team.id, TeamAsset.archived_at.is_(None),
            TeamAsset.held_by_membership_id.is_not(None)))).all()
        events = await C.current_events(db, team.id, [a.id for a in held]) if held else {}
        late, leavers = [], 0
        stages = dict((await db.execute(select(TeamMembership.id, TeamMembership.stage).where(
            TeamMembership.team_id == team.id,
            TeamMembership.id.in_({a.held_by_membership_id for a in held})))).all()) if held else {}
        for asset in sorted(held, key=lambda a: a.id):
            event = events.get(asset.id)
            overdue = C.overdue_on(event, today)
            if asset.held_by_membership_id == mine:
                if C.needs_acknowledgment(event):
                    items.append(S.TeamAttentionItem(kind="equipment_acknowledge", item_id=asset.id, title=asset.name,
                                                     on=utc_day(event.happened_at)))
                if overdue:
                    items.append(S.TeamAttentionItem(kind="own_equipment_overdue", item_id=asset.id, title=asset.name,
                                                     status=OVERDUE, on=overdue,
                                                     item_kind="due" if overdue == event.due_on else "review"))
            if custodian:
                if overdue:
                    late.append(overdue)
                if stages.get(asset.held_by_membership_id) not in TEAMMATE_STAGES:
                    leavers += 1
        if late:
            items.append(S.TeamAttentionItem(kind="equipment_overdue", count=len(late), on=min(late)))
        if leavers:
            items.append(S.TeamAttentionItem(kind="equipment_to_recover", count=leavers))

    # ---------- Form 8282 and grant inventories (teams/ownership.py) ----------
    # Reminders for the people who keep the register; the app files nothing and changes nothing
    # when a date passes. Each Form 8282 row clears when staff mark it filed, or when a correction
    # means no form is due.
    if A.attention_ownership(access):
        histories = await O.team_histories(db, team.id)
        sold = [h for h in histories.values() if O.disposal_of(h) is not None]
        if sold:
            names = dict((await db.execute(select(TeamAsset.id, TeamAsset.name).where(
                TeamAsset.team_id == team.id, TeamAsset.id.in_(list(histories))))).all())
            donations = (await db.scalars(select(TeamAssetDonation).where(
                TeamAssetDonation.team_id == team.id, TeamAssetDonation.form_8282_filed_on.is_(None)))).all()
            for donation in sorted(donations, key=lambda d: d.id):
                due = O.form_8282_open(donation, O.disposal_of(histories.get(donation.asset_id, [])))
                if due is not None:
                    items.append(S.TeamAttentionItem(kind="form_8282", item_id=donation.asset_id,
                                                     title=names.get(donation.asset_id), on=due,
                                                     status=OVERDUE if due < today else DUE))
        grants = (await db.scalars(select(TeamAsset).where(
            TeamAsset.team_id == team.id, TeamAsset.archived_at.is_(None),
            TeamAsset.acquired_how == O.GRANT_FUNDED))).all()
        late = [a for a in grants if O.inventory_overdue(a, today)]
        if late:
            dated = [O.add_years(a.last_inventory_on, O.INVENTORY_YEARS) for a in late if a.last_inventory_on]
            items.append(S.TeamAttentionItem(kind="grant_inventory", count=len(late), on=min(dated) if dated else None))

    if mine is not None or custodian:
        overdue = failed = 0
        for state in (await M.states(db, team_id)).values():
            if A.maintenance_assignee(access, state.version) and state.status in ("due_soon", "overdue"):
                items.append(S.TeamAttentionItem(kind="own_maintenance", on=state.deferral.target_on if state.deferral
                                                 else state.due, title=state.version.name, item_id=state.task.asset_id,
                                                 task_id=state.task.id, status="due" if state.status == "due_soon" else "overdue"))
            overdue += state.status == "overdue"
            failed += state.version.impact == "blocking" and state.failed
        if custodian and overdue:
            items.append(S.TeamAttentionItem(kind="maintenance_overdue", count=overdue))
        if custodian and failed:
            items.append(S.TeamAttentionItem(kind="maintenance_failed_blocking", count=failed))

    if A.may_edit_equipment(access):
        changed = unreviewed = 0
        for system in (await W.load_systems(db, team_id)).values():
            effective = W.effective_sweeps(system.sweeps)
            latest = effective[0] if effective else None
            reasons = W.sweep_needed(system.current.id, latest, system.missing)
            changed += any(reason != "Not swept" for reason in reasons)
            unreviewed += sum(row.reviewed_at is None for row in effective)
        if changed:
            items.append(S.TeamAttentionItem(kind="antenna_sweep_needed", count=changed))
        if unreviewed:
            items.append(S.TeamAttentionItem(kind="antenna_sweep_review", count=unreviewed))

    # A library owner may have reports even without equipment management rights.
    if A.may_receive_guide_attention(access):
        items.extend(S.TeamAttentionItem(**row) for row in await G.attention(db, team_id, access))

    # Soonest first; overdue rows are the oldest dates, so they lead and none is dropped.
    items.sort(key=lambda row: (row.on is None, row.on or today, KIND_ORDER.index(row.kind), row.item_id or 0))
    return S.TeamAttentionResponse(items=items)
