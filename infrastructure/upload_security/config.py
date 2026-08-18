"""
infrastructure/upload_security/config.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Enterprise upload security configuration.

Design principles:
  - Zero hardcoded values — all parameters driven from env/settings.
  - Supports all environments: development, testing, staging, production.
  - Per-category size limits for fine-grained governance.
  - Configurable MIME→extension mapping.
  - AV scanner can be disabled per-environment (dev/CI).

Environment Variables (all optional — sane defaults apply):
  UPLOAD_QUARANTINE_DIR           Path for temp quarantine storage
  UPLOAD_MAX_SIZE_IMAGES_MB       Max MB for image uploads (default 10)
  UPLOAD_MAX_SIZE_DOCUMENTS_MB    Max MB for document uploads (default 25)
  UPLOAD_MAX_SIZE_CONTRACTS_MB    Max MB for contract uploads (default 50)
  UPLOAD_MAX_SIZE_CERTIFICATES_MB Max MB for certificate uploads (default 15)
  UPLOAD_MAX_SIZE_ATTACHMENTS_MB  Max MB for general attachments (default 20)
  UPLOAD_MAX_SIZE_SPREADSHEETS_MB Max MB for spreadsheet imports (default 25)
  UPLOAD_MAX_SIZE_DEFAULT_MB      Catch-all limit (default 20)
  UPLOAD_ALLOWED_EXTENSIONS       Comma-separated extension whitelist override
  UPLOAD_AV_ENABLED               Enable/disable AV scanning (default True)
  UPLOAD_AV_STRICT_MODE           Reject if scanner unavailable (default True)
  CLAMAV_HOST                     ClamAV daemon host (default 127.0.0.1)
  CLAMAV_PORT                     ClamAV daemon port (default 3310)
  CLAMAV_TIMEOUT                  Socket timeout in seconds (default 30)
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import FrozenSet


# ---------------------------------------------------------------------------
# MIME type registry — actual binary MIME → canonical extension
# ---------------------------------------------------------------------------

# Maps every accepted MIME type to its canonical file extension.
# This is the SINGLE SOURCE OF TRUTH for what is allowed on this platform.
DEFAULT_MIME_TO_EXT: dict[str, str] = {
    # Images
    "image/jpeg":                "jpg",
    "image/png":                 "png",
    "image/webp":                "webp",
    # Documents
    "application/pdf":           "pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet":       "xlsx",
}

# The set of allowed extensions is derived from the MIME registry.
DEFAULT_ALLOWED_EXTENSIONS: frozenset[str] = frozenset(DEFAULT_MIME_TO_EXT.values())

# Acceptable declared MIME groups per extension (for declared→actual cross-check).
# These cover the browser-reported Content-Type which may legitimately vary.
EXTENSION_MIME_GROUPS: dict[str, frozenset[str]] = {
    "jpg":  frozenset({"image/jpeg", "image/jpg", "image/pjpeg"}),
    "jpeg": frozenset({"image/jpeg", "image/jpg", "image/pjpeg"}),
    "png":  frozenset({"image/png"}),
    "webp": frozenset({"image/webp"}),
    "gif":  frozenset({"image/gif"}),
    "pdf":  frozenset({"application/pdf"}),
    "docx": frozenset({
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/octet-stream",  # Some browsers send this for docx
    }),
    "xlsx": frozenset({
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/octet-stream",
    }),
}

# Upload categories that map to QatariProp document categories.
# Each can have an independent size limit.
CATEGORY_SIZE_LIMIT_KEYS: dict[str, str] = {
    # QatariProp category → size-limit config key
    "property_photo":    "images",
    "maintenance_photo": "images",
    "qid":               "documents",
    "passport":          "documents",
    "invoice":           "documents",
    "receipt":           "documents",
    "financial":         "documents",
    "legal":             "documents",
    "general":           "attachments",
    "other":             "attachments",
    "contract":          "contracts",
    "generated":         "documents",
    # importexport xlsx uploads
    "spreadsheet":       "spreadsheets",
}


# ---------------------------------------------------------------------------
# Config dataclass
# ---------------------------------------------------------------------------

@dataclass
class UploadSecurityConfig:
    """
    Enterprise upload security configuration.

    Instantiate once at startup via UploadSecurityConfig.from_env().
    All values are resolved from environment variables; the defaults
    represent sensible production baselines.
    """

    #  Extension policy 
    allowed_extensions: FrozenSet[str] = field(
        default_factory=lambda: DEFAULT_ALLOWED_EXTENSIONS,
    )

    #  MIME registry 
    mime_to_ext: dict[str, str] = field(
        default_factory=lambda: dict(DEFAULT_MIME_TO_EXT),
    )

    #  Per-category size limits (bytes) 
    size_limits: dict[str, int] = field(default_factory=dict)

    #  Quarantine directory 
    quarantine_dir: Path = field(default_factory=lambda: Path("/tmp/qatariprop_quarantine"))

    #  AV scanning 
    av_enabled: bool = True
    av_strict_mode: bool = True   # True = reject if scanner unavailable
    clamav_host: str = "127.0.0.1"
    clamav_port: int = 3310
    clamav_timeout: int = 30

    def __post_init__(self) -> None:
        if not self.size_limits:
            self.size_limits = self._default_size_limits()
        self.quarantine_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # Factory
    # ------------------------------------------------------------------

    @classmethod
    def from_env(cls) -> "UploadSecurityConfig":
        """
        Build config entirely from environment variables.

        Safe to call multiple times — each call re-reads the environment,
        supporting runtime configuration reloads in testing.
        """

        def _mb(key: str, default_mb: int) -> int:
            """Read an env var in MB and return bytes."""
            val = os.environ.get(key, str(default_mb))
            try:
                return int(val) * 1024 * 1024
            except ValueError:
                return default_mb * 1024 * 1024

        def _bool(key: str, default: bool) -> bool:
            val = os.environ.get(key, "").strip().lower()
            if val in ("1", "true", "yes", "on"):
                return True
            if val in ("0", "false", "no", "off"):
                return False
            return default

        # -- Extension whitelist override --
        ext_override = os.environ.get("UPLOAD_ALLOWED_EXTENSIONS", "").strip()
        if ext_override:
            allowed = frozenset(
                e.lstrip(".").lower().strip()
                for e in ext_override.split(",")
                if e.strip()
            )
        else:
            allowed = DEFAULT_ALLOWED_EXTENSIONS

        # -- Size limits --
        size_limits = {
            "images":       _mb("UPLOAD_MAX_SIZE_IMAGES_MB",       10),
            "documents":    _mb("UPLOAD_MAX_SIZE_DOCUMENTS_MB",     25),
            "contracts":    _mb("UPLOAD_MAX_SIZE_CONTRACTS_MB",     50),
            "certificates": _mb("UPLOAD_MAX_SIZE_CERTIFICATES_MB",  15),
            "attachments":  _mb("UPLOAD_MAX_SIZE_ATTACHMENTS_MB",   20),
            "spreadsheets": _mb("UPLOAD_MAX_SIZE_SPREADSHEETS_MB",  25),
            "default":      _mb("UPLOAD_MAX_SIZE_DEFAULT_MB",       20),
        }

        # -- Quarantine --
        q_dir_str = os.environ.get(
            "UPLOAD_QUARANTINE_DIR",
            "/tmp/qatariprop_quarantine",
        )
        quarantine_dir = Path(q_dir_str)

        return cls(
            allowed_extensions = allowed,
            mime_to_ext        = dict(DEFAULT_MIME_TO_EXT),
            size_limits        = size_limits,
            quarantine_dir     = quarantine_dir,
            av_enabled         = _bool("UPLOAD_AV_ENABLED",   True),
            av_strict_mode     = _bool("UPLOAD_AV_STRICT_MODE", True),
            clamav_host        = os.environ.get("CLAMAV_HOST", "127.0.0.1"),
            clamav_port        = int(os.environ.get("CLAMAV_PORT", "3310")),
            clamav_timeout     = int(os.environ.get("CLAMAV_TIMEOUT", "30")),
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _default_size_limits() -> dict[str, int]:
        return {
            "images":       10 * 1024 * 1024,
            "documents":    25 * 1024 * 1024,
            "contracts":    50 * 1024 * 1024,
            "certificates": 15 * 1024 * 1024,
            "attachments":  20 * 1024 * 1024,
            "spreadsheets": 25 * 1024 * 1024,
            "default":      20 * 1024 * 1024,
        }

    def get_size_limit(self, category: str) -> int:
        """Return the byte limit for a given upload category."""
        limit_key = CATEGORY_SIZE_LIMIT_KEYS.get(category, "default")
        return self.size_limits.get(limit_key, self.size_limits["default"])

    def ext_from_mime(self, mime: str) -> str | None:
        """Return the canonical extension for a detected MIME type."""
        return self.mime_to_ext.get(mime)

    def allowed_declared_mimes_for_ext(self, ext: str) -> frozenset[str]:
        """Return the set of declared MIME types acceptable for a given extension."""
        return EXTENSION_MIME_GROUPS.get(ext.lower(), frozenset())

    @property
    def allowed_ext_display(self) -> str:
        """Human-readable list of allowed extensions for error messages."""
        return ", ".join(f".{e.upper()}" for e in sorted(self.allowed_extensions))
