"""
infrastructure/upload_security/extension_policy.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Configurable extension whitelist policy engine.

Design:
  - Extension allowlist is driven entirely by UploadSecurityConfig.
  - Case-insensitive enforcement (.EXE == .exe == .ExE — all blocked).
  - Supports multi-dot filenames (report.tar.gz → ext = "gz" → blocked).
  - Supports filenames with no extension (blocked).
  - Supports unicode filenames safely (normalised before comparison).
  - Never trusts the filename alone — always paired with MimeValidator.
  - Future expansion: role-based or tenant-based policy overrides can
    be added here without changing the pipeline contract.
"""
from __future__ import annotations

import logging
import unicodedata
from pathlib import Path

from .config import UploadSecurityConfig
from .errors import ExtensionBlockedError

logger = logging.getLogger(__name__)


class ExtensionPolicyEngine:
    """
    Configurable extension whitelist enforcement engine.

    This is the FIRST LINE OF DEFENCE — fast, cheap, runs before
    any expensive binary inspection or AV scan.
    """

    def __init__(self, config: UploadSecurityConfig) -> None:
        self._config = config

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def validate(self, filename: str) -> str:
        """
        Validate the filename extension against the policy whitelist.

        Args:
            filename: Original filename provided by the uploader.

        Returns:
            Normalised (lowercase) extension if allowed.

        Raises:
            ExtensionBlockedError: Extension is not in the approved whitelist.
        """
        ext = self._extract_extension(filename)

        if ext not in self._config.allowed_extensions:
            logger.warning(
                "Extension policy violation: blocked=%r filename=%r "
                "allowed=%r",
                ext, filename, sorted(self._config.allowed_extensions),
            )
            raise ExtensionBlockedError(extension=ext)

        logger.debug("Extension policy passed: %r → ext=%r", filename, ext)
        return ext

    def is_allowed(self, filename: str) -> bool:
        """Non-raising check — returns True if the extension is permitted."""
        try:
            self.validate(filename)
            return True
        except ExtensionBlockedError:
            return False

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _extract_extension(filename: str) -> str:
        """
        Extract and normalise the file extension.

        Rules:
          - Unicode is NFKC-normalised first to prevent homoglyph attacks.
          - Result is ASCII-lowercased.
          - Leading dots are stripped.
          - Files with no extension return empty string "".
          - Multi-dot filenames use the LAST suffix (.tar.gz → "gz").

        This is intentionally conservative: when in doubt, block.
        """
        # Normalise unicode (prevent  or similar homoglyph bypasses)
        safe_name = unicodedata.normalize("NFKC", filename.strip())

        # Path().suffix is robust: handles "", ".hidden", "file.tar.gz"
        suffix = Path(safe_name).suffix

        # Strip leading dot and lowercase
        ext = suffix.lstrip(".").lower()

        return ext
