"""presentation/cli/commands/__init__.py"""
from .auth_commands import app as auth_app
from .contract_commands import app as contracts_app
from .dashboard_commands import (
    config_app,
    dashboard_app,
    notifications_app,
)
from .maintenance_commands import app as maintenance_app
from .payment_commands import app as payments_app
from .property_commands import app as properties_app
from .report_commands import app as reports_app
from .tenant_commands import app as tenants_app

__all__ = [
    "auth_app",
    "config_app",
    "contracts_app",
    "dashboard_app",
    "maintenance_app",
    "notifications_app",
    "payments_app",
    "properties_app",
    "reports_app",
    "tenants_app",
]
