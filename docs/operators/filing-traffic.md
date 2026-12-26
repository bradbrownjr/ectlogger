---
title: Filing traffic
summary: Radiograms, ICS-213s, and RRI weather strips filed from inside a net, and what happens to a message after you hand it off.
kind: How-to
audience: Operators
owner: KC1JMH
revised: 2026-12-25
review_by: 2027-09-19
applies_to: ECTLogger, hosted instance
permalink: /docs/operators/filing-traffic/
---

# Filing traffic

"Traffic" here means a formal message, not a status flag: an ARRL Radiogram, an ICS-213 General Message, or an RRI weather strip (used by SKYWARN nets reporting to a National Weather Service office, such as a WXOBS weather observation). Filing one records it as its own document that outlasts the net.

You need to be [signed in](/docs/operators/signing-in/) to file traffic, but no role is needed, so any signed-in participant can file a message.

Filing a structured message is a different thing from setting your check-in status to **Has traffic** (see [Status, rechecks, and checking out](/docs/operators/status-and-checking-out/)). The status flag tells NCS you have something to report; filing the form creates a message with its own fields and handling history.

## Where you file from

There are two ways in, and which you get depends on your role.

**The Traffic section in the top navigation bar** is always there for every signed-in operator, and it is where your own traffic lives, whichever net it came from.

<figure>
  <img src="/docs/img/operators/traffic-nav-item.png"
       alt="The top navigation bar, with the Traffic item outlined in red, between Schedule and Stats."
  >
  <figcaption>Traffic in the top navigation bar. When something is waiting on you, a count appears beside it.</figcaption>
</figure>

**The net's own Traffic panel**, opened from a button on the net toolbar, shows everything filed on that one net side by side with the filing form. That button only appears for the net's manager, an admin, or someone currently holding NCS or Logger on it, so as a participant you won't see it, even on a net that has traffic turned on. It is covered in [handling traffic](/docs/net-control/handling-traffic/) on the net control path.

Traffic is visible to the people in its chain of custody plus that net's staff, so a panel listing everyone's traffic on a net is a staff view. Filing is open to anyone signed in.

From either one, filing a new message opens a picker of the message types the net accepts, then the form itself:

<figure>
  <img src="/docs/img/operators/traffic-composer-picker.png"
       alt="The traffic composer's form-type picker, showing five cards: ARRL Radiogram, GYX-CAR SKYWARN Report, ICS-213 General Message Form, RRI Strip (General), and RRI WXOBS Weather Observation.">
  <figcaption>Only the types a net's manager enabled are offered here; for another type, use the standalone Traffic section below.</figcaption>
</figure>

Pick a type, fill in the fields it asks for, and file it. A radiogram or ICS-213 asks for the standard fields of that form. An RRI weather strip, if the net has one configured, asks for the fields that strip defines, so the labels won't look like a generic form. A slash separates the answers on a strip, so an answer can't contain one: write `NA`, not `N/A`.

### How a radiogram's text is written

Type the message as you would write it. Below the text you see it as it goes on the air, following Radio Relay International's 2026 guidelines, with its **check** (the number of groups):

| You type | It is sent as |
|---|---|
| A period | `X`, never as the last group |
| A question mark | `QUERY` |
| Other punctuation | Its name: `COMMA`, `COLON`, `DASH`, `EXCLAMATION` |
| `146.52` | `146R52` |
| `"on our way"` | `QUOTE ON OUR WAY UNQUOTE` |
| `(north side)` | `PAREN NORTH SIDE UNPAREN` |
| `jim@example.com` | `JIM ATSIGN EXAMPLE DOT COM` |
| `207-555-1212` | `207 555 1212` |
| `ARL 46` | `ARL FORTY SIX` |

Every word in the right column counts toward the check, so short text with little punctuation is quicker to send. With an ARL numbered text in the message, the check reads `ARL 9` instead of `9`.

The handling codes (**HXA** to **HXT**) are the list ARRL and Radio Relay International revised in November 2025. **HXA** now means delivery by email or text message is preferred. **Certified** is a precedence for a personal message to somebody you know, to be delivered within 48 hours.

To log a radiogram you received, paste it into **Import**. Both this layout and the older one, with `NR` before the number and `TEL` before the phone, are read.

## Filing without a net

The **Traffic** section of the app (reachable once you're signed in) has four tabs: **Browse** (every message you have access to), **Inbox** (traffic currently held by you, badged with a count, the same number your Activity tab calls Traffic Pending), **New** (the same composer described above, usable with or without a net attached), and **Import**. Filing from here without picking a net produces a standalone message, yours and tracked, but not attached to any check-in list.

## What happens after you file it

Your message shows up in the net's Traffic panel for whoever is watching it, and you can edit it until someone acts on it by relaying it, delivering it, or otherwise logging a step in its handling. Once that happens, the message becomes append-only: nobody, you included, rewrites a message that's gone out over the air. Corrections from that point are made by adding a new entry to its handling log, not by editing the original text. You can always see the full chain (who received it, who relayed it, who it was delivered to) for any message you filed or ever touched.

If you end up holding a piece of traffic and it sits without moving for a while, ECTLogger sends you an email reminder. There's nothing to turn on.

## Related

[Your statistics](/docs/operators/your-statistics/) counts traffic you've originated, relayed, or delivered, and separately tracks anything you're holding that hasn't moved yet.
