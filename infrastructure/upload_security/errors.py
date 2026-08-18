"""
infrastructure/upload_security/errors.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Typed exception hierarchy for the upload security subsystem.

Design:
  - UploadSecurityError      — base; catches any security failure
  - UploadPolicyViolation    — user-visible policy rejection (safe to surface)
  - All subclasses carry a `violation_type` for structured logging.

User-facing messages must NEVER reveal:
  - Scanner internals
  - Malware signatures
  - Infrastructure details
  - File content fragments

Backward compatibility:
  - UploadSecurityError is NOT a subclass of StorageValidationError.
    The pipeline re-raises as StorageValidationError inside storage/__init__.py
    so all existing callers remain unaffected.
"""
from __future__ import annotations

from enum import Enum


class ViolationType(str, Enum):
    MIME_MISMATCH       = "mime_mismatch"
    EXTENSION_BLOCKED   = "extension_blocked"
    SIZE_EXCEEDED       = "size_exceeded"
    MALWARE_DETECTED    = "malware_detected"
    QUARANTINE_FAILURE  = "quarantine_failure"
    CONTENT_INVALID     = "content_invalid"
    SCANNER_UNAVAILABLE = "scanner_unavailable"


class UploadSecurityError(Exception):
    """
    Base class for all upload security failures.

    Carries structured metadata for audit logging.
    The `message` attribute is SAFE to surface to the end-user.
    The `internal_detail` attribute MUST NOT be surfaced.
    """

    def __init__(
        self,
        message: str,
        violation_type: ViolationType | None = None,
        internal_detail: str = "",
    ) -> None:
        super().__init__(message)
        self.message         = message
        self.violation_type  = violation_type
        self.internal_detail = internal_detail

    def __repr__(self) -> str:
        return (
            f"<{self.__class__.__name__} "
            f"type={self.violation_type} "
            f"message={self.message!r}>"
        )


class UploadPolicyViolation(UploadSecurityError):
    """
    Raised when an upload is rejected due to a policy rule.

    Appropriate to log as a WARNING. May indicate accidental bad file
    or active probing.  Safe message is shown to the user.
    """


class MimeMismatchError(UploadPolicyViolation):
    """Actual binary MIME does not match declared or extension-derived MIME."""

    def __init__(self, detected: str, declared: str, filename: str) -> None:
        super().__init__(
            message=(
                "The uploaded file's content does not match its declared type. "
                "Please upload a valid file."
            ),
            violation_type=ViolationType.MIME_MISMATCH,
            internal_detail=(
                f"filename={filename!r} detected={detected!r} declared={declared!r}"
            ),
        )
        self.detected = detected
        self.declared = declared


class ExtensionBlockedError(UploadPolicyViolation):
    """Extension is not in the approved whitelist."""

    def __init__(self, extension: str) -> None:
        super().__init__(
            message=(
                "This file type is not permitted. "
                "Allowed formats: PDF, JPG, PNG, WEBP, DOCX, XLSX."
            ),
            violation_type=ViolationType.EXTENSION_BLOCKED,
            internal_detail=f"blocked extension={extension!r}",
        )
        self.extension = extension


class SizeExceededError(UploadPolicyViolation):
    """File exceeds the per-category size limit."""

    def __init__(self, size_bytes: int, limit_bytes: int, category: str) -> None:
        limit_mb = limit_bytes // (1024 * 1024)
        super().__init__(
            message=(
                f"The file exceeds the maximum allowed size of {limit_mb} MB "
                f"for this upload category."
            ),
            violation_type=ViolationType.SIZE_EXCEEDED,
            internal_detail=(
                f"category={category!r} size={size_bytes} limit={limit_bytes}"
            ),
        )
        self.size_bytes  = size_bytes
        self.limit_bytes = limit_bytes
        self.category    = category


class MalwareDetectedError(UploadPolicyViolation):
    """AV scanner reported a threat in the uploaded file."""

    def __init__(self, internal_detail: str = "") -> None:
        super().__init__(
            message=(
                "The uploaded file could not be accepted. "
                "Please ensure the file is not corrupted and try again."
            ),
            violation_type=ViolationType.MALWARE_DETECTED,
            internal_detail=internal_detail,  # NEVER exposed to user
        )


class ScannerUnavailableError(UploadSecurityError):
    """
    ClamAV or configured scanner is unreachable.

    In strict mode this is a hard rejection; in permissive mode
    the upload may proceed with a warning log.
    """

    def __init__(self, detail: str = "") -> None:
        super().__init__(
            message=(
                "The file scanning service is temporarily unavailable. "
                "Please try again in a few moments."
            ),
            violation_type=ViolationType.SCANNER_UNAVAILABLE,
            internal_detail=detail,
        )
