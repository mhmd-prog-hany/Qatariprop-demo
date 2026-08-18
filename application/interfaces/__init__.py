"""application/interfaces/__init__.py"""
from .repositories import (
    IContractRepository,
    IMaintenanceRepository,
    IPaymentRepository,
    IPropertyRepository,
    ITenantRepository,
    IUserRepository,
)

__all__ = [
    "IContractRepository",
    "IMaintenanceRepository",
    "IPaymentRepository",
    "IPropertyRepository",
    "ITenantRepository",
    "IUserRepository",
]
