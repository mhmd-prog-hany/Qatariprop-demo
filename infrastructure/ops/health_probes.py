"""
infrastructure/ops/health_probes.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 9 — Production Health Probes.
Liveness, Readiness, and Startup probes compatible with
Docker HEALTHCHECK, Kubernetes probes, and load balancers.
"""
from __future__ import annotations

import logging
import time

logger = logging.getLogger(__name__)


def liveness_probe() -> dict:
    """
    Liveness probe: Is the application process alive and responsive?
    Fails only if the process is deadlocked or critically broken.
    Should NEVER fail due to external dependencies (DB, Redis).
    """
    return {
        "status": "alive",
        "timestamp": time.time(),
        "probe": "liveness",
    }


def readiness_probe() -> dict:
    """
    Readiness probe: Can this instance serve traffic?
    Checks DB and Redis connectivity. Fails if dependencies are unavailable.
    Load balancer removes the instance from rotation if this fails.
    """
    t0 = time.monotonic()
    checks = {}
    ready = True

    # Database check
    try:
        from infrastructure.database.base import check_db_connection
        db_ok = check_db_connection()
        checks["database"] = {"status": "ok" if db_ok else "fail"}
        if not db_ok:
            ready = False
    except Exception as exc:
        checks["database"] = {"status": "fail", "error": str(exc)}
        ready = False

    # Redis check
    try:
        from infrastructure.cache.redis_cluster import redis_health_check
        redis = redis_health_check()
        checks["redis"] = redis
        if redis["status"] == "unhealthy":
            # Redis unhealthy degrades but does not block readiness
            # (app can serve with degraded caching)
            checks["redis"]["note"] = "degraded — caching unavailable"
    except Exception as exc:
        checks["redis"] = {"status": "unknown", "error": str(exc)}

    duration_ms = round((time.monotonic() - t0) * 1000, 2)

    return {
        "status": "ready" if ready else "not_ready",
        "duration_ms": duration_ms,
        "timestamp": time.time(),
        "probe": "readiness",
        "checks": checks,
    }


def startup_probe() -> dict:
    """
    Startup probe: Has the application fully initialised?
    Checks: DB tables exist, migrations applied, Redis connected.
    """
    t0 = time.monotonic()
    checks = {}
    started = True

    # DB tables check
    try:
        from infrastructure.database.base import check_db_connection
        from sqlalchemy import inspect, create_engine
        from infrastructure.config.settings import get_settings
        settings = get_settings()
        engine = create_engine(settings.DATABASE_URL, pool_pre_ping=True)
        inspector = inspect(engine)
        tables = inspector.get_table_names()
        expected_tables = {"users", "properties", "tenants", "contracts", "payments"}
        missing = expected_tables - set(tables)
        checks["db_tables"] = {
            "status": "ok" if not missing else "fail",
            "table_count": len(tables),
            "missing_critical": list(missing),
        }
        if missing:
            started = False
        engine.dispose()
    except Exception as exc:
        checks["db_tables"] = {"status": "error", "error": str(exc)}
        started = False

    # Redis connectivity
    try:
        from infrastructure.cache.redis_client import ping
        redis_ok = ping()
        checks["redis"] = {"status": "ok" if redis_ok else "degraded"}
    except Exception as exc:
        checks["redis"] = {"status": "unknown", "error": str(exc)}

    # Scaling validator
    try:
        from infrastructure.scaling.stateless_validator import validate_stateless_runtime
        scaling = validate_stateless_runtime()
        checks["scaling"] = {
            "status": "ok" if scaling.scaling_ready else "degraded",
            "instance_id": scaling.instance_id,
        }
    except Exception as exc:
        checks["scaling"] = {"status": "unknown", "error": str(exc)}

    duration_ms = round((time.monotonic() - t0) * 1000, 2)

    return {
        "status": "started" if started else "starting",
        "duration_ms": duration_ms,
        "timestamp": time.time(),
        "probe": "startup",
        "checks": checks,
    }


def infrastructure_health() -> dict:
    """Full infrastructure health summary for ops dashboards."""
    return {
        "liveness": liveness_probe(),
        "readiness": readiness_probe(),
        "startup": startup_probe(),
    }
