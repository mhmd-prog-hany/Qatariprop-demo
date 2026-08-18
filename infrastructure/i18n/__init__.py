"""
infrastructure/i18n/__init__.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Bilingual i18n system for QatariProp (Arabic + English).
نظام ترجمة ثنائي اللغة لـ QatariProp (عربي + إنجليزي).
"""

from __future__ import annotations

import contextlib
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Translation dictionaries
# ---------------------------------------------------------------------------

_TRANSLATIONS: dict[str, dict[str, str]] = {
    "en": {
        # Auth
        "login": "Login",
        "logout": "Logout",
        "register": "Register",
        "username": "Username",
        "password": "Password",
        "email": "Email",
        "welcome": "Welcome",
        "logged_in_as": "Logged in as",
        "login_success": "Login successful",
        "logout_success": "Logged out successfully",
        "invalid_credentials": "Invalid username or password",
        "session_expired": "Session expired. Please log in again.",
        "not_logged_in": "You are not logged in. Use 'auth login' first.",
        "permission_denied": "Permission denied",
        "whoami": "Current User",

        # Properties
        "properties": "Properties",
        "property": "Property",
        "add_property": "Add Property",
        "edit_property": "Edit Property",
        "delete_property": "Delete Property",
        "property_list": "Property List",
        "property_details": "Property Details",
        "property_name": "Property Name",
        "property_type": "Type",
        "property_status": "Status",
        "monthly_rent": "Monthly Rent",
        "security_deposit": "Security Deposit",
        "bedrooms": "Bedrooms",
        "bathrooms": "Bathrooms",
        "area_sqm": "Area (sqm)",
        "floor": "Floor",
        "zone": "Zone",
        "city": "City",
        "country": "Country",
        "furnishing": "Furnishing",
        "available": "Available",
        "occupied": "Occupied",
        "under_maintenance": "Under Maintenance",
        "reserved": "Reserved",
        "reference_code": "Reference Code",
        "owner": "Owner",
        "property_created": "Property created successfully",
        "property_updated": "Property updated successfully",
        "property_deleted": "Property deleted successfully",
        "no_properties": "No properties found",
        "property_stats": "Property Statistics",
        "occupancy_rate": "Occupancy Rate",
        "total_properties": "Total Properties",

        # Tenants
        "tenants": "Tenants",
        "tenant": "Tenant",
        "add_tenant": "Add Tenant",
        "edit_tenant": "Edit Tenant",
        "tenant_list": "Tenant List",
        "tenant_details": "Tenant Details",
        "first_name": "First Name",
        "last_name": "Last Name",
        "full_name": "Full Name",
        "national_id": "National ID / QID",
        "phone": "Phone",
        "nationality": "Nationality",
        "date_of_birth": "Date of Birth",
        "occupation": "Occupation",
        "employer": "Employer",
        "corporate_tenant": "Corporate Tenant",
        "company_name": "Company Name",
        "blacklisted": "Blacklisted",
        "tenant_created": "Tenant registered successfully",
        "tenant_updated": "Tenant updated successfully",
        "tenant_deleted": "Tenant deleted successfully",
        "no_tenants": "No tenants found",

        # Contracts
        "contracts": "Contracts",
        "contract": "Contract",
        "create_contract": "Create Contract",
        "contract_list": "Contract List",
        "contract_details": "Contract Details",
        "contract_number": "Contract Number",
        "start_date": "Start Date",
        "end_date": "End Date",
        "duration": "Duration",
        "payment_frequency": "Payment Frequency",
        "grace_period": "Grace Period",
        "late_fee": "Late Fee",
        "auto_renew": "Auto Renew",
        "contract_status": "Contract Status",
        "days_remaining": "Days Remaining",
        "sign_contract": "Sign Contract",
        "renew_contract": "Renew Contract",
        "terminate_contract": "Terminate Contract",
        "contract_created": "Contract created successfully",
        "contract_activated": "Contract activated",
        "contract_signed": "Contract signed",
        "contract_terminated": "Contract terminated",
        "contract_renewed": "Contract renewed",
        "expiring_soon": "Expiring Soon",
        "no_contracts": "No contracts found",
        "active_contract": "Active Contract",

        # Payments
        "payments": "Payments",
        "payment": "Payment",
        "payment_list": "Payment List",
        "record_payment": "Record Payment",
        "payment_details": "Payment Details",
        "amount_due": "Amount Due",
        "amount_paid": "Amount Paid",
        "outstanding": "Outstanding",
        "due_date": "Due Date",
        "payment_date": "Payment Date",
        "payment_method": "Payment Method",
        "transaction_ref": "Transaction Reference",
        "overdue": "Overdue",
        "days_overdue": "Days Overdue",
        "late_fee_applied": "Late Fee Applied",
        "payment_recorded": "Payment recorded successfully",
        "generate_invoices": "Generate Invoices",
        "invoices_generated": "Rent invoices generated",
        "no_payments": "No payments found",
        "overdue_payments": "Overdue Payments",
        "tenant_statement": "Tenant Statement",
        "total_collected": "Total Collected",
        "total_outstanding": "Total Outstanding",

        # Maintenance
        "maintenance": "Maintenance",
        "maintenance_request": "Maintenance Request",
        "new_request": "New Request",
        "maintenance_list": "Maintenance List",
        "request_details": "Request Details",
        "category": "Category",
        "priority": "Priority",
        "assign_to": "Assign To",
        "scheduled_date": "Scheduled Date",
        "completed_date": "Completed Date",
        "estimated_cost": "Estimated Cost",
        "actual_cost": "Actual Cost",
        "days_open": "Days Open",
        "request_created": "Maintenance request submitted",
        "request_assigned": "Request assigned",
        "request_updated": "Request updated",
        "request_completed": "Request completed",
        "request_closed": "Request closed",
        "no_maintenance": "No maintenance requests found",
        "open_requests": "Open Requests",

        # Reports
        "reports": "Reports",
        "income_report": "Income Report",
        "cashflow_report": "Cash Flow Report",
        "occupancy_report": "Occupancy Report",
        "expense_report": "Expense Report",
        "owner_statement": "Owner Statement",
        "total_income": "Total Income",
        "total_expenses": "Total Expenses",
        "net_income": "Net Income",
        "period": "Period",
        "month": "Month",
        "year": "Year",
        "from_date": "From Date",
        "to_date": "To Date",

        # Dashboard
        "dashboard": "Dashboard",
        "summary": "Summary",
        "alerts": "Alerts",
        "quick_stats": "Quick Statistics",
        "this_month": "This Month",
        "collected": "Collected",
        "no_alerts": "No active alerts",

        # Notifications
        "notifications": "Notifications",
        "send_notification": "Send Notification",
        "notification_sent": "Notification sent",
        "whatsapp": "WhatsApp",
        "message": "Message",
        "broadcast": "Broadcast",

        # Config
        "config": "Configuration",
        "language": "Language",
        "language_changed": "Language changed to English",
        "current_language": "Current Language",
        "settings": "Settings",
        "currency": "Currency",

        # General
        "id": "ID",
        "name": "Name",
        "description": "Description",
        "notes": "Notes",
        "created_at": "Created At",
        "updated_at": "Updated At",
        "actions": "Actions",
        "confirm": "Confirm",
        "cancel": "Cancel",
        "yes": "Yes",
        "no": "No",
        "save": "Save",
        "edit": "Edit",
        "delete": "Delete",
        "back": "Back",
        "next": "Next",
        "page": "Page",
        "of": "of",
        "total": "Total",
        "search": "Search",
        "filter": "Filter",
        "export": "Export",
        "loading": "Loading...",
        "success": "Success",
        "error": "Error",
        "warning": "Warning",
        "info": "Info",
        "not_found": "Not Found",
        "validation_error": "Validation Error",
        "are_you_sure": "Are you sure?",
        "operation_cancelled": "Operation cancelled",
        "no_data": "No data available",
        "qar": "QAR",
        "usd": "USD",
        "eur": "EUR",
    },

    "ar": {
        # Auth
        "login": "تسجيل الدخول",
        "logout": "تسجيل الخروج",
        "register": "تسجيل",
        "username": "اسم المستخدم",
        "password": "كلمة المرور",
        "email": "البريد الإلكتروني",
        "welcome": "مرحباً",
        "logged_in_as": "مسجل الدخول بـ",
        "login_success": "تم تسجيل الدخول بنجاح",
        "logout_success": "تم تسجيل الخروج بنجاح",
        "invalid_credentials": "اسم المستخدم أو كلمة المرور غير صحيحة",
        "session_expired": "انتهت الجلسة. يرجى تسجيل الدخول مجدداً.",
        "not_logged_in": "لم تسجل دخولك. استخدم 'auth login' أولاً.",
        "permission_denied": "غير مسموح بالوصول",
        "whoami": "المستخدم الحالي",

        # Properties
        "properties": "العقارات",
        "property": "العقار",
        "add_property": "إضافة عقار",
        "edit_property": "تعديل العقار",
        "delete_property": "حذف العقار",
        "property_list": "قائمة العقارات",
        "property_details": "تفاصيل العقار",
        "property_name": "اسم العقار",
        "property_type": "النوع",
        "property_status": "الحالة",
        "monthly_rent": "الإيجار الشهري",
        "security_deposit": "التأمين",
        "bedrooms": "غرف النوم",
        "bathrooms": "الحمامات",
        "area_sqm": "المساحة (م²)",
        "floor": "الطابق",
        "zone": "المنطقة",
        "city": "المدينة",
        "country": "الدولة",
        "furnishing": "التأثيث",
        "available": "متاح",
        "occupied": "مشغول",
        "under_maintenance": "تحت الصيانة",
        "reserved": "محجوز",
        "reference_code": "الرمز المرجعي",
        "owner": "المالك",
        "property_created": "تم إنشاء العقار بنجاح",
        "property_updated": "تم تحديث العقار بنجاح",
        "property_deleted": "تم حذف العقار بنجاح",
        "no_properties": "لا توجد عقارات",
        "property_stats": "إحصائيات العقارات",
        "occupancy_rate": "نسبة الإشغال",
        "total_properties": "إجمالي العقارات",

        # Tenants
        "tenants": "المستأجرون",
        "tenant": "المستأجر",
        "add_tenant": "إضافة مستأجر",
        "edit_tenant": "تعديل المستأجر",
        "tenant_list": "قائمة المستأجرين",
        "tenant_details": "تفاصيل المستأجر",
        "first_name": "الاسم الأول",
        "last_name": "اسم العائلة",
        "full_name": "الاسم الكامل",
        "national_id": "رقم الهوية / QID",
        "phone": "الهاتف",
        "nationality": "الجنسية",
        "date_of_birth": "تاريخ الميلاد",
        "occupation": "المهنة",
        "employer": "جهة العمل",
        "corporate_tenant": "مستأجر شركة",
        "company_name": "اسم الشركة",
        "blacklisted": "محظور",
        "tenant_created": "تم تسجيل المستأجر بنجاح",
        "tenant_updated": "تم تحديث المستأجر بنجاح",
        "tenant_deleted": "تم حذف المستأجر بنجاح",
        "no_tenants": "لا يوجد مستأجرون",

        # Contracts
        "contracts": "العقود",
        "contract": "العقد",
        "create_contract": "إنشاء عقد",
        "contract_list": "قائمة العقود",
        "contract_details": "تفاصيل العقد",
        "contract_number": "رقم العقد",
        "start_date": "تاريخ البداية",
        "end_date": "تاريخ الانتهاء",
        "duration": "المدة",
        "payment_frequency": "دورية الدفع",
        "grace_period": "فترة السماح",
        "late_fee": "غرامة التأخير",
        "auto_renew": "تجديد تلقائي",
        "contract_status": "حالة العقد",
        "days_remaining": "الأيام المتبقية",
        "sign_contract": "توقيع العقد",
        "renew_contract": "تجديد العقد",
        "terminate_contract": "إنهاء العقد",
        "contract_created": "تم إنشاء العقد بنجاح",
        "contract_activated": "تم تفعيل العقد",
        "contract_signed": "تم توقيع العقد",
        "contract_terminated": "تم إنهاء العقد",
        "contract_renewed": "تم تجديد العقد",
        "expiring_soon": "ينتهي قريباً",
        "no_contracts": "لا توجد عقود",
        "active_contract": "عقد نشط",

        # Payments
        "payments": "المدفوعات",
        "payment": "الدفعة",
        "payment_list": "قائمة المدفوعات",
        "record_payment": "تسجيل دفعة",
        "payment_details": "تفاصيل الدفعة",
        "amount_due": "المبلغ المستحق",
        "amount_paid": "المبلغ المدفوع",
        "outstanding": "المتبقي",
        "due_date": "تاريخ الاستحقاق",
        "payment_date": "تاريخ الدفع",
        "payment_method": "طريقة الدفع",
        "transaction_ref": "المرجع",
        "overdue": "متأخر",
        "days_overdue": "أيام التأخير",
        "late_fee_applied": "تم تطبيق غرامة التأخير",
        "payment_recorded": "تم تسجيل الدفعة بنجاح",
        "generate_invoices": "توليد الفواتير",
        "invoices_generated": "تم توليد فواتير الإيجار",
        "no_payments": "لا توجد مدفوعات",
        "overdue_payments": "المدفوعات المتأخرة",
        "tenant_statement": "كشف حساب المستأجر",
        "total_collected": "إجمالي المحصّل",
        "total_outstanding": "إجمالي المتبقي",

        # Maintenance
        "maintenance": "الصيانة",
        "maintenance_request": "طلب صيانة",
        "new_request": "طلب جديد",
        "maintenance_list": "قائمة الصيانة",
        "request_details": "تفاصيل الطلب",
        "category": "الفئة",
        "priority": "الأولوية",
        "assign_to": "إسناد إلى",
        "scheduled_date": "التاريخ المحدد",
        "completed_date": "تاريخ الإنجاز",
        "estimated_cost": "التكلفة التقديرية",
        "actual_cost": "التكلفة الفعلية",
        "days_open": "أيام مفتوح",
        "request_created": "تم تقديم طلب الصيانة",
        "request_assigned": "تم إسناد الطلب",
        "request_updated": "تم تحديث الطلب",
        "request_completed": "تم إنجاز الطلب",
        "request_closed": "تم إغلاق الطلب",
        "no_maintenance": "لا توجد طلبات صيانة",
        "open_requests": "الطلبات المفتوحة",

        # Reports
        "reports": "التقارير",
        "income_report": "تقرير الدخل",
        "cashflow_report": "تقرير التدفق النقدي",
        "occupancy_report": "تقرير الإشغال",
        "expense_report": "تقرير المصروفات",
        "owner_statement": "كشف حساب المالك",
        "total_income": "إجمالي الدخل",
        "total_expenses": "إجمالي المصروفات",
        "net_income": "صافي الدخل",
        "period": "الفترة",
        "month": "الشهر",
        "year": "السنة",
        "from_date": "من تاريخ",
        "to_date": "إلى تاريخ",

        # Dashboard
        "dashboard": "لوحة القيادة",
        "summary": "الملخص",
        "alerts": "التنبيهات",
        "quick_stats": "إحصائيات سريعة",
        "this_month": "هذا الشهر",
        "collected": "محصّل",
        "no_alerts": "لا توجد تنبيهات نشطة",

        # Notifications
        "notifications": "الإشعارات",
        "send_notification": "إرسال إشعار",
        "notification_sent": "تم إرسال الإشعار",
        "whatsapp": "واتساب",
        "message": "الرسالة",
        "broadcast": "بث جماعي",

        # Config
        "config": "الإعدادات",
        "language": "اللغة",
        "language_changed": "تم تغيير اللغة إلى العربية",
        "current_language": "اللغة الحالية",
        "settings": "الإعدادات",
        "currency": "العملة",

        # General
        "id": "المعرف",
        "name": "الاسم",
        "description": "الوصف",
        "notes": "ملاحظات",
        "created_at": "تاريخ الإنشاء",
        "updated_at": "تاريخ التحديث",
        "actions": "الإجراءات",
        "confirm": "تأكيد",
        "cancel": "إلغاء",
        "yes": "نعم",
        "no": "لا",
        "save": "حفظ",
        "edit": "تعديل",
        "delete": "حذف",
        "back": "رجوع",
        "next": "التالي",
        "page": "صفحة",
        "of": "من",
        "total": "المجموع",
        "search": "بحث",
        "filter": "تصفية",
        "export": "تصدير",
        "loading": "جاري التحميل...",
        "success": "نجاح",
        "error": "خطأ",
        "warning": "تحذير",
        "info": "معلومة",
        "not_found": "غير موجود",
        "validation_error": "خطأ في التحقق",
        "are_you_sure": "هل أنت متأكد؟",
        "operation_cancelled": "تم إلغاء العملية",
        "no_data": "لا توجد بيانات",
        "qar": "ر.ق",
        "usd": "دولار",
        "eur": "يورو",
    },
}


# ---------------------------------------------------------------------------
# Translator class
# ---------------------------------------------------------------------------


class Translator:
    """
    Simple key-based translator supporting Arabic and English.

    مترجم بسيط يدعم العربية والإنجليزية.

    Usage:
        t = Translator("ar")
        t("monthly_rent")   # → "الإيجار الشهري"
        t("monthly_rent", locale="en")  # → "Monthly Rent"
    """

    def __init__(self, default_locale: str = "ar") -> None:
        self._locale = default_locale

    @property
    def locale(self) -> str:
        return self._locale

    @locale.setter
    def locale(self, value: str) -> None:
        if value not in ("ar", "en"):
            raise ValueError(f"Unsupported locale: {value}")
        self._locale = value

    def __call__(self, key: str, locale: str | None = None, **kwargs: str) -> str:
        """
        Translate a key.

        Args:
            key: Translation key.
            locale: Override locale for this call.
            **kwargs: Format arguments.

        Returns:
            Translated string, falling back to key if not found.
        """
        lang = locale or self._locale
        translations = _TRANSLATIONS.get(lang, _TRANSLATIONS["en"])
        text = translations.get(key, _TRANSLATIONS["en"].get(key, key))
        if kwargs:
            with contextlib.suppress(KeyError, IndexError):
                text = text.format(**kwargs)
        return text

    def t(self, key: str, **kwargs: str) -> str:
        """Alias for __call__."""
        return self(key, **kwargs)

    def is_arabic(self) -> bool:
        return self._locale == "ar"

    def dir(self) -> str:
        """Text direction for the current locale."""
        return "rtl" if self._locale == "ar" else "ltr"


# ---------------------------------------------------------------------------
# Global translator instance
# ---------------------------------------------------------------------------

_translator: Translator | None = None


def get_translator() -> Translator:
    """Get (or lazily create) the global translator instance."""
    global _translator
    if _translator is None:
        from infrastructure.config.settings import get_settings
        settings = get_settings()
        _translator = Translator(settings.APP_LANG)
    return _translator


def set_language(lang: str) -> None:
    """Switch the global language."""
    t = get_translator()
    t.locale = lang
    # Persist to settings file
    _persist_language(lang)


def _persist_language(lang: str) -> None:
    """Save language preference to .env or session."""
    session_file = Path(".qatariprop_lang")
    with contextlib.suppress(OSError):
        session_file.write_text(lang, encoding="utf-8")


def load_language_preference() -> str:
    """Load persisted language preference."""
    session_file = Path(".qatariprop_lang")
    try:
        if session_file.exists():
            return session_file.read_text(encoding="utf-8").strip()
    except OSError:
        pass
    from infrastructure.config.settings import get_settings
    return get_settings().APP_LANG


# Convenience shorthand
def _(key: str, **kwargs: object) -> str:
    """Global translate shorthand."""
    return get_translator()(key, **kwargs)
