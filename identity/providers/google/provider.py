"""
identity/providers/google/provider.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 13 — Google Workspace SSO Provider.
ADDITIVE — zero changes to existing auth system.

Implements OAuth2 + OIDC with Google.
Supports Workspace domain restriction for enterprise.
"""
from __future__ import annotations

import logging
import urllib.parse

from identity.providers.base_provider import (
    AuthFlowType, BaseIdentityProvider, ExternalIdentity, IdentityProvider,
)

logger = logging.getLogger(__name__)

GOOGLE_AUTH_URL    = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL   = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v3/userinfo"
GOOGLE_REVOKE_URL  = "https://oauth2.googleapis.com/revoke"

DEFAULT_SCOPES = ["openid", "email", "profile"]


class GoogleSSOProvider(BaseIdentityProvider):
    """
    Google Workspace SSO using OAuth2 + OIDC.
    Optionally restricts login to specific Google Workspace domains.
    """

    provider  = IdentityProvider.GOOGLE
    flow_type = AuthFlowType.AUTHORIZATION_CODE

    def __init__(self, config: dict):
        super().__init__(config)
        self.allowed_domains: list[str] = config.get("allowed_domains", [])
        self.scopes = config.get("scopes", DEFAULT_SCOPES)
        self._hd_hint = config.get("hd", "")  # hosted domain hint

    def get_authorization_url(self, state: str, extra_params: dict | None = None) -> str:
        """Build Google OAuth2 authorization URL."""
        params = {
            "client_id":     self.client_id,
            "redirect_uri":  self.redirect_uri,
            "response_type": "code",
            "scope":         " ".join(self.scopes),
            "state":         state,
            "access_type":   "offline",
            "prompt":        "select_account",
        }
        if self._hd_hint:
            params["hd"] = self._hd_hint
        if extra_params:
            params.update(extra_params)
        url = f"{GOOGLE_AUTH_URL}?{urllib.parse.urlencode(params)}"
        logger.debug("[Google SSO] Auth URL built for state=%s", state[:8])
        return url

    def exchange_code_for_token(self, code: str, state: str) -> dict:
        """Exchange authorization code for Google tokens."""
        try:
            import httpx
            resp = httpx.post(
                GOOGLE_TOKEN_URL,
                data={
                    "code":          code,
                    "client_id":     self.client_id,
                    "client_secret": self.client_secret,
                    "redirect_uri":  self.redirect_uri,
                    "grant_type":    "authorization_code",
                },
                timeout=10,
            )
            resp.raise_for_status()
            token_data = resp.json()
            logger.info("[Google SSO] Token exchange successful")
            return token_data
        except Exception as exc:
            logger.error("[Google SSO] Token exchange failed: %s", exc)
            return {"error": str(exc)}

    def get_user_identity(self, token_data: dict) -> ExternalIdentity:
        """Fetch user info from Google and normalize to ExternalIdentity."""
        access_token = token_data.get("access_token", "")
        try:
            import httpx
            resp = httpx.get(
                GOOGLE_USERINFO_URL,
                headers={"Authorization": f"Bearer {access_token}"},
                timeout=10,
            )
            resp.raise_for_status()
            claims = resp.json()
        except Exception as exc:
            logger.error("[Google SSO] Userinfo fetch failed: %s", exc)
            raise

        email = claims.get("email", "")

        # Domain restriction check
        if self.allowed_domains:
            domain = email.split("@")[-1] if "@" in email else ""
            if domain not in self.allowed_domains:
                raise PermissionError(
                    f"Email domain '{domain}' not in allowed domains: {self.allowed_domains}"
                )

        return ExternalIdentity(
            external_id=claims.get("sub", ""),
            provider=IdentityProvider.GOOGLE,
            email=email,
            display_name=claims.get("name", email),
            first_name=claims.get("given_name"),
            last_name=claims.get("family_name"),
            avatar_url=claims.get("picture"),
            groups=[],  # Google Workspace groups require Admin SDK
            raw_claims=claims,
        )

    def revoke_token(self, token: str) -> bool:
        try:
            import httpx
            resp = httpx.post(
                GOOGLE_REVOKE_URL,
                params={"token": token},
                timeout=5,
            )
            return resp.status_code == 200
        except Exception as exc:
            logger.warning("[Google SSO] Token revoke failed: %s", exc)
            return False

    def test_connection(self) -> dict:
        if not self.client_id:
            return {"provider": "google", "status": "not_configured", "error": "Missing client_id"}
        return {
            "provider":         "google",
            "status":           "configured",
            "client_id":        self.client_id[:8] + "...",
            "allowed_domains":  self.allowed_domains,
            "scopes":           self.scopes,
        }
