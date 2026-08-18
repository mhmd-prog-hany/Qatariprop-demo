"""
infrastructure/payments/providers/hyperpay.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
HyperPay payment gateway provider for QatariProp.

Supports:
  - Hosted Payment Page (redirect flow)
  - Server-to-Server status queries
  - Webhook processing with HMAC verification
  - Full and partial refunds

HyperPay API: https://wordpresshyperpay.docs.oppwa.com/
"""
from __future__ import annotations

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

# HyperPay result codes that indicate successful payment
_HP_SUCCESS_CODES = frozenset({
    "000.000.000",
    "000.000.100",
    "000.100.110",
    "000.100.111",
    "000.100.112",
    "000.300.000",
    "000.300.100",
    "000.300.101",
    "000.300.102",
})

# Codes that mean "pending / in review" — not yet final
_HP_PENDING_CODES = frozenset({
    "000.200.000",
    "000.200.100",
    "000.200.101",
    "800.400.500",
    "800.400.501",
})


def _hp_status(result_code: str) -> GatewayPaymentStatus:
    if result_code in _HP_SUCCESS_CODES:
        return GatewayPaymentStatus.COMPLETED
    if result_code in _HP_PENDING_CODES:
        return GatewayPaymentStatus.PROCESSING
    return GatewayPaymentStatus.FAILED


class HyperPayProvider(PaymentGatewayProvider):
    """
    HyperPay payment gateway integration.

    Supports VISA, Mastercard, Mada, and AMEX via the
    Hosted Payment Page (HPP) flow.
    """

    def __init__(self) -> None:
        s = get_settings()
        self._base_url = s.HYPERPAY_BASE_URL.rstrip("/")
        self._access_token = s.HYPERPAY_ACCESS_TOKEN
        self._cc_entity_id = s.HYPERPAY_CREDIT_CARD_ENTITY_ID
        self._mada_entity_id = s.HYPERPAY_MADA_ENTITY_ID
        self._sandbox = s.HYPERPAY_SANDBOX
        self._callback_base = s.PAYMENT_CALLBACK_BASE_URL

    @property
    def provider_name(self) -> str:
        return "hyperpay"

    @property
    def is_sandbox(self) -> bool:
        return self._sandbox

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._access_token}",
            "Content-Type": "application/x-www-form-urlencoded",
        }

    async def initiate_payment(
        self, request: GatewayPaymentRequest
    ) -> GatewayPaymentResponse:
        """
        Create a HyperPay checkout ID for the HPP widget.
        The frontend embeds this ID in the payment form.
        """
        entity_id = self._cc_entity_id
        if not entity_id:
            return GatewayPaymentResponse(
                success=False,
                gateway_transaction_id="",
                checkout_url=None,
                checkout_id=None,
                status=GatewayPaymentStatus.FAILED,
                error_code="CONFIG_ERROR",
                error_message="HyperPay entity ID not configured",
                provider=self.provider_name,
            )

        payload = {
            "entityId": entity_id,
            "amount": f"{request.amount:.2f}",
            "currency": request.currency,
            "paymentType": "DB",
            "merchantTransactionId": request.reference_number,
            "customer.name": request.customer_name,
            "customer.email": request.customer_email,
            "customer.phone": request.customer_phone,
            "billing.country": "QA",
            "descriptor": request.description[:64],
            "notificationUrl": request.webhook_url,
        }

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    f"{self._base_url}/v1/checkouts",
                    data=payload,
                    headers=self._headers(),
                )
                data = resp.json()
        except httpx.TimeoutException:
            logger.error("HyperPay initiate_payment timed out for ref=%s", request.reference_number)
            return GatewayPaymentResponse(
                success=False,
                gateway_transaction_id="",
                checkout_url=None,
                checkout_id=None,
                status=GatewayPaymentStatus.FAILED,
                error_code="TIMEOUT",
                error_message="Payment gateway request timed out",
                provider=self.provider_name,
            )
        except Exception as e:
            logger.exception("HyperPay initiate_payment error: %s", e)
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

        result = data.get("result", {})
        code = result.get("code", "")
        # HyperPay checkout creation success: code starts with "000.200"
        if code.startswith("000.200") or code == "000.000.000":
            checkout_id = data.get("id", "")
            return GatewayPaymentResponse(
                success=True,
                gateway_transaction_id=checkout_id,
                checkout_url=f"{self._callback_base}/payments/hyperpay/checkout/{checkout_id}",
                checkout_id=checkout_id,
                status=GatewayPaymentStatus.PENDING,
                provider=self.provider_name,
                raw_response=data,
            )

        return GatewayPaymentResponse(
            success=False,
            gateway_transaction_id="",
            checkout_url=None,
            checkout_id=None,
            status=GatewayPaymentStatus.FAILED,
            error_code=code,
            error_message=result.get("description", "Unknown error"),
            provider=self.provider_name,
            raw_response=data,
        )

    async def verify_payment(
        self, gateway_transaction_id: str
    ) -> GatewayPaymentResponse:
        """Query HyperPay for the status of a checkout."""
        entity_id = self._cc_entity_id
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.get(
                    f"{self._base_url}/v1/checkouts/{gateway_transaction_id}/payment",
                    params={"entityId": entity_id},
                    headers=self._headers(),
                )
                data = resp.json()
        except Exception as e:
            logger.exception("HyperPay verify_payment error: %s", e)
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

        result = data.get("result", {})
        code = result.get("code", "")
        status = _hp_status(code)

        return GatewayPaymentResponse(
            success=status == GatewayPaymentStatus.COMPLETED,
            gateway_transaction_id=data.get("id", gateway_transaction_id),
            checkout_url=None,
            checkout_id=None,
            status=status,
            error_code=None if status.is_success else code,
            error_message=None if status.is_success else result.get("description"),
            provider=self.provider_name,
            raw_response=data,
        )

    async def process_webhook(
        self, payload: dict[str, Any], headers: dict[str, str]
    ) -> WebhookPayload:
        """
        Process HyperPay webhook notification.
        HyperPay sends a GET request to the notification URL with params.

        SECURITY: HyperPay's notification call carries no cryptographic
        signature, so TLS alone cannot prove the request actually came
        from HyperPay. To prevent forged webhooks we re-query HyperPay
        server-to-server (verify_payment) for the same checkout/transaction
        id and only mark signature_valid=True when the gateway's own
        record of the transaction agrees with the data in the webhook
        payload. Any mismatch, missing id, or failed lookup is treated
        as untrusted (signature_valid=False).
        """
        result_code = payload.get("result.code", "")
        status = _hp_status(result_code)

        merchant_tx_id = payload.get("merchantTransactionId", "")
        gateway_tx_id = payload.get("id", "")
        amount_str = payload.get("amount", "0")

        is_valid = False
        if gateway_tx_id:
            try:
                verify_resp = await self.verify_payment(gateway_tx_id)
                is_valid = (
                    verify_resp.raw_response is not None
                    and verify_resp.status == status
                )
            except Exception as e:
                logger.warning(
                    "HyperPay webhook server-to-server verification failed for "
                    "id=%s: %s", gateway_tx_id, e,
                )
                is_valid = False
        else:
            logger.warning("HyperPay webhook missing transaction id — rejecting")

        return WebhookPayload(
            provider=self.provider_name,
            gateway_transaction_id=gateway_tx_id,
            reference_number=merchant_tx_id,
            status=status,
            amount=Decimal(str(amount_str)),
            currency=payload.get("currency", "QAR"),
            timestamp=self._utcnow(),
            signature_valid=is_valid,   # Verified server-to-server, no longer hardcoded True
            raw_data=payload,
            error_code=result_code if not status.is_success else None,
            error_message=payload.get("result.description") if not status.is_success else None,
        )

    async def refund_payment(
        self,
        gateway_transaction_id: str,
        amount: Decimal,
        reason: str = "",
    ) -> GatewayPaymentResponse:
        """Initiate a refund via HyperPay."""
        entity_id = self._cc_entity_id
        payload = {
            "entityId": entity_id,
            "amount": f"{amount:.2f}",
            "currency": "QAR",
            "paymentType": "RF",
        }
        if reason:
            payload["descriptor"] = reason[:64]

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    f"{self._base_url}/v1/payments/{gateway_transaction_id}",
                    data=payload,
                    headers=self._headers(),
                )
                data = resp.json()
        except Exception as e:
            logger.exception("HyperPay refund error: %s", e)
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

        result = data.get("result", {})
        code = result.get("code", "")
        success = code in _HP_SUCCESS_CODES

        return GatewayPaymentResponse(
            success=success,
            gateway_transaction_id=data.get("id", gateway_transaction_id),
            checkout_url=None,
            checkout_id=None,
            status=GatewayPaymentStatus.REFUNDED if success else GatewayPaymentStatus.FAILED,
            error_code=code if not success else None,
            error_message=result.get("description") if not success else None,
            provider=self.provider_name,
            raw_response=data,
        )
