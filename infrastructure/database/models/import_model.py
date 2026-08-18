"""
infrastructure/database/models/import_model.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Bulk Import/Export Engine — ORM Models.
Tracks import jobs, validation results, history.
"""
from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from infrastructure.database.base import Base


class ImportJobORM(Base):
    """Tracks each bulk import operation."""
    __tablename__ = "import_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)

    reference: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    entity_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    # properties | tenants | contracts | expenses | commissions | units

    file_name: Mapped[str] = mapped_column(String(300), nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), default="")
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0)

    status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending", index=True)
    # pending | validating | validated | importing | completed | failed | rolled_back

    total_rows: Mapped[int] = mapped_column(Integer, default=0)
    valid_rows: Mapped[int] = mapped_column(Integer, default=0)
    invalid_rows: Mapped[int] = mapped_column(Integer, default=0)
    imported_rows: Mapped[int] = mapped_column(Integer, default=0)
    skipped_rows: Mapped[int] = mapped_column(Integer, default=0)
    duplicate_rows: Mapped[int] = mapped_column(Integer, default=0)

    # JSON arrays of validation errors/warnings
    validation_errors_json: Mapped[str] = mapped_column(Text, default="[]")
    validation_warnings_json: Mapped[str] = mapped_column(Text, default="[]")
    import_log_json: Mapped[str] = mapped_column(Text, default="[]")

    # Preview data (first 10 rows in JSON for UI preview)
    preview_json: Mapped[str] = mapped_column(Text, default="[]")

    error_message: Mapped[str] = mapped_column(Text, default="")
    rollback_performed: Mapped[bool] = mapped_column(Boolean, default=False)

    triggered_by: Mapped[str] = mapped_column(String(100), default="")
    processing_duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None), index=True)
    validated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    def __repr__(self) -> str:
        return f"<ImportJobORM id={self.id} ref={self.reference!r} entity={self.entity_type!r} status={self.status!r}>"
