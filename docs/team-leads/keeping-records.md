---
title: Keeping records
summary: Keeping records current with a review period, reminders and follow-ups; what happens to a former member's details; the retention settings; and removing a former member's contact details by hand.
kind: How-to
audience: Team administrators and roster managers
owner: KC1JMH
revised: 2026-12-30
review_by: 2027-12-09
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/team-leads/keeping-records/
---

# Keeping records

A roster goes out of date: people move, change numbers and stop answering. The first part of this page covers keeping records current: a review period, the reminder email, and recording a phone call or a paper form.

A team also holds personal details about people who may never come back: their phone numbers, addresses and what they wrote in an application. ECTLogger lets a team set how long each kind is kept, and clears it for you once the time is up. The rest of the page covers what goes, what stays, and how to clear a former member's details right away.

## Keep records current

Every record shows when it was last confirmed and by whom: "Confirmed Dec 9, 2026 by the member", "Confirmed Dec 9, 2026 by KC1ABC" for a lead who confirmed it for them, or "Never confirmed". A record is confirmed when the member clicks **Confirm record** on their own record, when a lead clicks **Confirm record** for them, or when a lead records a follow-up that confirmed it. Changing a field does not confirm the record.

### Set a review period

On **Manage**, open **Settings** and fill in **Days between record reviews**, from 30 to 1095. It is blank on a new team, and while it is blank no record is ever called due or overdue, nothing is listed under **Needs attention**, and no reminder goes out. Records still show when they were last confirmed.

With a period set, a Trainee, Active or Reserve record is reviewed that many days after it was last confirmed. A record that was never confirmed counts from its **Joined** date, or from the day it was added when it has none. Interested, External and Former records are never reviewed.

- **Due soon**: from **Due soon (days ahead)** (30 unless you change it) before the review date, through the review date itself.
- **Overdue**: from the day after the review date.

The days are counted in UTC, the same for everyone whatever their time zone, so a record turns overdue at 7 PM Eastern (8 PM in summer) on its review date.

On the record, the **Record** section says "Review due Mar 4, 2027" or "Review overdue since Mar 4, 2027". On the roster, the **Last confirmed** column adds "review due soon" or "review overdue", and two more views, **Review overdue** and **Review due soon**, list those records. They show only once the team has a review period.

### Needs attention

The team's home page has a **Needs attention** list for whoever has something to do there, soonest first, each row opening the page where it is done. A person with nothing to do sees no list.

<div class="table-scroll" markdown="1">

| Row | Who sees it |
|---|---|
| Add a second administrator | The team's only administrator, once somebody else on the team has an account. See [Have a second administrator](/docs/team-leads/setting-up-a-team/#have-a-second-administrator) |
| Applications waiting for a decision | Team administrators and roster managers over the whole team |
| Change requests waiting for review | Roster staff over the record |
| Accounts to confirm | Roster staff over the record |
| Records overdue for review or due soon | Roster staff, counting the records in their units. It opens the roster filtered to them |
| Members missing required training, or with a renewal due soon | Roster staff, counting the members in their units, once the team has chosen its training. It opens the roster filtered to them. See [Training](/docs/team-leads/training/#who-still-needs-training) |
| Background checks still to do, such as "3 not started, 2 waiting on the agency" | Roster staff, counting the members in their units, once the team asks for a background check. It opens the roster filtered to them. See [Background check](/docs/team-leads/the-roster/#background-check) |
| Your team record is due (or overdue) for review | The member, on their own record |
| Your background check is to do, or waiting on the agency | The member, on their own record, once the team asks for a background check. See [Your team record](/docs/operators/your-team-record/#background-check) |
| A library item past or near its review date | Team administrators, library editors, and the item's owner and deputy. A replaced item is left out |

</div>

A row goes away when the work is done. An overdue row stays until then.

### Reminder emails

**Email members whose record review is overdue**, in **Settings**, is off on a new team. Turn it on and set a review period, and once a day each member whose record is overdue gets an email: "Your *team* record is due for review". It names the review date, links to their record, and says "If nothing changed, open it and choose Confirm record."

- A member is emailed once when the record becomes overdue, then at most every 30 days while it stays overdue.
- Only Trainee, Active and Reserve members with a linked account and an email address are emailed. To reach someone with no account, [ask them to update](/docs/team-leads/the-roster/#ask-members-to-update-their-records), which sends an invite.
- A record linked to an account that turned off email in its profile settings is not emailed. ECTLogger has no separate setting for team email.
- When the email goes to the account's own sign-in address it carries the usual unsubscribe link. When it goes to an address the team holds for the member, it carries a note that it went to the address on their team record, and no unsubscribe link, since that mailbox may be shared.
- Nothing is sent from an archived team, or while the site's email is turned off.

Each reminder adds a row to the team's History, "Emailed a review reminder", without the address. A reminder that goes unanswered changes nothing: the record keeps its status. Follow up by phone or in person instead.

To ask people yourself, at any time and with no review period set, use [Ask to update](/docs/team-leads/the-roster/#ask-members-to-update-their-records) on the roster.

### Record a follow-up

When you reach someone by phone, on paper or in person, record it so the next lead knows.

1. Open the record from the **Roster** and click the **Staff** tab.
2. Under **Follow-ups**, click **Record a follow-up**.
3. Pick **How** (Phone, Paper, In person or Other), the **Date** (today unless you change it), and the **Outcome**: Confirmed, Updated, No answer, Wrong number or Left message. Add a **Note** if it helps. Only team staff can read it.
4. Click **Record**.

An outcome of **Confirmed** or **Updated** also confirms the record, as you. Make the changes themselves on the record's tabs as usual. Follow-ups are listed on the **Staff** tab, newest first, with who recorded each one and when the member was last emailed a reminder. The member never sees them. The History page shows "Recorded a follow-up: phone, no answer" without the note.

Roster staff over the record can record a follow-up. A site administrator in admin mode can read them and can't add one.

## Former members

When someone leaves, move their record to **Former** and give it **Why they left** (**Left**, **Transferred**, **Silent key** or **Other**) and **Date left**. See [Member status](/docs/team-leads/the-roster/#member-status). Their record stays on the roster as a Former row, with their name, callsign, dates, unit number, titles, units and place in the history. A person who is Former is not a teammate: they no longer see the team's directory, any permission they held stops working, and any change they had waiting for review is withdrawn.

Their contact details are the part with a time limit. They include any [team field](/docs/team-leads/team-fields/#contact-detail-fields) marked as a contact detail.

## Retention settings

On **Manage**, open **Settings**, and open the **Keeping records** section. Each setting is one line: a days box, from 30 to 3650, and a **Keep** box, which means never delete.

<div class="table-scroll" markdown="1">

| Setting | Default | What it removes |
|---|---|---|
| Delete declined and withdrawn applications after this many days | 365 | An application that was declined, or that the applicant withdrew. Counted from the day it was declined or withdrawn. An approved application and one still waiting for review are never deleted |
| Delete unsent application drafts after this many days | 90 | An application a person started and never sent. Counted from its last change |
| Remove a former member's contact details after this many days | 730 | The contact details on a Former record. Counted from its **Date left**, or from the day its status changed when no date was given |
| Remove places, tasks and notes this many days after an activity or deployment closes | Kept | Nothing, unless you untick **Keep** and enter a number of days. Then it removes place names, location links, tasks, expected arrival times and all notes in [Activities](/docs/team-leads/activities/), including handover briefings, notes on hearing from someone and reasons for voiding a visit. The activity's own place is removed too, and so is the place of a planned one it was started from. Its purposes, agenda, notes, after-action report and files stay. People, times, travel minutes, who recorded each change and the channel stay. For [Deployments](/docs/team-leads/deployments/), only the notes on calls and answers are removed. Who was called, when, and what they answered stay. |
| Delete imported files' original rows after this many days | 90 | What an imported roster file said, row by row, and what the import changed. Counted from the day it was imported. The import's totals and each row's outcome stay, and the people it added stay on the roster. Once this is gone the import can't be reversed. An import that was never finished is deleted after 14 days whatever this says. See [Importing your roster spreadsheet](/docs/team-leads/importing-your-roster-spreadsheet/) |

</div>

The page says "Applies once a day. Team history is always kept." The check runs once a day for every team, including an archived one, since archiving a team is no reason to hold on to people's details. If someone changes a setting, the next daily check uses it. A value outside 30 to 3650 is refused when you save.

## What clearing a former member's details removes

It removes the record's **email**, **cell phone**, **home phone**, whether it is **okay to text** or **okay to call**, and its **street address**, **town** and **county**. The record's email then reads as a team address with nothing in it, even if it used to follow the person's sign-in address. An invite that was still open is cancelled, and every invite to that record has its email address blanked, so an old link can't be used and the address isn't left on the team's books. This also applies to a record whose only address is the one an invite was sent to. The **Contact** answers in the applications the person sent the team are removed too, and the rest of each application stays.

It keeps the name, callsigns, status, joined and left dates, unit number, titles, units, the staff note, skills and other memberships, training records and certificate files, and the person's own sharing choices. It never touches a record that isn't Former, and a record that is already cleared isn't cleared twice. If the person still has an account, nothing happens to the account. Only what the team holds is cleared.

Each time, the team history gets a row: "Removed a former member's contact details: retention settings" (or "by staff"). Once a day that anything was deleted, one more row says "Removed records under the retention settings", such as "2 closed applications deleted, contact details removed for 1 former member". The rows name the numbers and never what was removed.

## Remove contact details now

Use this when a person asks you to, or when you don't want to wait for the setting. It is for a Former record.

1. Open the record from the **Roster** and click the **Staff** tab.
2. Under **Contact details**, click **Remove contact details**. The button appears only on a Former record that still holds a contact detail or an invite's address, or whose application does.
3. Read the question. It says it clears the person's email, phone numbers and address from the team's record and any application they sent, and that their name, callsign, dates and history stay.
4. If the person asked for their training to be deleted too, tick **Also delete their training records and certificates**. It starts unticked, and shows only when the record holds training. This deletes every training record, level sign-off and certificate file on the record.
5. Click **Remove**.

Training stays when someone leaves, the way issued items do, and the retention settings never delete it. It goes only when the person asks. The history row says how many records, sign-offs and certificates were deleted, never which.

If the contact details are already gone, for example removed by the retention setting, the **Staff** tab shows **Training records** instead, while the record still holds training. Click **Delete training records**, read the question, and click **Delete**.

Team administrators and roster managers who may change that record can do this. It can't be undone. Add the details again by hand if you were wrong, once the person gives them to you again.

## The team's history is not on a clock

The History page keeps every row for as long as the team exists, and nothing prunes it. That is safe because it names what changed and never the contact details themselves. See [Exports and history](/docs/team-leads/exports-and-history/#history).

A person who wants everything the team holds about them gets it with **Download my record** on their own record; see [Your team record](/docs/operators/your-team-record/#download-my-record). The app has no button to delete a roster record.

## Next

[The roster](/docs/team-leads/the-roster/) covers moving a record to Former. [Roles and permissions](/docs/reference/roles-and-permissions/#teams) says who may do what.
