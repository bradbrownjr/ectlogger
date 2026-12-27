---
title: Users and roles
summary: Inviting people, editing an account's identity and role, undoing a callsign someone claimed that isn't theirs, and banning, resetting, or deleting an account.
kind: How-to
audience: Users holding the Admin role
owner: KC1JMH
revised: 2026-12-26
review_by: 2027-09-22
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/admins/users-and-roles/
---

# Users and roles

The Users tab (Admin panel → **Users**) lists every account on the instance: name, callsign, email, role, whether they're active or banned, when they were last seen, and when they signed up. It refreshes itself every 30 seconds. Filter by typing into the box above the table, and sort any column by clicking its header.

Above the list, **Net toolbar** counts people active in the last 90 days.
It shows how many use the earlier toolbar, switched back to the new toolbar,
or never switched. The counts cover active accounts. Signed-out visits are left out.

## The four roles

Every account holds exactly one global role, shown as a colored chip in the Role column.

- **Admin** — full access to this panel, and the only role that requires two-factor authentication (see [Security, MFA, and lockouts](/docs/admins/security-and-mfa/)). An admin can see every net on the instance, but seeing a net is not the same as running it — see "Admin and net control" below.
- **User** — the default. Anyone who registers, or is invited without picking a different role, gets this. A User can create nets and schedules, check into nets, and do everything an operator does.
- **NCS** — assignable from the Edit User dialog, but nothing in the app checks this global role. It doesn't grant control of any net. Net Control authority is per net (the NCS role on a specific net, assigned there, not here); see [Roles and permissions](/docs/reference/roles-and-permissions/). Treat the global NCS role as a label, not a permission.
- **Guest** — also assignable here, and also not checked anywhere. Picking it changes the chip color and nothing else. It is not a *guest check-in*, which is a station logged into a net with no account, covered in [The contact directory](/docs/admins/contacts/).

Because NCS and Guest don't gate anything, the choice that matters is Admin or User: promote someone to Admin when they need this panel, and leave everyone else as User.

<figure>
  <img src="/docs/img/admins/change-role-dialog.png"
       alt="The Edit User dialog, open for W1PINE, showing the Name, Callsign, and Email fields (each with its own padlock icon) followed by the rest of the profile fields and the Role picker.">
  <figcaption>Every profile field, and the role, live in one dialog. Changing the email is how you recover an account that lost access to the address it signed up with; both the old and new address get notified. The padlock on each field stops the person from changing it themselves afterward.</figcaption>
</figure>

To edit someone's profile or role: click the pencil icon in their row, make your changes, and save. The dialog shows every field the person can set on their own Profile page: name, callsign, email, GMRS callsign, additional callsigns (one line, separated by commas), default location, SKYWARN spotter number, and website. Role changes take effect immediately.

This is also the recovery path for an account that lost access to the email it signed up with, since that's the address magic-link sign-in goes to: put in the new address here and the person can sign in there instead. Both the old and new address get a notification email, so if you edit the wrong account by mistake, its owner finds out. Editing a callsign here works the same as the person changing it themselves from Profile — see the note on that below. Every field, role, or lock change made from this dialog is recorded in the [activity log](/docs/admins/activity-log/), with who made it, when, and the old and new value.

Every field has its own padlock. Locking one stops the person from changing that field themselves from their own Profile page, where it shows greyed out as "Locked by an administrator". Use it after fixing something (a name that wasn't a name, a link where a spotter number belongs) so it isn't typed back in. It doesn't stop you from editing that field as an admin, and locks are independent: lock just the spotter number and leave everything else editable. The padlock on Email stops the person changing their sign-in email from Profile > Security; [signing in](/docs/operators/signing-in/) covers how they do that when it's unlocked.

<figure>
  <img src="/docs/img/admins/user-row-actions.png"
       alt="A row in the admin Users table for Alex Reed, W1PINE, ending in seven action icons, four of them outlined in red: the pencil (Edit User), the clock with an arrow around it (Show activity), the circle with a slash (Ban), and the key (Reset password). The merge arrow, the stopwatch and the trash can are not outlined.">
  <figcaption>Edit User, Show activity, and Ban are covered here. Reset password, and the two-factor reset that sits after it on accounts with MFA, are covered in Security, MFA, and lockouts.</figcaption>
</figure>

## Admin and net control

Admin is a global role; NCS, Logger, and Relay are per-net roles held on one net at a time. An admin doesn't automatically show up as NCS on anyone's net, and doesn't need to, because an admin can already open any net and act on it when necessary. Don't promote someone to Admin just so they can run a specific net; that's what the schedule's own staff list and rotation are for. See [Roles and permissions](/docs/reference/roles-and-permissions/) for the full picture.

## Inviting a new user

Click the **person-plus** button (bottom right). Email is required; name, callsign, and role are optional, and the person can fill in their own name and callsign later. New accounts sign in with a magic link sent to that email, with no password to set up. They can add a password of their own later from Profile → Security, as a fallback for when email delivery is down.

If the person has already checked into a net under a callsign you recognize, check [The contact directory](/docs/admins/contacts/) first. Inviting from an existing contact record carries their name and callsign over.

## Banning, resetting, and deleting

Each row's action icons cover the rest of account management:

- **Show activity** opens the [activity log](/docs/admins/activity-log/) narrowed to that account: everything it did, everything done to it, and the addresses it signed in from. Check it before a ban, and when somebody new appears that you suspect is somebody old.
- **Ban** deactivates the account. They can't sign in, and their history is unchanged; **Unban** reverses it. Two things do change. Banning frees the account's callsign so the real operator can use it; the Users tab then shows it as "was" that callsign, and **Unban** puts it back unless someone has taken it since. And team spots the account took over by callsign go back too (see below); unbanning doesn't take them again.
- **Reset password** issues a one-time temporary password, shown to you once. Share it with the person over a trusted channel, not email, if email is why they're locked out. It is never logged or emailed in the clear.
- **Reset two-factor authentication** clears their MFA enrollment so they can set it up again from scratch. Only shown for accounts that have MFA enabled. See [Security, MFA, and lockouts](/docs/admins/security-and-mfa/).
- **Delete** permanently removes the account. It cannot be undone, and you can't delete yourself or the account you're currently signed in as. Check-ins that person already logged keep the callsign and name they typed at the time, since those are stored on the check-in itself rather than looked up live from the account. So do their chat messages' text and photos, and the net's record of who was net control, by callsign. Their profile picture, net roles, subscriptions, and places on net staff and in NCS rotations go with the account, and a night they were covering goes back to the rotation. Nets and schedules they managed stay, with no manager. To stop someone from doing anything, Ban is usually better, since it is reversible.

Changing someone's primary callsign, whether from their own Profile or from this dialog, keeps their history: the old callsign is remembered and past check-ins and statistics stay on the same account.

## When someone signs up twice

An operator who forgets which address they first used signs in with another one, gets a fresh empty account, and then types their callsign into the profile. Since their original account already holds it, the save is refused. They are told the callsign already has an account, probably made with a different address, and to sign in with that one or ask an administrator. They are never shown the other address.

Every admin gets an email at the same moment, **A new account asked for** the callsign, with both accounts' addresses, names, and creation and last-active dates side by side, and a link to the Users tab filtered to the newer account. It goes out at most once a day per account, and the activity log records it as **Callsign-taken alert sent**.

When any accounts look like one person signed up twice, a **Possible duplicates** chip with a count appears beside the filter box. Click it to list only those accounts, each pair together, with a line under each email naming the account it matches and why:

- **Same email**, ignoring capitals.
- **Same callsign**: primary, additional, or previous.
- **Callsign in the other's email**, such as a K9NPD account beside `k9npdnh@gmail.com`.
- **Same full name**, two words or more.

Two weaker matches are listed as extra evidence on a pair that one of those already found, but never put a pair on the list by themselves: **Same callsign apart from /suffix** (a club can run WS1EC and WS1EC/HF on purpose) and **Same sign-in address** (a household or club shares one). A first name alone never counts, since most accounts have only a first name. Banned accounts are left out. Click the chip's **×** to see everyone again.

When you're satisfied it is the same person, merge the accounts:

1. On the newer account's row, click **Merge into another account** (the merge icon).
2. In **Account to keep**, pick their original account, usually the older one with the callsign and check-ins. From the duplicates list it is already filled in with the account that has a callsign and the most check-ins.
3. Under **Email and callsign**, tap the address and the callsign to make primary. Both are kept: the other address becomes a backup sign-in address and the other callsign an additional callsign. Under **Profile**, which lists only details the two accounts disagree on, tap the value to keep; the other is dropped. Each value is labelled with what happens to it, and the kept account's values are selected at first.
4. Read the list of what moves. Where both accounts have the same thing, such as a spot on the same schedule's staff, the kept account's stays.
5. Click **Merge accounts**, type your two-factor code, and click **Merge accounts** again.

Everything the newer account had moves to the original: check-ins, net roles, staff and rotation spots, subscriptions, chat, traffic, and its activity-log history. Blank profile fields on the original, such as a missing name or location, are filled in from the newer one. The callsign you didn't pick becomes an additional callsign on their profile, so they can still check in with it and its check-ins still count. The address you didn't pick becomes a [backup email](/docs/operators/signing-in/#add-a-backup-email), so either address signs them in from now on. Any other value you didn't pick is dropped. The newer account is then deleted. A merge can't be undone, which is why it takes a fresh two-factor code. Both addresses are emailed that it happened, and the activity log records it as **Accounts merged**, with what moved.

Merging is refused for a banned account (unban it first, or don't merge it), and for the account you're signed in as. Passwords and two-factor settings never move: the original keeps its own.

Because a merge gives the kept account a new sign-in address, never merge on someone's word alone. Check the alert email's comparison, the [activity log](/docs/admins/activity-log/#spot-one-person-behind-several-accounts), or ask them from the address you already know.

## Backup emails

Operators can add up to three backup addresses from their own Profile page, each confirmed from that mailbox (see [signing in](/docs/operators/signing-in/#add-a-backup-email)). **Edit User** lists an account's backups under its email, and **Remove** takes one off; every address on the account is told. The padlock on Email also stops the operator adding, removing, or swapping backups. Typing one of an account's own backups into its Email field makes that backup the primary.

## Blocked email addresses

When our mail server refuses an address outright, ECTLogger stops sending to it. A temporary reply, such as a request to try again later because the mailbox is full, leaves the address unblocked. If our mail server accepts a message and the recipient's server bounces it later, ECTLogger doesn't see that bounce.

In **Admin > Users**, **Blocked email addresses** lists the server's reply, when the block started, and how many emails were skipped. The **Email blocked** chip marks an account whose primary address is blocked.

1. Check the reply and have the address or its mail filter fixed.
2. Click **Unblock** and confirm. ECTLogger starts sending to that address again. Another outright refusal can block it again.

When more than five addresses are refused outright within an hour, ECTLogger pauses new blocks. Check your mail server settings if you see **Blocking paused**. A run of refusals usually points to a problem with your mail server. The notice stays visible for 24 hours after the pause was recorded.

Sign-in links and address confirmations still go out. If our mail server accepts one, ECTLogger lifts the block.

## Undoing a callsign that isn't theirs

A schedule's manager can put an operator on the team by callsign before that operator has an account (see [Net staff and the NCS rotation](/docs/net-managers/net-staff-and-rotation/)). The operator takes over that spot when they sign in with the address the manager invited, or when the manager links their account by hand. If a spot ends up with someone whose callsign isn't really theirs, you can hand it back.

Open the account with **Edit User**. When the account holds any spots this way, or is waiting for a manager to confirm one, the dialog lists them under **Teams joined by callsign**, with the schedule, the date, and whether it came from an invite or a manager's link. Click **Revert** to give a spot back to the callsign, or **Dismiss** on one still waiting. The staff row, rotation position, swaps, and NCS credit go back to how they were, co-manager is taken away, and upcoming nets that had made the account NCS are given back to the callsign. The account can't take the spot again just by editing its profile. A reverted entry stays in the list, marked **Reverted**, for the record.

**Banning or deleting the account reverts all of them at once**, so for an account you're banning anyway you don't need to revert each one first. Banning also frees the callsign, so the real operator can use it on their own account.

## Early access to schedules and teams {#early-access-to-schedule-creation}

If your instance requires an account to be a certain age or have checked into a minimum number of nets before it can create a schedule or start a team (set on the [Security tab](/docs/admins/security-and-mfa/)), every row carries a stopwatch icon. Click it to grant that one person early access anyway, for a known, trusted operator who hasn't hit the threshold. The stopwatch turns green once early access is granted; click it again to take it back. It is orange while the account is still younger than the age requirement. This applies to every schedule, including the one-time occurrence the dashboard's **+** button creates behind the scenes when someone starts a net.

Someone who is turned away when they try to create a schedule or start a team can send all admins a request for early access from that same message, with an optional note. It arrives by email with their account age and how many nets they have attended, and its **Open the Users tab** button opens this table showing only them. Before granting it, click their callsign in the Users table to open their profile and see the nets they have attended. When you grant it, they get an email saying they can go ahead.

Early access bypasses the account-age and net-participation requirements only, for schedules and teams. It does not raise the daily cap on how many of each an account can create.

## Admin mode

When you sign in you see ECTLogger the way a club member does: the nets and schedules you run, and nothing extra. Your admin role does nothing until you switch to admin.

To switch, open your avatar menu at the top right and choose **Switch to admin**, then enter the code from your authenticator app (a backup code also works). Opening the **Admin** page asks for the code too. While admin mode is on, an orange **Admin** chip in the navigation bar shows how many minutes are left.

Admin mode turns off after 15 minutes without activity, or when you click the chip or choose **Lock admin** in the same menu. If it times out while you're working, you stay where you are as a regular user and see "Admin mode closed." On the Admin page, you're taken to the dashboard. Switching back to admin asks for your code.

To show the admin tools to an audience, turn on [Public mode](/docs/operators/account-and-profile/#public-mode) first: the Users, Contacts and Activity lists then hide every email address and IP address until you click it.

Admin mode belongs to the browser you switched in. Your phone stays a regular account while your laptop is in admin mode. Switching to admin and locking it are recorded in the [activity log](/docs/admins/activity-log/).

## Not here

The full grid of what each role and each per-net position can actually do is in [Roles and permissions](/docs/reference/roles-and-permissions/). Net-specific staff (who's on a schedule's rotation, who can log in as NCS for one particular net) is set from that net or schedule, not from this panel; see [net managers](/docs/net-managers/).
