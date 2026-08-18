"""
integrations/accounting/gulf_ledger/multicurrency.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 12 — Multi-Currency Engine for Gulf markets.
ADDITIVE — zero changes to existing code.

Supports: QAR, AED, SAR, USD, EUR, GBP, BHD, KWD, OMR
Exchange rates: configurable / pluggable provider.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from enum import Enum
from typing import Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Supported Currencies
# ---------------------------------------------------------------------------

class Currency(str, Enum):
    QAR = "QAR"
    AED = "AED"
    SAR = "SAR"
    USD = "USD"
    EUR = "EUR"
    GBP = "GBP"
    BHD = "BHD"
    KWD = "KWD"
    OMR = "OMR"
    EGP = "EGP"


# GCC currencies pegged/near-pegged to USD (stable rates)
_PEGGED_RATES_TO_USD: dict[str, Decimal] = {
    "QAR": Decimal("3.64"),
    "AED": Decimal("3.67"),
    "SAR": Decimal("3.75"),
    "BHD": Decimal("0.376"),
    "KWD": Decimal("0.308"),
    "OMR": Decimal("0.385"),
    "EGP": Decimal("48.50"),   # approximate, not pegged
}


@dataclass
class ExchangeRate:
    from_currency: str
    to_currency:   str
    rate:          Decimal
    source:        str = "static"
    fetched_at:    datetime = field(default_factory=lambda: datetime.now(tz=timezone.utc))

    def to_dict(self) -> dict:
        return {
            "from": self.from_currency,
            "to":   self.to_currency,
            "rate": str(self.rate),
            "source": self.source,
            "fetched_at": self.fetched_at.isoformat(),
        }


@dataclass
class ConversionResult:
    original_amount:   Decimal
    original_currency: str
    converted_amount:  Decimal
    target_currency:   str
    rate_used:         Decimal
    rate_source:       str


class MultiCurrencyEngine:
    """
    Multi-currency conversion engine for QatariProp financials.
    Uses static GCC-pegged rates by default; override with live rates.
    """

    def __init__(self):
        self._rates: dict[tuple[str, str], ExchangeRate] = {}
        self._load_static_rates()

    def _load_static_rates(self) -> None:
        """Load static GCC-pegged rates (USD as pivot)."""
        usd_rates = _PEGGED_RATES_TO_USD
        all_currencies = list(usd_rates.keys()) + ["USD"]

        for from_cur in all_currencies:
            for to_cur in all_currencies:
                if from_cur == to_cur:
                    continue
                from_usd = usd_rates.get(from_cur, Decimal("1"))
                to_usd   = usd_rates.get(to_cur,   Decimal("1"))
                # rate: how many to_cur per 1 from_cur
                if from_cur == "USD":
                    rate = to_usd
                elif to_cur == "USD":
                    rate = Decimal("1") / from_usd
                else:
                    rate = to_usd / from_usd

                self._rates[(from_cur, to_cur)] = ExchangeRate(
                    from_currency=from_cur,
                    to_currency=to_cur,
                    rate=rate.quantize(Decimal("0.000001")),
                    source="gcc_static_peg",
                )

    def set_rate(
        self,
        from_currency: str,
        to_currency: str,
        rate: Decimal,
        source: str = "manual",
    ) -> None:
        """Override a rate (e.g. with live market data)."""
        self._rates[(from_currency.upper(), to_currency.upper())] = ExchangeRate(
            from_currency=from_currency.upper(),
            to_currency=to_currency.upper(),
            rate=rate,
            source=source,
        )

    def convert(
        self,
        amount: Decimal,
        from_currency: str,
        to_currency: str,
    ) -> ConversionResult:
        """Convert amount from one currency to another."""
        fc = from_currency.upper()
        tc = to_currency.upper()

        if fc == tc:
            return ConversionResult(
                original_amount=amount, original_currency=fc,
                converted_amount=amount, target_currency=tc,
                rate_used=Decimal("1"), rate_source="same_currency",
            )

        rate_obj = self._rates.get((fc, tc))
        if not rate_obj:
            raise ValueError(f"No exchange rate available for {fc} → {tc}")

        converted = (amount * rate_obj.rate).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        return ConversionResult(
            original_amount=amount,
            original_currency=fc,
            converted_amount=converted,
            target_currency=tc,
            rate_used=rate_obj.rate,
            rate_source=rate_obj.source,
        )

    def get_rate(self, from_currency: str, to_currency: str) -> Optional[ExchangeRate]:
        return self._rates.get((from_currency.upper(), to_currency.upper()))

    def format_amount(self, amount: Decimal, currency: str) -> str:
        """Format an amount with currency symbol."""
        symbols = {
            "QAR": "QR", "AED": "AED", "SAR": "SR",
            "USD": "$", "EUR": "€", "GBP": "£",
            "BHD": "BD", "KWD": "KD", "OMR": "OMR",
        }
        symbol = symbols.get(currency.upper(), currency)
        return f"{symbol} {amount:,.2f}"


# ---------------------------------------------------------------------------
# Expense Categorization Engine
# ---------------------------------------------------------------------------

class ExpenseCategory(str, Enum):
    MAINTENANCE     = "maintenance"
    UTILITIES       = "utilities"
    INSURANCE       = "insurance"
    LEGAL           = "legal"
    MANAGEMENT_FEE  = "management_fee"
    MARKETING       = "marketing"
    CLEANING        = "cleaning"
    SECURITY        = "security"
    LANDSCAPING     = "landscaping"
    RENOVATION      = "renovation"
    TAXES           = "taxes"
    MORTGAGE        = "mortgage"
    OFFICE          = "office"
    OTHER           = "other"


# Keyword → category mapping (Arabic + English)
_CATEGORY_KEYWORDS: dict[ExpenseCategory, list[str]] = {
    ExpenseCategory.MAINTENANCE:    ["maintenance", "repair", "fix", "plumber", "صيانة", "إصلاح"],
    ExpenseCategory.UTILITIES:      ["electricity", "water", "gas", "internet", "كهرباء", "ماء"],
    ExpenseCategory.INSURANCE:      ["insurance", "takaful", "تأمين"],
    ExpenseCategory.LEGAL:          ["legal", "lawyer", "notary", "قانوني", "محامي"],
    ExpenseCategory.MANAGEMENT_FEE: ["management", "agent", "commission", "إدارة", "عمولة"],
    ExpenseCategory.MARKETING:      ["marketing", "advertising", "listing", "تسويق"],
    ExpenseCategory.CLEANING:       ["cleaning", "housekeeping", "تنظيف"],
    ExpenseCategory.SECURITY:       ["security", "guard", "cctv", "أمن"],
    ExpenseCategory.LANDSCAPING:    ["landscaping", "garden", "lawn", "حديقة"],
    ExpenseCategory.RENOVATION:     ["renovation", "refurbishment", "upgrade", "تجديد"],
    ExpenseCategory.TAXES:          ["tax", "vat", "municipality", "ضريبة", "بلدية"],
    ExpenseCategory.MORTGAGE:       ["mortgage", "loan", "bank", "رهن", "قرض"],
}


@dataclass
class CategorizedExpense:
    description:    str
    amount:         Decimal
    currency:       str
    category:       ExpenseCategory
    confidence:     float        # 0.0 – 1.0
    matched_keyword: Optional[str] = None
    property_id:    Optional[int] = None
    expense_date:   Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "description":     self.description,
            "amount":          str(self.amount),
            "currency":        self.currency,
            "category":        self.category.value,
            "confidence":      round(self.confidence, 2),
            "matched_keyword": self.matched_keyword,
            "property_id":     self.property_id,
            "expense_date":    self.expense_date,
        }


class ExpenseCategorizationEngine:
    """
    Auto-categorizes expenses by description keywords.
    Additive plugin — uses no existing expense models.
    """

    def categorize(
        self,
        description: str,
        amount: Decimal,
        currency: str = "QAR",
        property_id: Optional[int] = None,
        expense_date: Optional[str] = None,
    ) -> CategorizedExpense:
        """Categorize an expense by description."""
        desc_lower = description.lower()
        best_category   = ExpenseCategory.OTHER
        best_confidence = 0.0
        best_keyword    = None

        for category, keywords in _CATEGORY_KEYWORDS.items():
            for kw in keywords:
                if kw.lower() in desc_lower:
                    # Longer keyword match = higher confidence
                    confidence = min(0.9, 0.5 + len(kw) * 0.05)
                    if confidence > best_confidence:
                        best_confidence = confidence
                        best_category   = category
                        best_keyword    = kw

        if best_category == ExpenseCategory.OTHER:
            best_confidence = 0.3  # Low confidence for unmatched

        return CategorizedExpense(
            description=description,
            amount=amount,
            currency=currency,
            category=best_category,
            confidence=best_confidence,
            matched_keyword=best_keyword,
            property_id=property_id,
            expense_date=expense_date,
        )

    def categorize_batch(
        self,
        expenses: list[dict],
    ) -> list[CategorizedExpense]:
        """Categorize a list of expense dicts."""
        return [
            self.categorize(
                description=e.get("description", ""),
                amount=Decimal(str(e.get("amount", "0"))),
                currency=e.get("currency", "QAR"),
                property_id=e.get("property_id"),
                expense_date=e.get("date"),
            )
            for e in expenses
        ]

    def summary_by_category(
        self,
        expenses: list[CategorizedExpense],
    ) -> dict[str, Decimal]:
        """Aggregate total amounts by category."""
        totals: dict[str, Decimal] = {}
        for exp in expenses:
            key = exp.category.value
            totals[key] = totals.get(key, Decimal("0")) + exp.amount
        return dict(sorted(totals.items()))
