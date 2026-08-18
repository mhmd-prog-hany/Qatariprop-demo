"""
infrastructure/database/base.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
SQLAlchemy 2.0 — PostgreSQL engine, session factory, and declarative Base.

PostgreSQL ONLY. No SQLite fallback. No conditionals.
Enterprise connection pool tuned for concurrent multi-tenant workloads.
"""
from __future__ import annotations

import logging
from collections.abc import Generator
from contextlib import contextmanager

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import QueuePool

from infrastructure.config.settings import get_settings

logger = logging.getLogger(__name__)
_settings = get_settings()

# ---------------------------------------------------------------------------
# Validate we're pointing at PostgreSQL
# ---------------------------------------------------------------------------
_url = _settings.DATABASE_URL
if not ("postgresql" in _url or "postgres" in _url):
    raise RuntimeError(
        f"QatariProp requires PostgreSQL. Got DATABASE_URL={_url!r}. "
        "Update your .env file."
    )

# ---------------------------------------------------------------------------
# PostgreSQL Engine — production-grade pool settings
# ---------------------------------------------------------------------------
engine = create_engine(
    _url,
    echo=_settings.DATABASE_ECHO,
    # Connection pool
    poolclass=QueuePool,
    pool_size=_settings.DATABASE_POOL_SIZE,        # resident connections
    max_overflow=_settings.DATABASE_MAX_OVERFLOW,   # burst connections
    pool_pre_ping=_settings.DATABASE_POOL_PRE_PING, # health-check before use
    pool_recycle=_settings.DATABASE_POOL_RECYCLE,   # recycle stale connections
    # PG connection args
    # NOTE: do NOT pass "options" with `-c statement_timeout=...` here.
    # Neon's pooled endpoint (PgBouncer, "-pooler" in the host) rejects any
    # startup-packet "options" parameter with:
    #   "unsupported startup parameter in options: statement_timeout"
    # See https://neon.tech/docs/connect/connection-errors#unsupported-startup-parameter
    # Instead we set these session GUCs right after each physical connection
    # is established (see the "connect" event listener below), which works
    # fine through the pooler.
    connect_args={
        "connect_timeout": 10,
        "application_name": f"QatariProp/{_settings.APP_VERSION}",
    },
)


@event.listens_for(engine, "connect")
def _set_session_timeouts(dbapi_connection, connection_record):
    """Apply statement/lock/idle timeouts per physical connection.

    Done via SET (not startup-packet options) so it's compatible with
    Neon's PgBouncer pooler.
    """
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute(f"SET statement_timeout = {_settings.DATABASE_STATEMENT_TIMEOUT_MS}")
        cursor.execute("SET lock_timeout = 10000")
        cursor.execute("SET idle_in_transaction_session_timeout = 60000")
    finally:
        cursor.close()

# ---------------------------------------------------------------------------
# Row-Level Security: bind TenantContext -> Postgres session GUC.
# See infrastructure/multitenancy/rls.py + migration 0012_postgresql_rls.
# Every transaction opened on this engine gets `SET LOCAL
# app.current_owner_id` from the current TenantContext, so RLS policies
# enforce tenant isolation at the database layer, not just in app code.
# ---------------------------------------------------------------------------
from infrastructure.multitenancy.rls import register_rls_session_events  # noqa: E402

register_rls_session_events(engine)

# ---------------------------------------------------------------------------
# Session Factory
# ---------------------------------------------------------------------------
SessionFactory = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
)


@contextmanager
def get_session() -> Generator[Session, None, None]:
    """
    Transactional session context manager.

    Commits on success, rolls back on any exception, always closes.

    Usage:
        with get_session() as session:
            repo = SQLAlchemyPropertyRepository(session)
    """
    session = SessionFactory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


# ---------------------------------------------------------------------------
# Declarative Base
# ---------------------------------------------------------------------------
class Base(DeclarativeBase):
    """Base class for all ORM models."""


# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------
def init_db() -> None:
    """Create all tables from ORM models. Use Alembic in production."""
    from infrastructure.database.models import (  # noqa: F401
        contract_model, maintenance_model, payment_model,
        property_model, tenant_model, user_model,
    )
    logger.info("Creating PostgreSQL tables…")
    Base.metadata.create_all(bind=engine)
    logger.info("Tables ready")


def drop_db() -> None:
    """  Destructive — drops all tables. Testing only."""
    logger.warning("Dropping ALL tables — this is IRREVERSIBLE")
    Base.metadata.drop_all(bind=engine)


def check_db_connection() -> bool:
    """Probe PostgreSQL connectivity."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception as exc:
        logger.error("PostgreSQL connection failed: %s", exc)
        return False


def get_db_info() -> dict:
    """Return safe-to-log connection metadata."""
    pool = engine.pool
    return {
        "dialect":      "postgresql",
        "pool_size":    _settings.DATABASE_POOL_SIZE,
        "max_overflow": _settings.DATABASE_MAX_OVERFLOW,
        "checked_in":   pool.checkedin(),
        "checked_out":  pool.checkedout(),
        "overflow":     pool.overflow(),
    }
