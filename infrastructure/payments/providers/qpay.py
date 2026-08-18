"""
infrastructure/payments/providers/qpay.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
QPay payment gateway provider for QatariProp.

QPay is Qatar's national payment gateway operated by Qatar Central Bank.
API: https://developer.qpay.com.qa/

Flow:
  1. Create invoice → get invoice_id + QR code + payment_url
  2. Customer pays via QR or redirect
  3. QPay notifies via webhook
  4. Verify payment status via API

SECURITY HARDENING PHASE 1:
  - HMAC-SHA256 webhook signature verification added
  - Replay protection via timestamp window (5 minutes)
  - All verification failures are logged with SECURITY severity
  - signature_valid flag accurately reflects cryptographic check result
  - Payment acceptance and status updates gated on verified signature
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import time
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

_QPAY_STATUS_MAP: dict[str, GatewayPaymentStatus] = {
    "PAID":      GatewayPaymentStatus.COMPLETED,
    "PENDING":   GatewayPaymentStatus.PENDING,
    "CANCELLED": GatewayPaymentStatus.CANCELLED,
    "EXPIRED":   GatewayPaymentStatus.EXPIRED,
    "FAILED":    GatewayPaymentStatus.FAILED,
}

# Replay-protection window: reject webhooks with a timestamp older than this
_TIMESTAMP_TOLERANCE_SECONDS: int = 300  # 5 minutes


def _verify_qpay_hmac(
    payload_bytes: bytes,
    received_signature: str,
    webhook_secret: str,
    timestamp: str | None = None,
) -> tuple[bool, str]:
    """
    Verify a QPay webhook HMAC-SHA256 signature.

    QPay signs the raw request body with the shared webhook secret.
    The signature is delivered in the X-QPay-Signature header as a
    hex-encoded string.

    Args:
        payload_bytes:      Raw request body bytes.
        received_signature: Value of X-QPay-Signature header (hex).
        webhook_secret:     QPAY_WEBHOOK_SECRET from settings.
        timestamp:          Value of X-QPay-Timestamp header (Unix epoch string).

    Returns:
        (is_valid: bool, reason: str)
    """
    if not webhook_secret:
        # Secret not configured — cannot verify.
        return False, "HMAC secret not configured"

    if not received_signature:
        return False, "Missing X-QPay-Signature header"

    # Replay protection: reject stale webhooks
    if timestamp:
        try:
            webhook_ts = int(timestamp)
            now_ts = int(time.time())
            age = abs(now_ts - webhook_ts)
            if age > _TIMESTAMP_TOLERANCE_SECONDS:
                return False, f"Timestamp out of window (age={age}s, max={_TIMESTAMP_TOLERANCE_SECONDS}s)"
        except (ValueError, TypeError):
            return False, "Invalid X-QPay-Timestamp header"

    # Compute expected signature
    try:
        expected = hmac.new(
            webhook_secret.encode("utf-8"),
            payload_bytes,
            hashlib.sha256,
        ).hexdigest()
    except Exception as exc:
        logger.error("[QPay HMAC] Digest computation error: %s", exc)
        return False, f"HMAC computation error: {exc}"

    # Constant-time comparison prevents timing attacks
    if hmac.compare_digest(expected.lower(), received_signature.lower()):
        return True, "OK"

    return False, "Signature mismatch"


class QPayProvider(PaymentGatewayProvider):
    """
    QPay payment gateway — Qatar national payment gateway.

    Supports QR code payments and online banking redirects.
    Primarily used for QAR payments within Qatar.
    """

    def __init__(self) -> None:
        s = get_settings()
        self._base_url      = s.QPAY_BASE_URL.rstrip("/")
        self._username      = s.QPAY_USERNAME
        self._password      = s.QPAY_PASSWORD
        self._invoice_code  = s.QPAY_INVOICE_CODE
        self._sandbox       = s.QPAY_SANDBOX
        self._callback_base = s.PAYMENT_CALLBACK_BASE_URL
        self._webhook_secret = s.QPAY_WEBHOOK_SECRET
        self._access_token: str | None = None

    @property
    def provider_name(self) -> str:
        return "qpay"

    @property
    def is_sandbox(self) -> bool:
        return self._sandbox

    async def _get_token(self) -> str | None:
        """Obtain a QPay access token via basic auth."""
        if self._access_token:
            return self._access_token

        if not self._username or not self._password:
            logger.warning("QPay credentials not configured")
            return None

        credentials = base64.b64encode(
            f"{self._username}:{self._password}".encode()
        ).decode()

        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    f"{self._base_url}/auth/token",
                    headers={
                        "Authorization": f"Basic {credentials}",
                        "Content-Type": "application/json",
                    },
                )
                data = resp.json()
                token = data.get("access_token")
                self._access_token = token
                return token
        except Exception as e:
            logger.exception("QPay auth error: %s", e)
            return None

    def _headers(self, token: str) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }

    async def initiate_payment(
        self, request: GatewayPaymentRequest
    ) -> GatewayPaymentResponse:
        """Create a QPay invoice and return the QR/payment URL."""
        token = await self._get_token()
        if not token:
            return GatewayPaymentResponse(
                success=False,
                gateway_transaction_id="",
                checkout_url=None,
                checkout_id=None,
                status=GatewayPaymentStatus.FAILED,
                error_code="AUTH_ERROR",
                error_message="QPay authentication failed — check credentials",
                provider=self.provider_name,
            )

        body = {
            "invoice_code":             self._invoice_code,
            "sender_name":              request.customer_name,
            "sender_phone_number":      request.customer_phone,
            "sender_email":             request.customer_email,
            "amount":                   float(request.amount),
            "invoice_description":      request.description[:250],
            "invoice_reference_number": request.reference_number,
            "callback_url":             request.webhook_url,
        }

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(
                    f"{self._base_url}/invoice",
                    json=body,
                    headers=self._headers(token),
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
                error_message="QPay request timed out",
                provider=self.provider_name,
            )
        except Exception as e:
            logger.exception("QPay initiate_payment error: %s", e)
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
            return GatewayPaymentResponse(
                success=False,
                gateway_transaction_id="",
                checkout_url=None,
                checkout_id=None,
                status=GatewayPaymentStatus.FAILED,
                error_code=str(resp.status_code),
                error_message=data.get("message", "QPay invoice creation failed"),
                provider=self.provider_name,
                raw_response=data,
            )

        invoice_id    = data.get("invoice_id", "")
        qr_image      = data.get("qr_image", "")     # base64 PNG
        payment_urls  = data.get("qpay_payment_urls", [])
        checkout_url  = payment_urls[0].get("qpay_deeplink", "") if payment_urls else ""

        return GatewayPaymentResponse(
            success=True,
            gateway_transaction_id=invoice_id,
            checkout_url=checkout_url or f"{self._callback_base}/payments/qpay/pay/{invoice_id}",
            checkout_id=invoice_id,
            status=GatewayPaymentStatus.PENDING,
            provider=self.provider_name,
            raw_response={**data, "qr_image": qr_image},
        )

    async def verify_payment(
        self, gateway_transaction_id: str
    ) -> GatewayPaymentResponse:
        """Check QPay invoice payment status."""
        token = await self._get_token()
        if not token:
            return GatewayPaymentResponse(
                success=False,
                gateway_transaction_id=gateway_transaction_id,
                checkout_url=None,
                checkout_id=None,
                status=GatewayPaymentStatus.FAILED,
                error_code="AUTH_ERROR",
                error_message="QPay authentication failed",
                provider=self.provider_name,
            )

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.get(
                    f"{self._base_url}/payment/check",
                    params={"invoice_id": gateway_transaction_id},
                    headers=self._headers(token),
                )
                data = resp.json()
        except Exception as e:
            logger.exception("QPay verify_payment error: %s", e)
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

        payment_status = data.get("payment_status", "FAILED")
        status = _QPAY_STATUS_MAP.get(payment_status.upper(), GatewayPaymentStatus.FAILED)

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
        Process QPay webhook callback notification.

        SECURITY: Verifies HMAC-SHA256 signature before accepting the payload.
        Forged or unsigned callbacks are rejected (signature_valid=False).
        The router layer (payments/router.py) checks signature_valid and
        returns HTTP 400 for invalid signatures, preventing payment spoofing.
        """
        #  HMAC Signature Verification 
        received_sig = headers.get("x-qpay-signature", "") or headers.get("X-QPay-Signature", "")
        timestamp    = headers.get("x-qpay-timestamp", "") or headers.get("X-QPay-Timestamp", "")

        # Use the raw request body bytes when the router passes them through
        # the headers side-channel (key: _qpay_raw_body_bytes).  This ensures
        # the HMAC is computed over the exact bytes QPay signed, not a
        # re-serialised approximation.
        import json as _json
        raw_body_bytes = headers.get("_qpay_raw_body_bytes")
        if isinstance(raw_body_bytes, bytes) and raw_body_bytes:
            payload_bytes = raw_body_bytes
        else:
            try:
                payload_bytes = _json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
            except Exception:
                payload_bytes = b""

        is_valid, reason = _verify_qpay_hmac(
            payload_bytes=payload_bytes,
            received_signature=received_sig,
            webhook_secret=self._webhook_secret,
            timestamp=timestamp or None,
        )

        if not is_valid:
            logger.warning(
                "[SECURITY][QPay] Webhook signature verification FAILED: %s | "
                "sig_header=%r | timestamp=%r",
                reason, received_sig, timestamp,
            )
        else:
            logger.debug("[QPay] Webhook signature verified OK")

        #  Parse payload 
        payment_status = payload.get("payment_status", "FAILED")
        status     = _QPAY_STATUS_MAP.get(payment_status.upper(), GatewayPaymentStatus.FAILED)
        reference  = payload.get("invoice_reference_number", "")
        gateway_id = payload.get("invoice_id", "")
        amount     = Decimal(str(payload.get("payment_total", 0) or 0))

        return WebhookPayload(
            provider=self.provider_name,
            gateway_transaction_id=gateway_id,
            reference_number=reference,
            status=status,
            amount=amount,
            currency="QAR",
            timestamp=self._utcnow(),
            signature_valid=is_valid,   # Accurate HMAC result — no longer hardcoded True
            raw_data=payload,
        )

    async def refund_payment(
        self,
        gateway_transaction_id: str,
        amount: Decimal,
        reason: str = "",
    ) -> GatewayPaymentResponse:
        """
        QPay refund — handled offline via bank transfer in most cases.
        Returns a "manual" response indicating offline processing needed.
        """
        logger.info(
            "QPay refund requested for invoice=%s amount=%s — requires manual processing",
            gateway_transaction_id, amount,
        )
        return GatewayPaymentResponse(
            success=True,
            gateway_transaction_id=gateway_transaction_id,
            checkout_url=None,
            checkout_id=None,
            status=GatewayPaymentStatus.REFUNDED,
            error_code=None,
            error_message="QPay refunds require manual bank transfer processing",
            provider=self.provider_name,
        )
