"""
infrastructure/enterprise/tenant_management/company_service.py
===============================================================
Enterprise Multi-Tenant 2.0 — Company Tenant Management Center.
Manages SaaS company lifecycle: provisioning, suspension, archiving,
per-company settings, feature flags, subscription management, analytics.
"""
from __future__ import annotations

import logging
import re
from datetime import UTC, date, datetime, timedelta
from typing import Optional

from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

# Subscription plan definitions
SUBSCRIPTION_PLANS = {
    "basic": {
        "name": "Basic",
        "max_users": 5,
        "max_properties": 50,
        "max_storage_gb": 2,
        "max_api_calls_per_day": 500,
        "features": ["properties", "tenants", "contracts", "payments", "maintenance"],
    },
    "professional": {
        "name": "Professional",
        "max_users": 25,
        "max_properties": 500,
        "max_storage_gb": 20,
        "max_api_calls_per_day": 5_000,
        "features": ["properties", "tenants", "contracts", "payments", "maintenance",
                     "analytics", "documents", "whatsapp", "expenses", "api_keys"],
    },
    "enterprise": {
        "name": "Enterprise",
        "max_users": 100,
        "max_properties": 5_000,
        "max_storage_gb": 100,
        "max_api_calls_per_day": 50_000,
        "features": ["*"],  # all modules
    },
    "enterprise_plus": {
        "name": "Enterprise Plus",
        "max_users": -1,  # unlimited
        "max_properties": -1,
        "max_storage_gb": -1,
        "max_api_calls_per_day": -1,
        "features": ["*"],
    },
}


def _slugify(name: str) -> str:
    slug = re.sub(r"[^\w\s-]", "", name.lower())
    slug = re.sub(r"[\s_-]+", "-", slug)
    return slug.strip("-")[:80]


class CompanyService:
    """Manages SaaS company tenant lifecycle."""

    def __init__(self, session: Session) -> None:
        self._session = session

    # ------------------------------------------------------------------
    # Provisioning
    # ------------------------------------------------------------------

    def provision_company(
        self,
        *,
        owner_user_id: int,
        name: str,
        name_ar: str = "",
        legal_name: str = "",
        subscription_plan: str = "basic",
        admin_email: str = "",
        phone: str = "",
        country: str = "QA",
        timezone: str = "Asia/Qatar",
        trial_days: int = 14,
    ) -> dict:
        """
        Provision a new company tenant with default settings.
        Returns {"company_id": int, "slug": str}
        """
        import json
        from infrastructure.database.models.enterprise_models import (
            CompanyTenantORM, CompanySettingsORM,
        )

        plan = SUBSCRIPTION_PLANS.get(subscription_plan, SUBSCRIPTION_PLANS["basic"])
        slug = self._generate_unique_slug(name)
        now = datetime.now(UTC).replace(tzinfo=None)

        company = CompanyTenantORM(
            slug=slug,
            name=name,
            name_ar=name_ar,
            legal_name=legal_name or name,
            status="active",
            lifecycle_state="active",
            subscription_plan=subscription_plan,
            trial_ends_at=now + timedelta(days=trial_days) if trial_days else None,
            max_users=plan["max_users"],
            max_properties=plan["max_properties"],
            max_storage_gb=plan["max_storage_gb"],
            max_api_calls_per_day=plan["max_api_calls_per_day"],
            owner_user_id=owner_user_id,
            admin_email=admin_email,
            phone=phone,
            country=country,
            timezone=timezone,
        )
        self._session.add(company)
        self._session.flush()

        # Create default settings
        modules = plan.get("features", [])
        settings = CompanySettingsORM(
            company_id=company.id,
            modules_enabled_json=json.dumps(modules),
            default_language="ar",
            default_currency="QAR",
        )
        self._session.add(settings)
        self._session.flush()

        logger.info("Company provisioned id=%s slug=%s plan=%s", company.id, slug, subscription_plan)
        return {
            "company_id": company.id,
            "slug": slug,
            "subscription_plan": subscription_plan,
            "trial_ends_at": company.trial_ends_at.isoformat() if company.trial_ends_at else None,
        }

    def _generate_unique_slug(self, name: str) -> str:
        from infrastructure.database.models.enterprise_models import CompanyTenantORM
        base = _slugify(name)
        slug = base
        counter = 1
        while self._session.query(CompanyTenantORM).filter_by(slug=slug).first():
            slug = f"{base}-{counter}"
            counter += 1
        return slug

    # ------------------------------------------------------------------
    # Lifecycle management
    # ------------------------------------------------------------------

    def suspend_company(self, company_id: int, reason: str, admin_user_id: int) -> dict:
        company = self._get_company(company_id)
        if company is None:
            return {"success": False, "error": "Company not found."}
        company.status = "suspended"
        company.lifecycle_state = "suspended"
        company.suspended_at = datetime.now(UTC).replace(tzinfo=None)
        company.suspended_reason = reason
        self._session.flush()
        logger.info("Company %s suspended by admin %s: %s", company_id, admin_user_id, reason)
        return {"success": True, "company_id": company_id}

    def activate_company(self, company_id: int, admin_user_id: int) -> dict:
        company = self._get_company(company_id)
        if company is None:
            return {"success": False, "error": "Company not found."}
        company.status = "active"
        company.lifecycle_state = "active"
        company.suspended_at = None
        company.suspended_reason = ""
        self._session.flush()
        return {"success": True}

    def archive_company(self, company_id: int, admin_user_id: int) -> dict:
        company = self._get_company(company_id)
        if company is None:
            return {"success": False, "error": "Company not found."}
        company.status = "archived"
        company.lifecycle_state = "archived"
        company.archived_at = datetime.now(UTC).replace(tzinfo=None)
        self._session.flush()
        logger.info("Company %s archived by admin %s", company_id, admin_user_id)
        return {"success": True}

    def upgrade_plan(
        self,
        company_id: int,
        new_plan: str,
        billing_cycle: str = "monthly",
    ) -> dict:
        from infrastructure.database.models.enterprise_models import CompanySubscriptionORM
        company = self._get_company(company_id)
        if company is None:
            return {"success": False, "error": "Company not found."}
        if new_plan not in SUBSCRIPTION_PLANS:
            return {"success": False, "error": f"Unknown plan: {new_plan}"}

        plan = SUBSCRIPTION_PLANS[new_plan]
        now = datetime.now(UTC).replace(tzinfo=None)
        end = now + timedelta(days=30 if billing_cycle == "monthly" else 365)

        company.subscription_plan = new_plan
        company.max_users = plan["max_users"]
        company.max_properties = plan["max_properties"]
        company.max_storage_gb = plan["max_storage_gb"]
        company.max_api_calls_per_day = plan["max_api_calls_per_day"]
        company.subscription_expires_at = end

        sub = CompanySubscriptionORM(
            company_id=company_id,
            plan_name=new_plan,
            billing_cycle=billing_cycle,
            status="active",
            starts_at=now,
            ends_at=end,
        )
        self._session.add(sub)
        self._session.flush()

        return {"success": True, "new_plan": new_plan, "expires_at": end.isoformat()}

    # ------------------------------------------------------------------
    # Settings
    # ------------------------------------------------------------------

    def update_settings(self, company_id: int, settings_data: dict) -> dict:
        from infrastructure.database.models.enterprise_models import CompanySettingsORM
        settings = (
            self._session.query(CompanySettingsORM)
            .filter_by(company_id=company_id)
            .first()
        )
        if settings is None:
            settings = CompanySettingsORM(company_id=company_id)
            self._session.add(settings)

        updatable = [
            "logo_url", "favicon_url", "primary_color", "secondary_color",
            "font_family", "theme_mode", "default_language", "default_currency",
            "date_format", "time_format", "rtl_enabled",
            "late_fee_percentage", "grace_period_days",
            "contract_expiry_reminder_days", "rent_reminder_days",
            "auto_generate_invoices", "require_approval_for_contracts",
            "require_approval_for_expenses",
            "email_notifications_enabled", "sms_notifications_enabled",
            "whatsapp_notifications_enabled",
        ]
        for field in updatable:
            if field in settings_data:
                setattr(settings, field, settings_data[field])

        self._session.flush()
        return {"success": True}

    def get_settings(self, company_id: int) -> Optional[dict]:
        from infrastructure.database.models.enterprise_models import CompanySettingsORM
        settings = (
            self._session.query(CompanySettingsORM)
            .filter_by(company_id=company_id)
            .first()
        )
        if settings is None:
            return None
        return {
            "logo_url": settings.logo_url,
            "favicon_url": settings.favicon_url,
            "primary_color": settings.primary_color,
            "secondary_color": settings.secondary_color,
            "font_family": settings.font_family,
            "theme_mode": settings.theme_mode,
            "default_language": settings.default_language,
            "default_currency": settings.default_currency,
            "date_format": settings.date_format,
            "time_format": settings.time_format,
            "rtl_enabled": settings.rtl_enabled,
            "late_fee_percentage": float(settings.late_fee_percentage),
            "grace_period_days": settings.grace_period_days,
            "contract_expiry_reminder_days": settings.contract_expiry_reminder_days,
            "rent_reminder_days": settings.rent_reminder_days,
            "auto_generate_invoices": settings.auto_generate_invoices,
            "require_approval_for_contracts": settings.require_approval_for_contracts,
            "require_approval_for_expenses": settings.require_approval_for_expenses,
            "modules_enabled": settings.modules_enabled,
        }

    # ------------------------------------------------------------------
    # Feature flags
    # ------------------------------------------------------------------

    def set_feature_flag(
        self,
        company_id: int,
        flag_key: str,
        flag_value: bool,
        enabled_by: Optional[int] = None,
        description: str = "",
    ) -> None:
        import json
        from infrastructure.database.models.enterprise_models import CompanyFeatureFlagORM
        flag = (
            self._session.query(CompanyFeatureFlagORM)
            .filter_by(company_id=company_id, flag_key=flag_key)
            .first()
        )
        if flag is None:
            flag = CompanyFeatureFlagORM(
                company_id=company_id,
                flag_key=flag_key,
                description=description,
            )
            self._session.add(flag)
        flag.flag_value = json.dumps(flag_value)
        flag.enabled_by_user_id = enabled_by
        self._session.flush()

    def get_feature_flags(self, company_id: int) -> dict:
        from infrastructure.database.models.enterprise_models import CompanyFeatureFlagORM
        import json
        flags = (
            self._session.query(CompanyFeatureFlagORM)
            .filter_by(company_id=company_id)
            .all()
        )
        result = {}
        for f in flags:
            try:
                result[f.flag_key] = json.loads(f.flag_value)
            except Exception:
                result[f.flag_key] = f.flag_value
        return result

    # ------------------------------------------------------------------
    # Analytics
    # ------------------------------------------------------------------

    def record_usage(
        self,
        company_id: int,
        *,
        api_calls: int = 0,
        storage_mb: int = 0,
        notifications: int = 0,
        logins: int = 0,
        page_views: int = 0,
    ) -> None:
        """Record daily usage metrics for a company."""
        from infrastructure.database.models.enterprise_models import CompanyUsageMetricORM
        today = date.today()
        metric = (
            self._session.query(CompanyUsageMetricORM)
            .filter_by(company_id=company_id, metric_date=today)
            .first()
        )
        if metric is None:
            metric = CompanyUsageMetricORM(company_id=company_id, metric_date=today)
            self._session.add(metric)

        metric.api_calls_count += api_calls
        metric.storage_used_mb = max(metric.storage_used_mb, storage_mb)
        metric.notifications_sent += notifications
        metric.logins_count += logins
        metric.page_views_count += page_views
        self._session.flush()

    def get_usage_analytics(self, company_id: int, days: int = 30) -> dict:
        from infrastructure.database.models.enterprise_models import CompanyUsageMetricORM
        from sqlalchemy import func
        cutoff = date.today() - timedelta(days=days)
        metrics = (
            self._session.query(CompanyUsageMetricORM)
            .filter(
                CompanyUsageMetricORM.company_id == company_id,
                CompanyUsageMetricORM.metric_date >= cutoff,
            )
            .order_by(CompanyUsageMetricORM.metric_date.asc())
            .all()
        )
        totals = {
            "api_calls": sum(m.api_calls_count for m in metrics),
            "notifications_sent": sum(m.notifications_sent for m in metrics),
            "logins": sum(m.logins_count for m in metrics),
            "page_views": sum(m.page_views_count for m in metrics),
            "peak_storage_mb": max((m.storage_used_mb for m in metrics), default=0),
        }
        daily = [
            {
                "date": m.metric_date.isoformat() if hasattr(m.metric_date, 'isoformat') else str(m.metric_date),
                "api_calls": m.api_calls_count,
                "logins": m.logins_count,
                "notifications": m.notifications_sent,
            }
            for m in metrics
        ]
        return {"period_days": days, "totals": totals, "daily": daily}

    def get_company_overview(self, company_id: int) -> Optional[dict]:
        company = self._get_company(company_id)
        if company is None:
            return None
        plan = SUBSCRIPTION_PLANS.get(company.subscription_plan, {})
        return {
            "id": company.id,
            "slug": company.slug,
            "name": company.name,
            "name_ar": company.name_ar,
            "status": company.status,
            "subscription_plan": company.subscription_plan,
            "plan_display_name": plan.get("name", company.subscription_plan),
            "trial_ends_at": company.trial_ends_at.isoformat() if company.trial_ends_at else None,
            "subscription_expires_at": company.subscription_expires_at.isoformat() if company.subscription_expires_at else None,
            "max_users": company.max_users,
            "max_properties": company.max_properties,
            "max_storage_gb": company.max_storage_gb,
            "max_api_calls_per_day": company.max_api_calls_per_day,
            "admin_email": company.admin_email,
            "country": company.country,
            "timezone": company.timezone,
            "created_at": company.created_at.isoformat(),
        }

    def list_companies(
        self,
        status: Optional[str] = None,
        plan: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict:
        from infrastructure.database.models.enterprise_models import CompanyTenantORM
        q = self._session.query(CompanyTenantORM)
        if status:
            q = q.filter_by(status=status)
        if plan:
            q = q.filter_by(subscription_plan=plan)
        total = q.count()
        companies = (
            q.order_by(CompanyTenantORM.created_at.desc())
            .limit(limit).offset(offset).all()
        )
        return {
            "total": total,
            "companies": [self.get_company_overview(c.id) for c in companies],
        }

    def get_subscription_plans(self) -> dict:
        return SUBSCRIPTION_PLANS

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _get_company(self, company_id: int):
        from infrastructure.database.models.enterprise_models import CompanyTenantORM
        return self._session.query(CompanyTenantORM).filter_by(id=company_id).first()
