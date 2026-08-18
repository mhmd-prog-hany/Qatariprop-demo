"""
presentation/web/app.py
~~~~~~~~~~~~~~~~~~~~~~~~
FastAPI application factory for QatariProp V3.
PostgreSQL + Multi-Tenant + Document Management + PDF Generation.

Router registry:
  /            → auth (login, register, logout)
  /dashboard   → dashboard
  /properties  → property CRUD
  /tenants     → tenant CRUD
  /maintenance → maintenance requests
  /documents   → Document Management System
  /pdf         → PDF Generation Engine
  /health      → health check
  /payments    → Payment Gateway System (HyperPay/Tap/QPay)
  /owner-portal → Dedicated Owner Portal
  /tenant-portal → Tenant Self-Service Portal

Middleware (added in web_main.py, NOT here):
  SessionMiddleware        → session cookies
  TenantContextMiddleware  → per-request tenant isolation
"""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from presentation.web.routers import auth, dashboard, maintenance, properties, tenants
from presentation.web.routers import settings as settings_router
from presentation.web.routers.audit import router as audit_router
from presentation.web.routers.documents import router as documents_router
from presentation.web.routers.health import router as health_router
from presentation.web.routers.pdf_router import router as pdf_router
from presentation.web.routers.whatsapp import router as whatsapp_router
from presentation.web.routers.payments import router as payments_router
from presentation.web.routers.owner_portal import router as owner_portal_router
from presentation.web.routers.tenant_portal import router as tenant_portal_router
from presentation.web.routers.analytics import router as analytics_router
from presentation.web.routers.expenses import router as expenses_router
from presentation.web.routers.commissions import router as commissions_router
from presentation.web.routers.contract_export import router as contract_export_router
from presentation.web.routers.importexport import router as importexport_router

# Rate-limited auth override — must be imported here so it registers FIRST
try:
    from presentation.web.routers.auth_protected import router as _auth_protected_router  # noqa: F401
except Exception:
    _auth_protected_router = None

#  Flutter Mobile/Desktop REST API (additive — /api/v1/ prefix) 
from presentation.web.routers.api_v1.auth_api import router as api_auth_router
from presentation.web.routers.api_v1.dashboard_api import router as api_dashboard_router
from presentation.web.routers.api_v1.properties_api import router as api_properties_router
from presentation.web.routers.api_v1.tenants_api import router as api_tenants_router
from presentation.web.routers.api_v1.contracts_api import router as api_contracts_router
from presentation.web.routers.api_v1.payments_api import router as api_payments_router
from presentation.web.routers.api_v1.maintenance_api import router as api_maintenance_router
from presentation.web.routers.api_v1.expenses_api import router as api_expenses_router
from presentation.web.routers.api_v1.commissions_api import router as api_commissions_router
from presentation.web.routers.api_v1.analytics_api import router as api_analytics_router
from presentation.web.routers.api_v1.tenant_portal_api import router as api_tenant_portal_router
from presentation.web.routers.api_v1.push_tokens_api import router as push_tokens_router
from presentation.web.routers.enterprise import enterprise_router  # Enterprise Premium vNext
from presentation.web.routers.ai_platform.router import router as ai_platform_router
from presentation.web.routers.valuation.router import router as valuation_router
from presentation.web.routers.maintenance_ops.router import router as maintenance_ops_router
from presentation.web.routers.visitor_management.router import router as visitor_router
from presentation.web.routers.smart_property.router import router as smart_property_router



TEMPLATES_DIR = Path(__file__).parent / "templates"
STATIC_DIR    = Path(__file__).parent / "static"


def create_app() -> FastAPI:
    """
    Create and configure the FastAPI application.

    Note: Session and TenantContext middleware are added by web_main.py
    after this factory runs, to allow the session secret to be injected
    from settings at runtime.
    """
    app = FastAPI(
        title       = "QatariProp",
        description = "نظام إدارة العقارات القطرية — PostgreSQL Multi-Tenant + DMS + Payment Gateways + Portals",
        version     = "6.0.0",
        docs_url    = "/api/docs",
        redoc_url   = "/api/redoc",
    )

    #  Static files 
    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    #  shadcn/ui SPA (الواجهة الجديدة) — مضافة، لا تستبدل الواجهة
    # القديمة (Jinja2/HTMX) القائمة على المسارات الموجودة. تُخدم على
    # /app كي لا تتعارض مع أي مسار جذري حالي.
    SHADCN_DIST_DIR = STATIC_DIR / "shadcn-dist"
    if (SHADCN_DIST_DIR / "assets").exists():
        app.mount(
            "/app/assets",
            StaticFiles(directory=str(SHADCN_DIST_DIR / "assets")),
            name="shadcn-assets",
        )

        @app.get("/app", include_in_schema=False)
        @app.get("/app/{full_path:path}", include_in_schema=False)
        async def serve_shadcn_spa(full_path: str = ""):
            """
            يخدم index.html الخاص بواجهة shadcn/ui لأي مسار تحت /app
            (React Router client-side routing)، باستثناء الملفات
            الثابتة الفعلية الموجودة في مجلد shadcn-dist مباشرة
            (مثل favicon.svg, icons.svg).
            """
            requested = SHADCN_DIST_DIR / full_path
            if full_path and requested.is_file():
                return FileResponse(str(requested))
            return FileResponse(str(SHADCN_DIST_DIR / "index.html"))

    #  Routers 
    # Health first (no auth required)
    app.include_router(health_router)

    # Rate-limited auth MUST be registered BEFORE the plain auth router
    # so FastAPI first-match routing hits the protected /login endpoint.
    import logging as _logging
    if _auth_protected_router is not None:
        app.include_router(_auth_protected_router)
        _logging.getLogger(__name__).info("[Phase3] Rate-limited auth router registered (first-match)")
    else:
        _logging.getLogger(__name__).warning("[Phase3] Auth protected router not available — rate limiting disabled")

    # Auth (public pages)
    app.include_router(auth.router)

    # Protected application routes
    app.include_router(dashboard.router)
    app.include_router(settings_router.router)
    app.include_router(properties.router)
    app.include_router(tenants.router)
    app.include_router(maintenance.router)

    # V3 additions: Document Management System + PDF Engine
    app.include_router(documents_router)
    app.include_router(pdf_router)

    # V4 Enterprise additions: Audit Log + WhatsApp Business API
    app.include_router(audit_router)
    app.include_router(whatsapp_router)

    # V5 Enterprise additions: Payment Gateways + Owner Portal + Tenant Portal
    app.include_router(payments_router)
    app.include_router(owner_portal_router)
    app.include_router(tenant_portal_router)


    # V6 Enterprise additions: Analytics, Expenses, Commissions, Import/Export
    app.include_router(analytics_router)
    app.include_router(expenses_router)
    app.include_router(commissions_router)
    app.include_router(contract_export_router)
    app.include_router(importexport_router)

    #  Flutter Mobile/Desktop REST API (/api/v1/) 
    # مضافة فقط — لا تؤثر على الـ routers الموجودة
    app.include_router(api_auth_router)
    app.include_router(api_dashboard_router)
    app.include_router(api_properties_router)
    app.include_router(api_tenants_router)
    app.include_router(api_contracts_router)
    app.include_router(api_payments_router)
    app.include_router(api_maintenance_router)
    app.include_router(api_expenses_router)
    app.include_router(api_commissions_router)
    app.include_router(api_analytics_router)
    app.include_router(api_tenant_portal_router)
    app.include_router(push_tokens_router)

    # ----------------------------------------------------------------
    # Enterprise Premium vNext — 6 feature routers (additive)
    # ----------------------------------------------------------------
    app.include_router(enterprise_router)

    #  Enterprise Premium Expansion (AI, Valuation, MaintOps, Visitor, IoT) 
    app.include_router(ai_platform_router)
    app.include_router(valuation_router)
    app.include_router(maintenance_ops_router)
    app.include_router(visitor_router)
    app.include_router(smart_property_router)

    return app


app = create_app()

# NOTE: The following imports and registrations are appended additively.
# They do not modify any existing code.

#  Phase 7: Horizontal Scaling Health Endpoints 
try:
    from presentation.web.routers.scaling_health import router as scaling_health_router
    app.include_router(scaling_health_router)
    import logging as _logging
    _logging.getLogger(__name__).info("[Phase7] Scaling health router registered at /scaling/*")
except Exception as _exc:
    import logging as _logging
    _logging.getLogger(__name__).warning("[Phase7] Scaling health router skipped: %s", _exc)

#  Phase 9: Production Health Probes (readiness/liveness) 
try:
    from fastapi import APIRouter as _APIRouter
    _ops_router = _APIRouter(prefix="/ops", tags=["Phase9-Ops"])

    @_ops_router.get("/liveness")
    async def _liveness():
        from infrastructure.ops.health_probes import liveness_probe
        return liveness_probe()

    @_ops_router.get("/readiness")
    async def _readiness():
        from infrastructure.ops.health_probes import readiness_probe
        return readiness_probe()

    @_ops_router.get("/startup")
    async def _startup():
        from infrastructure.ops.health_probes import startup_probe
        return startup_probe()

    @_ops_router.get("/backup", summary="Trigger manual backup")
    async def _trigger_backup(db: bool = True, files: bool = True):
        from infrastructure.ops.backup import DatabaseBackup, FileBackup
        results = {}
        if db:
            results["database"] = DatabaseBackup().run()
        if files:
            results["files"] = FileBackup().run()
        return results

    app.include_router(_ops_router)
    import logging as _logging
    _logging.getLogger(__name__).info("[Phase9] Ops router registered at /ops/*")
except Exception as _exc:
    import logging as _logging
    _logging.getLogger(__name__).warning("[Phase9] Ops router skipped: %s", _exc)

#  Phase 10: Billing & Subscription Platform 
try:
    from presentation.web.routers.billing.router import router as billing_router
    app.include_router(billing_router)
    import logging as _logging
    _logging.getLogger(__name__).info("[Phase10] Billing router registered at /billing/*")
except Exception as _exc:
    import logging as _logging
    _logging.getLogger(__name__).warning("[Phase10] Billing router skipped: %s", _exc)

#  Phase 11: Onboarding Platform 
try:
    from presentation.web.routers.onboarding.router import router as onboarding_router
    app.include_router(onboarding_router)
    import logging as _logging
    _logging.getLogger(__name__).info("[Phase11] Onboarding router registered at /onboarding/*")
except Exception as _exc:
    import logging as _logging
    _logging.getLogger(__name__).warning("[Phase11] Onboarding router skipped: %s", _exc)

#  Phase 12: Accounting Ecosystem API 
try:
    from fastapi import APIRouter as _APIRouter12
    _acct_router = _APIRouter12(prefix="/accounting", tags=["Phase12-Accounting"])

    @_acct_router.get("/providers", summary="Available accounting providers")
    async def _acct_providers():
        from infrastructure.accounting.connector_base import AccountingProvider
        return [p.value for p in AccountingProvider]

    @_acct_router.get("/health", summary="Accounting connectors health")
    async def _acct_health():
        from infrastructure.accounting.connector_base import (
            AccountingProvider, NullAccountingConnector
        )
        results = {}
        for provider in AccountingProvider:
            try:
                conn = NullAccountingConnector(owner_id=0, config={})
                results[provider.value] = conn.test_connection()
            except Exception as exc:
                results[provider.value] = {"connected": False, "error": str(exc)}
        return results

    @_acct_router.post("/{owner_id}/test-connection")
    async def _acct_test(owner_id: int, provider: str, config: dict | None = None):
        from infrastructure.accounting.connector_base import AccountingProvider
        from infrastructure.accounting.sync_manager import AccountingSyncManager
        if config is None:
            config = {}
        try:
            prov = AccountingProvider(provider)
        except ValueError:
            from fastapi import HTTPException
            raise HTTPException(status_code=400, detail=f"Unknown provider: {provider}")
        connector = AccountingSyncManager.get_connector(owner_id, prov, config)
        return connector.test_connection()

    app.include_router(_acct_router)
    import logging as _logging
    _logging.getLogger(__name__).info("[Phase12] Accounting router registered at /accounting/*")
except Exception as _exc:
    import logging as _logging
    _logging.getLogger(__name__).warning("[Phase12] Accounting router skipped: %s", _exc)

#  Phase 16: Enterprise CRM & Revenue Operations Platform 
# ADDITIVE — mounts /crm/* and /api/v1/crm/*
# Does not touch any existing router, model, or service.
try:
    from presentation.web.routers.crm.router import router as crm_router
    from presentation.web.routers.crm.router import api_router as crm_api_router
    app.include_router(crm_router)
    app.include_router(crm_api_router)
    import logging as _logging
    _logging.getLogger(__name__).info(
        "[Phase16] CRM & Revenue Operations router registered at /crm/* and /api/v1/crm/*"
    )
except Exception as _exc:
    import logging as _logging
    _logging.getLogger(__name__).warning("[Phase16] CRM router skipped: %s", _exc)
