"""
domain/models/enums.py
~~~~~~~~~~~~~~~~~~~~~~~
All domain-level enumerations for QatariProp.
جميع تعدادات النطاق لنظام QatariProp.
"""

from __future__ import annotations

from enum import StrEnum

# ---------------------------------------------------------------------------
# User & Auth
# ---------------------------------------------------------------------------


class UserRole(StrEnum):
    """User roles for RBAC."""
    ADMIN = "admin"
    OWNER = "owner"
    TENANT = "tenant"
    STAFF = "staff"

    @property
    def label_en(self) -> str:
        return {"admin": "Administrator", "owner": "Property Owner",
                "tenant": "Tenant", "staff": "Staff"}[self.value]

    @property
    def label_ar(self) -> str:
        return {"admin": "مدير النظام", "owner": "مالك العقار",
                "tenant": "مستأجر", "staff": "موظف"}[self.value]


class UserStatus(StrEnum):
    """User account status."""
    ACTIVE = "active"
    INACTIVE = "inactive"
    SUSPENDED = "suspended"
    PENDING_VERIFICATION = "pending_verification"


# ---------------------------------------------------------------------------
# Property
# ---------------------------------------------------------------------------


class PropertyType(StrEnum):
    """Types of real estate properties."""
    APARTMENT = "apartment"
    VILLA = "villa"
    TOWNHOUSE = "townhouse"
    OFFICE = "office"
    RETAIL = "retail"
    WAREHOUSE = "warehouse"
    LAND = "land"
    BUILDING = "building"
    STUDIO = "studio"
    PENTHOUSE = "penthouse"

    @property
    def label_en(self) -> str:
        labels = {
            "apartment": "Apartment", "villa": "Villa", "townhouse": "Townhouse",
            "office": "Office", "retail": "Retail", "warehouse": "Warehouse",
            "land": "Land", "building": "Building", "studio": "Studio",
            "penthouse": "Penthouse",
        }
        return labels[self.value]

    @property
    def label_ar(self) -> str:
        labels = {
            "apartment": "شقة", "villa": "فيلا", "townhouse": "تاون هاوس",
            "office": "مكتب", "retail": "تجاري", "warehouse": "مستودع",
            "land": "أرض", "building": "مبنى", "studio": "استوديو",
            "penthouse": "بنتهاوس",
        }
        return labels[self.value]


class PropertyStatus(StrEnum):
    """Current status of a property."""
    AVAILABLE = "available"
    OCCUPIED = "occupied"
    MAINTENANCE = "maintenance"
    RESERVED = "reserved"
    INACTIVE = "inactive"
    FOR_SALE = "for_sale"

    @property
    def label_en(self) -> str:
        labels = {
            "available": "Available", "occupied": "Occupied",
            "maintenance": "Under Maintenance", "reserved": "Reserved",
            "inactive": "Inactive", "for_sale": "For Sale",
        }
        return labels[self.value]

    @property
    def label_ar(self) -> str:
        labels = {
            "available": "متاح", "occupied": "مشغول",
            "maintenance": "تحت الصيانة", "reserved": "محجوز",
            "inactive": "غير نشط", "for_sale": "للبيع",
        }
        return labels[self.value]

    @property
    def color(self) -> str:
        """Rich color for terminal display."""
        return {
            "available": "green", "occupied": "blue",
            "maintenance": "yellow", "reserved": "cyan",
            "inactive": "dim", "for_sale": "magenta",
        }[self.value]


class FurnishingStatus(StrEnum):
    """Furnishing level of a property."""
    UNFURNISHED = "unfurnished"
    SEMI_FURNISHED = "semi_furnished"
    FULLY_FURNISHED = "fully_furnished"

    @property
    def label_en(self) -> str:
        return {"unfurnished": "Unfurnished", "semi_furnished": "Semi-Furnished",
                "fully_furnished": "Fully Furnished"}[self.value]

    @property
    def label_ar(self) -> str:
        return {"unfurnished": "غير مفروش", "semi_furnished": "مفروش جزئياً",
                "fully_furnished": "مفروش بالكامل"}[self.value]


# ---------------------------------------------------------------------------
# Contract / Lease
# ---------------------------------------------------------------------------


class ContractStatus(StrEnum):
    """Status of a rental contract."""
    DRAFT = "draft"
    PENDING_SIGNATURE = "pending_signature"
    ACTIVE = "active"
    EXPIRED = "expired"
    TERMINATED = "terminated"
    RENEWED = "renewed"
    SUSPENDED = "suspended"

    @property
    def label_en(self) -> str:
        labels = {
            "draft": "Draft", "pending_signature": "Pending Signature",
            "active": "Active", "expired": "Expired",
            "terminated": "Terminated", "renewed": "Renewed",
            "suspended": "Suspended",
        }
        return labels[self.value]

    @property
    def label_ar(self) -> str:
        labels = {
            "draft": "مسودة", "pending_signature": "بانتظار التوقيع",
            "active": "نشط", "expired": "منتهي",
            "terminated": "مُنهى", "renewed": "مجدد",
            "suspended": "موقوف",
        }
        return labels[self.value]

    @property
    def color(self) -> str:
        return {
            "draft": "dim", "pending_signature": "yellow",
            "active": "green", "expired": "red",
            "terminated": "red", "renewed": "blue",
            "suspended": "orange1",
        }[self.value]


class PaymentFrequency(StrEnum):
    """How often rent is paid."""
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    SEMI_ANNUALLY = "semi_annually"
    ANNUALLY = "annually"
    CUSTOM = "custom"

    @property
    def label_en(self) -> str:
        return {"monthly": "Monthly", "quarterly": "Quarterly",
                "semi_annually": "Semi-Annually", "annually": "Annually",
                "custom": "Custom"}[self.value]

    @property
    def label_ar(self) -> str:
        return {"monthly": "شهري", "quarterly": "ربع سنوي",
                "semi_annually": "نصف سنوي", "annually": "سنوي",
                "custom": "مخصص"}[self.value]

    @property
    def months_interval(self) -> int:
        return {"monthly": 1, "quarterly": 3, "semi_annually": 6,
                "annually": 12, "custom": 1}[self.value]


class TerminationReason(StrEnum):
    """Reason for contract termination."""
    MUTUAL_AGREEMENT = "mutual_agreement"
    TENANT_REQUEST = "tenant_request"
    OWNER_REQUEST = "owner_request"
    NON_PAYMENT = "non_payment"
    PROPERTY_DAMAGE = "property_damage"
    LEASE_VIOLATION = "lease_violation"
    PROPERTY_SALE = "property_sale"
    OTHER = "other"

    @property
    def label_en(self) -> str:
        labels = {
            "mutual_agreement": "Mutual Agreement",
            "tenant_request": "Tenant Request",
            "owner_request": "Owner Request",
            "non_payment": "Non-Payment",
            "property_damage": "Property Damage",
            "lease_violation": "Lease Violation",
            "property_sale": "Property Sale",
            "other": "Other",
        }
        return labels[self.value]

    @property
    def label_ar(self) -> str:
        labels = {
            "mutual_agreement": "اتفاق متبادل",
            "tenant_request": "طلب المستأجر",
            "owner_request": "طلب المالك",
            "non_payment": "عدم الدفع",
            "property_damage": "تلف العقار",
            "lease_violation": "مخالفة العقد",
            "property_sale": "بيع العقار",
            "other": "أخرى",
        }
        return labels[self.value]


# ---------------------------------------------------------------------------
# Payments
# ---------------------------------------------------------------------------


class PaymentStatus(StrEnum):
    """Status of a payment record."""
    PENDING = "pending"
    PARTIAL = "partial"
    PAID = "paid"
    OVERDUE = "overdue"
    WAIVED = "waived"
    REFUNDED = "refunded"
    CANCELLED = "cancelled"

    @property
    def label_en(self) -> str:
        return {"pending": "Pending", "partial": "Partial", "paid": "Paid",
                "overdue": "Overdue", "waived": "Waived",
                "refunded": "Refunded", "cancelled": "Cancelled"}[self.value]

    @property
    def label_ar(self) -> str:
        return {"pending": "معلق", "partial": "جزئي", "paid": "مدفوع",
                "overdue": "متأخر", "waived": "معفو",
                "refunded": "مسترد", "cancelled": "ملغي"}[self.value]

    @property
    def color(self) -> str:
        return {"pending": "yellow", "partial": "cyan", "paid": "green",
                "overdue": "red", "waived": "dim",
                "refunded": "magenta", "cancelled": "dim"}[self.value]


class PaymentType(StrEnum):
    """Type/category of a payment."""
    RENT = "rent"
    DEPOSIT = "deposit"
    LATE_FEE = "late_fee"
    MAINTENANCE = "maintenance"
    UTILITY = "utility"
    MUNICIPALITY_FEE = "municipality_fee"
    INSURANCE = "insurance"
    REFUND = "refund"
    OTHER = "other"

    @property
    def label_en(self) -> str:
        labels = {
            "rent": "Rent", "deposit": "Security Deposit",
            "late_fee": "Late Fee", "maintenance": "Maintenance",
            "utility": "Utility", "municipality_fee": "Municipality Fee",
            "insurance": "Insurance", "refund": "Refund", "other": "Other",
        }
        return labels[self.value]

    @property
    def label_ar(self) -> str:
        labels = {
            "rent": "إيجار", "deposit": "تأمين",
            "late_fee": "غرامة تأخير", "maintenance": "صيانة",
            "utility": "مرافق", "municipality_fee": "رسوم بلدية",
            "insurance": "تأمين", "refund": "استرداد", "other": "أخرى",
        }
        return labels[self.value]


class PaymentMethod(StrEnum):
    """Method used to make a payment."""
    CASH = "cash"
    BANK_TRANSFER = "bank_transfer"
    CHEQUE = "cheque"
    CREDIT_CARD = "credit_card"
    DEBIT_CARD = "debit_card"
    ONLINE = "online"
    DIRECT_DEBIT = "direct_debit"

    @property
    def label_en(self) -> str:
        labels = {
            "cash": "Cash", "bank_transfer": "Bank Transfer",
            "cheque": "Cheque", "credit_card": "Credit Card",
            "debit_card": "Debit Card", "online": "Online Payment",
            "direct_debit": "Direct Debit",
        }
        return labels[self.value]

    @property
    def label_ar(self) -> str:
        labels = {
            "cash": "نقداً", "bank_transfer": "تحويل بنكي",
            "cheque": "شيك", "credit_card": "بطاقة ائتمان",
            "debit_card": "بطاقة خصم", "online": "دفع إلكتروني",
            "direct_debit": "خصم مباشر",
        }
        return labels[self.value]


# ---------------------------------------------------------------------------
# Maintenance
# ---------------------------------------------------------------------------


class MaintenanceCategory(StrEnum):
    """Category of maintenance issue."""
    PLUMBING = "plumbing"
    ELECTRICAL = "electrical"
    HVAC = "hvac"
    STRUCTURAL = "structural"
    PAINTING = "painting"
    CLEANING = "cleaning"
    PEST_CONTROL = "pest_control"
    APPLIANCES = "appliances"
    SECURITY = "security"
    LANDSCAPING = "landscaping"
    OTHER = "other"

    @property
    def label_en(self) -> str:
        labels = {
            "plumbing": "Plumbing", "electrical": "Electrical",
            "hvac": "HVAC / AC", "structural": "Structural",
            "painting": "Painting", "cleaning": "Cleaning",
            "pest_control": "Pest Control", "appliances": "Appliances",
            "security": "Security", "landscaping": "Landscaping", "other": "Other",
        }
        return labels[self.value]

    @property
    def label_ar(self) -> str:
        labels = {
            "plumbing": "سباكة", "electrical": "كهرباء",
            "hvac": "تكييف", "structural": "هيكلي",
            "painting": "دهان", "cleaning": "تنظيف",
            "pest_control": "مكافحة آفات", "appliances": "أجهزة",
            "security": "أمن", "landscaping": "تنسيق حدائق", "other": "أخرى",
        }
        return labels[self.value]


class MaintenancePriority(StrEnum):
    """Priority level of maintenance request."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    URGENT = "urgent"
    EMERGENCY = "emergency"

    @property
    def label_en(self) -> str:
        return {"low": "Low", "medium": "Medium", "high": "High",
                "urgent": "Urgent", "emergency": "Emergency"}[self.value]

    @property
    def label_ar(self) -> str:
        return {"low": "منخفض", "medium": "متوسط", "high": "عالي",
                "urgent": "عاجل", "emergency": "طارئ"}[self.value]

    @property
    def color(self) -> str:
        return {"low": "dim", "medium": "yellow", "high": "orange1",
                "urgent": "red", "emergency": "bold red"}[self.value]


class MaintenanceStatus(StrEnum):
    """Status of a maintenance request."""
    OPEN = "open"
    ASSIGNED = "assigned"
    IN_PROGRESS = "in_progress"
    PENDING_PARTS = "pending_parts"
    COMPLETED = "completed"
    CLOSED = "closed"
    CANCELLED = "cancelled"

    @property
    def label_en(self) -> str:
        labels = {
            "open": "Open", "assigned": "Assigned",
            "in_progress": "In Progress", "pending_parts": "Pending Parts",
            "completed": "Completed", "closed": "Closed", "cancelled": "Cancelled",
        }
        return labels[self.value]

    @property
    def label_ar(self) -> str:
        labels = {
            "open": "مفتوح", "assigned": "مُسند",
            "in_progress": "قيد التنفيذ", "pending_parts": "انتظار قطع",
            "completed": "مكتمل", "closed": "مغلق", "cancelled": "ملغي",
        }
        return labels[self.value]

    @property
    def color(self) -> str:
        return {"open": "yellow", "assigned": "cyan", "in_progress": "blue",
                "pending_parts": "orange1", "completed": "green",
                "closed": "dim", "cancelled": "red"}[self.value]


# ---------------------------------------------------------------------------
# Notifications
# ---------------------------------------------------------------------------


class NotificationType(StrEnum):
    """Type of notification."""
    RENT_DUE = "rent_due"
    RENT_OVERDUE = "rent_overdue"
    PAYMENT_RECEIVED = "payment_received"
    CONTRACT_EXPIRING = "contract_expiring"
    CONTRACT_SIGNED = "contract_signed"
    CONTRACT_TERMINATED = "contract_terminated"
    MAINTENANCE_UPDATE = "maintenance_update"
    MAINTENANCE_COMPLETED = "maintenance_completed"
    GENERAL = "general"
    WELCOME = "welcome"

    @property
    def label_en(self) -> str:
        labels = {
            "rent_due": "Rent Due", "rent_overdue": "Rent Overdue",
            "payment_received": "Payment Received",
            "contract_expiring": "Contract Expiring",
            "contract_signed": "Contract Signed",
            "contract_terminated": "Contract Terminated",
            "maintenance_update": "Maintenance Update",
            "maintenance_completed": "Maintenance Completed",
            "general": "General", "welcome": "Welcome",
        }
        return labels[self.value]

    @property
    def label_ar(self) -> str:
        labels = {
            "rent_due": "موعد الإيجار", "rent_overdue": "تأخر الإيجار",
            "payment_received": "استلام دفعة",
            "contract_expiring": "انتهاء العقد قريباً",
            "contract_signed": "توقيع العقد",
            "contract_terminated": "إنهاء العقد",
            "maintenance_update": "تحديث الصيانة",
            "maintenance_completed": "اكتمال الصيانة",
            "general": "عام", "welcome": "ترحيب",
        }
        return labels[self.value]


class NotificationChannel(StrEnum):
    """Delivery channel for notifications."""
    WHATSAPP = "whatsapp"
    EMAIL = "email"
    SMS = "sms"
    IN_APP = "in_app"
    CONSOLE = "console"
