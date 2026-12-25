"""Internal barcode value generation and normalization (SDD §7.1, §8.1)."""

import re
import secrets

_INTERNAL_PREFIX = "200"
_INTERNAL_BODY_DIGITS = 8
_BARCODE_VALUE_RE = re.compile(r"^[A-Za-z0-9._-]{4,64}$")


def _luhn_check_digit(payload: str) -> str:
    total = 0
    for index, char in enumerate(reversed(payload)):
        digit = int(char)
        if index % 2 == 0:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
    return str((10 - total % 10) % 10)


def is_valid_luhn(value: str) -> bool:
    """Return whether a numeric string ends with a valid Luhn check digit."""
    if len(value) < 2 or not value.isdigit():
        return False
    return _luhn_check_digit(value[:-1]) == value[-1]


def generate_internal_code128_value() -> str:
    """Generate a 12-digit internal barcode value compatible with Code 128.

    Values use the reserved ``200`` prefix, a random 8-digit body, and a Luhn
    check digit to catch manual-entry typos. Callers must still enforce
    uniqueness against previously assigned barcodes before persisting.
    """
    body = (
        _INTERNAL_PREFIX
        + f"{secrets.randbelow(10**_INTERNAL_BODY_DIGITS):0{_INTERNAL_BODY_DIGITS}d}"
    )
    return body + _luhn_check_digit(body)


def normalize_barcode_value(value: str) -> str:
    """Strip surrounding whitespace and validate allowed barcode characters."""
    normalized = value.strip()
    if not _BARCODE_VALUE_RE.fullmatch(normalized):
        raise ValueError(
            "Barcode value must be 4-64 characters using letters, digits, '.', '_' or '-'."
        )
    return normalized
