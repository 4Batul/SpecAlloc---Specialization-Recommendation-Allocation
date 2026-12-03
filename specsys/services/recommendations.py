"""AI recommendation service: connects stored (encrypted) student records to
the trained models and stores the latest result encrypted."""
from typing import Optional

from .. import db
from ..ml import inference
from ..security import audit, crypto, rbac
from . import students


def _profile_for_model(p: dict) -> dict:
    return {"cgpa": p["cgpa"], "marks": p["marks"], "skills": p["skills"],
            "interests": p["interests"]}


def get_recommendation(actor: dict, student_id: str, force: bool = False) -> Optional[dict]:
    """Return the latest recommendation, regenerating it when marks, skills or
    interests changed since it was made. None when marks are not entered yet."""
    rbac.require_student_data_access(actor, student_id)
    profile = students.get_profile(actor, student_id)
    if not profile or not profile["has_academic"]:
        return None

    with db.session() as conn:
        row = conn.execute("SELECT generated_at, payload_enc FROM recommendations "
                           "WHERE student_id = ?", (student_id,)).fetchone()
    latest_change = max(filter(None, [profile["marks_updated_at"], profile["profile_updated_at"]]),
                        default=None)
    fresh = row is not None and (latest_change is None or row["generated_at"] > latest_change)
    if fresh and not force:
        payload = crypto.decrypt_json(row["payload_enc"])
        payload["generated_at"] = row["generated_at"]
        return payload

    payload = inference.full_recommendation(_profile_for_model(profile))
    now = db.now_iso()
    with db.session() as conn:
        conn.execute(
            "INSERT INTO recommendations(student_id, generated_at, payload_enc) VALUES (?, ?, ?) "
            "ON CONFLICT(student_id) DO UPDATE SET generated_at = excluded.generated_at, "
            "payload_enc = excluded.payload_enc",
            (student_id, now, crypto.encrypt_json(payload)))
    audit.log_actor(actor, audit.RECOMMENDATION, target=student_id,
                    details=f"top: {payload['recommendations'][0]['specialization']}")
    payload["generated_at"] = now
    return payload
