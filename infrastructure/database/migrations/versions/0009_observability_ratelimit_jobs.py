"""
infrastructure/database/migrations/versions/0009_observability_ratelimit_jobs.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Migration 0009 — Observability, Rate Limiting Audit, Job Audit Log
Phase 3 + 4 + 5 — Additive Only.

Adds:
  - rate_limit_events  : audit trail for all rate-limit block events
  - background_job_log : execution log for background jobs (Phase 5)

NO existing tables are modified.
NO existing columns are changed.
NO existing indexes are dropped.
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers
revision = "0009"
down_revision = "0008_enterprise_ai_iot_expansion"
branch_labels = None
depends_on = None


def upgrade() -> None:
    #  rate_limit_events 
    op.create_table(
        "rate_limit_events",
        sa.Column("id",            sa.BigInteger,   primary_key=True, autoincrement=True),
        sa.Column("event_type",    sa.String(64),   nullable=False, index=True),
        sa.Column("ip_hash",       sa.String(64),   nullable=True,  index=True),
        sa.Column("username",      sa.String(255),  nullable=True,  index=True),
        sa.Column("limiter_type",  sa.String(32),   nullable=True),
        sa.Column("endpoint",      sa.String(512),  nullable=True),
        sa.Column("violation_count", sa.Integer,    nullable=True, default=1),
        sa.Column("block_duration_seconds", sa.Integer, nullable=True),
        sa.Column("reason",        sa.Text,         nullable=True),
        sa.Column("request_path",  sa.String(512),  nullable=True),
        sa.Column("user_agent",    sa.Text,         nullable=True),
        sa.Column("created_at",    sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
    )
    op.create_index("ix_rate_limit_events_created_at", "rate_limit_events", ["created_at"])
    op.create_index("ix_rate_limit_events_ip_type",    "rate_limit_events", ["ip_hash", "event_type"])

    #  background_job_log 
    op.create_table(
        "background_job_log",
        sa.Column("id",          sa.BigInteger,  primary_key=True, autoincrement=True),
        sa.Column("job_id",      sa.String(64),  nullable=False, index=True),
        sa.Column("job_type",    sa.String(128), nullable=False, index=True),
        sa.Column("queue",       sa.String(64),  nullable=True),
        sa.Column("status",      sa.String(32),  nullable=False, index=True),
        sa.Column("retry_count", sa.Integer,     nullable=False, default=0),
        sa.Column("duration_ms", sa.Integer,     nullable=True),
        sa.Column("error",       sa.Text,        nullable=True),
        sa.Column("payload",     postgresql.JSONB, nullable=True),
        sa.Column("started_at",  sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("finished_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column("created_at",  sa.TIMESTAMP(timezone=True), nullable=False,
                  server_default=sa.text("NOW()")),
    )
    op.create_index("ix_background_job_log_created_at", "background_job_log", ["created_at"])
    op.create_index("ix_background_job_log_type_status", "background_job_log", ["job_type", "status"])


def downgrade() -> None:
    op.drop_table("background_job_log")
    op.drop_table("rate_limit_events")
