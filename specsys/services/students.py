"""Student records. Sensitive fields (CGPA, marks, contact details) are
encrypted at rest and decrypted only here, after the RBAC check passed."""
import json
from typing import List, Optional

import pandas as pd

from .. import config, db
from ..ml import schema
from ..security import audit, auth, crypto, rbac
from . import specializations

_MARK_COLS = {k: f"{k}_enc" for k in config.SUBJECT_KEYS}


def _decode(row) -> dict:
    marks = {k: crypto.decrypt_number(row[c]) for k, c in _MARK_COLS.items()}
    cgpa = crypto.decrypt_number(row["cgpa_enc"])
    complete = cgpa is not None and all(v is not None for v in marks.values())
    return {
        "student_id": row["student_id"],
        "full_name": row["full_name"],
        "email": crypto.decrypt_text(row["email_enc"]) or "",
        "phone": crypto.decrypt_text(row["phone_enc"]) or "",
        "cgpa": cgpa,
        "marks": marks,
        "skills": json.loads(row["skills"] or "[]"),
        "interests": json.loads(row["interests"] or "[]"),
        "has_academic": complete,
        "marks_updated_at": row["marks_updated_at"],
        "marks_updated_by": row["marks_updated_by"],
        "profile_updated_at": row["profile_updated_at"],
        "is_active": bool(row["is_active"]),
    }


_SELECT = ("SELECT p.*, u.full_name, u.is_active FROM student_profiles p "
           "JOIN users u ON u.user_id = p.student_id")


def get_profile(actor: dict, student_id: str) -> Optional[dict]:
    rbac.require_student_data_access(actor, student_id)
    with db.session() as conn:
        row = conn.execute(_SELECT + " WHERE p.student_id = ?", (student_id,)).fetchone()
    return _decode(row) if row else None


def list_profiles(actor: dict) -> List[dict]:
    rbac.require_permission(actor, "academic.view_all")
    with db.session() as conn:
        rows = conn.execute(_SELECT + " ORDER BY p.student_id").fetchall()
    return [_decode(r) for r in rows]


def profiles_dataframe(actor: dict) -> pd.DataFrame:
    rows = []
    for p in list_profiles(actor):
        rows.append({"student_id": p["student_id"], "full_name": p["full_name"],
                     "cgpa": p["cgpa"],
                     **{f"{k}_marks": p["marks"][k] for k in config.SUBJECT_KEYS},
                     "skills": ", ".join(p["skills"]), "interests": ", ".join(p["interests"]),
                     "has_academic": p["has_academic"],
                     "marks_updated_at": p["marks_updated_at"]})
    return pd.DataFrame(rows)


# ------------------------------------------------------------- updates
def update_personal(actor: dict, student_id: str, email: str, phone: str,
                    skills: List[str], interests: List[str]):
    rbac.require_permission(actor, "profile.edit_own", student_id)
    email, phone = (email or "").strip(), (phone or "").strip()
    errors = []
    if not auth.validate_email(email):
        errors.append("Please enter a valid email address.")
    if not auth.validate_phone(phone):
        errors.append("Phone number may contain digits, spaces, + and - only (7-20 characters).")
    if any(s not in config.SKILLS for s in skills):
        errors.append("Unknown skill selected.")
    if any(i not in config.INTERESTS for i in interests):
        errors.append("Unknown interest selected.")
    if errors:
        return False, errors

    old = get_profile(actor, student_id)
    changed = []
    if old["email"] != email:
        changed.append("email")
    if old["phone"] != phone:
        changed.append("phone")
    if sorted(old["skills"]) != sorted(skills):
        changed.append("skills")
    if sorted(old["interests"]) != sorted(interests):
        changed.append("interests")
    if not changed:
        return True, ["No changes to save."]
    with db.session() as conn:
        conn.execute(
            "UPDATE student_profiles SET email_enc=?, phone_enc=?, skills=?, interests=?, "
            "profile_updated_at=? WHERE student_id=?",
            (crypto.encrypt_text(email), crypto.encrypt_text(phone) if phone else None,
             json.dumps(sorted(skills)), json.dumps(sorted(interests)), db.now_iso(), student_id))
    audit.log_actor(actor, audit.PROFILE_UPDATE, target=student_id,
                    details="fields: " + ", ".join(changed))
    return True, ["Profile updated."]


def update_marks(actor: dict, student_id: str, cgpa: float, marks: dict):
    """Faculty only. Logs field names, never the values."""
    rbac.require_permission(actor, "marks.write")
    probe = {"cgpa": cgpa, "marks": marks}
    errors = schema.validate_profile(probe)
    if errors:
        return False, errors
    with db.session() as conn:
        exists = conn.execute(
            "SELECT 1 FROM users WHERE user_id = ? AND role = 'student'", (student_id,)).fetchone()
    if not exists:
        return False, ["Student not found."]
    current = get_profile(actor, student_id)
    changed = []
    if current["cgpa"] != float(cgpa):
        changed.append("cgpa")
    for k in config.SUBJECT_KEYS:
        if current["marks"][k] != float(marks[k]):
            changed.append(f"{k}_marks")
    if not changed:
        return True, ["No changes to save."]
    with db.session() as conn:
        conn.execute(
            "UPDATE student_profiles SET cgpa_enc=?, programming_enc=?, mathematics_enc=?, "
            "database_enc=?, networking_enc=?, marks_updated_at=?, marks_updated_by=? "
            "WHERE student_id=?",
            (crypto.encrypt_number(cgpa), crypto.encrypt_number(marks["programming"]),
             crypto.encrypt_number(marks["mathematics"]), crypto.encrypt_number(marks["database"]),
             crypto.encrypt_number(marks["networking"]), db.now_iso(), actor["user_id"],
             student_id))
    audit.log_actor(actor, audit.MARKS_UPDATE, target=student_id,
                    details="fields: " + ", ".join(changed))
    return True, ["Marks and CGPA saved."]


# --------------------------------------------------------- preferences
def get_preferences(actor: dict, student_id: str) -> List[int]:
    rbac.require_student_data_access(actor, student_id)
    with db.session() as conn:
        rows = conn.execute("SELECT spec_id FROM preferences WHERE student_id = ? "
                            "ORDER BY rank", (student_id,)).fetchall()
    return [r["spec_id"] for r in rows]


def get_all_preferences(actor: dict) -> dict:
    rbac.require_permission(actor, "academic.view_all")
    out: dict = {}
    with db.session() as conn:
        for r in conn.execute("SELECT student_id, spec_id, submitted_at FROM preferences "
                              "ORDER BY student_id, rank").fetchall():
            d = out.setdefault(r["student_id"], {"spec_ids": [], "submitted_at": r["submitted_at"]})
            d["spec_ids"].append(r["spec_id"])
    return out


def set_preferences(actor: dict, student_id: str, spec_ids: List[int]):
    rbac.require_permission(actor, "preferences.submit", student_id)
    if not specializations.get_preferences_open():
        return False, ["The preference window is closed."]
    if specializations.is_allocation_final():
        return False, ["Allocation has been finalized; preferences can no longer change."]
    profile = get_profile(actor, student_id)
    if not profile or not profile["has_academic"]:
        return False, ["Your marks have not been entered by faculty yet."]
    if not 1 <= len(spec_ids) <= config.MAX_PREFERENCES or len(set(spec_ids)) != len(spec_ids):
        return False, [f"Choose 1 to {config.MAX_PREFERENCES} different specializations."]
    valid = specializations.spec_map(active_only=True)
    if any(s not in valid for s in spec_ids):
        return False, ["One of the chosen specializations is not available."]
    now = db.now_iso()
    with db.session() as conn:
        conn.execute("DELETE FROM preferences WHERE student_id = ?", (student_id,))
        for rank, sid in enumerate(spec_ids, start=1):
            conn.execute("INSERT INTO preferences(student_id, rank, spec_id, submitted_at) "
                         "VALUES (?, ?, ?, ?)", (student_id, rank, sid, now))
    audit.log_actor(actor, audit.PREFERENCES_UPDATE, target=student_id,
                    details=f"{len(spec_ids)} preference(s) saved")
    return True, ["Preferences saved."]
