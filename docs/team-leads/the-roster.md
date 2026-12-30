---
title: The roster
summary: Finding who can work a band and mode, saving a search as a team view, adding a record for someone with no account, the six statuses and what each one grants, units, titles and unit numbers, background check steps, confirming a record, and reviewing the changes members ask for.
kind: How-to
audience: Team administrators and roster managers
owner: KC1JMH
revised: 2026-12-30
review_by: 2027-12-09
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/team-leads/the-roster/
---

# The roster

Open **Teams** in the top bar, open the team, and click **Roster**. As a team administrator or roster manager you see every record on it, with a search box, a row of views, and the staff columns: status and participation, deployment, and when each record was last confirmed. A **+** button (**Add member**) at the bottom right adds a record. **Import** and **Export** beside the page title bring in a spreadsheet (see [Importing your roster spreadsheet](/docs/team-leads/importing-your-roster-spreadsheet/)) and download the roster (see [Exports and history](/docs/team-leads/exports-and-history/)).

**Search name or callsign** narrows the list as you type. The views under it are chips, each with a count. Clicking one filters the list, and the line under the chips says what it holds. These built-in views are the same for every team. A team can add its own after them: see [Saved views](#saved-views).

<div class="table-scroll" markdown="1">

| View | What it holds |
|---|---|
| All | All roster records |
| Deployable | Active and willing to deploy |
| Unable to deploy | Active and unable to deploy |
| Reserve | Reserve members |
| Home-based | Active or reserve members supporting from home or remotely |
| Trainees | Trainees |
| Interested | Interested, not yet in training |
| Former | Former members |
| Deployment unclear | Deployment is conditional or not known, former members left out |
| Asked to update | [Asked to check their record](#ask-members-to-update-their-records), and not confirmed since |
| No account | Trainee, active and reserve members who have not linked an account |
| Review overdue | Records past their review date. Only once the team has a review period |
| Review due soon | Records whose review date is coming up. Only once the team has a review period |
| Training needed | Missing a required course, or a renewal is due soon. Only once the team has chosen its training |
| Background check needed | Active, reserve and trainee members whose background check is not approved, or is due again. Only once the team asks for a background check |

</div>

A person can be in more than one view, so the counts don't add up to the total. Deployment and where someone takes part are things the member sets on their own record, or a lead sets when helping them.

A roster manager over units sees the whole list too. Only the records in their units open in full, and they can change only those.

## Ask members to update their records

You can ask one member, several, or everyone to check their status, contact details, availability, stations and equipment. It is the next step after [importing a roster](/docs/team-leads/importing-your-roster-spreadsheet/).

1. On the **Roster**, tick the box beside each person. The box at the top of the list ticks everyone listed, so pick a view first to ask only some, such as **No account**. On a phone it is **Select all**.
2. Click **Ask to update**.
3. Check who gets an email, who doesn't, and why. Nothing has been sent yet.
4. Click **Send**.

What each person gets depends on whether they have an account:

- **No account** - an invite to create one and join the team. See [Invites and account links](/docs/team-leads/invites-and-account-links/).
- **An account** - an email with a **Check my record** button. Their team page also shows "Your team asked you to check your record" until the record is confirmed.

Both emails give your name, your callsign and the team's name. A reply goes to you, at the address on your own team record, or your sign-in address if the record has no other. The dialog shows which one.

To ask one person, you can also open their record and click the **Staff** tab: **Invite** for a record with no account, or **Ask to update** for one with an account.

### Who isn't emailed

The dialog names anyone left out, with the reason:

- They have no email address on the record. Add one, or call them and [record a follow-up](/docs/team-leads/keeping-records/#record-a-follow-up).
- They were asked in the last day.
- They are Interested, External or Former. Only trainees, active members and reserves can open their own record.
- They turned off email from ECTLogger, or their mail server refused an earlier email.
- Their account link is waiting for your review.
- You reached a limit: 250 people a day for you, and 3 invites a day for one mailbox.

### See who has answered

The **Last confirmed** column shows "Asked" with the date until the record is confirmed, by the member or by a lead for them. The **Asked to update** view lists everyone who hasn't answered. "Request email not sent" means the email didn't go out, and you can ask again.

## Find who can work a band and mode

The station search looks at members' stations, the ones they list on the **Stations** tab of their record. It is out of the way until you click **Search stations** at the top of the page. It opens by itself while a search is on.

1. Click **Search stations**. The first line reads **Needs**.
2. On that line, pick what one station must have: **Station type**, **Band**, **Mode**, **Used for**, **Power** (**Battery** or **Backup power**) and **At least (watts)**. A part left on **Any** doesn't count. A Winlink mode or use adds **Path**.
3. To ask for more than one thing, click **Add a line**. Each line is answered on its own, so 40m SSB at home and 2m FM in the truck are two lines. With two or more lines, choose **All lines** (every line must be met) or **Any line** (one is enough).
4. Turn on **Tested only** to count a line only when its newest test worked. **Reviewed only** also needs a team lead to have reviewed that test.
5. Active members are always searched. Under **Also search**, click **Reserve** or **Trainees** to add them. Former members are never searched.
6. If the team has chosen its training, **Required training** adds the required courses at the team's first level: **Recorded** or **Checked by staff**.

**Clear** turns the search off. **X** at the end of a line removes it.

### The four groups

The roster splits into four groups, and each member's line says why they are in it:

- **Matches** - a station on their record does what each line asks: the band and mode are listed together under **What works here**, or the station lists only one band or one mode, so the pairing is clear. With **Tested only**, the newest test of that line worked.
- **Needs confirmation** - close, but something isn't recorded. The station lists the band and the mode but no line pairs them, a part such as power isn't stated, the line's last test failed, or the station uses an item the member marked out of service (the line says "equipment out of service" and names it). With **Tested only**, also a line that isn't tested, whose last test partly worked, or that needs a retest, and with **Reviewed only** one whose test isn't reviewed. Ask them, or record a test on their record.
- **Does not match** - their stations say they don't have something you asked for, such as a band their list leaves out. Folded, with its count.
- **Not stated** - they list no stations. Folded, with its count. They haven't said either way, so ask them rather than ruling them out.

With **Required training** set, a member missing a required course is under **Does not match**, and one whose courses are recorded but not yet checked is under **Needs confirmation** when you asked for **Checked by staff**.

The search works with the search box and the view chips: it looks only at the records they leave in the list. A roster manager over units searches only the records in their units; the line under the list says how many were left out.

### Tests and reviews

A member's stations are what they reported, and so is the equipment they list for them on the **Stations** tab. A station's out-of-service item only ever makes a line **Needs confirmation**, never **Does not match**: the search can't know whether the broken item was the one the line needs, so ask. A working station of the same member answers the line on its own. The serial numbers on the equipment list are private to the member and to staff over the record; the search never shows them. A test, recorded on the record's **Stations** tab with **Record a test**, notes that a line worked, partly worked or failed on a day. A test you record on a member's record counts as reviewed. One the member records shows **Review** in their **Test history** until a team lead reviews it. Each test shows who recorded it and who reviewed it.

## Saved views

A saved view is a question the team asks of its roster often, kept under a name: "Deployable with a 40m SSB station", "Reserve with Winlink". It holds one built-in view and, if you want, a station search. It holds no names or records, so what it shows is always the roster as it is now.

Saved views are the team's, not yours alone. Everyone who manages the roster sees them, and no member, teammate, section leader or visitor does. A view never shows anyone more than they could already see: a roster manager over units who opens a view saved by the team administrator finds only the records in their units, and the line under the list says how many were left out.

**Save a view**

1. Pick the built-in view you want, and click **Search stations** if the view needs one. Fill it in as for [any search](#find-who-can-work-a-band-and-mode).
2. Under the search, click **Save as view**.
3. Type a name and click **Save**. A name is at most 60 characters and can't repeat another view's name, whatever its capital letters. A team can keep 50 views.

The new view appears as a chip after the built-in ones, with a bookmark on it. With no search filled in, **Save as view** keeps the built-in view alone.

**Open a view**

Click its chip. The station search opens with its lines filled in, and under the chips the line reads the built-in view's description, a semicolon, and the search in words: "Deployable; All of: 2m, FM voice; 40m, SSB. Tested only." The next line says who saved it and when. Above the results, **Results as of** gives the time they were read. Click a built-in chip to leave the view.

A link ending in `?view=saved-12` opens a view directly. If that view has been deleted, the roster opens on **All** with no message.

**Change a view**

Whoever saved a view, and any team administrator, can change it. While one is selected, a menu button (three dots) appears beside its description:

- **Save changes** keeps the built-in view and search now on screen as the view's question. It is available once they differ from what was saved, and the line under the chips says "Changed since saved" until you use it.
- **Rename** changes the name.
- **Delete** asks you to confirm, then removes the view for everyone. No record changes.

If the search options change after a view was saved, its search may no longer fit. The view then opens on its built-in view alone, and a line under the chips says so. Whoever can change it opens the search, adjusts it and chooses **Save changes**; everyone else is told it needs updating by whoever saved it.

Anyone else who manages the roster can use the view and can save a changed copy under a new name with **Save as view**.

The team's **History** records each save, change and delete with the view's name only: "Saved a roster view: Deployable HF". It never lists what the view asks.

## Add a record for someone without an account

Use this for a volunteer who has not signed in to ECTLogger, or for someone you are keeping on the team's list for the record. Their details stay yours to keep up until they link an account.

1. On **Roster**, click **Add member**.
2. Type a **First name** or a **Last name**. One of the two is required.
3. Fill in **Callsign**, **Email**, **Cell phone** and **Home phone** if you have them.
4. Choose the **Member status**. New records start at **Interested**. **Former** also asks for **Why they left** and **Date left**.
5. Under **Units**, choose the units the person belongs to. A whole-team lead can leave this empty. A roster manager over units must choose at least one, and the list offers only their own.
6. Click **Add member**. The new record opens.

An email address on a record with no account is only a place to reach the person. It does not let them sign in. To give them access to their own record, [invite them to link an account](/docs/team-leads/invites-and-account-links/).

A record can't be deleted from the app. When someone leaves, move it to **Former**, and see [Keeping records](/docs/team-leads/keeping-records/) for what happens to their details.

## Open a record

Click a name on the roster. The line under the name shows the callsign, status, joined date, unit number, current titles, and when the record was last confirmed, with **Confirm record** at the end.

The tabs are **About**, **Contact and sharing**, **Participation** and **Stations** (their stations in **Home**, **Vehicles** and **Deployable** sections, then their **Equipment**), the same as the member sees, and **Staff**, which only roster staff over the record see. **Staff** holds the account invite, status and dates, unit number, titles, units, [issued items](/docs/team-leads/issued-items/), follow-ups and the staff note.

**Save changes** at the bottom saves what you changed on every tab at once, the status, dates and staff note included, and **Discard** drops it. The buttons on the **Staff** tab, such as **Issue next**, **Add title** or **Add an item**, act at once, as do the stations, equipment and tests on **Stations**.

## Member status

A person's status is on their record and in the **Status and participation** column. Change it on the record's **Staff** tab, under **Membership**: pick the **Member status**, set **Joined** if you know the date, and click **Save changes**.

<div class="table-scroll" markdown="1">

| Member status | What it means | What it grants |
|---|---|---|
| Interested | Interested in joining, not yet in training | Nothing. Not a teammate, and any permission held is suspended |
| Trainee | In training | A teammate: sees the team's page and directory, and permissions count |
| Active | A working member | The same as Trainee |
| Reserve | A reserve or stand-by member, who helps when they can | The same as Trainee |
| Former | A former member | Nothing. On the record it needs **Why they left** (**Left**, **Transferred**, **Silent key** or **Other**) and **Date left**. Their contact details are removed on the schedule in [Keeping records](/docs/team-leads/keeping-records/) |
| External | Someone who took part but isn't a member, such as a guest at a meeting | Nothing. The team isn't listed under **Your teams** for them, and they can still apply |

</div>

Moving someone to Former withdraws any change they had waiting for review.

When a person holds a permission on the team, only a team administrator can move them between Trainee, Active or Reserve and the other statuses, since that turns the permission on or off. A roster manager sees a note under **Member status** and only the statuses they can choose.

### Hand over what someone holds

A team administrator sees **Hand over** under **Membership** on the **Staff** tab. It lists the library items, open actions, activities, equipment and permissions the person holds, and moves the library items and open actions to a teammate in one step. When you set the status to **Former**, the same list shows there. It never stops you from saving. See [Hand over a member's work](/docs/team-leads/open-actions/#hand-over-a-members-work).

## Put a record in a unit

On the record's **Staff** tab, under **Units**:

1. Click **Add to a unit**, choose the **Unit**, and tick **Primary unit** if it is their main one.
2. Click **Add to unit**.

A person can be in several units and has one primary. **Make primary** moves the mark, and **Remove** takes them out of a unit. A roster manager over units can add or remove only units they cover. A record in no unit can be changed only by a whole-team lead.

## Titles

A title records an appointment, such as EC or AEC. It grants no permission. Give the person a permission on [Setting up a team](/docs/team-leads/setting-up-a-team/#give-out-permissions) if the job needs one.

1. On the **Staff** tab, under **Titles**, click **Add title**.
2. Type the **Title** (up to 60 characters). Choose a **Unit**, or leave **Whole team**. **Appointed by** and **Start date** are optional.
3. Click **Add title**.

**End title** asks for an **End date**. An ended title moves under **Past titles** and stays on the record. A title you add or end by hand is never deleted.

### Titles added by an import

A title that came from a [spreadsheet import](/docs/team-leads/importing-your-roster-spreadsheet/) shows under **Titles** as **Pending review**. It is not a title yet: it isn't on the roster, the directory, exports or the section share, and only roster staff see it on the record.

A team administrator reviews it on the person's record:

- **Approve** makes it a current title from today.
- **Decline** deletes it. It was never held, so it doesn't go under **Past titles**.

A roster manager sees the title waiting but can't approve or decline it. A title waiting for review can't be ended; approve or decline it first.

## Unit numbers

Some agencies give each volunteer a number. The **Unit number** section of the **Staff** tab has three buttons:

- **Issue next** gives the person one more than the highest number the team has ever issued. The first one comes from **First unit number to issue** in Settings.
- **Enter a number** sets a number of your choosing.
- **Clear** takes the number off the record.

The team keeps a ledger of every number it has issued, and a number is never issued twice. Entering one that was used before is refused: "Unit 14 was issued before and is not reused." Clearing a number keeps it in the ledger.

## Staff note

The **Staff note**, at the bottom of the **Staff** tab, is for the people who keep the roster. Type it and click **Save changes**. The box says "Only team staff can read this." The person it is about, teammates and section leaders never see it, and it is not in an export. That includes you: your own record has no staff note box, and other staff keep that note. It is not cleared when a former member's contact details are removed.

## Change a member's details for them

The **Contact and sharing** and **Participation** tabs hold what a member keeps up themselves, and you can change it for them when they ask. Click **Save changes** at the bottom.

- **Name, callsign and GMRS callsign** can be typed only on a record with no account. On a record with an account they come from the person's own account.
- **Sharing** choices, **Share the member’s contact details with the team** and **Share the member’s contact details with the section**, are the member's to make. To change one for them, tick **The member asked for this change** first. The record then says "Last changed" with the date, "at the member’s request".
- **Background check** is a step with a date for each, and who checked. See [Background check](#background-check).

## Background check

A background check has four steps, kept on the member's record under **Contact and sharing**. The step says where it stands, and each step keeps its own date:

- **Not started** - the member hasn't been given the form.
- **Sent** - the team gave the member the form.
- **Submitted** - the member returned it to the agency.
- **Approved** - the agency told the team the check is done.
- **Unknown** - it hasn't been set. Every record starts here.

There is no "not approved" step. ECTLogger never records the outcome of a check that did not clear, a date of birth, the form, a scan of it, or any detail of a result. The member sends the signed form to the agency, and the agency keeps it. If a check does not clear, handle the person's membership as you would any other change of status.

To set a step, open the member's **Contact and sharing** tab, pick the **Step**, and click **Save changes**. The step's date starts as today and can be changed. **Checked by** is one of the team's [served agencies](/docs/team-leads/served-agencies/). Choosing **Approved** fills it in from the agency set under **Settings**, when there is one. A roster manager over units changes only the records in their units.

The member can mark their own record **Submitted** with **I sent the form**, from Unknown, Not started or Sent, or from Approved once the renewal is due. The submitted date is the day they click it. They cannot mark it Approved or change any other date. The approved date stays on the record until you approve the new check.

**Members need a background check** is off on a new team. While it is off, the steps are for information only and nothing is asked of anyone. Turn it on under **Background check** in **Settings** and:

- Each Active, Reserve or Trainee member who is not approved sees a row under **Needs attention** on the team's home page. See [Your team record](/docs/operators/your-team-record/#background-check).
- Staff see a **Background check needed** view on the roster, and a chip on each record that says why, such as **Background check: Sent**. **Needs attention** shows a row such as "Background checks: 3 not started, 2 waiting on the agency", counting the records in your units.
- A step never stops anyone from checking in, deploying, holding a net role or answering a deployment.

**Renew after (months)** is blank on a new team, which means an approved check never comes due again. Set it and an approved record is due again that many months after its approved date, and appears in the view and the count as **Renewal due**. A record that is Approved with no approved date is never called due: set the date to start the count. To start a renewal, move the member back to **Sent** when you give them a new form.

Settings and the import and export columns are in [Set up a team](/docs/team-leads/setting-up-a-team/#settings), [Exports and history](/docs/team-leads/exports-and-history/) and [Importing your roster spreadsheet](/docs/team-leads/importing-your-roster-spreadsheet/).

## Confirm a record

**Confirm record**, at the end of the line under the person's name, notes that someone checked the record's details and they are still right. The same line says when it was last confirmed and by whom. The member has the same button on their own record, and a lead can click it for them. To note a phone call or a paper form, record a follow-up instead. See [Keep records current](/docs/team-leads/keeping-records/#keep-records-current), which also covers the review period and reminders.

## Review a change a member asks for

A member changes most of their own record at once: contact details, address, **Background skills**, **Other teams**, **Deployment willingness**, how they take part, and the two sharing choices. Three things wait for you: their **status**, a **title** and their **unit number**.

When a member asks, a panel appears at the top of the **Roster** tab: **1 change waiting**, or **3 changes waiting**. Each line gives the member, the field and the value they want, such as "Member status: Active", and any note they wrote.

- **Approve** makes the change, the same as if you had made it on the record. A title is added with no unit or dates, which you can fill in on the record. A unit number with nothing typed means **Issue next**.
- **Decline** asks you to confirm, and says "They will have to ask again." Declining sends the member no message.

A roster manager over units sees and decides only the requests for records in their units. A member can have one request waiting for each field; a new one replaces the old one.

## When someone else changed the same record

Records, units, settings and applications each remember the state you opened them in. If you save after another lead has saved first, the app refuses yours with "Someone else changed this. Reload to see their change." and a **Reload** button. Your unsent edits stay on the screen until you click it. **Reload** fetches the other change and drops your unsaved edits, so copy anything you want to keep before you click it, then make your change again.

## Next

[Importing your roster spreadsheet](/docs/team-leads/importing-your-roster-spreadsheet/) covers bringing in a whole roster at once. [Applications](/docs/team-leads/applications/) covers people who ask to join. [Invites and account links](/docs/team-leads/invites-and-account-links/) covers giving a record an account.
