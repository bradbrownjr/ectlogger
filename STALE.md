# Stale code: deferred cleanup

Intentional technical debt: temporary implementations and compatibility shims
kept on purpose, each with a condition for removing it.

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
