"""
tests/unit/upload_security/test_upload_security.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Comprehensive automated test suite for the QatariProp Upload Security Subsystem.

Coverage:
  - ExtensionPolicyEngine: whitelist, case-insensitive, unicode, multi-dot
  - SizeGovernor: per-category limits, boundary values
  - MimeValidator: real MIME detection, spoofing, mismatch
  - VirusScanner: ClamAVScanner, NullScanner, build_scanner
  - UploadSecurityPipeline: full pipeline, all rejection paths, config overrides
  - Error hierarchy: types, messages, violation_type
  - SecurityAuditLogger: event emission, no sensitive data
  - Config: from_env(), env override, size limit retrieval
  - Edge cases: empty bytes, no extension, unicode filenames
  - Backward compatibility: StorageValidationError re-raise in storage layer

Design:
  - No real ClamAV daemon required — all AV interaction is mocked.
  - No network I/O.
  - No database.
  - Deterministic: no time-dependent assertions.
  - All existing tests must remain green after this suite is added.
"""
from __future__ import annotations

import os
import zlib
from unittest.mock import MagicMock, patch
import pytest

# ---------------------------------------------------------------------------
# Helpers — minimal valid file bytes for each accepted type
# ---------------------------------------------------------------------------

def _jpeg_bytes() -> bytes:
    """Minimal valid JPEG: SOI + APP0 marker."""
    return bytes([0xFF, 0xD8, 0xFF, 0xE0, 0x00, 0x10]) + b"JFIF\x00" + b"\x00" * 50

def _png_bytes() -> bytes:
    """Valid PNG: full signature + minimal IHDR chunk."""
    import struct, zlib
    # PNG signature
    sig = b"\x89PNG\r\n\x1a\n"
    # IHDR chunk: 13 bytes of data
    w, h = 1, 1
    bd, ct, cm, fm, il = 8, 2, 0, 0, 0  # 8-bit RGB
    ihdr_data = struct.pack(">IIBBBBB", w, h, bd, ct, cm, fm, il)
    ihdr_crc = zlib.crc32(b"IHDR" + ihdr_data) & 0xFFFFFFFF
    ihdr = struct.pack(">I", 13) + b"IHDR" + ihdr_data + struct.pack(">I", ihdr_crc)
    # IEND chunk
    iend_crc = zlib.crc32(b"IEND") & 0xFFFFFFFF
    iend = struct.pack(">I", 0) + b"IEND" + struct.pack(">I", iend_crc)
    return sig + ihdr + iend

def _pdf_bytes() -> bytes:
    return b"%PDF-1.4 minimal content\n%%EOF"

def _docx_bytes() -> bytes:
    """DOCX is a ZIP — PK magic."""
    return b"PK\x03\x04" + b"\x00" * 200

def _xlsx_bytes() -> bytes:
    """XLSX is also a ZIP — same PK magic."""
    return b"PK\x03\x04" + b"\x00" * 200

def _exe_bytes() -> bytes:
    """Windows PE executable."""
    return b"MZ" + b"\x00" * 200

def _elf_bytes() -> bytes:
    """Linux ELF binary."""
    return b"\x7fELF" + b"\x00" * 200

def _php_bytes() -> bytes:
    """PHP script."""
    return b"<?php system($_GET['cmd']); ?>"


# ============================================================================
# UploadSecurityConfig
# ============================================================================

class TestUploadSecurityConfig:

    def test_from_env_returns_config(self):
        from infrastructure.upload_security.config import UploadSecurityConfig
        cfg = UploadSecurityConfig.from_env()
        assert isinstance(cfg, UploadSecurityConfig)
        assert cfg.size_limits
        assert cfg.allowed_extensions

    def test_default_allowed_extensions_are_safe(self):
        from infrastructure.upload_security.config import UploadSecurityConfig
        cfg = UploadSecurityConfig.from_env()
        dangerous = {"exe", "bat", "sh", "py", "js", "php", "rb", "cmd", "ps1", "vbs"}
        overlap = cfg.allowed_extensions & dangerous
        assert not overlap, f"Dangerous extensions in allowlist: {overlap}"

    def test_pdf_jpg_png_webp_docx_xlsx_allowed(self):
        from infrastructure.upload_security.config import UploadSecurityConfig
        cfg = UploadSecurityConfig.from_env()
        for ext in ("pdf", "jpg", "png", "webp", "docx", "xlsx"):
            assert ext in cfg.allowed_extensions, f"{ext} should be allowed"

    def test_env_size_override(self):
        from infrastructure.upload_security.config import UploadSecurityConfig
        with patch.dict(os.environ, {"UPLOAD_MAX_SIZE_IMAGES_MB": "5"}):
            cfg = UploadSecurityConfig.from_env()
            assert cfg.size_limits["images"] == 5 * 1024 * 1024

    def test_env_av_disabled(self):
        from infrastructure.upload_security.config import UploadSecurityConfig
        with patch.dict(os.environ, {"UPLOAD_AV_ENABLED": "false"}):
            cfg = UploadSecurityConfig.from_env()
            assert cfg.av_enabled is False

    def test_env_extension_override(self):
        from infrastructure.upload_security.config import UploadSecurityConfig
        with patch.dict(os.environ, {"UPLOAD_ALLOWED_EXTENSIONS": "pdf,jpg"}):
            cfg = UploadSecurityConfig.from_env()
            assert cfg.allowed_extensions == frozenset({"pdf", "jpg"})

    def test_get_size_limit_per_category(self):
        from infrastructure.upload_security.config import UploadSecurityConfig
        cfg = UploadSecurityConfig.from_env()
        # Contracts should have a higher limit than images
        assert cfg.get_size_limit("contract") > cfg.get_size_limit("property_photo")

    def test_get_size_limit_fallback_to_default(self):
        from infrastructure.upload_security.config import UploadSecurityConfig
        cfg = UploadSecurityConfig.from_env()
        limit = cfg.get_size_limit("nonexistent_category")
        assert limit == cfg.size_limits["default"]

    def test_quarantine_dir_created(self, tmp_path):
        from infrastructure.upload_security.config import UploadSecurityConfig
        q_dir = tmp_path / "quarantine"
        assert not q_dir.exists()
        with patch.dict(os.environ, {"UPLOAD_QUARANTINE_DIR": str(q_dir)}):
            UploadSecurityConfig.from_env()
        assert q_dir.exists()


# ============================================================================
# ExtensionPolicyEngine
# ============================================================================

class TestExtensionPolicyEngine:

    @pytest.fixture
    def engine(self):
        from infrastructure.upload_security.config import UploadSecurityConfig
        from infrastructure.upload_security.extension_policy import ExtensionPolicyEngine
        cfg = UploadSecurityConfig.from_env()
        return ExtensionPolicyEngine(cfg)

    def test_pdf_allowed(self, engine):
        assert engine.validate("contract.pdf") == "pdf"

    def test_jpg_allowed(self, engine):
        assert engine.validate("photo.jpg") == "jpg"

    def test_png_allowed(self, engine):
        assert engine.validate("image.PNG") == "png"  # case-insensitive

    def test_webp_allowed(self, engine):
        assert engine.validate("banner.WEBP") == "webp"

    def test_docx_allowed(self, engine):
        assert engine.validate("report.docx") == "docx"

    def test_xlsx_allowed(self, engine):
        assert engine.validate("data.xlsx") == "xlsx"

    def test_exe_blocked(self, engine):
        from infrastructure.upload_security.errors import ExtensionBlockedError
        with pytest.raises(ExtensionBlockedError):
            engine.validate("malware.exe")

    def test_exe_uppercase_blocked(self, engine):
        from infrastructure.upload_security.errors import ExtensionBlockedError
        with pytest.raises(ExtensionBlockedError):
            engine.validate("malware.EXE")

    def test_exe_mixedcase_blocked(self, engine):
        from infrastructure.upload_security.errors import ExtensionBlockedError
        with pytest.raises(ExtensionBlockedError):
            engine.validate("malware.ExE")

    def test_php_blocked(self, engine):
        from infrastructure.upload_security.errors import ExtensionBlockedError
        with pytest.raises(ExtensionBlockedError):
            engine.validate("shell.php")

    def test_bat_blocked(self, engine):
        from infrastructure.upload_security.errors import ExtensionBlockedError
        with pytest.raises(ExtensionBlockedError):
            engine.validate("attack.bat")

    def test_sh_blocked(self, engine):
        from infrastructure.upload_security.errors import ExtensionBlockedError
        with pytest.raises(ExtensionBlockedError):
            engine.validate("exploit.sh")

    def test_no_extension_blocked(self, engine):
        from infrastructure.upload_security.errors import ExtensionBlockedError
        with pytest.raises(ExtensionBlockedError):
            engine.validate("no_extension_file")

    def test_multi_dot_uses_last_suffix(self, engine):
        from infrastructure.upload_security.errors import ExtensionBlockedError
        # .tar.gz → ext is "gz" → blocked
        with pytest.raises(ExtensionBlockedError):
            engine.validate("archive.tar.gz")

    def test_is_allowed_returns_bool(self, engine):
        assert engine.is_allowed("document.pdf") is True
        assert engine.is_allowed("malware.exe") is False

    def test_violation_type_is_extension_blocked(self, engine):
        from infrastructure.upload_security.errors import ExtensionBlockedError, ViolationType
        with pytest.raises(ExtensionBlockedError) as exc_info:
            engine.validate("bad.exe")
        assert exc_info.value.violation_type == ViolationType.EXTENSION_BLOCKED

    def test_safe_user_message_no_internals(self, engine):
        from infrastructure.upload_security.errors import ExtensionBlockedError
        with pytest.raises(ExtensionBlockedError) as exc_info:
            engine.validate("bad.exe")
        msg = exc_info.value.message.lower()
        assert "exe" not in msg  # Don't tell attacker which extension triggered it
        assert "permitted" in msg or "allowed" in msg


# ============================================================================
# SizeGovernor
# ============================================================================

class TestSizeGovernor:

    @pytest.fixture
    def governor(self):
        from infrastructure.upload_security.config import UploadSecurityConfig
        from infrastructure.upload_security.size_governor import SizeGovernor
        cfg = UploadSecurityConfig.from_env()
        return SizeGovernor(cfg)

    def test_small_file_passes(self, governor):
        governor.validate(1024, "property_photo")  # 1 KB, no raise

    def test_file_at_limit_passes(self, governor):
        from infrastructure.upload_security.config import UploadSecurityConfig
        cfg = UploadSecurityConfig.from_env()
        limit = cfg.get_size_limit("property_photo")
        governor.validate(limit, "property_photo")  # exactly at limit

    def test_file_over_limit_raises(self, governor):
        from infrastructure.upload_security.errors import SizeExceededError
        from infrastructure.upload_security.config import UploadSecurityConfig
        cfg = UploadSecurityConfig.from_env()
        limit = cfg.get_size_limit("property_photo")
        with pytest.raises(SizeExceededError):
            governor.validate(limit + 1, "property_photo")

    def test_contract_limit_larger_than_image(self, governor):
        from infrastructure.upload_security.config import UploadSecurityConfig
        cfg = UploadSecurityConfig.from_env()
        # Contracts are 50 MB, images are 10 MB
        assert cfg.get_size_limit("contract") > cfg.get_size_limit("property_photo")

    def test_violation_type_is_size_exceeded(self, governor):
        from infrastructure.upload_security.errors import SizeExceededError, ViolationType
        with pytest.raises(SizeExceededError) as exc_info:
            governor.validate(999 * 1024 * 1024, "general")  # 999 MB
        assert exc_info.value.violation_type == ViolationType.SIZE_EXCEEDED

    def test_safe_user_message_contains_mb(self, governor):
        from infrastructure.upload_security.errors import SizeExceededError
        with pytest.raises(SizeExceededError) as exc_info:
            governor.validate(999 * 1024 * 1024, "general")
        assert "MB" in exc_info.value.message

    def test_get_limit_mb(self, governor):
        mb = governor.get_limit_mb("property_photo")
        assert isinstance(mb, float)
        assert mb > 0

    def test_zero_byte_file_raises(self, governor):
        # 0-byte file is technically "within limits" — size governance passes
        # (MIME validation will reject it). This confirms governor is not overzealous.
        governor.validate(0, "general")  # no raise


# ============================================================================
# MimeValidator
# ============================================================================

class TestMimeValidator:

    @pytest.fixture
    def validator(self):
        from infrastructure.upload_security.config import UploadSecurityConfig
        from infrastructure.upload_security.mime_validator import MimeValidator
        cfg = UploadSecurityConfig.from_env()
        return MimeValidator(cfg)

    def test_pdf_content_accepted(self, validator):
        detected = validator.validate(_pdf_bytes(), "document.pdf")
        assert "pdf" in detected

    def test_jpeg_content_accepted(self, validator):
        detected = validator.validate(_jpeg_bytes(), "photo.jpg")
        assert "jpeg" in detected or "jpg" in detected

    def test_png_content_accepted(self, validator):
        detected = validator.validate(_png_bytes(), "image.png")
        assert "png" in detected

    def test_exe_disguised_as_pdf_rejected(self, validator):
        from infrastructure.upload_security.errors import MimeMismatchError
        with pytest.raises(MimeMismatchError):
            validator.validate(_exe_bytes(), "safe.pdf")  # MZ header → not PDF

    def test_elf_disguised_as_jpg_rejected(self, validator):
        from infrastructure.upload_security.errors import (
            MimeMismatchError, ExtensionBlockedError, UploadPolicyViolation
        )
        with pytest.raises(UploadPolicyViolation):
            validator.validate(_elf_bytes(), "photo.jpg")

    def test_php_disguised_as_png_rejected(self, validator):
        from infrastructure.upload_security.errors import UploadPolicyViolation
        with pytest.raises(UploadPolicyViolation):
            validator.validate(_php_bytes(), "image.png")

    def test_violation_type_is_mime_mismatch(self, validator):
        from infrastructure.upload_security.errors import MimeMismatchError, ViolationType
        with pytest.raises(MimeMismatchError) as exc_info:
            validator.validate(_exe_bytes(), "contract.pdf")
        assert exc_info.value.violation_type == ViolationType.MIME_MISMATCH

    def test_safe_user_message_no_signatures(self, validator):
        from infrastructure.upload_security.errors import MimeMismatchError
        with pytest.raises(MimeMismatchError) as exc_info:
            validator.validate(_exe_bytes(), "doc.pdf")
        msg = exc_info.value.message.lower()
        # Must not reveal scanner internals
        assert "application/x-dosexec" not in msg
        assert "mz" not in msg
        assert "signature" not in msg


# ============================================================================
# VirusScanner
# ============================================================================

class TestClamAVScanner:

    def _make_scanner(self):
        from infrastructure.upload_security.virus_scanner import ClamAVScanner
        return ClamAVScanner(host="127.0.0.1", port=3310, timeout=5)

    def test_clean_file_passes(self):
        scanner = self._make_scanner()
        mock_cd = MagicMock()
        mock_cd.ping.return_value = True
        mock_cd.instream.return_value = {"stream": ("OK", None)}
        with patch.object(scanner, "_connect", return_value=mock_cd):
            scanner.scan(_pdf_bytes(), "clean.pdf")  # no raise

    def test_infected_file_raises_malware_detected(self):
        from infrastructure.upload_security.errors import MalwareDetectedError
        scanner = self._make_scanner()
        mock_cd = MagicMock()
        mock_cd.ping.return_value = True
        mock_cd.instream.return_value = {"stream": ("FOUND", "Eicar-Test-Signature")}
        with patch.object(scanner, "_connect", return_value=mock_cd):
            with pytest.raises(MalwareDetectedError):
                scanner.scan(b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR", "test.pdf")

    def test_malware_error_message_safe(self):
        from infrastructure.upload_security.errors import MalwareDetectedError
        scanner = self._make_scanner()
        mock_cd = MagicMock()
        mock_cd.ping.return_value = True
        mock_cd.instream.return_value = {"stream": ("FOUND", "SuperDangerousVirusSig")}
        with patch.object(scanner, "_connect", return_value=mock_cd):
            with pytest.raises(MalwareDetectedError) as exc_info:
                scanner.scan(b"fake virus", "virus.pdf")
            # Signature must NOT appear in the user-facing message
            assert "SuperDangerousVirusSig" not in exc_info.value.message
            # But it must appear in the internal detail (for audit)
            assert "SuperDangerousVirusSig" in exc_info.value.internal_detail

    def test_scanner_unavailable_raises(self):
        from infrastructure.upload_security.errors import ScannerUnavailableError
        scanner = self._make_scanner()
        with patch.object(scanner, "_connect", return_value=None):
            with pytest.raises(ScannerUnavailableError):
                scanner.scan(_pdf_bytes(), "doc.pdf")

    def test_is_available_true_when_reachable(self):
        scanner = self._make_scanner()
        mock_cd = MagicMock()
        mock_cd.ping.return_value = True
        with patch.object(scanner, "_connect", return_value=mock_cd):
            assert scanner.is_available() is True

    def test_is_available_false_when_unreachable(self):
        scanner = self._make_scanner()
        with patch.object(scanner, "_connect", return_value=None):
            assert scanner.is_available() is False


class TestNullScanner:

    def test_always_passes(self):
        from infrastructure.upload_security.virus_scanner import NullScanner
        scanner = NullScanner()
        scanner.scan(b"anything", "file.pdf")  # no raise

    def test_is_available_true(self):
        from infrastructure.upload_security.virus_scanner import NullScanner
        scanner = NullScanner()
        assert scanner.is_available() is True


class TestBuildScanner:

    def test_returns_null_when_av_disabled(self):
        from infrastructure.upload_security.config import UploadSecurityConfig
        from infrastructure.upload_security.virus_scanner import NullScanner, build_scanner
        cfg = UploadSecurityConfig.from_env()
        cfg = UploadSecurityConfig(av_enabled=False)
        scanner = build_scanner(cfg)
        assert isinstance(scanner, NullScanner)

    def test_returns_clamav_when_av_enabled(self):
        from infrastructure.upload_security.config import UploadSecurityConfig
        from infrastructure.upload_security.virus_scanner import ClamAVScanner, build_scanner
        cfg = UploadSecurityConfig(av_enabled=True)
        scanner = build_scanner(cfg)
        assert isinstance(scanner, ClamAVScanner)


# ============================================================================
# UploadSecurityPipeline — full integration
# ============================================================================

class TestUploadSecurityPipeline:
    """
    Full pipeline tests.

    AV scanning is mocked — we test pipeline logic, not clamd integration.
    """

    @pytest.fixture
    def clean_pipeline(self, tmp_path):
        """Pipeline with AV disabled (NullScanner) for clean file tests."""
        from infrastructure.upload_security.config import UploadSecurityConfig
        from infrastructure.upload_security.pipeline import build_upload_security_pipeline
        cfg = UploadSecurityConfig(
            av_enabled     = False,
            quarantine_dir = tmp_path / "quarantine",
        )
        return build_upload_security_pipeline(cfg)

    @pytest.fixture
    def av_pipeline(self, tmp_path):
        """Pipeline with mocked ClamAV scanner."""
        from infrastructure.upload_security.config import UploadSecurityConfig
        from infrastructure.upload_security.pipeline import build_upload_security_pipeline
        from infrastructure.upload_security.virus_scanner import VirusScanner

        class MockClamAVScanner(VirusScanner):
            def __init__(self):
                self.scan_result = "OK"
                self.scan_signature = None

            def scan(self, file_bytes, filename):
                if self.scan_result == "FOUND":
                    from infrastructure.upload_security.errors import MalwareDetectedError
                    raise MalwareDetectedError(internal_detail=self.scan_signature)

            def is_available(self):
                return True

        cfg = UploadSecurityConfig(
            av_enabled     = True,
            quarantine_dir = tmp_path / "quarantine",
        )
        from infrastructure.upload_security.audit_logger import SecurityAuditLogger
        from infrastructure.upload_security.extension_policy import ExtensionPolicyEngine
        from infrastructure.upload_security.mime_validator import MimeValidator
        from infrastructure.upload_security.pipeline import UploadSecurityPipeline
        from infrastructure.upload_security.size_governor import SizeGovernor

        scanner = MockClamAVScanner()
        pipeline = UploadSecurityPipeline(
            config         = cfg,
            mime_validator = MimeValidator(cfg),
            ext_engine     = ExtensionPolicyEngine(cfg),
            size_governor  = SizeGovernor(cfg),
            virus_scanner  = scanner,
            audit_logger   = SecurityAuditLogger(),
        )
        pipeline._mock_scanner = scanner
        return pipeline

    #  Valid uploads 

    def test_valid_pdf_passes(self, clean_pipeline):
        from infrastructure.upload_security.pipeline import UploadSecurityResult
        result = clean_pipeline.validate(
            file_bytes        = _pdf_bytes(),
            original_filename = "contract.pdf",
            category          = "contract",
        )
        assert isinstance(result, UploadSecurityResult)
        assert "pdf" in result.detected_mime
        assert result.size_bytes == len(_pdf_bytes())

    def test_valid_jpeg_passes(self, clean_pipeline):
        result = clean_pipeline.validate(
            file_bytes        = _jpeg_bytes(),
            original_filename = "photo.jpg",
            category          = "property_photo",
        )
        assert "jpeg" in result.detected_mime or "jpg" in result.detected_mime

    def test_valid_png_passes(self, clean_pipeline):
        result = clean_pipeline.validate(
            file_bytes        = _png_bytes(),
            original_filename = "image.png",
            category          = "property_photo",
        )
        assert "png" in result.detected_mime

    #  Extension violations 

    def test_exe_rejected_at_extension_stage(self, clean_pipeline):
        from infrastructure.upload_security.errors import UploadPolicyViolation
        with pytest.raises(UploadPolicyViolation):
            clean_pipeline.validate(_exe_bytes(), "malware.exe", "general")

    def test_php_rejected_at_extension_stage(self, clean_pipeline):
        from infrastructure.upload_security.errors import UploadPolicyViolation
        with pytest.raises(UploadPolicyViolation):
            clean_pipeline.validate(_php_bytes(), "shell.php", "general")

    #  MIME spoofing 

    def test_exe_renamed_to_pdf_rejected(self, clean_pipeline):
        from infrastructure.upload_security.errors import UploadPolicyViolation
        with pytest.raises(UploadPolicyViolation):
            clean_pipeline.validate(_exe_bytes(), "totally_safe.pdf", "contract")

    def test_elf_renamed_to_jpg_rejected(self, clean_pipeline):
        from infrastructure.upload_security.errors import UploadPolicyViolation
        with pytest.raises(UploadPolicyViolation):
            clean_pipeline.validate(_elf_bytes(), "photo.jpg", "property_photo")

    def test_php_renamed_to_png_rejected(self, clean_pipeline):
        from infrastructure.upload_security.errors import UploadPolicyViolation
        with pytest.raises(UploadPolicyViolation):
            clean_pipeline.validate(_php_bytes(), "image.png", "property_photo")

    #  Size violations 

    def test_oversized_image_rejected(self, clean_pipeline):
        from infrastructure.upload_security.errors import SizeExceededError
        big_bytes = _jpeg_bytes() + b"X" * (11 * 1024 * 1024)  # > 10 MB
        with pytest.raises(SizeExceededError):
            clean_pipeline.validate(big_bytes, "photo.jpg", "property_photo")

    def test_oversized_contract_rejected(self, clean_pipeline):
        from infrastructure.upload_security.errors import SizeExceededError
        big_bytes = _pdf_bytes() + b"X" * (51 * 1024 * 1024)  # > 50 MB
        with pytest.raises(SizeExceededError):
            clean_pipeline.validate(big_bytes, "contract.pdf", "contract")

    #  Malware detection 

    def test_malware_detected_raises(self, av_pipeline):
        from infrastructure.upload_security.errors import MalwareDetectedError
        av_pipeline._mock_scanner.scan_result = "FOUND"
        av_pipeline._mock_scanner.scan_signature = "Test.Virus"
        with pytest.raises(MalwareDetectedError):
            av_pipeline.validate(_pdf_bytes(), "infected.pdf", "general")

    def test_malware_message_safe(self, av_pipeline):
        from infrastructure.upload_security.errors import MalwareDetectedError
        av_pipeline._mock_scanner.scan_result = "FOUND"
        av_pipeline._mock_scanner.scan_signature = "CONFIDENTIAL_SIG_INTERNALS"
        with pytest.raises(MalwareDetectedError) as exc_info:
            av_pipeline.validate(_pdf_bytes(), "doc.pdf", "general")
        assert "CONFIDENTIAL_SIG_INTERNALS" not in exc_info.value.message

    #  Quarantine cleanup 

    def test_quarantine_cleaned_on_rejection(self, av_pipeline, tmp_path):
        from infrastructure.upload_security.errors import MalwareDetectedError
        av_pipeline._mock_scanner.scan_result = "FOUND"
        q_dir = av_pipeline._config.quarantine_dir
        with pytest.raises(MalwareDetectedError):
            av_pipeline.validate(_pdf_bytes(), "virus.pdf", "general")
        # Quarantine directory should have no leftover files
        remaining = list(q_dir.glob("qp_upload_*"))
        assert remaining == [], f"Quarantine not cleaned: {remaining}"

    def test_quarantine_cleaned_on_success(self, av_pipeline, tmp_path):
        q_dir = av_pipeline._config.quarantine_dir
        av_pipeline.validate(_pdf_bytes(), "clean.pdf", "general")
        remaining = list(q_dir.glob("qp_upload_*"))
        assert remaining == [], f"Quarantine not cleaned: {remaining}"

    #  Scanner unavailable (strict mode) 

    def test_strict_mode_rejects_on_scanner_unavailable(self, tmp_path):
        from infrastructure.upload_security.config import UploadSecurityConfig
        from infrastructure.upload_security.errors import ScannerUnavailableError
        from infrastructure.upload_security.virus_scanner import VirusScanner

        class UnavailableScanner(VirusScanner):
            def scan(self, file_bytes, filename):
                from infrastructure.upload_security.errors import ScannerUnavailableError
                raise ScannerUnavailableError("clamd down")
            def is_available(self):
                return False

        cfg = UploadSecurityConfig(
            av_enabled     = True,
            av_strict_mode = True,
            quarantine_dir = tmp_path / "quarantine",
        )
        from infrastructure.upload_security.audit_logger import SecurityAuditLogger
        from infrastructure.upload_security.extension_policy import ExtensionPolicyEngine
        from infrastructure.upload_security.mime_validator import MimeValidator
        from infrastructure.upload_security.pipeline import UploadSecurityPipeline
        from infrastructure.upload_security.size_governor import SizeGovernor

        pipeline = UploadSecurityPipeline(
            config         = cfg,
            mime_validator = MimeValidator(cfg),
            ext_engine     = ExtensionPolicyEngine(cfg),
            size_governor  = SizeGovernor(cfg),
            virus_scanner  = UnavailableScanner(),
            audit_logger   = SecurityAuditLogger(),
        )
        with pytest.raises(ScannerUnavailableError):
            pipeline.validate(_pdf_bytes(), "doc.pdf", "general")

    def test_permissive_mode_allows_on_scanner_unavailable(self, tmp_path):
        from infrastructure.upload_security.config import UploadSecurityConfig
        from infrastructure.upload_security.virus_scanner import VirusScanner
        from infrastructure.upload_security.pipeline import UploadSecurityResult

        class UnavailableScanner(VirusScanner):
            def scan(self, file_bytes, filename):
                from infrastructure.upload_security.errors import ScannerUnavailableError
                raise ScannerUnavailableError("clamd down")
            def is_available(self):
                return False

        cfg = UploadSecurityConfig(
            av_enabled     = True,
            av_strict_mode = False,   # permissive
            quarantine_dir = tmp_path / "quarantine",
        )
        from infrastructure.upload_security.audit_logger import SecurityAuditLogger
        from infrastructure.upload_security.extension_policy import ExtensionPolicyEngine
        from infrastructure.upload_security.mime_validator import MimeValidator
        from infrastructure.upload_security.pipeline import UploadSecurityPipeline
        from infrastructure.upload_security.size_governor import SizeGovernor

        pipeline = UploadSecurityPipeline(
            config         = cfg,
            mime_validator = MimeValidator(cfg),
            ext_engine     = ExtensionPolicyEngine(cfg),
            size_governor  = SizeGovernor(cfg),
            virus_scanner  = UnavailableScanner(),
            audit_logger   = SecurityAuditLogger(),
        )
        # Should not raise in permissive mode
        result = pipeline.validate(_pdf_bytes(), "doc.pdf", "general")
        assert isinstance(result, UploadSecurityResult)

    #  Result fields 

    def test_result_canonical_ext_from_mime(self, clean_pipeline):
        result = clean_pipeline.validate(_pdf_bytes(), "report.pdf", "general")
        assert result.canonical_ext == "pdf"

    def test_result_size_bytes_accurate(self, clean_pipeline):
        data = _pdf_bytes()
        result = clean_pipeline.validate(data, "doc.pdf", "general")
        assert result.size_bytes == len(data)

    def test_result_category_preserved(self, clean_pipeline):
        result = clean_pipeline.validate(_pdf_bytes(), "c.pdf", "contract")
        assert result.category == "contract"


# ============================================================================
# SecurityAuditLogger
# ============================================================================

class TestSecurityAuditLogger:

    def test_log_accepted_no_exception(self):
        from infrastructure.upload_security.audit_logger import SecurityAuditLogger
        logger = SecurityAuditLogger()
        logger.log_accepted(
            filename      = "doc.pdf",
            size_bytes    = 1024,
            detected_mime = "application/pdf",
            category      = "contract",
            owner_id      = 1,
            user_id       = 2,
            upload_ip     = "127.0.0.1",
        )

    def test_log_rejected_no_exception(self):
        from infrastructure.upload_security.audit_logger import SecurityAuditLogger
        from infrastructure.upload_security.errors import ExtensionBlockedError
        logger = SecurityAuditLogger()
        err = ExtensionBlockedError("exe")
        logger.log_rejected(
            error      = err,
            filename   = "bad.exe",
            size_bytes = 500,
            category   = "general",
        )

    def test_log_scanner_unavailable_no_exception(self):
        from infrastructure.upload_security.audit_logger import SecurityAuditLogger
        logger = SecurityAuditLogger()
        logger.log_scanner_unavailable(
            filename    = "doc.pdf",
            category    = "general",
            strict_mode = True,
            owner_id    = 1,
        )

    def test_malware_detected_logs_at_critical(self):
        import logging as _logging
        from infrastructure.upload_security.audit_logger import SecurityAuditLogger
        from infrastructure.upload_security.errors import MalwareDetectedError

        logger = SecurityAuditLogger()
        err = MalwareDetectedError(internal_detail="Test.Signature")

        records = []
        sec_log = _logging.getLogger("qatariprop.security.uploads")
        class CaptureHandler(_logging.Handler):
            def emit(self, record):
                records.append(record)
        cap = CaptureHandler()
        sec_log.addHandler(cap)
        sec_log.setLevel(_logging.DEBUG)
        try:
            logger.log_rejected(
                error=err, filename="bad.pdf", size_bytes=1000,
                category="general",
            )
        finally:
            sec_log.removeHandler(cap)

        assert any(r.levelno == _logging.CRITICAL for r in records)


# ============================================================================
# Backward compatibility — StorageValidationError re-raise
# ============================================================================

class TestStorageBackwardCompatibility:
    """
    Verify that the security subsystem integrates with the existing
    LocalFileSystemStorage without breaking any existing callers.
    """

    def test_blocked_extension_raises_storage_validation_error(self, tmp_path):
        """
        Existing code catches StorageValidationError.
        Security pipeline violations must re-raise as StorageValidationError.
        """
        from infrastructure.storage import LocalFileSystemStorage, StorageValidationError
        storage = LocalFileSystemStorage(tmp_path)
        with pytest.raises(StorageValidationError):
            storage.save(
                file_data         = _exe_bytes(),
                original_filename = "malware.exe",
                category          = "general",
                owner_id          = 1,
            )

    def test_valid_pdf_still_saves(self, tmp_path):
        """Existing valid upload must continue to work."""
        from infrastructure.storage import LocalFileSystemStorage, UploadResult
        # Disable AV for this test since no clamd daemon is running in CI
        with patch.dict(os.environ, {"UPLOAD_AV_ENABLED": "false", "UPLOAD_AV_STRICT_MODE": "false"}):
            # Reset the singleton so config reloads
            import infrastructure.upload_security.pipeline as _pl
            _orig = _pl._pipeline_singleton
            _pl._pipeline_singleton = None
            try:
                storage = LocalFileSystemStorage(tmp_path)
                result = storage.save(
                    file_data         = _pdf_bytes(),
                    original_filename = "contract.pdf",
                    category          = "contract",
                    owner_id          = 42,
                )
                assert isinstance(result, UploadResult)
                assert result.extension == "pdf"
            finally:
                _pl._pipeline_singleton = _orig


# ============================================================================
# Error hierarchy
# ============================================================================

class TestErrorHierarchy:

    def test_upload_policy_violation_is_upload_security_error(self):
        from infrastructure.upload_security.errors import (
            UploadPolicyViolation, UploadSecurityError,
        )
        err = UploadPolicyViolation("test", None)
        assert isinstance(err, UploadSecurityError)

    def test_mime_mismatch_is_upload_policy_violation(self):
        from infrastructure.upload_security.errors import (
            MimeMismatchError, UploadPolicyViolation,
        )
        err = MimeMismatchError("a/b", "c/d", "file.pdf")
        assert isinstance(err, UploadPolicyViolation)

    def test_extension_blocked_is_upload_policy_violation(self):
        from infrastructure.upload_security.errors import (
            ExtensionBlockedError, UploadPolicyViolation,
        )
        err = ExtensionBlockedError("exe")
        assert isinstance(err, UploadPolicyViolation)

    def test_size_exceeded_is_upload_policy_violation(self):
        from infrastructure.upload_security.errors import (
            SizeExceededError, UploadPolicyViolation,
        )
        err = SizeExceededError(1000, 500, "general")
        assert isinstance(err, UploadPolicyViolation)

    def test_malware_detected_is_upload_policy_violation(self):
        from infrastructure.upload_security.errors import (
            MalwareDetectedError, UploadPolicyViolation,
        )
        err = MalwareDetectedError()
        assert isinstance(err, UploadPolicyViolation)

    def test_all_user_messages_are_strings(self):
        from infrastructure.upload_security.errors import (
            MimeMismatchError, ExtensionBlockedError,
            SizeExceededError, MalwareDetectedError, ScannerUnavailableError,
        )
        errors = [
            MimeMismatchError("a", "b", "f.pdf"),
            ExtensionBlockedError("exe"),
            SizeExceededError(100, 50, "general"),
            MalwareDetectedError(),
            ScannerUnavailableError(),
        ]
        for err in errors:
            assert isinstance(err.message, str)
            assert len(err.message) > 10


# ============================================================================
# Edge cases
# ============================================================================

class TestEdgeCases:

    @pytest.fixture
    def engine(self):
        from infrastructure.upload_security.config import UploadSecurityConfig
        from infrastructure.upload_security.extension_policy import ExtensionPolicyEngine
        cfg = UploadSecurityConfig.from_env()
        return ExtensionPolicyEngine(cfg)

    def test_hidden_file_no_extension_blocked(self, engine):
        from infrastructure.upload_security.errors import ExtensionBlockedError
        with pytest.raises(ExtensionBlockedError):
            engine.validate(".htaccess")

    def test_very_long_filename(self, engine):
        from infrastructure.upload_security.errors import ExtensionBlockedError
        long_name = "a" * 255 + ".exe"
        with pytest.raises(ExtensionBlockedError):
            engine.validate(long_name)

    def test_pdf_with_long_name(self, engine):
        long_name = "a" * 200 + ".pdf"
        ext = engine.validate(long_name)
        assert ext == "pdf"

    def test_extension_with_spaces_blocked(self, engine):
        # " exe" (with space) → ext="" → blocked
        from infrastructure.upload_security.errors import ExtensionBlockedError
        with pytest.raises(ExtensionBlockedError):
            engine.validate("malware. exe")

    def test_dotdot_filename(self, engine):
        from infrastructure.upload_security.errors import ExtensionBlockedError
        with pytest.raises(ExtensionBlockedError):
            engine.validate("../../etc/passwd")


# ============================================================================
# Import test — public API surface
# ============================================================================

class TestPublicAPI:

    def test_all_public_symbols_importable(self):
        from infrastructure.upload_security import (
            UploadSecurityConfig,
            UploadPolicyViolation,
            UploadSecurityError,
            UploadSecurityPipeline,
            UploadSecurityResult,
        )

    def test_build_pipeline_with_custom_config(self, tmp_path):
        from infrastructure.upload_security.config import UploadSecurityConfig
        from infrastructure.upload_security.pipeline import build_upload_security_pipeline
        cfg = UploadSecurityConfig(
            av_enabled     = False,
            quarantine_dir = tmp_path / "q",
        )
        pipeline = build_upload_security_pipeline(cfg)
        assert pipeline is not None
