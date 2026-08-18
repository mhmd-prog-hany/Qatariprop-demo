"""
tests/unit/phase10/test_billing.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 10 — SaaS Billing & Subscription tests.
"""
from __future__ import annotations

import pytest
from datetime import datetime, timezone, timedelta
from decimal import Decimal

from infrastructure.billing.plans import (
    PlanTier, PlanDefinition, get_plan, get_all_plans,
    plan_allows_feature, plan_within_limits, PLANS,
)
from infrastructure.billing.subscription_engine import (
    Subscription, SubscriptionEngine, SubscriptionStatus,
    EntitlementChecker,
)


def _make_active_sub(tier: PlanTier = PlanTier.PROFESSIONAL, owner_id: int = 1) -> Subscription:
    now = datetime.now(tz=timezone.utc)
    plan = get_plan(tier)
    return Subscription(
        id=1, owner_id=owner_id, plan_tier=tier,
        status=SubscriptionStatus.ACTIVE,
        billing_interval="monthly",
        current_period_start=now - timedelta(days=5),
        current_period_end=now + timedelta(days=25),
        trial_end=None,
        mrr_usd=plan.monthly_price_usd,
    )


class TestPlanDefinitions:
    def test_all_five_plans_exist(self):
        assert len(PLANS) == 5
        assert PlanTier.TRIAL in PLANS
        assert PlanTier.STARTER in PLANS
        assert PlanTier.PROFESSIONAL in PLANS
        assert PlanTier.BUSINESS in PLANS
        assert PlanTier.ENTERPRISE in PLANS

    def test_trial_plan_is_free(self):
        plan = get_plan(PlanTier.TRIAL)
        assert plan.monthly_price_usd == Decimal("0")
        assert plan.annual_price_usd == Decimal("0")

    def test_enterprise_has_unlimited_properties(self):
        plan = get_plan(PlanTier.ENTERPRISE)
        assert plan.features.max_properties >= 9999

    def test_enterprise_has_all_features(self):
        plan = get_plan(PlanTier.ENTERPRISE)
        assert plan.features.ai_insights is True
        assert plan.features.api_access is True
        assert plan.features.white_label is True
        assert plan.features.sso is True

    def test_starter_limited_features(self):
        plan = get_plan(PlanTier.STARTER)
        assert plan.features.ai_insights is False
        assert plan.features.sso is False
        assert plan.features.white_label is False

    def test_annual_price_less_than_monthly(self):
        for tier, plan in PLANS.items():
            if plan.monthly_price_usd > 0:
                assert plan.annual_price_usd < plan.monthly_price_usd, \
                    f"{tier.value}: annual should be cheaper than monthly"

    def test_plan_allows_feature(self):
        assert plan_allows_feature(PlanTier.PROFESSIONAL, "ai_insights") is True
        assert plan_allows_feature(PlanTier.STARTER, "ai_insights") is False

    def test_plan_within_limits(self):
        assert plan_within_limits(PlanTier.STARTER, "properties", 24) is True
        assert plan_within_limits(PlanTier.STARTER, "properties", 25) is False

    def test_get_all_plans_returns_all(self):
        plans = get_all_plans()
        assert len(plans) == 5


class TestSubscriptionEngine:
    def test_start_trial(self):
        engine = SubscriptionEngine()
        sub = engine.start_trial(owner_id=1, plan_tier=PlanTier.PROFESSIONAL)
        assert sub.status == SubscriptionStatus.TRIALING
        assert sub.is_in_trial is True
        assert sub.mrr_usd == Decimal("0")

    def test_activate_subscription(self):
        engine = SubscriptionEngine()
        sub = engine.start_trial(owner_id=1)
        sub = engine.activate(sub, billing_interval="monthly")
        assert sub.status == SubscriptionStatus.ACTIVE
        assert sub.mrr_usd > Decimal("0")

    def test_activate_annual_higher_period(self):
        engine = SubscriptionEngine()
        sub = engine.start_trial(owner_id=1, plan_tier=PlanTier.BUSINESS)
        sub = engine.activate(sub, billing_interval="annual")
        assert sub.billing_interval == "annual"
        assert sub.days_until_renewal > 300

    def test_upgrade_changes_tier(self):
        engine = SubscriptionEngine()
        sub = _make_active_sub(tier=PlanTier.STARTER)
        sub = engine.upgrade(sub, PlanTier.PROFESSIONAL)
        assert sub.plan_tier == PlanTier.PROFESSIONAL

    def test_downgrade_schedules_for_period_end(self):
        engine = SubscriptionEngine()
        sub = _make_active_sub(tier=PlanTier.PROFESSIONAL)
        sub = engine.downgrade(sub, PlanTier.STARTER)
        assert sub.metadata.get("pending_downgrade_to") == PlanTier.STARTER.value
        assert sub.plan_tier == PlanTier.PROFESSIONAL  # not changed yet

    def test_cancel_immediately(self):
        engine = SubscriptionEngine()
        sub = _make_active_sub()
        sub = engine.cancel(sub, immediately=True)
        assert sub.status == SubscriptionStatus.CANCELLED
        assert sub.cancelled_at is not None

    def test_cancel_at_period_end_enters_grace(self):
        engine = SubscriptionEngine()
        sub = _make_active_sub()
        sub = engine.cancel(sub, immediately=False)
        assert sub.status == SubscriptionStatus.GRACE_PERIOD
        assert sub.grace_period_end is not None

    def test_reactivate_cancelled(self):
        engine = SubscriptionEngine()
        sub = _make_active_sub()
        sub = engine.cancel(sub, immediately=True)
        sub = engine.reactivate(sub)
        assert sub.status == SubscriptionStatus.ACTIVE

    def test_reactivate_active_raises(self):
        engine = SubscriptionEngine()
        sub = _make_active_sub()
        with pytest.raises(ValueError):
            engine.reactivate(sub)

    def test_enter_grace_period(self):
        engine = SubscriptionEngine()
        sub = _make_active_sub()
        sub = engine.enter_grace_period(sub)
        assert sub.status == SubscriptionStatus.GRACE_PERIOD
        assert sub.grace_period_end is not None

    def test_expire_subscription(self):
        engine = SubscriptionEngine()
        sub = _make_active_sub()
        sub = engine.enter_grace_period(sub)
        sub = engine.expire(sub)
        assert sub.status == SubscriptionStatus.EXPIRED

    def test_process_renewal_extends_period(self):
        engine = SubscriptionEngine()
        sub = _make_active_sub()
        old_end = sub.current_period_end
        sub = engine.process_renewal(sub)
        assert sub.current_period_end > old_end

    def test_days_until_renewal(self):
        sub = _make_active_sub()
        assert 0 <= sub.days_until_renewal <= 30


class TestEntitlementChecker:
    def test_active_sub_allows_ai_feature(self):
        sub = _make_active_sub(tier=PlanTier.PROFESSIONAL)
        assert EntitlementChecker.check_feature(sub, "ai_insights") is True

    def test_starter_blocks_ai_feature(self):
        sub = _make_active_sub(tier=PlanTier.STARTER)
        assert EntitlementChecker.check_feature(sub, "ai_insights") is False

    def test_expired_sub_blocks_all_features(self):
        sub = _make_active_sub()
        sub.status = SubscriptionStatus.EXPIRED
        assert EntitlementChecker.check_feature(sub, "ai_insights") is False

    def test_assert_feature_raises_for_unavailable(self):
        sub = _make_active_sub(tier=PlanTier.STARTER)
        with pytest.raises(PermissionError):
            EntitlementChecker.assert_feature(sub, "ai_insights")

    def test_check_limit_within_bounds(self):
        sub = _make_active_sub(tier=PlanTier.PROFESSIONAL)
        plan = get_plan(PlanTier.PROFESSIONAL)
        max_p = plan.features.max_properties
        assert EntitlementChecker.check_limit(sub, "properties", max_p - 1) is True

    def test_check_limit_at_maximum(self):
        sub = _make_active_sub(tier=PlanTier.PROFESSIONAL)
        plan = get_plan(PlanTier.PROFESSIONAL)
        max_p = plan.features.max_properties
        assert EntitlementChecker.check_limit(sub, "properties", max_p) is False

    def test_assert_limit_raises_when_exceeded(self):
        sub = _make_active_sub(tier=PlanTier.STARTER)
        with pytest.raises(PermissionError):
            EntitlementChecker.assert_limit(sub, "properties", 1000)
