"""Roster import (TEAM-MANAGEMENT-NOTES.md 5.11): a CSV file is uploaded,
mapped, previewed, reviewed, committed and, while its source is kept,
reversed.

- kinds.py: the supported kinds and their handlers.
- members.py and equipment.py: matching, writes, reversal and downloads for each kind.
- targets.py: what a column can fill (members kind, template v1).
- csvfile.py: reading the upload, its limits and its header row.
- rows.py: one row's values, its match, its field-by-field preview and its
  outcome. Pure apart from the team state it is handed.
- service.py: batches: upload, mapping, decisions, commit, reverse,
  downloads and retention.

The invariant every part keeps: an import changes only what its accepted
rows say, through the same write functions and validation as a hand edit
(app/teams/members.py, app/schemas.py); a blank cell never erases or sets
anything; importing never invites, emails, links an account, grants a
permission, changes a sharing choice, or verifies anything.
"""
