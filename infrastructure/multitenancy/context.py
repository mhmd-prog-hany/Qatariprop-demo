"""
infrastructure/multitenancy/context.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Thread/coroutine-safe tenant context using Python contextvars.

Usage:
    # In web dependency:
    set_tenant_context(TenantContext(owner_id=user.id, is_admin=user.is_admin))

    # In repository:
    ctx = require_tenant_context()
    stmt = stmt.where(PropertyORM.owner_id == ctx.effective_owner_id)
"""
from __future__ import annotations

import logging
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Generator

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# The context var — one per async task / thread
# ---------------------------------------------------------------------------
_tenant_ctx_var: ContextVar["TenantContext | None"] = ContextVar(
    "qatariprop_tenant_ctx", default=None
)


@dataclass(frozen=True, slots=True)
class TenantContext:
    """
    Immutable snapshot of the current tenant's identity.

    owner_id       — the User.id of the data owner (property owner)
    is_admin       — True for ADMIN role: bypasses owner_id filter
    user_id        — the actual logged-in user (may differ from owner for staff)
    username       — for logging
    role           — 'admin' | 'owner' | 'staff' | 'tenant'
    request_id     — correlation id for tracing
    established_at — when context was set (for audit)
    """
    owner_id:       int
    user_id:        int
    username:       str
    role:           str
    is_admin:       bool = False
    request_id:     str = ""
    established_at: datetime = field(
        default_factory=lambda: datetime.now(UTC).replace(tzinfo=None)
    )

    @property
    def effective_owner_id(self) -> int | None:
        """
        Returns the owner_id to inject into WHERE clauses.
        Returns None for admins ONLY when ADMIN_BYPASS_TENANT_FILTER is True.

        SECURITY HARDENING PHASE 1:
          The bypass now requires BOTH the is_admin flag AND the explicit
          ADMIN_BYPASS_TENANT_FILTER setting to be True.  This prevents
          accidental global data exposure if the flag is left False (the
          new secure default).
        """
        if self.is_admin and self._bypass_enabled():
            return None
        return self.owner_id

    @property
    def can_bypass_tenant_filter(self) -> bool:
        return self.is_admin and self._bypass_enabled()

    @staticmethod
    def _bypass_enabled() -> bool:
        """Check ADMIN_BYPASS_TENANT_FILTER at call time (not cached on context)."""
        try:
            from infrastructure.config.settings import get_settings
            return get_settings().ADMIN_BYPASS_TENANT_FILTER
        except Exception:
            return False  # Fail safe — deny bypass if settings cannot be read

    def __str__(self) -> str:
        bypass = self._bypass_enabled()
        if self.is_admin and bypass:
            scope = "GLOBAL(bypass=ON)"
        elif self.is_admin:
            scope = f"owner={self.owner_id}(admin/bypass=OFF)"
        else:
            scope = f"owner={self.owner_id}"
        return f"TenantContext(user={self.username!r}, role={self.role}, scope={scope})"


# ---------------------------------------------------------------------------
# Context management API
# ---------------------------------------------------------------------------

def set_tenant_context(ctx: TenantContext) -> None:
    """Set the tenant context for the current coroutine/thread."""
    _tenant_ctx_var.set(ctx)
    logger.debug("Tenant context established: %s", ctx)


def get_current_tenant_context() -> TenantContext | None:
    """Return the current tenant context, or None if not set."""
    return _tenant_ctx_var.get()


def clear_tenant_context() -> None:
    """Clear the tenant context (call at end of request)."""
    _tenant_ctx_var.set(None)


def require_tenant_context() -> TenantContext:
    """
    Return the current tenant context or raise if missing.

    Repositories call this to enforce that every query runs
    inside an authenticated tenant scope.
    """
    ctx = _tenant_ctx_var.get()
    if ctx is None:
        raise RuntimeError(
            "No TenantContext set. All database operations require "
            "an authenticated tenant context. Did you forget to call "
            "set_tenant_context() in your web dependency or CLI command?"
        )
    return ctx


@contextmanager
def tenant_scope(ctx: TenantContext) -> Generator[TenantContext, None, None]:
    """
    Context manager for scoped tenant isolation.
    Restores previous context on exit (supports nested scopes).

    Usage:
        with tenant_scope(TenantContext(owner_id=1, ...)) as ctx:
            repo.get_all()  # automatically filtered
    """
    token = _tenant_ctx_var.set(ctx)
    try:
        yield ctx
    finally:
        _tenant_ctx_var.reset(token)
        logger.debug("Tenant context cleared: %s", ctx)
