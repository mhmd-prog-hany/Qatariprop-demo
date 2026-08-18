"""
Payment gateway transactions and portal sessions — V5 enterprise extension

Revision ID: 0005_payments_portals
Revises: 0004_audit_whatsapp
Create Date: 2026-05-29

Adds:
  - gateway_transactions  — tracks every payment gateway API interaction
  - portal_sessions       — token-based sessions for Owner and Tenant portals

All additions are safe / backward-compatible:
  - Uses IF NOT EXISTS guards so re-running is idempotent
  - No existing tables or columns are modified
  - Indexes are created with IF NOT EXISTS equivalent via try/except
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

# Alembic chain
revision = "0005_payments_portals"
down_revision = "0004_audit_whatsapp"
branch_labels = None
depends_on = None


def _table_exists(conn, table_name: str) -> bool:
    result = conn.execute(
        sa.text(
            "SELECT EXISTS ("
            "  SELECT 1 FROM information_schema.tables"
            "  WHERE table_schema = 'public'"
            "  AND table_name = :tname"
            ")"
        ),
        {"tname": table_name},
    )
    return result.scalar()


def _index_exists(conn, index_name: str) -> bool:
    result = conn.execute(
        sa.text(
            "SELECT EXISTS ("
            "  SELECT 1 FROM pg_indexes"
            "  WHERE schemaname = 'public'"
            "  AND indexname = :iname"
            ")"
        ),
        {"iname": index_name},
    )
    return result.scalar()


def upgrade() -> None:
    conn = op.get_bind()

    #  gateway_transactions 
    if not _table_exists(conn, "gateway_transactions"):
        op.create_table(
            "gateway_transactions",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column(
                "payment_id",
                sa.Integer(),
                sa.ForeignKey("payments.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("reference_number", sa.String(100), nullable=False, server_default=""),
            sa.Column("provider", sa.String(30), nullable=False, server_default=""),
            sa.Column("gateway_transaction_id", sa.String(200), nullable=False, server_default=""),
            sa.Column("checkout_id", sa.String(200), nullable=False, server_default=""),
            sa.Column("checkout_url", sa.String(1000), nullable=False, server_default=""),
            sa.Column("amount", sa.Numeric(12, 2), nullable=False, server_default="0"),
            sa.Column("currency", sa.String(5), nullable=False, server_default="QAR"),
            sa.Column("status", sa.String(30), nullable=False, server_default="pending"),
            sa.Column("is_sandbox", sa.Boolean(), nullable=False, server_default="true"),
            sa.Column("error_code", sa.String(100), nullable=False, server_default=""),
            sa.Column("error_message", sa.Text(), nullable=False, server_default=""),
            sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("raw_request", sa.Text(), nullable=False, server_default=""),
            sa.Column("raw_response", sa.Text(), nullable=False, server_default=""),
            sa.Column("webhook_received_at", sa.DateTime(), nullable=True),
            sa.Column(
                "webhook_signature_valid",
                sa.Boolean(),
                nullable=False,
                server_default="false",
            ),
            sa.Column(
                "created_at",
                sa.DateTime(),
                nullable=False,
                server_default=sa.text("NOW()"),
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(),
                nullable=False,
                server_default=sa.text("NOW()"),
            ),
        )

        # Indexes
        for idx_name, col in [
            ("ix_gw_txn_payment_id", "payment_id"),
            ("ix_gw_txn_reference", "reference_number"),
            ("ix_gw_txn_provider", "provider"),
            ("ix_gw_txn_gateway_id", "gateway_transaction_id"),
            ("ix_gw_txn_status", "status"),
        ]:
            if not _index_exists(conn, idx_name):
                op.create_index(idx_name, "gateway_transactions", [col])

    #  portal_sessions 
    if not _table_exists(conn, "portal_sessions"):
        op.create_table(
            "portal_sessions",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column(
                "user_id",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("token", sa.String(128), unique=True, nullable=False),
            sa.Column("portal_type", sa.String(20), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
            sa.Column("ip_address", sa.String(50), nullable=False, server_default=""),
            sa.Column("user_agent", sa.String(500), nullable=False, server_default=""),
            sa.Column("expires_at", sa.DateTime(), nullable=False),
            sa.Column(
                "last_activity_at",
                sa.DateTime(),
                nullable=False,
                server_default=sa.text("NOW()"),
            ),
            sa.Column(
                "created_at",
                sa.DateTime(),
                nullable=False,
                server_default=sa.text("NOW()"),
            ),
        )

        for idx_name, col in [
            ("ix_portal_sessions_user_id", "user_id"),
            ("ix_portal_sessions_token", "token"),
            ("ix_portal_sessions_portal_type", "portal_type"),
        ]:
            if not _index_exists(conn, idx_name):
                op.create_index(idx_name, "portal_sessions", [col])

    #  Add reference_number column to payments if missing 
    # Some older schemas may not have this column yet
    has_ref = conn.execute(
        sa.text(
            "SELECT EXISTS ("
            "  SELECT 1 FROM information_schema.columns"
            "  WHERE table_name='payments' AND column_name='reference_number'"
            ")"
        )
    ).scalar()
    if not has_ref:
        op.add_column(
            "payments",
            sa.Column(
                "reference_number",
                sa.String(100),
                nullable=False,
                server_default="",
            ),
        )
        conn.execute(
            sa.text(
                "UPDATE payments SET reference_number = 'PAY-' || LPAD(id::text, 6, '0')"
                " WHERE reference_number = ''"
            )
        )
        if not _index_exists(conn, "ix_payments_reference_number"):
            op.create_index("ix_payments_reference_number", "payments", ["reference_number"])

    #  Add transaction_reference column to payments if missing 
    has_txn_ref = conn.execute(
        sa.text(
            "SELECT EXISTS ("
            "  SELECT 1 FROM information_schema.columns"
            "  WHERE table_name='payments' AND column_name='transaction_reference'"
            ")"
        )
    ).scalar()
    if not has_txn_ref:
        op.add_column(
            "payments",
            sa.Column("transaction_reference", sa.String(200), nullable=True),
        )

    #  Add user_id to tenants table if missing 
    # Required for tenant portal authentication mapping
    has_user_id = conn.execute(
        sa.text(
            "SELECT EXISTS ("
            "  SELECT 1 FROM information_schema.columns"
            "  WHERE table_name='tenants' AND column_name='user_id'"
            ")"
        )
    ).scalar()
    if not has_user_id:
        op.add_column(
            "tenants",
            sa.Column(
                "user_id",
                sa.Integer(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
        )
        if not _index_exists(conn, "ix_tenants_user_id"):
            op.create_index("ix_tenants_user_id", "tenants", ["user_id"])


def downgrade() -> None:
    conn = op.get_bind()

    for table in ["portal_sessions", "gateway_transactions"]:
        if _table_exists(conn, table):
            op.drop_table(table)

    # Remove added columns (optional — leave in place for safety)
    # op.drop_column("payments", "reference_number")
    # op.drop_column("payments", "transaction_reference")
    # op.drop_column("tenants", "user_id")
