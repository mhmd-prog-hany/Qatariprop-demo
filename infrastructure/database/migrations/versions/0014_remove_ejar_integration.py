"""
infrastructure/database/migrations/versions/0014_remove_ejar_integration.py
=========================================================================
Migration 0014 — Remove Ejar integration feature.

Product decision: Ejar/SAK has no public API in Qatar's ecosystem
(confirmed by investigation), so the integration is being removed
entirely rather than left as a stub. This drops the three tables
created for it in migration 0006.

Dropped tables:
  ejar_sync_logs
  ejar_contract_registrations
  ejar_settings

This migration is NOT reversible (downgrade is a no-op) — recreating
the tables with a known-dead integration provides no value.
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def _table_exists(conn, name: str) -> bool:
    insp = sa.inspect(conn)
    return name in insp.get_table_names()


def upgrade() -> None:
    conn = op.get_bind()

    if _table_exists(conn, "ejar_sync_logs"):
        op.drop_table("ejar_sync_logs")

    if _table_exists(conn, "ejar_contract_registrations"):
        op.drop_table("ejar_contract_registrations")

    if _table_exists(conn, "ejar_settings"):
        op.drop_table("ejar_settings")


def downgrade() -> None:
    # Intentionally not reversible — Ejar integration is permanently
    # removed from the product. No public Ejar API exists to wire it
    # back up to.
    pass
