"""
infrastructure/billing/plans.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 10 — SaaS Plan Definitions & Feature Flags.
ADDITIVE — no existing code modified.

Defines: Trial, Starter, Professional, Business, Enterprise plans.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import Enum


class PlanTier(str, Enum):
    TRIAL = "trial"
    STARTER = "starter"
    PROFESSIONAL = "professional"
    BUSINESS = "business"
    ENTERPRISE = "enterprise"


class BillingInterval(str, Enum):
    MONTHLY = "monthly"
    ANNUAL = "annual"


@dataclass(frozen=True)
class PlanFeatures:
    """Feature flags and limits for a subscription plan."""
    max_properties: int
    max_tenants: int
    max_users: int
    max_storage_gb: int
    ai_insights: bool = False
    whatsapp_integration: bool = False
    api_access: bool = False
    white_label: bool = False
    sso: bool = False
    multi_branch: bool = False
    priority_support: bool = False
    custom_reports: bool = False
    accounting_integrations: bool = False
    smart_property_iot: bool = False


@dataclass(frozen=True)
class PlanDefinition:
    tier: PlanTier
    name: str
    name_ar: str
    monthly_price_usd: Decimal
    annual_price_usd: Decimal  # per month, billed annually
    trial_days: int
    features: PlanFeatures
    stripe_monthly_price_id: str = ""
    stripe_annual_price_id: str = ""
    paddle_plan_id: str = ""


#  Plan Catalog 

PLANS: dict[PlanTier, PlanDefinition] = {
    PlanTier.TRIAL: PlanDefinition(
        tier=PlanTier.TRIAL,
        name="Free Trial",
        name_ar="تجربة مجانية",
        monthly_price_usd=Decimal("0"),
        annual_price_usd=Decimal("0"),
        trial_days=14,
        features=PlanFeatures(
            max_properties=5,
            max_tenants=10,
            max_users=2,
            max_storage_gb=1,
        ),
    ),
    PlanTier.STARTER: PlanDefinition(
        tier=PlanTier.STARTER,
        name="Starter",
        name_ar="المبتدئ",
        monthly_price_usd=Decimal("49"),
        annual_price_usd=Decimal("39"),
        trial_days=14,
        features=PlanFeatures(
            max_properties=25,
            max_tenants=50,
            max_users=3,
            max_storage_gb=10,
            whatsapp_integration=True,
        ),
    ),
    PlanTier.PROFESSIONAL: PlanDefinition(
        tier=PlanTier.PROFESSIONAL,
        name="Professional",
        name_ar="المحترف",
        monthly_price_usd=Decimal("149"),
        annual_price_usd=Decimal("119"),
        trial_days=14,
        features=PlanFeatures(
            max_properties=100,
            max_tenants=200,
            max_users=10,
            max_storage_gb=50,
            ai_insights=True,
            whatsapp_integration=True,
            api_access=True,
            custom_reports=True,
        ),
    ),
    PlanTier.BUSINESS: PlanDefinition(
        tier=PlanTier.BUSINESS,
        name="Business",
        name_ar="الأعمال",
        monthly_price_usd=Decimal("349"),
        annual_price_usd=Decimal("279"),
        trial_days=14,
        features=PlanFeatures(
            max_properties=500,
            max_tenants=1000,
            max_users=25,
            max_storage_gb=200,
            ai_insights=True,
            whatsapp_integration=True,
            api_access=True,
            white_label=True,
            multi_branch=True,
            custom_reports=True,
            accounting_integrations=True,
            smart_property_iot=True,
            priority_support=True,
        ),
    ),
    PlanTier.ENTERPRISE: PlanDefinition(
        tier=PlanTier.ENTERPRISE,
        name="Enterprise",
        name_ar="المؤسسي",
        monthly_price_usd=Decimal("999"),
        annual_price_usd=Decimal("799"),
        trial_days=30,
        features=PlanFeatures(
            max_properties=9999,
            max_tenants=99999,
            max_users=9999,
            max_storage_gb=2000,
            ai_insights=True,
            whatsapp_integration=True,
            api_access=True,
            white_label=True,
            sso=True,
            multi_branch=True,
            custom_reports=True,
            accounting_integrations=True,
            smart_property_iot=True,
            priority_support=True,
        ),
    ),
}


def get_plan(tier: PlanTier) -> PlanDefinition:
    return PLANS[tier]


def get_all_plans() -> list[PlanDefinition]:
    return list(PLANS.values())


def plan_allows_feature(tier: PlanTier, feature: str) -> bool:
    plan = PLANS.get(tier)
    if not plan:
        return False
    return getattr(plan.features, feature, False)


def plan_within_limits(tier: PlanTier, resource: str, current_count: int) -> bool:
    """Check if adding one more resource would exceed plan limits."""
    plan = PLANS.get(tier)
    if not plan:
        return False
    limit = getattr(plan.features, f"max_{resource}", 0)
    return current_count < limit
