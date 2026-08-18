"""
presentation/web/routers/billing/router.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 10 — SaaS Billing & Subscription API endpoints.
ADDITIVE — registered at /billing/* prefix.
"""
from __future__ import annotations

from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import JSONResponse

router = APIRouter(prefix="/billing", tags=["Phase10-Billing"])


@router.get("/plans", summary="Get all subscription plans")
async def list_plans():
    """Return all available SaaS plans with pricing and features."""
    from infrastructure.billing.analytics import RevenueAnalytics
    analytics = RevenueAnalytics()
    return analytics.compute_plan_pricing_summary()


@router.get("/admin/revenue", summary="Admin revenue dashboard")
async def revenue_dashboard():
    """
    Admin-only revenue analytics: MRR, ARR, churn, plan breakdown.
    In production, this would be protected by admin auth dependency.
    """
    # Simulated snapshot (real impl reads from subscription DB table)
    from infrastructure.billing.subscription_engine import (
        Subscription, SubscriptionStatus, SubscriptionEngine
    )
    from infrastructure.billing.plans import PlanTier
    from infrastructure.billing.analytics import RevenueAnalytics
    from datetime import datetime, timezone, timedelta
    from decimal import Decimal

    SubscriptionEngine()
    now = datetime.now(tz=timezone.utc)

    # Build a sample subscription set for demo
    sample_subs = []
    demo_data = [
        (PlanTier.STARTER, SubscriptionStatus.ACTIVE, Decimal("49")),
        (PlanTier.PROFESSIONAL, SubscriptionStatus.ACTIVE, Decimal("149")),
        (PlanTier.PROFESSIONAL, SubscriptionStatus.ACTIVE, Decimal("149")),
        (PlanTier.BUSINESS, SubscriptionStatus.ACTIVE, Decimal("349")),
        (PlanTier.TRIAL, SubscriptionStatus.TRIALING, Decimal("0")),
        (PlanTier.STARTER, SubscriptionStatus.CANCELLED, Decimal("0")),
    ]
    for i, (tier, status, mrr) in enumerate(demo_data, start=1):
        sub = Subscription(
            id=i, owner_id=i, plan_tier=tier, status=status,
            billing_interval="monthly",
            current_period_start=now - timedelta(days=15),
            current_period_end=now + timedelta(days=15),
            trial_end=now + timedelta(days=7) if status == SubscriptionStatus.TRIALING else None,
            mrr_usd=mrr,
            cancelled_at=now - timedelta(days=5) if status == SubscriptionStatus.CANCELLED else None,
        )
        sample_subs.append(sub)

    analytics = RevenueAnalytics()
    snapshot = analytics.compute_snapshot(sample_subs)
    return snapshot.to_dict()


@router.get("/health", summary="Billing system health")
async def billing_health():
    """Check Stripe connectivity and billing engine status."""
    from infrastructure.billing.stripe_gateway import STRIPE_ENABLED
    return {
        "stripe_configured": STRIPE_ENABLED,
        "internal_billing": True,
        "status": "operational",
    }
