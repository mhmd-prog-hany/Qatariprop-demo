"""
application/dto/__init__.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Pydantic v2 Data Transfer Objects for QatariProp.
All input validation and serialization goes through these DTOs.

كائنات نقل البيانات (DTOs) باستخدام Pydantic v2 لجميع الكيانات.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from domain.models.enums import (
    ContractStatus,
    FurnishingStatus,
    MaintenanceCategory,
    MaintenancePriority,
    MaintenanceStatus,
    PaymentFrequency,
    PaymentMethod,
    PaymentStatus,
    PaymentType,
    PropertyStatus,
    PropertyType,
    TerminationReason,
    UserRole,
)

# ---------------------------------------------------------------------------
# Base
# ---------------------------------------------------------------------------


class BaseDTO(BaseModel):
    """Base DTO with shared configuration."""
    model_config = ConfigDict(
        from_attributes=True,
        str_strip_whitespace=True,
        validate_assignment=True,
    )


# ---------------------------------------------------------------------------
# Auth / User DTOs
# ---------------------------------------------------------------------------


class UserRegisterDTO(BaseDTO):
    """DTO for new user registration."""
    username: str = Field(..., min_length=3, max_length=50)
    email: EmailStr
    password: str = Field(..., min_length=8)
    full_name: str = Field(..., min_length=2, max_length=100)
    full_name_ar: str = Field(default="", max_length=100)
    role: UserRole = UserRole.TENANT
    phone: str = Field(..., min_length=8, max_length=20)
    preferred_language: str = Field(default="ar", pattern="^(ar|en)$")

    @field_validator("username")
    @classmethod
    def username_alphanumeric(cls, v: str) -> str:
        import re
        if not re.match(r"^[a-zA-Z0-9_.-]+$", v):
            raise ValueError("Username may only contain letters, digits, underscores, dots, hyphens")
        return v.lower()


class UserLoginDTO(BaseDTO):
    """DTO for login credentials."""
    username: str
    password: str


class UserUpdateDTO(BaseDTO):
    """DTO for updating user profile."""
    full_name: str | None = Field(None, min_length=2, max_length=100)
    full_name_ar: str | None = Field(None, max_length=100)
    email: EmailStr | None = None
    phone: str | None = None
    preferred_language: str | None = Field(None, pattern="^(ar|en)$")
    profile_photo: str | None = None


class ChangePasswordDTO(BaseDTO):
    """DTO for password change."""
    current_password: str
    new_password: str = Field(..., min_length=8)
    confirm_password: str

    @model_validator(mode="after")
    def passwords_match(self) -> ChangePasswordDTO:
        if self.new_password != self.confirm_password:
            raise ValueError("New passwords do not match")
        return self


class UserResponseDTO(BaseDTO):
    """DTO for returning user data (no sensitive fields)."""
    id: int
    username: str
    email: str
    full_name: str
    full_name_ar: str
    role: UserRole
    phone: str
    preferred_language: str
    created_at: datetime


# ---------------------------------------------------------------------------
# Property DTOs
# ---------------------------------------------------------------------------


class PropertyCreateDTO(BaseDTO):
    """DTO for creating a new property."""
    name: str = Field(..., min_length=2, max_length=200)
    name_ar: str = Field(default="", max_length=200)
    property_type: PropertyType
    owner_id: int
    monthly_rent: Decimal = Field(..., gt=0)
    security_deposit: Decimal = Field(..., ge=0)
    currency: str = Field(default="QAR", min_length=3, max_length=3)

    # Address
    street: str = Field(..., min_length=2)
    zone: str = ""
    building: str = ""
    floor: str = ""
    unit: str = ""
    city: str = "Doha"
    country: str = "Qatar"
    street_ar: str = ""
    zone_ar: str = ""

    # Physical
    bedrooms: int = Field(default=0, ge=0, le=20)
    bathrooms: int = Field(default=0, ge=0, le=20)
    area_sqm: Decimal = Field(default=Decimal("0"), ge=0)
    floor_number: int | None = None
    total_floors: int | None = None
    year_built: int | None = Field(None, ge=1900, le=2100)
    parking_spaces: int = Field(default=0, ge=0)

    furnishing_status: FurnishingStatus = FurnishingStatus.UNFURNISHED

    has_pool: bool = False
    has_gym: bool = False
    has_elevator: bool = False
    has_balcony: bool = False
    has_garden: bool = False
    pets_allowed: bool = False

    description: str = ""
    description_ar: str = ""
    notes: str = ""


class PropertyUpdateDTO(BaseDTO):
    """DTO for updating an existing property."""
    name: str | None = Field(None, min_length=2, max_length=200)
    name_ar: str | None = None
    monthly_rent: Decimal | None = Field(None, gt=0)
    security_deposit: Decimal | None = Field(None, ge=0)
    status: PropertyStatus | None = None
    bedrooms: int | None = Field(None, ge=0, le=20)
    bathrooms: int | None = Field(None, ge=0, le=20)
    area_sqm: Decimal | None = Field(None, ge=0)
    furnishing_status: FurnishingStatus | None = None
    has_pool: bool | None = None
    has_gym: bool | None = None
    has_elevator: bool | None = None
    has_balcony: bool | None = None
    has_garden: bool | None = None
    pets_allowed: bool | None = None
    description: str | None = None
    description_ar: str | None = None
    notes: str | None = None


class PropertyResponseDTO(BaseDTO):
    """DTO for returning property data."""
    id: int
    reference_code: str
    name: str
    name_ar: str
    property_type: PropertyType
    status: PropertyStatus
    monthly_rent_amount: Decimal
    monthly_rent_currency: str
    security_deposit_amount: Decimal
    bedrooms: int
    bathrooms: int
    area_sqm: Decimal
    furnishing_status: FurnishingStatus
    city: str
    zone: str
    owner_id: int
    created_at: datetime


# ---------------------------------------------------------------------------
# Tenant DTOs
# ---------------------------------------------------------------------------


class TenantCreateDTO(BaseDTO):
    """DTO for creating a new tenant."""
    first_name: str = Field(..., min_length=1, max_length=100)
    last_name: str = Field(..., min_length=1, max_length=100)
    first_name_ar: str = Field(default="", max_length=100)
    last_name_ar: str = Field(default="", max_length=100)
    national_id: str = Field(..., min_length=5, max_length=20)
    phone: str = Field(..., min_length=8, max_length=20)
    email: str = Field(default="", max_length=200)
    whatsapp: str = Field(default="", max_length=20)
    nationality: str = Field(default="QA", min_length=2, max_length=3)
    date_of_birth: date | None = None
    gender: str = Field(default="", pattern="^(M|F|O|)$")
    occupation: str = ""
    employer_name: str = ""
    is_corporate: bool = False
    company_name: str = ""
    company_name_ar: str = ""
    commercial_registration: str = ""
    notes: str = ""


class TenantUpdateDTO(BaseDTO):
    """DTO for updating a tenant."""
    first_name: str | None = None
    last_name: str | None = None
    first_name_ar: str | None = None
    last_name_ar: str | None = None
    phone: str | None = None
    email: str | None = None
    whatsapp: str | None = None
    nationality: str | None = None
    date_of_birth: date | None = None
    gender: str | None = Field(None, pattern="^(M|F|O|)$")
    occupation: str | None = None
    employer_name: str | None = None
    notes: str | None = None


class TenantResponseDTO(BaseDTO):
    """DTO for returning tenant data."""
    id: int
    reference_code: str
    first_name: str
    last_name: str
    first_name_ar: str
    last_name_ar: str
    national_id: str
    phone: str
    email: str
    nationality: str
    is_corporate: bool
    company_name: str
    is_blacklisted: bool
    created_at: datetime


# ---------------------------------------------------------------------------
# Contract DTOs
# ---------------------------------------------------------------------------


class ContractCreateDTO(BaseDTO):
    """DTO for creating a new rental contract."""
    property_id: int
    tenant_id: int
    owner_id: int
    start_date: date
    end_date: date
    monthly_rent: Decimal = Field(..., gt=0)
    security_deposit: Decimal = Field(..., ge=0)
    currency: str = Field(default="QAR", min_length=3, max_length=3)
    payment_frequency: PaymentFrequency = PaymentFrequency.MONTHLY
    grace_period_days: int = Field(default=5, ge=0, le=30)
    late_fee_percentage: Decimal = Field(default=Decimal("5.0"), ge=0, le=50)
    auto_renew: bool = False
    renewal_notice_days: int = Field(default=30, ge=0, le=180)
    notes: str = ""

    @model_validator(mode="after")
    def validate_dates(self) -> ContractCreateDTO:
        if self.end_date <= self.start_date:
            raise ValueError("End date must be after start date")
        return self


class ContractRenewDTO(BaseDTO):
    """DTO for renewing a contract."""
    new_start_date: date
    new_end_date: date
    new_monthly_rent: Decimal | None = Field(None, gt=0)
    new_security_deposit: Decimal | None = Field(None, ge=0)
    notes: str = ""


class ContractTerminateDTO(BaseDTO):
    """DTO for terminating a contract."""
    reason: TerminationReason
    notes: str = ""
    effective_date: date | None = None


class ContractResponseDTO(BaseDTO):
    """DTO for returning contract data."""
    id: int
    contract_number: str
    property_id: int
    tenant_id: int
    owner_id: int
    status: ContractStatus
    start_date: date
    end_date: date
    monthly_rent_amount: Decimal
    monthly_rent_currency: str
    security_deposit_amount: Decimal
    payment_frequency: PaymentFrequency
    days_remaining: int
    is_fully_signed: bool
    created_at: datetime


# ---------------------------------------------------------------------------
# Payment DTOs
# ---------------------------------------------------------------------------


class PaymentCreateDTO(BaseDTO):
    """DTO for creating a payment record."""
    contract_id: int
    tenant_id: int
    property_id: int
    payment_type: PaymentType
    amount: Decimal = Field(..., gt=0)
    currency: str = Field(default="QAR", min_length=3, max_length=3)
    due_date: date
    period_start: date | None = None
    period_end: date | None = None
    notes: str = ""


class PaymentRecordDTO(BaseDTO):
    """DTO for recording an actual payment."""
    amount: Decimal = Field(..., gt=0)
    payment_method: PaymentMethod
    payment_date: date | None = None
    transaction_reference: str = ""
    notes: str = ""


class PaymentResponseDTO(BaseDTO):
    """DTO for returning payment data."""
    id: int
    reference_number: str
    contract_id: int
    tenant_id: int
    property_id: int
    payment_type: PaymentType
    status: PaymentStatus
    amount_due_amount: Decimal
    amount_due_currency: str
    amount_paid_amount: Decimal
    amount_outstanding_amount: Decimal
    late_fee_amount: Decimal
    due_date: date
    payment_date: date | None
    days_overdue: int
    created_at: datetime


# ---------------------------------------------------------------------------
# Maintenance DTOs
# ---------------------------------------------------------------------------


class MaintenanceCreateDTO(BaseDTO):
    """DTO for creating a maintenance request."""
    property_id: int
    category: MaintenanceCategory
    priority: MaintenancePriority
    title: str = Field(..., min_length=5, max_length=200)
    title_ar: str = ""
    description: str = ""
    description_ar: str = ""
    location_in_unit: str = ""
    preferred_schedule: str = ""
    tenant_id: int | None = None
    contract_id: int | None = None
    estimated_cost: Decimal | None = Field(None, ge=0)
    currency: str = "QAR"
    is_billable_to_tenant: bool = False


class MaintenanceUpdateDTO(BaseDTO):
    """DTO for updating maintenance request status."""
    status: MaintenanceStatus
    message: str = ""
    message_ar: str = ""
    estimated_cost: Decimal | None = None
    actual_cost: Decimal | None = None
    scheduled_date: date | None = None


class MaintenanceAssignDTO(BaseDTO):
    """DTO for assigning maintenance to a technician."""
    assigned_to_user_id: int
    assigned_to_name: str
    scheduled_date: date | None = None


class MaintenanceResponseDTO(BaseDTO):
    """DTO for returning maintenance request data."""
    id: int
    reference_number: str
    property_id: int
    tenant_id: int | None
    category: MaintenanceCategory
    priority: MaintenancePriority
    status: MaintenanceStatus
    title: str
    title_ar: str
    assigned_to_name: str
    days_open: int
    estimated_cost_amount: Decimal | None
    actual_cost_amount: Decimal | None
    created_at: datetime
    completed_date: date | None


# ---------------------------------------------------------------------------
# Report DTOs
# ---------------------------------------------------------------------------


class DateRangeDTO(BaseDTO):
    """Date range filter DTO."""
    date_from: date
    date_to: date

    @model_validator(mode="after")
    def validate_range(self) -> DateRangeDTO:
        if self.date_to < self.date_from:
            raise ValueError("date_to must be >= date_from")
        return self


class FinancialSummaryDTO(BaseDTO):
    """Summary of financial metrics for a period."""
    period_label: str
    total_income: Decimal
    total_expenses: Decimal
    net_income: Decimal
    currency: str
    total_properties: int
    occupied_properties: int
    occupancy_rate: Decimal
    total_rent_collected: Decimal
    total_overdue: Decimal
    total_outstanding: Decimal


__all__ = [
    "ChangePasswordDTO",
    "ContractCreateDTO",
    "ContractRenewDTO",
    "ContractResponseDTO",
    "ContractTerminateDTO",
    "DateRangeDTO",
    "FinancialSummaryDTO",
    "MaintenanceAssignDTO",
    "MaintenanceCreateDTO",
    "MaintenanceResponseDTO",
    "MaintenanceUpdateDTO",
    "PaymentCreateDTO",
    "PaymentRecordDTO",
    "PaymentResponseDTO",
    "PropertyCreateDTO",
    "PropertyResponseDTO",
    "PropertyUpdateDTO",
    "TenantCreateDTO",
    "TenantResponseDTO",
    "TenantUpdateDTO",
    "UserLoginDTO",
    "UserRegisterDTO",
    "UserResponseDTO",
    "UserUpdateDTO",
]
