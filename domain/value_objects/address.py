"""
domain/value_objects/address.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Address and contact information value objects.
كائنات قيمة العنوان ومعلومات الاتصال.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# ---------------------------------------------------------------------------
# Address Value Object
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Address:
    """
    Immutable address value object.

    Represents a physical location with support for Qatar-specific
    addressing format (Zone, Street, Building).

    كائن قيمة للعنوان الفيزيائي مع دعم نظام العناوين القطري.

    Examples:
        >>> addr = Address(
        ...     street="Street 40",
        ...     zone="West Bay",
        ...     city="Doha",
        ...     country="Qatar"
        ... )
    """

    street: str
    zone: str = ""
    building: str = ""
    floor: str = ""
    unit: str = ""
    city: str = "Doha"
    state: str = ""
    postal_code: str = ""
    country: str = "Qatar"

    # Arabic fields
    street_ar: str = ""
    zone_ar: str = ""
    city_ar: str = "الدوحة"
    country_ar: str = "قطر"

    def __post_init__(self) -> None:
        """Validate required fields."""
        if not self.street.strip():
            raise ValueError("Street address is required / العنوان مطلوب")
        if not self.city.strip():
            raise ValueError("City is required / المدينة مطلوبة")

    # ------------------------------------------------------------------
    # Formatting
    # ------------------------------------------------------------------

    def one_line(self, locale: str = "en") -> str:
        """Single-line address format."""
        if locale == "ar" and self.street_ar:
            parts = [
                p
                for p in [
                    self.unit,
                    self.floor,
                    self.building,
                    self.street_ar,
                    self.zone_ar or self.zone,
                    self.city_ar,
                    self.country_ar,
                ]
                if p
            ]
        else:
            parts = [
                p
                for p in [
                    self.unit,
                    self.floor,
                    self.building,
                    self.street,
                    self.zone,
                    self.city,
                    self.country,
                ]
                if p
            ]
        return ", ".join(parts)

    def multi_line(self, locale: str = "en") -> str:
        """Multi-line address format."""
        lines = []

        if locale == "ar":
            if self.unit or self.floor:
                lines.append(
                    ", ".join(p for p in [f"وحدة {self.unit}", f"طابق {self.floor}"] if p)
                )
            lines.append(self.building or "")
            lines.append(self.street_ar or self.street)
            if self.zone_ar or self.zone:
                lines.append(self.zone_ar or self.zone)
            lines.append(f"{self.city_ar}, {self.country_ar}")
        else:
            if self.unit or self.floor:
                lines.append(
                    ", ".join(
                        p for p in [f"Unit {self.unit}", f"Floor {self.floor}"] if p
                    )
                )
            if self.building:
                lines.append(self.building)
            lines.append(self.street)
            if self.zone:
                lines.append(self.zone)
            city_line = self.city
            if self.postal_code:
                city_line += f" {self.postal_code}"
            lines.append(f"{city_line}, {self.country}")

        return "\n".join(line for line in lines if line.strip())

    def __str__(self) -> str:
        return self.one_line()

    def to_dict(self) -> dict[str, str]:
        """Serialize to plain dict."""
        return {
            "street": self.street,
            "zone": self.zone,
            "building": self.building,
            "floor": self.floor,
            "unit": self.unit,
            "city": self.city,
            "state": self.state,
            "postal_code": self.postal_code,
            "country": self.country,
            "street_ar": self.street_ar,
            "zone_ar": self.zone_ar,
            "city_ar": self.city_ar,
            "country_ar": self.country_ar,
        }

    @classmethod
    def from_dict(cls, data: dict[str, str]) -> Address:
        """Deserialize from dict."""
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


# ---------------------------------------------------------------------------
# ContactInfo Value Object
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ContactInfo:
    """
    Immutable contact information value object.

    معلومات الاتصال — رقم الهاتف والبريد الإلكتروني وواتساب.

    Examples:
        >>> contact = ContactInfo(
        ...     phone="+97450001234",
        ...     email="owner@example.com",
        ...     whatsapp="+97450001234"
        ... )
    """

    phone: str
    email: str = ""
    whatsapp: str = ""
    phone_alt: str = ""
    name_ar: str = ""

    # Qatar phone regex: +974 followed by 8 digits
    _QATAR_PHONE_RE: str = r"^\+974[3-9]\d{7}$"
    _INTL_PHONE_RE: str = r"^\+[1-9]\d{7,14}$"
    _EMAIL_RE: str = r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$"

    def __post_init__(self) -> None:
        """Validate phone and email formats."""
        if not self.phone.strip():
            raise ValueError("Phone number is required / رقم الهاتف مطلوب")

        # Normalize phone
        phone = self._normalize_phone(self.phone)
        object.__setattr__(self, "phone", phone)

        if self.phone_alt:
            phone_alt = self._normalize_phone(self.phone_alt)
            object.__setattr__(self, "phone_alt", phone_alt)

        if self.whatsapp:
            whatsapp = self._normalize_phone(self.whatsapp)
            object.__setattr__(self, "whatsapp", whatsapp)

        if self.email and not re.match(self._EMAIL_RE, self.email):
            raise ValueError(f"Invalid email address: {self.email}")

    @staticmethod
    def _normalize_phone(phone: str) -> str:
        """Normalize phone to E.164 format."""
        cleaned = re.sub(r"[\s\-\(\)]", "", phone)
        # Handle local Qatar numbers (8 digits starting with 3-9)
        if re.match(r"^[3-9]\d{7}$", cleaned):
            cleaned = f"+974{cleaned}"
        return cleaned

    @property
    def whatsapp_number(self) -> str:
        """Return WhatsApp number (falls back to phone)."""
        return self.whatsapp or self.phone

    def has_email(self) -> bool:
        """Check if email is set."""
        return bool(self.email)

    def has_whatsapp(self) -> bool:
        """Check if WhatsApp number is set."""
        return bool(self.whatsapp)

    def __str__(self) -> str:
        parts = [self.phone]
        if self.email:
            parts.append(self.email)
        return " | ".join(parts)

    def to_dict(self) -> dict[str, str]:
        return {
            "phone": self.phone,
            "email": self.email,
            "whatsapp": self.whatsapp,
            "phone_alt": self.phone_alt,
        }

    @classmethod
    def from_dict(cls, data: dict[str, str]) -> ContactInfo:
        return cls(
            phone=data.get("phone", ""),
            email=data.get("email", ""),
            whatsapp=data.get("whatsapp", ""),
            phone_alt=data.get("phone_alt", ""),
        )


# ---------------------------------------------------------------------------
# Period Value Object
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Period:
    """
    A time period defined by start and end dates.
    فترة زمنية محددة بتاريخ بداية ونهاية.
    """

    from datetime import date as Date  # noqa: N812

    start_date: Date
    end_date: Date

    def __post_init__(self) -> None:
        if self.end_date < self.start_date:
            raise ValueError(
                f"End date {self.end_date} cannot be before start date {self.start_date}"
            )

    @property
    def duration_days(self) -> int:
        """Number of days in the period."""
        return (self.end_date - self.start_date).days

    @property
    def duration_months(self) -> float:
        """Approximate number of months in the period."""
        return self.duration_days / 30.44

    @property
    def duration_years(self) -> float:
        """Approximate number of years in the period."""
        return self.duration_days / 365.25

    def contains(self, date: Date) -> bool:
        """Check if a date falls within this period."""
        return self.start_date <= date <= self.end_date

    def overlaps(self, other: Period) -> bool:
        """Check if this period overlaps with another."""
        return self.start_date <= other.end_date and other.start_date <= self.end_date

    def __str__(self) -> str:
        return f"{self.start_date} → {self.end_date} ({self.duration_days} days)"
