"""
application/services/commission_service.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Enterprise Commission Calculation Engine.
Deterministic, extensible, financially precise.
"""
from __future__ import annotations

import json
import logging
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from infrastructure.database.models.commission_model import (
    AgentORM, CommissionORM, CommissionRuleORM
)
from infrastructure.multitenancy.context import require_tenant_context

logger = logging.getLogger(__name__)

PENNY = Decimal("0.01")


class CommissionCalculationError(Exception):
    pass


class CommissionService:
    def __init__(self, session: Session) -> None:
        self._session = session

    #  Reference 

    def _next_ref(self) -> str:
        count = self._session.execute(
            select(func.count()).select_from(CommissionORM)
        ).scalar() or 0
        return f"COM-{datetime.now(UTC).year}-{count + 1:05d}"

    def _next_agent_code(self) -> str:
        count = self._session.execute(
            select(func.count()).select_from(AgentORM)
        ).scalar() or 0
        return f"AGT-{count + 1:04d}"

    #  Commission Rules 

    def list_rules(self) -> list[dict]:
        ctx = require_tenant_context()
        rows = self._session.execute(
            select(CommissionRuleORM)
            .where(CommissionRuleORM.owner_id == ctx.owner_id)
            .order_by(CommissionRuleORM.is_default.desc(), CommissionRuleORM.name)
        ).scalars().all()
        return [self._rule_to_dict(r) for r in rows]

    def get_rule(self, rule_id: int) -> dict | None:
        ctx = require_tenant_context()
        r = self._session.execute(
            select(CommissionRuleORM).where(
                CommissionRuleORM.id == rule_id,
                CommissionRuleORM.owner_id == ctx.owner_id,
            )
        ).scalar_one_or_none()
        return self._rule_to_dict(r) if r else None

    def get_default_rule(self) -> CommissionRuleORM | None:
        ctx = require_tenant_context()
        return self._session.execute(
            select(CommissionRuleORM).where(
                CommissionRuleORM.owner_id == ctx.owner_id,
                CommissionRuleORM.is_default == True,
                CommissionRuleORM.is_active == True,
            )
        ).scalar_one_or_none()

    def create_rule(self, data: dict) -> dict:
        ctx = require_tenant_context()
        if data.get("is_default"):
            # Unset any existing default
            self._session.execute(
                select(CommissionRuleORM)
                .where(CommissionRuleORM.owner_id == ctx.owner_id, CommissionRuleORM.is_default == True)
            )
            existing_defaults = self._session.execute(
                select(CommissionRuleORM).where(
                    CommissionRuleORM.owner_id == ctx.owner_id,
                    CommissionRuleORM.is_default == True,
                )
            ).scalars().all()
            for r in existing_defaults:
                r.is_default = False

        rule = CommissionRuleORM(
            owner_id=ctx.owner_id,
            name=data["name"],
            description=data.get("description", ""),
            rule_type=data.get("rule_type", "percentage"),
            percentage=Decimal(str(data.get("percentage", "5.000"))),
            fixed_amount=Decimal(str(data.get("fixed_amount", "0"))),
            currency=data.get("currency", "QAR"),
            tiers_json=json.dumps(data.get("tiers", [])),
            applies_to=data.get("applies_to", "all"),
            agent_split_pct=Decimal(str(data.get("agent_split_pct", "50.000"))),
            agency_split_pct=Decimal(str(data.get("agency_split_pct", "50.000"))),
            owner_split_pct=Decimal(str(data.get("owner_split_pct", "0.000"))),
            is_default=bool(data.get("is_default", False)),
            requires_approval=bool(data.get("requires_approval", False)),
        )
        self._session.add(rule)
        self._session.flush()
        return self._rule_to_dict(rule)

    #  Agents 

    def list_agents(self, active_only: bool = True) -> list[dict]:
        ctx = require_tenant_context()
        stmt = select(AgentORM).where(AgentORM.owner_id == ctx.owner_id)
        if active_only:
            stmt = stmt.where(AgentORM.is_active == True)
        stmt = stmt.order_by(AgentORM.name)
        return [self._agent_to_dict(a) for a in self._session.execute(stmt).scalars().all()]

    def get_agent(self, agent_id: int) -> dict | None:
        ctx = require_tenant_context()
        a = self._session.execute(
            select(AgentORM).where(
                AgentORM.id == agent_id,
                AgentORM.owner_id == ctx.owner_id,
            )
        ).scalar_one_or_none()
        return self._agent_to_dict(a) if a else None

    def create_agent(self, data: dict) -> dict:
        ctx = require_tenant_context()
        agent = AgentORM(
            owner_id=ctx.owner_id,
            name=data["name"],
            name_ar=data.get("name_ar", ""),
            agent_code=data.get("agent_code") or self._next_agent_code(),
            agency_name=data.get("agency_name", ""),
            license_number=data.get("license_number", ""),
            phone=data.get("phone", ""),
            email=data.get("email", ""),
            bank_details=data.get("bank_details", ""),
            commission_rule_id=data.get("commission_rule_id") or None,
            notes=data.get("notes", ""),
        )
        self._session.add(agent)
        self._session.flush()
        return self._agent_to_dict(agent)

    def update_agent(self, agent_id: int, data: dict) -> dict | None:
        ctx = require_tenant_context()
        agent = self._session.execute(
            select(AgentORM).where(
                AgentORM.id == agent_id,
                AgentORM.owner_id == ctx.owner_id,
            )
        ).scalar_one_or_none()
        if not agent:
            return None
        for f in ["name", "name_ar", "agency_name", "license_number", "phone",
                  "email", "bank_details", "notes", "is_active"]:
            if f in data:
                setattr(agent, f, data[f])
        if "commission_rule_id" in data:
            agent.commission_rule_id = data["commission_rule_id"] or None
        agent.updated_at = datetime.now(UTC).replace(tzinfo=None)
        self._session.flush()
        return self._agent_to_dict(agent)

    #  Commission Calculation Engine 

    def calculate(
        self,
        base_amount: Decimal,
        rule: CommissionRuleORM | None = None,
        rule_id: int | None = None,
    ) -> dict:
        """
        Deterministic commission calculator.
        Returns gross + split breakdown. All amounts rounded to 2dp.
        """
        if rule is None and rule_id:
            ctx = require_tenant_context()
            rule = self._session.execute(
                select(CommissionRuleORM).where(
                    CommissionRuleORM.id == rule_id,
                    CommissionRuleORM.owner_id == ctx.owner_id,
                )
            ).scalar_one_or_none()

        if rule is None:
            rule = self.get_default_rule()

        if rule is None:
            # Fallback: 5% with 50/50 split
            gross = (base_amount * Decimal("0.05")).quantize(PENNY, ROUND_HALF_UP)
            return {
                "gross": float(gross),
                "agent_amount": float((gross * Decimal("0.5")).quantize(PENNY, ROUND_HALF_UP)),
                "agency_amount": float((gross * Decimal("0.5")).quantize(PENNY, ROUND_HALF_UP)),
                "owner_amount": 0.0,
                "rule_used": "fallback_5pct",
            }

        if rule.rule_type == "percentage":
            gross = (base_amount * rule.percentage / Decimal("100")).quantize(PENNY, ROUND_HALF_UP)
        elif rule.rule_type == "fixed":
            gross = rule.fixed_amount.quantize(PENNY, ROUND_HALF_UP)
        elif rule.rule_type == "first_month":
            gross = (base_amount / Decimal("12")).quantize(PENNY, ROUND_HALF_UP)
        elif rule.rule_type == "tiered":
            gross = self._tiered_calc(base_amount, json.loads(rule.tiers_json or "[]"))
        else:
            gross = (base_amount * rule.percentage / Decimal("100")).quantize(PENNY, ROUND_HALF_UP)

        agent_amt = (gross * rule.agent_split_pct / Decimal("100")).quantize(PENNY, ROUND_HALF_UP)
        agency_amt = (gross * rule.agency_split_pct / Decimal("100")).quantize(PENNY, ROUND_HALF_UP)
        owner_amt = (gross * rule.owner_split_pct / Decimal("100")).quantize(PENNY, ROUND_HALF_UP)

        # Ensure splits sum exactly to gross
        diff = gross - agent_amt - agency_amt - owner_amt
        agent_amt += diff  # assign residual to agent

        return {
            "gross": float(gross),
            "agent_amount": float(agent_amt),
            "agency_amount": float(agency_amt),
            "owner_amount": float(owner_amt),
            "rule_used": rule.name,
            "rule_id": rule.id,
        }

    def _tiered_calc(self, base: Decimal, tiers: list[dict]) -> Decimal:
        for tier in reversed(tiers):
            min_r = Decimal(str(tier.get("min_rent", 0)))
            max_r = Decimal(str(tier.get("max_rent", 9_999_999)))
            if min_r <= base <= max_r:
                pct = Decimal(str(tier.get("pct", 5)))
                return (base * pct / Decimal("100")).quantize(PENNY, ROUND_HALF_UP)
        # Default 5%
        return (base * Decimal("0.05")).quantize(PENNY, ROUND_HALF_UP)

    #  Commission Records 

    def create_commission(self, data: dict) -> dict:
        ctx = require_tenant_context()
        base = Decimal(str(data["base_amount"]))
        rule_id = data.get("rule_id")
        rule = None
        if rule_id:
            rule = self._session.execute(
                select(CommissionRuleORM).where(
                    CommissionRuleORM.id == rule_id,
                    CommissionRuleORM.owner_id == ctx.owner_id,
                )
            ).scalar_one_or_none()

        calc = self.calculate(base, rule=rule)

        # Manual override
        if data.get("gross_commission"):
            gross = Decimal(str(data["gross_commission"]))
            calc["gross"] = float(gross)
            calc["agent_amount"] = float(
                (gross * Decimal("0.5")).quantize(PENNY, ROUND_HALF_UP)
            )
            calc["agency_amount"] = float(
                (gross - Decimal(str(calc["agent_amount"]))).quantize(PENNY, ROUND_HALF_UP)
            )

        c = CommissionORM(
            owner_id=ctx.owner_id,
            reference_number=self._next_ref(),
            contract_id=data.get("contract_id") or None,
            agent_id=data.get("agent_id") or None,
            rule_id=rule_id or None,
            commission_type=data.get("commission_type", "contract"),
            base_amount=base,
            rule_snapshot_json=json.dumps(calc),
            gross_commission=Decimal(str(calc["gross"])),
            agent_amount=Decimal(str(calc["agent_amount"])),
            agency_amount=Decimal(str(calc["agency_amount"])),
            owner_amount=Decimal(str(calc["owner_amount"])),
            currency=data.get("currency", "QAR"),
            is_manual_override=bool(data.get("is_manual_override", False)),
            override_reason=data.get("override_reason", ""),
            commission_date=(
                data["commission_date"] if isinstance(data["commission_date"], date)
                else date.fromisoformat(str(data["commission_date"]))
            ) if data.get("commission_date") else date.today(),
            due_date=data.get("due_date") or None,
            status=data.get("status", "pending"),
            notes=data.get("notes", ""),
        )
        self._session.add(c)
        self._session.flush()
        logger.info("Commission created: %s gross=%s", c.reference_number, c.gross_commission)
        return self._comm_to_dict(c)

    def list_commissions(
        self,
        agent_id: int | None = None,
        contract_id: int | None = None,
        status: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[dict], int]:
        ctx = require_tenant_context()
        stmt = (
            select(CommissionORM)
            .options(
                joinedload(CommissionORM.agent_),
                joinedload(CommissionORM.contract),
            )
            .where(
                CommissionORM.owner_id == ctx.owner_id,
                CommissionORM.is_deleted == False,
            )
        )
        if agent_id:
            stmt = stmt.where(CommissionORM.agent_id == agent_id)
        if contract_id:
            stmt = stmt.where(CommissionORM.contract_id == contract_id)
        if status:
            stmt = stmt.where(CommissionORM.status == status)
        if date_from:
            stmt = stmt.where(CommissionORM.commission_date >= date_from)
        if date_to:
            stmt = stmt.where(CommissionORM.commission_date <= date_to)

        total = self._session.execute(
            select(func.count()).select_from(stmt.with_only_columns(CommissionORM.id).subquery())
        ).scalar() or 0

        stmt = stmt.order_by(CommissionORM.commission_date.desc()).offset((page - 1) * page_size).limit(page_size)
        rows = self._session.execute(stmt).unique().scalars().all()
        return [self._comm_to_dict(r) for r in rows], total

    def get_commission(self, commission_id: int) -> dict | None:
        ctx = require_tenant_context()
        c = self._session.execute(
            select(CommissionORM)
            .options(
                joinedload(CommissionORM.agent_),
                joinedload(CommissionORM.contract),
            )
            .where(
                CommissionORM.id == commission_id,
                CommissionORM.owner_id == ctx.owner_id,
                CommissionORM.is_deleted == False,
            )
        ).unique().scalar_one_or_none()
        return self._comm_to_dict(c) if c else None

    def mark_paid(self, commission_id: int, paid_date: date | None = None) -> dict | None:
        ctx = require_tenant_context()
        c = self._session.execute(
            select(CommissionORM).where(
                CommissionORM.id == commission_id,
                CommissionORM.owner_id == ctx.owner_id,
            )
        ).scalar_one_or_none()
        if not c:
            return None
        c.status = "paid"
        c.agent_paid_date = paid_date or date.today()
        c.agency_paid_date = paid_date or date.today()
        self._session.flush()
        return self._comm_to_dict(c)

    def summary(self, date_from: date, date_to: date) -> dict:
        ctx = require_tenant_context()
        stmt = select(
            func.count(CommissionORM.id),
            func.coalesce(func.sum(CommissionORM.gross_commission), 0),
            func.coalesce(func.sum(CommissionORM.agent_amount), 0),
            func.coalesce(func.sum(CommissionORM.agency_amount), 0),
        ).where(
            CommissionORM.owner_id == ctx.owner_id,
            CommissionORM.is_deleted == False,
            CommissionORM.commission_date >= date_from,
            CommissionORM.commission_date <= date_to,
        )
        count, gross, agent_amt, agency_amt = self._session.execute(stmt).one()

        pending_count, pending_gross = self._session.execute(
            select(func.count(CommissionORM.id), func.coalesce(func.sum(CommissionORM.gross_commission), 0))
            .where(
                CommissionORM.owner_id == ctx.owner_id,
                CommissionORM.is_deleted == False,
                CommissionORM.status == "pending",
                CommissionORM.commission_date >= date_from,
                CommissionORM.commission_date <= date_to,
            )
        ).one()

        return {
            "total_count": count,
            "total_gross": float(gross),
            "total_agent": float(agent_amt),
            "total_agency": float(agency_amt),
            "pending_count": pending_count,
            "pending_gross": float(pending_gross),
        }

    def agent_performance(self, date_from: date, date_to: date) -> list[dict]:
        ctx = require_tenant_context()
        rows = self._session.execute(
            select(
                AgentORM.id,
                AgentORM.name,
                AgentORM.agent_code,
                AgentORM.agency_name,
                func.count(CommissionORM.id).label("deal_count"),
                func.coalesce(func.sum(CommissionORM.gross_commission), 0).label("gross"),
                func.coalesce(func.sum(CommissionORM.agent_amount), 0).label("earned"),
            )
            .join(CommissionORM, CommissionORM.agent_id == AgentORM.id, isouter=True)
            .where(
                AgentORM.owner_id == ctx.owner_id,
                AgentORM.is_active == True,
            )
            .group_by(AgentORM.id, AgentORM.name, AgentORM.agent_code, AgentORM.agency_name)
            .order_by(func.sum(CommissionORM.gross_commission).desc().nullslast())
        ).all()
        return [
            {
                "agent_id": r.id,
                "name": r.name,
                "agent_code": r.agent_code,
                "agency_name": r.agency_name,
                "deal_count": r.deal_count,
                "gross": float(r.gross),
                "earned": float(r.earned),
            }
            for r in rows
        ]

    def _rule_to_dict(self, r: CommissionRuleORM) -> dict:
        return {
            "id": r.id,
            "name": r.name,
            "description": r.description,
            "rule_type": r.rule_type,
            "percentage": float(r.percentage),
            "fixed_amount": float(r.fixed_amount),
            "currency": r.currency,
            "agent_split_pct": float(r.agent_split_pct),
            "agency_split_pct": float(r.agency_split_pct),
            "owner_split_pct": float(r.owner_split_pct),
            "is_active": r.is_active,
            "is_default": r.is_default,
            "requires_approval": r.requires_approval,
        }

    def _agent_to_dict(self, a: AgentORM) -> dict:
        return {
            "id": a.id,
            "name": a.name,
            "name_ar": a.name_ar,
            "agent_code": a.agent_code,
            "agency_name": a.agency_name,
            "license_number": a.license_number,
            "phone": a.phone,
            "email": a.email,
            "commission_rule_id": a.commission_rule_id,
            "is_active": a.is_active,
            "notes": a.notes,
        }

    def _comm_to_dict(self, c: CommissionORM) -> dict:
        return {
            "id": c.id,
            "reference_number": c.reference_number,
            "contract_id": c.contract_id,
            "contract_number": c.contract.contract_number if c.contract else "",
            "agent_id": c.agent_id,
            "agent_name": c.agent_.name if c.agent_ else "",
            "agent_code": c.agent_.agent_code if c.agent_ else "",
            "commission_type": c.commission_type,
            "base_amount": float(c.base_amount),
            "gross_commission": float(c.gross_commission),
            "agent_amount": float(c.agent_amount),
            "agency_amount": float(c.agency_amount),
            "owner_amount": float(c.owner_amount),
            "currency": c.currency,
            "commission_date": c.commission_date.isoformat() if c.commission_date else "",
            "due_date": c.due_date.isoformat() if c.due_date else "",
            "status": c.status,
            "approval_status": c.approval_status,
            "agent_paid_date": c.agent_paid_date.isoformat() if c.agent_paid_date else "",
            "agency_paid_date": c.agency_paid_date.isoformat() if c.agency_paid_date else "",
            "is_manual_override": c.is_manual_override,
            "notes": c.notes,
            "created_at": c.created_at.isoformat() if c.created_at else "",
        }
