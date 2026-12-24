---
title: Importing past activities
summary: Bring past meetings, work sessions, drills and activations into your team with their attendance.
kind: How-to
audience: Team administrators and roster managers over the whole team
owner: KC1JMH
revised: 2026-12-24
review_by: 2027-12-24
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/team-leads/importing-past-activities/
---

# Importing past activities

From the team's **Roster**, open **Imports** and choose **Past activities**. Download the blank template or the example file. Use this import to bring in attendance from before your team used ECTLogger. For a single activity, you can also [add it by hand](/docs/team-leads/activities/#add-a-past-activity).

Use one row per person per visit. Give the rows for one activity the same **Activity key**. You can put the activity details on just one of those rows and leave them blank on the others. If two rows give different values for the same activity field, the preview names both rows. Fix the activity fields before importing that activity.

## Columns

Dates and times use the team's time zone, shown on the import page. Save the file as CSV UTF-8. The file can hold up to 2,000 rows and 2 MB, with up to 500 visits per activity in one import.

<div class="table-scroll" markdown="1">

| Column | What to enter |
|---|---|
| Activity key | Required on every row. Use the same key for every person at one activity. Keep it for later imports. |
| Activity name | Required for each activity. |
| Kind | Required. Meeting, Work session, Drill or Activation. |
| Date | Required. The date the activity started, such as `2025-04-06`. |
| Start | Required. A 24-hour time, such as `18:30`. |
| End | Required. An end earlier than the start falls on the next day. |
| Place | Optional. Type the place as you want it to read on the activity. |
| Purposes | Optional. Business meeting, Training, Exercise, Equipment maintenance, Public service, Community service, Emergency, SKYWARN or Other. Separate multiple purposes with semicolons. Drills default to Exercise and activations to Emergency. |
| Member key | The person's key from the members import. Use the same **Source name** for both files. |
| Callsign | Use when Member key is blank. The callsign must belong to exactly one person on the team. |
| Time in | Optional. A 24-hour time. Blank uses the activity's start. |
| Time out | Optional. A 24-hour time. Blank uses the activity's end. |
| Travel minutes | Optional. A whole number of minutes for the round trip. |
| Note | Optional. A note for the activity. |

</div>

Use the members reference keys to look up a person and the past activities reference keys to look up an activity already imported under that source name. Rows that show **Matched by callsign** identify the person in the preview. Check that it's the person who attended. Add any missing people to your roster before importing their attendance. A person who left and came back can have two rows for the activity if their visits don't overlap.

## Worked example

The two rows below record two people at the same overnight drill. The second person arrived at 00:15 on April 7, stayed until the end and had 25 minutes of travel. The example uses the synthetic keys from the members example.

<div class="table-scroll" markdown="1">

| Activity key | Activity name | Kind | Date | Start | End | Purposes | Member key | Time in | Travel minutes |
|---|---|---|---|---|---|---|---|---|---|
| drill-001 | Night exercise | Drill | 2025-04-06 | 23:00 | 01:00 | Exercise; Training | example-001 | | |
| drill-001 | | | | | | | example-002 | 00:15 | 25 |

</div>

## Review and import

Check the activity details and how many people from the file were at each activity. A row with a problem in the person's attendance can be left out while the rest of that activity goes through. An activity needs at least one accepted person.

The import saves closed activities. You can see them under **Past activities**, export the attendance and find their time under **Hours**. The team's [record settings](/docs/team-leads/keeping-records/) remove an activity's place 90 days after it ended unless you change them, so the place of an older activity is removed within a day of the import. The import sends no emails, notifications or invites. The review lists any submitted months the file touches. Their submitted monthly report figures stay the same.

## Import again

Keep the same source name and activity key. A matching visit is unchanged, and the import can add a person under a key you've already used. To change activity details or a visit already recorded for a person, open that activity and make the correction there.

If the team already has an activity with the same name and start that was added by hand or imported under another source name, the preview holds the spreadsheet rows for review. They are skipped by default. Choose **Import as a second activity** if both took place.

## Undo an import

Open the batch in **Imports** and choose **Reverse import**. It removes the activities and visits it added when they are still as imported. Activities with later changes, such as added people, edited notes, confirmations, files or linked records, stay and are listed. The same goes for activities listed in a submitted monthly report. If a newer import added people to an activity, you can reverse the newer import first. Once the team's retention settings have removed the original cells, reversal is unavailable.
