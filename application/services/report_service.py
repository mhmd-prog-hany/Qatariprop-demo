"""
application/services/report_service.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Financial reporting and analytics service.
خدمة التقارير المالية والتحليلات.
"""

from __future__ import annotations

import logging
from datetime import date
from decimal import Decimal
from typing import Any

from application.interfaces import (
    IContractRepository,
    IMaintenanceRepository,
    IPaymentRepository,
    IPropertyRepository,
)
from domain.models.enums import PaymentStatus, PaymentType, PropertyStatus
from domain.value_objects.money import Money

logger = logging.getLogger(__name__)


class ReportService:
    """
    Financial reporting and analytics service.

    Generates income statements, cash flow reports, occupancy analytics,
    owner statements, and dashboard summaries.

    خدمة التقارير المالية. تولد كشوف الدخل وتقارير التدفق النقدي
    وتحليلات الإشغال وكشوف المالك وملخصات لوحة القيادة.
    """

    def __init__(
        self,
        payment_repository: IPaymentRepository,
        property_repository: IPropertyRepository,
        contract_repository: IContractRepository,
        maintenance_repository: IMaintenanceRepository,
    ) -> None:
        self._payments = payment_repository
        self._properties = property_repository
        self._contracts = contract_repository
        self._maintenance = maintenance_repository

    # ------------------------------------------------------------------
    # Financial summary
    # ------------------------------------------------------------------

    def financial_summary(
        self,
        date_from: date,
        date_to: date,
        owner_id: int | None = None,
        currency: str = "QAR",
    ) -> dict[str, Any]:
        """
        Comprehensive financial summary for a period.

        Args:
            date_from: Period start.
            date_to: Period end.
            owner_id: Filter to a specific owner (None = all).
            currency: Reporting currency.

        Returns:
            Dict with income, expenses, net income, occupancy, etc.
        """
        # --- Income ---
        paid_payments, _ = self._payments.get_all(
            status=PaymentStatus.PAID.value,
            date_from=date_from,
            date_to=date_to,
            page=1,
            page_size=10000,
        )

        total_rent_collected = Decimal("0")
        total_deposits = Decimal("0")
        total_late_fees = Decimal("0")
        total_other_income = Decimal("0")

        for p in paid_payments:
            amt = p.amount_paid.amount
            if p.payment_type == PaymentType.RENT:
                total_rent_collected += amt
            elif p.payment_type == PaymentType.DEPOSIT:
                total_deposits += amt
            elif p.payment_type == PaymentType.LATE_FEE:
                total_late_fees += amt
            else:
                total_other_income += amt
            total_late_fees += p.late_fee_amount.amount

        total_income = total_rent_collected + total_late_fees + total_other_income

        # --- Maintenance expenses ---
        maint_requests, _ = self._maintenance.get_all(
            status="closed", page=1, page_size=10000
        )
        total_maintenance_cost = sum(
            r.actual_cost.amount for r in maint_requests if r.actual_cost
        )

        total_expenses = total_maintenance_cost
        net_income = total_income - total_expenses

        # --- Overdue ---
        overdue_payments = self._payments.get_overdue()
        total_overdue = sum(p.amount_outstanding.amount for p in overdue_payments)

        # --- Outstanding (all pending) ---
        pending_payments, _ = self._payments.get_all(
            status=PaymentStatus.PENDING.value,
            page=1,
            page_size=10000,
        )
        total_outstanding = sum(p.amount_outstanding.amount for p in pending_payments)

        # --- Occupancy ---
        prop_counts = self._properties.count_by_status(owner_id=owner_id)
        total_props = sum(prop_counts.values())
        occupied = prop_counts.get(PropertyStatus.OCCUPIED.value, 0)
        occupancy_rate = (
            Decimal(str(occupied / total_props * 100)).quantize(Decimal("0.1"))
            if total_props > 0
            else Decimal("0")
        )

        return {
            "period_from": date_from,
            "period_to": date_to,
            "currency": currency,
            "total_income": Money.of(total_income, currency),
            "total_rent_collected": Money.of(total_rent_collected, currency),
            "total_deposits_received": Money.of(total_deposits, currency),
            "total_late_fees": Money.of(total_late_fees, currency),
            "total_other_income": Money.of(total_other_income, currency),
            "total_expenses": Money.of(total_expenses, currency),
            "total_maintenance_cost": Money.of(total_maintenance_cost, currency),
            "net_income": Money.of(net_income, currency),
            "total_overdue": Money.of(total_overdue, currency),
            "total_outstanding": Money.of(total_outstanding, currency),
            "total_properties": total_props,
            "occupied_properties": occupied,
            "available_properties": prop_counts.get(PropertyStatus.AVAILABLE.value, 0),
            "occupancy_rate": occupancy_rate,
            "overdue_count": len(overdue_payments),
        }

    # ------------------------------------------------------------------
    # Occupancy report
    # ------------------------------------------------------------------

    def occupancy_report(
        self, owner_id: int | None = None
    ) -> dict[str, Any]:
        """Generate occupancy breakdown report."""
        counts = self._properties.count_by_status(owner_id=owner_id)
        total = sum(counts.values())

        rows = []
        for status_val, count in counts.items():
            pct = Decimal(str(count / total * 100)).quantize(Decimal("0.1")) if total else Decimal("0")
            rows.append({
                "status": status_val,
                "count": count,
                "percentage": pct,
            })

        occupied = counts.get(PropertyStatus.OCCUPIED.value, 0)
        occupancy_rate = (
            Decimal(str(occupied / total * 100)).quantize(Decimal("0.1"))
            if total else Decimal("0")
        )

        return {
            "total_properties": total,
            "occupied": occupied,
            "occupancy_rate": occupancy_rate,
            "breakdown": rows,
        }

    # ------------------------------------------------------------------
    # Cash flow
    # ------------------------------------------------------------------

    def monthly_cashflow(
        self,
        year: int,
        owner_id: int | None = None,
        currency: str = "QAR",
    ) -> list[dict[str, Any]]:
        """
        Generate monthly cash flow for a full year.

        Returns:
            List of 12 monthly summaries with income and expenses.
        """
        results = []
        for month in range(1, 13):
            from datetime import date as dt
            d_from = dt(year, month, 1)

            summary = self._payments.get_monthly_summary(
                year=year, month=month, owner_id=owner_id
            )

            results.append({
                "month": month,
                "month_label": d_from.strftime("%b %Y"),
                "income": Money.of(Decimal(str(summary.get("total_collected", 0))), currency),
                "overdue": Money.of(Decimal(str(summary.get("total_overdue", 0))), currency),
                "payment_count": summary.get("payment_count", 0),
            })

        return results

    # ------------------------------------------------------------------
    # Owner statement
    # ------------------------------------------------------------------

    def owner_statement(
        self,
        owner_id: int,
        date_from: date,
        date_to: date,
        currency: str = "QAR",
    ) -> dict[str, Any]:
        """
        Generate a detailed financial statement for a property owner.

        Returns:
            Dict with property-by-property income breakdown.
        """
        properties, _ = self._properties.get_all(
            owner_id=owner_id, page=1, page_size=1000
        )

        property_summaries = []
        grand_total_income = Decimal("0")

        for prop in properties:
            paid, _ = self._payments.get_all(
                property_id=prop.id,
                status=PaymentStatus.PAID.value,
                date_from=date_from,
                date_to=date_to,
                page=1,
                page_size=1000,
            )
            income = sum(p.amount_paid.amount for p in paid)
            grand_total_income += income

            outstanding, _ = self._payments.get_all(
                property_id=prop.id,
                status=PaymentStatus.PENDING.value,
                page=1,
                page_size=1000,
            )
            outstanding_amt = sum(p.amount_outstanding.amount for p in outstanding)

            property_summaries.append({
                "property_id": prop.id,
                "property_name": prop.name,
                "reference_code": prop.reference_code,
                "status": prop.status.value,
                "monthly_rent": prop.monthly_rent,
                "income_collected": Money.of(income, currency),
                "outstanding": Money.of(outstanding_amt, currency),
                "payment_count": len(paid),
            })

        return {
            "owner_id": owner_id,
            "period_from": date_from,
            "period_to": date_to,
            "currency": currency,
            "properties": property_summaries,
            "total_properties": len(properties),
            "grand_total_income": Money.of(grand_total_income, currency),
        }

    # ------------------------------------------------------------------
    # Dashboard summary
    # ------------------------------------------------------------------

    def dashboard_summary(
        self, owner_id: int | None = None, currency: str = "QAR"
    ) -> dict[str, Any]:
        """
        Quick dashboard summary for the home screen.

        Returns:
            Dict with all key metrics at a glance.
        """
        today = date.today()
        month_start = today.replace(day=1)

        # Property counts
        prop_counts = self._properties.count_by_status(owner_id=owner_id)
        total_props = sum(prop_counts.values())
        occupied = prop_counts.get(PropertyStatus.OCCUPIED.value, 0)

        # This month collections
        paid, _ = self._payments.get_all(
            status=PaymentStatus.PAID.value,
            date_from=month_start,
            date_to=today,
            page=1,
            page_size=10000,
        )
        month_collected = sum(p.amount_paid.amount for p in paid)

        # Overdue
        overdue = self._payments.get_overdue(owner_id=owner_id)
        total_overdue_amount = sum(p.amount_outstanding.amount for p in overdue)

        # Expiring contracts
        expiring = self._contracts.get_expiring_soon(days=30)

        # Open maintenance
        maint_counts = self._maintenance.count_by_status()
        open_maint = sum(
            v for k, v in maint_counts.items()
            if k in ("open", "assigned", "in_progress", "pending_parts")
        )

        return {
            "total_properties": total_props,
            "occupied_properties": occupied,
            "available_properties": prop_counts.get(PropertyStatus.AVAILABLE.value, 0),
            "occupancy_rate": (
                Decimal(str(occupied / total_props * 100)).quantize(Decimal("0.1"))
                if total_props else Decimal("0")
            ),
            "month_collected": Money.of(month_collected, currency),
            "total_overdue": Money.of(total_overdue_amount, currency),
            "overdue_count": len(overdue),
            "expiring_contracts_count": len(expiring),
            "open_maintenance_count": open_maint,
            "as_of": today,
        }
