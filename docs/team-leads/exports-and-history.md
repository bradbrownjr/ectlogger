---
title: Exports and history
summary: Downloading the roster as a Directory or a Full roster file, what no export includes, and reading the team's History tab.
kind: How-to
audience: Team administrators and roster managers
owner: KC1JMH
revised: 2026-12-23
review_by: 2027-12-16
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/team-leads/exports-and-history/
---

# Exports and history

The roster downloads as a spreadsheet file (CSV). Every download is written to the team's history, so the team can always see who took a copy and when. This page covers both.

## Download the roster

1. Open the team and click **Roster**.
2. Click the export icon beside the page title (**Export the roster**).
3. If you may download both kinds, choose **What to export**. Otherwise the dialog shows the one you have.
4. Tick the columns you want. A count above them says how many people the file will hold.
5. Click **Download**.

You need at least one column ticked. The file is named after the team, the kind and the date, such as example-county-ares-directory-2026-12-09.csv, with the date in Eastern time. It opens in a spreadsheet program, with accented letters intact.

A cell that starts with =, +, - or @ is saved with a quote in front, so a spreadsheet program shows it as text and doesn't run it as a formula.

## The two kinds

**Directory** — "Names, callsigns, and the contact details members share with the team." It is the same list a teammate sees on the Roster page, so a teammate may download it too while the team has **Members see the team directory** turned on. It holds teammates only (trainees, active members and reserves). An email address or phone number is filled in only for a person who turned on **Share my contact details with the team**; for everyone else the cell is empty. Its default columns are Name, Callsign, Titles, Unit number, Email and Cell phone.

**Full roster** — "Everything you can see on the roster, except staff notes." Team administrators and roster managers get it. It holds every stage, including Interested, Former and External, and every column in the dialog. A roster manager over units gets only the records in their units. Its default columns are Name, Callsign, Stage, Units, Unit number, Email, Cell phone and Deployment.

In the Full roster the dialog groups the other columns under **Identity**, **Membership**, **Contact**, **Address**, **Sharing choices**, **Skills**, **Background check**, **Team fields**, **Issued items** and **Training**. The street address, town and county, the issued items and the training columns are never ticked at first. Tick them when you need them. Leads see everyone's contact details in this file, whether or not the person shares them with the team, so keep the file somewhere private.

<div class="table-scroll" markdown="1">

| Group | Columns | In the Directory |
|---|---|---|
| Identity | Name, First name, Last name, Callsign, GMRS callsign, Titles, Unit number | Yes |
| Contact | Email, Cell phone, Home phone, Email source, OK to text, OK to call | Email, Cell phone and Home phone only, and only where the member shares |
| Membership | Stage, Units, Date joined, Stage changed, Date left, Last confirmed, Confirmed by (account ID), Deployment, Participation | No |
| Address | Street address, Town, County | No |
| Sharing choices | Share with team, Share with section, Sharing changed, Sharing changed by (account ID), Reason for sharing change | No |
| Skills | Skills, Other memberships | No |
| Background check | Background check, Background check sent, Background check submitted, Background check approved, Checked by | No |
| Team fields | Each of the team's own fields with **Include in exports** ticked. See [Team fields](/docs/team-leads/team-fields/#exports-and-imports) | Only fields everyone on the team can see |
| Issued items | One column for each kind of item the team has recorded, such as ID badge or Uniform shirt, listing the items still out, like "L, issued 2026-03-04". Never the note. See [Issued items](/docs/team-leads/issued-items/#exports-and-imports) | No |
| Training | Once the team has chosen its training, one column for each course on its list, headed by the course code. A cell holds the date of the newest record, such as "2026-03-04", or "date unknown", or "expired 2026-01-02" for a course past its renewal. On an ARES Task Book list, **Task Book level** holds the member's level, such as Basic. Tasks have no columns. Never the note or level comments. See [Training](/docs/team-leads/training/#exports-and-imports) | No |

</div>

The file shows the words the app shows, such as Trainee or Willing, and not internal codes.

## What no export includes

- A **staff note**, on the record or on a training record or issued item, or the comments on a level sign-off.
- A former member's reason for leaving (Left, Transferred, Silent key or Other).
- The background check form, a date of birth, or any result. ECTLogger never holds them. The **Background check** columns hold the step (Not started, Sent, Submitted, Approved or Unknown), the date of each step, and the agency named in **Checked by**.
- Invites, account links, applications and change requests.
- Past titles, and who appointed anyone or when. The **Titles** column lists current titles by name only, and leaves out a title an import added that is still waiting for review.

No export has a filter in the dialog. Pick the columns, download, and sort or filter the file in your spreadsheet program.

An administrator of the site who is in admin mode can read a team's roster but can't download it: "Leave admin mode to download a record." See [Supporting a team in admin mode](/docs/admins/teams-support/).

An activity's attendance is a separate download. See [Send attendance to the agency](/docs/team-leads/activities/#send-attendance-to-the-agency).

## History

**Manage**, then **History**, lists what has been done to the team. Team administrators see it. So does an administrator of the site in admin mode. Roster managers and members don't.

The list is newest first, 50 at a time; **Load more** adds older rows. Each row is one line: the date and time (to the minute, in your time zone), who did it, and what was done, with the member's name after it as a link to their record. Before anything has happened it says "Nothing has been recorded yet."

When the same person does the same thing several times in one minute, such as adding nine equipment items, the rows fold into one that says "Added 9 equipment items". Click the arrow beside it to see each one.

The chips above the list, **All**, **Members**, **Equipment**, **Library**, **Agencies**, **Callouts**, **Open actions**, **Radio plans**, **Locations**, **Settings** and **Imports**, narrow it to one kind of change. They act on the rows already loaded, so click **Load more** to look further back.

An export reads as "Exported the roster: full roster, 24 rows" or "directory, 18 rows". It names the kind and how many people were in the file, and never what was in it.

Other rows say things like "Started the team", "Gave a permission: roster manager", "Changed a setting: members see the team directory", "Approved an application", "Saved a roster view: Deployable HF", "Changed a saved roster view: Deployable HF to HF nets", "Deleted a saved roster view: HF nets", "Asked for a change: stage" and "Removed records under the retention settings". When a person's details change, the row names the fields, such as "Changed a member's details: cell phone, email", and never what they were changed from or to. That is deliberate. The history is kept for the life of the team, so it never holds a contact detail that [Keeping records](/docs/team-leads/keeping-records/) would remove.

A change of background check step reads "Changed a background check step: Submitted". It names the step and nothing else, not a date, an agency or an outcome.

The history doesn't show a member viewing a record, or an administrator of the site reading the team. Those reads go in the site's activity log, which only site administrators see.

## Next

[Keeping records](/docs/team-leads/keeping-records/) covers how long details are kept. [Roles and permissions](/docs/reference/roles-and-permissions/#teams) lists who may export.
