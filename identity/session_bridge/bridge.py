"""
identity/session_bridge/bridge.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 13 — SSO Session Bridge.
ADDITIVE — zero changes to existing auth system.

Bridges external SSO sessions → existing QatariProp session format.
The existing login system is NEVER modified.
SSO sessions fall back gracefully to local login.
"""
from __future__ import annotations

import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from identity.providers.base_provider import (
    BaseIdentityProvider, ExternalIdentity, IdentityProvider,
    SSOSession, OAuthCallbackData, get_identity_audit_logger,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Redis-backed session state stores
# Falls back gracefully to in-memory if Redis is unavailable (single-process only).
# TTLs prevent unbounded memory growth: state tokens expire in 10 min, SSO
# sessions expire with their access tokens (default 1 h).
# ---------------------------------------------------------------------------
_STATE_TTL_SECONDS  = 600    # 10 minutes — enough for any SSO round-trip
_SESSION_TTL_SECONDS = 3600  # 1 hour  — matches typical OAuth token lifetime


def _redis_set(key: str, value: dict, ttl: int) -> bool:
    try:
        from infrastructure.cache.redis_client import cache_set
        return cache_set(key, value, ttl=ttl)
    except Exception:
        return False


def _redis_get(key: str) -> Optional[dict]:
    try:
        from infrastructure.cache.redis_client import cache_get
        return cache_get(key)
    except Exception:
        return None


def _redis_delete(key: str) -> None:
    try:
        from infrastructure.cache.redis_client import cache_delete
        cache_delete(key)
    except Exception:
        pass


# In-memory fallbacks (single-process only — used when Redis is unreachable)
_state_store_fallback:   dict[str, dict]       = {}
_session_store_fallback: dict[str, dict]       = {}


class _StateStore:
    """Redis-first state store with in-memory fallback."""
    _PREFIX = "sso:state:"

    def set(self, token: str, data: dict) -> None:
        key = self._PREFIX + token
        if not _redis_set(key, data, ttl=_STATE_TTL_SECONDS):
            _state_store_fallback[key] = data

    def pop(self, token: str, default=None):
        if not token:
            return default
        key = self._PREFIX + token
        data = _redis_get(key)
        if data is not None:
            _redis_delete(key)
            return data
        return _state_store_fallback.pop(key, default)

    def __len__(self):
        try:
            from infrastructure.cache.redis_client import cache_scan_keys
            return len(cache_scan_keys(self._PREFIX + "*"))
        except Exception:
            return len(_state_store_fallback)


class _SessionStore:
    """Redis-first SSO session store with in-memory fallback."""
    _PREFIX = "sso:session:"

    def _serialize(self, session: SSOSession) -> dict:
        return {
            "session_id":            session.session_id,
            "qatariprop_user_id":    session.qatariprop_user_id,
            "provider":              session.provider.value if hasattr(session.provider, "value") else str(session.provider),
            "access_token":          session.access_token,
            "id_token":              session.id_token,
            "refresh_token":         session.refresh_token,
            "expires_at":            session.expires_at.isoformat() if session.expires_at else None,
            "tenant_id":             session.tenant_id,
            "roles":                 session.roles or [],
            "is_active":             session.is_active,
            "external_email":        session.external_identity.email if session.external_identity else None,
        }

    def set(self, session: SSOSession) -> None:
        key = self._PREFIX + session.session_id
        serialized = self._serialize(session)
        ttl = _SESSION_TTL_SECONDS
        if session.expires_at:
            remaining = int((session.expires_at - datetime.now(tz=timezone.utc)).total_seconds())
            if remaining > 0:
                ttl = remaining
        if not _redis_set(key, serialized, ttl=ttl):
            _session_store_fallback[key] = session

    def get(self, session_id: str) -> Optional[SSOSession]:
        key = self._PREFIX + session_id
        data = _redis_get(key)
        if data is not None:
            # Reconstruct a lightweight proxy; full deserialization requires
            # rebuilding ExternalIdentity which we cannot do without extra data.
            # Return the raw dict wrapped — callers only use .is_active, .is_expired,
            # .access_token, .provider, .qatariprop_user_id.
            return _RedisSSOSessionProxy(data)
        return _session_store_fallback.get(key)

    def pop(self, session_id: str, default=None):
        key = self._PREFIX + session_id
        data = _redis_get(key)
        if data is not None:
            _redis_delete(key)
            return _RedisSSOSessionProxy(data)
        return _session_store_fallback.pop(key, default)

    def values(self):
        """Iterate active sessions — Redis scan + fallback."""
        results = []
        try:
            from infrastructure.cache.redis_client import cache_scan_keys, cache_get
            for k in cache_scan_keys(self._PREFIX + "*"):
                d = cache_get(k)
                if d:
                    results.append(_RedisSSOSessionProxy(d))
        except Exception:
            results.extend(_session_store_fallback.values())
        return results

    def __setitem__(self, session_id: str, session: SSOSession):
        self.set(session)

    def __len__(self):
        try:
            from infrastructure.cache.redis_client import cache_scan_keys
            return len(cache_scan_keys(self._PREFIX + "*"))
        except Exception:
            return len(_session_store_fallback)


class _RedisSSOSessionProxy:
    """Lightweight read-only view over a deserialised Redis SSO session dict."""
    def __init__(self, data: dict):
        self._d = data
        self.session_id             = data.get("session_id", "")
        self.qatariprop_user_id     = data.get("qatariprop_user_id")
        self.access_token           = data.get("access_token")
        self.id_token               = data.get("id_token")
        self.refresh_token          = data.get("refresh_token")
        self.tenant_id              = data.get("tenant_id")
        self.roles                  = data.get("roles", [])
        self.is_active              = data.get("is_active", True)
        self.external_identity      = None   # not reconstructed from Redis
        raw_expires = data.get("expires_at")
        self.expires_at = datetime.fromisoformat(raw_expires) if raw_expires else None
        # provider stored as string value
        _prov_val = data.get("provider", "")
        try:
            self.provider = IdentityProvider(_prov_val)
        except ValueError:
            self.provider = _prov_val

    @property
    def is_expired(self) -> bool:
        if self.expires_at is None:
            return False
        return datetime.now(tz=timezone.utc) >= self.expires_at


_state_store   = _StateStore()
_session_store = _SessionStore()


class SSOSessionBridge:
    """
    Orchestrates the full SSO login flow:
      1. Generate state + redirect URL
      2. Handle OAuth callback (code exchange)
      3. Normalize identity
      4. Map to QatariProp user (via TenantIdentityMapper)
      5. Create a session bridged to existing session format
      6. Fallback to local login if SSO fails

    NEVER modifies the existing auth session management.
    Works as a plug-in side-by-side with existing /auth routes.
    """

    def __init__(self):
        self._providers: dict[IdentityProvider, BaseIdentityProvider] = {}
        self._audit     = get_identity_audit_logger()

    #  Provider Registry 

    def register_provider(self, provider: BaseIdentityProvider) -> None:
        """Register an SSO provider. Multiple providers supported."""
        self._providers[provider.provider] = provider
        logger.info("[SessionBridge] Registered provider: %s", provider.provider.value)

    def get_provider(self, provider_name: str) -> Optional[BaseIdentityProvider]:
        try:
            key = IdentityProvider(provider_name)
            return self._providers.get(key)
        except ValueError:
            return None

    def list_providers(self) -> list[str]:
        return [p.value for p in self._providers.keys()]

    #  Step 1: Initiate SSO Login 

    def initiate_login(
        self,
        provider_name: str,
        tenant_id: Optional[int] = None,
        post_login_redirect: str = "/dashboard",
    ) -> dict:
        """
        Start SSO login flow.
        Returns: {authorization_url, state, provider}
        """
        provider = self.get_provider(provider_name)
        if not provider:
            raise ValueError(f"Unknown SSO provider: {provider_name}. "
                             f"Available: {self.list_providers()}")

        state = secrets.token_urlsafe(32)
        _state_store[state] = {
            "provider":            provider_name,
            "tenant_id":           tenant_id,
            "post_login_redirect": post_login_redirect,
            "created_at":          datetime.now(tz=timezone.utc).isoformat(),
        }

        auth_url = provider.get_authorization_url(state)
        self._audit.log(
            event_type="sso_login_initiated",
            provider=provider_name,
            tenant_id=tenant_id,
            success=True,
            metadata={"state_prefix": state[:8]},
        )
        logger.info("[SessionBridge] SSO login initiated: provider=%s tenant=%s", provider_name, tenant_id)
        return {
            "authorization_url": auth_url,
            "state":             state,
            "provider":          provider_name,
        }

    #  Step 2: Handle OAuth Callback 

    def handle_callback(
        self,
        provider_name: str,
        callback_data: OAuthCallbackData,
        identity_mapper,      # TenantIdentityMapper (injected, no import coupling)
    ) -> SSOSession:
        """
        Handle OAuth2 callback and create SSO session.
        Returns: SSOSession (with qatariprop_user_id resolved)
        """
        # Error from provider
        if callback_data.error:
            self._audit.log(
                event_type="sso_callback_error",
                provider=provider_name,
                success=False,
                error=callback_data.error_description or callback_data.error,
            )
            raise ValueError(f"SSO error from {provider_name}: {callback_data.error_description}")

        # Validate state (CSRF protection)
        state_info = _state_store.pop(callback_data.state or "", None)
        if not state_info:
            self._audit.log("sso_state_invalid", provider_name, success=False, error="Invalid state")
            raise ValueError("Invalid or expired SSO state. Possible CSRF attack.")

        provider = self.get_provider(provider_name)
        if not provider:
            raise ValueError(f"Unknown provider: {provider_name}")

        # Exchange code for tokens
        token_data = provider.exchange_code_for_token(
            code=callback_data.code or "",
            state=callback_data.state or "",
        )
        if "error" in token_data:
            self._audit.log("sso_token_error", provider_name, success=False, error=token_data["error"])
            raise ValueError(f"Token exchange failed: {token_data['error']}")

        # Get user identity
        identity: ExternalIdentity = provider.get_user_identity(token_data)

        # Map to QatariProp user
        tenant_id   = state_info.get("tenant_id")
        user_id, roles = identity_mapper.map_identity_to_user(
            identity=identity,
            tenant_id=tenant_id,
        )

        # Create SSO session
        expires_in = token_data.get("expires_in", 3600)
        session = SSOSession(
            external_identity=identity,
            qatariprop_user_id=user_id,
            provider=provider.provider,
            access_token=token_data.get("access_token"),
            id_token=token_data.get("id_token"),
            refresh_token=token_data.get("refresh_token"),
            expires_at=datetime.now(tz=timezone.utc) + timedelta(seconds=expires_in),
            tenant_id=tenant_id,
            roles=roles,
            is_active=True,
        )
        _session_store.set(session)

        self._audit.log(
            event_type="sso_login_success",
            provider=provider_name,
            user_email=identity.email,
            user_id=user_id,
            tenant_id=tenant_id,
            success=True,
        )
        logger.info(
            "[SessionBridge] SSO login success: user=%s provider=%s",
            identity.email, provider_name,
        )
        return session

    #  Fallback Logic 

    def should_fallback_to_local(self, provider_name: str) -> bool:
        """Check if SSO provider is available; fallback to local login if not."""
        provider = self.get_provider(provider_name)
        if not provider:
            return True
        conn = provider.test_connection()
        return conn.get("status") not in ("configured", "ok")

    #  Session Management 

    def get_session(self, session_id: str) -> Optional[SSOSession]:
        return _session_store.get(session_id)

    def invalidate_session(self, session_id: str) -> bool:
        session = _session_store.pop(session_id, None)
        if session:
            session.is_active = False
            # Optionally revoke token
            if session.access_token:
                provider = self._providers.get(session.provider)
                if provider:
                    provider.revoke_token(session.access_token)
            self._audit.log(
                "sso_logout",
                provider=session.provider.value,
                user_email=session.external_identity.email if session.external_identity else None,
                user_id=session.qatariprop_user_id,
                success=True,
            )
            return True
        return False

    def get_bridge_status(self) -> dict:
        active_sessions = sum(
            1 for s in _session_store.values()
            if s.is_active and not s.is_expired
        )
        return {
            "providers_registered": len(self._providers),
            "providers":            self.list_providers(),
            "active_sessions":      active_sessions,
            "pending_states":       len(_state_store),
            "total_audit_events":   len(self._audit.get_log()),
        }


# ---------------------------------------------------------------------------
# Singleton
# ---------------------------------------------------------------------------

_bridge_instance: Optional[SSOSessionBridge] = None

def get_sso_bridge() -> SSOSessionBridge:
    global _bridge_instance
    if _bridge_instance is None:
        _bridge_instance = SSOSessionBridge()
    return _bridge_instance
