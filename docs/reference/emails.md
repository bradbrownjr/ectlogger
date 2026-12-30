---
title: Emails we send
summary: Every message ECTLogger sends, what triggers it, who gets it, and how to stop getting it.
kind: Reference
audience: Everyone
owner: KC1JMH
revised: 2026-12-30
review_by: 2027-09-19
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/reference/emails/
---

# Emails we send

Most of these respect two layers of preference: the "Enable email notifications" master switch in Profile settings that silences everything below it, and a per-message toggle for the optional ones. A few are operational and go out regardless of the per-message toggle; each row says which.

Only sign-in links, address confirmations, and a test you request are sent to a blocked address. See [If our email to you is blocked](/docs/operators/account-and-profile/#if-our-email-to-you-is-blocked).

## Account and access

<div class="table-scroll" markdown="1">

| Email | Trigger | Recipients | To stop it |
|---|---|---|---|
| Magic link | You request one on the sign-in page | The address you entered | Nothing to turn off — it's how you sign in. |
| Password changed | You change your own password, or an admin resets it for you | Every address on the account, backups included | Nothing to turn off — a security notice, sent regardless of your email preferences. |
| Confirm your new email | You ask to change your sign-in email from Profile > Security | The new address | Nothing to turn off. The link works for 24 hours, and nothing changes unless it is opened. |
| Email changed | Your sign-in email changes, by your own confirmed request or by an admin | Both the old and the new address, and your backup addresses | Nothing to turn off — a security notice, sent regardless of your email preferences. |
| Confirm your backup email | You add a backup email from Profile > Security | The address being added | Nothing to turn off. The link works for 24 hours, and nothing is added unless it is opened. |
| Sign-in addresses changed | A backup email is added, removed, or made primary, or an admin merges another account into yours | Every address on the account, and an address that was just removed | Nothing to turn off — a security notice, sent regardless of your email preferences. |
| Failed sign-ins | Several wrong passwords for an account in a short time, or one wrong two-factor code (numbers set on the admin Security tab). At most once per account per period. | Every address on the account, and every admin | An admin can turn the alert off for the whole instance; there is no per-person switch, since it's a security notice. |
| Station muted by several people | That many different people have muted one station in chat within the period set on the admin Security tab | Every admin. Never the muted station | An admin turns it off on the Security tab |
| New account asked for a callsign | An account tried to save a primary callsign that another account already holds, usually the same operator signed up with a second address. At most once a day per account. | Every admin. The operator is never shown the other account's address | Nothing to turn off |
| Team invitation | A schedule's manager or co-manager adds you to its staff by callsign and gives your email address, or sends the invitation later | The address they entered | Nothing to turn off, since you have no account yet. Each manager can send at most 25 invitations a day, and one address gets at most 3 a day. |
| Callsign joined the team | An operator on your schedule's team by callsign takes over that spot, by signing in with the address you invited or because a co-manager linked them | The schedule's manager | Sent regardless of your email preferences, so you always know who took a spot |
| Check this sign-up | Someone signs up with a callsign on your team without signing in at an address you invited, so nothing is handed over until you link them. Sent once per person and schedule. | The schedule's manager | Sent regardless of your email preferences, as above |

</div>

## Teams

These come from a team's roster, not from a net or a schedule, and they are not the same as the schedule emails named "Team invitation" and "Check this sign-up" above. Unless the last column says so, they aren't affected by the **Enable email notifications** switch, because each one answers something a person did on a team.

<div class="table-scroll" markdown="1">

| Email | Trigger | Recipients | To stop it |
|---|---|---|---|
| New application for *team* | Someone sends an application. A saved draft sends nothing. The email names the applicant and links to the applications list | Each of the team's administrators, at their sign-in address. An address set for the team is used instead if it is one of the addresses on their account | Nothing in your preferences turns it off. It stops when you are no longer a team administrator of that team |
| Your application to *team* was approved | A team lead approves your application. It names your next step and links to the team page | The sign-in address of the person who applied | Nothing to turn off |
| Your application to *team* | A team lead declines your application. It says the team did not approve it and gives no reason. It links to the team page only when the team is listed | The sign-in address of the person who applied | Nothing to turn off |
| *Lead* invited you to join *team* | A team lead invites someone on the roster who has no account, one at a time or with [Ask to update](/docs/team-leads/the-roster/#ask-members-to-update-their-records). The link works once and expires after 14 days. Replies go to the lead | The address on the roster record, or the one the lead typed, which need not be one you sign in with | Ignore it, and the link expires. A lead can cancel it sooner. One person can send 250 a day to addresses on their rosters and 25 to others, and one mailbox gets 3 a day |
| Please check your *team* record | A team lead asks you to check your record. Replies go to the lead | Trainees, active members and reserves with a linked account, at the address the team uses for them | The master switch, or the link in the email. A lead can ask at most once a day |
| Account to confirm on *team* | Someone used an invite but signed in with a different address from the one it went to, so a lead has to decide | Each of the team's administrators, at the same address as above | Nothing in your preferences turns it off. It stops when you are no longer a team administrator of that team |
| *Team*: *activity*, Thu, Dec 3 at 7:00 PM | A [planned activity](/docs/team-leads/activities/#plan-an-activity) starts within 24 hours | Everyone on the team with a linked account, except those who chose **Can't make it** | Profile setting "Planned team activities" (on by default), the link in the email, and the master switch |
| *Team*: Can you make it? *activity* | Seven days before a planned activity, when whoever planned it chose [**Ask who's coming**](/docs/team-leads/activities/#see-whos-coming) | Same as above | Same as above |
| *Team*: Moved, New place, Cancelled or Back on: *activity* | A planned activity people knew about was changed | Same as above | Same as above |
| *Team*: Deployment: *title* | A [deployment](/docs/team-leads/deployments/) that includes you opens. An exercise starts with EXERCISE | The people on it with a linked account | Profile setting "Team deployments" (on by default), the link in the email, and the master switch |
| *Team*: Deployment changed, or Deployment closed: *title* | A change to it needs a new answer, or it is over | The people on it. For a close, those who were emailed about it before | Same as above |
| *Team*: *subject* | A team or its section sends an [announcement](/docs/team-leads/announcements/). It has the whole message. An exercise starts with EXERCISE | The people it was sent to who have a linked account | Profile setting "Team announcements" (on by default), the link in the email, and the master switch |
| *Net* in 15 minutes, 7:00 PM Eastern time | A net on one of your team's [incidents](/docs/team-leads/incidents/#get-reminded-before-each-net) is about to start. An exercise starts with EXERCISE | The kinds of member and units the team lead chose, and anyone who asked for their own. Each needs a linked account | **Don't remind me** on the incident's page, and the master switch. The team's reminders also follow "Team deployments" and the link in the email |
| *Team*: *month* report to review | An ARES team's month is over and its [monthly report](/docs/team-leads/monthly-report/#review-it-and-mark-it-as-submitted) isn't marked as submitted. Once a week until it is | Each of the team's administrators, at their sign-in address | The team's setting **Email administrators when a monthly report is waiting**, or your **Enable email notifications** switch |
| *Team* will be deleted on *date* | An administrator of the team [set it to be deleted](/docs/team-leads/setting-up-a-team/#delete-a-team) | Each of the team's administrators, at their sign-in address | Nothing to turn off. It is sent regardless of your email preferences. |
| *Team*: a request for a new administrator | A member [asks for one](/docs/team-leads/setting-up-a-team/#when-the-administrators-cant-act). It names who asked and who they proposed, not the reason | The team's administrators, the site's administrators, and the administrators of the section team it is linked to | Nothing to turn off |
| *Team* has a new administrator, or your request for a new administrator | That request is approved or declined | On approval, the team's administrators and the person who asked. On a decline, the person who asked | Nothing to turn off |

</div>

See [Applications](/docs/team-leads/applications/) and [Invites and account links](/docs/team-leads/invites-and-account-links/) for what each one leads to.

## Net lifecycle

<div class="table-scroll" markdown="1">

| Email | Trigger | Recipients | To stop it |
|---|---|---|---|
| Net starting | The first moment a net becomes visible to check into — a human opening its lobby, or it going live directly. An automatically opened lobby stays silent until a person confirms the net is happening. Names the NCS on duty, as the reminders do | The net's manager, plus every subscriber to that schedule | Profile setting "Net start notifications" (on by default), and the master switch. |
| Net closure log | 5 minutes after the net closes, or sooner if net control clicks **Send now** or archives the net. Not sent if the close is [undone](/docs/net-control/closing-the-net/#in-the-first-5-minutes) | The net's manager, every subscriber to that schedule, and every active NCS, Logger, and Relay on that specific net, so running a net you never subscribed to still gets you the log. Also the net's [distribution list](/docs/net-managers/distribution-list/), if it has one, with contact details hidden | Profile setting "Net close notifications (with log)" (on by default), and the master switch, checked per recipient |
| Net log, sent again | Net control chooses **Email log again** on a closed net | The person who chose it, or everyone who gets the closure log, or the net's distribution list, as they picked | Nothing to turn off. **Me** is sent even with "Net close notifications (with log)" off, since you asked for it |
| Net log waiting to be sent | Once a day while a net closed with **Finish the log later** still hasn't sent its log | The net's manager, the schedule's manager and co-managers, and whoever closed it | Send the log. The master switch also stops it |
| Who ran this net? | Auto-close closed a net with nobody recorded as NCS, and held its log | The same people as the reminder above, once | Send the log and choose who ran it. If nobody does within 24 hours, the log goes out with NCS: Not recorded |
| Check-out times to confirm | A net closed with a station that has more than 12 hours and [no recorded check-out](/docs/net-control/closing-the-net/#check-out-times), and its time wasn't confirmed at the close. Sent once for each net, never for a demo net | Whoever closed the net, the net's manager, and the schedule's manager | Fill in every station listed when you close the net. The master switch also stops it |
| Duty reminder (NCS) | 24 hours and 1 hour before your scheduled rotation slot | The rotation member on duty for that occurrence | The master switch only; there is no separate toggle |
| Duty reminder (staff) | 1 hour before a net from a schedule you're active staff on, whether or not you've separately subscribed. Names the NCS on duty (see below) | Every active staff member for that schedule, skipped if you already got the NCS or subscriber reminder for the same net | The master switch only, same reasoning as the NCS reminder |
| Subscriber reminder | 1 hour before a net you've subscribed to, if you opted into reminders specifically. Names the NCS on duty (see below) | Subscribers with the reminder preference on | Profile setting "Net reminder (1 hour before)" (off by default; subscribing to a schedule does not turn it on), and the master switch |
| Distribution list reminder | A net with a distribution list is a day or less from its start time. Once per net | The net's distribution list | The net's manager clears the address in **Edit Net** or **Edit Schedule** |
| Duty roster changed | The pre-assigned NCS for an upcoming, not-yet-started net changes because the rotation roster was edited | Both the previously-assigned and the newly-assigned operator | Sent regardless of your email preferences |
| Net cancelled | A specific date on the schedule is marked cancelled with no replacement NCS | The operator who would have been on duty, plus every subscriber to that schedule | Sent regardless of your email preferences |

</div>

The closure log arrives as a full ICS-309 form if the net itself has ICS-309 enabled, or if you personally prefer ICS-309 ("Use ICS-309 format" in Profile settings, off by default) even when the net doesn't — otherwise it's the plain check-in log. The plain log lists the net's frequencies in its summary at the top. Only a net with more than one adds columns for the frequency each station checked in on and the ones they could reach; on a one-frequency net those would repeat the summary on every row, so the attached spreadsheet carries it instead.

**Subjects carry the net's date**, so each week's email for a weekly net is its own conversation in your mail app. The date is the day the net is on in its schedule's time zone (a net with no schedule uses its manager's time zone, or UTC):

<div class="table-scroll" markdown="1">

| Email | Subject |
|---|---|
| Net starting | Net Active: *net* - Thu, Dec 3 |
| Net closure log | Net Log: *net* - Thu, Dec 3, or ICS-309 Communications Log: *net* - Thu, Dec 3. After a net is [reopened](/docs/net-control/closing-the-net/#if-you-closed-one-by-mistake) and closed again, it starts with Corrected |
| Net log waiting to be sent | Net log waiting to be sent: *net* - Thu, Dec 3 |
| Who ran this net? | Who ran *net* - Thu, Dec 3? |
| Check-out times to confirm | Check-out times to confirm: *net* - Thu, Dec 3 |
| Duty reminder (NCS) | NCS Reminder: *net* - Thursday, December 03, 2026 |
| Duty reminder (staff) | NCS Reminder: *net* starts in 1 hour - Thu, Dec 3 at 07:00 PM |
| Subscriber reminder | Reminder: *net* starting soon - Thu, Dec 3 at 07:00 PM |
| Distribution list reminder | Reminder: *net* - Thursday, December 03, 2026 at 07:00 PM EST |
| Duty roster changed | NCS Schedule Correction: *net* - Thursday, December 03, 2026 |
| Net cancelled | Net Cancelled: *net* - Thursday, December 03, 2026, or NCS Duty Cancelled for the operator on duty |

</div>

**Who "NCS on duty" names**, in the reminders and the net starting email: whoever has taken NCS on that net. If nobody has yet, a schedule with nobody but its manager on its staff list and NCS rotation names the manager, since nobody else can take it. Any other schedule names nobody until someone takes NCS, and the line is left out.

## Traffic handling

Only relevant on a net with [traffic](/docs/reference/glossary/) enabled.

<div class="table-scroll" markdown="1">

| Email | Trigger | Recipients | To stop it |
|---|---|---|---|
| Traffic reminder | Escalating: while you're still holding a piece of formal traffic, at intervals set by its precedence — Emergency at 1h/4h/12h held, Priority at 4h/12h/24h, Certified at 12h/24h/48h, Routine/Welfare at 24h/72h/168h. A message carrying an HXB(n) handling instruction ignores the precedence ladder entirely and gets one reminder instead, at half of the HXB deadline. | Whoever currently holds the message | Profile setting "Traffic reminders" (on by default), and the master switch |
| HXB final notice | A message carrying an HXB(n) handling instruction (an expiration time) reaches that deadline | Whoever currently holds the message | Same as above |
| Weekly stale traffic digest | Once a week, only for a schedule that opted into the digest, if it has traffic that's gone stale | The schedule's manager and active co-managers | Same as above |

</div>

## Digests and feedback

<div class="table-scroll" markdown="1">

| Email | Trigger | Recipients | To stop it |
|---|---|---|---|
| What's New digest | Daily at 8 AM, if anything shipped the day before | Everyone who opted in | Profile setting "What's New emails" (off by default), and the master switch |
| Feedback notification | Someone submits Submit Feedback from the Help menu | Every admin account | Not something the submitter receives or can opt out of — it's the copy that reaches the people who can act on it |

</div>

See [Getting help](/docs/about/getting-help/) for what Submit Feedback sends, and [Roles and permissions](/docs/reference/roles-and-permissions/) for who counts as staff, manager, or co-manager above.
