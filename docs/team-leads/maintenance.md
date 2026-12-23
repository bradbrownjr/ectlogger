---
title: Maintenance
summary: Set service intervals, record inspections and repairs, and print the team's work list.
kind: How-to
audience: Team administrators and equipment managers
owner: KC1JMH
revised: 2026-12-23
review_by: 2027-12-16
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/team-leads/maintenance/
---

# Maintenance

Open **Equipment** and choose an item. Under **Maintenance**, choose **Add task**. Use the manufacturer's instructions and the owner's requirements to decide what needs checking, how often, and what counts as a pass.

## Set the plan

1. Name the task and enter the procedure and acceptance criteria. You can link a document from the team's library.
2. Choose a responsible member and backup if someone is assigned. Either can record work on this task.
3. Choose the readiness impact. **Advisory** records the result. **Review** and **Blocking** call attention to an overdue task or a failed result. A failed **Blocking** task can also prevent return to service.
4. For recurring work, set an interval and first due date. Count from **Scheduled due date** for a fixed schedule or **Completion date** to allow a full interval after the work. For a monthly task due April 15 and passed April 20, the next date is May 15 on a fixed schedule or May 20 from completion. A shorter month uses its last day.
5. Enter the number of days of advance notice. Team administrators can change **Time zone** under **Manage > Settings > Team calendar**. A new team starts in its creator's browser time zone.

Choose **After return** or **After repair** to open a check on that handoff. An item counts as returned when it moves from a member to a place or a kit, whether by return, transfer, or a correction. It counts as back from repair when it moves out of repair to a place, a member, or a kit, including by a correction. If an after-return check is still open, returning the item again does not add a second check. **Before checkout** opens when you add the check and when equipment comes back into stock. It has no deadline. The checkout dialog lists outstanding checks for the item and its contents. You can still check it out.

Choose **More**, then **Apply a template** to copy a category template onto an item. Manage the team's templates under **Equipment > Maintenance > Templates**. The starter names have no interval. Editing a copy affects only that item. Earlier work keeps the instructions it was recorded under.

For equipment that needs no scheduled maintenance, choose **No scheduled maintenance** and enter the reason and review date. An item stays **Not reviewed** until someone chooses a plan. Use the **Not reviewed** filter on the equipment list to find those items.

## Record a result or defer a task

Choose **Record work** beside the task. Enter the date, performer, work and result. Include units with measurements. For an outside technician, type the performer's name. Equipment staff can choose anyone on the roster as the performer. A responsible member or backup can choose themselves, or a teammate if they can see the team's directory. Attach PDF, JPG or PNG evidence, up to 10 files for each record. To enter a paper log, select **Entered from a past record** and name the source. For a repair outside the plan, choose **Record unscheduled work**.

A pass advances the schedule. Failed and inconclusive attempts keep the existing due date. **Last passed** shows the last qualifying work. **Last tried** shows a later unsuccessful attempt. To fix a mistake, open **Correct record** in the work history. Both entries stay visible.

Choose **More** beside the task, then **Defer** to record a reason and a revised target. The original due date and any failed result stay on the item. The task becomes overdue after the revised target passes.

## Check readiness and print the work list

A kit lists the components needing attention. The task names show to equipment staff, the holder, and the task's responsible member and backup. Other teammates see only that the item or component needs attention. The names of the responsible member and backup show to anyone who can see the team's directory. Recording a kit inspection completes only that inspection. Recording work leaves the item with its current holder or location.

When returning an item to service, read the blocking tasks and their latest results. A blocking task whose latest result is **Failed** must be resolved before the item returns to service. An item received from repair can still be recorded as out of service.

Open **Equipment > Maintenance** for the due queue. Filter by task name, item, kit, location, holder, responsible member, due dates or last result. Choose **Print work list** to download the filtered list as a Letter-size PDF. A person working from paper can fill in the date, performer and result for later entry.
