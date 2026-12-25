---
title: Coverage drills by site
summary: Setting up a drill that tests where you can reach, not who, such as an ARES Simulated Emergency Test. Sites, primary offices, repeaters and nodes, and the results afterward.
kind: How-to
audience: Net owners, schedule owners, and co-managers
owner: KC1JMH
revised: 2026-12-24
review_by: 2027-10-23
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/net-managers/coverage-drills/
---

# Coverage drills by site

A routine simplex drill asks **who** can hear whom. An exercise such as the ARES Simulated Emergency Test asks **where**: teams go out to shelters, a weather office, and the emergency management offices, and the question is whether each of those places can reach the offices that matter. Next year a different operator will sit in the same shelter, so the result belongs to the place.

Give the net a list of sites and ECTLogger answers that question as reports come in. Each site is checked against the offices you star as primary, the repeaters and nodes each site could get into are kept with a note saying why not, and stations reached outside the net are counted by county.

This builds on station-to-station coverage logging. If you haven't used that yet, [Station coverage](/docs/net-control/station-coverage/) explains the reports this page rolls up.

## Before you start

You need to be able to edit the net: its manager, its schedule's manager or a co-manager, or an admin. The sites themselves, including importing an emergency management agency's list and who gets to see it, are covered in [Sites](/docs/net-managers/sites/); this page adds what a coverage drill needs on top.

## Set up the drill

1. Open the net's settings (**Edit** on the net, or the form when creating it) and go to **Basic Info**.
2. Under **ARES & EmComm Features** (click **Show options** if it's folded), turn on **Enable Station-to-Station Coverage Logging**.
3. Add the sites teams operate from, as [Sites](/docs/net-managers/sites/) describes.
4. Click the star beside each office every other site should be able to reach, usually the county and regional offices. These are the **primary** sites, and the results are measured against them. The star appears once coverage logging is on.
5. Add each repeater and node teams will try to get into, as a site of type **Repeater or node**. See [Repeaters and nodes](#repeaters-and-nodes) below.
6. Click **Save**.

Only sites in use appear in the coverage results, the report, and the closing email; see [Who sees the sites](/docs/net-managers/sites/#who-sees-the-sites).

### Leave repeaters and talkgroups out of the reports

On the **Communication Plan** tab, a coverage net lists its frequencies under **Coverage reports**. Untick every repeater and talkgroup. Through a repeater everyone hears everyone, so only direct frequencies say which places can reach each other. An unticked frequency stays on the net for check-ins, chat, and traffic; it just isn't offered when someone records who they can hear. A schedule has the same list, and the nets it creates inherit it.

### Repeaters and nodes

Whether a shelter can get into the county repeater is a different question from whether it can hear another shelter, and the answer is often more useful. A site can reach the EOC on 2m simplex and through the VHF repeater, but not the UHF repeater on the same building, or send Winlink on simplex but not reach the packet node, because the two antennas sit at different heights on the tower.

Add each one as a site of type **Repeater or node**. Instead of a star it has an optional **Frequency**, so the results say which repeater was meant. A repeater or node is never somewhere a station operates from, so it isn't offered at check-in. The type is only offered while coverage logging is on.

## During the drill

### Checking stations in at their sites

Net control picks each station's site in the check-in form's **Site** box, and a station that moves to another site is checked in again there, which checks it out of the first. [Stations at sites](/docs/net-control/stations-at-sites/) covers both. The list keeps one row for the station at each site, and what a team reached from the first shelter stays with the first shelter's row.

### Recording what a site reached

Use the ear icon on the station's row, as on any coverage net. On a drill with sites, the dialog also has:

- **Each station's site** under its callsign.
- **Operating Position**, the same choice as the check-in form's **Site** box. It starts at the station's site.
- **Radio setup**, **Radio** and **Power**: what the site used, such as a handheld at 5 watts.
- **Repeaters and nodes**: for each one, **Reached**, **Couldn't reach**, or **Didn't try**, with an optional note. Write down why a failure happened; the note is what makes the result useful in the report.
- **Outside the net**: stations reached that never checked in, such as another county's EOC. Add the callsign or the agency, its county and state, the frequency, and whether it was **Two-way** or **Heard only**. These are what the **Counties reached** list is built from, so fill in the county.

<figure>
  <img src="/docs/img/net-control/can-hear-dialog-site.png"
       alt="The Who can K1COVE hear? dialog on the SET net. A grid of stations against 146.520 FM and 3.930 SSB, each station's site shown under its callsign, such as North Office under W1PINE. Operating Position reads Naples Shelter. In the Repeaters and nodes section, outlined in red, the County VHF repeater is Reached, and the County UHF repeater and the EOC packet node are Couldn't reach, each with a note. Outside the net lists W1ANDY, Androscoggin County EOC, heard only.">
  <figcaption>The same dialog records what the station heard, which repeaters and nodes it got into, and anyone it reached outside the net.</figcaption>
</figure>

Who can record these is the same as for any coverage report: net control, Logger, and Relay for any station, and each station for its own unless self-reporting is off.

## Reading the results

Click **Panels** on the toolbar, then **Coverage**. On a net with sites it opens on **By site**; **Reports** switches back to the station-by-station table. It updates live as reports come in, and anyone viewing the net can open it.

**Reaching the primary sites** checks every site against each starred office:

- **Two-way** - both places heard each other on one frequency. A check-in counts: when net control at one site checks in a station at another on a frequency, the two sites have worked each other there, as of wherever net control was checked in at that moment.
- **Through a relay** - no direct path, but both heard the same third station or site both ways. The station or site that bridges them is named underneath.
- **One-way only** - only one of the two has heard the other.
- **No path** - nothing reported either way. Before reading it as a gap, check the site was asked.

**Between sites** is the full grid, with the frequencies each row heard each column on.

<figure>
  <img src="/docs/img/net-control/site-coverage-reach.png"
       alt="Coverage by site. A table checks every site against the two starred offices: Gray Weather Office reaches the Example County EOC two-way on 146.520 FM; Naples Shelter reaches it through a relay, the North Office; Freeport Shelter reaches it through W2FERN, a home station, and has no path to the North Office. Below it, a grid of sites lists the frequencies each row heard each column on, two-way ones marked with a double arrow.">
  <figcaption>Every site against the primary offices: two-way, through a relay, one-way only, or no path.</figcaption>
</figure>

Below those are the **Repeaters and nodes** results by site, with their notes; a **Map** of the sites with a line for each path; **Counties reached**; and **Contacts outside the net**. A site counts as having reached a repeater if anyone there got in.

<figure>
  <img src="/docs/img/net-control/site-coverage-access.png"
       alt="The rest of Coverage by site. Repeaters and nodes: Naples Shelter reached the County VHF repeater but not the County UHF repeater or the EOC packet node, each with a note saying why; Freeport reached the VHF repeater at 50 W; Gray Weather Office reached all three. A map of the sites follows, with lines for each path. Counties reached lists York and Androscoggin, and the contacts outside the net are listed last.">
  <figcaption>Repeater and node results keep their notes, which is what explains a failure afterward.</figcaption>
</figure>

Each table keeps its heading row and first column in view as you scroll, so a square deep in a big grid still shows which two sites it's about. **Maximize** gives the grids the whole screen.

**Export to PDF** saves whichever view is showing as pages to print or hand to the EMA, and **Export to CSV** downloads it as a spreadsheet.

## After the drill

- **The closing email** has a **Sites** section listing who was at each site, and a **Coverage by Site** section: reach to the primary sites, repeaters and nodes with their notes, the pairs of sites, counties reached, and outside contacts.
- **The net report** has the same **Coverage by Site** section ahead of Station Coverage, in the page and its PDF. See [Reports and exports](/docs/net-managers/reports-and-exports/).
- **The team's Coverage page** keeps the results by location, if the net belongs to a team. See [Team coverage](/docs/team-leads/coverage/).
- **Personal coverage maps** are unaffected. A report from a site isn't a Home report, so it never lands on the operator's own map.

## Settings worth turning on for an exercise

- **Enable ICS-309 Communications Log format** on **Basic Info**, so the closing email carries the log in the form served agencies expect.
- **Power Src** on **Check-In Fields**, if the exercise asks which sites ran on emergency power.
- **Traffic handling**, if the exercise moves messages. See the traffic pages in [Net control](/docs/net-control/).
- **A drill plan**, for the objectives, the schedule of events, and the messages each site sends. See [Drill plans](/docs/net-managers/drill-plans/).
- **Chat**, for observations that fit nowhere else. It's part of the net's record.

## Related

- [Sites](/docs/net-managers/sites/), for setting up and importing the site list.
- [Drill plans](/docs/net-managers/drill-plans/), for the exercise's objectives, schedule, and prepared messages.
- [Station coverage](/docs/net-control/station-coverage/), for recording reports and reading the station-by-station table.
- [Reporting what you hear](/docs/operators/reporting-what-you-hear/), the operator's side.
- [Creating a net](/docs/net-managers/creating-a-net/), for the rest of the net's settings.
