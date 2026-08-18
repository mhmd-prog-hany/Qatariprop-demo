"""
infrastructure/multitenancy/rls.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Bridges Python-level TenantContext to PostgreSQL Row-Level Security.

The 0012_postgresql_rls migration enables RLS policies on every table
with an `owner_id` column, scoped by the session GUC
`app.current_owner_id`. This module sets that GUC at the start of every
SQLAlchemy transaction so the DB itself enforces isolation — even if a
repository forgets a `.filter_by(owner_id=...)` clause, Postgres will
not return rows for other tenants.

Fail-safe behaviour:
  - No TenantContext set            -> GUC stays at '-1' (migration
                                        default) -> zero rows visible.
  - Admin with bypass enabled       -> GUC set to a sentinel that no
                                        policy can match positively, so
                                        admin bypass is handled by NOT
                                        relying on RLS for admins; admin
                                        queries should use a separate
                                        DB role/connection if true
                                        cross-tenant access is needed.
                                        Until that exists, admins get
                                        the same RLS scoping as regular
                                        owners (safe default).

Wiring (call once at app startup, e.g. in infrastructure/container.py
or web_main.py after the engine is created):

    from infrastructure.multitenancy.rls import register_rls_session_events
    register_rls_session_events(engine)
"""
from __future__ import annotations

import logging

from sqlalchemy import event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from infrastructure.multitenancy.context import get_current_tenant_context

logger = logging.getLogger(__name__)

_GUC_NAME = "app.current_owner_id"


def _quote_literal(value: str) -> str:
    """Escape a value for use inside a single-quoted SQL literal."""
    return value.replace("'", "''")


def register_rls_session_events(engine: Engine) -> None:
    """
    Register a `connect`/`begin` hook that issues
    `SET LOCAL app.current_owner_id = '<owner_id>'` for every new
    transaction, sourced from the current TenantContext.

    Using SET LOCAL (not SET) is essential: it scopes the GUC to the
    current transaction only, so pooled connections never leak one
    tenant's owner_id into the next request that reuses the connection.
    """

    @event.listens_for(engine, "begin")
    def _set_rls_guc(conn) -> None:  # noqa: ANN001
        ctx = get_current_tenant_context()
        owner_id = ctx.owner_id if ctx is not None else -1

        # Admins with bypass enabled would otherwise see zero rows under
        # RLS (since no single owner_id matches "all tenants"). Bypass
        # for admins must go through a dedicated superuser/BYPASSRLS
        # DB role in a future iteration; for now we deliberately keep
        # admins scoped to their own owner_id at the DB layer too, since
        # a fail-open admin bypass at the RLS layer would defeat the
        # point of adding RLS in the first place.
        literal = _quote_literal(str(owner_id))
        conn.exec_driver_sql(f"SET LOCAL {_GUC_NAME} = '{literal}'")

    logger.info("RLS session GUC hook registered on engine (%s)", _GUC_NAME)


def set_rls_owner_for_session(session: Session, owner_id: int) -> None:
    """
    Manual escape hatch for code paths that build their own Session
    without going through the TenantContext-aware engine hook (e.g.
    background jobs, scripts). Call this immediately after opening the
    session and before issuing any queries.
    """
    literal = _quote_literal(str(owner_id))
    session.execute(text(f"SET LOCAL {_GUC_NAME} = '{literal}'"))
