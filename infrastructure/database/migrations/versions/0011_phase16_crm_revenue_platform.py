"""
infrastructure/database/migrations/versions/0011_phase16_crm_revenue_platform.py
==================================================================================
Migration 0011 — Phase 16: Enterprise CRM & Revenue Operations Platform.

ADDITIVE ONLY — no existing tables modified, no columns removed.

New tables:
  crm_leads                        Lead Intelligence Engine (16A)
  crm_lead_contacts                Multiple contacts per lead (16A)
  crm_prospects                    Prospect & Buyer Journey (16C)
  crm_viewings                     Viewing records (16C)
  crm_negotiations                 Negotiation rounds (16C)
  crm_pipelines                    Pipeline definitions (16D)
  crm_pipeline_stages              Kanban columns (16D)
  crm_pipeline_cards               Kanban cards (16D)
  crm_pipeline_card_stage_history  Stage transition history (16D)
  crm_revenue_forecasts            Forecast snapshots (16E)
  crm_tasks                        Sales operations tasks (16F)
  crm_lead_activities              Customer 360° timeline (16G)
  crm_lead_score_events            Scoring history (16H)
  crm_lead_source_metrics          Source attribution (16B)
  crm_agent_performance_metrics    Agent KPIs (16B)
  crm_analytics_snapshots          Executive analytics (16J)
  crm_audit_log                    Compliance audit (16L)
  crm_ai_extensions                AI extension points (16M)
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:  # noqa: C901

    #  crm_leads 
    op.create_table(
        "crm_leads",
        sa.Column("id",                       sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("owner_id",                 sa.Integer,   nullable=False),
        sa.Column("assigned_agent_id",        sa.Integer,   nullable=True),
        sa.Column("full_name",                sa.String(300), nullable=False),
        sa.Column("full_name_ar",             sa.String(300), default=""),
        sa.Column("company_name",             sa.String(300), default=""),
        sa.Column("company_name_ar",          sa.String(300), default=""),
        sa.Column("nationality",              sa.String(10),  default=""),
        sa.Column("id_type",                  sa.String(30),  default=""),
        sa.Column("id_number",                sa.String(50),  default=""),
        sa.Column("primary_phone",            sa.String(30),  default=""),
        sa.Column("primary_whatsapp",         sa.String(30),  default=""),
        sa.Column("primary_email",            sa.String(200), default=""),
        sa.Column("status",                   sa.String(40),  nullable=False, server_default="new"),
        sa.Column("previous_status",          sa.String(40),  default=""),
        sa.Column("status_changed_at",        sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("lost_reason",              sa.String(300), default=""),
        sa.Column("lost_reason_detail",       sa.Text,        default=""),
        sa.Column("source",                   sa.String(40),  server_default="manual"),
        sa.Column("source_detail",            sa.String(300), default=""),
        sa.Column("source_campaign",          sa.String(200), default=""),
        sa.Column("source_medium",            sa.String(100), default=""),
        sa.Column("source_ref_id",            sa.String(200), default=""),
        sa.Column("referral_lead_id",         sa.BigInteger,  nullable=True),
        sa.Column("intent",                   sa.String(20),  server_default="rent"),
        sa.Column("property_types_json",      sa.Text,        server_default="[]"),
        sa.Column("preferred_districts_json", sa.Text,        server_default="[]"),
        sa.Column("budget_min",               sa.Numeric(14, 2), nullable=True),
        sa.Column("budget_max",               sa.Numeric(14, 2), nullable=True),
        sa.Column("budget_currency",          sa.String(5),   server_default="QAR"),
        sa.Column("bedrooms_min",             sa.Integer,     nullable=True),
        sa.Column("bedrooms_max",             sa.Integer,     nullable=True),
        sa.Column("area_min_sqm",             sa.Numeric(10, 2), nullable=True),
        sa.Column("area_max_sqm",             sa.Numeric(10, 2), nullable=True),
        sa.Column("move_in_date",             sa.Date,        nullable=True),
        sa.Column("special_requirements",     sa.Text,        default=""),
        sa.Column("requirement_notes_json",   sa.Text,        server_default="[]"),
        sa.Column("temperature",              sa.String(10),  server_default="cold"),
        sa.Column("score",                    sa.Integer,     server_default="0"),
        sa.Column("score_updated_at",         sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("priority",                 sa.String(10),  server_default="normal"),
        sa.Column("quality_grade",            sa.String(5),   server_default="C"),
        sa.Column("estimated_deal_value",     sa.Numeric(14, 2), server_default="0"),
        sa.Column("probability_pct",          sa.Integer,     server_default="20"),
        sa.Column("expected_close_date",      sa.Date,        nullable=True),
        sa.Column("weighted_value",           sa.Numeric(14, 2), server_default="0"),
        sa.Column("tags_json",                sa.Text,        server_default="[]"),
        sa.Column("segment",                  sa.String(100), default=""),
        sa.Column("category",                 sa.String(100), default=""),
        sa.Column("converted_to",             sa.String(20),  default=""),
        sa.Column("converted_at",             sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("prospect_id",              sa.BigInteger,  nullable=True),
        sa.Column("tenant_id",                sa.Integer,     nullable=True),
        sa.Column("contract_id",              sa.Integer,     nullable=True),
        sa.Column("next_follow_up_at",        sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("last_contacted_at",        sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("contact_attempts",         sa.Integer,     server_default="0"),
        sa.Column("notes",                    sa.Text,        default=""),
        sa.Column("ai_summary",               sa.Text,        default=""),
        sa.Column("ai_suggested_properties_json", sa.Text,   server_default="[]"),
        sa.Column("ai_next_action",           sa.String(300), default=""),
        sa.Column("ai_score_factors_json",    sa.Text,        server_default="{}"),
        sa.Column("ai_processed_at",          sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("created_at",               sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
        sa.Column("updated_at",               sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()"), onupdate=sa.text("NOW()")),
        sa.Column("archived_at",              sa.TIMESTAMP(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["assigned_agent_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
        sa.ForeignKeyConstraint(["contract_id"], ["contracts.id"]),
    )
    op.create_index("ix_crm_leads_owner_id",        "crm_leads", ["owner_id"])
    op.create_index("ix_crm_leads_assigned_agent",  "crm_leads", ["assigned_agent_id"])
    op.create_index("ix_crm_leads_status",          "crm_leads", ["status"])
    op.create_index("ix_crm_leads_source",          "crm_leads", ["source"])
    op.create_index("ix_crm_leads_temperature",     "crm_leads", ["temperature"])
    op.create_index("ix_crm_leads_intent",          "crm_leads", ["intent"])
    op.create_index("ix_crm_leads_primary_phone",   "crm_leads", ["primary_phone"])
    op.create_index("ix_crm_leads_primary_email",   "crm_leads", ["primary_email"])
    op.create_index("ix_crm_leads_next_followup",   "crm_leads", ["next_follow_up_at"])
    op.create_index("ix_crm_leads_owner_status",    "crm_leads", ["owner_id", "status"])
    op.create_index("ix_crm_leads_owner_source",    "crm_leads", ["owner_id", "source"])

    #  crm_lead_contacts 
    op.create_table(
        "crm_lead_contacts",
        sa.Column("id",                 sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("lead_id",            sa.BigInteger, nullable=False),
        sa.Column("contact_type",       sa.String(20), nullable=False),
        sa.Column("value",              sa.String(300), nullable=False),
        sa.Column("label",              sa.String(100), default=""),
        sa.Column("is_primary",         sa.Boolean,     server_default="false"),
        sa.Column("is_whatsapp_enabled", sa.Boolean,    server_default="false"),
        sa.Column("notes",              sa.String(300), default=""),
        sa.Column("created_at",         sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
        sa.ForeignKeyConstraint(["lead_id"], ["crm_leads.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_crm_lead_contacts_lead_id", "crm_lead_contacts", ["lead_id"])

    #  crm_prospects 
    op.create_table(
        "crm_prospects",
        sa.Column("id",               sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("owner_id",         sa.Integer,    nullable=False),
        sa.Column("lead_id",          sa.BigInteger, nullable=False, index=True),
        sa.Column("assigned_agent_id", sa.Integer,  nullable=True),
        sa.Column("stage",            sa.String(30), server_default="prospect"),
        sa.Column("stage_entered_at", sa.TIMESTAMP(timezone=True), server_default=sa.text("NOW()")),
        sa.Column("budget_min",       sa.Numeric(14, 2), nullable=True),
        sa.Column("budget_max",       sa.Numeric(14, 2), nullable=True),
        sa.Column("budget_history_json", sa.Text,   server_default="[]"),
        sa.Column("converted_to",     sa.String(20), default=""),
        sa.Column("converted_at",     sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("tenant_id",        sa.Integer,    nullable=True),
        sa.Column("contract_id",      sa.Integer,    nullable=True),
        sa.Column("notes",            sa.Text,        default=""),
        sa.Column("created_at",       sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
        sa.Column("updated_at",       sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()"), onupdate=sa.text("NOW()")),
        sa.ForeignKeyConstraint(["owner_id"],    ["users.id"]),
        sa.ForeignKeyConstraint(["lead_id"],     ["crm_leads.id"]),
        sa.ForeignKeyConstraint(["tenant_id"],   ["tenants.id"]),
        sa.ForeignKeyConstraint(["contract_id"], ["contracts.id"]),
    )
    op.create_index("ix_crm_prospects_owner_id", "crm_prospects", ["owner_id"])
    op.create_index("ix_crm_prospects_lead_id",  "crm_prospects", ["lead_id"])
    op.create_index("ix_crm_prospects_stage",    "crm_prospects", ["stage"])

    # Now we can add the FK from crm_leads.prospect_id → crm_prospects.id
    op.create_foreign_key(
        "fk_crm_leads_prospect_id", "crm_leads", "crm_prospects", ["prospect_id"], ["id"]
    )
    op.create_foreign_key(
        "fk_crm_leads_referral", "crm_leads", "crm_leads", ["referral_lead_id"], ["id"]
    )

    #  crm_viewings 
    op.create_table(
        "crm_viewings",
        sa.Column("id",                  sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("owner_id",            sa.Integer,    nullable=False),
        sa.Column("lead_id",             sa.BigInteger, nullable=True),
        sa.Column("prospect_id",         sa.BigInteger, nullable=True),
        sa.Column("assigned_agent_id",   sa.Integer,    nullable=True),
        sa.Column("property_id",         sa.Integer,    nullable=True),
        sa.Column("scheduled_at",        sa.TIMESTAMP(timezone=True), nullable=False),
        sa.Column("completed_at",        sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("status",              sa.String(20), server_default="scheduled"),
        sa.Column("duration_minutes",    sa.Integer,    server_default="60"),
        sa.Column("client_feedback",     sa.Text,       default=""),
        sa.Column("agent_feedback",      sa.Text,       default=""),
        sa.Column("interest_level",      sa.Integer,    server_default="0"),
        sa.Column("outcome_notes",       sa.Text,       default=""),
        sa.Column("follow_up_required",  sa.Boolean,    server_default="true"),
        sa.Column("created_at",          sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
        sa.Column("updated_at",          sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()"), onupdate=sa.text("NOW()")),
        sa.ForeignKeyConstraint(["owner_id"],    ["users.id"]),
        sa.ForeignKeyConstraint(["lead_id"],     ["crm_leads.id"]),
        sa.ForeignKeyConstraint(["prospect_id"], ["crm_prospects.id"]),
        sa.ForeignKeyConstraint(["property_id"], ["properties.id"]),
    )
    op.create_index("ix_crm_viewings_lead_id",      "crm_viewings", ["lead_id"])
    op.create_index("ix_crm_viewings_prospect_id",  "crm_viewings", ["prospect_id"])
    op.create_index("ix_crm_viewings_scheduled_at", "crm_viewings", ["scheduled_at"])
    op.create_index("ix_crm_viewings_status",       "crm_viewings", ["status"])

    #  crm_negotiations 
    op.create_table(
        "crm_negotiations",
        sa.Column("id",             sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("prospect_id",    sa.BigInteger, nullable=False),
        sa.Column("owner_id",       sa.Integer,    nullable=False),
        sa.Column("round_number",   sa.Integer,    server_default="1"),
        sa.Column("offer_amount",   sa.Numeric(14, 2), nullable=True),
        sa.Column("counter_amount", sa.Numeric(14, 2), nullable=True),
        sa.Column("status",         sa.String(20), server_default="open"),
        sa.Column("notes",          sa.Text,       default=""),
        sa.Column("created_at",     sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
        sa.ForeignKeyConstraint(["prospect_id"], ["crm_prospects.id"]),
        sa.ForeignKeyConstraint(["owner_id"],    ["users.id"]),
    )
    op.create_index("ix_crm_negotiations_prospect_id", "crm_negotiations", ["prospect_id"])

    #  crm_pipelines 
    op.create_table(
        "crm_pipelines",
        sa.Column("id",            sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("owner_id",      sa.Integer,    nullable=False),
        sa.Column("name",          sa.String(200), nullable=False),
        sa.Column("name_ar",       sa.String(200), default=""),
        sa.Column("pipeline_type", sa.String(30),  server_default="rental"),
        sa.Column("description",   sa.Text,        default=""),
        sa.Column("is_active",     sa.Boolean,     server_default="true"),
        sa.Column("display_order", sa.Integer,     server_default="0"),
        sa.Column("created_at",    sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
        sa.Column("updated_at",    sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()"), onupdate=sa.text("NOW()")),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"]),
    )
    op.create_index("ix_crm_pipelines_owner_id", "crm_pipelines", ["owner_id"])
    op.create_index("ix_crm_pipelines_type",     "crm_pipelines", ["pipeline_type"])

    #  crm_pipeline_stages 
    op.create_table(
        "crm_pipeline_stages",
        sa.Column("id",                   sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("pipeline_id",          sa.BigInteger, nullable=False),
        sa.Column("name",                 sa.String(200), nullable=False),
        sa.Column("name_ar",              sa.String(200), default=""),
        sa.Column("position",             sa.Integer,     server_default="0"),
        sa.Column("color",                sa.String(20),  server_default="'#8B1A1A'"),
        sa.Column("probability_default",  sa.Integer,     server_default="20"),
        sa.Column("is_closed_won",        sa.Boolean,     server_default="false"),
        sa.Column("is_closed_lost",       sa.Boolean,     server_default="false"),
        sa.Column("sla_days",             sa.Integer,     nullable=True),
        sa.Column("created_at",           sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
        sa.ForeignKeyConstraint(["pipeline_id"], ["crm_pipelines.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_crm_stages_pipeline_id", "crm_pipeline_stages", ["pipeline_id"])

    #  crm_pipeline_cards 
    op.create_table(
        "crm_pipeline_cards",
        sa.Column("id",                   sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("owner_id",             sa.Integer,    nullable=False),
        sa.Column("pipeline_id",          sa.BigInteger, nullable=False),
        sa.Column("stage_id",             sa.BigInteger, nullable=False),
        sa.Column("lead_id",              sa.BigInteger, nullable=True),
        sa.Column("assigned_agent_id",    sa.Integer,    nullable=True),
        sa.Column("title",                sa.String(300), nullable=False),
        sa.Column("deal_value",           sa.Numeric(14, 2), server_default="0"),
        sa.Column("probability_pct",      sa.Integer,     server_default="20"),
        sa.Column("weighted_value",       sa.Numeric(14, 2), server_default="0"),
        sa.Column("expected_close_date",  sa.Date,        nullable=True),
        sa.Column("position_in_stage",    sa.Integer,     server_default="0"),
        sa.Column("stage_entered_at",     sa.TIMESTAMP(timezone=True), server_default=sa.text("NOW()")),
        sa.Column("days_in_stage",        sa.Integer,     server_default="0"),
        sa.Column("is_stale",             sa.Boolean,     server_default="false"),
        sa.Column("notes",                sa.Text,        default=""),
        sa.Column("tags_json",            sa.Text,        server_default="[]"),
        sa.Column("created_at",           sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
        sa.Column("updated_at",           sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()"), onupdate=sa.text("NOW()")),
        sa.ForeignKeyConstraint(["owner_id"],    ["users.id"]),
        sa.ForeignKeyConstraint(["pipeline_id"], ["crm_pipelines.id"]),
        sa.ForeignKeyConstraint(["stage_id"],    ["crm_pipeline_stages.id"]),
        sa.ForeignKeyConstraint(["lead_id"],     ["crm_leads.id"]),
    )
    op.create_index("ix_crm_cards_owner_id",    "crm_pipeline_cards", ["owner_id"])
    op.create_index("ix_crm_cards_pipeline_id", "crm_pipeline_cards", ["pipeline_id"])
    op.create_index("ix_crm_cards_stage_id",    "crm_pipeline_cards", ["stage_id"])
    op.create_index("ix_crm_cards_lead_id",     "crm_pipeline_cards", ["lead_id"])
    op.create_index("ix_crm_cards_close_date",  "crm_pipeline_cards", ["expected_close_date"])

    #  crm_pipeline_card_stage_history 
    op.create_table(
        "crm_pipeline_card_stage_history",
        sa.Column("id",                 sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("card_id",            sa.BigInteger, nullable=False),
        sa.Column("from_stage_id",      sa.BigInteger, nullable=True),
        sa.Column("to_stage_id",        sa.BigInteger, nullable=False),
        sa.Column("moved_by_user_id",   sa.Integer,    nullable=True),
        sa.Column("days_in_from_stage", sa.Integer,    server_default="0"),
        sa.Column("moved_at",           sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
        sa.ForeignKeyConstraint(["card_id"],          ["crm_pipeline_cards.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["from_stage_id"],    ["crm_pipeline_stages.id"]),
        sa.ForeignKeyConstraint(["to_stage_id"],      ["crm_pipeline_stages.id"]),
        sa.ForeignKeyConstraint(["moved_by_user_id"], ["users.id"]),
    )
    op.create_index("ix_crm_stage_history_card_id",  "crm_pipeline_card_stage_history", ["card_id"])
    op.create_index("ix_crm_stage_history_moved_at", "crm_pipeline_card_stage_history", ["moved_at"])

    #  crm_revenue_forecasts 
    op.create_table(
        "crm_revenue_forecasts",
        sa.Column("id",                           sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("owner_id",                     sa.Integer,    nullable=False),
        sa.Column("period_type",                  sa.String(15), nullable=False),
        sa.Column("period_label",                 sa.String(20), nullable=False),
        sa.Column("period_start",                 sa.Date,       nullable=False),
        sa.Column("period_end",                   sa.Date,       nullable=False),
        sa.Column("pipeline_id",                  sa.BigInteger, nullable=True),
        sa.Column("agent_id",                     sa.Integer,    nullable=True),
        sa.Column("expected_revenue",             sa.Numeric(16, 2), server_default="0"),
        sa.Column("probability_weighted_revenue", sa.Numeric(16, 2), server_default="0"),
        sa.Column("best_case_revenue",            sa.Numeric(16, 2), server_default="0"),
        sa.Column("worst_case_revenue",           sa.Numeric(16, 2), server_default="0"),
        sa.Column("committed_revenue",            sa.Numeric(16, 2), server_default="0"),
        sa.Column("actual_revenue",               sa.Numeric(16, 2), server_default="0"),
        sa.Column("open_deals",                   sa.Integer,    server_default="0"),
        sa.Column("won_deals",                    sa.Integer,    server_default="0"),
        sa.Column("lost_deals",                   sa.Integer,    server_default="0"),
        sa.Column("forecast_accuracy_pct",        sa.Numeric(5, 2), nullable=True),
        sa.Column("ai_adjusted",                  sa.Boolean,    server_default="false"),
        sa.Column("ai_confidence",                sa.Numeric(5, 2), nullable=True),
        sa.Column("ai_notes",                     sa.Text,       default=""),
        sa.Column("computed_at",                  sa.TIMESTAMP(timezone=True), server_default=sa.text("NOW()")),
        sa.Column("created_at",                   sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
        sa.ForeignKeyConstraint(["owner_id"],    ["users.id"]),
        sa.ForeignKeyConstraint(["pipeline_id"], ["crm_pipelines.id"]),
        sa.ForeignKeyConstraint(["agent_id"],    ["users.id"]),
    )
    op.create_index("ix_crm_forecasts_owner_id",     "crm_revenue_forecasts", ["owner_id"])
    op.create_index("ix_crm_forecasts_period_type",  "crm_revenue_forecasts", ["period_type"])
    op.create_index("ix_crm_forecasts_agent_id",     "crm_revenue_forecasts", ["agent_id"])

    #  crm_tasks 
    op.create_table(
        "crm_tasks",
        sa.Column("id",                   sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("owner_id",             sa.Integer,    nullable=False),
        sa.Column("lead_id",              sa.BigInteger, nullable=True),
        sa.Column("assigned_to_user_id",  sa.Integer,    nullable=True),
        sa.Column("created_by_user_id",   sa.Integer,    nullable=True),
        sa.Column("task_type",            sa.String(30), nullable=False),
        sa.Column("title",                sa.String(300), nullable=False),
        sa.Column("description",          sa.Text,       default=""),
        sa.Column("priority",             sa.String(10), server_default="normal"),
        sa.Column("due_at",               sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("reminder_at",          sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("completed_at",         sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("status",               sa.String(20), server_default="pending"),
        sa.Column("outcome",              sa.Text,       default=""),
        sa.Column("sla_breach_at",        sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("is_sla_breached",      sa.Boolean,    server_default="false"),
        sa.Column("escalated_to_user_id", sa.Integer,    nullable=True),
        sa.Column("created_at",           sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
        sa.Column("updated_at",           sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()"), onupdate=sa.text("NOW()")),
        sa.ForeignKeyConstraint(["owner_id"],   ["users.id"]),
        sa.ForeignKeyConstraint(["lead_id"],    ["crm_leads.id"]),
        sa.ForeignKeyConstraint(["assigned_to_user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["created_by_user_id"],  ["users.id"]),
    )
    op.create_index("ix_crm_tasks_owner_id",   "crm_tasks", ["owner_id"])
    op.create_index("ix_crm_tasks_lead_id",    "crm_tasks", ["lead_id"])
    op.create_index("ix_crm_tasks_assigned",   "crm_tasks", ["assigned_to_user_id"])
    op.create_index("ix_crm_tasks_due_at",     "crm_tasks", ["due_at"])
    op.create_index("ix_crm_tasks_status",     "crm_tasks", ["status"])
    op.create_index("ix_crm_tasks_type",       "crm_tasks", ["task_type"])

    #  crm_lead_activities 
    op.create_table(
        "crm_lead_activities",
        sa.Column("id",                   sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("lead_id",              sa.BigInteger, nullable=False),
        sa.Column("owner_id",             sa.Integer,    nullable=False),
        sa.Column("created_by_user_id",   sa.Integer,    nullable=True),
        sa.Column("activity_type",        sa.String(30), nullable=False),
        sa.Column("direction",            sa.String(10), default=""),
        sa.Column("subject",              sa.String(400), default=""),
        sa.Column("body",                 sa.Text,       default=""),
        sa.Column("duration_seconds",     sa.Integer,    server_default="0"),
        sa.Column("outcome",              sa.String(100), default=""),
        sa.Column("metadata_json",        sa.Text,       server_default="{}"),
        sa.Column("occurred_at",          sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
        sa.Column("created_at",           sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
        sa.ForeignKeyConstraint(["lead_id"],  ["crm_leads.id"]),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"]),
    )
    op.create_index("ix_crm_activities_lead_id",     "crm_lead_activities", ["lead_id"])
    op.create_index("ix_crm_activities_occurred_at", "crm_lead_activities", ["occurred_at"])
    op.create_index("ix_crm_activities_type",        "crm_lead_activities", ["activity_type"])

    #  crm_lead_score_events 
    op.create_table(
        "crm_lead_score_events",
        sa.Column("id",                       sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("lead_id",                  sa.BigInteger, nullable=False),
        sa.Column("owner_id",                 sa.Integer,    nullable=False),
        sa.Column("score_before",             sa.Integer,    server_default="0"),
        sa.Column("score_after",              sa.Integer,    server_default="0"),
        sa.Column("temperature_before",       sa.String(10), server_default="cold"),
        sa.Column("temperature_after",        sa.String(10), server_default="cold"),
        sa.Column("factor_budget",            sa.Integer,    server_default="0"),
        sa.Column("factor_property_match",    sa.Integer,    server_default="0"),
        sa.Column("factor_engagement",        sa.Integer,    server_default="0"),
        sa.Column("factor_response_speed",    sa.Integer,    server_default="0"),
        sa.Column("factor_comm_frequency",    sa.Integer,    server_default="0"),
        sa.Column("factor_viewing_attendance",sa.Integer,    server_default="0"),
        sa.Column("factor_agent_feedback",    sa.Integer,    server_default="0"),
        sa.Column("factor_ai_boost",          sa.Integer,    server_default="0"),
        sa.Column("trigger",                  sa.String(100), server_default="manual"),
        sa.Column("notes",                    sa.String(300), default=""),
        sa.Column("created_at",               sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
        sa.ForeignKeyConstraint(["lead_id"],  ["crm_leads.id"]),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"]),
    )
    op.create_index("ix_crm_score_events_lead_id",    "crm_lead_score_events", ["lead_id"])
    op.create_index("ix_crm_score_events_created_at", "crm_lead_score_events", ["created_at"])

    #  crm_lead_source_metrics 
    op.create_table(
        "crm_lead_source_metrics",
        sa.Column("id",                     sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("owner_id",               sa.Integer,    nullable=False),
        sa.Column("source",                 sa.String(40), nullable=False),
        sa.Column("metric_date",            sa.Date,       nullable=False),
        sa.Column("lead_count",             sa.Integer,    server_default="0"),
        sa.Column("qualified_count",        sa.Integer,    server_default="0"),
        sa.Column("viewing_count",          sa.Integer,    server_default="0"),
        sa.Column("won_count",              sa.Integer,    server_default="0"),
        sa.Column("lost_count",             sa.Integer,    server_default="0"),
        sa.Column("total_revenue",          sa.Numeric(16, 2), server_default="0"),
        sa.Column("cost_total",             sa.Numeric(14, 2), server_default="0"),
        sa.Column("cost_per_lead",          sa.Numeric(10, 2), server_default="0"),
        sa.Column("cost_per_acquisition",   sa.Numeric(10, 2), server_default="0"),
        sa.Column("conversion_rate_pct",    sa.Numeric(5, 2),  server_default="0"),
        sa.Column("revenue_per_lead",       sa.Numeric(10, 2), server_default="0"),
        sa.Column("avg_deal_size",          sa.Numeric(14, 2), server_default="0"),
        sa.Column("avg_sales_cycle_days",   sa.Numeric(6, 1),  server_default="0"),
        sa.Column("created_at",             sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
        sa.Column("updated_at",             sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()"), onupdate=sa.text("NOW()")),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"]),
    )
    op.create_index("ix_crm_src_metrics_owner",  "crm_lead_source_metrics", ["owner_id"])
    op.create_index("ix_crm_src_metrics_source", "crm_lead_source_metrics", ["source"])
    op.create_index("ix_crm_src_metrics_date",   "crm_lead_source_metrics", ["metric_date"])
    op.create_index("ix_crm_src_metrics_owner_source_date", "crm_lead_source_metrics",
                    ["owner_id", "source", "metric_date"])

    #  crm_agent_performance_metrics 
    op.create_table(
        "crm_agent_performance_metrics",
        sa.Column("id",                      sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("owner_id",                sa.Integer,    nullable=False),
        sa.Column("agent_id",                sa.Integer,    nullable=False),
        sa.Column("source",                  sa.String(40), nullable=True),
        sa.Column("metric_date",             sa.Date,       nullable=False),
        sa.Column("leads_assigned",          sa.Integer,    server_default="0"),
        sa.Column("leads_contacted",         sa.Integer,    server_default="0"),
        sa.Column("viewings_completed",      sa.Integer,    server_default="0"),
        sa.Column("deals_won",               sa.Integer,    server_default="0"),
        sa.Column("deals_lost",              sa.Integer,    server_default="0"),
        sa.Column("revenue_generated",       sa.Numeric(16, 2), server_default="0"),
        sa.Column("avg_response_time_hours", sa.Numeric(6, 2),  server_default="0"),
        sa.Column("tasks_completed",         sa.Integer,    server_default="0"),
        sa.Column("tasks_overdue",           sa.Integer,    server_default="0"),
        sa.Column("conversion_rate_pct",     sa.Numeric(5, 2),  server_default="0"),
        sa.Column("win_rate_pct",            sa.Numeric(5, 2),  server_default="0"),
        sa.Column("pipeline_value",          sa.Numeric(16, 2), server_default="0"),
        sa.Column("created_at",              sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
        sa.Column("updated_at",              sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()"), onupdate=sa.text("NOW()")),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["agent_id"], ["users.id"]),
    )
    op.create_index("ix_crm_agent_perf_owner",  "crm_agent_performance_metrics", ["owner_id"])
    op.create_index("ix_crm_agent_perf_agent",  "crm_agent_performance_metrics", ["agent_id"])
    op.create_index("ix_crm_agent_perf_date",   "crm_agent_performance_metrics", ["metric_date"])

    #  crm_analytics_snapshots 
    op.create_table(
        "crm_analytics_snapshots",
        sa.Column("id",                         sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("owner_id",                   sa.Integer,    nullable=False),
        sa.Column("snapshot_type",              sa.String(15), nullable=False),
        sa.Column("period_label",               sa.String(20), nullable=False),
        sa.Column("snapshot_date",              sa.Date,       nullable=False),
        sa.Column("leads_total",                sa.Integer,    server_default="0"),
        sa.Column("leads_new",                  sa.Integer,    server_default="0"),
        sa.Column("leads_qualified",            sa.Integer,    server_default="0"),
        sa.Column("leads_won",                  sa.Integer,    server_default="0"),
        sa.Column("leads_lost",                 sa.Integer,    server_default="0"),
        sa.Column("leads_dormant",              sa.Integer,    server_default="0"),
        sa.Column("pipeline_total_value",       sa.Numeric(16, 2), server_default="0"),
        sa.Column("pipeline_weighted_value",    sa.Numeric(16, 2), server_default="0"),
        sa.Column("pipeline_card_count",        sa.Integer,    server_default="0"),
        sa.Column("revenue_actual",             sa.Numeric(16, 2), server_default="0"),
        sa.Column("revenue_forecast",           sa.Numeric(16, 2), server_default="0"),
        sa.Column("conversion_rate_pct",        sa.Numeric(5, 2),  server_default="0"),
        sa.Column("win_rate_pct",               sa.Numeric(5, 2),  server_default="0"),
        sa.Column("avg_deal_size",              sa.Numeric(14, 2), server_default="0"),
        sa.Column("avg_sales_cycle_days",       sa.Numeric(6, 1),  server_default="0"),
        sa.Column("source_breakdown_json",      sa.Text,       server_default="{}"),
        sa.Column("temperature_breakdown_json", sa.Text,       server_default="{}"),
        sa.Column("agent_breakdown_json",       sa.Text,       server_default="{}"),
        sa.Column("computed_at",                sa.TIMESTAMP(timezone=True), server_default=sa.text("NOW()")),
        sa.Column("created_at",                 sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"]),
    )
    op.create_index("ix_crm_snapshots_owner_id",   "crm_analytics_snapshots", ["owner_id"])
    op.create_index("ix_crm_snapshots_type",       "crm_analytics_snapshots", ["snapshot_type"])
    op.create_index("ix_crm_snapshots_date",       "crm_analytics_snapshots", ["snapshot_date"])

    #  crm_audit_log 
    op.create_table(
        "crm_audit_log",
        sa.Column("id",                    sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("lead_id",               sa.BigInteger, nullable=True),
        sa.Column("owner_id",              sa.Integer,    nullable=False),
        sa.Column("performed_by_user_id",  sa.Integer,    nullable=True),
        sa.Column("action",                sa.String(40), nullable=False),
        sa.Column("entity_type",           sa.String(30), nullable=False),
        sa.Column("entity_id",             sa.BigInteger, nullable=True),
        sa.Column("before_json",           sa.Text,       server_default="{}"),
        sa.Column("after_json",            sa.Text,       server_default="{}"),
        sa.Column("change_summary",        sa.String(500), default=""),
        sa.Column("ip_address",            sa.String(45), default=""),
        sa.Column("user_agent",            sa.String(300), default=""),
        sa.Column("occurred_at",           sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
        sa.ForeignKeyConstraint(["lead_id"],  ["crm_leads.id"]),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"]),
    )
    op.create_index("ix_crm_audit_lead_id",     "crm_audit_log", ["lead_id"])
    op.create_index("ix_crm_audit_owner_id",    "crm_audit_log", ["owner_id"])
    op.create_index("ix_crm_audit_action",      "crm_audit_log", ["action"])
    op.create_index("ix_crm_audit_entity_type", "crm_audit_log", ["entity_type"])
    op.create_index("ix_crm_audit_occurred_at", "crm_audit_log", ["occurred_at"])

    #  crm_ai_extensions 
    op.create_table(
        "crm_ai_extensions",
        sa.Column("id",                  sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("owner_id",            sa.Integer,    nullable=False),
        sa.Column("lead_id",             sa.BigInteger, nullable=True),
        sa.Column("integration_type",    sa.String(50), nullable=False),
        sa.Column("provider",            sa.String(50), server_default="openai"),
        sa.Column("model_used",          sa.String(100), default=""),
        sa.Column("status",              sa.String(20), server_default="pending"),
        sa.Column("request_json",        sa.Text,       server_default="{}"),
        sa.Column("response_json",       sa.Text,       server_default="{}"),
        sa.Column("error_message",       sa.Text,       default=""),
        sa.Column("tokens_used",         sa.Integer,    server_default="0"),
        sa.Column("latency_ms",          sa.Integer,    server_default="0"),
        sa.Column("external_portal",     sa.String(30), default=""),
        sa.Column("external_lead_id",    sa.String(200), default=""),
        sa.Column("external_synced_at",  sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("created_at",          sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
        sa.Column("updated_at",          sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()"), onupdate=sa.text("NOW()")),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["lead_id"],  ["crm_leads.id"]),
    )
    op.create_index("ix_crm_ai_ext_owner_id",   "crm_ai_extensions", ["owner_id"])
    op.create_index("ix_crm_ai_ext_lead_id",    "crm_ai_extensions", ["lead_id"])
    op.create_index("ix_crm_ai_ext_type",       "crm_ai_extensions", ["integration_type"])
    op.create_index("ix_crm_ai_ext_status",     "crm_ai_extensions", ["status"])


def downgrade() -> None:
    op.drop_table("crm_ai_extensions")
    op.drop_table("crm_audit_log")
    op.drop_table("crm_analytics_snapshots")
    op.drop_table("crm_agent_performance_metrics")
    op.drop_table("crm_lead_source_metrics")
    op.drop_table("crm_lead_score_events")
    op.drop_table("crm_lead_activities")
    op.drop_table("crm_tasks")
    op.drop_table("crm_revenue_forecasts")
    op.drop_table("crm_pipeline_card_stage_history")
    op.drop_table("crm_pipeline_cards")
    op.drop_table("crm_pipeline_stages")
    op.drop_table("crm_pipelines")
    op.drop_table("crm_negotiations")
    op.drop_table("crm_viewings")
    try:
        op.drop_constraint("fk_crm_leads_prospect_id", "crm_leads", type_="foreignkey")
        op.drop_constraint("fk_crm_leads_referral", "crm_leads", type_="foreignkey")
    except Exception:
        pass
    op.drop_table("crm_prospects")
    op.drop_table("crm_lead_contacts")
    op.drop_table("crm_leads")
