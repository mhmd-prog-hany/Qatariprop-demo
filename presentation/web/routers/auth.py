"""
presentation/web/routers/auth.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Login / logout / register routes.
"""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from application.dto import UserRegisterDTO
from domain.exceptions import AuthenticationError, InvalidCredentialsError, UserAlreadyExistsError
from domain.models.enums import UserRole
from infrastructure.container import Container
from infrastructure.security.saas_security import csrf_token_for
from presentation.web.deps import get_container

TEMPLATES = Jinja2Templates(directory=str(Path(__file__).parent.parent / "templates"))
TEMPLATES.env.globals["csrf_token_for"] = csrf_token_for

router = APIRouter(tags=["auth"])


@router.get("/", response_class=HTMLResponse)
async def root(request: Request):
    if request.session.get("username"):
        return RedirectResponse(url="/dashboard")
    return RedirectResponse(url="/login")


@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    if request.session.get("username"):
        return RedirectResponse(url="/dashboard")
    return TEMPLATES.TemplateResponse(request, "auth/login.html", {"error": None})


@router.post("/login")
async def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    container: Container = Depends(get_container),
):
    try:
        user, _token = container.auth_service.login(username=username, password=password)
        request.session["username"] = user.username
        request.session["user_role"] = user.role.value
        return RedirectResponse(url="/dashboard", status_code=303)
    except (AuthenticationError, InvalidCredentialsError):
        return TEMPLATES.TemplateResponse(request, "auth/login.html", {"error": "اسم المستخدم أو كلمة المرور غير صحيحة"}, status_code=401)
    except Exception as e:
        return TEMPLATES.TemplateResponse(request, "auth/login.html", {"error": f"حدث خطأ غير متوقع: {e}"}, status_code=500)


@router.get("/register", response_class=HTMLResponse)
async def register_page(request: Request):
    if request.session.get("username"):
        return RedirectResponse(url="/dashboard")
    return TEMPLATES.TemplateResponse(request, "auth/register.html", {"error": None})


@router.post("/register")
async def register(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    confirm_password: str = Form(...),
    full_name: str = Form(default=""),
    first_name: str = Form(default=""),
    last_name: str = Form(default=""),
    email: str = Form(...),
    phone: str = Form(default=""),
    container: Container = Depends(get_container),
):
    # Support both the current split-name form and older clients that submit
    # one full_name field.
    full_name = full_name.strip() or " ".join(
        part for part in (first_name.strip(), last_name.strip()) if part
    )

    # Basic validation
    if not full_name:
        return TEMPLATES.TemplateResponse(request, "auth/register.html", {"error": "الاسم مطلوب"}, status_code=400)
    if password != confirm_password:
        return TEMPLATES.TemplateResponse(request, "auth/register.html", {"error": "كلمتا المرور غير متطابقتين"}, status_code=400)
    if len(password) < 8:
        return TEMPLATES.TemplateResponse(request, "auth/register.html", {"error": "كلمة المرور يجب أن تكون 8 أحرف على الأقل"}, status_code=400)
    if not phone or len(phone.strip()) < 8:
        return TEMPLATES.TemplateResponse(request, "auth/register.html", {"error": "رقم الهاتف مطلوب ويجب أن يكون 8 أرقام على الأقل"}, status_code=400)

    try:
        # Only the very first registered user gets ADMIN role.
        # Every subsequent registration gets STAFF and must be promoted by an admin.
        existing_user_count = container.user_repository.count_all()
        assigned_role = UserRole.ADMIN if existing_user_count == 0 else UserRole.STAFF

        dto = UserRegisterDTO(
            username=username,
            email=email,
            password=password,
            full_name=full_name,
            role=assigned_role,
            phone=phone.strip(),
        )
        user = container.auth_service.register(dto)
        # Auto-login after register
        request.session["username"] = user.username
        request.session["user_role"] = user.role.value

        # Fix #5: Send welcome / verification email (best-effort — never block login)
        try:
            from infrastructure.notifications.email_service import get_email_service
            import secrets as _secrets
            _email_svc = get_email_service()
            _token = _secrets.token_urlsafe(32)
            # Store token in session for simple verification flow
            request.session["email_verify_token"] = _token
            await _email_svc.send_verification_email(
                to=user.email,
                username=user.full_name or user.username,
                token=_token,
            )
        except Exception as _email_exc:
            import logging as _log
            _log.getLogger(__name__).warning("[Email] Verification email failed: %s", _email_exc)

        return RedirectResponse(url="/dashboard", status_code=303)
    except UserAlreadyExistsError:
        return TEMPLATES.TemplateResponse(request, "auth/register.html", {"error": "اسم المستخدم أو البريد الإلكتروني مستخدم بالفعل"}, status_code=400)
    except Exception as e:
        return TEMPLATES.TemplateResponse(request, "auth/register.html", {"error": f"فشل التسجيل: {e}"}, status_code=500)


@router.get("/logout")
async def logout(request: Request):
    request.session.clear()
    return RedirectResponse(url="/login", status_code=303)


#  Fix #5: Password Reset (Forgot Password) 

@router.get("/forgot-password")
async def forgot_password_page(request: Request):
    return TEMPLATES.TemplateResponse(request, "auth/forgot_password.html", {})


@router.post("/forgot-password")
async def forgot_password_submit(
    request: Request,
    email: str = Form(...),
    container: Container = Depends(get_container),
):
    """
    Send password-reset email. Always returns success message to prevent
    email enumeration attacks (don't reveal if email exists).
    """
    try:
        from infrastructure.notifications.email_service import get_email_service
        import secrets as _secrets

        # Look up user by email — best-effort, no error if not found
        user = None
        try:
            user = container.user_repository.get_by_email(email.strip())
        except Exception:
            pass

        if user:
            token = _secrets.token_urlsafe(32)
            # Store token in a simple way — in production use a DB token table
            request.session[f"reset_token_{token}"] = user.username
            email_svc = get_email_service()
            await email_svc.send_password_reset_email(
                to=user.email,
                username=user.full_name or user.username,
                token=token,
            )
    except Exception as exc:
        import logging as _log
        _log.getLogger(__name__).warning("[Email] Password reset email failed: %s", exc)

    # Always show success — never reveal if email exists
    return TEMPLATES.TemplateResponse(request, "auth/forgot_password.html", {
        "success": "إذا كان البريد الإلكتروني مسجلاً، ستصلك رسالة لإعادة تعيين كلمة المرور."
    })


#  Fix #5: Email Verification 

@router.get("/verify-email")
async def verify_email(
    request: Request,
    token: str = "",
):
    """Verify email address via token link."""
    stored = request.session.get("email_verify_token", "")
    if token and stored and token == stored:
        request.session.pop("email_verify_token", None)
        request.session["email_verified"] = True
        return TEMPLATES.TemplateResponse(request, "auth/email_verified.html", {
            "success": True,
            "message": "تم تأكيد بريدك الإلكتروني بنجاح! ",
        })
    return TEMPLATES.TemplateResponse(request, "auth/email_verified.html", {
        "success": False,
        "message": "الرابط غير صالح أو منتهي الصلاحية. يرجى طلب رابط تأكيد جديد.",
    }, status_code=400)
