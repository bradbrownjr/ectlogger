---
title: Radio plans
summary: Writing down or importing the channels a team uses in an emergency, what to try when one fails and when to listen, then adopting the plan, printing its card and seeing its channels first on the team's nets.
kind: How-to
audience: Team administrators and library editors
owner: KC1JMH
revised: 2026-12-25
review_by: 2027-12-23
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/team-leads/radio-plan/
---

# Radio plans

A radio plan says where your team meets on the air when something happens: the primary channel, what to try next when it fails, when to listen, and who may move everyone. A team can have several, such as "Storm activation" and "SKYWARN".

Open them from the team's page: **Radio**, then **Radio plans**. The menu also says how many plans and drafts there are.

## Write a plan

1. Click the **+** button at the bottom right. A team with no plans yet also has an **Add a radio plan** button.
2. Enter a **Name**. Fill in the rest as your team has decided it: what the plan is **For**, when to **Start listening**, what to do **If nobody is heard**, and **Who may order a switch**.
3. Under **Listening windows**, click **Add a window** for each time members should listen. Give it words, such as "First ten minutes of each hour", a start and end time, or both. Times are in the team's time zone, which is set under **Manage**, **Settings**.
4. Add a line under **Primary**, **Alternate**, **Contingency** or **Emergency**. These four steps are often called a PACE plan. A role can have several lines, tried from the top; the arrows move a line up or down.
5. For each line, choose the **Method**:
   - **Radio** picks a **Frequency** from the site's shared list. If yours isn't there, click **New frequency**. It is added to the shared list, with the same check for duplicates as on a net's form.
   - **Telephone**, **Winlink** and **Other** take a number, an address or a few words.
6. Fill in what helps: **Switch to it when**, what the line **Depends on** (a repeater site, commercial power, internet), and when it was **Last tested** and the **Test result**.
7. Click **Save draft**.

A plan holds up to 12 lines.

### Lines that would fail together

When two lines depend on the same thing, the plan says so: "Both depend on Mount Hope: 146.940 FM and 147.090 FM." If all of them do, it says "Every line depends on Mount Hope." It also says when one frequency is listed twice. These are notes. You can still save and adopt the plan.

## Import plans from a spreadsheet

Plans kept in a spreadsheet can be imported instead of typed. Team administrators and library editors can, while the team isn't archived. An import saves drafts. Members, printed cards and the team's channels on its nets stay as they are until someone adopts a draft.

1. On the **Radio plans** page, click the **Import radio plans** button at the top right.
2. Under **Templates and keys**, find **Radio plans** and download the **Blank template** or the **Example file**. The example's channels are made up.
3. Put each line of a plan on its own row and save the file as CSV UTF-8. Click **Choose a CSV file**, then **Upload and continue**.
4. Check the columns and values, read the **Review** step and click **Import**.
5. Open each plan, read its draft and adopt it.

The [roster import guide](/docs/team-leads/importing-your-roster-spreadsheet/) covers upload limits, corrections and import history. **Plan names**, under Templates and keys, downloads the plans the team already has.

### How rows are read

- Rows with the same **Plan name** make one plan.
- Enter **Purpose**, **Start listening**, **If nobody is heard** and **Who may order a switch** on a plan's first row. Leave them blank on its other rows.
- Lines are sorted from Primary to Emergency. **Order** sorts lines that share a role. Lines without it keep the file's order.
- A plan is imported whole. If one row has a problem, none of that plan is imported, and the other plans in the file still are. **Skip plan** leaves a whole plan out.
- Listening windows aren't in the file. Add them on the plan's page.

### A plan the team already has

Plans are matched by name, ignoring capitals.

- An adopted plan gets a draft beside it, and stays in force. The draft has the file's lines and no others. Its listening windows, and any plan text you left blank, are copied from the adopted plan.
- A file that matches the adopted plan makes no draft.
- A plan that already has a draft is refused: "This plan has a draft. Adopt or discard it first."
- An archived plan has to be restored first. If two plans share a name, rename one.

### Channels in the file

A radio line uses an entry in the shared frequency list when its frequency, mode, network, talkgroup, description, offset and both tones match. Otherwise the import adds a new entry. A new entry appears in every net's frequency list as soon as you import, as one added with **New frequency** does. The Review step names a similar entry and what differs, so you can correct the file first.

Give an offset its + or - sign. If your spreadsheet drops the + or a trailing zero, format those columns as text before typing.

### Columns

| Column | What it takes | Accepted values or format |
|---|---|---|
| **Plan name** | The plan the row belongs to. Required | Up to 100 characters |
| **Order** | Place among lines with the same role | A whole number from 1 to 999 |
| **Role** | The line's step. Required | Primary, Alternate, Contingency, Emergency |
| **Method** | How the line is reached. Blank means Radio | Radio, Telephone, Winlink, Other |
| **Frequency** | A radio line's dial frequency | As in the shared list, such as 146.940 |
| **Mode** | Required on a radio line | FM, AM, SSB, CW, GMRS, DMR, D-STAR, YSF, P25, NXDN, M17, VARA, Winlink, JS8Call, Packet, Data, Other |
| **Network** | The network or room of a digital mode. A radio line needs a frequency or a network | Up to 100 characters |
| **Talkgroup** | A digital mode's talkgroup | Up to 50 characters |
| **Description** | Callsign and town of the repeater | Up to 500 characters |
| **Offset** | A repeater's offset. Blank or 0 is simplex | MHz with a sign, such as -0.600 or +5.000 |
| **TX tone** | Tone you transmit | CTCSS such as 100.0, DCS such as D023, or NAC 293 |
| **RX tone** | Tone you receive | As TX tone |
| **Bandwidth** | Narrow or wide | N or W |
| **Detail** | The number, address or method. Required unless the line is Radio, where it stays blank | Up to 100 characters |
| **Depends on** | What the line needs, such as a repeater site or internet | Up to 4, separated by semicolons |
| **Switch to it when** | When to move to this line | Up to 100 characters |
| **Last tested** | The day it was last tried | 2026-11-01, or the date format chosen on the Columns step |
| **Test result** | How the test went | Up to 60 characters |
| **Purpose** | What the plan is for. First row only | Up to 250 characters |
| **Start listening** | When members start listening. First row only | Up to 250 characters |
| **If nobody is heard** | What to do then. First row only | Up to 250 characters |
| **Who may order a switch** | Who moves everyone. First row only | Up to 250 characters |

### Reverse it

Open the import and click **Reverse import**. Drafts that nobody has changed or adopted are deleted, along with any shared frequency the import added that nothing else uses. Adopted and edited drafts stay, and the page says why.

## Adopt it

A draft is seen only by the team's staff. To put it in force:

1. Open the draft and read it through.
2. Click **Adopt**.
3. Enter who approved it under **Approved by**, often someone at your EMA, and click **Adopt**. You can leave it blank, and the plan then says "Approval not recorded".

The adopted version is fixed. It records who adopted it and when, and keeps its own copy of every channel's settings.

## Change an adopted plan

Click **Edit**. Your changes go into a draft beside the adopted plan, which stays in force until you adopt the draft. **Discard draft** deletes the draft and leaves the adopted plan as it was.

The version it replaces moves to **Earlier versions** at the bottom of the page, where staff can still read it.

If someone changes a frequency in the shared list after you adopt, the plan keeps the settings you adopted and shows what is different, such as "TX tone is PL 141.3 (PL 100.0 in this plan)". Find out which is right. If the shared list is, click **Edit**, save the draft and adopt it: a draft takes the settings as they are when you save it.

## Print the card

Click **Print card** for a one-page PDF on Letter paper. It has everything on the plan, with the version, the date it was adopted, who approved it, and the time zone beside each time. It needs no internet to use, so print it before you need it and keep a copy with each radio.

On a draft the button is **Draft card**, and the page says "DRAFT, not adopted" across the top. A long plan prints smaller to fit the page, so keep the wording short.

## On the team's nets

On a net or schedule [linked to the team](/docs/net-managers/creating-a-net/), the frequency list starts with the channels in the team's adopted plans, primary first, each with its role and the plan's name. Nothing is ticked for you. Telephone, Winlink and other methods are not in the list.

Only the team's own members see that group. A net manager outside the team sees the ordinary list. Changing a plan never changes a net or schedule already saved.

## Archive a plan

Click **Archive**. Members no longer see the plan, and nets stop listing its channels first. To bring it back, click **Show archived** on the Radio plans page, open the plan and click **Restore**.

## Who sees what

- **Every teammate** (trainees, active members and reserves) reads the adopted plans and prints their cards. Who adopted a plan is shown to those who can see the team's directory.
- **Team administrators, roster managers and library editors** also read drafts, earlier versions and archived plans.
- **Team administrators and library editors** write, import, adopt, discard and archive.
- **Nobody outside the team** sees a plan or is told that one exists: not applicants, former members, section leaders or visitors.
- An administrator of the site in admin mode can read the adopted plans, and the read goes in the site's activity log.

Telephone numbers and Winlink addresses are hidden while Public mode is on. The card prints them.

The team's **History** tab lists each change under the **Radio plans** chip. It names the plan and its version, never what the plan says.
