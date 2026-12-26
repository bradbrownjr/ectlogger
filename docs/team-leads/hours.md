---
title: Team hours
summary: Reading the team's hours for a month, quarter, year or two dates, what counts, fixing time that doesn't, and downloading the report as a spreadsheet.
kind: How-to
audience: Team administrators and roster managers
owner: KC1JMH
revised: 2026-12-25
review_by: 2027-12-22
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/team-leads/hours/
---

# Team hours

The **Hours** page adds up the time people gave the team on its nets and tag boards. Team administrators and roster managers see everyone. Trainees, active members and reserves see the team's totals and their own time.

## Open the report

1. Click **Teams** in the top bar and open your team.
2. Click **Activities**, then **Hours**.
3. Choose the **Period**: **This month**, **Last month**, **Month**, **Quarter**, **Year** or **Two dates**. For two dates, fill in **From** and **To** and click **Show**.

Dates are in the team's time zone. The period is part of the page's address, so you can bookmark it or send it to another lead.

The page shows the totals, then **People**, then **Activities**. Click an activity to see who was on it. External guests are listed separately and are not in the team's totals.

For ARRL's Form 2, click **Monthly report** on this page. See [Monthly report](/docs/team-leads/monthly-report/). On a team in Maine, **Annual CERT report** is beside it. See [Annual CERT report](/docs/team-leads/cert-report/).

Time from imported activities appears here too. See [Importing past activities](/docs/team-leads/importing-past-activities/).

## Log your own time

Use this for time you put in on your own, such as returning equipment or updating the EMA's computers. Time on the team's nets and activities is already in the hours.

1. On the **Hours** page, click **Log time**.
2. Fill in **What you did**, and choose the **Purpose** and **Date**.
3. Choose **Start and end** and enter both, or **Total** and enter the hours and minutes.
4. Add travel if you want it on record, and click **Save**.

It counts right away and is marked **Reported**. Trainees, active members and reserves can log their own time. To correct or remove an entry, open it under **Activities** and use the pencil or the bin. A team administrator can do that for anyone, and a roster manager for the people they manage. Each change is written to the team's history.

Entries with the same words, purpose and date are one activity, so five people who cleaned the van are one event with five people's hours.

## What counts

- **Which nets and boards.** A net counts when its **Team** field names your team. Every tag board counts. A net and the tag board linked to it are one activity. Demo nets, cancelled nets and nets that never ran are left out.
- **A net check-in** runs from check-in to check-out, or to the close of the net if the check-out wasn't recorded. Time in the lobby before the net started is not counted.
- **A tag board visit** runs from arrival to departure. Time en route is not counted.
- **Who entered a check-in.** It counts when the person's own account entered it, or net control entered it under the person's primary callsign. Net control is the net's NCS or Logger, its manager, or its schedule's manager.
- **On the team that day.** Trainees, active members and reserves count. External guests are listed apart.
- **One minute counts once.** Someone on two nets, or a net and a tag board, at the same time gets that time once. The tag board keeps it over a net, and between two of a kind the one that started first. The page says how much was left out.
- **Logged time** with a start and an end adds only the minutes no net or tag board already has. A total has no times to compare, so it counts in full.
- **Travel** is shown beside the hours and is never added to them.
- **Periods.** An activity belongs to the day it started. A net from December 31 into January 1 is all in December.

Hours are shown to one decimal place, worked from whole minutes, so a column of rounded figures can differ from its total by 0.1.

## Fix time that is not counted

**Needs attention** appears above the lists when somebody was there and their time can't be counted, or needs confirming. Each line says why. Click the name, **Open the net** or **Open the activity** to get to where it is fixed.

<div class="table-scroll" markdown="1">

| Line | What to do |
|---|---|
| Tagged in with no departure time | Open the activity and use **Tag out**. See [Activities](/docs/team-leads/activities/#close-an-activity). |
| The net has not closed | Close the net. |
| On the net over 12 hours with no check-out recorded. Not counted until the time is confirmed | Click **Open the net** and enter when they checked out, or that they were there the whole time. See [Check-out times](/docs/net-control/closing-the-net/#fixing-check-out-times-later). The net's managers are emailed about it once. |
| On the net over 12 hours with no check-out recorded. Counted to the time logged until it's confirmed | The same. These hours are already in the totals, so check them before you use the figures. |
| Questions about joined dates or statuses | Open the person's record and check their status and membership dates. |
| The check-in belongs to an account that is not linked to their record | [Invite them to link their account](/docs/team-leads/invites-and-account-links/). |
| Logged under a callsign other than their primary one | If the log has the wrong callsign, correct it on the net. |
| More than one record on the team has this callsign | Check the callsign on each record. |

</div>

**Check-out times** covers stays of more than 12 hours only. A line about another missing time on a check-in stays.

A person who was not yet a member, had left, or was only interested on the day is listed under **Not counted** at the bottom of the page. There is nothing to fix.

## Download the spreadsheet

Team administrators and roster managers can click the download icon beside the page title (**Download as CSV**). The file holds the period on screen:

- one row for each person on each activity, with whole minutes, hours to two decimal places, where the time came from, and travel in its own column
- a row for each entry under **Needs attention**, with **Counted** set to No, the reason, and no hours

Add up **Minutes** for the rows whose **Member type** is Team to get the team's total. Each download is written to the team's [history](/docs/team-leads/exports-and-history/#history).
