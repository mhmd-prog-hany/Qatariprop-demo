"""
tests/unit/documents/test_document_service.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Unit tests for the Document Management System.

Tests:
- Storage backend (upload, validate, delete, path traversal)
- DocumentService (upload, dedup, list, delete)
- StorageValidationError on bad files
"""
from __future__ import annotations

import hashlib
import io
from unittest.mock import MagicMock

import pytest

from infrastructure.storage import (
    ALLOWED_EXTENSIONS,
    LocalFileSystemStorage,
    StorageValidationError,
    UploadResult,
)


#  Fixtures 

@pytest.fixture
def tmp_storage(tmp_path):
    """A LocalFileSystemStorage backed by a temp directory."""
    return LocalFileSystemStorage(tmp_path)


@pytest.fixture
def minimal_pdf_bytes():
    """Minimal valid PDF bytes (not a real PDF but passes size checks)."""
    return b"%PDF-1.4 1 0 obj<</Type/Catalog>>endobj\n%%EOF"


@pytest.fixture
def jpeg_bytes():
    """Minimal JPEG magic bytes (SOI marker + some content)."""
    return bytes([0xFF, 0xD8, 0xFF, 0xE0]) + b"\x00" * 20


@pytest.fixture
def fake_user():
    user = MagicMock()
    user.id = 42
    user.role = "owner"
    return user


# 
# LocalFileSystemStorage
# 

class TestLocalFileSystemStorageSave:

    def test_save_pdf_returns_upload_result(self, tmp_storage, minimal_pdf_bytes):
        result = tmp_storage.save(
            file_data         = minimal_pdf_bytes,
            original_filename = "contract.pdf",
            category          = "contract",
            owner_id          = 42,
        )
        assert isinstance(result, UploadResult)
        assert result.extension == "pdf"
        assert result.mime_type == "application/pdf"
        assert result.file_size == len(minimal_pdf_bytes)
        assert len(result.checksum_sha256) == 64

    def test_save_creates_file_on_disk(self, tmp_storage, minimal_pdf_bytes):
        result = tmp_storage.save(
            file_data         = minimal_pdf_bytes,
            original_filename = "doc.pdf",
            category          = "general",
            owner_id          = 1,
        )
        abs_path = tmp_storage.get_absolute_path(result.storage_path)
        assert abs_path.exists()
        assert abs_path.read_bytes() == minimal_pdf_bytes

    def test_save_organises_under_owner_dir(self, tmp_storage, minimal_pdf_bytes):
        result = tmp_storage.save(
            file_data         = minimal_pdf_bytes,
            original_filename = "x.pdf",
            category          = "contract",
            owner_id          = 99,
        )
        # storage path should start with owner id
        assert result.storage_path.startswith("99/")

    def test_save_rejects_disallowed_extension(self, tmp_storage):
        # Phase 2: pipeline now raises "not permitted" instead of "File type"
        with pytest.raises(StorageValidationError, match="not permitted"):
            tmp_storage.save(
                file_data         = b"some data",
                original_filename = "script.exe",
                category          = "general",
                owner_id          = 1,
            )

    def test_save_rejects_pe_executable_magic(self, tmp_storage):
        pe_bytes = b"MZ" + b"\x00" * 100 + b"fake exe payload"
        # Phase 2: pipeline MIME validator catches this as content mismatch
        with pytest.raises(StorageValidationError):
            tmp_storage.save(
                file_data         = pe_bytes,
                original_filename = "malicious.pdf",  # disguised as pdf
                category          = "general",
                owner_id          = 1,
            )

    def test_save_rejects_elf_binary(self, tmp_storage):
        elf_bytes = b"\x7fELF" + b"\x00" * 100
        # Phase 2: pipeline MIME validator catches this as content mismatch
        with pytest.raises(StorageValidationError):
            tmp_storage.save(
                file_data         = elf_bytes,
                original_filename = "virus.jpg",
                category          = "general",
                owner_id          = 1,
            )

    def test_save_rejects_oversized_pdf(self, tmp_storage):
        big_pdf = b"%PDF-1.4 " + b"A" * (51 * 1024 * 1024)  # 51 MB
        # Phase 2: category "general" has 20 MB limit; contracts have 50 MB
        with pytest.raises(StorageValidationError, match="MB"):
            tmp_storage.save(
                file_data         = big_pdf,
                original_filename = "huge.pdf",
                category          = "general",
                owner_id          = 1,
            )

    def test_save_checksum_is_sha256(self, tmp_storage, minimal_pdf_bytes):
        expected = hashlib.sha256(minimal_pdf_bytes).hexdigest()
        result = tmp_storage.save(
            file_data         = minimal_pdf_bytes,
            original_filename = "check.pdf",
            category          = "general",
            owner_id          = 1,
        )
        assert result.checksum_sha256 == expected

    def test_save_file_accepts_bytesio(self, tmp_storage, minimal_pdf_bytes):
        buf = io.BytesIO(minimal_pdf_bytes)
        result = tmp_storage.save(
            file_data         = buf,
            original_filename = "buf.pdf",
            category          = "general",
            owner_id          = 1,
        )
        assert result.file_size == len(minimal_pdf_bytes)


class TestLocalFileSystemStorageDelete:

    def test_delete_existing_file_returns_true(self, tmp_storage, minimal_pdf_bytes):
        result = tmp_storage.save(minimal_pdf_bytes, "to_delete.pdf", "general", 1)
        assert tmp_storage.delete(result.storage_path) is True
        assert not tmp_storage.get_absolute_path(result.storage_path).exists()

    def test_delete_nonexistent_returns_false(self, tmp_storage):
        assert tmp_storage.delete("99/general/2026/01/nonexistent.pdf") is False


class TestLocalFileSystemStoragePathTraversal:

    def test_get_absolute_path_rejects_traversal(self, tmp_storage):
        with pytest.raises(StorageValidationError, match="traversal"):
            tmp_storage.get_absolute_path("../../etc/passwd")

    def test_read_rejects_missing_file(self, tmp_storage):
        with pytest.raises(FileNotFoundError):
            tmp_storage.read("1/general/2026/01/does_not_exist.pdf")


class TestAllowedExtensions:

    def test_allowed_extensions_are_safe(self):
        dangerous = {"exe", "bat", "sh", "py", "js", "php", "rb", "cmd", "ps1"}
        overlap = ALLOWED_EXTENSIONS & dangerous
        assert not overlap, f"Dangerous extensions in whitelist: {overlap}"

    def test_pdf_in_allowed(self):
        assert "pdf" in ALLOWED_EXTENSIONS

    def test_image_types_in_allowed(self):
        for ext in ("jpg", "png", "webp"):
            assert ext in ALLOWED_EXTENSIONS


# 
# DocumentService
# 

# Mark service tests: skip if psycopg2/DB not available
pg2_available = True
try:
    import psycopg2
except ImportError:
    pg2_available = False

requires_app = pytest.mark.skipif(
    not pg2_available,
    reason='psycopg2 not available (no PostgreSQL in this environment)',
)


@requires_app
class TestDocumentServiceUpload:

    def _make_service(self, tmp_path):
        from application.services.document_service import DocumentService
        from infrastructure.storage import LocalFileSystemStorage

        storage = LocalFileSystemStorage(tmp_path)
        repo    = MagicMock()
        repo.get_by_checksum.return_value = None  # no duplicate

        doc_orm = MagicMock()
        doc_orm.id                  = 1
        doc_orm.file_name           = "stored.pdf"
        doc_orm.original_name       = "contract.pdf"
        doc_orm.mime_type           = "application/pdf"
        doc_orm.extension           = "pdf"
        doc_orm.file_size           = 50
        doc_orm.file_size_human     = "50 B"
        doc_orm.category            = "contract"
        doc_orm.tags                = ""
        doc_orm.tags_list           = []
        doc_orm.description         = ""
        doc_orm.is_private          = False
        doc_orm.is_archived         = False
        doc_orm.is_generated        = False
        doc_orm.is_image            = False
        doc_orm.is_pdf              = True
        doc_orm.has_preview         = False
        doc_orm.thumbnail_path      = None
        doc_orm.storage_path        = "42/contracts/2026/05/abc.pdf"
        doc_orm.related_entity_type = None
        doc_orm.related_entity_id   = None
        doc_orm.checksum_sha256     = "a" * 64
        doc_orm.created_at          = MagicMock(strftime=lambda fmt: "2026-05-26 10:00")
        doc_orm.updated_at          = MagicMock(strftime=lambda fmt: "2026-05-26 10:00")
        repo.create.return_value = doc_orm

        return DocumentService(repository=repo, storage=storage), repo

    def test_upload_success(self, tmp_path, fake_user):
        from application.services.document_service import DocumentUploadRequest
        svc, repo = self._make_service(tmp_path)

        req = DocumentUploadRequest(
            file_data         = b"%PDF-1.4 minimal",
            original_filename = "contract.pdf",
            category          = "contract",
        )
        dto = svc.upload(req, fake_user)

        assert dto.extension == "pdf"
        repo.create.assert_called_once()

    def test_upload_detects_duplicate(self, tmp_path, fake_user):
        from application.services.document_service import DocumentUploadRequest, DocumentResponseDTO

        svc, repo = self._make_service(tmp_path)
        existing  = repo.create.return_value
        repo.get_by_checksum.return_value = existing  # simulate duplicate

        req = DocumentUploadRequest(
            file_data         = b"%PDF-1.4 duplicate",
            original_filename = "dup.pdf",
            category          = "general",
        )
        svc.upload(req, fake_user)
        # Should NOT have called create (reused existing)
        repo.create.assert_not_called()

    def test_upload_invalid_category_raises(self, tmp_path, fake_user):
        from application.services.document_service import DocumentUploadRequest
        svc, _ = self._make_service(tmp_path)
        req = DocumentUploadRequest(
            file_data         = b"data",
            original_filename = "x.pdf",
            category          = "totally_invalid_cat",
        )
        with pytest.raises(ValueError, match="Invalid category"):
            svc.upload(req, fake_user)

    def test_upload_invalid_entity_type_raises(self, tmp_path, fake_user):
        from application.services.document_service import DocumentUploadRequest
        svc, _ = self._make_service(tmp_path)
        req = DocumentUploadRequest(
            file_data         = b"data",
            original_filename = "x.pdf",
            category          = "general",
            entity_type       = "fakeentity",
            entity_id         = 1,
        )
        with pytest.raises(ValueError, match="Invalid entity_type"):
            svc.upload(req, fake_user)

    def test_upload_entity_type_without_id_raises(self, tmp_path, fake_user):
        from application.services.document_service import DocumentUploadRequest
        svc, _ = self._make_service(tmp_path)
        req = DocumentUploadRequest(
            file_data         = b"data",
            original_filename = "x.pdf",
            category          = "general",
            entity_type       = "property",
            entity_id         = None,  # missing!
        )
        with pytest.raises(ValueError, match="Both entity_type and entity_id"):
            svc.upload(req, fake_user)


@requires_app
class TestDocumentServiceStorage:

    def test_get_storage_stats(self, fake_user):
        from application.services.document_service import DocumentService, DocumentStorageStats

        repo = MagicMock()
        repo.count_by_category.return_value = {"contract": 3, "general": 7}
        repo.total_storage_bytes.return_value = 1048576  # 1 MB

        svc = DocumentService(repository=repo, storage=MagicMock())
        stats = svc.get_storage_stats(fake_user)

        assert isinstance(stats, DocumentStorageStats)
        assert stats.total_count == 10
        assert stats.total_human == "1.0 MB"
        assert stats.by_category["contract"] == 3
