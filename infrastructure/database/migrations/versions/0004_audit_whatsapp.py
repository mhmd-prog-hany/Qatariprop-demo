"""
audit_log and whatsapp tables — enterprise feature extension

Revision ID: 0004_audit_whatsapp
Revises: 0003_documents
Create Date: 2026-05-27

Adds:
  - audit_logs          — immutable enterprise audit trail
  - whatsapp_messages   — WhatsApp delivery tracking
  - whatsapp_templates  — managed message templates
  - whatsapp_settings   — per-owner integration configuration
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0004_audit_whatsapp"
down_revision = "0003_documents"
branch_labels = None
depends_on = None


def _table_exists(conn, name: str) -> bool:
    result = conn.execute(sa.text(
        "SELECT table_name FROM information_schema.tables "
        "WHERE table_schema='public' AND table_name=:name"
    ), {"name": name}).fetchone()
    return result is not None


def upgrade() -> None:
    conn = op.get_bind()

    # 
    # 1. audit_logs
    # 
    if not _table_exists(conn, "audit_logs"):
        op.create_table(
            "audit_logs",

            # Identity
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),

            # WHO
            sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("actor_username", sa.String(100), nullable=False, server_default="system"),
            sa.Column("actor_role", sa.String(30), nullable=False, server_default="system"),
            sa.Column("actor_ip", sa.String(45), nullable=False, server_default=""),
            sa.Column("actor_user_agent", sa.String(500), nullable=False, server_default=""),
            sa.Column("actor_session_id", sa.String(128), nullable=False, server_default=""),

            # TENANT
            sa.Column("owner_id", sa.Integer(), nullable=True),

            # WHAT
            sa.Column("action", sa.String(100), nullable=False),
            sa.Column("action_category", sa.String(50), nullable=False),
            sa.Column("module", sa.String(50), nullable=False),
            sa.Column("severity", sa.String(20), nullable=False, server_default="INFO"),
            sa.Column("status", sa.String(20), nullable=False, server_default="SUCCESS"),

            # RESOURCE
            sa.Column("resource_type", sa.String(50), nullable=True),
            sa.Column("resource_id", sa.String(100), nullable=True),
            sa.Column("resource_label", sa.String(300), nullable=False, server_default=""),

            # CHANGE PAYLOAD
            sa.Column("before_snapshot", JSONB, nullable=True),
            sa.Column("after_snapshot", JSONB, nullable=True),
            sa.Column("changed_fields", JSONB, nullable=True),

            # CONTEXT
            sa.Column("request_id", sa.String(128), nullable=False, server_default=""),
            sa.Column("description", sa.Text(), nullable=False, server_default=""),
            sa.Column("description_ar", sa.Text(), nullable=False, server_default=""),
            sa.Column("extra_metadata", JSONB, nullable=True),

            # WHEN
            sa.Column("occurred_at", sa.DateTime(), nullable=False,
                      server_default=sa.text("NOW()")),
        )

        # Indexes
        op.create_index("ix_audit_owner_occurred", "audit_logs", ["owner_id", "occurred_at"])
        op.create_index("ix_audit_category_action", "audit_logs", ["action_category", "action"])
        op.create_index("ix_audit_resource", "audit_logs", ["resource_type", "resource_id"])
        op.create_index("ix_audit_actor_occurred", "audit_logs", ["actor_id", "occurred_at"])
        op.create_index("ix_audit_severity_occurred", "audit_logs", ["severity", "occurred_at"])
        op.create_index("ix_audit_module_occurred", "audit_logs", ["module", "occurred_at"])
        op.create_index("ix_audit_action", "audit_logs", ["action"])
        op.create_index("ix_audit_occurred_at", "audit_logs", ["occurred_at"])
        op.create_index("ix_audit_owner_id", "audit_logs", ["owner_id"])

    # 
    # 2. whatsapp_messages
    # 
    if not _table_exists(conn, "whatsapp_messages"):
        op.create_table(
            "whatsapp_messages",

            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("owner_id", sa.Integer(), nullable=False),

            # Recipient
            sa.Column("recipient_phone", sa.String(30), nullable=False),
            sa.Column("recipient_name", sa.String(200), nullable=False, server_default=""),
            sa.Column("recipient_type", sa.String(30), nullable=False, server_default="tenant"),
            sa.Column("recipient_entity_type", sa.String(50), nullable=True),
            sa.Column("recipient_entity_id", sa.Integer(), nullable=True),

            # Content
            sa.Column("template_name", sa.String(100), nullable=False),
            sa.Column("template_language", sa.String(10), nullable=False, server_default="ar"),
            sa.Column("message_type", sa.String(50), nullable=False),
            sa.Column("message_body", sa.Text(), nullable=False, server_default=""),
            sa.Column("template_variables", JSONB, nullable=True),

            # Related entity
            sa.Column("related_entity_type", sa.String(50), nullable=True),
            sa.Column("related_entity_id", sa.Integer(), nullable=True),

            # Delivery state
            sa.Column("status", sa.String(30), nullable=False, server_default="PENDING"),
            sa.Column("provider_message_id", sa.String(200), nullable=True),
            sa.Column("provider_response", JSONB, nullable=True),

            # Retry
            sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
            sa.Column("last_error", sa.Text(), nullable=True),
            sa.Column("next_retry_at", sa.DateTime(), nullable=True),

            # Scheduling
            sa.Column("scheduled_at", sa.DateTime(), nullable=True),
            sa.Column("is_scheduled", sa.Boolean(), nullable=False, server_default="false"),
            sa.Column("is_bulk", sa.Boolean(), nullable=False, server_default="false"),
            sa.Column("bulk_batch_id", sa.String(100), nullable=True),

            # Timestamps
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("NOW()")),
            sa.Column("sent_at", sa.DateTime(), nullable=True),
            sa.Column("delivered_at", sa.DateTime(), nullable=True),
            sa.Column("read_at", sa.DateTime(), nullable=True),
            sa.Column("failed_at", sa.DateTime(), nullable=True),
        )

        op.create_index("ix_wa_owner_status", "whatsapp_messages", ["owner_id", "status"])
        op.create_index("ix_wa_owner_type", "whatsapp_messages", ["owner_id", "message_type"])
        op.create_index("ix_wa_recipient_phone", "whatsapp_messages", ["recipient_phone", "created_at"])
        op.create_index("ix_wa_scheduled", "whatsapp_messages", ["is_scheduled", "scheduled_at"])
        op.create_index("ix_wa_retry", "whatsapp_messages", ["status", "next_retry_at"])
        op.create_index("ix_wa_created_at", "whatsapp_messages", ["created_at"])

    # 
    # 3. whatsapp_templates
    # 
    if not _table_exists(conn, "whatsapp_templates"):
        op.create_table(
            "whatsapp_templates",

            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("owner_id", sa.Integer(), nullable=False),
            sa.Column("name", sa.String(100), nullable=False),
            sa.Column("message_type", sa.String(50), nullable=False),
            sa.Column("language", sa.String(10), nullable=False, server_default="ar"),
            sa.Column("body_template", sa.Text(), nullable=False),
            sa.Column("available_variables", JSONB, nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
            sa.Column("is_system", sa.Boolean(), nullable=False, server_default="false"),
            sa.Column("description", sa.String(500), nullable=False, server_default=""),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("NOW()")),
            sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("NOW()")),
        )
        op.create_index("ix_wa_tmpl_owner_type", "whatsapp_templates", ["owner_id", "message_type"])

    # 
    # 4. whatsapp_settings
    # 
    if not _table_exists(conn, "whatsapp_settings"):
        op.create_table(
            "whatsapp_settings",

            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
            sa.Column("owner_id", sa.Integer(), nullable=False, unique=True),
            sa.Column("phone_number_id", sa.String(50), nullable=False, server_default=""),
            sa.Column("business_account_id", sa.String(50), nullable=False, server_default=""),
            sa.Column("access_token_encrypted", sa.String(1000), nullable=False, server_default=""),
            sa.Column("webhook_verify_token", sa.String(200), nullable=False, server_default=""),
            sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default="false"),
            sa.Column("rent_reminders_enabled", sa.Boolean(), nullable=False, server_default="true"),
            sa.Column("payment_confirmations_enabled", sa.Boolean(), nullable=False, server_default="true"),
            sa.Column("maintenance_updates_enabled", sa.Boolean(), nullable=False, server_default="true"),
            sa.Column("lease_reminders_enabled", sa.Boolean(), nullable=False, server_default="true"),
            sa.Column("rent_reminder_days_before", sa.Integer(), nullable=False, server_default="7"),
            sa.Column("lease_expiry_reminder_days", sa.Integer(), nullable=False, server_default="30"),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("NOW()")),
            sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("NOW()")),
        )
        op.create_index("ix_wa_settings_owner", "whatsapp_settings", ["owner_id"])


def downgrade() -> None:
    conn = op.get_bind()

    for table in ["whatsapp_settings", "whatsapp_templates", "whatsapp_messages", "audit_logs"]:
        if _table_exists(conn, table):
            op.drop_table(table)
