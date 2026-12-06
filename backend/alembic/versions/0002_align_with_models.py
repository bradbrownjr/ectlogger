"""Make the database match the models where they differed.

Measured against production's schema on 2026-12-06 (see app/schema_compare.py
for the differences that do not count). What this changes:

- Drops template_announcements, a table from migration 036 that nothing
  reads; empty on production. Refuses if it holds rows.
- Makes three indexes unique as the models declare them: contact callsigns,
  sign-in provider short names, and sign-in codes. Each column was already
  unique (declared UNIQUE in its CREATE TABLE); the index beside it was a
  plain one under the same name, so this changes what is allowed in no way.
- Adds the indexes the models declare and the database lacked: the id
  indexes of seven tables, and forms.test_category.
- Names three unique rules as the models do (uq_chat_mute,
  uq_chat_net_mute, uq_whats_new_send_log_user_date). They were unnamed;
  SQLite can only rename one by rebuilding the table, which batch mode does
  (https://alembic.sqlalchemy.org/en/latest/batch.html, "Dropping Unnamed or
  Named Foreign Key Constraints" applies the same way to unique ones).

Not changed: app_settings' two maintenance banner times stay declared TEXT
though the models say DateTime. Changing the declared type copies the table
with CAST(... AS DATETIME), which turns '2026-12-24 15:00:00' into 2026
(tests/test_alembic.py), and SQLAlchemy stores a DateTime as that same text
either way (app/schema_compare.py).

Every step looks at the database first, so a database built from the models
(which already has all of this) passes through unchanged.

Downgrade is not supported: restore the backup taken before the upgrade
(the deploy scripts take one).

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-06
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: Union[str, Sequence[str], None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# (table, index name, column) for each index that becomes unique.
UNIQUE_INDEXES = (
    ("contacts", "ix_contacts_callsign", "callsign"),
    ("sign_in_providers", "ix_sign_in_providers_slug", "slug"),
    ("provider_sign_in_codes", "ix_provider_sign_in_codes_code_hash", "code_hash"),
)

# (table, index name, columns) for each index to add if missing.
PLAIN_INDEXES = (
    ("can_hear_reports", "ix_can_hear_reports_id", ["id"]),
    ("chat_mutes", "ix_chat_mutes_id", ["id"]),
    ("chat_net_mutes", "ix_chat_net_mutes_id", ["id"]),
    ("contacts", "ix_contacts_id", ["id"]),
    ("off_net_log_entries", "ix_off_net_log_entries_id", ["id"]),
    ("topic_history", "ix_topic_history_id", ["id"]),
    ("whats_new_send_log", "ix_whats_new_send_log_id", ["id"]),
    ("forms", "ix_forms_test_category", ["test_category"]),
)

# (table, name the models give it, columns) for each unique rule to name.
NAMED_UNIQUES = (
    ("chat_mutes", "uq_chat_mute", ["net_id", "muter_user_id", "muted_user_id"]),
    ("chat_net_mutes", "uq_chat_net_mute", ["net_id", "muted_user_id"]),
    ("whats_new_send_log", "uq_whats_new_send_log_user_date", ["user_id", "sent_date"]),
)

# Names batch mode gives the unnamed constraints it reflects, so they can be
# dropped (the fk pattern is app.database.NAMING_CONVENTION's).
REFLECTED_NAMING = {
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
}


def _foreign_key_actions(bind, table):
    """Each foreign key's ON DELETE/ON UPDATE, from SQLite itself.

    SQLAlchemy reads these only from a separate FOREIGN KEY clause, and these
    tables declare theirs inline (REFERENCES nets(id) ON DELETE CASCADE), so a
    rebuilt table would lose them. PRAGMA foreign_key_list reports them either
    way (https://www.sqlite.org/pragma.html#pragma_foreign_key_list).
    """
    rows = bind.execute(sa.text(f"PRAGMA foreign_key_list({table})")).fetchall()
    # Columns: id, seq, table, from, to, on_update, on_delete, match.
    return [r for r in rows if r[5] != "NO ACTION" or r[6] != "NO ACTION"]


def upgrade() -> None:
    bind = op.get_bind()
    # Only a SQLite database ever had the numbered migrations' schema. Any
    # other database starts from the models and is stamped at the newest
    # revision (app.database.init_db), so it never runs this.
    if bind.dialect.name != "sqlite":
        return
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    # ---- Refuse before changing anything ----
    if "template_announcements" in tables:
        rows = bind.execute(sa.text("SELECT COUNT(*) FROM template_announcements")).scalar()
        if rows:
            raise RuntimeError(
                f"template_announcements holds {rows} rows; nothing reads it, but "
                "this migration only drops it when empty. Check them, then delete them."
            )

    # ---- The unused table ----
    if "template_announcements" in tables:
        op.drop_table("template_announcements")

    # ---- Indexes that become unique ----
    for table, name, column in UNIQUE_INDEXES:
        current = {i["name"]: i for i in inspector.get_indexes(table)}
        if name in current and current[name]["unique"]:
            continue
        if name in current:
            op.drop_index(name, table_name=table)
        op.create_index(name, table, [column], unique=True)

    # ---- Indexes the database lacked ----
    for table, name, columns in PLAIN_INDEXES:
        if name not in {i["name"] for i in inspector.get_indexes(table)}:
            op.create_index(name, table, columns)

    # ---- Unique rules get the models' names ----
    for table, name, columns in NAMED_UNIQUES:
        existing = inspector.get_unique_constraints(table)
        if any(u["name"] == name for u in existing):
            continue
        unnamed = [u for u in existing if u["name"] is None and u["column_names"] == columns]
        # All three were created with AUTOINCREMENT, which reflection does not
        # carry over; without it a rebuilt table could reuse a deleted row's id.
        autoincrement = "AUTOINCREMENT" in (bind.execute(sa.text(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = :t"), {"t": table}
        ).scalar() or "").upper()
        actions = _foreign_key_actions(bind, table)
        with op.batch_alter_table(table, recreate="always",
                                  naming_convention=REFLECTED_NAMING,
                                  table_kwargs={"sqlite_autoincrement": autoincrement}) as batch:
            if unnamed:
                batch.drop_constraint(f"uq_{table}_{columns[0]}", type_="unique")
            batch.create_unique_constraint(name, columns)
            for _id, _seq, referred, column, referred_column, on_update, on_delete, _match in actions:
                fk_name = f"fk_{table}_{column}_{referred}"
                batch.drop_constraint(fk_name, type_="foreignkey")
                batch.create_foreign_key(
                    fk_name, referred, [column], [referred_column],
                    ondelete=None if on_delete == "NO ACTION" else on_delete,
                    onupdate=None if on_update == "NO ACTION" else on_update,
                )


def downgrade() -> None:
    raise NotImplementedError(
        "Revision 0002 has no downgrade. Restore the database backup taken before the upgrade."
    )
