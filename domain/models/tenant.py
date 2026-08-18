"""
domain/models/tenant.py
~~~~~~~~~~~~~~~~~~~~~~~~
Tenant domain entity.
نموذج المستأجر.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime

from domain.value_objects.address import ContactInfo


@dataclass
class EmergencyContact:
    """Emergency contact information for a tenant."""
    name: str
    relationship: str
    phone: str
    name_ar: str = ""
    relationship_ar: str = ""


@dataclass
class Tenant:
    """
    Tenant domain entity.

    Represents a person or company that rents a property.
    Contains identity, contact, and KYC (Know Your Customer) information.

    نموذج المستأجر. يمثل شخصاً أو شركة تستأجر عقاراً.
    يحتوي على معلومات الهوية والاتصال والتحقق من الهوية.

    Attributes:
        id: Auto-assigned database ID.
        user_id: Optional FK to User (if tenant has system login).
        reference_code: Human-readable code (e.g. "TEN-2024-0001").
        first_name / last_name: English name.
        first_name_ar / last_name_ar: Arabic name.
        national_id: National ID or QID number.
        nationality: ISO country code (e.g. "QA", "EG").
        date_of_birth: Tenant's date of birth.
        gender: M / F / O.
        occupation: Job title or company.
        employer_name: Name of employer/company.
        contact: ContactInfo value object.
        emergency_contact: Emergency contact person.
        is_corporate: Whether this is a corporate tenant.
        company_name: For corporate tenants.
        commercial_registration: Commercial registration number.
        id_document_path: Path to uploaded ID document.
        profile_photo: Path to profile photo.
        notes: Free-text notes.
        is_blacklisted: Whether tenant is blacklisted.
        blacklist_reason: Reason for blacklisting if applicable.
        created_at / updated_at: Timestamps.
    """

    id: int | None
    reference_code: str
    first_name: str
    last_name: str
    first_name_ar: str
    last_name_ar: str
    national_id: str
    contact: ContactInfo

    user_id: int | None = None
    owner_id: int | None = None
    nationality: str = "QA"
    date_of_birth: date | None = None
    gender: str = ""  # M / F / O
    occupation: str = ""
    employer_name: str = ""

    # Corporate tenant
    is_corporate: bool = False
    company_name: str = ""
    company_name_ar: str = ""
    commercial_registration: str = ""

    # Documents
    id_document_path: str = ""
    id_expiry_date: date | None = None
    profile_photo: str = ""

    emergency_contact: EmergencyContact | None = None
    notes: str = ""

    # Status
    is_blacklisted: bool = False
    blacklist_reason: str = ""
    blacklisted_at: datetime | None = None
    is_active: bool = True

    created_at: datetime = field(default_factory=lambda: datetime.now(UTC).replace(tzinfo=None))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC).replace(tzinfo=None))

    def __post_init__(self) -> None:
        if not self.first_name.strip():
            raise ValueError("First name is required")
        if not self.last_name.strip():
            raise ValueError("Last name is required")
        if not self.national_id.strip():
            raise ValueError("National ID is required")

    # ------------------------------------------------------------------
    # Display helpers
    # ------------------------------------------------------------------

    @property
    def full_name(self) -> str:
        """Full name in English."""
        return f"{self.first_name} {self.last_name}"

    @property
    def full_name_ar(self) -> str:
        """Full name in Arabic."""
        if self.first_name_ar and self.last_name_ar:
            return f"{self.first_name_ar} {self.last_name_ar}"
        return self.full_name

    def display_name(self, locale: str = "en") -> str:
        """Return name in the requested locale."""
        if locale == "ar":
            name = self.full_name_ar
            if self.is_corporate and self.company_name_ar:
                return self.company_name_ar
            return name
        if self.is_corporate and self.company_name:
            return self.company_name
        return self.full_name

    @property
    def display_title(self) -> str:
        """Corporate or individual label."""
        return self.company_name if self.is_corporate else self.full_name

    # ------------------------------------------------------------------
    # Computed properties
    # ------------------------------------------------------------------

    @property
    def age(self) -> int | None:
        """Current age in years."""
        if not self.date_of_birth:
            return None
        today = date.today()
        return (
            today.year
            - self.date_of_birth.year
            - (
                (today.month, today.day)
                < (self.date_of_birth.month, self.date_of_birth.day)
            )
        )

    @property
    def id_is_expired(self) -> bool:
        """Check if ID document is expired."""
        if not self.id_expiry_date:
            return False
        return self.id_expiry_date < date.today()

    def id_expires_soon(self, days: int = 30) -> bool:
        """Check if ID expires within `days` days."""
        if not self.id_expiry_date:
            return False
        delta = self.id_expiry_date - date.today()
        return 0 <= delta.days <= days

    # ------------------------------------------------------------------
    # State transitions
    # ------------------------------------------------------------------

    def blacklist(self, reason: str) -> None:
        """Blacklist this tenant."""
        self.is_blacklisted = True
        self.blacklist_reason = reason
        self.blacklisted_at = datetime.now(UTC).replace(tzinfo=None)
        self.updated_at = datetime.now(UTC).replace(tzinfo=None)

    def unblacklist(self) -> None:
        """Remove from blacklist."""
        self.is_blacklisted = False
        self.blacklist_reason = ""
        self.blacklisted_at = None
        self.updated_at = datetime.now(UTC).replace(tzinfo=None)

    def __repr__(self) -> str:
        return (
            f"Tenant(id={self.id}, ref={self.reference_code!r}, "
            f"name={self.full_name!r}, national_id={self.national_id!r})"
        )
