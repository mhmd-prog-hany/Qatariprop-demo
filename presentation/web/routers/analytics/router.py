"""
presentation/web/routers/analytics/router.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Analytics & Reporting Router — Feature 1.
"""
from __future__ import annotations

import json
from datetime import date, datetime

from fastapi import Depends, Request
from fastapi.responses import HTMLResponse, Response
from fastapi.templating import Jinja2Templates
from pathlib import Path

from presentation.web.deps import get_container, get_current_user
from infrastructure.container import Container

TEMPLATES_DIR = Path(__file__).parent.parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

from fastapi import APIRouter
router = APIRouter(prefix="/analytics", tags=["analytics"])


def _year_from_request(request: Request) -> int:
    try:
        return int(request.query_params.get("year", datetime.now().year))
    except (ValueError, TypeError):
        return datetime.now().year


@router.get("/", response_class=HTMLResponse)
async def analytics_dashboard(
    request: Request,
    current_user=Depends(get_current_user),
    container: Container = Depends(get_container),
):
    if hasattr(current_user, "headers"):
        return current_user

    year = _year_from_request(request)
    svc = container.analytics_service
    today = date.today()
    year_start = today.replace(month=1, day=1)

    kpis = svc.executive_kpis()
    rev_trend = svc.monthly_revenue_trend(year)
    rev_vs_exp = svc.revenue_vs_expenses(year)
    occupancy = svc.occupancy_trend(12)
    payment_dist = svc.payment_status_distribution(year)
    top_props = svc.property_performance(year_start, today, limit=8)
    financial = svc.financial_summary(year_start, today)
    cashflow = svc.cashflow_analysis(year)
    maint = svc.maintenance_analytics(year_start, today)
    tenant_stats = svc.tenant_analytics()

    return templates.TemplateResponse(
        request=request,
        name="analytics/dashboard.html",
        context={
            "current_user": current_user,
            "year": year,
            "kpis": kpis,
            "rev_trend_json": json.dumps(rev_trend),
            "rev_vs_exp_json": json.dumps(rev_vs_exp),
            "occupancy_json": json.dumps(occupancy),
            "payment_dist_json": json.dumps(payment_dist),
            "top_props_json": json.dumps(top_props),
            "financial": financial,
            "cashflow_json": json.dumps(cashflow),
            "maint": maint,
            "tenant_stats": tenant_stats,
            "available_years": list(
                range(datetime.now().year, datetime.now().year - 5, -1)
            ),
        },
    )


@router.get("/api/kpis", response_class=Response)
async def api_kpis(
    current_user=Depends(get_current_user),
    container: Container = Depends(get_container),
):
    if hasattr(current_user, "headers"):
        return current_user
    kpis = container.analytics_service.executive_kpis()
    return Response(content=json.dumps(kpis), media_type="application/json")


@router.get("/api/revenue-trend", response_class=Response)
async def api_revenue_trend(
    request: Request,
    current_user=Depends(get_current_user),
    container: Container = Depends(get_container),
):
    if hasattr(current_user, "headers"):
        return current_user
    year = _year_from_request(request)
    data = container.analytics_service.monthly_revenue_trend(year)
    return Response(content=json.dumps(data), media_type="application/json")


@router.get("/api/cashflow", response_class=Response)
async def api_cashflow(
    request: Request,
    current_user=Depends(get_current_user),
    container: Container = Depends(get_container),
):
    if hasattr(current_user, "headers"):
        return current_user
    year = _year_from_request(request)
    data = container.analytics_service.cashflow_analysis(year)
    return Response(content=json.dumps(data), media_type="application/json")


@router.get("/api/export/excel", response_class=Response)
async def export_analytics_excel(
    request: Request,
    current_user=Depends(get_current_user),
    container: Container = Depends(get_container),
):
    """Export analytics summary to Excel."""
    if hasattr(current_user, "headers"):
        return current_user

    year = _year_from_request(request)
    today = date.today()
    year_start = today.replace(month=1, day=1)

    svc = container.analytics_service
    export_svc = container.bulk_export_service
    data = export_svc.export_payments(year_start, today)

    # BUGFIX: `svc` (analytics_service) was previously computed and then
    # never used — the export only contained the raw payments sheet with
    # no financial summary. We now append a "Summary" sheet built from
    # the analytics service's financial_summary() so the export actually
    # reflects analytics, not just a raw payments dump.
    try:
        import io
        import openpyxl

        summary = svc.financial_summary(year_start, today)
        wb = openpyxl.load_workbook(io.BytesIO(data))
        ws = wb.create_sheet("Summary")
        ws.append(["Metric", "Value"])
        for key, value in summary.items():
            ws.append([key, str(value)])
        buf = io.BytesIO()
        wb.save(buf)
        data = buf.getvalue()
    except Exception:
        # Never let summary-sheet enrichment break the export download
        logger = __import__("logging").getLogger(__name__)
        logger.exception("[Analytics] Failed to append summary sheet to export")

    filename = f"analytics-report-{year}.xlsx"
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
