"""Timezone helpers (SDD §9.4, §12.2).

Store all timestamps in UTC (TIMESTAMPTZ); display in Africa/Dar_es_Salaam.
"""

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

EAT_TIMEZONE_NAME = "Africa/Dar_es_Salaam"
EAT_TZ = ZoneInfo(EAT_TIMEZONE_NAME)


def utc_now() -> datetime:
    """Return the current timezone-aware UTC timestamp."""
    return datetime.now(UTC)


def to_local_time(dt: datetime, timezone_name: str = EAT_TIMEZONE_NAME) -> datetime:
    """Convert a timezone-aware datetime to the shop's local timezone."""
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("Datetime must be timezone-aware before converting to local time.")
    return dt.astimezone(ZoneInfo(timezone_name))
