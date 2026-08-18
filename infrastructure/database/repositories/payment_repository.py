"""
infrastructure/database/repositories/payment_repository.py
Multi-tenant: all payment queries scoped via owner_id.
"""
from __future__ import annotations

import logging
from datetime import UTC, date, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from application.interfaces import IPaymentRepository
from domain.models.enums import PaymentMethod, PaymentStatus, PaymentType
from domain.models.payment import Payment
from domain.value_objects.money import Money
from infrastructure.database.models.payment_model import PaymentORM
from infrastructure.multitenancy.guards import apply_owner_filter
from infrastructure.multitenancy.context import require_tenant_context

logger = logging.getLogger(__name__)


class SQLAlchemyPaymentRepository(IPaymentRepository):

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, payment_id: int) -> Payment | None:
        stmt = select(PaymentORM).where(PaymentORM.id == payment_id)
        stmt = apply_owner_filter(stmt, PaymentORM)
        orm = self._session.execute(stmt).scalar_one_or_none()
        return self._to_domain(orm) if orm else None

    def get_by_reference(self, reference_number: str) -> Payment | None:
        stmt = select(PaymentORM).where(PaymentORM.reference_number == reference_number)
        stmt = apply_owner_filter(stmt, PaymentORM)
        orm = self._session.execute(stmt).scalar_one_or_none()
        return self._to_domain(orm) if orm else None

    def get_all(self, contract_id=None, tenant_id=None, property_id=None,
                status=None, payment_type=None, date_from=None, date_to=None,
                page=1, page_size=20):
        stmt = select(PaymentORM)
        stmt = apply_owner_filter(stmt, PaymentORM)
        if contract_id:
            stmt = stmt.where(PaymentORM.contract_id == contract_id)
        if tenant_id:
            stmt = stmt.where(PaymentORM.tenant_id == tenant_id)
        if property_id:
            stmt = stmt.where(PaymentORM.property_id == property_id)
        if status:
            stmt = stmt.where(PaymentORM.status == status)
        if payment_type:
            stmt = stmt.where(PaymentORM.payment_type == payment_type)
        if date_from:
            stmt = stmt.where(PaymentORM.due_date >= date_from)
        if date_to:
            stmt = stmt.where(PaymentORM.due_date <= date_to)

        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = self._session.execute(count_stmt).scalar() or 0

        stmt = stmt.order_by(PaymentORM.due_date.desc())
        stmt = stmt.offset((page - 1) * page_size).limit(page_size)
        rows = self._session.execute(stmt).scalars().all()
        return [self._to_domain(r) for r in rows], total

    def get_overdue(self, as_of: date | None = None) -> list[Payment]:
        from datetime import date as dt
        cutoff = as_of or dt.today()
        stmt = select(PaymentORM).where(
            PaymentORM.status == "pending",
            PaymentORM.due_date < cutoff,
        )
        stmt = apply_owner_filter(stmt, PaymentORM)
        rows = self._session.execute(stmt).scalars().all()
        return [self._to_domain(r) for r in rows]

    def get_pending_for_contract(self, contract_id: int) -> list[Payment]:
        """Get pending payments for a contract."""
        stmt = select(PaymentORM).where(
            PaymentORM.contract_id == contract_id,
            PaymentORM.status == "pending",
        )
        stmt = apply_owner_filter(stmt, PaymentORM)
        stmt = stmt.order_by(PaymentORM.due_date.asc())
        rows = self._session.execute(stmt).scalars().all()
        return [self._to_domain(r) for r in rows]

    def get_monthly_summary(
        self, year: int, month: int, owner_id: int | None = None
    ) -> dict[str, object]:
        """Aggregate payment stats for a month."""
        from sqlalchemy import and_
        from datetime import date as dt
        month_start = dt(year, month, 1)
        if month == 12:
            month_end = dt(year + 1, 1, 1)
        else:
            month_end = dt(year, month + 1, 1)

        stmt_paid = select(
            func.count(PaymentORM.id).label("count"),
            func.coalesce(func.sum(PaymentORM.amount_paid_amount), 0).label("total"),
        ).where(
            PaymentORM.status == "paid",
            PaymentORM.payment_date >= month_start,
            PaymentORM.payment_date < month_end,
        )
        stmt_paid = apply_owner_filter(stmt_paid, PaymentORM)

        stmt_pending = select(
            func.count(PaymentORM.id).label("count"),
            func.coalesce(func.sum(PaymentORM.amount_due_amount), 0).label("total"),
        ).where(
            PaymentORM.status == "pending",
            PaymentORM.due_date >= month_start,
            PaymentORM.due_date < month_end,
        )
        stmt_pending = apply_owner_filter(stmt_pending, PaymentORM)

        paid_row = self._session.execute(stmt_paid).one()
        pending_row = self._session.execute(stmt_pending).one()

        return {
            "year": year,
            "month": month,
            "paid_count": int(paid_row.count),
            "paid_total": float(paid_row.total),
            "pending_count": int(pending_row.count),
            "pending_total": float(pending_row.total),
        }

    def get_monthly_revenue(self, year: int, owner_id: int | None = None) -> dict[int, float]:
        stmt = select(
            func.extract("month", PaymentORM.payment_date).label("month"),
            func.sum(PaymentORM.amount_paid_amount).label("total"),
        ).where(
            PaymentORM.status == "paid",
            func.extract("year", PaymentORM.payment_date) == year,
        )
        stmt = apply_owner_filter(stmt, PaymentORM)
        stmt = stmt.group_by("month")
        result = self._session.execute(stmt).all()
        return {int(row[0]): float(row[1]) for row in result if row[0]}

    def save(self, payment: Payment) -> Payment:
        if payment.id is None:
            ctx = require_tenant_context()
            orm = self._from_domain(payment)
            orm.owner_id = ctx.owner_id
            self._session.add(orm)
            self._session.flush()
            return self._to_domain(orm)
        else:
            stmt = select(PaymentORM).where(PaymentORM.id == payment.id)
            stmt = apply_owner_filter(stmt, PaymentORM)
            orm = self._session.execute(stmt).scalar_one_or_none()
            if orm:
                self._update_orm(orm, payment)
                self._session.flush()
                return self._to_domain(orm)
        return payment

    def delete(self, payment_id: int) -> bool:
        stmt = select(PaymentORM).where(PaymentORM.id == payment_id)
        stmt = apply_owner_filter(stmt, PaymentORM)
        orm = self._session.execute(stmt).scalar_one_or_none()
        if orm:
            self._session.delete(orm)
            self._session.flush()
            return True
        return False

    def get_next_reference_number(self) -> str:
        from datetime import date as dt
        year = dt.today().year
        stmt = select(func.count(PaymentORM.id))
        count = self._session.execute(stmt).scalar() or 0
        return f"PAY-{year}-{count + 1:05d}"

    def _to_domain(self, orm: PaymentORM) -> Payment:
        return Payment(
            id=orm.id,
            reference_number=orm.reference_number,
            contract_id=orm.contract_id,
            tenant_id=orm.tenant_id,
            property_id=orm.property_id,
            payment_type=PaymentType(orm.payment_type),
            status=PaymentStatus(orm.status),
            amount_due=Money(orm.amount_due_amount, orm.amount_due_currency),
            amount_paid=Money(orm.amount_paid_amount, orm.amount_due_currency),
            late_fee_amount=Money(orm.late_fee_amount, orm.amount_due_currency),
            late_fee_applied_at=orm.late_fee_applied_at,
            due_date=orm.due_date,
            payment_date=orm.payment_date,
            payment_method=PaymentMethod(orm.payment_method) if orm.payment_method else None,
            transaction_reference=orm.transaction_reference,
            period_start=orm.period_start, period_end=orm.period_end,
            notes=orm.notes, receipt_path=orm.receipt_path,
            created_at=orm.created_at, updated_at=orm.updated_at,
        )

    def _from_domain(self, p: Payment) -> PaymentORM:
        return PaymentORM(
            reference_number=p.reference_number,
            contract_id=p.contract_id, tenant_id=p.tenant_id,
            property_id=p.property_id,
            payment_type=p.payment_type.value,
            status=p.status.value,
            amount_due_amount=p.amount_due.amount,
            amount_due_currency=p.amount_due.currency,
            amount_paid_amount=p.amount_paid.amount,
            late_fee_amount=p.late_fee_amount.amount if p.late_fee_amount else 0,
            late_fee_applied_at=p.late_fee_applied_at,
            due_date=p.due_date, payment_date=p.payment_date,
            payment_method=p.payment_method.value if p.payment_method else None,
            transaction_reference=p.transaction_reference,
            period_start=p.period_start, period_end=p.period_end,
            notes=p.notes, receipt_path=p.receipt_path,
        )

    def _update_orm(self, orm: PaymentORM, p: Payment) -> None:
        orm.status = p.status.value
        orm.amount_paid_amount = p.amount_paid.amount
        orm.late_fee_amount = p.late_fee_amount.amount if p.late_fee_amount else 0
        orm.late_fee_applied_at = p.late_fee_applied_at
        orm.payment_date = p.payment_date
        orm.payment_method = p.payment_method.value if p.payment_method else None
        orm.transaction_reference = p.transaction_reference
        orm.notes = p.notes; orm.receipt_path = p.receipt_path
        orm.updated_at = datetime.now(UTC).replace(tzinfo=None)
