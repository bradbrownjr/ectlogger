---
title: Keeping records
summary: What happens to a former member's details, how long applications and drafts are kept, the four retention settings, and removing a former member's contact details by hand.
kind: How-to
audience: Team administrators and roster managers
owner: KC1JMH
revised: 2026-12-10
review_by: 2027-12-09
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/team-leads/keeping-records/
---

# Keeping records

A team holds personal details about people who may never come back: their phone numbers, addresses and what they wrote in an application. ECTLogger lets a team set how long each kind is kept, and clears it for you once the time is up. This page covers what goes, what stays, and how to clear a former member's details right away.

## Former members

When someone leaves, move their record to **Historical** and give it a **Historical disposition** (**Left**, **Transferred**, **Silent key** or **Other**) and a **Historical date**. See [Stages](/docs/team-leads/the-roster/#stages). Their record stays on the roster as a Historical row, with their name, callsign, dates, unit number, titles, units and place in the history. A person who is Historical is not a teammate: they no longer see the team's directory, any permission they held stops working, and any change they had waiting for review is withdrawn.

Their contact details are the part with a time limit. They include any [team field](/docs/team-leads/team-fields/#contact-detail-fields) marked as a contact detail.

## The four retention settings

On **Manage**, open **Settings**, and look under **Keeping records**. Each setting is a number of days, from 30 to 3650, or the **Keep** box ticked, which means never delete.

<div class="table-scroll" markdown="1">

| Setting | Default | What it removes |
|---|---|---|
| Delete declined and withdrawn applications after this many days | 365 | An application that was declined, or that the applicant withdrew. Counted from the day it was declined or withdrawn. An approved application and one still waiting for review are never deleted |
| Delete unsent application drafts after this many days | 90 | An application a person started and never sent. Counted from its last change |
| Remove a former member's contact details after this many days | 730 | The contact details on a Historical record. Counted from its **Historical date**, or from the day its stage changed when no date was given |
| Delete imported files' original rows after this many days | 90 | What an imported roster file said, row by row, and what the import changed. Counted from the day it was imported. The import's totals and each row's outcome stay, and the people it added stay on the roster. Once this is gone the import can't be reversed. An import that was never finished is deleted after 14 days whatever this says. See [Importing your roster spreadsheet](/docs/team-leads/importing-your-roster-spreadsheet/) |

</div>

The page says "Applies once a day. Team history is always kept." The check runs once a day for every team, including an archived one, since archiving a team is no reason to hold on to people's details. If someone changes a setting, the next daily check uses it. A value outside 30 to 3650 is refused when you save.

## What clearing a former member's details removes

It removes the record's **email**, **cell phone**, **home phone**, whether it is **okay to text** or **okay to call**, and its **street address**, **town** and **county**. The record's email then reads as a team address with nothing in it, even if it used to follow the person's sign-in address. An invite that was still open is cancelled, and every invite to that record has its email address blanked, so an old link can't be used and the address isn't left on the team's books. This also applies to a record whose only address is the one an invite was sent to.

It keeps the name, callsigns, stage, joined and historical dates, unit number, titles, units, the staff note, skills and other memberships, and the person's own sharing choices. It never touches a record that isn't Historical, and a record that is already cleared isn't cleared twice. If the person still has an account, nothing happens to the account. Only what the team holds is cleared.

Each time, the team history gets a row: "Removed a former member's contact details: retention settings" (or "by staff"). Once a day that anything was deleted, one more row says "Removed records under the retention settings", such as "2 closed applications deleted, contact details removed for 1 former member". The rows name the numbers and never what was removed.

## Remove contact details now

Use this when a person asks you to, or when you don't want to wait for the setting. It is for a Historical record.

1. Open the record from the **Roster** and stay on **About**.
2. In the **Staff** panel, under **Contact details**, click **Remove contact details**. The button appears only on a Historical record that still holds a contact detail or an invite's address.
3. Read the question. It says it clears the person's email, phone numbers and address from the team's record, and that their name, callsign, dates and history stay. Click **Remove**.

Team administrators and roster managers who may change that record can do this. It can't be undone. Add the details again by hand if you were wrong, once the person gives them to you again.

## The team's history is not on a clock

The History tab keeps every row for as long as the team exists, and nothing prunes it. That is safe because it names what changed and never the contact details themselves. See [Exports and history](/docs/team-leads/exports-and-history/#history).

A person who wants everything the team holds about them gets it with **Download my record** on their own record; see [Your team record](/docs/operators/your-team-record/#download-my-record). The app has no button to delete a roster record.

## Next

[The roster](/docs/team-leads/the-roster/) covers moving a record to Historical. [Roles and permissions](/docs/reference/roles-and-permissions/#teams) says who may do what.
