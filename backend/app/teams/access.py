"""Who may do what on a team. The only place that decides it.

Same shape as app/permissions.py: load_team_access() gathers what the rules
need about one user and one team into a TeamAccess, and each action has a
pure may_* rule over it. Endpoints call the rule; responses send the same
answers to the app (TeamActions), which gates each button on them. Never
gate a team button on anything else, and never decide access from a title
(TeamAppointment confers nothing) or from a team id the browser sent
without loading the team.

What a person can be on a team (TEAM-MANAGEMENT-NOTES.md 5.2, 5.22, 7, 8):
- a signed-out visitor or a signed-in stranger: the public page of a
  discoverable team, nothing else;
- an applicant: their own application;
- a membership in a teammate stage (trainee, active, reserve): the
  members' view and the directory. Interested, external and historical
  memberships grant nothing, and neither do their grants (lifecycle
  suppression, 5.8);
- roster staff: a team administrator (whole team), or a roster manager
  over the whole team or over units. A unit grant covers its descendants
  only when include_descendants is set;
- section leadership: a team administrator or whole-team roster manager of
  a section team this team has an active link to. They read the share the
  team's settings allow (section_share.*), never the team's records;
- a site administrator in admin mode: read-only support access, every read
  logged in the site activity log (decision 2, 2026-12-08). Admin mode never
  grants a write on a team.
- a library editor (grant library_editor, whole team): changes the team's
  library (5.18) and reads its staff and draft items. It confers nothing
  else: a library editor is not roster staff.
- an equipment manager (grant equipment_manager, whole team): adds and
  changes the team's equipment register (TEAM-ASSETS-CUSTODY.md 5.13) and
  reads it in full. It confers nothing else: no roster access.
"""
from dataclasses import dataclass, replace
from typing import Dict, FrozenSet, Iterable, Optional, Set

from sqlalchemy import and_, false, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.permissions import is_admin
from app.teams.constants import (
    GRANT_EQUIPMENT_MANAGER, GRANT_LIBRARY_EDITOR, GRANT_ROSTER_MANAGER, GRANT_TEAM_ADMIN, TEAMMATE_STAGES,
)


@dataclass(frozen=True)
class TeamAccess:
    """What the rules need to know about one user and one team."""
    team_id: int
    discoverable: bool
    archived: bool
    is_section_team: bool
    signed_in: bool
    user_id: Optional[int] = None
    membership_id: Optional[int] = None
    stage: Optional[str] = None
    is_team_admin: bool = False
    roster_whole_team: bool = False
    # Units a unit-scoped roster grant covers, descendants already expanded
    # where the grant asked for them.
    roster_units: FrozenSet[int] = frozenset()
    is_section_leader: bool = False
    is_support_admin: bool = False
    tablet_search: bool = True  # sign-in tablets find people by name
    # Whole-team library_editor grant. Deliberately not part of is_roster_staff.
    is_library_editor: bool = False
    # Whole-team equipment_manager grant. Also not part of is_roster_staff.
    is_equipment_manager: bool = False
    tag_board_who_may_open: str = "members"
    tag_board_en_route: bool = True
    tag_board_check_minutes: int = 0
    team_timezone: str = "UTC"

    @property
    def is_teammate(self) -> bool:
        return self.stage in TEAMMATE_STAGES

    @property
    def is_roster_staff(self) -> bool:
        return self.is_team_admin or self.roster_whole_team or bool(self.roster_units)


# =============================================================================
# TEAM-LEVEL RULES
# =============================================================================

def may_see_public_page(a: TeamAccess) -> bool:
    """The team's public page: name, description, region, programs, public
    nets, and Apply. Hidden teams show nothing to outsiders (decision 3)."""
    return (a.discoverable and not a.archived) or may_see_members_view(a) or a.is_section_leader


def may_see_members_view(a: TeamAccess) -> bool:
    """The members' home page: stats, Needs attention, upcoming."""
    return a.is_teammate or a.is_roster_staff or a.is_support_admin


def may_see_directory(a: TeamAccess) -> bool:
    """The teammate directory (roster page for a member). Teammates always
    know who their teammates are; nobody outside the team does (Brad, 2026-12-23)."""
    return a.is_teammate or a.is_roster_staff or a.is_support_admin


def may_see_full_roster(a: TeamAccess) -> bool:
    """Every record, every stage, with staff columns. A unit-scoped manager
    sees the whole list (they need to find people) but edits only in scope
    (may_manage_member)."""
    return a.is_roster_staff or a.is_support_admin


def may_edit_team(a: TeamAccess) -> bool:
    """Name, description, programs, discovery, archive and restore."""
    return a.is_team_admin


def may_delete_team(a: TeamAccess) -> bool:
    """Set the team to be deleted, archived or not. Restoring it is may_edit_team."""
    return a.is_team_admin


def may_link_activity(a: TeamAccess) -> bool:
    """Count a net or schedule toward this team, or remove it from the team's list."""
    return a.is_team_admin and not a.archived


def may_change_settings(a: TeamAccess) -> bool:
    """The policy register. Each entry names the grant that may change it;
    in M1 every entry is the team administrator's."""
    return a.is_team_admin and not a.archived


def may_see_getting_started(a: TeamAccess) -> bool:
    """The Getting started checklist on the team home: the team's
    administrator, until the team is archived. The same people as
    may_manage_grants; the frontend gates it on that action."""
    return a.is_team_admin and not a.archived


def may_see_setup(a: TeamAccess) -> bool:
    """The Setup page: the people who may change what it sets. An archived
    team's administrator reads it."""
    return a.is_team_admin


def may_change_setup(a: TeamAccess) -> bool:
    """Mark a step or put Setup away. What a step saves goes through that
    record's own rule."""
    return may_change_settings(a)


def may_see_decisions(a: TeamAccess) -> bool:
    """The decision log and the hints beside it: team staff. Nobody may
    change an entry."""
    return a.is_roster_staff or a.is_support_admin


def may_manage_units(a: TeamAccess) -> bool:
    return a.is_team_admin and not a.archived


def may_manage_grants(a: TeamAccess) -> bool:
    """Give or take a grant (7: "Grant permissions / change privacy")."""
    return a.is_team_admin and not a.archived


# ---------- A new administrator, when the team's own can't act ----------
# (app/teams/admin_requests.py; Brad, 2026-12-23.) The one thing a site
# administrator may change on a team, and it only ever adds.

def may_see_admin_request(a: TeamAccess) -> bool:
    return a.is_teammate or a.is_support_admin


def may_request_admin(a: TeamAccess) -> bool:
    """An administrator gives the permission instead of asking for it."""
    return a.is_teammate and not a.is_team_admin and not a.archived


def may_decide_admin_request(a: TeamAccess) -> bool:
    """Approve or decline. A site administrator also waits for the team's own
    (admin_requests.py::waits_until), unless they say why it can't wait."""
    return (a.is_team_admin or a.is_support_admin) and not a.archived


def may_see_grants(a: TeamAccess) -> bool:
    """Managers see live grants. Admin mode can inspect them for support."""
    return may_manage_grants(a) or a.is_support_admin


def may_change_setting(a: TeamAccess, entry) -> bool:
    """The register gives every M1 setting to a team administrator."""
    return may_change_settings(a) and entry.changed_by == GRANT_TEAM_ADMIN


STAGE_NEEDS_ADMIN = ("Only a team administrator can change this status, because this person has permissions on the "
                     "team.")


def may_change_stage(a: TeamAccess, old_stage: Optional[str], new_stage: str, has_live_grant: bool) -> bool:
    """Move a record the caller already manages to new_stage. A grant works
    only at a teammate stage (5.8), so crossing that line on a record holding
    a live one takes the grant away or gives it back: that needs
    may_manage_grants. old_stage None: a record with no account yet, where the
    grant works for nobody until one is linked."""
    crosses = (old_stage in TEAMMATE_STAGES) != (new_stage in TEAMMATE_STAGES)
    return not (crosses and has_live_grant) or may_manage_grants(a)


def may_select_section_target(a: TeamAccess) -> bool:
    """A new link may name a discoverable section or the caller's own section."""
    return a.is_section_team and not a.archived and (a.discoverable or a.is_teammate)


def may_see_section_links(a: TeamAccess) -> bool:
    return a.is_section_team and (may_answer_section_link(a) or may_see_members_view(a))


def may_see_section_link(a: TeamAccess, link_status: str, may_open: bool) -> bool:
    """One row of a section's links. Whoever answers them, and support access,
    see every open one. Any other member of the section sees only an accepted
    link to a team they may open: a pending request, or a hidden team, is not
    named to them."""
    return may_answer_section_link(a) or a.is_support_admin or (link_status == "active" and may_open)


def may_review_applications(a: TeamAccess) -> bool:
    """Applications aren't in a unit yet, so a unit-scoped manager can't."""
    return (a.is_team_admin or a.roster_whole_team) and not a.archived


def may_see_applications(a: TeamAccess) -> bool:
    """Reviewers and support administrators can read applications."""
    return may_review_applications(a) or a.is_support_admin


def may_create_member_record(a: TeamAccess) -> bool:
    """Add someone by hand (a record with no account, 5.3). A unit-scoped
    manager may, and must place the record in a unit they cover."""
    return a.is_roster_staff and not a.archived


def invite_email_matches(invite, account_addresses) -> bool:
    """Account ownership of the invited address is the only direct proof for this record (5.3)."""
    return invite.email in account_addresses


def record_link_problem(member) -> str | None:
    """Only an unlinked, current roster record can be invited or claimed (5.3)."""
    if member.user_id is not None:
        return "This record is already linked to an account."
    if member.stage == "historical":
        return "This record is for a former member."
    return None


def claim_refusal(team, member, existing_membership_id) -> str | None:
    """A record claim cannot merge memberships or reactivate an archived team (5.3)."""
    problem = record_link_problem(member)
    if problem:
        return problem
    if existing_membership_id is not None:
        return "Your account is already on this team's roster. Ask a team lead to combine the two records."
    if team.archived_at is not None:
        return "This team is archived."
    return None


def may_import(a: TeamAccess) -> bool:
    """Import a roster file, review it, commit it and reverse it (5.11). An
    import can touch any record, so it takes whole-team roster staff: a
    team administrator or a whole-team roster manager. Support access never
    imports, and only reads the list of imports (routers/teams_imports.py)."""
    return (a.is_team_admin or a.roster_whole_team) and not a.archived


def may_import_kind(a: TeamAccess, kind: str) -> bool:
    """Personal equipment belongs to the roster. Team equipment and radio plans
    have their own editors."""
    if kind in ("assets", "sweeps"):
        return may_edit_equipment(a)
    if kind == "radio_plans":
        return may_edit_radio_plans(a)
    if kind == "past_activities":
        return may_import_past_activities(a)
    return may_import(a)


def may_import_any(a: TeamAccess) -> bool:
    return may_import(a) or may_edit_equipment(a) or may_edit_radio_plans(a)


def may_list_imports(a: TeamAccess, kind: str | None = None) -> bool:
    """Support sees summaries only. Managers see the kinds they can open."""
    return a.is_support_admin or (may_import_any(a) if kind is None else may_import_kind(a, kind))


def may_review_appointment(a: TeamAccess) -> bool:
    """Approve or decline a title a roster import added (5.11: imported staff
    appointments are "pending authorized review"; M2: "verify that imported
    titles cannot ... bypass appointment review"). Team administrators only:
    importing is also a whole-team roster manager's, so review takes the tier
    above it. A hand-added title needs no review: staff add it in person."""
    return a.is_team_admin and not a.archived


def may_review_claims(a: TeamAccess) -> bool:
    """A claim already has a record, so a manager can review it within their unit scope (5.3, 8)."""
    return a.is_roster_staff and not a.archived


def may_see_history(a: TeamAccess) -> bool:
    return a.is_team_admin or a.is_support_admin


def may_see_history_titles(a: TeamAccess) -> bool:
    """What library items and radio plans are called, in the history: the
    team's administrator, not support access."""
    return a.is_team_admin


def may_export_directory(a: TeamAccess) -> bool:
    return may_see_directory(a) and not a.is_support_admin


def may_export_staff_roster(a: TeamAccess) -> bool:
    return a.is_roster_staff and not a.is_support_admin


def may_see_team_hours(a: TeamAccess) -> bool:
    """Everyone's hours (teams/hours.py). The people who may export the staff
    roster, so not a support session: the list of who has no departure time
    is live presence, which support access never sees (8)."""
    return may_export_staff_roster(a)


def may_see_hours(a: TeamAccess) -> bool:
    """The hours page at all. A teammate reads their own row and the team totals."""
    return may_see_team_hours(a) or a.is_teammate


def may_log_time(a: TeamAccess) -> bool:
    """Add time of their own to the hours. It counts at once (Brad, 2026-12-23)."""
    return a.is_teammate and not a.archived


def may_change_time_entry(a: TeamAccess, t: "MemberTarget") -> bool:
    """Correct or remove it: the person themselves, or staff over their record."""
    return (may_log_time(a) and a.membership_id == t.membership_id) or may_manage_member(a, t)


def may_see_monthly_report(a: TeamAccess) -> bool:
    """The monthly report (teams/monthly_report.py). It names who was where and
    whose time is missing, so the people who see everyone's hours."""
    return may_see_team_hours(a)


def may_edit_monthly_report(a: TeamAccess) -> bool:
    """Change a figure, its text or where an activity is counted. A team
    administrator or whole-team roster manager: the report covers the whole
    team, so a roster manager over units reads it only."""
    return may_see_monthly_report(a) and (a.is_team_admin or a.roster_whole_team) and not a.archived


def may_submit_monthly_report(a: TeamAccess) -> bool:
    """Mark a month as submitted, or reopen it."""
    return may_edit_monthly_report(a)


def may_see_cert_report(a: TeamAccess) -> bool:
    """Maine's annual CERT report (teams/cert_report.py), read and downloaded.
    It holds every current member's address, so a team administrator or a
    whole-team roster manager: not a roster manager over units, and never a
    support session. An archived team's can still be read. Which teams have the
    report at all is cert_report.applies."""
    return (a.is_team_admin or a.roster_whole_team) and not a.is_support_admin


def may_link_section(a: TeamAccess) -> bool:
    """Ask a section team to accept this team, or end the link."""
    return a.is_team_admin and not a.archived and not a.is_section_team


def may_answer_section_link(section: TeamAccess) -> bool:
    """Accept, decline or end a link, on the section team's side."""
    return section.is_section_team and section.is_team_admin and not section.archived


def may_see_county_sheet(a: TeamAccess) -> bool:
    """A team's county information sheet (5.23): its administrators and
    whole-team roster managers, and the linked section's leadership while the
    team shares it (routers/teams_county_sheets.py)."""
    return not a.is_section_team and (may_see_section_share(a) or a.roster_whole_team)


def may_manage_county_sheet(a: TeamAccess) -> bool:
    return a.is_team_admin and not a.archived and not a.is_section_team


def may_see_counties(a: TeamAccess) -> bool:
    """A section's directory: the same people a county team's link shares with."""
    return a.is_section_team and (a.is_team_admin or a.roster_whole_team or a.is_support_admin)


def may_manage_counties(a: TeamAccess) -> bool:
    return a.is_section_team and not a.archived and (a.is_team_admin or a.roster_whole_team)


def may_see_section_calendar(a: TeamAccess) -> bool:
    """The section's own teammates and leadership."""
    return a.is_section_team and not a.archived and (a.is_teammate or a.is_roster_staff)


def may_manage_section_calendar_feed(a: TeamAccess) -> bool:
    return may_manage_counties(a)


async def may_share_planned_on_section_calendar(db: AsyncSession, a: TeamAccess) -> bool:
    from app.models import Team, TeamSectionLink

    if a.archived:
        return False
    if a.is_section_team:
        return True
    return bool(await db.scalar(select(TeamSectionLink.id)
        .join(Team, Team.id == TeamSectionLink.section_team_id)
        .where(TeamSectionLink.team_id == a.team_id, TeamSectionLink.status == "active",
               Team.kind == "section", Team.archived_at.is_(None)).limit(1)))


def may_see_section_report(a: TeamAccess) -> bool:
    """A section's monthly report (teams/section_report.py): the people who read
    its counties. A county team's part also needs that team's own share."""
    return may_see_counties(a)


def may_edit_section_report(a: TeamAccess) -> bool:
    """Type a county's figures or the section's own lines, and mark the month submitted."""
    return may_manage_counties(a)


def may_see_section_meeting_attendance(a: TeamAccess) -> bool:
    return may_see_counties(a)


def may_see_section_capabilities(a: TeamAccess) -> bool:
    """Read or download the section's summary of county radio capabilities."""
    return may_see_counties(a)


def may_manage_section_meeting_attendance(a: TeamAccess) -> bool:
    return may_manage_counties(a)


async def section_share_access(db, teams, user, *, support):
    """Load the two grants behind may_see_section_share for a batch of teams."""
    from app.models import TeamGrant, TeamMembership, TeamSectionLink

    rows = await db.execute(select(TeamMembership.team_id).join(
        TeamGrant, TeamGrant.membership_id == TeamMembership.id).where(
        TeamMembership.team_id.in_(teams), TeamMembership.user_id == user.id,
        TeamMembership.stage.in_(TEAMMATE_STAGES), TeamGrant.kind == GRANT_TEAM_ADMIN,
        TeamGrant.unit_id.is_(None), TeamGrant.revoked_at.is_(None)))
    admins = set(rows.scalars())
    led = set(await db.scalars(_led_team_ids(user.id).where(TeamSectionLink.team_id.in_(teams))))
    return {team.id: TeamAccess(team.id, team.discoverable, team.archived_at is not None,
                               team.kind == "section", True, is_team_admin=team.id in admins,
                               is_section_leader=team.id in led, is_support_admin=support)
            for team in teams.values()}


# ---------- The printed binder (app/teams/binder.py) ----------
# A binder holds only what its reader may already read: every part comes from
# that record's own endpoint under its own rule.

def may_see_binder(a: TeamAccess) -> bool:
    return may_see_members_view(a)


def may_print_binder(a: TeamAccess) -> bool:
    """A teammate. Support access reads the page and prints nothing: paper
    can't be taken back."""
    return a.is_teammate


def may_change_binder(a: TeamAccess) -> bool:
    """Choose what goes in the team's binder."""
    return may_edit_library(a)


def reads_more_than_a_teammate(a: TeamAccess) -> bool:
    return a.is_roster_staff or a.is_library_editor or a.is_equipment_manager or a.is_support_admin


def as_teammate(a: TeamAccess) -> TeamAccess:
    """The access of a teammate with no grants and no record of their own, for
    a binder made to hand out. It only takes away. The ids are -1, which no
    row has: None would match a member who has no account."""
    return replace(a, user_id=-1, membership_id=-1, is_team_admin=False, roster_whole_team=False, roster_units=frozenset(),
                   is_section_leader=False, is_support_admin=False, is_library_editor=False, is_equipment_manager=False)


def may_see_section_share(a: TeamAccess) -> bool:
    """What linked section leadership read (5.22), until the team is archived:
    the section's own pages leave an archived team out too. The team's own
    administrator may preview it."""
    return (a.is_section_leader and not a.archived) or a.is_team_admin or a.is_support_admin


def may_apply(a: TeamAccess, existing_stage: Optional[str]) -> bool:
    """Apply to join. Needs an account, a discoverable team, and no
    membership already, other than having attended once as an external
    participant (5.8)."""
    if not a.signed_in or a.archived or not a.discoverable:
        return False
    return existing_stage is None or existing_stage == "external"


def may_use_own_application(a: TeamAccess, application) -> bool:
    """An account may read and withdraw its own application."""
    return a.signed_in and application.user_id == a.user_id


def team_actions(a: TeamAccess, existing_stage: Optional[str]) -> Dict[str, bool]:
    """The same rules the endpoints use, keyed as TeamActions sends them."""
    return {
        "see_members_view": may_see_members_view(a),
        "see_directory": may_see_directory(a),
        "see_full_roster": may_see_full_roster(a),
        "edit_team": may_edit_team(a),
        "change_settings": may_change_settings(a),
        "manage_units": may_manage_units(a),
        "manage_grants": may_manage_grants(a),
        "review_applications": may_review_applications(a),
        "create_member_record": may_create_member_record(a),
        "see_history": may_see_history(a),
        "export_directory": may_export_directory(a),
        "export_staff_roster": may_export_staff_roster(a),
        "link_section": may_link_section(a),
        "answer_section_link": may_answer_section_link(a),
        "see_section_share": may_see_section_share(a),
        "see_county_sheet": may_see_county_sheet(a),
        "see_counties": may_see_counties(a),
        "apply": may_apply(a, existing_stage),
    }


# =============================================================================
# LIBRARY (TEAM-ACTIVATION-CALLOUTS.md 5.18)
# =============================================================================
# An item is read only by the audience its visibility names, and a file's
# bytes only by someone who may read its item. Shared references are public
# documents: anyone reads them, and only a site admin in admin mode changes them.

def may_manage_library_references(user) -> bool:
    """Add, change or retire a shared reference: a site admin in admin mode."""
    return user is not None and is_admin(user)


def may_edit_library(a: TeamAccess) -> bool:
    """Add, change, replace the file of, or remove a team library item. A
    team administrator or library editor on a team that is not archived.
    Support access never edits; grants count only at teammate stages."""
    return (a.is_team_admin or a.is_library_editor) and not a.archived


def _library_staff(a: TeamAccess) -> bool:
    return a.is_team_admin or a.is_roster_staff or a.is_library_editor


def may_read_library_item(a: TeamAccess, item) -> bool:
    """public: whoever may see the team's public page. members: teammates
    and staff. staff: team administrators, roster managers and library
    editors. A draft: team administrators and library editors. A support admin
    reads like a teammate (members and public items, never drafts or staff
    items); the router logs that read."""
    if item.status == "draft":
        # Editors, and still the team's administrators and library editors
        # once it is archived: archiving makes the library read-only, it does
        # not hide the team's own drafts from them.
        return may_see_library_drafts(a)
    if item.visibility == "public":
        return may_see_public_page(a)
    if item.visibility == "members":
        return a.is_teammate or _library_staff(a) or a.is_support_admin
    if item.visibility == "staff":
        return _library_staff(a)
    return False  # an unknown visibility reads as hidden


def may_see_library_drafts(a: TeamAccess) -> bool:
    """The draft waiting beside a page or file in force, that there is one,
    and its file: the readers of a draft item, archived team included. Nobody
    else is told, not even roster staff."""
    return a.is_team_admin or a.is_library_editor


def may_read_library_file(a: TeamAccess, item, file, *, is_draft=False) -> bool:
    """The current file: anyone who may read the item. The draft waiting to
    replace it (is_draft), and a replaced file (the file history): only
    library editors."""
    if not may_read_library_item(a, item):
        return False
    return file.is_current or (may_see_library_drafts(a) if is_draft else may_edit_library(a))


def may_see_library_history(a: TeamAccess) -> bool:
    """Earlier page bodies and replaced files."""
    return may_edit_library(a)


def may_see_library_people(a: TeamAccess) -> bool:
    """An item's owner and deputy name team members, so they are shown only
    to someone who may see the team's directory: a public item never
    discloses who is on the roster."""
    return may_see_directory(a)


def may_see_library_approval(a: TeamAccess) -> bool:
    """Who approved a version, as typed: the team's own readers. It may name
    a person, so a public item leaves it out for a visitor."""
    return may_see_members_view(a)


# ---------- Read and understood (app/teams/library_versions.py) ----------
# A member confirms the version in force and sees only their own answer. Staff
# who may read the item see how many have and haven't, and who, when they may
# see the directory. Staff record it for a member with no account; a member
# with one confirms it themselves. It is not training and gates nothing.

def library_item_asks(item) -> bool:
    """Whether teammates are being asked: switched on, in force, and open to
    every member. A staff item asks nobody, since most could not open it."""
    return (bool(item.confirm_requested) and item.kind in ("page", "file") and item.status == "adopted"
            and item.visibility != "staff")


def may_confirm_library_item(a: TeamAccess, item) -> bool:
    return (library_item_asks(item) and a.is_teammate and a.membership_id is not None and not a.archived
            and may_read_library_item(a, item))


def may_see_library_confirmations(a: TeamAccess, item) -> bool:
    return library_item_asks(item) and _library_staff(a) and may_read_library_item(a, item)


def may_record_library_confirmation(a: TeamAccess, item, t: "MemberTarget", has_account: bool) -> bool:
    return (may_see_library_confirmations(a, item) and may_see_library_people(a) and not has_account
            and t.stage in TEAMMATE_STAGES and (may_edit_library(a) or may_manage_member(a, t)))


def may_remove_library_item(a, linked):
    # A library edit cannot implicitly unlink a guide from an equipment record.
    return may_edit_library(a) and not linked


def library_item_actions(a: TeamAccess, item, *, linked=False) -> Dict[str, bool]:
    """The buttons for one item, from the same rules the endpoints use."""
    edit = may_edit_library(a)
    return {
        "edit": edit,
        "delete": may_remove_library_item(a, linked),
        "replace_file": edit and item.kind == "file",
        "see_history": may_see_library_history(a) and item.kind in ("file", "page"),
        "confirm": may_confirm_library_item(a, item),
        "see_confirmations": may_see_library_confirmations(a, item),
    }


def may_adopt_library_item(a: TeamAccess, item, has_draft: bool) -> bool:
    """Put a draft in force: the one beside a page or file, or an item never adopted."""
    return may_edit_library(a) and item.kind in ("page", "file") and (has_draft or item.status == "draft")


def note_library_support_read(db: AsyncSession, a: TeamAccess, user, team, items, what: str) -> bool:
    """Log a support admin's read when any item read was readable only
    through admin mode (a members item on a team they are not on)."""
    items = list(items)
    return note_support_read(db, a, user, team, what,
                             rule=lambda x: all(may_read_library_item(x, item) for item in items))


# =============================================================================
# OPEN ACTIONS AND HANDING OVER (5.18; app/teams/open_actions.py, handover.py)
# =============================================================================
# The team's list of what needs doing. It fits the tiers already here:
#
#   read      the members' view: teammates, and a site admin in admin mode
#             (logged). Never section leadership, an applicant, a former,
#             interested or external member, or a visitor.
#   change    team administrators, whole-team roster managers and library
#             editors, until the team is archived. A roster manager over units
#             reads only, since an action belongs to the whole team.
#   close     the same people, and whoever has the action.
#   links     named only to a viewer who may read what is linked, by that
#             record's own rule. An action never opens a draft or a callout.
#   holder    named to directory viewers, and to the holder.
#
# Handing over is the team administrator's. It moves library items and open
# actions, and never a permission, an activity or equipment.

def may_see_open_actions(a: TeamAccess) -> bool:
    return may_see_members_view(a)


def may_manage_open_actions(a: TeamAccess) -> bool:
    return (a.is_team_admin or a.roster_whole_team or a.is_library_editor) and not a.archived


def may_close_open_action(a: TeamAccess, action) -> bool:
    if action.closed_at is not None or a.archived:
        return False
    return may_manage_open_actions(a) or has_open_action(a, action)


def has_open_action(a: TeamAccess, action) -> bool:
    return a.is_teammate and a.membership_id is not None and action.holder_membership_id == a.membership_id


def may_see_action_holder(a: TeamAccess, action) -> bool:
    return may_see_directory(a) or has_open_action(a, action)


def attention_open_actions(a: TeamAccess) -> bool:
    """The count of overdue actions, whoever has them, for team administrators."""
    return a.is_team_admin and not a.archived


def attention_own_open_action(a: TeamAccess, action) -> bool:
    return has_open_action(a, action) and not a.archived


def may_hand_over(a: TeamAccess) -> bool:
    """See everything a member holds, and move their library items and open
    actions to a teammate."""
    return a.is_team_admin and not a.archived


# =============================================================================
# RADIO PLANS (TEAM-ACTIVATION-CALLOUTS.md 5.14, M3B; app/teams/radio_plans.py)
# =============================================================================
# The library's tiers, since a plan is a document the team drafts and adopts:
#
#   adopted      every teammate, and a site admin in admin mode (logged).
#                Never section leadership, an applicant, a former, interested
#                or external member, another team, a stranger or a signed-out
#                visitor: they are not told whether a plan exists.
#   drafts and   team staff, as for a staff library item (administrators,
#   earlier      roster staff, library editors). Never support access.
#   versions
#   changes      team administrators and library editors, until the team is
#                archived. Support access never writes.
#   net form     teammates only, in the frequency list of a net or schedule
#                linked to the team. Not support access: the list is a
#                suggestion to someone who may use the plan.

def may_see_radio_plans(a: TeamAccess) -> bool:
    """Adopted plans and their cards. Equal to the members' view."""
    return may_see_members_view(a)


def may_see_radio_plan_drafts(a: TeamAccess) -> bool:
    """Drafts, earlier versions and archived plans."""
    return _library_staff(a)


def may_read_radio_plan(a: TeamAccess, plan) -> bool:
    """One plan (radio_plans.Plan): a teammate reads it while a version is
    adopted and it is not archived."""
    return may_see_radio_plans(a) and (
        may_see_radio_plan_drafts(a) or (plan.adopted is not None and plan.row.archived_at is None))


def may_edit_radio_plans(a: TeamAccess) -> bool:
    """Write, adopt and discard a draft; archive and restore a plan."""
    return may_edit_library(a)


def may_use_radio_plan_channels(a: TeamAccess) -> bool:
    """See the adopted plans' channels first in a net's frequency list."""
    return a.is_teammate and not a.archived


# =============================================================================
# CALLOUTS (TEAM-ACTIVATION-CALLOUTS.md 5.14, 5.15; app/teams/callouts.py)
# =============================================================================
# Reached, answered, available, assigned, present and authorized are separate
# facts, and none of these rules reads one to decide another. Nothing here is
# deployment authority, and running a callout opens no contact details.
#
#   staff     team administrators and roster managers read every callout:
#             who it went to, the attempts and the answers.
#   change    open, revise, close, add people, link, record the request: a
#             team administrator or whole-team roster manager; a roster manager
#             over units while everyone on the callout is in their units.
#   record    an attempt or an answer for someone: staff over that person.
#   a member  the callouts that name them, and their own answers only. They
#             answer for themselves while they are a teammate.
#   phones    whoever reads the record's CONTACT group.
#   notes     whoever reads the record's RESTRICTED group. A member reads the
#             notes they wrote themselves (callouts.py).
# Nobody else: not a site administrator in admin mode, section leadership, an
# applicant, a former, interested or external member, or a visitor.

def may_see_callouts(a: TeamAccess) -> bool:
    """Ask at all. A member then gets only the callouts that name them."""
    return a.is_teammate and a.user_id is not None and a.membership_id is not None


def may_read_every_callout(a: TeamAccess) -> bool:
    return may_see_callouts(a) and a.is_roster_staff


def may_open_callouts(a: TeamAccess) -> bool:
    return may_read_every_callout(a) and not a.archived


def may_call_whole_team(a: TeamAccess) -> bool:
    return may_open_callouts(a) and (a.is_team_admin or a.roster_whole_team)


def may_change_callout(a: TeamAccess, audience: Iterable["MemberTarget"]) -> bool:
    """audience: everyone the callout is, or would be, addressed to."""
    return may_open_callouts(a) and all(in_roster_scope(a, t) for t in audience)


def may_delete_announcement(a: TeamAccess, row) -> bool:
    return may_open_callouts(a) and (a.is_team_admin or (row.sent_by_id is not None and row.sent_by_id == a.user_id))


def may_text_callouts(a: TeamAccess, texting_enabled: bool) -> bool:
    """Also text the people on a callout: whoever may open one, while a site
    administrator has texting on for the team (teams/callout_texts.py)."""
    return texting_enabled and may_open_callouts(a)


def may_record_for_callout(a: TeamAccess, t: "MemberTarget") -> bool:
    # A county's leader too: the section keeps its own call list, and changes nothing on their record.
    return may_open_callouts(a) and in_roster_scope(a, t) and t.stage in TEAMMATE_STAGES


def may_address_county_leaders(a: TeamAccess) -> bool:
    """The leaders of every linked county at once (teams/county_leaders.py)."""
    return a.is_section_team and may_call_whole_team(a)


def may_answer_callout(a: TeamAccess, t: "MemberTarget") -> bool:
    return may_see_callouts(a) and not a.archived and is_self(a, t)


def may_see_callout_phones(a: TeamAccess, t: "MemberTarget") -> bool:
    return CONTACT in member_read_groups(a, t)


def may_see_callout_notes(a: TeamAccess, t: "MemberTarget") -> bool:
    return RESTRICTED in member_read_groups(a, t)


def may_record_activity_request(a: TeamAccess, board) -> bool:
    """Who asked for the team at a drill or activation: whoever runs it, open or closed,
    since a verbal request is often written down later. Read with the
    activity's people (may_see_tag_people)."""
    return board.kind in ("drill", "activation") and _answers_for_tag_board(a, board)


# =============================================================================
# EQUIPMENT (TEAM-ASSETS-CUSTODY.md 5.13, M3A-2)
# =============================================================================
# The register is for the team, never the public: a stranger, an applicant,
# an interested or historical member, and a signed-out visitor see nothing.
#
# Two levels of reading (decided 2026-12-10 for M3A-2):
# - full: team administrators, roster staff (whole team or units) and
#   equipment managers. Everything, including serial numbers, notes and the
#   holder note.
# - the register: every teammate (trainee, active, reserve), and a site
#   admin in admin mode (logged). What each item is, its owner, kit contents,
#   condition, status and where it is usually kept, so anyone on the team can
#   find the go-kit. Not serial numbers (hub section 8 classes them high
#   sensitivity), notes or the holder note (they can say where a member
#   lives or what is wrong with a site).
# The last known holder's name is sent only to someone who may see the
# team's directory, or who may edit the register (they choose the holder).

def may_see_equipment(a: TeamAccess) -> bool:
    """The register. Equal to the members' view: an equipment manager is
    always a teammate, since grants count only at teammate stages."""
    return may_see_members_view(a)


def may_see_equipment_details(a: TeamAccess) -> bool:
    """Serial numbers, notes and the holder note."""
    return a.is_team_admin or a.is_roster_staff or a.is_equipment_manager


def may_edit_equipment(a: TeamAccess) -> bool:
    """Add, change, retire and restore items. Team administrators and
    equipment managers on a team that is not archived. Roster staff read
    the register in full but do not change it; support access never writes."""
    return (a.is_team_admin or a.is_equipment_manager) and not a.archived


def may_see_equipment_holder(a: TeamAccess) -> bool:
    """The last known holder names a member, so only for someone who may see
    the directory or who records holders."""
    return may_see_directory(a) or may_edit_equipment(a)


def may_see_former_holder(a: TeamAccess) -> bool:
    """Name a holder who has left the team. The directory a teammate reads
    lists teammates only, so everyone else reads "With a member"; the people
    who read the full roster or recover the item see who it is."""
    return may_see_full_roster(a) or may_see_custody(a)


def may_name_equipment_member(a: TeamAccess, membership_id: int, stage: str) -> bool:
    """Name a member as who did maintenance work or ran a sweep. The record
    then shows that member's name, so the rule is who the writer may already
    see: equipment and roster staff anyone on the roster, anyone else
    themselves, or a teammate when they may see the directory."""
    if may_edit_equipment(a) or a.is_roster_staff or membership_id == a.membership_id:
        return True
    return stage in TEAMMATE_STAGES and may_see_directory(a)


# ---------- Custody: checkout, transfer, return, repair, missing (M3A-1) ----------
# Custodians (team administrators and equipment managers) record every
# event. Holding an item grants no authority over it (5.13 "Records,
# Permissions, and Privacy"): the holder may acknowledge the handoff and
# report a problem, and reads the terms of their own handoffs, nothing more.
# "Holder" is the member the item is assigned to, or for an item inside a
# kit the member holding the outermost kit, while they are a teammate.
#
#   the timeline        custodians and roster staff (who read the register in
#                       full); the holder, only the rows that name them, and
#                       never a note someone else wrote. A row that hands the
#                       item on to someone else says only when and to what kind
#                       of place: no names, terms or acknowledgment.
#   due, purpose, ack,  the same people: custodians and roster staff, and the
#   last confirmation   holder on their own item.
#   everything else     the register as before (may_see_equipment).
# A site administrator in admin mode reads the register as a teammate does,
# and no custody terms or timeline; support access never writes.

def is_equipment_holder(a: TeamAccess, holder_membership_id: Optional[int]) -> bool:
    return holder_membership_id is not None and a.membership_id == holder_membership_id and a.is_teammate


def may_record_custody(a: TeamAccess) -> bool:
    """Check out, transfer, return, send for repair, mark missing or found,
    correct, and record how someone acknowledged."""
    return may_edit_equipment(a)


def may_see_custody(a: TeamAccess) -> bool:
    """An item's whole custody timeline and its terms."""
    return may_see_equipment_details(a)


def may_see_custody_terms(a: TeamAccess, holder_membership_id: Optional[int]) -> bool:
    """Due or review date, purpose, acknowledgment and last confirmation."""
    return may_see_custody(a) or is_equipment_holder(a, holder_membership_id)


def may_read_custody_timeline(a: TeamAccess, holder_membership_id: Optional[int]) -> bool:
    """Open the timeline at all; the holder gets only their own rows."""
    return may_see_custody_terms(a, holder_membership_id)


def may_read_custody_row(a: TeamAccess, to_membership_id: Optional[int]) -> bool:
    """One timeline row in full (names, terms, acknowledgment): staff, or the
    member it hands the item to."""
    return may_see_custody(a) or (to_membership_id is not None and a.is_teammate
                                  and to_membership_id == a.membership_id)


def may_acknowledge_custody(a: TeamAccess, holder_membership_id: Optional[int]) -> bool:
    """"Acknowledge" in the app: the holder, on a team that is not archived."""
    return is_equipment_holder(a, holder_membership_id) and not a.archived


def may_report_equipment_problem(a: TeamAccess, holder_membership_id: Optional[int]) -> bool:
    """A note on the item's timeline: the holder or a custodian."""
    return may_acknowledge_custody(a, holder_membership_id) or may_record_custody(a)


def attention_equipment_custody(a: TeamAccess) -> bool:
    """Items past their due or review date, and items still assigned to
    someone who left the team: the custodians, who may act on them."""
    return may_record_custody(a)


def attention_own_equipment(a: TeamAccess, holder_membership_id: Optional[int]) -> bool:
    """"Acknowledge" and "overdue" on the viewer's own items."""
    return may_acknowledge_custody(a, holder_membership_id)


# =============================================================================
# OWNERS, ACQUISITION, DONATIONS AND DISPOSAL (TEAM-ASSETS-CUSTODY.md 5.13, M3A-6)
# =============================================================================
# Who owns an item is read with the register: the owner's name, and only the
# name and kind, go to everyone who may see the register (may_see_equipment).
# Everything else the package holds is for team administrators and equipment
# managers only (Brad, 2026-12-16): the acquisition and value fields, grant
# and insurance fields, the ownership history and its documents, donations,
# donors' names and addresses, acknowledgment letters, the nonprofit owner's
# EIN and address, and the two reports. Roster staff read the register in full
# (serial numbers) and are not in this list. A site administrator in admin
# mode reads the register as a teammate does and none of this, as with custody
# terms: a donor's address and an EIN are not support data. Nothing here is
# written by anyone but may_edit_equipment, and not while the team is archived.

def may_see_ownership_records(a: TeamAccess) -> bool:
    """Acquisition, value, insurance, grant fields, the ownership history and
    documents, donations and letters, the owners' nonprofit details, and the
    reports."""
    return a.is_team_admin or a.is_equipment_manager


def may_manage_ownership(a: TeamAccess) -> bool:
    """Add, change, archive and restore an owner; set an item's acquisition
    and value fields; record ownership events, documents and donations."""
    return may_edit_equipment(a)


def attention_ownership(a: TeamAccess) -> bool:
    """The Form 8282 and grant-inventory rows: the people who may act on them."""
    return may_manage_ownership(a)


def may_give_equipment_to_team(a: TeamAccess, t: "MemberTarget") -> bool:
    """"Give to the team" on a member's own equipment item: staff who register
    team equipment, or a teammate on their own record, in each case over a
    record whose equipment they may change. The team's own register is
    otherwise written by equipment staff only; this is the one way a member
    adds an item to it, and only from their own list. Someone interested,
    external or former keeps their own list but can't see the register, so
    they can't add to it."""
    if a.archived or not may_change_member_equipment(a, t):
        return False
    return may_edit_equipment(a) or (is_self(a, t) and a.is_teammate)


# =============================================================================
# SERVED AGENCIES (TEAM-ACTIVATION-CALLOUTS.md 5.14)
# =============================================================================
# The agencies a team works for and the people there (the county EMA
# director, a shelter manager). Those people are never on the roster: they
# count toward nothing a roster counts, get no member email, and are in no
# roster export (Brad, 2026-12-10).
#
#   the list     every teammate (a member at a shelter needs the shelter
#                manager's number), roster staff, and a site admin in admin
#                mode (logged). Never section leadership, whatever the
#                section share says; never an applicant, a former, interested
#                or external member, a stranger or a signed-out visitor.
#   activation   who there may activate the team, what the team may do and who
#                it answers to: with the list, so a member can tell a real
#                request from another. The team's own people who may accept a
#                request: only to someone who may see the directory. None of
#                it grants anything in the app.
#   notes and    agency and contact notes, the agreement and its review
#   agreement    date: team administrators and whole-team roster managers
#                (the people who keep the list), and a support admin reading
#                as support, as for a record's restricted fields.
#   changes      team administrators and whole-team roster managers, while
#                the team is not archived. An agency belongs to the whole
#                team, so a roster manager over units reads the list as a
#                teammate does and does not change it (as with imports and
#                applications). Support access never writes.

def may_see_agencies(a: TeamAccess) -> bool:
    """The agency list with phones and emails. Equal to the members' view."""
    return may_see_members_view(a)


def _agency_staff(a: TeamAccess) -> bool:
    return a.is_team_admin or a.roster_whole_team


def may_see_agency_notes(a: TeamAccess) -> bool:
    """Notes on agencies and contacts, and the agreement with its review date."""
    return _agency_staff(a) or a.is_support_admin


def may_manage_agencies(a: TeamAccess) -> bool:
    """Add, change, archive and restore an agency; add, change, remove and
    order its contacts."""
    return _agency_staff(a) and not a.archived


# =============================================================================
# NAMED LOCATIONS (TEAM-MANAGEMENT-NOTES.md 5.6; TEAM-ROSTER-DATA-POINTS.md 5)
# =============================================================================
# The places a team supports or works from: an EOC, a shelter, a point of
# distribution. A published list of possible shelters sends people to closed
# ones (Cumberland County EMA, 2026-10-21), so the list is never public and a
# member reads only what the team has chosen to staff.
#
#   the list     every teammate, roster staff, and a site admin in admin
#                mode (logged). Never section leadership, whatever the
#                section share says; never an applicant, a former, interested
#                or external member, a stranger, another team or a signed-out
#                visitor.
#   everything   every location (supported or not, archived on request) with
#                its address, coordinates, notes and details: anyone who holds
#                a grant on the team (administrator, roster manager over the
#                whole team or a unit, library editor, equipment manager), and
#                a support admin reading as support.
#   a member     only the supported locations, name, type and what works by
#                radio from them, since they may be sent there: never an
#                address, coordinates, notes or details, and never the name
#                of a location the team does not staff.
#   the section  nothing on this list. Its county sheet carries what works
#                by radio from a supported EOC, and only while the team shares
#                it (may_see_county_sheet, site_radio.py).
#   changes      team administrators, while the team is not archived. An
#                equipment manager picks a location on an item through the
#                equipment rules (may_edit_equipment) and changes nothing here.

def may_see_locations(a: TeamAccess) -> bool:
    """The location list, in the shape the viewer may read. Equal to the members' view."""
    return may_see_members_view(a)


def may_see_location_details(a: TeamAccess) -> bool:
    """Every location, and each one's address, coordinates, notes and details."""
    return (a.is_team_admin or a.is_roster_staff or a.is_library_editor or a.is_equipment_manager
            or a.is_support_admin)


def may_manage_locations(a: TeamAccess) -> bool:
    """Add, change, archive and restore a location, and import a site list."""
    return a.is_team_admin and not a.archived


# =============================================================================
# MEMBER RECORDS
# =============================================================================
# Field groups. A response includes a group only when member_read_groups
# returns it; the router builds the response from the groups, so a field is
# never sent by accident.
IDENTITY = "identity"        # name, callsigns, titles, unit number
ROSTER = "roster"            # stage, participation, deployment, units, last confirmed
CONTACT = "contact"          # email, phones, okay to text or call
ADDRESS = "address"          # address, town, county
SHARING = "sharing"          # the two sharing choices and who changed them
SKILLS = "skills"            # skills, other memberships
BACKGROUND = "background"    # background check step, dates and agency (never the form or a result)
RESTRICTED = "restricted"    # staff note, historical disposition; never on one's own record

INVITE = "invite"            # invite address and status, scoped roster staff only (8)

RECORD_GROUPS = frozenset({IDENTITY, ROSTER, CONTACT, ADDRESS, SHARING, SKILLS, BACKGROUND, RESTRICTED})
ALL_GROUPS = RECORD_GROUPS | {INVITE}
SELF_GROUPS = frozenset({IDENTITY, ROSTER, CONTACT, ADDRESS, SHARING, SKILLS, BACKGROUND})

# What a member may change on their own record at once (decision 4).
SELF_EDITABLE = frozenset({CONTACT, ADDRESS, SHARING, SKILLS, "deployment", "participation"})


@dataclass(frozen=True)
class MemberTarget:
    """The record being read or changed."""
    membership_id: int
    stage: str
    unit_ids: FrozenSet[int] = frozenset()
    is_leader: bool = False  # holds a current title (EC, AEC...)
    share_with_team: bool = False
    share_with_section: bool = False
    # Set on a record of ANOTHER team, a county's, that a section has addressed
    # (teams/county_leaders.py): all this section may read of it. None: the team's own.
    section_groups: Optional[FrozenSet[str]] = None


def in_roster_scope(a: TeamAccess, t: MemberTarget) -> bool:
    if a.is_team_admin or a.roster_whole_team:
        return True
    return bool(a.roster_units & t.unit_ids)


def may_manage_member(a: TeamAccess, t: MemberTarget) -> bool:
    """Staff edits to a record: stage, unit number, units, titles, the staff
    note, and the member's own fields when the member asks for help. A
    record in no unit is managed by whole-team staff only."""
    return t.section_groups is None and not a.archived and a.is_roster_staff and in_roster_scope(a, t)


def may_see_pending_titles(a: TeamAccess, t: MemberTarget) -> bool:
    """A title waiting for review is shown to roster staff over the record,
    and to nobody else (teammates, the section share, the member) until it is
    approved: it is not a title yet."""
    return a.is_roster_staff and in_roster_scope(a, t)


def may_see_change_request(a: TeamAccess, t: MemberTarget) -> bool:
    """A member, staff in scope, or a support administrator can read a request."""
    return may_manage_member(a, t) or a.is_support_admin or is_self(a, t)


def is_self(a: TeamAccess, t: MemberTarget) -> bool:
    return a.membership_id is not None and a.membership_id == t.membership_id


def member_read_groups(
    a: TeamAccess, t: MemberTarget, section_share: Optional[Dict[str, bool]] = None, *,
    as_section_share: bool = False,
) -> FrozenSet[str]:
    """Which field groups of record t this viewer may read. Empty means the
    record is not visible at all.

    section_share: the team's section_share.* settings, needed only for
    section leadership. For a share preview, use the section's field groups
    even when the viewer can read more in a different view.
    """
    # Before any rule about the viewer's own roster: this record isn't on it.
    if t.section_groups is not None:
        return t.section_groups if a.is_section_team and (a.is_team_admin or a.roster_whole_team) else frozenset()
    if as_section_share:
        return section_groups(t, section_share or {}) if may_see_section_share(a) else frozenset()
    # Nobody reads the restricted fields of their own record, whatever they hold
    # on the team: not a sole administrator, and not through support access.
    own = frozenset({RESTRICTED}) if is_self(a, t) else frozenset()
    if a.is_roster_staff and in_roster_scope(a, t):
        return ALL_GROUPS - own
    if a.is_support_admin:
        return RECORD_GROUPS - own
    # A unit-scoped manager whose own record sits outside their units still
    # reads it as its member does. Checked before the out-of-scope fallback
    # below, which is narrower than SELF_GROUPS.
    if is_self(a, t):
        return SELF_GROUPS
    if a.is_roster_staff:
        # Roster staff find every record, even where their grant cannot edit it.
        groups = {IDENTITY, ROSTER}
        if t.stage in TEAMMATE_STAGES and t.share_with_team:
            groups.add(CONTACT)
        return frozenset(groups)
    if a.is_teammate:
        return directory_groups(t)
    if a.is_section_leader and section_share is not None:
        return section_groups(t, section_share)
    return frozenset()


def directory_groups(t: MemberTarget) -> FrozenSet[str]:
    """A teammate's view: teammates only, contact details only with the
    member's consent."""
    if t.stage not in TEAMMATE_STAGES:
        return frozenset()
    return frozenset({IDENTITY, CONTACT}) if t.share_with_team else frozenset({IDENTITY})


def section_groups(t: MemberTarget, share: Dict[str, bool]) -> FrozenSet[str]:
    """Section leadership (5.22): names, callsigns and titles when the team
    shares its member list (leaders also when it shares leadership), and
    contact details only with the member's own consent."""
    if t.stage not in TEAMMATE_STAGES:
        return frozenset()
    listed = share.get("section_share.member_list") or (t.is_leader and share.get("section_share.leadership"))
    if not listed:
        return frozenset()
    return frozenset({IDENTITY, CONTACT}) if t.share_with_section else frozenset({IDENTITY})


def member_write_groups(a: TeamAccess, t: MemberTarget) -> FrozenSet[str]:
    """What this viewer may change on record t directly. A member's change
    to a reviewed field (stage, title, unit number) is a change request,
    not a write (may_request_change)."""
    if may_manage_member(a, t):
        groups = RECORD_GROUPS | SELF_EDITABLE
        return groups - {RESTRICTED} if is_self(a, t) else groups
    if is_self(a, t) and not a.archived:
        return SELF_EDITABLE
    return frozenset()


def may_write_staff_note(a: TeamAccess, t: MemberTarget) -> bool:
    """Staff over the record, never on their own: they can't read it there."""
    return RESTRICTED in member_write_groups(a, t)


def may_use_account_email(a: TeamAccess, t: MemberTarget) -> bool:
    """Show the team the member's sign-in address (email_mode "account"). Only
    the member chooses this; staff would learn the address by choosing it."""
    return is_self(a, t) and not a.archived


def may_request_change(a: TeamAccess, t: MemberTarget) -> bool:
    """Ask staff to change a reviewed field on one's own record."""
    return is_self(a, t) and not a.archived and t.stage != "historical"


def may_confirm_record(a: TeamAccess, t: MemberTarget) -> bool:
    """"Confirm still correct": the member ("Still correct" on their own
    record), or staff on the member's behalf. Editing a field is not a
    confirmation (5.11)."""
    return (is_self(a, t) and not a.archived) or may_manage_member(a, t)


# =============================================================================
# RECORD REVIEW AND NEEDS ATTENTION (5.1, 5.11)
# =============================================================================
# The Needs attention panel (routers/teams_attention.py) lists only what the
# viewer may act on. Each kind of row has its rule here; a support admin may
# act on nothing (admin mode never grants a write), so sees none.

def may_record_follow_up(a: TeamAccess, t: MemberTarget) -> bool:
    """Record a phone, paper or in-person follow-up on a record: roster
    staff over it. An outcome that confirms the record confirms it as them."""
    return may_manage_member(a, t)


def may_see_follow_ups(a: TeamAccess, t: MemberTarget) -> bool:
    """The follow-ups on a record and their notes are restricted: whoever
    reads the record's restricted fields (roster staff over it, and a
    support admin reading as support). Never the member."""
    return RESTRICTED in member_read_groups(a, t)


def may_see_review_reminders(a: TeamAccess, t: MemberTarget) -> bool:
    """When the record was last reminded: the member and roster staff over it."""
    return is_self(a, t) or may_manage_member(a, t) or a.is_support_admin


def attention_applications(a: TeamAccess) -> bool:
    """Applications waiting for a decision: whoever may decide them."""
    return may_review_applications(a)


def attention_change_request(a: TeamAccess, t: MemberTarget) -> bool:
    """A waiting change request: staff who may decide it (routers/teams_members.py::_decide_change)."""
    return may_manage_member(a, t)


def attention_claim(a: TeamAccess, t: MemberTarget) -> bool:
    """A held account link: staff who may decide it (routers/teams_claims.py::_review)."""
    return may_review_claims(a) and may_manage_member(a, t)


def attention_record_review(a: TeamAccess, t: MemberTarget) -> bool:
    """A record due or overdue for review, among roster staff's counts:
    staff over the record, who may follow it up."""
    return may_record_follow_up(a, t)


def attention_own_review(a: TeamAccess, t: MemberTarget) -> bool:
    """"Your team record is due for review": the member, who may confirm it."""
    return is_self(a, t) and may_confirm_record(a, t)


def attention_training(a: TeamAccess, t: MemberTarget) -> bool:
    """A member missing a required course or due to renew one: staff over
    the record, who may add and check their records."""
    return may_manage_training_records(a, t)


# =============================================================================
# BACKGROUND CHECK STEPS (app/teams/background_check.py)
# =============================================================================
# Staff over a record set any step through the BACKGROUND group (member_write_groups).
# The member's own change is narrower and is its own rule: "I sent the form".
# No step blocks a check-in, a deployment, a net role or a callout, so nothing
# here is read by any other access rule.

# The steps a member may mark submitted from: nobody has recorded that the
# form went to the agency. Never from "submitted" (already said), and from
# "approved" only when the check is due again (renewal_due below).
MEMBER_SUBMIT_FROM = frozenset({"unknown", "not_started", "sent"})


def may_mark_background_submitted(a: TeamAccess, t: MemberTarget, current: str, required: bool,
                                  renewal_due: bool = False) -> bool:
    """"I sent the form": the member, on their own record, while the team asks
    for a background check and the record is a teammate's, from a step in
    MEMBER_SUBMIT_FROM, or from "approved" once the renewal is due
    (renewal_due: background_check.need() says "renewal"). The only background
    change a member may make; never "approved". The caller passes the team's
    background_check.required."""
    return (required and is_self(a, t) and not a.archived and t.stage in TEAMMATE_STAGES
            and (current in MEMBER_SUBMIT_FROM or (current == "approved" and renewal_due)))


def may_read_own_texting(a: TeamAccess) -> bool:
    """A member's own sign-up for texts, and stopping it. No other viewer has
    it, a site administrator in admin mode included."""
    return a.membership_id is not None


def may_sign_up_for_texts(a: TeamAccess, texting_enabled: bool) -> bool:
    """Agree to texts and confirm the number: a teammate, for themselves, while
    a site administrator has texting on for the team (teams/texting.py)."""
    return texting_enabled and may_read_own_texting(a) and a.is_teammate and not a.archived


def attention_own_background(a: TeamAccess, t: MemberTarget) -> bool:
    """The member's own action item: a teammate on their own record."""
    return is_self(a, t) and not a.archived and t.stage in TEAMMATE_STAGES


def attention_background(a: TeamAccess, t: MemberTarget) -> bool:
    """A teammate whose background check is not done, among roster staff's
    counts: staff over the record, who may change its step. A unit manager
    counts only the records in their units."""
    return may_manage_member(a, t) and t.stage in TEAMMATE_STAGES


def attention_library_review(a: TeamAccess, item) -> bool:
    """A library item past or near its review date: library editors and team
    administrators, and the item's owner and deputy (by membership) while
    they are teammates who may read it. A superseded item needs no review."""
    if a.archived or item.status == "superseded":
        return False
    if may_edit_library(a):
        return True
    named = a.membership_id is not None and a.membership_id in (item.owner_membership_id, item.deputy_membership_id)
    return named and a.is_teammate and may_read_library_item(a, item)


# =============================================================================
# ISSUED ITEMS (TEAM-ROSTER-DATA-POINTS.md sections 2 to 4)
# =============================================================================
# What the team issued to a member (ID badge, uniform shirt, vest, helmet,
# door access, team kit). Mapped onto the record's own groups, so no new
# access path opens:
#
#   the items    roster staff over the record and a support admin (who read
#                RESTRICTED; the member page logs a support read), and the
#                member on their own record. Never teammates, staff outside
#                the record's units, section leadership or a section share.
#   the note     whoever reads RESTRICTED: never the member.
#   changes      roster staff over the record (may_manage_member). The
#                member does not record their own issue.

def may_see_issued_items(a: TeamAccess, t: MemberTarget) -> bool:
    return RESTRICTED in member_read_groups(a, t) or is_self(a, t)


def may_see_issued_item_notes(a: TeamAccess, t: MemberTarget) -> bool:
    return RESTRICTED in member_read_groups(a, t)


def may_manage_issued_items(a: TeamAccess, t: MemberTarget) -> bool:
    return may_manage_member(a, t)


# =============================================================================
# STATIONS, COMBINATIONS AND STATION TESTS (5.9, 5.10; app/teams/stations.py)
# =============================================================================
# Mapped onto the record's SKILLS group, so no new access path opens:
#
#   read         stations, their combinations, their tests and the tests'
#                notes: whoever reads SKILLS (the member on their own record,
#                roster staff over it, and a support administrator, whose
#                read is logged). Never teammates, staff outside the
#                record's units, section leadership or a section share.
#   stations     add, change and remove a station and its combinations:
#                whoever writes SKILLS (the member, roster staff over it).
#   tests        the member records their own (reported) and changes or
#                removes their own while still reported. Staff over the
#                record record tests as reviewed, change and remove any,
#                and mark reported ones reviewed, as training records are
#                checked (their own record included: 5.20 asks no second
#                reviewer of a team). Support access never writes.
#   search       the roster's station search: roster staff (and support,
#                logged), over the records whose SKILLS they read; the rest
#                are counted as not searched.

def may_see_stations(a: TeamAccess, t: MemberTarget) -> bool:
    return SKILLS in member_read_groups(a, t)


def may_change_stations(a: TeamAccess, t: MemberTarget) -> bool:
    return SKILLS in member_write_groups(a, t)


def may_review_station_tests(a: TeamAccess, t: MemberTarget) -> bool:
    """Staff over the record: tests they record are reviewed, and they mark
    a reported one reviewed."""
    return may_manage_member(a, t)


def may_record_station_test(a: TeamAccess, t: MemberTarget) -> bool:
    return may_change_stations(a, t)


def may_change_station_test(a: TeamAccess, t: MemberTarget, test) -> bool:
    """Change or remove one test: staff over the record, or the member on
    their own while it is still reported."""
    if may_review_station_tests(a, t):
        return True
    return may_change_stations(a, t) and test.status == "reported"


def may_search_stations(a: TeamAccess) -> bool:
    return may_see_full_roster(a)


# =============================================================================
# SAVED ROSTER VIEWS (roadmap M3-5; TM-04)
# =============================================================================
# A saved view is a team's own named roster question (a built-in view plus,
# optionally, a station search). It holds no member data, and each run is live
# and scoped by the runner's own access, so a view never widens what anyone
# sees.
#
#   list     whoever may use the station search: roster staff (the team's
#            administrator, a whole-team roster manager, a unit-scoped roster
#            manager) and a support administrator (logged). Never members,
#            teammates, section leadership or strangers.
#   save     roster staff, until the team is archived. Support never writes.
#   change   whoever saved it, or a team administrator (rename, change the
#            question, delete), while they are still roster staff. No approval.

def may_see_saved_views(a: TeamAccess) -> bool:
    return may_search_stations(a)


def may_save_view(a: TeamAccess) -> bool:
    return a.is_roster_staff and not a.archived


def may_change_saved_view(a: TeamAccess, created_by_id: Optional[int]) -> bool:
    return may_save_view(a) and (a.is_team_admin or (a.user_id is not None and a.user_id == created_by_id))


# =============================================================================
# MEMBER EQUIPMENT (5.9 "Personal Equipment"; app/teams/equipment.py)
# =============================================================================
# The member's own physical items, and which stations use them. Read and
# changed like stations, which are mapped onto the record's SKILLS group, so
# no new access path opens:
#
#   the items    whoever reads SKILLS: the member on their own record, roster
#                staff over it, and a support administrator (whose read is
#                logged). Never teammates, staff outside the record's units,
#                section leadership or a section share.
#   the serial   the member and whoever reads RESTRICTED (roster staff over
#                the record, a support administrator reading as support), as
#                issued-item numbers are; encrypted at rest. Left out of the
#                answer for anyone else, and of every history row.
#   changes      whoever writes SKILLS (the member, roster staff over the
#                record). Support access never writes.
#   ownership    always the member's. Nothing here lends, reserves or moves
#                an item, and the team's own register (assets.py) is separate.

def may_see_member_equipment(a: TeamAccess, t: MemberTarget) -> bool:
    return SKILLS in member_read_groups(a, t)


def may_see_member_equipment_serials(a: TeamAccess, t: MemberTarget) -> bool:
    return may_see_member_equipment(a, t) and (RESTRICTED in member_read_groups(a, t) or is_self(a, t))


def may_change_member_equipment(a: TeamAccess, t: MemberTarget) -> bool:
    return SKILLS in member_write_groups(a, t)


# =============================================================================
# TRAINING (TEAM-MANAGEMENT-NOTES.md 5.9, 5.16; app/teams/training.py)
# =============================================================================
# The team's course list, its own courses, and each member's records.
#
#   the list     the courses the team adopted, its own courses and their
#                links: every teammate (they need the list and the links),
#                roster staff, and a site admin in admin mode (logged).
#                Never section leadership, an applicant, a former, interested
#                or external member, a stranger or a signed-out visitor.
#   list changes team administrators and whole-team roster managers, while
#                the team is not archived (the list belongs to the whole
#                team, as served agencies do). Support access never writes.
#   records      a member's training records follow issued items: roster
#                staff over the record and a support admin (who read
#                RESTRICTED; the read is logged), and the member on their own
#                record. Never teammates, staff outside the record's units,
#                section leadership or a section share.
#   the note     whoever reads RESTRICTED: never the member.
#   record       staff over the record add records (as checked), change and
#   changes      remove any, and mark reported ones checked. The member adds
#                their own (as reported) while a teammate on a team not
#                archived, and changes or removes their own only while it is
#                still reported: a checked record is changed only by staff.
#                A task is signed off through the same rules ("checked").
#   level        Task Book level completion records, comments included: read
#   records      as training records (staff over the record, support, and
#                the member on their own); written only by staff over the
#                record (the EC and the EC's designees, Task Book p. 2 and
#                ARES Plan p. 7), never by the member or support.
#   certificates one file per record (a PDF or a photo; Brad, 2026-12-15).
#                Downloaded by exactly who reads the record's training
#                records (the member, staff over the record, support with
#                the read logged): never teammates, staff outside the
#                record's units or section leadership, whatever is shared.
#                Attached by staff over the record to any record, and by
#                the member to one of their own that has none while they
#                may add their own training. Replaced or removed by staff,
#                or by the member on their own record while it is still
#                reported (the rule for changing the record). Support never
#                writes.

def may_see_training_list(a: TeamAccess) -> bool:
    """The adopted list, the team's own courses and the starting point."""
    return may_see_members_view(a)


def may_manage_training(a: TeamAccess) -> bool:
    """Choose a starting point; add, change, remove and order the list; add,
    change and archive the team's own courses."""
    return (a.is_team_admin or a.roster_whole_team) and not a.archived


def may_see_training_records(a: TeamAccess, t: MemberTarget) -> bool:
    return RESTRICTED in member_read_groups(a, t) or is_self(a, t)


def may_see_training_notes(a: TeamAccess, t: MemberTarget) -> bool:
    return RESTRICTED in member_read_groups(a, t)


def may_see_training_counts(a: TeamAccess, t: MemberTarget) -> bool:
    """The roster's training columns on a row: staff over the record, their
    own row included, and support."""
    return (a.is_roster_staff and in_roster_scope(a, t)) or a.is_support_admin


def may_manage_training_records(a: TeamAccess, t: MemberTarget) -> bool:
    """Staff over the record: add checked records, change or remove any
    record, mark reported records checked."""
    return may_manage_member(a, t)


def may_give_activity_training_credit(a: TeamAccess, board) -> bool:
    """The activity and staff gate. Each person also passes the record rule."""
    return (may_see_tag_boards(a) and board.team_id == a.team_id and not a.archived
            and a.is_roster_staff and "training" in (board.purposes or []))


def may_add_own_training(a: TeamAccess, t: MemberTarget) -> bool:
    """The member reports a course on their own record. A former,
    interested or external member does not."""
    return is_self(a, t) and a.is_teammate and not a.archived


def may_change_training_record(a: TeamAccess, t: MemberTarget, record) -> bool:
    """Change or remove one record: staff over the record, or the member on
    their own while it is still reported."""
    if may_manage_training_records(a, t):
        return True
    return may_add_own_training(a, t) and record.status == "reported"


def may_download_training_certificate(a: TeamAccess, t: MemberTarget) -> bool:
    """Download a record's certificate file: whoever reads the record."""
    return may_see_training_records(a, t)


def may_attach_training_certificate(a: TeamAccess, t: MemberTarget, record) -> bool:
    """Attach a certificate to a record that has none: staff over the
    record, or the member on their own while they may add their own
    training (whatever the record's status; attaching does not check it)."""
    return may_manage_training_records(a, t) or may_add_own_training(a, t)


def may_change_training_certificate(a: TeamAccess, t: MemberTarget, record) -> bool:
    """Replace or remove a record's certificate: who may change the record."""
    return may_change_training_record(a, t, record)


def may_delete_former_training(a: TeamAccess, t: MemberTarget) -> bool:
    """Delete a former member's training records, level sign-offs and
    certificate files at their request (retention.delete_training): staff
    over the record, on a Former record only."""
    return t.stage == "historical" and may_manage_member(a, t)


def may_see_training_levels(a: TeamAccess, t: MemberTarget) -> bool:
    """A member's level completion records and their comments."""
    return may_see_training_records(a, t)


def may_manage_training_levels(a: TeamAccess, t: MemberTarget) -> bool:
    """Sign, change or remove a level completion record."""
    return may_manage_training_records(a, t)


# =============================================================================
# TEAM FIELDS (team custom fields, TEAM-MANAGEMENT-NOTES.md 5.11)
# =============================================================================
# A team field's value is read and written through the record's own field
# groups, so it never opens an access path the record does not already have:
#
#   audience staff   reads like RESTRICTED (roster staff in scope, support
#                    access); never the member, teammates or the section.
#   audience member  reads like SKILLS (also the member, who has SKILLS in
#                    SELF_GROUPS).
#   audience team    also teammates who may see the directory, as IDENTITY
#                    reaches them through directory_groups (a field marked
#                    contact_detail as CONTACT does: only with the member's
#                    consent to share with the team). Never section
#                    leadership or a section share, whatever its settings.
#   editors staff    roster staff in scope who may write that audience's group.
#   editors member   also the member on their own record, as a SELF_EDITABLE
#                    field (a direct edit, like skills; members ask for
#                    reviewed changes only for stage, title and unit number).
#
# An archived field is hidden from forms: staff still read its values and
# nobody writes them. Every reader (member page, roster export, the member's
# own download, import preview) asks these functions.

# The record group a field's audience reads and writes like.
_AUDIENCE_GROUP = {"staff": RESTRICTED, "member": SKILLS, "team": SKILLS}


def may_manage_custom_fields(a: TeamAccess) -> bool:
    """Add, change, archive, restore, remove and order the team's fields:
    a team administrator (not a roster manager) on a team not archived."""
    return a.is_team_admin and not a.archived


def may_see_custom_field_settings(a: TeamAccess) -> bool:
    """Every field with its settings (audience, editors, export, contact,
    archived): roster staff and support access."""
    return a.is_roster_staff or a.is_support_admin


def may_list_custom_fields(a: TeamAccess) -> bool:
    """The list of field definitions: staff, or anyone with a record on the
    team (they need the definitions to show and edit their own record)."""
    return may_see_custom_field_settings(a) or a.membership_id is not None


def custom_field_listed(a: TeamAccess, field) -> bool:
    """Whether the definitions list shows this field to this viewer. Staff
    see every field; anyone else only an active field whose audience they
    are in for their own record (member and team audiences)."""
    if may_see_custom_field_settings(a):
        return True
    return a.membership_id is not None and field.archived_at is None and field.audience in ("member", "team")


def custom_field_read(a: TeamAccess, t: MemberTarget, field) -> bool:
    """Whether this viewer reads `field`'s value on record t. Section
    leadership's groups are never consulted: member_read_groups is called
    without a section share, and the team audience needs a teammate."""
    groups = member_read_groups(a, t)
    staff_read = RESTRICTED in groups
    if field.archived_at is not None or field.audience == "staff":
        return staff_read
    if field.audience == "member":
        return SKILLS in groups
    if field.audience == "team":
        if SKILLS in groups:
            return True
        # A teammate (or staff outside the record's units) reads it as the
        # directory shows the record: a contact-detail field only with the
        # member's consent to share contact details with the team (CONTACT).
        needed = _team_directory_group(field)
        return needed in groups and a.is_teammate and needed in directory_groups(t)
    return False  # an unknown audience reads as hidden


def _team_directory_group(field) -> str:
    """The directory group a team-audience field follows: CONTACT for a
    field marked as a contact detail, IDENTITY otherwise."""
    return CONTACT if field.contact_detail else IDENTITY


def custom_field_write(a: TeamAccess, t: MemberTarget, field) -> bool:
    """Whether this viewer may set or clear `field`'s value on record t.
    Never an archived field, and never one the viewer cannot read."""
    if field.archived_at is not None or not custom_field_read(a, t, field):
        return False
    groups = member_write_groups(a, t)
    if may_manage_member(a, t):
        return _AUDIENCE_GROUP.get(field.audience) in groups
    return field.editors == "member" and is_self(a, t) and SKILLS in groups


def custom_field_export(a: TeamAccess, kind: str, field) -> bool:
    """Whether a roster export of `kind` offers this field as a column.
    Only an exportable field. The directory export is a teammate's view: a
    team-audience field that is not archived. The full roster export is
    roster staff's (may_export_staff_roster): every field, archived ones
    included. Each cell is still read through custom_field_read."""
    if not field.exportable:
        return False
    if kind == "directory":
        return field.audience == "team" and field.archived_at is None
    return kind == "staff" and may_export_staff_roster(a)


def custom_field_export_cell(a: TeamAccess, t: MemberTarget, kind: str, field) -> bool:
    """Whether one record's cell for `field` holds its value in an export of
    `kind`. A directory row shows only what a teammate reads there, whoever
    exports it: a contact-detail field only with the member's consent."""
    if kind == "directory" and _team_directory_group(field) not in directory_groups(t):
        return False
    return custom_field_read(a, t, field)


def custom_field_in_own_download(field) -> bool:
    """The member's own JSON download (routers/teams_export.py): every field
    whose audience includes the member, archived or not, since it is their
    own record."""
    return field.audience in ("member", "team")


# =============================================================================
# LOADING
# =============================================================================

def _led_team_ids(user_id: int):
    """Teams sharing with a section the viewer leads."""
    from app.models import Team, TeamGrant, TeamMembership, TeamSectionLink
    return (
        select(TeamSectionLink.team_id)
        .join(Team, Team.id == TeamSectionLink.section_team_id)
        .join(TeamMembership, TeamMembership.team_id == Team.id)
        .join(TeamGrant, TeamGrant.membership_id == TeamMembership.id)
        .where(
            TeamSectionLink.status == "active",
            TeamMembership.user_id == user_id,
            TeamMembership.stage.in_(TEAMMATE_STAGES),
            Team.kind == "section",
            Team.archived_at.is_(None),
            TeamGrant.revoked_at.is_(None),
            TeamGrant.unit_id.is_(None),
            TeamGrant.kind.in_((GRANT_TEAM_ADMIN, GRANT_ROSTER_MANAGER)),
        ).correlate(None)
    )


async def _section_leader_of(db: AsyncSession, team_id: int, user_id: int) -> bool:
    from app.models import TeamSectionLink
    return await db.scalar(_led_team_ids(user_id).where(TeamSectionLink.team_id == team_id).limit(1)) is not None


def teammate_team_ids(user_id: int):
    """A query for the ids of every team this account is a teammate on (a
    linked membership at a teammate stage, TeamAccess.is_teammate). Interested,
    external and former memberships are left out. Who a team only net is for
    (services/team_nets.py)."""
    from app.models import TeamMembership
    return select(TeamMembership.team_id).where(
        TeamMembership.user_id == user_id, TeamMembership.stage.in_(TEAMMATE_STAGES))


async def activity_team_identities(db, user, *, team_ids=None):
    """Visible linked team names, or the viewer's picker choices when no ids are supplied.

    Load the facts for the two activity rules in one query for a whole page of schedules.
    Only teammate stages can hold effective grants, so stage covers roster staff for
    public-page visibility. Unit scope and policy settings aren't used by either rule.
    """
    from app.models import Team, TeamGrant, TeamMembership
    from app.schemas import TeamIdentity

    if team_ids is not None and not team_ids:
        return {}
    signed_in = user is not None
    mine = TeamMembership.user_id == user.id if signed_in else false()
    admin_grant = select(TeamGrant.id).where(
        TeamGrant.membership_id == TeamMembership.id, TeamGrant.kind == GRANT_TEAM_ADMIN,
        TeamGrant.unit_id.is_(None), TeamGrant.revoked_at.is_(None),
    ).exists()
    section_leader = Team.id.in_(_led_team_ids(user.id)) if signed_in else false()
    query = select(Team, TeamMembership.stage, admin_grant, section_leader).outerjoin(
        TeamMembership, and_(TeamMembership.team_id == Team.id, mine))
    if team_ids is None:
        query = query.where(TeamMembership.id.is_not(None))
    else:
        query = query.where(Team.id.in_(team_ids))

    identities = {}
    logged = False
    for team, stage, grant, leader in await db.execute(query.order_by(func.lower(Team.name), Team.id)):
        a = TeamAccess(team.id, team.discoverable, team.archived_at is not None, team.kind == "section",
                       signed_in, stage=stage, is_team_admin=grant and stage in TEAMMATE_STAGES,
                       is_section_leader=leader, is_support_admin=signed_in and is_admin(user))
        rule = may_link_activity if team_ids is None else may_see_public_page
        if rule(a):
            identities[team.id] = TeamIdentity(id=team.id, name=team.name)
            if note_support_read(db, a, user, team, "linked activity", rule=rule):
                logged = True
    if logged:
        await db.commit()
    return identities


async def _unit_tree(db, team_id):
    from app.models import TeamUnit
    return (await db.execute(
        select(TeamUnit.id, TeamUnit.parent_id).where(TeamUnit.team_id == team_id, TeamUnit.archived_at.is_(None))
    )).all()


async def _expand_units(db, team_id, roots: Iterable[int], descend: Set[int], *, rows=None) -> FrozenSet[int]:
    """Each unit grant covers its root and, when requested, its descendants.
    Walk only this team's active units and stop on cycles."""
    if rows is None:
        rows = await _unit_tree(db, team_id)
    children: Dict[int, list] = {}
    team_units = set()
    for unit_id, parent_id in rows:
        team_units.add(unit_id)
        children.setdefault(parent_id, []).append(unit_id)
    # `covered` is every unit some grant reaches; `expanded` is the units whose
    # children have been walked. Kept apart so a direct-only grant on a child
    # never stops a descendant grant on its parent from reaching the
    # grandchildren, whichever root comes first (roots is a set).
    covered: Set[int] = set()
    expanded: Set[int] = set()
    for root in roots:
        if root not in team_units:
            continue  # a grant naming another team's unit covers nothing
        covered.add(root)
        if root in descend:
            stack = [root]
            while stack:
                unit = stack.pop()
                if unit in expanded:
                    continue  # already walked, or a cycle
                expanded.add(unit)
                covered.add(unit)
                stack.extend(children.get(unit, []))
    return frozenset(covered)


_LOAD_MEMBERSHIP = object()


async def load_team_access(db: AsyncSession, team, user, *, membership=_LOAD_MEMBERSHIP) -> TeamAccess:
    """TeamAccess for `user` (None when signed out) on a loaded Team row.

    A list query may supply the caller's membership from its outer join.
    """
    from app.models import TeamGrant, TeamMembership, TeamPolicySetting
    from app.teams.policy import settings_dict

    rows = (await db.execute(select(TeamPolicySetting).where(TeamPolicySetting.team_id == team.id))).scalars().all()
    settings = settings_dict(rows)
    base = dict(
        team_id=team.id,
        discoverable=bool(team.discoverable),
        archived=team.archived_at is not None,
        is_section_team=team.kind == "section",
        tag_board_who_may_open=settings["tag_board.who_may_open"],
        tag_board_en_route=settings["tag_board.en_route"],
        tag_board_check_minutes=settings["tag_board.check_minutes"],
        team_timezone=settings["timezone"],
        tablet_search=settings["tag_board.tablet_search"],
    )
    if user is None:
        return TeamAccess(signed_in=False, **base)

    support = is_admin(user)
    if membership is _LOAD_MEMBERSHIP:
        membership = (await db.execute(
            select(TeamMembership).where(TeamMembership.team_id == team.id, TeamMembership.user_id == user.id)
        )).scalar_one_or_none()

    grants = []
    if membership is not None and membership.stage in TEAMMATE_STAGES:
        grants = (await db.execute(
            select(TeamGrant).where(TeamGrant.membership_id == membership.id, TeamGrant.revoked_at.is_(None))
        )).scalars().all()
    return TeamAccess(
        signed_in=True,
        user_id=user.id,
        membership_id=membership.id if membership else None,
        stage=membership.stage if membership else None,
        is_section_leader=await _section_leader_of(db, team.id, user.id),
        is_support_admin=support,
        **await _grant_access(db, team.id, grants),
        **base,
    )


async def _grant_access(db, team_id, grants, units=None):
    """The same current grants for a single request and a board's connected viewers."""
    is_team_admin = roster_whole = is_library_editor = is_equipment_manager = False
    unit_roots, descend = set(), set()
    for g in grants:
        if g.kind == GRANT_TEAM_ADMIN and g.unit_id is None:
            is_team_admin = True
        elif g.kind == GRANT_LIBRARY_EDITOR and g.unit_id is None:
            is_library_editor = True
        elif g.kind == GRANT_EQUIPMENT_MANAGER and g.unit_id is None:
            is_equipment_manager = True
        elif g.kind == GRANT_ROSTER_MANAGER:
            if g.unit_id is None:
                roster_whole = True
            else:
                unit_roots.add(g.unit_id)
                if g.include_descendants:
                    descend.add(g.unit_id)
    return dict(
        is_team_admin=is_team_admin, roster_whole_team=roster_whole,
        roster_units=await _expand_units(db, team_id, unit_roots, descend, rows=units) if unit_roots else frozenset(),
        is_library_editor=is_library_editor, is_equipment_manager=is_equipment_manager,
    )


def note_support_read(db: AsyncSession, a: TeamAccess, user, team, what: str, *, rule=None) -> bool:
    """Write a site admin's support read to the activity log (decision 2).
    Called by every read endpoint; does nothing unless the read was allowed
    only by admin mode."""
    if not a.is_support_admin:
        return False
    if rule is not None:
        if rule(replace(a, is_support_admin=False)):
            return False
    elif a.is_teammate or a.is_roster_staff or a.is_section_leader:
        return False
    from app.audit import record_event
    record_event(db, "team.support_read", user, target_type="team", target_id=team.id,
                 target_label=team.name, details={"what": what})
    return True


# Maintenance assignments grant access to one task. A roster grant or a
# linked section office alone gives no access to work records or evidence.
def may_read_maintenance_staff(a: TeamAccess) -> bool:
    return a.is_team_admin or a.is_equipment_manager or a.is_support_admin


def maintenance_assignee(a: TeamAccess, version) -> bool:
    return (version is not None and a.is_teammate and a.membership_id is not None
            and a.membership_id in (version.responsible_id, version.backup_id))


def may_record_maintenance(a: TeamAccess, version) -> bool:
    return may_edit_equipment(a) or (maintenance_assignee(a, version) and not a.archived)


def may_read_maintenance_record(a: TeamAccess, version) -> bool:
    return may_read_maintenance_staff(a) or maintenance_assignee(a, version)


def may_read_maintenance_history(a: TeamAccess, versions) -> bool:
    return may_read_maintenance_staff(a) or any(maintenance_assignee(a, version) for version in versions)


def may_read_maintenance_task(a: TeamAccess, version, holder_id) -> bool:
    return may_read_maintenance_record(a, version) or is_equipment_holder(a, holder_id)


def may_read_maintenance_plan(a: TeamAccess, versions, holder_id) -> bool:
    """Staff and holders read empty plans too. Assignees read their own tasks."""
    return (may_read_maintenance_staff(a) or is_equipment_holder(a, holder_id)
            or any(maintenance_assignee(a, version) for version in versions))


def may_read_readiness_tasks(a: TeamAccess, versions, holder_id) -> bool:
    """The names of the tasks behind an item's readiness: whoever may check
    it out or reads its plan. Every other teammate reads only that something
    needs attention."""
    return may_record_custody(a) or may_read_maintenance_plan(a, versions, holder_id)


def may_see_maintenance_people(a: TeamAccess) -> bool:
    """Who is responsible for a task, and the backup: the people who keep the
    plan, and whoever may see the directory. Anyone reads their own name."""
    return may_read_maintenance_staff(a) or may_see_directory(a)


def may_see_equipment_accounts(a: TeamAccess) -> bool:
    """The account ids on maintenance, setup and sweep records (who entered,
    changed or reviewed them)."""
    return may_read_maintenance_staff(a)


# ---------- Antenna systems and private sweep evidence ----------
def may_read_antenna_setup(a, holders):
    return may_read_maintenance_staff(a) or any(is_equipment_holder(a, h) for h in holders)


def may_manage_antenna_system(a, system):
    return may_edit_equipment(a) and system.archived_at is None


def may_record_sweep(a, system, holders, task_version=None):
    """A sweep naming a task also writes that task's work record, so it needs
    the maintenance rule too: a holder who is not the task's responsible
    member or backup records the sweep without the task (M3A-4 review)."""
    if task_version is not None and not may_record_maintenance(a, task_version):
        return False
    return (not a.archived and system.archived_at is None
            and (may_edit_equipment(a) or any(is_equipment_holder(a, h) for h in holders)
                 or maintenance_assignee(a, task_version)))


def may_read_sweep(a, holders, sweep, task_version):
    return (may_read_antenna_setup(a, holders) or maintenance_assignee(a, task_version)
            or (a.is_teammate and sweep.recorded_by_id == a.user_id))


def _may_change_sweep(a, system, sweep, superseded):
    if a.archived or system.archived_at or superseded:
        return False
    return (may_edit_equipment(a) or
            (a.is_teammate and a.user_id == sweep.recorded_by_id and sweep.reviewed_at is None))


def may_correct_sweep(a, system, sweep, superseded, task_version=None):
    """Correcting a sweep that counted as maintenance corrects its work record,
    so it also needs the maintenance rule on that task."""
    return (_may_change_sweep(a, system, sweep, superseded)
            and (sweep.task_id is None or may_record_maintenance(a, task_version)))


def may_review_sweep(a, system, sweep, superseded):
    return may_manage_antenna_system(a, system) and sweep.reviewed_at is None and not superseded


def may_attach_sweep(a, system, sweep, superseded):
    # Evidence can be attached immediately after recording, including a staff entry.
    return _may_change_sweep(a, system, sweep, superseded)


def antenna_system_actions(a, state):
    """A task assignment grants its record form without opening the private setup."""
    full = may_read_antenna_setup(a, state.holders)
    manage = may_manage_antenna_system(a, state.system)
    record = may_record_sweep(a, state.system, state.holders)
    with_task = record or any(may_record_sweep(a, state.system, state.holders, t) for t in state.eligible_tasks())
    see_list = full or with_task or any(may_read_sweep(a, state.holders, r, state.task_version(r)) for r in state.sweeps)
    return dict(read_setup=full, edit=manage, archive=manage, versions=full, list_sweeps=see_list,
                record_sweep=with_task, record_without_task=record)


def may_compare_sweep(sweep_id, readable_effective_ids):
    """At least one distinct, readable partner remains after removing superseded evidence."""
    return sweep_id in readable_effective_ids and len(readable_effective_ids) > 1


def sweep_actions(a, state, row, superseded, readable_effective_ids):
    read = may_read_sweep(a, state.holders, row, state.task_version(row))
    return dict(read=read, download=read, compare=may_compare_sweep(row.id, readable_effective_ids),
                correct=may_correct_sweep(a, state.system, row, superseded, state.task_version(row)),
                review=may_review_sweep(a, state.system, row, superseded),
                upload=may_attach_sweep(a, state.system, row, superseded))


# ========== KIT OPERATING GUIDES ==========
def may_read_kit_guide(a, item):
    """Even a public guide belongs to a kit in the members' register."""
    return may_see_equipment(a) and may_read_library_item(a, item)


def may_link_kit_guide(a, kit, item=None):
    return (may_edit_equipment(a) and kit.archived_at is None
            and (item is None or may_read_kit_guide(a, item)))


def may_write_kit_guide(a, kit):
    # Creating a draft writes to both the library and the equipment register.
    return may_link_kit_guide(a, kit) and may_edit_library(a)


def may_report_kit_guide(a, kit, item):
    return a.is_teammate and not a.archived and kit.archived_at is None and may_read_kit_guide(a, item)


def may_resolve_kit_guide(a, kit, item, report):
    return may_link_kit_guide(a, kit, item) and report.resolved_at is None


def kit_guide_actions(a, kit, item):
    read = may_read_kit_guide(a, item)
    manage = may_link_kit_guide(a, kit, item)
    return dict(open=read, print=read, list_reports=read, report=may_report_kit_guide(a, kit, item),
                review=manage, runtime=manage, unlink=manage, resolve=manage)


def attention_kit_guide(a, item):
    """An owner sees their own open reports while they can still read the guide."""
    return (not a.archived and may_read_kit_guide(a, item)
            and (may_edit_equipment(a) or (a.is_teammate and a.membership_id == item.owner_membership_id)))


def may_see_guide_warning(a, item):
    return item.kind == "page" and may_read_kit_guide(a, item) and (may_edit_equipment(a) or may_edit_library(a))


def may_receive_guide_attention(a):
    return a.is_teammate and not a.archived


# ========== ACTIVITIES AND THEIR TAG BOARDS (TEAM-ACTIVATION-CALLOUTS.md 5.19, hub 7 and 8) ==========
# A title, section link or support session never grants live presence access.
# Losing teammate status also ends keeper and participant access.
def may_see_tag_boards(a: TeamAccess) -> bool:
    return a.is_teammate and a.user_id is not None and a.membership_id is not None


def may_open_tag_board(a: TeamAccess) -> bool:
    return (may_see_tag_boards(a) and not a.archived
            and (a.tag_board_who_may_open == "members" or a.is_roster_staff))


def may_see_tag_people(a: TeamAccess, board, participating: bool) -> bool:
    """Who is where. Every teammate, while the activity is open (Brad,
    2026-12-23). Once it closes it is a record of past movements, for those
    who were there and those who keep it."""
    return may_see_tag_boards(a) and board.team_id == a.team_id and (
        board.closed_at is None or may_see_tag_notes(a, board, participating))


def may_see_tag_notes(a: TeamAccess, board, participating: bool) -> bool:
    """What was written about people there, and handover briefings. A note can
    say anything ("Knee is bad"), so a teammate who is only looking sees who is
    where and not these, open or closed. The activity's own notes are different:
    may_read_activity_record."""
    return (may_see_tag_boards(a) and board.team_id == a.team_id
            and (a.is_roster_staff or board.keeper_id == a.user_id or participating))


def _answers_for_tag_board(a: TeamAccess, board) -> bool:
    return (may_see_tag_boards(a) and not a.archived and board.team_id == a.team_id
            and (board.keeper_id == a.user_id or a.is_team_admin or a.roster_whole_team))


def may_close_tag_board(a: TeamAccess, board) -> bool:
    return board.closed_at is None and _answers_for_tag_board(a, board)


def may_hand_over_tag_board(a: TeamAccess, board) -> bool:
    return may_close_tag_board(a, board)


def may_receive_tag_board(board, member) -> bool:
    return (member.team_id == board.team_id and member.stage in TEAMMATE_STAGES
            and member.user_id is not None and member.user_id != board.keeper_id)


def may_assist_tags(a: TeamAccess, board, target: MemberTarget | None = None) -> bool:
    """With no target, whether the viewer gets an assisted picker. With a
    target, whether it belongs in that picker. A keeper covers the board."""
    if not may_see_tag_boards(a) or a.archived or board.team_id != a.team_id:
        return False
    return board.keeper_id == a.user_id or (a.is_roster_staff if target is None else may_manage_member(a, target))


def may_offer_assisted_tag(a: TeamAccess, board, kind: str) -> bool:
    return (board.closed_at is None and may_assist_tags(a, board)
            and (kind == "in" or (kind == "en_route" and a.tag_board_en_route)))


def may_add_tag_guest(a: TeamAccess, board, target: MemberTarget | None = None) -> bool:
    if board.closed_at is not None or not may_assist_tags(a, board, target):
        return False
    # Only roster staff can assign a unit, including when the keeper is a member.
    return target is None or not target.unit_ids or may_manage_member(a, target)


def may_export_tag_board(a: TeamAccess, board) -> bool:
    """A board's rows and its sign-in sheet take names, times and contact
    details out of the app, so they go to those who answer for the board. A
    support session downloads no member records (routers/teams_export.py)."""
    return (may_see_tag_boards(a) and not a.is_support_admin and board.team_id == a.team_id
            and (board.keeper_id == a.user_id or a.is_team_admin or a.roster_whole_team))


def may_print_blank_tag_sheet(a: TeamAccess) -> bool:
    """A sign-in sheet made with no board has no keeper to answer for it."""
    return may_see_tag_boards(a) and not a.is_support_admin and (a.is_team_admin or a.roster_whole_team)


def may_see_roster_templates(a: TeamAccess) -> bool:
    """The layouts hold an agency's wording and no member's records."""
    return a.is_teammate or a.is_roster_staff


def may_manage_roster_templates(a: TeamAccess) -> bool:
    return a.is_team_admin and not a.archived


def may_see_tag_equipment(a: TeamAccess, board, membership_id: int) -> bool:
    return (may_see_equipment_holder(a) or is_equipment_holder(a, membership_id)
            or a.user_id == board.keeper_id)


def may_change_tag(a: TeamAccess, board, target: MemberTarget, channel: str, kind: str) -> bool:
    """The only write after close is assisted departure. A recorder cannot
    attribute a change to someone else by choosing the self channel."""
    if not may_see_tag_boards(a) or a.archived or board.team_id != a.team_id:
        return False
    # Only the linked person can report their own arrival or departure.
    if channel == "self":
        return (target.membership_id == a.membership_id and board.closed_at is None
                and kind in ("en_route", "in", "moved", "out"))
    return (board.closed_at is None or kind == "out") and may_assist_tags(a, board, target)


def may_start_member_tag(a: TeamAccess, board, target: MemberTarget, channel: str, kind: str) -> bool:
    return (target.stage in TEAMMATE_STAGES | {"external"} and kind in ("in", "en_route")
            and (kind != "en_route" or a.tag_board_en_route)
            and may_change_tag(a, board, target, channel, kind))


def may_transition_tag(a: TeamAccess, board, target: MemberTarget, visit, channel: str, kind: str) -> bool:
    # Always bind the authority check to the actual visit.
    if visit.board_id != board.id or visit.membership_id != target.membership_id or visit.voided_at is not None:
        return False
    # Corrections stop at close, except on a record that was only ever typed in
    # afterward: a logged meeting, or an "I was there" not yet confirmed.
    typed_in = kind in ("edited", "voided") and channel != "self" and (visit.pending or board.logged_at is not None)
    if not (may_assist_tags(a, board, target) if typed_in else may_change_tag(a, board, target, channel, kind)):
        return False
    # Corrections keep the visit's state. Departing en route never implies arrival.
    return (kind in ("edited", "voided")
            or (kind == "out" and visit.state in ("in", "en_route"))
            or (kind == "in" and visit.state == "en_route")
            or (kind == "moved" and visit.state == "in"))


def may_start_roll_call(a: TeamAccess, board) -> bool:
    return may_close_tag_board(a, board) and board.roll_call_started_at is None


def may_end_roll_call(a: TeamAccess, board) -> bool:
    return may_close_tag_board(a, board) and board.roll_call_started_at is not None


def may_mark_heard(a: TeamAccess, board, target: MemberTarget, visit, channel: str) -> bool:
    """"I'm OK" is the person's own answer to an open roll call. Anyone else
    records how they heard from the person, at any time while the board is open."""
    if (not may_see_tag_boards(a) or a.archived or board.team_id != a.team_id or board.closed_at is not None
            or visit.board_id != board.id or visit.membership_id != target.membership_id
            or visit.voided_at is not None or visit.state not in ("en_route", "in")):
        return False
    if channel == "self":
        return target.membership_id == a.membership_id and board.roll_call_started_at is not None
    return channel in ("radio", "phone", "in_person") and may_assist_tags(a, board, target)


# ---------- What kind of activity it is (M1A-11) ----------

def may_change_activity_kind(a: TeamAccess, board) -> bool:
    """Whoever answers for the activity, before or after it closes."""
    return _answers_for_tag_board(a, board)


def may_change_activity_line(a: TeamAccess, board, anyone_listed: bool) -> bool:
    """Between a meeting or work session and a drill or activation. The two
    treat places, the check interval and departures differently, so not once
    anybody has a visit, voided ones left out."""
    return may_change_activity_kind(a, board) and board.closed_at is None and not anyone_listed


# ---------- Meetings and work sessions (M1A-9). These answer no on any other board. ----------

@dataclass(frozen=True)
class OwnTag:
    """The viewer's own visits on one board, voided ones left out."""
    open: bool = False  # en route or in
    present: bool = False  # in
    listed: bool = False  # any visit, including one waiting to be confirmed
    confirmed: bool = False  # any visit that isn't waiting to be confirmed


def may_show_tag_board_code(a: TeamAccess, board) -> bool:
    """The code holds only the board's address, so any teammate may hold it up."""
    return (may_see_tag_boards(a) and not a.archived and board.team_id == a.team_id
            and board.closed_at is None)


def may_tag_out_attendees(a: TeamAccess, board, own: OwnTag) -> bool:
    return (may_see_tag_boards(a) and not a.archived and board.team_id == a.team_id
            and board.is_meeting and board.closed_at is None and own.present)


def may_tag_out_attendee(a: TeamAccess, board, target: MemberTarget, visit, own: OwnTag) -> bool:
    """Someone in the room may record that another attendee left. Nothing else."""
    return (may_tag_out_attendees(a, board, own) and target.membership_id != a.membership_id
            and visit.board_id == board.id and visit.membership_id == target.membership_id
            and visit.voided_at is None and visit.state == "in")


def may_tag_everyone_out(a: TeamAccess, board) -> bool:
    return board.is_meeting and may_close_tag_board(a, board)


def may_edit_meeting(a: TeamAccess, board) -> bool:
    """The purposes and notes, often written up after the meeting ends. A
    drill or activation has them too: a report reads purposes on every kind."""
    return (board.is_meeting or board.kind is not None) and _answers_for_tag_board(a, board)


def may_read_activity_record(a: TeamAccess, board) -> bool:
    """The activity's notes, after-action report and attached files. Every
    teammate, so whoever wasn't there can catch up (Brad, 2026-12-23)."""
    return may_see_tag_boards(a) and board.team_id == a.team_id


def may_write_activity_record(a: TeamAccess, board) -> bool:
    return _answers_for_tag_board(a, board)


# ---------- The exercise year (app/teams/exercises.py) ----------

def may_see_section_exercises(a: TeamAccess) -> bool:
    """A year of the exercises its counties share."""
    return may_see_counties(a)


def may_see_section_check_ins(a: TeamAccess) -> bool:
    """Totals by county on the section's own nets."""
    return may_see_counties(a)


def may_see_incidents(a: TeamAccess) -> bool:
    """The team's own incidents and its section's. Never public."""
    return may_see_members_view(a)


def may_manage_incidents(a: TeamAccess) -> bool:
    """Open and close one, set its periods, attach the team's records, make
    its nets, and choose whom the team reminds."""
    return not a.archived and (a.is_team_admin or a.roster_whole_team)


def may_read_received(a: TeamAccess, incident) -> bool:
    return a.team_id == incident.team_id and may_see_counties(a)


def may_enter_received(a: TeamAccess, incident) -> bool:
    return a.team_id == incident.team_id and may_manage_counties(a)


def may_send_after_action(a: TeamAccess, owner) -> bool:
    return owner.kind == "section" and a.team_id != owner.id and may_manage_incidents(a)


def may_see_exercises(a: TeamAccess) -> bool:
    """The page: teammates, and a section's leadership for the counties on it."""
    return may_see_tag_boards(a) or may_see_section_exercises(a)


def may_see_exercise_goals(a: TeamAccess) -> bool:
    """The team's goal, and the viewer's own count."""
    return may_see_tag_boards(a)


def may_see_exercise_counts(a: TeamAccess) -> bool:
    """How many each member took part in: whoever reads everyone's hours."""
    return may_see_tag_boards(a) and may_see_team_hours(a)


def may_see_own_exercises(a: TeamAccess, t: MemberTarget) -> bool:
    """This year's count on a member's own record."""
    return may_see_exercise_goals(a) and t.membership_id == a.membership_id


def may_edit_exercise(a: TeamAccess, kind: str, target) -> bool:
    """Its type, messages and "Counts as an exercise": whoever may change the
    planned date, write up the activity, or link the net to the team."""
    if kind == "planned":
        return may_change_planned_activity(a, target)
    if kind == "board":
        return may_write_activity_record(a, target)
    return kind == "net" and target.team_id == a.team_id and may_link_activity(a)


# ---------- Planned activities (app/teams/planned.py) ----------

def may_plan_activity(a: TeamAccess) -> bool:
    """Whoever may start one may plan one."""
    return may_open_tag_board(a)


def may_see_planned_activity(a: TeamAccess, plan) -> bool:
    return may_see_tag_boards(a) and plan.team_id == a.team_id


def may_change_planned_activity(a: TeamAccess, plan) -> bool:
    """Whoever planned it, and those who keep the whole roster."""
    return (may_see_planned_activity(a, plan) and not a.archived
            and (plan.created_by_id == a.user_id or a.is_team_admin or a.roster_whole_team))


def may_start_planned_activity(a: TeamAccess, plan) -> bool:
    """Any teammate who may start one: whoever planned it may not be there."""
    return (may_see_planned_activity(a, plan) and may_open_tag_board(a)
            and plan.board_id is None and plan.cancelled_at is None)


def may_answer_planned_activity(a: TeamAccess, plan) -> bool:
    """A member, for themselves. Nobody answers for somebody else."""
    return may_see_planned_activity(a, plan) and a.is_teammate and not a.archived


def may_show_planned_code(a: TeamAccess, plan) -> bool:
    return may_see_planned_activity(a, plan) and not a.archived and plan.cancelled_at is None


def may_log_meeting(a: TeamAccess) -> bool:
    """Writing down who came, with nobody there to see it, is for those who
    keep the whole roster, whatever tag_board.who_may_open says. Everyone else
    sends their own "I was there" (may_claim_attendance)."""
    return may_see_tag_boards(a) and not a.archived and (a.is_team_admin or a.roster_whole_team)


def may_import_past_activities(a: TeamAccess) -> bool:
    return may_log_meeting(a) and may_import(a)


def may_add_attendees(a: TeamAccess, board) -> bool:
    return board.logged_at is not None and _answers_for_tag_board(a, board)


def may_be_attendee(target: MemberTarget) -> bool:
    return target.stage in TEAMMATE_STAGES | {"external"}


# ---------- "I was there", on any closed board ----------

def may_claim_attendance(a: TeamAccess, board, own: OwnTag) -> bool:
    return (may_see_tag_boards(a) and not a.archived and board.team_id == a.team_id
            and board.closed_at is not None and not own.listed)


def may_confirm_attendance(a: TeamAccess, board, target: MemberTarget, visit) -> bool:
    return (visit.pending and visit.voided_at is None and visit.board_id == board.id
            and visit.membership_id == target.membership_id and may_assist_tags(a, board, target))


def may_see_tag_visit(a: TeamAccess, board, target: MemberTarget, visit) -> bool:
    """For someone who may already see the board's people. An unconfirmed
    entry, declined or not, is between its author and whoever can confirm it."""
    return not visit.pending or visit.membership_id == a.membership_id or may_assist_tags(a, board, target)


# ---------- Sign-in tablets (M1A-10, app/teams/tag_devices.py) ----------
# A tablet is not a person. It has no TeamAccess, so no rule above can be
# asked about one, and the rules here take nothing else.

def may_manage_tag_devices(a: TeamAccess) -> bool:
    """Pair, rename or revoke a tablet, and see the list of them."""
    return a.is_team_admin and not a.archived


def may_choose_tablet_meeting(a: TeamAccess, board) -> bool:
    """Put this open meeting on the team's tablets: its keeper, or whoever
    manages the tablets."""
    return (may_see_tag_boards(a) and not a.archived and board.team_id == a.team_id
            and board.is_meeting and board.closed_at is None
            and (board.keeper_id == a.user_id or may_manage_tag_devices(a)))


@dataclass(frozen=True)
class DeviceAccess:
    """What the rules need to know about one paired tablet, read again on
    every request."""
    device_id: int
    team_id: int
    revoked: bool
    unused: bool  # past tag_devices.UNUSED_AFTER
    archived: bool
    tablet_search: bool
    team_timezone: str


def may_use_tag_device(d: DeviceAccess) -> bool:
    return not d.revoked and not d.unused and not d.archived


def may_device_see_board(d: DeviceAccess, board) -> bool:
    """Its own team's open meeting: the name, the place and the QR code. Any
    other board, open or closed, does not exist as far as a tablet can tell."""
    return (may_use_tag_device(d) and board is not None and board.team_id == d.team_id
            and board.is_meeting and board.closed_at is None)


def may_device_search(d: DeviceAccess, board) -> bool:
    """A tablet stands where strangers can touch it, so a team can turn off
    finding people by name (tag_board.tablet_search)."""
    return may_device_see_board(d, board) and d.tablet_search


def may_device_find(d: DeviceAccess, board, target: MemberTarget, on_board: bool) -> bool:
    """The people a teammate finds in the directory, and a guest who is
    already on this board. The keeper adds a new guest."""
    return (may_device_search(d, board) and may_be_attendee(target)
            and (IDENTITY in directory_groups(target) or on_board))


def may_device_tag(d: DeviceAccess, board, target: MemberTarget, on_board: bool, visit, kind: str) -> bool:
    """In or out, and nothing else. visit is the person's open one, or None."""
    if not may_device_find(d, board, target, on_board):
        return False
    if visit is None:
        return kind == "in"
    if visit.board_id != board.id or visit.membership_id != target.membership_id or visit.voided_at is not None:
        return False
    return (kind == "in" and visit.state == "en_route") or (kind == "out" and visit.state == "in")


async def load_device_access(db: AsyncSession, team, device, *, unused: bool) -> DeviceAccess:
    base = await load_team_access(db, team, None)
    return DeviceAccess(
        device_id=device.id, team_id=team.id, revoked=device.revoked_at is not None or device.team_id != team.id,
        unused=unused, archived=base.archived, tablet_search=base.tablet_search,
        team_timezone=base.team_timezone)


async def tag_board_viewers(db, board, user_ids):
    """Eligible socket viewers and their own visits (OwnTag), in a fixed number
    of queries. Section and site privileges never confer live board access."""
    from app.models import Team, TeamGrant, TeamMembership, TeamMemberTag, User

    team = await db.get(Team, board.team_id)
    if team is None:
        return {}
    base = await load_team_access(db, team, None)
    members = (await db.scalars(select(TeamMembership).join(User, User.id == TeamMembership.user_id).where(
        TeamMembership.team_id == team.id, TeamMembership.user_id.in_(user_ids),
        TeamMembership.stage.in_(TEAMMATE_STAGES), User.is_active.is_(True)))).all()
    ids = [m.id for m in members]
    grants = {}
    for grant in await db.scalars(select(TeamGrant).where(
            TeamGrant.membership_id.in_(ids), TeamGrant.revoked_at.is_(None))):
        grants.setdefault(grant.membership_id, []).append(grant)
    units = await _unit_tree(db, team.id)
    # A departure preserves participation. A voided visit cannot grant access,
    # and neither can an "I was there" nobody has confirmed.
    states, participants = {}, set()
    for mid, state, pending in await db.execute(select(
            TeamMemberTag.membership_id, TeamMemberTag.state, TeamMemberTag.pending).where(
            TeamMemberTag.board_id == board.id, TeamMemberTag.membership_id.in_(ids),
            TeamMemberTag.voided_at.is_(None))):
        states.setdefault(mid, set()).add(state)
        if not pending:
            participants.add(mid)
    viewers = {}
    for member in members:
        viewer = replace(base, signed_in=True, user_id=member.user_id, membership_id=member.id, stage=member.stage,
                         **await _grant_access(db, team.id, grants.get(member.id, []), units))
        if may_see_tag_people(viewer, board, member.id in participants):
            own = states.get(member.id, set())
            viewers[member.user_id] = (viewer, OwnTag(
                bool(own & {"in", "en_route"}), "in" in own, bool(own), member.id in participants))
    return viewers
