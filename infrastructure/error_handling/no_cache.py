"""
infrastructure/error_handling/no_cache.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Prevents the browser (and any intermediary cache) from storing
authenticated, per-user HTML pages.

Bug this fixes
---------------
None of the routers set Cache-Control on their HTMLResponse pages.
Without it, browsers are free to serve a page straight from disk
cache / the back-forward cache (bfcache) instead of asking the
server for a fresh copy.

In practice this means: log in as "admin", browse around, log out,
then log in as "owner_khalid" or "tenant_ahmed" in the *same tab* —
the browser can silently reuse the previously cached /dashboard (or
any other) HTML that still shows the admin's data/role, even though
the server-side session and TenantContext are perfectly correct for
the new user. It looks exactly like "every login takes me to the
admin role", but the server was never wrong — the browser just
never re-asked it.

Fix: stamp every non-static response with headers that forbid any
caching, so the browser always re-fetches the page (and therefore
always reflects the currently logged-in user's real role).
"""
from __future__ import annotations

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

# Paths that are safe (and desirable) to let the browser cache normally.
_CACHEABLE_PREFIXES: tuple[str, ...] = (
    "/static",
    "/app/assets",
)


class NoCacheMiddleware(BaseHTTPMiddleware):
    """Adds no-store cache headers to every dynamic (non-static) response."""

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        response = await call_next(request)

        path = request.url.path
        if any(path.startswith(p) for p in _CACHEABLE_PREFIXES):
            return response

        # Belt-and-suspenders set of headers covering HTTP/1.0, HTTP/1.1,
        # and the browser back-forward cache (bfcache).
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
        return response
