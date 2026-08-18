"""
presentation/web/routers/enterprise/security_router.py
========================================================
Enterprise Security — 2FA enrollment, verification, device trust, SSO config.
"""
from __future__ import annotations


from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from domain.models.enums import UserRole
from infrastructure.container import Container
from infrastructure.enterprise.security.two_factor_service import TwoFactorService
from presentation.web.deps import get_container, get_current_user, require_authenticated_user

router = APIRouter(prefix="/enterprise/security", tags=["Enterprise: Security"])


# ------------------------------------------------------------------
# 2FA Schemas
# ------------------------------------------------------------------

class TOTPEnrollConfirmRequest(BaseModel):
    code: str


class TOTPVerifyRequest(BaseModel):
    user_id: int
    code: str


class BackupCodeRegenRequest(BaseModel):
    totp_code: str


class Disable2FARequest(BaseModel):
    totp_code: str


class TrustDeviceRequest(BaseModel):
    device_name: str = ""
    browser: str = ""
    os: str = ""
    ip_address: str = ""


class AdminReset2FARequest(BaseModel):
    target_user_id: int


# ------------------------------------------------------------------
# SSO Schemas
# ------------------------------------------------------------------

class SSOConfigRequest(BaseModel):
    provider_type: str           # saml2 | oidc | oauth2
    provider_name: str           # microsoft_entra | google_workspace | okta | custom
    display_name: str = ""
    is_enabled: bool = False
    # SAML
    saml_entity_id: str = ""
    saml_sso_url: str = ""
    saml_slo_url: str = ""
    saml_certificate: str = ""
    # OIDC/OAuth2
    client_id: str = ""
    client_secret: str = ""
    discovery_url: str = ""
    scopes: str = "openid email profile"
    callback_url: str = ""
    auto_provision_users: bool = True
    default_role: str = "staff"


# ------------------------------------------------------------------
# 2FA Routes
# ------------------------------------------------------------------

@router.get("/2fa/qr.png")
async def get_2fa_qr_png(data: str):
    """Render an otpauth:// URI as a PNG QR code for 2FA enrollment (no third-party network calls)."""
    import io
    import qrcode
    from fastapi.responses import StreamingResponse

    img = qrcode.make(data, box_size=6, border=2)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return StreamingResponse(buf, media_type="image/png")


@router.get("/2fa/status")
async def get_2fa_status(
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    """Get current 2FA status for the authenticated user."""
    svc = TwoFactorService(container.session)
    return svc.get_2fa_status(current_user.id)


@router.post("/2fa/enroll/begin")
async def begin_2fa_enrollment(
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    """
    Begin TOTP 2FA enrollment.
    Returns the TOTP secret and QR URI to display to the user.
    """
    svc = TwoFactorService(container.session)
    result = svc.begin_totp_enrollment(
        user_id=current_user.id,
        username=current_user.username,
    )
    return result


@router.post("/2fa/enroll/confirm")
async def confirm_2fa_enrollment(
    req: TOTPEnrollConfirmRequest,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    """
    Confirm TOTP enrollment with first valid code.
    Returns backup codes — shown ONCE.
    """
    svc = TwoFactorService(container.session)
    result = svc.confirm_totp_enrollment(current_user.id, req.code)
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error"))
    return result


@router.post("/2fa/verify")
async def verify_2fa_code(
    req: TOTPVerifyRequest,
    container: Container = Depends(get_container),
):
    """
    Verify a TOTP or backup code during login.
    Called after password verification as step-2 of login.
    """
    svc = TwoFactorService(container.session)
    result = svc.verify_2fa(req.user_id, req.code)
    if not result.get("success"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=result.get("error", "Invalid 2FA code"),
        )
    return result


@router.post("/2fa/backup-codes/regenerate")
async def regenerate_backup_codes(
    req: BackupCodeRegenRequest,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    """Regenerate backup codes. Requires current TOTP code to confirm."""
    svc = TwoFactorService(container.session)
    result = svc.regenerate_backup_codes(current_user.id, req.totp_code)
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error"))
    return result


@router.post("/2fa/disable")
async def disable_2fa(
    req: Disable2FARequest,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    """Disable 2FA. Requires current TOTP code to confirm."""
    svc = TwoFactorService(container.session)
    result = svc.disable_2fa(current_user.id, req.totp_code)
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error"))
    return result


@router.get("/2fa/trusted-devices")
async def list_trusted_devices(
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    """List trusted devices for the current user."""
    svc = TwoFactorService(container.session)
    return svc.get_trusted_devices(current_user.id)


@router.post("/2fa/trusted-devices")
async def add_trusted_device(
    req: TrustDeviceRequest,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    """Trust the current device (skip 2FA for this device)."""
    svc = TwoFactorService(container.session)
    fingerprint = svc.trust_device(
        user_id=current_user.id,
        device_name=req.device_name,
        browser=req.browser,
        os=req.os,
        ip_address=req.ip_address,
    )
    return {"fingerprint": fingerprint, "expires_in_days": 30}


@router.delete("/2fa/trusted-devices/{device_id}")
async def revoke_trusted_device(
    device_id: int,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = TwoFactorService(container.session)
    if not svc.revoke_trusted_device(current_user.id, device_id):
        raise HTTPException(status_code=404, detail="Device not found.")
    return {"success": True}


# -- Admin 2FA controls ---

@router.post("/2fa/admin/enforce")
async def admin_enforce_2fa(
    req: AdminReset2FARequest,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    """Admin: force 2FA enrollment for a user."""
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required.")
    svc = TwoFactorService(container.session)
    return svc.admin_enforce_2fa(req.target_user_id, current_user.id)


@router.post("/2fa/admin/reset")
async def admin_reset_2fa(
    req: AdminReset2FARequest,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    """Admin: reset 2FA for a user (e.g. lost device)."""
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required.")
    svc = TwoFactorService(container.session)
    return svc.admin_reset_2fa(req.target_user_id, current_user.id)


@router.post("/2fa/admin/unlock")
async def admin_unlock_2fa(
    req: AdminReset2FARequest,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    """Admin: unlock a 2FA-locked user account."""
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required.")
    svc = TwoFactorService(container.session)
    return svc.admin_unlock_2fa(req.target_user_id)


# ------------------------------------------------------------------
# SSO Routes
# ------------------------------------------------------------------

@router.get("/sso/{company_id}/configs")
async def list_sso_configs(
    company_id: int,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    """List SSO configurations for a company."""
    from infrastructure.database.models.enterprise_models import SSOConfigurationORM
    configs = (
        container.session.query(SSOConfigurationORM)
        .filter_by(company_id=company_id)
        .all()
    )
    return [
        {
            "id": c.id,
            "provider_type": c.provider_type,
            "provider_name": c.provider_name,
            "display_name": c.display_name,
            "is_enabled": c.is_enabled,
            "is_default": c.is_default,
            "auto_provision_users": c.auto_provision_users,
            "default_role": c.default_role_for_sso_users,
            "created_at": c.created_at.isoformat(),
        }
        for c in configs
    ]


@router.post("/sso/{company_id}/configs", status_code=status.HTTP_201_CREATED)
async def create_sso_config(
    company_id: int,
    req: SSOConfigRequest,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    """Create a new SSO configuration for a company."""
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required.")

    from infrastructure.database.models.enterprise_models import SSOConfigurationORM
    config = SSOConfigurationORM(
        company_id=company_id,
        provider_type=req.provider_type,
        provider_name=req.provider_name,
        display_name=req.display_name,
        is_enabled=req.is_enabled,
        saml_entity_id=req.saml_entity_id,
        saml_sso_url=req.saml_sso_url,
        saml_slo_url=req.saml_slo_url,
        saml_certificate=req.saml_certificate,
        client_id=req.client_id,
        discovery_url=req.discovery_url,
        scopes=req.scopes,
        callback_url=req.callback_url,
        auto_provision_users=req.auto_provision_users,
        default_role_for_sso_users=req.default_role,
    )
    container.session.add(config)
    container.session.flush()

    return {"id": config.id, "provider_name": config.provider_name}


@router.put("/sso/{company_id}/configs/{config_id}/toggle")
async def toggle_sso_config(
    company_id: int,
    config_id: int,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required.")

    from infrastructure.database.models.enterprise_models import SSOConfigurationORM
    config = (
        container.session.query(SSOConfigurationORM)
        .filter_by(id=config_id, company_id=company_id)
        .first()
    )
    if config is None:
        raise HTTPException(status_code=404, detail="SSO configuration not found.")
    config.is_enabled = not config.is_enabled
    container.session.flush()
    return {"is_enabled": config.is_enabled}
