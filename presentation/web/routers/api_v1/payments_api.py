"""
presentation/web/routers/api_v1/payments_api.py
ADDITIVE — يستخدم PaymentService الموجود.
"""
from __future__ import annotations
from typing import Optional
from fastapi import APIRouter, HTTPException, Query, Request
from infrastructure.security.jwt_auth import get_current_mobile_user

router = APIRouter(prefix="/api/v1/payments", tags=[" Mobile Payments"])


def _money(m):
    return {"amount": str(m.amount), "currency": str(m.currency)} if m else None

def _dt(d): return d.isoformat() if d else None
def _enum(e): return e.value if hasattr(e, "value") else (str(e) if e else None)


def _serialize(p) -> dict:
    return {
        "id":               p.id,
        "contract_id":      p.contract_id,
        "contract_number":  getattr(p, "contract_number", None),
        "tenant_id":        p.tenant_id,
        "tenant_name":      getattr(p, "tenant_name", None),
        "property_id":      getattr(p, "property_id", None),
        "property_name":    getattr(p, "property_name", None),
        "type":             _enum(getattr(p, "payment_type", None)),
        "status":           _enum(p.status),
        "amount":           _money(p.amount),
        "amount_paid":      _money(getattr(p, "amount_paid", None)),
        "payment_method":   _enum(getattr(p, "payment_method", None)),
        "due_date":         _dt(getattr(p, "due_date", None)),
        "paid_date":        _dt(getattr(p, "paid_date", None)),
        "period_start":     _dt(getattr(p, "period_start", None)),
        "period_end":       _dt(getattr(p, "period_end", None)),
        "reference_number": getattr(p, "reference_number", None),
        "notes":            getattr(p, "notes", None),
        "receipt_url":      getattr(p, "receipt_url", None),
        "created_at":       _dt(getattr(p, "created_at", None)),
    }


@router.get("", summary="قائمة المدفوعات")
async def list_payments(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: Optional[str] = None,
    contract_id: Optional[int] = None,
    tenant_id: Optional[int] = None,
):
    user = await get_current_mobile_user(request)
    container = request.app.state.container
    payments, total = container.payment_service.list_payments(
        current_user=user,
        status=status,
        contract_id=contract_id,
    )
    start = (page - 1) * page_size
    paged = list(payments)[start:start + page_size]
    return {
        "items":     [_serialize(p) for p in paged],
        "total":     total,
        "page":      page,
        "page_size": page_size,
    }


@router.get("/summary", summary="ملخص المدفوعات")
async def payments_summary(request: Request):
    await get_current_mobile_user(request)
    container = request.app.state.container
    try:
        stats = container.analytics_service.get_financial_statistics()
    except Exception:
        stats = {}
    return {
        "total_collected":  stats.get("collected_this_month", 0.0),
        "total_pending":    stats.get("pending_this_month", 0.0),
        "total_overdue":    stats.get("overdue_amount", 0.0),
        "overdue_count":    stats.get("overdue_count", 0),
        "pending_count":    stats.get("pending_count", 0),
        "collection_rate":  stats.get("collection_rate", 0.0),
    }


@router.get("/{payment_id}", summary="تفاصيل دفعة")
async def get_payment(payment_id: int, request: Request):
    await get_current_mobile_user(request)
    container = request.app.state.container
    p = container.payment_repository.get_by_id(payment_id)
    if p is None:
        raise HTTPException(status_code=404, detail="الدفعة غير موجودة")
    return _serialize(p)


@router.post("/{payment_id}/mark-paid", summary="تسجيل الدفع")
async def mark_paid(payment_id: int, request: Request):
    user = await get_current_mobile_user(request)
    body = await request.json()
    container = request.app.state.container
    try:
        p = container.payment_service.record_payment(
            payment_id=payment_id,
            current_user=user,
            amount_paid=body.get("amount_paid"),
            payment_method=body.get("payment_method"),
            paid_date=body.get("paid_date"),
            reference_number=body.get("reference_number"),
            notes=body.get("notes"),
        )
        return _serialize(p)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
