---
title: Post offices
summary: List the nodes where your team leaves and picks up Winlink and packet mail when the internet is down, and see which nodes the counties share.
kind: How-to
audience: Team leads and section leaders
owner: KC1JMH
revised: 2026-12-29
review_by: 2027-12-29
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/team-leads/post-offices/
---

# Post offices

Winlink normally sends mail through its servers on the internet. When those can't be reached, some nodes can hold a message until the other station connects and collects it. Both stations have to know which node to use, so agree on it beforehand and write it down here.

Open the list from the team's page: **Radio**, then **Post offices**. Everyone on the team can read it. Team administrators and library editors change it.

## Types of node

| Type | Where a message waits |
|---|---|
| Winlink post office | On that node only. The other station collects it from the same node |
| Winlink radio-only pickup station | At the pickup stations the recipient chose in Winlink Express. Other gateways relay it there by radio |
| Packet BBS | In the recipient's mailbox on their home BBS |

Choosing pickup stations here doesn't set them in Winlink. Each person does that in Winlink Express, under **Settings**, then **Hybrid Network Parameters**. The change can take [up to 24 hours](https://qsl.net/w/w7owo/NewsletterArticles/RadioOnlyConfigurationAndTest.pdf) to reach the gateways.

## Make the list

1. Click **Edit post offices**, then **Add a node**.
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

The team's list is on its [county sheet](/docs/team-leads/county-sheets/), so the section knows where to leave a message for the county. It isn't shown when the team doesn't share its sheet.

An Emergency Coordinator's or alternate's own nodes and packet address are there only if that person turned on **Share my contact details with the section**.

On the section's **Counties** page, **Post offices by county** lists every county's nodes and names the counties that share one. For a county with no team on ECTLogger, the section types the nodes in.

## Keep a copy for when you need it

The list prints in the [team binder](/docs/team-leads/binder/), after the radio plans.
