---
title: Checking in
summary: The check-in form, which fields are required, and what happens the moment you submit it.
kind: How-to
audience: Operators
owner: KC1JMH
revised: 2026-12-23
review_by: 2027-10-23
applies_to: ECTLogger, hosted instance
permalink: /docs/operators/checking-in/
---

# Checking in

Checking in puts your callsign on the net's list. You need to be [signed in](/docs/operators/signing-in/) to do it yourself from the app. If you'd rather not create an account, or you're nowhere near a browser, check in over the air and let Net Control or the Logger type it in. You get the same row in the same list.

## Opening the check-in form

Open an Active or Lobby net. If you haven't checked in yet, a banner appears after a moment ("This net is active. Would you like to check in?", or "The lobby is open! Would you like to check in?" for a net still in its lobby) with a **Check In** button. Dismiss it if you'd rather watch.

If you're eligible to help run the net (an active net staff member or NCS rotation member for its schedule, with no role on this occurrence yet), the banner offers **Check In as NCS** or **Check In as Logger** alongside **Check In as Participant**; [Roles and permissions](/docs/reference/roles-and-permissions/) explains what that eligibility means. Whichever you click opens the check-in form with that choice already made, and the form's **Standard participant** option changes it.

If you're already NCS or Logger on this net, for example because the rotation assigned you NCS the day before, the banner offers **Check In as NCS** (or Logger) and **Check In as Participant**. Choose the role if you're running the net. **Check In as Participant** checks you in and steps you down from the role, the same as the **Role** toggle described in [Stepping down](/docs/net-control/roles-and-stepping-away/#stepping-down-and-stepping-away). If you're the only active NCS on a net that's already live, it's refused until someone else takes NCS.

You can also open the same form later from the net's toolbar.

A net with a red **Participants only** label, beside its status in the net or under its name on its card, is for the stations taking part in an event or incident, such as a drill's deployed teams. The check-in form says so at the top. If you aren't one of them, listen without checking in. Net control can remove a station that checks in anyway.

A net with a red **Team only** label takes check-ins and chat from its team's members and the people running it. If you aren't one of them, it isn't on your Nets page, but you can open its link and follow along. **Check in** is gray, and clicking it tells you why; the chat shows a note where the message box would be. You can still call in on the air, and net control can log you. Once logged, you can check yourself out, and net control makes any other change to your check-in, such as putting you back on the air or raising your hand. If you belong on the team, see [Joining a team](/docs/operators/joining-a-team/).

## Filling it in

<figure>
  <img src="/docs/img/operators/check-in-dialog.png"
       alt="The Check In dialog, with the Check In button outlined in red at the bottom right of the form. Only the Callsign field is required by default.">
  <figcaption>Only Callsign is required unless the net's manager has turned on more fields.</figcaption>
</figure>

**Callsign** is the only field every net requires. Beyond that, what you see depends on what the net's manager turned on:

- **Name**, **Location**, **Spotter #** (SKYWARN number), **Weather Observation**, **Power Src**, **Power**, and **Notes** are each switched on or off, and required or optional, per net. A field that's off doesn't appear.
- On a net with sites, such as the shelters of an ARES deployment, a **Site** box comes first: pick where you're operating from (one of the net's sites, **Home**, **Field Deployed**, or **Traveling**). Picking a site fills in Location with the site's place; your usual town is kept for next time.
- If the net has a **Topic of the Week** or a **poll** running, the question shows above a text field for your answer, in this same dialog.
- On a net with more than one working frequency, an **Available Frequencies** picker lets you say which ones you can reach, which SKYWARN nets use to ask spotters to confirm coverage on more than one repeater.
- Some nets add their own custom fields on top of the standard set (a text box, a number, a dropdown, or a checkbox such as **FLDIGI**), defined by whoever set up the net.

Your Name and Location auto-fill from your [profile](/docs/operators/account-and-profile/) if you've set a default there, or from the town your GPS position is in (such as `Waterboro, ME`) if you've turned on [location awareness](/docs/operators/location-and-the-map/), so net control can read it on the air. Spotter # does not carry over automatically; type it each time the field is on. All of it is still yours to edit before you submit.

If the net doesn't offer you a check-in form at all, with no banner and no button, its manager has turned off self-check-in for that net. Some nets want every check-in to come through Net Control by voice, usually for accountability during an exercise. Call in as usual and NCS or the Logger will log you.

Location, Notes, and the other free-text fields reject anything that looks like a link or an email address, with the field outlined in red and the message "That looks like a link or email address — this field doesn't accept those." These fields make up the net's official log.

## What happens when you submit

Your row appears in the check-in list for everyone watching, live. A short line also appears in the net's Activity Log ("KC1HILL has checked in from Portland (logged by KC1HILL)") so anyone half-watching the check-in table still sees it; it always names who logged the check-in, even when that's you checking yourself in, and adds the frequency if you picked one. That's a separate stream from [chat](/docs/operators/chat-and-polls/) itself, which never mixes system events into the conversation.

If your callsign is already checked into this net and you check in again, that's a **recheck**, not an error; see [Status, rechecks, and checking out](/docs/operators/status-and-checking-out/) for what that does and how it shows up in the list.

## Fixing your check-in

Missed a box, or need to correct something? You don't need to check in again. While the net is in its lobby or live, open the check-in form again for your own row in either of two ways:

- Click the pencil in the right-hand column of your own row.
- Click <span class="btn-icon btn-icon-edit-check-in" aria-hidden="true"></span> **Edit check-in** on the net's toolbar, where <span class="btn-icon btn-icon-check-in" aria-hidden="true"></span> **Check in** was before you checked in. On a narrow screen it may have moved into the **More** menu at the end of the toolbar.

<figure>
  <img src="/docs/img/operators/edit-check-in-button.png"
       alt="The right-hand end of the net toolbar once you are checked in: Check out, then Edit check-in outlined in red.">
  <figcaption>Once you're on the list, Edit check-in takes the place of Check in.</figcaption>
</figure>

Everything in the form can be changed, including your callsign (useful if you've just been issued a new one and haven't updated your profile yet), your site, your topic or poll answer, and on a net with more than one frequency, which one you checked in on. Click **Save** and your row updates for everyone watching. Your status stays on the dropdown on your row.

## Next

Once you're in, [Status, rechecks, and checking out](/docs/operators/status-and-checking-out/) covers keeping your status current for the rest of the net, and [Chat, polls, and topics](/docs/operators/chat-and-polls/) covers talking alongside it.
