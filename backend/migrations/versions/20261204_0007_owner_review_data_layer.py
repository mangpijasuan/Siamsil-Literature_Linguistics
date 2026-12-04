"""Owner Review Center data layer (RC-1): row versions, decision records, revisions, append-only audit

Revision ID: 20261204_0007
Revises: 20261027_0006
Create Date: 2026-12-04

docs/SZSD_OWNER_REVIEW_CENTER_V1.md, section 5.1. Additive and reversible: no existing row is changed, the
imported `raw` data is untouched, and nothing here publishes or releases a dataset.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "20261204_0007"
down_revision: Union[str, None] = "20261027_0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

RECORD_KINDS = ("review", "approval", "revision", "declined", "deferral")
APPEND_ONLY_TABLES = ("dictionary_review_records", "dictionary_revisions", "audit_events")


def upgrade() -> None:
    # Optimistic concurrency: every change to a sense or entry increments its version.
    op.add_column("dictionary_senses", sa.Column("row_version", sa.BigInteger(), nullable=False, server_default="1"))
    op.add_column("dictionary_entries", sa.Column("row_version", sa.BigInteger(), nullable=False, server_default="1"))
    op.create_index("ix_dictionary_senses_review_state", "dictionary_senses", ["review_status", "status"])

    kinds = ", ".join(repr(k) for k in RECORD_KINDS)
    op.create_table(
        "dictionary_review_records",
        sa.Column("position", sa.Integer(), nullable=False, autoincrement=False),
        sa.Column("record_id", sa.String(64), nullable=False),
        sa.Column("import_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("origin", sa.String(8), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("sense_id", sa.String(16), nullable=False),
        sa.Column("actor_code", sa.String(8), nullable=False),
        sa.Column("decided_on", sa.Text(), nullable=False),
        sa.Column("batch", sa.Text(), nullable=True),
        sa.Column("content_hash", sa.String(64), nullable=True),
        sa.Column("expected_row_version", sa.BigInteger(), nullable=True),
        sa.Column("record", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("position >= 0", name="ck_dictionary_review_records_position"),
        sa.CheckConstraint(f"kind IN ({kinds})", name="ck_dictionary_review_records_kind"),
        sa.CheckConstraint("origin IN ('import', 'web')", name="ck_dictionary_review_records_origin"),
        sa.CheckConstraint("sense_id ~ '^(ZD|ZS)-[0-9]{6,}$'", name="ck_dictionary_review_records_sense_id"),
        sa.CheckConstraint(
            "(origin = 'import' AND import_id IS NOT NULL)"
            " OR (origin = 'web' AND import_id IS NULL AND content_hash IS NOT NULL AND expected_row_version IS NOT NULL)",
            name="ck_dictionary_review_records_origin_fields",
        ),
        sa.ForeignKeyConstraint(["import_id"], ["review_imports.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("position"),
        sa.UniqueConstraint("record_id"),
    )
    op.create_index("ix_dictionary_review_records_sense_id", "dictionary_review_records", ["sense_id"])
    op.create_index("ix_dictionary_review_records_actor_code", "dictionary_review_records", ["actor_code"])
    op.create_index("ix_dictionary_review_records_import_id", "dictionary_review_records", ["import_id"])

    op.create_table(
        "dictionary_revisions",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("target_type", sa.String(8), nullable=False),
        sa.Column("target_id", sa.String(16), nullable=False),
        sa.Column("revision_no", sa.Integer(), nullable=False),
        sa.Column("changed_fields", postgresql.JSONB(), nullable=False),
        sa.Column("before", postgresql.JSONB(), nullable=False),
        sa.Column("after", postgresql.JSONB(), nullable=False),
        sa.Column("content_hash_before", sa.String(64), nullable=False),
        sa.Column("content_hash_after", sa.String(64), nullable=False),
        sa.Column("actor_code", sa.String(8), nullable=False),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("request_id", sa.String(128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("target_type IN ('sense', 'entry')", name="ck_dictionary_revisions_target_type"),
        sa.CheckConstraint(
            "(target_type = 'sense' AND target_id ~ '^(ZD|ZS)-[0-9]{6,}$')"
            " OR (target_type = 'entry' AND target_id ~ '^ZE-[0-9]{6,}$')",
            name="ck_dictionary_revisions_target_id",
        ),
        sa.CheckConstraint("revision_no >= 1", name="ck_dictionary_revisions_number"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("target_type", "target_id", "revision_no", name="uq_dictionary_revisions_number"),
    )
    op.create_index("ix_dictionary_revisions_target", "dictionary_revisions", ["target_type", "target_id"])

    # Decision records, revisions and the audit trail are histories: the database itself refuses to change them.
    op.execute(
        """
        CREATE FUNCTION append_only_guard() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION '% is append-only', TG_TABLE_NAME;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    for table in APPEND_ONLY_TABLES:
        op.execute(
            f"CREATE TRIGGER {table}_append_only BEFORE UPDATE OR DELETE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION append_only_guard()"
        )
        # Row triggers do not see TRUNCATE, so refuse it with a statement trigger.
        op.execute(
            f"CREATE TRIGGER {table}_no_truncate BEFORE TRUNCATE ON {table} "
            "FOR EACH STATEMENT EXECUTE FUNCTION append_only_guard()"
        )


def downgrade() -> None:
    for table in reversed(APPEND_ONLY_TABLES):
        op.execute(f"DROP TRIGGER IF EXISTS {table}_no_truncate ON {table}")
        op.execute(f"DROP TRIGGER IF EXISTS {table}_append_only ON {table}")
    op.execute("DROP FUNCTION IF EXISTS append_only_guard()")
    op.drop_index("ix_dictionary_revisions_target", table_name="dictionary_revisions")
    op.drop_table("dictionary_revisions")
    for name in ("import_id", "actor_code", "sense_id"):
        op.drop_index(f"ix_dictionary_review_records_{name}", table_name="dictionary_review_records")
    op.drop_table("dictionary_review_records")
    op.drop_index("ix_dictionary_senses_review_state", table_name="dictionary_senses")
    op.drop_column("dictionary_entries", "row_version")
    op.drop_column("dictionary_senses", "row_version")
