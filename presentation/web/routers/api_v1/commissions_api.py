"""
presentation/web/routers/api_v1/commissions_api.py
ADDITIVE — يستخدم CommissionService الموجود.

BUGFIX: the React shadcn frontend (web-ui-shadcn/src/lib/api.ts) calls
GET /api/v1/commissions, but only an HTML/Jinja2 router existed at
/commissions (presentation/web/routers/commissions/router.py). That
meant the new frontend's Commissions page always got a 404. This file
adds the missing JSON API, following the same pattern as the other
api_v1 routers and reusing the existing CommissionService so behaviour
stays consistent with the Jinja2 page.
"""
from __future__ import annotations

from datetime import date
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Request

from infrastructure.security.jwt_auth import get_current_mobile_user

router = APIRouter(prefix="/api/v1/commissions", tags=[" Mobile Commissions"])


@router.get("", summary="قائمة العمولات")
async def list_commissions(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    agent_id: Optional[int] = None,
    contract_id: Optional[int] = None,
    status: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
):
    await get_current_mobile_user(request)
    container = request.app.state.container
    svc = container.commission_service

    df = date.fromisoformat(date_from) if date_from else None
    dt = date.fromisoformat(date_to) if date_to else None

    items, total = svc.list_commissions(
        agent_id=agent_id,
        contract_id=contract_id,
        status=status,
        date_from=df,
        date_to=dt,
        page=page,
        page_size=page_size,
    )
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/{commission_id}", summary="تفاصيل عمولة")
async def get_commission(commission_id: int, request: Request):
    await get_current_mobile_user(request)
    container = request.app.state.container
    commission = container.commission_service.get_commission(commission_id)
    if commission is None:
        raise HTTPException(status_code=404, detail="العمولة غير موجودة")
    return commission


@router.post("", status_code=201, summary="إنشاء عمولة جديدة")
async def create_commission(request: Request):
    await get_current_mobile_user(request)
    body = await request.json()
    container = request.app.state.container
    try:
        return container.commission_service.create_commission(body)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{commission_id}/mark-paid", summary="تعليم العمولة كمدفوعة")
async def mark_commission_paid(commission_id: int, request: Request):
    await get_current_mobile_user(request)
    container = request.app.state.container
    result = container.commission_service.mark_paid(commission_id)
    if result is None:
        raise HTTPException(status_code=404, detail="العمولة غير موجودة")
    return result
