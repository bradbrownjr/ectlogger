---
title: Setting up a team
summary: Starting a team, the Setup steps and the decision log, the Getting started list, listing it so people can apply, adding units and naming their levels, giving out the permissions, the settings, linking to a section team, and choosing which nets count toward the team.
kind: How-to
audience: Team administrators
owner: KC1JMH
revised: 2026-12-30
review_by: 2027-12-09
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/team-leads/setting-up-a-team/
---

# Setting up a team

Anyone signed in can start a team, once their account meets [the limits below](#limits-on-starting-a-team). Whoever starts it is its first team administrator. Everything on this page is under **Manage** on the team's page, which is for team administrators. **Manage** lists each section with what it covers. Choose one to open it, and use the arrow before its name to go back to the list. A roster manager over the whole team also has a **Manage** button, but it opens only the **[Training](/docs/team-leads/training/)** page. Other members don't have the button. Roster managers can read the team's [decisions](#read-the-decisions).

## Start a team

1. Click **Teams** in the top bar, then the **+** button at the bottom right (**Start a team**).
2. Type the **Team name**. It is the only required box.
3. Choose the **Type**. **Team** is the usual choice. A **Section team** is a team that county or district teams report to. You can't change the type later.
4. Choose the **Country** from the list (it starts on United States) and the **Region**. For the United States and Canada the Region is a list of states or provinces; for any other country, type it. Add **Programs** and a **Description** if you want to. Programs take any number of ARES, RACES, CERT, SKYWARN, CANWARN, ACS, AUXCOMM, MARS, SHARES, Club and Other.
5. Click **Save**.

You are on the team's roster as an active member and a team administrator. The team is hidden: nobody else can find it until you list it.

**Setup** opens next. Click **Not now** to leave it and go to the team's page.

### Limits on starting a team

Starting a team has the same anti-spam limits as [creating a schedule](/docs/net-managers/recurring-schedules/#a-brand-new-account-may-have-to-wait): by default your account must be 7 days old and have checked into 1 net, and you can start 5 teams a day. Your instance's admins may have changed these numbers or turned them off. Teams and schedules are counted separately for the daily limit, and section teams count as teams. An archived team still counts on the day you started it.

If you can't start a team yet, you are told when you click **+**. For the account age or net requirement, the message offers **Request early access**, which emails the admins. One grant covers both schedules and teams.

## Setup

Setup shows the team's main choices in six steps. The team works without it, on the defaults listed under [Settings](#settings). Only team administrators can open it.

1. Click **Start**, or **Edit** beside one step.
2. Change what you need, then click **Save and continue**. With nothing changed, the button says **Continue** and marks the step done.
3. Click **Skip** to leave a step for later. If you typed something you haven't saved, **Skip**, **Previous** and **All steps** ask before discarding it.

| Step | What it asks |
|---|---|
| Backup leader | Who takes over when you're away. Pick someone on the roster. It is saved as a title, **Backup leader**, on their record and gives them no permissions. If they have an account, you are then asked whether to make them a team administrator as well. |
| Your appointment | Your title, who appointed you and the effective date. ECTLogger records an appointment. It doesn't make one. |
| Programs and country | The team's programs, country and region. These decide which [hints](#hints) you see. |
| Time zone and units | The team's time zone and its [unit level names](#units-and-their-levels). |
| Access and records | Who may start an activity, and how long places, tasks and notes from activities and deployments are kept. |
| Training and reviews | A link to the team's training list, and the days between record reviews. |

Each step saves on its own, to the same place as the rest of **Manage**. Changing something in Setup or in **Settings** is the same change. Every team administrator sees the same progress.

Until each step is done or skipped, **Answer the setup questions** is the first step under [Getting started](#getting-started). To open Setup again, choose **Manage**, then **Setup**. On an archived team it is read only.

### Hints

Some choices show what ARRL, FEMA or another program has published about them, with a link to the source. Hints depend on the team's programs and country. So far there are hints for ARES, RACES, CERT and AUXCOMM teams in the United States. A team with no program sees none.

Each hint says what kind of statement it is:

- **Requirement**: the program says it must be so.
- **Recommendation**: the program advises it.
- **Your team decides**: the program leaves it to you.
- **Local example**: what one other program does.

A hint is for information. It never changes a setting or stops you from saving one. In **Settings** and on the **Training** page, a hint is folded to one line. Click it to read it.

### Read the decisions

When you save a setting that has a hint, the team keeps a record of what you chose, who saved it and when, and the hint's source. Use **Why (optional)** to add your reason. It is fine to choose something other than what a hint says.

**Decisions**, at the bottom of the Setup page, lists these records, newest first. Nobody can change or delete one. To correct a mistake, save the setting again, which adds a new record. Team administrators and roster managers can read the list. A roster manager opens it with **Decisions** on the team's page, once there is a record to read.

## Getting started

Until you finish the first steps, the team's home page shows a **Getting started** list, only to team administrators. Each step ticks itself when the work is done, and each links to the place where you do it:

- **Answer the setup questions**: each [Setup](#setup) step is done or skipped.
- **Add your members**: the roster has a member besides you. Import a roster file, or add people one at a time.
- **Invite members to sign in**: an invite has been sent, or a member's record is linked to an account.
- **Name a roster manager or second administrator**: someone besides the person who started the team holds a permission.
- **Link your section**: you have asked a section team to accept yours, or it has. Section teams don't have this step.
- **Add the agency you serve**: the team has an agency on its **Agencies** page that isn't archived. See [Served agencies](/docs/team-leads/served-agencies/).
- **Choose your training courses**: the team's training list has a starting point. See [Training](/docs/team-leads/training/).
- **Add your team's manuals and checklists**: the library has an item.

The list shows only the steps still to do. The finished ones are one line, "Done: ...", under the heading. Click **Hide** to put the list away. That is remembered in this browser, for you and this team only. The list goes away by itself once every step is done, and an archived team doesn't show it.

## Details, listing and archiving

Open the team and choose **Manage**, then **Team details**.

Change the name, callsign, description, country, region and programs, then click **Save**. **Team callsign** is the team's or club's own. It shows beside the name on the team's page and in the Teams list, to anyone who can see the team there. List a station with a Winlink or packet address under [Post offices](/docs/team-leads/post-offices/#list-your-teams-stations). **List this team on the Teams page** is the switch that makes the team public. While it is on, anyone can find the team, read its description and apply. While it is off, only its teammates can find it, and nobody else can apply. Everything on the roster stays private either way.

**Archive team** hides the team from the Teams page and stops new applications. It also pauses changes to the roster, settings, units, permissions and library, and a member can't edit their own record while the team is archived. Records, history and any section link stay as they are. The section's leaders see nothing from the team until it's restored. If a deployment is still open, the confirmation names it. Close the deployment first if people are still answering. **Restore** on the same tab brings the team back.

[Close](/docs/team-leads/activities/#close-an-activity) any open activity first. If one is open, the team isn't archived, and the message lists each one with how many people are still in or en route.

## Delete a team

Delete a team you started to try things out, or one you want to start over. To keep the records, archive it instead.

1. Export anything you want to keep. See [Exports and team history](/docs/team-leads/exports-and-history/).
2. On the team's page choose **Manage**, then **Team details**, and click **Delete team**.
3. Read what goes and what stays, type the team's name, and click **Delete**.

The team is archived that day and deleted 30 days later. Every administrator of the team gets an email with the date, and the team's page shows it to everyone on the team. Until then:

- members can read the team's records and [download their own](/docs/operators/your-team-record/#download-my-record);
- an administrator can click **Restore** on **Team details** to keep the team.

After 30 days its roster, records and uploaded files are deleted, and nobody can restore them from the app. The site's [backups](/docs/admins/backups/) hold a copy until the backups themselves are removed.

Your nets and schedules stay, without the team. If one is [Team only](/docs/net-managers/creating-a-net/#keep-a-net-to-its-team), only the people running it can check in until its manager turns **Team only** off or chooses another team.

As with archiving, close any open activity first.

## Units and their levels

Units are optional. A team with one town and a dozen people may never need one. Add them when you want to give a roster manager part of the roster, or to see who belongs where.

1. On **Manage**, open **Units**.
2. Click **Add unit**, type the **Name**, and choose what it sits **Inside**: **Nothing (top level)**, or a unit already on the list. The text under that box names the level the new unit will be, such as Section.
3. Click **Save**.

**Edit** renames a unit or moves it, with everything under it, to another parent. **Archive** retires a unit; it moves under **Archived units** at the bottom. A unit that still has members assigned, or open units under it, can't be archived: "Move the assigned members and archive or move the units below this one first."

Each unit shows the name of its level under its own name. The team names the levels in **Settings**, under **Unit level names**. A new team starts with names that fit its kind, taken from the ARRL's ARES field organization. A section team starts with District and County. A team starts with one level, Group, since a county team usually divides by assignment, such as the EOC, shelters and hospitals (ICS calls a unit by function a group). Rename them to fit, and fill the other boxes to add levels, up to three. Leave the last boxes empty to use fewer. Teams made before this keep the levels they had. Units can go no deeper than the levels you name, and a change that would strand an open unit below the last level is refused: "Move or archive the units at those levels first."

Putting a person in a unit is done on their record. See [The roster](/docs/team-leads/the-roster/#put-a-record-in-a-unit).

## Give out permissions

1. On **Manage**, open **Permissions**.
2. Click **Add**.
3. Choose the **Member**. The list holds trainees, active members and reserves who have an account. A record with no account, or a person who is still Interested, can't hold a permission.
4. Choose the **Permission**: **Team administrator**, **Roster manager**, **Library editor** or **Equipment manager**.
5. For a roster manager, choose the **Unit**. **Whole team** covers every record. A unit covers the records in that unit, and **Include the units under it** extends that to the units below it.
6. Click **Add**.

A team administrator always covers the whole team. A roster manager over units can add a record only into a unit they cover, can't review applications, and sees records outside their units only in part. A library editor covers the whole team and can change only its library: see [The team library](/docs/team-leads/library/#give-someone-the-library-editor-permission). The full list of what each permission allows is in [Roles and permissions](/docs/reference/roles-and-permissions/#teams).

Each row shows who gave the permission and when. **Remove** takes it back. Two limits protect the team:

- A team always keeps at least one administrator. Removing the last one, or moving the last one to Former, Interested or External, is refused with "A team needs at least one administrator." Only an administrator whose account is still active counts.
- A permission only counts while its holder is a trainee, active member or reserve. Move someone to Former and their permissions stop working. They are still on the list and come back if the person returns to a teammate status.

### Have a second administrator

If a team's only administrator is in the hospital, moves away or becomes a silent key, nobody else can add members, give out permissions or change settings. While a team has one administrator and somebody else on it has an account, that administrator sees **Add a second administrator, in case you are away** under **Needs attention**. For an ARES team, this could be the Assistant Emergency Coordinator (AEC).

### When the administrators can't act

Any trainee, active member or reserve can ask for a new administrator:

1. At the bottom of the team's page, click **Request a new administrator**.
2. Choose **Who should it be?** It can be you. They need an account linked to their record.
3. Give a **Reason** and click **Send**. The team and the site's administrators can read it, so leave out medical details.

The team's administrators, the site's administrators and the leaders of the section your team is linked to are emailed. The request shows at the top of the team's page until it is answered.

- **The team's administrators** can approve or decline it at any time.
- **A site administrator** can approve it after 7 days, or sooner by giving a reason. If the team has no administrator who can sign in, there is no wait.
- **Approving** makes that person a team administrator. Nobody loses a permission, so an administrator who comes back finds the team as they left it.
- **Withdraw** takes back your own request. After a decline, the same person can ask again in 7 days. One person can ask up to 3 times a day.

The new administrator can then [hand over](/docs/team-leads/open-actions/#hand-over-a-members-work) what the earlier one held, and change their record. A net schedule has its own manager, and a co-manager or a site administrator can pass it to someone else.

This changes who runs the team in ECTLogger. An ARES appointment still comes from your section.

## Settings

Open **Settings** on the **Manage** page, change what you need, and click **Save**. The folding sections include **Team calendar**, **[Activities](/docs/team-leads/activities/)**, **[Exercises](/docs/team-leads/exercises/)**, **Units**, **Members**, **Record reviews**, **Background check** and **Keeping records**. A section starts open when something in it is not at its default, and a folded one lists what you changed. A box shows "Default:" under it when you have changed it from the team's own default.

<div class="table-scroll" markdown="1">

| Setting | Default | What it does |
|---|---|---|
| Who may start an activity | Members | Choose **Staff** to limit planning and starting one to team administrators and roster managers. |
| Show En route on activities | On | Lets people report that they are on the way before they arrive. |
| Overdue after (minutes) | 60 | The check interval a new drill or activation [starts with](/docs/team-leads/activities/#find-anyone-overdue), 0 to 1440. 0 turns it off. The person starting one can change it for that one. Meetings and work sessions start with it off. |
| Sign-in sheet layout | Plain headings | The [agency layout](/docs/team-leads/activities/#use-an-agencys-layout) a printed sign-in sheet starts with. It lists published layouts. |
| Remove places, tasks and notes this many days after an activity or deployment closes | 90 | Under **Keeping records**, choose 30 to 3650 days or tick **Keep**. Visits, travel minutes and deployment answers stay. |
| Goal for the team, Goal for each member | Not set | Exercises to hold, and to take part in, each year, 1 to 365. Shown on the [Exercises](/docs/team-leads/exercises/#set-goals-for-the-year) page. |
| Unit level names | Section team: District, County. Team: Group | Names the levels units sit at. Up to three. Level 1 is required. The box under it shows your own team's starting names. |
| Find people by name on sign-in tablets | On | Lets anyone at a [sign-in tablet](/docs/team-leads/activities/#set-up-a-sign-in-tablet) find a member by typing part of their name or callsign. Turn it off for a door the public uses, and the tablet shows only the QR code. |
| First unit number to issue | Not set | The number **Issue next** starts from when the team has issued none, up to 999999. Without it, **Issue next** says "Set the first unit number in the team's settings first." See [Unit numbers](/docs/team-leads/the-roster/#unit-numbers). |
| Delete declined and withdrawn applications after this many days | 365 | See [Keeping records](/docs/team-leads/keeping-records/). |
| Delete unsent application drafts after this many days | 90 | See [Keeping records](/docs/team-leads/keeping-records/). |
| Remove a former member's contact details after this many days | 730 | See [Keeping records](/docs/team-leads/keeping-records/). |
| Days between record reviews | Not set | How long a record stays current after it was last confirmed, 30 to 1095 days. Blank: no record is ever due. See [Keep records current](/docs/team-leads/keeping-records/#set-a-review-period). |
| Due soon (days ahead) | 30 | How early a record review or a library item's review date shows under **Needs attention**, 1 to 365 days. |
| Email members whose record review is overdue | Off | Sends the reminder email. Needs a review period. See [Reminder emails](/docs/team-leads/keeping-records/#reminder-emails). |
| Email administrators when a monthly report is waiting | On | For an ARES team, once a week until the month is marked as submitted. See [Monthly report](/docs/team-leads/monthly-report/#review-it-and-mark-it-as-submitted). |
| Members need a background check | Off | Asks each Active, Reserve and Trainee member to do one, and tells staff who has not. Off: the steps on a record are for information only. See [Background check](/docs/team-leads/the-roster/#background-check). |
| Agency that runs the check | None chosen | One of the team's [served agencies](/docs/team-leads/served-agencies/). Members are told to send the form to it, and an approved record gets it as **Checked by**. |
| Blank form in the library | None chosen | A library item that is adopted and visible to members, which members open from **Get the form**. The form itself stays with the agency: ECTLogger never stores a signed copy. |
| Renew after (months) | Not set | How long an approved check stays good, 1 to 120 months. Blank: it never comes due again. |

</div>

## Link to a section team

A county team can report to a section team. Linking is what lets the section's leaders see the leadership and member list you choose to share. It is a request the section accepts.

1. On **Manage**, open **Section**.
2. Click **Request a link**, choose the **Section**, and click **Request**. The list holds listed section teams, and any section team you belong to.
3. Wait for the section's administrators to accept. Until then the tab says "Waiting for the section to accept". **Withdraw request** cancels it.

A team has one pending or active link at a time, and a section team can't link to another section. **End link** removes it, and the section's leaders no longer see anything.

Under **What the section sees**, each switch saves as soon as you click it:

- **Share leadership and their contact details** shows the section the people who hold a current title, such as EC or AEC. It also lets the section send [deployments and announcements to county leaders](/docs/team-leads/deployments/#reach-every-countys-leaders). A person's email and phone numbers appear only if that person turned on **Share my contact details with the section** on their own record.
- **Share the member list (names, callsigns, titles)** shows every teammate, with the same rule for contact details.
- **Share the county information sheet** shows the section your [county sheet](/docs/team-leads/county-sheets/).
- **Share what your EOC can work by radio** shares the bands, modes and last tests at each EOC you support on the county sheet and in [Capabilities](/docs/team-leads/section-capabilities/).
- **Share capability counts** adds counts from active members' station reports to Capabilities. This switch is separate from EOC sharing.
- **Share the monthly report** shows the section each month of your [monthly report](/docs/team-leads/monthly-report/#what-your-section-sees) once you mark it as submitted.
- **Share section meeting attendance** shows who represented your team at [section meetings](/docs/team-leads/section-meetings/).
- **Share this year's exercises** shows the section your [exercises](/docs/team-leads/exercises/#for-section-leaders), without members' names or the text of a report.

They are all on by default. Only teammates are ever shared; Interested, Former and External records are not. The tab shows a **Preview** of what the section sees.

On the section team's side, a section team's administrators open **Manage**, then **Section**. **Requests** lists the teams waiting, each with **Accept** and **Decline**. **Linked teams** lists the active links, each with **End link**. The section's own page shows its linked teams under **Teams**.

## Nets on the team page

Anyone who can open your team page can see **Team nets**. **Schedules** lists the schedules that count toward the team. **Recent nets** shows the latest 20 nets. People outside the team don't see drafts, and see a cancelled net, marked **Cancelled**, only until its date has passed. Select a name to open it.

To stop counting an item while your team is active:

1. On the team page, find the schedule or net under **Team nets**.
2. Click **Unlink** beside its name, then **Unlink** to confirm.

You need the team administrator permission. You can unlink a net owned by someone else. Unlinking a schedule clears the team for future nets. Nets it already created keep their own links.

A net or schedule labeled **Team only** can't be unlinked here, since that would open it to everyone. Ask its manager to turn **Team only** off first. See [Keep a net to its team](/docs/net-managers/creating-a-net/#keep-a-net-to-its-team).

## Next

[The roster](/docs/team-leads/the-roster/) covers the people on the list. [Applications](/docs/team-leads/applications/) covers how new people ask to join.
