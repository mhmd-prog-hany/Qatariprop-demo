"""
presentation/web/routers/auth_protected.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Rate-limit protected authentication endpoints — Phase 3.
ADDITIVE — this router SUPPLEMENTS auth.py, it does NOT replace it.

Strategy: Override specific endpoints with rate-limit-protected versions
by mounting this router AFTER auth.py with the same paths. FastAPI uses
the first match, so we PREPEND this router in app.py to intercept before
the unprotected versions.

Endpoints protected:
  POST /login              — Web login
  POST /api/v1/auth/login  — Mobile/API login (wraps api_v1/auth_api.py)

Both endpoints call into the SAME underlying auth services — zero duplication.
"""
from __future__ import annotations

import logging
from pathlib import Path

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from infrastructure.rate_limiting.dependencies import (
    require_login_rate_limit,
    require_account_login_rate_limit,
)
from infrastructure.rate_limiting.audit import record_block_event
from infrastructure.observability.metrics import AUTH_LOGIN_ATTEMPTS, AUTH_TOKEN_ISSUED
from infrastructure.security.saas_security import csrf_token_for
from infrastructure.container import Container
from presentation.web.deps import get_container

logger = logging.getLogger(__name__)

TEMPLATES = Jinja2Templates(directory=str(Path(__file__).parent.parent / "templates"))
TEMPLATES.env.globals["csrf_token_for"] = csrf_token_for

router = APIRouter(tags=["auth-protected"])


#  Web login (rate-limited version of /login) 

@router.post("/login", response_class=HTMLResponse, include_in_schema=False)
async def login_protected(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    _ip_rl: None = Depends(require_login_rate_limit),
    container: Container = Depends(get_container),
):
    """
    Rate-limit protected web login.
    After IP-level check passes, apply account-level throttle then
    delegate to the same auth service as the original login handler.
    """
    # Account-level rate limit (uses extracted username)
    await require_account_login_rate_limit(request, username=username)

    # Delegate to original auth service
    from domain.exceptions import AuthenticationError, InvalidCredentialsError

    try:
        user, _token = container.auth_service.login(username=username, password=password)
        request.session["username"] = user.username
        request.session["user_role"] = user.role.value
        request.session["user_id"] = user.id
        request.session["owner_id"] = user.id

        # Metrics
        AUTH_LOGIN_ATTEMPTS.labels(method="web", result="success").inc()

        return RedirectResponse(url="/dashboard", status_code=303)

    except (AuthenticationError, InvalidCredentialsError):
        # Record failure for rate limit tracking (metrics only — limiter tracks internally)
        AUTH_LOGIN_ATTEMPTS.labels(method="web", result="failure").inc()
        return TEMPLATES.TemplateResponse(
            request,
            "auth/login.html",
            {"error": "اسم المستخدم أو كلمة المرور غير صحيحة"},
            status_code=401,
        )
    except HTTPException:
        raise
    except Exception as e:
        return TEMPLATES.TemplateResponse(
            request,
            "auth/login.html",
            {"error": f"حدث خطأ غير متوقع: {e}"},
            status_code=500,
        )


#  API/Mobile login (rate-limited version of /api/v1/auth/login) 

class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)


@router.post(
    "/api/v1/auth/login",
    summary="تسجيل الدخول للتطبيق المحمول (محمي بحد المعدل)",
    include_in_schema=True,
    tags=[" Mobile Auth"],
)
async def api_login_protected(
    body: LoginRequest,
    request: Request,
    _ip_rl: None = Depends(require_login_rate_limit),
    container: Container = Depends(get_container),
):
    """
    Rate-limit protected mobile/API login.
    Uses the same JWT token flow as auth_api.py — additive override.
    """
    await require_account_login_rate_limit(request, username=body.username)

    from infrastructure.security.jwt_auth import create_access_token, create_refresh_token

    from domain.exceptions import AuthenticationError, InvalidCredentialsError

    try:
        user, _token = container.auth_service.login(
            username=body.username.strip(), password=body.password
        )
    except (AuthenticationError, InvalidCredentialsError):
        AUTH_LOGIN_ATTEMPTS.labels(method="api", result="failure").inc()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="اسم المستخدم أو كلمة المرور غير صحيحة",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not getattr(user, "is_active", True):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="الحساب غير نشط",
        )

    AUTH_LOGIN_ATTEMPTS.labels(method="api", result="success").inc()
    AUTH_TOKEN_ISSUED.labels(type="access").inc()
    AUTH_TOKEN_ISSUED.labels(type="refresh").inc()

    return {
        "access_token":  create_access_token(user),
        "refresh_token": create_refresh_token(user),
        "token_type":    "bearer",
        "expires_in":    3600,
        "user": {
            "id":                 user.id,
            "username":           user.username,
            "email":              user.email,
            "role":               user.role.value if hasattr(user.role, "value") else str(user.role),
            "preferred_language": getattr(user, "preferred_language", "ar") or "ar",
            "is_active":          getattr(user, "is_active", True),
        },
    }
