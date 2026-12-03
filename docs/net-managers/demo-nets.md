---
title: Try ECTLogger with a demo net
summary: Making a practice net that stays out of your club's record and deletes itself, for evaluating the app or training an ARES team or club.
kind: How-to
audience: Net managers, and anyone evaluating ECTLogger or training a team
owner: KC1JMH
revised: 2026-12-03
review_by: 2027-09-19
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/net-managers/demo-nets/
---

# Try ECTLogger with a demo net

A demo net is a practice net. It works like any other net, and it deletes itself. Use one to learn the app, to show a club what a net looks like, or to train new net control operators without adding a real-looking net to anyone's history.

You make one by creating a schedule of the type **Demo (deletes itself)**. Each net it produces is a demo net.

## What a demo net does

- **It works like a real net.** Check-ins, chat, the report, the net's own statistics page and the Archived Nets list all work. Anyone can see it and check in, so you can have a few people join from their own phones.
- **It's labeled.** Its card and page carry a **Demo** chip, and a banner on the net's page says when it will be deleted.
- **It stays out of the club's record.** Its nets don't count in site or schedule statistics, profile counts, or leaderboards, and don't appear in the calendar or the RSS feed.
- **It sends almost nothing.** Nobody can subscribe to a Demo schedule. It sends no reminders or net-start emails and has no distribution list. The closing email goes only to the person who closed the net, and only if their profile settings allow net-close emails.

## Make a demo schedule

1. Click **Schedule** in the top navigation bar, then the **+** button.
2. Give the schedule a name on **Basic Info**.
3. On the **Schedule** tab, set **Schedule Type** to **Demo (deletes itself)**.
4. Fill in whatever else you want to try, such as frequencies or a script, and save.

A demo schedule follows the same limits as any schedule: the account age, the number of nets you've taken part in, and the daily limit. See [a brand-new account may have to wait](/docs/net-managers/recurring-schedules/#a-brand-new-account-may-have-to-wait).

If you start by filling in a net's name on the **Create Net** form and the name begins with z, test, demo or dev, the form asks "Trying things out? Use a demo net." and **Use Demo** takes you to a new schedule with the type already set.

## Run it

A demo schedule creates nothing on its own. Like an Ad-Hoc schedule, you start it by hand: click **Create** on the schedule's card in the Scheduler, then open the lobby or start the net as you would for any net. [Run your first net](/docs/start/run-your-first-net/) walks through the steps.

Try the parts you'd use on a real net. Log some check-ins, send a chat message, and open the **Reports** menu once the net is closed. The [report and exports](/docs/net-managers/reports-and-exports/) are built from the demo net the same way as for a real one.

## Close it

**Close net** on a demo net asks when the net should go away, not what to do with the log:

- **Delete now** closes the net and deletes it at once, with its check-ins, chat and reports.
- **Keep 24 hours** closes the net normally and deletes it 24 hours later. Use it when you want to look at the report first.

After a net has closed, its banner shows the time it will be deleted and a **Delete now** button for net control and the net's manager. A confirmation comes first.

## When a demo net is deleted

A demo net is deleted:

- 24 hours after it closes, even if someone archived it.
- 24 hours after it was made, if it never ran.
- When it has been open for 24 hours with no activity.

Deletion removes the net with its check-ins, chat messages and reports. Nothing can bring it back. Anyone looking at the net when it goes is taken to the schedule's page with the notice "This demo net was deleted."

A Demo schedule with no nets left is deleted 24 hours after it was made.

## Keep a demo schedule as a real one

If the practice run turns into the real thing, edit the schedule and choose another **Schedule Type**, such as Weekly or Ad-Hoc. The schedule and its settings are kept. Nets that already ran as demos are still deleted on their own timer. Nets you create after the change are ordinary nets.

The change only goes one way. A real schedule can't be changed to Demo, because that would delete the nets it already has.

## Next

[Recurring schedules](/docs/net-managers/recurring-schedules/) covers the other schedule types. [Cancelling, archiving, and restoring](/docs/net-managers/cancelling-and-archiving/) covers ending a real net.
