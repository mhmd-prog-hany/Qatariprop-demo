"""
infrastructure/payments/gateway_service.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Unified payment gateway service for QatariProp.

Orchestrates all payment gateway providers (HyperPay, Tap, QPay),
manages gateway transactions, handles retries, and synchronizes
payment status back to the database.

خدمة بوابة الدفع الموحدة — تنسيق جميع مزودي بوابات الدفع.
"""
from __future__ import annotations

import logging
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from infrastructure.config.settings import get_settings
from infrastructure.database.models.gateway_transaction_model import GatewayTransactionORM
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

logger = logging.getLogger(__name__)


class PaymentGatewayService:
    """
    Unified payment gateway service.

    Responsibilities:
    - Route payment requests to the correct provider
    - Log all gateway transactions for audit trail
    - Synchronize payment status back to the payments table
    - Handle webhook events from all providers
    - Manage provider failover readiness

    خدمة بوابة الدفع الموحدة.
    """

    _providers: dict[str, PaymentGatewayProvider] = {}

    def __init__(self, session: Session) -> None:
        self._session = session
        self._settings = get_settings()
        self._init_providers()

    def _init_providers(self) -> None:
        """Lazily initialise all configured providers."""
        if not self._providers:
            PaymentGatewayService._providers = {
                "hyperpay": HyperPayProvider(),
                "tap": TapProvider(),
                "qpay": QPayProvider(),
            }

    def get_provider(self, name: str | None = None) -> PaymentGatewayProvider:
        """
        Return a provider by name, or the system default.

        إعادة مزود بالاسم أو المزود الافتراضي للنظام.
        """
        provider_name = name or self._settings.PAYMENT_GATEWAY_DEFAULT
        provider = self._providers.get(provider_name)
        if not provider:
            raise ValueError(f"Unknown payment gateway provider: {provider_name!r}")
        return provider

    def available_providers(self) -> list[str]:
        """Return list of all registered provider names."""
        return list(self._providers.keys())

    async def initiate_payment(
        self,
        payment_id: int,
        reference_number: str,
        amount: Decimal,
        currency: str,
        description: str,
        customer_name: str,
        customer_email: str,
        customer_phone: str,
        return_url: str,
        provider_name: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> GatewayPaymentResponse:
        """
        Start a payment session through the chosen gateway.

        Logs the transaction to gateway_transactions table before
        the API call (idempotency) and updates it after.

        بدء جلسة دفع عبر البوابة المختارة مع تسجيل المعاملة.
        """
        provider = self.get_provider(provider_name)
        settings = self._settings
        webhook_url = f"{settings.PAYMENT_CALLBACK_BASE_URL}/payments/webhook/{provider.provider_name}"
        callback_return_url = return_url or f"{settings.PAYMENT_CALLBACK_BASE_URL}/payments/{payment_id}/status"

        # Record pending transaction before calling gateway
        txn = GatewayTransactionORM(
            payment_id=payment_id,
            reference_number=reference_number,
            provider=provider.provider_name,
            gateway_transaction_id="",
            status="pending",
            amount=amount,
            currency=currency,
            is_sandbox=provider.is_sandbox,
            raw_request=str({"amount": float(amount), "ref": reference_number}),
            raw_response="",
        )
        self._session.add(txn)
        self._session.flush()

        request = GatewayPaymentRequest(
            amount=amount,
            currency=currency,
            payment_id=payment_id,
            reference_number=reference_number,
            description=description,
            customer_name=customer_name,
            customer_email=customer_email,
            customer_phone=customer_phone,
            return_url=callback_return_url,
            webhook_url=webhook_url,
            metadata=metadata or {},
        )

        response = await provider.initiate_payment(request)

        # Update transaction record
        txn.gateway_transaction_id = response.gateway_transaction_id or ""
        txn.status = response.status.value
        txn.checkout_url = response.checkout_url or ""
        txn.raw_response = str(response.raw_response)
        if not response.success:
            txn.error_code = response.error_code or ""
            txn.error_message = response.error_message or ""
        self._session.flush()

        logger.info(
            "Gateway payment initiated: payment_id=%s provider=%s ref=%s success=%s",
            payment_id, provider.provider_name, reference_number, response.success,
        )
        return response

    async def verify_payment(
        self,
        payment_id: int,
        gateway_transaction_id: str,
        provider_name: str,
    ) -> GatewayPaymentResponse:
        """
        Query the gateway for current payment status and update records.

        الاستعلام عن حالة الدفع الحالية وتحديث السجلات.
        """
        provider = self.get_provider(provider_name)
        response = await provider.verify_payment(gateway_transaction_id)

        # Update gateway transaction
        from sqlalchemy import select
        stmt = select(GatewayTransactionORM).where(
            GatewayTransactionORM.gateway_transaction_id == gateway_transaction_id,
            GatewayTransactionORM.payment_id == payment_id,
        )
        txn = self._session.execute(stmt).scalar_one_or_none()
        if txn:
            txn.status = response.status.value
            txn.raw_response = str(response.raw_response)
            self._session.flush()

        return response

    async def process_webhook(
        self,
        provider_name: str,
        payload: dict[str, Any],
        headers: dict[str, str],
    ) -> WebhookPayload:
        """
        Process incoming webhook from a payment gateway.
        Updates both gateway_transactions and payments tables.

        معالجة إشعار webhook الوارد من بوابة الدفع.
        """
        provider = self.get_provider(provider_name)
        webhook = await provider.process_webhook(payload, headers)

        if not webhook.signature_valid:
            logger.warning(
                "Invalid webhook signature from provider=%s ref=%s",
                provider_name, webhook.reference_number,
            )

        # Update gateway transaction status
        from sqlalchemy import select
        from infrastructure.database.models.payment_model import PaymentORM
        from domain.models.enums import PaymentStatus, PaymentMethod

        if webhook.reference_number:
            stmt = select(GatewayTransactionORM).where(
                GatewayTransactionORM.reference_number == webhook.reference_number,
            )
            txn = self._session.execute(stmt).scalar_one_or_none()
            if txn:
                txn.status = webhook.status.value
                txn.gateway_transaction_id = webhook.gateway_transaction_id or txn.gateway_transaction_id
                self._session.flush()

            # Synchronise the Payment record
            if webhook.status == GatewayPaymentStatus.COMPLETED:
                pay_stmt = select(PaymentORM).where(
                    PaymentORM.reference_number == webhook.reference_number,
                )
                payment_orm = self._session.execute(pay_stmt).scalar_one_or_none()
                if payment_orm and payment_orm.status != "paid":
                    from datetime import date
                    payment_orm.status = PaymentStatus.PAID.value
                    payment_orm.amount_paid_amount = webhook.amount
                    payment_orm.payment_date = date.today()
                    payment_orm.payment_method = PaymentMethod.ONLINE.value
                    payment_orm.transaction_reference = webhook.gateway_transaction_id
                    self._session.flush()
                    logger.info(
                        "Payment marked PAID via webhook: ref=%s amount=%s",
                        webhook.reference_number, webhook.amount,
                    )

        return webhook

    async def refund_payment(
        self,
        payment_id: int,
        gateway_transaction_id: str,
        provider_name: str,
        amount: Decimal,
        reason: str = "",
    ) -> GatewayPaymentResponse:
        """Initiate a refund through the appropriate gateway."""
        provider = self.get_provider(provider_name)
        response = await provider.refund_payment(gateway_transaction_id, amount, reason)

        if response.success:
            # Update payment status to REFUNDED
            from sqlalchemy import select
            from infrastructure.database.models.payment_model import PaymentORM
            pay_stmt = select(PaymentORM).where(PaymentORM.id == payment_id)
            payment_orm = self._session.execute(pay_stmt).scalar_one_or_none()
            if payment_orm:
                payment_orm.status = "refunded"
                self._session.flush()

        logger.info(
            "Refund %s: payment_id=%s provider=%s amount=%s",
            "SUCCESS" if response.success else "FAILED",
            payment_id, provider_name, amount,
        )
        return response

    def get_transaction_by_reference(
        self, reference_number: str
    ) -> GatewayTransactionORM | None:
        """Look up a gateway transaction by our internal reference."""
        from sqlalchemy import select
        stmt = select(GatewayTransactionORM).where(
            GatewayTransactionORM.reference_number == reference_number,
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_transactions_for_payment(
        self, payment_id: int
    ) -> list[GatewayTransactionORM]:
        """Get all gateway transactions for a payment record."""
        from sqlalchemy import select
        stmt = (
            select(GatewayTransactionORM)
            .where(GatewayTransactionORM.payment_id == payment_id)
            .order_by(GatewayTransactionORM.created_at.desc())
        )
        return list(self._session.execute(stmt).scalars().all())
