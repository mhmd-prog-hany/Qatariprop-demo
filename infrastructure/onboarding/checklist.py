"""
infrastructure/onboarding/checklist.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 11 — Enterprise Onboarding Checklist & Activation Engine.
ADDITIVE — no existing code modified.

Guided onboarding: Company Setup → Owner → Properties → WhatsApp →
                   Payments → Subscription → Readiness → Launch.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Optional

logger = logging.getLogger(__name__)


class OnboardingStep(str, Enum):
    COMPANY_SETUP = "company_setup"
    OWNER_PROFILE = "owner_profile"
    FIRST_PROPERTY = "first_property"
    WHATSAPP_CONFIG = "whatsapp_config"
    PAYMENT_CONFIG = "payment_config"
    SUBSCRIPTION_ACTIVATE = "subscription_activate"
    DATA_VALIDATION = "data_validation"
    LAUNCH_READY = "launch_ready"


STEP_WEIGHTS = {
    OnboardingStep.COMPANY_SETUP: 15,
    OnboardingStep.OWNER_PROFILE: 10,
    OnboardingStep.FIRST_PROPERTY: 20,
    OnboardingStep.WHATSAPP_CONFIG: 10,
    OnboardingStep.PAYMENT_CONFIG: 15,
    OnboardingStep.SUBSCRIPTION_ACTIVATE: 20,
    OnboardingStep.DATA_VALIDATION: 5,
    OnboardingStep.LAUNCH_READY: 5,
}

STEP_METADATA = {
    OnboardingStep.COMPANY_SETUP: {
        "title": "Company Setup",
        "title_ar": "إعداد الشركة",
        "description": "Configure your company profile, logo, and branding",
        "description_ar": "إعداد ملف الشركة والشعار والعلامة التجارية",
        "required": True,
        "estimated_minutes": 5,
    },
    OnboardingStep.OWNER_PROFILE: {
        "title": "Owner Profile",
        "title_ar": "ملف المالك",
        "description": "Complete your personal and contact information",
        "description_ar": "أكمل معلوماتك الشخصية وبيانات التواصل",
        "required": True,
        "estimated_minutes": 3,
    },
    OnboardingStep.FIRST_PROPERTY: {
        "title": "Add First Property",
        "title_ar": "إضافة أول عقار",
        "description": "Add at least one property to get started",
        "description_ar": "أضف عقاراً واحداً على الأقل للبدء",
        "required": True,
        "estimated_minutes": 10,
    },
    OnboardingStep.WHATSAPP_CONFIG: {
        "title": "WhatsApp Configuration",
        "title_ar": "إعداد واتساب",
        "description": "Connect WhatsApp for tenant notifications",
        "description_ar": "ربط واتساب لإشعارات المستأجرين",
        "required": False,
        "estimated_minutes": 5,
    },
    OnboardingStep.PAYMENT_CONFIG: {
        "title": "Payment Gateway",
        "title_ar": "بوابة الدفع",
        "description": "Configure payment gateways for rent collection",
        "description_ar": "إعداد بوابات الدفع لتحصيل الإيجارات",
        "required": False,
        "estimated_minutes": 8,
    },
    OnboardingStep.SUBSCRIPTION_ACTIVATE: {
        "title": "Activate Subscription",
        "title_ar": "تفعيل الاشتراك",
        "description": "Choose and activate your subscription plan",
        "description_ar": "اختر خطة الاشتراك وفعّلها",
        "required": True,
        "estimated_minutes": 3,
    },
    OnboardingStep.DATA_VALIDATION: {
        "title": "Data Validation",
        "title_ar": "التحقق من البيانات",
        "description": "Review and validate all entered information",
        "description_ar": "مراجعة والتحقق من جميع المعلومات المدخلة",
        "required": True,
        "estimated_minutes": 2,
    },
    OnboardingStep.LAUNCH_READY: {
        "title": "Ready to Launch",
        "title_ar": "جاهز للانطلاق",
        "description": "Your platform is configured and ready to use",
        "description_ar": "منصتك جاهزة للاستخدام",
        "required": True,
        "estimated_minutes": 1,
    },
}


@dataclass
class StepStatus:
    step: OnboardingStep
    completed: bool = False
    skipped: bool = False
    completed_at: Optional[datetime] = None
    error_message: Optional[str] = None
    metadata: dict = field(default_factory=dict)

    @property
    def weight(self) -> int:
        return STEP_WEIGHTS.get(self.step, 0)


@dataclass
class OnboardingSession:
    """Tracks onboarding progress for an owner. Persisted to Redis + DB."""
    owner_id: int
    steps: dict[OnboardingStep, StepStatus] = field(default_factory=dict)
    started_at: datetime = field(default_factory=lambda: datetime.now(tz=timezone.utc))
    completed_at: Optional[datetime] = None
    resumed_from: Optional[str] = None

    def __post_init__(self):
        if not self.steps:
            self.steps = {
                step: StepStatus(step=step) for step in OnboardingStep
            }

    @property
    def completion_score(self) -> int:
        """0-100 weighted completion score."""
        total_weight = sum(STEP_WEIGHTS.values())
        earned = sum(
            s.weight for s in self.steps.values()
            if s.completed
        )
        return round((earned / total_weight) * 100) if total_weight > 0 else 0

    @property
    def is_launch_ready(self) -> bool:
        required_steps = [
            step for step, meta in STEP_METADATA.items()
            if meta["required"]
        ]
        return all(
            self.steps[step].completed
            for step in required_steps
            if step in self.steps
        )

    @property
    def next_incomplete_step(self) -> Optional[OnboardingStep]:
        for step in OnboardingStep:
            if step in self.steps and not self.steps[step].completed:
                return step
        return None

    def complete_step(
        self,
        step: OnboardingStep,
        metadata: Optional[dict] = None,
    ) -> "OnboardingSession":
        if step in self.steps:
            self.steps[step].completed = True
            self.steps[step].completed_at = datetime.now(tz=timezone.utc)
            self.steps[step].metadata = metadata or {}
        if self.is_launch_ready and self.completed_at is None:
            self.completed_at = datetime.now(tz=timezone.utc)
            logger.info("[Phase11] Onboarding COMPLETE: owner=%d score=%d", self.owner_id, self.completion_score)
        return self

    def skip_step(self, step: OnboardingStep) -> "OnboardingSession":
        meta = STEP_METADATA.get(step, {})
        if meta.get("required"):
            raise ValueError(f"Cannot skip required step: {step.value}")
        if step in self.steps:
            self.steps[step].skipped = True
        return self

    def to_dict(self) -> dict:
        return {
            "owner_id": self.owner_id,
            "completion_score": self.completion_score,
            "is_launch_ready": self.is_launch_ready,
            "next_step": self.next_incomplete_step.value if self.next_incomplete_step else None,
            "started_at": self.started_at.isoformat(),
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "steps": {
                step.value: {
                    "completed": s.completed,
                    "skipped": s.skipped,
                    "completed_at": s.completed_at.isoformat() if s.completed_at else None,
                    **STEP_METADATA.get(step, {}),
                }
                for step, s in self.steps.items()
            },
        }


class OnboardingEngine:
    """Manages onboarding sessions with Redis-backed persistence."""

    SESSION_TTL = 86400 * 30  # 30 days

    def _redis_key(self, owner_id: int) -> str:
        try:
            from infrastructure.cache.redis_cluster import tenant_ns
            return tenant_ns(owner_id, "onboarding", "session")
        except Exception:
            return f"qp7:t{owner_id}:onboarding:session"

    def load_or_create(self, owner_id: int) -> OnboardingSession:
        """Load existing session or create a new one."""
        try:
            from infrastructure.cache.redis_cluster import tenant_cache_get
            data = tenant_cache_get(owner_id, "onboarding:session")
            if data:
                session = OnboardingSession(owner_id=owner_id)
                for step_name, step_data in data.get("steps", {}).items():
                    try:
                        step = OnboardingStep(step_name)
                        if step in session.steps:
                            session.steps[step].completed = step_data.get("completed", False)
                            session.steps[step].skipped = step_data.get("skipped", False)
                    except ValueError:
                        pass
                logger.debug("[Phase11] Loaded onboarding session for owner=%d", owner_id)
                return session
        except Exception as exc:
            logger.warning("[Phase11] Could not load session from Redis: %s", exc)

        return OnboardingSession(owner_id=owner_id)

    def save(self, session: OnboardingSession) -> bool:
        """Persist session to Redis."""
        try:
            from infrastructure.cache.redis_cluster import tenant_cache_set
            return tenant_cache_set(
                session.owner_id,
                "onboarding:session",
                session.to_dict(),
                ttl=self.SESSION_TTL,
            )
        except Exception as exc:
            logger.warning("[Phase11] Could not save onboarding session: %s", exc)
            return False

    def mark_step_complete(
        self,
        owner_id: int,
        step: OnboardingStep,
        metadata: Optional[dict] = None,
    ) -> OnboardingSession:
        session = self.load_or_create(owner_id)
        session.complete_step(step, metadata)
        self.save(session)
        return session

    def get_progress(self, owner_id: int) -> dict:
        session = self.load_or_create(owner_id)
        return session.to_dict()

    def auto_detect_completion(self, owner_id: int, db_session) -> OnboardingSession:
        """
        Auto-detect completed steps by inspecting the database.
        Called at login to keep onboarding state in sync.
        """
        session = self.load_or_create(owner_id)
        try:
            from sqlalchemy import select, func
            from infrastructure.database.models.property_model import PropertyORM
            from infrastructure.database.models.user_model import UserORM

            # Check if user has profile
            user = db_session.execute(
                select(UserORM).where(UserORM.id == owner_id)
            ).scalar_one_or_none()
            if user and user.full_name:
                session.complete_step(OnboardingStep.OWNER_PROFILE)

            # Check if first property added
            prop_count = db_session.execute(
                select(func.count(PropertyORM.id)).where(PropertyORM.owner_id == owner_id)
            ).scalar()
            if prop_count and prop_count > 0:
                session.complete_step(OnboardingStep.FIRST_PROPERTY)

        except Exception as exc:
            logger.debug("[Phase11] auto_detect_completion partial: %s", exc)

        self.save(session)
        return session
