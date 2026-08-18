"""
infrastructure/database/repositories/document_repository.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
SQLAlchemy repository for Document Management.

Multi-tenancy: all queries are automatically scoped via TenantContext,
consistent with every other repository in QatariProp.
The explicit owner_id / is_admin parameters that existed in V3 have been
replaced with the canonical apply_owner_filter() / require_tenant_context()
guards — keeping the isolation guarantee centralised in the guards module.

DocumentORM-specific note: DocumentORM does NOT expose a generic
"owner_id FK to properties table" pattern — it has its own owner_id column
backed by users.id.  The guards module handles this identically.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from infrastructure.database.models.document_model import DocumentORM
from infrastructure.multitenancy.context import require_tenant_context
from infrastructure.multitenancy.guards import (
    apply_owner_filter,
    apply_owner_filter_optional,
    assert_owns,
)

logger = logging.getLogger(__name__)


class SQLAlchemyDocumentRepository:
    """
    Repository for DocumentORM entities.

    All queries are automatically scoped to the current TenantContext's
    owner_id via apply_owner_filter().  Admin users bypass the filter
    and can see all documents (can_bypass_tenant_filter == True).

    The repository never accepts owner_id or is_admin as explicit
    parameters — callers set up the TenantContext before calling.
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    # ------------------------------------------------------------------
    # Create
    # ------------------------------------------------------------------

    def create(self, **kwargs: Any) -> DocumentORM:
        """
        Persist a new document record.

        If owner_id is not provided in kwargs, it is automatically taken
        from the current TenantContext.  This ensures every document is
        always owned by the authenticated tenant.
        """
        if "owner_id" not in kwargs:
            ctx = require_tenant_context()
            kwargs["owner_id"] = ctx.owner_id

        doc = DocumentORM(**kwargs)
        self._session.add(doc)
        self._session.flush()
        logger.debug(
            "Document created: id=%s name=%r owner=%s",
            doc.id, doc.original_name, doc.owner_id,
        )
        return doc

    # ------------------------------------------------------------------
    # Read — single
    # ------------------------------------------------------------------

    def get_by_id(self, doc_id: int) -> DocumentORM | None:
        """
        Fetch a single document by primary key.

        Tenant filter applied automatically:
          - Owner: returns the doc only if it belongs to them.
          - Admin: returns the doc regardless of owner.
          - Not found / soft-deleted: returns None.
        """
        stmt = (
            select(DocumentORM)
            .where(DocumentORM.id == doc_id)
            .where(DocumentORM.deleted_at.is_(None))
        )
        stmt = apply_owner_filter(stmt, DocumentORM)
        return self._session.execute(stmt).scalar_one_or_none()

    def get_by_checksum(self, checksum: str) -> DocumentORM | None:
        """
        Look up an existing (non-deleted) document by SHA-256 checksum.

        Scoped to the current tenant — duplicate detection is per-owner.
        """
        ctx = require_tenant_context()
        stmt = (
            select(DocumentORM)
            .where(
                DocumentORM.checksum_sha256 == checksum,
                DocumentORM.owner_id == ctx.owner_id,
                DocumentORM.deleted_at.is_(None),
            )
        )
        return self._session.execute(stmt).scalar_one_or_none()

    # ------------------------------------------------------------------
    # Read — lists
    # ------------------------------------------------------------------

    def list_by_entity(
        self,
        entity_type: str,
        entity_id: int,
        category: str | None = None,
        include_archived: bool = False,
    ) -> list[DocumentORM]:
        """
        All documents linked to a specific entity (property, tenant, etc.).

        Tenant filter is injected automatically.
        """
        stmt = (
            select(DocumentORM)
            .where(
                DocumentORM.related_entity_type == entity_type,
                DocumentORM.related_entity_id == entity_id,
                DocumentORM.deleted_at.is_(None),
            )
            .order_by(DocumentORM.created_at.desc())
        )
        stmt = apply_owner_filter(stmt, DocumentORM)

        if category:
            stmt = stmt.where(DocumentORM.category == category)
        if not include_archived:
            stmt = stmt.where(DocumentORM.is_archived.is_(False))

        return list(self._session.execute(stmt).scalars().all())

    def list_for_owner(
        self,
        category: str | None = None,
        entity_type: str | None = None,
        search: str | None = None,
        tags: list[str] | None = None,
        include_archived: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[DocumentORM], int]:
        """
        Paginated document listing for the current owner's vault.

        The owner_id filter comes from TenantContext — no explicit
        owner_id parameter is needed.
        """
        ctx = require_tenant_context()

        # Build base filter — scope to the current owner's documents.
        # Admin bypass: if can_bypass_tenant_filter, ctx.effective_owner_id
        # is None and we show all documents.
        if ctx.can_bypass_tenant_filter:
            base = DocumentORM.deleted_at.is_(None)
        else:
            base = and_(
                DocumentORM.owner_id == ctx.owner_id,
                DocumentORM.deleted_at.is_(None),
            )

        if not include_archived:
            base = and_(base, DocumentORM.is_archived.is_(False))
        if category:
            base = and_(base, DocumentORM.category == category)
        if entity_type:
            base = and_(base, DocumentORM.related_entity_type == entity_type)
        if search:
            like = f"%{search}%"
            base = and_(
                base,
                or_(
                    DocumentORM.original_name.ilike(like),
                    DocumentORM.description.ilike(like),
                    DocumentORM.tags.ilike(like),
                ),
            )
        if tags:
            for tag in tags:
                base = and_(base, DocumentORM.tags.ilike(f"%{tag}%"))

        count_stmt = select(func.count()).select_from(DocumentORM).where(base)
        total = self._session.execute(count_stmt).scalar_one()

        stmt = (
            select(DocumentORM)
            .where(base)
            .order_by(DocumentORM.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        docs = list(self._session.execute(stmt).scalars().all())
        return docs, total

    # ------------------------------------------------------------------
    # Stats
    # ------------------------------------------------------------------

    def count_by_category(self) -> dict[str, int]:
        """
        Document counts grouped by category for the current owner.
        Admin sees counts for ALL owners combined.
        """
        stmt = (
            select(DocumentORM.category, func.count().label("cnt"))
            .where(
                DocumentORM.deleted_at.is_(None),
                DocumentORM.is_archived.is_(False),
            )
            .group_by(DocumentORM.category)
        )
        stmt = apply_owner_filter(stmt, DocumentORM)
        rows = self._session.execute(stmt).all()
        return {row.category: row.cnt for row in rows}

    def total_storage_bytes(self) -> int:
        """Total bytes used by all active documents for the current owner."""
        stmt = (
            select(func.coalesce(func.sum(DocumentORM.file_size), 0))
            .where(DocumentORM.deleted_at.is_(None))
        )
        stmt = apply_owner_filter(stmt, DocumentORM)
        return int(self._session.execute(stmt).scalar_one())

    # ------------------------------------------------------------------
    # Update
    # ------------------------------------------------------------------

    def update(
        self,
        doc: DocumentORM,
        description: str | None = None,
        tags: str | None = None,
        category: str | None = None,
        is_private: bool | None = None,
        is_archived: bool | None = None,
    ) -> DocumentORM:
        """
        Update document metadata.

        assert_owns() is called to prevent cross-tenant modification.
        Admins are always allowed through.
        """
        assert_owns(doc.owner_id, "document")

        if description is not None:
            doc.description = description
        if tags is not None:
            doc.tags = tags
        if category is not None:
            doc.category = category
        if is_private is not None:
            doc.is_private = is_private
        if is_archived is not None:
            doc.is_archived = is_archived

        doc.updated_at = datetime.now(UTC).replace(tzinfo=None)
        self._session.flush()
        return doc

    # ------------------------------------------------------------------
    # Soft delete
    # ------------------------------------------------------------------

    def soft_delete(self, doc: DocumentORM, deleted_by: int) -> None:
        """
        Mark a document as deleted (soft-delete).

        assert_owns() prevents cross-tenant deletion.
        """
        assert_owns(doc.owner_id, "document")
        doc.deleted_at = datetime.now(UTC).replace(tzinfo=None)
        doc.deleted_by = deleted_by
        self._session.flush()
        logger.info(
            "Document %d soft-deleted by user %d (owner=%d)",
            doc.id, deleted_by, doc.owner_id,
        )
