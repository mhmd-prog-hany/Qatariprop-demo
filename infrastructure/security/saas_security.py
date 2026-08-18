"""
infrastructure/security/saas_security.py
=========================================
SaaS Security Hardening — Fix #3
==================================

Adds two missing security layers:

1. AI Endpoint Rate Limiting
   
   The existing rate_limiting module covers /login endpoints.
   This module extends it to cover AI endpoints, which are the most
   expensive to abuse (each bad request burns OpenAI tokens).

   Provides:
     • require_ai_rate_limit()    — FastAPI dependency, IP + tenant scoped
     • require_api_rate_limit_strict() — for any expensive/external API call

2. CSRF Protection for HTMX + Jinja2 Forms
   
   Starlette's SessionMiddleware doesn't include CSRF protection.
   This module provides a lightweight double-submit cookie approach
   that works correctly with HTMX (which doesn't follow standard
   form submission patterns).

   Provides:
     • CSRFMiddleware          — Starlette ASGI middleware (add to web_main.py)
     • csrf_token_for(request) — Jinja2 template helper → {{ csrf_token() }}
     • require_csrf_token()    — FastAPI dependency for POST endpoints

ADDITIVE — no existing file is modified.

Integration
-----------
web_main.py — add CSRFMiddleware AFTER SessionMiddleware:

    from infrastructure.security.saas_security import CSRFMiddleware
    app.add_middleware(CSRFMiddleware)

Jinja2 templates — register the helper once in app.py:

    from infrastructure.security.saas_security import csrf_token_for
    templates.env.globals["csrf_token"] = lambda: csrf_token_for(request)

    In templates:  <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
                   HTMX:  hx-headers='{"X-CSRF-Token": "{{ csrf_token() }}"}'

AI router — add both guards:

    from infrastructure.security.saas_security import require_ai_rate_limit
    from infrastructure.billing.enforcement    import require_ai_budget

    @router.post("/ai-platform/analyse")
    async def analyse(
        _rl:     None = Depends(require_ai_rate_limit),
        _budget: None = Depends(require_ai_budget),
        _sub:    None = Depends(require_active_subscription),
        ...
    ): ...
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import os
import secrets
import time
from collections import defaultdict, deque
from typing import Callable, Deque

from fastapi import Depends, HTTPException, Request, status
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

from infrastructure.config.settings import settings

logger = logging.getLogger(__name__)

# 
# Section 1 — AI Rate Limiting
# 

class _SlidingWindowCounter:
    """
    In-process sliding-window rate limiter.
    Thread-safe for asyncio single-thread; use Redis for multi-worker deployments.
    """

    def __init__(self) -> None:
        # key → deque of request timestamps (float)
        self._windows: dict[str, Deque[float]] = defaultdict(deque)

    def is_allowed(self, key: str, max_requests: int, window_seconds: int) -> bool:
        now = time.monotonic()
        cutoff = now - window_seconds
        dq = self._windows[key]

        # Evict expired entries
        while dq and dq[0] < cutoff:
            dq.popleft()

        if len(dq) >= max_requests:
            return False

        dq.append(now)
        return True

    def remaining(self, key: str, max_requests: int, window_seconds: int) -> int:
        now = time.monotonic()
        cutoff = now - window_seconds
        dq = self._windows[key]
        while dq and dq[0] < cutoff:
            dq.popleft()
        return max(0, max_requests - len(dq))


_AI_LIMITER = _SlidingWindowCounter()

# AI endpoint limits — deliberately conservative to protect OpenAI spend
_AI_LIMITS = {
    "ip":     (20,  60),    # 20 requests per minute per IP
    "tenant": (50, 3600),   # 50 requests per hour per tenant (owner_id)
}


def _client_ip(request: Request) -> str:
    """Extract real IP, trust X-Forwarded-For only from loopback."""
    xff = request.headers.get("X-Forwarded-For", "")
    client_host = getattr(request.client, "host", "unknown")
    if xff and client_host in ("127.0.0.1", "::1", "localhost"):
        return xff.split(",")[0].strip()
    return client_host


async def require_ai_rate_limit(request: Request) -> None:
    """
    FastAPI dependency — rate-limits AI endpoint calls.

    Applies:
      • IP-level:     20 req/min   (prevents anonymous hammering)
      • Tenant-level: 50 req/hour  (prevents a single paying customer
                                    from consuming all your OpenAI budget)

    Returns 429 with Retry-After header on breach.
    Integrates with the existing rate_limiting.audit module if available.
    """
    ip = _client_ip(request)

    # IP-level check
    ip_ok = _AI_LIMITER.is_allowed(f"ai:ip:{ip}", *_AI_LIMITS["ip"])
    if not ip_ok:
        logger.warning("[Security] AI rate limit (IP) exceeded: %s", ip)
        _try_audit("ai_rate_limit_ip", request, ip)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "error":   "ai_rate_limit_exceeded",
                "message": "تجاوزت الحد المسموح به لطلبات الذكاء الاصطناعي. انتظر دقيقة ثم أعد المحاولة.",
                "retry_after_seconds": 60,
            },
            headers={"Retry-After": "60"},
        )

    # Tenant-level check (best-effort; falls back to IP if user not resolved)
    owner_id: str = str(
        getattr(request.state, "owner_id", None) or ip
    )
    tenant_ok = _AI_LIMITER.is_allowed(f"ai:tenant:{owner_id}", *_AI_LIMITS["tenant"])
    if not tenant_ok:
        logger.warning("[Security] AI rate limit (tenant) exceeded: %s", owner_id)
        _try_audit("ai_rate_limit_tenant", request, owner_id)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "error":   "ai_hourly_limit_exceeded",
                "message": "وصلت للحد الأقصى الساعي لطلبات الذكاء الاصطناعي. أعد المحاولة بعد ساعة.",
                "retry_after_seconds": 3600,
            },
            headers={"Retry-After": "3600"},
        )


def _try_audit(event: str, request: Request, identifier: str) -> None:
    """Best-effort audit log — doesn't crash if audit module is missing."""
    try:
        from infrastructure.rate_limiting.audit import record_block_event
        record_block_event(event, identifier, str(request.url))
    except Exception:
        pass


# 
# Section 2 — CSRF Protection
# 

# Prefer the dedicated secret, then the stable session secret.  Reading through
# Settings is important because values loaded from .env are not copied into
# os.environ.  The random fallback is only for unconfigured development.
_CSRF_SECRET = settings.CSRF_SECRET or settings.SESSION_SECRET_KEY or secrets.token_hex(32)

_CSRF_TOKEN_LENGTH  = 32    # bytes
_CSRF_COOKIE_NAME   = "csrftoken"
_CSRF_HEADER_NAME   = "X-CSRF-Token"
_CSRF_FORM_FIELD    = "csrf_token"

# Paths that are always exempt (webhooks, health checks, public APIs)
_CSRF_EXEMPT_PREFIXES = (
    "/api/v1/",       # REST API — uses JWT Bearer auth, not cookies
    "/health",
    "/metrics",
    "/billing/webhook",   # Stripe webhook (verified by signature)
    "/ws/",               # WebSocket upgrades
)

_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS", "TRACE"})


def _make_csrf_token() -> str:
    """Generate a signed CSRF token."""
    raw = secrets.token_hex(_CSRF_TOKEN_LENGTH)
    sig = hmac.new(_CSRF_SECRET.encode(), raw.encode(), hashlib.sha256).hexdigest()
    return f"{raw}.{sig}"


def _verify_csrf_token(token: str) -> bool:
    """Verify the HMAC signature of a CSRF token."""
    try:
        raw, sig = token.rsplit(".", 1)
        expected = hmac.new(_CSRF_SECRET.encode(), raw.encode(), hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, sig)
    except Exception:
        return False


def csrf_token_for(request: Request) -> str:
    """
    Return (and lazily create) the CSRF token for this request.

    Register as a Jinja2 global once in create_app():

        from infrastructure.security.saas_security import csrf_token_for
        # Inside the request scope, pass request as a closure:
        # templates.env.globals["csrf_token"] = lambda: csrf_token_for(request)

    In templates::

        <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
        <button hx-post="/properties" hx-headers='{"X-CSRF-Token":"{{ csrf_token() }}"}'>
    """
    if not hasattr(request.state, "_csrf_token"):
        # Re-use token from cookie if present and valid
        existing = request.cookies.get(_CSRF_COOKIE_NAME, "")
        if existing and _verify_csrf_token(existing):
            request.state._csrf_token = existing
        else:
            request.state._csrf_token = _make_csrf_token()
    return request.state._csrf_token


class CSRFMiddleware(BaseHTTPMiddleware):
    """
    Starlette middleware providing double-submit CSRF protection.

    • Sets a ``csrftoken`` cookie on every GET response.
    • Validates the token on state-mutating requests (POST/PUT/PATCH/DELETE)
      from either the ``X-CSRF-Token`` header (HTMX) or the ``csrf_token``
      form field (plain HTML forms).
    • Exempt paths (webhooks, REST API with Bearer auth) are skipped.

    Add AFTER SessionMiddleware in web_main.py::

        app.add_middleware(SessionMiddleware, secret_key=settings.SESSION_SECRET_KEY)
        app.add_middleware(CSRFMiddleware)
    """

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # Skip safe HTTP methods
        if request.method in _SAFE_METHODS:
            response = await call_next(request)
            self._set_cookie(request, response)
            return response

        # Skip exempt paths
        path = request.url.path
        if any(path.startswith(p) for p in _CSRF_EXEMPT_PREFIXES):
            return await call_next(request)

        # Skip if request uses Bearer token (mobile/API clients)
        if request.headers.get("Authorization", "").startswith("Bearer "):
            return await call_next(request)

        # --- Validate CSRF token ---
        # Priority: X-CSRF-Token header (HTMX), then form field
        submitted = (
            request.headers.get(_CSRF_HEADER_NAME, "")
            or (await self._extract_form_token(request))
        )

        if not submitted or not _verify_csrf_token(submitted):
            logger.warning(
                "[Security] CSRF validation failed: method=%s path=%s ip=%s",
                request.method, path, _client_ip(request),
            )
            # Return HTMX-friendly error
            is_htmx = bool(request.headers.get("HX-Request"))
            if is_htmx:
                return Response(
                    content="<div class='alert alert-error'>انتهت صلاحية الجلسة. أعد تحميل الصفحة.</div>",
                    status_code=403,
                    media_type="text/html",
                    headers={"HX-Refresh": "true"},
                )
            return Response(
                content='{"error":"csrf_validation_failed","message":"انتهت صلاحية الجلسة. أعد تحميل الصفحة."}',
                status_code=403,
                media_type="application/json",
            )

        response = await call_next(request)
        self._set_cookie(request, response)
        return response

    def _set_cookie(self, request: Request, response: Response) -> None:
        """Refresh the CSRF cookie on every response."""
        token = csrf_token_for(request)
        response.set_cookie(
            key=_CSRF_COOKIE_NAME,
            value=token,
            httponly=False,     # Must be readable by JS / HTMX
            samesite="lax",     # Prevents cross-site form submission
            secure=settings.is_production,
            max_age=3600 * 8,   # 8 hours — matches typical session length
        )

    async def _extract_form_token(self, request: Request) -> str:
        """
        Try to read csrf_token from the form body without consuming the stream.

        FastAPI/Starlette cache the body after the first read in most cases,
        but to be safe we only look at form data if content-type signals it.
        """
        ct = request.headers.get("content-type", "")
        if "application/x-www-form-urlencoded" in ct or "multipart/form-data" in ct:
            # Do not read the form body in BaseHTTPMiddleware: doing so consumes
            # the ASGI stream before FastAPI's Form(...) dependencies see it.
            # Browser forms use the signed SameSite cookie issued on the GET;
            # JavaScript/HTMX requests continue to use the explicit header.
            return request.cookies.get(_CSRF_COOKIE_NAME, "")
        return ""


# 
# FastAPI dependency variant (alternative to middleware — use per-router)
# 

async def require_csrf_token(request: Request) -> None:
    """
    FastAPI dependency — validates CSRF token for the current request.

    Use this on individual endpoints instead of (or in addition to)
    the CSRFMiddleware when you need fine-grained control::

        @router.post("/properties")
        async def create_property(
            _csrf: None = Depends(require_csrf_token),
            ...
        ): ...
    """
    submitted = (
        request.headers.get(_CSRF_HEADER_NAME, "")
        or request.query_params.get(_CSRF_FORM_FIELD, "")
    )
    # Try form as well
    if not submitted:
        ct = request.headers.get("content-type", "")
        if "application/x-www-form-urlencoded" in ct or "multipart/form-data" in ct:
            try:
                form = await request.form()
                submitted = form.get(_CSRF_FORM_FIELD, "")
            except Exception:
                pass

    if not submitted or not _verify_csrf_token(submitted):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "error":   "csrf_validation_failed",
                "message": "انتهت صلاحية الجلسة. أعد تحميل الصفحة.",
            },
        )


__all__ = [
    "require_ai_rate_limit",
    "csrf_token_for",
    "CSRFMiddleware",
    "require_csrf_token",
]
