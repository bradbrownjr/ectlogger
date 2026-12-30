# Stale code: deferred cleanup

Intentional technical debt: temporary implementations and compatibility shims
kept on purpose, each with a condition for removing it.

## MUI icon import alias for Vite 8

**What:** `frontend/vite.config.ts`, the `resolve.alias` entry that points
`@mui/icons-material/<Icon>` at `@mui/icons-material/esm/<Icon>`.

**Why it still exists:** MUI v5 ships each icon as a CommonJS file. Vite 8 hands a
default import of CommonJS over as the whole `module.exports` object, so without the
alias every icon renders as an object and React throws error #130 on every page.

**Remove when:** `@mui/icons-material` in `frontend/package.json` is 6.x or later
(its exports map resolves the ES module copy itself). Remove the alias, run
`npm run build`, and open a page with icons to confirm.

**Added:** 2026-12-01, commit 24edb4a.

## Databases from before Alembic

**What:** the numbered scripts in `backend/migrations/` (frozen at 111); the
"unstamped" branch of `backend/app/database.py::init_db` (the fifth-week column
patch and `create_all` at startup); the unstamped handling in
`backend/scripts/upgrade_db.py`; `latest_migration` in
`backend/app/backup/archive.py` and the numbered-migration messages in
`backend/scripts/backup.py` restore.

**Why it still exists:** a self-hosted instance, or a backup, from before
2026-12-06 has no Alembic revision. It runs the numbered scripts it lacks, then
`upgrade_db.py` stamps it at the baseline (`0001`). Until it does, startup keeps
behaving as it always did.

**Remove when:** production, beta, alpha and the Teams copy all report
`upgrade_db.py --check` current, and 2027-12-06 has passed (a year for
self-hosted instances and stored backups to catch up). Then delete
`backend/migrations/`, the unstamped branches, and `latest_migration`; keep
`alembic/baseline_schema.sql` while revision `0002` exists.

**Added:** 2026-12-06, branch `feature/alembic`.

## Leftover test files in /tmp

**What:** on the development machine only, nothing in this repo:

- `/tmp/ect-*`, `/tmp/ectlogger-*` and `/tmp/ectreview.*`: test builds, logs,
  screenshots, PDFs and test databases, about 15,000 files. The biggest are
  `ect-toolbar-check`, `ect-v3-tests-*` and `ect-team-check.*`.
- `/tmp/claude-1000/s/015320164842/scratchpad`: two Python environments (`pv`, `av`) and
  `txreview-b`, about 17,000 files.
- `/tmp/claude-1000/s/645932473536/scratchpad/v2`: about 16,000 files.
- `/tmp/claude-1000/s/610251653348/scratchpad` and `/tmp/claude-1000/s/880292140854/scratchpad`:
  about 7,500 files.

**Why it still exists:** left by earlier work sessions and found on 2026-12-30, after
`/tmp` ran out of room for more files. Nobody has checked the contents in full.

**Before removing:** follow "Housekeeping" in the global `CLAUDE.md`. Look inside
each folder for unsaved work and anything worth keeping, check that no program or
open session uses it, and ask Brad about anything unclear.

**Remove when:** now, once those checks pass. Delete this entry when none of the paths
above exist. The system also deletes `/tmp` files that go unused for 10 days, so some
may already be gone.

**Added:** 2026-12-30.

## Finished worktrees from feature/teams

**What:** 67 `ectlogger-*` worktrees beside this repo, whose branches are merged into
`feature/teams`. List them with
`git branch --merged feature/teams --format='%(worktreepath) %(refname:short)'`.

**Why it still exists:** each one was kept after its branch was merged. The session-start
report only counts work that has reached main, so it doesn't list most of these.

**Before removing:** run `git status` in each one. A merged branch can still hold edits
that were never committed; if there are any, stop and ask Brad. Then use
`git worktree remove` and `git branch -d`. Most `node_modules` folders in them are links
to a shared copy, so leave what the links point to.

**Remove when:** now, once those checks pass. Delete this entry when that command lists
only `feature/teams` and branches still being worked on.

**Added:** 2026-12-30.
