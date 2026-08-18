"""
integrations/accounting/gulf_ledger/revenue_recognition.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 12 — Revenue Recognition Engine.
ADDITIVE — zero changes to existing code.

Handles:
  - Rental revenue (straight-line over lease term)
  - SaaS subscription revenue (monthly recognition)
  - Advance payment recognition
  - Deferred revenue management
  - ASC 606 / IFRS 15 compliant recognition logic
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from enum import Enum
from typing import Optional
import calendar

logger = logging.getLogger(__name__)


class RevenueType(str, Enum):
    RENTAL_INCOME   = "rental_income"
    SERVICE_CHARGE  = "service_charge"
    SAAS_SUBSCRIPTION = "saas_subscription"
    ADVANCE_PAYMENT = "advance_payment"
    DEPOSIT         = "deposit"
    LATE_FEE        = "late_fee"
    COMMISSION      = "commission"


class RecognitionMethod(str, Enum):
    STRAIGHT_LINE       = "straight_line"     # Equal monthly amounts
    POINT_IN_TIME       = "point_in_time"     # Recognize all at once
    PERCENTAGE_COMPLETE = "percentage_complete"


@dataclass
class RecognitionScheduleEntry:
    """Single period entry in a recognition schedule."""
    period:          str       # "2024-01", "2024-02", ...
    period_start:    date
    period_end:      date
    amount:          Decimal
    recognized:      bool = False
    recognized_date: Optional[date] = None

    def to_dict(self) -> dict:
        return {
            "period":          self.period,
            "period_start":    str(self.period_start),
            "period_end":      str(self.period_end),
            "amount":          str(self.amount),
            "recognized":      self.recognized,
            "recognized_date": str(self.recognized_date) if self.recognized_date else None,
        }


@dataclass
class RevenueRecognitionPlan:
    """Complete revenue recognition plan for a contract/transaction."""
    plan_id:          str
    revenue_type:     RevenueType
    method:           RecognitionMethod
    total_amount:     Decimal
    currency:         str
    contract_start:   date
    contract_end:     date
    schedule:         list[RecognitionScheduleEntry] = field(default_factory=list)

    # Links to QatariProp entities (read-only)
    qatariprop_contract_id: Optional[int] = None
    qatariprop_tenant_id:   Optional[int] = None
    qatariprop_property_id: Optional[int] = None

    @property
    def recognized_amount(self) -> Decimal:
        return sum(e.amount for e in self.schedule if e.recognized)

    @property
    def deferred_amount(self) -> Decimal:
        return sum(e.amount for e in self.schedule if not e.recognized)

    @property
    def recognition_pct(self) -> float:
        if self.total_amount == 0:
            return 0.0
        return float(self.recognized_amount / self.total_amount * 100)

    def to_dict(self) -> dict:
        return {
            "plan_id":          self.plan_id,
            "revenue_type":     self.revenue_type.value,
            "method":           self.method.value,
            "total_amount":     str(self.total_amount),
            "currency":         self.currency,
            "contract_start":   str(self.contract_start),
            "contract_end":     str(self.contract_end),
            "recognized_amount": str(self.recognized_amount),
            "deferred_amount":   str(self.deferred_amount),
            "recognition_pct":   round(self.recognition_pct, 1),
            "schedule_entries":  len(self.schedule),
            "schedule":          [e.to_dict() for e in self.schedule],
        }


class RevenueRecognitionEngine:
    """
    Revenue recognition engine following IFRS 15 principles.
    Handles rental and SaaS subscription models.
    Additive plugin — zero dependencies on existing models.
    """

    def build_rental_plan(
        self,
        contract_id: str,
        total_rent: Decimal,
        currency: str,
        start_date: date,
        end_date: date,
        tenant_id: Optional[int] = None,
        property_id: Optional[int] = None,
    ) -> RevenueRecognitionPlan:
        """
        Build straight-line rental revenue recognition plan.
        Splits total rent across contract months proportionally.
        """
        schedule = self._build_straight_line_schedule(
            total_rent, start_date, end_date
        )
        plan = RevenueRecognitionPlan(
            plan_id=f"REN-{contract_id}",
            revenue_type=RevenueType.RENTAL_INCOME,
            method=RecognitionMethod.STRAIGHT_LINE,
            total_amount=total_rent,
            currency=currency,
            contract_start=start_date,
            contract_end=end_date,
            schedule=schedule,
            qatariprop_contract_id=int(contract_id) if contract_id.isdigit() else None,
            qatariprop_tenant_id=tenant_id,
            qatariprop_property_id=property_id,
        )
        logger.info(
            "[RevRec] Rental plan created: %s — %s %s over %d periods",
            plan.plan_id, total_rent, currency, len(schedule),
        )
        return plan

    def build_saas_plan(
        self,
        subscription_id: str,
        monthly_fee: Decimal,
        currency: str,
        start_date: date,
        months: int,
    ) -> RevenueRecognitionPlan:
        """Build monthly SaaS subscription recognition plan."""
        end_date = self._add_months(start_date, months) - timedelta(days=1)
        schedule = []
        current = start_date
        for _ in range(months):
            period_end = self._add_months(current, 1) - timedelta(days=1)
            schedule.append(RecognitionScheduleEntry(
                period=current.strftime("%Y-%m"),
                period_start=current,
                period_end=period_end,
                amount=monthly_fee,
            ))
            current = self._add_months(current, 1)

        total = monthly_fee * months
        plan = RevenueRecognitionPlan(
            plan_id=f"SAAS-{subscription_id}",
            revenue_type=RevenueType.SAAS_SUBSCRIPTION,
            method=RecognitionMethod.STRAIGHT_LINE,
            total_amount=total,
            currency=currency,
            contract_start=start_date,
            contract_end=end_date,
            schedule=schedule,
        )
        logger.info(
            "[RevRec] SaaS plan created: %s — %s/mo x %d months",
            plan.plan_id, monthly_fee, months,
        )
        return plan

    def recognize_through_date(
        self,
        plan: RevenueRecognitionPlan,
        through_date: date,
    ) -> tuple[Decimal, int]:
        """
        Mark all periods up to through_date as recognized.
        Returns: (newly_recognized_amount, periods_count)
        """
        newly_recognized = Decimal("0")
        count = 0
        for entry in plan.schedule:
            if not entry.recognized and entry.period_end <= through_date:
                entry.recognized = True
                entry.recognized_date = through_date
                newly_recognized += entry.amount
                count += 1
        logger.info(
            "[RevRec] Recognized %s %s across %d periods for plan %s",
            newly_recognized, plan.currency, count, plan.plan_id,
        )
        return newly_recognized, count

    def get_deferred_revenue_report(
        self,
        plans: list[RevenueRecognitionPlan],
        as_of: date,
    ) -> dict:
        """Generate deferred revenue balance report as of a date."""
        total_deferred = Decimal("0")
        total_recognized = Decimal("0")
        plan_details = []

        for plan in plans:
            deferred = Decimal("0")
            recognized = Decimal("0")
            for entry in plan.schedule:
                if entry.period_start > as_of:
                    deferred += entry.amount
                else:
                    recognized += entry.amount

            total_deferred   += deferred
            total_recognized += recognized
            if deferred > 0:
                plan_details.append({
                    "plan_id":    plan.plan_id,
                    "type":       plan.revenue_type.value,
                    "currency":   plan.currency,
                    "deferred":   str(deferred),
                    "recognized": str(recognized),
                })

        return {
            "as_of_date":        str(as_of),
            "total_deferred":    str(total_deferred),
            "total_recognized":  str(total_recognized),
            "plans_with_deferred": len(plan_details),
            "details":           plan_details,
        }

    #  Internal helpers 

    def _build_straight_line_schedule(
        self,
        total: Decimal,
        start: date,
        end: date,
    ) -> list[RecognitionScheduleEntry]:
        """Build monthly schedule with equal amounts (last period absorbs rounding)."""
        months = self._months_between(start, end)
        if months == 0:
            months = 1
        monthly = (total / months).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        remainder = total - (monthly * months)

        schedule = []
        current = start
        for i in range(months):
            period_end = self._add_months(current, 1) - timedelta(days=1)
            if period_end > end:
                period_end = end
            amount = monthly + (remainder if i == months - 1 else Decimal("0"))
            schedule.append(RecognitionScheduleEntry(
                period=current.strftime("%Y-%m"),
                period_start=current,
                period_end=period_end,
                amount=amount,
            ))
            current = self._add_months(current, 1)
            if current > end:
                break
        return schedule

    @staticmethod
    def _add_months(d: date, months: int) -> date:
        month = d.month + months
        year  = d.year + (month - 1) // 12
        month = (month - 1) % 12 + 1
        day   = min(d.day, calendar.monthrange(year, month)[1])
        return date(year, month, day)

    @staticmethod
    def _months_between(start: date, end: date) -> int:
        return (end.year - start.year) * 12 + end.month - start.month + 1
