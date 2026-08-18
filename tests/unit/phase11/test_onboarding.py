"""tests/unit/phase11/test_onboarding.py — Phase 11 Onboarding tests."""
from __future__ import annotations
import pytest
from unittest.mock import patch
from infrastructure.onboarding.checklist import (
    OnboardingSession, OnboardingStep, OnboardingEngine,
    STEP_METADATA, STEP_WEIGHTS,
)

def _fresh_session(owner_id: int = 1) -> OnboardingSession:
    return OnboardingSession(owner_id=owner_id)

class TestOnboardingSession:
    def test_new_session_zero_score(self):
        s = _fresh_session()
        assert s.completion_score == 0

    def test_new_session_not_launch_ready(self):
        s = _fresh_session()
        assert s.is_launch_ready is False

    def test_next_step_is_company_setup(self):
        s = _fresh_session()
        assert s.next_incomplete_step == OnboardingStep.COMPANY_SETUP

    def test_complete_step_increases_score(self):
        s = _fresh_session()
        s.complete_step(OnboardingStep.COMPANY_SETUP)
        assert s.completion_score > 0

    def test_complete_all_required_steps_is_launch_ready(self):
        s = _fresh_session()
        required = [step for step, meta in STEP_METADATA.items() if meta["required"]]
        for step in required:
            s.complete_step(step)
        assert s.is_launch_ready is True

    def test_skip_optional_step_allowed(self):
        s = _fresh_session()
        s.skip_step(OnboardingStep.WHATSAPP_CONFIG)
        assert s.steps[OnboardingStep.WHATSAPP_CONFIG].skipped is True

    def test_skip_required_step_raises(self):
        s = _fresh_session()
        with pytest.raises(ValueError):
            s.skip_step(OnboardingStep.COMPANY_SETUP)

    def test_to_dict_has_all_steps(self):
        s = _fresh_session()
        d = s.to_dict()
        assert "completion_score" in d
        assert "is_launch_ready" in d
        assert "steps" in d
        assert len(d["steps"]) == len(OnboardingStep)

    def test_completed_at_set_when_launch_ready(self):
        s = _fresh_session()
        required = [step for step, meta in STEP_METADATA.items() if meta["required"]]
        for step in required:
            s.complete_step(step)
        assert s.completed_at is not None

    def test_weights_sum_to_100(self):
        assert sum(STEP_WEIGHTS.values()) == 100

    def test_multi_tenant_sessions_isolated(self):
        s1 = _fresh_session(owner_id=1)
        s2 = _fresh_session(owner_id=2)
        s1.complete_step(OnboardingStep.COMPANY_SETUP)
        assert s2.steps[OnboardingStep.COMPANY_SETUP].completed is False

class TestOnboardingEngine:
    @patch("infrastructure.cache.redis_cluster.tenant_cache_get")
    @patch("infrastructure.cache.redis_cluster.tenant_cache_set")
    def test_load_creates_new_if_not_found(self, mock_set, mock_get):
        mock_get.return_value = None
        engine = OnboardingEngine()
        session = engine.load_or_create(owner_id=99)
        assert session.owner_id == 99
        assert session.completion_score == 0

    @patch("infrastructure.cache.redis_cluster.tenant_cache_get")
    @patch("infrastructure.cache.redis_cluster.tenant_cache_set")
    def test_mark_step_complete_saves_session(self, mock_set, mock_get):
        mock_get.return_value = None
        mock_set.return_value = True
        engine = OnboardingEngine()
        session = engine.mark_step_complete(1, OnboardingStep.COMPANY_SETUP)
        assert session.steps[OnboardingStep.COMPANY_SETUP].completed is True
        mock_set.assert_called_once()
