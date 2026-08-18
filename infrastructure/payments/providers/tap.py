"""
infrastructure/payments/providers/tap.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Tap Payments gateway provider for QatariProp.

Tap Payments API: https://developers.tap.company/
Supports Qatar (QAR), redirect-based charge flow.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
from decimal import Decimal
from typing import Any

import httpx

from infrastructure.config.settings import get_settings
from .base import (
    GatewayPaymentRequest,
    GatewayPaymentResponse,
    GatewayPaymentStatus,
    PaymentGatewayProvider,
    WebhookPayload,
)

logger = logging.getLogger(__name__)

_TAP_STATUS_MAP: dict[str, GatewayPaymentStatus] = {
    "INITIATED": GatewayPaymentStatus.PENDING,
    "AUTHORIZED": GatewayPaymentStatus.PROCESSING,
    "CAPTURED": GatewayPaymentStatus.COMPLETED,
    "VOID": GatewayPaymentStatus.CANCELLED,
    "REFUNDED": GatewayPaymentStatus.REFUNDED,
    "FAILED": GatewayPaymentStatus.FAILED,
    "DECLINED": GatewayPaymentStatus.FAILED,
    "CANCELLED": GatewayPaymentStatus.CANCELLED,
    "TIMEDOUT": GatewayPaymentStatus.EXPIRED,
}


class TapProvider(PaymentGatewayProvider):
    """
    Tap Payments integration using the Charge API.
    Supports VISA, Mastercard, AMEX, and local payment methods.
    """

    def __init__(self) -> None:
        s = get_settings()
        self._base_url = s.TAP_BASE_URL.rstrip("/")
        self._secret_key = s.TAP_SECRET_KEY
        self._public_key = s.TAP_PUBLIC_KEY
        self._sandbox = s.TAP_SANDBOX
        self._callback_base = s.PAYMENT_CALLBACK_BASE_URL

    @property
    def provider_name(self) -> str:
        return "tap"

    @property
    def is_sandbox(self) -> bool:
        return self._sandbox

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._secret_key}",
            "Content-Type": "application/json",
        }

    async def initiate_payment(
        self, request: GatewayPaymentRequest
    ) -> GatewayPaymentResponse:
        """Create a Tap Charge and return the redirect URL."""
        if not self._secret_key:
            return GatewayPaymentResponse(
                success=False,
                gateway_transaction_id="",
                checkout_url=None,
                checkout_id=None,
                status=GatewayPaymentStatus.FAILED,
                error_code="CONFIG_ERROR",
                error_message="Tap secret key not configured",
                provider=self.provider_name,
            )

        body = {
            "amount": float(request.amount),
            "currency": request.currency,
            "threeDSecure": True,
            "save_card": False,
            "description": request.description[:255],
            "metadata": {"reference": request.reference_number, "payment_id": str(request.payment_id)},
            "reference": {"transaction": request.reference_number, "order": request.reference_number},
            "receipt": {"email": True, "sms": False},
            "customer": {
                "first_name": request.customer_name.split()[0] if request.customer_name else "Customer",
                "last_name": " ".join(request.customer_name.split()[1:]) or ".",
                "email": request.customer_email,
                "phone": {"country_code": "974", "number": request.customer_phone.lstrip("+974").lstrip("974")},
            },
            "merchant": {"id": ""},
            "source": {"id": "src_all"},
            "redirect": {"url": request.return_url},
            "post": {"url": request.webhook_url},
        }

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    f"{self._base_url}/charges",
                    json=body,
                    headers=self._headers(),
                )
                data = resp.json()
        except httpx.TimeoutException:
            return GatewayPaymentResponse(
                success=False,
                gateway_transaction_id="",
                checkout_url=None,
                checkout_id=None,
                status=GatewayPaymentStatus.FAILED,
                error_code="TIMEOUT",
                error_message="Tap request timed out",
                provider=self.provider_name,
            )
        except Exception as e:
            logger.exception("Tap initiate_payment error: %s", e)
            return GatewayPaymentResponse(
                success=False,
                gateway_transaction_id="",
                checkout_url=None,
                checkout_id=None,
                status=GatewayPaymentStatus.FAILED,
                error_code="GATEWAY_ERROR",
                error_message=str(e),
                provider=self.provider_name,
            )

        if resp.status_code not in (200, 201):
            errors = data.get("errors", [{}])
            return GatewayPaymentResponse(
                success=False,
                gateway_transaction_id="",
                checkout_url=None,
                checkout_id=None,
                status=GatewayPaymentStatus.FAILED,
                error_code=str(resp.status_code),
                error_message=errors[0].get("description", "Tap API error") if errors else "Tap API error",
                provider=self.provider_name,
                raw_response=data,
            )

        charge_id = data.get("id", "")
        tap_status = data.get("status", "INITIATED")
        redirect_url = data.get("transaction", {}).get("url", "")

        return GatewayPaymentResponse(
            success=True,
            gateway_transaction_id=charge_id,
            checkout_url=redirect_url or None,
            checkout_id=charge_id,
            status=_TAP_STATUS_MAP.get(tap_status, GatewayPaymentStatus.PENDING),
            provider=self.provider_name,
            raw_response=data,
        )

    async def verify_payment(
        self, gateway_transaction_id: str
    ) -> GatewayPaymentResponse:
        """Retrieve a Tap charge to verify payment status."""
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.get(
                    f"{self._base_url}/charges/{gateway_transaction_id}",
                    headers=self._headers(),
                )
                data = resp.json()
        except Exception as e:
            logger.exception("Tap verify_payment error: %s", e)
            return GatewayPaymentResponse(
                success=False,
                gateway_transaction_id=gateway_transaction_id,
                checkout_url=None,
                checkout_id=None,
                status=GatewayPaymentStatus.FAILED,
                error_code="GATEWAY_ERROR",
                error_message=str(e),
                provider=self.provider_name,
            )

        tap_status = data.get("status", "FAILED")
        status = _TAP_STATUS_MAP.get(tap_status, GatewayPaymentStatus.FAILED)

        return GatewayPaymentResponse(
            success=status == GatewayPaymentStatus.COMPLETED,
            gateway_transaction_id=gateway_transaction_id,
            checkout_url=None,
            checkout_id=None,
            status=status,
            provider=self.provider_name,
            raw_response=data,
        )

    async def process_webhook(
        self, payload: dict[str, Any], headers: dict[str, str]
    ) -> WebhookPayload:
        """
        Parse Tap webhook event.
        Tap sends a POST request with JSON body.
        Signature is in the hashstring header.
        """
        # Verify webhook signature if secret key is available.
        # SECURITY: fail closed — a missing/invalid signature must NEVER be
        # treated as valid, or anyone who knows the webhook URL could forge
        # a "payment captured" notification.
        sig_valid = False
        if self._secret_key:
            received_sig = headers.get("hashstring", "")
            if received_sig:
                computed = hmac.new(
                    self._secret_key.encode(),
                    json.dumps(payload, separators=(",", ":")).encode(),
                    hashlib.sha256,
                ).hexdigest()
                sig_valid = hmac.compare_digest(computed, received_sig)
            else:
                logger.warning(
                    "[SECURITY][Tap] Webhook missing hashstring header — rejecting"
                )
                sig_valid = False

        tap_status = payload.get("status", "FAILED")
        status = _TAP_STATUS_MAP.get(tap_status, GatewayPaymentStatus.FAILED)
        reference = payload.get("reference", {}).get("transaction", "")
        amount = Decimal(str(payload.get("amount", 0)))

        return WebhookPayload(
            provider=self.provider_name,
            gateway_transaction_id=payload.get("id", ""),
            reference_number=reference,
            status=status,
            amount=amount,
            currency=payload.get("currency", "QAR"),
            timestamp=self._utcnow(),
            signature_valid=sig_valid,
            raw_data=payload,
        )

    async def refund_payment(
        self,
        gateway_transaction_id: str,
        amount: Decimal,
        reason: str = "",
    ) -> GatewayPaymentResponse:
        """Create a refund for a Tap charge."""
        body = {
            "charge_id": gateway_transaction_id,
            "amount": float(amount),
            "currency": "QAR",
            "description": reason or "Refund",
            "reason": "CUSTOMER_REQUEST",
        }

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    f"{self._base_url}/refunds",
                    json=body,
                    headers=self._headers(),
                )
                data = resp.json()
        except Exception as e:
            logger.exception("Tap refund error: %s", e)
            return GatewayPaymentResponse(
                success=False,
                gateway_transaction_id=gateway_transaction_id,
                checkout_url=None,
                checkout_id=None,
                status=GatewayPaymentStatus.FAILED,
                error_code="GATEWAY_ERROR",
                error_message=str(e),
                provider=self.provider_name,
            )

        status_str = data.get("status", "FAILED")
        success = status_str in ("REFUNDED", "CAPTURED")

        return GatewayPaymentResponse(
            success=success,
            gateway_transaction_id=data.get("id", gateway_transaction_id),
            checkout_url=None,
            checkout_id=None,
            status=GatewayPaymentStatus.REFUNDED if success else GatewayPaymentStatus.FAILED,
            error_code=None if success else status_str,
            provider=self.provider_name,
            raw_response=data,
        )
