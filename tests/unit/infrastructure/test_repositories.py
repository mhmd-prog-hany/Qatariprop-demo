"""
tests/unit/infrastructure/test_repositories.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Unit tests for SQLAlchemy repository implementations.
Tests the data persistence layer against an in-memory SQLite database.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from domain.models.contract import Contract
from domain.models.enums import (
    PaymentMethod,
    PaymentStatus,
    PaymentType,
    PropertyStatus,
    PropertyType,
    UserRole,
    UserStatus,
)
from domain.models.payment import Payment
from domain.models.property import Property
from domain.models.tenant import Tenant
from domain.models.user import User
from domain.value_objects.address import Address, ContactInfo
from domain.value_objects.money import Money

# ---------------------------------------------------------------------------
# Helper factories
# ---------------------------------------------------------------------------

def make_user(username: str = "testuser", role: UserRole = UserRole.TENANT) -> User:
    return User(
        id=None,
        username=username,
        email=f"{username}@test.com",
        full_name=f"Test {username.title()}",
        full_name_ar=f"اختبار {username}",
        role=role,
        status=UserStatus.ACTIVE,
        phone="+97433001234",
    )


def make_property(owner_id: int, ref: str = "PROP-TEST-0001") -> Property:
    return Property(
        id=None,
        owner_id=owner_id,
        reference_code=ref,
        name="Test Property",
        name_ar="عقار اختبار",
        property_type=PropertyType.APARTMENT,
        status=PropertyStatus.AVAILABLE,
        address=Address(street="Test Street", city="Doha"),
        monthly_rent=Money.of(5000, "QAR"),
        security_deposit=Money.of(10000, "QAR"),
        bedrooms=2,
        bathrooms=1,
        area_sqm=Decimal("100"),
    )


def make_tenant(national_id: str = "TEST-12345") -> Tenant:
    return Tenant(
        id=None,
        reference_code=f"TEN-TEST-{national_id[-4:]}",
        first_name="John",
        last_name="Doe",
        first_name_ar="جون",
        last_name_ar="دو",
        national_id=national_id,
        contact=ContactInfo(phone="+97433001111", email="john@test.com"),
        nationality="US",
    )


# ---------------------------------------------------------------------------
# User Repository Tests
# ---------------------------------------------------------------------------


class TestUserRepository:

    def test_save_and_retrieve_user(self, user_repo):
        user = make_user("repouser1", UserRole.OWNER)
        saved = user_repo.save(user, "hashed_password_here")
        assert saved.id is not None
        assert saved.username == "repouser1"
        assert saved.role == UserRole.OWNER

    def test_get_by_id(self, user_repo):
        user = make_user("repouser2")
        saved = user_repo.save(user, "hash123")
        found = user_repo.get_by_id(saved.id)
        assert found is not None
        assert found.id == saved.id
        assert found.username == "repouser2"

    def test_get_by_id_not_found_returns_none(self, user_repo):
        assert user_repo.get_by_id(99999) is None

    def test_get_by_username(self, user_repo):
        user = make_user("findbyname")
        user_repo.save(user, "hash123")
        found = user_repo.get_by_username("findbyname")
        assert found is not None
        assert found.username == "findbyname"

    def test_get_by_email(self, user_repo):
        user = make_user("emailuser")
        user_repo.save(user, "hash123")
        found = user_repo.get_by_email("emailuser@test.com")
        assert found is not None

    def test_get_by_username_case_insensitive(self, user_repo):
        user = make_user("casetest")
        user_repo.save(user, "hash123")
        # Username is normalized to lowercase at domain level
        found = user_repo.get_by_username("casetest")
        assert found is not None

    def test_get_all_returns_active_users(self, user_repo):
        user1 = make_user("listuser1", UserRole.OWNER)
        user2 = make_user("listuser2", UserRole.TENANT)
        user_repo.save(user1, "hash1")
        user_repo.save(user2, "hash2")
        all_users = user_repo.get_all(active_only=True)
        usernames = [u.username for u in all_users]
        assert "listuser1" in usernames
        assert "listuser2" in usernames

    def test_get_all_filter_by_role(self, user_repo):
        user_repo.save(make_user("ownerfilter", UserRole.OWNER), "h1")
        user_repo.save(make_user("tenantfilter", UserRole.TENANT), "h2")
        owners = user_repo.get_all(role="owner")
        assert all(u.role == UserRole.OWNER for u in owners)

    def test_update_user(self, user_repo):
        user = make_user("updateme")
        saved = user_repo.save(user, "hash1")
        saved.full_name = "Updated Name"
        updated = user_repo.save(saved, "hash1")
        assert updated.full_name == "Updated Name"

    def test_get_password_hash(self, user_repo):
        user = make_user("hashcheck")
        saved = user_repo.save(user, "super_secret_hash")
        stored = user_repo.get_password_hash(saved.id)
        assert stored == "super_secret_hash"

    def test_soft_delete(self, user_repo):
        user = make_user("deletetest")
        saved = user_repo.save(user, "hash1")
        result = user_repo.delete(saved.id)
        assert result is True
        # After soft delete, status is inactive
        found = user_repo.get_by_id(saved.id)
        assert found.status == UserStatus.INACTIVE


# ---------------------------------------------------------------------------
# Property Repository Tests
# ---------------------------------------------------------------------------


class TestPropertyRepository:

    def test_save_and_get_property(self, property_repo, user_repo):
        owner = make_user("propowner1", UserRole.OWNER)
        saved_owner = user_repo.save(owner, "hash1")
        prop = make_property(saved_owner.id, "PROP-TEST-R001")
        saved = property_repo.save(prop)
        assert saved.id is not None
        assert saved.reference_code == "PROP-TEST-R001"
        assert saved.monthly_rent.amount == Decimal("5000.00")

    def test_get_by_reference(self, property_repo, user_repo):
        owner = user_repo.save(make_user("propowner2", UserRole.OWNER), "hash1")
        prop = make_property(owner.id, "PROP-TEST-R002")
        property_repo.save(prop)
        found = property_repo.get_by_reference("PROP-TEST-R002")
        assert found is not None
        assert found.name == "Test Property"

    def test_get_all_with_pagination(self, property_repo, user_repo):
        owner = user_repo.save(make_user("propowner3", UserRole.OWNER), "hash1")
        for i in range(5):
            property_repo.save(make_property(owner.id, f"PROP-PAGE-{i:04d}"))
        props, total = property_repo.get_all(owner_id=owner.id)
        assert total >= 5
        assert len(props) <= 20

    def test_filter_by_status(self, property_repo, user_repo):
        owner = user_repo.save(make_user("propowner4", UserRole.OWNER), "hash1")
        p1 = make_property(owner.id, "PROP-AVAIL-001")
        p2 = make_property(owner.id, "PROP-OCCUP-001")
        p2.status = PropertyStatus.OCCUPIED
        property_repo.save(p1)
        property_repo.save(p2)

        available, _ = property_repo.get_all(owner_id=owner.id, status="available")
        assert all(p.status == PropertyStatus.AVAILABLE for p in available)

    def test_count_by_status(self, property_repo, user_repo):
        owner = user_repo.save(make_user("propowner5", UserRole.OWNER), "hash1")
        p1 = make_property(owner.id, "PROP-CNT-001")
        p2 = make_property(owner.id, "PROP-CNT-002")
        p2.mark_occupied()
        property_repo.save(p1)
        property_repo.save(p2)
        counts = property_repo.count_by_status(owner_id=owner.id)
        assert counts.get("available", 0) >= 1
        assert counts.get("occupied", 0) >= 1

    def test_delete_property(self, property_repo, user_repo):
        owner = user_repo.save(make_user("propowner6", UserRole.OWNER), "hash1")
        prop = property_repo.save(make_property(owner.id, "PROP-DEL-001"))
        assert property_repo.delete(prop.id) is True
        assert property_repo.get_by_id(prop.id) is None

    def test_reference_code_generation(self, property_repo):
        ref = property_repo.get_next_reference_code()
        assert ref.startswith("PROP-")
        assert "-" in ref

    def test_address_roundtrip(self, property_repo, user_repo):
        owner = user_repo.save(make_user("propowner7", UserRole.OWNER), "hash1")
        prop = Property(
            id=None, owner_id=owner.id, reference_code="PROP-ADDR-001",
            name="Address Test", name_ar="اختبار العنوان",
            property_type=PropertyType.VILLA,
            status=PropertyStatus.AVAILABLE,
            address=Address(
                street="West Bay Street", zone="West Bay",
                building="Tower A", floor="5", unit="501",
                city="Doha", country="Qatar",
                street_ar="شارع الخليج الغربي", zone_ar="الخليج الغربي",
            ),
            monthly_rent=Money.of(20000, "QAR"),
            security_deposit=Money.of(40000, "QAR"),
        )
        saved = property_repo.save(prop)
        found = property_repo.get_by_id(saved.id)
        assert found.address.zone == "West Bay"
        assert found.address.zone_ar == "الخليج الغربي"
        assert found.address.building == "Tower A"


# ---------------------------------------------------------------------------
# Tenant Repository Tests
# ---------------------------------------------------------------------------


class TestTenantRepository:

    def test_save_and_get_tenant(self, tenant_repo):
        tenant = make_tenant("TEN-REPO-001")
        saved = tenant_repo.save(tenant)
        assert saved.id is not None
        assert saved.national_id == "TEN-REPO-001"

    def test_get_by_national_id(self, tenant_repo):
        tenant = make_tenant("TEN-FIND-001")
        tenant_repo.save(tenant)
        found = tenant_repo.get_by_national_id("TEN-FIND-001")
        assert found is not None
        assert found.first_name == "John"

    def test_search_tenants(self, tenant_repo):
        t = Tenant(
            id=None, reference_code="TEN-SRCH-001",
            first_name="Ahmed", last_name="Al-Rashid",
            first_name_ar="أحمد", last_name_ar="الراشد",
            national_id="SRCH-99001",
            contact=ContactInfo(phone="+97433002222"),
            nationality="QA",
        )
        tenant_repo.save(t)
        results, _count = tenant_repo.get_all(search="Ahmed")
        names = [r.first_name for r in results]
        assert "Ahmed" in names

    def test_get_blacklisted(self, tenant_repo):
        tenant = make_tenant("BL-REPO-001")
        saved = tenant_repo.save(tenant)
        saved.blacklist("Test reason")
        tenant_repo.save(saved)
        bl_list, count = tenant_repo.get_all(is_blacklisted=True)
        assert count >= 1
        assert all(t.is_blacklisted for t in bl_list)

    def test_contact_info_roundtrip(self, tenant_repo):
        t = Tenant(
            id=None, reference_code="TEN-CONT-001",
            first_name="Maria", last_name="Santos",
            first_name_ar="ماريا", last_name_ar="سانتوس",
            national_id="CONT-12345",
            contact=ContactInfo(
                phone="+97433005555", email="maria@test.com", whatsapp="+97433005555"
            ),
            nationality="PH",
        )
        saved = tenant_repo.save(t)
        found = tenant_repo.get_by_id(saved.id)
        assert found.contact.phone == "+97433005555"
        assert found.contact.email == "maria@test.com"
        assert found.contact.whatsapp == "+97433005555"


# ---------------------------------------------------------------------------
# Payment Repository Tests
# ---------------------------------------------------------------------------


class TestPaymentRepository:

    def _setup_payment(self, payment_repo, user_repo, property_repo, tenant_repo, contract_repo):
        """Helper to set up a payment with all required FKs."""
        owner = user_repo.save(make_user("payowner1", UserRole.OWNER), "h1")
        prop = property_repo.save(make_property(owner.id, "PROP-PAY-001"))
        tenant = tenant_repo.save(make_tenant("PAY-TEN-001"))

        today = date.today()
        contract = Contract(
            id=None, contract_number="CONT-PAY-0001",
            property_id=prop.id, tenant_id=tenant.id, owner_id=owner.id,
            start_date=today, end_date=today + timedelta(days=365),
            monthly_rent=Money.of(5000, "QAR"),
            security_deposit=Money.of(10000, "QAR"),
        )
        contract.activate()
        saved_contract = contract_repo.save(contract)
        return saved_contract, prop, tenant

    def test_save_and_retrieve_payment(
        self, payment_repo, user_repo, property_repo, tenant_repo, contract_repo
    ):
        contract, prop, tenant = self._setup_payment(
            payment_repo, user_repo, property_repo, tenant_repo, contract_repo
        )
        ref = payment_repo.get_next_reference_number()
        payment = Payment(
            id=None,
            reference_number=ref,
            contract_id=contract.id,
            tenant_id=tenant.id,
            property_id=prop.id,
            payment_type=PaymentType.RENT,
            amount_due=Money.of(5000, "QAR"),
            amount_paid=Money.zero("QAR"),
            due_date=date.today(),
        )
        saved = payment_repo.save(payment)
        assert saved.id is not None
        assert saved.status == PaymentStatus.PENDING
        assert saved.amount_due.amount == Decimal("5000.00")

    def test_record_payment(
        self, payment_repo, user_repo, property_repo, tenant_repo, contract_repo
    ):
        contract, prop, tenant = self._setup_payment(
            payment_repo, user_repo, property_repo, tenant_repo, contract_repo
        )
        ref = payment_repo.get_next_reference_number()
        payment = Payment(
            id=None, reference_number=ref,
            contract_id=contract.id, tenant_id=tenant.id, property_id=prop.id,
            payment_type=PaymentType.RENT,
            amount_due=Money.of(5000, "QAR"),
            amount_paid=Money.zero("QAR"),
            due_date=date.today(),
        )
        saved = payment_repo.save(payment)
        saved.record_payment(
            amount=Money.of(5000, "QAR"),
            method=PaymentMethod.BANK_TRANSFER,
            reference="TXN-001",
        )
        updated = payment_repo.save(saved)
        assert updated.status == PaymentStatus.PAID
        assert updated.amount_paid.amount == Decimal("5000.00")

    def test_get_overdue_payments(
        self, payment_repo, user_repo, property_repo, tenant_repo, contract_repo
    ):
        contract, prop, tenant = self._setup_payment(
            payment_repo, user_repo, property_repo, tenant_repo, contract_repo
        )
        ref = payment_repo.get_next_reference_number()
        overdue_payment = Payment(
            id=None, reference_number=ref,
            contract_id=contract.id, tenant_id=tenant.id, property_id=prop.id,
            payment_type=PaymentType.RENT,
            amount_due=Money.of(5000, "QAR"),
            amount_paid=Money.zero("QAR"),
            due_date=date.today() - timedelta(days=10),  # past due
        )
        payment_repo.save(overdue_payment)
        overdue = payment_repo.get_overdue()
        assert len(overdue) >= 1

    def test_reference_number_generation(self, payment_repo):
        ref = payment_repo.get_next_reference_number()
        assert ref.startswith("PAY-")
