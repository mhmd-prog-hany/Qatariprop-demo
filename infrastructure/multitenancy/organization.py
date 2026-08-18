"""
infrastructure/multitenancy/organization.py
============================================
Multi-Tenancy B2B Organization Layer — Fix #2
===============================================

Adds a proper Organization / Tenant hierarchy so the system can serve
"real estate companies" (B2B), not just individual owners (B2C).

Architecture
------------

    Organization (الشركة)
    
     OrganizationMember (العضوية)
          role = OWNER          → full access to org data
          role = MANAGER        → all ops, no billing/delete
          role = AGENT          → own leads/properties only
          role = VIEWER         → read-only
    
     All data tables gain an  org_id  column (via migration below)
        The existing  owner_id  remains for backward-compat and is
        the  user.id  of the Organisation's founding user.

Key classes
-----------
  OrgContext                — request-scoped org context (replaces raw owner_id)
  get_org_context()         — FastAPI dependency
  require_org_role()        — factory: Depends(require_org_role(OrgRole.MANAGER))

Migration SQL
-------------
  See saas_fixes/migrations/0016_organizations.py

ADDITIVE — no existing file is modified.
"""
from __future__ import annotations

import logging
from enum import Enum
from dataclasses import dataclass
from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from infrastructure.database.base import get_session
from presentation.web.deps import get_current_user

logger = logging.getLogger(__name__)


# 
# Org-level roles (separate from the existing UserRole enum)
# 

class OrgRole(str, Enum):
    OWNER   = "owner"    # Founding user — full access including billing
    MANAGER = "manager"  # Admin-level but cannot delete org or change billing
    AGENT   = "agent"    # Day-to-day ops on their own assigned properties
    VIEWER  = "viewer"   # Read-only for reporting/auditing


# Role ordering: higher index = more permissions
_ROLE_RANK: dict[OrgRole, int] = {
    OrgRole.VIEWER:  0,
    OrgRole.AGENT:   1,
    OrgRole.MANAGER: 2,
    OrgRole.OWNER:   3,
}


# 
# Request-scoped context object
# 

@dataclass
class OrgContext:
    """
    Carries organisation identity for the current request.

    Available via ``request.state.org_ctx`` after get_org_context() runs,
    or via the Depends() dependency directly in route signatures.
    """
    org_id:       int
    org_name:     str
    user_id:      int
    user_role:    OrgRole
    is_org_owner: bool   # True only for the founding user (billing access)

    @property
    def can_manage(self) -> bool:
        return _ROLE_RANK[self.user_role] >= _ROLE_RANK[OrgRole.MANAGER]

    @property
    def can_write(self) -> bool:
        return _ROLE_RANK[self.user_role] >= _ROLE_RANK[OrgRole.AGENT]

    @property
    def can_read(self) -> bool:
        return True  # all roles can read within their org


# 
# DB helpers
# 

def _resolve_org_membership(user_id: int, session: Session) -> Optional[tuple[int, str, str]]:
    """
    Return (org_id, org_name, org_role) for the given user, or None.

    Reads from the organizations + organization_members tables created by
    migration 0016.  Falls back gracefully if tables don't exist yet.
    """
    try:
        from sqlalchemy import text
        row = session.execute(
            text(
                """
                SELECT  o.id, o.name, om.role
                FROM    organizations          o
                JOIN    organization_members   om ON om.org_id = o.id
                WHERE   om.user_id = :uid
                  AND   om.is_active = true
                ORDER   BY om.joined_at ASC
                LIMIT   1
                """
            ),
            {"uid": user_id},
        ).fetchone()
        return (row[0], row[1], row[2]) if row else None
    except Exception as exc:
        logger.debug("[Org] organization tables not yet migrated: %s", exc)
        return None


# 
# FastAPI dependencies
# 

async def get_org_context(
    request: Request,
    current_user=Depends(get_current_user),
    session: Session = Depends(get_session),
) -> OrgContext:
    """
    Resolve the Organisation context for the current authenticated user.

    • If an organisations table exists and the user belongs to one, returns
      a full OrgContext with the org_id and the user's role within it.
    • If the tables don't exist yet (pre-migration), synthesises a personal
      organisation using owner_id=user.id with OWNER role so that existing
      B2C behaviour is fully preserved — zero breaking changes.

    Exposes the context via ``request.state.org_ctx`` for middleware/logging
    as well as returning it for Depends() injection.
    """
    if not hasattr(current_user, "id"):
        # Not authenticated — let auth layer handle, return placeholder
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )

    user_id: int = current_user.id
    membership = _resolve_org_membership(user_id, session)

    if membership:
        org_id, org_name, role_str = membership
        try:
            org_role = OrgRole(role_str)
        except ValueError:
            org_role = OrgRole.VIEWER

        ctx = OrgContext(
            org_id       = org_id,
            org_name     = org_name,
            user_id      = user_id,
            user_role    = org_role,
            is_org_owner = (org_role == OrgRole.OWNER),
        )
    else:
        # Fallback: personal "org" — user is sole owner, B2C mode
        ctx = OrgContext(
            org_id       = user_id,         # org_id == user.id for solo users
            org_name     = getattr(current_user, "full_name", "Personal"),
            user_id      = user_id,
            user_role    = OrgRole.OWNER,
            is_org_owner = True,
        )

    request.state.org_ctx = ctx
    logger.debug(
        "[Org] Context resolved: org=%d user=%d role=%s",
        ctx.org_id, ctx.user_id, ctx.user_role,
    )
    return ctx


def require_org_role(minimum_role: OrgRole):
    """
    Dependency factory — enforces a minimum OrgRole.

    Usage::

        @router.delete("/properties/{pid}")
        async def delete_property(
            pid: int,
            org: OrgContext = Depends(require_org_role(OrgRole.MANAGER)),
        ):
            ...
    """
    async def _inner(
        org: OrgContext = Depends(get_org_context),
    ) -> OrgContext:
        if _ROLE_RANK[org.user_role] < _ROLE_RANK[minimum_role]:
            logger.warning(
                "[Org] Access denied: user=%d has role=%s, need %s",
                org.user_id, org.user_role, minimum_role,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "error":   "insufficient_org_role",
                    "message": (
                        f"هذا الإجراء يتطلب صلاحية {minimum_role.value} على الأقل. "
                        f"صلاحيتك الحالية: {org.user_role.value}"
                    ),
                    "required": minimum_role.value,
                    "current":  org.user_role.value,
                },
            )
        return org

    return _inner


# 
# Migration SQL (run via Alembic — add as 0016_organizations.py)
# 

MIGRATION_SQL = """
-- 0016_organizations.py
-- Adds Organisation and Membership tables for B2B multi-tenancy.
-- All existing data is migrated: each current user becomes the OWNER
-- of their own personal organisation.

CREATE TABLE IF NOT EXISTS organizations (
    id          SERIAL PRIMARY KEY,
    name        VARCHAR(255) NOT NULL,
    name_ar     VARCHAR(255) NOT NULL DEFAULT '',
    slug        VARCHAR(100) UNIQUE,           -- URL-safe identifier
    logo_url    TEXT,
    plan_tier   VARCHAR(50)  NOT NULL DEFAULT 'trial',
    is_active   BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at  TIMESTAMP    NOT NULL DEFAULT NOW(),
    updated_at  TIMESTAMP    NOT NULL DEFAULT NOW(),
    -- Billing owner (Stripe customer maps to this user)
    billing_user_id INTEGER REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS organization_members (
    id          SERIAL PRIMARY KEY,
    org_id      INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    user_id     INTEGER NOT NULL REFERENCES users(id)         ON DELETE CASCADE,
    role        VARCHAR(50) NOT NULL DEFAULT 'agent',         -- OrgRole enum
    is_active   BOOLEAN     NOT NULL DEFAULT TRUE,
    invited_by  INTEGER REFERENCES users(id),
    joined_at   TIMESTAMP   NOT NULL DEFAULT NOW(),
    UNIQUE (org_id, user_id)
);

-- Migrate existing users: each becomes the OWNER of a personal org.
INSERT INTO organizations (name, name_ar, billing_user_id, created_at)
    SELECT COALESCE(NULLIF(full_name,''), username),
           COALESCE(NULLIF(full_name_ar,''), username),
           id,
           created_at
    FROM   users
    ON CONFLICT DO NOTHING;

INSERT INTO organization_members (org_id, user_id, role, joined_at)
    SELECT o.id, o.billing_user_id, 'owner', o.created_at
    FROM   organizations o
    WHERE  o.billing_user_id IS NOT NULL
    ON CONFLICT DO NOTHING;

-- Index for fast membership lookups
CREATE INDEX IF NOT EXISTS idx_org_members_user ON organization_members(user_id);
CREATE INDEX IF NOT EXISTS idx_org_members_org  ON organization_members(org_id);
"""


__all__ = [
    "OrgRole",
    "OrgContext",
    "get_org_context",
    "require_org_role",
    "MIGRATION_SQL",
]
