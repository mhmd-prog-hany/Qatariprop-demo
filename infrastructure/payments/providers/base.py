"""
infrastructure/payments/providers/base.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Abstract base class and shared data structures for all payment gateway providers.

الواجهة المجردة ومنطق البيانات المشترك لجميع مزودي بوابات الدفع.
"""
from __future__ import annotations

import hashlib
import hmac
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any


class GatewayPaymentStatus(StrEnum):
    """Unified payment status across all gateways."""
    PENDING     = "pending"
    PROCESSING  = "processing"
    COMPLETED   = "completed"
    FAILED      = "failed"
    CANCELLED   = "cancelled"
    REFUNDED    = "refunded"
    EXPIRED     = "expired"
    REQUIRES_ACTION = "requires_action"   # 3DS / redirect needed

    @property
    def is_terminal(self) -> bool:
        return self in (
            GatewayPaymentStatus.COMPLETED,
            GatewayPaymentStatus.FAILED,
            GatewayPaymentStatus.CANCELLED,
            GatewayPaymentStatus.REFUNDED,
        )

    @property
    def is_success(self) -> bool:
        return self == GatewayPaymentStatus.COMPLETED

    @property
    def label_ar(self) -> str:
        return {
            "pending": "معلق",
            "processing": "جاري المعالجة",
            "completed": "مكتمل",
            "failed": "فشل",
            "cancelled": "ملغي",
            "refunded": "مسترد",
            "expired": "منتهي الصلاحية",
            "requires_action": "يتطلب إجراء",
        }[self.value]


@dataclass
class GatewayPaymentRequest:
    """
    Provider-agnostic payment initiation request.

    طلب بدء الدفع بدون تعيين لمزود معين.
    """
    amount: Decimal
    currency: str                  # Always "QAR" for Qatari properties
    payment_id: int                # Internal QatariProp payment.id
    reference_number: str          # Human-readable ref (PAY-2025-00001)
    description: str
    customer_name: str
    customer_email: str
    customer_phone: str
    return_url: str                # After payment redirect
    webhook_url: str               # Async notification URL
    idempotency_key: str = ""      # Prevent duplicate charges
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.idempotency_key:
            self.idempotency_key = self.reference_number


@dataclass
class GatewayPaymentResponse:
    """
    Provider-agnostic payment initiation response.

    استجابة بدء الدفع الموحدة.
    """
    success: bool
    gateway_transaction_id: str     # Provider's transaction identifier
    checkout_url: str | None        # Redirect customer here (if needed)
    checkout_id: str | None         # HPP / embedded form ID
    status: GatewayPaymentStatus
    error_code: str | None = None
    error_message: str | None = None
    provider: str = ""
    raw_response: dict[str, Any] = field(default_factory=dict)
    expires_at: datetime | None = None


@dataclass
class WebhookPayload:
    """
    Normalised webhook notification from any payment gateway.

    إشعار webhook الموحد من أي بوابة دفع.
    """
    provider: str
    gateway_transaction_id: str
    reference_number: str           # Our internal reference
    status: GatewayPaymentStatus
    amount: Decimal
    currency: str
    timestamp: datetime
    signature_valid: bool = False
    raw_data: dict[str, Any] = field(default_factory=dict)
    error_code: str | None = None
    error_message: str | None = None


class PaymentGatewayProvider(ABC):
    """
    Abstract base class for all payment gateway providers.

    القاعدة المجردة لجميع مزودي بوابات الدفع.

    Implementations must be:
    - Stateless (instantiated per-request or as singleton)
    - Async-safe
    - Idempotency-aware
    """

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Short identifier for this provider: 'hyperpay' | 'tap' | 'qpay'."""
        ...

    @property
    @abstractmethod
    def is_sandbox(self) -> bool:
        """Returns True when operating in sandbox/test mode."""
        ...

    @abstractmethod
    async def initiate_payment(
        self, request: GatewayPaymentRequest
    ) -> GatewayPaymentResponse:
        """
        Create a payment session and return checkout details.

        إنشاء جلسة دفع وإعادة تفاصيل الدفع.

        Returns checkout_url for redirect-based flows, or checkout_id
        for embedded widget flows.
        """
        ...

    @abstractmethod
    async def verify_payment(
        self, gateway_transaction_id: str
    ) -> GatewayPaymentResponse:
        """
        Query the gateway to get current payment status.

        الاستعلام عن الحالة الحالية للدفع من البوابة.
        """
        ...

    @abstractmethod
    async def process_webhook(
        self, payload: dict[str, Any], headers: dict[str, str]
    ) -> WebhookPayload:
        """
        Parse and verify an incoming webhook notification.

        تحليل والتحقق من إشعار webhook الوارد.
        """
        ...

    @abstractmethod
    async def refund_payment(
        self,
        gateway_transaction_id: str,
        amount: Decimal,
        reason: str = "",
    ) -> GatewayPaymentResponse:
        """
        Initiate a full or partial refund.

        بدء استرداد كامل أو جزئي.
        """
        ...

    # ------------------------------------------------------------------
    # Shared helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _hmac_sha256(secret: str, message: str) -> str:
        """Compute HMAC-SHA256 signature for webhook verification."""
        return hmac.new(
            secret.encode(),
            message.encode(),
            hashlib.sha256,
        ).hexdigest()

    @staticmethod
    def _constant_time_compare(a: str, b: str) -> bool:
        """Timing-safe string comparison to prevent timing attacks."""
        return hmac.compare_digest(a.encode(), b.encode())

    @staticmethod
    def _utcnow() -> datetime:
        return datetime.now(UTC).replace(tzinfo=None)
