"""
infrastructure/upload_security/size_governor.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Enterprise upload size governance layer.

Design:
  - Per-category size limits (not a single global limit).
  - Validation occurs as early as possible in the pipeline.
  - Protection against: storage abuse, resource exhaustion,
    memory pressure from large file parsing, large-file attack vectors.
  - Limits are fully configurable via UploadSecurityConfig / env vars.

Category limits (defaults from config):
  images        → 10 MB   (property_photo, maintenance_photo)
  documents     → 25 MB   (qid, passport, invoice, receipt, financial, legal)
  contracts     → 50 MB   (contract, generated)
  certificates  → 15 MB
  attachments   → 20 MB   (general, other)
  spreadsheets  → 25 MB   (import/export xlsx)
  default       → 20 MB   (catch-all)
"""
from __future__ import annotations

import logging

from .config import UploadSecurityConfig
from .errors import SizeExceededError

logger = logging.getLogger(__name__)


class SizeGovernor:
    """
    Upload size governance layer.

    Validates file size against per-category configurable limits.
    Must be called BEFORE the file is moved to permanent storage.
    """

    def __init__(self, config: UploadSecurityConfig) -> None:
        self._config = config

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def validate(self, size_bytes: int, category: str) -> None:
        """
        Validate that a file size is within the policy limit for its category.

        Args:
            size_bytes: Size of the uploaded content in bytes.
            category:   Upload category (e.g. "contract", "property_photo").

        Raises:
            SizeExceededError: File exceeds the category limit.
        """
        limit = self._config.get_size_limit(category)

        if size_bytes > limit:
            logger.warning(
                "Size violation: category=%r size=%d limit=%d (%.1f MB > %.1f MB)",
                category, size_bytes, limit,
                size_bytes / (1024 * 1024),
                limit / (1024 * 1024),
            )
            raise SizeExceededError(
                size_bytes  = size_bytes,
                limit_bytes = limit,
                category    = category,
            )

        logger.debug(
            "Size governance passed: category=%r size=%d limit=%d",
            category, size_bytes, limit,
        )

    def get_limit_mb(self, category: str) -> float:
        """Return the limit in MB for display / API responses."""
        return self._config.get_size_limit(category) / (1024 * 1024)
