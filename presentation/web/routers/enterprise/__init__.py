"""
presentation/web/routers/enterprise/__init__.py
================================================
Registers all 6 Enterprise Premium vNext feature routers.
Import `enterprise_router` and include it in the main app.
"""
from fastapi import APIRouter

from .api_platform_router import router as api_platform_router
from .company_router import router as company_router
from .notification_router import router as notification_router
from .security_router import router as security_router
from .white_label_router import router as white_label_router
from .workflow_router import router as workflow_router

# Aggregate router — include once in app.py
enterprise_router = APIRouter(prefix="/api/v1", tags=["Enterprise Premium vNext"])

enterprise_router.include_router(company_router)
enterprise_router.include_router(security_router)
enterprise_router.include_router(white_label_router)
enterprise_router.include_router(api_platform_router)
enterprise_router.include_router(notification_router)
enterprise_router.include_router(workflow_router)

__all__ = [
    "enterprise_router",
    "company_router",
    "security_router",
    "white_label_router",
    "api_platform_router",
    "notification_router",
    "workflow_router",
]
