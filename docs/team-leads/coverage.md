---
title: Team coverage
summary: Which of the team's shelters, offices and other locations can reach each other by radio, read from the team's nets and from older reports, and which ones still need testing.
kind: How-to
audience: Team administrators
owner: KC1JMH
revised: 2026-12-25
review_by: 2027-12-24
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/team-leads/coverage/
---

# Team coverage

A drill shows which shelters can reach the EOC by radio. The **Coverage** page keeps those results for the team, so the next person to staff a shelter can see what worked there, on which channel, and with what radio.

Open it from the team's page: **Radio**, then **Coverage**. Everyone on the team can read it. Team administrators match nets and type in older results.

## Before you start

- List the places on [Locations](/docs/team-leads/locations/), or let the first net add them, as described below. Include the EOC, since the other locations are measured against it.
- Run nets with coverage logging and sites. See [Coverage drills by site](/docs/net-managers/coverage-drills/).

## Use a net's results

Do this once for each net. It works on a closed net and changes nothing on it.

1. Open the net's **Edit** page, choose your team under **Team**, and save.
2. On the team's **Coverage** page, click **Match a net's sites** and choose the net.
3. For each site, choose which of the team's locations it is. A location with the same name is already chosen, so check it. Choose **Add as a new location** for a place the team hasn't listed. **Add 8 as new locations** does that for every site left over.
4. Click **Save**.

A new location takes the site's name, type, town and **Supported** tick. It also takes the address and notes when you can see them on the net.

On the next net you can skip the matching. Under **Sites** on the net's **Edit** page, click **Team locations** and tick the ones to add. They are matched already.

## Add an older result

For a past drill's report, or a test made without a net:

1. Click the **+** button at the bottom right.
2. Choose the **Location** and the **Other end**: another location, or a station or place you type.
3. Choose the **Result** as seen from the first location: **Both ways**, **Hears them, one way**, **Heard by them, one way**, or **Tried, not reached**.
4. Enter the **Date tested**, and if you know them the channel, where the result came from, and the radio.
5. Click **Add**.

It is listed as entered by hand. To correct or remove it, open the location's **Results** and click **Edit** beside it. A result from a net is corrected on the net.

## Read the page

**What's missing** lists the supported locations with something left to test: not tested yet, tested without reaching the EOC, or heard one way only.

The **Coverage map** appears below **What's missing** when at least two locations have usable coordinates. Open a marker for the location's status, when it was last tested, and the newest results. When places share a marker, open it to read all of them. The legend shows the marks and line styles on the map.

- A solid line means both ways. A dashed line means one way. Open a line to see who heard whom, the channel, and when it was tested.
- Turn on **Show paths that weren't reached** to see dotted lines for pairs that were tried without success. Each line uses the best of the newest results on each channel.
- **Not on the map** lists the locations with no usable coordinates. Team administrators can add latitude and longitude or a six- or eight-character grid square on **Locations**.

Below the map, the search and status filters narrow the list. Each location has a status:

| Status | What it means |
|---|---|
| Reaches the EOC | Both ends heard each other on at least one channel |
| By relay | No direct path, but one station or location has worked both ends. It is named under **Can relay** |
| One way only | One end has heard the other |
| Not reached | It was tested, and no result connects it to the EOC |
| Not tested | No results |
| Tested | It has results, and the team has no EOC on its list to measure against |

**Results** opens everything recorded for the location, newest first, with the date, the net, the channel, and the radio used there. The newest result with each place on each channel decides the status. Older ones stay listed, so you can see when a path last worked.

A relay may have been somewhere else on the day of the other test. Confirm it before you plan on it.

## Save a copy

Choose **Save as PDF** for a US Letter copy with the map, **What's missing**, and a table for each location. Set **Show paths that weren't reached** before saving if you want those dotted lines on paper. Choose **Download as CSV** to open the results in a spreadsheet. Each copy gives the newest result with each place on each channel and includes locations with no results. The search and status filters apply to the list on screen.

The map and both downloads follow the same permissions as the page. The members' copy uses approximate positions. A staff PDF is marked **Staff copy: not for posting** and includes notes.

## Record the radio

A 5 watt handheld in a gym and a 50 watt radio with an antenna on the roof give different answers. On a net with coverage logging, click the ear icon on a station's row and fill in **Radio setup** (installed there, in a vehicle, set up for the day, or handheld), **Radio** and **Power**. See [Station coverage](/docs/net-control/station-coverage/#record-a-stations-report).

## Who sees what

- **Members** see the supported locations, their approximate positions, and the paths between them. If the only relay is a location the team doesn't support, they see **By relay** without its name.
- **Team staff**, meaning anyone who holds a permission on the team, see every location, its position at the precision recorded, and the notes.
- **Nobody outside the team** sees the page. An administrator of the site in admin mode can read it, and the read goes in the site's activity log.

## Next

[Team locations](/docs/team-leads/locations/) covers the list itself, including the power, antenna and radio at each place.
