"""Shared validation for domain values."""

import re
from datetime import UTC, datetime

MAX_QUANTITY = 10**9
MAX_TOTAL = 10**15


class DomainValidationError(ValueError):
    """A value cannot represent valid domain state."""


def validate_sku(sku: str) -> None:
    if not isinstance(sku, str) or re.fullmatch(r"[A-Z0-9-]{1,64}", sku) is None:
        raise DomainValidationError(
            "sku must contain 1–64 uppercase ASCII letters, digits or hyphens"
        )


def validate_quantity(
    value: int, field: str, *, minimum: int = 0, maximum: int = MAX_TOTAL
) -> None:
    if type(value) is not int or not minimum <= value <= maximum:
        raise DomainValidationError(
            f"{field} must be an integer between {minimum} and {maximum}"
        )


def utc_timestamp(value: datetime, field: str) -> datetime:
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise DomainValidationError(f"{field} must be a timezone-aware datetime")
    return value.astimezone(UTC)
