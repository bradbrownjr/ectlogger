---
title: Importing your roster spreadsheet
summary: Bringing a roster kept in a spreadsheet into a team, mapping its columns, checking what the import will do before it does it, re-importing the same file, reversing an import, and how long the original cells are kept.
kind: How-to
audience: Team administrators and roster managers over the whole team
owner: KC1JMH
revised: 2026-12-10
review_by: 2027-12-09
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/team-leads/importing-your-roster-spreadsheet/
---

# Importing your roster spreadsheet

An import reads a spreadsheet saved as a CSV file and adds or updates the team's records from it. You see what it will do to every row before anything changes, and you can reverse it afterward. Use it to retire the team's old spreadsheet without retyping it.

A team administrator, or a roster manager over the whole team, can import. A roster manager over units can't, because a file can touch any record. Nobody can import into an archived team. A site administrator in admin mode can see the list of imports and nothing else.

## Prepare the file

1. Save the spreadsheet as **CSV UTF-8**. In Excel, choose **CSV UTF-8 (Comma delimited)** under Save As. Any other kind of file is refused with "Save the file as CSV UTF-8 and try again."
2. Put the headings in the first row and one person on each row. Blank rows are skipped.
3. Keep the file to 2 MB, 2,000 rows, 60 columns and 2,000 characters in a cell. A larger roster goes in as more than one file.
4. If you have a column that holds a stable ID for each person, such as a member number, keep it. It is the **key**: it lets a later import find the same person again. Without one, names and callsigns are only suggestions, and you confirm each match yourself.

Keep phone numbers and unit numbers as text so a spreadsheet program doesn't drop their leading zeros. The import keeps each cell as written.

## Upload the file

1. Open the team, click **Roster**, and click the **Import** icon beside the page title.
2. Click **Choose a CSV file** and pick the file.
3. Check the **Source name**. It starts as "Roster spreadsheet". Use the same name each time you import from this spreadsheet, so the same people are found again.
4. Click **Upload and continue**.

The page also lists every import for the team, newest first. Each shows its file name, whether it is a Draft, Imported or Reversed, who did it and when, what it did in words ("12 added, 30 updated, 4 unchanged, 2 skipped, 1 needs review"), and, once it is imported, "Reconciled" or "Totals don't add up". The first means every row is accounted for. It also shows the date its original cells are removed (see [How long the original cells are kept](#how-long-the-original-cells-are-kept)). **Continue** opens a draft, and **Open** opens one that is finished.

A draft that is never imported is deleted, with its file's rows, after 14 days.

## Step 1: Columns

The first step has one row for each column in your file: its heading, the first values in it, and a choice of what it holds. ECTLogger fills in the choice for headings it recognizes, such as "First name", "Ham Call Sign" or "Email". Change any you disagree with. A column set to **Don't import** is left out. Each field can be held by one column.

- **Key column** — Choose the column that holds the key, or **No key column**.
- **Date format** — Choose how the dates in your file are written: **YYYY-MM-DD**, **M/D/YYYY** or **D/M/YYYY**. The import won't guess between them.
- **When a person is already on the roster** — **Fill in blanks only** never changes a value already on a record. **Update** replaces values that differ. The first is the safer start.

Click **Next** to save. If you come back later and change the columns or values, the page tells you that saving clears the choices you made on the Review step (rows you skipped and matches you accepted), and asks first. It asks only when there are some to clear.

## Step 2: Values

Some columns need you to say what their values mean: a status, a yes or no, a choice such as deployment, or a unit. This step lists the different values in each of those columns, how many rows hold each, and a choice of what each means.

- A **status** value means a stage: **Interested**, **Trainee**, **Active**, **Reserve**, **Former** or **External**. Former also takes a disposition, and the other stages can take **Participation**. A value that names a stage already, like "Reserve", is filled in for you. So are "Silent key" and "SK" (Former, Silent key) and "ISS" (Active, Home). Anything else, such as "Inactive", is yours to decide, because it could be Reserve or Former.
- A **unit** value is matched to one of the team's units by name.
- A yes or no, a choice or participation value is listed only when ECTLogger doesn't already understand it.

A blank cell is unknown and changes nothing on a record, so blank is never one of the choices. A deployment or background check cell that says "Unknown" is read the same way: it never replaces an answer the record already holds. A value you leave on **Not chosen** doesn't block anything, but each row that has it becomes an error and is not imported. The page shows how many rows that is.

## Step 3: Review

Review shows the rows with their outcomes. The chips along the top count them, and clicking one shows only those rows:

<div class="table-scroll" markdown="1">

| Outcome | What it means |
|---|---|
| Add | A new record will be made |
| Update | An existing record will change |
| Unchanged | The record already holds everything in the row |
| Needs review | The row might be someone already on the roster, and you decide |
| Skip | You chose to leave the row out |
| Error | The row has a problem and won't be imported |

</div>

Each row shows its number in the file, its key, its name, its outcome, and any messages, each naming the column and the problem. Open a row to see it field by field: what the record holds now, what your file says, and whether the import will apply it. A field it won't apply says why, such as "Not applied: fill in blanks only". A record linked to an account takes its name and callsigns from the account, and one that uses the member's sign-in address keeps it, so the import never changes those.

### Matches

A row whose key is already on a record updates that record. Otherwise ECTLogger looks for a record with the same callsign, the same email or the same name, and lists what it finds as **Possible matches on the roster**, with the reason. For each row that needs review you choose:

- **Use this record** — update that person.
- **Add as a new person** — make a new record.
- **Skip** — leave the row out.

A row with a single match on callsign or email is already pointed at that person. **Accept all suggested matches** accepts every such row at once. You can skip any row, and a skipped row can be accepted again.

If two rows in the file name the same key, the same record or the same new unit number, both become errors. Skip one and the other goes through.

### Rows with problems

**Download rows with problems** saves a CSV of the rows that are errors or that couldn't be imported, with the same columns as your file and a first column, **Problem**, saying what to fix. Fix them and import that file as a new import with the same source name. A cell that starts with =, +, - or @ is saved with a ' in front, so a spreadsheet program shows it as text instead of running it; the import reads it back without the '.

### Import

When the counts are right, click **Import**. The confirmation says what will be applied, for example "Add 12 people, update 30. 3 rows will not be imported." It also states that an import never invites anyone, sends email, links accounts or gives permissions. Click **Import** again and wait on the page: a file with 2,000 rows can take several seconds.

Each row is checked once more as it is applied. A row whose record changed after you reviewed it, or that the roster's own rules refuse, is not imported. The result lists it as "Changed by someone since you reviewed it; not imported", with the reason, and it is in the problems file. The rest of the import still goes through. After an import, opening a row shows each field it changed, with the old and the new value. A title shows "(pending review)".

### Titles wait for review

A title from your file, such as EC or AEC, is added to the record as **Pending review**. Until a team administrator approves it on the person's record, it isn't a title anywhere: not on the roster, the directory, exports or what the team shares with its section. See [Titles added by an import](/docs/team-leads/the-roster/#titles-added-by-an-import). Importing the same file again doesn't add it twice.

### Issued items

Columns about what the team issued go under **Issued items**: **Badge issued**, **Badge number**, **Uniform shirt issued**, **Shirt size**, **Vest issued**, **Door access** and **Door access issued**. Headings such as "Badge (received when?)", "Uniform Shirt (received and when?)", "Shirt size" and "Door access (Key holder?)" are recognized. If your team already made its own field with one of these names, the column goes to that field instead; change the choice to use the built-in one.

- A date column takes a date, or yes for an item issued on a date you don't know. No sets nothing.
- **Door access** takes yes or no. Yes with no date records door access with the date unknown.
- A row fills in the person's current item of that kind, or adds one when they have none. A second item of the same kind added by hand is left alone.
- No never marks an item returned or removes it. Do that on the person's record.

Reversing an import removes the items it added and puts back what it changed, unless someone changed the item since. See [Issued items](/docs/team-leads/issued-items/).

## What an import never does

- It never invites anyone, sends an email, links an account, or gives a permission.
- It never makes a title count until a team administrator approves it.
- It never changes a person's sharing choices.
- It never deletes a record. A person missing from the file is left as they are.
- It never overwrites a value with a blank cell, or with one that says "Unknown".
- It never reuses a unit number the team has issued before.

A new record starts at the stage you chose for its status, or at **Interested** with no status column. People you add by import stay yours to keep up until they link an account. See [Invites and account links](/docs/team-leads/invites-and-account-links/). The team's History tab shows each import and each record it changed, by field name and never by value. See [Exports and history](/docs/team-leads/exports-and-history/).

## Import the same spreadsheet again

Use the same **Source name** and the same key column. Each key the import has seen is remembered against its record, so the next import updates that person instead of adding them again. If the team has records but no keys yet, click **Download keys for this source** on the import page. It saves a spreadsheet of every record with its key (blank if it has none), name, callsign and unit number. Copy each person's key into a **Key** column in your file. The download is written to the team's history.

A record can hold one key for each source name. A row that carries a different key for a record that already has one is an error.

Without a key, a second import offers the people it added the first time as matches by name or callsign, and you confirm each.

## Reverse an import

**Reverse import** is on an import that has been run. The confirmation reads "Reverse this import?" It says that records the import added, which nobody has changed since, are removed, and that values it changed are put back unless someone changed them since. Those stay and are listed.

The result reads, for example, "Reversed 40, kept 2", and the rows that were kept show as **Kept** with the fields that changed. A record is kept if it has an account, an invite, a permission, a change request or an application, or if anyone has edited it since. A unit number the import issued stays retired. When the import matched a row to someone already on the roster and gave them the row's key, reversing takes the key back unless the person is kept, so the next import asks you about that match again.

If a newer import changed any of the same people, reversing the older one is refused with "A newer import changed some of these records. Reverse it first", followed by the newer import's file name and date. Reverse the newer import, then the older one.

A value put back can be one that a later import's file also holds, when that import found it already on the record and so changed nothing. Import that file again to set it.

If the import moved someone to **Former**, any changes they had asked for were withdrawn at that moment. Reversing puts their stage back but not those requests; they can ask again.

A title the import added that a team administrator has approved, declined or ended since stays as it is. One still waiting for review is removed.

An import can be reversed once. It can't be reversed after its original cells are removed.

## How long the original cells are kept

The file's original cells, and the values an import changed, are kept for reviewing and reversing it. They are removed 90 days after the import by default. The import page shows the date. After that the counts and each row's outcome stay, but the cells don't, and the import can no longer be reversed or give you a problems file.

This is a team setting, and a team administrator changes it. On **Manage**, open **Settings**, and under **Keeping records** find **Delete imported files' original rows after this many days**. The number is from 30 to 3650, or tick **Keep** to never delete. See [Keeping records](/docs/team-leads/keeping-records/).

## Next

[The roster](/docs/team-leads/the-roster/) covers adding and changing one record at a time. [Keeping records](/docs/team-leads/keeping-records/) covers what a team deletes, and when.
