"""
infrastructure/billing/enforcement.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
SaaS Billing Enforcement Layer — Fix #1
========================================

Provides:
  • SubscriptionGuard  — FastAPI dependency that blocks requests for
                         expired/cancelled subscriptions and injects the
                         active plan into the request state.
  • AITokenBudgetGuard — FastAPI dependency that tracks per-tenant AI token
                         spend, enforces plan limits, and rejects calls that
                         would exceed the monthly budget before hitting the
                         OpenAI API (preventing runaway costs).
  • require_active_subscription() — drop-in Depends() for any route.
  • require_ai_budget()           — drop-in Depends() for AI endpoints only.

Usage in a router
-----------------
    from infrastructure.billing.enforcement import (
        require_active_subscription,
        require_ai_budget,
    )

    @router.get("/properties")
    async def list_properties(
        _sub: None = Depends(require_active_subscription),
        ...
    ):
        ...

    @router.post("/ai-platform/analyse")
    async def run_analysis(
        _budget: None = Depends(require_ai_budget),
        _sub:    None = Depends(require_active_subscription),
        ...
    ):
        ...

ADDITIVE — no existing file is modified.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from infrastructure.billing.plans import PlanTier, get_plan
from infrastructure.billing.subscription_engine import SubscriptionStatus
from infrastructure.database.base import get_session
from presentation.web.deps import get_current_user

logger = logging.getLogger(__name__)

#  AI monthly token budget per plan (in USD cost, not raw tokens) 
# Adjust these to match your OpenAI spend targets per plan tier.
_AI_MONTHLY_BUDGET_USD: dict[PlanTier, Decimal] = {
    PlanTier.TRIAL:        Decimal("1.00"),    # $1  — minimal trial access
    PlanTier.STARTER:      Decimal("5.00"),    # $5  — basic insights
    PlanTier.PROFESSIONAL: Decimal("25.00"),   # $25 — full AI features
    PlanTier.BUSINESS:     Decimal("75.00"),   # $75 — heavy usage
    PlanTier.ENTERPRISE:   Decimal("300.00"),  # $300 — unlimited-ish
}


# 
# Internal helpers
# 

def _get_active_subscription(owner_id: int, session: Session) -> Optional[object]:
    """
    Return the active subscription ORM row for *owner_id*, or None.

    Tries the subscriptions table created by migration 0010.  Falls back
    gracefully if the table doesn't exist yet (pre-migration environments).
    """
    try:
        from sqlalchemy import text
        row = session.execute(
            text(
                """
                SELECT id, plan_tier, status, current_period_end,
                       grace_period_end, trial_end
                FROM   subscriptions
                WHERE  owner_id = :oid
                ORDER  BY id DESC
                LIMIT  1
                """
            ),
            {"oid": owner_id},
        ).fetchone()
        return row
    except Exception as exc:
        logger.warning("[Billing] subscriptions table unavailable: %s", exc)
        return None


def _get_ai_spend_this_month(owner_id: int, session: Session) -> Decimal:
    """
    Sum AI token cost (in USD) for the current calendar month for *owner_id*.
    Reads from ai_usage_logs created by migration 0008.
    """
    try:
        from sqlalchemy import text
        now = datetime.now(timezone.utc)
        row = session.execute(
            text(
                """
                SELECT COALESCE(SUM(cost_usd), 0)
                FROM   ai_usage_logs
                WHERE  owner_id   = :oid
                  AND  created_at >= date_trunc('month', now() AT TIME ZONE 'UTC')
                """
            ),
            {"oid": owner_id},
        ).fetchone()
        return Decimal(str(row[0])) if row else Decimal("0")
    except Exception as exc:
        logger.warning("[Billing] ai_usage_logs unavailable: %s", exc)
        return Decimal("0")


# 
# FastAPI dependencies
# 

async def require_active_subscription(
    request: Request,
    current_user=Depends(get_current_user),
    session: Session = Depends(get_session),
) -> None:
    """
    FastAPI dependency — raises 402 if the tenant's subscription is not active.

    On success, writes the resolved PlanTier onto ``request.state.plan_tier``
    so downstream handlers can read it without a second DB call:

        tier: PlanTier = request.state.plan_tier
    """
    # Redirect objects mean the user is not authenticated — let the
    # existing auth layer handle that, don't double-fire a 402.
    if not hasattr(current_user, "id"):
        return

    owner_id: int = current_user.id
    row = _get_active_subscription(owner_id, session)

    #  No subscription row found 
    if row is None:
        # Treat as TRIAL for newly-registered users who haven't been billed yet.
        # Change this to raise 402 once onboarding creates subscription rows.
        request.state.plan_tier = PlanTier.TRIAL
        logger.debug("[Billing] No subscription row for owner=%d — defaulting to TRIAL", owner_id)
        return

    plan_tier_str: str = row.plan_tier or PlanTier.TRIAL.value
    status_str:    str = row.status    or SubscriptionStatus.ACTIVE.value
    period_end           = row.current_period_end
    grace_end            = row.grace_period_end

    now = datetime.now(timezone.utc)

    #  Evaluate liveness 
    active_statuses = {
        SubscriptionStatus.ACTIVE.value,
        SubscriptionStatus.TRIALING.value,
        SubscriptionStatus.GRACE_PERIOD.value,
    }

    is_live = status_str in active_statuses

    # Extra check: period has expired and grace has also passed
    if is_live and period_end:
        period_end_aware = (
            period_end.replace(tzinfo=timezone.utc)
            if period_end.tzinfo is None else period_end
        )
        if period_end_aware < now:
            # Check grace period
            if grace_end:
                grace_end_aware = (
                    grace_end.replace(tzinfo=timezone.utc)
                    if grace_end.tzinfo is None else grace_end
                )
                if grace_end_aware < now:
                    is_live = False
            else:
                is_live = False

    if not is_live:
        logger.warning(
            "[Billing] Subscription inactive for owner=%d status=%s",
            owner_id, status_str,
        )
        # HTMX-aware response: send HX-Redirect header so HTMX partial
        # requests redirect the full page, not just the swapped fragment.
        headers = {}
        if request.headers.get("HX-Request"):
            headers["HX-Redirect"] = "/billing/subscribe"
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail={
                "error":   "subscription_required",
                "message": "اشتراكك منتهي أو غير نشط. يرجى تجديد الاشتراك.",
                "redirect": "/billing/subscribe",
            },
            headers=headers,
        )

    #  Resolve plan and expose on request state 
    try:
        plan_tier = PlanTier(plan_tier_str)
    except ValueError:
        plan_tier = PlanTier.STARTER

    request.state.plan_tier = plan_tier
    logger.debug("[Billing] Subscription OK for owner=%d plan=%s", owner_id, plan_tier)


async def require_ai_budget(
    request: Request,
    current_user=Depends(get_current_user),
    session: Session = Depends(get_session),
) -> None:
    """
    FastAPI dependency — raises 429 if the tenant has exhausted their
    monthly AI token budget for their plan tier.

    Always run *after* require_active_subscription so request.state.plan_tier
    is already populated:

        @router.post("/ai/analyse")
        async def analyse(
            _sub:    None = Depends(require_active_subscription),
            _budget: None = Depends(require_ai_budget),
        ): ...

    Exposes remaining budget on ``request.state.ai_budget_remaining_usd``.
    """
    if not hasattr(current_user, "id"):
        return

    owner_id: int = current_user.id

    # Resolve plan from request state (set by require_active_subscription)
    # or fall back to DB lookup.
    plan_tier: PlanTier = getattr(request.state, "plan_tier", None)
    if plan_tier is None:
        row = _get_active_subscription(owner_id, session)
        try:
            plan_tier = PlanTier(row.plan_tier) if row else PlanTier.TRIAL
        except (ValueError, AttributeError):
            plan_tier = PlanTier.TRIAL

    budget: Decimal  = _AI_MONTHLY_BUDGET_USD.get(plan_tier, Decimal("1.00"))
    spent:  Decimal  = _get_ai_spend_this_month(owner_id, session)
    remaining: Decimal = budget - spent

    request.state.ai_budget_remaining_usd = remaining

    if remaining <= Decimal("0"):
        logger.warning(
            "[Billing] AI budget exhausted for owner=%d plan=%s spent=$%s budget=$%s",
            owner_id, plan_tier, spent, budget,
        )
        headers = {}
        if request.headers.get("HX-Request"):
            headers["HX-Redirect"] = "/billing/upgrade"
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "error":   "ai_budget_exceeded",
                "message": (
                    f"لقد استنفذت حصتك الشهرية من الذكاء الاصطناعي "
                    f"(${budget} لخطة {plan_tier.value}). "
                    f"يرجى الترقية للحصول على المزيد."
                ),
                "spent_usd":     str(spent),
                "budget_usd":    str(budget),
                "upgrade_url":   "/billing/upgrade",
            },
            headers=headers,
        )

    logger.debug(
        "[Billing] AI budget OK for owner=%d remaining=$%s",
        owner_id, remaining,
    )


# 
# Convenience re-exports (import just this module in routers)
# 

__all__ = [
    "require_active_subscription",
    "require_ai_budget",
]
