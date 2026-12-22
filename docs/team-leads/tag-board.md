---
title: Tag Board
summary: Open a board, record arrivals and departures, find anyone overdue, call the roll, hand over, close the board, run or log a meeting, set up a sign-in tablet, and send attendance to a served agency.
kind: How-to
audience: Board keepers, team administrators and roster managers
owner: KC1JMH
revised: 2026-12-22
review_by: 2027-12-18
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/team-leads/tag-board/
---

# Tag Board

Use **Tag Board** to keep track of who's on the way, who's at each place and who's left. For a meeting or work session, see [Run a meeting](#run-a-meeting) and [Log a meeting afterward](#log-a-meeting-afterward).

The keeper, team administrators, roster managers and teammates with a visit on the board can see the people and places. Other teammates see the board name, who opened it, the keeper, the opening time and how many people are in. They can [tag themselves in](/docs/operators/your-team-record/#tag-yourself-in).

## Open a board

1. Open **Teams** and choose your team.
2. Choose **Tag Board**. If someone has already opened a board, you'll see it here. The team can have one open board at a time.
3. Click **Open board** (the plus at the bottom right). Leave **Tag board** chosen.
4. Enter a name such as “Saturday shelter drill”.
5. Choose a linked net if you need a reference to it.
6. Check the **Check interval**, in minutes. Someone tagged in and not heard from for that long is overdue. Use a shorter one for people in the field. Enter 0 to turn it off. It can't be changed after the board opens.
7. Enter the incident reference and who authorized the work if you have those details.
8. Click **Open board**. You're the keeper until you hand over.

By default any teammate with an account can open a board. A team administrator can limit that to staff in [Settings](/docs/team-leads/setting-up-a-team/#settings).

## Record a visit

The keeper and team administrators can record visits across the team. Roster managers can record visits for the people they manage. Times on the board use the team's time zone, and a time from today is shown without its date.

1. Choose **Tag in** for an arrival or **Tag someone en route** for someone still travelling.
2. Choose the person by name or callsign. They can be on the roster without an account or callsign.
3. Choose the **Channel** you heard from them on. For a paper attendance sheet, choose **Paper**.
4. Enter the time on the sheet or the time they reported. Leave it blank to use the current time.
5. Choose a team location, enter a place name or choose **Mobile**.
6. Fill in the task, expected departure and round trip travel minutes if known.
7. Click **Tag in** or **En route**.

For a visitor, choose **Add guest** first. Enter their name and any details they give you. Choose a unit if required. Click **Add guest**, then choose them under **Tag in**. The guest has an External record and stays out of the member directory and headcount.

## Update a visit

1. When someone arrives, choose **Tag in** on their **En route** row.
2. If they change places, choose **Move** on their row.
3. When they leave, choose **Tag out**. You can enter their round trip travel minutes here. Travel stays separate from time on site.

The board never tags anyone out for you. If they come back, use **Tag in** for a new visit. People who have left are listed under **Left**, below the places.

To correct a detail, choose **Edit**. For a visit entered by mistake, choose **Void** and give the reason. The struck entry stays on the board. Open **History** on a row to see who recorded each change and when.

## Find anyone overdue

Each row shows when the person was last heard from and how. These count:

- Tagging in, reporting en route or moving, by the person or recorded by you.
- **Heard** or **I'm OK**.
- On the board's linked net, the person's own check-in, recheck or chat message.
- On the linked net, a check-in entered by someone who holds the NCS or Logger role, for the person's main callsign.

A check-in someone else typed with the person's callsign doesn't count, and neither does one from before the tag began. Net control's entries stop counting if that operator steps down. A tap on a [sign-in tablet](#set-up-a-sign-in-tablet) starts or ends a visit and doesn't count as hearing from anyone, because anybody in the room can tap a name. If that tap is all there is, **Last heard** shows the arrival time and the check interval runs from it. **Edit** corrects the record and doesn't count as hearing from anyone.

A row is overdue in two cases:

- **Overdue: not heard from** means the check interval has passed since the last contact. This is for people tagged in, not people en route.
- **Overdue** means the expected departure has passed.

Overdue people are listed at the top of the board and first at their place. When you reach someone, choose **Heard** on their row and pick **Radio**, **Phone** or **In person**. If a report was relayed, enter the time of the contact.

An open board refreshes at least once a minute while the timer runs. It plays a tone when someone becomes overdue. The speaker button turns the tone off or on, and the browser remembers your choice. A browser may stay silent until you click something on the page.

### The overdue email

The keeper gets one email listing everyone overdue, with each person's place and last contact. It goes within a few minutes of someone becoming overdue, then at most once per check interval while anyone still is. With the interval off, it repeats at most once an hour. After a handover it goes to the new keeper.

It goes to the address the keeper signs in with. If the keeper has turned off email notifications, none is sent. **Open the board** in the email goes to it. Sign in first if asked.

## Call the roll

Call the roll when you're unsure where people are, when plans change or before you leave a site. The keeper, team administrators and whole-team roster managers can do it.

1. Choose **Start roll call**. Everyone tagged in or en route is listed as not answered.
2. People with the board open choose **I'm OK**. Call the rest.
3. Choose **Heard** for each person you reach. Contact on the linked net also answers for them.
4. Go and look for anyone still on the list.
5. Choose **End roll call**. **History** on a row shows if that person never answered.

Someone who tags in after the roll call starts isn't on its list. Anyone unanswered after five minutes is included in the overdue email. Closing the board ends the roll call.

## Hand over

1. Brief the next keeper on the people still out, their assignments and any follow-up due.
2. Choose **Hand over**.
3. Choose the new keeper. They need a linked account.
4. Enter the effective time and a briefing for the board.
5. Click **Hand over**. Check the keeper's name at the top of the board.

## Close the board

1. Choose **Close**.
2. Check the name and place of each person still in or en route.
3. Tick each person you're leaving on the board.
4. Click **Close board**.

To see a past board, choose it in the list. If another board is open, the arrow beside its name goes to the list. The keeper or roster staff can still record a departure with **Tag out**. Edits and voids stop at close, except on a [logged meeting](#log-a-meeting-afterward).

Tagging out does not return equipment. Record a return in [Equipment](/docs/team-leads/equipment/). A linked net keeps its own check-ins. Closing either leaves the other open.

## Run a meeting

1. Click **Open board** and choose **Meeting**. The name, place and purposes come from the last meeting. Change what's different.
2. Click **Open meeting**. The check interval starts at 0, so nobody at the meeting is marked overdue for not being heard from.
3. Show the QR code on the board. Tap it to make it larger. People scan it, sign in, and tap **Tag me in**. The code only opens the board, so it never tags anyone in by itself.
4. Use **Tag in** for anyone without a phone or an account, and **Add guest** for visitors. Their place is the meeting's place unless you change it.
5. At the end, choose **Tag everyone out**. Enter the time the meeting ended, or leave it blank for now. Anyone still en route stays on the board.
6. Choose **Close**.

Anyone tagged in at a meeting can tag another attendee out when they leave. It's recorded as in person, at that moment, with the name of the person who did it. They can't change anything else, and it isn't offered on other boards.

**Purpose and notes** can be changed during the meeting or after it closes, by the keeper, team administrators and whole-team roster managers. The people who were there can read them.

## Set up a sign-in tablet

A tablet by the door lets people tag themselves in and out of a meeting without a phone or an account. A team administrator pairs it once.

1. On the team's page, choose **Manage**, then **Sign-in tablets**.
2. Click **Pair a tablet**, name it for where it stays, such as "Fire station tablet", and click **Get a code**.
3. On the tablet, scan the QR code, or open the address shown and type the code. It works once, within 10 minutes.
4. Tap **Pair this device**. If someone is signed in to ECTLogger in that browser, this signs them out.
5. Set the tablet's screen to stay on, and lock it to the browser if it can do that.

When a meeting is open, the tablet shows its name, its place and its QR code. People type at least two letters of their name or callsign, tap their name and confirm. It clears what was typed after 20 seconds.

- **Who it finds.** Trainees, active members and reserves, by name and callsign, eight at a time. A guest is found once they're on the board. It has no list of who is there, but a name somebody searches for says **Tag out** if that person is tagged in. Anyone it can't find is told to see the keeper.
- **What it records.** Arrival or departure at that moment. **History** on the row says "Recorded at" and the tablet's name. Use **Edit** or **Void** if somebody tapped the wrong name.
- **Other boards.** It shows nothing about a board that isn't a meeting, or that one is open.
- **When the directory is off.** If **Members see the team directory** is off in [Settings](/docs/team-leads/setting-up-a-team/#settings), the tablet shows only the QR code.

If a tablet is lost or no longer needed, choose **Revoke** beside it. It stops working at its next request. A tablet nobody uses for 90 days also stops, and has to be paired again. Pairing, renaming and revoking are listed in the team's History.

## Log a meeting afterward

Use this to type in a paper sign-in sheet, or a meeting you didn't run on the board. It doesn't affect a board that's open. Anyone who may open a board can log a meeting.

1. On the **Tag Board** tab, choose **Log a meeting**. If a board is open, choose the arrow beside its name first.
2. Enter the date, start and end. An end earlier than the start is the next day. Check the name, place and purposes, which come from the last meeting.
3. Choose **Everyone who came last time**, then remove anyone who didn't come. Add others by name or callsign.
4. Enter times for anyone who came late or left early, and round trip travel if they gave it. A blank time uses the meeting's.
5. Choose **Add guest** for visitors.
6. Choose where the list came from under **Recorded from**, add notes, and click **Save meeting**.

You're the keeper of the meeting you log. Each person's **History** shows that you recorded it, how and when. To fix a mistake, use **Edit** or **Void** on the row. **Add attendees** adds anyone you missed.

## Confirm "I was there"

A teammate who isn't on a closed board can send their own times with **I was there**. The list of boards shows how many are waiting, and the board lists them under **To confirm**.

1. Check the times and travel. Use **Edit** if they need correcting.
2. Choose **Confirm**, or **Decline** with a reason.

The keeper, team administrators and roster managers for that person can answer. Until someone confirms it, the entry isn't in the attendance, the team's hours, the CSV or the sign-in sheet, and it doesn't let the sender see who else was there.

## Send attendance to the agency

The keeper, team administrators and whole-team roster managers can download a board's rows to paste into a served agency's attendance spreadsheet.

1. Open the board. For a closed one, choose it under **Past boards**.
2. Choose **Export CSV**.

There is one row for each visit that wasn't voided or waiting to be confirmed, with these columns: Row ID, Export number, Occasion, Date, Name, Callsign, Title, Agency, Phone, Email, Time in, Time out, Presence minutes, Travel minutes round trip, Recorded by and Channel.

- Someone still on the board has an empty **Time out**. Someone who reported en route and hasn't arrived has an empty **Time in**.
- Travel is in its own column and isn't part of **Presence minutes**.
- A guest's agency and title are the ones entered with **Add guest**. A teammate's agency is your team.
- Phone and email are filled in as on the [roster export](/docs/team-leads/exports-and-history/#the-two-kinds). A keeper who isn't roster staff gets them only for people who share their contact details with the team.

A visit keeps its **Row ID** in every export. If you export the same board again, the file name and the **Export number** column say it is a re-run, with the date of the first export. Check the master spreadsheet for those Row IDs before you paste, so nobody is counted twice. Each export is listed in the team's History.

## Print a sign-in sheet

1. On a board, choose **Sign-in sheet**. In the list of boards, team administrators and whole-team roster managers have the same button on the **Tag Board** tab.
2. Choose **Filled in from this board** or **Blank, with expected people**. Without a board the sheet is blank, so enter the meeting or event name and date.
3. For a blank sheet, check **Expected people**. It starts with everyone on the last board of the same name. Add or remove anyone.
4. Choose a **Layout** and click **Download PDF**.

The sheet prints on Letter paper, landscape, with columns for name, title, agency, phone, email, round trip travel, time in and time out. A blank or open board's sheet has empty lines for walk-ins. Enter what people write on it under [Record a visit](#record-a-visit), with the channel **Paper**, or with [Log a meeting](#log-a-meeting-afterward) once it's over. It is not ICS-211.

## Use an agency's layout

A layout carries an agency's own title, column headings and footer text. Team administrators set them up.

1. In the list of boards, choose **Sheet layouts**, then **Add layout**.
2. Enter the sheet title and choose the agency, or **Whole team**.
3. Copy the footer text exactly as the agency wrote it. It prints as entered.
4. Enter the source (who gave you the form, or the document it came from) and its revision date.
5. Change any column headings that differ under **Column headings**.
6. Turn on **Published** and click **Save**.

A layout can't be published without a source, or with footer text and no revision date. The sheet prints both under the footer. To use one layout by default, choose it under **Sign-in sheet layout** in [Settings](/docs/team-leads/setting-up-a-team/#settings). Without one, the sheet has plain headings and no footer text.

## Next

[Keeping records](/docs/team-leads/keeping-records/) covers when the team clears places, tasks and notes. [Team locations](/docs/team-leads/locations/) covers adding a site to the list.
