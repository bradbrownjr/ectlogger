---
title: Invites and account links
summary: Inviting a record to link an account, what happens when the person signs in with the invited address and with another one, reviewing held links, and what never links a record.
kind: How-to
audience: Team administrators and roster managers
owner: KC1JMH
revised: 2026-12-30
review_by: 2027-12-09
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/team-leads/invites-and-account-links/
---

# Invites and account links

A record with no account is yours to keep up. When the person signs up, an invite links their account to the record they already have, so their status, units, titles and history carry over instead of starting again. Once linked, they can open their own record and keep up their own details; see [Your team record](/docs/operators/your-team-record/).

You can invite a record you may change, as long as it has no account and isn't Former.

## Send an invite

To invite several people, or the whole roster, use [Ask to update](/docs/team-leads/the-roster/#ask-members-to-update-their-records) on the **Roster**. To invite one:

1. Open the record from the **Roster**, and click the **Staff** tab.
2. Under **Account**, click **Invite**.
3. Check the **Email**. It starts with the address on the record, if there is one. Type the address the person will sign in with.
4. Click **Send invite**.

The person gets an email from you by name, "*Your name* invited you to join *team*". It says the team uses ECTLogger to stay organized, that they are already on the roster, and how to create an account, with a **Join *team*** button. Trainees, active members and reserves are also asked to check their record and choose **Confirm record**. A reply to the email goes to you. The link works once and expires in 14 days. If they weren't expecting it, the email says they can ignore it.

Under **Account**, the record then shows where the invite stands:

<div class="table-scroll" markdown="1">

| You see | What it means | What you can do |
|---|---|---|
| Invite sent to *address* on *date*. Expires *date*. | The link is out and unused | **Revoke** stops the link working. **Send again** sends a new link, and the old one stops working |
| Waiting for review. | The person used the link with another address | Decide it under **Accounts to confirm** |
| **Invite** | No invite, or the last one expired, was revoked or was declined | Send a new one |

</div>

**Revoke** asks "Revoke this invite?" and says "The link in the email will stop working." **Invite** and **Send again** open **Invite to the team**, which says "We'll email a link that works once and expires in 14 days. Replies go to you." Sending is limited to protect people's inboxes: each person can send 250 emails in 24 hours to addresses already on their rosters, and 25 to any other address. One mailbox can get 3 invites in 24 hours from everyone together. Resends count, and so do the invitations schedule managers send to net staff. An address with a plus-tag, such as name+club@example.com, counts as the same mailbox as name@example.com. When you hit a limit, the dialog says "You've sent a lot of invites today. Try again tomorrow." or "That address has had several invites today. Try again tomorrow."

## When the person opens the link

Opening the link changes nothing. It shows the team's name and asks the person to sign in, then to click **Link my account**. Only that click links anything. Two things can happen after it.

**They sign in with the invited address.** An address counts if it is any address on their account, a backup sign-in address included. The record links at once: "Your account is linked to *team*." The record keeps its status, units, titles and history. From then on its name and callsigns come from their account, and its email follows their sign-in address if the record already held that same address. Any other address on the record stays as it was, and the member can switch to their sign-in address themselves.

**They sign in with another address.** The page says "You're signed in with a different address from the one this invite was sent to. You can still ask to link your account; a team lead will review it first." They can click **Link my account** to ask, or **Sign in with another account**. If they ask, the invite is used up, the record stays unlinked, and they see "Your account link is waiting for review." Nothing links until you decide.

The link is refused, with its reason, when the record is already linked or has become Former, when the account already has its own record on the team ("Your account is already on this team's roster. Ask a team lead to combine the two records."), and when the team is archived. The app has no button to combine two records. If that happens, move the record without an account to Former and keep the one the person uses.

## Review a held link

When someone uses an invite with another address, each team administrator gets an email, "Account to confirm on *team*", and the **Roster** tab shows **Accounts to confirm** above the list. With one link waiting, its row is shown; with several, a single line gives the count and **Review** opens them. A roster manager over units sees the links for records in their units.

Each row gives the record, the address the invite went to, the callsign, name and address the person signed in as, and how long it has been waiting.

- **Approve** links the account to the record.
- **Decline** asks you to confirm and says "The record stays without an account, and you can send a new invite." If the person opens the old link, they see "A team lead didn't approve this link. Ask them about it."

Compare the two addresses before you approve. A different address is not proof of who someone is. Approve when you know the person, such as a volunteer who signed up with a work address.

## What never links a record

ECTLogger never links a record to an account by itself. A callsign or a name that matches doesn't link, and neither does an email address on the record that happens to match an account, because anyone can type a callsign into their own profile. A record links in only three ways:

- The person uses an invite you sent, signed in with an address on the invite.
- You approve a held link.
- You approve an application and choose the record under **Link to an existing record**. See [Applications](/docs/team-leads/applications/).

## When an account is deleted or merged

When an account is deleted, its records stay on every team it was on, with no account. The person's name and callsigns are copied onto the record, so it still reads right, and a held link from that account is declined. When an administrator of the site merges two accounts of one person who were both on the same team, the record of the account that goes away is unlinked and kept, and you see two records. Either way, any permission that record held is removed, so an account linked to it later starts with none. The team's history notes both cases. You can invite the record that should have the account.

## Next

[Exports and history](/docs/team-leads/exports-and-history/) covers the download and the History page. [The roster](/docs/team-leads/the-roster/) covers the rest of a record.
