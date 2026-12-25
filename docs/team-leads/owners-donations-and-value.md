---
title: Owners, donations and value
summary: Recording who owns each piece of team equipment, how it came in and what it is worth, transferring and disposing of it, receiving donations with an acknowledgment letter, the Form 8282 reminder, grant-funded equipment, and giving a member's own gear to the team.
kind: How-to
audience: Team administrators and equipment managers
owner: KC1JMH
revised: 2026-12-25
review_by: 2027-12-16
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/team-leads/owners-donations-and-value/
---

# Owners, donations and value

A team's gear often belongs to someone else. The county emergency management agency (EMA) owns most of it, members own their own radios, and a club may buy a radio and later hand it to the EMA. This page covers how the equipment list records that: who owns each item and who owned it before, how it came in, what it cost and is worth, what happened when it left, and the paperwork around a donation.

ECTLogger prepares documents and reminders. It files nothing with the IRS or a grant agency. **Have the club's accountant confirm anything about taxes.** This page repeats what the sources below say and does not add to them.

Team administrators and equipment managers see and change everything here, except an owner's name, which every teammate reads with the equipment list. Open the list with **Equipment** on the team's page; **Owners** is the button beside its title.

## Owners

The **Owners** page is the team's list of who may own an item. Click the **+** button to add one.

- **Name**: "Example County EMA" or "Example Radio Club".
- **Type**: **Agency**, **Organization**, **Member** or **Other**. An agency can be linked to one of the team's [served agencies](/docs/team-leads/served-agencies/), and a member to their roster record.
- For an **Organization**, tick **A nonprofit organization** to fill in its **501(c)(3) status** (**Yes**, **Applied for** or **No**), the **Effective date**, its **EIN**, and its **Mailing address**. These print on the acknowledgment letter. Only team administrators and equipment managers see them.

An owner is archived, never deleted, because the history of an item keeps naming it. An archived owner can't be chosen for a new item or a transfer. Choose **Show archived** to restore one.

Equipment that was on the list before owners existed keeps its owner: each distinct name that had been typed in the old **Owner** box became an owner of type **Other**. Open the owner and change its **Type** if it is an agency or an organization. Those items start with a history row reading "From the register before ownership history" and no date, because nobody recorded when they were acquired.

## Record how an item came in

When you add an item, **Owner** is a choice from this list. Pick one to also say **How it came in** and the **Date**. Leave it blank if nobody knows.

On an item's page, **Ownership and value** has everything else. Click **Edit details**:

- **How it came in**: **Purchased**, **Donated**, **Grant-funded**, **On loan**, **Transferred in** or **Not known**; the date; and who it was **Acquired from**.
- **Cost** and **Replacement value**, in dollars.
- **Insured**: **Yes**, **No** or **Not known**, with a note such as whose policy covers it.
- **Last physical inventory**: the day someone last counted it.

Cost, value and insurance are never shown to teammates, and the team's history records that a field changed, never what it changed to.

## Transfer ownership

On the item, under **Ownership and value**, choose **More**, then **Transfer ownership**. Choose the **New owner**, the **Date transferred**, and add a note if you like. The ownership history lists every owner the item has had, newest first. Each row can carry one document, such as a transfer memo: choose **More** on the row, then **Attach a document** (PDF, JPG or PNG). The file is private and downloads only for team administrators and equipment managers. A document is set once; to change it, correct the row and attach the new one to the correction.

Changing who owns an item never moves it. Where it is and who has it are still the [custody steps](/docs/team-leads/equipment/#check-items-out-and-back-in).

## Record a disposal

**Record disposal**, under **More**, is for an item that has left the team for good. Choose the **Reason**: **Sold**, **Scrapped**, **Returned**, **Given away**, or **Used up or handed out for the team's purpose**; the **Date disposed of**; and for a sale, the **Sale price**.

Disposing of an item retires it. A kit with items still inside can't be disposed of until they are moved or retired, the same rule as retiring. A disposed item can't be restored from the list; the page says why. If the disposal was entered by mistake, correct it.

## Correct a row

Nothing in the ownership history is edited or deleted. If a row is wrong, choose **More** on it, then **Correct**, fill in what it should have said, and say **What was wrong**. The correction is a new row that names the one it replaces. The original stays on the page, struck through. The current owner is always the newest row's.

## Donations

A donation is recorded on the row where the item was acquired. On an item that came in by donation, click **Add donation details** on that row:

- The **Donor on the roster**, or the **Donor name** and **Donor mailing address** for anyone else. The address is stored encrypted.
- **Date received**, **What was given**, the **Condition when received**, and the **Value the donor stated**, if the donor gave one.
- **The owner signed Form 8283, Section B** and **The donor stated a value of $500 or less**. They matter for the Form 8282 reminder below.

### Acknowledgment letter

When the owner is a nonprofit, the donation row has **Print acknowledgment letter**. It opens a letter with the organization's name, address and EIN, the donor's name, the date received, a description of the property, and the sentence "No goods or services were provided in return for this contribution." It never states a value, even when the donor gave one. IRS Publication 1771, Rev. 11-2023, page 3, describes what such an acknowledgment says. Click **Download PDF** to get the letter on paper-white pages.

If the organization has no EIN or address on the Owners page, the letter says what is missing. The app does not send the letter. Review it, send it yourself, and click **Mark sent** to record the day. A donation to an owner that is not marked a nonprofit has no letter.

### Form 8282

The IRS asks a charity that sells or otherwise disposes of donated property within three years of receiving it to report that on Form 8282 when the donor's Form 8283 Section B was signed. The form is due 125 days after the disposal. IRS Form 8282 (Rev. 10-2021) lists two exceptions: an item the donor stated at $500 or less, and an item consumed or distributed for the charitable purpose.

ECTLogger turns that into a reminder. When an item with **The owner signed Form 8283, Section B** ticked is disposed of within three years of the date it was received, and neither exception applies, **Needs attention** shows "Form 8282 due by" and the date to team administrators and equipment managers, and the donation shows the same line. The row is marked overdue once the date has passed. Click **Mark Form 8282 filed** after you have filed it yourself and the reminder goes away.

The reminder counts a disposal on the third anniversary of receipt as within three years. That boundary is not settled by the sources above, so the reminder errs toward showing.

## Grant-funded equipment

Choose **Grant-funded** under **How it came in** and the form adds **Funding source**, **Award number** (the Federal Award Identification Number) and **Federal share (%)**. 2 CFR 200.313(d)(1) lists these among what a property record for equipment bought with federal funds holds, along with the disposition data that **Record disposal** captures. 2 CFR 200.313(d)(2) asks for a physical inventory of such equipment at least every two years, and 2 CFR 200.310 asks for insurance equal to what the recipient carries on its own property.

When a grant-funded item's last physical inventory is missing or more than two years old, **Needs attention** shows "N grant-funded items to count", the item shows **Inventory due**, and the equipment list has an **Inventory due** filter. Enter the day in **Last physical inventory** to clear it. It is a reminder only; nothing stops an item from being used.

## Give a member's own item to the team

A member who wants to hand a radio to the team opens their own record, goes to the **Stations** tab, and clicks the gift icon on the item in **Equipment**. The member has to be a trainee, active member or reserve. Team administrators and equipment managers can do the same on a member's behalf.

Choose **Who owns it**, tick the box to confirm, and click **Give to the team**. The item becomes a team item with the same category, make, model and serial number. It is recorded as a donation from that member, received today, and it leaves the member's own list. Where it is does not change: it stays with the member until someone records a handoff. A station that used the item is named in the dialog and the item is taken out of it. If anything fails, nothing changes.

## Reports

At the bottom of the **Owners** page:

- **Equipment by owner** downloads a spreadsheet of every item: owner, how it came in, cost, replacement value, insurance, the grant details, last inventory, status, and the disposal date and price.
- **Donations received** downloads the donations for a **Year** (or all years): donor, date, description, the value the donor stated, owner, and when the acknowledgment went out.

Both are CSV files. They hold costs and donor names, so keep them with the team's records.

## History

The team's History tab records each owner added, changed, archived or restored, each ownership row and correction, each document attached, each donation recorded or changed, the acknowledgment marked sent and Form 8282 marked filed, and each report downloaded. An entry names the item and the owner. It never holds an amount, an EIN, a donor's address or a note. See [Exports and history](/docs/team-leads/exports-and-history/#history).

## Sources

- IRS, [Publication 1771, Charitable Contributions: Substantiation and Disclosure Requirements](https://www.irs.gov/pub/irs-pdf/p1771.pdf), Rev. 11-2023, page 3.
- IRS, [Form 8282, Donee Information Return](https://www.irs.gov/forms-pubs/about-form-8282), Rev. 10-2021.
- [2 CFR 200.313, Equipment](https://www.ecfr.gov/current/title-2/section-200.313) and [2 CFR 200.310, Insurance coverage](https://www.ecfr.gov/current/title-2/section-200.310).

Maine nonprofit rules were not checked.
