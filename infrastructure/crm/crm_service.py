"""
infrastructure/crm/crm_service.py
===================================
QatariProp Phase 16 — Enterprise CRM Service.
ADDITIVE — does not touch any existing service.

Provides:
  LeadService          16A  Lead CRUD, status transitions, contact management
  LeadScoringEngine    16H  Dynamic scoring (0-100) + temperature assignment
  ProspectService      16C  Prospect journey, viewings, negotiations
  PipelineService      16D  Pipeline/stage/card management, Kanban drag-drop
  ForecastingService   16E  Revenue forecast computation
  CRMTaskService       16F  Tasks, SLA, escalations
  ActivityTimelineService 16G 360° timeline
  SourceAttributionService 16B Source metrics aggregation
  ConversionService    16I  Lead → Prospect → Tenant/Contract
  CRMAnalyticsService  16J  Executive KPI snapshots
  CRMAuditService      16L  Immutable audit trail
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, and_, or_, desc, select
from sqlalchemy.orm import Session

from infrastructure.database.models.crm_models import (
    AgentPerformanceMetricORM,
    CRMAIExtensionORM,
    CRMAnalyticsSnapshotORM,
    CRMAuditLogORM,
    CRMTaskORM,
    LeadActivityORM,
    LeadContactORM,
    LeadORM,
    LeadScoreEventORM,
    LeadSourceMetricORM,
    NegotiationORM,
    PipelineCardORM,
    PipelineCardStageHistoryORM,
    PipelineORM,
    PipelineStageORM,
    ProspectORM,
    RevenueForecastORM,
    ViewingORM,
)

logger = logging.getLogger(__name__)


# 
# Helpers
# 

def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _today() -> date:
    return datetime.now(UTC).date()


# 
# 16A — Lead Service
# 

@dataclass
class LeadCreateDTO:
    owner_id: int
    full_name: str
    primary_phone: str = ""
    primary_whatsapp: str = ""
    primary_email: str = ""
    company_name: str = ""
    nationality: str = ""
    source: str = "manual"
    source_detail: str = ""
    source_campaign: str = ""
    intent: str = "rent"
    budget_min: Decimal | None = None
    budget_max: Decimal | None = None
    bedrooms_min: int | None = None
    bedrooms_max: int | None = None
    move_in_date: date | None = None
    preferred_districts: list[str] = field(default_factory=list)
    property_types: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    segment: str = ""
    category: str = ""
    notes: str = ""
    assigned_agent_id: int | None = None
    estimated_deal_value: Decimal = Decimal("0")
    extra_contacts: list[dict] = field(default_factory=list)


@dataclass
class LeadUpdateDTO:
    full_name: str | None = None
    primary_phone: str | None = None
    primary_whatsapp: str | None = None
    primary_email: str | None = None
    company_name: str | None = None
    intent: str | None = None
    budget_min: Decimal | None = None
    budget_max: Decimal | None = None
    notes: str | None = None
    tags: list[str] | None = None
    segment: str | None = None
    category: str | None = None
    priority: str | None = None
    assigned_agent_id: int | None = None
    estimated_deal_value: Decimal | None = None
    probability_pct: int | None = None
    expected_close_date: date | None = None
    next_follow_up_at: datetime | None = None
    preferred_districts: list[str] | None = None


class LeadService:
    """Lead Intelligence Engine — 16A."""

    VALID_STATUSES = (
        "new", "attempting_contact", "contacted", "qualified",
        "viewing_scheduled", "viewing_completed", "proposal_sent",
        "negotiation", "contract_review", "won", "lost", "dormant", "archived",
    )

    def __init__(self, session: Session) -> None:
        self._s = session

    #  CRUD 

    def create(self, dto: LeadCreateDTO, audit_svc: CRMAuditService | None = None) -> LeadORM:
        lead = LeadORM(
            owner_id=dto.owner_id,
            full_name=dto.full_name,
            primary_phone=dto.primary_phone,
            primary_whatsapp=dto.primary_whatsapp,
            primary_email=dto.primary_email,
            company_name=dto.company_name,
            nationality=dto.nationality,
            source=dto.source,
            source_detail=dto.source_detail,
            source_campaign=dto.source_campaign,
            intent=dto.intent,
            budget_min=dto.budget_min,
            budget_max=dto.budget_max,
            bedrooms_min=dto.bedrooms_min,
            bedrooms_max=dto.bedrooms_max,
            move_in_date=dto.move_in_date,
            preferred_districts_json=json.dumps(dto.preferred_districts, ensure_ascii=False),
            property_types_json=json.dumps(dto.property_types, ensure_ascii=False),
            tags_json=json.dumps(dto.tags, ensure_ascii=False),
            segment=dto.segment,
            category=dto.category,
            notes=dto.notes,
            assigned_agent_id=dto.assigned_agent_id,
            estimated_deal_value=dto.estimated_deal_value,
            status="new",
            temperature="cold",
            score=0,
        )
        self._s.add(lead)
        self._s.flush()

        # Extra contacts
        for c in dto.extra_contacts:
            self._s.add(LeadContactORM(
                lead_id=lead.id,
                contact_type=c.get("type", "phone"),
                value=c.get("value", ""),
                label=c.get("label", ""),
                is_primary=c.get("is_primary", False),
                is_whatsapp_enabled=c.get("whatsapp", False),
            ))

        # Initial activity
        self._add_activity(lead.id, dto.owner_id, "system",
                           subject="تم إنشاء العميل المحتمل",
                           body=f"المصدر: {dto.source}")

        if audit_svc:
            audit_svc.log(lead.id, dto.owner_id, "created", "lead", lead.id,
                          after={"status": "new", "source": dto.source})
        return lead

    def get(self, lead_id: int, owner_id: int) -> LeadORM | None:
        return self._s.query(LeadORM).filter_by(id=lead_id, owner_id=owner_id).first()

    def list(
        self,
        owner_id: int,
        status: str | None = None,
        source: str | None = None,
        agent_id: int | None = None,
        temperature: str | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[LeadORM], int]:
        q = self._s.query(LeadORM).filter(LeadORM.owner_id == owner_id)
        if status:
            q = q.filter(LeadORM.status == status)
        if source:
            q = q.filter(LeadORM.source == source)
        if agent_id:
            q = q.filter(LeadORM.assigned_agent_id == agent_id)
        if temperature:
            q = q.filter(LeadORM.temperature == temperature)
        if search:
            term = f"%{search}%"
            q = q.filter(or_(
                LeadORM.full_name.ilike(term),
                LeadORM.primary_phone.ilike(term),
                LeadORM.primary_email.ilike(term),
                LeadORM.company_name.ilike(term),
            ))
        total = q.count()
        leads = q.order_by(desc(LeadORM.created_at)).offset((page - 1) * page_size).limit(page_size).all()
        return leads, total

    def update(self, lead: LeadORM, dto: LeadUpdateDTO,
               audit_svc: CRMAuditService | None = None) -> LeadORM:
        before = {"status": lead.status, "score": lead.score}
        if dto.full_name is not None:
            lead.full_name = dto.full_name
        if dto.primary_phone is not None:
            lead.primary_phone = dto.primary_phone
        if dto.primary_whatsapp is not None:
            lead.primary_whatsapp = dto.primary_whatsapp
        if dto.primary_email is not None:
            lead.primary_email = dto.primary_email
        if dto.company_name is not None:
            lead.company_name = dto.company_name
        if dto.intent is not None:
            lead.intent = dto.intent
        if dto.budget_min is not None:
            lead.budget_min = dto.budget_min
        if dto.budget_max is not None:
            lead.budget_max = dto.budget_max
        if dto.notes is not None:
            lead.notes = dto.notes
        if dto.tags is not None:
            lead.tags_json = json.dumps(dto.tags, ensure_ascii=False)
        if dto.segment is not None:
            lead.segment = dto.segment
        if dto.category is not None:
            lead.category = dto.category
        if dto.priority is not None:
            lead.priority = dto.priority
        if dto.assigned_agent_id is not None:
            lead.assigned_agent_id = dto.assigned_agent_id
        if dto.estimated_deal_value is not None:
            lead.estimated_deal_value = dto.estimated_deal_value
        if dto.probability_pct is not None:
            lead.probability_pct = max(0, min(100, dto.probability_pct))
            lead.weighted_value = lead.estimated_deal_value * Decimal(str(lead.probability_pct)) / 100
        if dto.expected_close_date is not None:
            lead.expected_close_date = dto.expected_close_date
        if dto.next_follow_up_at is not None:
            lead.next_follow_up_at = dto.next_follow_up_at
        if dto.preferred_districts is not None:
            lead.preferred_districts_json = json.dumps(dto.preferred_districts, ensure_ascii=False)
        lead.updated_at = _now()
        if audit_svc:
            audit_svc.log(lead.id, lead.owner_id, "modified", "lead", lead.id,
                          before=before, after={"probability_pct": lead.probability_pct})
        return lead

    def change_status(self, lead: LeadORM, new_status: str,
                      reason: str = "",
                      performed_by: int | None = None,
                      audit_svc: CRMAuditService | None = None) -> LeadORM:
        if new_status not in self.VALID_STATUSES:
            raise ValueError(f"Invalid lead status: {new_status}")
        old_status = lead.status
        lead.previous_status = old_status
        lead.status = new_status
        lead.status_changed_at = _now()
        if new_status == "lost":
            lead.lost_reason = reason
        lead.updated_at = _now()

        self._add_activity(
            lead.id, lead.owner_id, "status_change",
            subject=f"تغيير الحالة: {old_status} ← {new_status}",
            body=reason,
        )
        if audit_svc:
            audit_svc.log(lead.id, lead.owner_id, "status_changed", "lead", lead.id,
                          before={"status": old_status}, after={"status": new_status},
                          performed_by=performed_by)
        return lead

    def add_note(self, lead: LeadORM, note_text: str, user_id: int) -> None:
        self._add_activity(lead.id, lead.owner_id, "note",
                           subject="ملاحظة",
                           body=note_text,
                           created_by=user_id)

    def record_contact_attempt(self, lead: LeadORM, channel: str,
                                outcome: str = "", user_id: int | None = None) -> None:
        lead.contact_attempts += 1
        lead.last_contacted_at = _now()
        if lead.status == "new":
            lead.status = "attempting_contact"
        self._add_activity(lead.id, lead.owner_id, channel,
                           subject=f"تواصل عبر: {channel}",
                           outcome=outcome,
                           created_by=user_id)

    def add_contact(self, lead: LeadORM, contact_type: str, value: str,
                    label: str = "", is_primary: bool = False) -> LeadContactORM:
        c = LeadContactORM(
            lead_id=lead.id,
            contact_type=contact_type,
            value=value,
            label=label,
            is_primary=is_primary,
            is_whatsapp_enabled=(contact_type == "whatsapp"),
        )
        self._s.add(c)
        return c

    def _add_activity(self, lead_id: int, owner_id: int, activity_type: str,
                      subject: str = "", body: str = "", outcome: str = "",
                      created_by: int | None = None,
                      metadata: dict | None = None) -> LeadActivityORM:
        act = LeadActivityORM(
            lead_id=lead_id,
            owner_id=owner_id,
            created_by_user_id=created_by,
            activity_type=activity_type,
            subject=subject,
            body=body,
            outcome=outcome,
            metadata_json=json.dumps(metadata or {}, ensure_ascii=False),
            occurred_at=_now(),
        )
        self._s.add(act)
        return act

    def get_timeline(self, lead_id: int, owner_id: int) -> list[LeadActivityORM]:
        return (
            self._s.query(LeadActivityORM)
            .filter_by(lead_id=lead_id, owner_id=owner_id)
            .order_by(desc(LeadActivityORM.occurred_at))
            .all()
        )

    def get_contacts(self, lead_id: int) -> list[LeadContactORM]:
        return (
            self._s.query(LeadContactORM)
            .filter_by(lead_id=lead_id)
            .order_by(LeadContactORM.is_primary.desc())
            .all()
        )

    def get_due_followups(self, owner_id: int, hours_ahead: int = 24) -> list[LeadORM]:
        cutoff = _now() + timedelta(hours=hours_ahead)
        return (
            self._s.query(LeadORM)
            .filter(
                LeadORM.owner_id == owner_id,
                LeadORM.next_follow_up_at <= cutoff,
                LeadORM.next_follow_up_at >= _now(),
                LeadORM.status.notin_(["won", "lost", "archived"]),
            )
            .order_by(LeadORM.next_follow_up_at)
            .all()
        )


# 
# 16H — Lead Scoring Engine
# 

SCORE_THRESHOLDS = {
    "cold": (0, 30),
    "warm": (31, 59),
    "hot":  (60, 84),
    "vip":  (85, 100),
}


class LeadScoringEngine:
    """
    Computes a 0-100 score from 8 weighted factors.
    Emits a LeadScoreEventORM for every recalculation.
    """

    WEIGHTS = {
        "budget":           15,
        "property_match":   15,
        "engagement":       20,
        "response_speed":   10,
        "comm_frequency":   10,
        "viewing_attendance": 15,
        "agent_feedback":   10,
        "ai_boost":          5,
    }

    def __init__(self, session: Session) -> None:
        self._s = session

    def recalculate(self, lead: LeadORM, trigger: str = "auto") -> LeadScoreEventORM:
        factors = self._compute_factors(lead)
        new_score = min(100, max(0, sum(factors.values())))
        new_temp = self._temperature(new_score)

        evt = LeadScoreEventORM(
            lead_id=lead.id,
            owner_id=lead.owner_id,
            score_before=lead.score,
            score_after=new_score,
            temperature_before=lead.temperature,
            temperature_after=new_temp,
            factor_budget=factors["budget"],
            factor_property_match=factors["property_match"],
            factor_engagement=factors["engagement"],
            factor_response_speed=factors["response_speed"],
            factor_comm_frequency=factors["comm_frequency"],
            factor_viewing_attendance=factors["viewing_attendance"],
            factor_agent_feedback=factors["agent_feedback"],
            factor_ai_boost=factors["ai_boost"],
            trigger=trigger,
        )
        self._s.add(evt)

        lead.score = new_score
        lead.temperature = new_temp
        lead.score_updated_at = _now()
        lead.weighted_value = (
            lead.estimated_deal_value * Decimal(str(lead.probability_pct)) / 100
        )
        return evt

    def _compute_factors(self, lead: LeadORM) -> dict[str, int]:
        f: dict[str, int] = {}

        # Budget factor — has defined budget?
        if lead.budget_min is not None and lead.budget_max is not None:
            f["budget"] = self.WEIGHTS["budget"]
        elif lead.budget_max is not None or lead.budget_min is not None:
            f["budget"] = self.WEIGHTS["budget"] // 2
        else:
            f["budget"] = 0

        # Property match — has district/type preferences?
        districts = json.loads(lead.preferred_districts_json or "[]")
        prop_types = json.loads(lead.property_types_json or "[]")
        if districts and prop_types:
            f["property_match"] = self.WEIGHTS["property_match"]
        elif districts or prop_types:
            f["property_match"] = self.WEIGHTS["property_match"] // 2
        else:
            f["property_match"] = 0

        # Engagement — based on activity count (recent 30 days)
        cutoff = _now() - timedelta(days=30)
        act_count = (
            self._s.query(func.count(LeadActivityORM.id))
            .filter(LeadActivityORM.lead_id == lead.id,
                    LeadActivityORM.occurred_at >= cutoff)
            .scalar() or 0
        )
        if act_count >= 5:
            f["engagement"] = self.WEIGHTS["engagement"]
        elif act_count >= 2:
            f["engagement"] = int(self.WEIGHTS["engagement"] * 0.6)
        elif act_count >= 1:
            f["engagement"] = int(self.WEIGHTS["engagement"] * 0.3)
        else:
            f["engagement"] = 0

        # Response speed — last contact within 24h?
        if lead.last_contacted_at:
            hours_since = (_now() - lead.last_contacted_at).total_seconds() / 3600
            if hours_since < 2:
                f["response_speed"] = self.WEIGHTS["response_speed"]
            elif hours_since < 24:
                f["response_speed"] = int(self.WEIGHTS["response_speed"] * 0.6)
            elif hours_since < 72:
                f["response_speed"] = int(self.WEIGHTS["response_speed"] * 0.3)
            else:
                f["response_speed"] = 0
        else:
            f["response_speed"] = 0

        # Communication frequency — contact_attempts
        ca = lead.contact_attempts
        if ca >= 5:
            f["comm_frequency"] = self.WEIGHTS["comm_frequency"]
        elif ca >= 3:
            f["comm_frequency"] = int(self.WEIGHTS["comm_frequency"] * 0.7)
        elif ca >= 1:
            f["comm_frequency"] = int(self.WEIGHTS["comm_frequency"] * 0.4)
        else:
            f["comm_frequency"] = 0

        # Viewing attendance
        completed_viewings = (
            self._s.query(func.count(ViewingORM.id))
            .filter_by(lead_id=lead.id, status="completed")
            .scalar() or 0
        )
        if completed_viewings >= 2:
            f["viewing_attendance"] = self.WEIGHTS["viewing_attendance"]
        elif completed_viewings == 1:
            f["viewing_attendance"] = int(self.WEIGHTS["viewing_attendance"] * 0.6)
        else:
            f["viewing_attendance"] = 0

        # Agent feedback / status progression proxy
        quality_map = {"A": 10, "B": 7, "C": 4, "D": 1}
        f["agent_feedback"] = quality_map.get(lead.quality_grade, 4)

        # AI boost — has ai_summary populated
        f["ai_boost"] = self.WEIGHTS["ai_boost"] if lead.ai_summary else 0

        return f

    @staticmethod
    def _temperature(score: int) -> str:
        for temp, (lo, hi) in SCORE_THRESHOLDS.items():
            if lo <= score <= hi:
                return temp
        return "cold"


# 
# 16C — Prospect & Journey Service
# 

class ProspectService:
    """Manages the qualified-buyer journey: prospect → viewing → contract."""

    def __init__(self, session: Session) -> None:
        self._s = session

    def create_from_lead(self, lead: LeadORM,
                          audit_svc: CRMAuditService | None = None) -> ProspectORM:
        prospect = ProspectORM(
            owner_id=lead.owner_id,
            lead_id=lead.id,
            assigned_agent_id=lead.assigned_agent_id,
            budget_min=lead.budget_min,
            budget_max=lead.budget_max,
            budget_history_json=json.dumps([{
                "date": _now().isoformat(),
                "min": float(lead.budget_min or 0),
                "max": float(lead.budget_max or 0),
                "note": "تحويل من عميل محتمل",
            }]),
        )
        self._s.add(prospect)
        self._s.flush()

        # Link back
        lead.prospect_id = prospect.id
        lead.converted_to = "prospect"
        lead.converted_at = _now()

        if audit_svc:
            audit_svc.log(lead.id, lead.owner_id, "converted", "lead", lead.id,
                          after={"converted_to": "prospect", "prospect_id": prospect.id})
        return prospect

    def advance_stage(self, prospect: ProspectORM, new_stage: str,
                      notes: str = "") -> ProspectORM:
        prospect.stage = new_stage
        prospect.stage_entered_at = _now()
        if notes:
            prospect.notes = (prospect.notes + "\n" + notes).strip()
        return prospect

    def schedule_viewing(self, prospect: ProspectORM, property_id: int,
                          scheduled_at: datetime,
                          agent_id: int | None = None,
                          duration_minutes: int = 60) -> ViewingORM:
        viewing = ViewingORM(
            owner_id=prospect.owner_id,
            lead_id=prospect.lead_id,
            prospect_id=prospect.id,
            assigned_agent_id=agent_id or prospect.assigned_agent_id,
            property_id=property_id,
            scheduled_at=scheduled_at,
            duration_minutes=duration_minutes,
        )
        self._s.add(viewing)
        prospect.stage = "viewing"
        return viewing

    def complete_viewing(self, viewing: ViewingORM,
                          interest_level: int = 3,
                          client_feedback: str = "",
                          agent_feedback: str = "") -> ViewingORM:
        viewing.status = "completed"
        viewing.completed_at = _now()
        viewing.interest_level = max(1, min(5, interest_level))
        viewing.client_feedback = client_feedback
        viewing.agent_feedback = agent_feedback
        return viewing

    def add_negotiation_round(self, prospect: ProspectORM,
                               offer_amount: Decimal | None = None,
                               counter_amount: Decimal | None = None,
                               notes: str = "") -> NegotiationORM:
        round_num = (
            self._s.query(func.count(NegotiationORM.id))
            .filter_by(prospect_id=prospect.id)
            .scalar() or 0
        ) + 1
        neg = NegotiationORM(
            prospect_id=prospect.id,
            owner_id=prospect.owner_id,
            round_number=round_num,
            offer_amount=offer_amount,
            counter_amount=counter_amount,
            notes=notes,
        )
        self._s.add(neg)
        prospect.stage = "negotiation"
        return neg

    def update_budget(self, prospect: ProspectORM,
                       new_min: Decimal, new_max: Decimal, note: str = "") -> None:
        history = json.loads(prospect.budget_history_json or "[]")
        history.append({
            "date": _now().isoformat(),
            "min": float(new_min),
            "max": float(new_max),
            "note": note,
        })
        prospect.budget_history_json = json.dumps(history, ensure_ascii=False)
        prospect.budget_min = new_min
        prospect.budget_max = new_max

    def get_viewings(self, prospect_id: int) -> list[ViewingORM]:
        return (
            self._s.query(ViewingORM)
            .filter_by(prospect_id=prospect_id)
            .order_by(desc(ViewingORM.scheduled_at))
            .all()
        )

    def get_negotiations(self, prospect_id: int) -> list[NegotiationORM]:
        return (
            self._s.query(NegotiationORM)
            .filter_by(prospect_id=prospect_id)
            .order_by(NegotiationORM.round_number)
            .all()
        )


# 
# 16D — Pipeline Service
# 

# Default stage templates per pipeline type
DEFAULT_STAGES: dict[str, list[dict]] = {
    "rental": [
        {"name": "جديد", "name_ar": "جديد", "position": 0, "color": "#64748b", "probability_default": 10},
        {"name": "تواصل", "name_ar": "تواصل", "position": 1, "color": "#3b82f6", "probability_default": 20},
        {"name": "معاينة مجدولة", "name_ar": "معاينة مجدولة", "position": 2, "color": "#8b5cf6", "probability_default": 35},
        {"name": "معاينة مكتملة", "name_ar": "معاينة مكتملة", "position": 3, "color": "#f59e0b", "probability_default": 50},
        {"name": "تفاوض", "name_ar": "تفاوض", "position": 4, "color": "#f97316", "probability_default": 70},
        {"name": "عقد", "name_ar": "عقد", "position": 5, "color": "#22c55e", "probability_default": 90, "is_closed_won": True},
        {"name": "خسارة", "name_ar": "خسارة", "position": 6, "color": "#ef4444", "probability_default": 0, "is_closed_lost": True},
    ],
    "sales": [
        {"name": "مؤهل", "name_ar": "مؤهل", "position": 0, "color": "#64748b", "probability_default": 20},
        {"name": "اهتمام", "name_ar": "اهتمام", "position": 1, "color": "#3b82f6", "probability_default": 30},
        {"name": "معاينة", "name_ar": "معاينة", "position": 2, "color": "#8b5cf6", "probability_default": 45},
        {"name": "عرض سعر", "name_ar": "عرض سعر", "position": 3, "color": "#f59e0b", "probability_default": 60},
        {"name": "تفاوض", "name_ar": "تفاوض", "position": 4, "color": "#f97316", "probability_default": 75},
        {"name": "حجز", "name_ar": "حجز", "position": 5, "color": "#06b6d4", "probability_default": 85},
        {"name": "مكتمل", "name_ar": "مكتمل", "position": 6, "color": "#22c55e", "probability_default": 100, "is_closed_won": True},
        {"name": "ملغي", "name_ar": "ملغي", "position": 7, "color": "#ef4444", "probability_default": 0, "is_closed_lost": True},
    ],
}
DEFAULT_STAGES["commercial"] = DEFAULT_STAGES["rental"]
DEFAULT_STAGES["luxury"] = DEFAULT_STAGES["sales"]


class PipelineService:
    """Enterprise Sales Pipeline — Kanban board, drag-drop, velocity analytics."""

    def __init__(self, session: Session) -> None:
        self._s = session

    def create_pipeline(self, owner_id: int, name: str, name_ar: str = "",
                         pipeline_type: str = "rental",
                         description: str = "") -> PipelineORM:
        pipeline = PipelineORM(
            owner_id=owner_id,
            name=name,
            name_ar=name_ar,
            pipeline_type=pipeline_type,
            description=description,
        )
        self._s.add(pipeline)
        self._s.flush()

        # Seed default stages
        for stage_def in DEFAULT_STAGES.get(pipeline_type, DEFAULT_STAGES["rental"]):
            self._s.add(PipelineStageORM(
                pipeline_id=pipeline.id,
                name=stage_def["name"],
                name_ar=stage_def.get("name_ar", stage_def["name"]),
                position=stage_def["position"],
                color=stage_def.get("color", "#8B1A1A"),
                probability_default=stage_def.get("probability_default", 20),
                is_closed_won=stage_def.get("is_closed_won", False),
                is_closed_lost=stage_def.get("is_closed_lost", False),
            ))
        return pipeline

    def list_pipelines(self, owner_id: int, active_only: bool = True) -> list[PipelineORM]:
        q = self._s.query(PipelineORM).filter_by(owner_id=owner_id)
        if active_only:
            q = q.filter_by(is_active=True)
        return q.order_by(PipelineORM.display_order).all()

    def get_board(self, pipeline_id: int, owner_id: int) -> dict:
        """Return the full Kanban board as a structured dict."""
        pipeline = self._s.query(PipelineORM).filter_by(
            id=pipeline_id, owner_id=owner_id
        ).first()
        if not pipeline:
            return {}

        board: dict = {
            "pipeline": {
                "id": pipeline.id,
                "name": pipeline.name,
                "name_ar": pipeline.name_ar,
                "type": pipeline.pipeline_type,
            },
            "stages": [],
        }

        for stage in sorted(pipeline.stages, key=lambda s: s.position):
            cards = (
                self._s.query(PipelineCardORM)
                .filter_by(stage_id=stage.id)
                .order_by(PipelineCardORM.position_in_stage)
                .all()
            )
            board["stages"].append({
                "id": stage.id,
                "name": stage.name,
                "name_ar": stage.name_ar,
                "color": stage.color,
                "position": stage.position,
                "is_closed_won": stage.is_closed_won,
                "is_closed_lost": stage.is_closed_lost,
                "cards": [self._card_dict(c) for c in cards],
                "total_value": sum(float(c.deal_value) for c in cards),
                "card_count": len(cards),
            })

        return board

    def add_card(self, pipeline_id: int, stage_id: int, owner_id: int,
                  title: str, lead_id: int | None = None,
                  deal_value: Decimal = Decimal("0"),
                  probability_pct: int = 20,
                  agent_id: int | None = None,
                  expected_close_date: date | None = None) -> PipelineCardORM:
        pos = (
            self._s.query(func.count(PipelineCardORM.id))
            .filter_by(stage_id=stage_id)
            .scalar() or 0
        )
        card = PipelineCardORM(
            owner_id=owner_id,
            pipeline_id=pipeline_id,
            stage_id=stage_id,
            lead_id=lead_id,
            assigned_agent_id=agent_id,
            title=title,
            deal_value=deal_value,
            probability_pct=probability_pct,
            weighted_value=deal_value * Decimal(str(probability_pct)) / 100,
            expected_close_date=expected_close_date,
            position_in_stage=pos,
        )
        self._s.add(card)
        self._s.flush()
        self._s.add(PipelineCardStageHistoryORM(
            card_id=card.id,
            from_stage_id=None,
            to_stage_id=stage_id,
        ))
        return card

    def move_card(self, card: PipelineCardORM, to_stage_id: int,
                   position: int = 0,
                   moved_by: int | None = None) -> PipelineCardORM:
        """Drag-and-drop: move card to a new stage."""
        from_stage_id = card.stage_id
        days_in = (_now() - card.stage_entered_at).days

        self._s.add(PipelineCardStageHistoryORM(
            card_id=card.id,
            from_stage_id=from_stage_id,
            to_stage_id=to_stage_id,
            moved_by_user_id=moved_by,
            days_in_from_stage=days_in,
        ))

        # Update probability from stage default
        stage = self._s.query(PipelineStageORM).get(to_stage_id)
        if stage:
            card.probability_pct = stage.probability_default
            card.weighted_value = card.deal_value * Decimal(str(stage.probability_default)) / 100

        card.stage_id = to_stage_id
        card.stage_entered_at = _now()
        card.days_in_stage = 0
        card.position_in_stage = position
        card.updated_at = _now()
        return card

    def refresh_staleness(self, owner_id: int, stale_days: int = 7) -> int:
        """Mark cards as stale if they haven't moved in N days."""
        cutoff = _now() - timedelta(days=stale_days)
        count = (
            self._s.query(PipelineCardORM)
            .filter(
                PipelineCardORM.owner_id == owner_id,
                PipelineCardORM.stage_entered_at <= cutoff,
                PipelineCardORM.is_stale == False,  # noqa: E712
            )
            .update({"is_stale": True, "updated_at": _now()})
        )
        return count

    def get_velocity_report(self, pipeline_id: int, owner_id: int) -> dict:
        """Pipeline velocity: avg days per stage, conversion ratios."""
        history = (
            self._s.query(PipelineCardStageHistoryORM)
            .join(PipelineCardORM,
                  PipelineCardStageHistoryORM.card_id == PipelineCardORM.id)
            .filter(PipelineCardORM.pipeline_id == pipeline_id,
                    PipelineCardORM.owner_id == owner_id)
            .all()
        )
        stage_days: dict[int, list[int]] = {}
        for h in history:
            if h.from_stage_id:
                stage_days.setdefault(h.from_stage_id, []).append(h.days_in_from_stage)

        report: dict[str, Any] = {}
        for stage_id, days_list in stage_days.items():
            stage = self._s.query(PipelineStageORM).get(stage_id)
            if stage:
                report[stage.name] = {
                    "avg_days": round(sum(days_list) / len(days_list), 1) if days_list else 0,
                    "total_transitions": len(days_list),
                }
        return report

    @staticmethod
    def _card_dict(card: PipelineCardORM) -> dict:
        return {
            "id": card.id,
            "title": card.title,
            "lead_id": card.lead_id,
            "deal_value": float(card.deal_value),
            "weighted_value": float(card.weighted_value),
            "probability_pct": card.probability_pct,
            "expected_close_date": card.expected_close_date.isoformat() if card.expected_close_date else None,
            "assigned_agent_id": card.assigned_agent_id,
            "days_in_stage": card.days_in_stage,
            "is_stale": card.is_stale,
            "position": card.position_in_stage,
        }


# 
# 16E — Revenue Forecasting Service
# 

class ForecastingService:
    """Computes and stores revenue forecasts (monthly/quarterly/annual)."""

    def __init__(self, session: Session) -> None:
        self._s = session

    def compute_monthly(self, owner_id: int, year: int, month: int,
                         pipeline_id: int | None = None,
                         agent_id: int | None = None) -> RevenueForecastORM:
        from calendar import monthrange
        start = date(year, month, 1)
        end = date(year, month, monthrange(year, month)[1])
        return self._compute(owner_id, "monthly", f"{year}-{month:02d}",
                              start, end, pipeline_id, agent_id)

    def compute_quarterly(self, owner_id: int, year: int, quarter: int,
                           pipeline_id: int | None = None) -> RevenueForecastORM:
        qmap = {1: (1, 3), 2: (4, 6), 3: (7, 9), 4: (10, 12)}
        start_m, end_m = qmap[quarter]
        from calendar import monthrange
        start = date(year, start_m, 1)
        end = date(year, end_m, monthrange(year, end_m)[1])
        return self._compute(owner_id, "quarterly", f"{year}-Q{quarter}",
                              start, end, pipeline_id, None)

    def compute_annual(self, owner_id: int, year: int) -> RevenueForecastORM:
        start = date(year, 1, 1)
        end = date(year, 12, 31)
        return self._compute(owner_id, "annual", str(year), start, end, None, None)

    def _compute(self, owner_id: int, period_type: str, period_label: str,
                  start: date, end: date, pipeline_id: int | None,
                  agent_id: int | None) -> RevenueForecastORM:
        q = self._s.query(PipelineCardORM).filter(
            PipelineCardORM.owner_id == owner_id,
        )
        if pipeline_id:
            q = q.filter(PipelineCardORM.pipeline_id == pipeline_id)
        if agent_id:
            q = q.filter(PipelineCardORM.assigned_agent_id == agent_id)

        cards = q.all()

        # Closed won (actual)
        won_stages = (
            self._s.query(PipelineStageORM.id)
            .filter_by(is_closed_won=True)
            .all()
        )
        won_ids = {s.id for s in won_stages}
        lost_stages = (
            self._s.query(PipelineStageORM.id)
            .filter_by(is_closed_lost=True)
            .all()
        )
        lost_ids = {s.id for s in lost_stages}

        won_in_period = [
            c for c in cards
            if c.stage_id in won_ids
            and c.expected_close_date
            and start <= c.expected_close_date <= end
        ]
        open_cards = [c for c in cards if c.stage_id not in won_ids and c.stage_id not in lost_ids]
        expected_in_period = [
            c for c in open_cards
            if c.expected_close_date and start <= c.expected_close_date <= end
        ]

        actual = sum(float(c.deal_value) for c in won_in_period)
        expected = sum(float(c.deal_value) for c in expected_in_period)
        weighted = sum(float(c.weighted_value) for c in expected_in_period)
        best = sum(float(c.deal_value) for c in expected_in_period if c.probability_pct >= 50)
        committed = sum(float(c.deal_value) for c in expected_in_period if c.probability_pct >= 80)

        # Upsert
        existing = (
            self._s.query(RevenueForecastORM)
            .filter_by(owner_id=owner_id, period_type=period_type,
                        period_label=period_label, pipeline_id=pipeline_id,
                        agent_id=agent_id)
            .first()
        )
        if existing:
            fc = existing
        else:
            fc = RevenueForecastORM(
                owner_id=owner_id,
                period_type=period_type,
                period_label=period_label,
                period_start=start,
                period_end=end,
                pipeline_id=pipeline_id,
                agent_id=agent_id,
            )
            self._s.add(fc)

        fc.expected_revenue = Decimal(str(round(expected, 2)))
        fc.probability_weighted_revenue = Decimal(str(round(weighted, 2)))
        fc.best_case_revenue = Decimal(str(round(best, 2)))
        fc.committed_revenue = Decimal(str(round(committed, 2)))
        fc.actual_revenue = Decimal(str(round(actual, 2)))
        fc.open_deals = len(open_cards)
        fc.won_deals = len(won_in_period)
        fc.lost_deals = len([c for c in cards if c.stage_id in lost_ids])
        fc.computed_at = _now()
        return fc

    def list_forecasts(self, owner_id: int, period_type: str | None = None) -> list[RevenueForecastORM]:
        q = self._s.query(RevenueForecastORM).filter_by(owner_id=owner_id)
        if period_type:
            q = q.filter_by(period_type=period_type)
        return q.order_by(desc(RevenueForecastORM.period_start)).all()


# 
# 16F — CRM Task Service
# 

class CRMTaskService:
    """Tasks, follow-ups, SLA monitoring, escalations."""

    SLA_HOURS: dict[str, int] = {
        "urgent":  2,
        "high":    8,
        "normal":  24,
        "low":     72,
    }

    def __init__(self, session: Session) -> None:
        self._s = session

    def create(self, owner_id: int, task_type: str, title: str,
                lead_id: int | None = None,
                assigned_to: int | None = None,
                created_by: int | None = None,
                priority: str = "normal",
                due_at: datetime | None = None,
                description: str = "") -> CRMTaskORM:
        sla_hours = self.SLA_HOURS.get(priority, 24)
        sla_breach = (due_at or _now() + timedelta(hours=sla_hours))
        task = CRMTaskORM(
            owner_id=owner_id,
            lead_id=lead_id,
            task_type=task_type,
            title=title,
            description=description,
            priority=priority,
            due_at=due_at or (_now() + timedelta(hours=sla_hours)),
            assigned_to_user_id=assigned_to,
            created_by_user_id=created_by,
            sla_breach_at=sla_breach,
        )
        self._s.add(task)
        return task

    def complete(self, task: CRMTaskORM, outcome: str = "") -> CRMTaskORM:
        task.status = "completed"
        task.completed_at = _now()
        task.outcome = outcome
        task.updated_at = _now()
        return task

    def escalate(self, task: CRMTaskORM, to_user_id: int,
                  reason: str = "") -> CRMTaskORM:
        task.status = "escalated"
        task.escalated_to_user_id = to_user_id
        task.description = (task.description + f"\nتصعيد: {reason}").strip()
        task.updated_at = _now()
        return task

    def check_sla_breaches(self, owner_id: int) -> list[CRMTaskORM]:
        """Mark overdue tasks and return them."""
        overdue = (
            self._s.query(CRMTaskORM)
            .filter(
                CRMTaskORM.owner_id == owner_id,
                CRMTaskORM.sla_breach_at <= _now(),
                CRMTaskORM.status.in_(["pending", "in_progress"]),
                CRMTaskORM.is_sla_breached == False,  # noqa: E712
            )
            .all()
        )
        for t in overdue:
            t.is_sla_breached = True
            t.status = "overdue"
        return overdue

    def list_tasks(self, owner_id: int,
                    status: str | None = None,
                    task_type: str | None = None,
                    assigned_to: int | None = None,
                    lead_id: int | None = None,
                    priority: str | None = None,
                    overdue_only: bool = False,
                    page: int = 1, page_size: int = 25) -> tuple[list[CRMTaskORM], int]:
        q = self._s.query(CRMTaskORM).filter_by(owner_id=owner_id)
        if status:
            q = q.filter_by(status=status)
        if task_type:
            q = q.filter_by(task_type=task_type)
        if assigned_to:
            q = q.filter_by(assigned_to_user_id=assigned_to)
        if lead_id:
            q = q.filter_by(lead_id=lead_id)
        if priority:
            q = q.filter_by(priority=priority)
        if overdue_only:
            q = q.filter(CRMTaskORM.due_at <= _now(),
                          CRMTaskORM.status.notin_(["completed", "cancelled"]))
        total = q.count()
        tasks = q.order_by(CRMTaskORM.due_at.asc()).offset((page - 1) * page_size).limit(page_size).all()
        return tasks, total


# 
# 16B — Source Attribution Service
# 

class SourceAttributionService:
    """Aggregates and exposes source performance metrics."""

    def __init__(self, session: Session) -> None:
        self._s = session

    def rebuild_metrics_for_date(self, owner_id: int,
                                  metric_date: date) -> list[LeadSourceMetricORM]:
        sources = [
            "property_finder", "bayut", "dubizzle", "website",
            "whatsapp", "referral", "walk_in", "manual", "other",
        ]
        results = []
        for source in sources:
            leads = (
                self._s.query(LeadORM)
                .filter(
                    LeadORM.owner_id == owner_id,
                    LeadORM.source == source,
                    func.date(LeadORM.created_at) == metric_date,
                )
                .all()
            )
            won = [l for l in leads if l.status == "won"]
            lost = [l for l in leads if l.status == "lost"]
            qualified = [l for l in leads if l.status in (
                "qualified", "viewing_scheduled", "viewing_completed",
                "proposal_sent", "negotiation", "contract_review", "won"
            )]

            total_rev = sum(float(l.estimated_deal_value) for l in won)
            lead_count = len(leads)
            won_count = len(won)
            conv_rate = (won_count / lead_count * 100) if lead_count else 0

            existing = (
                self._s.query(LeadSourceMetricORM)
                .filter_by(owner_id=owner_id, source=source, metric_date=metric_date)
                .first()
            )
            if not existing:
                m = LeadSourceMetricORM(owner_id=owner_id, source=source, metric_date=metric_date)
                self._s.add(m)
            else:
                m = existing

            m.lead_count = lead_count
            m.qualified_count = len(qualified)
            m.won_count = won_count
            m.lost_count = len(lost)
            m.total_revenue = Decimal(str(round(total_rev, 2)))
            m.conversion_rate_pct = Decimal(str(round(conv_rate, 2)))
            m.revenue_per_lead = Decimal(str(round(total_rev / lead_count, 2))) if lead_count else Decimal("0")
            m.avg_deal_size = Decimal(str(round(total_rev / won_count, 2))) if won_count else Decimal("0")
            results.append(m)

        return results

    def source_ranking(self, owner_id: int, days: int = 30) -> list[dict]:
        since = _today() - timedelta(days=days)
        rows = (
            self._s.query(
                LeadSourceMetricORM.source,
                func.sum(LeadSourceMetricORM.lead_count).label("leads"),
                func.sum(LeadSourceMetricORM.won_count).label("won"),
                func.sum(LeadSourceMetricORM.total_revenue).label("revenue"),
                func.avg(LeadSourceMetricORM.conversion_rate_pct).label("cvr"),
            )
            .filter(
                LeadSourceMetricORM.owner_id == owner_id,
                LeadSourceMetricORM.metric_date >= since,
            )
            .group_by(LeadSourceMetricORM.source)
            .order_by(desc("revenue"))
            .all()
        )
        return [
            {
                "source": r.source,
                "leads": int(r.leads or 0),
                "won": int(r.won or 0),
                "revenue": float(r.revenue or 0),
                "conversion_rate": float(r.cvr or 0),
            }
            for r in rows
        ]


# 
# 16I — Conversion Service
# 

class ConversionService:
    """
    Zero-data-loss conversion engine.
    Lead → Prospect → Tenant/Contract.
    All history, activities, and audit trail are preserved.
    """

    def __init__(self, session: Session,
                  lead_svc: LeadService,
                  prospect_svc: ProspectService,
                  audit_svc: CRMAuditService) -> None:
        self._s = session
        self._lead_svc = lead_svc
        self._prospect_svc = prospect_svc
        self._audit = audit_svc

    def lead_to_prospect(self, lead: LeadORM) -> ProspectORM:
        lead.status = "qualified"
        lead.status_changed_at = _now()
        prospect = self._prospect_svc.create_from_lead(lead, self._audit)
        return prospect

    def prospect_to_tenant(self, prospect: ProspectORM,
                            tenant_id: int, contract_id: int | None = None) -> ProspectORM:
        prospect.converted_to = "tenant"
        prospect.converted_at = _now()
        prospect.tenant_id = tenant_id
        prospect.contract_id = contract_id
        prospect.stage = "tenant"

        lead = self._s.query(LeadORM).get(prospect.lead_id)
        if lead:
            lead.status = "won"
            lead.converted_to = "tenant"
            lead.converted_at = _now()
            lead.tenant_id = tenant_id
            lead.contract_id = contract_id
            lead.status_changed_at = _now()
            self._audit.log(lead.id, lead.owner_id, "converted", "lead", lead.id,
                            after={"converted_to": "tenant", "tenant_id": tenant_id})
        return prospect

    def lead_to_tenant_direct(self, lead: LeadORM,
                               tenant_id: int, contract_id: int | None = None) -> LeadORM:
        """Direct conversion skipping prospect stage."""
        lead.status = "won"
        lead.converted_to = "tenant"
        lead.converted_at = _now()
        lead.tenant_id = tenant_id
        lead.contract_id = contract_id
        lead.status_changed_at = _now()
        self._audit.log(lead.id, lead.owner_id, "converted", "lead", lead.id,
                        after={"converted_to": "tenant", "tenant_id": tenant_id})
        return lead


# 
# 16J — CRM Analytics Service
# 

class CRMAnalyticsService:
    """Computes executive-grade KPI snapshots."""

    def __init__(self, session: Session) -> None:
        self._s = session

    def snapshot_daily(self, owner_id: int,
                         snap_date: date | None = None) -> CRMAnalyticsSnapshotORM:
        snap_date = snap_date or _today()
        return self._compute_snapshot(owner_id, "daily",
                                       snap_date.strftime("%Y-%m-%d"), snap_date)

    def snapshot_monthly(self, owner_id: int, year: int,
                          month: int) -> CRMAnalyticsSnapshotORM:
        snap_date = date(year, month, 1)
        return self._compute_snapshot(owner_id, "monthly",
                                       f"{year}-{month:02d}", snap_date)

    def _compute_snapshot(self, owner_id: int, stype: str,
                           label: str, snap_date: date) -> CRMAnalyticsSnapshotORM:
        leads = self._s.query(LeadORM).filter_by(owner_id=owner_id).all()
        total = len(leads)
        new_count = sum(1 for l in leads if l.status == "new")
        qualified_count = sum(1 for l in leads if l.status in (
            "qualified", "viewing_scheduled", "viewing_completed",
            "proposal_sent", "negotiation", "contract_review"
        ))
        won_count = sum(1 for l in leads if l.status == "won")
        lost_count = sum(1 for l in leads if l.status == "lost")
        dormant_count = sum(1 for l in leads if l.status == "dormant")

        conv_rate = (won_count / total * 100) if total else 0
        win_rate = (won_count / (won_count + lost_count) * 100) if (won_count + lost_count) else 0
        won_vals = [float(l.estimated_deal_value) for l in leads if l.status == "won"]
        avg_deal = sum(won_vals) / len(won_vals) if won_vals else 0
        actual_rev = sum(won_vals)

        # Pipeline
        cards = self._s.query(PipelineCardORM).filter_by(owner_id=owner_id).all()
        pipe_total = sum(float(c.deal_value) for c in cards)
        pipe_weighted = sum(float(c.weighted_value) for c in cards)

        # Breakdowns
        source_bk: dict[str, int] = {}
        temp_bk: dict[str, int] = {}
        agent_bk: dict[int, int] = {}
        for l in leads:
            source_bk[l.source] = source_bk.get(l.source, 0) + 1
            temp_bk[l.temperature] = temp_bk.get(l.temperature, 0) + 1
            if l.assigned_agent_id:
                agent_bk[l.assigned_agent_id] = agent_bk.get(l.assigned_agent_id, 0) + 1

        existing = (
            self._s.query(CRMAnalyticsSnapshotORM)
            .filter_by(owner_id=owner_id, snapshot_type=stype,
                        period_label=label)
            .first()
        )
        if not existing:
            snap = CRMAnalyticsSnapshotORM(
                owner_id=owner_id,
                snapshot_type=stype,
                period_label=label,
                snapshot_date=snap_date,
            )
            self._s.add(snap)
        else:
            snap = existing

        snap.leads_total = total
        snap.leads_new = new_count
        snap.leads_qualified = qualified_count
        snap.leads_won = won_count
        snap.leads_lost = lost_count
        snap.leads_dormant = dormant_count
        snap.pipeline_total_value = Decimal(str(round(pipe_total, 2)))
        snap.pipeline_weighted_value = Decimal(str(round(pipe_weighted, 2)))
        snap.pipeline_card_count = len(cards)
        snap.revenue_actual = Decimal(str(round(actual_rev, 2)))
        snap.conversion_rate_pct = Decimal(str(round(conv_rate, 2)))
        snap.win_rate_pct = Decimal(str(round(win_rate, 2)))
        snap.avg_deal_size = Decimal(str(round(avg_deal, 2)))
        snap.source_breakdown_json = json.dumps(source_bk, ensure_ascii=False)
        snap.temperature_breakdown_json = json.dumps(temp_bk, ensure_ascii=False)
        snap.agent_breakdown_json = json.dumps(
            {str(k): v for k, v in agent_bk.items()}, ensure_ascii=False
        )
        snap.computed_at = _now()
        return snap

    def funnel_report(self, owner_id: int) -> dict:
        leads = self._s.query(LeadORM).filter_by(owner_id=owner_id).all()
        stages = [
            ("new", "جديد"),
            ("contacted", "تم التواصل"),
            ("qualified", "مؤهل"),
            ("viewing_completed", "معاينة مكتملة"),
            ("proposal_sent", "عرض مُرسل"),
            ("negotiation", "تفاوض"),
            ("won", "فاز"),
        ]
        funnel = []
        for status, label in stages:
            count = sum(1 for l in leads if l.status == status)
            funnel.append({"status": status, "label": label, "count": count})
        return {"funnel": funnel, "total_leads": len(leads)}

    def lost_analysis(self, owner_id: int) -> list[dict]:
        rows = (
            self._s.query(
                LeadORM.lost_reason,
                func.count(LeadORM.id).label("count"),
                func.sum(LeadORM.estimated_deal_value).label("value"),
            )
            .filter_by(owner_id=owner_id, status="lost")
            .group_by(LeadORM.lost_reason)
            .order_by(desc("count"))
            .all()
        )
        return [
            {"reason": r.lost_reason or "غير محدد",
             "count": int(r.count),
             "value": float(r.value or 0)}
            for r in rows
        ]


# 
# 16L — CRM Audit Service
# 

class CRMAuditService:
    """Immutable CRM audit trail."""

    def __init__(self, session: Session) -> None:
        self._s = session

    def log(self, lead_id: int | None, owner_id: int, action: str,
             entity_type: str, entity_id: int | None,
             before: dict | None = None, after: dict | None = None,
             performed_by: int | None = None,
             change_summary: str = "",
             ip: str = "", ua: str = "") -> CRMAuditLogORM:
        entry = CRMAuditLogORM(
            lead_id=lead_id,
            owner_id=owner_id,
            performed_by_user_id=performed_by,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            before_json=json.dumps(before or {}, ensure_ascii=False, default=str),
            after_json=json.dumps(after or {}, ensure_ascii=False, default=str),
            change_summary=change_summary,
            ip_address=ip,
            user_agent=ua,
        )
        self._s.add(entry)
        return entry

    def get_lead_history(self, lead_id: int, owner_id: int) -> list[CRMAuditLogORM]:
        return (
            self._s.query(CRMAuditLogORM)
            .filter_by(lead_id=lead_id, owner_id=owner_id)
            .order_by(desc(CRMAuditLogORM.occurred_at))
            .all()
        )
