"""
infrastructure/upload_security/pipeline.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Enterprise upload security pipeline — the central orchestrator.

Pipeline stages (in order):
  1. Extension Policy Check    — fast, cheap, no I/O
  2. Size Governance           — before any expensive processing
  3. MIME Content Validation   — libmagic binary inspection
  4. Quarantine               — temp isolation before AV
  5. Antivirus Scan            — ClamAV stream scan
  6. Approval                  — file released for permanent storage
  7. Audit Logging             — structured event at every outcome

Design:
  - Single public method: pipeline.validate(file_bytes, filename, category, ...)
  - Returns UploadSecurityResult on success.
  - Raises UploadSecurityError (or subclass) on any violation.
  - All stages are independently testable.
  - Pipeline is stateless — safe to share as a singleton.
  - No permanent I/O — quarantine is in-memory or temp dir, cleaned on failure.

Caller contract:
  - Call validate() before passing bytes to StorageBackend.save().
  - On success, use result.detected_mime as the authoritative MIME type.
  - On failure, catch UploadSecurityError; the .message is safe for the user.
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from pathlib import Path

from .audit_logger import SecurityAuditLogger
from .config import UploadSecurityConfig
from .errors import (
    MalwareDetectedError,
    ScannerUnavailableError,
    UploadPolicyViolation,
    UploadSecurityError,
)
from .extension_policy import ExtensionPolicyEngine
from .mime_validator import MimeValidator
from .size_governor import SizeGovernor
from .virus_scanner import VirusScanner, build_scanner

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Result
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class UploadSecurityResult:
    """
    Returned by UploadSecurityPipeline.validate() on a clean file.

    All values are determined by the security pipeline, not the uploader.
    Use detected_mime as the authoritative MIME type for storage.
    """
    detected_mime:  str   # Actual MIME from libmagic
    canonical_ext:  str   # Derived from detected_mime (not from filename)
    size_bytes:     int
    category:       str


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------

class UploadSecurityPipeline:
    """
    Enterprise upload security pipeline.

    Assembled once at application startup via DI; shared across all requests.
    All stages are re-entrant and thread-safe.
    """

    def __init__(
        self,
        config:         UploadSecurityConfig,
        mime_validator: MimeValidator,
        ext_engine:     ExtensionPolicyEngine,
        size_governor:  SizeGovernor,
        virus_scanner:  VirusScanner,
        audit_logger:   SecurityAuditLogger,
    ) -> None:
        self._config         = config
        self._mime_validator = mime_validator
        self._ext_engine     = ext_engine
        self._size_governor  = size_governor
        self._virus_scanner  = virus_scanner
        self._audit          = audit_logger

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def validate(
        self,
        file_bytes:            bytes,
        original_filename:     str,
        category:              str,
        declared_content_type: str | None = None,
        owner_id:              int | None = None,
        user_id:               int | None = None,
        upload_ip:             str = "",
    ) -> UploadSecurityResult:
        """
        Run the full security pipeline on an uploaded file.

        Args:
            file_bytes:            Raw uploaded bytes (already fully read).
            original_filename:     Filename from the upload form.
            category:              Upload category (e.g. "contract").
            declared_content_type: Browser Content-Type header (optional).
            owner_id:              Tenant owner ID for audit log.
            user_id:               Uploading user ID for audit log.
            upload_ip:             Client IP for audit log.

        Returns:
            UploadSecurityResult with detected MIME, canonical ext, and size.

        Raises:
            UploadPolicyViolation: Extension, MIME, or size policy rejected.
            MalwareDetectedError:  AV scanner found a threat.
            ScannerUnavailableError: Scanner down in strict mode.
        """
        size_bytes = len(file_bytes)

        #  Stage 1: Extension policy (fastest gate) 
        try:
            self._ext_engine.validate(original_filename)
        except UploadPolicyViolation as exc:
            self._audit.log_rejected(
                error      = exc,
                filename   = original_filename,
                size_bytes = size_bytes,
                category   = category,
                owner_id   = owner_id,
                user_id    = user_id,
                upload_ip  = upload_ip,
            )
            raise

        #  Stage 2: Size governance (before expensive processing) 
        try:
            self._size_governor.validate(size_bytes, category)
        except UploadPolicyViolation as exc:
            self._audit.log_rejected(
                error      = exc,
                filename   = original_filename,
                size_bytes = size_bytes,
                category   = category,
                owner_id   = owner_id,
                user_id    = user_id,
                upload_ip  = upload_ip,
            )
            raise

        #  Stage 3: MIME content validation (libmagic) 
        try:
            detected_mime = self._mime_validator.validate(
                file_bytes            = file_bytes,
                declared_filename     = original_filename,
                declared_content_type = declared_content_type,
            )
        except UploadPolicyViolation as exc:
            self._audit.log_rejected(
                error      = exc,
                filename   = original_filename,
                size_bytes = size_bytes,
                category   = category,
                owner_id   = owner_id,
                user_id    = user_id,
                upload_ip  = upload_ip,
            )
            raise

        # Canonical extension is determined by detected MIME — not filename.
        canonical_ext = self._config.ext_from_mime(detected_mime) or "bin"

        #  Stage 4: Quarantine + AV scan 
        quarantine_path: Path | None = None
        try:
            quarantine_path = self._quarantine(file_bytes, canonical_ext)
            self._scan(file_bytes, original_filename)
        except MalwareDetectedError as exc:
            self._cleanup_quarantine(quarantine_path)
            self._audit.log_rejected(
                error      = exc,
                filename   = original_filename,
                size_bytes = size_bytes,
                category   = category,
                owner_id   = owner_id,
                user_id    = user_id,
                upload_ip  = upload_ip,
            )
            raise
        except ScannerUnavailableError:
            self._cleanup_quarantine(quarantine_path)
            self._audit.log_scanner_unavailable(
                filename    = original_filename,
                category    = category,
                strict_mode = self._config.av_strict_mode,
                owner_id    = owner_id,
            )
            if self._config.av_strict_mode:
                raise
            else:
                logger.warning(
                    "AV scanner unavailable (permissive mode) — "
                    "upload proceeding without scan: %r",
                    original_filename,
                )
        finally:
            # Quarantine always cleaned up — whether scan passed or failed.
            self._cleanup_quarantine(quarantine_path)

        #  Stage 5: Approved — log and return result 
        self._audit.log_accepted(
            filename      = original_filename,
            size_bytes    = size_bytes,
            detected_mime = detected_mime,
            category      = category,
            owner_id      = owner_id,
            user_id       = user_id,
            upload_ip     = upload_ip,
        )

        logger.info(
            "Upload security APPROVED: %r mime=%r ext=%r size=%d category=%r "
            "owner=%s user=%s",
            original_filename, detected_mime, canonical_ext,
            size_bytes, category, owner_id, user_id,
        )

        return UploadSecurityResult(
            detected_mime = detected_mime,
            canonical_ext = canonical_ext,
            size_bytes    = size_bytes,
            category      = category,
        )

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _quarantine(self, file_bytes: bytes, ext: str) -> Path:
        """
        Write file to quarantine directory for AV scanning.

        Returns the quarantine path so the caller can clean up.
        """
        q_name = f"qp_upload_{uuid.uuid4().hex}.{ext}"
        q_path = self._config.quarantine_dir / q_name
        try:
            q_path.write_bytes(file_bytes)
            logger.debug("Quarantined: %s (%d bytes)", q_path, len(file_bytes))
        except OSError as exc:
            # Non-fatal: AV scan can still proceed in-memory.
            logger.warning("Quarantine write failed (non-fatal): %s", exc)
        return q_path

    def _scan(self, file_bytes: bytes, filename: str) -> None:
        """Delegate to the configured virus scanner."""
        self._virus_scanner.scan(file_bytes, filename)

    @staticmethod
    def _cleanup_quarantine(path: Path | None) -> None:
        """Remove quarantine file. Silently no-op if already gone."""
        if path is None:
            return
        try:
            if path.exists():
                path.unlink()
                logger.debug("Quarantine cleaned: %s", path)
        except OSError as exc:
            logger.warning("Failed to clean quarantine %s: %s", path, exc)


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

_pipeline_singleton: UploadSecurityPipeline | None = None


def build_upload_security_pipeline(
    config: UploadSecurityConfig | None = None,
) -> UploadSecurityPipeline:
    """
    Build an UploadSecurityPipeline from configuration.

    Pass a config for testing; in production, config is auto-loaded from env.
    """
    cfg = config or UploadSecurityConfig.from_env()
    return UploadSecurityPipeline(
        config         = cfg,
        mime_validator = MimeValidator(cfg),
        ext_engine     = ExtensionPolicyEngine(cfg),
        size_governor  = SizeGovernor(cfg),
        virus_scanner  = build_scanner(cfg),
        audit_logger   = SecurityAuditLogger(),
    )


def get_upload_security_pipeline() -> UploadSecurityPipeline:
    """
    Return the application-level singleton pipeline.

    Thread-safe for read-only use after first initialisation.
    Re-entrant: calling multiple times returns the same instance.
    """
    global _pipeline_singleton
    if _pipeline_singleton is None:
        _pipeline_singleton = build_upload_security_pipeline()
    return _pipeline_singleton
