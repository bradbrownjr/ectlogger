---
title: Administrators
summary: The admin panel of a running instance: who gets in, what the check-in forms ask for, and what the whole site looks like.
kind: Explanation
audience: Users holding the Admin role
owner: KC1JMH
revised: 2026-12-25
review_by: 2027-09-18
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/admins/
---

# Administrators

This path is for whoever holds the **Admin** role on an ECTLogger instance. Everything here happens in the admin panel, in a browser.

"Administrator" can mean two different people: the club member who was made an admin to add members and set up a spotter-number field, and the person who owns the server. If you are the second one, you want [self-hosting](/docs/self-hosting/), which covers installation, deployment, email, logging, and hardening.

## What an admin can do that nobody else can

- See and edit every user, and change what role they hold
- See every net on the instance, including ones they have no part in
- Define the custom check-in fields that nets can ask for
- Maintain the shared frequency list everyone builds nets from
- Set the instance's logo and default color theme
- Put a banner across the top of the site for everyone
- Set the security policy: lockouts, session length, and what MFA is required for
- Let people sign in with Google, Microsoft or another OpenID Connect provider
- Decide which traffic form types the instance offers
- Schedule encrypted backups of the whole instance and send copies off-site
- Get a weekly email about known security advisories in the packages the site runs
- See who deleted, cancelled, or changed a net, schedule, or account, and from what address
- Post live training sessions that show in everyone's Help menu

## Two things to know before you start

**Admins must have two-factor authentication.** It is optional for everyone else. It is checked on every admin-only action, not just at login. An admin account without MFA enrolled can sign in but cannot reach the admin panel until it finishes enrolling. [Security, MFA, and lockouts](/docs/admins/security-and-mfa/) covers enrollment and what to do when somebody is locked out of their authenticator.

**Being an admin does not make you Net Control.** The global Admin role and the per-net roles are separate. An admin can see and, where necessary, take over a net, but the person actually running tonight's net holds the NCS role for that net alone. The full grid is in [roles and permissions](/docs/reference/roles-and-permissions/).

## The pages

**[Users and roles](/docs/admins/users-and-roles/)** — The user list, inviting people, what each global role can do, promoting and demoting, and what happens to somebody's history when their account changes.

**[Custom check-in fields](/docs/admins/custom-fields/)** — Adding a field for a spotter number, a weather observation, or anything else a net needs to collect, and making it available for nets to require.

**[Shared frequencies](/docs/admins/frequencies/)** — The instance-wide list of repeaters, simplex frequencies, and talkgroups that net creators pick from, so everyone spells the same repeater the same way.

**[Branding and themes](/docs/admins/branding-and-themes/)** — The logo and the default color theme, and what individual users can override for themselves.

**[The maintenance banner](/docs/admins/maintenance-banner/)** — Telling everyone the site is about to go down, and the difference between that and the update notice a user sees after a deploy.

**[Security, MFA, and lockouts](/docs/admins/security-and-mfa/)** — MFA enrollment and reset, failed-login lockouts, session length, and recovering an admin account that has lost its authenticator.

**[Sign in with Google, Microsoft and others](/docs/admins/sign-in-providers/)** — Adding a Google, Microsoft or other OpenID Connect sign-in button, registering it with the provider, and which account a sign-in reaches.

**[Traffic handling settings](/docs/admins/traffic-settings/)** — Which formal message types the instance offers, and defining a custom RRI strip type once so every net can use it.

**[The contact directory](/docs/admins/contacts/)** — The callsign directory the app builds as stations check in, what it is used for, and what it holds.

**[Backups](/docs/admins/backups/)** — Setting the backup passphrase, the schedule, and off-site copies, and checking or downloading a backup.

**[The weekly dependency check](/docs/admins/dependency-check/)** — The Monday email about known security advisories in the packages the site runs, and what to do with each kind.

**[The activity log](/docs/admins/activity-log/)** — Who deleted, cancelled, or changed a net, schedule, or account, every sign-in and failed attempt, and from what address.

**[Training sessions](/docs/admins/training-sessions/)** — Posting a live training session so it shows in everyone's Help menu, and who can see its online meeting link.

**[Supporting a team in admin mode](/docs/admins/teams-support/)** — What an admin can read of a team's roster in admin mode, what is written to the activity log, and what an admin can never do.

**[Text messages](/docs/admins/texting/)** — Connecting a Twilio account, registering a phone number, and choosing which teams can text their members.

**[The Support page](/docs/admins/support-page/)** — Opening a public page that says what the site costs to run and links to your Ko-fi page.

## Not here

Everything about a specific net or schedule belongs to whoever manages it, not to you, and lives in [net managers](/docs/net-managers/). Server installation, restoring a backup, and TLS are in [self-hosting](/docs/self-hosting/).
