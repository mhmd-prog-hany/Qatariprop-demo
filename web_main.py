"""
web_main.py
~~~~~~~~~~~~
QatariProp Web — PostgreSQL + Multi-Tenant + Document Management entry point.
Version: 4.0 (SaaS Launch Edition)

Startup sequence:
  1. Configure logging
  2. Verify PostgreSQL connectivity
  3. Initialise DB tables (idempotent via SQLAlchemy metadata.create_all)
  4. Add SessionMiddleware       — must come BEFORE all others
  5. Add TenantContextMiddleware — seeds TenantContext from session
  6. Add CSRFMiddleware          — Fix #3: CSRF protection for HTMX + forms
  7. Add HTMXErrorMiddleware     — Fix #4: HTMX-aware error responses
  8. Register all routers

Middleware execution order (LIFO — last added = outermost):
  HTMXErrorMiddleware → CSRFMiddleware → TenantContextMiddleware → SessionMiddleware → route

Usage:
    uvicorn web_main:app --host 0.0.0.0 --port ${PORT:-8000} --reload
    PORT=9000 python web_main.py
    python web_main.py
"""
from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from infrastructure.config.logging_config import setup_logging  # noqa: E402
setup_logging()

import logging
logger = logging.getLogger(__name__)

from infrastructure.config.settings import get_settings                     # noqa: E402
from infrastructure.database.base import check_db_connection, init_db       # noqa: E402

settings = get_settings()

#  PostgreSQL connectivity check 
logger.info("Connecting to PostgreSQL...")
if not check_db_connection():
    logger.error(
        "Cannot connect to PostgreSQL at %s",
        settings.DATABASE_URL[:50] + "…",
    )
    logger.error("Ensure PostgreSQL is running and DATABASE_URL is correct in .env")
    sys.exit(1)

logger.info("PostgreSQL connected ")
init_db()
logger.info("Database tables initialised ")

#  FastAPI App 
from starlette.middleware.sessions import SessionMiddleware                  # noqa: E402
from infrastructure.multitenancy.middleware import TenantContextMiddleware  # noqa: E402
from presentation.web.app import app                                        # noqa: E402

#  SaaS Security Middleware (Fix #3 + Fix #4) 
from infrastructure.security.saas_security import CSRFMiddleware            # noqa: E402
from infrastructure.error_handling.htmx_errors import HTMXErrorMiddleware  # noqa: E402
from infrastructure.error_handling.no_cache import NoCacheMiddleware        # noqa: E402

# IMPORTANT — middleware is applied in REVERSE order of add_middleware calls.
# Execution order: SessionMiddleware → TenantContextMiddleware → CSRFMiddleware → HTMXErrorMiddleware → route

# 1. SessionMiddleware — must be innermost (runs first)
app.add_middleware(
    SessionMiddleware,
    secret_key  = settings.SESSION_SECRET_KEY,
    same_site   = "lax",
    https_only  = settings.is_production,
    max_age     = settings.JWT_EXPIRE_MINUTES * 60,
)

# 2. TenantContextMiddleware — seeds TenantContext from session
app.add_middleware(TenantContextMiddleware)

# 3. CSRFMiddleware — Fix #3: validates CSRF tokens on all state-mutating requests
#    Runs after SessionMiddleware so it can read request.session if needed.
#    Exempts: /api/v1/* (Bearer auth), /billing/webhook (Stripe sig), /health, /ws/*
app.add_middleware(CSRFMiddleware)

# 4. HTMXErrorMiddleware — Fix #4: converts 401/402/403/429/5xx to HTMX-friendly responses
#    Must be outermost so it can intercept errors from all inner layers.
app.add_middleware(HTMXErrorMiddleware)

# 5. NoCacheMiddleware — Fix #6: stops browsers from caching / bfcache-ing
#    authenticated pages. Without this, switching users in the same tab
#    (logout -> login as a different role) could show a stale cached page
#    from the previous user, which looks exactly like "every login takes
#    me to the admin role" even though the server-side session is correct.
#    Must be outermost so its headers are never overwritten by inner layers.
app.add_middleware(NoCacheMiddleware)

logger.info(
    "QatariProp SaaS ready — environment=%s, debug=%s",
    settings.ENVIRONMENT, settings.DEBUG,
)
logger.info("SaaS middleware stack: NoCache → HTMXError → CSRF → TenantContext → Session")

if __name__ == "__main__":
    import os
    import uvicorn

    _port = int(os.environ.get("PORT", os.environ.get("WEB_PORT", 8000)))

    logger.info("Starting QatariProp on port %d (env PORT=%s WEB_PORT=%s)",
                _port,
                os.environ.get("PORT", "unset"),
                os.environ.get("WEB_PORT", "unset"))

    uvicorn.run(
        "web_main:app",
        host        = os.environ.get("HOST", "0.0.0.0"),
        port        = _port,
        reload      = settings.is_development,
        reload_dirs = [str(_ROOT)],
        log_level   = settings.APP_LOG_LEVEL.lower(),
        access_log  = True,
    )
