"""
infrastructure/billing/stripe_gateway.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 10 — Stripe Integration for SaaS Billing.
ADDITIVE — no existing code modified.

Handles: Subscriptions, Webhooks, Customer Management, MRR Analytics.
"""
from __future__ import annotations

import logging
import os
from decimal import Decimal
from typing import Optional

logger = logging.getLogger(__name__)

STRIPE_SECRET_KEY = os.environ.get("STRIPE_SECRET_KEY", "")
STRIPE_WEBHOOK_SECRET = os.environ.get("STRIPE_WEBHOOK_SECRET", "")
STRIPE_ENABLED = bool(STRIPE_SECRET_KEY)


def _get_stripe():
    """Lazy-import Stripe to avoid hard dependency when not configured."""
    if not STRIPE_ENABLED:
        return None
    try:
        import stripe
        stripe.api_key = STRIPE_SECRET_KEY
        return stripe
    except ImportError:
        logger.warning("[Phase10] stripe package not installed — pip install stripe")
        return None


class StripeGateway:
    """
    Stripe billing gateway for QatariProp SaaS.
    All methods gracefully degrade if Stripe is not configured.
    """

    def create_customer(self, owner_id: int, email: str, name: str) -> dict:
        stripe = _get_stripe()
        if not stripe:
            return {"id": f"sim_cus_{owner_id}", "simulated": True}
        try:
            customer = stripe.Customer.create(
                email=email,
                name=name,
                metadata={"qatariprop_owner_id": str(owner_id)},
            )
            logger.info("[Phase10] Stripe customer created: %s for owner=%d", customer.id, owner_id)
            return dict(customer)
        except Exception as exc:
            logger.error("[Phase10] Stripe create_customer failed: %s", exc)
            return {"error": str(exc)}

    def create_subscription(
        self,
        customer_id: str,
        price_id: str,
        trial_days: int = 0,
        metadata: Optional[dict] = None,
    ) -> dict:
        stripe = _get_stripe()
        if not stripe:
            return {"id": f"sim_sub_{customer_id}", "status": "active", "simulated": True}
        try:
            params: dict = {
                "customer": customer_id,
                "items": [{"price": price_id}],
                "metadata": metadata or {},
            }
            if trial_days > 0:
                params["trial_period_days"] = trial_days
            sub = stripe.Subscription.create(**params)
            logger.info("[Phase10] Stripe subscription created: %s", sub.id)
            return dict(sub)
        except Exception as exc:
            logger.error("[Phase10] Stripe create_subscription failed: %s", exc)
            return {"error": str(exc)}

    def cancel_subscription(
        self,
        subscription_id: str,
        at_period_end: bool = True,
    ) -> dict:
        stripe = _get_stripe()
        if not stripe:
            return {"status": "cancelled", "simulated": True}
        try:
            sub = stripe.Subscription.modify(
                subscription_id,
                cancel_at_period_end=at_period_end,
            )
            return dict(sub)
        except Exception as exc:
            logger.error("[Phase10] Stripe cancel_subscription failed: %s", exc)
            return {"error": str(exc)}

    def process_webhook(self, payload: bytes, sig_header: str) -> Optional[dict]:
        """
        Verify and parse a Stripe webhook event.
        Returns the event dict or None if signature verification fails.
        """
        stripe = _get_stripe()
        if not stripe or not STRIPE_WEBHOOK_SECRET:
            logger.warning("[Phase10] Stripe webhook received but not verified (no secret)")
            return None
        try:
            event = stripe.Webhook.construct_event(
                payload, sig_header, STRIPE_WEBHOOK_SECRET
            )
            return dict(event)
        except stripe.error.SignatureVerificationError as exc:
            logger.warning("[Phase10] Stripe webhook signature invalid: %s", exc)
            return None
        except Exception as exc:
            logger.error("[Phase10] Stripe webhook processing failed: %s", exc)
            return None

    def get_mrr(self) -> dict:
        """
        Calculate MRR from active Stripe subscriptions.
        Returns MRR, ARR, and subscription count.
        """
        stripe = _get_stripe()
        if not stripe:
            return {"mrr_usd": 0.0, "arr_usd": 0.0, "active_subscriptions": 0, "simulated": True}
        try:
            total_mrr_cents = 0
            active_count = 0
            subs = stripe.Subscription.list(status="active", limit=100)
            for sub in subs.auto_paging_iter():
                active_count += 1
                for item in sub["items"]["data"]:
                    price = item["price"]
                    amount = price.get("unit_amount", 0) or 0
                    interval = price.get("recurring", {}).get("interval", "month")
                    if interval == "year":
                        total_mrr_cents += amount // 12
                    else:
                        total_mrr_cents += amount
            mrr = total_mrr_cents / 100
            return {
                "mrr_usd": mrr,
                "arr_usd": mrr * 12,
                "active_subscriptions": active_count,
            }
        except Exception as exc:
            logger.error("[Phase10] get_mrr failed: %s", exc)
            return {"error": str(exc)}


#  Internal Billing Engine (Fallback) 

class InternalBillingEngine:
    """
    Fallback billing engine when Stripe/Paddle are not configured.
    Records billing events locally for manual processing.
    """

    def create_invoice(
        self,
        owner_id: int,
        plan_tier: str,
        amount_usd: Decimal,
        billing_interval: str,
        period_start: str,
        period_end: str,
    ) -> dict:
        invoice = {
            "invoice_id": f"INV-{owner_id}-{period_start}",
            "owner_id": owner_id,
            "plan_tier": plan_tier,
            "amount_usd": str(amount_usd),
            "billing_interval": billing_interval,
            "period_start": period_start,
            "period_end": period_end,
            "status": "pending",
            "provider": "internal",
        }
        logger.info(
            "[Phase10] Internal invoice created: %s amount=$%s",
            invoice["invoice_id"], amount_usd,
        )
        return invoice
