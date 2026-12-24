from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from flask import current_app


def get_app_timezone() -> ZoneInfo:
    tz_name = current_app.config.get("APP_TIMEZONE", "UTC")
    try:
        return ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        return ZoneInfo("UTC")


def local_to_utc(naive_local_dt: datetime) -> datetime:
    """Convert a naive datetime from the app's configured local timezone to naive UTC."""
    tz = get_app_timezone()
    aware_local = naive_local_dt.replace(tzinfo=tz)
    return aware_local.astimezone(timezone.utc).replace(tzinfo=None)


def utc_to_local(naive_utc_dt: datetime | None) -> datetime | None:
    if naive_utc_dt is None:
        return None
    tz = get_app_timezone()
    aware_utc = naive_utc_dt.replace(tzinfo=timezone.utc)
    return aware_utc.astimezone(tz)


def format_local_dt(naive_utc_dt: datetime | None, fmt: str = "%Y-%m-%d %H:%M") -> str:
    local_dt = utc_to_local(naive_utc_dt)
    if local_dt is None:
        return "—"
    return local_dt.strftime(fmt)


def format_datetime_local_input(naive_utc_dt: datetime | None) -> str:
    """Format a naive UTC datetime for HTML <input type='datetime-local'>."""
    return format_local_dt(naive_utc_dt, "%Y-%m-%dT%H:%M") if naive_utc_dt else ""


def utc_isoformat_z(naive_utc_dt: datetime | None) -> str:
    if naive_utc_dt is None:
        return ""
    return naive_utc_dt.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")
