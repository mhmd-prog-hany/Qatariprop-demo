"""
domain/models/property.py
~~~~~~~~~~~~~~~~~~~~~~~~~~
Property domain entity — the core asset in the system.
نموذج العقار — الأصل الأساسي في النظام.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal

from domain.models.enums import FurnishingStatus, PropertyStatus, PropertyType
from domain.value_objects.address import Address
from domain.value_objects.money import Money


@dataclass
class PropertyAmenity:
    """A single amenity attached to a property."""
    name: str
    name_ar: str = ""
    available: bool = True


@dataclass
class PropertyMedia:
    """A media file (photo/document) attached to a property."""
    file_path: str
    media_type: str = "photo"        # photo | floor_plan | document
    caption: str = ""
    is_primary: bool = False
    uploaded_at: datetime = field(default_factory=lambda: datetime.now(UTC).replace(tzinfo=None))


@dataclass
class Property:
    """
    Property domain entity.

    Represents a real estate asset managed by an owner.
    Contains all physical, financial, and status information.

    نموذج العقار. يمثل أصل عقاري يديره مالك.
    يحتوي على جميع المعلومات المادية والمالية وحالة العقار.

    Attributes:
        id: Auto-assigned database ID.
        owner_id: FK to the User (owner).
        reference_code: Human-readable code (e.g. "PROP-2024-0001").
        name: Property name in English.
        name_ar: Property name in Arabic.
        property_type: Apartment, Villa, Office, etc.
        status: Available, Occupied, Maintenance, etc.
        address: Physical address value object.
        bedrooms: Number of bedrooms (0 for studios/offices).
        bathrooms: Number of bathrooms.
        area_sqm: Area in square meters.
        floor_number: Floor number (for apartments).
        total_floors: Total floors in building.
        year_built: Year of construction.
        furnishing_status: Unfurnished / Semi / Fully.
        monthly_rent: Asking monthly rent.
        security_deposit: Required deposit amount.
        amenities: List of property amenities.
        media: Attached photos and documents.
        notes: Free-text notes.
        created_at: Record creation timestamp.
        updated_at: Last update timestamp.
    """

    id: int | None
    owner_id: int
    reference_code: str
    name: str
    name_ar: str
    property_type: PropertyType
    status: PropertyStatus
    address: Address
    monthly_rent: Money
    security_deposit: Money

    # Physical attributes
    bedrooms: int = 0
    bathrooms: int = 0
    area_sqm: Decimal = Decimal("0")
    floor_number: int | None = None
    total_floors: int | None = None
    year_built: int | None = None
    parking_spaces: int = 0

    # Condition
    furnishing_status: FurnishingStatus = FurnishingStatus.UNFURNISHED

    # Features
    has_pool: bool = False
    has_gym: bool = False
    has_elevator: bool = False
    has_balcony: bool = False
    has_garden: bool = False
    pets_allowed: bool = False

    # Rich content
    description: str = ""
    description_ar: str = ""
    amenities: list[PropertyAmenity] = field(default_factory=list)
    media: list[PropertyMedia] = field(default_factory=list)
    notes: str = ""

    created_at: datetime = field(default_factory=lambda: datetime.now(UTC).replace(tzinfo=None))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC).replace(tzinfo=None))

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("Property name is required")
        if self.bedrooms < 0:
            raise ValueError("Bedrooms cannot be negative")
        if self.bathrooms < 0:
            raise ValueError("Bathrooms cannot be negative")
        if self.area_sqm < Decimal("0"):
            raise ValueError("Area cannot be negative")
        if self.monthly_rent.amount < Decimal("0"):
            raise ValueError("Monthly rent cannot be negative")
        if self.security_deposit.amount < Decimal("0"):
            raise ValueError("Security deposit cannot be negative")

    # ------------------------------------------------------------------
    # Display helpers
    # ------------------------------------------------------------------

    def display_name(self, locale: str = "en") -> str:
        """Return name in the requested locale."""
        if locale == "ar" and self.name_ar:
            return self.name_ar
        return self.name

    @property
    def primary_photo(self) -> PropertyMedia | None:
        """Return the primary photo, or first available."""
        primaries = [m for m in self.media if m.is_primary and m.media_type == "photo"]
        if primaries:
            return primaries[0]
        photos = [m for m in self.media if m.media_type == "photo"]
        return photos[0] if photos else None

    @property
    def bedroom_label(self) -> str:
        """Human-readable bedroom description."""
        if self.bedrooms == 0:
            return "Studio"
        return f"{self.bedrooms} BR"

    @property
    def size_label(self) -> str:
        """Human-readable size."""
        return f"{self.area_sqm:,.0f} m²"

    # ------------------------------------------------------------------
    # Financial
    # ------------------------------------------------------------------

    @property
    def annual_rent(self) -> Money:
        """Expected annual rent income."""
        return self.monthly_rent * 12

    def calculate_deposit_months(self) -> Decimal:
        """How many months' rent does the deposit represent?"""
        if self.monthly_rent.is_zero():
            return Decimal("0")
        return self.security_deposit.amount / self.monthly_rent.amount

    # ------------------------------------------------------------------
    # Status transitions
    # ------------------------------------------------------------------

    def mark_occupied(self) -> None:
        """Mark property as occupied (leased)."""
        self.status = PropertyStatus.OCCUPIED
        self.updated_at = datetime.now(UTC).replace(tzinfo=None)

    def mark_available(self) -> None:
        """Mark property as available."""
        self.status = PropertyStatus.AVAILABLE
        self.updated_at = datetime.now(UTC).replace(tzinfo=None)

    def mark_under_maintenance(self) -> None:
        """Mark property as under maintenance."""
        self.status = PropertyStatus.MAINTENANCE
        self.updated_at = datetime.now(UTC).replace(tzinfo=None)

    def mark_reserved(self) -> None:
        """Mark property as reserved."""
        self.status = PropertyStatus.RESERVED
        self.updated_at = datetime.now(UTC).replace(tzinfo=None)

    def is_leasable(self) -> bool:
        """Check if property can be leased right now."""
        return self.status in (PropertyStatus.AVAILABLE, PropertyStatus.RESERVED)

    # ------------------------------------------------------------------
    # Amenities management
    # ------------------------------------------------------------------

    def add_amenity(self, name: str, name_ar: str = "") -> None:
        """Add an amenity to the property."""
        existing = [a for a in self.amenities if a.name.lower() == name.lower()]
        if not existing:
            self.amenities.append(PropertyAmenity(name=name, name_ar=name_ar))
            self.updated_at = datetime.now(UTC).replace(tzinfo=None)

    def add_media(self, file_path: str, media_type: str = "photo",
                  caption: str = "", is_primary: bool = False) -> None:
        """Attach media to the property."""
        if is_primary:
            # Demote existing primary
            for m in self.media:
                if m.is_primary and m.media_type == media_type:
                    m.is_primary = False
        self.media.append(
            PropertyMedia(
                file_path=file_path,
                media_type=media_type,
                caption=caption,
                is_primary=is_primary,
            )
        )
        self.updated_at = datetime.now(UTC).replace(tzinfo=None)

    def __repr__(self) -> str:
        return (
            f"Property(id={self.id}, ref={self.reference_code!r}, "
            f"type={self.property_type.value}, status={self.status.value})"
        )
