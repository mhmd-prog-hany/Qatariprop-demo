"""
infrastructure/multitenancy/guards.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Tenant isolation guards used by repositories.

These are the enforcement layer — every repo method that reads or
writes data calls one of these guards to inject the correct WHERE clause.

Design:
  - apply_owner_filter(stmt, model): adds WHERE owner_id = ctx.owner_id
    (or nothing for admins)
  - assert_owns(entity_owner_id): raises AuthorizationError if the
    current user doesn't own the entity
  - assert_admin(): raises if the current user isn't admin
"""
from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import Select

from domain.exceptions import AuthorizationError
from infrastructure.multitenancy.context import require_tenant_context

logger = logging.getLogger(__name__)


def apply_owner_filter(stmt: Select, model: Any, owner_field: str = "owner_id") -> Select:
    """
    Inject tenant isolation into a SELECT statement.

    - Admins with ADMIN_BYPASS_TENANT_FILTER=True: returns stmt unchanged (sees all data)
    - Everyone else: adds WHERE <model.owner_field> = ctx.owner_id

    SECURITY HARDENING PHASE 1:
      Bypass now requires ADMIN_BYPASS_TENANT_FILTER=True (via context.can_bypass_tenant_filter).
      Every use of the bypass is audit-logged at WARNING level for traceability.

    Args:
        stmt:         SQLAlchemy SELECT statement
        model:        ORM model class with an owner_id column
        owner_field:  name of the FK column (default: 'owner_id')

    Returns:
        Modified SELECT with tenant filter applied.
    """
    ctx = require_tenant_context()
    if ctx.can_bypass_tenant_filter:
        logger.warning(
            "[SECURITY][AUDIT] ADMIN_BYPASS active: user=%r (id=%s, role=%s) "
            "accessing %s without tenant filter",
            ctx.username, ctx.user_id, ctx.role,
            getattr(model, "__tablename__", repr(model)),
        )
        return stmt

    col = getattr(model, owner_field)
    return stmt.where(col == ctx.owner_id)


def apply_owner_filter_optional(
    stmt: Select, model: Any, owner_field: str = "owner_id"
) -> Select:
    """
    Same as apply_owner_filter but doesn't raise if no context is set.
    Used in CLI commands where context may not be set globally.
    """
    from infrastructure.multitenancy.context import get_current_tenant_context
    ctx = get_current_tenant_context()
    if ctx is None or ctx.can_bypass_tenant_filter:
        return stmt
    col = getattr(model, owner_field)
    return stmt.where(col == ctx.owner_id)


def assert_owns(entity_owner_id: int, resource_name: str = "resource") -> None:
    """
    Assert the current tenant owns a specific entity.
    Raises AuthorizationError if they don't.

    Call this before any UPDATE or DELETE.
    """
    ctx = require_tenant_context()
    if ctx.can_bypass_tenant_filter:
        return  # Admin can modify anything
    if entity_owner_id != ctx.owner_id:
        logger.warning(
            "TENANT VIOLATION: user=%s tried to access %s owned by owner_id=%s",
            ctx.username, resource_name, entity_owner_id,
        )
        raise AuthorizationError(
            f"Access denied: you do not own this {resource_name}."
        )


def assert_admin() -> None:
    """Raise AuthorizationError if the current user is not an admin."""
    ctx = require_tenant_context()
    if not ctx.is_admin:
        raise AuthorizationError(
            "This operation requires administrator privileges."
        )


def get_current_owner_id() -> int:
    """Convenience: return the current tenant's owner_id."""
    return require_tenant_context().owner_id


def is_admin() -> bool:
    """Convenience: return True if the current user is an admin."""
    ctx = require_tenant_context()
    return ctx.is_admin
