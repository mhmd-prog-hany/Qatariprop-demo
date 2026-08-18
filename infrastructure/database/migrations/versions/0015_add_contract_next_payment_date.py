"""
infrastructure/database/migrations/versions/0015_add_contract_next_payment_date.py
=========================================================================
Migration 0015 — Add next_payment_date column to contracts table.

Bug fix: The Rent Reminder background job (infrastructure/background/jobs.py)
queries ContractORM.next_payment_date but the column was never created in the
database. Without it the job crashes at runtime with an OperationalError.

This migration:
  1. Adds the nullable next_payment_date DATE column (with an index).
  2. Back-fills existing active contracts by computing the next due date
     from start_date + payment_frequency, rolling forward to a future date.

Revision ID: 0015
Revises: 0014
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy import text


revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()

    # 1. Add the column (nullable — existing rows get NULL until back-fill)
    op.add_column(
        "contracts",
        sa.Column("next_payment_date", sa.Date(), nullable=True),
    )
    op.create_index(
        "ix_contracts_next_payment_date",
        "contracts",
        ["next_payment_date"],
    )

    # 2. Back-fill: compute next payment date for active contracts.
    #    Logic mirrors what the background job expects:
    #      - monthly  → same day-of-month next month (or next future occurrence)
    #      - quarterly → same day, 3 months ahead
    #      - yearly   → same day, 1 year ahead
    #    We use PostgreSQL date arithmetic for correctness.
    conn.execute(text("""
        UPDATE contracts
        SET next_payment_date = (
            CASE payment_frequency
                WHEN 'monthly' THEN
                    -- Find the next monthly occurrence >= today
                    start_date + (
                        CEIL(
                            EXTRACT(EPOCH FROM (CURRENT_DATE - start_date)) /
                            EXTRACT(EPOCH FROM INTERVAL '30 days')
                        ) * INTERVAL '1 month'
                    )::INTERVAL
                WHEN 'quarterly' THEN
                    start_date + (
                        CEIL(
                            EXTRACT(EPOCH FROM (CURRENT_DATE - start_date)) /
                            EXTRACT(EPOCH FROM INTERVAL '90 days')
                        ) * INTERVAL '3 months'
                    )::INTERVAL
                WHEN 'yearly' THEN
                    start_date + (
                        CEIL(
                            EXTRACT(EPOCH FROM (CURRENT_DATE - start_date)) /
                            EXTRACT(EPOCH FROM INTERVAL '365 days')
                        ) * INTERVAL '1 year'
                    )::INTERVAL
                ELSE
                    -- Default: treat as monthly
                    start_date + (
                        CEIL(
                            EXTRACT(EPOCH FROM (CURRENT_DATE - start_date)) /
                            EXTRACT(EPOCH FROM INTERVAL '30 days')
                        ) * INTERVAL '1 month'
                    )::INTERVAL
            END
        )::DATE
        WHERE status = 'active'
          AND start_date IS NOT NULL
    """))


def downgrade() -> None:
    op.drop_index("ix_contracts_next_payment_date", table_name="contracts")
    op.drop_column("contracts", "next_payment_date")
