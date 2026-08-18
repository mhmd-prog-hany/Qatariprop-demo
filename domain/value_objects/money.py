"""
domain/value_objects/money.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Money value object with multi-currency support.
كائن القيمة النقدية مع دعم متعدد العملات.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import ClassVar

# ---------------------------------------------------------------------------
# Supported currencies / العملات المدعومة
# ---------------------------------------------------------------------------

CURRENCY_SYMBOLS: dict[str, str] = {
    "QAR": "ر.ق",
    "USD": "$",
    "EUR": "€",
    "GBP": "£",
    "SAR": "ر.س",
    "AED": "د.إ",
    "KWD": "د.ك",
    "BHD": "د.ب",
    "OMR": "ر.ع",
    "JOD": "د.أ",
}

CURRENCY_NAMES_EN: dict[str, str] = {
    "QAR": "Qatari Riyal",
    "USD": "US Dollar",
    "EUR": "Euro",
    "GBP": "British Pound",
    "SAR": "Saudi Riyal",
    "AED": "UAE Dirham",
    "KWD": "Kuwaiti Dinar",
    "BHD": "Bahraini Dinar",
    "OMR": "Omani Rial",
    "JOD": "Jordanian Dinar",
}

CURRENCY_NAMES_AR: dict[str, str] = {
    "QAR": "ريال قطري",
    "USD": "دولار أمريكي",
    "EUR": "يورو",
    "GBP": "جنيه إسترليني",
    "SAR": "ريال سعودي",
    "AED": "درهم إماراتي",
    "KWD": "دينار كويتي",
    "BHD": "دينار بحريني",
    "OMR": "ريال عماني",
    "JOD": "دينار أردني",
}

# Decimal places per currency
CURRENCY_DECIMALS: dict[str, int] = {
    "QAR": 2,
    "USD": 2,
    "EUR": 2,
    "GBP": 2,
    "SAR": 2,
    "AED": 2,
    "KWD": 3,
    "BHD": 3,
    "OMR": 3,
    "JOD": 3,
}


# ---------------------------------------------------------------------------
# Money Value Object
# ---------------------------------------------------------------------------


@dataclass(frozen=True, order=False)
class Money:
    """
    Immutable money value object.

    Represents an amount in a specific currency. Supports arithmetic
    operations, comparisons, and formatting.

    كائن قيمة نقدية ثابت. يمثل مبلغاً بعملة محددة ويدعم
    العمليات الحسابية والمقارنة والتنسيق.

    Examples:
        >>> rent = Money(Decimal("5000"), "QAR")
        >>> deposit = Money(Decimal("10000"), "QAR")
        >>> total = rent + deposit
        >>> str(total)
        'QAR 15,000.00'
    """

    amount: Decimal
    currency: str

    # Class-level exchange rates (loaded from config in practice)
    _exchange_rates: ClassVar[dict[str, Decimal]] = {
        "QAR": Decimal("1.0"),
        "USD": Decimal("0.2747"),
        "EUR": Decimal("0.2521"),
        "GBP": Decimal("0.2163"),
        "SAR": Decimal("1.0296"),
        "AED": Decimal("1.0083"),
    }

    def __post_init__(self) -> None:
        """Validate and normalize the money object."""
        if not isinstance(self.amount, Decimal):
            object.__setattr__(self, "amount", Decimal(str(self.amount)))
        currency = self.currency.upper()
        object.__setattr__(self, "currency", currency)
        if currency not in CURRENCY_SYMBOLS:
            raise ValueError(f"Unsupported currency: {currency}")
        # Quantize to correct decimal places
        decimals = CURRENCY_DECIMALS.get(currency, 2)
        quantizer = Decimal(10) ** -decimals
        object.__setattr__(
            self, "amount", self.amount.quantize(quantizer, rounding=ROUND_HALF_UP)
        )

    # ------------------------------------------------------------------
    # Factory methods
    # ------------------------------------------------------------------

    @classmethod
    def zero(cls, currency: str = "QAR") -> Money:
        """Create a zero-amount Money object."""
        return cls(Decimal("0"), currency)

    @classmethod
    def of(cls, amount: float | int | str | Decimal, currency: str = "QAR") -> Money:
        """Convenience factory: Money.of(5000, 'QAR')."""
        return cls(Decimal(str(amount)), currency)

    # ------------------------------------------------------------------
    # Arithmetic
    # ------------------------------------------------------------------

    def __add__(self, other: Money) -> Money:
        """Add two Money values (must share currency)."""
        self._assert_same_currency(other)
        return Money(self.amount + other.amount, self.currency)

    def __sub__(self, other: Money) -> Money:
        """Subtract two Money values (must share currency)."""
        self._assert_same_currency(other)
        return Money(self.amount - other.amount, self.currency)

    def __mul__(self, factor: int | float | Decimal) -> Money:
        """Multiply by a scalar factor."""
        return Money(self.amount * Decimal(str(factor)), self.currency)

    def __truediv__(self, divisor: int | float | Decimal) -> Money:
        """Divide by a scalar divisor."""
        if Decimal(str(divisor)) == Decimal("0"):
            raise ZeroDivisionError("Cannot divide money by zero")
        return Money(self.amount / Decimal(str(divisor)), self.currency)

    def __neg__(self) -> Money:
        """Negate amount."""
        return Money(-self.amount, self.currency)

    def __abs__(self) -> Money:
        """Absolute value."""
        return Money(abs(self.amount), self.currency)

    # ------------------------------------------------------------------
    # Comparison
    # ------------------------------------------------------------------

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Money):
            return False
        return self.amount == other.amount and self.currency == other.currency

    def __lt__(self, other: Money) -> bool:
        self._assert_same_currency(other)
        return self.amount < other.amount

    def __le__(self, other: Money) -> bool:
        self._assert_same_currency(other)
        return self.amount <= other.amount

    def __gt__(self, other: Money) -> bool:
        self._assert_same_currency(other)
        return self.amount > other.amount

    def __ge__(self, other: Money) -> bool:
        self._assert_same_currency(other)
        return self.amount >= other.amount

    # ------------------------------------------------------------------
    # Predicates
    # ------------------------------------------------------------------

    def is_zero(self) -> bool:
        """Check if amount is zero."""
        return self.amount == Decimal("0")

    def is_positive(self) -> bool:
        """Check if amount is positive."""
        return self.amount > Decimal("0")

    def is_negative(self) -> bool:
        """Check if amount is negative."""
        return self.amount < Decimal("0")

    # ------------------------------------------------------------------
    # Currency conversion
    # ------------------------------------------------------------------

    def convert_to(self, target_currency: str, rate: Decimal | None = None) -> Money:
        """
        Convert to target currency.

        Args:
            target_currency: ISO currency code (e.g. 'USD').
            rate: Override exchange rate. If None, uses class defaults.

        Returns:
            New Money object in target currency.
        """
        target_currency = target_currency.upper()
        if self.currency == target_currency:
            return self

        if rate is not None:
            converted = self.amount * rate
        else:
            # Convert via QAR as base
            from_rate = self._exchange_rates.get(self.currency, Decimal("1"))
            to_rate = self._exchange_rates.get(target_currency, Decimal("1"))
            converted = self.amount * (to_rate / from_rate)

        return Money(converted, target_currency)

    # ------------------------------------------------------------------
    # Percentage operations
    # ------------------------------------------------------------------

    def percentage(self, pct: Decimal | float) -> Money:
        """Calculate a percentage of this amount."""
        return self * (Decimal(str(pct)) / Decimal("100"))

    def add_percentage(self, pct: Decimal | float) -> Money:
        """Add a percentage to this amount (e.g., for late fees)."""
        return self + self.percentage(pct)

    # ------------------------------------------------------------------
    # Formatting
    # ------------------------------------------------------------------

    def __str__(self) -> str:
        """Human-readable representation."""
        return self.format()

    def __repr__(self) -> str:
        return f"Money(amount={self.amount!r}, currency={self.currency!r})"

    def format(self, use_symbol: bool = False, locale: str = "en") -> str:
        """
        Format money as a string.

        Args:
            use_symbol: Use currency symbol instead of code.
            locale: 'en' or 'ar' for number formatting.
        """
        decimals = CURRENCY_DECIMALS.get(self.currency, 2)
        formatted_amount = f"{self.amount:,.{decimals}f}"

        if use_symbol:
            symbol = CURRENCY_SYMBOLS.get(self.currency, self.currency)
            if locale == "ar":
                return f"{formatted_amount} {symbol}"
            return f"{symbol} {formatted_amount}"

        return f"{self.currency} {formatted_amount}"

    def format_arabic(self) -> str:
        """Format with Arabic currency name."""
        decimals = CURRENCY_DECIMALS.get(self.currency, 2)
        formatted_amount = f"{self.amount:,.{decimals}f}"
        symbol = CURRENCY_SYMBOLS.get(self.currency, self.currency)
        return f"{formatted_amount} {symbol}"

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _assert_same_currency(self, other: Money) -> None:
        if self.currency != other.currency:
            raise ValueError(
                f"Currency mismatch: {self.currency} vs {other.currency}. "
                "Use convert_to() before arithmetic operations."
            )

    def to_dict(self) -> dict[str, str]:
        """Serialize to dict for storage/transfer."""
        return {
            "amount": str(self.amount),
            "currency": self.currency,
        }

    @classmethod
    def from_dict(cls, data: dict[str, str]) -> Money:
        """Deserialize from dict."""
        return cls(Decimal(data["amount"]), data["currency"])
