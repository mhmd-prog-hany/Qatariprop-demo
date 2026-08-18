"""
infrastructure/billing/analytics.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 10 — SaaS Revenue Analytics: MRR, ARR, Churn, Cohorts.
ADDITIVE — no existing code modified.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal

from infrastructure.billing.plans import PlanTier, PLANS
from infrastructure.billing.subscription_engine import SubscriptionStatus

logger = logging.getLogger(__name__)


@dataclass
class RevenueSnapshot:
    timestamp: datetime
    mrr_usd: Decimal
    arr_usd: Decimal
    active_subscriptions: int
    trialing: int
    cancelled_this_month: int
    new_this_month: int
    churn_rate_pct: Decimal
    plan_breakdown: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "timestamp": self.timestamp.isoformat(),
            "mrr_usd": float(self.mrr_usd),
            "arr_usd": float(self.arr_usd),
            "active_subscriptions": self.active_subscriptions,
            "trialing": self.trialing,
            "cancelled_this_month": self.cancelled_this_month,
            "new_this_month": self.new_this_month,
            "churn_rate_pct": float(self.churn_rate_pct),
            "plan_breakdown": self.plan_breakdown,
        }


class RevenueAnalytics:
    """
    Computes SaaS revenue metrics from subscription data.
    Designed to be fed from either Stripe API or internal billing DB.
    """

    def compute_snapshot(self, subscriptions: list) -> RevenueSnapshot:
        now = datetime.now(tz=timezone.utc)
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

        mrr = Decimal("0")
        active_count = 0
        trialing_count = 0
        new_this_month = 0
        cancelled_this_month = 0
        plan_breakdown: dict[str, dict] = {}

        for sub in subscriptions:
            tier = sub.plan_tier.value if hasattr(sub.plan_tier, 'value') else str(sub.plan_tier)

            if tier not in plan_breakdown:
                plan_breakdown[tier] = {"count": 0, "mrr_usd": 0.0}

            if sub.status == SubscriptionStatus.TRIALING:
                trialing_count += 1
                plan_breakdown[tier]["count"] += 1

            elif sub.status in (SubscriptionStatus.ACTIVE, SubscriptionStatus.GRACE_PERIOD):
                active_count += 1
                mrr += sub.mrr_usd
                plan_breakdown[tier]["count"] += 1
                plan_breakdown[tier]["mrr_usd"] += float(sub.mrr_usd)

                if hasattr(sub, 'current_period_start') and sub.current_period_start >= month_start:
                    new_this_month += 1

            if sub.status == SubscriptionStatus.CANCELLED:
                if hasattr(sub, 'cancelled_at') and sub.cancelled_at and sub.cancelled_at >= month_start:
                    cancelled_this_month += 1

        # Churn rate: cancelled / (active at start of month)
        active_start = active_count + cancelled_this_month
        churn_rate = (
            (Decimal(cancelled_this_month) / Decimal(active_start) * 100)
            if active_start > 0 else Decimal("0")
        )

        return RevenueSnapshot(
            timestamp=now,
            mrr_usd=mrr,
            arr_usd=mrr * 12,
            active_subscriptions=active_count,
            trialing=trialing_count,
            cancelled_this_month=cancelled_this_month,
            new_this_month=new_this_month,
            churn_rate_pct=churn_rate.quantize(Decimal("0.01")),
            plan_breakdown=plan_breakdown,
        )

    def compute_plan_pricing_summary(self) -> list[dict]:
        """Returns pricing table for all plans."""
        result = []
        for tier, plan in PLANS.items():
            result.append({
                "tier": tier.value,
                "name": plan.name,
                "name_ar": plan.name_ar,
                "monthly_price_usd": float(plan.monthly_price_usd),
                "annual_price_usd": float(plan.annual_price_usd),
                "annual_savings_pct": float(
                    ((plan.monthly_price_usd - plan.annual_price_usd) / plan.monthly_price_usd * 100)
                    if plan.monthly_price_usd > 0 else 0
                ),
                "trial_days": plan.trial_days,
                "max_properties": plan.features.max_properties,
                "max_users": plan.features.max_users,
                "ai_insights": plan.features.ai_insights,
                "api_access": plan.features.api_access,
                "white_label": plan.features.white_label,
            })
        return result
