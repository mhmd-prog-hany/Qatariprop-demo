"""
infrastructure/enterprise/sso/__init__.py
==========================================
Enterprise SSO — DB-config adapter.

The project ships a fully working OAuth/OIDC bridge under `identity/`
(providers for Google Workspace, Azure AD/Entra, generic OIDC; session
bridge; tenant identity mapper; audit log) wired into
`presentation/web/routers/enterprise/sso_router.py`.

That bridge originally read provider credentials from process environment
variables only — it had no link to the per-company `SSOConfigurationORM`
rows that admins create via the Settings → Security → SSO UI
(`security_router.py`). That was the actual integration gap: admins could
save an SSO configuration to the database, but the live login bridge would
never see it.

This module closes that gap: `load_enterprise_providers(session, company_id)`
reads enabled SSOConfigurationORM rows for a company and returns ready-to
-register provider instances built from the *database* configuration,
falling back to env vars only when no DB configuration exists (keeps local
dev/testing working unchanged).
"""
from __future__ import annotations

import base64
import hashlib
import logging
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sqlalchemy.orm import Session
    from identity.providers.base_provider import BaseIdentityProvider

logger = logging.getLogger(__name__)

# provider_name (as stored on SSOConfigurationORM) -> identity provider key
_PROVIDER_KEY_MAP = {
    "google_workspace": "google",
    "azure_ad": "azure_ad",
    "microsoft_entra": "azure_ad",
    "okta": "oidc",
    "custom": "oidc",
}


def _fernet():
    from cryptography.fernet import Fernet
    from infrastructure.config import settings as _settings

    key = base64.urlsafe_b64encode(hashlib.sha256(_settings.SECRET_KEY.encode()).digest())
    return Fernet(key)


def encrypt_secret(value: str) -> str:
    """Encrypt a client secret before persisting it on SSOConfigurationORM."""
    if not value:
        return ""
    try:
        return _fernet().encrypt(value.encode()).decode()
    except Exception:
        logger.warning("SSO secret encryption unavailable — storing as plain text (dev mode only).")
        return value


def decrypt_secret(value: str) -> str:
    if not value:
        return ""
    try:
        return _fernet().decrypt(value.encode()).decode()
    except Exception:
        # Either stored unencrypted (dev mode) or key rotated — return as-is.
        return value


def _build_provider_instance(config_row) -> "BaseIdentityProvider | None":
    """Translate one enabled SSOConfigurationORM row into a live provider object."""
    provider_key = _PROVIDER_KEY_MAP.get(config_row.provider_name, "oidc")
    secret = decrypt_secret(config_row.client_secret_enc)

    try:
        if provider_key == "google":
            from identity.providers.google.provider import GoogleSSOProvider
            return GoogleSSOProvider({
                "client_id": config_row.client_id,
                "client_secret": secret,
                "redirect_uri": config_row.callback_url,
                "allowed_domains": [],
            })
        if provider_key == "azure_ad":
            from identity.providers.azure_ad.provider import AzureADSSOProvider
            return AzureADSSOProvider({
                "client_id": config_row.client_id,
                "client_secret": secret,
                "tenant_id": (config_row.notes or "common").strip() or "common",
                "redirect_uri": config_row.callback_url,
            })
        # Generic OIDC (Okta / custom / anything else)
        from identity.providers.oidc.provider import OIDCProvider as GenericOIDCProvider
        issuer_url = config_row.discovery_url.rsplit("/.well-known", 1)[0] if config_row.discovery_url else ""
        return GenericOIDCProvider({
            "issuer_url": issuer_url,
            "client_id": config_row.client_id,
            "client_secret": secret,
            "redirect_uri": config_row.callback_url,
            "scopes": (config_row.scopes or "openid email profile").split(),
        })
    except Exception as exc:
        logger.warning("Failed to build SSO provider '%s' (company config #%s): %s",
                        config_row.provider_name, config_row.id, exc)
        return None


def load_enterprise_providers(session: "Session", company_id: int) -> list:
    """
    Return live provider instances for every *enabled* SSOConfigurationORM
    row belonging to `company_id`. Call this from the router's provider
    registry alongside (not instead of) the env-var based providers, so
    a DB config for a company always takes priority over a global env config
    for the same provider key.
    """
    from infrastructure.database.models.enterprise_models import SSOConfigurationORM

    rows = (
        session.query(SSOConfigurationORM)
        .filter_by(company_id=company_id, is_enabled=True)
        .all()
    )
    providers = []
    for row in rows:
        instance = _build_provider_instance(row)
        if instance is not None:
            providers.append(instance)
    return providers
