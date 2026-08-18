"""
identity/providers/azure_ad/provider.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 13 — Microsoft Azure Active Directory SSO Provider.
ADDITIVE — zero changes to existing auth system.

Supports:
  - Single-tenant (corporate) Azure AD
  - Multi-tenant Azure AD
  - Azure AD B2C (consumer)
  - Role mapping from Azure AD groups/roles
"""
from __future__ import annotations

import logging
import urllib.parse

from identity.providers.base_provider import (
    AuthFlowType, BaseIdentityProvider, ExternalIdentity, IdentityProvider,
)

logger = logging.getLogger(__name__)

AZURE_AUTH_BASE  = "https://login.microsoftonline.com"
MS_GRAPH_URL     = "https://graph.microsoft.com/v1.0"

DEFAULT_SCOPES = ["openid", "email", "profile", "User.Read"]


class AzureADSSOProvider(BaseIdentityProvider):
    """
    Microsoft Azure AD / Entra ID SSO Provider.
    Supports single-tenant, multi-tenant, and B2C configurations.
    """

    provider  = IdentityProvider.AZURE_AD
    flow_type = AuthFlowType.AUTHORIZATION_CODE

    def __init__(self, config: dict):
        super().__init__(config)
        self.tenant_id = config.get("tenant_id", "common")
        self.scopes    = config.get("scopes", DEFAULT_SCOPES)
        self.fetch_groups = config.get("fetch_groups", False)
        self._auth_url  = f"{AZURE_AUTH_BASE}/{self.tenant_id}/oauth2/v2.0/authorize"
        self._token_url = f"{AZURE_AUTH_BASE}/{self.tenant_id}/oauth2/v2.0/token"

    def get_authorization_url(self, state: str, extra_params: dict | None = None) -> str:
        """Build Azure AD OAuth2 authorization URL."""
        params = {
            "client_id":     self.client_id,
            "redirect_uri":  self.redirect_uri,
            "response_type": "code",
            "response_mode": "query",
            "scope":         " ".join(self.scopes),
            "state":         state,
            "prompt":        "select_account",
        }
        if extra_params:
            params.update(extra_params)
        url = f"{self._auth_url}?{urllib.parse.urlencode(params)}"
        logger.debug("[AzureAD SSO] Auth URL built for tenant=%s state=%s", self.tenant_id, state[:8])
        return url

    def exchange_code_for_token(self, code: str, state: str) -> dict:
        """Exchange code for Azure AD tokens."""
        try:
            import httpx
            resp = httpx.post(
                self._token_url,
                data={
                    "client_id":     self.client_id,
                    "client_secret": self.client_secret,
                    "redirect_uri":  self.redirect_uri,
                    "code":          code,
                    "grant_type":    "authorization_code",
                    "scope":         " ".join(self.scopes),
                },
                timeout=10,
            )
            resp.raise_for_status()
            token_data = resp.json()
            logger.info("[AzureAD SSO] Token exchange successful for tenant=%s", self.tenant_id)
            return token_data
        except Exception as exc:
            logger.error("[AzureAD SSO] Token exchange failed: %s", exc)
            return {"error": str(exc)}

    def get_user_identity(self, token_data: dict) -> ExternalIdentity:
        """Fetch user profile from Microsoft Graph API."""
        access_token = token_data.get("access_token", "")
        headers = {"Authorization": f"Bearer {access_token}"}

        try:
            import httpx
            resp = httpx.get(
                f"{MS_GRAPH_URL}/me",
                headers=headers,
                timeout=10,
            )
            resp.raise_for_status()
            profile = resp.json()
        except Exception as exc:
            logger.error("[AzureAD SSO] Graph /me failed: %s", exc)
            raise

        # Optionally fetch group memberships
        groups = []
        if self.fetch_groups:
            try:
                import httpx
                grp_resp = httpx.get(
                    f"{MS_GRAPH_URL}/me/memberOf",
                    headers=headers,
                    timeout=10,
                )
                if grp_resp.status_code == 200:
                    groups = [
                        g.get("displayName", g.get("id", ""))
                        for g in grp_resp.json().get("value", [])
                    ]
            except Exception as exc:
                logger.warning("[AzureAD SSO] Failed to fetch groups: %s", exc)

        email = (
            profile.get("mail")
            or profile.get("userPrincipalName", "")
        )

        return ExternalIdentity(
            external_id=profile.get("id", ""),
            provider=IdentityProvider.AZURE_AD,
            email=email,
            display_name=profile.get("displayName", email),
            first_name=profile.get("givenName"),
            last_name=profile.get("surname"),
            avatar_url=None,  # Graph photo requires separate call
            groups=groups,
            raw_claims=profile,
        )

    def test_connection(self) -> dict:
        if not self.client_id:
            return {"provider": "azure_ad", "status": "not_configured", "error": "Missing client_id"}
        if not self.tenant_id:
            return {"provider": "azure_ad", "status": "not_configured", "error": "Missing tenant_id"}
        return {
            "provider":    "azure_ad",
            "status":      "configured",
            "tenant_id":   self.tenant_id,
            "client_id":   self.client_id[:8] + "...",
            "fetch_groups": self.fetch_groups,
        }
