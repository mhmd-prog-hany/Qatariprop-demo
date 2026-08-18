"""
infrastructure/database/models/enterprise_models.py
======================================================
ORM models for QatariProp Enterprise Premium vNext.
Additive — no existing models modified.

Covers:
  • Feature 1: Enterprise Multi-Tenant 2.0
  • Feature 2: Enterprise Security (2FA + SSO)
  • Feature 3: White Label Platform
  • Feature 4: Enterprise API Platform
  • Feature 5: Unified Notification Center
  • Feature 6: Workflow & Approvals Engine
"""
from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean, Date, DateTime, ForeignKey, Integer,
    Numeric, String, Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from infrastructure.database.base import Base

if TYPE_CHECKING:
    pass


# ===========================================================================
# FEATURE 1: Enterprise Multi-Tenant 2.0
# ===========================================================================

class CompanyTenantORM(Base):
    """SaaS organization / company account."""
    __tablename__ = "company_tenants"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    slug: Mapped[str] = mapped_column(String(100), nullable=False, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(300), default="")
    legal_name: Mapped[str] = mapped_column(String(300), default="")
    status: Mapped[str] = mapped_column(String(30), default="active", index=True)
    lifecycle_state: Mapped[str] = mapped_column(String(30), default="active")
    subscription_plan: Mapped[str] = mapped_column(String(50), default="basic", index=True)
    subscription_expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    trial_ends_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    max_users: Mapped[int] = mapped_column(Integer, default=10)
    max_properties: Mapped[int] = mapped_column(Integer, default=100)
    max_storage_gb: Mapped[int] = mapped_column(Integer, default=5)
    max_api_calls_per_day: Mapped[int] = mapped_column(Integer, default=1000)
    owner_user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    admin_email: Mapped[str] = mapped_column(String(200), default="")
    phone: Mapped[str] = mapped_column(String(50), default="")
    country: Mapped[str] = mapped_column(String(10), default="QA")
    timezone: Mapped[str] = mapped_column(String(60), default="Asia/Qatar")
    suspended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    suspended_reason: Mapped[str] = mapped_column(Text, default="")
    archived_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    migration_source: Mapped[str] = mapped_column(String(200), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    metadata_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC).replace(tzinfo=None),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None),
    )

    settings: Mapped[CompanySettingsORM | None] = relationship(
        "CompanySettingsORM", back_populates="company", uselist=False, lazy="select"
    )
    feature_flags: Mapped[list[CompanyFeatureFlagORM]] = relationship(
        "CompanyFeatureFlagORM", back_populates="company", lazy="select"
    )
    usage_metrics: Mapped[list[CompanyUsageMetricORM]] = relationship(
        "CompanyUsageMetricORM", back_populates="company", lazy="select"
    )
    subscriptions: Mapped[list[CompanySubscriptionORM]] = relationship(
        "CompanySubscriptionORM", back_populates="company", lazy="select"
    )
    brand: Mapped[WhiteLabelBrandORM | None] = relationship(
        "WhiteLabelBrandORM", back_populates="company", uselist=False, lazy="select"
    )
    domains: Mapped[list[WhiteLabelDomainORM]] = relationship(
        "WhiteLabelDomainORM", back_populates="company", lazy="select"
    )
    themes: Mapped[list[WhiteLabelThemeORM]] = relationship(
        "WhiteLabelThemeORM", back_populates="company", lazy="select"
    )
    sso_configs: Mapped[list[SSOConfigurationORM]] = relationship(
        "SSOConfigurationORM", back_populates="company", lazy="select"
    )

    @property
    def is_active(self) -> bool:
        return self.status == "active"

    @property
    def is_suspended(self) -> bool:
        return self.status == "suspended"

    def get_feature_flag(self, key: str, default: bool = False) -> bool:
        for flag in self.feature_flags:
            if flag.flag_key == key:
                try:
                    return json.loads(flag.flag_value)
                except Exception:
                    return flag.flag_value.lower() in ("true", "1", "yes")
        return default

    def __repr__(self) -> str:
        return f"<CompanyTenantORM id={self.id} slug={self.slug!r} plan={self.subscription_plan!r}>"


class CompanySettingsORM(Base):
    """Per-company branding, locale and business rule configuration."""
    __tablename__ = "company_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(Integer, ForeignKey("company_tenants.id"), nullable=False, unique=True, index=True)
    logo_url: Mapped[str] = mapped_column(String(500), default="")
    favicon_url: Mapped[str] = mapped_column(String(500), default="")
    primary_color: Mapped[str] = mapped_column(String(20), default="#1a56db")
    secondary_color: Mapped[str] = mapped_column(String(20), default="#7e3af2")
    font_family: Mapped[str] = mapped_column(String(100), default="Inter")
    theme_mode: Mapped[str] = mapped_column(String(20), default="light")
    default_language: Mapped[str] = mapped_column(String(5), default="ar")
    default_currency: Mapped[str] = mapped_column(String(10), default="QAR")
    date_format: Mapped[str] = mapped_column(String(30), default="DD/MM/YYYY")
    time_format: Mapped[str] = mapped_column(String(10), default="12h")
    number_format: Mapped[str] = mapped_column(String(20), default="1,234.56")
    rtl_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    late_fee_percentage: Mapped[float] = mapped_column(Numeric(6, 2), default=5.00)
    grace_period_days: Mapped[int] = mapped_column(Integer, default=5)
    contract_expiry_reminder_days: Mapped[int] = mapped_column(Integer, default=30)
    rent_reminder_days: Mapped[int] = mapped_column(Integer, default=7)
    auto_generate_invoices: Mapped[bool] = mapped_column(Boolean, default=True)
    require_approval_for_contracts: Mapped[bool] = mapped_column(Boolean, default=False)
    require_approval_for_expenses: Mapped[bool] = mapped_column(Boolean, default=False)
    email_notifications_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    sms_notifications_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    whatsapp_notifications_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    modules_enabled_json: Mapped[str] = mapped_column(Text, default='["properties","tenants","contracts","payments","maintenance"]')
    custom_fields_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC).replace(tzinfo=None),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None),
    )

    company: Mapped[CompanyTenantORM] = relationship("CompanyTenantORM", back_populates="settings")

    @property
    def modules_enabled(self) -> list[str]:
        try:
            return json.loads(self.modules_enabled_json)
        except Exception:
            return []


class CompanyFeatureFlagORM(Base):
    __tablename__ = "company_feature_flags"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(Integer, ForeignKey("company_tenants.id"), nullable=False, index=True)
    flag_key: Mapped[str] = mapped_column(String(100), nullable=False)
    flag_value: Mapped[str] = mapped_column(Text, default="false")
    description: Mapped[str] = mapped_column(String(300), default="")
    enabled_by_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC).replace(tzinfo=None),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None),
    )

    company: Mapped[CompanyTenantORM] = relationship("CompanyTenantORM", back_populates="feature_flags")


class CompanyUsageMetricORM(Base):
    __tablename__ = "company_usage_metrics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(Integer, ForeignKey("company_tenants.id"), nullable=False, index=True)
    metric_date: Mapped[datetime] = mapped_column(Date, nullable=False)
    active_users: Mapped[int] = mapped_column(Integer, default=0)
    total_properties: Mapped[int] = mapped_column(Integer, default=0)
    total_tenants: Mapped[int] = mapped_column(Integer, default=0)
    total_contracts: Mapped[int] = mapped_column(Integer, default=0)
    api_calls_count: Mapped[int] = mapped_column(Integer, default=0)
    storage_used_mb: Mapped[int] = mapped_column(Integer, default=0)
    notifications_sent: Mapped[int] = mapped_column(Integer, default=0)
    logins_count: Mapped[int] = mapped_column(Integer, default=0)
    page_views_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))

    company: Mapped[CompanyTenantORM] = relationship("CompanyTenantORM", back_populates="usage_metrics")


class CompanySubscriptionORM(Base):
    __tablename__ = "company_subscriptions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(Integer, ForeignKey("company_tenants.id"), nullable=False, index=True)
    plan_name: Mapped[str] = mapped_column(String(50), nullable=False)
    billing_cycle: Mapped[str] = mapped_column(String(20), default="monthly")
    amount: Mapped[float] = mapped_column(Numeric(12, 2), default=0)
    currency: Mapped[str] = mapped_column(String(10), default="QAR")
    status: Mapped[str] = mapped_column(String(30), default="active", index=True)
    starts_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    auto_renew: Mapped[bool] = mapped_column(Boolean, default=True)
    payment_method: Mapped[str] = mapped_column(String(50), default="")
    external_subscription_id: Mapped[str] = mapped_column(String(200), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC).replace(tzinfo=None),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None),
    )

    company: Mapped[CompanyTenantORM] = relationship("CompanyTenantORM", back_populates="subscriptions")


# ===========================================================================
# FEATURE 2: Enterprise Security
# ===========================================================================

class User2FASettingsORM(Base):
    """TOTP + backup codes + device trust per user."""
    __tablename__ = "user_2fa_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, unique=True, index=True)
    totp_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    totp_secret: Mapped[str] = mapped_column(String(200), default="")
    totp_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    backup_codes_json: Mapped[str] = mapped_column(Text, default="[]")
    backup_codes_generated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    backup_codes_used_count: Mapped[int] = mapped_column(Integer, default=0)
    recovery_email: Mapped[str] = mapped_column(String(200), default="")
    recovery_phone: Mapped[str] = mapped_column(String(50), default="")
    last_2fa_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    failed_attempts: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    enforce_2fa: Mapped[bool] = mapped_column(Boolean, default=False)
    admin_enforced_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC).replace(tzinfo=None),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None),
    )

    @property
    def backup_codes(self) -> list[str]:
        try:
            return json.loads(self.backup_codes_json)
        except Exception:
            return []

    @property
    def is_locked(self) -> bool:
        if self.locked_until is None:
            return False
        return datetime.now(UTC).replace(tzinfo=None) < self.locked_until

    def __repr__(self) -> str:
        return f"<User2FASettingsORM user_id={self.user_id} totp_enabled={self.totp_enabled}>"


class UserTrustedDeviceORM(Base):
    """Device fingerprints that bypass 2FA challenge."""
    __tablename__ = "user_trusted_devices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    device_fingerprint: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    device_name: Mapped[str] = mapped_column(String(200), default="")
    device_type: Mapped[str] = mapped_column(String(50), default="browser")
    browser: Mapped[str] = mapped_column(String(100), default="")
    os: Mapped[str] = mapped_column(String(100), default="")
    ip_address: Mapped[str] = mapped_column(String(60), default="")
    trusted_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    is_revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    @property
    def is_expired(self) -> bool:
        if self.expires_at is None:
            return False
        return datetime.now(UTC).replace(tzinfo=None) > self.expires_at

    @property
    def is_valid(self) -> bool:
        return not self.is_revoked and not self.is_expired


class SSOConfigurationORM(Base):
    """SAML2 / OIDC / OAuth2 SSO provider configuration per company."""
    __tablename__ = "sso_configurations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(Integer, ForeignKey("company_tenants.id"), nullable=False, index=True)
    provider_type: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    provider_name: Mapped[str] = mapped_column(String(100), nullable=False)
    display_name: Mapped[str] = mapped_column(String(200), default="")
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    # SAML
    saml_entity_id: Mapped[str] = mapped_column(String(500), default="")
    saml_sso_url: Mapped[str] = mapped_column(String(500), default="")
    saml_slo_url: Mapped[str] = mapped_column(String(500), default="")
    saml_certificate: Mapped[str] = mapped_column(Text, default="")
    saml_attribute_mapping_json: Mapped[str] = mapped_column(Text, default="{}")
    # OIDC / OAuth2
    client_id: Mapped[str] = mapped_column(String(300), default="")
    client_secret_enc: Mapped[str] = mapped_column(String(500), default="")
    discovery_url: Mapped[str] = mapped_column(String(500), default="")
    authorization_endpoint: Mapped[str] = mapped_column(String(500), default="")
    token_endpoint: Mapped[str] = mapped_column(String(500), default="")
    userinfo_endpoint: Mapped[str] = mapped_column(String(500), default="")
    scopes: Mapped[str] = mapped_column(String(300), default="openid email profile")
    callback_url: Mapped[str] = mapped_column(String(500), default="")
    # Provisioning
    auto_provision_users: Mapped[bool] = mapped_column(Boolean, default=True)
    default_role_for_sso_users: Mapped[str] = mapped_column(String(20), default="staff")
    group_mapping_json: Mapped[str] = mapped_column(Text, default="{}")
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC).replace(tzinfo=None),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None),
    )

    company: Mapped[CompanyTenantORM] = relationship("CompanyTenantORM", back_populates="sso_configs")
    sessions: Mapped[list[SSOSessionORM]] = relationship("SSOSessionORM", back_populates="sso_config", lazy="select")

    @property
    def attribute_mapping(self) -> dict:
        try:
            return json.loads(self.saml_attribute_mapping_json)
        except Exception:
            return {}


class SSOSessionORM(Base):
    __tablename__ = "sso_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    sso_config_id: Mapped[int] = mapped_column(Integer, ForeignKey("sso_configurations.id"), nullable=False, index=True)
    session_index: Mapped[str] = mapped_column(String(300), default="")
    name_id: Mapped[str] = mapped_column(String(300), default="")
    external_user_id: Mapped[str] = mapped_column(String(300), default="")
    ip_address: Mapped[str] = mapped_column(String(60), default="")
    user_agent: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    logged_out_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    sso_config: Mapped[SSOConfigurationORM] = relationship("SSOConfigurationORM", back_populates="sessions")


# ===========================================================================
# FEATURE 3: White Label Platform
# ===========================================================================

class WhiteLabelBrandORM(Base):
    """Complete per-company branding configuration."""
    __tablename__ = "white_label_brands"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(Integer, ForeignKey("company_tenants.id"), nullable=False, index=True)
    brand_name: Mapped[str] = mapped_column(String(300), nullable=False)
    brand_name_ar: Mapped[str] = mapped_column(String(300), default="")
    tagline: Mapped[str] = mapped_column(String(500), default="")
    tagline_ar: Mapped[str] = mapped_column(String(500), default="")
    logo_light_url: Mapped[str] = mapped_column(String(500), default="")
    logo_dark_url: Mapped[str] = mapped_column(String(500), default="")
    logo_icon_url: Mapped[str] = mapped_column(String(500), default="")
    favicon_url: Mapped[str] = mapped_column(String(500), default="")
    # Colors
    color_primary: Mapped[str] = mapped_column(String(20), default="#1a56db")
    color_secondary: Mapped[str] = mapped_column(String(20), default="#7e3af2")
    color_accent: Mapped[str] = mapped_column(String(20), default="#0ea5e9")
    color_background: Mapped[str] = mapped_column(String(20), default="#ffffff")
    color_surface: Mapped[str] = mapped_column(String(20), default="#f9fafb")
    color_text_primary: Mapped[str] = mapped_column(String(20), default="#111827")
    color_text_secondary: Mapped[str] = mapped_column(String(20), default="#6b7280")
    color_border: Mapped[str] = mapped_column(String(20), default="#e5e7eb")
    color_error: Mapped[str] = mapped_column(String(20), default="#ef4444")
    color_success: Mapped[str] = mapped_column(String(20), default="#22c55e")
    color_warning: Mapped[str] = mapped_column(String(20), default="#f59e0b")
    # Typography
    font_heading: Mapped[str] = mapped_column(String(100), default="Inter")
    font_body: Mapped[str] = mapped_column(String(100), default="Inter")
    font_arabic: Mapped[str] = mapped_column(String(100), default="Cairo")
    # Identity
    company_legal_name: Mapped[str] = mapped_column(String(300), default="")
    company_legal_name_ar: Mapped[str] = mapped_column(String(300), default="")
    footer_text: Mapped[str] = mapped_column(String(500), default="")
    copyright_text: Mapped[str] = mapped_column(String(300), default="")
    # Communications
    email_from_name: Mapped[str] = mapped_column(String(200), default="")
    email_from_address: Mapped[str] = mapped_column(String(200), default="")
    email_header_color: Mapped[str] = mapped_column(String(20), default="#1a56db")
    email_footer_text: Mapped[str] = mapped_column(Text, default="")
    pdf_header_html: Mapped[str] = mapped_column(Text, default="")
    pdf_footer_html: Mapped[str] = mapped_column(Text, default="")
    report_cover_image_url: Mapped[str] = mapped_column(String(500), default="")
    # Advanced
    custom_css: Mapped[str] = mapped_column(Text, default="")
    custom_js: Mapped[str] = mapped_column(Text, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC).replace(tzinfo=None),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None),
    )

    company: Mapped[CompanyTenantORM] = relationship("CompanyTenantORM", back_populates="brand")

    def to_css_variables(self) -> str:
        """Generate CSS custom properties for theme injection."""
        return f"""
:root {{
  --color-primary: {self.color_primary};
  --color-secondary: {self.color_secondary};
  --color-accent: {self.color_accent};
  --color-background: {self.color_background};
  --color-surface: {self.color_surface};
  --color-text-primary: {self.color_text_primary};
  --color-text-secondary: {self.color_text_secondary};
  --color-border: {self.color_border};
  --color-error: {self.color_error};
  --color-success: {self.color_success};
  --color-warning: {self.color_warning};
  --font-heading: '{self.font_heading}', sans-serif;
  --font-body: '{self.font_body}', sans-serif;
  --font-arabic: '{self.font_arabic}', sans-serif;
}}
{self.custom_css}
""".strip()

    def __repr__(self) -> str:
        return f"<WhiteLabelBrandORM company_id={self.company_id} brand={self.brand_name!r}>"


class WhiteLabelDomainORM(Base):
    __tablename__ = "white_label_domains"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(Integer, ForeignKey("company_tenants.id"), nullable=False, index=True)
    domain: Mapped[str] = mapped_column(String(300), nullable=False, unique=True, index=True)
    domain_type: Mapped[str] = mapped_column(String(20), default="subdomain")
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    ssl_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    ssl_certificate_expiry: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    verification_token: Mapped[str] = mapped_column(String(100), default="")
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    dns_record_type: Mapped[str] = mapped_column(String(10), default="CNAME")
    dns_record_value: Mapped[str] = mapped_column(String(300), default="")
    redirect_to_www: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC).replace(tzinfo=None),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None),
    )

    company: Mapped[CompanyTenantORM] = relationship("CompanyTenantORM", back_populates="domains")


class WhiteLabelThemeORM(Base):
    __tablename__ = "white_label_themes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(Integer, ForeignKey("company_tenants.id"), nullable=False, index=True)
    theme_name: Mapped[str] = mapped_column(String(100), nullable=False)
    theme_type: Mapped[str] = mapped_column(String(20), default="light")
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)
    css_variables_json: Mapped[str] = mapped_column(Text, default="{}")
    component_overrides_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC).replace(tzinfo=None),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None),
    )

    company: Mapped[CompanyTenantORM] = relationship("CompanyTenantORM", back_populates="themes")


# ===========================================================================
# FEATURE 4: Enterprise API Platform
# ===========================================================================

class APIKeyORM(Base):
    """Tenant API key with scopes and rate limiting."""
    __tablename__ = "api_keys"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    company_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("company_tenants.id"), nullable=True)
    key_name: Mapped[str] = mapped_column(String(200), nullable=False)
    key_prefix: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    key_hash: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    key_last4: Mapped[str] = mapped_column(String(4), default="")
    scopes_json: Mapped[str] = mapped_column(Text, default='["read"]')
    environment: Mapped[str] = mapped_column(String(20), default="live")
    rate_limit_per_minute: Mapped[int] = mapped_column(Integer, default=60)
    rate_limit_per_day: Mapped[int] = mapped_column(Integer, default=10000)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_used_ip: Mapped[str] = mapped_column(String(60), default="")
    total_requests: Mapped[int] = mapped_column(Integer, default=0)
    description: Mapped[str] = mapped_column(Text, default="")
    webhook_secret: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    revoke_reason: Mapped[str] = mapped_column(String(300), default="")

    deliveries: Mapped[list[WebhookDeliveryORM]] = relationship(
        "WebhookDeliveryORM", secondary="webhook_endpoints",
        primaryjoin="APIKeyORM.owner_user_id == WebhookEndpointORM.owner_user_id",
        secondaryjoin="WebhookEndpointORM.id == WebhookDeliveryORM.webhook_id",
        viewonly=True, lazy="select",
    )

    @property
    def scopes(self) -> list[str]:
        try:
            return json.loads(self.scopes_json)
        except Exception:
            return []

    def has_scope(self, scope: str) -> bool:
        return scope in self.scopes or "admin" in self.scopes

    @property
    def is_expired(self) -> bool:
        if self.expires_at is None:
            return False
        return datetime.now(UTC).replace(tzinfo=None) > self.expires_at

    @property
    def is_valid(self) -> bool:
        return self.is_active and not self.is_expired and self.revoked_at is None

    def __repr__(self) -> str:
        return f"<APIKeyORM id={self.id} prefix={self.key_prefix!r} owner={self.owner_user_id}>"


class WebhookEndpointORM(Base):
    __tablename__ = "webhook_endpoints"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    company_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("company_tenants.id"), nullable=True)
    endpoint_url: Mapped[str] = mapped_column(String(800), nullable=False)
    description: Mapped[str] = mapped_column(String(300), default="")
    events_json: Mapped[str] = mapped_column(Text, default='["*"]')
    secret_key: Mapped[str] = mapped_column(String(200), default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    signing_algorithm: Mapped[str] = mapped_column(String(20), default="hmac_sha256")
    timeout_seconds: Mapped[int] = mapped_column(Integer, default=30)
    retry_count: Mapped[int] = mapped_column(Integer, default=3)
    last_triggered_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    total_deliveries: Mapped[int] = mapped_column(Integer, default=0)
    failed_deliveries: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC).replace(tzinfo=None),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None),
    )

    deliveries: Mapped[list[WebhookDeliveryORM]] = relationship(
        "WebhookDeliveryORM", back_populates="webhook", lazy="select"
    )

    @property
    def subscribed_events(self) -> list[str]:
        try:
            return json.loads(self.events_json)
        except Exception:
            return ["*"]

    def subscribes_to(self, event_type: str) -> bool:
        events = self.subscribed_events
        return "*" in events or event_type in events


class WebhookDeliveryORM(Base):
    __tablename__ = "webhook_deliveries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    webhook_id: Mapped[int] = mapped_column(Integer, ForeignKey("webhook_endpoints.id"), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    event_id: Mapped[str] = mapped_column(String(100), default="")
    payload_json: Mapped[str] = mapped_column(Text, default="{}")
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0)
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    next_retry_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    response_status_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    response_body: Mapped[str] = mapped_column(Text, default="")
    error_message: Mapped[str] = mapped_column(Text, default="")
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None), index=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    webhook: Mapped[WebhookEndpointORM] = relationship("WebhookEndpointORM", back_populates="deliveries")


# ===========================================================================
# FEATURE 5: Unified Notification Center
# ===========================================================================

class NotificationMessageORM(Base):
    """Notification inbox — all channels, all recipients."""
    __tablename__ = "notification_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    recipient_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    recipient_email: Mapped[str] = mapped_column(String(200), default="")
    recipient_phone: Mapped[str] = mapped_column(String(50), default="")
    notification_type: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    channel: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    title_ar: Mapped[str] = mapped_column(String(500), default="")
    body: Mapped[str] = mapped_column(Text, nullable=False)
    body_ar: Mapped[str] = mapped_column(Text, default="")
    action_url: Mapped[str] = mapped_column(String(500), default="")
    action_label: Mapped[str] = mapped_column(String(100), default="")
    icon: Mapped[str] = mapped_column(String(50), default="bell")
    priority: Mapped[str] = mapped_column(String(20), default="normal")
    template_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    data_json: Mapped[str] = mapped_column(Text, default="{}")
    status: Mapped[str] = mapped_column(String(30), default="pending", index=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    failed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    error_message: Mapped[str] = mapped_column(Text, default="")
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    external_message_id: Mapped[str] = mapped_column(String(300), default="")
    entity_type: Mapped[str] = mapped_column(String(50), default="", index=True)
    entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    thread_id: Mapped[str] = mapped_column(String(100), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None), index=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    @property
    def data(self) -> dict:
        try:
            return json.loads(self.data_json)
        except Exception:
            return {}

    def mark_read(self) -> None:
        self.is_read = True
        self.read_at = datetime.now(UTC).replace(tzinfo=None)
        self.status = "read"

    def __repr__(self) -> str:
        return f"<NotificationMessageORM id={self.id} type={self.notification_type!r} channel={self.channel!r}>"


class NotificationTemplateORM(Base):
    __tablename__ = "notification_templates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    company_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("company_tenants.id"), nullable=True, index=True)
    template_key: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    channel: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    notification_type: Mapped[str] = mapped_column(String(60), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    subject_en: Mapped[str] = mapped_column(String(500), default="")
    subject_ar: Mapped[str] = mapped_column(String(500), default="")
    body_html_en: Mapped[str] = mapped_column(Text, default="")
    body_html_ar: Mapped[str] = mapped_column(Text, default="")
    body_text_en: Mapped[str] = mapped_column(Text, default="")
    body_text_ar: Mapped[str] = mapped_column(Text, default="")
    variables_json: Mapped[str] = mapped_column(Text, default="[]")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC).replace(tzinfo=None),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None),
    )

    @property
    def variables(self) -> list[str]:
        try:
            return json.loads(self.variables_json)
        except Exception:
            return []


class NotificationPreferenceORM(Base):
    __tablename__ = "notification_preferences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    notification_type: Mapped[str] = mapped_column(String(60), nullable=False)
    channel_in_app: Mapped[bool] = mapped_column(Boolean, default=True)
    channel_email: Mapped[bool] = mapped_column(Boolean, default=True)
    channel_sms: Mapped[bool] = mapped_column(Boolean, default=False)
    channel_push: Mapped[bool] = mapped_column(Boolean, default=True)
    channel_whatsapp: Mapped[bool] = mapped_column(Boolean, default=False)
    frequency: Mapped[str] = mapped_column(String(20), default="immediate")
    quiet_hours_start: Mapped[str] = mapped_column(String(5), default="22:00")
    quiet_hours_end: Mapped[str] = mapped_column(String(5), default="08:00")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC).replace(tzinfo=None),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None),
    )

    def channel_enabled(self, channel: str) -> bool:
        mapping = {
            "in_app": self.channel_in_app,
            "email": self.channel_email,
            "sms": self.channel_sms,
            "push": self.channel_push,
            "whatsapp": self.channel_whatsapp,
        }
        return mapping.get(channel, False)


class NotificationPolicyORM(Base):
    __tablename__ = "notification_policies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    company_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("company_tenants.id"), nullable=True)
    policy_name: Mapped[str] = mapped_column(String(200), nullable=False)
    policy_type: Mapped[str] = mapped_column(String(30), default="broadcast")
    target_audience: Mapped[str] = mapped_column(String(50), default="all")
    notification_type: Mapped[str] = mapped_column(String(60), default="general")
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    title_ar: Mapped[str] = mapped_column(String(500), default="")
    body: Mapped[str] = mapped_column(Text, nullable=False)
    body_ar: Mapped[str] = mapped_column(Text, default="")
    channels_json: Mapped[str] = mapped_column(Text, default='["in_app"]')
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    send_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    recipient_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))

    @property
    def channels(self) -> list[str]:
        try:
            return json.loads(self.channels_json)
        except Exception:
            return ["in_app"]


# ===========================================================================
# FEATURE 6: Workflow & Approvals Engine
# ===========================================================================

class WorkflowDefinitionORM(Base):
    """Configurable workflow template."""
    __tablename__ = "workflow_definitions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    company_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("company_tenants.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(200), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    workflow_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    trigger_event: Mapped[str] = mapped_column(String(100), default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    version: Mapped[int] = mapped_column(Integer, default=1)
    sla_hours: Mapped[int] = mapped_column(Integer, default=24)
    auto_approve_after_hours: Mapped[int | None] = mapped_column(Integer, nullable=True)
    on_approval_actions_json: Mapped[str] = mapped_column(Text, default="[]")
    on_rejection_actions_json: Mapped[str] = mapped_column(Text, default="[]")
    conditions_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC).replace(tzinfo=None),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None),
    )

    steps: Mapped[list[WorkflowStepORM]] = relationship(
        "WorkflowStepORM", back_populates="workflow",
        order_by="WorkflowStepORM.step_order", lazy="select"
    )
    instances: Mapped[list[WorkflowInstanceORM]] = relationship(
        "WorkflowInstanceORM", back_populates="workflow", lazy="select"
    )

    @property
    def conditions(self) -> dict:
        try:
            return json.loads(self.conditions_json)
        except Exception:
            return {}

    def __repr__(self) -> str:
        return f"<WorkflowDefinitionORM id={self.id} type={self.workflow_type!r} name={self.name!r}>"


class WorkflowStepORM(Base):
    __tablename__ = "workflow_steps"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workflow_id: Mapped[int] = mapped_column(Integer, ForeignKey("workflow_definitions.id"), nullable=False, index=True)
    step_order: Mapped[int] = mapped_column(Integer, nullable=False)
    step_name: Mapped[str] = mapped_column(String(200), nullable=False)
    step_name_ar: Mapped[str] = mapped_column(String(200), default="")
    step_type: Mapped[str] = mapped_column(String(30), default="approval")
    approver_type: Mapped[str] = mapped_column(String(30), default="role")
    approver_role: Mapped[str] = mapped_column(String(20), default="")
    approver_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    approver_expression: Mapped[str] = mapped_column(String(300), default="")
    is_optional: Mapped[bool] = mapped_column(Boolean, default=False)
    sla_hours: Mapped[int] = mapped_column(Integer, default=24)
    escalate_after_hours: Mapped[int | None] = mapped_column(Integer, nullable=True)
    escalate_to_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    escalate_to_role: Mapped[str] = mapped_column(String(20), default="")
    allow_delegation: Mapped[bool] = mapped_column(Boolean, default=True)
    require_comment: Mapped[bool] = mapped_column(Boolean, default=False)
    require_attachment: Mapped[bool] = mapped_column(Boolean, default=False)
    parallel_group: Mapped[str] = mapped_column(String(50), default="")
    conditions_json: Mapped[str] = mapped_column(Text, default="{}")
    on_approve_json: Mapped[str] = mapped_column(Text, default="{}")
    on_reject_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))

    workflow: Mapped[WorkflowDefinitionORM] = relationship("WorkflowDefinitionORM", back_populates="steps")
    tasks: Mapped[list[WorkflowTaskORM]] = relationship("WorkflowTaskORM", back_populates="step", lazy="select")


class WorkflowInstanceORM(Base):
    """Running workflow instance (one per approval request)."""
    __tablename__ = "workflow_instances"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    workflow_id: Mapped[int] = mapped_column(Integer, ForeignKey("workflow_definitions.id"), nullable=False, index=True)
    owner_user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    initiated_by_user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    reference_number: Mapped[str] = mapped_column(String(50), nullable=False, unique=True, index=True)
    entity_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    entity_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    entity_data_json: Mapped[str] = mapped_column(Text, default="{}")
    status: Mapped[str] = mapped_column(String(30), default="pending", index=True)
    current_step_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    current_step_order: Mapped[int] = mapped_column(Integer, default=1)
    priority: Mapped[str] = mapped_column(String(20), default="normal")
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    title_ar: Mapped[str] = mapped_column(String(300), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    due_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    sla_deadline: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    escalated: Mapped[bool] = mapped_column(Boolean, default=False)
    escalated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    outcome_notes: Mapped[str] = mapped_column(Text, default="")
    metadata_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None), index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC).replace(tzinfo=None),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None),
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    workflow: Mapped[WorkflowDefinitionORM] = relationship("WorkflowDefinitionORM", back_populates="instances")
    tasks: Mapped[list[WorkflowTaskORM]] = relationship(
        "WorkflowTaskORM", back_populates="instance",
        order_by="WorkflowTaskORM.id", lazy="select"
    )
    audit_trail: Mapped[list[WorkflowAuditTrailORM]] = relationship(
        "WorkflowAuditTrailORM", back_populates="instance",
        order_by="WorkflowAuditTrailORM.created_at", lazy="select"
    )
    escalations: Mapped[list[WorkflowEscalationORM]] = relationship(
        "WorkflowEscalationORM", back_populates="instance", lazy="select"
    )

    @property
    def is_open(self) -> bool:
        return self.status in ("pending", "in_progress")

    @property
    def is_overdue(self) -> bool:
        if not self.sla_deadline or not self.is_open:
            return False
        return datetime.now(UTC).replace(tzinfo=None) > self.sla_deadline

    @property
    def entity_data(self) -> dict:
        try:
            return json.loads(self.entity_data_json)
        except Exception:
            return {}

    def __repr__(self) -> str:
        return f"<WorkflowInstanceORM id={self.id} ref={self.reference_number!r} status={self.status!r}>"


class WorkflowTaskORM(Base):
    """Individual approval task within a workflow instance."""
    __tablename__ = "workflow_tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    instance_id: Mapped[int] = mapped_column(Integer, ForeignKey("workflow_instances.id"), nullable=False, index=True)
    step_id: Mapped[int] = mapped_column(Integer, ForeignKey("workflow_steps.id"), nullable=False)
    assigned_to_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    assigned_to_role: Mapped[str] = mapped_column(String(20), default="")
    delegated_to_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="pending", index=True)
    decision: Mapped[str] = mapped_column(String(20), default="")
    comment: Mapped[str] = mapped_column(Text, default="")
    attachment_url: Mapped[str] = mapped_column(String(500), default="")
    due_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    sla_deadline: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    viewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    reminder_sent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    escalated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))

    instance: Mapped[WorkflowInstanceORM] = relationship("WorkflowInstanceORM", back_populates="tasks")
    step: Mapped[WorkflowStepORM] = relationship("WorkflowStepORM", back_populates="tasks")


class WorkflowEscalationORM(Base):
    __tablename__ = "workflow_escalations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    instance_id: Mapped[int] = mapped_column(Integer, ForeignKey("workflow_instances.id"), nullable=False, index=True)
    task_id: Mapped[int] = mapped_column(Integer, ForeignKey("workflow_tasks.id"), nullable=False, index=True)
    escalated_from_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    escalated_to_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    escalated_to_role: Mapped[str] = mapped_column(String(20), default="")
    reason: Mapped[str] = mapped_column(String(300), default="sla_breach")
    notes: Mapped[str] = mapped_column(Text, default="")
    escalated_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    instance: Mapped[WorkflowInstanceORM] = relationship("WorkflowInstanceORM", back_populates="escalations")


class WorkflowAuditTrailORM(Base):
    __tablename__ = "workflow_audit_trail"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    instance_id: Mapped[int] = mapped_column(Integer, ForeignKey("workflow_instances.id"), nullable=False, index=True)
    actor_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    actor_username: Mapped[str] = mapped_column(String(100), default="system")
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    step_name: Mapped[str] = mapped_column(String(200), default="")
    old_status: Mapped[str] = mapped_column(String(30), default="")
    new_status: Mapped[str] = mapped_column(String(30), default="")
    comment: Mapped[str] = mapped_column(Text, default="")
    ip_address: Mapped[str] = mapped_column(String(60), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None), index=True)

    instance: Mapped[WorkflowInstanceORM] = relationship("WorkflowInstanceORM", back_populates="audit_trail")

    def __repr__(self) -> str:
        return f"<WorkflowAuditTrailORM instance={self.instance_id} action={self.action!r}>"


class APIRateLimitORM(Base):
    """Per-API-key request count per time window for rate limiting."""
    __tablename__ = "api_rate_limits"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    api_key_id: Mapped[int] = mapped_column(Integer, ForeignKey("api_keys.id"), nullable=False, index=True)
    window_start: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    window_type: Mapped[str] = mapped_column(String(10), default="minute")
    request_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))
