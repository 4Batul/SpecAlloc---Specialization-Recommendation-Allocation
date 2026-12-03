"""Pure session-timeout logic (kept free of Streamlit so it can be tested)."""
from datetime import datetime, timedelta, timezone
from typing import Optional

from .. import config


def is_expired(last_active: Optional[datetime], now: Optional[datetime] = None,
               timeout_minutes: int = config.SESSION_TIMEOUT_MINUTES) -> bool:
    if last_active is None:
        return True
    now = now or datetime.now(timezone.utc)
    return now - last_active > timedelta(minutes=timeout_minutes)


def minutes_left(last_active: datetime, now: Optional[datetime] = None,
                 timeout_minutes: int = config.SESSION_TIMEOUT_MINUTES) -> int:
    now = now or datetime.now(timezone.utc)
    left = timedelta(minutes=timeout_minutes) - (now - last_active)
    return max(0, int(left.total_seconds() // 60))
