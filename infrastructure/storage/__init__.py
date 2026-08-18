"""
infrastructure/storage/__init__.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Storage abstraction layer for QatariProp Document Management.

Provides a clean interface between the application layer and the
underlying storage mechanism (local filesystem, S3-compatible, etc.).

Architecture:
  StorageBackend (ABC) → LocalFileSystemStorage (default)
                       → S3Storage (future)
                       → AzureBlobStorage (future)
"""
from __future__ import annotations

import hashlib
import io
import logging
import os
import re
import shutil
import uuid
from abc import ABC, abstractmethod
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Allowed file types — security whitelist
# ---------------------------------------------------------------------------

ALLOWED_MIME_TYPES: dict[str, str] = {
    # Images
    "image/jpeg":       "jpg",
    "image/jpg":        "jpg",
    "image/png":        "png",
    "image/webp":       "webp",
    "image/gif":        "gif",
    # Documents
    "application/pdf":  "pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet":       "xlsx",
    "application/msword":  "doc",
    "text/plain":          "txt",
}

ALLOWED_EXTENSIONS: frozenset[str] = frozenset(ALLOWED_MIME_TYPES.values())

# Hard file size limits by category (bytes)
SIZE_LIMITS: dict[str, int] = {
    "image":    10 * 1024 * 1024,   # 10 MB
    "pdf":      50 * 1024 * 1024,   # 50 MB
    "document": 25 * 1024 * 1024,   # 25 MB
    "default":  20 * 1024 * 1024,   # 20 MB
}

# Category → storage subdirectory mapping
CATEGORY_DIRS: dict[str, str] = {
    "contract":          "contracts",
    "qid":               "ids",
    "passport":          "ids",
    "property_photo":    "properties/photos",
    "receipt":           "receipts",
    "invoice":           "invoices",
    "maintenance_photo": "maintenance",
    "financial":         "financial",
    "legal":             "legal",
    "generated":         "generated",
    "general":           "general",
    "other":             "other",
}


# ---------------------------------------------------------------------------
# Value objects
# ---------------------------------------------------------------------------

class UploadResult:
    """Result returned by a successful upload."""
    __slots__ = (
        "file_name", "original_name", "storage_path",
        "mime_type", "extension", "file_size",
        "checksum_sha256", "thumbnail_path",
    )

    def __init__(
        self,
        file_name: str,
        original_name: str,
        storage_path: str,
        mime_type: str,
        extension: str,
        file_size: int,
        checksum_sha256: str,
        thumbnail_path: str | None = None,
    ) -> None:
        self.file_name        = file_name
        self.original_name    = original_name
        self.storage_path     = storage_path
        self.mime_type        = mime_type
        self.extension        = extension
        self.file_size        = file_size
        self.checksum_sha256  = checksum_sha256
        self.thumbnail_path   = thumbnail_path

    def __repr__(self) -> str:
        return (
            f"<UploadResult {self.original_name!r} "
            f"→ {self.storage_path!r} "
            f"({self.file_size:,} bytes)>"
        )


class StorageValidationError(Exception):
    """Raised when an upload fails security/business validation."""


# ---------------------------------------------------------------------------
# Abstract backend
# ---------------------------------------------------------------------------

class StorageBackend(ABC):
    """Abstract storage backend — implement for any provider."""

    @abstractmethod
    def save(
        self,
        file_data: bytes | BinaryIO,
        original_filename: str,
        category: str,
        owner_id: int,
    ) -> UploadResult:
        """Persist a file and return upload metadata."""
        ...

    @abstractmethod
    def delete(self, storage_path: str) -> bool:
        """Delete a file. Returns True on success."""
        ...

    @abstractmethod
    def get_absolute_path(self, storage_path: str) -> Path:
        """Resolve a storage_path to a filesystem Path."""
        ...

    @abstractmethod
    def exists(self, storage_path: str) -> bool:
        """Check whether a file exists in storage."""
        ...

    @abstractmethod
    def read(self, storage_path: str) -> bytes:
        """Read and return raw file bytes."""
        ...


# ---------------------------------------------------------------------------
# Local filesystem implementation
# ---------------------------------------------------------------------------

class LocalFileSystemStorage(StorageBackend):
    """
    Production-ready local filesystem storage backend.

    Directory layout:
      {base_dir}/{owner_id}/{category_subdir}/{YYYY}/{MM}/{safe_uuid_filename}

    Example:
      uploads/42/contracts/2026/05/abc123-contract.pdf
    """

    def __init__(self, base_dir: str | Path) -> None:
        self._base = Path(base_dir).resolve()
        self._base.mkdir(parents=True, exist_ok=True)
        logger.info("LocalFileSystemStorage initialised at %s", self._base)

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    def save(
        self,
        file_data: bytes | BinaryIO,
        original_filename: str,
        category: str,
        owner_id: int,
        # Optional context for security audit logging
        user_id: int | None = None,
        upload_ip: str = "",
        declared_content_type: str | None = None,
    ) -> UploadResult:
        # Read bytes
        if isinstance(file_data, (bytes, bytearray)):
            raw = bytes(file_data)
        else:
            raw = file_data.read()

        #  Phase 2: Enterprise security pipeline 
        # Run the full pipeline (MIME, extension, size, AV) before
        # any legacy validation. The pipeline raises UploadSecurityError
        # (subclass of StorageValidationError-compatible) on any violation.
        try:
            from infrastructure.upload_security.pipeline import (
                get_upload_security_pipeline,
            )
            from infrastructure.upload_security.errors import UploadSecurityError

            security_pipeline = get_upload_security_pipeline()
            sec_result = security_pipeline.validate(
                file_bytes            = raw,
                original_filename     = original_filename,
                category              = category,
                declared_content_type = declared_content_type,
                owner_id              = owner_id,
                user_id               = user_id,
                upload_ip             = upload_ip,
            )
            # Use the pipeline-authorised MIME type downstream
            _pipeline_detected_mime: str | None = sec_result.detected_mime
        except UploadSecurityError as exc:
            # Re-raise as StorageValidationError so existing callers are unaffected
            raise StorageValidationError(exc.message) from exc
        except ImportError:
            # Security subsystem not installed — fall back to legacy validation.
            # This preserves backward compatibility for existing deployments
            # that haven't yet installed python-magic / pyclamd.
            logger.warning(
                "Upload security pipeline unavailable (ImportError) — "
                "falling back to legacy validation for %r",
                original_filename,
            )
            _pipeline_detected_mime = None

        #  Legacy validation (kept for backward compatibility) 
        # Still runs as a defence-in-depth layer after the pipeline.
        self._validate(raw, original_filename)

        ext       = self._safe_extension(original_filename)
        # If the security pipeline detected a MIME, use it as the authority.
        # Otherwise fall back to the extension-derived MIME.
        mime_type = _pipeline_detected_mime or self._mime_from_ext(ext)
        checksum  = hashlib.sha256(raw).hexdigest()

        # Build destination path
        now          = datetime.now(UTC)
        subdir       = CATEGORY_DIRS.get(category, "general")
        rel_dir      = Path(str(owner_id)) / subdir / str(now.year) / f"{now.month:02d}"
        safe_uuid    = uuid.uuid4().hex
        safe_stem    = self._sanitise_stem(Path(original_filename).stem)
        file_name    = f"{safe_uuid}_{safe_stem}.{ext}"
        rel_path     = rel_dir / file_name
        abs_dir      = self._base / rel_dir
        abs_path     = self._base / rel_path

        abs_dir.mkdir(parents=True, exist_ok=True)
        abs_path.write_bytes(raw)

        logger.info(
            "Stored %s → %s (%d bytes, sha256=%s…)",
            original_filename, rel_path, len(raw), checksum[:12],
        )

        # Optional thumbnail for images
        thumbnail_path: str | None = None
        if ext in ("jpg", "jpeg", "png", "webp"):
            thumbnail_path = self._make_thumbnail(raw, abs_dir, safe_uuid, ext)

        return UploadResult(
            file_name       = file_name,
            original_name   = original_filename,
            storage_path    = str(rel_path),
            mime_type       = mime_type,
            extension       = ext,
            file_size       = len(raw),
            checksum_sha256 = checksum,
            thumbnail_path  = thumbnail_path,
        )

    def delete(self, storage_path: str) -> bool:
        abs_path = self.get_absolute_path(storage_path)
        if abs_path.exists():
            abs_path.unlink()
            # Clean up thumbnail if it exists
            thumb = abs_path.parent / f"thumb_{abs_path.name}"
            if thumb.exists():
                thumb.unlink()
            logger.info("Deleted %s", storage_path)
            return True
        logger.warning("Delete requested but file not found: %s", storage_path)
        return False

    def get_absolute_path(self, storage_path: str) -> Path:
        # Prevent directory traversal
        rel = Path(storage_path)
        abs_path = (self._base / rel).resolve()
        if not str(abs_path).startswith(str(self._base)):
            raise StorageValidationError(
                f"Path traversal attempt detected: {storage_path!r}"
            )
        return abs_path

    def exists(self, storage_path: str) -> bool:
        try:
            return self.get_absolute_path(storage_path).exists()
        except StorageValidationError:
            return False

    def read(self, storage_path: str) -> bytes:
        abs_path = self.get_absolute_path(storage_path)
        if not abs_path.exists():
            raise FileNotFoundError(f"Document not found: {storage_path!r}")
        return abs_path.read_bytes()

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------

    def _validate(self, raw: bytes, filename: str) -> None:
        ext = self._safe_extension(filename)

        if ext not in ALLOWED_EXTENSIONS:
            raise StorageValidationError(
                f"File type '{ext}' is not permitted. "
                f"Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}"
            )

        # Magic-byte check for common dangerous content
        self._check_magic_bytes(raw, ext)

        # Size limit
        limit_key = "image" if ext in ("jpg","jpeg","png","webp","gif") \
                    else "pdf" if ext == "pdf" \
                    else "document"
        limit = SIZE_LIMITS.get(limit_key, SIZE_LIMITS["default"])
        if len(raw) > limit:
            limit_mb = limit // (1024 * 1024)
            raise StorageValidationError(
                f"File exceeds maximum size of {limit_mb} MB "
                f"for {limit_key} type."
            )

    @staticmethod
    def _check_magic_bytes(raw: bytes, ext: str) -> None:
        """Rudimentary magic-byte validation to reject mis-typed executables."""
        # Reject Windows PE / ELF executables regardless of extension
        if raw[:2] == b"MZ" or raw[:4] == b"\x7fELF":
            raise StorageValidationError(
                "Executable files are not permitted."
            )
        # Reject ZIP-based files claiming to be images
        if ext in ("jpg", "jpeg", "png", "webp") and raw[:4] == b"PK\x03\x04":
            raise StorageValidationError(
                "Invalid file content for image type."
            )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _safe_extension(filename: str) -> str:
        suffix = Path(filename).suffix.lstrip(".").lower()
        if suffix not in ALLOWED_EXTENSIONS:
            return "bin"
        return suffix

    @staticmethod
    def _mime_from_ext(ext: str) -> str:
        reverse = {v: k for k, v in ALLOWED_MIME_TYPES.items()}
        return reverse.get(ext, "application/octet-stream")

    @staticmethod
    def _sanitise_stem(stem: str) -> str:
        """Remove special chars from filename stem, keep alphanumeric/hyphens."""
        safe = re.sub(r"[^\w\-]", "_", stem)[:50]
        return safe or "file"

    def _make_thumbnail(
        self,
        raw: bytes,
        dest_dir: Path,
        uuid_hex: str,
        ext: str,
    ) -> str | None:
        """Generate a 300×300 thumbnail. Returns storage path or None."""
        try:
            from PIL import Image  # type: ignore[import]

            img = Image.open(io.BytesIO(raw))
            img.thumbnail((300, 300), Image.LANCZOS)

            thumb_name = f"thumb_{uuid_hex}.jpg"
            thumb_path = dest_dir / thumb_name
            img.convert("RGB").save(thumb_path, "JPEG", quality=75, optimize=True)

            # Return path relative to base
            rel = thumb_path.relative_to(self._base)
            return str(rel)
        except Exception as exc:
            logger.debug("Thumbnail generation skipped: %s", exc)
            return None


# ---------------------------------------------------------------------------
# Module-level factory
# ---------------------------------------------------------------------------

_backend: StorageBackend | None = None


def get_storage_backend() -> StorageBackend:
    """Return the configured storage backend (singleton)."""
    global _backend
    if _backend is None:
        from infrastructure.config.settings import get_settings
        settings = get_settings()
        _backend = LocalFileSystemStorage(settings.UPLOAD_DIR)
    return _backend
