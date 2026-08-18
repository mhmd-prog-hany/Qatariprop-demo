"""
presentation/web/routers/monitoring.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Monitoring & observability endpoints — QatariProp Phase 4.
ADDITIVE — new router, does NOT modify any existing routers.

Endpoints:
  GET /metrics         — Prometheus metrics (internal/scrape)
  GET /admin/jobs      — Background job status
  GET /admin/queues    — Queue depth snapshot
  GET /admin/cache     — Redis cache stats
  POST /admin/rate-limits/unlock-ip      — Admin: unlock an IP
  POST /admin/rate-limits/unlock-account — Admin: unlock account
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import PlainTextResponse, JSONResponse
from pydantic import BaseModel

logger = logging.getLogger(__name__)

router = APIRouter(tags=["monitoring"])


def _require_admin(request: Request) -> None:
    """Simple admin guard using existing session auth."""
    role = request.session.get("user_role", "")
    if role not in ("admin", "ADMIN"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required")


#  Prometheus metrics endpoint 

@router.get(
    "/metrics",
    response_class=PlainTextResponse,
    summary="Prometheus metrics scrape endpoint",
    include_in_schema=False,  # Don't expose in OpenAPI docs
)
async def prometheus_metrics(request: Request):
    """
    Prometheus metrics endpoint.
    Restrict access in production via nginx/firewall — this endpoint
    is internal and should not be publicly accessible.
    """
    # Allow only internal networks in production (enforcement via proxy)
    try:
        from infrastructure.observability.metrics import generate_metrics
        metrics_data, content_type = generate_metrics()
        return PlainTextResponse(content=metrics_data.decode("utf-8"), media_type=content_type)
    except Exception as exc:
        logger.error("[Monitoring] Metrics generation error: %s", exc)
        return PlainTextResponse("# Error generating metrics\n", status_code=500)


#  Job status endpoint 

@router.get(
    "/admin/jobs",
    summary="Background job status",
    dependencies=[Depends(_require_admin)],
)
async def job_status(request: Request):
    """Return status of all registered background jobs."""
    try:
        from infrastructure.background.registry import get_job_status
        from infrastructure.background.scheduler import get_queue_depth, Queue
        jobs = get_job_status()
        queues = {
            "high_priority": get_queue_depth(Queue.HIGH_PRIORITY),
            "default":       get_queue_depth(Queue.DEFAULT),
            "low_priority":  get_queue_depth(Queue.LOW_PRIORITY),
            "retry":         get_queue_depth(Queue.RETRY),
            "dead_letter":   get_queue_depth(Queue.DEAD_LETTER),
            "notifications": get_queue_depth(Queue.NOTIFICATIONS),
            "whatsapp":      get_queue_depth(Queue.WHATSAPP),
        }
        return JSONResponse({"jobs": jobs, "queues": queues, "scheduler_running": True})
    except Exception as exc:
        logger.error("[Monitoring] Job status error: %s", exc)
        return JSONResponse({"error": str(exc)}, status_code=500)


#  Cache stats endpoint 

@router.get(
    "/admin/cache",
    summary="Redis cache statistics",
    dependencies=[Depends(_require_admin)],
)
async def cache_stats(request: Request):
    """Return Redis cache statistics."""
    try:
        from infrastructure.cache.redis_client import get_redis, ping
        r = get_redis()
        info = r.info()
        keyspace = r.info("keyspace")
        return JSONResponse({
            "redis_alive": ping(),
            "used_memory_human": info.get("used_memory_human"),
            "connected_clients": info.get("connected_clients"),
            "hit_rate": _compute_hit_rate(info),
            "evicted_keys": info.get("evicted_keys", 0),
            "keyspace": keyspace,
            "uptime_in_seconds": info.get("uptime_in_seconds"),
        })
    except Exception as exc:
        return JSONResponse({"redis_alive": False, "error": str(exc)})


def _compute_hit_rate(info: dict) -> float:
    hits   = info.get("keyspace_hits", 0)
    misses = info.get("keyspace_misses", 0)
    total  = hits + misses
    return round(hits / total, 4) if total > 0 else 0.0


#  Rate limit admin 

class UnlockIPRequest(BaseModel):
    ip: str


class UnlockAccountRequest(BaseModel):
    username: str


@router.post(
    "/admin/rate-limits/unlock-ip",
    summary="Unlock an IP address from rate limiting",
    dependencies=[Depends(_require_admin)],
)
async def admin_unlock_ip(body: UnlockIPRequest, request: Request):
    """Admin: clear all rate limit blocks for an IP address."""
    from infrastructure.rate_limiting.dependencies import unlock_ip
    from infrastructure.rate_limiting.audit import record_block_event

    unlock_ip(body.ip)
    record_block_event("admin_ip_unlock", body.ip, reason="manual admin unlock")
    return {"status": "unlocked", "ip": "[redacted]"}


@router.post(
    "/admin/rate-limits/unlock-account",
    summary="Unlock an account from rate limiting",
    dependencies=[Depends(_require_admin)],
)
async def admin_unlock_account(body: UnlockAccountRequest, request: Request):
    """Admin: clear rate limit blocks for a user account."""
    from infrastructure.rate_limiting.dependencies import unlock_account

    unlock_account(body.username)
    return {"status": "unlocked", "username": body.username}


#  Health endpoint extension 

@router.get(
    "/health/detailed",
    summary="Detailed system health check",
)
async def health_detailed():
    """
    Extended health check including Redis, scheduler, and observability.
    Returns 200 if all critical components are healthy.
    """
    components = {}
    overall_healthy = True

    # Redis
    try:
        from infrastructure.cache.redis_client import ping
        redis_ok = ping()
        components["redis"] = {"status": "ok" if redis_ok else "degraded"}
        if not redis_ok:
            overall_healthy = False
    except Exception as exc:
        components["redis"] = {"status": "error", "error": str(exc)}
        overall_healthy = False

    # Scheduler
    try:
        from infrastructure.background.scheduler import scheduler
        components["scheduler"] = {
            "status": "ok" if scheduler.running else "stopped",
            "job_count": len(scheduler.get_jobs()),
        }
    except Exception as exc:
        components["scheduler"] = {"status": "error", "error": str(exc)}

    # Sentry
    try:
        import sentry_sdk
        components["sentry"] = {"status": "ok"}
    except ImportError:
        components["sentry"] = {"status": "not_installed"}

    return JSONResponse(
        {
            "status": "healthy" if overall_healthy else "degraded",
            "components": components,
        },
        status_code=200 if overall_healthy else 503,
    )
