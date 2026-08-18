"""
identity/providers/oidc/provider.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 13 — Generic OpenID Connect (OIDC) Provider.
ADDITIVE — zero changes to existing auth system.

Works with ANY OIDC-compliant IdP:
  - Okta, Auth0, Keycloak, PingFederate, AWS Cognito, etc.
  - Supports OIDC Discovery (.well-known/openid-configuration)
"""
from __future__ import annotations

import logging
import urllib.parse
from typing import Optional

from identity.providers.base_provider import (
    AuthFlowType, BaseIdentityProvider, ExternalIdentity, IdentityProvider,
)

logger = logging.getLogger(__name__)

DEFAULT_SCOPES = ["openid", "email", "profile"]


class OIDCProvider(BaseIdentityProvider):
    """
    Generic OIDC provider — configure with any OIDC-compliant IdP.
    Auto-discovers endpoints via OIDC Discovery document.
    """

    provider  = IdentityProvider.OIDC
    flow_type = AuthFlowType.AUTHORIZATION_CODE

    def __init__(self, config: dict):
        super().__init__(config)
        self.issuer_url   = config.get("issuer_url", "").rstrip("/")
        self.scopes       = config.get("scopes", DEFAULT_SCOPES)
        self._discovered: dict = {}
        self._discovery_attempted = False

    def discover(self) -> dict:
        """Fetch OIDC discovery document (cached per instance)."""
        if self._discovered or self._discovery_attempted:
            return self._discovered
        self._discovery_attempted = True
        discovery_url = f"{self.issuer_url}/.well-known/openid-configuration"
        try:
            import httpx
            resp = httpx.get(discovery_url, timeout=10)
            resp.raise_for_status()
            self._discovered = resp.json()
            logger.info(
                "[OIDC] Discovery successful for %s — found %d endpoints",
                self.issuer_url, len(self._discovered),
            )
        except Exception as exc:
            logger.error("[OIDC] Discovery failed for %s: %s", self.issuer_url, exc)
        return self._discovered

    @property
    def authorization_endpoint(self) -> str:
        return self.discover().get(
            "authorization_endpoint",
            f"{self.issuer_url}/authorize",
        )

    @property
    def token_endpoint(self) -> str:
        return self.discover().get(
            "token_endpoint",
            f"{self.issuer_url}/token",
        )

    @property
    def userinfo_endpoint(self) -> str:
        return self.discover().get(
            "userinfo_endpoint",
            f"{self.issuer_url}/userinfo",
        )

    @property
    def revocation_endpoint(self) -> Optional[str]:
        return self.discover().get("revocation_endpoint")

    def get_authorization_url(self, state: str, extra_params: dict | None = None) -> str:
        """Build OIDC authorization URL."""
        params = {
            "client_id":     self.client_id,
            "redirect_uri":  self.redirect_uri,
            "response_type": "code",
            "scope":         " ".join(self.scopes),
            "state":         state,
            "nonce":         state[:16],  # basic nonce
        }
        if extra_params:
            params.update(extra_params)
        return f"{self.authorization_endpoint}?{urllib.parse.urlencode(params)}"

    def exchange_code_for_token(self, code: str, state: str) -> dict:
        """Exchange code for tokens via OIDC token endpoint."""
        try:
            import httpx
            resp = httpx.post(
                self.token_endpoint,
                data={
                    "client_id":     self.client_id,
                    "client_secret": self.client_secret,
                    "redirect_uri":  self.redirect_uri,
                    "code":          code,
                    "grant_type":    "authorization_code",
                },
                timeout=10,
            )
            resp.raise_for_status()
            token_data = resp.json()
            logger.info("[OIDC] Token exchange successful from %s", self.issuer_url)
            return token_data
        except Exception as exc:
            logger.error("[OIDC] Token exchange failed: %s", exc)
            return {"error": str(exc)}

    def get_user_identity(self, token_data: dict) -> ExternalIdentity:
        """Fetch user claims from OIDC userinfo endpoint."""
        access_token = token_data.get("access_token", "")
        try:
            import httpx
            resp = httpx.get(
                self.userinfo_endpoint,
                headers={"Authorization": f"Bearer {access_token}"},
                timeout=10,
            )
            resp.raise_for_status()
            claims = resp.json()
        except Exception as exc:
            logger.error("[OIDC] Userinfo failed: %s", exc)
            raise

        # Normalize common OIDC claim names
        email = claims.get("email", claims.get("preferred_username", ""))
        name  = (
            claims.get("name")
            or f"{claims.get('given_name', '')} {claims.get('family_name', '')}".strip()
            or email
        )

        return ExternalIdentity(
            external_id=claims.get("sub", ""),
            provider=IdentityProvider.OIDC,
            email=email,
            display_name=name,
            first_name=claims.get("given_name"),
            last_name=claims.get("family_name"),
            avatar_url=claims.get("picture"),
            groups=claims.get("groups", []),
            raw_claims=claims,
        )

    def revoke_token(self, token: str) -> bool:
        endpoint = self.revocation_endpoint
        if not endpoint:
            return False
        try:
            import httpx
            resp = httpx.post(endpoint, data={"token": token}, timeout=5)
            return resp.status_code in (200, 204)
        except Exception as exc:
            logger.warning("[OIDC] Token revoke failed: %s", exc)
            return False

    def test_connection(self) -> dict:
        if not self.issuer_url:
            return {"provider": "oidc", "status": "not_configured", "error": "Missing issuer_url"}
        disc = self.discover()
        if disc:
            return {
                "provider":   "oidc",
                "status":     "configured",
                "issuer":     self.issuer_url,
                "discovered": len(disc) > 0,
                "scopes_supported": disc.get("scopes_supported", []),
            }
        return {"provider": "oidc", "status": "discovery_failed", "issuer": self.issuer_url}
