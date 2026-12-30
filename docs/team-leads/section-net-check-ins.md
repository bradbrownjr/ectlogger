---
title: Section net check-ins
summary: Record which county each station checks in for on a section's net, then add the check-ins up by county for one net or several.
kind: How-to
audience: Section leaders, net control
owner: KC1JMH
revised: 2026-12-29
review_by: 2027-12-27
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/team-leads/section-net-check-ins/
---

# Section net check-ins

On a net whose **Team** is a section, each check-in can say which county or agency it is for. The section's leaders can then see which counties were heard, over one net or a whole storm.

## Set up the net

Choose the section as the **Team** on the net, or on the schedule that makes the net. The schedule passes it on. No other setting is needed, and a net with no section stays as it was.

## Log who a station is for

1. Enter the callsign.
2. In **Checking in for**, choose a county from the section's list, **Independent support station** or **General**. You can also type the name of an agency that isn't listed, such as the Red Cross.
3. Select **Team member** if the station is a member of that county's team but isn't at the agency. Select **Remote** if they are operating from somewhere else, such as home.

The box suggests what the station said on the section's last net. Leave it empty to use that answer. Operators who check themselves in see the same box.

The answer is in the **For** column of the net's list, on its report, and in the check-ins CSV.

## See the totals

Open the section and choose **Net check-ins** in the team bar. It starts with the last 30 days. Change the dates, or clear the checkbox beside a net to leave it out.

| Figure | What it counts |
|---|---|
| Check-ins | One for each station on each net. A station on six nets counts six times |
| Different stations | Each callsign once |
| Rechecks | Later check-ins by the same station on the same net |
| Counties heard | Counties with at least one check-in, out of all the counties on the section's list |

If a station's county changes during a net, its last answer on that net counts. Counties with no check-ins are named under the table. Demo nets are never counted.

**Copy as text** puts a short plain-text summary on the clipboard to paste into a Winlink message or an email. It has the totals for agencies, team members, independent support stations and general check-ins. **-R** after a callsign means the station was remote. **Download as CSV** saves the table.

## What a county team sees

A team linked to a section has **Section net check-ins** under **Activities**: the section's nets, and who checked in on each for that county. It doesn't show the other counties.

See [Incidents](/docs/team-leads/incidents/) to keep the nets of one storm or drill together.
