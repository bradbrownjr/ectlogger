---
title: Team locations
summary: Listing the shelters, EOCs, points of distribution and other places a team supports, who sees each one and its address, importing an agency's site list from a spreadsheet, and archiving a location.
kind: How-to
audience: Team administrators
owner: KC1JMH
revised: 2026-12-25
review_by: 2027-12-18
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/team-leads/locations/
---

# Team locations

A team supports places: the county EOC, the shelters and points of distribution (PODs) the EMA may ask it to staff, a hospital, a fire station. The **Locations** page keeps each one by name and type, with an address, coordinates and notes for the team's staff.

Open it from the team's page: **Radio**, then **Locations**. The menu also says how many locations the team has and how many it supports. Team administrators add, change, archive and import. Everyone else on the team reads.

## Add a location

1. Click the **+** button at the bottom right. On a team with no locations yet you can also use **Import** at the top (see [Import an agency's list](#import-an-agencys-list)).
2. Enter the **Name**, such as "Example County EOC" or "Riverside School shelter". A name can be used once on the team. It makes no difference whether it is capitals or small letters, or whether the older location with that name is archived.
3. Choose a **Type**: EOC, EMA office, Shelter, POD, Staging area, Hospital, Fire station, Warming or cooling center, Repeater site, or Other. POD means point of distribution.
4. Enter the **Address**, and the **Coordinates or grid square** if you have them, such as `43.1001, -70.2002` or `FN43pc`. The page warns when it can't read what you typed as coordinates or a grid square, and still saves it.
5. Add a **Note** for what the team needs to know, such as who holds the key, parking or which door to use.
6. Under **Setting up a radio there**, record the **Backup power** (none, a place for a portable generator, an inlet to plug one into, or a generator on site), the **Best spot for a radio**, the **Antenna**, and any **Radio there now**.
7. Under **What works by radio from here**, list what you can do from there: see [What works by radio](#what-works-by-radio).
8. Tick **The team supports this location** if the team staffs or serves it. Leave it unticked for a place on an agency's list that the team has not agreed to staff.
9. Click **Add**.

## What works by radio

List the bands and modes that work from an EOC, a shelter or any other location, so nobody has to ask on the day. It is about what you can do there. The radio itself goes in **Radio there now**.

1. Choose the **Mode**, then tick every one of the **Bands** it works on.
2. Choose what it is **Used for**, such as voice net control or a Winlink client. For Winlink, choose the **Path** too.
3. Click **Add**. Each band gets its own line.
4. On a line you have tried, enter the **Last tested** date and the **Result**. Change them after the next test.

**Takes part in SHARES** is yes, no or not stated. SHARES is the federal HF program for emergency messages, and its frequencies and stations are For Official Use Only, so don't type them here.

Anything you leave out reads **Not stated**, never "no".

If your team is linked to a section, the section sees the name of each EOC you support, what works there, its backup power and SHARES, on your [county sheet](/docs/team-leads/county-sheets/). It doesn't see the address, notes or equipment, or any other location. To stop sharing it, open **Manage**, then **Section**, and turn off **Share what your EOC can work by radio**.

## The list

Each location shows its name and type, with a **Supported** tag, its address, coordinates, note, radio details and any other columns an import kept. The icons at the top switch the page between a striped list and cards, and sort it alphabetically or by type. The search box looks in the name, type, what works by radio, address, note and the other columns.

Under the search box, the first chips narrow by status: **All**, **Supported**, **Not supported** and **Archived**, each with its count. The chips after them narrow by type, and list only the types the team has used.

## Who sees what

A published list of possible shelters can send people to one that is closed. So the list is not public, and a member sees only what the team has chosen to staff.

- **A member** (a trainee, active member or reserve with no permission on the team) sees only the **supported** locations, with their name, type and what works by radio from them. Addresses, original coordinates, notes, the details under **Setting up a radio there**, and other columns are for staff. On **Coverage**, members can see roughly where each supported location is when it has usable coordinates.
- **Team staff** see every location with all of it. That is anyone who holds a permission on the team: a team administrator, a roster manager (over the whole team or a unit), a library editor or an equipment manager.
- **Team administrators** are the only ones who add, change, archive, restore or import.
- **Nobody outside the team** sees the list: not applicants, former members, section leaders, other teams or visitors. A linked section reads what works at an EOC on the county sheet instead. An administrator of the site in admin mode can read it, and the read goes in the site's activity log.

Addresses are hidden while Public mode is on, like a member's contact details. They are stored encrypted.

## Import an agency's list

An EMA often sends its shelter or POD list as a spreadsheet. Import it once instead of typing it. If you are starting a list, open the import dialog and choose **Blank template** for a CSV with just the headings or **Example file** to see sample rows. Replace the examples with your own locations before importing.

1. Click **Import** at the top of the page and choose the file, an Excel workbook (.xlsx) or a CSV file. Choose the **Sheet** if the workbook has more than one.
2. Check **Headings are on** and match the **Columns**. The page guesses from the headings, so most lists need no changes. Choose the column that holds each location's **Name**.
3. If the list has a **Supported** column, match it. A row is marked supported only when that column says yes. Without one, every row comes in as not supported, and you tick the ones the team staffs afterward.
4. Choose the **Type for every location**. The page guesses from the file name, such as a file with "PODs" in it.
5. Read the preview: how many rows are **New**, **Already on the list** and **Repeated in the file**. Then click **Import**.

The list's other columns, such as capacity or a point of contact, are kept with each location and shown to team staff. The street address, town and state become the **Address**, and a latitude and longitude become the **Coordinates**.

A name already on the team's list is **left exactly as it is**: the import never changes an existing location, even to fill in a blank. Archived locations count, so restore one to update it. A name that appears twice in the file is added once, from its first row. One import holds at most 500 rows; split a longer list.

The file is read and not kept. Formulas in a workbook are not run.

## Archive a location

Click **Archive** on the location. It leaves the list and keeps everything. To see it again, choose **Archived** above the list, then **Restore**. Equipment that was kept at an archived location still shows it, so archiving never loses where an item lives.

## Equipment

An item's **Usually kept at** can be one of these locations. See [Team equipment](/docs/team-leads/equipment/#where-it-is-usually-kept).

## Coverage

Which locations can reach each other by radio is on the team's [Coverage](/docs/team-leads/coverage/) page. It can also add a net's sites to this list.

## History

The team's **History** tab lists each change under the **Locations** chip: a location added, changed, archived or restored, and an import with how many it added and skipped. A change names the location and the fields, never an address, coordinates or note, and an import records counts only. See [Exports and history](/docs/team-leads/exports-and-history/#history).

## Not here yet

Showing the locations on a map comes later.
