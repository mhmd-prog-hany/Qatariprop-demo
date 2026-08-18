"""
infrastructure/importexport/schemas.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Column schemas for each importable entity type.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ColumnSchema:
    name: str               # Column header in the Excel template
    field: str              # Internal field name
    required: bool = False
    dtype: str = "str"      # str | int | float | date | bool
    choices: list[str] = field(default_factory=list)
    example: Any = ""


PROPERTY_SCHEMA = [
    ColumnSchema("اسم العقار / Property Name", "name", required=True, example="Tower A - Unit 101"),
    ColumnSchema("الاسم العربي", "name_ar", example="برج أ - وحدة 101"),
    ColumnSchema("نوع العقار / Type", "property_type", required=True,
                 choices=["apartment", "villa", "office", "shop", "warehouse", "studio", "penthouse"], example="apartment"),
    ColumnSchema("الشارع / Street", "street", required=True, example="Al Corniche St"),
    ColumnSchema("المنطقة / Zone", "zone", example="West Bay"),
    ColumnSchema("المبنى / Building", "building", example="Tower A"),
    ColumnSchema("الطابق / Floor", "floor", example="5"),
    ColumnSchema("الوحدة / Unit", "unit", example="501"),
    ColumnSchema("الإيجار الشهري / Monthly Rent", "monthly_rent_amount", required=True, dtype="float", example=5000),
    ColumnSchema("العملة / Currency", "currency", choices=["QAR", "USD", "EUR"], example="QAR"),
    ColumnSchema("التأمين / Deposit", "security_deposit_amount", dtype="float", example=10000),
    ColumnSchema("غرف النوم / Bedrooms", "bedrooms", dtype="int", example=2),
    ColumnSchema("الحمامات / Bathrooms", "bathrooms", dtype="int", example=2),
    ColumnSchema("المساحة م٢ / Area sqm", "area_sqm", dtype="float", example=120),
    ColumnSchema("الحالة / Status", "status", choices=["available", "occupied", "maintenance", "reserved"], example="available"),
]

TENANT_SCHEMA = [
    ColumnSchema("الاسم الكامل / Full Name", "full_name", required=True, example="Ahmed Al-Mansouri"),
    ColumnSchema("الهوية الوطنية / National ID", "national_id", required=True, example="28412345678"),
    ColumnSchema("الجنسية / Nationality", "nationality", example="QA"),
    ColumnSchema("الهاتف / Phone", "phone", required=True, example="+97455512345"),
    ColumnSchema("البريد الإلكتروني / Email", "email", example="ahmed@email.com"),
    ColumnSchema("الجنس / Gender", "gender", choices=["male", "female"], example="male"),
    ColumnSchema("نوع المستأجر / Type", "tenant_type", choices=["individual", "company"], example="individual"),
    ColumnSchema("اسم الشركة / Company Name", "company_name", example=""),
    ColumnSchema("تاريخ الميلاد / Date of Birth", "date_of_birth", dtype="date", example="1990-01-15"),
    ColumnSchema("رقم الباسبور / Passport", "passport_number", example="P123456"),
]

EXPENSE_SCHEMA = [
    ColumnSchema("العنوان / Title", "title", required=True, example="AC Maintenance"),
    ColumnSchema("التاريخ / Date", "expense_date", required=True, dtype="date", example="2025-01-15"),
    ColumnSchema("المبلغ / Amount", "amount", required=True, dtype="float", example=500),
    ColumnSchema("العملة / Currency", "currency", choices=["QAR", "USD"], example="QAR"),
    ColumnSchema("الضريبة / Tax", "tax_amount", dtype="float", example=0),
    ColumnSchema("التصنيف / Category", "category_name", example="Maintenance"),
    ColumnSchema("المورد / Vendor", "vendor_name", example="Al-Faisal Maintenance"),
    ColumnSchema("رقم الفاتورة / Invoice No", "invoice_number", example="INV-001"),
    ColumnSchema("الحالة / Status", "status", choices=["pending", "approved", "paid"], example="pending"),
    ColumnSchema("ملاحظات / Notes", "notes", example=""),
]

ENTITY_SCHEMAS: dict[str, list[ColumnSchema]] = {
    "properties": PROPERTY_SCHEMA,
    "tenants": TENANT_SCHEMA,
    "expenses": EXPENSE_SCHEMA,
}
