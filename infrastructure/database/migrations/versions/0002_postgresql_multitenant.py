"""postgresql multi-tenant schema

Revision ID: 0002_multitenant
Revises: 0001_initial
Create Date: 2026-05-26 00:00:00.000000

Adds owner_id to tenants, payments, maintenance_requests tables.
Creates PostgreSQL-native indexes for multi-tenant query performance.
All boolean server_defaults use PostgreSQL syntax (true/false, not 0/1).
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = '0002_multitenant'
down_revision = '0001_initial'
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()

    #  1. Add owner_id to tenants 
    # Check if column already exists (idempotent)
    result = conn.execute(sa.text(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_name='tenants' AND column_name='owner_id'"
    )).fetchone()
    if not result:
        op.add_column('tenants', sa.Column('owner_id', sa.Integer(), nullable=True))
        # Backfill: assign all existing tenants to user id=1 (first admin)
        op.execute(sa.text("UPDATE tenants SET owner_id = 1 WHERE owner_id IS NULL"))
        op.alter_column('tenants', 'owner_id', nullable=False)
        op.create_foreign_key('fk_tenants_owner', 'tenants', 'users', ['owner_id'], ['id'])

    #  2. Add is_active to tenants if missing 
    result = conn.execute(sa.text(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_name='tenants' AND column_name='is_active'"
    )).fetchone()
    if not result:
        op.add_column('tenants', sa.Column('is_active', sa.Boolean(), server_default='true', nullable=False))

    #  3. Add owner_id to payments 
    result = conn.execute(sa.text(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_name='payments' AND column_name='owner_id'"
    )).fetchone()
    if not result:
        op.add_column('payments', sa.Column('owner_id', sa.Integer(), nullable=True))
        op.execute(sa.text(
            "UPDATE payments SET owner_id = ("
            "  SELECT owner_id FROM contracts WHERE contracts.id = payments.contract_id"
            ") WHERE owner_id IS NULL"
        ))
        op.execute(sa.text("UPDATE payments SET owner_id = 1 WHERE owner_id IS NULL"))
        op.alter_column('payments', 'owner_id', nullable=False)
        op.create_foreign_key('fk_payments_owner', 'payments', 'users', ['owner_id'], ['id'])

    #  4. Add owner_id to maintenance_requests 
    result = conn.execute(sa.text(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_name='maintenance_requests' AND column_name='owner_id'"
    )).fetchone()
    if not result:
        op.add_column('maintenance_requests', sa.Column('owner_id', sa.Integer(), nullable=True))
        op.execute(sa.text(
            "UPDATE maintenance_requests SET owner_id = ("
            "  SELECT owner_id FROM properties WHERE properties.id = maintenance_requests.property_id"
            ") WHERE owner_id IS NULL"
        ))
        op.execute(sa.text("UPDATE maintenance_requests SET owner_id = 1 WHERE owner_id IS NULL"))
        op.alter_column('maintenance_requests', 'owner_id', nullable=False)
        op.create_foreign_key('fk_maint_owner', 'maintenance_requests', 'users', ['owner_id'], ['id'])

    #  5. Multi-tenant isolation indexes 
    # These composite indexes are the core of multi-tenant query performance.
    # Every list query hits (owner_id, status) — both must be indexed together.

    _create_index_safe(conn, 'ix_properties_owner_status',  'properties',           ['owner_id', 'status'])
    _create_index_safe(conn, 'ix_properties_owner_type',    'properties',           ['owner_id', 'property_type'])
    _create_index_safe(conn, 'ix_tenants_owner_active',     'tenants',              ['owner_id', 'is_active'])
    _create_index_safe(conn, 'ix_tenants_owner_blacklist',  'tenants',              ['owner_id', 'is_blacklisted'])
    _create_index_safe(conn, 'ix_contracts_owner_status',   'contracts',            ['owner_id', 'status'])
    _create_index_safe(conn, 'ix_contracts_owner_end',      'contracts',            ['owner_id', 'end_date'])
    _create_index_safe(conn, 'ix_payments_owner_status',    'payments',             ['owner_id', 'status'])
    _create_index_safe(conn, 'ix_payments_owner_due',       'payments',             ['owner_id', 'due_date'])
    _create_index_safe(conn, 'ix_maint_owner_status',       'maintenance_requests', ['owner_id', 'status'])
    _create_index_safe(conn, 'ix_maint_owner_priority',     'maintenance_requests', ['owner_id', 'priority'])

    #  6. Fix boolean server defaults (SQLite syntax → PostgreSQL) 
    # PostgreSQL uses 'true'/'false', SQLite used '1'/'0'
    _fix_bool_default(conn, 'properties',           'is_active',           'true')
    _fix_bool_default(conn, 'tenants',              'is_blacklisted',       'false')
    _fix_bool_default(conn, 'tenants',              'is_corporate',         'false')
    _fix_bool_default(conn, 'maintenance_requests', 'is_billable_to_tenant','false')

    #  7. Full-text search indexes (pg_trgm) 
    # Enable fast ILIKE / similarity search on name fields
    conn.execute(sa.text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
    conn.execute(sa.text("CREATE EXTENSION IF NOT EXISTS unaccent"))

    _create_gin_index_safe(conn, 'ix_trgm_properties_name',   'properties', 'name')
    _create_gin_index_safe(conn, 'ix_trgm_tenants_firstname',  'tenants',    'first_name')
    _create_gin_index_safe(conn, 'ix_trgm_tenants_lastname',   'tenants',    'last_name')

    #  8. created_at indexes for sort performance 
    _create_index_safe(conn, 'ix_properties_created',   'properties',           ['created_at'])
    _create_index_safe(conn, 'ix_tenants_created',      'tenants',              ['created_at'])
    _create_index_safe(conn, 'ix_contracts_created',    'contracts',            ['created_at'])
    _create_index_safe(conn, 'ix_payments_created',     'payments',             ['created_at'])
    _create_index_safe(conn, 'ix_maint_created',        'maintenance_requests', ['created_at'])


def downgrade() -> None:
    op.get_bind()

    for idx in [
        'ix_maint_created', 'ix_payments_created', 'ix_contracts_created',
        'ix_tenants_created', 'ix_properties_created',
        'ix_trgm_maint_title', 'ix_trgm_tenants_lastname', 'ix_trgm_tenants_firstname',
        'ix_trgm_properties_name',
        'ix_maint_owner_priority', 'ix_maint_owner_status',
        'ix_payments_owner_due', 'ix_payments_owner_status',
        'ix_contracts_owner_end', 'ix_contracts_owner_status',
        'ix_tenants_owner_blacklist', 'ix_tenants_owner_active',
        'ix_properties_owner_type', 'ix_properties_owner_status',
    ]:
        try:
            op.drop_index(idx)
        except Exception:
            pass

    for table, fk in [
        ('maintenance_requests', 'fk_maint_owner'),
        ('payments', 'fk_payments_owner'),
        ('tenants', 'fk_tenants_owner'),
    ]:
        try:
            op.drop_constraint(fk, table, type_='foreignkey')
        except Exception:
            pass

    for table, col in [
        ('maintenance_requests', 'owner_id'),
        ('payments', 'owner_id'),
        ('tenants', 'is_active'),
        ('tenants', 'owner_id'),
    ]:
        try:
            op.drop_column(table, col)
        except Exception:
            pass


#  Helpers 
def _create_index_safe(conn, name: str, table: str, columns: list[str]) -> None:
    exists = conn.execute(sa.text(
        f"SELECT 1 FROM pg_indexes WHERE indexname = '{name}'"
    )).fetchone()
    if not exists:
        cols = ', '.join(columns)
        conn.execute(sa.text(f"CREATE INDEX {name} ON {table} ({cols})"))


def _create_gin_index_safe(conn, name: str, table: str, column: str) -> None:
    exists = conn.execute(sa.text(
        f"SELECT 1 FROM pg_indexes WHERE indexname = '{name}'"
    )).fetchone()
    if not exists:
        conn.execute(sa.text(
            f"CREATE INDEX {name} ON {table} USING GIN ({column} gin_trgm_ops)"
        ))


def _fix_bool_default(conn, table: str, column: str, default: str) -> None:
    try:
        conn.execute(sa.text(
            f"ALTER TABLE {table} ALTER COLUMN {column} SET DEFAULT {default}"
        ))
    except Exception:
        pass
