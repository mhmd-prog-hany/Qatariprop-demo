"""
presentation/web/routers/enterprise/api_platform_router.py
===========================================================
Enterprise API Platform — API keys, scopes, webhooks, developer portal.
"""
from __future__ import annotations
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from infrastructure.container import Container
from infrastructure.enterprise.api_platform.api_key_service import APIKeyService, WebhookService
from presentation.web.deps import get_container, get_current_user, require_authenticated_user

router = APIRouter(prefix="/enterprise/api", tags=["Enterprise: API Platform"])


class CreateAPIKeyRequest(BaseModel):
    key_name: str
    scopes: list[str]
    environment: str = "live"
    rate_limit_per_minute: int = 60
    rate_limit_per_day: int = 10000
    description: str = ""
    expires_in_days: Optional[int] = None


class RegisterWebhookRequest(BaseModel):
    endpoint_url: str
    events: list[str]
    description: str = ""
    timeout_seconds: int = 30
    retry_count: int = 3


# ------------------------------------------------------------------
# API Key management
# ------------------------------------------------------------------

@router.get("/scopes")
async def list_scopes():
    """List all available API scopes."""
    from infrastructure.enterprise.api_platform.api_key_service import API_SCOPES
    return API_SCOPES


@router.get("/keys")
async def list_api_keys(
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = APIKeyService(container.session)
    return svc.list_api_keys(current_user.id)


@router.post("/keys", status_code=status.HTTP_201_CREATED)
async def create_api_key(
    req: CreateAPIKeyRequest,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = APIKeyService(container.session)
    result = svc.create_api_key(
        owner_user_id=current_user.id,
        key_name=req.key_name,
        scopes=req.scopes,
        environment=req.environment,
        rate_limit_per_minute=req.rate_limit_per_minute,
        rate_limit_per_day=req.rate_limit_per_day,
        description=req.description,
        expires_in_days=req.expires_in_days,
    )
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error"))
    return result


@router.delete("/keys/{key_id}")
async def revoke_api_key(
    key_id: int,
    reason: str = Query(""),
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = APIKeyService(container.session)
    if not svc.revoke_api_key(key_id, current_user.id, reason):
        raise HTTPException(status_code=404, detail="API key not found.")
    return {"success": True}


# ------------------------------------------------------------------
# Webhook endpoints
# ------------------------------------------------------------------

@router.get("/webhooks")
async def list_webhooks(
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = WebhookService(container.session)
    return svc.list_webhooks(current_user.id)


@router.post("/webhooks", status_code=status.HTTP_201_CREATED)
async def register_webhook(
    req: RegisterWebhookRequest,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = WebhookService(container.session)
    return svc.register_webhook(
        owner_user_id=current_user.id,
        endpoint_url=req.endpoint_url,
        events=req.events,
        description=req.description,
        timeout_seconds=req.timeout_seconds,
        retry_count=req.retry_count,
    )


@router.delete("/webhooks/{webhook_id}")
async def delete_webhook(
    webhook_id: int,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = WebhookService(container.session)
    if not svc.delete_webhook(webhook_id, current_user.id):
        raise HTTPException(status_code=404, detail="Webhook not found.")
    return {"success": True}


@router.get("/webhooks/{webhook_id}/deliveries")
async def get_webhook_deliveries(
    webhook_id: int,
    limit: int = Query(50, le=200),
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = WebhookService(container.session)
    return svc.get_delivery_history(webhook_id, current_user.id, limit=limit)


# ------------------------------------------------------------------
# Developer Portal — OpenAPI schema endpoint list
# ------------------------------------------------------------------

@router.get("/developer-portal")
async def developer_portal():
    """
    Developer portal overview — lists all public API groups with links.
    """
    return {
        "platform": "QatariProp Enterprise API",
        "version": "vnext",
        "openapi_url": "/openapi.json",
        "docs_url": "/docs",
        "redoc_url": "/redoc",
        "api_groups": [
            {
                "name": "Properties",
                "prefix": "/api/v1/properties",
                "description": "Property portfolio management",
                "scopes_required": ["properties:read", "properties:write"],
            },
            {
                "name": "Tenants",
                "prefix": "/api/v1/tenants",
                "description": "Tenant / lessee management",
                "scopes_required": ["tenants:read", "tenants:write"],
            },
            {
                "name": "Contracts / Leases",
                "prefix": "/api/v1/contracts",
                "description": "Lease contract lifecycle",
                "scopes_required": ["contracts:read", "contracts:write"],
            },
            {
                "name": "Payments",
                "prefix": "/api/v1/payments",
                "description": "Rent & payment recording",
                "scopes_required": ["payments:read", "payments:write"],
            },
            {
                "name": "Maintenance",
                "prefix": "/api/v1/maintenance",
                "description": "Maintenance request management",
                "scopes_required": ["maintenance:read", "maintenance:write"],
            },
            {
                "name": "Notifications",
                "prefix": "/enterprise/notifications",
                "description": "Unified notification center",
                "scopes_required": ["read"],
            },
            {
                "name": "Workflows",
                "prefix": "/enterprise/workflows",
                "description": "Approval workflow engine",
                "scopes_required": ["read", "write"],
            },
            {
                "name": "Analytics",
                "prefix": "/api/v1/analytics",
                "description": "Portfolio & financial analytics",
                "scopes_required": ["analytics:read"],
            },
        ],
        "webhook_events": [
            "lease.created", "lease.expiring", "lease.expired", "lease.terminated",
            "payment.received", "payment.overdue", "payment.failed",
            "maintenance.created", "maintenance.updated", "maintenance.completed",
            "workflow.approved", "workflow.rejected", "workflow.escalated",
            "user.created", "user.deactivated",
            "contract.created", "contract.renewed", "contract.terminated",
        ],
        "authentication": {
            "method": "API Key",
            "header": "X-API-Key",
            "format": "qp_live_<token>",
        },
    }
