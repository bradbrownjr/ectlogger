---
title: Importing equipment and stations
summary: Prepare and import files for members' equipment, stations and station capabilities.
kind: How-to
audience: Team administrators and roster managers over the whole team
owner: KC1JMH
revised: 2026-12-16
review_by: 2027-12-09
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/team-leads/importing-equipment-and-stations/
---

# Importing equipment and stations

Import members first, then equipment, then stations, then what works on each station. Each kind has its own CSV file, blank template, example file and reference keys download on the Imports page. The examples use the member keys `example-001` and `example-002` from the members example. Import those members before using the equipment example, the equipment example before the stations example, and the stations example before the capabilities example.

Save each file as CSV UTF-8. The [roster import guide](/docs/team-leads/importing-your-roster-spreadsheet/) explains upload limits, column mapping, preview, corrections and import history.

## Keys and source names

Use the same source name for related files. A **Member key** identifies a member from that source's members import. An **Item key** identifies one item, and a **Station key** identifies one station. Both are required on their respective files. Keep those keys the same when you import a file again. The import updates the matching record instead of adding a second one.

Download reference keys for the source to find the keys already assigned. Records without a key have a blank key in that download. An item in a station's Equipment column must belong to that station's member. A row with an unknown member, item or station key is an error. Import the missing file first and try the row again.

Blank cells leave values unchanged. A nonblank Equipment cell replaces the station's whole list of linked items. When a status changes to In service, the item's out of service reason is cleared.

## Equipment file

| Heading | What it holds | Accepted values | Example |
|---|---|---|---|
| Member key | The item's owner | A member key from this source | example-001 |
| Item key | Stable key for the item | Text | radio-001 |
| Category | Kind of item | Radio, Computer, Interface, Antenna, Mast, Feed line, Battery, Power supply, Other. Required for a new item. | Radio |
| Make and model | Make and model or a short description | Text, required for a new item | Example portable |
| Serial number | Optional serial number | Text | EX-001 |
| Status | Service status | In service, Out of service | In service |
| Out of service reason | Why an out-of-service item is unavailable | Text | Needs a new cable |
| Note | Other item details | Text | Spare radio |

Serial numbers are restricted. The file, preview and corrections download can contain them, and the original cells are kept under the team's import retention settings. Team history does not include serial numbers.

## Stations file

Separate list values with semicolons.

| Heading | What it holds | Accepted values | Example |
|---|---|---|---|
| Member key | The station's owner | A member key from this source | example-001 |
| Station key | Stable key for the station | Text | station-001 |
| Name | Station name | Text, required for a new station | Home |
| Station type | Where or how it operates | Home, Vehicle, Portable, Deployable. Required for a new station. | Home |
| Bands | Bands the station lists | 160m, 80m, 60m, 40m, 30m, 20m, 17m, 15m, 12m, 10m, 6m, 2m, 1.25m, 70cm, 33cm, 23cm, GMRS, MURS | 2m; 70cm |
| Modes | Modes the station lists | FM voice, SSB, CW, AM, DMR, D-STAR, System Fusion, P25, Packet, APRS, Winlink, VARA, JS8Call, FT8, fldigi/NBEMS | FM voice; Winlink |
| Most power (W) | Maximum power in watts | Number greater than 0 and at most 1500 | 50 |
| Power sources | Available power | Grid, Battery, Generator, Solar, Vehicle | Grid; Battery |
| Backup hours | Backup runtime in hours | Number from 0 through 1000 | 8 |
| Antenna | Antenna description | Text | Example antenna |
| Notes | Other station details | Text | Portable antenna available |
| Equipment | Whole list of items used | Item keys from this member, separated by semicolons | radio-001; battery-001 |

## What works on each station file

Each row describes one combination. An identical combination already on that station is unchanged. Blank Used for and Winlink path cells leave those parts unstated.

| Heading | What it holds | Accepted values | Example |
|---|---|---|---|
| Station key | Station using the combination | A station key from this source | station-001 |
| Band | Band that works with the mode | A listed band from the stations table | 2m |
| Mode | Mode that works on the band | A listed mode from the stations table | Winlink |
| Used for | Optional use | Voice net control, Relay, Message origination and delivery, Winlink client, Winlink RMS gateway, Packet BBS, APRS, Other | Winlink client |
| Winlink path | Optional path | Telnet (internet), RF to a gateway, RF peer-to-peer | RF to a gateway |

A path is accepted when the mode is Winlink or Used for is Winlink client or Winlink RMS gateway. Station tests are not imported. A new combination starts as **Not tested** until someone records a test.

## Review and reverse

Review the rows before importing. Errors name the missing key and the file to import first. Download rows with problems, correct the file and upload it again. An unchanged row needs no write.

To undo an import, open it in import history and choose **Reverse import**. The import removes records it added and restores values it changed where the records have not changed since. It lists records it keeps. Reverse newer dependent imports first. Once the original cells have been removed under the retention settings, the import can no longer be reversed.
