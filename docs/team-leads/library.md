---
title: The team library
summary: Adding files, links, written pages, checklists and pinned shared references to a team's library, choosing who sees each one, editions and review dates, replacing a file, earlier versions of a page, removing an item, and giving someone the Library editor permission.
kind: How-to
audience: Team administrators and library editors
owner: KC1JMH
revised: 2026-12-10
review_by: 2027-12-09
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/team-leads/library/
---

# The team library

A team's library is where it keeps the documents its people work from: the plan, a procedure, a checklist for a deployment, a mutual-aid agreement, a form. Each team has its own, and it sits beside the **shared library**, a list of public documents from other organizations that any team can pin. Team administrators and library editors add and change what is in it. Everyone else reads what they are allowed to see.

## What the library holds

An item is one of four kinds.

<div class="table-scroll" markdown="1">

| Kind | What it is |
|---|---|
| **File** | An uploaded PDF, office document, text file or image. Members download it |
| **Link** | A web address to a document kept somewhere else |
| **Page** | A page you write in the library, in the same Markdown editor the net script uses. A checklist is a page of checklist items |
| **Pinned reference** | A document from the shared library that the team has chosen to show, with a note of its own |

</div>

Open the library from the team's page: the **Library** tile opens it, and says how many items there are and how many are due for review. The page shows **Our materials**, grouped under a heading for each category that has an item, and **Shared references**, which holds only what the team has pinned. A line at the bottom, **More in the shared library**, opens the full shared list. A person who may change the library also sees an **Add to the library** button at the bottom right.

Each item is two lines: its title with its tags at the end (Draft, who can see it, Review due), and below it the edition or file name. Click the row, or the arrow at its end, to open it up: the description, the owner and deputy, and for a pin the team's note and the date the reference was last checked. The buttons for a person who may change the library (**Edit**, **Replace file**, **Remove**) are in the opened row. On a computer they also appear when you point at a row or tab to it.

## Add an item

1. Click **Add to the library** and choose **Upload a file**, **Add a link**, **Write a page** or **Pin a shared reference**.
2. Fill in the form. Only the **Title** is required, plus the file, the **Web address**, the **Page text** or the **Shared reference** for that kind.
3. Click **Save**.

A new file, link or page starts as a **Draft**, which only team administrators and library editors can see. Open it with **Edit** and set **Status** to **Adopted** when it is ready for the people it is for. A pinned reference starts as **Adopted**.

### Upload a file

Click **Choose a file**. The file must be 20 MB or less and one of these types: PDF, DOCX, XLSX, PPTX, ODT, ODS, ODP, TXT, CSV, MD, PNG, JPG or JPEG. ECTLogger decides the type from the end of the file name and then checks that the contents match that type. A file that fails is refused with "Upload a PDF, office document, text file or image." A file over the limit is refused with "The file is larger than 20 MB.", and an empty one with "The file is empty."

A text, CSV or Markdown file is also refused if it contains binary data or starts as a web page or other markup. A file renamed to get past the list fails the same check.

Members always download a file; it never opens as a page in the browser.

### Add a link

Type the **Web address**. It must start with `http://` or `https://`. Anything else is refused.

### Write a page

Type the **Page text**. The editor is the same one the net script uses, with a preview. For a checklist, click the **Checklist item** button to start a line with a box, or start the line yourself with `- [ ] `. The boxes are there for reading and printing. Ticking one saves nothing.

A page can be up to 100,000 characters.

### Pin a shared reference

Choose the **Shared reference** from the list. You can also pin from the shared library itself: **More in the shared library** (shown to a person who may change the library) opens it for this team, with a **Pin** button on each entry, and entries already pinned say so. A team pins each reference once, and a reference that is already pinned is not in the list. The **Title** fills in from the reference, and you can change it. The **Note for this team** is shown with the pin: use it to say how your team uses the document, such as which chapter applies.

A pin is only a pointer. Removing it takes the reference off your team's list and leaves it in the shared library.

## The fields

<div class="table-scroll" markdown="1">

| Field | What it does |
|---|---|
| **Title** | The name shown in the library. Up to 200 characters |
| **Category** | Where the item is listed: Manual, Procedure, Checklist, Agreement, Form, Training, Site guide, Reference or Other. The library lists them in that order |
| **Description** | A line or two shown under the title |
| **Edition** | The version of the document, such as "3" or "July 2025" |
| **Effective date** | When the document took effect |
| **Review date** | When someone should check the document again. Once the date has passed, the item shows a **Review due** tag |
| **Owner** and **Deputy** | The people on the team's roster who look after the document. The boxes appear only if you can see the team's directory |
| **Status** | **Draft**, **Adopted** or **Replaced by** |
| **Replaced by** | The item that took over from this one. It appears when the status is **Replaced by** |
| **Who can see it** | **Public**, **Members** or **Staff** |

</div>

A pinned reference shows only the **Title**, **Note for this team**, **Status** and **Who can see it**. Its edition and dates are the shared reference's own.

**Owner** and **Deputy** can be a trainee, active member or reserve, and whoever holds the role now stays in the list. Naming someone gives them no permission. Their names show only to people who can see the directory, so a public item never reveals who is on the roster.

A **Review due** tag is a prompt and nothing more. The item stays where it is until you change it.

## Who can see an item

Pick **Who can see it** for each item:

<div class="table-scroll" markdown="1">

| Choice | Who sees it |
|---|---|
| **Public** | Anyone who can see the team's page. That is everyone for a listed team. A team that is hidden shows nothing to outsiders, so there it is only the people who can see the team |
| **Members** | Trainees, active members and reserves, and the team's administrators, roster managers and library editors |
| **Staff** | Team administrators, roster managers and library editors |

</div>

A **Draft** is seen only by team administrators and library editors, whatever **Who can see it** says. It stays that way even when the team is archived. An item a person may not see is not in their list, and opening its address says "Library item not found.", the same as for an item that doesn't exist.

A roster manager can read **Staff** items but can't change the library without the Team administrator or Library editor permission. A site administrator in admin mode reads **Public** and **Members** items only, never a draft or a **Staff** item. See [Supporting a team in admin mode](/docs/admins/teams-support/).

People who can change the library see a small tag on each item with its **Who can see it** choice, and a **Draft** tag for a draft. Other people see neither.

## Editions, owners and replacing an item

Use the **Edition**, **Effective date** and **Review date** to show which version is in force. When a new document takes over from an old one, add the new item, then **Edit** the old one, set **Status** to **Replaced by** and choose the new item in **Replaced by**. The old item shows "Replaced by" and the new title. On a page, that tag links to the new one.

Removing the item that replaced another leaves the old item marked "Replaced", with no title.

## Replace a file

Click **Replace file** on a file item and choose the new file. The item keeps its title, dates and place in the library, and members who open it get the new file. The same size and type rules apply.

The earlier file is kept, for people who can change the library only. Open the item with **Edit** and look under **Earlier files**: each shows its name, date, who uploaded it and its size, with a **Download** button. Members never see or download an earlier file.

## Earlier versions of a page

Every save that changes a page's text adds a version to the list. Open the page and look under **Earlier versions**, which only team administrators and library editors see. Each row shows when it was saved and by whom, and the newest is marked **Current**. Click a row to read that version. A version can be read but not restored: to bring text back, copy it from the version into **Edit**.

## Download a page as a PDF

Anyone who can read a page can click **Download PDF** on it. The file starts with the team's name and the page title, then the edition and dates, then the text, with the page's address at the end so a printed copy says where to find the latest. Each sheet is footed with the team and page names and "Page X of Y". The button is off while a page is empty.

## Remove an item

1. Click **Remove** on the item.
2. Read "It is deleted for everyone on the team, with its earlier versions." and click **Remove**.

Removing an item deletes its uploaded files, including the earlier ones, and every earlier version of a page. It can't be undone. If you may want it later, set it back to **Draft** instead, which hides it from members and keeps it.

## Give someone the Library editor permission

A team administrator gives it. It is the same step as for the other permissions.

1. On **Manage**, open **Permissions**, and click **Add**.
2. Choose the **Member**. They must be a trainee, active member or reserve with an account.
3. Choose **Library editor** as the **Permission**, and click **Add**.

A library editor can add, change, replace the file of and remove items, and sees drafts and **Staff** items. It covers the whole team, and it gives nothing else: no access to the roster, to applications or to the team's settings. Owner and deputy names appear to a library editor only if they can see the team's directory. **Remove** on the permission takes it back, and the permission stops working while the person is Former, Interested or External. A team doesn't need one. A team administrator can do everything a library editor can.

## An archived team

While a team is archived, nobody can add, change, replace or remove anything in its library. Its team administrators and library editors can still read all of it, drafts included. **Restore** on the team's **Manage** page brings editing back.

## History

Each change is recorded on the team's History tab: an item added, changed, its file replaced, or removed, with the item's title. A change names the fields and never what they were changed to. See [Exports and history](/docs/team-leads/exports-and-history/#history).

## Next

[Setting up a team](/docs/team-leads/setting-up-a-team/) covers giving out permissions. [Roles and permissions](/docs/reference/roles-and-permissions/#teams) lists who may do what. A member looking for the library reads [Your team record](/docs/operators/your-team-record/#find-your-teams-library).
