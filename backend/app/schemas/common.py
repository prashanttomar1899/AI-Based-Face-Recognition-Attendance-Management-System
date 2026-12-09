"""Shared Pydantic types and validators."""

from datetime import datetime, timezone
from typing import Annotated

from pydantic import AfterValidator


def _ensure_utc_tz(value: datetime) -> datetime:
    """Attach UTC tzinfo when SQLite returns a naive UTC datetime."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


UTCDatetime = Annotated[datetime, AfterValidator(_ensure_utc_tz)]
