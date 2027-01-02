---
title: Changelog
summary: Every user-facing change, newest first, in the format the in-app What's New dialog reads from.
kind: Reference
audience: Everyone
owner: KC1JMH
revised: 2027-01-01
review_by: 2027-09-22
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/CHANGELOG/
---

# Changelog

All notable changes to ECTLogger are documented here.

---

# January 1, 2027

**ECTLogger Version 2**

## New Features

* **Teams: A home for your emergency communications team** — Your ARES, RACES, CERT or other team can now have its own page and roster, started from the spreadsheet you use today. The user guide's new Team leads section shows how to get started. [Learn more](/docs/team-leads/)
  * **People**
    * Keep a roster, and let members update their own records
    * Invite team members to your Team and ask them to update their status and capabilities, individually or all at once
    * Track training, plan sessions, and credit everyone who signs in
    * Plan for continuity, so your roster, records and schedule of work carry on when leadership changes
    * Show your team's callsign on its page and in the Teams list
    * Find your team's and members' email, phone, Winlink, packet BBS and ham radio PBX extensions on one Contacts page
  * **Meetings, drills and activations**
    * Plan ahead, see who is on site, and catch up on the notes afterward
    * Email people when you need them, and see who is available
    * Texting is coming, once our phone number is approved
    * Notify active, ISS, reserve or trainee members, or whole units
    * See the year's exercises, who took part and what to fix
    * Keep a storm or incident's nets together, with each county's status and a reminder before each net
  * **Equipment and radio**
    * Keep track of equipment, procedures and radio plans
    * Start a quick-start plan for each scenario from your agencies and radio plans
    * See which shelters and other locations can reach each other by radio
    * Record the Winlink post offices your team and members use when the internet is down
  * **Reports and printing**
    * Link your nets, and fill in the ARES monthly report (Form 2) from the hours your team logs
    * Print a team binder with your own stations and training, or a pocket notebook
    * Maine teams: make the annual CERT report due July 31, with the year's activities, training and roster in one spreadsheet
    * Copy a net summary for Winlink with totals by kind of check-in and remote stations marked
  * **Section coordinators**
    * See your counties' sheets, radio capabilities, meeting attendance, calendars and monthly report figures in one place
    * Run your section's nets and see which counties checked in, for one net or several
* **Teams: After-action reports for a whole storm** — Each team can write up what went right, what to do better and whether objectives were met, then send it to the section and save it as a PDF. Section leaders can read every county's report in one place. [Learn more](/docs/team-leads/incidents/#write-the-after-action-report)
* **Teams: Reach your county leaders** — A section can send a deployment, net reminder or announcement to the leaders of every linked county at once. The list follows each team's roster, so a new EC is included automatically. [Learn more](/docs/team-leads/deployments/#reach-every-countys-leaders)
* **Net View: Reopen a net closed by mistake** — If you close a net too soon, or it closes itself while it's still running, click Reopen within 24 hours. It carries on with the same start time, check-ins and chat. When you close it again, the new log says it replaces the one already sent, and if nothing changed, no second log goes out. [Learn more](/docs/net-control/closing-the-net/#after-the-log-has-gone-out)
* **Net View: Undo a close** — For 5 minutes after you close a net, click Undo to put it back on the air before anyone is emailed. The log goes out after that, or as soon as you click Send now or archive the net. [Learn more](/docs/net-control/closing-the-net/#in-the-first-5-minutes)
* **Net View: Sort the check-in list** — Click a column heading to find a station by callsign, name or location. Only your own view changes. [Learn more](/docs/net-control/logging-check-ins/#sorting-the-list)
* **Check-in: Keep logging when the connection drops** — Check-ins you enter wait on your device and send themselves when the connection returns, with the time you entered them. [Learn more](/docs/net-control/logging-check-ins/#when-the-connection-drops)
* **Support: See what it costs to run ECTLogger** — A new page lists the hosting, email and development costs and the donations that have come in. If you'd like to help, you can give once or monthly.

## Improvements

* **Performance: Faster on big nets, and easier to use** — Typing a check-in stays quick with 100 stations on the list, where each key may have lagged. The initial page load is smaller and loads faster. We also updated the libraries ECTLogger is built on. The check-in list and its entry boxes now fit smaller windows, the button you reach with the Tab key has a clear outline, and ECTLogger follows your device's reduced motion and high contrast settings, if you use them.
* **Net View: A shorter toolbar** — Buttons you use all through a net stay in view, and the rest are grouped into Panels, Net and Reports menus. Your own actions, such as Step away, Edit check-in and Check out, are together under a You button that shows your role or status. If you prefer the earlier toolbar, choose Earlier toolbar in the Net menu. You can switch back at any time. [Learn more](/docs/net-control/the-net-control-desk/)
* **Mobile: Run a net from your phone** — Net control can now mark the active speaker, raise or lower a hand, and step a station away from the check-in list on a phone, the same as on a computer. [Learn more](/docs/operators/in-the-field/#whats-different-on-a-small-screen)
* **Net View: The check-in list keeps up** — When you're at the end of the check-in list, it scrolls by itself as stations check in. Scroll up and it stays where you put it. [Learn more](/docs/net-control/logging-check-ins/#sorting-the-list)
* **Net View: See who's back** — When a station returns from stepping away, its row flashes gold so net control notices. [Learn more](/docs/net-control/logging-check-ins/)
* **Traffic: Radiograms follow the 2026 rules** — Punctuation, email addresses, the word count and the handling codes now match RRI's current guidelines, and the ARL texts match ARRL's latest list. [Learn more](/docs/operators/filing-traffic/#how-a-radiograms-text-is-written)
* **Accessibility: Easier to read and find** — Each browser tab now shows the name of its page, so you can tell several apart, and orange and blue labels have stronger contrast.
* **Admin: Supporting a team** — In admin mode you can open a team's roster to help its leaders. You can read it but not change it, and each time you do is written to the activity log. The one change you can make is to answer a member's request for a new team administrator. [Learn more](/docs/admins/teams-support/)
* **Admin: Net toolbar choices** — The Users tab shows how many people use the new net toolbar and how many went back to the earlier one, so you can tell how the change is going over.

## Bug Fixes

* **Sign-in: Back to where you were going** — If you open a link or scan a code after your session has expired, signing in now takes you to that page instead of the Nets page.
* **Schedule: Unfinished logs stay open** — Creating a schedule's next net no longer archives a net whose log you still have to send.
* **Check-in: Stepping away keeps your role** — When a net's manager marked an NCS or Logger as away, that station lost its role. The role now stays, and is still there when they return. [Learn more](/docs/net-control/roles-and-stepping-away/#stepping-down-and-stepping-away)
* **Net View: Spaces around bold text** — A line with more than one bold or italic phrase in a net script, announcement or note now keeps the spaces between them.
* **Net View: Headings stay readable** — Scrolling the check-in list no longer draws the action buttons over the headings.
* **Maps: Stations no longer go missing** — When the map service was too busy to look up a place, that station could stay off the map for days. It is now looked up again the next time you open the map.
* **Check-in map: Coverage lines in the PDF** — Lines between stations now meet their markers in the PDF you save, so it matches the map on your screen.
* **ICS-214: Headings line up** — On the printed ICS-214, the headings in Resources Assigned and the Activity Log now sit over their own columns.
* **Dark mode: Date and time buttons you can see** — The calendar and clock icons in date and time boxes now stand out against the dark background.
* **Admin: Users table fits the page** — The buttons at the end of each row are smaller, so Delete is no longer cut off at the right.
* **Admin: Deleting an account clears its net roles** — An account made later can no longer end up with a deleted account's role on a net.

---

# January 1, 2027

## New Features

* **Schedule: Move the rotation down when you swap** — When you put someone else on a date, you can now have everyone after it move down a week, so the operator who was replaced takes the next net instead of losing a turn.
* **Schedule: Choose when a new rotation starts** — When you change the NCS rotation, you can now pick the date the new order begins. Earlier dates keep the operators they already had, so you can set up next month's rotation without disturbing this month's.
* **Schedule: Trade dates between two operators** — When you swap someone in, you can now have the two operators take each other's turn in one step, instead of making two swaps.
* **Check-in: Names and towns for new stations** — When net control enters a callsign ECTLogger hasn't seen before, the name and town are filled in from HamDB.org, so there's less to type. Anything you've already typed is kept.

## Bug Fixes

* **Schedule: Rotation changes show right away** — After you reorder the NCS rotation, the Schedule tab now shows the new dates without closing and reopening the Staff window.
* **Mobile: Rotation names stay readable** — On a phone, long names in the rotation list no longer run under the buttons.

---

# December 29, 2026

## Bug Fixes

* **Backups: Off-site copies wait for a slow server** — A backup server that was slow to answer could miss that night's copy. ECTLogger now waits longer and tries the connection up to three times before it emails administrators.

---

# December 28, 2026

## Improvements

* **Self-hosting: Development server stays private** — The start scripts now open the development server only to the computer it runs on, so other devices can't reach it. To use it from another device on your own network, add `DEV_HOST=0.0.0.0` to `frontend/.env`.

---

# December 23, 2026

## Improvements

* **Net View: Unrecorded check-outs** — When a net closes, you're now asked about any station that would be credited with more than 12 hours because its check-out wasn't recorded. Correct when the net ended, enter a check-out time, or confirm they stayed. For any left blank, the net's manager gets one email with a link, so your log shows how long people really took part.

## Bug Fixes

* **Net View: Unauthenticated messages blocked** — Someone who wasn't signed in could make chat or status messages appear for everyone viewing a net. ECTLogger now ignores those messages, so you see only what it saved or net control sent.

---

# December 22, 2026

## Improvements

* **Statistics: Scheduled and ad hoc nets, and images to post** — The Statistics page now shows how many scheduled and ad hoc nets use ECTLogger beside the nets they've held, lays out its cards in two rows, and a new PNG button saves the figures and the check-in map as images ready to post.

---

# December 21, 2026

## Improvements

* **Feeds: One item per change** — The changelog feed now lists each change on its own, linked to its day on the changelog page, so your feed reader shows what changed instead of a version number.

---

# December 8, 2026

## New Features

* **Privacy: Public mode** — Turn on Public mode in your account menu to hide email addresses, phone numbers and street addresses on every page, so you can present ECTLogger or share your screen without showing anyone's contact details. Click a hidden value to show just that one for a moment.
* **Email: Refused addresses** — When your email provider refuses our messages outright, ECTLogger stops sending to that address and shows a notice on your profile, so you know to fix it. Send a test from there to start receiving email again.
* **Admin: Blocked addresses** — Admin > Users lists every address whose mail server refused our email, with the server's reply, and unblocks it with one click.

## Bug Fixes

* **Traffic: Reminders keep going** — When a reminder email to one operator could not be delivered, the reminders for every message after it were skipped. Each held message now gets its reminder even when another one fails to send.

---

# December 7, 2026

## Improvements

* **Net View: Shorter frequency chips** — The frequency chips at the top of a net and on each station show just the frequency and mode again. Hover over a chip, or press and hold on a phone, to see its offset, tone and description.

---

# December 5, 2026

## New Features

* **Calendar: Add a net to your calendar** — Click Calendar on an upcoming net, or on a date in the schedule calendar, to add it to Google Calendar or download it for any other calendar app. A recurring schedule downloads as one repeating event, so a weekly net is one import instead of one per week.
* **Reports: Corrections after the log is sent** — Once a net's log has been emailed, a check-in you change shows its original value struck through beside the correction, and a deleted check-in stays in the log, struck through. Once a log is corrected, the net report, ICS-309 and ICS-214 show the revision number and date beside the page number, and **Reports > Revisions** opens or prints the log as it stood at an earlier revision.
* **Calendar: Subscribe to your nets** — Profile > Settings > Calendar feed gives you a calendar link with the nets from every schedule you subscribe to. Add it to Google Calendar or any calendar app and new dates, NCS picks and cancellations show up on their own. Make a new link or turn it off any time.

## Improvements

* **Self-hosting: One command to update the database** — After updating or restoring a server, run `backend/scripts/upgrade_db.py` to bring its database up to date, instead of running numbered scripts one at a time.

---

# December 3, 2026

## New Features

* **Schedule: Demo nets** — Choose Demo as the schedule type to try ECTLogger, train operators, or show it to your club and ARES team. A demo net works like any other, including reports and Archived Nets, and deletes itself 24 hours after it closes, so practice runs stay out of your club's net history and statistics.
* **Schedule: Skip dates** — List the dates your net doesn't meet, such as holidays, once or every year. No net is made for a skipped date, nobody is reminded, and the calendar shows it crossed out. With an NCS rotation, choose whether the operator on duty sits that date out or the rotation waits a week.
* **Admin: Merge frequency entries** — When two entries in the shared frequency list are the same repeater, such as a copy someone added with the offset and tone filled in, you can merge them from the Frequencies tab. Pick the entry to keep and which values to keep. Every net, schedule, check-in and ICS-205 line moves to it, and the copy is deleted. Entries on the same frequency and mode are marked as possible duplicates. [Learn more](/docs/admins/frequencies/#merge-two-entries)

## Improvements

* **Admin: Admin mode times out quietly** — When admin mode closes after 15 minutes, you carry on as a regular user, and the Admin page returns you to the dashboard. The two-factor code is asked for only when you switch back to admin.

## Bug Fixes

* **Schedule: Cancelling a date in the NCS rotation cancels its net** — Before, the net was still made the day before, and staff and subscribers were reminded about it.

---

# December 2, 2026

## Improvements

* **Net View: Net audio from the lobby** — If an audio stream URL has been saved in the net's settings, the Audio button now shows as soon as the lobby opens, so stations can listen while they wait. A schedule's Basic Info tab now has the Audio Stream URL field too, so every net from that schedule gets the link. Broadcastify, Icecast, Shoutcast and WebSDR links all work.
* **Docs: Button icons beside every button** — The documentation now shows each button's icon next to its name, so you can match what you read to what's on screen, and the net control desk page now covers every button on the bar.

---

# December 1, 2026

## New Features

* **Net View: See who's watching** — The net's NCS can click the Online count to see who has the net open without checking in, and help them find the check-in button. A Profile setting hides your callsign from that list.
* **Admin: Weekly dependency check** — Admins get an email every Monday listing known security advisories in the packages the site runs, or confirming there are none.

## Improvements

* **ICS-309: The full form, page by page** — The ICS-309 now follows the ICS 309 form ARES groups use (rev. Dec 2017), with Msg # columns, and each page is a full form with its header boxes and Page x of y.

## Bug Fixes

* **Reports: PDF tables no longer cut off** — The check-in log, the ICS-309 and the coverage tables in a net report's PDF now fit the page, and a page breaks between rows instead of through one.
* **Check-in: Corrected callsigns fill in the station** — When you fix a misheard callsign in the check-in list, the station's saved name, location and spotter number now fill in, as they do when you first log a station.
* **Email: This week's net email, not last week's** — Net reminders, the Net Active notice and the net log now carry the net's date in the subject, so your mail app no longer groups them with last week's and opens the old one.
* **Reports: Chat photos in the ICS-309** — A photo posted in chat now shows as [Photo] in the ICS-309 and the closing email's chat log, instead of a line of code.
* **Email: Forwarded net logs keep their layout** — A net log you forward now arrives with its tables and headings intact.
* **Chat: Photos for visitors** — Some chat photos showed as broken images to visitors who weren't signed in. They now show for everyone.
* **Admin: Menu on phones in admin mode** — On a phone, the admin countdown is now a lock and the minutes left, so the menu button stays on screen.

---

# November 19, 2026

## New Features

* **Net log: Send it again** — Net control can email a closed net's log again to themselves, the subscribers, or the distribution list.
* **Net settings: Distribution list** — A net can send its reminder the day before and its log to one group address, such as a groups.io list.
* **Admin: Admin mode** — Admins now use the app as a regular user and choose Switch to admin, with their two-factor code, when they need admin tools. Admin mode closes after 15 minutes without an admin action, or when you choose Lock admin, so a screen left open in a public place no longer carries admin access.

---

# November 17, 2026

## Bug Fixes

* **Frequencies: Repeaters that share a frequency** — A second repeater on a frequency already in the list, with its own name and tone, can now be added. Until now it was refused as a duplicate.
* **Frequencies: Edit your own schedule's frequencies** — A schedule's manager can now edit a frequency, such as its offset and tones for an ICS-205, when only their own nets and schedules use it. Until now only an administrator could edit one that past nets used.

---

# November 16, 2026

## Bug Fixes

* **Profile: A wrong code no longer signs you out** — Entering a wrong password or authenticator code in Profile > Security signed you out. Now the screen says the code didn't work and you can try again.
* **Nets: Delete and cancel windows fit on a phone** — On a narrow screen their buttons ran into each other. Now they wrap onto a second line, and Close & Archive is green like the other buttons that send the log.

---

# November 15, 2026

## New Features

* **Net forms: Choose what the closing email includes** — A new Reports tab lets the net manager pick the sections of the closing email and the net report, including the net's announcements and each station's answer to the topic of the week.
* **Communication plan: Build an ICS-205** — Turn on Build an ICS-205 on the Communication Plan tab to give each channel its role, such as primary or alternate, and its function, add special instructions, and download the net's ICS-205 radio plan. Repeater tones and offsets entered on a frequency also show on the net's frequency list.

## Improvements

* **Chat: See who reacted** — Hover over a reaction on a chat message to see the callsigns of everyone who chose it, or press and hold on a phone.
* **Net View: Every download in the Reports menu** — The Paperwork button is now separate Net script, Announcements and Net notes PDFs in the Reports menu, ready before the net starts. Each carries the net's logo, larger text, and the address to get the latest copy. The menu lists what helps run the net first, then the ICS forms, then the net report and spreadsheet.
* **Tabs: Easier to reach every tab** — When a row of tabs is wider than the window, arrows at each end move it along, and you can drag it or turn the mouse wheel over it to bring hidden tabs into view.

## Bug Fixes

* **PDFs: No more lines cut in half** — A page break in an exported PDF now falls between lines of text instead of through one, so a long script or set of announcements reads cleanly from page to page.

---

# November 14, 2026

## Improvements

* **Net forms: Easier to work through** — Everyday settings, now including Traffic Handling, stay at the top of Basic Info, and the Community, ARES and SKYWARN options fold into sections that open by themselves when one of their options is on. The communication plan lists frequencies 25 at a time and keeps your checks when you change pages.

## Bug Fixes

* **Profile: Traffic reminders have their own switch** — You can now stop traffic reminder emails under Notifications without turning off every email.

---

# November 13, 2026

## Improvements

* **Schedules: Told before you start** — When your account can't create a schedule yet, clicking **+** now says why straight away and offers **Request early access**, instead of after you've filled in the whole form.
* **Admin: Request emails open on the right row** — The button in an early access request now opens the Users tab showing only that person, a frequency request opens on that frequency, and a failed sign-in alert opens that account's activity, so there's nothing to search for.

---

# November 12, 2026

## Bug Fixes

* **Schedule: Emptied fields stay empty** — Clearing the default topic, poll question, info or stream link, or announcements in Edit Schedule left the old text in place after saving. Emptying a field now clears it.

---

# November 8, 2026

## Improvements

* **Net View: Subscribe when a net closes** — When a net you're watching closes, the notice now offers to subscribe you to its schedule, so you get an email when it next starts. If you aren't signed in, it takes you to sign in and brings you back to subscribe.
* **Net View: Set this net's topic from Topics** — Topics now shows the net's current topic of the week, and net control can change it there. On a phone, the dialog's buttons sit below its title. [Learn more](/docs/operators/chat-and-polls/#prior-topics)
* **Check-in: New check-ins flash** — Every new check-in now flashes its row gold when it arrives, including ones net control types in, so you can see where it landed. [Learn more](/docs/net-control/logging-check-ins/#spotting-new-check-ins)

## Bug Fixes

* **Net View: Last week's topic carried forward** — Save to Schedule copied that night's topic of the week onto the schedule, so the next net started with last week's question. It now saves the topic to that net only. [Learn more](/docs/net-managers/creating-a-net/#saving)

---

# November 7, 2026

## New Features

* **Schedule: A page for every schedule** — Each schedule now has its own page with its frequencies, staff, upcoming dates, the net on the air and its past nets. Clubs can link to it from their website, and its live net link opens the running net.

---

# November 1, 2026

## Improvements

* **Net and Schedule: Reuse a logo** — When you edit a net or schedule, Choose Existing lets you pick a logo already on the site, without finding the original image and uploading it again. When you replace a logo, you can update your other nets and schedules that still show the old one in the same step.

* **Net View: Off-net on ICS-309 nets only** — The Off-net button now shows only on nets that keep an ICS-309, the one place its entries go, so club and social nets no longer carry an ARES tool they don't use.

## Bug Fixes

* **Net and Schedule: Past nets keep their logo** — Removing or replacing a schedule's logo no longer removes or changes the logo on nets the schedule has already run.

# October 31, 2026

## New Features

* **ICS-214: Activity log from the net** — Net control can now open an ICS-214 for a closed net, already filled in with everyone who took part and when each station came on the air from a site, moved, went mobile, added or lost a channel, and passed traffic. Add what happened off the air, hide what doesn't belong, then download the form.

## Improvements

* **Net View: One row per station per site** — Each station now gets one row for each site it works from, with a chip for every channel you've reached it on. Rechecks are still logged with their times; open the row to see them, and mark a channel offline if a station loses it.
* **Check-in: Stations from a paper log** — When finishing a held log, you can enter the time a station checked in, or mark it as not recorded, so late entries land in the right place on the ICS-309.
* **Net View: One Reports button** — A closed net's report, ICS-309, ICS-214 and check-in spreadsheet are now in one Reports menu, so the toolbar has room for everything else.
* **Station Coverage: Room to read it** — Station Coverage and the map now open in their own window instead of squeezed beside chat. Station Coverage can fill the screen and be saved as a PDF like the map. Its tables keep their headings and first column in view as you scroll, and every button stays put when a panel is floating or in its own browser window.

## Bug Fixes

* **Coverage: Check-ins count as two-way contact** — A station net control checks in on a channel now counts as two-way contact between the two sites, and reports stay with the site a station was at when they were made, so the coverage summary no longer shows one-way links you'd already worked both ways.
* **ICS-309: In-person check-ins** — Stations checked in In person are no longer listed on the ICS-309, which is a log of radio traffic; they still show in the net's check-in list and count as taking part.

---

# October 30, 2026

## New Features

* **Help: Training** — Help now has a Training page that lists upcoming training sessions, with where to go or how to join online, and links to the training materials and the ECTLogger YouTube channel. A week before a session, a purple banner on the main pages announces it, with a button for the details. The videos and slide decks are still being made, and they'll appear there as they're ready.

## Improvements

* **Help: A walkthrough for your role** — Start Walkthrough now asks whether you check into nets or run them, shows the current screens, and links each step to its page in the user guide. A brand-new account starts with checking into nets, then can go on to running one.
* **Schedule: Favorites first, then scheduled and ad-hoc nets** — In the card and list views, schedules you've starred are listed first under Favorites. The rest are listed under Scheduled nets for ones that run at a regular time and Ad-hoc nets for on-demand ones, as the calendar already does.
* **Schedule: Your stars follow you** — Schedules you star are now saved to your account, so they're at the top on every phone and computer you sign in on. Stars you'd already set in a browser are kept.

## Bug Fixes

* **Profile: Menu shortcuts** — Notifications and Personal Stats in your account menu now open those tabs. Since late August they opened Security and Notifications instead.

---

# October 29, 2026

## New Features

* **Check-in: In person** — Check in staff who are on site without a radio, such as at the EOC or a shelter during an exercise or incident. Their row reads In person with no frequency, so net control knows not to call them on the air. In Bulk add, end the line with :ip.

## Improvements

* **Check-in: Fix a station's frequency** — On a net with more than one frequency, net control can now change which frequency a station checked in on, and which others it can be reached on, by editing its row. Handy when nobody picked a frequency at check-in.
* **Reminders: Who's NCS** — The 1-hour reminder for a net you subscribe to now names the NCS on duty, as the staff reminder already did, and so does the email saying a net has started. A schedule with no rotation and no staff list names its manager when nobody has taken NCS yet.

## Bug Fixes

* **Check-in: Fix your own check-in** — Forgot something when you checked in? Click the pencil on your row, or Edit check-in on the toolbar, to fix it yourself instead of asking net control. Your topic of the week answer is changed there too. The check-in form also now shows the net's own fields, such as an FLDIGI checkbox, with labels on its checkboxes so they're harder to miss.
* **Reports: All of your net's fields** — Some fields were missing from the net report, the CSV export and the closing email. They now include every field your net has turned on and filled in, such as Feedback and FLDIGI. Feedback also now has a box to fill in when you check in.
* **Closing email: Room for the check-in list** — On a net with one frequency, the closing email lists it once in the summary instead of on every row, so the check-in table fits better on a phone.
* **Reminders: Talkgroups listed correctly** — The 1-hour subscriber reminder showed a DMR talkgroup's number where its name belonged, and the other way round. It now matches the other reminders.

---

# October 28, 2026

## Bug Fixes

* **Reports: NCS credit goes to whoever ran the net** — An NCS assigned ahead of time who never checked in or logged anyone is no longer credited on the net's card, report, ICS-309, closing email or the schedule's NCS leaderboard. If that leaves a net with no NCS, closing it asks who ran it. Past nets are corrected too.
* **Check-in: Checking yourself in does what the button says** — Checking in, especially as NCS from the lobby, could list you twice until the page refreshed, and deleting one copy removed both. You now appear once, and if you were assigned NCS ahead of time, Check In as Participant now steps you down instead of leaving you as NCS.

---

# October 27, 2026

## New Features

* **Profile: Backup email addresses** — You can add up to three more email addresses from Profile → Security and sign in with any of them, so losing one mailbox doesn't lock you out. Each is confirmed by a link sent to it, and every address on your account is told about any change.
* **Admin: Merge accounts** — When someone signs up again with a different address, an admin can merge the new account into their original one, and a Possible duplicates filter finds them. All their check-ins and roles move over, and the new address signs them in to the original account.

## Improvements

* **Net View: Clearer choices when closing a net** — The Close Net window puts its choices on one line, colored by what they do: green sends the log now, and orange closes the net and leaves the log for you to finish.

## Bug Fixes

* **Profile: A clear message when your callsign already has an account** — If you sign in with a new email address and your callsign already belongs to your original account, the profile now says so and tells you how to get back in, instead of only saying it's in use. Administrators are told so they can help.
* **Net View: Closing a net responds right away** — Close and send the log now closes the window immediately and sends the log email in the background, instead of sitting on screen until every copy is sent. If another operator closes the net while you have the window open, it closes and tells you, instead of refusing your clicks without a word.
* **Check-in: Locations stick for stations with an account** — When a station's profile has no location, the check-in form now fills in the town net control entered last time, as it already does for stations without an account.
* **Net Settings: Clearer ICS-309 switch** — The ICS-309 switch on a net or schedule now says that anyone who chose ICS-309 in their own profile still gets the closing log in that format with the switch off.

---

# October 24, 2026

## New Features

* **Closing: Finish the log before it goes out** — Close net can now hold the closing email while you add offline logs, accept off-net entries and fix check-ins. Stations can't check in and chat closes as soon as you close, the report and statistics are marked as a draft copy, and the net can't be archived until you send the log. The net's managers get a daily reminder until it's sent. [Learn more](/docs/net-control/closing-the-net/#finishing-the-log-later)

## Improvements

* **Coverage: Easier coverage entry** — The "Who can … hear?" grid lists each station once per site, even after it rechecks on another frequency, and the Station column stays in view while you scroll across frequencies. On a big drill, Find a station and Show frequencies narrow the grid to the station or frequency you're recording. [Learn more](/docs/net-control/station-coverage/#record-a-stations-report)
* **Off-net log: Log any frequency, and find entries fast** — The Channel box no longer looks like a pick-list, so a contact on another county's repeater gets its own frequency instead of one of the net's. Find an entry searches the log by station, channel or what happened. [Learn more](/docs/net-control/off-net-log/#adding-an-entry)
* **Net View: Clearer station counts** — Checked Out now sits beside Checked In, so the two add up to every station that took part. On a net with sites, a new label shows how many sites have a station on the air; point at it to see which. [Learn more](/docs/net-control/logging-check-ins/#rechecks)
* **Net View: Release a frequency** — Click your claimed frequency, or the net's active one, again to release it, so a net manager or coordinator can go back to seeing every check-in. [Learn more](/docs/net-control/frequencies-and-multi-ncs/#frequency-chips)
* **Reports: A clearer order** — Sites and coverage now follow the map, ahead of the check-in log, and the ICS-309 and the Activity Log (formerly System Log) come last. [Learn more](/docs/net-managers/reports-and-exports/#the-net-report-page)

## Bug Fixes

* **Check-in: Power is saved** — Power typed when checking a station in wasn't being saved, so the Power column stayed empty unless someone edited each check-in afterwards. It's saved now. Bulk add also has a Power column now, and Relayed By entered there goes to the Relayed By column. [Learn more](/docs/reference/speed-entry-syntax/)
* **Check-in list: Row buttons line up** — The buttons at the end of each row stay in the same place on every row, and a checked-out station's row is one color all the way across.

---

# October 23, 2026

## New Features

* **Net View: Participants-only nets** — A net can now be marked Participants only, for the stations taking part in an event or incident such as a drill's deployed teams. It shows a red label beside its status, and the check-in form asks anyone else to listen without checking in, while self check-in can stay open for volunteers. If someone checks in anyway, net control can remove and block them: their check-ins come off the net, their chat is muted, and they can't check back in. [Learn more](/docs/net-control/logging-check-ins/#removing-and-blocking-a-station)
* **Security: Activity log for admins** — Admins can now see who deleted a net, changed a role, or changed an account, with the date, the internet address and its approximate location. Open it from Admin > Activity, or from "Show activity" on any person in the Users list, to answer "who did this?" in seconds. [Learn more](/docs/admins/activity-log/)
* **Security: Sign-in and moderation alerts** — When someone types several wrong passwords for your account, or one wrong two-factor code, you and the admins get an email listing each attempt and where it came from, so a break-in attempt doesn't go unnoticed. Admins are also told when several different people have muted the same station in chat, without naming who muted it. Both are set on Admin > Security. [Learn more](/docs/admins/security-and-mfa/#security-alerts)
* **Security: Change your sign-in email** — You can now change the address you sign in with from Profile > Security, confirmed by a link sent to the new address, so losing a mailbox or getting a new callsign no longer means asking an admin. Your old address is told about the change, and it can no longer sign you in. [Learn more](/docs/operators/signing-in/#change-your-sign-in-email)

## Improvements

* **Net View: Net Info shows the whole net** — Net Info now opens a card with the net's logo, description, schedule, frequencies, manager and staff, and links to its website and reports, and it stays available once the lobby opens or the net starts. [Learn more](/docs/operators/finding-a-net/#learning-about-a-net)
* **Edit Net: Show only the selected frequencies** — A Selected only switch above the frequency list hides the frequencies the net doesn't use. [Learn more](/docs/net-managers/creating-a-net/#communication-plan)
* **Check-in: Relayed By only where you use it** — Relayed By is now a check-in field that each net or schedule turns on, and it's off by default, so nets that never use relays get the room back on the check-in row. On a net with it off, the box appears by itself as soon as a station is set to Relay. [Learn more](/docs/reference/check-in-fields/)
* **Sites: EOC is its own site type** — A net's sites can now be marked Emergency Operations Center (EOC), separate from Official office, so an ARES net can show its EOCs apart from agency offices, shelters and PODs. [Learn more](/docs/net-managers/sites/)
* **Check-in: Sites on any net** — Any net can now have a list of sites, such as shelters, aid stations and checkpoints, without turning on coverage logging. Each check-in gets a Site box next to Location with those sites plus Home, and the net shows a board of who is at each site, at home, or mobile. Logging someone at a site doesn't change the usual town that fills in for them on your other nets. [Learn more](/docs/net-managers/sites/)
* **Check-in: Moving stations check out automatically** — When a station checks in again from a different place, their earlier check-in is checked out for them. Before, NCS had to check them out by hand before the new check-in would go through. [Learn more](/docs/net-control/stations-at-sites/#when-a-station-moves)
* **Net View: More room in the check-in row** — The fields in the row where NCS and Loggers enter new check-ins sit closer together and the decorative + is gone, so the boxes are wider and you can see what you're typing.

## Bug Fixes

* **Net View: Action buttons cover the whole check-in** — On a net with several frequencies, a check-in's action buttons and its colour now cover its frequency line too, instead of stopping halfway down the check-in.
* **Check-in: Renamed fields show their new name** — When an admin renames a check-in field, such as Power to Power (W), the check-in row, the check-in list, the check-in form and the closing email now use the new name. Before, they kept the old one.
* **Schedules: Merging and deleting schedules** — A schedule's co-managers can now merge and delete it as the schedule's manager can, and when a merge can't go ahead, the message says which nets are in the way. [Learn more](/docs/net-managers/recurring-schedules/#merging-schedules)

---

# October 22, 2026

## Improvements

* **Net View: Off-net log** — Stations and net control can now add off-net activity to the net's ICS-309, such as a check-in on another net or a Winlink message sent to another county. [Learn more](/docs/net-control/off-net-log/)
* **Frequencies: Fix your own mistakes** — When you add a frequency or talkgroup on the Create Net or schedule form, you can now edit or delete it yourself if you got something wrong, such as the mode. This works until another net or schedule uses it or a station checks in on it. For any frequency you can't change, the same buttons send your change to the admins by email. [Learn more](/docs/admins/frequencies/#editing-and-deleting)
* **Changelog: Learn more links** — Items in What's New and the daily email now link to the help page for the feature.

## Bug Fixes

* **Edit Net: Open lobby on a net with no start time** — A net's Edit page hid the Enable lobby switch when the net had no start time, so a one-time net saved without one could never offer Open lobby. The switch is there now, as on the schedule form. [Learn more](/docs/net-managers/lobby-and-auto-close/)
* **Edit Net: Schedule staff shown** — The Net Staff tab listed only who holds NCS, so a net from a schedule looked as if it had no staff. It now lists the schedule's staff too. [Learn more](/docs/net-managers/creating-a-net/)
* **Edit Net: Save to Schedule saves this net too** — Save to Schedule changed only the schedule, so the net you were editing kept its old settings. It now saves both. [Learn more](/docs/net-managers/creating-a-net/)

---

# October 21, 2026

## New Features

* **Coverage: Drills by site** — For exercises such as the SET, list a net's shelters, offices, repeaters and nodes, and star the primary offices. Stations pick their site at check-in. Coverage then shows whether each site reached each primary office, which repeaters and nodes it got into, and the counties and outside stations it reached. The net report and closing email include the same summary. [Learn more](/docs/net-managers/coverage-drills/)
* **Drills: Exercise plan** — Write a drill's scenario, objectives and schedule on the net, with prepared ICS-213s assigned to the sites that send them. Print the plan and a packet for each site, mark messages sent and received during the drill, and rate each objective afterward. [Learn more](/docs/net-managers/drill-plans/)
* **Coverage: Import sites from a spreadsheet** — Load an EMA's shelter or distribution point list from Excel or CSV. Match its columns to name, address, town, coordinates and notes, and choose the type for the whole list. Mark the sites your teams will staff; the rest of the list, and every site's address, contacts and capacity, are shown only to net staff. [Learn more](/docs/net-managers/sites/#import-an-emergency-management-agencys-site-list)

## Improvements

* **Coverage: Limit reports to simplex** — A net or schedule can untick its repeaters and talkgroups under Coverage reports, so "Who can hear" only asks about simplex frequencies. [Learn more](/docs/net-managers/coverage-drills/#leave-repeaters-and-talkgroups-out-of-the-reports)
* **Traffic: ICS-213s for exercises** — Print a pad of blank ICS-213s with the incident name filled in. Printed drill traffic now reads THIS IS AN EXERCISE at the top and bottom. [Learn more](/docs/net-control/handling-traffic/#drill-traffic-is-marked-as-an-exercise)

## Bug Fixes

* **Mobile: One asterisk on required check-in fields** — On a phone, the New Check-in form showed two asterisks beside each required field, such as "Callsign * *". It now shows one.

---

# October 20, 2026

## Improvements

* **Coverage: Select all stations** — The "who can hear" dialog now has an All stations checkbox (one per frequency on multi-frequency nets), so when a station reports hearing everyone but a few, you tick everyone and untick the ones they missed. [Learn more](/docs/operators/reporting-what-you-hear/#record-what-you-can-hear)

## Bug Fixes

* **Profile: Coverage map includes reports logged for you** — Your Coverage tab only counted reports you entered yourself, so a station whose reception Net Control or a Logger logged never saw it on their map. Those reports now appear there too.
* **Coverage: The ear button only shows when it will save** — Schedule staff who hadn't taken a role on a net saw the "who can this station hear?" button on every station's row, and saving it failed. It now shows for Net Control, the Logger, a Relay, and the net's manager, and staff take NCS or Logger first, the same as for the net's other controls.

---

# October 19, 2026

## New Features

* **Schedules: Build your team before everyone signs up** — Add net control operators to your staff and NCS rotation by callsign before they have an account, and optionally email them an invitation to sign up. Swaps and the fifth week work for them too. When they're on duty, the net card, report and ICS-309 credit them as NCS, and a Logger can mark any station without an account as NCS. An invited operator takes over their spot as soon as they sign in with that address; for anyone else, you confirm it's them with one click. [Learn more](/docs/net-managers/net-staff-and-rotation/#operators-who-havent-signed-up-yet)

## Improvements

* **Schedules Simplified: One place to manage your staff** — An opened net’s Staff button and Edit Net now just show who’s running that net. Open the net's schedule template to edit its staff and rotation, so a change clearly applies to the schedule. A swap on the schedule now also updates a net that’s already been created for that night. [Learn more](/docs/net-managers/net-staff-and-rotation/#from-a-net)

## Bug Fixes

* **Profile: Your name, not your email** — New accounts no longer start out with their email address filled in as their name, and anyone whose account did will be asked for their name the next time they sign in.
* **Schedules: Rotation changes reach tonight's net** — Removing someone from the rotation now takes them off a net that was already created for their turn, and Edit Net shows the net's real manager.

---

# October 18, 2026

## Bug Fixes

* **Net View: Floating windows on phones** — The close, minimize and other title-bar buttons on floating windows now respond to a tap, and the Script, Announcements and Net Notes windows now open sized to your screen and stay visible when you rotate your phone.
* **Check-in: Fixing a misspelled callsign** — When you correct a callsign, the check-in now connects to that station's account, so you can make them NCS or Logger.
* **Schedules: Running your own nets** — If someone on your staff creates a net from your schedule, you can still run and manage it.

---

# October 15, 2026

## Improvements

* **Net View: Print the script, announcements, or notes** — The Script, Announcements, and Notes panels each have a PDF button next to the pencil. The Paperwork button now includes the schedule's announcements too, and opening a panel in a new window gives you the full panel there, including editing and printing. [Learn more](/docs/net-managers/scripts-and-announcements/#the-printable-version)

## Bug Fixes

* **Net View: Script edits stay put** — Editing the script from its panel during a net now keeps the change on that net after a reload, and a script opened in a new window shows its section headings again.
* **Schedule: Net staff list** — The public net staff list now shows only call signs and first names.
* **Reports: Complete map images** — The map image from Export PNG no longer has grey patches where parts of the map hadn't finished loading on slower connections.

---

# October 13, 2026

## New Features

* **Schedule: Share a subscribe link** — Net managers can now copy a link from Staff > Subscribers and post it anywhere. Anyone who opens it sees the net and can subscribe to its notifications, signing in first if they need to. [Learn more](/docs/net-managers/net-staff-and-rotation/#inviting-people-to-subscribe)

---

# October 4, 2026

## Improvements

* **Check-in: Your town instead of a grid square** — With location awareness on, your check-in now fills in your town (like Waterboro, ME) instead of a grid square, and so does net control's callsign lookup, so they can read your location on the air. Hover over or tap the location in the check-in list to see the grid square, and the menu bar shows your town beside it. [Learn more](/docs/operators/location-and-the-map/#auto-filling-it-instead-of-typing-it)

* **Check-in: See who has a hand up** — A raised hand now shows beside the station's callsign for everyone in the net, on phones too. [Learn more](/docs/operators/status-and-checking-out/)

* **Reports: Dark mode stays dark, PDFs print on Letter paper** — Net reports and schedule statistics now follow your dark or light setting on screen instead of switching to a bright white page. Export PDF still prints in light colors, now on US Letter pages that come out the same from a phone or a computer. [Learn more](/docs/net-managers/reports-and-exports/)

## Bug Fixes

* **Schedules: Nets show up a day ahead again** — Some recurring schedules only created their next net an hour before it started, and "open the lobby before the net" never opened the lobby. Both now happen on time.

* **Net View: See everyone's topic answers** — After a net ends, the Topic of the Week answers under the check-in list now show everyone's answer. Poll results are fixed the same way.

* **Schedule Statistics: Readable column headings in dark mode** — On a phone in dark mode, the column headings in a schedule's leaderboards and net history were black on black. They now read clearly.

* **Reports: Percentages show in PDFs** — The participation percentages on a schedule report's leaderboard came out as blank colored pills in the PDF. They now print.

* **Check-in: No empty column on phones** — On a phone, your own row in the check-in list could show an empty Actions column. It's gone; your hand, step away, and "I hear" buttons are in the toolbar.

* **Statistics: Page headers fit on phones** — On a phone, the top of the net report and a net's statistics page crammed the net name and the export buttons into one row, squeezing the name and pushing the buttons off the edge of the page. The name now uses the full width, with the buttons on their own row underneath.

---

# October 1, 2026

## Improvements

* **Statistics: Clearer time periods and top operators** — The top cards are now labeled as all-time totals, and the period you pick heads the rest of the page: a summary of nets, check-ins, operators, new operators, average check-ins per net and traffic handled above the charts, a new Traffic chart, and a Most-Active Operators list beside the most-attended nets, where clicking a callsign opens that operator's profile.

## Bug Fixes

* **Statistics: Total Nets counts only nets that ran** — Cancelled nets and nets still waiting to start were included in the total, so it read higher than the number of nets held.

---

# September 30, 2026

## New Features

* **Schedules: Request early access** — If you can't create a schedule yet, the message now lets you ask the administrators for early access, with an optional note, and you get an email when it is granted. [Learn more](/docs/net-managers/recurring-schedules/#a-brand-new-account-may-have-to-wait)

## Improvements

* **Admin: Early access and profiles from the user list** — You can grant or revoke early schedule access for any user at any time, not only while their account is new, and click a callsign to see their profile and nets attended before deciding. [Learn more](/docs/admins/users-and-roles/#early-access-to-schedule-creation)

## Bug Fixes

* **Schedules: Earlier check-ins count toward creating a schedule** — Nets you were checked into before you registered, or under another of your callsigns, now count toward the net requirement, matching what your profile shows.

---

# September 28, 2026

## New Features

* **Schedule: Calendar view** — The Schedule page can now show a month calendar with every net on its day, who is on NCS, check-in counts for past nets, and cancelled nets struck through. Click any net for that date's details and the schedule's usual card. Nets with no regular schedule are listed below the calendar, and on a phone the month is listed day by day. [Learn more](/docs/operators/finding-a-net/#seeing-the-month-on-a-calendar)

* **Admin: Encrypted backups** — Administrators can now schedule encrypted backups of the database and uploaded images from the Admin panel, send copies to another server or cloud storage, and see whether recent backups succeeded. [Learn more](/docs/admins/backups/)

## Improvements

* **Admin: See and lock every profile field** — The Edit User dialog now shows a station's location, spotter number, other callsigns and website, and any of them can be locked so a corrected value stays corrected.

## Bug Fixes

* **RSS: Cancelled nets left out of the feed** — A net cancelled through the NCS rotation, rather than from its own card, no longer shows up in the schedule RSS feed as if it were still on.

* **Check-in: A bad profile value no longer blocks the net** — If a station's profile held something the check-in form rejects in a field the net doesn't show, the form refused to save that station and every one after it until the field was turned on and cleared. The form now only uses the fields your net shows, and profiles are checked for this when they're saved, so a bad value can't get in to begin with.

---

# September 27, 2026

## Branding

* **Branding: A refreshed logo for ECTLogger** — The logo has a fresh radar-sweep design showing the contacts we're tracking, and an antenna that looks more like an HF tower. Light and dark versions follow your light/dark mode setting.

## New Features

* **Schedules: Follow a net from its card** — Net cards on the dashboard now have their own Subscribe button, to sign up for a net's emails from wherever it is listed. When a net's schedule has standing announcements, its card on the dashboard and on the Schedule page shows an Announcements link, to catch up on club news without joining the net and save a copy as a PDF. [Learn more](/docs/operators/finding-a-net/#getting-emails-about-a-net)

## Improvements

* **Nets: Open the lobby or start the net** — Nets that haven't started now have an Open lobby button next to Start net (Lobby on dashboard cards), to open the lobby early for stations to gather. Start net always starts the net, even ahead of its scheduled time. Before, one button did either, depending on the clock. [Learn more](/docs/net-managers/lobby-and-auto-close/#open-lobby-or-start-net)

* **Sign In: One click for a new link** — Opening a sign-in link that's more than 30 days old now tells you it has expired and offers a Send me a new link button that emails a fresh link to the same address, without typing your email again. [Learn more](/docs/operators/signing-in/)

* **Check-ins: Open a profile from the avatar** — Net Control and Loggers can now click a station's avatar in the check-in list to see their profile. Clicking the callsign still opens the row for editing. [Learn more](/docs/net-control/logging-check-ins/)

## Bug Fixes

* **Schedules: Nets follow their schedule** — Nets ECTLogger creates on its own now keep every schedule setting, including "Keep chat open after net", which they used to lose. On Edit Net, the Announcements tab now shows the schedule's announcements for you to update, with this net's own notes in a separate box below, and Save to Schedule no longer erases the schedule's announcements and now carries the chat and check-in settings too.

---

# September 26, 2026

## Improvements

* **Reports: Your net comes first** — Reports now lead with your net instead of ECTLogger. PDFs open with the net's logo, name, and date in colors matched to the logo, and every page is numbered and labeled, so a separated page still says which report it belongs to. Export PNG images carry the same header, waste less space, and fit a Facebook, Instagram, or X feed without cropping, with the graphs and every station that checked in on one summary image. Export PDF and Export PNG on a net's statistics page now give you the same report and images. [Learn more](/docs/net-managers/reports-and-exports/)

## Bug Fixes

* **Schedule Statistics: Long lists print in full** — The schedule report PDF used to cut the check-in leaderboard and the net history off after the first rows; every row now makes it into the PDF.

---

# September 25, 2026

## New Features

* **Frequencies: JS8Call, Packet, and Data modes** — Frequencies can now be marked JS8Call, Packet, or Data (for FLDIGI and other digital modes), so a digital net's frequency list shows how to reach it. [Learn more](/docs/admins/frequencies/)

## Bug Fixes

* **Reports: CSV export follows the same rule as the other reports** — The Export button now works for anyone who can open a net's report and ICS-309. Before, it was limited to the net's staff, so it was the only way of getting a net's log that didn't follow the same rule as the others.
* **Net View: Net managers can delete a practice or demo net** — Before, only an admin could delete a closed net. That left a net set up to try the app or show it to someone stuck with its practice check-ins counting toward operators' statistics. Its manager can now delete it, and the confirmation makes clear that deleting is permanent.
* **Net View: Buttons that match what you can do** — The net toolbar and the net cards on the dashboard now show Close net, Import, Edit, Go live, Archive, Cancel, and Delete only to people who are allowed to use them, so schedule staff no longer see buttons that fail when clicked, a Logger can find the Close net button, and stepping down as NCS hands those controls back.
* **Frequencies: Shared frequencies are protected** — Only an admin can now change or remove a frequency, and never while a net, a schedule, or a logged check-in still uses it, so nobody can accidentally edit or delete a repeater that another club's nets depend on. You can still add new frequencies and pick them for your nets as before.
* **Frequencies: Every mode can be saved** — NXDN, M17, VARA, Winlink, and Other can now be saved, and the net and schedule forms offer the same full list of modes as the admin screen, including AM and CW.

# September 24, 2026

## Bug Fixes

* **Mobile: Tidier form buttons on phones** — The buttons at the bottom of the net and schedule forms now sit in two neat rows on a phone, Cancel, Previous, and Next side by side with Save full width underneath, instead of running off the edge or sliding under the round info button, so every button is always reachable.

---

# September 23, 2026

## Bug Fixes

* **Net Report: Better-looking exports** — Exported check-in logs (PNG and PDF) now keep every status badge in the color you see on screen, including the purple Listening Only badge, which used to come out blank. PNG images also carry a small footer crediting ECTLogger with the site's address, so anyone who sees your post on Facebook knows where it came from.

---

# September 22, 2026

## New Features

* **Admin: Fix a user's name, callsign, or login email** — Admins can now correct these directly from the Users tab. If someone loses access to the email they signed up with, an admin can move their account to a new address and they're back in, no lost check-in history required. [Learn more](/docs/admins/users-and-roles/)

---

# September 21, 2026

## New Features

* **Check-in: Spam has no place in your official log** — A check-in field that looks like a link or email address (Location, Notes, and similar fields) is now rejected outright, and a station net control mutes for spam no longer appears in the ICS-309 Communications Log. These are official forms your group hands to the served agencies you support, so spam never belongs in them. [Learn more](/docs/admins/custom-fields/#spam-guard)

---

# September 20, 2026

## Bug Fixes

* **Check-in: Maps fixed for dark mode** — Viewing or downloading a check-in location map while using dark mode could show it covered by an "API key required" watermark instead of your check-ins. Maps now render correctly in dark mode everywhere they appear, including net view, statistics, and downloads.

---

# September 19, 2026

## Bug Fixes

* **Schedule: Rotation members can start their own net** — Everywhere else in ECTLogger, being in a schedule's NCS rotation and being on its Authorized Net Staff list grant the same access. Start was the exception and checked the staff list alone, so an operator in the rotation who had never also been added to the staff list could not start the net on the week the rotation said was theirs. Either membership now starts it.
* **Net Control: The Roles button only appears when you can use it** — Net staff saw Roles on a net from their schedule before holding any role on that occurrence, and every action in the dialog it opened was then refused with a generic error. The button now appears only once you hold an active NCS or logger role there, which is what assigning roles requires.
* **Net Staff: The "Create schedule" button now says what it does** — It copies this net's NCS operators into the staff list of the schedule the net came from, and only ever appears on a net that already has one, but the label read as the way to turn a one-off net into a recurring one. It now reads "Copy NCS to schedule".
* **Admin: On-screen descriptions corrected** — The maintenance banner settings said the banner re-checks every 60 seconds when it checks every 10, the branding settings listed where your logo appears and left out the printed net report, the co-manager tooltip on a schedule's staff list described an older rule about who can run nets, and the Muted Stations dialog said only net control and logger can mute a station for everyone when the net's owner and admins can too.
* **Traffic: Net control and logger can open the Traffic panel again** — On a net with traffic handling turned on, the panel only ever filled in for the net's owner and for admins. Anyone else running the net, including its own NCS and logger, was told they were not authorized to view it, so the one view of everything filed on the net was unavailable to the people working it. It now opens for every operator holding an active NCS or logger role on that net, as it was always meant to.
* **Net Control: Closing a net works when you hold two roles** — If you opened the lobby as logger and then took net control, you held both roles on that net and Close net returned a server error instead of closing it. Closing now works no matter how many roles you hold.
* **Email: Relay operators get their copy of the closing log** — The closing log email was meant to reach everyone who worked the net, but an operator who worked it as Relay was never on the list and had to subscribe to the schedule to get one. They now receive it the same as NCS and logger do.

## Improvements

* **Help: Rebuilt help site** — The user guide was one long page trying to serve newcomers, net control, net managers and administrators all at once, illustrated with screenshots of a version of the app that no longer looks like this. It is now a proper site at ectlogger.us/docs, organized by what you are doing: getting started, taking part in a net, running one, managing a net or a schedule, and administering an instance. Every screenshot is current, the controls you need to click are circled in red, the whole site reads properly on a phone, and there is a search box. Signing in has a page of its own, covering the password fallback for the night email is down and two-factor authentication. The Help menu now also takes you straight to a Known Issues page listing the problems we already know about and how to work around them. [Learn more](/docs/)

---

# September 18, 2026

## Bug Fixes

* **Net Control: Authorized net staff can take net control again** — On a schedule with no NCS rotation set up, an automatically created net opened with nobody assigned as net control, and the operators on the schedule's Authorized Net Staff list had no way to take it — an admin had to step in, even though the staff list says those operators can run nets. Anyone on that list can now check themselves in as NCS or Logger and get the role immediately, the same as a rotation member always could.
* **Net Report: Maps agree with each other** — A net's report map left out stations that had checked out before the net closed, so it disagreed with the same net's statistics page about how many stations were on the air, and the two pages colored their pins differently on top of that. Both maps now plot everyone who participated, in the same colors as the live map during the net (including net control, logger and relay), each with a legend listing the pins on it. The statistics map also no longer stops plotting after the tenth street address.

---

# September 17, 2026

## New Features

* **Statistics: Time window and most-attended nets** — Switch the whole statistics page between a week, month, six months, year, or all time, and see which nets draw the biggest turnout in that window on a new leaderboard.
* **Net View: Combined script and notes PDF** — Download the net script and net notes together as one printable PDF from the toolbar, so an NCS running the net from paper doesn't need to print two separate documents. [Learn more](/docs/net-managers/scripts-and-announcements/#the-printable-version)

## Bug Fixes

* **Schedule: Promote to Co-Manager from Edit Schedule** — The Edit Schedule page's Net Staff tab could add operators to a schedule's authorized staff list, but had no way to make one a Co-Manager. The star icon that already existed in the separate Net Staff popup is now on this page too.

---

# September 15, 2026

## New Features

* **Net Settings: Close automatically after inactivity** — Turn on an optional timeout (1-4 hours) so a net with no new check-ins, rechecks, or chat closes itself, instead of sitting open for hours after net control forgets to close it. Off by default, so a long SKYWARN or ARES activation with quiet stretches is never closed out from under you. Set a default for a whole schedule from Create/Edit Schedule, or turn it on for a single net from that net's own settings. Anyone viewing the net gets a dismissible warning with a live countdown once it's within 15 minutes of closing, so there's a last chance to act. [Learn more](/docs/net-managers/lobby-and-auto-close/#auto-close-on-inactivity)

## Bug Fixes

* **Logos: Transparent PNGs stay transparent** — Uploading a net or schedule logo with a transparent background came back as a JPEG with a solid black background instead. PNG and WebP logo uploads now keep their original format and transparency; only a JPEG upload is flattened to a solid background, since JPEG has no transparency to keep.

---

# September 14, 2026

## Bug Fixes

* **Net View: NCS sorts above Logger** — The check-in list could show a Logger above the NCS if the Logger happened to check in first. NCS now always sorts to the top of the list, then Logger, then Relay, regardless of check-in order.
* **Login: Case-insensitive email** — Signing in with your email address is no longer case-sensitive, so retyping it with different capitalization always finds your existing account instead of risking a duplicate one.

---

# September 9, 2026

## Bug Fixes

* **Check-in: Self-check-in as NCS/Logger on staff-only nets** — On a net where self check-in is turned off, an eligible co-manager or on-duty rotation member trying to check themselves in as NCS or Logger was blocked outright, with no way to get the role except asking someone who already had it to grant it to them by hand. That self-check-in now goes through when the requester is eligible for the role.

---

# September 8, 2026

## New Features

* **Net View: Edit your topic answer** — Change your Topic of the Week response after checking in, from a new toolbar button, instead of being stuck with what you typed on your way in. [Learn more](/docs/operators/chat-and-polls/#topic-of-the-week-and-the-poll)
* **Logos: Tap to see full size** — Net and club logos on the dashboard, schedule list, and net view were too small to make out. Tap one to see it full size.
* **Chat: Mute a station** — Hide one station's chat messages from your own view of a net, without affecting anyone else's view or the net log, from a control in the message action row. NCS and Logger can shift+click the same control to mute a spammer for everyone in the net's chat instead, without notifying them or touching the net's saved log or export. Manage or undo any mute anytime from the banner above chat. [Learn more](/docs/operators/chat-and-polls/#editing-and-muting)
* **Security: Authenticated nets** — On a net with the new Authenticated Net setting, NCS and Logger can confirm a checked-in station's identity by comparing the code on their authenticator app to the one ECTLogger computes for that account, turning the check-in row's padlock icon from open to locked once confirmed. Participants need an ECT Logger account with two-factor authentication (MFA) set up under Profile → Security for this to work; a station without it shows as unverified. [Learn more](/docs/net-control/authenticated-nets/)
* **Profile: Website or YouTube Channel link** — Add a link to your personal site or YouTube channel in your profile, and it shows up when someone taps your callsign to see who you are. Your callsign there also now links out to your QRZ.com listing. [Learn more](/docs/operators/account-and-profile/)
* **Net View & Chat: Tap any callsign for a profile** — Callsigns are now clickable next to the avatar in chat and the check-in list, and a check-in with no linked account now opens a profile too, showing its check-in history.

## Bug Fixes

* **Check-in: Sneak-in arrival arrow now clears** — The off-screen arrival arrow could get stuck on screen, scroll away from the edge it was supposed to stay pinned to, and didn't respond to clicks. It now disappears once you've seen the new check-in, stays pinned to the table's visible edge while you scroll, and clicking it jumps you straight to the row, pointing up or down toward it. [Learn more](/docs/net-control/logging-check-ins/#spotting-new-check-ins)
* **Profile & Check-in: Name field also catches links** — The warning that flags an email address in the Name field now also catches web links, so a URL doesn't end up shown on the public check-in list either.

---

# September 6, 2026

## New Features

* **Check-in: Sneak-in arrival alert** — When a station checks itself in without NCS or Logger typing it in, its row briefly flashes gold so you notice the new arrival when you're running the net mostly by voice. If it lands below what you're currently viewing, a small arrow fades in at the bottom of the table to point you there. [Learn more](/docs/net-control/logging-check-ins/#spotting-new-check-ins)
* **Net View: Just Listening button** — Mark yourself as monitoring only with one click from the toolbar, instead of typing "just listening" into the Topic of the Week answer or check-in notes. [Learn more](/docs/operators/status-and-checking-out/)
* **Chat: Edit, @mention, and reply** — Fix a typo or a wrong frequency by editing your own message in place (marked "(edited)"), tag a station with @callsign so the message flashes on their screen instead of scrolling past, and quote a message to reply to it, which tags the original sender the same way. [Learn more](/docs/operators/chat-and-polls/)

## Improvements

* **Check-in: Check In as Participant stands out** — The plain participant option in the lobby check-in prompt is now a filled green button instead of a faint outline, and is as easy to spot as the NCS/Logger buttons next to it.
* **Profile & Check-in: Email address warning on Name** — The Name field now warns you if what you typed looks like an email address, so it doesn't end up shown on the public check-in list or a shareable net link.
* **Chat: More reactions** — Added a 🤣 laughing reaction alongside the existing emoji options. [Learn more](/docs/operators/chat-and-polls/#reacting-to-a-message)

## Bug Fixes

* **Check-in: NCS crown no longer follows net ownership** — A net owner who checked in as a plain participant was still shown wearing the NCS crown, and it demoted the real Net Control Station to a secondary crown the whole time they were checked in. Both now depend on who holds the NCS role, not who owns the net.
* **Net View: Poll and Topic results reachable on closed nets** — The Poll Results and Topic of the Week summary below the check-in list could be clipped off the page with no way to scroll to it. The page now scrolls to it.

---

# September 4, 2026

## New Features

* **Net & Schedule: Logo upload** — Add a club or net logo from the net or schedule editor. It shows on net and schedule cards and next to the net name on the check-in page.
* **Check-in: Check in as Logger** — A net's owner (or an active co-manager/rotation member) can now check themselves in as Logger, the same way NCS already worked, so you can open a lobby and start logging while waiting for the scheduled NCS. [Learn more](/docs/net-control/roles-and-stepping-away/#taking-a-role-by-checking-yourself-in)

## Improvements

* **Topic and poll question shown everywhere it's needed** — When a net has a Topic of the Week or Poll question set, it now stays pinned above the chat messages, and the actual question also shows next to the answer field in the check-in dialog, the check-in row, and the check-in table's column headers, so whoever is checking a station in always knows what's being asked. [Learn more](/docs/operators/chat-and-polls/#topic-of-the-week-and-the-poll)

## Bug Fixes

* **Check-in: Staffed roles stay on top** — Net Control, Logger, and Relay now stay pinned to the top of the check-in list no matter when they checked in or if they later step down, and mobile-priority sort no longer pushes a mobile station above them.
* **Net closure email now reaches the net's own staff** — Net Control, Logger, and Relay on a net now get its closure log email even if they never separately subscribed to the schedule, so running a net as staff is enough to get a copy of what you just logged.

---

# September 3, 2026

## Improvements

* **Net Report and Statistics: One-click PNG export** — A new Export PNG button on both pages downloads every section at once, and the images are now shaped for a social post: the graphs stack, the map is 4:3, and the buttons and expand arrows no longer appear in the picture. The graphs image also shows the total check-ins, unique operators, re-checks, and duration numbers alongside the charts. Both pages now label their export buttons the same way. [Learn more](/docs/net-managers/reports-and-exports/#images-for-social-media)

---

# September 2, 2026

## New Features

* **Net Report: Download PNG images** — The check-in graphs, map, and check-in list can each be downloaded as their own PNG image, ready to attach to a social media post. [Learn more](/docs/net-managers/reports-and-exports/#images-for-social-media)

## Bug Fixes

* **Net Roles: Backup NCS no longer piles on** — Checking in as an eligible rotation member or co-manager while someone else was already running the net could give you NCS access too, even though you were there as a participant. Becoming NCS now always requires an explicit choice.
* **Net Report: The right net control operator is credited** — Nets that had more than one person holding net control credited the wrong one everywhere they appeared: the net card, the report, and the ICS-309 export all named whoever was added most recently rather than whoever ran the net, and an operator who had stepped back down to participant was still listed. Each net now credits its actual net control operator, and stepping down removes you from the listing.
* **Net Report: Multi-operator nets list everyone** — Nets run from several positions at once, like a SKYWARN activation with a desk per region, only ever showed one operator's callsign. All of the net's active net control operators are now listed together.
* **Schedule: Staff and rotation switches** — The on/off switch next to each operator in a schedule's NCS Rotation list did nothing when clicked. Toggling it now works, and both the staff and rotation switches show what they control instead of relying on a hover tooltip.

---

# September 1, 2026

## Bug Fixes

* **Check-in: Recheck on a different frequency** — NCS could not log a station that was already checked in again on a different frequency (for example, a repeater check followed by a simplex check) without checking them out first; it was rejected as a duplicate check-in with no way to record it. It's now logged as its own timestamped row under the same station, so the log shows when each frequency was confirmed.

---

# August 30, 2026

## Improvements

* **Net View: Bulk check-in notice** — When someone is using Bulk Add to check in a list of stations, everyone watching the net now sees a heads-up that check-ins may arrive in a burst, instead of it looking like something's wrong. [Learn more](/docs/net-control/speed-entry/#what-everyone-else-sees-while-youre-typing)

## Bug Fixes

* **Net View: Live updates could silently stop** — A dropped connection, or a burst of check-ins from Bulk Add, could stop new check-ins from appearing for people watching a net until they reloaded the page. The page now reliably catches up on its own.
* **Mobile: Chat and Activity Log showing empty** — On phones, the Chat and Activity Log panels could appear open but show no messages or event log, with no way to see them without reloading the page.
* **Topic of the Week: Reliable end to end** — The reminder to set a topic could get missed if a net's lobby opened on its own or was started from the dashboard, so NCS sometimes never saw it; starting or going live now always checks first. Setting the topic live also updates the schedule's topic history right away, and planning one ahead of time in that history now shows up on the net automatically instead of needing to be entered twice.
* **Mobile: What's New dialog** — The footer buttons (downloads, RSS, Subscribe, OK) needed a sideways swipe to reach on narrow phones; they now all fit on one line without scrolling.

---

# August 29, 2026

## New Features

* **Login: Password sign-in and two-factor authentication** — You can now set a password as a backup sign-in method for when magic-link email isn't available. Admin accounts are now required to set up an authenticator app code at sign-in, to help protect the site and its data. [Learn more](/docs/operators/signing-in/)
* **Help: Privacy Policy** — A new Privacy Policy page, linked from the Help menu and the About window, explains what data ECTLogger collects and why. [Learn more](/docs/PRIVACY/)

## Improvements

* **Login: Stronger password requirements** — A password you set now needs at least 12 characters with a mix of uppercase, lowercase, a number, and a symbol, matching industry-standard security practice. [Learn more](/docs/operators/signing-in/#set-a-password)

---

# August 28, 2026

## New Features

* **Help: Feedback becomes a trackable GitHub issue** — Bug reports and feature requests submitted through Submit Feedback are now also opened as public issues on the project's GitHub page (tagged with your callsign, not your email), so you can follow progress on what you reported. [Learn more](/docs/about/getting-help/#report-a-bug-or-ask-for-a-feature)
* **RSS Feeds: Subscribe to schedule and changelog updates** — New RSS icons on the Scheduler page (next to Filters) and in the What's New dialog let you subscribe in any feed reader to see nets scheduled in the next 14 days or new changelog entries. [Learn more](/docs/reference/feeds/)

## Improvements

* **Help menu: Roadmap link** — The Help menu now links straight to the public roadmap.

---

# August 27, 2026

## New Features

* **Dashboard: Cancel a scheduled net** — Cancelling a net that hasn't happened yet now marks it Cancelled instead of deleting it, with an optional reason, so it stays on record in Archived Nets instead of vanishing, won't be recreated by the recurring schedule, and can be restored if plans change. [Learn more](/docs/net-managers/cancelling-and-archiving/#cancelling-a-net-that-hasnt-happened)

---

# August 26, 2026

## New Features

* **Net Script: Highlight important text** — A new highlight button in the script toolbar wraps selected text in a yellow highlight, so instructions NCS operators shouldn't miss stand out. [Learn more](/docs/net-managers/scripts-and-announcements/#the-net-script)

---

# August 25, 2026

## New Features

* **Traffic: Mark traffic as Drill or Demo** — You can now label a piece of traffic as Drill (a full exercise, still logged and reported like real traffic) or Demo (throwaway test data), right when you file it or any time after. Demo traffic is excluded from reminder emails and from ICS-309/Net Report exports and traffic counts, and you (or an admin) can delete it even after it's been logged, so a test strip never sits in your inbox nagging you. [Learn more](/docs/net-control/handling-traffic/#drill-traffic-is-marked-as-an-exercise)

## Bug Fixes

* **Net View: NCS crown shows only for active staff** — The crown icon could appear for someone who had stepped down from the role; it now only shows for staff who currently hold that position.
* **Net View: Announcement links open in new tabs** — Links in the net script, announcements, and notes now open in a new tab, so clicking one keeps you in the net instead of taking you away.
* **Check-in: Station locations saved to history** — Correcting a station's location on an existing check-in now updates that callsign's saved location everywhere, and locations are saved for members with accounts too, so a station's location no longer reverts to an old value the next time they check in.
* **NCS Rotation: Roster changes take effect immediately** — Reordering the rotation, or adding and removing people, now sets the upcoming nets to match the list you just arranged, including a net that had already been created and staffed before you made the fix. Before, the schedule kept working from the old order underneath, so a correction never took hold and had to be patched with a swap on every net from then on. When a roster change does move a net's assigned NCS, both the person coming off and the person going on duty get an email.
* **NCS Rotation: Swaps record the right person** — The operator a swap or cancellation says was originally scheduled is now the operator who had that date, so cancellation notices reach the person who was going to run the net instead of whoever is first on the roster.

---

# August 21, 2026

## New Features

* **Net View: Share a net without an account** — Send someone a net's link and they can view it, no sign-in needed. Any phone number or email address in check-in notes or chat stays hidden from them. [Learn more](/docs/operators/finding-a-net/#sharing-a-net-with-someone-who-has-no-account)

## Improvements

* **Check-in Import: Imports now logged** — A CSV check-in import posts a summary note to the net's Activity Log recording who ran it and how many rows landed, so there's a visible record of when and how a backfilled net's data arrived. [Learn more](/docs/net-managers/importing-check-ins/#after-importing)

## Bug Fixes

* **Net Report: Complete check-in maps** — The check-in map on a net's report no longer drops stations once a net has more than 10 different locations; every mappable station now shows up. Any station that still can't be placed (no location on file, or one we couldn't look up) is listed by callsign under the map instead of being left off.
* **Check-in Import: Shortened years accepted** — Timestamps written with a 2-digit year, like 8/20/26, now import correctly instead of every row being rejected, so a CSV straight from Notepad or a spreadsheet's default date format doesn't need to be reformatted by hand first.
* **Net View: Fix roles on closed nets** — NCS and Logger assignments can now be corrected after a net is closed or archived.
* **Net View: Archive reminder no longer covers import results** — Closing a net through a CSV import no longer pops the archive-reminder dialog immediately on top of the import summary.

---

# August 20, 2026

## New Features

* **Net View: Backfill a net that ran off-app** — If a net was run on paper or in another program and never started in ECT Logger, staff can now import its check-in log from a CSV, enter the net's real start and end times, and have the net recorded as closed in one step, so everyone who took part gets attendance credit and the schedule's statistics stay accurate. Rows that list only a time of day, like 7:05 PM, are now placed correctly when you pick your own time zone instead of UTC, and anyone on a schedule's staff can run the import rather than only the net's owner. [Learn more](/docs/net-managers/importing-check-ins/#backfilling-a-net-that-never-ran-here)

---

# August 19, 2026

## New Features

* **Admin: Checkbox custom fields** — Custom check-in fields can now be a checkbox, for yes/no info like whether a station can do digital modes. [Learn more](/docs/admins/custom-fields/#adding-a-field)

---

# August 18, 2026

## Improvements

* **Net View: Coverage reports now show band** — Station-to-station "can hear" reports and your Profile's coverage map now label (and color-code) each entry by the amateur band it was heard on, like 2m or 40m, blending colors on the map when a station's been heard on more than one. On nets with more than one frequency, the "Who can this station hear?" dialog now shows one column per frequency so you can record who you heard on each in one pass. [Learn more](/docs/net-control/station-coverage/#read-the-coverage-table)
* **Net View: Export coverage reports to CSV** — The Station Coverage panel is wider by default so every column, including the timestamp, fits without wrapping, and a new download button next to the search and map icons lets you export the current report to a CSV file for use in a spreadsheet. [Learn more](/docs/net-control/station-coverage/#read-the-coverage-table)
* **Net View: Correct a coverage report's frequency** — If a station-to-station coverage report was logged without picking a specific frequency (or the wrong one), NCS, Logger, and Relay can now fix it right in the Station Coverage panel's Frequency column, and any station can correct its own past reports the same way.

## Bug Fixes

* **Schedule: No more duplicate nets from manual create** — Clicking "Create Net" on a schedule shortly before its scheduled time could create a second, separate net if one had already been auto-created for that same time slot. It now opens the existing net instead of creating a duplicate.

---

# August 17, 2026

## Improvements

* **Traffic: Copy exported text** — A piece of traffic's detail screen now shows the exact text that gets exported to a text file, with a copy icon next to it. [Learn more](/docs/net-control/handling-traffic/#exporting)

* **Traffic: Log who handled it** — Log a Handoff now has a "Handled by" field for who performed the action (separate from "Handed to," who it went to), pre-filled with your own callsign; change it when you're logging a hop someone else verbally reported to you, like an NCS logging a relay a station reported over the net. [Learn more](/docs/net-control/handling-traffic/#logging-the-chain-of-custody)

## Bug Fixes

* **Traffic: GYX/CAR SKYWARN strip now recognized correctly** — A strip pasted straight from the current GYX SKYWARN reporting tool starts with "GYX WEATHER," which the strip type didn't recognize, so those reports landed as an unrecognized strip instead of auto-filling into the named fields. Pasting one now correctly identifies it and fills every field.

---

# August 14, 2026

## Improvements

* **Net View: Stations can self-report their own coverage** — Any station can now log its own "can hear" report from the ear icon on its own check-in row, not just NCS, Logger, and Relay recording on its behalf. Net managers can turn this off per net or schedule under ARES & EmComm Features. [Learn more](/docs/net-control/station-coverage/#who-can-record-a-report)

* **Net View: Co-managers and rotation members can step in as NCS** — Any active co-manager or NCS rotation member for a schedule is now automatically granted acting-NCS access the moment they check themselves into one of its nets, even when it isn't their week, so they can pick up net control if the scheduled NCS is unavailable or has to step away. A "Check in as NCS / Check in as Participant" choice on the check-in prompt and check-in form lets them decide up front, and the existing Acting as NCS/Standard toggle lets them change their mind at any time afterward. A station checked in by NCS or Logger on its behalf (e.g. by voice) is always recorded as a standard participant. [Learn more](/docs/reference/roles-and-permissions/#becoming-ncs-or-logger-by-checking-yourself-in)

---

# August 11, 2026

## New Features

* **Help: Diagnostics for support** — the Help menu now has a Diagnostics option describing this browser and window (screen size, browser version, and whether the app noticed anything wrong with itself), with a Copy button so you can paste it into a message when something misbehaves. Some problems only happen at particular window sizes. It contains no callsigns, names, locations, or net activity, and nothing is sent anywhere unless you paste it. [Learn more](/docs/about/getting-help/#check-diagnostics-before-you-report-too)

* **Sitewide: New-version banner** — If a tab is left open through a deploy, it now shows a banner offering to reload once a new version has shipped, so you won't be told to force a hard refresh to see something new. [Learn more](/docs/admins/maintenance-banner/#how-this-differs-from-the-update-notice)

* **Help: Feedback reports now carry diagnostics and a screenshot** — The Submit Feedback form has a checkbox (checked by default for bug reports) to include your diagnostics snapshot, which now also captures any recent browser console errors, plus a screenshot you attach from a file you've already captured. Reports arrive with the context needed to track down a problem instead of a back-and-forth asking what happened. [Learn more](/docs/about/getting-help/)

## Improvements

* **Admin: Who's online, kept current** — the user list used to count anyone with a browser tab open as active every single minute, so admins couldn't tell who was on the site, and seeing it meant reloading the page. "Last active" now updates only when someone does something, and the list refreshes itself every 30 seconds, with the time of the last update shown and a refresh button for an update on demand. That lets us deploy at a moment that won't interrupt anyone mid-net.

* **Sitewide: Pages load faster** — every screen that shows people (the net roster, chat, staff pickers, and your own profile) was waiting on the server to look up each person's profile photo with an outside service before it could answer. The admin user list took about seven seconds; that work now happens in your browser instead, in the background, so pages come back right away and photos appear as they load.

* **Admin: New option to turn off Gravatar** — Security now has a Profile Photos switch admins can use to stop the site from using Gravatar, the outside service that supplies profile pictures from a person's email address. Gravatar stays on by default, so nothing changes unless an admin turns it off. If an admin does turn it off, nothing on the site contacts gravatar.com at all, which matters for instances running on isolated or restricted networks. Uploaded profile photos are stored here and keep working either way. [Learn more](/docs/admins/security-and-mfa/#also-on-this-tab)

* **Net View: Built to ride out a spotty connection** — Nets may be run or attended from field sites, EOCs on generator, and rural links where the internet comes and goes. The net page now keeps trying to reconnect for as long as you leave it open, instead of giving up after a few minutes, and it reconnects the moment your signal returns. When it reconnects it catches up on everything that happened while you were out — check-ins, statuses, chat, the activity log, and traffic. Before, a page could come back looking normal while showing an out-of-date net. This applies to everyone taking part, not just Net Control. [Learn more](/docs/operators/in-the-field/#what-degrades-on-a-bad-connection)

* **Net View: Edit a closed or archived net** — NCS, net managers, and admins can now fix a typo or a wrong setting on a net after it has closed or archived, not just while it's part of a recurring schedule. A note reminds you the net's log has already gone out, so a change here updates the record only.

* **Net View: Check-in prompt explains staff-only self check-in** — If a net has self check-in turned off, the owner, NCS, and loggers still get the check-in prompt since they can always check in; it now says why, so it doesn't look like the setting isn't working.

* **Sitewide: Alert banner colors show urgency** — The maintenance banner is now red to mark it as a blocker, and the new-version banner is amber to mark it as a brief, non-blocking interruption, so the color itself tells you how urgent a sitewide notice is. [Learn more](/docs/admins/maintenance-banner/)

## Bug Fixes

* **Net View: Check-in changes appear immediately** — picking a status used to leave the old icon on screen while the change saved, which made it look like the change hadn't taken and led people to click again. Your choice now shows the moment you make it, and new check-ins, edits, and deletions update the list right away instead of after a pause. The delay was worst on slow or mobile connections.

* **Schedule: Adding a topic to history** — Adding a past topic to a schedule's topic history always failed with an error. Fixed, so NCS and staff can log topics again.

* **Net View: Dropdown menus on shorter screens** — Status and other dropdown menus inside a net now open next to the control you clicked instead of far off-screen, so they no longer look like buttons that do nothing. This affected anyone whose browser window was less than about 800 pixels tall, which is common on a laptop or with Windows display scaling turned up, and it hit every dropdown on the page including the status box in the check-in row at the bottom.

* **Net View: Setting your own station's status** — Whoever owns the net can now set their own station's status (mobile, away, has traffic, announcements, and the rest) instead of that one box being locked. A status you set is now also shown in place of the NCS crown, so you can see it took effect, and the rest of the net can tell when Net Control has stepped away or gone mobile.

---

# August 5, 2026

## New Features

* **Traffic: Weather and RRI strips** — File Radio Relay International's WXOBS weather observation strip, the GYX-CAR SKYWARN regional variant, or paste any other RRI strip as a general entry. Don't see your area's strip? Paste a filled-in example, name each field, and it becomes a real, reusable type available to everyone from then on, the same as the built-in ones. Filing shows the named fields and the exact strip text side by side and keeps them in sync as you type, so you can paste a strip a station reads back over the air and have it split across the fields. [Learn more](/docs/operators/filing-traffic/)

* **Traffic: File and track traffic from inside a net** — A new Traffic button in the net toolbar opens a panel showing that net's traffic, with the same detach, pop-out, and minimize controls as every other net panel. Filing traffic from here attaches it to that net, so it shows up in the net's own Traffic panel, its export, and its ICS-309 log — filing from the standalone Traffic section is still there for traffic that isn't tied to a particular net. Net settings can now say which form types a net accepts and pin the WX/RRI strip type (or paste an origin strip on the spot) so operators see the right fields without guessing. [Learn more](/docs/operators/filing-traffic/#where-you-file-from)

* **Traffic: Export a whole net's traffic** — The Traffic panel's Export button now covers everything filed on that net in one go: plain text (one line per report, ready for a spreadsheet or a Winlink template) or a printable PDF with every message laid out like its real paper form — the ARRL Radiogram pad, the FEMA ICS-213, or the strip layout — several to a page, with no message ever split across a page break. [Learn more](/docs/net-control/handling-traffic/#exporting)

---

# August 3, 2026

## New Features

* **Traffic: Assisted traffic handling** — File and track formal traffic (ARRL radiograms and ICS-213 general messages) from a net's Traffic panel or the standalone Traffic section. Every hop — originated, received, relayed, delivered, serviced, cancelled — is logged so you can see what happened to a message, and your personal inbox keeps anything you're still holding visible until you log that it moved on. Only the submitter, current holder, chain of custody, that net's NCS/logger, and admins can see a given piece of traffic, since it can carry a private individual's name, address, and phone number. [Learn more](/docs/net-control/handling-traffic/)

* **Traffic: Paste or drop to import** — Already have a message copied down by hand or relayed from packet? Paste the plaintext in, or drag a text file onto the box, and the parser pre-fills a new form for you to review before saving — no need to re-type every field. [Learn more](/docs/net-control/handling-traffic/#filing-traffic)

* **Traffic: Form-accurate PDF export** — Printable PDFs now look like the real paper forms — the ARRL Radiogram pad and FEMA ICS-213 General Message form, boxes and rules included — ready to file or hand to the addressee, instead of a plain text dump. [Learn more](/docs/net-control/handling-traffic/#exporting)

* **ICS-309: Traffic Handling integration** — Nets with ICS-309 enabled now show formal traffic hops as metadata rows on the Communications Log, including its own form-accurate PDF export, so a net's formal traffic appears alongside the rest of its logged activity — the message text itself is never included.

* **Profile: Traffic stats** — Your Activity tab now shows Traffic Handled and Traffic Pending counts, each with a drill-down list of the underlying messages. [Learn more](/docs/operators/your-statistics/)

## Bug Fixes

* **Net View: Station Coverage close button** — The floating Station Coverage window's close (X) button was wired to "dock back to main view," which had no effect on most screens, leaving the window stuck open. It now closes the window like the X anywhere else does.

---

# August 2, 2026

## New Features

* **Net View: Station-to-station coverage logging** — NCS, Logger, and Relay can now record which stations can hear each other during a net. Turn it on per net under ARES & EmComm Features, then use the new ear icon on a check-in row to log who that station can hear. A new Coverage panel (alongside Chat, Activity Log, and the Check-In Map) shows the results as a sortable, filterable table, and an overlay on the Check-In Map draws the confirmed one-way and two-way paths — click a callsign in either place to see just that station's connections. Your Profile also gets a personal map of stations you've confirmed hearing from home, each labeled with when you last heard them. [Learn more](/docs/net-control/station-coverage/)

* **Net Report: Per-station coverage maps** — When Station-to-Station Coverage Logging is on, the net report can now include a map for each reporting station showing who it heard, with every pin labeled by callsign, so an after-action report can show propagation station by station. Off by default via a switch on the report's Station Coverage section, since it can add many pages to a large net's report. [Learn more](/docs/net-control/station-coverage/#after-the-net)

## Improvements

* **Net View: Start Net moved to the front of the toolbar** — On a draft or scheduled net, Start Net is now the very first button, ahead of Net Info and everything else, so it's not buried behind read-only actions.

* **Editor: Markdown preview** — You can now toggle between Write and Preview while editing the net script, notes, or announcements, both in the net/schedule editor and in the floating dialogs, to check your formatting before saving. [Learn more](/docs/net-managers/scripts-and-announcements/)

## Bug Fixes

* **Entering invalid data no longer crashes the page** — A validation error, like a callsign that's too short, could previously take down the whole page instead of showing a normal error message. Fixed everywhere this could happen.

---

# July 31, 2026

## New Features

* **Branding: Color themes** — Pick a color theme in Profile → Settings, each with light and dark variants that follow the existing dark mode toggle. [Learn more](/docs/operators/account-and-profile/)
  * Admins can set the site-wide default everyone else follows, build a fully custom color theme, and upload a custom logo to replace the built-in mark — all from Admin → Branding — useful for a self-hosted instance that wants to look like its own organization.

* **Net View: Run a net across multiple monitors** — Check-Ins, Chat, and Activity Log can each open in their own real browser window, not just a movable panel inside the page, so a multi-monitor NCS station can dedicate a full screen to logging, another to chat, and another to the activity feed. Every window stays live and in sync with the net in real time. Already using the in-page floating panel? A new button on its title bar sends it straight to its own window. [Learn more](/docs/net-control/multiple-monitors/)

* **Net View: Arrange the page for a wide screen** — On an ultrawide monitor, Script, Announcements, and the Check-In Map can now dock directly into the page next to Chat and Activity Log, instead of floating on top of everything else. Drag the divider between any two panels — or between the columns themselves — to resize them however you use them; your layout is remembered next time. [Learn more](/docs/net-control/multiple-monitors/#on-an-ultrawide-monitor)

* **Net View: Net Notes** — Jot down something you noticed during a specific net, like a repeater running weaker than usual, without touching your schedule's standing Announcements text. Look for the Notes button once you're checked in. [Learn more](/docs/net-managers/scripts-and-announcements/#notes-for-tonight)

* **Profile: Choose whether your Net View layout is remembered** — A "Remember Net View Layout" toggle and a one-click reset in Profile → Settings let you decide whether panel positions, sizes, and docking stay as you left them on that device (the default) or start fresh every time. Sizes already stay independent across a phone, a laptop, and an ultrawide monitor even if they share a browser. [Learn more](/docs/operators/account-and-profile/)

## Improvements

* **Net View: Easier to write Script, Announcements, and Notes** — Long entries now scroll properly while editing instead of getting clipped, every line break renders the way you typed it, and a new Link button inserts a properly formatted link. [Learn more](/docs/net-managers/scripts-and-announcements/)

* **Profile: Notifications is now its own tab** — Email notification settings moved out of Settings into a dedicated Notifications tab and menu item, with room for more notification types as they're added. [Learn more](/docs/operators/account-and-profile/)

## Bug Fixes

* **Net View: Notes no longer overwrites your schedule's Announcements** — Editing a net's Notes was saving into the schedule's Announcements text instead, so it could carry over onto every future net from that schedule. Notes now saves to that net only, and the button no longer stays hidden until something has already been written.

* **Net View: Notes, Announcements, and Script now reliably show what you saved** — A backend bug meant your saved text could come back blank after leaving the page and returning, even though it was correctly stored. Fixed.

* **Net View: The Website/stream button now shows up correctly** — Nets with an audio stream URL configured weren't showing the toolbar button to listen in, due to the same backend bug as above. Fixed.

---

# July 30, 2026

## Improvements

* **Reminders: Clearer buttons on net-starting and staff emails** — The subscriber "net starting" email and the NCS staff reminder now have separate View Net and Check Into Net buttons.

* **Schedule: Chat and active-status settings moved to the Schedule tab** — "Keep chat open after closing" and "Schedule is active" now live on the Schedule tab instead of Basic Info, next to the other scheduling controls they belong with.

* **Schedule: Clearer "Create net now" tooltip** — The manual create button on the Scheduler page now says it skips the normal auto-schedule timing, so it's clear that's what you're choosing to do instead of waiting for the net to auto-create.

* **Admin: Users list improvements** — New NCS and What's New subscriber badges show who has run a net as NCS and who is following development, without opening their profile. The table is also tighter so more columns fit on screen, and clicking Status, Last Active, Created, or either badge column now shows active/most-recent first instead of oldest first. [Learn more](/docs/admins/users-and-roles/)

* **Net View: Check-in action buttons stay visible while scrolling** — On a wide net or a narrow phone screen, the check-in list's action buttons (step away, raise hand, delete) now stay pinned to the edge as you scroll sideways through the other columns.

* **Nets & Schedule: Sort choice now follows your account** — Switching Active Nets or Schedule to alphabetical (or back) used to reset when you opened the app on a different device or browser. It's now saved to your account, and Schedule now defaults to next-occurrence order for anyone who hasn't picked a preference yet.

* **Login: Sessions now last 90 days by default** — Login sessions were resetting to 30 days by default, which meant infrequent operators sometimes had to request a new magic link. The login page also now points out that bookmarking the emailed magic link (valid 30 days and reusable) gets you back in even if your browser clears cookies or you switch devices. [Learn more](/docs/admins/security-and-mfa/#session-length)

## Bug Fixes

* **Admin, Profile, Statistics: Swiping a wide table no longer flips tabs** — Dragging sideways through a table that scrolls horizontally (like the Users list on a phone) was being read as a swipe to the next tab, so a slow reload interrupted your scroll. Scrolling that table now stays put.

* **Net Log: Emailed logs and CSV exports now honor your timezone setting** — The net-close email and the CSV/ICS-309 exports always showed check-in and start/close times in raw UTC, ignoring your Settings preference. They now follow that setting correctly: your local timezone if you're set to local (once your device has reported it to your account), or UTC if you've chosen "Display times in UTC."

* **Reminders: The 1-hour reminder now arrives about 1 hour ahead** — It could go out anywhere from 90 minutes to 30 minutes before a net started, even though the subject line always said "starts in 1 hour." It now consistently arrives within a couple minutes of that mark, for NCS, staff, and subscriber reminders alike.

---

# July 29, 2026

## New Features

* **Schedule: Automatic lobby opening** — A schedule's Schedule tab can now open its net's lobby on its own, so stations can check in and chat early without waiting for Net Control. Recurring schedules pick a lead time (15/30/60 minutes); Ad-Hoc opens the lobby the moment Net Control clicks Start; One-Time nets can do either, or be given an actual future start time for the first time. A net with automatic opening enabled shows a live countdown to when its lobby will open. It is off by default, and Net Control can still open the lobby by hand at any time. [Learn more](/docs/net-managers/lobby-and-auto-close/#auto-open-lobby)

## Improvements

* **Reminders: Subscribers hear about a net when the lobby opens** — The net starting email now goes out the moment Net Control opens the lobby, instead of when the net goes live. You have time to get to the radio before the net is running.

* **Reminders: Staff reminder names the NCS on duty** — The one hour reminder sent to net staff now says who is scheduled as Net Control.

## Bug Fixes

* **Net View: Archive prompt clears itself when someone else archives the net** — If another manager archived or deleted a net while you still had the archive or delete question open, your prompt sat there offering an action that had already happened. It now closes on its own and tells you the net was archived.

---

# July 28, 2026

## New Features

* **Net View: Paused-net indicator** — If the NCS steps away and no co-NCS is covering, a blue border frames the whole window and a banner says the net is paused until Net Control returns. The on-air timer pauses too, and both clear the instant an NCS is present again, so a net's recorded duration no longer counts time with nobody running it. [Learn more](/docs/net-control/roles-and-stepping-away/#the-paused-net-banner)

## Improvements

* **Net View: Redesigned toolbar** — The toolbar now uses the full width of the page and keeps full button labels visible whenever there is room, instead of hiding them behind More at a fixed screen size. Check In is green so newcomers spot it immediately, and the NCS toggle reads "Role: NCS" or "Role: Standard" so it is obvious which role you are in. Raise Hand is hidden while you are NCS, and stepping away as the only NCS now warns you first. [Learn more](/docs/net-control/the-net-control-desk/#the-command-bar)

* **Nets and Schedule: Redesigned card buttons** — Every button on a net or schedule card now shows a short label beside its icon and offers a bigger target on a phone. Buttons that change something (Create, Edit, Cancel, Start, Delete) are grouped apart from the view-only buttons everyone sees, ordered so Start is easy to reach and no longer sits beside Cancel. Wide cards spread the two groups to opposite edges; narrow ones stack them.

* **Net View: Correcting a net's times moved somewhere sensible** — The unlabeled pencil tucked among the status chips is gone. You now correct a net's actual start and end times under Basic Info, on Edit Net while the net is running or on Net Info once it has closed, so a late start or a net you forgot to close can still be fixed for the official log.

* **Mobile: Less scrolling to reach the net** — The Activity Log now starts collapsed on a phone so the check-in list and chat are within reach, and it remembers that separately from your desktop setting. A busy net's status chips now wrap onto extra lines instead of forcing the whole page to scroll sideways.

* **Net View: Prior topics link back to their net** — Each entry in the prior-topics list now opens the net it came from in a new tab. [Learn more](/docs/operators/chat-and-polls/#prior-topics)

## Bug Fixes

* **Statistics: Platform statistics and the check-in map load again** — The Statistics page and its map of where stations are checking in from were both failing with an error instead of loading. Both work again.

* **Net Logs: Missing log email for quiet nets** — Closing a net that had no chat messages silently failed to email the net log and its check-in spreadsheet, so anyone subscribed got nothing at all. Those emails now send for every net, whether or not anyone used chat.

* **Net View: Staff-only controls no longer shown to everyone** — Bulk Add, Net Info, and the option to add a historical topic were visible to guests and regular participants even though only NCS, loggers, and net managers could use them. All three are now limited to staff, including when the page is opened directly by its web address. Everyone can still browse the list of prior topics.

---


# July 26, 2026

## New Features

* **Check-in: Disable self check-in per net** — Net Managers can now turn off self check-in for a schedule or net, from the schedule editor or the net's own settings. When off, only Net Control and logging staff can add check-ins, so stations aren't logged twice when they check in both by voice and by app. [Learn more](/docs/net-managers/creating-a-net/)

## Bug Fixes

* **Schedule: Recurring nets with a rotation appear again** — Nets that use an NCS rotation now automatically show up on the dashboard about a day ahead, so the on-duty NCS always has a waiting net to open. These had been silently failing to appear.

* **Email: No more duplicate net reminders** — You now get at most one "starting soon" reminder per net, even if you are the NCS and also on staff or subscribed. The same reminder could previously arrive two or three times.

* **Check-in: No more duplicate rows for stations still checked in** — Checking in a station that already has an active check-in (whether they try it themselves or Net Control/Logger re-adds them) no longer creates a second row. You'll see a message that the station is already checked in instead. Re-checking in still works normally once a station has checked out.

## Improvements

* **Net Settings: Clearer feature sections** — The settings in a schedule or net are now grouped as **General Net Features** (mobile priority sort, chat grace period, self check-in) above a smaller **ARES & EmComm Features** section that holds just the ICS-309 log format. Everyday options are no longer under an emergency-communications heading, and both the schedule editor and Create/Edit Net lay them out identically.

* **Platform: Behind-the-scenes cleanup** — The app's internal code was reorganized so future fixes and features ship faster. Regular fixes and new features resume.

* **Net View: Redesigned toolbar** — The net toolbar now spans the full width of the page with labeled buttons instead of unlabeled icons packed into a narrow column. It switches to icon-only on narrower screens so nothing gets cut off. [Learn more](/docs/net-control/the-net-control-desk/#the-command-bar)

---

# July 7, 2026

## Bug Fixes

* **Net View: Check-in map no longer crashes** — Maximizing or restoring the check-in location map could throw an error and leave the map broken. Fixed.

* **Chat: Avatars now show on new messages** — Profile pictures previously only appeared on messages that were already on the page when you loaded it. New messages sent during the net now show the sender's avatar too.

* **Net View: Check-in edits now properly restricted** — Editing a check-in is now limited to the station itself, the Net Manager, NCS, and Logger. This closes a gap that let any signed-in participant edit someone else's check-in details.

* **Net View: Logger role can manage the active frequency** — Operators assigned the Logger role could not set or clear the net's active frequency. This now works as intended.

* **Net View: Assigning NCS/Logger roles works for all Net Managers** — The role-assignment picker showed no names to choose from unless you were a site admin. Any Net Manager can now assign roles as intended.

## Improvements

* **Net View: Guests can now see poll results and topic answers** — Visitors who aren't signed in can now see poll results, topic-of-the-week responses, and properly labeled check-in fields, matching the same public view already available for check-ins and chat. [Learn more](/docs/operators/finding-a-net/#sharing-a-net-with-someone-who-has-no-account)

---

# July 3, 2026

## Bug Fixes

* **Net View: Guest viewer crash fixed** — Unauthenticated viewers connecting to a net no longer crash the WebSocket session for everyone in the room. The server was referencing an authenticated-only variable when broadcasting presence updates, so any guest connection triggered a backend error that severed all connected clients.

## Improvements

* **Statistics: Swipe navigation on mobile** — The Statistics page chart tabs now support left/right swipe gestures to switch between charts on phones and tablets, consistent with the Admin and Profile pages. Tabs also scroll horizontally without visible arrow buttons on narrow screens.

---

# June 30, 2026

## New Features

* **Auto-archive stale scheduled nets** — A scheduled net that was never opened (never transitioned to Lobby or Active) is automatically archived 24 hours after its scheduled start time. Nets that didn't happen no longer linger on the Active Nets dashboard. [Learn more](/docs/net-managers/cancelling-and-archiving/)

* **Help menu** — The "Docs" nav link is replaced by a Help dropdown with four options: User Guide (opens the documentation site), Start Walkthrough, Submit Feedback, and About ECTLogger. [Learn more](/docs/about/getting-help/)

* **Submit Feedback** — Authenticated users can report bugs or request features directly from the Help menu. Submissions are emailed to every admin on the instance, with the submitter's callsign, name, and email included so admins can follow up. Rate-limited to 5 submissions per IP per hour. [Learn more](/docs/about/getting-help/#report-a-bug-or-ask-for-a-feature)

* **Guided walkthrough** — A step-through tour covers the main app areas (Dashboard, Net View, Scheduler, Statistics, Profile, and the Help menu itself). Launches automatically for new users on their first login and can be relaunched at any time from Help. [Learn more](/docs/start/first-check-in/)

* **About: Honorable Mentions** — The About dialog recognizes operators who shaped ECTLogger through bug reports and feature requests: AA1GM (Joel Huntress), KC1UIX (David Lounsbury), W1BKW (Brian Wall), W1MTW (Mark Carlson).

* **About ECTLogger modal** — Shows the current version, links to GitHub, documentation, and issue tracker, and open-source license credits (MIT; Jam3/nice-color-palettes attribution).

## Improvements

* **Profile: Callsign history** — Changing your primary callsign now keeps the old one so your check-in history and statistics follow you. This helps when you upgrade your license class, get a vanity callsign, or move to a new region. Previous callsigns appear as read-only chips below the callsign field on your profile page.

---

# June 29, 2026

## Bug Fixes

* **Net View: NCS/staff status change via dropdown** — NCS and net staff members can now change their own status (Away, Checked Out, etc.) using the status dropdown in the check-in list. Previously, the dropdown triggered a role-removal call that only net owners and site admins can authorize, causing a silent failure for anyone else.

* **Net Closure Email: Topic of the Week now shown** — The closure email now includes a dedicated "Topic of the Week" section above the check-in table, showing the topic prompt. The email already listed each operator's response in the table, but the question itself was missing, leaving recipients without context.

* **NCS Reminder: 1-hour email now always includes a direct lobby link** — The 1-hour NCS duty reminder now provides a direct Open Net link that opens the lobby in one click. If the net had not yet been auto-created when the reminder fired, it is created now. Previously, if the 24-hour pre-creation window was missed, the email fell back to a View Schedule link, requiring the NCS to navigate manually.

* **Net from Schedule: Creator assigned as NCS at manual net creation** — When a staff member manually creates a net from the schedule, they are now assigned the NCS role (they are taking responsibility for running it). Previously, every rotation member was assigned the NCS role simultaneously, causing the wrong operator to appear as primary NCS and cluttering the check-in list with multiple NCS rows from the start. The automatic path (24-hour pre-creation via the reminder service) continues to assign the rotation-computed duty NCS.

---

# June 27, 2026

## Improvements

* **Net View: Low-resolution display support** — The logging panel now scales to fit on shorter screens such as 13-inch MacBooks, small Windows laptops, and iPads in landscape, so the check-in entry fields are always reachable without needing to undock the window.

---

# June 25, 2026

## Bug Fixes

* **Check-in: Self-checkout** — Checking yourself out of a net now works reliably. A hidden conflict in the backend caused a server error whenever any user tried to check themselves out; they were left stuck and had to set their status to Away as a workaround.

---

# June 24, 2026

## Bug Fixes

* **Schedule: Net Control rotation now advances each week** — The upcoming Net Control Station moves to the next operator in the rotation every time the net meets, instead of always showing the first person on the list. The schedule is anchored to the net's first meeting date, so each operator gets their correct turn and the Next NCS no longer stays stuck on one person as the dates roll forward.

* **Schedule: Date sort order** — The net schedule list now ranks nets by their true next occurrence. Recurring nets always appear before one-time events, and nets that meet earlier in the week are no longer listed after nets that meet later.

---

# June 22, 2026

## New Features

* **Admin: View as Regular User** — Admins can now temporarily simulate the regular user experience from the avatar menu (padlock icon, near the dark/light mode switch). Admin-only UI elements are hidden and an amber User View chip appears in the navbar as a reminder. Click the chip or choose Exit User View to restore full access. Useful for reproducing bug reports and guiding other operators through the app. [Learn more](/docs/admins/users-and-roles/#admin-mode)

* **Schedule: Auto-archive previous nets on new net creation** — When a new net is created from a recurring schedule (manually or by the automatic 24-hour pre-creation), all closed nets from that schedule are archived automatically. The dashboard stays clean. Archived nets remain fully accessible and can be unarchived at any time.

## Bug Fixes

* **Schedule: Rotation reorder now updates the schedule immediately** — After moving members up or down in the rotation order, the schedule tab refreshes on the spot instead of showing the old order until the panel was closed and reopened.

* **Schedule: Fixed rotation shift caused by swap overrides** — An active swap override on an upcoming date could shift every subsequent NCS assignment by one position, causing the wrong operator to be listed for every future net.

---

# June 21, 2026

## Branding

* **Logo: New official ECTLogger logo** — A radar ring circle with a Yagi antenna mast, station check-in dots, and a bold green checkmark replaces the FM radio emoji throughout the app, in emails, and in the browser tab favicon.

* **Active Nets: Cell tower icon** — The Active Nets page heading now uses a cell tower icon fitting for nets on the air, replacing the retired FM radio emoji.

* **Typography: Consistent page headings** — Heading weights and layouts standardized across Active Nets, Schedule, and Statistics so all three pages look visually uniform.

---

# June 20, 2026 (d)

## Bug Fixes

* **Dashboard: Scheduled net cards now show the correct Next NCS** — When a net is automatically created from a rotation schedule, the operator whose turn it is for that specific date is now correctly identified and displayed on the card. Previously the wrong name (or no name) could appear due to all rotation members being assigned simultaneously when the net was created.

---

# June 20, 2026 (c)

## New Features

* **Check-in List: Who is this?** — Click any avatar in the check-in list to see that operator's callsign, name, role in the current net, total check-ins, and the nets they attend most often. [Learn more](/docs/operators/account-and-profile/#what-other-people-see-about-you)

* **Net Settings: Post-close chat grace period** — Enable a 15, 30, or 60 minute window after closing a net during which chat remains open, so participants can finish off-air conversations before it goes read-only. [Learn more](/docs/operators/chat-and-polls/#chat-after-the-net-closes)

* **Net View: Presence dots on avatars** — Registered users now show a green dot when online and a gray dot when offline, to show who has a viewable profile versus a guest check-in. [Learn more](/docs/net-control/logging-check-ins/#whos-online)

* **Net View: Clickable avatars in chat and Net Staff dialog** — Click any avatar in the chat panel or the Net Staff dialog to open that operator's profile popup.

* **Schedule: Sort by alphabetical or next scheduled date** — Two sort buttons in the header let you order the schedule list A-Z or by upcoming date (unscheduled nets fall to the bottom). Your choice is remembered between visits.

* **Active Nets: Sort by status or alphabetical** — A bolt icon sorts nets by activity (live nets first, then lobby, then upcoming scheduled nets in start-time order); A-Z sorts alphabetically. Your choice is remembered between visits.

* **Active Nets and Schedule: Filter button moved to the header** — The filter icon is now in the top-right toolbar alongside sort and view controls instead of a floating button at the bottom of the page.

---

# June 19, 2026 (e)

## New Features

* **Net View: Archive reminder after closing a net** — When you close a net, a prompt appears at the top of the screen offering to archive it right away (keeping all check-ins and statistics) or delete it permanently. A help button explains the difference between the two. [Learn more](/docs/net-managers/cancelling-and-archiving/#archiving-a-net-thats-finished)

---

# June 19, 2026 (d)

## Improvements

* **Dashboard: Active nets from a starred schedule automatically sort to the top** — If you've starred a schedule, any net running from it will float to the top of the active nets list too. You can also star or unstar directly from the net card. [Learn more](/docs/operators/finding-a-net/#starring-a-net-you-check-into-often)

---

# June 19, 2026 (c)

## New Features

* **Scheduler: Star your favorite nets to keep them at the top** — Click the star icon on any net card or list row to pin it. Starred nets always appear first, no matter where they fall alphabetically. [Learn more](/docs/operators/finding-a-net/#starring-a-net-you-check-into-often)

---

# June 19, 2026 (b)

## Improvements

* **Net Statistics & PDF Report: Expand any chart or map to full screen** — Each card now has an expand icon in the corner. Click it to open that chart or map full screen for a bigger, clearer view. Press Escape or the X to go back.
* **Net Statistics & PDF Report: Check-in Activity chart shows the flow of the net** — A wave chart now shows when stations were busiest and when traffic quieted, replacing the old cumulative line.
* **Net Statistics & PDF Report: Hover the status chart to see exact counts** — Mousing over a slice shows how many stations are in that status.

---

# June 19, 2026

## Improvements

* **Net Statistics: Charts now display side-by-side in a single row** — The Check-in Status, Check-in Activity, and Check-ins by Frequency cards are arranged across one row to compare them without scrolling.
* **Net Statistics & PDF Report: Check-in Activity chart added to the PDF report** — The activity chart that appears on the statistics page is now also included in the exported net report PDF.
* **Net Statistics & PDF Report: Check-ins by Frequency chart only appears for multi-frequency nets** — The frequency breakdown chart is now hidden for nets that use a single frequency, where it added no useful information.

---

# June 18, 2026 (b)

## New Features

* **Net View: Edit Net Script and Announcements in-place** — NCS and net staff can now click the pencil icon in the floating Net Script or Announcements window to edit the content directly during the net, with a markdown formatting toolbar. Changes save to the schedule template immediately. [Learn more](/docs/net-managers/scripts-and-announcements/)

## Improvements

* **Net View: Floating windows remember scroll position after minimize** — The Net Script and Announcements windows now restore to the position you were reading when you minimize and reopen them.
* **Prior Topics: Redesigned with date-left layout, search, and pagination** — The topic history dialog now shows dates on the left of each row for quick scanning, includes a keyword search bar, and paginates at 25 rows per page. [Learn more](/docs/operators/chat-and-polls/#prior-topics)
* **Schedule: Template list now paginates at 25 per page** — Large schedule lists page through 25 at a time instead of one long scroll.
* **Admin: Contacts list now paginates at 25 per page** — The contacts tab now pages at 25 rows, consistent with the users tab.

## Bug Fixes

* **Net View: Bold and italic formatting now renders in Net Script and Announcements** — Text formatted with asterisks was showing raw markers instead of styled text due to a spacing quirk in the markdown standard; this is now corrected automatically.

---

# June 18, 2026

## Bug Fixes

* **Net Reminders: Correct timing and no duplicates** — Reminder emails now arrive about one hour before a net in its own local time, instead of several hours early, and you receive a single reminder rather than a new one every 15 minutes. Reminders for nets that use a digital talkgroup send again. Cause: scheduled net times were compared as if they were UTC instead of the net's local timezone (firing the window hours early); the next-net time drifted by fractions of a second each run so the "already sent" check never matched (re-sending every cycle); and the email's frequency formatting referenced fields that don't exist on digital/talkgroup frequencies (raising an error before the email could send).
* **Sign In: Friendlier expired-link screen** — If a magic link has expired, the sign-in page now gives you a button to return and request a new one, and if you're already signed in on that device it confirms that instead of showing a verification error.
* **Schedule: Staff get 1-hour net reminders** — Everyone listed as net staff for a recurring schedule now receives a reminder email one hour before the net begins, with an Access Net button and an Open Lobby button that loads the net and opens the lobby in one click.
* **Schedule: Scheduled nets appear on the dashboard automatically** — Nets are now created on the dashboard 24 hours before their scheduled start time for all recurring schedules, not only those with an NCS rotation configured.
* **Schedule: Net staff can start and manage nets** — Users listed as staff for a schedule can now open the lobby, manage check-ins, and close nets created from that schedule, without needing to be the net owner or hold a pre-assigned NCS role.

---

# June 12, 2026

## New Features

* **Profile: Personal net history is now navigable** — Your activity summary and net list on the Activity tab are clickable. Select any summary card or net name to see the individual sessions behind it and open any net report directly.
* **Schedule: Recurring Announcements** — A new Announcements tab in the schedule editor lets NCS maintain a standing list of items to read each week (club events, upcoming trainings, etc.). During a live net, the list appears in the Announcements window as a checklist so NCS can check off each item as it's announced. [Learn more](/docs/net-managers/scripts-and-announcements/#standing-announcements)

## Improvements

* **Changelog PDF: Styled layout** — The PDF now matches the What's New email design with a color-coded header and labeled sections.
* **Mobile: Narrow-screen layout fixes** — Data tables scroll horizontally instead of overflowing, and dialogs use compact margins on small phones so forms are fully usable without zooming.
* **Archived Nets: Filter to nets you participated in** — Two checkboxes in the Archived Nets dialog let you narrow the list to nets you personally attended or ran as NCS. [Learn more](/docs/operators/finding-a-net/#finding-a-net-that-already-happened)
* **Net Settings: Mobile station sort is now optional** — A new toggle controls whether mobile stations are promoted to the top of the check-in list. On by default; net managers who prefer strict chronological order can turn it off in net settings.

---

# June 11, 2026

## New Features

* **Maintenance Banner** — Admins can now display a sitewide warning banner from the new Maintenance tab in the Admin panel. The banner supports a custom message, dismissible or persistent mode, and an optional scheduled start/end window so it appears and clears automatically without manual intervention. The banner is served via a public API endpoint and is visible to logged-out users as well. [Learn more](/docs/admins/maintenance-banner/)
* **Server-side maintenance page** — A static `maintenance.html` page is included in the frontend build. Operators can activate it with `./run --maintenance on` over SSH when the app is completely down (bad deploy, DB outage). Caddy then serves the static page directly instead of proxying to the backend. An optional `--message` and `--eta` flag writes a `maintenance.json` sidecar that the page fetches and displays.
* **`run.sh` — consolidated operational script** — `start.sh` and `update.sh` are consolidated into a single `run.sh`. Bare `./run` behaves identically to the old `start.sh`; `./run --service` for systemd; `./run -u` to apply updates and exit; `./run -m on|off` to toggle server-side maintenance mode and exit. The old scripts remain in place temporarily.

## Improvements

* **Adaptive card grids** — The Nets dashboard and Schedule pages now use a CSS auto-fit grid that scales from 1 column on mobile up to 6 columns on ultrawide monitors. Cards fill available space evenly and never leave an empty gap when fewer cards are present.
* **Scrollable tabs with swipe support** — Tabs on the Admin and Profile pages now shrink and scroll horizontally on narrow viewports without visible arrow buttons, and support swipe-left/right gestures on mobile to switch between tabs.
* **Uniform FAB sizing** — All floating action buttons (Create, Filter, Archive, Merge) are now a consistent 56 px large size across every page.

---

# June 10, 2026

## Bug Fixes

* **Archived nets disappear from the Nets list immediately** — If you navigated back to the Nets list before the 5-second archive undo window expired, the net would still appear in the list until you manually refreshed the page. The list now re-fetches automatically when you return to it.
* **Profile photos from mobile phones no longer display sideways** — Portrait and landscape photos taken on phones embed an EXIF orientation tag instead of storing pixels upright. The avatar upload handler now applies that orientation correction before saving, so all photos display right-side up regardless of how the phone was held.
* **Emoji reaction toolbar no longer shifts chat message text** — Hovering over a chat message to reveal the emoji reaction buttons was injecting 100px of extra padding-right into the message row, causing the message text to reflow into a narrower column on every hover. The toolbar now overlays the message content without affecting layout.
* **Check-in list now displays in correct chronological order** — When a net is created from a schedule template, all template staff are pre-assigned NCS roles at the same timestamp. The check-in list was treating all of them as "active NCS" and promoting them to the top, pushing stations who checked in earlier (like KA1RAC) down the list. The NCS sort promotion now only applies to operators who were already checked in before the first non-NCS station joined, which is the correct definition of "running NCS." Operators who happen to have an NCS role but checked in later appear in natural chronological order.
* **Archive and delete now work for net managers and co-managers** — Net managers and co-managers of the schedule a net was created from can now archive, unarchive, and delete nets they manage. Previously only the direct net owner or a site admin could perform these actions, causing a silent 403 for managers like Joel (AA1GM) trying to archive his own nets.
* **Sessions no longer wiped during backend restarts** — The app previously logged users out any time the backend was briefly unavailable (e.g., during a deploy). The client now only clears a session on a deliberate 401 Unauthorized response; transient network errors and 5xx responses leave the stored token untouched so users remain signed in after a deploy.
* **Chat photos now show as "[Photo]" in Net Report and PDF exports** — Chat messages containing pasted images were rendering the raw internal `__CHAT_IMAGE__{...}` JSON payload as plain text in the on-screen Net Report page and the exported PDF. They now display as `[Photo]`.

## Improvements

* **Toolbar reorganized into Net Info and Net Actions rows** — The toolbar on the Net View page is now split into two logical rows: **Row 1 (Net Info)** contains read-only browsing tools (bulk check-in shortcut, search, map, stats, script, announcements, topic history, info URL, net info link) and **Row 2 (Net Actions)** contains all write/management controls (start, edit, roles, check-in, go live, close, import, export, PDF, archive, delete). Previously, action buttons mixed into Row 1 caused the toolbar to overflow into a third row on active nets with many features enabled — for example, the Import button would end up isolated on its own line.
* **Sessions persist for 30 days with automatic rolling refresh** — Access tokens were previously set to a 24-hour lifetime, forcing weekly net operators to re-authenticate before each session. Tokens are now issued with a 30-day lifetime. Additionally, any token with fewer than 7 days remaining is silently refreshed on the next authenticated request, so active users never need to re-login.
* **Emoji reaction controls hidden on closed/archived nets** — The hover emoji toolbar no longer appears on closed or archived nets. Existing reaction counts remain visible for historical reference but are no longer interactive.
* **Activity Log collapsed by default** — The Activity Log panel now loads minimized on every page visit, keeping more screen space available for the check-in list and chat — particularly useful on mobile. Clicking the expand button opens it as before, and the choice persists for the rest of the session.
* **Net and schedule card polish** — Long descriptions on net and schedule cards are now truncated to three lines with an inline "Show more" link to read the rest.
* **Paginated lists** — The Archived Nets dialog and the Admin users table now show 25 rows per page, with 50 or All options. Filters, searches, and column sorts all reset to page 1 automatically. The Admin users list also now arrives sorted most-recently-active first.

## New Features

* **Avatar menu in the nav bar** — The callsign text in the nav bar has been replaced with your avatar. Clicking it opens a menu with Profile, Personal Stats, Admin (if applicable), Dark/Light mode toggle, and Logout — consolidating controls that were previously scattered across the top bar. On mobile, the same items appear at the bottom of the slide-out drawer.
* **In-browser crop and zoom for profile photos** — After selecting a photo, a dialog lets you drag to position and scroll or pinch to zoom before uploading. Only the cropped square is sent to the server, so portrait and landscape photos both produce a square avatar. [Learn more](/docs/operators/account-and-profile/#your-profile-photo)
* **Session settings configurable in Admin panel** — Admins can now set session lifetime and toggle rolling renewal in Admin → Security → Session Settings, without editing server config files. [Learn more](/docs/admins/security-and-mfa/#session-length)
* **NCS check-in prompt now offers a role choice** — NCS operators who haven't yet checked in now see two buttons in the check-in prompt: "Check In as NCS" and "Check In as Participant". Both open the standard check-in dialog. Previously, clicking "Check In" scrolled down to the inline NCS entry form, which was confusing for operators who just wanted to observe before joining.
* **NCS role toggle in toolbar** — NCS operators can now step down to participant (or back up to NCS) using the crown icon in the toolbar. Stepping down removes the NCS badge and management controls for that session without losing the permanent role assignment. Stepping back up restores full NCS status. The button only appears for operators with an NCS assignment who are checked in. The last active NCS on an active net cannot step down. [Learn more](/docs/net-control/roles-and-stepping-away/#stepping-down-and-stepping-away)

---

# June 9, 2026

## Bug Fixes

* **NCS and subscriber reminders firing early and repeating every 15 minutes** — Fixed a critical bug causing reminders to fire several hours before nets and repeat every 15 minutes by queuing 4+ duplicate emails. Root causes: (1) timezone mismatch — code was using server local time instead of UTC to calculate hours-until, causing early fires on servers outside the net timezone; (2) broken deduplication — reminder log was storing only the date instead of full datetime, so every net on the same date was treated as a duplicate, but the ±30-minute window re-triggered every 15 minutes anyway. Fixed by using UTC consistently and storing the full scheduled datetime for proper deduplication.

---

# June 5, 2026

## Bug Fixes

* **NCS and subscriber reminder delivery restored** — Fixed a reminder-log field mismatch (`net_date` vs `scheduled_date`) in the reminder service that prevented reminder sends from being logged and correctly deduplicated. This restores reliable 24-hour and 1-hour reminder processing.
* **Strafford County weekly net rotation backfill** — Added one-time migration `029_add_aa1gm_back_to_template8_rotation.py` to restore AA1GM to template 8's rotation after an unintended gap. The existing cycle order is preserved and AA1GM is appended to the end.
* **Manager auto-inclusion restored for rotation build** — Fixed a regression in the schedule editor so **Build rotation from staff** always includes the schedule manager when missing, restoring the behavior documented in the 2026-05-20 release notes.

## Improvements

* **Subscriber visibility for managers** — Admins, schedule managers, and co-managers can now view the schedule subscriber list directly in the Net Staff tab, including callsign, name, and email for users who subscribed via the bell or reminder prompt.
* **Tabbed Net Staff modal** — The Net Staff dialog opened from the purple people icon is now organized into dedicated tabs: **Net Control Stations**, **Rotation Order**, **Schedule**, and **Subscribers**.
* **Role-gated email actions in Net Staff modal** — Added **Email Staff**, **Email Subscribers**, and **Email ALL** actions for admins, net managers, and co-managers/co-owners to quickly notify the right groups about cancellations, schedule changes, and net topics. [Learn more](/docs/net-managers/net-staff-and-rotation/#emailing-your-staff-or-subscribers)

## Notes

* The migration above backfills template 8 only; it does not change global manager/owner auto-inclusion behavior for all schedules.

## UX Improvements

* **Step away feature** — Users can now click the pause icon (⏸️) to temporarily step away without checking out. Useful when you know you're next but have an emergent need (bathroom, etc.). The button appears in both the toolbar for your own check-in and in the Actions column. Click again to return. [Learn more](/docs/net-control/roles-and-stepping-away/#stepping-down-and-stepping-away)

---

# June 4, 2026

## Bug Fixes

* **Gravatar fallback shows name initial** — When a Gravatar image fails to load (404), the avatar badge now displays the first character of the user's name instead of their callsign, maintaining consistency with non-Gravatar users.
* **Server-side Gravatar validation** — The backend now validates Gravatar existence before sending URLs to the frontend, eliminating 404 errors in the client console.

## Improvements

* **Better avatar color distribution** — Expanded avatar color palette from 12 to 24 colors and improved seeding by combining callsign + name, significantly reducing color collisions among users.
* **Auto-select frequency for single-frequency nets** — When a net has only one frequency configured, that frequency is automatically selected as active and assigned to check-ins. This simplifies the UI (no dropdown needed) and ensures check-ins are organized by frequency from the start, even before additional frequencies are added.

---

# June 2, 2026 (c)

## New Features

* **CSV check-in import for closed/archived nets** — Added an Import CSV workflow next to export actions so net managers can merge logs from paper or external tools after a net closes. Includes drag-and-drop upload, an exportable import template, and row-numbered validation errors in the dialog. [Learn more](/docs/net-managers/importing-check-ins/)
* **Co-Manager controls in staff rows** — Owners/admins can now promote or demote authorized staff as **Co-Managers** directly from each row using a star icon. Co-Managers are clearly labeled and share owner-level schedule responsibility for owner-gated actions (such as ownership transfer, linking nets, merge, and delete), providing true backup coverage. [Learn more](/docs/net-managers/net-staff-and-rotation/#authorized-net-staff)
* **Hover reactions in chat** — Chat now supports per-message reactions (👍 🙂 🙁 ❤️ ✅) with live counts synchronized across connected clients. [Learn more](/docs/operators/chat-and-polls/#reacting-to-a-message)
* **Paste-to-chat images** — Users can paste PNG/JPEG/WEBP images directly into chat; uploads are resized, thumbnailed, rendered inline, and viewable in a full-image lightbox. [Learn more](/docs/operators/chat-and-polls/#sending-a-message)
* **Status-at-entry for check-ins** — NCS quick-entry now supports choosing station status at creation time on both desktop and mobile forms.

## Improvements

* **Import time parsing and timezone controls** — CSV import now accepts simple date/time formats used by operators (for example `6/3/2026 2:24 PM`, `3/6/2026 14:24`, `2:24 PM`, `14:24`) and supports both US and British slash-date ordering. [Learn more](/docs/net-managers/importing-check-ins/#the-file-format)
* **UTC checkbox + timezone selector on import** — Import dialog now includes a UTC toggle and timezone dropdown for national nets spanning multiple time zones. Explicit timezone markers in CSV values (`Z`, `UTC`, `GMT`, `+/-HH:MM`) are honored automatically.
* **Import window safety checks** — Imported timestamps are validated against net open/lobby time through net close + 10 minutes. Out-of-window rows are skipped with clear row-numbered reasons.
* **Away and Mobile visibility improvements** — Away rows now use a yellow highlight, and Mobile stations are prioritized near the top of the check-in list (after NCS).
* **Contextual create/edit labels** — Ad-hoc/one-time flows now show **Create Net / Edit Net** labels where appropriate instead of always saying Schedule.
* **Clearer schedule action wording** — The Net Staff action label now reads **Create schedule** instead of **Push staff to schedule**.

## Bug Fixes (highest impact first)

* **Check-in Map PDF white-page fix** — Exporting a Check-in Map PDF from the floating map window no longer produces a blank white page. The exporter now captures the live map element so Leaflet tiles and overlays render correctly.
* **Emoji-safe What's New PDFs** — What's New / Changelog PDF exports now preserve emoji reactions (for example 👍 🙂 ❤️ ✅) using inline emoji rendering instead of broken glyph fallback.
* **Mixed text + emoji wrapping improvements** — Changelog PDF line wrapping now handles mixed text-and-emoji lines more reliably, reducing malformed spacing and symbol corruption in exported files.
* **Map PDF blank export fix** — Tile layers now use export-safe CORS settings, preventing blank map captures in PDF exports.
* **1-hour reminder delivery restored** — Fixed a variable-name bug that prevented 1-hour subscriber reminder emails from sending.
* **Early access bypass corrected** — The schedule early-access override now bypasses both minimum account age and net-participation requirements.
* **Net Staff modal refresh after manager transfer** — The staff list and add-staff dropdown now refresh immediately after ownership transfer, so users no longer see stale eligibility from the prior manager.
* **Live location control in Profile** — Users can now see and clear current GPS-derived live location from Profile, preventing stale live location from overriding intended profile location during check-ins.

# April 28, 2026

## Net Manager and NCS shown separately

* **Net cards (Active Nets)** now display **Net Manager** (the owner of the net record) and **NCS** (whoever is currently assigned via NetRole) on separate lines. Previously the owner was labeled "NCS" even when the manager and the operator on the air were different people.
* **Schedule cards (Scheduler)** always show **Net Manager**, with **Next NCS** appearing as an additional line when an NCS rotation is configured. The two are no longer mutually exclusive.
* When the manager and NCS are the same person, the duplicate line is suppressed.

## Net owners can delete their own nets

* **Owners can now delete a net in any state** — draft, scheduled, active, or closed. Previously the trash icon only appeared on draft/scheduled nets, and closed-net deletion was locked to admins. This lets net managers clean up training and practice runs. [Learn more](/docs/net-managers/cancelling-and-archiving/#deleting)
* **Stronger confirmation dialog** spells out exactly what gets destroyed (check-ins, chat messages, reports) and warns that deletion is permanent.
* **Color-coded buttons**: blue **Cancel**, yellow **Archive Instead** (only for closed nets) or yellow **Close & Archive** (only for active/lobby nets), red **Delete Permanently**. Archive paths are presented as the safer alternative whenever they apply.
* **Close & Archive** runs the existing close endpoint (which emails the complete log to the owner) and then immediately archives the net, so managers who want to preserve the record of a started test/training net can do it in one click.
* **Backend** — the delete-net endpoint already permitted the owner; only the frontend gate has been relaxed. Permission is still owner / admin / NCS via `can_manage`.

---

# April 25, 2026 (b)

## Save edits back to the schedule

* **"Save for this Net" + "Save to Schedule" buttons** — The Edit Net page now has two save buttons. **Save for this Net** persists changes only to the current net (renamed from "Save Changes"). **Save to Schedule** pushes the net's editable fields back to the parent schedule so future nets opened from that schedule inherit them. A confirmation dialog lists what will be overwritten.
* **Push staff to schedule** — The Net Staff dialog opened from a scheduled net now has a **Push staff to schedule** button that copies the net's NCS operators into the schedule's authorized staff list. Operators already on the schedule are skipped, so it's safe to repeat. [Learn more](/docs/net-managers/net-staff-and-rotation/#from-a-net)
* **Schedules now carry stream URL and announcements** — `stream_url` and `announcements` were previously net-only fields. They've been added to the schedule (template) model so values entered there propagate to nets opened from the schedule, and so the new "Save to Schedule" action can promote them. Migration: `018_add_template_stream_announcements.py`. [Learn more](/docs/net-managers/recurring-schedules/#what-a-new-net-inherits)
* **Schedule fields copy when opening a net** — Fixed a long-standing gap where `info_url`, `script`, `stream_url`, and `announcements` on a schedule were ignored when opening a net from it. Newly opened nets now inherit those values.
* **Permission model unchanged** — Both new actions check the same backend permissions used everywhere else for editing a schedule (owner, admin, active staff, or active NCS rotation member). The buttons show an error message when permission is refused.

---

# April 25, 2026

## Net Staff & NCS Rotation

* **Bugfix — non-admin managers can now add staff** — Schedule managers (and net owners) who aren't global admins were silently unable to add operators because the user picker called the admin-only `GET /users` endpoint. A new `GET /users/directory` endpoint returns minimal `{id, callsign, name}` for any authenticated caller and is now used by every staff/rotation picker. Admin-only `GET /users` (which exposes email, role, and notification preferences) is unchanged.
* **Two-step Net Staff workflow restored** — The schedule editor's "Net Staff" tab is now **Schedule Manager → Authorized Net Staff → NCS Rotation (optional)**. Adding staff is the primary action; the rotation is a secondary, optional ordering. A "Build rotation from staff" button populates the rotation in one click instead of re-adding every operator.
* **Net Staff popup mirrors the editor** — The popup's three tabs (Staff / Manage Staff / Manage Rotation) have been consolidated into a single scrollable "Manage" view for schedule context, matching the editor layout. The read-only "Staff" tab remains for users without management permission.
* **Empty-picker feedback** — Operator pickers now display "No other users available" / "Loading users…" instead of silently showing an empty dropdown, so the failure mode that bit us before can't recur.

## Privacy

* **Guest visibility for net managers and NCS** — Unauthenticated viewers can still see who is the Net Manager and who is currently NCS, but the response now only includes callsign and first name. Surnames, email addresses, and notification preferences are stripped on the public `GET /nets`, `GET /nets/{id}`, `GET /nets/{id}/roles`, and `GET /templates` endpoints when the caller isn't logged in.

---

# April 24, 2026 (c)

## Changelog Downloads & What's New Email Digest

* **PDF download buttons** — The What's New dialog now has two download icons in its action bar: a single-page icon downloads just the latest version's changelog as a PDF, and an open-book icon downloads the entire changelog history. The text in the PDF is selectable.
* **What's New email digest** — Optional opt-in (off by default) that emails subscribed users a single 8 AM digest the morning after each release, summarising every changelog entry from the previous calendar day. Silent on days with no updates so it never spams. [Learn more](/docs/reference/emails/#digests-and-feedback)
* **Sparkling Subscribe button** — A subscribe/unsubscribe toggle appears in the What's New dialog (right next to "Got it!") so users can opt in to the digest without leaving the modal. Hidden when not signed in.
* **Per-user timezone** — Digests fire at 8 AM in the user's local timezone (auto-captured from the browser the first time they subscribe). Falls back to America/Los_Angeles (PST/PDT) if the timezone isn't set, so we don't wake anyone up early. [Learn more](/docs/reference/emails/#digests-and-feedback)
* **One-click per-list unsubscribe** — Every What's New email includes a `?list=whats_new` unsubscribe link that opts the user out of just the digest, leaving net-start / net-close / reminder preferences alone. Master unsubscribe still works for everything. [Learn more](/docs/reference/emails/#digests-and-feedback)
* **Single source of truth** — The changelog data has moved from `frontend/src/components/ChangelogNotification.tsx` to `frontend/src/changelog.json`, which is imported by both the React dialog and the new backend `whats_new_service.py` so the in-app and email content can never drift apart.
* **Migration 017** — Adds `users.notify_whats_new` (Boolean, default false) and `users.timezone` (String) columns. Run `python3 backend/migrations/017_add_whats_new_subscription.py` on each environment.

---

# April 24, 2026 (b)

## Schedule Editor & Staff Modal Cleanup

* **Manager selector moved to Net Staff tab** — On the Edit Schedule page, the "Owner / Default NCS" selector has been relocated from the Basic Info tab to the Net Staff tab and renamed "Schedule Manager". This keeps the Manager (owner) visible alongside the NCS rotation in one place, eliminating the confusion of "why isn't the Manager in the NCS list?"
* **Inline manager transfer in the Staff modal** — The Net Staff modal accessed from a schedule card now exposes a pencil icon next to the Manager. The current Manager or an admin can click it to transfer ownership without leaving the modal. Backend permission checks (`templateApi.update` with `owner_id`) prevent staff/rotation members from transferring ownership.

---

# April 24, 2026

## Net Manager Terminology

* **"Host" renamed to "Manager"** — The schedule owner is now labeled as the "Manager" everywhere in the UI (Scheduler list, Scheduler card, Create Net page, Staff Modal). This matches the standard ham-radio "Net Manager" role: the operator ultimately responsible for a net series.
* **Manager is implicitly an authorized NCS** — The Manager (schedule owner) is always shown at the top of the "Authorized Net Control Stations" list with a Manager chip and never needs to be added as a separate staff member to start or run nets.

## Bug Fixes

* **Staff and rotation members can manage staff** — The "Manage Staff" and "Manage Rotation" tabs were hidden for everyone except the Manager and admins. Active staff members and active NCS rotation members can now also manage the staff list and rotation, matching the documented intent that staff members can run and curate the schedule.
* **Permission consistency between routers** — `routers/ncs_rotation.check_template_permission` previously rejected active staff members even though `routers/templates.check_template_permission` accepted them. The two helpers now allow the same set of users (admin, owner, active staff, active rotation member). This was the root cause behind the SKYWARN GYX schedule manager being unable to assign other NCS operators after a schedule merge.

---

# April 22, 2026

## Mobile & Status Selector Improvements

* **Status dropdown labels** — Each option in the check-in status dropdown now shows a text label next to the emoji (e.g., `👂 Listening only`, `📢 Announcements`, `🚨 Has traffic`). Closed selects still display only the icon to keep the table compact. Addresses confusion where new NCS users picked the wrong icon (e.g., bullhorn for "just listening").
* **Mobile net header compaction**:
  * Duration chip drops the "Duration:" prefix; the clock icon is sufficient.
  * The edit-times pencil button next to the status chip is hidden on mobile (still available on desktop and from the net info page).
  * Toolbar action buttons now shrink in padding/min-width on mobile so the full row of icons (Start/Check-in/Close + exports + admin actions) fits without wrapping.
* **Collapsible mobile check-in form** — The "New Check-in" form on the mobile net view is collapsed by default with a tappable header. NCS/Loggers attending another operator's net no longer have a tall form pushing the check-in list off-screen.

---

# April 21, 2026 (c)

## Schedule Statistics Tweaks

* **Default time window is now 1 year** — Monthly nets and occasional SKYWARN activations were showing zeros under the old 30-day default. The 30 / 90 / year / all-time toggle is unchanged; only the default selection moved.
* **PDF export includes all leaderboards** — The static PDF report now contains all four leaderboards (Check-ins, NCS, Logger, Relay) stacked sequentially, since tab clicks aren't possible in a PDF. The on-screen tabbed view is unchanged.

---

# April 21, 2026 (b)

## Schedule Statistics Overhaul

* **Time-window filters** — Schedule statistics page now supports 30 days / 90 days / 1 year / all-time filters, defaulting to last 30 days. Applies to summary cards, leaderboards, and the history log. [Learn more](/docs/net-managers/schedule-statistics/)
* **Leaderboards** — New tabbed leaderboards on schedule stats:
  * **Check-ins** — Top 20 callsigns by net appearances (replaces the previous "Regular Operators 50%+" view, which was empty for long-running nets).
  * **NCS** — Top operators by number of nets they ran as NCS.
  * **Logger** — Top operators by number of nets they logged.
  * **Relay** — Top callsigns by distinct nets where they relayed at least one check-in (derived from `CheckIn.relayed_by`).
* **NCS column in Net History** — The history log now shows the NCS callsign(s) for each net instance. [Learn more](/docs/net-managers/schedule-statistics/#net-history)
* **Export to PDF** — One-click PDF export of the schedule performance report. [Learn more](/docs/net-managers/schedule-statistics/#the-schedule-report)

## Improvements

* **Uniform schedule card heights** — Cards on the Scheduler page now stretch to equal height within a row and have a minimum height, giving the layout a more professional appearance when content lengths vary.

## API

* `GET /statistics/templates/{template_id}` — Now accepts `?days=30|90|365|0` (0 = all-time, default 30). Response adds `filter_days`, `check_in_leaderboard`, `ncs_leaderboard`, `logger_leaderboard`, `relay_leaderboard`, and per-instance `name`, `closed_at`, `ncs_callsigns`. The legacy `regular_operators` field is preserved (but will often be empty for long-running nets).

---

# April 21, 2026

## Bug Fixes

* **Schedule merge no longer detaches nets** — Merging schedules now preserves every child net's link to the surviving schedule. Previously, when SQLAlchemy flushed the deletion of source schedules in the same transaction as the FK reassignment, the dependency processor's "nullify orphaned children" pass could clobber the just-updated `template_id` values on moved nets, causing those nets (and all their check-ins) to silently disappear from the merged schedule's statistics. Fixed by explicitly flushing all FK reparentings before the source-schedule deletions run.

## New Features

* **Link Existing Net to Schedule** — From the schedule statistics page (`/statistics/schedules/:id`), schedule owners and admins can now click "Link Existing Net" to attach an ad-hoc net (or a net created under the wrong schedule) to this schedule. Useful when an NCS starts a one-off net and later realizes it should be counted toward a recurring schedule's history. [Learn more](/docs/net-managers/schedule-statistics/#linking-an-existing-net-into-a-schedule)

## API

* `PUT /nets/{net_id}/template` — Attach (or detach with `template_id: null`) a net to a schedule. Requires the caller to be the net's owner or admin, and when attaching, also the schedule's owner or admin.
* `GET /templates/{template_id}/linkable-nets` — List nets the current user could attach to a given schedule (their own nets, or all nets if admin, excluding ones already attached).

---

# March 21, 2026

## New Features

* **Merge Schedules** — Combine multiple net schedules into a single master schedule. All child nets, subscribers, staff, NCS rotation members, topic history, and schedule overrides are moved to the master. Source schedules are permanently deleted. Accessible via the merge (⑂) button on the Scheduler page. Only admins and schedule owners can merge. [Learn more](/docs/net-managers/recurring-schedules/#merging-schedules)

---

# March 20, 2026

## New Features

* **Auto-start nets at scheduled time** — Nets in lobby mode now automatically go live when the scheduled start time arrives. Any NCS/admin viewing the net triggers the transition. The manual Start button remains available for starting early.
* **Edit net start/end times** — NCS operators and admins can now adjust the actual start and end timestamps of active, closed, or archived nets. Click the edit (pencil) icon next to the status chip to open the time editor.
* **Check-in prompt notification** — Authenticated users viewing an active or lobby net they haven't checked into now receive a notification with a one-click "Check In" button. Appears 2 seconds after page load and auto-dismisses after 15 seconds.
* **Clickable net titles on Dashboard** — Net names in the card view are now clickable links that navigate directly to the net view page.

## Bug Fixes

* **Check-ins chip count** — The check-ins count now shows total participants who checked into the net, including those who later checked out. Checked-out stations are shown separately as a "Checked Out" chip. Previously, checked-out stations were subtracted from the total.
* **Guest count accuracy** — The "Guests" chip now counts actual unauthenticated WebSocket viewers instead of checked-in stations without online presence. This fixes inflated guest counts caused by users who navigated away from the page.
* **Net close/report email fix** — Fixed an issue where the net close email with the log/report was not sent due to `field_config` being passed as a JSON string instead of a parsed dictionary. Added traceback logging for future email failures.
* **Go Live toast notification fix** — The "Net is now LIVE" confirmation toast now displays correctly (was referencing non-existent state variables).

## Documentation

* **README.md** — Added Secondary NCS to the Net Roles table.
* **USER-GUIDE.md** — Fixed the "Checking In" section to show the correct order: click Check In first, then fill the form.

---

# March 12, 2026

## Improvements

* **Smaller PDF exports** — Net Report PDF exports now render text, tables, and statistics natively instead of converting the entire page to images. Only maps are captured as compressed JPEG images. Typical file size reduced from ~24 MB to under 1 MB.
* **Net date in PDF filename** — PDF filenames now include the net's start date and time (e.g., `ARES_Net_Report_2026-03-12_1930.pdf`) instead of the date the export was generated.

---

# February 26, 2026

## New Features

* **Check-In Map on Statistics page** — The global Statistics page now includes an interactive map at the bottom showing the approximate geographic distribution of check-ins. Locations are aggregated to 4-character Maidenhead grid squares (~100 km resolution) or US state / Canadian province centroids, so individual operator positions are never revealed.
* **Contacts & Auto-fill** — A new Contacts system auto-populates station information from check-in history. When an NCS or Logger enters a callsign, name, location, and SKYWARN number are auto-filled from the user's account (if registered) or from the contacts directory (built from prior check-ins). All auto-filled fields remain editable for each check-in. [Learn more](/docs/admins/contacts/)
* **Admin Contacts Tab** — A new "Contacts" tab on the Admin page provides a rolodex-style directory of all known stations. Admins can fix misspelled names from rushed check-ins, add email addresses, send invites to create user accounts, and add admin-only notes. [Learn more](/docs/admins/contacts/)
* **Contact Invites** — Admins can add an email to any contact and send an invite. This creates a user account and sends a magic link email. When the contact signs in, their check-in history and statistics are linked to their new account.

---

# February 23, 2026

## Bug Fixes

* **Logger role now works correctly** — Loggers can now change check-in statuses and use the check-in entry form at the bottom of the net page. Previously, a case-sensitivity mismatch in the frontend permission check (`'Logger'` vs the stored value `'LOGGER'`) caused all logger-gated UI controls to be hidden, requiring net staff to promote loggers to NCS as a workaround.

---

# February 20, 2026

## New Features

* **Dual-map view in PDF Report** — When check-ins are geographically clustered with a few distant outliers, the Net Report PDF now automatically shows two maps side-by-side: a zoomed cluster detail view and a full geographic overview. Single-map layout is used when all stations are in a similar area.
* **Check-in location map on Net Statistics page** — The statistics page now fetches and displays a map of all check-in locations for the net, filling the empty grid space next to the status breakdown chart.

## Bug Fixes

* **Check-in now works in LOBBY mode** — Stations can check in as soon as the NCS opens the lobby before the official scheduled start time. Previously, the backend rejected check-ins with a 400 error until the net transitioned to full ACTIVE state.
* **Check-in errors show as in-app toasts** — Error messages (e.g., validation failures) are now displayed as Snackbar notifications instead of native browser `alert()` pop-ups. The actual server error detail is shown when available.
* **Map zoom no longer resets** — The check-in map no longer snaps back to "show all stations" zoom each time the check-in list updates. Your zoom level and pan position are preserved after the initial auto-fit when the map first loads.

---

# January 25, 2026

## New Features

* **Per-user Chat System Messages Toggle** - Users can now hide or show system (activity) messages in the chat using a toolbar icon located to the left of the pop-out button; the preference is saved to the user's profile and persists across sessions.
* **Announcements / General Traffic** - Nets now have a dedicated "Announcements" field separate from the net script. This provides a running list of upcoming events, club announcements, and general traffic items for NCS to reference during the net. Visible to all users via a megaphone icon button in the net toolbar. Supports Markdown formatting and can be opened in a floating window or new tab. Can be edited when creating or editing a net (new "Announcements" tab in net configuration). [Learn more](/docs/net-managers/scripts-and-announcements/#standing-announcements)
* **Prior Topics Log** - Track previously used "Topic of the Week" prompts to avoid repetition. When a net closes with a topic enabled, the topic is automatically logged to history. A history icon button appears in the net toolbar (for nets created from templates) to view all past topics with dates. Helps NCS staff rotate topics and avoid reusing recent ones. [Learn more](/docs/operators/chat-and-polls/#prior-topics)
* **Audio Stream URL** - Nets can now include a direct audio stream URL (Shoutcast, Broadcastify, etc.). A speaker icon appears in the net toolbar. Works for both authenticated users and guests. [Learn more](/docs/net-managers/creating-a-net/)
* **Unarchive from Archived List** - Added unarchive button directly to the Archived Nets dialog on the Dashboard (no need to open the net first) [Learn more](/docs/net-managers/cancelling-and-archiving/)
* **In-App Changelog** - New floating info button shows recent changes with unread indicator
* **Consistent Action Button Colors** - All action buttons throughout the UI now use consistent colors: blue for view/search, purple for people/staff, orange for statistics, green for exports/downloads, teal for ICS-309 forms, and red for delete/close. This makes it easier to quickly identify the button you're looking for.

## Bug Fixes & Improvements

* **Net staff members can now create and start nets** (not just rotation members)
* **WebSocket connections now auto-reconnect** if disconnected unexpectedly
* **Users can now check out their own check-in** (previously only NCS/Logger could)
* **Role assignments are now logged in chat** (NCS, Logger, Relay)
* **Improved map PDF export reliability**
* **Net closure now immediately updates all connected clients**
* **Fixed dead WebSocket connections being kept in memory**

---

# December 19, 2025

## New Features

* **Email Unsubscribe Compliance** - All notification emails now include: [Learn more](/docs/reference/emails/)
  - One-click unsubscribe link in the email footer
  - `List-Unsubscribe` header for email client "unsubscribe" buttons
  - `List-Unsubscribe-Post` header for RFC 8058 one-click compliance
  - Links to manage notification preferences in profile settings
  - Dedicated `/unsubscribe` page that processes tokens and allows re-subscribing
* **Subscription Prompt After Check-in** - When a scheduled net closes, users who checked in are prompted to subscribe to receive notifications for future instances of that net (if not already subscribed)

## Improvements

* **Admin Users List - Three-Tier Online Status** - Presence indicator now shows:
  - Green dot: Online (active within 5 minutes)
  - Yellow dot: Away (5-15 minutes inactive)
  - Red dot: Offline (15+ minutes inactive)
* **Admin Users List - Column Reorder** - Columns now ordered: Name, Callsign, Email (moved Email after Callsign)
* **Admin Users List - Default Sort** - Default sort is now by online status (online users first), then alphabetically by name
* **Admin Users List - Sortable Online Column** - Click the status column header to sort by online/away/offline status

## Bug Fixes

* **Admin Users Timestamp Fix** - Fixed "Last Active" and "Created" timestamps showing incorrectly (2-5 hours off)
* **Admin Users Timezone Preference** - Timestamps now respect the admin's UTC/local time preference from their profile settings
* **PDF Export - Light Mode** - PDF reports now force light mode styling regardless of current theme, saving printer ink/toner
* **PDF Export - Page Break Fix** - Fixed content duplicating/repeating at page breaks by using proper canvas slicing

---

# December 18, 2025

## New Features

* **Lobby Mode** - NCS can start a net before the scheduled time, entering "Lobby" status where check-ins and chat are enabled but a countdown shows until the official start time. Click "Go Live" to transition to active status. [Learn more](/docs/net-managers/lobby-and-auto-close/)
* **Email Subscribers** - NCS can send custom emails to all subscribers of a scheduled/draft net (e.g., to announce cancellations)
* **Cancel Net Instance** - Delete button added to draft/scheduled nets on the Dashboard to cancel a specific net instance without affecting the recurring schedule
* **Net Script Button** - Added script viewer button (article icon) to the net toolbar between map and edit buttons
* **Unarchive Nets** - Archived nets can now be unarchived (restored to closed status) via the unarchive button in the net toolbar [Learn more](/docs/net-managers/cancelling-and-archiving/)
* **Net Report (PDF)** - Comprehensive multi-page PDF report for closed/archived nets including: [Learn more](/docs/net-managers/reports-and-exports/)
  - ECTLogger branded header with site URL
  - Net info (name, description, frequencies, NCS operators, duration)
  - Statistics summary with charts (status breakdown, check-ins by frequency)
  - Complete check-in log table
  - Chat log (user messages only)
  - ICS-309 Communications Log section (if enabled)
  - Each section on its own page for easy printing
* **PDF Export for Statistics** - Added PDF export buttons to:
  - Platform-wide Statistics page (landscape)
  - Per-net Statistics page (portrait)
  - User Profile Activity tab (landscape)
  - Check-in Map (landscape)

## Improvements

* **Ctrl+Enter Shortcuts** - Speed Entry (bulk check-in), Dashboard email, and Admin email dialogs now submit with Ctrl+Enter
* **Net Creation Permissions** - Only admins, template owners, or designated NCS staff can create nets from schedules (prevents unauthorized users from starting nets)
* **Delete Button Style** - Changed DELETE button in NetView to icon-only with tooltip, matching other toolbar buttons
* **Speed Entry Simplification** - Removed preview chips from bulk check-in dialog; count now shows inline near submit button
* **Archive with Undo** - Archiving a net now shows a toast with UNDO button for 5 seconds before the archive is finalized
* **Download Logs from Archived Nets** - CSV and ICS-309 download buttons are now available when viewing archived nets
* **Frequency Chips View-Only on Closed/Archived** - Frequency chips no longer attempt to set active frequency or claim frequencies on closed/archived nets (Ctrl+click filtering still works)
* **Session Timeout Extended** - Production session timeout increased from 30 minutes to 24 hours to prevent mid-net logouts
* **Stats Button in NetView** - Added statistics button to net toolbar for quick access to net statistics
* **PDF Button on Dashboard** - Added PDF report button to closed/archived nets on Dashboard (both list and card views)
* **Top Operators Tie-Breaking** - When operators have the same number of check-ins, the one who checked in first gets the higher medal ranking

## Bug Fixes

* **Bulk Check-In Notes Field** - Fixed notes not being populated when using Speed Entry (was using hardcoded field positions instead of dynamic enabled fields)
* **Mobile/Announcements Status Crash** - Fixed page going blank when setting status to "Mobile" or "Announcements" (added missing enum values to backend)
* **Pie Chart Labels in PDF** - Fixed pie chart labels overlapping in PDF exports by using external labels with colored text

---

# December 8, 2025

## New Features

* **Topic of the Week** - Ask participants a discussion question during check-in; responses appear in the check-in list and emailed net log
* **Participant Poll** - Run quick polls with up to 5 predefined options; results include bar chart with percentages in the emailed net log
* **Poll/Topic System Messages** - Chat now shows system messages when participants submit poll or topic answers
* **Dialog Enter Key Support** - Close Net, Topic & Poll, Frequencies, and Check-In dialogs now submit when pressing Enter
* **Countdown Timer** - Nets with a scheduled start time display a countdown timer (e.g., "Starts in 2h 15m 30s")
* **Duration Timer** - Active nets display elapsed time since the net started (e.g., "Duration: 1:23:45")
* **Scheduled Start Time** - Set a scheduled start time when creating a net for countdown display
* **Inline Check-In Editing** - NCS and Loggers can now click any row in the check-in list to edit fields directly inline, eliminating the separate edit dialog [Learn more](/docs/net-control/logging-check-ins/#editing-a-row-in-place)

## Improvements

* **Toast Notification Duration** - Increased from 3 seconds to 6 seconds for better readability
* **Email Net Log Enhancements** - Now includes poll results bar chart, topic/poll columns respect field configuration, chat log includes poll question and results summary
* **CSV Export** - Includes Topic Response and Poll Response columns when those fields are configured
* **Reverse Proxy Auto-Detection** - `configure.sh` now auto-detects Caddy or Nginx and sets `SKIP_VITE` appropriately
* **Production Frontend Serving** - `SKIP_VITE=true` setting allows Caddy/Nginx to serve static frontend files instead of Vite dev server
* **Inline Edit Discoverability** - Legend now shows "💡 Click row to edit" hint for NCS/Loggers on active nets

## Bug Fixes

* **Poll Column Not Appearing** - Fixed poll/topic columns missing from all three check-in table views (desktop, mobile, detached)
* **Poll/Topic Not Saving** - Fixed backend not saving topic_response and poll_response on check-in creation and rechecks
* **Poll Autocomplete Premature Submit** - Fixed Enter key in poll dropdown causing form submission before selection was complete
* **Beta Server Frontend Not Loading** - Fixed start.sh assuming all service mode deployments have Caddy; now uses SKIP_VITE env var
* **Timer Showing Negative Values** - Fixed countdown/duration timers showing negative values due to UTC timezone parsing issue

---

# December 7, 2025

## New Features

* **Multi-NCS Frequency Management** - Multiple NCS operators can now each claim and monitor different frequencies within the same net
* **NCS Color Coding** - Each NCS operator is assigned a unique color (orange, blue, green, purple, teal) that is used throughout the interface:
  - NCS rows in check-in list are highlighted with their assigned color
  - Frequency chips in the header show NCS colors when claimed
  - Check-in frequency chips match the color of the NCS monitoring that frequency
  - Current user's claimed frequency has a glowing highlight effect
* **Crown Icons for NCS Hierarchy** - Primary NCS (net owner) displays 👑 crown icon, secondary/additional NCS operators display 🤴 prince crown
* **NCS Frequency Claiming** - NCS operators can click a frequency chip to claim it as their monitored frequency
* **Start Net Button** - Added green play button icon with pulse animation to start nets from the Dashboard and NetView pages
* **WebSocket Broadcast for Check-in Deletion** - Deleted check-ins now disappear from all connected clients

## Bug Fixes

* **Check-in Frequency Assignment** - Fixed NCS's claimed frequency not being assigned to new check-ins (case sensitivity: "NCS" vs "ncs")
* **Available Frequencies Population** - Check-ins now include the frequency in `available_frequency_ids` when created by NCS
* **Frequency Filter Excludes NCS** - NCS operators are now always visible in the check-in list regardless of frequency filter
* **React Hooks Order Error** - Fixed page crash caused by hooks being called after conditional returns
* **Page Load Performance** - Optimized roles endpoint with eager loading to avoid N+1 database queries
* **Function Name Typo** - Fixed `getNcsColorForUser` → `getNcsColor` reference error

## Improvements

* **Dashboard Permission Checks** - Dashboard now uses `can_manage` field from API instead of fetching all net roles
* **Frequency Chip Row Styling** - Frequency chip rows now inherit NCS background color and left border from parent check-in

---

# December 6, 2025

## New Features

* **ICS-309 Communication Log Export** - Export nets in official ICS-309 format for FEMA/emergency management reporting
* **ICS-309 Toggle** - Per-net setting to enable ICS-309 mode with additional fields (Time Out, incident info)
* **Compact Check-in List View** - Alternative condensed view showing frequency chips inline with check-ins

## Improvements

* **Check-in Highlight on Net Start** - When net starts, check-in button pulses to prompt users to check in
* **Toast Notifications** - Improved feedback messages throughout the application

---

# December 5, 2025

## New Features

* **Net Templates** - Save and reuse net configurations as templates
* **Bulk Check-in** - Check in multiple stations at once
* **Search Check-ins** - Search and filter check-ins by callsign, name, or location

## Bug Fixes

* **WebSocket Reconnection** - Fixed WebSocket not reconnecting after connection loss

---

# November 2025

## New Features

* **Real-time Chat** - Live chat functionality for active nets
* **Check-in Map** - Visual map showing check-in locations (when grid square provided)
* **Location Awareness** - Auto-fill grid square based on browser geolocation
* **Custom Fields** - Configurable per-net fields beyond the standard check-in fields
* **Net Statistics** - Participation statistics and trends
* **Floating Windows** - Detachable check-in list and chat panels

## Improvements

* **Dark Mode** - System-aware dark/light theme support
* **Mobile Responsive** - Improved mobile layout for all pages
* **Offline Indicator** - Visual indicator when connection is lost

---

# October 2025

## Initial Release

* **Magic Link Authentication** - Passwordless email login
* **OAuth Support** - Google, Microsoft, GitHub login options
* **Net Management** - Create, schedule, start, and close nets
* **Multi-frequency Support** - Nets can have multiple frequencies/modes
* **Check-in System** - Full check-in workflow with status tracking
* **Role-based Access** - Admin, NCS, Logger, User, Guest roles
* **WebSocket Updates** - Real-time check-in and status updates
* **Email Notifications** - Net start notifications and closure logs
* **CSV Export** - Export check-in logs as CSV
