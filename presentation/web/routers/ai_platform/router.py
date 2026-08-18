"""
presentation/web/routers/ai_platform/router.py
===============================================
Enterprise AI Intelligence Platform — Web Router
"""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from infrastructure.container import Container
from presentation.web.deps import get_container, get_current_user

#  Fix #1: Billing enforcement + Fix #3: AI rate limiting 
try:
    from infrastructure.billing.enforcement import (
        require_active_subscription,
        require_ai_budget,
    )
    from infrastructure.security.saas_security import require_ai_rate_limit
    _SAAS_GUARDS_AVAILABLE = True
except ImportError:
    _SAAS_GUARDS_AVAILABLE = False
    require_active_subscription = require_ai_budget = require_ai_rate_limit = None

TEMPLATES = Jinja2Templates(directory=str(Path(__file__).parent.parent.parent / "templates"))
router = APIRouter(prefix="/ai-platform", tags=["AI Platform"])


def _check(user):
    if isinstance(user, RedirectResponse):
        return user
    return None


#  Dashboard 

@router.get("", response_class=HTMLResponse)
async def ai_dashboard(
    request: Request,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if (r := _check(current_user)): return r
    ai = container.ai_platform_service
    cfg = ai.get_or_create_config(current_user.id)
    advisories = ai.get_portfolio_advisories(current_user.id, limit=5)
    usage = ai.get_usage_stats(current_user.id, days=30)
    forecasts = ai.get_vacancy_forecasts(current_user.id, limit=5)
    analyses = ai.get_rental_analyses(current_user.id, limit=5)
    return TEMPLATES.TemplateResponse(request, "ai_platform/dashboard.html", {
        "user": current_user,
        "config": cfg,
        "advisories": advisories,
        "usage": usage,
        "forecasts": forecasts,
        "analyses": analyses,
    })


#  Settings 

@router.get("/settings", response_class=HTMLResponse)
async def ai_settings(
    request: Request,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if (r := _check(current_user)): return r
    cfg = container.ai_platform_service.get_or_create_config(current_user.id)
    return TEMPLATES.TemplateResponse(request, "ai_platform/settings.html", {
        "user": current_user, "config": cfg,
    })


@router.post("/settings", response_class=HTMLResponse)
async def ai_settings_save(
    request: Request,
    provider: str = Form("openai"),
    model_name: str = Form("gpt-4o"),
    api_key: str = Form(""),
    endpoint_url: str = Form(""),
    azure_deployment: str = Form(""),
    max_tokens: int = Form(4096),
    monthly_token_budget: int = Form(500000),
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if (r := _check(current_user)): return r
    updates: dict = {
        "provider": provider,
        "model_name": model_name,
        "max_tokens": max_tokens,
        "monthly_token_budget": monthly_token_budget,
    }
    if api_key and api_key != "••••••••":
        updates["api_key_encrypted"] = api_key
    if endpoint_url:
        updates["endpoint_url"] = endpoint_url
    if azure_deployment:
        updates["azure_deployment"] = azure_deployment
    container.ai_platform_service.update_config(current_user.id, **updates)
    request.session["flash"] = "تم حفظ إعدادات الذكاء الاصطناعي بنجاح"
    return RedirectResponse("/ai-platform/settings", status_code=303)


#  Rental Intelligence 

@router.get("/rental-intelligence", response_class=HTMLResponse)
async def rental_intelligence(
    request: Request,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if (r := _check(current_user)): return r
    props, _ = container.property_service.list_properties(current_user, page=1, page_size=200)
    analyses = container.ai_platform_service.get_rental_analyses(current_user.id, limit=20)
    return TEMPLATES.TemplateResponse(request, "ai_platform/rental_intelligence.html", {
        "user": current_user,
        "properties": props,
        "analyses": analyses,
    })


@router.post("/rental-intelligence/analyze", response_class=HTMLResponse)
async def run_rental_analysis(
    request: Request,
    property_id: int = Form(0),
    district: str = Form(""),
    property_category: str = Form("apartment"),
    bedrooms: int = Form(1),
    area_sqm: float = Form(80.0),
    amenities: str = Form(""),
    current_rent: float = Form(0),
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
    # Fix #1 + Fix #3: rate limit → subscription check → budget check
    _rl=Depends(require_ai_rate_limit) if _SAAS_GUARDS_AVAILABLE else None,
    _sub=Depends(require_active_subscription) if _SAAS_GUARDS_AVAILABLE else None,
    _budget=Depends(require_ai_budget) if _SAAS_GUARDS_AVAILABLE else None,
):
    if (r := _check(current_user)): return r
    amenity_list = [a.strip() for a in amenities.split(",") if a.strip()]
    analysis = container.ai_platform_service.analyze_rental_price(
        owner_id=current_user.id,
        district=district or "Doha",
        property_category=property_category,
        bedrooms=bedrooms,
        area_sqm=area_sqm,
        amenities=amenity_list,
        current_rent=current_rent if current_rent else None,
        property_id=property_id if property_id else None,
    )
    return RedirectResponse(f"/ai-platform/rental-intelligence/{analysis.id}", status_code=303)


@router.get("/rental-intelligence/{analysis_id}", response_class=HTMLResponse)
async def rental_analysis_detail(
    request: Request,
    analysis_id: int,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if (r := _check(current_user)): return r
    from infrastructure.database.models.enterprise_expansion_models import AIRentalAnalysisORM
    analysis = container.session.query(AIRentalAnalysisORM).filter_by(
        id=analysis_id, owner_id=current_user.id
    ).first()
    if not analysis:
        return RedirectResponse("/ai-platform/rental-intelligence", status_code=303)
    return TEMPLATES.TemplateResponse(request, "ai_platform/rental_analysis_detail.html", {
        "user": current_user, "analysis": analysis,
    })


#  Vacancy Forecasting 

@router.get("/vacancy-forecast", response_class=HTMLResponse)
async def vacancy_forecast_page(
    request: Request,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if (r := _check(current_user)): return r
    props, _ = container.property_service.list_properties(current_user, page=1, page_size=200)
    forecasts = container.ai_platform_service.get_vacancy_forecasts(current_user.id, limit=20)
    return TEMPLATES.TemplateResponse(request, "ai_platform/vacancy_forecast.html", {
        "user": current_user, "properties": props, "forecasts": forecasts,
    })


@router.post("/vacancy-forecast/run", response_class=HTMLResponse)
async def run_vacancy_forecast(
    request: Request,
    property_id: int = Form(0),
    forecast_months: int = Form(6),
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
    _rl=Depends(require_ai_rate_limit) if _SAAS_GUARDS_AVAILABLE else None,
    _sub=Depends(require_active_subscription) if _SAAS_GUARDS_AVAILABLE else None,
    _budget=Depends(require_ai_budget) if _SAAS_GUARDS_AVAILABLE else None,
):
    if (r := _check(current_user)): return r
    # Fetch property details
    prop = None
    if property_id:
        prop = container.property_service.get_property(current_user, property_id)
    
    forecast = container.ai_platform_service.forecast_vacancy(
        owner_id=current_user.id,
        property_id=property_id if property_id else None,
        property_name=prop.name if prop else "Portfolio",
        district=prop.zone if prop and prop.zone else "Doha",
        property_type=prop.property_type if prop else "apartment",
        current_rent=float(prop.monthly_rent_amount) if prop else 0,
        occupancy_history=[],
        lease_history=[],
        forecast_months=forecast_months,
    )
    return RedirectResponse("/ai-platform/vacancy-forecast", status_code=303)


#  Portfolio Advisor 

@router.get("/portfolio-advisor", response_class=HTMLResponse)
async def portfolio_advisor(
    request: Request,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if (r := _check(current_user)): return r
    advisories = container.ai_platform_service.get_portfolio_advisories(current_user.id, limit=20)
    return TEMPLATES.TemplateResponse(request, "ai_platform/portfolio_advisor.html", {
        "user": current_user, "advisories": advisories,
    })


@router.post("/portfolio-advisor/generate", response_class=HTMLResponse)
async def generate_portfolio_advisory(
    request: Request,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
    _rl=Depends(require_ai_rate_limit) if _SAAS_GUARDS_AVAILABLE else None,
    _sub=Depends(require_active_subscription) if _SAAS_GUARDS_AVAILABLE else None,
    _budget=Depends(require_ai_budget) if _SAAS_GUARDS_AVAILABLE else None,
):
    if (r := _check(current_user)): return r
    # Build portfolio summary from real data
    props, total_props = container.property_service.list_properties(current_user, page=1, page_size=200)
    portfolio_summary = {
        "total_properties": total_props,
        "property_types": {},
        "districts": {},
        "rent_range": {"min": None, "max": None},
        "avg_rent_qar": 0,
    }
    rents = []
    for p in props:
        t = p.property_type
        portfolio_summary["property_types"][t] = portfolio_summary["property_types"].get(t, 0) + 1
        z = p.zone or "Unknown"
        portfolio_summary["districts"][z] = portfolio_summary["districts"].get(z, 0) + 1
        if p.monthly_rent_amount:
            rents.append(float(p.monthly_rent_amount))
    if rents:
        portfolio_summary["rent_range"] = {"min": min(rents), "max": max(rents)}
        portfolio_summary["avg_rent_qar"] = round(sum(rents) / len(rents), 2)

    container.ai_platform_service.generate_portfolio_advisory(current_user.id, portfolio_summary)
    return RedirectResponse("/ai-platform/portfolio-advisor", status_code=303)


@router.post("/portfolio-advisor/{advisory_id}/dismiss", response_class=JSONResponse)
async def dismiss_advisory(
    advisory_id: int,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    ok = container.ai_platform_service.dismiss_advisory(current_user.id, advisory_id)
    return JSONResponse({"success": ok})


#  AI Copilot 

@router.get("/api/sessions", response_class=JSONResponse)
async def api_list_copilot_sessions(
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    sessions = container.ai_platform_service.get_copilot_sessions(current_user.id)
    return JSONResponse([
        {
            "id": s.id,
            "session_type": s.session_type,
            "title": getattr(s, "title", None) or s.session_type,
            "created_at": s.created_at.isoformat() if getattr(s, "created_at", None) else None,
        }
        for s in sessions
    ])


@router.post("/api/sessions/new", response_class=JSONResponse)
async def api_new_copilot_session(
    request: Request,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    body = await request.json()
    session_type = body.get("session_type", "general")
    s = container.ai_platform_service.create_copilot_session(current_user.id, session_type=session_type)
    return JSONResponse({"id": s.id, "session_type": s.session_type})


@router.get("/api/sessions/{session_id}/messages", response_class=JSONResponse)
async def api_get_copilot_messages(
    session_id: int,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    s = container.ai_platform_service.get_copilot_session(current_user.id, session_id)
    if not s:
        return JSONResponse({"error": "not found"}, status_code=404)
    return JSONResponse([
        {
            "role": m.role,
            "content": m.content,
            "created_at": m.created_at.isoformat() if getattr(m, "created_at", None) else None,
        }
        for m in s.messages
    ])


@router.get("/copilot", response_class=HTMLResponse)
async def copilot_page(
    request: Request,
    session_id: int | None = None,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if (r := _check(current_user)): return r
    ai = container.ai_platform_service
    sessions = ai.get_copilot_sessions(current_user.id)
    active_session = None
    messages = []
    if session_id:
        active_session = ai.get_copilot_session(current_user.id, session_id)
        if active_session:
            messages = active_session.messages

    return TEMPLATES.TemplateResponse(request, "ai_platform/copilot.html", {
        "user": current_user,
        "sessions": sessions,
        "active_session": active_session,
        "messages": messages,
        "session_id": session_id,
    })


@router.post("/copilot/session/new", response_class=HTMLResponse)
async def new_copilot_session(
    request: Request,
    session_type: str = Form("general"),
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if (r := _check(current_user)): return r
    s = container.ai_platform_service.create_copilot_session(current_user.id, session_type=session_type)
    return RedirectResponse(f"/ai-platform/copilot?session_id={s.id}", status_code=303)


@router.post("/copilot/{session_id}/chat", response_class=JSONResponse)
async def copilot_chat(
    session_id: int,
    request: Request,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
    _rl=Depends(require_ai_rate_limit) if _SAAS_GUARDS_AVAILABLE else None,
    _sub=Depends(require_active_subscription) if _SAAS_GUARDS_AVAILABLE else None,
    _budget=Depends(require_ai_budget) if _SAAS_GUARDS_AVAILABLE else None,
):
    if isinstance(current_user, RedirectResponse):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    body = await request.json()
    msg_text = body.get("message", "").strip()
    if not msg_text:
        return JSONResponse({"error": "Empty message"}, status_code=400)
    try:
        response_msg = container.ai_platform_service.copilot_chat(
            current_user.id, session_id, msg_text
        )
        return JSONResponse({
            "content": response_msg.content,
            "tokens": response_msg.total_tokens,
            "model": response_msg.model_used,
        })
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, status_code=500)


#  Usage Analytics 

@router.get("/usage", response_class=HTMLResponse)
async def ai_usage(
    request: Request,
    days: int = 30,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if (r := _check(current_user)): return r
    stats = container.ai_platform_service.get_usage_stats(current_user.id, days=days)
    return TEMPLATES.TemplateResponse(request, "ai_platform/usage.html", {
        "user": current_user, "stats": stats, "days": days,
    })
