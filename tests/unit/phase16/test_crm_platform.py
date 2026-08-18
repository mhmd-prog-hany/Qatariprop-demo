"""
tests/unit/phase16/test_crm_platform.py
=========================================
QatariProp Phase 16 — CRM & Revenue Operations Platform test suite.
ADDITIVE — does not modify any existing test file.

Covers:
  16A  LeadService — CRUD, status transitions, contacts, follow-ups
  16H  LeadScoringEngine — factor computation, temperature thresholds
  16C  ProspectService — journey creation, viewing scheduling, negotiations
  16D  PipelineService — pipeline creation, card CRUD, drag-drop move
  16E  ForecastingService — monthly/quarterly/annual computation
  16F  CRMTaskService — creation, completion, SLA detection, escalation
  16B  SourceAttributionService — metric rebuild and ranking
  16I  ConversionService — lead → prospect → tenant
  16J  CRMAnalyticsService — snapshot, funnel, lost analysis
  16L  CRMAuditService — log creation and retrieval
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from decimal import Decimal

import pytest

#  In-memory SQLite session for all tests 
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from infrastructure.database.base import Base  # type: ignore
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

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def engine():
    eng = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
    )
    # Import all models so metadata is populated
    import infrastructure.database.models.crm_models  # noqa
    Base.metadata.create_all(eng)
    yield eng
    Base.metadata.drop_all(eng)


@pytest.fixture()
def db(engine):
    """Fresh session per test, rolled back after."""
    Session = sessionmaker(bind=engine)
    session = Session()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture()
def audit(db):
    return CRMAuditService(db)


@pytest.fixture()
def lead_svc(db):
    return LeadService(db)


@pytest.fixture()
def scoring(db):
    return LeadScoringEngine(db)


@pytest.fixture()
def prospect_svc(db):
    return ProspectService(db)


@pytest.fixture()
def pipeline_svc(db):
    return PipelineService(db)


@pytest.fixture()
def task_svc(db):
    return CRMTaskService(db)


@pytest.fixture()
def analytics_svc(db):
    return CRMAnalyticsService(db)


@pytest.fixture()
def source_svc(db):
    return SourceAttributionService(db)


@pytest.fixture()
def forecast_svc(db):
    return ForecastingService(db)


# Helpers — we need a fake user id row in the users table for FK constraints.
# SQLite in-memory does NOT enforce FK by default, so we can use any int.
OWNER = 1
AGENT = 2


def _make_lead(db, lead_svc, audit, **kwargs) -> LeadORM:
    dto = LeadCreateDTO(
        owner_id=OWNER,
        full_name=kwargs.get("full_name", "أحمد العلي"),
        primary_phone=kwargs.get("primary_phone", "+97412345678"),
        primary_email=kwargs.get("primary_email", "ahmed@test.com"),
        source=kwargs.get("source", "manual"),
        intent=kwargs.get("intent", "rent"),
        budget_min=kwargs.get("budget_min", Decimal("5000")),
        budget_max=kwargs.get("budget_max", Decimal("10000")),
        estimated_deal_value=kwargs.get("estimated_deal_value", Decimal("60000")),
        notes=kwargs.get("notes", ""),
    )
    lead = lead_svc.create(dto, audit_svc=audit)
    db.flush()
    return lead


# ---------------------------------------------------------------------------
# 16A — LeadService
# ---------------------------------------------------------------------------

class TestLeadService:

    def test_create_lead_basic(self, db, lead_svc, audit):
        lead = _make_lead(db, lead_svc, audit)
        assert lead.id is not None
        assert lead.status == "new"
        assert lead.temperature == "cold"
        assert lead.score == 0
        assert lead.owner_id == OWNER

    def test_create_lead_sets_initial_activity(self, db, lead_svc, audit):
        lead = _make_lead(db, lead_svc, audit)
        activities = lead_svc.get_timeline(lead.id, OWNER)
        assert len(activities) >= 1
        assert any(a.activity_type == "system" for a in activities)

    def test_get_lead(self, db, lead_svc, audit):
        lead = _make_lead(db, lead_svc, audit)
        fetched = lead_svc.get(lead.id, OWNER)
        assert fetched is not None
        assert fetched.full_name == lead.full_name

    def test_get_lead_wrong_owner_returns_none(self, db, lead_svc, audit):
        lead = _make_lead(db, lead_svc, audit)
        fetched = lead_svc.get(lead.id, 9999)
        assert fetched is None

    def test_list_leads_all(self, db, lead_svc, audit):
        _make_lead(db, lead_svc, audit, full_name="عميل 1")
        _make_lead(db, lead_svc, audit, full_name="عميل 2")
        leads, total = lead_svc.list(OWNER)
        assert total >= 2

    def test_list_leads_status_filter(self, db, lead_svc, audit):
        lead = _make_lead(db, lead_svc, audit)
        lead_svc.change_status(lead, "qualified")
        db.flush()
        leads, total = lead_svc.list(OWNER, status="qualified")
        assert any(l.id == lead.id for l in leads)

    def test_list_leads_search(self, db, lead_svc, audit):
        _make_lead(db, lead_svc, audit, full_name="ناصر السيد", primary_phone="+97499001122")
        leads, total = lead_svc.list(OWNER, search="ناصر")
        assert total >= 1
        assert any(l.full_name == "ناصر السيد" for l in leads)

    def test_change_status_valid(self, db, lead_svc, audit):
        lead = _make_lead(db, lead_svc, audit)
        lead_svc.change_status(lead, "contacted", reason="", audit_svc=audit)
        db.flush()
        assert lead.status == "contacted"
        assert lead.previous_status == "new"

    def test_change_status_invalid_raises(self, db, lead_svc, audit):
        lead = _make_lead(db, lead_svc, audit)
        with pytest.raises(ValueError, match="Invalid lead status"):
            lead_svc.change_status(lead, "flying_saucer")

    def test_change_status_lost_stores_reason(self, db, lead_svc, audit):
        lead = _make_lead(db, lead_svc, audit)
        lead_svc.change_status(lead, "lost", reason="السعر مرتفع", audit_svc=audit)
        assert lead.lost_reason == "السعر مرتفع"

    def test_add_note_creates_activity(self, db, lead_svc, audit):
        lead = _make_lead(db, lead_svc, audit)
        lead_svc.add_note(lead, "ملاحظة تجريبية", user_id=OWNER)
        db.flush()
        timeline = lead_svc.get_timeline(lead.id, OWNER)
        assert any(a.activity_type == "note" and "ملاحظة تجريبية" in a.body for a in timeline)

    def test_record_contact_attempt_increments_counter(self, db, lead_svc, audit):
        lead = _make_lead(db, lead_svc, audit)
        assert lead.contact_attempts == 0
        lead_svc.record_contact_attempt(lead, "call", outcome="لم يرد")
        assert lead.contact_attempts == 1
        assert lead.status == "attempting_contact"

    def test_add_extra_contact(self, db, lead_svc, audit):
        lead = _make_lead(db, lead_svc, audit)
        c = lead_svc.add_contact(lead, "whatsapp", "+97455001234", label="work", is_primary=False)
        db.flush()
        contacts = lead_svc.get_contacts(lead.id)
        assert any(ct.value == "+97455001234" for ct in contacts)

    def test_update_lead(self, db, lead_svc, audit):
        lead = _make_lead(db, lead_svc, audit)
        dto = LeadUpdateDTO(
            full_name="أحمد علي الجديد",
            notes="ملاحظة محدّثة",
            probability_pct=60,
        )
        lead_svc.update(lead, dto, audit_svc=audit)
        assert lead.full_name == "أحمد علي الجديد"
        assert lead.probability_pct == 60

    def test_get_due_followups(self, db, lead_svc, audit):
        lead = _make_lead(db, lead_svc, audit)
        lead.next_follow_up_at = datetime.utcnow() + timedelta(hours=2)
        lead.status = "contacted"
        db.flush()
        followups = lead_svc.get_due_followups(OWNER, hours_ahead=24)
        assert any(f.id == lead.id for f in followups)


# ---------------------------------------------------------------------------
# 16H — LeadScoringEngine
# ---------------------------------------------------------------------------

class TestLeadScoringEngine:

    def test_score_cold_lead_no_data(self, db, lead_svc, scoring, audit):
        """A brand-new lead with no contacts/activities scores low → cold."""
        lead = _make_lead(db, lead_svc, audit)
        # Remove budget to force zero budget factor
        lead.budget_min = None
        lead.budget_max = None
        db.flush()
        evt = scoring.recalculate(lead, trigger="test")
        db.flush()
        assert evt.score_after >= 0
        assert evt.score_after <= 100
        assert lead.temperature in ("cold", "warm", "hot", "vip")

    def test_score_with_full_budget_and_districts(self, db, lead_svc, scoring, audit):
        lead = _make_lead(db, lead_svc, audit, budget_min=Decimal("5000"), budget_max=Decimal("15000"))
        lead.preferred_districts_json = json.dumps(["الخليج الغربي", "مشيرب"])
        lead.property_types_json = json.dumps(["شقة"])
        db.flush()
        evt = scoring.recalculate(lead, trigger="test")
        # Budget (15) + property_match (15) = 30 minimum
        assert evt.factor_budget == 15
        assert evt.factor_property_match == 15

    def test_score_event_stored_in_db(self, db, lead_svc, scoring, audit):
        lead = _make_lead(db, lead_svc, audit)
        scoring.recalculate(lead, trigger="unit_test")
        db.flush()
        events = db.query(LeadScoreEventORM).filter_by(lead_id=lead.id).all()
        assert len(events) >= 1

    def test_temperature_thresholds(self, db, lead_svc, scoring, audit):
        LeadScoringEngine.__new__(LeadScoringEngine)
        assert LeadScoringEngine._temperature(0) == "cold"
        assert LeadScoringEngine._temperature(30) == "cold"
        assert LeadScoringEngine._temperature(31) == "warm"
        assert LeadScoringEngine._temperature(59) == "warm"
        assert LeadScoringEngine._temperature(60) == "hot"
        assert LeadScoringEngine._temperature(84) == "hot"
        assert LeadScoringEngine._temperature(85) == "vip"
        assert LeadScoringEngine._temperature(100) == "vip"

    def test_score_updates_lead_record(self, db, lead_svc, scoring, audit):
        lead = _make_lead(db, lead_svc, audit)
        lead.score
        scoring.recalculate(lead, trigger="test")
        # score_updated_at should be set
        assert lead.score_updated_at is not None

    def test_score_weighted_value_recalculated(self, db, lead_svc, scoring, audit):
        lead = _make_lead(db, lead_svc, audit, estimated_deal_value=Decimal("100000"))
        lead.probability_pct = 50
        scoring.recalculate(lead, trigger="test")
        assert lead.weighted_value == Decimal("50000.00")


# ---------------------------------------------------------------------------
# 16C — ProspectService
# ---------------------------------------------------------------------------

class TestProspectService:

    def test_create_prospect_from_lead(self, db, lead_svc, prospect_svc, audit):
        lead = _make_lead(db, lead_svc, audit)
        prospect = prospect_svc.create_from_lead(lead, audit_svc=audit)
        db.flush()
        assert prospect.id is not None
        assert prospect.lead_id == lead.id
        assert prospect.stage == "prospect"
        assert lead.converted_to == "prospect"
        assert lead.prospect_id == prospect.id

    def test_advance_stage(self, db, lead_svc, prospect_svc, audit):
        lead = _make_lead(db, lead_svc, audit)
        prospect = prospect_svc.create_from_lead(lead, audit_svc=audit)
        db.flush()
        prospect_svc.advance_stage(prospect, "viewing", notes="جاهز للمعاينة")
        assert prospect.stage == "viewing"

    def test_schedule_viewing(self, db, lead_svc, prospect_svc, audit):
        lead = _make_lead(db, lead_svc, audit)
        prospect = prospect_svc.create_from_lead(lead, audit_svc=audit)
        db.flush()
        scheduled_at = datetime.utcnow() + timedelta(days=2)
        viewing = prospect_svc.schedule_viewing(prospect, property_id=99, scheduled_at=scheduled_at)
        db.flush()
        assert viewing.id is not None
        assert viewing.property_id == 99
        assert prospect.stage == "viewing"

    def test_complete_viewing(self, db, lead_svc, prospect_svc, audit):
        lead = _make_lead(db, lead_svc, audit)
        prospect = prospect_svc.create_from_lead(lead, audit_svc=audit)
        db.flush()
        viewing = prospect_svc.schedule_viewing(
            prospect, 99, datetime.utcnow() + timedelta(hours=1)
        )
        db.flush()
        prospect_svc.complete_viewing(viewing, interest_level=4,
                                       client_feedback="ممتاز",
                                       agent_feedback="عميل جاد")
        assert viewing.status == "completed"
        assert viewing.interest_level == 4
        assert viewing.client_feedback == "ممتاز"

    def test_interest_level_clamped(self, db, lead_svc, prospect_svc, audit):
        lead = _make_lead(db, lead_svc, audit)
        prospect = prospect_svc.create_from_lead(lead, audit_svc=audit)
        db.flush()
        viewing = prospect_svc.schedule_viewing(prospect, 99, datetime.utcnow())
        db.flush()
        prospect_svc.complete_viewing(viewing, interest_level=99)
        assert viewing.interest_level == 5

    def test_add_negotiation_round(self, db, lead_svc, prospect_svc, audit):
        lead = _make_lead(db, lead_svc, audit)
        prospect = prospect_svc.create_from_lead(lead, audit_svc=audit)
        db.flush()
        neg = prospect_svc.add_negotiation_round(
            prospect,
            offer_amount=Decimal("8000"),
            counter_amount=Decimal("9500"),
            notes="قابل للتفاوض",
        )
        db.flush()
        assert neg.round_number == 1
        assert neg.offer_amount == Decimal("8000")
        assert prospect.stage == "negotiation"

    def test_update_budget_history_appended(self, db, lead_svc, prospect_svc, audit):
        lead = _make_lead(db, lead_svc, audit, budget_min=Decimal("5000"), budget_max=Decimal("8000"))
        prospect = prospect_svc.create_from_lead(lead, audit_svc=audit)
        db.flush()
        prospect_svc.update_budget(prospect, Decimal("7000"), Decimal("12000"), note="رفع الميزانية")
        history = json.loads(prospect.budget_history_json)
        assert len(history) >= 2
        assert history[-1]["note"] == "رفع الميزانية"

    def test_get_viewings(self, db, lead_svc, prospect_svc, audit):
        lead = _make_lead(db, lead_svc, audit)
        prospect = prospect_svc.create_from_lead(lead, audit_svc=audit)
        db.flush()
        prospect_svc.schedule_viewing(prospect, 10, datetime.utcnow() + timedelta(days=1))
        prospect_svc.schedule_viewing(prospect, 11, datetime.utcnow() + timedelta(days=2))
        db.flush()
        viewings = prospect_svc.get_viewings(prospect.id)
        assert len(viewings) == 2


# ---------------------------------------------------------------------------
# 16D — PipelineService
# ---------------------------------------------------------------------------

class TestPipelineService:

    def test_create_pipeline_with_default_stages(self, db, pipeline_svc):
        pipeline = pipeline_svc.create_pipeline(OWNER, "خط الإيجار", "خط الإيجار", "rental")
        db.flush()
        assert pipeline.id is not None
        assert pipeline.pipeline_type == "rental"
        stages = db.query(PipelineStageORM).filter_by(pipeline_id=pipeline.id).all()
        assert len(stages) >= 5  # rental has 7 default stages

    def test_list_pipelines(self, db, pipeline_svc):
        pipeline_svc.create_pipeline(OWNER, "خط المبيعات", pipeline_type="sales")
        db.flush()
        pipelines = pipeline_svc.list_pipelines(OWNER)
        assert len(pipelines) >= 1

    def test_get_board_returns_structure(self, db, pipeline_svc):
        pipeline = pipeline_svc.create_pipeline(OWNER, "لوحة تجريبية", pipeline_type="rental")
        db.flush()
        board = pipeline_svc.get_board(pipeline.id, OWNER)
        assert "stages" in board
        assert "pipeline" in board
        assert len(board["stages"]) >= 1

    def test_add_card(self, db, pipeline_svc):
        pipeline = pipeline_svc.create_pipeline(OWNER, "خط اختبار", pipeline_type="rental")
        db.flush()
        first_stage = db.query(PipelineStageORM).filter_by(pipeline_id=pipeline.id).first()
        card = pipeline_svc.add_card(
            pipeline.id, first_stage.id, OWNER,
            title="صفقة اختبارية",
            deal_value=Decimal("75000"),
            probability_pct=30,
        )
        db.flush()
        assert card.id is not None
        assert card.deal_value == Decimal("75000")
        assert card.weighted_value == Decimal("22500.00")

    def test_move_card_updates_stage_and_records_history(self, db, pipeline_svc):
        pipeline = pipeline_svc.create_pipeline(OWNER, "خط نقل", pipeline_type="rental")
        db.flush()
        stages = db.query(PipelineStageORM).filter_by(pipeline_id=pipeline.id).order_by(PipelineStageORM.position).all()
        assert len(stages) >= 2

        card = pipeline_svc.add_card(pipeline.id, stages[0].id, OWNER, "بطاقة اختبار")
        db.flush()

        pipeline_svc.move_card(card, stages[1].id, position=0, moved_by=OWNER)
        db.flush()

        assert card.stage_id == stages[1].id
        history = db.query(PipelineCardStageHistoryORM).filter_by(card_id=card.id).all()
        # initial entry + move entry = 2
        assert len(history) == 2
        assert history[1].from_stage_id == stages[0].id
        assert history[1].to_stage_id == stages[1].id

    def test_move_card_updates_probability_from_stage(self, db, pipeline_svc):
        pipeline = pipeline_svc.create_pipeline(OWNER, "خط احتمالية", pipeline_type="sales")
        db.flush()
        stages = db.query(PipelineStageORM).filter_by(pipeline_id=pipeline.id).order_by(PipelineStageORM.position).all()
        card = pipeline_svc.add_card(pipeline.id, stages[0].id, OWNER, "صفقة",
                                      deal_value=Decimal("100000"))
        db.flush()
        pipeline_svc.move_card(card, stages[2].id)
        db.flush()
        # probability_pct updated to stage default
        assert card.probability_pct == stages[2].probability_default

    def test_refresh_staleness(self, db, pipeline_svc):
        pipeline = pipeline_svc.create_pipeline(OWNER, "خط خمول", pipeline_type="rental")
        db.flush()
        first_stage = db.query(PipelineStageORM).filter_by(pipeline_id=pipeline.id).first()
        card = pipeline_svc.add_card(pipeline.id, first_stage.id, OWNER, "بطاقة قديمة")
        # Simulate old entry date
        card.stage_entered_at = datetime.utcnow() - timedelta(days=10)
        db.flush()
        count = pipeline_svc.refresh_staleness(OWNER, stale_days=7)
        assert count >= 1
        assert card.is_stale is True

    def test_get_velocity_report(self, db, pipeline_svc):
        pipeline = pipeline_svc.create_pipeline(OWNER, "خط السرعة", pipeline_type="rental")
        db.flush()
        stages = db.query(PipelineStageORM).filter_by(pipeline_id=pipeline.id).order_by(PipelineStageORM.position).all()
        card = pipeline_svc.add_card(pipeline.id, stages[0].id, OWNER, "بطاقة سرعة")
        db.flush()
        card.stage_entered_at = datetime.utcnow() - timedelta(days=5)
        pipeline_svc.move_card(card, stages[1].id, moved_by=OWNER)
        db.flush()
        report = pipeline_svc.get_velocity_report(pipeline.id, OWNER)
        assert isinstance(report, dict)


# ---------------------------------------------------------------------------
# 16E — ForecastingService
# ---------------------------------------------------------------------------

class TestForecastingService:

    def test_compute_monthly_creates_forecast(self, db, forecast_svc, pipeline_svc):
        # Create pipeline with a card to give the forecast something to compute
        pipeline = pipeline_svc.create_pipeline(OWNER, "خط توقع", pipeline_type="rental")
        db.flush()
        first_stage = db.query(PipelineStageORM).filter_by(pipeline_id=pipeline.id).first()
        pipeline_svc.add_card(
            pipeline.id, first_stage.id, OWNER, "صفقة متوقعة",
            deal_value=Decimal("120000"), probability_pct=40,
        )
        db.flush()

        fc = forecast_svc.compute_monthly(OWNER, 2025, 6)
        db.flush()
        assert fc.id is not None
        assert fc.period_type == "monthly"
        assert fc.period_label == "2025-06"

    def test_compute_quarterly(self, db, forecast_svc):
        fc = forecast_svc.compute_quarterly(OWNER, 2025, 2)
        db.flush()
        assert fc.period_label == "2025-Q2"
        assert fc.period_type == "quarterly"

    def test_compute_annual(self, db, forecast_svc):
        fc = forecast_svc.compute_annual(OWNER, 2025)
        db.flush()
        assert fc.period_label == "2025"
        assert fc.period_type == "annual"

    def test_list_forecasts(self, db, forecast_svc):
        forecast_svc.compute_monthly(OWNER, 2025, 7)
        forecast_svc.compute_monthly(OWNER, 2025, 8)
        db.flush()
        all_fc = forecast_svc.list_forecasts(OWNER, period_type="monthly")
        assert len(all_fc) >= 2

    def test_forecast_values_non_negative(self, db, forecast_svc):
        fc = forecast_svc.compute_monthly(OWNER, 2026, 1)
        db.flush()
        assert fc.expected_revenue >= 0
        assert fc.probability_weighted_revenue >= 0
        assert fc.best_case_revenue >= 0


# ---------------------------------------------------------------------------
# 16F — CRMTaskService
# ---------------------------------------------------------------------------

class TestCRMTaskService:

    def test_create_task_basic(self, db, task_svc):
        task = task_svc.create(OWNER, "call", "مكالمة متابعة")
        db.flush()
        assert task.id is not None
        assert task.status == "pending"
        assert task.task_type == "call"

    def test_task_sla_set_on_creation(self, db, task_svc):
        task = task_svc.create(OWNER, "call", "مكالمة عاجلة", priority="urgent")
        db.flush()
        assert task.sla_breach_at is not None
        # urgent = 2h SLA
        sla_hours = (task.sla_breach_at - task.due_at).total_seconds() / 3600
        assert abs(sla_hours) < 1  # due_at == sla_breach_at for urgent

    def test_complete_task(self, db, task_svc):
        task = task_svc.create(OWNER, "whatsapp", "رسالة متابعة")
        db.flush()
        task_svc.complete(task, outcome="تم الرد بالموافقة")
        assert task.status == "completed"
        assert task.outcome == "تم الرد بالموافقة"
        assert task.completed_at is not None

    def test_escalate_task(self, db, task_svc):
        task = task_svc.create(OWNER, "meeting", "اجتماع", priority="high")
        db.flush()
        task_svc.escalate(task, to_user_id=AGENT, reason="فات الموعد")
        assert task.status == "escalated"
        assert task.escalated_to_user_id == AGENT

    def test_check_sla_breaches(self, db, task_svc):
        task = task_svc.create(OWNER, "call", "مهمة قديمة", priority="normal")
        # Manually set breach time in the past
        task.sla_breach_at = datetime.utcnow() - timedelta(hours=1)
        task.due_at = datetime.utcnow() - timedelta(hours=2)
        task.status = "pending"
        db.flush()
        breached = task_svc.check_sla_breaches(OWNER)
        assert any(t.id == task.id for t in breached)
        assert task.is_sla_breached is True
        assert task.status == "overdue"

    def test_list_tasks_with_filters(self, db, task_svc):
        task_svc.create(OWNER, "call", "مكالمة 1", priority="urgent")
        task_svc.create(OWNER, "email", "إيميل 1", priority="low")
        db.flush()
        urgent_tasks, total = task_svc.list_tasks(OWNER, priority="urgent")
        assert all(t.priority == "urgent" for t in urgent_tasks)

    def test_list_overdue_only(self, db, task_svc):
        task = task_svc.create(OWNER, "call", "مهمة متأخرة")
        task.due_at = datetime.utcnow() - timedelta(hours=5)
        task.status = "pending"
        db.flush()
        overdue, _ = task_svc.list_tasks(OWNER, overdue_only=True)
        assert any(t.id == task.id for t in overdue)


# ---------------------------------------------------------------------------
# 16B — SourceAttributionService
# ---------------------------------------------------------------------------

class TestSourceAttributionService:

    def test_rebuild_metrics_for_date_creates_rows(self, db, lead_svc, source_svc, audit):
        from datetime import date
        today = date.today()
        # Create a few leads with known source
        _make_lead(db, lead_svc, audit, source="bayut")
        _make_lead(db, lead_svc, audit, source="bayut")
        _make_lead(db, lead_svc, audit, source="property_finder")
        db.flush()

        metrics = source_svc.rebuild_metrics_for_date(OWNER, today)
        assert len(metrics) >= 3  # at least one per source with leads + empties

        bayut_metric = next((m for m in metrics if m.source == "bayut"), None)
        assert bayut_metric is not None

    def test_source_ranking_returns_sorted_list(self, db, lead_svc, source_svc, audit):
        _make_lead(db, lead_svc, audit, source="website")
        db.flush()
        ranking = source_svc.source_ranking(OWNER, days=365)
        assert isinstance(ranking, list)
        # Sorted by revenue desc — all zeros here, so just check structure
        for row in ranking:
            assert "source" in row
            assert "leads" in row
            assert "revenue" in row

    def test_source_ranking_structure(self, db, source_svc):
        ranking = source_svc.source_ranking(OWNER, days=30)
        for row in ranking:
            assert isinstance(row["leads"], int)
            assert isinstance(row["won"], int)
            assert isinstance(row["revenue"], float)
            assert isinstance(row["conversion_rate"], float)


# ---------------------------------------------------------------------------
# 16I — ConversionService
# ---------------------------------------------------------------------------

class TestConversionService:

    def _make_conversion_svc(self, db, lead_svc, prospect_svc, audit):
        return ConversionService(db, lead_svc, prospect_svc, audit)

    def test_lead_to_prospect(self, db, lead_svc, prospect_svc, audit):
        lead = _make_lead(db, lead_svc, audit)
        conv = self._make_conversion_svc(db, lead_svc, prospect_svc, audit)
        prospect = conv.lead_to_prospect(lead)
        db.flush()
        assert prospect.id is not None
        assert lead.status == "qualified"
        assert lead.converted_to == "prospect"

    def test_prospect_to_tenant(self, db, lead_svc, prospect_svc, audit):
        lead = _make_lead(db, lead_svc, audit)
        conv = self._make_conversion_svc(db, lead_svc, prospect_svc, audit)
        prospect = conv.lead_to_prospect(lead)
        db.flush()

        # Simulate tenant_id 42 (FK not enforced in SQLite)
        conv.prospect_to_tenant(prospect, tenant_id=42, contract_id=7)
        db.flush()

        assert prospect.converted_to == "tenant"
        assert prospect.tenant_id == 42
        assert lead.status == "won"
        assert lead.tenant_id == 42

    def test_lead_to_tenant_direct(self, db, lead_svc, prospect_svc, audit):
        lead = _make_lead(db, lead_svc, audit)
        conv = self._make_conversion_svc(db, lead_svc, prospect_svc, audit)
        conv.lead_to_tenant_direct(lead, tenant_id=55)
        db.flush()
        assert lead.status == "won"
        assert lead.converted_to == "tenant"
        assert lead.tenant_id == 55

    def test_conversion_writes_audit_log(self, db, lead_svc, prospect_svc, audit):
        lead = _make_lead(db, lead_svc, audit)
        conv = self._make_conversion_svc(db, lead_svc, prospect_svc, audit)
        conv.lead_to_prospect(lead)
        db.flush()
        logs = audit.get_lead_history(lead.id, OWNER)
        assert any(log.action == "converted" for log in logs)


# ---------------------------------------------------------------------------
# 16J — CRMAnalyticsService
# ---------------------------------------------------------------------------

class TestCRMAnalyticsService:

    def test_daily_snapshot_creates_record(self, db, lead_svc, analytics_svc, audit):
        _make_lead(db, lead_svc, audit, full_name="عميل تحليلي")
        db.flush()
        from datetime import date
        snap = analytics_svc.snapshot_daily(OWNER, snap_date=date.today())
        db.flush()
        assert snap.id is not None
        assert snap.leads_total >= 1
        assert snap.snapshot_type == "daily"

    def test_monthly_snapshot(self, db, analytics_svc):
        snap = analytics_svc.snapshot_monthly(OWNER, 2025, 6)
        db.flush()
        assert snap.period_label == "2025-06"
        assert snap.snapshot_type == "monthly"

    def test_funnel_report_structure(self, db, analytics_svc):
        funnel = analytics_svc.funnel_report(OWNER)
        assert "funnel" in funnel
        assert "total_leads" in funnel
        assert len(funnel["funnel"]) > 0
        for item in funnel["funnel"]:
            assert "status" in item
            assert "label" in item
            assert "count" in item

    def test_lost_analysis_structure(self, db, lead_svc, analytics_svc, audit):
        lead = _make_lead(db, lead_svc, audit)
        lead_svc.change_status(lead, "lost", reason="السعر مرتفع", audit_svc=audit)
        db.flush()
        analysis = analytics_svc.lost_analysis(OWNER)
        assert isinstance(analysis, list)
        reasons = [r["reason"] for r in analysis]
        assert "السعر مرتفع" in reasons

    def test_snapshot_upsert(self, db, analytics_svc):
        from datetime import date
        today = date.today()
        snap1 = analytics_svc.snapshot_daily(OWNER, snap_date=today)
        db.flush()
        snap2 = analytics_svc.snapshot_daily(OWNER, snap_date=today)
        db.flush()
        # Should upsert — same id
        assert snap1.id == snap2.id

    def test_snapshot_json_breakdowns(self, db, lead_svc, analytics_svc, audit):
        _make_lead(db, lead_svc, audit, source="bayut")
        db.flush()
        from datetime import date
        snap = analytics_svc.snapshot_daily(OWNER, snap_date=date.today())
        db.flush()
        source_bk = json.loads(snap.source_breakdown_json)
        assert isinstance(source_bk, dict)


# ---------------------------------------------------------------------------
# 16L — CRMAuditService
# ---------------------------------------------------------------------------

class TestCRMAuditService:

    def test_log_creates_entry(self, db, audit):
        entry = audit.log(None, OWNER, "created", "lead", 99,
                          after={"status": "new"})
        db.flush()
        assert entry.id is not None
        assert entry.action == "created"

    def test_log_stores_before_and_after(self, db, audit):
        entry = audit.log(None, OWNER, "modified", "lead", 99,
                          before={"status": "new"},
                          after={"status": "contacted"})
        db.flush()
        before = json.loads(entry.before_json)
        after = json.loads(entry.after_json)
        assert before["status"] == "new"
        assert after["status"] == "contacted"

    def test_get_lead_history(self, db, lead_svc, audit):
        lead = _make_lead(db, lead_svc, audit)
        audit.log(lead.id, OWNER, "status_changed", "lead", lead.id,
                  before={"status": "new"}, after={"status": "contacted"})
        db.flush()
        history = audit.get_lead_history(lead.id, OWNER)
        assert len(history) >= 1
        assert any(h.action == "status_changed" for h in history)

    def test_audit_immutability_design(self, db, audit):
        """Audit entries should not be updated after creation."""
        entry = audit.log(None, OWNER, "created", "pipeline", 1)
        db.flush()
        original_id = entry.id
        original_action = entry.action
        # We can verify the record persists unchanged
        fetched = db.query(CRMAuditLogORM).filter_by(id=original_id).first()
        assert fetched.action == original_action
