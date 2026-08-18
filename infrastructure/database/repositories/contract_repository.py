"""
infrastructure/database/repositories/contract_repository.py
Multi-tenant: all contract queries scoped via owner_id.
"""
from __future__ import annotations

import logging
from datetime import UTC, date, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from application.interfaces import IContractRepository
from domain.models.contract import Contract
from domain.models.enums import ContractStatus, PaymentFrequency, TerminationReason
from domain.value_objects.money import Money
from infrastructure.database.models.contract_model import ContractORM
from infrastructure.multitenancy.guards import apply_owner_filter
from infrastructure.multitenancy.context import require_tenant_context

logger = logging.getLogger(__name__)


class SQLAlchemyContractRepository(IContractRepository):

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, contract_id: int) -> Contract | None:
        stmt = select(ContractORM).where(ContractORM.id == contract_id)
        stmt = apply_owner_filter(stmt, ContractORM)
        orm = self._session.execute(stmt).scalar_one_or_none()
        return self._to_domain(orm) if orm else None

    def get_by_number(self, contract_number: str) -> Contract | None:
        stmt = select(ContractORM).where(ContractORM.contract_number == contract_number)
        stmt = apply_owner_filter(stmt, ContractORM)
        orm = self._session.execute(stmt).scalar_one_or_none()
        return self._to_domain(orm) if orm else None

    def get_all(self, property_id=None, tenant_id=None, owner_id=None,
                status=None, page=1, page_size=20):
        stmt = select(ContractORM)
        stmt = apply_owner_filter(stmt, ContractORM)
        if property_id:
            stmt = stmt.where(ContractORM.property_id == property_id)
        if tenant_id:
            stmt = stmt.where(ContractORM.tenant_id == tenant_id)
        if status:
            stmt = stmt.where(ContractORM.status == status)

        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = self._session.execute(count_stmt).scalar() or 0

        stmt = stmt.order_by(ContractORM.created_at.desc())
        stmt = stmt.offset((page - 1) * page_size).limit(page_size)
        rows = self._session.execute(stmt).scalars().all()
        return [self._to_domain(r) for r in rows], total

    def get_active_for_property(self, property_id: int) -> Contract | None:
        stmt = select(ContractORM).where(
            ContractORM.property_id == property_id,
            ContractORM.status == "active",
        )
        stmt = apply_owner_filter(stmt, ContractORM)
        orm = self._session.execute(stmt).scalar_one_or_none()
        return self._to_domain(orm) if orm else None

    def get_active_for_tenant(self, tenant_id: int) -> list[Contract]:
        """Get all active contracts for a tenant."""
        stmt = select(ContractORM).where(
            ContractORM.tenant_id == tenant_id,
            ContractORM.status == "active",
        )
        stmt = apply_owner_filter(stmt, ContractORM)
        rows = self._session.execute(stmt).scalars().all()
        return [self._to_domain(r) for r in rows]

    def has_overlapping_contract(
        self, property_id: int, start_date: date, end_date: date,
        exclude_contract_id: int | None = None,
    ) -> bool:
        """Check for overlapping active contracts on a property."""
        from sqlalchemy import and_, or_
        stmt = select(func.count(ContractORM.id)).where(
            ContractORM.property_id == property_id,
            ContractORM.status == "active",
            or_(
                and_(ContractORM.start_date <= start_date, ContractORM.end_date >= start_date),
                and_(ContractORM.start_date <= end_date, ContractORM.end_date >= end_date),
                and_(ContractORM.start_date >= start_date, ContractORM.end_date <= end_date),
            ),
        )
        if exclude_contract_id is not None:
            stmt = stmt.where(ContractORM.id != exclude_contract_id)
        stmt = apply_owner_filter(stmt, ContractORM)
        count = self._session.execute(stmt).scalar() or 0
        return count > 0

    def get_expiring_soon(self, days: int = 30) -> list[Contract]:
        from datetime import date as dt, timedelta
        cutoff = dt.today() + timedelta(days=days)
        stmt = select(ContractORM).where(
            ContractORM.status == "active",
            ContractORM.end_date <= cutoff,
        )
        stmt = apply_owner_filter(stmt, ContractORM)
        rows = self._session.execute(stmt).scalars().all()
        return [self._to_domain(r) for r in rows]

    def save(self, contract: Contract) -> Contract:
        if contract.id is None:
            ctx = require_tenant_context()
            orm = self._from_domain(contract)
            orm.owner_id = ctx.owner_id
            self._session.add(orm)
            self._session.flush()
            return self._to_domain(orm)
        else:
            stmt = select(ContractORM).where(ContractORM.id == contract.id)
            stmt = apply_owner_filter(stmt, ContractORM)
            orm = self._session.execute(stmt).scalar_one_or_none()
            if orm:
                self._update_orm(orm, contract)
                self._session.flush()
                return self._to_domain(orm)
        return contract

    def delete(self, contract_id: int) -> bool:
        stmt = select(ContractORM).where(ContractORM.id == contract_id)
        stmt = apply_owner_filter(stmt, ContractORM)
        orm = self._session.execute(stmt).scalar_one_or_none()
        if orm:
            self._session.delete(orm)
            self._session.flush()
            return True
        return False

    def get_next_contract_number(self) -> str:
        from datetime import date as dt
        year = dt.today().year
        stmt = select(func.count(ContractORM.id))
        count = self._session.execute(stmt).scalar() or 0
        return f"CNT-{year}-{count + 1:04d}"

    def _to_domain(self, orm: ContractORM) -> Contract:
        return Contract(
            id=orm.id,
            contract_number=orm.contract_number,
            property_id=orm.property_id,
            tenant_id=orm.tenant_id,
            owner_id=orm.owner_id,
            status=ContractStatus(orm.status),
            start_date=orm.start_date,
            end_date=orm.end_date,
            monthly_rent=Money(orm.monthly_rent_amount, orm.monthly_rent_currency),
            security_deposit=Money(orm.security_deposit_amount, orm.security_deposit_currency),
            payment_day=orm.payment_day,
            grace_period_days=orm.grace_period_days,
            late_fee_percentage=orm.late_fee_percentage,
            payment_frequency=PaymentFrequency(orm.payment_frequency) if orm.payment_frequency else PaymentFrequency.MONTHLY,
            auto_renew=orm.auto_renew,
            renewal_notice_days=orm.renewal_notice_days,
            special_conditions=orm.special_conditions or "",
            notes=orm.notes or "",
            signed_at=orm.signed_at,
            terminated_at=orm.terminated_at,
            termination_reason=TerminationReason(orm.termination_reason) if orm.termination_reason else None,
            termination_notes=orm.termination_notes or "",
            created_at=orm.created_at,
            updated_at=orm.updated_at,
        )

    def _from_domain(self, c: Contract) -> ContractORM:
        return ContractORM(
            contract_number=c.contract_number,
            property_id=c.property_id,
            tenant_id=c.tenant_id,
            owner_id=c.owner_id,
            status=c.status.value,
            start_date=c.start_date,
            end_date=c.end_date,
            monthly_rent_amount=c.monthly_rent.amount,
            monthly_rent_currency=c.monthly_rent.currency,
            security_deposit_amount=c.security_deposit.amount,
            security_deposit_currency=c.security_deposit.currency,
            payment_day=c.payment_day,
            grace_period_days=c.grace_period_days,
            late_fee_percentage=c.late_fee_percentage,
            payment_frequency=c.payment_frequency.value if hasattr(c, 'payment_frequency') else "monthly",
            auto_renew=getattr(c, 'auto_renew', False),
            renewal_notice_days=getattr(c, 'renewal_notice_days', 30),
            special_conditions=getattr(c, 'special_conditions', ''),
            notes=c.notes,
            signed_at=c.signed_at,
            terminated_at=c.terminated_at,
            termination_reason=c.termination_reason.value if c.termination_reason else None,
            termination_notes=getattr(c, 'termination_notes', ''),
        )

    def _update_orm(self, orm: ContractORM, c: Contract) -> None:
        orm.status = c.status.value
        orm.monthly_rent_amount = c.monthly_rent.amount
        orm.security_deposit_amount = c.security_deposit.amount
        orm.payment_day = c.payment_day
        orm.grace_period_days = c.grace_period_days
        orm.late_fee_percentage = c.late_fee_percentage
        orm.notes = c.notes
        orm.signed_at = c.signed_at
        orm.terminated_at = c.terminated_at
        orm.termination_reason = c.termination_reason.value if c.termination_reason else None
        orm.updated_at = datetime.now(UTC).replace(tzinfo=None)
