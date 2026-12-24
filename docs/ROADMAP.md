---
title: Roadmap
summary: What is planned, what is being considered, and what was found along the way. Not a promise of dates.
kind: Explanation
audience: Everyone
owner: KC1JMH
revised: 2026-12-20
review_by: 2027-09-19
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/ROADMAP/
---

# Roadmap

*Last updated: 2026-12-23*  
*Compiled from user feedback: AA1GM, KC1UIX, W1BKW, W1MTW, N1GSK, N1KWG, NA1T, KC1JMH*

## At a glance

This page lists what may come to ECTLogger next. It is a list of intentions, not a schedule, and nothing here has a promised date. Each feature name below jumps to its full plan further down. Things that already shipped are removed from this page; the [changelog](CHANGELOG.md) is where to find those.

| Feature | What it means for you | Stage | Design notes |
|---|---|---|---|
| [Team Management (Teams)](#team-management-module) | Roster, readiness, equipment custody, deployments, and incident planning for an ARES or SKYWARN team, with nets and activities counted toward the team's ARES reporting. A Section Emergency Coordinator sees every county's sheet, calendar and monthly report in one place. | Planned | [Design notes](https://github.com/bradbrownjr/ectlogger/blob/main/docs/concepts/TEAM-MANAGEMENT-NOTES.md) (hub; also [callouts](https://github.com/bradbrownjr/ectlogger/blob/main/docs/concepts/TEAM-ACTIVATION-CALLOUTS.md), [assets](https://github.com/bradbrownjr/ectlogger/blob/main/docs/concepts/TEAM-ASSETS-CUSTODY.md), [incident planner](https://github.com/bradbrownjr/ectlogger/blob/main/docs/concepts/TEAM-INCIDENT-PLANNER.md)) |
| [Team binder](#team-binder) | Print your team's information as a binder, or save it as one PDF, for when there's no internet or power. | Designing | — |
| [Check-ins without a connection](#check-ins-without-a-connection) | Keep logging check-ins when your connection drops. They wait on your device and send when it comes back. | Designing | — |
| [Public Service Event Support](#public-service-event-support) | Run a parade, race, or other public event with posts, volunteer shifts, and tactical callsigns, all in one place. | Designing | [Design notes](https://github.com/bradbrownjr/ectlogger/blob/main/docs/concepts/PUBLIC-SERVICE-EVENTS.md) |
| [Optional supporter page (Ko-fi)](#supporter--funding-integration) | A hosted instance can show a Support page and credit the people who help pay for it. | Planned | — |
| [Listen to a net](#net-audio) | Listen to a net's audio from its page, or follow a link to where it's streamed. | Designing | — |
| [Net View usability](#net-view-usability) | Tell "stepped away" apart from "did not answer when called", and see a row flash when a station returns. | Planned | — |
| [Reopening a closed net](#reopening-a-closed-net) | Bring back a net that was closed by mistake, or closed automatically while it was still running. | Planned | — |
| [Radiogram and form updates](#radiogram-and-form-updates) | Radiograms follow the 2026 RRI rules, the ARL message texts match ARRL's current list, and information strips stop splitting a prompt in two. | Planned | — |
| [QRZ callsign lookup](#qrz-callsign-lookup) | Fill in a station's name and location from QRZ.com when it checks in, on nets that turn it on. | Designing | — |
| [Net Report Builder and coverage statistics](#net-report-builder-and-coverage-statistics) | One report per net, with sections you can switch on or off, and a count of how well a drill covered each location and channel. | On hold | — |
| [Participation scoring](#participation-scoring) | Earn a point for each way you take part in a net, such as voice and digital, and see the totals across a schedule's nets. | Designing | — |
| [Incident log and situational awareness feed](#incident-operations-log--situational-awareness-feed) | Log what you hear once, then get an ICS-214, a spreadsheet row, and a chat post from it. | Designing | [Design notes](https://github.com/bradbrownjr/ectlogger/blob/main/docs/concepts/TEAM-INCIDENT-PLANNER.md) |
| [Agency liaison access](#agency-liaison-access) | Give a served agency's staff a limited account for one incident, with no view of your roster. | Designing | — |
| [Account deletion and erasure](#account-deletion-anonymization--right-to-erasure) | Deleting an account keeps the net history intact, and a separate action erases personal data on request. | Designing | — |
| [Offline-capable web app](#offline-capable-web-client-pwa) | Open the app and run a net with no connection at all, even after a reload. Check-ins through a dropped connection come first, as their own item above. | Long-term | — |
| [Desktop app](#native-desktop-client) | A standalone net control program for Windows, macOS, and Linux. Likely replaced by the offline web app. | Long-term | — |
| [Terminal and packet client](#tui--packet-client) | Run a net from a text terminal, or over a slow packet radio link. | Long-term | [Design notes](https://github.com/bradbrownjr/ectlogger/blob/main/docs/concepts/TUI-PACKET-CLIENT.md) |
| [Terminal over SSH](#ssh-hosted-tui) | Run `ssh ectlogger.us` and use a text version of the app with nothing to install. | Long-term | [Design notes](https://github.com/bradbrownjr/ectlogger/blob/main/docs/concepts/SSH-HOSTED-TUI.md) |
| [Self-hosting enhancements](#self-hosting-enhancements) | A ready-made Docker image, moving net templates between servers, and staying useful if the hosted server is down. | Long-term | — |
| [Behind-the-scenes groundwork](#milestone-2--longer-term--architectural) | Database and time handling work that nobody sees, but that lets the site grow. See Database Migration Path, UTC-Aware Datetime Hardening, and MUI Upgrade under Milestone 2. | Long-term | — |
| [Auto-check-in for subscribed stations](#backburner-ideas) | Be checked in automatically on nets you subscribe to, if both the net and you opt in. | Backburner | — |
| [Net trivia](#trivia-integration) | Pose a trivia question to a station during a net and log the answer. | Backburner | — |

**Stages:** *Planned* means the idea is settled and waiting its turn. *Designing* means the approach is still being worked out, with open questions. *On hold* means it was started or approved and then paused. *Long-term* means a large piece of work that depends on other things first. *Backburner* means a good idea that is not worth building right now.

**Reading the item headings below:** 🐛 broken behavior, 🔧 polish to something that already works, ✨ a new capability, 🔬 needs investigating before it can be scoped.

---

## Milestone 1 — Medium-term

*Meaningful new capabilities that don't require architectural changes.*

### Team Management Module

**✨ Teams — ARES/SKYWARN team roster, readiness, equipment custody, callouts, and ARRL Form 2 support** *(KC1JMH)*
**Docs:** team-leads (new path), operators (joining a team, your team record), admins (support access in admin mode), reference (team stages and permissions, glossary, emails).

Full spec and design notes, in four interlinked documents. The hub is the entry point; section numbers are global across all four:

- [`TEAM-MANAGEMENT-NOTES.md`](https://github.com/bradbrownjr/ectlogger/blob/main/docs/concepts/TEAM-MANAGEMENT-NOTES.md) — hub. Problem, scope, personas, user stories, data model, permissions, privacy, guided setup and the policy register, phase overview, references. Phases M0, M1, M1B, M2, M3, M4.
- [`TEAM-ACTIVATION-CALLOUTS.md`](https://github.com/bradbrownjr/ectlogger/blob/main/docs/concepts/TEAM-ACTIVATION-CALLOUTS.md) — activation authority and PACE, the tag board, optional SMS, procedure library. Phases M1A, M3B.
- [`TEAM-ASSETS-CUSTODY.md`](https://github.com/bradbrownjr/ectlogger/blob/main/docs/concepts/TEAM-ASSETS-CUSTODY.md) — asset register, kit manifests, custody, maintenance, SWR sweeps. Phase M3A.
- [`TEAM-INCIDENT-PLANNER.md`](https://github.com/bradbrownjr/ectlogger/blob/main/docs/concepts/TEAM-INCIDENT-PLANNER.md) — plan context, requirements, staffing integration, ICS package. Phases M5, M6.

Summary: a new **Teams** section (menu between Schedule and Stats) to replace spreadsheet-based ARES/SKYWARN team tracking with a role-controlled, self-service platform. Members manage their own profiles; team managers handle roster, approvals, and reporting. Net participation rolls up to team records. Designed to facilitate ARES Form 2 and EMA hour reporting.

The concept has since grown well past a roster. It now also covers station capabilities and demonstrated readiness, team equipment inventory and custody, per-item maintenance and antenna sweep records, versioned procedures and PACE plans, radio and optional SMS callouts, a tag board for presence accountability, task books and training schedules, deployment packets and personnel accountability, and a communications-planning layer that shares the Events staffing workflow. It is the largest single feature proposed for this app.

**The tag board (phase M1A) is the cheapest operationally useful piece and should ship right after the roster.** The app currently has no way to record who is physically where unless a net is running, and a net check-in records a station being on the air, not a person being in a place — a non-radio volunteer or an unlicensed helper has no reason to be in a net log at all but still has to be accounted for. A tag board answers "who is where" with no net, no event, no plan, and no radio. It depends on M1 alone. See `TEAM-ACTIVATION-CALLOUTS.md` section 5.19. Its one hard invariant: **a tag never creates a check-in and a check-in never creates a tag**, and nobody is ever automatically tagged out. M1A also feeds the served agency's attendance records from the board. Cumberland County EMA collects attendance on a custom local participant roster (not ICS-211, though EMPG's cost match is why it asks for name, date, times, and activity), and every sheet is then **transcribed into a master spreadsheet holding every team's attendance** — so the retyping is the real cost, and exporting the board's own rows in the agency's column mapping is the real deliverable; the rendered paper sheet is the secondary one. Three things make it non-trivial, all designed rather than deferred: round-trip travel time is carried alongside a presence duration and never added to it, re-exporting a board must read as a re-run rather than silently doubling rows in a spreadsheet this app cannot see, and the agency staff filling half the room are recorded as external participants without joining the roster.

**Guided setup for the EC standing the team up (phase M1B).** This module silently defaults roughly two dozen per-team policy decisions the moment a team record is created — whether the en-route tag state exists, who may open a tag board, how long whereabouts detail is retained, what the organizational levels are called, which training rules apply. A default nobody was shown is not a policy. M1B adds a **policy register** listing every one of those settings with its value, its default, and the section that governs it, plus a catalog of **sourced ICS and ARES hints** attached to the decisions they bear on. Three rules make it safe: setup is always skippable and a team that never opens it works on safe defaults; a hint may never block a save, disable a field, or be consulted by a permission check; and each hint states whether its source *requires*, *recommends*, *delegates*, or merely *exemplifies* — never collapsing those four, because rendering a delegated question as a requirement invents a national standard that does not exist. The register itself is M1 schema (a setting added after teams exist is a migration plus a guess); M1B is the stepper, the catalog, and the decision log over it. See `TEAM-MANAGEMENT-NOTES.md` section 5.20.

Also carries the Teams-dependent half of "can hear" station-to-station coverage logging (shipped 2026-08-02, see `CHANGELOG.md`) — named team locations (shelters, EOCs), location-to-location coverage, and Coverage Assessment reporting for team managers. See `TEAM-MANAGEMENT-NOTES.md` section 5.6; the per-net capture it builds on has already shipped and is not blocked by this module.

**Phases and model assignment.** The concept's section 10 is authoritative and carries the exit criteria; this is the index. Phase labels are **M0-M6 (plus M1A, M1B, M1C, M3A, M3B), phases of this module** — not roadmap tiers. "Teams phase M3" is unambiguous; "Milestone 3" is not, since this whole module is one item on this page.

One tier for a module this size is wrong in both directions: it overpays for the mechanical parts and underinvests in the six places where a silent bug is expensive. The split follows **Opus writes the schema and the invariants, Sonnet builds against them, Haiku fills in repeated instances of an established pattern.**

| Phase | Delivers | Model |
|---|---|---|
| M0 | Discovery: data dictionary, permission matrix, sample import, pilot scenarios | Human conversation with **Opus**; not an implementation task |
| M1 | Team/unit records, membership lifecycle, scoped grants, audited claims, the policy register and its defaults | **Opus** schema, permission helper, and register; **Sonnet** UI/CRUD; **Opus review gate** |
| M1A | Tag board: presence occasions, tag in/out, places, live view, guarded close | **Opus** presence state model and its relation to the canonical hours sources; **Sonnet** board UI, tagging, live updates, exports; **Opus review gate on the presence model**. Depends on M1 alone |
| M1B | Guided team setup, doctrine hint catalog, policy decisions, SOP-draft export | **Sonnet** throughout — a stepper over an existing settings table, a read-only catalog, and a decision log are established patterns here; **Haiku** for further hint entries once the four-strength shape is verified. Depends on M1 alone |
| M1C | Section coordinator tools: one information sheet per county, a section directory, EOC radio capabilities, a section calendar, the opening status report, the exercise year, and the monthly roll-up for ARRL Form 4 | **Opus** for what crosses from a team to its section, EOC stations, and the roll-up; **Sonnet** for the sheets, directory, calendar, status board, and exercise year; **Opus review gate on the section's read access**. The first two packages depend on M1 alone; each later one names what it waits for |
| M2 | Intake, assisted maintenance, CSV import catalog, freshness/reminders | **Opus** import/identity engine; **Sonnet** forms and batch UI; **Haiku** template and field-guide files; **Opus review gate on commit path** |
| M3 | Training, task books, station configurations and capabilities, roster search | **Opus** capability model and match semantics; **Sonnet** catalogs, views, exports; **Haiku** additional saved views |
| M3A | Asset register, kits, custody, maintenance schedules, SWR sweeps | **Opus** containment and the checkout transaction; **Sonnet** registration, manifests, queues; **Opus review gate on handoff** |
| M3B | Procedures, PACE cards, alert stages, radio callouts; then optional Twilio SMS | **Sonnet** for everything except SMS; **Opus** for consent, check-at-send, and webhook validation; **Opus review gate on the webhook** |
| M4 | Net/team association, participation attribution, report adapters, coverage | **Opus** attribution rule (time handling, now over **three** canonical actual-time sources: net check-in, Events shift, and M1A tag); **Sonnet** adapters, exports, coverage rollups |
| M5 | Plan objectives, requirements, candidate matching, reservations, packets | **Opus** reservation conflict model (reuse M3A's answer); **Sonnet** wizard and Events wiring |
| M6 | Reviewed ICS-202/204/205/205A package, versioning, after-action actions | **Sonnet** reusing Events builders; **Haiku** additional form mappings |

**M1-M3 are the membership MVP** and independently replace the spreadsheet. **M1A is the shortest path from a roster to something a team can run an activation with**, and needs nothing but M1. **M1B is the cheapest useful thing for the person standing the team up**, and is almost entirely content and forms over a register M1 already had to build. M1A, M1B, M3A, and M3B are each independently shippable and depend on none of the others. Only M5 and M6 require Events.

**Sequencing against the prerequisites above.** Teams tables are Alembic revisions (adopted 2026-12-06, see DEVELOPMENT.md "Database Migrations"). *UTC-Aware Datetime Hardening* should land first — Teams adds dozens of dated columns, and adding them naive means they join the sweep that item exists to end. It does not block M0, which is pure discovery and can start any time.

---

#### Build Plan

The phase table above says what each phase delivers and which tier should build it. This is the execution index: the same work broken into packages small enough to hand to one sub-agent in one sitting, each with its model, its thinking level, and the specific sections it needs to read. Section 10 of `TEAM-MANAGEMENT-NOTES.md` remains authoritative for exit criteria; nothing below replaces them, and where this index and a phase's exit criteria disagree, the criteria win.

Package IDs are stable and are meant to appear in commit messages and branch names. `M1A-3` means the same thing a year from now, and a phase that gains a package appends rather than renumbering.

**Before package one.** Three things are true before any of this starts, and none of them is negotiable by a sub-agent that does not know about them:

1. *UTC-Aware Datetime Hardening* has landed, and every Teams table is an Alembic revision (`backend/alembic/versions/`). Teams adds dozens of dated columns; adding them naive means they join the sweep that item exists to end.
2. M0 has exited. Its output is the specification every later package is measured against, and it is a conversation, not an implementation task.
3. All of it lands on a long-running `feature/teams` branch per the Long-Running Feature Branches rules in `.github/copilot-instructions.md`: every phase is commits on that branch, beta tests from the branch, and the merge to `main` happens only once beta confirms. No changelog entry is written until that merge deploys to production, dated for the actual deploy day. Incidental bug fixes made to get a phase shippable are not separate changelog items.

**What a package prompt contains, and what it must not.** The four concept documents run about 2,700 lines. Pasting the set into every sub-agent prompt is the largest avoidable cost in this module, and it also buries the two paragraphs that actually govern the work. The Reads column below names the sections a package needs; the prompt carries those sections, not the set. Section numbers are global across the four documents, so a bare section number resolves through any of their Document Maps. Alongside the named sections, every prompt regardless of tier carries:

- **The four standing rules from section 10** — never invent a fact to fill a blank, never let one workflow grant another's authority, reuse before adding, stop at the phase boundary. They are short, and they are precisely the assumptions a model reading one section in isolation will otherwise make.
- **The one invariant this package must not break**, written as a single sentence. If it takes a paragraph, the package is two packages.
- **The exit test that proves it**, lifted from the phase's exit criteria.
- **The codebase pattern it builds against, named rather than explained** — `DEVELOPMENT.md` "Backend router-split (facade) pattern", `permissions.py`, `ConnectionManager`, the migration template. Naming a pattern the agent can read costs a line; describing it costs a page and drifts from the code.

A package that cannot be briefed this way is too large. Split it.

**M0 — Discovery.**

| # | Package | Model | Think | Reads |
|---|---|---|---|---|
| M0-1 | Data dictionary, permission matrix, sample import and mapping, pilot scenarios, prioritized report/form checklist | Opus, in conversation | ultrathink | 10 (M0), 11 |

**M1 — Team and Membership Foundation.** The foundation every other phase builds on, and the one place where a quiet mistake is unrecoverable rather than expensive.

| # | Package | Model | Think | Reads |
|---|---|---|---|---|
| M1-1 | Schema: team, unit, membership, grant, claim, audit, and the policy register with every default it decides | Opus | ultrathink | 6.1, 6.2, 5.2, 5.8, 5.20 |
| M1-2 | Team permission helper: scoped grants, unit delegation, field-level read/write, lifecycle suppression | Opus | ultrathink | 7, 8, 5.2 |
| M1-3 | Additive migrations valid on both upgraded and fresh installations | Sonnet | think hard | 6.1, migration template |
| M1-4 | Router facade plus membership and application lifecycle endpoints, written against the helper | Sonnet | think | 5.2, 5.3 |
| M1-5 | Teams navigation, discovery and privacy settings, roster, member detail, manager-created records | Sonnet | think | 5.1, 5.7, 5.8 |
| M1-6 | Audited record claims, concurrency checks, core export and retention controls | Sonnet | think hard | 5.3, 8 |
| M1-G | **Gate:** the permission helper, probed directly through the API with revoked grants and altered team identifiers | Opus | ultrathink | 7, 8, release checklist |
| M1-7 | Delete a team (Brad, 2026-12-18; after v2): for a team someone tried out and doesn't want, or wants to start over. Team admins only, confirmed by typing the team's name; held for a grace period in which it can be restored, then purged; what to purge derived from the models' foreign keys like `purge_net`, never a hand list; linked nets and schedules are unlinked and kept; uploaded files removed after commit; logged in the activity log | Opus | think hard | 5.20, 8 |
| M1-8 | Team creation follows the schedule creation limits (Brad, 2026-12-18; ships with v2): the same account-age and net-participation minimums and the same admin early access, from one shared check in `templates_core.py::check_schedule_creation_eligibility` generalized rather than copied; the daily limit counts teams separately from schedules; New team asks first and offers Request early access like New schedule; the walkthrough, early-access emails and the admin settings say nets and teams | Sonnet | think | 5.20 |

**M1A — Tag Board and Presence Accountability.** Depends on M1 alone and is the shortest path from a roster to something usable on activation day.

| # | Package | Model | Think | Reads |
|---|---|---|---|---|
| M1A-1 | Presence state model and its relationship to `CheckIn` and the Events shift; the board and tag invariants | Opus | ultrathink | 5.19, 5.5, 6.1 |
| M1A-2 | Named `TeamLocation` records pulled forward from M4, names only, no coverage | Sonnet | none | 5.6 (named locations) |
| M1A-3 | Board open and guarded close with keeper handover; tag in and out; assisted tagging carrying recorder and channel | Sonnet | think | 5.19 |
| M1A-4 | Live board over `ConnectionManager`, server-originated events only, broadcast by the route handler after the write | Sonnet | think | 5.19, WebSocket table |
| M1A-5 | Raw row export with a stable board-plus-membership row identity and a recorded export receipt | Sonnet | think hard | 5.19, 6.1 |
| M1A-6 | Rendered agency roster: populated from membership, printable blank with expected attendees, agency text verbatim | Sonnet | think | 5.19, 5.8 |
| M1A-7 | Overdue surfacing with no automatic state change; external-participant stage | Sonnet | think | 5.19 |
| M1A-8 | Team participation join on the incident record, and the cross-team record visibility setting, default off | Opus | ultrathink | 5.19, 7, 8, Incident Operations Log |
| M1A-9 | Meeting boards (Brad, 2026-12-18): a board opened as a meeting, live, on the Team page only. Members tag themselves in on the web; any attendee tagged in may tag another attendee out (recorded as theirs, in person); the keeper may tag everyone out at once at the end. The board shows a QR code attendees scan to open it on their phone and tag themselves in or out after signing in; opening the link never tags anyone by itself. Attendee tag-out and tag-everyone-out are never offered on a field or incident board, where the guarded close stays. Feeds M4 hours like any board | Sonnet | think hard | 5.19 |
| M1A-10 | Team sign-in tablet (Brad, 2026-12-18): a team admin pairs a device to the team with a one-time, short-lived code, typed or scanned as a QR code; it can only search the roster by name or callsign and tag people in and out of the open meeting board, never read anything else; shows the meeting's QR code for attendees' own phones; revocable; every change recorded as made at that device | Opus | ultrathink | 5.19, 7, 8 |
| M1A-11 | Activities (Brad, 2026-12-22): the Tag Board tab becomes **Activities** and always opens to the list; several may be open at once, with a prompt before starting another; a person is tagged in to one at a time, and moving asks first; **Start an activity** offers Meeting, Drill, Activation or Work session; a tablet is set to one meeting; logging a past meeting is for team administrators and roster managers; old links and QR codes keep working | Opus | think hard | 5.19 |
| M1A-12 | Planned activities (Brad, 2026-12-23): **Plan an activity** for any kind, repeating or not, with its QR code ready to print; **Coming up**, and the last of each kind; notes and an after-action report, typed or attached, that every teammate can read; **Add a past activity** for any kind | Opus | think hard | |
| M1A-13 | Reminder emails for planned activities (after v2): the day before, and when one is cancelled or moved. Members need a way to turn them off first, so this waits for team email settings on the profile. Docs: team-leads (activities), operators (your team record, notifications) | Sonnet | think | |
| M1A-G | **Gate:** the presence model; tag and check-in independence tested in both directions; smoke test against "at most one open tag per person", across every open activity | Opus | ultrathink | ACT validation focus |

**M1B — Guided Setup, Policy Register, and Doctrine Hints.** Depends on M1 alone. Almost entirely content and forms over a register M1 already had to build, which is why it carries no Opus package.

| # | Package | Model | Think | Reads |
|---|---|---|---|---|
| M1B-1 | Setup stepper over the register: skippable, resumable, every step re-enterable later, deputy or successor first | Sonnet | think | 5.20 |
| M1B-2 | Hint catalog schema and the first hints, one of each strength, rendering visibly differently from one another | Sonnet | think hard | 5.20 (hint shape) |
| M1B-3 | Decision log: value, responding hint, deciding member, date, rationale; a decision to differ is a complete outcome | Sonnet | think | 5.20 |
| M1B-4 | Quick-Start scaffold against the 5.14 agency and PACE records, and the draft SOP export | Sonnet | think | 5.20, 5.14, 5.18 |
| M1B-5 | Remaining hint entries and the 5.16 training catalog seed, with the IS-200/IS-800 edition conflict left visible | Haiku | none | 5.20 (catalog), 5.16 |
| M1B-6 | **Adversarial check:** attempt to make a hint of each strength block a save, disable a field, or change a permission outcome, and report what was attempted | Sonnet | think hard | M1B exit criteria |

**M1C — Section Coordinator Tools.** What Maine's Section Emergency Coordinator asked the county ECs for in December 2026, matched to what Teams has in hub section 5.23. Section links and the shares for leadership and the member list are built; nothing below is. M1C-1 and M1C-2 come right after v2, ready for the section meeting on 2027-01-19 (Brad, 2026-12-20): they replace the form each EC is being asked to fill in and the spreadsheet it would be typed into.

| # | Package | Model | Think | Reads |
|---|---|---|---|---|
| M1C-1 | County information sheet, one per team, filled from records the team already keeps: EC and assistant (callsign, license class, Winlink), supported agencies by name, nets with their schedule and frequency from linked schedules, website, team and club meetings with an online link, supported events. Adds the fields that don't exist yet. A section can keep a sheet itself for a county with no EC or no team here; when that county's team links, the team's sheet takes over | Opus | think hard | 5.22, 5.23 |
| M1C-2 | Section directory: a row per county with its EC, alternate, repeaters and nets, what is missing, and when the sheet was last confirmed; a printable sheet per county; one workbook with a tab per county. "Not stated" is shown as that, never as "no" | Sonnet | think | 5.22, 5.23 |
| M1C-3 | EOC and site capabilities: what can be worked from a team location, as the bands, modes, functions, backup power and dated tests a member's station records (HF, DMR, System Fusion, GMRS, packet, Winlink, SHARES yes or no). Capabilities only: no equipment list, models or serial numbers, which stay in the team's equipment register. SHARES channels, nets and directory details are never stored. An EOC's capabilities are shared with the section by default; the team can turn it off | Opus | think hard | 5.6, 5.9, 5.22, 5.23 |
| M1C-4 | Capability summary for the section: counts per county and a search across counties ("HF Winlink on backup power"), showing reported and tested separately. No member names; the request for help goes to that county's EC | Sonnet | think hard | 5.10, 5.22, 5.23 |
| M1C-5 | Section calendar: the linked teams' nets, meetings, exercises and supported events on one page, with a calendar feed and a file download, reusing `services/schedule_occurrences.py` and `services/ical_feed.py`. Groups.io's manuals describe subscribing to its calendar and no way to bring an outside feed into it, so a Groups.io calendar gets the link or the file | Sonnet | think | 5.1, 5.23 |
| M1C-6 | Opening status report: on a section net, a board with a line per county and a short plain-language check sheet for the operational period. Counties are called first. Net control fills it in by voice, or the county's own station does; earlier reports are kept; prints as a blank sheet. The questions are the section's to set. Settle the default list after the SEC publishes his | Opus | think hard | 5.14, 5.23, [incident planner](https://github.com/bradbrownjr/ectlogger/blob/feature/teams/docs/concepts/TEAM-INCIDENT-PLANNER.md) |
| M1C-7 | Exercise year: the section's and each team's planned exercises with type and scope (tabletop, on the air from home, deployed), who took part, messages passed against the goal, and what to fix. Field Day can count. Yearly goals per person and per team are shown as progress and block nothing. Built on drill plans. Waits for M1A and M4-1 | Sonnet | think hard | 5.5, 5.16, 5.23 |
| M1C-8 | Section meetings: attendance by county from a meeting board, the EC or the named alternate counted as the county present. Waits for M1A-9 and the deputy record in M1B-1 | Sonnet | think | 5.19, 5.22 |
| M1C-9 | Monthly roll-up for the section: which teams have submitted, their Form 2 figures added into ARRL Form 4's items with the ECs reporting listed by callsign, and an open month marked as incomplete. Figures are typed into ARRL's site by the SEC. A county that reports on ARRL's site or on paper can be entered by the section. Waits for M4-3 | Opus | ultrathink | 5.5, 5.22, 5.23 |
| M1C-G | **Gate:** what a section leader can read, probed through the API: another section, an ended link, each share turned off, a member who did not agree, EMA site lists, and the workbook and calendar feed as well as the pages | Opus | ultrathink | 5.22, 7, 8 |

**M2 — Onboarding, Import, and Freshness.**

| # | Package | Model | Think | Reads |
|---|---|---|---|---|
| M2-1 | Import engine: identity matching, idempotent re-import, blank-means-unknown, reversal semantics | Opus | ultrathink | 5.11 |
| M2-2 | Mapping, preview, and reconciliation flow with typed local fields and correction downloads | Sonnet | think | 5.11 |
| M2-3 | Self-service intake, progressive profile editing, saved drafts, optional invites, assisted update | Sonnet | think | 5.7 |
| M2-4 | Last-confirmed indicators, review queues, reminders on the existing email patterns | Sonnet | think | 5.11, email patterns |
| M2-5 | Versioned blank and example CSV files and field guides, once the columns are settled | Haiku | none | 5.11 (import catalog) |
| M2-G | **Gate:** the commit path, with a reversal after later edits, a partial batch, and a concurrent edit | Opus | ultrathink | 5.11, release checklist |

**M3 — Training, Readiness, and Capability Search.**

| # | Package | Model | Think | Reads |
|---|---|---|---|---|
| M3-1 | Capability and configuration model with AND/OR match semantics | Opus | ultrathink | 5.9, 5.10 |
| M3-2 | Training catalog, records, reviewer workflow, task books, equivalencies, training calendar | Sonnet | think | 5.9, 5.16 |
| M3-3 | Personal equipment and operating configurations: Home, Vehicles, Deployable, with shared physical-item references | Sonnet | think hard | 5.9 (equipment) |
| M3-4 | Roster search, AND/OR filters, match explanations, scoped exports, indexes from representative queries | Sonnet | think | 5.10 |
| M3-5 | Additional saved views and the training, equipment, and capability CSV templates | Haiku | none | 5.10, 5.11 |

**M3A — Team Asset Register and Custody.**

| # | Package | Model | Think | Reads |
|---|---|---|---|---|
| M3A-1 | Containment, custody state, and the checkout, transfer, and return transaction | Opus | ultrathink | 5.13 (custody) |
| M3A-2 | Registration, ownership distinctions, manifests, condition, audit and history views | Sonnet | think | 5.13 (inventory) |
| M3A-3 | Maintenance tasks, recurring and triggered schedules, due queue, deferrals, return-to-service rules | Sonnet | think hard | 5.13 (maintenance) |
| M3A-4 | Antenna sweep metadata, structured summaries, private attachments, baselines; guides and printable quick tests | Sonnet | think | 5.13 (sweeps, guides) |
| M3A-5 | Location, asset, kit-content, initial-assignment, and sweep CSV templates | Haiku | none | 5.13, 5.11 |
| M3A-6 | Owner list, acquisition and value, ownership transfer and disposal events, donations with donor acknowledgment and the Form 8282 reminder, "Give to the team" | Sonnet | think hard | [assets: Owners, Acquisition, Donations and Disposal](https://github.com/bradbrownjr/ectlogger/blob/feature/teams/docs/concepts/TEAM-ASSETS-CUSTODY.md) |
| M3A-G | **Gate:** the handoff transaction, with concurrent checkout, partial return, and a containment cycle | Opus | ultrathink | AST validation focus |

**M3B — Procedures, Radio Callout, and Optional SMS.** The first six packages are the first release; the provider work is separable and optional.

| # | Package | Model | Think | Reads |
|---|---|---|---|---|
| M3B-1 | Versioned procedures, owner and deputy handover, adoption workflow, review reminders, open-action dashboard | Sonnet | think | 5.18 |
| M3B-2 | Agency records, alert stages, approved PACE and rendezvous cards, manual callout and response recording | Sonnet | think | 5.14 |
| M3B-3 | PACE-aware frequency ordering in team-linked net creation and editing | Sonnet | think | 5.4 (PACE) |
| M3B-4 | SMS consent model, the check at send time, suppression scope, delivery separated from acknowledgment | Opus | ultrathink | 5.15 (consent) |
| M3B-5 | Queued individual sends, recipient previews, budget and expiry controls, simulated-provider pilot with synthetic recipients; the Tag Board overdue digest (M1A) as a second delivery channel, since internet is not a guarantee during an event | Sonnet | think hard | 5.15 (workflow) |
| M3B-6 | Signed status and reply callbacks: signature validation, replays, out-of-order events, recycled numbers | Opus | ultrathink | 5.15 |
| M3B-7 | Channel and PACE-entry CSV templates, imported plans staying drafts | Haiku | none | 5.11 |
| M3B-G | **Gate:** the webhook handler and the consent check at the queue/send boundary | Opus | ultrathink | ACT validation focus |

**M4 — Participation, Coordinator Reports, and Coverage.**

| # | Package | Model | Think | Reads |
|---|---|---|---|---|
| M4-1 | Attribution rule across the three canonical actual-time sources, reporting periods, and timezone boundaries | Opus | ultrathink | 5.5, 5.19, Events reporting contract |
| M4-2 | Net and schedule association to a team on **every** creation path, including the background scheduler | Sonnet | think hard | 5.4, Feature Registry creation paths |
| M4-3 | Reporting periods, drill versus real-world distinction, source drill-downs, ARES and EMA preparation adapters | Sonnet | think | 5.5 |
| M4-4 | NH timecard adapter with export-only rounding, and the agency attendance column mapping over M1A's raw rows | Sonnet | think | 5.5, 5.19 |
| M4-5 | Coverage by location is built (2026-12-24, `app/teams/coverage.py`). Left: a map of the locations with their paths, and a printed or exported copy | Sonnet | think | 5.6 |
| M4-6 | Historical participation and manual-activity CSV template | Haiku | none | 5.11 |
| M4-7 | Maine annual CERT report: the July 31 report MEMA's CERT Guidebook (January 2025) asks of a county team (past 12 months' exercises and deployments, training completed and planned, roster with certifications, unit and duties), built from M4 activity, training records and the roster; the guidebook's definition covers CERT, ARES, RACES and CART teams. Date of birth is not kept, so the export leaves that column for the coordinator | Sonnet | think | 5.5; [MEMA CERT Guidebook](https://www.maine.gov/mema/sites/maine.gov.mema/files/inline-files/CERT%20Guidebook.doc) |
| M4-8 | Team nets, "Participants only +" (Brad, 2026-12-18): a team-linked net or schedule that is left off the Nets page for anyone outside the team. Everywhere else, statistics included, stays as it is. The server refuses self check-in, chat messages, images and reactions from non-members (beside `blocked_on_net` and the chat endpoints); net control may still log any station heard on the air | Opus | think hard | 5.4, 7 |
| M4-G | **Gate:** attribution reconciled against hand-calculated samples with overlaps, transfers, and missing hours | Opus | ultrathink | M4 exit criteria |

**M5 — Incident and Drill Requirements with Staffing Integration.** Requires Events. M5-2 starts from the net-scoped drill plan and M4-5 from the coverage sites that shipped 2026-10-21; see "Built Ahead of Teams" in [`concepts/TEAM-MANAGEMENT-NOTES.md`](https://github.com/bradbrownjr/ectlogger/blob/main/docs/concepts/TEAM-MANAGEMENT-NOTES.md) before writing either.

| # | Package | Model | Think | Reads |
|---|---|---|---|---|
| M5-1 | Reservation conflict model across physical dependency sets, reusing M3A-1's transaction rather than inventing a second | Opus | ultrathink | 5.13 (reservations), 5.12 |
| M5-2 | Plan context, objectives, operational periods, requirements, reusable task templates | Sonnet | think | 5.12 |
| M5-3 | Candidate matching and availability confirmation against Events posts, shifts, and offers | Sonnet | think hard | 5.12 (staffing) |
| M5-4 | Tailored checklists, packing templates, and the revisioned deployment packet with disclosure and expiry | Sonnet | think | 5.17 |
| M5-5 | Travel, duty, relief, release, and return events extending the 5.19 tag record, never a parallel ledger | Sonnet | think hard | 5.17, 5.19 |

**M6 — Reviewed ICS Package and Exercise Results.** Requires M5 and the Events form builders.

| # | Package | Model | Think | Reads |
|---|---|---|---|---|
| M6-1 | ICS-202 and package assembly, reusing the Events 204 and 205 builders | Sonnet | think | 5.12 (forms) |
| M6-2 | Plan versioning, approval, restricted distribution, issued snapshots, copy and replan | Sonnet | think hard | 5.12 |
| M6-3 | Remaining form field mappings and the attachment checklist, once the first form's pattern is verified | Haiku | none | 5.12 |
| M6-4 | Plan distribution and disclosure policy | Opus | think hard | 8, 5.17 |
| M6-5 | After-action observations and corrective actions that close only on evidence | Sonnet | think | 5.12 (after-action) |

**The review gates are packages, not a reading pass.** Each `-G` package is its own sub-agent invocation with no feature code to write and one question to answer: does the phase's invariant survive an attempt to break it? A gate that only reads the diff will approve code that is wrong in exactly the way the gate exists to catch, because the diff looks like what the spec asked for. A gate runs the exit test, attempts the failure, and reports what it attempted rather than only what passed. Six gates come from the concept document (M1, M1A, M2, M3A, M3B, M4). M1B-6 is the same discipline at Sonnet tier, because what is being attacked there is a rendering and permission-consultation rule rather than a data invariant.

**A package is done when** its exit test passes and is named in the commit; tests exist under `backend/tests/` following the existing naming; the docs that describe the shipped behavior are updated; and, where the package rests on a data-shape assumption, the real-data smoke test in `.github/copilot-instructions.md` has been run against beta's database and production's copy. This module is unusually full of those assumptions — at most one current membership per user per team, at most one open tag per person per board, at most one current parent container per item, exactly one current assignment per asset, a resolvable identity per import row — and every one of them passes hand-built fixtures by construction.

**Three points where this is worth shipping, and little in between.**

1. **M1 plus M1A.** A roster and a tag board: who is where on activation day, with no import, no capability model, no Events, and no radio. The smallest thing the team can actually use in the field.
2. **M1 plus M2 plus M3.** The membership MVP. The spreadsheet can be retired.
3. **M4.** The coordinator's monthly report stops being assembled by hand.

M1B, M3A, and M3B attach to any of those and gate none of them. M5 and M6 wait on Events regardless of everything above.

**One cross-tier dependency worth naming now.** The Milestone 1 *Incident Operations Log & Situational Awareness Feed* ships long before any of this and correctly does not wait for it. **It owns the incident record**: a first-class record with an open and closed state that holds identity and status and owns no people. Teams adopts that record rather than defining a second one, and M1A-8 adds only the team participation join and the cross-team visibility setting on top of it. Two things follow for whoever builds the Milestone 1 item first: do not assume an incident has a net, and **do not assume a single team**, because the join is coming and a schema that precludes it is a migration.

M1A-8 is the one Opus package in this phase that is not the presence model, and it is Opus for a specific reason: cross-team visibility is a privacy boundary between two organizations that did not choose each other, reached through a shared incident. Getting it wrong exposes one county's roster to another with nothing in the UI to show it, which is the same failure mode as the M1 permission helper.

---

**Next up (Brad, 2026-12-05).** Teams moves to the top of this page, and work starts on the `feature/teams` branch. The first target is M1, the framework everything else builds on. Then M4-2, linking nets and their activity to a team, so they count toward ARES Form 2 reporting. M4 depends on M1 only (hub section 10), so that link does not wait for M2 or M3. Docker packaging and self-hosting no longer gate the start; it was held behind them until this date.

### Team Binder

**✨ Put a team's information in a binder: one PDF to print or keep offline** *(KC1JMH, 2026-12-23)*
**Model:** Opus for what each kind of binder may hold; Sonnet for the page and the PDF.
**Think:** think hard. A printed page can't be taken back, so what goes in it matters more than on screen.
**Docs:** team-leads (making, printing and replacing a binder), reference (who may make each kind).

Teams replaces the paper binder with live records. Some people will still want it on paper, or need it with no internet or power. A team leader picks the sections and gets one PDF: cover, contents, page numbers, and the date it was made on every page.

- [ ] Sections to choose from: team contacts, the call list, radio plans, procedures and other library documents, served agencies, locations, equipment and kits, antenna systems, training status, blank ICS forms and sign-in sheets
- [ ] The date and time on every page, and a line saying the live copy is in ECTLogger
- [ ] A saved list of sections for the team, so next quarter's binder takes one step
- [ ] A notice when something in the binder has changed since it was made, naming the pages to replace
- [ ] A member's own copy: the parts any teammate may read, and nothing else

Design questions to resolve:

- **Contact details.** On screen a member chooses who sees their phone and email. Does a leader's binder follow the same choices, or hold what the leader can see, marked as a leader's copy?
- **Files.** A library PDF can be added as pages. What happens to one that can't, such as a spreadsheet?
- **Reuse.** The radio plan card, call list, kit guide and activity prints exist already. The binder should use them, not redraw them.

### Check-ins Without a Connection

**✨ Keep logging check-ins when the connection drops, and send them when it returns** *(KC1JMH, 2026-12-05)*
**Model:** Opus for the client id and the conflict rule; Sonnet for the queue and the review list once those are settled.
**Think:** think hard. Sending the same check-in twice must never log it twice, and two operators logging the same station during an outage must not lose either entry.
**Docs:** net-control (running the net: the waiting badge, and what to do with a check-in that could not be sent), reference (the badge and its states).

This is the first stage of the [Offline-Capable Web Client](#offline-capable-web-client-pwa) further down, split out because it is the part net control needs most. The common failure is not opening the app with no internet. It is the link dropping for ten minutes mid-net with the page already open.

**What the app does today.** When the connection returns, the net page reconnects, shows "Reconnected - catching up on anything missed." and reloads what other people logged meanwhile (`useNetWebSocket.ts`, DEVELOPMENT.md "Reconnect and resync"). That covers receiving. Nothing covers sending: `services/api.ts` has no queue, so a check-in entered with no connection fails and has to be typed again.

NCLog (nclog.org), compared on 2026-12-05, ships a queue like this: entries wait on the device with a badge showing the count, then send in order, once each, when the connection returns. That is the scope here.

- [ ] Client-generated id on each check-in, honored by `create_check_in`, so a resend after a lost response returns the row already logged instead of logging a second one (prerequisite 1 of the offline item)
- [ ] Queue in IndexedDB that survives a reload or a closed tab, sent in the order entered (prerequisite 2)
- [ ] Badge on the net page with the number of check-ins waiting to send
- [ ] Conflict rule for "already checked in" (prerequisite 3), decided before the queue is built. A queued check-in for a station someone else logged during the outage is refused today, and retrying makes that worse
- [ ] A list of anything the server refused, with the reason, and Retry or Discard on each (prerequisite 4). A toast is gone before anyone looks
- [ ] Status changes and check-outs can use the same queue once check-ins work

**Open question:** the conflict rule. Two candidates: a queued check-in for a station already live at the same place returns the existing row and logs nothing new, or it is logged as a recheck at the time it was entered.

### Public Service Event Support

**✨ Tactical-callsign posts, shift staffing, and event management for public service events** *(KC1JMH, from a Manchester ARES request via Ken)*

**Model:** Opus for Phase 1-2 (new domain model, and a change to what `CheckIn.callsign` means app-wide); Sonnet for Phases 3-6 build-out against the settled design; **Opus review gate on Phase 1** before merge, since every statistics, export, and dedup path reads that column.

Full spec and design notes: [`docs/concepts/PUBLIC-SERVICE-EVENTS.md`](https://github.com/bradbrownjr/ectlogger/blob/main/docs/concepts/PUBLIC-SERVICE-EVENTS.md)

Marathons, bicycle rides, dog sled races, and parades are a structurally different kind of net from an ARES exercise or a SKYWARN spotter net. Amateur operators ride alongside public volunteers in SAG vehicles, at checkpoints, and at start and finish lines. **A station is a place, not a person:** "AID 3" is a table at mile 14 that exists from 06:30 to 16:00 and is worked by whoever is standing there — three different licensed operators over a fourteen-hour ride, a dozen over a four-day sled race.

ECTLogger cannot serve those events today. A check-in typed as a tactical designator links to no user, so the operator earns no credit for their work — the original complaint that prompted this item. There is also no way to plan or track who staffs a position across a rotation, which is what an event manager spends their weeks doing.

**The two facts that shape the design.** The position and the operator are separate, and both must be recorded: the position is what the net calls on the air, while the operator is who gets credit and who is legally responsible, since FCC 97.119 permits tactical calls but still requires each station to identify with its own FCC callsign every ten minutes. And the event manager is a distinct user with distinct needs — staffing the net rather than running it, weeks before the event and again after it.

**Vocabulary decision.** The words *coverage*, *tactical callsign*, *operating position*, *staff*, and *position* are all already spent in this codebase (RF propagation, the per-person `User.callsigns` alias list, the Home/Field classifier, the NCS eligibility pool, and a rotation sort integer respectively). This feature uses **Post** and **Shift** throughout, and never a bare `post` identifier in backend code.

**Build posts on net sites, not beside them (added 2026-10-23).** Every net can now have sites (`CoverageSite`), picked in the check-in form's Site box ahead of Location and grouped on the Sites board, with a recheck from a different site checking the old check-in out (`services/station_place.py`, `utils/stationPlace.ts`, docs `/docs/net-managers/sites/`). A post is a site with a designator and shifts, so extend that table and that box rather than adding a second place list a net control operator would have to choose between. The event site types (aid station, checkpoint, start/finish, SAG) belong here, offered by the kind of net rather than to every net: an event offers them, an incident (and a drill, an incident at lower criticality) offers shelters, PODs and offices. That net kind is the same distinction the Incident Operations Log item's incident type draws (real-world, drill, exercise, planned event), so settle it once for both. Brad, 2026-10-23.

**Key decisions, argued in full in the concept doc:**
- An event is a `NetTemplate` (the reusable plan) plus one `Net` per ICS operational period. No new top-level entity.
- The check-in row carries the **operator's own FCC callsign**, plus a post reference supplying the designator; it renders and exports as designator-then-callsign. This is the only option that gives operator credit with zero changes to the statistics layer, and the only one that does not corrupt recheck dedup.
- Shifts are **materialized rows**, deliberately unlike the computed NCS rotation, because an event is a 2-D sparse assignment with no generating function and every assignment carries state that cannot be recomputed.
- Unlicensed volunteers get a shift and appear on every staffing surface, but never a check-in row — they are not operating a station.

**Phase 1 — Posts on a net, and honest operator credit** *(not started)*
- [ ] Migration `061_`: `net_posts` table; `net_post_id` and `post_designator` columns on `check_ins`
- [ ] `NetPost` model and `PostCategory` enum; post CRUD plus drag-reorder in a new `routers/nets_posts.py`
- [ ] Check-in resolves and stamps the post; a post-designator match takes precedence over the `User.callsigns` alias auto-link so nobody hijacks a post from their profile
- [ ] ICS-309 and net CSV render designator-then-callsign; legacy rows export byte-identically
- [ ] Close the validation hole: `CheckInUpdate.callsign` has no pattern and allows 50 chars while create enforces `^[A-Z0-9/]+$` at 20 — an inline edit can write a value a create rejects
- [ ] Post picker on the check-in dialog, prefilling the callsign from the covering shift
- [ ] Relabel Profile "additional callsigns" to Alias Callsigns, dropping the word "tactical"

**Phase 2 — Shifts, Assignment Board, and gap detection** *(not started)*
- [ ] Migration `062_`: `net_post_shifts`; `ShiftStatus` enum
- [ ] `backend/app/events/gaps.py` — pure, database-free gap computation, unit-testable without a session
- [ ] Assignment Board page at `/nets/:netId/posts` with a CSS Grid station-by-time grid. **No calendar library** — every candidate is 100-400 kB and resource-hostile for a layout that is sixty lines of CSS
- [ ] Native HTML5 drag-and-drop with the required arrow-button and keyboard fallbacks

**Phase 3 — Live board, sign-in and sign-out, day-of accountability** *(not started)*
- [ ] Sign-in and sign-out endpoints creating and closing the linked check-in
- [ ] Live Post Board NetView panel with an UNMANNED badge and unmanned-first sorting
- [ ] The `NetRole` bridge — signing in to a net-control post grants NCS, or a marathon staffed entirely from the board looks NCS-less and auto-pauses
- [ ] Per-net opt-in toggle so ordinary weekly nets are untouched

**Phase 4 — Reusable event plans and notifications** *(not started)*
- [ ] Migrations `063_`/`064_`: `event_posts` with default shift patterns; `net_post_reminder_logs`
- [ ] Copy posts on **all three** net-creation paths, not just the obvious one
- [ ] `event_post_reminder_service.py` following the `NCSReminderService` pattern, including cross-service deduplication so an operator who is also on-duty NCS gets one email rather than three
- [ ] Tokenized accept and decline from the offer email, no login required
- [ ] "Materialize the next N operational periods" — without it a multi-day race planned six weeks out cannot be staffed

**Phase 5 — ICS-204, ICS-205, and hours reporting** *(not started)*
- [ ] `events/ics204.py` and `events/ics205.py`, each a single-source-of-truth dict builder so CSV and PDF cannot drift
- [ ] Print views and PDF export through the existing mechanism; roster and hours CSV sharing a row-builder with the on-screen table
- [ ] Hours and mileage per operator; Posts and Staffing section in the net report

**Phase 6 — Multi-day series, adoption, and polish** *(not started)*
- [ ] Event-series rollup across nets sharing a template; roster carry-forward between operational periods
- [ ] Opt-in, human-confirmed adoption tool for historical tactical strings. **Never rewrite a closed net's log** — it is an ICS record that may already have been filed
- [ ] Per-post equipment checklists; ICS-217 if still wanted

**Documentation deliverables** *(not started)* — these ship **with** the phases, not after. Until then no user-facing guide may describe this feature as available.
- [ ] New `docs/EVENT-MANAGER-GUIDE.md` — the audience is the event communications lead, not the NCS. Planning a course and its posts, recruiting and assigning, chasing gaps, race-morning sign-in, handling no-shows, and post-event hours and forms. Drafted alongside Phase 2 and completed at Phase 5, linked from the README documentation index and from the documentation site's net managers path
- [ ] Operators path — a Public Service Events page covering checking in at a post, shift sign-in and sign-out, and responding to an assignment offer, plus the Alias Callsigns relabel on `/docs/operators/account-and-profile/`
- [ ] `README.md` — a Public Service Events entry in the feature list and the new guide in the documentation index
- [ ] `docs/DEVELOPMENT.md` — the `net_post` / `event_post` naming rule, the materialized-shift decision, and the fourth polling service note
- [ ] `docs/DESIGN.md` — Assignment Board grid conventions and the Post Board panel's place among the NetView side panels

**Trigger:** Phase 1 alone satisfies the original request and can ship independently; it is also the phase carrying the `CheckIn.callsign` semantics change, so it wants the Opus review gate before merge. Phases 2-3 are what make the feature usable for a real event. Phases 4-6 are what make it reusable year over year. Sequence Phase 4's multi-period materialization before any dog sled race pilot.

### Supporter / Funding Integration

**✨ Optional Ko-fi supporter integration, admin-configured per deployment** *(sustainability)*

**Model:** Phase 1 (config + support page) Sonnet; Phase 2 webhook handler Sonnet **with Opus review** (inbound payment webhooks are an attack surface — token verification, replay, refund handling); Phase 3 (progress bar/copy) Haiku; Phase 4 (About-modal credits) Sonnet.

> **Prerequisite:** *Help Menu and About modal* shipped in rev 22. The subtle "Support" entry point lives inside the About modal.

A subtle, never-obtrusive, never-gated way for operators to help cover an instance's hosting and development costs. ECTLogger stays 100% free; support is a quiet opt-in side door, not a paywall, modal, or nag. Because ECTLogger is open source and self-hosted by others, this ships as a **generic integration any operator can point at their own Ko-fi account from the Admin panel** — never hardcoded to one account, and disabled by default so a fresh clone shows nothing until configured.

**Platform decision — Ko-fi, single platform.**  
Ko-fi is the choice for US-based operators specifically: it lets a creator link **both Stripe and PayPal** side-by-side, while Buy Me a Coffee is Stripe-only and Stripe US cannot process PayPal — disqualifying it for the older, PayPal/Venmo-trusting ham audience. Ko-fi also takes **0% on one-time tips** (only the ~2.9% + $0.30 processor fee) and 5% on recurring memberships unless the operator pays Ko-fi Gold ($6/mo). Running two platforms at once was explicitly rejected: it creates donor choice-paralysis, double webhook maintenance, and fragmented goal tracking. (Source: design conversation, June 2026.)

**Deployment-configurable settings (open-source requirement).**  
New columns on the `AppSettings` singleton (see DEVELOPMENT.md "AppSettings singleton pattern"), all editable from a new **Support / Funding** section in the Admin panel (gated by the existing `role != ADMIN → 403` check):

| Setting | Type / default | Public read? | Purpose |
|---|---|---|---|
| `kofi_enabled` | bool, default `false` | yes | Master switch; gates the entire feature |
| `kofi_username` | string, nullable | yes | Builds the Ko-fi page / widget URL |
| `kofi_webhook_token` | string, nullable | **no — write-only** | Verifies inbound webhooks |
| `kofi_hosting_goal_amount` | int, nullable | yes | Monthly progress-bar target (per deployment) |
| `kofi_hosting_goal_currency` | string, default `USD` | yes | Goal display currency |
| `kofi_support_message` | text, nullable (may be blank) | yes | Operator's own pitch; blank renders a sensible default |

**Secret handling:** the public `GET /settings` response (readable before login) must **never** return `kofi_webhook_token`. Expose a boolean `kofi_webhook_configured` instead; the raw token is settable only via the admin `PUT`. The Admin panel also displays this deployment's fixed webhook URL (`https://<your-host>/api/webhooks/donations`) for the operator to paste into their own Ko-fi dashboard.

**Phase 1 — Config + subtle surface** *(not started)*
- [ ] Migration: add the six `kofi_*` columns to `AppSettings`
- [ ] Extend `AppSettingsResponse` / `AppSettingsUpdate` schemas and the `PUT /settings` handler, enforcing the write-only rule for `kofi_webhook_token`
- [ ] Admin panel "Support / Funding" section (set values; show the deployment webhook URL)
- [ ] "Support" link added inside the **About modal** — the single quiet entry point (no nags, no buttons beside action controls)
- [ ] `/support` view: renders `kofi_support_message` (or default copy) plus the Ko-fi widget; renders **only when `kofi_enabled`**
- [ ] Add `.github/FUNDING.yml` here and across the other ham repos (`hamalert-notifier`, `skywarn-activation-alerts`, `pktnet`, `radiomail.info`, etc.) for the native GitHub Sponsor button

**Phase 2 — Supporter recognition ("sparkle")** *(not started)*
- [ ] Migration: add `users.is_supporter` (bool) and `users.supporter_expires_at` (nullable, tz-aware UTC)
- [ ] `routers/donations.py`: `POST /api/webhooks/donations` — verify the configured `kofi_webhook_token`, match payload `email` to `User.email`, set the flag (one-off tip → expires in 30 days; subscription → persists until a cancel/expiry event)
- [ ] Daily expiry sweep that clears lapsed one-off sparkles (follows the existing `*_service.py` background pattern)
- [ ] Surface `is_supporter` in the WebSocket user payload (`online_users`) and relevant user serializers
- [ ] `UserAvatar.tsx`: conditional supporter style — a subtle gold ring with a soft glow and a periodic shine sweep, kept lightweight for the real-time UI. One component change propagates to Chat, NetView, Navbar, Profile, and NCSStaffModal
- [ ] Decide edge cases: donor email ≠ account email (offer a "link my donation" note on `/support`); refunds/chargebacks strip the sparkle; anonymous tips count toward the goal but earn no sparkle

**Phase 3 — Transparency** *(not started)*
- [ ] Monthly progress bar driven by `kofi_hosting_goal_amount` (use Ko-fi's native goal widget first; build custom only if styling demands it)
- [ ] Honest cost framing in the default `/support` copy: real monthly hosting figure, "always free" reassurance, and the "independent dev lab funds a suite of ham tools" ecosystem framing (the HamStudy / SignalStuff model)
- [ ] Open Collective deferred — revisit only if donation volume ever justifies a public ledger

**Phase 4 — Recognition in the About modal** *(not started)*

Top financial supporters and community contributors are acknowledged directly in the About modal — visible to every user, no login required. Two categories:

- **Top Supporters** — operators who have contributed financially via Ko-fi, ordered by lifetime contribution amount. Shown as a short list (e.g., top 5) with callsign and a subtle supporter badge. A "View all supporters" link or secondary dialog lists the full roster.
- **Honorable Mentions** — operators who have contributed invaluable feedback in the form of bug reports and feature requests. This group already exists in the "Feedback Attribution" table at the bottom of this roadmap and should be seeded from that list when the feature ships.

**Data model notes:**
- Top Supporters: derived from the `is_supporter` / donation webhook data added in Phase 2. Lifetime totals require accumulating amounts on the webhook handler (new `donor_lifetime_total` column, or a separate `donations` log table). Display requires explicit opt-in from the donor (a `show_in_credits` flag) to avoid surfacing anonymous tips.
- Honorable Mentions: a lightweight `credits` table (or admin-managed JSON in `AppSettings`) with fields: `callsign`, `name`, `note` (optional), `category` (supporter | contributor). Admins add/remove entries from the Admin panel.

**Implementation checklist** *(not started)*
- [ ] Decide on data source for lifetime totals (accumulate on webhook vs. separate donations log)
- [ ] Add `show_in_credits` opt-in flag to user/donor flow on `/support` page
- [ ] Admin panel: "Credits" section to manage the Honorable Mentions list
- [ ] `GET /api/credits` public endpoint returning top supporters + honorable mentions
- [ ] About modal: "Top Supporters" section (short list) + "Honorable Mentions" section, both collapsed behind a "View contributors" expandable or secondary dialog
- [ ] Seed Honorable Mentions from the Feedback Attribution table in this roadmap at launch

**Trigger:** implement after Phase 2 (donor tracking) is in place. Honorable Mentions can ship independently of Phase 2 since they are admin-curated.

**Trigger:** start after the Help Menu / About modal ships (done). Phase 1 alone satisfies the original goal (a subtle support link); Phases 2–4 are additive and carry no risk to core net logging.

### Net Audio

**🎧 Listen to a net from its page** *(KC1JMH; requested by KD1OM in [issue #24](https://github.com/bradbrownjr/ectlogger/issues/24))*  
**Model:** Sonnet for the player and the button; Opus for the public relay on the VPS (a public service with its own sign-in for the source).

A net or schedule can already carry an audio stream link (Edit Net, Basic Info), and the net's toolbar shows a listen button that opens it in a new tab once someone has checked in. No net on production used it as of 2026-12-01. This item turns that link into something a listener uses:

- [ ] Play the stream on the net's page: a plain audio player for any stream a browser can play (hamcast, Icecast, Shoutcast), and YouTube's own embedded player for a YouTube video or live stream ([YouTube embed docs](https://developers.google.com/youtube/player_parameters)), unless its owner has turned embedding off. Broadcastify documents no embeddable player, so a Broadcastify feed stays a link (checked 2026-12-02), as does a WebSDR page
- [ ] Show the listen button from the lobby on, not only after the first check-in, so people can listen while they wait
- [ ] Attach a recording, or a link to one, after the net (KD1OM asked for "the audio itself or a link"), shown on the net's report
- [ ] Digital-voice nets (YSF, DMR) get their stream from [hamcast](https://github.com/bradbrownjr/hamcast) through a public relay at stream.ectlogger.us (Icecast on the VPS behind Caddy, fed from home). Analog and FM nets keep using an outside stream link

**Open questions.** Where recordings are kept and for how long. Whether hamcast pushes to the relay over TLS (not written yet).

**Docs:** Operators (listening to a net), Net managers (adding a stream link or a recording), Administrators (only if the relay is set up from the app).

### Net View Usability

**🔧 Separate "stepped away" from "no answer when called", and flash the row on return** *(KC1JMH, 2026-09-08)*  
**Model:** Sonnet — a new `StationStatus` member touches the status dropdowns, the row tint logic,
exports, and statistics, so it is a small-but-wide change rather than a one-file one.

Two different facts currently share one status. A station that sets itself `away` is saying "I am
stepping out, call me later." NCS marking a station `away` after calling it with no response is
recording something else entirely: the station may be off the air, out of range, or gone. Both
render as the same yellow row, so a net log cannot distinguish an operator who told the net they
were leaving from one who vanished mid-net — a distinction ARES/SKYWARN after-action review
cares about.

- [ ] New `StationStatus` member for the NCS-set case (`NO_ANSWER`, label "No answer") alongside
      the existing self-set `AWAY`. Existing rows keep meaning `away`; nothing is migrated
- [ ] Distinct row tint and status-menu entry for each, in `CheckInTable.tsx` (`rowBgColor`,
      ~`:388`) and `CheckInMobileList.tsx`. The two hard-coded `validValues` status arrays in those
      files both need the new member — they are the kind of list that silently drops an unknown
      status
- [ ] Only staff can set "No answer". **Staff must keep being able to set Away too**: Brad
      marks a station that says it is stepping away with the pause action all the time, during
      his own nets (2026-10-29). The toolbar's step-away toggle stays self-only and never
      produces the new status
- [ ] **Worth doing only if it doesn't confuse operators** (Brad, 2026-10-29). Two yellow-ish
      states a station can't tell apart is worse than one. The labels and the row legend must
      make the difference obvious at a glance, and a station looking at its own row should see
      "No answer" as "net control couldn't reach you", not as an accusation
- [ ] **Toolbar icon change:** the self step-away action currently uses `PauseCircleOutline`. Swap
      it for a walking/boot glyph so the two states read differently at a glance — MUI has
      `DirectionsWalk` and `Hiking`; `Hiking` is the closer match to the requested hiking boot.
      Keep the active/warning tone it already has
- [ ] Include both statuses distinctly in the net report, the ICS-309 export, and the check-in
      status counts, or the split buys nothing outside the live view

**Return-from-away flash.** When a station comes back — its status leaves `away` — briefly
highlight the row so NCS notices without watching the table, then let it fade. Reuse
`sneakInFade` / `SNEAK_IN_HIGHLIGHT_MS` from `sneakInHighlight.ts` rather than inventing a second
flash: the app should have exactly one "something just happened in this row" animation.

- [ ] Fire only on a live WebSocket `status_change`, never on the initial load or a reconnect
      resync — the same rule the sneak-in highlight and the chat mention highlights already
      follow, and the reason neither of them flashes the whole table on every reload
- [ ] **Read the request the other way before building.** "Add a timeout for the highlighted row
      when someone comes back from away" can also mean *the away tint itself should time out* —
      a station that steps away and never returns stays yellow for the rest of the net. If that is
      the actual complaint, the fix is an auto-expiry on the away state (or an "away for 20 min"
      age badge), not a return flash. Confirm which before writing code; they are different
      features and only one was asked for
- [ ] Whichever it is, give the flash timer its own lifetime. The sneak-in arrival arrow
      (fixed 2026-09-08, see the changelog) got stuck on screen because its timer's lifetime was
      borrowed from another component's state

### Reopening a Closed Net

**✨ Reopen a net that was closed by mistake, or auto-closed while it was still running** *(KC1JMH, 2026-09-19)*  
**Model:** Sonnet. One endpoint and one confirmation dialog, but it writes lifecycle
fields that the report, the statistics pages and the ICS-309 all read, so the blast
radius is wider than the diff.
**Think:** think hard. Deciding which fields a reopen clears and which it must preserve
is the entire problem; the code that follows from the decision is short.
**Docs:** `/docs/net-control/closing-the-net/` gains the reopen path and what it does to
the log that was already emailed. `/docs/reference/roles-and-permissions/` gains a grid
row for who may do it.

Two real situations ask for this. A net gets closed by a misclick, thirty seconds into a
two-hour activation. Or the inactivity auto-close (shipped 2026-09-15, off by default)
fires on a net that was quiet but still running, because a long SKYWARN or ARES
activation can go an hour between check-ins. In both cases the net is still happening on
the air and there is currently no way to say so in the app: check-ins, chat, and traffic
all refuse a closed net, so the operator either loses the rest of the net or starts a
second one and hand-merges the logs afterward.

This used to happen accidentally. `start_net` listed the statuses it rejects rather than
the ones it accepts, so `CLOSED`, `ARCHIVED` and `CANCELLED` fell through and the net was
silently reopened with `started_at` recomputed. That was closed on 2026-09-19 (the
endpoint now accepts `DRAFT` and `SCHEDULED` only, tests in
`backend/tests/test_net_start_terminal_status.py`), deliberately leaving reopening
unsupported rather than half-supported. `close_net` was tightened in the same commit for
the same reason (it rejected `CLOSED` alone, so an `ARCHIVED` net could be closed back
down to `CLOSED` and its log re-emailed); it now accepts `ACTIVE` and `LOBBY`, which a
reopened net will satisfy, so nothing here needs relaxing again. The test file's docstring
is the best surviving description of what a careless reopen damages, and is worth reading
before building the careful one.

- [ ] Its own endpoint, not a relaxation of `start_net`. Reopening and starting differ in
      every side effect that matters, and sharing one route is what produced the accident
- [ ] **Preserve `started_at`.** Net duration in the report, the statistics pages and the
      ICS-309 is all derived from it, and the net did not start again, it never finished
- [ ] Clear `closed_at` (and `auto_close_at`'s effect, if the schedule has one), or the
      net sits ACTIVE while carrying a closure timestamp, which neither `unarchive` nor
      `restore_net` will then touch
- [ ] Do not re-announce. `send_net_start_notifications` is idempotent off
      `start_notification_sent_at`, so a previously-run net is safe, but do not clear that
      stamp as part of "resetting" the net
- [ ] Leave a record: a system chat message naming who reopened it (the same shape the
      auto-close message uses), and `reopened_at`/`reopened_by_id` if the after-action
      review needs it in the export rather than only in chat
- [ ] **Hold the closing email for a few minutes, with Undo** (Brad, 2026-10-29). A close
      waits a short grace period before the log goes out, and the net shows an Undo for that
      long, so a misclick costs nothing and nobody receives a log at all. Reuse the held-log
      machinery rather than a second timer: `Net.log_hold_send_at` already sends a held log
      on a deadline for the auto-close "Who ran this net?" case. Undo inside the window is
      the cheap, common path; reopening after the log went out is the rarer one below
- [ ] **A log sent again after a reopen is marked as a correction** (Brad, 2026-10-29), and
      only when something actually changed (a check-in, chat, traffic, off-net entry or the
      NCS credit). The email and the ICS-309 say they replace the earlier copy. A reopen and
      reclose with no changes sends nothing new
- [ ] Scope which statuses qualify. `CLOSED` is the case being asked for. `ARCHIVED`
      should likely require `unarchive` first, and `CANCELLED` already has `restore_net`,
      which is a different action with a correct implementation, so point at it rather
      than absorbing it
- [ ] Permission: active NCS or Logger on that net, plus owner and admin, matching Close
      itself. Do not extend it to plain schedule staff, who cannot close a net either
- [ ] Confirmation dialog, because the net reappears on every dashboard and rebroadcasts
      to every connected viewer. State what happens rather than justifying it, per the
      dialog-copy rule
- [ ] Re-arm the inactivity auto-close on reopen, or a net reopened because auto-close was
      wrong will be closed by it again a few minutes later

### Radiogram and Form Updates

**🔧 Bring the traffic forms up to the 2026 RRI rules and ARRL's current ARL texts** *(KC1JMH, 2026-12-08)*
**Model:** Sonnet.
**Think:** think hard (the text rules decide what goes out on the air, and the raw strip path must not change).
**Docs:** net-control (handling traffic), reference (location formats, if a strip example changes).

ECTLogger's traffic code was copied from bpq-apps in August 2026 (see `PROVENANCE.md`). bpq-apps has since updated the same forms in two commits, and these changes still need to be brought into ECTLogger:

- **Radiogram text and preamble** (bpq-apps `c2f6ed5`, forms 1.34 and radiogram 3.2, ported from kissterm). They follow the RRI/NTS 2.0 "Guidelines for Origination, Relay and Delivery of Radiogram-ICS213 Messages" (27 Feb 2026) in place of Winlink's rules:
  - punctuation is spelled out (COMMA, COLON); X stands only for a period and is never the last group;
  - QUOTE/UNQUOTE and PAREN/UNPAREN;
  - an email address is written with ATSIGN and DOT;
  - "ARL 46" becomes ARL FORTY SIX;
  - the check counts groups;
  - the preamble drops NR, spells out EMERGENCY, and puts Z on the time filed;
  - HXI (deliver as a radiogram-ICS213) is accepted.

  ECTLogger already uses QUERY for a question mark, so that change is done.
- **Information strips** (same commit): a strip splits on `/` only outside parentheses, so a prompt like "Local/Regional Chain" stays whole, and an answer that contains `/` is asked for again.
- **ARL message texts** (bpq-apps `86916aa`): updated to ARRL's ARL Numbered Radiogram Texts v3.0 (2025-10-07). Eight texts gain wording such as "(spell number)" and "(call sign)".

- [ ] Read each upstream change against `backend/app/traffic/nts_text.py`, `radiogram.py` and the two definition files, and port what applies. Our copies were rebuilt (table-driven, a tolerant importer), so these are ports, not file copies
- [ ] The new rules apply only to radiogram text. A weather strip's default text stays raw, because it is usually pasted into a spreadsheet; the radiogram-safe form remains an export choice (see the WX strip work of 2026-08-04)
- [ ] Re-check every example in the handling-traffic page and its figures against the new output
- [ ] Update the four rows in `PROVENANCE.md` to the new source commits

### QRZ Callsign Lookup

**✨ Fill in a station's name and location from QRZ.com when it checks in** *(KC1JMH, 2026-12-05)*
**Model:** Sonnet, with Opus review of how the key is stored.
**Think:** think.
**Docs:** admins (adding the QRZ key), net-managers (the lookup setting on a net or schedule), self-hosting (each instance brings its own key).

**Blocked on QRZ's terms.** The lookup would run on one QRZ XML Logbook Data subscription, entered by the instance's admin, for every net that turns it on. Before building, confirm with QRZ that one subscription may serve lookups for a site with many users, or which licence that needs. QRZ refuses automated reads of its spec and data pages, so this has to be read by hand or asked by email.

US and Canadian stations both use the app, so the lookup has to work outside the US. An FCC-only lookup is out of scope (see Out of Scope).

- [ ] Admin settings: QRZ username and key, stored encrypted with the Fernet helper the two-factor secrets use, and never sent to the browser
- [ ] A "Look up callsigns on QRZ" switch in the create and edit dialogs for nets and schedules, off by default. `build_net_from_template` copies it from schedule to net with no change there
- [ ] Lookups fill empty fields only, and never overwrite what the station or net control typed
- [ ] Results cached on the callsign's `Contact` record, so a callsign is looked up once rather than at every check-in
- [ ] A failed or slow lookup never delays or blocks the check-in
- [ ] Whatever attribution QRZ's terms ask for

### Net Report Builder and Coverage Statistics

**✨ One report per net, with sections net control can switch on and off, and the drill's coverage in numbers** *(KC1JMH, 2026-10-24, after the WSSM SET on net 137; put on hold 2026-10-27)*  
**Model:** Sonnet for the page merge and the section switches, which move existing pieces rather than write new ones. Opus for the coverage summary, where the counting rule is the whole problem.
**Think:** think for the merge and switches; think hard for the coverage summary (one station counts once per location and channel, across all of its check-in rows).
**Docs:** net-managers (`reports-and-exports`), net-control (`closing-the-net`, coverage), reference (fields: backup power on sites).

A net's statistics page (`NetStatistics.tsx`) and its report (`NetReport.tsx`) show
mostly the same things, and Brad found the statistics page missing much of what the
report has. The plan is to make them one page, built on a feature branch and tested on
beta against net 137.

**Constraint (Brad): don't disturb the other statistics.** The site-wide statistics page,
schedule statistics, Profile activity and the leaderboards all rely on the same data and
must not change. Concretely:

- Leave `statistics_global.py`, `statistics_user.py`, schedule statistics and their pages
  untouched
- `GET /statistics/nets/{id}`, `/operators` and `/daily` change additively only
- Never change how check-ins are counted. The once-per-location-and-channel rule applies
  to the new coverage numbers only
- Keep `/statistics/nets/:id` working: Schedule statistics, the Dashboard, net cards, Net
  info and the net toolbar link to it. It renders the merged report

**Phase 1: one page**
- [ ] Move the operators table and the full-screen graphs from the statistics page into
      the report (moved, not copied, so there is one version of each)
- [ ] `/statistics/nets/:id` renders the report

**Phase 2: section switches**
- [ ] A **Sections** panel for net control (NCS, Logger, net manager) with one switch per
      section that has data, all on by default
- [ ] Saved on the net (one new column), so viewers, the PDF, the images and the closing
      email show the report as net control left it
- [ ] Open question: does switching off the ICS-309 section also drop the ICS-309
      attachment from the closing email? Recommendation: no, the attachments are the
      formal record

**Phase 3: coverage statistics** (approved 2026-10-24)
- [ ] One server-side summary built on `services/site_coverage.py`: sites by type (total,
      active, primary offices reached), repeaters and nodes tried and reached, per
      operator and per location (heard, heard by, two-way pairs, frequencies, outside
      contacts, off-net), off-net totals, counties reached. Cross-channel hearing does
      not count
- [ ] Report order: conclusions (Met / Partially met / Not met), then the ARRL SET Form A
      numbers, then the supporting tables. Each callsign or position counts as a
      participant (WS1EC, WS1EC/HF and WS1EC/NP are three stations)
- [ ] **Backup power available** checkbox on repeater and node sites. It means available,
      not running on it, since pulling a repeater's plug during a drill affects the wider
      community. Feeds Form A's emergency-powered repeaters count
- [ ] A short block of counts in the closing email
- [ ] Visible to stations checked into the net and to staff, never guests; unused sites
      stay out of anything public
- [ ] Shows only on nets with reporting sites; the off-net section only when accepted
      entries exist. Regular nets are unchanged

### Participation Scoring

**✨ A point for each way a station takes part in a net, totalled across a schedule's nets** *(NA1T, Greater Nashua ARES, through N1KWG, 2026-10-29)*  
**Model:** Opus for the counting rule and what a "method" is, since a station must score once per method and never once per check-in row. Sonnet for the schedule setting and the totals table.  
**Think:** think hard for the counting rule; think for the rest.  
**Docs:** net-managers (schedule settings, schedule statistics), operators (your activity on Profile), reference (fields).

NA1T's group runs a voice net, then moves to a digital net, and gives each station one
point for the voice part and one for the digital part. Today the only way to do that in
ECTLogger is two separate nets, and the totals have to be added up by hand. Brad sees a
wider use: a score that rewards checking in by more than one method may encourage
operators to add modes and equipment, which is what an ARES team wants anyway.

It builds on the station rows from the SET follow-up work (one row per station per site,
with a chip for every channel the station was checked in on), which already says which
channels and modes each station used on a net.

**Constraint:** scoring is a new number. Like the coverage statistics in the Net Report
Builder item, it must never change how check-ins are counted anywhere else.

**Design questions to resolve:**
- [ ] Get NA1T's requirements through Ken (N1KWG) before designing
- [ ] What is a method: each channel, each mode, or categories the net manager defines
      (for example "voice" and "digital") from the net's frequencies? Recommendation:
      manager-defined categories, since an FM repeater and a DMR talkgroup are both voice
- [ ] Does an In person check-in, or an off-net entry (a Winlink message), earn a point?
- [ ] Is scoring a setting on the schedule, so regular nets are unchanged?
- [ ] Where totals show: schedule statistics (per station, over a date range) and the
      station's own Profile activity

### Incident Operations Log & Situational Awareness Feed

**✨ Log what you hear once, and let it render as an ICS-214, a spreadsheet row, and a Slack post** *(KC1JMH — from the statewide drill of 2026-09-17, see [`USER-STORIES.md`](https://github.com/bradbrownjr/ectlogger/blob/main/docs/USER-STORIES.md))*  
**Model:** Opus for the record-type boundaries, the provenance model, and the incident record's schema — the failure here is an unverified overheard report reaching a decision-maker as a fact, which is a judgment problem, not a CRUD problem. Sonnet for the log UI, the ICS-214 exporter, and the outbound dispatcher, all of which follow the Traffic module's existing patterns. Haiku for additional export field mappings once the first one is built and verified.
**Think:** ultrathink for the record-type boundaries, the provenance model, and the incident schema; think for the log UI and exporters; think hard for the dispatcher, where a retry must not repost; none for additional field mappings.

**The drill that produced this.** A county EOC ran a statewide exercise with the team split across two buildings. Every sitrep heard from MEMA or another county was handwritten, then typed into a spreadsheet, then typed into Slack, then typed again into an ICS-214. One thing heard, four places written. Separately, a shelter supply request was passed to MEMA as a verbalized list relayed through the team's other site.

**Start by using what already ships.** The supply request was an ICS-213 and the app already files them, with the full originated/received/relayed/delivered chain of custody that would have recorded both hops of that relay and put metadata-only rows on the net's ICS-309. That is not a gap; that is a feature nobody reached for under pressure, which is a training and UI-discoverability finding rather than a build. Fix the discoverability before building anything below.

**Four record types, and collapsing any two of them is the whole risk.** Doctrine already separates them and the app should too:

| Record | Question it answers | Status |
|---|---|---|
| Traffic (Radiogram, ICS-213, RRI strip) | A message **we handled** — we are in its chain of custody | Shipped |
| ICS-309 Communications Log | What **our station** sent and received on a net | Shipped, per-net, fed by traffic |
| ICS-214 Activity Log | What **our unit did** — notable activities, the reference for the after-action report | **Per net, shipped.** An incident's 214 across nets is still a gap |
| Situational awareness entry | Something **we heard about somebody else**, logged because our county needs to know | **Gap, and the bulk of the drill's work** |

The fourth is the discovery, **and it is its own record rather than a kind of traffic** — it has no addressee, no precedence, no custody chain, and no delivery, which is four of the things a traffic form exists to carry. An overheard report from another county is not our traffic, not our station's message log, and not our activity. It is an observation about a third party, its value is its content rather than its handling, and the app has nowhere to put it. That is what was being retyped into a spreadsheet and Slack all day.

**And the source is frequently not amateur radio at all.** The EMA calls on the team during big storms to monitor public service radio and scanners and report storm damage. The observer is in no communications chain whatsoever; they are listening to somebody else's operational traffic, or looking out a window, and producing intelligence from it. So an SA entry's source types span at least: direct observation, scanner or public-service monitoring, overheard amateur traffic, a report relayed to us, and a coordinator's own briefing. **The source type governs how far the entry may travel** — scanner-derived content in particular carries sharing constraints that an amateur net's traffic does not, agencies have their own policy about it, and nothing derived from monitoring should be pushed to an outbound channel automatically. Confirm the local rule with the EMA and record it as a team setting rather than assuming one.

**An SA entry carries its provenance or it is actively dangerous.** This is the one place in the feature where a cheap model will do the wrong thing confidently. Every entry records who reported it, **how we came by it — heard direct, relayed to us, or overheard** — and whether it is confirmed or unconfirmed. A third-hand "shelter at capacity" copied off an HF net and a coordinator's own confirmed report must never render identically, because the consumer is somebody allocating supplies. The module's standing rule against inventing a fact to fill a blank applies with money and people attached.

**One capture, many renderings.** The entry is written once, at the radio, by the person who heard it. Everything after that is a rendering of the same record: an ICS-214 row, a CSV row shaped for the county's spreadsheet, and an outbound post. No path may require retyping, and no rendering may be the system of record.

**Outbound notifications, Slack included — a courtesy, never the record.** Hard rules, because this is where an integration becomes a dependency without anyone deciding it should:

- The log write succeeds or fails on its own. Dispatch is fire-and-forget, queued, retried, and **never blocks or fails a log entry**.
- Undelivered is visible. A post that never landed shows as undelivered next to the entry rather than being assumed sent.
- Provenance travels with the text. A Slack message gets forwarded and screenshotted into decisions, so the confirmed/unconfirmed marking and the source go in the message body, not just the database.
- **The drill's own scenario is the argument.** The injected condition was Internet, phones, and cellular down. That is exactly when Slack cannot work and exactly when the radio log matters most. The webhook is the good-day convenience; the log has to stand alone on the bad day.
- Per-team webhook configuration, secrets never exported, and a visible test-send. Treat the outbound URL as a credential.

**These records belong to an incident, not to a net, and an incident must be something you can stand up on its own.** A storm is three days, six nets, two tag boards, forty SA entries, and a dozen ICS-213s. Today the app's only container is the net, so nothing ties one operation's records together — and worse, **an operation with no net has nowhere to live at all.** That is not an edge case. Monitoring public safety radio during a storm involves no net. A shelter tag board with three people in it involves no net. A single supply request relayed by phone involves no net. The net is one thing a team might do during an incident, not the thing an incident is.

**This is a deliberate decision to cross a tripwire this document set out itself.** An earlier revision resolved the incident question as a correlation label that records carry, and stated that the moment it grew a lifecycle it would have become the top-level `Incident` entity [`TEAM-INCIDENT-PLANNER.md`](https://github.com/bradbrownjr/ectlogger/blob/main/docs/concepts/TEAM-INCIDENT-PLANNER.md) refuses. Standing an incident up before any record exists *is* a lifecycle. So the tripwire has done its job: this is the decision it asked for, made in the open rather than reached by accretion.

**What survives the change is the actual refusal, which was never about lifecycle.** The planner refuses a **container that owns staffing** — a second shift table, assignment board, or attendance clock. That stands, and it is what keeps this from becoming a parallel Events module:

- **The incident record holds identity and status, nothing else.** A name, a type (real-world, drill, exercise, planned event), the served agency and its own reference number, when it opened and closed, who opened it, and which teams are participating. No shifts. No assignments. No roster. No attendance clock. No staffing role of any kind.
- **It creates nothing and closes nothing.** Nets, tag boards, traffic, SA entries, and activity entries each reference it optionally. Closing an incident closes no net and no board, and closing either of those closes no incident — the same independence rule [`TEAM-ACTIVATION-CALLOUTS.md`](https://github.com/bradbrownjr/ectlogger/blob/main/docs/concepts/TEAM-ACTIVATION-CALLOUTS.md) already enforces between a board and a net, for the same reason: two things that close each other will do it at the worst moment.
- **Independent in both directions.** A net with no incident is the ordinary weekly training net. An incident with no net is the ordinary small activation. One incident may carry many nets, many boards, and many teams, and none of those is required for it to exist.
- **Prefer the agency's own incident number.** Section 5.14 already records an "incident/reference number if supplied" from the served agency, and that is the seed of this. The EMA or the state assigns the identifier; the app records it rather than minting a competing one, consistent with how this module treats every other externally-owned fact. Mint a local reference only when nobody supplied one — and when a local one has been minted and the agency's number arrives later, adopting it must not orphan the records already pointing at the local one.
- **Three different things get called "multiple teams", and conflating them produces the wrong schema.** The statewide drill of 2026-09-17 contained two of them at once:
  - **One team, several operating sites.** Cumberland's team split between the EMA's old building and the new one, relaying VHF-to-HF between them. That is **one team**, two locations, two stations, and an internal relay. It must not be modeled as two teams — doing so would split one roster, one membership list, and one set of hours across two records for the duration of an activation. Sites are places, which the section 5.19 tag board already has, plus a station identity per site for logging.
  - **Many organizations in one incident, almost none of them in this application.** Thirteen counties, MEMA, and a SimCell. They are the sources of observations, the addressees of traffic, and the originators of injects, and they will never be users here. They are external references — the same free name, role, and agency pattern section 5.14 already uses for an authorizing incident commander — and they need no permission model at all, because there is nothing to permit.
  - **Several teams inside one deployment.** This only happens when somebody hosts one instance for many teams, and that is a real scenario rather than a hypothetical: an instance run by MEMA or a state ARES section for all of Maine's counties turns exactly this drill into the genuine multi-team case. There, the incident is the join across teams, each team sees only its own records by default, and cross-team visibility is a per-team setting that is off until chosen and grants sight of records only — never membership, never whereabouts detail, never authority over another team's board.
- **The record design has to be identical across all three**, because the same operation is case two on a county's self-hosted instance and case three on a state-hosted one. An incident references participating teams, zero or more; external organizations are named references on the records that mention them; sites belong to a team. Nothing about which of the three is in play may change what a record looks like, or the same drill produces two incompatible datasets depending on who hosts it.
- ICS-309 stays per-net. That is correct by doctrine — it is a station's log for an operational period — and an incident reference is an additional axis, not a replacement. Do not "fix" the 309 to span an incident.
- **The tripwire, restated at its new boundary.** The refused entity is the one that owns people: the moment this record grows shifts, assignments, a roster, an attendance clock, or permissions over persons rather than over records, it has become what the planner rules out. The lifecycle was negotiable and has been negotiated. The staffing is not.

**This feature owns the incident record; Teams adopts it.** The Incident Operations Log ships well before the Teams module, so it builds the record and every consumer that exists at that point. Two forward-compatibility requirements, because they are cheap now and migrations later: **do not assume a single team** (the participation join is added by Teams phase M1A, and the schema must not preclude it), and do not assume every incident has a net, which is the whole point above.

**The ICS form inventory, and who owns each one.** Verified against the code on 2026-09-17 rather than from memory:

| Form | What it is | Status |
|---|---|---|
| **ICS-213** General Message | A message we handled, with originator, addressee, and reply | **Ships now.** Full form definition, the originated/received/relayed/delivered chain of custody, and a form-accurate PDF |
| **ICS-309** Communications Log | What a station sent and received during an operational period | **Ships now.** Generated from the net's traffic log, CSV and JSON, per net, gated on that net's own toggle |
| **ICS-214** Activity Log | What our unit did — the reference for the after-action report | **Per net, ships now** (Reports > ICS-214 on a closed net): rendered from the net's logged events, never a roster, with net control's lines in `ActivityEntry`, which this item reuses. **Still a gap, and this item closes it:** an incident's 214 spanning nets, and the issued copy |
| **ICS-205** Incident Radio Communications Plan | The channel plan for an operational period | Teams phase M6, reusing the Events builder. Its inputs are the approved PACE and channel records from Teams M3B |
| **ICS-205A** Communications List | Who is reachable how, by assignment | Teams phase M6 |
| **ICS-211** Check-In List | Resources checking in to an incident | Teams phase M6, and it is **resource-oriented, not the EMA's attendance roster** — the attendance work in Teams M1A is a different document with a different purpose |
| **ICS-202 / 204** Objectives, Assignment List | Incident objectives and tactical assignments | Teams phase M6 via the Events builders |
| **ICS-217A** Communications Resource Availability | What channels are available to be planned with | Candidate only; not committed until a pilot shows it is needed |

**The application helps build the ICS-205; what it must never do is approve it.** An earlier revision of this entry said the 205 is received rather than authored, which is too narrow. It is true of a large incident with a staffed communications unit. It is not true of the ordinary county activation, where no such unit exists, the EC is effectively the communications lead for the amateur resources, and the team is the only party in the room who can say which repeaters, simplex frequencies, and digital paths are actually available. Drafting it is the team's job. The distinction that matters is not authored versus received — it is **drafted versus approved**, and that is the line the app enforces.

- **The team maintains one master communications plan.** The standing channel set: repeaters and their coverage, simplex frequencies, digital paths, tactical call signs, and the PACE assignment for each function. It is maintained between incidents, which is the only time it can be done properly, and it is the input to everything below. These are the channel and PACE records Teams phase M3B already builds.
- **An incident's 205 is instantiated from the master as a snapshot, never a live link.** The master will be edited next month; the 205 that was issued on the night must not change when it is. Same rule as every other issued document above.
- **Then it is edited for that incident** — add the channels the agency assigned, drop what is irrelevant, add the other agencies' resources that were given to us. A derived plan that cannot be edited is a template, not a plan.
- **Authorship is not approval, and the app records which it has.** Whether the team's draft becomes *the* incident's communications plan depends on whether an incident communications unit exists and on what the served agency's practice is. An unapproved plan renders visibly as a draft, an approved one records who approved it and when — the same approved-versus-draft discipline section 5.18 already applies to procedures, and the same reason section 5.20 says scaffolding is not adoption.
- **Both directions work.** When the agency issues its own 205, that one is recorded as authoritative for the incident and ours becomes our input to it, or our portion of it, rather than a competing plan.
- **One channel record set, three renderings.** The PACE card is our fallback ladder, the ICS-205 is the incident's channel plan, and the ICS-205A is the contact list. They overlap heavily and they are not the same document, so they render from one set of channel records rather than three stores that will disagree by the second activation. This is the same "one capture, many renderings" rule the situational awareness feed follows.
- **Who approves a communications plan locally is a setting**, because it differs by county and by agency, and a default that assumes either answer is wrong somewhere.

We author and hand over the ICS-213, 214, and 309 outright. The 205 and 205A we draft, and someone else may or may not approve.

**The incident carries its document set, for history and for re-export — and the hard part is that a re-export must reproduce what was handed over, not what the data says today.** Attaching a form to an incident is not a new mechanism: the form carries the incident reference like every other record, and "the incident's documents" is a view over that reference rather than a container that owns them. What is new, and what has to be designed rather than assumed, is what a second export means.

- **An issued copy is recorded when it goes out.** What was rendered, its edition, when, by whom, and to whom. Without that, the ICS-214 handed to the EMA on the night of the drill is unreconstructable the moment anyone corrects a typo in a log entry three days later — and the after-action, the audit, and the grant record all want the document that was actually handed over.
- **Re-export offers two distinct things and never silently conflates them.** *Reproduce the issued copy*, identical to what was handed over, or *render current*, plainly labeled as a revision with the issued copy still retrievable. A second original is never produced, which is the same rule the attendance export already follows for the same reason: **every outward-going artifact records that it went out, and a second one is either a reproduction or a revision, never a silent second original.**
- **Corrections revise, they never erase.** The traffic module's chain of custody is already append-only; a corrected form is a new revision beside the issued one, not an edit over it.
- **Received documents belong to the set too, stored verbatim.** The ICS-205 issued to us, the agency's roster template, the injects — kept as received with their source and edition, never normalized into our own formatting, on the same principle that keeps an agency's footer text verbatim on its roster.
- **The log stays the system of record for the facts; the issued snapshot is the record of what we communicated.** Those are different claims and the app needs both. Neither replaces the other.
- **The incident is the natural retention unit**, which is a useful consequence: "hold everything for this storm" becomes one operation. The period itself is a team policy agreed with the served agency, never a timer this project chose — see section 8 of [`TEAM-MANAGEMENT-NOTES.md`](https://github.com/bradbrownjr/ectlogger/blob/main/docs/concepts/TEAM-MANAGEMENT-NOTES.md), where federal award records run three years from the final expenditure report and a hold extends that silently.

Teams phase M6 already plans versioning, approval, and issued snapshots for the plan package. That is the same mechanism and must reuse it rather than building a second one.

**Exercise marking is not cosmetic, and a SimCell makes it essential.** The drill was driven by a simulation cell injecting scenario traffic, and every form leaving the team during an exercise has to be unmistakably an exercise document. The traffic module already carries `TrafficTestCategory.DRILL`, which deliberately exempts nothing — same chain of custody, same appearance in the ICS-309 — and only labels. Every form family added here inherits that behavior, and the label has to survive into the rendered output and the outbound post, not just the database. An exercise sitrep forwarded into a Slack channel and screenshotted is exactly how a drill message becomes a real one.

**One open design question this drill exposed.** ICS-309 is a log for a station and an operational period, and the app currently generates one per net. When one team operates two stations on one net — the old office and the new office, as happened here — that produces a single merged log where the field practice was two, one kept at each site. The other site kept its own 309 by hand. Whether the app should render per-station logs from one net's traffic is a real question with a doctrinal answer, and it should be settled when the incident work lands rather than discovered during the next activation.

**Observations belong on a map, and the map is theirs — this is the attendance spreadsheet again.** During the drill, an EMA staff member in the EOC built the county's common operating picture in ArcGIS: road closures, shelters and their status, trees and wires down, hazards. Her inputs were her peers' reports and **our hand-transcribed radio notes, retyped by her.** That is the same disease as the master attendance sheet, and it has the same cure: not a prettier form on our side, but an export in the schema her system already reads.

- **Do not build a GIS.** ArcGIS is the county's system of record for the common operating picture and should stay that way. This feature adds a location to an observation and emits it in an interchange format — GeoJSON and CSV with coordinates are the usual two — so her layer ingests it without anyone retyping. **Confirm which her layer actually accepts, and match its field names**, exactly as the attendance export matches the master sheet's columns. A file-based export comes first; a live integration with credentials and hosted feature services is only justified if the file proves insufficient, and it is a vendor commitment either way.
- **Most radio-reported locations are not coordinates, and forcing them to be is the dangerous failure here.** "Tree down on Route 22 near the Gray line" is the normal shape of an observation. The location field therefore accepts a named place, an intersection, a road segment, free text, or a coordinate, and **what was said is recorded verbatim**. Converting that to a point is a **separate, attributed act** — who placed it, when, and by what method (reported coordinate, map click, geocoder result) — carrying a precision indicator. Silently geocoding a vague description into a pin makes a guess indistinguishable from an observation, to a consumer who is dispatching resources on it. That is "never invent a fact to fill a blank" with a truck attached.
- **An observation with no location is still a valid observation.** It exports as attributes without geometry rather than being dropped, and any map view states how many entries it is not showing. A map that silently omits a third of the reports is worse than no map.
- **Provenance has to survive onto the map**, because symbology flattens everything it does not encode. A third-hand unconfirmed report and a coordinator's confirmed one must not render identically. The source type and confirmation state travel into the exported attributes, not just our database.
- **The monitored-source constraint gates the layer too.** If the team's setting says scanner-derived content is logged internally and not shared outward, it cannot appear on an exported layer either. An export is a sharing channel; treating it as a file rather than a disclosure is how that setting gets quietly bypassed.
- **Our own map is a small view over our own observations, and never claims to be the county's picture.** Worth knowing what exists today before scoping it: the only geographic feature in the application is a statistics map that coarsens check-in locations to state and province centroids. There is no per-record geometry, no layer infrastructure, and nothing here to extend — this is new capability, not a small addition to an existing map.
- **The observation taxonomy is a setting seeded from what the county actually used** — closures, shelters and status, trees and wires down, hazards — because the next county's layer will have different categories and the value of matching hers is precisely that nobody has to translate.

**Inviting the EMA staff member as a user is a second, larger step — and the export may make it unnecessary.** The cheapest version of "help them manage their situational awareness" is that she keeps ArcGIS and stops retyping. If an account is still wanted after that, it is a new kind of principal and needs its own design rather than a role added to an existing one: someone outside the organization, without a callsign, who can see one incident's observations and contribute her own, and who must never reach the team roster, whereabouts detail, member contact information, or net staffing. Her contributions are attributed to her with their own provenance — an EOC report is not something we heard on the radio — and her access is scoped to the incident and expires with it. That is a permission boundary between two organizations, which puts it in the same tier as the Teams permission helper, and it is tracked as its own item below rather than folded in here.

**Do not manufacture entries.** An ICS-214 is written from what happened, never generated from assignments, a plan, or a shift roster — the same rule [`TEAM-INCIDENT-PLANNER.md`](https://github.com/bradbrownjr/ectlogger/blob/main/docs/concepts/TEAM-INCIDENT-PLANNER.md) already states for ICS-211 and ICS-214 mappings. A fabricated activity log is worse than none, because it is signed and filed.

**Reuse, do not rebuild.** The Traffic module already owns form definitions, chain of custody, per-net export integration, and form-accurate PDFs. This feature is a fifth form family and a dispatcher beside it, not a second traffic system. ICS-309 stays where it is.

**Open questions — and the answers are settings, not constants.** Cumberland County EMA is the source of the questions below, and it does not speak for the next county, for MEMA, or for any other served agency. An answer obtained from one agency becomes **that team's configured value with that answer as its default**, never a hardcoded rule, column set, or validation. The test is simple: if standing this up for the next county over requires a code change, the answer was written in the wrong place. See the policy register in [`TEAM-MANAGEMENT-NOTES.md`](https://github.com/bradbrownjr/ectlogger/blob/main/docs/concepts/TEAM-MANAGEMENT-NOTES.md) section 5.20 — settings that are the agency's policy rather than the team's attach to the served-agency record, so a team serving both a county EMA and the state does not have to average two answers into one.

- What does the EMA's policy permit for scanner-derived content — logged internally only, shared within the county, or repeatable outward? This gates the outbound dispatcher for a whole source type. **Setting**, defaulting to log-internally-and-never-dispatch, because that is the only default that is safe when nobody has answered.
- Where does an incident reference get created in practice, given the app is rarely the first system to know an incident exists? Most likely it arrives with the section 5.14 activation record and everything else adopts it, but confirm against a real storm rather than a drill. **Setting** for who may open an incident and whether an agency reference is required before one can be opened.
- Does the county want the SA feed as its own export, or folded into the ICS-214? The drill did both, which may mean both are needed or may mean one was redundant. **Setting**; build both renderings and let the team choose, since the cost of the second one is a formatter.
- Which outbound targets beyond Slack — Teams, Mattermost, a generic webhook, email? A generic signed webhook plus a Slack-shaped formatter probably covers it without committing to vendors. **Setting**, per team, and already planned that way.
- Should a net with two operating sites model the relay explicitly, or is the existing multi-NCS net plus the Relay role enough? The drill worked; confirm before adding anything.
- **What schema does the county's ArcGIS layer use** — its field names, its category values, and which file formats it will ingest? This is the same question as the master attendance spreadsheet's columns, it has the same answer shape, and it is the difference between an export that drops into her map and one she has to translate. **Setting**, with her layer's mapping as this team's value.

### Agency Liaison Access

**✨ An account for served-agency staff, scoped to one incident, that can never reach the roster** *(KC1JMH — from the statewide drill of 2026-09-17)*
**Model:** Opus for the principal type and the permission boundary; Sonnet for the invitation flow, the scoped views, and the contribution form.
**Think:** ultrathink for the boundary and the expiry semantics; think for everything else. **Opus review gate before merge**, on the same reasoning as the Teams permission helper: a scoping bug here exposes a roster to another organization and nothing in the interface shows it.

**Do the situational awareness export first and see whether this is still wanted.** The EMA staff member's actual problem is that she retypes our radio notes into her ArcGIS map. An export in her layer's schema solves that without giving anyone an account. This item exists because Brad asked whether she could be invited to help manage situational awareness including our input, and that is a reasonable thing to want — but it is the larger and riskier of the two answers, and the cheaper one may close the case.

**What makes this a new principal rather than a new role.** Every existing actor in this application is either a member of the organization or a guest checking into a net. An agency liaison is neither: an employee of the served agency, usually without a callsign or any amateur licence, who is a peer to the team rather than a part of it, and who needs write access to shared operational data while being permanently outside the organization's private data.

- **Scoped to an incident, expiring with it.** Not to the team, not to the application. Access begins when the incident is opened or the invitation is accepted, and ends when the incident closes, which is what makes issuing one safe during an activation and what stops a storm's invitation becoming a standing account nobody remembers.
- **A deny list is the wrong mechanism.** The boundary is expressed as what the principal may reach — this incident's observations, its map, its own contributions — never as the member surface minus a list of exclusions, because every field added later defaults to visible in the second design and invisible in the first. The roster, whereabouts detail, member contact information, training records, equipment, and net staffing are not "hidden"; they are not in the reachable set.
- **Her contributions are hers, with their own provenance.** A report from an EOC colleague is a coordinator or agency report, not something the team heard on the radio. Attribution and source type must make that distinction visible in every rendering and export, or our after-action will credit our operators with her peers' information.
- **She may not act as the team.** No callouts, no tagging anyone in or out, no traffic origination on the team's behalf, no form approval. Contribution to the shared picture is not authority within the organization — the same rule this project applies to every other workflow boundary.
- **Invitation is a team decision with a record**, issued by team staff, recording who invited whom, for which incident, and when it lapsed. An agency relationship ends; the audit of what its people could see should not.
- **A licence is not required and must not be implied anywhere.** Registration today is callsign-centred; this principal has no callsign, and nothing in the interface should ask for one, generate a placeholder, or display an empty callsign field where a station identifier normally goes.

**Open questions.** Does the EMA's own policy permit its staff to hold accounts in a volunteer organization's system, and who decides that — her, her director, or county IT? Is one liaison per incident realistic, or does a real activation need several with different agencies? And if she contributes an observation that later proves wrong, whose correction is it — hers, or the team's log's?

### Account Deletion, Anonymization & Right to Erasure

**🔒 Replace hard user deletion with anonymization, and add a separate erasure action**
**Model:** Opus for the design and the erasure semantics; Sonnet for the implementation once the shape is agreed.

**The problem.** `DELETE /users/{id}` (`routers/users.py::delete_user`) is a bare
`await db.delete(user)` — no cleanup, no reassignment, no anonymization. Everything that
referenced that user is left pointing at an id that no longer exists.

Two things make that worse than it looks:

- **The `ondelete` rules in `models.py` are not actually enforced.** `PRAGMA foreign_keys`
  is `0` (SQLite's default) and nothing in `database.py` turns it on, so all 16 existing
  `ondelete="CASCADE"` / `"SET NULL"` declarations are decorative in the current
  deployment. Nine further FKs to `users.id` have no rule at all, including
  `nets.owner_id`, `net_templates.owner_id`, `net_roles.user_id`,
  `check_ins.checked_in_by_id` and `chat_messages.user_id`.
- **Display paths hide the damage.** Every NCS/attribution query joins to `users`, and an
  inner join silently drops a row pointing at a missing user — so an orphan is invisible in
  the UI and only shows up in queries that count without joining. One such row existed
  (net 1, from a user deleted in 2025) and was removed 2026-09-03; it was found by accident
  while debugging something else.

**Chosen approach: anonymize in place, don't hard-delete.** Blank the identifying fields on
the `users` row rather than removing it — `name`, `location`, `avatar_url`,
`skywarn_number`, `sms_gateway`, live location; `email` to a unique non-identifying value
(the column is `NOT NULL UNIQUE`); `callsign` to a placeholder; clear `gmrs_callsign`,
`callsigns`, `previous_callsigns`, `oauth_id`, `unsubscribe_token`, password and MFA
material. Set `is_active = False` and add a `deleted_at` column.

Why this over hard-delete plus `SET NULL` everywhere:

- Every foreign key stays valid, so **no row can ever orphan again** — without enabling the
  pragma, rebuilding ~9 tables (SQLite cannot `ALTER` a constraint), making columns
  nullable, and adding NULL handling to every join.
- The anonymized row **is** the placeholder. Historical nets render "(deleted)" as the NCS
  with no new plumbing in the ~25 places that display a user.
- Properly anonymized data falls outside GDPR's scope (Recital 26), which is why this is the
  standard pattern for records that retain operational value. It satisfies CCPA-style
  deletion requests on the same basis.

**Callsigns in historical logs: keep by default, scrub on explicit request.** A callsign is
personal data — it maps to a named licensee in public FCC records — and `check_ins.callsign`
is a denormalized string that survives account deletion regardless of what happens to the
`users` row. Decision (2026-09-03):

- **Routine account deletion** anonymizes the account and **leaves historical check-ins and
  chat intact**. A completed net log and its ICS-309 export are emergency-communications
  records whose value depends on the callsigns being present; retaining them is justified as
  records retention.
- **An explicit right-to-erasure request** is a *separate* admin action that additionally
  replaces the callsign in historical `check_ins` and authored `chat_messages` with a
  placeholder. Kept separate precisely because it degrades completed operational records, so
  it should be a deliberate act with a clear audit trail, not a side effect of tidying up an
  account.

**Open questions to resolve before building:**

- What exactly does an erased check-in row render as — a fixed string, or a per-user
  pseudonym so multiple entries by the same person still correlate within one net log?
- Does erasure touch free-text `chat_messages.message` bodies (which can name people), or
  only the authorship link and callsign? Scanning message text is a much larger problem.
- Should already-sent net log emails and generated PDFs be considered out of reach? (They
  should — but say so explicitly rather than leaving it implied.)
- Is enabling `PRAGMA foreign_keys=ON` worth doing anyway as a guardrail once deletion no
  longer orphans, given it would start enforcing 16 rules that have never actually run?
  Needs an audit of what would begin cascading before it is switched on — this is its own
  risk, not a freebie.
- Admin UX: the Users tab currently offers "Delete". That likely becomes "Deactivate" /
  "Anonymize" / "Erase", which needs wording that a net manager can reason about without
  reading a privacy policy.

---

### Trivia Integration

**✨ Net trivia support** *(back-burner, pending spec)*  
**Model:** Sonnet once a spec exists; the spec itself is a human/Opus conversation.  
Load trivia questions from a CSV file or URL. During a net, NCS can click a trivia icon on a check-in row to pose a question to that station and log correct/incorrect. Include trivia results in the net log, PDF report, and email summaries. Needs detailed spec before development begins.

---

## Milestone 2 — Longer-term / Architectural

*Items that require significant new infrastructure, platform expansion, or external integrations.*

### Database Migration Path

**✨ Migrate from SQLite to PostgreSQL ahead of expected growth** *(KC1JMH)*  
**Model:** Opus — data migration with zero-loss requirements, plus an audit-found landmine: several columns store JSON as `Text` (e.g. `User.callsigns`) and enums via SQLAlchemy `Enum` — both need an explicit porting decision for Postgres. Alembic is in place (2026-12-06).  
ECTLogger runs SQLite today, which is appropriate for a low-concurrency single-server deployment. SQLite serializes all writes; under concurrent net sessions and real-time check-ins from multiple NCS operators at once, this will become a bottleneck. The ORM layer (SQLAlchemy async with `aiosqlite`) already supports PostgreSQL via `asyncpg` — the `DATABASE_URL` env var is the primary code-level change.

Migration plan:
- Provision a PostgreSQL instance on the IONOS VPS (or use a managed instance)
- Bring the new database to the current schema: an empty database is built from `models.py` and stamped at the newest Alembic revision (`backend/scripts/upgrade_db.py`). The SQLite-only rules in `app/schema_compare.py` (types, foreign keys, nullability) do not apply on PostgreSQL, so check the models declare each as intended first
- Write a one-time data migration script to export SQLite rows and import into Postgres (preserve all timestamps and IDs)
- Flip `DATABASE_URL`, restart, smoke-test
- Keep the SQLite file as a backup for 30 days post-migration

**Trigger:** migrate before the user base exceeds ~300 accounts or before any feature requiring high concurrent write throughput (e.g., simultaneous multi-net operation). The expected inbound migration from ham.live's closure makes this a near-term planning item rather than a back-burner one.

### UTC-Aware Datetime Hardening *(prerequisite for the PostgreSQL migration above)*

**🔧 Standardize on timezone-aware UTC datetimes end-to-end** *(KC1JMH)*

**Started 2026-12-06:** the column type is in place (`app.types.UTCDateTime`, see DEVELOPMENT.md "Database Migrations") and every new column, Teams first, uses it. The sweep of existing columns and code follows after the December 18 anniversary (Brad's choice). Rough scope on 2026-12-06: 71 `utcnow()` calls in 29 files, 118 DateTime columns, 74 naive-datetime helper sites, 35 frontend Z-append sites.

**Model:** Sonnet for the mechanical sweep, Opus review before merge (naive/aware bugs pass tests that don't cross a DST boundary). *Audit 2026-07-03 verified scope:* 34 `utcnow` references across 8 files — `auth.py`, `main.py`, `whats_new_service.py`, `ncs_reminder_service.py`, `routers/chat.py`, `routers/check_ins.py`, `routers/nets.py`, `routers/ncs_rotation.py`. Frontend `'Z'`-append workarounds live in `Admin.tsx` (6 sites), `CreateNet.tsx`, and `NetView.tsx`.

**Background.** The app already stores concrete net instants (`Net.scheduled_start_time`, `started_at`, `closed_at`, etc.) in UTC and renders them per-user in local time. The fragility is *how* UTC is represented in the code: today it is **naive UTC by convention**. On SQLite, `DateTime(timezone=True)` silently drops the offset, so a value written as "UTC" comes back as a naive `datetime`. The backend leans on this (boundary helpers return naive UTC; comparisons use the deprecated `datetime.utcnow()`), and the frontend papers over it by appending `'Z'` before parsing (`CreateNet.tsx`, `NetView.tsx`). The June 2026 reminder bug was one symptom of this naive/aware ambiguity.

**Why this blocks PostgreSQL.** SQLite ignores timezone info; **PostgreSQL does not.** A `DateTime(timezone=True)` column maps to `timestamptz`, which stores a true instant and returns **tz-aware** datetimes. Under Postgres:

- Writing a naive datetime to `timestamptz` makes the driver (`asyncpg`) assume the server/session timezone — which may not be UTC — silently corrupting the stored instant.
- Reading returns tz-aware values, so any lingering `naive == aware` comparison (e.g. against `datetime.utcnow()`) raises `TypeError: can't compare offset-naive and offset-aware datetimes`.

In other words, the SQLite→Postgres migration will **break time handling app-wide** unless this is resolved first. This item is therefore a prerequisite, not a nice-to-have.

**Target design (works on both SQLite and PostgreSQL):**

- Introduce a single `UTCDateTime` SQLAlchemy `TypeDecorator` used by every datetime column:
  - On **bind** (write): require/assume UTC, store as a tz-aware value on Postgres (`timestamptz`) and as a normalized naive-UTC value on SQLite.
  - On **result** (read): re-attach `tzinfo=timezone.utc` to values coming back naive from SQLite, so the rest of the app *always* receives tz-aware UTC regardless of backend.
- Replace every `datetime.utcnow()` with `datetime.now(timezone.utc)` (also resolves the Python 3.12 deprecation). Grep targets: `routers/*.py`, `ncs_reminder_service.py`, `whats_new_service.py`, `auth.py`.
- Keep `template_local_to_utc()` as the conversion boundary for recurrence-rule projections — but have it return tz-aware UTC once the decorator is in place.
- Serialize datetimes via `.isoformat()` (yields `+00:00`) and **remove the frontend `'Z'`-append workarounds**; standardize parsing in one `parseUtc()` helper on the client.

**Implementation checklist** *(not started)*
- [ ] Add `UTCDateTime` TypeDecorator in `models.py` (or a `app/types.py`) and switch all datetime columns to it
- [ ] Replace all `datetime.utcnow()` calls with `datetime.now(timezone.utc)`
- [ ] Audit every `naive vs aware` comparison; remove the defensive naive/aware branches (e.g. `routers/nets.py` lobby logic)
- [ ] Update `template_local_to_utc()` and reminder service to produce/consume tz-aware UTC
- [ ] Remove `'Z'`-append hacks; add a single `parseUtc()` client helper and route all scheduled-time parsing through it
- [ ] Verify on SQLite (existing) **and** a scratch PostgreSQL instance: round-trip a scheduled net, a reminder projection, and an import/ICS-309 export
- [ ] Sequence this **before** flipping `DATABASE_URL` in the PostgreSQL migration

**Trigger:** complete alongside (and ahead of) the PostgreSQL migration. Low user-visible risk if done carefully; high risk if deferred until after the Postgres cutover.

### MUI Upgrade (v5 to v9)

**🔧 Move the frontend from MUI 5 to the current MUI 9** *(KC1JMH, 2026-12-03)*  
**Model:** Sonnet high for the codemods and fixes, Opus review gate on the behaviour checks; size **large**.  
The frontend runs `@mui/material` and `@mui/icons-material` 5.18. MUI 5 ships icons as CommonJS, so `frontend/vite.config.ts` carries an alias that points every icon at its ES module copy (the open entry in `STALE.md`); without it Vite 8 renders every icon as an object. MUI 9.6.0's exports map resolves the ES module files itself, and the [v7 migration guide](https://mui.com/material-ui/migration/upgrade-to-v7/) says to remove exactly this alias. There was no Material UI v8: the path is [v5 to v6](https://mui.com/material-ui/migration/upgrade-to-v6/), [v6 to v7](https://mui.com/material-ui/migration/upgrade-to-v7/), then [v7 to v9](https://mui.com/material-ui/migration/upgrade-to-v9/).

What it touches here (sized 2026-12-03 from the guides; counts are candidate files, not exact edits):
- Legacy `Grid` is removed in v9: 14 files. Codemod `v7.0.0/grid-props`, then check each responsive layout.
- `TextField` `InputProps`/`inputProps`/`InputLabelProps`/`SelectProps` move to `slotProps`: about 56 files. Codemod `deprecations/text-field-props`.
- Autocomplete `renderInput` params change shape (4 files), and `freeSolo`/`onInputChange` callbacks need a review (8 files each).
- Dialog `PaperProps`/`TransitionProps` move to slots (about 19 files); `disableEscapeKeyDown` is removed, which `ProfileSetupDialog.tsx` relies on to stay open, so that needs a hand-written replacement.
- Icons ending in `Outline` are removed (12 files), `Typography paragraph` is removed (5 files), system props on `Box`/`Typography` go to `sx` (codemod `v9.0.0/system-props`).
- Accordion summary markup changes (`FoldingFormSection.tsx`) and menu keyboard focus changes (39 files use `MenuItem`).
- React 18 stays (v9 supports React 17 to 19), but `react-is` has to be pinned to match React 18 per MUI's install guide. Emotion stays.
- Browser floor rises to Safari/iOS 17 and Firefox 121.

Plan: one branch targeting v9, worked in v6, v7, v9 order with the codemods first; remove the alias and its `STALE.md` entry; typecheck and build; then a desktop and phone pass in light and dark over net view, the forms, dialogs, autocompletes, the reports and their PDF/PNG exports, and a full docs-screenshot re-run. Nothing is broken today; the alias works.

### Offline-Capable Web Client (PWA)

**✨ Keep logging a net when connectivity drops, and sync on reconnect** *(KC1JMH)*  
**Model:** Opus for the sync and conflict design — this is a distributed-state problem, and the conflict rule below has a real data-loss failure mode. Sonnet for implementation once the design is settled.

**Stage one is now its own item.** Client ids, the queue, the conflict rule and the review list (prerequisites 1 to 4 below) are built as [Check-ins Without a Connection](#check-ins-without-a-connection). What stays here is the service worker (opening the app with no network, surviving a reload mid-outage) and the offline-presence signal.

An NCS running a net from a field site, an EOC on generator, or a rural home should be able to keep logging check-ins through a connectivity outage, with queued changes replayed when the link returns. Other participants should see that the NCS has gone offline and that net updates will resume once connectivity is restored, rather than silently watching a frozen net.

Offline operation in the browser requires a service worker to cache the app shell, which makes this a PWA. **This resolves the PWA-vs-native question previously flagged under Native Desktop Client below:** the offline requirement is the strongest driver for that work, and a PWA satisfies it without maintaining three native packages. Treat the PWA as the path forward and the native desktop client as likely redundant.

**Groundwork already in place.** Every check-in mutation now applies the server's authoritative single-row response to local state rather than re-reading the whole list (`frontend/src/components/netview/checkInActions.ts`), and a status change paints optimistically and rolls back on failure. "Refetch everything after a write" cannot work offline — there is nothing to refetch from — so that single-row apply is the reconcile primitive this feature builds on. Optimistic update is the same mechanism with the round trip deferred from milliseconds to minutes.

Reconnect resilience also shipped separately: the net socket now reconnects indefinitely, reconnects immediately when the browser reports `online`, and resyncs everything on reconnect via the `netResync` event — check-ins, roles, stats, can-hear, chat, activity log, and traffic. See DEVELOPMENT.md "Reconnect and resync". That covers *recovery* from an outage; it does not cover *working through* one.

**The PWA is the last piece, not the first.** A service worker is strictly required for only two things: cold-starting the app with no network, and surviving a reload mid-outage. Everything else people actually want during a net works in a plain page with the tab already open — IndexedDB needs no service worker, and neither do `online`/`offline` detection or the resync above. The realistic ARES/SKYWARN failure is not "the NCS opens a laptop with no internet"; it is "the NCS is mid-net and the link drops for ten minutes with the tab already open." Stage the work accordingly: durable queue and conflict handling first, service worker and installability last. Doing it in the other order spends the expensive effort on the rarer case.

**Prerequisites, in rough dependency order:**

1. **Client-generated IDs.** The server assigns `check_in.id` today. A check-in created offline has no id, so a queue cannot reference it and it cannot be edited before reconnect. A client-side UUID has to be carried through the model and honored by the create endpoint — this is a schema and API change, not a frontend detail.
2. **A durable queue.** Optimistic state is in-memory and does not survive a refresh, tab close, or crash — precisely the conditions a field deployment hits. Needs IndexedDB with an explicit replay order.
3. **A conflict rule.** This is the sharp edge, not a detail. `create_check_in` (`backend/app/routers/check_ins.py`) rejects with 400 "already checked in" when a callsign's latest row is not `CHECKED_OUT`. Two NCS operating offline on the same net will both log the same callsigns, and on reconnect the second operator's queued creates get rejected wholesale. This needs a merge policy decided up front; retry-with-backoff makes it worse, not better.
4. **Deferred-rollback UX.** A rollback 200 ms after a click is invisible. A rollback twenty minutes later, after the operator has moved on and the net has advanced, needs a reconciliation review screen showing what could not be applied and why. A toast is useless at that timescale.

**The offline-presence signal.** `backend/app/net_pause.py` already computes "no NCS present" and broadcasts `net_pause_change`, with a banner surface on the net view. Reuse that pattern rather than inventing a parallel one — but note the trigger differs: it keys off check-in *status*, not connectivity, so an NCS whose link drops still reads as present. The new signal should be driven by socket liveness, which `ConnectionManager` (`backend/app/main.py`) already observes when a WebSocket drops.

**Relationship to the TUI/packet client below:** that item also specifies offline command queuing and replay. The conflict rule and queue semantics should be designed once and shared, not solved twice with different answers.

### Native Desktop Client

**✨ Standalone NCS client application (Windows / macOS / Linux)** *(KC1JMH — back-burner)*  
**Model:** Opus (framework selection and packaging architecture). *Decision recorded:* the PWA question flagged here is resolved in favor of the PWA — see Offline-Capable Web Client above. Offline operation is the strongest driver for a dedicated client, a PWA satisfies it, and maintaining three native packages alongside it is hard to justify. Treat this section as likely superseded; revisit only if a concrete requirement emerges that a PWA cannot meet.  
A packaged desktop GUI application for NCS operators connecting to a hosted or self-hosted ECTLogger instance. Intended for single-operator NCS use; not a server. Targets scenarios where a browser is impractical but a full GUI is available. Proposed repo layout: `clients/windows/`, `clients/macos/`, `clients/linux/` with installable packages per release. Technology decision pending — evaluate Electron, Tauri, or native framework.

### TUI / Packet Client

**✨ Terminal-first NCS client for low-bandwidth and degraded-link operations** *(KC1JMH — back-burner)*  
**Model:** Opus (protocol design for the packet command mode is the hard part; the TUI itself is Sonnet work afterward).

Full spec and design notes: [`docs/concepts/TUI-PACKET-CLIENT.md`](https://github.com/bradbrownjr/ectlogger/blob/main/docs/concepts/TUI-PACKET-CLIENT.md)

Summary: a terminal UI (TUI) client and packet-optimized command protocol for running nets over SSH, local console, or packet radio links (~1200 baud). Two command modes — full terminal and abbreviated packet — with offline command queuing and replay on reconnect. Future phase includes a Winlink gateway for form-based check-in submission. Distinct from the desktop GUI client above: this is the degraded-connectivity and emergency deployment path.

This is separate from the standalone desktop client above. Both are back-burner until the web app and self-hosting are stable.

Its offline command queuing and replay overlaps directly with the Offline-Capable Web Client above. Design the queue semantics and the conflict rule once and share them across both clients — solving the same problem twice invites two different answers to "what happens when two operators logged the same callsign offline."

### SSH-Hosted TUI

**✨ Server-hosted terminal UI reachable over SSH** *(KC1JMH — idea capture)*  
**Model:** Opus (lands in the auth path and stands up a new internet-facing network service; both are squarely in the Opus tier per the model guidance above).

Full concept notes: [`docs/concepts/SSH-HOSTED-TUI.md`](https://github.com/bradbrownjr/ectlogger/blob/main/docs/concepts/SSH-HOSTED-TUI.md)

Summary: an operator runs `ssh ectlogger.us`, authenticates against the existing user database, and gets a Textual TUI for checking into and running nets. Nothing is installed on their machine — the app runs on our server, one forked PTY per SSH session. Auth is password plus TOTP first (registered SSH public keys later), reusing `POST /auth/login` verbatim so the existing lockout, rate limiting, and Fail2Ban jail all apply unchanged.

**Not the same thing as the TUI/Packet Client above, despite both being terminal UIs.** That one is installed on the operator's machine and targets packet radio and ~1200 baud links; this one is hosted by us and needs a working IP link end to end, so it does nothing for the degraded-connectivity scenario. Different transport, different auth model, no offline queue. The packet client's API-key decision does not carry over. Do not merge the two documents.

Prerequisite worth knowing before scoping: only one of the 68 users in the current database has a password set, since everyone else logs in by magic link — which has no meaning without a browser. Any milestone that ships SSH access needs a companion push to get operators to set passwords, or it ships to an audience of one.

### Self-Hosting Enhancements

**✨ Docker image for self-hosters**  
**Model:** Sonnet. Note: a fresh Docker install must never execute another deployment's roster fixes — the schema-changes-only rule in `backend/migrations/README.md` ("Migration content guidelines") is what keeps that true, so verify the image's migration step honors it.  
Official `Dockerfile` / `docker-compose.yml` for a one-command self-hosted deployment. Publish to Docker Hub alongside each release.

**✨ Net template portability between hosted and self-hosted**  
**Model:** Opus design (export format, identity/attribution model), then Sonnet.  
Allow net templates created on `app.ectlogger.us` to be copied to a self-hosted instance (and vice versa), preserving origin metadata for attribution. Opt-in sharing of logs and net stats between instances.

**✨ Cross-instance user stats sync**  
**Model:** Opus — federated identity/token exchange is an architecture decision with security consequences.  
Users who participate in nets on both hosted and self-hosted instances can opt in to aggregating their check-in stats across both. Requires a federated identity or token-exchange design.

**✨ Resilience against hosted server unavailability**  
**Model:** Sonnet (mostly an audit task: verify no hard-coded dependencies on the hosted instance, then fix what's found).  
Self-hosted instances should degrade gracefully if `app.ectlogger.us` is unreachable or permanently offline. No hard dependency on the hosted server for core net logging functionality.

---

## Parking Lot — Needs More Information

Items that were raised but need clarification, reproduction steps, or a design decision before they can be scheduled.

| Item | Source | Blocker |
|---|---|---|
| ham.live closure — onboarding displaced users | KC1JMH | ham.live is shuttering. No action needed, but inbound user migration is expected. Infrastructure scaling items (DB indexes, PostgreSQL migration path) have been added to the roadmap in anticipation. Worth monitoring signup rate in coming weeks. |

---

## Out of Scope (Decided)

| Item | Rationale |
|---|---|
| Disabling web self-check-in globally | Net managers can already configure this per-net if needed; a global kill switch is not warranted. |
| Mobile station sort removal | Confirmed intentional and appreciated; making it optional (Milestone 1) is sufficient. |
| FCC license lookup on check-in | US only, and the app serves Canadian stations too. See [QRZ Callsign Lookup](#qrz-callsign-lookup). (Brad, 2026-12-05) |
| RepeaterBook repeater search | Since 2026-03-03 its API is approval-only and paid for commercial use, and its policy names apps that re-serve repeater data to many users as unlikely to be approved. Repeaters stay entered by hand. (2026-12-05) |
| Club management: dues, treasury, bylaws | Outside net and emergency communications, and free club tools already exist. (Brad, 2026-12-05) |

---

## Backburner Ideas

Well-specified but deprioritized — not blocked on information (see Parking Lot for those), just not worth building right now.

**✨ Auto-check-in for subscribed stations on certain nets** *(field request, 2026-07-30)*  
Let a station be automatically checked in on nets they're subscribed to (surfaced via the existing subscription icon), for operators who reliably check into the same recurring net every week.

**Design decision (2026-07-30, KC1JMH):** if revisited, scope is belt-and-suspenders — the NCS/schedule owner must enable auto-check-in on the schedule **and** the individual station must opt in on their subscription. Neither side alone is sufficient.

**Why backburnered:** this request traces back to stations not realizing they needed to manually check in after opening the net view. That underlying discoverability problem has since been addressed directly — the command-bar rewrite, the flashing Check In button, and the check-in prompt dialog all now surface the action itself, which was the actual gap. Revisit only if reports of missed check-ins continue despite those fixes.

## For contributors

*Everything below is for people working on the code and the server. If you only want to know what is coming, the table above and the plans in Milestones 1 and 2 are all you need.*

> **Canonical location:** `docs/ROADMAP.md`.

> **Pruning policy:** completed items are removed from this file, not struck through. The changelog is the record of what shipped; this file is the record of what has not. Before deleting an item, confirm its user-facing outcome is in `docs/CHANGELOG.md` and any convention or decision worth keeping has been moved to `docs/DEVELOPMENT.md` or `docs/DESIGN.md`. This file does not keep a per-prune narrative of what was removed or why — that history lives in `docs/CHANGELOG.md` (user-facing outcome) and git history (implementation detail), not here.

### How the items are written

Items are grouped by milestone tier, then by theme within each tier. Each item carries a type tag:

- 🐛 **Bug** — confirmed broken behavior
- 🔧 **Improvement** — working feature that needs polish
- ✨ **Feature** — new capability
- 🔬 **Investigative** — needs reproduction before scoping

Priority within each tier is roughly top-to-bottom. Items from conversations are attributed to their source where useful for context.

#### Model recommendations for sub-agents

As of rev 25, each item carries a **Model:** line recommending which Claude model a sub-agent should use to implement it:

- **Haiku** — single-file, mechanical, precisely specified changes (delete dead code, fix a known line, add a badge column). Safe once the task is spelled out exactly.
- **Sonnet** — multi-file features and refactors that follow an established pattern with a clear spec. The workhorse tier for this codebase.
- **Opus** — architecture, security-sensitive design, data modeling, and anything touching auth/payments/time handling. Also used as a *review gate* on Sonnet work where noted.

Rule of thumb: Haiku and Sonnet can only maintain this codebase safely once files are small and patterns are extracted. That groundwork shipped with Milestone 0.4 (2026-07-06), so Milestone 1 items can now be assigned to smaller models as their **Model:** lines indicate.

#### Thinking levels for sub-agents

The model tier decides *who* does the work. The thinking level decides *how much reasoning budget is spent before the first edit*. They are independent, and the second one is the more common source of waste: an expensive model on a transcription task burns tokens restating a design that is already settled, while a cheap model with no budget at all on a concurrency question writes something that looks right and passes its own tests.

- **none** — the task is fully specified and the work is transcription. Repeated instances of a verified pattern, blank template files, one more field mapping against a proven builder.
- **think** — ordinary feature work against an established pattern with a clear spec. The default for Sonnet.
- **think hard** — more than one implementation looks correct and the wrong one fails quietly: concurrency, recurrence and timezone math, idempotency, and anything where running the same operation twice must not produce two records.
- **ultrathink** — schema, invariants, permission boundaries, and every review gate. Deliberately rare. If a plan has ultrathink on most of its packages, the packages are the problem, not the budget.

Items carrying a **Model:** line but no **Think:** line predate this convention; read them as `think` for Sonnet and Opus and `none` for Haiku.

#### Documentation coverage for sub-agents

Every item that changes user-facing behavior carries a **Docs:** line naming which of the help site's audience paths (see [DOC-STYLE.md](https://github.com/bradbrownjr/ectlogger/blob/main/docs/DOC-STYLE.md)) the work has to land in: **operators**, **net-control**, **net-managers**, **team-leads**, **admins**, **self-hosting**, **reference**, or **none**.

The line is not a reminder to write documentation afterward. It is part of the item's scope, the same as its migrations and its tests, and an item is not done until those pages exist. A feature that reaches production undocumented is a feature most of its audience will never find, which is how a net manager ends up asking for something that shipped four months ago.

Two rules make this survive contact with a real build:

- **Name the paths, not the files.** "Docs: net-managers, reference" is checkable by whoever reviews the merge. "Update the docs" is not.

---

### Milestone 0 — Codebase Health & Maintainability

*The bulk of this milestone (0.1 confirmed bugs, 0.2 orphaned code, 0.3 guardrails, 0.4 the modularity and componentization program) completed between 2026-07-03 and 2026-07-06 and has been pruned. What it delivered: a test suite and CI pipeline, React error boundaries, WebSocket resilience, SMTP timeouts, IANA timezone validation, composite indexes, shared frontend hooks, `app/permissions.py`, the backend router facades, and the frontend page splits. The patterns those splits established are documented in [`docs/DEVELOPMENT.md`](https://github.com/bradbrownjr/ectlogger/blob/main/docs/DEVELOPMENT.md) ("Backend router-split (facade) pattern", "Frontend component-split pattern", "Post-split verification checklist").*

***Milestone 0 is complete as of 2026-07-29.** Every section has shipped and been pruned. Section numbers are not reused, so commit messages and docs referencing "Milestone 0.4" or "Milestone 0.7" still resolve against the changelog. New codebase-health work should open a new section here rather than reopening a pruned one.*

#### 0.8 — Add swap to the production host *(operator task — needs root)*

**⚠️ Manual task for Brad.** Not a code change and not something the agent can do: the
deploy account's passwordless sudo covers only the `ectlogger` service, so these need an
interactive sudo password.

**Why:** on 2026-09-03 a routine `npm run build` on production was OOM-killed partway
through. Vite empties `frontend/dist/` before it writes anything, so the kill left the site
with **no `index.html` at all** — a full outage (Caddy's `try_files {path} /index.html` had
nothing to serve) whose only symptom was the single word `Killed` at the end of otherwise
normal build output. The API stayed up; the web app did not. Recovery was a rebuild, about
three minutes.

The host is **1880 MB with no swap**, and the frontend is a single ~2.9 MB chunk that keeps
growing. The immediate mitigation is already in place and documented in
`.github/copilot-instructions.md`: builds now run with
`NODE_OPTIONS=--max-old-space-size=1024` plus a mandatory post-build check that
`dist/index.html` exists. That narrows the window but doesn't remove it — the bundle will
eventually outgrow the cap.

**Before running:** take a snapshot/backup of the VPS first. These commands write a 2 GB
file to `/` (79 GB total, 63 GB free as of 2026-09-03) and edit `/etc/fstab` and
`/etc/sysctl.conf`. A bad `/etc/fstab` line can prevent the host from booting cleanly, so
have a way back.

```bash
ssh ectlogger@app.ectlogger.us

sudo fallocate -l 2G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile

# Persist across reboots
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab

# Only fall back to swap under real pressure (default 60 is too eager for a server)
sudo sysctl -w vm.swappiness=10
echo 'vm.swappiness=10' | sudo tee -a /etc/sysctl.conf

# Verify
swapon --show
free -m
```

**Verify `/etc/fstab` before rebooting:** `sudo findmnt --verify --verbose` should report no
errors. Once swap is live, an unbounded build should no longer be able to take the site
down, though the heap cap and post-build check are worth keeping either way.

**Follow-up worth considering separately:** the 2.9 MB single chunk is the underlying cause.
Code-splitting it (`manualChunks` / dynamic imports) would cut build memory *and* speed up
first load for users. That's a real refactor with its own regression risk, so it belongs on
its own rather than bundled into this.

#### 0.9 — Second test instance on the dev host *(partly an operator task — needs root)*

**🔧 A place for `feature/teams` to bake that does not cost us beta** *(KC1JMH)*
**Model:** Sonnet for the one code change. **Think:** think. The rest is configuration and operator steps.

The Teams module is a long-running feature branch measured in months. Under the current setup, testing it on beta means beta stops mirroring production, and every bug report that arrives in the meantime has nowhere to be reproduced. A second instance on this host solves it, and the host is nowhere near its limits: 96 GB of RAM and 12 cores, currently running one instance.

**Which branch goes where, and it is the opposite of the obvious assignment.** Existing beta stays on `main` — it is the instance that must keep mirroring production so bug reports can be reproduced against what users are actually running. The **new** instance tracks `feature/teams`. The unstable work goes on the new box, not the established one.

**Prerequisite code change, and it lands on `main` rather than the feature branch.** `BACKEND_PORT` is already read from `backend/.env`, so the backend side is free. The frontend port is hardcoded in three places — `--port 3000` in `start.sh`, and `port: 3000` in both the `server` and `preview` blocks of `frontend/vite.config.ts`. Add a `FRONTEND_PORT` env var following exactly the pattern `BACKEND_PORT` already uses, defaulting to 3000 so nothing existing changes. **Port 3001 is already in use** by something outside this container's process view, so the second instance takes 3002 and 8002.

**Check disk before starting.** `/` is 3.7 TB at **100 % with about 7.2 GB free**. A second checkout is roughly 660 MB with `node_modules` and the venv, and a Vite build wants scratch on top of that. It fits, but not comfortably — clear space first rather than discovering this mid-build.

**Steps that do not need root** (run directly on this host — it is the session's own host, never an SSH target):

```bash
# 1. Clone the feature branch into its own directory
git clone "$(git -C /home/bradb/ectlogger remote get-url origin)" /home/bradb/ectlogger-teams
cd /home/bradb/ectlogger-teams && git checkout feature/teams

# 2. Backend environment
python3 -m venv backend/venv
backend/venv/bin/pip install -r backend/requirements.txt

# 3. Frontend dependencies
cd /home/bradb/ectlogger-teams/frontend && npm ci

# 4. Config: its own ports, its own database, and its own SECRET_KEY.
#    Write backend/.env with BACKEND_PORT=8002, a DATABASE_URL pointing at this
#    instance's own SQLite file, EMAIL_ENABLED=false and SMTP_HOST=127.0.0.1.
#    Write frontend/.env with FRONTEND_PORT=3002, VITE_SERVE_MODE=preview, and
#    VITE_API_URL pointing at whatever hostname this instance ends up served on.

# 5. Build the frontend (vite preview serves a static build; git pull alone is never enough)
npm run build
```

**The email guards are the one step that must not be skipped or improvised.** A fresh `.env` on a new instance is a brand-new way to mail real operators from a test, and Teams introduces reminders, review requests, invitations, and callout notices — every one of them a new sender. `EMAIL_ENABLED=false` and `SMTP_HOST=127.0.0.1` go in before the service ever starts, not after the first send.

**Start this instance on a fresh database with de-identified fixtures, not a copy of production.** The Teams concept documents already require de-identified fixtures for this module's testing, and a third copy of production's real member data is a privacy cost with no matching benefit. Teams migrations must never run against beta's database, which holds that copy. Where a real-data smoke test is needed, run it against beta's existing copy rather than making another one.

**Steps that need root, so they are Brad's** (`! sudo ...` from the prompt runs them in-session). First `/etc/systemd/system/ectlogger-teams.service`, which is the existing unit with the paths changed:

```ini
[Unit]
Description=ECTLogger Teams branch test instance
After=network.target

[Service]
Type=simple
User=bradb
Group=bradb
WorkingDirectory=/home/bradb/ectlogger-teams
Environment="PATH=/home/bradb/ectlogger-teams/backend/venv/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
Environment="NODE_PATH=/home/bradb/ectlogger-teams/frontend/node_modules"
ExecStart=/bin/bash /home/bradb/ectlogger-teams/start.sh --service
KillMode=mixed
KillSignal=SIGTERM
TimeoutStopSec=30
Restart=on-failure
RestartSec=10
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
```

Then a `/etc/sudoers.d/ectlogger-teams` granting the same five verbs the existing file grants for `ectlogger` (start, stop, restart, is-active, status), so this instance can be managed without a password the way the first one is. Then `systemctl daemon-reload && systemctl enable --now ectlogger-teams`. Finally, nothing on this host proxies `ectbeta.lynwood.us`, so a hostname for the new instance is a change wherever that reverse proxy actually lives.

**Verify** with `systemctl is-active ectlogger-teams`, a request to `:8002/docs`, and a request to `:3002/` — then confirm the original instance is still answering on 3000 and 8000 and still on `main`.

**This does not change how production is built.** Building production's frontend here and shipping the artifact has been standard since 2026-09-15 because production's 1.8 GB VPS gets OOM-killed building its own. The one rule when Teams eventually ships: the production build comes from **`main` after the merge**, never from the teams instance's branch checkout, and still with `VITE_API_URL=https://app.ectlogger.us/api` passed explicitly on the build command.
---

## Feedback Attribution

| Handle | Net role |
|---|---|
| AA1GM — Joel Huntress | Net manager, Maine Dirigo DMR Net |
| KC1UIX — David Lounsbury | YCECT multi-repeater SKYWARN |
| W1BKW — Brian Wall | Regular participant, ham.live nets |
| W1MTW — Mark Carlson | Net participant (mobile user) |
| N1GSK | Net participant (mobile user), Maine Dirigo Net |
| N1KWG — Ken Geddes | NH ARES Assistant SEC (SKYWARN), Greater Manchester ARES |
| NA1T — Steve | Emergency Coordinator, Greater Nashua ARES |
| KC1JMH — Brad Brown | Developer / net manager / WSSM Club Secretary / Cumberland County ARES EC |
