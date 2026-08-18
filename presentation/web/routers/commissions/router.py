"""presentation/web/routers/commissions/router.py"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from presentation.web.deps import get_container, get_current_user
from infrastructure.container import Container

TEMPLATES_DIR = Path(__file__).parent.parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
router = APIRouter(prefix="/commissions", tags=["commissions"])


@router.get("/", response_class=HTMLResponse)
async def commission_dashboard(
    request: Request,
    current_user=Depends(get_current_user),
    container: Container = Depends(get_container),
    page: int = 1,
    agent_id: str = "",
    status: str = "",
    date_from: str = "",
    date_to: str = "",
):
    if hasattr(current_user, "headers"):
        return current_user

    svc = container.commission_service
    today = date.today()
    year_start = today.replace(month=1, day=1)
    df = date.fromisoformat(date_from) if date_from else year_start
    dt = date.fromisoformat(date_to) if date_to else today

    commissions, total = svc.list_commissions(
        agent_id=int(agent_id) if agent_id else None,
        status=status or None,
        date_from=df,
        date_to=dt,
        page=page,
        page_size=25,
    )
    summary = svc.summary(df, dt)
    agents = svc.list_agents()
    performance = svc.agent_performance(df, dt)

    return templates.TemplateResponse(
        request=request,
        name="commissions/dashboard.html",
        context={
            "current_user": current_user,
            "commissions": commissions,
            "total": total,
            "page": page,
            "total_pages": max(1, (total + 24) // 25),
            "summary": summary,
            "agents": agents,
            "performance_json": json.dumps(performance),
            "filters": {
                "agent_id": agent_id,
                "status": status,
                "date_from": df.isoformat(),
                "date_to": dt.isoformat(),
            },
        },
    )


@router.get("/new", response_class=HTMLResponse)
async def commission_new(
    request: Request,
    current_user=Depends(get_current_user),
    container: Container = Depends(get_container),
):
    if hasattr(current_user, "headers"):
        return current_user
    svc = container.commission_service
    return templates.TemplateResponse(
        request=request,
        name="commissions/form.html",
        context={
            "current_user": current_user,
            "commission": None,
            "agents": svc.list_agents(),
            "rules": svc.list_rules(),
            "today": date.today().isoformat(),
        },
    )


@router.post("/new")
async def commission_create(
    request: Request,
    current_user=Depends(get_current_user),
    container: Container = Depends(get_container),
):
    if hasattr(current_user, "headers"):
        return current_user
    form = await request.form()
    container.commission_service.create_commission(dict(form))
    return RedirectResponse("/commissions?msg=created", status_code=303)


@router.post("/{commission_id}/pay")
async def commission_pay(
    commission_id: int,
    current_user=Depends(get_current_user),
    container: Container = Depends(get_container),
):
    if hasattr(current_user, "headers"):
        return current_user
    container.commission_service.mark_paid(commission_id)
    return RedirectResponse("/commissions?msg=paid", status_code=303)


#  Rules 
@router.get("/rules", response_class=HTMLResponse)
async def rules_list(
    request: Request,
    current_user=Depends(get_current_user),
    container: Container = Depends(get_container),
):
    if hasattr(current_user, "headers"):
        return current_user
    rules = container.commission_service.list_rules()
    return templates.TemplateResponse(
        request=request,
        name="commissions/rules.html",
        context={"current_user": current_user, "rules": rules},
    )


@router.post("/rules/new")
async def rule_create(
    request: Request,
    current_user=Depends(get_current_user),
    container: Container = Depends(get_container),
):
    if hasattr(current_user, "headers"):
        return current_user
    form = await request.form()
    container.commission_service.create_rule(dict(form))
    return RedirectResponse("/commissions/rules?msg=created", status_code=303)


#  Agents 
@router.get("/agents", response_class=HTMLResponse)
async def agents_list(
    request: Request,
    current_user=Depends(get_current_user),
    container: Container = Depends(get_container),
):
    if hasattr(current_user, "headers"):
        return current_user
    svc = container.commission_service
    today = date.today()
    year_start = today.replace(month=1, day=1)
    agents = svc.list_agents(active_only=False)
    performance = svc.agent_performance(year_start, today)
    return templates.TemplateResponse(
        request=request,
        name="commissions/agents.html",
        context={
            "current_user": current_user,
            "agents": agents,
            "performance": performance,
        },
    )


@router.post("/agents/new")
async def agent_create(
    request: Request,
    current_user=Depends(get_current_user),
    container: Container = Depends(get_container),
):
    if hasattr(current_user, "headers"):
        return current_user
    form = await request.form()
    container.commission_service.create_agent(dict(form))
    return RedirectResponse("/commissions/agents?msg=created", status_code=303)


#  Export 
@router.get("/export/excel", response_class=Response)
async def export_commissions(
    request: Request,
    current_user=Depends(get_current_user),
    container: Container = Depends(get_container),
):
    if hasattr(current_user, "headers"):
        return current_user
    # Use payment export as proxy for now
    data = container.bulk_export_service.export_payments()
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=commissions.xlsx"},
    )

#  Calculate API 
@router.get("/api/calculate", response_class=Response)
async def calculate_commission(
    request: Request,
    current_user=Depends(get_current_user),
    container: Container = Depends(get_container),
    base_amount: float = 0,
    rule_id: int = 0,
):
    if hasattr(current_user, "headers"):
        return current_user
    from decimal import Decimal
    result = container.commission_service.calculate(
        Decimal(str(base_amount)),
        rule_id=rule_id or None,
    )
    return Response(content=json.dumps(result), media_type="application/json")
