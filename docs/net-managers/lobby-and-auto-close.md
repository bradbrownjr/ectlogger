---
title: Lobby and auto-close settings
summary: Opening the lobby early so stations can arrive before Net Control, and closing a net everyone walked away from. Both off by default.
kind: How-to
audience: Net owners, schedule owners, and co-managers
owner: KC1JMH
revised: 2026-12-25
review_by: 2027-09-19
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/net-managers/lobby-and-auto-close/
---

# Lobby and auto-close settings

Both take a chore off a person at the moment they're least likely to be watching a clock: right before a net starts, and long after everyone stopped paying attention to it. Both are **off by default**, on every schedule and every net, and both can be set on the schedule (as the default for every net it creates) or overridden on one specific net.

<figure>
  <img src="/docs/img/net-managers/lobby-and-close-toggles.png"
       alt="Two switches on the Edit Net Basic Info tab, both off: 'Open the lobby automatically before the net' and 'Close this net automatically after inactivity,' each with an explanatory line beneath it.">
  <figcaption>Both settings are off by default on every net and every schedule.</figcaption>
</figure>

## Open lobby or Start net

A net that hasn't started shows two buttons on its toolbar and on its card:

<figure>
  <img src="/docs/img/net-managers/open-lobby-and-start.png"
       alt="The toolbar of a net that has not started, with two buttons outlined in red at its left: Open lobby, with an open-door icon, and Start net, with a play icon. The Net menu follows.">
  <figcaption>Before the scheduled start, a net offers both Open lobby and Start net.</figcaption>
</figure>

- <span class="btn-icon btn-icon-open-lobby" aria-hidden="true"></span> **Open lobby** puts the net in **Lobby**. Stations can check in and chat, and the net page counts down to the scheduled start. Net Control clicks <span class="btn-icon btn-icon-go-live" aria-hidden="true"></span> **Go Live** when ready, or lets it [go live at the scheduled time](#going-live-at-the-scheduled-time). The button shows until the scheduled start time. On a net with no start time, it shows only when the net's lobby setting (below) is on.
- <span class="btn-icon btn-icon-start-net" aria-hidden="true"></span> **Start net** starts the net now. Clicked before the scheduled time, it asks first and offers **Open lobby** instead, so you never start a net early by accident. You don't need to move a net's start time earlier to get a lobby.

Whoever clicks either one becomes Net Control and is checked in, and subscribers get the "net starting" email at that moment.

### Going live at the scheduled time

A net in **Lobby** goes live on its own at its scheduled start, but only while someone who could click **Go Live** has the net open: its manager, an admin, or an NCS on the net. An NCS who stepped down to participant doesn't count. If Net Control opens the net after the start time, it goes live as soon as the page loads.

If nobody running the net has it open, the net stays in **Lobby**. With nobody there to take check-ins on the air, it shouldn't look like the net is running. Stations can still check in and chat in the lobby. If the lobby opened on its own, subscribers haven't been told the net is starting either, since that email waits for it to go live. If the lobby opened on its own and nobody checked in, the net is archived 24 hours after its start time, with no closing email.

## Auto-open lobby

Turn this on and ECTLogger moves the net into **Lobby** on its own, a set number of minutes ahead of the scheduled start, so stations can check in and chat before Net Control formally begins. Net Control can still open the lobby by hand at any time regardless of this setting, and can click **Go Live** whenever they're ready. Nobody has to remember to open it.

It needs a real scheduled start time to count backward from, so it only applies to a recurring schedule's nets, or a one-time net you've given a start time. A net from an Ad-Hoc schedule, or a one-time net left with no start time, has nothing to offset against. For those, turning on **Enable lobby** adds the **Open lobby** button beside **Start net**, with no countdown involved. The switch is on the schedule form, and on a net's own **Edit** page under **Basic Info**.

If the schedule has a rotation and it shows nobody on duty for that occurrence (an overridden date with no replacement, for instance), the lobby doesn't open on its own. It doesn't open on its own on one of the schedule's [skip dates](/docs/net-managers/recurring-schedules/#skip-dates) either, even for a net created by hand. An unstaffed lobby that looks like the net is running would be worse than leaving it scheduled. This is separate from a schedule having no rotation at all, which is treated as staffed by the schedule's manager and opens on schedule as normal; see [why an auto-created net can start with nobody assigned](/docs/net-managers/net-staff-and-rotation/) for the reasoning behind that.

## Auto-close on inactivity

Turn this on and an **active** net that's gone quiet for a set number of hours (1, 2, 3, or 4) closes itself, as if Net Control had clicked Close. The closing log goes out 5 minutes later, as it would for a manual close; the only difference is a system chat message noting it closed automatically. This never applies to a net still sitting in **Lobby**, only to an active one.

"Quiet" means no check-in, no recheck, and no chat message. Any one of those resets the clock, so a long SKYWARN or ARES activation that goes hours between check-ins while people are watching and chatting is not closed out from under them. It's off by default because a net manager has to decide their net is the kind that is finished once it's quiet, not the kind that goes quiet in the middle of real work.

If nobody is recorded as NCS when it closes itself (see [Who ran this net?](/docs/net-control/closing-the-net/#who-ran-this-net)), the log is held instead of sent. The net's manager, the schedule's manager and co-managers get one email asking who ran it. Any of them, or the net's NCS or Logger, can open the net, click **Send the log**, and choose from the stations checked in. If nobody does within 24 hours, the log goes out anyway with **NCS: Not recorded**.

If a station has more than 12 hours on the net and its check-out wasn't recorded, the net's manager and the schedule's manager get one email about it. The log goes out with the times as they are, and either of them can [fix the check-out times](/docs/net-control/closing-the-net/#fixing-check-out-times-later) afterward.

When a net is within 15 minutes of its computed auto-close time, anyone viewing it sees a dismissible warning banner first. Check in or send a chat message to keep it open. If it closes anyway and the net is still running, net control can click **Undo** before the log goes out, or [reopen it](/docs/net-control/closing-the-net/#if-you-closed-one-by-mistake) for 24 hours.

## Related

Turning the countdown timer itself on for a net is [Creating a net](/docs/net-managers/creating-a-net/). Cancelling a scheduled net outright, instead of letting it run and then closing it, is [Cancelling, archiving, and restoring](/docs/net-managers/cancelling-and-archiving/).
