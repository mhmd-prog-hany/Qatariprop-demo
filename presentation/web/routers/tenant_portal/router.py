"""
presentation/web/routers/tenant_portal/router.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Tenant Self-Service Portal.

Route prefix: /tenant-portal
Access controlled by session role = "tenant" or admin override.

Tenants authenticate using their registered phone/national_id + portal password.
This portal is ISOLATED from the admin/owner interface.

بوابة المستأجر الذاتية — مساحة مخصصة للمستأجرين.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from sqlalchemy import select

from domain.models.enums import (
    MaintenanceCategory,
    MaintenancePriority,
    PaymentStatus,
    UserRole,
)
from infrastructure.container import Container
from infrastructure.database.models.portal_session_model import PortalSessionORM
from infrastructure.multitenancy.context import TenantContext, set_tenant_context
from infrastructure.security.saas_security import csrf_token_for
from presentation.web.deps import get_container, get_current_user

TEMPLATES = Jinja2Templates(
    directory=str(Path(__file__).parent.parent.parent / "templates")
)
TEMPLATES.env.globals["csrf_token_for"] = csrf_token_for

router = APIRouter(prefix="/tenant-portal", tags=["tenant-portal"])


@router.get("/api/staff-overview", response_class=JSONResponse, tags=["tenant-portal-staff"])
async def api_staff_tenant_overview(
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    """Staff-facing aggregate view of tenant self-service portal activity —
    distinct from the tenant's own session-based portal above. Lets admin
    staff see who has portal accounts, outstanding balances, and upcoming
    lease expirations without logging in as the tenant."""
    if isinstance(current_user, RedirectResponse):
        return JSONResponse({"error": "unauthorized"}, status_code=401)

    date.today()
    tenants, total = container.tenant_repository.get_all(page=1, page_size=200)
    rows = []
    for t in tenants:
        contracts, _ = container.contract_repository.get_all(tenant_id=t.id, status="active", page=1, page_size=1)
        contract = contracts[0] if contracts else None
        pending, _ = container.payment_repository.get_all(tenant_id=t.id, status="pending", page=1, page_size=50)
        rows.append({
            "id": t.id,
            "full_name": getattr(t, "full_name", None) or getattr(t, "name", None),
            "phone": getattr(t, "phone", None),
            "has_portal_account": bool(getattr(t, "user_id", None)),
            "lease_end_date": contract.end_date.isoformat() if contract and contract.end_date else None,
            "pending_payments_count": len(pending),
            "pending_payments_total": float(sum(getattr(p, "amount", 0) or 0 for p in pending)),
            "last_portal_login": None,
        })

    return JSONResponse({
        "items": rows,
        "total": total,
        "active_portal_accounts": sum(1 for r in rows if r["has_portal_account"]),
    })

# 
# Portal session helpers
# 

_PORTAL_SESSION_KEY = "tenant_portal_user_id"
_PORTAL_SESSION_HOURS = 24


def _get_portal_user(request: Request, container: Container):
    """
    Resolve the tenant portal user from the session.
    Returns (User, Tenant) or redirects to login.
    """
    user_id = request.session.get(_PORTAL_SESSION_KEY)
    if not user_id:
        return None, None

    user = container.user_repository.get_by_id(int(user_id))
    if not user or user.role not in (UserRole.TENANT, UserRole.ADMIN):
        return None, None

    # Set TenantContext so repositories work (using tenant's owner_id)
    ctx = TenantContext(
        owner_id=user.id,
        user_id=user.id,
        username=user.username,
        role=user.role.value,
        is_admin=False,
    )
    set_tenant_context(ctx)

    # Get tenant profile (linked via user_id on tenant record)
    from infrastructure.database.models.tenant_model import TenantORM
    stmt = select(TenantORM).where(TenantORM.user_id == user.id)
    tenant_orm = container.session.execute(stmt).scalar_one_or_none()
    if not tenant_orm:
        return user, None

    tenant = container.tenant_repository.get_by_id(tenant_orm.id)
    return user, tenant


def _portal_guard(request: Request, container: Container):
    """Returns (user, tenant) or redirect."""
    user, tenant = _get_portal_user(request, container)
    if not user:
        return None, None, RedirectResponse(url="/tenant-portal/login", status_code=303)
    return user, tenant, None


# 
# Auth
# 

@router.get("/login", response_class=HTMLResponse)
async def tenant_login_page(request: Request):
    """Tenant portal login page."""
    if request.session.get(_PORTAL_SESSION_KEY):
        return RedirectResponse(url="/tenant-portal", status_code=303)
    return TEMPLATES.TemplateResponse(
        request, "tenant_portal/login.html", {"error": None}
    )


@router.post("/login")
async def tenant_login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    container: Container = Depends(get_container),
):
    """Authenticate tenant via their user account credentials."""
    try:
        from application.dto import UserLoginDTO
        from domain.exceptions import AuthenticationError, InvalidCredentialsError

        user, _token = container.auth_service.login(
            username=username.strip(), password=password
        )
        if user.role not in (UserRole.TENANT,):
            return TEMPLATES.TemplateResponse(
                request,
                "tenant_portal/login.html",
                {"error": "هذه البوابة مخصصة للمستأجرين فقط"},
                status_code=403,
            )
        request.session[_PORTAL_SESSION_KEY] = user.id
        request.session["tenant_portal_role"] = user.role.value
        return RedirectResponse(url="/tenant-portal", status_code=303)

    except Exception:
        return TEMPLATES.TemplateResponse(
            request,
            "tenant_portal/login.html",
            {"error": "بيانات الدخول غير صحيحة"},
            status_code=401,
        )


@router.get("/logout")
async def tenant_logout(request: Request):
    """Clear tenant portal session."""
    for key in (_PORTAL_SESSION_KEY, "tenant_portal_role"):
        request.session.pop(key, None)
    return RedirectResponse(url="/tenant-portal/login", status_code=303)


# 
# Dashboard
# 

@router.get("", response_class=HTMLResponse)
@router.get("/", response_class=HTMLResponse)
async def tenant_dashboard(
    request: Request,
    container: Container = Depends(get_container),
):
    """Tenant self-service dashboard."""
    user, tenant, redirect = _portal_guard(request, container)
    if redirect:
        return redirect

    today = date.today()

    # Active contract
    active_contract = None
    contracts, _ = container.contract_repository.get_all(
        tenant_id=tenant.id if tenant else None, status="active", page=1, page_size=1
    ) if tenant else ([], 0)
    if contracts:
        active_contract = contracts[0]

    # Pending payments
    pending_payments, _ = container.payment_repository.get_all(
        tenant_id=tenant.id if tenant else None,
        status="pending",
        page=1,
        page_size=5,
    ) if tenant else ([], 0)

    # Payment history
    paid_payments, _ = container.payment_repository.get_all(
        tenant_id=tenant.id if tenant else None,
        status="paid",
        page=1,
        page_size=5,
    ) if tenant else ([], 0)

    # Maintenance requests
    maintenance_requests, _ = container.maintenance_repository.get_all(
        tenant_id=tenant.id if tenant else None,
        page=1,
        page_size=5,
    ) if tenant else ([], 0)

    # Lease expiry countdown
    days_to_expiry = None
    if active_contract and active_contract.end_date:
        days_to_expiry = (active_contract.end_date - today).days

    return TEMPLATES.TemplateResponse(
        request,
        "tenant_portal/dashboard.html",
        {
            "user": user,
            "tenant": tenant,
            "active_contract": active_contract,
            "pending_payments": pending_payments,
            "paid_payments": paid_payments,
            "maintenance_requests": list(maintenance_requests),
            "days_to_expiry": days_to_expiry,
            "today": today,
        },
    )


# 
# Payments
# 

@router.get("/payments", response_class=HTMLResponse)
async def tenant_payments(
    request: Request,
    page: int = 1,
    container: Container = Depends(get_container),
):
    """Tenant payment history and pending bills."""
    user, tenant, redirect = _portal_guard(request, container)
    if redirect:
        return redirect

    all_payments, total = container.payment_repository.get_all(
        tenant_id=tenant.id if tenant else None,
        page=page,
        page_size=20,
    ) if tenant else ([], 0)

    return TEMPLATES.TemplateResponse(
        request,
        "tenant_portal/payments.html",
        {
            "user": user,
            "tenant": tenant,
            "payments": all_payments,
            "total": total,
            "page": page,
            "page_size": 20,
        },
    )


@router.get("/payments/{payment_id}/pay", response_class=HTMLResponse)
async def tenant_pay_invoice(
    request: Request,
    payment_id: int,
    container: Container = Depends(get_container),
):
    """Online payment page for a specific invoice."""
    user, tenant, redirect = _portal_guard(request, container)
    if redirect:
        return redirect

    payment = container.payment_repository.get_by_id(payment_id)
    if not payment or (tenant and payment.tenant_id != tenant.id):
        return RedirectResponse(url="/tenant-portal/payments", status_code=303)

    from infrastructure.config.settings import get_settings
    settings = get_settings()

    return TEMPLATES.TemplateResponse(
        request,
        "tenant_portal/pay_invoice.html",
        {
            "user": user,
            "tenant": tenant,
            "payment": payment,
            "gateways": settings.available_providers if hasattr(settings, "available_providers") else ["hyperpay", "tap", "qpay"],
            "default_gateway": settings.PAYMENT_GATEWAY_DEFAULT,
        },
    )


@router.post("/payments/{payment_id}/pay")
async def tenant_pay_invoice_submit(
    request: Request,
    payment_id: int,
    gateway: str = Form(default="hyperpay"),
    container: Container = Depends(get_container),
):
    """Initiate online payment for a tenant invoice."""
    user, tenant, redirect = _portal_guard(request, container)
    if redirect:
        return redirect

    payment = container.payment_repository.get_by_id(payment_id)
    if not payment or (tenant and payment.tenant_id != tenant.id):
        return RedirectResponse(url="/tenant-portal/payments", status_code=303)

    if payment.status.value == "paid":
        return RedirectResponse(
            url=f"/tenant-portal/payments/{payment_id}/receipt", status_code=303
        )

    from infrastructure.config.settings import get_settings
    settings = get_settings()
    from infrastructure.payments import PaymentGatewayService

    gw_service = PaymentGatewayService(container.session)
    response = await gw_service.initiate_payment(
        payment_id=payment.id,
        reference_number=payment.reference_number,
        amount=payment.amount_due.amount,
        currency=payment.amount_due.currency,
        description=f"دفع إيجار - {payment.reference_number}",
        customer_name=f"{tenant.first_name} {tenant.last_name}" if tenant else user.full_name,
        customer_email=tenant.email if tenant and tenant.email else user.email,
        customer_phone=tenant.phone if tenant and tenant.phone else user.phone,
        return_url=f"{settings.PAYMENT_CALLBACK_BASE_URL}/tenant-portal/payments/{payment_id}/status",
        provider_name=gateway,
    )

    if response.success and response.checkout_url:
        return RedirectResponse(url=response.checkout_url, status_code=303)

    return TEMPLATES.TemplateResponse(
        request,
        "tenant_portal/pay_invoice.html",
        {
            "user": user,
            "tenant": tenant,
            "payment": payment,
            "error": response.error_message or "فشل بدء الدفع. يرجى المحاولة مرة أخرى.",
            "default_gateway": gateway,
            "gateways": ["hyperpay", "tap", "qpay"],
        },
    )


@router.get("/payments/{payment_id}/status", response_class=HTMLResponse)
async def tenant_payment_status(
    request: Request,
    payment_id: int,
    container: Container = Depends(get_container),
):
    """Payment result page after gateway redirect."""
    user, tenant, redirect = _portal_guard(request, container)
    if redirect:
        return redirect

    payment = container.payment_repository.get_by_id(payment_id)
    if not payment or (tenant and payment.tenant_id != tenant.id):
        return RedirectResponse(url="/tenant-portal/payments", status_code=303)

    return TEMPLATES.TemplateResponse(
        request,
        "tenant_portal/payment_status.html",
        {"user": user, "tenant": tenant, "payment": payment},
    )


@router.get("/payments/{payment_id}/receipt", response_class=HTMLResponse)
async def tenant_payment_receipt(
    request: Request,
    payment_id: int,
    container: Container = Depends(get_container),
):
    """View and download payment receipt."""
    user, tenant, redirect = _portal_guard(request, container)
    if redirect:
        return redirect

    payment = container.payment_repository.get_by_id(payment_id)
    if not payment or payment.status.value != "paid":
        return RedirectResponse(url="/tenant-portal/payments", status_code=303)

    return TEMPLATES.TemplateResponse(
        request,
        "tenant_portal/receipt.html",
        {"user": user, "tenant": tenant, "payment": payment},
    )


# 
# Lease
# 

@router.get("/lease", response_class=HTMLResponse)
async def tenant_lease(
    request: Request,
    container: Container = Depends(get_container),
):
    """View current and past lease agreements."""
    user, tenant, redirect = _portal_guard(request, container)
    if redirect:
        return redirect

    contracts, _ = container.contract_repository.get_all(
        tenant_id=tenant.id if tenant else None,
        page=1,
        page_size=10,
    ) if tenant else ([], 0)

    return TEMPLATES.TemplateResponse(
        request,
        "tenant_portal/lease.html",
        {"user": user, "tenant": tenant, "contracts": contracts},
    )


# 
# Maintenance Requests
# 

@router.get("/maintenance", response_class=HTMLResponse)
async def tenant_maintenance_list(
    request: Request,
    container: Container = Depends(get_container),
):
    """List tenant maintenance requests."""
    user, tenant, redirect = _portal_guard(request, container)
    if redirect:
        return redirect

    requests, total = container.maintenance_repository.get_all(
        tenant_id=tenant.id if tenant else None, page=1, page_size=20
    ) if tenant else ([], 0)

    return TEMPLATES.TemplateResponse(
        request,
        "tenant_portal/maintenance.html",
        {
            "user": user,
            "tenant": tenant,
            "requests": list(requests),
            "total": total,
            "categories": list(MaintenanceCategory),
            "priorities": list(MaintenancePriority),
        },
    )


@router.post("/maintenance/new")
async def tenant_submit_maintenance(
    request: Request,
    title: str = Form(...),
    description: str = Form(...),
    category: str = Form(...),
    priority: str = Form(default="medium"),
    container: Container = Depends(get_container),
):
    """Submit a new maintenance request."""
    user, tenant, redirect = _portal_guard(request, container)
    if redirect:
        return redirect

    if not tenant:
        return RedirectResponse(url="/tenant-portal/maintenance", status_code=303)

    from application.dto import MaintenanceCreateDTO

    # Get active contract for property_id
    contracts, _ = container.contract_repository.get_all(
        tenant_id=tenant.id, status="active", page=1, page_size=1
    )
    property_id = contracts[0].property_id if contracts else None

    dto = MaintenanceCreateDTO(
        property_id=property_id or 0,
        tenant_id=tenant.id,
        title=title.strip(),
        description=description.strip(),
        category=MaintenanceCategory(category),
        priority=MaintenancePriority(priority),
    )
    container.maintenance_service.create_request(dto, user)
    return RedirectResponse(url="/tenant-portal/maintenance?submitted=1", status_code=303)


@router.get("/maintenance/{request_id}", response_class=HTMLResponse)
async def tenant_maintenance_detail(
    request: Request,
    request_id: int,
    container: Container = Depends(get_container),
):
    """View maintenance request details and progress."""
    user, tenant, redirect = _portal_guard(request, container)
    if redirect:
        return redirect

    maintenance = container.maintenance_repository.get_by_id(request_id)
    if not maintenance or (tenant and maintenance.tenant_id != tenant.id):
        return RedirectResponse(url="/tenant-portal/maintenance", status_code=303)

    return TEMPLATES.TemplateResponse(
        request,
        "tenant_portal/maintenance_detail.html",
        {"user": user, "tenant": tenant, "maintenance": maintenance},
    )


# 
# Profile
# 

@router.get("/profile", response_class=HTMLResponse)
async def tenant_profile(
    request: Request,
    container: Container = Depends(get_container),
):
    """Tenant profile page."""
    user, tenant, redirect = _portal_guard(request, container)
    if redirect:
        return redirect

    return TEMPLATES.TemplateResponse(
        request,
        "tenant_portal/profile.html",
        {
            "user": user,
            "tenant": tenant,
            "success": request.query_params.get("success"),
        },
    )


@router.post("/profile")
async def tenant_profile_update(
    request: Request,
    phone: str = Form(default=""),
    email: str = Form(default=""),
    container: Container = Depends(get_container),
):
    """Update tenant profile contact info."""
    user, tenant, redirect = _portal_guard(request, container)
    if redirect:
        return redirect

    try:
        if tenant:
            tenant.phone = phone.strip() or tenant.phone
            tenant.email = email.strip() or tenant.email
            container.tenant_repository.save(tenant)
        return RedirectResponse(url="/tenant-portal/profile?success=1", status_code=303)
    except Exception as e:
        return TEMPLATES.TemplateResponse(
            request,
            "tenant_portal/profile.html",
            {"user": user, "tenant": tenant, "error": str(e)},
        )
