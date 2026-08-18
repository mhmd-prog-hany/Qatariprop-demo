"""
presentation/web/routers/expenses/router.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Expense Management Router — Feature 3.
"""
from __future__ import annotations

import json
from datetime import date

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from pathlib import Path

from presentation.web.deps import get_container, get_current_user
from infrastructure.container import Container

TEMPLATES_DIR = Path(__file__).parent.parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

router = APIRouter(prefix="/expenses", tags=["expenses"])


@router.get("/", response_class=HTMLResponse)
async def expense_list(
    request: Request,
    current_user=Depends(get_current_user),
    container: Container = Depends(get_container),
    page: int = 1,
    status: str = "",
    category_id: str = "",
    search: str = "",
    date_from: str = "",
    date_to: str = "",
):
    if hasattr(current_user, "headers"):
        return current_user

    svc = container.expense_service
    svc.get_or_create_default_categories()

    df = date.fromisoformat(date_from) if date_from else None
    dt = date.fromisoformat(date_to) if date_to else None

    expenses, total = svc.list_expenses(
        status=status or None,
        category_id=int(category_id) if category_id else None,
        search=search or None,
        date_from=df,
        date_to=dt,
        page=page,
        page_size=25,
    )
    categories = svc.list_categories()

    today = date.today()
    year_start = today.replace(month=1, day=1)
    summary = svc.summary(year_start, today)
    trend = svc.monthly_trend(today.year)

    return templates.TemplateResponse(request, "expenses/list.html", {
        "request": request,
        "current_user": current_user,
        "expenses": expenses,
        "total": total,
        "page": page,
        "total_pages": max(1, (total + 24) // 25),
        "categories": categories,
        "summary": summary,
        "trend_json": json.dumps(trend),
        "filters": {
            "status": status,
            "category_id": category_id,
            "search": search,
            "date_from": date_from,
            "date_to": date_to,
        },
    })


@router.get("/new", response_class=HTMLResponse)
async def expense_new(
    request: Request,
    current_user=Depends(get_current_user),
    container: Container = Depends(get_container),
):
    if hasattr(current_user, "headers"):
        return current_user
    svc = container.expense_service
    categories = svc.list_categories()
    vendors = svc.list_vendors()
    from infrastructure.database.repositories import SQLAlchemyPropertyRepository
    props_repo = container.property_repository
    props, _ = props_repo.get_all(page=1, page_size=500)
    return templates.TemplateResponse(request, "expenses/form.html", {
        "request": request,
        "current_user": current_user,
        "expense": None,
        "categories": categories,
        "vendors": vendors,
        "properties": props,
        "today": date.today().isoformat(),
    })


@router.post("/new", response_class=HTMLResponse)
async def expense_create(
    request: Request,
    current_user=Depends(get_current_user),
    container: Container = Depends(get_container),
):
    if hasattr(current_user, "headers"):
        return current_user
    form = await request.form()
    data = dict(form)
    try:
        container.expense_service.create_expense(data)
        return RedirectResponse("/expenses?msg=created", status_code=303)
    except Exception as e:
        svc = container.expense_service
        return templates.TemplateResponse(request, "expenses/form.html", {
            "request": request,
            "current_user": current_user,
            "expense": None,
            "categories": svc.list_categories(),
            "vendors": svc.list_vendors(),
            "properties": [],
            "error": str(e),
            "today": date.today().isoformat(),
        })


@router.get("/{expense_id:int}", response_class=HTMLResponse)
async def expense_detail(
    request: Request,
    expense_id: int,
    current_user=Depends(get_current_user),
    container: Container = Depends(get_container),
):
    if hasattr(current_user, "headers"):
        return current_user
    expense = container.expense_service.get_expense(expense_id)
    if not expense:
        return RedirectResponse("/expenses", status_code=303)
    return templates.TemplateResponse(request, "expenses/detail.html", {
        "request": request,
        "current_user": current_user,
        "expense": expense,
    })


@router.get("/{expense_id:int}/edit", response_class=HTMLResponse)
async def expense_edit(
    request: Request,
    expense_id: int,
    current_user=Depends(get_current_user),
    container: Container = Depends(get_container),
):
    if hasattr(current_user, "headers"):
        return current_user
    svc = container.expense_service
    expense = svc.get_expense(expense_id)
    if not expense:
        return RedirectResponse("/expenses", status_code=303)
    return templates.TemplateResponse(request, "expenses/form.html", {
        "request": request,
        "current_user": current_user,
        "expense": expense,
        "categories": svc.list_categories(),
        "vendors": svc.list_vendors(),
        "properties": [],
        "today": date.today().isoformat(),
    })


@router.post("/{expense_id:int}/edit", response_class=HTMLResponse)
async def expense_update(
    request: Request,
    expense_id: int,
    current_user=Depends(get_current_user),
    container: Container = Depends(get_container),
):
    if hasattr(current_user, "headers"):
        return current_user
    form = await request.form()
    container.expense_service.update_expense(expense_id, dict(form))
    return RedirectResponse(f"/expenses/{expense_id}?msg=updated", status_code=303)


@router.post("/{expense_id:int}/delete", response_class=HTMLResponse)
async def expense_delete(
    request: Request,
    expense_id: int,
    current_user=Depends(get_current_user),
    container: Container = Depends(get_container),
):
    if hasattr(current_user, "headers"):
        return current_user
    container.expense_service.soft_delete(expense_id)
    return RedirectResponse("/expenses?msg=deleted", status_code=303)


@router.post("/{expense_id:int}/approve")
async def expense_approve(
    expense_id: int,
    current_user=Depends(get_current_user),
    container: Container = Depends(get_container),
):
    if hasattr(current_user, "headers"):
        return current_user
    container.expense_service.approve_expense(expense_id, current_user.id)
    return RedirectResponse(f"/expenses/{expense_id}?msg=approved", status_code=303)


#  Vendor sub-routes 
@router.get("/vendors/list", response_class=HTMLResponse)
async def vendors_list(
    request: Request,
    current_user=Depends(get_current_user),
    container: Container = Depends(get_container),
):
    if hasattr(current_user, "headers"):
        return current_user
    vendors = container.expense_service.list_vendors(active_only=False)
    return templates.TemplateResponse(request, "expenses/vendors.html", {
        "request": request,
        "current_user": current_user,
        "vendors": vendors,
    })


#  Export 
@router.get("/export/excel", response_class=Response)
async def export_excel(
    request: Request,
    current_user=Depends(get_current_user),
    container: Container = Depends(get_container),
    date_from: str = "",
    date_to: str = "",
):
    if hasattr(current_user, "headers"):
        return current_user
    df = date.fromisoformat(date_from) if date_from else None
    dt = date.fromisoformat(date_to) if date_to else None
    data = container.bulk_export_service.export_expenses(df, dt)
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=expenses.xlsx"},
    )
