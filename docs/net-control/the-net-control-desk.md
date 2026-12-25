---
title: The net control desk
summary: Every control on the net view, what it does, and which ones you'll use.
kind: Explanation
audience: NCS, Logger, and Relay operators
owner: KC1JMH
revised: 2026-12-24
review_by: 2027-10-23
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/net-control/the-net-control-desk/
---

# The net control desk

Every net opens to the same page: a title bar, a toolbar, a check-in list, and (space permitting) chat and an activity log alongside it. This page walks through it control by control.

What you see depends on who you are. A Standard participant gets a handful of read-only buttons. NCS and Logger get the full command bar. Relay gets participant-level access plus the ability to log check-ins on behalf of stations Net Control can't hear directly. The screenshots on this page are from NCS's seat; where Logger or Relay see something different, it's called out.

## The command bar


The buttons you use all through a net are on the bar itself. The rest are in menus: <span class="btn-icon btn-icon-panels" aria-hidden="true"></span> **Panels**, <span class="btn-icon btn-icon-net" aria-hidden="true"></span> **Net** and <span class="btn-icon btn-icon-reports" aria-hidden="true"></span> **Reports** on the left, and <span class="btn-icon btn-icon-you" aria-hidden="true"></span> **You** on the right for your own part in the net. When a window is too narrow for the whole row, some buttons shrink to icons and then move into a **More** menu. On a phone they go into **More** with their labels.

Every button is gated by who you are and what state the net is in, so a Standard participant, a Logger, and a Relay operator each see a different part of the same row. If only one of a menu's entries applies to you, that entry is on the bar in place of the menu.

### On the bar, left side

<figure>
  <img src="/docs/img/net-control/command-bar-info.png"
       alt="The left side of the net control toolbar, left to right: Bulk add, Search, Map, Traffic, then three menus, Panels, Net, and Reports.">
  <figcaption>The left side of the bar, as Net Control sees it on an active net.</figcaption>
</figure>

- <span class="btn-icon btn-icon-open-lobby" aria-hidden="true"></span> **Open lobby** — opens the net to check-ins and chat before it starts. Shown to whoever may start a draft or scheduled net: until the scheduled start time, or, on a net with no start time, when its lobby setting is on. See [Lobby and auto-close](/docs/net-managers/lobby-and-auto-close/).
- <span class="btn-icon btn-icon-start-net" aria-hidden="true"></span> **Start net** — starts a draft or scheduled net now, for whoever may start it. See [Lobby and auto-close](/docs/net-managers/lobby-and-auto-close/).
- <span class="btn-icon btn-icon-bulk-add" aria-hidden="true"></span> **Bulk add** — opens a box for entering one or many check-ins at once, fast. Also known as speed entry. Covered in full on [Speed entry](/docs/net-control/speed-entry/). Only NCS and Logger see it, and only once the net has at least one check-in.
- <span class="btn-icon btn-icon-search" aria-hidden="true"></span> **Search** — filters the check-in list by callsign, name, or location as you type. It changes only what's shown.
- <span class="btn-icon btn-icon-map" aria-hidden="true"></span> **Map** — plots every checked-in station with a location ECTLogger could parse, including ones already checked out. See [Location formats](/docs/reference/location-formats/) for what it can and can't read.
- <span class="btn-icon btn-icon-sites" aria-hidden="true"></span> **Sites** — a board of every station grouped by the site it is at, when the net has [sites](/docs/net-managers/sites/) and at least one check-in. See [Stations at sites](/docs/net-control/stations-at-sites/).
- <span class="btn-icon btn-icon-traffic" aria-hidden="true"></span> **Traffic** — opens the traffic panel for this net, if the net has formal traffic handling enabled and you're the net's manager, an admin, or hold an active NCS or Logger role. A Standard participant doesn't see this button, even on a traffic-enabled net. See [Handling traffic](/docs/net-control/handling-traffic/).

### The Panels menu

**Panels** opens what you read during the net. A tick marks each panel that's open; click it again to close it.

- <span class="btn-icon btn-icon-notes" aria-hidden="true"></span> **Notes** / <span class="btn-icon btn-icon-script" aria-hidden="true"></span> **Script** / <span class="btn-icon btn-icon-announcements" aria-hidden="true"></span> **Announcements** — this net's own notes, the net script, and the schedule's announcements. See [Scripts, announcements, and notes](/docs/net-managers/scripts-and-announcements/).
- <span class="btn-icon btn-icon-coverage" aria-hidden="true"></span> **Coverage** — station-to-station "who can hear whom" reports, if the net has coverage logging turned on. Not every net does. See [Station coverage](/docs/net-control/station-coverage/).

### The Net menu

<figure>
  <img src="/docs/img/net-control/net-menu.png"
       alt="The Net menu open under its toolbar button: Net info, Stats, Topics, and Off-net; below a line, Edit net, Roles, and Import; and below another, Earlier toolbar.">
  <figcaption>The Net menu, as Net Control sees it. Entries for changing the net are below the first line.</figcaption>
</figure>

About the net:

- <span class="btn-icon btn-icon-net-info" aria-hidden="true"></span> **Net info** — a card about the net: its description, schedule, frequencies and staff. Everyone sees it, at every stage.
- <span class="btn-icon btn-icon-stats" aria-hidden="true"></span> **Stats** — this net's statistics page.
- <span class="btn-icon btn-icon-website" aria-hidden="true"></span> **Website** and <span class="btn-icon btn-icon-audio" aria-hidden="true"></span> **Audio**, when the net has an info URL or a stream URL set, open those in a new tab. **Audio** shows from the lobby on, so stations can listen while they wait.
- <span class="btn-icon btn-icon-topics" aria-hidden="true"></span> **Topics** — this net's topic of the week and the schedule's [prior topics](/docs/operators/chat-and-polls/#prior-topics). Set or change tonight's question here with **Set This Net's Topic**.
- <span class="btn-icon btn-icon-drill-plan" aria-hidden="true"></span> **Drill plan** — opens the net's [drill plan](/docs/net-managers/drill-plans/) in a new tab, when it has one.
- <span class="btn-icon btn-icon-off-net" aria-hidden="true"></span> **Off-net** — the [off-net log](/docs/net-control/off-net-log/), for contacts your stations make away from this net, such as a check-in on a state net or a Winlink message.

Changing the net:

- <span class="btn-icon btn-icon-edit-net" aria-hidden="true"></span> **Edit net** — the net's settings form. Staff only, and it stays available after the net closes, since a typo in the log can turn up later.
- <span class="btn-icon btn-icon-roles" aria-hidden="true"></span> **Roles** — opens **Manage Net Control Staff**, where you assign or remove NCS, Logger, and Relay for anyone. On a draft or scheduled net its tooltip reads "Assign NCS and logger roles (any assigned NCS can start the net)". Covered in [Roles and stepping away](/docs/net-control/roles-and-stepping-away/).
- <span class="btn-icon btn-icon-import" aria-hidden="true"></span> **Import** — backfills check-ins from a CSV, for a net that ran off-app or needs bulk correction. Shown to the net's manager, an admin, anyone currently acting as NCS, Logger, or Relay, and the schedule's net staff, whether or not they've taken a role on this occurrence yet. Day-to-day logging rarely needs it.
- <span class="btn-icon btn-icon-archive" aria-hidden="true"></span> **Archive** / <span class="btn-icon btn-icon-delete" aria-hidden="true"></span> **Delete** — on a closed net, **Archive** moves it to Archived Nets (not while its log is held), and **Unarchive** brings it back; **Delete** removes a draft, closed, or archived net for good. Shown to anyone who may change the net's lifecycle. See [Closing the net](/docs/net-control/closing-the-net/).

<span class="btn-icon btn-icon-earlier-toolbar" aria-hidden="true"></span> **Earlier toolbar** at the bottom changes the layout; see [The earlier toolbar](#the-earlier-toolbar).

### The Reports menu

<span class="btn-icon btn-icon-reports" aria-hidden="true"></span> **Reports** opens a menu of the net's downloads, in three groups. At the top are the documents for running the net: **Net script PDF**, **Announcements PDF**, and **Net notes PDF**, each listed when it has something in it, at any stage of the net. In the middle are the incident forms: the [ICS-205 radio plan](/docs/net-managers/reports-and-exports/#the-ics-205-radio-plan) for anyone signed in, when the net has **Build an ICS-205** on, and once the net is closed, net control's [ICS-214](/docs/net-control/ics-214/) and the ICS-309 Communications Log as a PDF or CSV. At the bottom, once the net is closed, are the net report and the check-in spreadsheet. These are covered in [Closing the net](/docs/net-control/closing-the-net/).

### On the bar, right side

<figure>
  <img src="/docs/img/net-control/command-bar-manage.png"
       alt="The right side of the net control toolbar: a highlighted You: NCS button, then Close net in red. The You menu is open, with Acting as NCS (ticked) or Participant, then Edit my check-in, Step away, and Just listening, then Check out in red.">
  <figcaption>The right side of the bar, with the You menu open, as Net Control sees it.</figcaption>
</figure>

- <span class="btn-icon btn-icon-check-in" aria-hidden="true"></span> **Check in** — checks you into the lobby or live net, for a signed-in user who is not on the list yet and when the net allows self check-in. See [Checking in](/docs/operators/checking-in/).
- <span class="btn-icon btn-icon-raise-hand" aria-hidden="true"></span> **Raise hand** — a participant-side signal to get NCS's attention; NCS doesn't see this, since they run the queue rather than joining it.
- <span class="btn-icon btn-icon-i-hear" aria-hidden="true"></span> **I hear** — records which stations you can hear, if the net has coverage logging on and allows self-reporting. See [Reporting what you hear](/docs/operators/reporting-what-you-hear/).
- <span class="btn-icon btn-icon-claim-ncs" aria-hidden="true"></span> **Claim NCS** — a recovery button, shown to the net's manager or an admin only when a net has no assigned NCS at all.
- <span class="btn-icon btn-icon-go-live" aria-hidden="true"></span> **Go live** — takes a net in its lobby live. Shown to the people who may edit the net. See [Lobby and auto-close](/docs/net-managers/lobby-and-auto-close/#going-live-at-the-scheduled-time).
- <span class="btn-icon btn-icon-reopen" aria-hidden="true"></span> **Reopen** — puts a net that was closed by mistake back on the air. See [Closing the net](/docs/net-control/closing-the-net/#if-you-closed-one-by-mistake).
- <span class="btn-icon btn-icon-close-net" aria-hidden="true"></span> **Close net** — ends the session. See [Closing the net](/docs/net-control/closing-the-net/) for what it does and doesn't undo.

### The You menu

Once you're on the list, **You** shows how the net sees you: **You: NCS**, **You: Checked in**, **You: Listening**, or **You: Away**. Its menu has what you can change about that:

- **Acting as** <span class="btn-icon btn-icon-role-ncs" aria-hidden="true"></span> **NCS** / <span class="btn-icon btn-icon-participant" aria-hidden="true"></span> **Participant** — appears only for an operator who already holds an NCS role on this net. Choose **Participant** to step down and **NCS** to step back up. You keep the role either way.
- <span class="btn-icon btn-icon-edit-check-in" aria-hidden="true"></span> **Edit my check-in** — reopens the check-in form for your own row. The pencil on your row does the same. See [Fixing your check-in](/docs/operators/checking-in/#fixing-your-check-in).
- <span class="btn-icon btn-icon-step-away" aria-hidden="true"></span> **Step away** — marks you Away. The button turns orange, and **Return** appears beside it to bring you back. Stepping away as the net's only active NCS asks you to confirm first, since it pauses the net until someone returns. See [Roles and stepping away](/docs/net-control/roles-and-stepping-away/).
- <span class="btn-icon btn-icon-just-listening" aria-hidden="true"></span> **Just listening** — sets your status to Listening. Choose it again to go back to checked in.
- <span class="btn-icon btn-icon-check-out" aria-hidden="true"></span> **Check out** — checks you out of the net.

### The earlier toolbar

The toolbar used to show every one of these as its own button, and you can go back to that layout. Choose **Net**, then **Earlier toolbar**. To return, choose **More**, then **New toolbar**. The same choice is in your [profile](/docs/operators/account-and-profile/), on the **Settings** tab, under **Net toolbar**. It applies to every net you open, and nobody else's toolbar changes.

These pages describe the new toolbar. In the earlier one, everything in the menus above is a button on the bar; **Acting as** is a button reading **Role: NCS** or **Role: Standard**, and **Edit my check-in** reads **Edit check-in**.

## The title row

Above the command bar, the net's name and description sit next to a row of status chips: the net's current status (LOBBY or ACTIVE), how long it's been running, a station count, how many people are online and how many are guests, and, when the net has more than one working frequency, a chip per frequency. What clicking a frequency chip does, and what the colors mean, is on its own page: [Frequencies and multiple net controls](/docs/net-control/frequencies-and-multi-ncs/).

As NCS, click **Online** to see who has the net open without checking in. See [Who's watching](/docs/net-control/logging-check-ins/#whos-watching).

If nobody who holds an active NCS role is present on the net, a blue border frames the whole browser window and a banner reads "Net Control has stepped away — this net has been paused until they return." That's covered in [Roles and stepping away](/docs/net-control/roles-and-stepping-away/), along with what "paused" means for the net's timer.

## The check-in list and its legend

The check-in list is the center of the page. A legend strip sits above it:

<figure>
  <img src="/docs/img/reference/check-in-legend.png"
       alt="The check-in list legend, reading left to right: NCS (a crown), 2nd NCS (a second crown), Logger (a clipboard), Standard (a check mark), Recheck (two arrows in a circle), Listening (an ear), Relay (a satellite dish), Away (a pause symbol), Traffic (a siren), Announce (a megaphone), Mobile (a car), In person (a standing figure), and Out (a waving hand), followed by a note that a blue highlight marks a station on the net's active frequency and that clicking a row opens inline editing.">
  <figcaption>The legend above the check-in list. It mixes net roles, station statuses, and the Recheck marker in one row; Station statuses explains what each entry means.</figcaption>
</figure>

The legend shows three kinds of thing: **per-net roles** (NCS, 2nd NCS, Logger), **station statuses** (Standard, Listening, Relay, Away, Traffic, Announce, Out), and the **Recheck marker**, which is neither. [Station statuses](/docs/reference/station-statuses/) untangles all three in full. "2nd NCS" marks any additional active NCS beyond the first; it isn't a role you assign, because every NCS holds the same role.

For adding, editing, and correcting rows in that list, see [Logging check-ins](/docs/net-control/logging-check-ins/).

## What's docked beside the list

On a wide enough screen, Chat and the Activity Log sit docked in a column beside the check-in list by default; on an ultrawide monitor, Script, Notes, and the schedule's Announcements can join a second column on the left. Every one of these panels, along with Map, Coverage, and Traffic when they're open, can be detached into a floating overlay (the Map and Coverage open that way) or popped out into a separate browser window, so you can spread the desk across more than one monitor. See [Multiple monitors and wide screens](/docs/net-control/multiple-monitors/).

## Which ones matter

If you're new to this seat, the controls to know before your first net are: **Bulk add** (fast logging), clicking a row to edit it inline, **You** for your own status, **Roles** (in the **Net** menu) if you need to hand off or add a Logger, and **Close net** when you're done. You'll use those five constantly and the rest occasionally.

## Next

[Logging check-ins](/docs/net-control/logging-check-ins/) covers adding and correcting rows in detail, and [Roles and stepping away](/docs/net-control/roles-and-stepping-away/) covers taking and handing off control.
