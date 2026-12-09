"""Application timezone utilities anchored to configured local timezone (Asia/Kolkata)."""

from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo

from app.config.settings import get_settings


def get_app_timezone() -> ZoneInfo:
    """Return the configured application ZoneInfo (defaults to Asia/Kolkata)."""
    return ZoneInfo(get_settings().timezone)


def get_local_now() -> datetime:
    """Return the current timezone-aware datetime in the configured local timezone."""
    return datetime.now(get_app_timezone())


def get_local_today() -> date:
    """Return today's calendar date in the configured local timezone."""
    return get_local_now().date()


def local_day_utc_bounds(target_date: date) -> tuple[datetime, datetime]:
    """Return naive UTC (start, end) bounds corresponding to target_date in local timezone."""
    tz = get_app_timezone()
    start_local = datetime.combine(target_date, time.min, tzinfo=tz)
    end_local = datetime.combine(target_date, time.max, tzinfo=tz)
    return (
        start_local.astimezone(timezone.utc).replace(tzinfo=None),
        end_local.astimezone(timezone.utc).replace(tzinfo=None),
    )
