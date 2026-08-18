"""
presentation/web/routers/crm/router.py
========================================
QatariProp Phase 16 — CRM & Revenue Operations Router.
ADDITIVE — mounts at /crm/* and /api/v1/crm/*.
Zero modifications to any existing router.

Endpoints:
  GET/POST  /crm/leads                  Lead list & create
  GET       /crm/leads/{id}             Lead detail / 360° view
  PATCH     /crm/leads/{id}             Lead update
  POST      /crm/leads/{id}/status      Change status
  POST      /crm/leads/{id}/contact     Record contact attempt
  POST      /crm/leads/{id}/note        Add note
  POST      /crm/leads/{id}/convert     Convert to prospect/tenant
  GET       /crm/leads/{id}/timeline    Activity timeline
  GET       /crm/leads/{id}/score       Score history

  GET/POST  /crm/prospects              Prospect list & create
  GET       /crm/prospects/{id}         Prospect detail
  PATCH     /crm/prospects/{id}/stage   Advance stage
  POST      /crm/prospects/{id}/viewing Schedule viewing
  POST      /crm/viewings/{id}/complete Complete viewing
  POST      /crm/prospects/{id}/negotiate Add negotiation round

  GET       /crm/pipelines              List pipelines
  POST      /crm/pipelines              Create pipeline
  GET       /crm/pipelines/{id}/board   Kanban board
  POST      /crm/pipelines/{id}/cards   Add card
  PATCH     /crm/cards/{id}/move        Move card (drag-drop)
  GET       /crm/pipelines/{id}/velocity Velocity analytics

  GET/POST  /crm/tasks                  Task list & create
  PATCH     /crm/tasks/{id}/complete    Complete task
  PATCH     /crm/tasks/{id}/escalate    Escalate task

  GET       /crm/forecasts              Revenue forecasts
  POST      /crm/forecasts/compute      Compute forecast

  GET       /crm/analytics/dashboard    Executive dashboard
  GET       /crm/analytics/funnel       Funnel analysis
  GET       /crm/analytics/lost         Lost opportunity analysis
  GET       /crm/analytics/sources      Source attribution
  GET       /crm/analytics/agents       Agent performance

  HTML templates for full browser UI (Jinja2/HTMX)
"""
from __future__ import annotations

import json
import logging
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from pathlib import Path
from sqlalchemy.orm import Session

from infrastructure.database.base import SessionFactory
from infrastructure.crm.crm_service import (
    CRMAuditService,
    CRMAnalyticsService,
    CRMTaskService,
    ConversionService,
    ForecastingService,
    LeadCreateDTO,
    LeadScoringEngine,
    LeadService,
    LeadUpdateDTO,
    PipelineService,
    ProspectService,
    SourceAttributionService,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/crm", tags=["Phase16-CRM"])

TEMPLATES_DIR = Path(__file__).parent.parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


# 
# Dependency helpers
# 

def get_db() -> Session:
    db = SessionFactory()
    try:
        yield db
    finally:
        db.close()


def _owner_id(request: Request) -> int:
    """Extract owner_id from session (mirrors existing auth pattern)."""
    user = request.session.get("user", {})
    uid = (
        request.session.get("owner_id")
        or request.session.get("user_id")
        or user.get("id")
    )
    if not uid:
        raise HTTPException(status_code=401, detail="غير مصرح")
    return int(uid)


def _svcs(db: Session) -> dict:
    audit = CRMAuditService(db)
    lead_svc = LeadService(db)
    scoring = LeadScoringEngine(db)
    prospect_svc = ProspectService(db)
    pipeline_svc = PipelineService(db)
    forecast_svc = ForecastingService(db)
    task_svc = CRMTaskService(db)
    analytics_svc = CRMAnalyticsService(db)
    source_svc = SourceAttributionService(db)
    conversion_svc = ConversionService(db, lead_svc, prospect_svc, audit)
    return dict(
        db=db, audit=audit, lead=lead_svc, scoring=scoring,
        prospect=prospect_svc, pipeline=pipeline_svc,
        forecast=forecast_svc, task=task_svc,
        analytics=analytics_svc, source=source_svc,
        conversion=conversion_svc,
    )


# 
# LEAD ENDPOINTS
# 

def _lead_to_dict(l) -> dict:
    return {
        "id": l.id,
        "full_name": l.full_name,
        "company_name": l.company_name,
        "primary_phone": l.primary_phone,
        "primary_email": l.primary_email,
        "status": l.status,
        "source": l.source,
        "temperature": getattr(l, "temperature", None),
        "intent": getattr(l, "intent", None),
        "score": getattr(l, "score", None),
        "created_at": l.created_at.isoformat() if getattr(l, "created_at", None) else None,
    }


@router.get("/api/leads", response_class=JSONResponse)
async def api_leads_list(
    request: Request,
    status: str | None = Query(None),
    source: str | None = Query(None),
    search: str | None = Query(None),
    page: int = Query(1, ge=1),
    db: Session = Depends(get_db),
):
    owner_id = _owner_id(request)
    s = _svcs(db)
    leads, total = s["lead"].list(owner_id, status=status, source=source, search=search, page=page, page_size=25)
    return JSONResponse({
        "items": [_lead_to_dict(l) for l in leads],
        "total": total, "page": page,
        "statuses": list(s["lead"].VALID_STATUSES),
    })


@router.post("/api/leads", response_class=JSONResponse)
async def api_leads_create(request: Request, db: Session = Depends(get_db)):
    owner_id = _owner_id(request)
    body = await request.json()
    s = _svcs(db)
    dto = LeadCreateDTO(
        owner_id=owner_id,
        full_name=body.get("full_name", ""),
        primary_phone=body.get("primary_phone", ""),
        primary_email=body.get("primary_email", ""),
        company_name=body.get("company_name", ""),
        source=body.get("source", "manual"),
        intent=body.get("intent", "rent"),
    )
    lead = s["lead"].create(dto, s["audit"])
    db.commit()
    return JSONResponse(_lead_to_dict(lead))


@router.post("/api/leads/{lead_id}/status", response_class=JSONResponse)
async def api_leads_status(lead_id: int, request: Request, db: Session = Depends(get_db)):
    owner_id = _owner_id(request)
    body = await request.json()
    s = _svcs(db)
    from infrastructure.database.models.crm_models import LeadORM
    lead = db.query(LeadORM).filter_by(id=lead_id, owner_id=owner_id).first()
    if not lead:
        return JSONResponse({"error": "not found"}, status_code=404)
    s["lead"].change_status(lead, body.get("status", lead.status), performed_by=owner_id, audit_svc=s["audit"])
    db.commit()
    return JSONResponse(_lead_to_dict(lead))


@router.get("/leads", response_class=HTMLResponse, name="crm_leads_list")
async def leads_list(
    request: Request,
    db: Session = Depends(get_db),
    status: str | None = Query(None),
    source: str | None = Query(None),
    temperature: str | None = Query(None),
    agent_id: int | None = Query(None),
    search: str | None = Query(None),
    page: int = Query(1, ge=1),
):
    owner_id = _owner_id(request)
    s = _svcs(db)
    leads, total = s["lead"].list(
        owner_id, status=status, source=source,
        temperature=temperature, agent_id=agent_id,
        search=search, page=page, page_size=25,
    )
    # Quick counts for filter chips
    all_leads, _ = s["lead"].list(owner_id, page=1, page_size=9999)
    status_counts: dict[str, int] = {}
    for l in all_leads:
        status_counts[l.status] = status_counts.get(l.status, 0) + 1

    return templates.TemplateResponse(request, "crm/leads_list.html", {
        "request": request,
        "leads": leads,
        "total": total,
        "page": page,
        "page_size": 25,
        "filter_status": status,
        "filter_source": source,
        "filter_temperature": temperature,
        "filter_search": search or "",
        "status_counts": status_counts,
    })


@router.get("/leads/new", response_class=HTMLResponse, name="crm_lead_new_form")
async def lead_new_form(request: Request):
    _owner_id(request)
    return templates.TemplateResponse(request, "crm/lead_form.html", {
        "request": request, "lead": None, "mode": "create",
    })


@router.post("/leads/new", response_class=HTMLResponse, name="crm_lead_create")
async def lead_create(
    request: Request,
    db: Session = Depends(get_db),
    full_name: str = Form(...),
    primary_phone: str = Form(""),
    primary_whatsapp: str = Form(""),
    primary_email: str = Form(""),
    company_name: str = Form(""),
    source: str = Form("manual"),
    source_detail: str = Form(""),
    intent: str = Form("rent"),
    budget_min: str = Form(""),
    budget_max: str = Form(""),
    notes: str = Form(""),
    tags: str = Form(""),
    segment: str = Form(""),
    category: str = Form(""),
    estimated_deal_value: str = Form("0"),
):
    owner_id = _owner_id(request)
    s = _svcs(db)

    dto = LeadCreateDTO(
        owner_id=owner_id,
        full_name=full_name,
        primary_phone=primary_phone,
        primary_whatsapp=primary_whatsapp,
        primary_email=primary_email,
        company_name=company_name,
        source=source,
        source_detail=source_detail,
        intent=intent,
        budget_min=Decimal(budget_min) if budget_min.strip() else None,
        budget_max=Decimal(budget_max) if budget_max.strip() else None,
        notes=notes,
        tags=[t.strip() for t in tags.split(",") if t.strip()],
        segment=segment,
        category=category,
        estimated_deal_value=Decimal(estimated_deal_value) if estimated_deal_value.strip() else Decimal("0"),
    )
    lead = s["lead"].create(dto, audit_svc=s["audit"])
    s["scoring"].recalculate(lead, trigger="new_lead")
    db.commit()
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url=f"/crm/leads/{lead.id}", status_code=303)


@router.get("/leads/{lead_id}", response_class=HTMLResponse, name="crm_lead_detail")
async def lead_detail(
    request: Request,
    lead_id: int,
    db: Session = Depends(get_db),
):
    owner_id = _owner_id(request)
    s = _svcs(db)
    lead = s["lead"].get(lead_id, owner_id)
    if not lead:
        raise HTTPException(status_code=404, detail="العميل المحتمل غير موجود")

    timeline = s["lead"].get_timeline(lead_id, owner_id)
    contacts = s["lead"].get_contacts(lead_id)
    tasks, _ = s["task"].list_tasks(owner_id, lead_id=lead_id, page=1, page_size=50)
    audit_trail = s["audit"].get_lead_history(lead_id, owner_id)
    score_history = (
        db.query(__import__(
            "infrastructure.database.models.crm_models", fromlist=["LeadScoreEventORM"]
        ).LeadScoreEventORM)
        .filter_by(lead_id=lead_id)
        .order_by(__import__(
            "infrastructure.database.models.crm_models", fromlist=["LeadScoreEventORM"]
        ).LeadScoreEventORM.created_at.desc())
        .limit(20)
        .all()
    )

    # Tags / districts
    tags = json.loads(lead.tags_json or "[]")
    districts = json.loads(lead.preferred_districts_json or "[]")
    prop_types = json.loads(lead.property_types_json or "[]")

    return templates.TemplateResponse(request, "crm/lead_detail.html", {
        "request": request,
        "lead": lead,
        "timeline": timeline,
        "contacts": contacts,
        "tasks": tasks,
        "audit_trail": audit_trail[:20],
        "score_history": score_history,
        "tags": tags,
        "districts": districts,
        "prop_types": prop_types,
    })


@router.post("/leads/{lead_id}/status", name="crm_lead_status_change")
async def lead_status_change(
    request: Request,
    lead_id: int,
    db: Session = Depends(get_db),
    new_status: str = Form(...),
    reason: str = Form(""),
):
    owner_id = _owner_id(request)
    s = _svcs(db)
    lead = s["lead"].get(lead_id, owner_id)
    if not lead:
        raise HTTPException(status_code=404)
    s["lead"].change_status(lead, new_status, reason=reason,
                             performed_by=owner_id, audit_svc=s["audit"])
    s["scoring"].recalculate(lead, trigger="status_change")
    db.commit()
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url=f"/crm/leads/{lead_id}", status_code=303)


@router.post("/leads/{lead_id}/note", name="crm_lead_add_note")
async def lead_add_note(
    request: Request,
    lead_id: int,
    db: Session = Depends(get_db),
    note_text: str = Form(...),
):
    owner_id = _owner_id(request)
    s = _svcs(db)
    lead = s["lead"].get(lead_id, owner_id)
    if not lead:
        raise HTTPException(status_code=404)
    s["lead"].add_note(lead, note_text, user_id=owner_id)
    db.commit()
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url=f"/crm/leads/{lead_id}#timeline", status_code=303)


@router.post("/leads/{lead_id}/contact", name="crm_lead_record_contact")
async def lead_record_contact(
    request: Request,
    lead_id: int,
    db: Session = Depends(get_db),
    channel: str = Form("call"),
    outcome: str = Form(""),
):
    owner_id = _owner_id(request)
    s = _svcs(db)
    lead = s["lead"].get(lead_id, owner_id)
    if not lead:
        raise HTTPException(status_code=404)
    s["lead"].record_contact_attempt(lead, channel, outcome=outcome, user_id=owner_id)
    s["scoring"].recalculate(lead, trigger="contact_attempt")
    db.commit()
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url=f"/crm/leads/{lead_id}", status_code=303)


@router.post("/leads/{lead_id}/convert", name="crm_lead_convert")
async def lead_convert(
    request: Request,
    lead_id: int,
    db: Session = Depends(get_db),
    convert_to: str = Form("prospect"),
    tenant_id: str = Form(""),
    contract_id: str = Form(""),
):
    owner_id = _owner_id(request)
    s = _svcs(db)
    lead = s["lead"].get(lead_id, owner_id)
    if not lead:
        raise HTTPException(status_code=404)

    from fastapi.responses import RedirectResponse
    if convert_to == "prospect":
        prospect = s["conversion"].lead_to_prospect(lead)
        db.commit()
        return RedirectResponse(url=f"/crm/prospects/{prospect.id}", status_code=303)
    elif convert_to == "tenant" and tenant_id.strip():
        s["conversion"].lead_to_tenant_direct(
            lead,
            int(tenant_id),
            int(contract_id) if contract_id.strip() else None,
        )
        db.commit()
    return RedirectResponse(url=f"/crm/leads/{lead_id}", status_code=303)


@router.post("/leads/{lead_id}/score", name="crm_lead_rescore")
async def lead_rescore(
    request: Request,
    lead_id: int,
    db: Session = Depends(get_db),
):
    owner_id = _owner_id(request)
    s = _svcs(db)
    lead = s["lead"].get(lead_id, owner_id)
    if not lead:
        raise HTTPException(status_code=404)
    evt = s["scoring"].recalculate(lead, trigger="manual")
    db.commit()
    return JSONResponse({"score": evt.score_after, "temperature": evt.temperature_after})


# 
# PROSPECT ENDPOINTS
# 

@router.get("/prospects", response_class=HTMLResponse, name="crm_prospects_list")
async def prospects_list(
    request: Request,
    db: Session = Depends(get_db),
    stage: str | None = Query(None),
    page: int = Query(1, ge=1),
):
    owner_id = _owner_id(request)
    from infrastructure.database.models.crm_models import ProspectORM
    q = db.query(ProspectORM).filter_by(owner_id=owner_id)
    if stage:
        q = q.filter_by(stage=stage)
    total = q.count()
    prospects = q.order_by(ProspectORM.created_at.desc()).offset((page - 1) * 25).limit(25).all()
    return templates.TemplateResponse(request, "crm/prospects_list.html", {
        "request": request,
        "prospects": prospects,
        "total": total,
        "page": page,
        "filter_stage": stage,
    })


@router.get("/prospects/{prospect_id}", response_class=HTMLResponse, name="crm_prospect_detail")
async def prospect_detail(
    request: Request,
    prospect_id: int,
    db: Session = Depends(get_db),
):
    owner_id = _owner_id(request)
    from infrastructure.database.models.crm_models import ProspectORM
    prospect = db.query(ProspectORM).filter_by(id=prospect_id, owner_id=owner_id).first()
    if not prospect:
        raise HTTPException(status_code=404)
    s = _svcs(db)
    viewings = s["prospect"].get_viewings(prospect_id)
    negotiations = s["prospect"].get_negotiations(prospect_id)
    lead = s["lead"].get(prospect.lead_id, owner_id)
    timeline = s["lead"].get_timeline(prospect.lead_id, owner_id) if lead else []
    budget_history = json.loads(prospect.budget_history_json or "[]")
    return templates.TemplateResponse(request, "crm/prospect_detail.html", {
        "request": request,
        "prospect": prospect,
        "lead": lead,
        "viewings": viewings,
        "negotiations": negotiations,
        "timeline": timeline,
        "budget_history": budget_history,
    })


@router.post("/prospects/{prospect_id}/stage", name="crm_prospect_advance_stage")
async def prospect_advance_stage(
    request: Request,
    prospect_id: int,
    db: Session = Depends(get_db),
    new_stage: str = Form(...),
    notes: str = Form(""),
):
    owner_id = _owner_id(request)
    from infrastructure.database.models.crm_models import ProspectORM
    prospect = db.query(ProspectORM).filter_by(id=prospect_id, owner_id=owner_id).first()
    if not prospect:
        raise HTTPException(status_code=404)
    s = _svcs(db)
    s["prospect"].advance_stage(prospect, new_stage, notes=notes)
    db.commit()
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url=f"/crm/prospects/{prospect_id}", status_code=303)


@router.post("/prospects/{prospect_id}/viewing", name="crm_prospect_schedule_viewing")
async def schedule_viewing(
    request: Request,
    prospect_id: int,
    db: Session = Depends(get_db),
    property_id: int = Form(...),
    scheduled_at: str = Form(...),
    duration_minutes: int = Form(60),
):
    owner_id = _owner_id(request)
    from infrastructure.database.models.crm_models import ProspectORM
    prospect = db.query(ProspectORM).filter_by(id=prospect_id, owner_id=owner_id).first()
    if not prospect:
        raise HTTPException(status_code=404)
    s = _svcs(db)
    scheduled_dt = datetime.fromisoformat(scheduled_at)
    s["prospect"].schedule_viewing(prospect, property_id, scheduled_dt,
                                    duration_minutes=duration_minutes)
    db.commit()
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url=f"/crm/prospects/{prospect_id}", status_code=303)


@router.post("/viewings/{viewing_id}/complete", name="crm_viewing_complete")
async def complete_viewing(
    request: Request,
    viewing_id: int,
    db: Session = Depends(get_db),
    interest_level: int = Form(3),
    client_feedback: str = Form(""),
    agent_feedback: str = Form(""),
):
    owner_id = _owner_id(request)
    from infrastructure.database.models.crm_models import ViewingORM
    viewing = db.query(ViewingORM).filter_by(id=viewing_id, owner_id=owner_id).first()
    if not viewing:
        raise HTTPException(status_code=404)
    s = _svcs(db)
    s["prospect"].complete_viewing(viewing, interest_level, client_feedback, agent_feedback)
    if viewing.lead_id:
        lead = s["lead"].get(viewing.lead_id, owner_id)
        if lead:
            lead.status = "viewing_completed"
            s["scoring"].recalculate(lead, trigger="viewing_completed")
    db.commit()
    from fastapi.responses import RedirectResponse
    return RedirectResponse(
        url=f"/crm/prospects/{viewing.prospect_id}" if viewing.prospect_id else "/crm/leads",
        status_code=303,
    )


# 
# PIPELINE / KANBAN ENDPOINTS
# 

@router.get("/pipelines", response_class=HTMLResponse, name="crm_pipelines_list")
async def pipelines_list(
    request: Request,
    db: Session = Depends(get_db),
):
    owner_id = _owner_id(request)
    s = _svcs(db)
    pipelines = s["pipeline"].list_pipelines(owner_id)
    return templates.TemplateResponse(request, "crm/pipelines_list.html", {
        "request": request, "pipelines": pipelines,
    })


@router.post("/pipelines/new", name="crm_pipeline_create")
async def pipeline_create(
    request: Request,
    db: Session = Depends(get_db),
    name: str = Form(...),
    name_ar: str = Form(""),
    pipeline_type: str = Form("rental"),
    description: str = Form(""),
):
    owner_id = _owner_id(request)
    s = _svcs(db)
    pipeline = s["pipeline"].create_pipeline(owner_id, name, name_ar, pipeline_type, description)
    db.commit()
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url=f"/crm/pipelines/{pipeline.id}/board", status_code=303)


@router.get("/pipelines/{pipeline_id}/board", response_class=HTMLResponse, name="crm_kanban_board")
async def kanban_board(
    request: Request,
    pipeline_id: int,
    db: Session = Depends(get_db),
):
    owner_id = _owner_id(request)
    s = _svcs(db)
    # Refresh staleness
    s["pipeline"].refresh_staleness(owner_id)
    board = s["pipeline"].get_board(pipeline_id, owner_id)
    if not board:
        raise HTTPException(status_code=404)
    all_pipelines = s["pipeline"].list_pipelines(owner_id)
    return templates.TemplateResponse(request, "crm/kanban_board.html", {
        "request": request,
        "board": board,
        "pipeline_id": pipeline_id,
        "all_pipelines": all_pipelines,
    })


@router.post("/pipelines/{pipeline_id}/cards", name="crm_card_add")
async def card_add(
    request: Request,
    pipeline_id: int,
    db: Session = Depends(get_db),
    stage_id: int = Form(...),
    title: str = Form(...),
    lead_id: str = Form(""),
    deal_value: str = Form("0"),
    probability_pct: int = Form(20),
    expected_close_date: str = Form(""),
):
    owner_id = _owner_id(request)
    s = _svcs(db)
    close_date = date.fromisoformat(expected_close_date) if expected_close_date.strip() else None
    s["pipeline"].add_card(
        pipeline_id, stage_id, owner_id, title,
        lead_id=int(lead_id) if lead_id.strip() else None,
        deal_value=Decimal(deal_value) if deal_value.strip() else Decimal("0"),
        probability_pct=probability_pct,
        expected_close_date=close_date,
    )
    db.commit()
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url=f"/crm/pipelines/{pipeline_id}/board", status_code=303)


@router.post("/cards/{card_id}/move", name="crm_card_move")
async def card_move(
    request: Request,
    card_id: int,
    db: Session = Depends(get_db),
    to_stage_id: int = Form(...),
    position: int = Form(0),
):
    owner_id = _owner_id(request)
    from infrastructure.database.models.crm_models import PipelineCardORM
    card = db.query(PipelineCardORM).filter_by(id=card_id, owner_id=owner_id).first()
    if not card:
        raise HTTPException(status_code=404)
    s = _svcs(db)
    s["pipeline"].move_card(card, to_stage_id, position=position, moved_by=owner_id)
    db.commit()
    return JSONResponse({"ok": True, "stage_id": to_stage_id})


@router.get("/pipelines/{pipeline_id}/velocity", response_class=HTMLResponse)
async def pipeline_velocity(
    request: Request,
    pipeline_id: int,
    db: Session = Depends(get_db),
):
    owner_id = _owner_id(request)
    s = _svcs(db)
    velocity = s["pipeline"].get_velocity_report(pipeline_id, owner_id)
    return templates.TemplateResponse(request, "crm/pipeline_velocity.html", {
        "request": request,
        "velocity": velocity,
        "pipeline_id": pipeline_id,
    })


# 
# TASK ENDPOINTS
# 

@router.get("/tasks", response_class=HTMLResponse, name="crm_tasks_list")
async def tasks_list(
    request: Request,
    db: Session = Depends(get_db),
    status: str | None = Query(None),
    task_type: str | None = Query(None),
    priority: str | None = Query(None),
    overdue_only: bool = Query(False),
    page: int = Query(1, ge=1),
):
    owner_id = _owner_id(request)
    s = _svcs(db)
    # Check SLA breaches first
    s["task"].check_sla_breaches(owner_id)
    tasks, total = s["task"].list_tasks(
        owner_id, status=status, task_type=task_type,
        priority=priority, overdue_only=overdue_only,
        page=page, page_size=25,
    )
    return templates.TemplateResponse(request, "crm/tasks_list.html", {
        "request": request,
        "tasks": tasks,
        "total": total,
        "page": page,
        "filter_status": status,
        "filter_type": task_type,
        "filter_priority": priority,
        "overdue_only": overdue_only,
    })


@router.post("/tasks/new", name="crm_task_create")
async def task_create(
    request: Request,
    db: Session = Depends(get_db),
    task_type: str = Form(...),
    title: str = Form(...),
    description: str = Form(""),
    priority: str = Form("normal"),
    due_at: str = Form(""),
    lead_id: str = Form(""),
    assigned_to: str = Form(""),
):
    owner_id = _owner_id(request)
    s = _svcs(db)
    due_dt = datetime.fromisoformat(due_at) if due_at.strip() else None
    s["task"].create(
        owner_id=owner_id,
        task_type=task_type,
        title=title,
        description=description,
        priority=priority,
        due_at=due_dt,
        lead_id=int(lead_id) if lead_id.strip() else None,
        assigned_to=int(assigned_to) if assigned_to.strip() else None,
        created_by=owner_id,
    )
    db.commit()
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url="/crm/tasks", status_code=303)


@router.post("/tasks/{task_id}/complete", name="crm_task_complete")
async def task_complete(
    request: Request,
    task_id: int,
    db: Session = Depends(get_db),
    outcome: str = Form(""),
):
    owner_id = _owner_id(request)
    from infrastructure.database.models.crm_models import CRMTaskORM
    task = db.query(CRMTaskORM).filter_by(id=task_id, owner_id=owner_id).first()
    if not task:
        raise HTTPException(status_code=404)
    s = _svcs(db)
    s["task"].complete(task, outcome=outcome)
    db.commit()
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url="/crm/tasks", status_code=303)


@router.post("/tasks/{task_id}/escalate", name="crm_task_escalate")
async def task_escalate(
    request: Request,
    task_id: int,
    db: Session = Depends(get_db),
    to_user_id: int = Form(...),
    reason: str = Form(""),
):
    owner_id = _owner_id(request)
    from infrastructure.database.models.crm_models import CRMTaskORM
    task = db.query(CRMTaskORM).filter_by(id=task_id, owner_id=owner_id).first()
    if not task:
        raise HTTPException(status_code=404)
    s = _svcs(db)
    s["task"].escalate(task, to_user_id, reason=reason)
    db.commit()
    return JSONResponse({"ok": True})


# 
# FORECAST ENDPOINTS
# 

@router.get("/forecasts", response_class=HTMLResponse, name="crm_forecasts")
async def forecasts_view(
    request: Request,
    db: Session = Depends(get_db),
    period_type: str | None = Query(None),
):
    owner_id = _owner_id(request)
    s = _svcs(db)
    forecasts = s["forecast"].list_forecasts(owner_id, period_type=period_type)
    # Compute current month if no monthly forecast yet
    today = date.today()
    return templates.TemplateResponse(request, "crm/forecasts.html", {
        "request": request,
        "forecasts": forecasts,
        "filter_period_type": period_type,
        "current_year": today.year,
        "current_month": today.month,
        "current_quarter": (today.month - 1) // 3 + 1,
    })


@router.post("/forecasts/compute", name="crm_forecast_compute")
async def forecast_compute(
    request: Request,
    db: Session = Depends(get_db),
    period_type: str = Form("monthly"),
    year: int = Form(...),
    month: int = Form(1),
    quarter: int = Form(1),
    pipeline_id: str = Form(""),
):
    owner_id = _owner_id(request)
    s = _svcs(db)
    pid = int(pipeline_id) if pipeline_id.strip() else None
    if period_type == "monthly":
        fc = s["forecast"].compute_monthly(owner_id, year, month, pipeline_id=pid)
    elif period_type == "quarterly":
        fc = s["forecast"].compute_quarterly(owner_id, year, quarter, pipeline_id=pid)
    else:
        s["forecast"].compute_annual(owner_id, year)
    db.commit()
    from fastapi.responses import RedirectResponse
    return RedirectResponse(url="/crm/forecasts", status_code=303)


# 
# ANALYTICS ENDPOINTS
# 

@router.get("/analytics/dashboard", response_class=HTMLResponse, name="crm_analytics_dashboard")
async def analytics_dashboard(
    request: Request,
    db: Session = Depends(get_db),
):
    owner_id = _owner_id(request)
    s = _svcs(db)
    today = date.today()
    snap = s["analytics"].snapshot_daily(owner_id, snap_date=today)
    db.commit()
    funnel = s["analytics"].funnel_report(owner_id)
    lost_analysis = s["analytics"].lost_analysis(owner_id)
    source_ranking = s["source"].source_ranking(owner_id, days=30)
    due_followups = s["lead"].get_due_followups(owner_id, hours_ahead=24)
    forecasts = s["forecast"].list_forecasts(owner_id, period_type="monthly")
    return templates.TemplateResponse(request, "crm/analytics_dashboard.html", {
        "request": request,
        "snap": snap,
        "funnel": funnel,
        "lost_analysis": lost_analysis,
        "source_ranking": source_ranking,
        "due_followups": due_followups,
        "forecasts": forecasts[:6],
    })


@router.get("/analytics/sources", response_class=HTMLResponse, name="crm_source_attribution")
async def source_attribution(
    request: Request,
    db: Session = Depends(get_db),
    days: int = Query(30),
):
    owner_id = _owner_id(request)
    s = _svcs(db)
    ranking = s["source"].source_ranking(owner_id, days=days)
    # Rebuild today's metrics
    s["source"].rebuild_metrics_for_date(owner_id, date.today())
    db.commit()
    return templates.TemplateResponse(request, "crm/source_attribution.html", {
        "request": request,
        "ranking": ranking,
        "days": days,
    })


@router.get("/analytics/agents", response_class=HTMLResponse, name="crm_agent_performance")
async def agent_performance(
    request: Request,
    db: Session = Depends(get_db),
):
    owner_id = _owner_id(request)
    from infrastructure.database.models.crm_models import AgentPerformanceMetricORM
    from sqlalchemy import func, desc
    rows = (
        db.query(
            AgentPerformanceMetricORM.agent_id,
            func.sum(AgentPerformanceMetricORM.leads_assigned).label("leads"),
            func.sum(AgentPerformanceMetricORM.deals_won).label("won"),
            func.sum(AgentPerformanceMetricORM.revenue_generated).label("revenue"),
            func.avg(AgentPerformanceMetricORM.win_rate_pct).label("win_rate"),
        )
        .filter_by(owner_id=owner_id)
        .group_by(AgentPerformanceMetricORM.agent_id)
        .order_by(desc("revenue"))
        .all()
    )
    return templates.TemplateResponse(request, "crm/agent_performance.html", {
        "request": request,
        "agent_rows": rows,
    })


@router.get("/analytics/funnel", response_class=HTMLResponse, name="crm_funnel")
async def funnel_view(
    request: Request,
    db: Session = Depends(get_db),
):
    owner_id = _owner_id(request)
    s = _svcs(db)
    funnel = s["analytics"].funnel_report(owner_id)
    return templates.TemplateResponse(request, "crm/funnel.html", {
        "request": request, "funnel": funnel,
    })


# 
# REST API sub-router  (/api/v1/crm/*)
# 

api_router = APIRouter(prefix="/api/v1/crm", tags=["Phase16-CRM-API"])


@api_router.get("/leads")
async def api_v1_leads_list(
    request: Request,
    db: Session = Depends(get_db),
    status: str | None = Query(None),
    source: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, le=100),
):
    owner_id = _owner_id(request)
    s = _svcs(db)
    leads, total = s["lead"].list(owner_id, status=status, source=source,
                                    page=page, page_size=page_size)
    return {
        "total": total, "page": page, "page_size": page_size,
        "leads": [_lead_to_dict(l) for l in leads],
    }


@api_router.get("/leads/{lead_id}")
async def api_lead_get(request: Request, lead_id: int, db: Session = Depends(get_db)):
    owner_id = _owner_id(request)
    s = _svcs(db)
    lead = s["lead"].get(lead_id, owner_id)
    if not lead:
        raise HTTPException(status_code=404)
    return _lead_to_dict(lead, full=True)


@api_router.post("/leads/{lead_id}/score")
async def api_lead_score(request: Request, lead_id: int, db: Session = Depends(get_db)):
    owner_id = _owner_id(request)
    s = _svcs(db)
    lead = s["lead"].get(lead_id, owner_id)
    if not lead:
        raise HTTPException(status_code=404)
    evt = s["scoring"].recalculate(lead, trigger="api")
    db.commit()
    return {"score": evt.score_after, "temperature": evt.temperature_after,
            "factors": {
                "budget": evt.factor_budget,
                "property_match": evt.factor_property_match,
                "engagement": evt.factor_engagement,
                "response_speed": evt.factor_response_speed,
                "comm_frequency": evt.factor_comm_frequency,
                "viewing_attendance": evt.factor_viewing_attendance,
                "agent_feedback": evt.factor_agent_feedback,
                "ai_boost": evt.factor_ai_boost,
            }}


@api_router.get("/pipelines/{pipeline_id}/board")
async def api_board(request: Request, pipeline_id: int, db: Session = Depends(get_db)):
    owner_id = _owner_id(request)
    s = _svcs(db)
    return s["pipeline"].get_board(pipeline_id, owner_id)


@api_router.get("/analytics/summary")
async def api_analytics_summary(request: Request, db: Session = Depends(get_db)):
    owner_id = _owner_id(request)
    s = _svcs(db)
    snap = s["analytics"].snapshot_daily(owner_id)
    db.commit()
    return {
        "leads_total": snap.leads_total,
        "leads_won": snap.leads_won,
        "leads_lost": snap.leads_lost,
        "pipeline_weighted_value": float(snap.pipeline_weighted_value),
        "revenue_actual": float(snap.revenue_actual),
        "win_rate_pct": float(snap.win_rate_pct),
        "conversion_rate_pct": float(snap.conversion_rate_pct),
        "source_breakdown": json.loads(snap.source_breakdown_json),
        "temperature_breakdown": json.loads(snap.temperature_breakdown_json),
    }


def _lead_to_dict(lead: Any, full: bool = False) -> dict:
    d: dict = {
        "id": lead.id,
        "full_name": lead.full_name,
        "status": lead.status,
        "source": lead.source,
        "temperature": lead.temperature,
        "score": lead.score,
        "priority": lead.priority,
        "primary_phone": lead.primary_phone,
        "primary_email": lead.primary_email,
        "estimated_deal_value": float(lead.estimated_deal_value),
        "probability_pct": lead.probability_pct,
        "created_at": lead.created_at.isoformat() if lead.created_at else None,
    }
    if full:
        d.update({
            "company_name": lead.company_name,
            "intent": lead.intent,
            "budget_min": float(lead.budget_min) if lead.budget_min else None,
            "budget_max": float(lead.budget_max) if lead.budget_max else None,
            "notes": lead.notes,
            "tags": json.loads(lead.tags_json or "[]"),
            "preferred_districts": json.loads(lead.preferred_districts_json or "[]"),
            "contact_attempts": lead.contact_attempts,
            "last_contacted_at": lead.last_contacted_at.isoformat() if lead.last_contacted_at else None,
            "next_follow_up_at": lead.next_follow_up_at.isoformat() if lead.next_follow_up_at else None,
            "ai_summary": lead.ai_summary,
            "ai_next_action": lead.ai_next_action,
        })
    return d
