---
title: Importing equipment and stations
summary: Import members' equipment and stations, team equipment and kits, and past antenna sweeps.
kind: How-to
audience: Team administrators, equipment managers and roster managers over the whole team
owner: KC1JMH
revised: 2026-12-24
review_by: 2027-12-18
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/team-leads/importing-equipment-and-stations/
---

# Importing equipment and stations

Team administrators and equipment managers can open **Equipment** and choose **Imports** for [team equipment and kits](#team-equipment-and-kits) and [antenna sweeps](#antenna-sweeps). You see only the files you can import.

For members' own equipment, open **Imports** from the roster. Import members first, then equipment, then stations, then what works on each station. Each kind has its own CSV file, blank template, example file and reference keys download on the Imports page. The member equipment and station examples use the member keys `example-001` and `example-002` from the members example. Import those members before using the equipment example, the equipment example before the stations example, and the stations example before the capabilities example.

Radio plans are imported from the **Radio plans** page. See [Import plans from a spreadsheet](/docs/team-leads/radio-plan/#import-plans-from-a-spreadsheet).

For attendance from earlier activities, see [Importing past activities](/docs/team-leads/importing-past-activities/).

Save each file as CSV UTF-8. The [roster import guide](/docs/team-leads/importing-your-roster-spreadsheet/) explains upload limits, column mapping, preview, corrections and import history.

## Keys and source names

Use the same source name for related files. A **Member key** identifies a member from that source's members import. An **Item key** identifies one item, and a **Station key** identifies one station. Both are required on their respective files. Keep those keys the same when you import a file again. For equipment and stations the import updates the matching record instead of adding a second one.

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

## Team equipment and kits

Choose **Team equipment and kits**. Give each item its own row, including each part of a kit. Team items have separate keys from members' personal equipment. Use the same source name as the members file if you name a holder. Ask the roster manager for member keys if you cannot download them.

For a new item, fill in one of **In kit**, **Held by**, **Location** or **Status**. You can also give a status for a kit part that is missing or away for repair. The import records where you saw the item and the file name. It creates no checkout, acknowledgment, due date or maintenance task.

### Columns

Use dates like `2026-03-14`. For dollar amounts enter 0 through 100000000 with up to two decimal places, for example `$325.50`. Owner and acquisition columns appear only when you can see ownership records.

| Column | What to enter |
|---|---|
| Item key | Required. Unique text that stays with the item. |
| Name | Required for new items. A short name for the register. |
| Category | Required for new items. Radio, Antenna, Power, Kit or case, Computer, Cable or accessory, Other. |
| Make | Manufacturer. |
| Model | Model name or number. |
| Serial number | Manufacturer's serial number as text. |
| Asset tag | Your team's tag as text. Keep any leading zeros. |
| Condition | Good, Fair, Needs repair, Out of service, Unknown. New items start at Unknown if blank. |
| Notes | Free text about the item. |
| In kit | Item key of a kit in this source or anywhere in this file. The import adds kits before their contents. A kit cannot contain itself, even through another kit. Fix any errors on the kit before importing its contents. |
| Held by | Member key of a trainee, active member or reserve member already on the roster. |
| Seen with them on | Date you saw the item with that member. Use only with Held by. Leave blank for the import day in UTC. No future dates. |
| Location | Name on the team's Locations list. Capitalization does not matter. An unlisted name stays as text with a note. Add the location first to link it. Restore archived locations first. |
| Status | Missing or Out for repair. Use Missing when you cannot account for the item. |
| Owner | Name on the team's Owners list. Add the owner first. Capitalization does not matter. |
| How acquired | Purchased, Donated, Grant-funded, On loan, Transferred in, Unknown. |
| Date acquired | Date the team received the item. |
| Acquired from | Name of the supplier, donor or lender. |
| Cost | Amount paid in dollars. |
| Replacement value | Cost to replace the item in dollars. |
| Insured | Yes, No, Unknown. |
| Insurance note | Text about coverage. |
| Funding source | Grant name or funding agency for a grant-funded item. |
| Award number | Grant award identifier as text for a grant-funded item. |
| Federal share (%) | Number from 0 to 100 for a grant-funded item. Enter `75` for 75 percent. |
| Last inventory | Date you last checked the item. |

When the key matches, your update choice applies to descriptions and acquisition details. Blank cells leave values alone. A kit with contents must stay a kit. The preview flags differences in custody or owner. Record a handoff or an ownership change on the item's page to preserve its history.

Reversal restores earlier values on unchanged items. It removes untouched new items and their first custody and ownership entries, contents before kits. It keeps changed items, kits that still hold items and items with later handoffs, ownership changes, maintenance, donations, guides, antenna setups or sweeps so those records keep their links.

## Antenna sweeps

Choose **Antenna sweeps**. Each row records one past test. **A sweeps import records past tests only and never completes a maintenance task.** Add the antenna system first. The import uses the last setup recorded by the test date in the team's time zone. If the test predates all setups, it uses the earliest one. Upload attachments separately on the sweep page.

### Columns

Use decimal points for measurements. The import rejects decimal commas.

| Column | What to enter |
|---|---|
| Sweep key | Required. Unique text that stays with this test in this source. |
| Antenna system | Required. Name of one active system. Capitalization does not matter. If two systems share a name, rename one first. |
| Operator | Member key from the same source. Import the member first. Fill in either Operator or Operator name. |
| Date tested | Required. Date like `2026-03-14`, no later than today for the team. |
| Operator name | Name as text when you have no member key. Leave blank if you filled in Operator. |
| Purpose | Required. Baseline, Periodic, After repair, Changed setup. |
| Instrument | Required. Instrument name or make and model. |
| Calibration or reference | Text describing the calibration or reference used. |
| Measurement point | Required. Where you connected the instrument. |
| Start (MHz) | Required. Positive frequency in megahertz. |
| End (MHz) | Required. Positive frequency at or above the start. |
| Sample spacing (kHz) | Positive distance between readings in kilohertz. |
| Antenna position and height | Text describing the antenna placement. |
| Feed line arrangement | Text describing the feed line and connections. |
| Tuner or matching state | Text describing the tuner or matching network settings. |
| Weather and surroundings | Text about conditions during the test. |
| Limit from | Name of the document or other source of the limit. |
| Result | Required. Pass, Fail, Inconclusive. |
| Summary | Free text about the findings. |
| Source | Name of the original log. Defaults to CSV import. |
| Readings | Required. Separate frequency and standing wave ratio (SWR) pairs with semicolons, for example `7.040=1.3; 7.150=1.2`. Use each frequency once, within the range including both ends. Each SWR must be at least 1. |
| Upper SWR limit | Number at least 1. Applies to every reading in the row. |

A matching sweep key with the same values shows as unchanged. If the values differ, the row shows “Correct this sweep on its page.” Make the correction there to keep the original test.

Reversal keeps sweeps with changes, corrections or attachments and sweeps you can no longer manage. It also keeps any sweep another remaining test uses for its default comparison so you can still compare the readings. Choosing a comparison by hand does not save a link.

## Review and reverse

Review the rows before importing. Errors name the missing key and the file to import first. Download rows with problems, correct the file and upload it again. An unchanged row needs no write.

To undo an import, open it in import history and choose **Reverse import**. The import removes records it added and restores values it changed where the records have not changed since. It lists records it keeps. Reverse newer dependent imports first. Once the original cells have been removed under the retention settings, the import can no longer be reversed.
