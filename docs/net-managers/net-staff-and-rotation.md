---
title: Net staff and the NCS rotation
summary: Who is allowed to run your net, adding operators who haven't signed up yet, co-managers, the NCS rotation, why an auto-created net deliberately starts with nobody assigned, your schedule's page and live net link, and the link that invites people to subscribe.
kind: How-to
audience: Net owners, schedule owners, and co-managers
owner: KC1JMH
revised: 2027-01-01
review_by: 2027-10-23
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/net-managers/net-staff-and-rotation/
---

# Net staff and the NCS rotation

There are two separate lists here, and they answer two different questions. **Authorized Net Staff** answers "who is allowed to run a net from this schedule at all." The **NCS rotation** answers "whose turn is it this week", and it's optional.

## Authorized Net Staff

<figure>
  <img src="/docs/img/net-managers/staff-and-rotation.png"
       alt="The Net Staff tab of Edit Schedule: the Schedule Manager, an Authorized Net Staff list with a co-manager star and an active/inactive switch per row, an NCS Rotation list below it with up/down reordering arrows, and a Subscribers section at the bottom with the schedule's subscribe link.">
  <figcaption>Staff can start and run nets the moment they're added, and so can anyone in the rotation below even if they were never added as staff. The rotation is optional; its added job is deciding who gets pre-assigned NCS ahead of time.</figcaption>
</figure>

From a schedule's **Net Staff** tab (or the **Staff** button on its card), add any operator to the **Authorized Net Staff** list and they can start and run nets from that schedule from that point on, with no rotation slot required. The **Schedule Manager**, whoever created the schedule or was later handed it, always has this access implicitly, and manages every net from the schedule, including one a staff member created by hand with **Create Net**. Nobody needs to click Create Net for a recurring schedule: each occurrence is created automatically the day before.

Each staff row has its own switch to disable someone temporarily without removing them, and a star to promote them to **co-manager**. Co-manager is a higher tier than plain staff: it's for schedule-ownership actions (transferring ownership, merging schedules, archiving or deleting a net from this schedule), not for who can run a net night to night. Plain active staff can already do that.

The staff list, the rotation, and who has NCS on upcoming dates are public, so anyone can see who runs your net. Visitors who aren't signed in see call signs and first names only, and not which operators have an account yet. Nobody sees a staff member's email address.

**Any active staff member can also claim NCS or Logger on a net by checking themselves in as one**, the same as a rotation member; co-manager status isn't required. Pick **Check In as NCS** or **Check In as Logger** on the check-in banner or form when it's offered; see [Checking in](/docs/operators/checking-in/) for what that looks like. Only a self-check-in grants a role this way. If Net Control or the Logger enters someone else's check-in by voice, it never grants NCS or Logger on their behalf, even if that person is staff.

## Operators who haven't signed up yet

You don't have to wait for every net control operator to make an account before you build the team. In the add box on the staff list, type the operator's callsign. If nobody with an account has that callsign, they're added **by callsign** and their row is marked **No account yet**. You can also give an email address there, and ECTLogger sends them an invitation to sign up. Their row then reads **Invited**.

An operator on the list by callsign can go in the rotation, take the fifth week, and be swapped in for a single night, just like anyone else. When their week comes up, the net names them as its NCS, so the net card, the report, the ICS-309, and the closing log all credit the right person. What they can't do is use ECTLogger's net controls, because there's no account to sign in with yet. Someone else, usually the Logger, runs the net in the app and checks them in. They also can't be made a co-manager until they have an account.

**If you invited them, they take over their spot as soon as they sign in with that address.** Their callsign is filled in for them, and their staff row, their rotation position, any swaps naming them, and any nets from this schedule where they were credited as NCS all move to their new account. You get an email saying they joined.

**Anyone else waits for you.** Anybody can type a callsign into a profile, so a sign-up with that callsign and no invite to that address gets nothing by itself. You get an email, and their row shows **Signed up, confirm it's them** and a link button. Clicking it shows the account's name and part of its email address; link it once you're sure the new account is them. Only an account's main callsign counts here, not the extra or GMRS callsigns on a profile. Only the schedule manager and co-managers can link someone, send invitations, or make someone a co-manager.

**To fix a typo** in a callsign, or to send an invitation you skipped, click the pencil on that row. A corrected callsign also changes in the rotation and on any swaps. If the corrected callsign already belongs to an account, the row joins that account straight away.

If you link someone and later find the callsign isn't theirs, an admin can undo it from the user's account in the admin panel, and banning that account undoes all of them at once. See [Users and roles](/docs/admins/users-and-roles/) for the admin side.

## The NCS rotation (optional)

The rotation is a separate, ordered list. Reorder it with the up/down arrows, or build it in one step from the **Build rotation from staff** button, which adds every active staff member (and the manager) who isn't already in it, including anyone on the staff list by callsign. Being in the rotation carries the same starting and self-grant access as being on Authorized Net Staff, even for someone added only to the rotation and never to the staff list. On top of that, it's what decides who gets **pre-assigned** NCS automatically, ahead of time, on each occurrence a recurring schedule creates. If the rotation is empty, nobody is pre-assigned (see below). Deactivate a rotation member the same way as a staff row, to skip them without losing their place in line.

A single date can be overridden from the schedule's **Schedule** tab in the Net Staff dialog with **Swap or cancel**: swap a specific night to someone else, or cancel that night's net, without touching the rotation's permanent order. A swap also reaches a net that has already been created for that date, as long as it hasn't started and nobody picked its NCS by hand; the operators coming off and going on get an email saying so. A cancelled night is treated like a skip date: no net is created for it and no reminders go out.

When you swap someone in, choose what happens to the dates after it:

- **Just this date** (the default). Everyone else keeps their dates, and the operator who was replaced waits for their next turn. Use this when your operators hold a numbered week, such as the fourth Sunday.
- **Move everyone down a week.** The operator who was replaced takes the next date in the rotation, and everyone after them moves down too. On a schedule that isn't weekly, it reads **Move everyone down one date**.
- **Trade dates.** The two operators take each other's turn: the one you pick takes this date, and the one they replace takes that operator's next turn. The dialog shows which date that is before you save. It's offered only when the operator you pick has a later turn in the rotation.

The undo arrow beside a swap puts that date back. Undoing either half of a trade puts both dates back, and undoing a swap that moved everyone down moves them back up. A fifth-week operator's date doesn't offer these choices, because the rotation already pauses there.

### Starting a new order on a later date

A change to the rotation takes effect at the next net, starting with #1. To have it begin later, open the **Rotation Order** tab, pick a date under **Start this order on**, and then add, remove or reorder operators. Dates before the one you picked keep the previous order, including anyone you have since removed, and you can still swap them. From that date, the new order begins with #1.

Pick the date first. Removing an operator also removes their swaps, and with a start date set, only swaps from that date on are removed. Swaps you made earlier for dates after the start stay in place, so check the **Schedule** tab.

To go back, choose **The next net**. If you haven't changed the order, everyone keeps the dates they had.

### When a date is skipped

A date is skipped when it is one of the schedule's [skip dates](/docs/net-managers/recurring-schedules/#skip-dates), when it was cancelled with **Swap or cancel**, or when its net was cancelled. The **Schedule** tab lists it as **Skipped** with its name, or **Cancelled**. Under **When a date is skipped** on the **Rotation** tab, choose what happens to the rotation:

- **The operator on duty sits it out** (the default). Everyone else keeps their dates, and the operator whose turn it was waits for their next turn.
- **The rotation waits.** The operator whose turn it was takes the next net, and everyone after moves down one date.

Switching to **The rotation waits** counts only skipped dates from the moment you switch, so dates already past don't move anyone. A skipped date still to come does move everyone after it, so check the **Schedule** tab after you switch. A fifth-week date works the same either way: the fifth-week operator takes it and the rotation picks up the following week.

Which one fits depends on how your operators think of their turn. If they count turns ("I'm every fourth Monday"), the rotation waits. If they hold a fixed week ("I have the second Monday"), the operator on duty sits it out.

## From a net

A net's **Staff** button and the **Net Staff** tab of **Edit Net** show who runs that net, but staff are always changed on its schedule, so a change never looks like it applies to one night when it applies to them all. Click **Open the schedule's staff** there: the schedule's Staff dialog opens on top, and closing it brings you back to the net you were looking at. To change who runs one particular night, swap it on the schedule's **Schedule** tab. Once a net is running, NCS and Loggers assign roles from **Roles** in its **Net** menu and from the check-in list, as described below.

## Why an auto-created net can start with nobody assigned

If a schedule has no rotation configured, its automatically created nets, and their auto-opened lobbies if that's turned on, start with **no one assigned as NCS**. This is intentional: clubs routinely don't know who's available until the night of, and the fix isn't to guess a default assignment, it's for whoever shows up to claim it. Any active staff member does that just by checking themselves in as NCS, as described above.

If a net somehow ends up active with nobody holding NCS at all (the assigned rotation member never showed, for instance), a **Claim NCS** button appears in the net's toolbar for anyone who can otherwise manage the net.

## Assigning roles by hand

Net Control, Logger, and Relay can also be assigned directly on a net: click **Net** on its toolbar, then **Roles**. That opens **Manage Net Control Staff**, which lists current assignments and lets you add or remove them. This works regardless of net status, so a role assigned to the wrong person on a closed net can still be corrected after the fact. It's a separate action from the self-grant above: this is for staff assigning someone else (or logging a Relay station), not for claiming a role yourself.

A net can have more than one active NCS at once: a multi-desk exercise with several people each running their own frequency, for example. The check-in list marks every NCS after the first as **2nd NCS** in its legend; it isn't a separate assignable role. See [Station statuses](/docs/reference/station-statuses/) for the full legend.

## Your schedule's page and live net link

Every schedule has its own page. It shows the schedule's details, the net on the air, upcoming dates with their NCS, the staff, and past nets, and anyone can open it without signing in. A net's address is new for every net, but the schedule's address stays the same. Click the schedule's name on the Schedule page to open it. [Finding a net](/docs/operators/finding-a-net/#a-schedules-own-page) describes what visitors see.

If you can create nets from the schedule, you also get:

- **Create net** under **On the air**. It creates a net from the schedule and opens it, the same as **Create** on the schedule's card. When a net from the schedule already exists, the button reads **Create another net**. Open the existing net instead, unless you need two running at once.
- Two links to copy. **This page** is the page itself. **Live net** opens the net that's on the air (an open lobby counts). If none is running, or two are, it opens the schedule's page.

<figure>
  <img src="/docs/img/net-managers/schedule-page-links.png"
       alt="The On the air section of a schedule's page, seen by its manager: a Select a net to open it hint, the net running now with its NCS, check-in count and an On the air chip, a Create another net button, and two links to copy, This page and Live net, with the Live net link's Copy link button outlined in red.">
  <figcaption>Live net is the link to put on your club's website.</figcaption>
</figure>

Put the **Live net** link on your club's website or dashboard for activations. While a net is running, the link opens it. When none is, it opens the schedule's page, where your staff can create one. Both show only what the public Schedule page shows, so they are safe to post publicly.

## Inviting people to subscribe

A schedule's subscribers are emailed when one of its nets starts. Anyone can subscribe from the Schedule page, but that depends on them finding your net there first. To send people straight to it, copy the schedule's **Subscribe link** and post it wherever your group already looks: a club website, an email, a dashboard.

<figure>
  <img src="/docs/img/net-managers/subscribe-link.png"
       alt="The Subscribers tab of the Staff dialog: a Subscribe link field holding the schedule's link, with the Copy link button beside it outlined in red, above a subscriber list that is still empty.">
  <figcaption>The link sits above the subscriber list.</figcaption>
</figure>

The link is above the subscriber list in two places: the **Subscribers** tab of the **Staff** dialog, and the bottom of the **Net Staff** tab when you edit the schedule. Click **Copy link**. It's offered to the same people who can see the subscriber list: the schedule manager, co-managers, and admins.

The link opens your schedule's page with its **Subscribe** button outlined. Someone who isn't signed in gets **Sign in to subscribe** instead and is brought back to the same page afterward, which also works for a person creating their account on the spot. Opening the link never subscribes anybody by itself; they always click the button.

The link doesn't expire. It shows only what the public Schedule page shows, so it is safe to post publicly. A link to a schedule that has since been deactivated tells the visitor the net is no longer scheduled.

## Emailing your staff or subscribers

The **Staff** dialog, from a net or from its schedule, has an **Email** button for the schedule manager, co-managers, and admins. Pick who it goes to under **To**:

- **Net Staff** - the schedule's manager and its active staff. On a net with no schedule, the net's manager and whoever holds NCS on it.
- **Net Subscribers** - everyone subscribed to the schedule.
- **Both Staff and Subscribers** - each person gets one copy, even if they're on both lists.

Write a **Subject** and a **Message**, then click **Send Email** (or press Ctrl+Enter). The subject arrives with the net's name in front, and the email says who sent it. Only people who have email notifications turned on in their profile get it. When it's sent, the dialog says how many people it went to.

A draft or scheduled net's card also has an **Email** button, which writes to that schedule's subscribers only. It's the quick way to tell everyone a net is cancelled or moved.

<figure>
  <img src="/docs/img/net-managers/email-staff-dialog.png"
       alt="The Email Staff dialog for a weekly net, with To set to Net Staff, then empty Subject and Message fields, and Cancel and Send Email buttons. The To field is outlined in red.">
  <figcaption>Choose Net Staff, Net Subscribers, or both under To.</figcaption>
</figure>

## Related

Assigning a role to yourself while checking in, and stepping back down to a standard participant afterward, are covered from the operator's side in [Checking in](/docs/operators/checking-in/) and [Status, rechecks, and checking out](/docs/operators/status-and-checking-out/). The complete list of roles and what each one can do is [Roles and permissions](/docs/reference/roles-and-permissions/).
