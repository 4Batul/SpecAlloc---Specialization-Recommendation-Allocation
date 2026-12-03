"""User administration (administrators only) and audit-log viewing."""
from datetime import datetime

import pandas as pd

from .. import config, db
from ..security import audit, auth, rbac


def list_users(actor: dict) -> pd.DataFrame:
    rbac.require_permission(actor, "users.manage")
    with db.session() as conn:
        rows = conn.execute(
            "SELECT user_id, full_name, role, is_active, failed_attempts, locked_until, "
            "created_at FROM users ORDER BY role, user_id").fetchall()
    df = pd.DataFrame([dict(r) for r in rows])
    if not df.empty:
        now = db.utcnow()
        df["locked"] = df["locked_until"].apply(
            lambda v: bool(v) and datetime.fromisoformat(v) > now)
        df["is_active"] = df["is_active"].astype(bool)
    return df


def create_staff(actor: dict, user_id: str, full_name: str, role: str, password: str):
    rbac.require_permission(actor, "users.manage")
    user_id, full_name = (user_id or "").strip(), (full_name or "").strip()
    errors = []
    if role not in ("faculty", "admin"):
        errors.append("Role must be faculty or admin.")
    if not auth.validate_user_id(user_id):
        errors.append("User ID must be 4-20 characters (letters, digits, - or _).")
    if not 2 <= len(full_name) <= 80:
        errors.append("Please enter a full name (2-80 characters).")
    errors += auth.validate_password(password or "", user_id)
    if errors:
        return False, errors
    with db.session() as conn:
        if conn.execute("SELECT 1 FROM users WHERE lower(user_id)=lower(?)", (user_id,)).fetchone():
            return False, ["This user ID already exists."]
        auth.create_user(user_id, full_name, password, role, conn=conn)
    audit.log_actor(actor, audit.USER_CREATE, target=user_id, details=f"role={role}")
    return True, [f"{role.capitalize()} account created."]


def set_active(actor: dict, user_id: str, active: bool):
    rbac.require_permission(actor, "users.manage")
    if user_id == actor["user_id"]:
        return False, ["You cannot change the status of your own account."]
    with db.session() as conn:
        n = conn.execute("UPDATE users SET is_active = ? WHERE user_id = ?",
                         (int(active), user_id)).rowcount
    if not n:
        return False, ["User not found."]
    audit.log_actor(actor, audit.USER_STATUS, target=user_id,
                    details="activated" if active else "deactivated")
    return True, ["Account " + ("activated." if active else "deactivated.")]


def unlock(actor: dict, user_id: str):
    rbac.require_permission(actor, "users.manage")
    with db.session() as conn:
        n = conn.execute("UPDATE users SET failed_attempts = 0, locked_until = NULL "
                         "WHERE user_id = ?", (user_id,)).rowcount
    if not n:
        return False, ["User not found."]
    audit.log_actor(actor, audit.USER_UNLOCK, target=user_id)
    return True, ["Account unlocked."]


# ------------------------------------------------------------ audit view
def view_audit_log(actor: dict, **filters) -> pd.DataFrame:
    rbac.require_permission(actor, "audit.view")
    return audit.fetch_logs(**filters)


def count_audit_entries(actor: dict) -> int:
    """Total number of entries in the log, ignoring any filters."""
    rbac.require_permission(actor, "audit.view")
    with db.session() as conn:
        return int(conn.execute("SELECT COUNT(*) AS n FROM audit_log").fetchone()["n"])


def record_audit_view(actor: dict) -> None:
    rbac.require_permission(actor, "audit.view")
    audit.log_actor(actor, audit.AUDIT_VIEWED)
