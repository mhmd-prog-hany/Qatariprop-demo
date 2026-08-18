"""
Enterprise V6 Extensions: Analytics, Ejar, Expenses, Commissions, Import/Export

Revision ID: 0006_enterprise_v6
Revises: 0005_payments_portals
Create Date: 2026-05-29

Adds:
  - expense_categories   — hierarchical expense categories
  - vendors              — vendor/contractor management
  - expenses             — full expense records with approval workflow
  - commission_rules     — configurable commission calculation rules
  - agents               — real estate agents / brokers
  - commissions          — commission records linked to contracts
  - ejar_sync_logs       — full Ejar API sync audit trail
  - ejar_contract_registrations — per-contract Ejar registration state
  - ejar_settings        — per-owner Ejar integration configuration
  - import_jobs          — bulk import/export job tracking

All operations are additive and non-destructive.
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0006_enterprise_v6"
down_revision = "0005_payments_portals"
branch_labels = None
depends_on = None


def _table_exists(conn, table_name: str) -> bool:
    result = conn.execute(
        sa.text(
            "SELECT EXISTS ("
            "  SELECT 1 FROM information_schema.tables"
            "  WHERE table_schema = 'public' AND table_name = :tname"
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
            "  WHERE schemaname = 'public' AND indexname = :iname"
            ")"
        ),
        {"iname": index_name},
    )
    return result.scalar()


def upgrade() -> None:
    conn = op.get_bind()

    #  expense_categories 
    if not _table_exists(conn, "expense_categories"):
        op.create_table(
            "expense_categories",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
            sa.Column("name", sa.String(150), nullable=False),
            sa.Column("name_ar", sa.String(150), server_default=""),
            sa.Column("parent_id", sa.Integer, sa.ForeignKey("expense_categories.id"), nullable=True),
            sa.Column("color", sa.String(20), server_default="#8B1A1A"),
            sa.Column("icon", sa.String(50), server_default="receipt"),
            sa.Column("is_active", sa.Boolean, server_default=sa.true()),
            sa.Column("sort_order", sa.Integer, server_default="0"),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        )
        op.create_index("ix_expense_categories_owner_id", "expense_categories", ["owner_id"])

    #  vendors 
    if not _table_exists(conn, "vendors"):
        op.create_table(
            "vendors",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
            sa.Column("name", sa.String(200), nullable=False),
            sa.Column("name_ar", sa.String(200), server_default=""),
            sa.Column("vendor_type", sa.String(50), server_default="contractor"),
            sa.Column("contact_name", sa.String(200), server_default=""),
            sa.Column("phone", sa.String(50), server_default=""),
            sa.Column("email", sa.String(200), server_default=""),
            sa.Column("address", sa.Text, server_default=""),
            sa.Column("tax_id", sa.String(100), server_default=""),
            sa.Column("bank_details", sa.Text, server_default=""),
            sa.Column("notes", sa.Text, server_default=""),
            sa.Column("is_active", sa.Boolean, server_default=sa.true()),
            sa.Column("rating", sa.Integer, server_default="0"),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
        )
        op.create_index("ix_vendors_owner_id", "vendors", ["owner_id"])

    #  expenses 
    if not _table_exists(conn, "expenses"):
        op.create_table(
            "expenses",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
            sa.Column("reference_number", sa.String(50), unique=True, nullable=False),
            sa.Column("title", sa.String(300), nullable=False),
            sa.Column("description", sa.Text, server_default=""),
            sa.Column("property_id", sa.Integer, sa.ForeignKey("properties.id"), nullable=True),
            sa.Column("building_name", sa.String(200), server_default=""),
            sa.Column("category_id", sa.Integer, sa.ForeignKey("expense_categories.id"), nullable=True),
            sa.Column("vendor_id", sa.Integer, sa.ForeignKey("vendors.id"), nullable=True),
            sa.Column("amount", sa.Numeric(14, 2), nullable=False),
            sa.Column("currency", sa.String(5), server_default="QAR"),
            sa.Column("tax_amount", sa.Numeric(14, 2), server_default="0"),
            sa.Column("total_amount", sa.Numeric(14, 2), nullable=False),
            sa.Column("expense_date", sa.Date, nullable=False),
            sa.Column("due_date", sa.Date, nullable=True),
            sa.Column("paid_date", sa.Date, nullable=True),
            sa.Column("status", sa.String(30), server_default="pending", nullable=False),
            sa.Column("approval_status", sa.String(30), server_default="auto_approved"),
            sa.Column("approved_by_id", sa.Integer, nullable=True),
            sa.Column("approved_at", sa.DateTime, nullable=True),
            sa.Column("rejection_reason", sa.Text, server_default=""),
            sa.Column("payment_method", sa.String(50), server_default=""),
            sa.Column("payment_reference", sa.String(200), server_default=""),
            sa.Column("invoice_number", sa.String(100), server_default=""),
            sa.Column("is_recurring", sa.Boolean, server_default=sa.false()),
            sa.Column("recurrence_pattern", sa.String(30), server_default=""),
            sa.Column("recurrence_end_date", sa.Date, nullable=True),
            sa.Column("parent_expense_id", sa.Integer, sa.ForeignKey("expenses.id"), nullable=True),
            sa.Column("attachments_json", sa.Text, server_default="[]"),
            sa.Column("notes", sa.Text, server_default=""),
            sa.Column("tags", sa.String(500), server_default=""),
            sa.Column("is_deleted", sa.Boolean, server_default=sa.false()),
            sa.Column("deleted_at", sa.DateTime, nullable=True),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
        )
        op.create_index("ix_expenses_owner_id", "expenses", ["owner_id"])
        op.create_index("ix_expenses_property_id", "expenses", ["property_id"])
        op.create_index("ix_expenses_status", "expenses", ["status"])
        op.create_index("ix_expenses_expense_date", "expenses", ["expense_date"])
        op.create_index("ix_expenses_reference_number", "expenses", ["reference_number"])
        op.create_index("ix_expenses_category_id", "expenses", ["category_id"])

    #  commission_rules 
    if not _table_exists(conn, "commission_rules"):
        op.create_table(
            "commission_rules",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
            sa.Column("name", sa.String(200), nullable=False),
            sa.Column("description", sa.Text, server_default=""),
            sa.Column("rule_type", sa.String(30), nullable=False, server_default="percentage"),
            sa.Column("percentage", sa.Numeric(6, 3), server_default="5.000"),
            sa.Column("fixed_amount", sa.Numeric(14, 2), server_default="0"),
            sa.Column("currency", sa.String(5), server_default="QAR"),
            sa.Column("tiers_json", sa.Text, server_default="[]"),
            sa.Column("applies_to", sa.String(30), server_default="all"),
            sa.Column("agent_split_pct", sa.Numeric(6, 3), server_default="50.000"),
            sa.Column("agency_split_pct", sa.Numeric(6, 3), server_default="50.000"),
            sa.Column("owner_split_pct", sa.Numeric(6, 3), server_default="0.000"),
            sa.Column("is_active", sa.Boolean, server_default=sa.true()),
            sa.Column("is_default", sa.Boolean, server_default=sa.false()),
            sa.Column("requires_approval", sa.Boolean, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
        )
        op.create_index("ix_commission_rules_owner_id", "commission_rules", ["owner_id"])

    #  agents 
    if not _table_exists(conn, "agents"):
        op.create_table(
            "agents",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
            sa.Column("name", sa.String(200), nullable=False),
            sa.Column("name_ar", sa.String(200), server_default=""),
            sa.Column("agent_code", sa.String(50), unique=True, nullable=False),
            sa.Column("agency_name", sa.String(200), server_default=""),
            sa.Column("license_number", sa.String(100), server_default=""),
            sa.Column("phone", sa.String(50), server_default=""),
            sa.Column("email", sa.String(200), server_default=""),
            sa.Column("bank_details", sa.Text, server_default=""),
            sa.Column("commission_rule_id", sa.Integer, sa.ForeignKey("commission_rules.id"), nullable=True),
            sa.Column("is_active", sa.Boolean, server_default=sa.true()),
            sa.Column("notes", sa.Text, server_default=""),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
        )
        op.create_index("ix_agents_owner_id", "agents", ["owner_id"])
        op.create_index("ix_agents_agent_code", "agents", ["agent_code"])

    #  commissions 
    if not _table_exists(conn, "commissions"):
        op.create_table(
            "commissions",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
            sa.Column("reference_number", sa.String(50), unique=True, nullable=False),
            sa.Column("contract_id", sa.Integer, sa.ForeignKey("contracts.id"), nullable=True),
            sa.Column("agent_id", sa.Integer, sa.ForeignKey("agents.id"), nullable=True),
            sa.Column("rule_id", sa.Integer, sa.ForeignKey("commission_rules.id"), nullable=True),
            sa.Column("commission_type", sa.String(30), nullable=False, server_default="contract"),
            sa.Column("base_amount", sa.Numeric(14, 2), nullable=False),
            sa.Column("rule_snapshot_json", sa.Text, server_default="{}"),
            sa.Column("gross_commission", sa.Numeric(14, 2), nullable=False),
            sa.Column("agent_amount", sa.Numeric(14, 2), server_default="0"),
            sa.Column("agency_amount", sa.Numeric(14, 2), server_default="0"),
            sa.Column("owner_amount", sa.Numeric(14, 2), server_default="0"),
            sa.Column("currency", sa.String(5), server_default="QAR"),
            sa.Column("is_manual_override", sa.Boolean, server_default=sa.false()),
            sa.Column("override_reason", sa.Text, server_default=""),
            sa.Column("override_by_id", sa.Integer, nullable=True),
            sa.Column("commission_date", sa.Date, nullable=False),
            sa.Column("due_date", sa.Date, nullable=True),
            sa.Column("status", sa.String(30), nullable=False, server_default="pending"),
            sa.Column("approval_status", sa.String(30), server_default="auto_approved"),
            sa.Column("approved_by_id", sa.Integer, nullable=True),
            sa.Column("approved_at", sa.DateTime, nullable=True),
            sa.Column("agent_paid_date", sa.Date, nullable=True),
            sa.Column("agency_paid_date", sa.Date, nullable=True),
            sa.Column("payment_reference", sa.String(200), server_default=""),
            sa.Column("notes", sa.Text, server_default=""),
            sa.Column("is_deleted", sa.Boolean, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
        )
        op.create_index("ix_commissions_owner_id", "commissions", ["owner_id"])
        op.create_index("ix_commissions_agent_id", "commissions", ["agent_id"])
        op.create_index("ix_commissions_contract_id", "commissions", ["contract_id"])
        op.create_index("ix_commissions_status", "commissions", ["status"])
        op.create_index("ix_commissions_commission_date", "commissions", ["commission_date"])

    #  ejar_sync_logs 
    if not _table_exists(conn, "ejar_sync_logs"):
        op.create_table(
            "ejar_sync_logs",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
            sa.Column("sync_type", sa.String(50), nullable=False),
            sa.Column("entity_type", sa.String(50), server_default=""),
            sa.Column("entity_id", sa.Integer, nullable=True),
            sa.Column("entity_ref", sa.String(100), server_default=""),
            sa.Column("request_url", sa.String(500), server_default=""),
            sa.Column("request_method", sa.String(10), server_default=""),
            sa.Column("request_payload", sa.Text, server_default=""),
            sa.Column("request_headers", sa.Text, server_default="{}"),
            sa.Column("response_status_code", sa.Integer, nullable=True),
            sa.Column("response_body", sa.Text, server_default=""),
            sa.Column("ejar_reference", sa.String(200), server_default=""),
            sa.Column("status", sa.String(30), nullable=False, server_default="pending"),
            sa.Column("error_message", sa.Text, server_default=""),
            sa.Column("retry_count", sa.Integer, server_default="0"),
            sa.Column("next_retry_at", sa.DateTime, nullable=True),
            sa.Column("duration_ms", sa.Integer, nullable=True),
            sa.Column("triggered_by", sa.String(100), server_default="system"),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
            sa.Column("completed_at", sa.DateTime, nullable=True),
        )
        op.create_index("ix_ejar_sync_logs_owner_id", "ejar_sync_logs", ["owner_id"])
        op.create_index("ix_ejar_sync_logs_sync_type", "ejar_sync_logs", ["sync_type"])
        op.create_index("ix_ejar_sync_logs_status", "ejar_sync_logs", ["status"])
        op.create_index("ix_ejar_sync_logs_created_at", "ejar_sync_logs", ["created_at"])

    #  ejar_contract_registrations 
    if not _table_exists(conn, "ejar_contract_registrations"):
        op.create_table(
            "ejar_contract_registrations",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
            sa.Column("contract_id", sa.Integer, sa.ForeignKey("contracts.id"), unique=True, nullable=False),
            sa.Column("ejar_contract_id", sa.String(200), server_default=""),
            sa.Column("ejar_status", sa.String(50), server_default="not_registered"),
            sa.Column("registration_date", sa.DateTime, nullable=True),
            sa.Column("last_verified_at", sa.DateTime, nullable=True),
            sa.Column("last_sync_at", sa.DateTime, nullable=True),
            sa.Column("ejar_response_json", sa.Text, server_default="{}"),
            sa.Column("validation_errors", sa.Text, server_default="[]"),
            sa.Column("notes", sa.Text, server_default=""),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
        )
        op.create_index("ix_ejar_contract_reg_owner_id", "ejar_contract_registrations", ["owner_id"])
        op.create_index("ix_ejar_contract_reg_contract_id", "ejar_contract_registrations", ["contract_id"])

    #  ejar_settings 
    if not _table_exists(conn, "ejar_settings"):
        op.create_table(
            "ejar_settings",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), unique=True, nullable=False),
            sa.Column("is_enabled", sa.Boolean, server_default=sa.false()),
            sa.Column("environment", sa.String(20), server_default="sandbox"),
            sa.Column("base_url", sa.String(500), server_default=""),
            sa.Column("api_key_encrypted", sa.Text, server_default=""),
            sa.Column("client_id", sa.String(200), server_default=""),
            sa.Column("client_secret_encrypted", sa.Text, server_default=""),
            sa.Column("owner_national_id", sa.String(100), server_default=""),
            sa.Column("auto_sync_enabled", sa.Boolean, server_default=sa.false()),
            sa.Column("sync_interval_hours", sa.Integer, server_default="24"),
            sa.Column("last_full_sync_at", sa.DateTime, nullable=True),
            sa.Column("webhook_url", sa.String(500), server_default=""),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
        )

    #  import_jobs 
    if not _table_exists(conn, "import_jobs"):
        op.create_table(
            "import_jobs",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
            sa.Column("reference", sa.String(50), unique=True, nullable=False),
            sa.Column("entity_type", sa.String(50), nullable=False),
            sa.Column("file_name", sa.String(300), nullable=False),
            sa.Column("file_path", sa.String(500), server_default=""),
            sa.Column("file_size_bytes", sa.Integer, server_default="0"),
            sa.Column("status", sa.String(30), nullable=False, server_default="pending"),
            sa.Column("total_rows", sa.Integer, server_default="0"),
            sa.Column("valid_rows", sa.Integer, server_default="0"),
            sa.Column("invalid_rows", sa.Integer, server_default="0"),
            sa.Column("imported_rows", sa.Integer, server_default="0"),
            sa.Column("skipped_rows", sa.Integer, server_default="0"),
            sa.Column("duplicate_rows", sa.Integer, server_default="0"),
            sa.Column("validation_errors_json", sa.Text, server_default="[]"),
            sa.Column("validation_warnings_json", sa.Text, server_default="[]"),
            sa.Column("import_log_json", sa.Text, server_default="[]"),
            sa.Column("preview_json", sa.Text, server_default="[]"),
            sa.Column("error_message", sa.Text, server_default=""),
            sa.Column("rollback_performed", sa.Boolean, server_default=sa.false()),
            sa.Column("triggered_by", sa.String(100), server_default=""),
            sa.Column("processing_duration_ms", sa.Integer, nullable=True),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
            sa.Column("validated_at", sa.DateTime, nullable=True),
            sa.Column("completed_at", sa.DateTime, nullable=True),
        )
        op.create_index("ix_import_jobs_owner_id", "import_jobs", ["owner_id"])
        op.create_index("ix_import_jobs_entity_type", "import_jobs", ["entity_type"])
        op.create_index("ix_import_jobs_status", "import_jobs", ["status"])
        op.create_index("ix_import_jobs_created_at", "import_jobs", ["created_at"])


def downgrade() -> None:
    tables = [
        "import_jobs",
        "ejar_settings",
        "ejar_contract_registrations",
        "ejar_sync_logs",
        "commissions",
        "agents",
        "commission_rules",
        "expenses",
        "vendors",
        "expense_categories",
    ]
    for t in tables:
        op.execute(sa.text(f"DROP TABLE IF EXISTS {t} CASCADE"))
