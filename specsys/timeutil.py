"""Time display helpers. The database stores UTC (correct for audit data);
everything the user sees is converted to the display time zone."""
from datetime import date, datetime, time, timedelta, timezone
from typing import Optional

from . import config


def display_tz():
    name = config.DISPLAY_TZ
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(name)
    except Exception:
        # tzdata missing (common on Windows): Pakistan has no daylight saving, so a fixed offset is exact
        if name == "Asia/Karachi":
            return timezone(timedelta(hours=5), "PKT")
        return timezone.utc


def tz_label() -> str:
    return datetime.now(display_tz()).tzname() or "local"


def to_local(iso: Optional[str]) -> Optional[datetime]:
    if not iso:
        return None
    dt = datetime.fromisoformat(iso)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(display_tz())


def fmt_local(iso: Optional[str], fmt: str = "%d %b %Y, %I:%M:%S %p") -> str:
    dt = to_local(iso)
    return dt.strftime(fmt) if dt else ""


def today_local() -> date:
    return datetime.now(display_tz()).date()


def local_range_to_utc(d_from: Optional[date], d_to: Optional[date]):
    """Local calendar dates -> UTC ISO bounds usable against stored timestamps."""
    tz = display_tz()
    start = end = None
    if d_from:
        start = datetime.combine(d_from, time.min, tz).astimezone(timezone.utc).isoformat(timespec="milliseconds")
    if d_to:
        end = datetime.combine(d_to, time.max, tz).astimezone(timezone.utc).isoformat(timespec="milliseconds")
    return start, end
