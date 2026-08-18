"""
presentation/web/routers/enterprise/company_router.py
======================================================
Enterprise Multi-Tenant 2.0 — Company Management Center REST API.
All endpoints require authentication. Admin endpoints require ADMIN role.
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel

from domain.models.enums import UserRole
from infrastructure.container import Container
from infrastructure.enterprise.tenant_management.company_service import CompanyService, SUBSCRIPTION_PLANS
from presentation.web.deps import get_container, get_current_user, require_authenticated_user

router = APIRouter(prefix="/enterprise/companies", tags=["Enterprise: Company Management"])


# ------------------------------------------------------------------
# Schemas
# ------------------------------------------------------------------

class ProvisionCompanyRequest(BaseModel):
    name: str
    name_ar: str = ""
    legal_name: str = ""
    subscription_plan: str = "basic"
    admin_email: str = ""
    phone: str = ""
    country: str = "QA"
    timezone: str = "Asia/Qatar"
    trial_days: int = 14


class UpdateSettingsRequest(BaseModel):
    logo_url: Optional[str] = None
    primary_color: Optional[str] = None
    secondary_color: Optional[str] = None
    default_language: Optional[str] = None
    default_currency: Optional[str] = None
    date_format: Optional[str] = None
    rtl_enabled: Optional[bool] = None
    late_fee_percentage: Optional[float] = None
    grace_period_days: Optional[int] = None
    contract_expiry_reminder_days: Optional[int] = None
    rent_reminder_days: Optional[int] = None
    require_approval_for_contracts: Optional[bool] = None
    require_approval_for_expenses: Optional[bool] = None


class UpgradePlanRequest(BaseModel):
    new_plan: str
    billing_cycle: str = "monthly"


class SuspendRequest(BaseModel):
    reason: str


class FeatureFlagRequest(BaseModel):
    flag_key: str
    flag_value: bool
    description: str = ""


# ------------------------------------------------------------------
# Routes
# ------------------------------------------------------------------

@router.get("/plans")
async def list_plans():
    """List all available subscription plans."""
    return SUBSCRIPTION_PLANS


@router.post("/provision", status_code=status.HTTP_201_CREATED)
async def provision_company(
    req: ProvisionCompanyRequest,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    """Provision a new company tenant (Admin only)."""
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required.")

    svc = CompanyService(container.session)
    result = svc.provision_company(
        owner_user_id=current_user.id,
        **req.model_dump(),
    )
    return result


@router.get("/")
async def list_companies(
    status_filter: Optional[str] = Query(None, alias="status"),
    plan_filter: Optional[str] = Query(None, alias="plan"),
    limit: int = Query(50, le=200),
    offset: int = Query(0, ge=0),
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required.")
    svc = CompanyService(container.session)
    return svc.list_companies(status=status_filter, plan=plan_filter, limit=limit, offset=offset)


@router.get("/{company_id}")
async def get_company(
    company_id: int,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = CompanyService(container.session)
    overview = svc.get_company_overview(company_id)
    if overview is None:
        raise HTTPException(status_code=404, detail="Company not found.")
    return overview


@router.post("/{company_id}/suspend")
async def suspend_company(
    company_id: int,
    req: SuspendRequest,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required.")
    svc = CompanyService(container.session)
    result = svc.suspend_company(company_id, req.reason, current_user.id)
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error"))
    return result


@router.post("/{company_id}/activate")
async def activate_company(
    company_id: int,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required.")
    svc = CompanyService(container.session)
    result = svc.activate_company(company_id, current_user.id)
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error"))
    return result


@router.post("/{company_id}/archive")
async def archive_company(
    company_id: int,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required.")
    svc = CompanyService(container.session)
    result = svc.archive_company(company_id, current_user.id)
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error"))
    return result


@router.post("/{company_id}/upgrade-plan")
async def upgrade_plan(
    company_id: int,
    req: UpgradePlanRequest,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required.")
    svc = CompanyService(container.session)
    result = svc.upgrade_plan(company_id, req.new_plan, req.billing_cycle)
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error"))
    return result


@router.get("/{company_id}/settings")
async def get_company_settings(
    company_id: int,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = CompanyService(container.session)
    settings = svc.get_settings(company_id)
    if settings is None:
        raise HTTPException(status_code=404, detail="Settings not found.")
    return settings


@router.put("/{company_id}/settings")
async def update_company_settings(
    company_id: int,
    req: UpdateSettingsRequest,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = CompanyService(container.session)
    data = {k: v for k, v in req.model_dump().items() if v is not None}
    result = svc.update_settings(company_id, data)
    return result


@router.get("/{company_id}/feature-flags")
async def get_feature_flags(
    company_id: int,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = CompanyService(container.session)
    return svc.get_feature_flags(company_id)


@router.post("/{company_id}/feature-flags")
async def set_feature_flag(
    company_id: int,
    req: FeatureFlagRequest,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required.")
    svc = CompanyService(container.session)
    svc.set_feature_flag(
        company_id,
        req.flag_key,
        req.flag_value,
        enabled_by=current_user.id,
        description=req.description,
    )
    return {"success": True}


@router.get("/{company_id}/analytics")
async def get_company_analytics(
    company_id: int,
    days: int = Query(30, ge=1, le=365),
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = CompanyService(container.session)
    return svc.get_usage_analytics(company_id, days=days)
