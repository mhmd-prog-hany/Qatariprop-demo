"""
integrations/accounting/gulf_ledger/vat_engine.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 12 — Gulf VAT Engine (GCC Compliant)
ADDITIVE — zero changes to existing code.

Supports:
  - Qatar (QAT): No VAT currently (0%), future-ready
  - UAE  (AED): 5% VAT (FTA compliant)
  - Saudi Arabia (SAR): 15% VAT (ZATCA compliant)
  - Bahrain (BHD): 10% VAT
  - Kuwait (KWD): 0% (no VAT)
  - Oman (OMR): 5% VAT

All calculations use Decimal for precision — no float arithmetic.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from enum import Enum
from typing import Optional
import logging

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# GCC Country / Currency Registry
# ---------------------------------------------------------------------------

class GCCCountry(str, Enum):
    QATAR       = "QA"
    UAE         = "AE"
    SAUDI       = "SA"
    BAHRAIN     = "BH"
    KUWAIT      = "KW"
    OMAN        = "OM"


class GCCCurrency(str, Enum):
    QAR = "QAR"   # Qatari Riyal
    AED = "AED"   # UAE Dirham
    SAR = "SAR"   # Saudi Riyal
    BHD = "BHD"   # Bahraini Dinar
    KWD = "KWD"   # Kuwaiti Dinar
    OMR = "OMR"   # Omani Rial
    USD = "USD"   # US Dollar (reference)


# VAT rates by country (as of 2024 — update via config override)
_VAT_RATES: dict[GCCCountry, Decimal] = {
    GCCCountry.QATAR:   Decimal("0.00"),   # No VAT (0%)
    GCCCountry.UAE:     Decimal("0.05"),   # 5%
    GCCCountry.SAUDI:   Decimal("0.15"),   # 15% (post-2020)
    GCCCountry.BAHRAIN: Decimal("0.10"),   # 10%
    GCCCountry.KUWAIT:  Decimal("0.00"),   # No VAT
    GCCCountry.OMAN:    Decimal("0.05"),   # 5%
}

# Currency → Country mapping (primary)
_CURRENCY_COUNTRY: dict[GCCCurrency, GCCCountry] = {
    GCCCurrency.QAR: GCCCountry.QATAR,
    GCCCurrency.AED: GCCCountry.UAE,
    GCCCurrency.SAR: GCCCountry.SAUDI,
    GCCCurrency.BHD: GCCCountry.BAHRAIN,
    GCCCurrency.KWD: GCCCountry.KUWAIT,
    GCCCurrency.OMR: GCCCountry.OMAN,
}


# ---------------------------------------------------------------------------
# Data Structures
# ---------------------------------------------------------------------------

@dataclass
class VATLineItem:
    """Single line on an invoice subject to VAT calculation."""
    description: str
    quantity:    Decimal
    unit_price:  Decimal
    vat_exempt:  bool = False
    discount_pct: Decimal = Decimal("0")

    @property
    def subtotal(self) -> Decimal:
        base = self.quantity * self.unit_price
        if self.discount_pct > 0:
            base = base * (1 - self.discount_pct / 100)
        return base.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@dataclass
class VATCalculation:
    """Result of VAT calculation for an invoice."""
    country:        GCCCountry
    currency:       GCCCurrency
    vat_rate:       Decimal
    subtotal:       Decimal          # before VAT
    vat_amount:     Decimal
    total:          Decimal          # subtotal + vat
    line_items:     list[VATLineItem] = field(default_factory=list)
    tax_period:     str = ""         # e.g. "2024-Q1"
    invoice_date:   str = ""
    vat_number:     Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "country":       self.country.value,
            "currency":      self.currency.value,
            "vat_rate_pct":  float(self.vat_rate * 100),
            "subtotal":      str(self.subtotal),
            "vat_amount":    str(self.vat_amount),
            "total":         str(self.total),
            "tax_period":    self.tax_period,
            "invoice_date":  self.invoice_date,
            "vat_number":    self.vat_number,
            "line_count":    len(self.line_items),
        }


@dataclass
class VATReturn:
    """Periodic VAT return summary (for filing)."""
    country:         GCCCountry
    period_start:    date
    period_end:      date
    output_vat:      Decimal    # VAT collected (sales)
    input_vat:       Decimal    # VAT paid (purchases)
    net_payable:     Decimal    # output - input
    transaction_count: int = 0
    filing_deadline: Optional[date] = None

    def to_dict(self) -> dict:
        return {
            "country":           self.country.value,
            "period":            f"{self.period_start} → {self.period_end}",
            "output_vat":        str(self.output_vat),
            "input_vat":         str(self.input_vat),
            "net_payable":       str(self.net_payable),
            "transaction_count": self.transaction_count,
            "filing_deadline":   str(self.filing_deadline) if self.filing_deadline else None,
        }


# ---------------------------------------------------------------------------
# VAT Engine
# ---------------------------------------------------------------------------

class GulfVATEngine:
    """
    GCC-compliant VAT calculation engine.
    Additive plugin — does not touch any existing financial models.
    """

    def __init__(self, country: GCCCountry, vat_number: Optional[str] = None):
        self.country    = country
        self.vat_rate   = _VAT_RATES[country]
        self.vat_number = vat_number
        logger.info(
            "[GulfVAT] Initialized for %s — rate=%.0f%%",
            country.value, float(self.vat_rate * 100),
        )

    @classmethod
    def for_currency(cls, currency: str, vat_number: Optional[str] = None) -> "GulfVATEngine":
        """Convenience factory — derive country from currency code."""
        try:
            gcc_currency = GCCCurrency(currency.upper())
            country = _CURRENCY_COUNTRY.get(gcc_currency, GCCCountry.QATAR)
        except ValueError:
            logger.warning("[GulfVAT] Unknown currency '%s', defaulting to Qatar", currency)
            country = GCCCountry.QATAR
        return cls(country, vat_number)

    def calculate(
        self,
        line_items: list[VATLineItem],
        currency: GCCCurrency,
        invoice_date: Optional[str] = None,
    ) -> VATCalculation:
        """Calculate VAT for a list of line items."""
        today = datetime.now(tz=timezone.utc)
        period_label = f"{today.year}-Q{((today.month - 1) // 3) + 1}"

        subtotal = Decimal("0")
        vat_total = Decimal("0")

        for item in line_items:
            item_sub = item.subtotal
            subtotal += item_sub
            if not item.vat_exempt:
                vat_total += (item_sub * self.vat_rate).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )

        total = subtotal + vat_total

        return VATCalculation(
            country=self.country,
            currency=currency,
            vat_rate=self.vat_rate,
            subtotal=subtotal,
            vat_amount=vat_total,
            total=total,
            line_items=line_items,
            tax_period=period_label,
            invoice_date=invoice_date or today.strftime("%Y-%m-%d"),
            vat_number=self.vat_number,
        )

    def calculate_simple(
        self,
        amount: Decimal,
        currency: GCCCurrency = GCCCurrency.QAR,
        vat_exempt: bool = False,
    ) -> VATCalculation:
        """Quick calculation for a single amount."""
        line = VATLineItem(
            description="Service",
            quantity=Decimal("1"),
            unit_price=amount,
            vat_exempt=vat_exempt,
        )
        return self.calculate([line], currency)

    def extract_vat_from_inclusive(self, inclusive_amount: Decimal) -> tuple[Decimal, Decimal]:
        """
        Given a VAT-inclusive amount, extract net and VAT.
        Returns: (net_amount, vat_amount)
        """
        if self.vat_rate == 0:
            return inclusive_amount, Decimal("0")
        divisor = 1 + self.vat_rate
        net = (inclusive_amount / divisor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        vat = inclusive_amount - net
        return net, vat

    def build_vat_return(
        self,
        period_start: date,
        period_end: date,
        output_vat: Decimal,
        input_vat: Decimal,
        transaction_count: int = 0,
    ) -> VATReturn:
        """Build a VAT return summary for a filing period."""
        net_payable = (output_vat - input_vat).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        return VATReturn(
            country=self.country,
            period_start=period_start,
            period_end=period_end,
            output_vat=output_vat,
            input_vat=input_vat,
            net_payable=net_payable,
            transaction_count=transaction_count,
        )
