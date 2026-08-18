"""
infrastructure/config/settings.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Application configuration — PostgreSQL only.
QatariProp runs exclusively on PostgreSQL.

SECURITY HARDENING PHASE 1:
  - Three separate, purpose-bound secret keys (JWT / Session / Encryption)
  - ADMIN_BYPASS_TENANT_FILTER defaults to False, forced off in production
  - All secrets loaded exclusively from environment variables
  - Startup validation enforces no-default, no-reuse, minimum-length policy
"""
from __future__ import annotations

import logging
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    #  Application 
    APP_NAME: str = "QatariProp"
    APP_VERSION: str = "2.0.0"
    APP_ENV: str = "development"
    APP_LANG: str = "ar"
    APP_DEBUG: bool = False
    APP_LOG_LEVEL: str = "INFO"
    APP_LOG_FILE: str = "logs/qatariprop.log"

    #  Server Binding 
    # Read by web_main.py __main__ block; also honored by Desktop app
    # (Electron/PyInstaller) which passes PORT as an env var so the
    # backend can listen on a non-default port without recompilation.
    WEB_PORT: int = 8000
    HOST: str = "0.0.0.0"

    # Alias kept for legacy startup code that references settings.ENVIRONMENT / settings.DEBUG
    @property
    def ENVIRONMENT(self) -> str:
        return self.APP_ENV

    @property
    def DEBUG(self) -> bool:
        return self.APP_DEBUG

    #  PostgreSQL (mandatory) 
    DATABASE_URL: str = "postgresql+psycopg2://qatariprop:YOUR_DATABASE_PASSWORD_HERE@localhost:5432/qatariprop"
    DATABASE_ECHO: bool = False
    DATABASE_POOL_SIZE: int = 10
    DATABASE_MAX_OVERFLOW: int = 20
    DATABASE_POOL_PRE_PING: bool = True
    DATABASE_POOL_RECYCLE: int = 1800        # 30 min — avoids stale connections
    DATABASE_STATEMENT_TIMEOUT_MS: int = 30000  # 30 sec max query time

    #  Multi-Tenancy 
    # Row-Level Security enforced via owner_id on every data table.
    # ADMIN role bypasses all tenant filters ONLY when this flag is
    # explicitly set to True in a non-production environment.
    #
    # SECURITY: default is FALSE. Production forces it to FALSE regardless
    # of .env content (validated in validate_secrets() below).
    ADMIN_BYPASS_TENANT_FILTER: bool = False
    MAX_PROPERTIES_PER_OWNER: int = 500
    MAX_TENANTS_PER_OWNER: int = 1000

    #  Security — THREE SEPARATE, PURPOSE-BOUND KEYS 
    #
    # JWT_SECRET_KEY   — Signs/verifies JWT tokens (Bearer auth for API/mobile)
    # SESSION_SECRET_KEY — Signs Starlette session cookies (web UI sessions)
    # ENCRYPTION_KEY     — Symmetric encryption for sensitive data at rest
    #
    # Rules enforced at startup by validate_secrets():
    #   1. No key may be empty or missing.
    #   2. No two keys may share the same value.
    #   3. Each key must be at least 32 characters.
    #   4. No key may equal any known-insecure placeholder.
    #
    # Legacy SECRET_KEY is REMOVED as an application secret.
    # web_main.py now reads SESSION_SECRET_KEY for SessionMiddleware.
    JWT_SECRET_KEY: str = ""
    SESSION_SECRET_KEY: str = ""
    ENCRYPTION_KEY: str = ""

    # Legacy alias — kept so any third-party code that reads settings.SECRET_KEY
    # still receives a value.  It mirrors SESSION_SECRET_KEY at runtime.
    @property
    def SECRET_KEY(self) -> str:  # noqa: N802
        return self.SESSION_SECRET_KEY

    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 480
    PASSWORD_MIN_LENGTH: int = 8
    SESSION_FILE: str = ".qatariprop_session"

    #  QPay HMAC 
    # Secret shared with QPay for HMAC-SHA256 webhook signature verification.
    # Leave empty to skip HMAC check in non-production environments where
    # QPay has not issued a webhook secret yet.
    QPAY_WEBHOOK_SECRET: str = ""

    #  Currency 
    DEFAULT_CURRENCY: str = "QAR"
    SUPPORTED_CURRENCIES: str = "QAR,USD,EUR,GBP,SAR,AED"
    QAR_TO_USD_RATE: float = 0.2747
    QAR_TO_EUR_RATE: float = 0.2521
    QAR_TO_GBP_RATE: float = 0.2163

    #  Business Rules 
    LATE_FEE_PERCENTAGE: float = 5.0
    GRACE_PERIOD_DAYS: int = 5
    RENT_REMINDER_DAYS_BEFORE: int = 7
    CONTRACT_EXPIRY_REMINDER_DAYS: int = 30

    #  Notifications 
    NOTIFICATION_ENABLED: bool = True
    WHATSAPP_ENABLED: bool = False
    WHATSAPP_API_URL: str = "https://api.whatsapp.com/v1/messages"
    WHATSAPP_API_TOKEN: str = ""
    EMAIL_ENABLED: bool = False
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_USE_TLS: bool = True
    EMAIL_FROM: str = "QatariProp <noreply@qatariprop.qa>"

    #  SaaS Email Lifecycle (Fix #5) 
    # EMAIL_BACKEND: "smtp" for production, "console" for development
    EMAIL_BACKEND: str = "console"
    SMTP_FROM_ADDRESS: str = "noreply@qatariprop.qa"
    SMTP_FROM_NAME: str = "QatariProp"
    FRONTEND_BASE_URL: str = "http://localhost:8000"

    #  SaaS Security (Fix #3) 
    # CSRF secret for double-submit cookie. Leave empty to auto-generate
    # (auto-generated value is reset on server restart — fine for dev).
    # In production set this to a stable random 32+ char string.
    CSRF_SECRET: str = ""

    #  File Storage 
    UPLOAD_DIR: str = "./uploads"
    MAX_UPLOAD_SIZE_MB: int = 10
    ALLOWED_IMAGE_TYPES: str = "jpg,jpeg,png,webp,pdf"

    #  Reporting 
    REPORTS_DIR: str = "./reports"
    EXPORT_FORMATS: str = "pdf,excel,csv"

    #  Pagination 
    DEFAULT_PAGE_SIZE: int = 20
    MAX_PAGE_SIZE: int = 100

    #  Computed 
    @property
    def supported_currencies_list(self) -> list[str]:
        return [c.strip() for c in self.SUPPORTED_CURRENCIES.split(",")]

    @property
    def is_production(self) -> bool:
        return self.APP_ENV == "production"

    @property
    def is_development(self) -> bool:
        return self.APP_ENV == "development"

    @property
    def db_is_postgres(self) -> bool:
        return True  # Always PostgreSQL

    @property
    def late_fee_decimal(self) -> Decimal:
        return Decimal(str(self.LATE_FEE_PERCENTAGE))

    def get_upload_path(self, subdir: str = "") -> Path:
        path = Path(self.UPLOAD_DIR)
        if subdir:
            path = path / subdir
        path.mkdir(parents=True, exist_ok=True)
        return path

    def get_reports_path(self) -> Path:
        path = Path(self.REPORTS_DIR)
        path.mkdir(parents=True, exist_ok=True)
        return path

    def get_log_path(self) -> Path:
        path = Path(self.APP_LOG_FILE)
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    #  Payment Gateways 
    # HyperPay
    HYPERPAY_BASE_URL: str = "https://eu-test.oppwa.com"
    HYPERPAY_ACCESS_TOKEN: str = ""
    HYPERPAY_CREDIT_CARD_ENTITY_ID: str = ""
    HYPERPAY_MADA_ENTITY_ID: str = ""
    HYPERPAY_SANDBOX: bool = True

    # Tap Payments
    TAP_BASE_URL: str = "https://api.tap.company/v2"
    TAP_SECRET_KEY: str = ""
    TAP_PUBLIC_KEY: str = ""
    TAP_SANDBOX: bool = True

    # QPay (Qatar)
    QPAY_BASE_URL: str = "https://sandbox-merchant.qpay.com.qa/v2"
    QPAY_USERNAME: str = ""
    QPAY_PASSWORD: str = ""
    QPAY_INVOICE_CODE: str = "QATARIPROP_TEST"
    QPAY_SANDBOX: bool = True

    # Payment gateway settings
    PAYMENT_GATEWAY_DEFAULT: str = "hyperpay"   # hyperpay | tap | qpay
    PAYMENT_CALLBACK_BASE_URL: str = "http://localhost:8000"
    PAYMENT_SESSION_EXPIRE_MINUTES: int = 30
    PAYMENT_MAX_RETRY_ATTEMPTS: int = 3

    #  Portal Settings 
    OWNER_PORTAL_ENABLED: bool = True
    TENANT_PORTAL_ENABLED: bool = True
    PORTAL_SESSION_EXPIRE_HOURS: int = 24
    TENANT_SELF_REGISTRATION: bool = False

    #  Phase 6: Redis Platform Layer 
    REDIS_URL: str = "redis://localhost:6379/0"
    REDIS_MAX_CONNECTIONS: int = 50

    #  Phase 4: Observability 
    SENTRY_DSN: str = ""
    SENTRY_TRACES_SAMPLE_RATE: float = 0.1
    SENTRY_PROFILES_SAMPLE_RATE: float = 0.1

    #  Phase 3: Rate Limiting 
    # Master switch — set False to disable rate limiting globally (e.g., in dev)
    RATE_LIMITING_ENABLED: bool = True
    # Login: max attempts per window before block
    RL_LOGIN_IP_MAX: int = 20
    RL_LOGIN_IP_WINDOW: int = 300       # 5 min
    RL_LOGIN_IP_BLOCK: int = 900        # 15 min
    RL_LOGIN_ACCOUNT_MAX: int = 5
    RL_LOGIN_ACCOUNT_WINDOW: int = 300
    RL_LOGIN_ACCOUNT_BLOCK: int = 900

    #  Phase 7: Redis Cluster 
    REDIS_CLUSTER_MODE: str = "false"
    REDIS_CLUSTER_NODES: str = "localhost:6379"

    #  AI Platform — Bootstrap / Default Provider 
    # OPENAI_API_KEY: optional default key that pre-seeds the AI provider config
    # for new owners who haven't yet added their own key via the Settings UI.
    # Leave empty to require each owner to supply their own key through the UI.
    OPENAI_API_KEY: str = ""
    AI_DEFAULT_MODEL: str = "gpt-4o"

    #  Phase 9: Backup 
    BACKUP_DIR: str = "/app/backups"
    BACKUP_RETENTION_DAYS: int = 30
    BACKUP_ENCRYPTION_KEY: str = ""

    #  Phase 10: Stripe Billing 
    STRIPE_SECRET_KEY: str = ""
    STRIPE_WEBHOOK_SECRET: str = ""
    STRIPE_PUBLISHABLE_KEY: str = ""

    #  Phase 10: Paddle (secondary) 
    PADDLE_VENDOR_ID: str = ""
    PADDLE_API_KEY: str = ""
    PADDLE_SANDBOX: bool = True

    #  Phase 12: QuickBooks 
    QBO_CLIENT_ID: str = ""
    QBO_CLIENT_SECRET: str = ""
    QBO_SANDBOX: bool = True

    #  Phase 12: Xero 
    XERO_CLIENT_ID: str = ""
    XERO_CLIENT_SECRET: str = ""


#  Known insecure placeholder values that must never appear in production 
_INSECURE_PLACEHOLDERS: frozenset[str] = frozenset({
    "",
    "dev-secret-key-change-in-production-min-32-chars",
    "dev-secret-key-change-in-production",
    "your-super-secret-key-change-this-in-production",
    "your-session-secret-change-this-too",
    "CHANGE_ME_IN_PRODUCTION",
    "CHANGE_ME",
    "changeme",
    "secret",
    "password",
    "insecure",
})


def validate_secrets(s: Settings) -> None:
    """
    Enforce secure secret configuration at application startup.

    Called once by get_settings() after the Settings object is built.
    Raises RuntimeError immediately so the process exits before serving
    any request if secrets are misconfigured.

    Rules:
      1. All three keys must be non-empty.
      2. All three keys must be >= 32 characters.
      3. No two keys may share the same value.
      4. None may equal a known insecure placeholder.
      5. In production, ADMIN_BYPASS_TENANT_FILTER must be False.
    """
    errors: list[str] = []

    keys = {
        "JWT_SECRET_KEY":    s.JWT_SECRET_KEY,
        "SESSION_SECRET_KEY": s.SESSION_SECRET_KEY,
        "ENCRYPTION_KEY":    s.ENCRYPTION_KEY,
    }

    # Rule 1 & 4: present and not a placeholder
    for name, value in keys.items():
        if not value or value.strip() in _INSECURE_PLACEHOLDERS:
            errors.append(
                f"{name} is missing or uses an insecure placeholder. "
                f"Set a unique random value of at least 32 characters via environment variable."
            )

    # Rule 2: minimum length (only check non-empty to avoid duplicate messages)
    for name, value in keys.items():
        if value and len(value) < 32:
            errors.append(
                f"{name} is too short ({len(value)} chars). Minimum is 32 characters."
            )

    # Rule 3: uniqueness
    values = list(keys.values())
    names  = list(keys.keys())
    for i in range(len(values)):
        for j in range(i + 1, len(values)):
            if values[i] and values[j] and values[i] == values[j]:
                errors.append(
                    f"{names[i]} and {names[j]} must not share the same value. "
                    f"Each secret key must be unique."
                )

    # Rule 5: production safety
    if s.is_production and s.ADMIN_BYPASS_TENANT_FILTER:
        errors.append(
            "ADMIN_BYPASS_TENANT_FILTER must be False in production. "
            "Remove or set it to false in your production environment configuration."
        )

    if errors:
        msg = (
            "\n\n[SECURITY] QatariProp startup aborted — secret configuration errors:\n"
            + "\n".join(f"  • {e}" for e in errors)
            + "\n\nSee .env.example for required variable names.\n"
        )
        raise RuntimeError(msg)

    # Warn (do not abort) if ADMIN_BYPASS_TENANT_FILTER is on in non-production
    if s.ADMIN_BYPASS_TENANT_FILTER:
        logger.warning(
            "[SECURITY] ADMIN_BYPASS_TENANT_FILTER is ENABLED. "
            "All admin queries bypass tenant isolation. "
            "This must NOT be enabled in production."
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    s = Settings()
    validate_secrets(s)
    return s


settings = get_settings()

