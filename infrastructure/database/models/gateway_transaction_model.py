"""
infrastructure/database/models/gateway_transaction_model.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
ORM model for payment gateway transactions.

Tracks every interaction with external payment gateways for
audit trail, retry management, and reconciliation.

نموذج قاعدة البيانات لمعاملات بوابة الدفع.
"""
from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from infrastructure.database.base import Base


class GatewayTransactionORM(Base):
    """
    Records every payment gateway transaction attempt.

    One payment may have multiple gateway transactions (retries,
    refunds, partial payments).
    """
    __tablename__ = "gateway_transactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Link to internal payment record
    payment_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("payments.id"), nullable=False, index=True
    )
    reference_number: Mapped[str] = mapped_column(
        String(100), nullable=False, index=True
    )

    # Gateway details
    provider: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    gateway_transaction_id: Mapped[str] = mapped_column(
        String(200), default="", index=True
    )
    checkout_id: Mapped[str] = mapped_column(String(200), default="")
    checkout_url: Mapped[str] = mapped_column(String(1000), default="")

    # Financial
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(5), default="QAR")

    # Status lifecycle
    status: Mapped[str] = mapped_column(String(30), default="pending", index=True)
    is_sandbox: Mapped[bool] = mapped_column(Boolean, default=True)

    # Error tracking
    error_code: Mapped[str] = mapped_column(String(100), default="")
    error_message: Mapped[str] = mapped_column(Text, default="")
    retry_count: Mapped[int] = mapped_column(Integer, default=0)

    # Raw data for debugging and reconciliation
    raw_request: Mapped[str] = mapped_column(Text, default="")
    raw_response: Mapped[str] = mapped_column(Text, default="")

    # Webhook tracking
    webhook_received_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    webhook_signature_valid: Mapped[bool] = mapped_column(Boolean, default=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC).replace(tzinfo=None),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None),
    )

    def __repr__(self) -> str:
        return (
            f"<GatewayTransaction id={self.id} provider={self.provider!r} "
            f"ref={self.reference_number!r} status={self.status!r}>"
        )
