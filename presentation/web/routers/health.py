"""
presentation/web/routers/health.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Health check endpoint for Docker/load balancer probes.
"""
from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from infrastructure.database.base import check_db_connection
from infrastructure.config.settings import get_settings

router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check() -> JSONResponse:
    """
    Health check endpoint.
    Returns 200 if the application is healthy, 503 otherwise.
    """
    settings = get_settings()
    db_ok = check_db_connection()

    status = "healthy" if db_ok else "degraded"
    code   = 200 if db_ok else 503

    return JSONResponse(
        status_code=code,
        content={
            "status":  status,
            "version": settings.APP_VERSION,
            "env":     settings.APP_ENV,
            "db":      "connected" if db_ok else "unreachable",
        },
    )
