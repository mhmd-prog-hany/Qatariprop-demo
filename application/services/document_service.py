"""
application/services/document_service.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Enterprise Document Management Service — Multi-Tenant Edition.

Orchestrates the upload pipeline, validation, storage, deduplication,
entity linking, and metadata management for QatariProp's DMS.

Multi-tenancy integration:
    This service relies on the TenantContext being set by the web layer's
    get_current_user() dependency *before* any method is called.  The
    repository layer then reads the context automatically — this service
    does NOT pass owner_id explicitly to the repository.

    The current_user parameter is retained only where the User object itself
    is needed (e.g. for upload_ip / user_agent metadata or the user's role
    check in get_document).  All owner scoping is handled by TenantContext.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

from domain.models.user import User
from infrastructure.database.models.document_model import DocumentORM
from infrastructure.database.repositories.document_repository import (
    SQLAlchemyDocumentRepository,
)
from infrastructure.multitenancy.context import require_tenant_context
from infrastructure.storage import (
    StorageBackend,
    StorageValidationError,
    UploadResult,
    get_storage_backend,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# DTOs / Constants
# ---------------------------------------------------------------------------

VALID_CATEGORIES = frozenset({
    "contract", "qid", "passport", "property_photo",
    "receipt", "invoice", "maintenance_photo", "financial",
    "legal", "generated", "general", "other",
})

VALID_ENTITY_TYPES = frozenset({
    "property", "tenant", "contract", "payment", "maintenance", "user",
})

CATEGORY_LABEL_MAP = {
    "contract":          "عقد إيجار",
    "qid":               "بطاقة هوية",
    "passport":          "جواز سفر",
    "property_photo":    "صورة العقار",
    "receipt":           "إيصال",
    "invoice":           "فاتورة",
    "maintenance_photo": "صورة صيانة",
    "financial":         "مستند مالي",
    "legal":             "مستند قانوني",
    "generated":         "وثيقة نظام",
    "general":           "عام",
    "other":             "أخرى",
}


@dataclass
class DocumentUploadRequest:
    """Input DTO for document upload."""
    file_data: bytes
    original_filename: str
    category: str = "general"
    entity_type: str | None = None
    entity_id: int | None = None
    description: str = ""
    tags: str = ""
    is_private: bool = False
    upload_ip: str = ""
    user_agent: str = ""


@dataclass
class DocumentResponseDTO:
    """Output DTO for API/UI responses."""
    id: int
    file_name: str
    original_name: str
    mime_type: str
    extension: str
    file_size: int
    file_size_human: str
    category: str
    category_label: str
    tags_list: list[str]
    description: str
    is_private: bool
    is_archived: bool
    is_generated: bool
    is_image: bool
    is_pdf: bool
    has_preview: bool
    thumbnail_path: str | None
    storage_path: str
    related_entity_type: str | None
    related_entity_id: int | None
    created_at: str
    updated_at: str
    checksum_sha256: str

    @classmethod
    def from_orm(cls, doc: DocumentORM) -> "DocumentResponseDTO":
        return cls(
            id                  = doc.id,
            file_name           = doc.file_name,
            original_name       = doc.original_name,
            mime_type           = doc.mime_type,
            extension           = doc.extension,
            file_size           = doc.file_size,
            file_size_human     = doc.file_size_human,
            category            = doc.category,
            category_label      = CATEGORY_LABEL_MAP.get(doc.category, doc.category),
            tags_list           = doc.tags_list,
            description         = doc.description,
            is_private          = doc.is_private,
            is_archived         = doc.is_archived,
            is_generated        = doc.is_generated,
            is_image            = doc.is_image,
            is_pdf              = doc.is_pdf,
            has_preview         = doc.has_preview,
            thumbnail_path      = doc.thumbnail_path,
            storage_path        = doc.storage_path,
            related_entity_type = doc.related_entity_type,
            related_entity_id   = doc.related_entity_id,
            created_at          = doc.created_at.strftime("%Y-%m-%d %H:%M"),
            updated_at          = doc.updated_at.strftime("%Y-%m-%d %H:%M"),
            checksum_sha256     = doc.checksum_sha256,
        )


@dataclass
class DocumentStorageStats:
    """Storage usage statistics for an owner."""
    total_count: int
    total_bytes: int
    total_human: str
    by_category: dict[str, int] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Service
# ---------------------------------------------------------------------------

class DocumentService:
    """
    Core Document Management Service.

    Multi-tenancy contract:
    
    The TenantContext MUST be set by the web dependency layer before any
    method is called.  The service and its repository read the context
    automatically — no owner_id is passed explicitly.

    The current_user parameter on public methods is used ONLY for:
      - Metadata (upload_ip, user_agent)
      - Audit trail (uploaded_by, deleted_by)
      - Role-sensitive logic where the User object is required

    Responsibilities:
    
    - Input validation (category, entity type, entity pairing)
    - Duplicate detection via SHA-256 checksum
    - Storage orchestration (save / read / delete)
    - Metadata persistence
    - Entity linking
    - Search and filtering
    - Soft-delete lifecycle
    """

    def __init__(
        self,
        repository: SQLAlchemyDocumentRepository,
        storage: StorageBackend | None = None,
    ) -> None:
        self._repo    = repository
        self._storage = storage or get_storage_backend()

    # ------------------------------------------------------------------
    # Upload pipeline
    # ------------------------------------------------------------------

    def upload(
        self,
        request: DocumentUploadRequest,
        current_user: User,
    ) -> DocumentResponseDTO:
        """
        Full upload pipeline:

        1. Validate category + entity linkage
        2. Store file bytes via the storage backend
        3. Deduplicate via SHA-256 checksum (per-tenant)
        4. Persist metadata (owner_id comes from TenantContext)
        5. Return response DTO

        Raises:
            StorageValidationError: for invalid file type / size
            ValueError: for invalid category / entity_type combo
        """
        #  Validate category 
        if request.category not in VALID_CATEGORIES:
            raise ValueError(
                f"Invalid category '{request.category}'. "
                f"Valid: {', '.join(sorted(VALID_CATEGORIES))}"
            )

        #  Validate entity link (both or neither) 
        if request.entity_type and request.entity_type not in VALID_ENTITY_TYPES:
            raise ValueError(f"Invalid entity_type '{request.entity_type}'.")
        if bool(request.entity_type) != bool(request.entity_id is not None):
            raise ValueError(
                "Both entity_type and entity_id must be provided together."
            )

        #  Require a live TenantContext 
        # This will raise RuntimeError if no context is set, acting as
        # a hard safety net in case the route forgot the dependency.
        ctx = require_tenant_context()

        #  Persist to storage 
        try:
            result: UploadResult = self._storage.save(
                file_data         = request.file_data,
                original_filename = request.original_filename,
                category          = request.category,
                owner_id          = ctx.owner_id,
            )
        except StorageValidationError:
            raise  # Router converts this to a user-visible message

        #  Deduplication 
        existing = self._repo.get_by_checksum(result.checksum_sha256)
        if existing:
            logger.info(
                "Duplicate upload by user=%s (owner=%d): %s (sha256=%s…)",
                current_user.username, ctx.owner_id,
                request.original_filename, result.checksum_sha256[:12],
            )
            # Remove the redundant file we just saved
            self._storage.delete(result.storage_path)
            return DocumentResponseDTO.from_orm(existing)

        #  Persist metadata 
        # owner_id is injected from TenantContext inside repo.create()
        doc = self._repo.create(
            owner_id            = ctx.owner_id,
            uploaded_by         = current_user.id,
            file_name           = result.file_name,
            original_name       = result.original_name,
            mime_type           = result.mime_type,
            extension           = result.extension,
            file_size           = result.file_size,
            storage_path        = result.storage_path,
            checksum_sha256     = result.checksum_sha256,
            category            = request.category,
            description         = request.description,
            tags                = request.tags,
            is_private          = request.is_private,
            related_entity_type = request.entity_type,
            related_entity_id   = request.entity_id,
            thumbnail_path      = result.thumbnail_path,
            has_preview         = result.thumbnail_path is not None,
            upload_ip           = request.upload_ip,
            user_agent          = request.user_agent,
        )

        logger.info(
            "Document uploaded: id=%d name=%r owner=%d user=%s",
            doc.id, doc.original_name, ctx.owner_id, current_user.username,
        )
        return DocumentResponseDTO.from_orm(doc)

    # ------------------------------------------------------------------
    # Read operations
    # ------------------------------------------------------------------

    def get_document(
        self,
        doc_id: int,
        current_user: User,
    ) -> DocumentORM:
        """
        Fetch a document with automatic tenant scoping.

        The repository's get_by_id() calls apply_owner_filter() internally,
        so owners see only their own documents and admins see everything.

        Raises:
            DocumentNotFoundError: if the document is missing or not owned
                by the current tenant.
        """
        doc = self._repo.get_by_id(doc_id)
        if not doc:
            from domain.exceptions import DocumentNotFoundError
            raise DocumentNotFoundError(f"Document {doc_id} not found.")
        return doc

    def list_for_entity(
        self,
        entity_type: str,
        entity_id: int,
        current_user: User,
        category: str | None = None,
    ) -> list[DocumentResponseDTO]:
        """
        All documents linked to an entity, scoped to the current tenant.
        """
        docs = self._repo.list_by_entity(
            entity_type      = entity_type,
            entity_id        = entity_id,
            category         = category,
        )
        return [DocumentResponseDTO.from_orm(d) for d in docs]

    def list_documents(
        self,
        current_user: User,
        category: str | None = None,
        entity_type: str | None = None,
        search: str | None = None,
        tags: list[str] | None = None,
        include_archived: bool = False,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[DocumentResponseDTO], int]:
        """
        Paginated document vault — scoped automatically by TenantContext.
        """
        docs, total = self._repo.list_for_owner(
            category         = category,
            entity_type      = entity_type,
            search           = search,
            tags             = tags,
            include_archived = include_archived,
            page             = page,
            page_size        = page_size,
        )
        return [DocumentResponseDTO.from_orm(d) for d in docs], total

    def get_storage_stats(self, current_user: User) -> DocumentStorageStats:
        """Storage usage for the current tenant."""
        by_cat      = self._repo.count_by_category()
        total_count = sum(by_cat.values())
        total_bytes = self._repo.total_storage_bytes()
        return DocumentStorageStats(
            total_count = total_count,
            total_bytes = total_bytes,
            total_human = _human_bytes(total_bytes),
            by_category = by_cat,
        )

    # ------------------------------------------------------------------
    # Serve file bytes
    # ------------------------------------------------------------------

    def read_file_bytes(self, doc: DocumentORM) -> bytes:
        """Read raw bytes from the storage backend."""
        return self._storage.read(doc.storage_path)

    def get_absolute_path(self, doc: DocumentORM):
        """Resolve an absolute filesystem path for the document."""
        return self._storage.get_absolute_path(doc.storage_path)

    # ------------------------------------------------------------------
    # Update metadata
    # ------------------------------------------------------------------

    def update_metadata(
        self,
        doc_id: int,
        current_user: User,
        description: str | None = None,
        tags: str | None = None,
        category: str | None = None,
        is_private: bool | None = None,
        is_archived: bool | None = None,
    ) -> DocumentResponseDTO:
        """
        Update document metadata.

        Ownership is enforced inside the repository via assert_owns().
        """
        doc = self.get_document(doc_id, current_user)
        if category and category not in VALID_CATEGORIES:
            raise ValueError(f"Invalid category '{category}'.")

        updated = self._repo.update(
            doc,
            description = description,
            tags        = tags,
            category    = category,
            is_private  = is_private,
            is_archived = is_archived,
        )
        return DocumentResponseDTO.from_orm(updated)

    # ------------------------------------------------------------------
    # Delete
    # ------------------------------------------------------------------

    def delete_document(self, doc_id: int, current_user: User) -> None:
        """
        Soft-delete a document.

        - Removes the physical file from storage.
        - Marks the metadata record as deleted.
        - Ownership is enforced in the repository via assert_owns().
        """
        doc = self.get_document(doc_id, current_user)

        # Remove physical files first
        self._storage.delete(doc.storage_path)
        if doc.thumbnail_path:
            self._storage.delete(doc.thumbnail_path)

        # Soft-delete the metadata (assert_owns is called inside repo)
        self._repo.soft_delete(doc, deleted_by=current_user.id)

    # ------------------------------------------------------------------
    # System-generated PDF registration
    # ------------------------------------------------------------------

    def register_generated_pdf(
        self,
        pdf_bytes: bytes,
        filename: str,
        category: str,
        owner_id: int,
        entity_type: str | None,
        entity_id: int | None,
        description: str = "",
        uploader_user_id: int | None = None,
    ) -> DocumentORM:
        """
        Register a PDF generated by the PDF engine into the document system.

        Used by PDFService to link generated reports/contracts to entities.
        owner_id is passed explicitly here because this may be called from
        system jobs where the TenantContext is pre-set via tenant_scope().
        """
        import hashlib
        checksum = hashlib.sha256(pdf_bytes).hexdigest()

        # Avoid re-registering an identical generated PDF
        if entity_type and entity_id:
            existing = self._repo.get_by_checksum(checksum)
            if existing:
                return existing

        result = self._storage.save(
            file_data         = pdf_bytes,
            original_filename = filename,
            category          = "generated",
            owner_id          = owner_id,
        )

        doc = self._repo.create(
            owner_id            = owner_id,
            uploaded_by         = uploader_user_id or owner_id,
            file_name           = result.file_name,
            original_name       = result.original_name,
            mime_type           = "application/pdf",
            extension           = "pdf",
            file_size           = result.file_size,
            storage_path        = result.storage_path,
            checksum_sha256     = result.checksum_sha256,
            category            = category,
            description         = description,
            is_private          = False,
            is_generated        = True,
            related_entity_type = entity_type,
            related_entity_id   = entity_id,
            has_preview         = False,
        )
        return doc


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _human_bytes(size: int) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024:
            return f"{size:.1f} {unit}"
        size //= 1024
    return f"{size:.1f} PB"
