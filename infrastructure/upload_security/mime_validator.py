"""
infrastructure/upload_security/mime_validator.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Deep MIME content validation using libmagic (python-magic).

Responsibilities:
  1. Detect the ACTUAL MIME type from binary content (not from the filename
     or browser-supplied Content-Type).
  2. Cross-check the detected MIME against:
       a. The platform's allowed MIME registry
       b. The declared/filename-derived MIME (spoofing detection)
  3. Raise typed errors for every violation.

Security model:
  - NEVER trust filename extension as proof of content.
  - NEVER trust browser Content-Type header as proof of content.
  - The binary magic bytes are the ground truth.
  - Any mismatch between actual content and declared type = rejection.

This protects against:
  - malware.exe renamed to image.jpg
  - shell.php renamed to contract.pdf
  - ZIP/archive disguised as image
  - HTML/script disguised as docx
"""
from __future__ import annotations

import logging
from pathlib import Path

from .config import UploadSecurityConfig
from .errors import ExtensionBlockedError, MimeMismatchError

logger = logging.getLogger(__name__)


class MimeValidator:
    """
    Enterprise MIME content validator.

    Uses libmagic to inspect raw binary bytes and determines the true
    file type independent of filename or declared Content-Type.
    """

    def __init__(self, config: UploadSecurityConfig) -> None:
        self._config = config
        self._magic  = self._init_magic()

    @staticmethod
    def _init_magic():
        """
        Initialise python-magic. Raises ImportError if libmagic is not
        installed — caught at startup so the error is clear.
        """
        try:
            import magic  # type: ignore[import]
            return magic.Magic(mime=True)
        except ImportError as exc:
            raise ImportError(
                "python-magic is required for MIME validation. "
                "Install it: pip install python-magic"
            ) from exc

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def validate(
        self,
        file_bytes: bytes,
        declared_filename: str,
        declared_content_type: str | None = None,
    ) -> str:
        """
        Validate file content and return the detected MIME type.

        Steps:
          1. Detect actual MIME from binary magic.
          2. Verify detected MIME is in the platform allowlist.
          3. Verify detected type is compatible with declared filename ext.
          4. Cross-check declared Content-Type (if provided).

        Args:
            file_bytes:            Raw uploaded bytes (first 4096 sufficient).
            declared_filename:     Original filename from the upload form.
            declared_content_type: Browser-supplied Content-Type (optional).

        Returns:
            Detected MIME type string if all checks pass.

        Raises:
            ExtensionBlockedError: Extension not in allowlist.
            MimeMismatchError:     Binary content ≠ declared/expected type.
        """
        #  Step 1: Detect real MIME from binary content 
        detected_mime = self._detect_mime(file_bytes)
        logger.debug(
            "MIME detect: filename=%r declared_ct=%r detected=%r",
            declared_filename, declared_content_type, detected_mime,
        )

        #  Step 2: Verify detected MIME is allowed 
        canonical_ext = self._config.ext_from_mime(detected_mime)
        if canonical_ext is None:
            # Binary content is a type we don't accept at all
            logger.warning(
                "MIME blocked: detected=%r filename=%r",
                detected_mime, declared_filename,
            )
            raise MimeMismatchError(
                detected  = detected_mime,
                declared  = declared_content_type or "unknown",
                filename  = declared_filename,
            )

        #  Step 3: Verify declared filename extension matches 
        declared_ext = Path(declared_filename).suffix.lstrip(".").lower()
        if declared_ext:
            allowed_ext_for_mime = self._config.allowed_extensions

            # Reject if the filename extension claims a type we don't support
            if declared_ext not in allowed_ext_for_mime:
                raise ExtensionBlockedError(extension=declared_ext)

            # Reject if the binary content doesn't match the filename's type
            allowed_mimes_for_declared = self._config.allowed_declared_mimes_for_ext(
                declared_ext
            )
            if allowed_mimes_for_declared and detected_mime not in allowed_mimes_for_declared:
                logger.warning(
                    "MIME spoofing detected: filename=%r declares ext=%r "
                    "but binary is %r",
                    declared_filename, declared_ext, detected_mime,
                )
                raise MimeMismatchError(
                    detected  = detected_mime,
                    declared  = declared_ext,
                    filename  = declared_filename,
                )

        #  Step 4: Cross-check browser Content-Type (advisory) 
        if declared_content_type:
            # Normalise (strip params like "; charset=utf-8")
            base_ct = declared_content_type.split(";")[0].strip().lower()
            allowed_mimes = self._config.allowed_declared_mimes_for_ext(canonical_ext)
            if allowed_mimes and base_ct not in allowed_mimes:
                logger.warning(
                    "Content-Type mismatch (non-fatal advisory): "
                    "ct=%r detected=%r ext=%r filename=%r",
                    base_ct, detected_mime, canonical_ext, declared_filename,
                )
                # This is advisory — we trust libmagic over the browser.
                # We do NOT reject here; detection already passed.

        logger.debug(
            "MIME validation passed: %r → detected=%r ext=%r",
            declared_filename, detected_mime, canonical_ext,
        )
        return detected_mime

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _detect_mime(self, file_bytes: bytes) -> str:
        """Use libmagic to detect the MIME type from raw bytes."""
        # 4096 bytes is enough for any magic-byte detection.
        sample = file_bytes[:4096]
        try:
            result = self._magic.from_buffer(sample)
            return result.lower() if result else "application/octet-stream"
        except Exception as exc:
            logger.error("libmagic detection failed: %s", exc, exc_info=True)
            return "application/octet-stream"
