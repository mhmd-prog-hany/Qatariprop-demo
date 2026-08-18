"""
services/pdf/__init__.py
~~~~~~~~~~~~~~~~~~~~~~~~~
Enterprise PDF Generation Engine for QatariProp.

Uses WeasyPrint + Jinja2 to render professional, bilingual (Arabic/English)
PDF documents comparable to SAP, Oracle, and Odoo Enterprise.

Supported document types:
  - Rental Contracts
  - Invoices
  - Payment Receipts
  - Financial Statements
  - Tenant Statements
  - Owner Statements
  - Property Reports
  - Occupancy Reports
  - Maintenance Reports

Architecture:
  PDFService
     TemplateRenderer (Jinja2)
     WeasyPrint rendering  (timeout + size-protected)
     DocumentService registration (optional)
"""
from __future__ import annotations

import concurrent.futures
import hashlib
import logging
import tempfile
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

logger = logging.getLogger(__name__)

_TEMPLATE_DIR = (
    Path(__file__).parent.parent.parent
    / "presentation"
    / "web"
    / "templates"
    / "pdf"
)

#  Safety limits 
PDF_RENDER_TIMEOUT_SECONDS = 60       # max time to render one PDF
PDF_MAX_SIZE_BYTES         = 50 * 1024 * 1024   # 50 MB hard limit
PDF_WARN_SIZE_BYTES        = 10 * 1024 * 1024   # 10 MB — log warning


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _fmt_currency(amount: Decimal | float | int, currency: str = "QAR") -> str:
    try:
        val = Decimal(str(amount))
        return f"{val:,.2f} {currency}"
    except Exception:
        return f"{amount} {currency}"


def _fmt_date(d) -> str:
    if d is None:
        return "—"
    if hasattr(d, "strftime"):
        return d.strftime("%d/%m/%Y")
    return str(d)


def _fmt_datetime(dt) -> str:
    if dt is None:
        return "—"
    if hasattr(dt, "strftime"):
        return dt.strftime("%d/%m/%Y %H:%M")
    return str(dt)


def _qr_data_uri(data: str) -> str:
    """Generate an inline QR code as a base64 data URI."""
    try:
        import base64
        import io
        import qrcode  # type: ignore[import]
        qr = qrcode.QRCode(
            version=2,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=4,
            border=2,
        )
        qr.add_data(data)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        b64 = base64.b64encode(buf.getvalue()).decode()
        return f"data:image/png;base64,{b64}"
    except Exception as exc:
        logger.debug("QR code generation skipped: %s", exc)
        return ""


# ---------------------------------------------------------------------------
# Jinja2 template environment
# ---------------------------------------------------------------------------

def _make_jinja_env() -> Environment:
    env = Environment(
        loader        = FileSystemLoader(str(_TEMPLATE_DIR)),
        autoescape    = select_autoescape(["html"]),
        trim_blocks   = True,
        lstrip_blocks = True,
    )
    env.globals["now"]          = datetime.now(UTC).replace(tzinfo=None)
    env.globals["app_name"]     = "QatariProp"
    env.globals["app_name_ar"]  = "قطاري بروب"
    env.globals["company_name"] = "QatariProp Real Estate Management"
    env.globals["company_ar"]   = "قطاري بروب لإدارة العقارات"
    env.filters["currency"]     = _fmt_currency
    env.filters["date"]         = _fmt_date
    env.filters["datetime"]     = _fmt_datetime
    env.filters["qr_uri"]       = _qr_data_uri
    return env


# ---------------------------------------------------------------------------
# Core render function  (timeout + size protected)
# ---------------------------------------------------------------------------

def _render_pdf_unsafe(template_name: str, context: dict[str, Any]) -> bytes:
    """
    Internal: runs in a thread so we can enforce a wall-clock timeout.
    Do NOT call directly — use render_pdf() instead.
    """
    try:
        from weasyprint import HTML  # type: ignore[import]
    except ImportError:
        raise RuntimeError(
            "WeasyPrint is not installed. Run: pip install weasyprint"
        )

    env  = _make_jinja_env()
    tmpl = env.get_template(template_name)
    html = tmpl.render(**context)
    return HTML(string=html, base_url=str(_TEMPLATE_DIR)).write_pdf()


def render_pdf(template_name: str, context: dict[str, Any]) -> bytes:
    """
    Render a Jinja2 HTML template to PDF bytes using WeasyPrint.

    Enforces:
      • Wall-clock timeout  (PDF_RENDER_TIMEOUT_SECONDS)
      • Output size limit   (PDF_MAX_SIZE_BYTES)

    Raises:
      PDFGenerationError  on render failure or timeout
      PDFTooLargeError    when output exceeds the size limit
    """
    from domain.exceptions import PDFGenerationError

    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(_render_pdf_unsafe, template_name, context)
            try:
                pdf_bytes = future.result(timeout=PDF_RENDER_TIMEOUT_SECONDS)
            except concurrent.futures.TimeoutError:
                logger.error(
                    "PDF render timeout after %ds: %s",
                    PDF_RENDER_TIMEOUT_SECONDS,
                    template_name,
                )
                raise PDFGenerationError(
                    template_name,
                    f"Render exceeded {PDF_RENDER_TIMEOUT_SECONDS}s timeout",
                )

    except PDFGenerationError:
        raise
    except Exception as exc:
        logger.error("PDF rendering failed for %s: %s", template_name, exc)
        raise PDFGenerationError(template_name, str(exc)) from exc

    size = len(pdf_bytes)

    if size > PDF_MAX_SIZE_BYTES:
        logger.error(
            "PDF too large: %s produced %d bytes (limit %d)",
            template_name, size, PDF_MAX_SIZE_BYTES,
        )
        raise PDFGenerationError(
            template_name,
            f"Output size {size:,} bytes exceeds {PDF_MAX_SIZE_BYTES:,} byte limit",
        )

    if size > PDF_WARN_SIZE_BYTES:
        logger.warning(
            "Large PDF warning: %s → %d MB",
            template_name,
            size // (1024 * 1024),
        )

    logger.info("PDF rendered: %s (%d bytes)", template_name, size)
    return pdf_bytes


# ---------------------------------------------------------------------------
# PDF Service
# ---------------------------------------------------------------------------

class PDFService:
    """
    High-level PDF generation service.

    Each method generates a specific PDF type, returns raw bytes,
    and optionally registers the document in the Document Management system.
    """

    def generate_contract_pdf(self, context: dict[str, Any]) -> bytes:
        """Generate a full bilingual rental contract PDF."""
        return render_pdf("contracts/rental_contract.html", context)

    def generate_invoice_pdf(self, context: dict[str, Any]) -> bytes:
        """Generate a professional invoice PDF."""
        return render_pdf("invoices/invoice.html", context)

    def generate_receipt_pdf(self, context: dict[str, Any]) -> bytes:
        """Generate a payment receipt PDF."""
        return render_pdf("invoices/receipt.html", context)

    def generate_tenant_statement_pdf(self, context: dict[str, Any]) -> bytes:
        """Generate a tenant account statement PDF."""
        return render_pdf("reports/tenant_statement.html", context)

    def generate_owner_statement_pdf(self, context: dict[str, Any]) -> bytes:
        """Generate an owner financial statement PDF."""
        return render_pdf("reports/owner_statement.html", context)

    def generate_property_report_pdf(self, context: dict[str, Any]) -> bytes:
        """Generate a comprehensive property report PDF."""
        return render_pdf("reports/property_report.html", context)

    def generate_occupancy_report_pdf(self, context: dict[str, Any]) -> bytes:
        """Generate a portfolio occupancy report PDF."""
        return render_pdf("reports/occupancy_report.html", context)

    def generate_maintenance_report_pdf(self, context: dict[str, Any]) -> bytes:
        """Generate a maintenance summary report PDF."""
        return render_pdf("reports/maintenance_report.html", context)


# Module-level singleton
_pdf_service: PDFService | None = None


def get_pdf_service() -> PDFService:
    global _pdf_service
    if _pdf_service is None:
        _pdf_service = PDFService()
    return _pdf_service
