from datetime import date

from specsys import db, timeutil
from specsys.services import users


def test_utc_is_shown_as_pakistan_time():
    assert timeutil.fmt_local("2026-12-01T19:30:00.000+00:00", "%d %b %Y %H:%M") == "02 Dec 2026 00:30"
    assert timeutil.tz_label() in ("PKT", "+05")


def test_local_date_range_converts_to_utc_bounds():
    start, end = timeutil.local_range_to_utc(date(2026, 12, 2), date(2026, 12, 2))
    assert start.startswith("2026-12-01T19:00:00")      # 00:00 PKT = 19:00 UTC the day before
    assert end.startswith("2026-12-02T18:59:59")


def test_audit_range_uses_local_days(actors):
    with db.session() as conn:
        conn.execute("INSERT INTO audit_log(ts_utc, user_id, role, action, outcome) VALUES "
                     "('2026-12-01T19:30:00.000+00:00', 'X', 'student', 'LOGIN_SUCCESS', 'SUCCESS')")
    admin = actors["admin"]
    s, e = timeutil.local_range_to_utc(date(2026, 12, 2), date(2026, 12, 2))   # Dec 2 in Pakistan
    assert len(users.view_audit_log(admin, user_id="X", date_from=s, date_to=e)) == 1
    s, e = timeutil.local_range_to_utc(date(2026, 12, 1), date(2026, 12, 1))   # Dec 1 in Pakistan
    assert len(users.view_audit_log(admin, user_id="X", date_from=s, date_to=e)) == 0
