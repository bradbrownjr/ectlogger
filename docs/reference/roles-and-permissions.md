---
title: Roles and permissions
summary: Every role ECTLogger has, at every level, and a grid of who can do what. Check here before assuming somebody cannot do something.
kind: Reference
audience: Everyone
owner: KC1JMH
revised: 2026-12-28
review_by: 2027-12-16
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/reference/roles-and-permissions/
---

# Roles and permissions

ECTLogger has roles at three different levels: a global account role, a per-net role that lasts only for one net, and a set of schedule-level tiers that only exist for nets created from a recurring schedule. Most confusion about "why can't this person do that" comes from mixing up which of the three levels applies to a given action. Teams, which keep rosters, have a separate set of roles of their own, covered under [Teams](#teams) below. None of the three levels above gives access to a team, and a team's roles give nothing on a net.

**One rule covers most of the grid at the bottom**: a net's manager and any global admin can do everything on this page related to that net. On a net from a schedule, the schedule's manager counts as that net's manager too, even when someone on the staff created that one net by hand with **Create Net** and so owns it. There are two exceptions, both footnoted there: a net's manager who is not on the schedule's staff cannot self-grant NCS by checking in the way they can Logger (see footnote 2), and an admin cannot self-grant on a schedule they are not staff on, since that path draws on the schedule's own staff and rotation. Everything else on this page is about who *else*, besides the manager and an admin, can do a given thing.

## Global account roles

Every account has one of these, set on the account rather than on any particular net:

<div class="table-scroll" markdown="1">

| Role | What it changes |
|---|---|
| Admin | Full access to every net and schedule and the admin panel, while in [admin mode](/docs/admins/users-and-roles/#admin-mode). Outside admin mode an admin has the same access as a User. **Must have two-factor authentication (TOTP) enabled.** An admin who hasn't enrolled is locked out of admin actions until they do. |
| User | The default for every real account. No special access on its own; what a User can do on any given net or schedule comes entirely from the per-net and schedule-level roles below. |
| NCS | Assignable from the admin panel's user editor. It is treated the same as User and does not grant NCS on any net. Per-net NCS access comes from a per-net role or an eligible self-grant (both explained below). |
| Guest | Not assigned to anyone. A check-in with no linked account (someone who checked in by callsign only) is a guest *check-in*, which is a different thing from this account role. |

</div>

The global "NCS" account role is not the NCS role on a specific net (next section). Only the second one does anything.

## Per-net roles

While a net exists, an operator can hold one or more of these roles on that specific net (and only that net):

- **NCS** — runs the net.
- **Logger** — assists NCS with logging.
- **Relay** — checks in stations NCS cannot hear directly.

A net can have more than one active NCS at once (a multi-desk exercise is normal; see [Station statuses](/docs/reference/station-statuses/) for how the check-in list marks a second simultaneous NCS with the "2nd NCS" badge). A role can be stepped down without removing it: **only an *active* per-net role counts.** An operator who steps down to Standard (the "Acting as NCS" toggle) loses NCS access to that net, along with the crown icon next to their name. An NCS who is the only active NCS on an active net cannot step down until someone else is assigned.

A guest check-in (a station with no account) can also be marked NCS, Logger, or Relay. That is a **credit only**: the net card, report, ICS-309, and closing log name the station, but it grants nothing, because there is no account to grant it to. Whoever may use the net's Roles dialog may give or remove one.

## Schedule-level tiers

These are set on a net's schedule. Every net has one, including a one-time net, whose schedule runs once; they apply only to nets from that schedule.

<div class="table-scroll" markdown="1">

| Tier | What it is | What it grants |
|---|---|---|
| Schedule manager | The account that created the schedule (or was later handed it), shown as **Schedule Manager** on its staff tab | Everything a co-manager can do, and everything a net manager can do on every net from this schedule, whoever created it |
| Co-manager | A member of the schedule's "Authorized Net Staff" list with the co-manager flag set | Transfer schedule ownership, merge this schedule into another, archive or delete a net from this schedule, plus everything plain net staff can do |
| Net staff | A member of the schedule's "Authorized Net Staff" list, without the co-manager flag | Edit the schedule and its settings, manage the rotation and staff list, start and run nets from this schedule, and self-grant NCS or Logger by checking in (below) |
| Rotation member | Listed in the schedule's NCS rotation, whether or not they're also on the staff list | Everything plain net staff can do; rotation membership and staff membership give the same access for self-grant and running nets |

</div>

A staff or rotation entry can also name a **callsign with no account yet**. It grants nothing at all until that operator signs in with the address the schedule invited, or the schedule manager or a co-manager links their account; until then it only decides who the net credits as NCS on that operator's week. It can't be made co-manager. Linking accounts, sending invitations, and making someone a co-manager are for the schedule manager, co-managers, and admins only; plain staff can't. See [Net staff and the NCS rotation](/docs/net-managers/net-staff-and-rotation/).

"Net staff" and "rotation member" give the same access; a person can be one, the other, or both. That access covers three actions: self-granting NCS or Logger by checking in (below), starting a net, and opening the Manage Net Control Staff dialog once you hold a role there.

**Close net, Edit net, Go live, and Archive/Delete need the net's manager, an admin, or an active role on this specific net** (see the grid below): plain staff with no role yet on this occurrence take net control by checking themselves in as NCS or Logger. Import is the exception, since staff who can start a net can also backfill its log.

Each toolbar and net-card button appears only when that action would succeed for you.

## Who can create a schedule or a team {#who-can-create-a-schedule}

Any account can create a schedule or start a team, but a standard user has to clear three anti-spam limits first, each configurable from Admin > Security and each off if set to 0: the account must be a minimum number of days old (7 by default), must have already checked into a minimum number of nets (1 by default; counted under any of the account's callsigns, as on its profile), and stays under a daily cap per account (5 by default), counted separately for new schedules and new teams. An admin bypasses all three, and an admin can exempt one account from the age and net-count thresholds (not the daily cap) with the early-access button on the Users tab. A refused user can request that from the refusal message itself. This covers a single net as well as a recurring schedule: the dashboard's **+** button creates a one-time schedule behind the scenes, so it is held to the same thresholds.

## Becoming NCS or Logger by checking yourself in

An eligible operator does not need anyone to hand them a role. Checking themselves into a net can grant one, if they ask for it:

- **NCS**: any active net staff member or rotation member for that net's schedule, or the schedule's manager, checking in with the "Check in as NCS" choice, on a net where they don't already hold a role.
- **Logger**: the same population, plus the net's manager (covers the common case of a schedule's manager opening the lobby and stepping in as Logger while waiting for the scheduled NCS), checking in with "Check in as Logger."

This does not apply to a check-in someone else enters for you (only a self-check-in can grant a role), and a check-in is Standard unless NCS or Logger is chosen, so checking in normally never makes you NCS.

This does **not** depend on whether the net already has an active NCS. Several eligible staff can each claim NCS for their own desk in a large exercise.

## Teams

A team's roster has its own roles. They are held on one team at a time and don't touch the three levels above. A global Admin has no access to a team by role; in [admin mode](/docs/admins/teams-support/) an admin gets a read-only view.

**Member status**

A person's status on a team decides whether they count as a **teammate**.

<div class="table-scroll" markdown="1">

| Member status | Teammate | What it grants |
|---|---|---|
| Interested | No | Nothing. A permission held while Interested is suspended |
| Trainee | Yes | The team's page for members, and the directory while the team allows it. A permission held counts |
| Active | Yes | The same as Trainee |
| Reserve | Yes | The same as Trainee |
| Former | No | Nothing. A permission held is suspended |
| External | No | Nothing. The person may still apply to the team |

</div>

**Permissions**

<div class="table-scroll" markdown="1">

| Permission | What it covers |
|---|---|
| Team administrator | The whole team: its details, units, settings, permissions, section link, history, applications and every record. A team always keeps at least one |
| Roster manager, whole team | Every record, and applications. Not the team's details, settings, units, permissions or history |
| Roster manager, units | The records in the units the permission names, and the units under them if **Include the units under it** was ticked. The whole list is visible, but a record outside those units shows only its basics. Can't review applications |
| Library editor | The team's library: adding, changing, replacing the file of and removing items, and reading drafts and **Staff** items. Always the whole team. Gives no access to the roster, applications, settings or history |
| Equipment manager | The team's equipment list: adding, changing, retiring and restoring items, and reading serial numbers and notes. Always the whole team. Gives no access to the roster, applications, settings or history |

</div>

A title such as EC or AEC grants nothing. Only a permission does. Permissions count only while the person is a trainee, active member or reserve.

**Who may do what**

<div class="table-scroll" markdown="1">

| Action | Who |
|---|---|
| See a listed team's page and member count | Anyone, signed in or not |
| See a hidden or archived team's page | Teammates, team administrators and roster managers, leaders of a linked section team, and admins in admin mode |
| Apply | Anyone signed in, to a listed team that isn't archived, who has no record on it. An External record may apply |
| See the directory | Roster managers and team administrators; teammates; admins in admin mode |
| See the full roster | Team administrators and roster managers; admins in admin mode |
| Add a record | Team administrators and roster managers. A manager over units must put it in their units, and in no other |
| Change a record, issue a unit number, add a title or unit, invite, or confirm it | The permission holder whose scope covers the record |
| Move someone who holds a permission between Trainee, Active or Reserve and the other statuses | Team administrators |
| Read or write a staff note | The permission holder whose scope covers the record, except on their own record. Admins in admin mode can read it |
| Switch a record's email to the member's sign-in address | The member |
| Change or confirm your own record | The member. Name and callsign come from the account |
| See and change a record's issued items | The permission holder whose scope covers the record. The member sees their own, without notes, and can't change them |
| Ask to change your status, title or unit number | The member, unless Former |
| Approve or decline those requests | The permission holder whose scope covers the record |
| Review account links | The permission holder whose scope covers the record |
| Review applications | Team administrators and roster managers over the whole team |
| [Log your own time](/docs/team-leads/hours/#log-your-own-time) | Trainees, active members and reserves, while the team isn't archived |
| Correct or remove logged time | The person who logged it; team administrators; roster managers, for the people they manage |
| [Ask for a new team administrator](/docs/team-leads/setting-up-a-team/#when-the-administrators-cant-act) | Trainees, active members and reserves who aren't an administrator of the team |
| Approve or decline that request | The team's administrators; a site administrator in admin mode, after 7 days or with a reason |
| Read the [monthly report](/docs/team-leads/monthly-report/) | Team administrators and roster managers |
| Change the monthly report, mark it as submitted or reopen it | Team administrators and roster managers over the whole team, while the team isn't archived |
| Read or download the [annual CERT report](/docs/team-leads/cert-report/), on a team in Maine | Team administrators and roster managers over the whole team |
| Read or download the [section calendar](/docs/team-leads/section-calendar/) | Members and leaders of the section team |
| Create, replace or turn off the section calendar link | The section's team administrators and its roster managers over the whole team |
| Fetch the section calendar feed | Anyone with the current link |
| Read a [section report](/docs/team-leads/section-report/), type in a county, mark it as submitted or reopen it | The section's team administrators and its roster managers over the whole team. A linked team's month is in it once that team submits it, while the team shares it |
| Change team details, list or archive, delete, restore | Team administrators |
| Change settings, units and permissions | Team administrators, while the team isn't archived |
| Open [Setup](/docs/team-leads/setting-up-a-team/#setup) | Team administrators. Read only while the team is archived |
| Read the team's [decisions](/docs/team-leads/setting-up-a-team/#read-the-decisions) and the hints beside its settings | Team administrators and roster managers; admins in admin mode. Nobody can change a decision |
| Link a net or schedule to a team | Anyone who can edit the net or schedule and is a team administrator of that team, while the team isn't archived. Clearing the link needs only the right to edit it. Team administrators can also unlink it from the team page, unless it is **Team only** |
| Turn **Team only** on or off for a net or schedule | Anyone who can edit the net or schedule, while it has a team |
| See a **Team only** net on the Nets page, check in, and chat | Teammates, and the people running the net: its manager, the schedule's manager, co-managers, staff and rotation, anyone with an active NCS, Logger or Relay role on it, and admins in admin mode. They may log any station heard on the air |
| File or log traffic on a **Team only** net, raise a hand, answer its topic or poll, or add to its off-net log | The same people. A station from outside the team that net control logged can check itself out and fix its own details |
| Open a **Team only** net from its link, its schedule's page, reports or statistics | Anyone, as for any other net |
| Read the team's history | Team administrators; admins in admin mode |
| Read the team's library | **Public** items: anyone who can see the team's page. **Members** items: teammates, team administrators, roster managers, library editors, and admins in admin mode. **Staff** items: team administrators, roster managers and library editors. Drafts: team administrators and library editors |
| Read a library item's draft change and its earlier adopted versions, and adopt or discard a draft | Team administrators and library editors. Adopting and discarding need a team that isn't archived |
| Ask members to confirm they have read an adopted page or file | Team administrators and library editors, while the team isn't archived |
| Confirm you have read a library item | Teammates, for themselves, while the item asks. For a member with no account: team administrators, library editors, and roster managers over that member |
| See who has confirmed reading a library item | Team administrators, roster managers and library editors. Names need access to the team's directory. A member sees only their own |
| Read the team's open actions | Teammates, team administrators, roster managers, and admins in admin mode. Nobody outside the team, section leaders included |
| Add or change an open action | Team administrators, library editors, and roster managers for the whole team, while the team isn't archived |
| Close an open action | The same people, and the member who has it |
| See everything a member holds, and hand over their library items and open actions | Team administrators, while the team isn't archived. Permissions, activities and equipment are listed, never moved |
| Add, change, replace the file of or remove a library item | Team administrators and library editors, while the team isn't archived |
| See an item's earlier files or earlier page versions | Team administrators and library editors |
| Download a library page as a PDF | Anyone who can read the page |
| See the shared library | Anyone, signed in or not |
| Read the team's equipment list | Teammates, team administrators, roster managers, equipment managers, and admins in admin mode. Nobody outside the team |
| See equipment serial numbers and notes | Team administrators, roster managers and equipment managers |
| Add, change, retire or restore equipment | Team administrators and equipment managers, while the team isn't archived |
| Read an item's owner (name and type) and the team's list of owners | Teammates, team administrators, roster managers, equipment managers, and admins in admin mode. Nobody outside the team |
| See an item's cost, value, insurance and grant details, its ownership history and documents, its donations, and the owners' nonprofit details | Team administrators and equipment managers. Admins in admin mode read the owner names only |
| Add, change, archive or restore an owner; transfer or dispose of an item; correct a row; attach a document; record a donation; print or mark sent an acknowledgment letter; mark Form 8282 filed; download the two owner reports | Team administrators and equipment managers, while the team isn't archived |
| Give a member's own equipment item to the team | The member, while they are a trainee, active member or reserve; team administrators and equipment managers, while the team isn't archived |
| Read the team's agencies, the phone numbers and email addresses of the people there, and who may activate the team | Teammates, team administrators, roster managers, and admins in admin mode. Nobody outside the team, section leaders included |
| See an agency's agreement, its review date, and notes on agencies and their contacts | Team administrators and roster managers over the whole team; admins in admin mode |
| Add, change, archive or restore an agency, and add, change or remove its contacts | Team administrators and roster managers over the whole team, while the team isn't archived |
| Read the team's adopted radio plans and print their cards | Teammates, team administrators, roster managers, and admins in admin mode. Nobody outside the team, section leaders included |
| Read a radio plan's draft and earlier versions, and archived plans | Team administrators, roster managers and library editors |
| Write, adopt, discard, archive or restore a radio plan | Team administrators and library editors, while the team isn't archived |
| Import radio plans from a CSV file as drafts, and reverse the import | Team administrators and library editors, while the team isn't archived |
| See a team's radio plan channels first in the frequency list of a net or schedule linked to it | Teammates who can edit the net or schedule |
| Read every deployment, with everyone on it, the calls and the answers | Team administrators and roster managers |
| Read a deployment that includes you, and answer it for yourself | Teammates, and a county's leaders for their section's; answering stops when the deployment closes or the team is archived |
| Open, change, close or reopen a deployment, add people, link it, or record who asked for the team | Team administrators and roster managers over the whole team; a roster manager over units when everyone on it is in their units. Not while the team is archived |
| Send a deployment, an announcement or an incident's reminders to every county's leaders | A section's administrators and roster managers over the whole section. A county is included while its team shares its leadership |
| Read an [announcement](/docs/team-leads/announcements/) | The people it was sent to; the team's administrators and roster managers |
| Send an announcement | Team administrators and roster managers over the whole team; a roster manager over units to people in their units. Not while the team is archived |
| Delete an announcement | Whoever sent it, and team administrators |
| Record a call or an answer for someone on a deployment | Team administrators and roster managers, for the people they manage, while the deployment is open and the team isn't archived |
| See a phone number or a staff note on a deployment | Whoever sees it on that person's record |
| Read the team's [incidents](/docs/team-leads/incidents/) and its section's | Members, administrators and roster managers, and admins in admin mode. On a section's incident, a county team sees its own part only |
| Open, change or close an incident, set its periods, attach records, or choose who is reminded | Team administrators and roster managers over the whole team. Only the team that opened it changes the incident itself |
| Make an incident's nets from a schedule | The same people, if they manage the schedule or are on its staff |
| Read a team's after-action report on an incident | The team's members, administrators and roster managers; once it is sent, the section's administrators, its roster managers over the whole section, and admins in admin mode |
| Write, attach files to or send an after-action report | Team administrators and roster managers over the whole team, while the team isn't archived |
| Enter a county's after-action report for it | The section's administrators and roster managers over the whole section |
| Choose your own reminder before an incident's nets | Members, for themselves |
| Add a county's status to a section's incident | The section's administrators and roster managers over the whole section; NCS and Loggers on the section's nets for the incident; a linked team's administrators and roster managers over the whole team, for their own county |
| Plan an activity, and start one that was planned | Whoever may start an activity: teammates with an account, or team administrators and roster managers when the team limits it to staff. Not while the team is archived |
| See what's planned, and its QR code | Teammates, team administrators and roster managers. Nobody else, section leaders and admins in admin mode included |
| Say whether you're coming to a planned activity | Teammates, each for themselves, until it starts, while the team isn't archived. Everyone who reads the activity sees the answers |
| Change, cancel or put back a planned activity | Whoever planned it, team administrators and roster managers over the whole team, while the team isn't archived |
| See coming training sessions, or the courses and trainers on one activity | Whoever can see that activity |
| Change courses or trainers | Whoever may change the plan or the activity's purposes |
| Give training credit | Team administrators and roster managers over each participant's record, while the team is active |
| See who has training credit from an activity | Whoever can open the activity and read each person's training records. Other activity readers see the total |
| Remove training credit while voiding a visit | Whoever may void the visit and change that person's training records |
| Read an activity's notes, after-action report and their files | Teammates, team administrators and roster managers. Nobody else, section leaders and admins in admin mode included |
| Write an activity's notes or after-action report, and attach or remove files | Whoever is running the activity, team administrators and roster managers over the whole team, while the team isn't archived |
| See the team's year of [exercises](/docs/team-leads/exercises/), and your own count | Teammates, team administrators and roster managers. The names of who took part follow the activity's own rule |
| See how many exercises each member took part in | Whoever may read everyone's hours |
| Add an exercise's type, messages and **Counts as an exercise** | For an activity, whoever may write its after-action report. For a planned one, whoever may change it. For a net with no activity, whoever may link the net to the team |
| Add a past activity | Team administrators and roster managers over the whole team, while the team isn't archived |
| [Import past activities](/docs/team-leads/importing-past-activities/) from a spreadsheet, or reverse that import | Team administrators and roster managers over the whole team, while the team isn't archived |
| Record who asked for the team on a drill or activation | Whoever is running the activity, team administrators and roster managers over the whole team, while the team isn't archived |
| Read the team's locations by name, type and what works by radio | Teammates (the supported ones only), team administrators, roster managers, library editors, equipment managers, and admins in admin mode. Nobody outside the team, section leaders included |
| See every location, supported or not, with its address, coordinates, notes and other columns | Anyone who holds a permission on the team: team administrators, roster managers, library editors and equipment managers; admins in admin mode |
| Add, change, archive or restore a location, or import a site list | Team administrators, while the team isn't archived |
| Read the team's coverage and save a PDF or CSV | Whoever reads its locations. Teammates see supported locations with approximate positions. Staff can see all locations, full-precision positions and notes |
| Match a net's sites to the team's locations, or add, change or remove a coverage result | Team administrators, while the team isn't archived |
| Make a copy of the team's binder | Any member who is a trainee, active or reserve. It holds only what they can read |
| Choose what goes in the team's binder | Team administrators and library editors, while the team isn't archived |
| Read a team's county sheet | The team's administrators and roster managers over the whole team; and, while the link is active and the sheet is shared, the section's leaders |
| Edit or confirm a team's county sheet | Team administrators, while the team isn't archived |
| Read a section's counties, or download them | The section's administrators, its roster managers over the whole team, and admins in admin mode |
| Add, change or remove a county on a section's list | The section's administrators and roster managers over the whole team, while the section isn't archived |
| Read, search, print or download [section capabilities](/docs/team-leads/section-capabilities/) | Section administrators, roster managers over the whole section, and admins in admin mode. Member counts and EOCs each follow their own county sharing switch and active link |
| Preview a county team's shared capability counts | The team's administrators, its linked section's leaders and admins in admin mode, while the link and capability sharing are active |
| Read, print or download [section meeting attendance](/docs/team-leads/section-meetings/) | Section administrators, roster managers over the whole section, and admins in admin mode |
| Enter or remove a county's representative at a section meeting | Section administrators and roster managers over the whole section, while the section isn't archived |
| Read, copy or download the totals of [section net check-ins](/docs/team-leads/section-net-check-ins/) | Section administrators, roster managers over the whole section, and admins in admin mode |
| Read who checked in for your county on the section's nets | Members, administrators and roster managers of the linked team, and admins in admin mode |
| Change the questions on the status board | Section administrators and roster managers over the whole section, while the section isn't archived |
| Preview a county team's shared meeting attendance | The team's administrators, its linked section's leaders and admins in admin mode. Attendance appears while the link and the team's share are active |
| Read, print or download every county's exercises | Section administrators, roster managers over the whole section, and admins in admin mode. A county's appear while its link and share are active |
| Preview a county team's shared exercises | The team's administrators, its linked section's leaders and admins in admin mode, while the link and the team's share are active |
| Add the team's locations to a net's sites | Anyone who holds a permission on the net's team and may edit the net |
| Add, change or retire a shared reference | Site administrators in admin mode |
| Download the Directory | Anyone who may see it, except an admin in admin mode |
| Download the Full roster | Team administrators and roster managers, limited to their scope |
| Download my record | The member, on their own record |
| Ask a section team for a link, or end one | Team administrators of a team that isn't a section team |
| Accept, decline or end a link | Team administrators of the section team |
| See a section team's links | Team administrators of the section team, and admins in admin mode. Its other members see the accepted links to teams whose page they can open |
| Preview what a section sees | Team administrators and the section's leaders; admins in admin mode |

</div>

While a team is archived, nobody can change its roster, settings, units, permissions, library, open actions, agencies, radio plans, deployments or locations, review applications, or edit a record, and members can't edit their own. A team administrator can still restore it. See [Team leads](/docs/team-leads/) for how each of these works.

## The grid

Read this as: given the row's action, which of the columns can do it. "Net manager" and "Admin" can do everything in this grid except see who is watching a net, which a net manager can do only while holding NCS on it; they're included to show the rows where somebody *else* also can.

<div class="table-scroll" markdown="1">

| Action | Standard participant | Net staff / rotation member | Co-manager | Active NCS | Active Logger | Active Relay | Net manager | Admin |
|---|---|---|---|---|---|---|---|---|
| Check into a net, or log another callsign's check-in | Yes¹ | Yes¹ | Yes¹ | Yes | Yes | Yes¹ | Yes | Yes |
| Become NCS by checking yourself in | No | Yes | Yes | — | No | No | No² | No⁷ |
| Become Logger by checking yourself in | No | Yes | Yes | No | — | No | Yes | No⁷ |
| Edit or delete another station's check-in | No | No | No | Yes | Yes | No | Yes | Yes |
| Change net settings, upload a net logo | No | No | No | Yes | No | No | Yes | Yes |
| Start a net (draft/scheduled to lobby or active) | No | Yes³ | Yes³ | Yes | No | No | Yes | Yes |
| Go live (lobby to active) | No | No | No | Yes | No | No | Yes | Yes |
| Set or clear the active frequency | No | No | No | Yes | Yes | No | Yes | Yes |
| Close the net, undo closing it, or reopen it within 24 hours | No | No | No | Yes | Yes | No | Yes | Yes |
| Import check-ins from a CSV | No | Yes³ | Yes³ | Yes | Yes | Yes | Yes | Yes |
| Archive or delete a net | No | No | Yes | Yes⁴ | No | No | Yes | Yes |
| Claim NCS (recovery, only when none is assigned) | No | No | No | — | No | No | Yes | Yes |
| Email a net's subscribers or staff | No | No | Yes | No | No | No | Yes | Yes |
| Assign or remove net roles (Manage Net Control Staff dialog) | No | No⁵ | No⁵ | Yes⁵ | Yes⁵ | No | Yes | Yes |
| Step down your own active NCS role | — | — | — | Yes⁶ | — | — | — | — |
| Mute a station net-wide in chat | No | No | No | Yes | Yes | No | Yes | Yes |
| Remove and block a station from the net | No | No | No | Yes | Yes | No | Yes | Yes |
| See who is watching a net without checking in | No | No | No | Yes | No | No | No¹⁰ | Yes |
| Record which stations another station can hear (coverage logging nets only) | No⁸ | No⁸ | No⁸ | Yes | Yes | Yes | Yes | Yes |
| Log off-net activity for any station, on the ICS-309 without review | No⁹ | No⁹ | No⁹ | Yes | Yes | Yes | Yes | Yes |
| Accept, reject, or change a station's off-net entry | No | No | No | Yes | Yes | No | Yes | Yes |
| Read a net's drill plan and mark its messages sent | No | Yes | Yes | Yes | Yes | Yes | Yes | Yes |
| Write, change, or rate a net's drill plan | No | No | No | Yes | No | No | Yes | Yes |
| Edit the schedule, rotation, or staff list | No | Yes | Yes | — | — | — | Yes | Yes |
| Transfer schedule ownership | No | No | Yes | — | — | — | Yes | Yes |
| Merge one schedule into another | No | No | Yes | — | — | — | Yes | Yes |

</div>

1. Only when the net allows self check-in. When a net has self check-in turned off, adding any check-in (your own or another callsign's) requires an active NCS or Logger role, the net's manager, an admin, or an explicit, eligible self-grant request (the row above). A [**Team only**](/docs/net-managers/creating-a-net/#keep-a-net-to-its-team) net also refuses anyone who is neither on its team nor running the net.
2. The schedule's manager can, since they count as its net staff. Someone who is a net's manager only because they created it by hand, and who is not on that schedule's staff, cannot; they can still become NCS the ordinary way (an existing NCS/Logger assigns them the role, or Claim NCS if none exists).
3. Active net staff on that net's schedule specifically, even with no per-net role assigned yet, and equally anyone in that schedule's NCS rotation. Start gets you as far as the lobby; taking the net from lobby to active needs NCS, so whoever starts it usually checks themselves in as NCS next.
4. Archiving, deleting, cancelling, and restoring a net need an active NCS role on this specific net, or being the schedule's manager or an active co-manager for a net created from a schedule. A Logger cannot do any of these four.
5. Being net staff, a rotation member, or a co-manager is not enough by itself for this one: you also need an active NCS or Logger role on this specific net. An NCS or Logger handed the role directly, with no staff or rotation membership on that schedule, cannot reassign roles either. You need both.
6. Blocked if you are the only active NCS on a net that is currently active; assign someone else first.
7. Being an admin does not help on these two rows. Self-grant on check-in is drawn from the schedule's own staff and rotation, and an admin is in neither. An admin can assign themselves the role in the Manage Net Control Staff dialog.
8. Anyone checked in can record what their own station hears, unless the net's manager turned off **Allow stations to self-report**. Recording it for somebody else needs an active NCS, Logger, or Relay role on this net; schedule staff and co-managers take one by checking in as NCS or Logger first. See [Station coverage](/docs/net-control/station-coverage/).
9. Anyone signed in and checked into the net can log their own off-net activity. It waits for an active NCS or Logger, or the net's manager, to accept it before it goes on the ICS-309. See [Logging off-net activity](/docs/net-control/off-net-log/).
10. Only while holding an active NCS role on that net, like anyone else. The list names signed-in stations; a station that turned on **Hide my callsign while watching a net** in its profile is counted, not named, and guests are only counted. See [Who's watching](/docs/net-control/logging-check-ins/#whos-watching).

For who gets emailed about a role or a net's lifecycle, see [Emails we send](/docs/reference/emails/).
