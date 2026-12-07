---
title: Shared frequencies
summary: Maintaining the instance-wide list of repeaters, simplex frequencies, and digital talkgroups that net creators pick from.
kind: How-to
audience: Users holding the Admin role
owner: KC1JMH
revised: 2026-12-07
review_by: 2027-09-19
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/admins/frequencies/
---

# Shared frequencies

Every frequency, repeater, or digital talkgroup a net can use comes from one shared list, maintained on the **Frequencies** tab. Net creators pick from this list instead of typing a frequency each time. Without a shared list, one net calls a repeater "146.940 ARES Repeater" and another calls it "146.94 Portland Repeater," and reports and the map disagree. Keep the list clean.

## Adding an entry

Click the **+** button (bottom right) and fill in:

- **Frequency** — e.g. "146.520 MHz." Leave this blank for a digital-only entry (DMR, D-STAR, Fusion, and similar) that has no analog frequency of its own.
- **Mode** — FM, AM, SSB, CW, GMRS, or one of the digital modes (DMR, D-STAR, YSF/Fusion, P25, NXDN, M17), plus VARA, Winlink, JS8Call, and Packet, **Data** for any other digital mode you'd run in a program such as FLDIGI (PSK31, Olivia, MT63), or Other. The net and schedule forms offer the same list.
- **Network** — for a digital mode, the reflector or network name (Brandmeister, Wires-X, REF030C).
- **Talkgroup/Room** — the talkgroup ID or room number, where the network has one.
- **Description** — free text; this shows next to the frequency everywhere else in the app, so make it recognizable ("Example County ARES Repeater (PL 100.0)" rather than just "Repeater").
- **Offset (MHz)** — a repeater's offset with its sign, such as -0.600 or +5.000. Leave it blank for simplex.
- **TX tone** and **RX tone** — picked from a list: a CTCSS tone such as 100.0, a DCS code such as D023, or for P25 a network access code such as NAC 293. The TX tone is the one a station sends to open the repeater.
- **N/W** — narrow or wide FM.

Offset and N/W show for a mode entered as a frequency (FM, AM, SSB, CW, GMRS, the data modes, and Other); the tones show for those and for P25. A DMR, D-STAR, YSF, NXDN or M17 entry has none of them. Hover a frequency chip on a net to see its offset, tone and description; all four fill in a net's [ICS-205 radio plan](/docs/net-managers/reports-and-exports/#the-ics-205-radio-plan).

An entry needs a frequency or a network, not necessarily both.

Repeaters far apart often share a frequency. Add each one as its own entry, with a description that says which repeater it is, such as its callsign and town. The list refuses only an entry that matches an existing one in every field: frequency, mode, network, talkgroup, description, offset, and tones.

## Editing and deleting

Editing an entry updates it everywhere it's used, so you can fix a typo without touching every net that picked it. Deleting is only possible once nothing references the entry at all: no net or schedule lists it, and no station's check-in was logged on it. The **Nets Using** column shows the net count, and the delete icon stays greyed out while any of the three is in use, with a tooltip saying so. Admins can edit any entry.

Everyone else who creates nets can add to the list and pick from it. They can also edit or delete an entry **they added themselves**, from the net or schedule form, until another net or schedule uses it or a station checks in on it.

A net or schedule manager can also edit, but not delete, an entry their form uses when every net, schedule, and check-in using it is theirs, whoever added it. A schedule's past nets count as the schedule manager's. This lets a club fill in offsets and tones on its own repeaters for an ICS-205. Only an admin can change any other entry, such as one another club's nets also use.

When someone can't make a change, the form offers to send it to you instead. Every admin gets an email naming the entry, what they want it changed to (or that they want it deleted), which nets and schedules use it, and their note. Its **Open the Frequencies tab** button opens this list filtered to that entry. Make the change here; there is nothing to approve in the app.

<figure>
  <img src="/docs/img/admins/frequency-in-use-row.png"
       alt="A frequency row in the shared frequency list reading 146.940, FM, &quot;Example County ARES Repeater (PL 100.0)&quot;, with a &quot;Nets Using&quot; count of 3 and a delete icon, outlined in red, greyed out and disabled.">
  <figcaption>A frequency still in use can be edited but not deleted. The count shows how many nets use it.</figcaption>
</figure>

## Merge two entries

Someone who can't edit an entry sometimes adds a copy of it with the offset or tone filled in. The repeater's nets, schedules, and check-ins then end up split between two entries. Merge them into one.

An entry that shares its frequency and mode with another shows a **Possible duplicate** chip; hover it to see which entry it matches. Digital entries with no frequency match on network and talkgroup instead. The **Possible duplicates** chip above the list shows only those entries. Repeaters far apart can share a frequency, so check the descriptions before you merge.

1. On the row of the entry to remove, click the merge icon (**Merge into another entry**).
2. In **Entry to keep**, pick the entry that stays. A possible duplicate is picked for you, and the list shows possible duplicates first.
3. Under **Details**, tap the value to keep wherever the two entries differ. Where only one entry has a value, such as an offset or tone, that value is picked for you. Elsewhere the kept entry's value is picked.
4. Check **Where each is used**: nets, schedules, check-ins, ICS-205 radio plan lines, and coverage reports.
5. Click **Merge entries**.

Everything that used the removed entry then uses the kept one: nets and schedules, check-ins, a net's active frequency, ICS-205 lines, coverage sites and reports, and channels marked offline. A net or schedule that listed both keeps the kept entry and its ICS-205 line. The removed entry is deleted, the merge can't be undone, and it is recorded in **Activity**.

The values you pick are checked the same way as an edit, so an offset with no sign or a tone that isn't standard is refused. A merge is also refused when the result would match a third entry in every field. Merge that entry too, or pick different values.

## Not here

Choosing which frequencies a specific net actually uses, and which one is "active" during the net, happens on that net, not here; see [net managers](/docs/net-managers/) and [net control](/docs/net-control/).
