"""
Enterprise Premium vNext Migration
===================================
Revision ID: 0007_enterprise_premium_vnext
Revises: 0006_enterprise_v6
Create Date: 2026-06-01

Additive-only migration for 6 enterprise features:

  FEATURE 1 — Enterprise Multi-Tenant 2.0
    • company_tenants         : SaaS company/organization accounts
    • company_settings        : per-company branding, locale, rules
    • company_feature_flags   : per-company module enable/disable
    • company_usage_metrics   : usage analytics per company
    • company_subscriptions   : subscription plan management

  FEATURE 2 — Enterprise Security
    • user_2fa_settings       : TOTP / backup codes / device trust
    • user_trusted_devices    : device fingerprints for 2FA bypass
    • sso_configurations      : SAML/OIDC/OAuth2 provider configs
    • sso_sessions            : SSO session tracking

  FEATURE 3 — White Label Platform
    • white_label_brands      : per-tenant branding configuration
    • white_label_domains     : custom domain / subdomain mapping
    • white_label_themes      : CSS theme overrides

  FEATURE 4 — Enterprise API Platform
    • api_keys                : tenant API key management
    • api_scopes              : OAuth2 scope definitions
    • api_rate_limits         : per-key rate limit tracking
    • webhook_endpoints       : tenant webhook registrations
    • webhook_deliveries      : delivery attempts & logs

  FEATURE 5 — Unified Notification Center
    • notification_messages   : notification inbox per user
    • notification_templates  : per-company template overrides
    • notification_preferences: user channel subscriptions
    • notification_policies   : company-wide broadcast policies

  FEATURE 6 — Workflow & Approvals Engine
    • workflow_definitions    : configurable workflow templates
    • workflow_steps          : step definitions per workflow
    • workflow_instances      : running workflow instances
    • workflow_tasks          : individual approval tasks
    • workflow_escalations    : escalation rules

All operations are additive and non-destructive.
Zero downtime — all new tables, no modifications to existing tables.
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0007_enterprise_premium_vnext"
down_revision = "0006_enterprise_v6"
branch_labels = None
depends_on = None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _table_exists(conn, table_name: str) -> bool:
    result = conn.execute(
        sa.text(
            "SELECT EXISTS ("
            "  SELECT 1 FROM information_schema.tables"
            "  WHERE table_schema = 'public' AND table_name = :tname"
            ")"
        ),
        {"tname": table_name},
    )
    return result.scalar()


def _index_exists(conn, index_name: str) -> bool:
    result = conn.execute(
        sa.text(
            "SELECT EXISTS ("
            "  SELECT 1 FROM pg_indexes"
            "  WHERE schemaname = 'public' AND indexname = :iname"
            ")"
        ),
        {"iname": index_name},
    )
    return result.scalar()


def _create_index_safe(conn, index_name: str, table: str, columns: list[str], unique: bool = False) -> None:
    if not _index_exists(conn, index_name):
        unique_clause = "UNIQUE" if unique else ""
        cols = ", ".join(columns)
        conn.execute(sa.text(
            f"CREATE {unique_clause} INDEX {index_name} ON {table} ({cols})"
        ))


# ---------------------------------------------------------------------------
# Upgrade
# ---------------------------------------------------------------------------

def upgrade() -> None:
    conn = op.get_bind()

    # ========================================================================
    # FEATURE 1: Enterprise Multi-Tenant 2.0
    # ========================================================================

    # -- Company Tenants (SaaS organizations) --------------------------------
    if not _table_exists(conn, "company_tenants"):
        op.create_table(
            "company_tenants",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("slug", sa.String(100), nullable=False),
            sa.Column("name", sa.String(300), nullable=False),
            sa.Column("name_ar", sa.String(300), server_default=""),
            sa.Column("legal_name", sa.String(300), server_default=""),
            sa.Column("status", sa.String(30), server_default="active"),
            # status: active | suspended | archived | provisioning | trial
            sa.Column("lifecycle_state", sa.String(30), server_default="active"),
            sa.Column("subscription_plan", sa.String(50), server_default="basic"),
            # plan: basic | professional | enterprise | enterprise_plus
            sa.Column("subscription_expires_at", sa.DateTime, nullable=True),
            sa.Column("trial_ends_at", sa.DateTime, nullable=True),
            sa.Column("max_users", sa.Integer, server_default="10"),
            sa.Column("max_properties", sa.Integer, server_default="100"),
            sa.Column("max_storage_gb", sa.Integer, server_default="5"),
            sa.Column("max_api_calls_per_day", sa.Integer, server_default="1000"),
            sa.Column("owner_user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
            sa.Column("admin_email", sa.String(200), server_default=""),
            sa.Column("phone", sa.String(50), server_default=""),
            sa.Column("country", sa.String(10), server_default="QA"),
            sa.Column("timezone", sa.String(60), server_default="Asia/Qatar"),
            sa.Column("suspended_at", sa.DateTime, nullable=True),
            sa.Column("suspended_reason", sa.Text, server_default=""),
            sa.Column("archived_at", sa.DateTime, nullable=True),
            sa.Column("migration_source", sa.String(200), server_default=""),
            sa.Column("notes", sa.Text, server_default=""),
            sa.Column("metadata_json", sa.Text, server_default="{}"),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
        )
        _create_index_safe(conn, "ix_company_tenants_slug", "company_tenants", ["slug"], unique=True)
        _create_index_safe(conn, "ix_company_tenants_status", "company_tenants", ["status"])
        _create_index_safe(conn, "ix_company_tenants_owner", "company_tenants", ["owner_user_id"])
        _create_index_safe(conn, "ix_company_tenants_plan", "company_tenants", ["subscription_plan"])

    # -- Company Settings (per-company configuration) ------------------------
    if not _table_exists(conn, "company_settings"):
        op.create_table(
            "company_settings",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("company_id", sa.Integer, sa.ForeignKey("company_tenants.id"), nullable=False),
            # Branding
            sa.Column("logo_url", sa.String(500), server_default=""),
            sa.Column("favicon_url", sa.String(500), server_default=""),
            sa.Column("primary_color", sa.String(20), server_default="#1a56db"),
            sa.Column("secondary_color", sa.String(20), server_default="#7e3af2"),
            sa.Column("font_family", sa.String(100), server_default="Inter"),
            sa.Column("theme_mode", sa.String(20), server_default="light"),
            # Localization
            sa.Column("default_language", sa.String(5), server_default="ar"),
            sa.Column("default_currency", sa.String(10), server_default="QAR"),
            sa.Column("date_format", sa.String(30), server_default="DD/MM/YYYY"),
            sa.Column("time_format", sa.String(10), server_default="12h"),
            sa.Column("number_format", sa.String(20), server_default="1,234.56"),
            sa.Column("rtl_enabled", sa.Boolean, server_default=sa.true()),
            # Business Rules
            sa.Column("late_fee_percentage", sa.Numeric(6, 2), server_default="5.00"),
            sa.Column("grace_period_days", sa.Integer, server_default="5"),
            sa.Column("contract_expiry_reminder_days", sa.Integer, server_default="30"),
            sa.Column("rent_reminder_days", sa.Integer, server_default="7"),
            sa.Column("auto_generate_invoices", sa.Boolean, server_default=sa.true()),
            sa.Column("require_approval_for_contracts", sa.Boolean, server_default=sa.false()),
            sa.Column("require_approval_for_expenses", sa.Boolean, server_default=sa.false()),
            # Notification preferences
            sa.Column("email_notifications_enabled", sa.Boolean, server_default=sa.true()),
            sa.Column("sms_notifications_enabled", sa.Boolean, server_default=sa.false()),
            sa.Column("whatsapp_notifications_enabled", sa.Boolean, server_default=sa.false()),
            # Custom modules
            sa.Column("modules_enabled_json", sa.Text, server_default='["properties","tenants","contracts","payments","maintenance"]'),
            sa.Column("custom_fields_json", sa.Text, server_default="{}"),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
        )
        _create_index_safe(conn, "ix_company_settings_company", "company_settings", ["company_id"], unique=True)

    # -- Company Feature Flags ------------------------------------------------
    if not _table_exists(conn, "company_feature_flags"):
        op.create_table(
            "company_feature_flags",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("company_id", sa.Integer, sa.ForeignKey("company_tenants.id"), nullable=False),
            sa.Column("flag_key", sa.String(100), nullable=False),
            sa.Column("flag_value", sa.Text, server_default="false"),
            sa.Column("description", sa.String(300), server_default=""),
            sa.Column("enabled_by_user_id", sa.Integer, nullable=True),
            sa.Column("expires_at", sa.DateTime, nullable=True),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
        )
        _create_index_safe(conn, "ix_company_feature_flags_company", "company_feature_flags", ["company_id"])
        _create_index_safe(conn, "ix_company_feature_flags_key", "company_feature_flags", ["company_id", "flag_key"], unique=True)

    # -- Company Usage Metrics ------------------------------------------------
    if not _table_exists(conn, "company_usage_metrics"):
        op.create_table(
            "company_usage_metrics",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("company_id", sa.Integer, sa.ForeignKey("company_tenants.id"), nullable=False),
            sa.Column("metric_date", sa.Date, nullable=False),
            sa.Column("active_users", sa.Integer, server_default="0"),
            sa.Column("total_properties", sa.Integer, server_default="0"),
            sa.Column("total_tenants", sa.Integer, server_default="0"),
            sa.Column("total_contracts", sa.Integer, server_default="0"),
            sa.Column("api_calls_count", sa.Integer, server_default="0"),
            sa.Column("storage_used_mb", sa.Integer, server_default="0"),
            sa.Column("notifications_sent", sa.Integer, server_default="0"),
            sa.Column("logins_count", sa.Integer, server_default="0"),
            sa.Column("page_views_count", sa.Integer, server_default="0"),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        )
        _create_index_safe(conn, "ix_company_usage_company_date", "company_usage_metrics", ["company_id", "metric_date"], unique=True)
        _create_index_safe(conn, "ix_company_usage_date", "company_usage_metrics", ["metric_date"])

    # -- Company Subscriptions ------------------------------------------------
    if not _table_exists(conn, "company_subscriptions"):
        op.create_table(
            "company_subscriptions",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("company_id", sa.Integer, sa.ForeignKey("company_tenants.id"), nullable=False),
            sa.Column("plan_name", sa.String(50), nullable=False),
            sa.Column("billing_cycle", sa.String(20), server_default="monthly"),
            sa.Column("amount", sa.Numeric(12, 2), server_default="0"),
            sa.Column("currency", sa.String(10), server_default="QAR"),
            sa.Column("status", sa.String(30), server_default="active"),
            sa.Column("starts_at", sa.DateTime, nullable=False),
            sa.Column("ends_at", sa.DateTime, nullable=True),
            sa.Column("auto_renew", sa.Boolean, server_default=sa.true()),
            sa.Column("payment_method", sa.String(50), server_default=""),
            sa.Column("external_subscription_id", sa.String(200), server_default=""),
            sa.Column("notes", sa.Text, server_default=""),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
        )
        _create_index_safe(conn, "ix_company_subs_company", "company_subscriptions", ["company_id"])
        _create_index_safe(conn, "ix_company_subs_status", "company_subscriptions", ["status"])

    # ========================================================================
    # FEATURE 2: Enterprise Security (2FA + SSO)
    # ========================================================================

    # -- User 2FA Settings ---------------------------------------------------
    if not _table_exists(conn, "user_2fa_settings"):
        op.create_table(
            "user_2fa_settings",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
            sa.Column("totp_enabled", sa.Boolean, server_default=sa.false()),
            sa.Column("totp_secret", sa.String(200), server_default=""),
            sa.Column("totp_confirmed_at", sa.DateTime, nullable=True),
            sa.Column("backup_codes_json", sa.Text, server_default="[]"),
            # JSON array of hashed backup codes
            sa.Column("backup_codes_generated_at", sa.DateTime, nullable=True),
            sa.Column("backup_codes_used_count", sa.Integer, server_default="0"),
            sa.Column("recovery_email", sa.String(200), server_default=""),
            sa.Column("recovery_phone", sa.String(50), server_default=""),
            sa.Column("last_2fa_at", sa.DateTime, nullable=True),
            sa.Column("failed_attempts", sa.Integer, server_default="0"),
            sa.Column("locked_until", sa.DateTime, nullable=True),
            sa.Column("enforce_2fa", sa.Boolean, server_default=sa.false()),
            # Admin can force 2FA enrollment
            sa.Column("admin_enforced_at", sa.DateTime, nullable=True),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
        )
        _create_index_safe(conn, "ix_user_2fa_user", "user_2fa_settings", ["user_id"], unique=True)

    # -- Trusted Devices -----------------------------------------------------
    if not _table_exists(conn, "user_trusted_devices"):
        op.create_table(
            "user_trusted_devices",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
            sa.Column("device_fingerprint", sa.String(200), nullable=False),
            sa.Column("device_name", sa.String(200), server_default=""),
            sa.Column("device_type", sa.String(50), server_default="browser"),
            sa.Column("browser", sa.String(100), server_default=""),
            sa.Column("os", sa.String(100), server_default=""),
            sa.Column("ip_address", sa.String(60), server_default=""),
            sa.Column("trusted_at", sa.DateTime, server_default=sa.func.now()),
            sa.Column("last_seen_at", sa.DateTime, server_default=sa.func.now()),
            sa.Column("expires_at", sa.DateTime, nullable=True),
            sa.Column("is_revoked", sa.Boolean, server_default=sa.false()),
            sa.Column("revoked_at", sa.DateTime, nullable=True),
        )
        _create_index_safe(conn, "ix_trusted_devices_user", "user_trusted_devices", ["user_id"])
        _create_index_safe(conn, "ix_trusted_devices_fp", "user_trusted_devices", ["device_fingerprint"])

    # -- SSO Configurations --------------------------------------------------
    if not _table_exists(conn, "sso_configurations"):
        op.create_table(
            "sso_configurations",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("company_id", sa.Integer, sa.ForeignKey("company_tenants.id"), nullable=False),
            sa.Column("provider_type", sa.String(30), nullable=False),
            # provider_type: saml2 | oidc | oauth2
            sa.Column("provider_name", sa.String(100), nullable=False),
            # e.g.: microsoft_entra | google_workspace | okta | custom
            sa.Column("display_name", sa.String(200), server_default=""),
            sa.Column("is_enabled", sa.Boolean, server_default=sa.false()),
            sa.Column("is_default", sa.Boolean, server_default=sa.false()),
            # SAML fields
            sa.Column("saml_entity_id", sa.String(500), server_default=""),
            sa.Column("saml_sso_url", sa.String(500), server_default=""),
            sa.Column("saml_slo_url", sa.String(500), server_default=""),
            sa.Column("saml_certificate", sa.Text, server_default=""),
            sa.Column("saml_attribute_mapping_json", sa.Text, server_default="{}"),
            # OIDC / OAuth2 fields
            sa.Column("client_id", sa.String(300), server_default=""),
            sa.Column("client_secret_enc", sa.String(500), server_default=""),
            sa.Column("discovery_url", sa.String(500), server_default=""),
            sa.Column("authorization_endpoint", sa.String(500), server_default=""),
            sa.Column("token_endpoint", sa.String(500), server_default=""),
            sa.Column("userinfo_endpoint", sa.String(500), server_default=""),
            sa.Column("scopes", sa.String(300), server_default="openid email profile"),
            sa.Column("callback_url", sa.String(500), server_default=""),
            # Provisioning
            sa.Column("auto_provision_users", sa.Boolean, server_default=sa.true()),
            sa.Column("default_role_for_sso_users", sa.String(20), server_default="staff"),
            sa.Column("group_mapping_json", sa.Text, server_default="{}"),
            sa.Column("notes", sa.Text, server_default=""),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
        )
        _create_index_safe(conn, "ix_sso_config_company", "sso_configurations", ["company_id"])
        _create_index_safe(conn, "ix_sso_config_type", "sso_configurations", ["provider_type"])

    # -- SSO Sessions --------------------------------------------------------
    if not _table_exists(conn, "sso_sessions"):
        op.create_table(
            "sso_sessions",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
            sa.Column("sso_config_id", sa.Integer, sa.ForeignKey("sso_configurations.id"), nullable=False),
            sa.Column("session_index", sa.String(300), server_default=""),
            sa.Column("name_id", sa.String(300), server_default=""),
            sa.Column("external_user_id", sa.String(300), server_default=""),
            sa.Column("ip_address", sa.String(60), server_default=""),
            sa.Column("user_agent", sa.String(500), server_default=""),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
            sa.Column("expires_at", sa.DateTime, nullable=True),
            sa.Column("logged_out_at", sa.DateTime, nullable=True),
        )
        _create_index_safe(conn, "ix_sso_sessions_user", "sso_sessions", ["user_id"])
        _create_index_safe(conn, "ix_sso_sessions_config", "sso_sessions", ["sso_config_id"])

    # ========================================================================
    # FEATURE 3: White Label Platform
    # ========================================================================

    # -- White Label Brands --------------------------------------------------
    if not _table_exists(conn, "white_label_brands"):
        op.create_table(
            "white_label_brands",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("company_id", sa.Integer, sa.ForeignKey("company_tenants.id"), nullable=False),
            sa.Column("brand_name", sa.String(300), nullable=False),
            sa.Column("brand_name_ar", sa.String(300), server_default=""),
            sa.Column("tagline", sa.String(500), server_default=""),
            sa.Column("tagline_ar", sa.String(500), server_default=""),
            sa.Column("logo_light_url", sa.String(500), server_default=""),
            sa.Column("logo_dark_url", sa.String(500), server_default=""),
            sa.Column("logo_icon_url", sa.String(500), server_default=""),
            sa.Column("favicon_url", sa.String(500), server_default=""),
            # Colors
            sa.Column("color_primary", sa.String(20), server_default="#1a56db"),
            sa.Column("color_secondary", sa.String(20), server_default="#7e3af2"),
            sa.Column("color_accent", sa.String(20), server_default="#0ea5e9"),
            sa.Column("color_background", sa.String(20), server_default="#ffffff"),
            sa.Column("color_surface", sa.String(20), server_default="#f9fafb"),
            sa.Column("color_text_primary", sa.String(20), server_default="#111827"),
            sa.Column("color_text_secondary", sa.String(20), server_default="#6b7280"),
            sa.Column("color_border", sa.String(20), server_default="#e5e7eb"),
            sa.Column("color_error", sa.String(20), server_default="#ef4444"),
            sa.Column("color_success", sa.String(20), server_default="#22c55e"),
            sa.Column("color_warning", sa.String(20), server_default="#f59e0b"),
            # Typography
            sa.Column("font_heading", sa.String(100), server_default="Inter"),
            sa.Column("font_body", sa.String(100), server_default="Inter"),
            sa.Column("font_arabic", sa.String(100), server_default="Cairo"),
            # Identity
            sa.Column("company_legal_name", sa.String(300), server_default=""),
            sa.Column("company_legal_name_ar", sa.String(300), server_default=""),
            sa.Column("footer_text", sa.String(500), server_default=""),
            sa.Column("copyright_text", sa.String(300), server_default=""),
            # Communications
            sa.Column("email_from_name", sa.String(200), server_default=""),
            sa.Column("email_from_address", sa.String(200), server_default=""),
            sa.Column("email_header_color", sa.String(20), server_default="#1a56db"),
            sa.Column("email_footer_text", sa.Text, server_default=""),
            sa.Column("pdf_header_html", sa.Text, server_default=""),
            sa.Column("pdf_footer_html", sa.Text, server_default=""),
            sa.Column("report_cover_image_url", sa.String(500), server_default=""),
            # Misc
            sa.Column("custom_css", sa.Text, server_default=""),
            sa.Column("custom_js", sa.Text, server_default=""),
            sa.Column("is_active", sa.Boolean, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
        )
        _create_index_safe(conn, "ix_wl_brands_company", "white_label_brands", ["company_id"])

    # -- White Label Domains -------------------------------------------------
    if not _table_exists(conn, "white_label_domains"):
        op.create_table(
            "white_label_domains",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("company_id", sa.Integer, sa.ForeignKey("company_tenants.id"), nullable=False),
            sa.Column("domain", sa.String(300), nullable=False),
            sa.Column("domain_type", sa.String(20), server_default="subdomain"),
            # domain_type: custom | subdomain
            sa.Column("is_primary", sa.Boolean, server_default=sa.false()),
            sa.Column("ssl_enabled", sa.Boolean, server_default=sa.false()),
            sa.Column("ssl_certificate_expiry", sa.DateTime, nullable=True),
            sa.Column("verification_token", sa.String(100), server_default=""),
            sa.Column("is_verified", sa.Boolean, server_default=sa.false()),
            sa.Column("verified_at", sa.DateTime, nullable=True),
            sa.Column("dns_record_type", sa.String(10), server_default="CNAME"),
            sa.Column("dns_record_value", sa.String(300), server_default=""),
            sa.Column("redirect_to_www", sa.Boolean, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
        )
        _create_index_safe(conn, "ix_wl_domains_company", "white_label_domains", ["company_id"])
        _create_index_safe(conn, "ix_wl_domains_domain", "white_label_domains", ["domain"], unique=True)

    # -- White Label Themes --------------------------------------------------
    if not _table_exists(conn, "white_label_themes"):
        op.create_table(
            "white_label_themes",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("company_id", sa.Integer, sa.ForeignKey("company_tenants.id"), nullable=False),
            sa.Column("theme_name", sa.String(100), nullable=False),
            sa.Column("theme_type", sa.String(20), server_default="light"),
            # theme_type: light | dark | custom
            sa.Column("is_active", sa.Boolean, server_default=sa.false()),
            sa.Column("css_variables_json", sa.Text, server_default="{}"),
            sa.Column("component_overrides_json", sa.Text, server_default="{}"),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
        )
        _create_index_safe(conn, "ix_wl_themes_company", "white_label_themes", ["company_id"])

    # ========================================================================
    # FEATURE 4: Enterprise API Platform
    # ========================================================================

    # -- API Keys ------------------------------------------------------------
    if not _table_exists(conn, "api_keys"):
        op.create_table(
            "api_keys",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("owner_user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
            sa.Column("company_id", sa.Integer, sa.ForeignKey("company_tenants.id"), nullable=True),
            sa.Column("key_name", sa.String(200), nullable=False),
            sa.Column("key_prefix", sa.String(20), nullable=False),
            # e.g. "qp_live_" — shown in UI
            sa.Column("key_hash", sa.String(200), nullable=False),
            # bcrypt hash of full key — never store plaintext
            sa.Column("key_last4", sa.String(4), server_default=""),
            sa.Column("scopes_json", sa.Text, server_default='["read"]'),
            # JSON array of scope strings
            sa.Column("environment", sa.String(20), server_default="live"),
            # environment: live | test
            sa.Column("rate_limit_per_minute", sa.Integer, server_default="60"),
            sa.Column("rate_limit_per_day", sa.Integer, server_default="10000"),
            sa.Column("is_active", sa.Boolean, server_default=sa.true()),
            sa.Column("expires_at", sa.DateTime, nullable=True),
            sa.Column("last_used_at", sa.DateTime, nullable=True),
            sa.Column("last_used_ip", sa.String(60), server_default=""),
            sa.Column("total_requests", sa.Integer, server_default="0"),
            sa.Column("description", sa.Text, server_default=""),
            sa.Column("webhook_secret", sa.String(200), server_default=""),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
            sa.Column("revoked_at", sa.DateTime, nullable=True),
            sa.Column("revoke_reason", sa.String(300), server_default=""),
        )
        _create_index_safe(conn, "ix_api_keys_owner", "api_keys", ["owner_user_id"])
        _create_index_safe(conn, "ix_api_keys_prefix", "api_keys", ["key_prefix"])
        _create_index_safe(conn, "ix_api_keys_hash", "api_keys", ["key_hash"])
        _create_index_safe(conn, "ix_api_keys_active", "api_keys", ["is_active"])

    # -- API Rate Limit Tracking ---------------------------------------------
    if not _table_exists(conn, "api_rate_limits"):
        op.create_table(
            "api_rate_limits",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("api_key_id", sa.Integer, sa.ForeignKey("api_keys.id"), nullable=False),
            sa.Column("window_start", sa.DateTime, nullable=False),
            sa.Column("window_type", sa.String(10), server_default="minute"),
            # window_type: minute | hour | day
            sa.Column("request_count", sa.Integer, server_default="0"),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        )
        _create_index_safe(conn, "ix_api_rate_key_window", "api_rate_limits", ["api_key_id", "window_start", "window_type"])

    # -- Webhook Endpoints ---------------------------------------------------
    if not _table_exists(conn, "webhook_endpoints"):
        op.create_table(
            "webhook_endpoints",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("owner_user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
            sa.Column("company_id", sa.Integer, sa.ForeignKey("company_tenants.id"), nullable=True),
            sa.Column("endpoint_url", sa.String(800), nullable=False),
            sa.Column("description", sa.String(300), server_default=""),
            sa.Column("events_json", sa.Text, server_default='["*"]'),
            # JSON list of event types: lease.created, payment.received, etc.
            sa.Column("secret_key", sa.String(200), server_default=""),
            sa.Column("is_active", sa.Boolean, server_default=sa.true()),
            sa.Column("signing_algorithm", sa.String(20), server_default="hmac_sha256"),
            sa.Column("timeout_seconds", sa.Integer, server_default="30"),
            sa.Column("retry_count", sa.Integer, server_default="3"),
            sa.Column("last_triggered_at", sa.DateTime, nullable=True),
            sa.Column("total_deliveries", sa.Integer, server_default="0"),
            sa.Column("failed_deliveries", sa.Integer, server_default="0"),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
        )
        _create_index_safe(conn, "ix_webhooks_owner", "webhook_endpoints", ["owner_user_id"])
        _create_index_safe(conn, "ix_webhooks_active", "webhook_endpoints", ["is_active"])

    # -- Webhook Deliveries --------------------------------------------------
    if not _table_exists(conn, "webhook_deliveries"):
        op.create_table(
            "webhook_deliveries",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("webhook_id", sa.Integer, sa.ForeignKey("webhook_endpoints.id"), nullable=False),
            sa.Column("event_type", sa.String(100), nullable=False),
            sa.Column("event_id", sa.String(100), server_default=""),
            sa.Column("payload_json", sa.Text, server_default="{}"),
            sa.Column("status", sa.String(20), server_default="pending"),
            # status: pending | delivered | failed | retrying
            sa.Column("attempt_count", sa.Integer, server_default="0"),
            sa.Column("last_attempt_at", sa.DateTime, nullable=True),
            sa.Column("next_retry_at", sa.DateTime, nullable=True),
            sa.Column("response_status_code", sa.Integer, nullable=True),
            sa.Column("response_body", sa.Text, server_default=""),
            sa.Column("error_message", sa.Text, server_default=""),
            sa.Column("duration_ms", sa.Integer, nullable=True),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
            sa.Column("delivered_at", sa.DateTime, nullable=True),
        )
        _create_index_safe(conn, "ix_webhook_deliveries_webhook", "webhook_deliveries", ["webhook_id"])
        _create_index_safe(conn, "ix_webhook_deliveries_event", "webhook_deliveries", ["event_type"])
        _create_index_safe(conn, "ix_webhook_deliveries_status", "webhook_deliveries", ["status"])
        _create_index_safe(conn, "ix_webhook_deliveries_created", "webhook_deliveries", ["created_at"])

    # ========================================================================
    # FEATURE 5: Unified Notification Center
    # ========================================================================

    # -- Notification Messages (inbox) ---------------------------------------
    if not _table_exists(conn, "notification_messages"):
        op.create_table(
            "notification_messages",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("owner_user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
            # Target recipient
            sa.Column("recipient_user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
            sa.Column("recipient_email", sa.String(200), server_default=""),
            sa.Column("recipient_phone", sa.String(50), server_default=""),
            # Content
            sa.Column("notification_type", sa.String(60), nullable=False),
            sa.Column("channel", sa.String(30), nullable=False),
            # channel: in_app | email | sms | push | whatsapp
            sa.Column("title", sa.String(500), nullable=False),
            sa.Column("title_ar", sa.String(500), server_default=""),
            sa.Column("body", sa.Text, nullable=False),
            sa.Column("body_ar", sa.Text, server_default=""),
            sa.Column("action_url", sa.String(500), server_default=""),
            sa.Column("action_label", sa.String(100), server_default=""),
            sa.Column("icon", sa.String(50), server_default="bell"),
            sa.Column("priority", sa.String(20), server_default="normal"),
            # priority: low | normal | high | urgent
            sa.Column("template_id", sa.Integer, nullable=True),
            sa.Column("data_json", sa.Text, server_default="{}"),
            # Delivery tracking
            sa.Column("status", sa.String(30), server_default="pending"),
            # status: pending | sent | delivered | failed | read
            sa.Column("is_read", sa.Boolean, server_default=sa.false()),
            sa.Column("read_at", sa.DateTime, nullable=True),
            sa.Column("sent_at", sa.DateTime, nullable=True),
            sa.Column("delivered_at", sa.DateTime, nullable=True),
            sa.Column("failed_at", sa.DateTime, nullable=True),
            sa.Column("error_message", sa.Text, server_default=""),
            sa.Column("retry_count", sa.Integer, server_default="0"),
            sa.Column("external_message_id", sa.String(300), server_default=""),
            # Grouping / threading
            sa.Column("entity_type", sa.String(50), server_default=""),
            sa.Column("entity_id", sa.Integer, nullable=True),
            sa.Column("thread_id", sa.String(100), server_default=""),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
            sa.Column("expires_at", sa.DateTime, nullable=True),
        )
        _create_index_safe(conn, "ix_notif_owner", "notification_messages", ["owner_user_id"])
        _create_index_safe(conn, "ix_notif_recipient", "notification_messages", ["recipient_user_id"])
        _create_index_safe(conn, "ix_notif_type", "notification_messages", ["notification_type"])
        _create_index_safe(conn, "ix_notif_channel", "notification_messages", ["channel"])
        _create_index_safe(conn, "ix_notif_status", "notification_messages", ["status"])
        _create_index_safe(conn, "ix_notif_is_read", "notification_messages", ["is_read"])
        _create_index_safe(conn, "ix_notif_created", "notification_messages", ["created_at"])
        _create_index_safe(conn, "ix_notif_entity", "notification_messages", ["entity_type", "entity_id"])

    # -- Notification Templates ----------------------------------------------
    if not _table_exists(conn, "notification_templates"):
        op.create_table(
            "notification_templates",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("owner_user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
            # NULL = system-wide template
            sa.Column("company_id", sa.Integer, sa.ForeignKey("company_tenants.id"), nullable=True),
            sa.Column("template_key", sa.String(100), nullable=False),
            sa.Column("channel", sa.String(30), nullable=False),
            sa.Column("notification_type", sa.String(60), nullable=False),
            sa.Column("name", sa.String(200), nullable=False),
            sa.Column("subject_en", sa.String(500), server_default=""),
            sa.Column("subject_ar", sa.String(500), server_default=""),
            sa.Column("body_html_en", sa.Text, server_default=""),
            sa.Column("body_html_ar", sa.Text, server_default=""),
            sa.Column("body_text_en", sa.Text, server_default=""),
            sa.Column("body_text_ar", sa.Text, server_default=""),
            sa.Column("variables_json", sa.Text, server_default="[]"),
            sa.Column("is_active", sa.Boolean, server_default=sa.true()),
            sa.Column("is_system", sa.Boolean, server_default=sa.false()),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
        )
        _create_index_safe(conn, "ix_notif_tmpl_key_channel", "notification_templates", ["template_key", "channel"])
        _create_index_safe(conn, "ix_notif_tmpl_company", "notification_templates", ["company_id"])

    # -- Notification Preferences --------------------------------------------
    if not _table_exists(conn, "notification_preferences"):
        op.create_table(
            "notification_preferences",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
            sa.Column("notification_type", sa.String(60), nullable=False),
            sa.Column("channel_in_app", sa.Boolean, server_default=sa.true()),
            sa.Column("channel_email", sa.Boolean, server_default=sa.true()),
            sa.Column("channel_sms", sa.Boolean, server_default=sa.false()),
            sa.Column("channel_push", sa.Boolean, server_default=sa.true()),
            sa.Column("channel_whatsapp", sa.Boolean, server_default=sa.false()),
            sa.Column("frequency", sa.String(20), server_default="immediate"),
            # frequency: immediate | daily_digest | weekly_digest | disabled
            sa.Column("quiet_hours_start", sa.String(5), server_default="22:00"),
            sa.Column("quiet_hours_end", sa.String(5), server_default="08:00"),
            sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
        )
        _create_index_safe(conn, "ix_notif_pref_user_type", "notification_preferences", ["user_id", "notification_type"], unique=True)

    # -- Notification Policies -----------------------------------------------
    if not _table_exists(conn, "notification_policies"):
        op.create_table(
            "notification_policies",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("owner_user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
            sa.Column("company_id", sa.Integer, sa.ForeignKey("company_tenants.id"), nullable=True),
            sa.Column("policy_name", sa.String(200), nullable=False),
            sa.Column("policy_type", sa.String(30), server_default="broadcast"),
            # policy_type: broadcast | scheduled | trigger
            sa.Column("target_audience", sa.String(50), server_default="all"),
            # target_audience: all | owners | tenants | staff
            sa.Column("notification_type", sa.String(60), server_default="general"),
            sa.Column("title", sa.String(500), nullable=False),
            sa.Column("title_ar", sa.String(500), server_default=""),
            sa.Column("body", sa.Text, nullable=False),
            sa.Column("body_ar", sa.Text, server_default=""),
            sa.Column("channels_json", sa.Text, server_default='["in_app"]'),
            sa.Column("is_active", sa.Boolean, server_default=sa.true()),
            sa.Column("send_at", sa.DateTime, nullable=True),
            sa.Column("sent_at", sa.DateTime, nullable=True),
            sa.Column("recipient_count", sa.Integer, server_default="0"),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        )
        _create_index_safe(conn, "ix_notif_policies_owner", "notification_policies", ["owner_user_id"])

    # ========================================================================
    # FEATURE 6: Workflow & Approvals Engine
    # ========================================================================

    # -- Workflow Definitions ------------------------------------------------
    if not _table_exists(conn, "workflow_definitions"):
        op.create_table(
            "workflow_definitions",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("owner_user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
            sa.Column("company_id", sa.Integer, sa.ForeignKey("company_tenants.id"), nullable=True),
            sa.Column("name", sa.String(200), nullable=False),
            sa.Column("name_ar", sa.String(200), server_default=""),
            sa.Column("description", sa.Text, server_default=""),
            sa.Column("workflow_type", sa.String(50), nullable=False),
            # workflow_type: lease_approval | expense_approval | maintenance_approval
            #               | vendor_approval | contract_approval | custom
            sa.Column("trigger_event", sa.String(100), server_default=""),
            sa.Column("is_active", sa.Boolean, server_default=sa.true()),
            sa.Column("is_default", sa.Boolean, server_default=sa.false()),
            sa.Column("version", sa.Integer, server_default="1"),
            sa.Column("sla_hours", sa.Integer, server_default="24"),
            # SLA for full workflow completion
            sa.Column("auto_approve_after_hours", sa.Integer, nullable=True),
            # NULL = no auto-approve
            sa.Column("on_approval_actions_json", sa.Text, server_default="[]"),
            sa.Column("on_rejection_actions_json", sa.Text, server_default="[]"),
            sa.Column("conditions_json", sa.Text, server_default="{}"),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
        )
        _create_index_safe(conn, "ix_wf_def_owner", "workflow_definitions", ["owner_user_id"])
        _create_index_safe(conn, "ix_wf_def_type", "workflow_definitions", ["workflow_type"])

    # -- Workflow Steps -------------------------------------------------------
    if not _table_exists(conn, "workflow_steps"):
        op.create_table(
            "workflow_steps",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("workflow_id", sa.Integer, sa.ForeignKey("workflow_definitions.id"), nullable=False),
            sa.Column("step_order", sa.Integer, nullable=False),
            sa.Column("step_name", sa.String(200), nullable=False),
            sa.Column("step_name_ar", sa.String(200), server_default=""),
            sa.Column("step_type", sa.String(30), server_default="approval"),
            # step_type: approval | notification | condition | action | parallel
            sa.Column("approver_type", sa.String(30), server_default="role"),
            # approver_type: role | user | dynamic
            sa.Column("approver_role", sa.String(20), server_default=""),
            sa.Column("approver_user_id", sa.Integer, nullable=True),
            sa.Column("approver_expression", sa.String(300), server_default=""),
            # e.g. "contract.owner" for dynamic
            sa.Column("is_optional", sa.Boolean, server_default=sa.false()),
            sa.Column("sla_hours", sa.Integer, server_default="24"),
            sa.Column("escalate_after_hours", sa.Integer, nullable=True),
            sa.Column("escalate_to_user_id", sa.Integer, nullable=True),
            sa.Column("escalate_to_role", sa.String(20), server_default=""),
            sa.Column("allow_delegation", sa.Boolean, server_default=sa.true()),
            sa.Column("require_comment", sa.Boolean, server_default=sa.false()),
            sa.Column("require_attachment", sa.Boolean, server_default=sa.false()),
            sa.Column("parallel_group", sa.String(50), server_default=""),
            sa.Column("conditions_json", sa.Text, server_default="{}"),
            sa.Column("on_approve_json", sa.Text, server_default="{}"),
            sa.Column("on_reject_json", sa.Text, server_default="{}"),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        )
        _create_index_safe(conn, "ix_wf_steps_workflow", "workflow_steps", ["workflow_id"])
        _create_index_safe(conn, "ix_wf_steps_order", "workflow_steps", ["workflow_id", "step_order"])

    # -- Workflow Instances ---------------------------------------------------
    if not _table_exists(conn, "workflow_instances"):
        op.create_table(
            "workflow_instances",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("workflow_id", sa.Integer, sa.ForeignKey("workflow_definitions.id"), nullable=False),
            sa.Column("owner_user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
            sa.Column("initiated_by_user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False),
            sa.Column("reference_number", sa.String(50), nullable=False),
            sa.Column("entity_type", sa.String(50), nullable=False),
            # entity_type: contract | expense | maintenance | vendor | custom
            sa.Column("entity_id", sa.Integer, nullable=False),
            sa.Column("entity_data_json", sa.Text, server_default="{}"),
            sa.Column("status", sa.String(30), server_default="pending"),
            # status: pending | in_progress | approved | rejected | cancelled | expired
            sa.Column("current_step_id", sa.Integer, nullable=True),
            sa.Column("current_step_order", sa.Integer, server_default="1"),
            sa.Column("priority", sa.String(20), server_default="normal"),
            sa.Column("title", sa.String(300), nullable=False),
            sa.Column("title_ar", sa.String(300), server_default=""),
            sa.Column("description", sa.Text, server_default=""),
            sa.Column("due_date", sa.DateTime, nullable=True),
            sa.Column("sla_deadline", sa.DateTime, nullable=True),
            sa.Column("escalated", sa.Boolean, server_default=sa.false()),
            sa.Column("escalated_at", sa.DateTime, nullable=True),
            sa.Column("outcome_notes", sa.Text, server_default=""),
            sa.Column("metadata_json", sa.Text, server_default="{}"),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
            sa.Column("completed_at", sa.DateTime, nullable=True),
        )
        _create_index_safe(conn, "ix_wf_inst_owner", "workflow_instances", ["owner_user_id"])
        _create_index_safe(conn, "ix_wf_inst_workflow", "workflow_instances", ["workflow_id"])
        _create_index_safe(conn, "ix_wf_inst_entity", "workflow_instances", ["entity_type", "entity_id"])
        _create_index_safe(conn, "ix_wf_inst_status", "workflow_instances", ["status"])
        _create_index_safe(conn, "ix_wf_inst_refno", "workflow_instances", ["reference_number"], unique=True)
        _create_index_safe(conn, "ix_wf_inst_created", "workflow_instances", ["created_at"])

    # -- Workflow Tasks -------------------------------------------------------
    if not _table_exists(conn, "workflow_tasks"):
        op.create_table(
            "workflow_tasks",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("instance_id", sa.Integer, sa.ForeignKey("workflow_instances.id"), nullable=False),
            sa.Column("step_id", sa.Integer, sa.ForeignKey("workflow_steps.id"), nullable=False),
            sa.Column("assigned_to_user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
            sa.Column("assigned_to_role", sa.String(20), server_default=""),
            sa.Column("delegated_to_user_id", sa.Integer, nullable=True),
            sa.Column("status", sa.String(30), server_default="pending"),
            # status: pending | in_progress | approved | rejected | delegated
            #         | escalated | skipped | expired
            sa.Column("decision", sa.String(20), server_default=""),
            # decision: approved | rejected | delegated
            sa.Column("comment", sa.Text, server_default=""),
            sa.Column("attachment_url", sa.String(500), server_default=""),
            sa.Column("due_date", sa.DateTime, nullable=True),
            sa.Column("sla_deadline", sa.DateTime, nullable=True),
            sa.Column("viewed_at", sa.DateTime, nullable=True),
            sa.Column("decided_at", sa.DateTime, nullable=True),
            sa.Column("reminder_sent_at", sa.DateTime, nullable=True),
            sa.Column("escalated_at", sa.DateTime, nullable=True),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        )
        _create_index_safe(conn, "ix_wf_tasks_instance", "workflow_tasks", ["instance_id"])
        _create_index_safe(conn, "ix_wf_tasks_assigned", "workflow_tasks", ["assigned_to_user_id"])
        _create_index_safe(conn, "ix_wf_tasks_status", "workflow_tasks", ["status"])
        _create_index_safe(conn, "ix_wf_tasks_due", "workflow_tasks", ["due_date"])

    # -- Workflow Escalations ------------------------------------------------
    if not _table_exists(conn, "workflow_escalations"):
        op.create_table(
            "workflow_escalations",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("instance_id", sa.Integer, sa.ForeignKey("workflow_instances.id"), nullable=False),
            sa.Column("task_id", sa.Integer, sa.ForeignKey("workflow_tasks.id"), nullable=False),
            sa.Column("escalated_from_user_id", sa.Integer, nullable=True),
            sa.Column("escalated_to_user_id", sa.Integer, nullable=True),
            sa.Column("escalated_to_role", sa.String(20), server_default=""),
            sa.Column("reason", sa.String(300), server_default="sla_breach"),
            sa.Column("notes", sa.Text, server_default=""),
            sa.Column("escalated_at", sa.DateTime, server_default=sa.func.now()),
            sa.Column("resolved_at", sa.DateTime, nullable=True),
        )
        _create_index_safe(conn, "ix_wf_esc_instance", "workflow_escalations", ["instance_id"])
        _create_index_safe(conn, "ix_wf_esc_task", "workflow_escalations", ["task_id"])

    # -- Workflow Audit Trail ------------------------------------------------
    if not _table_exists(conn, "workflow_audit_trail"):
        op.create_table(
            "workflow_audit_trail",
            sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
            sa.Column("instance_id", sa.Integer, sa.ForeignKey("workflow_instances.id"), nullable=False),
            sa.Column("actor_user_id", sa.Integer, nullable=True),
            sa.Column("actor_username", sa.String(100), server_default="system"),
            sa.Column("action", sa.String(100), nullable=False),
            # action: created | step_approved | step_rejected | step_delegated
            #         | escalated | cancelled | completed | status_changed
            sa.Column("step_name", sa.String(200), server_default=""),
            sa.Column("old_status", sa.String(30), server_default=""),
            sa.Column("new_status", sa.String(30), server_default=""),
            sa.Column("comment", sa.Text, server_default=""),
            sa.Column("ip_address", sa.String(60), server_default=""),
            sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        )
        _create_index_safe(conn, "ix_wf_audit_instance", "workflow_audit_trail", ["instance_id"])
        _create_index_safe(conn, "ix_wf_audit_actor", "workflow_audit_trail", ["actor_user_id"])
        _create_index_safe(conn, "ix_wf_audit_created", "workflow_audit_trail", ["created_at"])


def downgrade() -> None:
    """Drop only the tables added in this migration. Non-destructive to existing data."""
    tables = [
        "workflow_audit_trail",
        "workflow_escalations",
        "workflow_tasks",
        "workflow_instances",
        "workflow_steps",
        "workflow_definitions",
        "notification_policies",
        "notification_preferences",
        "notification_templates",
        "notification_messages",
        "webhook_deliveries",
        "webhook_endpoints",
        "api_rate_limits",
        "api_keys",
        "white_label_themes",
        "white_label_domains",
        "white_label_brands",
        "sso_sessions",
        "sso_configurations",
        "user_trusted_devices",
        "user_2fa_settings",
        "company_subscriptions",
        "company_usage_metrics",
        "company_feature_flags",
        "company_settings",
        "company_tenants",
    ]
    for t in tables:
        op.execute(sa.text(f"DROP TABLE IF EXISTS {t} CASCADE"))
