"""Specialization and seat management. Reads are open to any logged-in user;
changes need the `specializations.manage` permission (administrators)."""
from typing import List, Optional

import pandas as pd

from .. import config, db
from ..security import audit, rbac


def _row(r) -> dict:
    return {k: r[k] for k in r.keys()}


def list_specializations(active_only: bool = True) -> List[dict]:
    sql = "SELECT * FROM specializations"
    if active_only:
        sql += " WHERE is_active = 1"
    sql += " ORDER BY name"
    with db.session() as conn:
        return [_row(r) for r in conn.execute(sql).fetchall()]


def spec_map(active_only: bool = False) -> dict:
    return {s["spec_id"]: s for s in list_specializations(active_only)}


def seat_summary() -> pd.DataFrame:
    """Seats, allocated and remaining per specialization (non-sensitive)."""
    with db.session() as conn:
        rows = conn.execute(
            "SELECT s.spec_id, s.name, s.seats, s.min_cgpa, s.key_subject, s.min_key_marks, "
            "s.is_active, COUNT(a.student_id) AS allocated "
            "FROM specializations s LEFT JOIN allocations a "
            "ON a.spec_id = s.spec_id AND a.status = 'Allocated' "
            "GROUP BY s.spec_id ORDER BY s.name").fetchall()
    df = pd.DataFrame([dict(r) for r in rows])
    if not df.empty:
        df["remaining"] = df["seats"] - df["allocated"]
    return df


def _validate(name, seats, min_cgpa, key_subject, min_key_marks) -> List[str]:
    errors = []
    if not (2 <= len((name or "").strip()) <= 60):
        errors.append("Name must be 2-60 characters.")
    if not isinstance(seats, int) or not 0 <= seats <= 1000:
        errors.append("Seats must be a whole number between 0 and 1000.")
    if not 0 <= float(min_cgpa) <= config.CGPA_MAX:
        errors.append("Minimum CGPA must be between 0 and 4.0.")
    if key_subject not in config.SUBJECT_KEYS:
        errors.append("Key subject is invalid.")
    if not 0 <= float(min_key_marks) <= 100:
        errors.append("Minimum key-subject marks must be between 0 and 100.")
    return errors


def create_specialization(actor: dict, name: str, description: str, seats: int,
                          min_cgpa: float, key_subject: str, min_key_marks: float):
    rbac.require_permission(actor, "specializations.manage")
    errors = _validate(name, seats, min_cgpa, key_subject, min_key_marks)
    if errors:
        return False, errors
    try:
        with db.session() as conn:
            conn.execute(
                "INSERT INTO specializations(name, description, seats, min_cgpa, key_subject, "
                "min_key_marks) VALUES (?, ?, ?, ?, ?, ?)",
                (name.strip(), (description or "").strip()[:300], seats, float(min_cgpa),
                 key_subject, float(min_key_marks)))
    except Exception:
        return False, ["A specialization with this name already exists."]
    audit.log_actor(actor, audit.SPEC_CREATE, target=name.strip(), details=f"seats={seats}")
    return True, ["Specialization created."]


def update_specialization(actor: dict, spec_id: int, description: str, seats: int,
                          min_cgpa: float, key_subject: str, min_key_marks: float,
                          is_active: bool):
    rbac.require_permission(actor, "specializations.manage")
    with db.session() as conn:
        old = conn.execute("SELECT * FROM specializations WHERE spec_id = ?",
                           (spec_id,)).fetchone()
    if old is None:
        return False, ["Specialization not found."]
    errors = _validate(old["name"], seats, min_cgpa, key_subject, min_key_marks)
    if errors:
        return False, errors
    new = {"seats": seats, "min_cgpa": float(min_cgpa), "key_subject": key_subject,
           "min_key_marks": float(min_key_marks), "is_active": int(is_active),
           "description": (description or "").strip()[:300]}
    changes = [f"{k}: {old[k]} -> {v}" for k, v in new.items()
               if k != "description" and old[k] != v]
    if new["description"] != old["description"]:
        changes.append("description changed")
    if not changes:
        return True, ["No changes."]
    with db.session() as conn:
        conn.execute(
            "UPDATE specializations SET description=?, seats=?, min_cgpa=?, key_subject=?, "
            "min_key_marks=?, is_active=? WHERE spec_id=?",
            (new["description"], seats, new["min_cgpa"], key_subject, new["min_key_marks"],
             new["is_active"], spec_id))
    audit.log_actor(actor, audit.SPEC_UPDATE, target=old["name"], details="; ".join(changes))
    return True, ["Specialization updated."]


def get_preferences_open() -> bool:
    return db.get_setting("preferences_open", "1") == "1"


def is_allocation_final() -> bool:
    return db.get_setting("allocation_final", "0") == "1"


def set_preferences_open(actor: dict, is_open: bool) -> None:
    rbac.require_permission(actor, "specializations.manage")
    db.set_setting("preferences_open", "1" if is_open else "0")
    audit.log_actor(actor, audit.SETTING_CHANGE, target="preferences_open",
                    details=f"preference window {'opened' if is_open else 'closed'}")
