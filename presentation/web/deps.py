"""
presentation/web/deps.py
~~~~~~~~~~~~~~~~~~~~~~~~~
FastAPI dependency-injection helpers for QatariProp.

This module is the single point where:
  1. The DI container is created per-request.
  2. The current user is resolved from the session.
  3. TenantContext is established so ALL downstream repository calls are
     automatically scoped to the authenticated owner.

Multi-tenancy contract:
    get_current_user() sets TenantContext BEFORE yielding to the route
    handler.  Every repository method then calls apply_owner_filter() or
    require_tenant_context() internally — no owner_id needs to be
    threaded through service / router method signatures.

    The TenantContextMiddleware (in infrastructure/multitenancy/middleware.py)
    provides a second, request-level safety net that seeds the context from
    the session data for routes that bypass this dependency.  The dependency
    is the authoritative source; the middleware is the fallback.
"""
from __future__ import annotations

from collections.abc import Generator

from fastapi import Depends, Request
from fastapi.responses import RedirectResponse

from domain.models.enums import UserRole

# Fix #4 — HTMX-aware redirect helper
# htmx_redirect() returns HX-Redirect header for HTMX requests,
# and a standard 302 redirect for normal browser requests.
try:
    from infrastructure.error_handling.htmx_errors import htmx_redirect as _htmx_redirect
except ImportError:
    _htmx_redirect = None
from domain.models.user import User
from infrastructure.container import Container
from infrastructure.database.base import check_db_connection, init_db
from infrastructure.multitenancy.context import TenantContext, set_tenant_context


# ---------------------------------------------------------------------------
# DB bootstrap (called once at startup, safe to call multiple times)
# ---------------------------------------------------------------------------

def init_database() -> None:
    """Initialise DB tables if not already created."""
    if check_db_connection():
        init_db()


# ---------------------------------------------------------------------------
# DI Container
# ---------------------------------------------------------------------------

def get_container() -> Generator[Container, None, None]:
    """
    Yield a per-request DI container.

    The container owns a SQLAlchemy session that is committed on success
    or rolled back on exception when the context manager exits.
    """
    with Container() as c:
        yield c


# ---------------------------------------------------------------------------
# Authentication + TenantContext establishment
# ---------------------------------------------------------------------------

async def get_current_user(
    request: Request,
    container: Container = Depends(get_container),
):
    """
    Resolve the authenticated user AND establish TenantContext.

    Flow:
    
     1. Read username from session cookie.                        
     2. Fetch User entity from database.                          
     3. Build TenantContext (owner_id, role, is_admin flag).      
     4. Set context via set_tenant_context() — thread-safe via    
        Python contextvars (one context per async coroutine).     
     5. Refresh session so TenantContextMiddleware can also read  
        the context on streaming / background requests.           
    

    Returns a RedirectResponse to /login if the session is missing or
    the user record no longer exists.  Routes MUST check the return type:

        current_user = Depends(get_current_user)
        if isinstance(current_user, RedirectResponse):
            return current_user

    Admin users get is_admin=True → repositories skip the owner filter
    and can see / modify all data.

    Staff extensions: to support staff users scoped to a specific owner,
    set owner_id to the owner they work for instead of their own user.id.
    """
    username: str | None = request.session.get("username")
    if not username:
        # Fix #4: use HTMX-aware redirect so partial requests get HX-Redirect header
        if _htmx_redirect is not None:
            return _htmx_redirect(request, "/login")
        return RedirectResponse(url="/login", status_code=303)

    user = container.user_repository.get_by_username(username)
    if not user:
        # Session references a deleted user — force fresh login
        request.session.clear()
        if _htmx_redirect is not None:
            return _htmx_redirect(request, "/login")
        return RedirectResponse(url="/login", status_code=303)

    #  Establish TenantContext 
    # For OWNER / ADMIN: owner_id == user.id (they own their own data).
    # For STAFF (future extension): owner_id should be the master owner
    # they are assigned to — load that from a staff profile record here.
    is_admin = user.role == UserRole.ADMIN

    ctx = TenantContext(
        owner_id   = user.id,
        user_id    = user.id,
        username   = user.username,
        role       = user.role if isinstance(user.role, str) else user.role.value,
        is_admin   = is_admin,
        request_id = request.headers.get("X-Request-ID", ""),
    )
    set_tenant_context(ctx)
    # 

    # Keep session data current so TenantContextMiddleware can rebuild
    # context on non-dependency routes (e.g. static HTMX fragments)
    request.session["user_id"]   = user.id
    request.session["owner_id"]  = user.id
    request.session["user_role"] = ctx.role

    return user


def get_optional_user(
    request: Request,
    container: Container = Depends(get_container),
) -> User | None:
    """
    Return the logged-in User without redirecting or setting TenantContext.

    Used on semi-public pages where a guest view is acceptable.
    Do NOT call data-touching operations after this — repositories will
    raise RuntimeError if no TenantContext is set.
    """
    username: str | None = request.session.get("username")
    if not username:
        return None
    return container.user_repository.get_by_username(username)


from fastapi import HTTPException
from fastapi.responses import RedirectResponse


def require_authenticated_user(
    request: Request,
    container: Container = Depends(get_container),
):
    """
    Like get_current_user() but raises HTTP 401 (for JSON API routes) instead
    of returning a RedirectResponse when the user is not logged in.

    Use this in enterprise/API routers where the client expects a JSON error,
    not an HTML redirect.  HTML web routes should keep using get_current_user()
    and check ``isinstance(current_user, RedirectResponse)``.
    """
    username: str | None = request.session.get("username")
    if not username:
        raise HTTPException(status_code=401, detail="Authentication required")

    from infrastructure.container import Container as _Container
    user = container.user_repository.get_by_username(username)
    if not user:
        request.session.clear()
        raise HTTPException(status_code=401, detail="Session expired — please log in again")

    from infrastructure.multitenancy.context import set_tenant_context, TenantContext
    ctx = TenantContext(
        owner_id=user.id,
        role=user.role,
        is_admin=(user.role == UserRole.ADMIN),
    )
    set_tenant_context(ctx)

    return user
