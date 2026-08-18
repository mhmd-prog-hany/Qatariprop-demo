"""
presentation/web/routers/payments/router.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Payment gateway integration routes for QatariProp.

Handles:
  - Payment initiation from admin interface
  - Gateway webhook callbacks (HyperPay, Tap, QPay)
  - Payment status verification
  - Checkout redirect pages
  - Transaction history
  - Refund processing

Route prefix: /payments
"""
from __future__ import annotations

import logging
from pathlib import Path

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from infrastructure.container import Container
from infrastructure.payments import PaymentGatewayService
from presentation.web.deps import get_container, get_current_user

TEMPLATES = Jinja2Templates(
    directory=str(Path(__file__).parent.parent.parent / "templates")
)
logger = logging.getLogger(__name__)

router = APIRouter(prefix="/payments", tags=["payments"])


def _get_gateway_service(container: Container) -> PaymentGatewayService:
    return PaymentGatewayService(container.session)


# 
# Admin: Payment list / dashboard
# 

@router.get("", response_class=HTMLResponse)
@router.get("/", response_class=HTMLResponse)
async def payments_dashboard(
    request: Request,
    page: int = 1,
    status: str = "",
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    """Admin payments management dashboard."""
    if isinstance(current_user, RedirectResponse):
        return current_user

    filters = {}
    if status:
        filters["status"] = status

    payments, total = container.payment_repository.get_all(
        page=page, page_size=25, **filters
    )
    overdue = container.payment_repository.get_overdue()

    from infrastructure.config.settings import get_settings
    settings = get_settings()

    return TEMPLATES.TemplateResponse(
        request,
        "payments/dashboard.html",
        {
            "user": current_user,
            "payments": payments,
            "total": total,
            "page": page,
            "page_size": 25,
            "status_filter": status,
            "overdue_count": len(overdue),
            "gateways": ["hyperpay", "tap", "qpay"],
            "default_gateway": settings.PAYMENT_GATEWAY_DEFAULT,
        },
    )


@router.get("/{payment_id}", response_class=HTMLResponse)
async def payment_detail(
    request: Request,
    payment_id: int,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    """Payment detail and transaction history."""
    if isinstance(current_user, RedirectResponse):
        return current_user

    payment = container.payment_repository.get_by_id(payment_id)
    if not payment:
        return RedirectResponse(url="/payments", status_code=303)

    gw_service = _get_gateway_service(container)
    transactions = gw_service.get_transactions_for_payment(payment_id)

    return TEMPLATES.TemplateResponse(
        request,
        "payments/detail.html",
        {
            "user": current_user,
            "payment": payment,
            "transactions": transactions,
        },
    )


@router.post("/{payment_id}/initiate")
async def initiate_payment(
    request: Request,
    payment_id: int,
    gateway: str = Form(default="hyperpay"),
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    """Initiate an online payment for a payment record."""
    if isinstance(current_user, RedirectResponse):
        return current_user

    payment = container.payment_repository.get_by_id(payment_id)
    if not payment:
        return RedirectResponse(url="/payments", status_code=303)

    # Get tenant for customer info
    tenant = container.tenant_repository.get_by_id(payment.tenant_id) if payment.tenant_id else None

    from infrastructure.config.settings import get_settings
    settings = get_settings()

    gw_service = _get_gateway_service(container)
    response = await gw_service.initiate_payment(
        payment_id=payment.id,
        reference_number=payment.reference_number,
        amount=payment.amount_due.amount,
        currency=payment.amount_due.currency,
        description=f"QatariProp Payment - {payment.reference_number}",
        customer_name=f"{tenant.first_name} {tenant.last_name}" if tenant else "Customer",
        customer_email=tenant.email if tenant and tenant.email else "",
        customer_phone=tenant.phone if tenant and tenant.phone else "",
        return_url=f"{settings.PAYMENT_CALLBACK_BASE_URL}/payments/{payment_id}/status",
        provider_name=gateway,
    )

    if response.success and response.checkout_url:
        return RedirectResponse(url=response.checkout_url, status_code=303)

    return TEMPLATES.TemplateResponse(
        request,
        "payments/detail.html",
        {
            "user": current_user,
            "payment": payment,
            "transactions": gw_service.get_transactions_for_payment(payment_id),
            "error": f"فشل بدء الدفع: {response.error_message}",
        },
    )


@router.get("/{payment_id}/status", response_class=HTMLResponse)
async def payment_status_page(
    request: Request,
    payment_id: int,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    """Payment status page after gateway redirect."""
    if isinstance(current_user, RedirectResponse):
        return current_user

    payment = container.payment_repository.get_by_id(payment_id)
    if not payment:
        return RedirectResponse(url="/payments", status_code=303)

    # Attempt to verify latest gateway transaction
    gw_service = _get_gateway_service(container)
    transactions = gw_service.get_transactions_for_payment(payment_id)
    latest_txn = transactions[0] if transactions else None

    if latest_txn and latest_txn.gateway_transaction_id:
        try:
            verify_resp = await gw_service.verify_payment(
                payment_id=payment_id,
                gateway_transaction_id=latest_txn.gateway_transaction_id,
                provider_name=latest_txn.provider,
            )
            # Re-fetch payment after status update
            payment = container.payment_repository.get_by_id(payment_id) or payment
        except Exception as e:
            logger.warning("Payment verify failed: %s", e)

    return TEMPLATES.TemplateResponse(
        request,
        "payments/status.html",
        {
            "user": current_user,
            "payment": payment,
            "latest_transaction": latest_txn,
        },
    )


@router.post("/{payment_id}/verify")
async def verify_payment(
    request: Request,
    payment_id: int,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    """Manually trigger payment status verification with the gateway."""
    if isinstance(current_user, RedirectResponse):
        return current_user

    gw_service = _get_gateway_service(container)
    transactions = gw_service.get_transactions_for_payment(payment_id)
    if not transactions:
        return JSONResponse({"error": "No gateway transactions found"}, status_code=404)

    latest = transactions[0]
    response = await gw_service.verify_payment(
        payment_id=payment_id,
        gateway_transaction_id=latest.gateway_transaction_id,
        provider_name=latest.provider,
    )
    return JSONResponse({
        "success": response.success,
        "status": response.status.value,
        "gateway_transaction_id": response.gateway_transaction_id,
    })


@router.post("/{payment_id}/refund")
async def refund_payment(
    request: Request,
    payment_id: int,
    reason: str = Form(default=""),
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    """Initiate a refund for a completed payment."""
    if isinstance(current_user, RedirectResponse):
        return current_user

    if not current_user.is_admin:
        return JSONResponse({"error": "غير مسموح"}, status_code=403)

    payment = container.payment_repository.get_by_id(payment_id)
    if not payment or payment.status.value != "paid":
        return JSONResponse({"error": "لا يمكن استرداد هذه الدفعة"}, status_code=400)

    gw_service = _get_gateway_service(container)
    transactions = gw_service.get_transactions_for_payment(payment_id)
    completed_txns = [t for t in transactions if t.status == "completed"]

    if not completed_txns:
        return JSONResponse({"error": "لم يتم العثور على معاملة مكتملة"}, status_code=404)

    txn = completed_txns[0]
    response = await gw_service.refund_payment(
        payment_id=payment_id,
        gateway_transaction_id=txn.gateway_transaction_id,
        provider_name=txn.provider,
        amount=payment.amount_paid.amount,
        reason=reason,
    )
    return JSONResponse({
        "success": response.success,
        "status": response.status.value,
        "message": response.error_message or ("تم الاسترداد بنجاح" if response.success else "فشل الاسترداد"),
    })


# 
# Webhook endpoints — one per gateway
# 

#  Webhook DB persistence helper 

def _stamp_webhook_received(
    session,
    reference_number: str,
    gateway_transaction_id: str,
    signature_valid: bool,
    provider: str,
    raw_payload: str = "",
) -> None:
    """
    Stamp the gateway_transactions record when a webhook is received.
    Creates a minimal placeholder if no matching transaction exists yet
    (handles rare race conditions where webhook arrives before our DB write).
    """
    from datetime import UTC, datetime
    from sqlalchemy import select
    from infrastructure.database.models.gateway_transaction_model import GatewayTransactionORM

    now = datetime.now(UTC).replace(tzinfo=None)
    try:
        stmt = select(GatewayTransactionORM).where(
            GatewayTransactionORM.reference_number == reference_number
        ).order_by(GatewayTransactionORM.created_at.desc())
        txn = session.execute(stmt).scalar_one_or_none()

        if txn:
            txn.webhook_received_at = now
            txn.webhook_signature_valid = signature_valid
            if gateway_transaction_id and not txn.gateway_transaction_id:
                txn.gateway_transaction_id = gateway_transaction_id
            if raw_payload:
                txn.raw_response = raw_payload[:8000]
            session.flush()
            logger.debug(
                "[webhook] Stamped transaction id=%s provider=%s ref=%s sig_valid=%s",
                txn.id, provider, reference_number, signature_valid,
            )
        else:
            # No matching transaction yet — log a warning; the process_webhook
            # call above will have already updated payments table if COMPLETED.
            logger.warning(
                "[webhook] No gateway_transaction found for ref=%s provider=%s — "
                "webhook received before initiate_payment completed?",
                reference_number, provider,
            )
    except Exception as exc:
        # Never let audit logging kill the webhook response
        logger.error("[webhook] Failed to stamp webhook receipt: %s", exc)


@router.post("/webhook/hyperpay")
async def hyperpay_webhook(request: Request, container: Container = Depends(get_container)):
    """
    HyperPay payment notification webhook.

    HyperPay sends form-encoded POST data. We persist the webhook receipt
    to gateway_transactions for a complete audit trail.
    """
    try:
        form_data = await request.form()
        payload = dict(form_data)
        headers = dict(request.headers)

        gw_service = _get_gateway_service(container)
        webhook = await gw_service.process_webhook("hyperpay", payload, headers)

        #  Signature/verification gate 
        # Mirrors the QPay gate: a webhook that fails server-to-server
        # verification must be rejected, not silently accepted.
        if not webhook.signature_valid:
            logger.warning(
                "[SECURITY][HyperPay] Webhook REJECTED — could not verify "
                "transaction server-to-server. ref=%r id=%r",
                webhook.reference_number, webhook.gateway_transaction_id,
            )
            return JSONResponse(
                {"error": "Webhook verification failed"},
                status_code=400,
            )

        _stamp_webhook_received(
            session=gw_service._session,
            reference_number=webhook.reference_number,
            gateway_transaction_id=webhook.gateway_transaction_id,
            signature_valid=webhook.signature_valid,
            provider="hyperpay",
            raw_payload=str(payload)[:4000],
        )

        logger.info(
            "HyperPay webhook OK: ref=%s status=%s sig_valid=%s",
            webhook.reference_number, webhook.status, webhook.signature_valid,
        )
        return JSONResponse({"received": True, "status": webhook.status.value})
    except Exception as e:
        logger.exception("HyperPay webhook error: %s", e)
        return JSONResponse({"error": str(e)}, status_code=500)


@router.post("/webhook/tap")
async def tap_webhook(request: Request, container: Container = Depends(get_container)):
    """
    Tap Payments notification webhook.

    Tap sends JSON POST. HMAC-SHA256 signature is in the hashstring header.
    Raw body is read before JSON parse so signature check uses exact bytes.
    """
    try:
        raw_body: bytes = await request.body()
        headers = dict(request.headers)

        import json as _json
        try:
            payload = _json.loads(raw_body)
        except Exception:
            logger.warning("[Tap] Webhook body is not valid JSON")
            return JSONResponse({"error": "Invalid JSON body"}, status_code=400)

        gw_service = _get_gateway_service(container)
        webhook = await gw_service.process_webhook("tap", payload, headers)

        #  Signature gate 
        # Mirrors the QPay gate: an invalid/missing hashstring must be
        # rejected, not silently accepted.
        if not webhook.signature_valid:
            logger.warning(
                "[SECURITY][Tap] Webhook REJECTED — invalid or missing "
                "hashstring signature. ref=%r id=%r",
                webhook.reference_number, webhook.gateway_transaction_id,
            )
            return JSONResponse(
                {"error": "Webhook signature verification failed"},
                status_code=400,
            )

        _stamp_webhook_received(
            session=gw_service._session,
            reference_number=webhook.reference_number,
            gateway_transaction_id=webhook.gateway_transaction_id,
            signature_valid=webhook.signature_valid,
            provider="tap",
            raw_payload=raw_body.decode("utf-8", errors="replace")[:4000],
        )

        logger.info(
            "Tap webhook OK: ref=%s status=%s sig_valid=%s",
            webhook.reference_number, webhook.status, webhook.signature_valid,
        )
        return JSONResponse({"received": True, "status": webhook.status.value})
    except Exception as e:
        logger.exception("Tap webhook error: %s", e)
        return JSONResponse({"error": str(e)}, status_code=500)


@router.post("/webhook/qpay")
async def qpay_webhook(request: Request, container: Container = Depends(get_container)):
    """
    QPay payment notification webhook.

    SECURITY HARDENING PHASE 1:
      - Raw body bytes are read before JSON parsing so the exact bytes
        used for HMAC computation are available to the provider.
      - signature_valid=False causes an HTTP 400 rejection, preventing
        forged payment callbacks from being accepted.
      - All failures are logged with full context for audit.
    """
    from infrastructure.config.settings import get_settings as _gs
    try:
        # Read raw body FIRST (before .json() consumes the stream)
        raw_body: bytes = await request.body()
        headers = dict(request.headers)

        import json as _json
        try:
            payload = _json.loads(raw_body)
        except Exception:
            logger.warning("[SECURITY][QPay] Webhook body is not valid JSON")
            return JSONResponse({"error": "Invalid JSON body"}, status_code=400)

        gw_service = _get_gateway_service(container)

        # Pass raw bytes via headers side-channel so provider can verify HMAC
        # against the exact transmitted bytes (not re-serialised dict).
        headers["_qpay_raw_body_bytes"] = raw_body  # type: ignore[assignment]

        webhook = await gw_service.process_webhook("qpay", payload, headers)

        #  Signature gate 
        settings = _gs()
        if settings.QPAY_WEBHOOK_SECRET and not webhook.signature_valid:
            logger.warning(
                "[SECURITY][QPay] Webhook REJECTED — invalid HMAC signature. "
                "ref=%r invoice=%r",
                webhook.reference_number,
                webhook.gateway_transaction_id,
            )
            return JSONResponse(
                {"error": "Webhook signature verification failed"},
                status_code=400,
            )

        _stamp_webhook_received(
            session=gw_service._session,
            reference_number=webhook.reference_number,
            gateway_transaction_id=webhook.gateway_transaction_id,
            signature_valid=webhook.signature_valid,
            provider="qpay",
            raw_payload=raw_body.decode("utf-8", errors="replace")[:4000],
        )

        logger.info(
            "QPay webhook accepted: ref=%s status=%s sig_valid=%s",
            webhook.reference_number, webhook.status, webhook.signature_valid,
        )
        return JSONResponse({"received": True, "status": webhook.status.value})

    except Exception as e:
        logger.exception("QPay webhook error: %s", e)
        return JSONResponse({"error": str(e)}, status_code=500)


# 
# HyperPay HPP checkout page
# 

@router.get("/hyperpay/checkout/{checkout_id}", response_class=HTMLResponse)
async def hyperpay_checkout_page(
    request: Request,
    checkout_id: str,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    """Render the HyperPay embedded payment form."""
    if isinstance(current_user, RedirectResponse):
        return current_user

    from infrastructure.config.settings import get_settings
    settings = get_settings()

    return TEMPLATES.TemplateResponse(
        request,
        "payments/hyperpay_checkout.html",
        {
            "user": current_user,
            "checkout_id": checkout_id,
            "hyperpay_base_url": settings.HYPERPAY_BASE_URL,
        },
    )
