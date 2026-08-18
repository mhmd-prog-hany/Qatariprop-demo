"""
infrastructure/database/models/crm_models.py
=============================================
QatariProp Phase 16 — Enterprise CRM & Revenue Operations Platform.
ADDITIVE ONLY — zero modifications to any existing model.

Covers all 13 sub-phases:
  16A  Lead Intelligence Engine
  16B  Lead Source Attribution
  16C  Prospect & Buyer Journey Engine
  16D  Enterprise Sales Pipeline
  16E  Revenue Forecasting Engine
  16F  Tasks, Follow-Ups & Sales Operations
  16G  Customer 360 Timeline
  16H  Smart Lead Scoring Engine
  16I  Conversion Engine (Lead → Tenant)
  16J  Executive CRM Analytics snapshots
  16K  Multi-Tenant CRM isolation hooks
  16L  CRM Audit & Compliance History
  16M  AI Extension Points
"""
from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger, Boolean, Date, DateTime, ForeignKey,
    Integer, Numeric, String, Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from infrastructure.database.base import Base
from infrastructure.database.types import PortableBigIntegerPK

_NOW = lambda: datetime.now(UTC).replace(tzinfo=None)  # noqa: E731


# ============================================================================
# 16A — LEAD INTELLIGENCE ENGINE
# ============================================================================

class LeadORM(Base):
    """
    Core lead record.  One lead may have many contacts, phones, emails,
    activities, pipeline cards, tasks, and score events.
    """
    __tablename__ = "crm_leads"

    id: Mapped[int] = mapped_column(PortableBigIntegerPK, primary_key=True, autoincrement=True)

    #  Owner / multi-tenant isolation 
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False, index=True
    )
    assigned_agent_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=True, index=True
    )

    #  Identity 
    full_name: Mapped[str] = mapped_column(String(300), nullable=False)
    full_name_ar: Mapped[str] = mapped_column(String(300), default="")
    company_name: Mapped[str] = mapped_column(String(300), default="")
    company_name_ar: Mapped[str] = mapped_column(String(300), default="")
    nationality: Mapped[str] = mapped_column(String(10), default="")
    id_type: Mapped[str] = mapped_column(String(30), default="")  # qid, passport, etc.
    id_number: Mapped[str] = mapped_column(String(50), default="")

    #  Primary contact fields (quick access — full list in LeadContactORM) 
    primary_phone: Mapped[str] = mapped_column(String(30), default="", index=True)
    primary_whatsapp: Mapped[str] = mapped_column(String(30), default="")
    primary_email: Mapped[str] = mapped_column(String(200), default="", index=True)

    #  Status & lifecycle 
    # new | attempting_contact | contacted | qualified | viewing_scheduled |
    # viewing_completed | proposal_sent | negotiation | contract_review |
    # won | lost | dormant | archived
    status: Mapped[str] = mapped_column(String(40), default="new", nullable=False, index=True)
    previous_status: Mapped[str] = mapped_column(String(40), default="")
    status_changed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    lost_reason: Mapped[str] = mapped_column(String(300), default="")
    lost_reason_detail: Mapped[str] = mapped_column(Text, default="")

    #  Source (16B) 
    # property_finder | bayut | dubizzle | website | whatsapp |
    # referral | walk_in | manual | other
    source: Mapped[str] = mapped_column(String(40), default="manual", index=True)
    source_detail: Mapped[str] = mapped_column(String(300), default="")
    source_campaign: Mapped[str] = mapped_column(String(200), default="")
    source_medium: Mapped[str] = mapped_column(String(100), default="")
    source_ref_id: Mapped[str] = mapped_column(String(200), default="")  # ext listing ID
    referral_lead_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("crm_leads.id"), nullable=True
    )

    #  Intent & requirements 
    # rent | buy | invest | unknown
    intent: Mapped[str] = mapped_column(String(20), default="rent", index=True)
    property_types_json: Mapped[str] = mapped_column(Text, default="[]")
    preferred_districts_json: Mapped[str] = mapped_column(Text, default="[]")
    budget_min: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    budget_max: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    budget_currency: Mapped[str] = mapped_column(String(5), default="QAR")
    bedrooms_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bedrooms_max: Mapped[int | None] = mapped_column(Integer, nullable=True)
    area_min_sqm: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    area_max_sqm: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    move_in_date: Mapped[datetime | None] = mapped_column(Date, nullable=True)
    special_requirements: Mapped[str] = mapped_column(Text, default="")
    requirement_notes_json: Mapped[str] = mapped_column(Text, default="[]")  # history

    #  Scoring (16H) 
    # cold | warm | hot | vip
    temperature: Mapped[str] = mapped_column(String(10), default="cold", index=True)
    score: Mapped[int] = mapped_column(Integer, default=0)  # 0-100
    score_updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    priority: Mapped[str] = mapped_column(String(10), default="normal")  # low|normal|high|urgent
    quality_grade: Mapped[str] = mapped_column(String(5), default="C")  # A/B/C/D

    #  Commercial value 
    estimated_deal_value: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0"))
    probability_pct: Mapped[int] = mapped_column(Integer, default=20)  # 0-100
    expected_close_date: Mapped[datetime | None] = mapped_column(Date, nullable=True)
    weighted_value: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0"))

    #  Tags & segmentation 
    tags_json: Mapped[str] = mapped_column(Text, default="[]")
    segment: Mapped[str] = mapped_column(String(100), default="")    # vip / corporate / expat …
    category: Mapped[str] = mapped_column(String(100), default="")   # residential / commercial …

    #  Conversion tracking (16I) 
    converted_to: Mapped[str] = mapped_column(String(20), default="")  # prospect|tenant|contract
    converted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    prospect_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("crm_prospects.id"), nullable=True, index=True
    )
    tenant_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("tenants.id"), nullable=True, index=True
    )
    contract_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("contracts.id"), nullable=True, index=True
    )

    #  Follow-up 
    next_follow_up_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    last_contacted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    contact_attempts: Mapped[int] = mapped_column(Integer, default=0)

    #  Notes 
    notes: Mapped[str] = mapped_column(Text, default="")

    #  AI extension points (16M) 
    ai_summary: Mapped[str] = mapped_column(Text, default="")
    ai_suggested_properties_json: Mapped[str] = mapped_column(Text, default="[]")
    ai_next_action: Mapped[str] = mapped_column(String(300), default="")
    ai_score_factors_json: Mapped[str] = mapped_column(Text, default="{}")
    ai_processed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    #  Timestamps 
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW, onupdate=_NOW)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    #  Relationships 
    contacts: Mapped[list[LeadContactORM]] = relationship(
        "LeadContactORM", back_populates="lead", lazy="select",
        foreign_keys="LeadContactORM.lead_id"
    )
    activities: Mapped[list[LeadActivityORM]] = relationship(
        "LeadActivityORM", back_populates="lead", lazy="select"
    )
    tasks: Mapped[list[CRMTaskORM]] = relationship(
        "CRMTaskORM", back_populates="lead", lazy="select"
    )
    score_events: Mapped[list[LeadScoreEventORM]] = relationship(
        "LeadScoreEventORM", back_populates="lead", lazy="select"
    )
    pipeline_cards: Mapped[list[PipelineCardORM]] = relationship(
        "PipelineCardORM", back_populates="lead", lazy="select"
    )
    audit_trail: Mapped[list[CRMAuditLogORM]] = relationship(
        "CRMAuditLogORM", back_populates="lead", lazy="select"
    )
    viewings: Mapped[list[ViewingORM]] = relationship(
        "ViewingORM", back_populates="lead", lazy="select"
    )
    prospect: Mapped[ProspectORM | None] = relationship(
        "ProspectORM", back_populates="lead", uselist=False, lazy="select",
        foreign_keys="ProspectORM.lead_id"
    )

    def __repr__(self) -> str:
        return f"<LeadORM id={self.id} name={self.full_name!r} status={self.status!r}>"


class LeadContactORM(Base):
    """Multiple contacts per lead — phones, WhatsApp, emails."""
    __tablename__ = "crm_lead_contacts"

    id: Mapped[int] = mapped_column(PortableBigIntegerPK, primary_key=True, autoincrement=True)
    lead_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("crm_leads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    contact_type: Mapped[str] = mapped_column(
        String(20), nullable=False  # phone | whatsapp | email | other
    )
    value: Mapped[str] = mapped_column(String(300), nullable=False)
    label: Mapped[str] = mapped_column(String(100), default="")   # personal|work|assistant …
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    is_whatsapp_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)

    lead: Mapped[LeadORM] = relationship(
        "LeadORM", back_populates="contacts", foreign_keys=[lead_id]
    )


# ============================================================================
# 16C — PROSPECT & BUYER JOURNEY ENGINE
# ============================================================================

class ProspectORM(Base):
    """
    Prospect is a Lead that has been qualified and entered the buying journey.
    A lead converts to a Prospect — the original Lead record is preserved.
    """
    __tablename__ = "crm_prospects"

    id: Mapped[int] = mapped_column(PortableBigIntegerPK, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False, index=True
    )
    lead_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("crm_leads.id"), nullable=False, index=True
    )
    assigned_agent_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=True
    )

    # Journey stage:
    # prospect | viewing | negotiation | reservation | contract | tenant | lost
    stage: Mapped[str] = mapped_column(String(30), default="prospect", nullable=False, index=True)
    stage_entered_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)

    # Budget journey (append-only via JSON log)
    budget_min: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    budget_max: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    budget_history_json: Mapped[str] = mapped_column(Text, default="[]")

    # Conversion outcome
    converted_to: Mapped[str] = mapped_column(String(20), default="")
    converted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    tenant_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("tenants.id"), nullable=True, index=True
    )
    contract_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("contracts.id"), nullable=True, index=True
    )

    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW, onupdate=_NOW)

    lead: Mapped[LeadORM] = relationship(
        "LeadORM", back_populates="prospect", foreign_keys=[lead_id]
    )
    viewings: Mapped[list[ViewingORM]] = relationship(
        "ViewingORM", back_populates="prospect", lazy="select"
    )
    negotiations: Mapped[list[NegotiationORM]] = relationship(
        "NegotiationORM", back_populates="prospect", lazy="select"
    )

    def __repr__(self) -> str:
        return f"<ProspectORM id={self.id} stage={self.stage!r}>"


class ViewingORM(Base):
    """Property viewing record — links lead/prospect to a property visit."""
    __tablename__ = "crm_viewings"

    id: Mapped[int] = mapped_column(PortableBigIntegerPK, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False, index=True
    )
    lead_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("crm_leads.id"), nullable=True, index=True
    )
    prospect_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("crm_prospects.id"), nullable=True, index=True
    )
    assigned_agent_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=True
    )
    property_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("properties.id"), nullable=True, index=True
    )
    scheduled_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # scheduled | completed | cancelled | no_show | rescheduled
    status: Mapped[str] = mapped_column(String(20), default="scheduled", index=True)
    duration_minutes: Mapped[int] = mapped_column(Integer, default=60)
    client_feedback: Mapped[str] = mapped_column(Text, default="")
    agent_feedback: Mapped[str] = mapped_column(Text, default="")
    interest_level: Mapped[int] = mapped_column(Integer, default=0)  # 1-5
    outcome_notes: Mapped[str] = mapped_column(Text, default="")
    follow_up_required: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW, onupdate=_NOW)

    lead: Mapped[LeadORM | None] = relationship(
        "LeadORM", back_populates="viewings", foreign_keys=[lead_id]
    )
    prospect: Mapped[ProspectORM | None] = relationship(
        "ProspectORM", back_populates="viewings", foreign_keys=[prospect_id]
    )


class NegotiationORM(Base):
    """Tracks negotiation rounds for a prospect."""
    __tablename__ = "crm_negotiations"

    id: Mapped[int] = mapped_column(PortableBigIntegerPK, primary_key=True, autoincrement=True)
    prospect_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("crm_prospects.id"), nullable=False, index=True
    )
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False, index=True
    )
    round_number: Mapped[int] = mapped_column(Integer, default=1)
    offer_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    counter_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    # open | accepted | rejected | countered | expired
    status: Mapped[str] = mapped_column(String(20), default="open")
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)

    prospect: Mapped[ProspectORM] = relationship(
        "ProspectORM", back_populates="negotiations"
    )


# ============================================================================
# 16D — ENTERPRISE SALES PIPELINE
# ============================================================================

class PipelineORM(Base):
    """
    A configurable pipeline definition.
    Tenants may have multiple pipelines: rental, sales, commercial, luxury.
    """
    __tablename__ = "crm_pipelines"

    id: Mapped[int] = mapped_column(PortableBigIntegerPK, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(200), default="")
    # rental | sales | commercial | luxury | custom
    pipeline_type: Mapped[str] = mapped_column(String(30), default="rental", index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    display_order: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW, onupdate=_NOW)

    stages: Mapped[list[PipelineStageORM]] = relationship(
        "PipelineStageORM", back_populates="pipeline",
        order_by="PipelineStageORM.position", lazy="select"
    )
    cards: Mapped[list[PipelineCardORM]] = relationship(
        "PipelineCardORM", back_populates="pipeline", lazy="select"
    )

    def __repr__(self) -> str:
        return f"<PipelineORM id={self.id} name={self.name!r} type={self.pipeline_type!r}>"


class PipelineStageORM(Base):
    """A column / stage within a pipeline (Kanban column)."""
    __tablename__ = "crm_pipeline_stages"

    id: Mapped[int] = mapped_column(PortableBigIntegerPK, primary_key=True, autoincrement=True)
    pipeline_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("crm_pipelines.id", ondelete="CASCADE"),
        nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(200), default="")
    position: Mapped[int] = mapped_column(Integer, default=0)
    color: Mapped[str] = mapped_column(String(20), default="#8B1A1A")
    probability_default: Mapped[int] = mapped_column(Integer, default=20)  # % 0-100
    is_closed_won: Mapped[bool] = mapped_column(Boolean, default=False)
    is_closed_lost: Mapped[bool] = mapped_column(Boolean, default=False)
    sla_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)

    pipeline: Mapped[PipelineORM] = relationship(
        "PipelineORM", back_populates="stages"
    )
    cards: Mapped[list[PipelineCardORM]] = relationship(
        "PipelineCardORM", back_populates="stage", lazy="select"
    )


class PipelineCardORM(Base):
    """
    A Kanban card — represents one lead/deal on the board.
    Drag-and-drop moves cards between stages.
    """
    __tablename__ = "crm_pipeline_cards"

    id: Mapped[int] = mapped_column(PortableBigIntegerPK, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False, index=True
    )
    pipeline_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("crm_pipelines.id"), nullable=False, index=True
    )
    stage_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("crm_pipeline_stages.id"), nullable=False, index=True
    )
    lead_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("crm_leads.id"), nullable=True, index=True
    )
    assigned_agent_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    deal_value: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0"))
    probability_pct: Mapped[int] = mapped_column(Integer, default=20)
    weighted_value: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0"))
    expected_close_date: Mapped[datetime | None] = mapped_column(Date, nullable=True, index=True)
    position_in_stage: Mapped[int] = mapped_column(Integer, default=0)
    stage_entered_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)
    days_in_stage: Mapped[int] = mapped_column(Integer, default=0)
    is_stale: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str] = mapped_column(Text, default="")
    tags_json: Mapped[str] = mapped_column(Text, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW, onupdate=_NOW)

    lead: Mapped[LeadORM | None] = relationship(
        "LeadORM", back_populates="pipeline_cards", foreign_keys=[lead_id]
    )
    pipeline: Mapped[PipelineORM] = relationship(
        "PipelineORM", back_populates="cards", foreign_keys=[pipeline_id]
    )
    stage: Mapped[PipelineStageORM] = relationship(
        "PipelineStageORM", back_populates="cards", foreign_keys=[stage_id]
    )
    stage_history: Mapped[list[PipelineCardStageHistoryORM]] = relationship(
        "PipelineCardStageHistoryORM", back_populates="card", lazy="select"
    )


class PipelineCardStageHistoryORM(Base):
    """Records every stage transition for velocity analytics."""
    __tablename__ = "crm_pipeline_card_stage_history"

    id: Mapped[int] = mapped_column(PortableBigIntegerPK, primary_key=True, autoincrement=True)
    card_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("crm_pipeline_cards.id", ondelete="CASCADE"),
        nullable=False, index=True
    )
    from_stage_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("crm_pipeline_stages.id"), nullable=True
    )
    to_stage_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("crm_pipeline_stages.id"), nullable=False
    )
    moved_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=True
    )
    days_in_from_stage: Mapped[int] = mapped_column(Integer, default=0)
    moved_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW, index=True)

    card: Mapped[PipelineCardORM] = relationship(
        "PipelineCardORM", back_populates="stage_history"
    )


# ============================================================================
# 16E — REVENUE FORECASTING ENGINE
# ============================================================================

class RevenueForecastORM(Base):
    """Stores computed forecast snapshots — monthly/quarterly/annual."""
    __tablename__ = "crm_revenue_forecasts"

    id: Mapped[int] = mapped_column(PortableBigIntegerPK, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False, index=True
    )
    # monthly | quarterly | annual
    period_type: Mapped[str] = mapped_column(String(15), nullable=False, index=True)
    period_label: Mapped[str] = mapped_column(String(20), nullable=False)  # "2025-Q2"
    period_start: Mapped[datetime] = mapped_column(Date, nullable=False)
    period_end: Mapped[datetime] = mapped_column(Date, nullable=False)
    pipeline_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("crm_pipelines.id"), nullable=True
    )
    agent_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=True, index=True
    )

    # Values (QAR)
    expected_revenue: Mapped[Decimal] = mapped_column(Numeric(16, 2), default=Decimal("0"))
    probability_weighted_revenue: Mapped[Decimal] = mapped_column(Numeric(16, 2), default=Decimal("0"))
    best_case_revenue: Mapped[Decimal] = mapped_column(Numeric(16, 2), default=Decimal("0"))
    worst_case_revenue: Mapped[Decimal] = mapped_column(Numeric(16, 2), default=Decimal("0"))
    committed_revenue: Mapped[Decimal] = mapped_column(Numeric(16, 2), default=Decimal("0"))
    actual_revenue: Mapped[Decimal] = mapped_column(Numeric(16, 2), default=Decimal("0"))

    # Counts
    open_deals: Mapped[int] = mapped_column(Integer, default=0)
    won_deals: Mapped[int] = mapped_column(Integer, default=0)
    lost_deals: Mapped[int] = mapped_column(Integer, default=0)

    # Accuracy
    forecast_accuracy_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    ai_adjusted: Mapped[bool] = mapped_column(Boolean, default=False)
    ai_confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    ai_notes: Mapped[str] = mapped_column(Text, default="")

    computed_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)


# ============================================================================
# 16F — TASKS, FOLLOW-UPS & SALES OPERATIONS
# ============================================================================

class CRMTaskORM(Base):
    """
    Sales operations task: call, whatsapp, meeting, viewing, proposal, contract.
    """
    __tablename__ = "crm_tasks"

    id: Mapped[int] = mapped_column(PortableBigIntegerPK, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False, index=True
    )
    lead_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("crm_leads.id"), nullable=True, index=True
    )
    assigned_to_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=True, index=True
    )
    created_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=True
    )

    # call | whatsapp | meeting | viewing | proposal | contract | documentation | other
    task_type: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")

    # low | normal | high | urgent
    priority: Mapped[str] = mapped_column(String(10), default="normal", index=True)

    due_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    reminder_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # pending | in_progress | completed | cancelled | escalated | overdue
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False, index=True)
    outcome: Mapped[str] = mapped_column(Text, default="")

    sla_breach_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    is_sla_breached: Mapped[bool] = mapped_column(Boolean, default=False)
    escalated_to_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW, onupdate=_NOW)

    lead: Mapped[LeadORM | None] = relationship(
        "LeadORM", back_populates="tasks", foreign_keys=[lead_id]
    )

    def __repr__(self) -> str:
        return f"<CRMTaskORM id={self.id} type={self.task_type!r} status={self.status!r}>"


# ============================================================================
# 16G — CUSTOMER 360° ACTIVITY TIMELINE
# ============================================================================

class LeadActivityORM(Base):
    """
    Immutable timeline event for a lead/prospect.
    Every call, email, WhatsApp, meeting, note, status change, document
    attach, viewing, task completion, and conversion is recorded here.
    """
    __tablename__ = "crm_lead_activities"

    id: Mapped[int] = mapped_column(PortableBigIntegerPK, primary_key=True, autoincrement=True)
    lead_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("crm_leads.id"), nullable=False, index=True
    )
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False, index=True
    )
    created_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=True
    )

    # call | email | whatsapp | meeting | note | viewing | task_completed |
    # status_change | document | conversion | system | property_interest
    activity_type: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    direction: Mapped[str] = mapped_column(String(10), default="")  # inbound|outbound
    subject: Mapped[str] = mapped_column(String(400), default="")
    body: Mapped[str] = mapped_column(Text, default="")
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0)
    outcome: Mapped[str] = mapped_column(String(100), default="")
    metadata_json: Mapped[str] = mapped_column(Text, default="{}")
    occurred_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)

    lead: Mapped[LeadORM] = relationship("LeadORM", back_populates="activities")

    def __repr__(self) -> str:
        return f"<LeadActivityORM id={self.id} type={self.activity_type!r}>"


# ============================================================================
# 16H — SMART LEAD SCORING ENGINE
# ============================================================================

class LeadScoreEventORM(Base):
    """
    Every score recalculation emits one event record.
    Provides full scoring history — auditable, AI-ready.
    """
    __tablename__ = "crm_lead_score_events"

    id: Mapped[int] = mapped_column(PortableBigIntegerPK, primary_key=True, autoincrement=True)
    lead_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("crm_leads.id"), nullable=False, index=True
    )
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False, index=True
    )
    score_before: Mapped[int] = mapped_column(Integer, default=0)
    score_after: Mapped[int] = mapped_column(Integer, default=0)
    temperature_before: Mapped[str] = mapped_column(String(10), default="cold")
    temperature_after: Mapped[str] = mapped_column(String(10), default="cold")

    # Factor breakdown (serialised)
    factor_budget: Mapped[int] = mapped_column(Integer, default=0)
    factor_property_match: Mapped[int] = mapped_column(Integer, default=0)
    factor_engagement: Mapped[int] = mapped_column(Integer, default=0)
    factor_response_speed: Mapped[int] = mapped_column(Integer, default=0)
    factor_comm_frequency: Mapped[int] = mapped_column(Integer, default=0)
    factor_viewing_attendance: Mapped[int] = mapped_column(Integer, default=0)
    factor_agent_feedback: Mapped[int] = mapped_column(Integer, default=0)
    factor_ai_boost: Mapped[int] = mapped_column(Integer, default=0)

    trigger: Mapped[str] = mapped_column(String(100), default="manual")
    notes: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW, index=True)

    lead: Mapped[LeadORM] = relationship("LeadORM", back_populates="score_events")


# ============================================================================
# 16B — LEAD SOURCE ATTRIBUTION
# ============================================================================

class LeadSourceMetricORM(Base):
    """
    Daily aggregated source performance metrics for attribution dashboards.
    One row per (owner, source, date).
    """
    __tablename__ = "crm_lead_source_metrics"

    id: Mapped[int] = mapped_column(PortableBigIntegerPK, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False, index=True
    )
    source: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    metric_date: Mapped[datetime] = mapped_column(Date, nullable=False, index=True)

    lead_count: Mapped[int] = mapped_column(Integer, default=0)
    qualified_count: Mapped[int] = mapped_column(Integer, default=0)
    viewing_count: Mapped[int] = mapped_column(Integer, default=0)
    won_count: Mapped[int] = mapped_column(Integer, default=0)
    lost_count: Mapped[int] = mapped_column(Integer, default=0)

    total_revenue: Mapped[Decimal] = mapped_column(Numeric(16, 2), default=Decimal("0"))
    cost_total: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0"))
    cost_per_lead: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0"))
    cost_per_acquisition: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0"))
    conversion_rate_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0"))
    revenue_per_lead: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0"))
    avg_deal_size: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0"))
    avg_sales_cycle_days: Mapped[Decimal] = mapped_column(Numeric(6, 1), default=Decimal("0"))

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW, onupdate=_NOW)


class AgentPerformanceMetricORM(Base):
    """Daily agent KPIs for source × agent attribution dashboards."""
    __tablename__ = "crm_agent_performance_metrics"

    id: Mapped[int] = mapped_column(PortableBigIntegerPK, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False, index=True
    )
    agent_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False, index=True
    )
    source: Mapped[str | None] = mapped_column(String(40), nullable=True)
    metric_date: Mapped[datetime] = mapped_column(Date, nullable=False, index=True)

    leads_assigned: Mapped[int] = mapped_column(Integer, default=0)
    leads_contacted: Mapped[int] = mapped_column(Integer, default=0)
    viewings_completed: Mapped[int] = mapped_column(Integer, default=0)
    deals_won: Mapped[int] = mapped_column(Integer, default=0)
    deals_lost: Mapped[int] = mapped_column(Integer, default=0)
    revenue_generated: Mapped[Decimal] = mapped_column(Numeric(16, 2), default=Decimal("0"))
    avg_response_time_hours: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=Decimal("0"))
    tasks_completed: Mapped[int] = mapped_column(Integer, default=0)
    tasks_overdue: Mapped[int] = mapped_column(Integer, default=0)
    conversion_rate_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0"))
    win_rate_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0"))
    pipeline_value: Mapped[Decimal] = mapped_column(Numeric(16, 2), default=Decimal("0"))

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW, onupdate=_NOW)


# ============================================================================
# 16J — EXECUTIVE CRM ANALYTICS SNAPSHOTS
# ============================================================================

class CRMAnalyticsSnapshotORM(Base):
    """
    Board-level analytics snapshots — computed periodically and stored for
    fast dashboard retrieval. One row per (owner, snapshot_type, period).
    """
    __tablename__ = "crm_analytics_snapshots"

    id: Mapped[int] = mapped_column(PortableBigIntegerPK, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False, index=True
    )
    # daily | weekly | monthly | quarterly
    snapshot_type: Mapped[str] = mapped_column(String(15), nullable=False, index=True)
    period_label: Mapped[str] = mapped_column(String(20), nullable=False)
    snapshot_date: Mapped[datetime] = mapped_column(Date, nullable=False, index=True)

    # Lead funnel
    leads_total: Mapped[int] = mapped_column(Integer, default=0)
    leads_new: Mapped[int] = mapped_column(Integer, default=0)
    leads_qualified: Mapped[int] = mapped_column(Integer, default=0)
    leads_won: Mapped[int] = mapped_column(Integer, default=0)
    leads_lost: Mapped[int] = mapped_column(Integer, default=0)
    leads_dormant: Mapped[int] = mapped_column(Integer, default=0)

    # Pipeline
    pipeline_total_value: Mapped[Decimal] = mapped_column(Numeric(16, 2), default=Decimal("0"))
    pipeline_weighted_value: Mapped[Decimal] = mapped_column(Numeric(16, 2), default=Decimal("0"))
    pipeline_card_count: Mapped[int] = mapped_column(Integer, default=0)

    # Revenue
    revenue_actual: Mapped[Decimal] = mapped_column(Numeric(16, 2), default=Decimal("0"))
    revenue_forecast: Mapped[Decimal] = mapped_column(Numeric(16, 2), default=Decimal("0"))

    # Rates
    conversion_rate_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0"))
    win_rate_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0"))
    avg_deal_size: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0"))
    avg_sales_cycle_days: Mapped[Decimal] = mapped_column(Numeric(6, 1), default=Decimal("0"))

    # Lead quality distribution (serialised counts by source/temperature)
    source_breakdown_json: Mapped[str] = mapped_column(Text, default="{}")
    temperature_breakdown_json: Mapped[str] = mapped_column(Text, default="{}")
    agent_breakdown_json: Mapped[str] = mapped_column(Text, default="{}")

    computed_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)


# ============================================================================
# 16L — CRM AUDIT & COMPLIANCE HISTORY
# ============================================================================

class CRMAuditLogORM(Base):
    """
    Immutable audit trail for every CRM action.
    Captures creation, modification, assignment, conversion, status change,
    ownership transfer.
    """
    __tablename__ = "crm_audit_log"

    id: Mapped[int] = mapped_column(PortableBigIntegerPK, primary_key=True, autoincrement=True)
    lead_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("crm_leads.id"), nullable=True, index=True
    )
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False, index=True
    )
    performed_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=True
    )

    # created | modified | status_changed | assigned | converted |
    # ownership_changed | deleted | note_added | score_changed | viewed
    action: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    entity_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    # Serialised before/after states
    before_json: Mapped[str] = mapped_column(Text, default="{}")
    after_json: Mapped[str] = mapped_column(Text, default="{}")
    change_summary: Mapped[str] = mapped_column(String(500), default="")

    ip_address: Mapped[str] = mapped_column(String(45), default="")
    user_agent: Mapped[str] = mapped_column(String(300), default="")
    occurred_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW, index=True)

    lead: Mapped[LeadORM | None] = relationship(
        "LeadORM", back_populates="audit_trail", foreign_keys=[lead_id]
    )


# ============================================================================
# 16M — AI EXTENSION POINTS
# ============================================================================

class CRMAIExtensionORM(Base):
    """
    Future AI integration hook storage.
    Stores AI job requests and results for all CRM AI features:
    lead scoring, property matching, follow-up suggestions, sales insights.
    """
    __tablename__ = "crm_ai_extensions"

    id: Mapped[int] = mapped_column(PortableBigIntegerPK, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False, index=True
    )
    lead_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("crm_leads.id"), nullable=True, index=True
    )

    # lead_scoring | property_matching | revenue_forecast | follow_up |
    # sales_insight | whatsapp_draft | portal_api (future: bayut/pf/dubizzle)
    integration_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(50), default="openai")
    model_used: Mapped[str] = mapped_column(String(100), default="")

    # pending | running | completed | failed
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    request_json: Mapped[str] = mapped_column(Text, default="{}")
    response_json: Mapped[str] = mapped_column(Text, default="{}")
    error_message: Mapped[str] = mapped_column(Text, default="")
    tokens_used: Mapped[int] = mapped_column(Integer, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)

    # External portal sync (Bayut/PF/Dubizzle API — future)
    external_portal: Mapped[str] = mapped_column(String(30), default="")  # bayut|pf|dubizzle
    external_lead_id: Mapped[str] = mapped_column(String(200), default="")
    external_synced_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW, onupdate=_NOW)
