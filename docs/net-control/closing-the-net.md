---
title: Closing the net
summary: What closing generates, who receives it, how to finish the log before it goes out, and what to do if you closed one by mistake.
kind: How-to
audience: NCS, Logger, and Relay operators
owner: KC1JMH
revised: 2026-12-26
review_by: 2027-12-05
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/net-control/closing-the-net/
---

# Closing the net

Closing a net ends the live session, generates the log, and notifies subscribers. This page covers what happens and what your options are afterward.

## Closing it

**Close net** is on the toolbar for the net's manager, an admin, and anyone currently acting as NCS or Logger on the net. If you're on the schedule's net staff but haven't taken a role on this occurrence, check yourself in as NCS or Logger first and the button appears. It asks how you want to close:

<figure>
  <img src="/docs/img/net-control/close-net-dialog.png"
       alt="The Close Net dialog, explaining that closing ends the net, with a notice that 1 off-net entry is awaiting review, and Cancel, Review, Finish the log later, Accept all and send, and Close and send the log buttons. Close and send the log is outlined in red.">
  <figcaption>If you close a net by mistake, you can undo it for 5 minutes. See the end of this page.</figcaption>
</figure>

- **Close and send the log** (green) closes the net and emails its log. The email goes out 5 minutes later, and until then you can [undo the close](#if-you-closed-one-by-mistake).
- **Finish the log later** (orange) closes the net but holds the email. Use it when you still have work to do on the log, such as importing a station's paper log after a drill. See [Finishing the log later](#finishing-the-log-later).

Either way, the net's status moves to Closed immediately for every viewer, stations can no longer check in, and chat closes.

On a [demo net](/docs/net-managers/demo-nets/), the dialog has no log choices. **Delete now** closes and deletes the net, and **Keep 24 hours** closes it and deletes it a day later.

### Who ran this net?

Once a net has ended, an NCS is credited only if they took part: they're in the check-in list (whoever entered them), they logged a check-in, or they posted in the net's chat. An NCS assigned ahead of time who never turned up, such as the rotation's pick, is left off the net card, the report, the ICS-309, the closing email, and the schedule's NCS leaderboard. There's nothing to remove by hand.

If that leaves nobody, the Close dialog asks **Who ran this net?**, and the close buttons wait until you choose someone from the stations checked in. They're credited as NCS from then on. If the person who ran it isn't in the list, cancel, check them in, and close again. A net nobody checked into closes without asking.

If stations logged off-net activity that nobody has accepted yet, the dialog says how many entries are waiting, as above. **Review** opens the off-net log without closing, and **Accept all and send** accepts them, closes, and sends the log. If you send the log without accepting them, they're left off the emailed ICS-309. **Finish the log later** leaves them waiting so you can review them before you send. See [Logging off-net activity](/docs/net-control/off-net-log/).

### Check-out times

If a station has more than 12 hours on the net and its check-out wasn't recorded, the Close dialog lists it under **Check-out times**. This happens on an event that runs overnight or over two days. A station you checked out yourself isn't listed, however long it stayed. If there are no stations to list, the net closes as described above.

Each station shows the time it would get and when it was last heard, meaning its last check-in or chat message. For each one:

- Type when it **Checked out**, or click **Use last heard** to fill that in.
- Tick **Here the whole time** if it stayed. Its time runs to the end of the net, or to the check-out it already has.
- Leave it blank to close with the times as they are.

With two or more stations listed, type one time under **Everyone checked out** and click **Fill in**, or click **Use last heard for all**. You can still change any of them before closing.

If the net ended before you got to the Close button, enter the real time in **Net ended**. The list updates to match. Check-outs after that time move back to it, and the time can't be earlier than the last check-in.

If Saturday's check-out wasn't recorded for a station that came back on Sunday, you're asked about Saturday, even if it checked out on Sunday. Checking out ends every open check-in for that callsign, so Sunday's check-out was copied to Saturday's.

If you leave any blank, or the net [closes on its own](/docs/net-managers/lobby-and-auto-close/#auto-close-on-inactivity), the log keeps the times as they are. You, the net's manager, and the schedule's manager get one email listing the stations, with a button that opens the list. See [Fixing check-out times later](#fixing-check-out-times-later).

## What happens the moment it closes

- A system message posts to the net's chat noting it closed.
- Unless you chose **Finish the log later**, a log email goes out after 5 minutes to the net's manager (if they've opted in), anyone explicitly subscribed to this schedule, and every active NCS, Logger, and Relay who worked this occurrence and hasn't opted out. Running a net is enough to get a copy of its log, without a separate subscription. A net with a [distribution list](/docs/net-managers/distribution-list/) also sends it to that group address.
- If the net has **ICS-309** turned on, that email uses the formal ICS-309 log format and folds in any traffic logged on the net as metadata rows (never the message text itself), plus the net's accepted off-net log entries; otherwise it's a plain net-log email, which lists one row per station per place with how many times it checked in there, and attaches a spreadsheet of every check-in. A recipient with their own preference for ICS-309 gets that format regardless of the net's own setting.
- Formal traffic filed on the net isn't touched by closing it. Forms keep whatever disposition their own chain of custody says, and you can keep logging handoffs against them after the net closes. See [Handling traffic](/docs/net-control/handling-traffic/).

## Finishing the log later

A net closed with **Finish the log later** stays closed to stations while net control finishes its log:

- NCS, Logger, and the net's manager can still add stations, one at a time or with **Bulk add**, and fix any check-in. The check-in form gains a **Time** box: type the time from the paper log, in your own time zone (or UTC, if your profile prefers it), and the station is logged then. The time has to fall while the net ran. Leave it blank if the time wasn't recorded, and the station is logged as **Not recorded**: it shows at the end of the check-in list, the ICS-309 and the closing email list it with no time, and the net's statistics leave it off the timeline. Stations added with **Bulk add** are always Not recorded. To keep every time from a station's own log, **Import** it from a CSV instead.
- Off-net entries can still be logged and reviewed, and coverage can still be recorded.
- Stations can't check themselves in, and chat stays closed, even if the net normally keeps chat open for a while after closing.
- The net's page, report, and statistics are marked as a **draft copy**, noting that the log may change before net control approves and sends it. The mark appears on the report's PDF and images too.
- The net can't be archived, and isn't archived automatically when its schedule's next net is created.
- Each day, the net's manager, the schedule's manager and co-managers, and whoever closed the net get an email reminding them the log hasn't been sent.

When the log is complete, click **Send the log** on the banner at the top of the net and confirm. If nobody is recorded as NCS, it asks [who ran the net](#who-ran-this-net) first. The closing email goes out as it would have at close, built from the log as it stands. The draft mark comes off, and the net can be archived as usual.

## After closing

Once a net is closed, the toolbar's **Reports** menu opens its report and logs to **anyone who can see the net**. **ICS-309 PDF**, **ICS-309 CSV**, **Net report**, and **Check-ins CSV** are open to any viewer, participant included, and to a visitor who isn't signed in. For a visitor, email addresses and phone numbers typed into notes and other free-text fields are hidden, the same as on the check-in list, and the ICS-309 leaves out the off-net log. A net with **Build an ICS-205** on also lists the **ICS-205 radio plan**, for anyone signed in.

<figure>
  <img src="/docs/img/net-control/closed-net-exports.png"
       alt="The Reports menu open on a closed net, as seen by a station with no staff role: ICS-309 PDF and ICS-309 CSV, then Net report and Check-ins CSV.">
  <figcaption>Once a net is closed, its report and logs are open to anyone who can see the net; only Archive and Delete stay staff-only.</figcaption>
</figure>

Net control, meaning NCS, Logger, and the net's managers, also get **ICS-214** in the menu: the net's Activity Log, filled in from what was logged, for you to finish and download. See [The ICS-214 activity log](/docs/net-control/ics-214/).

### Correcting a sent log

The log as sent is the original and carries no revision number. Each saved correction to a check-in makes a new revision, starting at Revision 1. Edit a check-in on the closed net as you did during the net. The check-in list, net report, and ICS-309 show the original changed value struck through beside the correction. A deleted check-in stays in the list with its row struck through.

To print an earlier revision:

1. Open **Reports** and choose **Revisions**.
2. Select a revision, then choose **Net report** or **ICS-309**.
3. Choose **Export PDF** on the page that opens.

The revision number and date appear beside the page number. The earlier net report and ICS-309 show check-ins from the selected revision. Other log entries and some report sections, including statistics, show the current net. The ICS-214 and both CSV downloads always use the current revision.

### Fixing check-out times later

Net control can answer for [long stays](#check-out-times) after a net closes. Open **Reports** and choose **Check-out times**, click **Not confirmed** under a callsign in the check-in list, or use the button in the email. If you chose **Finish the log later**, the button is also on the banner at the top of the net.

The list works as it does in the Close dialog. NCS, Logger, and the net's managers can use it. Only those who can edit the net see **Net ended**. Everything you save at once makes one new revision of a sent log, and the log isn't emailed again. If somebody else answered for a station first, their answer is kept and you're told which station it was.

**Not confirmed** shows only to people who can use the list, on nets where a check-out time is still open. **Check-out times** is in the **Reports** menu of any closed or archived net with a long stay, including nets that closed before ECTLogger asked about them.

To change an answer, set the station's status back to checked in. It's listed again. You can also check it out from the list as usual.

### Sending the log again

Net control can email a closed net's log again from the **Reports** menu: choose **Email log again**, pick who gets it, and click **Send**. The log is built from the net as it stands now, so fixes made after closing are in it.

- **Me** sends it to your own address, even if you've turned off the closing email in your profile.
- **Subscribers** sends it to everyone who gets it at close.
- **Distribution list** shows when the net has one, and sends it to that group.

**Subscribers** and **Distribution list** can each be sent once every 10 minutes. **Email log again** isn't in the menu until the log has gone out.

**Archive** and **Delete** are in the toolbar's **Net** menu, for staff only. Right after closing, or after you send a held log, a reminder appears offering to archive the net. Archiving hides it from the active dashboard and keeps every check-in, chat message, statistic, and report, searchable in the Archived Nets list; Unarchive undoes it. Deleting is permanent: it removes the net and everything in it, including its statistics. The net drops out of the schedule's statistics and leaderboards and out of every operator's activity history, and its report and ICS-309 can't be produced again. Nobody can bring it back, not even an admin, and the confirmation says so before anything happens. The net's manager, an admin, an active NCS, and the schedule's manager or co-managers can delete a draft, closed, or archived net.

The check-in list and role assignments both stay editable after closing, so a wrong callsign or a misattributed NCS role can still be fixed, the same way as while the net was live. See [Logging check-ins](/docs/net-control/logging-check-ins/) and [Roles and stepping away](/docs/net-control/roles-and-stepping-away/).

## If you closed one by mistake

Whoever can close the net can put it back on the air. This also helps when a quiet net [closes on its own](/docs/net-managers/lobby-and-auto-close/#auto-close-on-inactivity) while it's still running.

### In the first 5 minutes

The log hasn't been emailed yet. A banner at the top of the net says when it goes out:

- **Undo** puts the net back on the air. Nobody is emailed.
- **Send now** sends the log without waiting.

Changes you make to the log in those 5 minutes are in the email, and don't count as [corrections](#correcting-a-sent-log). Archiving the net sends the log at once. If you delete the net first, its log isn't sent.

### After the log has gone out

You can reopen the net for 24 hours after it closed.

1. Click **Reopen** on the net's toolbar.
2. Click **Reopen net** to confirm.

Either way, the net carries on with the same start time, check-ins, roles and chat, and stations can check in again. The activity log says who reopened it. Subscribers aren't emailed that it's starting. If the net closes itself when it's quiet, that countdown starts over.

If its log had already gone out, closing the net again works like this:

- **Something in the log changed.** A new log goes out to the same people. Its subject starts with **Corrected**, and it says when the log it replaces was sent. The net report and ICS-309 say so at the bottom of each page.
- **Nothing changed.** No second log is sent, and the net keeps its first closing time.

An archived net has to be unarchived first. After 24 hours a net can't be reopened, or after 5 times in one day. You can still [correct its log](#correcting-a-sent-log), or use **Create** on its schedule to start another net. Don't delete it: deleting can't be undone.

## Next

That's the end of this path. [Frequencies and multiple net controls](/docs/net-control/frequencies-and-multi-ncs/) and [Multiple monitors and wide screens](/docs/net-control/multiple-monitors/) cover running a bigger net than one desk and one screen; [net managers](/docs/net-managers/) picks up from here for anything about the schedule this net belongs to.
