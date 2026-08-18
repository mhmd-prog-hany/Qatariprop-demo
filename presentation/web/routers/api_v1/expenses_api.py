"""
presentation/web/routers/api_v1/expenses_api.py
ADDITIVE — يستخدم ExpenseService الموجود.

BUGFIX: the React shadcn frontend (web-ui-shadcn/src/lib/api.ts) calls
GET /api/v1/expenses, but only an HTML/Jinja2 router existed at
/expenses (presentation/web/routers/expenses/router.py). That meant the
new frontend's Expenses page always got a 404. This file adds the
missing JSON API, following the same pattern as the other api_v1
routers (properties_api.py, tenants_api.py, etc.) and reusing the
existing ExpenseService so behaviour stays consistent with the
Jinja2 page.
"""
from __future__ import annotations

from datetime import date
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Request

from infrastructure.security.jwt_auth import get_current_mobile_user

router = APIRouter(prefix="/api/v1/expenses", tags=[" Mobile Expenses"])


@router.get("", summary="قائمة المصروفات")
async def list_expenses(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: Optional[str] = None,
    category_id: Optional[int] = None,
    property_id: Optional[int] = None,
    search: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
):
    await get_current_mobile_user(request)
    container = request.app.state.container
    svc = container.expense_service

    df = date.fromisoformat(date_from) if date_from else None
    dt = date.fromisoformat(date_to) if date_to else None

    items, total = svc.list_expenses(
        property_id=property_id,
        category_id=category_id,
        status=status,
        date_from=df,
        date_to=dt,
        search=search,
        page=page,
        page_size=page_size,
    )
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/{expense_id}", summary="تفاصيل مصروف")
async def get_expense(expense_id: int, request: Request):
    await get_current_mobile_user(request)
    container = request.app.state.container
    expense = container.expense_service.get_expense(expense_id)
    if expense is None:
        raise HTTPException(status_code=404, detail="المصروف غير موجود")
    return expense


@router.post("", status_code=201, summary="إنشاء مصروف جديد")
async def create_expense(request: Request):
    await get_current_mobile_user(request)
    body = await request.json()
    container = request.app.state.container
    try:
        return container.expense_service.create_expense(body)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{expense_id}/approve", summary="اعتماد مصروف")
async def approve_expense(expense_id: int, request: Request):
    user = await get_current_mobile_user(request)
    container = request.app.state.container
    try:
        result = container.expense_service.approve_expense(expense_id, approver_id=user.id)
        if result is None:
            raise HTTPException(status_code=404, detail="المصروف غير موجود")
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
