# Database Migrations

**Frozen at 111 (2026-12-06).** Schema changes are now Alembic revisions in
`backend/alembic/versions/`, run by `backend/scripts/upgrade_db.py`. Do not add a
numbered script here. These stay for a database older than 111: run the ones it
lacks, in order, then `upgrade_db.py`. See `docs/DEVELOPMENT.md` "Database
Migrations". The content guidelines below apply to Alembic revisions too.

This folder contains the numbered database migration scripts for ECTLogger.

## How Migrations Work

Migration scripts are one-time Python scripts that modify the database schema (add columns, tables, etc.) for existing installations. Once a migration has been applied to all environments, the script file can be deleted.

Fresh installations don't need migrations - they get the current schema from `models.py`.

## Migration content guidelines

Migrations should only contain schema changes (add/modify columns,
tables, indexes). Do not commit instance-specific data fixes
(e.g. seeding one deployment's roster data) as numbered migrations —
self-hosters will run these against their own databases. Do data
fixes via the admin UI or an uncommitted one-off script instead.

## Running a Migration

```bash
cd ~/ectlogger
python3 backend/migrations/XXX_migration_name.py
sudo systemctl restart ectlogger
```

## Creating a New Migration

1. Create a new file: `XXX_description.py`
2. Use this template:

```python
"""
Migration XXX: Description of what this migration does
"""
import sqlite3
import os

def migrate(db_path: str = None):
    if db_path is None:
        db_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'ectlogger.db')
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    try:
        # Check if column already exists
        cursor.execute("PRAGMA table_info(table_name)")
        columns = [col[1] for col in cursor.fetchall()]
        
        if 'new_column' not in columns:
            print("Adding 'new_column' to table_name...")
            cursor.execute("ALTER TABLE table_name ADD COLUMN new_column TEXT")
            conn.commit()
            print("Migration completed!")
        else:
            print("Column already exists. Skipping.")
            
    except Exception as e:
        conn.rollback()
        print(f"Migration failed: {e}")
        raise
    finally:
        conn.close()

if __name__ == "__main__":
    migrate()
```
