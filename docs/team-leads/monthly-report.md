---
title: Monthly report
summary: The ARRL ARES Form 2 monthly EC report. Where each item comes from, changing where an activity is counted, typing your own figures, and marking a month as submitted.
kind: How-to
audience: Team administrators and roster managers
owner: KC1JMH
revised: 2026-12-25
review_by: 2027-12-24
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/team-leads/monthly-report/
---

# Monthly report

The **Monthly report** page works out ARRL's Form 2, the monthly report an Emergency Coordinator (EC) sends to the Section Emergency Coordinator, from the team's nets and [activities](/docs/team-leads/activities/). It lists the items in the form's order. ARRL's site has no import, so you copy each value into it. ARRL describes each item in its [instructions for the automated Form 2](https://ares.arrl.org/aresform2instructions.pdf).

Team administrators and roster managers can read the report. Team administrators and roster managers over the whole team can change it and mark it as submitted. A roster manager over units can only read it.

## Open the report

1. Click **Teams** in the top bar and open your team.
2. Click **Activities**, then **Hours**.
3. Click **Monthly report**.

The page opens on last month. Choose another with **Month** and **Year**. Dates are in the team's time zone, and an activity belongs to the month it started in. You can read the current month, but you can't mark it as submitted until it is over.

## Where each item comes from

<div class="table-scroll" markdown="1">

| Item | What ECTLogger fills in |
|---|---|
| 1. Section | The section team your team is linked to. Type it if there is none. |
| 2. Month and year | The month you chose. |
| 3. Jurisdiction | Nothing. Type your county, city or district. |
| Emergency Coordinator | The member with the title EC for the whole team, when there is one. |
| 4. Total ARES members | Active and reserve members at the end of the month. Trainees are not counted. |
| 5. Net sessions held | The team's nets that month that are counted as net sessions. |
| 6. Net sessions with an NTS liaison | Nothing. ECTLogger doesn't record a liaison, so type the number. |
| 7. Participants in nets | Stations checked in to those net sessions, each counted once for each net. Guests and visitors are included. |
| Activity details | The date, name and item of each event in items 8 to 15. |
| 8 to 15 | The number of events in each, and the members' time on them in hours. |
| Administrative and other comments | The names of the events in items 8 to 15. |

</div>

Section, jurisdiction and Emergency Coordinator are remembered for the next month once you type them.

Click an item's name to see the records behind it, with links to the nets, activities and people.

Person-hours are the members' time, worked out as on [Team hours](/docs/team-leads/hours/#what-counts). External guests and travel are not in them. Hours are shown to one decimal place, and the exact time is listed under the item.

## Where an activity is counted

A net and the activity linked to it are one line in the report. Each line is one event in items 8 to 15, or a net session in items 5 and 7.

- An activity's purposes decide the item. A drill starts with Exercise and an activation with Emergency. With more than one, the first in this list wins:

<div class="table-scroll" markdown="1">

| Purpose | Item |
|---|---|
| Emergency | 12. Emergency events |
| Exercise | 8. Exercises |
| Training | 9. Training events |
| SKYWARN | 13. SKYWARN events |
| Public service | 10. Public service events |
| Community service | 11. Community service events |
| Business meeting | 14. Meetings |
| Equipment maintenance | 10. Public service events |
| Other | 15. Unclassified events |

</div>

- A net linked to a business meeting counts in items 5 and 7 as well, because the net was held too. With any other purpose, the net counts only in that item.
- A net with no purpose is a net session, in items 5 and 7.
- A net with a drill plan and no purpose goes to item 9. ARRL asks for special training nets, such as for a Simulated Emergency Test, to be reported there and not in item 5.
- An activity with no purpose goes to item 15.
- Time members [logged themselves](/docs/team-leads/hours/#log-your-own-time) goes by the purpose they chose. Move it if it shouldn't be an event of its own.
- An activity with no sign-ins recorded is left off, unless a net is linked to it.

To move an activity, choose another item in its **Counted in** box under **Activities**. To leave it off, choose **Left off the report** and say why.

## Type your own figure

Open an item, type under **Your figure**, and click **Save**. The line then shows your figure and, under the name, what ECTLogger counted. The **Use** button goes back to ECTLogger's figure. To change the activity details or comments, click **Edit**.

## Needs attention

**Needs attention** lists time that can't be counted, as on [Team hours](/docs/team-leads/hours/#fix-time-that-is-not-counted), and anyone whose record can't say whether they were a member at the end of the month. Those people are not in item 4. A record added after the month, with no joined date, is one of these.

## Review it and mark it as submitted

On an ARES team, the administrators are emailed when a month is over, and once a week until it is marked as submitted. A team that has never used the report and recorded nothing that month gets no email. To turn it off, open **Manage**, then **Settings**, and untick **Email administrators when a monthly report is waiting**.

1. Check the figures, and anything under **Needs attention**.
2. Click the copy button beside each value and paste it into ARRL's form.
3. Send the form on ARRL's site.
4. Back in ECTLogger, click **Mark as submitted**. The page then says who reviewed the figures and entered them in Form 2, and when. If anything under Needs attention is still open, the confirmation says how many. You can submit anyway.

A submitted month shows the figures and records as they were when you marked it. If the records change later, the page lists the items that now count differently and leaves the submitted figures alone. **Reopen** takes the mark off so the month can be changed and submitted again.

ECTLogger does not send the report to ARRL.

## What your section sees

If your team has an active [link to a section](/docs/team-leads/setting-up-a-team/#link-to-a-section-team), its leaders can read the month here once you mark it as submitted: the figures, both texts and the Emergency Coordinator's name. They don't see the activities, people or times behind them. The figures are added into the [section report](/docs/team-leads/section-report/). Reopening the month takes it out until you submit it again.

To stop sharing it, open **Manage**, then **Section**, and turn off **Share the monthly report**.

## Keep a copy

- **Save as PDF** (the PDF icon) makes a printable copy of the items and text.
- **Download as CSV** (the download icon) makes a spreadsheet with one row for each item, then the members, net sessions, stations and events behind them.

Changes, submissions, reopening and downloads are written to the team's [history](/docs/team-leads/exports-and-history/#history).
