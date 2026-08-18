"""
infrastructure/upload_security/audit_logger.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Structured security audit logger for the upload pipeline.

Emits structured JSON-compatible log records for:
  - UPLOAD_ACCEPTED      (INFO)
  - UPLOAD_REJECTED      (WARNING)
  - MIME_MISMATCH        (WARNING)
  - EXTENSION_VIOLATION  (WARNING)
  - SIZE_VIOLATION       (WARNING)
  - MALWARE_DETECTED     (CRITICAL)
  - SCANNER_UNAVAILABLE  (ERROR)

Design:
  - Logs are emitted to the "qatariprop.security.uploads" logger.
  - Operators can route this logger to a separate sink (SIEM, S3, etc.).
  - NO document contents are ever logged.
  - NO customer data beyond safe identifiers is logged.
  - Log records are structured for future audit pipeline consumption.

Audit log format example:
  {
    "event":     "UPLOAD_REJECTED",
    "reason":    "mime_mismatch",
    "filename":  "<original>",
    "size":      12345,
    "category":  "contract",
    "owner_id":  42,
    "user_id":   7,
    "upload_ip": "192.168.1.1",
    "ts":        "2026-06-01T12:00:00Z"
  }
"""
from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from typing import Any

from .errors import UploadSecurityError, ViolationType

# Dedicated security logger — configure to separate sink in production.
_SECURITY_LOGGER = logging.getLogger("qatariprop.security.uploads")


class SecurityAuditLogger:
    """
    Structured security audit logger for upload pipeline events.

    All methods are synchronous and non-blocking (no I/O beyond logging).
    Safe to call from any context including background jobs.
    """

    # ------------------------------------------------------------------
    # Accepted
    # ------------------------------------------------------------------

    def log_accepted(
        self,
        filename: str,
        size_bytes: int,
        detected_mime: str,
        category: str,
        owner_id: int | None = None,
        user_id: int | None = None,
        upload_ip: str = "",
    ) -> None:
        """Log a successful upload that passed all security checks."""
        self._emit(
            level    = logging.INFO,
            event    = "UPLOAD_ACCEPTED",
            reason   = "all_checks_passed",
            filename = filename,
            size     = size_bytes,
            mime     = detected_mime,
            category = category,
            owner_id = owner_id,
            user_id  = user_id,
            ip       = upload_ip,
        )

    # ------------------------------------------------------------------
    # Rejected
    # ------------------------------------------------------------------

    def log_rejected(
        self,
        error: UploadSecurityError,
        filename: str,
        size_bytes: int,
        category: str,
        owner_id: int | None = None,
        user_id: int | None = None,
        upload_ip: str = "",
    ) -> None:
        """
        Log a rejected upload with the violation type.

        The error's internal_detail is logged at DEBUG level only
        (may contain scanner internals).
        """
        vtype = error.violation_type.value if error.violation_type else "unknown"

        level = (
            logging.CRITICAL
            if error.violation_type == ViolationType.MALWARE_DETECTED
            else logging.WARNING
        )

        self._emit(
            level    = level,
            event    = "UPLOAD_REJECTED",
            reason   = vtype,
            filename = filename,
            size     = size_bytes,
            category = category,
            owner_id = owner_id,
            user_id  = user_id,
            ip       = upload_ip,
        )

        # Internal detail at DEBUG — configure log handler to suppress in
        # any externally-shipped audit stream.
        if error.internal_detail:
            _SECURITY_LOGGER.debug(
                "UPLOAD_REJECTED internal_detail: %s", error.internal_detail
            )

    # ------------------------------------------------------------------
    # Scanner unavailable
    # ------------------------------------------------------------------

    def log_scanner_unavailable(
        self,
        filename: str,
        category: str,
        strict_mode: bool,
        owner_id: int | None = None,
    ) -> None:
        """Log when the AV scanner is unreachable."""
        self._emit(
            level     = logging.ERROR,
            event     = "SCANNER_UNAVAILABLE",
            reason    = "clamd_unreachable",
            filename  = filename,
            size      = 0,
            category  = category,
            owner_id  = owner_id,
            extra     = {"strict_mode": strict_mode},
        )

    # ------------------------------------------------------------------
    # Internal emitter
    # ------------------------------------------------------------------

    @staticmethod
    def _emit(
        level: int,
        event: str,
        reason: str,
        filename: str,
        size: int,
        category: str,
        mime: str = "",
        owner_id: int | None = None,
        user_id: int | None = None,
        ip: str = "",
        extra: dict[str, Any] | None = None,
    ) -> None:
        record: dict[str, Any] = {
            "event":     event,
            "reason":    reason,
            "filename":  filename,      # safe — original name only, no content
            "size":      size,
            "category":  category,
            "owner_id":  owner_id,
            "user_id":   user_id,
            "upload_ip": ip,
            "ts":        datetime.now(UTC).isoformat(),
        }
        if mime:
            record["mime"] = mime
        if extra:
            record.update(extra)

        _SECURITY_LOGGER.log(level, json.dumps(record, ensure_ascii=False))
