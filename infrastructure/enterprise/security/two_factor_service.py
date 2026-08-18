"""
infrastructure/enterprise/security/two_factor_service.py
===========================================================
Enterprise 2FA Service — TOTP + Backup Codes + Device Trust.
Additive — does not modify existing auth flows.

All methods return plain dicts to avoid coupling to HTTP layer.
Uses pyotp (TOTP RFC 6238) and passlib bcrypt for backup code hashing.
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
import string
from datetime import UTC, datetime, timedelta
from typing import Optional

from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# TOTP implementation using Python stdlib + base32 (no extra dependency)
# We ship a minimal TOTP implementation so pyotp is optional.
# ---------------------------------------------------------------------------

import base64
import hmac as _hmac
import struct
import time


def _hotp(key_b32: str, counter: int) -> int:
    """RFC 4226 HOTP."""
    key = base64.b32decode(key_b32.upper())
    msg = struct.pack(">Q", counter)
    h = _hmac.new(key, msg, hashlib.sha1).digest()
    offset = h[-1] & 0x0F
    code = struct.unpack(">I", h[offset:offset + 4])[0] & 0x7FFFFFFF
    return code % 1_000_000


def _totp(key_b32: str, window: int = 0) -> int:
    """RFC 6238 TOTP — 30-second step."""
    counter = int(time.time()) // 30 + window
    return _hotp(key_b32, counter)


def generate_totp_secret() -> str:
    """Generate a new random TOTP secret (base32 encoded)."""
    raw = secrets.token_bytes(20)
    return base64.b32encode(raw).decode("utf-8")


def get_totp_uri(secret: str, username: str, issuer: str = "QatariProp") -> str:
    """Generate otpauth:// URI for QR code generation."""
    from urllib.parse import quote
    return (
        f"otpauth://totp/{quote(issuer)}:{quote(username)}"
        f"?secret={secret}&issuer={quote(issuer)}&algorithm=SHA1&digits=6&period=30"
    )


def verify_totp(secret: str, code: str, window: int = 1) -> bool:
    """
    Verify a TOTP code within ±window steps (30 sec each).
    Returns True if valid.
    """
    if not secret or not code:
        return False
    try:
        code_int = int(code.strip())
    except (ValueError, AttributeError):
        return False
    for w in range(-window, window + 1):
        if _totp(secret, w) == code_int:
            return True
    return False


# ---------------------------------------------------------------------------
# Backup Codes
# ---------------------------------------------------------------------------

def generate_backup_codes(count: int = 10) -> list[str]:
    """Generate N 8-char alphanumeric backup codes (plaintext, shown once)."""
    alphabet = string.ascii_uppercase + string.digits
    codes = []
    for _ in range(count):
        code = "".join(secrets.choice(alphabet) for _ in range(8))
        codes.append(code)
    return codes


def hash_backup_code(code: str) -> str:
    """SHA-256 hash a backup code for storage."""
    return hashlib.sha256(code.strip().upper().encode()).hexdigest()


def verify_backup_code(code: str, hashed_codes: list[str]) -> Optional[str]:
    """
    Check if code matches any stored hash.
    Returns the matched hash (so caller can remove it) or None.
    """
    h = hash_backup_code(code)
    if h in hashed_codes:
        return h
    return None


# ---------------------------------------------------------------------------
# Device Trust
# ---------------------------------------------------------------------------

def generate_device_fingerprint() -> str:
    """Generate a unique device trust token."""
    return secrets.token_urlsafe(32)


# ---------------------------------------------------------------------------
# 2FA Service
# ---------------------------------------------------------------------------

class TwoFactorService:
    """
    Manages 2FA lifecycle: enrollment, verification, backup codes,
    device trust, reset, and admin controls.
    """

    LOCK_AFTER_FAILED_ATTEMPTS = 5
    LOCK_DURATION_MINUTES = 15
    DEVICE_TRUST_DAYS = 30

    def __init__(self, session: Session) -> None:
        self._session = session

    # ------------------------------------------------------------------
    # Read helpers
    # ------------------------------------------------------------------

    def _get_settings(self, user_id: int):
        from infrastructure.database.models.enterprise_models import User2FASettingsORM
        return (
            self._session.query(User2FASettingsORM)
            .filter_by(user_id=user_id)
            .first()
        )

    def _get_or_create_settings(self, user_id: int):
        from infrastructure.database.models.enterprise_models import User2FASettingsORM
        settings = self._get_settings(user_id)
        if settings is None:
            settings = User2FASettingsORM(user_id=user_id)
            self._session.add(settings)
            self._session.flush()
        return settings

    # ------------------------------------------------------------------
    # Enrollment
    # ------------------------------------------------------------------

    def begin_totp_enrollment(self, user_id: int, username: str, company_name: str = "QatariProp") -> dict:
        """
        Step 1 of enrollment: generate secret and return QR URI.
        The secret is saved but totp_enabled remains False until confirmed.
        """
        settings = self._get_or_create_settings(user_id)
        secret = generate_totp_secret()
        settings.totp_secret = secret
        settings.totp_enabled = False
        settings.totp_confirmed_at = None
        self._session.flush()

        uri = get_totp_uri(secret, username, issuer=company_name)
        return {
            "secret": secret,
            "qr_uri": uri,
            "backup_hint": "Save your backup codes after confirming enrollment.",
        }

    def confirm_totp_enrollment(self, user_id: int, code: str) -> dict:
        """
        Step 2 of enrollment: verify the first TOTP code.
        Enables 2FA and generates backup codes.
        """
        import json
        settings = self._get_or_create_settings(user_id)

        if not settings.totp_secret:
            return {"success": False, "error": "No enrollment in progress. Begin enrollment first."}

        if not verify_totp(settings.totp_secret, code):
            return {"success": False, "error": "Invalid code. Please check your authenticator app."}

        # Generate backup codes
        plain_codes = generate_backup_codes(10)
        hashed_codes = [hash_backup_code(c) for c in plain_codes]
        settings.backup_codes_json = json.dumps(hashed_codes)
        settings.backup_codes_generated_at = datetime.now(UTC).replace(tzinfo=None)
        settings.backup_codes_used_count = 0
        settings.totp_enabled = True
        settings.totp_confirmed_at = datetime.now(UTC).replace(tzinfo=None)
        settings.failed_attempts = 0
        settings.locked_until = None
        self._session.flush()

        logger.info("2FA TOTP enrollment confirmed for user_id=%s", user_id)

        return {
            "success": True,
            "backup_codes": plain_codes,
            "message": "Two-factor authentication enabled. Save your backup codes in a safe place.",
        }

    # ------------------------------------------------------------------
    # Verification
    # ------------------------------------------------------------------

    def verify_2fa(self, user_id: int, code: str) -> dict:
        """
        Verify a TOTP code or backup code for login.
        Returns {"success": True/False, "used_backup": bool, "error": str}
        """
        import json
        settings = self._get_settings(user_id)
        if settings is None or not settings.totp_enabled:
            return {"success": False, "error": "2FA is not enabled for this user."}

        # Check lock
        if settings.is_locked:
            unlock_in = int((settings.locked_until - datetime.now(UTC).replace(tzinfo=None)).total_seconds() / 60)
            return {"success": False, "error": f"Account locked. Try again in {unlock_in} minutes."}

        # Try TOTP first
        if verify_totp(settings.totp_secret, code):
            settings.failed_attempts = 0
            settings.last_2fa_at = datetime.now(UTC).replace(tzinfo=None)
            self._session.flush()
            return {"success": True, "used_backup": False}

        # Try backup code
        try:
            stored_hashes: list[str] = json.loads(settings.backup_codes_json)
        except Exception:
            stored_hashes = []

        matched = verify_backup_code(code, stored_hashes)
        if matched:
            stored_hashes.remove(matched)
            settings.backup_codes_json = json.dumps(stored_hashes)
            settings.backup_codes_used_count += 1
            settings.last_2fa_at = datetime.now(UTC).replace(tzinfo=None)
            settings.failed_attempts = 0
            self._session.flush()
            remaining = len(stored_hashes)
            return {
                "success": True,
                "used_backup": True,
                "backup_codes_remaining": remaining,
                "warning": f"Backup code used. {remaining} remaining." if remaining < 3 else None,
            }

        # Failed
        settings.failed_attempts += 1
        if settings.failed_attempts >= self.LOCK_AFTER_FAILED_ATTEMPTS:
            settings.locked_until = (
                datetime.now(UTC).replace(tzinfo=None)
                + timedelta(minutes=self.LOCK_DURATION_MINUTES)
            )
            logger.warning("2FA locked for user_id=%s after %d failed attempts", user_id, settings.failed_attempts)
        self._session.flush()

        return {"success": False, "error": "Invalid code.", "attempts_remaining": max(0, self.LOCK_AFTER_FAILED_ATTEMPTS - settings.failed_attempts)}

    # ------------------------------------------------------------------
    # Backup code regeneration
    # ------------------------------------------------------------------

    def regenerate_backup_codes(self, user_id: int, totp_code: str) -> dict:
        """Regenerate backup codes (requires current TOTP to confirm)."""
        import json
        settings = self._get_settings(user_id)
        if settings is None or not settings.totp_enabled:
            return {"success": False, "error": "2FA is not enabled."}

        if not verify_totp(settings.totp_secret, totp_code):
            return {"success": False, "error": "Invalid TOTP code."}

        plain_codes = generate_backup_codes(10)
        hashed_codes = [hash_backup_code(c) for c in plain_codes]
        settings.backup_codes_json = json.dumps(hashed_codes)
        settings.backup_codes_generated_at = datetime.now(UTC).replace(tzinfo=None)
        settings.backup_codes_used_count = 0
        self._session.flush()

        return {"success": True, "backup_codes": plain_codes}

    # ------------------------------------------------------------------
    # Disable 2FA
    # ------------------------------------------------------------------

    def disable_2fa(self, user_id: int, totp_code: str) -> dict:
        """Disable 2FA for a user (requires current TOTP to confirm)."""
        settings = self._get_settings(user_id)
        if settings is None or not settings.totp_enabled:
            return {"success": False, "error": "2FA is not currently enabled."}

        if not verify_totp(settings.totp_secret, totp_code):
            return {"success": False, "error": "Invalid TOTP code."}

        settings.totp_enabled = False
        settings.totp_secret = ""
        settings.backup_codes_json = "[]"
        settings.totp_confirmed_at = None
        self._session.flush()

        # Revoke all trusted devices
        self._revoke_all_trusted_devices(user_id)

        logger.info("2FA disabled for user_id=%s", user_id)
        return {"success": True, "message": "Two-factor authentication has been disabled."}

    # ------------------------------------------------------------------
    # Admin controls
    # ------------------------------------------------------------------

    def admin_enforce_2fa(self, user_id: int, admin_user_id: int) -> dict:
        """Admin forces 2FA enrollment for a user."""
        settings = self._get_or_create_settings(user_id)
        settings.enforce_2fa = True
        settings.admin_enforced_at = datetime.now(UTC).replace(tzinfo=None)
        self._session.flush()
        return {"success": True, "message": f"2FA enrollment required for user_id={user_id}"}

    def admin_reset_2fa(self, user_id: int, admin_user_id: int) -> dict:
        """Admin resets 2FA for a user (e.g. lost device)."""
        settings = self._get_settings(user_id)
        if settings is None:
            return {"success": False, "error": "User has no 2FA settings."}

        settings.totp_enabled = False
        settings.totp_secret = ""
        settings.backup_codes_json = "[]"
        settings.totp_confirmed_at = None
        settings.failed_attempts = 0
        settings.locked_until = None
        self._session.flush()
        self._revoke_all_trusted_devices(user_id)

        logger.info("2FA reset by admin_id=%s for user_id=%s", admin_user_id, user_id)
        return {"success": True, "message": "2FA has been reset. User must re-enroll."}

    def admin_unlock_2fa(self, user_id: int) -> dict:
        """Admin clears 2FA lockout for a user."""
        settings = self._get_settings(user_id)
        if settings is None:
            return {"success": False, "error": "No 2FA settings found."}
        settings.failed_attempts = 0
        settings.locked_until = None
        self._session.flush()
        return {"success": True}

    # ------------------------------------------------------------------
    # Device Trust
    # ------------------------------------------------------------------

    def trust_device(
        self,
        user_id: int,
        device_name: str = "",
        browser: str = "",
        os: str = "",
        ip_address: str = "",
    ) -> str:
        """Trust a device — returns fingerprint token to store as cookie."""
        from infrastructure.database.models.enterprise_models import UserTrustedDeviceORM
        fingerprint = generate_device_fingerprint()
        device = UserTrustedDeviceORM(
            user_id=user_id,
            device_fingerprint=fingerprint,
            device_name=device_name or f"{browser} on {os}",
            device_type="browser",
            browser=browser,
            os=os,
            ip_address=ip_address,
            trusted_at=datetime.now(UTC).replace(tzinfo=None),
            last_seen_at=datetime.now(UTC).replace(tzinfo=None),
            expires_at=(
                datetime.now(UTC).replace(tzinfo=None)
                + timedelta(days=self.DEVICE_TRUST_DAYS)
            ),
        )
        self._session.add(device)
        self._session.flush()
        return fingerprint

    def is_device_trusted(self, user_id: int, fingerprint: str) -> bool:
        """Return True if the fingerprint is a valid trusted device for user."""
        from infrastructure.database.models.enterprise_models import UserTrustedDeviceORM
        device = (
            self._session.query(UserTrustedDeviceORM)
            .filter_by(user_id=user_id, device_fingerprint=fingerprint)
            .first()
        )
        if device is None:
            return False
        # Update last seen
        device.last_seen_at = datetime.now(UTC).replace(tzinfo=None)
        self._session.flush()
        return device.is_valid

    def get_trusted_devices(self, user_id: int) -> list[dict]:
        from infrastructure.database.models.enterprise_models import UserTrustedDeviceORM
        devices = (
            self._session.query(UserTrustedDeviceORM)
            .filter_by(user_id=user_id)
            .filter(UserTrustedDeviceORM.is_revoked.is_(False))
            .all()
        )
        return [
            {
                "id": d.id,
                "device_name": d.device_name,
                "browser": d.browser,
                "os": d.os,
                "ip_address": d.ip_address,
                "trusted_at": d.trusted_at.isoformat() if d.trusted_at else None,
                "last_seen_at": d.last_seen_at.isoformat() if d.last_seen_at else None,
                "expires_at": d.expires_at.isoformat() if d.expires_at else None,
                "is_expired": d.is_expired,
            }
            for d in devices
        ]

    def revoke_trusted_device(self, user_id: int, device_id: int) -> bool:
        from infrastructure.database.models.enterprise_models import UserTrustedDeviceORM
        device = (
            self._session.query(UserTrustedDeviceORM)
            .filter_by(id=device_id, user_id=user_id)
            .first()
        )
        if device is None:
            return False
        device.is_revoked = True
        device.revoked_at = datetime.now(UTC).replace(tzinfo=None)
        self._session.flush()
        return True

    def _revoke_all_trusted_devices(self, user_id: int) -> None:
        from infrastructure.database.models.enterprise_models import UserTrustedDeviceORM
        now = datetime.now(UTC).replace(tzinfo=None)
        (
            self._session.query(UserTrustedDeviceORM)
            .filter_by(user_id=user_id, is_revoked=False)
            .update({"is_revoked": True, "revoked_at": now})
        )
        self._session.flush()

    # ------------------------------------------------------------------
    # Status
    # ------------------------------------------------------------------

    def get_2fa_status(self, user_id: int) -> dict:
        """Return current 2FA status for a user."""
        import json
        settings = self._get_settings(user_id)
        if settings is None:
            return {
                "enabled": False,
                "enforced": False,
                "backup_codes_count": 0,
                "last_used": None,
            }
        try:
            codes = json.loads(settings.backup_codes_json)
        except Exception:
            codes = []
        return {
            "enabled": settings.totp_enabled,
            "confirmed_at": settings.totp_confirmed_at.isoformat() if settings.totp_confirmed_at else None,
            "enforced": settings.enforce_2fa,
            "backup_codes_count": len(codes),
            "backup_codes_used": settings.backup_codes_used_count,
            "last_used": settings.last_2fa_at.isoformat() if settings.last_2fa_at else None,
            "is_locked": settings.is_locked,
            "failed_attempts": settings.failed_attempts,
        }
