---
title: Glossary
summary: Words this site uses in a particular way, including a few that mean something slightly different in ECTLogger than they do on the air.
kind: Reference
audience: Everyone
owner: KC1JMH
revised: 2026-12-22
review_by: 2027-09-19
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/reference/glossary/
---

# Glossary

This isn't an amateur radio primer. It assumes you already know what a net, a repeater, and a callsign are. It's here for the words ECTLogger itself uses in a specific way, and for the handful of standard traffic-handling terms this site refers to without re-explaining every time.

**2nd NCS**
: Not a separate assignable role. The label the check-in list uses for any active NCS beyond the first one assigned, for as long as the first is still checked in. See [Station statuses](/docs/reference/station-statuses/).

**Active frequency**
: The one frequency, among a net's several, that NCS has marked as the one everyone should currently be listening to. Stations checked in on it get a highlighted badge in the check-in list.

**Authenticated net**
: A net with the authenticated-nets toggle on, letting NCS or Logger compare a checked-in station's live TOTP code (the same six-digit code their authenticator app shows) against the code ECTLogger computes, to confirm over the air that the operator is who they claim to be. Requires the station's own account to have two-factor authentication enrolled; a station with no account, or no TOTP set up, can't be verified this way.

**Bulk add**
: The button (sometimes called "speed entry") that accepts several check-ins typed as one line of semicolon-separated, comma-delimited fields. See [Speed entry syntax](/docs/reference/speed-entry-syntax/).

**Check-out**
: Setting a station's status to Out. Does not remove it from the map, the report, or the log; see [Station statuses](/docs/reference/station-statuses/).

**Co-manager**
: A member of a schedule's staff list with an elevated flag, on top of everything plain net staff can do: transferring schedule ownership, merging the schedule into another, and archiving or deleting a net from that schedule. See [Roles and permissions](/docs/reference/roles-and-permissions/).

**Demo traffic**
: Traffic explicitly marked as throwaway test data. Excluded from reminders, from ICS-309 and net report output, and from summary counts; deletable by its creator or an admin regardless of what's already been logged against it. Contrast with drill traffic below.

**Drill traffic**
: Traffic marked as simulating a real incident for practice. Unlike demo traffic, drill traffic is treated exactly like the real thing everywhere: the same reminder ladder, the same append-only chain of custody, the same appearance in exports. The label exists only so an after-action review can tell it apart from an actual activation.

**EOC (Emergency Operations Center)**
: The place an agency, such as a county EMA, coordinates its response from during an incident, and where ARES operators are often posted. In ECTLogger it is one of a net's site types, kept apart from **Official office** because an agency's everyday office is not always where its EOC opens. See [Sites](/docs/net-managers/sites/).

**Equipment manager**
: A permission on a [team](#team) that lets someone add and change the team's equipment list. It gives no access to the roster. See [Team equipment](/docs/team-leads/equipment/).

**Frequency chip**
: The small badge for each of a net's frequencies, shown across the top of the check-in list. Click one to claim it as the frequency you're monitoring (click it again to release it), or Ctrl+click to filter the check-in list to just that frequency.

**Grid square**
: A Maidenhead locator (for example `FN43mr`), a compact way to specify a location that ECTLogger's map can parse directly, with no geocoding needed. See [Location formats](/docs/reference/location-formats/).

**ICS-205**
: FEMA's Incident Radio Communications Plan form: each radio channel on an incident, its function and assignment, its frequencies and tones, and special instructions. A net builds one when **Build an ICS-205** is on in its Communication Plan tab; signed-in viewers open it from **Reports**. See [The ICS-205 radio plan](/docs/net-managers/reports-and-exports/#the-ics-205-radio-plan).

**ICS-213**
: FEMA's General Message form, one of the formal traffic types ECTLogger can log and export alongside the ARRL Radiogram and RRI strips.

**ICS-214**
: FEMA's Activity Log form: what a unit did, who was assigned, and when the notable things happened. Net control opens a closed net's ICS-214 from **Reports**, already filled in from the net's log. See [The ICS-214 activity log](/docs/net-control/ics-214/).

**ICS-309**
: The ICS 309 Communications Log, the community form ARES groups use (rev. Dec 2017; FEMA does not publish an ICS 309), and the format a net's closure log can be exported in, listing every check-in (except In person ones) and message in a standard incident-management layout instead of ECTLogger's plain log. It also lists traffic handled on the net and accepted off-net log entries.

**Off-net log**
: A net's record of what its stations did away from the net, such as a check-in to another net or a Winlink message sent to another county. Each accepted entry is a line on the net's ICS-309. See [Logging off-net activity](/docs/net-control/off-net-log/).

**Library editor**
: A permission on a [team](#team) that lets someone add, change and remove items in the team's library. It gives no access to the roster. See [The team library](/docs/team-leads/library/).

**Lobby**
: The staging state a net sits in before it officially starts. Stations can check in while a net is in the lobby, but the net isn't yet ACTIVE. A lobby can be opened by a human or, if the schedule allows it, automatically ahead of the scheduled start time.

**Logger**
: The per-net role that assists NCS with logging check-ins and traffic. See [Roles and permissions](/docs/reference/roles-and-permissions/).

**Member status**
: Where a person stands with a team: Interested, Trainee, Active, Reserve, Former or External. Trainee, Active and Reserve make someone a teammate. The others grant nothing. See [Roles and permissions](/docs/reference/roles-and-permissions/#teams).

**NCS (Net Control Station)**
: The per-net role that runs the net. A net can have more than one active NCS at once; see 2nd NCS above and [Roles and permissions](/docs/reference/roles-and-permissions/) for who can hold it.

**Net**
: One radio session, with its own check-in list, chat, and log, moving through the lifecycle Draft, Scheduled, Lobby, Active, and Closed (or Cancelled, for one that never happens).

**Net manager**
: The account a net or a schedule belongs to, shown as **Net Manager** on its card and as **Schedule Manager** on a schedule's staff tab. On a net from a schedule, the schedule's manager manages the net too, even when someone on the staff created that net by hand and so owns it. It is a standing responsibility for the net series, not a job on the air: the manager holds the settings, receives the log, and is very often not the person running tonight's net as NCS. See [Roles and permissions](/docs/reference/roles-and-permissions/).

**Net staff**
: An operator listed on a schedule's "Authorized Net Staff" roster, distinct from being in the NCS rotation, though a person is often both. See [Roles and permissions](/docs/reference/roles-and-permissions/).

**Participants only**
: A net for the stations taking part in an event or incident, such as a drill's deployed teams, marked with a red label beside its status. Self check-in can stay open; net control removes and blocks anyone else. Not to be confused with a **closed** net, which is one that has ended.

**Paused net**
: An active net with an NCS assigned, where every assigned-active NCS is currently absent (stepped away, checked out, or otherwise not present) with nobody covering. A net with no NCS assigned at all is not "paused"; that's an unstaffed net, a different situation.

**Radiogram**
: The ARRL's standard formal message format for amateur traffic handling: the classic numbered-preamble message form.

**Recheck**
: Not a status. What happens when a callsign already checked into the net checks in again. The recheck is logged as a check-in of its own, with its own time, rather than an update to the first. The check-in list keeps one row for the station at each place, with its check-ins in the row's timeline. See [Station statuses](/docs/reference/station-statuses/).

**Relay**
: Both a per-net role (a station that checks in others NCS can't hear directly) and a station status (reporting yourself as relaying); see [Station statuses](/docs/reference/station-statuses/) for how the two interact.

**Roster manager**
: A permission on a [team](#team): keeps the records of its roster, over the whole team or over chosen units. It is separate from a title, and from a schedule's staff. See [Roles and permissions](/docs/reference/roles-and-permissions/#teams).

**Rotation**
: The ordered list of operators a schedule cycles NCS duty through automatically, week to week.

**RRI strip**
: A short, fixed-field, slash-delimited message format published by Radio Relay International, used for things like structured weather observations (`WXOBS`), distinct from a full Radiogram, and imported/exported in its own compact form.

**Schedule**
: A recurring template that a net can be created from. The rotation, staff list, default settings, and recurrence rule all live on the schedule, not on any one net it produces.

**Section team**
: A team that county or district teams report to. A team asks a section team for a link, and once the section accepts, the section's leaders see the leadership and member list the team chooses to share. It is chosen when a team is started and can't be changed. See [Setting up a team](/docs/team-leads/setting-up-a-team/#link-to-a-section-team).

**Shared library**
: A list of public documents from other organizations, each a link, that every team can pin to its own library. Anyone reads it; a site administrator in admin mode keeps it. See [Supporting a team in admin mode](/docs/admins/teams-support/#keeping-the-shared-library).

**Site**
: A place a net's stations deploy to, such as a shelter, an EOC or an aid station, set up by the net's manager. Net control picks one in the check-in form's Site box (along with Home, Field Deployed, and Traveling), and checking a station in at a different one checks it out of the first. See [Sites](/docs/net-managers/sites/) and [Stations at sites](/docs/net-control/stations-at-sites/).

**Team**
: A roster of people, such as an ARES, RACES, CERT or SKYWARN team, kept under **Teams** in the top bar. A team isn't a schedule's staff or its NCS rotation, which belong to a [schedule](#schedule), and a person can be on both. See [Team leads](/docs/team-leads/).

**Team only**
: A net linked to a [team](#team) that only the team's members, and the people running it, can check into and chat on. It's left off the Nets page for everyone else, though anyone with the link can read it. See [Keep a net to its team](/docs/net-managers/creating-a-net/#keep-a-net-to-its-team).

**Team administrator**
: A permission on a [team](#team) that manages the whole team: its details, units, settings, permissions, section link, history, applications and every record. A team always keeps at least one.

**Traffic**
: Formal message handling (Radiograms, ICS-213s, and RRI strips) logged, relayed, and tracked through delivery on a net that has the traffic feature turned on. See [Emails we send](/docs/reference/emails/) for the reminder emails that come with it.

**Unit**
: A group inside a team, such as a district or a town, kept in a tree up to three levels deep. A record can be in several units, with one marked primary. A roster manager can be limited to some units. Not the same as a *unit number*, which is an agency's number for a volunteer and is never issued twice. See [Setting up a team](/docs/team-leads/setting-up-a-team/#units-and-their-levels).
