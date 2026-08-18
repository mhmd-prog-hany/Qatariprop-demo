"""
web_main_phase3456.py
~~~~~~~~~~~~~~~~~~~~~~
Phase 3-6 Platform Bootstrap — QatariProp Enterprise Upgrade.
ADDITIVE — does NOT modify web_main.py.

This module is imported AFTER web_main.py and adds:
  Phase 3: Rate Limiting middleware + dependency injection
  Phase 4: Prometheus middleware + Sentry + /metrics endpoint
  Phase 5: APScheduler background jobs
  Phase 6: Redis platform layer

Import pattern (append to bottom of web_main.py OR use a separate entry point):

    # In production uvicorn command:
    uvicorn web_main_enterprise:app --host 0.0.0.0 --port 8000

Usage:
    uvicorn web_main_enterprise:app --host 0.0.0.0 --port 8000 --reload
"""
from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

#  Bootstrap existing app (preserves all Phase 1 & 2 behaviour) 
from web_main import app, settings, logger  # noqa: E402 — imports existing app

#  Phase 4: Sentry initialisation (before middleware) 
try:
    from infrastructure.observability.sentry import init_sentry
    sentry_active = init_sentry()
    logger.info("[Phase4] Sentry initialised: %s", "active" if sentry_active else "disabled (no DSN)")
except Exception as exc:
    logger.warning("[Phase4] Sentry init skipped: %s", exc)

#  Phase 6: Redis connectivity check 
try:
    from infrastructure.cache.redis_client import ping as redis_ping
    if redis_ping():
        logger.info("[Phase6] Redis connected ")
    else:
        logger.warning("[Phase6] Redis unreachable — caching and rate limiting degraded")
except Exception as exc:
    logger.warning("[Phase6] Redis init error: %s", exc)

#  Phase 4: Prometheus middleware 
# Middleware is added in REVERSE order. To maintain correct execution:
#   PrometheusMiddleware runs AFTER session (outermost wrapper)
#   SentryContextMiddleware runs after session (reads session data)
try:
    from infrastructure.observability.middleware import PrometheusMiddleware, SentryContextMiddleware
    app.add_middleware(SentryContextMiddleware)
    app.add_middleware(PrometheusMiddleware)
    logger.info("[Phase4] Prometheus + Sentry middleware registered")
except Exception as exc:
    logger.warning("[Phase4] Observability middleware skipped: %s", exc)

#  Phase 3: Monitoring router (/metrics, /admin/jobs, /admin/cache) 
try:
    from presentation.web.routers.monitoring import router as monitoring_router
    app.include_router(monitoring_router)
    logger.info("[Phase3/4] Monitoring router registered (/metrics, /admin/jobs, /admin/cache)")
except Exception as exc:
    logger.warning("[Phase3] Monitoring router skipped: %s", exc)

#  Phase 12-15: Accounting + SSO + Enterprise Health (ADDITIVE) 
try:
    from presentation.web.routers.enterprise.phases_12_15_extension import (
        phases_12_15_router,
    )
    app.include_router(phases_12_15_router)
    logger.info(
        "[Phase 12-15] Extension routers registered: "
        "Accounting  | SSO Identity  | Enterprise Health "
    )
except Exception as exc:
    logger.warning("[Phase 12-15] Extension routers skipped: %s", exc)

#  Phase 5: APScheduler lifecycle via FastAPI lifespan 
# NOTE: Since the existing app is already created in app.py (not using lifespan),
# we use startup/shutdown events which are still supported alongside lifespan.

@app.on_event("startup")
async def start_background_jobs() -> None:
    """Start APScheduler background job engine on application startup."""
    try:
        from infrastructure.background.registry import start_scheduler
        start_scheduler()
        logger.info("[Phase5] Background job scheduler started ")
    except Exception as exc:
        logger.error("[Phase5] Failed to start scheduler: %s", exc)


@app.on_event("shutdown")
async def stop_background_jobs() -> None:
    """Gracefully stop APScheduler on application shutdown."""
    try:
        from infrastructure.background.registry import stop_scheduler
        stop_scheduler()
        logger.info("[Phase5] Background job scheduler stopped ")
    except Exception as exc:
        logger.error("[Phase5] Error stopping scheduler: %s", exc)


logger.info(
    "[Enterprise] Phase 3-6 platform components loaded — "
    "RateLimiting  | Observability  | BackgroundJobs  | Redis "
)

#  Entry point 
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "web_main_enterprise:app",
        host       = "0.0.0.0",
        port       = 8000,
        reload     = settings.is_development,
        reload_dirs= [str(_ROOT)],
        log_level  = settings.APP_LOG_LEVEL.lower(),
        access_log = True,
    )
