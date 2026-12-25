"""Shared exact-decimal parsing helpers for request schemas.

Floating point values are rejected for money and stock quantities (SDD §11.2).
"""

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from app.core.money import to_decimal_money, to_decimal_quantity

FACTOR_QUANTUM = Decimal("0.000001")


def parse_decimal(value: object, *, field: str) -> Decimal:
    if isinstance(value, (bool, float)):
        raise ValueError(f"{field} must be an exact decimal value (float is not allowed).")
    if isinstance(value, Decimal):
        parsed = value
    elif isinstance(value, (int, str)):
        try:
            parsed = Decimal(value)
        except (InvalidOperation, ValueError) as exc:
            raise ValueError(f"Invalid decimal value for {field}.") from exc
    else:
        raise ValueError(f"Invalid decimal value for {field}.")
    if not parsed.is_finite():
        raise ValueError(f"{field} must be finite.")
    return parsed


def parse_money(value: object, *, field: str) -> Decimal:
    raw = parse_decimal(value, field=field)
    amount = to_decimal_money(raw)
    if amount != raw:
        raise ValueError(f"{field} must have at most 2 decimal places.")
    return amount


def parse_quantity(value: object, *, field: str) -> Decimal:
    raw = parse_decimal(value, field=field)
    quantity = to_decimal_quantity(raw)
    if quantity != raw:
        raise ValueError(f"{field} must have at most 4 decimal places.")
    return quantity


def parse_factor(value: object, *, field: str) -> Decimal:
    raw = parse_decimal(value, field=field)
    factor = raw.quantize(FACTOR_QUANTUM, rounding=ROUND_HALF_UP)
    if factor != raw:
        raise ValueError(f"{field} must have at most 6 decimal places.")
    return factor
