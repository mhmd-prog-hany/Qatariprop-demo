"""initial schema

Revision ID: 0001_initial
Revises: 
Create Date: 2026-01-01 00:00:00.000000

"""
from __future__ import annotations
from alembic import op
import sqlalchemy as sa


# revision identifiers
revision = '0001_initial'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Users
    op.create_table(
        'users',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('username', sa.String(50), nullable=False, unique=True),
        sa.Column('email', sa.String(255), unique=True),
        sa.Column('password_hash', sa.String(255), nullable=False),
        sa.Column('full_name', sa.String(150), nullable=False),
        sa.Column('full_name_ar', sa.String(150)),
        sa.Column('role', sa.String(20), nullable=False, server_default='tenant'),
        sa.Column('status', sa.String(20), nullable=False, server_default='active'),
        sa.Column('phone', sa.String(30)),
        sa.Column('preferred_language', sa.String(5), server_default='ar'),
        sa.Column('last_login_at', sa.DateTime()),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now()),
    )

    # Properties
    op.create_table(
        'properties',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('reference_code', sa.String(50), unique=True),
        sa.Column('name', sa.String(200), nullable=False),
        sa.Column('name_ar', sa.String(200)),
        sa.Column('property_type', sa.String(30), nullable=False),
        sa.Column('status', sa.String(30), nullable=False, server_default='available'),
        sa.Column('owner_id', sa.Integer(), sa.ForeignKey('users.id')),
        sa.Column('monthly_rent_amount', sa.Numeric(14, 3), nullable=False),
        sa.Column('monthly_rent_currency', sa.String(3), server_default='QAR'),
        sa.Column('security_deposit_amount', sa.Numeric(14, 3), server_default='0'),
        sa.Column('security_deposit_currency', sa.String(3), server_default='QAR'),
        sa.Column('street', sa.String(255)),
        sa.Column('zone', sa.String(100)),
        sa.Column('city', sa.String(100), server_default='Doha'),
        sa.Column('country', sa.String(100), server_default='Qatar'),
        sa.Column('bedrooms', sa.Integer(), server_default='0'),
        sa.Column('bathrooms', sa.Integer(), server_default='0'),
        sa.Column('area_sqm', sa.Numeric(10, 2), server_default='0'),
        sa.Column('floor', sa.Integer()),
        sa.Column('furnishing_status', sa.String(30), server_default='unfurnished'),
        sa.Column('description', sa.Text()),
        sa.Column('is_active', sa.Boolean(), server_default='1'),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now()),
    )

    # Tenants
    op.create_table(
        'tenants',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('user_id', sa.Integer(), sa.ForeignKey('users.id')),
        sa.Column('full_name', sa.String(150), nullable=False),
        sa.Column('full_name_ar', sa.String(150)),
        sa.Column('email', sa.String(255)),
        sa.Column('phone', sa.String(30)),
        sa.Column('national_id', sa.String(50)),
        sa.Column('nationality', sa.String(100)),
        sa.Column('date_of_birth', sa.Date()),
        sa.Column('occupation', sa.String(100)),
        sa.Column('employer', sa.String(150)),
        sa.Column('is_corporate', sa.Boolean(), server_default='0'),
        sa.Column('company_name', sa.String(150)),
        sa.Column('preferred_language', sa.String(5), server_default='ar'),
        sa.Column('is_blacklisted', sa.Boolean(), server_default='0'),
        sa.Column('is_active', sa.Boolean(), server_default='1'),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now()),
    )

    # Contracts
    op.create_table(
        'contracts',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('contract_number', sa.String(50), unique=True),
        sa.Column('property_id', sa.Integer(), sa.ForeignKey('properties.id'), nullable=False),
        sa.Column('tenant_id', sa.Integer(), sa.ForeignKey('tenants.id'), nullable=False),
        sa.Column('owner_id', sa.Integer(), sa.ForeignKey('users.id')),
        sa.Column('start_date', sa.Date(), nullable=False),
        sa.Column('end_date', sa.Date(), nullable=False),
        sa.Column('monthly_rent_amount', sa.Numeric(14, 3), nullable=False),
        sa.Column('monthly_rent_currency', sa.String(3), server_default='QAR'),
        sa.Column('security_deposit_amount', sa.Numeric(14, 3), server_default='0'),
        sa.Column('security_deposit_currency', sa.String(3), server_default='QAR'),
        sa.Column('status', sa.String(30), server_default='draft'),
        sa.Column('payment_day', sa.Integer(), server_default='1'),
        sa.Column('grace_period_days', sa.Integer(), server_default='5'),
        sa.Column('late_fee_percentage', sa.Numeric(5, 2), server_default='5.0'),
        sa.Column('notes', sa.Text()),
        sa.Column('signed_at', sa.DateTime()),
        sa.Column('terminated_at', sa.DateTime()),
        sa.Column('termination_reason', sa.Text()),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now()),
    )

    # Payments
    op.create_table(
        'payments',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('contract_id', sa.Integer(), sa.ForeignKey('contracts.id'), nullable=False),
        sa.Column('tenant_id', sa.Integer(), sa.ForeignKey('tenants.id'), nullable=False),
        sa.Column('amount', sa.Numeric(14, 3), nullable=False),
        sa.Column('currency', sa.String(3), server_default='QAR'),
        sa.Column('payment_type', sa.String(30), server_default='rent'),
        sa.Column('status', sa.String(30), server_default='pending'),
        sa.Column('due_date', sa.Date()),
        sa.Column('paid_at', sa.DateTime()),
        sa.Column('payment_method', sa.String(30)),
        sa.Column('reference_number', sa.String(100)),
        sa.Column('late_fee_amount', sa.Numeric(14, 3), server_default='0'),
        sa.Column('late_fee_currency', sa.String(3), server_default='QAR'),
        sa.Column('notes', sa.Text()),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now()),
    )

    # Maintenance
    op.create_table(
        'maintenance_requests',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('property_id', sa.Integer(), sa.ForeignKey('properties.id'), nullable=False),
        sa.Column('tenant_id', sa.Integer(), sa.ForeignKey('tenants.id')),
        sa.Column('title', sa.String(200), nullable=False),
        sa.Column('description', sa.Text()),
        sa.Column('category', sa.String(50)),
        sa.Column('priority', sa.String(20), server_default='medium'),
        sa.Column('status', sa.String(30), server_default='pending'),
        sa.Column('assigned_to', sa.String(150)),
        sa.Column('estimated_cost_amount', sa.Numeric(14, 3)),
        sa.Column('estimated_cost_currency', sa.String(3), server_default='QAR'),
        sa.Column('actual_cost_amount', sa.Numeric(14, 3)),
        sa.Column('actual_cost_currency', sa.String(3), server_default='QAR'),
        sa.Column('scheduled_at', sa.DateTime()),
        sa.Column('completed_at', sa.DateTime()),
        sa.Column('notes', sa.Text()),
        sa.Column('created_at', sa.DateTime(), server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table('maintenance_requests')
    op.drop_table('payments')
    op.drop_table('contracts')
    op.drop_table('tenants')
    op.drop_table('properties')
    op.drop_table('users')
