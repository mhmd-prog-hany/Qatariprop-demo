"""
infrastructure/security/jwt_auth.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
JWT token creation and verification for Flutter mobile/desktop clients.
ADDITIVE — does NOT modify the existing BcryptPasswordHasher or FileSessionStore.

SECURITY HARDENING PHASE 1:
  Uses JWT_SECRET_KEY (dedicated, purpose-bound) instead of the generic SECRET_KEY.
  JWT tokens are now cryptographically isolated from session cookies.

ملاحظة: هذا الملف مضاف فقط ولا يعدّل أي كود موجود.
"""
from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from jose import JWTError, jwt
from pydantic import BaseModel

from infrastructure.config.settings import get_settings


#  الثوابت 
_ALGORITHM = "HS256"
_ACCESS_EXPIRE_MINUTES = 60
_REFRESH_EXPIRE_DAYS = 30


#  نموذج حمولة التوكن 

class TokenPayload(BaseModel):
    sub: str       # user_id as string
    role: str      # UserRole.value
    username: str
    type: str      # "access" | "refresh"
    exp: int
    iat: int
    jti: str       # token unique id (للإلغاء المستقبلي)


#  إنشاء التوكن 

def create_access_token(user) -> str:
    """
    إنشاء JWT قصير الأمد للوصول.
    يستخدم JWT_SECRET_KEY المخصص — منفصل تماماً عن مفتاح الجلسة.
    """
    settings = get_settings()
    now = datetime.now(tz=timezone.utc)
    payload = {
        "sub":      str(user.id),
        "role":     user.role.value if hasattr(user.role, "value") else str(user.role),
        "username": user.username,
        "type":     "access",
        "iat":      int(now.timestamp()),
        "exp":      int((now + timedelta(minutes=_ACCESS_EXPIRE_MINUTES)).timestamp()),
        "jti":      secrets.token_urlsafe(16),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=_ALGORITHM)


def create_refresh_token(user) -> str:
    """إنشاء JWT طويل الأمد لتجديد الجلسة."""
    settings = get_settings()
    now = datetime.now(tz=timezone.utc)
    payload = {
        "sub":      str(user.id),
        "role":     user.role.value if hasattr(user.role, "value") else str(user.role),
        "username": user.username,
        "type":     "refresh",
        "iat":      int(now.timestamp()),
        "exp":      int((now + timedelta(days=_REFRESH_EXPIRE_DAYS)).timestamp()),
        "jti":      secrets.token_urlsafe(16),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=_ALGORITHM)


def verify_token(token: str) -> Optional[TokenPayload]:
    """
    فك تشفير والتحقق من JWT.
    يُعيد None عند أي فشل — لا يرمي استثناءات أبداً.
    """
    try:
        settings = get_settings()
        raw = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[_ALGORITHM])
        return TokenPayload(**raw)
    except (JWTError, ValueError, KeyError):
        return None


def decode_user_id(token: str) -> Optional[int]:
    """استخراج user_id من توكن تم التحقق منه."""
    payload = verify_token(token)
    if payload is None:
        return None
    try:
        return int(payload.sub)
    except (ValueError, TypeError):
        return None


#  FastAPI Dependency 

from fastapi import HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

_bearer = HTTPBearer(auto_error=False)


def get_container_from_request(request: Request):
    """استخراج الـ Container من حالة التطبيق."""
    return request.app.state.container


async def get_current_mobile_user(request: Request):
    """
    FastAPI dependency — يتحقق من Bearer token ويُعيد المستخدم الحالي.

    الاستخدام:
        @router.get("/...")
        async def endpoint(user=Depends(get_current_mobile_user)):
    """
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="مطلوب تسجيل الدخول / Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = auth_header[7:]
    payload = verify_token(token)

    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="توكن غير صالح أو منتهي الصلاحية / Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if payload.type != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="مطلوب توكن الوصول / Access token required",
        )

    container = get_container_from_request(request)
    user = container.user_repository.get_by_id(int(payload.sub))

    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="المستخدم غير موجود أو غير نشط / User not found or inactive",
        )

    return user


def require_roles(*roles: str):
    """
    Dependency للتحكم في الصلاحيات.

    الاستخدام:
        @router.get("/admin-only")
        async def endpoint(user=Depends(require_roles("admin", "staff"))):
    """
    async def _check(request: Request):
        user = await get_current_mobile_user(request)
        role_val = user.role.value if hasattr(user.role, "value") else str(user.role)
        if role_val not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="صلاحيات غير كافية / Insufficient permissions",
            )
        return user
    return _check
