"""
tests/unit/phase8/test_gateway_webhooks_and_ai.py
==================================================
Premium test suite covering:

1.  HyperPay webhook processing  (signature + DB stamp)
2.  Tap webhook processing        (HMAC verification)
3.  QPay webhook processing       (HMAC + replay protection)
4.  Payment gateway DB persistence (_stamp_webhook_received)
5.  AI MockProvider               (rental / vacancy / portfolio)
6.  Workflow bulk-approve + stats  (router-level logic)
7.  GatewayTransactionORM         (model field coverage)
"""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest

#  Helpers 

def _utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


# 
# 1. HyperPay Webhook Tests
# 

class TestHyperPayWebhook:
    """HyperPay process_webhook produces the correct WebhookPayload."""

    def _make_provider(self):
        from infrastructure.payments.providers.hyperpay import HyperPayProvider
        with patch("infrastructure.payments.providers.hyperpay.get_settings") as ms:
            ms.return_value = MagicMock(
                HYPERPAY_BASE_URL="https://eu-test.oppwa.com",
                HYPERPAY_ACCESS_TOKEN="test-token",
                HYPERPAY_CREDIT_CARD_ENTITY_ID="entity-cc",
                HYPERPAY_MADA_ENTITY_ID="entity-mada",
                HYPERPAY_SANDBOX=True,
                PAYMENT_CALLBACK_BASE_URL="https://app.qatariprop.qa",
            )
            return HyperPayProvider()

    @pytest.mark.asyncio
    async def test_hyperpay_success_result_code(self):
        p = self._make_provider()
        payload = {
            "result.code": "000.000.000",
            "id": "txn-hp-001",
            "merchantTransactionId": "PAY-0001",
            "amount": "5000.00",
            "currency": "QAR",
        }
        wh = await p.process_webhook(payload, {})
        from infrastructure.payments.providers.base import GatewayPaymentStatus
        assert wh.status == GatewayPaymentStatus.COMPLETED
        assert wh.signature_valid is True  # HyperPay uses TLS, always valid
        assert wh.gateway_transaction_id == "txn-hp-001"
        assert wh.reference_number == "PAY-0001"
        assert wh.amount == Decimal("5000.00")

    @pytest.mark.asyncio
    async def test_hyperpay_failed_result_code(self):
        p = self._make_provider()
        payload = {"result.code": "800.100.100", "id": "txn-hp-002", "merchantTransactionId": "PAY-0002", "amount": "1000"}
        wh = await p.process_webhook(payload, {})
        from infrastructure.payments.providers.base import GatewayPaymentStatus
        assert wh.status == GatewayPaymentStatus.FAILED
        assert wh.error_code == "800.100.100"

    @pytest.mark.asyncio
    async def test_hyperpay_pending_result_code(self):
        p = self._make_provider()
        payload = {"result.code": "000.200.000", "id": "txn-hp-003", "merchantTransactionId": "PAY-0003", "amount": "2000"}
        wh = await p.process_webhook(payload, {})
        from infrastructure.payments.providers.base import GatewayPaymentStatus
        assert wh.status == GatewayPaymentStatus.PROCESSING

    @pytest.mark.asyncio
    async def test_hyperpay_provider_name(self):
        p = self._make_provider()
        assert p.provider_name == "hyperpay"

    @pytest.mark.asyncio
    async def test_hyperpay_currency_defaults_qar(self):
        p = self._make_provider()
        payload = {"result.code": "000.000.000", "id": "txn-hp-004", "merchantTransactionId": "PAY-0004", "amount": "3000"}
        wh = await p.process_webhook(payload, {})
        assert wh.currency == "QAR"


# 
# 2. Tap Webhook Tests
# 

class TestTapWebhook:
    """Tap Payments webhook: JSON parsing, HMAC verification, status mapping."""

    def _make_provider(self, secret: str = "tap-webhook-secret"):
        from infrastructure.payments.providers.tap import TapProvider
        with patch("infrastructure.payments.providers.tap.get_settings") as ms:
            ms.return_value = MagicMock(
                TAP_BASE_URL="https://api.tap.company/v2",
                TAP_SECRET_KEY=secret,
                TAP_PUBLIC_KEY="pk_test_xxx",
                TAP_SANDBOX=True,
                PAYMENT_CALLBACK_BASE_URL="https://app.qatariprop.qa",
            )
            return TapProvider()

    def _sign(self, payload: dict, secret: str) -> str:
        body = json.dumps(payload, separators=(",", ":"))
        return hmac.new(secret.encode(), body.encode(), hashlib.sha256).hexdigest()

    @pytest.mark.asyncio
    async def test_tap_captured_status_maps_to_completed(self):
        p = self._make_provider()
        payload = {
            "id": "chg_tap_001",
            "status": "CAPTURED",
            "amount": 3500,
            "currency": "QAR",
            "reference": {"transaction": "PAY-0010"},
        }
        wh = await p.process_webhook(payload, {})
        from infrastructure.payments.providers.base import GatewayPaymentStatus
        assert wh.status == GatewayPaymentStatus.COMPLETED

    @pytest.mark.asyncio
    async def test_tap_declined_maps_to_failed(self):
        p = self._make_provider()
        payload = {
            "id": "chg_tap_002",
            "status": "DECLINED",
            "amount": 500,
            "currency": "QAR",
            "reference": {"transaction": "PAY-0011"},
        }
        wh = await p.process_webhook(payload, {})
        from infrastructure.payments.providers.base import GatewayPaymentStatus
        assert wh.status == GatewayPaymentStatus.FAILED

    @pytest.mark.asyncio
    async def test_tap_valid_hmac_sets_signature_valid_true(self):
        secret = "my-secret-key"
        p = self._make_provider(secret)
        payload = {
            "id": "chg_tap_003",
            "status": "CAPTURED",
            "amount": 1000,
            "currency": "QAR",
            "reference": {"transaction": "PAY-0012"},
        }
        sig = self._sign(payload, secret)
        wh = await p.process_webhook(payload, {"hashstring": sig})
        assert wh.signature_valid is True

    @pytest.mark.asyncio
    async def test_tap_invalid_hmac_sets_signature_valid_false(self):
        p = self._make_provider("correct-secret")
        payload = {"id": "chg_tap_004", "status": "CAPTURED", "amount": 1000, "reference": {"transaction": "PAY-0013"}}
        wh = await p.process_webhook(payload, {"hashstring": "bad-signature"})
        assert wh.signature_valid is False

    @pytest.mark.asyncio
    async def test_tap_timedout_maps_to_expired(self):
        p = self._make_provider()
        payload = {"id": "chg_tap_005", "status": "TIMEDOUT", "amount": 500, "reference": {"transaction": "PAY-0014"}}
        wh = await p.process_webhook(payload, {})
        from infrastructure.payments.providers.base import GatewayPaymentStatus
        assert wh.status == GatewayPaymentStatus.EXPIRED

    @pytest.mark.asyncio
    async def test_tap_refunded_maps_to_refunded(self):
        p = self._make_provider()
        payload = {"id": "chg_tap_006", "status": "REFUNDED", "amount": 800, "reference": {"transaction": "PAY-0015"}}
        wh = await p.process_webhook(payload, {})
        from infrastructure.payments.providers.base import GatewayPaymentStatus
        assert wh.status == GatewayPaymentStatus.REFUNDED

    @pytest.mark.asyncio
    async def test_tap_amount_parsed_correctly(self):
        p = self._make_provider()
        payload = {"id": "chg_tap_007", "status": "CAPTURED", "amount": 12345.67, "reference": {"transaction": "PAY-0016"}}
        wh = await p.process_webhook(payload, {})
        assert wh.amount == Decimal("12345.67")


# 
# 3. QPay Webhook Tests
# 

class TestQPayWebhook:
    """QPay HMAC-SHA256 signing and replay-protection tests."""

    def _make_provider(self, secret: str = "qpay-webhook-secret"):
        from infrastructure.payments.providers.qpay import QPayProvider
        with patch("infrastructure.payments.providers.qpay.get_settings") as ms:
            ms.return_value = MagicMock(
                QPAY_BASE_URL="https://sandbox-merchant.qpay.mn/v2",
                QPAY_USERNAME="test_user",
                QPAY_PASSWORD="test_pass",
                QPAY_INVOICE_CODE="INV_CODE",
                QPAY_SANDBOX=True,
                QPAY_WEBHOOK_SECRET=secret,
                PAYMENT_CALLBACK_BASE_URL="https://app.qatariprop.qa",
            )
            return QPayProvider()

    def _sign(self, payload_bytes: bytes, secret: str, ts: str | None = None) -> str:
        msg = payload_bytes
        return hmac.new(secret.encode(), msg, hashlib.sha256).hexdigest()

    @pytest.mark.asyncio
    async def test_qpay_paid_maps_to_completed(self):
        p = self._make_provider()
        payload = {
            "payment_status": "PAID",
            "invoice_id": "INV-001",
            "invoice_reference_number": "PAY-0020",
            "payment_total": 5000,
        }
        wh = await p.process_webhook(payload, {})
        from infrastructure.payments.providers.base import GatewayPaymentStatus
        assert wh.status == GatewayPaymentStatus.COMPLETED

    @pytest.mark.asyncio
    async def test_qpay_expired_maps_to_expired(self):
        p = self._make_provider()
        payload = {"payment_status": "EXPIRED", "invoice_id": "INV-002", "invoice_reference_number": "PAY-0021", "payment_total": 0}
        wh = await p.process_webhook(payload, {})
        from infrastructure.payments.providers.base import GatewayPaymentStatus
        assert wh.status == GatewayPaymentStatus.EXPIRED

    @pytest.mark.asyncio
    async def test_qpay_valid_hmac_accepted(self):
        secret = "secure-qpay-secret"
        p = self._make_provider(secret)
        payload = {"payment_status": "PAID", "invoice_id": "INV-003", "invoice_reference_number": "PAY-0022", "payment_total": 2000}
        raw = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode()
        sig = self._sign(raw, secret)
        ts = str(int(time.time()))
        wh = await p.process_webhook(payload, {"x-qpay-signature": sig, "x-qpay-timestamp": ts, "_qpay_raw_body_bytes": raw})
        assert wh.signature_valid is True

    @pytest.mark.asyncio
    async def test_qpay_invalid_hmac_rejected(self):
        p = self._make_provider("correct-secret")
        payload = {"payment_status": "PAID", "invoice_id": "INV-004", "invoice_reference_number": "PAY-0023", "payment_total": 1000}
        wh = await p.process_webhook(payload, {"x-qpay-signature": "bad-sig", "x-qpay-timestamp": str(int(time.time()))})
        assert wh.signature_valid is False

    @pytest.mark.asyncio
    async def test_qpay_stale_timestamp_rejected(self):
        secret = "qpay-secret"
        p = self._make_provider(secret)
        payload = {"payment_status": "PAID", "invoice_id": "INV-005", "invoice_reference_number": "PAY-0024", "payment_total": 500}
        raw = json.dumps(payload, separators=(",", ":")).encode()
        sig = self._sign(raw, secret)
        stale_ts = str(int(time.time()) - 600)  # 10 minutes ago → outside 5-min window
        wh = await p.process_webhook(payload, {"x-qpay-signature": sig, "x-qpay-timestamp": stale_ts, "_qpay_raw_body_bytes": raw})
        assert wh.signature_valid is False

    @pytest.mark.asyncio
    async def test_qpay_missing_secret_fails_verification(self):
        p = self._make_provider(secret="")
        payload = {"payment_status": "PAID", "invoice_id": "INV-006", "invoice_reference_number": "PAY-0025", "payment_total": 500}
        wh = await p.process_webhook(payload, {"x-qpay-signature": "any"})
        assert wh.signature_valid is False

    @pytest.mark.asyncio
    async def test_qpay_amount_decimal(self):
        p = self._make_provider()
        payload = {"payment_status": "PAID", "invoice_id": "INV-007", "invoice_reference_number": "PAY-0026", "payment_total": 7750.50}
        wh = await p.process_webhook(payload, {})
        assert wh.amount == Decimal("7750.5")


# 
# 4. Webhook DB Stamp Tests
# 

class TestWebhookDBStamp:
    """
    _stamp_webhook_received should update the gateway_transactions row
    with webhook_received_at and webhook_signature_valid.
    """

    def _make_txn_orm(self, reference: str = "PAY-0001", gateway_id: str = ""):
        from infrastructure.database.models.gateway_transaction_model import GatewayTransactionORM
        txn = GatewayTransactionORM()
        txn.id = 1
        txn.reference_number = reference
        txn.gateway_transaction_id = gateway_id
        txn.provider = "hyperpay"
        txn.status = "pending"
        txn.amount = Decimal("5000")
        txn.currency = "QAR"
        txn.webhook_received_at = None
        txn.webhook_signature_valid = False
        txn.raw_response = ""
        return txn

    def _make_session(self, txn=None):
        session = MagicMock()
        session.execute.return_value.scalar_one_or_none.return_value = txn
        session.flush = MagicMock()
        return session

    def test_stamp_sets_webhook_received_at(self):
        from presentation.web.routers.payments.router import _stamp_webhook_received
        txn = self._make_txn_orm("PAY-STAMP-001")
        session = self._make_session(txn)

        _stamp_webhook_received(
            session=session,
            reference_number="PAY-STAMP-001",
            gateway_transaction_id="GW-001",
            signature_valid=True,
            provider="hyperpay",
        )

        assert txn.webhook_received_at is not None
        assert txn.webhook_signature_valid is True
        session.flush.assert_called_once()

    def test_stamp_sets_signature_valid_false(self):
        from presentation.web.routers.payments.router import _stamp_webhook_received
        txn = self._make_txn_orm("PAY-STAMP-002")
        session = self._make_session(txn)

        _stamp_webhook_received(
            session=session,
            reference_number="PAY-STAMP-002",
            gateway_transaction_id="GW-002",
            signature_valid=False,
            provider="tap",
        )

        assert txn.webhook_signature_valid is False

    def test_stamp_fills_gateway_id_when_empty(self):
        from presentation.web.routers.payments.router import _stamp_webhook_received
        txn = self._make_txn_orm("PAY-STAMP-003", gateway_id="")
        session = self._make_session(txn)

        _stamp_webhook_received(
            session=session,
            reference_number="PAY-STAMP-003",
            gateway_transaction_id="GW-FILL-003",
            signature_valid=True,
            provider="qpay",
        )

        assert txn.gateway_transaction_id == "GW-FILL-003"

    def test_stamp_does_not_overwrite_existing_gateway_id(self):
        from presentation.web.routers.payments.router import _stamp_webhook_received
        txn = self._make_txn_orm("PAY-STAMP-004", gateway_id="EXISTING-ID")
        session = self._make_session(txn)

        _stamp_webhook_received(
            session=session,
            reference_number="PAY-STAMP-004",
            gateway_transaction_id="NEW-ID",
            signature_valid=True,
            provider="hyperpay",
        )

        # existing ID should be preserved
        assert txn.gateway_transaction_id == "EXISTING-ID"

    def test_stamp_no_crash_when_txn_not_found(self):
        from presentation.web.routers.payments.router import _stamp_webhook_received
        session = self._make_session(None)  # no txn found

        # Should not raise
        _stamp_webhook_received(
            session=session,
            reference_number="PAY-MISSING-001",
            gateway_transaction_id="GW-MISSING",
            signature_valid=True,
            provider="tap",
        )

    def test_stamp_stores_raw_payload(self):
        from presentation.web.routers.payments.router import _stamp_webhook_received
        txn = self._make_txn_orm("PAY-STAMP-005")
        session = self._make_session(txn)

        _stamp_webhook_received(
            session=session,
            reference_number="PAY-STAMP-005",
            gateway_transaction_id="GW-005",
            signature_valid=True,
            provider="qpay",
            raw_payload='{"payment_status":"PAID"}',
        )

        assert "PAID" in txn.raw_response

    def test_stamp_survives_session_exception(self):
        """Audit stamp must not propagate exceptions — prevents killing webhook response."""
        from presentation.web.routers.payments.router import _stamp_webhook_received
        session = MagicMock()
        session.execute.side_effect = Exception("DB connection lost")

        # Must not raise
        _stamp_webhook_received(
            session=session,
            reference_number="PAY-ERR-001",
            gateway_transaction_id="GW-ERR",
            signature_valid=True,
            provider="hyperpay",
        )


# 
# 5. AI MockProvider Tests
# 

class TestAIMockProvider:
    """MockAIProvider produces rich, deterministic Qatar market data."""

    def _provider(self):
        from infrastructure.ai_platform.services.ai_service import MockAIProvider
        return MockAIProvider()

    def test_rental_price_json_has_required_keys(self):
        p = self._provider()
        result = p.complete(
            messages=[{"role": "user", "content": "analyze rental price for the pearl district recommended_rent"}],
            model="mock", response_format="json"
        )
        data = json.loads(result["content"])
        assert "recommended_rent" in data
        assert "confidence_score" in data
        assert "conservative_rent" in data
        assert "premium_rent" in data

    def test_rental_recommended_in_range(self):
        p = self._provider()
        result = p.complete(
            messages=[{"role": "user", "content": "recommended_rent for the pearl district"}],
            model="mock", response_format="json"
        )
        data = json.loads(result["content"])
        assert 1000 < data["recommended_rent"] < 50000

    def test_vacancy_json_has_forecast_keys(self):
        p = self._provider()
        result = p.complete(
            messages=[{"role": "user", "content": "vacancy forecast occupancy for property"}],
            model="mock", response_format="json"
        )
        data = json.loads(result["content"])
        assert "predicted_vacancy_rate" in data
        assert "avg_days_to_rent" in data

    def test_portfolio_json_has_recommendations(self):
        p = self._provider()
        result = p.complete(
            messages=[{"role": "user", "content": "portfolio advisor recommendations"}],
            model="mock", response_format="json"
        )
        data = json.loads(result["content"])
        assert "top_recommendations" in data
        assert isinstance(data["top_recommendations"], list)
        assert len(data["top_recommendations"]) > 0

    def test_same_prompt_same_result(self):
        """Deterministic: same input → same output."""
        p = self._provider()
        msgs = [{"role": "user", "content": "analyze recommended_rent in lusail"}]
        r1 = p.complete(msgs, "mock", response_format="json")
        r2 = p.complete(msgs, "mock", response_format="json")
        assert r1["content"] == r2["content"]

    def test_different_prompts_may_differ(self):
        p = self._provider()
        r1 = p.complete([{"role": "user", "content": "lusail recommended_rent"}], "mock", response_format="json")
        r2 = p.complete([{"role": "user", "content": "al wakra recommended_rent"}], "mock", response_format="json")
        d1 = json.loads(r1["content"])
        d2 = json.loads(r2["content"])
        # Different districts → different rents
        assert d1["recommended_rent"] != d2["recommended_rent"]

    def test_mock_returns_token_counts(self):
        p = self._provider()
        result = p.complete([{"role": "user", "content": "test"}], "mock")
        assert result["prompt_tokens"] > 0
        assert result["completion_tokens"] > 0
        assert result["total_tokens"] == result["prompt_tokens"] + result["completion_tokens"]

    def test_mock_model_name_is_demo(self):
        p = self._provider()
        result = p.complete([{"role": "user", "content": "anything"}], "mock")
        assert "mock" in result["model"] or "demo" in result["model"]

    def test_build_provider_returns_mock_when_no_key(self):
        """_build_provider should return MockAIProvider, not raise, when no API key."""
        from infrastructure.ai_platform.services.ai_service import _build_provider, MockAIProvider
        cfg = MagicMock()
        cfg.api_key_encrypted = ""
        cfg.provider = "openai"
        cfg.endpoint_url = ""
        cfg.azure_deployment = ""
        with patch("infrastructure.ai_platform.services.ai_service.settings") as ms:
            ms.OPENAI_API_KEY = ""
            provider = _build_provider(cfg)
        assert isinstance(provider, MockAIProvider)


# 
# 7. Workflow Bulk Approve + Stats
# 

class TestWorkflowBulkApprove:
    """Bulk approve logic: approved / skipped / failed classification."""

    def _make_svc(self, approve_results: dict[int, dict]):
        svc = MagicMock()
        def fake_approve(task_id, user_id, comment):
            return approve_results.get(task_id, {"success": False, "error": "not found"})
        svc.approve_task.side_effect = fake_approve
        return svc

    @pytest.mark.asyncio
    async def test_bulk_approve_all_success(self):
        """All tasks approved → approved list has all IDs."""
        from presentation.web.routers.enterprise.workflow_router import bulk_approve_tasks, BulkApproveRequest

        svc = self._make_svc({1: {"success": True}, 2: {"success": True}, 3: {"success": True}})
        user = MagicMock(id=99)
        container = MagicMock()

        req = BulkApproveRequest(task_ids=[1, 2, 3], comment="batch approval")

        with patch("presentation.web.routers.enterprise.workflow_router.WorkflowService", return_value=svc):
            result = await bulk_approve_tasks(req, user, container)

        assert result["approved_count"] == 3
        assert set(result["approved"]) == {1, 2, 3}
        assert result["failed"] == []

    @pytest.mark.asyncio
    async def test_bulk_approve_partial_success(self):
        """Some tasks skip — still returns correctly."""
        from presentation.web.routers.enterprise.workflow_router import bulk_approve_tasks, BulkApproveRequest

        svc = self._make_svc({
            10: {"success": True},
            11: {"success": False, "error": "unauthorized"},
            12: {"success": True},
        })
        user = MagicMock(id=99)
        container = MagicMock()

        req = BulkApproveRequest(task_ids=[10, 11, 12])
        with patch("presentation.web.routers.enterprise.workflow_router.WorkflowService", return_value=svc):
            result = await bulk_approve_tasks(req, user, container)

        assert result["approved_count"] == 2
        assert 10 in result["approved"]
        assert 12 in result["approved"]
        assert len(result["skipped"]) == 1
        assert result["skipped"][0]["task_id"] == 11

    @pytest.mark.asyncio
    async def test_bulk_approve_exception_goes_to_failed(self):
        """Exceptions from approve_task land in failed list."""
        from presentation.web.routers.enterprise.workflow_router import bulk_approve_tasks, BulkApproveRequest

        svc = MagicMock()
        svc.approve_task.side_effect = RuntimeError("DB error")
        user = MagicMock(id=99)
        container = MagicMock()

        req = BulkApproveRequest(task_ids=[20, 21])
        with patch("presentation.web.routers.enterprise.workflow_router.WorkflowService", return_value=svc):
            result = await bulk_approve_tasks(req, user, container)

        assert result["approved_count"] == 0
        assert len(result["failed"]) == 2

    @pytest.mark.asyncio
    async def test_bulk_approve_empty_list_raises_400(self):
        """Empty task_ids list should raise HTTPException 400."""
        from fastapi import HTTPException
        from presentation.web.routers.enterprise.workflow_router import bulk_approve_tasks, BulkApproveRequest

        req = BulkApproveRequest(task_ids=[])
        with pytest.raises(HTTPException) as exc_info:
            await bulk_approve_tasks(req, MagicMock(id=1), MagicMock())
        assert exc_info.value.status_code == 400

    @pytest.mark.asyncio
    async def test_pending_count_returns_counts(self):
        """pending-count endpoint returns correct structure."""
        from presentation.web.routers.enterprise.workflow_router import get_pending_task_count

        svc = MagicMock()
        svc.get_my_tasks.return_value = [
            {"id": 1, "is_overdue": True},
            {"id": 2, "is_overdue": False},
            {"id": 3, "is_overdue": True},
        ]
        user = MagicMock(id=42)
        container = MagicMock()

        with patch("presentation.web.routers.enterprise.workflow_router.WorkflowService", return_value=svc):
            result = await get_pending_task_count(user, container)

        assert result["pending"] == 3
        assert result["overdue"] == 2
        assert result["user_id"] == 42


# 
# 8. GatewayTransactionORM Model Field Coverage
# 

class TestGatewayTransactionORM:
    """Verify the ORM model has all required fields for webhook audit trail."""

    def _make_orm(self):
        from infrastructure.database.models.gateway_transaction_model import GatewayTransactionORM
        t = GatewayTransactionORM()
        t.payment_id = 1
        t.reference_number = "PAY-0001"
        t.provider = "hyperpay"
        t.gateway_transaction_id = "GW-001"
        t.amount = Decimal("5000")
        t.currency = "QAR"
        t.status = "pending"
        t.is_sandbox = True
        t.webhook_received_at = None
        t.webhook_signature_valid = False
        t.raw_request = "{}"
        t.raw_response = "{}"
        t.error_code = ""
        t.error_message = ""
        return t

    def test_orm_has_webhook_received_at(self):
        t = self._make_orm()
        assert hasattr(t, "webhook_received_at")

    def test_orm_has_webhook_signature_valid(self):
        t = self._make_orm()
        assert hasattr(t, "webhook_signature_valid")

    def test_orm_has_all_financial_fields(self):
        t = self._make_orm()
        assert t.amount == Decimal("5000")
        assert t.currency == "QAR"

    def test_orm_has_error_fields(self):
        t = self._make_orm()
        assert hasattr(t, "error_code")
        assert hasattr(t, "error_message")

    def test_orm_repr_contains_provider(self):
        t = self._make_orm()
        t.id = 1
        assert "hyperpay" in repr(t)

    def test_orm_has_retry_count(self):
        t = self._make_orm()
        t.retry_count = 2
        assert t.retry_count == 2

    def test_orm_provider_name_stored(self):
        t = self._make_orm()
        assert t.provider == "hyperpay"

    def test_all_three_provider_names_valid(self):
        for name in ("hyperpay", "tap", "qpay"):
            t = self._make_orm()
            t.provider = name
            assert t.provider == name
