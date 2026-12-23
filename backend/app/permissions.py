"""
Shared permission helpers for net and template authorization.

Centralizes the owner/admin/role checks that were previously duplicated
across routers/nets.py, routers/templates.py, and routers/ncs_rotation.py,
and holds the one admin check, `is_admin(user)`, which also requires admin
mode to be open (app/admin_mode.py).
"""
from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import Dict, FrozenSet, Iterable, List, Optional

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.admin_mode import admin_mode_open
from app.models import (
    Form,
    Net,
    NetRole,
    NetStatus,
    NetTemplate,
    NCSRotationMember,
    TemplateStaff,
    TrafficLogEntry,
    User,
    UserRole,
)


class FormPermissionResult(str, enum.Enum):
    """Result of check_form_permission. APPEND_ONLY is distinct from DENIED
    so a router can return 409 (the form is no longer a draft) rather than a
    plain 403 for a manage attempt. See TRAFFIC-HANDLING-DESIGN.md D3."""
    GRANTED = "granted"
    DENIED = "denied"
    APPEND_ONLY = "append_only"


def is_admin(user: User) -> bool:
    """True when the server should act on this user as an admin: they hold the
    admin role AND admin mode is open for the browser session making this
    request (app/admin_mode.py). The only admin check for what someone may
    do; tests/test_admin_mode.py fails on a raw role comparison elsewhere."""
    return user.role == UserRole.ADMIN and admin_mode_open(user)  # admin-mode-ok


async def check_net_permission(
    db: AsyncSession,
    net: Net,
    user: User,
    required_roles: Optional[List[str]] = None,
) -> bool:
    """Return True when the user may manage *net*.

    Grants access to:
    - The net owner
    - Any global admin
    - Any user with an active NetRole for this net listed in *required_roles*
      (a role stepped down to Standard via toggle_self_net_role, is_active=False,
      no longer counts -- otherwise "step down to Standard" would only change
      what's displayed, not what's actually permitted)

    *required_roles* is matched case-insensitively by upper-casing it here.
    NetRole.role is a plain String(50) storing "NCS"/"LOGGER"/"RELAY" (now
    enforced at the one write boundary, routers/nets_roles.assign_net_role),
    but four callers passed lowercase and so matched nothing at all: the whole
    traffic panel was owner-and-admin-only for every net's own NCS and Logger
    (see routers/traffic_forms.py and traffic/visibility.py). Normalizing here
    rather than only fixing those literals means the next caller to write
    ["ncs"] gets the behavior it obviously intends instead of a silent denial.
    """
    if net.owner_id == user.id or is_admin(user):
        return True

    # The schedule's manager manages every net from it, including one a staff
    # member created by hand with Create Net (which makes that staff member
    # the net's owner). See is_schedule_manager.
    if net.template_id and await is_schedule_manager(db, net.template_id, user.id):
        return True

    if required_roles:
        # Bounded with limit(1): a user can legitimately hold more than one
        # NetRole on the same net (opening the lobby as Logger and then taking
        # net control is the common way), so scalar_one_or_none() over a
        # multi-role filter raises MultipleResultsFound -- the same defect
        # class as the 2026-09-03 GET /nets/{id} outage, and what made
        # Close net fail for those operators.
        result = await db.execute(
            select(NetRole.id)
            .where(
                NetRole.net_id == net.id,
                NetRole.user_id == user.id,
                NetRole.role.in_([r.upper() for r in required_roles]),
                NetRole.is_active == True,  # noqa: E712
            )
            .limit(1)
        )
        if result.scalar_one_or_none() is not None:
            return True

    return False


async def is_schedule_manager(db: AsyncSession, template_id: int, user_id: int) -> bool:
    """Return True when user_id owns (manages) the schedule template_id.

    The schedule's manager is a manager of every net created from it. That is
    usually also true through Net.owner_id, since the auto-create job makes
    the schedule's owner the net's owner, but a staff member who clicks
    Create Net on the schedule becomes the owner of that one net instead
    (create_net_from_template). Net.owner_id is deliberately left alone there:
    it is also the "nets you ran" credit (statistics_user.py "Nets as NCS",
    the Archived Nets "Ran" filter), which belongs to the operator who ran it.

    Reported 2026-10-05 (net 109, Weekly Greater Manchester NH ARES Net): a
    staff member created the occurrence a week early by hand, so N1KWG, the
    schedule's manager but not on its own staff list, had no controls on it
    at all: no Start, Close, Roles or Claim NCS, and no self check-in as NCS
    or Logger on a net with self check-in turned off.
    """
    result = await db.execute(
        select(NetTemplate.id)
        .where(NetTemplate.id == template_id, NetTemplate.owner_id == user_id)
        .limit(1)
    )
    return result.scalar_one_or_none() is not None


async def is_active_template_staff(db: AsyncSession, template_id: int, user_id: int) -> bool:
    """Return True when user_id is any active TemplateStaff member or active
    NCS rotation member for template_id, or the schedule's own manager (see
    is_schedule_manager) -- the "net staff" trust bar shared by
    the self-grant eligibility checks below, can_manage_net_roles, and
    routers/nets_core.start_net.

    Public (it lost its leading underscore on 2026-09-19) because start_net
    had its own hand-written TemplateStaff query instead, which is what made
    Start the one staff decision in the app that did not count an active
    rotation member. Any new "is this person net staff" question belongs here
    rather than in another copy of the query.

    Plain active staff counts, not just co-managers. `is_co_manager` is a
    higher, schedule-ownership tier (ownership transfer, template merge, net
    archive/delete -- see check_net_lifecycle_permission and templates_merge),
    which those callers still check separately. Requiring it here meant the
    baseline "Authorized Net Staff" tier -- described in its own UI as
    operators who "can start and run nets from this schedule" -- could not
    actually run one.

    Root-caused 2026-09-18 from net 95 (WSSM MOTA): the schedule had three
    active staff, no rotation and no co-manager, so the auto-created net came
    into existence with no NetRole at all (_assign_duty_ncs only draws from the
    rotation), its lobby auto-opened unstaffed, and none of the three could
    take net control -- an admin had to use the owner/admin-only Claim NCS
    button. Every WSSM MOTA net since auto-create landed (nets 46, 70, 95) had
    needed the same rescue. The regression is not in this file: commit 563ccf5
    (2026-06-18) replaced "a human clicks Create Net and is assigned NCS by
    create_net_from_template" with the background auto-create job, and in the
    same commit gave plain active staff the start_net bypass and a can_manage
    of True -- so the frontend has offered them management controls ever since
    while check_net_permission, which only honors a NetRole, refused them. This
    makes the backend agree with what the product already promises.

    Still opt-in: the grant only fires when a check-in affirmatively requests
    NCS/Logger (self_role_choice), so the ME Dirigo pile-on fix documented on
    is_eligible_for_ncs_auto_grant is unaffected, as is the rule that a
    staff-entered check-in never grants anything.

    Both checks are bounded existence checks rather than scalar_one_or_none():
    ncs_rotation_members has no uniqueness constraint on (template_id,
    user_id), so a user listed twice in one rotation would otherwise raise
    MultipleResultsFound -- the same defect class that took GET /nets/{id} down
    on 2026-09-03.
    """
    # Fail closed on a missing account. TemplateStaff and NCSRotationMember
    # rows may name an operator by callsign alone, with user_id NULL, and
    # SQLAlchemy turns `user_id == None` into `IS NULL`: without this guard
    # a caller passing no user would match every callsign-only entry.
    if user_id is None:
        return False

    # The manager has always been documented as implicitly net staff, but
    # was never actually counted until 2026-10-18 (see is_schedule_manager).
    if await is_schedule_manager(db, template_id, user_id):
        return True

    staff_result = await db.execute(
        select(TemplateStaff.id)
        .where(
            TemplateStaff.template_id == template_id,
            TemplateStaff.user_id == user_id,
            TemplateStaff.is_active == True,  # noqa: E712
        )
        .limit(1)
    )
    if staff_result.scalar_one_or_none() is not None:
        return True

    rotation_result = await db.execute(
        select(NCSRotationMember.id)
        .where(
            NCSRotationMember.template_id == template_id,
            NCSRotationMember.user_id == user_id,
            NCSRotationMember.is_active == True,  # noqa: E712
        )
        .limit(1)
    )
    return rotation_result.scalar_one_or_none() is not None


# =============================================================================
# PER-ACTION NET RULES
#
# One pure function per net action, over NetAccess facts loaded in a fixed
# number of queries. Each server action and the button that offers it call the
# same function: the endpoint via net_access(), NetResponse.actions via
# net_actions()/load_net_access(). Until 2026-09-25 the toolbar and dashboard
# cards offered Close, Import, Edit, Go live, Archive, Cancel, Delete and
# Email from one broad "can manage" flag, so net staff with no role on the
# occurrence saw buttons that 403'd, a Logger who wasn't staff could close a
# net but had no button, and a stepped-down NCS kept the whole set. A new net
# action gets a rule here and a field on NetActions, never its own inline
# check in a router.
# =============================================================================

@dataclass(frozen=True)
class NetAccess:
    """What the per-action rules need to know about one user and one net."""
    is_admin: bool
    is_owner: bool
    # Upper-case NetRole.role values the user holds *actively* on this net.
    # A role stepped down via toggle_self_net_role (is_active=False) grants
    # nothing, which is what makes stepping down revoke access.
    active_roles: FrozenSet[str]
    has_template: bool
    # Active TemplateStaff or active NCS rotation member (see
    # is_active_template_staff): the "net staff" tier.
    is_template_staff: bool
    # The schedule's own owner, or an active co-manager: the
    # schedule-ownership tier above plain staff.
    is_template_owner: bool
    is_template_co_manager: bool
    # The net itself: a demo net (Net.is_demo), and whether it is running
    # (ACTIVE or LOBBY). Only may_delete_demo_net reads these.
    is_demo: bool = False
    is_running: bool = False



def _manager(a: NetAccess) -> bool:
    # The schedule's manager manages every net from it (is_schedule_manager).
    return a.is_owner or a.is_admin or a.is_template_owner


def runs_net(a: NetAccess) -> bool:
    """The people running a net: its managers, anyone holding an active role
    on it (Relay included), and its schedule's net staff, who can take NCS or
    Logger by checking in. A team only net never shuts them out
    (services/team_nets.py). runs_net_filter is the same rule for a query."""
    return (
        _manager(a)
        or bool(a.active_roles)
        or (a.has_template and (a.is_template_staff or a.is_template_co_manager))
    )


def runs_net_filter(user_id: int):
    """runs_net as a WHERE condition on Net, for a list that has to apply it
    before its limit. Leaves out the admin half: the caller asks is_admin."""
    return or_(
        Net.owner_id == user_id,
        Net.id.in_(select(NetRole.net_id).where(
            NetRole.user_id == user_id, NetRole.is_active == True)),  # noqa: E712
        Net.template_id.in_(select(NetTemplate.id).where(NetTemplate.owner_id == user_id)),
        Net.template_id.in_(select(TemplateStaff.template_id).where(
            TemplateStaff.user_id == user_id, TemplateStaff.is_active == True)),  # noqa: E712
        Net.template_id.in_(select(NCSRotationMember.template_id).where(
            NCSRotationMember.user_id == user_id, NCSRotationMember.is_active == True)),  # noqa: E712
    )


def may_edit_net(a: NetAccess) -> bool:
    """update_net, the logo endpoints, and go_live."""
    return _manager(a) or "NCS" in a.active_roles


def may_start_net(a: NetAccess) -> bool:
    """start_net: anyone who may edit, plus the schedule's net staff, who
    start a net that has no NetRole yet (see is_active_template_staff)."""
    return may_edit_net(a) or (a.has_template and a.is_template_staff)


def may_close_net(a: NetAccess) -> bool:
    """close_net."""
    return _manager(a) or bool(a.active_roles & {"NCS", "LOGGER"})


def may_import_check_ins(a: NetAccess) -> bool:
    """import_net_csv: net control staff on the net, or the schedule's net
    staff, who can start a net and so can backfill its log too."""
    return (
        _manager(a)
        or bool(a.active_roles & {"NCS", "LOGGER", "RELAY"})
        or (a.has_template and a.is_template_staff)
    )


def may_change_net_lifecycle(a: NetAccess) -> bool:
    """cancel, restore, archive, unarchive and delete."""
    return (
        _manager(a)
        or "NCS" in a.active_roles
        or a.is_template_owner
        or a.is_template_co_manager
    )


def may_claim_ncs(a: NetAccess) -> bool:
    """claim_ncs_role: the owner/admin recovery path for an orphaned net."""
    return _manager(a)


def may_manage_net_roles(a: NetAccess) -> bool:
    """assign_net_role / remove_net_role. See can_manage_net_roles."""
    return _manager(a) or (
        a.has_template
        and a.is_template_staff
        and bool(a.active_roles & {"NCS", "LOGGER"})
    )


def may_email_net_subscribers(a: NetAccess) -> bool:
    """email_net_subscribers."""
    return _manager(a) or a.is_template_co_manager


def may_record_coverage(a: NetAccess) -> bool:
    """save_can_hear_report / update_can_hear_report_frequency, for any
    station's report. A station recording its own report needs no rule: the
    endpoints allow that separately unless the net turned self-reporting off.
    Schedule staff are deliberately not here; they take NCS or Logger by
    checking in first. Until 2026-10-20 the app showed every row's "who can
    this station hear?" button on the broad canManage, which includes plain
    staff, so they were offered a save this rule refused."""
    return _manager(a) or bool(a.active_roles & {"NCS", "LOGGER", "RELAY"})


def may_run_drill(a: NetAccess) -> bool:
    """Reading the net's drill plan and marking its prepared messages sent.
    Net control staff and the schedule's staff, like import: the schedule of
    events and the prepared messages are for the people running the drill,
    not for the stations being tested by it. Changing the plan is
    may_edit_net."""
    return (
        _manager(a)
        or bool(a.active_roles & {"NCS", "LOGGER", "RELAY"})
        or (a.has_template and a.is_template_staff)
    )


def may_log_off_net(a: NetAccess) -> bool:
    """Adding to the net's off-net log for any station, and having the entry
    count straight away. Net control staff, who also enter the ones called in
    over the air. A station checked into the net may log its own activity
    without this rule; that entry waits for may_review_off_net_log."""
    return _manager(a) or bool(a.active_roles & {"NCS", "LOGGER", "RELAY"})


def may_review_off_net_log(a: NetAccess) -> bool:
    """Accepting, rejecting, editing or deleting any off-net log entry. The
    people who close the net, since what they accept is what its ICS-309
    says (may_close_net)."""
    return may_close_net(a)


def may_block_station(a: NetAccess) -> bool:
    """Removing a station from the net and barring it from checking itself
    back in (routers/net_blocks.py). The people who delete check-ins and
    net-mute chat: the net's managers and its active NCS and Logger."""
    return _manager(a) or bool(a.active_roles & {"NCS", "LOGGER"})


def may_prepare_ics214(a: NetAccess) -> bool:
    """Opening, editing and downloading a closed net's ICS-214
    (routers/ics214.py). The people who close the net, as for the off-net
    log they review: what goes on the form is theirs to sign."""
    return may_close_net(a)


def may_confirm_stays(a: NetAccess) -> bool:
    """Answering for stations with a long stay and no stated check-out
    (routers/long_stays.py), in the Close window and after the net closed.
    The people who may correct any station's row in a closed log
    (check_ins.update_check_in), who are the people who close the net."""
    return may_close_net(a)


def may_see_watchers(a: NetAccess) -> bool:
    """GET /nets/{id}/watchers: the names of signed-in people watching the
    net without checking in (GitHub #20). An active NCS on this net, who is
    the one able to talk them through checking in, and an admin (admin mode
    open, is_admin). Deliberately not Logger, Relay, the net's manager or
    the schedule's staff (Brad, 2026-12-01): it names people who have not
    chosen to take part, so it goes no wider than the person running the
    net. A manager or Logger who wants it checks in as NCS."""
    return "NCS" in a.active_roles or a.is_admin


def may_delete_demo_net(a: NetAccess) -> bool:
    """Delete a demo net that is not running: Close and delete
    (close_net with delete_demo) and DELETE /nets/{id}. Anyone who may close
    the net or change its lifecycle, since a demo net is somebody trying the
    app out and is deleted the next day anyway."""
    return a.is_demo and not a.is_running and (may_close_net(a) or may_change_net_lifecycle(a))


def net_actions(a: NetAccess) -> Dict[str, bool]:
    """Every per-action rule for one NetAccess, keyed as NetResponse.actions
    (schemas.NetActions) sends them to the app."""
    return {
        "edit": may_edit_net(a),
        "start": may_start_net(a),
        "close": may_close_net(a),
        "import_check_ins": may_import_check_ins(a),
        "lifecycle": may_change_net_lifecycle(a),
        "claim_ncs": may_claim_ncs(a),
        "manage_roles": may_manage_net_roles(a),
        "email_subscribers": may_email_net_subscribers(a),
        "record_coverage": may_record_coverage(a),
        "run_drill": may_run_drill(a),
        "log_off_net": may_log_off_net(a),
        "review_off_net_log": may_review_off_net_log(a),
        "block_station": may_block_station(a),
        "prepare_ics214": may_prepare_ics214(a),
        "see_watchers": may_see_watchers(a),
        "confirm_stays": may_confirm_stays(a),
        "delete_demo": may_delete_demo_net(a),
    }


async def load_net_access(
    db: AsyncSession, user: User, nets: Iterable[Net]
) -> Dict[int, NetAccess]:
    """Return {net.id: NetAccess} for *user* on every net in *nets*, in four
    queries however many nets there are (the dashboard list needs every
    card's actions at once). Every lookup is a set membership rather than a
    scalar_one_or_none(): net_roles and ncs_rotation_members have no
    uniqueness constraint, and a user holding both NCS and LOGGER on one net
    is a supported shape."""
    nets = list(nets)
    net_ids = [n.id for n in nets]
    template_ids = {n.template_id for n in nets if n.template_id}

    roles: Dict[int, set] = {}
    if net_ids:
        for net_id, role in (await db.execute(
            select(NetRole.net_id, NetRole.role).where(
                NetRole.net_id.in_(net_ids),
                NetRole.user_id == user.id,
                NetRole.is_active == True,  # noqa: E712
            )
        )).all():
            roles.setdefault(net_id, set()).add((role or "").upper())

    staff: set = set()
    co_manager: set = set()
    owned: set = set()
    if template_ids:
        for template_id, is_co in (await db.execute(
            select(TemplateStaff.template_id, TemplateStaff.is_co_manager).where(
                TemplateStaff.template_id.in_(template_ids),
                TemplateStaff.user_id == user.id,
                TemplateStaff.is_active == True,  # noqa: E712
            )
        )).all():
            staff.add(template_id)
            if is_co:
                co_manager.add(template_id)
        staff.update((await db.execute(
            select(NCSRotationMember.template_id).where(
                NCSRotationMember.template_id.in_(template_ids),
                NCSRotationMember.user_id == user.id,
                NCSRotationMember.is_active == True,  # noqa: E712
            )
        )).scalars().all())
        owned.update((await db.execute(
            select(NetTemplate.id).where(
                NetTemplate.id.in_(template_ids),
                NetTemplate.owner_id == user.id,
            )
        )).scalars().all())

    admin = is_admin(user)
    return {
        n.id: NetAccess(
            is_admin=admin,
            is_owner=n.owner_id == user.id,
            active_roles=frozenset(roles.get(n.id, ())),
            has_template=bool(n.template_id),
            # The schedule's manager counts as its staff too, matching
            # is_active_template_staff.
            is_template_staff=n.template_id in staff or n.template_id in owned,
            is_template_owner=n.template_id in owned,
            is_template_co_manager=n.template_id in co_manager,
            is_demo=bool(getattr(n, "is_demo", False)),
            is_running=n.status in (NetStatus.ACTIVE, NetStatus.LOBBY),
        )
        for n in nets
    }


async def net_access(db: AsyncSession, net: Net, user: User) -> NetAccess:
    """NetAccess for one net: what a router loads before checking a rule."""
    return (await load_net_access(db, user, [net]))[net.id]


async def can_manage_net_roles(db: AsyncSession, net: Net, user: User) -> bool:
    """Return True when *user* may assign/remove NetRoles on *net* (the
    "Manage Net Control Staff" dialog's assign/remove actions).

    Grants access to the owner, any admin, or a "net staff" member (any
    active TemplateStaff or active NCS rotation member for the net's
    template, per is_active_template_staff) who currently holds an active
    NCS or LOGGER role on this specific net.

    Deliberately narrower than "any NCS/Logger on this net": the dialog's own
    copy promises backup NCS/Logger can manage net control as a group, but
    that trust should follow *staff membership*, not whichever role someone
    happens to be wearing right now. A Logger who isn't net staff (handed the
    role ad hoc by the NCS running the net) is not trusted to reassign roles;
    a Logger who *is* net staff -- just filling Logger for this occurrence
    because another staff NCS is already running the net -- inherits the same
    trust an NCS would. The same staff check applies to an NCS role holder
    too, closing the same gap for a non-staff person an owner manually
    appointed NCS on a templated net. Ad hoc nets (no template, no staff
    concept) are unaffected -- they stay owner/admin-only, same as before.

    Root-caused from a 2026-09-11 report (net 90): KC1DLN, an active NCS
    rotation member, self-granted NCS on check-in and was then shown the
    Roles dialog (NetView's canManage includes any NCS), but
    assign_net_role/remove_net_role only ever accepted owner-or-admin --
    every click silently 403'd. The net's owner also hit an unrelated but
    compounding bug trying to work around it: removing the report's sole
    active NCS returned a 400 ("cannot remove the last NCS from an active
    net"), and NetView.tsx's handleRemoveRole showed a generic toast instead
    of that actual detail, so neither error ever explained itself.
    """
    return may_manage_net_roles(await net_access(db, net, user))


SOLE_NCS_DETAIL = "You are the only active NCS. Assign another NCS before stepping down."


async def is_sole_active_ncs(db: AsyncSession, net: Net, user_id: int) -> bool:
    """True when *user_id* is the only active NCS on a running (ACTIVE) net,
    who may not step down: the net would be left with nobody in control.
    Shared by the Acting as NCS/Standard toggle (nets_roles.py) and Check In
    as Participant (check_ins.py)."""
    if net.status != NetStatus.ACTIVE:
        return False
    active = (await db.execute(
        select(NetRole.user_id).where(
            NetRole.net_id == net.id, NetRole.role == "NCS", NetRole.is_active == True,  # noqa: E712
        )
    )).scalars().all()
    return user_id in active and len(active) <= 1


async def is_eligible_for_ncs_auto_grant(db: AsyncSession, net: Net, user_id: int) -> bool:
    """Return True when *user_id* is eligible to be granted NCS on checking
    into *net*: an active member of the net template's staff (per
    is_active_template_staff -- any active TemplateStaff or active NCS
    rotation member), with no existing NetRole on this specific net occurrence
    yet (owner/admin/an already-assigned role don't need this -- they already
    have access, or checking in wouldn't change anything for them).

    Deliberately does NOT depend on whether someone else already holds an
    active NCS role on this net -- a large multi-desk exercise (e.g. net 15,
    "GYX SKYWARN / Emergency Communications Exercise": 8 different eligible
    staff self-checked in as NCS within minutes of each other) is a
    legitimate, wanted pattern, not a pile-on. An earlier version of this
    function blocked eligibility once anyone else was active NCS, which
    quietly broke that pattern going forward (no self-service way to become
    an additional NCS afterward -- toggle_self_net_role only toggles a role
    you already hold) and also crashed GET /nets/{id} outright on 18
    production nets that already had 2+ active NCS rows, via
    scalar_one_or_none() on a query that was never actually unique.

    The 2026-08-30 ME Dirigo Net incident this function guards against (net
    79: Cory Golob correctly checked in as NCS, then Peter -- an ordinary
    rotation member checking in as a participant nearly an hour later -- was
    auto-granted NCS too, with no choice presented) was root-caused to the
    grant being fully silent and automatic, not to multiple NCS being
    possible. That's fixed at the two call sites instead: the check-in
    Snackbar now defaults check_in_as_standard=true and
    CheckInFormDialog's NCS/Standard radio defaults to Standard, so becoming
    NCS always requires an affirmative, deliberate choice -- eligibility
    alone (this function) no longer silently grants anything.

    Shared by check_ins.py (to decide whether to actually grant, gated on
    the caller having explicitly requested NCS) and nets_core.py (to expose
    the choice to the frontend, e.g. the check-in dialog's NCS/Standard
    toggle).
    """
    if not net.template_id:
        return False

    # Existence check, bounded with limit(1) -- a user can hold more than one
    # NetRole on the same net (e.g. NCS *and* LOGGER), so scalar_one_or_none()
    # on this filter would raise MultipleResultsFound. That is exactly the
    # defect that took GET /nets/{id} down on 2026-09-03; no such rows exist
    # today, but assign_role can create them.
    existing_result = await db.execute(
        select(NetRole.id)
        .where(NetRole.net_id == net.id, NetRole.user_id == user_id)
        .limit(1)
    )
    if existing_result.scalar_one_or_none() is not None:
        return False

    return await is_active_template_staff(db, net.template_id, user_id)


async def is_eligible_for_logger_self_grant(db: AsyncSession, net: Net, user_id: int) -> bool:
    """Return True when *user_id* is eligible to be granted LOGGER on checking
    into *net*, with no existing NetRole on this specific net occurrence yet
    (same existence check as is_eligible_for_ncs_auto_grant, and for the same
    reason -- an already-assigned role doesn't need this).

    Eligible: the net's owner (e.g. opening a lobby and stepping in as Logger
    while waiting for the scheduled NCS -- the workflow this was added for,
    2026-09-05), or the same population eligible for NCS auto-grant (any
    active TemplateStaff or active NCS rotation member for the net's
    template, per is_active_template_staff). Logger
    is lower-stakes than NCS but still grants check-in management power, so
    it uses the same trust bar plus the owner rather than being open to
    anyone -- unlike NCS eligibility, which requires a template, the owner
    path here also covers ad hoc nets (no template, no rotation/co-manager
    concept, but still the owner's own net).
    """
    existing_result = await db.execute(
        select(NetRole.id)
        .where(NetRole.net_id == net.id, NetRole.user_id == user_id)
        .limit(1)
    )
    if existing_result.scalar_one_or_none() is not None:
        return False

    if net.owner_id == user_id:
        return True

    if not net.template_id:
        return False

    return await is_active_template_staff(db, net.template_id, user_id)


async def check_net_lifecycle_permission(
    db: AsyncSession, net: Net, user: User
) -> bool:
    """Return True when the user may cancel, restore, archive, unarchive or
    delete *net*. See may_change_net_lifecycle for the rule."""
    return may_change_net_lifecycle(await net_access(db, net, user))


async def check_template_staff_access(
    db: AsyncSession, template: NetTemplate, user: User
) -> bool:
    """Return True when *user* has non-admin management access to
    *template* (owner, active staff, or active NCS rotation member) --
    exactly what check_template_permission grants, MINUS the admin blanket
    bypass.

    Exposed separately (rather than inlined into check_template_permission
    below) so routers can report it on NetTemplateResponse as
    is_owner_or_staff, the template equivalent of nets_core.py's
    is_owner_or_ncs. Both exist for the same reason: a real admin's actual
    API calls always succeed via the admin bypass no matter what the
    frontend's "View as Regular User" toggle (AuthContext.tsx's
    simulateRegularUser) shows them, since that toggle never touches the
    JWT/identity a request authenticates with -- it only fakes `role` in
    the client's own state. For the frontend to correctly hide/disable a
    control while simulating, it needs each response to separately state
    what a genuinely non-admin version of this same user could do, rather
    than the admin-inclusive can_manage/can_create_net fields alone.
    """
    if template.owner_id == user.id:
        return True

    # Active staff members (includes co-managers)
    # .limit(1) existence checks: a rotation may list one operator twice on
    # purpose, and scalar_one_or_none() then raised MultipleResultsFound for
    # them on every schedule read (same class as the 2026-09-03 outage).
    staff_result = await db.execute(
        select(TemplateStaff.id).where(
            TemplateStaff.template_id == template.id,
            TemplateStaff.user_id == user.id,
            TemplateStaff.is_active == True,
        ).limit(1)
    )
    if staff_result.scalar_one_or_none():
        return True

    # Active NCS rotation members
    rotation_result = await db.execute(
        select(NCSRotationMember.id).where(
            NCSRotationMember.template_id == template.id,
            NCSRotationMember.user_id == user.id,
            NCSRotationMember.is_active == True,
        ).limit(1)
    )
    if rotation_result.scalar_one_or_none():
        return True

    return False


async def can_manage_schedule_team(db: AsyncSession, template: NetTemplate, user: User) -> bool:
    """Admin, the schedule's manager, or an active co-manager: who may change
    who is on a schedule's team at the trust level, as opposed to editing it
    day to day (check_template_permission, which plain staff pass).

    Gates making someone co-manager, linking a callsign-only entry to an
    account, and sending sign-up invites. Plain staff could do all three
    until 2026-10-19, and through a callsign claim a stranger who typed a
    callsign into their profile could have become plain staff: together
    that made co-manager, the ownership tier, one profile edit away.
    """
    if is_admin(user) or template.owner_id == user.id:
        return True
    result = await db.execute(
        select(TemplateStaff.id).where(
            TemplateStaff.template_id == template.id,
            TemplateStaff.user_id == user.id,
            TemplateStaff.is_active == True,  # noqa: E712
            TemplateStaff.is_co_manager == True,  # noqa: E712
        ).limit(1)
    )
    return result.scalar_one_or_none() is not None


async def check_template_permission(
    db: AsyncSession, template: NetTemplate, user: User
) -> bool:
    """Return True when the user may manage *template*.

    Grants access to:
    - The template owner
    - Any global admin
    - Any active staff member for this template
    - Any active NCS rotation member for this template

    This is the canonical implementation; the previous copies in
    routers/templates.py and routers/ncs_rotation.py are removed.
    """
    if is_admin(user):
        return True
    return await check_template_staff_access(db, template, user)


async def check_form_permission(
    db: AsyncSession,
    form: Form,
    user: User,
    level: str,
) -> FormPermissionResult:
    """Return the access *user* has to *form* at *level* ("view" or "manage").

    View grants access to: the submitter, the current holder, anyone named
    reported_by_user_id/handed_to_user_id on any log entry for this form
    (the chain of custody), that net's NCS/logger (when net_id is set), and
    global admins.

    Manage grants access to: the submitter or the net's NCS, but only while
    the form is still a draft (no log entries). Once any log entry exists,
    manage always resolves to APPEND_ONLY -- not DENIED -- so the caller can
    return 409 rather than a plain 403; corrections are made by appending to
    the chain, never by rewriting a message already passed on the air.

    See TRAFFIC-HANDLING-DESIGN.md D3.
    """
    if level not in ("view", "manage"):
        raise ValueError(f"Unknown permission level: {level!r}")

    entries_result = await db.execute(
        select(TrafficLogEntry).where(TrafficLogEntry.form_id == form.id)
    )
    entries = entries_result.scalars().all()

    net = None
    if form.net_id:
        net_result = await db.execute(select(Net).where(Net.id == form.net_id))
        net = net_result.scalar_one_or_none()

    if level == "manage":
        if entries:
            return FormPermissionResult.APPEND_ONLY
        if form.created_by_id == user.id or is_admin(user):
            return FormPermissionResult.GRANTED
        if net and await check_net_permission(db, net, user, required_roles=["NCS"]):
            return FormPermissionResult.GRANTED
        return FormPermissionResult.DENIED

    # level == "view"
    if form.created_by_id == user.id or is_admin(user):
        return FormPermissionResult.GRANTED
    if form.held_by_user_id == user.id:
        return FormPermissionResult.GRANTED
    if any(e.reported_by_user_id == user.id or e.handed_to_user_id == user.id for e in entries):
        return FormPermissionResult.GRANTED
    if net and await check_net_permission(db, net, user, required_roles=["NCS", "LOGGER"]):
        return FormPermissionResult.GRANTED
    return FormPermissionResult.DENIED
