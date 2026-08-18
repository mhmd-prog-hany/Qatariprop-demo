"""
infrastructure/database/models/enterprise_expansion_models.py
==============================================================
SQLAlchemy ORM models for the 5 Enterprise Expansion subsystems:
  1. AI Intelligence Platform
  2. Property Valuation Intelligence
  3. Maintenance Operations Center
  4. Visitor Management Platform
  5. Smart Property & IoT Platform
"""
from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from infrastructure.database.base import Base

_NOW = lambda: datetime.now(UTC).replace(tzinfo=None)


# ============================================================================
# FEATURE 1 — AI INTELLIGENCE PLATFORM
# ============================================================================

class AIProviderConfigORM(Base):
    __tablename__ = "ai_provider_configs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(50), nullable=False, default="openai")
    model_name: Mapped[str] = mapped_column(String(100), nullable=False, default="gpt-4o")
    api_key_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    endpoint_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    azure_deployment: Mapped[str | None] = mapped_column(String(200), nullable=True)
    azure_api_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    max_tokens: Mapped[int] = mapped_column(Integer, default=4096)
    temperature: Mapped[Decimal] = mapped_column(Numeric(3, 2), default=Decimal("0.30"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    monthly_token_budget: Mapped[int] = mapped_column(Integer, default=500000)
    tokens_used_this_month: Mapped[int] = mapped_column(Integer, default=0)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW, onupdate=_NOW)


class AIRentalAnalysisORM(Base):
    __tablename__ = "ai_rental_analyses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    property_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("properties.id"), nullable=True, index=True)
    district: Mapped[str | None] = mapped_column(String(200), nullable=True)
    property_category: Mapped[str | None] = mapped_column(String(50), nullable=True)
    bedrooms: Mapped[int] = mapped_column(Integer, default=0)
    area_sqm: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    amenities_json: Mapped[str] = mapped_column(Text, default="[]")
    current_rent: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    recommended_rent: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    premium_rent: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    conservative_rent: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    confidence_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0"))
    market_competitiveness_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0"))
    pricing_rationale: Mapped[str] = mapped_column(Text, default="")
    market_conditions_summary: Mapped[str] = mapped_column(Text, default="")
    seasonality_factor: Mapped[Decimal] = mapped_column(Numeric(5, 3), default=Decimal("1.000"))
    comparable_count: Mapped[int] = mapped_column(Integer, default=0)
    raw_ai_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    model_used: Mapped[str | None] = mapped_column(String(100), nullable=True)
    tokens_used: Mapped[int] = mapped_column(Integer, default=0)
    analysis_status: Mapped[str] = mapped_column(String(30), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)


class AIVacancyForecastORM(Base):
    __tablename__ = "ai_vacancy_forecasts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    property_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("properties.id"), nullable=True)
    forecast_period_months: Mapped[int] = mapped_column(Integer, default=6)
    vacancy_probability: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0"))
    turnover_risk_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0"))
    expected_vacancy_days: Mapped[int] = mapped_column(Integer, default=0)
    occupancy_forecast_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0"))
    revenue_at_risk_qar: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0"))
    risk_level: Mapped[str] = mapped_column(String(20), default="medium")
    risk_factors_json: Mapped[str] = mapped_column(Text, default="[]")
    recommendations_json: Mapped[str] = mapped_column(Text, default="[]")
    historical_vacancy_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    avg_lease_duration_months: Mapped[Decimal | None] = mapped_column(Numeric(5, 1), nullable=True)
    raw_ai_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    model_used: Mapped[str | None] = mapped_column(String(100), nullable=True)
    tokens_used: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)


class AIPortfolioAdvisoryORM(Base):
    __tablename__ = "ai_portfolio_advisories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    advisory_type: Mapped[str] = mapped_column(String(50), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    title_ar: Mapped[str] = mapped_column(String(300), default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    detail: Mapped[str] = mapped_column(Text, default="")
    priority: Mapped[str] = mapped_column(String(20), default="medium")
    affected_properties_json: Mapped[str] = mapped_column(Text, default="[]")
    recommended_actions_json: Mapped[str] = mapped_column(Text, default="[]")
    estimated_impact_qar: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    is_dismissed: Mapped[bool] = mapped_column(Boolean, default=False)
    dismissed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    raw_ai_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    tokens_used: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)


class AICopilotSessionORM(Base):
    __tablename__ = "ai_copilot_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    session_title: Mapped[str] = mapped_column(String(300), default="")
    session_type: Mapped[str] = mapped_column(String(50), default="general")
    context_entity_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    context_entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_tokens_used: Mapped[int] = mapped_column(Integer, default=0)
    message_count: Mapped[int] = mapped_column(Integer, default=0)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW, onupdate=_NOW)

    messages: Mapped[list[AICopilotMessageORM]] = relationship(
        "AICopilotMessageORM", back_populates="session", lazy="select",
        cascade="all, delete-orphan", order_by="AICopilotMessageORM.id"
    )


class AICopilotMessageORM(Base):
    __tablename__ = "ai_copilot_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(Integer, ForeignKey("ai_copilot_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0)
    model_used: Mapped[str | None] = mapped_column(String(100), nullable=True)
    response_time_ms: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)

    session: Mapped[AICopilotSessionORM] = relationship("AICopilotSessionORM", back_populates="messages")


class AIUsageLogORM(Base):
    __tablename__ = "ai_usage_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    feature: Mapped[str] = mapped_column(String(100), nullable=False)
    model_used: Mapped[str | None] = mapped_column(String(100), nullable=True)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[Decimal] = mapped_column(Numeric(10, 6), default=Decimal("0"))
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default="success")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    reference_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)


# ============================================================================
# FEATURE 2 — PROPERTY VALUATION INTELLIGENCE
# ============================================================================

class ValuationRequestORM(Base):
    __tablename__ = "valuation_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    property_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("properties.id"), nullable=True)
    reference_code: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    valuation_purpose: Mapped[str] = mapped_column(String(50), default="market")
    valuation_type: Mapped[str] = mapped_column(String(50), default="automated")
    status: Mapped[str] = mapped_column(String(30), default="pending")
    market_value_qar: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    rental_value_monthly_qar: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    appreciation_1y_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    appreciation_3y_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    appreciation_5y_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    confidence_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0"))
    valuation_rationale: Mapped[str] = mapped_column(Text, default="")
    methodology_notes: Mapped[str] = mapped_column(Text, default="")
    comparable_count: Mapped[int] = mapped_column(Integer, default=0)
    price_per_sqm: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    district_avg_price_sqm: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    investment_yield_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    cap_rate_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    gross_rental_yield_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    ai_raw_response: Mapped[str | None] = mapped_column(Text, nullable=True)
    tokens_used: Mapped[int] = mapped_column(Integer, default=0)
    report_generated: Mapped[bool] = mapped_column(Boolean, default=False)
    report_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    requested_by_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW, onupdate=_NOW)

    comparables: Mapped[list[ValuationComparableORM]] = relationship(
        "ValuationComparableORM", back_populates="valuation",
        cascade="all, delete-orphan", lazy="select"
    )


class ValuationComparableORM(Base):
    __tablename__ = "valuation_comparables"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    valuation_id: Mapped[int] = mapped_column(Integer, ForeignKey("valuation_requests.id", ondelete="CASCADE"), nullable=False, index=True)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    comparable_address: Mapped[str] = mapped_column(String(500), nullable=False)
    district: Mapped[str | None] = mapped_column(String(200), nullable=True)
    property_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    bedrooms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    area_sqm: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    sale_price_qar: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    rental_price_monthly_qar: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    price_per_sqm: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    distance_km: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    similarity_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0"))
    transaction_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    data_source: Mapped[str] = mapped_column(String(100), default="ai_estimate")
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)

    valuation: Mapped[ValuationRequestORM] = relationship("ValuationRequestORM", back_populates="comparables")


class ValuationHistoryORM(Base):
    __tablename__ = "valuation_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    property_id: Mapped[int] = mapped_column(Integer, ForeignKey("properties.id"), nullable=False, index=True)
    valuation_request_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("valuation_requests.id"), nullable=True)
    valuation_date: Mapped[datetime] = mapped_column(DateTime, default=_NOW)
    market_value_qar: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    rental_value_qar: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    confidence_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0"))
    value_change_pct: Mapped[Decimal | None] = mapped_column(Numeric(7, 3), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)


# ============================================================================
# FEATURE 3 — MAINTENANCE OPERATIONS CENTER
# ============================================================================

class MaintenanceAssetORM(Base):
    __tablename__ = "maintenance_assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    property_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("properties.id"), nullable=True)
    asset_code: Mapped[str] = mapped_column(String(50), nullable=False)
    asset_name: Mapped[str] = mapped_column(String(300), nullable=False)
    asset_name_ar: Mapped[str] = mapped_column(String(300), default="")
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    manufacturer: Mapped[str | None] = mapped_column(String(200), nullable=True)
    model_number: Mapped[str | None] = mapped_column(String(200), nullable=True)
    serial_number: Mapped[str | None] = mapped_column(String(200), nullable=True)
    purchase_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    purchase_cost_qar: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    warranty_expiry: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    expected_lifespan_years: Mapped[int | None] = mapped_column(Integer, nullable=True)
    condition: Mapped[str] = mapped_column(String(30), default="good")
    status: Mapped[str] = mapped_column(String(30), default="active")
    location_in_property: Mapped[str] = mapped_column(String(300), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW, onupdate=_NOW)


class MaintenanceTechnicianORM(Base):
    __tablename__ = "maintenance_technicians"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    full_name_ar: Mapped[str] = mapped_column(String(200), default="")
    employee_code: Mapped[str | None] = mapped_column(String(50), nullable=True)
    specialization: Mapped[str] = mapped_column(String(100), nullable=False)
    phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    email: Mapped[str | None] = mapped_column(String(200), nullable=True)
    availability_status: Mapped[str] = mapped_column(String(30), default="available")
    current_workload: Mapped[int] = mapped_column(Integer, default=0)
    max_concurrent_jobs: Mapped[int] = mapped_column(Integer, default=5)
    completed_jobs: Mapped[int] = mapped_column(Integer, default=0)
    avg_completion_hours: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    rating: Mapped[Decimal | None] = mapped_column(Numeric(3, 2), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW, onupdate=_NOW)


class MaintenanceScheduleORM(Base):
    __tablename__ = "maintenance_schedules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    property_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("properties.id"), nullable=True)
    asset_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("maintenance_assets.id"), nullable=True)
    schedule_name: Mapped[str] = mapped_column(String(300), nullable=False)
    schedule_name_ar: Mapped[str] = mapped_column(String(300), default="")
    schedule_type: Mapped[str] = mapped_column(String(50), default="preventive")
    category: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    frequency: Mapped[str] = mapped_column(String(50), nullable=False)
    frequency_interval: Mapped[int] = mapped_column(Integer, default=1)
    estimated_duration_hours: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("1"))
    estimated_cost_qar: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    assigned_technician_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("maintenance_technicians.id"), nullable=True)
    last_performed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    next_due_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    compliance_required: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW, onupdate=_NOW)


class MaintenanceWorkOrderORM(Base):
    __tablename__ = "maintenance_work_orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    property_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("properties.id"), nullable=True)
    schedule_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("maintenance_schedules.id"), nullable=True)
    asset_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("maintenance_assets.id"), nullable=True)
    work_order_number: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    title_ar: Mapped[str] = mapped_column(String(300), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    work_type: Mapped[str] = mapped_column(String(50), default="corrective")
    priority: Mapped[str] = mapped_column(String(20), default="medium")
    status: Mapped[str] = mapped_column(String(30), default="open", index=True)
    assigned_technician_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("maintenance_technicians.id"), nullable=True)
    requested_by_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    approved_by_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    sla_hours: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sla_deadline_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    sla_breached: Mapped[bool] = mapped_column(Boolean, default=False)
    scheduled_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    actual_duration_hours: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    estimated_cost_qar: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    actual_cost_qar: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    completion_notes: Mapped[str] = mapped_column(Text, default="")
    technician_rating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tenant_notified: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW, onupdate=_NOW)

    escalations: Mapped[list[MaintenanceEscalationORM]] = relationship(
        "MaintenanceEscalationORM", back_populates="work_order",
        cascade="all, delete-orphan", lazy="select"
    )


class MaintenanceEscalationORM(Base):
    __tablename__ = "maintenance_escalations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    work_order_id: Mapped[int] = mapped_column(Integer, ForeignKey("maintenance_work_orders.id", ondelete="CASCADE"), nullable=False, index=True)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    escalated_by_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    escalation_reason: Mapped[str] = mapped_column(Text, nullable=False)
    previous_status: Mapped[str | None] = mapped_column(String(30), nullable=True)
    new_status: Mapped[str | None] = mapped_column(String(30), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)

    work_order: Mapped[MaintenanceWorkOrderORM] = relationship("MaintenanceWorkOrderORM", back_populates="escalations")


# ============================================================================
# FEATURE 4 — VISITOR MANAGEMENT PLATFORM
# ============================================================================

class VisitorRegistrationORM(Base):
    __tablename__ = "visitor_registrations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    property_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("properties.id"), nullable=True)
    registration_code: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    visitor_type: Mapped[str] = mapped_column(String(50), default="visitor")
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    full_name_ar: Mapped[str] = mapped_column(String(200), default="")
    id_number: Mapped[str | None] = mapped_column(String(50), nullable=True)
    id_type: Mapped[str] = mapped_column(String(30), default="qid")
    phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    email: Mapped[str | None] = mapped_column(String(200), nullable=True)
    company_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    purpose_of_visit: Mapped[str] = mapped_column(Text, default="")
    host_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    scheduled_arrival: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    scheduled_departure: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    approval_status: Mapped[str] = mapped_column(String(30), default="pending", index=True)
    approved_by_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    pre_registered: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW, onupdate=_NOW)

    access_passes: Mapped[list[VisitorAccessPassORM]] = relationship(
        "VisitorAccessPassORM", back_populates="visitor",
        cascade="all, delete-orphan", lazy="select"
    )
    check_logs: Mapped[list[VisitorCheckLogORM]] = relationship(
        "VisitorCheckLogORM", back_populates="visitor",
        lazy="select"
    )


class VisitorAccessPassORM(Base):
    __tablename__ = "visitor_access_passes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    visitor_id: Mapped[int] = mapped_column(Integer, ForeignKey("visitor_registrations.id", ondelete="CASCADE"), nullable=False, index=True)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    pass_code: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    qr_data: Mapped[str | None] = mapped_column(Text, nullable=True)
    pass_type: Mapped[str] = mapped_column(String(30), default="single_use")
    access_areas_json: Mapped[str] = mapped_column(Text, default="[]")
    valid_from: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    valid_until: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    used_count: Mapped[int] = mapped_column(Integer, default=0)
    max_uses: Mapped[int] = mapped_column(Integer, default=1)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    deactivated_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)

    visitor: Mapped[VisitorRegistrationORM] = relationship("VisitorRegistrationORM", back_populates="access_passes")


class VisitorCheckLogORM(Base):
    __tablename__ = "visitor_check_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    visitor_id: Mapped[int] = mapped_column(Integer, ForeignKey("visitor_registrations.id"), nullable=False, index=True)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    property_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("properties.id"), nullable=True)
    pass_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("visitor_access_passes.id"), nullable=True)
    event_type: Mapped[str] = mapped_column(String(20), nullable=False)
    checkpoint: Mapped[str] = mapped_column(String(200), default="main_entrance")
    verified_by_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    verification_method: Mapped[str] = mapped_column(String(50), default="manual")
    notes: Mapped[str] = mapped_column(Text, default="")
    logged_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)

    visitor: Mapped[VisitorRegistrationORM] = relationship("VisitorRegistrationORM", back_populates="check_logs")


# ============================================================================
# FEATURE 5 — SMART PROPERTY & IoT PLATFORM
# ============================================================================

class VendorIntegrationORM(Base):
    """
    Persists smart-lock vendor integration connections (e.g. Tuya, Yale,
    August). Previously connect/disconnect endpoints accepted credentials
    and threw them away — nothing was ever actually stored, so the
    "connected" vendor never persisted across requests.
    """
    __tablename__ = "vendor_integrations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    vendor_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    credentials_json: Mapped[str] = mapped_column(Text, default="{}")
    status: Mapped[str] = mapped_column(String(30), default="connected")
    connected_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)
    disconnected_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW, onupdate=_NOW)


class SmartDeviceORM(Base):
    __tablename__ = "smart_devices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    property_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("properties.id"), nullable=True)
    device_code: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    device_name: Mapped[str] = mapped_column(String(300), nullable=False)
    device_type: Mapped[str] = mapped_column(String(50), nullable=False)
    manufacturer: Mapped[str | None] = mapped_column(String(200), nullable=True)
    model: Mapped[str | None] = mapped_column(String(200), nullable=True)
    firmware_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    mac_address: Mapped[str | None] = mapped_column(String(50), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(50), nullable=True)
    installation_location: Mapped[str] = mapped_column(String(300), default="")
    status: Mapped[str] = mapped_column(String(30), default="online", index=True)
    health_score: Mapped[int] = mapped_column(Integer, default=100)
    battery_level: Mapped[int | None] = mapped_column(Integer, nullable=True)
    signal_strength: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_offline_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    offline_count_30d: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    config_json: Mapped[str] = mapped_column(Text, default="{}")
    installed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW, onupdate=_NOW)

    access_rules: Mapped[list[SmartAccessRuleORM]] = relationship(
        "SmartAccessRuleORM", back_populates="device", lazy="select"
    )
    access_events: Mapped[list[SmartAccessEventORM]] = relationship(
        "SmartAccessEventORM", back_populates="device", lazy="select"
    )


class SmartAccessRuleORM(Base):
    __tablename__ = "smart_access_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    device_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("smart_devices.id"), nullable=True)
    property_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("properties.id"), nullable=True)
    rule_name: Mapped[str] = mapped_column(String(300), nullable=False)
    subject_type: Mapped[str] = mapped_column(String(30), nullable=False)
    subject_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    subject_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    access_type: Mapped[str] = mapped_column(String(30), default="scheduled")
    valid_from: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    valid_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    schedule_json: Mapped[str] = mapped_column(Text, default="{}")
    pin_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_by_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW, onupdate=_NOW)

    device: Mapped[SmartDeviceORM | None] = relationship("SmartDeviceORM", back_populates="access_rules")


class SmartAccessEventORM(Base):
    __tablename__ = "smart_access_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    device_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("smart_devices.id"), nullable=True)
    property_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("properties.id"), nullable=True)
    rule_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("smart_access_rules.id"), nullable=True)
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    access_granted: Mapped[bool] = mapped_column(Boolean, default=False)
    denial_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    actor_type: Mapped[str | None] = mapped_column(String(30), nullable=True)
    actor_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    actor_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    method_used: Mapped[str | None] = mapped_column(String(50), nullable=True)
    is_anomaly: Mapped[bool] = mapped_column(Boolean, default=False)
    anomaly_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_device_data: Mapped[str | None] = mapped_column(Text, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW, index=True)

    device: Mapped[SmartDeviceORM | None] = relationship("SmartDeviceORM", back_populates="access_events")


class IoTEventStreamORM(Base):
    __tablename__ = "iot_event_stream"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    device_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("smart_devices.id"), nullable=True)
    property_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("properties.id"), nullable=True)
    event_category: Mapped[str] = mapped_column(String(50), nullable=False)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), default="info")
    payload_json: Mapped[str] = mapped_column(Text, default="{}")
    processed: Mapped[bool] = mapped_column(Boolean, default=False)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW, index=True)


class SmartAlertORM(Base):
    __tablename__ = "smart_alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    device_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("smart_devices.id"), nullable=True)
    property_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("properties.id"), nullable=True)
    alert_type: Mapped[str] = mapped_column(String(50), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), default="medium")
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    is_acknowledged: Mapped[bool] = mapped_column(Boolean, default=False)
    acknowledged_by_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    is_resolved: Mapped[bool] = mapped_column(Boolean, default=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_NOW)
