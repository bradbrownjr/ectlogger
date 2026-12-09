---
title: Supporting a team in admin mode
summary: What an administrator of the site can see of a team's roster in admin mode, what is written to the activity log, and what an administrator can never do to a team.
kind: How-to
audience: Users holding the Admin role
owner: KC1JMH
revised: 2026-12-09
review_by: 2027-12-09
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/admins/teams-support/
---

# Supporting a team in admin mode

A team's roster holds people's phone numbers and addresses, and the team's own leaders decide who sees it. The Admin role gives you **no access to a team by itself**. A team that you aren't on, and aren't a leader of, is as closed to you as to any other user until you open [admin mode](/docs/admins/users-and-roles/#admin-mode). That keeps a club's roster from being read by whoever happens to hold the Admin role on the instance.

Admin mode is for helping a team that asks. Someone can't open their record, the last administrator left, a record looks wrong. It gives you a read-only view of the team for as long as admin mode is on.

## What you can see

Open the team from **Teams** in the top bar. The list shows the teams that chose to be listed. To reach a hidden team, open its address directly. In admin mode you can read:

- The team's page, with its member count and the section it reports to.
- The **Roster** and every record on it, in every stage, with the fields a team administrator would see, including the staff note and a former member's disposition. Invites are not shown.
- The team's **History** tab, under **Manage**.
- A member's request for a change to their stage, title or unit number.

Applications, settings and permissions have no tab for you. The **Manage** page shows only **History**.

## What you can never do

Admin mode never writes. You can't edit a record, add a person, change a setting, give or take away a permission, approve an application, send an invite, or archive a team. Those stay with the team's own administrators. If a team has lost its last administrator, you can't appoint one from here.

You can't download anything. Both roster exports and **Download my record** refuse with "Leave admin mode to download a record." The roster is read on screen only.

## What is written down

Each time you read a team's records in admin mode, ECTLogger adds a row to the [activity log](/docs/admins/activity-log/): the event **Team records viewed in admin mode**, with your name, the team, what you looked at (such as the team page, the roster or the history), and the time. The team's leaders can't see these rows. Only administrators can.

Two reads don't write a row. One is a read you could make without admin mode, such as a team page you're a member of or a listed team's public page. The other is the **Teams** list.

The team's own History tab shows nothing of your reading, and it shows nothing of your writing either, since you can't write.

## Other team events in the log

These events show up in the activity log under **Teams**, whoever caused them: a team created, archived or restored, a permission granted or revoked, a section link requested, accepted, declined or ended, a team application approved, and a team member's stage changed.

## When an account is deleted or merged

Deleting an account doesn't remove its roster records. Each stays on its team as a record with no account, with the person's name and callsigns copied onto it, and the team's history notes it. Merging two accounts that were on the same team unlinks the account that goes away and leaves its record, so the team's leaders see two records and can pick one. See [When someone signs up twice](/docs/admins/users-and-roles/#when-someone-signs-up-twice). The leaders sort out which record to keep. [Invites and account links](/docs/team-leads/invites-and-account-links/) covers that side.

## Not here

Running a team's roster is the [team leads](/docs/team-leads/) path. What each team permission allows is in [Roles and permissions](/docs/reference/roles-and-permissions/#teams).
