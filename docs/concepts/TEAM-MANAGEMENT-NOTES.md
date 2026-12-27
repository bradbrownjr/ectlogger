# Team Management Spec Draft (Back-Burner)

Last updated: 2026-12-08

This document is a structured draft spec for a future Team Management module. It is intentionally scoped as back-burner work while core web app stability and self-hosting priorities are completed.

The September expansion incorporates Joel, AA1GM's NH-ARES membership needs, Brad's contact/training/capability spreadsheets, personal station equipment and team asset custody, and researched guidance on activation, preparedness, training, and demobilization. Brad's inherited WSSM-ECT manual and York/Strafford examples inform the local pilot. Greater Manchester ARES resources add demonstrated station readiness, digital-message exercises, staged preparation, kit operating guides, local timecards, and station-specific after-action review. Everything described as a new Teams, callout, or planning workflow below is proposed, not shipped. This expands the concept without changing the roadmap's priority or authorizing implementation.

Related roadmap references:

- [docs/ROADMAP.md](../ROADMAP.md) > Milestone 2 > Team Management Module — the module itself.
- [docs/CHANGELOG.md](../CHANGELOG.md) (2026-08-02) — the per-net "can hear" station-to-station coverage logging that section 5.6 below builds on has already shipped; its roadmap entry was removed once complete, per this project's convention of dropping shipped items from ROADMAP.md rather than leaving them checked off in place.

## Document Map

The Team Management concept is four interlinked documents, split once it outgrew a single readable file. **Section numbers are global across all four** — there is exactly one section 5.13 and it lives in the assets document. A cross-reference to "section 5.14" means the section carrying that number, in whichever document owns it. Do not renumber on a future move; update this table instead.

| Document | Owns | Teams phases |
|---|---|---|
| [Hub — Team Management](TEAM-MANAGEMENT-NOTES.md) (this file) | 1–4, 5.1–5.11, 5.16, 5.20–5.23, 6–9, execution-plan overview, 11, 12 | M0, M1, M1B, M1C, M2, M3, M4 |
| [Assets, Kits, and Custody](TEAM-ASSETS-CUSTODY.md) | 5.13 | M3A |
| [Activation, Tag Board, and Callouts](TEAM-ACTIVATION-CALLOUTS.md) | 5.14, 5.15, 5.18, 5.19 | M1A, M3B |
| [Incident and Drill Planner](TEAM-INCIDENT-PLANNER.md) | 5.12, 5.17 | M5, M6 |

This hub owns everything shared: problem statement, goals and non-goals, scope boundaries, personas, the user-story index, the data-model conventions, the permissions matrix, the privacy classification, the phase overview with model assignments, and the reference bibliography. Read it first; nothing in the other three is standalone design. The three child documents keep their own phase sections, phase-specific validation cases, and phase-specific open questions, so each is executable on its own once this hub has been read.

[Team Roster and Site Data Points](TEAM-ROSTER-DATA-POINTS.md) (2026-12-08) owns no section. It is M0 source data: Brad's roster column list, the data points ARES, RACES, AUXCOMM and CERT sources ask for, and what to record about shelters and PODs, with each point's source.

Sections that moved out are left below as one-line pointers rather than being renumbered away, so that every existing "see section 5.x" reference in the codebase and the roadmap still lands somewhere useful.

## Built Ahead of Teams: Migrate, Don't Rebuild

Some of this concept shipped early, scoped to a single net, for the Cumberland County ARES Simulated Emergency Test of 2026-10-24. Each piece was shaped to match the design here so it can be lifted into the Teams module rather than built a second time. **Whoever builds a Teams phase that covers one of these rows starts from the shipped code and migrates its rows; do not write a parallel model.** Each row names the shipped tables and code, and where in this concept it lands.

| Shipped (net-scoped) | Code | Lands in | Migration notes |
|---|---|---|---|
| Coverage sites: offices, shelters, repeaters and nodes, with primary offices (2026-10-21) | `CoverageSite`, migration 083, `routers/coverage_sites.py`, `components/forms/CoverageSitesEditor.tsx` | Section 5.6 `TeamLocation` | Field-for-field the same shape (name, type, location string the map already parses). Promote a team's recurring sites to `TeamLocation` rows by manager review: propose candidates across past nets by name plus coordinates (or town when there are none), and let the manager confirm each merge; never merge on a string match alone. Then point the net's site at the team location instead of owning a copy, which is also what makes a site's coverage history (what it reached, in which drill) readable across nets. `infrastructure` sites (repeaters, nodes) map to team assets or team frequencies (5.13), not locations. |
| Imported EMA site lists: POD, staging, hospital and other types, address, coordinates, notes, the sheet's other columns, and the supported flag with its staff-only visibility (2026-10-21) | `CoverageSite.address/latitude/longitude/notes/details/is_supported`, migration 085, `routers/coverage_sites.py::read_site_file` and `_site_list`, `services/site_coverage.py::coverage_site_in_use`, `utils/siteImport.ts`, `components/forms/ImportSitesDialog.tsx` | Section 5.6 `TeamLocation` | An agency's list belongs to the team, not a net: import it once into team locations and let each drill pick the ones it supports. Carry the visibility rule over unchanged: a location the team doesn't staff, and every location's address, contacts and other details, are staff-only, because a public list of possible shelters sends people to closed ones. `details` is the sheet's unmapped columns as label-to-value JSON; keep it rather than inventing columns per agency. There is deliberately no "copy sites from another net": Teams is that feature. |
| The site a check-in row is at | `CheckIn.coverage_site_id` | Section 5.6 `team_location_id` | Per check-in **row**, not per callsign, so a team that rechecks from another shelter keeps each visit apart. `team_location_id` must keep that rule. |
| Coverage between sites, reach to primary offices (two-way, relay, one-way, none) | `services/site_coverage.py::build_site_coverage` (read-time rollup) | Section 5.6 `TeamLocationCoverage` | Already the read-time rollup 5.6 asks for, over one net. Teams widens the input to many nets and adds recency; the reach rules and the per-row grouping carry over unchanged. |
| Repeater and node access results with notes | `CoverageAccess` | Sections 5.6 and 5.13 | "Got into the UHF repeater from this shelter" is location-to-asset evidence; keep the note, which is what explains a failure. |
| Stations reached outside the net, by county | `CoverageContact` | Section 5.6 outputs | Counties reached is a team-level coverage finding across drills. |
| Drill plan: overview, objectives with HSEEP ratings, schedule of events, prepared ICS-213s per site, printed site packets (2026-10-21) | `DrillPlan`, `DrillObjective`, `DrillEvent`, migration 084, `routers/drill_plans.py`, `pages/DrillPlan.tsx`, `components/drill/` | Section 5.12, phases M5 and M6 | One plan per net. The overview, objectives and schedule are 5.12's "context and objectives" and requirements; objective ratings are the after-action results M6 reviews. A schedule row assigns a message to a **place**, never a person, so it is not the second staffing system 5.12 refuses. When the incident record (roadmap "Incident Operations Log") exists, re-parent the plan from the net to the incident; a multi-net drill is the reason to. |
| Prepared messages tracked through traffic | `DrillEvent.form_id`, `traffic_forms.file_form` | Section 5.12 "Operate, then review" | Sending files an ordinary DRILL `Form`; status is read from its chain of custody, never stored on the row. Keep it that way: traffic is the record. |
| Exercise marking and the blank ICS-213 pad | `app/traffic/exercise.py`, `traffic/print/ExerciseMarking.tsx`, `traffic/BlankIcs213Dialog.tsx` | Section 5.12 form support | Every form family added later inherits the marking for DRILL traffic. |

## 1. Problem Statement

Current team operations rely on shared spreadsheets for staffing, training, and readiness tracking. This creates:

- weak access control and auditability
- data quality drift
- duplicate records
- poor self-service for member updates
- manual effort for reporting (including ARES-style reporting)
- no way at all to record who is physically where during an activation, unless a net happens to be running

Goal: provide a secure, role-based team management experience integrated with existing ECTLogger net activity, answering four practical questions: **Who belongs to our team? What can they do? Who can help with this particular assignment? And right now, who is where?**

The fourth question is the one the app currently cannot answer in any form. The only existing mechanism for recording presence is a net check-in, which records a station being on the air rather than a person being in a place, and which is unavailable to a non-radio volunteer or an unlicensed helper. Section 5.19 answers it directly and depends on almost nothing, which is why it is scheduled immediately after the roster rather than behind the planner.

### Stakeholder Input and Evidence

- Joel describes an onboarding and retention problem, plus an EC reporting need: distinguish active deployable members, active non-deployable members, reserve members, and historical records (departed members and Silent Keys).
- Brad needs members to maintain their own information, with a manager-assisted path for people who prefer phone or paper. His spreadsheet also captures training, station capabilities, local administrative details, and exercise participation.
- Brad's proposed incident/drill planner starts with objectives and required services, bands, and modes, then identifies suitable people and helps prepare the appropriate incident forms.
- Brad's equipment example includes a home FT-991A/computer setup that can be disconnected for deployment, an FT-817ND QRP setup with a PC interface, vehicle-mounted VHF/UHF FM/DMR equipment, and deployable HF antennas/mast. His team also supports two EMA offices, a communications trailer, and a backpack go-kit whose contents and current holder must be tracked. These are member-reported examples, not verified model specifications or an inventory audit.
- Brad is taking over as county EC and needs continuity of procedures, contacts, and training through a leadership transition. His proposed callout combines prearranged storm monitoring on the primary repeater/PACE alternatives with optional Twilio SMS from ECTLogger. SMS is a proposed additional channel, not the activation authority or a prerequisite for team participation.
- The [public NH-ARES membership form](https://secure.ema.arrl.org/qilan/ares/NH/ARES_membership_app_new), reviewed 2026-09-15, includes roster disclosure choices, fixed/mobile/portable band-and-mode capabilities, emergency power, activation availability, affiliations, and training. Its EC reporting interface has not been reviewed; no registration was submitted. Its existence does not establish what reporting, approval, or update workflows are available behind login.

The product opportunity is a living readiness roster with a short, welcoming entry path. A new volunteer should be able to express interest before knowing every radio specification or completing a training program. Better onboarding can remove friction; whether it improves recruitment and retention must be measured during the pilot.

### Local Manuals and Reference Findings (Reviewed 2026-09-15)

| Source | Finding and consequence for this concept |
|---|---|
| [WSSM-ECT public resource page](http://www.ws1sm.com/ECT.html) and [inherited operations manual, version 09.25](http://www.ws1sm.com/Forms/WSSM-ECT-ARES-RACES_Ops_Manual_Simple_PDF.pdf) | The manual describes Cumberland County EMA approval of operations, county ownership of equipment, responder/leadership training, net procedures, and archived after-action reporting. Preserve these as the inherited baseline; confirm the current agreement, authority, inventory, and requirements before adoption. |
| [York County Emergency Communications Team](https://k1yem.com/) | Its public description includes unlicensed helpers and says the team is EMA-directed rather than ARES/club-affiliated. Support program-specific affiliations and support roles instead of assuming every emergency communications team is an ARES unit. |
| [YCECT Operations Manual, March 12, 2025](https://k1yem.com/wp-content/uploads/2025/03/YCECT-Operations-Manual.pdf) | Useful patterns include resource/relay/home operator and facilitator roles, graduated alerts, monitoring and telephone recall, execution checklists, SITREPs, and staged training. Some scheduling/EMA-duty sections are unfinished. Its activation and mobilization paragraphs list different repeater entries (147.345 versus 147.234); verify locally before reuse. |
| [Strafford County NH-ARES page](https://nh-ares.org/strafford.php) | Describes agency support, mutual aid, community events, repeater/simplex/NBEMS resources, flexible commitment, home-based contributions, and introductory education. Use these onboarding and mission patterns; this page does not establish a complete current local manual or training calendar. |
| [Greater Manchester ARES Winlink training](https://gmares.org/winlink-training-resources/) and [NBEMS training](https://gmares.org/nbems-training/) | Distinguish internet/Telnet, RF gateway, and direct peer-to-peer operation; modules also cover forms, relaying through Winlink, printing, and FLamp. Model tested paths and end-to-end task evidence, with linked learning resources rather than a single digital-capable checkbox. |
| [GMARES hurricane preparation checklist, 2024](https://gmares.org/wp-content/uploads/2024/08/Preparing-for-a-Hurricane-and-ARES-Operations-2024.pdf) | Separates preseason, member prestorm, and leadership prestorm preparation, including live digital tests, battery tests, family arrangements, availability polling, backup staffing, and tentative 72-hour planning. Use locally approved staged checklists; neither that duration nor checklist completion is deployment authority. |
| [GMARES VHF/UHF go-box article](https://gmares.org/wp-content/uploads/2023/04/VHF-UHF-Go-Box.pdf) | Describes equipment assembled for home and portable use. Attach operating guides to configurations, covering connections, accessories, power, setup, and functional tests; do not import the article's equipment choices or historical prices as requirements. |
| [GMARES forms library](https://gmares.org/forms/) | Provides an NH ARES timecard and a station-oriented after-action template alongside message/activity forms. Add reviewed local reporting mappings and resource-linked observations; these examples do not establish Maine reporting requirements. |

Public material is evidence for design, not a live dispatch configuration. Retain each source URL, document version, reviewed date, section/page, local owner, and adoption decision. Separate inherited practice, neighboring examples, national guidance, and approved local rules. Reconcile conflicts rather than silently preferring whichever source was imported last. Published names, contact details, schedules, equipment lists, and frequencies require confirmation before operational use; public availability is not permission to bulk-import contact data or enroll anyone in SMS.

The WSSM page/manual were retrieved over their supplied HTTP URLs after the browser's HTTPS fetch failed; the Strafford page was readable without the trailing slash. This review neither edits those external documents nor endorses every technical or regulatory statement in them. Use authoritative program/agency sources for credentialing and radio-service rules.

### Fit with the Existing Project

The current app uses a React/MUI frontend and a FastAPI/SQLAlchemy backend, with SQLite today, schema changes as Alembic revisions (since 2026-12-06), and a PostgreSQL move on the roadmap. Code and documentation reviewed for this concept establish these integration points:

| Existing foundation | Reuse and boundary |
|---|---|
| `User` identity, amateur/GMRS callsigns, profile, and authentication | Link an account to membership records; do not introduce another login or expose private team fields through public operator profiles. |
| `Contact`, created from check-in history | Optional identity bridge for known stations. It requires a callsign and its routes are platform-admin-only; it cannot serve as the Teams roster for prospects or manager-maintained records without accounts. |
| `NetTemplate`, `Net`, `CheckIn`, `NetRole`, and schedule staff | Reuse schedules, operational activity, and operational permissions. Team membership does not itself grant NCS, logger, or schedule staff privileges. |
| `Frequency`, band derivation, `CanHearReport`, and existing maps | Reuse channel choices and observed paths; record an operator's usable capability combinations separately. Equipment capability and a demonstrated RF path are different evidence. |
| Traffic forms, ICS-213, ICS-309, and CSV/PDF exports | Reuse message handling and communications logs. A future plan must not generate fictional operational activity. |
| Public Service Events concept | Posts, shifts, attendance, and ICS-204/205 are planned there; these are dependencies, not currently available Teams features. |

Primary implementation references: [models](../../backend/app/models.py), [permissions](../../backend/app/permissions.py), [contacts](../../backend/app/routers/contacts.py), [Development Guide](../DEVELOPMENT.md), and [UI Design Reference](../DESIGN.md).

#### Integration Facts Verified Against Current Code (2026-09-16)

The prose above describes intent. These are specific properties of the shipped schema that a later implementer will otherwise rediscover the hard way, and that constrain several sections below. Recheck them at implementation time; they were true at this review.

| Fact | Consequence for Teams |
|---|---|
| `Frequency` is a **shared, app-wide table** joined to nets through the `net_frequencies` association table, not a per-net child row | A team PACE entry (5.4, 5.14) references an existing `Frequency` row. It must not create a team-local copy of a channel, and deduplication in the PACE-first ordering is therefore reference identity, not string comparison. Note the trap: because rows are shared, editing one to fix a team's channel silently edits it for every net that already uses it. Team-specific labelling belongs on the PACE entry, never on the shared `Frequency` row. |
| `NetStatus` includes `CANCELLED` and `DRAFT` as real rows, not deletions | Participation rollups (5.5) must exclude both. A cancelled occurrence exists precisely so the reminder scheduler can see the slot was intentionally skipped; counting it would credit attendance at a net that never happened. |
| `CanHearReport.frequency_id` is **nullable** | The frequency-scoped coverage findings in 5.6 must render "frequency not recorded" as its own case. It is neither a repeater path nor a simplex path, and collapsing it into either invents a finding. |
| There is **no net-level DEMO flag**. `DEMO` is a value of `TrafficTestCategory`, scoped to traffic forms only | Do not write a rollup that filters "demo nets" — the column does not exist. If Teams reporting needs to exclude practice nets, that exclusion has to be designed, not assumed. |
| Datetime columns are **naive UTC by convention**; `DateTime(timezone=True)` silently drops the offset on SQLite | Teams adds a large number of dated columns (effective dates, confirmations, due dates, custody timestamps, consent timestamps). Adopt the `UTCDateTime` TypeDecorator from the roadmap's UTC-Aware Datetime Hardening item rather than adding a further tranche of naive columns that later need the same sweep. See Sequencing below. |
| Schema changes are Alembic revisions (adopted 2026-12-06; until then, hand-numbered scripts with no versioning) | Teams tables are written as Alembic revisions from the first one. See DEVELOPMENT.md "Database Migrations". |

#### Sequencing Against Existing Roadmap Prerequisites

Two roadmap items under Milestone 2 sit underneath this module rather than beside it:

- **UTC-Aware Datetime Hardening** should land first, or Teams contributes dozens of new naive-UTC columns to the sweep it is meant to end. This is cheap to honor early and expensive to retrofit.
- **Schema tooling** is settled: Alembic, adopted 2026-12-06, before M1 creates the first Teams tables.

Neither is an absolute blocker — M0 discovery is entirely independent of both, and can proceed in parallel — but M1 should not create tables before they are resolved.

#### UI Conventions for the New Surfaces

Teams introduces a top-level page, a roster, member/asset detail views, and several multi-tab editors. Every one of those is a surface the project already has hard rules for. Read [`docs/DESIGN.md`](../DESIGN.md) before adding any of them; the rules that will bite this module specifically are the `<Tabs>` scrollable/swipe requirement (the Teams member detail and admin editors are multi-tab by nature), the `<CardActionButton>` and split `<CardActions>` convention (a roster or asset card carries both management and view-only actions, which is exactly the case that convention exists for), the FAB sizing rule, and the icon-color table. A new module is the most likely place for these to drift, because nothing existing is being edited to remind the implementer they apply.

#### Deployments With a Single Team

Most self-hosted instances will have exactly one team, and the hosted instance starts that way. Do not make single-team operation pay the multi-team tax: a team selector with one option, a required team choice on every net, or a "which team?" step in onboarding is friction with no purpose there. Where a deployment has one team, default to it and keep the selector out of the way; the data model stays multi-team throughout, since the privacy boundary is what makes it correct and collapsing it would have to be undone the first time a second team appears.

## 2. Goals and Non-Goals

### Goals

Four principles from Brad (2026-12-08) that every goal below is read against:

- **Any country.** Usable by teams across the US, in Canada, and possibly
  beyond. Programs, licence classes, course catalogs, regions and paper sizes
  are data a team picks, never US assumptions in the schema. See section 5.20
  "Profile scoping" and [TEAM-ROSTER-DATA-POINTS.md](TEAM-ROSTER-DATA-POINTS.md)
  "Outside the US".
- **Teams of any formality manage themselves.** A team may be ARES, RACES, a
  CERT, several of those at once, or a group of volunteers with no program at
  all. Nothing assumes a program the team has not chosen, and no platform
  administrator is needed to run one.
- **Members keep their own records.** Onboarding starts with an application
  the team lead approves. The applicant fills in as much or as little as they
  are comfortable sharing, and after approval maintains their own record, so
  the coordinator reviews rather than types (section 5.7).
- **Paper is a first-class output.** Team and individual deployment checklists,
  PACE plans, manuals and field notebooks print or export as PDF, each member
  printing their own from the contents the team's leadership sets (section
  5.21).

- Replace spreadsheet-based team tracking.
- Ease new-team onboarding with downloadable, versioned CSV templates and guided imports for supported record types, not just member rosters.
- Let users safely maintain their own profile/team data.
- Restrict cross-user edits to staff with the relevant delegated team permission.
- Link net participation to team records and reporting.
- Record who is where during an activation, drill, or work session without requiring a net, an event, a plan, or a radio.
- Support multiple team memberships per user.
- Support pre-user records that can later link to a platform account.
- Make onboarding and recurring updates usable on a phone, with saved progress and manager-assisted entry.
- Give ECs and delegated AECs scoped responsibility for organizational units and their rosters.
- Distinguish membership stage, field deployment willingness, home-based participation, qualifications, and current availability.
- Find members by specific tasks and usable combinations of service, band, mode, station type, training, power, and location.
- Keep data current through confirmation dates, review queues, and configurable reminders.
- Preserve departed-member and Silent Key history while removing those records from routine outreach and staffing suggestions.
- Build incident/drill objectives into reviewable communications plans and candidate lists, sharing the Events staffing workflow.
- Separate home, vehicle-installed mobile, and deployable setups while linking configurations that depend on the same physical equipment.
- Track team-managed radios, antennas, batteries, power supplies, kits, and trailers, including ownership, contents, current assignment, condition, and custody history.
- Let authorized staff answer "Where is the go-kit, who has it, is it complete, and can we use it?" without searching messages or relying on memory.
- Maintain per-item preventive maintenance schedules, repair/service history, and comparable antenna-system SWR sweep records, with due-work visibility and task-specific readiness consequences.
- Support approved activation procedures, radio/PACE rendezvous instructions, and optional consent-based SMS with human acknowledgment and follow-up.
- Connect task-book progress, local training schedules, personal preparedness, and site requirements to printable deployment packets.
- Track incident arrival, relief, release, and return separately from radio check-ins; preserve procedures and authority through coordinator succession.
- Distinguish reported equipment capability from demonstrated communication paths, with dated tests and visible dependencies or failures.
- Make seasonal/event preparation, transferable kit operating instructions, and end-to-end messaging exercises reusable across home, mobile, and deployable setups.
- Map participation to approved local report formats and turn station-specific after-action findings into owned, retestable improvements.

### Pilot Success Measures

Establish a baseline with one Maine team and, if willing, one NH-ARES unit. Proposed targets to validate in discovery:

- A prospect can submit the minimum application on a phone in five minutes without completing the equipment inventory.
- A member can confirm an unchanged profile in two minutes; assisted confirmation is equally valid and attributed to the assisting manager.
- An EC can answer the agreed capability-search scenarios in section 5.10 in under one minute without exporting a spreadsheet.
- Every imported source row is reconciled as imported, matched, skipped, or unresolved; no source columns silently disappear.
- The pilot dashboard shows application completion, time awaiting staff response, roster freshness, and interested-to-trainee/active progression. Agree target improvements after collecting the baseline; do not infer age or collect date of birth merely to measure recruitment.
- Before retiring the pilot spreadsheet, coordinators accept a roster export, readiness report, and monthly participation total against a manually checked sample.
- In the asset pilot, every registered asset has a resolved current assignment or an explicit discrepancy with a responsible staff member. A coordinator can locate the backpack kit's recorded holder and see readiness/return status in under one minute.
- In a callout exercise, staff can distinguish provider delivery, member acknowledgment, availability, and deployment authorization; a member without SMS/internet can follow the previously issued radio plan and be recorded by NCS.

### Non-Goals (initial release)

- Full parity with VolunteerHam or HamClubOnline feature sets.
- Cross-instance federation/sync for team data.
- Complex compliance automation beyond baseline privacy controls.
- Automatic dispatch, automatic credential certification, or automatic incident-command approval.
- A guarantee to generate every agency's required ICS package from band/mode checkboxes alone.
- Operating a telecom network, a standalone learning-management system, procurement/accounting/depreciation software, or a merchandise inventory system. Operational equipment inventory/custody (5.13) and an optional external SMS provider integration (5.15) are in scope.
- Replacing public warning systems, guaranteeing SMS delivery, or sending automatic weather-triggered deployment orders. Local alert procedures remain human-approved.
- Controlling radio software, automatically transmitting exercise traffic, or bundling third-party training/software. Initial digital exercises coordinate and record work performed with external tools.

## 3. Scope

### In Scope (phaseable)

- Teams area in primary navigation.
- Team creation, discovery, privacy mode, and membership workflows.
- Team roster and member profile fields relevant to emergency comms readiness.
- Team role-based permissions.
- Team-linked net participation rollups.
- Reporting outputs that help EC workflows and ARES-style summaries.
- Structured capability search and a phased incident/drill planning layer.
- Personal equipment/configuration records and team asset inventory, kit manifests, checkout/transfer/return, repair, and decommissioning.
- Versioned procedures/PACE plans, controlled callouts, optional Twilio SMS, task books/training schedules, deployment packets, and personnel accountability.
- A tag board: lightweight presence accountability for the common case where a team needs to know who is where and does not need a net. See section 5.19.
- Guided team setup for a new EC: a policy register with visible defaults, and sourced ICS/ARES hints attached to the decisions they bear on. Advisory only. See section 5.20.

### Out of Scope for now

- Native desktop-specific team workflows.
- Third-party API integrations with external club systems.
- Automated legal policy generation.
- A separate Teams implementation of per-event staffing. The planner integrates with Events as described below.

### Boundary against Public Service Event Support

[`PUBLIC-SERVICE-EVENTS.md`](PUBLIC-SERVICE-EVENTS.md) covers staffing the communications
positions of a marathon, bicycle ride, or sled race. It overlaps this module on hours,
contact details, and rosters, so the split is fixed here and stated identically in both
documents:

> **Events own per-event posts, shifts, sign-in and sign-out, and the hours produced by one
> event. Teams owns people, long-term membership, training records, and cross-event ARRL Form
> 2 and EMA rollups.**

Practically: Events must not create a `volunteers` or `people` table — unregistered people
live inline on its shift rows, and `Contact.user_id` links them if they later register.
Events export hours for one event; Teams sums them across events and produces the form. Any
new noun proposed for either module should be tested against that sentence before it is given
a table.

**Planner extension:** Teams owns long-term readiness and reusable task qualification requirements. Objectives, operational periods, plan revisions, and selected requirements extend the existing `NetTemplate`/`Net` planning context. A candidate search reads authorized team records; accepted assignments are written through the Events post/shift workflow. Do not introduce a second shift table, assignment board, attendance clock, or top-level `Incident` entity in this phase. An incident/drill label groups and describes this workflow; one net can serve as its first operational period. That label is the same optional **incident reference** the roadmap's Incident Operations Log entry defines for traffic, situational-awareness entries, and tag boards — a correlation key records carry, preferring the agency's own incident number, never a container that owns them.

The Events draft currently offers registered schedule staff and known contacts. Before connecting the modules, extend that eligibility interface to accept authorized Teams candidates, including members without callsigns/accounts, while preserving its inline volunteer snapshots. Any later membership reference on a shift must be optional and team-scoped. Update both concept documents when implementing this shared contract; the existing ownership boundary above remains in force.

**Asset extension:** Teams owns the equipment register, kit contents, custody, condition, maintenance history, and equipment reservations. Events/plans reference those records for particular posts and periods. A planned equipment allocation does not check out the asset, and a net closing does not return it. Keep one physical-resource ledger rather than copying equipment into every event.

**Readiness and activation extension:** Teams owns agency agreements, training plans, procedures, consent, and callout records, which may exist before any net opens. Incident personnel accountability extends the existing operational-period/Events workflow, referencing memberships and shifts; it must not create a competing attendance or hours ledger. Training sessions can link to a net/exercise, but an in-person workshop must not require a fictitious radio net. Define these interfaces alongside Events before implementation.

**Presence extension:** the section 5.19 tag board is the one piece of this that Events does not already answer. An event's sign-in and sign-out against a staffed post stays in Events. A tag board covers the case with **no posts and no shifts** — an EOC staffed for an afternoon, a trailer work session, people driving to a shelter — and it is also usable with no net, which is why it cannot be a check-in. It creates no second staffing system: it has no posts, no assignments, and no offers, only "who is here, where, right now". A team that finds itself building a post schedule on a tag board is doing Events, and the answer is to use Events. Tag durations are a third canonical actual-time source that Teams reconciles in M4, never sums.

## 4. Personas and Roles

- Member:
  - view and edit own profile fields allowed by policy
  - request team membership
  - view teams and team data per team visibility rules
- Team Manager/Admin:
  - approve/deny join requests
  - manage team settings and roster
  - add non-user member records and send optional invites
  - access team reporting views
- Platform Admin:
  - global moderation/support access
  - no automatic override of private team internals unless policy allows
- Prospect/interested volunteer:
  - express interest with minimal information and see the next onboarding step
  - participate without a callsign or account through assisted entry
- EC / section coordinator:
  - oversee explicitly assigned organizational units and aggregated readiness
- AEC / delegated coordinator:
  - manage only the units and functions delegated by an EC or team administrator
- Training reviewer / mentor:
  - review qualifications or guide trainees without automatically gaining access to all contact and access records
- Incident/drill planner:
  - define objectives and requirements, review candidates, and prepare a plan within assigned teams/nets
- Equipment custodian / asset manager:
  - maintain assigned assets and kit contents, authorize handoffs, reconcile returns, and record repair/decommissioning
  - access the holder/contact/location details needed to recover equipment without automatically gaining general roster or training administration
- Authorized callout coordinator:
  - issue scoped advisories/requests under the approved procedure, monitor responses, and delegate follow-up
  - record agency activation authority separately from permission to send an SMS or run a net

EC/AEC are organizational appointments; NCS is an operational role. Neither a title nor a volunteer's readiness designation automatically grants application permissions.

### 4.1 User Stories and Acceptance Outcomes

| ID | User story | Acceptance outcome |
|---|---|---|
| TM-01 | As a prospective volunteer, I want a short application so I can get involved before I own equipment or finish training. | Name, a contact method, intended unit, and interests are enough to submit; technical sections can be completed later, and the next step is visible. |
| TM-02 | As a member, I want to update or confirm my information from my phone. | Saved progress survives leaving the page; I can confirm no changes and see which fields need staff review. |
| TM-03 | As an EC, I want to maintain a record for a member who prefers a phone call. | I can add/update a person without email, callsign, or account, record the source of the update, and later link a verified account without losing history. |
| TM-04 | As an EC, I want Joel's four roster categories plus trainee and interested views. | Saved views derive from separate status dimensions, have visible definitions and an as-of date, and expose incomplete classifications. |
| TM-05 | As an AEC, I want to help manage my assigned area. | My access is limited to delegated units/actions; changing an ID or export filter cannot expose another unit's private records. |
| TM-06 | As a home-based volunteer, I want my contribution to count. | I appear in matching home relay, net control, or digital-message tasks even when field deployment is declined. |
| TM-07 | As a training reviewer, I want to distinguish reported training from verified qualifications. | Records retain course/version, completion, evidence, reviewer, and any applicable renewal; members cannot verify their own records. |
| TM-08 | As a manager, I want to find usable operators for a task. | Compound filters match the same station configuration; results explain matches, unknowns, and missing requirements. |
| TM-09 | As the spreadsheet owner, I want to import all three tabs safely. | A preview shows mappings, identity conflicts, unrecognized values, and row totals before committing; a repeat import does not duplicate records. |
| TM-10 | As a coordinator, I want a roster that stays current. | I can find overdue confirmations, request updates, and record assisted responses without treating inactivity as proof of departure. |
| TM-11 | As an EC, I want respectful historical records. | Departure or Silent Key status suppresses outreach and staffing suggestions, preserves authorized reporting history, and does not deactivate unrelated memberships/accounts. |
| TM-12 | As a planner, I want to describe objectives and resource needs. | I can define tasks, bands/modes, locations, time windows, headcounts, and qualifications, then see candidates and unmet needs. |
| TM-13 | As a volunteer or assisting manager, I want to accept or decline a proposed assignment. | A suggestion is not an assignment; acceptance and actual attendance are separate, conflicts are flagged, and the Events workflow owns shifts. |
| TM-14 | As a communications lead, I want reviewable incident forms. | Supported forms share a plan revision and operational period, identify missing inputs, and require explicit review before approval. |
| TM-15 | As a reporting coordinator, I want credible monthly totals. | I can trace totals to recorded participation, distinguish planned/actual time, and see how multi-unit membership and overlaps were handled. |
| TM-16 | As a member, I want to distinguish my home, truck, and deployable equipment. | Multiple setups reference the same physical item where applicable; each has its own usable band/mode/power/accessory requirements and setup time. |
| TM-17 | As a planner, I want to know what moving a home radio takes out of service. | Reserving the FT-991A for deployment conflicts with home configurations that need that same radio; the FT-817ND is an alternative only if its complete setup meets the task. |
| TM-18 | As an asset manager, I want an inventory for both EMA offices, the trailer, and the backpack kit. | Each tracked item has a stable ID, owner, current assignment, condition, and history; kit contents remain individually traceable when removed or replaced. |
| TM-19 | As a coordinator, I want to find a checked-out go-kit. | I can see the confirmed holder, last-known location, handoff time, due/recall conditions, and manifest; transfer and return update custody without losing history. |
| TM-20 | As an asset manager, I want repairs and retirement to affect readiness. | Repair/decommissioned assets remain accounted for but are excluded from usable supply; affected kits/configurations and future reservations are flagged. |
| TM-21 | As a volunteer, I want to use team equipment even when I do not own a suitable radio. | Search can pair my qualifications with an available team setup, identifying pickup, training, power, and transport needs without claiming I own the equipment. |
| TM-22 | As a member during a storm, I want to know where to listen when normal communications fail. | A previously issued PACE/rendezvous card gives channel settings, switching triggers, listening windows, and instructions if no NCS is heard; monitoring alone does not authorize deployment. |
| TM-23 | As a callout coordinator, I want to reach the right volunteers and see who responded. | A preview shows the authorized audience, consent exclusions, message/version/expiry, and cost estimate; delivery, acknowledgment, availability, and assignment acceptance remain distinct. |
| TM-24 | As a member, I want control of SMS contact and privacy. | Joining does not require SMS; opting out suppresses queued sends, personal numbers are not exposed to recipients, and radio/phone-assisted responses remain usable. |
| TM-25 | As an EC or evaluator, I want a training program that demonstrates readiness. | Versioned task requirements, observed sign-offs, mentoring, and dated sessions support progression without treating attendance or a certificate as complete task qualification. |
| TM-26 | As a deploying volunteer, I want clear instructions and a tailored packing list. | My packet includes authorized task, supervisor/site instructions, agreed logistics, personal/equipment checklist, PACE plan, and checkout/return steps; it can be printed before departure. |
| TM-27 | As a coordinator, I want to account for people through their return. | En-route, arrival, duty, relief, release, and return are recorded distinctly, overdue milestones prompt staff follow-up, and closing a net changes none of them automatically. |
| TM-28 | As an incoming EC, I want procedures and ownership to survive a leadership change. | I can locate approved manuals, agency contacts/agreements, training plans, pending actions, and responsible deputies without relying on a predecessor's personal inbox. |
| TM-29 | As a planner, I want evidence that a particular station can complete a communications task. | Results distinguish reported, self-tested, reviewed, failed, and stale evidence for the configuration/path; a Telnet test cannot satisfy an RF or peer-to-peer requirement. |
| TM-30 | As an instructor, I want reusable end-to-end digital-message exercises. | A template specifies prerequisites, stations, transports, message format, delivery criteria, and evaluator; attendance, delivery evidence, and qualification sign-off remain separate. |
| TM-31 | As an EC, I want seasonal and prestorm readiness checks before assigning people. | Staged tasks have owners, deadlines, evidence, and blockers; home and field preparation are distinct, and tentative primary/backup staffing does not authorize deployment. |
| TM-32 | As a qualified relief operator, I want to use a team kit without relying on its usual operator. | I can access its approved, printable configuration-specific guide, reconcile the manifest, connect and test the setup, and report missing or outdated instructions. |
| TM-33 | As a reporting coordinator, I want an NH-style timecard without duplicate entry. | Approved mappings include off-air work, preserve recorded time, apply export-only rounding, and trace totals to canonical activity without double-counting. |
| TM-34 | As an exercise lead, I want station-specific findings to improve the next operation. | Observations link to the affected configuration, kit, site, or procedure; a corrective action has an owner, due date, and retest evidence without automatically certifying an operator. |
| TM-35 | As a team net manager creating or editing a team-linked net, I want the team's PACE frequencies/channels at the top of the frequency options. | The authorized team's approved radio entries appear first, labeled and ordered Primary, Alternate, Contingency, Emergency; remaining permitted choices stay available, and suggestions never silently select or replace a net frequency. |
| TM-36 | As a coordinator onboarding a team with existing records, I want downloadable CSV templates for each supported record type. | I can download a blank template and synthetic example, map existing columns, preview validation and relationships, and import authorized records in dependency order; corrections/re-imports do not duplicate records or silently overwrite data. |
| TM-37 | As an equipment custodian, I want a maintenance schedule and service history for each item. | Multiple item-specific tasks retain procedure, responsible person, recurrence/trigger, due date, results, and evidence; overdue, deferred, failed, and completed work remain distinct, and service completion does not silently change custody or certify readiness. |
| TM-38 | As an antenna-system maintainer, I want to retain and compare SWR sweeps. | Each sweep identifies the antenna/feed-line configuration and measurement conditions, with dated results and attachments; baseline comparisons flag context differences, and failures or material changes prompt review of affected capabilities. |
| TM-39 | As a coordinator during an activation, I want to see who is where without opening a net. | A tag board can be opened, populated, and read with no net, frequency, or NCS in existence; presence never appears as a check-in and produces no ICS-309 entry. |
| TM-40 | As a member arriving at a site, I want to tag in, and to be tagged in by radio when I cannot do it myself. | Self and assisted tagging produce the same record, distinguished by recorder and channel; a person with no account, no callsign, or no license can be tagged in and out. |
| TM-41 | As a coordinator closing out an activation, I want nobody silently dropped. | No tag is ever cleared automatically; an overdue tag prompts follow-up without changing state, and closing a board with people still tagged in requires an explicit acknowledgment that names them. |
| TM-42 | As a reporting coordinator, I want tag time counted once. | Tag time, net check-in duration, and Events shift hours for the same contribution reconcile to one duration with a visible source, never a sum. |
| TM-43 | As a newly appointed EC, I want help standing my team up rather than a blank page. | Setup walks the decisions this module actually defaults, is skippable and resumable at every step, and a team whose EC never opens it still works on safe defaults. |
| TM-44 | As an EC, I want to know what ICS and ARES recommend at the moment I am deciding it. | A hint names its source, edition, and review date, states whether the source requires, recommends, delegates, or merely exemplifies, and never blocks a save, disables a field, or becomes a permission check. |
| TM-45 | As an EC, I want to see and revisit every policy choice my team has made. | One register lists each setting with its current value, its default, who may change it, and the governing section; changing one later is the same action as choosing it during setup, and each decision retains who made it and when. |
| TM-46 | As the lead of a team that is not an ARES group, I want setup that does not assume I am one. | A doctrine profile of agency-directed, SKYWARN, club, or none is a first-class choice that suppresses hints for programs the team has not adopted; declining a specific recommendation is recorded as a decision, not as incomplete setup. |
| TM-47 | As an EMA coordinator, I want our attendance to reach the master spreadsheet without anyone retyping it. | A board exports its own rows in the agency's column mapping, with travel time carried separately from presence time and external attendees included without becoming members; re-exporting is recognizable as a re-run rather than appending duplicates, and a blank pre-populated sheet can still be printed and transcribed by hand when there is no power or network. |
| TM-48 | As a coordinator, I want to open an incident when there is no net, because most of what we are called for does not warrant one. | An incident can be opened, worked, and closed with no net in existence; a tag board, an activity entry, and an observation all attach to it directly. Closing the incident closes no board and no net, and closing either of those closes no incident. |
| TM-49 | As a coordinator in an operation involving another county's team, I want one shared incident without sharing our roster. | Several teams participate in one incident, each seeing its own records by default; cross-team record visibility is a per-team setting that is off until chosen, grants sight of records only, and never confers membership, whereabouts detail, or authority over another team's board. |
| TM-50 | As a coordinator whose team is split between two buildings, I want both sites accounted for as one team. | Several operating sites belong to one team without splitting its roster, membership, or hours; each site is a place on the board and a station identity for logging, and the relay between two of our own sites is recorded as our traffic rather than as two teams exchanging it. |
| TM-51 | As an EC, I want to build the incident's communications plan from the one we already maintain, not from a blank form at 0300. | A team master channel and PACE record set exists between incidents; an incident ICS-205 is instantiated from it as a snapshot and then edited for that incident, so later edits to the master never alter an issued plan. A team-drafted plan renders visibly as a draft until an approver is recorded, an agency-issued plan can be recorded as authoritative instead, and the PACE card, ICS-205, and ICS-205A all render from the one channel record set rather than three stores. |

## 5. Functional Requirements

### 5.1 Navigation and Team Discovery

- Add Teams menu entry between Schedule and Stats.
- Team list defaults:
  - teams the user belongs to first
  - then other discoverable teams
- Sorting options:
  - alphabetical
  - manager
  - size
  - region
- Private teams:
  - hidden from non-members in browse results by default; metadata-only discovery is an explicit team setting if supported

#### Team home page

Each team has a home page with two views (Brad, 2026-12-08). It follows the schedule home page (`/scheduler/{id}`) that already exists: one address a team can link from its own site.

- **Public view**, only when the team chooses to be discoverable: name, description, region, the programs it follows, its public schedules and nets, and how to apply. Never the roster, locations, equipment or anything in the members' view.
- **Members' view**: the team summary from Brad's roster list (name, description, number of members, hours this month and this year, derived as [TEAM-ROSTER-DATA-POINTS.md](TEAM-ROSTER-DATA-POINTS.md) section 4 describes), upcoming nets and training, and a **Needs attention** panel.

**Needs attention** lists what is due or wrong, soonest first, each linking to where it is fixed. Each person sees only what they may act on or are responsible for:

| Item | Shown to |
|---|---|
| Equipment checks, antenna sweeps and maintenance due soon or overdue (section 5.13 maintenance plans) | The item's custodian and equipment staff. Personal equipment only to its owner. |
| Equipment out of service, out for repair, missing, or overdue for return | Equipment staff; the holder for items they hold. Personal equipment only to its owner, except its effect on anything they offered or a planner reserved. |
| Applications waiting for a decision | Staff who approve applications |
| Training records and certificates waiting to be verified | Training reviewers |
| Profiles not confirmed within the team's review period | Roster staff; each member sees their own |
| Procedures, agreements and MOUs due for review | Their owners (section 5.18) |
| Sites with no coverage test within the team's retest period | Staff who plan coverage tests |

"Due soon" is a team setting in the policy register (section 5.20), with a default of 30 days. Overdue never disappears from the panel until the work is done or deferred with a reason (section 5.13). The panel is read from the same records as the maintenance queue and the reminders, never a second list, so clearing an item in one place clears it everywhere. A member with nothing to do sees nothing, not an empty table.

### 5.2 Membership and Access Control

- Users can request to join discoverable teams.
- Team manager receives notification and can approve/deny.
- Approval to the general team roster does not certify formal ARES eligibility, agency credentials, or incident access; apply the program-specific checks in section 5.16.
- Candidate/pending state visible in team staff workflow.
- Non-members cannot view restricted team internals.
- Membership applications are separate from the approved member roster. Saving a draft or expressing interest grants no teammate-directory access.
- A team contains named organizational units, initially supporting section → district/county → local group. Names and optional levels are configurable; an ARRL section is not assumed to be the same as a county or an ICS section. EMA-directed teams can omit ARES-specific levels and titles.
- A membership can have one primary unit and additional unit assignments, with effective dates. Count a person once in team-wide headcounts even if they serve several units.
- Delegation names both the unit scope and allowed actions (roster, approvals, training review, planning, export). Access to descendants is explicit; belonging to a parent unit is not a blanket authorization rule.
- Separate independent teams remain separate privacy boundaries. A person may join several; a hierarchy does not silently enroll them in other teams or expose their other memberships.

### 5.3 Identity Linking and Invitations

- Team manager can create non-user member records.
- Optional invite flow for non-user records.
- Give each membership a stable internal ID; callsigns, names, and email addresses are mutable attributes, not primary identity keys.
- Callsign/email matches suggest candidates only. Claiming a private record requires verified account ownership and an invitation bound to that record, or manager-reviewed confirmation. Never expose a private roster because somebody typed a matching callsign.
- Handle shared email addresses, GMRS/family calls, former/reassigned callsigns, changed names, and conflicting existing links. Ambiguity goes to a review queue; an unresolved record remains usable by its authorized manager.
- Invitations expire, are single-use, and can be revoked. The verified claim preserves membership, training, provenance, and participation history.
- A manager edit changes team-held contact information; it must not change an account's login email or global identity. Sharing profile updates with another team is an explicit member action.
- Reuse known `Contact.user_id` links as evidence where applicable, but do not reuse the current contact auto-match rule as authorization for private membership data.

### 5.4 Net Integration

- Net Schedule supports assigning a default team.
- Nets created from a schedule inherit that team association by default.
- Net Edit supports overriding or clearing inherited team association when needed.
- Net Setup and Edit Net support assigning a net to a team.
- Net participation contributes to team-level summaries.
- Member participation time and check-in counts are aggregated automatically to the associated team.
- Users in multiple teams map net activity according to net-team assignment.
- Require authority over both the net/schedule and the destination team to create or change the association; an association grants no additional net or traffic permissions.
- Keep membership effective dates and the report's attribution rule. Backdated/imported participation requires review rather than assigning every historical check-in to today's roster.
- Do not treat a check-in count, website login, or NCS appointment as proof of current training, willingness to deploy, or equipment readiness.

#### Boundary Against Schedule Staff and the NCS Rotation

A schedule already has its own people: `TemplateStaff` (including co-managers) and `NCSRotationMember`, with a computed rotation and pre-assignment of the scheduled pick roughly 24 hours ahead. Associating that schedule with a team creates two overlapping lists of people, and the obvious user expectation — "our team roster should populate our net's rotation" — is exactly the kind of convenience that quietly becomes an authorization bug.

The boundary, stated once so it is not relitigated per phase:

> **The rotation stays the schedule's own list. A team association supplies candidates for it, never members of it.**

Practically: an authorized manager may be offered team members when *adding* someone to `TemplateStaff` or the rotation, as a picker convenience in the same spirit as PACE-first frequency ordering. Team membership by itself never adds, reorders, or removes a rotation entry, and never grants NCS. Removing someone from the team does not silently remove them from a rotation they are scheduled to serve in — that would change who runs next week's net as a side effect of a roster edit. Conversely, rotation membership is not evidence of team membership and must not be imported as such. The existing NCS eligibility rules in `permissions.py` are unchanged by any of this; a team is not a new grantable pool.

This is deliberately the narrow choice. Whether a team should be able to *drive* a rotation is a discovery question (section 11), not an assumption to build on.

#### PACE-Aware Frequency Selection

When an authorized net manager creates or edits a net connected to a team, automatically present that team's approved PACE radio frequencies/channels at the top of the frequency selection list. This applies whether the team association is selected directly or inherited from a schedule/template. Reuse the section 5.14 PACE entries and existing `Frequency` choices rather than maintaining a separate favorites list.

- Show a labeled team PACE group before the remaining permitted frequency options, ordered Primary, Alternate, Contingency, Emergency. Include channel name, frequency, mode, relevant channel settings, and PACE role so similarly named or numerically identical channels can be distinguished.
- If the team has multiple approved mission/path plans, identify the plan/path on each entry; where a plan is explicitly selected for the net, prioritize that plan within the PACE group. Preserve configured order within a role. Non-radio methods such as telephone/SMS do not become frequency options.
- Resolve approved PACE radio entries to selectable channel records without duplicating them in the remaining list. Deduplicate by channel identity/settings, not frequency number alone; retain all applicable plan/role labels. Unresolved or incomplete entries are visibly flagged for authorized review, not silently fabricated into usable channels.
- Keep normal search/filter behavior, showing matching PACE entries first and other matching choices afterward. Prioritization is a convenience, not a restriction, automatic selection, or authorization to transmit.
- Recompute suggestions when the team association changes or is cleared. Preserve already selected net frequencies; flag any access/validity problem for explicit resolution rather than silently replacing or deleting a selection. Later PACE revisions do not rewrite saved net settings.
- Enforce team/plan visibility for suggestions, labels, and channel details. Draft, superseded, or unauthorized plans must not be exposed as current recommendations. A team with no approved radio entries, or a net without a team, retains the ordinary frequency list. Selecting a restricted entry does not authorize publishing its private details in public net outputs; apply the document/channel disclosure rules before saving or exporting.

### 5.5 Reporting

- Provide team-level summaries to reduce manual reporting burden.
- Support export formats needed for local coordinator workflows and ARES Form 2 preparation.
- Offer monthly, quarterly, yearly, and custom periods in a configured reporting timezone, with explicit start/end boundaries and an as-of timestamp.
- Reports include membership categories/unit counts, applications awaiting review, stale records, training gaps, usable capabilities, and participation. Permission-filter exports using the same scope as the on-screen view.
- Count unique people at the team level, including manager-maintained records, with unresolved identity links visibly separated. Do not add subgroup totals to produce a team headcount.
- Keep planned shift hours, net participation time, actual Events hours, tag board presence time, and approved manual activity distinct. Document which sources each report includes; linked check-in and shift time for the same work must not be counted twice.
- **There are three canonical sources of actual time, not two:** net check-in duration, Events shift hours, and section 5.19 tag board time. One person at the EOC, checked into the net, working an Events shift produces three overlapping durations for one contribution. The adapter reconciles them to a single duration with a visible source; it never sums them. The tag board is the newest and least obvious of the three, and it ships in M1A, well before the M4 adapter that has to account for it.
- **Travel time is a different quantity, not a fourth source.** The three above are competing measurements of one contribution, and the adapter picks one. Round-trip travel time, which a served agency's sign-in sheet may collect because a grant match counts it (see section 5.19), measures time spent *not* at the place. It is carried alongside a duration and never folded into it, never reconciled against it, and never inferred from a home address or a named location — it is self-reported by the person who travelled.
- ARES/EMA adapters need coordinator-approved field mappings, units, and sample expected totals. Export preparation data first; do not claim that every activity maps automatically to a current official reporting category.

#### ARRL Form 2, the monthly EC report

Brad supplied the form as ARRL's ARES Field Reports site shows it (2026-12-08); the field definitions come from ARRL's [instructions for the automated Form 2](https://ares.arrl.org/aresform2instructions.pdf) (update of 11-13-2024, read 2026-12-08). The form goes to the SEC, who rolls it into the section's Form 4 for ARRL headquarters. ARRL's site has no way for another program to fill it in, so ECTLogger produces the numbers and the EC types them in, with each value showing the records behind it, then marks the month submitted (section 5.22 shares that mark with the section).

| Form 2 item | What ARRL's instructions say | Filled from |
|---|---|---|
| 1-3. Section, month and year, jurisdiction | The jurisdiction is the county, city or district reported on | Team settings and the chosen month |
| 4. Total ARES members | Registered members as of the end of the month | Roster count at month end, of the membership stages the team counts (default active and reserve) |
| 5. ARES net sessions held | Voice and digital nets; SET and other special training nets go under item 9 | The team's nets in ECTLogger that month, excluding nets marked as training |
| 6. Sessions with an NTS liaison | Sessions that report an NTS liaison attending | Nets with a station logged as NTS liaison. **Gap:** ECTLogger has no liaison role on a check-in yet. |
| 7. Participants in nets | Total check-ins across all sessions, "only if data is available" | One per station per net (the station rows), so a recheck is not counted twice |
| Activity details | Notable activity for the SEC: activations, training, community events | Names and purposes of the month's activities, editable |
| 8-15. Number and person-hours, by category | Exercises; training (including served-agency training ARES took part in); public service (non-emergency support of a local agency, such as a clean-up day for the county communications van); community service (parades, bike rides); emergency (real activations); SKYWARN (weather events where a net reported to the NWS); meetings (in person or video); unclassified | Each logged activity counts once, in the row its purpose maps to; person-hours are the attendees' time, without travel |
| Administrative comments | Names of the month's events | Activity names, editable |

**Purposes map to rows, and the EC has the last word.** An activity can have several purposes (training and equipment maintenance at one session), but Form 2 counts each event in one row. The default mapping, in the order that wins when several purposes are checked: emergency to 12, exercise to 8, training to 9, SKYWARN to 13, public service to 10, community service to 11, business meeting to 14, equipment maintenance to 10, anything else to 15. Equipment maintenance goes to 10 following ARRL's own example of a clean-up day for the county van; the team can change that, for example when the equipment is its own rather than an agency's. The EC can pick a different row for any activity. This mapping is the first section 5.5 adapter, so it is versioned like the others, and changing it never recounts a month already submitted.

The [NH ARES timecard v1-6 hosted by GMARES](https://gmares.org/wp-content/uploads/2025/12/NH-ARES-Timecard-v1-6.xlsx) is a concrete adapter example: nets, exercises, training, public service, community service, SKYWARN, meetings, emergencies, and unclassified activity. Support reviewed off-air activity such as mentoring and station maintenance without inventing a net. Retain source activity IDs, dates, actual durations, and the approved report mapping/version. Apply destination-specific rounding (the example workbook requests half-hour increments) only at export, preserving original time; confirm rounding granularity and category definitions with the receiving coordinator. Linked net, session, tag, and Events records represent one contribution, not additive hours. An NH mapping must not silently become the default for Maine or other programs.

### 5.6 Team Locations and Coverage Assessment

**Partly built ahead of Teams (2026-10-21):** net-scoped sites, the per-row site on a check-in, the site-to-site rollup, repeater and node access, and contacts outside the net. See "Built Ahead of Teams" near the top of this document before designing anything below; the named-locations work here migrates those rows rather than starting over.

This is the Teams-dependent half of the "can hear" inter-station propagation feature. The per-net capture side of that feature (station-to-station coverage logging: the reporting dialog, the Coverage panel, and the map overlay) shipped 2026-08-02 and did not wait on Teams — see `docs/CHANGELOG.md` for the release entry. Its settled data model (the `can_hear_reports` table, the `operating_position` classifier on check-ins, the `team_location_id` upgrade path below) lives in `backend/app/models.py` and `backend/app/routers/can_hear.py` now that it has shipped; it's no longer a separate roadmap entry. This section covers only what genuinely requires a team to exist.

Context: teams support fixed locations (shelters, EOCs, hospitals, cooling centers, staging areas). A team manager needs to know, for each supported location, which other locations and which stations that location can reliably communicate with — and where the gaps are. This is the deliverable of a Coverage Assessment exercise, a common ARES/emcomm SET drill type, and today it is produced by hand from paper notes.

#### Named locations

What to record about a shelter or POD (power, the best place for a radio, coverage tests derived from nets) is researched in [TEAM-ROSTER-DATA-POINTS.md](TEAM-ROSTER-DATA-POINTS.md) section 5.

- New `TeamLocation` entity: a place a team supports, owned by one team.
- Fields: name, type (shelter/EOC/hospital/staging/other), address or coordinates, optional grid square, notes, active flag.
- Coordinates reuse the existing location parsing already used by the check-in map (GPS, Maidenhead, UTM, MGRS, or geocoded address), so a location renders on a map with no new parsing work.
- Address and access details are high-sensitivity data — see section 8 for classification and controls.

#### Link from per-net reports

- The shipped feature stores a station's operating position on its check-in as a nullable free-text classifier (Home / Field Deployed / typed value).
- Teams adds a nullable `team_location_id` foreign key on the check-in alongside it, plus a `fixed_location` classifier value. This is additive: no existing row is rewritten and no migration breaks.
- Once available, the reporting dialog's operating-position dropdown is seeded with the team's named locations in addition to Home and Field Deployed.
- A manager can backfill: map recurring free-text positions ("Windham EOC") onto the matching `TeamLocation` record. Backfill is manager-reviewed, never automatic string matching.

#### Location-to-location coverage

- `TeamLocationCoverage` is a **read-time rollup**, not a maintained table. This follows the data-model decision the shipped feature already made and that `CanHearReport` embodies: the per-net report is the single source of truth, edges are directional one-row-per-observation with no header table, and a save reconciles that net's edges rather than accumulating a separate ledger. A maintained coverage table would be a second place for the same fact to live, and the two would disagree the first time a check-in was corrected. It answers: for a pair of locations, has any station operating from location A confirmed hearing a station operating from location B, on which frequency, how recently, and across how many nets.
- Present confirmed two-way paths distinctly from one-way ones. Direction is never inferred — a one-way path is an operationally meaningful finding, not missing data.
- Frequency scoping carries through: a repeater path and a simplex path between the same two locations are separate findings, and the simplex one is usually the one that matters for a drill.
- Reconsider precompute only if a team-year coverage query becomes slow. Caching a rollup later does not change the source of truth.

#### Manager-facing outputs

- Per-location view: a map and list of the locations and stations that location can communicate with, with recency and confirmation count.
- Team coverage map: all of the team's locations plus confirmed paths between them, filterable by frequency and date range.
- Gap analysis: which supported locations have no confirmed path to the team's primary location, and which have only a one-way path.
- Relay planning: which member stations sit on a confirmed path between two locations that have none directly, i.e. who can relay for whom.
- Placement planning: where an additional station would close the most gaps.
- Coverage Assessment export suitable for handing to an EC or attaching to a SET report, following the export conventions in section 5.5.

#### Cross-team and mutual aid

- Deliberately out of scope for the first Teams release. Sharing coverage data between teams raises the same consent and data-sovereignty questions as cross-instance federation (a stated non-goal in section 2), and should not be designed until single-team coverage has been used in a real drill.

#### Note on personal coverage maps

A user's own "stations I can hear from home" map is **not** part of this section — it's the Profile → Coverage tab, and it already shipped alongside the rest of the per-net capture on 2026-08-02, needing only per-net reports and the home classifier. Teams does not gate it and must not duplicate it.

### 5.7 Onboarding, Self-Service, and Assisted Maintenance

- Provide a mobile-friendly, team-branded entry page explaining who the group serves, how volunteers can help, and what happens after submission. Private teams use an invitation entry point.
- **The applicant decides how much to share** (Brad, 2026-12-08). Beyond the short minimum below, every section is optional and can be left for later or skipped for good. "Prefer not to say" is an answer of its own, stored apart from "not answered yet", so a reminder never nags someone who already declined. The application shows what the team will see and why it asks, and the lead approves the application, not each field.
- Start with name, preferred contact method, intended unit/location, interests, and acknowledgment of the team's data-use notice. Do not require a callsign, full address, training certificate, or complete station inventory to express interest.
- Use short sections: About You; Contact & Preferences; Participation; Training; Stations & Equipment. Show progress, save drafts, and allow "not sure" answers. Core status/mode values use labeled selections, following the existing UI guidance.
- Account holders use ECTLogger authentication. A manager can enter the same information from a phone call or paper application without creating an account for the person. An unauthenticated interest submission, if offered, is an intake record with abuse controls and no roster access.
- Members directly maintain contact preferences, interests, willingness, availability, and self-reported capabilities. Approvals, verified qualifications, appointments, and access authorizations remain delegated staff actions. Show changes awaiting review alongside the last approved value where relevant.
- After review, show the applicant a named next step: coordinator contact, orientation, mentor, training, or an introductory net. Capture optional mentoring needs and non-radio interests such as logging, technical support, and recruitment.
- Keep onboarding configuration modest: required/optional sections and a few typed local fields. A general-purpose form builder is not necessary for the first release.

**This section is the volunteer's onboarding, not the EC's.** Standing up the team itself — the policy register, the doctrine profile, appointments, and the ICS/ARES hints attached to those choices — is section 5.20. The two are deliberately separate: this one is filled in by many people over years and optimized for a phone, while that one is done once by one person and optimized for decisions they may not know are theirs to make.

### 5.8 Membership, Readiness, and Staff Designations

Do not overload a single `status` field. The user-facing roster can show several understandable badges derived from these independent facts:

| Dimension | Proposed values / meaning | Maintained by |
|---|---|---|
| Application decision | Draft, pending, approved, declined, withdrawn | Applicant submits/withdraws; authorized staff decides |
| Membership stage | Interested, trainee, active, reserve, historical, **and a value meaning attended once as an external participant** | Authorized roster staff, with dated changes |
| Historical disposition | Left, transferred, Silent Key, other; effective date and optional restricted note | Authorized roster staff |
| Field deployment willingness/ability | Willing and able, unable, not willing, conditional, unknown | Member or assisting manager; separate staff eligibility review |
| Participation setting | Home/fixed, mobile, portable/field, remote support; multiple selections allowed | Member or assisting manager |
| Qualification / appointment | Task-specific trainee or qualified; EC, AEC, NCS-qualified, mentor, etc. | Delegated reviewer/appointing staff |
| Current availability | Available, unavailable, conditional, unknown for a stated date/time window | Member or assisting manager |
| Application permissions | Member, scoped roster manager, training reviewer, planner, team administrator | Authorized team administrator |

The external-participant stage exists because a served agency's sign-in roster (section 5.19) records everyone in the room, and a county EMA meeting contains fire chiefs, public works staff, Red Cross, and agency meteorologists who are not team members and must not become roster entries as the price of being counted present. It is not a prospect: it must be excluded from outreach, staffing search, readiness counts, and the team headcount by default, and repeated attendance is a prompt to invite someone, never an automatic promotion.

"Standalone home-based volunteer" is a visible participation designation: home/fixed support, optionally with no field deployment. It can coexist with active or reserve membership and does not require a subordinate field assignment. A member can also be active overall while training for a particular task. `User.is_active`, a live check-in status, and schedule `TemplateStaff` are not membership-stage fields.

Provide these saved views out of the box, with filter definitions visible:

| Joel's category | Definition |
|---|---|
| Active and willing to deploy | Active stage + willing and able for field deployment; show qualification gaps separately. This is a candidate pool, not a certified deployable headcount. |
| Active, but unable to deploy | Active stage + unable to deploy; show home/remote participation and a separate adjacent view for those who choose not to deploy. |
| Reserve | Reserve stage, with escalation conditions and contact/availability preferences; do not mix into routine active staffing searches by default. |
| Historical | Historical stage, grouped by left/transferred/Silent Key/other, excluded from normal outreach and assignment searches. |

Also supply Interested, Trainees, Home-Based Support, and Needs Classification views. Conditional or unknown deployment answers must remain visible rather than being silently counted as deployable or non-deployable. Overlapping badges/views are not additive totals.

Readiness is derived for a specific task from stage, qualifications, usable equipment, participation setting, and dated availability. A team can define local qualification rules and trainee supervision requirements. Store willingness without demanding medical details or a reason for inability to deploy. Members can immediately mark themselves unavailable; resolving a staff review must never delay that change taking effect.

Historical transitions retain authorized activity history and suppress pending team reminders/invites/offers. They do not rewrite closed net logs, deactivate the global account, or change another team's record. Restoration is reviewed and audited; it does not resurrect old offers or assume old qualifications remain current.

### 5.9 Training and Station Capabilities

**Training records** distinguish not reported, interested/planned, in progress, self-reported complete, verified, and expired/superseded where applicable. Each record carries course/qualification name and version, provider, completion date, optional evidence/reference, review status/reviewer/date, and an expiry or review date only where the credential or team policy calls for one. Do not invent a universal expiration for FEMA courses. Imported "Yes" means reported completion with unknown date/evidence until reviewed.

Task qualification is separate from course attendance: NCS training, observed competence, and authorization to run a particular net are distinct. A trainee may qualify for a supervised assignment while remaining ineligible for an unsupervised one. Training evidence uploads, when introduced, need private storage, authorized downloads, size/type limits, and a deletion policy.

#### Training credit from a meeting or net

Brad, 2026-12-08: apply training credit to everyone at a meeting at once, so a session on JS8Call, Winlink or NTS traffic handling gives each attendee a "last trained" date.

- **Topics as well as courses.** Besides formal courses (IS-100, the ARRL emcomm courses), a team keeps its own training topics: JS8Call, Winlink, NTS traffic handling, net control, a kit's setup. A topic may carry a refresher period if the team wants one (none by default); a member past it shows in the Needs attention panel (section 5.1) for training staff and for the member.
- **One action from the meeting.** On a logged meeting with the training purpose (section 5.19, "Logging a meeting or work session"), the EC picks one or more topics and **Give training credit**. Every attendee is ticked; untick anyone who should not get it, such as someone who left early. Each attendee gets a training record for each topic: the date, the meeting it came from, the trainer, and that person's time at the meeting.
- **The trainer gets credit for teaching it.** When a team member ran the session, they are recorded as the trainer, not as an attendee. Presenting a training session is a required task at the ARES Task Book's Advanced level (Task Book v3.0), so this is a credit of its own.
- **Training run by someone else.** The trainer is optional. For a session another organization put on (the county EMA, the NWS office's SKYWARN class, a neighboring team), record the trainer as **external**: a name, an organization, or both, as typed text, the same way a board records an outside authority (section 5.19). An external trainer never becomes a roster entry and gets no teaching credit here. The meeting can also name the organization that hosted it. This still counts on Form 2: ARRL's item 9 includes "events held by a served agency that ARES participated in" (section 5.5).
- **"Last trained" is read from the records,** never typed: the newest training record for that topic. Older ones stay as the member's history.
- **Who verified it.** Credit given by staff from attendance they recorded counts as verified attendance. Credit for a member who added themselves to the meeting waits until the EC confirms their attendance.
- **Corrections follow the meeting.** Removing someone from a meeting's attendees asks whether to remove the training credit it gave them; the credit never stays behind silently.
- **A net can do the same.** A training net logged in ECTLogger (an NTS traffic practice net, a Winlink check-in net) can give credit to the stations that checked in, by the same action.
- **Training is not qualification.** Attending a Winlink session updates the Winlink training date. It does not mark the member Winlink-capable or qualified; those stay separate records (above, and section 5.16).

**Capabilities are combinations, not unrelated checkboxes.** A capability entry describes a usable setup:

- Station/configuration: home/fixed, mobile, or portable; named location if relevant, and optional equipment identifier for a shared resource.
- Radio service: amateur, GMRS, FRS, CB, marine, or locally defined service.
- Band/channel range and mode: distinct bands, voice modes, digital modes/protocols, and any compatibility/version constraints.
- Function: voice net control, relay, message origination/delivery, Winlink client, Winlink RMS gateway, packet/BBS, APRS, or another task.
- Supporting equipment/software, antenna polarization where relevant, emergency power, and optional tested runtime under stated conditions.
- Access to equipment (owned, shared, borrowed, team-provided), setup needs, operator proficiency, operational/test status, and confirmation date.

A Winlink service claim does not specify its RF transport; ask for the usable band and transport combination. PACTOR 2 and 3 may differ for matching. Keep legacy labels such as Winmor as imported descriptions pending review rather than silently converting them. Separate software/hardware names (PiGate), services (Winlink), modes, and bands so a search can ask the right question.

Do not infer a mobile capability from a home setup, HF digital ability from unrelated HF voice and VHF packet checkboxes, or every HF band from "80–10m." Broad spreadsheet entries stay broad/unverified until expanded by the member. A capable receiver or owned radio is not automatically a qualified transmitting resource; specific channel use still requires appropriate authorization and coordinator review.

#### Personal Equipment and Operating Configurations

Separate **the physical item**, **a usable configuration of items**, and **where/when that configuration can operate**. A member may report simple capabilities first and add equipment detail progressively; item-level identity is required when that equipment is shared between configurations or reserved for a plan.

| Operating context | What it describes | Deployment details |
|---|---|---|
| Home / fixed | Equipment normally installed at the member's home or another fixed station | Whether individual items can be removed, owner willingness, disconnect/reinstall time, and the home capabilities lost while those items are away |
| Mobile / vehicle-installed | Equipment installed and usable in a named vehicle, such as "Brad's truck" | Vehicle availability, installed antennas/power, and supported modes/bands in that installation; driving/parked limitations can be recorded |
| Deployable / portable | Equipment that can be transported and assembled at another site, including a ready-packed kit or equipment borrowed from the home station | Packed versus needs disassembly, required accessories/power/transport, setup time, and availability window |

Deployability is an attribute of an item/setup, not proof that it is already packed or that its owner is available. A portable kit carried in a truck is not automatically a vehicle-installed station. Deployable equipment may be offered with its owner as operator or loaned for another qualified operator; record those permissions separately.

Each physical item has a stable ID, owner, category, make/model/description, optional serial/asset tag, current placement/custody, service condition, and confirmation date. Personal serial numbers are optional and private. Store multiple configurations with references to their required radio(s), computer/interface/software, antennas/feed lines, mast, batteries/power supplies, and other dependencies. Requirements may identify acceptable alternatives; a verified substitution is not an extra copy of the original resource.

Per configuration, record usable service/band/mode combinations, digital transport/function, transmit power or QRP designation, antenna coverage/polarization, power source/runtime, and tested status. A PC interface alone does not establish that every digital mode works; the computer, interface, software, and operator proficiency must support the selected task. A manufacturer's broad "all-band/all-mode" label or imported description remains a reported summary until actual supported combinations are confirmed. No equipment specification lookup or automatic model-based certification is required for the initial feature.

**Brad's example, expressed as records rather than duplicate radios:**

| Item/setup supplied by Brad | Proposed representation | Planning consequence |
|---|---|---|
| FT-991A connected to a home computer, removable for deployment | One personal radio referenced by a home configuration and a deployable configuration; document whether the same computer travels or another is required | Deploying the radio makes configurations depending on it unavailable at home for removal, travel, operation, and reinstall time. Other independent home equipment can still be considered. |
| FT-817ND, described as QRP/all-band/all-mode with a PC interface | A second physical radio with its own configuration, reported QRP constraint, interface, power, and antenna requirements | Can be proposed independently of the FT-991A, but cannot silently satisfy a task requiring a higher transmit-power threshold. Shared computer/antenna dependencies may still conflict. |
| Truck VHF/UHF FM and DMR equipment | Vehicle-installed configuration with the actual radio item(s), confirmed band/mode combinations, antenna, and vehicle power | Supplies vehicle-based capability only where that installation supports the task; it does not establish truck HF capability. |
| Deployable HF antennas and mast | Separate personal items usable as dependencies of compatible portable setups | The same mast, antenna, or feed line cannot be promised to two simultaneous sites; transport and assembly requirements are visible. |

Use member profile sections labeled Home, Vehicles, and Deployable Equipment, with a shared Equipment list behind them. Let a member choose "also usable for deployment" and select existing equipment when defining a portable setup. Show which items must be disconnected, what must be packed, missing dependencies, and affected home capabilities. Personal equipment remains member-owned when offered to a team; a checkout or reservation never changes ownership.

#### Demonstrated Station Readiness

Inspired by [GMARES Winlink training](https://gmares.org/winlink-training-resources/), distinguish internet/Telnet, RF-to-gateway, and direct station-to-station paths. Record usable service, band, transport/mode, function, and dependencies, including remote endpoint compatibility, gateway or internet reliance. A Telnet success is not evidence of RF readiness; RF gateway use is not proof that direct peer-to-peer operation works.

Keep dated test records linked to the operator, configuration revision/required items, task, and path. Capture test time, source net/exercise if any, endpoint, power/antenna setup, relevant software/configuration versions, expected outcome, observed result, and reviewer/evidence where applicable. Distinguish member-reported capability, self-tested success, reviewed demonstration, failed/partial test, and not tested; derive stale/retest-needed indicators from local review policy and material configuration changes. Preserve older successes alongside newer failures rather than showing only the last successful date. Do not invent a universal test expiry or claim a tested path guarantees future propagation or endpoint availability.

Digital evidence may include successful origination, receipt, relay, readable form delivery, or printing as required by the task. Link existing traffic/log records where available; avoid duplicating message bodies or storing sensitive real incident content for training proof. An observed receive-only or one-way result cannot establish two-way delivery. A station test is distinct from an evaluator's operator qualification sign-off and from the existing `CanHearReport` RF observation.

Search can require a particular tested path, power condition, evidence review state, and recency. Explain missing tests, failed dependencies, and changes needing retest. Moving Brad's FT-991A to another antenna/computer/power setup does not automatically transfer the home configuration's demonstrated readiness to the deployed setup.

### 5.10 Roster Search and Task Matching

The roster has a search box, labeled filters, selectable columns, saved views, and a detail drawer/page. Group results by organizational unit when useful. Filters include stage, deployment choice, participation setting, task, training/review status, affiliation, town/county, radio service, band, mode, power, current availability, and confirmation age. Local administrative fields are available only to authorized staff.

- Make AND/OR choices explicit: "all required capabilities" versus "any of these alternatives." A requirement for portable 2m FM must match a portable 2m FM setup on the same record.
- Allow multiple requirements for one person, but evaluate concurrency and shared equipment: owning one radio does not imply two simultaneous channels. A staffing headcount cannot count that person twice during overlapping shifts.
- Show candidates with reasons: matches requirements, potentially suitable but needs confirmation, or missing a stated requirement. Unknown, stale, unverified, unavailable, and explicitly incapable are distinct conditions.
- Hard requirements (for example a required verified qualification) cannot be satisfied by an unknown field. Desirable capabilities help order results without hiding missing required capabilities.
- Default to approved, non-historical memberships in the permitted scope. Reserve and trainee candidates are explicit additions; trainee suggestions include supervision needs.
- A team-only query must not expose another team's availability, qualifications, or conflicts. Cross-team conflict checks require a later explicit sharing policy; label the current conflict check's scope.
- Saved searches are live views with an as-of timestamp, not frozen rosters. Exports capture filters and date, respect disclosure choices, and identify fields omitted for the recipient.
- Offer "member with own equipment" and "qualified member using team equipment" matches. Results name the usable configuration, needed items, owner permission, equipment condition, and pickup/setup requirements. Owning equipment is not a prerequisite to being a useful operator.
- Check equipment availability across every configuration/kit referencing the same items, including setup/travel/return time. Show conflicts involving radios, computers, antennas, masts, vehicles, and batteries. Do not assume separate band capabilities can operate concurrently unless the setup supports it.

Required acceptance scenarios:

1. Find active, field-willing members in a selected county with verified team-required training and portable 2m FM on battery power. Home-only 2m FM does not match.
2. Find home-based operators able to relay messages on a specified HF band and digital transport using backup power. A volunteer unable to deploy remains eligible.
3. Find reserve packet/Winlink operators who may assist during a stated escalation window; missing availability returns "confirm availability," not "available."
4. Find NCS trainees and available qualified mentors for a drill, showing both the supervision requirement and each person's usable station setup.
5. Find confirmed 60m SSB capability without treating the spreadsheet's "80–10m (ex. 60/30)" as evidence. Show historical records only in the explicit historical search.

Equipment acceptance scenarios (after the applicable asset/reservation phases):

6. Propose Brad's FT-991A for a field assignment and show which home tasks lose that radio during the same window. Consider the FT-817ND only after checking QRP/power, computer, antenna, and operator requirements.
7. Find a qualified operator with no personal portable setup and pair them with the backpack go-kit. A kit checked out to somebody else requires an agreed handoff; an overdue return is not proof that it is available.
8. Remove a required battery or radio from a kit for repair. Searches flag only the affected capabilities as unavailable/degraded and identify the missing dependency; unaffected functions or an approved compatible replacement can still be evaluated.

Demonstrated-readiness scenarios:

9. Request battery-powered RF peer-to-peer message delivery. Exclude a configuration demonstrated only through Telnet or an RF gateway from confirmed matches; show it as needing the requested test where otherwise suitable.
10. Record a failed test after an earlier success, then replace the interface or antenna. Keep the evidence history, surface the unresolved failure/configuration change, and require the applicable retest before presenting the setup as currently demonstrated.

### 5.11 Data Freshness, Import, and Local Administration

**Freshness:** distinguish last edited, last member/assisted confirmation, and last staff verification. Confirming a phone number does not refresh equipment or training evidence. Offer configurable section-level review intervals (a proposed pilot default is six months for contact/capability confirmation), a one-click "still correct" action, and a manager queue for overdue or undeliverable requests. Reminders respect contact preferences and historical status, avoid duplicate sends, and support recorded phone/paper follow-up. Never mark a person inactive solely because they did not log in or answer email.

**Spreadsheet transition:** accept CSV exports of Contact, Training, and Capabilities tabs with a guided mapping/preview, alongside the reusable record-type templates below. Native workbook import can follow if the pilot needs it; templates must not require a particular spreadsheet application.

1. Select the team/unit and map source columns, including repeated headings and composite band fields, to the dictionary in section 6.2. Preview how Y/N, blank, F/M/P, and compound cells will be interpreted.
2. Match tabs using manager-confirmed stable identifiers where possible. Use callsign/email/name only to suggest matches; duplicate names, shared calls, and conflicting fields need review. Do not assume that matching row numbers across tabs identifies the same person.
3. Show field-by-field conflicts with existing records and source provenance. Blank cells mean unknown, not false, and must not erase existing values by default. Preserve unknown labels and raw source values in a restricted review record.
4. Commit only accepted mappings/rows, retaining an import batch, row outcomes, and reconciliation totals. Importing data neither invites people nor grants membership access nor verifies qualifications automatically.
5. Re-import with a batch/source key and explicit update policy so the same data does not duplicate members or training. Permit reversal of untouched imported changes; later edits require conflict-aware review rather than blind rollback.
6. Export a reviewed roster and compare it with the spreadsheet before cutover. Retain the original securely for the agreed transition period, then apply the retention policy.

#### Multi-Record CSV Import and Downloadable Templates

Provide a permission-scoped Teams → Import area with a catalog of supported record types, dependencies, template versions, and import history. Each available type offers a downloadable **blank CSV template**, a separate **synthetic example CSV**, and a field guide identifying required/optional columns, accepted values, units, date/time formats, and reference keys. Do not ship real member data in examples or advertise an importer before its destination feature exists. Existing spreadsheets can use column mapping instead of being manually reformatted to match the template.

Present the primary onboarding choices in plain language: **Staff / Members**, **Equipment**, and **Training**, with additional choices for locations, channels, and other supported records. Each has its own CSV template rather than requiring all record types in a single upload. Staff includes volunteers and team leadership, not just people with application accounts or administrative permissions.

| Record type / template family | Relationships and import boundary | Delivery phase |
|---|---|---|
| Staff / members and organizational units | Names, callsigns where applicable, contact details/preferences, unit references, membership stage and participation designations, linked by stable source keys; no account creation or permission grants | M2 |
| Staff appointments | Member/unit keys, organizational position such as EC, AEC, or equipment custodian, effective dates and source; pending authorized review, distinct from login permissions and verified qualifications | M2 |
| Training/completion records | Member key, course/version, completion date and evidence reference; reported/unreviewed until an authorized reviewer acts | M3; legacy training columns can be staged during M2 |
| Personal equipment, station configurations, configuration-item links, and capability entries | Separate item/configuration keys; repeated capability rows preserve service/band/mode/setting combinations and shared equipment | M3; legacy capability columns can be staged during M2 |
| Named team locations, team assets, kit contents, and initial assignment snapshots | Location/member/item keys, legal owner, managing team, parent kit, condition and observed custody date; unresolved custody becomes an accountable discrepancy, not an invented handoff | M3A |
| Equipment maintenance schedules, service history, and antenna sweep summaries | Stable item/system/task keys, responsible custodian, recurrence/due dates, work/result dates, and evidence references; imported history is reported evidence, not automatic return-to-service approval. Sweep files use separate authorized uploads | M3A |
| Team channel definitions and PACE plan entries | Channel/settings keys, plan/path and P/A/C/E role; imported plans remain drafts pending local approval and channel/disclosure validation | M3B |
| Historical participation/manual activity | Member key, source activity key, type, dates and actual duration if known; reviewed attribution and overlap reconciliation, with no fabricated nets or attendance | M4 |

These are related CSV files, not one oversized sheet: import units/members before their appointments, training, and activity, items/locations before dependent configurations/kit assignments, and channels before PACE references. Allow a staged onboarding batch to validate references across its files before committing them in dependency order. Unresolved or ambiguous references block the affected rows and their dependents, while unrelated valid rows may be explicitly accepted. Show exactly what remains pending after a partial import; never create placeholder people, assets, or channels silently.

Use a team-scoped source namespace plus stable external record keys for updates and cross-file relationships; do not require users to discover database IDs. Provide authorized reference-key exports for existing records and keep callsigns, names, and emails as match suggestions only. Validate parent cycles, duplicate keys, cross-team references, conflicting ownership/custody, and required capability combinations. An initial custody snapshot records the importer's observation and provenance, not a fabricated checkout acknowledgment or service history.

Use UTF-8 CSV, accept common BOM/line-ending variations, and correctly handle quoted commas, quotes, and multiline fields. Preserve identifiers as text, document decimal units and ISO date/time formats, and make the reporting/import timezone explicit. Reject ambiguous conversions for review rather than guessing. Templates include a documented version marker; retain the selected schema version with the batch and offer mapping/rejection for obsolete versions. Team-local custom fields appear only in authorized team-specific templates, with their definitions and visibility preserved.

Extend the shared preview with per-row/column errors, proposed creates/updates/unchanged/skips, missing dependencies, and a downloadable correction CSV. Blank cells leave existing values unchanged by default; clearing a value requires an explicit reviewed operation. Revalidate permissions, references, and concurrent changes at commit. Retry/re-import must be idempotent, with reconciled totals and dependency-aware, conflict-checked reversal; deleting records by omission is not supported.

Apply field-level permissions and file/row/size limits, keep uploads and error reports private with retention controls, and prevent spreadsheet-formula execution through spreadsheet-safe exports of untrusted values, including correction files. Never evaluate imported formulas, fetch arbitrary evidence URLs, or treat CSV as executable content. Evidence attachments follow the separate authorized upload workflow. Imports cannot grant application permissions, approve staff appointments or PACE plans, verify qualifications, enroll SMS recipients, send invitations/messages, reserve resources, or authorize deployment; each remains an explicit workflow. An imported EC/AEC title grants no administrative access; an imported NCS-qualified designation is reported qualification evidence requiring review, not a live net role. Existing historical/suppression rules still apply to imported records.

Provide team-scoped typed custom fields (text, choice, yes/no/unknown, date, number) for limited local needs. Each field has a label, help text, visibility, editor role, and export policy. Keep searchable shared concepts such as band/mode/training in structured records, not arbitrary notes. Door, IaR, shirt issuance, and apparel sizes should not clutter the initial volunteer application.

### 5.12 Incident and Drill Planner

**Moved to [Incident and Drill Planner](TEAM-INCIDENT-PLANNER.md).** Plan context, objectives, operational periods, requirements, candidate matching, and the ICS package. Phases M5 and M6.

### 5.13 Team Assets, Kits, and Custody

**Moved to [Assets, Kits, and Custody](TEAM-ASSETS-CUSTODY.md).** Asset registration, containment and kit manifests, custody transfer and return, maintenance schedules, SWR sweeps, and configuration-specific operating guides. Phase M3A.

### 5.14 Activation Authority, Alert Levels, and PACE

**Moved to [Activation, Tag Board, and Callouts](TEAM-ACTIVATION-CALLOUTS.md).** Served-agency records, activation authority, the local alert vocabulary, PACE paths, and the rendezvous card. Phase M3B.

### 5.15 Optional SMS Callouts (Twilio Candidate)

**Moved to [Activation, Tag Board, and Callouts](TEAM-ACTIVATION-CALLOUTS.md).** Consent and sender scope, the coordinator workflow, delivery-versus-acknowledgment separation, and webhook handling. Phase M3B, optional provider release.

### 5.16 Program Eligibility, Task Books, and Training Schedule

Support general team participants, unlicensed prospects/helpers, and program-qualified ARES/RACES/agency personnel as distinct designations. [ARRL's ARES membership guidance](https://www.arrl.org/ares) limits formal ARES membership to licensed amateurs; York's broader team model should remain possible. Credential issuer, affiliation, clearance verification/reference, expiry/review, and incident-specific access are distinct from membership stage and application permissions. Store the agency's clearance decision when needed, not background-check reports or sensitive investigative details.

Expand the training catalog to explicitly include IS-200 alongside IS-100/700/800, appropriate ARRL courses, local orientation, and role-specific practical tasks. The [ARES Individual Task Book, July 2024](https://www.arrl.org/files/file/ARES%20Taskbook%20July%202024%20%28improved%29.pdf) supports task-level dates, evaluator sign-offs, and local additions. Store task-book edition, required/encouraged/optional designation, prerequisites, task evidence, evaluator identity/authority, sign-off date, approved equivalence, and local adoption record. Members submit evidence; authorized evaluators approve it.

The July 2024 task book marks IS-200/800 encouraged at Basic, while the [July 2025 ARES Plan](https://www.arrl.org/files/file/ARES%20Plan%20July%202025.pdf) includes them in Basic training. Reconcile the adopted local rule with section leadership; preserve evidence and version history rather than silently reclassifying members after an import. Section 5.20 seeds this catalog from the July 2025 levels and surfaces that discrepancy as a standing conflict between two current editions, which is what it is; **seeding the catalog is not adopting a rule**, and the adopted rule stays a recorded local decision. The same plan distinguishes credentialing from incident-specific entry authorization. Course attendance, task proficiency, program qualification, and site access therefore remain separate checks.

**Proposed local training cycle, inspired by the neighboring examples rather than copying their calendar:**

| Cadence to validate | Session objective | Evidence recorded |
|---|---|---|
| Regular short on-air practice | Voice procedure, radio programming, net control, message delivery, and PACE transitions | Attendance plus separately evaluated tasks; link existing net/check-in records |
| Monthly practical session | Rotate through EMA station orientation, home/portable setup, batteries/power, antennas, digital interfaces, and kit handoff | Instructor, setup used, practical result, and follow-up needs |
| Quarterly scenario | Agency task from callout through assignment, communications, relief, and demobilization | Timed objectives, gaps, radio/SMS fallback exercise, and after-action tasks |
| Annual review and exercise plan | Review manual, agency requirements, roster freshness, equipment inventory, task-book progression, and priority risks | Approved next-year plan and named owners/dates for improvements |

Sequence fundamentals before specialist modes, offer mentoring and make-up sessions, and include home-based and administrative support roles. Scheduling records need owner/instructor, objectives/task links, prerequisites, capacity, date/time/location or net link, required gear, signups, attendance, and completion review. Training communications use their own preferences; a drill cannot masquerade as an urgent real activation. Reuse existing net scheduling where applicable and a lightweight session record for non-radio workshops rather than building a course-delivery platform. Provide an exportable personal training/task-book record and a coordinator gap view.

#### Reusable Digital-Message Exercises

Use [GMARES NBEMS modules](https://gmares.org/nbems-training/) and [Winlink modules](https://gmares.org/winlink-training-resources/) as attributed learning links tied to practical tasks. Examples include saving/retrieving FLmsg files, handling ICS-213 through Winlink, receiving/printing attachments, FLamp transfers, and direct peer-to-peer operation. Sequence introductory setup before interoperability drills; link a mentor and prerequisites without treating watching a video as demonstrated competence.

An exercise template defines objective, roles/stations, configuration requirements, message format, initial and alternate transports, scenario constraints, expected recipient/output, completion criteria, and evaluator. One example: receive a synthetic ICS-213, relay it using the designated alternate transport, and deliver a readable copy to the receiving agency role. Record actual timestamps, path, receipt/delivery evidence, incomplete steps, and feedback. Require printing only when the task calls for a paper handoff. Use clearly marked exercise traffic and approved channels; do not send unsolicited test messages to operational agencies.

Reuse net/exercise scheduling, attendance, existing message records, station test evidence, and task-book review. Lightweight training exercises can run before the full incident planner; later plans reference the same templates. ECTLogger initially coordinates and records external radio-software use, with no automatic transmission or implied software API integration.

### 5.17 Deployment Readiness, Packets, and Personnel Accountability

**Moved to [Incident and Drill Planner](TEAM-INCIDENT-PLANNER.md).** Deployment packets, staged preparation, and the full incident accountability ladder. It extends the section 5.19 tag record rather than replacing it; there is one presence ledger, not two. Phase M5.

### 5.18 Procedure Library, Succession, and Improvement

**Moved to [Activation, Tag Board, and Callouts](TEAM-ACTIVATION-CALLOUTS.md).** Versioned manuals and agreements, the external-resource catalog, leadership handover, and after-action improvement actions. Phase M3B.

### 5.19 Tag Board and Presence Accountability

**Lives in [Activation, Tag Board, and Callouts](TEAM-ACTIVATION-CALLOUTS.md).** Knowing who is where when there is no net: a team-owned live presence record with tag in, tag out, place, and state, usable with no net, no event, no plan, and no radio. **A tag is never a check-in and a check-in is never a tag.** Tag time is a third canonical actual-time source that section 5.5 reporting must reconcile rather than sum. Phase M1A, which depends on M1 alone.

### 5.20 Team Setup, Policy Register, and Doctrine Hints

**The gap this closes.** An EC who has just been appointed opens the Teams area and finds the same blank page the spreadsheet gave them, with one difference that is worse: this document defines roughly two dozen per-team policy decisions, every one of them already silently defaulted. Whether the en-route state exists, who may open a tag board, how long whereabouts detail is retained, what the organizational levels are called, which training rules apply, what a membership stage means locally — all of it is decided the moment a team record is created, and none of it is presented to the person whose decision it actually is. A default nobody was shown is not a policy; it is an accident that will be discovered during an activation.

Separately, a new EC is not short of doctrine. ARRL publishes an EC appointment description with twelve numbered responsibilities, the ARES Plan specifies a training ladder, and NIMS supplies the organizational principles. What they lack is any connection between that doctrine and the software they are typing into. The gap is not information; it is that the information lives in six PDFs and the decisions live in a settings screen.

**What it is.** A guided setup experience for the person standing up a team, backed by two durable records: a **policy register** that enumerates every per-team setting in one place with its default and its governing section, and a **doctrine hint catalog** that attaches sourced ICS/ARES guidance to the specific settings it bears on. The EC's answers, including a deliberate decision to differ from a recommendation, are recorded as dated decisions that section 5.18 can export as the beginning of a local SOP.

#### Three things this must never become

1. **A blocking wizard.** Setup is skippable at any point, resumable, and re-enterable a year later. Every setting ships with a safe default and a team that never opens setup at all must work correctly. This is the same reasoning that made the tag board's open authority a default rather than a grant: **configuration that must happen in advance is configuration that will not have happened at 0200 on the night it is needed.**
2. **A source of doctrine.** The app quotes; it does not rule. Every hint names its source and edition, and a hint whose source explicitly declines to decide must say so rather than inventing an answer. The failure mode here is specific and already documented in [section 5.19](TEAM-ACTIVATION-CALLOUTS.md): the ARES Plan delegates a whole class of question to the local EC's SOP, so an app that hardcodes an answer manufactures a national standard that does not exist, then teaches it to every team that installs it.
3. **A compliance claim.** Finishing setup does not make a team ARES-compliant, does not constitute the SOP the ARES Plan asks every EC to write, and credentials nobody. The product must say this where the EC can see it, not only here.

#### The policy register

One table, listing every per-team setting this document defines, each with its default, the role that may change it, and the section that governs it. It is a real record rather than a documentation exercise for three reasons: the setup flow iterates it, the decision log references it, and an SOP export renders it.

The register's value is that these settings currently exist only as sentences scattered across sections 5.2, 5.6, 5.8, 5.14, 5.16, 5.19, and 8. Nobody, including an implementer, can presently answer "what are this team's policy choices?" without rereading the specification. Representative entries:

| Setting | Default | Governed by |
|---|---|---|
| Doctrine profile (ARES, agency/EMA-directed, SKYWARN, club/public service, none) | None, until chosen | This section |
| Organizational level names and depth | Section, district/county, local group | 5.2 |
| Team discoverability and roster visibility | Private; staff-only roster | 5.1, 8 |
| Who may open a tag board | Any active member, one open board per team | 5.19 |
| En-route tag state offered | Off | 5.19 |
| Whereabouts retention versus participation retention | Both kept unless the team sets a number of days (Brad, 2026-12-24; was short for whereabouts); hours retained on a period agreed with the served agency, never an automatic purge | 5.19, 8 |
| Named locations offered by default on a board | Team locations marked as activation sites | 5.6, 5.19 |
| Served-agency roster template and master-sheet column mapping | None; no layout or column set assumed | 5.14, 5.19, 5.5 |
| Local qualification and trainee supervision rules | Unset; no local rule asserted | 5.8, 5.16 |
| Adopted training baseline and task-book edition | Unset; catalog seeded but not adopted | 5.16 |
| Confirmation-age threshold that marks a record stale | Unset; staleness shown but unjudged | 5.11 |
| Reporting cadence and recipient | Unset | 5.5 |
| Alert-stage vocabulary | Unset; no stages defined | 5.14 |
| Who may open an incident record, and whether an agency reference is required first | Team staff; not required | 5.14, roadmap Incident Operations Log |
| Sharing posture for monitored-source content (scanner and public-service observation) | Log internally; never dispatched to an outbound channel | 5.14, 8 |
| Outbound notification targets and which source types may reach them | None configured; nothing dispatched | 5.14 |
| Situational-awareness export shape (own export, folded into the ICS-214, or both) | Both available; neither assumed | 5.5 |
| Cross-team record visibility within a shared incident | Off; a team sees only its own records | 5.2, 8 |
| Who approves a communications plan for an incident, and whether the team issues its own | Unset; a team-drafted plan stays a draft until an approver is recorded | 5.14, 5.18 |
| Observation categories and the served agency's mapping layer schema | None; no categories or field names assumed | 5.14, roadmap Incident Operations Log |
| Whether monitored-source observations may appear on an exported map layer | No; an export is a sharing channel | 5.14, 8 |
| Whether served-agency staff may hold scoped accounts, and who may invite them | Off; no external accounts | 5.2, 5.8, 8 |

**A new per-team setting is added to the register in the same change that introduces it.** Without that rule the register rots within two phases, the setup flow silently stops covering new policy, and the module is back to undisclosed defaults with extra steps.

**One agency's answer is a default, not a constant.** Much of this specification was written by asking Cumberland County EMA how it actually works — what the master attendance spreadsheet wants, how long hours must be retained, what may be done with scanner-derived content, who may open a board. Every one of those questions will be answered differently by the next county, differently again by the state, and differently again by a SKYWARN group or a club that serves no agency at all. An answer obtained during discovery is therefore recorded as **this team's value, with that answer as the shipped default** — never as a hardcoded column set, validation rule, retention timer, or permission check. The test, and it is worth applying literally during review: *if adopting this app in the next county over requires a code change, the answer was written in the wrong place.*

**Where an answer is really the agency's policy rather than the team's, it belongs to the served-agency record** in section 5.14, not to the team. A team may serve a county EMA and the state, or a county EMA and a hospital, and those principals will not agree about retention, attendance columns, or what may be repeated from a scanner. A single team-level value would force the team to average two policies into one, which in practice means quietly applying the looser one to both.

#### How a hint is shaped

A hint is attached to a register entry and carries the recommendation, its source, the source's edition and the date it was reviewed, and — the part that does the real work — **what kind of statement the source is making**. Four strengths, never collapsed into one another:

| Strength | Meaning | Worked example |
|---|---|---|
| **Requirement** | The cited authority mandates it for teams under that authority | ARES participation requires a valid FCC amateur license ([ARES Plan](https://www.arrl.org/files/file/ARES%20Plan%20July%202025.pdf), July 2025) |
| **Recommendation** | The authority advises it and says so as advice | NIMS gives an optimal span of control of one supervisor to five subordinates and calls the 1:5 ratio a guideline, to be varied by judgment |
| **Delegated** | The authority explicitly leaves the decision local | Activation and operating procedure specifics are left to the EC's own SOP and Quick-Start document |
| **Local example** | A neighboring program's practice, attributed, normative for nobody | One state ARES program suggests 3 to 7 volunteers per response team under an AEC |

**A delegated hint must never render like a requirement.** It is the strength that is easiest to flatten and the one whose flattening does the most damage, because it converts "your section has not decided this" into "the software says so".

Three further rules:

- **Hints are advisory and never enforcing.** No hint may block a save, disable a field, alter a default, or become a permission check. An EC whose own training is incomplete is a matter for their section, not an access-control decision in this app, and a requirement-strength hint about a person must never become a gate on that person.
- **Hints go stale visibly.** Each carries its source edition and review date, ARRL reviews the ARES Plan annually, and this document already records a live discrepancy between the July 2024 task book and the July 2025 Plan over IS-200 and IS-800 (see section 5.16). A hint quoting a superseded edition during an activation is misinformation, so the catalog surfaces its own age and known conflicts rather than presenting a single confident answer.
- **The catalog is global and versioned, not team data.** A team records decisions against hints; it does not edit hint text. Otherwise one team's local note becomes a quotation misattributed to ARRL.

#### Profile scoping

Section 5.2 already establishes that EMA-directed teams can omit ARES-specific levels and titles. The doctrine profile makes that a first-class choice: an agency-directed team, a SKYWARN group, or a club running public-service events is not nagged toward an ARES ladder it has not adopted, and **none** is a supported, unapologetic answer that suppresses the hint surface entirely. A team may also adopt ARES structure while declining particular recommendations; that is a decision record, not an incomplete setup.

**A team picks its country, then any number of programs** (Brad, 2026-12-08). A profile is not one choice: WSSM-ECT is ARES and RACES under one manual, and a county team can also run a CERT. The country sets which programs, licence classes, course catalogs and regions are offered (for example ARRL ARES, RACES, CERT and SKYWARN in the US; the RAC Auxiliary Communications Service, which took over from RAC ARES, and CANWARN in Canada), and each program a team adopts brings its own hints, training ladder and titles. The hint catalog is therefore keyed by program and country, and **none** remains a valid choice in every country. Country-specific findings are in [TEAM-ROSTER-DATA-POINTS.md](TEAM-ROSTER-DATA-POINTS.md) "Outside the US".

#### What the ARES and ICS sources actually recommend

Researched rather than recalled, September 2026. These seed the initial catalog:

- **Appointments are made elsewhere, so the app records them and never confers them.** All ARRL field appointments are made by the Section Manager, an EC usually on the recommendation of the SEC or DEC. Setup therefore asks who holds the appointment and who made it, with an effective date, rather than offering to make somebody an EC. This is section 4's existing rule that a title grants no application permission, now with a citation and a consequence for the intake screen.
- **Name a deputy before anything else.** The strongest single piece of practical guidance found is that a new EC's first task is to locate or recruit their own replacement, for coverage during illness, vacation, and family emergency. It costs one field, it is the record section 5.18's leadership handover already requires, and it is the setup step most likely to be skipped if buried. It goes first.
- **Span of control shapes units; geography does not.** NIMS is explicit that the modular organization exists to keep span of control manageable, and equally explicit that 1:5 is a guideline. So when a unit's membership exceeds the guideline the app may suggest splitting it, as a suggestion, once — never a validation error, and never a number the app defends.
- **The training ladder is concrete enough to seed.** The July 2025 ARES Plan's Basic, Intermediate, and Advanced levels name their courses exactly: FEMA IS-100, IS-200, IS-700, IS-800 with the ARRL Basic EmComm course and a level 1 task book at Basic; the Intermediate course and level 2 task book above that; the Advanced EmComm course, the IS-230/240/241/242/244 professional development series, IS-288, and a level 3 task book at Advanced, which is also the level required to hold EC, AEC, DEC, or SEC. Seeding this catalog saves an EC an afternoon of typing. **Seeding is not adopting** — the adopted local rule remains a recorded decision, because section 5.16 documents a real conflict between editions and an import must not silently reclassify members.
- **Training is verified up the chain, not self-asserted.** The Plan requires a participant's EC, DEC, SEC, or designee to verify completion before advancement, and an EC's own training to be verified by the SEC. This matches section 5.9's existing rule that members cannot verify their own records, and gives the verifier field a doctrinal reason rather than a product preference.
- **The Quick-Start plan is a template waiting to be filled.** The Plan asks each EC to formulate a basic Quick-Start plan per scenario covering each served partner agency, expected operating frequencies, how each will be used, required liaisons, and how stations are prioritized and assigned. Those five items map almost field for field onto the section 5.14 served-agency and PACE records, so setup can scaffold a Quick-Start rather than presenting a blank document.
- **Monthly reporting has a named recipient.** The EC appointment description makes monthly reports to the SEC an explicit responsibility. Section 5.5 and phase M4 already produce the numbers; setup records the cadence and the recipient so a reminder has somewhere to go.
- **An ID card is not a credential.** The Plan, adapting FEMA's NIMS guidance, separates qualification, certification, credentialing, and personnel presentation, and states plainly that an ARES ID identifies a member but does not by itself grant entry to a disaster area — only an incident-specific credential issued by the authority having jurisdiction does that. Section 5.16 already carries this distinction; setup is the moment an EC is deciding what membership means, which is exactly when the distinction is most useful and most often lost.

#### A terminology collision worth naming in the product

NIMS lists the principles of incident accountability as check-in/check-out, incident action planning, unity of command, personal responsibility, span of control, and resource tracking. **The accountability action doctrine calls "check-in" is what section 5.19 calls a tag, not what this application calls a `CheckIn`.** The app's check-in is a station reporting onto a net; NIMS's is a person reporting to an incident. A hint that quoted NIMS accountability next to a button labeled "check in" would actively teach the wrong mapping to the one audience that most needs it right.

This is not a naming regret. It is why section 5.19 chose "tag" over any word in the check-in family, and the hint catalog states the mapping explicitly rather than hoping nobody notices.

#### Why this ships with the roster rather than later

The register must exist when teams do. Every setting it names is already being defaulted today by the code that creates a team, and a setting introduced after teams exist is a migration plus a population guess. So the register and its defaults belong to M1's schema, inside M1's existing review gate, while the guided experience, the hint catalog, and the decision log are phase M1B and can follow at any time — including after M1A, whose who-may-open-a-board setting is one of the first register entries a real EC will want to reconsider.

### 5.21 Personal Binders, Field Notebooks, and Printable Checklists

Brad, 2026-12-08: "I want each member to be able to print their own manuals and field notebooks with guidance from the team's settings set by the team lead or leadership committee." Team and individual deployment checklists, PACE plans and the rest print or export as PDF for a member's own binder.

**Leadership sets the contents; each member prints their own.** The team's leadership chooses which sections a binder and a field notebook contain, in what order, and which adopted version of each document goes in (a register entry under section 5.20). A member prints their own copy, which adds their own pages (their station configurations, their go-kit list, their unit number) but cannot change the team's pages. Nothing here is a new document store: every page renders from a record that already exists elsewhere in this design.

| Binder section | Renders from |
|---|---|
| Cover: member, callsign, team unit number, print date | Membership record (section 5.8) |
| Activation and quick-start procedures, the MOU's activation terms | Procedure library and served-agency record (sections 5.18, 5.14) |
| PACE card and channel plan | The team's master channel and PACE records (section 5.14), the same records the ICS-205 and ICS-205A render from |
| Contacts the member may see | Roster and agency contacts, filtered by that member's access (section 7) |
| Team deployment checklist | Section 5.17 preparation checklists |
| Individual deployment checklist: go-kit, home station, personal and family readiness | A team template, edited by the member for their own kit |
| Site guides for supported sites | `TeamLocation` records (section 5.6), only the parts the member may see |
| The member's station configurations and operating guides | Section 5.9 configurations; section 5.13 kit guides |
| Blank forms: ICS-213, ICS-214, ICS-309, radiogram, log sheets | The print views ECTLogger already has (blank ICS-213 pad, ICS-205, ICS-214, ICS-309) |
| Training record summary | Section 5.9 training records |

**A field notebook** is a small selection for a pocket or clipboard: PACE card, frequencies, signal report and phonetic tables, message format, and ruled log pages. Leadership picks the pages, as for the binder.

**Rules.**

- **Every page says when it was printed and where to get the current copy.** The net document PDFs already print this. A revised procedure or channel plan tells each member their printed binder is out of date; it cannot recall the paper.
- **Print only what the member may see, and as little private detail as works.** A printed contact list cannot be revoked (section 5.17 already says so for packets). Other members' personal details appear only where they agreed to be listed (section 8).
- **Seeded templates are not adopted policy.** Default checklists ship from sourced templates (the ARRL Field Resources Manual and published ARES go-kit lists, with attribution), and a team adopts and edits them as a decision, the same rule as hints in section 5.20.
- **Paper size is a team setting:** US Letter for the US and Canada, A4 elsewhere, plus pocket sizes for the field notebook. Light pages on paper, whatever the screen's theme.
- Reuse the report PDF parts (`components/report/`, `utils/pdfExport.ts`) and the existing ICS print views rather than a second layout engine.

**Phase.** Each section can print once the records it renders from exist, so this grows with the module rather than waiting for the end: the PACE card and individual checklist after M3B, the full binder after M5.

### 5.22 Sharing With the Section (SEC and DEC Access)

**The request.** Maine's new Section Emergency Coordinator asked every EC in December 2026 for:

- the end-of-month report ("we need to take credit for what we do");
- a list of the team with titles (AEC and so on), callsign and name, and email and phone if possible;
- a member checking into the Maine Emergency Communications Net, with the supported agencies and ARES members rather than waiting for general check-ins;
- attendance at the monthly section meeting and monthly hours, with a second person named for when the EC can't make it;
- state-level capabilities: who can help whom, for training and activation;
- SOP expectations.

Brad wants to give the SEC access to the data that matters to that role and nothing else (2026-12-08).

**Model: teams stay separate, and share upward on their own terms** (Brad confirmed for Maine, 2026-12-08). Each team remains its own privacy boundary (section 5.2), which keeps Brad's principle that teams manage themselves. A section is represented as a team of its own, whose leadership is the SEC and the DECs. A county team links to the section it reports to: the team's leadership makes the link, the section accepts it, and either side can end it. The link gives the section's leadership read access to a **share** the county team controls, never to the county team's records themselves.

A title grants nothing (section 5.20): access follows the link and the section team's own grants. When the SEC changes, the section team changes its leadership and every county team's share follows, with no county team having to re-grant anything. The program sets the name: an ARRL section in the US, a RAC section in Canada, a zone for RAYNET-UK.

| What the section sees | Default | Notes |
|---|---|---|
| Monthly report: hours by category, member counts, nets, drills, events | On, once the EC submits it | The EC reviews and submits (section 5.5 builds it). The section sees submitted reports and which teams have not submitted; a draft stays inside the team. |
| Leadership: name, callsign, title (EC, AEC), and team contact details | On | Leaders' contact details are part of the job; a leader can still keep a personal phone off it. |
| Member list: name, callsign, title | On (Brad, 2026-12-08) | Contact details stay off. A member's email and phone are shared only if that member agrees, set in their own profile. The team lead can change it at the member's request, and the change records that it was the member's request (section 8). |
| Section net participation by month | On, as counts | Names only if the member list is shared. Needs the section net to run in ECTLogger, or entered by hand. |
| Section meeting attendance, and the named alternate | On | Who represented the team, and who covers when the EC can't. |
| Deputy named | On, as yes or no | The deputy is section 5.20's first setup step; the section sees which teams have none. |
| Capabilities summary: counts of HF stations, Winlink, deployable stations, go-kits, trained NCS | On, as counts | Answers "who can help whom" without names. Asking for specific people goes through the EC; sharing people between teams stays out of scope (section 5.6). |
| Adopted SOP and policy decisions | The team chooses per document | The section 5.18 library gains a "shared with the section" classification. |
| Never shared upward | | Addresses, emergency contacts, equipment details and custody, EMA site lists, background checks, certificates, and anything marked restricted. |

**The section's home page** (section 5.1, members' view) lists each linked team: last month's report submitted or not, hours, meeting attendance, deputy named, and section net participation. Its Needs attention panel shows teams with no report, no one at the meeting, or no deputy.

**Today.** The Maine Emergency Communications Net is not on ECTLogger, and the SEC has no account (production checked 2026-12-08, and again 2026-12-20). If the net ran here, its check-in log and statistics would answer the net-participation item now, by callsign; attributing a check-in to a team waits for M4.

**Phase.** The link and the share settings are part of M1's privacy boundary (Opus, review gate). The rest of this table, and what the December 2026 section meeting added to it, is phase M1C (section 5.23).

### 5.23 What a Section Emergency Coordinator Needs

**Sources.** The Maine SEC's "EC County Information Form" and the recap of the section's 2026-12-17 EC meeting, both supplied by Brad on 2026-12-20. The recap was written by Zoom's AI and not corrected, so confirm any figure with the SEC before building to it. Also ARRL's [Form 4 instructions](https://ares.arrl.org/aresform4instructions.pdf) (revision of 11-13-2024, read 2026-12-20), and the SEC's [2023 storm activation notice](https://nediv.arrl.org/2023/09/15/maine-emergency-communications-net-activation-for-hurricane-tropical-storm-lee-september-15-2023/).

**The problem in his terms.** The same facts about each county are about to be collected four times: a form, a spreadsheet with a tab per county, a second list of what radios each EOC has, and a monthly hours report. Each copy goes out of date separately. Here the EC keeps the team's record, and the section's sheets are read from it.

| What he asked for | In Teams | Gap | Package |
|---|---|---|---|
| EC and assistant: name, callsign, license class, email, phone, Winlink | Titles, contact details and the leadership share are built | License class and Winlink account are not fields | M1C-1 |
| His background question on training (AUXCOMM, COMT, COML, ICS, EC-001 and EC-016, SKYWARN) | The training catalog has the ICS, ARRL, AUXCOMM, COMT, COML and basic and advanced SKYWARN courses | No entries for MetEd/COMET or the winter and tropical SKYWARN classes. Not shared with the section. His form says it is background, not a requirement; share it per person, by that person's choice | M1C-1 |
| Supported agencies | Built, team only | Names may be shared; agency contacts, phone numbers and notes stay in the team | M1C-1 |
| Nets: band, how often, repeater or frequency | Schedules linked to a team carry all three | Not shown to the section; a net not run in ECTLogger needs a typed line | M1C-1 |
| Team and club meetings, place, online link; website; supported events | Not built | New fields. An online link goes to the section's leaders and never on a public page | M1C-1 |
| A tab per county with callsigns and repeaters, readable without ICS forms | Not built | The directory, the printed sheet and the workbook | M1C-2 |
| What each EOC has: DMR, C4FM, GMRS, packet, SHARES | Members' stations have bands, modes, combinations and dated tests; locations have a type | Built 2026-12-25 (`teams/site_radio.py`). He asked for capabilities, not an inventory: the equipment register stays in the team (Brad, 2026-12-20) | M1C-3 |
| Who can help whom | Roster search inside one team | Nothing across teams | M1C-4 |
| A calendar of meetings, nets and exercises | Schedules have a calendar, and each person has a calendar feed of the schedules they subscribe to | None; the section has its own calendar (`services/section_calendar.py`) | |
| A simple opening message: operational period, team status, capabilities, in plain language | Custom check-in fields can carry a version of it | Built 2026-12-27 (`teams/incident_status.py`): a board by county for each operational period of an incident, with the section's own questions. Settle the starting list against the SEC's check sheet | M1C-6 |
| About four state exercises a year, Field Day counted, monthly local ones, and a minimum per person | Drill plans hold one net's scenario, objectives and prepared messages | No year plan, no count per person or county | M1C-7 |
| A second person named, and attendance at the monthly meeting | Designed (5.19, 5.20, 5.22) | Not built | M1B-1, M1C-8 |
| Service hours each month | Form 2 (`teams/monthly_report.py`) and its roll-up to Form 4 (`teams/section_report.py`) are built | None | |
| A roster of members and their capabilities, kept by each EC | Built | None | |

**A section works before every county does.** Some counties will have no EC, and some ECs will never sign up. If the section's pages only show linked teams, the SEC keeps his spreadsheet. So a section keeps a list of the counties it covers, and for a county with no linked team it fills in the same sheet itself. When that county's team links, the team's sheet takes its place and the section's version stays in history. A county with no EC is shown as vacant. The section's entry is never merged into a team's records.

**The opening status report is a check sheet, not a form.** At the meeting a county EMA asked for operational status without message formatting, and the SEC agreed to a check sheet. His 2023 notice already opens a net this way: ARES/RACES group representatives and supported agencies first, then other stations. A starting list to test with him, not a standard: county, EOC open or not, team activated or not, operational period, operators available, how to reach us, commercial or backup power, what we need. It is spoken in one breath, printable, and the same list on paper and on screen. A county that has not reported shows as "Not heard", which is never read as "OK".

**Form 4 is a sum of Form 2s.** ARRL's instructions say most of Form 4's figures come from the EC reports received that month: filled EC and DEC positions, ARES members, net sessions, sessions with an NTS liaison, net participants, the event categories with person-hours, how many ECs and DECs reported, and their callsigns. So the roll-up adds submitted figures only, names the counties missing from the total, and never estimates them. It inherits the NTS liaison gap in section 5.5. Form 4's instructions send special training nets to item 11 where Form 2's send them to item 9; the numbering in the Form 4 text looks like a leftover, so ask the SEC which row he uses.

**Goals are shown, not enforced.** A minimum number of exercises a year is the section's own expectation. A person or team below it sees the count and nothing else changes: no stage, permission or deployment status reads it.

**SHARES.** CISA's [FAQ](https://www.cisa.gov/resources-tools/programs/shared-resources-shares-high-frequency-hf-radio-program) says the channel list, net list and station directory are For Official Use Only and need a non-disclosure agreement. Store whether an EOC takes part, and nothing else, until the section's SHARES adviser says otherwise.

**Groups.io stays.** It is the section's mailing list, and ECTLogger does not replace it. A section can post the directory, calendar and report links there.

**It must not matter if the internet is down.** The SEC's background is continuity of operations. An EOC's capabilities are shared with the section by default, and its equipment never is (Brad, 2026-12-20).

Every section page that would be used in an activation prints, and the printed copy carries the date it was made.

**Open questions.**

- Does the section want SEC-set goals to show on each team's page, or only on the section's?
- What is on the SEC's own check sheet, and does MEMA want to read the status board? MEMA's access would go through agency liaison access on the roadmap, never a section grant.
- Would the 2023 to 2026 section history (past hours) need importing?

## 6. Data Model Draft

### 6.1 Ownership and Proposed Records

Names are conceptual until implementation discovery; avoid fixing migration numbers or a new framework now.

| Record | Responsibility and constraints |
|---|---|
| `Team`, `TeamUnit` | Team privacy boundary and scoped organizational hierarchy; prevent cycles and cross-team parent links. |
| Team policy setting (the section 5.20 register) | One row per per-team policy decision, carrying current value, shipped default, the role permitted to change it, and the governing section. Created with the team so no setting is introduced later against an existing population. **Every new per-team setting is registered in the change that introduces it.** The doctrine profile is one of these, and `none` is a valid value, not an unfinished one. |
| Doctrine hint catalog | Global, versioned, read-only to teams. Each hint names its source, edition, review date, the register entry it bears on, the profiles it applies to, and **which of requirement, recommendation, delegated, or local example the source is making** — these four never collapse. A hint may not block a save, disable a field, alter a default, or be consulted by a permission check. Teams record decisions against hints; they never edit hint text, or a local note becomes a quotation misattributed to ARRL. |
| Team policy decision | Dated record of a register entry's chosen value, the hint it responded to if any, the deciding member, and optional rationale. A decision to differ from a recommendation is a first-class outcome. Section 5.18 renders these as the start of a local SOP; nothing here asserts that the team is compliant with the cited source. |
| `TeamMembership` | Stable roster identity with nullable `user_id`/optional contact link, lifecycle dates, and stage. May exist before a platform account or callsign; a linked user has at most one current membership per team. |
| Membership unit assignments, appointments, and permission grants | Separate dated unit affiliations, organizational titles, and authorized actions. Changes cannot silently elevate access. An appointment record captures who holds it, **who made it**, and its effective date, because ARRL field appointments are made by the Section Manager rather than inside this application: the app records an appointment and never confers one. |
| `TeamJoinRequest` | Application/review lifecycle, independently of member permissions and readiness. |
| `TeamMemberProfile` | Team-held identity/contact data, disclosure preferences, deployment choice, participation settings, and confirmation metadata. Auth identity remains on `User`. |
| `TeamTrainingRecord` and qualification definitions | Reported/verified course evidence and team task requirements; retain provenance and review history. |
| Station configurations and capability entries | Repeated service/band/mode/function/setting combinations, power, shared equipment references, proficiency, and evidence dates; replace the underspecified single `TeamCapabilityProfile` blob. |
| Station test evidence | Operator/configuration revision, path/dependencies, conditions, task/result, source activity, reviewer, and retest needs. Preserve failed and superseded evidence; neither a qualification record nor a duplicate RF coverage ledger. |
| Equipment item / team asset registration | One identity per physical radio, computer, antenna, battery, mast, or container. Separate personal/agency/team ownership from team management and custody; an asset registration references the equipment item, not a copy. |
| Configuration equipment requirements | Links to required items or approved alternatives, with task capabilities and setup/restore requirements; supports one FT-991A used in alternative home and deployable configurations. |
| Asset containment and kit manifest | One current physical parent per item, no cycles; expected contents and dated actual composition. Checkout snapshots preserve what was transferred. |
| Asset assignment and custody/service history | Mandatory current assignment/disposition with same-scope references; inherited container custody must resolve to an explicit holder/location/disposition. History records attributed handoffs, corrections, repair, and retirement. |
| Equipment maintenance tasks and work records | Per-item procedure/recurrence/trigger, responsible staff, due dates, deferrals, results, evidence, and qualifying completion; references the existing condition/service history and readiness dependencies rather than duplicating them. |
| Antenna-system sweep evidence | System/configuration revision, task, instrument/test context, frequency/SWR summaries, baseline reference, private attachments, and reviewer outcome; link to station tests without equating an SWR measurement with a demonstrated RF path. |
| Equipment reservation | Planned resource use and time window, optionally linked to an existing net/post/plan revision. Check conflicts across physical dependencies; reservation is separate from actual custody. |
| Served agency and procedure/document revisions | Agency requests/authority, agreement references, local adoption, owner/deputy, approval, review date, and disclosure. PACE paths reference versioned communications settings/dependencies and switching rules. |
| Callout/revision and per-recipient delivery/response | Alert intent/audience/expiry; separate provider attempts, human acknowledgment, availability, and assisted response attribution. May precede and later link to a net. |
| Messaging consent/suppression and provider configuration | Phone verification, sender/team/purpose scope, consent provenance and withdrawals; deployment secrets remain private. Provider opt-out scope can be broader than local team preferences. |
| Tag board and member tag | Team-owned presence occasion, and one presence record per person per board carrying state, place, optional task label, optional expected-out time, recorder, and channel. A board records **who authorized it** (name, role, and agency as free reference, since an incident commander is frequently not a platform user) separately from **who opened it** in the app, and carries a current keeper transferable by audited handover modeled on ICS transfer of command. Opening a board under external authority confers none of it, sets no alert stage, and is not activation. Who may open one is a per-team setting (default: any active member), with **at most one open board per team** so duplicates are prevented by constraint rather than by permission. **Never creates or is created by a `CheckIn`**, in either direction. Any net, alert-stage, or plan link is an optional reference, never containment, and closing either side must not close the other. No automatic tag-out exists; a board close with open tags requires explicit acknowledgment. Durations are a third canonical actual-time source that the report adapter reconciles, never sums. Optional self-reported round-trip travel time is a separate quantity carried alongside, never added to a duration and never inferred. A board may render a served agency's sign-in roster from an agency-owned template (a section 5.20 register entry, agency text carried verbatim with its revision date) and, more usefully, **export its own rows for the agency's master attendance spreadsheet** so the transcription step disappears. Export our rows only; this module never holds a multi-team attendance store. Each exported row carries a stable identity from board plus membership, and the board records what was exported and when, because a re-run otherwise appends silent duplicates to a sheet this app cannot see. |
| Task-book definitions/sign-offs and training sessions | Versioned program/local requirements, evaluator approval, session objectives/prerequisites, attendance, and net/exercise links. No duplicate attendance ledger for sessions already represented by a net. |
| Reusable exercise templates and preparation checklists | Task/prerequisite/delivery criteria and staged checklist definitions/instances, with revision, scope, owner, due date, blockers, and linked evidence. Reuse session/plan records for execution and Events for staffing. |
| Deployment readiness/packet and accountability events | Minimal task-specific logistics, checklist/source revisions, approved packet, travel/duty/welfare/release/return evidence linked to Events assignments and the canonical hours source. |
| Improvement actions | Named owner, due date, source exercise/incident, affected procedure/resource/task, closure evidence, and retest. |
| `TeamAffiliation`, availability windows, local field values | Multiple agencies/clubs, conditional/date-specific availability, and typed administrative extensions. |
| `TeamLocation` | Supported fixed location from section 5.6; a private home station is not automatically a shared team location. |
| Status history, audit records, import batches/row outcomes | Who changed or confirmed what, when, why, and from which source; restrict sensitive values in these records. |
| Participation and location-coverage rollups | Read-time calculations over authoritative activity. `TeamNetParticipationRollup` is not a second editable attendance ledger; cache only if measured performance warrants it. |
| Report adapter definitions | Coordinator-approved category/source mappings, edition, timezone, units, rounding rules, and sample reconciliation; raw activity durations remain unchanged. |
| Plan requirements/revisions attached to `NetTemplate`/`Net` | Objectives, period-specific requirements, approval, and minimal export snapshots. Reuse Events posts/shifts and existing traffic records for execution. |

Shared profile convenience must not become shared private storage: a member can explicitly copy a change to selected memberships, while each team retains its own consent, qualifications, administrative notes, and history. Member-facing updates and privileged verification use distinct write permissions. Use version checks for concurrent member/manager edits so a stale form cannot silently overwrite a newer update.

For assets, validate that assignment destinations match their type and that all item, container, member, location, and reservation references are authorized for the managing team. Reuse the shared equipment schema for personal and team equipment while keeping access boundaries explicit. Do not delete an item, container, membership, or location in a way that erases outstanding custody; require reassignment or a retained historical/discrepancy record. Retiring a trailer or kit does not automatically retire every component inside it.

### 6.2 Spreadsheet Field Mapping

Brad's December 2026 column list adds columns this table does not map yet (photo, okay to call, badge, other memberships, background skills, NTS and exercise attendance, cross-band repeat, Starlink, team stats, nested locations, asset value); see [TEAM-ROSTER-DATA-POINTS.md](TEAM-ROSTER-DATA-POINTS.md) sections 2 and 3.

This dictionary accounts for all supplied columns. It is an import mapping, not a mandate to reproduce the workbook's tabs or abbreviations in the interface.

| Source fields | Proposed destination / interpretation |
|---|---|
| LAST NAME, FIRST NAME (all tabs) | Structured name on the team profile, displayed together. Cross-tab matches require review when identity is uncertain; do not create three people. |
| HAM CALL, Call Sign; GMRS CALL | Separate amateur and GMRS identifiers, with optional aliases/history and optional account linkage. Blank is allowed for prospects/support volunteers. |
| EMA # | Team/agency identifier with issuing organization; restricted as appropriate, not an account key. |
| ADDRESS, COUNTY; Town | Structured address/town/county/state/postal fields. Distinguish member contact address from a station's operating location. |
| HOME PHONE, CELL PHONE, EMAIL | Typed contact methods, preferred method, and optional team-specific values distinct from login email. |
| OKAY TO TEXT? Y/N | Preserve legacy yes/no/unknown and source/date for review; obtain the documented sender/purpose-specific consent required by section 5.15 before enrolling in the proposed SMS service. Blank does not grant permission. |
| STATUS | Review into membership stage and separate deployment/participation fields; retain the original value during reconciliation. |
| Door | Restricted local field; confirm whether this means building-access authorization, credential issuance, or something else. Do not store door codes or secrets. |
| IaR | Unresolved local abbreviation; preserve verbatim in a restricted field until Brad defines its meaning, values, and audience. |
| Shirts, Shirt size, Hat size | Optional administrative issuance/count or notes plus sizes. Confirm what "Shirts" values mean; keep out of operational readiness and general roster exports. |
| IS-100, IS-700, IS-800, OTHER FEMA | Individual training records with course/version where known; explicitly add IS-200 to the new catalog without inventing completion. Other FEMA supports multiple courses, not a single yes/no flag. |
| SKYWARN, Spotter # | Separate training record and spotter identifier/issuing office; a spotter number alone does not verify training currency. |
| CERT, ARRL/OTHER | Training/qualification records and, where the source means membership, a separate affiliation. Preserve ambiguity for review. |
| NET CONTROL | NCS training/proficiency/qualification; interpret source values before mapping. Does not assign a live net role. |
| DEPLOYMENT LEVEL | Preserve any local level label, then map to willingness, participation setting, and team qualification rules. Do not assume it means only Responder/Reserve or a national credential. |
| SET PARTICIPATION, MARS COMEX | Dated exercise/activity records with type, source, and actual hours if known. An imported participation flag is not evidence of a duration. |
| License Class | Amateur license class, with reported/verified provenance; optional expiry/review information if collected. Keep separate from equipment capability. |
| Local Affiliations: ARES, RACES, Club Program | Repeating affiliations with organization/unit, role, standing if relevant, and dates. Allow CERT/SAR/SHARES/MARS or other local groups without fixed columns. |
| Latitude, Longitude (decimal degrees) | Station coordinates with precision/source and confirmation date. Validate ranges; retain exact location privately and permit town-level display. |
| Emergency Power: Battery, Generator, Solar | Power options linked to the applicable station configuration; optional capacity/runtime/test date, with unknown values retained. |
| Home Station: 2m / 440 FM; 2m / 440 DMR | Fixed station band/mode entries. A combined column does not prove both bands; preserve its scope and request confirmation before splitting. |
| Home Station: 80–10m HF (ex. 60/30), 60m HF, 30m HF | Broad HF claim plus explicit band entries. Keep 60m/30m independent; require mode and actual-band confirmation for precise matching. |
| Home Station: 6m FM (Horiz / Verti), 6m SSB | Fixed 6m mode entries with antenna polarization where known. |
| Home Station: Sound Card Digital, VHF Packet, Pactor 2/3 | Digital setup/transport capabilities; ask for service, band, transport/version, usable software, and operator proficiency. |
| Non-Ham: CB, FRS, GMRS, Marine (Y, F, G, M) | Separate service capability entries. Confirm the sheet's code legend before interpreting letters; retain ambiguous cells and do not guess that M means mobile or marine. |
| Packet / Winmor / SCS: Winlink RMS, HOME BBS | Distinguish gateway/BBS service from client capability; capture identifier, band/transport, operating setting, and usable/tested status. Preserve legacy labels for review. |
| Mobile / Portable: 2m / 440 FM, 2m / 440 DMR | Mobile and/or portable band/mode entries; M/P selects setting after the import legend is confirmed. Both may apply. |
| Mobile / Portable: 80–10m HF (ex. 60/30), 60m HF, 30m HF, 6m | Same explicit band treatment as home capabilities, separately qualified for mobile/portable operation; 6m requires mode confirmation. |
| Mobile / Portable: VHF Packet, APRS, PiGate | Separate packet/APRS functions and PiGate equipment/setup entries linked to actual bands, transports, power, and setting. |

### 6.3 Additional Fields to Validate in Discovery

The NH form's roster disclosure choices and activation availability should be carried into the new design. Proposed optional additions include preferred contact time, alternate contact method, license expiry, weekday/overnight availability, routine public-service interest, mentoring/recruitment interests, notification assistance, and equipment/transport details when a local task requires them. These are progressive profile questions, not all prerequisites to join.

Do not import a legacy password or collect date of birth by default. Unknown and explicitly declined answers need distinct storage where they affect matching or contact consent. Course catalogs, mode aliases, and local code mappings need versioned definitions so a future label change does not reinterpret historical records.

## 7. Permissions Matrix (Draft)

Proposed defaults; finalize the deployment support-access policy before storing private roster data.

| Action/data | Member | Scoped roster manager (EC/AEC) | Training reviewer | Planner | Team administrator |
|---|---|---|---|---|---|
| Own contact, preferences, self-reported capability | Read/edit own permitted fields | Read/edit within delegated scope | Only needed identity fields | Only operationally needed, disclosed fields | Team scope |
| Membership approval/stage/unit | View own status; request changes | Within delegated scope | No | No | Team scope |
| Training evidence and verification | Submit/view own; cannot self-verify | Only with review grant | Within delegated training scope | Eligibility result; evidence only by separate grant | Team scope |
| Other members' directory data | Team policy and member disclosure | Within delegated scope | Minimal needed fields | Authorized candidate subset | Team scope |
| Access indicators / sensitive admin notes | Own disclosed fields; no self-authorization | Separate explicit grant | No by default | Task eligibility indicator only | Explicit need-based access |
| Plan/assignment management | Own offer/response | Separate planning/net grant | No by default | Assigned plan/net scope | Still requires operational authority |
| Own equipment and loan consent | Maintain own reported gear; agree/decline loans | Assist only within granted scope | No by default | Read disclosed capabilities/availability | No authority to loan personal gear without owner consent |
| Team assets, contents, and custody | View/acknowledge own custody; report issues | Separate asset-management grant | No by default | Read authorized readiness; request allocation | Manage/delegate within team and owner restrictions |
| Callouts and responses | Own consent/preferences and response | Explicit scoped callout grant | Training reminders only if granted | Request callout; send only if granted | Delegate sender scope; record external deployment authority separately |
| Tag board and member presence | Tag self in/out; see own tags and the board they are on. **May open a board by default** (per-team setting; one open board per team), which records presence and authorizes nothing | Open/close boards and tag anyone, within the unit scope of the existing appointment — **no separate grant**; adopt a member-opened board by ICS-style transfer of command | No | Read presence for the assigned plan scope | Team scope, including the who-may-open setting |
| Team policy register and doctrine hints | Read the hints and the team's current policy values that affect them; change none | Change settings scoped to the delegated unit; record decisions with rationale | No | Read values affecting an assigned plan | Team scope, including the doctrine profile and every team-wide setting |
| Procedures and training plans | View approved/disclosed versions | Draft/review as delegated | Own training scope | Approved operational subset | Assign owners/approvers; adoption still requires appropriate agency authority |
| Bulk export | Own data / permitted directory only | Separate scoped export grant | Training export grant only | Approved operational subset | Scoped and audited |
| Grant permissions / change privacy | No | Only if separately delegated | No | No | Yes, with audit |

A doctrine hint is never an input to any of these checks. A hint may state that a program requires something of a person, and the app may record whether that person meets it, but neither fact may gate an action in this table: enforcing ARRL's training ladder as an access-control rule would apply another organization's policy to teams that never adopted it, and would lock out the EC of a team midway through the one year the ARES Plan itself allows for a new appointee to finish qualifying.

A platform administrator's existing access to nets and contacts is not a Teams permission specification. New helpers must check team, unit, action, and field sensitivity explicitly; decide and document any exceptional support access and audit it. A managed server's operator remains technically able to access its database/backups, so application privacy must not imply protection from the host operator.

Apply the same checks to search suggestions/counts, maps, downloads, evidence attachments, background emails, and live updates. Revoked membership/delegation must take effect on subsequent requests and active subscriptions. Do not rely on hidden buttons or a team ID supplied by the browser as authorization.

An equipment custodian receives scoped asset-management permissions independently of EC/AEC, training, or net roles. These include the minimal holder/contact/location data needed for handoff/recovery, manifest edits, return reconciliation, and service/disposition actions. Holding a kit does not grant permission to edit ownership, erase history, decommission it, or assign other team assets. Define which handoffs need staff authorization; acknowledgments and issue reports are member actions, with phone/in-person recording available to authorized staff.

A callout coordinator may send to an authorized recipient set without receiving a raw phone-number export. Welfare/recovery contact access is separately scoped; general members do not see others' emergency contacts or deployment travel details. Provider configuration, spending limits, and credential changes require deployment administration; ordinary team managers cannot access secrets or another team's messaging history.

## 8. Privacy and Security Controls

This section is product/engineering guidance, not legal advice.

### Data Classification

- Low sensitivity:
  - callsign, participation, capabilities
- Medium sensitivity:
  - name, email, phone, training records
- High sensitivity:
  - street address, precise home coordinates, building access indicators, restricted administrative notes
  - equipment serial numbers, detailed inventories at private sites, holder contact/location details, and sensitive repair/access notes
  - emergency contacts, private availability/accommodation notes, SMS numbers/replies, recipient lists, and restricted deployment packets
  - team location addresses and access details (5.6) — a roster of shelter and EOC addresses is more sensitive than any single member record, and its visibility should default to team managers
  - live member presence (5.19) — who is tagged in, at which place, right now. This is the most sensitive real-time data in the module: it states a named person's current physical whereabouts, which the static roster never does. Default visibility is team staff plus the people on that board, it never appears in a public net report or any other public output, and it is last-confirmed whereabouts rather than live location tracking

### Required Controls (baseline)

- Enforce RBAC on all team/member endpoints.
- Encrypt data in transit.
- Encrypt high-sensitivity fields at rest.
- Capture audit logs for privileged data changes.
- Implement least-privilege defaults for visibility.
- Classification never grants public access: even a callsign/capability can reveal private team membership. Discoverability of a team does not make its roster public.
- Provide field-level roster disclosure choices and separate limited directory, staff roster, and operational plan exports. Preview recipients/fields before distribution; a private field must not leak through a public map, report, or emailed attachment.
- Record consent/preferences and their source for both self-service and manager-assisted records. Recheck preferences when sending; a historic "okay to text" import is not blanket permission for every type of notification.
- Include encryption/key management, backup access, private attachment storage, and recovery procedures in the implementation design; encryption must account for required search without logging raw sensitive values.
- Audit imports, merges/claims, status transitions, privilege changes, verification, plan approval, and bulk exports from the first roster release. Avoid copying sensitive payloads into ordinary application logs.
- Audit asset ownership changes, containment/manifests, custody transfers/corrections, service, retirement, and reservations from the asset release. Restrict detailed asset exports and lookup tags; routine net reports should not expose a member's equipment inventory or home storage location.
- Audit callout authorization/audience/revisions, consent and suppression, delivery/response transitions, procedure adoption, evaluator sign-offs, and personnel release. Minimize message content in audit/diagnostic logs. Disclose external SMS processing and printed/offline packet limitations before release.
- Audit every policy-register change with its previous value, the deciding member, and the date, from the first roster release. These are the team's governance record and section 5.18 exports them as a local SOP; a setting that changed with no attribution cannot be defended after an incident. Keep the doctrine hint catalog outside team-writable storage so a quotation cannot be edited into a claim its source never made.
- Audit tag board opening and closing, every assisted tag with its recorder and channel, and any acknowledged close that left people tagged in. Retain the participation total longer than the whereabouts detail: the hours are what reporting needs, and the positions are the sensitive half with no downstream consumer. **Do not set the hours-retention period from this project's own convenience.** Where a served agency uses those hours to document a grant match, federal award records run three years from submission of the final expenditure report rather than from the event, and an audit or litigation hold extends that with no signal that reaches this application. The obligation is the agency's, but an automatic purge on an anniversary of the event can still destroy the source of somebody else's financial record; make it a team policy set with the agency (section 5.20), not a default this project chose.

- Audit every document issued to a served agency, and retain what was rendered alongside the records it was rendered from. A re-export either reproduces the issued copy or is visibly a revision; it never quietly produces a second original, and a correction made afterward never rewrites the copy the agency already holds. The same rule covers documents received from an agency, which are retained as received with their source and edition rather than normalized into this application's formatting. The roadmap's Incident Operations Log entry owns this mechanism; phase M6's plan versioning and issued snapshots reuse it rather than defining a second one.

### User Rights and Lifecycle

- Data export for user-owned profile data.
- Separate team departure, historical archiving, account deletion, and anonymization workflows. A historical roster is not permission to retain every contact/address/evidence field indefinitely.
- Retention schedule for applications, member contacts, certificates, imports, audit records, and plan snapshots must be defined before release. Minimize or remove personal details when no longer needed while preserving required operational records under the agreed policy.
- Reconcile offboarding/anonymization with existing closed-net and issued-plan records explicitly; no automatic rewrites of filed communications logs. Document retained fields, access, and backup expiry.
- Include custody/service records and handoff manifests in retention planning. Resolve outstanding loans during offboarding; retain the minimum recovery/history information needed without preserving unrelated profile fields indefinitely. Current location means last confirmed whereabouts, not live GPS tracking.
- Offboarding removes pending callout eligibility, suppresses queued notifications, and transfers open procedure/callout/recovery responsibilities. Retain required consent/withdrawal evidence separately from routine message content, with restricted access and an agreed retention policy.

### Privacy Policy Checklist

- What data is collected.
- Why each class of data is collected.
- Who can view each class of data.
- Retention, deletion, and anonymization behavior.

## 9. Build vs Buy Notes

- VolunteerHam and HamClubOnline remain comparison candidates; their current features and migration/export options have not been evaluated for this expansion.
- The case for an in-app module is direct use of ECTLogger participation, radio capability/coverage data, and communications planning under one permission model. The first release must demonstrate that advantage while replacing the stale spreadsheet.
- Use a small roster pilot to validate adoption and maintenance cost before committing to the full planner. External membership-system synchronization remains outside the initial scope.

## 10. Execution Plan (Proposed)

This replaces the earlier five-milestone outline. Security, auditability, import safety, and data lifecycle are part of the first usable roster, not deferred to a final hardening milestone. Estimates should follow discovery; no dates or revision numbers are committed here.

> **Naming, to avoid a collision that will otherwise cause real confusion.** The phases below are **M0 through M6 plus M1A, M1B, M3A, and M3B, phases of this module**. They are not the repository's roadmap tiers, where "Milestone 2" is the tier that contains this entire module. When referring to one of these outside this document, write "Teams phase M3", never "Milestone 3". The delivery-phase column in section 5.11 uses the same M-labels and means the same thing.

### Phase Overview, Dependencies, and Model Assignment

`docs/ROADMAP.md` assigns each item a recommended model tier so work can be delegated to the cheapest model that can do it safely. This module is large enough that one tier for the whole thing wastes money on the mechanical parts and risks the hard parts. The assignment below is per phase, and follows one principle:

> **Opus writes the schema and the invariants. Sonnet builds against them. Haiku fills in repeated instances of a pattern that is already established and verified.**

Concretely, the expensive judgment in this module is concentrated in a small number of places — the privacy boundary, identity matching, custody concurrency, consent-at-send, and time attribution. Everything else is CRUD, forms, tables, and exports against patterns this codebase already has, which is Sonnet's tier. Several deliverables are genuinely mechanical once their shape is fixed (a blank CSV template for a settled column list, one more saved view against a working filter engine, one more form mapping against a working builder), and paying Sonnet rates for those is waste.

**The per-package breakdown lives in the roadmap, not here.** [`docs/ROADMAP.md`](../ROADMAP.md) carries the packages that aren't built yet, under this module's entry (the built ones were pruned when Teams shipped, and are in git history): numbered packages small enough for one sub-agent in one sitting, each with its model, its thinking level, the sections it needs to read, and the review gates as packages of their own. That index is deliberately downstream of this document — the exit criteria below remain authoritative, and where the two disagree, these criteria win.

| Phase | Delivers | Depends on | Model |
|---|---|---|---|
| M0 | Discovery: data dictionary, permission matrix, sample import, pilot scenarios, form/report checklist | Nothing. Can start immediately and in parallel with roadmap prerequisites | Human conversation with **Opus**. Not an implementation task, and not delegable to a cheaper model — its output is the spec every later phase is measured against |
| M1 | Team/unit records, membership lifecycle, scoped grants, manager-created records, audited claims, **and the section 5.20 policy register with its defaults** | Alembic (done 2026-12-06); UTC hardening | **Opus** for the schema, the team/unit privacy boundary, the permission helper, and the register (every setting it names is already being defaulted by the code that creates a team, so it is schema, not configuration UI). **Sonnet** for navigation, roster, detail views, and CRUD against that helper. **Opus review gate before merge** |
| M1A | Tag board: presence occasions, tag in/out, places, live view, guarded close, participation export | M1 only. Not M2, M3, M3A, M3B, Events, or the planner | **Opus** for the presence state model and its relationship to the canonical actual-time sources — the tag/check-in/shift triple-count is a reporting landmine that costs nothing now and is expensive to unpick after M4. **Sonnet** for the board UI, tagging actions, live updates, roster picker, and exports |
| M1B | Guided team setup, the doctrine hint catalog, policy decisions with rationale, and the SOP-draft export | M1 for the register. Not M1A, M2, or anything after | **Sonnet** throughout: a stepper over an existing settings table, a read-only catalog, and a decision log are patterns this codebase has. **Haiku** for additional hint entries once the first few are written and their four-strength shape is verified — this is the module's clearest example of repeated instances of a settled pattern. **Opus** only if the SOP export grows disclosure rules, which is a privacy decision rather than a form |
| M1C | Section coordinator tools (5.23): county information sheets, section directory, EOC stations, section calendar, opening status report, exercise year, Form 4 roll-up | M1 for the sheets and directory; M3 for capabilities; M1A and M1B for meetings; M4 for exercises and the roll-up | **Opus** for the share boundary, EOC stations and roll-up; **Sonnet** for the rest; **Opus review gate** on section reads |
| M2 | Intake, progressive profile, assisted maintenance, CSV import catalog, freshness/reminders | M1 | **Opus** for the import engine: identity matching, idempotent re-import, blank-means-unknown, reversal semantics. **Sonnet** for intake forms, profile editing, reminder wiring, batch history UI. **Haiku** for blank/example CSV files and field guides once columns are settled. **Opus review gate on the commit path** |
| M3 | Training catalog and review, task books, station configurations and capabilities, station tests, roster search | M1, M2 | **Opus** for the capability/configuration data model and AND/OR match semantics — this is the piece most likely to be built as unrelated checkboxes and then be wrong forever. **Sonnet** for catalog CRUD, training calendar, saved views, filters, exports. **Haiku** for additional saved-view definitions once the filter engine works |
| M3A | Asset register, kit manifests, custody, maintenance schedules, SWR sweeps, operating guides | M1, M3 equipment records; named locations pulled forward from M4 | **Opus** for containment, custody state, and the checkout/transfer transaction (concurrent checkout of one kit is a correctness problem, not a UI one). **Sonnet** for registration, manifests, maintenance tasks, sweep metadata, queues, guides. **Opus review gate on the handoff transaction** |
| M3B | Procedures, agency records, PACE cards, alert stages, manual callouts; then optional SMS | M1, M2 | **Sonnet** for procedures, PACE records, alert stages, manual callout recording, and PACE-first frequency ordering (established UI and read patterns). **Opus** for the SMS provider work: consent model, check-at-send, webhook signature validation, suppression mapping, delivery-versus-acknowledgment. **Opus review gate on the webhook handler**, same reasoning the roadmap already applies to the Ko-fi donation webhook |
| M4 | Net/team association, participation attribution, reporting periods, report adapters, coverage rollups | M1; M1A or M3A or this phase for named locations; M1A tag durations if it shipped | **Opus** for the attribution rule: effective dates, double-count avoidance across linked net/session/shift/tag records, reporting-period and timezone boundaries. This is time handling, which the roadmap already places in the Opus tier. **Sonnet** for adapters, exports, drill-downs, coverage rollups and maps |
| M5 | Plan context, objectives, requirements, candidate matching, equipment reservations, packets, accountability | M3, M3A, M3B radio foundation, M4 for coverage, and the Events posts/shifts workflow | **Opus** for the reservation conflict model across physical dependency sets — the same class of problem as M3A checkout and it should reuse that answer, not invent a second one. **Sonnet** for planner wizard, packets, checklists, and the Events wiring |
| M6 | Reviewed ICS-202/204/205/205A package, plan versioning and approval, after-action and improvement actions | M5; Events form builders | **Sonnet**, reusing the Events builders rather than writing new ones. **Haiku** for additional form field mappings once the first form is built and its pattern verified. Opus only for the plan distribution and disclosure policy, which is a privacy decision rather than a form |

**The Opus review gates, in one list.** These are the points where a cheaper model's work must not merge unreviewed, because the failure is silent and the blast radius is wide:

1. **M1** — the team/unit permission helper. A scoping bug here exposes a private roster and nothing in the UI will show it.
2. **M1A** — the presence state model, specifically its relationship to `CheckIn` and to the canonical hours sources. The tag/check-in inference and the tag/shift/check-in triple count are both invisible until a coordinator's report is already wrong or a person is already missing.
3. **M2** — the import commit path. Getting blank-means-unknown or re-import idempotency wrong corrupts the roster it was meant to rescue, and the source spreadsheet may be gone by the time anyone notices.
4. **M3A** — the checkout/transfer transaction. Two successful concurrent checkouts of one kit is a real-world accountability failure, not a display bug.
5. **M3B** — the SMS webhook and the consent check at send time. Inbound webhooks are an attack surface, and sending to a withdrawn consent is the one failure in this module with regulatory consequences.
6. **M4** — participation attribution. Wrong numbers in a coordinator's report are worse than no numbers, because they are believed.

**Standing rules for any model working in this module**, cheap or otherwise. These exist because they are the assumptions a model reading only its own phase will otherwise make:

- **Never invent a fact to fill a blank.** Unknown, declined, stale, unverified, failed, and explicitly-incapable are distinct states throughout this document, and collapsing any of them into a default is the single most common way to make this module dangerous.
- **Never let one workflow grant another's authority.** Import does not grant membership. Membership does not grant NCS. A title does not grant application permission. A callout permission does not authorize deployment. Delivery does not mean acknowledgment. Acknowledgment does not mean availability, and none of them means presence — a tag is entered, never inferred. A doctrine hint grants and gates nothing at all: it is a quotation, and the moment it is consulted by a permission check the app has started enforcing another organization's policy on teams that never adopted it.
- **Reuse before adding.** Events owns shifts and hours. `Frequency` rows are shared. `CanHearReport` owns RF observation. The traffic system owns messages. The section 5.19 tag record owns presence, and the section 5.17 planner extends it rather than starting a second ledger. A second table for any of these is a defect, not a feature.
- **Stop at the phase boundary.** If a phase's spec requires a record a later phase owns, raise it rather than creating a thin version that will have to be migrated.

### User Story Traceability

Every story in section 4.1 is accepted in exactly one phase (a few are split where the story genuinely spans two). This table exists so completeness can be checked mechanically rather than by rereading the exit criteria; the criteria themselves remain authoritative.

| Phase | Stories accepted |
|---|---|
| M1 | TM-03, TM-05, and the roster/identity portions of TM-04, TM-06, TM-11 |
| M1A | TM-39, TM-40, TM-41, TM-47, TM-48, TM-49, TM-50; TM-42 is designed here and verified in M4. TM-48 and TM-49 adopt the incident record the roadmap's Incident Operations Log item delivers, and add the team participation join to it |
| M1B | TM-43, TM-44, TM-45, TM-46 |
| M2 | TM-01, TM-02, TM-09, TM-10; TM-36 begins here and completes incrementally per template |
| M3 | TM-04, TM-06, TM-07, TM-08, TM-16, TM-25, TM-29, TM-30 |
| M3A | TM-18, TM-19, TM-20 (present custody), TM-32, TM-37, TM-38 |
| M3B | TM-22, TM-23, TM-24, TM-35, and the procedure-handover portion of TM-28 |
| M4 | TM-15, TM-33, and the verification of TM-42 |
| M5 | TM-12, TM-13, TM-17, TM-21, TM-26, TM-27, TM-31, and the reservation-dependent portion of TM-20 |
| M6 | TM-14, TM-34, TM-51 (its master channel records come from M3B), and the remaining continuity cases of TM-28 |

**M1 through M3 are the membership MVP.** They are independently useful, they replace the spreadsheet, and nothing after them is required for that outcome. **M1A is the cheapest operationally useful thing in the module** — it needs only M1, and it turns a roster into something a team can run an activation with. **M1B is the cheapest useful thing for the person standing the team up**, and it is almost entirely content and forms over a register that M1 already had to build. M1A, M1B, M3A, and M3B are each independently shippable and depend on none of the others. M5 and M6 are the only phases that require the Events module.

### M0 — Validate Workflow and Data Contracts

- Walk through a new application, annual update, EC report, and staffing request with Brad and, if available, Joel/an NH EC. Request a walkthrough or anonymized report examples for the unreviewed reporting interface; its absence need not block the Maine pilot.
- Start the local procedure adoption register from WSSM version 09.25 and the York/Strafford references. Confirm agency authority, program eligibility, current channels, local course/task-book rules, and source discrepancies; obtain an approved radio rendezvous plan and identify deputies.
- Confirm the dictionary: non-ham code legend, compound band cells, local deployment levels, organizational hierarchy, and required launch reports.
- Inventory the two EMA office setups, trailer, and backpack kit with their actual owners/custodians. Confirm which accessories need individual tracking, expected manifests, loan/handoff authority, and readiness checks; record Brad's personal examples without assuming model specifications.
- Review the GMARES references for local adoption: select initial digital paths/tests, seasonal/prestorm templates, guide reviewers, and resource permissions. Obtain an anonymized NH timecard example and confirm category/rounding rules before claiming adapter compatibility.
- Agree field ownership, status transitions, evidence/qualification rules, consent, retention, support access, and pilot success targets. Draft the mobile onboarding and coordinator roster screens.
- Confirm Events readiness and agree the candidate/assignment interface, including manager-maintained people without callsigns. Identify exact form editions and required local attachments before building exporters.
- Review schema tooling, timezone conventions, search/index strategy, and self-hosting requirements against current code at implementation time. Do not assume roadmap database work has shipped.
- For optional SMS, decide registered sender/account/service ownership, team isolation, consent wording/evidence, phone verification, message purposes, opt-out mapping, budgets, delivery expiry, and radio/phone fallback. Verify current Twilio requirements without enrolling live contacts during discovery.

**Exit:** reviewed data dictionary, permission matrix, sample import/mapping, pilot scenarios, and prioritized report/form checklist. Unresolved local fields have a safe raw-value holding path; critical privacy and identity decisions are resolved before real data is stored.

#### M0 Exit for M1 (2026-12-08)

Brad approved starting M1 on 2026-12-08. M0's outputs that M1 needs are settled below. The rest of M0 (the asset inventory, GMARES references, NH timecards, Events readiness, SMS) moves to the phase that needs it and does not gate M1.

- **Data dictionary:** [TEAM-ROSTER-DATA-POINTS.md](TEAM-ROSTER-DATA-POINTS.md), from Brad's roster spreadsheet and the December 2026 additions. Importing the spreadsheet is M2.
- **Pilot:** Cumberland County ARES (Maine), linked to a Maine section team (section 5.22). The test instance also carries a US CERT team and a Canadian ACS team, so country and program never get assumed.
- **Permission matrix for M1:** section 7, limited to these grants: team administrator, roster manager (scoped to a unit), and member. Plus section leadership through the link (5.22), an applicant, and a signed-out visitor. Training reviewer, planner, asset manager and callout grants arrive with their phases, as new grant kinds, not new tables.

**Decisions (Brad, 2026-12-08):**

1. **Team contact email.** A member with an account starts with "same as my sign-in address": their team email follows `User.email` and changes when it does. The member can switch to a different address for the team. A lead's edit changes only the team copy, never the sign-in address (5.3). Only the member can switch a record to the sign-in address, and an application that keeps Contact private makes a record with no address. Phone and okay-to-text and okay-to-call are team-only (accounts have no phone). Name, callsign and GMRS callsign come from the account for a member who has one; the team holds its own copy only for a record with no account.
2. **Site administrators.** An admin has no access to any team by role. In admin mode, an admin gets read-only support access to a team, and every read is written to the activity log. Admin mode never grants a write: changing a team's records takes a grant on that team.
3. **Discovery.** A new team is hidden. Its administrator can turn on discovery, which lists the team and opens its application page. Neither setting shows the roster.
4. **Review.** These changes wait for staff review: membership stage, a title or appointment, the EMA unit number, and training verification. The member keeps these without review: contact details and sharing choices, deployment willingness, stations and equipment, skills, and other memberships. A member marking themselves unavailable or unwilling takes effect at once (5.8).

### M1 — Team and Membership Foundation

- Add team/unit records, scoped grants, membership/application lifecycle, and history with additive migrations compatible with both upgraded and fresh installations.
- Deliver Teams navigation, discovery/privacy settings, a basic roster, member details, and manager-created records without accounts. Keep unit delegation and organizational titles separate.
- Establish served-agency/procedure references, general-team versus program eligibility, and distinct delegated callout/custodian/evaluator permissions. Record an owner/deputy for the inherited manual and agency relationship.
- Implement audited record claims, field-level read/write checks, lifecycle suppression, concurrency checks, and core export/retention controls.
- Build in existing backend router/permission patterns and frontend page/component patterns; no separate authentication service or independent frontend application.

**Exit:** two test teams and multiple units prove isolation; interested, trainee, active, reserve, home-based, and historical records all work, and no team action changes unrelated account/net permissions. Exercise the roster/identity portions of TM-03 through TM-06 and TM-11, including changed/shared callsigns and ambiguous claims; full saved-view and matching acceptance follows in M3.

### M1A — Tag Board and Presence Accountability

**Model:** **Opus** for the presence state model and its relationship to the canonical actual-time sources. **Sonnet** for the board UI, tagging actions, live updates, and exports. Full phase detail, exit criteria, and validation cases are in [Activation, Tag Board, and Callouts](TEAM-ACTIVATION-CALLOUTS.md).

Depends on M1 alone, and delivers the shortest path from "we have a roster" to "we can run an activation with it": who is where, with no net, no event, no plan, and no radio. Accepts TM-39 through TM-41; TM-42 is verified when M4 ships.

### M1B — Guided Setup, Policy Register, and Doctrine Hints

**Model:** **Sonnet** for the setup stepper, the catalog reader, the decision log, and the SOP-draft export. **Haiku** for additional hint entries once the first few exist and their shape is verified. The register schema itself is not here — it belongs to M1, because a per-team setting introduced after teams exist is a migration plus a guess at what every existing team meant.

**Depends on M1 only.** Not on M1A, M2, or anything later. It can ship before or after the tag board; if it ships after, the who-may-open-a-board setting is already in the register waiting to be surfaced, which is the likeliest first thing a real EC will want to reconsider.

- Setup covers the section 5.20 register in a skippable, resumable stepper, and the deputy or successor record comes first. Every step is re-enterable later, and an EC who never opens setup leaves a working team on safe defaults.
- Seed the doctrine hint catalog from the sources in section 5.20, each carrying source, edition, review date, applicable profiles, and one of the four strengths. Seed the section 5.16 training catalog from the July 2025 ARES Plan levels, and record the known IS-200/IS-800 edition conflict as a visible conflict rather than resolving it silently.
- Record each decision with its value, the responding hint where there is one, the deciding member, the date, and optional rationale. A decision to differ is a first-class outcome and must not read as incomplete setup.
- Scaffold the Quick-Start plan against the section 5.14 served-agency and PACE records: served agency, expected frequencies, how each is used, required liaisons, and station priority. Scaffolding is not adoption; the local adoption workflow in section 5.18 still governs.
- Export the decision set as a draft local SOP. It is a starting document for the EC to edit and adopt, and the product must not describe it as a completed SOP or as evidence of compliance with any cited source.
- Offer the span-of-control suggestion when a unit exceeds the NIMS guideline, once, as a suggestion. Never a validation error.

**Exit:** TM-43 through TM-46 pass. A team created without ever opening setup behaves identically to one that completed it, with the same defaults, and the register shows every value either way. A hint whose source delegates the decision renders visibly differently from one whose source requires it, and no hint of any strength can be made to block a save, disable a field, or change a permission outcome — verified by attempting each. A team on the `none` profile sees no ARES hints anywhere in the product. Changing a setting a year later produces the same decision record as choosing it during setup, and the previous value is retained with its attribution. The SOP export names its sources and their editions, and claims compliance with none of them.

### M1C — Section Coordinator Tools

Section 5.23. Packages are in the roadmap's Build Plan and can ship one at a time; each names what it waits for.

**Exit:** with three linked counties, one county the section keeps itself, and one vacant county, the directory and workbook show all five and say which is which. Every field on the SEC's December 2026 form is on the sheet or recorded as left out on purpose. Turning a share off removes it from the page, the workbook and the calendar feed. A month with one county missing produces a Form 4 total that names the missing county. A county that has not reported on the opening status board shows "Not heard".

### M2 — Onboarding, Spreadsheet Import, and Freshness Pilot

- Add short self-service intake, progressive profile editing, saved drafts, optional invites, and manager-assisted update/confirmation.
- Deliver the three-tab CSV mapping/preview/reconciliation flow and typed local fields. Imported training/capability values remain reported/unreviewed until their review steps ship.
- Establish the section 5.11 import catalog, versioned blank/example CSV downloads, field guides, source/reference keys, private batch history, dependency validation, correction downloads, and safe retry/reversal. Ship staff/member, unit, and staff-appointment templates first; verify that imported titles cannot grant access or bypass appointment review. Clearly distinguish staged legacy fields from supported structured importers.
- Add last-confirmed indicators, review queues, configurable reminder delivery using existing email patterns, and phone/paper follow-up tracking. Collect optional SMS consent only against the approved notice/process; provider sending belongs to M3B and does not block this roster release.
- Ship basic scoped roster exports, onboarding status metrics, and disclosure previews; document how to cut over and export data back out.

**Exit:** TM-01, TM-02, TM-09, and TM-10 pass with realistic de-identified pilot data. All columns/rows reconcile, re-import is repeatable, conflicting edits are visible, and a member and an assisting manager complete the same update flow. A limited roster pilot can begin; full spreadsheet retirement waits for M3 search/training acceptance.

TM-36 is accepted incrementally in each template's delivery phase. A coordinator can download the blank/example files and field guide, import synthetic related records, correct a rejected row, and re-import without duplication. Validate quoted/multiline text, leading-zero identifiers, ambiguous dates, unknown template versions, unresolved references, partial batches, concurrent edits, unauthorized fields, and spreadsheet-safe correction exports. Completion of the full template catalog follows M4, not the first roster release.

### M3 — Training, Readiness, and Capability Search

- Add the training catalog/records/reviewer workflow and structured station configurations, digital functions, power, availability, and task requirements.
- Add adopted task-book definitions/sign-offs, local additions/equivalencies, mentor assignments, and the lightweight training calendar with net/exercise links. Preserve course/version differences and separate attendance from verified practical proficiency.
- Deliver station test history and path-aware matching, plus reusable digital-exercise templates and attributed learning links. Exercise reported/self-tested/reviewed states, failures, changed configurations, and RF versus Telnet/gateway/peer-to-peer distinctions. Reuse existing net/traffic records; full incident planning is not a prerequisite.
- Add progressive personal equipment entry and Home / Vehicles / Deployable views with shared physical-item references, explicit power/QRP constraints, accessory dependencies, and removal/setup/restoration requirements. Reuse the same item/configuration design for the team asset phase.
- Convert accepted imported values through reviewed mappings; keep unresolved composite values visible for follow-up.
- Add training, personal equipment, configuration/link, and capability CSV templates/importers to the shared catalog; verify references without splitting one shared radio into duplicate assets.
- Deliver Joel's saved category views, the home-based and trainee views, AND/OR capability filters, match explanations, and scoped readiness exports.
- Measure search response on the expected pilot roster size and add indexes based on representative queries, without duplicating source records in a second search database by default.

**Exit:** TM-04, TM-06, TM-07, TM-08, TM-16, TM-25, and the first five section 5.10 scenarios pass, including counterexamples (home/mobile mismatch, unknown band, stale verification, historical member, and shared equipment). Brad's example shows one FT-991A across alternative configurations, a separate QRP setup, truck equipment, and shared deployable antennas/mast. ECs can approve cutover of roster/training/capability maintenance; existing monthly reporting remains until M4 reconciliation. **M1–M3 are the membership MVP**, independently useful before planning ships.

TM-29, TM-30, and section 5.10 scenarios 9–10 also pass: a synthetic message exercise produces task/path evidence without granting automatic qualification, and a newer failure or material setup change remains visible despite an older success.

### M3A — Team Asset Register and Custody

**Moved to [Assets, Kits, and Custody](TEAM-ASSETS-CUSTODY.md).** Deliverables, model assignment, exit criteria, and validation focus live there. Depends on M1 and the M3 equipment records, with named locations pulled forward from M4. Accepts TM-18, TM-19, TM-20 (present custody), TM-32, TM-37, TM-38.

### M3B — Procedures, Radio Callout, and Optional SMS

**Moved to [Activation, Tag Board, and Callouts](TEAM-ACTIVATION-CALLOUTS.md).** Depends on M1 and M2; independent of assets, the tag board, and Events. Accepts TM-22, TM-23, TM-24, TM-35, and the procedure-handover portion of TM-28.

### M4 — Participation, Coordinator Reports, and Coverage

- Add authorized net/schedule-to-team association on every creation path and effective-date-aware participation attribution.
- Deliver reporting periods, drill/real-world activity distinctions, reviewed manual history, ARES/EMA preparation adapters, and source drill-downs. When Events actual hours are available, consume them through its reporting contract.
- Implement the approved NH timecard mapping as a selectable adapter, including off-air activity and export-only rounding. Preserve source precision and explicitly reconcile linked session/net/shift/tag activity rather than summing duplicate records.
- **Consume M1A tag board durations as a third canonical actual-time source** if that phase has shipped. One person at the EOC, checked into the net, on an Events shift is one contribution with three recorded durations; the adapter picks one and shows which, and TM-42 is verified here.
- Add the historical participation/manual-activity CSV template and reviewed import, preserving source precision and checking overlaps with existing activity before including records in totals.
- Implement section 5.6 coverage rollups/maps/exports from existing per-net observations, reusing the named team locations introduced in M1A or M3A (or delivering that shared foundation here if M4 proceeds first). Protect precise home/site data and show path recency/direction.

**Exit:** TM-15 and TM-42 reconcile to manually calculated samples, including membership transfers, multi-unit membership, overlapping net/shift/tag participation, missing actual hours, and timezone boundaries. Coverage fixtures show one-way, two-way, stale, and untested paths without inventing confirmation. Coordinator acceptance is required for each claimed report mapping.

TM-33 passes for an approved NH sample with fractional durations, off-air mentoring/maintenance, mixed activity categories, and overlapping source links. Changing export rounding does not change recorded hours or another program's report.

### M5 — Incident/Drill Requirements and Staffing Integration

**Moved to [Incident and Drill Planner](TEAM-INCIDENT-PLANNER.md).** Depends on M3, M3A, the M3B radio/procedure foundation, M4 for coverage, and the Events posts/shifts workflow. Accepts TM-12, TM-13, TM-17, TM-21, TM-26, TM-27, TM-31, and the reservation-dependent portion of TM-20.

### M6 — Reviewed ICS Package and Exercise Results

**Moved to [Incident and Drill Planner](TEAM-INCIDENT-PLANNER.md).** Depends on M5 and the Events form builders. Accepts TM-14, TM-34, and the remaining continuity cases of TM-28.

### Release and Validation Checklist

- Use de-identified fixtures for review and testing; do not seed NH/Maine member data into shipped migrations or fresh installations.
- Test permission boundaries through direct API requests, exports, attachments, search counts, maps, and live updates; include revoked grants and altered team/unit identifiers.
- Verify claimed-record collisions, import reversals with later edits, simultaneous profile edits, status transition history, consent withdrawal, and suppressed historical outreach.
- Test matched capability tuples and missing evidence rather than only individual filter controls. Include band/service/mode compatibility, time-window conflicts, and equipment shared by multiple candidates.
- Verify one item across home/deployable setups, power/QRP constraints, parent/component checkout and reservation races, partial returns, in-transit custody, missing assets, manifest substitutions, repair, decommissioning with retained location/disposal, and member offboarding with an outstanding loan. Ensure changes invalidate affected capabilities and preserve historical manifests.
- Test SMS consent changes at queue/send boundaries, invalid webhook signatures, account/sender mismatches, duplicate/out-of-order callbacks, shared/recycled numbers, expiring/superseded alerts, cost limits, and uncertain submission. Verify radio/phone fallback and that no phone list or private reply leaks into public net views.
- **Test tag/check-in independence in both directions on every release that touches either.** A check-in on a net linked to an open board must create no tag; a tag on a board linked to an active net must create no check-in, no ICS-309 row, and no change to the net's public report. Closing either one must leave the other untouched, and no path anywhere may automatically tag someone out.
- Test task-book version changes without erasing sign-offs, approved versus draft procedures, owner/deputy handover, packet disclosure/expiry, missed arrival/welfare follow-up, and release/return independently of net closure. Rehearse the chosen PACE transitions with app connectivity absent.
- Reconcile report/export calculations and source attribution. Test period boundaries, actual/planned-hour separation, and stable issued-plan/closed-net history.
- Test configuration-specific evidence after failed tests/equipment changes, Telnet versus RF matching, guide revision/disclosure, staged checklist blockers, and after-action retest links. Validate NH adapter rounding without mutating source durations or duplicating off-air/net/event participation.
- Test maintenance recurrence and timezone boundaries, event-trigger deduplication, missing usage readings, early/late completion, deferral history, failed-test handling, and scoped reminder/attachment access. Preserve sweep context and original evidence through component replacement, CSV re-import, and schedule changes.
- Check fresh install and upgrade paths, backup/restore, private evidence storage, retention operations, mobile/keyboard accessibility, and usable performance on the pilot's roster.
- **Test every outbound-notification path on beta with beta's existing email guards left in place.** Beta holds a copy of production's database, so its rows carry real operators' real addresses. Reminders, review requests, invitations, digest mail, and callout notices are all new senders introduced by this module, and each one is a new way to mail a real person from a test. Verify them against logged no-op sends and the local suppression list; never enable outbound email on beta to check that a Teams notification "actually works". The same applies doubly to the SMS provider in M3B, whose pilot is explicitly a simulated provider with synthetic recipients.
- **Run the real-data smoke test before promoting any phase whose correctness rests on a data-shape assumption** — and this module is full of them (at most one current membership per user per team, at most one open tag per person per board, at most one current parent container per item, exactly one current assignment per asset, a resolvable identity per import row). Synthetic fixtures are built by the same person who holds the assumption, so they cannot disprove it. Import the real function, run it across every relevant row already in beta's database, collect exceptions rather than stopping at the first, and repeat against production's own copy before restarting production. The pattern and the incident that established this rule are in `.github/copilot-instructions.md`.
- Ship member and EC/AEC guidance with each release: onboarding/assisted entry, import, privacy/delegation, readiness search, and later planning. Update README, the documentation site's audience paths, DESIGN, DEVELOPMENT, PRIVACY, ROADMAP, and CHANGELOG when corresponding behavior actually ships. Coordinate the Events concept update before implementing shared contracts.
- At each pilot checkpoint, compare the section 2 measures and gather coordinator/member feedback. Keep an export-based exit path; do not require the advanced planner for membership adoption.

## 11. Open Questions

These are discovery questions, not blockers to maintaining this concept. Defaults elsewhere in the document apply until reviewed; do not invent definitions for unknown source data.

### Before a Real Roster Pilot

- Door, IaR and Shirts were answered by Brad's December 2026 list ([TEAM-ROSTER-DATA-POINTS.md](TEAM-ROSTER-DATA-POINTS.md) section 2); IaR is the I Am Responding app. What do the non-ham Y/F/G/M values mean? Which need restricted visibility, and which are still useful?
- What deployment levels and task qualification rules do Maine and NH use? How do they distinguish course completion, local authorization, supervised training, and current availability?
- Is NH best represented as one team with scoped section/district/county units, or separate teams? Brad confirmed separate county teams linked to a section team for Maine (section 5.22, 2026-12-08); confirm it fits NH too. What can each EC/AEC see and edit, and who grants delegation?
- Does a private team hide its existence or expose a membership-request page? Default to hidden unless the team chooses discovery; neither option exposes the roster.
- Which profile fields require staff review, and what exceptional platform support access is acceptable? Which records/attachments must be retained, minimized, or removed, and when?
- What reports does Joel's EC interface produce, and which ARES/EMA columns, reporting timezone, attribution rules, and export formats are mandatory at launch?
- What source identifiers can safely join Brad's three tabs? How should conflicts and shared accounts/contact methods be resolved by the coordinator?
- Which parts of the inherited WSSM manual remain adopted, who can approve updates with the EMA, and who serves as backup for activation, document ownership, and training review?
- Should a team ever *drive* a schedule's NCS rotation, rather than only offering candidates for it? Section 5.4 deliberately answers no for now. Test that against how Brad and Joel actually staff a recurring net: if the rotation and the roster are maintained as one list in practice, the narrow boundary creates duplicate upkeep, and the alternative needs designing rather than discovering mid-build.
- For a deployment with a single team, which surfaces should hide the team dimension entirely, and does anything break when a second team is later added to an instance that has been running as one?

### Before an Activation, Asset, or Planning Pilot

Each child document carries its own list, because each is answered by different people and needed at a different time:

- **[Assets, Kits, and Custody](TEAM-ASSETS-CUSTODY.md)** — ownership and authorization for each office/trailer/kit component, individual IDs versus counted checklists, home storage and recall expectations, direct holder-to-holder transfer, personal-gear loan policy, guide authorship and review, and approved maintenance intervals and sweep acceptance criteria.
- **[Activation, Tag Board, and Callouts](TEAM-ACTIVATION-CALLOUTS.md)** — approved monitored channels and PACE transition rules, who may open and close a tag board, whereabouts retention, whether a board references an alert stage at all, the en-route state, SMS sender ownership and spending limits, radio and telephone follow-up preferences, and which seasonal and prestorm stages are locally adopted.
- **[Incident and Drill Planner](TEAM-INCIDENT-PLANNER.md)** — ICS editions and distribution rules, standby versus routine availability, how shared equipment and trainee supervision constrain staffing, RF path recency for a given exercise, host-site expectations, relief and release authority, and the staffing horizon.

### Before Planning and Wider Rollout

These remain hub questions because their answers change records, permissions, or privacy defaults that every phase reads:

- Which team location details may ordinary members see? Default precise addresses/access details to need-based staff access; review the use of generalized map locations. This now also governs the tag board, whose places are the same records seen live.
- Will mutual aid need explicitly shared locations, qualifications, or availability? Keep separate teams isolated until a sharing contract is agreed; duplicate local location records are acceptable initially.
- What freshness intervals and follow-up cadence work for volunteers? Validate the six-month pilot proposal rather than assuming all data expires together.
- Which training cadence, task-book edition/local overrides, evaluators, and practical objectives should the first annual plan adopt? Neighboring schedules are examples until locally confirmed.
- Which digital paths and receipt/delivery criteria count as evidence, and which external training resources may be linked versus reproduced?
- When a report has to pick one duration from a tag, a check-in, and a shift covering the same hours, which source wins by default, and does the coordinator need to see the discarded ones?
- Which doctrine profile does the Cumberland team adopt, and does the section want to supply its own defaults for teams beneath it? A section-level default layer is plausible and is deliberately not designed yet; it would turn the register into a two-level inheritance problem, which is worth doing only if a real section asks.
- How does the hint catalog get updated — shipped with releases, or fetched? Shipping it means a self-hosted instance can quote a superseded edition indefinitely; fetching it means an activation-time dependency on the network, which contradicts everything section 5.14 says about the app not being a prerequisite. The likely answer is shipped plus a visible age, but confirm it before the catalog has many entries.
- Is the SOP draft export actually useful to an EC, or does it produce a document nobody adopts? Test with one real EC before investing in its formatting; the decision log has standalone value regardless of whether the export does.

## 12. Reference Links

Sources below inform the proposed workflows; they are not imported operational settings. Local/provider sources were reviewed 2026-09-15. National references were reviewed during the preceding guidance discussion; recheck editions and local adoption at implementation. Preserve URLs and edition dates even when a source later moves. No external contacts were enrolled or messaged.

### Local Baseline and Neighboring Examples

- [WSSM-ECT resource page](http://www.ws1sm.com/ECT.html) — inherited local entry point and resource index.
- [WSSM-ECT Operations Manual, version 09.25](http://www.ws1sm.com/Forms/WSSM-ECT-ARES-RACES_Ops_Manual_Simple_PDF.pdf) — inherited authority, equipment, training, net, and reporting baseline; confirm current adoption with the EMA.
- [York County Emergency Communications Team](https://k1yem.com/) — EMA-directed team model and inclusive support participation.
- [YCECT Operations Manual, March 12, 2025](https://k1yem.com/wp-content/uploads/2025/03/YCECT-Operations-Manual.pdf) — role structure, alerts, mobilization, checklists, and staged training; source conflicts/incomplete sections are noted in section 1.
- [Strafford County NH-ARES](https://nh-ares.org/strafford.php) — agency missions, radio resources, flexible participation, and introductory education; the user-supplied trailing-slash URL was normalized for retrieval.

### Greater Manchester ARES Practical Resources

Reviewed 2026-09-15. These are reference examples and proposed local adaptations, not a software integration or automatic adoption of another team's procedures. Preserve original authorship; some materials are hosted or linked by GMARES on behalf of others.

- [GMARES](https://gmares.org/) — organization/resource entry point.
- [Winlink training resources](https://gmares.org/winlink-training-resources/) — path-specific learning modules, including internet/Telnet, RF gateway, and peer-to-peer operation; dates vary by module.
- [NBEMS training](https://gmares.org/nbems-training/) — FLmsg/ICS-213, Winlink interoperability, printing, FLamp, and macro exercises.
- [Preparation checklists](https://gmares.org/checklists/) — index of task-book, hurricane, and go-kit resources; verify originating author and edition.
- [Preparing for a Hurricane and ARES Operations, Dave Colter WA1ZCN, 2024](https://gmares.org/wp-content/uploads/2024/08/Preparing-for-a-Hurricane-and-ARES-Operations-2024.pdf) — staged preparation, live station/power checks, availability, and tentative backup/extended staffing.
- [VHF/UHF Go-Box and Base Station, Jay Taft K1EHZ](https://gmares.org/wp-content/uploads/2023/04/VHF-UHF-Go-Box.pdf) — shared home/portable setup example informing configuration-specific operating guides; upload path is not proof of publication date.
- [Forms library](https://gmares.org/forms/) — local reporting and message/activity form examples; confirm agency-required editions independently.
- [NH ARES Timecard v1-6](https://gmares.org/wp-content/uploads/2025/12/NH-ARES-Timecard-v1-6.xlsx) — activity categories and half-hour reporting increments; coordinator review must settle mapping and rounding rules.
- [After Action Report template](https://gmares.org/wp-content/uploads/2023/04/aar_form.docx) — station/operator, notification, power, conditions, message counts, issues, and successes.

### ARES, Preparedness, and Incident Guidance

- [ARRL ARES overview and membership guidance](https://www.arrl.org/ares) — formal program eligibility and links to current program resources.
- [ARRL ARES Plan, July 2025](https://www.arrl.org/files/file/ARES%20Plan%20July%202025.pdf) — quick-start procedures, qualification, agency relationships, and credentialing. Also the Basic/Intermediate/Advanced training ladder and its course lists, seeded by section 5.20. ARRL reviews this document annually, which is why every hint carries its edition.
- [ARRL Official Field Organization Appointment Description, Emergency Coordinator, rev. 4.24](http://www.arrl.org/files/file/2024%20Director%20Workbook/9_2G%20Emergency%20Coordinator.pdf) — EC eligibility, the twelve numbered responsibilities, appointment by the Section Manager, and the monthly report to the SEC. Source for several section 5.20 hints.
- [FEMA/NIMS ICS review document, March 2018](https://training.fema.gov/emiweb/is/icsresource/assets/ics%20review%20document.pdf) — span of control stated as a 1:5 guideline rather than a rule, modular organization, establishment and transfer of command, and the accountability principles including check-in/check-out. Note the terminology collision recorded in section 5.20: NIMS check-in is a section 5.19 tag, not this application's `CheckIn`.
- [ARES Oklahoma, "So You're the ARES County Emergency Coordinator — Now What?"](https://aresok.org/training/nowwhat/) — a local program's startup checklist, cited in section 5.20 as a local example and normative for nobody. Source of the recruit-your-replacement-first guidance.
- [ARES Individual Task Book, version 3.0, July 2024](https://www.arrl.org/files/file/ARES%20Taskbook%20July%202024%20%28improved%29.pdf) — task evidence, evaluator sign-offs, and local additions; reconcile differences with the later plan.
- [ARRL Field Resources Manual, 2019 file](https://www.arrl.org/files/file/Public%20Service/ARES/ARESFieldResourcesManual-2019.pdf) — field reference and preparation templates; older guidance requires local review.
- [Eastern Massachusetts ARES go-kit checklist](https://ema.arrl.org/wp-content/uploads/2018/03/Go-Kit-Checklist.pdf) — equipment, operating supplies, and personal/extended deployment checklist example.
- [CISA Auxiliary Communications Field Operations Guide](https://www.cisa.gov/sites/default/files/publications/AUXFOG%20June%202016%20-%20508%20Reviewed%20-%20Final%20%282-16-17%29.pdf) — preparation, site awareness, mobilization, deployment, and demobilization reference; follow current agency procedures.
- [CISA PACE planning guidance](https://www.cisa.gov/sites/default/files/2024-10/2024_NCSWICPTE_Leveraging_PACE_Plan_Emergency_Comms_Ecosystems.pdf) — communications alternatives, dependencies, switching triggers, and exercises.
- [FEMA mobilization guidance](https://emilms.fema.gov/_is0700b/groups/37.html) — requested/authorized deployment and unrequested-resource concerns.
- [FEMA ICS-221 Demobilization Check-Out](https://training.fema.gov/emiweb/is/icsresource/assets/ics%20forms/ics%20form%20221%2C%20demobilization%20check-out%20%28v3%29.pdf) — release and required checkout sign-offs.
- [Maine EMA response-team guidance](https://www.maine.gov/mema/response-recovery/incident-management/emergency-management-response-teams) — local context for volunteer response, training, and accountability; specific requirements need agency confirmation.

### Twilio Design References

- [Messaging Policy](https://www.twilio.com/en-us/legal/messaging-policy) — sender/purpose consent, identification, and withdrawal requirements.
- [Advanced Opt-Out](https://www.twilio.com/docs/messaging/tutorials/advanced-opt-out) — provider opt-out events and confirmations.
- [Outbound message status](https://www.twilio.com/docs/messaging/guides/track-outbound-message-status) — provider delivery lifecycle/callbacks, distinct from human acknowledgment.
- [Webhook security](https://www.twilio.com/docs/usage/webhooks/webhooks-security) — authenticated provider callbacks and signature validation.
- [A2P 10DLC](https://www.twilio.com/docs/messaging/compliance/a2p-10dlc) — US local-number application messaging registration; confirm requirements for the chosen sender.

### Existing Project and Membership References

- [NH-ARES public membership application](https://secure.ema.arrl.org/qilan/ares/NH/ARES_membership_app_new) — public fields reviewed 2026-09-15; EC reporting not reviewed.
- [FEMA ICS forms catalog](https://training.fema.gov/emiweb/is/icsresource/icsforms/) — form names checked 2026-09-15; confirm selected editions and agency requirements before implementation.
- Joel, AA1GM's membership request, Brad's three-tab field list, and follow-up personal/team equipment and custody examples — supplied in the design conversation, 2026-09-15.
- [Public Service Events design](PUBLIC-SERVICE-EVENTS.md) — shared posts/shifts, operational periods, and form-builder ownership.
- [Traffic Handling design](TRAFFIC-HANDLING-DESIGN.md) — existing message/log integration boundaries.
- [Privacy Policy](../PRIVACY.md) — current behavior; must be updated before new Teams collection is released.

Earlier reference leads (not re-evaluated for current product capabilities or required reporting formats in this expansion):

- https://ares.arrl.org/aresform2instructions.pdf
- https://volunteerham.com/
- https://www.hamclubonline.com/
- https://docs.google.com/spreadsheets/d/1q1NGh9wZQ6snzGDDF5JO55U4o0TDpGB2s8WpFgPpDxk/edit?gid=0#gid=0
