"""
infrastructure/payments/__init__.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Payment gateway abstraction layer for QatariProp.
Supports HyperPay, Tap Payments, and QPay.

طبقة تجريد بوابة الدفع — تدعم HyperPay و Tap و QPay.
"""
from .gateway_service import PaymentGatewayService
from .providers.base import (
    GatewayPaymentRequest,
    GatewayPaymentResponse,
    GatewayPaymentStatus,
    PaymentGatewayProvider,
    WebhookPayload,
)
from .providers.hyperpay import HyperPayProvider
from .providers.qpay import QPayProvider
from .providers.tap import TapProvider

__all__ = [
    "PaymentGatewayService",
    "PaymentGatewayProvider",
    "GatewayPaymentRequest",
    "GatewayPaymentResponse",
    "GatewayPaymentStatus",
    "WebhookPayload",
    "HyperPayProvider",
    "TapProvider",
    "QPayProvider",
]
