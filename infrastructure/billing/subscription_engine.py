"""
infrastructure/billing/subscription_engine.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 10 — Subscription Lifecycle Engine.
ADDITIVE — no existing code modified.

Manages: Trial, Activation, Upgrade, Downgrade, Cancellation,
         Grace Periods, Reactivation, Renewals, Entitlements.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from enum import Enum
from typing import Optional

from infrastructure.billing.plans import PlanTier, PlanDefinition, get_plan

logger = logging.getLogger(__name__)


class SubscriptionStatus(str, Enum):
    TRIALING = "trialing"
    ACTIVE = "active"
    PAST_DUE = "past_due"
    GRACE_PERIOD = "grace_period"
    CANCELLED = "cancelled"
    EXPIRED = "expired"
    SUSPENDED = "suspended"


GRACE_PERIOD_DAYS = 7


@dataclass
class Subscription:
    """In-memory subscription entity (persisted to DB via ORM in Phase 10 migration)."""
    id: Optional[int]
    owner_id: int
    plan_tier: PlanTier
    status: SubscriptionStatus
    billing_interval: str  # "monthly" | "annual"
    current_period_start: datetime
    current_period_end: datetime
    trial_end: Optional[datetime]
    cancelled_at: Optional[datetime] = None
    grace_period_end: Optional[datetime] = None
    stripe_subscription_id: str = ""
    stripe_customer_id: str = ""
    paddle_subscription_id: str = ""
    mrr_usd: Decimal = Decimal("0")
    metadata: dict = field(default_factory=dict)

    @property
    def is_active(self) -> bool:
        return self.status in (
            SubscriptionStatus.ACTIVE,
            SubscriptionStatus.TRIALING,
            SubscriptionStatus.GRACE_PERIOD,
        )

    @property
    def is_in_trial(self) -> bool:
        return (
            self.status == SubscriptionStatus.TRIALING
            and self.trial_end is not None
            and self.trial_end > datetime.now(tz=timezone.utc)
        )

    @property
    def days_until_renewal(self) -> int:
        delta = self.current_period_end - datetime.now(tz=timezone.utc)
        return max(0, delta.days)

    def get_plan(self) -> PlanDefinition:
        return get_plan(self.plan_tier)


class SubscriptionEngine:
    """
    Manages the full subscription lifecycle for a tenant (owner).
    Stateless — all state read/written via the repository pattern.
    """

    def start_trial(
        self,
        owner_id: int,
        plan_tier: PlanTier = PlanTier.PROFESSIONAL,
    ) -> Subscription:
        """Start a free trial for an owner."""
        plan = get_plan(plan_tier)
        now = datetime.now(tz=timezone.utc)
        trial_end = now + timedelta(days=plan.trial_days)
        sub = Subscription(
            id=None,
            owner_id=owner_id,
            plan_tier=plan_tier,
            status=SubscriptionStatus.TRIALING,
            billing_interval="monthly",
            current_period_start=now,
            current_period_end=trial_end,
            trial_end=trial_end,
            mrr_usd=Decimal("0"),
        )
        logger.info(
            "[Phase10] Trial started: owner=%d plan=%s ends=%s",
            owner_id, plan_tier.value, trial_end.isoformat(),
        )
        return sub

    def activate(
        self,
        subscription: Subscription,
        billing_interval: str = "monthly",
        stripe_subscription_id: str = "",
        stripe_customer_id: str = "",
    ) -> Subscription:
        """Activate a subscription after successful payment."""
        plan = subscription.get_plan()
        now = datetime.now(tz=timezone.utc)
        if billing_interval == "annual":
            period_end = now + timedelta(days=365)
            mrr = plan.annual_price_usd
        else:
            period_end = now + timedelta(days=30)
            mrr = plan.monthly_price_usd

        subscription.status = SubscriptionStatus.ACTIVE
        subscription.billing_interval = billing_interval
        subscription.current_period_start = now
        subscription.current_period_end = period_end
        subscription.stripe_subscription_id = stripe_subscription_id
        subscription.stripe_customer_id = stripe_customer_id
        subscription.mrr_usd = mrr

        logger.info(
            "[Phase10] Activated: owner=%d plan=%s interval=%s",
            subscription.owner_id, subscription.plan_tier.value, billing_interval,
        )
        return subscription

    def upgrade(
        self,
        subscription: Subscription,
        new_tier: PlanTier,
    ) -> Subscription:
        """Upgrade to a higher-tier plan (immediate effect)."""
        old_tier = subscription.plan_tier
        subscription.plan_tier = new_tier
        subscription.status = SubscriptionStatus.ACTIVE
        # Pro-rate credit would be handled by Stripe/Paddle webhook
        logger.info(
            "[Phase10] Upgrade: owner=%d %s → %s",
            subscription.owner_id, old_tier.value, new_tier.value,
        )
        return subscription

    def downgrade(
        self,
        subscription: Subscription,
        new_tier: PlanTier,
    ) -> Subscription:
        """Schedule a downgrade at end of billing period."""
        subscription.metadata["pending_downgrade_to"] = new_tier.value
        logger.info(
            "[Phase10] Downgrade scheduled: owner=%d → %s at period end",
            subscription.owner_id, new_tier.value,
        )
        return subscription

    def cancel(
        self,
        subscription: Subscription,
        immediately: bool = False,
    ) -> Subscription:
        """Cancel a subscription."""
        now = datetime.now(tz=timezone.utc)
        subscription.cancelled_at = now
        if immediately:
            subscription.status = SubscriptionStatus.CANCELLED
        else:
            subscription.status = SubscriptionStatus.GRACE_PERIOD
            subscription.grace_period_end = subscription.current_period_end + timedelta(
                days=GRACE_PERIOD_DAYS
            )
        logger.info(
            "[Phase10] Cancelled: owner=%d immediately=%s",
            subscription.owner_id, immediately,
        )
        return subscription

    def reactivate(
        self,
        subscription: Subscription,
        billing_interval: str = "monthly",
    ) -> Subscription:
        """Reactivate a cancelled or expired subscription."""
        if subscription.status not in (
            SubscriptionStatus.CANCELLED,
            SubscriptionStatus.EXPIRED,
            SubscriptionStatus.GRACE_PERIOD,
        ):
            raise ValueError(
                f"Cannot reactivate subscription in status: {subscription.status}"
            )
        subscription.cancelled_at = None
        subscription.grace_period_end = None
        return self.activate(subscription, billing_interval)

    def enter_grace_period(self, subscription: Subscription) -> Subscription:
        """Move subscription to grace period after payment failure."""
        subscription.status = SubscriptionStatus.GRACE_PERIOD
        subscription.grace_period_end = datetime.now(tz=timezone.utc) + timedelta(
            days=GRACE_PERIOD_DAYS
        )
        logger.warning(
            "[Phase10] Grace period: owner=%d ends=%s",
            subscription.owner_id,
            subscription.grace_period_end.isoformat(),
        )
        return subscription

    def expire(self, subscription: Subscription) -> Subscription:
        """Expire a subscription after grace period exhausted."""
        subscription.status = SubscriptionStatus.EXPIRED
        logger.warning("[Phase10] Expired: owner=%d", subscription.owner_id)
        return subscription

    def process_renewal(self, subscription: Subscription) -> Subscription:
        """Process a successful renewal payment."""
        subscription.get_plan()
        now = datetime.now(tz=timezone.utc)
        if subscription.billing_interval == "annual":
            new_end = subscription.current_period_end + timedelta(days=365)
        else:
            new_end = subscription.current_period_end + timedelta(days=30)

        subscription.current_period_start = subscription.current_period_end
        subscription.current_period_end = new_end
        subscription.status = SubscriptionStatus.ACTIVE
        logger.info(
            "[Phase10] Renewed: owner=%d next_end=%s",
            subscription.owner_id, new_end.isoformat(),
        )
        return subscription


#  Feature Enforcement 

class EntitlementChecker:
    """
    Check whether an owner's subscription allows a given feature or action.
    Used as a FastAPI dependency to enforce plan limits at the route level.
    """

    @staticmethod
    def check_feature(subscription: Subscription, feature: str) -> bool:
        if not subscription.is_active:
            return False
        return getattr(subscription.get_plan().features, feature, False)

    @staticmethod
    def check_limit(subscription: Subscription, resource: str, current_count: int) -> bool:
        """True if current_count is below the plan's max for this resource."""
        if not subscription.is_active:
            return False
        plan = subscription.get_plan()
        limit = getattr(plan.features, f"max_{resource}", 0)
        return current_count < limit

    @staticmethod
    def assert_feature(subscription: Subscription, feature: str) -> None:
        """Raise PermissionError if feature not available on plan."""
        if not EntitlementChecker.check_feature(subscription, feature):
            plan_name = subscription.plan_tier.value
            raise PermissionError(
                f"Feature '{feature}' is not available on the {plan_name} plan. "
                "Please upgrade your subscription."
            )

    @staticmethod
    def assert_limit(
        subscription: Subscription, resource: str, current_count: int
    ) -> None:
        """Raise PermissionError if resource limit would be exceeded."""
        if not EntitlementChecker.check_limit(subscription, resource, current_count):
            plan = subscription.get_plan()
            limit = getattr(plan.features, f"max_{resource}", 0)
            raise PermissionError(
                f"Plan limit reached: max {limit} {resource} on {plan.tier.value} plan."
            )
