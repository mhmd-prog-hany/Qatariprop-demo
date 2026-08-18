"""
domain/exceptions/__init__.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
All domain-specific exceptions for QatariProp.
جميع استثناءات النطاق لنظام QatariProp.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Base
# ---------------------------------------------------------------------------


class QatariPropError(Exception):
    """Base exception for all QatariProp errors."""

    def __init__(self, message: str, code: str = "UNKNOWN_ERROR") -> None:
        self.message = message
        self.code = code
        super().__init__(message)

    def __str__(self) -> str:
        return f"[{self.code}] {self.message}"


# ---------------------------------------------------------------------------
# Authentication & Authorization
# ---------------------------------------------------------------------------


class AuthenticationError(QatariPropError):
    """Raised when authentication fails."""

    def __init__(self, message: str = "Authentication failed") -> None:
        super().__init__(message, "AUTH_ERROR")


class AuthorizationError(QatariPropError):
    """Raised when user lacks permission."""

    def __init__(self, message: str = "Permission denied") -> None:
        super().__init__(message, "FORBIDDEN")


class InvalidCredentialsError(AuthenticationError):
    """Raised when credentials are invalid."""

    def __init__(self) -> None:
        super().__init__("Invalid username or password")


class SessionExpiredError(AuthenticationError):
    """Raised when session has expired."""

    def __init__(self) -> None:
        super().__init__("Session has expired. Please log in again.")


class UserNotFoundError(QatariPropError):
    """Raised when user is not found."""

    def __init__(self, identifier: str = "") -> None:
        msg = f"User not found: {identifier}" if identifier else "User not found"
        super().__init__(msg, "USER_NOT_FOUND")


class UserAlreadyExistsError(QatariPropError):
    """Raised when trying to create a duplicate user."""

    def __init__(self, username: str) -> None:
        super().__init__(f"User already exists: {username}", "USER_EXISTS")


# ---------------------------------------------------------------------------
# Entity Not Found
# ---------------------------------------------------------------------------


class EntityNotFoundError(QatariPropError):
    """Generic entity not found exception."""

    def __init__(self, entity: str, identifier: str | int) -> None:
        super().__init__(f"{entity} not found: {identifier}", "NOT_FOUND")


class PropertyNotFoundError(EntityNotFoundError):
    """Raised when a property is not found."""

    def __init__(self, identifier: str | int) -> None:
        super().__init__("Property", identifier)


class TenantNotFoundError(EntityNotFoundError):
    """Raised when a tenant is not found."""

    def __init__(self, identifier: str | int) -> None:
        super().__init__("Tenant", identifier)


class ContractNotFoundError(EntityNotFoundError):
    """Raised when a contract is not found."""

    def __init__(self, identifier: str | int) -> None:
        super().__init__("Contract", identifier)


class PaymentNotFoundError(EntityNotFoundError):
    """Raised when a payment is not found."""

    def __init__(self, identifier: str | int) -> None:
        super().__init__("Payment", identifier)


class MaintenanceRequestNotFoundError(EntityNotFoundError):
    """Raised when a maintenance request is not found."""

    def __init__(self, identifier: str | int) -> None:
        super().__init__("MaintenanceRequest", identifier)


# ---------------------------------------------------------------------------
# Business Rule Violations
# ---------------------------------------------------------------------------


class BusinessRuleViolationError(QatariPropError):
    """Base for business rule violations."""

    def __init__(self, message: str) -> None:
        super().__init__(message, "BUSINESS_RULE_VIOLATION")


class PropertyAlreadyOccupiedError(BusinessRuleViolationError):
    """Raised when trying to lease an already occupied property."""

    def __init__(self, property_id: int) -> None:
        super().__init__(f"Property {property_id} is already occupied")


class PropertyNotAvailableError(BusinessRuleViolationError):
    """Raised when property is not in available status."""

    def __init__(self, property_id: int, status: str) -> None:
        super().__init__(
            f"Property {property_id} is not available for lease (status: {status})"
        )


class ContractAlreadyActiveError(BusinessRuleViolationError):
    """Raised when trying to activate an already active contract."""

    def __init__(self, contract_id: int) -> None:
        super().__init__(f"Contract {contract_id} is already active")


class ContractNotActiveError(BusinessRuleViolationError):
    """Raised when an operation requires an active contract."""

    def __init__(self, contract_id: int) -> None:
        super().__init__(f"Contract {contract_id} is not active")


class ContractOverlapError(BusinessRuleViolationError):
    """Raised when a new contract overlaps with an existing one."""

    def __init__(self, property_id: int, start: str, end: str) -> None:
        super().__init__(
            f"Contract overlap on property {property_id} for period {start}-{end}"
        )


class TenantHasActiveContractError(BusinessRuleViolationError):
    """Raised when trying to delete a tenant with an active contract."""

    def __init__(self, tenant_id: int) -> None:
        super().__init__(
            f"Tenant {tenant_id} has an active contract and cannot be deleted"
        )


class InsufficientPaymentError(BusinessRuleViolationError):
    """Raised when payment amount is insufficient."""

    def __init__(self, required: str, provided: str) -> None:
        super().__init__(
            f"Insufficient payment: required {required}, provided {provided}"
        )


class DuplicatePaymentError(BusinessRuleViolationError):
    """Raised when a duplicate payment is detected."""

    def __init__(self, reference: str) -> None:
        super().__init__(f"Duplicate payment reference: {reference}")


class InvalidLeaseTermError(BusinessRuleViolationError):
    """Raised when lease term is invalid."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"Invalid lease term: {reason}")


class MaintenanceRequestAlreadyClosedError(BusinessRuleViolationError):
    """Raised when trying to update a closed maintenance request."""

    def __init__(self, request_id: int) -> None:
        super().__init__(f"Maintenance request {request_id} is already closed")


# ---------------------------------------------------------------------------
# Validation Errors
# ---------------------------------------------------------------------------


class ValidationError(QatariPropError):
    """Raised when input validation fails."""

    def __init__(self, field: str, message: str) -> None:
        self.field = field
        super().__init__(f"Validation error on '{field}': {message}", "VALIDATION_ERROR")


class InvalidCurrencyError(ValidationError):
    """Raised when an unsupported currency is used."""

    def __init__(self, currency: str) -> None:
        super().__init__("currency", f"Unsupported currency: {currency}")


class InvalidPhoneNumberError(ValidationError):
    """Raised when phone number format is invalid."""

    def __init__(self, phone: str) -> None:
        super().__init__("phone", f"Invalid phone number: {phone}")


class InvalidDateRangeError(ValidationError):
    """Raised when date range is invalid."""

    def __init__(self, start: str, end: str) -> None:
        super().__init__("date_range", f"Invalid date range: {start} to {end}")


# ---------------------------------------------------------------------------
# Infrastructure / System Errors
# ---------------------------------------------------------------------------


class DatabaseError(QatariPropError):
    """Raised when a database operation fails."""

    def __init__(self, message: str) -> None:
        super().__init__(message, "DATABASE_ERROR")


class NotificationError(QatariPropError):
    """Raised when a notification cannot be sent."""

    def __init__(self, channel: str, reason: str) -> None:
        super().__init__(f"Notification failed ({channel}): {reason}", "NOTIFICATION_ERROR")


class ConfigurationError(QatariPropError):
    """Raised when configuration is invalid or missing."""

    def __init__(self, key: str) -> None:
        super().__init__(f"Missing or invalid configuration: {key}", "CONFIG_ERROR")


class ReportGenerationError(QatariPropError):
    """Raised when a report cannot be generated."""

    def __init__(self, report_type: str, reason: str) -> None:
        super().__init__(
            f"Failed to generate {report_type} report: {reason}", "REPORT_ERROR"
        )


class DocumentNotFoundError(EntityNotFoundError):
    """Raised when a requested document does not exist or is inaccessible."""

    def __init__(self, message: str = "Document not found") -> None:
        super().__init__(message, "DOCUMENT_NOT_FOUND")


class DocumentStorageError(QatariPropError):
    """Raised when a file storage operation fails."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"Document storage error: {reason}", "STORAGE_ERROR")


class PDFGenerationError(QatariPropError):
    """Raised when PDF rendering fails (including timeout)."""

    def __init__(self, template: str, reason: str) -> None:
        super().__init__(
            f"PDF generation failed for '{template}': {reason}",
            "PDF_GENERATION_ERROR",
        )


class PDFTooLargeError(PDFGenerationError):
    """Raised when a generated PDF exceeds the allowed size limit."""

    def __init__(self, template: str, size_bytes: int, limit_bytes: int) -> None:
        reason = (
            f"Output size {size_bytes:,} bytes exceeds limit of {limit_bytes:,} bytes"
        )
        super().__init__(template, reason)
