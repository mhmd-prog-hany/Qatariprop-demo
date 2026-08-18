"""
presentation/web/routers/api_v1/contracts_api.py
ADDITIVE — يستخدم ContractService الموجود.
"""
from __future__ import annotations
from typing import Optional
from fastapi import APIRouter, HTTPException, Query, Request
from infrastructure.security.jwt_auth import get_current_mobile_user

router = APIRouter(prefix="/api/v1/contracts", tags=[" Mobile Contracts"])


def _money(m):
    return {"amount": str(m.amount), "currency": str(m.currency)} if m else None
def _dt(d): return d.isoformat() if d else None
def _enum(e): return e.value if hasattr(e, "value") else (str(e) if e else None)


def _serialize(c) -> dict:
    return {
        "id":                c.id,
        "contract_number":   c.contract_number,
        "property_id":       c.property_id,
        "property_name":     getattr(c, "property_name", None),
        "property_ref":      getattr(c, "property_ref", None),
        "tenant_id":         c.tenant_id,
        "tenant_name":       getattr(c, "tenant_name", None),
        "status":            _enum(c.status),
        "start_date":        _dt(c.start_date),
        "end_date":          _dt(c.end_date),
        "annual_rent":       _money(c.annual_rent),
        "monthly_rent":      _money(c.monthly_rent),
        "security_deposit":  _money(getattr(c, "security_deposit", None)),
        "payment_frequency": _enum(getattr(c, "payment_frequency", None)),
        "special_conditions":getattr(c, "special_conditions", None),
        "auto_renewal":      getattr(c, "auto_renewal", None),
        "notice_period_days":getattr(c, "notice_period_days", None),
        "created_at":        _dt(getattr(c, "created_at", None)),
    }


@router.get("", summary="قائمة العقود")
async def list_contracts(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: Optional[str] = None,
    property_id: Optional[int] = None,
    tenant_id: Optional[int] = None,
):
    user = await get_current_mobile_user(request)
    container = request.app.state.container
    contracts, total = container.contract_service.list_contracts(
        current_user=user,
        status=status,
        property_id=property_id,
        tenant_id=tenant_id,
    )
    start = (page - 1) * page_size
    paged = list(contracts)[start:start + page_size]
    return {
        "items":     [_serialize(c) for c in paged],
        "total":     total,
        "page":      page,
        "page_size": page_size,
    }


@router.get("/{contract_id}", summary="تفاصيل عقد")
async def get_contract(contract_id: int, request: Request):
    await get_current_mobile_user(request)
    container = request.app.state.container
    c = container.contract_repository.get_by_id(contract_id)
    if c is None:
        raise HTTPException(status_code=404, detail="العقد غير موجود")
    return _serialize(c)
