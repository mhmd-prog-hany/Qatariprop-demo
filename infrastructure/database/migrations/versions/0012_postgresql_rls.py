"""PostgreSQL Row-Level Security (RLS) — real DB-level tenant isolation

Revision ID: 0012_rls
Revises: 0011_phase16_crm
Create Date: 2026-06-18 00:00:00.000000

Adds a session-local GUC `app.current_owner_id`, an RLS policy on every
table that has an `owner_id` column, and forces RLS even for the table
owner role. Application code MUST call
`SET LOCAL app.current_owner_id = '<id>'` at the start of each request
transaction (see infrastructure/multitenancy/rls.py) — if it forgets,
the GUC defaults to '-1' and every row is invisible, which fails safe
instead of leaking data.

Idempotent: safe to run multiple times.
"""
from __future__ import annotations

import logging
import os
import secrets

from alembic import op
import sqlalchemy as sa

logger = logging.getLogger(__name__)

revision = "0012_rls"
down_revision = "0011"
branch_labels = None
depends_on = None

# Application DB role used by the running service (non-superuser).
# Superusers / table owners bypass RLS unless FORCE ROW LEVEL SECURITY
# is set, which we do below, but we still create the role defensively
# in case deployments run as the table owner.
APP_ROLE = "qatariprop_app"


def _tables_with_owner_id(conn) -> list[str]:
    rows = conn.execute(sa.text(
        """
        SELECT DISTINCT table_name
        FROM information_schema.columns
        WHERE column_name = 'owner_id'
          AND table_schema = 'public'
        ORDER BY table_name
        """
    )).fetchall()
    return [r[0] for r in rows]


def upgrade() -> None:
    conn = op.get_bind()

    #  1. Session GUC default (so unset sessions see nothing, not everything) 
    # Set at the role level so the GUC has a fail-safe default of -1
    # (no rows match) whenever the app forgets to SET LOCAL it per-request.
    conn.execute(sa.text(
        "DO $$ BEGIN "
        "IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = current_user) THEN "
        f"EXECUTE format('ALTER ROLE %I SET app.current_owner_id = ''-1''', current_user); "
        "END IF; END $$;"
    ))

    #  2. Ensure a least-privilege app role exists (defensive) 
    #
    # SECURITY FIX: previously this hardcoded CREATE ROLE ... PASSWORD
    # 'changeme_in_production' with no warning and no enforcement to ever
    # change it, leaking a real, guessable credential straight into the
    # codebase. We now read the password from the QATARIPROP_APP_DB_PASSWORD
    # environment variable (which should be provisioned via the deployment's
    # secrets manager) and, only if it's genuinely unset (e.g. a fresh local
    # dev environment), generate a random one-time password and log it loudly
    # so it isn't silently used in production.
    app_role_password = os.environ.get("QATARIPROP_APP_DB_PASSWORD")
    if not app_role_password:
        app_role_password = secrets.token_urlsafe(32)
        logger.warning(
            "[SECURITY] QATARIPROP_APP_DB_PASSWORD is not set — generated a "
            "random one-time password for DB role '%s'. Set "
            "QATARIPROP_APP_DB_PASSWORD explicitly before deploying to "
            "production, or this role's password will be unrecoverable "
            "and unknown to your application config.",
            APP_ROLE,
        )

    conn.execute(
        sa.text(
            f"""
            DO $$
            BEGIN
                IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{APP_ROLE}') THEN
                    CREATE ROLE {APP_ROLE} LOGIN PASSWORD :pwd;
                END IF;
            END
            $$;
            """
        ).bindparams(pwd=app_role_password)
    )

    tables = _tables_with_owner_id(conn)

    for table in tables:
        # Enable + FORCE RLS so even the table owner is bound by policy
        # (FORCE is required because migrations typically run as owner).
        op.execute(sa.text(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY'))
        op.execute(sa.text(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY'))

        policy_name = f"rls_{table}_owner_isolation"
        conn.execute(sa.text(
            f"""
            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1 FROM pg_policies
                    WHERE tablename = '{table}' AND policyname = '{policy_name}'
                ) THEN
                    EXECUTE format(
                        'CREATE POLICY %I ON %I '
                        'USING (owner_id = current_setting(''app.current_owner_id'', true)::int) '
                        'WITH CHECK (owner_id = current_setting(''app.current_owner_id'', true)::int)',
                        '{policy_name}', '{table}'
                    );
                END IF;
            END
            $$;
            """
        ))

        # Grant table privileges to the app role (RLS policies need the
        # underlying GRANT to exist; RLS narrows rows, GRANT controls
        # column/operation access).
        op.execute(sa.text(
            f'GRANT SELECT, INSERT, UPDATE, DELETE ON "{table}" TO {APP_ROLE}'
        ))


def downgrade() -> None:
    conn = op.get_bind()
    tables = _tables_with_owner_id(conn)
    for table in tables:
        policy_name = f"rls_{table}_owner_isolation"
        op.execute(sa.text(f'DROP POLICY IF EXISTS "{policy_name}" ON "{table}"'))
        op.execute(sa.text(f'ALTER TABLE "{table}" NO FORCE ROW LEVEL SECURITY'))
        op.execute(sa.text(f'ALTER TABLE "{table}" DISABLE ROW LEVEL SECURITY'))
