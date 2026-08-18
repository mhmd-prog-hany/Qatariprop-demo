"""
infrastructure/observability/middleware.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Prometheus + Sentry instrumentation middleware for FastAPI — Phase 4.
ADDITIVE — does NOT modify any existing middleware.

Instruments every HTTP request with:
  - Duration histogram (P50/P95/P99 derivable in Grafana)
  - Request counter by method/path/status
  - In-progress gauge
  - Sentry user/tenant context injection
"""
from __future__ import annotations

import logging
import time
from typing import Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Match

logger = logging.getLogger(__name__)

# Paths to skip instrumentation (health, static)
_SKIP_PATHS = frozenset({"/health", "/static", "/favicon.ico", "/metrics"})

# Max path cardinality — collapse unknown paths to avoid label explosion
_MAX_PATH_LABELS = 200
_seen_paths: set[str] = set()


def _normalise_path(request: Request) -> str:
    """
    Return a low-cardinality route template string.
    E.g. /api/v1/properties/123 → /api/v1/properties/{id}
    Falls back to raw path if route not matched.
    """
    for route in request.app.routes:
        match, _ = route.matches(request.scope)
        if match == Match.FULL:
            return route.path
    path = request.url.path
    if path not in _seen_paths:
        if len(_seen_paths) < _MAX_PATH_LABELS:
            _seen_paths.add(path)
        else:
            return "/other"
    return path


class PrometheusMiddleware(BaseHTTPMiddleware):
    """
    Instrument all FastAPI requests with Prometheus metrics.
    Add to app in web_main.py AFTER SessionMiddleware.
    """

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        path = request.url.path

        # Skip instrumentation for lightweight paths
        if any(path.startswith(skip) for skip in _SKIP_PATHS):
            return await call_next(request)

        route = _normalise_path(request)
        method = request.method

        try:
            from infrastructure.observability.metrics import (
                HTTP_IN_PROGRESS,
                HTTP_LATENCY,
                HTTP_REQUESTS,
                HTTP_ERRORS,
            )
            HTTP_IN_PROGRESS.labels(method=method, endpoint=route).inc()
        except Exception:
            return await call_next(request)

        start = time.monotonic()
        status_code = 500

        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        except Exception:
            status_code = 500
            # Let Sentry capture it via its own middleware
            raise
        finally:
            elapsed = time.monotonic() - start
            status_str = str(status_code)

            HTTP_IN_PROGRESS.labels(method=method, endpoint=route).dec()
            HTTP_REQUESTS.labels(method=method, endpoint=route, status=status_str).inc()
            HTTP_LATENCY.labels(method=method, endpoint=route).observe(elapsed)

            if status_code >= 400:
                HTTP_ERRORS.labels(method=method, endpoint=route, status=status_str).inc()


class SentryContextMiddleware(BaseHTTPMiddleware):
    """
    Inject user + tenant context into Sentry scope for each request.
    Must run AFTER SessionMiddleware so request.session is available.
    """

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        try:
            from infrastructure.observability.sentry import set_user_context, set_tenant_context, clear_context

            session = getattr(request, "session", {})
            username = session.get("username")
            user_role = session.get("user_role", "unknown")
            owner_id = session.get("owner_id")

            if username:
                set_user_context(
                    user_id=session.get("user_id", 0),
                    username=username,
                    role=user_role,
                )
            if owner_id:
                set_tenant_context(owner_id=owner_id)

            response = await call_next(request)
            return response
        except Exception:
            return await call_next(request)
        finally:
            try:
                from infrastructure.observability.sentry import clear_context
                clear_context()
            except Exception:
                pass
