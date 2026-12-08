# Team Roster and Site Data Points (M0 Source Data)

Last updated: 2026-12-08

This is input to Teams phase M0 ("Validate Workflow and Data Contracts" in the
[hub](TEAM-MANAGEMENT-NOTES.md)). It records Brad's roster column list, reconciles
it with the September field mapping (hub section 6.2), adds the data points that
ARES, RACES, AUXCOMM and CERT sources ask teams to keep, and sets out what a team
should record about the shelters and Points of Distribution (PODs) it may staff.
Nothing here is built. It adds no section numbers; the hub's sections 5.6, 5.8,
5.9, 6.2, 6.3 and 8 remain the design, and this file is their source data.

Every point taken from a source says whether the source **requires**,
**recommends**, or only **mentions** it. Points with no source are marked
**suggested** (our judgment) or **unverified** (a source exists but was not read).
Research done 2026-12-08; the sources and their editions are listed at the end.
The key quotes were checked against the source text, not taken from summaries.

## 1. The Source

[`data/team-roster-data-points-2026-12-08.txt`](data/team-roster-data-points-2026-12-08.txt)
is Brad's list, kept byte-for-byte as supplied (including its typos). In his words:
"every column in the Team Roster spreadsheet and some additional nice-to-haves."
It covers four areas: team summary, team locations, team assets, and the member
roster (contact info, training, capabilities).

It replaces the three-tab list from September as the column list for M0. The
hub's section 6.2 mapping still applies to every column the two lists share.

## 2. Open Questions This List Answers

Hub section 11 asked what four legacy columns meant. The list answers three:

| Column | Meaning (from the list) | Design consequence |
|---|---|---|
| Door | "Door access (Key holder?)" | A yes/no plus the date issued and returned, restricted visibility. Never a door code (hub section 8 already forbids storing one). |
| IaR | "I am ready (not used, but another pager app may be put in its place)" | The I Am Responding app (Brad, 2026-12-08). Not used today. Not a roster field: if the team adopts a pager app, the member's identity in it belongs with callouts (section 5.15). |
| Shirts | "Uniform Shirt (received and when?)" | An issued-item record with a date, alongside the badge and shirt size. Stays out of readiness and general roster exports. |
| Non-ham Y/F/G/M | Not answered. The new list names CB, FRS, GMRS, Marine and Starlink as services. | Still confirm the old sheet's letter legend before importing it. |

**Status values.** The list gives Active, Reserve, ISS (independent support
station) and Silent Key. These are three different facts under the hub's section
5.8 model, not four values of one field:

- Active and Reserve are membership stages.
- ISS is a participation setting: the "standalone home-based volunteer"
  designation in section 5.8 (home/fixed support, no field deployment). An ISS
  member is also Active or Reserve.
- Silent Key is a historical disposition with an effective date.

**EMA Call # auto-increments.** The member's unit number on the EMA's commercial
VHF repeater. Brad issues them for the team, and the team's numbers are in the
400 series (Brad, 2026-12-08), so other teams on the same repeater hold other
blocks. Design: the team sets its block (here 400 to 499) and the app offers the
next unused number in it, unique within the team. Optional, since the list says
"if assigned". A number is never reissued, even after a member leaves or
becomes a Silent Key, so an old log entry naming "unit 412" always means one
person (Brad, 2026-12-08).

## 3. What Is New Since the September Mapping

Columns in the new list that hub section 6.2 does not map yet:

| New column(s) | Proposed treatment |
|---|---|
| Photo (if supplied) | Optional, member-supplied, team-visible only. Reuse the account avatar when the member chooses; a team photo for a badge is a separate restricted image. |
| Okay to call? | A contact preference beside "Okay to text?". Blank grants nothing. Distinct from SMS consent (section 5.15). |
| Badge (received when?) | Issued-item record with a date, like the uniform shirt. See also "ID card" in section 4. |
| Other team memberships | `TeamAffiliation` (section 6.1): organization, role, dates. Repeating. |
| Background (IT, firefighting, lawyer, other skills) | A repeating skills list with free text, searchable by staff (section 5.10 task matching). Not a single note. |
| IS-100 "(list all required)" | Training records per course. The ARES Task Book sets which are required at each level; see section 4. |
| NTS Radiogram (trained, last drill) | Training record plus dated exercise records. "Last drill" is the newest of those records, derived, never typed. |
| SET, Shelter Exercise, Winter Field Day, MARS COMEX, SHARES (attendance, last year attended) | Dated participation records per activity type. When the activity ran as an ECTLogger net, attendance comes from the net's check-ins rather than a second ledger (hub section 6.1, "no duplicate attendance ledger"). "Last year attended" is derived. |
| Cross-band repeat (Y/N), mobile | A function on the mobile station configuration (section 5.9), not a free-standing flag. |
| Deployable assets | Section 5.9 "Deployable / portable" configurations, and the member's own equipment items. |
| Starlink | A non-amateur service/backhaul capability on a configuration (home, mobile or deployable), so it can be matched to a site with no internet. |
| Team stats: number of members, hours this month, hours this year | Derived counts. Hours come from per-activity records; see "Volunteer hours" in section 4 for why a monthly total cannot be the stored value. |
| Locations: Building, Room, Station, Position, Kit | See "Locations and storage" below. |
| Assets: Value | Replacement value, restricted to asset staff. New to the asset design ([TEAM-ASSETS-CUSTODY.md](TEAM-ASSETS-CUSTODY.md) keeps purchasing and depreciation out of scope; a single value field for insurance or grant reporting does not change that). |
| Assets: Station or Kit, Room, Building, Loaned to | Already the custody model: one current assignment, derived through containment. Stored as three typed columns they would disagree the first time a kit moved. |

**Locations and storage.** The list nests places: Building, then Room, then a
radio Station or a storage Position, then a Kit at a position. In the current
design a building is a `TeamLocation` (section 5.6) and a kit is a container
asset, never a location ([TEAM-ASSETS-CUSTODY.md](TEAM-ASSETS-CUSTODY.md) section
5.13). What is missing is the levels in between. **Suggested:** let a
`TeamLocation` have an optional parent location (a tree, cycles refused) rather
than three fixed levels, because the list's own examples differ in depth: "NWS
Gray Office > Main > Amateur radio station" has no storage position, and "EMA
Northport" has no rooms yet. A radio station in a room is a fixed station
configuration (section 5.9) placed at that room. Shelf 2 and Wall hook 1 are
storage places an asset can be assigned to.

## 4. Data Points ARES, RACES, AUXCOMM and CERT Teams Need

What US sources ask for that Brad's list does not have (section 6 covers other countries). The hub's section 6.3
already proposes license expiry, availability windows, deployment willingness,
affiliations and preferred contact time; those are not repeated here.

### Training and qualification

| Data point | Who asks | Level | Source |
|---|---|---|---|
| The specific IS courses per level. Basic: IS-100 and IS-700 required, IS-200 and IS-800 encouraged. Intermediate: IS-100, IS-200, IS-700, IS-800 required. Advanced: IS-120, 230, 235, 240, 241, 242, 244, 288, 802, 2200 required; ICS-300/400 and AUXCOMM encouraged; COML/COMT optional | ARRL | Requires (for each Task Book level) | ARES Task Book v3.0 |
| The Intermediate level's IS courses are the minimum for deployment, and "Local EMA authorities may require additional training" | ARRL | Mentions | ARES Task Book v3.0 |
| ARES Task Book level reached, each task's completion date and EC sign-off, plus the team's addendum tasks | ARRL | Recommends (the plan is voluntary) | ARES Task Book v3.0 |
| Basic, Intermediate and Advanced EmComm courses, which replace EC-001 and EC-016 | ARRL | Requires (by level) | ARES Task Book v3.0. Keep imported EC-001/EC-016 as historical records. |
| SKYWARN spotter training renewed every two years | ARRL | Mentions ("Biennially") | ARES Task Book v3.0. Gives the SKYWARN record a review date; no other FEMA course gets one (hub section 5.9). |
| CPR, First Aid and AED, each "in the last 2 years" | ARRL | Recommends (ARRL's own volunteer database asks it) | ARES Connect guide, 2020 |
| COML, COMT, PR-101 | ARRL | Recommends (tracked) | ARES Connect guide; Task Book v3.0 |
| AUXC: the course, IS-100/200/700/800, a Position Task Book with evaluator sign-offs, then certification held by the Authority Having Jurisdiction | CISA | Requires (for the AUXC qualification) | CISA AUXC Position Task Book v1.2 |
| FEMA Student ID (SID) | FEMA | Mentions (needed to take IS courses) | ARES Task Book v3.0. Medium sensitivity. |
| ARRL field appointments: EC, AEC, ASEC, VE, Instructor | ARRL | Recommends (tracked) | ARES Connect guide. Recorded with who appointed and when (hub section 6.1: the app records an appointment, never confers one). |
| Years licensed | ARRL | Recommends (tracked) | ARES Connect guide |
| Experience: HF, net control, CW, Winlink, APRS, packet, **mesh**, fldigi, digital voice, message handling | ARRL | Recommends (tracked) | ARES Connect guide. Mesh and fldigi are the two Brad's list lacks; both fit the section 5.9 capability model. |
| LoRa mesh: Meshtastic or MeshCore | Brad, 2026-12-08 | Team choice | Two kinds of mesh, recorded separately: IP mesh (AREDN, on amateur microwave bands) and LoRa text mesh (Meshtastic, MeshCore). For LoRa, record the firmware and whether the node runs in licensed (amateur) mode or unlicensed. Meshtastic's licensed mode needs the callsign as the node name and an empty channel key, which removes encryption, so licensed and unlicensed nodes are separate networks ([Meshtastic user configuration](https://meshtastic.org/docs/configuration/radio/user/)). A home node, a vehicle node and a handheld node are separate configurations, like any other radio. |

### Registration, identity and safety

| Data point | Who asks | Level | Source |
|---|---|---|---|
| RACES enrollment: the civil defense organization the operator is enrolled with, and the date | FCC | Requires (for RACES operation) | 47 CFR 97.407 |
| RACES drill time kept apart from other activity, because routine RACES drills are limited by rule | FCC | Suggested (the limit is in 97.407) | 47 CFR 97.407 |
| Registered emergency worker: registering agency, registration date, expiration, ID card number | State programs | Requires (California) | Cal OES Disaster Service Worker registration form. Maine has no registration form in its statute; see "Maine coverage" below. |
| Emergency contact and phone | State programs | Requires (California) | Cal OES DSW form. Already high sensitivity in hub section 8. |
| Driver's license class and expiration | State programs | Requires (California, "if applicable") | Cal OES DSW form. **Suggested:** collect only if the team drives agency vehicles. |
| Background check: done, yes or no, with an optional date. Never the report | FEMA (CERT) | Recommends, "may be optional"; left to state and local law | G427 CERT Program Manager manual; FEMA P-2321 CERT Program Guide says FEMA sets no standard. Its own field, for information, not required by default (Brad, 2026-12-08). A team that requires one sets that as its policy (hub section 5.20). WSSM-ECT needs one only for a building key card. |
| Signed waiver or release, and a scope-of-duties acknowledgment, with dates | FEMA (CERT) | Recommends | P-2321 ("Have all training participants sign waivers/releases"); G427 |
| Languages spoken, and skills such as heavy equipment, medical, counseling | FEMA (Citizen Corps) | Recommends | "Managing Spontaneous Volunteers in Times of Disaster". Fits the Background skills list in section 3. |
| Travel radius | none found | Unverified | Common practice only. The hub's availability and deployment-willingness fields may cover it. |

### Maine coverage

Brad's understanding is that every team member in attendance is covered, with no
registration step (2026-12-08). Maine's statute supports that reading:

- **37-B M.R.S. section 784-A:** MEMA and local emergency management
  organizations "may employ any person considered necessary to assist with
  emergency management activities". A person "called and employed for
  assistance" is deemed a state employee for immunity from liability (section
  822) and for workers' compensation (section 823).
- **37-B M.R.S. section 823:** "All members of the emergency management forces
  are deemed to be employees of the State while on, preparing for or training for
  emergency management duty", with the rights of the Maine Workers' Compensation
  Act of 1992.

Neither section names a registration form, an ID card or a background check.
What they turn on is being called by MEMA or the county EMA and being on,
preparing for or training for duty. So the records that matter in Maine are the
EMA's request (the activation record in section 5.14) and who was there and when
(the same per-activity hours records as below). This is a reading of the
statute, not legal advice; whether a given drill or meeting counts as "called"
is the EMA's call. California registers volunteers first (the Cal OES form
above), so it is not the same everywhere. Brad's understanding of WSSM-ECT's
coverage matches these sections (2026-12-08).

**Who may activate the team** comes from the team's MOU with its EMA. For
WSSM-ECT: the team activates itself for its own training and drills, and only
the EMA activates it for a real-world event (Brad, 2026-12-08). The activation
record (section 5.14) therefore says which it was, self-activated training or an
EMA request, and for an EMA request who asked and when. That is the same
distinction the statute turns on.

### Documents: agreements and certificates

Two kinds of file the team needs to keep (Brad, 2026-12-08). Both are private
to the team, and both reuse designs already in the hub rather than adding a
second file store.

**Agreements with served agencies (MOUs), current and past.** The procedure
library (section 5.18) already gives each document a version, effective date,
review date, approver and a superseded-by link, and the served-agency record
(section 5.14) already refers to its agreement. What this adds: keep every past
MOU, not only the current one, with the dates it was in force, and record the
activation terms it sets (who may activate the team, and for what). A past
activation is then read against the MOU in force on that date.

**Training certificates.** A certificate is evidence attached to a training
record (section 5.9, which already calls for private storage, authorized
downloads, size and type limits, and a deletion policy). Attaching one moves the
record from "self-reported" to ready for staff to mark verified; a staff member
still confirms it. It answers the question Brad has today: why an optional
training box is checked. New members often email certificates, so staff can
attach a file on a member's behalf, and the record shows who attached it.
FEMA IS certificates carry the member's name and sometimes their FEMA Student
ID, so they are medium sensitivity, visible to the member and training staff.

### Volunteer hours

| Data point | Who asks | Level | Source |
|---|---|---|---|
| Per volunteer: sign-in sheet, name, date and hours worked, location, and description of work performed (title and function for professional services) | FEMA | Requires, for volunteer labor to count toward the local cost share of a declared disaster | Public Assistance Program and Policy Guide v5.0, Table 18; FEMA fact sheet, "Donated Resources Can Help Offset Public Assistance Project Costs" (2022) |
| The same for donated equipment, including a volunteer's own, plus who donated it | FEMA | Requires (same condition) | Same fact sheet |
| Per-event hours, approved by the EC | ARRL | Recommends | ARES Connect guide |
| Value of a volunteer hour in 2025: $36.14 nationally, $32.99 in Maine | Independent Sector | Mentions | Value of Volunteer Time 2026 Report. Useful in a team's annual report; FEMA values donated labor at the pay of a similar employee instead. |

This is why "Hours this month" and "Hours this year" must be totals over
per-activity records (who, when, how long, where, doing what), never a number
typed into the roster. A typed monthly total cannot back a cost-share claim
after a declared disaster. The hub already plans one source of hours (tag board
durations, net participation, timecards); the FEMA requirement means that source
needs the location and work performed as well as the times.

### Do not collect

The California form also asks for Social Security number, date of birth, blood
type, height, weight, hair and eye color, and a sample CERT application asks for
medical conditions. **Suggested:** none of these, in line with hub section 6.3
(no date of birth by default) and the CERT manual's own rule of not collecting
what isn't needed. The agency that registers the member holds them. ARES
Connect reports birthdays; that is not a reason to collect one.

### CERT

FEMA leaves member records to the local program. The CERT Program Guide (FEMA
P-2321, 2022) says FEMA "does not credential or complete background checks on
volunteers and does not establish a uniform standard"; credentialing follows
state and local law. Its requirements bind the program (a drill or exercise a
year, Basic Training once a year, annual registration), not individual members.

| Data point | Level | Source |
|---|---|---|
| Date of graduation from CERT Basic Training (with where and who taught it) | Recommends | G427 CERT Program Manager manual, Unit 4 "Track Volunteers" |
| Active or non-active status, and established role | Recommends | G427 Unit 4 |
| Hours served | Recommends | G427 Unit 4 |
| Supplemental training and exercises, with dates | Recommends | G427 Unit 4 |
| Equipment issued (the CERT kit, vest, helmet) | Recommends | G427 Unit 4. The issued-item record for the uniform shirt and badge (section 3) covers it. |
| Abilities and specialties | Recommends | G427 Unit 4 |
| Operating area (the sponsor's fire district, precinct or town) | Recommends | G427 Unit 4. For an ARES team this is the member's town and county, already on the list. |
| ID card, when the local program issues one | Recommends, optional | G427 Unit 4; NIMS Guideline for the Credentialing of Personnel (2011) |
| CERT Team Leader qualification: IS-100, 200, 244, 288, 317, 505, 700, 703, 800 and 18 hours of Basic Training; currency means serving in the position at least once every two years | Requires (for that NQS position) | FEMA NQS CERT Team Leader qualification sheet, August 2021. NQS is optional for local programs. |
| IS-317 is not a substitute for Basic Training | Requires | P-2321 |

The same manual sets the privacy rule this module should follow: "The safer
approach to protecting information is to not collect it unless you really need
it," get each volunteer's permission before sharing their details even with
other volunteers, and plan for archiving and destroying old records (G427 Unit
6). No FEMA CERT source read requires CPR, First Aid or Stop the Bleed records,
or an emergency contact; ARRL's ARES Connect asks the first three (above).

**Qualification currency.** The NQS and AUXC task books give a common shape for
any team qualification: position, who certified it, the date, and when it lapses
(the CERT Team Leader lapses after two years without serving). Hub section 5.9
already says to record an expiry only where a credential or the team's policy
sets one; these are the first sourced cases.

## 5. Shelters and Points of Distribution

Brad wants each shelter and POD to carry its power sources, the best place to set
up a radio, its last coverage test, and that test's results.

**What the sources say.** No FEMA, ARRL, CISA or Red Cross document read for this
defines a radio survey of a shelter or POD. The Red Cross shelter survey covers
the building (capacity, toilets, heating, electricity, accessibility), and the
FEMA and state POD guides cover traffic flow and commodities. The radio fields
below are therefore **suggested**, drawn from secondary ARES examples and the
team's own needs.

**What exists today.** Net-scoped `CoverageSite` rows (name, type including
`shelter` and `pod`, address, coordinates, notes, a JSON `details` of the EMA
spreadsheet's other columns, supported flag). The hub's section 5.6 moves these
to team-owned `TeamLocation` records. Every field below belongs on that record.
Its sensitivity rules carry over unchanged: an EMA's full site list is staff
only, and only sites the team staffs may ever show to anyone else.

### Identity and agreements

| Data point | Level | Source |
|---|---|---|
| Kind: shelter or POD. Cumberland County EMA uses POD for Point of **Distribution**, where water and supplies are handed out (Brad, 2026-12-08, from the Deputy Director). Public health uses the same letters for Point of **Dispensing** (vaccines, medication); if a team ever lists one, it is a separate site type, not a POD | Mentions | Ohio EMA POD Field Operations Guide (distribution meaning) |
| POD type I, II or III, when the EMA assigns one (throughput by lanes and people per day) | Mentions | Ohio EMA POD Field Operations Guide, citing FEMA typing |
| National Shelter System facility ID, for a Red Cross shelter | Mentions (the NSS has an ID field) | HIFLD National Shelter System layer |
| Shelter agreement or MOU on file, and its date. The Cumberland County POD list marks some sites "Private Property, Need MOU" | Requires (Red Cross, for its shelters) | Red Cross Sheltering Handbook, 2012 |
| Owner or manager, a business-hours contact, and a 24/7 contact | Recommends | Montana Disaster Facility Survey |
| Key holder or access arrangement, as a person and a phone number, never a code | Suggested | Hub section 8 |

Capacity, accessibility, pet sheltering and floor space are the sheltering
agency's data. Keep them as imported details for staff to read, not fields this
module maintains.

### Power

The Montana survey gives the best-sourced vocabulary for what a site has:

- Grid only, no backup
- A place to set up a portable generator
- An inlet to plug a generator into the building
- Fixed backup (a permanent generator or batteries)

**Suggested** additions: generator fuel and runtime if known, automatic or
manual transfer switch, whether a backed-up outlet is near the radio spot and
how far, and the date the owner last tested the generator. The team does not
maintain a generator; record the date it was told, and when.

### Best place for a radio

All **suggested** (Santa Clara County ARES/RACES's event checklist is the nearest
published example, and covers power, antenna placement and feedline routing):

- Operating position: room and floor, with a photo
- Antenna options: roof access, a mast or mount point, a window, ground mount
- Feedline route: window, door, an existing pass-through or conduit
- Radio or antenna already installed at the site
- Parking for a mobile station, and whether a vehicle can operate there
- Building notes that affect signals (metal roof, concrete, below grade)
- Cell coverage by carrier, and internet (Montana records internet type)

### Coverage tests

A site's coverage results come from two places, shown together (Brad,
2026-12-08):

1. **Nets logged in ECTLogger.** A coverage net already records which stations
   operated from the site (`CheckIn.coverage_site_id`) and who heard whom on
   which channel (`CanHearReport`). These results are derived from the net and
   never copied; correcting the net corrects the site.
2. **Results entered by hand.** For tests from before ECTLogger: Brad's backfill
   from past SET reports, and other ARES teams catching up on their records.
   Each entry is its own record, dated, naming where it came from ("2024 SET
   report") and who entered it, and is shown as entered by hand.

A test can also be logged as a net after the fact. Backfilling a net's check-ins
works today (the CSV import on a draft net takes the real start and end times);
whether sites and can-hear reports can then be added to that closed net is to be
checked when this is designed. Both routes are needed: a backfilled net when the
old report lists the stations, a hand entry when it only lists the results.

The site's **last coverage test** is the newest date across both sources, and
its **results** are the paths found: to the primary site (usually the EOC), on
which channel, one-way or two-way. Hub section 5.6 already designs the rollup
for the first source; the second joins it. A single typed "last test" field is
still not wanted, because it would disagree with both.

**What each result records**, from a net or by hand:

| Field | Values | Source |
|---|---|---|
| From and to | A site or a station at each end | Existing model |
| Channel | A net frequency, or typed text for a hand entry | Existing model |
| Direction | Heard one way, or two-way | Existing model (two reports, one each way) |
| Readability | 1 to 5 | ARRL Field Resources Manual, R-S-T scale (p. 63). Optional. NIFOG has no scale. |
| Strength | 1 to 9 | Same. Optional, so "heard, 3 by 5" and plain "heard" are both valid. |
| Radio type at each end | Fixed, mobile, or handheld | Brad, 2026-12-08. A handheld at a shelter and a mobile in its parking lot are different results. |
| Notes | Free text, such as where in the building or the antenna used | Suggested |

**For nets, where the new fields live:**

- Readability and strength go on the can-hear report, since each report is one
  station's view of another and the two directions can differ.
- Radio type goes on the check-in, since it describes the station's setup at
  that place for every report it makes or receives. A station that moves from
  its handheld to its car rechecks, and the existing station rows already keep
  each place separately. When the member's configurations exist (hub section
  5.9), the check-in can point at one instead.

How often a site should be retested is the team's policy (hub section 5.20),
not a built-in interval.

## 6. Outside the US

Teams Brad wants to serve include Canada and possibly further (2026-12-08).
Everything in sections 2 to 5 was researched against US programs. This is what
changes elsewhere, and so what the data model must not hard-code. Researched
2026-12-08; the Canadian facts marked as checked were read on the source page.

### Canada

| Topic | What the source says | What it changes |
|---|---|---|
| Program | Radio Amateurs of Canada's Auxiliary Communications Service (ACS) "will assume the original function of the RAC Amateur Radio Emergency Service (RAC ARES)", operating under provincial and territorial law; its national training program is in development (checked) | ARES is not the Canadian program name, and EC/DEC titles do not appear on RAC's current pages. Program names, level names and organizational titles come from the program the team adopts, never from the schema. |
| Licence | ISED operator certificate qualifications are Basic, Basic with Honours (80% or more), Morse (5 wpm) and Advanced, added to one another; the certificate replaced annual renewal (checked) | A set of qualifications, not one licence class. No expiry date to collect. |
| Callsigns | VE, VA, VO and VY prefixes; the digit follows the province of residence (RAC requirements page) | Callsign checks accept non-US formats. A prefix is a hint at the province, never validated against the address. |
| ICS training | ICS Canada courses are I-100 to I-400, instructor-delivered, recognized by each province's Authority Having Jurisdiction, which also decides who needs which level. Alberta does not accept an online I-200 toward I-300 (search result) | A course is (framework, code, issuer, date), so "ICS Canada I-100" and "FEMA IS-100" are different records. Whether a province accepts FEMA courses is unverified. FEMA admits international students, who need a Student ID. |
| Weather spotting | CANWARN, run with Environment and Climate Change Canada; began with amateur operators in Ontario and now includes other trained spotters | The weather-spotter program is named per country (SKYWARN, CANWARN), and spotters need not be licensed. |
| RACES | No federal equivalent of 47 CFR 97.407 found (unverified absence) | RACES is a US program a team may adopt, not a field every team has. |
| Registration and coverage | British Columbia: radio volunteers must be licensed and join through the Provincial Emergency Radio Communications Service (PERCS), with WorkSafeBC workers' compensation policies for volunteers (page updated May 2026). RAC expects Ontario to handle record checks through a provincial program, and Community Response Groups to be backed by an MOU with the local emergency management organization | "Registered with (authority), ID number, registration date" and "record check done, date" as general fields, which also fit California (section 4) and Maine (no registration step). |
| GMRS | FRS radios are licence-exempt (ISED exemptions page, checked); Canadian GMRS needs no licence (secondary source, unverified) | No GMRS callsign outside the US. FRS/GMRS is equipment, not a licence. |
| Privacy | PIPEDA "does not generally apply to" not-for-profit and charity groups unless they carry on commercial activities not central to their mandate; municipalities fall under provincial law (Office of the Privacy Commissioner, checked) | No federal law in Canada makes these controls mandatory for a volunteer team, but a municipal team may be under provincial law. The design's privacy controls (hub section 8) stay the same everywhere. Quebec's law was not researched. |
| French | Quebec's French-language duties apply to employers and organizations with staff; nothing found about volunteer groups (search results only) | Not a launch requirement. Printed checklists and manuals (hub section 5.21) should be able to carry the team's own text in its own language. |

### Elsewhere, briefly

- **RAYNET-UK:** 13 regional zones and 99 groups serving police, fire,
  ambulance, local authorities and the British Red Cross.
- **WICEN (Australia):** independent state and territory bodies with no national
  layer.
- **AREC (New Zealand):** groups under group leaders; members must belong to
  NZART and sign the AREC rules.

Licence classes and training schemes for these three were not researched. The
point for the design: organizational levels and titles are configurable (hub
section 5.2 already says so), and some programs have no national tier at all.

### What the schema must not assume

- One licence class per person, or a licence that expires.
- US states, ZIP codes or US callsign formats. Use country, a region field
  (state, province, territory) and free-form postal codes.
- A fixed course catalog. Courses come from catalogs per country and program,
  each seeded from its source, and a team adds its own.
- RACES, GMRS, SKYWARN, CERT or FEMA as fields. Each is a program or service a
  team or member opts into.
- US Letter paper. A4 everywhere outside the US and Canada.

## 7. Questions for Brad

All answered 2026-12-08:

- IaR is the I Am Responding app.
- Brad issues EMA call numbers in the 400 series, and never reissues one.
- Background check is an information field, not required by default.
- Coverage tests come from nets and from hand entry.
- Cumberland's PODs are Points of Distribution.
- Coverage of members in attendance matches 37-B sections 784-A and 823.
- The team self-activates for training and drills; only the EMA activates it
  for real events, per the MOU.
- Past MOUs and members' training certificates need a place to be stored.

## 8. Sources

Read 2026-12-08 unless noted. Claims marked unverified were not read in full.

- [ARES Individual Task Book, version 3.0, July 2024](https://www.arrl.org/files/file/ARES%20Taskbook%20July%202024%20%28improved%29.pdf) (ARRL): course levels, task sign-offs, biennial SKYWARN, FCC license copy.
- [ARES Connect 2020 Version Summary, Rev A](https://ema.arrl.org/wp-content/uploads/2020/03/ARES-Connect-2020-Version-Summary-Rev-A.pdf) (ARRL, via Eastern Massachusetts section): member profile fields, CPR/First Aid/AED two-year questions, per-event hours.
- [ARES Field Resources Manual, rev. 10, 2019](https://www.arrl.org/files/file/Public%20Service/ARES/ARESFieldResourcesManual_rev10-2019.pdf) (ARRL): ARES registration form fields, R-S-T readability scale (p. 63).
- [EC Annual Report (ARES-003)](https://www.arrl.org/files/file/Public%20Service/2017%20Forms/EC%20Annual%20Report.pdf) (ARRL): the counts an EC reports each year.
- [47 CFR 97.407, Radio amateur civil emergency service](https://www.law.cornell.edu/cfr/text/47/97.407): RACES enrollment and drill limits.
- [CISA AUXC Position Task Book v1.2, October 2020](https://cisa.gov/sites/default/files/publications/CISA%20AUXCOMM%20PTB%20-%2012162020%20-%20508.pdf): AUXC prerequisites and certification by the Authority Having Jurisdiction.
- [Maine EMA AUXCOMM course announcement, 2023](https://www.maine.gov/mema/sites/maine.gov.mema/files/2023-08/AUXCOMM%20Course%20Announcement.pdf): unverified (search summary only).
- [Cal OES Disaster Service Worker Volunteer Registration, rev. 1.2023](https://www.caloes.ca.gov/wp-content/uploads/Admin-Services/Documents/DSW-Vol-Registration.Minor.Consent.Self-Cert-Oath.Gender-Neutral.1.2023.pdf): an example state registration; not Maine's.
- [FEMA fact sheet, "Donated Resources Can Help Offset Public Assistance Project Costs," 2022](https://www.fema.gov/fact-sheet/donated-resources-can-help-offset-public-assistance-project-costs): volunteer hours documentation. The current Public Assistance Program and Policy Guide was not read.
- [Independent Sector, Value of Volunteer Time 2026 Report](https://independentsector.org/wp-content/uploads/2026/04/Value-of-Volunteer-Time-2026-Report.pdf): 2025 national and Maine figures.
- [FEMA Public Assistance Program and Policy Guide v5.0, amended, effective January 6, 2025](https://des.mt.gov/recovery/PAPPG-v5.0-amended-508-cleared-FINAL_SIGNED.pdf) (state-hosted copy): Table 18, donated resource documentation.
- [FEMA P-2321 CERT Program Guide, November 2022](https://oregon.gov/oem/Documents/CERT-Program-Guide.pdf) (state-hosted copy): program requirements, waivers, credentialing left to the states.
- [G427 CERT Program Manager Participant Manual, May 2011](https://webarchive.library.unt.edu/web/20201218061729/https://www.fema.gov/media-library-data/1449262990573-3dd6baf2f454bc314161016001397a96/cert_prog_mgr_pm_combined_508_112015.pdf) (FEMA, archived): what to track per volunteer, records privacy.
- [FEMA NQS CERT Team Leader qualification sheet, August 2021](https://www.fema.gov/sites/default/files/documents/fema-nqs_cert-team-leader_job-title-position-qualifications.pdf): training, fitness and two-year currency.
- [NIMS Guideline for the Credentialing of Personnel, August 2011](https://FEMA.Gov/sites/default/files/2020-04/nims_guideline_for_the_credentialing_of_personnel_aug2011.pdf): credentials held only while qualifications are current; ID cards optional.
- [FEMA, Managing Spontaneous Volunteers in Times of Disaster](https://www.fema.gov/txt/donations/ManagingSpontaneousVolunteers.txt) (undated): skills, languages, release of liability, hours.
- [Ohio EMA POD Field Operations Guide](https://dam.assets.ohio.gov/image/upload/ema.ohio.gov/Documents/Ohio_POD_FOG.pdf) (undated state guide): POD typing, site survey considerations, POD communications. FEMA's own POD field guide could not be retrieved.
- [FEMA Distribution Management Plan Guide, August 2019](https://des.mt.gov/Preparedness/Distribution/FEMA_Distribution-Management-Plan-Guide_EMPG_FY2019.pdf): staging site criteria.
- [American Red Cross Sheltering Handbook, May 2012](https://www.iavoad.org/wp-content/uploads/2023/09/American-Red-Cross-Sheltering-Handbook.pdf): shelter facility survey and agreement. The survey form itself could not be retrieved.
- [HIFLD National Shelter System Facilities layer](https://services.arcgis.com/XG15cJAlne2vxtgt/ArcGIS/rest/services/Critical_Infrastructure_Map_Service/FeatureServer/0): NSS fields, including the facility ID.
- [Montana DPHHS Disaster Facility Survey](https://dphhs.mt.gov/assets/publichealth/PHEP/PDR/AFN/DisasterFacilitySurvey.pdf): power and internet vocabulary, contacts. A state public health survey, not a Red Cross one.
- [37-B M.R.S. section 784-A](https://legislature.maine.gov/statutes/37-B/title37-Bsec784-A.html) and [section 823](https://legislature.maine.gov/statutes/37-B/title37-Bsec823.html) (Maine Revisor of Statutes, read 2026-12-08): persons called to assist are state employees for immunity and workers' compensation.
- [Meshtastic user configuration](https://meshtastic.org/docs/configuration/radio/user/) (Meshtastic docs, version 2.8): licensed (ham) mode. [MeshCore](https://github.com/meshcore-dev/MeshCore): the other LoRa mesh firmware.
- [RAC Auxiliary Communications Service](https://www.rac.ca/acs/) and [How are Amateur Radio operators authorized in Canada?](https://www.rac.ca/requirements/) (Radio Amateurs of Canada): ACS replacing RAC ARES; ISED qualifications and prefixes.
- [RAC Section Managers: Forms and Information Resources](https://www.rac.ca/emergency-services/): titles, Ontario record checks, Community Response Groups.
- [ICS Canada courses](https://icscanada.ca/?p=414): I-100 to I-400 and the Authority Having Jurisdiction.
- [FEMA international applicants](https://training.fema.gov/Apply/ForeignApp.aspx): Student ID for non-US students.
- [CANWARN](https://www.canada.ca/en/environment-climate-change/services/report-severe-weather/canadian-amateur-radio-network-spotting.html) (Environment and Climate Change Canada, 2022).
- [BC emergency radio communication volunteers](https://www2.gov.bc.ca/gov/content/safety/emergency-management/local-emergency-programs/volunteers/emergency-radio-communications) (updated May 2026): PERCS, WorkSafeBC.
- [ISED licence exemptions](https://ised-isde.canada.ca/site/spectrum-management-telecommunications/en/node/2118) (2024): FRS.
- [PIPEDA in brief](https://www.priv.gc.ca/en/privacy-topics/privacy-laws-in-canada/the-personal-information-protection-and-electronic-documents-act-pipeda/pipeda_brief/) (Office of the Privacy Commissioner of Canada, 2024).
- [RAYNET-UK](https://raynet-uk.net), [WICEN](https://www.wicen.org.au/), [AREC](https://arec.nz/about-us/): program overviews.
- [NIFOG v2.01](https://www.cisa.gov/sites/default/files/2023-02/NIFOG%202.01%20508%20FINAL.pdf) (CISA): checked; has no signal report scale or site survey.
- [Santa Clara County ARES/RACES Event Planning Checklists](https://www.scc-ares-races.org/training/core/event-planning/-6A2AED64-/SCCo_Event_Planning_Checklists.pdf): secondary example for power, antenna placement and feedline routing.
