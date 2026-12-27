import json
import logging
from datetime import datetime, timedelta, timezone
from io import BytesIO
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, Response, UploadFile, status
from PIL import Image
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.permissions import is_admin as acts_as_admin
from app.database import get_db
from app.dependencies import get_current_user, get_current_user_optional
from app.audit import record_net_event
from app.services import section_check_ins
from app.services.distribution_list import record_distribution_list_change
from app.models import (
    CheckIn,
    CheckInRevision,
    DrillPlan,
    Frequency,
    Net,
    NetRole,
    NetStatus,
    NetTemplate,
    TemplateStaff,
    User,
    UserRole,
    net_frequencies,
)
from app.net_start import send_net_start_notifications
from app.permissions import (
    check_net_permission,
    is_active_template_staff,
    is_admin,
    load_net_access,
    may_close_net,
    may_edit_net,
    may_start_net,
    net_access,
    net_actions,
    is_eligible_for_logger_self_grant,
    is_eligible_for_ncs_auto_grant,
)
from app.schemas import (
    CloseNetRequest,
    ResendLogRequest,
    ResendLogResponse,
    ReopenNetRequest,
    SendLogRequest,
    NetCreate,
    NetResponse,
    NetTemplateLinkRequest,
    NetUpdate,
    public_display_name,
)
from app.services.demo_nets import DELETE_DEMO_ONLY
from app.services.log_corrections import lock_sent_log, record_check_in_changes
from app.services.long_stays import (
    ENDED, RowChanges, as_utc, ask_about_long_stays, load_rows, move_check_outs_to_end, settle_at_close,
)
from app.services.net_claim import NET_CHANGED, claim_or_409, reload_net
from app.services.net_closure import close_net_and_notify, compute_auto_close_at, release_held_log, schedule_net_log
from app.services.net_log_due import email_released_log, release_due_log
from app.services.net_purge import purge_net
from app.teams.activity import change_activity_team, visible_activity_team
from app.services.team_nets import check_team_only, may_take_part, net_outsiders, on_net_list
from app.utils import NET_LOGO_DIR, display_callsign, save_resized_logo
from app.services.net_logos import logo_url_for, release_logo
from app.services.report_sections import dump_sections
from app.services.channel_plan import apply_channel_plan
from app.services.ncs_attribution import load_ncs_attribution, net_ncs_attribution

# Same limits as the profile avatar upload (routers/users.py) -- square,
# cropped client-side, re-validated and re-resized here as a safety net.
NET_LOGO_MAX_BYTES = 2 * 1024 * 1024  # 2 MB
NET_LOGO_MAX_DIM = 256
NET_LOGO_ALLOWED_MIME = {"image/png", "image/jpeg", "image/webp"}

logger = logging.getLogger(__name__)

router = APIRouter()

# Undo was clicked as the log went out.
LOG_HAS_GONE = "The log has just gone out, so this can't be undone. You can still reopen the net."


@router.get("/{net_id}/revisions")
async def list_log_revisions(
    net_id: int,
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: AsyncSession = Depends(get_db),
):
    """List sent-log revisions and changed field names, without snapshots."""
    from app.services.log_corrections import DOCUMENT_CHECK_IN_FIELDS

    net = await db.get(Net, net_id)
    if net is None:
        raise HTTPException(status_code=404, detail="Net not found")
    if net.log_sent_at is None:
        return []
    rows = (await db.execute(
        select(CheckInRevision, User.callsign)
        .outerjoin(User, User.id == CheckInRevision.changed_by_user_id)
        .where(CheckInRevision.net_id == net_id, CheckInRevision.revision > 0)
        .order_by(CheckInRevision.revision, CheckInRevision.id)
    )).all()
    revisions = [{"number": 0, "time": net.log_sent_at, "who": None,
                  "action": "sent", "summary": "Original log"}]
    grouped = {}
    for change, callsign in rows:
        entry = grouped.setdefault(change.revision, {
            "number": change.revision, "time": change.changed_at, "who": callsign,
            "action": change.action, "fields": set(),
        })
        before = json.loads(change.before)
        after = json.loads(change.after) if change.after else None
        if after is not None:
            entry['fields'].update(k for k in DOCUMENT_CHECK_IN_FIELDS if before.get(k) != after.get(k))
        if change.action == 'delete':
            entry['action'] = 'delete'
    for entry in grouped.values():
        fields = sorted(entry.pop('fields'))
        entry['summary'] = ', '.join(fields) if fields else 'Check-in deleted'
        revisions.append(entry)
    return revisions


@router.post("/", response_model=NetResponse, status_code=status.HTTP_201_CREATED)
async def create_net(
    net_data: NetCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Create a new net"""
    import json
    
    net = Net(
        name=net_data.name,
        description=net_data.description,
        owner_id=current_user.id,
        status=NetStatus.DRAFT,
        field_config=json.dumps(net_data.field_config) if net_data.field_config else None,
        ics309_enabled=net_data.ics309_enabled or False,
        ics309_hide_muted_stations=net_data.ics309_hide_muted_stations if net_data.ics309_hide_muted_stations is not None else True,
        propagation_logging_enabled=net_data.propagation_logging_enabled or False,
        self_can_hear_enabled=net_data.self_can_hear_enabled if net_data.self_can_hear_enabled is not None else True,
        coverage_excluded_frequency_ids=json.dumps(net_data.coverage_excluded_frequency_ids) if net_data.coverage_excluded_frequency_ids else None,
        report_sections=dump_sections(net_data.report_sections),
        ics205_enabled=bool(net_data.ics205_enabled),
        ics205_special_instructions=net_data.ics205_special_instructions,
        channel_plan_entries=[],
        traffic_enabled=net_data.traffic_enabled or False,
        traffic_form_types=json.dumps(net_data.traffic_form_types) if net_data.traffic_form_types else None,
        traffic_strip_form_type=net_data.traffic_strip_form_type,
        traffic_strip_template=net_data.traffic_strip_template,
        mobile_priority_sort=net_data.mobile_priority_sort if net_data.mobile_priority_sort is not None else True,
        chat_grace_period_minutes=net_data.chat_grace_period_minutes,
        self_checkin_enabled=net_data.self_checkin_enabled if net_data.self_checkin_enabled is not None else True,
        auto_lobby_minutes=net_data.auto_lobby_minutes,
        auto_close_after_minutes=net_data.auto_close_after_minutes,
        topic_of_week_enabled=net_data.topic_of_week_enabled or False,
        topic_of_week_prompt=net_data.topic_of_week_prompt,
        poll_enabled=net_data.poll_enabled or False,
        poll_question=net_data.poll_question,
        authenticated=net_data.authenticated or False,
        participants_only=net_data.participants_only or False,
        team_only=net_data.team_only or False,
        distribution_list=net_data.distribution_list,
        scheduled_start_time=net_data.scheduled_start_time,
    )
    db.add(net)
    await db.flush()
    if net_data.team_id is not None:
        # The creator owns the new net.
        await change_activity_team(db, net, net_data.team_id, current_user)
    check_team_only(net)
    record_distribution_list_change(db, current_user, net, None, net.distribution_list)
    
    # Add frequencies using the association table directly to avoid lazy loading
    frequencies = []
    if net_data.frequency_ids:
        # Verify frequencies exist
        result = await db.execute(
            select(Frequency).where(Frequency.id.in_(net_data.frequency_ids))
        )
        frequencies = result.scalars().all()
        
        # Insert into association table directly
        for freq in frequencies:
            await db.execute(
                net_frequencies.insert().values(net_id=net.id, frequency_id=freq.id)
            )
    # Channels the net doesn't use are dropped (services/channel_plan.py).
    apply_channel_plan(net, net_data.channel_plan, [f.id for f in frequencies])
    
    await db.commit()
    await db.refresh(net, ['frequencies'])
    
    # Auto-select single frequency as active
    if net.frequencies and len(net.frequencies) == 1:
        net.active_frequency_id = net.frequencies[0].id
        await db.commit()
    
    return NetResponse.from_orm(net, signed_in=True, team=await visible_activity_team(db, net, current_user))


def _actions_for(access):
    """NetResponse.actions. An admin outside admin mode gets a regular user's
    answers, since net_access asks permissions.is_admin."""
    return {} if access is None else net_actions(access)


@router.get("/", response_model=List[NetResponse])
async def list_nets(
    status: Optional[List[NetStatus]] = Query(None),
    include_archived: bool = False,
    template_id: Optional[int] = None,
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional)
):
    """List nets with optional status filter (repeatable, e.g. ?status=archived&status=cancelled),
    excludes archived/cancelled by default (no auth required for guest access).
    ?template_id= narrows it to one schedule's nets (the schedule home page).

    A team only net is left off for anyone outside its team
    (services/team_nets.py), except with ?template_id=: the schedule's own
    page lists every net from it."""
    query = select(Net).options(
        selectinload(Net.frequencies),
        selectinload(Net.owner),
        selectinload(Net.template)
    )

    if status:
        query = query.where(Net.status.in_(status))
    elif not include_archived:
        # Exclude archived and cancelled nets by default - both are terminal
        # "not on the active dashboard" states, findable instead via Archived Nets.
        query = query.where(Net.status.notin_([NetStatus.ARCHIVED, NetStatus.CANCELLED]))
    if template_id is not None:
        query = query.where(Net.template_id == template_id)
    else:
        team_only_rule = on_net_list(current_user)
        if team_only_rule is not None:
            query = query.where(team_only_rule)

    query = query.offset(skip).limit(limit).order_by(Net.created_at.desc())
    
    result = await db.execute(query)
    nets = result.scalars().all()
    
    # Get check-in counts for all nets in one query
    net_ids = [net.id for net in nets]
    if net_ids:
        count_result = await db.execute(
            select(CheckIn.net_id, func.count(CheckIn.id))
            .where(CheckIn.net_id.in_(net_ids))
            .group_by(CheckIn.net_id)
        )
        check_in_counts = dict(count_result.all())
    else:
        check_in_counts = {}
    
    # Get NCS roles for current user if authenticated
    user_ncs_net_ids = set()
    if current_user and net_ids:
        ncs_result = await db.execute(
            select(NetRole.net_id)
            .where(NetRole.net_id.in_(net_ids))
            .where(NetRole.user_id == current_user.id)
            .where(NetRole.role == "NCS")
            # A stepped-down NCS (toggle_self_net_role) is no longer NCS here.
            .where(NetRole.is_active == True)  # noqa: E712
        )
        user_ncs_net_ids = set(row[0] for row in ncs_result.fetchall())

    # Per-action permissions for every card, in a fixed number of queries.
    access_by_net = await load_net_access(db, current_user, nets) if current_user else {}
    # Team only nets the viewer can see here but not join (a schedule's page).
    outsider_net_ids = await net_outsiders(db, nets, current_user, access_by_net)

    # For archived net requests, compute personal attendance flags
    user_attended_net_ids: set = set()
    compute_user_flags = current_user is not None and bool(status) and NetStatus.ARCHIVED in status and bool(net_ids)
    if compute_user_flags:
        user_callsigns = [current_user.callsign] if current_user.callsign else []
        if current_user.gmrs_callsign:
            user_callsigns.append(current_user.gmrs_callsign)
        try:
            additional = json.loads(current_user.callsigns) if current_user.callsigns else []
            user_callsigns.extend(additional)
        except Exception:
            pass
        if user_callsigns:
            attended_result = await db.execute(
                select(CheckIn.net_id).distinct()
                .where(CheckIn.net_id.in_(net_ids))
                .where(CheckIn.callsign.in_(user_callsigns))
            )
            user_attended_net_ids = set(row[0] for row in attended_result.fetchall())

    # ========== CURRENT NCS PER NET ==========
    # For each net, every *active* NCS, oldest assignment first. The Net
    # Manager is the net's owner; the NCS is whoever is actually running the
    # net on the air, tracked via NetRole(role='NCS'). They are often
    # different people (e.g. a club's net manager schedules nets for other
    # operators to run). We surface both on the cards so users can tell them
    # apart. Same all-of-them / is_active rules as get_net above -- see the
    # comment there for why a single most-recent row was wrong.
    ncs_by_net = await load_ncs_attribution(db, net_ids)

    responses = []
    for net in nets:
        # Check if user can manage this net
        can_manage = False
        is_owner_or_ncs = False
        if current_user:
            is_owner = net.owner_id == current_user.id
            is_admin = acts_as_admin(current_user)
            is_ncs = net.id in user_ncs_net_ids
            is_owner_or_ncs = is_owner or is_ncs  # non-admin access; used by frontend simulation mode
            can_manage = is_owner_or_ncs or is_admin
        actions = _actions_for(access_by_net.get(net.id))

        ncs_callsign, ncs_name = ncs_by_net.get(net.id, (None, None))
        user_attended = (net.id in user_attended_net_ids) if compute_user_flags else None
        user_ran = (net.owner_id == current_user.id) if compute_user_flags else None
        responses.append(NetResponse.from_orm(
            net,
            signed_in=current_user is not None,
            owner_callsign=net.owner.callsign if net.owner else None,
            owner_name=public_display_name(net.owner.name if net.owner else None, current_user is not None),
            check_in_count=check_in_counts.get(net.id, 0),
            can_manage=can_manage,
            actions=actions,
            is_owner_or_ncs=is_owner_or_ncs,
            ncs_callsign=ncs_callsign,
            ncs_name=public_display_name(ncs_name, current_user is not None),
            user_attended=user_attended,
            user_ran=user_ran,
            template_schedule_type=net.template.schedule_type if net.template else None,
            may_take_part=net.id not in outsider_net_ids,
        ))

    return responses


@router.get("/{net_id}", response_model=NetResponse)
async def get_net(
    net_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional)
):
    """Get net by ID"""
    result = await db.execute(
        select(Net).options(
            selectinload(Net.frequencies),
            selectinload(Net.owner),
            selectinload(Net.template)
        ).where(Net.id == net_id)
    )
    net = result.scalar_one_or_none()

    if not net:
        raise HTTPException(status_code=404, detail="Net not found")

    # Compute can_manage for this user
    can_manage = False
    actions = _actions_for(None)
    is_owner_or_ncs = False
    if current_user:
        is_owner = net.owner_id == current_user.id
        is_admin = acts_as_admin(current_user)
        # Check if user is NCS for this net. limit(1) because net_roles has no
        # uniqueness constraint on (net_id, user_id, role) -- same bounded
        # existence check every other NetRole lookup uses.
        ncs_result = await db.execute(
            select(NetRole.id)
            .where(
                NetRole.net_id == net_id,
                NetRole.user_id == current_user.id,
                NetRole.role == "NCS",
                # A stepped-down NCS (toggle_self_net_role) is no longer NCS.
                NetRole.is_active == True,  # noqa: E712
            )
            .limit(1)
        )
        is_ncs = ncs_result.scalar_one_or_none() is not None
        # Active net staff can manage nets created from their template. Uses
        # the shared helper, so an active NCS rotation member counts here just
        # as they do for start_net and the self-grant checks; this was a third
        # hand-written TemplateStaff query until 2026-09-19.
        is_template_staff = False
        if not (is_owner or is_admin or is_ncs) and net.template_id:
            is_template_staff = await is_active_template_staff(
                db, net.template_id, current_user.id
            )
        is_owner_or_ncs = is_owner or is_ncs or is_template_staff  # non-admin access; used by frontend simulation mode
        can_manage = is_owner_or_ncs or is_admin
        # Per-action permissions, each the rule its server action enforces.
        # Narrower than can_manage on purpose: see permissions.NetAccess.
        actions = _actions_for(await net_access(db, net, current_user))

    # Would checking in right now auto-grant this user NCS? Drives the
    # NCS/Standard choice on the check-in prompt/dialog. Independent of
    # can_manage above -- an eligible co-manager/rotation member with no
    # NetRole here yet isn't a manager until they actually check in.
    current_user_ncs_eligible = False
    current_user_logger_eligible = False
    if current_user:
        current_user_ncs_eligible = await is_eligible_for_ncs_auto_grant(db, net, current_user.id)
        current_user_logger_eligible = await is_eligible_for_logger_self_grant(db, net, current_user.id)

    # ========== CURRENT NCS ==========
    # Every *active* NCS on this net, oldest assignment first, so the UI can
    # display the Net Manager (owner) and the NCS separately.
    #
    # All of them, not just one: a net legitimately can have several NCS at
    # once (net 15, "GYX SKYWARN / Emergency Communications Exercise", had 8
    # desks running simultaneously), and picking a single row misreported
    # those nets. It also actively misreported single-NCS rotation nets --
    # the rotation's scheduled pick is pre-assigned ~24h ahead by
    # _assign_duty_ncs, so ordering by assigned_at DESC meant *any* later
    # grant outranked the person actually running the net (net 79,
    # 2026-08-30: reported Peter, an erroneous 13:53 grant, instead of Cory,
    # the scheduled NCS assigned at 13:00).
    #
    # is_active is filtered because stepping down via the Acting as
    # NCS/Standard toggle (nets_roles.py::toggle_self_net_role) flips that
    # flag rather than deleting the row -- an operator who stepped down is
    # not the NCS any more.
    ncs_callsign, ncs_name = await net_ncs_attribution(db, net_id)

    auto_close_at = await compute_auto_close_at(db, net)
    has_drill_plan = (await db.execute(
        select(DrillPlan.id).where(DrillPlan.net_id == net_id)
    )).scalar_one_or_none() is not None

    return NetResponse.from_orm(
        net,
        signed_in=current_user is not None,
        owner_callsign=net.owner.callsign if net.owner else None,
        owner_name=public_display_name(net.owner.name if net.owner else None, current_user is not None),
        can_manage=can_manage,
        actions=actions,
        is_owner_or_ncs=is_owner_or_ncs,
        current_user_ncs_eligible=current_user_ncs_eligible,
        current_user_logger_eligible=current_user_logger_eligible,
        section_net=await section_check_ins.section_of(db, net) is not None,
        ncs_callsign=ncs_callsign,
        ncs_name=public_display_name(ncs_name, current_user is not None),
        template_schedule_type=net.template.schedule_type if net.template else None,
        auto_close_at=auto_close_at,
        has_drill_plan=has_drill_plan,
        may_take_part=await may_take_part(db, net, current_user),
        team=await visible_activity_team(db, net, current_user),
    )


@router.get("/{net_id}/stats")
async def get_net_stats(
    net_id: int,
    db: AsyncSession = Depends(get_db)
):
    """Get net statistics: check-in counts and who is online.

    Public, so `online_user_ids` names only online accounts the net already
    shows in public (a check-in, a net role or a chat message; see
    services/net_presence.py). `online_count` counts every signed-in account
    connected, named or not, and `guest_count` the signed-out viewers."""
    from app.main import manager
    from app.models import CheckIn
    from app.services.net_presence import visible_online_user_ids
    
    # Verify net exists
    result = await db.execute(select(Net).where(Net.id == net_id))
    net = result.scalar_one_or_none()
    if not net:
        raise HTTPException(status_code=404, detail="Net not found")
    
    # Signed-in accounts connected to the net's WebSocket (guests excluded).
    # Never return this set as it is: anyone may call this endpoint.
    online = manager.get_online_users(net_id)
    online_user_ids = await visible_online_user_ids(db, net_id, online)
    
    # Get ALL check-ins (every row including re-checks)
    all_check_in_result = await db.execute(
        select(CheckIn).where(CheckIn.net_id == net_id)
    )
    all_check_ins = all_check_in_result.scalars().all()

    # Compute per-callsign stats
    # "latest" row per callsign = the row with the most recent checked_in_at
    latest_by_callsign: dict[str, CheckIn] = {}
    for ci in all_check_ins:
        callsign = ci.callsign
        if callsign not in latest_by_callsign or ci.checked_in_at > latest_by_callsign[callsign].checked_in_at:
            latest_by_callsign[callsign] = ci

    # unique_stations: callsigns whose latest row is NOT checked_out
    unique_stations = sum(
        1 for ci in latest_by_callsign.values()
        if not (ci.status and ci.status.value == 'checked_out')
    )
    # recheck_count: total rows with is_recheck=True
    recheck_count = sum(1 for ci in all_check_ins if ci.is_recheck)
    # checked_out_count: callsigns whose latest row IS checked_out
    checked_out_count = sum(
        1 for ci in latest_by_callsign.values()
        if ci.status and ci.status.value == 'checked_out'
    )
    # total_check_ins kept for backward compat (= total rows)
    total_check_ins = len(all_check_ins)
    
    # Count guest WebSocket viewers (unauthenticated connections)
    guest_count = manager.get_guest_count(net_id)
    
    return {
        "net_id": net_id,
        "online_user_ids": online_user_ids,
        "total_check_ins": total_check_ins,
        "unique_stations": unique_stations,
        "recheck_count": recheck_count,
        "checked_out_count": checked_out_count,
        "online_count": len(online),
        "guest_count": guest_count
    }


@router.put("/{net_id}", response_model=NetResponse)
async def update_net(
    net_id: int,
    net_update: NetUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Update net details"""
    result = await db.execute(
        select(Net).options(selectinload(Net.frequencies)).where(Net.id == net_id)
    )
    net = result.scalar_one_or_none()
    
    if not net:
        raise HTTPException(status_code=404, detail="Net not found")
    
    # Owner, admin, or an active NCS (permissions.may_edit_net)
    if not may_edit_net(await net_access(db, net, current_user)):
        raise HTTPException(status_code=403, detail="Not authorized to update this net")
    
    # Update fields
    import json
    update_data = net_update.dict(exclude_unset=True, exclude={'frequency_ids', 'channel_plan', 'team_id'})
    # Starting, closing and reopening each have an endpoint with its own rules
    if update_data.pop('status', None) not in (None, net.status):
        raise HTTPException(status_code=400, detail="Editing a net doesn't change its status. Start, close or reopen it instead.")
    new_end = update_data.get('closed_at')
    if new_end is not None and net.status in (NetStatus.ACTIVE, NetStatus.LOBBY):
        # From a page opened before the net was reopened
        raise HTTPException(status_code=409, detail="This net is running, so it has no end time yet. Refresh the page.")
    if 'closed_at' in update_data and net.status in ENDED:
        if new_end is None:
            raise HTTPException(status_code=400, detail="A net that has ended needs an end time.")
        await claim_or_409(db, net)
    # A net that ended earlier than recorded: no check-out stays later than it
    if new_end is not None and net.status in ENDED and net.closed_at and as_utc(new_end) < as_utc(net.closed_at):
        await lock_sent_log(db, net)
        moved = RowChanges()
        move_check_outs_to_end(await load_rows(db, net_id), new_end, moved)
        await record_check_in_changes(db, net, current_user, moved.as_list())
    if 'distribution_list' in update_data:
        record_distribution_list_change(db, current_user, net, net.distribution_list, update_data['distribution_list'])
    for field, value in update_data.items():
        if field == 'ics205_enabled' and value is None:
            continue  # NOT NULL; null means "leave it"
        if field == 'team_only' and value is None:
            continue

        # Both of these travel the API as real JSON (dict / list of form_type
        # codes) but live in TEXT columns -- see schemas._parse_traffic_form_types
        # for the read side. An explicit empty list means "no restriction",
        # which is the same as null, so it's stored as null.
        if field in ('field_config', 'traffic_form_types', 'coverage_excluded_frequency_ids') and value is not None:
            setattr(net, field, json.dumps(value) if value else None)
        elif field == 'report_sections':
            # Unlike the lists above, [] is not null here: [] turns every
            # optional section off, null goes back to today's email.
            net.report_sections = dump_sections(value)
        else:
            setattr(net, field, value)
    
    if "team_id" in net_update.model_fields_set:
        await change_activity_team(db, net, net_update.team_id, current_user)
    # The switch and the team are both settled by now, whichever was sent.
    check_team_only(net)

    # Update frequencies if provided
    if net_update.frequency_ids is not None:
        result = await db.execute(
            select(Frequency).where(Frequency.id.in_(net_update.frequency_ids))
        )
        frequencies = result.scalars().all()
        net.frequencies = frequencies
    # Replace the plan when one was sent, and drop lines for any frequency
    # the net no longer uses either way.
    if net_update.channel_plan is not None or net_update.frequency_ids is not None:
        apply_channel_plan(net, net_update.channel_plan, [f.id for f in net.frequencies])

    # Record a topic set live by NCS into history right away, rather than
    # only at close -- see app/services/topic_history.py.
    if 'topic_of_week_prompt' in update_data or 'topic_of_week_enabled' in update_data:
        from app.services.topic_history import upsert_topic_history_from_net
        await upsert_topic_history_from_net(db, net)

    await db.commit()
    await db.refresh(net, ['frequencies'])

    return NetResponse.from_orm(net, signed_in=True, team=await visible_activity_team(db, net, current_user))


# 409: somebody else closed, reopened or deleted it first (services/net_claim.py)

# A second Subscribers or Distribution list resend this soon after the last
# is refused, so a double click doesn't email a whole club twice.
RESEND_GROUP_WINDOW = timedelta(minutes=10)


@router.post("/{net_id}/resend-log", response_model=ResendLogResponse, status_code=202)
async def resend_log(
    net_id: int,
    body: ResendLogRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Email a closed net's log again, built from the log as it stands now:
    to the requester ("me"), to everyone who gets it at close
    ("subscribers"), or to the net's distribution list ("list"). Same people
    as Close net (may_close_net). A held log is sent with send-log instead.
    Request: {"to": "me" | "subscribers" | "list"}. Response 202 {"to": ...};
    400 when the log is held or the net has no distribution list, 429 for a
    second group resend within RESEND_GROUP_WINDOW."""
    net = (await db.execute(select(Net).where(Net.id == net_id))).scalar_one_or_none()
    if not net:
        raise HTTPException(status_code=404, detail="Net not found")
    if not may_close_net(await net_access(db, net, current_user)):
        raise HTTPException(status_code=403, detail="Not authorized to send this net's log")
    if net.status not in (NetStatus.CLOSED, NetStatus.ARCHIVED):
        raise HTTPException(status_code=400, detail="The log can be sent again once the net is closed")
    if net.log_held_since is not None:
        raise HTTPException(status_code=400, detail="This net's log hasn't been sent yet. Use Send log.")
    if net.log_due_at is not None and body.to != "me":
        # Or they'd get it twice within a few minutes
        raise HTTPException(status_code=400, detail="This net's log hasn't been sent yet. Use Send now.")
    if body.to == "list" and (not net.distribution_list or net.is_demo):
        # A demo net never mails the list (services/demo_nets.py).
        raise HTTPException(status_code=400, detail="This net has no distribution list")
    if body.to == "me" and not current_user.email:
        raise HTTPException(status_code=400, detail="Your account has no email address")

    if body.to in ("subscribers", "list"):
        # Two people asking at once: the second waits, then sees the first
        await claim_or_409(db, net)
        from app.models import AuditEvent
        recent = (await db.execute(
            select(AuditEvent.details).where(
                AuditEvent.action == "net.log_resent",
                AuditEvent.net_id == net_id,
                AuditEvent.created_at >= datetime.utcnow() - RESEND_GROUP_WINDOW,
            )
        )).scalars().all()
        if any(json.loads(d or "{}").get("to") == body.to for d in recent):
            raise HTTPException(status_code=429, detail="The log went to them a few minutes ago. Try again later.")

    record_net_event(db, "net.log_resent", current_user, net, details={"to": body.to})
    await db.commit()
    schedule_net_log(background_tasks, db, net_id, audience=body.to, user_id=current_user.id,
                     closing=net.close_recorded_at)
    return ResendLogResponse(to=body.to)


@router.post("/{net_id}/logo", response_model=NetResponse)
async def upload_net_logo(
    net_id: int,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Upload this net's logo image. Replaces any existing upload.
    Accepted: PNG, JPEG, WebP. Max 2 MB. Resized to 256x256 max."""
    result = await db.execute(select(Net).where(Net.id == net_id))
    net = result.scalar_one_or_none()
    if not net:
        raise HTTPException(status_code=404, detail="Net not found")
    if not may_edit_net(await net_access(db, net, current_user)):
        raise HTTPException(status_code=403, detail="Not authorized to update this net")

    if file.content_type not in NET_LOGO_ALLOWED_MIME:
        raise HTTPException(status_code=400, detail="Unsupported image type. Use PNG, JPEG, or WebP.")

    file_bytes = await file.read()
    if len(file_bytes) > NET_LOGO_MAX_BYTES:
        raise HTTPException(status_code=400, detail="Image too large (max 2 MB).")

    try:
        pil_image = Image.open(BytesIO(file_bytes))
        pil_image.load()
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid or corrupt image.") from exc

    dest = save_resized_logo(pil_image, NET_LOGO_DIR, NET_LOGO_MAX_DIM)

    previous = net.logo_url
    net.logo_url = logo_url_for(dest)
    await db.commit()
    if previous != net.logo_url:
        await release_logo(db, previous)
    await db.refresh(net, ['frequencies'])
    return NetResponse.from_orm(net, signed_in=True)


@router.delete("/{net_id}/logo", response_model=NetResponse)
async def delete_net_logo(
    net_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Remove this net's uploaded logo."""
    result = await db.execute(select(Net).where(Net.id == net_id))
    net = result.scalar_one_or_none()
    if not net:
        raise HTTPException(status_code=404, detail="Net not found")
    if not may_edit_net(await net_access(db, net, current_user)):
        raise HTTPException(status_code=403, detail="Not authorized to update this net")

    # The file may be shared with other nets and schedules (services/net_logos.py),
    # so it is only deleted once nothing else points at it.
    previous = net.logo_url
    net.logo_url = None
    await db.commit()
    await release_logo(db, previous)
    await db.refresh(net, ['frequencies'])
    return NetResponse.from_orm(net, signed_in=True)


# ========== LINK / UNLINK NET TO A SCHEDULE (TEMPLATE) ==========
# Used when an NCS started an ad-hoc net (or a net under the wrong schedule)
# and later wants it counted against a recurring schedule's stats.
@router.put("/{net_id}/template", response_model=NetResponse)
async def link_net_to_template(
    net_id: int,
    link_data: NetTemplateLinkRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Attach a net to a schedule/template, or detach it (template_id=null).

    Permission rules:
    - Caller must be admin OR the net's owner (i.e. allowed to manage the net).
    - When attaching to a template, caller must also be admin OR the template's
      owner. This prevents arbitrary users from poisoning someone else's
      schedule statistics with unrelated nets.
    """
    result = await db.execute(
        select(Net).options(selectinload(Net.frequencies)).where(Net.id == net_id)
    )
    net = result.scalar_one_or_none()
    if not net:
        raise HTTPException(status_code=404, detail="Net not found")

    is_admin = acts_as_admin(current_user)
    if not (is_admin or net.owner_id == current_user.id):
        raise HTTPException(status_code=403, detail="Only the net owner or an admin can change this net's schedule")

    new_template_id = link_data.template_id

    if new_template_id is not None:
        template_result = await db.execute(
            select(NetTemplate).where(NetTemplate.id == new_template_id)
        )
        template = template_result.scalar_one_or_none()
        if not template:
            raise HTTPException(status_code=404, detail="Template not found")
        if not (is_admin or template.owner_id == current_user.id):
            raise HTTPException(
                status_code=403,
                detail="Only the schedule owner or an admin can attach nets to this schedule",
            )

    net.template_id = new_template_id
    await db.commit()
    await db.refresh(net, ['frequencies'])

    return NetResponse.from_orm(net, signed_in=True)


@router.post("/{net_id}/open-lobby", response_model=NetResponse)
async def open_lobby(
    net_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Open a net's lobby: check-ins and chat, with a countdown to the official start.

    Use /go-live to move from LOBBY to ACTIVE.
    """
    return await _begin_net(net_id, current_user, db, to_lobby=True)


@router.post("/{net_id}/start", response_model=NetResponse)
async def start_net(
    net_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Start a net: straight to ACTIVE, even ahead of its scheduled time.

    Until 2026-09-27 this went to LOBBY instead whenever the scheduled start
    was still in the future (or the net's lobby setting was on with no start
    time), so the button labelled "Start net" usually opened a lobby. Net
    managers who wanted a lobby couldn't tell they'd get one, and one moved a
    net's start time half an hour early to be sure it would open. Opening the
    lobby is now its own endpoint and button (/open-lobby above).
    """
    return await _begin_net(net_id, current_user, db, to_lobby=False)


async def _begin_net(net_id: int, current_user: User, db: AsyncSession, *, to_lobby: bool) -> NetResponse:
    """The shared body of Open lobby and Start: DRAFT/SCHEDULED -> LOBBY or ACTIVE."""
    result = await db.execute(
        select(Net).options(selectinload(Net.frequencies)).where(Net.id == net_id)
    )
    net = result.scalar_one_or_none()
    
    if not net:
        raise HTTPException(status_code=404, detail="Net not found")
    
    # Check permissions - owner, admin, NCS, or the net's template staff.
    #
    # "Template staff" means is_active_template_staff: any active
    # TemplateStaff member *or* active NCSRotationMember. This queried
    # TemplateStaff directly until 2026-09-19, which made Start the one place
    # in the app where being in a schedule's NCS rotation was not enough --
    # the tier that exists specifically to say who runs which week could not
    # start the week that was theirs, unless somebody had also added them to
    # the staff list. Every other staff decision (self-granting NCS or Logger
    # on check-in, managing roles) already goes through the helper.
    # Now permissions.may_start_net, which the Start and Open lobby buttons
    # also read.
    if not may_start_net(await net_access(db, net, current_user)):
        raise HTTPException(status_code=403, detail="Not authorized to start this net")

    # Start accepts DRAFT and SCHEDULED and refuses everything else. Until
    # 2026-09-19 it listed the statuses to reject instead -- ACTIVE and LOBBY,
    # the two below -- so CLOSED, ARCHIVED and CANCELLED fell straight through
    # into the lobby-or-active branch and the net was silently reopened:
    # started_at recomputed (every duration in the report and the ICS-309 is
    # derived from it), a second NCS role and check-in appended to a log that
    # had already been exported and emailed at close, closed_at/cancelled_at
    # left stamped on a net now claiming to be ACTIVE, and -- for a net
    # cancelled before it ever started, whose start_notification_sent_at was
    # therefore still null -- the "net is starting" announcement sent to every
    # subscriber of a net that had been called off. Neither Start button is
    # rendered on those statuses (NetCard.tsx, NetViewHeader.tsx), so it was
    # only reachable by calling the API directly.
    #
    # Phrased as an allow-list so a status added later defaults to refused
    # rather than inheriting the same fall-through. Reopening a closed net is
    # reopen_net below, which keeps started_at and leaves a record.
    if net.status == NetStatus.ACTIVE:
        raise HTTPException(status_code=400, detail="Net is already active")

    if net.status == NetStatus.LOBBY:
        raise HTTPException(status_code=400, detail="Net is already in lobby mode")

    if net.status == NetStatus.CANCELLED:
        raise HTTPException(
            status_code=400,
            detail="This net was cancelled. Restore it before starting it.",
        )

    if net.status not in (NetStatus.DRAFT, NetStatus.SCHEDULED):
        raise HTTPException(
            status_code=400,
            detail="A net that has already been closed cannot be started again.",
        )

    # Started, cancelled or imported by somebody else at this moment
    await claim_or_409(db, net)
    if to_lobby:
        net.status = NetStatus.LOBBY
        # Don't set started_at yet - that's for when it goes ACTIVE
    else:
        net.status = NetStatus.ACTIVE
        net.started_at = datetime.utcnow()
    
    # Auto-select single frequency as active if not already set
    if not net.active_frequency_id and net.frequencies and len(net.frequencies) == 1:
        net.active_frequency_id = net.frequencies[0].id
    
    await db.commit()
    await db.refresh(net, ['frequencies'])
    
    # Assign NCS role to the user who starts the net (if not already assigned)
    existing_ncs = await db.execute(
        select(NetRole).where(
            NetRole.net_id == net_id,
            NetRole.user_id == current_user.id,
            NetRole.role == "NCS"
        )
    )
    if not existing_ncs.scalar_one_or_none():
        ncs_role = NetRole(net_id=net_id, user_id=current_user.id, role="NCS")
        db.add(ncs_role)
        await db.commit()
    
    # Auto-check-in the NCS, from the same location the check-in form would
    # pre-fill: their live town with location awareness on, else the profile's
    from app.models import CheckIn, StationStatus
    from app.services.live_location import live_location_display, live_location_for_check_in
    ncs_location = (
        (current_user.location_awareness and live_location_display(current_user))
        or current_user.location or ''
    )
    ncs_check_in = CheckIn(
        net_id=net_id,
        user_id=current_user.id,
        callsign=display_callsign(current_user) or current_user.email.split('@')[0].upper(),
        name=current_user.name or '',
        location=ncs_location,
        grid_square=live_location_for_check_in(current_user, ncs_location),
        status=StationStatus.CHECKED_IN,
        checked_in_by_id=current_user.id,
        is_recheck=False,
    )
    # On a section's net, whom this station said it was for last time
    for field, value in (await section_check_ins.for_new_check_in(db, net, ncs_check_in.callsign, {})).items():
        setattr(ncs_check_in, field, value)
    db.add(ncs_check_in)
    await db.commit()
    
    # Post system message
    from app.main import post_system_message, manager
    if to_lobby:
        await post_system_message(net_id, f"Net lobby opened by {display_callsign(current_user)}. Official start at scheduled time.", db)
    else:
        await post_system_message(net_id, f"Net has been started by {display_callsign(current_user)}", db)
    
    # Broadcast event so all connected clients refresh
    await manager.broadcast({
        "type": "net_lobby_opened" if to_lobby else "net_started",
        "data": {
            "net_id": net_id,
            "started_by": current_user.callsign or current_user.email,
            "status": net.status.value,
            "started_at": net.started_at.isoformat() if net.started_at else None,
            "scheduled_start_time": net.scheduled_start_time.isoformat() if net.scheduled_start_time else None
        }
    }, net_id)
    
    # Send the single "net starting" notification here, whichever status the
    # net went to: a human opening the lobby is the first moment subscribers
    # should hear about the net (giving them lead time before the official start),
    # and a net started straight to ACTIVE has no earlier moment to notify at.
    # The send is idempotent, so the later transitions that also call it are
    # harmless - see app/net_start.py.
    await send_net_start_notifications(db, net)

    return NetResponse.from_orm(net, signed_in=True)


@router.post("/{net_id}/go-live", response_model=NetResponse)
async def go_live(
    net_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Transition a net from LOBBY to ACTIVE mode.

    Normally sends no email: for a human-opened lobby the subscriber "net
    starting" notification already went out at lobby-open, which is the whole
    point of Milestone 0.7 (W1BKW) - subscribers get lead time instead of being
    told at go-live. The call below is a no-op in that case because the send is
    idempotent. It matters only for an automatically opened lobby, which stays
    silent until a human confirms the net is really happening.
    """
    result = await db.execute(
        select(Net).options(selectinload(Net.frequencies)).where(Net.id == net_id)
    )
    net = result.scalar_one_or_none()
    
    if not net:
        raise HTTPException(status_code=404, detail="Net not found")
    
    # Owner, admin, or an active NCS (permissions.may_edit_net)
    if not may_edit_net(await net_access(db, net, current_user)):
        raise HTTPException(status_code=403, detail="Not authorized to start this net")
    
    if net.status != NetStatus.LOBBY:
        raise HTTPException(status_code=400, detail="Net must be in lobby mode to go live")
    
    # Closed or taken live by somebody else at this moment
    await claim_or_409(db, net)
    net.status = NetStatus.ACTIVE
    net.started_at = datetime.utcnow()
    
    await db.commit()
    await db.refresh(net, ['frequencies'])
    
    # Post system message
    from app.main import post_system_message, manager
    await post_system_message(net_id, f"Net is now LIVE! Started by {display_callsign(current_user)}", db)
    
    # Broadcast net_started event
    await manager.broadcast({
        "type": "net_started",
        "data": {
            "net_id": net_id,
            "started_by": display_callsign(current_user),
            "status": "active",
            "started_at": net.started_at.isoformat() if net.started_at else None
        }
    }, net_id)

    # Idempotent: only actually sends for an auto-opened lobby that never
    # announced itself. See docstring above.
    await send_net_start_notifications(db, net)

    return NetResponse.from_orm(net, signed_in=True)


@router.put("/{net_id}/active-frequency/{frequency_id}", response_model=NetResponse)
async def set_active_frequency(
    net_id: int,
    frequency_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Set the active frequency for a net (NCS/Logger only)"""
    result = await db.execute(
        select(Net).options(selectinload(Net.frequencies)).where(Net.id == net_id)
    )
    net = result.scalar_one_or_none()
    
    if not net:
        raise HTTPException(status_code=404, detail="Net not found")
    
    # Check permissions - NCS, Logger, or admin
    if not await check_net_permission(db, net, current_user, ["NCS", "LOGGER"]):
        raise HTTPException(status_code=403, detail="Not authorized to change frequency")
    
    # Verify the frequency belongs to this net
    if frequency_id not in [f.id for f in net.frequencies]:
        raise HTTPException(status_code=400, detail="Frequency not associated with this net")
    
    net.active_frequency_id = frequency_id
    await db.commit()
    await db.refresh(net, ['frequencies'])
    
    # Post system message for frequency change
    from app.main import post_system_message
    active_freq = next((f for f in net.frequencies if f.id == frequency_id), None)
    if active_freq:
        freq_display = f"{active_freq.frequency} {active_freq.mode or ''}" if active_freq.frequency else f"{active_freq.network} TG{active_freq.talkgroup or ''}"
        await post_system_message(net_id, f"Active frequency changed to {freq_display.strip()}", db)
    
    return NetResponse.from_orm(net, signed_in=True)


@router.delete("/{net_id}/active-frequency", response_model=NetResponse)
async def clear_active_frequency(
    net_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Clear the active frequency for a net (NCS/Logger only)"""
    result = await db.execute(
        select(Net).options(selectinload(Net.frequencies)).where(Net.id == net_id)
    )
    net = result.scalar_one_or_none()
    
    if not net:
        raise HTTPException(status_code=404, detail="Net not found")
    
    # Check permissions - NCS, Logger, or admin
    if not await check_net_permission(db, net, current_user, ["NCS", "LOGGER"]):
        raise HTTPException(status_code=403, detail="Not authorized to change frequency")
    
    net.active_frequency_id = None
    await db.commit()
    await db.refresh(net, ['frequencies'])
    
    return NetResponse.from_orm(net, signed_in=True)


async def _settle_ncs(db: AsyncSession, net: Net, ncs_check_in_id: Optional[int], actor: User) -> None:
    """Before a close or a held log's send: record the answer to "Who ran
    this net?" when one was given, and refuse to go on when nobody would be
    credited as NCS (services/ncs_attribution.py). Closing is the one moment
    someone is sure to be there, so the credit is settled now rather than
    left for the net manager to fix by hand afterwards."""
    from app.services.ncs_attribution import NCS_NEEDED_DETAIL, ncs_needed, record_ncs_from_check_in
    if ncs_check_in_id is not None:
        await record_ncs_from_check_in(db, net, ncs_check_in_id, actor)
    elif await ncs_needed(db, net):
        raise HTTPException(status_code=400, detail=NCS_NEEDED_DETAIL)


@router.get("/{net_id}/ncs-needed")
async def get_ncs_needed(
    net_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """{"needed": bool}: whether closing the net, or sending its held log,
    must first say who ran it. Read by the Close and Send the log windows."""
    from app.services.ncs_attribution import ncs_needed
    net = (await db.execute(select(Net).where(Net.id == net_id))).scalar_one_or_none()
    if not net:
        raise HTTPException(status_code=404, detail="Net not found")
    return {"needed": await ncs_needed(db, net)}


@router.post("/{net_id}/close", response_model=NetResponse,
             responses={204: {"description": "Closed and deleted (delete_demo)"}})
async def close_net(
    net_id: int,
    background_tasks: BackgroundTasks,
    body: Optional[CloseNetRequest] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Close a net and email its log after a few minutes, in which the close
    can be undone (services/net_log_due.py). With hold_log, close it without the
    email: net control finishes the log and sends it with send_held_log.
    Refused with NCS_NEEDED_DETAIL until ncs_check_in_id says who ran it, when
    nobody would otherwise be credited as NCS (GET /nets/{id}/ncs-needed).

    long_stays and ended_at are the Close window's answers about stations
    nobody checked out (GET /nets/{id}/long-stays). They are never required:
    whatever is left unanswered is emailed about once, after the close
    (services/long_stays.py::ask_about_long_stays).

    With delete_demo, on a demo net only (400 otherwise): close it with no
    email at all, then delete it and everything in it
    (services/net_purge.py), broadcast net_deleted, and answer 204."""
    hold_log = bool(body and body.hold_log)
    delete_demo = bool(body and body.delete_demo)
    result = await db.execute(
        select(Net).options(
            selectinload(Net.frequencies),
            selectinload(Net.check_ins).selectinload(CheckIn.frequency)
        ).where(Net.id == net_id)
    )
    net = result.scalar_one_or_none()
    
    if not net:
        raise HTTPException(status_code=404, detail="Net not found")
    
    # Owner, admin, or an active NCS/Logger on this net. This was a
    # hand-written copy of check_net_permission that had drifted twice: it
    # never filtered is_active, so an operator who stepped down to Standard
    # could still close the net, and its scalar_one_or_none() over a two-role
    # filter raised MultipleResultsFound for anyone holding both NCS and
    # LOGGER -- Close net returned a 500 for exactly the person most likely to
    # be clicking it (opened the lobby as Logger, then took net control).
    # Now permissions.may_close_net, which the Close net button also reads.
    if not may_close_net(await net_access(db, net, current_user)):
        raise HTTPException(status_code=403, detail="Not authorized to close this net")


    # Same allow-list shape as start_net above, and for the same reason: this
    # rejected only CLOSED until 2026-09-19, so an ARCHIVED net could be closed
    # back down to CLOSED (un-archiving it and sending every subscriber a second
    # ICS-309 for a net they already had the log for), and a DRAFT or SCHEDULED
    # net that never ran could be "closed", emailing an empty log. Close is
    # offered on ACTIVE and LOBBY only (NetViewHeader.tsx), which is what this
    # now enforces. The unstarted cases belong to cancel_net, which already
    # takes DRAFT and SCHEDULED and is the action the Dashboard offers there.
    if net.status == NetStatus.CLOSED:
        raise HTTPException(status_code=400, detail="Net is already closed")

    if net.status not in (NetStatus.ACTIVE, NetStatus.LOBBY):
        raise HTTPException(
            status_code=400,
            detail="Only a net that is running can be closed.",
        )

    # Two people closing it at once: the first one's close stands
    await claim_or_409(db, net)
    net = await reload_net(db, net_id)

    if delete_demo:
        if not net.is_demo:
            raise HTTPException(status_code=400, detail=DELETE_DEMO_ONLY)
        # Nobody is credited and nobody is emailed: the net is gone next.
        record_net_event(db, "net.closed", current_user, net, details={"delete_demo": True})
        await close_net_and_notify(db, net, current_user, post_chat_message=False, send_log=False)
        if not await purge_net(db, net, current_user, "closed"):
            raise HTTPException(status_code=409, detail=NET_CHANGED)
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    await _settle_ncs(db, net, body.ncs_check_in_id if body else None, current_user)

    # The close itself, the status broadcast, the system message and the
    # net-log email all live in services/net_closure.py so the CSV backfill
    # path can reuse them verbatim instead of growing a second copy.
    record_net_event(db, "net.closed", current_user, net,
                     details={"log_held": True} if hold_log else None)
    # Saved with the close itself, so a refused close changes no check-out
    ended_at = None
    if body and (body.ended_at is not None or body.long_stays):
        ended_at = await settle_at_close(db, net, current_user, body.long_stays, body.ended_at)
    await close_net_and_notify(db, net, current_user, hold_log=hold_log, ended_at=ended_at,
                               background_tasks=background_tasks)
    try:
        if net.log_due_at is None:  # else asked as the log goes out
            await ask_about_long_stays(db, [net], closer=current_user, background_tasks=background_tasks)
    except Exception:
        # The net has closed and its log is on its way; the list still opens
        # from the net's page.
        logger.exception("Asking about long stays on net %s failed", net_id)

    return NetResponse.from_orm(net, signed_in=True)


@router.post("/{net_id}/reopen", response_model=NetResponse)
async def reopen_net(
    net_id: int,
    body: Optional[ReopenNetRequest] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Put a net closed within the last 24 hours back on the air, for one
    closed by mistake or by the inactivity timer (services/net_reopen.py).
    Same people as Close net (may_close_net). Nobody is emailed; its chat says
    who reopened it, and that message restarts the inactivity timer.

    With undo, 409 when the log has gone out since the page offered it."""
    from app.services.net_reopen import can_reopen, claim_reopen, reopen, reopened_too_often
    net = (await db.execute(
        select(Net).options(
            selectinload(Net.frequencies),
            selectinload(Net.check_ins).selectinload(CheckIn.frequency)
        ).where(Net.id == net_id)
    )).scalar_one_or_none()
    if not net:
        raise HTTPException(status_code=404, detail="Net not found")
    if not may_close_net(await net_access(db, net, current_user)):
        raise HTTPException(status_code=403, detail="Not authorized to reopen this net")
    refusal = {
        NetStatus.ARCHIVED: "Unarchive this net before reopening it.",
        NetStatus.CANCELLED: "This net was cancelled. Restore it instead.",
    }.get(net.status, "Only a closed net can be reopened.")
    if net.status != NetStatus.CLOSED:
        raise HTTPException(status_code=400, detail=refusal)
    if not can_reopen(net):
        raise HTTPException(status_code=400, detail="A net can be reopened for 24 hours after it closes.")
    undo = bool(body and body.undo)
    if undo and net.log_due_at is None:
        raise HTTPException(status_code=409, detail=LOG_HAS_GONE)
    # Nobody has been emailed yet, so there is nothing to limit
    if net.log_due_at is None and await reopened_too_often(db, net):
        raise HTTPException(status_code=429, detail="This net has been reopened 5 times in the last day. You can still correct its log.")

    net = await claim_reopen(db, net)
    if net is None:
        raise HTTPException(status_code=409, detail=NET_CHANGED)
    nobody_told = net.log_due_at is not None
    if undo and not nobody_told:
        await db.rollback()
        raise HTTPException(status_code=409, detail=LOG_HAS_GONE)
    await reopen(db, net)
    # Its NCS may have checked out by now, which pauses a running net
    from app.net_pause import broadcast_pause, ncs_is_away, set_paused
    pause_changed = set_paused(net, await ncs_is_away(db, net_id))
    # Two actions, so that undoing a close isn't one of the day's reopenings
    record_net_event(db, "net.close_undone" if nobody_told else "net.reopened", current_user, net)
    await db.commit()
    if pause_changed:
        await broadcast_pause(net)

    from app.main import manager, post_system_message
    await post_system_message(net_id, f"Net reopened by {display_callsign(current_user)}", db)
    await manager.broadcast({
        "type": "net_status_change",
        "data": {"net_id": net_id, "status": net.status.value},
    }, net_id)
    # A corrected log also listed its deleted check-ins; this refetches the list
    await manager.broadcast({"type": "status_change", "data": {"net_id": net_id}}, net_id)
    await db.refresh(net, ['frequencies'])
    return NetResponse.from_orm(net, signed_in=True)


@router.post("/{net_id}/send-log", response_model=NetResponse)
async def send_held_log(
    net_id: int,
    background_tasks: BackgroundTasks,
    body: Optional[SendLogRequest] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Email the log of a net closed with hold_log, built from the log as it
    stands now, and release the hold so the net can be archived. Or send the
    log of a net closed a few minutes ago without waiting any longer
    (services/net_log_due.py). Same people as Close net (may_close_net)."""
    result = await db.execute(
        select(Net).options(
            selectinload(Net.frequencies),
            selectinload(Net.check_ins).selectinload(CheckIn.frequency)
        ).where(Net.id == net_id)
    )
    net = result.scalar_one_or_none()
    if not net:
        raise HTTPException(status_code=404, detail="Net not found")
    if not may_close_net(await net_access(db, net, current_user)):
        raise HTTPException(status_code=403, detail="Not authorized to send this net's log")
    waiting = net.log_due_at is not None
    if net.status != NetStatus.CLOSED or net.log_held_since is None and not waiting:
        raise HTTPException(status_code=400, detail="This net's log has already been sent")
    if not waiting:  # who ran it was settled as it closed
        await _settle_ncs(db, net, body.ncs_check_in_id if body else None, current_user)

    closer_id = net.log_due_user_id
    if not await (release_due_log if waiting else release_held_log)(db, net):
        raise HTTPException(status_code=409, detail="This net's log was sent, or the net reopened, a moment ago. Refresh the page.")
    record_net_event(db, "net.log_sent", current_user, net)
    await db.commit()

    from app.main import manager
    await manager.broadcast({
        "type": "net_status_change",
        "data": {"net_id": net_id, "status": "closed", "log_held": False},
    }, net_id)
    if waiting:
        background_tasks.add_task(email_released_log, db.bind, net_id, closer_id or current_user.id,
                                  net.close_recorded_at)
    else:
        # user_id: a demo net's log goes to whoever sends it (closing_log_recipients).
        schedule_net_log(background_tasks, db, net_id, user_id=current_user.id, closing=net.close_recorded_at)

    await db.refresh(net, ['frequencies'])
    return NetResponse.from_orm(net, signed_in=True)
