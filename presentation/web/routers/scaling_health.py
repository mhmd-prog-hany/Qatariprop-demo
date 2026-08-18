"""
presentation/web/routers/scaling_health.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 7 — Horizontal Scaling Health & Readiness Endpoints.
ADDITIVE — registers at /scaling/* prefix. Does NOT touch existing /health.
"""
from __future__ import annotations

import time
from fastapi import APIRouter

router = APIRouter(prefix="/scaling", tags=["Phase7-Scaling"])


@router.get("/health", summary="Scaling readiness probe")
async def scaling_health():
    """
    Comprehensive readiness probe for horizontal scaling.
    Validates: Redis connectivity, stateless runtime, tenant isolation.
    """
    from infrastructure.scaling.stateless_validator import (
        validate_stateless_runtime, validate_tenant_isolation
    )
    from infrastructure.cache.redis_cluster import redis_health_check

    t0 = time.monotonic()
    runtime = validate_stateless_runtime()
    redis = redis_health_check()
    isolation = validate_tenant_isolation(owner_id=1)

    duration_ms = round((time.monotonic() - t0) * 1000, 2)
    overall = "ready" if (runtime.scaling_ready and isolation["isolation_verified"]) else "degraded"

    return {
        "status": overall,
        "duration_ms": duration_ms,
        "instance": runtime.instance_id,
        "scaling_ready": runtime.scaling_ready,
        "redis": redis,
        "tenant_isolation": isolation,
        "local_state_risk": runtime.local_state_risk,
        "warnings": runtime.local_state_warnings,
    }


@router.get("/instance", summary="Instance identity")
async def instance_info():
    """Returns the identity of this specific application instance."""
    from infrastructure.scaling.stateless_validator import get_instance_id
    import socket, os
    return {
        "instance_id": get_instance_id(),
        "hostname": socket.gethostname(),
        "pid": os.getpid(),
    }


@router.get("/redis", summary="Redis cluster status")
async def redis_status():
    """Detailed Redis health including cluster topology."""
    from infrastructure.cache.redis_cluster import redis_health_check
    return redis_health_check()
