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


## team_assets.held_note column

**What:** `team_assets.held_note` (`backend/app/models.py::TeamAsset.held_note`),
and the `held_note` field the add form still sends (`schemas.py` TeamAssetCreate),
which now goes only to the item's first custody event.

**Why it still exists:** it held a plain-text copy of the newest handoff note.
The note now lives only on `team_asset_custody_events.note`, encrypted; nothing
writes the column and migration `0023` sets it to NULL. Dropping a column on
SQLite rebuilds the table, so it waits for a release of its own.

**Remove when:** Teams has shipped to production and a release has passed.
Drop the column in a new Alembic revision and remove it from the model.

**Added:** 2026-12-16, branch teams/custody (not yet committed).

## team_assets.legal_owner column

**What:** `team_assets.legal_owner` (`backend/app/models.py::TeamAsset.legal_owner`).
Nothing writes it: the add and edit forms no longer take it, and the register reads
the owner's name from `team_asset_owners` through `team_assets.owner_id`.

**Why it still exists:** migration `0024_team_asset_owners` turned each distinct value
into an owner of type "other" and pointed the items at it, and the column was left as
it was so a restored backup or a rollback to the release before still has the typed
text. Teams has not shipped yet; it is dropped with the release after it does.

**Remove when:** Teams has shipped to production and one further release has gone
out. Drop the column with a revision and remove it from the model. The API and the
frontend no longer carry it (removed with the owners screens).

**Added:** 2026-12-16, branch `teams/owners` (roadmap M3A-6).

## Earlier address of a team's activities

- **What:** `?tab=board` and `?tab=board&board=12` still open the Activities tab and an activity (`frontend/src/utils/activities.ts::activityAddress`, and the `board` parameter dropped in `Activities.tsx` and `TeamHome.tsx`). `POST /tag-boards` also still takes `is_meeting: true` with no `kind`.
- **Why it still exists:** the Teams test site sent overdue emails and showed QR codes with the old address before M1A-11.
- **Remove when:** Teams has been on production for 90 days, and no QR code printed from the test site is in use.
- **Added:** 2026-12-23, M1A-11.
