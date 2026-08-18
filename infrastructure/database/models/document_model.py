"""
infrastructure/database/models/document_model.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Enterprise Document Management System — SQLAlchemy ORM.

Stores all uploaded files with rich metadata, entity relationships,
owner-scoped multi-tenancy, and full audit trail.
"""
from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger, Boolean, DateTime, ForeignKey, Index,
    Integer, String, Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

if TYPE_CHECKING:
    from infrastructure.database.models.user_model import UserORM

from infrastructure.database.base import Base


class DocumentORM(Base):
    """
    Central document registry.

    Every uploaded file — contract PDFs, QID scans, property photos,
    payment receipts, maintenance photos — lives here with full metadata
    and linkage to its parent entity.
    """
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    #  Multi-tenancy (Row-Level Security) 
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False, index=True
    )

    #  File identity 
    file_name: Mapped[str] = mapped_column(String(300), nullable=False)          # safe stored name
    original_name: Mapped[str] = mapped_column(String(500), nullable=False)      # user's original filename
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    extension: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    file_size: Mapped[int] = mapped_column(BigInteger, nullable=False)            # bytes
    storage_path: Mapped[str] = mapped_column(String(1000), nullable=False)       # relative path on disk
    checksum_sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)

    #  Entity relationship (polymorphic) 
    related_entity_type: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)
    # Possible values: property, tenant, contract, payment, maintenance, owner, invoice
    related_entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)

    #  Classification 
    category: Mapped[str] = mapped_column(String(50), nullable=False, index=True, default="general")
    # Values: contract, qid, passport, property_photo, receipt, invoice,
    #         maintenance_photo, financial, legal, other, general

    tags: Mapped[str] = mapped_column(Text, default="")                          # comma-separated
    description: Mapped[str] = mapped_column(Text, default="")

    #  Access control 
    is_private: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)

    #  System-generated PDFs 
    is_generated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # True = produced by the PDF engine (not user-uploaded)

    #  Upload metadata 
    uploaded_by: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False
    )
    upload_ip: Mapped[str] = mapped_column(String(45), default="")               # IPv4/IPv6
    user_agent: Mapped[str] = mapped_column(String(500), default="")

    #  Thumbnail 
    thumbnail_path: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    has_preview: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    #  Soft delete / lifecycle 
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    deleted_by: Mapped[int | None] = mapped_column(Integer, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC).replace(tzinfo=None),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None),
    )

    #  Relationships 
    owner: Mapped[UserORM] = relationship(
        "UserORM", foreign_keys=[owner_id], lazy="joined"
    )
    uploader: Mapped[UserORM] = relationship(
        "UserORM", foreign_keys=[uploaded_by], lazy="joined"
    )

    #  Composite indexes for common query patterns 
    __table_args__ = (
        Index("ix_documents_entity", "related_entity_type", "related_entity_id"),
        Index("ix_documents_owner_category", "owner_id", "category"),
        Index("ix_documents_owner_active", "owner_id", "deleted_at", "is_archived"),
    )

    @property
    def file_size_human(self) -> str:
        """Human-readable file size."""
        size = self.file_size
        for unit in ("B", "KB", "MB", "GB"):
            if size < 1024:
                return f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} TB"

    @property
    def tags_list(self) -> list[str]:
        """Parse tags string into a list."""
        if not self.tags:
            return []
        return [t.strip() for t in self.tags.split(",") if t.strip()]

    @property
    def is_image(self) -> bool:
        return self.extension.lower() in {"jpg", "jpeg", "png", "webp", "gif"}

    @property
    def is_pdf(self) -> bool:
        return self.extension.lower() == "pdf"

    @property
    def is_deleted(self) -> bool:
        return self.deleted_at is not None

    def __repr__(self) -> str:
        return (
            f"<DocumentORM id={self.id} "
            f"name={self.original_name!r} "
            f"category={self.category!r} "
            f"entity={self.related_entity_type}:{self.related_entity_id}>"
        )
