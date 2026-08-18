"""
presentation/web/routers/enterprise/phases_12_15_extension.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 12-15 — Enterprise Extension Router Registration.
ADDITIVE — does NOT modify existing enterprise/__init__.py.

Import this module in web_main_enterprise.py AFTER the existing
enterprise_router is registered. It adds the new routes as a
separate, isolated router — zero coupling to existing code.

Usage in web_main_enterprise.py:
    from presentation.web.routers.enterprise.phases_12_15_extension import (
        phases_12_15_router
    )
    app.include_router(phases_12_15_router)
"""
from __future__ import annotations

import logging

from fastapi import APIRouter

from presentation.web.routers.enterprise.accounting_router import (
    router as accounting_router,
)
from presentation.web.routers.enterprise.sso_router import (
    router as sso_router,
)
from presentation.web.routers.enterprise.enterprise_health_router import (
    router as enterprise_health_router,
)

logger = logging.getLogger(__name__)

# Single aggregate router for all Phase 12-15 additions
phases_12_15_router = APIRouter(tags=["Enterprise Phases 12-15"])

phases_12_15_router.include_router(accounting_router)     # Phase 12
phases_12_15_router.include_router(sso_router)            # Phase 13
phases_12_15_router.include_router(enterprise_health_router)  # Phase 15

logger.info("[Phases 12-15] Extension router registered: accounting + SSO + health")

__all__ = ["phases_12_15_router"]
