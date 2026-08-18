"""
identity/providers/base_provider.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 13 — Identity Provider Base Class.
ADDITIVE — zero changes to existing auth system.

All SSO providers implement this interface.
The existing login system is never modified — SSO is a side-by-side layer.
"""
from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional
import uuid

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Identity Data Structures
# ---------------------------------------------------------------------------

class IdentityProvider(str, Enum):
    GOOGLE      = "google"
    AZURE_AD    = "azure_ad"
    OIDC        = "oidc"
    SAML        = "saml"         # future-ready
    LOCAL       = "local"        # fallback to existing login


class AuthFlowType(str, Enum):
    AUTHORIZATION_CODE = "authorization_code"
    IMPLICIT           = "implicit"          # deprecated, avoid
    CLIENT_CREDENTIALS = "client_credentials"


@dataclass
class ExternalIdentity:
    """
    Normalized identity record from any external SSO provider.
    Maps to a QatariProp user via tenant_identity_mapper.
    """
    external_id:    str
    provider:       IdentityProvider
    email:          str
    display_name:   str
    first_name:     Optional[str] = None
    last_name:      Optional[str] = None
    avatar_url:     Optional[str] = None
    groups:         list[str] = field(default_factory=list)
    raw_claims:     dict = field(default_factory=dict)
    fetched_at:     datetime = field(default_factory=lambda: datetime.now(tz=timezone.utc))

    def to_dict(self) -> dict:
        return {
            "external_id":  self.external_id,
            "provider":     self.provider.value,
            "email":        self.email,
            "display_name": self.display_name,
            "first_name":   self.first_name,
            "last_name":    self.last_name,
            "groups":       self.groups,
        }


@dataclass
class SSOSession:
    """Active SSO session — bridges external identity to QatariProp session."""
    session_id:        str = field(default_factory=lambda: str(uuid.uuid4()))
    external_identity: Optional[ExternalIdentity] = None
    qatariprop_user_id: Optional[int] = None
    provider:          IdentityProvider = IdentityProvider.LOCAL
    access_token:      Optional[str] = None
    id_token:          Optional[str] = None
    refresh_token:     Optional[str] = None
    expires_at:        Optional[datetime] = None
    created_at:        datetime = field(default_factory=lambda: datetime.now(tz=timezone.utc))
    tenant_id:         Optional[int] = None
    roles:             list[str] = field(default_factory=list)
    is_active:         bool = True

    @property
    def is_expired(self) -> bool:
        if self.expires_at is None:
            return False
        return datetime.now(tz=timezone.utc) > self.expires_at

    def to_dict(self) -> dict:
        return {
            "session_id":          self.session_id,
            "provider":            self.provider.value,
            "qatariprop_user_id":  self.qatariprop_user_id,
            "tenant_id":           self.tenant_id,
            "roles":               self.roles,
            "is_active":           self.is_active,
            "is_expired":          self.is_expired,
            "created_at":          self.created_at.isoformat(),
        }


@dataclass
class OAuthCallbackData:
    """Data returned from OAuth2 callback."""
    code:         Optional[str] = None
    state:        Optional[str] = None
    error:        Optional[str] = None
    error_description: Optional[str] = None
    id_token:     Optional[str] = None


# ---------------------------------------------------------------------------
# Abstract Base Provider
# ---------------------------------------------------------------------------

class BaseIdentityProvider(ABC):
    """
    Abstract base for all SSO identity providers.
    Implement this to add any OAuth2/OIDC/SAML provider.
    """

    provider: IdentityProvider
    flow_type: AuthFlowType = AuthFlowType.AUTHORIZATION_CODE

    def __init__(self, config: dict):
        self.config         = config
        self.client_id      = config.get("client_id", "")
        self.client_secret  = config.get("client_secret", "")
        self.redirect_uri   = config.get("redirect_uri", "")
        self.scopes         = config.get("scopes", [])
        logger.info("[Identity] Provider %s initialized", self.provider.value)

    @abstractmethod
    def get_authorization_url(self, state: str, extra_params: dict | None = None) -> str:
        """Build the authorization URL to redirect the user to."""
        ...

    @abstractmethod
    def exchange_code_for_token(self, code: str, state: str) -> dict:
        """Exchange authorization code for access/id tokens."""
        ...

    @abstractmethod
    def get_user_identity(self, token_data: dict) -> ExternalIdentity:
        """Fetch and normalize user identity from provider."""
        ...

    def validate_state(self, expected: str, received: str) -> bool:
        """CSRF protection — validate OAuth state parameter."""
        return expected == received

    def test_connection(self) -> dict:
        """Optional: test provider connectivity."""
        return {"provider": self.provider.value, "status": "not_tested"}

    def revoke_token(self, token: str) -> bool:
        """Optional: revoke access/refresh token on logout."""
        logger.info("[Identity] %s revoke_token not implemented", self.provider.value)
        return False


# ---------------------------------------------------------------------------
# Audit Logger
# ---------------------------------------------------------------------------

class IdentityAuditLogger:
    """
    Audit log for all SSO/auth events.
    Required for enterprise compliance.
    """

    def __init__(self):
        self._log: list[dict] = []

    def log(
        self,
        event_type: str,
        provider: str,
        user_email: Optional[str] = None,
        user_id:    Optional[int] = None,
        tenant_id:  Optional[int] = None,
        success:    bool = True,
        error:      Optional[str] = None,
        metadata:   Optional[dict] = None,
    ) -> None:
        entry = {
            "event_id":   str(uuid.uuid4()),
            "event_type": event_type,
            "provider":   provider,
            "user_email": user_email,
            "user_id":    user_id,
            "tenant_id":  tenant_id,
            "success":    success,
            "error":      error,
            "metadata":   metadata or {},
            "timestamp":  datetime.now(tz=timezone.utc).isoformat(),
        }
        self._log.append(entry)
        if success:
            logger.info("[IdentityAudit] %s | provider=%s | user=%s", event_type, provider, user_email)
        else:
            logger.warning("[IdentityAudit] FAILED %s | provider=%s | error=%s", event_type, provider, error)

    def get_log(self, limit: int = 100) -> list[dict]:
        return self._log[-limit:]

    def get_failures(self) -> list[dict]:
        return [e for e in self._log if not e["success"]]


# Singleton audit logger
_audit_logger: Optional[IdentityAuditLogger] = None

def get_identity_audit_logger() -> IdentityAuditLogger:
    global _audit_logger
    if _audit_logger is None:
        _audit_logger = IdentityAuditLogger()
    return _audit_logger
