---
title: Recurring schedules
summary: Turning a net into a schedule, the recurrence options, skip dates for holidays, what each net it creates inherits, and how subscriptions work.
kind: How-to
audience: Net owners, schedule owners, and co-managers
owner: KC1JMH
revised: 2026-12-22
review_by: 2027-10-23
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/net-managers/recurring-schedules/
---

# Recurring schedules

A **schedule** is the plan; a **net** is one session it produces. Everything on this page lives on the schedule, not on any single night's net. Change it here and the change applies starting with the next net the schedule creates. The word "template" sometimes appears in a URL; it means the same thing.

Every net has a schedule, including a one-time net made with the dashboard's **+** button. Its schedule is set to run once, and it's listed in the Scheduler under the same name, after the recurring schedules. To turn a one-time net into something you run again, edit that schedule and change its **Schedule Type**: **Ad-Hoc** to start it by hand whenever you need it, or **Weekly**, **Monthly**, or **Daily** to run on its own. The frequencies, script, announcements, and staff all carry over, and the nets it already produced stay on it, so their statistics count toward the schedule too. You can change the type again later, for example from Weekly to Ad-Hoc for a season when the group meets for planning sessions or work details instead.

## A brand-new account may have to wait

Your instance's admins can require an account to be a minimum age and to have checked into at least one net before it's allowed to create a schedule, as an anti-spam measure, plus a daily cap on how many schedules any one account can create. The defaults are 7 days, 1 net, and 5 a day; your instance may have them turned up, down, or off. This applies to every schedule, including the one-time occurrence the dashboard's **+** button creates behind the scenes when you start a net (see [Creating a net](/docs/net-managers/creating-a-net/#starting-a-net)). [Starting a team](/docs/team-leads/setting-up-a-team/#limits-on-starting-a-team) has the same limits, with teams counted separately for the daily cap. Admins are exempt, and can give a specific trusted account early access without changing the instance-wide setting; see [Users and roles](/docs/admins/users-and-roles/#early-access-to-schedule-creation).

Every net you were checked into counts toward the net requirement, under any of the callsigns on your profile, including nets where net control logged you before you had an account. It is the same count your profile shows.

If your account can't create a schedule yet, you are told as soon as you click **+**, before you fill anything in. For the account age or net requirement, the message offers **Request early access**. Add a note if you like, such as which net you are setting up, and it goes to the admins by email. You get an email back when one of them grants it.

## Recurrence types

The **Schedule** tab sets how often the schedule creates a net:

<figure>
  <img src="/docs/img/net-managers/schedule-recurrence-options.png"
       alt="The Schedule tab of Edit Schedule, showing schedule type set to Weekly, a day-of-week and time picker, an optional fifth-week operator field, and the auto-lobby, auto-close, and keep-chat-open toggles below it.">
  <figcaption>Ad-Hoc, One-Time, Demo, Daily, Weekly, or Monthly. This is also where a weekly schedule's optional fifth-week operator and the auto-lobby / auto-close defaults for every net it creates live.</figcaption>
</figure>

- **Ad-Hoc** creates no nets on its own. It's a saved schedule you start by hand, whenever you need it, from that schedule's **Create** button.
- **One-Time** creates a single net. Giving it a start date and time is optional. Leave it blank and the net is created immediately with no countdown; fill it in and the net gets a real scheduled start, which is what the auto-lobby offset below counts from.
- **Demo (deletes itself)** is for trying the app. You start it by hand like an Ad-Hoc schedule, but its nets stay out of statistics and the calendar and are deleted 24 hours after they close. See [Try ECTLogger with a demo net](/docs/net-managers/demo-nets/).
- **Daily**, **Weekly**, and **Monthly** create nets on their own, on the day and time you set. Monthly lets you pick which week or weeks of the month (including "last"). A weekly schedule can also name an optional **fifth-week operator**, someone who takes the one extra Tuesday (or whichever day) a five-week month produces, while the regular rotation skips that week and picks back up the following one.

Whichever type creates nets automatically, each occurrence starts unstaffed unless the schedule has a rotation; see [Net staff and the NCS rotation](/docs/net-managers/net-staff-and-rotation/) for why that's intentional, not a bug.

## Skip dates

A Daily, Weekly, or Monthly schedule can list the dates it doesn't meet, such as holidays. On a skipped date nothing happens on its own: no net is created the day before, no reminders or distribution list email go out, and no lobby opens. The calendar shows the date struck through with its name, and the Staff dialog's **Schedule** tab shows it as **Skipped**.

Skip dates are on the **Schedule** tab when you edit a saved schedule. Each change is saved as soon as you make it; you don't need to click **Save**. Click **Add skip date**, give it a name, and pick how it repeats:

- **One date** - a single date, such as Mon Jan 18, 2027.
- **Every year on the same date** - such as Dec 25. Feb 29 lands only in leap years.
- **Every year on a weekday of a month** - the 1st to 5th or the last weekday of a month, such as the 3rd Monday of January (Martin Luther King Jr. Day) or the last Monday of May (Memorial Day). A 5th weekday is skipped only in months that have one.
- **Every year on a weekday on or before a date** - such as the Monday on or before May 24 (Victoria Day in Canada).

Each date in the list shows when it next lands. If the net doesn't meet that day, it says so, and the date has no effect that year. ECTLogger has no built-in holiday list, because holidays differ between countries, provinces, and clubs. Build your own once, then use **Copy from another schedule** to bring it onto your other schedules. Copying leaves out dates the schedule already has, and you can copy only from schedules you can edit.

What a skipped date does to the NCS rotation is your choice, set in the Staff dialog; see [When a date is skipped](/docs/net-managers/net-staff-and-rotation/#when-a-date-is-skipped).

A skip date only stops the automatic steps. **Create** on the schedule still makes a net for a skipped date if you need one after all, and you open its lobby and start it yourself. To call off a net that has already been created, cancel it instead; see [Cancelling and archiving](/docs/net-managers/cancelling-and-archiving/).

## What a new net inherits

A net created from a schedule starts with a copy of everything the schedule has set: name, description, info and audio stream URLs (both on the schedule's **Basic Info** tab), script, announcements, frequencies, check-in field configuration, ICS-309/topic/poll settings, traffic settings, the closing email sections from the **Reports** tab, and the [auto-lobby and auto-close](/docs/net-managers/lobby-and-auto-close/) defaults. From that point on the two are independent: editing the net changes that occurrence only, and [Save to Schedule](/docs/net-managers/creating-a-net/) is the only thing that pushes an edit back the other way. It saves the net you're editing too.

Net staff, the rotation, and subscribers are never copied onto the net as a one-time snapshot. They stay on the schedule and are read each time a net needs an NCS assignment or a notification goes out.

## Subscriptions

Anyone can subscribe to a schedule from its **Subscribe** button in the Scheduler, or from the same button on the dashboard card of any net the schedule created, which is the same bell used for "notify me" elsewhere in ECTLogger. A subscriber can opt into the net starting, the net closing (with the log attached), and a reminder before it begins, each controlled from their own [profile](/docs/operators/account-and-profile/) notification settings, independent of whether they're staff. Net staff get their own operational reminder regardless of whether they've subscribed, since running the net is a duty, not a preference. Schedule owners and co-managers can see the subscriber list from the schedule's **Net Staff** dialog or the Staff tab.

A schedule can also be followed as a calendar or RSS feed without subscribing at all; see [Feeds](/docs/reference/feeds/).

## Merging schedules

If one net ended up with two or more schedules (one made before and one after a change of night, say), merge them into one so its history, subscribers, and staff are together.

1. On the **Schedule** page, click the merge button at the bottom right. It appears when you manage at least two schedules.
2. Tick each schedule to merge, then click **Merge Selected**.
3. Under **Select the master schedule**, choose the one to keep. The others are merged into it.
4. Read the **Merge summary**, then click **Merge**.

The summary shows how many nets, new subscribers, staff, and rotation members will move to the master schedule. Everything else moves with them: schedule overrides, skip dates (except any the master schedule already has), and prior topics. Anyone already on the master schedule isn't added twice, and rotation members from the other schedules join the end of its rotation.

The master schedule keeps its own settings. Where another schedule's settings differ, such as its night and time, its check-in fields, or its script, they're listed under **Settings that differ** and are dropped. Copy anything you want to keep onto the master schedule before merging.

The other schedules are deleted, and a merge can't be undone. A schedule's manager, its co-managers, and admins can merge it.

<figure>
  <img src="/docs/img/net-managers/merge-schedules.png"
       alt="The Merge Schedules dialog: a choice of master schedule between two schedules, a Merge summary of the nets, subscribers, staff, and rotation members moving to it, and a list of settings that differ, which will be lost.">
  <figcaption>The summary and the list of settings that differ come before anything is merged.</figcaption>
</figure>

## Related

Who can start and run nets from this schedule, and the NCS rotation order, are [Net staff and the NCS rotation](/docs/net-managers/net-staff-and-rotation/). The script and standing announcements themselves are [Scripts, notes, and announcements](/docs/net-managers/scripts-and-announcements/).
