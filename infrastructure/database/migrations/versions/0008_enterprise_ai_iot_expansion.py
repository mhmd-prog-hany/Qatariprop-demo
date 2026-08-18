"""
Enterprise AI & IoT Expansion Migration
========================================
Revision ID: 0008_enterprise_ai_iot_expansion
Revises: 0007_enterprise_premium_vnext
Create Date: 2026-06-05

Additive-only migration for 5 enterprise-grade subsystems:

  FEATURE 1 — AI Intelligence Platform
    • ai_provider_configs     : LLM provider abstraction (OpenAI / Azure)
    • ai_rental_analyses      : rental pricing intelligence results
    • ai_vacancy_forecasts    : vacancy & turnover risk predictions
    • ai_portfolio_advisories : executive portfolio insight records
    • ai_copilot_sessions     : Copilot conversation sessions
    • ai_copilot_messages     : individual prompt/response pairs
    • ai_usage_logs           : token tracking & audit trail

  FEATURE 2 — Property Valuation Intelligence
    • valuation_requests      : valuation job records
    • valuation_comparables   : comparable property data
    • valuation_history       : point-in-time valuation snapshots
    • valuation_reports       : generated PDF report metadata

  FEATURE 3 — Maintenance Operations Center
    • maintenance_schedules   : preventive maintenance plans
    • maintenance_work_orders : full lifecycle work order system
    • maintenance_technicians : technician profiles & availability
    • maintenance_assets      : asset registry for asset-based PM
    • maintenance_sla_rules   : SLA policy definitions
    • maintenance_escalations : escalation history records

  FEATURE 4 — Visitor Management Platform
    • visitor_registrations   : visitor identity & pre-reg records
    • visitor_access_passes   : QR-coded time-limited passes
    • visitor_check_logs      : check-in / check-out log
    • visitor_approval_flows  : approval workflow records

  FEATURE 5 — Smart Property & IoT Platform
    • smart_devices           : device inventory & assignment
    • smart_access_rules      : access policy definitions
    • smart_access_events     : real-time access event log
    • iot_event_stream        : generic IoT event storage
    • smart_alerts            : anomaly / security alert records

All operations are additive.  Zero downtime — new tables only.
No modifications to existing tables.
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0008_enterprise_ai_iot_expansion"
down_revision = "0007_enterprise_premium_vnext"
branch_labels = None
depends_on = None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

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


def _safe_create_index(conn, index_name: str, ddl: str) -> None:
    if not _index_exists(conn, index_name):
        conn.execute(sa.text(ddl))


# ===========================================================================
# UPGRADE
# ===========================================================================

def upgrade() -> None:
    conn = op.get_bind()

    #  FEATURE 1: AI INTELLIGENCE PLATFORM 

    if not _table_exists(conn, "ai_provider_configs"):
        op.create_table(
            "ai_provider_configs",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False, index=True),
            sa.Column("provider", sa.String(50), nullable=False, default="openai"),
            sa.Column("model_name", sa.String(100), nullable=False, default="gpt-4o"),
            sa.Column("api_key_encrypted", sa.Text, nullable=True),
            sa.Column("endpoint_url", sa.String(500), nullable=True),
            sa.Column("azure_deployment", sa.String(200), nullable=True),
            sa.Column("azure_api_version", sa.String(50), nullable=True),
            sa.Column("max_tokens", sa.Integer, default=4096),
            sa.Column("temperature", sa.Numeric(3, 2), default=0.3),
            sa.Column("is_active", sa.Boolean, default=True),
            sa.Column("monthly_token_budget", sa.Integer, default=500000),
            sa.Column("tokens_used_this_month", sa.Integer, default=0),
            sa.Column("last_used_at", sa.DateTime, nullable=True),
            sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime, nullable=False, server_default=sa.func.now(), onupdate=sa.func.now()),
        )

    if not _table_exists(conn, "ai_rental_analyses"):
        op.create_table(
            "ai_rental_analyses",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False, index=True),
            sa.Column("property_id", sa.Integer, sa.ForeignKey("properties.id"), nullable=True),
            sa.Column("district", sa.String(200), nullable=True),
            sa.Column("property_category", sa.String(50), nullable=True),
            sa.Column("bedrooms", sa.Integer, default=0),
            sa.Column("area_sqm", sa.Numeric(10, 2), nullable=True),
            sa.Column("amenities_json", sa.Text, default="[]"),
            sa.Column("current_rent", sa.Numeric(12, 2), nullable=True),
            sa.Column("recommended_rent", sa.Numeric(12, 2), nullable=True),
            sa.Column("premium_rent", sa.Numeric(12, 2), nullable=True),
            sa.Column("conservative_rent", sa.Numeric(12, 2), nullable=True),
            sa.Column("confidence_score", sa.Numeric(5, 2), default=0),
            sa.Column("market_competitiveness_score", sa.Numeric(5, 2), default=0),
            sa.Column("pricing_rationale", sa.Text, default=""),
            sa.Column("market_conditions_summary", sa.Text, default=""),
            sa.Column("seasonality_factor", sa.Numeric(5, 3), default=1.0),
            sa.Column("comparable_count", sa.Integer, default=0),
            sa.Column("raw_ai_response", sa.Text, nullable=True),
            sa.Column("model_used", sa.String(100), nullable=True),
            sa.Column("tokens_used", sa.Integer, default=0),
            sa.Column("analysis_status", sa.String(30), default="pending"),
            sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
        )
        _safe_create_index(conn, "ix_ai_rental_analyses_property", "CREATE INDEX ix_ai_rental_analyses_property ON ai_rental_analyses(property_id)")

    if not _table_exists(conn, "ai_vacancy_forecasts"):
        op.create_table(
            "ai_vacancy_forecasts",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False, index=True),
            sa.Column("property_id", sa.Integer, sa.ForeignKey("properties.id"), nullable=True),
            sa.Column("forecast_period_months", sa.Integer, default=6),
            sa.Column("vacancy_probability", sa.Numeric(5, 2), default=0),
            sa.Column("turnover_risk_score", sa.Numeric(5, 2), default=0),
            sa.Column("expected_vacancy_days", sa.Integer, default=0),
            sa.Column("occupancy_forecast_pct", sa.Numeric(5, 2), default=0),
            sa.Column("revenue_at_risk_qar", sa.Numeric(12, 2), default=0),
            sa.Column("risk_level", sa.String(20), default="medium"),
            sa.Column("risk_factors_json", sa.Text, default="[]"),
            sa.Column("recommendations_json", sa.Text, default="[]"),
            sa.Column("historical_vacancy_rate", sa.Numeric(5, 2), nullable=True),
            sa.Column("avg_lease_duration_months", sa.Numeric(5, 1), nullable=True),
            sa.Column("raw_ai_response", sa.Text, nullable=True),
            sa.Column("model_used", sa.String(100), nullable=True),
            sa.Column("tokens_used", sa.Integer, default=0),
            sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
        )

    if not _table_exists(conn, "ai_portfolio_advisories"):
        op.create_table(
            "ai_portfolio_advisories",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False, index=True),
            sa.Column("advisory_type", sa.String(50), nullable=False),
            sa.Column("title", sa.String(300), nullable=False),
            sa.Column("title_ar", sa.String(300), default=""),
            sa.Column("summary", sa.Text, default=""),
            sa.Column("detail", sa.Text, default=""),
            sa.Column("priority", sa.String(20), default="medium"),
            sa.Column("affected_properties_json", sa.Text, default="[]"),
            sa.Column("recommended_actions_json", sa.Text, default="[]"),
            sa.Column("estimated_impact_qar", sa.Numeric(12, 2), nullable=True),
            sa.Column("is_dismissed", sa.Boolean, default=False),
            sa.Column("dismissed_at", sa.DateTime, nullable=True),
            sa.Column("raw_ai_response", sa.Text, nullable=True),
            sa.Column("tokens_used", sa.Integer, default=0),
            sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
        )

    if not _table_exists(conn, "ai_copilot_sessions"):
        op.create_table(
            "ai_copilot_sessions",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False, index=True),
            sa.Column("session_title", sa.String(300), default=""),
            sa.Column("session_type", sa.String(50), default="general"),
            sa.Column("context_entity_type", sa.String(50), nullable=True),
            sa.Column("context_entity_id", sa.Integer, nullable=True),
            sa.Column("total_tokens_used", sa.Integer, default=0),
            sa.Column("message_count", sa.Integer, default=0),
            sa.Column("is_archived", sa.Boolean, default=False),
            sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
        )

    if not _table_exists(conn, "ai_copilot_messages"):
        op.create_table(
            "ai_copilot_messages",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("session_id", sa.Integer, sa.ForeignKey("ai_copilot_sessions.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False, index=True),
            sa.Column("role", sa.String(20), nullable=False),
            sa.Column("content", sa.Text, nullable=False),
            sa.Column("prompt_tokens", sa.Integer, default=0),
            sa.Column("completion_tokens", sa.Integer, default=0),
            sa.Column("total_tokens", sa.Integer, default=0),
            sa.Column("model_used", sa.String(100), nullable=True),
            sa.Column("response_time_ms", sa.Integer, default=0),
            sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
        )

    if not _table_exists(conn, "ai_usage_logs"):
        op.create_table(
            "ai_usage_logs",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False, index=True),
            sa.Column("feature", sa.String(100), nullable=False),
            sa.Column("model_used", sa.String(100), nullable=True),
            sa.Column("prompt_tokens", sa.Integer, default=0),
            sa.Column("completion_tokens", sa.Integer, default=0),
            sa.Column("total_tokens", sa.Integer, default=0),
            sa.Column("cost_usd", sa.Numeric(10, 6), default=0),
            sa.Column("duration_ms", sa.Integer, default=0),
            sa.Column("status", sa.String(20), default="success"),
            sa.Column("error_message", sa.Text, nullable=True),
            sa.Column("reference_id", sa.Integer, nullable=True),
            sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
        )
        _safe_create_index(conn, "ix_ai_usage_logs_feature", "CREATE INDEX ix_ai_usage_logs_feature ON ai_usage_logs(feature, owner_id)")

    #  FEATURE 2: PROPERTY VALUATION INTELLIGENCE 

    if not _table_exists(conn, "valuation_requests"):
        op.create_table(
            "valuation_requests",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False, index=True),
            sa.Column("property_id", sa.Integer, sa.ForeignKey("properties.id"), nullable=True),
            sa.Column("reference_code", sa.String(50), nullable=False, unique=True),
            sa.Column("valuation_purpose", sa.String(50), default="market"),
            sa.Column("valuation_type", sa.String(50), default="automated"),
            sa.Column("status", sa.String(30), default="pending"),
            sa.Column("market_value_qar", sa.Numeric(14, 2), nullable=True),
            sa.Column("rental_value_monthly_qar", sa.Numeric(12, 2), nullable=True),
            sa.Column("appreciation_1y_pct", sa.Numeric(5, 2), nullable=True),
            sa.Column("appreciation_3y_pct", sa.Numeric(5, 2), nullable=True),
            sa.Column("appreciation_5y_pct", sa.Numeric(5, 2), nullable=True),
            sa.Column("confidence_score", sa.Numeric(5, 2), default=0),
            sa.Column("valuation_rationale", sa.Text, default=""),
            sa.Column("methodology_notes", sa.Text, default=""),
            sa.Column("comparable_count", sa.Integer, default=0),
            sa.Column("price_per_sqm", sa.Numeric(10, 2), nullable=True),
            sa.Column("district_avg_price_sqm", sa.Numeric(10, 2), nullable=True),
            sa.Column("investment_yield_pct", sa.Numeric(5, 2), nullable=True),
            sa.Column("cap_rate_pct", sa.Numeric(5, 2), nullable=True),
            sa.Column("gross_rental_yield_pct", sa.Numeric(5, 2), nullable=True),
            sa.Column("ai_raw_response", sa.Text, nullable=True),
            sa.Column("tokens_used", sa.Integer, default=0),
            sa.Column("report_generated", sa.Boolean, default=False),
            sa.Column("report_path", sa.String(500), nullable=True),
            sa.Column("requested_by_id", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
            sa.Column("completed_at", sa.DateTime, nullable=True),
            sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
        )

    if not _table_exists(conn, "valuation_comparables"):
        op.create_table(
            "valuation_comparables",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("valuation_id", sa.Integer, sa.ForeignKey("valuation_requests.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
            sa.Column("comparable_address", sa.String(500), nullable=False),
            sa.Column("district", sa.String(200), nullable=True),
            sa.Column("property_type", sa.String(50), nullable=True),
            sa.Column("bedrooms", sa.Integer, nullable=True),
            sa.Column("area_sqm", sa.Numeric(10, 2), nullable=True),
            sa.Column("sale_price_qar", sa.Numeric(14, 2), nullable=True),
            sa.Column("rental_price_monthly_qar", sa.Numeric(12, 2), nullable=True),
            sa.Column("price_per_sqm", sa.Numeric(10, 2), nullable=True),
            sa.Column("distance_km", sa.Numeric(5, 2), nullable=True),
            sa.Column("similarity_score", sa.Numeric(5, 2), default=0),
            sa.Column("transaction_date", sa.DateTime, nullable=True),
            sa.Column("data_source", sa.String(100), default="ai_estimate"),
            sa.Column("notes", sa.Text, default=""),
            sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
        )

    if not _table_exists(conn, "valuation_history"):
        op.create_table(
            "valuation_history",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False, index=True),
            sa.Column("property_id", sa.Integer, sa.ForeignKey("properties.id"), nullable=False, index=True),
            sa.Column("valuation_request_id", sa.Integer, sa.ForeignKey("valuation_requests.id"), nullable=True),
            sa.Column("valuation_date", sa.DateTime, nullable=False, server_default=sa.func.now()),
            sa.Column("market_value_qar", sa.Numeric(14, 2), nullable=True),
            sa.Column("rental_value_qar", sa.Numeric(12, 2), nullable=True),
            sa.Column("confidence_score", sa.Numeric(5, 2), default=0),
            sa.Column("value_change_pct", sa.Numeric(7, 3), nullable=True),
            sa.Column("notes", sa.Text, default=""),
            sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
        )

    #  FEATURE 3: MAINTENANCE OPERATIONS CENTER 

    if not _table_exists(conn, "maintenance_assets"):
        op.create_table(
            "maintenance_assets",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False, index=True),
            sa.Column("property_id", sa.Integer, sa.ForeignKey("properties.id"), nullable=True),
            sa.Column("asset_code", sa.String(50), nullable=False),
            sa.Column("asset_name", sa.String(300), nullable=False),
            sa.Column("asset_name_ar", sa.String(300), default=""),
            sa.Column("category", sa.String(100), nullable=False),
            sa.Column("manufacturer", sa.String(200), nullable=True),
            sa.Column("model_number", sa.String(200), nullable=True),
            sa.Column("serial_number", sa.String(200), nullable=True),
            sa.Column("purchase_date", sa.DateTime, nullable=True),
            sa.Column("purchase_cost_qar", sa.Numeric(12, 2), nullable=True),
            sa.Column("warranty_expiry", sa.DateTime, nullable=True),
            sa.Column("expected_lifespan_years", sa.Integer, nullable=True),
            sa.Column("condition", sa.String(30), default="good"),
            sa.Column("status", sa.String(30), default="active"),
            sa.Column("location_in_property", sa.String(300), default=""),
            sa.Column("notes", sa.Text, default=""),
            sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
        )

    if not _table_exists(conn, "maintenance_technicians"):
        op.create_table(
            "maintenance_technicians",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False, index=True),
            sa.Column("full_name", sa.String(200), nullable=False),
            sa.Column("full_name_ar", sa.String(200), default=""),
            sa.Column("employee_code", sa.String(50), nullable=True),
            sa.Column("specialization", sa.String(100), nullable=False),
            sa.Column("phone", sa.String(30), nullable=True),
            sa.Column("email", sa.String(200), nullable=True),
            sa.Column("availability_status", sa.String(30), default="available"),
            sa.Column("current_workload", sa.Integer, default=0),
            sa.Column("max_concurrent_jobs", sa.Integer, default=5),
            sa.Column("completed_jobs", sa.Integer, default=0),
            sa.Column("avg_completion_hours", sa.Numeric(6, 2), nullable=True),
            sa.Column("rating", sa.Numeric(3, 2), nullable=True),
            sa.Column("is_active", sa.Boolean, default=True),
            sa.Column("notes", sa.Text, default=""),
            sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
        )

    if not _table_exists(conn, "maintenance_schedules"):
        op.create_table(
            "maintenance_schedules",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False, index=True),
            sa.Column("property_id", sa.Integer, sa.ForeignKey("properties.id"), nullable=True),
            sa.Column("asset_id", sa.Integer, sa.ForeignKey("maintenance_assets.id"), nullable=True),
            sa.Column("schedule_name", sa.String(300), nullable=False),
            sa.Column("schedule_name_ar", sa.String(300), default=""),
            sa.Column("schedule_type", sa.String(50), default="preventive"),
            sa.Column("category", sa.String(100), nullable=False),
            sa.Column("description", sa.Text, default=""),
            sa.Column("frequency", sa.String(50), nullable=False),
            sa.Column("frequency_interval", sa.Integer, default=1),
            sa.Column("estimated_duration_hours", sa.Numeric(5, 2), default=1),
            sa.Column("estimated_cost_qar", sa.Numeric(10, 2), nullable=True),
            sa.Column("assigned_technician_id", sa.Integer, sa.ForeignKey("maintenance_technicians.id"), nullable=True),
            sa.Column("last_performed_at", sa.DateTime, nullable=True),
            sa.Column("next_due_at", sa.DateTime, nullable=True),
            sa.Column("is_active", sa.Boolean, default=True),
            sa.Column("compliance_required", sa.Boolean, default=False),
            sa.Column("notes", sa.Text, default=""),
            sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
        )

    if not _table_exists(conn, "maintenance_work_orders"):
        op.create_table(
            "maintenance_work_orders",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False, index=True),
            sa.Column("property_id", sa.Integer, sa.ForeignKey("properties.id"), nullable=True),
            sa.Column("schedule_id", sa.Integer, sa.ForeignKey("maintenance_schedules.id"), nullable=True),
            sa.Column("asset_id", sa.Integer, sa.ForeignKey("maintenance_assets.id"), nullable=True),
            sa.Column("work_order_number", sa.String(50), nullable=False, unique=True),
            sa.Column("title", sa.String(300), nullable=False),
            sa.Column("title_ar", sa.String(300), default=""),
            sa.Column("description", sa.Text, default=""),
            sa.Column("work_type", sa.String(50), default="corrective"),
            sa.Column("priority", sa.String(20), default="medium"),
            sa.Column("status", sa.String(30), default="open", index=True),
            sa.Column("assigned_technician_id", sa.Integer, sa.ForeignKey("maintenance_technicians.id"), nullable=True),
            sa.Column("requested_by_id", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
            sa.Column("approved_by_id", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
            sa.Column("sla_hours", sa.Integer, nullable=True),
            sa.Column("sla_deadline_at", sa.DateTime, nullable=True),
            sa.Column("sla_breached", sa.Boolean, default=False),
            sa.Column("scheduled_date", sa.DateTime, nullable=True),
            sa.Column("started_at", sa.DateTime, nullable=True),
            sa.Column("completed_at", sa.DateTime, nullable=True),
            sa.Column("actual_duration_hours", sa.Numeric(6, 2), nullable=True),
            sa.Column("estimated_cost_qar", sa.Numeric(10, 2), nullable=True),
            sa.Column("actual_cost_qar", sa.Numeric(10, 2), nullable=True),
            sa.Column("completion_notes", sa.Text, default=""),
            sa.Column("technician_rating", sa.Integer, nullable=True),
            sa.Column("tenant_notified", sa.Boolean, default=False),
            sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
        )
        _safe_create_index(conn, "ix_mwo_property_status", "CREATE INDEX ix_mwo_property_status ON maintenance_work_orders(property_id, status)")

    if not _table_exists(conn, "maintenance_escalations"):
        op.create_table(
            "maintenance_escalations",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("work_order_id", sa.Integer, sa.ForeignKey("maintenance_work_orders.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
            sa.Column("escalated_by_id", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
            sa.Column("escalation_reason", sa.Text, nullable=False),
            sa.Column("previous_status", sa.String(30), nullable=True),
            sa.Column("new_status", sa.String(30), nullable=True),
            sa.Column("resolved_at", sa.DateTime, nullable=True),
            sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
        )

    #  FEATURE 4: VISITOR MANAGEMENT PLATFORM 

    if not _table_exists(conn, "visitor_registrations"):
        op.create_table(
            "visitor_registrations",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False, index=True),
            sa.Column("property_id", sa.Integer, sa.ForeignKey("properties.id"), nullable=True),
            sa.Column("registration_code", sa.String(50), nullable=False, unique=True),
            sa.Column("visitor_type", sa.String(50), default="visitor"),
            sa.Column("full_name", sa.String(200), nullable=False),
            sa.Column("full_name_ar", sa.String(200), default=""),
            sa.Column("id_number", sa.String(50), nullable=True),
            sa.Column("id_type", sa.String(30), default="qid"),
            sa.Column("phone", sa.String(30), nullable=True),
            sa.Column("email", sa.String(200), nullable=True),
            sa.Column("company_name", sa.String(200), nullable=True),
            sa.Column("purpose_of_visit", sa.Text, default=""),
            sa.Column("host_user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
            sa.Column("scheduled_arrival", sa.DateTime, nullable=True),
            sa.Column("scheduled_departure", sa.DateTime, nullable=True),
            sa.Column("approval_status", sa.String(30), default="pending", index=True),
            sa.Column("approved_by_id", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
            sa.Column("approved_at", sa.DateTime, nullable=True),
            sa.Column("rejection_reason", sa.Text, nullable=True),
            sa.Column("pre_registered", sa.Boolean, default=False),
            sa.Column("notes", sa.Text, default=""),
            sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
        )

    if not _table_exists(conn, "visitor_access_passes"):
        op.create_table(
            "visitor_access_passes",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("visitor_id", sa.Integer, sa.ForeignKey("visitor_registrations.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False, index=True),
            sa.Column("pass_code", sa.String(100), nullable=False, unique=True),
            sa.Column("qr_data", sa.Text, nullable=True),
            sa.Column("pass_type", sa.String(30), default="single_use"),
            sa.Column("access_areas_json", sa.Text, default="[]"),
            sa.Column("valid_from", sa.DateTime, nullable=False),
            sa.Column("valid_until", sa.DateTime, nullable=False),
            sa.Column("is_active", sa.Boolean, default=True),
            sa.Column("used_count", sa.Integer, default=0),
            sa.Column("max_uses", sa.Integer, default=1),
            sa.Column("last_used_at", sa.DateTime, nullable=True),
            sa.Column("deactivated_at", sa.DateTime, nullable=True),
            sa.Column("deactivated_reason", sa.String(200), nullable=True),
            sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
        )

    if not _table_exists(conn, "visitor_check_logs"):
        op.create_table(
            "visitor_check_logs",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("visitor_id", sa.Integer, sa.ForeignKey("visitor_registrations.id"), nullable=False, index=True),
            sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False, index=True),
            sa.Column("property_id", sa.Integer, sa.ForeignKey("properties.id"), nullable=True),
            sa.Column("pass_id", sa.Integer, sa.ForeignKey("visitor_access_passes.id"), nullable=True),
            sa.Column("event_type", sa.String(20), nullable=False),
            sa.Column("checkpoint", sa.String(200), default="main_entrance"),
            sa.Column("verified_by_id", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
            sa.Column("verification_method", sa.String(50), default="manual"),
            sa.Column("notes", sa.Text, default=""),
            sa.Column("logged_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
        )
        _safe_create_index(conn, "ix_vcl_logged_at", "CREATE INDEX ix_vcl_logged_at ON visitor_check_logs(logged_at)")

    #  FEATURE 5: SMART PROPERTY & IoT PLATFORM 

    if not _table_exists(conn, "smart_devices"):
        op.create_table(
            "smart_devices",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False, index=True),
            sa.Column("property_id", sa.Integer, sa.ForeignKey("properties.id"), nullable=True),
            sa.Column("device_code", sa.String(100), nullable=False, unique=True),
            sa.Column("device_name", sa.String(300), nullable=False),
            sa.Column("device_type", sa.String(50), nullable=False),
            sa.Column("manufacturer", sa.String(200), nullable=True),
            sa.Column("model", sa.String(200), nullable=True),
            sa.Column("firmware_version", sa.String(50), nullable=True),
            sa.Column("mac_address", sa.String(50), nullable=True),
            sa.Column("ip_address", sa.String(50), nullable=True),
            sa.Column("installation_location", sa.String(300), default=""),
            sa.Column("status", sa.String(30), default="online", index=True),
            sa.Column("health_score", sa.Integer, default=100),
            sa.Column("battery_level", sa.Integer, nullable=True),
            sa.Column("signal_strength", sa.Integer, nullable=True),
            sa.Column("last_heartbeat_at", sa.DateTime, nullable=True),
            sa.Column("last_offline_at", sa.DateTime, nullable=True),
            sa.Column("offline_count_30d", sa.Integer, default=0),
            sa.Column("is_active", sa.Boolean, default=True),
            sa.Column("config_json", sa.Text, default="{}"),
            sa.Column("installed_at", sa.DateTime, nullable=True),
            sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
        )

    if not _table_exists(conn, "smart_access_rules"):
        op.create_table(
            "smart_access_rules",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False, index=True),
            sa.Column("device_id", sa.Integer, sa.ForeignKey("smart_devices.id"), nullable=True),
            sa.Column("property_id", sa.Integer, sa.ForeignKey("properties.id"), nullable=True),
            sa.Column("rule_name", sa.String(300), nullable=False),
            sa.Column("subject_type", sa.String(30), nullable=False),
            sa.Column("subject_id", sa.Integer, nullable=True),
            sa.Column("subject_name", sa.String(200), nullable=True),
            sa.Column("access_type", sa.String(30), default="scheduled"),
            sa.Column("valid_from", sa.DateTime, nullable=True),
            sa.Column("valid_until", sa.DateTime, nullable=True),
            sa.Column("schedule_json", sa.Text, default="{}"),
            sa.Column("pin_code", sa.String(100), nullable=True),
            sa.Column("is_active", sa.Boolean, default=True),
            sa.Column("notes", sa.Text, default=""),
            sa.Column("created_by_id", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
        )

    if not _table_exists(conn, "smart_access_events"):
        op.create_table(
            "smart_access_events",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False, index=True),
            sa.Column("device_id", sa.Integer, sa.ForeignKey("smart_devices.id"), nullable=True),
            sa.Column("property_id", sa.Integer, sa.ForeignKey("properties.id"), nullable=True),
            sa.Column("rule_id", sa.Integer, sa.ForeignKey("smart_access_rules.id"), nullable=True),
            sa.Column("event_type", sa.String(50), nullable=False),
            sa.Column("access_granted", sa.Boolean, default=False),
            sa.Column("denial_reason", sa.String(200), nullable=True),
            sa.Column("actor_type", sa.String(30), nullable=True),
            sa.Column("actor_id", sa.Integer, nullable=True),
            sa.Column("actor_name", sa.String(200), nullable=True),
            sa.Column("method_used", sa.String(50), nullable=True),
            sa.Column("is_anomaly", sa.Boolean, default=False),
            sa.Column("anomaly_reason", sa.Text, nullable=True),
            sa.Column("raw_device_data", sa.Text, nullable=True),
            sa.Column("occurred_at", sa.DateTime, nullable=False, server_default=sa.func.now(), index=True),
        )

    if not _table_exists(conn, "iot_event_stream"):
        op.create_table(
            "iot_event_stream",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False, index=True),
            sa.Column("device_id", sa.Integer, sa.ForeignKey("smart_devices.id"), nullable=True),
            sa.Column("property_id", sa.Integer, sa.ForeignKey("properties.id"), nullable=True),
            sa.Column("event_category", sa.String(50), nullable=False),
            sa.Column("event_type", sa.String(100), nullable=False),
            sa.Column("severity", sa.String(20), default="info"),
            sa.Column("payload_json", sa.Text, default="{}"),
            sa.Column("processed", sa.Boolean, default=False),
            sa.Column("processed_at", sa.DateTime, nullable=True),
            sa.Column("occurred_at", sa.DateTime, nullable=False, server_default=sa.func.now(), index=True),
        )

    if not _table_exists(conn, "smart_alerts"):
        op.create_table(
            "smart_alerts",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("owner_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False, index=True),
            sa.Column("device_id", sa.Integer, sa.ForeignKey("smart_devices.id"), nullable=True),
            sa.Column("property_id", sa.Integer, sa.ForeignKey("properties.id"), nullable=True),
            sa.Column("alert_type", sa.String(50), nullable=False),
            sa.Column("severity", sa.String(20), default="medium"),
            sa.Column("title", sa.String(300), nullable=False),
            sa.Column("description", sa.Text, default=""),
            sa.Column("is_acknowledged", sa.Boolean, default=False),
            sa.Column("acknowledged_by_id", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
            sa.Column("acknowledged_at", sa.DateTime, nullable=True),
            sa.Column("is_resolved", sa.Boolean, default=False),
            sa.Column("resolved_at", sa.DateTime, nullable=True),
            sa.Column("created_at", sa.DateTime, nullable=False, server_default=sa.func.now()),
        )
        _safe_create_index(conn, "ix_smart_alerts_unresolved", "CREATE INDEX ix_smart_alerts_unresolved ON smart_alerts(owner_id, is_resolved)")


# ===========================================================================
# DOWNGRADE (non-destructive: just drops the new tables)
# ===========================================================================

def downgrade() -> None:
    for table in [
        "smart_alerts", "iot_event_stream", "smart_access_events",
        "smart_access_rules", "smart_devices",
        "visitor_check_logs", "visitor_access_passes", "visitor_registrations",
        "maintenance_escalations", "maintenance_work_orders",
        "maintenance_schedules", "maintenance_technicians", "maintenance_assets",
        "valuation_history", "valuation_comparables", "valuation_requests",
        "ai_usage_logs", "ai_copilot_messages", "ai_copilot_sessions",
        "ai_portfolio_advisories", "ai_vacancy_forecasts",
        "ai_rental_analyses", "ai_provider_configs",
    ]:
        op.drop_table(table)
