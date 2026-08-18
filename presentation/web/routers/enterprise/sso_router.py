"""
presentation/web/routers/enterprise/sso_router.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 13 — SSO Identity API Router.
ADDITIVE — zero changes to existing /auth routes.

Provides SSO endpoints:
  GET  /sso/providers          — list available providers
  GET  /sso/login/{provider}   — initiate SSO login
  GET  /sso/callback/{provider}— handle OAuth callback
  POST /sso/logout             — SSO logout
  GET  /sso/status             — bridge status
  GET  /sso/audit              — audit log
"""
from __future__ import annotations

import logging
import os
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import RedirectResponse, JSONResponse

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/sso",
    tags=["Phase 13 — Identity & SSO"],
)


#  Lazy provider factory 

def _build_bridge():
    """Build and configure the SSO bridge with all available providers."""
    from identity.session_bridge.bridge import get_sso_bridge
    from identity.tenant_identity_mapper.mapper import get_identity_mapper
    bridge  = get_sso_bridge()
    mapper  = get_identity_mapper()

    # Register Google if configured
    g_client_id = os.environ.get("GOOGLE_CLIENT_ID", "")
    if g_client_id and "google" not in bridge.list_providers():
        try:
            from identity.providers.google.provider import GoogleSSOProvider
            google = GoogleSSOProvider({
                "client_id":       g_client_id,
                "client_secret":   os.environ.get("GOOGLE_CLIENT_SECRET", ""),
                "redirect_uri":    os.environ.get("GOOGLE_REDIRECT_URI", ""),
                "allowed_domains": os.environ.get("GOOGLE_ALLOWED_DOMAINS", "").split(","),
            })
            bridge.register_provider(google)
            logger.info("[SSORouter] Google provider registered")
        except Exception as exc:
            logger.warning("[SSORouter] Google setup failed: %s", exc)

    # Register Azure AD if configured
    az_client_id = os.environ.get("AZURE_CLIENT_ID", "")
    if az_client_id and "azure_ad" not in bridge.list_providers():
        try:
            from identity.providers.azure_ad.provider import AzureADSSOProvider
            azure = AzureADSSOProvider({
                "client_id":     az_client_id,
                "client_secret": os.environ.get("AZURE_CLIENT_SECRET", ""),
                "tenant_id":     os.environ.get("AZURE_TENANT_ID", "common"),
                "redirect_uri":  os.environ.get("AZURE_REDIRECT_URI", ""),
            })
            bridge.register_provider(azure)
            logger.info("[SSORouter] Azure AD provider registered")
        except Exception as exc:
            logger.warning("[SSORouter] Azure AD setup failed: %s", exc)

    # Register OIDC if configured
    oidc_issuer = os.environ.get("OIDC_ISSUER_URL", "")
    if oidc_issuer and "oidc" not in bridge.list_providers():
        try:
            from identity.providers.oidc.provider import OIDCProvider
            oidc = OIDCProvider({
                "issuer_url":    oidc_issuer,
                "client_id":     os.environ.get("OIDC_CLIENT_ID", ""),
                "client_secret": os.environ.get("OIDC_CLIENT_SECRET", ""),
                "redirect_uri":  os.environ.get("OIDC_REDIRECT_URI", ""),
            })
            bridge.register_provider(oidc)
            logger.info("[SSORouter] OIDC provider registered")
        except Exception as exc:
            logger.warning("[SSORouter] OIDC setup failed: %s", exc)

    # Register DB-configured providers (per-company, from Settings → Security → SSO).
    # These take priority over the env-var providers above for the same provider key.
    try:
        from infrastructure.database.base import SessionFactory
        from infrastructure.enterprise.sso import load_enterprise_providers

        company_id = int(os.environ.get("DEFAULT_COMPANY_ID", "1") or "1")
        with SessionFactory() as db:
            for provider in load_enterprise_providers(db, company_id):
                bridge.register_provider(provider)
                logger.info("[SSORouter] DB-configured provider registered: %s", provider.provider)
    except Exception as exc:
        logger.warning("[SSORouter] No DB-configured SSO providers loaded: %s", exc)

    return bridge, mapper


#  Routes 

@router.get("/providers")
async def list_sso_providers():
    """List all configured and available SSO providers."""
    bridge, _ = _build_bridge()
    providers = []
    for name in bridge.list_providers():
        provider = bridge.get_provider(name)
        status   = provider.test_connection() if provider else {}
        providers.append({
            "name":   name,
            "status": status.get("status", "unknown"),
            "configured": status.get("status") in ("configured", "ok"),
        })
    return {
        "providers":         providers,
        "fallback_available": True,   # local login always works
    }


@router.get("/login/{provider}")
async def initiate_sso_login(
    provider:              str,
    request:               Request,
    tenant_id:             Optional[int] = Query(None),
    post_login_redirect:   str           = Query("/dashboard"),
):
    """
    Initiate SSO login for a provider.
    Redirects user to the provider's authorization page.
    """
    bridge, _ = _build_bridge()

    # Graceful fallback: if provider not configured, redirect to local login
    if bridge.should_fallback_to_local(provider):
        logger.warning("[SSORouter] Provider %s not configured, falling back to local login", provider)
        return RedirectResponse(url="/auth/login?sso_fallback=1")

    try:
        result = bridge.initiate_login(
            provider_name=provider,
            tenant_id=tenant_id,
            post_login_redirect=post_login_redirect,
        )
        return RedirectResponse(url=result["authorization_url"])
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        logger.error("[SSORouter] Login initiation error: %s", exc)
        return RedirectResponse(url="/auth/login?sso_error=1")


@router.get("/callback/{provider}")
async def handle_sso_callback(
    provider: str,
    request:  Request,
    code:     Optional[str] = Query(None),
    state:    Optional[str] = Query(None),
    error:    Optional[str] = Query(None),
    error_description: Optional[str] = Query(None),
):
    """
    Handle OAuth2 callback from SSO provider.
    Creates session and redirects to dashboard.
    """
    bridge, mapper = _build_bridge()

    from identity.providers.base_provider import OAuthCallbackData
    callback_data = OAuthCallbackData(
        code=code,
        state=state,
        error=error,
        error_description=error_description,
    )

    if error:
        logger.warning("[SSORouter] Callback error from %s: %s", provider, error)
        return RedirectResponse(url=f"/auth/login?sso_error={error}")

    try:
        sso_session = bridge.handle_callback(
            provider_name=provider,
            callback_data=callback_data,
            identity_mapper=mapper,
        )

        #  Bridge SSO session → existing Starlette session format 
        # The existing auth system reads request.session["username"] and
        # request.session["user_role"]. We must set these exact keys so that
        # TenantContextMiddleware and get_current_user() work unchanged.
        from infrastructure.database.base import SessionFactory
        from infrastructure.database.models.user import UserORM
        qp_user_id = sso_session.qatariprop_user_id
        with SessionFactory() as db:
            db_user = db.query(UserORM).filter_by(id=qp_user_id).first()

        if not db_user:
            logger.error("[SSORouter] SSO mapped user_id=%s not found in DB", qp_user_id)
            return RedirectResponse(url="/auth/login?sso_error=user_not_found")

        request.session["username"]    = db_user.username
        request.session["user_role"]   = db_user.role.value if hasattr(db_user.role, "value") else str(db_user.role)
        request.session["sso_session"] = sso_session.session_id
        request.session["sso_provider"] = provider

        logger.info(
            "[SSORouter] SSO login complete: user=%s provider=%s",
            sso_session.external_identity.email if sso_session.external_identity else "?",
            provider,
        )
        return RedirectResponse(url="/dashboard")

    except PermissionError as exc:
        logger.warning("[SSORouter] SSO permission denied: %s", exc)
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        logger.warning("[SSORouter] SSO callback invalid: %s", exc)
        return RedirectResponse(url=f"/auth/login?sso_error=invalid_state")
    except Exception as exc:
        logger.error("[SSORouter] SSO callback error: %s", exc)
        return RedirectResponse(url="/auth/login?sso_error=1")


@router.post("/logout")
async def sso_logout(request: Request):
    """Logout from SSO session (also clears web session)."""
    bridge, _ = _build_bridge()
    sso_session_id = request.session.get("sso_session")
    if sso_session_id:
        bridge.invalidate_session(sso_session_id)

    # Clear web session (non-destructive — existing logout still works too)
    request.session.clear()
    return RedirectResponse(url="/auth/login?logout=1")


@router.get("/status")
async def get_sso_status():
    """Get SSO bridge operational status."""
    bridge, mapper = _build_bridge()
    return {
        "bridge":  bridge.get_bridge_status(),
        "mapper":  mapper.get_stats(),
    }


@router.get("/audit")
async def get_sso_audit_log(limit: int = Query(50, ge=1, le=500)):
    """Get SSO audit log (enterprise compliance)."""
    from identity.providers.base_provider import get_identity_audit_logger
    audit = get_identity_audit_logger()
    return {
        "events":   audit.get_log(limit),
        "failures": audit.get_failures(),
    }
