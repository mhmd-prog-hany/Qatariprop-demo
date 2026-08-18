"""
scripts/seed_data.py
~~~~~~~~~~~~~~~~~~~~~
Sample data seeder for QatariProp.
Populates the database with realistic Qatar property data for development/demo.

أداة تحميل البيانات التجريبية لنظام QatariProp.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent.parent))

import logging
from datetime import date, timedelta
from decimal import Decimal

from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn

from application.dto import (
    ContractCreateDTO,
    MaintenanceCreateDTO,
    PaymentRecordDTO,
    PropertyCreateDTO,
    TenantCreateDTO,
    UserRegisterDTO,
)
from domain.models.enums import (
    FurnishingStatus,
    MaintenanceCategory,
    MaintenancePriority,
    PaymentMethod,
    PaymentType,
    PropertyType,
    UserRole,
)
from infrastructure.config.logging_config import setup_logging
from infrastructure.container import Container
from infrastructure.database.base import drop_db, init_db

setup_logging()
logger = logging.getLogger(__name__)
console = Console()


# ---------------------------------------------------------------------------
# Sample data definitions
# ---------------------------------------------------------------------------

ADMIN_USER: dict[str, Any] = {
    "username": "admin",
    "email": "admin@qatariprop.qa",
    "password": "Admin@1234",
    "full_name": "System Administrator",
    "full_name_ar": "مدير النظام",
    "role": UserRole.ADMIN,
    "phone": "+97444001000",
    "preferred_language": "ar",
}

OWNER_USERS: list[dict[str, Any]] = [
    {
        "username": "owner_khalid",
        "email": "khalid@example.qa",
        "password": "Owner@1234",
        "full_name": "Khalid Al-Thani",
        "full_name_ar": "خالد آل ثاني",
        "role": UserRole.OWNER,
        "phone": "+97450001001",
        "preferred_language": "ar",
    },
    {
        "username": "owner_fatima",
        "email": "fatima@example.qa",
        "password": "Owner@1234",
        "full_name": "Fatima Al-Mannai",
        "full_name_ar": "فاطمة المناعي",
        "role": UserRole.OWNER,
        "phone": "+97450001002",
        "preferred_language": "ar",
    },
]

TENANT_USER: dict[str, Any] = {
    "username": "tenant_ahmed",
    "email": "ahmed.hassan@example.com",
    "password": "Tenant@1234",
    "full_name": "Ahmed Hassan",
    "full_name_ar": "أحمد حسن",
    "role": UserRole.TENANT,
    "phone": "+97455001001",
    "preferred_language": "ar",
}

PROPERTIES_DATA: list[dict[str, Any]] = [
    {
        "name": "West Bay Luxury Apartment",
        "name_ar": "شقة فاخرة في الخليج الغربي",
        "property_type": PropertyType.APARTMENT,
        "street": "Street 40",
        "zone": "West Bay",
        "building": "Al Fardan Tower",
        "floor": "15",
        "unit": "1501",
        "city": "Doha",
        "monthly_rent": Decimal("12000"),
        "security_deposit": Decimal("24000"),
        "bedrooms": 3,
        "bathrooms": 3,
        "area_sqm": Decimal("185"),
        "floor_number": 15,
        "furnishing_status": FurnishingStatus.FULLY_FURNISHED,
        "has_pool": True,
        "has_gym": True,
        "has_elevator": True,
        "has_balcony": True,
        "description": "Stunning sea-view apartment in the heart of West Bay.",
        "description_ar": "شقة بإطلالة بحرية رائعة في قلب الخليج الغربي.",
    },
    {
        "name": "The Pearl Townhouse",
        "name_ar": "تاون هاوس في اللؤلؤة",
        "property_type": PropertyType.TOWNHOUSE,
        "street": "Medina Centrale",
        "zone": "The Pearl-Qatar",
        "building": "",
        "floor": "",
        "unit": "TH-22",
        "city": "Doha",
        "monthly_rent": Decimal("18000"),
        "security_deposit": Decimal("36000"),
        "bedrooms": 4,
        "bathrooms": 4,
        "area_sqm": Decimal("320"),
        "floor_number": 1,
        "furnishing_status": FurnishingStatus.SEMI_FURNISHED,
        "has_pool": False,
        "has_gym": False,
        "has_elevator": False,
        "has_balcony": True,
        "has_garden": True,
        "description": "Elegant townhouse in the prestigious Pearl-Qatar.",
        "description_ar": "تاون هاوس أنيق في اللؤلؤة-قطر الراقية.",
    },
    {
        "name": "Al Sadd Studio",
        "name_ar": "استوديو السد",
        "property_type": PropertyType.STUDIO,
        "street": "Al Sadd Street",
        "zone": "Al Sadd",
        "building": "Al Nasser Building",
        "floor": "3",
        "unit": "302",
        "city": "Doha",
        "monthly_rent": Decimal("3500"),
        "security_deposit": Decimal("7000"),
        "bedrooms": 0,
        "bathrooms": 1,
        "area_sqm": Decimal("45"),
        "floor_number": 3,
        "furnishing_status": FurnishingStatus.FULLY_FURNISHED,
        "has_elevator": True,
        "description": "Modern studio apartment, ideal for singles.",
        "description_ar": "استوديو عصري مناسب للأفراد.",
    },
    {
        "name": "Lusail Office Space",
        "name_ar": "مكتب في لوسيل",
        "property_type": PropertyType.OFFICE,
        "street": "Marina Boulevard",
        "zone": "Lusail City",
        "building": "Marina Tower",
        "floor": "8",
        "unit": "801",
        "city": "Lusail",
        "monthly_rent": Decimal("15000"),
        "security_deposit": Decimal("30000"),
        "bedrooms": 0,
        "bathrooms": 2,
        "area_sqm": Decimal("200"),
        "floor_number": 8,
        "furnishing_status": FurnishingStatus.SEMI_FURNISHED,
        "has_elevator": True,
        "description": "Premium office space with marina views.",
        "description_ar": "مكتب متميز بإطلالة على المارينا.",
    },
    {
        "name": "Ain Khaled Villa",
        "name_ar": "فيلا عين خالد",
        "property_type": PropertyType.VILLA,
        "street": "Street 12, Zone 91",
        "zone": "Ain Khaled",
        "building": "",
        "floor": "",
        "unit": "",
        "city": "Doha",
        "monthly_rent": Decimal("22000"),
        "security_deposit": Decimal("44000"),
        "bedrooms": 5,
        "bathrooms": 5,
        "area_sqm": Decimal("550"),
        "floor_number": None,
        "furnishing_status": FurnishingStatus.UNFURNISHED,
        "has_pool": True,
        "has_gym": False,
        "has_garden": True,
        "pets_allowed": True,
        "description": "Spacious family villa with private pool and garden.",
        "description_ar": "فيلا عائلية فسيحة مع مسبح خاص وحديقة.",
    },
]

TENANTS_DATA: list[dict[str, Any]] = [
    {
        "first_name": "Ahmed",
        "last_name": "Hassan",
        "first_name_ar": "أحمد",
        "last_name_ar": "حسن",
        "national_id": "28401234567",
        "phone": "+97433001001",
        "email": "ahmed.hassan@email.com",
        "whatsapp": "+97433001001",
        "nationality": "EG",
        "occupation": "Software Engineer",
        "employer_name": "Qatar Tech Solutions",
    },
    {
        "first_name": "Maria",
        "last_name": "Santos",
        "first_name_ar": "ماريا",
        "last_name_ar": "سانتوس",
        "national_id": "28509876543",
        "phone": "+97433001002",
        "email": "maria.santos@email.com",
        "nationality": "PH",
        "occupation": "Nurse",
        "employer_name": "Hamad Medical Corporation",
    },
    {
        "first_name": "James",
        "last_name": "Wilson",
        "first_name_ar": "جيمس",
        "last_name_ar": "ويلسون",
        "national_id": "28612345678",
        "phone": "+97433001003",
        "email": "j.wilson@business.com",
        "nationality": "GB",
        "occupation": "Finance Manager",
        "employer_name": "Qatar National Bank",
    },
    {
        "first_name": "Priya",
        "last_name": "Sharma",
        "first_name_ar": "بريا",
        "last_name_ar": "شارما",
        "national_id": "28712345679",
        "phone": "+97433001004",
        "email": "priya.sharma@email.com",
        "nationality": "IN",
        "occupation": "Architect",
        "employer_name": "HOK International",
    },
    {
        "first_name": "Al Fardan",
        "last_name": "Trading",
        "first_name_ar": "الفردان",
        "last_name_ar": "للتجارة",
        "national_id": "CR-2024-99001",
        "phone": "+97444002001",
        "email": "leasing@alfardan.qa",
        "nationality": "QA",
        "is_corporate": True,
        "company_name": "Al Fardan Trading LLC",
        "company_name_ar": "الفردان للتجارة ذ.م.م",
        "commercial_registration": "56789",
    },
]


# ---------------------------------------------------------------------------
# Seeder functions
# ---------------------------------------------------------------------------

def run_seed(clear: bool = False, minimal: bool = False) -> None:
    """Main seeder entry point."""
    console.print("\n[bold cyan] QatariProp Data Seeder[/bold cyan]\n")

    if clear:
        if _confirm_clear():
            _clear_data()
        else:
            console.print("[yellow]Aborted.[/yellow]")
            return

    with Progress(SpinnerColumn(), TextColumn("{task.description}")) as progress:
        task = progress.add_task("Initializing database...", total=None)
        init_db()
        progress.update(task, description=" Database ready")

    from infrastructure.multitenancy.context import TenantContext, tenant_scope
    from domain.models.enums import UserRole

    with Container() as c:
        _seed_users(c)

        if not minimal:
            # Seed all data under admin TenantContext (bypasses owner filters)
            admin = c.user_repository.get_by_username("admin")
            admin_ctx = TenantContext(
                owner_id=admin.id,
                user_id=admin.id,
                username=admin.username,
                role=UserRole.ADMIN,
                is_admin=True,
            )
            with tenant_scope(admin_ctx):
                owner_ids = _get_owner_ids(c)
                prop_ids = _seed_properties(c, owner_ids)
                tenant_ids = _seed_tenants(c)
                contract_ids = _seed_contracts(c, prop_ids, tenant_ids, owner_ids)
                _seed_payments(c, contract_ids)
                _seed_maintenance(c, prop_ids, tenant_ids)

    console.print("\n[bold green] Seed complete![/bold green]\n")
    console.print("[dim]Default admin credentials:[/dim]")
    console.print("  Username: [bold cyan]admin[/bold cyan]")
    console.print("  Password: [bold cyan]Admin@1234[/bold cyan]\n")


def _confirm_clear() -> bool:
    from rich.prompt import Confirm
    return Confirm.ask("[bold red] This will DELETE all existing data. Continue?[/red bold]")


def _clear_data() -> None:
    console.print("[yellow]Dropping and recreating database...[/yellow]")
    drop_db()
    init_db()
    console.print("[green] Database cleared[/green]")


def _seed_users(c: Container) -> None:
    console.print("[cyan]Seeding users...[/cyan]")

    # Admin
    existing = c.user_repository.get_by_username("admin")
    if not existing:
        dto = UserRegisterDTO(**ADMIN_USER)
        user = c.auth_service.register(dto)
        console.print(f"   Admin: {user.username} (id={user.id})")
    else:
        console.print(f"  · Admin already exists (id={existing.id})")

    # Owners
    for owner_data in OWNER_USERS:
        existing = c.user_repository.get_by_username(owner_data["username"])
        if not existing:
            dto = UserRegisterDTO(**owner_data)
            user = c.auth_service.register(dto)
            console.print(f"   Owner: {user.username} (id={user.id})")
        else:
            console.print(f"  · Owner already exists: {existing.username}")

    # Tenant login user (demo)
    existing = c.user_repository.get_by_username(TENANT_USER["username"])
    if not existing:
        dto = UserRegisterDTO(**TENANT_USER)
        user = c.auth_service.register(dto)
        console.print(f"   Tenant user: {user.username} (id={user.id})")
    else:
        console.print(f"  · Tenant user already exists: {existing.username}")


def _get_owner_ids(c: Container) -> list[int]:
    owners = c.user_repository.get_all(role="owner")
    return [o.id for o in owners if o.id]


def _seed_properties(c: Container, owner_ids: list[int]) -> list[int]:
    console.print("[cyan]Seeding properties...[/cyan]")
    admin = c.user_repository.get_by_username("admin")
    prop_ids = []

    for i, prop_data in enumerate(PROPERTIES_DATA):
        owner_id = owner_ids[i % len(owner_ids)] if owner_ids else (admin.id if admin else 1)
        try:
            dto = PropertyCreateDTO(
                owner_id=owner_id,
                currency="QAR",
                **prop_data,
            )
            prop = c.property_service.create_property(dto, admin)
            prop_ids.append(prop.id)
            console.print(f"   Property: {prop.name} [{prop.reference_code}]")
        except Exception as e:
            console.print(f"  · Skipped property '{prop_data['name']}': {e}")

    return prop_ids


def _seed_tenants(c: Container) -> list[int]:
    console.print("[cyan]Seeding tenants...[/cyan]")
    admin = c.user_repository.get_by_username("admin")
    tenant_ids = []

    for tenant_data in TENANTS_DATA:
        existing = c.tenant_repository.get_by_national_id(tenant_data["national_id"])
        if existing:
            console.print(f"  · Tenant already exists: {existing.full_name}")
            tenant_ids.append(existing.id)
            continue
        try:
            dto = TenantCreateDTO(**tenant_data)
            tenant = c.tenant_service.create_tenant(dto, admin)
            tenant_ids.append(tenant.id)
            console.print(f"   Tenant: {tenant.full_name} [{tenant.reference_code}]")

            # Link the first tenant (Ahmed Hassan) to the demo tenant login user
            if tenant_data["first_name"] == "Ahmed":
                tenant_user = c.user_repository.get_by_username(TENANT_USER["username"])
                if tenant_user:
                    tenant.user_id = tenant_user.id
                    c.tenant_repository.save(tenant)
                    console.print(f"   Linked tenant login: {TENANT_USER['username']} -> {tenant.full_name}")
        except Exception as e:
            console.print(f"  · Skipped tenant '{tenant_data['first_name']}': {e}")

    return tenant_ids


def _seed_contracts(
    c: Container,
    prop_ids: list[int],
    tenant_ids: list[int],
    owner_ids: list[int],
) -> list[int]:
    console.print("[cyan]Seeding contracts...[/cyan]")
    admin = c.user_repository.get_by_username("admin")
    contract_ids = []

    today = date.today()
    contracts_config = [
        # (prop_idx, tenant_idx, months_ago, duration_months)
        (0, 0, 6, 12),   # West Bay Apt — Ahmed — active 12 months
        (1, 2, 2, 24),   # Pearl Townhouse — James — active 24 months
        (2, 1, 1, 12),   # Al Sadd Studio — Maria — active 12 months
        (3, 4, 0, 12),   # Lusail Office — Al Fardan Corp
        # Villa is available (no contract)
    ]

    for prop_idx, tenant_idx, months_ago, duration in contracts_config:
        if prop_idx >= len(prop_ids) or tenant_idx >= len(tenant_ids):
            continue

        prop_id = prop_ids[prop_idx]
        tenant_id = tenant_ids[tenant_idx]
        owner_id = owner_ids[prop_idx % len(owner_ids)] if owner_ids else 1

        start = today - timedelta(days=months_ago * 30)
        end = start + timedelta(days=duration * 30)

        # Get property rent
        prop = c.property_repository.get_by_id(prop_id)
        if not prop:
            continue

        try:
            dto = ContractCreateDTO(
                property_id=prop_id,
                tenant_id=tenant_id,
                owner_id=owner_id,
                start_date=start,
                end_date=end,
                monthly_rent=prop.monthly_rent.amount,
                security_deposit=prop.security_deposit.amount,
                currency=prop.monthly_rent.currency,
                grace_period_days=5,
                late_fee_percentage=Decimal("5.0"),
            )
            contract = c.contract_service.create_contract(dto, admin)
            contract = c.contract_service.activate_contract(contract.id, admin)
            contract_ids.append(contract.id)
            console.print(
                f"   Contract: {contract.contract_number} "
                f"(prop#{prop_id} ↔ tenant#{tenant_id})"
            )
        except Exception as e:
            console.print(f"  · Skipped contract for prop#{prop_id}: {e}")

    return contract_ids


def _seed_payments(c: Container, contract_ids: list[int]) -> None:
    console.print("[cyan]Seeding payments...[/cyan]")
    admin = c.user_repository.get_by_username("admin")

    for contract_id in contract_ids:
        contract = c.contract_repository.get_by_id(contract_id)
        if not contract:
            continue

        # Generate 3 months of invoices
        for month_offset in range(3):
            due = contract.start_date + timedelta(days=month_offset * 30)
            try:
                ref = c.payment_repository.get_next_reference_number()
                from domain.models.payment import Payment
                from domain.value_objects.money import Money
                payment = Payment(
                    id=None,
                    reference_number=ref,
                    contract_id=contract.id,
                    tenant_id=contract.tenant_id,
                    property_id=contract.property_id,
                    payment_type=PaymentType.RENT,
                    amount_due=contract.monthly_rent,
                    amount_paid=Money.zero(contract.monthly_rent.currency),
                    due_date=due,
                    period_start=due,
                    period_end=due + timedelta(days=30),
                )
                saved = c.payment_repository.save(payment)

                # Mark first 2 months as paid
                if month_offset < 2:
                    dto = PaymentRecordDTO(
                        amount=contract.monthly_rent.amount,
                        payment_method=PaymentMethod.BANK_TRANSFER,
                        payment_date=due + timedelta(days=2),
                        transaction_reference=f"TXN-{contract_id}-{month_offset}",
                    )
                    c.payment_service.record_payment(saved.id, dto, admin)
                    console.print(f"   Payment recorded: {saved.reference_number}")
                else:
                    console.print(f"   Pending payment: {saved.reference_number} (due {due})")

            except Exception as e:
                console.print(f"  · Payment error: {e}")


def _seed_maintenance(
    c: Container, prop_ids: list[int], tenant_ids: list[int]
) -> None:
    console.print("[cyan]Seeding maintenance requests...[/cyan]")
    admin = c.user_repository.get_by_username("admin")

    maintenance_items = [
        {
            "property_id": prop_ids[0] if prop_ids else 1,
            "tenant_id": tenant_ids[0] if tenant_ids else None,
            "category": MaintenanceCategory.HVAC,
            "priority": MaintenancePriority.HIGH,
            "title": "AC not cooling properly",
            "title_ar": "مكيف الهواء لا يبرد بشكل صحيح",
            "description": "The main AC unit in the living room stopped cooling.",
            "description_ar": "مكيف الهواء الرئيسي في غرفة المعيشة توقف عن التبريد.",
            "location_in_unit": "Living Room",
        },
        {
            "property_id": prop_ids[1] if len(prop_ids) > 1 else 1,
            "tenant_id": tenant_ids[1] if len(tenant_ids) > 1 else None,
            "category": MaintenanceCategory.PLUMBING,
            "priority": MaintenancePriority.URGENT,
            "title": "Water leak under kitchen sink",
            "title_ar": "تسريب مياه تحت حوض المطبخ",
            "description": "Water is leaking from the pipe under the kitchen sink.",
            "description_ar": "توجد مياه تتسرب من الأنبوب تحت حوض المطبخ.",
            "location_in_unit": "Kitchen",
        },
        {
            "property_id": prop_ids[2] if len(prop_ids) > 2 else 1,
            "tenant_id": tenant_ids[2] if len(tenant_ids) > 2 else None,
            "category": MaintenanceCategory.ELECTRICAL,
            "priority": MaintenancePriority.MEDIUM,
            "title": "Bedroom light fixture not working",
            "title_ar": "إضاءة غرفة النوم لا تعمل",
            "description": "The light fixture in the master bedroom stopped working.",
            "description_ar": "توقفت إضاءة غرفة النوم الرئيسية عن العمل.",
            "location_in_unit": "Master Bedroom",
        },
    ]

    for item in maintenance_items:
        try:
            dto = MaintenanceCreateDTO(**item)
            req = c.maintenance_service.create_request(dto, admin)
            console.print(
                f"   Maintenance: {req.reference_number} — {req.title[:40]}"
            )
        except Exception as e:
            console.print(f"  · Maintenance error: {e}")


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="QatariProp data seeder")
    parser.add_argument("--clear", action="store_true", help="Clear existing data")
    parser.add_argument("--minimal", action="store_true", help="Seed minimal data only")
    args = parser.parse_args()

    run_seed(clear=args.clear, minimal=args.minimal)
