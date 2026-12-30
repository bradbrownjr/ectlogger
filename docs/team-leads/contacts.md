---
title: Contacts
summary: List your team's stations and desks with their email, phone, Winlink, packet BBS and ham radio phone numbers, find a member's, and keep the post offices and BBS nodes your team uses when the internet is down.
kind: How-to
audience: Team leads and section leaders
owner: KC1JMH
revised: 2026-12-30
review_by: 2027-12-30
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/team-leads/contacts/
---

# Contacts

The Contacts page has three parts: your team's own stations, its members, and the nodes where you leave mail when the internet is down. Open it from the team's page: **Reference**, then **Contacts**.

Everyone on the team can read it. Team administrators and library editors change the stations and nodes.

## List your team's stations

A team often has a callsign and mailbox of its own, such as the radio room at the county EOC. Someone sending to the team during an activation needs to know whether to write to that station or to a person.

1. Under **Team contacts**, click **Edit stations**, then **Add a station**. It starts with the team's callsign, if [Team details](/docs/team-leads/setting-up-a-team/) has one.
2. Fill in **Station name**, such as "W1AW Newington". Two stations can share a callsign when each has its own name.
3. Fill in **Where or when it is used**, such as "EOC radio room, when activated".
4. Add the station's email, phone, Winlink address and packet BBS address, if it has them.
5. Click **Save**.

List up to 10 stations. Don't write a Winlink password here: everyone on the team can read the list.

### Desks at a station

A radio room can have more than one position, such as an HF desk and a VHF and UHF desk. Click **Add a desk** under the station and name it. Fill in the desk's callsign, phone, addresses or extensions only where it has its own. A desk with nothing but a name uses the station's.

### Ham radio phone extensions

Some phone systems are run by hams for hams, such as [Hams Over IP](https://hamsoverip.com/) and HamGate PBX. The public phone network doesn't reach them, so each gives you an extension.

Click **Add an extension**, choose the **Phone service** and enter the **Extension**. For a service that isn't listed, choose **Other** and type its name. List up to 10.

Enter the number as someone on the same service dials it. Calling from another service can take a prefix first.

## Find a member

Under **Members**, search by name, callsign, title or extension. Each person's email, phones, Winlink address, packet BBS address and extensions show only if they turned on **Share my contact details with the team** on [their record](/docs/operators/your-team-record/#who-sees-your-contact-details). Otherwise it says **Not shared**.

This list is the same for everyone on the team, leads included. Roster managers can still open a member's record from the [roster](/docs/team-leads/the-roster/) to see the rest.

## Post offices and BBS nodes

Winlink normally sends mail through its servers on the internet. When those can't be reached, some nodes can hold a message until the other station connects and collects it. Both stations have to know which node to use, so agree on it beforehand and write it down here. All of the team's stations use this one list.

### Types of node

| Type | Where a message waits |
|---|---|
| Winlink post office | On that node only. The other station collects it from the same node |
| Winlink radio-only pickup station | At the pickup stations the recipient chose in Winlink Express. Other gateways relay it there by radio |
| Packet BBS | In the recipient's mailbox on their home BBS |

Choosing pickup stations here doesn't set them in Winlink. Each person does that in Winlink Express, under **Settings**, then **Hybrid Network Parameters**. The change can take [up to 24 hours](https://qsl.net/w/w7owo/NewsletterArticles/RadioOnlyConfigurationAndTest.pdf) to reach the gateways.

### Make the list

1. Click **Edit nodes**, then **Add a node**.
2. Enter its **Callsign**, with the number if it has one, such as W1AW-10, and choose the **Type**.
3. Add the frequency and mode, where it is, and when your team checks it.
4. Put the node to try first at the top. **Move up** and **Move down** change the order.
5. Click **Save**.

A list holds up to 10 nodes. One that is both a post office and a BBS can be listed once as each.

### Confirm it works without internet

Many gateways only pass mail along to the internet, and stop when it does. Ask the node's operator whether it holds mail with no internet, then fill in **Confirmed without internet on** and **Confirmed by**. Until then the list says **Not confirmed to work without internet**.

**Tested on** is the day your team last left a message there and collected it.

### A member with their own nodes

A member's record uses the team's list. Someone who checks other nodes can click **Keep a separate list** on the **About** tab of [their record](/docs/operators/your-team-record/).

## What the section sees

The team's stations, desks and nodes are on its [county sheet](/docs/team-leads/county-sheets/), so the section knows which address to use and where to leave a message for the county. They aren't shown when the team doesn't share its sheet.

An Emergency Coordinator's or alternate's own nodes and packet address are there only if that person turned on **Share my contact details with the section**.

On the section's **Counties** page, **Contacts by county** lists every county's stations and nodes, and names the counties that share one. For a county with no team on ECTLogger, the section types them in.

## Keep a copy for when you need it

The stations, desks and nodes print in the [team binder](/docs/team-leads/binder/), after the radio plans. The members' list isn't on that page. The binder's roster has the email and phone of members who share them.
