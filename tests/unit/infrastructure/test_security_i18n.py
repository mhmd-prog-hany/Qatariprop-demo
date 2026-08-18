"""
tests/unit/infrastructure/test_security_i18n.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Unit tests for security (password hashing, sessions) and i18n (translator).
"""

from __future__ import annotations

import pytest

from infrastructure.i18n import Translator
from infrastructure.security import BcryptPasswordHasher, FileSessionStore

# ---------------------------------------------------------------------------
# Password Hasher Tests
# ---------------------------------------------------------------------------


class TestPasswordHasher:

    def test_hash_produces_different_value(self):
        hasher = BcryptPasswordHasher()
        hashed = hasher.hash("my_password_123")
        assert hashed != "my_password_123"
        assert len(hashed) > 20

    def test_verify_correct_password(self):
        hasher = BcryptPasswordHasher()
        hashed = hasher.hash("correct_password")
        assert hasher.verify("correct_password", hashed) is True

    def test_verify_wrong_password(self):
        hasher = BcryptPasswordHasher()
        hashed = hasher.hash("correct_password")
        assert hasher.verify("wrong_password", hashed) is False

    def test_two_hashes_of_same_password_differ(self):
        """Each hash should use a unique salt."""
        hasher = BcryptPasswordHasher()
        h1 = hasher.hash("same_password")
        h2 = hasher.hash("same_password")
        assert h1 != h2

    def test_verify_both_hashes_succeed(self):
        hasher = BcryptPasswordHasher()
        h1 = hasher.hash("same_password")
        h2 = hasher.hash("same_password")
        assert hasher.verify("same_password", h1) is True
        assert hasher.verify("same_password", h2) is True

    def test_verify_corrupted_hash_returns_false(self):
        hasher = BcryptPasswordHasher()
        assert hasher.verify("password", "not_a_valid_hash") is False

    def test_empty_password_can_be_hashed(self):
        hasher = BcryptPasswordHasher()
        hashed = hasher.hash("")
        assert hasher.verify("", hashed) is True
        assert hasher.verify("notempty", hashed) is False

    def test_unicode_password(self):
        hasher = BcryptPasswordHasher()
        password = "كلمة_المرور_العربية_123"
        hashed = hasher.hash(password)
        assert hasher.verify(password, hashed) is True
        assert hasher.verify("wrong", hashed) is False


# ---------------------------------------------------------------------------
# File Session Store Tests
# ---------------------------------------------------------------------------


class TestFileSessionStore:

    @pytest.fixture
    def store(self, tmp_path):
        return FileSessionStore(str(tmp_path / ".test_session"))

    @pytest.fixture
    def mock_user(self):
        from domain.models.enums import UserRole, UserStatus
        from domain.models.user import User
        return User(
            id=42,
            username="sessionuser",
            email="session@test.com",
            full_name="Session User",
            full_name_ar="مستخدم الجلسة",
            role=UserRole.OWNER,
            status=UserStatus.ACTIVE,
            phone="+97444000042",
        )

    def test_create_session_returns_token(self, store, mock_user):
        token = store.create(mock_user)
        assert isinstance(token, str)
        assert len(token) > 10

    def test_get_user_id_from_valid_token(self, store, mock_user):
        token = store.create(mock_user)
        user_id = store.get_user_id(token)
        assert user_id == 42

    def test_get_user_id_from_invalid_token(self, store, mock_user):
        store.create(mock_user)
        result = store.get_user_id("completely_wrong_token")
        assert result is None

    def test_revoke_session(self, store, mock_user):
        token = store.create(mock_user)
        assert store.get_user_id(token) == 42
        store.revoke(token)
        assert store.get_user_id(token) is None

    def test_is_logged_in_after_create(self, store, mock_user):
        assert not store.is_logged_in()
        store.create(mock_user)
        assert store.is_logged_in()

    def test_is_not_logged_in_after_revoke(self, store, mock_user):
        token = store.create(mock_user)
        store.revoke(token)
        assert not store.is_logged_in()

    def test_get_current_returns_tuple(self, store, mock_user):
        token = store.create(mock_user)
        current = store.get_current()
        assert current is not None
        user_id, stored_token = current
        assert user_id == 42
        assert stored_token == token

    def test_get_current_username(self, store, mock_user):
        store.create(mock_user)
        username = store.get_current_username()
        assert username == "sessionuser"

    def test_get_current_role(self, store, mock_user):
        store.create(mock_user)
        role = store.get_current_role()
        assert role == "owner"

    def test_session_persisted_to_file(self, tmp_path, mock_user):
        session_path = tmp_path / ".persist_session"
        store1 = FileSessionStore(str(session_path))
        token = store1.create(mock_user)
        assert session_path.exists()

        # Re-open from same file
        store2 = FileSessionStore(str(session_path))
        user_id = store2.get_user_id(token)
        assert user_id == 42

    def test_different_tokens_each_login(self, store, mock_user):
        t1 = store.create(mock_user)
        t2 = store.create(mock_user)  # overwrite
        assert t1 != t2


# ---------------------------------------------------------------------------
# Translator (i18n) Tests
# ---------------------------------------------------------------------------


class TestTranslator:

    def test_english_translation(self):
        t = Translator("en")
        assert t("monthly_rent") == "Monthly Rent"
        assert t("tenants") == "Tenants"
        assert t("login") == "Login"

    def test_arabic_translation(self):
        t = Translator("ar")
        assert t("monthly_rent") == "الإيجار الشهري"
        assert t("tenants") == "المستأجرون"
        assert t("login") == "تسجيل الدخول"

    def test_fallback_to_key_if_missing(self):
        t = Translator("en")
        result = t("completely_nonexistent_key_xyz")
        assert result == "completely_nonexistent_key_xyz"

    def test_locale_switch(self):
        t = Translator("en")
        assert t("properties") == "Properties"
        t.locale = "ar"
        assert t("properties") == "العقارات"

    def test_invalid_locale_raises(self):
        t = Translator("en")
        with pytest.raises(ValueError):
            t.locale = "fr"

    def test_is_arabic(self):
        t = Translator("ar")
        assert t.is_arabic() is True
        t.locale = "en"
        assert t.is_arabic() is False

    def test_direction_rtl_for_arabic(self):
        t = Translator("ar")
        assert t.dir() == "rtl"

    def test_direction_ltr_for_english(self):
        t = Translator("en")
        assert t.dir() == "ltr"

    def test_call_alias(self):
        t = Translator("en")
        assert t.t("login") == t("login") == "Login"

    def test_locale_override_per_call(self):
        t = Translator("ar")
        en_result = t("login", locale="en")
        ar_result = t("login", locale="ar")
        assert en_result == "Login"
        assert ar_result == "تسجيل الدخول"

    def test_all_keys_exist_in_both_languages(self):
        """Every English key should also be in Arabic."""
        from infrastructure.i18n import _TRANSLATIONS
        en_keys = set(_TRANSLATIONS["en"].keys())
        ar_keys = set(_TRANSLATIONS["ar"].keys())
        missing_in_ar = en_keys - ar_keys
        assert len(missing_in_ar) == 0, f"Keys missing in Arabic: {missing_in_ar}"

    def test_arabic_strings_contain_arabic_chars(self):
        """Arabic translations should contain actual Arabic characters."""
        t = Translator("ar")
        result = t("monthly_rent")
        # Check for Arabic Unicode range (U+0600-U+06FF)
        has_arabic = any('\u0600' <= c <= '\u06ff' for c in result)
        assert has_arabic, f"Expected Arabic chars in: {result}"


# ---------------------------------------------------------------------------
# Value Object Tests — Address and ContactInfo
# ---------------------------------------------------------------------------


class TestAddressValueObject:

    def test_basic_address_creation(self):
        from domain.value_objects.address import Address
        addr = Address(street="Test Street", city="Doha")
        assert addr.city == "Doha"
        assert addr.country == "Qatar"  # default

    def test_empty_street_raises(self):
        from domain.value_objects.address import Address
        with pytest.raises(ValueError):
            Address(street="", city="Doha")

    def test_one_line_english(self):
        from domain.value_objects.address import Address
        addr = Address(
            street="Street 40", zone="West Bay",
            building="Tower A", city="Doha", country="Qatar"
        )
        one_line = addr.one_line("en")
        assert "West Bay" in one_line
        assert "Doha" in one_line

    def test_one_line_arabic(self):
        from domain.value_objects.address import Address
        addr = Address(
            street="Street 40", zone="West Bay",
            street_ar="شارع 40", zone_ar="الخليج الغربي",
            city="Doha", city_ar="الدوحة", country="Qatar"
        )
        one_line = addr.one_line("ar")
        assert "الدوحة" in one_line

    def test_serialization_roundtrip(self):
        from domain.value_objects.address import Address
        addr = Address(
            street="Test St", zone="Zone A", building="B1",
            city="Doha", country="Qatar"
        )
        d = addr.to_dict()
        restored = Address.from_dict(d)
        assert restored == addr

    def test_address_is_immutable(self):
        from domain.value_objects.address import Address
        addr = Address(street="Test", city="Doha")
        with pytest.raises((AttributeError, TypeError)):
            addr.city = "Lusail"


class TestContactInfoValueObject:

    def test_valid_phone(self):
        from domain.value_objects.address import ContactInfo
        c = ContactInfo(phone="+97433001234")
        assert c.phone == "+97433001234"

    def test_local_qatar_number_normalized(self):
        from domain.value_objects.address import ContactInfo
        c = ContactInfo(phone="33001234")
        assert c.phone == "+97433001234"

    def test_invalid_email_raises(self):
        from domain.value_objects.address import ContactInfo
        with pytest.raises(ValueError):
            ContactInfo(phone="+97433001234", email="not-an-email")

    def test_valid_email(self):
        from domain.value_objects.address import ContactInfo
        c = ContactInfo(phone="+97433001234", email="user@example.com")
        assert c.email == "user@example.com"

    def test_whatsapp_falls_back_to_phone(self):
        from domain.value_objects.address import ContactInfo
        c = ContactInfo(phone="+97433001234")
        assert c.whatsapp_number == "+97433001234"

    def test_whatsapp_uses_dedicated_number(self):
        from domain.value_objects.address import ContactInfo
        c = ContactInfo(phone="+97433001234", whatsapp="+97455001234")
        assert c.whatsapp_number == "+97455001234"

    def test_has_email(self):
        from domain.value_objects.address import ContactInfo
        c1 = ContactInfo(phone="+97433001234", email="x@y.com")
        c2 = ContactInfo(phone="+97433001234")
        assert c1.has_email() is True
        assert c2.has_email() is False

    def test_contact_immutable(self):
        from domain.value_objects.address import ContactInfo
        c = ContactInfo(phone="+97433001234")
        with pytest.raises((AttributeError, TypeError)):
            c.phone = "+97455999999"
