---
title: Team fields
summary: The More fields tab. Adding the team's own fields to member records, choosing who sees and changes each one, contact-detail fields, exports and imports, reordering, archiving and removing a field.
kind: How-to
audience: Team administrators
owner: KC1JMH
revised: 2026-12-16
review_by: 2027-12-10
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/team-leads/team-fields/
---

# Team fields

Built in already: contact details, stations and the equipment they use, issued items. Add a field here only for something they don't cover, such as whether someone has an account on another system. A team administrator sets them up. A team can have up to 30 fields in use.

Open them from the team's page: **Manage**, then the **More fields** tab.

A badge, uniform shirt, vest, helmet, door key or access card, or team kit is an [issued item](/docs/team-leads/issued-items/), recorded on the member's **Staff** tab. It needs no field.

## Add a field

1. Click **Add field**.
2. Enter a **Label**, such as "Other system account". Add **Help text** if members need a hint; it shows under the field on the record.
3. Choose the **Answer type**:
   - **Text**: up to 500 characters.
   - **Choice from a list**: add each choice under **Choices**.
   - **Yes or no**: saved as Yes, No or Unknown.
   - **Date**: a calendar date.
   - **Number**: such as 12 or 3.5, with no commas.
4. Choose **Who can see it** and **Who can change it** (see below).
5. Tick **Include in exports** if the field belongs in the roster downloads. It starts ticked.
6. Tick **Counts as a contact detail** if the field holds a way to reach someone (see below).
7. Click **Save**.

Every field starts as Unknown on every record. Nothing is filled in for anyone.

## Who sees it and who changes it

| Who can see it | Who reads it |
|---|---|
| **Staff only** | Team administrators, and roster managers over the member's part of the team |
| **Staff and the member** | Staff, and the member on their own record |
| **Everyone on the team** | Staff, the member, and the team's trainees, active members and reserves while the team shows them its directory |

**Who can change it** is **Staff** or **Staff and the member**. A field only staff can see is changed only by staff. A member changes a field on the **About** tab of their record and saves it with the rest of the page.

Leaders of a section team never see team fields.

## Contact-detail fields

Tick **Counts as a contact detail** for a field such as a radio club phone number or a pager address. Two things follow:

- On a field everyone on the team can see, other teammates see it only when the member shares their contact details with the team (**Share my contact details with the team** on the member's record). Staff see it either way.
- It is removed with the rest of a former member's contact details, under the retention settings or by **Remove contact details**. See [Keeping records](/docs/team-leads/keeping-records/).

## Exports and imports

With **Include in exports** ticked, the field is a column under **Team fields** in the export dialog:

- **Full roster** offers every exported field.
- **Directory** offers only fields everyone on the team can see, and leaves each cell blank where a teammate would not see it.

A member's own download includes the fields they can see. Archived fields stay in the Full roster export.

When you [import a roster spreadsheet](/docs/team-leads/importing-your-roster-spreadsheet/), each field in use is offered as a column under **Team fields**. A choice column takes the choice's name, and a yes-or-no column takes yes or no.

## Change the order

The fields show on a record in the order of the list. Use the up and down arrows beside a field to move it.

## Edit, archive or remove a field

**Edit** changes any setting. Once a record holds a value for the field, its **Answer type** can't change, and a choice that a record uses can't be taken out of the list. Rename the choice instead.

**Archive** takes the field off records, forms and imports. Staff still see its saved values on each record, marked "(archived)", and in the Full roster export. Archived fields are listed under **Archived fields**; **Restore** puts one back at the end of the list.

**Remove** deletes a field no record holds a value for. If a record holds one, the field can't be removed, and the dialog offers to archive it instead.

Every change to a field goes in the team's [history](/docs/team-leads/exports-and-history/#history).
