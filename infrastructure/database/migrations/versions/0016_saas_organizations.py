"""
0016_saas_organizations.py
===========================
SaaS Multi-Tenancy Migration — Fix #2
Migration ID: 0016_saas_organizations
Revises: 0015_add_contract_next_payment_date

Adds:
  • organizations         — B2B tenant (company) entity
  • organization_members  — maps users to orgs with roles (OWNER/MANAGER/AGENT/VIEWER)

Backward-compatible: every existing user is migrated to their own
personal organisation with OWNER role, so all existing B2C queries
continue to work unchanged (org.org_id == user.id for solo users).
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

# Alembic metadata
revision      = "0016_saas_organizations"
down_revision = "0015_add_contract_next_payment_date"
branch_labels = None
depends_on    = None


def upgrade() -> None:
    #  1. organizations table 
    op.execute("""
        CREATE TABLE IF NOT EXISTS organizations (
            id              SERIAL          PRIMARY KEY,
            name            VARCHAR(255)    NOT NULL,
            name_ar         VARCHAR(255)    NOT NULL DEFAULT '',
            slug            VARCHAR(100)    UNIQUE,
            logo_url        TEXT,
            plan_tier       VARCHAR(50)     NOT NULL DEFAULT 'trial',
            is_active       BOOLEAN         NOT NULL DEFAULT TRUE,
            created_at      TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
            updated_at      TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
            billing_user_id INTEGER         REFERENCES users(id) ON DELETE SET NULL
        )
    """)

    #  2. organization_members table 
    op.execute("""
        CREATE TABLE IF NOT EXISTS organization_members (
            id          SERIAL      PRIMARY KEY,
            org_id      INTEGER     NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
            user_id     INTEGER     NOT NULL REFERENCES users(id)         ON DELETE CASCADE,
            role        VARCHAR(50) NOT NULL DEFAULT 'agent',
            is_active   BOOLEAN     NOT NULL DEFAULT TRUE,
            invited_by  INTEGER     REFERENCES users(id),
            joined_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            UNIQUE (org_id, user_id)
        )
    """)

    #  3. Indexes 
    op.execute("""
        CREATE INDEX IF NOT EXISTS idx_org_members_user_id ON organization_members(user_id);
        CREATE INDEX IF NOT EXISTS idx_org_members_org_id  ON organization_members(org_id);
        CREATE INDEX IF NOT EXISTS idx_orgs_billing_user   ON organizations(billing_user_id);
    """)

    #  4. Migrate existing users → personal orgs (B2C backward-compat) 
    # Each user becomes the OWNER of their own personal organization.
    # org_id will equal user.id for all pre-existing users, so existing
    # queries that use owner_id = user.id continue to work without change.
    op.execute("""
        INSERT INTO organizations (id, name, name_ar, billing_user_id, created_at, updated_at)
            SELECT
                u.id,
                COALESCE(NULLIF(TRIM(u.full_name), ''), u.username, 'User ' || u.id::text),
                COALESCE(NULLIF(TRIM(u.full_name), ''), u.username, 'User ' || u.id::text),
                u.id,
                u.created_at,
                NOW()
            FROM users u
            ON CONFLICT (id) DO NOTHING
    """)

    op.execute("""
        INSERT INTO organization_members (org_id, user_id, role, is_active, joined_at)
            SELECT o.id, o.billing_user_id, 'owner', TRUE, o.created_at
            FROM   organizations o
            WHERE  o.billing_user_id IS NOT NULL
            ON CONFLICT (org_id, user_id) DO NOTHING
    """)

    #  5. Reset sequence so new orgs get IDs above existing user IDs 
    op.execute("""
        SELECT setval(
            'organizations_id_seq',
            GREATEST((SELECT MAX(id) FROM organizations), 1) + 1000
        )
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS organization_members CASCADE")
    op.execute("DROP TABLE IF EXISTS organizations CASCADE")
