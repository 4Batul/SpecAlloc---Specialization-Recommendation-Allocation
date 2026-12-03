"""Allocation workflow: run, finalize, manual change, and result viewing.
Merit values are stored encrypted."""
import uuid
from typing import Optional

import pandas as pd

from .. import db
from ..allocation import engine
from ..security import audit, crypto, rbac
from . import specializations, students


def run_allocation(actor: dict) -> dict:
    rbac.require_permission(actor, "allocation.run")
    if specializations.is_allocation_final():
        raise ValueError("Allocation is finalized. Re-open it before running again.")

    specs = specializations.spec_map(active_only=True)
    if not specs:
        raise ValueError("No active specializations are available.")
    prefs = students.get_all_preferences(actor)
    profiles = [p for p in students.list_profiles(actor) if p["has_academic"] and p["is_active"]]
    inputs = [{"student_id": p["student_id"], "cgpa": p["cgpa"], "marks": p["marks"],
               "submitted_at": prefs.get(p["student_id"], {}).get("submitted_at")}
              for p in profiles]
    pref_ids = {sid: v["spec_ids"] for sid, v in prefs.items()}
    results = engine.allocate(inputs, specs, pref_ids)

    run_id = uuid.uuid4().hex[:10]
    now = db.now_iso()
    with db.session() as conn:
        conn.execute("DELETE FROM allocations")
        for r in results:
            conn.execute(
                "INSERT INTO allocations(student_id, spec_id, status, pref_rank, merit_enc, "
                "remarks, run_id, allocated_at, modified_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (r["student_id"], r["spec_id"], r["status"], r["pref_rank"],
                 crypto.encrypt_number(r["merit"]), r["remarks"], run_id, now, None))
    allocated = sum(r["status"] == "Allocated" for r in results)
    summary = {"run_id": run_id, "students": len(results), "allocated": allocated,
               "unallocated": len(results) - allocated}
    audit.log_actor(actor, audit.ALLOCATION_RUN, target=run_id,
                    details=f"students={summary['students']} allocated={allocated} "
                            f"unallocated={summary['unallocated']}")
    return summary


def set_final(actor: dict, final: bool) -> None:
    rbac.require_permission(actor, "allocation.run")
    if final:
        with db.session() as conn:
            n = conn.execute("SELECT COUNT(*) AS n FROM allocations").fetchone()["n"]
        if n == 0:
            raise ValueError("Run the allocation before finalizing it.")
    db.set_setting("allocation_final", "1" if final else "0")
    if final:
        db.set_setting("preferences_open", "0")
    audit.log_actor(actor, audit.ALLOCATION_FINAL,
                    details="results finalized and published" if final else "allocation re-opened")


def change_allocation(actor: dict, student_id: str, new_spec_id: Optional[int], reason: str):
    """Manual change by an administrator; the old and new values are logged."""
    rbac.require_permission(actor, "allocation.run")
    reason = (reason or "").strip()
    if len(reason) < 5:
        return False, ["Please give a reason (at least 5 characters)."]
    specs = specializations.spec_map()
    with db.session() as conn:
        cur = conn.execute("SELECT * FROM allocations WHERE student_id = ?",
                           (student_id,)).fetchone()
        if cur is None:
            return False, ["This student has no allocation record. Run the allocation first."]
        old_name = specs[cur["spec_id"]]["name"] if cur["spec_id"] else "Unallocated"
        if new_spec_id is not None:
            spec = specs.get(new_spec_id)
            if not spec or not spec["is_active"]:
                return False, ["Selected specialization is not available."]
            used = conn.execute(
                "SELECT COUNT(*) AS n FROM allocations WHERE spec_id = ? AND status = 'Allocated' "
                "AND student_id <> ?", (new_spec_id, student_id)).fetchone()["n"]
            if used >= spec["seats"]:
                return False, [f"No free seat in {spec['name']}."]
            new_name = spec["name"]
            conn.execute("UPDATE allocations SET spec_id=?, status='Allocated', pref_rank=NULL, "
                         "remarks=?, modified_by=?, allocated_at=? WHERE student_id=?",
                         (new_spec_id, f"Manual change by administrator: {reason[:150]}",
                          actor["user_id"], db.now_iso(), student_id))
        else:
            new_name = "Unallocated"
            conn.execute("UPDATE allocations SET spec_id=NULL, status='Unallocated', "
                         "pref_rank=NULL, remarks=?, modified_by=?, allocated_at=? "
                         "WHERE student_id=?",
                         (f"Manual change by administrator: {reason[:150]}",
                          actor["user_id"], db.now_iso(), student_id))
    audit.log_actor(actor, audit.ALLOCATION_CHANGE, target=student_id,
                    details=f"{old_name} -> {new_name}; reason: {reason[:150]}")
    return True, [f"Allocation changed to {new_name}."]


def get_my_allocation(actor: dict, student_id: str) -> dict:
    rbac.require_permission(actor, "allocation.view_own", student_id)
    if not specializations.is_allocation_final():
        return {"published": False}
    specs = specializations.spec_map()
    with db.session() as conn:
        r = conn.execute("SELECT * FROM allocations WHERE student_id = ?",
                         (student_id,)).fetchone()
    if r is None:
        return {"published": True, "status": "Unallocated",
                "remarks": "No allocation record was created for you (marks or preferences missing)."}
    return {"published": True, "status": r["status"],
            "specialization": specs[r["spec_id"]]["name"] if r["spec_id"] else None,
            "pref_rank": r["pref_rank"], "remarks": r["remarks"]}


def allocations_dataframe(actor: dict) -> pd.DataFrame:
    rbac.require_permission(actor, "allocation.view_all")
    specs = specializations.spec_map()
    with db.session() as conn:
        rows = conn.execute(
            "SELECT a.*, u.full_name FROM allocations a JOIN users u ON u.user_id = a.student_id "
            "ORDER BY a.status, a.student_id").fetchall()
    data = []
    for r in rows:
        data.append({
            "student_id": r["student_id"], "full_name": r["full_name"],
            "merit_cgpa": crypto.decrypt_number(r["merit_enc"]),
            "status": r["status"],
            "specialization": specs[r["spec_id"]]["name"] if r["spec_id"] else "",
            "pref_rank": r["pref_rank"], "remarks": r["remarks"],
            "modified_by": r["modified_by"] or "", "allocated_at": r["allocated_at"],
        })
    df = pd.DataFrame(data, columns=["student_id", "full_name", "merit_cgpa", "status",
                                     "specialization", "pref_rank", "remarks",
                                     "modified_by", "allocated_at"])
    if not df.empty:
        df = df.sort_values(["status", "merit_cgpa"], ascending=[True, False])
    return df
