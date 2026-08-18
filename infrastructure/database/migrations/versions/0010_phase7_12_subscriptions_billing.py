"""
infrastructure/database/migrations/versions/0010_phase7_12_subscriptions_billing.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Migration 0010 — Phase 7-12: Subscriptions, Billing, Onboarding, Accounting Sync.

ADDITIVE ONLY — no existing tables modified.

Adds:
  - subscriptions          : SaaS subscription records (Phase 10)
  - billing_invoices       : Internal billing invoice log (Phase 10)
  - billing_events         : Subscription lifecycle audit log (Phase 10)
  - onboarding_sessions    : Customer activation progress (Phase 11)
  - accounting_connections : Accounting provider configs (Phase 12)
  - accounting_sync_log    : Sync operation audit trail (Phase 12)
  - scaling_events         : Instance events for observability (Phase 7)
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:

    #  subscriptions 
    op.create_table(
        "subscriptions",
        sa.Column("id",                    sa.BigInteger,  primary_key=True, autoincrement=True),
        sa.Column("owner_id",              sa.BigInteger,  nullable=False, index=True),
        sa.Column("plan_tier",             sa.String(32),  nullable=False),
        sa.Column("status",                sa.String(32),  nullable=False, index=True),
        sa.Column("billing_interval",      sa.String(16),  nullable=False, default="monthly"),
        sa.Column("current_period_start",  sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("current_period_end",    sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("trial_end",             sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("cancelled_at",          sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("grace_period_end",      sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("stripe_subscription_id", sa.String(128), nullable=True, index=True),
        sa.Column("stripe_customer_id",    sa.String(128), nullable=True),
        sa.Column("paddle_subscription_id", sa.String(128), nullable=True),
        sa.Column("mrr_usd",               sa.Numeric(12, 2), nullable=False, default=0),
        sa.Column("metadata",              postgresql.JSONB, nullable=True),
        sa.Column("created_at",            sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
        sa.Column("updated_at",            sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()"), onupdate=sa.text("NOW()")),
    )
    op.create_index("ix_subscriptions_owner_status", "subscriptions", ["owner_id", "status"])
    op.create_index("ix_subscriptions_period_end", "subscriptions", ["current_period_end"])

    #  billing_invoices 
    op.create_table(
        "billing_invoices",
        sa.Column("id",               sa.BigInteger,  primary_key=True, autoincrement=True),
        sa.Column("owner_id",         sa.BigInteger,  nullable=False, index=True),
        sa.Column("subscription_id",  sa.BigInteger,  nullable=True),
        sa.Column("invoice_number",   sa.String(64),  nullable=False, unique=True),
        sa.Column("plan_tier",        sa.String(32),  nullable=False),
        sa.Column("amount_usd",       sa.Numeric(12, 2), nullable=False),
        sa.Column("billing_interval", sa.String(16),  nullable=False),
        sa.Column("period_start",     sa.Date,        nullable=False),
        sa.Column("period_end",       sa.Date,        nullable=False),
        sa.Column("status",           sa.String(32),  nullable=False, default="pending"),
        sa.Column("paid_at",          sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("stripe_invoice_id", sa.String(128), nullable=True),
        sa.Column("provider",         sa.String(32),  nullable=False, default="internal"),
        sa.Column("created_at",       sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
    )

    #  billing_events 
    op.create_table(
        "billing_events",
        sa.Column("id",              sa.BigInteger,  primary_key=True, autoincrement=True),
        sa.Column("owner_id",        sa.BigInteger,  nullable=False, index=True),
        sa.Column("subscription_id", sa.BigInteger,  nullable=True),
        sa.Column("event_type",      sa.String(64),  nullable=False, index=True),
        sa.Column("from_tier",       sa.String(32),  nullable=True),
        sa.Column("to_tier",         sa.String(32),  nullable=True),
        sa.Column("amount_usd",      sa.Numeric(12, 2), nullable=True),
        sa.Column("provider",        sa.String(32),  nullable=True),
        sa.Column("provider_event_id", sa.String(256), nullable=True),
        sa.Column("payload",         postgresql.JSONB, nullable=True),
        sa.Column("created_at",      sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
    )
    op.create_index("ix_billing_events_created_at", "billing_events", ["created_at"])

    #  onboarding_sessions 
    op.create_table(
        "onboarding_sessions",
        sa.Column("id",               sa.BigInteger,  primary_key=True, autoincrement=True),
        sa.Column("owner_id",         sa.BigInteger,  nullable=False, unique=True),
        sa.Column("completion_score", sa.Integer,     nullable=False, default=0),
        sa.Column("is_launch_ready",  sa.Boolean,     nullable=False, default=False),
        sa.Column("steps_json",       postgresql.JSONB, nullable=True),
        sa.Column("started_at",       sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
        sa.Column("completed_at",     sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("updated_at",       sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
    )

    #  accounting_connections 
    op.create_table(
        "accounting_connections",
        sa.Column("id",              sa.BigInteger,  primary_key=True, autoincrement=True),
        sa.Column("owner_id",        sa.BigInteger,  nullable=False, index=True),
        sa.Column("provider",        sa.String(64),  nullable=False),
        sa.Column("is_active",       sa.Boolean,     nullable=False, default=True),
        sa.Column("config_encrypted", sa.Text,       nullable=True),  # AES-encrypted JSON
        sa.Column("last_synced_at",  sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("sync_error",      sa.Text,        nullable=True),
        sa.Column("created_at",      sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
        sa.Column("updated_at",      sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
    )
    op.create_index("ix_accounting_connections_owner_provider",
                    "accounting_connections", ["owner_id", "provider"], unique=True)

    #  accounting_sync_log 
    op.create_table(
        "accounting_sync_log",
        sa.Column("id",              sa.BigInteger,  primary_key=True, autoincrement=True),
        sa.Column("owner_id",        sa.BigInteger,  nullable=False, index=True),
        sa.Column("connection_id",   sa.BigInteger,  nullable=True),
        sa.Column("provider",        sa.String(64),  nullable=False),
        sa.Column("direction",       sa.String(16),  nullable=False),
        sa.Column("entity_type",     sa.String(64),  nullable=False),
        sa.Column("entity_id",       sa.BigInteger,  nullable=True),
        sa.Column("external_id",     sa.String(256), nullable=True),
        sa.Column("status",          sa.String(32),  nullable=False, index=True),
        sa.Column("records_synced",  sa.Integer,     nullable=False, default=0),
        sa.Column("records_failed",  sa.Integer,     nullable=False, default=0),
        sa.Column("error_message",   sa.Text,        nullable=True),
        sa.Column("duration_ms",     sa.Integer,     nullable=True),
        sa.Column("created_at",      sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
    )
    op.create_index("ix_accounting_sync_log_created_at", "accounting_sync_log", ["created_at"])
    op.create_index("ix_accounting_sync_log_owner_provider",
                    "accounting_sync_log", ["owner_id", "provider"])

    #  scaling_events 
    op.create_table(
        "scaling_events",
        sa.Column("id",           sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("instance_id",  sa.String(128), nullable=False, index=True),
        sa.Column("hostname",     sa.String(256), nullable=True),
        sa.Column("event_type",   sa.String(64),  nullable=False, index=True),
        sa.Column("redis_status", sa.String(32),  nullable=True),
        sa.Column("details",      postgresql.JSONB, nullable=True),
        sa.Column("created_at",   sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
    )
    op.create_index("ix_scaling_events_created_at", "scaling_events", ["created_at"])


def downgrade() -> None:
    op.drop_table("scaling_events")
    op.drop_table("accounting_sync_log")
    op.drop_table("accounting_connections")
    op.drop_table("onboarding_sessions")
    op.drop_table("billing_events")
    op.drop_table("billing_invoices")
    op.drop_table("subscriptions")
