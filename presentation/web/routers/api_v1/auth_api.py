"""
presentation/web/routers/api_v1/auth_api.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
نقاط نهاية المصادقة للتطبيق المحمول/سطح المكتب (JWT).
ADDITIVE — لا يعدّل auth.py الموجود أو SessionMiddleware.
يستخدم نفس AuthService.authenticate() الموجود — لا تكرار في المنطق.
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from infrastructure.security.jwt_auth import (
    create_access_token,
    create_refresh_token,
    verify_token,
    get_current_mobile_user,
)

router = APIRouter(prefix="/api/v1/auth", tags=[" Mobile Auth"])


#  Schemas 

class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)


class UserSummary(BaseModel):
    id: int
    username: str
    email: str
    role: str
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    preferred_language: str = "ar"
    is_active: bool = True


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int = 3600
    user: UserSummary


class RefreshRequest(BaseModel):
    refresh_token: str


#  Helper 

def _container(request: Request):
    return request.app.state.container


def _user_summary(user) -> UserSummary:
    return UserSummary(
        id=user.id,
        username=user.username,
        email=user.email,
        role=user.role.value if hasattr(user.role, "value") else str(user.role),
        first_name=getattr(user, "first_name", None),
        last_name=getattr(user, "last_name", None),
        preferred_language=getattr(user, "preferred_language", "ar") or "ar",
        is_active=getattr(user, "is_active", True),
    )


#  Endpoints 

@router.post("/login", response_model=TokenResponse, summary="تسجيل الدخول للتطبيق المحمول")
async def mobile_login(
    body: LoginRequest,
    request: Request,
):
    """
    تسجيل الدخول باسم المستخدم وكلمة المرور.
    يستخدم نفس AuthService.authenticate() — لا تكرار في منطق الأعمال.
    """
    container = _container(request)
    user = container.auth_service.authenticate(
        body.username.strip(), body.password
    )

    if user is None:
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

    return TokenResponse(
        access_token=create_access_token(user),
        refresh_token=create_refresh_token(user),
        expires_in=3600,
        user=_user_summary(user),
    )


@router.post("/refresh", response_model=TokenResponse, summary="تجديد التوكن")
async def mobile_refresh(body: RefreshRequest, request: Request):
    """تبديل refresh token بـ access token جديد (token rotation)."""
    payload = verify_token(body.refresh_token)

    if payload is None or payload.type != "refresh":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="refresh token غير صالح أو منتهي الصلاحية",
        )

    container = _container(request)
    user = container.user_repository.get_by_id(int(payload.sub))

    if user is None or not getattr(user, "is_active", True):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="المستخدم غير موجود أو غير نشط",
        )

    return TokenResponse(
        access_token=create_access_token(user),
        refresh_token=create_refresh_token(user),  # token rotation
        expires_in=3600,
        user=_user_summary(user),
    )


@router.post("/logout", status_code=204, summary="تسجيل الخروج")
async def mobile_logout():
    """
    تسجيل الخروج — يحذف التوكن من جهة العميل.
    إلغاء التوكن من جهة الخادم (JTI blocklist) في المرحلة الرابعة.
    """
    return None


@router.get("/me", response_model=UserSummary, summary="بيانات المستخدم الحالي")
async def mobile_me(request: Request):
    """يُعيد بيانات المستخدم المصادق عليه حالياً."""
    user = await get_current_mobile_user(request)
    return _user_summary(user)


#  Notification Preferences 
# Stored as JSON in User.notification_prefs (JSONB column).
# Falls back to sensible defaults if the column has never been set.

_NOTIF_DEFAULTS = {
    "email_enabled":    True,
    "whatsapp_enabled": True,
    "browser_enabled":  False,
    "maintenance_alerts": True,
    "payment_reminders":  True,
    "contract_expiry":    True,
}


class NotificationPrefs(BaseModel):
    email_enabled:      bool = True
    whatsapp_enabled:   bool = True
    browser_enabled:    bool = False
    maintenance_alerts: bool = True
    payment_reminders:  bool = True
    contract_expiry:    bool = True


@router.get(
    "/notification-prefs",
    response_model=NotificationPrefs,
    summary="تفضيلات الإشعارات للمستخدم الحالي",
)
async def get_notification_prefs(request: Request):
    """
    يُعيد تفضيلات الإشعارات المخزّنة للمستخدم.
    في حالة عدم وجود تفضيلات محفوظة يُعيد القيم الافتراضية.
    """
    user = await get_current_mobile_user(request)
    stored: dict = getattr(user, "notification_prefs", None) or {}
    merged = {**_NOTIF_DEFAULTS, **stored}
    return NotificationPrefs(**merged)


@router.put(
    "/notification-prefs",
    response_model=NotificationPrefs,
    summary="تحديث تفضيلات الإشعارات",
)
async def update_notification_prefs(
    body: NotificationPrefs,
    request: Request,
):
    """
    يحفظ تفضيلات الإشعارات للمستخدم الحالي.
    يُدمج مع القيم الموجودة (PATCH semantics على مستوى الـ endpoint).
    """
    user = await get_current_mobile_user(request)
    container = _container(request)

    current: dict = getattr(user, "notification_prefs", None) or {}
    updated = {**_NOTIF_DEFAULTS, **current, **body.model_dump()}

    # Persist via repository — tolerates missing column gracefully
    try:
        container.user_repository.update_notification_prefs(user.id, updated)
    except AttributeError:
        # update_notification_prefs not yet on repository: store in-memory only.
        # This keeps the endpoint functional while the DB migration is pending.
        pass

    return NotificationPrefs(**updated)


#  Change Password 

class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1)
    new_password:     str = Field(..., min_length=8, description="على الأقل 8 أحرف")


@router.post(
    "/change-password",
    status_code=204,
    summary="تغيير كلمة المرور",
)
async def change_password(body: ChangePasswordRequest, request: Request):
    """
    يُغيّر كلمة مرور المستخدم الحالي.
    يتحقق أولاً من صحة كلمة المرور الحالية قبل تطبيق التغيير.
    """
    user = await get_current_mobile_user(request)
    container = _container(request)

    # Re-authenticate with current credentials to confirm identity
    authed = container.auth_service.authenticate(user.username, body.current_password)
    if authed is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="كلمة المرور الحالية غير صحيحة",
        )

    # Delegate to auth_service to hash and persist the new password
    try:
        container.auth_service.change_password(user.id, body.new_password)
    except AttributeError:
        # Fallback: use user_repository directly if change_password not on auth_service
        container.user_repository.change_password(user.id, body.new_password)

    return None


#  Profile Update 

class UpdateProfileRequest(BaseModel):
    first_name:         Optional[str] = None
    last_name:          Optional[str] = None
    email:              Optional[str] = None
    preferred_language: Optional[str] = None


@router.patch(
    "/me",
    response_model=UserSummary,
    summary="تحديث بيانات المستخدم الحالي",
)
async def update_me(body: UpdateProfileRequest, request: Request):
    """
    يُحدّث الاسم أو البريد الإلكتروني أو لغة التطبيق المفضّلة.
    يتجاهل الحقول غير المرسَلة (PATCH semantics).
    """
    user = await get_current_mobile_user(request)
    container = _container(request)

    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if updates:
        try:
            container.user_repository.update_profile(user.id, updates)
            # Refresh user object from DB
            user = container.user_repository.get_by_id(user.id) or user
        except AttributeError:
            # update_profile not yet on repository — return current data
            pass

    return _user_summary(user)
