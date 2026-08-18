"""
presentation/web/routers/enterprise/enterprise_health_router.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 15 — Enterprise Health & Readiness Endpoints.
ADDITIVE — does not modify existing /health router.

Adds:
  GET /enterprise/health          — Full system health summary
  GET /enterprise/health/modules  — Per-module health
  GET /enterprise/ready           — Kubernetes readiness probe
  GET /enterprise/live            — Kubernetes liveness probe
  GET /enterprise/version         — Version and phase information
"""
from __future__ import annotations

import logging
import os
import sys
from datetime import datetime, timezone

from fastapi import APIRouter

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/enterprise",
    tags=["Phase 15 — Enterprise Health"],
)

_START_TIME = datetime.now(tz=timezone.utc)


@router.get("/health")
async def enterprise_health():
    """Full enterprise health summary."""
    checks = {}

    # Database
    try:
        from infrastructure.database.base import check_db_connection
        checks["database"] = {"status": "ok" if check_db_connection() else "error"}
    except Exception as exc:
        checks["database"] = {"status": "error", "error": str(exc)}

    # Redis
    try:
        import redis
        r = redis.from_url(os.environ.get("REDIS_URL", "redis://localhost:6379/0"))
        r.ping()
        checks["redis"] = {"status": "ok"}
    except Exception as exc:
        checks["redis"] = {"status": "error", "error": str(exc)}

    # Accounting Bridge
    try:
        from integrations.accounting.core_adapter.event_bridge import get_accounting_bridge
        bridge = get_accounting_bridge()
        stats  = bridge.get_stats()
        checks["accounting_bridge"] = {
            "status":    "ok",
            "processed": stats.get("processed", 0),
            "failed":    stats.get("failed", 0),
        }
    except Exception as exc:
        checks["accounting_bridge"] = {"status": "error", "error": str(exc)}

    # SSO Bridge
    try:
        from identity.session_bridge.bridge import get_sso_bridge
        bridge = get_sso_bridge()
        status = bridge.get_bridge_status()
        checks["sso_bridge"] = {
            "status":    "ok",
            "providers": status.get("providers_registered", 0),
            "sessions":  status.get("active_sessions", 0),
        }
    except Exception as exc:
        checks["sso_bridge"] = {"status": "error", "error": str(exc)}

    # Gulf Ledger
    try:
        from decimal import Decimal
        from integrations.accounting.gulf_ledger import GulfVATEngine, GCCCountry, GCCCurrency
        engine = GulfVATEngine(GCCCountry.QATAR)
        # Exercise the engine with a real calculation instead of just
        # constructing it — construction alone can't fail even if the
        # calculation logic is broken, so it was reporting "ok" unconditionally.
        result = engine.calculate_simple(Decimal("100"), GCCCurrency.QAR)
        if result is None or result.vat_rate is None:
            raise RuntimeError("VAT calculation returned an invalid result")
        checks["gulf_ledger"] = {"status": "ok", "vat_engine": "ready"}
    except Exception as exc:
        checks["gulf_ledger"] = {"status": "error", "error": str(exc)}

    overall = "ok" if all(c.get("status") == "ok" for c in checks.values()) else "degraded"
    uptime_seconds = int((datetime.now(tz=timezone.utc) - _START_TIME).total_seconds())

    return {
        "status":       overall,
        "timestamp":    datetime.now(tz=timezone.utc).isoformat(),
        "uptime_sec":   uptime_seconds,
        "checks":       checks,
        "python":       sys.version.split(" ")[0],
    }


@router.get("/health/modules")
async def module_health():
    """Per-module phase availability check."""
    modules = {
        "phase_12_accounting": _check_module("integrations.accounting.gulf_ledger"),
        "phase_12_quickbooks": _check_module("infrastructure.accounting.quickbooks"),
        "phase_12_xero":       _check_module("infrastructure.accounting.xero"),
        "phase_13_sso":        _check_module("identity.session_bridge.bridge"),
        "phase_13_google_sso": _check_module("identity.providers.google.provider"),
        "phase_13_azure_sso":  _check_module("identity.providers.azure_ad.provider"),
        "phase_13_oidc":       _check_module("identity.providers.oidc.provider"),
        "phase_14_mobile_ux":  _check_static_file("presentation/web/static/js/mobile_ux.js"),
    }
    return {
        "modules": modules,
        "all_ok":  all(m["available"] for m in modules.values()),
    }


@router.get("/ready")
async def readiness_probe():
    """Kubernetes readiness probe — checks if app can serve traffic."""
    try:
        from infrastructure.database.base import check_db_connection
        if not check_db_connection():
            return {"ready": False, "reason": "database_unavailable"}, 503
    except Exception as exc:
        return {"ready": False, "reason": str(exc)}, 503
    return {"ready": True}


@router.get("/live")
async def liveness_probe():
    """Kubernetes liveness probe — basic process alive check."""
    return {"alive": True, "timestamp": datetime.now(tz=timezone.utc).isoformat()}


@router.get("/version")
async def get_version():
    """System version and phase delivery information."""
    return {
        "product":       "QatariProp",
        "version":       "4.0.0",
        "tier":          "Enterprise",
        "phases_delivered": {
            "phase_1_2":  "Core property management + CLI",
            "phase_3":    "Document management + PDF",
            "phase_4":    "Rate limiting + observability",
            "phase_5":    "Background jobs + APScheduler",
            "phase_6":    "Redis platform layer",
            "phase_8":    "AI platform + valuation",
            "phase_9":    "Enterprise features (SSO, white-label, API platform)",
            "phase_10":   "Stripe billing engine",
            "phase_11":   "Smart property + IoT",
            "phase_12":   "Accounting integration layer (QB/Xero/Gulf Ledger)",
            "phase_13":   "Enterprise Identity & SSO federation",
            "phase_14":   "Mobile UX dominance layer",
            "phase_15":   "Enterprise productization (docs, pricing, legal, ops)",
        },
        "architecture":  "Clean Architecture + DDD",
        "stack":         "FastAPI + PostgreSQL + Redis + HTMX",
        "built_for":     "GCC Real Estate Market",
    }


#  Helpers 

def _check_module(module_path: str) -> dict:
    try:
        __import__(module_path)
        return {"available": True}
    except ImportError as exc:
        return {"available": False, "error": str(exc)}
    except Exception as exc:
        return {"available": True, "warning": str(exc)}


def _check_static_file(path: str) -> dict:
    exists = os.path.exists(path)
    return {"available": exists}
