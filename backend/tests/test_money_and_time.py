"""Tests for exact money/quantity rules (NFR-005) and timezone conversion (SDD §9.4)."""

from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.core.money import to_decimal_money, to_decimal_quantity, to_tzs_int
from app.core.time import to_local_time, utc_now


def test_money_rejects_float() -> None:
    with pytest.raises(TypeError):
        to_decimal_money(1000.5)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        to_tzs_int(1500.0)  # type: ignore[arg-type]


def test_money_converts_exact_inputs() -> None:
    assert to_decimal_money("4400") == Decimal("4400.00")
    assert to_decimal_money(Decimal("1250.5")) == Decimal("1250.50")
    assert to_tzs_int("4400") == 4400
    assert to_tzs_int(4400) == 4400


def test_tzs_int_rejects_fractional_shillings() -> None:
    with pytest.raises(ValueError, match="fractional"):
        to_tzs_int("4400.50")


def test_quantity_rejects_float_and_preserves_fraction() -> None:
    with pytest.raises(TypeError):
        to_decimal_quantity(2.5)  # type: ignore[arg-type]
    assert to_decimal_quantity("2.5") == Decimal("2.5000")
    assert to_decimal_quantity(24) == Decimal("24.0000")


def test_utc_and_eat_timezone_conversion() -> None:
    now = utc_now()
    assert now.tzinfo == UTC

    utc_dt = datetime(2026, 12, 1, 5, 0, tzinfo=UTC)
    eat_dt = to_local_time(utc_dt)
    assert eat_dt.hour == 8
    assert eat_dt.minute == 0


def test_naive_datetime_rejected() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        to_local_time(datetime(2026, 12, 1, 5, 0))
