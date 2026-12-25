"""Exact financial and quantity helpers (SDD §6.4, §9.4, NFR-005).

Money values MUST NEVER use binary floating-point types (float/double).
Use integer TZS minor units or fixed-precision Decimal/NUMERIC(12, 2).
"""

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

MONEY_QUANTUM = Decimal("0.01")
QUANTITY_QUANTUM = Decimal("0.0001")


def to_decimal_money(value: int | str | Decimal) -> Decimal:
    """Convert an exact money input into a quantized Decimal(12, 2).

    Explicitly rejects Python float to prevent silent precision drift.
    """
    if isinstance(value, float):
        raise TypeError("Float values are forbidden for monetary amounts; use int, str or Decimal.")
    try:
        amount = Decimal(value)
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"Invalid monetary value: {value!r}") from exc
    if not amount.is_finite():
        raise ValueError("Monetary value must be finite.")
    return amount.quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)


def to_tzs_int(value: int | str | Decimal) -> int:
    """Convert an exact TZS whole-shilling value into an integer.

    Rejects floats and fractional TZS values.
    """
    if isinstance(value, float):
        raise TypeError("Float values are forbidden for TZS amounts; use int, str or Decimal.")
    decimal_val = to_decimal_money(value)
    if decimal_val != decimal_val.to_integral_value():
        raise ValueError(f"TZS integer amount cannot contain fractional digits: {value!r}")
    return int(decimal_val)


def to_decimal_quantity(value: int | str | Decimal) -> Decimal:
    """Convert an exact unit quantity into a quantized Decimal."""
    if isinstance(value, float):
        raise TypeError("Float values are forbidden for stock quantities; use int, str or Decimal.")
    try:
        qty = Decimal(value)
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"Invalid quantity value: {value!r}") from exc
    if not qty.is_finite():
        raise ValueError("Quantity value must be finite.")
    return qty.quantize(QUANTITY_QUANTUM, rounding=ROUND_HALF_UP)
