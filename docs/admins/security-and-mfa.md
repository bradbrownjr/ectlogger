---
title: Security, MFA, and lockouts
summary: Two-factor enrollment and reset, failed-login lockouts, session length, and recovering an admin account that has lost its authenticator.
kind: How-to
audience: Users holding the Admin role
owner: KC1JMH
revised: 2027-01-01
review_by: 2027-09-19
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/admins/security-and-mfa/
---

# Security, MFA, and lockouts

Two-factor authentication (MFA: a code from an authenticator app, on top of your password or magic link) is optional for a regular account and mandatory for an admin. This page covers what "mandatory" means, how to recover someone who's locked out, and the other settings that live on the **Security** tab alongside it.

## Why admin MFA can't be skipped

An admin can read every net and edit every user, so that account is the one most worth stealing. The requirement is checked on every admin-only action, not just at sign-in. An admin who hasn't enrolled can still sign in, but is sent to enrollment (Profile → Security) and can't reach the admin panel until they finish. An old session or a half-finished setup doesn't get in.

An enrolled admin also uses the code to switch to [admin mode](/docs/admins/users-and-roles/#admin-mode), which turns off after 15 minutes without activity. A wrong code there counts toward the failed sign-in alerts below, the same as one at sign-in.

Enrollment itself (scanning a QR code into an authenticator app, confirming the first code, and saving the one-time backup codes) happens on each person's own Profile → Security tab, not here; [signing in](/docs/operators/signing-in/) is the page to send someone who asks how. This page is about what happens when that goes wrong for someone else.

## Resetting someone's two-factor authentication

If a person loses their phone or their authenticator app, they can't get back in with their old codes, and each backup code works once. Reset it for them from the Users tab: find their row and click the two-factor reset icon (only shown for accounts that currently have MFA enabled). They'll need to enroll again from scratch the next time they sign in.

<figure>
  <img src="/docs/img/admins/user-row-actions.png"
       alt="A row in the admin Users table for Alex Reed, W1PINE, ending in seven action icons, four of them outlined in red: the pencil (Edit User), the clock with an arrow around it (Show activity), the circle with a slash (Ban), and the key (Reset password). The merge arrow, the stopwatch and the trash can are not outlined.">
  <figcaption>Reset password is the key. The two-factor reset sits right after it, on any row where MFA is enabled. Edit User and Ban are covered in Users and roles.</figcaption>
</figure>

An admin can't use the reset on their own account; that would make the requirement meaningless.

<figure>
  <img src="/docs/img/admins/self-mfa-reset-disabled.png"
       alt="The admin's own row in the Users table, with the two-factor reset icon outlined in red and greyed out because it is disabled.">
  <figcaption>An admin can reset anyone else's two-factor authentication from this table, but never their own. Ask another admin, or see the recovery path below if none is available.</figcaption>
</figure>

## If the locked-out admin is the only admin

Ask another admin to reset it from the Users tab as above. If there is no other admin account, someone with server access runs `backend/scripts/reset_admin_mfa.py` with that admin's callsign or email. This can't be done from a browser. See [self-hosting](/docs/self-hosting/) if that's not you.

## Resetting a password

The same Users tab row has a **Reset password** icon, for someone who's locked out and can't retrieve a magic link either (email down, wrong address on file, and so on). It generates a one-time temporary password shown to you once (pass it along over a channel other than email if email is the problem). The person is told their password changed, but not what it is. They should set their own from Profile → Security.

## Failed-login lockouts

Five wrong password attempts in a row locks that account out for 15 minutes. The threshold is fixed in the software and can't be changed from this tab. It works alongside the IP-level protection below.

## Security alerts

The **Security Alerts** card sends email when the [activity log](/docs/admins/activity-log/) shows trouble. Each kind has its own switch and its own numbers, and each goes out at most once per account per period, so repeated attempts on an account don't flood anyone's inbox.

- **Failed sign-in alerts** — when an account collects this many wrong passwords or two-factor codes within this many minutes, its owner and every admin get an email listing each attempt with its time, internet address, approximate location, and browser. The default is 5 within 15 minutes, matching the lockout above. A wrong two-factor code alerts on the first one, because whoever typed it had the right password. The owner's copy tells them what to do if it wasn't them. The admin's copy links to that account's activity.
- **Muted-by-others alerts** — when this many different people have muted one station in chat within this many days, every admin gets an email. The default is 3 within 30 days. Both kinds of mute count: a participant muting a station for themselves, and Net Control muting one for everyone. The muted station is never told. The email and the activity log give the count and the nets for personal mutes, never who.

Click **Save Settings** on the card to apply changes.

## Fail2Ban status

If the server this instance runs on has Fail2Ban configured, its status shows here: whether it's installed and running, how many IPs are currently banned, and a manual **Unban** for any of them. The actual ban thresholds (how many failed attempts, over what window, for how long) are set in a server configuration file, not on this tab. See [self-hosting](/docs/self-hosting/) to change them.

## Session length

<figure>
  <img src="/docs/img/admins/security-session-settings.png"
       alt="The Session Settings card on the Security tab, showing the session lifetime field in days and the &quot;Rolling renewal&quot; switch outlined in red.">
  <figcaption>Changes apply to sessions issued from this point on; anyone already signed in keeps the expiry they were issued.</figcaption>
</figure>

Set how many days a signed-in session lasts before someone has to sign in again, and whether **rolling renewal** is on. When it is, a session with less than a week left refreshes on the next request, so someone using the app is not signed out mid-net. Changing either setting affects only sessions issued from then on; nobody already signed in is affected until they sign in again.

## Also on this tab

Four more controls are on the Security tab:

- **Sign in with Google, Microsoft and others** — sign-in buttons for Google, Microsoft, or another OpenID Connect provider. Setting one up has its own page: [Sign in with Google, Microsoft and others](/docs/admins/sign-in-providers/). A provider sign-in doesn't ask for the six-digit code, but switching to admin mode still does.
- **Profile photos (Gravatar)** — turns off third-party avatar lookups. When it's off, no browser on this instance ever contacts gravatar.com; everyone without an uploaded photo just gets their initials instead. Uploaded profile photos keep working either way. Turn it off on an isolated or restricted network, such as an emergency operations center or agency network, where outbound contact to a public third party isn't wanted.
- **Callsign lookup (HamDB.org)** — fills in the name and town of a station ECTLogger has nothing saved for, from [HamDB.org](https://hamdb.org), a free callbook of public license records. It's off until you turn it on. Within a day of that, the server downloads HamDB.org's callbook file (about 40 MB, 125 MB on disk) and looks there first. It checks for a newer file once a week. A callsign the file doesn't have, such as a license issued this week, is sent to HamDB.org; nothing else is. Street addresses are never kept or shown. No account or key is needed. If HamDB.org is slow or down, check-ins carry on without it. The file isn't included in backups, since the server can download it again.
- **Schedule and team creation limits** — minimum account age, minimum number of nets checked into, and a daily cap, all for who may create a schedule or start a team. This covers every schedule type, including the one-time occurrence the dashboard's **+** button creates when someone starts a net. The daily cap counts schedules and teams separately. Admins bypass all three in admin mode; the per-account early-access override in [Users and roles](/docs/admins/users-and-roles/#early-access-to-schedule-creation) bypasses only the age and participation requirements, never the daily cap.

## Not here

Enrolling in MFA, replacing a lost authenticator (while you still have access), or turning MFA on or off for your own non-admin account all happen from your own Profile → Security tab, not the admin panel.
