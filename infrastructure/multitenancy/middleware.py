"""
infrastructure/multitenancy/middleware.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Starlette middleware that seeds TenantContext for every authenticated request.

Role in the architecture:

  PRIMARY path  : presentation/web/deps.get_current_user()
                  → sets TenantContext with full User entity validation

  SECONDARY path: TenantContextMiddleware (this file)
                  → re-seeds TenantContext from session data for requests
                    that may bypass the primary dependency (e.g. HTMX
                    streaming partials, background SSE responses)

Flow per request:
    1. Middleware runs first (Starlette order).
    2. If request path is public → skip.
    3. If session has user data → build TenantContext from it.
    4. Route handler runs; if it uses get_current_user(), that dependency
       re-builds the context with fresh DB validation (overwriting step 3).
    5. After response → clear_tenant_context() guarantees no leakage
       between requests in the same uvicorn worker.

Thread / coroutine safety:
    TenantContext uses Python contextvars — one context per async
    coroutine / OS thread.  Uvicorn creates a new Task per request,
    so there is no risk of cross-request contamination.
"""
from __future__ import annotations

import logging
import uuid

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from domain.models.enums import UserRole
from infrastructure.multitenancy.context import (
    TenantContext,
    clear_tenant_context,
    set_tenant_context,
)

logger = logging.getLogger(__name__)

# Paths where we never need a tenant context
_PUBLIC_PATHS: frozenset[str] = frozenset({
    "/login",
    "/register",
    "/logout",
    "/health",
    "/static",
    "/api/docs",
    "/api/redoc",
    "/openapi.json",
})


class TenantContextMiddleware(BaseHTTPMiddleware):
    """
    Middleware that seeds TenantContext from the session on every request.

    This is a belt-and-suspenders safety net.  The primary TenantContext
    source is presentation/web/deps.get_current_user(), which performs a
    database round-trip to validate the user.

    This middleware reads the session dict (set by get_current_user on the
    previous request) to provide a fast, DB-free context for routes that
    may not use the get_current_user dependency directly.
    """

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        request_id = str(uuid.uuid4())[:8]

        #  Skip public paths 
        path = request.url.path
        if any(path.startswith(p) for p in _PUBLIC_PATHS):
            response = await call_next(request)
            response.headers["X-Request-ID"] = request_id
            return response

        #  Attempt to build context from session
        # NOTE: read from scope, not the `request.session` property.
        # SessionMiddleware may run after this middleware (depending on the
        # add_middleware order); the property asserts that SessionMiddleware
        # is installed, which would 500 every request. scope.get() degrades
        # gracefully to an empty dict when the session is not yet populated.
        session  = request.scope.get("session") or {}
        user_id  : int | None = session.get("user_id")
        owner_id : int | None = session.get("owner_id")
        username : str | None = session.get("username")
        role     : str        = session.get("user_role", UserRole.OWNER)

        if user_id and owner_id and username:
            is_admin = (role == UserRole.ADMIN)
            ctx = TenantContext(
                owner_id   = owner_id,
                user_id    = user_id,
                username   = username,
                role       = role,
                is_admin   = is_admin,
                request_id = request_id,
            )
            set_tenant_context(ctx)
            logger.debug(
                "[%s] %s %s | %s", request_id, request.method, path, ctx
            )
        else:
            logger.debug(
                "[%s] %s %s | no session data, TenantContext not set",
                request_id, request.method, path,
            )

        #  Process request 
        try:
            response = await call_next(request)
        finally:
            # ALWAYS clear — prevents context leaking to the next
            # request handled by the same uvicorn worker coroutine
            clear_tenant_context()

        response.headers["X-Request-ID"] = request_id
        return response
