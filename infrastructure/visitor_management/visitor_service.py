"""
infrastructure/visitor_management/visitor_service.py
=====================================================
Visitor Management Platform — Full Enterprise Service
"""
from __future__ import annotations

import io
import json
import secrets
import string
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from infrastructure.database.models.enterprise_expansion_models import (
    VisitorAccessPassORM,
    VisitorCheckLogORM,
    VisitorRegistrationORM,
)

_NOW = lambda: datetime.now(UTC).replace(tzinfo=None)


def _gen_code(prefix: str = "VIS") -> str:
    chars = string.ascii_uppercase + string.digits
    return f"{prefix}-" + "".join(secrets.choice(chars) for _ in range(10))


class VisitorManagementService:

    def __init__(self, session: Session):
        self.session = session

    #  Registration 

    def register_visitor(
        self,
        owner_id: int,
        property_id: int | None,
        full_name: str,
        visitor_type: str = "visitor",
        **kwargs,
    ) -> VisitorRegistrationORM:
        reg = VisitorRegistrationORM(
            owner_id=owner_id,
            property_id=property_id,
            registration_code=_gen_code("VIS"),
            full_name=full_name,
            visitor_type=visitor_type,
            **kwargs,
        )
        self.session.add(reg)
        self.session.flush()
        return reg

    def list_registrations(
        self,
        owner_id: int,
        approval_status: str | None = None,
        visitor_type: str | None = None,
        property_id: int | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list, int]:
        q = self.session.query(VisitorRegistrationORM).filter_by(owner_id=owner_id)
        if approval_status:
            q = q.filter_by(approval_status=approval_status)
        if visitor_type:
            q = q.filter_by(visitor_type=visitor_type)
        if property_id:
            q = q.filter_by(property_id=property_id)
        total = q.count()
        items = q.order_by(VisitorRegistrationORM.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
        return items, total

    def get_registration(self, owner_id: int, reg_id: int) -> VisitorRegistrationORM | None:
        return self.session.query(VisitorRegistrationORM).filter_by(id=reg_id, owner_id=owner_id).first()

    def approve_visitor(
        self, owner_id: int, reg_id: int, approved_by_id: int,
        valid_hours: int = 8,
    ) -> VisitorRegistrationORM | None:
        reg = self.get_registration(owner_id, reg_id)
        if not reg:
            return None
        now = _NOW()
        reg.approval_status = "approved"
        reg.approved_by_id = approved_by_id
        reg.approved_at = now
        reg.updated_at = now

        # Auto-generate access pass
        valid_from = reg.scheduled_arrival or now
        valid_until = reg.scheduled_departure or (valid_from + timedelta(hours=valid_hours))
        self.generate_access_pass(owner_id, reg_id, valid_from=valid_from, valid_until=valid_until)

        self.session.flush()
        return reg

    def reject_visitor(
        self, owner_id: int, reg_id: int, reason: str = ""
    ) -> VisitorRegistrationORM | None:
        reg = self.get_registration(owner_id, reg_id)
        if not reg:
            return None
        reg.approval_status = "rejected"
        reg.rejection_reason = reason
        reg.updated_at = _NOW()
        self.session.flush()
        return reg

    #  Access Passes 

    def generate_access_pass(
        self,
        owner_id: int,
        visitor_id: int,
        valid_from: datetime | None = None,
        valid_until: datetime | None = None,
        pass_type: str = "single_use",
        access_areas: list[str] | None = None,
        max_uses: int = 1,
    ) -> VisitorAccessPassORM:
        now = _NOW()
        vf = valid_from or now
        vu = valid_until or (now + timedelta(hours=24))
        pass_code = _gen_code("PASS")

        # Generate QR data (JSON payload for scanning)
        qr_payload = json.dumps({
            "pass_code": pass_code,
            "visitor_id": visitor_id,
            "owner_id": owner_id,
            "valid_from": vf.isoformat(),
            "valid_until": vu.isoformat(),
            "areas": access_areas or ["main_entrance"],
        })

        access_pass = VisitorAccessPassORM(
            visitor_id=visitor_id,
            owner_id=owner_id,
            pass_code=pass_code,
            qr_data=qr_payload,
            pass_type=pass_type,
            access_areas_json=json.dumps(access_areas or ["main_entrance"]),
            valid_from=vf,
            valid_until=vu,
            max_uses=max_uses,
        )
        self.session.add(access_pass)
        self.session.flush()
        return access_pass

    def get_active_passes(self, owner_id: int, visitor_id: int) -> list[VisitorAccessPassORM]:
        now = _NOW()
        return (
            self.session.query(VisitorAccessPassORM)
            .filter_by(visitor_id=visitor_id, owner_id=owner_id, is_active=True)
            .filter(VisitorAccessPassORM.valid_until >= now)
            .all()
        )

    def deactivate_pass(self, owner_id: int, pass_id: int, reason: str = "") -> bool:
        p = self.session.query(VisitorAccessPassORM).filter_by(id=pass_id, owner_id=owner_id).first()
        if not p:
            return False
        p.is_active = False
        p.deactivated_at = _NOW()
        p.deactivated_reason = reason
        self.session.flush()
        return True

    def generate_qr_image_bytes(self, qr_data: str) -> bytes:
        """Generate QR code PNG bytes."""
        try:
            import qrcode
            qr = qrcode.QRCode(version=1, box_size=8, border=4)
            qr.add_data(qr_data)
            qr.make(fit=True)
            img = qr.make_image(fill_color="black", back_color="white")
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            return buf.getvalue()
        except Exception:
            return b""

    #  Check-In / Check-Out 

    def check_in(
        self,
        owner_id: int,
        visitor_id: int,
        property_id: int | None = None,
        pass_id: int | None = None,
        checkpoint: str = "main_entrance",
        verified_by_id: int | None = None,
        method: str = "manual",
        notes: str = "",
    ) -> VisitorCheckLogORM:
        log = VisitorCheckLogORM(
            visitor_id=visitor_id,
            owner_id=owner_id,
            property_id=property_id,
            pass_id=pass_id,
            event_type="check_in",
            checkpoint=checkpoint,
            verified_by_id=verified_by_id,
            verification_method=method,
            notes=notes,
        )
        self.session.add(log)
        # Mark pass used
        if pass_id:
            p = self.session.query(VisitorAccessPassORM).filter_by(id=pass_id, owner_id=owner_id).first()
            if p:
                p.used_count += 1
                p.last_used_at = _NOW()
                if p.pass_type == "single_use" and p.used_count >= p.max_uses:
                    p.is_active = False
        self.session.flush()
        return log

    def check_out(
        self,
        owner_id: int,
        visitor_id: int,
        checkpoint: str = "main_entrance",
        verified_by_id: int | None = None,
        notes: str = "",
    ) -> VisitorCheckLogORM:
        log = VisitorCheckLogORM(
            visitor_id=visitor_id,
            owner_id=owner_id,
            event_type="check_out",
            checkpoint=checkpoint,
            verified_by_id=verified_by_id,
            verification_method="manual",
            notes=notes,
        )
        self.session.add(log)
        self.session.flush()
        return log

    def get_check_logs(self, owner_id: int, visitor_id: int) -> list[VisitorCheckLogORM]:
        return (
            self.session.query(VisitorCheckLogORM)
            .filter_by(visitor_id=visitor_id, owner_id=owner_id)
            .order_by(VisitorCheckLogORM.logged_at.desc())
            .all()
        )

    #  Analytics 

    def get_analytics(self, owner_id: int, days: int = 30) -> dict:
        cutoff = _NOW() - timedelta(days=days)
        regs = (
            self.session.query(VisitorRegistrationORM)
            .filter_by(owner_id=owner_id)
            .filter(VisitorRegistrationORM.created_at >= cutoff)
            .all()
        )
        logs = (
            self.session.query(VisitorCheckLogORM)
            .filter_by(owner_id=owner_id)
            .filter(VisitorCheckLogORM.logged_at >= cutoff)
            .all()
        )

        by_type: dict[str, int] = {}
        by_status: dict[str, int] = {}
        for r in regs:
            by_type[r.visitor_type] = by_type.get(r.visitor_type, 0) + 1
            by_status[r.approval_status] = by_status.get(r.approval_status, 0) + 1

        checkins = sum(1 for l in logs if l.event_type == "check_in")
        checkouts = sum(1 for l in logs if l.event_type == "check_out")

        # Pending approvals
        pending = self.session.query(VisitorRegistrationORM).filter_by(
            owner_id=owner_id, approval_status="pending"
        ).count()

        return {
            "total_registrations": len(regs),
            "by_type": by_type,
            "by_status": by_status,
            "total_checkins": checkins,
            "total_checkouts": checkouts,
            "pending_approvals": pending,
            "period_days": days,
        }
