---
title: Activities
summary: Start a meeting, work session, drill or activation, record arrivals and departures, move people between activities, find anyone overdue, call the roll, close, add a past meeting, set up a sign-in tablet, and send attendance to a served agency.
kind: How-to
audience: Whoever runs an activity, team administrators and roster managers
owner: KC1JMH
revised: 2026-12-23
review_by: 2027-12-23
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/team-leads/activities/
---

# Activities

An activity is a meeting, a work session, a drill or an activation. Each has a **tag board**, the live list of who's on the way, who's at each place and who's left. The person running it is shown after **Run by**.

On the team's page, **Open now** lists what's running, with **Tag me in** beside a meeting. The **Activities** card there opens the list of what's open and what's past. Choose one to open it. The arrow before its name goes back to the list, and the links above it go to the list or straight to the team's page.

An activity's page shows what it is, where it is and who runs it, then the buttons you're likely to need, then **People**. **More** holds the rest, such as **Hand over**, **Purpose and notes** and **Export CSV**. Buttons you can't use don't show.

While an activity is open, every trainee, active member and reserve on the team can see who is there and where. Once it closes, its people and places stay with those who were there, whoever ran it, team administrators and roster managers. Notes written about a person, a meeting's notes and handover briefings are only for those same people, open or closed. Nobody outside the team sees any of it. A teammate who isn't there yet can [tag themselves in](/docs/operators/your-team-record/#tag-yourself-in).

## Start an activity

1. Open **Teams**, choose your team and choose **Activities**.
2. Click **Start an activity**. If something is already open, you see it first. Go to it, or choose **Start another**. A team can have several open at once.
3. Choose the kind.
4. Enter a name such as “Saturday shelter drill”, and the details for that kind.
5. Click **Start**. You run it until you hand over.

<div class="table-scroll" markdown="1">

| Kind | How it runs |
|---|---|
| Meeting, Work session | It has a place and purposes. The check interval starts at 0, so nobody is marked overdue for not being heard from. You can tag everyone out at the end. See [Run a meeting](#run-a-meeting). |
| Drill, Activation | Each person has their own place, and picks it when they tag in. The check interval is on. You can add an incident reference and who authorized the work. The purpose starts as Exercise for a drill and Emergency for an activation. Change it with **Purpose and notes**. |

</div>

For a drill or activation, check the **Check interval**, in minutes. Someone tagged in and not heard from for that long is overdue. Use a shorter one for people in the field. Enter 0 to turn it off. It can't be changed after the activity starts.

Every open activity has a **QR code** that opens it. On a phone, choose **QR code**. On a wider screen, whoever can close the activity sees it beside the details, and clicking it makes it larger. People scan it, sign in, and choose **Tag me in**. The code never tags anyone in by itself, and it stops showing once the activity closes.

If you picked the wrong kind, choose **More**, then **Change kind**. Whoever is running it, team administrators and whole-team roster managers can. Once someone is tagged in or it has closed, a meeting or work session can't become a drill or activation, or the other way around.

By default any teammate with an account can start an activity. A team administrator can limit that to staff in [Settings](/docs/team-leads/setting-up-a-team/#settings).

## Record a visit

Whoever is running the activity and team administrators can record visits across the team. Roster managers can record visits for the people they manage. Times use the team's time zone, and a time from today is shown without its date.

1. Choose **Tag someone in** for an arrival. For someone still travelling, choose **More**, then **Tag someone en route**.
2. Choose the person by name or callsign. They can be on the roster without an account or callsign.
3. Choose the **Channel** you heard from them on. For a paper attendance sheet, choose **Paper**.
4. Enter the time on the sheet or the time they reported. Leave it blank to use the current time.
5. Choose a team location, enter a place name or choose **Mobile**.
6. Fill in the task, expected departure and round trip travel minutes if known. For someone en route, you can also enter **Expected arrival**.
7. Click **Tag in** or **En route**.

For a visitor, choose **More**, then **Add a guest**. Enter their name and any details they give you. Choose a unit if required. Click **Add guest**, then choose them under **Tag someone in**. The guest has an External record and stays out of the member directory and headcount.

If the name or callsign you type belongs to a member you can tag in, you're asked "Morgan Lee is on the roster. Tag in the member instead?" Choose **Tag in member**, or **Add as a guest** if it's someone else.

**Expected arrival** is when someone en route should get there. If they aren't tagged in by then, they show as [overdue](#find-anyone-overdue). Leave it blank and someone en route is overdue only after their expected departure.

## Move someone from another activity

A person is tagged in at one activity at a time, and being en route counts. When you tag in someone who is still at another one, you're asked first: "Morgan is still in at Saturday shelter drill. Tag out there and tag in here?"

- Choose **Move** to do both. The other activity shows them leaving at that moment, with your name and the note "Moved to another activity."
- Choose **Cancel** if they're still needed there.

If you can't see who is at the other activity, the question says only that they're at another one. You can still move them, at the current time only. It also lists equipment they hold, if you may see that. Moving them doesn't return it.

If they leave the other activity while the question is up, you're told and can tag them in here. A tag left open at an activity that has closed doesn't hold anyone back.

### If you moved the wrong person

Choose **Void** on their row and give the reason. They go back to being in, or en route, at the activity they came from, with their original arrival time. The dialog tells you this before you void. Both activities show who did it.

They can't be put back if that activity has closed or they've been somewhere else since. If that leaves them not shown anywhere, you're told. Find out where they are and tag them in there.

## Update a visit

1. When someone arrives, choose **Tag in** on their **En route** row.
2. If they change places, open their row with the arrow and choose **Move**. The time can't be earlier than their last move.
3. When they leave, choose **Tag out**. You can enter their round trip travel minutes here. Travel stays separate from time on site.

The app never tags anyone out for you. If they come back, use **Tag someone in** for a new visit. People who have left are listed under **Left**, below the places.

Open a row with its arrow for the rest: when they were last heard from, what they're holding, **Move**, **Heard from**, **Edit**, **Void** and **History**.

To correct a detail, choose **Edit**. For a visit entered by mistake, choose **Void** and give the reason. The struck entry stays in the list. **History** shows who recorded each change and when.

## Find anyone overdue

Open a row to see when the person was last heard from and how. These count:

- Tagging in, reporting en route or moving, by the person or recorded by you.
- **Heard**, **Heard from** or **I'm OK**.
- On the activity's linked net, the person's own check-in, recheck or chat message.
- On the linked net, a check-in entered by someone who holds the NCS or Logger role, for the person's main callsign.

A check-in someone else typed with the person's callsign doesn't count, and neither does one from before the tag began. Net control's entries stop counting if that operator steps down. A tap on a [sign-in tablet](#set-up-a-sign-in-tablet) starts or ends a visit and doesn't count as hearing from anyone, because anybody in the room can tap a name. If that tap is all there is, **Last heard** shows the arrival time and the check interval runs from it. **Edit** corrects the record and doesn't count as hearing from anyone.

A row is overdue in three cases:

- **Overdue: not heard from** means the check interval has passed since the last contact. This is for people tagged in, not people en route.
- **Overdue: past expected arrival** means someone en route isn't tagged in yet. Tagging them in ends it. The time stays on their row.
- **Overdue** means the expected departure has passed. This includes people still en route.

If an expected time is wrong, choose **Edit** on the row. An expected time never tags anyone in or out.

Overdue people are listed at the top of the activity and first at their place. When you reach someone, choose **Heard** on their row and pick **Radio**, **Phone** or **In person**. If a report was relayed, enter the time of the contact.

An open activity refreshes at least once a minute while the timer runs. It plays a tone when someone becomes overdue. **More**, then **Turn overdue sound off** stops the tone, and the browser remembers your choice. A browser may stay silent until you click something on the page.

### The overdue email

Whoever is running an activity gets one email for each one, listing everyone overdue there, with each person's place and last contact, and the expected arrival or departure they've passed. It goes within a few minutes of someone becoming overdue, then at most once per check interval while anyone still is, and never more often than every 15 minutes. With the interval off, it repeats at most once an hour. After a handover it goes to whoever took over.

It goes to the address they sign in with. If they have turned off email notifications, or their address doesn't accept email, it goes to the team administrators instead and says why. It also goes to them when no one is running the activity. **Open the activity** in the email goes to it. Sign in first if asked.

## Call the roll

Call the roll when you're unsure where people are, when plans change or before you leave a site. Whoever is running the activity, team administrators and whole-team roster managers can do it.

1. Choose **Start roll call**. At a meeting it's under **More**. Everyone tagged in or en route is listed as not answered.
2. People with the activity open choose **I'm OK**. Call the rest.
3. Choose **Heard** for each person you reach. Contact on the linked net also answers for them.
4. Go and look for anyone still on the list.
5. Choose **End roll call**. For anyone still listed, **History** on their row says no answer was recorded.

If you started one by mistake, choose **Cancel roll call**. Nothing is added to the history of anyone still listed. Answers already given are kept, and the team's History shows that you cancelled it.

Someone who tags in after the roll call starts isn't on its list. Anyone unanswered after five minutes is included in the overdue email. Closing the activity ends the roll call.

## Hand over

1. Brief the next person on the people still out, their assignments and any follow-up due.
2. Choose **More**, then **Hand over**.
3. Choose **Who runs it next**. They need a linked account.
4. Enter the effective time and a briefing.
5. Click **Hand over**. Check the name after **Run by** at the top.

"No one is running this activity" means the person who was running it has left the team or their account is gone. A team administrator or whole-team roster manager can use **Hand over** to choose someone, including themselves.

## Close an activity

1. Choose **Close drill**, **Close meeting** or whichever matches the kind.
2. Check the name and place of each person still in or en route.
3. Tick each person you're leaving tagged in.
4. Click **Close activity**.

It moves to **Past activities**. Whoever ran it or roster staff can still record a departure with **Tag out**. Edits and voids stop at close, except on a [past meeting you typed in](#add-a-past-meeting).

Tagging out does not return equipment. Record a return in [Equipment](/docs/team-leads/equipment/). A linked net keeps its own check-ins. Closing either leaves the other open.

## Run a meeting

A work session runs the same way.

1. Click **Start an activity** and choose **Meeting**. The name, place and purposes come from the last meeting. Change what's different.
2. Click **Start**.
3. Show the [QR code](#start-an-activity). People scan it, sign in, and tap **Tag me in**.
4. Use **Tag someone in** for anyone without a phone or an account, and **More**, then **Add a guest** for visitors. Their place is the meeting's place unless you change it.
5. At the end, choose **More**, then **Tag everyone out**. Enter the time the meeting ended, or leave it blank for now. Anyone still en route stays listed.
6. Choose **Close meeting**.

Anyone tagged in at a meeting can tag another attendee out when they leave. It's recorded as in person, at that moment, with the name of the person who did it. They can't change anything else, and it isn't offered at a drill or activation.

**Purpose and notes**, under **More**, can be changed during the meeting or after it closes, by whoever runs it, team administrators and whole-team roster managers. The people who were there can read them.

## Set up a sign-in tablet

A tablet by the door lets people tag themselves in and out of a meeting without a phone or an account. A team administrator pairs it once.

1. On the team's page, choose **Manage**, then **Sign-in tablets**.
2. Click **Pair a tablet**, name it for where it stays, such as "Fire station tablet", and click **Get a code**.
3. On the tablet, scan the QR code, or open the address shown and type the code. It works once, within 10 minutes.
4. Tap **Pair this device**. If someone is signed in to ECTLogger in that browser, this signs them out.
5. Set the tablet's screen to stay on, and lock it to the browser if it can do that.

### Choose the meeting it shows

With one meeting or work session open, the tablets show that one. With more than one open, they wait until someone chooses, and ask people to see whoever is running the meeting.

- Whoever is running a meeting opens it and clicks **Show this one**.
- A team administrator can do the same, or choose under **Meeting on the tablets** on the **Sign-in tablets** page.

The choice is for all of the team's tablets and lasts until that meeting closes.

### What it does

When a meeting is open, the tablet shows its name, its place and its QR code. People type at least two letters of their name or callsign, tap their name and confirm. It clears what was typed after 20 seconds.

- **Who it finds.** Trainees, active members and reserves, by name and callsign, eight at a time. A guest is found once they've been added. It has no list of who is there, but a name somebody searches for says **Tag out** if that person is tagged in. Anyone it can't find is told to see whoever is running the meeting.
- **What it records.** Arrival or departure at that moment. **History** on the row says "Recorded at" and the tablet's name. Use **Edit** or **Void** if somebody tapped the wrong name.
- **Someone still at another activity.** It never moves anyone. It says it can't tag them in, and to use their phone or ask whoever is running the meeting. Use **Tag someone in** on the meeting to [move them](#move-someone-from-another-activity).
- **Drills and activations.** It shows nothing about them, or that one is open.
- **When name search is off.** If **Find people by name on sign-in tablets** is off in [Settings](/docs/team-leads/setting-up-a-team/#settings), the tablet shows only the QR code.

If a tablet is lost or no longer needed, choose **Revoke** beside it. It stops working at its next request. A tablet nobody uses for 90 days also stops, and has to be paired again. Pairing, renaming and revoking are listed in the team's History.

## Add a past meeting

Use this to type in a paper sign-in sheet, or a meeting you didn't run in the app. It doesn't affect anything that's open. Only team administrators and whole-team roster managers can add one. Anyone else who was there can send [I was there](/docs/operators/your-team-record/#if-your-tag-in-wasnt-recorded).

1. On the **Activities** page, choose **Add a past meeting**, beside **Past activities**.
2. Enter the date, start and end. An end earlier than the start is the next day. If the end hasn't come yet, choose **Start it now** to run the meeting live with what you've typed so far. Check the name, place and purposes, which come from the last meeting.
3. Choose **Everyone who came last time**, then remove anyone who didn't come. Add others by name or callsign.
4. Enter times for anyone who came late or left early, and round trip travel if they gave it. A blank time uses the meeting's.
5. Choose **Add guest** for visitors.
6. Choose where the list came from under **Recorded from**, add notes, and click **Save meeting**.

You're shown as the person who ran it. Each person's **History** shows that you recorded it, how and when. To fix a mistake, use **Edit** or **Void** on the row. **Add attendees** adds anyone you missed.

## Confirm "I was there"

A teammate who isn't listed at a closed activity can send their own times with **I was there**. The list of activities shows how many are waiting, and the activity lists them under **To confirm**.

1. Check the times and travel. Use **Edit** if they need correcting.
2. Choose **Confirm**, or **Decline** with a reason.

Whoever ran the activity, team administrators and roster managers for that person can answer. Until someone confirms it, the entry isn't in the attendance, the team's hours, the CSV or the sign-in sheet, and it doesn't let the sender see who else was there.

## Send attendance to the agency

Whoever ran the activity, team administrators and whole-team roster managers can download an activity's attendance to paste into a served agency's attendance spreadsheet.

1. Open the activity. Past ones are under **Past activities**.
2. Choose **More**, then **Export CSV**.

There is one row for each visit that wasn't voided or waiting to be confirmed, with these columns: Row ID, Export number, Occasion, Date, Name, Callsign, Title, Agency, Phone, Email, Time in, Time out, Presence minutes, Travel minutes round trip, Recorded by and Channel.

- Someone still tagged in has an empty **Time out**. Someone who reported en route and hasn't arrived has an empty **Time in**.
- Each row has the minutes between its own two times. If someone's visits overlap, here or in another activity's file, the shared time is in both rows. The team's [Hours](/docs/team-leads/hours/) page counts it once.
- Travel is in its own column and isn't part of **Presence minutes**.
- A guest's agency and title are the ones entered with **Add guest**. A teammate's agency is your team.
- Phone and email are filled in as on the [roster export](/docs/team-leads/exports-and-history/#the-two-kinds). If you run the activity but aren't roster staff, you get them only for people who share their contact details with the team.

A visit keeps its **Row ID** in every export. If you export the same activity again, the file name and the **Export number** column say it is a re-run, with the date of the first export. Check the master spreadsheet for those Row IDs before you paste, so nobody is counted twice. Each export is listed in the team's History.

## Print a sign-in sheet

1. On an activity, choose **More**, then **Sign-in sheet**. Team administrators and whole-team roster managers have the same choice under **More** on the **Activities** page, for a blank sheet.
2. Choose **Filled in from this activity** or **Blank, with expected people**. From the **Activities** page the sheet is blank, so enter the meeting or event name and date.
3. For a blank sheet, check **Expected people**. It starts with everyone from the last activity of the same name. Add or remove anyone.
4. Choose a **Layout** and click **Download PDF**.

The sheet prints on Letter paper, landscape, with columns for name, title, agency, phone, email, round trip travel, time in and time out. A blank sheet, or one for an open activity, has empty lines for walk-ins. Enter what people write on it under [Record a visit](#record-a-visit), with the channel **Paper**, or with [Add a past meeting](#add-a-past-meeting) once it's over. It is not ICS-211.

## Use an agency's layout

A layout carries an agency's own title, column headings and footer text. Team administrators set them up.

1. On the **Activities** page, choose **More**, **Sheet layouts**, then **Add layout**.
2. Enter the sheet title and choose the agency, or **Whole team**.
3. Copy the footer text exactly as the agency wrote it. It prints as entered.
4. Enter the source (who gave you the form, or the document it came from) and its revision date.
5. Change any column headings that differ under **Column headings**.
6. Turn on **Published** and click **Save**.

A layout can't be published without a source, or with footer text and no revision date. The sheet prints both under the footer. To use one layout by default, choose it under **Sign-in sheet layout** in [Settings](/docs/team-leads/setting-up-a-team/#settings). Without one, the sheet has plain headings and no footer text.

## Next

[Keeping records](/docs/team-leads/keeping-records/) covers when the team clears places, tasks and notes. [Team locations](/docs/team-leads/locations/) covers adding a site to the list.
