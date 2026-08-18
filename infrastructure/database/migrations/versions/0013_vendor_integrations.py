"""
infrastructure/database/migrations/versions/0013_vendor_integrations.py
=========================================================================
Migration 0013 — Smart Lock Vendor Integration persistence.

ADDITIVE ONLY — no existing tables modified, no columns removed.

BUGFIX: POST /smart-property/vendors/{id}/connect previously parsed the
request body and discarded it without ever persisting the connection
config; the response always claimed success regardless. This migration
adds the vendor_integrations table so connect/disconnect actually store
and remove rows.

New tables:
  vendor_integrations   Smart-lock vendor connection records
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0013"
down_revision = "0012_rls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "vendor_integrations",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("vendor_id", sa.String(100), nullable=False),
        sa.Column("credentials_json", sa.Text, server_default="{}"),
        sa.Column("status", sa.String(30), server_default="connected"),
        sa.Column("connected_at", sa.DateTime, nullable=False),
        sa.Column("disconnected_at", sa.DateTime, nullable=True),
        sa.Column("updated_at", sa.DateTime, nullable=False),
    )
    op.create_index(
        "ix_vendor_integrations_owner_id", "vendor_integrations", ["owner_id"]
    )
    op.create_index(
        "ix_vendor_integrations_vendor_id", "vendor_integrations", ["vendor_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_vendor_integrations_vendor_id", table_name="vendor_integrations")
    op.drop_index("ix_vendor_integrations_owner_id", table_name="vendor_integrations")
    op.drop_table("vendor_integrations")
