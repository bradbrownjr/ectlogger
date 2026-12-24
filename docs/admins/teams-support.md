---
title: Supporting a team in admin mode
summary: What an administrator of the site can see of a team's roster in admin mode, what is written to the activity log, what an administrator can never do to a team, and keeping the shared library of public references.
kind: How-to
audience: Users holding the Admin role
owner: KC1JMH
revised: 2026-12-23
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
- The **Roster** and every record on it, in every status, with the fields a team administrator would see, including the staff note and a former member's disposition. Invites are not shown.
- The team's **History** page, under **Manage**. Rows about library items and radio plans don't name the item or plan, since it might be a draft or a **Staff** item.
- A member's request for a change to their status, title or unit number.

- The team's **Library**, limited to **Public** and **Members** items. A draft and a **Staff** item stay hidden from you, as they are from any member.

Applications, settings and permissions have no tab for you. The **Manage** page shows only **History**.

## What you can never do

With one exception, below, admin mode never writes. You can't edit a record, add a person, change a setting, give or take away a permission, approve an application, send an invite, or archive or delete a team. Those stay with the team's own administrators. You can't choose a new administrator for a team yourself. A member has to ask.

You can't download anything. Both roster exports and **Download my record** refuse with "Leave admin mode to download a record." The roster is read on screen only.

## Approve a new team administrator

When a team's administrators can't act, a member can [ask for a new one](/docs/team-leads/setting-up-a-team/#when-the-administrators-cant-act). You are emailed, and in admin mode the request shows at the top of the **Teams** page.

1. Check with someone outside ECTLogger, such as the section's leaders or the agency the team serves.
2. In admin mode, open the team and read the request.
3. Click **Approve** or **Decline**.

The team's own administrators have 7 days to answer first. To approve it sooner, say why under **Why it can't wait**. The reason is kept in the team's history and the activity log. If the team has no administrator who can sign in, there is no wait.

Approving gives that one person the team administrator permission. It takes nothing from anyone, and gives you no access to the team.

## What is written down

Each time you read a team's records in admin mode, ECTLogger adds a row to the [activity log](/docs/admins/activity-log/): the event **Team records viewed in admin mode**, with your name, the team, what you looked at (such as the team page, the roster or the history), and the time. The team's leaders can't see these rows. Only administrators can.

Two reads don't write a row. One is a read you could make without admin mode, such as a team page you're a member of or a listed team's public page. The other is the **Teams** list.

The team's own History page shows nothing of your reading, and it shows nothing of your writing either, except a request you answered.

## Keeping the shared library

The shared library is a list of public documents from other organizations, such as ARRL's ARES Plan or FEMA's ICS review document. Each entry is a link, never a copy. Anyone can read the list, signed out too: it is under **Library** at the top of the **Teams** page, where it can be searched, narrowed by program (ARES, CERT, ICS and so on) and read 25 entries to a page. Each team can pin entries to its own [library](/docs/team-leads/library/). Only a site administrator in admin mode changes the list. A regular account, and an admin whose admin mode is off, sees no buttons.

ECTLogger comes with a starting list. At each start it adds any entry it ships that isn't in the table yet, and never changes one that is. An entry you edit stays as you left it, and an entry you retire stays retired.

### Add an entry

1. Switch to admin mode, open **Teams**, and click **Library**.
2. Click **Add a reference** at the bottom right.
3. Fill in **Title**, **Published by** and **Web address**, which must start with `http://` or `https://`. Choose the **Category** and any **Applies to** tags (ARES, RACES, AUXCOMM, CERT, SKYWARN, ICS, US, Canada, Maine, New Hampshire).
4. Add the **Edition**, the **Published** date and a **Description** if the document states them. **Checked** is the day someone last confirmed that the link and the edition are right.
5. Leave **Status** as **Current**, and click **Save**.

### Change an entry

Click **Edit** on the entry. When a link stops working, set **Status** to **Link not working**. When a newer edition replaces it, add the newer one as its own entry, then edit the old one: set **Status** to **Replaced by a newer one** and choose the newer entry. Each shows a tag with that status, and the replaced one links to the newer document. If someone else saved first, the form tells you and offers **Reload**.

### Retire an entry

Click **Retire** on the entry and confirm. A retired entry leaves the shared list and can't be pinned again. A team that had already pinned it still shows it, tagged "No longer in the shared library". A retired entry can't be edited or brought back from the app, so use **Status** instead when a document is only out of date.

### What is logged

Adding, changing and retiring an entry each write a row to the [activity log](/docs/admins/activity-log/) under **Shared library**. A change names the fields that changed, not their values, since the entries are public. The team's History page doesn't show them.

## Other team events in the log

These events show up in the activity log under **Teams**, whoever caused them: a team created, archived, restored, set to be deleted or deleted, a permission granted or revoked, a section link requested, accepted, declined or ended, a team application approved, and a team member's status changed.

## When an account is deleted or merged

Deleting an account doesn't remove its roster records. Each stays on its team as a record with no account, with the person's name and callsigns copied onto it, and the team's history notes it. Merging two accounts that were on the same team unlinks the account that goes away and leaves its record, so the team's leaders see two records and can pick one. When both records are Trainee, Active or Reserve, permissions on the record left behind move to the one the person keeps; otherwise they are taken away. See [When someone signs up twice](/docs/admins/users-and-roles/#when-someone-signs-up-twice). The leaders sort out which record to keep. [Invites and account links](/docs/team-leads/invites-and-account-links/) covers that side.

## Not here

Running a team's roster is the [team leads](/docs/team-leads/) path. What each team permission allows is in [Roles and permissions](/docs/reference/roles-and-permissions/#teams).
