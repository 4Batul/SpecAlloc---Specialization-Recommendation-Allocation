"""Audit logging (Feature 8).

The module exposes only functions that ADD and READ entries. There is no
update or delete function. Passwords, hashes and actual mark values must
never be passed in `details`; callers log field names only.
"""
from typing import Optional

import pandas as pd

from .. import db

# Event names used across the project.
LOGIN_SUCCESS = "LOGIN_SUCCESS"
LOGIN_FAILURE = "LOGIN_FAILURE"
ACCOUNT_LOCKED = "ACCOUNT_LOCKED"
LOGOUT = "LOGOUT"
SESSION_EXPIRED = "SESSION_EXPIRED"
REGISTER = "REGISTER"
PASSWORD_CHANGE = "PASSWORD_CHANGE"
PROFILE_UPDATE = "PROFILE_UPDATE"
MARKS_UPDATE = "MARKS_UPDATE"
PREFERENCES_UPDATE = "PREFERENCES_UPDATE"
RECOMMENDATION = "RECOMMENDATION_GENERATED"
SPEC_CREATE = "SPECIALIZATION_CREATE"
SPEC_UPDATE = "SPECIALIZATION_UPDATE"
SETTING_CHANGE = "SETTING_CHANGE"
USER_CREATE = "USER_CREATE"
USER_STATUS = "USER_STATUS_CHANGE"
USER_UNLOCK = "USER_UNLOCK"
ALLOCATION_RUN = "ALLOCATION_RUN"
ALLOCATION_FINAL = "ALLOCATION_FINALIZE"
ALLOCATION_CHANGE = "ALLOCATION_CHANGE"
ACCESS_DENIED = "ACCESS_DENIED"
AUDIT_VIEWED = "AUDIT_LOG_VIEWED"

SUCCESS = "SUCCESS"
FAILURE = "FAILURE"

ALL_ACTIONS = [
    LOGIN_SUCCESS, LOGIN_FAILURE, ACCOUNT_LOCKED, LOGOUT, SESSION_EXPIRED, REGISTER,
    PASSWORD_CHANGE, PROFILE_UPDATE, MARKS_UPDATE, PREFERENCES_UPDATE, RECOMMENDATION,
    SPEC_CREATE, SPEC_UPDATE, SETTING_CHANGE, USER_CREATE, USER_STATUS, USER_UNLOCK,
    ALLOCATION_RUN, ALLOCATION_FINAL, ALLOCATION_CHANGE, ACCESS_DENIED, AUDIT_VIEWED,
]


def log_event(
    action: str,
    user_id: Optional[str] = None,
    role: Optional[str] = None,
    target: Optional[str] = None,
    outcome: str = SUCCESS,
    details: str = "",
) -> None:
    details = (details or "")[:400]
    with db.session() as conn:
        conn.execute(
            "INSERT INTO audit_log(ts_utc, user_id, role, action, target, outcome, details) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (db.now_iso(), user_id, role, action, target, outcome, details),
        )


def log_actor(actor: Optional[dict], action: str, target: Optional[str] = None,
              outcome: str = SUCCESS, details: str = "") -> None:
    log_event(
        action,
        user_id=actor.get("user_id") if actor else None,
        role=actor.get("role") if actor else None,
        target=target,
        outcome=outcome,
        details=details,
    )


def fetch_logs(
    user_id: Optional[str] = None,
    action: Optional[str] = None,
    outcome: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    limit: int = 1000,
) -> pd.DataFrame:
    """Raw read. Authorization is enforced by services.audit_service."""
    sql = ("SELECT log_id, ts_utc, user_id, role, action, target, outcome, details "
           "FROM audit_log WHERE 1=1")
    params: list = []
    if user_id:
        sql += " AND user_id LIKE ?"
        params.append(f"%{user_id}%")
    if action:
        sql += " AND action = ?"
        params.append(action)
    if outcome:
        sql += " AND outcome = ?"
        params.append(outcome)
    if date_from:
        sql += " AND ts_utc >= ?"
        params.append(date_from)
    if date_to:
        sql += " AND ts_utc <= ?"
        params.append(date_to if "T" in date_to else date_to + "T23:59:59.999")
    sql += " ORDER BY log_id DESC LIMIT ?"
    params.append(int(limit))
    with db.session() as conn:
        rows = conn.execute(sql, params).fetchall()
    return pd.DataFrame([dict(r) for r in rows],
                        columns=["log_id", "ts_utc", "user_id", "role", "action",
                                 "target", "outcome", "details"])
