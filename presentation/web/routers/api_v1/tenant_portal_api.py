"""
presentation/web/routers/api_v1/tenant_portal_api.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
بوابة المستأجر الذاتية — JSON REST API للتطبيق المحمول/سطح المكتب.

ADDITIVE — لا يعدّل presentation/web/routers/tenant_portal/router.py (نسخة
Jinja2/HTMX القائمة على الجلسة) ولا أي خدمة موجودة. هذا الملف يعيد استخدام
نفس الـ repositories/services الموجودة عبر الـ Container، فقط يعرضها بصيغة
JSON مصادق عليها بـ JWT بدلاً من قوالب HTML مصادق عليها بجلسة كوكي — بنفس
نمط بقية ملفات api_v1 (dashboard_api.py, payments_api.py, ...).

الوصول مقصور على المستخدمين بدور TENANT (أو ADMIN للدعم الفني).

ملاحظة هامة عن الفلترة بحسب المستأجر:
  current_user (من get_current_mobile_user) هو سجل User، أما السجلات
  المالية (Payment, Contract, MaintenanceRequest) تُفهرس بـ Tenant.id —
  وهو معرّف مختلف تماماً عن User.id، مرتبط به فقط عبر TenantORM.user_id.
  لذلك هذا الملف يحل (resolve) سجل Tenant أولاً عبر _get_tenant_for_user()
  تماماً كما يفعل tenant_portal/router.py الحالي، بدلاً من تمرير user.id
  مباشرة كـ tenant_id للخدمات (وهو ما قد يُنتج بيانات مستأجر آخر بالخطأ).
"""
from __future__ import annotations

from datetime import date
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import select

from domain.models.enums import MaintenanceCategory, MaintenancePriority
from domain.models.tenant import Tenant
from domain.models.user import User
from infrastructure.security.jwt_auth import get_current_mobile_user

router = APIRouter(prefix="/api/v1/tenant-portal", tags=[" Mobile Tenant Portal"])


# 
# Helpers
# 

def _dt(d):
    return d.isoformat() if d else None


def _enum(e):
    return e.value if hasattr(e, "value") else (str(e) if e else None)


def _money(m):
    if m is None:
        return None
    amount = getattr(m, "amount", None)
    if amount is None:
        return None
    return {"amount": str(amount), "currency": getattr(m, "currency", "QAR")}


async def _require_tenant_user(request: Request) -> User:
    """يتحقق من Bearer token ويتأكد أن الدور tenant (أو admin للدعم)."""
    user = await get_current_mobile_user(request)
    if not (user.is_tenant or user.is_admin):
        raise HTTPException(
            status_code=403,
            detail="هذه البوابة مخصصة للمستأجرين فقط / Tenant portal access only",
        )
    return user


def _get_tenant_for_user(request: Request, user: User) -> Optional[Tenant]:
    """
    يحل سجل Tenant المرتبط بحساب المستخدم الحالي عبر TenantORM.user_id —
    نفس المنطق المستخدم في tenant_portal/router.py._get_portal_user().
    يُعيد None إن لم يوجد سجل مستأجر مرتبط بعد (حساب بلا ملف مستأجر مكتمل).
    """
    container = request.app.state.container
    from infrastructure.database.models.tenant_model import TenantORM

    stmt = select(TenantORM).where(TenantORM.user_id == user.id)
    tenant_orm = container.session.execute(stmt).scalar_one_or_none()
    if not tenant_orm:
        return None
    return container.tenant_repository.get_by_id(tenant_orm.id)


def _tenant_contact(tenant: Tenant) -> tuple[Optional[str], Optional[str]]:
    """يستخرج (phone, email) بأمان من tenant.contact (ContactInfo)."""
    contact = getattr(tenant, "contact", None)
    phone = getattr(contact, "phone", None) if contact else None
    email = getattr(contact, "email", None) if contact else None
    return phone, email


def _serialize_tenant_profile(tenant: Tenant) -> dict:
    phone, email = _tenant_contact(tenant)
    return {
        "id":               tenant.id,
        "reference_code":   getattr(tenant, "reference_code", None),
        "full_name":        tenant.full_name,
        "full_name_ar":     tenant.full_name_ar,
        "first_name":       tenant.first_name,
        "last_name":        tenant.last_name,
        "national_id":      getattr(tenant, "national_id", None),
        "nationality":      getattr(tenant, "nationality", None),
        "phone":            phone,
        "email":            email,
        "is_corporate":     getattr(tenant, "is_corporate", False),
        "company_name":     getattr(tenant, "company_name", None),
        "is_blacklisted":   getattr(tenant, "is_blacklisted", False),
    }


def _serialize_contract(c) -> dict:
    return {
        "id":                c.id,
        "contract_number":   getattr(c, "contract_number", None),
        "property_id":       getattr(c, "property_id", None),
        "property_name":     getattr(c, "property_name", None),
        "status":            _enum(getattr(c, "status", None)),
        "start_date":        _dt(getattr(c, "start_date", None)),
        "end_date":          _dt(getattr(c, "end_date", None)),
        "monthly_rent":      _money(getattr(c, "monthly_rent", None)),
        "annual_rent":       _money(getattr(c, "annual_rent", None)),
        "security_deposit":  _money(getattr(c, "security_deposit", None)),
        "payment_frequency": _enum(getattr(c, "payment_frequency", None)),
        "auto_renewal":      getattr(c, "auto_renewal", None),
    }


def _serialize_payment(p) -> dict:
    return {
        "id":               p.id,
        "reference_number": getattr(p, "reference_number", None),
        "contract_id":      getattr(p, "contract_id", None),
        "payment_type":     _enum(getattr(p, "payment_type", None)),
        "status":           _enum(getattr(p, "status", None)),
        "amount_due":       _money(getattr(p, "amount_due", None)),
        "amount_paid":      _money(getattr(p, "amount_paid", None)),
        "due_date":         _dt(getattr(p, "due_date", None)),
        "payment_date":     _dt(getattr(p, "payment_date", None)),
        "payment_method":   _enum(getattr(p, "payment_method", None)),
        "period_start":     _dt(getattr(p, "period_start", None)),
        "period_end":       _dt(getattr(p, "period_end", None)),
        "notes":            getattr(p, "notes", None),
    }


def _serialize_maintenance(m) -> dict:
    return {
        "id":                m.id,
        "reference_number":  getattr(m, "reference_number", None),
        "property_id":       getattr(m, "property_id", None),
        "category":          _enum(getattr(m, "category", None)),
        "priority":          _enum(getattr(m, "priority", None)),
        "status":            _enum(getattr(m, "status", None)),
        "title":             getattr(m, "title", None),
        "title_ar":          getattr(m, "title_ar", None),
        "description":       getattr(m, "description", None),
        "assigned_to_name":  getattr(m, "assigned_to_name", None),
        "scheduled_date":    _dt(getattr(m, "scheduled_date", None)),
        "completed_date":    _dt(getattr(m, "completed_date", None)),
        "days_open":         getattr(m, "days_open", None),
        "created_at":        _dt(getattr(m, "created_at", None)),
    }


# 
# Dashboard summary
# 

@router.get("/summary", summary="ملخص بوابة المستأجر للشاشة الرئيسية")
async def tenant_portal_summary(request: Request):
    """KPIs + العقد النشط + آخر المدفوعات/طلبات الصيانة — للشاشة الرئيسية بالتطبيق."""
    user = await _require_tenant_user(request)
    container = request.app.state.container
    tenant = _get_tenant_for_user(request, user)

    if tenant is None:
        return {
            "has_tenant_profile": False,
            "tenant": None,
            "active_contract": None,
            "days_to_expiry": None,
            "pending_payments": [],
            "pending_payments_total": {"amount": "0", "currency": "QAR"},
            "paid_payments_recent": [],
            "maintenance_requests_recent": [],
            "open_maintenance_count": 0,
        }

    today = date.today()

    active_contract = None
    contracts, _ = container.contract_repository.get_all(
        tenant_id=tenant.id, status="active", page=1, page_size=1
    )
    if contracts:
        active_contract = contracts[0]

    days_to_expiry = None
    if active_contract and getattr(active_contract, "end_date", None):
        days_to_expiry = (active_contract.end_date - today).days

    pending_payments, _ = container.payment_repository.get_all(
        tenant_id=tenant.id, status="pending", page=1, page_size=10,
    )
    paid_payments, _ = container.payment_repository.get_all(
        tenant_id=tenant.id, status="paid", page=1, page_size=5,
    )
    maintenance_requests, _ = container.maintenance_repository.get_all(
        tenant_id=tenant.id, page=1, page_size=5,
    )
    open_maintenance, open_total = container.maintenance_repository.get_all(
        tenant_id=tenant.id, status="open", page=1, page_size=1,
    )

    pending_total_amount = sum(
        (getattr(p, "amount_due", None).amount if getattr(p, "amount_due", None) else 0)
        for p in pending_payments
    )
    pending_currency = "QAR"
    if pending_payments and getattr(pending_payments[0], "amount_due", None):
        pending_currency = pending_payments[0].amount_due.currency

    return {
        "has_tenant_profile":         True,
        "tenant":                     _serialize_tenant_profile(tenant),
        "active_contract":            _serialize_contract(active_contract) if active_contract else None,
        "days_to_expiry":             days_to_expiry,
        "pending_payments":           [_serialize_payment(p) for p in pending_payments],
        "pending_payments_total":     {"amount": str(pending_total_amount), "currency": pending_currency},
        "paid_payments_recent":       [_serialize_payment(p) for p in paid_payments],
        "maintenance_requests_recent": [_serialize_maintenance(m) for m in maintenance_requests],
        "open_maintenance_count":     open_total,
    }


# 
# Lease / Contracts
# 

@router.get("/lease", summary="عقود الإيجار الحالية والسابقة")
async def tenant_portal_lease(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    user = await _require_tenant_user(request)
    container = request.app.state.container
    tenant = _get_tenant_for_user(request, user)
    if tenant is None:
        return {"items": [], "total": 0, "page": page, "page_size": page_size}

    contracts, total = container.contract_repository.get_all(
        tenant_id=tenant.id, page=page, page_size=page_size,
    )
    return {
        "items":     [_serialize_contract(c) for c in contracts],
        "total":     total,
        "page":      page,
        "page_size": page_size,
    }


# 
# Payments
# 

@router.get("/payments", summary="سجل المدفوعات والفواتير المعلّقة")
async def tenant_portal_payments(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: Optional[str] = None,
):
    user = await _require_tenant_user(request)
    container = request.app.state.container
    tenant = _get_tenant_for_user(request, user)
    if tenant is None:
        return {"items": [], "total": 0, "page": page, "page_size": page_size}

    payments, total = container.payment_repository.get_all(
        tenant_id=tenant.id, status=status, page=page, page_size=page_size,
    )
    return {
        "items":     [_serialize_payment(p) for p in payments],
        "total":     total,
        "page":      page,
        "page_size": page_size,
    }


@router.get("/payments/{payment_id}", summary="تفاصيل دفعة محددة")
async def tenant_portal_payment_detail(payment_id: int, request: Request):
    user = await _require_tenant_user(request)
    container = request.app.state.container
    tenant = _get_tenant_for_user(request, user)

    payment = container.payment_repository.get_by_id(payment_id)
    if not payment or (tenant is None or payment.tenant_id != tenant.id):
        raise HTTPException(status_code=404, detail="الدفعة غير موجودة")
    return _serialize_payment(payment)


@router.post("/payments/{payment_id}/pay", summary="بدء عملية دفع إلكتروني")
async def tenant_portal_initiate_payment(payment_id: int, request: Request):
    """
    يبدأ عملية الدفع عبر بوابة الدفع الافتراضية ويُعيد رابط checkout_url
    ليفتحه التطبيق (متصفح داخلي / WebView) — بنفس منطق
    tenant_portal/router.py:tenant_pay_invoice_submit لكن بصيغة JSON.
    """
    user = await _require_tenant_user(request)
    container = request.app.state.container
    tenant = _get_tenant_for_user(request, user)

    payment = container.payment_repository.get_by_id(payment_id)
    if not payment or (tenant is None or payment.tenant_id != tenant.id):
        raise HTTPException(status_code=404, detail="الدفعة غير موجودة")

    if _enum(getattr(payment, "status", None)) == "paid":
        raise HTTPException(status_code=400, detail="تم دفع هذه الفاتورة بالفعل")

    body = {}
    try:
        body = await request.json()
    except Exception:
        body = {}
    gateway = body.get("gateway")

    from infrastructure.config.settings import get_settings
    from infrastructure.payments import PaymentGatewayService

    settings = get_settings()
    gateway = gateway or getattr(settings, "PAYMENT_GATEWAY_DEFAULT", "hyperpay")

    amount_due = getattr(payment, "amount_due", None)
    if amount_due is None:
        raise HTTPException(status_code=400, detail="تعذر تحديد قيمة الفاتورة")

    phone, email = _tenant_contact(tenant)
    gw_service = PaymentGatewayService(container.session)
    try:
        response = await gw_service.initiate_payment(
            payment_id=payment.id,
            reference_number=getattr(payment, "reference_number", str(payment.id)),
            amount=amount_due.amount,
            currency=amount_due.currency,
            description=f"دفع إيجار - {getattr(payment, 'reference_number', payment.id)}",
            customer_name=tenant.full_name,
            customer_email=email or user.email or "",
            customer_phone=phone or getattr(user, "phone", "") or "",
            return_url=f"{settings.PAYMENT_CALLBACK_BASE_URL}/tenant-portal/payments/{payment_id}/status",
            provider_name=gateway,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    if not response.success or not response.checkout_url:
        raise HTTPException(
            status_code=400,
            detail=response.error_message or "فشل بدء الدفع. يرجى المحاولة مرة أخرى.",
        )

    return {"checkout_url": response.checkout_url, "gateway": gateway}


# 
# Maintenance
# 

@router.get("/maintenance", summary="طلبات الصيانة الخاصة بالمستأجر")
async def tenant_portal_maintenance_list(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: Optional[str] = None,
):
    user = await _require_tenant_user(request)
    container = request.app.state.container
    tenant = _get_tenant_for_user(request, user)
    if tenant is None:
        return {"items": [], "total": 0, "page": page, "page_size": page_size}

    requests_list, total = container.maintenance_repository.get_all(
        tenant_id=tenant.id, status=status, page=page, page_size=page_size,
    )
    return {
        "items":     [_serialize_maintenance(r) for r in requests_list],
        "total":     total,
        "page":      page,
        "page_size": page_size,
        "categories": [c.value for c in MaintenanceCategory],
        "priorities": [p.value for p in MaintenancePriority],
    }


@router.get("/maintenance/{request_id}", summary="تفاصيل طلب صيانة")
async def tenant_portal_maintenance_detail(request_id: int, request: Request):
    user = await _require_tenant_user(request)
    container = request.app.state.container
    tenant = _get_tenant_for_user(request, user)

    maintenance = container.maintenance_repository.get_by_id(request_id)
    if not maintenance or (tenant is None or maintenance.tenant_id != tenant.id):
        raise HTTPException(status_code=404, detail="الطلب غير موجود")
    return _serialize_maintenance(maintenance)


@router.post("/maintenance", status_code=201, summary="إنشاء طلب صيانة جديد")
async def tenant_portal_create_maintenance(request: Request):
    user = await _require_tenant_user(request)
    container = request.app.state.container
    tenant = _get_tenant_for_user(request, user)
    if tenant is None:
        raise HTTPException(
            status_code=400,
            detail="لا يوجد ملف مستأجر مرتبط بهذا الحساب",
        )

    body = await request.json()
    title = (body.get("title") or "").strip()
    description = (body.get("description") or "").strip()
    category = body.get("category")
    priority = body.get("priority", "medium")

    if not title or len(title) < 5:
        raise HTTPException(status_code=400, detail="عنوان الطلب مطلوب (5 أحرف على الأقل)")
    if not category:
        raise HTTPException(status_code=400, detail="نوع الصيانة مطلوب")

    try:
        category_enum = MaintenanceCategory(category)
        priority_enum = MaintenancePriority(priority)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    # نفس منطق tenant_portal/router.py:tenant_submit_maintenance —
    # نأخذ property_id من العقد النشط للمستأجر.
    contracts, _ = container.contract_repository.get_all(
        tenant_id=tenant.id, status="active", page=1, page_size=1
    )
    property_id = contracts[0].property_id if contracts else None
    if not property_id:
        raise HTTPException(
            status_code=400,
            detail="لا يوجد عقد نشط مرتبط بهذا الحساب لتحديد العقار",
        )

    from application.dto import MaintenanceCreateDTO

    dto = MaintenanceCreateDTO(
        property_id=property_id,
        tenant_id=tenant.id,
        contract_id=contracts[0].id if contracts else None,
        title=title,
        description=description,
        category=category_enum,
        priority=priority_enum,
    )
    try:
        created = container.maintenance_service.create_request(dto, user)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    return _serialize_maintenance(created)


# 
# Profile
# 

@router.get("/profile", summary="الملف الشخصي للمستأجر")
async def tenant_portal_profile(request: Request):
    user = await _require_tenant_user(request)
    tenant = _get_tenant_for_user(request, user)
    if tenant is None:
        raise HTTPException(status_code=404, detail="لا يوجد ملف مستأجر مرتبط بهذا الحساب")
    return _serialize_tenant_profile(tenant)


@router.patch("/profile", summary="تحديث بيانات الاتصال للمستأجر")
async def tenant_portal_update_profile(request: Request):
    """يحدّث رقم الهاتف/البريد الإلكتروني فقط — نفس صلاحية tenant_portal/router.py."""
    user = await _require_tenant_user(request)
    container = request.app.state.container
    tenant = _get_tenant_for_user(request, user)
    if tenant is None:
        raise HTTPException(status_code=404, detail="لا يوجد ملف مستأجر مرتبط بهذا الحساب")

    body = await request.json()
    new_phone = (body.get("phone") or "").strip()
    new_email = (body.get("email") or "").strip()

    from dataclasses import replace as dc_replace

    current_phone, current_email = _tenant_contact(tenant)
    contact = tenant.contact
    try:
        updated_contact = dc_replace(
            contact,
            phone=new_phone or current_phone or contact.phone,
            email=new_email or current_email or contact.email,
        )
        tenant.contact = updated_contact
        container.tenant_repository.save(tenant)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    return _serialize_tenant_profile(tenant)
