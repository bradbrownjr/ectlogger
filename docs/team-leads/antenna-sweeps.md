---
title: Antenna sweeps
summary: Record standing wave ratio readings, compare setups and count a sweep toward a maintenance task.
kind: How-to
audience: Team administrators and equipment managers
owner: KC1JMH
revised: 2026-12-23
review_by: 2027-12-16
applies_to: ECTLogger, hosted and self-hosted
permalink: /docs/team-leads/antenna-sweeps/
---

# Antenna sweeps

A sweep measures standing wave ratio (SWR) across a range of frequencies. It tells you how well the antenna system matches the equipment at the point where you measured it. A low SWR alone cannot tell you whether another station can hear you. Check coverage on the air.

## Describe the setup

Open **Equipment** and choose the kit or an item. Under **Antenna systems**, choose **Add antenna system**. Give the setup a name, choose its components and describe the installation. For example, a backpack kit might use a 2 m J-pole and 10 m of feed line. Include the mounting height and how you ran the cable. If you choose a team location the team doesn't support, its name shows only to team staff.

Listing a component leaves it in its current custody. If you swap the feed line, record the moves in [Equipment](/docs/team-leads/equipment/) and edit the system to select the replacement.

Changing the components, place or installation creates a setup version. Changing the name or notes keeps the same version. Open **Setup versions** to see what each sweep tested. **Sweep needed** appears if you have no sweep yet, the setup has changed since the latest sweep or a component has left the kit.

## Record a sweep

1. Choose **Record sweep**. Enter the test date and choose the operator or type a name. If you aren't equipment staff, you can choose yourself, or a teammate if you can see the team's directory. Choose **Baseline** for a reference measurement.
2. Enter the instrument, calibration and measurement point, such as the radio end of the feed line. Describe the height, cable, tuner setting and surroundings so someone else can repeat the test.
3. Enter the frequency range in MHz and, if known, the sample spacing in kHz. Use **Add row** for each additional reading, up to 2,000.
4. Use the manufacturer's instructions and your team's procedure to decide which limits apply. You can enter an upper limit for each frequency and name the procedure under **Limit from** or choose it from the library. ECTLogger flags readings above the limits you enter. You choose the result.
5. For an older test, check **Entered from a past record** and give its source. Check the setup first. A new entry uses the current setup version.
6. Choose a maintenance task if the sweep should count as work on that task. Save, then use **Attach file** for a plot, photo or analyzer export, up to 10 files for each sweep. ECTLogger does not read the file, so type in the readings you want to compare.

## Count a sweep as maintenance

Equipment staff and the task's responsible member or backup can choose a task on the kit or a component. A holder without a task assignment can still record the sweep separately. A member who only has access through an assignment must choose a task.

Choosing a task adds a [maintenance record](/docs/team-leads/maintenance/) with the operator, date, result and summary. A pass can satisfy the task. A sweep without a task leaves maintenance and readiness unchanged.

## Review and compare

Open the system and choose **Details** to check the readings and files. Equipment staff choose **Review** and enter an outcome note for a reported sweep. Staff entries already count as reviewed.

Use **Correct** to add a replacement entry on the original setup version. This also corrects any linked maintenance record. The original stays in the history as **Superseded** and drops out of comparisons.

Choose **Compare**. ECTLogger looks for the newest other baseline on the same version, then an earlier sweep on that version, then an earlier sweep on another version. Use **Compare with** to pick another test. Check the warnings above the readings before drawing conclusions. A different cable or measurement point can change the readings. **No reading** means that sweep has no sample at that frequency.
