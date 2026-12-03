"""Secure authentication (Feature 5).

* Passwords are hashed with bcrypt (random salt, adjustable cost factor).
* Only the hash is stored. Plain passwords are never stored or logged.
* Failed logins show one generic message; 5 failures lock the account for
  15 minutes.
* All SQL uses bound parameters.
"""
import re
from datetime import datetime, timedelta
from typing import Optional

import bcrypt

from .. import config, db
from . import audit

GENERIC_FAILURE = "Invalid ID or password."
_ID_RE = re.compile(r"^[A-Za-z0-9_\-]{4,20}$")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_PHONE_RE = re.compile(r"^[0-9+\-\s]{7,20}$")
_dummy_hash: Optional[bytes] = None


# --------------------------------------------------------------- hashing
def hash_password(password: str) -> str:
    salt = bcrypt.gensalt(rounds=config.BCRYPT_COST)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("ascii"))
    except (ValueError, TypeError):
        return False


def _burn_time(password: str) -> None:
    """Spend similar time for unknown IDs so response time does not reveal them."""
    global _dummy_hash
    if _dummy_hash is None:
        _dummy_hash = bcrypt.hashpw(b"not-a-real-password", bcrypt.gensalt(rounds=config.BCRYPT_COST))
    bcrypt.checkpw(password.encode("utf-8"), _dummy_hash)


# ------------------------------------------------------------ validation
def validate_password(password: str, user_id: str = "") -> list:
    errors = []
    if len(password) < config.PASSWORD_MIN_LEN:
        errors.append(f"Password must be at least {config.PASSWORD_MIN_LEN} characters.")
    if len(password) > config.PASSWORD_MAX_LEN:
        errors.append(f"Password must be at most {config.PASSWORD_MAX_LEN} characters.")
    if not re.search(r"[A-Z]", password):
        errors.append("Password needs an upper-case letter.")
    if not re.search(r"[a-z]", password):
        errors.append("Password needs a lower-case letter.")
    if not re.search(r"[0-9]", password):
        errors.append("Password needs a digit.")
    if user_id and password.lower() == user_id.lower():
        errors.append("Password must not be the same as your ID.")
    return errors


def validate_user_id(user_id: str) -> bool:
    return bool(_ID_RE.match(user_id or ""))


def validate_email(email: str) -> bool:
    return bool(_EMAIL_RE.match(email or "")) and len(email) <= 120


def validate_phone(phone: str) -> bool:
    return phone == "" or bool(_PHONE_RE.match(phone or ""))


# ---------------------------------------------------------- registration
def create_user(user_id: str, full_name: str, password: str, role: str,
                conn=None) -> str:
    """Insert a user row. Caller has already validated inputs."""
    pw_hash = hash_password(password)
    sql = ("INSERT INTO users(user_id, full_name, role, password_hash, created_at) "
           "VALUES (?, ?, ?, ?, ?)")
    args = (user_id, full_name, role, pw_hash, db.now_iso())
    if conn is not None:
        conn.execute(sql, args)
    else:
        with db.session() as c:
            c.execute(sql, args)
    return user_id


def register_student(student_id: str, full_name: str, email: str, password: str):
    """Student self-registration. Returns (ok, [messages])."""
    from . import crypto  # local import keeps module graph simple

    student_id = (student_id or "").strip()
    full_name = (full_name or "").strip()
    email = (email or "").strip()
    errors = []
    if not validate_user_id(student_id):
        errors.append("Student ID must be 4-20 characters (letters, digits, - or _).")
    if not (2 <= len(full_name) <= 80):
        errors.append("Please enter your full name (2-80 characters).")
    if not validate_email(email):
        errors.append("Please enter a valid email address.")
    errors += validate_password(password or "", student_id)
    if errors:
        return False, errors

    with db.session() as conn:
        exists = conn.execute("SELECT 1 FROM users WHERE lower(user_id) = lower(?)",
                              (student_id,)).fetchone()
        if exists:
            audit.log_event(audit.REGISTER, user_id=student_id, role="student",
                            outcome=audit.FAILURE, details="id already registered")
            return False, ["This Student ID is already registered."]
        create_user(student_id, full_name, password, "student", conn=conn)
        conn.execute(
            "INSERT INTO student_profiles(student_id, email_enc, profile_updated_at) "
            "VALUES (?, ?, ?)",
            (student_id, crypto.encrypt_text(email), db.now_iso()),
        )
    audit.log_event(audit.REGISTER, user_id=student_id, role="student", target=student_id)
    return True, ["Registration successful. You can log in now."]


# ----------------------------------------------------------------- login
def authenticate(user_id: str, password: str, now: Optional[datetime] = None) -> dict:
    """Return {'ok': bool, 'user': dict|None, 'message': str}."""
    now = now or db.utcnow()
    user_id = (user_id or "").strip()
    password = password or ""
    fail = {"ok": False, "user": None, "message": GENERIC_FAILURE}

    if not user_id or not password or len(password) > 1024:
        audit.log_event(audit.LOGIN_FAILURE, user_id=user_id or None, outcome=audit.FAILURE,
                        details="empty or oversized input")
        return fail

    with db.session() as conn:
        row = conn.execute("SELECT * FROM users WHERE lower(user_id) = lower(?)",
                           (user_id,)).fetchone()
        if row is None:
            _burn_time(password)
            audit.log_event(audit.LOGIN_FAILURE, user_id=user_id, outcome=audit.FAILURE,
                            details="unknown id")
            return fail

        if row["locked_until"]:
            until = datetime.fromisoformat(row["locked_until"])
            if until > now:
                mins = int((until - now).total_seconds() // 60) + 1
                audit.log_event(audit.LOGIN_FAILURE, user_id=row["user_id"], role=row["role"],
                                outcome=audit.FAILURE, details="login attempt while locked")
                return {"ok": False, "user": None,
                        "message": f"Too many failed attempts. Try again in about {mins} minute(s)."}

        if not row["is_active"]:
            _burn_time(password)
            audit.log_event(audit.LOGIN_FAILURE, user_id=row["user_id"], role=row["role"],
                            outcome=audit.FAILURE, details="inactive account")
            return fail

        if verify_password(password, row["password_hash"]):
            conn.execute("UPDATE users SET failed_attempts = 0, locked_until = NULL "
                         "WHERE user_id = ?", (row["user_id"],))
            audit.log_event(audit.LOGIN_SUCCESS, user_id=row["user_id"], role=row["role"])
            return {"ok": True, "message": "OK",
                    "user": {"user_id": row["user_id"], "full_name": row["full_name"],
                             "role": row["role"]}}

        attempts = row["failed_attempts"] + 1
        if attempts >= config.MAX_FAILED_ATTEMPTS:
            until = (now + timedelta(minutes=config.LOCKOUT_MINUTES)).isoformat(timespec="seconds")
            conn.execute("UPDATE users SET failed_attempts = 0, locked_until = ? WHERE user_id = ?",
                         (until, row["user_id"]))
            audit.log_event(audit.LOGIN_FAILURE, user_id=row["user_id"], role=row["role"],
                            outcome=audit.FAILURE, details="wrong password")
            audit.log_event(audit.ACCOUNT_LOCKED, user_id=row["user_id"], role=row["role"],
                            outcome=audit.FAILURE,
                            details=f"locked for {config.LOCKOUT_MINUTES} minutes")
            return {"ok": False, "user": None,
                    "message": f"Too many failed attempts. Account locked for {config.LOCKOUT_MINUTES} minutes."}
        conn.execute("UPDATE users SET failed_attempts = ? WHERE user_id = ?",
                     (attempts, row["user_id"]))
        audit.log_event(audit.LOGIN_FAILURE, user_id=row["user_id"], role=row["role"],
                        outcome=audit.FAILURE, details="wrong password")
        return fail


def change_password(actor: dict, current: str, new: str):
    """Returns (ok, [messages]). Requires the current password."""
    from . import rbac
    rbac.require_permission(actor, "auth.password_change")
    with db.session() as conn:
        row = conn.execute("SELECT password_hash FROM users WHERE user_id = ?",
                           (actor["user_id"],)).fetchone()
        if row is None or not verify_password(current or "", row["password_hash"]):
            audit.log_actor(actor, audit.PASSWORD_CHANGE, outcome=audit.FAILURE,
                            details="current password incorrect")
            return False, ["Current password is incorrect."]
        errors = validate_password(new or "", actor["user_id"])
        if errors:
            return False, errors
        conn.execute("UPDATE users SET password_hash = ? WHERE user_id = ?",
                     (hash_password(new), actor["user_id"]))
    audit.log_actor(actor, audit.PASSWORD_CHANGE)
    return True, ["Password changed successfully."]
