---
title: Post offices
summary: List your team's stations with their Winlink and packet addresses, the nodes where your team leaves and picks up mail when the internet is down, and see which nodes the counties share.
kind: How-to
audience: Team leads and section leaders
owner: KC1JMH
revised: 2026-12-30
review_by: 2027-12-30
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/team-leads/post-offices/
---

# Post offices

Winlink normally sends mail through its servers on the internet. When those can't be reached, some nodes can hold a message until the other station connects and collects it. Both stations have to know which node to use, so agree on it beforehand and write it down here.

Open the list from the team's page: **Radio**, then **Post offices**. Everyone on the team can read it. Team administrators and library editors change it.

## List your team's stations

A team often has a callsign and mailbox of its own, such as the radio room at the county EOC. Someone sending to the team during an activation needs to know whether to write to that station or to a person.

1. Click **Edit stations and nodes**, then **Add a station**. The first one starts with the team's callsign, if [Team details](/docs/team-leads/setting-up-a-team/) has one.
2. Fill in **Where or when it is used**, such as "EOC radio room, when activated".
3. Add its Winlink address and packet address, if it has them.
4. Click **Save**.

List up to 10 stations. Give one with its own suffix a line of its own, such as W1AW and W1AW/HF. Don't write a Winlink password here: everyone on the team can read the list.

All of the team's stations use the one list of nodes below.

## Types of node

| Type | Where a message waits |
|---|---|
| Winlink post office | On that node only. The other station collects it from the same node |
| Winlink radio-only pickup station | At the pickup stations the recipient chose in Winlink Express. Other gateways relay it there by radio |
| Packet BBS | In the recipient's mailbox on their home BBS |

Choosing pickup stations here doesn't set them in Winlink. Each person does that in Winlink Express, under **Settings**, then **Hybrid Network Parameters**. The change can take [up to 24 hours](https://qsl.net/w/w7owo/NewsletterArticles/RadioOnlyConfigurationAndTest.pdf) to reach the gateways.

## Make the list

1. Click **Edit stations and nodes**, then **Add a node**.
2. Enter its **Callsign**, with the number if it has one, such as W1AW-10, and choose the **Type**.
3. Add the frequency and mode, where it is, and when your team checks it.
4. Put the node to try first at the top. **Move up** and **Move down** change the order.
5. Click **Save**.

A list holds up to 10 nodes. One that is both a post office and a BBS can be listed once as each.

### Confirm it works without internet

Many gateways only pass mail along to the internet, and stop when it does. Ask the node's operator whether it holds mail with no internet, then fill in **Confirmed without internet on** and **Confirmed by**. Until then the list says **Not confirmed to work without internet**.

**Tested on** is the day your team last left a message there and collected it.

## A member with their own nodes

A member's record uses the team's list. Someone who checks other nodes can click **Keep a separate list** on the **About** tab of [their record](/docs/operators/your-team-record/). Their packet BBS address goes there too, such as `W1AW@W1AW.#AREA.CT.USA.NOAM`.

## What the section sees

The team's stations and nodes are on its [county sheet](/docs/team-leads/county-sheets/), so the section knows which address to use and where to leave a message for the county. They aren't shown when the team doesn't share its sheet.

An Emergency Coordinator's or alternate's own nodes and packet address are there only if that person turned on **Share my contact details with the section**.

On the section's **Counties** page, **Post offices by county** lists every county's stations and nodes, and names the counties that share one. For a county with no team on ECTLogger, the section types them in.

## Keep a copy for when you need it

The stations and nodes print in the [team binder](/docs/team-leads/binder/), after the radio plans.
