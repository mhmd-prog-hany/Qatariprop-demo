"""documents table — enterprise document management system

Revision ID: 0003_documents
Revises: 0002_multitenant
Create Date: 2026-05-26 10:00:00.000000

Creates the central documents registry with:
- Full metadata (MIME, size, checksum, path)
- Polymorphic entity relations (property/tenant/contract/payment/maintenance)
- Multi-tenant owner scoping
- Soft delete, archiving, access control
- Composite indexes for query performance
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0003_documents"
down_revision = "0002_multitenant"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()

    # Check idempotently
    result = conn.execute(sa.text(
        "SELECT table_name FROM information_schema.tables "
        "WHERE table_name='documents'"
    )).fetchone()

    if result:
        return  # Already exists

    op.create_table(
        "documents",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),

        # Multi-tenancy
        sa.Column("owner_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),

        # File identity
        sa.Column("file_name", sa.String(300), nullable=False),
        sa.Column("original_name", sa.String(500), nullable=False),
        sa.Column("mime_type", sa.String(100), nullable=False),
        sa.Column("extension", sa.String(20), nullable=False),
        sa.Column("file_size", sa.BigInteger(), nullable=False),
        sa.Column("storage_path", sa.String(1000), nullable=False),
        sa.Column("checksum_sha256", sa.String(64), nullable=False),

        # Entity relationship (polymorphic)
        sa.Column("related_entity_type", sa.String(50), nullable=True),
        sa.Column("related_entity_id", sa.Integer(), nullable=True),

        # Classification
        sa.Column("category", sa.String(50), nullable=False, server_default="general"),
        sa.Column("tags", sa.Text(), nullable=False, server_default=""),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),

        # Access control
        sa.Column("is_private", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("is_archived", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("is_generated", sa.Boolean(), nullable=False, server_default="false"),

        # Upload metadata
        sa.Column("uploaded_by", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("upload_ip", sa.String(45), nullable=False, server_default=""),
        sa.Column("user_agent", sa.String(500), nullable=False, server_default=""),

        # Thumbnail / preview
        sa.Column("thumbnail_path", sa.String(1000), nullable=True),
        sa.Column("has_preview", sa.Boolean(), nullable=False, server_default="false"),

        # Soft delete
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("deleted_by", sa.Integer(), nullable=True),

        # Timestamps
        sa.Column("created_at", sa.DateTime(), nullable=False,
                  server_default=sa.text("NOW()")),
        sa.Column("updated_at", sa.DateTime(), nullable=False,
                  server_default=sa.text("NOW()"), onupdate=sa.text("NOW()")),
    )

    # Primary indexes
    op.create_index("ix_documents_owner_id", "documents", ["owner_id"])
    op.create_index("ix_documents_extension", "documents", ["extension"])
    op.create_index("ix_documents_checksum", "documents", ["checksum_sha256"])
    op.create_index("ix_documents_entity_type", "documents", ["related_entity_type"])
    op.create_index("ix_documents_entity_id", "documents", ["related_entity_id"])
    op.create_index("ix_documents_category", "documents", ["category"])
    op.create_index("ix_documents_is_archived", "documents", ["is_archived"])

    # Composite indexes for common access patterns
    op.create_index(
        "ix_documents_entity",
        "documents",
        ["related_entity_type", "related_entity_id"],
    )
    op.create_index(
        "ix_documents_owner_category",
        "documents",
        ["owner_id", "category"],
    )
    op.create_index(
        "ix_documents_owner_active",
        "documents",
        ["owner_id", "deleted_at", "is_archived"],
    )


def downgrade() -> None:
    op.drop_index("ix_documents_owner_active", table_name="documents")
    op.drop_index("ix_documents_owner_category", table_name="documents")
    op.drop_index("ix_documents_entity", table_name="documents")
    op.drop_index("ix_documents_is_archived", table_name="documents")
    op.drop_index("ix_documents_category", table_name="documents")
    op.drop_index("ix_documents_entity_id", table_name="documents")
    op.drop_index("ix_documents_entity_type", table_name="documents")
    op.drop_index("ix_documents_checksum", table_name="documents")
    op.drop_index("ix_documents_extension", table_name="documents")
    op.drop_index("ix_documents_owner_id", table_name="documents")
    op.drop_table("documents")
